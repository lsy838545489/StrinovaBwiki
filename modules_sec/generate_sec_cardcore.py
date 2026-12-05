# modules_sec/generate_sec_cardcore.py
"""
PaperMan（搜打撤 / SEC）模式 · 卡核构筑数据导出

数据源：GameSourceDataCN_TYF/PaperMan/CSV/SEC*.json（与 generate_sec_items.py 同源）

游戏内术语对照（做 wiki 页面/筛选项时用游戏叫法）：
  「芯元」 = SECCard（本项目说的「卡牌」）
  「阵列」 = SECCoreTier / SECCoreAffix / SECCoreTrans（本项目说的「谐定阵列/核心」）

一次运行输出 5 份数据（均写入 GameOrganizeData/data/，并自动产出 *_Added.lua 增量）：

  SECCard          卡牌表          ← SECCard + SECCardTag + SECCardLevel + SECCardGift 反查
  SECCoreAffix     核心词条表      ← SECCoreAffix
  SECCoreTier      谐定阵列档位    ← SECCoreTier + SECItem（核物品品质/名称）
  SECCoreTrans     槽位联动规则    ← SECCoreTrans
  SECCardProBuild  推荐构筑标签    ← SECCardProBuild（仅标题行，不含具体卡组）

------------------------------------------------------------
一、卡牌（SECCard）
------------------------------------------------------------
  id            卡牌 ID（4130xxx 常驻数值卡 / 4131~4134xxx 特殊机制卡）
  name          卡名（NameFull，已含 -I/-II 或 -基点/-升变/-危峰 后缀）
  quality       品质 2~5，名称见 qualityName
  qualityName   品质名：精致/卓越/完美/臻藏（SECItemQualityRes，与本模式物品同编号）
  tags/tagIds   卡牌标签（攻击/弱点/技能/枪械/生存…），来自 SECCardTag
  group         卡组/主题编号（表内 Group）；0 表示无成组关系，散卡共 31 张
  series        同组卡名的公共前缀（如「崩解反应」）；组内名称无公共前缀时省略
  siblings      同组其他卡 ID（便于做「同系列」跳转）；组内仅 1 张时省略

  levelMax      最高等级（全表恒 5）
  score         卡牌分值（ScoreOffer，200/300/400/500，用于卡组总评分）
  special       IsSpecial 标记（38 张为 true：含 -基点/升变/危峰 三档卡与角色专属卡）
  show          IsShow 是否在游戏内可见（默认只导出可见卡，见 INCLUDE_HIDDEN_CARDS）
  src           获取来源文案（DescItemSource，全表统一为「任意卡包都有概率获得」）

  desc /
  descShort /
  descSuper     三段描述模板，保留 {0}/{1}… 占位符

  attrs         属性映射（AttrMapping + AttrIfActive）：
                  {id, name, active, fmtOnly?}
                id 指向 SECAttribute，其中 900/901/902/910/911 是纯格式占位属性
                （整数%(900) / 1位小数%(901) / 2位小数%(902) / 整数(910) / 1位小数(911)），
                这类条目带 fmtOnly=true，wiki 渲染属性面板时应过滤掉。
                active=false 表示该属性不进面板，仅用于描述文本取格式。

  levels        等级数值，Lv0~Lv5 全量：
                  lv      等级
                  params  该级原始参数数组（DescParamLevel{lv}）
                  text    用 desc 渲染后的成品文案（负值自动带 -，百分比/单位按属性格式）
                Lv0 是数值基数（多为 0），游戏内不展示，wiki 展示时从 Lv1 起即可。

  upgrade       升级消耗（表内 4 条 = Lv1→Lv2 / Lv2→Lv3 / Lv3→Lv4 / Lv4→Lv5）：
                  idx     第几次升级（1~4）
                  mat     材料 [{tagId, tag, quality, qualityName, num, name}]（按标签+品质扣）
                  powder  激化晶体消耗 {id, name, num}（Currency 16）
                  money   联合币消耗 {id, name, num}（Currency 14）

  powderDust    激化晶体 5 档返还/消耗（表内 PowderDust，长度 5 与升级 4 档错位，
                表内无字段说明，名称沿用原表，疑似分解/回退返还，展示前请核对游戏内表现）

  packs         可获得该卡的礼盒（反查 SECItemGift.Content）：
                  id/name    礼盒物品 ID / 名称
                  weight     该卡在礼盒内的权重
                  total      礼盒内权重合计
                  rate       权重占比（固定礼盒无此字段）
                  fixed      true = 固定内容（WeightRule=0 或权重全 0）
                  via        该卡经由嵌套礼盒间接获得时，记录外层礼盒 ID

  levelOverride SECCardLevel 覆写行（仅 2 条，RowName 形如「Duration.Speed.XXX」）：
                  {rowKey, values[6]}
                该表与 DescParamLevel 的对应关系未在数据内注明，故原样导出不覆盖主数值。

------------------------------------------------------------
二、词条（SECCoreAffix）
------------------------------------------------------------
  id            词条 ID（4138xxx）
  name          词条名（AffixName）
  group         词条分组（SECCoreAffixGroup 仅 4 组且无名称，故只给编号）
  special       IsSpecial
  levelMin      最低生效档位（LevelMin：1/3/4，对应核的档位）
  sameMax       同词条叠加上限（SameMax，99999 视为不限）
  conflict      冲突标记原值（ConflictType，出现 1~6，与 GroupId 1~4 不同源，未做映射）
  desc /
  descShort     描述模板
  attrs         同卡牌
  levels        Lv0~Lv5 数值与渲染文案（格式规则同卡牌）

------------------------------------------------------------
三、谐定阵列档位（SECCoreTier）
------------------------------------------------------------
  id            核物品 ID（4139001~4139006，与 SECItem 一一对应，作为主键）
  tier          档位号（1/2/3/4/5/8；8 = 预留核，未启用，见 INCLUDE_RESERVED_TIER）
  name          档位名（谐定阵列-优秀/精致/卓越/完美/传说）
  quality       核物品品质（取自 SECItem.Quality）
  affixNum      可带词条数（0/1/2/3/4/4）
  pressureMax   压力上限（50/70/90/120/150）——构筑强度的核心约束
  fixTier       修复材料档（MatFixTier）
  fixPressure   压力分段修复倍率 [{lt, mult}]（压力 < lt 时按 mult 倍消耗）
  wash          洗练材料（MatNeedWashall）
  reset         重置消耗（ResetCost）
  break         分解产出（ItemBreak）
  packs         可获得该核的礼盒（同卡牌反查）

  注意：Tier 8「预留核」与 Tier 5「传说」的压力上限/词条数在表内完全并列，
        且游戏内已有 4139005 物品，故默认保留并标 tier=8，wiki 可自行决定是否展示。

------------------------------------------------------------
四、槽位联动（SECCoreTrans）
------------------------------------------------------------
  id            TransId（1 平凡 / 2 聚焦 / 3 共振 / 4 虹吸 / 5 同调 / 6 分形）
  rowKey        DataTable 行名（与 TransId 不一致，如行 1 = TransId 3，导出时保留对照）
  name          联动名
  desc /
  descShort /
  range         完整描述 / 简描述 / 影响范围
  params        EffectParam 原值

------------------------------------------------------------
五、推荐构筑标签（SECCardProBuild）
------------------------------------------------------------
  id            行 ID（1001~1005 / 1101~1125 / 1201~1208）
  type          条件类型：1 玩法风格 / 2 角色 / 3 武器类型（由 RoleId、SecItemType 的分布推断）
  title         标题（通用风格 / 首领挑战 / 角色名 / 枪种名）
  roleId/roleName       type=2 时的角色
  itemType/itemTypeName type=3 时的枪械类型（SECItemType，如 80310 突击步枪）
  desc          表内 Desc，当前全为空

  该表只有推荐栏目标题，不含具体卡组清单，卡组需 wiki 侧手工维护。

------------------------------------------------------------
口径与取舍
------------------------------------------------------------
- 品质名/品质色/图标统一交给 wiki 模块按 id 处理，本脚本不导出（与 generate_sec_items.py 一致）。
- 所有描述文本（desc/descShort/descSuper/range）中的换行统一转 <br>：Lua 导出函数只转义
  引号不转义换行，原样写入会破坏 .lua 语法；该口径与 SECItem.desc 一致。
- 数值渲染规则：FormatCalc=1 视为百分比（×100），FormatPlaces 为小数位，
  FormatPrefix=1 时正数加「+」，FormatSuffix=1 加「%」、=2 加「x」。该规则由
  900/901/902/910/911 这组「纯格式属性」反推验证。
  **取整是 float32 + 向下截断，不是四舍五入**：实机截图（芯元列表）里 0.036 → 3.59%、
  0.03 → 2.99%、0.7 → 69%，全部比表内数值略低，用四舍五入会得到 3.60/3.00/70%。
  截断必须建立在 float32 上——用 double 算 0.03×100 会被舍入回 3.0，截断就失效。
  属性 0/17（无意义/其他属性）仍按原值输出，故 levels 同时保留 params 原始值。
- 参数与属性按索引对齐（AttrMapping[i] 描述 DescParamLevel*[i]）；参数多于属性时
  多出的参数按原值渲染，仅用于 descSuper 的部分特殊卡会出现此情况。
"""
import math
import re
import struct

