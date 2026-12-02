"""The SpicyChat tool: the address rules, the toolbar, the failure box, the unlock code and the tile (a fake `tkwry` stands in for
the browser engine; on Windows a real WebView is created too)."""
import os, sys, tempfile, time, types
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
os.environ.setdefault("TOOLBOX_NO_KEYS_WINDOW", "1")
fails = 0
def check(n, c, x=""):
    global fails
    print(("ok   " if c else "FAIL ") + n + ("" if c else "  -> %r" % (x,)))
    fails += 0 if c else 1
from toolbox_app import core
core.DATA_DIR = type(core.DATA_DIR)(tempfile.mkdtemp())
import tkinter as tk
from tkinter import ttk
from toolbox_app.tools import spicychat as sp

# ---- the address rules
ca = sp.clean_address
check("empty goes home", ca("") == sp.HOME and ca("   ") == sp.HOME)
check("a full web address stays", ca("https://spicychat.ai/chat/1") == "https://spicychat.ai/chat/1" and ca("http://example.com") == "http://example.com")
check("a bare host gets https", ca("spicychat.ai") == "https://spicychat.ai" and ca("example.com/a?b=1") == "https://example.com/a?b=1")
check("other text becomes a search", ca("cats and dogs").startswith(sp.SEARCH_URL + "cats") and ca("hello").startswith(sp.SEARCH_URL))
check("other schemes are refused", all(ca(x) == "" for x in ("javascript:alert(1)", "file:///C:/x", "data:text/html,hi", "mailto:a@b.c", "ftp://x.y/z", "blob:https://x/y", "https://a b.c")))
check("about:blank is fine", ca("about:blank") == "about:blank")
check("allowed() agrees", sp.allowed("https://a.b") and sp.allowed("HTTP://a.b") and not sp.allowed("javascript:1") and not sp.allowed("file:///x") and not sp.allowed(None))

# ---- a fake tkwry
log = []
class Resp: Deny = "DENY"; Allow = "ALLOW"
class FakeSession:
    def __init__(self, data_directory=None): self.dir = data_directory; self.closed = False; os.makedirs(data_directory, exist_ok=True)
    def close(self): self.closed = True; log.append("session closed")
class FakeWebView(tk.Frame):
    last = None
    fail_with = None
    def __init__(self, frame, **kw):
        super().__init__(frame)
        if FakeWebView.fail_with is not None: raise FakeWebView.fail_with
        self.kw = kw; self._url = kw.get("url"); self.history = [self._url]; self.pos = 0; self.cleared = 0; FakeWebView.last = self
    @property
    def url(self): return self.history[self.pos]
    def load_url(self, url): self.history = self.history[:self.pos + 1] + [url]; self.pos += 1; log.append(("load", url))
    def pack(self, **kw): self.master.pack(**kw); log.append("packed")
    def reload(self): log.append("reload")
    def go_back(self): self.pos -= 1; log.append("back")
    def go_forward(self): self.pos += 1; log.append("forward")
    def can_go_back(self): return self.pos > 0
    def can_go_forward(self): return self.pos < len(self.history) - 1
    def clear_all_browsing_data(self): self.cleared += 1
fake = types.ModuleType("tkwry"); fake.WebView = FakeWebView; fake.WebSession = FakeSession; fake.NewWindowResponse = Resp
sys.modules["tkwry"] = fake

root = tk.Tk(); root.geometry("900x600")
errs = []; root.report_callback_exception = lambda *a: errs.append(a)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)

