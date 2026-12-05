# -*- coding: utf-8 -*-
"""modules_sec/generate_sec_weapon_template.py

PaperMan（搜打撤 / SEC）模式 · 枪械页「弦溯战线武器」模板参数生成

数据源：GameSourceDataCN_TYF/PaperMan/CSV/ 下的
        SECItem / SECWeapon / SECItemType / SECTradingPlatform
输出：
    GameOrganizeData/data/SECWeapon_template.json   结构化参数（每把武器一条）
    GameOrganizeData/data/SECWeapon_wikitext.txt    可直接粘贴的模板调用块

生成口径：
  · 同一把枪的 6 个品质档归并为一条，伤害按
    优秀(Q1) → 精致(Q2) → 卓越(Q3) → 完美(Q4) → 臻藏(Q8) → 传说(Q5) 填入；
  · 弹匣、耐久消耗、基础属性、重量在同一武器线内各档相同，取代表档；
  · 槽位与配件取该武器线的最大可装配件集（Q1 比 Q2 及以上少一个增幅器槽）；
  · 配件只统计 SubAttachtype 的 81610xx 分类，80410（枪械弹药）不计入；
  · 经济数值（价值 / 售价）按 ECON_QUALITY 取档，默认优秀档（Q1）；
    交易行参考价缺失时按系统售价 × VALUE_FALLBACK_MULT 估算；
  · 散射 / 后坐力 / 操控的细分手感参数当前模板不渲染，故不输出。

用法：
    python modules_sec/generate_sec_weapon_template.py
"""

import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CSV = os.path.join(ROOT, "GameSourceDataCN_TYF", "PaperMan", "CSV")
OUT_DIR = os.path.join(ROOT, "GameOrganizeData", "data_sec")
JSON_DIR = os.path.join(OUT_DIR, "json")
TXT_DIR = os.path.join(OUT_DIR, "txt")

TABLE_NAME = "SECWeapon"
WEAPON_TYPE = 803
VALUE_FALLBACK_MULT = 2.5
ECON_QUALITY = 1  # 经济数值取优秀档（Q1），需要时可改为 5（传说）等
DATA_VERSION = "2026-12-03（体验服）"

# 模板渲染顺序：按游戏 sortId，臻藏(Q8) 在传说(Q5) 之前
QUALITY_ORDER = ((1, "优秀"), (2, "精致"), (3, "卓越"),
                 (4, "完美"), (8, "臻藏"), (5, "传说"))
QUALITY_INDEX = {q: i for i, (q, _) in enumerate(QUALITY_ORDER)}

# 可装配件：SubAttachtype 里的 81610xx 分类；80410（枪械弹药）不算配件槽
ATTACH_PREFIX = "81610"
ATTACH_ORDER = ("枪口", "枪管", "瞄具", "枪栓", "枪械增幅器",
                "导轨", "握把", "弹匣", "枪托")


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


