import os, sys, tempfile, threading, http.server, socketserver, time, zipfile, io
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["NO_PROXY"] = "127.0.0.1,localhost"; os.environ["no_proxy"] = "127.0.0.1,localhost"
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
from PIL import Image
import fake_engine
from toolbox_app import upscale_engine as ue
from toolbox_app.core import Cancelled

# ---- fake release server
ZIPS = {"/good.zip": fake_engine.make_zip(), "/nested.zip": fake_engine.make_zip(top_dir="realesrgan-ncnn-vulkan-20220424-ubuntu"),
        "/nomodels.zip": fake_engine.make_zip(models=False), "/bad.zip": b"not a zip"}
evil = io.BytesIO()
with zipfile.ZipFile(evil, "w") as z: z.writestr("../evil.txt", "x"); z.writestr("realesrgan-ncnn-vulkan", "x")
ZIPS["/evil.zip"] = evil.getvalue()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = ZIPS.get(self.path)
        if data is None: self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers()
        for i in range(0, len(data), 1000): self.wfile.write(data[i:i+1000]); time.sleep(0.001)
    def log_message(self, *a): pass
srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"

# ---- URL / names
assert ue.ENGINE_URL.startswith("https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-")
assert ue.find_engine() is None
# ---- install: good, nested, failures
tmp = Path(tempfile.mkdtemp())
prog = []
exe = ue.install_engine(lambda d, t: prog.append((d, t)), url=base + "/good.zip", dest=tmp / "e1")
assert exe and exe.name == ue.EXE_NAME and os.access(exe, os.X_OK), exe
assert prog and prog[-1][0] == prog[-1][1] > 0
assert set(ue.models_present(exe)) == {"photo", "anime", "fast"}
exe2 = ue.install_engine(url=base + "/nested.zip", dest=tmp / "e2"); assert exe2.parent == tmp / "e2" / "realesrgan-ncnn-vulkan-20220424-ubuntu" or exe2.parent == tmp / "e2", exe2
for bad, text in (("/nomodels.zip", "models"), ("/bad.zip", "valid zip"), ("/evil.zip", "unsafe"), ("/missing.zip", "download")):
    try: ue.install_engine(url=base + bad, dest=tmp / "e3"); raise SystemExit("should fail " + bad)
    except ue.UpscaleError as e: assert text in str(e), (bad, e)
assert not (tmp / "evil.txt").exists() and not list(tmp.glob("*.part")) and not (tmp / "engine-new").exists()
# cancel mid-download
ev = threading.Event(); ev.set()
try: ue.install_engine(url=base + "/good.zip", dest=tmp / "e4", cancel=ev); raise SystemExit("no cancel")
except Cancelled: pass
# default install location + find_engine (custom folder first)
ue.ENGINE_ROOT = tmp / "default"
ue.install_engine(url=base + "/good.zip", dest=ue.ENGINE_ROOT); assert ue.find_engine() and ue.find_engine(tmp / "e1") == exe
print("install OK")

# ---- progress parsing + command
assert ue.parse_progress("12.50%\n") == 12.5 and ue.parse_progress("0.00%\r25.00%\r") == 25.0 and ue.parse_progress("no") is None
cmd = ue.build_command(exe, "a.png", "b.png", "realesrgan-x4plus", 4, gpu="auto", tile=0)
assert cmd[:7] == [str(exe), "-i", "a.png", "-o", "b.png", "-n", "realesrgan-x4plus"] and "-g" not in cmd and "-t" not in cmd
cmd = ue.build_command(exe, "a.png", "b.png", "m", 2, gpu="-1", tile=200); assert "-g" in cmd and cmd[cmd.index("-g") + 1] == "-1" and cmd[cmd.index("-t") + 1] == "200"
assert "GPU" not in ue.explain_failure("x") and "graphics card" in ue.explain_failure("vkEnumeratePhysicalDevices failed -3")
assert "memory" in ue.explain_failure("vkAllocateMemory failed")

# ---- upscale files
src = Path(tempfile.mkdtemp())
def pic(name, size=(40, 30), mode="RGB", color=(200, 30, 30)):
    im = Image.new(mode, size, color if mode == "RGB" else color + (128,))
    for x in range(size[0]): im.putpixel((x, 5), (0, 0, 255) if mode == "RGB" else (0, 0, 255, 255))
    p = src / name; im.save(p); return p