from utils.common import load_json_file, save_and_diff_data, id_to_Role_name, DEPRECATED_NAME_KEYWORDS

# ======================= 表名 =======================
TABLE_CARD = "SECCard"
TABLE_CARD_LEVEL = "SECCardLevel"
TABLE_CARD_TAG = "SECCardTag"
TABLE_CARD_PRO = "SECCardProBuild"
TABLE_AFFIX = "SECCoreAffix"
TABLE_TIER = "SECCoreTier"
TABLE_TRANS = "SECCoreTrans"
TABLE_ATTR = "SECAttribute"
TABLE_QUALITY = "SECItemQualityRes"
TABLE_ITEM_TAG = "SECItemTag"
TABLE_CURRENCY = "Currency"
TABLE_ITEM = "SECItem"
TABLE_ITEM_TYPE = "SECItemType"
TABLE_GIFT = "SECItemGift"

# ======================= 开关 =======================
# 是否导出 IsShow=0 的卡（17 张：开发中/废弃/测试命名，游戏内不可见）
INCLUDE_HIDDEN_CARDS = False
# 是否导出 Tier=8「预留核」（未启用的占位档）
INCLUDE_RESERVED_TIER = True
# 是否反查礼盒产出（卡包/核礼盒）
INCLUDE_PACKS = True
# 反查礼盒时过滤名称含「测试 / 废弃 / Release」的礼盒（这些礼盒本身不在正式服流通）
EXCLUDE_TEST_PACKS = True
# 是否导出推荐构筑标签表
EXPORT_PRO_BUILD = True

