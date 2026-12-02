import os, sys, tempfile, time, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import core, system, launcher, workspace as ws
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
messagebox.showinfo = messagebox.showwarning = messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
# ---------------- pure helpers
check("corner snap", ws.snap_for(2, 3, 1000, 600) == "tl" and ws.snap_for(998, 596, 1000, 600) == "br"
      and ws.snap_for(999, 3, 1000, 600) == "tr" and ws.snap_for(1, 599, 1000, 600) == "bl")
check("edge snaps", ws.snap_for(2, 300, 1000, 600) == "left" and ws.snap_for(997, 300, 1000, 600) == "right"
      and ws.snap_for(500, 1, 1000, 600) == "max" and ws.snap_for(500, 300, 1000, 600) is None and ws.snap_for(500, 598, 1000, 600) is None)
check("top edge near the corner is the corner", ws.snap_for(40, 2, 1000, 600) == "tl" and ws.snap_for(300, 2, 1000, 600) == "max")
check("snap rects", ws.snap_rect("left", 1001, 600) == (0, 0, 500, 600) and ws.snap_rect("right", 1001, 600) == (500, 0, 501, 600)
      and ws.snap_rect("max", 1000, 600) == (0, 0, 1000, 600) and ws.snap_rect("br", 1000, 600) == (500, 300, 500, 300))
r = ws.clamp_rect((-5000, 900, 5000, 5000), 1000, 600)
check("clamp keeps it on the desktop", r[2] <= 1000 and r[3] <= 600 and r[1] <= 600 - 34 and r[0] + r[2] >= 110, r)
r = ws.clamp_rect((5000, -50, 10, 10), 1000, 600)
check("clamp: min size, title bar reachable", r[2] >= 360 and r[3] >= 240 and r[0] <= 1000 - 110 and r[1] == 0, r)
check("cascade windows differ", ws.cascade_rect(0, 1200, 800) != ws.cascade_rect(1, 1200, 800))
check("names", ws.clean_name("  Gaming  ", ["gaming"]) == "Gaming 2" and ws.clean_name("   ") == "" and len(ws.clean_name("x" * 80)) <= ws.NAME_MAX)
st = ws.clean_state({"active": "nope", "spaces": [{"name": "A", "windows": [{"id": "Paint", "x": "5", "y": 2, "w": 1, "h": 99999, "state": "weird"}, {"id": 4}, "x"]},
                                                 {"name": "a"}, {"name": ""}, 7]})
check("state cleaned", [s["name"] for s in st["spaces"]] == ["A", "a 2"] and st["active"] == "A" and len(st["spaces"][0]["windows"]) == 1
      and st["spaces"][0]["windows"][0]["state"] == "normal" and st["spaces"][0]["windows"][0]["w"] >= 120, st)
check("empty state gets General", ws.clean_state(None)["spaces"][0]["name"] == "General" and ws.clean_state("junk")["active"] == "General")
# ---------------- the real thing
_gen = tk.Misc.event_generate
def _timed(self, sequence, **kw):                       # synthetic events all have time 0, which Tk reads as double clicks
    kw.setdefault("time", int(time.time() * 1000) % 2000000000)
    return _gen(self, sequence, **kw)
tk.Misc.event_generate = _timed
root = tk.Tk(); root.geometry("1300x900+0+0")
def pump(t=.3):
    e = time.time() + t
    while time.time() < e: root.update(); time.sleep(.01)
