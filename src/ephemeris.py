"""
模块名称: GNSS 广播星历解算核心模块
功能描述: 读取 RINEX 2.x/3.x 导航电文，利用开普勒轨道参数计算卫星 ECEF 坐标。
作者: 余有海
日期: 2025-12-2
"""

import math
import numpy as np
import os
from datetime import datetime, timedelta

# --- WGS84 坐标系常数定义 ---
GM = 3.986005e14        # 地球引力常数 (m^3/s^2)
OMEGA_E = 7.2921151467e-5 # 地球自转角速度 (rad/s)
C = 2.99792458e8        # 光速 (m/s)

class SatelliteOrbit:
    """
    存储单颗卫星的广播星历参数，并提供位置计算方法。
    """
    def __init__(self, prn, epoch, params):
        self.prn = prn              # 卫星号 (e.g., 'G01')
        self.toc = epoch            # 参考时刻 (Time of Clock)
        
        # 解析参数字典 (对应 RINEX 文件中的数据块)
        # 命名参考 GPS ICD 文档
        self.a0 = params.get('SV_Clock_Bias', 0.0)      # 钟差 (s)
        self.a1 = params.get('SV_Clock_Drift', 0.0)     # 钟漂 (s/s)
        self.a2 = params.get('SV_Clock_Drift_Rate', 0.0)# 钟漂率 (s/s^2)
        
        self.iode = params.get('IODE', 0.0)             # 数据星历标识
        self.crs = params.get('Crs', 0.0)               # 轨道半径的正弦调和改正项 (m)
        self.delta_n = params.get('Delta_n', 0.0)       # 平均角速度改正值 (rad/s)
        self.m0 = params.get('M0', 0.0)                 # 参考时刻平近点角 (rad)
        
        self.cuc = params.get('Cuc', 0.0)               # 升交点角距的余弦调和改正项 (rad)
        self.e = params.get('Eccentricity', 0.0)        # 轨道偏心率
        self.cus = params.get('Cus', 0.0)               # 升交点角距的正弦调和改正项 (rad)
        self.sqrt_a = params.get('Sqrt_A', 0.0)         # 长半轴平方根 (sqrt(m))
        
        self.toe = params.get('Toe', 0.0)               # 星历参考时刻 (GPS周内秒)
        self.cic = params.get('Cic', 0.0)               # 轨道倾角的余弦调和改正项 (rad)
        self.omega_0 = params.get('Omega0', 0.0)        # 参考时刻升交点赤经 (rad)
        self.cis = params.get('Cis', 0.0)               # 轨道倾角的正弦调和改正项 (rad)
        
        self.i0 = params.get('i0', 0.0)                 # 参考时刻轨道倾角 (rad)
        self.crc = params.get('Crc', 0.0)               # 轨道半径的余弦调和改正项 (m)
        self.omega = params.get('omega', 0.0)           # 近地点角距 (rad)
        self.omega_dot = params.get('Omega_dot', 0.0)   # 升交点赤经变化率 (rad/s)
        
        self.idot = params.get('IDOT', 0.0)             # 轨道倾角变化率 (rad/s)
        
        # 辅助计算变量
        self.A = self.sqrt_a ** 2                       # 长半轴 a
        self.n0 = math.sqrt(GM / (self.A ** 3))         # 平均角速度 n0

    def calculate_position(self, query_time):
        """
        计算指定时刻卫星的 ECEF 坐标。
        
        Args:
            query_time (datetime): 需要计算的时刻 (UTC)
            
        Returns:
            tuple: (x, y, z) 单位: 米
        """
        # 1. 计算观测时刻 t 与星历参考时刻 toe 的时间差 tk
        # 注意：这里需要处理 GPS 周跨越的问题，但在短期课程设计中通常假设在同一周
        # 将 query_time 转为 GPS 周内秒 (简化处理，假设输入已经是 GPS 时间或接近)
        # 实际工程中需要完整的 TimeSystem 转换，这里简化为秒数差
        
        # 计算时间差 (注意：简单相减可能存在跨天问题，严谨做法需转为 GPS 周+秒)
        # 为了课程设计简便，我们假设 query_time 与 self.toc 在同一天或附近
        # 计算两个 datetime 对象的总秒数差
        time_diff = (query_time - self.toc).total_seconds()
        
        # t 是当前时刻的周内秒。这里利用 toe 是周内秒，加上时间差
        t = self.toe + time_diff
        
        tk = t - self.toe
        
        # 处理跨周问题 (tk > 302400 或 tk < -302400)
        if tk > 302400:
            tk -= 604800
        elif tk < -302400:
            tk += 604800

        # 2. 计算平均角速度 n
        n = self.n0 + self.delta_n

        # 3. 计算平近点角 Mk
        mk = self.m0 + n * tk

        # 4. 迭代求解开普勒方程，计算偏近点角 Ek
        # M = E - e * sin(E)
        ek = mk  # 初始值
        for _ in range(10): # 通常 3-5 次迭代即可收敛
            ek_old = ek
            ek = mk + self.e * math.sin(ek)
            if abs(ek - ek_old) < 1e-12:
                break

        # 5. 计算真近点角 vk
        sin_v = (math.sqrt(1 - self.e**2) * math.sin(ek)) / (1 - self.e * math.cos(ek))
        cos_v = (math.cos(ek) - self.e) / (1 - self.e * math.cos(ek))
        vk = math.atan2(sin_v, cos_v)

        # 6. 计算升交点角距 phik
        phi_k = vk + self.omega

        # 7. 计算二阶调和项改正
        sin_2phi = math.sin(2 * phi_k)
        cos_2phi = math.cos(2 * phi_k)

        delta_u = self.cus * sin_2phi + self.cuc * cos_2phi # 纬度幅角改正
        delta_r = self.crs * sin_2phi + self.crc * cos_2phi # 径向距离改正
        delta_i = self.cis * sin_2phi + self.cic * cos_2phi # 轨道倾角改正

        # 8. 计算校正后的升交点角距 uk、径向距离 rk、轨道倾角 ik
        uk = phi_k + delta_u
        rk = self.A * (1 - self.e * math.cos(ek)) + delta_r
        ik = self.i0 + self.idot * tk + delta_i

        # 9. 计算轨道平面内的坐标 (x', y')
        x_prime = rk * math.cos(uk)
        y_prime = rk * math.sin(uk)

        # 10. 计算校正后的升交点赤经 Omega_k
        # 注意：这里包含了地球自转改正 (OMEGA_E * tk) 和 (OMEGA_E * toe)
        # 公式: Omega_k = Omega_0 + (Omega_dot - OMEGA_E) * tk - OMEGA_E * toe
        omega_k = self.omega_0 + (self.omega_dot - OMEGA_E) * tk - OMEGA_E * self.toe

        # 11. 转换到地心地固坐标系 (ECEF)
        x = x_prime * math.cos(omega_k) - y_prime * math.cos(ik) * math.sin(omega_k)
        y = x_prime * math.sin(omega_k) + y_prime * math.cos(ik) * math.cos(omega_k)
        z = y_prime * math.sin(ik)

        return x, y, z

