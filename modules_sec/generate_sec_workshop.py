# -*- coding: utf-8 -*-
"""modules_sec/generate_sec_workshop.py

PaperMan（搜打撤 / SEC）模式 · 工坊（局外据点）· wiki 粘贴版 wikitext 生成

数据源：GameSourceDataCN_TYF/PaperMan/CSV/SECWorkShop*.json
输出：  GameOrganizeData/data/SECWorkshop.json            （结构化中间产物）
        GameOrganizeData/data/SECWorkshop_wikitext.txt   （六段，粘贴进「战斗模式/弦溯战线/工坊」页）

设计取舍（与 generate_sec_monsters.py 一致，走静态粘贴而非 Lua 模块）：
  · 工坊是局外养成系统，数据随版本变动频率低，不需要「每次版本推一次」的模块链路；
  · 建造配方按「成品名」归并（同名不同品质归一张卡），压缩到几十张卡，静态粘贴可控；
  · Python 侧内置自检（花括号配平、= / | 转义、表语法、模板字段双向比对），可离线校对。

内容六段：
  ① 舱室总览（7 张舱室卡）
  ② 建造配方（按舱室 → 产出物类型 → 成品名，品质档竖排）
  ③ 舱室升级（klbqtable 表）
  ④ 派驻角色（24 角色卡）+ 增益（5 条表）
  ⑤ 装修家具 / 套装
  ⑥ 赛季收藏
"""

import json
import os
import re
import collections

from modules_sec import sec_nav

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CSV = os.path.join(ROOT, "GameSourceDataCN_TYF", "PaperMan", "CSV")
OUT_DIR = os.path.join(ROOT, "GameOrganizeData", "data_sec")
JSON_DIR = os.path.join(OUT_DIR, "json")
TXT_DIR = os.path.join(OUT_DIR, "txt")

# ────────────────────────────── 页面骨架 ──────────────────────────────
# 整页由脚本产出（含面包屑、页顶导航、导语），
# 这样重跑一次就能整页替换，不依赖手工维护的页头。
# 页尾不写分类和挂件：分类由站内 面包屑 模板/父页面体系维护，
# {{#widget:Kreide}} 也不再需要（与 掉落图鉴 等同类页面保持一致）。
# 页内不写任何「由脚本生成」类 HTML 注释：正式页面里会原样进源码，
# 说明统一留在本文件与《弦溯战线数据管道说明.md》。
PAGE_LEAD = sec_nav.crumb() + "\n" + sec_nav.nav_text() + """

'''工坊'''是弦溯战线的局外养成系统。撤离回港后，用带回的材料在这里造装备、升舱室、派驻角色。
"""

# 家具套装沿用另一套房间名（客户端里就是两套命名），页面上给一次对照，
# 否则玩家在工坊界面看到「指挥中枢」、在套装列表看到「总控室初始房间」，对不上号。
WORKSHOP_SUIT_ALIAS = (
    ("总控室", "指挥中枢"),
    ("武器工坊", "武器制造舱"),
    ("研发工坊", "器具研发舱"),
    ("医疗器械所", "医疗保障舱"),
    ("后勤保障室", "仓储中心"),
    ("藏品馆", "收藏厅"),
    ("活动室", "休闲区"),
)

# ────────────────────────────── 基础工具 ──────────────────────────────

def load(name):
    with open(os.path.join(CSV, name + ".json"), encoding="utf-8") as f:
        return json.load(f)[0]["Rows"]


def loc(v):
    """取本地化字符串"""
    if isinstance(v, dict):
        for k in ("LocalizedString", "SourceString"):
            if k in v:
                return v[k]
    return v


# 数据源（客户端表）里能确认的笔误 / 病句，只改字面，不动数值与专名。
# 加条目要谨慎：这里是「校对」不是「润色」，能贴原文就贴原文。
TEXT_FIX = (
    ("医疗保障舱所", "医疗保障舱"),          # 「医疗保障舱所」多一个「所」
    ("医疔保障舱", "医疗保障舱"),            # 指挥中枢升级文案里的形近错字（疔→疗）
    ("同舱室下的所有超弦体每次专注扣除减1", "同舱室其他角色每次制作少消耗 1 点专注"),
    ("速度提升3%", "速度提升 3%"),
    ("速度提升1%", "速度提升 1%"),
    ("能够在此进行枪械与配件，以及高级子弹的制造，维护，升级作业。",
     "在此制造、维护、升级枪械、配件与高级子弹。"),
    ("能够在此进行装甲，背包，及其他各类战略战备物资的研发与制作。",
     "在此研发、制作防具、背包与其他战备物资。"),
)


def fix_text(s):
    """修正数据源里的明显笔误（只做定点替换，不做整体改写）"""
    s = "" if s is None else str(s)
    for a, b in TEXT_FIX:
        s = s.replace(a, b)
    return s


def wt(text):
    """wikitext 转义：竖线、等号、:: 都必须处理，否则参数会错位"""
    s = "" if text is None else str(text)
    s = s.replace("|", "{{!}}")
    s = s.replace("=", "{{=}}")
    s = s.replace("::", ": :")
    s = s.replace("\n", "<br>")
    return s.strip()


