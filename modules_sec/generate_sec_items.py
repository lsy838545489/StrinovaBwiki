# modules_sec/generate_sec_items.py
"""
PaperMan（搜打撤 / SEC）模式 · 物品图鉴数据导出

数据源：GameSourceDataCN_TYF/PaperMan/CSV/SEC*.json
输出：GameOrganizeData/data/SECItem.json + SECItem.lua（+ 增量 SECItem_Added.lua）

与主游戏的道具表（generate_items.py → Item）互相独立：
- 主游戏用 utils.common.id_to_Quality_name，本模式必须用 SECItemQualityRes，两者编号不一致。
- 品质名/品质色/图标统一交给 wiki 模块按 quality 与 id 自行处理，本脚本不导出。

导出的键（v1 仅搜刮物范围，以 4030001 基础护甲充能球为例）：

  id            物品 ID，SECItem.ItemId
  name          物品名称，SECItem.ItemName
  desc          物品描述，SECItem.ItemDesc（换行已转 <br>）
  quality       品质档位数字 1~8，名称/颜色由 wiki 模块映射，见下表
  value         物品价值 = SECTradingPlatform.ReferencePrice（交易行参考价）
  price         系统出售价 = SECItem.PriceSell（通常为 value 的 40%，收藏品例外）

  type          一级分类 ID（SECItem.ItemType），如 806
  typeName      一级分类名，如「消耗品」
  type3         三级分类 ID（SECItem.ItemTypeid3tier），如 8061010
  typeName3     三级分类名，如「标准医疗用品」
  sortId        游戏内排序号，**不是唯一键**：同一分类/档位共用一个值（173 条只有 40 个
                不同取值；材料 135 条只落在 315 与 388 两个值上）。范围 39~388，
                越小越靠前；模块按 (sortId, id) 稳定排序，本文件自身按 id 输出

  sizeW         背包占格宽（ItemWidthDimension）
  sizeH         背包占格高（ItemLengthDimension）
  weight        重量（UnitWeight，数值疑似「克」，步枪 4000 / 医疗 100）
  stackable     是否可堆叠（IfStack）
  stackMax      堆叠上限（WarehouseStackLimit）
  packNum       单组数量（NumPack）——158/159 与 stackMax 相同，基本冗余，可考虑砍掉

  searchTime    搜刮耗时（SearchTime，四档 170/270/300/400，实际约 1.7~4.0 秒）

  npcBuy        物资中心在售（IfBuyFromNpc，游戏内官方商店 ST_SECShop.SupplyDepot）——本范围仅 16 件消耗品
  tradable      可上交易行（IfTrade）

  slots         可装备到的槽位名（由 SECSlot.EquipType 反推，如「医疗道具」）
  recycle       交易行是否回收（SECTradingPlatform.IsRecycle）
  shopPrice     物资中心售价（SECShopItem.OfficialPrice）
  sources       获取来源文案（SECItemSource 字典，{title, desc}）
  usages        用途文案（SECItemUsage 字典，{title, desc}）
  tags          材料标签（SECItemTag，如 弦质/能量/科技/贵重）

  loot          搜刮产出（仅普通难度地图）：
                  rate        单次抽取权重占比（NormalWeight / 该容器权重合计）
                  best        占比最高的容器名
                  containers  能产出该物品的容器数（普通难度 46 个；分布表 47 行，
                              其中 20205「隧魔」引用的组不存在，已跳过）
  consumable    消耗品数值（仅消耗品）：castTime 使用时长(ms) / armorAdd 回甲 / hpAdd 回血 / medType 类型

品质档位（SECItemQualityRes，注意与主游戏编号不同）：
  1 优秀 / 2 精致 / 3 卓越 / 4 完美 / 5 臻藏 / 6 传说
  8 在该表无条目（SortId 序列 1/2/3/4/缺5/6/7），价格位于「完美」与「臻藏」之间

已刻意不导出的字段（在当前「仅搜刮物」范围内取值恒定，无信息量）：
  sellable(IfSell 恒 1) / bound(IfMustBound 恒 0) / durable(IfDurability 恒 false) /
  durability(Durability 恒 0) / nameShort(ItemNameShort，交由 wiki 决定是否展示简称)。
  若把 SCOPE_LOOT_ONLY 改为 False 纳入武器，durable / durability 需加回。
"""
import re