tab = sp.SpicyChatTab(root); tab.pack(fill="both", expand=True); pump(.1)
check("before it starts nothing is created", tab.web is None and not tab.started)
tab.start(); pump(.1)
w = FakeWebView.last
check("the browser's host frame is packed through the library", "packed" in log and w.master.winfo_manager() == "pack")
check("it starts on SpicyChat with a login folder of its own", w is not None and w.kw["url"] == sp.HOME and tab.session.dir == str(core.DATA_DIR / "spicychat_web") and os.path.isdir(tab.session.dir), (w and w.kw.get("url")))
check("it is given the safe settings", w.kw["session"] is tab.session and callable(w.kw["navigation_policy"]) and w.kw["on_new_window"] and not w.kw.get("untrusted") and "app" not in w.kw)
tab.start(); check("starting twice does not make a second browser", FakeWebView.last is w)
check("back and forward start off, the others work", str(tab.back_btn.cget("state")) == "disabled" and str(tab.forward_btn.cget("state")) == "disabled" and str(tab.go_btn.cget("state")) == "normal")
# typing an address
tab.address_var.set("example.com/x"); tab.go_typed(); pump(.05)
check("typing an address loads it", log[-1] == ("load", "https://example.com/x") and w.url == "https://example.com/x", log[-3:])
w.kw["on_page_load"](None, "https://example.com/x"); pump(.2)
check("after the page loads Back is on and the bar shows the address", str(tab.back_btn.cget("state")) == "normal" and tab.address_var.get() == "https://example.com/x")
tab.address_var.set("javascript:alert(1)"); n = len(log); tab.go_typed()
check("a bad address loads nothing and says why", len(log) == n and "not a web address" in tab.status.cget("text"), tab.status.cget("text"))
tab.go_back(); w.kw["on_page_load"](None, w.url); pump(.2)
check("Back goes back and Forward turns on", log[-1] == "back" and str(tab.forward_btn.cget("state")) == "normal" and str(tab.back_btn.cget("state")) == "disabled")
tab.go_forward(); tab.reload(); tab.go_home(); pump(.05)
check("Forward, Reload and Home work", "forward" in log and "reload" in log and log[-1] == ("load", sp.HOME))
# title
w.kw["on_title_changed"]("Chat with Bob"); pump(.1)
check("the page title is shown", "Chat with Bob" in tab.status.cget("text"))
# policy / new windows
pol = w.kw["navigation_policy"]
class Ev:
    def __init__(self, url, main=True): self.url, self.is_main_frame = url, main
check("only web pages may be opened", pol(Ev("https://spicychat.ai/x")) and pol(Ev("about:blank")) and not pol(Ev("file:///C:/a")) and not pol(Ev("javascript:1")) and not pol(Ev("mailto:a@b.c")) and pol(Ev("blob:x", main=False)))
n = len(log); r = w.kw["on_new_window"](Ev("https://accounts.example.com/login")); pump(.1)
check("a link that wants a new window is denied there and opened in this view", r == "DENY" and log[-1] == ("load", "https://accounts.example.com/login") and len(log) == n + 1, log[-2:])
n = len(log); r = w.kw["on_new_window"](Ev("file:///C:/x")); pump(.1)
check("a new-window link that is not a web page is just denied", r == "DENY" and len(log) == n)
# external
opened = []; sp.SpicyChatTab.open_browser = staticmethod(lambda u: opened.append(u))
tab.ext_btn.invoke(); check("Open in my browser opens the page it is on", opened[-1] == "https://accounts.example.com/login", opened)
# log out
asked = []
sp.SpicyChatTab.confirm = staticmethod(lambda parent, t, x: asked.append(x) or False)
tab.log_out(); check("log out asks first, and No changes nothing", asked and w.cleared == 0)
sp.SpicyChatTab.confirm = staticmethod(lambda parent, t, x: True)
tab.log_out(); pump(.05)
check("log out clears what the browser saved and goes home", w.cleared == 1 and log[-1] == ("load", sp.HOME) and "Logged out" in tab.status.cget("text"), tab.status.cget("text"))
# closing
tab.destroy(); check("closing the tab closes the login store", "session closed" in log)

# ---- the engine can't start
for why, exc in (("no runtime", RuntimeError("WebView2 runtime is missing")), ("no library", ImportError("No module named tkwry"))):
    FakeWebView.fail_with = exc
    if why == "no library": sys.modules["tkwry"] = None            # makes "import tkwry" fail, even when it is installed
    t2 = sp.SpicyChatTab(root); t2.pack(fill="both", expand=True); t2.start(); pump(.1)
    texts = [c.cget("text") for c in t2.fail_box.winfo_children()] if t2.fail_box else []
    check(f"{why}: the tab explains it and offers the browser", t2.failed and t2.web is None and any("could not start" in x for x in texts) and any("Open SpicyChat in my browser" in x for x in texts), texts)
    check(f"{why}: the toolbar buttons that need the engine are off", str(t2.back_btn.cget("state")) == "disabled" and str(t2.logout_btn.cget("state")) == "disabled" and str(t2.home_btn.cget("state")) == "disabled")
    tt = []; sp.SpicyChatTab.open_browser = staticmethod(lambda u: tt.append(u)); t2.ext_btn.invoke()
    check(f"{why}: Open in my browser still works", tt == [sp.HOME], tt)
    check(f"{why}: Go does nothing", t2.go("https://a.b") is False)
    t2.destroy()
    sys.modules["tkwry"] = fake
