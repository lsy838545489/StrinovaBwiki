# modules_sec/generate_sec_drops.py
"""PaperMan（搜打撤 / SEC）模式 · 三档难度掉落表 · 统一口径引擎

三档难度各用一套独立的组（组 id 首位 1 / 2 / 3），所以容器→池的链路必须一档一档走：

    基点  基点(Normal)  46 容器 / 302 件（按物品名；按 ItemId 去重为 367）
    升变  升变(Medium)  53 容器 / 355 件（+53；ItemId 488）
    危峰  危峰(Hard)    53 容器 / 356 件（+1；ItemId 522）

实测三档是严格套娃（基点 ⊆ 升变 ⊆ 危峰），因此这里把「上一档的并集」作为基准，
把本档新增的「物品名 + 品质」组合标出来：升变标「升变新增」，危峰标「危峰新增」。
基点不标。判定单位是品质档而不是 ItemId，见 item_quality_keys_of 的说明。

注意 `SECItemRefreshRule` 的 MidWeight / HighWeight 两列**并非全 0**（2026-12 实测各 2630 行非零），
但本链路只读 NormalWeight：难度差异完全体现在组上（组 id 首位 1/2/3），
列名与难度无关，只是组内权重。

每档产出（均落 GameOrganizeData/data/）：
    SECDrops_<key>.json           结构化数据（容器 + 池 + 抽中率 + 新增标记）
    SECDrops_<key>_掉落表.txt     wikitext，粘贴进对应页面
    <prefix>-0..7.json            反向索引分片（Widget 用）
    <prefix>索引.json             物品名 → 片号 + 品级
"""

import collections
import json
import os

from modules_sec import generate_sec_monsters as m
from modules_sec import sec_nav
from modules_sec.generate_sec_reverse import _dump, split_reverse

OUT_DIR = m.OUT_DIR
JSON_DIR = m.JSON_DIR
TXT_DIR = m.TXT_DIR

DIFFS = {
    "base": {
        "key": "base", "label": "基点", "table": "SECLootBoxDistribution_SEC01Normal",
        "page": sec_nav.table_page("基点"), "prefix": "弦溯战线掉落反向",
        "marker": None, "marker_label": "",
    },
    "rise": {
        "key": "rise", "label": "升变", "table": "SECLootBoxDistribution_SEC01Medium",
        "page": sec_nav.table_page("升变"), "prefix": "弦溯战线升变反向",
        "marker": "new", "marker_label": "升变新增",
    },
    "peak": {
        "key": "peak", "label": "危峰", "table": "SECLootBoxDistribution_SEC01Hard",
        "page": sec_nav.table_page("危峰"), "prefix": "弦溯战线危峰反向",
        "marker": "premium", "marker_label": "危峰新增",
    },
}
ORDER = ["base", "rise", "peak"]

PLACEHOLDER_HINTS = ("敬请期待",)

NAV = sec_nav.nav_text()


def _is_placeholder(name):
    return any(h in (name or "") for h in PLACEHOLDER_HINTS)


def _rarity(iid, q):
    """→ (名称, 排序值, 色阶)：与图鉴共用 generate_sec_monsters.rarity_of"""
    return m.rarity_of(iid, q)


def _fmt_rate(r):
    if r >= 0.01:
        return "%.2f%%" % r
    if r >= 0.0001:
        return "%.4f%%" % r
    return "&lt;0.0001%"


def load_map(table):
    """难度分布表：ContainerId → Groupid"""
    return {v["ContainerId"]: v["Groupid"] for v in m.load(table).values()}


def item_ids_of(table):
    """该难度全部容器池里的 ItemId（只算权重 > 0 的，权重 0 视作掉不出）"""
    ids = set()
    for gid in load_map(table).values():
        g = m.grp.get(str(gid))
        if not g:
            continue
        for rid in m._flatten_rids(g.get("Items") or []):
            for r in m.by_refresh.get(rid, []):
                if (r.get("NormalWeight") or 0) > 0 and r.get("ItemId"):
                    ids.add(r["ItemId"])
    return ids


