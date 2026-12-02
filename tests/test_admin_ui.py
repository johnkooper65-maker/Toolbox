import os, sys, time, json, base64, threading, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from http.server import BaseHTTPRequestHandler, HTTPServer
import tkinter as tk
from tkinter import messagebox
from toolbox_app import killswitch as ks, launcher
from toolbox_app.registry import TOOLS
STORE = {"content": None, "sha": None, "n": 0}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj=None):
        body = json.dumps(obj or {}).encode(); self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if STORE["content"] is None: return self._send(404)
        self._send(200, {"content": base64.b64encode(STORE["content"]).decode(), "sha": STORE["sha"]})
    def do_PUT(self):
        if self.headers.get("Authorization") != "Bearer TOK": return self._send(401)
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        STORE["content"] = base64.b64decode(d["content"]); STORE["sha"] = f"s{STORE['n']}"; STORE["n"] += 1; self._send(200)
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
ks._api = lambda path="": f"http://127.0.0.1:{srv.server_port}/contents{path}"
ks.gh_token = lambda: ""
root = tk.Tk(); root.geometry("820x640+0+0"); app = launcher.Launcher(root)
messagebox.showinfo = lambda *a, **k: None
def pump(t=.4):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def find(w, cls, text=None):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls) and (text is None or str(c.cget("text")) == text): out.append(c)
        out += find(c, cls, text)
    return out
pump(.4)
# 1. the real password dialog: wrong, then right (typed through the widgets)
app.open_testers(); pump(.3)
lab = [l for l in find(app._testers, tk.Label) if str(l.cget("text")).startswith("Toolbox v")][0]
def triple():
    for _ in range(3):
        try: lab.event_generate("<ButtonPress-1>", x=3, y=3); lab.event_generate("<ButtonRelease-1>", x=3, y=3)
        except tk.TclError: break          # (the testers window closes itself once the admin window opens)
def drive_dialog(password, expect_note=None):
    def run():
        dlgs = [w for w in find(root, tk.Toplevel) if w.title() == "Secret code input"]
        d = dlgs[0]; e = find(d, tk.Entry)[0]; e.insert(0, password)
        find(d, tk.Button, "OK")[0].invoke()
        if expect_note:
            note = [l for l in find(d, tk.Label) if l.cget("text")][-1].cget("text"); print("note:", note); assert expect_note in note
            find(d, tk.Button, "Cancel")[0].invoke()
    root.after(400, run)
drive_dialog("nope"); triple(); pump(1.2)   # a wrong password just closes the prompt, silently
assert getattr(app, "_admin", None) is None
drive_dialog("30032004"); triple(); pump(1.5)
def settle():
    end = time.time() + 6
    while time.time() < end and "Publishing" in adm.status.cget("text"): pump(.1)
    pump(.6)
adm = app._admin; assert adm.dlg.winfo_exists(); print("admin window open")
# 2. switch off two tools with a message and publish using a pasted token
rows = adm.rows; ids = [launcher.entry_id(e) for e in TOOLS]
rows[ids[0]][0].set(True); rows[ids[0]][1].set("Back soon"); rows[ids[1]][0].set(True)
adm.token_var.set("BAD"); adm.publish(); pump(1.0); print("status:", adm.status.cget("text")); assert "can't write" in adm.status.cget("text")
adm.token_var.set("TOK"); adm.publish(); settle(); print("status:", adm.status.cget("text")); assert "Published" in adm.status.cget("text")
print("server file:", json.loads(STORE["content"])["disabled"])
assert json.loads(STORE["content"])["disabled"] == {ids[0]: "Back soon", ids[1]: ""}
assert app.is_disabled(TOOLS[0]) and app.is_disabled(TOOLS[1])
os.system("import -window root -crop 820x640+0+0 /home/claude/t/admin_menu.png")
# 3. switch everything back on
adm.clear_all(); adm.publish(); settle(); assert json.loads(STORE["content"])["disabled"] == {} and not app.killed
adm.reload(); pump(.8); print("status:", adm.status.cget("text"))
print("ADMIN UI OK")
