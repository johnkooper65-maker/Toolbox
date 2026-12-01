import os, sys, tempfile, json, threading, time, hashlib, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
home = tempfile.mkdtemp(); os.environ["HOME"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/stage/toolbox/installer")
BLOB = b"MZ" + os.urandom(3_000_000)
SHA = hashlib.sha256(BLOB).hexdigest()
S = {"tag": "v99.0", "code": 200, "digest": "sha256:" + SHA, "blob": BLOB, "port": 0}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.endswith("/releases/latest"):
            if S["code"] != 200:
                self.send_response(S["code"]); self.end_headers(); return
            body = json.dumps({"tag_name": S["tag"], "body": "- shiny new thing\n- bug fixes", "html_url": "http://x/rel",
                "assets": [{"name": "notes.txt", "browser_download_url": "x"},
                           {"name": "Toolbox.Setup.exe", "size": len(S["blob"]), "digest": S["digest"],
                            "browser_download_url": f"http://127.0.0.1:{S['port']}/dl/Toolbox.Setup.exe"}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)
        elif self.path.startswith("/dl/"):
            self.send_response(200); self.send_header("Content-Length", str(len(S["blob"]))); self.end_headers()
            for i in range(0, len(S["blob"]), 200_000):
                self.wfile.write(S["blob"][i:i+200_000]); time.sleep(.01)
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); S["port"] = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

from toolbox_app import update, about
update.API = f"http://127.0.0.1:{S['port']}"
update.UPDATE_REPO = "me/toolbox"
assert update.configured()

# --- versions
for a, b, want in [("v12.1", "12.0", True), ("12.0", "12.0", False), ("12.1.1", "12.1", True), ("12.1", "12.1.0", False),
                   ("v13", "12.9", True), ("12.10", "12.9", True), ("11.9", "12.0", False), ("junk", "12.0", False)]:
    assert update.is_newer(a, b) == want, (a, b)
# --- check
info = update.check(); assert info.version == "99.0" and info.asset_name == "Toolbox.Setup.exe" and info.sha256 == SHA
S["tag"] = "v12.1"; assert update.check() is None            # equals our version
S["tag"] = "v99.0"
for code, word in [(404, "No release"), (403, "limiting"), (500, "error")]:
    S["code"] = code
    try: update.check(); assert 0
    except update.UpdateError as e: assert word in str(e), e
S["code"] = 200
# --- download
seen = []
p = update.download(info, lambda d, t: seen.append((d, t)), lambda: False)
assert p.read_bytes() == BLOB and seen[-1][0] == len(BLOB); print("download ok, calls:", len(seen))
bad = update.UpdateInfo("v99.0", "", "", "a.exe", info.asset_url, 0, "0" * 64)
try: update.download(bad, lambda *a: None, lambda: False); assert 0
except update.UpdateError as e: print("bad digest ->", e)
try: update.download(info, lambda *a: None, lambda: True); assert 0
except update.UpdateError as e: assert str(e) == "cancelled"

# --- UI
import tkinter as tk
from tkinter import messagebox
from toolbox_app import core, system
from toolbox_app.launcher import Launcher
root = tk.Tk(); app = Launcher(root)
def pump(sec):
    end = time.time() + sec
    while time.time() < end: root.update(); time.sleep(.02)
def click_update():
    row = app._update_win.body.winfo_children()[-1]
    for b in [c for c in row.winfo_children() if isinstance(c, tk.Button)]:
        if b.cget("text") == "Update now": b.invoke(); return
    raise AssertionError("no Update now button")
quit_called = []; app.quit = lambda: quit_called.append(1)
launched = []; update.launch_installer = lambda path: launched.append(path)
update.can_self_update = lambda: True

# settings: check now reports
app.open_settings(); pump(.3); w = app._settings
msgs = []
S["tag"] = "v12.1"; w.check_updates(); pump(1.5); print("check now (current):", w.upd_msg.cget("text")); assert "up to date" in w.upd_msg.cget("text")
S["code"] = 404; w.check_updates(); pump(1.5); assert "No release" in w.upd_msg.cget("text")
S["code"] = 200; S["tag"] = "v99.0"
w.check_updates(); pump(1.5); print("check now (new):", w.upd_msg.cget("text")); assert "99.0 is available" in w.upd_msg.cget("text")
w.close(); pump(.3)
win = app._update_win; assert win.dlg.winfo_exists()
import subprocess; subprocess.run(["import", "-window", "root", "/home/claude/t/update_offer.png"])
# Skip this version
win.skip(); pump(.2); assert update.state()["skip"] == "v99.0" and not win.dlg.winfo_exists()
# startup (not manual) respects skip; manual doesn't
app.on_update_result(False, info, None); pump(.2)
assert not (getattr(app, "_update_win", None) and app._update_win.dlg.winfo_exists()), "skip ignored"
app.on_update_result(True, info, None); pump(.3); assert app._update_win.dlg.winfo_exists()
app._update_win.later(); pump(.2)
# withdrawn -> pending -> shown on return
update.set_state(skip="")
root.withdraw(); app.on_update_result(False, info, None); pump(.2); assert app.pending_update is info
app.show_window(); pump(.3); assert app._update_win.dlg.winfo_exists() and app.pending_update is None
# Update now -> download -> installer launched -> app quits, installed tag saved
click_update()
pump(3.0)
assert launched and open(launched[0], "rb").read() == BLOB and quit_called
assert update.state()["installed"] == "v99.0"; print("updater launched:", os.path.basename(launched[0]))
# after installing, same tag is not offered again (loop guard) even if VERSION wasn't bumped
assert update.check() is None
# auto mode: no questions
app._update_win.dlg.destroy()
launched.clear(); quit_called.clear(); update.set_state(installed="", skip="")
system.set_setting("update_auto", True)
app.on_update_result(False, info, None); pump(3.0)
assert launched and quit_called; print("auto mode ok")
# auto mode but tool open or manual -> asks instead
app._update_win.dlg.destroy()
launched.clear(); quit_called.clear(); update.set_state(installed="")
app.on_update_result(True, info, None); pump(.4)
assert not launched and app._update_win.dlg.winfo_exists(); app._update_win.later(); pump(.2)
# not installed copy -> download page
update.can_self_update = lambda: False
app.on_update_result(True, info, None); pump(.4)
texts = [b.cget("text") for b in app._update_win.body.winfo_children()[-2].winfo_children() if isinstance(b, tk.Button)]
print("buttons when not installed:", texts); assert "Open download page" in texts and "Update now" not in texts
app._update_win.later(); pump(.2)
# download failure shows error and returns to offer
update.can_self_update = lambda: True
errs = []; messagebox.showerror = lambda *a, **k: errs.append(a[1])
S["digest"] = "sha256:" + "0" * 64
info2 = update.check(); app.on_update_result(True, info2, None); pump(.3)
click_update()
pump(9.0); print("error shown:", errs); assert errs and "checksum" in errs[0] and not launched
assert app._update_win.dlg.winfo_exists()
print("ALL OK")
