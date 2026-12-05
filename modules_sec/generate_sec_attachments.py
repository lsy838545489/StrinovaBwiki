# modules_sec/generate_sec_attachments.py
"""
PaperMan（搜打撤 / SEC）模式 · 枪械配件（装配物组件）数据导出

数据源：GameSourceDataCN_TYF/PaperMan/CSV/ 下的
        SECItem / SECAttachment / SECGunPropertyDisplayControl / SECWeapon / SECItemType …
输出：GameOrganizeData/data/SECAttachment.json + SECAttachment.lua（+ 增量 SECAttachment_Added.lua）

与 generate_sec_items.py（物品图鉴）的关系：
- 物品图鉴 v1 刻意排除了 816「装配物组件」，配件需要独立的数值表，故单独成表；
- 主键 id 仍是 SECItem.ItemId，可与物品图鉴 / 交易行 / 掉落池互相关联。

导出范围（当前 137 条，以脚本每次输出的「槽位分布」为准）：
  8161010 枪口 12 / 8161013 枪栓 6 / 8161014 导轨 6 / 8161011 枪管 15 /
  8161015 握把 15 / 8161016 弹匣 10 / 8161017 枪托 12 / 8161012 瞄具 16 /
  8161018 枪械增幅器1 38
  8161019「枪械增幅器2」在当前数据内 0 条，故不会出现。
  8161110 生存增幅器 4 / 8161111 弦化增幅器 3（INCLUDE_ARMOR_MODS=True 已纳入；
  这两类原始 12 条，其中 5 条名称为「【敬请期待】」的占位已过滤）。
  另有 8 条名称含「废弃」的历史条目按共用机制跳过。

------------------------------------------------------------
字段说明
------------------------------------------------------------
  id            物品 ID（408xxxx / 4083xxx / 4084xxx）
  name          配件名（如「收束器 Ⅰ」「CQB枪管 Ⅱ」）
  desc          物品描述，换行已转 <br>。**这就是配件效果的唯一展示来源**：
                游戏里玩家看到的就是这段文案（「提升8%散射控制」），
                结构化数值见 detail / ammo。
  quality       品质 1~8，名称/颜色由 wiki 模块按 SECItemQualityRes 映射（与本模式物品同编号）
  deprecated    历史遗留条目（名称含「废弃」，共 8 条）—— **默认已跳过不导出**，
                仅当 INCLUDE_DEPRECATED=True 时才会出现该字段

  typeName3     三级分类 = 装配槽位名（枪口 / 枪管 / 瞄具 …），也是本表的天然分组维度
                注：一级分类 type=816「装配物组件」全表恒定，三级分类码 type3
                （8161010~8161018）与 typeName3 严格一一对应，故两者都不导出。
  sortId        游戏内全局图鉴序号，实测范围 1~145（不连续：11 个空号）。
                **不唯一**：109 由 4 件「超载核心」共用；排序用 (sortId, id)，
                所以共用序号的条目仍按 id 稳定排列

  price         系统售价 SECItem.PriceSell
  value         交易行参考价 SECTradingPlatform.ReferencePrice；
                无交易行行时按「参考价 = 售价 × 2.5」回算（当前 137 条里 3 条走回算）
  sizeW/sizeH   背包占格宽高（1×1 共 84 条 / 1×2 共 43 条 / 2×1 共 10 条）
  weight        重量（UnitWeight，300 或 600，数值疑似「克」）
  stackMax      堆叠上限（WarehouseStackLimit，全表恒 1 = 不可堆叠；
                注意 IfStack 恒为 true 但上限是 1，该布尔值没有信息量故不导出）
  searchTime    搜刮耗时（SearchTime，170 / 270 / 300 三档）
  tradable      可上交易行（IfTrade）
  sources       获取来源标题（SECItemSource）。只取 title 不取 desc：
                配件每条只引用 1 个来源，当前 137 条全是同一条「局内搜刮」，
                而其 desc「局内各处都有机会搜刮到」全表恒定，写进 wiki 模板
                更合适。将来同一配件若引用多个来源，自动降级为字符串数组。
  usages        用途标题（SECItemUsage；配件表当前全空，不会出现）
  loot          搜刮产出 {rate, best, containers}（仅普通难度，口径同物品图鉴）

  detail        细分数值 —— 来自 ScatteringGrowth / GunrecoilGrowth /
                HandlingspeedGrowth 三个数组，输出为**逐参数的可读字符串列表**：
                  ["站立最小散射 -8%", "站立最大散射 -8%", "每次开火散射变化 -8%", …]

                符号 = 参数自身的实际增减，导出时已按 IsInverted 翻转（规则见
                _build_detail），所以每条字符串自解释，wiki 逐行展示即可：
                  「切枪时间 -12%」  = 切枪变快 12%（好事）
                  「切枪时间 +10%」  = 切枪变慢 10%（坏事）
                  「弦化切换速率 +12%」= 弦化切换变快 12%（好事）
                不存在读反的可能——这正是采用纯字符串而放弃 group/value 结构
                的原因（代价：要做数值排序/筛选需自行解析字符串）。

                与 desc 的关系：desc 只写主属性概括句（如「提升8%散射控制」），
                detail 是它的逐参数拆解，且能补出 desc 略过的得失：
                例（1.25倍快速瞄具）desc 只说「提升10%操控速度」，detail 是
                  ["切枪时间 +10%", "弦化切换速率 +10%", "跑射延迟 -10%",
                   "弦化射击延迟 -10%"]
                —— 暗藏一条「切枪时间 +10%（变慢）」是 desc 里读不到的。
                例（霰弹枪管Ⅰ）desc「提升4%散射控制」，detail 是
                  ["站立最小散射 -4%", "站立最大散射 +4%", "每次开火散射变化 +4%"]
                —— 最小散布收窄（好）与最大散布扩大（坏）并存，desc 只提了前者。

                顺序：组间 散射→后坐→操控，组内保持原表行序。
                这部分 desc 完全不写（870 个参数条目里参数名仅 3 个在 desc 出现过），
                是独占信息。

  ammo          弹匣扩容（仅部分弹匣，来自 SECAttachment.AmmoGrowth）：
                  [{name: 枪械名, add: 载弹量增加}]
                例：轻型扩容弹匣对 6 条轻型弹药枪械各 +3 发。

  compat        适用性（由 SECWeapon.SubAttachtype / AmmoType / ItemType 反推，
                比解析 desc 里的「适用枪械：【突击步枪】…」文本更可靠）。
                三项都是纯名称数组，不含内部 ID（枪种名 7 个、枪械名 29 条
                在表内均唯一且不撞车，ID 只作反推过程的中间量）：
                  weaponTypes  ["突击步枪", "微型冲锋枪", …]  可装的枪种
                  weaponLines  ["警探", "逆焰", …]            可装的具体枪械（按枪种排序）
                  ammoTypes    ["轻型弹药", …]                可用弹种
                判定规则（四条同时满足即兼容）：
                  1. 配件 AttachType ∈ 枪械 SubAttachtype
                  2. 配件 SubItemtype 为 [0]/空，或含枪械 ItemType（如 80310 步枪）
                  3. 配件 SubAmmotype 为 [0]/空，或含枪械 AmmoType（如 8041010 轻型弹药）
                  4. 配件 SubWeapontype 为 [0]/空，或含枪械 WeaponType（10101001 警探）
                注：SubAttachtype 逐品质递增（Q1 无增幅器槽位、Q2 起才有），
                这里按枪械线的跨品质并集判定，即「该枪械满品质时能装」，
                不体现品质解锁条件。

------------------------------------------------------------
刻意不导出 / 需要留意的地方
------------------------------------------------------------
1. SECAttachmentWeapon（6 条）与 SECAttachmentArmor（3 条）为历史遗留表：
   前者 4080001~4080003 与 SECItem 的「收束器 Ⅰ」等同 ID 但名字完全不同
   （枪管稳定器-白 / 激光镭射-白），后 3 条 4084050* 与后者 4094001~4094003
   在 SECItem 中根本不存在 —— 判定为废弃表，不参与导出。
2. **SECAttachment.PropertyGrowth（主属性增减）不导出**，只留 desc 文案：
   它形如「Scattering|4」「MonsterDamage|*0.01」，看似能给出结构化数值，
   但实测 322 个条目里 305 个属性名、285 个数值就写在 desc 原文里，属重复；
   更麻烦的是有 20 条 desc 与表内数值互相矛盾，且加值（4 = 几点）与百分比
   之间没有统一基数，强行 ×2 换算在瞄具、枪托族会直接算错：

     制退器 Ⅱ          desc 晶源体伤害 +3%  表内 *0.02 = 2%
     快速枪托 Ⅰ/Ⅱ/Ⅲ    desc 操控 +10/20/30% 表内加值 6/12/18（×2 = 12/24/36%）
     狙击枪托 Ⅰ/Ⅱ/Ⅲ    desc 操控 +6/12/18%  表内加值 4/8/12 （×2 = 8/16/24%）
     3倍快速瞄具等 7 件 desc 操控 +10%       表内加值 1（×2 = 2%，个别为 -2%）
     超载核心【潮音】等 4 件 desc 散射 +5%    表内加值 4（×2 = 8%）

   玩家在游戏里看到的就是 desc，两份数值并存只会把矛盾暴露给读者，
   故主属性只认 desc。二级细分（detail，游戏描述里根本不写）照常导出 ——
   交叉验证也支持这个选择：detail 的幅度与 desc 一致（快速枪托 10%、
   狙击枪托 6%、制退器Ⅱ 后坐 16% 全部对得上），说明 desc 的百分比本来就
   来自 growth 数组，PropertyGrowth 那套「面板点数」才是异类。
3. SEC_AttachmentAttribute（117 条，30+ 个 Sc* 倍率）未默认导出：
   其数值 ≈ 上面 growth 数组 × 1000（如 ScSpreadAccuracyFactor=80 ⇔ *0.08），
   且数据包内没有 Sc* → 中文名的字典，强行取名属于臆测。
   需要时把 EXPORT_ENGINE_ATTRS 设为 True，会额外输出 engine 原始字典。
4. 当前配件 IfSell 恒 1、IfMustBound 恒 0、IfDurability 恒 false、IfView 恒 false、
   IfStack 恒 true 但 WarehouseStackLimit 恒 1（实际不可堆叠）、
   物资中心无在售（SECShopItem 覆盖 0/137），故这些字段不导出。
5. SECAttachment.Quality 与 SECItem.Quality 有 2 条不一致（4084706 / 4084707）。
   这两条都是「【敬请期待】」占位（生存增幅器），已随占位过滤剔除，
   不会再出现在产物里，也不需要 INCLUDE_ARMOR_MODS 来解释差异。
"""
from utils.common import load_json_file, save_and_diff_data, is_deprecated_name

