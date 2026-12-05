# modules_sec/generate_sec_armor.py
"""
PaperMan（搜打撤 / SEC）模式 · 防具（超弦装甲）数据导出
数据源：GameSourceDataCN_TYF/PaperMan/CSV/ 下的 SECItem / SECArmor / SECTradingPlatform …
输出：GameOrganizeData/data/SECArmor.json + SECArmor.lua（+ 增量 SECArmor_Added.lua）

为什么单独成表：防具需要 ArmorGrowth / HealthGrowth / SurviveGrowth / SpeedGrowth /
PveDamagedefenseValue 五个专有字段（护甲 / 生命 / 生存 / 移速 / 对怪物减伤），
物品图鉴的通用字段装不下。

掉落池里共 16 件（3 套超弦装甲 × 5 品质档 + 适应性 Q1），全部可搜刮。

字段：
  id / icon / name / desc / quality / value / price / sortId /
  sizeW / sizeH / weight / stackMax / searchTime / tradable / npcBuy /
  typeName3  三级分类名（「防具」）
  armor      { armor, health, survive, speed, pveDefense }
  loot       { rate, best, containers }  掉落反查（与物品图鉴同一套口径）
"""

import re

from utils.common import load_json_file, save_and_diff_data
from modules_sec.generate_sec_items import _build_loot_index, _icon_id

TABLE_NAME = "SECArmor"
ARMOR_TYPE = 814
VALUE_FALLBACK_MULT = 2.5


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


def export_sec_armor_data():
    print("开始处理 SEC 防具数据喵...")

    items = _rows("SECItem")
    armor_rows = _rows("SECArmor")
    trade_map = {_int(k): v for k, v in _rows("SECTradingPlatform").items()}
    type_map = {_int(v.get("Id")): _text(v.get("DescLong")) for v in _rows("SECItemType").values()}
    loot_index = _build_loot_index()

    armor_by_item = {_int(v.get("ItemId")): v for v in armor_rows.values()}

    out = []
    for k, row in items.items():
        if _int(row.get("ItemType")) != ARMOR_TYPE:
            continue
        item_id = _int(row.get("ItemId"))
        armor = armor_by_item.get(item_id, {})

        sell_price = _int(row.get("PriceSell"))
        trade = trade_map.get(item_id)
        if trade and _int(trade.get("ReferencePrice")):
            value = _int(trade.get("ReferencePrice"))
        else:
            value = int(round(sell_price * VALUE_FALLBACK_MULT))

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
        }

        entry["armor"] = {
            "armor": _num(armor.get("ArmorGrowth")),
            "health": _num(armor.get("HealthGrowth")),
            "survive": _num(armor.get("SurviveGrowth")),
            "speed": _num(armor.get("SpeedGrowth")),
            "pveDefense": _num(armor.get("PveDamagedefenseValue")),
        }

        loot = loot_index.get(item_id)
        if loot:
            entry["loot"] = loot

        out.append(entry)

    # 游戏内展示序：SortId → ItemId
    out.sort(key=lambda e: (e["sortId"], e["id"]))

    save_and_diff_data(TABLE_NAME, out, base_dir="data_sec")
    print(f"SEC 防具数据处理完成喵！共 {len(out)} 条。")
    return out


if __name__ == "__main__":
    export_sec_armor_data()
