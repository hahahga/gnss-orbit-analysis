import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
from datetime import datetime, timedelta
import os
from PIL import Image
from urllib.request import urlopen
from io import BytesIO
import matplotlib
import matplotlib.font_manager as fm

# ==================== 字体设置（必须在所有绘图前设置）====================
plt.rcParams['font.sans-serif'] = ['SimHei']  # 用来正常显示中文标签
plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号

# ==================== 常量定义 ====================
MU = 3.986005e14  # 地球引力常数 m^3/s^2
OMEGA_E = 7.2921151467e-5  # 地球自转角速度 rad/s
A_EARTH = 6378137.0  # 地球长半轴 m
E2_EARTH = 6.69437999014e-3  # 地球偏心率平方

# 南宁市坐标（度、度、米）
NANNING_LON = 108 + 19/60 + 12/3600
NANNING_LAT = 22 + 49/60 + 26/3600
NANNING_H = 0.0

# 固定文件路径
BROADCAST_FILE = r"e:\1Python1\测绘程序设计\2319070225余有海测绘程序设计\GNSS_Orbit_CourseWork\data\algo0010.25n"
SP3_FILE = r"e:\1Python1\测绘程序设计\2319070225余有海测绘程序设计\GNSS_Orbit_CourseWork\data\IGS0OPSFIN_20250010000_01D_15M_ORB.SP3"
OUTPUT_DIR = r"e:\1Python1\测绘程序设计\2319070225余有海测绘程序设计\GNSS_Orbit_CourseWork"

# ==================== 坐标转换函数 ====================

def blh2ecef(lat_deg, lon_deg, h):
    """大地坐标转ECEF坐标"""
    lat = np.radians(lat_deg)
    lon = np.radians(lon_deg)
    N = A_EARTH / np.sqrt(1 - E2_EARTH * np.sin(lat)**2)
    X = (N + h) * np.cos(lat) * np.cos(lon)
    Y = (N + h) * np.cos(lat) * np.sin(lon)
    Z = (N * (1 - E2_EARTH) + h) * np.sin(lat)
    return X, Y, Z

def ecef2enu(x, y, z, lat0_deg, lon0_deg, h0):
    """ECEF坐标转站心ENU坐标"""
    x0, y0, z0 = blh2ecef(lat0_deg, lon0_deg, h0)
    dx, dy, dz = x - x0, y - y0, z - z0
    lat0 = np.radians(lat0_deg)
    lon0 = np.radians(lon0_deg)
    e = -np.sin(lon0) * dx + np.cos(lon0) * dy
    n = -np.sin(lat0) * np.cos(lon0) * dx - np.sin(lat0) * np.sin(lon0) * dy + np.cos(lat0) * dz
    u = np.cos(lat0) * np.cos(lon0) * dx + np.cos(lat0) * np.sin(lon0) * dy + np.sin(lat0) * dz
    return e, n, u

def compute_elevation_azimuth(x, y, z, lat0_deg, lon0_deg, h0):
    """计算卫星高度角和方位角"""
    e, n, u = ecef2enu(x, y, z, lat0_deg, lon0_deg, h0)
    distance = np.sqrt(e**2 + n**2 + u**2)
    if distance == 0:
        return 0, 0
    elevation = np.degrees(np.arcsin(u / distance))
    azimuth = np.degrees(np.arctan2(e, n))
    if azimuth < 0:
        azimuth += 360
    return elevation, azimuth

# ==================== 开普勒方程求解 ====================

def kepler_equation_solver(M, e, tol=1e-10, max_iter=100):
    """用迭代法解开普勒方程"""
    E = M
    for _ in range(max_iter):
        E_new = M + e * np.sin(E)
        if abs(E_new - E) < tol:
            return E_new
        E = E_new
    return E

# ==================== 广播星历解析 ====================

