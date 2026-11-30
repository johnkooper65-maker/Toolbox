import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app.tools import speedtest as st
from toolbox_app import speedtest_engine as se, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("800x900")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def pump_until(f, t=6):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
check("gauge_max", st.gauge_max(0) == 10 and st.gauge_max(9) == 10 and st.gauge_max(9.7) == 25 and st.gauge_max(94) == 100 and st.gauge_max(1e9) == 10000)

def fake(progress, cancel):
    progress("server", 0, None); progress("ping", 1, None)
    for f in (0.0, 0.5, 1.0): progress("download", f, 60 * f + (0 if f == 0 else 30)); time.sleep(.05)
    for f in (0.0, 0.5, 1.0): progress("upload", f, 20 * f + 1); time.sleep(.05)
    return {"provider": "Fake", "ping": 14.2, "jitter": 2.0, "download_mbps": 94.0, "upload_mbps": 21.0, "server": "Amsterdam",
            "sponsor": "Acme", "time": time.time()}
st.SpeedTestTool.runner = staticmethod(fake)
tool = st.SpeedTestTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.2)
check("starts idle", not tool.running and tool.start_btn.cget("text") == "Start test")
check("start", tool.start() and tool.running and tool.start_btn.cget("text") == "Stop")
check("second start ignored", tool.start() is False)
check("unit locked while running", str(tool.unit_box.cget("state")) == "disabled")
check("finishes", pump_until(lambda: not tool.running))
check("values shown", tool.value_labels["download"].cget("text") == "94.0" and tool.value_labels["upload"].cget("text") == "21.0"
      and "14" in tool.value_labels["ping"].cget("text") and "Amsterdam" in tool.server_label.cget("text"))
check("verdict", "Good" in tool.verdict_label.cget("text"))
check("history row", len(tool.history) == 1 and len(tool.tree.get_children()) == 1)
pump(.8)
check("needle reached the speed", abs(tool.current - 94.0) < 1, tool.current)
tool.set_unit("MB/s"); pump(.1)
check("unit switch converts", tool.value_labels["download"].cget("text") == "11.8" and "MB/s" in tool.tree.item(tool.tree.get_children()[0], "values")[1])
check("unit locked list", str(tool.unit_box.cget("state")) == "readonly")
tool.set_unit("bogus"); check("bad unit ignored", tool.unit == "MB/s")
cfg = core.load_config().get("speedtest", {})
check("saved", cfg.get("unit") == "MB/s" and len(cfg.get("history", [])) == 1)

# stop
def slow(progress, cancel):
    progress("download", 0.1, 5)
    for _ in range(100):
        if cancel.is_set(): raise se.Cancelled("Stopped.")
        time.sleep(.05)
    return {}
st.SpeedTestTool.runner = staticmethod(slow)
tool.start(); pump(.3); tool.toggle()
check("stop pressed", tool.phase_label.cget("text") == "Stopping...")
check("stopped", pump_until(lambda: not tool.running) and tool.verdict_label.cget("text") == "Stopped." and len(tool.history) == 1)

# errors
def broken(progress, cancel): raise se.SpeedError("The speed test server could not be reached. Check your internet connection.")
st.SpeedTestTool.runner = staticmethod(broken)
tool.start(); pump_until(lambda: not tool.running)
check("readable error", "internet connection" in tool.verdict_label.cget("text"))
def crash(progress, cancel): raise ValueError("secret internals")
st.SpeedTestTool.runner = staticmethod(crash)
tool.start(); pump_until(lambda: not tool.running)
check("unknown error is generic", "internals" not in tool.verdict_label.cget("text") and "could not be completed" in tool.verdict_label.cget("text"))

# history
messagebox.askyesno = lambda *a, **k: False
check("clear declined", tool.clear_history() is False and len(tool.history) == 1)
messagebox.askyesno = lambda *a, **k: True
check("clear accepted", tool.clear_history() and not tool.history and not tool.tree.get_children())
for i in range(40): tool.history.append({"time": time.time(), "download_mbps": 1, "upload_mbps": 1, "ping": 1, "provider": "x"})
st.SpeedTestTool.runner = staticmethod(fake); tool.start(); pump_until(lambda: not tool.running)
check("history capped", len(tool.history) == st.HISTORY_MAX)
tool.apply_theme_extras({"surface": "#101010", "fg": "#ffffff", "muted": "#555555", "accent": "#ff0000"}); pump(.1)
check("theme applied", str(tool.canvas.cget("bg")) == "#101010")
# closing while a test runs doesn't leave it running
st.SpeedTestTool.runner = staticmethod(slow); tool.start(); pump(.2); ev = tool.thread_cancel
tool.go_back(); pump(.2)
check("leaving cancels the test", ev.is_set())
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
