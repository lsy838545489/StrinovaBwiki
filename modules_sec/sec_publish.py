# modules_sec/sec_publish.py
"""PaperMan（搜打撤 / SEC）模式 · 按「用途」归并的生成 → 同步 → 推送流程

线上只有两类消费方式，脚本也按这两类归并，避免一页页手工搬：

  ① MODULE —— [[模块:弦溯战线]] 的 4 个 Data 子页
       物品Data ← SECItem.lua      枪械Data ← SECWeapon.lua
       配件Data ← SECAttachment.lua 防具Data ← SECArmor.lua
     4 张表由 4 个脚本分别产出，但线上是同一个模块的 4 个子页：
     缺一页主模块就会 loadData 失败，所以必须同批生成、同批推送。

  ② WIDGET —— [[Widget:掉落反向查询]] 的数据（MediaWiki 命名空间）
       弦溯战线掉落反向-0..7.json + 弦溯战线掉落反向索引.json
     索引里存着「物品名 → 片号」，分片与索引必须同批更新，
     否则前端按旧索引取到新分片会出现物品张冠李戴。

  ③ WORKSHOP —— [[战斗模式/弦溯战线/工坊]] 的整页 wikitext
       SECWorkshop_wikitext.txt ← SECWorkShop*.json（静态粘贴，不走 Lua 模块）
     页面靠「弦溯战线工坊卡 / 工坊升级行」两张模板渲染，样式改了就一起推，
     否则卡片会掉样式或字段错位。

推送复用 push_sec_pages.py 的 cookie 登录 + action=edit（不依赖账号密码登录）。
默认只到「列出差异 + 二次确认」，输入 y 才真正写线上；
dry_run 时连 main/ 下的本地镜像都不动，只拿 data/ 产物与线上比对。
"""

import json
import os
import shutil
import sys
import time
from datetime import datetime

from modules_sec import sec_nav

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
EXPORT_DIR = os.path.dirname(SCRIPT_DIR)
ROOT = os.path.dirname(EXPORT_DIR)
MAIN_DIR = os.path.join(ROOT, "main")
DATA_DIR = os.path.join(ROOT, "GameOrganizeData", "data_sec")
DATA_LUA_DIR = os.path.join(DATA_DIR, "lua")
DATA_JSON_DIR = os.path.join(DATA_DIR, "json")
DATA_TXT_DIR = os.path.join(DATA_DIR, "txt")

if EXPORT_DIR not in sys.path:
    sys.path.insert(0, EXPORT_DIR)

# ① 模块数据：data/ 产物 → main/Modules 待推副本（文件名里的 __ 会还原成子页 /）
MODULE_JOBS = [
    ("SECItem.lua", "弦溯战线__物品Data.lua", "物品Data"),
    ("SECWeapon.lua", "弦溯战线__枪械Data.lua", "枪械Data"),
    ("SECAttachment.lua", "弦溯战线__配件Data.lua", "配件Data"),
    ("SECArmor.lua", "弦溯战线__防具Data.lua", "防具Data"),
]

# ② 三档难度掉落：每档 = 9 个数据页 + 1 个静态表页 + 1 个图鉴页 + 1 个 Widget
DROP_CFG = {
    "base": {
        "label": "基点", "prefix": "弦溯战线掉落反向",
        "table_file": "SECDrops_base_掉落表.txt",
        "gallery_file": "SECMonsters_掉落图鉴_基点.txt",
        "page": sec_nav.table_page("基点"), "gallery_page": sec_nav.gallery_page("基点"),
        "widget_title": "Widget:掉落反向查询", "widget_file": "掉落反向查询.wikitext",
    },
    "rise": {
        "label": "升变", "prefix": "弦溯战线升变反向",
        "table_file": "SECDrops_rise_掉落表.txt",
        "gallery_file": "SECMonsters_掉落图鉴_升变.txt",
        "page": sec_nav.table_page("升变"), "gallery_page": sec_nav.gallery_page("升变"),
        "widget_title": "Widget:升变掉落反向查询", "widget_file": "升变掉落反向查询.wikitext",
    },
    "peak": {
        "label": "危峰", "prefix": "弦溯战线危峰反向",
        "table_file": "SECDrops_peak_掉落表.txt",
        "gallery_file": "SECMonsters_掉落图鉴_危峰.txt",
        "page": sec_nav.table_page("危峰"), "gallery_page": sec_nav.gallery_page("危峰"),
        "widget_title": "Widget:危峰掉落反向查询", "widget_file": "危峰掉落反向查询.wikitext",
    },
}
DROP_ORDER = ["base", "rise", "peak"]
# 三档页面共用「掉落池」模板的 chip 样式（含 .sec-drop-chip--ex 高亮）
DROP_TEMPLATE_TITLE = "模板:弦溯战线掉落池"
DROP_TEMPLATE_FILE = "弦溯战线掉落池.wikitext"
# 晶源体/容器卡模板：同样带一份 .sec-qN 色阶，与掉落池模板必须同批改
DROP_CARD_TEMPLATE_TITLE = "模板:弦溯战线掉落卡"
DROP_CARD_TEMPLATE_FILE = "弦溯战线掉落卡.wikitext"