# 与 generate_sec_items.py 共用同一套掉落反查，避免两处口径漂移
from modules_sec.generate_sec_items import _build_loot_index, _icon_id

TABLE_NAME = "SECAttachment"

# ── 导出范围 ─────────────────────────────────────────────────────
# True = 额外纳入 8161110 生存增幅器 / 8161111 弦化增幅器（挂防具；原始 12 条，
#        其中 5 条「【敬请期待】」占位已在下方过滤，实际入表 7 条）
INCLUDE_ARMOR_MODS = True
# 是否保留名称含「废弃」的历史条目（8 条）—— 默认跳过，改 True 可临时导出
INCLUDE_DEPRECATED = False
# 是否反查「该配件能从哪些容器搜到」
INCLUDE_LOOT = True
# 是否输出 SEC_AttachmentAttribute 的原始 Sc* 倍率（见文件头第 2 条）
EXPORT_ENGINE_ATTRS = False

# 无交易行数据时的参考价回算倍数（与物品图鉴保持一致）
VALUE_FALLBACK_MULT = 2.5

# 占位条目（游戏里尚未公布名称的空壳）：名字含这些词的整条跳过，
# 与 generate_sec_drops.PLACEHOLDER_HINTS 同口径；不跳会渲染出「【敬请期待】」卡。
PLACEHOLDER_HINTS = ("敬请期待",)


