# modules_sec/generate_sec_hard.py
"""危峰（Hard）难度掉落 · 兼容入口

三档难度的完整实现在 generate_sec_drops.py（base / rise / peak 共用一套引擎），
这里只保留一个薄入口，避免出现两份实现导致口径分叉。
"""

from modules_sec.generate_sec_drops import export_difficulty_data


def export_sec_hard_data():
    """只生成危峰一档（等价于 export_difficulty_data("peak")）"""
    return export_difficulty_data("peak")


if __name__ == "__main__":
    export_sec_hard_data()
