import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, achievements, killswitch as ks, system, cyoc_engine as ce, webembed
from toolbox_app.core import save_config
from toolbox_app.registry import TOOLS
from toolbox_app.tools import cyoc as ct
core.DATA_DIR = Path(tempfile.mkdtemp())
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
app = launcher.Launcher(root); pump(.5)
entry = [e for e in TOOLS if e["name"] == "CYOC reader"][0]
check("the tool is hidden at first", not app.adult_allowed(entry) and entry not in app.ordered_tools())
# the code in the password prompt
def code_prompt(text):
    import toolbox_app.killswitch as K
    done = []
    orig = K.tk.Toplevel
    root.after(300, lambda: [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1])
    return None
achievements.run_hidden("nope"); check("an unknown action does nothing", not app.adult_allowed(entry))
check("wrong words are not codes", achievements.hidden_code("transf0rm") is None and achievements.hidden_code("Transform") is None and achievements.hidden_code("") is None)
check("the codes are found (spaces around are ignored)", achievements.hidden_code("Transf0rm") == "cyoc" and achievements.hidden_code("  RESET ") == "pickaxe")
# drive the real prompt
opened = []
def type_code(code):
    def go():
        dlg = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        entries = []
        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, tk.Entry): entries.append(c)
                walk(c)
        walk(dlg); entries[0].insert(0, code); entries[0].event_generate("<Return>")
    root.after(250, go)
type_code("Transf0rm"); r = ks.ask_password(root, app.apply_theme)
check("the prompt returns False for a hidden code (no admin window)", r is False)
pump(.5)
check("the code opens the tool", app.adult_allowed(entry) and entry in app.ordered_tools() and system.get_setting("secret_cyoc", False))
check("and it stays opened after a restart of the settings", core.load_config()["settings"]["secret_cyoc"] is True)

# ---- the tool, with stored pages
U = "https://www.cyoc.net/interactives/chapter_%d.html"
def page(title, paras, links):
    return (f"<html><head><title>{title} | CYOC</title></head><body><h1>{title}</h1><div class='s'>" + "".join(f"<p>{p}</p>" for p in paras) +
            "</div><div>" + "".join(f'<a href="chapter_{n}.html">{t}</a><br>' for n, t in links) + "</div></body></html>")
LONG = ["This is a long paragraph of the story that keeps going so that the page needs scrolling. " * 6] * 30
PAGES = {9228: page("Chapter One", LONG, [(2, "Open the door"), (3, "Run away")]),
         2: page("The Door", ["Behind the door is a room full of mirrors."], [(9228, "Back"), (4, "Break a mirror")]),
         3: page("Running", ["You run until you are out of breath."], []),
         4: page("Seven years", ["Bad luck follows. The end."], [])}
asked = []
def fetch(url):
    asked.append(url); n = int(url.rsplit("_", 1)[1].split(".")[0])
    if n not in PAGES: raise OSError("not found")
    return PAGES[n]
ct.CyocTool.fetch = staticmethod(fetch)
answers = {"confirm": True, "text": None, "address": None}
ct.CyocTool.confirm = staticmethod(lambda p, t, m: answers["confirm"])
ct.CyocTool.ask_text = staticmethod(lambda p, t, m, i="": answers["text"])
ct.CyocTool.ask_address = staticmethod(lambda p: answers["address"])
informs = []; ct.CyocTool.inform = staticmethod(lambda p, t, m: informs.append(m))
opened_urls = []; ct.CyocTool.open_browser = staticmethod(opened_urls.append)
app.open_entry(entry); pump(1.0, lambda: app.tool is not None and len(app.tool.story.chapters) >= 1)
t = app.tool
check("the story from chapter 9228 is in the library, the first chapter shown", t.lib.ids() == ["cyoc:9228"] and t.cid == "9228" and t.title_label.cget("text") == "Chapter One", (t.lib.ids(), t.cid))
pump(1.0)
check("only the first chapter was downloaded: nothing else is fetched by itself", sorted(t.story.chapters) == ["9228"] and len(asked) == 1 and not hasattr(t, "download_all") and not hasattr(t, "dl_btn"), (sorted(t.story.chapters), asked))
check("the chapters that are linked to are listed already, named by their choice, marked as not downloaded", list(t.tree.get_children()) == ["9228", "2", "3"] and "Open the door" in t.tree.item("2", "text") and "↧" in t.tree.item("2", "text") and "↧" not in t.tree.item("9228", "text"), [t.tree.item(c, "text") for c in t.tree.get_children()])
check("the progress line says what is saved", "Read 0 of 1 saved chapters" in t.progress_label.cget("text") and "2 more not opened yet" in t.progress_label.cget("text"), t.progress_label.cget("text"))
t.tree.selection_set("3"); pump(1.0, lambda: t.cid == "3")
check("picking a not yet downloaded chapter in the list downloads just that one and shows it", t.cid == "3" and sorted(t.story.chapters) == ["3", "9228"] and len(asked) == 2 and "↧" not in t.tree.item("3", "text"), (t.cid, sorted(t.story.chapters), asked))
for cid in ("2", "4", "9228"):                                    # the reader goes along the story
    t.open_chapter(cid); pump(.8, lambda c=cid: t.cid == c and c in t.story.chapters)