# 推荐构筑表的条件类型（依据 RoleId / SecItemType 的取值分布推断）
PROBUILD_CONDITION = {
    1: "玩法风格",
    2: "角色",
    3: "武器类型",
}

# 礼盒名过滤关键词（「废弃」沿用共用的废弃判定关键词，见 utils.common）
_TEST_PACK_KEYS = ("测试", "废弃") + DEPRECATED_NAME_KEYWORDS + ("Release", "release")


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


def _desc(node):
    """描述类文本 → 单行字符串

    礼盒/词条/联动描述里有换行，直接写进 Lua 的双引号串会破坏语法
    （utils.format_lua_table 只转义引号，不转义换行），
    这里统一转 <br>，与 generate_sec_items.py 处理 SECItem.ItemDesc 的口径一致。
    """
    return _text(node).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>").strip()


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _num(v, default=0):
    """保留小数（0.0475 这类）"""
    try:
        f = float(v)
        return int(f) if f == int(f) else f
    except (TypeError, ValueError):
        return default


def _plain(value):
    """无格式属性时的原样数值"""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return str(int(value)) if value == int(value) else f"{value:g}"
    return str(value)


# ======================= 数值格式化 =======================
def _f32(value):
    """按 float32 精度取整（游戏内数值以单精度浮点存储）"""
    try:
        return struct.unpack("f", struct.pack("f", float(value)))[0]
    except (OverflowError, struct.error):
        return float(value)


