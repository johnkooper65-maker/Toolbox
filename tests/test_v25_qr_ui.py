import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
import numpy as np
from PIL import Image
from toolbox_app.tools import qrscanner as qt
from toolbox_app import camera_engine as ce, qr_engine as qe, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1100x800")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
T = tempfile.mkdtemp()
wifi_img = qe.make_code(r"WIFI:T:WPA;S:HomeNet;P:s3cret;;", size=300); wifi_path = os.path.join(T, "wifi.png"); wifi_img.save(wifi_path)
link_path = os.path.join(T, "link.png"); qe.make_code("https://example.com/page", size=300).save(link_path)
bar_path = os.path.join(T, "bar.png"); qe.make_code("5901234123457", "EAN13", 400).save(bar_path)
blank_path = os.path.join(T, "blank.png"); Image.new("RGB", (300, 300), "white").save(blank_path)
txt_path = os.path.join(T, "x.png"); open(txt_path, "w").write("not a picture")
class FakeStream:
    """A camera showing a QR code from the 12th picture on."""
    def __init__(self): self.count = 1; self.frames = []; self.n = 0; self._alive = True; self.stopped = False; self.errors = []
    @property
    def alive(self): return self._alive
    def latest(self):
        self.n += 1
        a = np.full((480, 640, 3), 90, np.uint8)
        if self.n > 12 and cam["code"]:
            a[40:440, 120:520] = 255; a[60:420, 140:500] = np.asarray(qe.make_code(cam["code"], size=300).resize((360, 360), Image.NEAREST))
        return a.tobytes()
    def problem(self): return "The camera stopped."
    def stop(self): self.stopped = True; self._alive = False
cam = {"code": "https://example.com/from-camera", "streams": []}
def starter(name): s = FakeStream(); cam["streams"].append(s); return s
qt.QrScannerTool.lister = staticmethod(lambda: ["Cam A"]); qt.QrScannerTool.starter = staticmethod(starter)
picked = {"p": None}; qt.QrScannerTool.picker = staticmethod(lambda parent: picked["p"])
opened = []; qt.QrScannerTool.browser = staticmethod(lambda u: opened.append(u)); ask = {"v": True}; asked = []
qt.QrScannerTool.confirm = staticmethod(lambda t, x, p: (asked.append(x), ask["v"])[1])
tool = qt.QrScannerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
check("camera off, nothing found at start", not tool.panel.running and tool.results == [] and cam["streams"] == [])
check("cancelled picker", tool.open_picture() is False)
picked["p"] = link_path; check("open a picture with a link", tool.open_picture() is True and until(lambda: len(tool.results) == 1, 8) and tool.results[0]["kind"] == "link" and "Found 1 code" in tool.status.cget("text"))
check("picture shown with a box", tool.photo is not None and tool.canvas.itemcget(tool.canvas_text, "text") == "")
check("detail and link button for a link", "example.com/page" in tool.detail.get("1.0", "end") and tool.link_btn.winfo_ismapped() and not tool.pw_btn.winfo_ismapped())
check("open link asks first", tool.open_link() is True and opened == ["https://example.com/page"] and "Only open links from codes you trust" in asked[-1])
ask["v"] = False; check("declined: not opened", tool.open_link() is False and len(opened) == 1); ask["v"] = True
check("copy", tool.copy() and tool.clipboard_get() == "https://example.com/page")
picked["p"] = wifi_path; tool.open_picture(); until(lambda: len(tool.results) == 2, 8)
check("wifi code: details and password button", "HomeNet" in tool.detail.get("1.0", "end") and "s3cret" in tool.detail.get("1.0", "end") and tool.pw_btn.winfo_ismapped() and not tool.link_btn.winfo_ismapped())
check("copy password", tool.copy_password() and tool.clipboard_get() == "s3cret")
check("description in the list", "Wi-Fi network \"HomeNet\"" in tool.tree.set("1", "what"))
picked["p"] = bar_path; tool.open_picture(); until(lambda: len(tool.results) == 3, 8)
check("barcode: product, no link/password buttons", tool.results[2]["kind"] == "product" and "Product" in tool.tree.set("2", "what") and not tool.link_btn.winfo_ismapped() and not tool.pw_btn.winfo_ismapped())
picked["p"] = link_path; tool.open_picture(); pump(1.0)
check("same code again is not listed twice", len(tool.results) == 3)
picked["p"] = blank_path; tool.open_picture(); until(lambda: not tool.scanning, 8)
check("nothing found message", "No QR code or barcode" in tool.status.cget("text") and len(tool.results) == 3)
picked["p"] = txt_path; tool.open_picture(); until(lambda: not tool.scanning, 8)
check("not a picture message", "couldn't be opened" in tool.status.cget("text"))
picked["p"] = os.path.join(T, "gone.png"); tool.open_picture(); until(lambda: not tool.scanning, 8); check("missing file message", "couldn't be opened" in tool.status.cget("text"))
# a javascript: code can never be opened
tool.add_results([{"text": "javascript:alert(1)", "format": "QR Code", "format_id": "QRCode", "points": [(0, 0)] * 4, "kind": qe.classify("javascript:alert(1)")}])
check("javascript: is plain text, no open button", tool.results[-1]["kind"] == "text" and not tool.link_btn.winfo_ismapped() and tool.open_link() is False and len(opened) == 1)
tool.tree.selection_remove(tool.tree.selection()); check("copy with nothing picked", tool.copy() is False)
tool.clear(); check("clear", tool.results == [] and tool.tree.get_children() == ())
# paste
Image.new("RGB", (10, 10)).save(os.path.join(T, "p.png"))
check("paste with an empty clipboard", tool.paste_picture() is False and "no picture on the clipboard" in tool.status.cget("text"))
check("a picture object works as a source", tool.scan_picture(qe.make_code("pasted one", size=300)) and until(lambda: any(r["text"] == "pasted one" for r in tool.results), 8))
tool.clear()
# camera
p = tool.panel; p.toggle(); check("camera on only after pressing", until(lambda: p.running, 8) and len(cam["streams"]) == 1)
check("finds the code and turns the camera off", until(lambda: len(tool.results) == 1 and not p.running, 15) and tool.results[0]["text"] == "https://example.com/from-camera" and cam["streams"][0].stopped and "found" in p.status.cget("text"))
tool.stop_var.set(False); tool.clear(); cam["code"] = "keep looking"; p.toggle(); until(lambda: p.running, 8)
check("with the box unticked it keeps running and lists new codes once", until(lambda: len(tool.results) == 1, 15) and (pump(1.0), p.running and len(tool.results) == 1)[1])
cam["code"] = "second code"; check("a different code is added", until(lambda: len(tool.results) == 2, 15))
p.toggle(); check("off", not p.running)
tool.stop_var.set(True); tool.save(); check("settings saved", core.load_config()["qrscanner"]["stop_when_found"] is True and core.load_config()["qrscanner"]["camera"] == "Cam A")
p.toggle(); until(lambda: p.running, 8); tool.go_back(); check("leaving turns the camera off", not p.running and cam["streams"][-1].stopped)
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
