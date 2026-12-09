import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, system
from toolbox_app.core import save_config
from toolbox_app.registry import TOOLS
from toolbox_app.tools import cyoc as ct, writing_archive as wa
core.DATA_DIR = Path(tempfile.mkdtemp())
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
F = Path(__file__).parent / "fixtures"
INDEX, CATS, STORY = (F / "wc_index.json").read_text(), (F / "wc_categories.json").read_text(), (F / "wc_story.html").read_text(encoding="utf-8")
rows = wa.parse_index(INDEX)
check("the index is read", len(rows) == 300 and rows[0]["lastmod_s"] == "2025-06-30" and rows[0]["chapters"] == 130 and rows[0]["created_s"] == "2005-08-11", rows[0])
r = wa.filter_rows(rows, "", sort="chapters", desc=True); check("most chapters first", r[0]["chapters"] == max(x["chapters"] for x in rows) and r[0]["chapters"] >= r[1]["chapters"] >= r[2]["chapters"])
r = wa.filter_rows(rows, "", sort="chapters", desc=False); check("fewest chapters first", r[0]["chapters"] <= r[1]["chapters"])
r = wa.filter_rows(rows, "", sort="lastmod", desc=True); check("last updated, newest first", all(r[i]["lastmod"] >= r[i + 1]["lastmod"] for i in range(len(r) - 1)))
r = wa.filter_rows(rows, "", sort="lastmod", desc=False); check("last updated, oldest first", all(r[i]["lastmod"] <= r[i + 1]["lastmod"] for i in range(len(r) - 1)))
r = wa.filter_rows(rows, "giantess-pan"); check("search ignores spaces, dashes and case", any(x["id"] == "1001178" for x in r) and len(r) < 10, len(r))
cats = wa.compile_categories(CATS); check("the categories are read", len(cats) == 17 and "Vore" in cats)
r = wa.filter_rows(rows, only=cats["Vore"]); check("a category keeps its stories", len(r) < len(rows) and all(wa.in_category(x, cats["Vore"]) for x in r))
r2 = wa.filter_rows(rows, hide=cats["Vore"]); check("hiding a category drops them", len(r) + len(r2) == len(rows))
title, start, ch, url = wa.parse_story(STORY)
check("a story is turned into chapters", title == "Giantess Pan" and start == "Intro" and len(ch) == 94 and url.endswith("/item_id/1001178"), (title, start, len(ch)))
check("the intro leads to the first chapter", ch["Intro"]["choices"] == [{"label": "Begin the story", "to": "1"}] and ch["1"]["parent"] == "Intro")
check("choices lead to the chapter with the parent's address plus the number", [c["to"] for c in ch["1"]["choices"]] == ["", "12", "13", "14"] and ch["12"]["parent"] == "1", ch["1"]["choices"])
check("html becomes plain text", "<" not in ch["1"]["text"] and ch["1"]["text"].startswith("First off"))
# a chapter that contains the words "</script>" (some do) must not cut the story's data short
import json as _j
_data = {"info": {"title": "T", "source_url": "https://x/1"}, "chapters": {"Intro": {"title": "I", "content": "<p>a</p><script>x</script><span>b</span>", "choices": ["go"]}, "1": {"title": "One", "content": "hi", "choices": []}}}
_page = '<html><script>var a=1;</script><script id="embedded-story-data" type="application/json">' + _j.dumps(_data) + '</script><script>var z=2;</script></html>'
_t, _s, _c, _u = wa.parse_story(_page); check("a chapter holding </script> still reads", len(_c) == 2 and "b" in _c["Intro"]["text"], _c)
try: wa.parse_story("<html></html>"); check("a page without the story is refused", False)
except wa.ArchiveError: check("a page without the story is refused", True)
# the tab
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
app = launcher.Launcher(root); pump(.5)
system.set_setting("secret_cyoc", True)
entry = [e for e in TOOLS if e["name"] == "CYOC reader"][0]
asked = []
def fake_text(url):
    asked.append(url)
    if url == wa.INDEX_URL: return INDEX
    if url == wa.CATEGORIES_URL: return CATS
    raise OSError("unexpected " + url)
