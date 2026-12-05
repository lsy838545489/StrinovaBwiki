# -*- coding: utf-8 -*-
"""modules_sec/sample_sec_monster_tables.py

晶源体段「对比表」版式样板 —— 只出样板，不改线上产物。

对照组：SECMonsters_wikitext.txt 里 10 只晶源体 = 11 张卡（财宝/狂乱者各一张）。
样板：同样 10 只 → 2 段共用池说明 + 2 张表。信息不减，行数从 11 张卡压到 10 行。

为什么要压缩（数据依据）：
  · 普通档 20101~20105 的 poolItemIds 是**同一个 288 项集合**，5 张卡的池规模/池构成/件数三行完全重复；
  · 精英档 20201~20205 是**同一个 344 项集合**，且包含普通档那 288 项；
  · 真正逐只不同的只有：名称、出现方式、Top3 权重。
  → 共有的东西上提到小节说明，表格只留会变的三列。

产出：
  GameOrganizeData/data/SECMonsters_sample.txt   可直接贴进沙盒的 wikitext
  样板_SEC晶源体.html                             本地预览（桌面 / 手机宽度可切）

用法：cd ExportScripts && python modules_sec/sample_sec_monster_tables.py
"""

import collections
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_sec_monsters import ICON_PATTERN, fmt_pct, quality_text, wt   # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA = os.path.join(ROOT, "GameOrganizeData", "data_sec", "json", "SECMonsters.json")
OUT_TXT = os.path.join(ROOT, "GameOrganizeData", "data_sec", "txt", "SECMonsters_sample.txt")
OUT_HTML = os.path.join(ROOT, "样板_SEC晶源体.html")
ICON_CACHE = os.path.join(ROOT, "GameOrganizeData", "data_sec", "_icon_cache")

FILE_PATH = "https://wiki.biligame.com/klbq/Special:FilePath/%s"

TIERS = [(1, "晶源体 · 普通档", "普通档"), (2, "晶源体 · 精英档", "精英档")]


def p1(value):
    """页面上一律一位小数：8% → 8.0%，避免 8% / 13.5% 混排。"""
    return "%.1f%%" % float(value)


# ────────────────────────────── 取数 ──────────────────────────────

def load_monsters():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)["monsters"]


def short_tags(tags):
    """出现方式压缩：地图名与难度在小节说明里讲一次，行内只留刷怪规则。"""
    tags = list(tags or [])
    if not tags:
        return "—"
    if tags[0].startswith("维里昂裂隙"):
        rest = " · ".join(tags[1:])
        if not rest:
            return tags[0].split("·")[-1].strip()
        return rest.replace("（共 4 环）", "").replace("波次链第", "波次链")
    return " · ".join(tags)


def tier_rows(monsters, tier):
    """同档内按容器合并（705/713 共用 20105 → 一行两名字）"""
    bucket = collections.OrderedDict()
    for m in monsters:
        if m["tier"] != tier:
            continue
        bucket.setdefault(m["container"], []).append(m)
    rows = []
    for cid, group in bucket.items():
        m = group[0]
        rows.append({
            "names": [g["name"] for g in group],
            "container": cid,
            "short": short_tags(m["tags"]),
            "top": [(n, p1(p), iid) for (n, p), iid in zip(m["top"], m["topItems"])],
            "poolCount": m["poolCount"],
            "poolSummary": m["poolSummary"],
            "pieces": "、".join("%d 件 %d%%" % (n, p) for n, p in m["pieces"]),
            "must": m["must"],
            "mustQ": quality_text(m.get("mustQuality")),
            "mustQty": m["mustQty"],
            "mustItemId": m["mustItemId"],
        })
    return rows


# ────────────────────────────── wikitext ──────────────────────────────

HEADER = """{{面包屑|战斗模式|弦溯战线}}
{{页顶导航
|战斗模式/弦溯战线/物品图鉴=物品图鉴
|战斗模式/弦溯战线/配件图鉴=配件图鉴
|战斗模式/弦溯战线/晶源体图鉴=晶源体图鉴
}}

'''这页回答三个问题'''：这只怪 / 这个箱子能掉什么，掉率多高，东西去哪儿刷。

数据来自客户端解包（''GameSourceDataCN_TYF''），按'''普通难度'''权重统计。当前数据里'''中等 / 危峰难度的权重整批为 0'''，
即只有普通难度存在掉落产出。

表里的百分比是「单次抽取中该物品的份额」，'''不是「开一次就出」的概率'''——一次开启会抽 1~2 件（见各档件数分布），
所以某件物品的实际获得率还要按件数再折算一次。

'''两处名字对不上，是官方数据本身如此'''：「财宝」（705）与「狂乱者」（713）共用晶骸 20105，掉落完全一致，下表合为一行；
「死夜黑镰」（708）留下的是「死夜黑瞳晶骸」20203。
"""