def parse_broadcast_ephemeris(file_path):
    """解析RINEX导航文件"""
    eph_data = {}
    
    if not os.path.exists(file_path):
        print(f"错误：文件不存在 - {file_path}")
        return eph_data
    
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
    except Exception as e:
        print(f"读取文件失败: {e}")
        return eph_data
    
    print(f"文件总行数: {len(lines)}")
    
    # 跳过文件头
    header_end = 0
    for i, line in enumerate(lines):
        if 'END OF HEADER' in line:
            header_end = i + 1
            print(f"文件头结束于第 {header_end} 行")
            break
    
    if header_end == 0:
        print("警告：未找到 'END OF HEADER'，从第一行开始解析")
        header_end = 0
    
    idx = header_end
    parsed_count = 0
    
    while idx + 7 < len(lines):
        line0 = lines[idx]
        
        if len(line0) < 23:
            idx += 1
            continue
        
        # 提取卫星PRN
        prn = line0[0:2].strip()
        
        if not prn:
            idx += 1
            continue
        
        try:
            # 解析时间（RINEX 2.x格式：两位年份）
            year = int(line0[3:5])
            if year < 80:
                year += 2000
            else:
                year += 1900
            
            month = int(line0[6:8])
            day = int(line0[9:11])
            hour = int(line0[12:14])
            minute = int(line0[15:17])
            second = float(line0[18:22])
            
            toc = datetime(year, month, day, hour, minute, int(second))
            
            params = {}
            
            # 第1行：时钟参数
            params['af0'] = float(line0[22:41].replace('D', 'E').replace('d', 'e'))
            params['af1'] = float(line0[41:60].replace('D', 'E').replace('d', 'e'))
            params['af2'] = float(line0[60:79].replace('D', 'E').replace('d', 'e'))
            
            # 第2行：轨道参数
            line1 = lines[idx + 1]
            params['IODE'] = float(line1[3:22].replace('D', 'E').replace('d', 'e'))
            params['Crs'] = float(line1[22:41].replace('D', 'E').replace('d', 'e'))
            params['delta_n'] = float(line1[41:60].replace('D', 'E').replace('d', 'e'))
            params['M0'] = float(line1[60:79].replace('D', 'E').replace('d', 'e'))
            
            # 第3行
            line2 = lines[idx + 2]
            params['Cuc'] = float(line2[3:22].replace('D', 'E').replace('d', 'e'))
            params['e'] = float(line2[22:41].replace('D', 'E').replace('d', 'e'))
            params['Cus'] = float(line2[41:60].replace('D', 'E').replace('d', 'e'))
            params['sqrt_a'] = float(line2[60:79].replace('D', 'E').replace('d', 'e'))
            
            # 第4行
            line3 = lines[idx + 3]
            params['toe'] = float(line3[3:22].replace('D', 'E').replace('d', 'e'))
            params['Cic'] = float(line3[22:41].replace('D', 'E').replace('d', 'e'))
            params['OMEGA'] = float(line3[41:60].replace('D', 'E').replace('d', 'e'))
            params['Cis'] = float(line3[60:79].replace('D', 'E').replace('d', 'e'))
            
            # 第5行
            line4 = lines[idx + 4]
            params['i0'] = float(line4[3:22].replace('D', 'E').replace('d', 'e'))
            params['Crc'] = float(line4[22:41].replace('D', 'E').replace('d', 'e'))
            params['omega'] = float(line4[41:60].replace('D', 'E').replace('d', 'e'))
            params['OMEGA_DOT'] = float(line4[60:79].replace('D', 'E').replace('d', 'e'))
            
            # 第6行
            line5 = lines[idx + 5]
            params['IDOT'] = float(line5[3:22].replace('D', 'E').replace('d', 'e'))
            
            params['toc'] = toc
            
            # 添加到字典
            if prn not in eph_data:
                eph_data[prn] = []
            eph_data[prn].append(params)
            
            parsed_count += 1
            idx += 8
            
        except Exception as e:
            idx += 1
            continue
    
    print(f"成功解析 {parsed_count} 条星历记录，共 {len(eph_data)} 颗卫星")
    if eph_data:
        print(f"卫星列表: {list(eph_data.keys())[:10]}...")
    
    return eph_data

# ==================== 卫星位置计算 ====================