# a creation failure that arrives later
FakeWebView.fail_with = None
t3 = sp.SpicyChatTab(root); t3.pack(fill="both", expand=True); t3.start(); pump(.1)
FakeWebView.last.kw["on_creation_failed"](RuntimeError("late failure")); pump(.2)
check("a failure that arrives after the start shows the same explanation", t3.failed == "late failure" and t3.fail_box is not None, t3.failed)
t3.destroy()

# ---- the tool, its unlock code and its tile
from toolbox_app.registry import TOOLS
from toolbox_app import achievements, menu, system
entry = [e for e in TOOLS if e["name"] == "SpicyChat"]
check("SpicyChat is in the tool list, hidden behind its own switch", len(entry) == 1 and entry[0].get("secret") == "secret_spicychat" and entry[0]["cls"] is sp.SpicyChatTool, entry)
check("its code opens it (and only that code)", achievements.hidden_code("Sp1cy") == "spicychat" and achievements.hidden_code(" Sp1cy ") == "spicychat" and achievements.hidden_code("sp1cy") is None and achievements.hidden_code("Spicy") is None and achievements.hidden_code("Transf0rm") == "cyoc")
cy = [e for e in TOOLS if e["name"] == "CYOC reader"][0]
check("the CYOC reader has no SpicyChat tab any more", "SpicyChat" not in cy["desc"])
host = tk.Frame(root); host.pack(fill="both", expand=True)
back = []
tool = sp.SpicyChatTool(host, lambda: back.append(1)); tool.pack(fill="both", expand=True); pump(.6)
check("the tool opens the browser by itself", tool.browser.web is not None and FakeWebView.last.kw["url"] == sp.HOME and tool.TITLE == "SpicyChat", tool.browser.failed)
check("it uses the same login folder as the earlier tab (so the account carries over)", tool.browser.session.dir == str(core.DATA_DIR / "spicychat_web"))
tool.go_back(); pump(.1)
check("Back to menu leaves and closes the browser's store", back == [1] and "session closed" in log)
tool.destroy()
im = menu.render_icon_image(entry[0])
import numpy as np
arr = np.array(im.convert("RGB")).astype(int); h, w, _ = arr.shape
white = (arr.min(axis=2) > 230)
ys, xs = np.where(white)
check("the tile is a dark rounded square with a white symbol", im.size == (menu.ICON_PX, menu.ICON_PX) and white.sum() > 0.1 * h * w and arr[h // 2, 3].max() < 60 and arr[0, 0].max() < 60)
cx, cy_ = (xs.min() + xs.max()) / 2 / w, (ys.min() + ys.max()) / 2 / h
check("the symbol is centred on the tile", abs(cx - .5) < .03 and abs(cy_ - .5) < .03, (cx, cy_))
check("the symbol is big enough but leaves a margin", .45 < (ys.max() - ys.min()) / h < .7 and .45 < (xs.max() - xs.min()) / w < .7, ((ys.max() - ys.min()) / h, (xs.max() - xs.min()) / w))
big = menu.render_icon_image(entry[0], size=256)
check("it renders at other sizes too", big.size == (256, 256))
check("no Tk callback raised", not errs, errs[:2])
root.destroy()

# ---- Windows: a real WebView with a local page
if sys.platform == "win32":
    sys.modules.pop("tkwry", None)
    try:
        import tkwry
    except Exception as e:
        print("note: tkwry could not be imported on this machine:", e)
    else:
        r2 = tk.Tk(); r2.geometry("500x400"); loaded = []; failed = []; titles = []
        fr = tk.Frame(r2); fr.pack(fill="both", expand=True)
        sess = tkwry.WebSession(data_directory=tempfile.mkdtemp())
        wv = tkwry.WebView(fr, html="<html><head><title>toolbox-ok</title></head><body>hi</body></html>", session=sess,
                           on_page_load=lambda ev, u: loaded.append(str(ev)), on_title_changed=lambda t: titles.append(t),
                           on_creation_failed=lambda e: failed.append(str(e)))
        end = time.time() + 40
        while time.time() < end and not (any("Finished" in x for x in loaded) or failed):
            r2.update(); time.sleep(.05)
        if failed:
            print("note: WebView2 could not start on this machine:", failed[0][:200])
            check("real WebView: it started (only checked on the test runner, where the runtime is installed)", not os.environ.get("CI"), failed[0][:200])
        elif not loaded and not titles:
            check("real WebView: the page loaded within 40 seconds", not os.environ.get("CI"), loaded)
        else:
            check("real WebView: the page loaded in the engine", any("Finished" in x for x in loaded), loaded)
            check("real WebView: the page title came through", "toolbox-ok" in titles, titles)
        sess.close(); r2.destroy()
        if os.environ.get("CI"):                                 # the runner flags programs a test leaves behind: let the engine's helper programs go
            import subprocess
            time.sleep(2)
            subprocess.run(["taskkill", "/F", "/IM", "msedgewebview2.exe"], capture_output=True)
# ---- Windows: the real tab with the real engine against a local web server
if sys.platform == "win32":
    sys.modules.pop("tkwry", None)
    try:
        import tkwry, http.server, threading
    except Exception as e:
        print("note: the real-tab test is skipped:", e)
    else:
        PAGES = {"/": "Page A", "/b": "Page B"}
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                t = PAGES.get(self.path.split("?")[0])
                body = ("<html><head><title>%s</title></head><body><a href='/b'>b</a></body></html>" % t).encode() if t else b"no"
                self.send_response(200 if t else 404); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            def log_message(self, *a): pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % srv.server_port
        sp.HOME = base + "/"
        r3 = tk.Tk(); r3.geometry("900x600"); e3 = []; r3.report_callback_exception = lambda *a: e3.append(a)
        nb = ttk.Notebook(r3); nb.pack(fill="both", expand=True)
        other = tk.Frame(nb); page = tk.Frame(nb); nb.add(other, text="x"); nb.add(page, text="SpicyChat")
        real = sp.SpicyChatTab(page); real.pack(fill="both", expand=True)
        nb.select(page); r3.update(); real.start()
        def wait(cond, secs=40):
            end = time.time() + secs
            while time.time() < end and not cond():
                r3.update(); time.sleep(.05)
            return cond()
        if real.failed:
            print("note: the real tab could not start:", real.failed[:200])
            check("real tab: it started (only checked on the test runner)", not os.environ.get("CI"), real.failed[:200])
        else:
            check("real tab: the first page loads and its title is shown", wait(lambda: "Page A" in real.status.cget("text")), real.status.cget("text"))
            check("real tab: the address bar follows the page", wait(lambda: real.address_var.get().rstrip("/") == base), real.address_var.get())
            real.address_var.set(base + "/b"); real.go_typed()
            check("real tab: an address typed in the bar loads", wait(lambda: "Page B" in real.status.cget("text")), real.status.cget("text"))
            check("real tab: Back turns on after a second page", wait(lambda: str(real.back_btn.cget("state")) == "normal"), real.back_btn.cget("state"))
            real.go_back()
            check("real tab: Back returns to the first page", wait(lambda: "Page A" in real.status.cget("text")), real.status.cget("text"))
            check("real tab: the login folder exists", os.path.isdir(real.profile_dir()))
            nb.select(other); wait(lambda: False, 1); nb.select(page); wait(lambda: False, 1)
            check("real tab: switching tabs and back keeps the page", "Page A" in real.status.cget("text"))
        check("real tab: no Tk callback raised", not e3, e3[:2])
        real.destroy(); r3.destroy(); srv.shutdown()
        if os.environ.get("CI"):
            import subprocess
            time.sleep(2)
            subprocess.run(["taskkill", "/F", "/IM", "msedgewebview2.exe"], capture_output=True)
print("ALL OK" if not fails else "FAILS %d" % fails)
sys.exit(1 if fails else 0)
