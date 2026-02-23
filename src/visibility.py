"""
模块名称: 地面可视性分析模块 (core/visibility.py)
功能描述: 
    1. 提供坐标转换工具 (BLH -> XYZ, XYZ -> ENU)。
    2. 计算卫星相对于地面测站的方位角和高度角。
    3. 筛选卫星过顶时段 (Elevation > 30度)。
"""

import math
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import sys
import os

# 确保能导入同级模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.ephemeris import RinexNavParser
from core.utils import decompress_z_file

# --- WGS84 椭球参数 ---
A_WGS84 = 6378137.0             # 长半轴 (m)
F_WGS84 = 1 / 298.257223563     # 扁率
B_WGS84 = A_WGS84 * (1 - F_WGS84)
E2_WGS84 = F_WGS84 * (2 - F_WGS84) # 第一偏心率平方

def blh_to_ecef(lat_deg, lon_deg, h):
    """
    将大地坐标 (B, L, H) 转换为 地心地固坐标 (X, Y, Z)
    """
    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(lon_deg)
    
    sin_lat = math.sin(lat_rad)
    cos_lat = math.cos(lat_rad)
    sin_lon = math.sin(lon_rad)
    cos_lon = math.cos(lon_rad)
    
    # 卯酉圈曲率半径 N
    N = A_WGS84 / math.sqrt(1 - E2_WGS84 * sin_lat**2)
    
    x = (N + h) * cos_lat * cos_lon
    y = (N + h) * cos_lat * sin_lon
    z = (N * (1 - E2_WGS84) + h) * sin_lat
    
    return x, y, z

def ecef_to_enu(sat_xyz, station_xyz, lat_deg, lon_deg):
    """
    将卫星 ECEF 坐标转换为 站心坐标系 (East, North, Up)
    """
    # 1. 计算坐标差 (dX, dY, dZ)
    dx = sat_xyz[0] - station_xyz[0]
    dy = sat_xyz[1] - station_xyz[1]
    dz = sat_xyz[2] - station_xyz[2]
    
    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(lon_deg)
    
    sin_lat = math.sin(lat_rad)
    cos_lat = math.cos(lat_rad)
    sin_lon = math.sin(lon_rad)
    cos_lon = math.cos(lon_rad)
    
    # 2. 旋转矩阵 (ECEF -> ENU)
    # R = [ -sinL           cosL          0    ]
    #     [ -sinB*cosL     -sinB*sinL     cosB ]
    #     [  cosB*cosL      cosB*sinL     sinB ]
    
    e = -sin_lon * dx + cos_lon * dy
    n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    u = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    
    return e, n, u

def calculate_az_el(e, n, u):
    """
    根据 ENU 坐标计算方位角 (Az) 和 高度角 (El)
    返回单位: 度
    """
    # 水平距离
    hor_dist = math.sqrt(e**2 + n**2)
    
    # 高度角 Elevation (-90 ~ 90)
    el_rad = math.atan2(u, hor_dist)
    
    # 方位角 Azimuth (0 ~ 360, 北方向为0, 顺时针)
    az_rad = math.atan2(e, n)
    if az_rad < 0:
        az_rad += 2 * math.pi
        
    return math.degrees(az_rad), math.degrees(el_rad)

