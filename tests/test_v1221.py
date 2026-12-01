import os, sys, io, threading, tempfile, pathlib, json
sys.path.insert(0, "/home/claude/stage/toolbox")
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
import tkinter as tk
from http.server import BaseHTTPRequestHandler, HTTPServer
from PIL import Image
from toolbox_app import avatars, about, core

png = io.BytesIO(); Image.new("RGB", (64, 64), (200, 30, 30)).save(png, "PNG"); PNG = png.getvalue()
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith("/lookup/"):
            uid = self.path.split("/")[2].split("?")[0]
            if uid == "1461182882121908420":
                body = json.dumps({"avatar": {"link": f"http://127.0.0.1:{PORT}/img/{uid}.png"}}).encode(); ct = "application/json"
            else:
                self.send_response(404); self.end_headers(); return
        elif self.path.startswith("/api/users/"):
            if self.headers.get("Authorization") != "Bot TOK": self.send_response(401); self.end_headers(); return
            body = json.dumps({"avatar": "abc"}).encode(); ct = "application/json"
        elif self.path.startswith("/cdn/avatars/") or self.path.startswith("/img/"):
            body = PNG; ct = "image/png"
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
srv = HTTPServer(("127.0.0.1", 0), H); PORT = srv.server_port
threading.Thread(target=srv.serve_forever, daemon=True).start()
avatars.API = f"http://127.0.0.1:{PORT}/api"; avatars.CDN = f"http://127.0.0.1:{PORT}/cdn"; avatars.LOOKUP = f"http://127.0.0.1:{PORT}/lookup"
avatars.CACHE_DIR = pathlib.Path(tempfile.mkdtemp())
core.save_config({"discord_token": "TOK"})
root = tk.Tk(); root.geometry("600x500+100+100"); root.update()
import queue
dlg = about.show_testers(root, lambda d: None)
import time
for _ in range(40):
    root.update(); time.sleep(0.1)
print("cached:", [p.name for p in avatars.CACHE_DIR.iterdir()])
assert (avatars.CACHE_DIR/"194181287534133249.png").exists() and (avatars.CACHE_DIR/"1461182882121908420.png").exists()
# no token -> lookup service path (adam only works)
for f in avatars.CACHE_DIR.iterdir(): f.unlink()
core.save_config({"discord_token": ""})
q = queue.Queue(); avatars.refresh_async(["1461182882121908420", "194181287534133249"], "", q); time.sleep(1.5)
got = []
while not q.empty(): got.append(q.get()[0])
print("no token got:", got); assert got == ["1461182882121908420"]
# closing mid-download must not raise
dlg.destroy(); root.update()
dlg2 = about.show_testers(root, lambda d: None); dlg2.destroy()
for _ in range(5): root.update(); time.sleep(0.1)
# screenshot
dlg3 = about.show_testers(root, lambda d: None); root.update(); time.sleep(0.8); root.update()
os.system("import -window root /home/claude/t/testers_avatars.png")
labs=[w for r in dlg3.winfo_children()[0].winfo_children() for w in (r.winfo_children() if isinstance(r, tk.Frame) else [])]
print("OK tester window")

# tooltip placement
from toolbox_app import menu
print("hovertip has follow:", hasattr(menu.HoverTip, "follow"))
# converter
from toolbox_app import convert_engine as ce
print("png targets:", ce.targets_for("png"))
assert "jpeg" in ce.targets_for("png") and "jpg" in ce.targets_for("png")
d = tempfile.mkdtemp(); src = os.path.join(d, "a.png"); Image.new("RGBA", (20, 20), (1, 2, 3, 128)).save(src)
print([n for n in dir(ce) if "convert" in n.lower()])