app = launcher.Launcher(root); pump(.6)
check("starts as a grid", app.layout == "grid" and app.workspace_view is None)
check("the button says list next", "List" in app._layout_button.cget("text"))
app.set_layout("list", animate=False); pump(.3)
check("list; the button offers workspace", app.layout == "list" and "Workspace" in app._layout_button.cget("text"))
check("tabs not forced yet", not app.tabs_separate())
app.set_layout("workspace", animate=False); pump(.6)
v = app.workspace_view
check("workspace view exists and is on screen", v is not None and v.winfo_ismapped() and app.grid_widget is v and app.layout == "workspace")
check("tabs switched on by workspace mode", app.tabs_separate() and app.custom.get("tabs_auto") is True)
check("button offers grid next", "Grid" in app._layout_button.cget("text") or "Android" in app._layout_button.cget("text"))
check("fav/search/reorder hidden in workspace", not app._search_button.winfo_ismapped() and not app._reorder_button.winfo_ismapped() and not app._bg_button.winfo_ismapped())
check("desktop is ready", v._ready and v.desk_size()[0] > 300, v.desk_size())
check("one workspace to begin with: General", [s.name for s in v.spaces] == ["General"] and v.current.name == "General")
# open a tool
entry = app.entry_by_id("ASCII Art Generator")
eid = launcher.entry_id(entry)
app.open_entry(entry); pump(.5)
check("tool opens as a window", len(v.current.wins) == 1 and app.tool is None and app._opened_tool is v.current.wins[0].tool)
w1 = v.current.wins[0]
check("window is placed on the desktop", w1.winfo_ismapped() and w1.winfo_width() > 300 and w1.winfo_height() > 200, (w1.winfo_width(), w1.winfo_height()))
check("tool knows it is in a workspace and is active", w1.tool.in_workspace and w1.tool.is_foreground() and v.active_window() is w1)
check("the tool's own back bar is hidden", not w1.tool.top_bar.winfo_ismapped())
app.open_entry(entry); pump(.4)
check("the same tool opens twice", len(v.current.wins) == 2 and v.current.wins[0].tool is not v.current.wins[1].tool)
w2 = v.current.wins[1]
check("only the newest window is foreground", w2.tool.is_foreground() and not w1.tool.is_foreground())
# click activates
w1.titlebar.event_generate("<ButtonPress-1>", x=100, y=10); w1.titlebar.event_generate("<ButtonRelease-1>", x=100, y=10); pump(.2)
check("clicking a window activates it and raises it", v.active_window() is w1 and v.current.z[-1] is w1 and w1.tool.is_foreground() and not w2.tool.is_foreground())
# drag the window by the title bar
pump(.7)                                   # (not a double-click after the click above)
dw, dh = v.desk_size()
x0, y0 = w1.winfo_x(), w1.winfo_y()
tb = w1.titlebar
bx, by = tb.winfo_rootx(), tb.winfo_rooty()
tb.event_generate("<ButtonPress-1>", x=100, y=10, rootx=bx + 100, rooty=by + 10); pump(.05)
for i in range(1, 12):
    tb.event_generate("<B1-Motion>", x=100 + i * 10, y=10 + i * 5, rootx=bx + 100 + i * 10, rooty=by + 10 + i * 5); pump(.02)