def calculate_satellite_position(params, t):
    """根据广播星历参数计算卫星ECEF坐标"""
    toc = params['toc']
    dt = (t - toc).total_seconds()
    
    # 轨道参数
    a = params['sqrt_a'] ** 2
    e = params['e']
    M0 = params['M0']
    delta_n = params['delta_n']
    omega = params['omega']
    OMEGA0 = params['OMEGA']
    i0 = params['i0']
    OMEGA_DOT = params['OMEGA_DOT']
    IDOT = params['IDOT']
    
    # 摄动改正参数
    Cuc = params['Cuc']
    Cus = params['Cus']
    Crc = params['Crc']
    Crs = params['Crs']
    Cic = params['Cic']
    Cis = params['Cis']
    
    # 计算平均角速度
    n0 = np.sqrt(MU / a**3)
    n = n0 + delta_n
    
    # 计算平近点角
    M = M0 + n * dt
    
    # 解开普勒方程得到偏近点角
    E = kepler_equation_solver(M, e)
    
    # 计算真近点角
    sin_nu = (np.sqrt(1 - e**2) * np.sin(E)) / (1 - e * np.cos(E))
    cos_nu = (np.cos(E) - e) / (1 - e * np.cos(E))
    nu = np.arctan2(sin_nu, cos_nu)
    
    # 计算升交距角
    Phi = nu + omega
    
    # 摄动改正
    delta_u = Cuc * np.cos(2 * Phi) + Cus * np.sin(2 * Phi)
    delta_r = Crc * np.cos(2 * Phi) + Crs * np.sin(2 * Phi)
    delta_i = Cic * np.cos(2 * Phi) + Cis * np.sin(2 * Phi)
    
    # 改正后的参数
    u = Phi + delta_u
    r = a * (1 - e * np.cos(E)) + delta_r
    i = i0 + delta_i + IDOT * dt
    
    # 轨道平面内的位置
    x_prime = r * np.cos(u)
    y_prime = r * np.sin(u)
    
    # 升交点赤经
    OMEGA = OMEGA0 + (OMEGA_DOT - OMEGA_E) * dt - OMEGA_E * params['toe']
    
    # 转换到ECEF坐标系
    X = x_prime * np.cos(OMEGA) - y_prime * np.cos(i) * np.sin(OMEGA)
    Y = x_prime * np.sin(OMEGA) + y_prime * np.cos(i) * np.cos(OMEGA)
    Z = y_prime * np.sin(i)
    
    return X, Y, Z

# ==================== SP3精密星历解析 ====================

def parse_sp3(file_path):
    """解析SP3精密星历文件"""
    sp3_data = {}
    
    if not os.path.exists(file_path):
        print(f"警告：文件不存在 - {file_path}")
        return sp3_data
    
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            current_time = None
            for line in f:
                if line.startswith('*'):
                    parts = line.split()
                    if len(parts) < 7:
                        continue
                    year, month, day = int(parts[1]), int(parts[2]), int(parts[3])
                    hour, minute = int(parts[4]), int(parts[5])
                    second = float(parts[6])
                    current_time = datetime(year, month, day, hour, minute, int(second))
                    
                elif line.startswith('P') and current_time:
                    prn = line[1:4].strip()
                    try:
                        x = float(line[4:18].strip()) * 1000  # km转m
                        y = float(line[18:32].strip()) * 1000
                        z = float(line[32:46].strip()) * 1000
                        sp3_data.setdefault(prn, []).append({
                            'time': current_time,
                            'x': x,
                            'y': y,
                            'z': z
                        })
                    except:
                        continue
    except Exception as e:
        print(f"读取SP3文件失败: {e}")
    
    print(f"SP3文件解析完成，共 {len(sp3_data)} 颗卫星")
    
    return sp3_data

# ==================== 地球模型创建 ====================