wa.WritingTab.fetch_text = staticmethod(fake_text)
story_asked = []
wa.ArchiveReader.fetch_story = staticmethod(lambda sid: (story_asked.append(sid), STORY)[1])
ct.CyocTool.confirm = staticmethod(lambda p, t, m: True)
ct.CyocTool.fetch = staticmethod(lambda u: (_ for _ in ()).throw(OSError("no network")))
wa.WritingTab.inform = staticmethod(lambda p, t, m: None)
app.open_entry(entry); pump(1.0, lambda: app.tool is not None)
t = app.tool
check("the reader has a CYOC tab and a Writing.com tab", [t.main_tabs.tab(i, "text") for i in range(2)] == ["CYOC", "Writing.com"])
t.main_tabs.select(t.writing_page); pump(.8)
w = t.writing
check("the story list is fetched the first time and saved", asked[:2] == [wa.INDEX_URL, wa.CATEGORIES_URL] and (core.DATA_DIR / "writing_archive" / "index.json").exists() and len(w.rows) == 300, asked)
check("the grid shows the newest updated first", len(w.grid.get_children()) == 100 and w.sort_box.get() == "Last updated (newest)")
check("the grid has the columns of the archive's", [w.grid.heading(c, "text") for c in w.grid["columns"]] == ["Story", "Author", "Chapters", "Created", "Last updated"])
w.sort_box.set("Chapters (most)"); w.sort_box.event_generate("<<ComboboxSelected>>"); pump(.2)
top = w.grid.get_children()[0]; check("sorting by chapters", int(w.grid.set(top, "chapters")) == max(x["chapters"] for x in rows), w.grid.set(top))
w.sort_by_heading("lastmod"); pump(.1); check("clicking the Last updated heading sorts by it", w.current_sort()[1] == "lastmod" and w.current_sort()[2] is True)
w.sort_by_heading("lastmod"); pump(.1); check("and again turns it round", w.current_sort() == wa.SORTS[1])
w.search_var.set("giantess pan"); pump(.8, lambda: len(w.grid.get_children()) < 10); check("typing searches", "1001178" in w.grid.get_children() and len(w.grid.get_children()) < 10)
w.search_var.set(""); pump(.6, lambda: len(w.grid.get_children()) == 100)
w.only_box.set("Vore"); w.only_box.event_generate("<<ComboboxSelected>>"); pump(.2); check("the category filter works", 0 < len(w.view) < 300, len(w.view))
w.only_box.set("Any"); w.only_box.event_generate("<<ComboboxSelected>>"); pump(.2)
w.next_btn.invoke(); check("the pager goes to the next page", w.page == 1 and len(w.grid.get_children()) == 100)
w.turn(-1)
w.search_var.set("1001178"); pump(.6, lambda: len(w.grid.get_children()) == 1); w.grid.selection_set("1001178")
check("a story is read: fetched once, saved, shown from its intro", w.open_selected() and pump(2, lambda: w.reader.cid == "Intro") and story_asked == ["1001178"] and w.reader.sid == "wc:1001178" and w.tabs.select() == str(w.read_page), (story_asked, w.reader.sid, w.reader.cid))
rd = w.reader
check("its text and its clickable choice are in the text", "Begin the story" in rd.text.get("1.0", "end") and rd.choice_targets == ["1"])
rd.open_chapter("1"); pump(.3)
body = rd.text.get("1.0", "end")
check("chapters whose choice was never archived are shown without a link", "You (Growth)  (not available)" in body and rd.choice_targets == ["", "12", "13", "14"], rd.choice_targets)
rd.open_chapter("12"); pump(.3); check("the way on works", rd.cid == "12" and rd.history[-1] == "1")
check("the tree is nested", rd.tree.parent("12") == "1" and rd.tree.parent("1") == "Intro")
check("kept apart from the CYOC library, no 'Download all' for a story that is whole", "wc:1001178" in rd.lib.ids() and "wc:1001178" not in t.lib.ids() and not rd.dl_all_btn.winfo_ismapped())
n = len(story_asked); w.grid.selection_set("1001178"); w.open_selected(); pump(.5)
check("a story that is saved isn't fetched again", len(story_asked) == n)
rd.lib.erase_chapters(); rd.open_story("wc:1001178"); pump(2, lambda: rd.story is not None and rd.story.chapters and rd.cid)
check("after erasing the saved chapters it is fetched again", len(story_asked) == n + 1 and rd.cid and len(rd.story.chapters) == 94, (story_asked, rd.cid))
check("find stories goes to the search tab", rd.add_story() and w.tabs.select() == str(w.find_page))
w.fetch_text = staticmethod(lambda url: (_ for _ in ()).throw(OSError("offline")))
w.refresh_index(); pump(1, lambda: not w._getting); check("offline: the saved list is kept and it says so", len(w.rows) == 300 and "saved list" in w.note.cget("text"), w.note.cget("text"))
app.show_menu(); pump(.3)
print("FAILS:", fails); sys.exit(1 if fails else 0)