def analyze_station_visibility(nav_file, station_lat, station_lon, station_h=0, cutoff_angle=30):
    """
    分析测站可见性
    """
    # 1. 准备数据
    if nav_file.endswith('.Z'):
        nav_file = decompress_z_file(nav_file)
    parser = RinexNavParser(nav_file)
    parser.parse()
    
    # 测站 ECEF 坐标
    sta_x, sta_y, sta_z = blh_to_ecef(station_lat, station_lon, station_h)
    station_xyz = [sta_x, sta_y, sta_z]
    
    print(f"测站 ECEF 坐标: X={sta_x:.2f}, Y={sta_y:.2f}, Z={sta_z:.2f}")
    
    # 2. 设置时间窗口 (取第一颗卫星的参考时间作为基准，往后推24小时)
    if not parser.orbits:
        return []
    
    start_time = parser.orbits[0].toc
    end_time = start_time + timedelta(hours=24)
    
    # 步长 5 分钟 (300秒) 计算一次，提高效率
    step_seconds = 300 
    total_steps = int((end_time - start_time).total_seconds() / step_seconds)
    
    visibility_data = [] # 存储所有计算结果用于绘图
    pass_events = []     # 存储过顶事件
    
    # 获取所有卫星列表
    sat_prns = sorted(list(set([orb.prn for orb in parser.orbits])))
    
    print(f"正在分析 {len(sat_prns)} 颗卫星在南宁上空的可见性...")
    
    for prn in sat_prns:
        # 记录当前卫星的连续过顶状态
        is_visible = False
        pass_start = None
        
        current_pass_coords = [] # 存储单次过顶期间的轨迹坐标
        
        for i in range(total_steps):
            curr_t = start_time + timedelta(seconds=i * step_seconds)
            
            # 获取卫星位置
            orb = parser.get_orbit(prn, curr_t)
            if not orb: continue
            
            sat_x, sat_y, sat_z = orb.calculate_position(curr_t)
            
            # 转 ENU
            e, n, u = ecef_to_enu([sat_x, sat_y, sat_z], station_xyz, station_lat, station_lon)
            
            # 计算 Az, El
            az, el = calculate_az_el(e, n, u)
            
            # 存储瞬时数据 (用于画天空图或轨迹)
            # 只有当高度角 > 0 时才稍微记录一下，避免数据量过大
            if el > 0:
                visibility_data.append({
                    'Time': curr_t,
                    'SatID': prn,
                    'Azimuth': az,
                    'Elevation': el,
                    'X': sat_x, 'Y': sat_y, 'Z': sat_z # ECEF 用于画3D图
                })
            
            # 判断过顶事件 (高度角 > 30度)
            if el >= cutoff_angle:
                if not is_visible:
                    is_visible = True
                    pass_start = curr_t
                    current_pass_coords = [] # 开始记录轨迹
                
                # 记录过顶期间的轨迹点
                current_pass_coords.append([sat_x, sat_y, sat_z])
                
            else:
                if is_visible:
                    # 结束一段过顶
                    is_visible = False
                    pass_end = curr_t
                    duration = (pass_end - pass_start).total_seconds() / 60.0 # 分钟
                    
                    pass_events.append({
                        'SatID': prn,
                        'Start': pass_start,
                        'End': pass_end,
                        'Duration_Min': duration,
                        'Max_El': el, # 粗略值，实际应取该段最大
                        'Trajectory': current_pass_coords # 保存这段的坐标列表
                    })
                    current_pass_coords = []

    # 保存结果
    df_vis = pd.DataFrame(visibility_data)
    # 使用基于脚本位置的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(script_dir, "..", "..", "data")
    if not os.path.exists(data_dir):
        os.makedirs(data_dir, exist_ok=True)
        
    csv_path = os.path.join(data_dir, "visibility_all.csv")
    df_vis.to_csv(csv_path, index=False)
    
    # 将过顶事件也保存，这里为了方便演示直接打印
    return pass_events

# --- 主测试代码 ---
if __name__ == "__main__":
    # 南宁市大地坐标 (度分秒转度)
    # 108度 19分 12秒
    lon = 108 + 19/60 + 12/3600
    # 22度 49分 26秒
    lat = 22 + 49/60 + 26/3600
    h = 100.0 # 假设高程 100米
    
    print(f"南宁市坐标: Lat={lat:.4f}, Lon={lon:.4f}")
    
    # 使用基于脚本位置的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    n_file = os.path.join(script_dir, "..", "..", "data", "algo0010.25n")
    n_file_z = os.path.join(script_dir, "..", "..", "data", "algo0010.25n.Z")
    
    # 检查文件是否存在
    if not os.path.exists(n_file):
        if os.path.exists(n_file_z):
            n_file = n_file_z
        else:
            print(f"错误: 找不到导航文件: {n_file} 或 {n_file_z}")
            sys.exit(1)
    
    events = analyze_station_visibility(n_file, lat, lon, h, cutoff_angle=30)
    
    print(f"\n找到 {len(events)} 个过顶时段 (高度角 > 30度):")
    print(f"{'卫星':<5} | {'开始时间':<20} | {'持续时长(分)':<10}")
    print("-" * 45)
    
    # 打印前 10 个过顶事件
    for evt in events[:10]:
        print(f"{evt['SatID']:<5} | {evt['Start']} | {evt['Duration_Min']:.1f} min")
        
    # 将事件保存为 JSON 以便前端读取绘制
    import json
    # 处理 datetime 不可序列化问题
    def default_converter(o):
        if isinstance(o, datetime):
            return o.strftime("%Y-%m-%d %H:%M:%S")
    
    # 使用基于脚本位置的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(script_dir, "..", "..", "data", "pass_events.json")
    
    with open(json_path, "w") as f:
        json.dump(events, f, default=default_converter)
    print(f"\n过顶事件已保存至 {json_path}")