def as_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def fmt_num(v, default=""):
    """数值转 wikitext：整数去掉 .0，小数最多保留两位"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if f == int(f):
        return str(int(f))
    return ("%.2f" % f).rstrip("0").rstrip(".")


def parse_props(nodes):
    """DefaultProperty → {键: 数值}，原始串形如 'Damage|21.6|100'"""
    out = {}
    for node in nodes or []:
        s = loc(node)
        parts = str(s).split("|")
        if len(parts) < 2:
            continue
        try:
            out[parts[0]] = float(parts[1])
        except ValueError:
            continue
    return out


def line_id(item_id):
    """武器线基础 id：把品质位（第 4 位）清零，4002001 → 4000001"""
    return item_id - ((item_id // 1000) % 10) * 1000


def wt(value):
    """wikitext 参数值转义：竖线、等号、换行都不能裸出现"""
    s = "" if value is None else str(value)
    s = s.replace("|", "{{!}}")
    s = s.replace("=", "{{=}}")
    s = s.replace("\n", "<br>")
    return s.strip()


def attachment_names(weapon, type_names):
    """SubAttachtype → 配件名（按游戏 UI 的固定顺序，过滤枪械弹药）"""
    ids = [as_int(x) for x in (weapon.get("SubAttachtype") or [])
           if str(x).startswith(ATTACH_PREFIX)]
    names = [type_names.get(i, "") for i in ids]
    ordered = [n for n in ATTACH_ORDER if n in names]
    ordered += sorted(n for n in names if n and n not in ATTACH_ORDER)
    return ordered


def build_weapon_params(rep_item, rep_weapon, by_quality, type_names):
    """单把武器 → [(参数名, 参数值), …]"""
    props = parse_props(rep_weapon.get("DefaultProperty"))
    best_weapon = max((w for _iid, w in by_quality.values()),
                      key=lambda w: len(attachment_names(w, type_names)))
    attachments = attachment_names(best_weapon, type_names)
    params = [
        ("弹种", loc(rep_weapon.get("AmmoType_name"))),
        ("弹匣", fmt_num(rep_weapon.get("AmmoNum"))),
        ("槽位", len(attachments)),
        ("配件", "、".join(attachments)),
        ("耐久消耗", fmt_num(rep_weapon.get("CostDurability"))),
        ("射速", fmt_num(props.get("AttackSpeed"))),
        ("枪口初速", fmt_num(props.get("AmmoSpeed"))),
        ("散射控制", fmt_num(props.get("Scattering"))),
        ("后坐力控制", fmt_num(props.get("GunRecoil"))),
        ("操控速度", fmt_num(props.get("HandlingSpeed"))),
        ("弦化伤害倍率", fmt_num(props.get("2DDamageMagnification"))),
        ("枪声传播距离", fmt_num(props.get("GunShotsDistanceTraveled"))),
    ]

    for quality, name in QUALITY_ORDER:
        weapon = by_quality[quality][1]
        damage = parse_props(weapon.get("DefaultProperty")).get("Damage")
        params.append(("伤害" + name, fmt_num(damage, "0")))

    price = as_int(rep_item.get("PriceSell"))
    trade = rep_item.get("_trade") or {}
    value = as_int(trade.get("ReferencePrice"))
    if not value:
        value = int(round(price * VALUE_FALLBACK_MULT))

    params.extend([
        ("价值", fmt_num(value)),
        ("售价", fmt_num(price)),
        ("重量", fmt_num(rep_item.get("UnitWeight"))),
        ("数据版本", DATA_VERSION),
    ])
    return params


def render_block(name, params):
    lines = ["{{弦溯战线武器"]
    lines.extend("|%s=%s" % (key, wt(val)) for key, val in params)
    lines.append("}}")
    return "\n".join(lines)


def main():
    items = {}
    for row in load("SECItem").values():
        if as_int(row.get("ItemType")) == WEAPON_TYPE:
            items[as_int(row.get("ItemId"))] = row
    weapons = {as_int(v.get("ItemId")): v for v in load(TABLE_NAME).values()}
    type_names = {as_int(v.get("Id")): loc(v.get("DescLong"))
                  for v in load("SECItemType").values()}
    trade_map = {as_int(k): v for k, v in load("SECTradingPlatform").items()}

    # 按武器线归并
    lines = {}
    for item_id, weapon in weapons.items():
        if item_id not in items:
            continue
        lines.setdefault(line_id(item_id), []).append((item_id, weapon))

    records = []
    skipped = []
    for line, rows in lines.items():
        by_quality = {as_int(w.get("Quality")): (iid, w) for iid, w in rows}
        missing = [name for q, name in QUALITY_ORDER if q not in by_quality]
        if missing:
            skipped.append((line, missing))
            continue

        rep_id, rep_weapon = by_quality.get(ECON_QUALITY) or rows[0]
        rep_item = dict(items[rep_id])
        rep_item["_trade"] = trade_map.get(rep_id, {})
        rep_weapon = dict(rep_weapon)
        rep_weapon["AmmoType_name"] = type_names.get(
            as_int(rep_weapon.get("AmmoType")), "")

        params = build_weapon_params(rep_item, rep_weapon, by_quality, type_names)
        name = loc(rep_item.get("ItemName"))
        block = render_block(name, params)

        records.append({
            "line": line,
            "name": name,
            "type": loc(rep_weapon.get("WeaponTips")),
            "prototype": loc(rep_weapon.get("WeaponString")),
            "params": dict(params),
            "wikitext": block,
            "sortKey": (as_int(rep_item.get("ItemTypeid3tier")),
                        as_int(rep_item.get("SortId"))),
        })

    records.sort(key=lambda r: r["sortKey"])
    for record in records:
        record.pop("sortKey", None)

    if skipped:
        for line, missing in skipped:
            print("⚠️ 跳过武器线 %d：缺少 %s" % (line, "、".join(missing)))

    os.makedirs(JSON_DIR, exist_ok=True)
    os.makedirs(TXT_DIR, exist_ok=True)
    json_path = os.path.join(JSON_DIR, "SECWeapon_template.json")
    txt_path = os.path.join(TXT_DIR, "SECWeapon_wikitext.txt")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({
            "source": "GameSourceDataCN_TYF/PaperMan/CSV",
            "dataVersion": DATA_VERSION,
            "econQuality": ECON_QUALITY,
            "weapons": records,
        }, f, ensure_ascii=False, indent=2)

    # 产物是直接粘进页面的模板调用块，页内不写任何 HTML 注释
    # （出处、数据口径、生成逻辑都写在本脚本与说明文档里）。
    with open(txt_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join(r["wikitext"] for r in records))
        f.write("\n")

    # 自检：每个块花括号配平、参数行数与参数表一致
    errors = []
    for r in records:
        block = r["wikitext"]
        if block.count("{{") != block.count("}}"):
            errors.append("%s 花括号不配平" % r["name"])
        if block.count("\n|") != len(r["params"]):
            errors.append("%s 参数行数不匹配" % r["name"])
    for error in errors:
        print("❌", error)

    print("SEC 枪械模板参数生成完成：%d 把武器 → %s / %s"
          % (len(records), json_path, txt_path))
    return records


if __name__ == "__main__":
    main()
