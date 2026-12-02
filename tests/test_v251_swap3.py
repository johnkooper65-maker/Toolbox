"""V25.1: the quick-swap area in the top right shows the last three tools used, side by side."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks
from toolbox_app.core import save_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1000x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
E = {e["name"]: e for e in app.all_tools()}
A, B, C, D, F = (E[n] for n in ("Dice & Coin", "Reminders", "Audio splitter", "URL Shortener", "Silly"))
def targets(): return [b._swap_target for b in app.tool._swap_btns]
def go(e): app.show_menu(); pump(.1); app.open_entry(e); pump(.25)
go(A); check("first tool: no buttons", targets() == [])
go(B); check("one tool before: one button", targets() == [A])
go(C); check("two before: two buttons, newest first", targets() == [B, A])
go(D); check("three before: three buttons", targets() == [C, B, A])
go(F); check("only the last three are shown", targets() == [D, C, B], [t["name"] for t in targets()])
btns = app.tool._swap_btns
check("they sit next to each other on the right of the top bar", all(b.master is app.tool.top_bar and b.pack_info()["side"] == "right" for b in btns))
xs = [b.winfo_rootx() for b in btns]
check("newest is the one at the edge, the others right beside it", xs[0] > xs[1] > xs[2] and xs[0] - xs[1] < 80 and xs[1] - xs[2] < 80, xs)
check("all carry their tool's icon", all(b.cget("image") != "" for b in btns))
check("first button is still _swap_btn", app.tool._swap_btn is btns[0])
btns[2].invoke(); pump(.3)
check("clicking the third opens that tool", app.current_entry is B)
check("and the row is now the last three before it", targets() == [F, D, C], [t["name"] for t in targets()])
app.tool._swap_btns[0].invoke(); pump(.3)
check("clicking the nearest swaps to the tool just used", app.current_entry is F and targets() == [B, D, C])
app.open_entry(F); pump(.2)
check("reopening the same tool changes nothing", targets() == [B, D, C])
orig = app.is_disabled
app.is_disabled = lambda e: e is D
go(A); check("a switched-off tool is skipped, the next one takes its place", D not in targets() and len(targets()) == 3, [t["name"] for t in targets()])
app.is_disabled = orig
check("swap_target() is the first of them", app.swap_target() is targets()[0])
tip_ok = all(hasattr(b, "_swap_target") for b in app.tool._swap_btns); check("every button knows its target", tip_ok)
root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