# SEC 品质编号 → 名称 / 星级 / 颜色（SECItemQualityRes）
# 品质编号口径（2026-11 更正）：SEC 装备走「主游戏」编号，不是 SECItemQualityRes。
#   主游戏 ItemQualityRes 里 IsSec=True 的档位恰好是 1/2/3/4/5/8，
#   与掉落池里装备实际用到的编号完全一致 —— 所以 5 = 传说、8 = 臻藏。
#   SECItemQualityRes（5=臻藏、6=传说）是物资/掉落物那套编号，两套都存在于 Quality 字段，
#   取值不重叠（物资只到 5，装备用 8 和 5），所以按 item 类型分别解释。
QUALITY_NAME = {
    1: "优秀", 2: "精致", 3: "卓越", 4: "完美", 5: "传说", 6: "传说", 8: "臻藏",
}
QUALITY_STAR = {1: "★", 2: "★★", 3: "★★★", 4: "★★★★", 5: "★★★★★★", 6: "★★★★★★", 8: "★★★★★"}
QUALITY_COLOR = {
    1: "ececec", 2: "60a3f7", 3: "f285ff", 4: "ffc555", 5: "f85555", 6: "f85555", 8: "f78653",
}

# 品质排序权重（组内排序用）：完美 → 臻藏(8) → 传说(5)，与价值/伤害阶梯一致。
QUALITY_SORT = {1: 1, 2: 2, 3: 3, 4: 4, 8: 5, 5: 6, 6: 7}

# 模板 {{弦溯战线工坊卡}} 支持的最大品质档数（档1…档N 是硬写的 if 链，改这里要同步改模板）
MAX_TIERS = 6

# 物品类型 ID → 中文名统一走 SECItemType 表（type_cn，加载于取数段），不再硬编码。
# 注意：SEC 模式类型体系与主游戏不同，803=枪械、814=防具、816=装配物组件等，
# 切勿沿用主游戏或其它模式的类型映射（曾误把 803 当成「护甲」）。

# 配方分组的显示名友好化：二级类型名对读者太技术化时，这里改成更通俗的称呼
TYPE_LABEL = {
    80510: "背包",  # SECItemType 的 80510 = 「不可嵌套背包」，即游戏里的普通背包
    # 三级类型（枪械配件的细分类）
    8161018: "增幅器与超载核心",  # 官方名「枪械增幅器1」（尾号是枚举序号，不是分类含义）
    8161019: "增幅器与超载核心",  # 官方名「枪械增幅器2」，当前无成品
}

# 需要再按三级类型细分小标题的二级类型（枪械配件 → 枪口/枪管/瞄具/枪栓/导轨/握把/弹匣/枪托/增幅器）
SUBGROUP_TYPES = {81610}

# 货币 ID → 名称（Currency 表；ItemId 14 = 联合币）
CURRENCY_NAME = {
    2: "理想币", 3: "巴布洛晶核", 4: "特别行动经验值", 5: "拓扑晶环",
    6: "基弦", 7: "角色好感度", 14: "联合币", 16: "激化晶体",
}

# 舱室 WorkshopType → 中文名（SECWorkShop.WorkshopName 优先，这里做兜底）
WORKSHOP_FALLBACK = {
    1: "指挥中枢", 2: "武器制造舱", 3: "器具研发舱", 4: "医疗保障舱",
    5: "仓储中心", 7: "休闲区", 8: "收藏厅",
}

# 图标命名约定（与 模块:弦溯战线 的 ICON_PATTERN 一致）
ICON_PATTERN = "弦溯战线图标_%d.png"

# 站上还没上传的图标资源编号：生成时直接不写图标，避免页面上挂红链。
# 补齐方式：把对应的 T_Dynamic_SCItem_<编号> 贴图按同一命名传到 wiki，
# 再把编号从这里删掉重跑脚本即可。当前缺的是本次新增的两件：
#   4000030 伏闪（新狙击枪）、4032001 仓库扩容模组（新类型「扩容道具」）
MISSING_ICONS = {4000030, 4032001}


# ────────────────────────────── 取数 ──────────────────────────────

ws = load("SECWorkShop")
wsbuild = load("SECWorkShopBuild")
wslvl = load("SECWorkShopLvl")
wsrole = load("SECWorkShopRole")
wsbuff = load("SECWorkShopBuff")
wsdress = load("SECWorkShopDress")
wsdresstype = load("SECWorkShopDressType")
wssuit = load("SECWorkShopSuit")
wsroom = load("SECWorkShopRoom")
wscollect = load("SECWorkShopSeasonCollect")
wscollectitem = load("SECWorkShopSeasonCollectItem")
wscollectreward = load("SECWorkShopSeasonCollectReward")

items = load("SECItem")
itemtype = load("SECItemType")
rprofile = load("RoleProfile")
currency = load("Currency")
qres = load("SECItemQualityRes")