def load_earth_texture():
    """加载地球纹理图片"""
    try:
        # 尝试从本地加载
        local_path = os.path.join(OUTPUT_DIR, 'earth_texture.jpg')
        if os.path.exists(local_path):
            img = Image.open(local_path)
            print("从本地加载地球纹理")
            return np.array(img)
        
        # 尝试从网络下载
        print("正在下载地球纹理（可能需要几秒钟）...")
        url = 'https://eoimages.gsfc.nasa.gov/images/imagerecords/73000/73909/world.topo.bathy.200412.3x5400x2700.jpg'
        response = urlopen(url, timeout=15)
        img = Image.open(BytesIO(response.read()))
        
        # 调整大小以提高性能
        img = img.resize((1024, 512), Image.LANCZOS)
        img.save(local_path)
        print("地球纹理下载完成并已保存")
        return np.array(img)
    except Exception as e:
        print(f"无法加载地球纹理: {e}，使用纯色球体")
        return None

def create_earth_sphere(ax, texture=None, resolution=50):
    """创建带纹理的地球球体"""
    u = np.linspace(0, 2 * np.pi, resolution)
    v = np.linspace(0, np.pi, resolution)
    x = A_EARTH * np.outer(np.cos(u), np.sin(v))
    y = A_EARTH * np.outer(np.sin(u), np.sin(v))
    z = A_EARTH * np.outer(np.ones(np.size(u)), np.cos(v))
    
    if texture is not None:
        try:
            # 使用纹理贴图
            from matplotlib import cm
            # 将纹理映射到球面
            texture_resized = np.array(Image.fromarray(texture).resize((resolution, resolution)))
            colors = texture_resized / 255.0
            ax.plot_surface(x, y, z, 
                           rstride=1, cstride=1,
                           facecolors=colors,
                           shade=False, alpha=0.9)
        except:
            # 纹理加载失败，使用纯色
            ax.plot_surface(x, y, z, 
                           color='lightblue', 
                           alpha=0.6, 
                           edgecolor='none',
                           shade=True)
    else:
        # 使用纯色
        ax.plot_surface(x, y, z, 
                       color='lightblue', 
                       alpha=0.6, 
                       edgecolor='none',
                       shade=True)
    
    # 添加经纬网格
    for lat in range(-90, 91, 30):
        lat_rad = np.radians(lat)
        circle_x = A_EARTH * np.cos(lat_rad) * np.cos(u)
        circle_y = A_EARTH * np.cos(lat_rad) * np.sin(u)
        circle_z = A_EARTH * np.sin(lat_rad) * np.ones_like(u)
        ax.plot(circle_x, circle_y, circle_z, 'gray', alpha=0.3, linewidth=0.5)
    
    for lon in range(0, 360, 30):
        lon_rad = np.radians(lon)
        circle_x = A_EARTH * np.sin(v) * np.cos(lon_rad)
        circle_y = A_EARTH * np.sin(v) * np.sin(lon_rad)
        circle_z = A_EARTH * np.cos(v)
        ax.plot(circle_x, circle_y, circle_z, 'gray', alpha=0.3, linewidth=0.5)

# ==================== 交互式3D可视化 ====================

