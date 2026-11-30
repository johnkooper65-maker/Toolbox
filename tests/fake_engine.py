"""Builds a fake 'realesrgan-ncnn-vulkan' zip that behaves like the real CLI (for tests)."""
import io, os, stat, sys, zipfile

SCRIPT = r'''#!/usr/bin/python3.12
import os, sys, time
from pathlib import Path
from PIL import Image
a = sys.argv[1:]
opt = {}
i = 0
while i < len(a):
    if a[i] == "-x": opt["x"] = True; i += 1
    else: opt[a[i]] = a[i + 1]; i += 2
if os.environ.get("FAKE_FAIL") == "vulkan":
    sys.stderr.write("[0 NVIDIA]  queueC=2[8]\nvkEnumeratePhysicalDevices failed -3\ninvalid gpu device\n"); sys.exit(1)
log = os.environ.get("FAKE_LOG")
if log: open(log, "a").write(" ".join(a) + "\n")
name, s, m = opt["-n"], int(opt["-s"]), Path(opt["-m"])
need = m / (name + ".param") if name == "realesrgan-x4plus" or name == "realesrgan-x4plus-anime" else m / f"{name}-x{s}.param"
if not need.is_file() or not need.with_suffix(".bin").is_file():
    sys.stderr.write("failed to load model\n"); sys.exit(2)
if name != "realesr-animevideov3" and s != 4:
    sys.stderr.write("unsupported scale\n"); sys.exit(3)
im = Image.open(opt["-i"]); im.load()
time.sleep(float(os.environ.get("FAKE_START", "0")))
for p in (0, 25, 50, 75):
    sys.stderr.write("%.2f%%\n" % p); sys.stderr.flush(); time.sleep(float(os.environ.get("FAKE_SLEEP", "0.02")))
out = im.convert("RGBA" if "A" in im.getbands() else "RGB").resize((im.width * s, im.height * s), Image.BICUBIC)
out.save(opt["-o"])
sys.stderr.write("100.00%\n")
'''

def make_zip(top_dir=None, platform_exe="realesrgan-ncnn-vulkan", models=True):
    buf = io.BytesIO()
    pre = (top_dir + "/") if top_dir else ""
    with zipfile.ZipFile(buf, "w") as z:
        zi = zipfile.ZipInfo(pre + platform_exe); zi.external_attr = (stat.S_IFREG | 0o755) << 16
        z.writestr(zi, SCRIPT)
        if models:
            for n in ("realesrgan-x4plus", "realesrgan-x4plus-anime", "realesr-animevideov3-x2", "realesr-animevideov3-x3", "realesr-animevideov3-x4"):
                z.writestr(pre + f"models/{n}.param", "7767517\n"); z.writestr(pre + f"models/{n}.bin", b"\0\0")
        z.writestr(pre + "README.txt", "fake")
    return buf.getvalue()
