import os, sys, tempfile, threading, http.server, socketserver, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["NO_PROXY"] = "127.0.0.1,localhost"; os.environ["no_proxy"] = "127.0.0.1,localhost"
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image
import fake_engine
from toolbox_app import launcher, upscale_engine as ue
from toolbox_app.registry import TOOLS
from toolbox_app.core import load_config
ZIP = fake_engine.make_zip()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Length", str(len(ZIP))); self.end_headers()
        for i in range(0, len(ZIP), 800): self.wfile.write(ZIP[i:i+800]); time.sleep(0.001)
    def log_message(self, *a): pass
srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
ue.ENGINE_URL = f"http://127.0.0.1:{srv.server_address[1]}/engine.zip"
ue.ENGINE_ROOT = Path(tempfile.mkdtemp()) / "engine"
asked = []; errors = []
messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: errors.append(a)
root = tk.Tk(); root.geometry("900x860+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def wait(cond, t=15):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(.03)
    assert cond(), "timeout"
pump(.5)
entry = [t for t in TOOLS if t["name"] == "AI Upscaler"][0]
app.open_entry(entry); pump(.6); tool = app.tool
assert type(tool).__name__ == "UpscalerTool" and tool.exe is None and "not downloaded" in tool.engine_label.cget("text")
pics = Path(tempfile.mkdtemp())
for n, sz in (("one.png", (40, 30)), ("two.jpg", (64, 48)), ("three.png", (20, 20))):
    Image.new("RGB", sz, (30, 120, 200)).save(pics / n)
(pics / "notes.txt").write_text("x")
tool.add_paths(sorted(pics.iterdir())); pump(.4)
assert len(tool.items) == 3, len(tool.items)                      # notes.txt ignored
assert tool.tree.item(tool.items[0]["id"], "values")[:2] == ("one.png", "40 x 30")
tool.add_paths([pics / "one.png"]); assert len(tool.items) == 3    # no duplicates
os.system("import -window root /home/claude/t/v14_upscaler_start.png")
# --- AI mode with no engine: asks, downloads, then runs by itself
tool.scale_var.set("2x bigger"); tool.fmt_var.set("PNG")
tool.start(); wait(lambda: not tool.busy and all(i["status"] == "Done" for i in tool.items))
assert asked and tool.exe is not None and "ready" in tool.engine_label.cget("text"), tool.engine_label.cget("text")
outs = sorted(pics.glob("*_x2.png")); print([o.name for o in outs]); assert len(outs) == 3
assert Image.open(pics / "one_x2.png").size == (80, 60) and Image.open(pics / "two_x2.png").size == (128, 96)
assert tool.tree.item(tool.items[0]["id"], "values")[2:] == ("80 x 60", "Done")
assert "Done: 3 upscaled" in tool.status.cget("text")
cfg = load_config()["upscaler"]; assert cfg["scale"] == 2 and cfg["mode"] == "ai", cfg
# --- before/after preview of the selected picture
tool.tree.selection_set(tool.items[0]["id"]); pump(.8)
assert tool._photos.get(tool.before_img) and tool._photos.get(tool.after_img), "previews missing"
assert tool.after_cap.cget("text") == "80 x 60" and tool.before_cap.cget("text") == "40 x 30"
os.system("import -window root /home/claude/t/v14_upscaler_done.png")
# --- run again: new files get (2) names, JPG output + quality, a second folder
tool.fmt_var.set("JPG"); tool.quality_var.set(70); tool.update_state()
out_dir = Path(tempfile.mkdtemp()); tool.save_var.set("folder"); tool.dest_var.set(str(out_dir)); tool.update_state()
tool.scale_var.set("4x bigger"); tool.model_var.set(ue.MODELS[1][1])
tool.start(); wait(lambda: not tool.busy)
assert len(list(out_dir.glob("*_x4.jpg"))) == 3 and Image.open(out_dir / "one_x4.jpg").size == (160, 120)
# --- classic mode (no engine needed)
tool.mode_var.set("Classic resize  (instant, no AI, works anywhere)"); tool.update_state()
assert str(tool.model_box.cget("state")) == "disabled" and str(tool.gpu_box.cget("state")) == "disabled"
tool.fmt_var.set("WebP"); tool.save_var.set("same"); tool.update_state(); tool.scale_var.set("3x bigger")
tool.start(); wait(lambda: not tool.busy); assert len(list(pics.glob("*_x3.webp"))) == 3
# --- failure message (no graphics card) is shown in the log and the row, and stops early
os.environ["FAKE_FAIL"] = "vulkan"; tool.mode_var.set("AI upscale  (best quality, uses your graphics card)"); tool.fmt_var.set("PNG")
tool.scale_var.set("2x bigger"); tool.update_state(); tool.start(); wait(lambda: not tool.busy)
logtext = tool.log.get("1.0", "end"); assert "graphics card" in logtext and "Done: 0 upscaled, 1 failed" in tool.status.cget("text"), tool.status.cget("text")
assert tool.tree.item(tool.items[0]["id"], "values")[3] == "Failed" and tool.tree.item(tool.items[1]["id"], "values")[3] == "Waiting"
del os.environ["FAKE_FAIL"]
# --- cancel
os.environ["FAKE_SLEEP"] = "0.8"; tool.start(); pump(1.0); assert tool.busy; tool.cancel_job(); wait(lambda: not tool.busy)
assert "cancelled" in tool.status.cget("text"); del os.environ["FAKE_SLEEP"]
assert str(tool.go_btn.cget("state")) == "normal"
# --- remove / clear
tool.tree.selection_set(tool.items[0]["id"]); tool.remove_selected(); assert len(tool.items) == 2
tool.clear_files(); assert not tool.items and not tool.tree.get_children()
tool.start()          # nothing to do: no crash
# --- own engine folder
tool.cfg["engine_dir"] = ""; filedialog.askdirectory = lambda **k: str(ue.ENGINE_ROOT)
tool.pick_engine_folder(); assert load_config()["upscaler"]["engine_dir"] == str(ue.ENGINE_ROOT)
# --- download failure shows an error and leaves the tool usable
ue.ENGINE_URL = "http://127.0.0.1:9/none.zip"; ue.shutil.rmtree(ue.ENGINE_ROOT); tool.cfg["engine_dir"] = ""; tool.refresh_engine(); assert tool.exe is None
tool.download_engine(); wait(lambda: not tool.busy); assert errors and "download" in errors[-1][1].lower(), errors
# --- leaving the tool mid-job cancels it
app.show_menu(); pump(.3)
# --- theme change while the tool is open
app.open_entry(entry); pump(.4); app.set_look(mode="light"); pump(.3); os.system("import -window root /home/claude/t/v14_upscaler_light.png")
app.set_sizes(text=1.4); pump(.4)
# icon exists
app.show_menu(); pump(.5); os.system("import -window root /home/claude/t/v14_menu.png")
print("UPSCALE UI OK")
