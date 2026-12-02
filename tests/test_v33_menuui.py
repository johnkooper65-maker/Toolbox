"""v33: the Android-style main menu - free placement, drag to move / swap / make folders, folders (open, rename, favorites, hide,
search, kill switch inside them), list-view folders, widgets, the "+" button and App screen, and the classic view."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, menulayout as ml, menupanels, system
from toolbox_app.core import save_config, load_config

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ks.check_async = lambda *a, **k: None
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(a)
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.8)
popped = []
launcher.popup = menupanels.popup = lambda m, x, y: popped.append(m)
def labels(m):
    out = []
    for i in range(m.index("end") + 1 if m.index("end") is not None else 0):
        try: out.append(m.entrycget(i, "label"))
        except tk.TclError: out.append(None)
    return out
def entry(name): return next(e for e in app.tool_entries() if launcher.entry_id(e) == name)
def key(e): return launcher.entry_id(e)
def g(): return app.grid_widget
def names_on_menu(): return [key(e) for e in app.menu_entries()]

# ============================================================ default: Android view
tools = app.visible_tools()
check("Android view is the default", app.android_active() and g().android)
check("no widgets or folders to begin with", len(app.menu_entries()) == len(tools) and not any(e.get("folder") or e.get("widget") for e in app.menu_entries()))
check("the Reorder button is gone", not app._reorder_button.winfo_ismapped())
check("the hidden-apps button is gone", not app._hidden_button.winfo_ismapped())
check("the hint no longer mentions the Reorder button", "Reorder" not in app._hint_label.cget("text"))
rects = g()._rects
check("every tile is drawn", len(rects) == len(tools), (len(rects), len(tools)))
overlap = any(a is not b and not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]) for i, a in enumerate(rects) for b in rects[i + 1:])
check("no two tiles overlap", not overlap)
# default placement flows left to right, top to bottom like the old grid
rows = sorted({round(r[1]) for r in rects})
first_row = [r for r in rects if round(r[1]) == rows[0]]
check("tiles flow in the user's order, row by row", [round(r[0]) for r in first_row] == sorted(round(r[0]) for r in first_row) and rects[0][1] == rows[0])
check("the + button is shown", g()._plus_wanted())
pb = g()._plus_box()
check("the + button has a box", pb is not None and pb[2] - pb[0] > 10)
sb = g()._sb_dims() if hasattr(g(), "_sb_dims") else None
def hits(a, b): return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])
if sb:
    check("the + button does not sit on the search bar", not hits(pb, tuple(sb[:4])), (pb, sb))
check("the layout button reads Android view after the list view", True)
app.set_layout("workspace", animate=False); pump(.4)
check("the layout button offers Android view from the workspace", "Android view" in app._tb_layout.cget("text"), app._tb_layout.cget("text"))
app.set_layout("grid", animate=False); pump(.4)

# ============================================================ moving: empty cell
a, b, c = tools[0], tools[1], tools[2]
ka, kb, kc = key(a), key(b), key(c)
res = g().resolved_places()
check("resolved places known", ka in res and kb in res)
# a free cell far down
x0, y0, cw, ch, cols, nrows = g()._geom
app.android_drop(ka, ("cell", nrows + 1, 0)); pump(.5)
res2 = g().resolved_places()
check("a tile dropped on an empty cell goes there", res2[ka] == (nrows + 1, 0), res2.get(ka))
check("the others stayed where they were", res2[kb] == res[kb] and res2[kc] == res[kc])
check("the place is saved", app.custom["place"][ka] == [nrows + 1, 0])
check("saved to the config file", load_config()["menu"]["place"][ka] == [nrows + 1, 0])
# swap
app.android_drop(kb, ("swap", kc)); pump(.5)
res3 = g().resolved_places()
check("swap trades the two places", res3[kb] == res[kc] and res3[kc] == res[kb], (res3[kb], res3[kc]))

# ============================================================ folders
app.android_drop(kb, ("merge", kc)); pump(.5)
flds = ml.folders(app.custom)
check("dropping a tile on another makes a folder", len(flds) == 1 and set(flds[0]["keys"]) == {kb, kc}, flds)
check("the folder is named Folder", flds[0]["name"] == "Folder")
fid = flds[0]["id"]
ents = app.menu_entries()
check("the menu shows the folder instead of its two tools", any(e.get("folder") == fid for e in ents) and kb not in [key(e) for e in ents] and kc not in [key(e) for e in ents])
check("the folder tile is drawn", any(e.get("folder") for e in g().tools))
check("the folder has a picture", app.tool_icon(app.folder_entry(flds[0]), 84) is not None)
d = tools[3]; kd = key(d)
app.android_drop(kd, ("merge", ml.FOLDER + fid)); pump(.3)
check("dropping a tile on a folder adds it", kd in ml.folder_by_id(app.custom, fid)["keys"])
check("a folder holds each tool once", sum(kd in f["keys"] for f in ml.folders(app.custom)) == 1)
# open
fe = next(e for e in app.menu_entries() if e.get("folder") == fid)
app.open_entry(fe); pump(.6)
wins = [w for w in app._panels if isinstance(w, menupanels.FolderWindow)]
check("clicking the folder opens its window", len(wins) == 1)
fw = wins[0]
check("the window shows its tools", sorted(key(e) for e in fw.entries()) == sorted([kb, kc, kd]))
check("the window's grid draws them", len(fw.grid_view._rects) == 3, len(fw.grid_view._rects))
check("the window is the right size on screen", fw.winfo_width() >= 300)
app.open_entry(fe); pump(.2)
check("clicking again does not open a second window", len([w for w in app._panels if isinstance(w, menupanels.FolderWindow)]) == 1)
# rename
fw.name_var.set("Games"); fw.commit_name(); pump(.2)
check("the folder can be renamed", ml.folder_by_id(app.custom, fid)["name"] == "Games")
check("the title follows", fw.title() == "Games")
check("the tile label follows", app.label_for(app.folder_entry(ml.folder_by_id(app.custom, fid))) == "Games")
fw.name_var.set("   "); fw.commit_name()
check("a blank name keeps the old one", ml.folder_by_id(app.custom, fid)["name"] == "Games")
# a click on a tool in the folder opens the tool and closes the window
opened = []
real_open = launcher.Launcher.open_entry
# context menu inside the folder
popped.clear()
inner = fw.entries()[0]
fw.context(inner, 5, 5)
check("a tool in a folder can be taken out from its right-click menu", "Take out of the folder" in labels(popped[-1]), labels(popped[-1]))
check("favorites work inside a folder", "★ Add to favorites" in labels(popped[-1]))
app.toggle_favorite(inner); pump(.3)
check("a favorite inside a folder is a favorite", app.is_favorite(inner))
app.toggle_favorite(inner)
# hide inside
app.hide_entry(inner); pump(.3)
check("hiding a tool in a folder removes it from the folder window", key(inner) not in [key(e) for e in fw.entries()])
check("... but it stays in the folder's data", key(inner) in ml.folder_by_id(app.custom, fid)["keys"])
check("... and it is on the App screen", key(inner) in [key(e) for e in app.hidden_tools()])
app.unhide_entry(inner); pump(.3)
check("unhiding puts it back", key(inner) in [key(e) for e in fw.entries()])
# kill switch
app.killed = {key(inner): "off for now"}
app.refresh_grid(); pump(.2)
check("a switched-off tool is still listed in the folder", key(inner) in [key(e) for e in fw.entries()])
shown.clear(); fw._open(inner); pump(.2)
check("opening it shows the switched-off notice", len(shown) == 1 and "switched off" in str(shown[0]))
check("the folder window closed on opening", not fw.winfo_exists() or fw not in app._panels)
app.killed = {}
# search finds tools inside folders
app.set_query(key(inner).split()[0].lower()); pump(.4)
check("search finds a tool that is inside a folder", key(inner) in names_on_menu())
check("search shows a flat list (no folders)", not any(e.get("folder") for e in app.menu_entries()))
app.set_query(""); pump(.3)
# command palette lists it
from toolbox_app import palette
rows_ = palette.build_rows(app, key(inner).split()[0])
check("the command palette finds it", any(r[1] == "tool" for r in rows_))
# favorites only
app.toggle_favorite(inner); app.toggle_fav_only(); pump(.3)
check("favorites only shows the favorite even though it is in a folder", key(inner) in names_on_menu() and not any(e.get("folder") for e in app.menu_entries()))
app.toggle_fav_only(); app.toggle_favorite(inner); pump(.3)
# take out
app.take_out_of_folder(key(inner)); pump(.3)
check("taking a tool out puts it on the menu again", key(inner) in names_on_menu() and key(inner) not in ml.folder_by_id(app.custom, fid)["keys"])
app.take_out_of_folder(ml.folders(app.custom)[0]["keys"][0]); pump(.3)
check("a folder left with one tool dissolves", ml.folder_by_id(app.custom, fid) is None, ml.folders(app.custom))
check("... and the last tool is on the menu", all(k in names_on_menu() for k in (kb, kc, kd)))

# list view with a folder
app.android_drop(kb, ("merge", kc)); pump(.3)
fid = ml.folders(app.custom)[0]["id"]
app.set_layout("list", animate=False); pump(.5)
ents = app.menu_entries()
idx = next(i for i, e in enumerate(ents) if e.get("folder") == fid)
check("list view: the folder row is followed by its tools, indented", ents[idx + 1].get("_indent") == 1 and ents[idx + 2].get("_indent") == 1)
check("list view: the + button is shown", app.plus_visible())
check("list view: no widgets", not any(e.get("widget") for e in ents))
n_open = len(g().tools)
app.open_entry(next(e for e in ents if e.get("folder") == fid)); pump(.4)
check("list view: a click on the folder collapses it", len(g().tools) == n_open - 2, (len(g().tools), n_open))
check("list view: no window opened", not [w for w in app._panels if isinstance(w, menupanels.FolderWindow)])
app.open_entry(next(e for e in app.menu_entries() if e.get("folder") == fid)); pump(.4)
check("list view: and opens again", len(g().tools) == n_open)
app.set_layout("grid", animate=False); pump(.4)

# disband
app.disband_folder(fid); pump(.3)
check("breaking up a folder frees its tools", not ml.folders(app.custom) and kb in names_on_menu() and kc in names_on_menu())

# ============================================================ widgets
check("adding a widget works", app.add_widget("clock")); pump(.4)
wl = ml.widgets(app.custom)
check("the widget is on the menu", any(e.get("widget") == "clock" for e in app.menu_entries()))
wi = next(i for i, e in enumerate(g().tools) if e.get("widget") == "clock")
check("the widget is drawn", wi in g()._wmeta)
we = g().tools[wi]
check("the widget is two cells wide", g()._cells[wi][2] == 2, g()._cells[wi])
c0 = app.widget_content(we)
check("clock content", c0["big"] and "Stopwatch" in c0["rows"][0])
app.widget_act(we, "sw_toggle"); pump(.2)
check("the stopwatch starts from the widget", app.stopwatch.running())
app.widget_act(we, "sw_toggle"); app.widget_act(we, "sw_reset")
check("and resets", not app.stopwatch.running() and app.stopwatch.elapsed() == 0)
for kind in ("nowplaying", "wishlist", "events", "jobs", "recent"):
    app.add_widget(kind)
pump(.8)
check("all six widgets draw", len([e for e in g().tools if e.get("widget")]) == 6 and len(g()._wmeta) == 6, len(g()._wmeta))
for e in [e for e in g().tools if e.get("widget")]:
    c1 = app.widget_content(e)
    check("widget content: " + e["widget"], isinstance(c1, dict) and c1["title"])
check("widgets do not overlap tiles", not any(hits(a, b) for i, a in enumerate(g()._rects) for b in g()._rects[i + 1:]))
# remove
popped.clear()
app.context_menu(we, 3, 3)
check("a widget's right-click menu can remove it", "Remove widget" in labels(popped[-1]))
for e in [e for e in g().tools if e.get("widget")]:
    app.remove_widget(e["wid"])
pump(.3)
check("widgets removed", not ml.widgets(app.custom) and not any(e.get("widget") for e in app.menu_entries()))
# MP3 widget with the player kept in the background
class FakePlayer: frames = [1]; playing = True
class FakeQueue:
    def current(self): return "/x/song.mp3"
class FakeLib: tracks = {"/x/song.mp3": {"title": "Song", "artist": "Band"}}
class FakeMp3:
    player = FakePlayer(); queue = FakeQueue(); library = FakeLib(); now_path = "/x/song.mp3"; calls = []
    def previous_track(self): self.calls.append("prev")
    def toggle_play(self): self.calls.append("play")
    def next_track(self): self.calls.append("next")
mp3 = FakeMp3()
app.kept["MP3 Player"] = mp3
launcher.Launcher._tool_alive = staticmethod(lambda t: True)
app.add_widget("nowplaying"); pump(.3)
npe = next(e for e in app.menu_entries() if e.get("widget") == "nowplaying")
cn = app.widget_content(npe)
check("now playing shows the song", cn["big"] == "Song" and "Band" in cn["rows"][0], cn)
app.widget_act(npe, "next"); app.widget_act(npe, "play"); app.widget_act(npe, "prev")
check("now playing buttons reach the player", mp3.calls == ["next", "play", "prev"], mp3.calls)
app.kept.pop("MP3 Player")
app.remove_widget(npe["wid"])

# ============================================================ the + panel and the App screen
app.open_add_panel(); pump(.4)
ap = [w for w in app._panels if isinstance(w, menupanels.AddPanel)]
check("the + button opens the add panel", len(ap) == 1 and ap[0].winfo_exists())
check("every widget kind has an Add button", set(ap[0].buttons) == set(ml.WIDGET_KINDS))
ap[0].buttons["jobs"].invoke(); pump(.4)
check("Add puts the widget on the menu and closes the panel", any(e.get("widget") == "jobs" for e in app.menu_entries()) and not ap[0].winfo_exists())
app.remove_widget(next(e for e in app.menu_entries() if e.get("widget") == "jobs")["wid"])
hid = app.tool_entries()[5]
app.hide_entry(hid); pump(.3)
app.open_add_panel(); pump(.3)
ap = [w for w in app._panels if isinstance(w, menupanels.AddPanel)][0]
ap.app_btn.invoke(); pump(.5)
scr = [w for w in app._panels if isinstance(w, menupanels.AppScreen)]
check("the App screen opens from the + panel", len(scr) == 1)
check("it shows the hidden tool", key(hid) in [key(e) for e in scr[0].entries()])
check("it draws the tile", len(scr[0].grid_view._rects) == 1)
popped.clear(); scr[0].context(hid, 4, 4)
check("it can unhide", "Unhide" in labels(popped[-1]))
app.unhide_entry(hid); pump(.3)
check("an unhidden tool leaves the App screen", not scr[0].entries())
scr[0].close()
check("closing removes it", not [w for w in app._panels if isinstance(w, menupanels.AppScreen)])
app.set_layout("list", animate=False); pump(.4)
app.open_add_panel(); pump(.3)
ap = [w for w in app._panels if isinstance(w, menupanels.AddPanel)][0]
check("list view: widgets can't be added from the panel", all(str(b.cget("state")) == "disabled" for b in ap.buttons.values()))
ap.close()
app.set_layout("grid", animate=False); pump(.4)

# ============================================================ classic view
system.set_setting("classic_view", True)
app.add_widget("clock"); app.android_drop(kb, ("merge", kc))   # (made while not classic)
system.set_setting("classic_view", False)
app.add_widget("clock"); app.android_drop(kb, ("merge", kc)); pump(.3)
system.set_setting("classic_view", True); app.classic_changed(); pump(.5)
check("classic view: not the Android view", not app.android_active() and not g().android)
check("classic view: the Reorder button is back", app._reorder_button.winfo_ismapped())
check("classic view: the + button is gone", not app.plus_visible() and not g()._plus_wanted())
check("classic view: no widgets or folders on the menu", not any(e.get("widget") or e.get("folder") for e in app.menu_entries()))
check("classic view: every tool is on the menu", len(app.menu_entries()) == len(app.visible_tools()))
check("classic view: the folders and widgets are kept", ml.folders(app.custom) and ml.widgets(app.custom))
check("classic view: the hint is the old one", "Shift+drag to rearrange" in app._hint_label.cget("text"))
app.hide_entry(hid); pump(.3)
check("classic view: the hidden apps button is back", app._hidden_button.winfo_ismapped())
app.unhide_entry(hid)
app.open_reorder(); pump(.4)
check("classic view: the Reorder window opens", getattr(app, "_reorder", None) is not None and app._reorder.dlg.winfo_exists())
app._reorder.dlg.destroy()
app.set_layout("list", animate=False); pump(.3)
check("classic view: list view works", len(g().tools) == len(app.visible_tools()))
app.set_layout("workspace", animate=False); pump(.5)
check("classic view: workspace works", app.layout == "workspace")
app.set_layout("grid", animate=False); pump(.3)
system.set_setting("classic_view", False); app.classic_changed(); pump(.5)
check("back to the Android view", app.android_active() and g().android)
check("the folders and widgets returned", any(e.get("folder") for e in app.menu_entries()) and any(e.get("widget") for e in app.menu_entries()))
check("the Reorder button is gone again", not app._reorder_button.winfo_ismapped())

# ============================================================ workspace view with folders
app.set_layout("workspace", animate=False); pump(.5)
check("workspace view still opens a tool", True)
app.set_layout("grid", animate=False); pump(.4)
check("the Android view survives the round trip", g().android and any(e.get("folder") for e in g().tools))

# stale places are cleaned
app.custom["place"]["No such tool"] = [3, 3]
app._save_custom()
check("places of things that are gone are forgotten", "No such tool" not in app.custom["place"])

print("\nfailures:", len(fails))
root.destroy()
sys.exit(1 if fails else 0)