# ③ 工坊：整页产物直接取自 data/（与掉落表格/图鉴同口径，不做 main/ 镜像），
# 两张模板则取自 main/Templates —— 它们是手工维护的样式真源。
WORKSHOP_PAGE = "战斗模式/弦溯战线/工坊"
WORKSHOP_FILE = "SECWorkshop_wikitext.txt"
WORKSHOP_TEMPLATES = [
    ("模板:弦溯战线工坊卡", "弦溯战线工坊卡.wikitext"),
    ("模板:弦溯战线工坊升级行", "弦溯战线工坊升级行.wikitext"),
]


def drop_reverse_pages(key):
    prefix = DROP_CFG[key]["prefix"]
    return ["%s-%d.json" % (prefix, i) for i in range(8)] + ["%s索引.json" % prefix]


def module_title(dst_name):
    """模块文件名 → 页面标题：弦溯战线__物品Data.lua → 模块:弦溯战线/物品Data"""
    name = os.path.splitext(dst_name)[0].replace("__", "/")
    return "模块:" + name


def widget_title(name):
    """MediaWiki 页标题保留 .json 后缀（与 wiki_sync 的 ext_by_title 一致）"""
    return "MediaWiki:" + name


def module_jobs():
    """[(标题, data 产物, main 本地镜像)]"""
    return [(module_title(dst), os.path.join(DATA_LUA_DIR, src),
             os.path.join(MAIN_DIR, "Modules", dst))
            for src, dst, _label in MODULE_JOBS]


def drop_jobs(keys):
    """[(档, 标题, data 产物, main 本地镜像)]：分片、静态页、Widget 三类"""
    jobs = []
    for key in keys:
        cfg = DROP_CFG[key]
        for name in drop_reverse_pages(key):
            jobs.append((key, "MediaWiki:" + name,
                         os.path.join(DATA_JSON_DIR, name),
                         os.path.join(MAIN_DIR, "MediaWiki", name)))
        jobs.append((key, cfg["page"],
                     os.path.join(DATA_TXT_DIR, cfg["table_file"]), None))
        jobs.append((key, cfg["widget_title"],
                     os.path.join(MAIN_DIR, "Widget", cfg["widget_file"]), None))
    return jobs


def _backup_dir(tag):
    base = os.path.join(os.path.expanduser("~"), ".sec_publish_backup",
                        "%s_%s" % (tag, datetime.now().strftime("%Y%m%d_%H%M%S")))
    os.makedirs(base, exist_ok=True)
    return base


def _sync_into_main(src, dst, backup):
    """data/ 产物 → main/ 本地镜像；旧镜像先备份。返回 (是否变化, 旧字节, 新字节)"""
    if not os.path.exists(src):
        print("  ⚠️ 产物不存在：%s" % src)
        return False, 0, 0
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    old_size = os.path.getsize(dst) if os.path.exists(dst) else 0
    if os.path.exists(dst):
        shutil.copy2(dst, os.path.join(backup, os.path.basename(dst)))
        with open(src, "rb") as f1, open(dst, "rb") as f2:
            if f1.read() == f2.read():
                return False, old_size, os.path.getsize(src)
    shutil.copy2(src, dst)
    return True, old_size, os.path.getsize(src)


def _kb(n):
    return "%.1f KB" % (n / 1024.0)


def _is_json_page(title):
    """MediaWiki 命名空间下的 .json 页走 JSON 内容模型"""
    return title.startswith("MediaWiki:") and title.endswith(".json")