def _fmt_value(value, attr):
    """按 SECAttribute 的格式定义渲染单个数值

    游戏内显示口径实测为「float32 → ×100 → 向下截断 → 去掉尾随 0」，
    不是四舍五入：0.036 显示 3.59%（不是 3.60%）、0.03 显示 2.99%、0.7 显示 69%。
    截断必须建立在 float32 上，用 double 算 0.03×100 会被舍入成 3.0，截断就失效了。
    """
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return _plain(value)
    if not attr:
        return _plain(value)

    places = attr.get("places", 0)
    # FormatPlaces=999 的是占位属性（无意义/其他属性），不参与格式化
    if places >= 100:
        return _plain(value)

    scaled = _f32(value)
    if attr.get("calc") == 1:
        scaled *= 100

    factor = 10 ** places
    truncated = math.trunc(scaled * factor) / factor

    text = f"{truncated:.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if attr.get("prefix") == 1 and truncated > 0:
        text = "+" + text
    if attr.get("suffix") == 1:
        text += "%"
    elif attr.get("suffix") == 2:
        text += "x"
    return text


def _render(template, params, attrs):
    """把描述模板里的 {0}/{1}… 替换为格式化数值"""
    if not template:
        return ""

    def repl(match):
        idx = int(match.group(1))
        if idx >= len(params):
            return ""
        attr = attrs[idx] if idx < len(attrs) else None
        return _fmt_value(params[idx], attr)

    return re.sub(r"\{\s*(\d+)\s*\}", repl, template)


def _attr_defs(ids, attr_map):
    """按索引取出属性定义（缺失时给 None，渲染走原值）"""
    return [attr_map.get(_int(i)) for i in ids]


def _attr_brief(ids, active_flags, attr_map):
    """导出给 wiki 的属性列表

    id >= 900 的是「纯格式属性」（900/901/902/910/911），只用来给描述文本取格式，
    不是真实可展示属性，这里打上 fmtOnly 标记，wiki 渲染属性面板时应过滤。
    """
    out = []
    for i, aid in enumerate(ids):
        aid = _int(aid)
        info = attr_map.get(aid) or {}
        brief = {
            "id": aid,
            "name": info.get("name", ""),
            "active": bool(active_flags[i]) if i < len(active_flags) else False,
        }
        if aid >= 900:
            brief["fmtOnly"] = True
        out.append(brief)
    return out


def _level_entries(row, level_max, template, attrs):
    """构造 Lv0~LvMax 的数值与渲染文案"""
    levels = []
    for lv in range(0, level_max + 1):
        params = [_num(x) for x in (row.get(f"DescParamLevel{lv}") or [])]
        levels.append({
            "lv": lv,
            "params": params,
            "text": _render(template, params, attrs),
        })
    return levels


# ======================= 材料 / 货币 =======================
def _mat_entries(arr, tag_map, quality_map):
    """材料消耗：SECCard.MatUpgrade 的 {ItemTag, Quality, Num}"""
    out = []
    for m in arr or []:
        tag_id = _int(m.get("ItemTag"))
        quality = _int(m.get("Quality"))
        tag = tag_map.get(tag_id, "")
        quality_name = quality_map.get(quality, "")
        name = "·".join(x for x in (tag, quality_name) if x)
        out.append({
            "tagId": tag_id,
            "tag": tag,
            "quality": quality,
            "qualityName": quality_name,
            "num": _int(m.get("Num")),
            "name": name,
        })
    return out


def _cost_entries(arr, currency_map, item_name_map):
    """货币/物品消耗：{ItemId, ItemAmount}"""
    out = []
    for m in arr or []:
        item_id = _int(m.get("ItemId"))
        name = currency_map.get(item_id) or item_name_map.get(item_id, "")
        out.append({
            "id": item_id,
            "name": name,
            "num": _int(m.get("ItemAmount")),
        })
    return out