def wt_cell_name(r):
    bits = ["'''%s'''" % " ／ ".join(wt(n) for n in r["names"])]
    if len(r["names"]) > 1:
        bits.append('<span style="color:#64748b;font-size:0.85em">共用晶骸 %d</span>' % r["container"])
    bits.append('<span style="color:#64748b;font-size:0.85em">%s</span>' % wt(r["short"]))
    return "<br>".join(bits)


def wt_cell_top(r):
    return "<br>".join(
        "[[文件:%s{{!}}18px{{!}}link=]] %s · %s" % (ICON_PATTERN % iid, wt(name), pct)
        for name, pct, iid in r["top"])


def table_wikitext(rows):
    out = ['{| class="klbqtable table-hover" style="width:100%;margin:0.4em 0"',
           '|- style="position:sticky;top:0"',
           '! style="width:46%;padding:8px 10px;text-align:left" | 名称 ／ 出现方式',
           '! style="padding:8px 10px;text-align:left" | 掉落池内权重最高的三件']
    for r in rows:
        out.append("|-")
        out.append('| style="padding:7px 10px;vertical-align:top" | %s' % wt_cell_name(r))
        out.append('| style="padding:7px 10px;vertical-align:top" | %s' % wt_cell_top(r))
    out.append("|}")
    return out


def tier_wikitext(title, rows, extra=""):
    sample = rows[0]
    out = ["== %s ==" % title]
    out.append("本档 %d 只怪（%d 个晶骸容器）都在''维里昂裂隙 · 升变''，且'''共用同一个掉落池：%d 项'''（%s）。"
               % (sum(len(r["names"]) for r in rows), len(rows), sample["poolCount"], sample["poolSummary"]))
    out.append("也就是说「打谁能掉什么」对本档所有怪答案相同，差别只在各物品的权重。")
    out.append("'''必掉''' [[文件:%s|18px|link=]] %s（%s）%s ｜ '''件数''' %s"
               % (ICON_PATTERN % sample["mustItemId"], sample["must"], sample["mustQ"], sample["mustQty"], sample["pieces"]))
    if extra:
        out.append(extra)
    out.append("")
    out.extend(table_wikitext(rows))
    out.append("")
    return out


def build_wikitext(monsters):
    normal = tier_rows(monsters, 1)
    elite = tier_rows(monsters, 2)
    out = [HEADER]
    out.extend(tier_wikitext(TIERS[0][1], normal))
    out.extend(tier_wikitext(TIERS[1][1], elite, "''本档池比普通档多出 %d 项''：精英档的 %d 项包含普通档那 %d 项，另外多出 %d 项瞄具与枪械组件。"
                             % (elite[0]["poolCount"] - normal[0]["poolCount"],
                                elite[0]["poolCount"], normal[0]["poolCount"],
                                elite[0]["poolCount"] - normal[0]["poolCount"])))
    return "\n".join(out).strip() + "\n"


# ────────────────────────────── HTML 预览 ──────────────────────────────

def icon_url(item_id):
    """图标直链（18px 显示，浏览器只下一次）。预览文件因此保持在 10 KB 量级。"""
    return FILE_PATH % urllib.parse.quote(ICON_PATTERN % item_id)


def html_rows(rows):
    out = []
    for r in rows:
        names = " ／ ".join(r["names"])
        sub = '<span class="cid">共用晶骸 %d</span>' % r["container"] if len(r["names"]) > 1 else ""
        tops = "".join(
            '<div class="top-line"><img src="%s" alt="">%s<span class="pct">%s</span></div>'
            % (icon_url(iid), name, pct) for name, pct, iid in r["top"])
        out.append(
            '<tr><td class="c-name"><div class="nm">%s</div>%s<div class="tags">%s</div></td>'
            '<td class="c-top">%s</td></tr>' % (names, sub, r["short"], tops))
    return "\n".join(out)


