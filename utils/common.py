import sys
import json
import os
import re
import mwclient
import time
import rookiepy
import shutil
import cloudscraper
from datetime import datetime

# ================= 路径配置 =================

# 1. 本文件位于 utils/ 子目录，需上跳一层才是 ExportScripts 目录
SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 2. 项目根目录（即 ExportScripts）
PROJECT_ROOT = SCRIPT_DIR

# 3. 项目最外层根目录（StrinovaBwiki）
WIKI_ROOT = os.path.abspath(os.path.join(PROJECT_ROOT, ".."))

# 4. 数据组织目录（GameOrganizeData）
DATA_ROOT = os.path.join(WIKI_ROOT, "GameOrganizeData")

# 切换到项目根目录
os.chdir(PROJECT_ROOT)
sys.path.append(PROJECT_ROOT)

# 5. 源数据路径，基于 WIKI_ROOT 拼接
DEFAULT_FOLDERS = [
    os.path.join(WIKI_ROOT, "GameSourceDataCN_TYF", "PaperMan", "CSV"),
    os.path.join(WIKI_ROOT, "GameSourceDataCN_TYF", "PaperMan", "CyTable", "StringTable"),
]

# 导入所需模块
sys.path.append(PROJECT_ROOT)


# 角色ID和角色名的映射
id_to_Role_name = {
    101: "米雪儿·李",
    105: "奥黛丽·格罗夫",
    107: "玛德蕾娜·利里",
    108: "信",
    109: "令",
    110: "白墨",
    112: "绯莎",
    115: "芙拉薇娅",
    119: "艾卡",
    120: "珐格兰丝",
    121: "忧雾",
    122: "玛拉",
    123: "蕾欧娜",
    124: "心夏",
    125: "千代",
    126: "诺诺",
    128: "拉薇",
    130: "汐",
    131: "伊薇特",
    132: "明",
    133: "梅瑞狄斯",
    137: "香奈美",
    146: "星绘",
    205: "加拉蒂亚·利里",
    301: "爆裂魔怪",
    302: "血荆皇女",
    304: "刺镰魔怪",
    305: "冥荆皇女",
    306: "莉莉丝",
}

en_to_cn_name = {
    "Michele": "米雪儿·李",
    "Audery": "奥黛丽·格罗夫",
    "Audrey": "奥黛丽·格罗夫",
    "Maddelena": "玛德蕾娜·利里",
    "Nobunaga": "信",
    "Reiichi": "令",
    "MoBai": "白墨",
    "Mobai": "白墨",
    "Fuchsia": "绯莎",
    "Flavia": "芙拉薇娅",
    "flavia": "芙拉薇娅",
    "Aika": "艾卡",
    "AIKA": "艾卡",
    "Fragrans": "珐格兰丝",
    "Yugiri": "忧雾",
    "Mara": "玛拉",
    "Leona": "蕾欧娜",
    "KokonaShiki": "心夏",
    "Nora": "诺诺",
    "Lawine": "拉薇",
    "Yvette": "伊薇特",
    "Ming": "明",
    "MIng": "明",
    "Meredith": "梅瑞狄斯",
    "Kanami": "香奈美",
    "Huixing": "星绘",
    "Galatea": "加拉蒂亚·利里",
    "Chiyo": "千代",
    "Cielle": "汐",
    "Grenade": "战术道具",
}

# 武器英文名和武器中文名的映射
Weapon_en_name_to_cn_name = {
    "Katana": "忍锋",
    "KatanaSickle": "战镰",
    "KatanaGreatSword": "大剑",
    "FlamePistol": "焚焰者",
    "MicroUzi": "小蜜蜂",
    "Chiappa": "重焰",
    "DesertEagle": "雪鸮",
    "Grenade": "破片手雷",
    "GrenadeTreatment": "治疗雷",
    "GrenadeWindField": "风场雷",
    "GrenadeSlowDown": "减速雷",
    "GrenadeFlash": "闪光弹",
    "GrenadeSmoke": "烟雾弹",
    "GrenadeInterceptor": "拦截者",
    "GrenadeAlarm": "警报器",
    "GrenadeSnowBall": "雪球",
    "GrenadeShield": "防弹屏障",
    "M4A1": "警探",
    "MG42": "卫冕",
    "Vector": "独舞",
    "SCARH": "齿锋",
    "AKM": "逆焰",
    "XM8": "影袭",
    "G28": "彩绘",
    "G3SG1": "审判官",
    "MP5A5": "幻霜",
    "AUG": "隼",
    "FAMAS": "北极星",
    "M82A1": "谢幕曲",
    "M200": "空境",
    "SVD": "破晓",
    "Super90": "自由意志",
    "AA12": "鸣火",
    "AKM_Galatea": "欺诈师",
    "M4A1_Fragrans": "绽放",
    "AUG_Yugiri": "绝对执行",
    "Ultimax100": "校准仪",
    "MP5A1": "夜镰",
    "HK417": "枫鸣",
    "M1887": "潮音",
    "P90": "雨晦",
    "CrossBow": "静风",
    "ChargeRifle": "伏闪"
}

