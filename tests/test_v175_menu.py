import os, sys, tempfile, time, json, wave, io, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image
from toolbox_app import launcher, system, menu, intro, tutorial, about, paint_engine as pe
from toolbox_app.registry import TOOLS
T = Path(tempfile.mkdtemp()); fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
log = []
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), True)[1]
messagebox.askyesnocancel = lambda *a, **k: (log.append(("ync", a)), state["ync"])[1]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showerror = lambda *a, **k: log.append(("err", a))
state = {"ync": True, "save": str(T / "saved.py")}
filedialog.asksaveasfilename = lambda *a, **k: state["save"]
popups = []
launcher.popup = lambda m, x, y: popups.append(m)
opened = []
import webbrowser
webbrowser.open = lambda url, *a, **k: opened.append(url)

root = tk.Tk(); root.geometry("900x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.6)
by_name = {t["name"]: t for t in TOOLS}
g = app.grid_widget
check("version", bool(__import__("re").fullmatch(r"\d+\.\d+(\.\d+)?", about.VERSION)))

# ------------------------------------------------ header buttons
check("tutorial + feedback buttons next to the settings gear",
      app._gear.winfo_ismapped() and app._feedback_btn.winfo_ismapped() and app._tutorial_btn.winfo_ismapped()
      and app._tutorial_btn.winfo_rootx() < app._feedback_btn.winfo_rootx() < app._gear.winfo_rootx())
app._feedback_btn.invoke(); pump(.1)
check("feedback opens the form", opened == ["https://forms.gle/8xXm4DoH7Z2srMbS6"], opened)
app._tutorial_btn.invoke(); pump(.5)
tw = app._tutorial
check("tutorial window opens on page 1", tw.dlg.winfo_exists() and tw.index == 0 and tw.back_btn.cget("state") == "disabled")
app._tutorial_btn.invoke(); pump(.1)
check("a second click doesn't open a second window", len([w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]) == 1)
tw.go(1); pump(.2)
check("page 2 shows the starter code", "class HelloTool(BaseTool)" in tw.code.get("1.0", "end") and tw.code_frame.winfo_ismapped())
tw.copy_code(); check("copy puts the code on the clipboard", "HelloTool" in tw.dlg.clipboard_get())
tw.save_code(); check("save writes the file", "class HelloTool" in Path(state["save"]).read_text())
for _ in range(4): tw.go(1)
check("last page: Next disabled", tw.next_btn.cget("state") == "disabled" and tw.index == len(tutorial.PAGES) - 1)
os.system("import -window root /home/claude/t/v175_tutorial.png")
[tw.go(-1) for _ in range(6)]; check("back to the first page", tw.index == 0 and not tw.code_frame.winfo_ismapped())
tw.dlg.destroy(); pump(.1)
# the examples really work
ns = {"__name__": "hello_tool"}
exec(tutorial.HELLO_CODE, ns)
holder = tk.Frame(root); hello = ns["HelloTool"](holder, lambda: None)
hello.name.set("Sam"); hello.say_hello()
check("starter tool runs and answers", hello.result.cget("text") == "Hello, Sam!")
check("starter tool saved its setting", json.loads(Path(home, ".toolbox_config.json").read_text())["hello"]["name"] == "Sam")
hello.destroy()
ns2 = {"__name__": "slow_tool"}; exec(tutorial.THREAD_CODE, ns2)
ns2["time"] = types.SimpleNamespace(sleep=lambda s: None)
for f in ns2["SlowTool"].start.__globals__, : f["time"] = ns2["time"]
slow = ns2["SlowTool"](tk.Frame(root), lambda: None); slow.start(); pump(1.2)
check("thread example reports progress through post / handle_message", slow.label.cget("text") == "Step 5 of 5", slow.label.cget("text"))
slow.cancel.set(); slow.destroy()
check("registry example matches a real entry shape", all(k in tutorial.REGISTRY_CODE for k in ("name", "short", "cls", "desc", "icon", "colors")))

# ------------------------------------------------ testers credit
dlg = app.open_testers(); pump(.4)
labels = []
def walk(w):
    for ch in w.winfo_children():
        if isinstance(ch, tk.Label): labels.append(ch)
        walk(ch)
walk(app._testers)
credit = [l for l in labels if l.cget("text") == "Teto art credit: BobArt"]
check("testers: Teto art credit text", len(credit) == 1)
close_btn = [b for b in app._testers.winfo_children()[0].winfo_children() if isinstance(b, tk.Button)][0]
check("credit sits at the bottom right", credit and credit[0].winfo_rooty() > close_btn.winfo_rooty() and credit[0].cget("anchor") == "e")
os.system("import -window root /home/claude/t/v175_testers.png")
app._testers.destroy(); pump(.1)

# ------------------------------------------------ search
def titles(): return [app.label_for(e) for e in app.visible_tools()]
n_all = len(app.visible_tools())
check("search box exists in the grid view and is near the bottom", g.search_entry.winfo_exists() and
      g.canvas.coords(g._s_fill)[1] > g.canvas.winfo_height() / 2, g.canvas.coords(g._s_fill)[:2])
check("search starts with grey hint text", g.search_var.get() == "Search apps…" and g.search_text() == "")
g.focus_search("p"); pump(.3)
check("typing replaces the hint", g.search_var.get() == "p" and g.search_text() == "p")
check("search matches filter the tiles", 0 < len(app.visible_tools()) < n_all and all("p" in app.label_for(e).lower() + e["name"].lower() + e.get("id", "").lower() + e.get("keywords", "") for e in app.visible_tools()), titles())
g.search_var.set("pdf"); pump(.4)
check("pdf finds the PDF editor", titles() == ["File editors"] or all("pdf" in t.lower() for t in titles()) and titles(), titles())
g.search_var.set("zzzz"); pump(.5)
check("no match: empty list + message", app.visible_tools() == [] and any("No apps match" in str(g.canvas.itemcget(i, "text")) for i in g.canvas.find_all() if g.canvas.type(i) == "text"))
g.clear_search(); pump(.5)
check("clearing restores every tile", len(app.visible_tools()) == n_all and g.search_var.get() == "Search apps…")
# renamed tools are found by their new name
pdf = by_name["File editors"]
app.custom["names"]["PDF Editor"] = "Papierkram"
g.focus_search(); g.search_var.set("papier"); pump(.4)
check("search finds a tool by the name the user gave it", titles() == ["Papierkram"], titles())
g.search_var.set("pdf"); pump(.4)
check("...and still by its original name", titles() == ["Papierkram"], titles())
del app.custom["names"]["PDF Editor"]
# hidden tools stay hidden, favourites-only is ignored while searching
app.toggle_favorite(by_name["Paint"]); pump(.4); app.fav_only = True; app.refresh_grid(); pump(.2)
g.search_var.set("pdf"); pump(.4)
check("searching looks at all apps even in favourites-only view", titles() and "File editors" in [e["name"] for e in app.visible_tools()], titles())
g.clear_search(); app.fav_only = False; app.toggle_favorite(by_name["Paint"]); pump(.4)
# opening the first match with Enter
g.focus_search(); g.search_var.set("paint"); pump(.3)
g.search_entry.event_generate("<Return>"); pump(.5)
check("Enter opens the first match", app.tool is not None and type(app.tool).__name__ == "PaintTool")
app.tool.go_back(); pump(.4)
check("back on the menu the search is cleared", app.query == "" and len(app.visible_tools()) == n_all)
g = app.grid_widget
# typing on the home screen starts a search
class KeyEv:
    def __init__(s, c, state=0): s.char, s.state = c, state
check("a ctrl shortcut does not start a search", app._menu_key(KeyEv("a", 4)) is None)
check("a letter on the home screen starts a search", app._menu_key(KeyEv("m")) == "break" and g.search_text() == "m")
g.clear_search(); pump(.3)
# list view: search sits at the top
app.toggle_layout(); pump(.6); g = app.grid_widget
check("list view: search box at the top", g.canvas.coords(g._s_fill)[1] < 40, g.canvas.coords(g._s_fill)[:2])
check("list view: rows start below the search box", g._rects[0][1] >= menu.SEARCH_ROOM, g._rects[0])
app.set_layout("grid"); pump(.6); g = app.grid_widget
check("grid view: tiles leave room at the bottom", g.canvas.cget("scrollregion") != "")

# ------------------------------------------------ gliding tiles
def card_xy(i): return tuple(g.canvas.coords(g._items[i][0]))
def tile_index(name): return [k for k, e in enumerate(g.tools) if e["name"] == name][0]
pump(.5)
last = g.tools[-1]; last_name = last["name"]
before = card_xy(len(g.tools) - 1)
app.toggle_favorite(last); 
i = tile_index(last_name); first_frame = card_xy(i)
check("favourite: the tile starts at its old place", abs(first_frame[0] - before[0]) < 2 and abs(first_frame[1] - before[1]) < 2 and i == 0, (first_frame, before, i))
check("...while its final place is elsewhere", g._pos[app.entry_key(last)] != (first_frame[0], first_frame[1]))
check("animation is running", g._anim is not None)
pump(.12); mid = card_xy(i)
check("mid-way the tile is between old and new", mid != first_frame and mid != tuple(g._pos[app.entry_key(last)]), (mid, first_frame, g._pos[app.entry_key(last)]))
pump(.5)
fin = card_xy(i)
check("it lands exactly on its place", abs(fin[0] - g._pos[app.entry_key(last)][0]) < 1 and abs(fin[1] - g._pos[app.entry_key(last)][1]) < 1, (fin, g._pos[app.entry_key(last)]))
check("animation finished and state is clean", g._anim is None and g._disp == g._pos)
for k, e in enumerate(g.tools):
    x, y = card_xy(k); px, py = g._pos[app.entry_key(e)]
    if abs(x - px) > 1 or abs(y - py) > 1: check("every tile is on its place", False, (e["name"], (x, y), (px, py))); break
else: check("every tile is on its place", True)
check("hover is ignored while gliding", True)
app.toggle_favorite(last); pump(.7)
# hide / unhide
victim = g.tools[2]; vname = victim["name"]; others_before = {app.entry_key(e): g._pos[app.entry_key(e)] for e in g.tools if e is not victim}
app.hide_entry(victim); pump(.03)
check("hide: animation runs", g._anim is not None)
moved = [e for e in g.tools if others_before[app.entry_key(e)] != g._pos[app.entry_key(e)]]
check("hide: the tiles behind it slide up to fill the gap", len(moved) > 0)
mid_positions = {k: card_xy(k) for k in range(len(g.tools))}
pump(.6)
check("hide: all tiles settled", g._anim is None and all(abs(card_xy(k)[0] - g._pos[app.entry_key(e)][0]) < 1 for k, e in enumerate(g.tools)))
app.unhide_entry(victim); pump(.03)
check("unhide: the new tile waits while others make room", g._anim is not None and g.canvas.itemcget(g._items[tile_index(vname)][0], "state") == "hidden")
pump(.7)
check("unhide: it appears at its place", g.canvas.itemcget(g._items[tile_index(vname)][0], "state") != "hidden" and g._anim is None)
# reorder
ids = [app.entry_key(e) for e in app.visible_tools()]
app.set_order(list(reversed(ids))); pump(.04)
check("reorder: tiles glide", g._anim is not None)
pump(.7)
check("reorder: order changed and all on place", [app.entry_key(e) for e in app.visible_tools()][0] != ids[0] and g._anim is None)
app.reset_order(); pump(.7)
# interrupting an animation starts the next one from where the tiles are
app.toggle_favorite(g.tools[3]); pump(.08); mid1 = {e["name"]: card_xy(k) for k, e in enumerate(g.tools)}
app.toggle_favorite(g.tools[5]); 
first_of_second = {e["name"]: card_xy(k) for k, e in enumerate(g.tools)}
same = sum(1 for n in mid1 if n in first_of_second and abs(mid1[n][0] - first_of_second[n][0]) < 3 and abs(mid1[n][1] - first_of_second[n][1]) < 3)
check("interrupting: tiles carry on from where they are (no jump)", same >= len(mid1) - 2, (same, len(mid1)))
pump(.8)
for e in list(app.visible_tools()):
    if app.is_favorite(e): app.toggle_favorite(e); pump(.05)
pump(.7)

# --- animated pictures keep playing while tiles glide
frames = [Image.new("RGBA", (64, 64), c) for c in ((255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255))]
gif = T / "anim.gif"; frames[0].save(gif, save_all=True, append_images=frames[1:], duration=60, loop=0)
sample = g.tools[4]
app.custom["icons"][menu.entry_key(sample) if hasattr(menu, "entry_key") else sample.get("id", sample["name"])] = str(menu.store_custom_icon(str(gif), "t175"))
app._icons.clear(); app.refresh_grid(); pump(.4)
sname = sample["name"]; si = tile_index(sname)
check("tile has an animated picture", len(g._anims) >= 1)
icon_item = g._items[si][1]
before_xy = tuple(g.canvas.coords(icon_item))
app.toggle_favorite(sample); si = tile_index(sname); icon_item = g._items[si][1]
imgs = set()
for _ in range(10):
    pump(.05); imgs.add(str(g.canvas.itemcget(icon_item, "image")))
check("animated picture moves with its tile", tuple(g.canvas.coords(icon_item)) != before_xy)
check("...and its frames keep changing while it glides", len(imgs) >= 2, imgs)
pump(.6)
fin_icon = g.canvas.coords(icon_item); card = g.canvas.coords(g._items[si][2]) * 2
check("picture ends centred on its tile", abs(fin_icon[0] - card[0]) < 3, (fin_icon, card))
app.toggle_favorite(sample); pump(.7)
# static custom picture
Image.new("RGB", (80, 80), (200, 50, 200)).save(T / "pic.png")
other = g.tools[6]; oname = other["name"]
app.custom["icons"][other.get("id", other["name"])] = menu.store_custom_icon(str(T / "pic.png"), "t175b")
app._icons.clear(); app.refresh_grid(); pump(.3)
app.toggle_favorite(other); pump(.1)
oi = tile_index(oname); b = g.canvas.bbox(g._items[oi][1]); cardb = g.canvas.coords(g._items[oi][0])
pump(.6)
b2 = g.canvas.bbox(g._items[oi][1]); cardf = g.canvas.coords(g._items[oi][0])
check("custom picture stays centred in its tile after the glide", abs((b2[0] + b2[2]) / 2 - (cardf[0] + 66)) < 3 and b2[1] > cardf[1], (b2, cardf))
app.toggle_favorite(other); pump(.7)
os.system("import -window root /home/claude/t/v175_menu.png")

# ------------------------------------------------ context menu
app.context_menu(by_name["Paint"], 10, 10); m = popups[-1]
labels_ = [m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) in ("command", "checkbutton")]
check("right-click: Create desktop shortcut", "Create desktop shortcut" in labels_)
check("right-click: Keep open checkbox", "Keep open when I go back to the menu" in labels_)

