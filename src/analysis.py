"""
模块名称: 精度分析模块 (core/analysis.py)
功能描述: 
    1. 联合调用 Broadcast Ephemeris 和 SP3 Parser。
    2. 在 SP3 给定的时间点，计算广播星历位置。
    3. 计算互差 (dX, dY, dZ) 和 3D RMS。
    4. 生成 CSV 报告供 Web 端展示。
"""

import sys
import os
import numpy as np
import pandas as pd
from datetime import timedelta

# 确保能导入同级模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.ephemeris import RinexNavParser
from core.sp3_parser import SP3Parser
from core.utils import decompress_z_file

def calculate_orbit_errors(nav_file, sp3_file):
    """
    计算轨道误差
    Returns:
        DataFrame: 包含 Time, SatID, dX, dY, dZ, 3D_Error
    """
    # 1. 解析广播星历 (N文件)
    print(">>> 开始解析广播星历...")
    # 自动解压处理
    if nav_file.endswith('.Z'):
        nav_file = decompress_z_file(nav_file)
    
    nav_parser = RinexNavParser(nav_file)
    nav_parser.parse()
    
    # 2. 解析精密星历 (SP3文件)
    print(">>> 开始解析精密星历...")
    sp3_parser = SP3Parser(sp3_file)
    sp3_data = sp3_parser.parse()
    
    error_records = []
    
    # 3. 逐历元、逐卫星对比
    print(">>> 开始计算误差 (这可能需要几秒钟)...")
    
    sorted_epochs = sorted(sp3_data.keys())
    
    for current_time in sorted_epochs:
        sp3_sats = sp3_data[current_time]
        
        for sat_id, sp3_pos in sp3_sats.items():
            # 获取对应的广播星历对象
            orb = nav_parser.get_orbit(sat_id, current_time)
            
            if orb:
                # 使用广播星历计算该时刻位置
                try:
                    # 广播星历计算出的坐标 (X_b, Y_b, Z_b)
                    bx, by, bz = orb.calculate_position(current_time)
                    b_pos = np.array([bx, by, bz])
                    
                    # 计算偏差 (广播 - 精密)
                    diff = b_pos - sp3_pos
                    
                    # 计算 3D 距离误差
                    error_3d = np.linalg.norm(diff)
                    
                    # 记录结果
                    error_records.append({
                        'Time': current_time,
                        'SatID': sat_id,
                        'dX': diff[0],
                        'dY': diff[1],
                        'dZ': diff[2],
                        '3D_Error': error_3d
                    })
                except Exception as e:
                    # print(f"计算错误 {sat_id} at {current_time}: {e}")
                    pass
    
    # 转换为 DataFrame 方便统计
    df = pd.DataFrame(error_records)
    return df

def generate_accuracy_report(df):
    """
    生成精度统计报告 (RMS)
    """
    if df.empty:
        print("无数据进行分析。")
        return None

    print("\n" + "="*40)
    print("   GNSS 广播星历精度评估报告 (vs IGS SP3)")
    print("="*40)
    
    # 按卫星统计 RMS
    # RMS = sqrt(mean(x^2))
    rms_stats = df.groupby('SatID')['3D_Error'].apply(lambda x: np.sqrt(np.mean(x**2)))
    
    print(f"{'卫星号':<10} | {'3D RMS (m)':<15}")
    print("-" * 30)
    for sat_id, rms in rms_stats.items():
        print(f"{sat_id:<10} | {rms:.4f}")
        
    total_rms = np.sqrt(np.mean(df['3D_Error']**2))
    print("-" * 30)
    print(f"整体平均 RMS: {total_rms:.4f} 米")
    print("="*40)
    
    # 保存结果到 CSV，供 Web 界面读取绘图
    # 使用基于脚本位置的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    output_path = os.path.join(script_dir, "..", "..", "data", "accuracy_results.csv")
        
    df.to_csv(output_path, index=False)
    print(f"\n详细误差数据已保存至: {output_path}")
    
    return rms_stats

# --- 主运行入口 ---
if __name__ == "__main__":
    # 使用基于脚本位置的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    n_file = os.path.join(script_dir, "..", "..", "data", "algo0010.25n.Z")
    sp3_file = os.path.join(script_dir, "..", "..", "data", "IGS0OPSFIN_20250010000_01D_15M_ORB.SP3")
    
    # 检查文件是否存在
    if not os.path.exists(sp3_file):
        print(f"错误: 找不到 SP3 文件: {sp3_file}")
    else:
        df_errors = calculate_orbit_errors(n_file, sp3_file)
        generate_accuracy_report(df_errors)