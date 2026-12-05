# main_sec.py
"""搜打撤 / 弦溯战线（SEC）模式 · 数据整理与自动化上传

菜单按「线上消费方式」组织，而不是按脚本文件组织：

  · 【模块】 [[模块:弦溯战线]] 的 4 个 Data 子页（物品/枪械/配件/防具）
    四张表由四个脚本产出，但线上是同一个模块的四个子页，缺一页主模块就取不到数，
    所以做成一个入口：一次生成、一次同步、一次推送。

  · 【掉落】 三档难度各自的掉落表 + 反向查询
    基点 / 升变 / 危峰各有一套容器与池（组 id 首位 1/2/3），互不通用。
    每档 = 8 分片 + 索引 + 静态表页 + Widget，分片与索引必须同批更新，
    否则前端会按旧索引取错片。三档可单推也可一次推完。

  · 【工坊】 [[战斗模式/弦溯战线/工坊]] 整页 wikitext（六段静态粘贴）
    局外养成系统，版本变动频率低，不走 Lua 模块；页面靠两张工坊模板渲染，
    样式改过就一起推，否则卡片会掉样式。

  · 单项生成保留给调试：只写 data/，不碰线上。
"""

import importlib
import sys
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = SCRIPT_DIR
sys.path.append(PROJECT_ROOT)

from modules_sec.sec_publish import (  # noqa: E402
    export_module_data, export_drops_data, export_workshop_data)

# 单项生成：菜单号 → (说明, modules_sec 模块名, 函数名)
SINGLE_ACTIONS = {
    "1": ("生成物品数据 (SECItem)", "generate_sec_items", "export_sec_items_data"),
    "2": ("生成卡核构筑数据 (SECCard/SECCore)", "generate_sec_cardcore", "export_sec_cardcore_data"),
    "3": ("生成枪械配件数据 (SECAttachment)", "generate_sec_attachments", "export_sec_attachment_data"),
    "4": ("生成枪械数据 (SECWeapon)", "generate_sec_weapons", "export_sec_weapon_data"),
    "5": ("生成防具数据 (SECArmor)", "generate_sec_armor", "export_sec_armor_data"),
    "6": ("生成三档掉落数据 (基点/升变/危峰)", "generate_sec_drops", "export_all_difficulties"),
    "7": ("生成工坊整页数据 (SECWorkshop)", "generate_sec_workshop", "main"),
}

DROP_CHOICES = [
    ("1", "基点（掉落表格 + 掉落图鉴 + 反向查询）", ["base"]),
    ("2", "升变（掉落表格 + 掉落图鉴 + 反向查询）", ["rise"]),
    ("3", "危峰（掉落表格 + 掉落图鉴 + 反向查询）", ["peak"]),
    ("4", "三档全部", ["base", "rise", "peak"]),
]


def _run_single(key):
    label, mod_name, fn_name = SINGLE_ACTIONS[key]
    print("\n>>> %s" % label)
    mod = importlib.import_module("modules_sec." + mod_name)
    getattr(mod, fn_name)()


def single_menu():
    while True:
        print("\n" + "-" * 44)
        print("  单项生成（只写 data/，不推送线上）")
        print("-" * 44)
        for key in sorted(SINGLE_ACTIONS):
            print("%s. %s" % (key, SINGLE_ACTIONS[key][0]))
        print("0. 返回上级")
        print("-" * 44)
        choice = input("请输入对应的数字喵: ").strip()
        if choice == "0":
            return
        if choice in SINGLE_ACTIONS:
            _run_single(choice)
        else:
            print("输入无效，请重新输入喵！")


def drops_menu(dry_run=False):
    title = "推送演练（重新生成 + 比对线上，不写入）" if dry_run else "生成并推送掉落数据"
    while True:
        print("\n" + "-" * 44)
        print("  %s" % title)
        print("-" * 44)
        for key, label, _keys in DROP_CHOICES:
            print("%s. %s" % (key, label))
        print("0. 返回上级")
        print("-" * 44)
        choice = input("请输入对应的数字喵: ").strip()
        if choice == "0":
            return
        hit = [c for c in DROP_CHOICES if c[0] == choice]
        if hit:
            export_drops_data(hit[0][2], dry_run=dry_run)
        else:
            print("输入无效，请重新输入喵！")


def dryrun_menu():
    """只在线上读、只比对，不写任何页面；也不更新 main/ 本地镜像。"""
    while True:
        print("\n" + "-" * 44)
        print("  推送演练（只比对差异，不写入）")
        print("-" * 44)
        print("1. 模块:弦溯战线（4 张 Data 子页）")
        print("2. 掉落（可再选档位）")
        print("3. 工坊（整页 + 2 张模板）")
        print("0. 返回上级")
        print("-" * 44)
        choice = input("请输入对应的数字喵: ").strip()
        if choice == "0":
            return
        if choice == "1":
            export_module_data(dry_run=True)
        elif choice == "2":
            drops_menu(dry_run=True)
        elif choice == "3":
            export_workshop_data(dry_run=True)
        else:
            print("输入无效，请重新输入喵！")


MAIN_ITEMS = [
    ("1", "【模块】生成并推送 模块:弦溯战线 数据（物品/枪械/配件/防具）"),
    ("2", "【掉落】生成并推送 三档掉落表 + 掉落图鉴 + 反向查询（基点/升变/危峰）"),
    ("3", "【工坊】生成并推送 战斗模式/弦溯战线/工坊（整页 + 工坊模板）"),
    ("4", "单项生成（不推送）"),
    ("5", "推送演练（只比对差异）"),
]


def main_menu():
    while True:
        print("\n" + "=" * 46)
        print("  WIKI 数据整理与自动化上传工具 · 搜打撤模式")
        print("=" * 46)
        for key, label in MAIN_ITEMS:
            print("%s. %s" % (key, label))
        print("0. 退出程序")
        print("=" * 46)

        choice = input("请输入对应的数字执行任务喵: ").strip()

        if choice == "0":
            print("再见喵！")
            break
        if choice == "1":
            export_module_data()
        elif choice == "2":
            drops_menu()
        elif choice == "3":
            export_workshop_data()
        elif choice == "4":
            single_menu()
        elif choice == "5":
            dryrun_menu()
        else:
            print("输入无效，请重新输入喵！")


if __name__ == "__main__":
    main_menu()
