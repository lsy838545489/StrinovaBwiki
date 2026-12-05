# -*- coding: utf-8 -*-
"""modules_sec/generate_sec_monsters.py

PaperMan（搜打撤 / SEC）模式 · 晶源体（野怪）与 Boss 掉落 · wiki 粘贴版 wikitext 生成

数据源：GameSourceDataCN_TYF/PaperMan/CSV/SEC*.json
输出：  GameOrganizeData/data/SECMonsters.json            （结构化中间产物，便于二次加工）
        GameOrganizeData/data/SECMonsters_掉落图鉴_{基点,升变,危峰}.txt
                                                          （三档各一页：卡片 + Boss 阶段 + 容器池）
        容器全表与反向索引由 generate_sec_drops.py 按三档产出，本模块不再写

设计取舍（与 generate_sec_items.py 的模块路线对照）：
  · 物品图鉴走 Lua 模块，是因为 159 张卡要按 sortId 排序 + 多维度筛选排序 + 数据随版本推送；
    晶源体只有 10 类卡、Boss 只有 6 个阶段、容器总览 52 行，量级差两个数量级，
    用「Python 生成 wikitext → 人工粘贴」更划算，改版时重跑脚本覆盖粘贴即可。
  · 筛选与排序不依赖 Lua 模块：Widget:CardSelectGallery 是纯 DOM 实现
    （读 .gallerygrid-item 上的 data-param* / data-sort-*，用 inline order 重排），
    所以静态粘贴的卡片照样能筛选、能排序。
  · 仍然需要的 wiki 端资产（卡片模板、样式、筛选栏）与走不走模块无关，两条路都要写。

链路：SECLootBox(容器) → SECLootBoxDistribution_SEC01Normal(容器→组)
      → SECItemGroup(组→RefreshId 池) → SECItemRefreshRule(RefreshId→ItemId+权重) → SECItem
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

# 容器分段约定
MONSTER_RANGE = (20101, 20205)      # 野怪晶骸容器
CORE_RANGE = (20301, 20306)         # Boss 晶骸核心容器

# 物品类型 ID → 中文名（与 SECItemType 对齐的简写口径）
TYPE_NAME = {
    801: "武器", 802: "弹匣", 803: "护甲", 804: "弹链", 805: "瞄准镜",
    806: "消耗品", 807: "材料", 808: "饰品", 809: "近战",
    814: "枪械组件", 815: "钥匙", 816: "配件组件", 817: "礼包",
    818: "礼盒", 819: "收藏品", 820: "图纸",
}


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


# 占位物品：游戏里还没做出来、名称写成「【敬请期待】」的空壳。
# 与 generate_sec_drops / generate_sec_attachments 同名口径，三处保持一致。
PLACEHOLDER_HINTS = ("敬请期待",)


def is_placeholder(name):
    return any(h in (name or "") for h in PLACEHOLDER_HINTS)


# 分布表引用了 SECItemGroup 里不存在的组：只报警一次，不补造空组。
# 已知案例：基点 20205（隧魔）→ 120205101（升变/危峰的同名组都存在）。
MISSING_GROUPS = set()


def note_missing_group(cid, gid):
    key = (cid, gid)
    if key in MISSING_GROUPS:
        return
    MISSING_GROUPS.add(key)
    print("  ⚠️ 容器 %s（%s）引用的掉落组 %s 在 SECItemGroup 中不存在，已跳过"
          % (cid, box_name.get(cid, "?"), gid))


def wt(text):
    """wikitext 转义：竖线、等号、:: 都必须处理，否则参数会错位"""
    s = "" if text is None else str(text)
    s = s.replace("|", "{{!}}")
    s = s.replace("=", "{{=}}")
    s = s.replace("::", ": :")
    s = s.replace("\n", "<br>")
    return s.strip()


def pct(w, total):
    if not total:
        return 0.0
    return round(w * 100.0 / total, 1)


def fmt_pct(v):
    """统一一位小数（8% → 8.0%），避免 8% 与 13.5% 混排；100 不补小数。"""
    if v >= 99.95:
        return "100%"
    return "%.1f%%" % float(v)


# ────────────────────────────── 取数 ──────────────────────────────

lb = load("SECLootBox")
grp = load("SECItemGroup")
rule = load("SECItemRefreshRule")
items = load("SECItem")
mli = load("SECMonsterLootInfo")
mgen = load("SECMonsterGenerateRules")
dist = load("SECLootBoxDistribution_SEC01Normal")
role = load("Role")
rprofile = load("RoleProfile")

box_name = {v["ContainerId"]: loc(v["ContainerName"]) for v in lb.values()}
box_skin = {v["ContainerId"]: v["SkinId"] for v in lb.values()}
item_name = {v["ItemId"]: loc(v.get("ItemName")) for v in items.values()}
item_type = {v["ItemId"]: v.get("ItemType") for v in items.values()}
item_q = {v["ItemId"]: v.get("Quality") for v in items.values()}


def _icon_id(v):
    """图标文件编号：多数等于 ItemId，少数共用贴图（阵列礼盒 4103001~3 → 4103303）"""
    p = v.get("ItemIconMainPath") or {}
    path = p.get("AssetPathName") if isinstance(p, dict) else p
    m = re.search(r"SCItem_(\d+)\.", str(path or ""))
    return int(m.group(1)) if m else v.get("ItemId")


item_icon = {v["ItemId"]: _icon_id(v) for v in items.values()}

by_refresh = collections.defaultdict(list)
for v in rule.values():
    by_refresh[v.get("RefreshId")].append(v)

cid2gid = {v["ContainerId"]: v["Groupid"] for v in dist.values()}

DEFAULT_DIST_TABLE = "SECLootBoxDistribution_SEC01Normal"

# 难度名 → 分布表。三档各一套组（组 id 首位 1/2/3），不能混用。
DIFF_TABLES = {
    "基点": "SECLootBoxDistribution_SEC01Normal",
    "升变": "SECLootBoxDistribution_SEC01Medium",
    "危峰": "SECLootBoxDistribution_SEC01Hard",
}

current_table = DEFAULT_DIST_TABLE


def CURRENT_DIST_TABLE():
    """当前生效的分布表名（use_difficulty 会改它，调用方据此还原）"""
    return current_table


def use_difficulty(table):
    """把「容器 → 组」映射切到指定难度的分布表，供三档掉落表复用同一套解析逻辑。

    三档各有一套独立的组（组 id 首位 1/2/3），容器数与池大小都不同，
    所以切表之后 container_pools / build_container_rows 等会自然地按该难度取数。
    调用方记得用完后切回 DEFAULT_DIST_TABLE。
    """
    global cid2gid, current_table
    cid2gid = {v["ContainerId"]: v["Groupid"] for v in load(table).values()}
    current_table = table
    return cid2gid

# ── 怪物身份：Role.RoleId == SECMonsterLootInfo.MonsterId ──
# Role.BluePrint 指向 /Game/PaperMan/Characters/SECMonsters/<原型>/，
# RoleProfile.NameCn 是官方中文名（ST_RoleName 表）。
monster_proto = {}
for v in role.values():
    bp = v.get("BluePrint", {}).get("AssetPathName", "")
    if "/SECMonsters/" in bp:
        monster_proto[v["RoleId"]] = bp.split("/SECMonsters/")[1].split("/")[0]

monster_cn = {}
monster_en = {}
for v in rprofile.values():
    if not isinstance(v, dict) or "NameCn" not in v:
        continue
    n = v["NameCn"]
    e = v.get("NameEn")
    monster_cn[v.get("RoleId")] = (n.get("LocalizedString") if isinstance(n, dict) else n)
    monster_en[v.get("RoleId")] = (e.get("LocalizedString") if isinstance(e, dict) else e)

# 难度名（SecMapDiff：DiffId 1/2/3 = 基态/升变/危峰；MapLevel 为 0 基下标）
diff_name = {}
for v in load("SecMapDiff").values():
    diff_name[v["DiffId"]] = loc(v.get("DiffName"))
MAP_LEVEL_DIFF = {0: 1, 1: 2, 2: 3}

# 品质（SECItemQualityRes，物资侧）：1 优秀 / 2 精致 / 3 卓越 / 4 完美 / 5 臻藏 / 6 传说
QUALITY_NAME = {}
for v in load("SECItemQualityRes").values():
    QUALITY_NAME[v["QualityId"]] = loc(v.get("Desc"))

# ── 稀有度：页面一律用游戏内名称，不写 Q 编号 ──
# 两套品质表的编号含义不同：
#   装备（803 枪械 / 814 防具 / 816 装配物组件）走 ItemQualityRes：5 = 传说、8 = 臻藏
#   物资走 SECItemQualityRes：5 = 臻藏、6 = 传说
# 但名称与排序两套一致（优秀 1 < 精致 2 < 卓越 3 < 完美 4 < 臻藏 6 < 传说 7），
# 所以展示层按**名称**合并：Q5 物资与 Q8 装备同为「臻藏」，必须归到同一行，
# 否则页面上会出现两个都叫「臻藏」的分组行。
# 色阶 1~6 对应模板的 sec-q1..sec-q6（臻藏 5、传说 6），星级也用它——
# 直接拿品质编号当星级会让装备的 Q8 显示成 8 星、物资的 Q5 显示成 5 星。
EQ_TYPE_PREFIX = ("803", "814", "816")
RARITY_BY_SYSTEM = {
    "eq": {1: "优秀", 2: "精致", 3: "卓越", 4: "完美", 5: "传说", 6: "传说", 8: "臻藏"},
    "mat": {1: "优秀", 2: "精致", 3: "卓越", 4: "完美", 5: "臻藏", 6: "传说"},
}
# 名称 → (排序值, 色阶)
RARITY_META = {
    "优秀": (1, 1), "精致": (2, 2), "卓越": (3, 3),
    "完美": (4, 4), "臻藏": (6, 5), "传说": (7, 6),
}
RARITY_UNKNOWN = ("特殊", 0, 7)


def is_equipment(iid):
    """803 枪械 / 814 防具 / 816 装配物组件 走装备品质编号，其余按物资解释。"""
    t = item_type.get(iid)
    return t is not None and str(t)[:3] in EQ_TYPE_PREFIX


def rarity_of(iid, q):
    """→ (名称, 排序值, 色阶)。名称取游戏内文案；越界品质回落「特殊」。"""
    system = "eq" if is_equipment(iid) else "mat"
    name = RARITY_BY_SYSTEM[system].get(q or 0)
    if not name:
        return RARITY_UNKNOWN
    rank, color = RARITY_META[name]
    return name, rank, color


def quality_text(q, iid=None):
    """稀有度 → 星级 + 名称（装备与物资各按自己的编号表解释）"""
    if not q:
        return ""
    if iid is None:
        name, color = QUALITY_NAME.get(q) or "", q
    else:
        name, _rank, color = rarity_of(iid, q)
    stars = "★" * int(color)
    return "%s %s" % (stars, name) if name else stars

# 地图名：弦溯战线模式地图 = 维里昂裂隙（wiki 模式页《战斗模式/弦溯战线》"模式地图"字段）
# MapId 4201 / 4203 是该地图的两个地图实例 ID
MAP_NAME = "维里昂裂隙"


def _flatten_rids(rids, depth=0):
    """把组里的 Items 展开成刷新池 ID（RefreshId）。

    新版数据 Items 里直接装 RefreshId；旧版或异常数据可能嵌一层组 ID。
    generate_sec_items._build_loot_index 会展开嵌套组，这里必须对齐，
    否则同一物品在两个页面算出的池权重和会不同（反向查询与物品图鉴打架）。

    加深度上限只是防脏数据自引用，正常数据 depth 只会是 0 或 1。
    """
    out = []
    for rid in rids or []:
        if rid in by_refresh:
            out.append(rid)
        elif depth < 3 and str(rid) in grp:
            out.extend(_flatten_rids(grp[str(rid)].get("Items"), depth + 1))
    return out


def aggregate_pool(rids):
    """把一个组的全部池合并，并按 ItemId 聚合。

    2026-11 新版数据：一个组只挂 1 个池，且**同一 ItemId 会因堆叠数不同出现多行**
    （如 激化晶体 有 ×4、×5 两行，权重各 5228 万 / 2.477 亿）。
    这里按 ItemId 合并权重（= 抽中该物品的总概率），堆叠取区间。

    占位物品（名称含「敬请期待」，游戏里还没做出来、**实际抽不到**）在这里就剔除：
    图鉴的 chips/数量、表页的抽中率分母都走本函数，只在一处过滤，三档与三张页面才能同口径。
    既然抽不到，它们的权重也不该留在分母里——否则其余物品的概率会被系统性压低
    （本档最大 -0.029% 相对值）。判断依据来自游戏内实测：这些条目只会占配置位，不会真的出货。
    """
    agg = collections.OrderedDict()
    for rid in _flatten_rids(rids):
        for r in by_refresh.get(rid, []):
            w = r.get("NormalWeight") or 0
            if w <= 0:
                continue
            i = r["ItemId"]
            if is_placeholder(item_name.get(i, "")):
                continue
            smin = r.get("RefreshStackMin") or 1
            smax = r.get("RefreshStackMax") or 1
            if i in agg:
                pw, pmin, pmax = agg[i]
                agg[i] = (pw + w, min(pmin, smin), max(pmax, smax))
            else:
                agg[i] = (w, smin, smax)
    rows = [(i, w, smin, smax) for i, (w, smin, smax) in agg.items()]
    rows.sort(key=lambda x: -x[1])
    return rows


def container_pools(cid):
    """返回 (组行, [(池 id, [(itemId, weight, stackMin, stackMax)])])

    新版数据一个组只有 1 个池（组.Items 里只挂自身），所以调用方取 pools[0][1]
    即为该容器的全部掉落项（已按 ItemId 聚合）。
    """
    gid = cid2gid.get(cid)
    g = grp.get(str(gid)) if gid else None
    if g is None:
        if gid:
            note_missing_group(cid, gid)
        return None, []
    rids = g.get("Items", [])
    return g, [(rids[0] if rids else None, aggregate_pool(rids))]


def container_candidates(cid):
    """容器所有池里枚举的全部物品 ID（含权重为 0 的行）——即"候选池"口径。

    权重为 0 表示这个容器掉不出该物品，但物品仍在候选池里。
    """
    gid = cid2gid.get(cid)
    g = grp.get(str(gid)) if gid else None
    if g is None:
        return []
    ids = []
    for rid in _flatten_rids(g.get("Items")):
        for r in by_refresh.get(rid, []):
            iid = r.get("ItemId")
            if iid is not None and iid not in ids:
                ids.append(iid)
    return ids


def piece_dist(g):
    """DropCnt（7 元数组，对应 0~6 件）→ [(件数, 百分比)]，只留非零"""
    if not g:
        return []
    out = []
    for n, p in enumerate(g.get("DropCnt") or []):
        if p:
            out.append((n, p))
    return out


def piece_text(pieces):
    """件数概率的可读文本。

    2026-12 版数据起 DropCnt 改成百万分比（合计 1000000 = 100%），
    旧数据是百分数（合计 100）。这里按合计数量级判断单位，避免出现「150000%」；
    合计不等于 100% 时按方向标注：不足为「数据不完整」，超出为「超出 100%」
    （首领六阶段的 DropCnt 合计就是 110%~125%，不是缺失）。
    """
    if not pieces:
        return "—"
    raw_total = sum(p for _, p in pieces)
    unit = 10000.0 if raw_total >= 10000 else 1.0
    txt = "、".join("%d 件 %s%%" % (n, "%g" % round(p / unit, 1)) for n, p in pieces)
    total = raw_total / unit
    if total < 100 - 0.05:
        txt += "（合计 %g%%，数据不完整）" % round(total, 1)
    elif total > 100 + 0.05:
        txt += "（合计 %g%%，超出 100%%）" % round(total, 1)
    return txt


def pool_summary(rows, top=6):
    """池内条目按物品类型统计：取前 top 大类，其余合并为「其他」"""
    c = collections.Counter(item_type.get(iid) for iid, *_ in rows)
    items = sorted(c.items(), key=lambda x: -x[1])
    head = items[:top]
    tail = items[top:]
    out = " · ".join("%s %d" % (TYPE_NAME.get(k, k), v) for k, v in head)
    if tail:
        # 把「其他 N 类」的条数也写出来，否则构成列的显式项加起来对不上池规模
        out += " · 其他 %d 类 %d 项" % (len(tail), sum(v for _, v in tail))
    return out


def split_pools(pools):
    """把一个容器的池拆成「通用大池」和「限定池」。

    判据：若最大池条目数 ≥ 次大池的 3 倍，则最大池是通用大池，其余是限定池
    （必掉池、弹药/材料限定池等）；否则所有池规模相当 —— 全是限定池，合并成一个池。
    """
    nonempty = [(rid, rs) for rid, rs in pools if rs]
    if not nonempty:
        return [], []
    sizes = sorted((len(rs) for _, rs in nonempty), reverse=True)
    if len(sizes) > 1 and sizes[0] >= 3 * sizes[1]:
        big = None
        for rid, rs in nonempty:
            if len(rs) == sizes[0]:
                big = rs
                break
        limited = [rs for _, rs in nonempty if rs is not big]
        return big, limited
    merged = [r for _, rs in nonempty for r in rs]
    return merged, []


def name_with_quality(item_id):
    """物品名 + 品质星级"""
    return "%s（%s）" % (item_name.get(item_id, "?"), quality_text(item_q.get(item_id), item_id))


def pool_groups(rows):
    """把池内物品按稀有度分组：[(排序值, 名称, 色阶, [物品名…]), …]，高→低、同级内按权重降序。

    分组键是**游戏内稀有度名称**而不是品质编号：Q5 物资与 Q8 装备都叫「臻藏」，
    必须合到同一行；只按编号分组会拆出两个同名「臻藏」的分组行。
    """
    entries = []
    for i, w, _, _ in rows:
        name, rank, color = rarity_of(i, item_q.get(i))
        entries.append((rank, name, color, w or 0, item_name.get(i, "?")))
    entries.sort(key=lambda e: (-e[0], -e[3]))
    groups = []
    for rank, name, color, _w, nm in entries:
        if not groups or groups[-1][0] != rank:
            groups.append((rank, name, color, []))
        if nm not in groups[-1][3]:
            groups[-1][3].append(nm)
    return groups


def names_by_quality(rows, mark_all=False):
    """按稀有度降序排物品名。

    同名不同稀有度（北极星 优秀/精致/卓越/完美）会**合并成一个条目**
    写成「名（优秀~完美）」，既不丢信息也不会让长名单膨胀；
    条目按该名称出现的最高稀有度排序。
    mark_all=True 时逐条标稀有度（用于条目很少的短列表，让顺序一眼可见）。
    """
    entries = []
    for i, w, _, _ in rows:
        name, rank, _color = rarity_of(i, item_q.get(i))
        entries.append((item_name.get(i, "?"), rank, name, w or 0))
    entries.sort(key=lambda e: (-e[1], -e[3]))

    if mark_all:
        return ["%s（%s）" % (nm, name) for nm, rank, name, w in entries]

    qual = collections.OrderedDict()
    for nm, rank, name, w in entries:
        qual.setdefault(nm, [])
        if name not in qual[nm]:
            qual[nm].append(name)
    order = sorted(qual.keys(), key=lambda nm: -max(RARITY_META[x][0] for x in qual[nm]))
    out = []
    for nm in order:
        names = sorted(qual[nm], key=lambda x: RARITY_META[x][0])
        if len(names) == 1:
            out.append(nm)
        else:
            ranks = [RARITY_META[x][0] for x in names]
            if ranks == list(range(min(ranks), max(ranks) + 1)):
                out.append("%s（%s~%s）" % (nm, names[0], names[-1]))
            else:
                out.append("%s（%s）" % (nm, "、".join(names)))
    return out


def container_type(cid):
    """容器的来源大类（1xxxx = 地图场景里摆放的实体容器；2xxxx = 怪物/首领掉落）"""
    if MONSTER_RANGE[0] <= cid <= MONSTER_RANGE[1]:
        return "野怪掉落容器"
    if CORE_RANGE[0] <= cid <= CORE_RANGE[1]:
        return "首领掉落容器"
    if cid == 80001:
        return "空投箱"
    if cid == 30101:
        return "据点战利品箱"
    return "地图场景容器"


# 容器子类：按 ID 段划分（ID 段本身就是官方的分组方式）
CONTAINER_SUBCATS = [
    (10000, 10999, "保险箱 / 特殊箱"),
    (11000, 11999, "箱柜 / 货架"),
    (12000, 12999, "晶簇"),
    (13000, 13999, "装备 / 弹药 / 医疗"),
    (14000, 14999, "随身容器 / 终端"),
    (15000, 15999, "地面散落"),
    (20100, 20199, "普通档晶骸"),
    (20200, 20299, "精英档晶骸"),
    (20300, 20399, "晶骸核心"),
    (30100, 30199, "怪物据点"),
    (80000, 80999, "空投补给"),
]


def container_subcat(cid):
    for lo, hi, name in CONTAINER_SUBCATS:
        if lo <= cid <= hi:
            return name
    return "—"


def tier_of(cid):
    """201xx = 普通档，202xx = 精英档，203xx = Boss"""
    if 20100 <= cid <= 20199:
        return 1, "普通档"
    if 20200 <= cid <= 20299:
        return 2, "精英档"
    if 20300 <= cid <= 20399:
        return 3, "Boss"
    return 0, ""


# ────────────────────────────── 晶源体（Boss 另算） ──────────────────────────────

# 怪物 ID → 容器
mon2cid = {}
for v in mli.values():
    mon2cid[v["MonsterId"]] = v["MonsterContainerId"]

# 怪物 ID → 刷怪规则
mon_rules = collections.defaultdict(list)
for k, v in mgen.items():
    for mid in v.get("MonsterId") or []:
        mon_rules[mid].append((k, v))

# 容器 → 怪物 ID 列表（713 与 705 共用容器）
cid2mons = collections.defaultdict(list)
for mid, cid in mon2cid.items():
    cid2mons[cid].append(mid)

# ── 刷怪规则的人话翻译 ──
TRIGGER_CN = {
    "GenerateFollowPlayerPosition": "随玩家出现",
    "SeriesWave": "波次链",
}

# 波次链：规则 6/7/8/9 的 SeriesWave = [6,7,8,9] → 环 1~4
# 注意：SeriesWave 里是 int，表的行 key 是 str，统一按 int 存与查
chain_of = {}
for _mid, _lst in mon_rules.items():
    for rid, rv in _lst:
        ch = rv.get("SeriesWave") or []
        for i, r in enumerate(ch):
            chain_of.setdefault(int(r), (ch, i))


def cycle_no(rule_id):
    """规则 ID → 波次链第几环（1 基）"""
    try:
        rid = int(rule_id)
    except (TypeError, ValueError):
        return None
    if rid in chain_of:
        return chain_of[rid][1] + 1
    return None


def spawn_desc(mid):
    """把某只怪的刷怪规则翻译成一句人话"""
    rules = sorted(mon_rules.get(mid, []))
    if not rules:
        return "无专属刷怪配置"

    follow = False
    cycles = set()
    chain_len = 0
    pieces = set()
    dyn = set()
    pre = set()
    infinite = None
    for rid, rv in rules:
        trig = (rv.get("TriggerType") or "").split("::")[-1]
        if trig == "GenerateFollowPlayerPosition":
            follow = True
        c = cycle_no(rid)
        if c:
            cycles.add(c)
            chain_len = max(chain_len, len(chain_of.get(int(rid), ([], 0))[0]))
        cnt = len(rv.get("MonsterId") or [])
        wc = rv.get("WaveCount") or 0
        if wc >= 1000:
            infinite = "无限波次（清完 %d 波重置）" % (rv.get("WaveResetAfterClear") or 0)
        elif cnt > 1:
            pieces.add("一波 %d 只" % cnt)
        d = rv.get("WaveDynamicSpawnCount") or 0
        if d:
            dyn.add((rv.get("WaveDynamicSpawnInterval") or 0, d, rv.get("WaveMaxMonster") or 0))
        for p in (rv.get("PrerequisiteClearWaves") or []) + (rv.get("PrerequisiteStartWaves") or []):
            pc = cycle_no(p)
            if pc:
                pre.add(pc)

    bits = []
    if cycles:
        bits.append("波次链第 %s 环（共 %d 环）" % ("、".join(str(x) for x in sorted(cycles)), chain_len))
    if follow:
        bits.append("随玩家出现")
    if infinite:
        bits.append(infinite)
    if pieces:
        bits.append("、".join(sorted(pieces)))
    if dyn:
        intervals = sorted({d[0] for d in dyn})
        caps = sorted({d[2] for d in dyn})
        iv = "%g" % intervals[0] if len(intervals) == 1 else "%g~%g" % (intervals[0], intervals[-1])
        cap = str(caps[0]) if len(caps) == 1 else "%d~%d" % (caps[0], caps[-1])
        bits.append("每 %s 秒最多 %s 只" % (iv, cap))
    # 只占一环时才提前置条件（多环时提了会自相矛盾）
    if pre and len(cycles) == 1:
        pres = sorted(pre)
        if pres == list(range(1, max(pres) + 1)):
            bits.append("需先打完前 %d 环" % max(pres))
        else:
            bits.append("需先打完第 %s 环" % "、".join(str(x) for x in pres))
    return " · ".join(bits)


def monster_name(cid):
    """容器名去掉「晶骸」后缀 = 容器简称（仅作参考，怪物官方名以 RoleProfile 为准）"""
    nm = box_name.get(cid, "")
    for suf in ("晶骸", "晶骸核心"):
        if nm.endswith(suf):
            return nm[: -len(suf)]
    return nm


def build_monster_cards():
    """一只晶源体一张卡（按 MonsterId，13 只；705 与 713 共用容器 20105）"""
    cards = []
    for mid in sorted(mon2cid):
        cid = mon2cid[mid]
        if not (MONSTER_RANGE[0] <= cid <= MONSTER_RANGE[1]):
            continue
        g, pools = container_pools(cid)
        if g is None or not pools:
            continue
        pool_rows = pools[0][1]
        if not pool_rows:
            continue

        total = sum(w for _, w, _, _ in pool_rows) or 1
        top = [(item_name.get(i, "?"), pct(w, total)) for i, w, _, _ in pool_rows[:3]]
        top_items = [i for i, _, _, _ in pool_rows[:3]]
        pieces = piece_dist(g)
        p_tier, p_tier_name = tier_of(cid)

        # 刷怪规则标签
        rules = []
        for rid, rv in mon_rules.get(mid, []):
            cnt = len(rv.get("MonsterId") or [])
            desc = "规则 %s" % rid
            if cnt > 1:
                desc += " · %d 只" % cnt
            if rv.get("WaveCount") and rv["WaveCount"] > 100:
                desc += " · 无限波次"
            rules.append(desc)
        rules = list(dict.fromkeys(rules))

        # 出现方式：地图名 + 难度名 + 刷怪描述（去掉裸 RuleId）
        # 难度取刷怪规则实际所在的 MapLevel（生成规则只在 MapLevel 1 = 升变 配置）
        rule_lv = sorted({rv.get("MapLevel") for _rid, rv in mon_rules.get(mid, [])})
        if rule_lv:
            dname = diff_name.get(MAP_LEVEL_DIFF.get(rule_lv[0], 1), "")
            map_part = "%s · %s" % (MAP_NAME, dname)
        else:
            map_part = MAP_NAME
        tags = [map_part, spawn_desc(mid)]

        official = monster_cn.get(mid) or monster_name(cid)
        cards.append({
            "monsterId": mid,
            "name": official,
            "nameEn": monster_en.get(mid) or monster_proto.get(mid, ""),
            "proto": monster_proto.get(mid, ""),
            "badge": p_tier_name,
            "badgeColor": p_tier,
            "info": "晶骸容器 %d · Skin %d" % (cid, box_skin[cid]),
            "container": cid,
            "containerName": box_name[cid],
            "skin": box_skin[cid],
            "tier": p_tier,
            "tierName": p_tier_name,
            "pieces": pieces,
            "poolCount": len(pool_rows),
            "poolSummary": pool_summary(pool_rows),
            "top": top,
            "topItems": top_items,
            "tags": tags,
            "groupid": cid2gid.get(cid),
            "dropScore": g.get("DropScore"),
            "weightMap": {i: {"w": w, "pool": "掉落池", "total": total}
                          for i, w, _, _ in pool_rows},
        })
    return cards


def build_boss_cards():
    """Boss 卡片：711 = 莉莉丝(Lilith)、712 = KONG，两者共用晶骸核心 20301"""
    cards = []
    for mid in sorted(mon2cid):
        cid = mon2cid[mid]
        if not (CORE_RANGE[0] <= cid <= CORE_RANGE[1]):
            continue
        g, pools = container_pools(cid)
        if g is None or not pools:
            continue
        pool_rows = pools[0][1]
        if not pool_rows:
            continue
        gtotal = sum(w for _, w, _, _ in pool_rows) or 1
        top = [(item_name.get(i, "?"), pct(w, gtotal)) for i, w, _, _ in pool_rows[:3]]
        top_items = [i for i, _, _, _ in pool_rows[:3]]
        cards.append({
            "monsterId": mid,
            "name": monster_cn.get(mid) or monster_name(cid),
            "nameEn": monster_en.get(mid) or monster_proto.get(mid, ""),
            "proto": monster_proto.get(mid, ""),
            "badge": "首领",
            "badgeColor": 3,
            "info": "晶骸核心 %d · Skin %d" % (cid, box_skin[cid]),
            "container": cid,
            "containerName": box_name[cid],
            "skin": box_skin[cid],
            "tier": 3,
            "tierName": "Boss",
            "pieces": piece_dist(g),
            "poolCount": len(pool_rows),
            "poolSummary": pool_summary(pool_rows),
            "top": top,
            "topItems": top_items,
            "tags": ["%s · 首领" % MAP_NAME, "穿越超阈截点后开启挑战",
                     "6 阶段递进（见阶段表）"],
            "groupid": cid2gid.get(cid),
            "dropScore": g.get("DropScore"),
            "weightMap": {i: {"w": w, "pool": "掉落池", "total": gtotal}
                          for i, w, _, _ in pool_rows},
        })
    return cards


# ────────────────────────────── Boss 阶段 ──────────────────────────────

# 内部难度键 → 游戏内难度名（SecMapDiff.DiffName）
# 组 id 前两位：12 基点 / 22 升变 / 32 危峰 / 90 空投（三档共用）
DIFF_PREFIX = {"12": "基点", "22": "升变", "32": "危峰"}
DIFF_DISPLAY = {"基点": "基点", "升变": "升变", "危峰": "危峰"}

# 图鉴页展示哪一档的首领阶段：基点档没有晶骸核心容器组，所以留作默认说明用；
# 实际每页按自己的 label 取（见 export_gallery）。
BOSS_STAGE_DIFF = "升变"


def build_boss_stages(diff_name=None):
    """SECBossConfig 的 6 档阈值 → 晶骸核心容器组。

    diff_name 给定时只保留该难度的阶段（外加三档共用的空投组），
    不传则返回全部档位（旧行为，供掉落图鉴页一次看全）。
    """
    bc = load("SECBossConfig")
    rows = []
    for k, v in bc.items():
        for rw in v.get("Reward", []):
            arr = rw.get("Array", [])
            if len(arr) != 3:
                continue
            gid = arr[1]
            g = grp.get(str(gid))
            if g is None:
                continue
            # 组 id → 容器 id：120301101 = "1" + "20301" + "0101"；90003 = 空投组
            gs = str(gid)
            cid = 80001 if gs == "90003" else int(gs[1:6])
            rows.append({
                "row": k,
                "bossId": v["BossId"],
                "groupId": v["GruopId"],
                "threshold": arr[0],
                "group": gid,
                "container": cid,
                "containerName": box_name.get(cid, ""),
                "humanNumber": v["HumanNumber"],
                "doorNumber": v["DoorNumber"],
            })
    # 难度口径：组 id 前两位决定档位，游戏内名称见 SecMapDiff
    for r in rows:
        r["diff"] = DIFF_PREFIX.get(str(r["group"])[:2], "空投")
    if diff_name:
        rows = [r for r in rows if r["diff"] in (diff_name, "空投")]
    # 按 难度 + 阈值 去重（多个 BossConfig 分组指向同一掉落组）
    uniq = {}
    for r in rows:
        uniq.setdefault((r["diff"], r["threshold"], r["group"]), r)
    rows = sorted(uniq.values(), key=lambda r: (r["diff"], r["threshold"]))

    stages = []
    for r in rows:
        # 组 id 与分布表里的容器组可能不同（2203xxx 是中等难度），按组 id 直接取池
        gg = grp.get(str(r["group"]))
        if gg is None:
            continue
        pool_rows = aggregate_pool(gg.get("Items", []))
        if not pool_rows:
            # 空投组 90003 只有组壳没有刷新行，池为空；留在表里就是 6 行空数据
            continue
        gtotal = sum(w for _, w, _, _ in pool_rows) or 1
        r["pieces"] = piece_dist(gg)
        r["poolCount"] = len(pool_rows)
        r["poolGroups"] = pool_groups(pool_rows) if pool_rows else []
        r["poolIds"] = [i for i, _, _, _ in pool_rows]
        r["poolSummary"] = pool_summary(pool_rows)
        r["top"] = [(item_name.get(i, "?"), pct(w, gtotal)) for i, w, _, _ in pool_rows[:3]]
        r["topItems"] = [i for i, _, _, _ in pool_rows[:3]]
        r["weightMap"] = {i: {"w": w, "pool": "掉落池", "total": gtotal}
                          for i, w, _, _ in pool_rows}
        stages.append(r)
    return stages


# ────────────────────────────── 容器总览 ──────────────────────────────

def build_container_rows():
    """容器总览数据：池条目数 = 池内物品数（新版一容器一池，已按 ItemId 聚合）"""
    rows = []
    for cid in sorted(box_name):
        g, pools = container_pools(cid)
        if g is None or not pools or not pools[0][1]:
            rows.append({"cid": cid, "name": box_name[cid], "type": container_type(cid),
                         "subcat": container_subcat(cid),
                         "group": cid2gid.get(cid), "pieces": [], "score": None,
                         "pool": 0, "pools": 0, "must": "—", "mustItemId": None,
                         "mustQty": "", "poolSummary": "—", "top": [], "topItems": [],
                         "bigCount": 0, "poolNames": [], "poolGroups": [],
                         "limitedNames": [], "poolRawNames": [], "limitedRawNames": [],
                         "poolItemIds": [], "limitedItemIds": [],
                         "candIds": container_candidates(cid),
                         "limited": [], "limitedCount": 0, "weightMap": {}})
            continue
        pool_rows = pools[0][1]
        total_items = len(pool_rows)
        total = sum(w for _, w, _, _ in pool_rows) or 1
        top = [(item_name.get(i, "?"), pct(w, total)) for i, w, _, _ in pool_rows[:3]]
        top_items = [i for i, _, _, _ in pool_rows[:3]]
        # 全量物品名：按稀有度降序（同级再按权重降序）
        pool_names = names_by_quality(pool_rows)
        groups = pool_groups(pool_rows)
        # 原始名 / 原始 ID：用于统计"全部容器并集"（展示名带品质后缀，不能拿来去重）
        pool_raw, pool_ids = [], []
        for i, w, _, _ in pool_rows:
            nm = item_name.get(i, "?")
            if nm not in pool_raw:
                pool_raw.append(nm)
            if i not in pool_ids:
                pool_ids.append(i)
        rows.append({
            "cid": cid, "name": box_name[cid], "type": container_type(cid),
            "subcat": container_subcat(cid),
            "group": cid2gid.get(cid), "pieces": piece_dist(g),
            "score": g.get("DropScore"), "pool": total_items,
            "pools": 1, "must": "—", "mustItemId": None,
            "mustQuality": None, "mustQty": "", "poolSummary": pool_summary(pool_rows),
            "top": top, "topItems": top_items,
            "bigCount": len(pool_rows),
            "poolNames": pool_names,
            "poolGroups": groups,
            "limitedNames": [],
            "poolRawNames": pool_raw,
            "limitedRawNames": [],
            "poolItemIds": pool_ids,
            "limitedItemIds": [],
            "candIds": container_candidates(cid),
            "limited": [], "limitedCount": 0,
            "weightMap": {i: {"w": w, "pool": "掉落池", "total": total}
                          for i, w, _, _ in pool_rows},
        })
    return rows


def build_reverse_index(cards, boss_cards, stages, rows):
    """反向索引：物品名 → [{掉落源名称, 类型, 品级, 抽中率, 池类型}]。

    供掉落图鉴页的「反向查询」Widget 使用：用户指定一个物品，反查哪个掉落源
    最容易出（按单件抽中率降序）。

    抽中率口径 = 单件抽中率 = 物品权重 ÷ 所属池的权重和（与卡片上显示的
    「掉落池内最高权重」一致）。当前数据模型里没有必掉标记，所有条目一律按
    权重占比计算，不做任何强制 100% 的特殊处理。

    掉落源三类：
      · 容器（地图场景/野怪/首领/据点/空投）
      · Boss 阶段（晶骸核心，阈值 1~6）
      · 晶源体（野怪，普通档/精英档）
    """
    inv = {}  # itemName -> list of entries

    def add(name, src_type, src_name, quality, rate, pool_type, weight, iid=None):
        if rate is None:
            return
        # 页面只显示游戏内稀有度名称（r），q 仅作旧前端兜底与排查用
        rname, rrank, _color = rarity_of(iid, quality) if iid is not None else ("", 0, 7)
        inv.setdefault(name, []).append({
            "src": src_name,          # 掉落源显示名
            "type": src_type,         # 容器 / Boss阶段 / 晶源体
            "q": quality,             # 原始品质编号（装备与物资两套编号不同，不要直接展示）
            "r": rname,               # 游戏内稀有度名称
            "rank": rrank,            # 排序用，输出前剔除
            "rate": round(rate, 3),   # 单件抽中率（百分比，保留 3 位小数）
            "pool": pool_type,        # 池类型，目前 weightMap 统一给「掉落池」
            "_raw": rate,             # 未取整值，仅用于排序，输出前剔除
        })

    # 1) 容器
    for r in rows:
        # 晶骸核心 20301~20306 由「Boss 阶段」分支单独表达（同一组），
        # 否则同一个概率会以「容器」「Boss阶段」两种身份各出现一遍
        if 20301 <= r["cid"] <= 20306:
            continue
        wm = r.get("weightMap") or {}
        for iid, info in wm.items():
            nm = item_name.get(iid)
            if nm is None:
                continue
            rate = info["w"] * 100.0 / info["total"] if info["total"] else 0.0
            add(nm, "容器", r["name"], item_q.get(iid), rate, info["pool"], info["w"], iid)

    # 2) Boss 阶段
    for s in stages:
        wm = s.get("weightMap") or {}
        # 同一档在普通/中等难度下概率不同，标签必须带难度，否则看起来像重复
        diff_tag = ("·" + DIFF_DISPLAY[s["diff"]]) if s.get("diff") in DIFF_DISPLAY else ""
        src = "%s（阶段 %d%s）" % (s.get("containerName") or "晶骸核心", s["threshold"] // 10 + 1, diff_tag)
        for iid, info in wm.items():
            nm = item_name.get(iid)
            if nm is None:
                continue
            rate = info["w"] * 100.0 / info["total"] if info["total"] else 0.0
            add(nm, "Boss阶段", src, item_q.get(iid), rate, info["pool"], info["w"], iid)

    # 3) 晶源体（野怪）
    for c in cards:
        wm = c.get("weightMap") or {}
        src = c["name"]
        for iid, info in wm.items():
            nm = item_name.get(iid)
            if nm is None:
                continue
            rate = info["w"] * 100.0 / info["total"] if info["total"] else 0.0
            add(nm, "晶源体", src, item_q.get(iid), rate, info["pool"], info["w"], iid)

    # 每个物品的掉落源列表按抽中率降序；同名物品可能有多个品级，按品级合并排序
    for nm in inv:
        inv[nm].sort(key=lambda e: (-e["_raw"], -(e.get("rank") or 0), e["src"]))
        for e in inv[nm]:
            e.pop("_raw", None)
            e.pop("rank", None)

    # 物品名排序（供前端下拉选择）
    return inv


# ────────────────────────────── wikitext 生成 ──────────────────────────────

CARD_TEMPLATE = "弦溯战线晶源体卡"
ICON_PATTERN = "弦溯战线图标_%d.png"
# 原先用的 klbq-store-goods-grid 只有「商城商品信息卡」模板会下发样式，
# 本页没引用那个模板 → 类名是死的，53 张卡一直整宽单列。
GRID_CLASS = "sec-drop-grid"

# 掉落池面板的排序说明。只在每页第一次出现时给一次——同一句话重复二十遍不会让人记住，
# 只会训练读者跳过整个面板。分组标题（Q1…Q8）本身已说明「按品质分组」。
POOL_NOTE = "按品质分组，组内按单件抽中率从高到低"


def grade_of(score, ctype=""):
    """掉落档次 → (显示词, 样式类)。用词而非 DropScore 数字，读者不用记分值含义。"""
    if ctype == "首领掉落容器":
        return ("首领", "grade-boss")
    s = score or 0
    if s == 0:
        return ("空投", "grade-air")
    if s >= 40:
        return ("顶级箱", "grade-top")
    if s >= 10:
        return ("精英", "grade-elite")
    return ("普通", "grade-normal")


def icon(item_id, size="18px"):
    """SEC 物品图标链接（图标命名与 模块:弦溯战线 一致）

    文件名用贴图编号（item_icon），不是 ItemId —— 阵列礼盒三张共用 4103303。
    """
    return "[[文件:%s|%s|link=]]" % (ICON_PATTERN % item_icon.get(item_id, item_id), size)


def ul_list(items):
    """生成 {{Ul|项1|项2|…}} 调用。

    站点有专门的 模板:Ul 用来在模板参数里渲染真正的 <ul>——
    参数里的 * 列表不会被 MediaWiki 解析成列表，这是模板内嵌列表的坑。
    列表项内部的竖线与等号必须转义（{{!}} / {{=}}），否则会被当成模板参数分隔符。
    """
    items = [i for i in items if i]
    if not items:
        return ""
    return "{{Ul|" + "|".join(wt(i) for i in items) + "}}"


def monster_card_wikitext(card):
    """通用掉落卡（模板:弦溯战线掉落卡）——晶源体 / Boss 阶段 / 容器三类共用

    参数顺序按「读者先想知道什么」排：名称 → 档次 → 出现方式 → 掉落内容 → 数值 → 编号。
    数值项（件数/池规模/池构成）现在是可选的：同档位共用的值由 .sec-drop-note 统一写一次，
    单卡不再重复，模板里 meta 块整块有 #if 兜底，不传就不渲染。
    """
    lines = []
    lines.append("{{弦溯战线掉落卡")
    lines.append("|名称=%s" % wt(card["name"]))
    lines.append("|徽章=%s" % wt(card.get("badge") or card.get("tierName") or ""))
    lines.append("|徽章色=%s" % card.get("badgeColor", card.get("tier", 0)))
    if card.get("grade"):
        lines.append("|档次=%s" % wt(card["grade"]))
        lines.append("|档次类=%s" % card["gradeCls"])
    if card.get("progress"):
        # 原始 HTML，不能过 wt()（里面没有竖线，安全）
        lines.append("|进度=%s" % card["progress"])
    # 出现方式：地图 · 难度 · 刷怪规则（人话）——提到副标题位
    if card.get("tags"):
        lines.append("|出现方式=%s" % wt(" · ".join(card["tags"])))
    if card.get("mustItems"):
        # Boss 阶段：掉的是一组材料、按权重抽（合计 100%），不是「全掉」
        lines.append("|必掉标签=%s" % wt(card.get("mustLabel") or "掉落材料"))
        lines.append("|必掉=%s" % ul_list(
            ["%s %s（%s）· %s" % (icon(iid), wt(nm), quality_text(q, iid), fmt_pct(p))
             for nm, iid, q, p in card["mustItems"]]))
    elif card.get("must"):
        q = card.get("mustQuality")
        lines.append("|必掉=%s" % wt(
            "%s %s（%s） %s" % (icon(card["mustItemId"]), card["must"],
                              quality_text(q, card["mustItemId"]) if q else "", card["mustQty"])))
    if card.get("limitedItems"):
        # 限定池（容器专属的一小撮物品，不在通用大池里）
        lines.append("|限定池=%s" % ul_list(
            ["%s %s · %s" % (icon(iid), wt(nm), fmt_pct(p))
             for nm, iid, p in card["limitedItems"][:8]]))
    # 掉落池内最高权重（wiki 列表：{{Ul}}）
    if card.get("top"):
        lines.append("|掉落列表=%s" % ul_list(
            ["%s %s · %s" % (icon(card["topItems"][idx]), wt(nm), fmt_pct(p))
             for idx, (nm, p) in enumerate(card["top"])]))
    # 件数概率 / 池规模 / 池构成：三项都可缺省（缺省时模板不渲染）
    if card.get("pieces"):
        lines.append("|掉落件数=%s" % wt(piece_text(card["pieces"])))
    if card.get("poolCount"):
        lines.append("|掉落池规模=%s" % wt("%d 项" % card["poolCount"]))
    if card.get("poolSummary") and card["poolSummary"] != "—":
        lines.append("|掉落池构成=%s" % wt(card["poolSummary"]))
    if card.get("info"):
        # 信息行已含预转义的内链（{{!}}），不能再过 wt()
        lines.append("|信息行=%s" % card["info"])
    lines.append("}}")
    return "\n".join(lines)


def merge_same_container(cards):
    """同一容器只出一张卡（705 财宝 / 713 狂乱者 共用 20105，掉落完全一致）"""
    out = []
    for c in cards:
        hit = next((x for x in out if x["container"] == c["container"]), None)
        if hit is None:
            item = dict(c)
            item["baseName"] = c["name"]
            item["alias"] = []
            out.append(item)
        else:
            hit["alias"].append(c)
            hit["name"] = " ／ ".join([hit["baseName"]] + [x["name"] for x in hit["alias"]])
    return out


def foot_info(card):
    """脚注：只在「多只怪共用同一掉落池」时给一句提示，其余情况留空。

    以前每张卡都印「晶骸容器 20101 · 完整掉落池见下方」，53 张卡就是 53 遍——
    容器编号玩家对不上任何界面，「见下方」在池子就在卡片正下方时也是废话。
    返回空串时模板的 #if 会整块隐藏信息行。
    """
    if not card.get("alias"):
        return ""
    return "与 %s 共用同一掉落池" % " ／ ".join(a["name"] for a in card["alias"])


def pool_groups_of(cid):
    """容器 → (完整掉落池分组, 池规模)。

    口径与卡片 Top3、总表一致：用 split_pools 的「通用大池」。
    20306 这类只有一个池的容器会返回空（它的 9 项材料已经全在卡片上）。
    """
    g, pools = container_pools(cid)
    if g is None:
        return [], 0
    big, _ = split_pools(pools)
    if not big:
        return [], 0
    return pool_groups(big), len(big)


# 稀有度映射统一在文件头部（RARITY_BY_SYSTEM / rarity_of），此处只留标签函数。


def rarity_label(name, rank):
    """分组行标签：直接用游戏内名称，不带 Q 编号；越界品质退回「特殊」。"""
    return name or "特殊"


def pool_chip_html(groups):
    """分组 → 品质分组行（子模板 弦溯战线掉落池/行 渲染）+ 纯文字 chip。

    不带图标是刻意的：288 个 18px 图标挤在一起就是一片色块，识别价值接近零，
    而 wikitext 体积是纯文字的 4 倍（实测 66 KB vs 23 KB）。

    品质标签行（sec-drop-pool__q：品质色块 + 计数）抽成子模板
    「弦溯战线掉落池/行」统一渲染（子页面路径，表达子母模板关系），
    脚本不再硬编码这段 HTML 结构，以后改品质标签样式只需改子模板一处；
    chips 部分是纯内容（物品名），由脚本拼成 HTML 作为子模板的 chips 参数传入。
    """
    out = []
    for rank, name, color, names in groups:
        label = rarity_label(name, rank)
        chips = "".join('<span class="sec-drop-chip">%s</span>' % wt(n) for n in names)
        # 品质= 传的是**色阶**（1~6），不是原始品质编号：模板用它拼 sec-q{N}，
        # 而 sec-q8 在样式里是灰色兜底，装备的 Q8 臻藏必须走 sec-q5。
        out.append("{{弦溯战线掉落池/行|品质=%d|标签=%s|数量=%d|chips=%s}}"
                   % (color, wt(label), len(names), chips))
    return "\n".join(out)


def pool_panel(groups, total, head="本档共用掉落池", note="", pid="", collapsed=False):
    """通栏池区块：Q4 及以上默认铺开，其余 Q3 及以下用 mw-collapsible 折叠。

    collapsed=True 时整块（含 Q4+）默认收起，只留一个「显示全部 N 项」开关。
    目前三个调用点（晶源体档位池 / 首领共用池 / 容器掉落池）统一走默认值：
    Q4+ 铺开、Q3 及以下折叠，读者第一眼就能看到值钱的东西。

    折叠用 MediaWiki 官方的 mw-collapsible / mw-customtoggle（jquery.makeCollapsible
    默认加载，无需手动引 JS），不用 <details>——该站 Sanitizer 白名单没有 details。

    外壳不再直接拼 HTML，而是输出 模板:弦溯战线掉落池 的调用；chip 内容
    （pool_chip_html 的产物）作为命名参数值原样传入——命名参数值里的裸 "="
    是安全的（只有参数名与值之间的第一个 = 是分隔符），"|" 与 "=" 已由
    pool_chip_html 内部的 wt() 转义成 {{!}} / {{=}}。
    """
    if not groups:
        return ""
    # 折叠分界用排序值：完美（4）及以上铺开，卓越及以下收起。
    # 排序值不是品质编号——臻藏 6、传说 7，装备的 Q8 臻藏也要算「高价值」。
    hi = [(r, n, c, ns) for r, n, c, ns in groups if r >= 4]
    lo = [(r, n, c, ns) for r, n, c, ns in groups if r < 4]
    n_hi = sum(len(ns) for _, _, _, ns in hi)
    n_lo = sum(len(ns) for _, _, _, ns in lo)

    # 折叠开关 id：用池锚点 id 拼一个稳定的 token（sec-pool-20101 → sec-pool-20101-lo）
    tok = pid or "pool"

    params = ["标题=%s" % wt(head), "项数=%d" % total]
    if note:
        params.append("说明=%s" % wt(note))
    if pid:
        params.append("锚点=%s" % wt(pid))
    params.append("折叠token=%s" % wt(tok))

    if collapsed:
        # 整块折叠：开关 + 全部 chip（含高价值部分）
        params.append("折叠标签=%s" % wt("显示完整掉落池（%d 项）" % total))
        params.append("折叠内容=%s" % pool_chip_html(groups))
    else:
        if hi:
            hi_q = " + ".join(n for _, n, _, _ in hi)
            params.append("高价值标签=%s" % wt("高价值部分 · %s · %d 项" % (hi_q, n_hi)))
            params.append("高价值=%s" % pool_chip_html(hi))
        if lo:
            detail = " · ".join("%s %d" % (n, len(ns)) for _r, n, _c, ns in lo)
            params.append("折叠标签=%s" % wt("显示其余 %d 项（%s）" % (n_lo, detail)))
            params.append("折叠内容=%s" % pool_chip_html(lo))

    return "{{弦溯战线掉落池\n|%s\n}}" % "\n|".join(params)


def tier_note(rows, extra=""):
    """档位共用信息条：每档只写一次，替代逐卡重复的那几行。

    信息条下面直接跟一份共用池（D 方案）——同档所有怪的池物品完全相同，
    区别只在各物品的单件抽中率（概率写在卡片 Top3 上）。
    """
    s = rows[0]
    count = sum(1 + len(r.get("alias") or []) for r in rows)
    pieces = piece_text(s["pieces"])
    body = [
        "<b>本档 %d 只晶源体共用同一套 %d 项掉落池</b>（%s）。"
        % (count, s["poolCount"], wt(s["poolSummary"])),
        "所以打哪只都一样，区别只在各物品的单件抽中率（卡片上是抽中率最高的 3 项）。",
        "'''件数'''：%s。%s" % (pieces, extra),
    ]
    return '<div class="sec-drop-note">%s</div>' % "<br>".join(body)


def tier_pool(rows, with_note=False):
    """档位共用池区块：放在卡片之后。放卡片前面会把 6 张卡推到一屏以外。"""
    s = rows[0]
    groups, total = pool_groups_of(s["container"])
    return pool_panel(groups, total, "本档共用掉落池",
                      POOL_NOTE if with_note else "", "sec-pool-%d" % s["container"])


def gen_monsters_wikitext(cards, boss_cards):
    """按档位分组 → 一张「共用池」信息条 + 每只怪一张卡，逐个直读，不用筛选栏

    新版数据里普通档 / 精英档 / 首领 / 各阶段**共用同一套物品**（166 项），
    差别只在单件抽中率，所以完整掉落池只铺一次，其余档位引用即可。
    """
    out = []
    groups = [(1, "晶源体 · 普通档", ""), (2, "晶源体 · 精英档", "")]
    normal = merge_same_container([c for c in cards if c["tier"] == 1])
    for tier, title, _ in groups:
        sub = merge_same_container([c for c in cards if c["tier"] == tier])
        if not sub:
            continue
        out.append("== %s ==" % title)
        extra = ""
        if tier == 2 and normal:
            extra = ("本档与普通档'''物品完全相同'''（同为 %d 项），"
                     "只是各物品的单件抽中率不同。" % sub[0]["poolCount"])
        out.append(tier_note(sub, extra))
        out.append('<div class="%s">' % GRID_CLASS)
        for c in sub:
            card = dict(c)
            # 同档共用的三项从卡里拿掉，由上面的信息条统一说明
            card["pieces"] = []
            card["poolCount"] = 0
            card["poolSummary"] = ""
            card["info"] = foot_info(c)
            out.append(monster_card_wikitext(card))
        out.append("</div>")
        out.append("")
        # 完整池只铺一次（普通档），精英档上方信息条已说明只差概率
        if tier == 1:
            out.append(tier_pool(sub, with_note=True))
            out.append("")
    if boss_cards:
        out.append("== 首领（Boss）==")
        out.append('<div class="%s %s--single">' % (GRID_CLASS, GRID_CLASS))
        for c in merge_same_container(boss_cards):
            card = dict(c)
            card["info"] = foot_info(c)
            out.append(monster_card_wikitext(card))
        out.append("</div>")
        out.append("")
    return "\n".join(out)


def gen_reverse_wikitext(widget="掉落反向查询"):
    """「反向查询」小节：输入物品名，反查哪个掉落源最容易出。

    前端交互由 Widget:<widget> 实现，数据从 MediaWiki:弦溯战线…反向-n.json
    通过 api.php 读取（参考 Widget:BalanceFilter 的路径，不用把 JSON 内联进页面）。
    三档各自的图鉴页嵌各自的 Widget，数据前缀不同、不能混用。

    章节下不再写引导语：Widget 自带输入提示与结果说明，正文重复一遍只是占版面。
    """
    return "== 反向查询 ==\n\n{{#widget:%s}}\n" % widget


# 两页共用的页头：面包屑 + 提示条 + 页顶导航（含「掉落图鉴」「掉落表格」两个子页互跳）
# 图鉴页的档位配置：页面名、产物文件名、本档要嵌的反向查询 Widget
GALLERY_CFG = {
    "基点": {"file": "SECMonsters_掉落图鉴_基点.txt", "widget": "掉落反向查询"},
    "升变": {"file": "SECMonsters_掉落图鉴_升变.txt", "widget": "升变掉落反向查询"},
    "危峰": {"file": "SECMonsters_掉落图鉴_危峰.txt", "widget": "危峰掉落反向查询"},
}


def gallery_notice(label):
    """图鉴页顶部提示：与三档表格页共用 sec_nav.DROP_NOTICE 同一句。

    本档定位、同档表页入口都在导航条与本页章节里，不再重复挤进提示条。
    保留 label 参数是为了调用处签名一致（页头与 PACE_HEADER 都按档传）。
    """
    return sec_nav.DROP_NOTICE


PAGE_HEADER = sec_nav.page_header(gallery_notice("基点"))


def boss_pool_table(stages):
    """Boss 六阶段的「稀有度占比」递进表。

    新版数据里 6 个阶段的物品**完全相同**（166 项），逐项列池没意义；
    真正的递进体现在「高品质物品的占比」上（完美及以上从 7% 升到 15%），
    件数概率则 6 个阶段完全一致 —— 这一点跟旧版「阶段越高掉得越多」相反，必须写清楚。

    列按实际出现的稀有度动态生成（Boss 池全是物资，通常是 臻藏/完美/卓越/精致及以下 四列），
    不写 Q 编号。
    """
    # 先把每阶段的稀有度占比算出来，再据此决定表头有哪几列
    rows_data = []
    seen = set()
    for s in sorted(stages, key=lambda x: x["threshold"]):
        # 用阶段自带的 weightMap，不要再走 container_pools：
        # export_gallery 出图鉴时全局映射已切回基点表，20301 在那张表里查不到，
        # 会得到空池 → 占比全 0.0%。
        wm = s.get("weightMap") or {}
        tot = sum(v["w"] for v in wm.values()) or 1
        share = collections.Counter()
        for iid, v in wm.items():
            share[rarity_column(iid, item_q.get(iid))] += v["w"] or 0
        seen.update(share)
        rows_data.append((s, share, tot))
    cols = [c for c in RARITY_COLUMNS if c in seen]
    out = ['<div style="overflow-x:auto">',
           '{| class="klbqtable" style="min-width:34em"',
           '! style="width:4em;white-space:nowrap" | 阶段 '
           '!! style="width:3.8em;white-space:nowrap" | 阈值 '
           '!! style="width:10em" | 件数概率 '
           + " ".join('!! style="width:5.4em" | %s' % c for c in cols)]
    for s, share, tot in rows_data:
        stage = s["threshold"] // 10 + 1
        # 表格里用紧凑写法（不带「合计…」后缀），合计异常在表下方统一说明一次
        cells = [_pieces_compact(s["pieces"])] + ["%.1f%%" % (share[c] / tot * 100) for c in cols]
        out.append("|-")
        out.append("| %d || %d || %s" % (stage, s["threshold"], " || ".join(cells)))
    out.append("|}")
    out.append("</div>")
    out.append('<div style="font-size:0.85em;margin-top:4px">'
               '件数概率取自游戏原始配置：六个阶段的合计在 110%~125% 之间'
               '（不等于 100%），此处按原样列出，未做归一化。</div>')
    return out


def _pieces_compact(pieces):
    """件数概率的紧凑写法：2件30%、3件40%（不带合计后缀，供表格式使用）"""
    if not pieces:
        return "—"
    raw = sum(p for _, p in pieces)
    unit = 10000.0 if raw >= 10000 else 1.0
    return "、".join("%d件%s%%" % (n, "%g" % round(p / unit, 1)) for n, p in pieces)


# Boss 占比表的列顺序（高→低）；「精致及以下」兜住优秀与精致
RARITY_COLUMNS = ("传说", "臻藏", "完美", "卓越", "精致及以下")


def rarity_column(iid, q):
    """稀有度 → Boss 占比表的一列"""
    name = rarity_of(iid, q)[0]
    if name in ("传说", "臻藏", "完美", "卓越"):
        return name
    return "精致及以下"


# 空行后面跟这些开头的行时，MediaWiki 会把它解析成 <p><br></p>（凭空多出 20px 空白，
# 夹在卡片之间还会变成网格里的占位项）。纯文本段落之间的空行要留，所以按下一行判断。
BLOCK_START = ("<", "{", "|", "!", "=", "*", "#")


def squeeze_blank_lines(text):
    """删掉「下一个非空行是块级元素」的空行"""
    lines = text.split("\n")
    keep = []
    for i, ln in enumerate(lines):
        if ln.strip():
            keep.append(ln)
            continue
        nxt = next((lines[j] for j in range(i + 1, len(lines)) if lines[j].strip()), "")
        if nxt.lstrip().startswith(BLOCK_START):
            continue
        keep.append(ln)
    return "\n".join(keep)


def boss_pools_wikitext(stages):
    """Boss 各阶段的「共用掉落池」区块。

    stages 应当是**已按难度筛过**的阶段列表（调用方负责），否则升变/危峰
    两套阶段会被当成 12 个阶段混在一起去重。

    新版数据同档 6 个阶段的物品种类完全相同（166 项），差别只在权重，
    所以按「物品集合 + 品质」去重后只会剩一块 —— 整块默认收起，标题标出共享阶段。
    """
    sig = {}
    order = []
    for s in stages:
        groups = s.get("poolGroups") or []
        if not groups:
            continue
        key = tuple((r, n, tuple(sorted(ns))) for r, n, _c, ns in groups)
        stage = s["threshold"] // 10 + 1
        if key not in sig:
            sig[key] = {"stages": [], "groups": groups,
                        "total": sum(len(ns) for _, _, _, ns in groups)}
            order.append(key)
        sig[key]["stages"].append(stage)

    out = []
    out.append("=== 共用掉落池 ===")
    out.append("%d 个阶段的物品种类完全相同（同一套 %d 项），差别只在各物品的抽中率；"
               "下表是这套共用清单，逐阶段概率见上方阶段卡与品质占比表。"
               % (len(stages), sum(len(ns) for _, _, _, ns in (stages[0].get("poolGroups") or [])) if stages else 0))
    out.append("")
    for idx, key in enumerate(order, 1):
        item = sig[key]
        snames = "、".join("阶段 %d" % n for n in item["stages"])
        head = "共用掉落池 · %s" % snames
        pid = "sec-bpool-%d" % idx
        # 与晶源体档位池一致：Q5/Q4 默认铺开，Q3 及以下折起来
        out.append(pool_panel(item["groups"], item["total"], head=head,
                              note=POOL_NOTE if idx == 1 else "", pid=pid))
        out.append("")
    return "\n".join(out)


def gen_boss_wikitext(stages, diff_label="升变"):
    """Boss 阶段：6 个阶段各一张卡（替代原来的 wikitable，移动端友好）

    diff_label 决定取哪一档：基点档在 SECItemGroup 里没有晶骸核心组
    （SECBossConfig 的 12xxxxxx 组查不到），所以图鉴页统一取升变档展示，
    危峰档物品相同、单件率不同，由「危峰掉落」页给出。
    """
    normal = [s for s in stages if s["diff"] == diff_label]
    out = []
    if not normal:
        # 基点档没有晶骸核心容器组，整段不输出（调用方另行说明）
        return ""
    out.append("== 首领战掉落 · 阶段递进 ==")
    # 说明文字不再用 '' 斜体（章节下的说明保持普通正文样式）
    out.append("首领战掉落按阶段递进：6 个阶段的物品与件数完全相同，"
               "阶段越高，高品质物品的占比越高（完美及以上从 7% 升到 15%）。")
    out.append("")
    out.append('<div class="%s">' % GRID_CLASS)
    for s in normal:
        out.append(boss_stage_card_wikitext(s))
        out.append("")
    out.append("</div>")
    out.append("")
    # 各阶段候选池：新版 6 个阶段与精英档**物品完全相同**（166 项），只是权重不同，
    # 所以只给一张构成/差异概览表，完整逐项清单由下方的共用掉落池区块给出。
    if any(s0.get("poolCount") for s0 in normal):
        out.append("=== 各阶段通用掉落 ===")
        out.append("首领核心的掉落池与上方精英档'''物品完全相同'''（%d 项），"
                   "各阶段只是各物品的单件抽中率不同。完整清单见下方共用掉落池。"
                   % (normal[0].get("poolCount") or 0))
        out.append("")
        out.extend(boss_pool_table(normal))
        out.append("")
        out.append(boss_pools_wikitext(normal))
        out.append("")
    tail = ["「阈值」为首领战的阶段推进值（0/10/20/30/40/50 对应 6 个阶段）。"]
    # 另一档要按当前档位反着说：升变页指向危峰（单件率更高），危峰页指向升变（更低）。
    # 早先写死成「危峰档物品与本段相同」，危峰页就成了自己指向自己。
    other = "升变" if diff_label == "危峰" else "危峰"
    tail.append("本段取'''%s'''档：基点难度没有首领掉落；"
                "%s档物品与本段相同、单件率%s，逐项数值见[[%s]]。"
                % (diff_label, other, "更低" if other == "升变" else "更高",
                   sec_nav.gallery_page(other)))
    out.append("<br>".join(tail))
    return "\n".join(out)


def boss_stage_card_wikitext(s):
    """Boss 阶段卡（走通用掉落卡模板）

    阶段 6 的容器 20306 只有一个 9 项材料池、没有通用大池，
    以前会把「掉落池规模 0 项」直接印在卡上——现在 poolCount 为 0 就不传，
    模板的 #if 会让这两块整体消失。
    """
    stage = s["threshold"] // 10 + 1
    # 参数值里的 = 必须转义成 {{=}}，否则会被当成命名参数分隔符（站内惯例，见 link{{=}} 写法）
    seg = "".join('<i class{{=}}"on"></i>' if i < stage else "<i></i>" for i in range(6))
    card = {
        "name": "阶段 %d" % stage,
        "badge": "阈值 %d" % s["threshold"],
        "badgeColor": 3,
        "grade": "首领",
        "gradeCls": "grade-boss",
        "progress": '<div class{{=}}"sec-drop-card__prog">%s</div>' % seg,
        "info": "",
        "pieces": s["pieces"],
        "poolCount": s["poolCount"] if (s["poolCount"] or 0) > 0 else 0,
        "poolSummary": s.get("poolSummary", ""),
        "top": s.get("top", []),
        "topItems": s.get("topItems", []),
        "tags": ["%s · 首领" % MAP_NAME, "阶段 %d/6" % stage],
    }
    return monster_card_wikitext(card)


def gen_container_cards_wikitext(rows, has_boss=True):
    """容器总览（掉落图鉴页部分）：地图场景容器卡片 + 完整掉落池（按池分组、池跟卡片）。

    新结构（用户 2026-11 优化）：不再单启一个「共用掉落池」章节，而是把
    共享同一掉落池的容器卡片归成一组，每组卡片下方直接跟一份完整掉落池，
    再衔接下一组卡片 + 下一份池，反复循环。这样卡片与掉落信息强关联，
    同时共享池只铺一次、不重复。

    34 个容器去重后是 15 种池；池按规模降序排列，组内容器按 cid 排序。

    has_boss 为 False（基点档）时，说明文字不提「首领核心」，因为本档没有该组。
    """
    out = []

    scene = [r for r in rows if r["type"] == "地图场景容器"]
    others = [r for r in rows if r["type"] != "地图场景容器"]

    out.append("== 地图场景容器（%d 个）==" % len(scene))
    out.append("地图上能搜刮的箱子、柜子、罐子、背包都在这里。'''物品清单相同'''的容器归为一组，"
               "组下方是该组的完整物品清单；各容器的概率并不相同，见卡片上的前 3 项。"
               + ("野怪留下的晶骸与首领核心见上两节，" if has_boss
                  else "野怪留下的晶骸见上一节，")
               + "据点战利品箱和空投箱见本节末尾。")
    out.append("")

    # 按池签名分组（同一池的容器归一组）
    sig = {}
    order_keys = []
    for r in scene:
        groups = r.get("poolGroups") or []
        if not groups:
            continue
        key = tuple((rk, nm, tuple(sorted(ns))) for rk, nm, _c, ns in groups)
        if key not in sig:
            sig[key] = []
            order_keys.append(key)
        sig[key].append(r)
    # 池规模降序
    order_keys.sort(key=lambda k: -sum(len(ns) for _, _, ns in k))

    # 每组：卡片 grid → 完整池
    for gi, key in enumerate(order_keys, 1):
        conts = sig[key]
        groups = conts[0].get("poolGroups") or []
        total = sum(len(ns) for _, _, _, ns in groups)
        cnames = "、".join(r["name"] for r in conts)

        # 卡片（该组容器）
        out.append('<div class="%s">' % GRID_CLASS)
        for r in conts:
            out.append(container_card_wikitext(r))
            out.append("")
        out.append("</div>")
        out.append("")

        # 完整掉落池（紧跟卡片下方）
        if len(conts) > 1:
            head = "共用物品清单 · %s" % cnames
        else:
            head = "物品清单 · %s" % cnames
        # 与晶源体档位池一致：Q5/Q4 默认铺开，Q3 及以下折起来
        out.append(pool_panel(groups, total, head=head,
                              note=POOL_NOTE if gi == 1 else "",
                              pid="sec-cpool-%d" % gi))
        out.append("")

    # 据点箱 / 空投箱：不属于「地图场景容器」，但同样算掉落源。
    # 以前整节漏掉，导致本页只覆盖 50 个来源，而「掉落表格」写 52 个 —— 两页对不上。
    misc = [r for r in others if r["type"] in ("据点战利品箱", "空投箱")]
    if misc:
        out.append("== 据点箱与空投 ==")
        out.append("据点战利品箱在据点战结束后产出；空投箱为对局内空投产出。"
                   "两者的完整掉落池见本节末与「掉落表格」页。")
        out.append("")
        out.append('<div class="%s">' % GRID_CLASS)
        for r in misc:
            out.append(container_card_wikitext(r))
            out.append("")
        out.append("</div>")
        out.append("")
        for r in misc:
            groups = r.get("poolGroups") or []
            total = sum(len(ns) for _, _, _, ns in groups)
            if groups:
                out.append(pool_panel(groups, total,
                                      head="掉落池 · %s" % r["name"]))
                out.append("")
    out.append("")
    return "\n".join(out)


def gen_container_table_wikitext(rows):
    """容器掉落全表（掉落表格页）：概览表 + 每行内嵌展开的完整掉落池（方案 C）。

    旧版（rowspan）把逐项掉落池塞进「掉落池条目」列用顿号串成字墙；
    再上一版（概览表 + 按来源分组折叠）和图鉴页的「共用掉落池」同质化。
    本版：每个容器一行，右侧「掉落池」列是「展开」按钮，点击后 chip 完整池
    在该行正下方整行展开（容器与明细强关联、不分离）。为支持行内展开，
    表格不再用 sortable（MediaWiki tablesorter 会把展开行也当数据行排序，
    导致展开的明细错位到别的容器下）。chip 复用 pool_chip_html，样式来自
    模板:弦溯战线掉落池 下发的 .sec-drop-pool 系列 CSS。
    """
    out = []
    scene = [r for r in rows if r["type"] == "地图场景容器"]
    order = ["地图场景容器", "野怪掉落容器", "首领掉落容器", "据点战利品箱", "空投箱"]
    rows_sorted = sorted(rows, key=lambda r: (order.index(r["type"]) if r["type"] in order else 9, r["cid"]))

    # ── 概览表：每容器一行 + 行内展开的完整掉落池 ──
    out.append("== 容器掉落全表（%d 个容器）==" % len(rows))
    cnt = collections.Counter(r["type"] for r in rows)
    summary = "、".join("%s %d" % (label, cnt[t]) for t, label in
                        [("地图场景容器", "场景容器"), ("野怪掉落容器", "晶骸"),
                         ("首领掉落容器", "首领核心"), ("据点战利品箱", "据点箱"),
                         ("空投箱", "空投")] if cnt.get(t))
    out.append("每个容器一行，点「掉落池」列的「展开」即可在该行正下方看到完整掉落池。"
               "本表共 %d 个来源：%s。" % (len(rows), summary))
    out.append("")
    out.append('{| class="klbqtable" style="margin: 0.2em !important;width: 100%"')
    out.append("|- style=\"position:sticky;top:0\"")
    out.append('! style="width:8em" | 名称 !! style="width:5.5em" | 来源类别 !! style="width:6em" | 子类 '
               '!! style="width:10em" | 件数概率 !! style="width:5.5em" | 掉落池')
    for r in rows_sorted:
        pieces = piece_text(r["pieces"])
        groups = r.get("poolGroups") or []
        total = sum(len(ns) for _, _, _, ns in groups)
        # 6 个首领核心同名同类别，必须带阶段号，否则 6 行完全无法区分
        cname = r["name"]
        if r["type"] == "首领掉落容器":
            cname = "%s（阶段 %d）" % (cname, r["cid"] - 20300)
        # 掉落池列：有池给「展开」开关（mw-customtoggle），无池给破折号。
        # 展开开关 id 与下方 mw-collapsible 展开行 id 用同一 token 配对。
        if groups:
            tok = "sec-c-%d" % r["cid"]
            pool_cell = ('<span class="mw-customtoggle-%s sec-drop-tog">展开 %d 项</span>'
                         % (tok, total))
        else:
            tok = None
            pool_cell = "—"
        out.append("|-")
        out.append("| %s || %s || %s || %s" % (wt(cname), r["type"], r["subcat"], wt(pieces)))
        out.append("| %s" % pool_cell)
        # 展开行：colspan 横跨 5 列，内含该容器的完整 chip 掉落池
        if groups:
            out.append("|-")
            out.append('| colspan="5" | <div class="mw-collapsible mw-collapsed" '
                       'id="mw-customcollapsible-%s" style="width:100%%">%s</div>'
                       % (tok, pool_chip_html(groups)))
    out.append("|}")
    out.append("")
    # 并集要含限定池（必掉物）——限定池里的物品同样算"这个容器能掉出来"。
    # 用原始名 / 原始 ID 统计，不能用展示用的名字（带品质后缀，会把同名不同品质算成多个）
    uniq_names = sorted({n for r in rows
                         for n in (r.get("poolRawNames") or []) + (r.get("limitedRawNames") or [])})
    uniq_ids = set()
    for r in rows:
        uniq_ids.update(r.get("poolItemIds") or [])
        uniq_ids.update(r.get("limitedItemIds") or [])
    # 候选池口径：每个池都枚举同一套物品（权重 0 即该容器掉不出来）
    cand_ids = set()
    cand_names = set()
    for r in rows:
        cand_ids.update(r.get("candIds") or [])
    for i in cand_ids:
        nm = item_name.get(i, "?")
        cand_names.add(nm)
    # 说明块统一用 <b>/<br>，不写 '' 斜体：多层 '' 与 ''' 嵌套（如 ''…''%d''…''）会被
    # MediaWiki 拆成错乱的粗斜体标记，实测序列里最容易踩这个坑。
    notes = [
        "<b>表注</b>",
        "出货分两步：先按「件数概率」决定这一箱掉几件，再对每一件<b>独立</b>抽物品。"
        "所以「切割器 4.8%」指的是「抽到的这一件恰好是它」，<b>不是</b>「整箱至少出一个」；"
        "一箱掉 2~4 件时，整箱抽中的概率会更高。",
        "每个容器的池是独立配的（%d~%d 项），并不是所有容器共用一张表；"
        "全部容器加起来，去重后共 %d 种物品。" % (
            min((r.get("bigCount") or 0) for r in rows if r.get("bigCount")),
            max((r.get("bigCount") or 0) for r in rows),
            len(uniq_names)),
        "同名不同稀有度会分别出现在各自的分组里（如「警探」同时出现在优秀、精致、卓越、完美四组）。",
        "概率取自<b>基点</b>难度；<b>升变 / 危峰</b>使用另一套抽中率（物品相同、单件率不同）。",
    ]
    empty = [r for r in rows if r["pieces"] and r["pieces"][0][0] == 0 and r["pieces"][0][1] == 100]
    if empty:
        names = "、".join(r["name"] for r in empty)
        notes.append("注意：" + names + "的件数恒为 0（0 件 100%），必定搜不出东西，"
                     "这几处不会掉出任何物品。")
    out.append('<div class="sec-drop-note">%s</div>' % "<br>".join(notes))
    # 表格页展开行里的 chip 是脚本直接拼的 HTML（不经过 模板:弦溯战线掉落池 的
    # <includeonly> 模板体），所以该模板的 .sec-drop-pool 系列 CSS 不会随模板体下发。
    # 这里显式调用一次「nocontent=1」——它跳过面板渲染、只触发 CSS 注入块
    # （守卫变量 sec-drop-pool-css 保证每页只注入一次），让展开行的 chip 有样式。
    out.append("")
    out.append("{{弦溯战线掉落池|nocontent=1}}")
    return "\n".join(out)


def container_card_wikitext(r):
    """容器卡（走通用掉落卡模板）

    · 徽章只留子类第一段（「保险箱 / 特殊箱」→「保险箱」），完整子类在总表里
    · 新增掉落档次 chip（普通 / 精英 / 顶级箱 / 空投）
    · 容器没有「出现方式」，副标题位留空，模板会整块隐藏
    · 脚注放掉落组 ID + 「完整掉落池见下方」文字提示（下方共用池区块，不做锚点跳转）
    """
    card = {
        "name": r["name"],
        "badge": (r["subcat"] or "").split(" / ")[0],
        "badgeColor": 0,
        # 掉落池就在本组卡片正下方，卡片上不再重复「见下方」
        "info": "",
        "pieces": r["pieces"],
        "poolCount": r.get("bigCount") or 0,
        "poolSummary": r["poolSummary"],
        "top": r["top"],
        "topItems": r["topItems"],
        "tags": [],
    }
    return monster_card_wikitext(card)


# ────────────────────────────── 主流程 ──────────────────────────────

# ────────────────────────────── wikitext 语法自检 ──────────────────────────────

# 本站可用的解析函数白名单（来源：main/模板(templates) 里实际在用的写法）
KNOWN_PARSER_FUNCS = {
    "if", "ifeq", "ifneq", "switch", "ifexpr", "expr", "style", "padleft", "padright",
    "forargs", "fornumargs", "var", "vardefine", "varexists", "invoke", "tag", "widget",
}


def count_top_level_pipes(text):
    """数顶层竖线：嵌套的 {{}} 与 [[]] 内部的竖线不算"""
    depth_tpl = 0
    depth_link = 0
    pipes = 0
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("{{", i):
            depth_tpl += 1
            i += 2
            continue
        if text.startswith("}}", i):
            depth_tpl = max(0, depth_tpl - 1)
            i += 2
            continue
        if text.startswith("[[", i):
            depth_link += 1
            i += 2
            continue
        if text.startswith("]]", i):
            depth_link = max(0, depth_link - 1)
            i += 2
            continue
        if text[i] == "|" and depth_tpl == 0 and depth_link == 0:
            pipes += 1
        i += 1
    return pipes


def validate_wikitext(text, where=""):
    """静态检查 wikitext：括号配平、无伪造闭合标签、解析函数名合法、条件函数参数完整。

    MediaWiki 的条件是「单次调用」语法 {{#if:条件|真|假}}，没有 {{/if}} 这种闭合标签；
    误写会在页面上原样显示成模板调用。本检查就是拦这个。
    """
    problems = []
    if text.count("{{") != text.count("}}"):
        problems.append("花括号不配平：{{ ×%d vs }} ×%d"
                        % (text.count("{{"), text.count("}}")))
    # 正式页面内容不允许残留 HTML 注释（注释会原样显示在页面上）
    if "<!--" in text or "-->" in text:
        problems.append("残留 HTML 注释（<!-- … -->），正式页面内容里会原样显示")
    # 非 wiki 语法的分隔横幅
    if re.search(r"^═+|^─+", text, re.M):
        problems.append("残留非 wiki 语法的分隔横幅（════ / ────）")
    # 伪造的闭合标签：{{/if}} {{/if:}} {{else}} {{/switch}} {{/for}} …
    for m in re.finditer(r"\{\{\s*/\s*([A-Za-z#][\w:]*)\s*[\|:}]", text):
        problems.append("伪造闭合标签 {{/%s}}" % m.group(1))
    if re.search(r"\{\{\s*else\s*[\}\|}]", text):
        problems.append("伪造 {{else}} 标签")
    # 解析函数名是否在白名单
    for m in re.finditer(r"\{\{#([A-Za-z][\w]*)\s*:", text):
        fn = m.group(1).lower()
        if fn not in KNOWN_PARSER_FUNCS:
            problems.append("未知解析函数 {{#%s:...}}" % fn)
    # 条件函数参数个数：#if/#ifeq/#ifneq 至少要有 条件 + 真值
    for m in re.finditer(r"\{\{#(if|ifeq|ifneq)\s*:", text):
        seg = text[m.start():]
        depth = 0
        end = 0
        for i, ch in enumerate(seg):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        inner = seg[2:end]  # 去掉最外层 {{ }}，内部顶层竖线才是参数分隔
        if count_top_level_pipes(inner) < 1:
            problems.append("%s 缺少真值参数：%s" % (m.group(1), seg[:40]))
    if problems:
        print("！wikitext 语法检查发现问题（%s）：" % where)
        for p in sorted(set(problems)):
            print("    - %s" % p)
    return problems


def parse_wikitables(lines):
    """把 wikitext 里的表格解析出来 → [(起始行, 结束行, [行…])]，每行是若干单元格文本"""
    tables = []
    cur = None
    rows = []
    cur_row = None
    for idx, raw in enumerate(lines, 1):
        line = raw.strip()
        if line.startswith("{|"):
            cur = idx
            rows = []
            cur_row = None
            continue
        if line.startswith("|}"):
            if cur is not None:
                tables.append((cur, idx, rows))
            cur = None
            rows = []
            cur_row = None
            continue
        if cur is None:
            continue
        if line.startswith("|-"):
            cur_row = []
            rows.append(cur_row)
            continue
        if line.startswith("|+"):
            continue
        if line.startswith("!") or line.startswith("|"):
            if cur_row is None:
                cur_row = []
                rows.append(cur_row)
            cur_row.append(line)
    return tables


def validate_table_syntax(text, where=""):
    """静态检查 wikitext 表格：
       ① {| 与 |} 配平
       ② |- 之后必须有单元格（不能有空行）
       ③ 合并行（rowspan）：同一组各单元格的跨度必须一致，且不能超出表格行数
    """
    problems = []
    lines = text.split("\n")
    tables = parse_wikitables(lines)

    depth = 0
    for idx, raw in enumerate(lines, 1):
        s = raw.strip()
        if s.startswith("{|"):
            depth += 1
        elif s.startswith("|}"):
            depth -= 1
            if depth < 0:
                problems.append("第 %d 行：出现多余的 |}" % idx)
    if depth > 0:
        problems.append("有 %d 个表格没有闭合 |}" % depth)

    for start, end, rows in tables:
        for ri, row in enumerate(rows):
            if not row:
                problems.append("第 %d 行起：表格第 %d 行是空行（|- 之后没有单元格）" % (start, ri + 1))
        # 合并行：按行序消费跨度
        remaining = 0
        for ri, row in enumerate(rows):
            spans = []
            for cell in row:
                m = re.search(r'rowspan="(\d+)"', cell)
                if m:
                    spans.append(int(m.group(1)))
            if remaining > 0:
                remaining -= 1
                if spans:
                    problems.append("第 %d 行起：第 %d 行在合并未结束时又出现 rowspan"
                                    % (start, ri + 1))
                continue
            if spans:
                if len(set(spans)) != 1:
                    problems.append("第 %d 行起：第 %d 行的 rowspan 取值不一致（%s）"
                                    % (start, ri + 1, sorted(set(spans))))
                n = max(spans)
                if n < 1:
                    problems.append("第 %d 行起：rowspan 取值非法（%d）" % (start, n))
                remaining = n - 1
        if remaining > 0:
            problems.append("第 %d 行起：合并行跨度超出表格行数（还差 %d 行）" % (start, remaining))

    if problems:
        print("！表格语法检查发现问题（%s）：" % where)
        for p in problems[:12]:
            print("    - %s" % p)
        if len(problems) > 12:
            print("    …（共 %d 处）" % len(problems))
    return problems


def strip_nested(text):
    """去掉所有 {{...}}（按花括号配对）后返回顶层裸字符"""
    out = []
    depth = 0
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("{{", i):
            depth += 1
            i += 2
            continue
        if text.startswith("}}", i):
            depth = max(0, depth - 1)
            i += 2
            continue
        if depth == 0:
            out.append(text[i])
        i += 1
    return "".join(out)


def validate_param_escape(text, where=""):
    """检查模板参数值里是否还有裸的 = 或 |。

    MediaWiki 用第一个 = 区分「参数名: 值」，裸的 = 会让参数名变成半截内容；
    裸的 | 会直接多切出一个参数。站内惯例用 {{=}} 和 {{!}} 转义
    （见 模板:时装官宣图 的 link{{=}} 写法）。

    例外：命名参数值里若是预渲染的 HTML 片段（如 模板:弦溯战线掉落池 的
    「高价值」「折叠内容」参数），其 HTML 属性里的裸 = 是合法的——parse-wikitext
    实测确认第一个 = 之后的值整体保留，= 不会破坏解析。故对含 HTML 标签的值
    跳过 = 检查，只查 |（| 在任意参数值里都会多切参数，必须转义）。
    """
    problems = []
    in_table = False
    for ln, line in enumerate(text.split("\n"), 1):
        stripped = line.strip()
        # 表格行里的竖线是单元格分隔符（rowspan="N" | 内容 是合法写法），不适用本检查
        if stripped.startswith("{|"):
            in_table = True
            continue
        if stripped.startswith("|}"):
            in_table = False
            continue
        if in_table:
            continue
        m = re.match(r"^\|([^=\n]+)=(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2)
        bare = strip_nested(val)
        has_html = ("<" in bare and ">" in bare)
        if has_html:
            # HTML 片段：只查 |，裸 = 是标签属性，合法
            if "|" in bare:
                problems.append("第 %d 行 |%s= 的值里有未转义的 | → %s"
                                % (ln, key, bare[:50]))
        else:
            if "=" in bare or "|" in bare:
                problems.append("第 %d 行 |%s= 的值里有未转义的 %s → %s"
                                % (ln, key, "=" if "=" in bare else "|", bare[:50]))
    if problems:
        print("！参数转义检查发现问题（%s）：" % where)
        for p in problems[:10]:
            print("    - %s" % p)
    return problems


# ────────────────────────────── 卡片模板与字段自检 ──────────────────────────────

def check_template_params():
    """自检：卡片模板（命名参数）必须覆盖脚本输出的全部字段，且没有多余字段"""
    tpl = os.path.join(ROOT, "main", "Templates", "弦溯战线掉落卡.wikitext")
    if not os.path.exists(tpl):
        print("！未找到卡片模板，跳过参数自检：%s" % tpl)
        return
    with open(tpl, encoding="utf-8") as f:
        txt = f.read()
    validate_wikitext(txt, "卡片模板")
    tpl_keys = set(re.findall(r"\{\{\{([^|{}]+)\|", txt))
    # 三类卡的字段并集
    bodies = [monster_card_wikitext(c) for c in build_monster_cards()]
    bodies += [monster_card_wikitext(c) for c in build_boss_cards()]
    bodies += [boss_stage_card_wikitext(s) for s in build_boss_stages()
               if s["diff"] == "普通"]
    bodies += [container_card_wikitext(r) for r in build_container_rows()]
    out_keys = set()
    for b in bodies:
        out_keys.update(re.findall(r"^\|([^=\n]+)=", b, re.M))
    missing = sorted(k for k in out_keys if k not in tpl_keys)
    unused = sorted(k for k in tpl_keys if k not in out_keys)
    if missing:
        print("！参数自检不通过：脚本输出但模板未定义的字段 → %s" % "、".join(missing))
    if unused:
        print("！参数自检提示：模板定义但脚本未输出的字段 → %s" % "、".join(unused))
    if not missing and not unused:
        print("参数自检通过：模板与脚本字段一致（%d 个）" % len(out_keys))


def check_pool_stats(rows):
    """数据口径自检：并集 ⊆ 候选池；同名合并后的展示名不能被拿去算并集。

    之前踩过的坑：展示用名字带了品质后缀（警探（Q1~Q4）），
    拿它去重会把「同名不同品质」算成多个名字，并集从 306 虚增到 406。
    """
    cand_ids, cand_names = set(), set()
    union_ids, union_names = set(), set()
    for r in rows:
        cand_ids.update(r.get("candIds") or [])
        union_ids.update(r.get("poolItemIds") or [])
        union_ids.update(r.get("limitedItemIds") or [])
        union_names.update(r.get("poolRawNames") or [])
        union_names.update(r.get("limitedRawNames") or [])
    for i in cand_ids:
        cand_names.add(item_name.get(i, "?"))

    problems = []
    if not union_ids <= cand_ids:
        problems.append("并集里有 %d 个物品不在候选池中" % len(union_ids - cand_ids))
    if not union_names <= cand_names:
        problems.append("并集里有 %d 个名字不在候选池中" % len(union_names - cand_names))
    if len(union_names) > len(cand_names):
        problems.append("并集名字数 %d > 候选池名字数 %d（口径写错了）"
                        % (len(union_names), len(cand_names)))
    # 展示名（带品质后缀）与原始名的数量关系：展示名应当 ≤ 原始名
    for r in rows:
        if len(r.get("poolNames") or []) > len(r.get("poolRawNames") or []):
            problems.append("容器 %s 的展示名数量大于原始名数量" % r.get("name"))
            break
    if problems:
        print("！掉落池口径自检不通过：")
        for p in problems:
            print("    - %s" % p)
    else:
        print("掉落池口径自检通过：候选池 %d 件 / %d 名，实际可掉 %d 名 / %d 件"
              % (len(cand_ids), len(cand_names), len(union_names), len(union_ids)))


def check_quote_runs(text, where=""):
    """连续 4 个以上单引号 = 粗体/斜体标记撞在一起（多行 ''…'' 拼接时最容易出现）"""
    for m in re.finditer(r"'{4,}", text):
        line = text.count("\n", 0, m.start()) + 1
        raise ValueError("%s：第 %d 行出现连续 %d 个单引号，粗/斜体标记会错乱"
                         % (where, line, len(m.group(0))))


def write_reverse_shards(reverse):
    """把反向索引按物品名首字（Unicode 码点）均分成 N 片，落盘成分片 JSON + 索引。

    单文件 1.6MB 上传到 MediaWiki 的 .json 页会被 pretty-print 膨胀到 3.4MB，
    浏览器端一次拉 3.4MB 容易超时/解析失败。分片后每片 ~200KB，按需加载。

    分片口径：物品名首字码点 `ord(name[0])` 对 N 取模 → 分片号。
    前端根据用户输入的首字直接算出分片号，无需额外目录文件。

    索引里额外带品质：`q` = 该名称出现过的品级，单值或 [最低, 最高]。
    下拉列表按最高品级分组（Q8 装备 → Q1 优秀），多品级显示成「Q1~Q8」。
    """
    N = 8
    shards = [{} for _ in range(N)]
    index = {}  # itemName -> 分片号（供前端下拉框与调试）
    quals = {}  # itemName -> 品级（单值，或多品级的 [最低, 最高]）
    for nm, entries in reverse.items():
        k = ord(nm[0]) % N
        shards[k][nm] = entries
        index[nm] = k

        qs = sorted({e["q"] for e in entries if e.get("q")})
        if qs:
            quals[nm] = qs[0] if len(qs) == 1 else [qs[0], qs[-1]]

    os.makedirs(JSON_DIR, exist_ok=True)
    for i, shard in enumerate(shards):
        path = os.path.join(JSON_DIR, "SECMonsters_reverse_shard%d.json" % i)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(shard, f, ensure_ascii=False, separators=(",", ":"))

    idx_path = os.path.join(JSON_DIR, "SECMonsters_reverse_index.json")
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump({"n": N, "index": index, "q": quals},
                  f, ensure_ascii=False, separators=(",", ":"))

    return N, [len(s) for s in shards]


def export_gallery(label):
    """按难度出一页掉落图鉴：晶源体 / 首领 / 首领阶段 / 容器全部取本档数据。

    三档各用一套独立的组，所以必须切分布表后再取；切完立刻切回，
    避免污染调用方（generate_sec_drops 也用这套全局映射）。
    """
    cfg = GALLERY_CFG[label]
    prev_table = CURRENT_DIST_TABLE()
    try:
        use_difficulty(DIFF_TABLES[label])
        cards = build_monster_cards()
        boss_cards = build_boss_cards()      # 基点档没有晶骸核心组，会是 0 张
        stages = build_boss_stages(label)
        rows = build_container_rows()
    finally:
        use_difficulty(prev_table)

    # 只渲染有池的容器：配置表里存在但本档掉不出东西的（如基点的 20205、
    # 只在危峰出现的 10005）会渲染成空卡片。
    shown = [r for r in rows if (r.get("pool") or 0) > 0]

    parts = [
        sec_nav.page_header(gallery_notice(label)),
        gen_reverse_wikitext(cfg["widget"]),
        "",
        gen_monsters_wikitext(cards, boss_cards),
    ]
    # 基点档没有晶骸核心容器组，首领段整段不输出（也不另加说明段）
    boss_part = gen_boss_wikitext(stages, label)
    if boss_part:
        parts += ["", boss_part]
    parts += ["", gen_container_cards_wikitext(shown, has_boss=bool(boss_part))]

    text = squeeze_blank_lines("\n".join(parts)).strip() + "\n"
    validate_wikitext(text, "掉落图鉴页(%s)" % label)
    validate_table_syntax(text, "掉落图鉴页(%s)" % label)
    validate_param_escape(text, "掉落图鉴页(%s)" % label)
    check_quote_runs(text, "掉落图鉴页(%s)" % label)
    # newline="\n"：MediaWiki 会把 CRLF 规范成 LF，本地也用 LF 才能字节比对一致
    os.makedirs(TXT_DIR, exist_ok=True)
    with open(os.path.join(TXT_DIR, cfg["file"]), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

    print("  %-4s 晶源体 %2d / Boss %d / 阶段 %d / 容器 %d（展示 %d）→ %s"
          % (label, len(cards), len(boss_cards), len(stages), len(rows),
             len(shown), cfg["file"]))
    return {"label": label, "cards": cards, "boss": boss_cards,
            "stages": stages, "rows": rows, "shown": shown, "text": text}


def export_galleries():
    print("\n===== 掉落图鉴 · 三档 =====")
    out = {}
    for label in ("基点", "升变", "危峰"):
        out[label] = export_gallery(label)
    return out


def main():
    """三档掉落图鉴 + 结构存档（SECMonsters.json，取基点档）。

    容器「全表」与「反向索引」由 generate_sec_drops.py 三档独立产出，
    本函数不再写 SECMonsters_掉落表格.txt 与旧反向分片，避免两套产物打架。
    """
    os.makedirs(JSON_DIR, exist_ok=True)
    galleries = export_galleries()

    base = galleries["基点"]
    with open(os.path.join(JSON_DIR, "SECMonsters.json"), "w", encoding="utf-8") as f:
        json.dump({"monsters": base["cards"], "bosses": base["boss"],
                   "bossStages": base["stages"], "containers": base["rows"]},
                  f, ensure_ascii=False, indent=2)

    check_pool_stats(base["rows"])
    check_template_params()
    print("输出：GameOrganizeData/data_sec/json/SECMonsters.json")
    print("容器全表与反向索引见 generate_sec_drops.py（三档独立）")
    return galleries


if __name__ == "__main__":
    main()
