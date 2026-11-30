import os, sys, time, json, base64, threading, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from http.server import BaseHTTPRequestHandler, HTTPServer
import tkinter as tk
from tkinter import messagebox
from toolbox_app import killswitch as ks, launcher
from toolbox_app.registry import TOOLS

S = {"content": json.dumps({"disabled": {}}).encode(), "etag": '"v1"', "gets": 0, "full": 0}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        S["gets"] += 1
        if self.headers.get("If-None-Match") == S["etag"]:
            self.send_response(304); self.end_headers(); return
        S["full"] += 1
        body = json.dumps({"content": base64.b64encode(S["content"]).decode(), "sha": "x"}).encode()
        self.send_response(200); self.send_header("ETag", S["etag"]); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
ks._api = lambda path="": f"http://127.0.0.1:{srv.server_port}/c{path}"
ks.MIN_GAP_S = 1.0

root = tk.Tk(); root.geometry("820x640+0+0")
shown = []; messagebox.showinfo = lambda t, m, **kw: shown.append(m)
app = launcher.Launcher(root)
def until(cond, t=6):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(.02)
    pump(.1)
def pump(t=.4):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.8)
assert S["gets"] == 1, S                      # start-up check happened by itself
print("startup check OK", S)

# someone switches R34 off; user opens a tool then goes home -> picked up without any update
S["content"] = json.dumps({"disabled": {launcher.entry_id(TOOLS[0]): "Down for fixes"}}).encode(); S["etag"] = '"v2"'
app.show_menu(); pump(.5)
assert S["gets"] == 1, "throttled: no second request within MIN_GAP"
time.sleep(1.1)
app.show_menu(); until(lambda: launcher.entry_id(TOOLS[0]) in app.killed)
assert S["gets"] == 2 and launcher.entry_id(TOOLS[0]) in app.killed, (S, app.killed)
print("home-screen check picked it up OK", app.killed)

# unchanged file -> 304 (free), state kept
time.sleep(1.1); app.show_menu(); until(lambda: S["gets"] == 3)
assert S["gets"] == 3 and S["full"] == 2 and launcher.entry_id(TOOLS[0]) in app.killed, S
print("304 path OK", S)

# switched back on
S["content"] = json.dumps({"disabled": {}}).encode(); S["etag"] = '"v3"'
time.sleep(1.1); app.show_menu(); until(lambda: not app.killed)
assert not app.killed; print("switch back on OK")

# server down -> state unchanged
S["content"] = json.dumps({"disabled": {launcher.entry_id(TOOLS[0]): ""}}).encode(); S["etag"] = '"v4"'
time.sleep(1.1); app.show_menu(); until(lambda: app.killed); assert app.killed
srv.shutdown(); srv.server_close()
time.sleep(1.1); app.show_menu(); pump(1.2); assert app.killed; print("offline keeps state OK")
root.destroy()