def is_placeholder_name(name):
    return any(h in (name or "") for h in PLACEHOLDER_HINTS)

# 枪械配件槽位（816 下三级分类）
WEAPON_ATTACH_TYPES = {
    8161010, 8161011, 8161012, 8161013, 8161014,
    8161015, 8161016, 8161017, 8161018, 8161019,
}
# 防具增幅器
ARMOR_ATTACH_TYPES = {8161110, 8161111}

# 属性名兜底：SECGunPropertyDisplayControl 只收录散射/后坐/操控三族，若 detail 里
# 出现 Damage / MonsterDamage 这类主属性 key，名称取配件描述文案的用词
PROP_NAME_FALLBACK = {
    "Damage": "伤害",
    "MonsterDamage": "晶源体伤害",
    "AttackSpeed": "射速",
    "AmmoSpeed": "枪口初速",
}

# 二级细分属性：源字段 → 所属主属性 key
DETAIL_GROUPS = (
    ("ScatteringGrowth", "Scattering"),
    ("GunrecoilGrowth", "GunRecoil"),
    ("HandlingspeedGrowth", "HandlingSpeed"),
)


# ======================= 基础工具 =======================


def _rows(table_name):
    """读取 DataTable 的 Rows；失败返回空 dict"""
    data = load_json_file(table_name)
    if not data:
        return {}
    try:
        return data[0].get("Rows", {}) or {}
    except (IndexError, AttributeError):
        return {}