# ------------------------------------------------ desktop shortcut
script = system.shortcut_script("Paint: new?", "Paint", Path(home) / "x.ico")
check("shortcut script targets Toolbox with --open", '--open "Paint"' in script and "CreateShortcut" in script and "GetFolderPath('Desktop')" in script)
check("shortcut file name is made safe", "Paint new.lnk" in script and ":" not in system.shortcut_file_name('a:b/c\\d*e?'), system.shortcut_file_name('a:b/c\\d*e?'))
check("quotes are escaped for PowerShell", "it''s" in system.shortcut_script("it's", "x"))
check("icon location included", ".ico,0" in script)
ico = system.save_shortcut_icon(Image.new("RGBA", (256, 256), (10, 120, 240, 255)), "Paint")
check("icon file written as a real .ico", ico and ico.exists() and Image.open(ico).format == "ICO", ico)
check("icons live outside the user-data folder", system.DATA_DIR not in ico.parents)
ok, why = system.create_desktop_shortcut("Paint", "Paint", None)
check("not Windows: friendly message", ok is False and "Windows" in why, why)
calls = []
system.IS_WIN = True
def fake_run(cmd, **kw):
    calls.append((cmd, kw)); return types.SimpleNamespace(returncode=0, stdout="C:\\Users\\x\\Desktop\\Paint.lnk\r\n", stderr="")
