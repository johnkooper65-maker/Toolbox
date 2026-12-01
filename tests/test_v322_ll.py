import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import core, modmgr_engine as me
tmp = Path(tempfile.mkdtemp()); core.DATA_DIR = tmp / "data"
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
FX = Path(__file__).parent / "fixtures"
page = (FX / "ll_file_page.html").read_text(encoding="utf-8")      # parts of a real LoversLab file page (JSON-LD, version title)
rows = (FX / "ll_index_rows.html").read_text(encoding="utf-8")     # rows of the real LoversLab forums index

check("version from versionTitle (real page)", me.ll_page_version(page) == "1.6", me.ll_page_version(page))
check("version from JSON-LD alone", me.ll_page_version(page.replace("data-role='versionTitle'", "data-role='x'")) == "1.6")
check("old marker still works", me.ll_page_version("<span data-role='versionNumber'>2.3</span>") == "2.3")
check("text fallback", me.ll_page_version("<p>Version 4.1 out now</p>") == "4.1")
check("no version -> empty", me.ll_page_version("<p>nothing</p>") == "")
info = me.ll_page_info(page)
check("info size", info["size"] == "580.95 MB", info["size"])
check("info updated", info["updated"].startswith("2025-12-18"), info["updated"])
check("info images", len(info["images"]) >= 3 and all(u.startswith("http") for u in info["images"]), info["images"][:2])
check("info notes", "compatibility" in info["notes"].lower(), info["notes"][:60])
check("update detected", me.check_update({"source": "loverslab", "url": "u", "version": "1.5"}, lambda u: page)["state"] == "update")
check("same version ok", me.check_update({"source": "loverslab", "url": "u", "version": "1.6"}, lambda u: page)["state"] == "ok")
check("older site version is not an update", me.check_update({"source": "loverslab", "url": "u", "version": "2.0"}, lambda u: page)["state"] == "ok")
items = me.ll_listing_items(rows)
check("index rows found", len(items) == 4, len(items))
check("row names unescaped", items[0]["name"] == "Frickbear's 3 Glamrock Chica NSFW Mod", items[0]["name"])
check("row ids/urls", items[0]["id"] == "ll53251" and items[0]["url"].endswith("53251-frickbears-3-glamrock-chica-nsfw-mod/"))
check("row author", items[0]["author"] == "LoversLab / GGnotY", items[0]["author"])
check("row downloads", items[0]["likes"] == 36, items[0]["likes"])
check("row thumbnails belong to their row", "3db05eb829dc364e7d50f05d7d4e73e4" in items[0]["thumb"] and "242c33a083cfd404aa8b06c02e75b276" in items[1]["thumb"])
check("ampersand name", me.ll_listing_items(rows.replace("Frickbear&#039;s 3 Dee Dee NSFW Mod</a>", "Steel &amp; Chain</a>"))[1]["name"] == "Steel & Chain")
# browse falls back to the row layout
me.fetch = lambda url, timeout=30: rows.encode("utf-8")
r = me.ll_browse("anything")
check("ll_browse falls back to rows", r["total"] == 4, r)
# log + redaction
me.mm_log("download https://x/?do=download&csrfKey=SECRET123 for user@example.com ips4_member_id=4455667")
txt = me.mm_log_path().read_text(encoding="utf-8")
check("log written", "download" in txt)
check("log has no private data", "SECRET123" not in txt and "user@example.com" not in txt and "4455667" not in txt, txt)
p = me.mm_dump("loverslab-files.html", "<a href='?csrfKey=ABCDEF99'>x</a>")
check("dump kept and redacted", p and p.exists() and "ABCDEF99" not in p.read_text(encoding="utf-8"))
for i in range(3000):
    me.mm_log("line %d " % i + "x" * 100)
check("log trimmed", me.mm_log_path().stat().st_size < me.MM_LOG_LIMIT + 1000)
print("FAILS:", ", ".join(fails) or "none")