check("every visited chapter was downloaded once and nothing more", sorted(t.story.chapters) == ["2", "3", "4", "9228"] and len(asked) == 4, (sorted(t.story.chapters), asked))
pump(.6)
check("all four chapters are in the list, in story order", [c for c in t.tree.get_children()] == ["9228", "2", "4", "3"], t.tree.get_children())
check("the list shows nesting and titles", t.tree.item("2", "text").startswith("   ") and "The Door" in t.tree.item("2", "text") and "Seven years" in t.tree.item("4", "text"))
check("choices are buttons", [b.cget("text") for b in t.choice_box.winfo_children()] == ["Open the door", "Run away"], [b.cget("text") for b in t.choice_box.winfo_children()])
check("the Back link is the way up, not a choice", t.story.chapters["2"]["parent"] == "9228")
# reading
t.history.clear(); asked.clear(); t.choice_box.winfo_children()[0].invoke(); pump(.3)
check("a choice opens the next chapter", t.cid == "2" and "mirrors" in t.text.get("1.0", "end") and not asked)
check("the way back and up", t.go_previous() and t.cid == "9228" and t.go_up() is False and t.history == [])
t.open_chapter("2"); check("up goes to the chapter before", t.go_up() and t.cid == "9228")
# fully read: a short chapter fits the window, so it is read once it has been on screen
t.open_chapter("3"); pump(READ := 1.8)
check("a short chapter counts as read after being shown", "3" in t.lib.read_set(t.sid) and t.tree.item("3", "text").startswith("   ✓") or t.tree.item("3", "text").startswith("✓"), t.tree.item("3", "text"))
t.open_chapter("9228"); pump(1.8)
check("a long one is not read until scrolled to the end", "9228" not in t.lib.read_set(t.sid) and t.text.yview()[1] < .5, t.text.yview())
t.text.yview_moveto(1.0); pump(2.0)
check("scrolled to the end: read", "9228" in t.lib.read_set(t.sid))
check("progress line", "Read 2 of 4" in t.progress_label.cget("text"), t.progress_label.cget("text"))
check("the read mark shows on the choice buttons too", t.choice_box.winfo_children()[1].cget("text").startswith("✓ ") or t.choice_box.winfo_children()[0].cget("text").startswith("✓ "), [b.cget("text") for b in t.choice_box.winfo_children()])
t.toggle_read(); check("mark as unread by hand", "9228" not in t.lib.read_set(t.sid) and t.buttons["read"].cget("text") == "✓ Mark read")
t.toggle_read(); check("and read again", "9228" in t.lib.read_set(t.sid))
# next unread / unread only
check("next unread skips what is read", t.go_next_unread() and t.cid == "2", t.cid)
t.unread_var.set(True); t.fill_chapters(); check("'unread only' hides read chapters", "3" not in t.tree.get_children() and "9228" not in t.tree.get_children() and "2" in t.tree.get_children(), t.tree.get_children())
t.unread_var.set(False); t.filter_var.set("mirror"); t.fill_chapters(); pump(.1); check("the filter searches titles and text", list(t.tree.get_children()) == ["2"], t.tree.get_children())
t.filter_var.set(""); t.fill_chapters()
# favourite + bookmark
t.open_chapter("4"); t.toggle_fav(); check("favourite marks the row and fills the Favorites tab", "★" in t.tree.item("4", "text") and t.favs_list.size() == 1 and t.buttons["fav"].cget("text") == "★ Favorite")
t.favs_list.selection_set(0); t.open_chapter("9228"); t.open_favourite(); check("open from favorites", t.cid == "4")
answers["text"] = "the ending"; t.text.yview_moveto(0); t.add_bookmark()
check("bookmark with a note", t.marks_list.size() == 1 and "the ending" in t.marks_list.get(0) and "🔖" in t.tree.item("4", "text"), t.marks_list.get(0))
t.open_chapter("9228"); t.text.yview_moveto(0); t.add_bookmark(); t.marks_list.selection_clear(0, "end"); t.marks_list.selection_set(1) if t.marks_list.size() > 1 else None
t.open_chapter("3"); t.marks_list.selection_clear(0, "end"); t.marks_list.selection_set(0); t.jump_bookmark()
check("jump to a bookmark", t.cid in ("4", "9228") and t.marks_list.size() == 2, t.cid)
t.marks_list.selection_clear(0, "end"); t.marks_list.selection_set(0); answers["text"] = "changed"; t.edit_bookmark(); check("edit the note", "changed" in t.marks_list.get(0) or "changed" in t.marks_list.get(1))
n = t.marks_list.size(); t.marks_list.selection_set(0); t.delete_bookmark(); check("delete a bookmark", t.marks_list.size() == n - 1)
answers["text"] = None; before = t.marks_list.size(); t.add_bookmark(); check("cancelling the note adds nothing", t.marks_list.size() == before)
# font size
s0 = t.size; t.change_size(1); check("bigger text, remembered", t.size > s0 and core.load_config()["cyoc"]["size"] == t.size)
# on-demand fetch of a chapter that isn't downloaded
st = t.lib.story(t.sid); del st.chapters["3"]; t.lib.save_story(st); t.story = t.lib.story(t.sid); asked.clear()
t.open_chapter("3"); check("a missing chapter is downloaded when opened", pump(2, lambda: t.cid == "3" and "3" in t.story.chapters) and len(asked) == 1, (t.cid, asked))
t.open_chapter("77"); pump(1); check("a chapter that can't be downloaded is told, nothing breaks", "couldn't be downloaded" in t.status.cget("text") and t.cid == "3", t.status.cget("text"))
# where I stopped
t.open_chapter("2"); t.text.yview_moveto(0); pump(.2); t.leave_chapter(); app.show_menu(); pump(.3)
app.open_entry(entry); pump(1.0, lambda: app.tool is not None and app.tool.cid != "")
check("the tool opens where you stopped", app.tool.cid == "2", app.tool.cid)
t = app.tool
# add stories
answers["address"] = "https://example.com/x"; check("an unknown address is refused with a hint", t.add_story() is False and informs and "CYOC chapters" in informs[-1])
PAGES[50] = page("Another tale", ["A second story starts here with enough words to count."], [(51, "Go on")])
answers["address"] = "cyoc.net/interactives/chapter_50.html"; check("a CYOC chapter becomes a story of its own", t.add_story() and pump(2, lambda: "cyoc:50" in t.lib.ids()) and t.sid == "cyoc:50" and t.lib.entry("cyoc:50")["title"] == "Another tale", t.lib.ids())
PAGES.pop(60, None); answers["address"] = "https://www.cyoc.net/interactives/chapter_60.html"; t.add_story(); pump(1.5)
check("a first chapter that can't be fetched is told, nothing added", "cyoc:60" not in t.lib.ids() and "couldn't be downloaded" in informs[-1], informs[-1])
t.story_box.set("CYOC story from chapter 9228"); t.story_box.event_generate("<<ComboboxSelected>>"); pump(.4)
check("switch stories from the list", t.sid == "cyoc:9228" and t.cid, t.sid)
answers["text"] = "My story"; check("rename", t.rename_story() and t.story_box.get() == "My story")
check("open in the browser", t.open_in_browser() and opened_urls[-1].startswith("https://www.cyoc.net/interactives/chapter_"), opened_urls)
# a game in the web view
class FakeWeb:
    made = []
    def __init__(self, frame, url): self.url, self.state, self.message, self.stopped = url, "shown", "", False; FakeWeb.made.append(self)
    def poll(self): return True
    def resize(self): pass
    def stop(self): self.stopped = True
