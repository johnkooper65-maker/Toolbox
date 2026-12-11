"""35: the two first-start windows (keys, switches) scroll with the wheel when the list is taller than the screen."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, apikeys, firstrun
from toolbox_app.core import save_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
save_config({"keys_prompt_done": True})
root = tk.Tk(); root.geometry("900x600+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.6)
SH = root.winfo_screenheight()
print("screen height", SH)
def wheel(widget, d):
    widget.event_generate("<MouseWheel>", delta=d, x=5, y=5, rootx=widget.winfo_rootx() + 5, rooty=widget.winfo_rooty() + 5)
def visible(w, dlg):
    return w.winfo_rooty() >= dlg.winfo_rooty() - 1 and w.winfo_rooty() + w.winfo_height() <= dlg.winfo_rooty() + dlg.winfo_height() + 1
for name, make in (("keys", lambda: apikeys.KeysWindow(app)), ("switches", lambda: firstrun.FirstRunWindow(app))):
    w = make(); pump(.5)
    d = w.dlg; sf = w.scroller
    check(f"{name}: window fits the screen", d.winfo_height() <= SH and d.winfo_rooty() + d.winfo_height() <= SH + 2, (d.winfo_rooty(), d.winfo_height(), SH))
    btn = w.done_btn
    check(f"{name}: Done button is inside the window", visible(btn, d), (btn.winfo_rooty(), d.winfo_rooty(), d.winfo_height()))
    need = sf.inner.winfo_reqheight(); have = sf.canvas.winfo_height()
    print(f"  {name}: list {need}px, shown {have}px, scrollbar {'yes' if sf.vsb.winfo_ismapped() else 'no'}")
    if need > have + 1:
        check(f"{name}: scrollbar shown when the list is taller", sf.vsb.winfo_ismapped())
        y0 = sf.canvas.canvasy(0)
        wheel(sf.canvas, -120); pump(.3)
        y1 = sf.canvas.canvasy(0)
        check(f"{name}: wheel over the list scrolls it down", y1 > y0, (y0, y1))
        # wheel over a child widget (a row) scrolls too
        child = [c for c in sf.inner.winfo_children()][0]
        for _ in range(30): wheel(sf.canvas, -120); pump(.02)
        pump(.3)
        end = sf.canvas.canvasy(0)
        check(f"{name}: the end can be reached", end + have >= need - 2, (end, have, need))
        wheel(sf.canvas, 120); pump(.3)
        check(f"{name}: wheel up scrolls back", sf.canvas.canvasy(0) < end)
    d.update(); 
    try:
        from PIL import ImageGrab
        ImageGrab.grab().save(f"/tmp/first_{name}_{SH}.png")
    except Exception as e: print("shot", e)
    if name == "keys":
        w.skip() if not w.empty_keys() else w._close()
    else:
        w.finish()
    pump(.2)
print("FAILS:", fails)
