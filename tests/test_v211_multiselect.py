"""v21.1: Ctrl+click multi-select on the menu + bulk Favorite / Hide / Desktop shortcuts."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, system
from toolbox_app.core import save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
shown = {"info": [], "warn": []}
messagebox.showinfo = lambda *a, **k: shown["info"].append(a[1] if len(a) > 1 else "")
messagebox.showwarning = lambda *a, **k: shown["warn"].append(a[1] if len(a) > 1 else "")
sc_calls = []
system.create_desktop_shortcut = lambda title, eid, image: (sc_calls.append(title), (True, ""))[1]
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

root = tk.Tk(); root.geometry("1000x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.6)
g = app.grid_widget
def entry(name): return next(e for e in app.all_tools() if e["name"] == name)
def rect_at(i):
    x1, y1, x2, y2 = g._rects[i]
    return (x1 + x2) // 2, (y1 + y2) // 2
def click(i, ctrl=False, button=1):
    cx, cy = rect_at(i)
    seq = f"<{'Control-' if ctrl else ''}Button-{button}>"
    g.canvas.event_generate(seq, x=int(cx), y=int(cy))
    pump(.15)

def highlight_count():
    return sum(1 for item in g.canvas.find_all() if g.canvas.type(item) == "rectangle")

check("nothing selected at start", not g.selected and highlight_count() == 0)
click(0, ctrl=True)
check("ctrl+click selects one tile", len(g.selected) == 1 and highlight_count() == 1)
click(1, ctrl=True)
check("ctrl+click adds a second", len(g.selected) == 2 and highlight_count() == 2)
click(1, ctrl=True)
check("ctrl+click again deselects it", len(g.selected) == 1 and highlight_count() == 1)
click(1, ctrl=True)
check("back to two selected", len(g.selected) == 2)

# right-click outside the opened context on a NON-selected tile resets selection and shows the single menu
popups = []
orig_single = app.context_menu
app.context_menu = lambda e, x, y: (popups.append(("single", e["name"])), None)[1]
orig_bulk = app.selection_context_menu
app.selection_context_menu = lambda es, x, y: (popups.append(("bulk", [e["name"] for e in es])), None)[1]
click(4, ctrl=False, button=3)
check("right-click on an UNselected tile shows the single menu and clears selection", popups[-1][0] == "single" and not g.selected)

click(0, ctrl=True); click(1, ctrl=True)
check("re-selected two", len(g.selected) == 2)
click(0, ctrl=False, button=3)
check("right-click on a SELECTED tile (2+) shows the bulk menu for both", popups[-1] == ("bulk", sorted([g.tools[0]["name"], g.tools[1]["name"]])) or sorted(popups[-1][1]) == sorted([g.tools[0]["name"], g.tools[1]["name"]]))
check("selection survives opening the bulk menu", len(g.selected) == 2)

# a plain click opens the tool and clears selection
app.context_menu, app.selection_context_menu = orig_single, orig_bulk
t0, t1 = g.tools[0], g.tools[1]
click(2, ctrl=False, button=1)
check("plain click opens a tool and clears the selection", app.tool is not None and not getattr(app.grid_widget, "selected", None))
app.show_menu(); pump(.4)
g = app.grid_widget

# clicking empty space clears the selection
click(0, ctrl=True)
check("one selected", len(g.selected) == 1)
g.canvas.event_generate("<Button-1>", x=5, y=5)  # far corner, no tile there
pump(.2)
check("click on empty space clears selection", not g.selected and highlight_count() == 0)

# Escape clears selection
click(0, ctrl=True); click(1, ctrl=True)
check("two selected before escape", len(g.selected) == 2)
root.event_generate("<Escape>")
pump(.2)
check("Escape clears the selection", not g.selected and highlight_count() == 0)

# --- bulk Favorite ---
click(0, ctrl=True); click(1, ctrl=True)
e0, e1 = g.tools[0], g.tools[1]
check("neither is a favorite yet", not app.is_favorite(e0) and not app.is_favorite(e1))
app.bulk_favorite([e0, e1], True); pump(.3)
check("bulk favorite marks both", app.is_favorite(e0) and app.is_favorite(e1) and not app.grid_widget.selected)
app.grid_widget.selected = {app.entry_key(e0), app.entry_key(e1)}
app.bulk_favorite([e0, e1], False); pump(.3)
check("bulk un-favorite clears both", not app.is_favorite(e0) and not app.is_favorite(e1))

# --- bulk Hide ---
before = len(app.visible_tools())
app.grid_widget.selected = {app.entry_key(e0), app.entry_key(e1)}
app.bulk_hide([e0, e1]); pump(.3)
check("bulk hide removes both from the menu", len(app.visible_tools()) == before - 2 and app.is_hidden(e0) and app.is_hidden(e1) and not app.grid_widget.selected)
app.unhide_entry(e0); app.unhide_entry(e1); pump(.3)

# --- bulk Desktop shortcuts ---
sc_calls.clear()
app.grid_widget.selected = {app.entry_key(e0), app.entry_key(e1)}
app.bulk_shortcuts([e0, e1]); pump(.3)
check("bulk shortcuts creates one per tool and reports success", sorted(sc_calls) == sorted([app.title_for(e0), app.title_for(e1)]) and shown["info"] and not app.grid_widget.selected, (sc_calls, shown))
shown["info"].clear(); shown["warn"].clear()
def flaky(title, eid, image): sc_calls.append(title); return (title != app.title_for(e1), "nope")
system.create_desktop_shortcut = flaky
app.grid_widget.selected = {app.entry_key(e0), app.entry_key(e1)}
app.bulk_shortcuts([e0, e1]); pump(.2)
check("partial failure is reported", shown["warn"] and app.title_for(e1) in shown["warn"][0], shown["warn"])

# selection is pruned after hide elsewhere invalidates it, and survives layout toggle
app.show_menu(); pump(.3); g = app.grid_widget
click(0, ctrl=True); click(1, ctrl=True)
check("two selected before layout switch", len(g.selected) == 2)
app.toggle_layout(); pump(.4)
check("selection (by id) is preserved across grid/list toggle", len(app.grid_widget.selected) == 2)
app.toggle_layout(); pump(.3)

print("FAILED:" if fails else "ALL OK", fails)
sys.exit(1 if fails else 0)
