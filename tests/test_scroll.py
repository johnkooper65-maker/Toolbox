import os, sys, tempfile, time, subprocess, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.launcher import Launcher
from toolbox_app.registry import TOOLS
from toolbox_app import scroll
root = tk.Tk()
_orig = tk.Misc.bind_all
def _ba(self, seq, func=None, add=None):
    if func is not None and getattr(func, "__name__", "") == "handler": root._wheel_handler = func
    return _orig(self, seq, func, add)
tk.Misc.bind_all = _ba
from toolbox_app import system as _s; _s.set_setting("adult_content", True)
app = Launcher(root)
def pump(sec=.4):
    end = time.time() + sec
    while time.time() < end: root.update(); time.sleep(.02)
def shot(name):
    pump(.3); subprocess.run(["import", "-window", "root", f"/home/claude/t/{name}.png"])
def wheel(widget, delta):
    ev = types.SimpleNamespace(x_root=widget.winfo_rootx() + 5, y_root=widget.winfo_rooty() + 5, delta=delta, num=0)
    # call the registered handler through Tk by emulating: find it via a synthetic event on the widget
    h = root._wheel_handler; h(ev)
sw, sh = root.winfo_screenwidth(), root.winfo_screenheight(); print("screen", sw, sh)
pump(.5)
print("main window:", root.winfo_width(), root.winfo_height(), "min", root.minsize())
assert root.winfo_height() <= sh - 100 and root.winfo_width() <= sw - 40
root.geometry("560x340"); pump(.5); print("shrunk to", root.winfo_width(), root.winfo_height()); assert root.winfo_height() <= 345

# --- grid scrolls when there are more tools than fit
orig = app.visible_tools
app.visible_tools = lambda: orig() * 4
app.refresh_grid(); pump(.8)
g = app.grid_widget; assert g.vsb.winfo_ismapped(), "grid scrollbar missing"
y0 = g.canvas.yview()[0]; g.scroll_by(1); pump(.2); y1 = g.canvas.yview()[0]; print("grid scrolled", y0, "->", y1); assert y1 > y0
shot("grid_small")
app.visible_tools = orig; app.refresh_grid(); pump(.4)

# --- settings
root.geometry("820x600"); pump(.4)
app.open_settings(); pump(.6); w = app._settings; d = w.dlg
print("settings:", d.winfo_width(), d.winfo_height(), "resizable", d.resizable(), "scrollbar:", w.scroll.vsb.winfo_ismapped())
assert d.resizable() == (True, True) and d.winfo_height() <= sh - 100
d.geometry("660x300+50+0"); pump(.5)
assert w.scroll.vsb.winfo_ismapped(), "expected scrollbar on a short window"
shot("settings_small")
first = w.scroll.canvas.yview()[0]; w.scroll.scroll_by(5); pump(.2); assert w.scroll.canvas.yview()[0] > first
close = [c for c in d.winfo_children()[0].winfo_children() if isinstance(c, tk.Button)]
print("close button visible:", [b.winfo_ismapped() and b.winfo_rooty() + b.winfo_height() <= d.winfo_rooty() + d.winfo_height() for b in close])
assert close and close[0].winfo_ismapped()
# bigger window -> scrollbar goes away
d.geometry("500x1000+50+0"); pump(.6); print("tall settings window scrollbar:", w.scroll.vsb.winfo_ismapped())
w.close(); pump(.2)

# --- tool pages on a short window
root.geometry("760x420"); pump(.4)
bad = []
for entry in [e for e in TOOLS if not e.get("secret")]:
    try:
        app.open_entry(entry); pump(.5)
        sf = app.tool.scroller
        print(f"{entry['name']:<24} scrollbar={sf.vsb.winfo_ismapped()} inner_req={sf.inner.winfo_reqheight()} canvas_h={sf.canvas.winfo_height()}")
        if entry["name"] == "Temp Mail": shot("tempmail_small")
        if entry["name"] == "File Converter": shot("converter_small")
        # scroll the page, content should move
        if sf.vsb.winfo_ismapped():
            sf.scroll_by(3); pump(.1); assert sf.canvas.yview()[0] > 0
        app.tool.go_back(); pump(.2)
    except Exception as e:
        import traceback; traceback.print_exc(); bad.append(entry["name"])
print("failed tools:", bad); assert not bad
# on a tall window, the content fills it without a scrollbar
root.geometry("820x790"); pump(.3)
app.open_entry(TOOLS[0]); pump(.5); print("R34 on tall window scrollbar:", app.tool.scroller.vsb.winfo_ismapped())
print("ALL OK")