log = tmp / "calls.log"; os.environ["FAKE_LOG"] = str(log)
seen = []
a = pic("a.png"); out = tmp / "o" / "a_x4.png"
i, o = ue.upscale_file(a, out, exe=exe, model_key="photo", scale=4, progress=seen.append)
assert i == (40, 30) and o == (160, 120) and Image.open(out).size == (160, 120), (i, o)
assert seen and seen[-1] >= 75 and sorted(seen) == seen
# 2x with a 4x-only model: engine at 4, then Lanczos down to exactly 2x
out2 = tmp / "o" / "a_x2.png"; i, o = ue.upscale_file(a, out2, exe=exe, model_key="anime", scale=2)
assert o == (80, 60) and Image.open(out2).size == (80, 60) and "-s 4" in log.read_text().splitlines()[-1] and "realesrgan-x4plus-anime" in log.read_text().splitlines()[-1]
# animevideov3 does 3x natively
out3 = tmp / "o" / "a_x3.png"; i, o = ue.upscale_file(a, out3, exe=exe, model_key="fast", scale=3)
assert o == (120, 90) and "-s 3" in log.read_text().splitlines()[-1]
# jpg / webp output, alpha handled
b = pic("b.png", mode="RGBA"); oj = tmp / "o" / "b.jpg"; ue.upscale_file(b, oj, exe=exe, scale=2, fmt="JPG", quality=80)
assert Image.open(oj).format == "JPEG" and Image.open(oj).mode == "RGB" and Image.open(oj).size == (80, 60)
ow = tmp / "o" / "b.webp"; ue.upscale_file(b, ow, exe=exe, scale=2, fmt="WebP"); assert Image.open(ow).format == "WEBP"
op = tmp / "o" / "b_alpha.png"; ue.upscale_file(b, op, exe=exe, scale=2); assert Image.open(op).mode == "RGBA"
# bmp / tiff -> converted to PNG for the engine; odd file names
for ext in ("bmp", "tiff"):
    p = src / f"c.{ext}"; Image.new("RGB", (10, 10), "green").save(p)
    ue.upscale_file(p, tmp / "o" / f"c_{ext}.png", exe=exe, scale=2); assert Image.open(tmp / "o" / f"c_{ext}.png").size == (20, 20)
    assert ".png" in log.read_text().splitlines()[-1].split("-i ")[1].split(" ")[0]
p = src / "ünï cødé 图.png"; Image.new("RGB", (10, 10), "blue").save(p)
ue.upscale_file(p, tmp / "o" / "uni.png", exe=exe, scale=2); assert "input.png" in log.read_text().splitlines()[-1]
# classic mode
oc = tmp / "o" / "classic.png"; i, o = ue.upscale_file(a, oc, mode="classic", scale=3); assert o == (120, 90)
oc2 = tmp / "o" / "classic_a.png"; ue.upscale_file(b, oc2, mode="classic", scale=2); assert Image.open(oc2).mode == "RGBA"
# errors
os.environ["FAKE_FAIL"] = "vulkan"
try: ue.upscale_file(a, tmp / "o" / "x.png", exe=exe, scale=4); raise SystemExit("no error")
except ue.UpscaleError as e: assert "graphics card" in str(e); print("fail msg:", e)
assert not (tmp / "o" / "x.png").exists()
del os.environ["FAKE_FAIL"]
try: ue.upscale_file(a, tmp / "o" / "x.png", mode="ai", exe=None); raise SystemExit("no engine")
except ue.UpscaleError as e: assert "isn't installed" in str(e)
junk = src / "junk.png"; junk.write_bytes(b"nope")
try: ue.upscale_file(junk, tmp / "o" / "x.png", mode="classic"); raise SystemExit("junk")
except ue.UpscaleError as e: assert "open" in str(e)
big = src / "big.png"; Image.new("L", (7000, 7000)).save(big)
try: ue.upscale_file(big, tmp / "o" / "x.png", mode="classic", scale=4); raise SystemExit("big")
except ue.UpscaleError as e: assert "too big" in str(e), e
# cancel a running engine
os.environ["FAKE_SLEEP"] = "1.0"; ev = threading.Event(); threading.Timer(0.6, ev.set).start(); t0 = time.time()
try: ue.upscale_file(a, tmp / "o" / "slow.png", exe=exe, scale=4, cancel=ev); raise SystemExit("not cancelled")
except Cancelled: pass
assert time.time() - t0 < 3 and not (tmp / "o" / "slow.png").exists(); del os.environ["FAKE_SLEEP"]
assert not [d for d in Path(tempfile.gettempdir()).glob("tb_upscale_*")], "temp dirs left behind"
print("UPSCALE ENGINE OK")