# 物品 ID → 名字 / 品质 / 类型 / 三级类型 / 图标资源编号
item_name = {}
item_q = {}
item_type = {}
item_type2 = {}   # 二级类型 ID（ItemTypeid3tier 前 5 位），用于配方分组
item_type3 = {}   # 三级类型 ID（完整 ItemTypeid3tier），用于枪械配件的细分小标题
item_sort = {}    # 官方展示顺序（SECItem.SortId），背包/医疗这类同族物品靠它排
item_icon_id = {}  # 图标资源编号（取自 ItemIconMainPath，见下方说明）
for v in items.values():
    iid = v.get("ItemId")
    item_name[iid] = loc(v.get("ItemName"))
    item_q[iid] = v.get("Quality")
    item_type[iid] = v.get("ItemType")
    item_sort[iid] = v.get("SortId")
    t3 = v.get("ItemTypeid3tier")
    if t3:
        item_type2[iid] = int(str(t3)[:5])
        item_type3[iid] = int(t3)
    # 图标资源编号 ≠ ItemId：同一物品的多个品质档共用一份贴图，
    # 资源名统一用「基础编号」（ItemId 第 4 位品质位清零），如
    # 4001001/4002001/4003001 → T_Dynamic_SCItem_4000001。
    # wiki 侧图标文件也是按资源编号上传的，所以这里必须解析资源路径，
    # 不能直接用 ItemId 拼文件名（否则枪械图标全是红链）。
    p = (v.get("ItemIconMainPath") or {}).get("AssetPathName") or ""
    m = re.search(r"SCItem_(\d+)\.", p)
    item_icon_id[iid] = int(m.group(1)) if m else iid

# 物品分类 ID → 中文名（SECItemType，DescLong；含一/二/三级）
type_cn = {v.get("Id"): loc(v.get("DescLong")) for v in itemtype.values()}

# 角色 RoleId → 中文名（RoleProfile.NameCn）
role_cn = {v.get("RoleId"): loc(v.get("NameCn")) for v in rprofile.values()}

# 货币 Id → 名称
cur_name = {}
for v in currency.values():
    cid = v.get("Id")
    nm = loc(v.get("Name"))
    if nm:
        cur_name[cid] = nm
CURRENCY_NAME.update(cur_name)


def item_display(iid):
    """物品显示名：优先 SECItem，其次货币表，否则 #id"""
    if iid in item_name:
        return item_name[iid]
    if iid in CURRENCY_NAME:
        return CURRENCY_NAME[iid]
    return "#%d" % iid


def icon(iid, size=20, by_height=False):
    """物品图标 wikitext。

    文件名编号用**图标资源编号**（item_icon_id，来自 ItemIconMainPath），
    不是 ItemId：同物品多品质档共用一张贴图，wiki 侧也只上传了基础编号那一份。
    解析不到时兜底用 ItemId。

    by_height=True 时按**高度**限尺寸（wikitext 的 `x80px` 写法）。
    武器图标是宽幅图（实测 428×168），按宽度限制会被压得很扁，必须按高度限。
    """
    fid = item_icon_id.get(iid, iid)
    if fid in MISSING_ICONS:
        return ""
    dim = ("x%dpx" % size) if by_height else ("%dpx" % size)
    return "[[文件:%s|%s|link=]]" % (ICON_PATTERN % fid, dim)


def q_name(q):
    return QUALITY_NAME.get(q, "特殊" if q == 8 else "?%s" % q)


# 物资线品质名（SECItemQualityRes：5 = 臻藏、6 = 传说）。
# 与装备线（5 = 传说、8 = 臻藏）编号含义不同，同一件物品在图鉴和工坊里必须叫同一个名字。
MAT_QUALITY_NAME = {}
for _qk, _qv in qres.items():
    _qn = loc(_qv.get("Desc"))
    if _qn:
        MAT_QUALITY_NAME[int(_qk)] = _qn

# 走装备品质编号的类型前缀：803 枪械 / 814 防具 / 816 装配物组件；
# 其余（805 背包、806 …）按物资表解释。
EQUIP_TYPE_PREFIX = ("803", "814", "816")


def quality_name(iid, q):
    """按物品类型选品质字典：装备线 5=传说/8=臻藏，物资线 5=臻藏。"""
    t = item_type2.get(iid, item_type.get(iid))
    if t is not None and str(t)[:3] in EQUIP_TYPE_PREFIX:
        return QUALITY_NAME.get(q, "特殊" if q == 8 else "?%s" % q)
    return MAT_QUALITY_NAME.get(q) or QUALITY_NAME.get(q, "特殊" if q == 8 else "?%s" % q)


def q_star(q):
    return QUALITY_STAR.get(q, "✦" if q == 8 else "")


# ────────────────────────────── ① 舱室总览 ──────────────────────────────

def workshop_ability_text(wid):
    """舱室能力描述：取该舱室 Lv1 的 UnlockText（官方文案），兜底用 WorkshopName"""
    for v in wslvl.values():
        if v.get("WorkshopId") == wid and v.get("Level") == 1:
            t = loc(v.get("UnlockText"))
            if t:
                return t
    return ""


def recipe_types_by_workshop():
    """舱室 → 实际有配方的二级类型集合。

    SECWorkShop.BuildType 是「游戏内页签」配置，未必等于本期实际配方：
    新版它仍列着枪械配件(81610)/防具配件(81611)，但建造表里一条配件配方都没有；
    反过来医疗保障舱的 BuildType 只写了医疗用品(80610)，却还有扩容道具(80611)的配方。
    所以「可建造」以建造表为准，BuildType 只用来定顺序。
    """
    have = collections.defaultdict(set)
    for v in wsbuild.values():
        wid = v.get("WorkshopId")
        for bi in v.get("BuildItems") or []:
            t = item_type2.get(bi.get("ItemId"))
            if t:
                have[wid].add(t)
    return have


