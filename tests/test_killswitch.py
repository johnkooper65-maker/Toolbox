import os, sys, time, json, base64, threading, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from http.server import BaseHTTPRequestHandler, HTTPServer
import tkinter as tk
from tkinter import messagebox
from toolbox_app import killswitch as ks, core, launcher, about
from toolbox_app.registry import TOOLS

STORE = {"content": None, "sha": None, "puts": 0}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj=None):
        body = json.dumps(obj or {}).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if STORE["content"] is None: return self._send(404)
        self._send(200, {"content": base64.b64encode(STORE["content"]).decode(), "sha": STORE["sha"]})
    def do_PUT(self):
        if self.headers.get("Authorization") != "Bearer GOODTOKEN": return self._send(401)
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if STORE["content"] is not None and data.get("sha") != STORE["sha"]: return self._send(409)
        STORE["content"] = base64.b64decode(data["content"]); STORE["sha"] = f"sha{STORE['puts']}"; STORE["puts"] += 1
        self._send(200, {})
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
ks._api = lambda path="": f"http://127.0.0.1:{srv.server_port}/contents{path}"

# password
assert not ks.check_password("wrong") and not ks.check_password("123") and not ks.check_password("x")
assert ks.locked_seconds() > 0 and not ks.check_password("30032004"), "locked out should refuse even the right one"
ks._attempts["locked_until"] = 0
assert ks.check_password("30032004") and not ks.check_password("30032005"); print("password OK")
ks._attempts.update(count=0, locked_until=0)

# remote file
assert ks.fetch_remote() == ({}, None)
ks.gh_token = lambda: ""
try: ks.publish({"R34 Extractor": ""}); raise SystemExit("should fail without token")
except ks.KillswitchError as e: print("no token ->", str(e)[:50])
try: ks.publish({"R34 Extractor": ""}, "BADTOKEN"); raise SystemExit("should fail")
except ks.KillswitchError as e: print("bad token ->", e)
ks.publish({"R34 Extractor": "Down for fixes", "weird": 5}, "GOODTOKEN")
d, sha = ks.fetch_remote(); print("stored:", d, sha); assert d == {"R34 Extractor": "Down for fixes", "weird": ""}
ks.publish({}, "GOODTOKEN"); assert ks.fetch_remote()[0] == {}
ks.publish({"R34 Extractor": "Down for fixes"}, "GOODTOKEN")
assert ks.normalise({"disabled": ["x"]}) == {} and ks.normalise("junk") == {}

# launcher integration
root = tk.Tk(); root.geometry("820x640+0+0")
shown = []
messagebox.showinfo = lambda title, msg, **kw: shown.append((title, msg))
from toolbox_app import system as _s; _s.set_setting("adult_content", True)
app = launcher.Launcher(root)
def pump(t=.4):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(2.0)
r34 = TOOLS[0]   # the start-up check already picked the switch-off up on its own
print("after check:", app.killed); assert launcher.entry_id(r34) in app.killed
app.open_entry(r34); print("blocked:", shown[-1]); assert "switched off" in shown[-1][1] and "Down for fixes" in shown[-1][1] and app.tool is None
assert core.load_config()["killswitch"]["disabled"] == {"R34 Extractor": "Down for fixes"}
# a running tool gets closed when it is switched off
temp = [e for e in TOOLS if e["name"] == "Temp Mail"][0]
app.open_entry(temp); pump(.4); assert app.tool is not None
n = len(shown); app.apply_killswitch({"R34 Extractor": "Down for fixes", "Temp Mail": ""}); pump(.3)
print("closed running tool:", app.tool is None, shown[-1]); assert app.tool is None and len(shown) == n + 1
# tile marked
labels = [root.nametowidget(".") ]
texts = [app.grid_widget.canvas.itemcget(it[2], "text") for it in app.grid_widget._items]; print(texts[-3:]); assert texts[-1].startswith("⛔") and texts[-2].startswith("⛔") and not texts[0].startswith("⛔") and not any(t.startswith("⛔") for t in texts[:-2])
os.system("import -window root -crop 820x400+0+0 /home/claude/t/killed_grid.png")
# failed check keeps state; restart reads the cache
ks._check_once = lambda timeout=12: (_ for _ in ()).throw(ks.KillswitchError("offline"))
ks.check_async(force=True); pump(1.0); assert app.killed == {"R34 Extractor": "Down for fixes", "Temp Mail": ""}, "offline must not change state"
assert ks.cached() == app.killed
ks._check_once = lambda timeout=12: {}
ks.check_async(force=True); pump(1.0); assert app.killed == {} and app.grid_widget is not None
# clear-user-data keeps the cache key
from toolbox_app import system
core.save_config({"killswitch": {"disabled": {"x": ""}}, "menu": {"names": {"a": "b"}}})
system.wipe_user_data(); cfg = core.load_config(); assert "killswitch" in cfg and "menu" not in cfg; print("wipe keeps killswitch cache")

# 3 clicks on the version -> password -> admin window (drive the dialogs)
ks._check_once = lambda timeout=12: {}
opened = {"pw": 0}
orig_ask = ks.ask_password
def fake_ask(parent, apply_theme):
    opened["pw"] += 1; return True
ks.ask_password = fake_ask
app.open_testers(); pump(.3)
dlg = app._testers
def find_label(w, prefix):
    for c in w.winfo_children():
        if isinstance(c, tk.Label) and str(c.cget("text")).startswith(prefix): return c
        r = find_label(c, prefix)
        if r: return r
lab = find_label(dlg, "Toolbox v"); print("version label:", lab.cget("text"))
for _ in range(3):
    try: lab.event_generate("<ButtonPress-1>", x=3, y=3); lab.event_generate("<ButtonRelease-1>", x=3, y=3)
    except tk.TclError: break
pump(.2)
print("triple via events -> admin prompt calls:", opened["pw"])
if opened["pw"] == 0:
    lab.event_generate("<Triple-Button-1>"); 