# ======================= 礼盒反查 =======================
def _build_pack_index(gift_rows, item_name_map):
    """ItemId(卡/核) → 可产出它的礼盒列表

    礼盒内容可直接是卡/核，也可以是另一个礼盒（如 4103203 → 4103302/4103303），
    嵌套只展开一层；嵌套场景下 total 取父礼盒权重和，rate 仅供参考。
    """
    gifts = {_int(k): v for k, v in gift_rows.items()}
    if not gifts:
        return {}

    def collect(gift_id, depth, via):
        gift = gifts.get(gift_id)
        if not gift:
            return {}
        content = gift.get("Content") or []
        total = sum(_int(c.get("Weight")) for c in content)
        fixed = _int(gift.get("WeightRule")) == 0 or total == 0
        result = {}
        for c in content:
            item_id = _int(c.get("ItemId"))
            if not item_id:
                continue
            if item_id in gifts and depth < 1:
                for k, v in collect(item_id, depth + 1, gift_id).items():
                    result[k] = v
            else:
                result[item_id] = {
                    "weight": _int(c.get("Weight")),
                    "total": total,
                    "fixed": fixed,
                    "via": via,
                }
        return result

    index = {}
    for gift_id in gifts:
        for item_id, info in collect(gift_id, 0, None).items():
            index.setdefault(item_id, []).append({
                "id": gift_id,
                "name": item_name_map.get(gift_id, ""),
                **info,
            })
    return index


def _pack_entries(index, item_id):
    """礼盒条目（过滤测试/废弃礼盒，按权重降序）"""
    if not INCLUDE_PACKS:
        return []
    out = []
    for p in index.get(item_id, []):
        name = p.get("name", "")
        if EXCLUDE_TEST_PACKS and any(k in name for k in _TEST_PACK_KEYS):
            continue
        entry = {
            "id": p["id"],
            "name": name,
            "weight": p["weight"],
            "total": p["total"],
            "fixed": p["fixed"],
        }
        if not p["fixed"] and p["total"]:
            entry["rate"] = round(p["weight"] / p["total"], 4)
        if p.get("via"):
            entry["via"] = p["via"]
        out.append(entry)
    out.sort(key=lambda e: (-e.get("weight", 0), e["id"]))
    return out


# ======================= 上下文 =======================
def _build_context():
    """一次性加载所有字典表与索引"""
    attr_map = {}
    for row in _rows(TABLE_ATTR).values():
        attr_id = _int(row.get("Id"))
        attr_map[attr_id] = {
            "id": attr_id,
            "name": _text(row.get("Name")),
            "calc": _int(row.get("FormatCalc")),
            "places": _int(row.get("FormatPlaces")),
            "prefix": _int(row.get("FormatPrefix")),
            "suffix": _int(row.get("FormatSuffix")),
            "cardcore": _int(row.get("ShowInCardcore")),
        }

    quality_map = {
        _int(v.get("QualityId", k)): _text(v.get("Desc"))
        for k, v in _rows(TABLE_QUALITY).items()
    }
    item_tag_map = {
        _int(k): _text(v.get("Name")) for k, v in _rows(TABLE_ITEM_TAG).items()
    }
    card_tag_map = {
        _int(k): {
            "name": _text(v.get("Name")),
            "desc": _text(v.get("Desc")),
        }
        for k, v in _rows(TABLE_CARD_TAG).items()
    }
    item_type_map = {
        _int(v.get("Id", k)): _text(v.get("DescLong"))
        for k, v in _rows(TABLE_ITEM_TYPE).items()
    }

    sec_items = _rows(TABLE_ITEM)
    item_name_map = {
        _int(k): _text(v.get("ItemName")) for k, v in sec_items.items()
    }
    item_quality_map = {
        _int(k): _int(v.get("Quality")) for k, v in sec_items.items()
    }

    currency_map = {
        _int(v.get("Id", k)): _text(v.get("Name"))
        for k, v in _rows(TABLE_CURRENCY).items()
    }

    pack_index = {}
    if INCLUDE_PACKS:
        pack_index = _build_pack_index(_rows(TABLE_GIFT), item_name_map)

    return {
        "attr": attr_map,
        "quality": quality_map,
        "item_tag": item_tag_map,
        "card_tag": card_tag_map,
        "item_type": item_type_map,
        "item_name": item_name_map,
        "item_quality": item_quality_map,
        "currency": currency_map,
        "pack": pack_index,
    }


