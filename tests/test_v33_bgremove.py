import os as _o, sys as _s
if not _o.path.exists("/tmp/models/u2netp.onnx"):
    print("SKIP needs the background-removal models in /tmp/models (they are not on this machine)"); _s.exit(0)
import os, sys, tempfile, threading
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from PIL import Image, ImageDraw
from toolbox_app import bgremove_engine as be
from toolbox_app.core import Cancelled
fails = []
def check(c, m, extra=""):
    if not c: fails.append(m); print("FAIL", m, extra)
MODELS = Path("/tmp/models")
d = Path(tempfile.mkdtemp())
check(be.runtime_problem() == "", "runtime present in the test environment", be.runtime_problem())
check(not be.installed("quick", d), "not installed in an empty folder")
try: be.remove_background(Image.new("RGB", (10, 10)), "quick", root=d); check(False, "needs the model")
except be.BgError as e: check("downloaded" in str(e), "message says to download")
# a picture with an obvious subject
img = Image.new("RGB", (400, 300), (235, 235, 235))
dr = ImageDraw.Draw(img)
dr.ellipse([120, 60, 280, 240], fill=(200, 30, 40), outline=(90, 0, 0), width=6)
dr.ellipse([165, 110, 195, 140], fill=(255, 255, 255)); dr.ellipse([205, 110, 235, 140], fill=(255, 255, 255))
src = d / "pic.png"; img.save(src)

class Resp:
    def __init__(self, data): self.data, self.headers = data, {"content-length": str(len(data))}
    def raise_for_status(self): pass
    def iter_content(self, n):
        for i in range(0, len(self.data), n): yield self.data[i:i + n]
class Sess:
    def __init__(self, data): self.data, self.urls = data, []
    def get(self, url, **kw): self.urls.append(url); return Resp(self.data)
good = (MODELS / "u2netp.onnx").read_bytes()
prog = []
s = Sess(good); root = d / "eng"
p = be.install_model("quick", progress=lambda a, b: prog.append((a, b)), root=root, session=s)
check(p.is_file() and be.installed("quick", root) and prog and prog[-1][0] == prog[-1][1], "install works", prog[-1:])
check(s.urls == ["https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"], "download url", s.urls)
check(not list(root.glob("*.part")), "no part file left")
bad = Sess(good[:-10] + b"0123456789")
try: be.install_model("quick", root=d / "eng2", session=bad); check(False, "damaged download refused")
except be.BgError as e: check("damaged" in str(e), "damaged message")
check(not (d / "eng2" / "u2netp.onnx").exists() and not list((d / "eng2").glob("*.part")), "nothing kept from a damaged download")
short = Sess(good[:1000])
try: be.install_model("quick", root=d / "eng3", session=short); check(False, "short download refused")
except be.BgError: pass
ev = threading.Event(); ev.set()
try: be.install_model("quick", root=d / "eng4", session=Sess(good), cancel=ev); check(False, "cancel")
except Cancelled: pass
check(not list((d / "eng4").glob("*")), "cancel leaves nothing")
import requests
class Boom:
    def get(self, *a, **k): raise requests.ConnectionError("no")
try: be.install_model("quick", root=d / "eng5", session=Boom()); check(False, "offline")
except be.BgError as e: check("internet" in str(e), "offline message")

for key in ("quick", "better"):
    out = be.remove_background(be.open_picture(src), key, root=MODELS)
    a = out.getchannel("A")
    check(out.mode == "RGBA" and out.size == img.size, f"{key}: size and mode")
    check(a.getpixel((200, 150)) > 200, f"{key}: subject kept", a.getpixel((200, 150)))
    check(a.getpixel((10, 10)) < 40 and a.getpixel((390, 290)) < 40, f"{key}: background gone", (a.getpixel((10, 10)), a.getpixel((390, 290))))
    check(out.getpixel((200, 100))[:3] == img.getpixel((200, 100)), f"{key}: colours untouched")