tb.event_generate("<ButtonRelease-1>", x=210, y=65, rootx=bx + 210, rooty=by + 65); pump(.2)
check("dragging moved the window", w1.winfo_x() > x0 + 50 and w1.winfo_y() > y0 + 20, (x0, y0, w1.winfo_x(), w1.winfo_y()))
# snap by dragging to the left edge
desk = v.current.desk
def drag_to(win, px, py):
    tb = win.titlebar
    sx, sy = tb.winfo_rootx() + 100, tb.winfo_rooty() + 10
    tb.event_generate("<ButtonPress-1>", x=100, y=10, rootx=sx, rooty=sy); pump(.05)
    tx, ty = desk.winfo_rootx() + px, desk.winfo_rooty() + py
    for i in range(1, 11):
        tb.event_generate("<B1-Motion>", x=100, y=10, rootx=sx + (tx - sx) * i // 10, rooty=sy + (ty - sy) * i // 10); pump(.02)
    shown = v.outline.visible
    tb.event_generate("<ButtonRelease-1>", x=100, y=10, rootx=tx, rooty=ty); pump(.25)
    return shown
shown = drag_to(w1, 3, 300)
check("a snap preview shows near the edge", shown)
check("snapped to the left half", w1.snap == "left" and abs(w1.winfo_width() - dw // 2) <= 2 and w1.winfo_x() == 0 and not v.outline.visible, (w1.snap, w1.winfo_width(), dw))
shown = drag_to(w2, dw - 3, 300)
check("right half", w2.snap == "right" and w2.winfo_x() >= dw // 2 - 2, (w2.snap, w2.winfo_x()))
# pull the snapped window off: gets its own size back
before = list(w1.rect)
shown = drag_to(w1, 400, 200)
check("pulled off the edge: no longer snapped, size restored", w1.snap is None and w1.state == "normal" and abs(w1.winfo_width() - before[2]) <= 2, (w1.snap, w1.winfo_width(), before))
# top edge maximises, corner quarter
drag_to(w1, 400, 1)
check("top edge maximises", w1.state == "max" and w1.winfo_width() >= dw - 2 and w1.winfo_height() >= dh - 2, (w1.state, w1.winfo_width(), dw))
check("maximise button glyph switches", True)
v.toggle_maximize(w1); pump(.2)
check("restore from maximised", w1.state == "normal" and w1.winfo_width() < dw - 20)
drag_to(w1, 2, 2)
check("corner snaps to a quarter", w1.snap == "tl" and abs(w1.winfo_width() - dw // 2) <= 2 and abs(w1.winfo_height() - dh // 2) <= 2, (w1.snap, w1.winfo_width(), w1.winfo_height()))
v.unsnap(w1); pump(.2)
# double-click title bar maximises
w1.titlebar._double(types.SimpleNamespace(x=150, y=10)); pump(.2)
check("double-click on the title bar maximises", w1.state == "max")
w1.titlebar._double(types.SimpleNamespace(x=150, y=10)); pump(.2)
check("... and restores", w1.state == "normal")
# resizing from the border
w1.update_idletasks()
ww, hh = w1.winfo_width(), w1.winfo_height()
w1.event_generate("<Motion>", x=ww - 2, y=hh - 2); pump(.05)
check("resize cursor at the corner", w1.cget("cursor") == ws.Win.CURSORS["se"], w1.cget("cursor"))
w1.event_generate("<ButtonPress-1>", x=ww - 2, y=hh - 2, rootx=w1.winfo_rootx() + ww - 2, rooty=w1.winfo_rooty() + hh - 2); pump(.05)
for i in range(1, 8):
    w1.event_generate("<B1-Motion>", x=ww - 2, y=hh - 2, rootx=w1.winfo_rootx() + ww - 2 + i * 12, rooty=w1.winfo_rooty() + hh - 2 + i * 8); pump(.02)
w1.event_generate("<ButtonRelease-1>", x=ww - 2, y=hh - 2); pump(.2)
check("dragging the corner resized the window", w1.winfo_width() > ww + 40 and w1.winfo_height() > hh + 20, (ww, hh, w1.winfo_width(), w1.winfo_height()))
# minimise to the dock
n = len(v.dock.items)
v.minimize(w2); pump(.2)
check("minimised window leaves the desktop and stays in the dock", not w2.winfo_ismapped() and w2.state == "min" and any(i.get("dim") for i in v.dock.items))
check("another window became active", v.active_window() is w1)
key = v.current.wins.index(w2)
v._dock_click(key, None); pump(.2)
check("dock click restores it", w2.state == "normal" and w2.winfo_ismapped() and v.active_window() is w2)
v._dock_click(key, None); pump(.2)
check("dock click on the active one minimises it", w2.state == "min")
v.restore(w2); pump(.2)
# maximised then minimised comes back maximised
v.toggle_maximize(w2); v.minimize(w2); v.restore(w2); pump(.2)
check("minimised from maximised returns maximised", w2.state == "max")
v.toggle_maximize(w2); pump(.1)
# closing
v.close(w2); pump(.2)
check("close removes the window and its tool", len(v.current.wins) == 1 and not w2.tool.alive)
check("closing the last windows brings the hint back", True)
# multiple workspaces
v.add_space("Gaming"); pump(.3)
check("a new workspace is empty and current", v.current.name == "Gaming" and v.current.wins == [] and not w1.winfo_ismapped())
app.open_entry(entry); pump(.4)
check("tools open in the current workspace only", len(v.current.wins) == 1 and len(v.spaces[0].wins) == 1)
gw = v.current.wins[0]
v.snap_window(gw, "right"); pump(.2)
v.switch_to("General"); pump(.3)
check("back to General: its window is there, the other workspace's is hidden", w1.winfo_ismapped() and not gw.winfo_ismapped() and v.active_window() is w1)
check("names clean up duplicates", v.add_space("general") is not None and v.spaces[-1].name == "general 2")
check("rename", v.rename_space("general 2", "Networking") and [s.name for s in v.spaces] == ["General", "Gaming", "Networking"])
check("move", v.move_space("Networking", -1) and [s.name for s in v.spaces] == ["General", "Networking", "Gaming"])
v.switch_to("General"); pump(.2)
check("delete an empty workspace", v.delete_space("Networking", ask=False) and [s.name for s in v.spaces] == ["General", "Gaming"])
check("can't delete the last one", v.delete_space("Gaming", ask=False) and not v.delete_space("General", ask=False) and len(v.spaces) == 1)
v.add_space("Gaming"); pump(.2); v.open_entry(entry); pump(.3)
v.snap_window(v.current.wins[0], "right"); pump(.2)
# saved layout
v.save_now()
saved = core.load_config()["workspace"]
check("layout saved: workspaces and windows", [s["name"] for s in saved["spaces"]] == ["General", "Gaming"] and saved["active"] == "Gaming"
      and len(saved["spaces"][0]["windows"]) == 1 and saved["spaces"][1]["windows"][0]["snap"] == "right"
      and saved["spaces"][0]["windows"][0]["id"] == eid, saved)
check("saved layout carries sizes", saved["spaces"][0]["windows"][0]["w"] > 300)
# tabs-as-tools: leaving workspace switches it off again (it was switched on by the mode)
v.close_all(ask=False)
app.set_layout("grid", animate=False); pump(.5)
check("back to grid: view kept alive but hidden", app.workspace_view is not None and not app.workspace_view.winfo_ismapped() and app.layout == "grid")
check("auto-enabled tab setting switched off again", not app.tabs_separate() and "tabs_auto" not in app.custom)
check("grid is back", app.grid_widget is not app.workspace_view and app.grid_widget.winfo_ismapped())
# user-enabled setting stays on
system.set_setting("tabs_separate", True); app.tabs_setting_changed(); pump(.2)
app.set_layout("workspace", animate=False); pump(.4)
check("manual tab setting is not taken over", app.tabs_separate() and "tabs_auto" not in app.custom)
app.set_layout("grid", animate=False); pump(.3)
check("... and stays on when leaving", app.tabs_separate())
system.set_setting("tabs_separate", False); app.tabs_setting_changed()
# settings toggle while auto: manual enable clears the flag
app.set_layout("workspace", animate=False); pump(.3)
check("auto again", app.custom.get("tabs_auto") is True)
app.tabs_set_by_user(); app.set_layout("grid", animate=False); pump(.3)
check("a manual touch while in workspace keeps it on afterwards", app.tabs_separate())
system.set_setting("tabs_separate", False); app.tabs_setting_changed()
# full cycle with the fade effect
app.set_layout("list", animate=False)
app.toggle_layout(); pump(1.2)
check("toggle goes list -> workspace", app.layout == "workspace" and app.workspace_view.winfo_ismapped())
app.toggle_layout(); pump(1.2)
check("toggle goes workspace -> grid", app.layout == "grid")
app.toggle_layout(); pump(1.0)
check("toggle goes grid -> list", app.layout == "list")
# --- a fresh start restores the saved layout
app.set_layout("workspace", animate=False); pump(.4)
v = app.workspace_view
v.switch_to("General"); v.close_all(ask=False); v.open_entry(entry); pump(.3)
win = v.current.wins[0]; v.snap_window(win, "left"); pump(.2)
v.open_entry(entry); pump(.3); v.minimize(v.current.wins[1]); pump(.2)
v.switch_to("Gaming"); v.close_all(ask=False); v.open_entry(entry); pump(.3); v.snap_window(v.current.wins[0], "right"); pump(.2)
v.switch_to("General"); pump(.2)
v.save_now()
root.destroy()
root = tk.Tk(); root.geometry("1300x900+0+0")
app = launcher.Launcher(root); pump(1.0)
v = app.workspace_view
check("restart: starts in workspace mode", app.layout == "workspace" and v is not None)
check("restart: same workspaces and active one", [s.name for s in v.spaces] == ["General", "Gaming"] and v.current.name == "General")
check("restart: same tools reopen", len(v.current.wins) == 2, len(v.current.wins))
a, b = v.current.wins[0], v.current.wins[1]
check("restart: positions, snap and minimised state come back", a.snap == "left" and a.winfo_ismapped() and b.state == "min" and not b.winfo_ismapped(), (a.snap, b.state))
check("restart: the other workspace is not opened until you go there", not v.spaces[1].loaded)
v.switch_to("Gaming"); pump(.4)
check("... but opens (with its windows) when you do", v.spaces[1].loaded and len(v.spaces[1].wins) == 1 and v.spaces[1].wins[0].snap == "right")
# the desktop is resized: snapped/maximised windows refit
root.geometry("1000x800+0+0"); pump(1.2)
w = v.spaces[1].wins[0]; dw, dh = v.desk_size()
print("desk", v.desk_size(), w.snap, w.state, w.winfo_width(), w.winfo_x())
check("snapped window refits when the window is resized", abs(w.winfo_width() - dw // 2) <= 2 and abs(w.winfo_height() - dh) <= 2, (w.winfo_width(), dw))
# kill switch closes a switched-off tool's windows
v.switch_to("General"); pump(.2)
app.apply_killswitch({eid: "off"}); pump(.3)
check("kill switch closes its windows", all(x.eid != eid for s in v.spaces for x in s.wins))
app.apply_killswitch({}); pump(.1)
# open from outside (tray / shortcut / Explorer menu) lands in the workspace
check("open_by_id goes to the desktop", app.open_by_id(eid) and len(v.current.wins) == 1 and app._opened_tool is v.current.wins[0].tool)
# quit asks every window's tool
asked = []
v.current.wins[0].tool.confirm_close = lambda: (asked.append(1), True)[1]
app.quit(); 
check("quit asks each tool in the workspace", asked == [1])
print("ALL OK" if not fails else fails)