from utils.common import load_json_file, save_and_diff_data, filter_deprecated_rows
from modules_sec.generate_sec_monsters import _flatten_rids

TABLE_NAME = "SECItem"

# ── 物品价值取自 SECTradingPlatform.ReferencePrice（交易行参考价）──
# 实测 155/159 条有该行；余下 4 件消耗品（基础护甲充能球 / 标准护甲充能球 /
# 弦-5针剂 / 弦-25针剂）没有交易行数据，按「参考价 = 售价 × 2.5」的规律回算。
# 该比值在 150/155 条上精确成立；收藏品是 1.5（火力大喵等 4 件），不适用此回算。
# 若不想回算，设为 1.0 即直接用系统售价。
VALUE_FALLBACK_MULT = 2.5

# ── SECWeapon.DefaultProperty 的键 → 中文名（顺序即游戏内展示顺序）
#    仅在 SCOPE_LOOT_ONLY = False（含装备全量）时用到
WEAPON_PROP_NAME = {
    "Damage": "伤害",
    "MonsterDamage": "对怪物伤害",
    "AttackSpeed": "射速",
    "AmmoSpeed": "弹速",
    "Scattering": "散布",
    "GunRecoil": "后坐力",
    "HandlingSpeed": "操控速度",
    "2DDamageMagnification": "弦化伤害倍率",
    "GunShotsDistanceTraveled": "有效射程",
}

# ── 搜刮产出：是否反查「该物品能从哪些容器搜到、最高权重占比」
INCLUDE_LOOT = True
# 各容器共用同一候选池（502 件），差异体现在权重上，所以给的是「单次抽取的权重占比」
LOOT_DIFFICULTY_TABLE = "SECLootBoxDistribution_SEC01Normal"


# ── 导出范围 ─────────────────────────────────────────────────────────
# True  = v1 图鉴范围：只导出「局内能搜刮到」的物品，
#         武器 / 配件 / 护甲 / 背包 等装备类先不做（它们需要各自独立的数值表）
# False = 导出 SECItem 全量 734 条（含装备，并带 weapon/armor/consumable/bag 子对象）
SCOPE_LOOT_ONLY = True

# SCOPE_LOOT_ONLY 生效时跳过的物品一级类型（按 SECItemType 一级 ID）
EXCLUDE_TYPES = {
    803,  # 枪械
    809,  # 近战武器
    814,  # 防具
    808,  # 战术道具
    811,  # 钥匙卡包
    812,  # 安全箱
    816,  # 装配物组件（即枪械配件：枪口/枪管/瞄具/握把/枪托/弹匣/枪栓/导轨/增幅器）
    821,  # 可提取物
    822,  # 角色养成相关
    823,  # 卡核相关-卡
    825,  # 卡核相关-核
    817,  # 通货
    824,  # 家装相关
}


# ======================= 基础工具 =======================
def _icon_id(row, item_id):
    """图标文件编号：wiki 的图标文件名用贴图编号，不一定等于 ItemId。

    实测 291 条里只有 3 条不同（阵列礼盒Ⅰ/Ⅱ/Ⅲ 的 ItemId 是 4103001~4103003，
    但三张共用 4103303 的贴图）。取 ItemIconMainPath 里的 SCItem_<数字>，
    取不到就退回 ItemId。
    """
    p = row.get("ItemIconMainPath") or {}
    path = p.get("AssetPathName") if isinstance(p, dict) else p
    m = re.search(r"SCItem_(\d+)\.", str(path or ""))
    return int(m.group(1)) if m else item_id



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
    """保留小数（武器数值有 21.6 这类）"""
    try:
        f = float(v)
        return int(f) if f == int(f) else f
    except (TypeError, ValueError):
        return default