# ======================= 卡牌 =======================
def _series_prefix(names):
    """同组卡名的公共前缀，无有效前缀返回空串

    成对卡形如「崩解反应-I / 崩解反应-II」，公共前缀会退化到「崩解反应-I」，
    因此还要再去掉结尾的罗马数字与连接符；「先手为强-基点/升变/危峰」这类
    则只需去掉结尾连接符。
    """
    if len(names) < 2:
        return ""
    prefix = names[0]
    for name in names[1:]:
        while prefix and not name.startswith(prefix):
            prefix = prefix[:-1]
    prefix = re.sub(r"[-－·]?\s*(I{1,3}|IV|V|Ⅰ{1,3}|Ⅱ|Ⅲ|Ⅳ|Ⅴ)$", "", prefix)
    return prefix.rstrip("-－· 　")


def _export_cards(ctx):
    card_rows = _rows(TABLE_CARD)
    if not card_rows:
        print("未找到 SECCard 数据，已跳过卡牌导出喵。")
        return

    attr_map = ctx["attr"]
    quality_map = ctx["quality"]
    card_tag_map = ctx["card_tag"]

    # 卡牌分组索引（用于 series / siblings）
    group_names = {}
    group_ids = {}
    for row in card_rows.values():
        if not INCLUDE_HIDDEN_CARDS and not _int(row.get("IsShow")):
            continue
        group = _int(row.get("Group"))
        group_names.setdefault(group, []).append(_text(row.get("NameFull")))
        group_ids.setdefault(group, []).append(_int(row.get("Id")))

    # SECCardLevel 覆写（按 CardId 归并）
    override_map = {}
    for row_key, row in _rows(TABLE_CARD_LEVEL).items():
        card_id = _int(row.get("CardId"))
        if not card_id:
            continue
        override_map.setdefault(card_id, []).append({
            "rowKey": row_key,
            "values": [_num(row.get(f"Value{lv}")) for lv in range(0, 6)],
        })

    output = []
    skipped = 0

    for row in card_rows.values():
        card_id = _int(row.get("Id"))
        if not card_id:
            continue
        if not INCLUDE_HIDDEN_CARDS and not _int(row.get("IsShow")):
            skipped += 1
            continue

        quality = _int(row.get("Quality"))
        level_max = _int(row.get("LevelMax"), 5)
        group = _int(row.get("Group"))

        desc = _desc(row.get("DescLong"))
        desc_short = _desc(row.get("DescShort"))
        desc_super = _desc(row.get("DescSuper"))

        attr_ids = row.get("AttrMapping") or []
        attr_defs = _attr_defs(attr_ids, attr_map)
        attr_active = row.get("AttrIfActive") or []

        entry = {
            "id": card_id,
            "name": _text(row.get("NameFull")),
            "quality": quality,
            "qualityName": quality_map.get(quality, ""),
            "group": group,
            "levelMax": level_max,
            "score": _int(row.get("ScoreOffer")),
            "special": bool(row.get("IsSpecial")),
            "show": bool(_int(row.get("IsShow"))),
            "src": _text(row.get("DescItemSource")),
            "desc": desc,
            "descShort": desc_short,
            "attrs": _attr_brief(attr_ids, attr_active, attr_map),
            "levels": _level_entries(row, level_max, desc, attr_defs),
        }
        if desc_super:
            entry["descSuper"] = desc_super

        # 标签
        tag_ids = [_int(t) for t in (row.get("CardTags") or [])]
        tags = [card_tag_map[t]["name"] for t in tag_ids if t in card_tag_map]
        if tags:
            entry["tagIds"] = tag_ids
            entry["tags"] = tags

        # 系列
        if group > 0:
            prefix = _series_prefix(group_names.get(group, []))
            if len(prefix) >= 2:
                entry["series"] = prefix
            siblings = [cid for cid in group_ids.get(group, []) if cid != card_id]
            if siblings:
                entry["siblings"] = siblings

        # 升级消耗：MatUpgrade / PowderUpgrade / MoneyUpgrade 各 4 条
        mat_up = row.get("MatUpgrade") or []
        powder_up = row.get("PowderUpgrade") or []
        money_up = row.get("MoneyUpgrade") or []
        upgrade = []
        for i in range(max(len(mat_up), len(powder_up), len(money_up))):
            step = {"idx": i + 1}
            if i < len(mat_up):
                step["mat"] = _mat_entries([mat_up[i]], ctx["item_tag"], quality_map)
            if i < len(powder_up):
                step["powder"] = (_cost_entries([powder_up[i]], ctx["currency"], ctx["item_name"]) or [{}])[0]
            if i < len(money_up):
                step["money"] = (_cost_entries([money_up[i]], ctx["currency"], ctx["item_name"]) or [{}])[0]
            upgrade.append(step)
        if upgrade:
            entry["upgrade"] = upgrade

        # PowderDust（5 档，语义未注明，原样导出）
        if row.get("PowderDust"):
            entry["powderDust"] = _cost_entries(row.get("PowderDust"), ctx["currency"], ctx["item_name"])

        # 覆写行
        if card_id in override_map:
            entry["levelOverride"] = override_map[card_id]

        # 礼盒产出
        packs = _pack_entries(ctx["pack"], card_id)
        if packs:
            entry["packs"] = packs

        output.append(entry)

    output.sort(key=lambda e: e["id"])

    if skipped:
        print(f"（已跳过 {skipped} 张 IsShow=0 的隐藏卡）")
    added = save_and_diff_data(TABLE_CARD, output, base_dir="data_sec")
    print(f"SEC 卡牌数据处理完成喵！共 {len(output)} 张。")
    return added