def item_quality_keys_of(table):
    """该难度全部池里的 (物品名, 品质) 组合。

    「新增」的判定单位取「物品名 + 品质」而不是 ItemId：同一件物品在不同难度
    会以同名不同 ItemId 出现（「警探」Q1~Q5 各一个 id），按 ItemId 判会把
    「本档多出的品质档」误算成「新物品」—— 实测危峰 34 个标记里 33 个是这种。
    """
    keys = set()
    for iid in item_ids_of(table):
        nm = m.item_name.get(iid)
        if nm:
            keys.add((nm, m.item_q.get(iid)))
    return keys


def prev_quality_keys(key):
    """基准集：本档之前所有档的 (物品名, 品质) 并集（基点为空白）"""
    idx = ORDER.index(key)
    out = set()
    for k in ORDER[:idx]:
        out |= item_quality_keys_of(DIFFS[k]["table"])
    return out


def build_rows(key):
    """一档的全部容器行：池按权重降序，附抽中率与「相对上一档新增」标记"""
    cfg = DIFFS[key]
    cid2gid = load_map(cfg["table"])
    base = prev_quality_keys(key) if cfg["marker"] else set()
    rows = []
    for cid in sorted(cid2gid):
        g = m.grp.get(str(cid2gid[cid]))
        if g is None:
            # 分布表引用了 SECItemGroup 里不存在的组（基点 20205 隧魔即此例）：
            # 明确报警，不静默跳过，也不补造空组。
            m.note_missing_group(cid, cid2gid[cid])
            continue
        pooled = m.aggregate_pool(g.get("Items") or [])
        if not pooled:
            continue
        # 分母 = 可见物品的权重和。占位条目（【敬请期待】）游戏内抽不到，
        # aggregate_pool 已把它们剔掉，分母沿用同一口径，否则真实物品的概率会被压低。
        total = sum(w for _i, w, _a, _b in pooled) or 1
        items, qgroup, marked = [], collections.OrderedDict(), 0
        for iid, w, smin, smax in pooled:
            nm = m.item_name.get(iid, str(iid))
            if _is_placeholder(nm):
                continue
            q = m.item_q.get(iid)
            rate = w * 100.0 / total
            ex = 1 if (cfg["marker"] and (nm, q) not in base) else 0
            if ex:
                marked += 1
            item = {"id": iid, "name": nm, "q": q, "w": w,
                    "rate": rate, "stack": [smin, smax], "ex": ex}
            items.append(item)
            # 分组键是稀有度排序值（不是品质编号）：Q5 物资与 Q8 装备同为「臻藏」，
            # 必须合到同一行；只按编号分组会拆出两个同名「臻藏」行。
            _name, _rank, _color = m.rarity_of(iid, q)
            g = qgroup.setdefault(_rank, {"name": _name, "color": _color, "items": []})
            g["items"].append(item)
        rows.append({
            "cid": cid, "name": m.box_name.get(cid, str(cid)),
            "type": m.container_type(cid), "subcat": m.container_subcat(cid),
            "group": cid2gid[cid], "pieces": m.piece_dist(g),
            "items": items, "total": total, "qgroup": qgroup, "exclusive": marked,
        })
    return rows


