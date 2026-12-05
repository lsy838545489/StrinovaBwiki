# -*- coding: utf-8 -*-
"""push_sec_pages.py — 把生成的 wikitext 推送到 wiki 内容页

不依赖 rookiepy / mwclient：直接从 Firefox 的 cookies.sqlite 读 biligame 域 cookie，
用 cloudscraper 复用登录态，走 MediaWiki 原生 action=edit 接口。

注意点（都踩过）：
  · cookie 必须显式指定 domain=".biligame.com"，否则 requests 认为它不匹配任何域，不会发送；
  · 匿名时 userinfo 会把 IP 当 name 返回，必须看 anon 标记；
  · 大页面（掉落表格 565KB）走 multipart/form-data，比 urlencode 体积小得多。

用法：
    本文件现在主要作为「登录 + 读写页面」的底层库，由 modules_sec/sec_publish.py
    调用（模块四表 / 三档掉落 / 工坊都走那条链路）。
    单独运行时 JOBS 为空，只做一次登录检查：
        python ExportScripts/push_sec_pages.py              # 登录检查
        python ExportScripts/push_sec_pages.py --push 工坊   # 仅当 JOBS 里有对应页时有效
"""

import glob
import io
import os
import sqlite3
import sys
import time

import cloudscraper

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "GameOrganizeData", "data_sec")
API = "https://wiki.biligame.com/klbq/api.php"

JOBS = [
    # 模块四表 / 三档掉落 / 工坊 均已并入 modules_sec/sec_publish.py（main_sec.py 菜单），
    # 本文件只保留 connect / csrf / page_text / save 这几个底层能力。
]

SUMMARY = ("文案整理：清理数据口径与内部编号，统一品质/首领等用词，"
           "补充据点箱与空投，修正配方耗时单位（脚本重跑产出）")


def firefox_profiles():
    base = os.path.join(os.environ.get("APPDATA", ""), "Mozilla", "Firefox", "Profiles")
    return sorted(glob.glob(os.path.join(base, "*", "cookies.sqlite")))


def read_cookies(path):
    uri = "file:%s?immutable=1" % path.replace("\\", "/")
    try:
        con = sqlite3.connect(uri, uri=True)
        rows = con.execute(
            "select host, name, value from moz_cookies "
            "where host like '%biligame.com' or host like '%bilibili.com'").fetchall()
        con.close()
    except Exception as exc:
        print("  ! 读取失败 %s：%s" % (os.path.basename(os.path.dirname(path)), exc))
        return {}
    return {name: value for _host, name, value in rows}


def session_for(cookies):
    sc = cloudscraper.create_scraper(
        browser={"browser": "firefox", "platform": "windows", "desktop": True})
    for k, v in cookies.items():
        sc.cookies.set(k, v, domain=".biligame.com", path="/")
    sc.headers.update({
        "Referer": "https://wiki.biligame.com/klbq/",
        "Origin": "https://wiki.biligame.com",
    })
    return sc


def whoami(sc):
    r = sc.get(API, params={"action": "query", "meta": "userinfo", "format": "json"}, timeout=30)
    ui = r.json().get("query", {}).get("userinfo", {})
    # 只认 anon 标记：这个站的用户名本身可能就是纯数字（5205017），
    # 不能用「名字像 IP」来判断匿名。
    if ui.get("anon") is not None or not ui.get("name"):
        return None
    return ui.get("name")


def connect():
    for path in firefox_profiles():
        prof = os.path.basename(os.path.dirname(path))
        cookies = read_cookies(path)
        if not cookies:
            continue
        sc = session_for(cookies)
        user = whoami(sc)
        if user:
            print("✅ 登录成功：%s（profile %s，%d 个 cookie）" % (user, prof, len(cookies)))
            return sc
        print("  - %s 未登录" % prof)
    return None


def csrf(sc):
    r = sc.get(API, params={"action": "query", "meta": "tokens", "type": "csrf",
                            "format": "json"}, timeout=30)
    return r.json()["query"]["tokens"]["csrftoken"]


def page_text(sc, title):
    r = sc.get(API, params={"action": "query", "prop": "revisions", "rvslots": "main",
                            "rvprop": "content", "titles": title, "format": "json",
                            "formatversion": "2"}, timeout=60)
    pages = r.json().get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return None
    return pages[0]["revisions"][0]["slots"]["main"]["content"]


def save(sc, title, text, token, create=False):
    # multipart：565KB 正文用 urlencode 会膨胀 2~3 倍，multipart 只多一点边界开销
    # create=True 时**完全不传** nocreate：MediaWiki 的布尔参数只要出现就算真，
    # 传 "0" 同样会拦住创建（实测报 missingtitle），不是「关掉」而是「打开」。
    data = {"action": "edit", "format": "json", "title": title,
            "summary": SUMMARY, "token": token, "bot": "1"}
    if not create:
        data["nocreate"] = "1"
    files = {"text": (None, text.encode("utf-8"), "text/plain; charset=utf-8")}
    r = sc.post(API, data=data, files=files, timeout=180)
    return r.json()


def main():
    do_push = "--push" in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith("--")]

    pending = []
    for title, path, keyword in JOBS:
        if only and not any(o in keyword for o in only):
            continue
        if not os.path.exists(path):
            print("⚠️ 产物不存在：%s" % path)
            continue
        text = io.open(path, encoding="utf-8").read()
        pending.append((title, keyword, text))
        print("· %s  ←  %s（%d 字节）"
              % (title, os.path.basename(path), len(text.encode("utf-8"))))

    if not pending:
        print("JOBS 为空：页面推送请走 main_sec.py 菜单（模块 / 掉落 / 工坊）。")
        return

    if not do_push:
        print("\n演练模式：未写入。加 --push 执行。")
        return

    sc = connect()
    if sc is None:
        print("❌ 没有可用的登录态，已中止")
        return

    token = csrf(sc)
    print("🔑 已取得 csrf token")

    for title, _kw, text in pending:
        current = page_text(sc, title)
        if current == text:
            print("⚡ 跳过 %s：线上内容一致" % title)
            continue
        try:
            resp = save(sc, title, text, token)
            if "edit" in resp and resp["edit"].get("result") == "Success":
                rev = resp["edit"].get("newrevid")
                print("🚀 已推送 %s → rev %s（%d 字节，Δ %+d）"
                      % (title, rev, len(text.encode("utf-8")),
                         len(text.encode("utf-8")) - len((current or "").encode("utf-8"))))
            else:
                print("💥 推送失败 %s：%s" % (title, resp))
        except Exception as exc:
            print("💥 推送异常 %s：%s" % (title, exc))
        time.sleep(2)


if __name__ == "__main__":
    main()
