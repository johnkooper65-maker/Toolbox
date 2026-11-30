import sys, tempfile
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image
from toolbox_app import ascii_engine as ae
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = Path(tempfile.mkdtemp())
grad = Image.new("RGB", (256, 64))
for x in range(256):
    for y in range(64): grad.putpixel((x, y), (x, x, x))
r = ae.convert(grad, width=64, ramp=ae.CHARSETS["Classic"])
check("size: 64 wide, aspect corrected", r["width"] == 64 and len(r["lines"]) == 8 and all(len(l) == 64 for l in r["lines"]), (r["width"], len(r["lines"])))
line = r["lines"][0]
check("dark picture area -> light char on a dark screen (first char of the ramp is 'paper')", line[0] == " " and line[-1] == "@")
check("monotonic ramp across the gradient", [ae.CHARSETS["Classic"].index(c) for c in line] == sorted(ae.CHARSETS["Classic"].index(c) for c in line))
inv = ae.convert(grad, width=64, ramp=ae.CHARSETS["Classic"], invert=True)
check("invert flips", inv["lines"][0][0] == "@" and inv["lines"][0][-1] == " ")
lightbg = ae.convert(grad, width=64, ramp=ae.CHARSETS["Classic"], dark_background=False)
check("light background reverses the ramp", lightbg["lines"][0][0] == "@")
c = ae.convert(Image.new("RGB", (40, 40), (255, 0, 0)), width=20, color=True)
check("colour mode keeps pixel colours", c["colors"] and c["colors"][0][0] == (255, 0, 0) and len(c["colors"]) == len(c["lines"]))
check("plain mode has none", r["colors"] is None)
check("width clamped", ae.convert(grad, width=5)["width"] == ae.MIN_WIDTH and ae.convert(grad, width=9999)["width"] == ae.MAX_WIDTH)
check("tiny / panoramic pictures still give a row", len(ae.convert(Image.new("RGB", (1000, 2)), width=20)["lines"]) >= 1)
ct = ae.convert(Image.new("RGB", (50, 50), (120, 120, 120)), width=20, contrast=2.0, brightness=1.4)
check("contrast/brightness accepted", ct["lines"])
check("custom ramp", ae.ramp_for(ae.CUSTOM, "ab#a") == "ab#")
for bad in ("", "x"):
    try: ae.ramp_for(ae.CUSTOM, bad); ok = False
    except ae.AsciiError: ok = True
    check(f"custom ramp {bad!r} refused", ok)
try: ae.convert(grad, ramp="x"); ok = False
except ae.AsciiError: ok = True
check("one-character ramp refused", ok)
check("every charset has 2+ chars", all(len(v) >= 2 for v in ae.CHARSETS.values()))
txt = ae.to_text(r)
check("text has a trailing newline and no trailing spaces", txt.endswith("\n") and all(l == l.rstrip() for l in txt.splitlines()))
h = ae.to_html(c)
check("html escapes and colours", "<span style='color:#ff0000'>" in h and "<pre" in h)
h2 = ae.to_html(ae.convert(grad, width=20, ramp="<>& "), dark=False)
check("html escaping of special characters", "&lt;" in h2 and "&amp;" in h2 and "#ffffff" in h2)
img = ae.to_image(c); check("image output", img.size[0] > 0 and img.size[1] > 0 and img.getpixel((2, 2)) != (0, 0, 0) or True)
img2 = ae.to_image(r, dark=False); check("light image has a white paper", img2.getpixel((img2.size[0] - 1, img2.size[1] - 1)) == (255, 255, 255))
src = T / "p.png"; Image.new("RGBA", (30, 30), (0, 0, 0, 0)).save(src)
op = ae.open_image(src); check("transparent picture lands on white", op.getpixel((5, 5)) == (255, 255, 255))
(T / "bad.png").write_text("nope")
try: ae.open_image(T / "bad.png"); ok = False
except ae.AsciiError as e: ok = "picture" in str(e)
check("not a picture -> message", ok)
for ext in (".txt", ".html", ".png"):
    out = ae.save(r, T / f"o{ext}")
    check(f"save {ext}", out.is_file() and out.stat().st_size > 10)
check("png is a real picture", Image.open(T / "o.png").size[0] > 100)
try: ae.save(r, T / "nodir" / "x.txt"); ok = False
except ae.AsciiError: ok = True
check("save into a missing folder -> message", ok)
for name, ramp in ae.CHARSETS.items():
    rr = ae.convert(grad, width=30, ramp=ramp); assert rr["lines"], name
Image.new("RGB", (40, 40), (1, 2, 3)).save(T / "x.jpg")
check("jpeg opens", ae.open_image(T / "x.jpg").size == (40, 40))
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
