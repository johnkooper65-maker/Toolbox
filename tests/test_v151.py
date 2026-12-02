import os, sys, time, json, base64, threading, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["NO_PROXY"] = "127.0.0.1,localhost"; os.environ["no_proxy"] = "127.0.0.1,localhost"
sys.path.insert(0, "/home/claude/stage/toolbox")
from http.server import BaseHTTPRequestHandler, HTTPServer
import tkinter as tk
from tkinter import messagebox
from toolbox_app import killswitch as ks, launcher
from toolbox_app.registry import TOOLS
STORE = {"content": None, "sha": None, "n": 0, "stale": None}      # stale: old content still served (like GitHub's cache)
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj=None, etag=None):
        body = json.dumps(obj or {}).encode(); self.send_response(code); self.send_header("Content-Length", str(len(body)))
        if etag: self.send_header("ETag", etag)
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        content = STORE["stale"] if STORE["stale"] is not None else STORE["content"]
        if content is None: return self._send(404)
        et = f'"{hash(content)}"'
        if self.headers.get("If-None-Match") == et: self.send_response(304); self.send_header("Content-Length", "0"); self.end_headers(); return
        self._send(200, {"content": base64.b64encode(content).decode(), "sha": STORE["sha"]}, et)
    def do_PUT(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        STORE["content"] = base64.b64decode(d["content"]); STORE["sha"] = f"s{STORE['n']}"; STORE["n"] += 1; self._send(200)
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
ks._api = lambda path="": f"http://127.0.0.1:{srv.server_port}/contents{path}"; ks.gh_token = lambda: ""
shown = []; messagebox.showinfo = lambda *a, **k: shown.append(a)
root = tk.Tk(); root.geometry("900x700+0+0"); app = launcher.Launcher(root)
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
E = {t["name"]: t for t in TOOLS}; mc = E["Minecraft tools"]; eid = launcher.entry_id
# ---- 1. password prompt: wrong password closes it silently; right one opens admin and closes the testers window
app.open_testers(); pump(.3); testers = app._testers
lab = [l for l in find(testers, tk.Label) if str(l.cget("text")).startswith("Toolbox v")][0]
def triple():
    for _ in range(3): lab.event_generate("<ButtonPress-1>", x=3, y=3); lab.event_generate("<ButtonRelease-1>", x=3, y=3)
def drive(pw):
    def run():
        import traceback
        try: go()
        except BaseException: traceback.print_exc(); sys.stdout.flush(); os._exit(3)
    def go():
        d = [w for w in find(root, tk.Toplevel) if w.title() == "Secret code input"][0]
        assert not [l for l in find(d, tk.Label) if "password" in str(l.cget("text")).lower() and "not" in str(l.cget("text")).lower()]
        find(d, tk.Entry)[0].insert(0, pw); find(d, tk.Button, "OK")[0].invoke()
    root.after(400, run)
shown.clear(); drive("wrong"); triple(); pump(1.2)
assert not [w for w in find(root, tk.Toplevel) if w.title() == "Secret code input"], "prompt still open"
assert getattr(app, "_admin", None) is None and testers.winfo_exists() and not shown     # nothing else happened, no message
for _ in range(2): drive("wrong2"); app.open_admin(); pump(.5)           # (the third wrong try locks the prompt: still silent)
app.open_admin(); pump(.5); assert not [w for w in find(root, tk.Toplevel) if w.title() == "Secret code input"], "a locked prompt must not open"
assert getattr(app, "_admin", None) is None, "locked out should still be silent and closed"
ks.reset_lock()
drive("30032004"); app.open_admin(); pump(1.5)
adm = app._admin; assert adm.dlg.winfo_exists() and not testers.winfo_exists(), "testers window should have closed"
os.system("import -window root /home/claude/t/v151_admin.png")
# Esc/Cancel just closes too
root.after(300, lambda: find([w for w in find(root, tk.Toplevel) if w.title() == "Secret code input"][0], tk.Button, "Cancel")[0].invoke()) if False else None
# ---- 2. publish only Map art; the same PC must keep it even if GitHub hands back the OLD file for a while
adm.rows[f"{eid(mc)}::mapart"][0].set(True); adm.rows[f"{eid(mc)}::mapart"][1].set("Fixing it")
STORE["stale"] = b'{"disabled": {}}'                           # GitHub's cache still has the old file
adm.token_var.set("TOK"); adm.publish(); pump(1.5); assert "Published" in adm.status.cget("text"), adm.status.cget("text")
assert app.tab_locks(mc) == {"mapart": "Fixing it"}
ks._state["started"] = 0; app.show_menu(); pump(1.2)                    # home screen -> real check -> stale answer
assert app.tab_locks(mc) == {"mapart": "Fixing it"}, "a stale GitHub answer undid the change"
ks._state["started"] = 0; ks.check_async(); pump(1.0); assert app.tab_locks(mc) == {"mapart": "Fixing it"}
STORE["stale"] = None
ks._state["started"] = 0; ks.check_async(); pump(1.0); assert app.tab_locks(mc) == {"mapart": "Fixing it"}
# a second PC (fresh state) sees the real file
ks._state.update(published=None, etag=None, last=None); ks._state["started"] = 0; ks.check_async(); pump(1.0)
assert app.tab_locks(mc) == {"mapart": "Fixing it"}
# ---- 3. the tool really blocks the tab, by every route
app.open_entry(mc); pump(.5); tool = app.tool; nb = tool._tab_notebook; fr = tool._tab_frames["mapart"]
assert nb.tab(fr, "state") == "disabled" and tool.selected_tab_id() != "mapart"
shown.clear(); nb.select(fr); pump(.4)
assert tool.selected_tab_id() != "mapart", "selecting by code got into the locked tab"
nb.focus_force(); nb.select(0)
for _ in range(5):
    nb.event_generate("<Control-Tab>"); pump(.1)
    assert tool.selected_tab_id() != "mapart", "Ctrl+Tab reached the locked tab"
# the guard on its own (as if the tab had not been greyed out)
nb.tab(fr, state="normal"); nb.select(fr); pump(.4); assert tool.selected_tab_id() != "mapart" and shown, "guard failed"
tool.apply_locks(tool._tab_locks); pump(.1)
# locked tabs look greyed out
from tkinter import ttk
st = ttk.Style(); fg = st.lookup("TNotebook.Tab", "foreground", ["disabled"]); print("disabled tab colour:", fg); assert fg
os.system("import -window root /home/claude/t/v151_tablock.png")
# ---- 4. unlock everything for real
adm.clear_all(); adm.publish(); pump(1.5)
ks._state["started"] = 0; ks.check_async(); pump(1.0); assert app.tab_locks(mc) == {} and nb.tab(fr, "state") == "normal"
print("V15.1 OK")
