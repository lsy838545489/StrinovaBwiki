# modules_sec/generate_sec_weapons.py
"""
PaperMan（搜打撤 / SEC）模式 · 枪械数据导出
数据源：GameSourceDataCN_TYF/PaperMan/CSV/ 下的 SECItem / SECWeapon /
        SECGunPropertyDisplayControl / SECTradingPlatform …
输出：GameOrganizeData/data/SECWeapon.json + SECWeapon.lua（+ 增量 SECWeapon_Added.lua）

为什么单独成表：枪械的数值在 SECWeapon.DefaultProperty 里，是一串
「属性键|数值|上限」的字符串（如 Damage|21.6|100），物品图鉴的通用字段装不下。
属性中文名/单位来自 SECGunPropertyDisplayControl（34 条）。

掉落池里共 180 件，但**同一把枪只有伤害随品质变化**（弹匣/射速/散射/后坐力四档完全相同）：
  4000001 Q1 伤害 15 → 4005001 Q5 伤害 37.3
所以每件按 id 单独出一张卡（与物品图鉴一致），同时给出 weapon.line（武器线基础 id）
方便日后按枪聚合。

字段：
  id / icon / name / desc / quality / value / price / sortId /
  sizeW / sizeH / weight / stackMax / searchTime / tradable / npcBuy /
  typeName3  三级分类名（枪种，如「突击步枪」）
  weapon     { line, weaponType, ammoType, ammoNum, durability, prototype,
               difficulty, slots = { {id, name}, … },
               props    = { key = 数值, … },   -- DefaultProperty，9 项（评分口径）
               detail   = { scattering, recoil, handling } }  -- 真实物理量
  loot       { rate, best, containers }

detail 三组来自 SECWeapon 的三张属性数组，是「评分之外」的实际手感数值：
  scattering  ScatteringProperty      8 项（最小/最大/每发变化/恢复/肩射·开镜·移动·空中倍率）
  recoil      GunrecoilProperty       4 项（垂直·水平后坐倍率与随机偏移）
  handling    HandlingspeedProperty  12 项（切枪/弦化切换/跑射·弦化射击延迟/肩射·开镜/
                                          四档移速/换弹）
  ⚠ 三组同线各品阶**完全一致**（实测 30 线 × 6 档 0 差异），按件重复导出只为消费端
    取数方便；要瘦身可改为按 line 去重。
  ⚠ handling 有两种键集合：枪械为「战术/空仓换弹」，单发装填类（霰弹、狙击等 2 条线）
    为「首发/单发换弹」，消费端需两者都兼容。
  中文名/单位/是否反向取自 SECGunPropertyDisplayControl（34 条），不在本表内。

另：slots 为 SubAttachtype（可装槽位）逐个翻名，件数 2~9 不等，非固定 8/9；
    prototype 为 WeaponString（游戏内原型代号，如 M4A1）；durability 为 CostDurability，
    difficulty 为 EnemyDifficultyGradient。
"""

from utils.common import load_json_file, save_and_diff_data
from modules_sec.generate_sec_items import _build_loot_index, _icon_id

TABLE_NAME = "SECWeapon"
WEAPON_TYPE = 803
VALUE_FALLBACK_MULT = 2.5

# 卡片上展示的 6 项主属性（其余留在 props 里备查）
CARD_PROPS = ["Damage", "AttackSpeed", "Scattering", "GunRecoil", "HandlingSpeed"]


def _rows(name):
    data = load_json_file(name)
    if not data:
        return {}
    try:
        return data[0].get("Rows", {}) or {}
    except (IndexError, AttributeError):
        return {}


def _text(node):
    if not isinstance(node, dict):
        return node or ""
    return node.get("LocalizedString") or node.get("SourceString") or ""


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _num(v, default=0.0):
    try:
        f = float(v)
        return int(f) if f == int(f) else round(f, 2)
    except (TypeError, ValueError):
        return default