# ======================= 字典与索引 =======================
def _build_loot_index():
    """反向索引：ItemId → (最高权重占比, 容器名, 能出该物品的容器数)

    链路：LootBoxDistribution(ContainerId→Groupid) → ItemGroup(Items=RefreshId)
          → ItemRefreshRule(RefreshId→ItemId + 权重)
    注意 ItemGroup.Items 里装的是 RefreshId，不是 ItemId。
    """
    if not INCLUDE_LOOT:
        return {}

    distribution = _rows(LOOT_DIFFICULTY_TABLE)
    groups = _rows("SECItemGroup")
    box_names = {
        _int(k): _text(v.get("ContainerName"))
        for k, v in _rows("SECLootBox").items()
    }
    if not distribution or not groups:
        return {}

    # RefreshId → {ItemId: 权重(普通难度)}
    pool = {}
    for row in _rows("SECItemRefreshRule").values():
        rid = _int(row.get("RefreshId"))
        item_id = _int(row.get("ItemId"))
        if not rid or not item_id:
            continue
        bucket = pool.setdefault(rid, {})
        bucket[item_id] = bucket.get(item_id, 0) + _int(row.get("NormalWeight"))

    best = {}    # ItemId -> [rate, container_name]
    hit_cnt = {}  # ItemId -> 容器数

    for cid, dist_row in distribution.items():
        group = groups.get(str(dist_row.get("Groupid")))
        if not group:
            continue

        weights = {}
        # 展开逻辑与掉落/图鉴共用同一份实现（generate_sec_monsters._flatten_rids）：
        # 早先这里手写「只展开一层」，若将来出现两层嵌套，本文件的 loot 会与
        # 表页 / 反向索引的池权重和分叉。
        for ref in _flatten_rids(group.get("Items", [])):
            for iid, w in pool.get(ref, {}).items():
                weights[iid] = weights.get(iid, 0) + w

        total = sum(weights.values())
        if not total:
            continue

        name = box_names.get(_int(cid), str(cid))
        for iid, w in weights.items():
            if not w:
                continue
            hit_cnt[iid] = hit_cnt.get(iid, 0) + 1
            # 比较用未取整的比例：先 round 会让 1e-6 以内的并列按容器 ID 顺序定胜负，
            # 出现「概率最高」显示成另一个容器（数值差 1e-9 级）的偏差
            rate = w / total
            if iid not in best or rate > best[iid][0]:
                best[iid] = [rate, name]

    return {
        # 不取整：显示层（模块 %.2f/%.3f、Widget toFixed(3)）负责格式化，
        # 存储保留原始比例，避免 <0.0005% 被抹成 0 后无法与其它页面核对。
        iid: {"rate": best[iid][0], "best": best[iid][1], "containers": hit_cnt[iid]}
        for iid in best
    }


def _build_slot_map():
    """ItemType → 可装备到的槽位名列表

    SECSlot.EquipType 是「这个槽位接受哪些物品类型」，
    ContType=3 是仓库、Module=0 是商店，都不算装备位。
    """
    slot_map = {}
    for row in _rows("SECSlot").values():
        if _int(row.get("ContType")) == 3 or _int(row.get("Module")) == 0:
            continue
        name = _text(row.get("SlotText"))
        for item_type in row.get("EquipType", []):
            slot_map.setdefault(_int(item_type), [])
            if name and name not in slot_map[_int(item_type)]:
                slot_map[_int(item_type)].append(name)
    return slot_map