def _same_page(title, online, local):
    """判断线上与本地是否等价。

    两道规范化，都是实测踩出来的：

    1. **换行**：MediaWiki 保存时把 CRLF 规范成 LF，并**去掉文末换行**。本地
       `main/` 下的模板、Widget 以及产物 txt 若保留 CRLF + 结尾 `\n`，每页会大出
       「行数 + 1」个字节，比对永远不等 —— 模板 6.4→6.6 KB、Widget 32.1→32.8 KB、
       表页 +0.4 KB、图鉴 +0.8 KB 全是这个原因。
    2. **JSON 重序列化**：JSON 内容模型页会被重新写一遍，实测
       `8.140000040700001e-05` 存成 `…e-5`，所以这类页再做一次语义比较。
    """
    norm_o = (online or "").replace("\r\n", "\n").rstrip("\n")
    norm_l = local.replace("\r\n", "\n").rstrip("\n")
    if norm_o == norm_l:
        return True
    if not _is_json_page(title):
        return False
    try:
        return json.loads(norm_o) == json.loads(norm_l)
    except Exception:          # noqa: BLE001 — 解析失败就退回字节判定
        return False


def _signed_kb(n):
    if n == 0:
        return "0 KB"
    return "%+.1f KB" % (n / 1024.0)


def _retry(fn, *args, tries=3, gap=3.0, **kwargs):
    """bwiki 会在连续请求时偶发返回 HTML（反爬），重试几次即可恢复。"""
    last = None
    for i in range(tries):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:      # noqa: BLE001 — 需要兜住 JSON/网络各类异常
            last = exc
            if i < tries - 1:
                time.sleep(gap)
    raise last


def push_pages(items, summary, dry_run=False, assume_yes=False):
    """items = [(页面标题, 待推文件的读取路径)]；逐页比对后按需推送。"""
    import push_sec_pages as ps

    items = [(t, p) for t, p in items if os.path.exists(p)]
    if not items:
        print("没有可推送的文件。")
        return False

    sc = ps.connect()
    if sc is None:
        print("❌ 没有可用的登录态（需要 Firefox 已登录 bwiki），已中止。")
        return False

    pending, same = [], 0
    print("\n%-38s %10s %10s %12s" % ("页面", "线上", "本地", "变化"))
    print("-" * 74)
    for title, path in items:
        local = open(path, encoding="utf-8", newline="").read()
        try:
            online = _retry(ps.page_text, sc, title)
        except Exception as exc:      # noqa: BLE001
            print("%-38s 读取失败：%s" % (title[:38], exc))
            continue
        time.sleep(0.4)
        lb, ob = len(local.encode()), len((online or "").encode())
        if _same_page(title, online, local):
            same += 1
            print("%-38s %10s %10s %12s" % (title[:38], _kb(ob), _kb(lb), "一致"))
            continue
        pending.append((title, local, online is None))
        print("%-38s %10s %10s %12s"
              % (title[:38], _kb(ob) if online is not None else "（新建）",
                 _kb(lb), _signed_kb(lb - ob)))

    print("-" * 74)
    print("需推送 %d 页｜内容一致 %d 页" % (len(pending), same))
    if not pending:
        return True
    if dry_run:
        print("\n演练模式：未写入线上。")
        return True
    if not assume_yes:
        ans = input("\n以上 %d 页将覆盖线上内容，确认推送？[y/N] " % len(pending)).strip().lower()
        if ans not in ("y", "yes", "是"):
            print("已取消，线上未改动。")
            return False

    # token 必须在比对完成之后才取：三档全推 37 页比对要跑一两分钟，
    # 提前取的 token 到写入时已被服务端作废（实测全部 badtoken）。
    try:
        token = _retry(ps.csrf, sc)
    except Exception as exc:          # noqa: BLE001
        print("❌ 取 csrf token 失败（可能被反爬拦截）：%s" % exc)
        return False

    ok = fail = 0
    for title, local, is_new in pending:
        resp, sc, token = _save_retry(ps, sc, title, local, token, is_new)
        if "edit" in resp and resp["edit"].get("result") == "Success":
            ok += 1
            print("🚀 %s → rev %s%s" % (title, resp["edit"].get("newrevid"),
                                        "（新建）" if is_new else ""))
        else:
            fail += 1
            print("💥 %s 失败：%s" % (title, str(resp)[:200]))
        time.sleep(1.2)
    print("\n推送完成：成功 %d｜失败 %d" % (ok, fail))
    return fail == 0


