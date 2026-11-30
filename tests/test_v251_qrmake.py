import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app import qr_engine as qe, core, registry
from toolbox_app.tools import qrscanner as qt
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
SAMPLE = {"EAN13": "123456789012", "EAN8": "1234567", "UPCA": "12345678901", "ITF": "1234", "Code39": "ABC 123", "Codabar": "A123B"}
for label, k, hint in qe.GENERATE_KINDS:
    t = SAMPLE.get(k, "Hello, wörld 123" if k in ("QRCode", "Aztec", "DataMatrix", "PDF417") else "Hello-123")
    im = qe.generate(t, k)
    got = qe.scan_image(im)
    want = {"EAN13": "1234567890128", "EAN8": "12345670", "UPCA": "0123456789012"}.get(k, t)
    check(f"{label}: made, readable, same text", isinstance(im, Image.Image) and im.size[0] >= 150 and got and got[0]["text"] == want and (k == "UPCA" or got[0]["format_id"] == k), (im.size, got and got[0]["text"]))
for kind, bad in (("EAN13", "12345"), ("EAN13", "12345678901a"), ("EAN8", "123"), ("UPCA", "1"), ("ITF", "123"), ("Code39", "abc!"), ("Codabar", "123"), ("Code128", "日本語"), ("QRCode", ""), ("QRCode", "   "), ("QRCode", "x" * 5000), ("Nope", "x")):
    try: qe.generate(bad, kind); ok = False
    except qe.ScanError as e: ok = bool(str(e))
    check(f"rejected with a sentence: {kind} {bad[:12]!r}", ok)
check("QR keeps emoji and other alphabets", qe.scan_image(qe.generate("日本語 😀", "QRCode"))[0]["text"] == "日本語 😀")
w = qe.wifi_text("Home;Net", "pa:ss;word", "WPA"); p = qe.parse_wifi(w)
check("wifi text round trips", p["ssid"] == "Home;Net" and p["password"] == "pa:ss;word" and p["security"] == "WPA", w)
check("a made wifi code is understood by the scanner", qe.scan_image(qe.generate(w, "QRCode"))[0]["kind"] == "wifi")
check("open network", qe.parse_wifi(qe.wifi_text("Cafe"))["security"] == "none")
# registry
ent = next(e for e in registry.TOOLS if e["cls"] is qt.QrScannerTool)
check("renamed, same id so customisation is kept", ent["name"] == "Barcode & QR" and ent["short"] == "Barcode & QR" and ent.get("id") == "Barcode & QR Scanner" and registry.TOOL_SETTINGS.get("Barcode & QR Scanner") == ("qrscanner",))
check("title", qt.QrScannerTool.TITLE == "Barcode & QR" and "make" in ent["desc"].lower())
# UI
root = tk.Tk(); root.geometry("1100x800")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
saved = {"p": None}
qt.QrScannerTool.code_saver = staticmethod(lambda parent: saved["p"])
qt.QrScannerTool.lister = staticmethod(lambda: [])
tool = qt.QrScannerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
check("still two tabs only", tool.notebook.index("end") == 2)
check("make section is on the picture tab", tool.make_entry.winfo_ismapped() and tool.kind_box.winfo_ismapped() and str(tool.save_code_btn.cget("state")) == "disabled")
check("QR is the first kind, hint shown", tool.kind_id() == "QRCode" and "text" in tool.kind_hint.cget("text").lower())
check("empty text is explained", tool.make_code() is False and "Type what" in tool.status.cget("text"))
tool.make_text.set("https://example.com/x"); check("make a QR code", tool.make_code() is True and tool.made is not None and tool.photo is not None and str(tool.save_code_btn.cget("state")) == "normal")
check("shown code scans back", qe.scan_image(tool.made)[0]["text"] == "https://example.com/x")
tool.kind_var.set("EAN-13 barcode (shop products)"); tool.kind_changed(); check("hint changes with the kind", "12 or 13" in tool.kind_hint.cget("text") and tool.kind_id() == "EAN13")
tool.make_text.set("abc"); first = tool.made; check("wrong text for the kind is explained and the old code stays", tool.make_code() is False and "12 or 13 digits" in tool.status.cget("text") and tool.made is first)
tool.make_text.set("590123412345"); check("barcode made", tool.make_code() and qe.scan_image(tool.made)[0]["text"] == "5901234123457")
out = os.path.join(home, "c.png"); saved["p"] = out; check("save code as png", tool.save_code() and Image.open(out).size == tool.made.size and "Saved" in tool.status.cget("text"))
saved["p"] = os.path.join(home, "c.jpg"); check("save as jpg", tool.save_code() and Image.open(saved["p"]).format == "JPEG")
saved["p"] = os.path.join(home, "noext"); check("no extension gets .png", tool.save_code() and os.path.exists(saved["p"] + ".png"))
saved["p"] = ""; check("cancelled", tool.save_code() is False)
saved["p"] = os.path.join(home, "no", "dir", "x.png"); check("unwritable place explained", tool.save_code() is False and "couldn't be saved" in tool.status.cget("text"))
tool.make_entry.event_generate("<Return>"); 
tool.destroy(); root.destroy()
tool2_cfg = core.load_config()["qrscanner"]
check("chosen kind remembered", tool2_cfg.get("make_kind") == "EAN13", tool2_cfg)
root = tk.Tk(); tool = qt.QrScannerTool(root, lambda: None); pump(.2)
check("and restored next time", tool.kind_id() == "EAN13"); tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