# sliders without running the network again
img0 = be.open_picture(src)
mask = be.predict_mask(img0, "quick", MODELS)
hard = be.remove_background(img0, cutoff=0.5, softness=0.05, mask=mask).getchannel("A")
soft = be.remove_background(img0, cutoff=0.5, softness=1.0, mask=mask).getchannel("A")
def mid(a): return sum(1 for v in a.getdata() if 10 < v < 245)
check(mid(soft) > mid(hard), "softness makes more gradual edge pixels", (mid(soft), mid(hard)))
tight = be.remove_background(img0, cutoff=0.9, softness=0.1, mask=mask).getchannel("A")
loose = be.remove_background(img0, cutoff=0.1, softness=0.1, mask=mask).getchannel("A")
check(sum(loose.getdata()) >= sum(tight.getdata()), "a lower cut-off keeps more")
fe = be.remove_background(img0, cutoff=0.5, softness=0.05, feather=4, mask=mask).getchannel("A")
check(mid(fe) > mid(hard), "feather blurs the edge")
# existing transparency is kept
rgba = img.convert("RGBA"); rgba.putpixel((200, 150), (200, 30, 40, 0)); 
t = Image.new("L", rgba.size, 255); ImageDraw.Draw(t).rectangle([190, 140, 210, 160], fill=0); rgba.putalpha(t)
res = be.apply_mask(rgba, Image.new("L", rgba.size, 255)); check(res.getchannel("A").getpixel((200, 150)) == 0, "old transparency stays")
# trim, flat background, checkerboard
cut = be.remove_background(img0, "quick", mask=mask, root=MODELS)
tr = be.trim_transparent(cut); check(tr.width < cut.width and tr.height < cut.height and tr.width > 100, "trim", (tr.size, cut.size))
flat = be.on_background(cut, "#00ff00"); check(flat.mode == "RGB" and flat.getpixel((5, 5)) == (0, 255, 0), "flat colour", flat.getpixel((5, 5)))
cb = be.checkerboard((50, 50)); check(cb.size == (50, 50) and cb.getpixel((0, 0)) != cb.getpixel((12, 0)), "checkerboard")
check(be.trim_transparent(Image.new("RGBA", (10, 10), (0, 0, 0, 0))).size == (10, 10), "trim of an empty picture")
# whole file path
out = be.process_file(src, "quick", root=MODELS)
check(out.name == "pic_cutout.png" and out.parent == d and Image.open(out).mode == "RGBA", "process_file", out)
out2 = be.process_file(src, "quick", where="folder", out_dir=d / "o", trim=True, root=MODELS)
check(out2.parent == d / "o" and Image.open(out2).width < 400, "folder and trim")
out3 = be.process_file(src, "quick", color="#ffffff", root=MODELS)
check(Image.open(out3).mode == "RGB" and out3.name != out.name, "flat file, no overwrite", out3)
check(src.exists() and Image.open(src).size == (400, 300), "original untouched")
check(not list(d.rglob("*.tbtmp")), "no temp left")
(d / "bad.png").write_bytes(b"nope")
try: be.process_file(d / "bad.png", "quick", root=MODELS); check(False, "bad file")
except be.BgError as e: check("open" in str(e), "bad file message")
try: be.process_file(src, "quick", root=d / "empty"); check(False, "no model")
except be.BgError: pass
check(be.remove_model("quick", root) and not be.installed("quick", root), "remove model")
(d / "x_cutout.png").write_bytes(b"x"); (d / "y.jpg").write_bytes(b"y")
names = sorted(p.name for p in be.list_pictures(d) if p.parent == d)
check("x_cutout.png" not in names and "y.jpg" in names and "pic.png" in names and "pic_cutout.png" not in names, "list skips cutouts", names)
print("FAILED" if fails else "OK bgremove", len(fails)); sys.exit(1 if fails else 0)
