"""
模块名称: Flask 主程序 (app/main.py)
功能描述: 
    1. 提供 Web 服务入口。
    2. API 接口：计算轨道、获取可见性事件、获取精度统计。
    3. 连接 core 算法模块与前端界面。
"""

import sys
import os
import json
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from flask import Flask, render_template, jsonify, request

# 将项目根目录加入路径，以便导入 core 模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.core.ephemeris import RinexNavParser
from core.core.sp3_parser import SP3Parser
from core.core.utils import decompress_z_file

app = Flask(__name__)

# --- 解决favicon.ico 404问题 ---
@app.route('/favicon.ico')
def favicon():
    return '', 204  # 返回空响应，状态码204 (No Content)

# --- 全局配置 ---
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data')
N_FILE = os.path.join(DATA_DIR, 'algo0010.25n')
SP3_FILE = os.path.join(DATA_DIR, 'IGS0OPSFIN_20250010000_01D_15M_ORB.SP3')
PASS_EVENTS_FILE = os.path.join(DATA_DIR, 'pass_events.json')
ACCURACY_FILE = os.path.join(DATA_DIR, 'accuracy_results.csv')

# 全局变量缓存解析器，避免每次请求都重新解析文件
nav_parser = None

def init_data():
    """初始化数据解析器"""
    global nav_parser
    print("[System] 正在初始化数据...")
    
    # 检查并解压 N 文件
    z_file = N_FILE + '.Z'
    if not os.path.exists(N_FILE) and os.path.exists(z_file):
        print("[System] 解压广播星历...")
        decompress_z_file(z_file)
    
    if os.path.exists(N_FILE):
        nav_parser = RinexNavParser(N_FILE)
        nav_parser.parse()
        print(f"[System] 广播星历加载完成，包含 {len(nav_parser.orbits)} 个星历块。")
    else:
        print("[Error] 未找到广播星历文件！")

# 应用启动时初始化
with app.app_context():
    init_data()

@app.route('/')
def index():
    """渲染主页"""
    return render_template('index.html')

@app.route('/api/orbit_data')
def get_orbit_data():
    """
    API: 获取指定卫星 24 小时的轨道数据
    参数: sat_id (e.g., 'G01')
    返回: JSON 列表 [{x, y, z, time}, ...]
    """
    sat_id = request.args.get('sat_id', 'G01')
    
    if not nav_parser or not nav_parser.orbits:
        return jsonify({"error": "导航数据未加载"}), 500

    # 寻找该卫星的第一个星历作为基准时间
    # 实际应用中应该让用户选择日期，这里简化为使用文件中的日期
    base_orb = None
    for orb in nav_parser.orbits:
        if orb.prn == sat_id:
            base_orb = orb
            break
            
    if not base_orb:
        return jsonify({"error": f"未找到卫星 {sat_id}"}), 404

    # 计算 24 小时轨迹，步长 10 分钟 (600秒) 以减少数据量传输
    start_time = base_orb.toc.replace(hour=0, minute=0, second=0)
    end_time = start_time + timedelta(hours=24)
    step_seconds = 600 
    
    trajectory = []
    current_time = start_time
    
    while current_time <= end_time:
        # 寻找最合适的星历块
        orb = nav_parser.get_orbit(sat_id, current_time)
        if orb:
            x, y, z = orb.calculate_position(current_time)
            trajectory.append({
                "time": current_time.isoformat(),
                "x": x,
                "y": y,
                "z": z
            })
        current_time += timedelta(seconds=step_seconds)
        
    return jsonify(trajectory)

@app.route('/api/site_visibility')
def get_site_visibility():
    """
    API: 获取预先计算好的过顶事件
    """
    if os.path.exists(PASS_EVENTS_FILE):
        with open(PASS_EVENTS_FILE, 'r') as f:
            data = json.load(f)
        return jsonify(data)
    else:
        return jsonify([])

@app.route('/api/accuracy_stats')
def get_accuracy_stats():
    """
    API: 获取精度分析数据 (用于 Plotly 绘图)
    """
    if not os.path.exists(ACCURACY_FILE):
        return jsonify({"error": "精度分析数据未生成，请先运行 core/analysis.py"}), 404
        
    try:
        df = pd.read_csv(ACCURACY_FILE)
        
        # 计算每颗卫星的 RMS
        rms_data = []
        grouped = df.groupby('SatID')
        
        for sat_id, group in grouped:
            rms = np.sqrt(np.mean(group['3D_Error']**2))
            rms_data.append({
                "SatID": sat_id,
                "RMS": round(rms, 3)
            })
            
        # 按 RMS 排序
        rms_data.sort(key=lambda x: x['RMS'])
        
        return jsonify(rms_data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)