# 武器ID和武器中文名的映射
Weapon_id_to_cn_name = {
    10101001: "警探",
    10403001: "卫冕",
    10502001: "独舞",
    10108001: "齿锋",
    10102001: "逆焰",
    10104001: "影袭",
    10301001: "彩绘",
    10304001: "审判官",
    10501001: "幻霜",
    10105001: "隼",
    10106001: "北极星",
    10201001: "谢幕曲",
    10202001: "空境",
    10303001: "破晓",
    10602001: "自由意志",
    10603001: "鸣火",
    10112001: "欺诈师",
    10111001: "绽放",
    10113001: "绝对执行",
    10404001: "校准仪",
    10503001: "夜镰",
    10305001: "枫鸣",
    10604001: "潮音",
    10504001: "雨晦",
    10306001: "静风",
    10205001: "伏闪"
}

# 稀有度ID和稀有度名称的映射
id_to_Quality_name = {
    0: "初始",
    2: "精致",
    3: "卓越",
    4: "完美",
    5: "传说",
    6: "私服",
    8: "臻藏",
}


def wiki_login():
    """使用 rookiepy + cloudscraper 构建带登录态的 mwclient Site 实例"""
    cookies = rookiepy.firefox(["biligame.com", "bilibili.com"])

    scraper = cloudscraper.create_scraper(
        browser={
            'browser': 'firefox',
            'platform': 'windows',
            'desktop': True
        }
    )

    # 注入 Cookie
    for cookie in cookies:
        scraper.cookies.set(cookie['name'], cookie['value'])

    # 添加 Bwiki 防火墙防盗链 Header
    scraper.headers.update({
        "Referer": "https://wiki.biligame.com/klbq/",
        "Origin": "https://wiki.biligame.com"
    })

    # 初始化 mwclient 实例
    site = mwclient.Site(
        "wiki.biligame.com",
        path="/klbq/",
        clients_useragent=scraper.headers['User-Agent'],
        pool=scraper
    )
    return site


def load_json_file(name: str, folders: list = None) -> dict:
    if folders is None:
        folders = DEFAULT_FOLDERS

    for folder in folders:
        file_path = os.path.join(folder, name + ".json")
        try:
            with open(file_path, "r", encoding="utf-8") as file:  # 自动处理BOM
                return json.load(file)
        except FileNotFoundError:
            continue
        except Exception as e:
            print(f"加载 {file_path} 时出错: {str(e)}")
            return {}

    print(f"在所有路径中均未找到 {name}.json")
    return {}


def save_json(data_folder, file_data, file_name):
    os.makedirs(data_folder, exist_ok=True)
    output_file_path = os.path.join(data_folder, f"{file_name}.json")
    with open(output_file_path, "w", encoding="utf-8") as f:
        json.dump(file_data, f, ensure_ascii=False, indent=4)


def upload_wiki_data(page_title, filename):
    site = wiki_login()
    if site.logged_in:
        with open(filename, "r", encoding="utf-8") as f:
            content = f.read()

            # 清除BOM和首尾空白
            content = content.lstrip("\ufeff").strip()

            # 验证Lua基本语法
            if not content.startswith("return"):
                raise ValueError("生成的Lua文件缺少return语句")

            # 执行上传
            page = site.pages[page_title]
            page.save(content, summary="更新数据")
            print(f"{page_title} 更新成功")
    else:
        print("登录失败，请检查 SESSDATA 是否有效")


