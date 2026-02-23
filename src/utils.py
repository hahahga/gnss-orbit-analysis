"""
模块名称: 通用工具模块 (core/utils.py)
功能描述: 提供文件解压、路径处理等通用功能。特别是处理 GNSS 常见的 .Z 压缩格式。
作者: 余有海
"""

import os
from pathlib import Path
import unlzw3  # 专门用于处理 .Z 文件 (Unix Compress)

def decompress_z_file(input_path, output_path=None):
    """
    解压 .Z 格式文件 (Lempel-Ziv-Welch 算法)。
    
    Args:
        input_path (str): 压缩文件的路径 (如 'data/algo0010.25n.Z')
        output_path (str, optional): 输出文件路径。如果不填，默认去掉 .Z 后缀。
        
    Returns:
        str: 解压后的文件绝对路径
    """
    input_file = Path(input_path)
    
    if not input_file.exists():
        raise FileNotFoundError(f"找不到文件: {input_path}")

    # 如果未指定输出路径，默认去掉后缀
    if output_path is None:
        if input_file.suffix == '.Z':
            output_path = input_file.with_suffix('')
        else:
            output_path = input_file.with_name(input_file.name + "_uncompressed")
    
    output_file = Path(output_path)

    # 如果目标文件已存在，直接返回路径（避免重复解压）
    if output_file.exists():
        print(f"[Info] 文件已存在，跳过解压: {output_file}")
        return str(output_file)

    print(f"[Process] 正在解压: {input_file} -> {output_file} ...")
    
    try:
        # 读取压缩二进制数据
        compressed_data = input_file.read_bytes()
        # 解压
        uncompressed_data = unlzw3.unlzw(compressed_data)
        # 写入新文件
        output_file.write_bytes(uncompressed_data)
        print(f"[Success] 解压成功！")
        return str(output_file)
        
    except Exception as e:
        print(f"[Error] 解压失败: {e}")
        raise e

# --- 测试代码 ---
if __name__ == "__main__":
    # 使用基于脚本位置的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    sample_z = os.path.join(script_dir, "..", "data", "algo0010.25n.Z")
    
    # 检查是否有这个文件进行测试
    if os.path.exists(sample_z):
        try:
            final_path = decompress_z_file(sample_z)
            print(f"纯文本文件路径: {final_path}")
        except Exception as e:
            print("请检查是否安装了 unlzw3 库: pip install unlzw3")
    else:
        print(f"请先将 algo0010.25n.Z 放入 data 文件夹中进行测试。")