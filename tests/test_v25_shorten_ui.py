import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app.tools import urlshortener as us
from toolbox_app import shorten_engine as sh, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("800x900")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=5):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
class R:
    def __init__(s, st, d): s.status_code = st; s._d = d
    def json(s): return s._d
sent = []
def post(url, **kw): sent.append(kw["json"]); return R(201, {"short_url": f"https://spoo.me/k{len(sent)}"})
us.UrlShortenerTool.post = staticmethod(post)
us.UrlShortenerTool.get = staticmethod(lambda url, **kw: R(200, {"shorturl": "https://is.gd/zz"}))
tool = us.UrlShortenerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.2)
check("starts on spoo with 1 week", tool.provider() == "spoo" and tool.expiry_box.get() == "1 week")
check("empty url refused", tool.shorten() is False and "Paste" in tool.status.cget("text"))
tool.url_var.set("example.com/page")
check("shorten starts", tool.shorten() and tool.busy)
check("second press ignored while busy", tool.shorten() is False)
check("finishes", until(lambda: not tool.busy))
check("result shown + copied", tool.result_var.get() == "https://spoo.me/k1" and tool.clipboard_get() == "https://spoo.me/k1")
check("expiry text", "Stops working in 6 days" in tool.expiry_label.cget("text") or "in 7 days" in tool.expiry_label.cget("text") or "in 6 days" in tool.expiry_label.cget("text"), tool.expiry_label.cget("text"))
exp = sent[0]["expire_after"] - time.time()
check("1 week sent as expire_after", abs(exp - 7 * 86400) < 10 and sent[0]["long_url"] == "https://example.com/page", sent[0])
check("history row", len(tool.history) == 1 and len(tool.tree.get_children()) == 1)
# custom expiry
tool.expiry_box.set("Custom..."); tool._expiry_changed(); pump(.05)
check("custom row visible", bool(tool.custom_row.winfo_ismapped()))
tool.custom_amount.set("x"); check("bad custom refused", tool.shorten() is False and "number" in tool.status.cget("text"))
tool.custom_amount.set("2"); tool.custom_unit.set("hours"); tool.alias_var.set("my-name"); tool.clicks_var.set("5")
tool.shorten(); until(lambda: not tool.busy)
check("custom 2h + alias + clicks sent", abs(sent[1]["expire_after"] - time.time() - 7200) < 10 and sent[1]["alias"] == "my-name" and sent[1]["max_clicks"] == 5, sent[1])
tool.expiry_box.set("Never"); tool.alias_var.set(""); tool.clicks_var.set("")
tool.shorten(); until(lambda: not tool.busy)
check("never sends no expiry", "expire_after" not in sent[2] and tool.expiry_label.cget("text") == "Never expires", sent[2])
tool.clicks_var.set("abc"); check("bad clicks refused", tool.shorten() is False and "whole number" in tool.status.cget("text")); tool.clicks_var.set("")
tool.alias_var.set("a"); check("bad alias refused", tool.shorten() is False); tool.alias_var.set("")
# is.gd
tool.provider_box.set(sh.PROVIDERS["isgd"]["label"]); tool._provider_changed(); pump(.05)
check("isgd disables expiry + clicks", str(tool.expiry_box.cget("state")) == "disabled" and str(tool.clicks_entry.cget("state")) == "disabled" and not tool.custom_row.winfo_ismapped())
tool.shorten(); until(lambda: not tool.busy)
check("isgd result", tool.result_var.get() == "https://is.gd/zz" and tool.expiry_label.cget("text") == "Never expires")
tool.provider_box.set(sh.PROVIDERS["spoo"]["label"]); tool._provider_changed()
check("back to spoo re-enables", str(tool.expiry_box.cget("state")) == "readonly" and str(tool.clicks_entry.cget("state")) == "normal")
# errors
us.UrlShortenerTool.post = staticmethod(lambda url, **kw: R(429, {"error": "slow", "code": "rate"}))
tool.shorten(); until(lambda: not tool.busy)
check("rate limit message", "Wait a minute" in tool.status.cget("text") and tool.go_btn.cget("state") == "normal")
def boom(url, **kw): raise OSError("x")
us.UrlShortenerTool.post = staticmethod(boom); tool.shorten(); until(lambda: not tool.busy)
check("network message", "internet connection" in tool.status.cget("text"))
us.UrlShortenerTool.post = staticmethod(post)
# history
n0 = len(tool.history)
tool.tree.selection_set(tool.tree.get_children()[0]); check("copy selected", tool.copy_selected() and tool.clipboard_get() == tool.history[-1]["short_url"])
tool.tree.selection_remove(tool.tree.selection()); check("copy selected with none", tool.copy_selected() is False)
tool.history[0]["expires"] = time.time() - 5
messagebox.askyesno = lambda *a, **k: False
check("remove expired declined", tool.remove_expired() == 0 and len(tool.history) == n0)
messagebox.askyesno = lambda *a, **k: True
check("remove expired", tool.remove_expired() == 1 and len(tool.history) == n0 - 1)
check("none expired message", tool.remove_expired() == 0 and "None" in tool.status.cget("text"))
opened = []
import webbrowser; webbrowser.open = lambda u: opened.append(u) or True
check("open", tool.open_last() and opened == [tool.last["short_url"]])
saved = core.load_config().get("urlshortener", {})
check("saved", saved.get("provider") == "spoo" and len(saved.get("history", [])) == n0 - 1, saved.get("provider"))
tool.destroy()
# new tool instance restores
tool2 = us.UrlShortenerTool(root, lambda: None); pump(.1)
check("restored", len(tool2.history) == n0 - 1 and tool2.expiry_box.get() == "Never")
tool2.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