# ================= 废弃条目检测 =================
# 游戏数据里的废弃条目会在**名称**后加括号标记，实测源数据里的写法只有两种：
#   「轻型扩容弹匣 Ⅰ【废弃】」「【废弃】」「减速【废弃】」  → 756 处
#   「秘纹（废弃）」「卡核素材（废弃）」                      → 84 处
# 而**裸**「废弃」不能作为判据：源数据里「废弃弹药」（弹种名）、
# 「在废弃工地里钻来钻去…」（描述文本）、「红皮局内彩蛋5-…(118,废弃)」（内部标记）
# 都含这两个字但并非废弃条目，误判会漏掉正常数据。
# 因此只认括号标记，另加「名称恰好就是『废弃』」的精确匹配。
DEPRECATED_NAME_KEYWORDS = ("【废弃】", "（废弃）", "[废弃]")
DEPRECATED_EXACT_NAMES = ("废弃", "已废弃")

# 各脚本里条目名称字段的常见写法（按优先级依次尝试）
_ROW_NAME_KEYS = (
    "name", "Name", "title", "Title", "itemName", "ItemName",
    "RoleName", "SkinName", "WeaponName", "DirectoryName",
)


def is_deprecated_name(name):
    """按名称判定是否废弃条目喵"""
    if not name:
        return False
    text = str(name).strip()
    if any(k in text for k in DEPRECATED_NAME_KEYWORDS):
        return True
    return text in DEPRECATED_EXACT_NAMES


def row_name(row):
    """取一行数据里的名称（兼容各脚本不同的字段命名）"""
    if not isinstance(row, dict):
        return ""
    for key in _ROW_NAME_KEYS:
        val = row.get(key)
        if isinstance(val, str) and val:
            return val
    return ""


def filter_deprecated_rows(rows):
    """剔除名称含「废弃」的条目 → (保留的列表, 被跳过的名称列表)"""
    if not isinstance(rows, list):
        return rows, []
    kept, skipped = [], []
    for row in rows:
        name = row_name(row)
        if is_deprecated_name(name):
            skipped.append(name)
        else:
            kept.append(row)
    return kept, skipped


# Lua 保留关键字集合
LUA_KEYWORDS = {
    "and", "break", "do", "else", "elseif", "end", "false", "for", "function", "goto",
    "if", "in", "local", "nil", "not", "or", "repeat", "return", "then", "true",
    "until", "while"
}

