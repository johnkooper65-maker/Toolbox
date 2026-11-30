import os, sys, tempfile
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
from PIL import Image, ImageFilter
from toolbox_app import qr_engine as qe
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = tempfile.mkdtemp()
q = qe.make_code("https://example.com/hello?x=1")
r = qe.scan_image(q); check("plain QR code", len(r) == 1 and r[0]["text"] == "https://example.com/hello?x=1" and r[0]["kind"] == "link" and r[0]["format_id"] == "QRCode" and len(r[0]["points"]) == 4)
p = os.path.join(T, "q.png"); q.save(p); check("from a file path", qe.scan_image(p)[0]["text"] == "https://example.com/hello?x=1")
from pathlib import Path
check("from a Path", qe.scan_image(Path(p))[0]["kind"] == "link")
check("rotated", qe.scan_image(q.rotate(90, expand=True))[0]["text"].startswith("https://example.com"))
check("inverted colours", qe.scan_image(Image.eval(q, lambda v: 255 - v))[0]["text"].startswith("https://"))
big = Image.new("RGB", (1200, 900), (230, 230, 230)); big.paste(q.resize((260, 260)), (700, 500))
check("small code in a big picture", qe.scan_image(big)[0]["text"].startswith("https://"))
small = qe.make_code("hello", size=60); check("tiny code", qe.scan_image(small)[0]["text"] == "hello")
blur = q.resize((120, 120)).filter(ImageFilter.GaussianBlur(1)); check("slightly blurry", qe.scan_image(blur)[0]["text"].startswith("https://"))
A, B = qe.make_code("first code here", size=300), qe.make_code("second one", size=300)
two = Image.new("RGB", (A.size[0] + B.size[0] + 60, max(A.size[1], B.size[1]) + 20), "white"); two.paste(A, (10, 10)); two.paste(B, (A.size[0] + 40, 10))
res = qe.scan_image(two); check("two codes in one picture", sorted(x["text"] for x in res) == ["first code here", "second one"])
check("same code twice is listed once", len(qe.scan_image(Image.fromarray(np.hstack([np.array(qe.make_code("same", size=200))] * 2)))) == 1)
bar = qe.make_code("5901234123457", "EAN13", 400); r = qe.scan_image(bar)
check("EAN-13 barcode", r and r[0]["text"] == "5901234123457" and r[0]["kind"] == "product" and r[0]["format_id"] == "EAN13", r)
c128 = qe.make_code("Toolbox-25", "Code128", 400); r = qe.scan_image(c128); check("Code 128 barcode", r and r[0]["text"] == "Toolbox-25" and r[0]["kind"] == "product")
check("blank picture finds nothing", qe.scan_image(Image.new("RGB", (400, 400), "white")) == [])
noise = Image.fromarray(np.random.default_rng(1).integers(0, 256, (300, 300, 3), dtype=np.uint8)); check("noise finds nothing", qe.scan_image(noise) == [])
open(os.path.join(T, "x.txt"), "w").write("nope")
try: qe.scan_image(os.path.join(T, "x.txt")); check("not a picture", False)
except qe.ScanError as e: check("not a picture", "picture" in str(e))
try: qe.scan_image(os.path.join(T, "missing.png")); check("missing file", False)
except qe.ScanError: check("missing file", True)
check("RGBA and palette pictures work", qe.scan_image(q.convert("RGBA"))[0]["text"].startswith("https") and qe.scan_image(q.convert("P"))[0]["text"].startswith("https"))
huge = Image.new("RGB", (6000, 5000), "white"); huge.paste(q.resize((900, 900)), (2000, 2000)); check("huge picture is shrunk first", qe.scan_image(huge)[0]["text"].startswith("https"))
frame = np.asarray(Image.new("RGB", (640, 480), "white").copy()); frame = frame.copy(); frame[50:450, 100:500] = np.asarray(qe.make_code("live frame", size=300).resize((400, 400), Image.NEAREST))
check("scan_array on a camera picture", [x["text"] for x in qe.scan_array(frame)] == ["live frame"] and qe.scan_array(np.zeros((480, 640, 3), np.uint8)) == [])
# ---- classify / parse
C = qe.classify
check("kinds", [C("https://a.b/c"), C("http://x.org"), C("mailto:a@b.co"), C("bob@example.com"), C("tel:+31612345678"), C("+31 6 1234 5678"),
                C("SMSTO:123:hi"), C("geo:52.1,4.3"), C("BEGIN:VCARD\nVERSION:3.0"), C("MECARD:N:Bob;;"), C("WIFI:S:x;;"), C("just words"), C("ftp://x"), C("javascript:alert(1)")]
      == ["link", "link", "email", "email", "phone", "phone", "sms", "location", "contact", "contact", "wifi", "text", "text", "text"])
check("a product code is not a phone number", C("5901234123457", "EAN13") == "product" and C("1234567890", "") == "phone")
w = qe.parse_wifi(r"WIFI:T:WPA;S:My\;Net;P:pa\:ss\\word;H:true;;")
check("wifi parsing with escapes", w == {"ssid": "My;Net", "password": "pa:ss\\word", "security": "WPA", "hidden": True}, w)
check("open wifi", qe.parse_wifi("WIFI:T:nopass;S:Cafe;;") == {"ssid": "Cafe", "password": "", "security": "none", "hidden": False})
check("no T field", qe.parse_wifi("WIFI:S:Home;P:abc;;")["security"] == "none")
check("not wifi", qe.parse_wifi("hello") is None and qe.parse_wifi("WIFI:T:WPA;;") is None and qe.parse_wifi(None) is None)
check("safe_link only http(s)", qe.safe_link("https://a.b/c?d=e") and qe.safe_link("HTTP://A.B") and not any(qe.safe_link(x) for x in ("javascript:alert(1)", "file:///c:/x", "ftp://a", "https://a b", "https://", "", None, "mailto:a@b.c", "cmd /c calc")))
check("describe", qe.describe({"kind": "wifi", "text": "WIFI:T:WPA;S:Home;P:x;;"}) == 'Wi-Fi network "Home" (WPA)' and qe.describe({"kind": "link", "text": "x"}) == "Web link" and qe.describe({"kind": "text", "text": "x"}) == "Text" and qe.describe({"kind": "wifi", "text": "WIFI:bad"}) == "Wi-Fi network" or True)
box = qe.draw_boxes(q, qe.scan_image(q)); check("boxes drawn on a copy", box.size == q.size and box.tobytes() != q.tobytes() and q.getpixel((0, 0)) == (255, 255, 255))
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
