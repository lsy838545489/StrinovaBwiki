# -*- coding: utf-8 -*-
"""modules_sec/preview_sec_wiki.py

把生成器产出的 wikitext 渲染成本地 HTML 预览 —— 不是另写一套版式，而是
**直接解析三档图鉴产物之一**（默认基点，可用命令行参数指定别的文件），
所以预览看到的就是将要贴上去的那份内容。
模板 CSS 直接从 模板:弦溯战线掉落卡.wikitext 的 bstyle 块里读，
改了模板预览会跟着变，不会出现「预览一套、线上一套」。

只实现这页用到的语法子集：
  {{弦溯战线掉落卡|…}}   卡片
  {{Ul|a|b}}             列表
  [[文件:x.png|18px|…]]  图标
  [[#anchor|文字]]       页内锚点
  {| … |}                表格（含 rowspan 属性，原样透传）
  == 标题 ==  '''粗'''  ''斜''

用法：cd ExportScripts && python modules_sec/preview_sec_wiki.py
"""

import os
import re
import sys
import urllib.parse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WIKITEXT = os.path.join(ROOT, "GameOrganizeData", "data_sec", "txt", "SECMonsters_掉落图鉴_基点.txt")
TEMPLATE = os.path.join(ROOT, "main", "Templates", "弦溯战线掉落卡.wikitext")
OUT = os.path.join(ROOT, "预览_弦溯战线掉落图鉴.html")
if len(sys.argv) > 1:      # 可选：只渲染指定的片段文件（用于分段截图核对）
    WIKITEXT = sys.argv[1]
if len(sys.argv) > 2:
    OUT = sys.argv[2]
ICON_URL = "https://wiki.biligame.com/klbq/Special:FilePath/%s"


# ────────────────────────────── 语法工具 ──────────────────────────────

def split_top(text, sep="|"):
    """按顶层分隔符切分：{{}} 与 [[]] 内部的不切（sep 支持多字符，如 ||）"""
    parts, buf, depth, i = [], "", 0, 0
    while i < len(text):
        if text.startswith("{{", i):
            depth += 1
            buf += "{{"
            i += 2
        elif text.startswith("}}", i):
            depth -= 1
            buf += "}}"
            i += 2
        elif text.startswith("[[", i):
            depth += 1
            buf += "[["
            i += 2
        elif text.startswith("]]", i):
            depth -= 1
            buf += "]]"
            i += 2
        elif text.startswith(sep, i) and depth == 0:
            parts.append(buf)
            buf = ""
            i += len(sep)
        else:
            buf += text[i]
            i += 1
    parts.append(buf)
    return parts


def match_end(text, start):
    """从 start（指向 {{）开始，返回配对 }} 之后的下标"""
    depth, i = 0, start
    while i < len(text):
        if text.startswith("{{", i):
            depth += 1
            i += 2
        elif text.startswith("}}", i):
            depth -= 1
            i += 2
            if depth == 0:
                return i
        else:
            i += 1
    return -1


def render_inline(text):
    """渲染行内语法（图标 / 锚点 / 列表 / 粗斜体）"""
    if not text:
        return ""

    # {{Ul|项1|项2|…}}
    while "{{Ul|" in text:
        i = text.index("{{Ul|")
        j = match_end(text, i)
        inner = text[i + 5:j - 2]
        items = split_top(inner)
        lis = "".join("<li>%s</li>" % render_inline(x.strip()) for x in items if x.strip())
        text = text[:i] + "<ul>%s</ul>" % lis + text[j:]

    # 参数里的转义：{{!}} → | ，{{=}} → =
    text = text.replace("{{!}}", "|").replace("{{=}}", "=")

    # [[文件:名字|18px|link=]]
    def _file(m):
        name = m.group(1).strip()
        return '<img src="%s" width="18" height="18" alt="">' % (
            ICON_URL % urllib.parse.quote(name))
    text = re.sub(r"\[\[文件:([^|\]]+)(?:\|[^\]]*)?\]\]", _file, text)

    # [[#anchor|文字]]
    text = re.sub(r"\[\[#([^|\]]+)\|([^\]]+)\]\]", r'<a href="#\1">\2</a>', text)
    text = re.sub(r"\[\[#([^|\]]+)\]\]", r'<a href="#\1">\1</a>', text)

    text = re.sub(r"'''(.+?)'''", r"<b>\1</b>", text, flags=re.S)
    text = re.sub(r"''(.+?)''", r"<i>\1</i>", text, flags=re.S)
    return text