HTML_CSS = """
:root{
  --klbq-logo-color:#ff6b2f;
  --wiki-bg:#f1f5f9;
  --wiki-content-bg:rgba(248,249,250,.9);
  --wiki-text:#334155;
  --wiki-text-muted:#64748b;
  --wiki-shadow:0 4px 20px rgba(0,194,255,.12),0 0 10px rgba(0,194,255,.05);
}
*{box-sizing:border-box}
body{margin:0;background:#e8edf3;font-family:"Noto Sans SC","PingFang SC","Microsoft YaHei",sans-serif;color:var(--wiki-text)}
.bar{position:sticky;top:0;z-index:9;display:flex;gap:8px;align-items:center;padding:10px 18px;background:#fff;
     border-bottom:1px solid rgba(59,130,246,.15);font-size:13px}
.bar b{font-weight:600;margin-right:6px}
.bar button{border:1px solid rgba(59,130,246,.25);background:#fff;color:#334155;border-radius:8px;
     padding:5px 14px;font-size:13px;cursor:pointer;font-family:inherit}
.bar button.on{background:rgba(255,107,47,.1);border-color:rgba(255,107,47,.6);color:#c2410c}
.bar .hint{margin-left:auto;color:#94a3b8;font-size:12px}
.stage{padding:24px 16px 48px;display:flex;justify-content:center}
.frame{width:960px;max-width:100%;transition:width .25s ease}
.paper{background:var(--wiki-content-bg);border-radius:14px;box-shadow:var(--wiki-shadow);padding:26px 28px}
h2{display:flex;align-items:center;font-size:1.5rem;font-weight:bold;color:var(--klbq-logo-color);
   border-bottom:1px solid rgba(255,107,47,.8);padding-bottom:4px;margin:1.6em 0 .5em}
h2:first-of-type{margin-top:.4em}
h2::before{content:"";display:block;width:5px;height:16px;background-color:var(--klbq-logo-color);
   border-radius:3px;margin-right:12px;flex-shrink:0}
p{line-height:1.85;margin:.55em 0;font-size:15px}
b{font-weight:600}
.lead{background:rgba(59,130,246,.05);border-left:3px solid rgba(59,130,246,.35);border-radius:0 8px 8px 0;
      padding:12px 16px;margin:0 0 18px}
.lead p{margin:.3em 0;font-size:14px;color:#475569}
table.klbqtable{border-collapse:separate;border-spacing:2px 5px;width:100%;margin:.5em 0 1.2em;
   box-shadow:var(--wiki-shadow);border:1px solid rgba(0,194,255,.1);border-radius:5px;border-radius:8px}
.klbqtable th{background-color:rgba(220,225,230,.5);padding:8px 10px;color:#555;text-align:left;font-weight:600;font-size:14px}
.klbqtable td{padding:7px 10px;background-color:rgba(250,250,250,.7);vertical-align:top}
.klbqtable tr td:first-child{border-top-left-radius:5px;border-bottom-left-radius:5px}
.klbqtable tr td:last-child{border-top-right-radius:5px;border-bottom-right-radius:5px}
.klbqtable th:first-child{border-top-left-radius:5px;border-bottom-left-radius:5px}
.klbqtable th:last-child{border-top-right-radius:5px;border-bottom-right-radius:5px}
.nm{font-weight:700;font-size:15px;color:#1e293b;font-family:"Roboto Mono","Menlo",monospace}
.cid{display:inline-block;color:#64748b;font-size:.85em}
.tags{color:#64748b;font-size:.85em;margin-top:4px;line-height:1.5}
.top-line{display:flex;align-items:center;gap:6px;line-height:1.75;font-size:14px}
.top-line img{width:18px;height:18px;object-fit:contain;flex-shrink:0}
.top-line .pct{margin-left:8px;width:48px;text-align:right;color:#0f766e;font-weight:600;font-variant-numeric:tabular-nums}
.note{font-size:14px;color:#64748b;margin:.1em 0 .5em}
.must{display:flex;align-items:center;gap:6px;font-size:14px;flex-wrap:wrap;margin:.4em 0 1em}
.must img{width:18px;height:18px;object-fit:contain}
.mobile .frame{width:390px}
.mobile .paper{padding:18px 14px}
.mobile h2{font-size:1.2rem}
.mobile p{font-size:14px}
.mobile .klbqtable{display:block;overflow-x:auto}
.mobile .nm{font-size:14px}
.mobile .top-line{font-size:13px}
"""