def create_interactive_3d_plot(positions, nanning_coords, overpass_idx, selected_prn, 
                               elevations, time_points, visible_indices, errors=None):
    """创建交互式3D可视化"""

    # 创建主窗口
    fig = plt.figure(figsize=(18, 12))
    fig.suptitle(f'卫星 {selected_prn} 轨道三维可视化系统（可拖动旋转）', 
                 fontsize=18, fontweight='bold', y=0.98)
    
    # ========== 3D主视图 ==========
    ax1 = fig.add_subplot(221, projection='3d')
    
    # 加载地球纹理
    print("\n正在创建3D地球模型...")
    earth_texture = load_earth_texture()
    
    # 绘制地球
    create_earth_sphere(ax1, earth_texture, resolution=60)
    
    # 绘制卫星轨迹
    valid = ~np.isnan(positions[:, 0])
    ax1.plot(positions[valid, 0], positions[valid, 1], positions[valid, 2],
            'r-', linewidth=3, label=f'卫星 {selected_prn} 轨道', 
            zorder=10)
    
    # 标注南宁市
    nanning_x, nanning_y, nanning_z = nanning_coords
    ax1.scatter([nanning_x], [nanning_y], [nanning_z],
               color='lime', s=400, marker='*', 
               edgecolors='darkgreen', linewidths=2.5,
               label='南宁市', zorder=15)
    
    # 绘制南宁到地心的连线
    ax1.plot([0, nanning_x], [0, nanning_y], [0, nanning_z],
            'g--', alpha=0.5, linewidth=1.5)
    
    # 标注过顶点
    if overpass_idx is not None:
        ax1.scatter([positions[overpass_idx, 0]], 
                   [positions[overpass_idx, 1]], 
                   [positions[overpass_idx, 2]],
                   color='orange', s=300, marker='o', 
                   edgecolors='red', linewidths=2.5,
                   label='过顶点', zorder=15)
        
        # 绘制过顶点到南宁的连线
        ax1.plot([positions[overpass_idx, 0], nanning_x],
                [positions[overpass_idx, 1], nanning_y],
                [positions[overpass_idx, 2], nanning_z],
                'orange', linestyle='--', linewidth=2.5, alpha=0.8)
    
    # 标注可见轨迹段
    if visible_indices:
        visible_pos = positions[visible_indices]
        ax1.scatter(visible_pos[:, 0], visible_pos[:, 1], visible_pos[:, 2],
                   color='yellow', s=60, alpha=0.7, label='可见时段', zorder=12)
    
    # 设置坐标轴
    ax1.set_xlabel('X (m)', fontsize=12, labelpad=12)
    ax1.set_ylabel('Y (m)', fontsize=12, labelpad=12)
    ax1.set_zlabel('Z (m)', fontsize=12, labelpad=12)
    ax1.set_title('全球视角（可拖动旋转）', fontsize=13, fontweight='bold', pad=15)
    
    # 设置相等的坐标轴比例
    max_range = np.array([positions[valid, 0].max()-positions[valid, 0].min(),
                         positions[valid, 1].max()-positions[valid, 1].min(),
                         positions[valid, 2].max()-positions[valid, 2].min()]).max() / 2.0
    mid_x = (positions[valid, 0].max()+positions[valid, 0].min()) * 0.5
    mid_y = (positions[valid, 1].max()+positions[valid, 1].min()) * 0.5
    mid_z = (positions[valid, 2].max()+positions[valid, 2].min()) * 0.5
    
    ax1.set_xlim(mid_x - max_range, mid_x + max_range)
    ax1.set_ylim(mid_y - max_range, mid_y + max_range)
    ax1.set_zlim(mid_z - max_range, mid_z + max_range)
    
    ax1.legend(loc='upper left', fontsize=10, framealpha=0.9)
    ax1.grid(True, alpha=0.3)
    ax1.view_init(elev=25, azim=45)
    
    # ========== 第二个3D视图 - 侧视图 ==========
    ax2 = fig.add_subplot(222, projection='3d')
    create_earth_sphere(ax2, None, resolution=40)
    ax2.plot(positions[valid, 0], positions[valid, 1], positions[valid, 2],
            'r-', linewidth=2.5, zorder=10)
    ax2.scatter([nanning_x], [nanning_y], [nanning_z],
               color='lime', s=250, marker='*', zorder=15)
    if overpass_idx is not None:
        ax2.scatter([positions[overpass_idx, 0]], 
                   [positions[overpass_idx, 1]], 
                   [positions[overpass_idx, 2]],
                   color='orange', s=200, marker='o', zorder=15)
    ax2.set_xlabel('X (m)', fontsize=11)
    ax2.set_ylabel('Y (m)', fontsize=11)
    ax2.set_zlabel('Z (m)', fontsize=11)
    ax2.set_title('侧视图（可拖动旋转）', fontsize=13, fontweight='bold')
    ax2.view_init(elev=0, azim=0)
    ax2.grid(True, alpha=0.3)
    
    # ========== 高度角时间序列图 ==========
    ax3 = fig.add_subplot(223)
    if elevations:
        time_hours = [(t - time_points[0]).total_seconds() / 3600 
                     for t in time_points[:len(elevations)]]
        ax3.plot(time_hours, elevations, 'b-', linewidth=2.5, label='高度角')
        ax3.axhline(y=30, color='r', linestyle='--', linewidth=2.5, 
                   label='可见阈值 30°', alpha=0.8)
        ax3.fill_between(time_hours, 0, elevations, 
                        where=np.array(elevations) > 30,
                        alpha=0.4, color='green', label='可见时段')
        
        # 标注最大高度角
        max_elev_idx = np.argmax(elevations)
        ax3.scatter(time_hours[max_elev_idx], elevations[max_elev_idx],
                   color='red', s=150, zorder=5, marker='o')
        ax3.annotate(f'最大: {elevations[max_elev_idx]:.1f}°',
                    xy=(time_hours[max_elev_idx], elevations[max_elev_idx]),
                    xytext=(15, 15), textcoords='offset points',
                    fontsize=11, color='red', fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.5', fc='yellow', alpha=0.8),
                    arrowprops=dict(arrowstyle='->', color='red', lw=2))
        
        ax3.set_xlabel('时间 (小时)', fontsize=12, fontweight='bold')
        ax3.set_ylabel('高度角 (度)', fontsize=12, fontweight='bold')
        ax3.set_title(f'卫星在南宁市上空的高度角变化', fontsize=13, fontweight='bold')
        ax3.grid(True, alpha=0.4, linestyle='--')
        ax3.legend(fontsize=11, loc='best')
        ax3.set_ylim(bottom=min(elevations)-5, top=max(elevations)+10)
    
    # ========== 信息面板 ==========
    ax4 = fig.add_subplot(224)
    ax4.axis('off')
    
    info_text = f"""
╔═══════════════════════════════════════════════╗
║          卫星轨道参数与观测信息               ║
╚═══════════════════════════════════════════════╝

【卫星信息】
  ○ 卫星编号: {selected_prn}
  ○ 参考时刻: {time_points[0].strftime('%Y-%m-%d %H:%M:%S')}

【轨道特征】
  ○ 轨道周期: ~12 小时
  ○ 轨道高度: ~20,200 km
  ○ 轨道倾角: ~55°

【南宁市坐标】
  ○ 经度: {NANNING_LON:.6f}°
  ○ 纬度: {NANNING_LAT:.6f}°
  ○ 高程: {NANNING_H:.1f} m
  ○ ECEF-X: {nanning_x:.2f} m
  ○ ECEF-Y: {nanning_y:.2f} m
  ○ ECEF-Z: {nanning_z:.2f} m

【计算统计】
  ○ 计算点数: {len(positions)}
  ○ 有效点数: {np.sum(valid)}"""
    
    if overpass_idx is not None:
        overpass_time = time_points[overpass_idx]
        info_text += f"  ○ 过顶时刻: {overpass_time.strftime('%H:%M:%S')}"
        dist_km = np.linalg.norm(positions[overpass_idx] - np.array([nanning_x, nanning_y, nanning_z])) / 1000
        info_text += f"  ○ 过顶距离: {dist_km:.2f} km"
    
    if visible_indices:
        info_text += f"  ○ 可见点数: {len(visible_indices)}"
        duration = (time_points[visible_indices[-1]] - time_points[visible_indices[0]]).total_seconds() / 60
        info_text += f"  ○ 可见时长: {duration:.1f} 分钟"
        info_text += f"  ○ 首次可见: {time_points[visible_indices[0]].strftime('%H:%M:%S')}"
        info_text += f"  ○ 末次可见: {time_points[visible_indices[-1]].strftime('%H:%M:%S')}"
    if errors is not None and len(errors) > 0:
        info_text += f"\n【精度评估】\n"
        info_text += f"  ○ 平均误差: {np.mean(errors):.2f} m"
        info_text += f"  ○ 最大误差: {np.max(errors):.2f} m"
        info_text += f"  ○ RMS误差: {np.sqrt(np.mean(np.array(errors)**2)):.2f} m"
        info_text += f"  ○ 最大误差: {np.max(errors):.2f} m"
        info_text += f"  ○ RMS误差: {np.sqrt(np.mean(np.array(errors)**2)):.2f} m"

    info_text += "\n操作提示:\n"
    info_text += "  ○ 鼠标左键拖动：旋转视角"
    info_text += "  ○ 鼠标右键拖动：平移视图"
    info_text += "  ○ 滚轮滚动：缩放视图"

    ax4.text(0, 1, info_text, fontsize=10,
             verticalalignment='top', wrap=True,
             bbox=dict(boxstyle='round,pad=0.6', facecolor='wheat', alpha=0.8))

    plt.tight_layout(rect=[0, 0, 1, 0.95])

    plt.show()