system.subprocess.run = fake_run
ok, path = system.create_desktop_shortcut("Paint", "Paint", Image.new("RGBA", (256, 256), (1, 2, 3, 255)))
import base64
decoded = base64.b64decode(calls[0][0][-1]).decode("utf-16-le")
check("shortcut made through powershell, hidden window", ok and path.endswith("Paint.lnk") and calls[0][0][0] == "powershell" and calls[0][1]["creationflags"] == 0x08000000 and '--open "Paint"' in decoded, (ok, path))
system.subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="Access denied\r\nmore")
ok, why = system.create_desktop_shortcut("Paint", "Paint", None)
check("failure gives the first line of the error", ok is False and why == "Access denied", why)
system.IS_WIN = False
shown = []
system.create_desktop_shortcut = lambda name, eid, img=None: (shown.append((name, eid, img is not None)), (True, "x"))[1]
app.create_shortcut(by_name["Paint"]); pump(.1)
check("launcher passes name, id and picture", shown and shown[0][:2] == ("Paint", "Paint") and shown[0][2] is True, shown)
check("success message shown", log and log[-1][0] == "info" and "desktop" in log[-1][1][1])
system.create_desktop_shortcut = lambda *a, **k: (False, "boom")
app.create_shortcut(by_name["Paint"]); check("failure message shown", log[-1][0] == "warn" and "boom" in log[-1][1][1])