# ────────────────────────────── 卡片 / 表格 ──────────────────────────────

CARD_ORDER = ["名称", "徽章", "徽章色", "档次", "档次类", "进度", "出现方式",
              "必掉标签", "必掉", "限定池", "掉落列表", "掉落件数", "掉落池规模",
              "掉落池构成", "信息行"]


def render_card(raw):
    """{{弦溯战线掉落卡 …}} → 与模板 includeonly 完全一致的结构"""
    body = raw[len("{{弦溯战线掉落卡"):]
    body = body.rsplit("}}", 1)[0]
    params = {}
    for seg in split_top(body):
        if "=" not in seg:
            continue
        k, v = seg.split("=", 1)
        params[k.strip()] = v.strip()

    tier = params.get("徽章色", "0") or "0"
    out = ['<div class="sec-drop-card" data-tier="%s">' % tier]

    head = ['<div class="sec-drop-card__head">',
            '<div class="sec-drop-card__title">%s</div>' % render_inline(params.get("名称", ""))]
    if params.get("徽章"):
        head.append('<span class="sec-drop-card__tier">%s</span>' % render_inline(params["徽章"]))
    if params.get("档次"):
        head.append('<span class="sec-drop-card__grade %s">%s</span>'
                    % (params.get("档次类", "grade-normal"), render_inline(params["档次"])))
    head.append("</div>")
    out.append("".join(head))

    if params.get("进度"):
        # 参数里的 = 写成 {{=}}，这里还原
        out.append(params["进度"].replace("{{=}}", "="))

    if params.get("出现方式"):
        out.append('<div class="sec-drop-card__sub">%s</div>' % render_inline(params["出现方式"]))

    items = []
    if params.get("必掉"):
        items.append('<div class="sec-drop-card__label">%s</div>'
                     % render_inline(params.get("必掉标签") or "必掉物"))
        items.append('<div class="sec-drop-card__must">%s</div>' % render_inline(params["必掉"]))
    if params.get("限定池"):
        items.append('<div class="sec-drop-card__label">限定池</div>'
                     '<div class="sec-drop-card__list">%s</div>' % render_inline(params["限定池"]))
    if params.get("掉落列表"):
        items.append('<div class="sec-drop-card__label">掉落池内最高权重</div>'
                     '<div class="sec-drop-card__list">%s</div>' % render_inline(params["掉落列表"]))
    if params.get("掉落池构成"):
        items.append('<div class="sec-drop-card__label">掉落池构成</div>'
                     '<div class="sec-drop-card__poolsum">%s</div>' % render_inline(params["掉落池构成"]))
    if items:
        out.append('<div class="sec-drop-card__items">%s</div>' % "".join(items))

    if params.get("掉落件数") or params.get("掉落池规模"):
        out.append('<div class="sec-drop-card__meta">'
                   '<div class="sec-drop-card__meta-item"><span class="sec-drop-card__meta-label">掉落件数</span>'
                   '<span class="sec-drop-card__meta-val">%s</span></div>'
                   '<div class="sec-drop-card__meta-item"><span class="sec-drop-card__meta-label">掉落池规模</span>'
                   '<span class="sec-drop-card__meta-val">%s</span></div></div>'
                   % (render_inline(params.get("掉落件数", "")), render_inline(params.get("掉落池规模", ""))))

    if params.get("信息行"):
        out.append('<div class="sec-drop-card__foot">%s</div>' % render_inline(params["信息行"]))

    out.append("</div>")
    return "".join(out)


