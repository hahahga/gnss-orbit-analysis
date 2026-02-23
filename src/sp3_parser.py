"""
模块名称: SP3 精密星历解析器 (core/sp3_parser.py)
功能描述: 读取 IGS .sp3 文件，提取卫星在特定历元的精密坐标(X, Y, Z)。
          SP3 坐标通常为地心地固坐标系 (ECEF)，单位为公里，需转换为米。
"""

import datetime
import numpy as np
import os

class SP3Parser:
    def __init__(self, filepath):
        self.filepath = filepath
        # 数据结构: { time_obj: { 'G01': [x, y, z], 'G02': [x, y, z]... } }
        self.epoch_data = {} 

    def parse(self):
        """解析 SP3 文件并存储到内存"""
        try:
            with open(self.filepath, 'r') as f:
                lines = f.readlines()
        except FileNotFoundError:
            print(f"[Error] 找不到文件: {self.filepath}")
            return {}

        current_time = None
        
        for line in lines:
            if line.startswith('*'):
                # 解析时间行，例如: * 2025  1  1  0  0  0.00000000
                try:
                    parts = line.split()
                    year = int(parts[1])
                    month = int(parts[2])
                    day = int(parts[3])
                    hour = int(parts[4])
                    minute = int(parts[5])
                    second = float(parts[6])
                    current_time = datetime.datetime(year, month, day, hour, minute, int(second))
                    self.epoch_data[current_time] = {}
                except ValueError:
                    continue
            
            elif line.startswith('P'):
                # 解析位置行，例如: PG01  15931.689402   2160.462672  21149.136216 ...
                if current_time is None:
                    continue
                
                # 提取卫星ID (如 G01)
                # 有些 SP3 格式紧凑，需按列读取，有些空格分隔
                # 这里采用分割处理，兼容性较好
                parts = line.split()
                sat_id = parts[0][1:] # 去掉 'P'，得到 'G01'
                
                # 只要 GPS 卫星 (以 G 开头)
                if not sat_id.startswith('G'):
                    continue
                
                try:
                    # 读取坐标 (km -> m)
                    x = float(parts[1]) * 1000.0
                    y = float(parts[2]) * 1000.0
                    z = float(parts[3]) * 1000.0
                    
                    # 999999.999999 通常代表坏值/无数据
                    if abs(x) > 200000000: 
                        continue

                    self.epoch_data[current_time][sat_id] = np.array([x, y, z])
                except (ValueError, IndexError):
                    continue
        
        print(f"[SP3 Parser] 解析完成，共 {len(self.epoch_data)} 个历元数据。")
        return self.epoch_data

# --- 测试代码 ---
if __name__ == "__main__":
    # 使用基于脚本位置的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    sp3_file = os.path.join(script_dir, "..", "..", "data", "IGS0OPSFIN_20250010000_01D_15M_ORB.SP3")
    parser = SP3Parser(sp3_file)
    data = parser.parse()
    
    # 打印第一个历元的第一个卫星数据
    if data:
        first_epoch = list(data.keys())[0]
        print(f"测试历元: {first_epoch}")
        print(f"包含卫星数: {len(data[first_epoch])}")
        print(f"G01 坐标 (m): {data[first_epoch].get('G01')}")