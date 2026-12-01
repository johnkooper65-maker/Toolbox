import os, sys, tempfile, json, threading, time, subprocess, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
home = tempfile.mkdtemp(); os.environ["HOME"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")

state = {"accounts": {}, "msgs": {}, "tokens": {}, "n": 0, "deleted": [], "fail": False}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj=None):
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers()
        if obj is not None: self.wfile.write(json.dumps(obj).encode())
    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")
    def acct(self):
        tok = (self.headers.get("Authorization") or "").replace("Bearer ", "")
        return state["tokens"].get(tok)
    def do_GET(self):
        if state["fail"]: return self.send(500, {})
        if self.path.startswith("/domains"):
            return self.send(200, {"hydra:member": [{"domain": "example.test", "isActive": True}]})
        a = self.acct()
        if not a: return self.send(401, {})
        if a not in state["accounts"]: return self.send(404, {})
        if self.path.startswith("/messages/"):
            mid = self.path.split("/")[2]
            return self.send(200, state["msgs"][a][mid])
        if self.path.startswith("/messages"):
            lst = [{k: v for k, v in m.items() if k not in ("text", "html")} for m in state["msgs"].get(a, {}).values()]
            return self.send(200, {"hydra:member": lst})
    def do_POST(self):
        b = self.body()
        if self.path == "/accounts":
            if b["address"] in [x for x in state["accounts"]] or b["address"].startswith("taken"): return self.send(422, {})
            state["accounts"][b["address"]] = b["password"]; state["n"] += 1
            return self.send(201, {"id": "acc%d" % state["n"], "address": b["address"]})
        if self.path == "/token":
            if state["accounts"].get(b["address"]) != b["password"]: return self.send(401, {})
            tok = "tok%d" % len(state["tokens"]); state["tokens"][tok] = b["address"]
            return self.send(200, {"token": tok})
    def do_DELETE(self):
        a = self.acct()
        if not a: return self.send(401, {})
        if self.path.startswith("/accounts/"):
            state["accounts"].pop(a, None); state["deleted"].append(a)
        elif self.path.startswith("/messages/"):
            state["msgs"][a].pop(self.path.split("/")[2], None)
        self.send(204)
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"

from toolbox_app.tools import tempmail as tm
tm.PROVIDERS[:] = [("mail.tm", base), ("mail.gw", base)]
tm.POLL_MS = 400
from toolbox_app import core
import tkinter as tk
from tkinter import messagebox
messagebox.askyesno = lambda *a, **k: True

# --- client-level
c = tm.MailClient.create("hello.world"); assert c.address.startswith("hello.world@")
try: tm.MailClient.create("taken1"); assert 0
except tm.MailError as e: print("taken ->", e)
print("html_to_text:", repr(tm.html_to_text("<p>Hi <b>there</b></p><script>x()</script><ul><li>a</li></ul>&amp;")))

root = tk.Tk(); root.geometry("800x700")
holder = tk.Frame(root); holder.pack(fill="both", expand=True)
tool = tm.TempMailTool(holder, on_back=lambda: None); tool.pack(fill="both", expand=True)
def pump(sec=1.0):
    end = time.time() + sec
    while time.time() < end: root.update(); time.sleep(.02)
pump(1.5)
addr = tool.client.address; print("address:", addr)
assert addr in state["accounts"] and tool.addr_var.get() == addr
saved = json.load(open(core.CONFIG_PATH))["tempmail"]; assert saved["address"] == addr
# receive mail
state["msgs"][addr] = {"m1": {"id": "m1", "from": {"name": "Shop", "address": "no-reply@shop.test"}, "subject": "Your code",
    "createdAt": "2026-11-24T10:00:00+00:00", "seen": False, "text": "Your code is 123456", "html": ["<p>Your code is <b>123456</b></p>"], "attachments": [{"filename": "a.pdf"}]}}
pump(1.2)
assert tool.tree.exists("m1"), tool.status.cget("text"); print("status:", tool.status.cget("text"))
assert "unread" in tool.tree.item("m1", "tags")
tool.tree.selection_set("m1"); pump(1.0)
shown = tool.text.get("1.0", "end"); print(shown)
assert "123456" in shown and "Shop <no-reply@shop.test>" in shown and "a.pdf" in shown
assert "unread" not in tool.tree.item("m1", "tags")
subprocess.run(["import", "-window", "root", "/home/claude/t/mail.png"])
# new message while open -> notified, ordered newest first
state["msgs"][addr]["m2"] = {"id": "m2", "from": {"address": "b@x.test"}, "subject": "Second", "createdAt": "2026-11-24T11:00:00+00:00", "seen": False, "text": "hi"}
pump(1.2); assert tool.tree.get_children()[0] == "m2", tool.tree.get_children(); print("status:", tool.status.cget("text"))
# delete
tool.tree.selection_set("m2"); pump(.5); tool.delete_selected(); pump(.8)
assert "m2" not in state["msgs"][addr] and not tool.tree.exists("m2")
# copy
tool.copy_address(); assert root.clipboard_get() == addr
# new address w/ custom name; old account deleted
tool.name_var.set("My Name!"); tool.new_address(); assert "3-30" in tool.status.cget("text")
tool.name_var.set("custom.name"); tool.new_address(); pump(1.5)
assert tool.client.address.startswith("custom.name@") and addr in state["deleted"], state["deleted"]
assert json.load(open(core.CONFIG_PATH))["tempmail"]["address"] == tool.client.address
# taken name -> error shown, no address
tool.name_var.set("taken-x"); tool.new_address(); pump(1.2)
print("taken status:", tool.status.cget("text")); assert tool.client is None
tool.name_var.set(""); tool.new_address() if tool.client else None
tool.create_address(None, ""); pump(1.5); assert tool.client
# reopening restores the same address
a2 = tool.client.address; tool.destroy()
tool = tm.TempMailTool(holder, on_back=lambda: None); tool.pack(fill="both", expand=True); pump(1.2)
assert tool.client.address == a2; print("restored", a2)
# account vanishes server-side -> new one made
state["accounts"].clear(); pump(2.5)
print("after expiry:", tool.client and tool.client.address, "|", tool.status.cget("text"))
assert tool.client and tool.client.address != a2 and "expired" in tool.status.cget("text")
# offline: no crash, quiet poll doesn't nag
state["fail"] = True; pump(1.2); state["fail"] = False
tool.refresh(); state["fail"] = True; pump(.8); print("offline status:", tool.status.cget("text"))
tool.destroy(); print("ALL OK")