def build_reverse(key, rows, stages, cards, base):
    """物品名 → [{src, type, q, rate, pool, ex}]

    三类掉落源与掉落图鉴页同源：容器（用本档容器行）、Boss 阶段（晶骸核心，
    按难度筛过）、晶源体（野怪卡片）。晶骸核心 20301-20306 在容器行里跳过，
    否则同一个概率会以「容器」「Boss阶段」两种身份各出现一遍。

    base 是 {(物品名, 品质)} 集合（见 prev_quality_keys），三处 ex 标记必须
    用同一口径，否则表页标题、表注、分片里 `ex` 的含义会打架。
    """
    cfg = DIFFS[key]
    inv = {}

    def add(name, src_type, src, iid, quality, rate):
        # 页面只显示游戏内稀有度名称（r）；q 留作兜底与排查
        rname, rrank, _color = m.rarity_of(iid, quality)
        inv.setdefault(name, []).append({
            "src": src, "type": src_type, "q": quality, "r": rname,
            "rate": rate, "pool": cfg["label"],
            "ex": 1 if (cfg["marker"] and (name, quality) not in base) else 0,
            "_raw": rate, "_rank": rrank,
        })

    for r in rows:
        if 20301 <= r["cid"] <= 20306:
            continue
        for it in r["items"]:
            add(it["name"], r["type"], r["name"], it["id"], it["q"], it["rate"])

    for s in stages:
        tag = ("·" + m.DIFF_DISPLAY[s["diff"]]) if s.get("diff") in m.DIFF_DISPLAY else ""
        src = "%s（阶段 %d%s）" % (s.get("containerName") or "晶骸核心",
                                   s["threshold"] // 10 + 1, tag)
        for iid, info in (s.get("weightMap") or {}).items():
            nm = m.item_name.get(iid)
            if not nm or _is_placeholder(nm):
                continue
            rate = info["w"] * 100.0 / info["total"] if info["total"] else 0.0
            add(nm, "Boss阶段", src, iid, m.item_q.get(iid), rate)

    for c in cards:
        for iid, info in (c.get("weightMap") or {}).items():
            nm = m.item_name.get(iid)
            if not nm or _is_placeholder(nm):
                continue
            rate = info["w"] * 100.0 / info["total"] if info["total"] else 0.0
            add(nm, "晶源体", c["name"], iid, m.item_q.get(iid), rate)

    for nm in inv:
        inv[nm].sort(key=lambda e: (-e["_raw"], -(e.get("_rank") or 0), e["src"]))
        for e in inv[nm]:
            e.pop("_raw", None)
            e.pop("_rank", None)
    return inv


def stats(key, rows, reverse):
    return {
        "containers": len(rows),
        "pool_entries": sum(len(r["items"]) for r in rows),
        "items": len(reverse),
        # 按 (物品名, 品质) 去重：同名跨多个品质各计一项，与表页清单和标题同口径
        "marked_items": len({(nm, e["q"]) for nm, es in reverse.items()
                             for e in es if e["ex"]}),
        "marked_entries": sum(1 for r in rows for it in r["items"] if it["ex"]),
    }


def _chips(items, cfg):
    out = []
    for it in items:
        cls = "sec-drop-chip sec-drop-chip--ex" if it["ex"] else "sec-drop-chip"
        out.append('<span class="%s" title="%s">%s</span>'
                   % (cls, _fmt_rate(it["rate"]), m.wt(it["name"])))
    return "".join(out)


def _pool_rows(r, cfg):
    out = []
    for rank in sorted(r["qgroup"], reverse=True):
        g = r["qgroup"][rank]
        items = sorted(g["items"], key=lambda x: -x["rate"])
        # 品质= 传色阶（1~6），模板据此拼 sec-q{N}；标签直接用游戏内名称
        out.append("{{弦溯战线掉落池/行|品质=%d|标签=%s|数量=%d|chips=%s}}"
                   % (g["color"], m.wt(g["name"]), len(items), _chips(items, cfg)))
    return "\n".join(out)


def _note_blocks(cfg, rows, st):
    # 顶部提示统一用 sec_nav.DROP_NOTICE（与三档图鉴页同一句），
    # 分档信息（本档容器数、新增件数、专属标记）放在下方表注里，不挤在提示条。
    head = sec_nav.DROP_NOTICE
    note = [
        "<b>表注</b>",
        "出货分两步：先按「件数概率」决定这一箱掉几件，再对每一件<b>独立</b>抽物品。"
        "所以「4.8%」指的是「抽到的这一件恰好是它」，<b>不是</b>「整箱至少出一个」。",
        "鼠标悬停物品名可看该物品的具体抽中率。",
        "同名不同稀有度会分别出现在各自的分组里（如「警探」同时出现在优秀、精致、卓越、完美四组）。",
        "本档共 %d 个容器、%d 种物品。" % (st["containers"], st["items"]),
    ]
    if cfg["marker"]:
        # 件数原先写在顶部提示里，提示统一后挪到表注，避免这档新增了多少件无从得知
        note.append("金色描边 = <b>%s</b>：上一档没有的品质档，本档才有的，共 %d 项"
                    "（同名物品跨多个品质各计一项）。"
                    % (cfg["marker_label"], st["marked_items"]))
    if cfg["key"] == "base":
        note.append("基点难度<b>没有</b>首领掉落；首领 6 阶段的池见"
                    "[[%s]]、[[%s]]。" % (sec_nav.table_page("升变"), sec_nav.table_page("危峰")))
    empty = [r for r in rows if r["pieces"] and r["pieces"][0][0] == 0
             and r["pieces"][0][1] >= 900000]
    if empty:
        note.append("注意：" + "、".join(r["name"] for r in empty)
                    + "的件数恒为 0（0 件 100%），必定搜不出东西。")
    return head, note


def gen_wikitext(key, rows, reverse, st):
    cfg = DIFFS[key]
    order = ["地图场景容器", "野怪掉落容器", "首领掉落容器", "据点战利品箱", "空投箱"]
    rows_sorted = sorted(rows, key=lambda r: (order.index(r["type"]) if r["type"] in order else 9,
                                              r["cid"]))
    head, note = _note_blocks(cfg, rows, st)
    parts = ["{{面包屑|战斗模式|弦溯战线}}",
             "{{提示|蓝色|%s|宽度=100%%}}" % head,
             NAV, ""]

    cnt = collections.Counter(r["type"] for r in rows)
    summary = "、".join("%s %d" % (lbl, cnt[t]) for t, lbl in
                       [("地图场景容器", "场景容器"), ("野怪掉落容器", "晶骸"),
                        ("首领掉落容器", "首领核心"), ("据点战利品箱", "据点箱"),
                        ("空投箱", "空投")] if cnt.get(t))
    parts.append("== %s难度掉落全表（%d 个容器）==" % (cfg["label"], len(rows)))
    parts.append("每个容器一行，点「掉落池」列的「展开」在该行正下方看到完整池。"
                 "本表共 %d 个来源：%s。" % (len(rows), summary))
    parts.append("")
    parts.append('{| class="klbqtable" style="margin: 0.2em !important;width: 100%"')
    parts.append('|- style="position:sticky;top:0"')
    parts.append('! style="width:9em" | 名称 !! style="width:5.5em" | 来源类别 '
                 '!! style="width:7em" | 子类 !! style="width:11em" | 件数概率 '
                 '!! style="width:8em" | 掉落池')
    for r in rows_sorted:
        cname = r["name"]
        if r["type"] == "首领掉落容器":
            cname = "%s（阶段 %d）" % (cname, r["cid"] - 20300)
        tok = "sec-%s-%d" % (key, r["cid"])
        label = "展开 %d 项" % len(r["items"])
        if r["exclusive"]:
            label += "（新增 %d）" % r["exclusive"]
        parts.append("|-")
        parts.append("| %s || %s || %s || %s"
                     % (m.wt(cname), r["type"], r["subcat"],
                        m.wt(m.piece_text(r["pieces"]))))
        parts.append('| <span class="mw-customtoggle-%s sec-drop-tog">%s</span>' % (tok, label))
        parts.append("|-")
        parts.append('| colspan="5" | <div class="mw-collapsible mw-collapsed" '
                     'id="mw-customcollapsible-%s" style="width:100%%">%s</div>'
                     % (tok, _pool_rows(r, cfg)))
    parts.append("|}")
    parts.append("")

    # 新增物资清单（基点没有这一节）
    if cfg["marker"]:
        by_r = collections.OrderedDict()
        for r in rows:
            for it in r["items"]:
                if it["ex"]:
                    _name, _rank, _color = m.rarity_of(it["id"], it["q"])
                    g = by_r.setdefault(_rank, {"name": _name, "color": _color, "rates": {}})
                    # 同一物品会在多个容器出现，清单里的悬停率取**最高**那个；
                    # 直接赋值会被最后一个容器（往往是低概率的小池）覆盖。
                    prev = g["rates"].get(it["name"])
                    g["rates"][it["name"]] = it["rate"] if prev is None else max(prev, it["rate"])
        if by_r:
            # 数字与表注统一取 st["marked_items"]（(物品名, 品质) 去重），
            # 避免标题 121 / 表注 87 这种同页自相矛盾
            parts.append("== %s（%d 项）==" % (cfg["marker_label"], st["marked_items"]))
            parts.append("上一档难度的容器池里没有这些'''稀有度档'''，本档才会出；"
                         "同名物品跨多个稀有度各计一项。"
                         "悬停可看它在%s各容器里的最高抽中率。" % cfg["label"])
            parts.append("")
            for rank in sorted(by_r, reverse=True):
                g = by_r[rank]
                names = g["rates"]
                chips = "".join('<span class="sec-drop-chip sec-drop-chip--ex" title="%s">%s</span>'
                                % (_fmt_rate(names[n]), m.wt(n)) for n in sorted(names))
                parts.append("{{弦溯战线掉落池/行|品质=%d|标签=%s|数量=%d|chips=%s}}"
                             % (g["color"], m.wt(g["name"]), len(names), chips))
            parts.append("")

    parts.append('<div class="sec-drop-note">%s</div>' % "<br>".join(note))
    # 展开行里的 chip 是脚本直出的 HTML，不经模板体，必须显式触发一次 CSS 注入
    parts.append("")
    parts.append("{{弦溯战线掉落池|nocontent=1}}")
    return "\n".join(parts).strip() + "\n"


def export_difficulty_data(key):
    cfg = DIFFS[key]
    print("\n开始处理 %s 难度掉落数据喵..." % cfg["label"])
    # Boss 阶段与晶源体卡片依赖全局「容器 → 组」映射，先切到本档再取
    m.use_difficulty(cfg["table"])
    try:
        cards = m.build_monster_cards()
        stages = m.build_boss_stages(cfg["label"])
    finally:
        m.use_difficulty(m.DEFAULT_DIST_TABLE)

    rows = build_rows(key)
    reverse = build_reverse(key, rows, stages, cards,
                            prev_quality_keys(key) if cfg["marker"] else set())
    st = stats(key, rows, reverse)
    st["stages"] = len(stages)
    st["monsters"] = len(cards)

    os.makedirs(JSON_DIR, exist_ok=True)
    os.makedirs(TXT_DIR, exist_ok=True)
    payload = {
        "difficulty": key, "label": cfg["label"], "source": cfg["table"],
        "page": cfg["page"], "reverse_prefix": cfg["prefix"],
        "containers": [{
            "cid": r["cid"], "name": r["name"], "type": r["type"],
            "subcat": r["subcat"], "group": r["group"],
            "pieces": r["pieces"], "total": r["total"], "exclusive": r["exclusive"],
            "items": [{k: it[k] for k in ("id", "name", "q", "w", "rate", "stack", "ex")}
                      for it in r["items"]],
        } for r in rows],
    }
    with open(os.path.join(JSON_DIR, "SECDrops_%s.json" % key), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    shards, _idx = split_reverse(reverse)
    for i, sh in enumerate(shards):
        with open(os.path.join(JSON_DIR, "%s-%d.json" % (cfg["prefix"], i)),
                  "w", encoding="utf-8", newline="") as f:
            f.write(_dump(sh))
    with open(os.path.join(JSON_DIR, "%s索引.json" % cfg["prefix"]),
              "w", encoding="utf-8", newline="") as f:
        f.write(_dump(_idx))

    text = gen_wikitext(key, rows, reverse, st)
    m.validate_wikitext(text, "%s掉落页" % cfg["label"])
    m.validate_table_syntax(text, "%s掉落页" % cfg["label"])
    m.validate_param_escape(text, "%s掉落页" % cfg["label"])
    m.check_quote_runs(text, "%s掉落页" % cfg["label"])
    with open(os.path.join(TXT_DIR, "SECDrops_%s_掉落表.txt" % key),
              "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

    print("%s：容器 %d｜Boss阶段 %d｜晶源体 %d｜池条目 %d｜物品 %d｜新增标记 %d 项 / %d 条｜页面 %d 字节"
          % (cfg["label"], st["containers"], st["stages"], st["monsters"],
             st["pool_entries"], st["items"], st["marked_items"],
             st["marked_entries"], len(text.encode("utf-8"))))
    return st


def export_all_difficulties():
    result = {}
    for key in ORDER:
        result[key] = export_difficulty_data(key)
    return result


if __name__ == "__main__":
    export_all_difficulties()