def format_lua_table(input_val, indent_level=0, is_root=True):
    """递归将 Python 数据格式化为多行 Lua 适用的字符串表示喵（支持列表和字典）"""
    indent_str = "\t" * indent_level
    next_indent_str = "\t" * (indent_level + 1)

    def is_valid_lua_identifier(s):
        s_str = str(s)
        if s_str in LUA_KEYWORDS:
            return False
        return bool(re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", s_str))

    result = ""
    if isinstance(input_val, bool):
        result = "true" if input_val else "false"
    elif isinstance(input_val, (int, float)):
        result = str(input_val)
    elif isinstance(input_val, str):
        clean_str = input_val.replace('"', '\\"')
        result = f'"{clean_str}"'
    elif isinstance(input_val, list):
        if not input_val:
            result = "{}"
        else:
            is_simple_list = all(isinstance(x, (int, float, str)) for x in input_val)
            if is_simple_list:
                inner = ", ".join(format_lua_table(x, indent_level, False) for x in input_val)
                result = f"{{ {inner} }}"
            else:
                inner = ",\n".join(
                    f"{next_indent_str}{format_lua_table(x, indent_level + 1, False)}"
                    for x in input_val
                )
                result = f"{{\n{inner},\n{indent_str}}}"
    elif isinstance(input_val, dict):
        if not input_val:
            result = "{}"
        else:
            inner_parts = []
            for k, v in input_val.items():
                if v is None:
                    continue

                val_str = format_lua_table(v, indent_level + 1, False)

                # 修复点：优先判断键是否为数值类型
                if isinstance(k, (int, float)):
                    # 原生数值类型的键，不需要加引号
                    inner_parts.append(f"{next_indent_str}[{k}] = {val_str}")
                elif isinstance(k, str) and k.isdigit():
                    # 纯数字组成的字符串键，自动转为 Lua 的数值索引
                    inner_parts.append(f"{next_indent_str}[{k}] = {val_str}")
                elif is_valid_lua_identifier(k):
                    # 合法的标识符键，直接使用 k = ...
                    inner_parts.append(f"{next_indent_str}{k} = {val_str}")
                else:
                    # 其他字符串类型的键，使用 ['k'] = ...
                    clean_k = str(k).replace("'", "\\'")
                    inner_parts.append(f"{next_indent_str}['{clean_k}'] = {val_str}")

            if not inner_parts:
                result = "{}"
            else:
                inner = ",\n".join(inner_parts)
                result = f"{{\n{inner},\n{indent_str}}}"
    else:
        result = str(input_val)

    if is_root:
        return f"return {result}\n"
    return result


# 各数据目录对应的旧数据目录（用于自动备份）
OLD_BASE_DIRS = {
    "data": "data_old",
    "data_sec": "data_old_sec",
}


def data_output_dir(ext, base_dir="data", create=True):
    """按后缀二次分类的输出目录：GameOrganizeData/<base_dir>/<ext>。

    例如 data_output_dir("lua")              → GameOrganizeData/data/lua
         data_output_dir("json", "data_old") → GameOrganizeData/data_old/json
    """
    path = os.path.join(DATA_ROOT, base_dir, ext)
    if create:
        os.makedirs(path, exist_ok=True)
    return path


def _save_full_files(json_dir, lua_dir, file_name, data):
    """写出全量 JSON 和 Lua 文件（分别落到 json/ 与 lua/ 子目录）"""
    # 保存全量 JSON（作为下次运行时的旧数据对比参照）
    with open(os.path.join(json_dir, f"{file_name}.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

    # 保存全量 Lua
    _save_lua_only(lua_dir, file_name, data)


def _save_lua_only(output_dir, file_name, data):
    """仅写出 Lua 文件"""
    os.makedirs(output_dir, exist_ok=True)
    lua_str = format_lua_table(data)
    with open(os.path.join(output_dir, f"{file_name}.lua"), "w", encoding="utf-8") as f:
        f.write(lua_str)

def save_and_diff_data(file_name, new_data, id_key="id", skip_deprecated=True, base_dir="data"):
    """
    保存数据并对比增量，增量数据仅导出 Lua 表文件喵！

    skip_deprecated=True 时，落盘前会先剔除名称含「废弃」的条目
    （见 is_deprecated_name），让所有导出脚本默认都跳过废弃数据。

    base_dir 可指定 GameOrganizeData 下的数据目录，例如 "data_sec"。
    """
    old_base_dir = OLD_BASE_DIRS.get(base_dir, base_dir + "_old")
    data_dir = os.path.join(DATA_ROOT, base_dir)
    data_old_dir = os.path.join(DATA_ROOT, old_base_dir)
    json_dir = data_output_dir("json", base_dir)
    lua_dir = data_output_dir("lua", base_dir)
    old_json_dir = data_output_dir("json", old_base_dir)
    old_lua_dir = data_output_dir("lua", old_base_dir)

    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(data_old_dir, exist_ok=True)

    # 0. 剔除废弃条目（在比对与保存之前，保证统计口径与落盘内容一致）
    if skip_deprecated:
        new_data, skipped_names = filter_deprecated_rows(new_data)
        if skipped_names:
            print(f"[{file_name}] 已跳过 {len(skipped_names)} 条废弃条目喵！")

    json_path = os.path.join(json_dir, f"{file_name}.json")
    lua_path = os.path.join(lua_dir, f"{file_name}.lua")
    old_json_path = os.path.join(old_json_dir, f"{file_name}.json")
    old_lua_path = os.path.join(old_lua_dir, f"{file_name}.lua")

    old_data = None

    # 兼容旧版扁平目录 / 旧 data 目录：新后缀子目录没有时按旧位置回退
    if not os.path.exists(json_path):
        legacy_dirs = [data_dir]
        if base_dir != "data":
            legacy_dirs += [os.path.join(DATA_ROOT, "data", "json"),
                            os.path.join(DATA_ROOT, "data")]
        for legacy_dir in legacy_dirs:
            legacy_json_path = os.path.join(legacy_dir, f"{file_name}.json")
            if os.path.exists(legacy_json_path):
                json_path = legacy_json_path
                legacy_lua_path = os.path.join(legacy_dir, f"{file_name}.lua")
                if os.path.exists(legacy_lua_path):
                    lua_path = legacy_lua_path
                break

    # 1. 读取旧数据：优先从当前目录读取并移动备份，若没有则从旧数据目录读取兜底
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                old_data = json.load(f)
            # 移动覆盖到 old_json_dir/
            shutil.move(json_path, old_json_path)
            if os.path.exists(lua_path):
                shutil.move(lua_path, old_lua_path)
            print(f"[{file_name}] 旧数据已备份至 {old_base_dir}/ 目录喵！")
        except Exception as e:
            print(f"[{file_name}] 备份旧数据时出错: {e}")
    elif os.path.exists(old_json_path):
        try:
            with open(old_json_path, "r", encoding="utf-8") as f:
                old_data = json.load(f)
            print(f"[{file_name}] 从 {old_base_dir}/ 读取到了历史数据喵！")
        except Exception as e:
            print(f"[{file_name}] 读取 {old_base_dir} 旧数据出错: {e}")
    else:
        # 兼容旧版扁平备份：把旧数据目录下的文件归类到后缀子目录后再读取
        legacy_old_dirs = [data_old_dir]
        if base_dir != "data":
            legacy_old_dirs += [os.path.join(DATA_ROOT, "data_old", "json"),
                                os.path.join(DATA_ROOT, "data_old")]
        for legacy_old_dir in legacy_old_dirs:
            legacy_old_json_path = os.path.join(legacy_old_dir, f"{file_name}.json")
            if not os.path.exists(legacy_old_json_path):
                continue
            try:
                shutil.move(legacy_old_json_path, old_json_path)
                legacy_old_lua_path = os.path.join(legacy_old_dir, f"{file_name}.lua")
                if os.path.exists(legacy_old_lua_path):
                    shutil.move(legacy_old_lua_path, old_lua_path)
                print(f"[{file_name}] 旧版 {old_base_dir} 文件已归类至后缀子目录喵！")
            except Exception as e:
                print(f"[{file_name}] 归类 {old_base_dir} 旧文件出错: {e}")
            if os.path.exists(old_json_path):
                try:
                    with open(old_json_path, "r", encoding="utf-8") as f:
                        old_data = json.load(f)
                except Exception as e:
                    print(f"[{file_name}] 读取 {old_base_dir} 旧数据出错: {e}")
            break

    # 2. 比对数据提取纯新增项
    added_data = extract_added_by_id(old_data, new_data, id_key)

    # 3. 保存全量数据（保存 JSON 作为下次比对基准 + 全量 Lua）
    _save_full_files(json_dir, lua_dir, file_name, new_data)
    print(f"[{file_name}] 全量新数据已保存至 {base_dir}/lua/{file_name}.lua 喵！")

    # 4. 如果存在新增数据，仅单独输出 *_Added.lua 文件喵！
    if added_data:
        added_file_name = f"{file_name}_Added"
        _save_lua_only(lua_dir, added_file_name, added_data)
        count = len(added_data) if isinstance(added_data, (dict, list)) else "若干"
        print(f"✨ [{file_name}] 检测到 {count} 条纯新增数据，已单独输出至 {base_dir}/lua/{added_file_name}.lua 喵！")
    else:
        print(f"[{file_name}] 与旧数据比对无新 ID 增加喵。")

    return added_data


def extract_added_by_id(old_data, new_data, id_key="id"):
    """
    核心比对函数：修正了嵌套实体字典被拆解导致 id 丢弃的问题喵！
    """
    if old_data is None:
        return new_data  # 首次运行全量视为新增

    # 情况 A：数据结构为字典 (Dict，如 [ID] = { ... } 或 角色嵌套结构)
    if isinstance(new_data, dict):
        if not isinstance(old_data, dict):
            return new_data

        added = {}
        # 构建 str(key) -> val 的映射表，消除 int/str 类型差异
        old_key_map = {str(k): v for k, v in old_data.items()}

        for key, val in new_data.items():
            str_key = str(key)
            if str_key not in old_key_map:
                # 情况 1：整项 Key (如新的角色或新的皮肤名) 在旧数据中完全不存在，直接当作新增
                added[key] = val
            elif isinstance(val, dict):
                # 情况 2：Key 存在，但 val 是字典
                # 判断当前 val 是否已经是“实体数据字典”（即内部含有 id_key，如 {"id": 101, ...}）
                if id_key in val:
                    # 实体字典如果 Key 已在旧数据中，说明该皮肤/实体已存在，不需要作为增量导出
                    continue
                else:
                    # 如果不是实体字典（比如是角色名这一层分类容器），则继续向上/下层递归比对
                    old_sub = old_key_map[str_key]
                    if isinstance(old_sub, dict):
                        sub_added = extract_added_by_id(old_sub, val, id_key)
                        if sub_added:
                            added[key] = sub_added
        return added

    # 情况 B：数据结构为列表 (List，如 [ {"id": 101, ...}, ... ])
    elif isinstance(new_data, list):
        if not isinstance(old_data, list):
            return new_data

        old_ids = {
            str(item[id_key])
            for item in old_data
            if isinstance(item, dict) and id_key in item
        }

        added = []
        for item in new_data:
            if isinstance(item, dict) and id_key in item:
                if str(item[id_key]) not in old_ids:
                    added.append(item)
            else:
                if item not in old_data:
                    added.append(item)
        return added

    return None

def backup_existing_file(filePath):
    """
    备份逻辑：只移动指定的目标文件到 data_old 下同后缀的子目录喵！
    """
    if not os.path.isfile(filePath):
        # 兼容旧版扁平目录中的同名文件（迁移到 data_old/<后缀>/ 后重新归类）
        legacyPath = os.path.join(DATA_ROOT, "data", os.path.basename(filePath))
        if os.path.isfile(legacyPath):
            filePath = legacyPath
        elif os.path.exists(filePath):
            print(f"警告：备份路径 {filePath} 不是单个文件（可能是目录），已拦截操作以防破坏数据喵！")
            return False
        else:
            return True

    try:
        dataDir = os.path.join(DATA_ROOT, "data")
        # 保留“后缀子目录/文件名”的相对结构：data/lua/x.lua → data_old/lua/x.lua
        relPath = os.path.relpath(os.path.abspath(filePath), os.path.abspath(dataDir))
        if os.path.dirname(relPath) == "" or relPath.startswith(".."):
            # 旧版扁平文件在 data/ 根下，按扩展名归类到 data_old/<后缀>/
            relPath = os.path.join(os.path.splitext(filePath)[1].lstrip(".").lower(),
                                   os.path.basename(filePath))
        backupPath = os.path.join(DATA_ROOT, "data_old", relPath)
        os.makedirs(os.path.dirname(backupPath), exist_ok=True)

        os.replace(filePath, backupPath)
        print(f"检测到旧文件，已单独将 {os.path.basename(filePath)} 移动并覆盖至 GameOrganizeData/data_old/{relPath} 喵！")
        return True
    except Exception as e:
        print(f"移动备份文件 {filePath} 到 data_old 失败了喵！错误信息: {e}")
        return False

def save_data_file(fileName, data, fileType="json"):
    """
    通用导出与备份函数喵！
    """
    fileType = fileType.lower()
    outputDir = data_output_dir(fileType, "data")
    os.makedirs(outputDir, exist_ok=True)

    fileExt = ".json" if fileType == "json" else ".lua"
    filePath = os.path.join(outputDir, f"{fileName}{fileExt}")

    # 1. 优先在内存中处理数据序列化，避免格式错误导致误触发备份喵
    try:
        if fileType.lower() == "json":
            content = json.dumps(data, ensure_ascii=False, indent=4)
        else:
            content = data
    except Exception as e:
        print(f"数据序列化失败了喵！错误信息: {e}")
        return False

    # 2. 调用独立的备份函数，将 data 目录中的旧文件移动到 data_old 目录
    if not backup_existing_file(filePath):
        print("因为备份操作失败，为保证数据安全已中止本次写入喵！")
        return False

    # 3. 写入新文件到 data 目录
    try:
        with open(filePath, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"成功保存新 {fileType.upper()} 文件至 data/{fileType} 目录: {os.path.basename(filePath)} 喵！")
        return True
    except Exception as e:
        print(f"写入文件失败了喵！错误信息: {e}")
        return False