ct.CyocTool.web_factory = FakeWeb
answers["address"] = "https://textadventures.co.uk/games/view/xyz789/the-cave-game"; t.add_story(); pump(.6)
check("a TextAdventures game is added and played inside the tool", t.story.web and FakeWeb.made and FakeWeb.made[-1].url == "https://textadventures.co.uk/games/play/xyz789/the-cave-game" and t.web_frame.winfo_ismapped() and not t.page.winfo_ismapped(), FakeWeb.made)
check("the reading buttons are off for a game, 'open in browser' stays", str(t.buttons["next"].cget("state")) == "disabled" and str(t.buttons["web"].cget("state")) == "normal")
g = FakeWeb.made[-1]; t.story_box.set("My story"); t.story_box.event_generate("<<ComboboxSelected>>"); pump(.4)
check("leaving the game closes its window and brings the text back", g.stopped and t.page.winfo_ismapped() and not t.web_frame.winfo_ismapped() and not t.story.web)
# fallback of the real class when there is no web view
class Frame: 
    def winfo_id(self): return 1
    def winfo_width(self): return 100
    def winfo_height(self): return 100
opened_here = []
w = webembed.EmbeddedWeb(Frame(), "https://textadventures.co.uk/games/play/a", available=False, opener=opened_here.append)
check("without a web view the game opens in the browser and says so", w.state == "browser" and opened_here == ["https://textadventures.co.uk/games/play/a"] and "browser" in w.message and w.poll() is False)
class Api:
    def __init__(self): self.calls = []; self.hwnd = 0
    def find(self, title): self.calls.append(("find", title)); return self.hwnd
    def attach(self, h, p): self.calls.append(("attach", h, p))
    def move(self, h, w_, h_): self.calls.append(("move", h, w_, h_))
    def close(self, h): self.calls.append(("close", h))
