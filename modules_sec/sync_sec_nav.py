# -*- coding: utf-8 -*-
"""拆档收尾：把线上指向旧单页的链接全部改到基点档，然后删掉旧页面。

旧页「掉落图鉴」「掉落表格」在拆成三档后不再产出内容，留着就是过期数据。
处理顺序不能颠倒：

    ① 新页面必须先建好（main_sec 菜单 2）
    ② 本脚本替换所有引用（导航块 + 正文链接）
    ③ 最后删除旧页

直接删页会让引用处变红链，所以②必须在③之前。脚本仍按此顺序执行，
并在删除前二次确认。

替换用的是带负向断言的正则：新页名是旧页名加「(基点)」后缀，
不加断言会把已替换的 `掉落图鉴(基点)` 再替换成 `掉落图鉴(基点)(基点)`。
"""

import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from modules_sec import sec_nav  # noqa: E402

# 旧页 → 新页（基点档）
LEGACY = [
    ("战斗模式/弦溯战线/掉落图鉴", sec_nav.gallery_page("基点")),
    ("战斗模式/弦溯战线/掉落表格", sec_nav.table_page("基点")),
]

NAV_RE = re.compile(r"\{\{页顶导航.*?\n\}\}", re.S)


def rewrite_links(text):
    """旧页名 → 基点档页名；已带括号的不动"""
    for old, new in LEGACY:
        text = re.sub(re.escape(old) + r"(?!\()", new, text)
    return text


def count_links(text):
    return sum(len(re.findall(re.escape(o) + r"(?!\()", text)) for o, _ in LEGACY)


def collect_targets(sc):
    """所有引用了旧页的页面（去掉将被删除的两个旧页本身）

    跳过「用户:」命名空间：那是私人的测试沙盒，改了会干扰作者自己的草稿，
    删页后那边留个红链也不影响正式内容。
    """
    import push_sec_pages as ps

    legacy_titles = {old for old, _ in LEGACY}
    seen, order = set(), []
    for old, _new in LEGACY:
        r = sc.get(ps.API, params={"action": "query", "list": "backlinks",
                                   "bltitle": old, "bllimit": "500",
                                   "format": "json"}, timeout=40)
        for b in r.json().get("query", {}).get("backlinks", []):
            t = b["title"]
            if t in legacy_titles or t in seen:
                continue
            if t.startswith("用户:") or t.startswith("User:"):
                continue
            seen.add(t)
            order.append(t)
    return order


def plan(sc, titles):
    """逐页算出需要改的内容：导航块 + 正文旧链接"""
    import push_sec_pages as ps

    new_nav = sec_nav.nav_text()
    jobs = []
    print("%-30s %8s  %s" % ("页面", "正文", "改动"))
    print("-" * 72)
    for title in titles:
        text = ps.page_text(sc, title)
        if not text:
            print("%-30s %8s  %s" % (title[:28], "-", "读取失败，跳过"))
            continue
        new = text
        marks = []

        m = NAV_RE.search(new)
        if m and m.group(0) != new_nav:
            new = new[:m.start()] + new_nav + new[m.end():]
            marks.append("导航 %d→%d 项" % (m.group(0).count("|战斗模式"),
                                            len(sec_nav.NAV_ITEMS)))

        linked = rewrite_links(new)
        if linked != new:
            n = count_links(new)
            new = linked
            marks.append("旧链接 %d 处" % n)

        if not marks:
            print("%-30s %8d  %s" % (title[:28], len(text.encode()), "无需改动"))
            continue
        print("%-30s %8d  %s（%+d 字节）" % (title[:28], len(text.encode()),
                                             "、".join(marks),
                                             len(new.encode()) - len(text.encode())))
        jobs.append((title, new))
    return jobs


def sync(apply=False, delete=False):
    import push_sec_pages as ps

    sc = ps.connect()
    if sc is None:
        print("❌ 没有可用的登录态，已中止。")
        return

    print("\n① 收集引用旧页的页面")
    titles = collect_targets(sc)
    print("   共 %d 个页面" % len(titles))

    print("\n② 替换链接与导航")
    jobs = plan(sc, titles)
    print("-" * 72)
    print("需更新 %d 页" % len(jobs))

    if not apply:
        print("\n演练模式：未写入线上。加 --apply 执行替换。")
        if delete:
            print("（删除旧页也要 --apply，脚本会在替换后询问确认）")
        return

    token = ps.csrf(sc)
    ok = fail = 0
    for title, text in jobs:
        resp = ps.save(sc, title, text, token)
        if "edit" in resp and resp["edit"].get("result") == "Success":
            ok += 1
            print("🚀 %s → rev %s" % (title, resp["edit"].get("newrevid")))
        else:
            fail += 1
            print("❌ %s → %s" % (title, str(resp)[:180]))
    print("\n替换完成：成功 %d，失败 %d" % (ok, fail))

    if not delete:
        print("\n未要求删除旧页。确认引用都改完后，加 --delete 再跑一次。")
        return
    if fail:
        print("⚠️ 有 %d 页替换失败，为避免红链，已跳过删除。" % fail)
        return

    print("\n③ 删除旧页面")
    for old, new in LEGACY:
        print("   %s → 内容已并入 [[%s]]" % (old, new))
    ans = input("确认删除这 %d 个页面？(y/N) " % len(LEGACY)).strip().lower()
    if ans != "y":
        print("已取消删除。")
        return
    for old, _new in LEGACY:
        r = sc.post(ps.API, data={"action": "delete", "format": "json",
                                  "title": old, "token": token,
                                  "reason": "拆分为三档难度页，内容已并入基点档"},
                    timeout=60)
        try:
            j = r.json()
        except Exception:
            print("❌ %s → 响应非 JSON：%s" % (old, r.text[:120]))
            continue
        if "delete" in j:
            print("🗑 %s 已删除（logid %s）" % (old, j["delete"].get("logid", "-")))
        else:
            print("❌ %s → %s" % (old, str(j.get("error", j))[:160]))


if __name__ == "__main__":
    sync(apply="--apply" in sys.argv, delete="--delete" in sys.argv)