# ======================= 主流程 =======================
def export_sec_items_data():
    print("开始处理 SEC（搜打撤）模式物品数据喵...")

    item_rows = _rows(TABLE_NAME)
    if not item_rows:
        print("未找到 SECItem 数据，已跳过喵。")
        return

    # 分类字典：Id → {名称, 层级}
    type_map = {}
    for row in _rows("SECItemType").values():
        type_map[_int(row.get("Id"))] = {
            "name": _text(row.get("DescLong")),
            "tier": _int(row.get("Typetier")),
        }

    tag_map = {_int(k): _text(v.get("Name")) for k, v in _rows("SECItemTag").items()}

    source_map = {
        _int(k): {"title": _text(v.get("Title")), "desc": _text(v.get("Content"))}
        for k, v in _rows("SECItemSource").items()
    }
    usage_map = {
        _int(k): {"title": _text(v.get("UsageTitle")), "desc": _text(v.get("Content"))}
        for k, v in _rows("SECItemUsage").items()
    }

    weapon_map = _rows("SECWeapon")
    armor_map = _rows("SECArmor")
    consumable_map = _rows("SECConsumables")
    bag_map = _rows("SECBag")
    trade_map = {_int(k): v for k, v in _rows("SECTradingPlatform").items()}
    shop_map = {_int(k): v for k, v in _rows("SECShopItem").items()}

    loot_index = _build_loot_index()
    slot_map = _build_slot_map()
    output_data = []
    skipped_id = 0

    for row in item_rows.values():
        item_id = _int(row.get("ItemId"))
        if not item_id:
            continue

        type_id = _int(row.get("ItemType"))
        loot = loot_index.get(item_id)

        # 范围过滤：v1 只收敛「能搜刮到的非装备物品」
        if SCOPE_LOOT_ONLY and (type_id in EXCLUDE_TYPES or not loot):
            skipped_id += 1
            continue

        quality = _int(row.get("Quality"))
        type3_id = _int(row.get("ItemTypeid3tier"))

        # 背包占格：宽 × 长
        w = _int(row.get("ItemWidthDimension"))
        h = _int(row.get("ItemLengthDimension"))

        # 物品价值：交易行参考价，无交易行行时按售价回算
        sell_price = _int(row.get("PriceSell"))
        trade = trade_map.get(item_id)
        if trade and _int(trade.get("ReferencePrice")):
            value = _int(trade.get("ReferencePrice"))
        else:
            value = int(round(sell_price * VALUE_FALLBACK_MULT))

        entry = {
            "id": item_id,
            # 图标文件编号：通常等于 id，少数共用贴图（阵列礼盒 4103001~3 → 4103303）
            "icon": _icon_id(row, item_id),
            "name": _text(row.get("ItemName")),
            "desc": _text(row.get("ItemDesc")).replace("\n", "<br>").strip(),

            # 稀有度：只给数字，名称/颜色由 wiki 模块映射
            "quality": quality,

            # 价值：value 为交易行参考价（图鉴展示用），price 为系统出售价
            "value": value,
            "price": sell_price,

            # 分类
            "type": type_id,
            "typeName": type_map.get(type_id, {}).get("name", ""),
            "type3": type3_id,
            "typeName3": type_map.get(type3_id, {}).get("name", ""),
            "sortId": _int(row.get("SortId")),

            # 物理属性
            "sizeW": w,
            "sizeH": h,
            "weight": _int(row.get("UnitWeight")),
            "stackable": bool(row.get("IfStack")),
            "stackMax": _int(row.get("WarehouseStackLimit")),
            "packNum": _int(row.get("NumPack")),

            # 搜刮
            "searchTime": _int(row.get("SearchTime")),

            # 流通
            "npcBuy": bool(row.get("IfBuyFromNpc")),
            "tradable": bool(row.get("IfTrade")),
        }

        # 标签
        tags = [tag_map[t] for t in row.get("ItemTag", []) if t in tag_map]
        if tags:
            entry["tags"] = tags

        # 可装备到的槽位（护甲 / 主武器1 / 子弹槽位 …）
        slots = slot_map.get(type_id)
        if slots:
            entry["slots"] = slots

        # 交易属性 / 物资中心售价 / 维修成本
        if trade:
            entry["recycle"] = bool(trade.get("IsRecycle"))
        shop = shop_map.get(item_id)
        if shop and _int(shop.get("OfficialPrice")):
            entry["shopPrice"] = _int(shop.get("OfficialPrice"))

        repairs = row.get("RepairCost") or []
        if repairs:
            entry["repairCost"] = sum(_int(r.get("Num")) for r in repairs)

        buy_limit = _int(row.get("LimitNum"))
        if buy_limit:
            entry["buyLimit"] = buy_limit

        # 来源 / 用途文案
        sources = [
            source_map[s] for s in row.get("ItemSource", []) if s in source_map
        ]
        if sources:
            entry["sources"] = sources
        usages = [usage_map[u] for u in row.get("ItemUsage", []) if u in usage_map]
        if usages:
            entry["usages"] = usages

        # 搜刮产出（仅普通难度地图）
        if loot:
            entry["loot"] = loot

        # 类型专属数值
        key = str(item_id)
        weapon = weapon_map.get(key)
        if weapon:
            props = []
            for node in weapon.get("DefaultProperty", []):
                parts = _text(node).split("|")
                if len(parts) < 2:
                    continue
                prop_key = parts[0]
                props.append({
                    "key": prop_key,
                    "name": WEAPON_PROP_NAME.get(prop_key, prop_key),
                    "value": _num(parts[1]),
                    "max": _num(parts[2]) if len(parts) > 2 else 0,
                })
            entry["weapon"] = {
                "weaponType": _int(weapon.get("WeaponType")),
                "ammoType": _int(weapon.get("AmmoType")),
                "ammoName": type_map.get(_int(weapon.get("AmmoType")), {}).get("name", ""),
                "ammoNum": _int(weapon.get("AmmoNum")),
                "enemyDiff": _int(weapon.get("EnemyDifficultyGradient")),
                "props": props,
            }
        elif type_id == 803:
            # SECWeapon 里没有这条枪械的数值行（如「伏闪」6 档全缺），
            # 仍保留武器线 ID，方便图鉴按枪械线聚合各品质
            entry["weapon"] = {"weaponType": _int(row.get("TypeEffect")), "props": []}

        armor = armor_map.get(key)
        if armor:
            entry["armor"] = {
                "armor": _int(armor.get("ArmorGrowth")),
                "health": _int(armor.get("HealthGrowth")),
                "pveDefense": _num(armor.get("PveDamagedefenseValue")),
                "survive": _int(armor.get("SurviveGrowth")),
                "speed": _int(armor.get("SpeedGrowth")),
            }

        consumable = consumable_map.get(key)
        if consumable:
            entry["consumable"] = {
                "castTime": _int(consumable.get("TimeBeforeCast")),
                "armorAdd": _int(consumable.get("ArmorAdd")),
                "hpAdd": _int(consumable.get("HpAdd")),
                "medType": _int(consumable.get("MedType")),
            }

        bag = bag_map.get(key)
        if bag:
            fmt = (bag.get("BagFormat") or [{}])[0]
            entry["bag"] = {
                "gridW": _int(fmt.get("X")),
                "gridH": _int(fmt.get("Y")),
            }

        output_data.append(entry)

    # 剔除名称含「废弃」的条目（游戏内已不可用，不进 wiki）
    output_data, skipped_deprecated = filter_deprecated_rows(output_data)
    if skipped_deprecated:
        print(f"（已跳过 {len(skipped_deprecated)} 条废弃条目）")

    output_data.sort(key=lambda e: e["id"])

    if SCOPE_LOOT_ONLY:
        print(f"（范围：仅搜刮物，已跳过 {skipped_id} 条装备/无掉落物品）")

    added_data = save_and_diff_data(TABLE_NAME, output_data, base_dir="data_sec")
    print(f"SEC 物品数据处理完成喵！共 {len(output_data)} 条。")
    return added_data