# ==================== 主程序 ====================

def main():
    print("=" * 60)
    print("卫星轨道计算与交互式3D可视化程序")
    print("=" * 60)

    # 解析广播星历
    print("\n[1] 解析广播星历文件...")
    broadcast_eph = parse_broadcast_ephemeris(BROADCAST_FILE)
    if not broadcast_eph:
        print("错误：广播星历解析失败，程序终止。")
        return

    # 解析SP3精密星历
    print("\n[2] 解析精密星历文件...")
    sp3_data = parse_sp3(SP3_FILE)
    if not sp3_data:
        print("警告：精密星历解析失败，将跳过精度评估。")

    # 选第一颗卫星
    selected_prn = list(broadcast_eph.keys())[0]
    print(f"\n[3] 选定卫星: {selected_prn}")

    params = broadcast_eph[selected_prn][0]
    toc = params['toc']
    print(f"星历参考时刻: {toc}")

    # 生成计算时间序列(一天内每5分钟)
    time_points = [toc + timedelta(minutes=m) for m in range(0, 1440, 5)]

    print("\n[4] 计算卫星轨道位置...")
    positions = []
    for t in time_points:
        try:
            pos = calculate_satellite_position(params, t)
            positions.append(pos)
        except Exception as e:
            positions.append((np.nan, np.nan, np.nan))
    positions = np.array(positions)

    valid_mask = ~np.isnan(positions[:,0])
    print(f"计算完成，共{len(positions)}个点，有效点数：{np.sum(valid_mask)}")

    # 精度评估
    errors = []
    if sp3_data and selected_prn in sp3_data:
        print("\n[5] 进行精度评估...")
        sp3_pts = sp3_data[selected_prn]
        for idx, t in enumerate(time_points):
            if not valid_mask[idx]:
                continue
            closest = min(sp3_pts, key=lambda x: abs((x['time'] - t).total_seconds()))
            dt_sec = abs((closest['time'] - t).total_seconds())
            if dt_sec < 300:  # 5分钟内才算作有效匹配点
                dx = positions[idx, 0] - closest['x']
                dy = positions[idx, 1] - closest['y']
                dz = positions[idx, 2] - closest['z']
                errors.append(np.sqrt(dx*dx + dy*dy + dz*dz))
        if errors:
            print(f"平均误差: {np.mean(errors):.2f} m")
            print(f"最大误差: {np.max(errors):.2f} m")
        else:
            print("未匹配到有效精密星历点，无法计算误差。")
    else:
        print("跳过精度评估。")

    # 计算南宁市ECEF坐标
    nanning_x, nanning_y, nanning_z = blh2ecef(NANNING_LAT, NANNING_LON, NANNING_H)
    nanning_coords = (nanning_x, nanning_y, nanning_z)

    # 计算过顶点和可见时段(高度角>30°)
    elevations = []
    visible_indices = []
    min_dist = np.inf
    overpass_idx = None

    for idx, pos in enumerate(positions):
        if not valid_mask[idx]:
            elevations.append(np.nan)
            continue
        elev, _ = compute_elevation_azimuth(pos[0], pos[1], pos[2], NANNING_LAT, NANNING_LON, NANNING_H)
        elevations.append(elev)
        dist = np.linalg.norm(np.array(pos) - np.array(nanning_coords))
        if dist < min_dist:
            min_dist = dist
            overpass_idx = idx
        if elev > 30:
            visible_indices.append(idx)

    print(f"\n[6] 过顶时间：{time_points[overpass_idx]}，最小距离 {min_dist/1000:.2f} km")
    print(f"可见时段点数：{len(visible_indices)}")

    # 生成交互式3D可视化
    create_interactive_3d_plot(positions, nanning_coords, overpass_idx, selected_prn,
                               elevations, time_points, visible_indices,
                               errors if errors else None)

if __name__ == "__main__":
    main()