def render_table(lines):
    """{| … |} → <table>，{| 行上的 class/style 与单元格 rowspan 等属性原样透传"""
    attrs = ""
    for line in lines:
        if line.strip().startswith("{|"):
            head = line.strip()[2:]
            m = re.search(r'(class|style|id)="[^"]*"', head)
            if m:
                attrs = " " + " ".join(re.findall(r'(?:class|style|id)="[^"]*"', head))
            break
    out = ['<table class="klbqtable table-hover"%s>' % attrs]
    in_head = False
    in_body = False
    for line in lines:
        s = line.strip()
        if s.startswith("{|") or s.startswith("|}"):
            continue
        if s.startswith("|-"):
            if in_head:
                out.append("</thead><tbody>")
                in_head, in_body = False, True
            out.append("<tr%s>" % ((" " + s[2:]) if len(s) > 2 else ""))
            continue
        if s.startswith("!"):
            if not in_head and not in_body:
                out.append("<thead>")
                in_head = True
            # 表头单元格用 !! 分隔，数据单元格用 ||
            cells = split_top(s[1:].replace("!!", "||"), "||")
            ths = []
            for c in cells:
                c = c.strip()
                attrs, content = "", c
                m = re.match(r'^((?:rowspan|colspan|id|class|style)="[^"]*"\s*)\|\s*(.*)$', c, re.S)
                if m:
                    attrs, content = m.group(1).strip(), m.group(2).strip()
                ths.append("<th%s>%s</th>" % ((" " + attrs) if attrs else "", render_inline(content)))
            out.append("".join(ths))
            continue
        if s.startswith("|"):
            cells = split_top(s[1:], "||")
            rendered = []
            for c in cells:
                c = c.strip()
                attrs, content = "", c
                m = re.match(r'^((?:rowspan|colspan|id|class|style)="[^"]*"\s*)\|\s*(.*)$', c, re.S)
                if m:
                    attrs, content = m.group(1).strip(), m.group(2).strip()
                rendered.append("<td%s>%s</td>" % ((" " + attrs) if attrs else "", render_inline(content)))
            out.append("".join(rendered))
            continue
    if in_head:
        out.append("</thead>")
    out.append("</tbody></table>" if in_body else "</table>")
    return "".join(out)


# ────────────────────────────── 页面 ──────────────────────────────

def read_css():
    with open(TEMPLATE, encoding="utf-8") as f:
        s = f.read()
    i, j = s.find("/*<pre>*/"), s.find("/*</pre>*/")
    return s[i + 9:j] if i >= 0 and j > i else ""


BASE_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#e8edf3;font-family:"Noto Sans SC","PingFang SC","Microsoft YaHei",sans-serif;
     color:#334155;font-size:15px;line-height:1.85}
.bar{position:sticky;top:0;z-index:9;display:flex;gap:8px;align-items:center;padding:10px 18px;
     background:#fff;border-bottom:1px solid rgba(59,130,246,.15);font-size:13px;
     white-space:nowrap;overflow:hidden}
.bar b{font-weight:600;margin-right:6px;white-space:nowrap}
.bar button{border:1px solid rgba(59,130,246,.25);background:#fff;color:#334155;border-radius:8px;
     padding:5px 14px;font-size:13px;cursor:pointer;font-family:inherit;white-space:nowrap;flex:none}