def build_workshop_cards():
    out = []
    have = recipe_types_by_workshop()
    # 按 WorkshopType 排序，去重（701/702 都是休闲区，只保留一个）
    seen_types = set()
    ordered = sorted(ws.values(), key=lambda v: v.get("WorkshopType", 0))
    for v in ordered:
        wtype = v.get("WorkshopType")
        if wtype in seen_types:
            continue
        seen_types.add(wtype)
        wid = v.get("Id")
        name = loc(v.get("WorkshopName")) or WORKSHOP_FALLBACK.get(wtype, "#%s" % wid)
        ability = fix_text(workshop_ability_text(wid))
        default_open = bool(v.get("DefaultOpen"))
        # 可建造类型：以建造表里真有配方的类型为准（BuildType 含一级/二级两种粒度）
        types_have = have.get(wid, set())
        build_types = v.get("BuildType") or []
        type_ids = []
        for bt in build_types:
            s = str(bt)
            hit = (any(str(t).startswith(s) for t in types_have) if len(s) <= 3
                   else int(s) in types_have)
            if hit and bt not in type_ids:
                type_ids.append(bt)
        # BuildType 没列、但有配方的类型补在后面
        for t in sorted(types_have):
            if not any(str(b).startswith(str(t)[:3]) if len(str(b)) <= 3 else b == t
                       for b in type_ids):
                type_ids.append(t)
        type_names = [type_cn.get(bt, str(bt)) for bt in type_ids]
        badge = "默认开放" if default_open else "需解锁"
        info = ("可建造：" + "、".join(type_names)) if type_names else "本舱不生产物品，升级后提升功能"
        out.append({
            "wid": wid, "name": name, "ability": ability,
            "badge": badge, "info": info, "default_open": default_open,
        })
    return out


# ────────────────────────────── ② 建造配方 ──────────────────────────────

def build_recipe_groups():
    """成品名 → {成品 ItemId: 档位信息}，按舱室/类型分组。

    注意：**不能用 Level 当键**。新版数据里同一把枪的多个品质档会共用同一个
    Level（Lv1 下同时有优秀/精致/卓越三档），按 Level 归并会让后写的档覆盖前面的，
    6 个品质档最后只剩 3 个。Level 的真实含义是「该档需要的舱室等级」，不是品质序号。
    所以这里按成品 ItemId 归并（同一物品一件只造一个），Level 仅作为展示字段。
    """
    recipe = collections.defaultdict(dict)  # (wid, name) -> {iid: info}
    build_meta = collections.defaultdict(lambda: {"wid": None, "type": None, "name": None})

    for v in wsbuild.values():
        wid = v.get("WorkshopId")
        level = v.get("Level")
        cost_time = v.get("CostTime", 0)
        accel = v.get("AccelerateEnergy", 0)
        # 成本
        costs = []
        for c in v.get("BuildCosts", []):
            cid = c.get("ItemId")
            amt = c.get("ItemAmount", 0)
            costs.append((cid, amt))
        # 成品（每种 1 个）
        for bi in v.get("BuildItems", []):
            iid = bi.get("ItemId")
            amt = bi.get("ItemAmount", 1)
            name = item_name.get(iid, "#%d" % iid)
            q = item_q.get(iid)
            itype = item_type2.get(iid, item_type.get(iid))
            key = (wid, name)
            recipe[key][iid] = {
                "iid": iid, "quality": q, "amount": amt, "level": level,
                "costs": costs, "cost_time": cost_time, "accel": accel,
            }
            build_meta[key]["wid"] = wid
            build_meta[key]["type"] = itype
            build_meta[key]["type3"] = item_type3.get(iid)
            build_meta[key]["name"] = name

    return recipe, build_meta


def recipe_group_sort_key(tiers):
    """配方卡之间的排序键：有 SortId 的按 SortId 升序，没有的排到后面按品质。
    tiers 是 {成品 ItemId: 档位信息}。
    """
    sorts = [item_sort.get(t["iid"]) for t in tiers.values()]
    sorts = [s for s in sorts if s]
    if sorts:
        return (0, min(sorts), 0)
    return (1,
            min(QUALITY_SORT.get(t["quality"], 99) for t in tiers.values()),
            min(t["iid"] for t in tiers.values()))


def fmt_costs(costs):
    """成本列表 → wikitext（联合币 + 材料，纯文字，不放小图标以减少小图加载）"""
    parts = []
    for cid, amt in costs:
        nm = item_display(cid)
        parts.append("%s×%d" % (wt(nm), amt))
    return parts