class Proc:
    def __init__(self): self.dead = False
    def poll(self): return 0 if self.dead else None
    def terminate(self): self.dead = True
clock = [100.0]; api = Api(); procs = []
w = webembed.EmbeddedWeb(Frame(), "https://textadventures.co.uk/games/play/a", api=api, spawn=lambda cmd, **kw: (procs.append(cmd), Proc())[1], clock=lambda: clock[0], available=True, opener=opened_here.append)
check("the helper is started with the address, a title to find it by, and our process id", procs and procs[0][-6:-4] == ["--webview", "https://textadventures.co.uk/games/play/a"] and procs[0][-4] == "--title" and procs[0][-3].startswith("ToolboxWeb-") and procs[0][-2] == "--parent", procs)
check("waiting for its window", w.poll() is True and w.state == "starting")
api.hwnd = 4242; check("its window is found, moved into the frame and sized", w.poll() is True and w.state == "shown" and ("attach", 4242, 1) in api.calls and ("move", 4242, 100, 100) in api.calls, api.calls)
w.stop(); check("stopping closes its window", ("close", 4242) in api.calls and w.state == "closed")
api2 = Api(); clock[0] = 100.0; w2 = webembed.EmbeddedWeb(Frame(), "https://x.example/", api=api2, spawn=lambda cmd, **kw: Proc(), clock=lambda: clock[0], available=True, opener=opened_here.append)
clock[0] += webembed.FIND_SECONDS + 1; check("a helper that never shows up: browser instead", w2.poll() is False and w2.state == "browser" and opened_here[-1] == "https://x.example/")
p3 = Proc(); api3 = Api(); w3 = webembed.EmbeddedWeb(Frame(), "https://y.example/", api=api3, spawn=lambda cmd, **kw: p3, clock=lambda: clock[0], available=True, opener=opened_here.append)
p3.dead = True; check("a helper that quits at once (no WebView2): browser instead", w3.poll() is False and w3.state == "browser" and opened_here[-1] == "https://y.example/")
def boom(*a, **k): raise OSError("no")
w4 = webembed.EmbeddedWeb(Frame(), "https://z.example/", api=Api(), spawn=boom, available=True, opener=opened_here.append); check("a helper that can't start: browser instead", w4.state == "browser")
check("helper arguments", webembed.run_view(["x", "--webview", "ftp://nope"]) == 2)
# remove
answers["confirm"] = False; check("remove asks first", t.remove_story() is False and "cyoc:9228" in t.lib.ids())
answers["confirm"] = True; n = len(t.lib.ids()); check("remove deletes the story, its chapters and progress", t.remove_story() and len(t.lib.ids()) == n - 1 and "cyoc:9228" not in t.lib.ids())
app.show_menu(); pump(.3)
print("FAILS:", fails); sys.exit(1 if fails else 0)