def _text(node):
    """UE 文本结构 → 字符串（优先本地化）"""
    if not isinstance(node, dict):
        return node or ""
    return node.get("LocalizedString") or node.get("SourceString") or ""


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _num(v, default=0):
    """保留小数（配件有 0.03 / -0.29 这类）"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if f == int(f):
        return int(f)
    return round(f, 6)


def _ids(v):
    """把 [0] / [] / None 统一成干净列表"""
    if not isinstance(v, list):
        return []
    return [_int(x) for x in v if x not in (None, "")]


def _unrestricted(ids):
    """[0] 或空数组都表示「不限制」"""
    return not ids or ids == [0]


def _to_title_list(text_map, ids):
    """来源/用途字典 → 标题列表

    只取 title，忽略 desc（配件的 desc 全表恒定为「局内各处都有机会搜刮到」
    这一句说明，对每条都是同一句话，丢进 wiki 模板写死更合适）。
    当前配件每条只引用 1 个来源、且全表同为「局内搜刮」，故输出为纯字符串；
    将来若同一配件引用多个来源（title 互不相同），降级为字符串数组。
    """
    titles = []
    for raw_id in ids:
        row = text_map.get(_int(raw_id))
        if not row:
            continue
        title = row["title"]
        if title not in titles:
            titles.append(title)
    if not titles:
        return None
    return titles[0] if len(titles) == 1 else titles


# ======================= 属性解析 =======================
def _build_prop_map():
    """AttrKey → {name, inverted}，取自 SECGunPropertyDisplayControl"""
    prop_map = {}
    for row in _rows("SECGunPropertyDisplayControl").values():
        key = row.get("AttrKey")
        if not key:
            continue
        prop_map[key] = {
            "name": _text(row.get("Name")) or key,
            "inverted": bool(row.get("IsInverted")),
        }
    return prop_map


def _prop_name(key, prop_map):
    if key in prop_map:
        return prop_map[key]["name"]
    return PROP_NAME_FALLBACK.get(key, key)


def _parse_growth(raw, prop_map):
    """解析 "Key|值" 形式的成长项 → dict；空串/异常返回 None

    值以 * 开头表示比例（*0.08 = 8%），否则为加值（4 = 4 点）。
    比例型另给 pct（×100 的展示百分比）；加值型不给 pct —— 加值与百分比之间
    没有统一的换算基数（见文件头「为什么不导出 PropertyGrowth」）。
    """
    if not isinstance(raw, str):
        return None
    raw = raw.strip()
    if not raw or "|" not in raw:
        return None
    key, val = raw.split("|", 1)
    key, val = key.strip(), val.strip()
    if not key or not val:
        return None

    mode = "rate" if val.startswith("*") else "add"
    num = _num(val.lstrip("*"), None)
    if num is None:
        return None

    item = {
        "key": key,
        "name": _prop_name(key, prop_map),
        "mode": mode,
        "value": num,
    }
    if mode == "rate":
        item["pct"] = _num(num * 100)
    return item


def _build_detail(att, prop_map):
    """三个 growth 数组 → 每条参数自带正确方向的可读字符串列表

    符号规则：写的是**参数自身的实际增减**，已对 IsInverted 做过翻转——
      · IsInverted=true（散射值、后坐倍率、切枪/跑射/弦化射击/肩射/开镜时间，
        越小越好）：自身变化 = −raw
      · IsInverted=false（弦化切换速率、瞄准/行走/疾跑移速、弦化飘飞速度，
        越大越好）：自身变化 = +raw
    例：CQB枪管Ⅱ → ["站立最小散射 -8%", "站立最大散射 -8%", "每次开火散射变化 -8%",
                     "垂直后坐力倍率 +8%", …, "切枪时间 -12%", "弦化切换速率 +12%", …]
    这样每条字符串自解释（「切枪时间 -12%」就是切枪变快 12%），wiki 逐行
    展示即可，不存在把数值读反的可能；代价是放弃了机器可读的 group/value
    结构（要做数值排序/筛选需自行解析字符串）。
    顺序保持原表行序（散射→后坐→操控，组内按表内出现顺序）。
    """
    lines = []
    for field, _group_key in DETAIL_GROUPS:
        for raw in att.get(field) or []:
            parsed = _parse_growth(raw, prop_map)
            if not parsed:
                continue
            value = parsed.get("pct", parsed["value"])
            if not value:
                continue
            inverted = prop_map.get(parsed["key"], {}).get("inverted", False)
            actual = -value if inverted else value
            sign = "+" if actual > 0 else "-"
            lines.append("%s %s%s%%" % (parsed["name"], sign, abs(actual)))
    return lines


def _build_engine(att_id, engine_map):
    """SEC_AttachmentAttribute 原始倍率（仅非零），键名不做中文臆测"""
    row = engine_map.get(str(att_id))
    if not isinstance(row, dict):
        return None
    return {k: _num(v) for k, v in row.items() if k.startswith("Sc") and v}


# ======================= 适用性反推 =======================
def _build_weapon_lines():
    """WeaponType（枪械线 ID）→ 兼容判定所需字段

    SECWeapon 每条枪械有 6 个品质行：名称 / 枪种 / 弹种恒定，但 SubAttachtype
    逐品质递增（Q1 没有增幅器槽位，Q2 起才有）。所以名称取首行，
    SubAttachtype 必须跨品质取并集，否则增幅器会算不出适用枪械。
    """
    lines = {}
    for row in _rows("SECWeapon").values():
        wt = _int(row.get("WeaponType"))
        if not wt:
            continue
        line = lines.get(wt)
        if line is None:
            lines[wt] = {
                "id": wt,
                "name": _text(row.get("WeaponName")),
                "type": _text(row.get("WeaponTips")),
                "itemType": _int(row.get("ItemType")),
                "ammoType": _int(row.get("AmmoType")),
                "attachTypes": set(_ids(row.get("SubAttachtype"))),
            }
            continue
        line["attachTypes"].update(_ids(row.get("SubAttachtype")))
    return lines


def _build_compat(att, weapon_lines, type_map):
    """按四条规则反推该配件能装到哪些枪械线上"""
    attach_type = _int(att.get("AttachType"))
    sub_item = _ids(att.get("SubItemtype"))
    sub_ammo = _ids(att.get("SubAmmotype"))
    sub_weapon = _ids(att.get("SubWeapontype"))

    matched = []
    for wt, line in weapon_lines.items():
        if attach_type not in line["attachTypes"]:
            continue
        if not _unrestricted(sub_item) and line["itemType"] not in sub_item:
            continue
        if not _unrestricted(sub_ammo) and line["ammoType"] not in sub_ammo:
            continue
        if not _unrestricted(sub_weapon) and wt not in sub_weapon:
            continue
        matched.append(line)

    matched.sort(key=lambda x: (x["type"], x["id"]))

    # 枪种：从命中的枪械线反推（SubItemtype 为 [0] 时也能得到具体枪种）
    # 只输出名称：枪种名、枪械名在表内均唯一（7 个枪种 / 29 条枪械线，无重名，
    # 且枪种名与枪械名不撞车），id 属于内部映射，展示与筛选都用不到
    seen_type = {}
    for line in matched:
        if line["itemType"] not in seen_type:
            seen_type[line["itemType"]] = type_map.get(line["itemType"], "")

    # 弹种：优先用 SubAmmotype，[0] 时从命中枪械的弹种反推
    ammo_ids = sub_ammo if not _unrestricted(sub_ammo) else sorted(
        {line["ammoType"] for line in matched}
    )

    compat = {
        "weaponTypes": [seen_type[k] for k in sorted(seen_type)],
        "weaponLines": [line["name"] for line in matched],
        "ammoTypes": [type_map.get(a, "") for a in ammo_ids if a],
    }
    if _int(att.get("AttachType")) in ARMOR_ATTACH_TYPES:
        # 挂防具的增幅器：不适用任何枪械
        compat = {"weaponTypes": [], "weaponLines": [], "ammoTypes": [], "armor": True}
    return compat


def _build_ammo(att, weapon_lines):
    """弹匣扩容：AmmoGrowth 逐枪械线给载弹增量（同 compat，只留枪械名）"""
    result = []
    for row in att.get("AmmoGrowth") or []:
        if not isinstance(row, dict):
            continue
        wt = _int(row.get("SubWeapontype"))
        add = _int(row.get("AmmoGrowthnum"))
        if not wt or not add:
            continue
        line = weapon_lines.get(wt)
        result.append({
            "name": line["name"] if line else str(wt),
            "add": add,
        })
    return result


# ======================= 主流程 =======================
def export_sec_attachment_data():
    print("开始处理 SEC（搜打撤）模式枪械配件数据喵...")

    item_rows = _rows("SECItem")
    att_rows = _rows(TABLE_NAME)
    if not item_rows or not att_rows:
        print("未找到 SECItem / SECAttachment 数据，已跳过喵。")
        return

    # 分类字典
    type_map = {}
    for row in _rows("SECItemType").values():
        type_map[_int(row.get("Id"))] = _text(row.get("DescLong"))

    source_map = {
        _int(k): {"title": _text(v.get("Title")), "desc": _text(v.get("Content"))}
        for k, v in _rows("SECItemSource").items()
    }
    usage_map = {
        _int(k): {"title": _text(v.get("UsageTitle")), "desc": _text(v.get("Content"))}
        for k, v in _rows("SECItemUsage").items()
    }
    trade_map = {_int(k): v for k, v in _rows("SECTradingPlatform").items()}
    engine_map = _rows("SEC_AttachmentAttribute") if EXPORT_ENGINE_ATTRS else {}

    prop_map = _build_prop_map()
    weapon_lines = _build_weapon_lines()
    loot_index = _build_loot_index() if INCLUDE_LOOT else {}

    allowed_types = set(WEAPON_ATTACH_TYPES)
    if INCLUDE_ARMOR_MODS:
        allowed_types |= ARMOR_ATTACH_TYPES

    output_data = []
    skipped_type = skipped_deprecated = skipped_placeholder = 0

    for item_id_s, item in item_rows.items():
        if _int(item.get("ItemType")) != 816:
            continue

        item_id = _int(item.get("ItemId"))
        type3 = _int(item.get("ItemTypeid3tier"))
        if not item_id or type3 not in allowed_types:
            skipped_type += 1
            continue

        att = att_rows.get(str(item_id))
        if not att:
            # 极少数物品在 SECAttachment 中无行，仍可导出但无属性/适用性
            att = {}

        name = _text(item.get("ItemName")).strip()
        if is_placeholder_name(name):
            skipped_placeholder += 1
            continue
        deprecated = is_deprecated_name(name)
        if deprecated and not INCLUDE_DEPRECATED:
            skipped_deprecated += 1
            continue

        # 价值：交易行参考价优先，无行时按售价回算
        price = _int(item.get("PriceSell"))
        trade = trade_map.get(item_id)
        if trade and _int(trade.get("ReferencePrice")):
            value = _int(trade.get("ReferencePrice"))
        else:
            value = int(round(price * VALUE_FALLBACK_MULT))

        entry = {
            "id": item_id,
            # 图标文件编号：通常等于 id，取不到贴图时退回 id
            "icon": _icon_id(item, item_id),
            "name": name,
            "desc": _text(item.get("ItemDesc")).replace("\n", "<br>").strip(),
            "quality": _int(item.get("Quality")),

            # 分类：只留三级分类（装配槽位），一级/三级码恒定或与名称一一对应
            "typeName3": type_map.get(type3, ""),
            "sortId": _int(item.get("SortId")),

            # 经济
            "price": price,
            "value": value,

            # 物理属性
            "sizeW": _int(item.get("ItemWidthDimension")),
            "sizeH": _int(item.get("ItemLengthDimension")),
            "weight": _int(item.get("UnitWeight")),
            "stackMax": _int(item.get("WarehouseStackLimit")),
            "searchTime": _int(item.get("SearchTime")),
            "tradable": bool(item.get("IfTrade")),
        }

        if deprecated:
            entry["deprecated"] = True

        # 配件品质与物品品质不一致时保留原值（仅 2 条重复 ID）
        att_quality = _int(att.get("Quality"))
        if att_quality and att_quality != entry["quality"]:
            entry["attQuality"] = att_quality

        # 二级细分（PropertyGrowth 不导出，理由见文件头）/ 弹匣扩容
        detail = _build_detail(att, prop_map)
        if detail:
            entry["detail"] = detail

        ammo = _build_ammo(att, weapon_lines)
        if ammo:
            entry["ammo"] = ammo

        # 适用性
        entry["compat"] = _build_compat(att, weapon_lines, type_map)

        # 来源 / 用途（只取标题）
        sources = _to_title_list(source_map, item.get("ItemSource", []))
        if sources:
            entry["sources"] = sources
        usages = _to_title_list(usage_map, item.get("ItemUsage", []))
        if usages:
            entry["usages"] = usages

        # 搜刮产出
        loot = loot_index.get(item_id)
        if loot:
            entry["loot"] = loot

        # 引擎原始倍率（可选）
        if EXPORT_ENGINE_ATTRS:
            engine = _build_engine(item_id, engine_map)
            if engine:
                entry["engine"] = engine

        output_data.append(entry)

    # sortId 是游戏内的全局图鉴序号（1~145，中间有空号，且 109 由 4 件共用），
    # 直接沿用即为游戏内顺序；同序号用 id 兜底，保证输出稳定。
    output_data.sort(key=lambda e: (e["sortId"], e["id"]))

    # 统计
    stat = {}
    for e in output_data:
        slot = e["typeName3"] or "未分类"
        stat[slot] = stat.get(slot, 0) + 1

    if skipped_type:
        print(f"（已跳过 {skipped_type} 条非枪械配件 / 防具增幅器）")
    if skipped_deprecated:
        print(f"（已跳过 {skipped_deprecated} 条废弃条目）")
    if skipped_placeholder:
        print(f"（已跳过 {skipped_placeholder} 条占位条目「敬请期待」）")

    added_data = save_and_diff_data(TABLE_NAME, output_data, base_dir="data_sec")
    print(f"SEC 枪械配件数据处理完成喵！共 {len(output_data)} 条。")
    print("槽位分布：" + " / ".join(f"{k} {v}" for k, v in stat.items()))
    return added_data


# 兼容 main.py 里可能使用的命名风格
export_sec_attachments_data = export_sec_attachment_data