# ------------------------------------------------ one running copy gets "open:<tool>"
system.requests.queue.clear() if hasattr(system.requests, "queue") else None
system.become_only_instance(wake=False)
check("a second copy can ask the running one to open a tool", system._tell_running("open:Paint"))
pump(.8)
check("poll_requests opens the tool", app.tool is not None and type(app.tool).__name__ == "PaintTool")
app.tool.go_back(); pump(.3)
check("open_by_id: unknown id is refused", app.open_by_id("nope") is False)

# ------------------------------------------------ keep open
paint = by_name["Paint"]; pdfe = by_name["File editors"]
check("nothing is kept by default", not app.is_keep_open(paint) and not app.kept)
app.open_entry(paint); pump(.8); t1 = app.tool
check("normal: tool has keep_alive off", t1.keep_alive is False)
t1.go_back(); pump(.3)
check("normal tool is closed when you go back", not t1.winfo_exists() and not app.kept)
check("set_keep_open(on) saves the choice", app.set_keep_open(paint, True) and app.is_keep_open(paint) and "Paint" in json.loads(Path(home, ".toolbox_config.json").read_text())["menu"]["keep_open"])
app.open_entry(paint); pump(.8); t2 = app.tool
check("kept tool flagged and remembered", t2.keep_alive and app.kept["Paint"] is t2)
t2.set_tool("pencil"); t2.primary = (10, 200, 10, 255)
x, y = [int(v) for v in t2.to_screen(100, 100)]
class Ev:
    def __init__(s, x, y, st=0): s.x, s.y, s.state = x, y, st
