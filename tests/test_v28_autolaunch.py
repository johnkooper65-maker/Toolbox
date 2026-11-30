"""V28: 'Launch when Toolbox launches' per tool."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher
root = tk.Tk(); root.geometry("1000x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
app = launcher.Launcher(root); pump(.5)
paint = app.entry_by_id("Paint"); dice = app.entry_by_id("Dice & Coin")
check("off by default", not app.is_autolaunch(paint) and app.launch_at_start() == [])
check("turning it on also turns on keep-open", app.set_autolaunch(paint, True) and app.is_autolaunch(paint) and app.is_keep_open(paint))
app.set_autolaunch(dice, True)
check("both are remembered", app.custom["autolaunch"] == ["Paint", "Dice & Coin"])
check("nothing runs yet", "Paint" not in app.kept)
started = app.launch_at_start(); pump(1.2)
check("launch_at_start starts them", started == ["Paint", "Dice & Coin"] and "Paint" in app.kept and "Dice & Coin" in app.kept, (started, list(app.kept)))
check("hidden: the menu stays on screen", app.tool is None and not app.kept["Paint"].winfo_ismapped() and app.is_open(paint))
check("a second call doesn't start them twice", app.launch_at_start() == [])
tp = app.kept["Paint"]
app.open_entry(paint); pump(.5)
check("opening it shows the one that is already running", app.tool is tp and tp.winfo_ismapped())
app.tool.go_back(); pump(.3)
check("and it keeps running behind the menu", app.is_open(paint))
# switching keep-open off also switches the launch off
check("keep-open off clears launch", app.set_keep_open(paint, False) and not app.is_autolaunch(paint) and "Paint" not in app.kept)
check("the other one stays", app.is_autolaunch(dice))
app.set_autolaunch(dice, False)
check("launch off leaves keep-open on", not app.is_autolaunch(dice) and app.is_keep_open(dice))
# saved
from toolbox_app.core import load_config
check("saved to the config", load_config()["menu"]["autolaunch"] == [])
# Settings page
app.set_autolaunch(paint, True)
app.open_settings(); pump(.6); st = app._settings; st.show_page("tools"); pump(.3)
check("a launch switch per tool", len(st.launch_switches) == len(st.keep_switches) and st.launch_switches["Paint"].on)
st.launch_switches["Dice & Coin"].toggle(); pump(.2)
check("flipping launch on turns the keep switch on too", app.is_autolaunch(dice) and app.is_keep_open(dice) and st.keep_switches["Dice & Coin"].on)
st.keep_switches["Dice & Coin"].toggle(); pump(.3)
check("flipping keep off turns the launch switch off", not app.is_autolaunch(dice) and not st.launch_switches["Dice & Coin"].on)
# a tool that fails to start doesn't stop the others
app.set_autolaunch(dice, True)
app.drop_all_kept(); pump(.2)
orig = app.start_in_background
def flaky(entry):
    if launcher.entry_id(entry) == "Paint": raise RuntimeError("boom")
    return orig(entry)
app.start_in_background = flaky
app.launch_at_start(); pump(1.2)
check("one failure doesn't stop the rest", "Dice & Coin" in app.kept)
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