class RinexNavParser:
    """
    简易 RINEX 2.x 导航文件解析器
    """
    def __init__(self, filepath):
        self.filepath = filepath
        self.orbits = [] # 存储解析出的 SatelliteOrbit 对象列表

    def parse(self):
        """读取文件并解析所有星历块"""
        with open(self.filepath, 'r') as f:
            lines = f.readlines()

        # 跳过 Header (直到 END OF HEADER)
        header_end_idx = 0
        for i, line in enumerate(lines):
            if "END OF HEADER" in line:
                header_end_idx = i + 1
                break
        
        data_lines = lines[header_end_idx:]
        
        # RINEX 2.x 导航文件通常每颗卫星占用 8 行数据
        # 第1行: PRN, 时间, 钟差等
        # 第2-8行: 广播轨道参数
        
        i = 0
        while i < len(data_lines):
            line = data_lines[i].strip()
            if not line: 
                i += 1
                continue
                
            try:
                # 解析第1行 (PRN Epoch SV_Clock)
                # 示例: 20 25  1  1  0  0  0.0-4.9391029775D-04-3.4106051316D-12 0.0000000000D+00
                # PRN可能是 '20' 或 'G20'，需处理
                prn_str = data_lines[i][0:2].replace('G', '').strip()
                prn = f"G{int(prn_str):02d}"
                
                # 解析时间 (年 月 日 时 分 秒)
                # 注意：年份通常是 2 位数，需要加 2000 (假设是2000年后)
                year = int(data_lines[i][3:5]) + 2000
                month = int(data_lines[i][6:8])
                day = int(data_lines[i][9:11])
                hour = int(data_lines[i][12:14])
                minute = int(data_lines[i][15:17])
                second = float(data_lines[i][17:22])
                epoch = datetime(year, month, day, hour, minute, int(second))
                
                # 读取后续数值。RINEX 2.x 数据紧凑，每行通常 4 个浮点数，格式为 D 科学计数法
                # 需要将 'D' 替换为 'E' 以便 Python float() 解析
                def parse_float(val_str):
                    return float(val_str.lower().replace('d', 'e'))

                # 提取第1行的钟差数据
                # 第1行剩余部分: Clock Bias, Clock Drift, Clock Drift Rate
                row1 = data_lines[i][22:].rstrip()
                # 切片读取，每 19 个字符为一个数值
                clock_bias = parse_float(row1[0:19])
                clock_drift = parse_float(row1[19:38])
                clock_rate = parse_float(row1[38:57])

                # 读取接下来的 7 行 (每行最多 4 个参数)
                params = {
                    'SV_Clock_Bias': clock_bias,
                    'SV_Clock_Drift': clock_drift,
                    'SV_Clock_Drift_Rate': clock_rate
                }
                
                # 定义参数顺序 (参考 RINEX 2.10 标准)
                keys = [
                    ['IODE', 'Crs', 'Delta_n', 'M0'],             # Line 2
                    ['Cuc', 'Eccentricity', 'Cus', 'Sqrt_A'],     # Line 3
                    ['Toe', 'Cic', 'Omega0', 'Cis'],              # Line 4
                    ['i0', 'Crc', 'omega', 'Omega_dot'],          # Line 5
                    ['IDOT', 'L2_Codes', 'GPS_Week', 'L2_P'],     # Line 6
                    ['SV_Acc', 'SV_Health', 'TGD', 'IODC'],       # Line 7
                    ['Tx_Time', 'Fit_Int']                        # Line 8 (可能不满)
                ]
                
                current_line_idx = i + 1
                for row_keys in keys:
                    if current_line_idx >= len(data_lines): break
                    line_content = data_lines[current_line_idx][3:].rstrip() # 跳过前3个空白字符
                    for k_idx, key in enumerate(row_keys):
                        start = k_idx * 19
                        end = start + 19
                        if start < len(line_content):
                            val_str = line_content[start:end].strip()
                            if val_str:
                                params[key] = parse_float(val_str)
                    current_line_idx += 1
                
                # 创建卫星对象
                orb = SatelliteOrbit(prn, epoch, params)
                self.orbits.append(orb)
                
                # 移动到下一颗卫星数据块 (1行头 + 7行数据)
                i += 8
                
            except Exception as e:
                # print(f"Error parsing line {i}: {e}")
                i += 1 # 出错尝试跳过一行
                continue
                
        return self.orbits

    def get_orbit(self, prn, time):
        """
        获取指定卫星在指定时刻最接近的星历对象。
        简单逻辑：寻找 Toe 与 time 差值最小的星历。
        """
        best_orb = None
        min_diff = float('inf')
        
        for orb in self.orbits:
            if orb.prn == prn:
                # 计算时间差 (abs秒)
                diff = abs((time - orb.toc).total_seconds())
                if diff < min_diff:
                    min_diff = diff
                    best_orb = orb
                    
        return best_orb

import os

# --- 测试代码 ---
if __name__ == "__main__":
    # 使用基于脚本位置的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    filepath = os.path.join(script_dir, "..", "..", "data", "algo0010.25n")
    
    # 1. 实例化解析器
    parser = RinexNavParser(filepath)
    print("正在解析 RINEX 文件...")
    satellites = parser.parse()
    print(f"解析完成，共读取到 {len(satellites)} 个星历数据块。")
    
    if len(satellites) > 0:
        # 2. 测试计算：选择第一颗卫星
        test_sat = satellites[0]
        test_time = test_sat.toc # 使用参考时刻进行自测
        
        x, y, z = test_sat.calculate_position(test_time)
        
        print("-" * 30)
        print(f"卫星: {test_sat.prn}")
        print(f"时刻: {test_time}")
        print(f"广播星历计算坐标 (ECEF):")
        print(f"X = {x:15.4f} m")
        print(f"Y = {y:15.4f} m")
        print(f"Z = {z:15.4f} m")
        print("-" * 30)
    else:
        print("未解析到卫星数据，请检查文件路径或格式。")