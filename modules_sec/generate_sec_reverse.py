# modules_sec/generate_sec_reverse.py
"""PaperMan（搜打撤 / SEC）模式 · 掉落反向查询数据导出

线上消费方：Widget:掉落反向查询
    MediaWiki:弦溯战线掉落反向-0.json … -7.json   分片数据（物品名 → 掉落源列表）
    MediaWiki:弦溯战线掉落反向索引.json           分片索引 + 品级

分片口径：物品名首字码点 ord(name[0]) % 8 → 分片号，前端据此按需拉取单片。
单文件整体上传会被 MediaWiki 的 JSON 页 pretty-print 膨胀到数 MB，
浏览器一次解析容易超时，所以固定 8 片、每片 200~350KB。

为什么不在这里重算掉落链路：容器 / Boss 阶段 / 晶源体三套掉落源的取数口径
与「掉落图鉴」页完全同源，全部复用 generate_sec_monsters 的 build_* 函数，
这里只负责把 build_reverse_index 的结果排版成线上页面能直接用的 JSON。
两边口径一旦分叉，反查出来的概率就会和卡片上写的对不上。

落盘格式：indent=4 + LF，末尾不带换行，与线上现有页面逐字一致，
推送时只有真实数据变化才会产生 diff。**不要写 CRLF**：MediaWiki 保存时会把
CRLF 规范成 LF，本地保留 CRLF 会让每页多出「行数」个字节的假差异。
"""

import json
import os

from modules_sec.generate_sec_monsters import (
    JSON_DIR,
    RARITY_META,
    build_boss_cards,
    build_boss_stages,
    build_container_rows,
    build_monster_cards,
    build_reverse_index,
)

SHARD_COUNT = 8
PAGE_PREFIX = "弦溯战线掉落反向"
PAGE_INDEX = PAGE_PREFIX + "索引.json"
FULL_JSON = "SECMonsters_reverse.json"


def shard_page_name(i):
    """分片页名：MediaWiki:弦溯战线掉落反向-<i>.json"""
    return "%s-%d.json" % (PAGE_PREFIX, i)


def _dump(obj):
    """落盘排版：缩进 4 空格 + LF 换行。

    **不要用 CRLF**：MediaWiki 保存时会把 CRLF 规范成 LF，本地若保留 CRLF，
    每页在字节比对里永远「不一致」，每次演练都会误报全量待推、推送时也会
    产生无意义的 revision。实测线上分片一律是 LF。
    """
    return json.dumps(obj, ensure_ascii=False, indent=4)


def split_reverse(reverse, n=SHARD_COUNT):
    """把反向索引按首字码点均分成 n 片，同时产出索引与稀有度表。

    返回 (shards, index_page)：
      shards[i]     = {物品名: [掉落源条目]}
      index_page    = {"n": n, "index": {物品名: 片号}, "r": {物品名: 稀有度}}
    稀有度用游戏内名称（优秀/精致/卓越/完美/臻藏/传说）：单值表示全表同稀有度，
    [低, 高] 表示该名有多个稀有度档。不要改成品质编号——装备与物资两套编号在
    Q5 上含义相反（装备 5=传说、物资 5=臻藏），前端无法只凭数字还原名称。
    """
    shards = [{} for _ in range(n)]
    index, rars = {}, {}
    for nm, entries in reverse.items():
        if not nm:
            continue
        k = ord(nm[0]) % n
        shards[k][nm] = entries
        index[nm] = k
        rs = sorted({e["r"] for e in entries if e.get("r")},
                    key=lambda x: RARITY_META[x][0] if x in RARITY_META else 0)
        if rs:
            rars[nm] = rs[0] if len(rs) == 1 else [rs[0], rs[-1]]
    return shards, {"n": n, "index": index, "r": rars}


def build_sec_reverse_pages():
    """生成全部页面内容（不落盘），返回 {页面名: 文本} 与统计信息。"""
    cards = build_monster_cards()
    boss_cards = build_boss_cards()
    stages = build_boss_stages()
    rows = build_container_rows()
    reverse = build_reverse_index(cards, boss_cards, stages, rows)

    shards, index_page = split_reverse(reverse)
    pages = {shard_page_name(i): _dump(sh) for i, sh in enumerate(shards)}
    pages[PAGE_INDEX] = _dump(index_page)

    rates = [e["rate"] for v in reverse.values() for e in v]
    added = sum(len(v) for v in reverse.values())
    stats = {
        "items": len(reverse),
        "entries": added,
        "shards": len(shards),
        "shard_sizes": [len(sh) for sh in shards],
        "zero_entries": sum(1 for r in rates if r == 0),
        "all_zero_items": sum(1 for v in reverse.values() if all(e["rate"] == 0 for e in v)),
        "min_rate": min(rates) if rates else 0.0,
        "ties": sum(1 for v in reverse.values() if len({e["rate"] for e in v}) < len(v)),
        "containers": len(rows),
        "boss_stages": len(stages),
        "monsters": len(cards),
        "reverse": reverse,
    }
    return pages, stats


def export_sec_reverse_data(out_dir=None):
    """导出线上页面用的分片 JSON + 索引，并额外留一份完整 JSON 便于排查。"""
    out_dir = out_dir or JSON_DIR
    os.makedirs(out_dir, exist_ok=True)

    print("开始处理 SEC 掉落反向查询数据喵...")
    pages, stats = build_sec_reverse_pages()

    for name, text in pages.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)

    with open(os.path.join(out_dir, FULL_JSON), "w", encoding="utf-8") as f:
        json.dump(stats["reverse"], f, ensure_ascii=False, separators=(",", ":"))

    print("晶源体 %d 只 / Boss 阶段 %d 条 / 容器 %d 个 → 物品 %d 个 / 条目 %d 条"
          % (stats["monsters"], stats["boss_stages"], stats["containers"],
             stats["items"], stats["entries"]))
    print("分片 %d 片，每片物品数 %s" % (stats["shards"], stats["shard_sizes"]))
    print("抽中率最低 %.4f%%｜0%% 条目 %d｜全 0%% 物品 %d｜取整后仍并列的物品 %d"
          % (stats["min_rate"], stats["zero_entries"],
             stats["all_zero_items"], stats["ties"]))
    print("输出目录：%s" % out_dir)
    for name in list(pages):
        print("  · %s" % name)
    print("  · %s（完整索引，仅本地排查用）" % FULL_JSON)
    print("SEC 掉落反向查询数据处理完成喵！")
    return stats


if __name__ == "__main__":
    export_sec_reverse_data()