def _save_retry(ps, sc, title, text, token, is_new, attempts=3):
    """写页失败时重取 token（必要时重新登录）再试。

    MediaWiki 的 csrf token 会随会话轮换失效，`bot=1` 的批量写入更容易触发，
    表现是整批 badtoken。这里按页兜住，不必整批重跑。
    返回 (resp, sc, token)，成功时 resp 里含 edit。
    """
    resp = {}
    for i in range(attempts):
        try:
            resp = ps.save(sc, title, text, token, create=is_new)
        except Exception as exc:      # noqa: BLE001
            resp = {"error": {"code": "network", "info": str(exc)}}
        if "edit" in resp:
            return resp, sc, token
        code = (resp.get("error") or {}).get("code", "")
        if code not in ("badtoken", "notloggedin", "assertuserfailed", "network"):
            return resp, sc, token
        time.sleep(1.5)
        try:
            if i >= 1:                # 连续两次失败：会话可能已掉，重新登录
                sc = ps.connect() or sc
            token = ps.csrf(sc)
        except Exception:             # noqa: BLE001
            time.sleep(3)
    return resp, sc, token


def _run(jobs, tag, summary, dry_run, assume_yes):
    if dry_run:
        # 演练不碰 main/ 镜像：直接用 data/ 产物与线上比，标题仍按页面规则算
        print("\n（演练：不更新 main/ 本地镜像，直接比对 data/ 产物）")
        return push_pages([(t, src) for t, src, _dst in jobs], summary,
                          dry_run=True, assume_yes=assume_yes)

    backup = _backup_dir(tag)
    print("\n同步到 main/%s：" % ("Modules" if tag == "module" else "MediaWiki"))
    for _title, src, dst in jobs:
        changed, old, new = _sync_into_main(src, dst, backup)
        print("  %-18s %s  %s → %s" % (os.path.basename(dst),
                                       "已更新" if changed else "无变化",
                                       _kb(old), _kb(new)))
    print("旧镜像备份：%s" % backup)
    return push_pages([(t, dst) for t, _src, dst in jobs], summary,
                      dry_run=dry_run, assume_yes=assume_yes)


# ────────────────────────── ① 模块数据 ──────────────────────────
def export_module_data(dry_run=False, assume_yes=False):
    """物品/枪械/配件/防具四张表：生成 → 同步 → 推送 4 个子页"""
    from modules_sec.generate_sec_items import export_sec_items_data
    from modules_sec.generate_sec_weapons import export_sec_weapon_data
    from modules_sec.generate_sec_attachments import export_sec_attachment_data
    from modules_sec.generate_sec_armor import export_sec_armor_data

    print("\n===== 【模块】模块:弦溯战线 · 数据生成 =====")
    for fn in (export_sec_items_data, export_sec_weapon_data,
               export_sec_attachment_data, export_sec_armor_data):
        fn()

    return _run(module_jobs(), "module",
                "Bot：重生成搜打撤物品/枪械/配件/防具数据（脚本产出）",
                dry_run, assume_yes)