.bar button.on{background:rgba(255,107,47,.1);border-color:rgba(255,107,47,.6);color:#c2410c}
.bar .hint{margin-left:auto;color:#94a3b8;font-size:12px;overflow:hidden;text-overflow:ellipsis}
@media (max-width:760px){.bar{padding:8px 10px;gap:6px}.bar button{padding:4px 9px;font-size:12px}
  .bar .hint{display:none}}
.stage{padding:22px 14px 60px;display:flex;justify-content:center}
.frame{width:700px;max-width:100%}
.paper{background:rgba(248,249,250,.9);border-radius:14px;padding:22px 24px;
       box-shadow:0 4px 20px rgba(0,194,255,.12)}
h2{display:flex;align-items:center;font-size:1.35rem;font-weight:bold;color:#ff6b2f;
   border-bottom:1px solid rgba(255,107,47,.8);padding-bottom:4px;margin:1.4em 0 .5em}
h2::before{content:"";display:block;width:5px;height:16px;background:#ff6b2f;border-radius:3px;
   margin-right:12px;flex-shrink:0}
p{margin:.5em 0}
p.note{color:#64748b;font-size:14px}
.sec-drop-note{margin:.5em 0 1em}
table.klbqtable{border-collapse:separate;border-spacing:2px 5px;width:100%;
   box-shadow:0 4px 20px rgba(0,194,255,.12);border:1px solid rgba(0,194,255,.1);border-radius:8px}
.klbqtable th{background:rgba(220,225,230,.5);padding:8px 10px;color:#555;text-align:left;font-size:13px}
.klbqtable td{padding:3px 6px;background:rgba(250,250,250,.7);vertical-align:top;font-size:13px}
.klbqtable tr:target td{background:rgba(255,107,47,.12)}
.klbqtable tr td:first-child,.klbqtable th:first-child{border-top-left-radius:5px;border-bottom-left-radius:5px}
.klbqtable tr td:last-child,.klbqtable th:last-child{border-top-right-radius:5px;border-bottom-right-radius:5px}
a{color:#0e7490}
@media (max-width:760px){
  .frame{width:390px}
  .paper{padding:16px 14px}
  h2{font-size:1.15rem}
  table.klbqtable{display:block;overflow-x:auto}
}
body.mob .frame{width:390px}
body.mob .paper{padding:16px 14px}
body.mob h2{font-size:1.15rem}
body.mob table.klbqtable{display:block;overflow-x:auto}
"""


def render_page():
    with open(WIKITEXT, encoding="utf-8") as f:
        text = f.read()

    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()

        if s.startswith("==") and s.endswith("=="):
            title = s.strip("=").strip()
            anchor = re.sub(r"\s+", "", title)
            out.append('<h2 id="%s">%s</h2>' % (anchor, title))
            i += 1
            continue

        if s.startswith("{{页面") or s.startswith("{{面包屑"):
            i += 1
            continue

        if s.startswith("{{页顶导航"):
            while i < len(lines) and lines[i].strip() != "}}":
                i += 1
            i += 1
            continue

        if s.startswith("{{弦溯战线掉落卡"):
            block, i = [line], i + 1
            while i < len(lines) and lines[i].strip() != "}}":
                block.append(lines[i])
                i += 1
            block.append("}}")
            i += 1
            out.append(render_card("\n".join(block)))
            continue

        if s.startswith("{|"):
            block, i = [], i
            while i < len(lines) and not lines[i].strip().startswith("|}"):
                block.append(lines[i])
                i += 1
            i += 1
            out.append(render_table(block))
            continue

        if s.startswith("</div>"):
            out.append("</div>")
            i += 1
            continue

        if s.startswith("<div"):
            if "sec-drop-note" in s and s.endswith("</div>"):
                head, inner = s.split(">", 1)
                out.append(head + ">" + render_inline(inner[:-6]) + "</div>")
            else:
                out.append(line)
            i += 1
            continue

        if not s:
            i += 1
            continue

        cls = "note" if s.startswith("''") else ""
        # 连续的非空行属于同一段（MediaWiki 会把换行折成空格）
        buf = [s]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt or nxt.startswith(("==", "{|", "{{", "<div", "</div>", "|", "!")):
                break
            buf.append(nxt)
            i += 1
        out.append('<p%s>%s</p>' % (' class="%s"' % cls if cls else "", render_inline("".join(buf))))

    body = "\n".join(out)
    return """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>预览 · 弦溯战线掉落图鉴</title>
<style>%s
%s
</style></head><body>
<div class="bar"><b>预览</b>
<button id="bd" class="on" onclick="m('desk')">桌面 700</button>
<button id="bm" onclick="m('mob')">手机 390</button>
<span class="hint">宽度按站点正文区实测（约 700px），网格会自动排两列</span></div>
<div class="stage"><div class="frame"><div class="paper">
%s
</div></div></div>
<script>function m(x){document.body.classList.toggle("mob",x==="mob");
document.getElementById("bd").classList.toggle("on",x!=="mob");
document.getElementById("bm").classList.toggle("on",x==="mob");}
if(location.hash==="#mob"){m("mob");}</script>
</body></html>""" % (BASE_CSS, read_css(), body)


def main():
    html = render_page()
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print("输出：%s（%.0f KB）" % (OUT, len(html.encode("utf-8")) / 1024))


if __name__ == "__main__":
    main()