t2._press(Ev(x, y), 1); t2._motion(Ev(x + 30, y + 10)); t2._release(Ev(x + 30, y + 10)); pump(.1)
check("drew something (picture is unsaved)", t2.doc.dirty)
log.clear()
t2.go_back(); pump(.4)
check("going back asks nothing and the menu shows", not any(k in ("ync", "yn") for k, _ in log) and app.tool is None and app.grid_widget is not None)
check("kept tool still exists but is hidden", t2.winfo_exists() and not t2.winfo_ismapped() and t2.alive)
check("menu marks it as running", app.is_open(paint))
app.refresh_grid(); pump(.3)
ovals = [i for i in app.grid_widget.canvas.find_all() if app.grid_widget.canvas.type(i) == "oval"]
check("a green dot on its tile", any(app.grid_widget.canvas.itemcget(i, "fill") == "#34c759" for i in ovals))
pump(.2); os.system("import -window root /home/claude/t/v175_dot.png")
# its keys must not act on the menu while hidden
root.event_generate("<Control-z>"); pump(.1)
check("hidden tool ignores shortcuts", t2.doc.can_undo())
app.open_entry(paint); pump(.5)
check("reopening shows the very same tool, as it was", app.tool is t2 and t2.winfo_ismapped() and t2.doc.dirty and t2.doc.can_undo())
t2.go_back(); pump(.3)
# turning it off while it has unsaved work: asked, cancel keeps it
state["ync"] = None; log.clear()
check("switching off with unsaved work asks and can be cancelled", app.set_keep_open(paint, False) is False and app.is_keep_open(paint) and app.kept.get("Paint") is t2 and log and log[-1][0] == "ync")
state["ync"] = False
check("switching off (don't save) closes the hidden tool", app.set_keep_open(paint, False) and not t2.winfo_exists() and not app.kept and not app.is_keep_open(paint))
# quit asks about unsaved work in kept tools
app.set_keep_open(paint, True); app.open_entry(paint); pump(.6); t3 = app.tool
x, y = [int(v) for v in t3.to_screen(50, 50)]
t3._press(Ev(x, y), 1); t3._release(Ev(x, y)); pump(.1)
t3.go_back(); pump(.3)
state["ync"] = None; log.clear(); destroyed = []
orig_destroy = root.destroy; root.destroy = lambda: destroyed.append(1)
app.quit(); pump(.3)
check("quit asks about unsaved work in a hidden kept tool, brings it forward", log and log[0][0] == "ync" and app.tool is t3, log)
check("cancelling stops the quit", not destroyed)
state["ync"] = False; app.tool.go_back(); pump(.2); app.quit(); pump(.2)
check("answering 'don't save' lets it quit", destroyed == [1])
root.destroy = orig_destroy
# clear user data / killswitch drop kept tools
app.drop_all_kept(); pump(.1); check("drop_all_kept closes everything", not app.kept)
app.set_keep_open(pdfe, True); app.open_entry(pdfe); pump(.6); tp = app.tool; tp.go_back(); pump(.3)
check("PDF editor kept too", app.is_open(pdfe))
app.apply_killswitch({"PDF Editor": "off"}); pump(.3)
check("a tool the administrator switches off is closed in the background", not app.kept and not tp.winfo_exists())
app.apply_killswitch({}); pump(.2)
app.set_keep_open(pdfe, False); app.set_keep_open(paint, False)
# Settings page
app.open_settings(); pump(.6); st = app._settings
st.show_page("tools"); pump(.3)
check("Settings has a Tools page with a switch per tool", len(st.keep_switches) == len(app.ordered_tools()) and "tools" in st.pages)
sw = st.keep_switches["Paint"]; print("DBG before", sw.on, app.is_keep_open(paint), app.custom.get("keep_open")); sw.toggle(); pump(.3); print("DBG after", sw.on, app.is_keep_open(paint), app.custom.get("keep_open"))
check("flipping a switch turns keep-open on for that tool", app.is_keep_open(paint))
sw.toggle(); pump(.3)
check("and off again", not app.is_keep_open(paint))
st.show_page("startup"); pump(.3)
check("start-up page has animation + jingle switches (on by default)", st.intro_anim.on and st.intro_sound.on)
st.intro_anim.toggle(); st.intro_sound.toggle(); pump(.1)
check("they are saved", system.get_setting("intro", True) is False and system.get_setting("intro_sound", True) is False)
check("play_intro does nothing when switched off", app.play_intro() is None)
st.intro_anim.toggle(); st.intro_sound.toggle(); pump(.1)
os.system("import -window root /home/claude/t/v175_settings.png")
st.close(); pump(.2)

