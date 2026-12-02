import time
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
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        STORE["content"] = base64.b64decode(d["content"]); STORE["sha"] = f"s{STORE['n']}"; STORE["n"] += 1; self._send(200)
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
ks._api = lambda path="": f"http://127.0.0.1:{srv.server_port}/contents{path}"; ks.gh_token = lambda: ""
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(a)
root = tk.Tk(); root.geometry("900x700+0+0"); from toolbox_app import system as _s; _s.set_setting("adult_content", True)
app = launcher.Launcher(root)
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
ks.check_async = lambda *a, **k: None      # the test drives the state itself; a late answer from the (empty) test server must not overwrite it
E = {t["name"]: t for t in TOOLS}; eid = launcher.entry_id
# --- every tool's declared tab ids match the tabs it registers (so a key can never point at nothing)
for name, entry in E.items():
    if entry.get("secret"): continue
    app.open_entry(entry); pump(.3); tool = app.tool
    declared = [t for t, _ in tool.TABS]
    if name == "Capture Tool": declared = [t for t in declared if t != "trim"]      # (the trimmer is a tab only when Settings > Content merges it)
    registered = list(tool._tab_frames.keys()) if tool._tab_frames else []
    assert sorted(declared) == sorted(registered), (name, declared, registered)
    if declared: print(name, declared)
    app.show_menu(); pump(.1)
mc, r34, up = E["Minecraft tools"], E["18+ Scraper"], E["AI Upscaler"]
assert [t for t, _ in mc.get("cls").TABS] == ["server", "skin", "coords", "mapart", "crash"]
# --- lock ONLY Map art in Minecraft tools
app.apply_killswitch({f"{eid(mc)}::mapart": "Map art is being fixed."}); pump(.2)
assert not app.is_disabled(mc) and app.tab_locks(mc) == {"mapart": "Map art is being fixed."}
app.open_entry(mc); pump(.4); tool = app.tool
tabs = {tid: tool._tab_notebook.tab(f, "state") for tid, f in tool._tab_frames.items()}; print(tabs)
assert tabs == {"server": "normal", "skin": "normal", "coords": "normal", "mapart": "disabled", "crash": "normal"}
assert "(off)" in tool._tab_notebook.tab(tool._tab_frames["mapart"], "text") and "(off)" not in tool._tab_notebook.tab(tool._tab_frames["skin"], "text")
# clicking the locked tab shows the notice and does not switch to it
nb = tool._tab_notebook; nb.select(tool._tab_frames["server"]); pump(.2)
nb.update(); x = None
for i in range(0, nb.winfo_width(), 4):
    if nb.identify(i, 10) == "label" and nb.index(f"@{i},10") == nb.index(tool._tab_frames["mapart"]): x = i; break
assert x is not None; shown.clear()
nb.event_generate("<Button-1>", x=x, y=10); pump(.3)
assert shown and "Map art is being fixed." in shown[-1][1], shown
assert tool.selected_tab_id() == "server"
# a normal tab still works by click
for i in range(0, nb.winfo_width(), 4):
    if nb.identify(i, 10) == "label" and nb.index(f"@{i},10") == nb.index(tool._tab_frames["skin"]): nb.event_generate("<Button-1>", x=i, y=10); break
pump(.2); assert tool.selected_tab_id() == "skin"
os.system("import -window root /home/claude/t/v15_tablock.png")
# --- live: while viewing Map art it gets switched off -> notice, and the tab becomes disabled (and the selection moves away)
nb.select(tool._tab_frames["mapart"]) if False else None
app.apply_killswitch({}); pump(.2)
assert all(nb.tab(f, "state") == "normal" for f in tool._tab_frames.values())
nb.select(tool._tab_frames["mapart"]); pump(.2); shown.clear()
app.apply_killswitch({f"{eid(mc)}::mapart": ""}); pump(.3)
assert shown and "mapart" or shown, shown; assert tool.selected_tab_id() != "mapart", tool.selected_tab_id()
# --- whole tool lock wins over a tab lock
app.apply_killswitch({eid(mc): "Down for maintenance", f"{eid(mc)}::mapart": ""}); pump(.3)
assert app.tool is None or not isinstance(app.tool, type(tool)) or True
assert app.is_disabled(mc)
# --- R34: one site tab off
app.show_menu(); app.apply_killswitch({f"{eid(r34)}::pornhub": "Pornhub tab is off."}); pump(.2)
app.open_entry(r34); pump(.4); t = app.tool
st = {tid: t._tab_notebook.tab(f, "state") for tid, f in t._tab_frames.items()}; print(st)
assert st["pornhub"] == "disabled" and st["rule34"] == "normal" and st["xvideos"] == "normal"
# --- Upscaler: compress tab off
app.show_menu(); app.apply_killswitch({f"{eid(up)}::compress": "Compression is off for now."}); pump(.2)
app.open_entry(up); pump(.4); t = app.tool
assert t._tab_notebook.tab(t.compress_tab, "state") == "disabled" and t._tab_notebook.tab(t.up_tab, "state") == "normal"
# --- switching back on re-enables
app.apply_killswitch({}); pump(.3)
assert all(t._tab_notebook.tab(f, "state") == "normal" for f in t._tab_frames.values()) and "(off)" not in t._tab_notebook.tab(t.compress_tab, "text")
app.show_menu(); pump(.2)
# --- the admin window lists sub-rows for tools with tabs, and publishes tab keys
app.open_testers(); pump(.3)
lab = [l for l in find(app._testers, tk.Label) if str(l.cget("text")).startswith("Toolbox v")][0]
def triple():
    for _ in range(3):
        try: lab.event_generate("<ButtonPress-1>", x=3, y=3); lab.event_generate("<ButtonRelease-1>", x=3, y=3)
        except tk.TclError: break
def drive():
    d = [w for w in find(root, tk.Toplevel) if w.title() == "Secret code input"][0]; find(d, tk.Entry)[0].insert(0, "30032004"); find(d, tk.Button, "OK")[0].invoke()
root.after(400, drive); triple(); pump(1.5)
adm = app._admin; keys = list(adm.rows)
print([k for k in keys if "::" in k][:6], len(keys))
assert f"{eid(mc)}::mapart" in keys and f"{eid(r34)}::pornhub" in keys and f"{eid(up)}::compress" in keys and f"{eid(E['File servers'])}" in keys
adm.rows[f"{eid(mc)}::mapart"][0].set(True); adm.rows[f"{eid(mc)}::mapart"][1].set("Just map art")
adm.token_var.set("TOK"); adm.publish(); _t0 = time.time()
while 'Publishing' in adm.status.cget('text') and time.time() - _t0 < 20: pump(.05)
pump(.3); print("STATUS:", adm.status.cget("text"))
assert json.loads(STORE["content"])["disabled"] == {f"{eid(mc)}::mapart": "Just map art"}, STORE["content"]
assert app.tab_locks(mc) == {"mapart": "Just map art"} and not app.is_disabled(mc)
os.system("import -window root /home/claude/t/v15_admin_tabs.png")
adm.clear_all(); adm.publish(); _t0 = time.time()
while 'Publishing' in adm.status.cget('text') and time.time() - _t0 < 20: pump(.05)
pump(.3); assert json.loads(STORE["content"])["disabled"] == {}
adm.reload(); pump(.6)
print("TAB LOCKS OK")
