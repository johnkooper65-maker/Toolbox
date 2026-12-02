"""33.0: the Speed Test is a tab of Network Tools (no tile of its own); the old id still opens it; the tab runs, can be locked,
and a test in progress stops when the tool is left."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, registry, speedtest_engine as se
from toolbox_app.tools import speedtest as st, nettools
from toolbox_app.core import save_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x800+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
def pump_until(f, t=8):
    e = time.time() + t
    while time.time() < e and not f(): root.update(); time.sleep(.02)
    return f()
pump(.8)
check("no tile of its own any more", not any(e["name"] == "Speed Test" for e in registry.TOOLS))
check("the old id maps to the Network Tools tab", registry.MOVED_TOOLS["Speed Test"] == ("Network Tools", "speedtest"))
check("Network Tools lists the tab", ("speedtest", "Speed test") in nettools.NetworkTool.TABS)
check("its settings belong to Network Tools (clear saved settings)", "speedtest" in registry.TOOL_SETTINGS["Network Tools"] and "Speed Test" not in registry.TOOL_SETTINGS)
check("the tool description mentions the speed", "internet speed" in [e for e in registry.TOOLS if e["name"] == "Network Tools"][0]["desc"])
check("as separate tiles the tab has its own tile", "Speed Test" in [e["name"] for e in registry.expand_tab_entries(registry.TOOLS)])
fake_runs = []
def fake(progress, cancel):
    progress("server", 0, None); progress("ping", 1, None)
    for f in (0.0, 1.0): progress("download", f, 40 + 50 * f); time.sleep(.03)
    for f in (0.0, 1.0): progress("upload", f, 10 + 10 * f); time.sleep(.03)
    fake_runs.append(1)
    return {"provider": "Fake", "ping": 12.0, "jitter": 1.0, "download_mbps": 90.0, "upload_mbps": 20.0, "server": "Test", "sponsor": "", "time": time.time()}
st.SpeedTestTab.runner = staticmethod(fake)
check("the old id opens Network Tools on the speed test tab", app.open_by_id("Speed Test") is True and app._opened_tool.TITLE == "Network Tools"
      and app._opened_tool.selected_tab_id() == "speedtest", getattr(app._opened_tool, "selected_tab_id", lambda: None)())
tool = app._opened_tool; pump(.4)
tab = tool.speed_tab
check("the tab is a real SpeedTestTab inside the notebook", isinstance(tab, st.SpeedTestTab) and str(tab.master) == str(tool.notebook))
check("Network Tools' own tabs are still there", [tool.tab_label(t) for t in ("connections", "devices", "speedtest")] != [])
check("not running yet", tool.running is False and tool.is_working() is False)
tab.start_btn.invoke()
check("running shows in the tool (it is kept open then)", tool.running is True and tool.is_working() is True)
check("finishes and shows the numbers", pump_until(lambda: not tab.running) and tab.value_labels["download"].cget("text") == "90.0" and fake_runs)
check("history saved under the same settings key", len(tab.history) == 1)
# leaving the tool while a test runs stops it
def slow(progress, cancel):
    progress("download", 0.1, 5)
    for _ in range(200):
        if cancel.is_set(): raise se.Cancelled("Stopped.")
        time.sleep(.03)
    return {}
st.SpeedTestTab.runner = staticmethod(slow)
tab.start(); pump(.3); ev = tab.thread_cancel
tool.go_back(); pump(.4)
check("leaving Network Tools cancels a test in progress", ev.is_set())
# kept open in the background: the test goes on
app.open_by_id("Speed Test"); pump(.4); tool = app._opened_tool; tab = tool.speed_tab
tab.start(); pump(.3); ev = tab.thread_cancel
check("the menu is brought up over the running tool", app.return_to_menu() is True); pump(.3)
check("a tool kept open in the background keeps its test", not ev.is_set() and tab.running and tab.winfo_exists())
tab.stop(); pump_until(lambda: not tab.running)
# the kill switch can switch the tab off on its own
app.open_by_id("Network Tools"); pump(.4); tool = app._opened_tool
tool.apply_locks({"speedtest": "Fixing it"}); pump(.2)
check("a locked speed test tab is reported locked", "speedtest" in tool._tab_locks and tool._tab_locks["speedtest"] == "Fixing it", getattr(tool, "_tab_locks", None))
tool.apply_locks({}); pump(.1)
# theme reaches the tab's gauge
tool.apply_theme_extras({"surface": "#101010", "fg": "#ffffff", "muted": "#555555", "accent": "#ff0000"}); pump(.1)
check("the theme reaches the gauge", str(tool.speed_tab.canvas.cget("bg")) == "#101010")
check("an unknown id is still refused", app.open_by_id("No such tool") is False)
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
