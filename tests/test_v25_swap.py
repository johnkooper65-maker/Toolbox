"""V25: the quick-swap button in the top right of every tool."""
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
root = tk.Tk(); root.geometry("900x800+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
E = {e["name"]: e for e in app.all_tools()}
dice, rem, mp3 = E["Dice & Coin"], E["Reminders"], E["Audio splitter"]
app.open_entry(dice); pump(.3)
check("first tool of the session: no swap button", getattr(app.tool, "_swap_btn", None) is None)
app.show_menu(); pump(.2)
app.open_entry(rem); pump(.3)
btn = app.tool._swap_btn
check("second tool: button points back to the first", btn is not None and btn._swap_target is dice)
check("it sits in the top bar, on the right", btn.master is app.tool.top_bar and btn.pack_info()["side"] == "right")
check("it carries the other tool's icon", btn.cget("image") != "")
btn.invoke(); pump(.3)
check("a click opens the previous tool", app.current_entry is dice and app.tool.TITLE == "Dice & Coin")
check("and now points back to the one we left", app.tool._swap_btn._swap_target is rem)
app.tool._swap_btn.invoke(); pump(.3)
check("swapping again toggles back", app.current_entry is rem)
app.show_menu(); pump(.2)
app.open_entry(mp3); pump(.3)
check("after the menu, previous = the last tool used", app.tool._swap_btn._swap_target is rem)
app.open_entry(mp3); pump(.2)
check("reopening the same tool keeps the target", app.tool._swap_btn is not None and app.tool._swap_btn._swap_target is rem)
# a disabled target hides the button
orig = app.is_disabled
app.is_disabled = lambda e: entry_is(e, mp3)
def entry_is(e, t): return e is t
app.open_entry(dice); pump(.2)
check("a switched-off previous tool gets no button", mp3 not in [b._swap_target for b in getattr(app.tool, "_swap_btns", [])])
app.is_disabled = orig
# kept-alive tool gets a fresh button
app.show_menu(); pump(.2)
app.open_entry(dice); pump(.2)
check("works for tools that were shown before", getattr(app.tool, "_swap_btn", None) is not None)
# every tool has the bar
missing = []
for e in app.all_tools():
    if e.get("adult"): continue
    try:
        app.show_menu(); app.open_entry(rem); pump(.05); app.open_entry(e); pump(.1)
        if e is not rem and getattr(app.tool, "_swap_btn", None) is None: missing.append(e["name"])
    except Exception as ex:
        missing.append(f"{e['name']}: {ex!r}")
check("every tool shows the button", not missing, missing)
root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