# ======================= 词条 =======================
def _export_affixes(ctx):
    affix_rows = _rows(TABLE_AFFIX)
    if not affix_rows:
        print("未找到 SECCoreAffix 数据，已跳过词条导出喵。")
        return

    attr_map = ctx["attr"]
    output = []

    for row in affix_rows.values():
        affix_id = _int(row.get("AffixId"))
        if not affix_id:
            continue

        desc = _desc(row.get("DescDefault"))
        attr_ids = row.get("AttrMapping") or []
        attr_defs = _attr_defs(attr_ids, attr_map)

        entry = {
            "id": affix_id,
            "name": _text(row.get("AffixName")),
            "group": _int(row.get("GroupId")),
            "special": bool(row.get("IsSpecial")),
            "levelMin": _int(row.get("LevelMin")),
            "sameMax": _int(row.get("SameMax")),
            "desc": desc,
            "descShort": _desc(row.get("DescShort")),
            "attrs": _attr_brief(attr_ids, row.get("AttrIfActive") or [], attr_map),
            # 词条固定 6 档（LevelMin 表示最低可出档位，不影响 6 级数值）
            "levels": _level_entries(row, 5, desc, attr_defs),
        }

        conflict = [_int(x) for x in (row.get("ConflictType") or [])]
        if conflict:
            entry["conflict"] = conflict

        output.append(entry)

    output.sort(key=lambda e: e["id"])
    added = save_and_diff_data(TABLE_AFFIX, output, base_dir="data_sec")
    print(f"SEC 核心词条处理完成喵！共 {len(output)} 条。")
    return added