# ────────────────────────── ② 三档掉落 ──────────────────────────
def export_drops_data(keys=None, dry_run=False, assume_yes=False):
    """三档难度掉落（基点/升变/危峰）一条链路推完。

    每档 12 页：8 分片 + 索引 + 静态表页 + 图鉴页 + Widget，外加共用的掉落池样式模板
    （三档全推 = 12×3 + 1 = 37 页）。
    为什么成组：分片与索引必须同批更新（索引存物品名→片号），
    静态页与 Widget 也要跟着同一份数据走，否则三档之间对不上。

    为什么带上模板：新增/专属高亮靠 .sec-drop-chip--ex，样式在「弦溯战线掉落池」
    模板里统一注入；不带这一页，表里的金色描边不会生效。
    """
    from modules_sec.generate_sec_drops import export_difficulty_data
    from modules_sec.generate_sec_monsters import export_gallery

    keys = list(keys or DROP_ORDER)
    print("\n===== 【掉落】%s难度掉落表 + 掉落图鉴 + 反向查询 · 数据生成 ====="
          % "、".join(DROP_CFG[k]["label"] for k in keys))
    for key in keys:
        export_difficulty_data(key)
    print("\n----- 掉落图鉴 -----")
    for key in keys:
        export_gallery(DROP_CFG[key]["label"])

    if not dry_run:
        backup = _backup_dir("drops")
        print("\n同步到 main/MediaWiki：")
        for key in keys:
            for name in drop_reverse_pages(key):
                src = os.path.join(DATA_JSON_DIR, name)
                dst = os.path.join(MAIN_DIR, "MediaWiki", name)
                changed, old, new = _sync_into_main(src, dst, backup)
                print("  %-34s %s  %s → %s" % (name, "已更新" if changed else "无变化",
                                               _kb(old), _kb(new)))
        print("旧镜像备份：%s" % backup)

    # 两张样式模板都要一起比：掉落池（分组标签）与掉落卡（晶源体/容器卡）各有一份
    # .sec-qN 色阶定义，改一处不改另一处就会出现同一页里两种颜色。
    items = [(DROP_TEMPLATE_TITLE,
              os.path.join(MAIN_DIR, "Templates", DROP_TEMPLATE_FILE)),
             (DROP_CARD_TEMPLATE_TITLE,
              os.path.join(MAIN_DIR, "Templates", DROP_CARD_TEMPLATE_FILE))]
    for key in keys:
        cfg = DROP_CFG[key]
        items.append((cfg["widget_title"],
                      os.path.join(MAIN_DIR, "Widget", cfg["widget_file"])))
    mediawiki = DATA_JSON_DIR if dry_run else os.path.join(MAIN_DIR, "MediaWiki")
    for key in keys:
        for name in drop_reverse_pages(key):
            items.append(("MediaWiki:" + name, os.path.join(mediawiki, name)))
    for key in keys:
        cfg = DROP_CFG[key]
        items.append((cfg["page"], os.path.join(DATA_TXT_DIR, cfg["table_file"])))
        items.append((cfg["gallery_page"], os.path.join(DATA_TXT_DIR, cfg["gallery_file"])))

    return push_pages(items, "Bot：%s难度掉落表、掉落图鉴与反向查询（脚本产出）"
                      % "、".join(DROP_CFG[k]["label"] for k in keys),
                      dry_run=dry_run, assume_yes=assume_yes)


# ────────────────────────── ③ 工坊 ──────────────────────────
def workshop_jobs():
    """[(标题, 待推文件)]：两张渲染模板 + 工坊页。

    顺序不能反：页面先推、模板还是旧的，新加的卡片字段会被旧模板静默丢弃
    （卡片缺图标 / 缺档位 / 掉样式）。与掉落链路「模板 → Widget → 数据 → 页面」同理。
    """
    jobs = [(title, os.path.join(MAIN_DIR, "Templates", name))
             for title, name in WORKSHOP_TEMPLATES]
    jobs.append((WORKSHOP_PAGE, os.path.join(DATA_TXT_DIR, WORKSHOP_FILE)))
    return jobs


def export_workshop_data(dry_run=False, assume_yes=False):
    """工坊页：生成 → 比对 → 推送。

    页面为整页静态 wikitext（六段），一次重跑即可整页替换；
    两张模板只在样式动过时才需要推，比对阶段会自己跳过一致的页。
    """
    from modules_sec.generate_sec_workshop import main as build_workshop

    print("\n===== 【工坊】战斗模式/弦溯战线/工坊 · 数据生成 =====")
    build_workshop()

    return push_pages(workshop_jobs(),
                      "Bot：重生成弦溯战线工坊页（脚本产出）",
                      dry_run=dry_run, assume_yes=assume_yes)


# 兼容旧入口：等价于只跑基点
def export_widget_data(dry_run=False, assume_yes=False):
    return export_drops_data(["base"], dry_run=dry_run, assume_yes=assume_yes)


if __name__ == "__main__":
    print("请通过 main_sec.py 的菜单调用；也可在代码里直接调用：")
    print("  export_module_data()   —— 模块:弦溯战线 四张 Data 表")
    print("  export_drops_data()    —— 三档掉落表 + 图鉴 + 反向查询")
    print("  export_workshop_data() —— 战斗模式/弦溯战线/工坊 整页")