def _exact(v, default=0.0):
    """保留原始精度（不四舍五入），整数值收敛成 int，便于 Lua 侧直接参与运算"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return int(f) if f == int(f) else f


def _parse_props(node_list):
    """DefaultProperty → {键: 数值}；原始串形如 'Damage|21.6|100'"""
    out = {}
    for node in node_list or []:
        s = _text(node)
        parts = s.split("|")
        if len(parts) < 2:
            continue
        try:
            out[parts[0]] = float(parts[1])
        except ValueError:
            continue
    return out


def _detail(node_list):
    """属性数组 → {键: 数值}，数值保留原始精度"""
    return {k: _exact(v) for k, v in _parse_props(node_list).items()}


def _slots(ids, type_map):
    """SubAttachtype → [{id, name}]；名称取自 SECItemType 三级分类（枪口/枪管/瞄具…）"""
    out = []
    for raw in ids or []:
        sid = _int(raw)
        if not sid:
            continue
        out.append({"id": sid, "name": type_map.get(sid, "")})
    return out


def _line_id(item_id):
    """武器线基础 id：把品质位（第 4 位）清零，4002001 → 4000001"""
    return item_id - ((item_id // 1000) % 10) * 1000


def export_sec_weapon_data():
    print("开始处理 SEC 枪械数据喵...")

    items = _rows("SECItem")
    weapons = {_int(v.get("ItemId")): v for v in _rows("SECWeapon").values()}
    trade_map = {_int(k): v for k, v in _rows("SECTradingPlatform").items()}
    type_map = {_int(v.get("Id")): _text(v.get("DescLong")) for v in _rows("SECItemType").values()}
    loot_index = _build_loot_index()

    out = []
    for k, row in items.items():
        if _int(row.get("ItemType")) != WEAPON_TYPE:
            continue
        item_id = _int(row.get("ItemId"))
        w = weapons.get(item_id, {})

        sell_price = _int(row.get("PriceSell"))
        trade = trade_map.get(item_id)
        if trade and _int(trade.get("ReferencePrice")):
            value = _int(trade.get("ReferencePrice"))
        else:
            value = int(round(sell_price * VALUE_FALLBACK_MULT))

        props = _parse_props(w.get("DefaultProperty"))

        entry = {
            "id": item_id,
            "icon": _icon_id(row, item_id),
            "name": _text(row.get("ItemName")),
            "desc": _text(row.get("ItemDesc")).replace("\n", "<br>").strip(),
            "quality": _int(row.get("Quality")),
            "value": value,
            "price": sell_price,
            "typeName3": type_map.get(_int(row.get("ItemTypeid3tier")), ""),
            "sortId": _int(row.get("SortId")),
            "sizeW": _int(row.get("ItemWidthDimension")),
            "sizeH": _int(row.get("ItemLengthDimension")),
            "weight": _int(row.get("UnitWeight")),
            "stackMax": _int(row.get("WarehouseStackLimit"), 1),
            "searchTime": _int(row.get("SearchTime")),
            "tradable": bool(row.get("IfTrade")),
            "npcBuy": bool(row.get("IfBuyFromNpc")),
            "weapon": {
                "line": _line_id(item_id),
                "weaponType": _text(w.get("WeaponTips")),
                "ammoType": type_map.get(_int(w.get("AmmoType")), ""),
                "ammoNum": _int(w.get("AmmoNum")),
                "durability": _int(w.get("CostDurability")),
                "prototype": _text(w.get("WeaponString")),
                "difficulty": _int(w.get("EnemyDifficultyGradient")),
                "slots": _slots(w.get("SubAttachtype"), type_map),
                "props": {kk: _num(vv) for kk, vv in props.items()},
                "detail": {
                    "scattering": _detail(w.get("ScatteringProperty")),
                    "recoil": _detail(w.get("GunrecoilProperty")),
                    "handling": _detail(w.get("HandlingspeedProperty")),
                },
            },
        }

        loot = loot_index.get(item_id)
        if loot:
            entry["loot"] = loot

        out.append(entry)

    out.sort(key=lambda e: (e["sortId"], e["id"]))

    save_and_diff_data(TABLE_NAME, out, base_dir="data_sec")
    print(f"SEC 枪械数据处理完成喵！共 {len(out)} 条。")
    return out


if __name__ == "__main__":
    export_sec_weapon_data()