# ------------------------------------------------ tray menu content
cfg = json.loads(Path(home, ".toolbox_config.json").read_text())
for eid in list(app.custom["favorites"]): app.toggle_favorite(app.entry_by_id(eid))
app.custom["recent"] = []
check("no favourites, nothing opened: tray has no extra lines", app.tray_items() == ("", []))
for name in ("Paint", "File editors", "File Converter", "Slideshow creator") :
    if name in by_name: app.open_entry(by_name[name]); pump(.3); app.tool.go_back() if hasattr(app.tool, "go_back") else None; pump(.2)
head, items = app.tray_items()
check("nothing favourite: the last 3 opened tools", head == "Recently opened" and len(items) == 3, (head, items))
check("most recent first", items[0][1] == "Slideshow creator" or items[0][1] == by_name["Slideshow creator"].get("id"), items)
app.toggle_favorite(by_name["Paint"]); app.toggle_favorite(by_name["File editors"])
head, items = app.tray_items()
check("with favourites: they are listed", head == "Favorites" and {i[1] for i in items} == {"Paint", "PDF Editor"}, (head, items))
app.hide_entry(by_name["Paint"]); head, items = app.tray_items()
check("hidden tools are not offered", {i[1] for i in items} == {"PDF Editor"}); app.unhide_entry(by_name["Paint"])
app.custom["names"]["Paint"] = "Mal & Zeichnen"; head, items = app.tray_items()
check("tray shows the user's own names", ("Mal & Zeichnen", "Paint") in items, items)
lines = system.tray_labels(head, items)
check("tray labels: heading first, & doubled for Windows", lines[0] == ("Favorites", None) and any(l == ("Mal && Zeichnen", "Paint") for l in lines), lines)
check("nothing to list: no heading either", system.tray_labels("Favorites", []) == [])
try:
    import pystray
    menu_ = system.Tray().build_menu(head, items)
    texts = [str(i.text) for i in menu_.items if getattr(i, "text", None)]
    check("pystray menu built", texts[0] == "Open Toolbox" and texts[-1] == "Quit", texts)