# ======================= 谐定阵列档位 =======================
def _export_tiers(ctx):
    tier_rows = _rows(TABLE_TIER)
    if not tier_rows:
        print("未找到 SECCoreTier 数据，已跳过档位导出喵。")
        return

    output = []
    for row in tier_rows.values():
        tier = _int(row.get("Tier"))
        item_id = _int(row.get("ItemId"))
        if not item_id:
            continue
        if tier == 8 and not INCLUDE_RESERVED_TIER:
            continue

        quality = ctx["item_quality"].get(item_id, 0)
        entry = {
            "id": item_id,
            "tier": tier,
            "name": _text(row.get("Name")),
            "quality": quality,
            "qualityName": ctx["quality"].get(quality, ""),
            "affixNum": _int(row.get("AffixNum")),
            "pressureMax": _int(row.get("PressureMax")),
            "fixTier": _int(row.get("MatFixTier")),
            "fixPressure": [
                {"lt": _int(p.get("Lessthan")), "mult": _num(p.get("Mult"))}
                for p in (row.get("MatFixPressure") or [])
            ],
            "wash": _cost_entries(row.get("MatNeedWashall"), ctx["currency"], ctx["item_name"]),
            "reset": _cost_entries(row.get("ResetCost"), ctx["currency"], ctx["item_name"]),
            "break": _cost_entries(row.get("ItemBreak"), ctx["currency"], ctx["item_name"]),
        }

        if tier == 8:
            entry["reserved"] = True

        packs = _pack_entries(ctx["pack"], item_id)
        if packs:
            entry["packs"] = packs

        output.append(entry)

    # 按档位排序，预留核（8）排在最后
    output.sort(key=lambda e: (e["tier"], e["id"]))
    added = save_and_diff_data(TABLE_TIER, output, base_dir="data_sec")
    print(f"SEC 谐定阵列档位处理完成喵！共 {len(output)} 档。")
    return added


# ======================= 槽位联动 =======================
def _export_trans(ctx):
    trans_rows = _rows(TABLE_TRANS)
    if not trans_rows:
        print("未找到 SECCoreTrans 数据，已跳过联动导出喵。")
        return

    output = []
    for row_key, row in trans_rows.items():
        trans_id = _int(row.get("TransId"))
        if not trans_id:
            continue
        output.append({
            "id": trans_id,
            "rowKey": row_key,
            "name": _text(row.get("Name")),
            "desc": _desc(row.get("Desc")),
            "descShort": _desc(row.get("DescShort")),
            "range": _desc(row.get("DescRange")),
            "params": [_num(x) for x in (row.get("EffectParam") or [])],
        })

    output.sort(key=lambda e: e["id"])
    added = save_and_diff_data(TABLE_TRANS, output, base_dir="data_sec")
    print(f"SEC 槽位联动规则处理完成喵！共 {len(output)} 条。")
    return added


# ======================= 推荐构筑标签 =======================
def _export_pro_build(ctx):
    pro_rows = _rows(TABLE_CARD_PRO)
    if not pro_rows:
        print("未找到 SECCardProBuild 数据，已跳过构筑推荐导出喵。")
        return

    output = []
    for row in pro_rows.values():
        pro_id = _int(row.get("Id"))
        if not pro_id:
            continue

        cond_type = _int(row.get("ConditionType"))
        role_id = _int(row.get("RoleId"))
        item_type = _int(row.get("SecItemType"))

        entry = {
            "id": pro_id,
            "type": cond_type,
            "typeName": PROBUILD_CONDITION.get(cond_type, ""),
            "title": _text(row.get("Title")),
            "desc": _desc(row.get("Desc")),
        }
        if role_id:
            entry["roleId"] = role_id
            entry["roleName"] = id_to_Role_name.get(role_id, "")
        if item_type:
            entry["itemType"] = item_type
            entry["itemTypeName"] = ctx["item_type"].get(item_type, "")

        output.append(entry)

    output.sort(key=lambda e: e["id"])
    added = save_and_diff_data(TABLE_CARD_PRO, output, base_dir="data_sec")
    print(f"SEC 推荐构筑标签处理完成喵！共 {len(output)} 条。")
    return added


# ======================= 主流程 =======================
def export_sec_cardcore_data():
    print("开始处理 SEC（搜打撤）模式卡核构筑数据喵...")

    if not _rows(TABLE_CARD):
        print("未找到 SECCard 数据，已跳过喵。")
        return

    ctx = _build_context()

    _export_cards(ctx)
    _export_affixes(ctx)
    _export_tiers(ctx)
    _export_trans(ctx)
    if EXPORT_PRO_BUILD:
        _export_pro_build(ctx)

    print("SEC 卡核构筑数据全部导出完成喵！")