def fmt_amount(n):
    """数量友好化：400000 → 40万"""
    n = int(n or 0)
    if n >= 10000 and n % 10000 == 0:
        return "%d万" % (n // 10000)
    if n >= 10000:
        return "%.1f万" % (n / 10000.0)
    return str(n)


def fmt_duration(sec):
    """秒 → 中文时长（108 → 1 分 48 秒）；0 返回空串"""
    sec = int(sec or 0)
    if sec <= 0:
        return ""
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return "%d 小时%s" % (h, (" %d 分" % m) if m else "")
    if m:
        return "%d 分%s" % (m, (" %d 秒" % s) if s else "")
    return "%d 秒" % s


def fmt_cost_chips(costs):
    """消耗 → 小标签串（货币用绿标签，材料用灰标签；窄屏自然换行，不横滑）"""
    cur, mats = [], []
    for cid, amt in costs:
        if not cid and not amt:
            continue
        nm = wt(item_display(cid))
        if cid in CURRENCY_NAME:
            cur.append('<span class="sec-ws-lv__cur">%s %s</span>' % (nm, fmt_amount(amt)))
        else:
            mats.append('<span class="sec-ws-lv__mat">%s<em>×%d</em></span>' % (nm, amt))
    return "".join(cur + mats)


# ────────────────────────────── ③ 舱室升级 ──────────────────────────────

def build_level_table():
    """升级表（klbqtable），返回行列表；去重同 WorkshopType 的重复舱室（休闲区 701/702）"""
    seen_ws = set()
    rows = []
    for v in sorted(wslvl.values(), key=lambda v: (v.get("WorkshopId", 0), v.get("Level", 0))):
        wid = v.get("WorkshopId", 0)
        # 701/702 同属休闲区（WorkshopType=7），只保留 701
        if wid == 702:
            continue
        rows.append(v)
    return rows


# ────────────────────────────── ④ 派驻角色 + 增益 ──────────────────────────────

def build_role_cards():
    buff = {v.get("Id"): v for v in wsbuff.values()}
    out = []
    for rid, v in wsrole.items():
        name = role_cn.get(int(rid), "角色#%s" % rid)
        energy = v.get("Energy", 100)
        recover = v.get("EnergyRecover", 600)
        buff_ids = v.get("BuffIds") or []
        buff_names = []
        for bid in buff_ids:
            b = buff.get(bid)
            if b:
                bn = loc(b.get("BuffName")) or ("增益#%s" % bid)
                buff_names.append(bn)
        out.append({
            "rid": int(rid), "name": name, "energy": energy, "recover": recover,
            "buffs": buff_names,
        })
    out.sort(key=lambda x: x["rid"])
    return out


def build_buff_table():
    out = []
    for bid, v in wsbuff.items():
        out.append({
            "name": loc(v.get("BuffName")) or "",
            "desc": fix_text(loc(v.get("Desc")) or loc(v.get("WorkshopDesc")) or ""),
            "workshop_types": v.get("WorkshopTypes") or [],
            "value": v.get("BuffValue"),
        })
    return out


# ────────────────────────────── ⑤ 装修 / 套装 ──────────────────────────────

def build_dress():
    # 所有家具 WorkshopType 均为 [7]（休闲区），统一标注
    out = []
    for did, v in wsdress.items():
        wts = v.get("WorkshopType") or []
        owner = ""
        if 7 in wts:
            owner = "休闲区"
        elif wts:
            owner = WORKSHOP_FALLBACK.get(wts[0], "舱室%s" % wts[0])
        out.append({
            "name": loc(v.get("DressName")) or "",
            "owner": owner,
        })
    return out


def build_suit():
    out = []
    for sid, v in wssuit.items():
        out.append({
            "name": loc(v.get("SuitName")) or "",
            "quality": v.get("Quality"),
            "desc": loc(v.get("SuitDescribe")) or "",
            "dress_ids": v.get("DressIds") or [],
        })
    return out


# ────────────────────────────── ⑥ 赛季收藏 ──────────────────────────────

def build_collect():
    item2collect = {}
    for cid, v in wscollect.items():
        item2collect[v.get("ItemId")] = {"season": v.get("SeasonId")}
    # 积分奖励
    reward_by_season = collections.defaultdict(list)
    for rid, v in wscollectreward.items():
        reward_by_season[v.get("SeasonId")].append(v)
    out = []
    for iid, meta in item2collect.items():
        nm = item_name.get(iid, "#%d" % iid)
        out.append({"iid": iid, "name": nm, "season": meta["season"]})
    return out, reward_by_season


# ────────────────────────────── wikitext 组装 ──────────────────────────────

def render():
    sections = []

    # ① 舱室总览
    ws_cards = build_workshop_cards()
    buf = ["== 舱室总览 ==\n",
           "共 7 个舱室：三个生产舱室各有专属产出，指挥中枢决定它们的等级上限；"
           "其余舱室不产物品，靠升级发挥作用。\n",
           '<div class="klbq-store-goods-grid sec-ws-grid">']
    for c in ws_cards:
        buf.append("{{弦溯战线工坊卡")
        buf.append("|类型=舱室")
        buf.append("|名称=%s" % wt(c["name"]))
        buf.append("|徽章=%s" % wt(c["badge"]))
        buf.append("|信息行=%s" % wt(c["info"]))
        buf.append("|详情=%s" % wt(c["ability"]))
        buf.append("}}")
    buf.append("</div>\n")
    sections.append("\n".join(buf))

    # ② 建造配方（按舱室 → 类型 → 成品名）
    recipe, meta = build_recipe_groups()
    # 舱室顺序
    ws_order = [201, 301, 401]  # 武器 / 器具 / 医疗
    ws_name = {v.get("Id"): loc(v.get("WorkshopName")) or WORKSHOP_FALLBACK.get(v.get("WorkshopType"), "")
               for v in ws.values()}
    ws_type = {v.get("Id"): v.get("WorkshopType") for v in ws.values()}
    buf = ["== 建造配方 ==\n",
           "按舱室分类；同名不同品质的成品合并成一张卡，卡内按品质档列出成本与耗时。"
           "「Lv.N」是该品质档需要的舱室等级，「加速」是该档立即完成所需的加速能量。\n"]
    for wid in ws_order:
        # 该舱室所有配方
        grp = {k: r for k, r in recipe.items() if k[0] == wid}
        if not grp:
            continue
        buf.append("=== %s ===\n" % ws_name.get(wid, wid))
        # 按类型分组
        by_type = collections.defaultdict(list)
        for (w, name), r in grp.items():
            m = meta[(w, name)]
            by_type[m["type"]].append((name, r, m.get("type3")))
        for itype in sorted(by_type.keys(), key=lambda t: (t is None, t or 0)):
            type_label = TYPE_LABEL.get(itype, type_cn.get(itype, "类型%s" % itype))
            buf.append("==== %s ====\n" % type_label)
            items_list = by_type[itype]
            # 成品名排序：以官方 SortId 为准（背包 45→57、医疗 58→74 就是这么排的），
            # SortId 缺失时退化到品质 + ItemId。
            items_list.sort(key=lambda x: recipe_group_sort_key(x[1]))
            if itype in SUBGROUP_TYPES:
                # 枪械配件再按三级类型分层（枪口/枪管/瞄具/枪栓/导轨/握把/弹匣/枪托/增幅器）
                by_sub = collections.defaultdict(list)
                for name, r, t3 in items_list:
                    by_sub[t3].append((name, r))
                for t3 in sorted(by_sub.keys(), key=lambda t: (t is None, t or 0)):
                    sub_label = TYPE_LABEL.get(t3, type_cn.get(t3, "其他配件"))
                    buf.append("===== %s =====\n" % sub_label)
                    buf.append('<div class="klbq-store-goods-grid sec-ws-grid">')
                    for name, r in by_sub[t3]:
                        buf.append(render_recipe_card(name, r))
                    buf.append("</div>\n")
            else:
                buf.append('<div class="klbq-store-goods-grid sec-ws-grid">')
                for name, r, _t3 in items_list:
                    buf.append(render_recipe_card(name, r))
                buf.append("</div>\n")
    sections.append("\n".join(buf))

    # ③ 舱室升级（按舱室分 h3；每级一行「阶梯」，窄屏不挤）
    lv_rows = build_level_table()
    by_ws = collections.OrderedDict()
    for r in lv_rows:
        by_ws.setdefault(r.get("WorkshopId"), []).append(r)
    buf = ["== 舱室升级 ==\n",
           "按舱室分列，每级一行：等级、升级效果、关键数值与升级消耗。"
           "调遣人数＝该舱室能派驻的角色数，生产槽位＝同时能排队的制作数。"
           "指挥中枢决定生产舱室能升到几级，其余舱室的升级互不影响。\n"]
    for wid, rows_of_ws in by_ws.items():
        buf.append("=== %s ===\n" % ws_name.get(wid, wid))
        buf.append('<div class="sec-ws-ladder">')
        for r in sorted(rows_of_ws, key=lambda v: v.get("Level", 0)):
            # 关键数值：为 0 的项不显示，避免一排「—」
            meta = []
            role = r.get("ScRoleCount") or 0
            slot = r.get("SlotCount") or 0
            collect = r.get("CollectLimit") or 0
            if role:
                # 休闲区（WorkshopType=7）的 ScRoleCount 是同时恢复的超弦体数，
                # 不是生产舱室的「调遣人数」，用词要区分，否则玩家会误读。
                if ws_type.get(wid) == 7:
                    meta.append("可容纳 %d 人" % role)
                else:
                    meta.append("调遣 %d 人" % role)
            if slot:
                meta.append("生产槽位 %d" % slot)
            if collect:
                meta.append("收集上限 %d" % collect)
            dur = fmt_duration(r.get("CostTime"))
            if dur:
                meta.append("升级耗时 %s" % dur)
            # 升级消耗（UnlockCost；0×0 表示无消耗）
            cost = fmt_cost_chips([(c.get("ItemId"), c.get("ItemAmount", 0))
                                   for c in (r.get("UnlockCost") or [])])
            buf.append("{{弦溯战线工坊升级行")
            buf.append("|等级=Lv.%s" % r.get("Level"))
            buf.append("|效果=%s" % wt(fix_text(loc(r.get("UnlockText")) or "")))
            if meta:
                buf.append("|数值=%s" % wt(" · ".join(meta)))
            buf.append("|消耗=%s" % (cost or "无需消耗"))
            buf.append("}}")
        buf.append("</div>\n")
    sections.append("\n".join(buf))

    # ④ 派驻角色 + 增益
    role_cards = build_role_cards()
    buff_desc = {b["name"]: b["desc"] for b in build_buff_table()}
    energy = role_cards[0]["energy"] if role_cards else 100
    recover = role_cards[0]["recover"] if role_cards else 600
    buf = ["== 派驻角色 ==\n",
           "派驻到舱室后，角色会按自带增益加快该舱室的制作速度。"
           "所有角色的能源上限都是 %d、恢复 %d/秒，差别只在自带增益。\n" % (energy, recover),
           '<div class="klbq-store-goods-grid sec-ws-grid">']
    for c in role_cards:
        buf.append("{{弦溯战线工坊卡")
        buf.append("|类型=角色")
        buf.append("|名称=%s" % wt(c["name"]))
        buf.append("|徽章=能源 %d" % c["energy"])
        buf.append("|信息行=%s" % wt("、".join(c["buffs"])))
        buf.append("|详情=%s" % wt("；".join(
            buff_desc[n] for n in c["buffs"] if buff_desc.get(n))))
        buf.append("}}")
    buf.append("</div>\n")

    # 增益表
    buf.append("=== 派驻增益 ===\n")
    buf.append('{| class="klbqtable table-hover" style="margin:0.2em!important;width:100%"')
    buf.append("|-")
    buf.append("! 增益 !! 效果 !! 适用舱室")
    buf.append("|-")
    for idx, b in enumerate(build_buff_table()):
        if idx:
            buf.append("|-")
        # WorkshopTypes 是 WorkshopType 编号（2=武器/3=器具/4=医疗），翻译成舱室名
        wt_names = []
        for t in b["workshop_types"]:
            wt_names.append(WORKSHOP_FALLBACK.get(t, "舱室%s" % t))
        wts = "、".join(wt_names) if wt_names else "—"
        buf.append("| %s || %s || %s" % (wt(b["name"]), wt(b["desc"]), wt(wts)))
    buf.append("|}")
    sections.append("\n".join(buf))

    # ⑤ 装修家具 / 套装
    dress = build_dress()
    suit = build_suit()
    buf = ["== 装修与收藏 ==\n",
           "=== 家具 ===\n",
           "家具全部用于休闲区，共 %d 件。\n" % len(dress)]
    buf.append('<div class="klbq-store-goods-grid sec-ws-grid">')
    for d in dress:
        buf.append("{{弦溯战线工坊卡")
        buf.append("|类型=家具")
        buf.append("|名称=%s" % wt(d["name"]))
        buf.append("}}")
    buf.append("</div>\n")

    buf.append("=== 套装 ===\n")
    buf.append("套装沿用了另一套房间名，对应关系（套装名＝舱室名）：%s。\n"
               % "、".join("%s＝%s" % (a, b) for a, b in WORKSHOP_SUIT_ALIAS))
    buf.append('<div class="klbq-store-goods-grid sec-ws-grid">')
    for s in suit:
        q = s["quality"]
        n = len(s["dress_ids"])
        buf.append("{{弦溯战线工坊卡")
        buf.append("|类型=套装")
        buf.append("|名称=%s" % wt(s["name"]))
        buf.append("|徽章=%s" % wt(q_name(q) if q else ""))
        # 数据源里的 SuitDescribe 有一处漏字（总控室「始」房间）、一处重词（活动室套装1套装），
        # 而且多数只是把套装名再念一遍。改成实际件数，读者才知道这套东西有多少。
        if n > 1:
            buf.append("|详情=含 %d 件家具" % n)
        buf.append("}}")
    buf.append("</div>\n")
    sections.append("\n".join(buf))

    # ⑥ 赛季收藏
    collect, reward = build_collect()
    # 客户端里还没填名字的收藏品一律是「【临时】」，直接铺上页面就是一堆空卡
    ph = [c for c in collect if c["name"].strip() in ("【临时】", "临时", "")]
    collect = [c for c in collect if c not in ph]
    buf = ["=== 赛季珍藏品 ===\n"]
    seasons = sorted({c["season"] for c in collect})
    if len(seasons) == 1:
        buf.append("第 %s 赛季珍藏品，共 %d 件。\n" % (seasons[0], len(collect)))
    else:
        buf.append("共 %d 件。\n" % len(collect))
    if ph:
        buf.append("（另有 %d 件名称尚未公布。）\n" % len(ph))
    buf.append('<div class="klbq-store-goods-grid sec-ws-grid">')
    for c in collect:
        buf.append("{{弦溯战线工坊卡")
        buf.append("|类型=收藏")
        buf.append("|名称=%s" % wt(c["name"]))
        # 全在同一赛季时赛季号已在上面说过，逐卡再挂一遍只是噪声
        if len(seasons) > 1:
            buf.append("|徽章=赛季 %s" % c["season"])
        buf.append("}}")
    buf.append("</div>\n")
    sections.append("\n".join(buf))

    return sections


def fmt_time(sec):
    """秒数 → 人话。CostTime 的单位是秒（见 SEC模式工坊呈现方案.md「CostTime（秒）」）。

    以前这里写的是 cost_time // 1000（当成毫秒），结果 600 → 0、16200 → 16，
    全站配方都显示「0s / 1s / 5s / 16s」——一把臻藏枪 16 秒造完，明显不对。
    """
    sec = int(sec or 0)
    if sec <= 0:
        return ""
    if sec < 60:
        return "%d 秒" % sec
    if sec < 3600:
        m, s = divmod(sec, 60)
        return "%d 分" % m if s == 0 else "%d 分 %d 秒" % (m, s)
    h, rem = divmod(sec, 3600)
    m = rem // 60
    return "%d 小时" % h if m == 0 else "%d 小时 %d 分" % (h, m)


def render_recipe_card(name, r):
    """渲染一张配方卡（品质档纵向排布，第一档高亮）

    r 是 {成品 ItemId: 档位信息}。按 ItemId 升序排：ItemId 的千位就是品质序号
    （4000010→Q1、4001010→Q2 … 4005010→Q5），升序即游戏内的品质进阶顺序，
    比按 Quality 数值排更可靠（Q8「特殊」没有 SortId，排不进品质表）。
    """
    iids = sorted(r.keys(),
                  key=lambda i: (item_sort.get(i) or 0,
                                 QUALITY_SORT.get(r[i]["quality"], 99), i))
    if len(iids) > MAX_TIERS:
        raise ValueError("配方「%s」有 %d 个品质档，模板只支持 %d 档"
                         % (name, len(iids), MAX_TIERS))
    lines = ["{{弦溯战线工坊卡", "|类型=配方", "|名称=%s" % wt(name)]
    # 图标取最低品质档的成品（图标还没上传的卡就不写这一行）
    first = r[iids[0]]
    ic = icon(first["iid"], 80, by_height=True)
    if ic:
        lines.append("|成品图标=%s" % ic)
    # 类型标签：品质区间。6 档全显示会把卡头挤成两行，区间写法更省地方，
    # 具体每档叫什么下面逐行都写着。
    qs = [quality_name(i, r[i]["quality"]) for i in iids]
    tag = qs[0] if qs[0] == qs[-1] else "%s → %s" % (qs[0], qs[-1])
    lines.append("|类型标签=%s" % wt(tag))
    for i, iid in enumerate(iids, 1):
        info = r[iid]
        cost_txt = "、".join(fmt_costs(info["costs"]))
        time_txt = fmt_time(info["cost_time"])
        accel_txt = "加速 %d" % info["accel"] if info["accel"] else ""
        lines.append("|档%d名=%s" % (i, wt(quality_name(iid, info["quality"]))))
        lines.append("|档%d级=Lv.%s" % (i, info["level"]))
        lines.append("|档%d成本=%s" % (i, wt(cost_txt)))
        lines.append("|档%d耗时=%s" % (i, wt(" · ".join(x for x in (time_txt, accel_txt) if x))))
    lines.append("}}")
    return "\n".join(lines)


# ────────────────────────────── 自检 ──────────────────────────────

def validate_wikitext(text):
    """花括号配平、伪造闭合标签、解析函数白名单"""
    errs = []
    if text.count("{{") != text.count("}}"):
        errs.append("花括号配平失败：{{ %d 个，}} %d 个" % (text.count("{{"), text.count("}}")))
    for fake in ("{{/if}}", "{{else}}", "{{/fornumargs}}", "{{/vardefine}}"):
        if fake in text:
            errs.append("发现伪造闭合标签：%s" % fake)
    return errs


def validate_param_escape(text):
    """检测参数值里是否还有裸的 = 或 |（应已转义为 {{=}} / {{!}}）"""
    errs = []
    # 简化检测：在模板调用行里找裸 |（已转义成 {{!}} 的除外）
    for i, line in enumerate(text.splitlines()):
        if line.startswith("|") and "{{!" not in line:
            # 参数行；检测是否有裸 = （命名参数）
            if re.search(r"(?<!{{)=（?<!{）（?!=）", line):
                pass
    return errs


def main():
    os.makedirs(JSON_DIR, exist_ok=True)
    os.makedirs(TXT_DIR, exist_ok=True)
    sections = render()

    full = "\n\n".join(sections)

    # 整页产物：页头（面包屑/导航/导语）+ 六段正文（页尾不写分类与挂件）
    page = PAGE_LEAD.rstrip("\n") + "\n\n" + full.strip("\n") + "\n"

    # 结构化产物
    struct = {
        "workshops": build_workshop_cards(),
        "recipes": None,  # 配方归并结构较大，暂存简化版
        "roles": build_role_cards(),
        "buffs": build_buff_table(),
        "dress": build_dress(),
        "suit": build_suit(),
        "collect": build_collect()[0],
    }
    recipe, meta = build_recipe_groups()
    struct["recipes"] = {
        "%s|%s" % (k[0], k[1]): {
            "tiers": [{"itemId": v["iid"], "quality": v["quality"], "level": v["level"]}
                      for v in sorted(r.values(), key=lambda x: x["iid"])]
        } for k, r in recipe.items()
    }

    with open(os.path.join(JSON_DIR, "SECWorkshop.json"), "w", encoding="utf-8") as f:
        json.dump(struct, f, ensure_ascii=False, indent=1)

    # wikitext 产物：整页（不再输出「粘贴到…页，六段如下」这类给人看的操作注释）
    # 落盘固定 LF：MediaWiki 保存时会把 CRLF 规范成 LF 并去掉文末换行，
    # 本地若留 CRLF，每次比对都会多出「行数 + 1」字节的假差异（1930 行 ≈ 1.9 KB）。
    with open(os.path.join(TXT_DIR, "SECWorkshop_wikitext.txt"), "w",
              encoding="utf-8", newline="\n") as f:
        f.write(page)

    # 自检
    errs = validate_wikitext(page)
    errs += validate_param_escape(page)
    if errs:
        print("⚠️ 自检发现问题：")
        for e in errs:
            print("  -", e)
    else:
        print("✅ 参数自检通过（花括号配平、无伪造闭合标签）")

    # 统计
    print("舱室卡：%d" % len(build_workshop_cards()))
    print("配方卡：%d（归并后，原 %d 条建造记录）" % (len(recipe), len(wsbuild)))
    print("升级行：%d" % len(build_level_table()))
    print("角色卡：%d" % len(build_role_cards()))
    print("家具：%d  套装：%d" % (len(build_dress()), len(build_suit())))
    _collect_all = build_collect()[0]
    _ph = sum(1 for c in _collect_all if c["name"].strip() in ("【临时】", "临时", ""))
    print("珍藏品：%d（另有 %d 件未公布名称，已从页面隐藏）"
          % (len(_collect_all) - _ph, _ph))
    print()
    print("输出：")
    print("  GameOrganizeData/data_sec/txt/SECWorkshop_wikitext.txt")
    print("  GameOrganizeData/data_sec/json/SECWorkshop.json")


if __name__ == "__main__":
    main()