def build_html(monsters):
    normal = tier_rows(monsters, 1)
    elite = tier_rows(monsters, 2)
    extra = "<p class=\"note\"><b>本档池比普通档多出 %d 项</b>：精英档的 %d 项包含普通档那 %d 项，另外多出 %d 项瞄具与枪械组件。</p>" % (
        elite[0]["poolCount"] - normal[0]["poolCount"],
        elite[0]["poolCount"], normal[0]["poolCount"],
        elite[0]["poolCount"] - normal[0]["poolCount"])

    def section(title, rows, extra_text=""):
        s = rows[0]
        must_icon = icon_url(s["mustItemId"])
        return ("""<h2>%s</h2>
<p>本档 %d 只怪（%d 个晶骸容器）都在<i>维里昂裂隙 · 升变</i>，且<b>共用同一个掉落池：%d 项</b>（%s）。也就是说「打谁能掉什么」对本档所有怪答案相同，差别只在各物品的权重。</p>
%s
<p class="must"><b>必掉</b> <img src="%s" alt="">%s（%s）%s ｜ <b>件数</b> %s</p>
<table class="klbqtable"><thead><tr><th style="width:40%%">名称 ／ 出现方式</th><th>掉落池内权重最高的三件</th></tr></thead>
<tbody>
%s
</tbody></table>""" % (title, sum(len(r["names"]) for r in rows), len(rows), s["poolCount"], s["poolSummary"],
                       extra_text, must_icon, s["must"], s["mustQ"], s["mustQty"], s["pieces"], html_rows(rows)))

    body = """
<div class="lead">
<p><b>这页回答三个问题</b>：这只怪 / 这个箱子能掉什么，掉率多高，东西去哪儿刷。</p>
<p>数据来自客户端解包（GameSourceDataCN_TYF），按<b>普通难度</b>权重统计。当前数据里<b>中等 / 危峰难度的权重整批为 0</b>，只有普通难度存在掉落产出。</p>
<p>表里的百分比是「单次抽取中该物品的份额」，<b>不是「开一次就出」的概率</b>——一次开启会抽 1~2 件，实际获得率还要按件数再折算一次。</p>
<p><b>两处名字对不上，是官方数据本身如此</b>：「财宝」（705）与「狂乱者」（713）共用晶骸 20105，掉落完全一致，下表合为一行；「死夜黑镰」（708）留下的是「死夜黑瞳晶骸」20203。</p>
</div>
""" + section("晶源体 · 普通档", normal) + section("晶源体 · 精英档", elite, extra)

    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>样板 · SEC 晶源体对比表</title>
<style>%s</style>
</head>
<body>
<div class="bar">
  <b>样板预览</b>
  <button id="b-desk" class="on" onclick="setMode('desk')">桌面 960</button>
  <button id="b-mob" onclick="setMode('mobile')">手机 390</button>
  <span class="hint">同名段落在 wiki 上用 klbqtable，手机端会自动横向滚动</span>
</div>
<div class="stage"><div class="frame" id="frame"><div class="paper">%s</div></div></div>
<script>
function setMode(m){
  var mob = m === 'mobile';
  document.body.classList.toggle('mobile', mob);
  document.getElementById('b-desk').classList.toggle('on', !mob);
  document.getElementById('b-mob').classList.toggle('on', mob);
}
if (location.hash === '#mobile') { setMode('mobile'); }
</script>
</body>
</html>
""" % (HTML_CSS, body)


def main():
    monsters = load_monsters()
    txt = build_wikitext(monsters)
    os.makedirs(os.path.dirname(OUT_TXT), exist_ok=True)
    with open(OUT_TXT, "w", encoding="utf-8") as f:
        f.write(txt)
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(build_html(monsters))
    print("晶源体 %d 只 → 普通档 %d 行 / 精英档 %d 行"
          % (len(monsters), len(tier_rows(monsters, 1)), len(tier_rows(monsters, 2))))
    print("输出：%s" % OUT_TXT)
    print("输出：%s" % OUT_HTML)


if __name__ == "__main__":
    main()
