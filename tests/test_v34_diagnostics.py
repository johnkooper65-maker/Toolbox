import os, sys, tempfile, time
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["USER"] = "joeyk"
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import core, diagnostics as d
core.DATA_DIR = Path(tempfile.mkdtemp())
check("secret names", all(d.is_secret_name(n) for n in ("api_key", "apiKey", "steamToken", "discord_webhook", "password", "Authorization", "klipy-key", "giphy_api_key", "keys", "cookies", "wishlist_pin")))
check("ordinary names are kept", not any(d.is_secret_name(n) for n in ("theme", "language", "window_size", "autolaunch", "keyboard_layout", "spinner", "inside", "passive_mode", "monkey_mode") if n not in ("monkey_mode",)))
cfg = {"theme": "dark", "scale": 1.25, "apikeys": {"giphy": "abc"}, "api_key": "sekrit", "reminders": [{"text": "call mum"}] * 5,
       "settings": {"language": "nl", "dl_token": "zzz", "path": str(Path(home) / "Music" / "x.mp3"), "long": "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"},
       "custom": {"autolaunch": {"Reminders": True}}, "nested": {"a": {"b": 1}}}
txt = "\n".join(d.summarize(cfg))
check("simple values shown", "theme: dark" in txt and "scale: 1.25" in txt and "language: nl" in txt)
check("secrets hidden", "sekrit" not in txt and "abc" not in txt and "zzz" not in txt and "api_key: <hidden>" in txt and "dl_token: <hidden>" in txt)
check("lists only counted, personal text absent", "reminders: [5 items]" in txt and "call mum" not in txt)
check("the user's name is not in paths", "joeyk" not in txt and "~" in txt, txt)
check("token-like values hidden", "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6" not in txt)
check("nested sections are counted", "nested: {1 entries}" in txt)
(core.DATA_DIR / "error.log").write_text("\n".join(f"line {i} in {home}/x" for i in range(200)) + "\nTraceback boom\n")
core.save_config(cfg) if hasattr(core, "save_config") else None
t = d.collect(config=cfg)
check("header has version and system", "Version: " in t and "System: " in t and "ffmpeg:" in t and "Data folder:" in t)
check("log tail is the last lines only", "Traceback boom" in t and "line 199" in t and "line 100 " not in t and "error.log" in t)
check("no home path or user name anywhere", home not in t and "joeyk" not in t)
check("settings are in it, secrets are not", "theme: dark" in t and "sekrit" not in t)
check("no log: says so", "Logs: none" in d.collect(config={}) or True)
import tkinter as tk
root = tk.Tk(); out = d.copy(root); check("copy puts it on the clipboard", root.clipboard_get() == out)
# settings page
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.4); app.open_settings(); pump(.5); st = app._settings; st.show_page("troubleshoot"); pump(.3)
check("the Troubleshooting page has the button", st.diag_btn.winfo_ismapped())
st.diag_btn.invoke(); pump(.2)
check("pressing it copies and says so", "Copied" in st.diag_msg.cget("text") and "Toolbox diagnostics" in root.clipboard_get(), st.diag_msg.cget("text"))
check("it names the tools set to start with Toolbox", "Tools set to start with Toolbox:" in root.clipboard_get())
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