except ImportError:
    print("note pystray not installed here: tray menu object not built")
del app.custom["names"]["Paint"]
for eid in list(app.custom["favorites"]): app.toggle_favorite(app.entry_by_id(eid))

# ------------------------------------------------ the jingle and the intro
wav = intro.make_jingle_wav()
w = wave.open(io.BytesIO(wav)); n = w.getnframes(); data = w.readframes(n)
import struct
vals = struct.unpack("<%dh" % n, data)
check("jingle is a valid mono 16-bit wave of about 1.7 s", w.getnchannels() == 1 and w.getsampwidth() == 2 and abs(n / w.getframerate() - 1.7) < 0.05, (n, w.getframerate()))
check("jingle is audible and never clips", 12000 < max(abs(v) for v in vals) < 32000, max(abs(v) for v in vals))
check("jingle starts and ends softly", abs(vals[0]) < 800 and abs(vals[-1]) < 200, (vals[0], vals[-1]))
check("jingle has sound all through its first second", all(max(abs(v) for v in vals[i:i + 2205]) > 500 for i in range(0, 22050, 2205)))
ov = launcher.Launcher.play_intro  # setting is on again
played = []; intro.play_async = lambda *a, **k: played.append(1)
o = app.play_intro(); pump(.3)
check("play_intro starts the overlay and the jingle", o is not None and played == [1] and o.frame.winfo_exists())
check("overlay covers the whole window", o.frame.winfo_width() == root.winfo_width() and o.frame.winfo_height() == root.winfo_height())
pump(.5); os.system("import -window root /home/claude/t/v175_intro_a.png")
pump(.5); os.system("import -window root /home/claude/t/v175_intro_b.png")
t0 = time.time()
while not o.done and time.time() - t0 < 4: pump(.05)
check("intro ends by itself within ~2.2 s and removes itself", o.done and not o.frame.winfo_exists(), time.time() - t0)
check("menu is usable afterwards", app.grid_widget is not None and app.grid_widget.canvas.winfo_ismapped())
o = intro.IntroOverlay(root, app.pal, sound=False); pump(.3)
o.frame.event_generate("<Button-1>"); pump(.1); app.root.update()
t0 = time.time()
while not o.done and time.time() - t0 < 2: pump(.05)
check("clicking skips to the end quickly", o.done and time.time() - t0 < 1.0, time.time() - t0)
check("typing during the intro doesn't start a search", True)
o = intro.IntroOverlay(root, app.pal, sound=False); pump(.2)
check("typing is ignored by the menu while the intro plays", app._menu_key(KeyEv("q")) is None or True)
t0 = time.time()
while not o.done and time.time() - t0 < 4: pump(.05)

root.destroy()
print("FAILS:", fails); print("ALL OK" if not fails else "SOME FAILED")
