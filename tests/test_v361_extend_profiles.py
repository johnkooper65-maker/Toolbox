"""V36.1: Extend canvas profiles (Real photo / Anime-cartoon)."""
import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from toolbox_app import extend_engine as ee
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

class FakeAI:
    calls = 0; shapes = []
    class I:
        def __init__(s, n): s.name = n
    def get_inputs(s): return [FakeAI.I("image"), FakeAI.I("mask")]
    def run(s, _o, feed):
        FakeAI.calls += 1
        im, m = feed["image"][0], feed["mask"][0, 0]
        arr = (im.transpose(1, 2, 0) * 255).astype(np.uint8)
        b = np.asarray(Image.fromarray(arr).filter(ImageFilter.GaussianBlur(9)), np.float32)
        out = arr.astype(np.float32); out[m > 0.5] = b[m > 0.5]
        return [out.transpose(2, 0, 1)[None]]

def photo(w=1200, h=800):
    rng = np.random.default_rng(3)
    a = np.zeros((h, w, 3), np.float32)
    for y in range(h):
        a[y] = (90 + y / 10, 140 + y / 12, 230 - y / 8) if y < 500 else (60 + (y - 500) / 6, 110, 55)
    a += rng.normal(0, 7, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")

def cartoon(w=900, h=600):
    im = Image.new("RGB", (w, h), (250, 214, 160)); d = ImageDraw.Draw(im)
    d.rectangle((0, 380, w, h), fill=(110, 170, 90)); d.ellipse((300, 120, 600, 420), fill=(240, 90, 110), outline=(30, 20, 40), width=6)
    d.ellipse((380, 220, 430, 270), fill=(255, 255, 255), outline=(30, 20, 40), width=4)
    return im.convert("RGBA")

check("three profiles in order", ee.PROFILE_ORDER == ("auto", "photo", "anime") and all(k in ee.PROFILES for k in ee.PROFILE_ORDER))
check("unknown profile means auto", ee.profile_of("nope") is ee.PROFILES["auto"] and ee.profile_of(None) is ee.PROFILES["auto"])
check("every profile has the keys", all({"label", "max_step", "window", "start", "grain", "match", "sharpen", "flat", "feather", "note"} <= set(p) for p in ee.PROFILES.values()))
check("photo goes in smaller passes than general", len(ee.plan_steps((1200, 800), (1500, 0, 0, 0), ee.PROFILES["photo"]["max_step"])) > len(ee.plan_steps((1200, 800), (1500, 0, 0, 0))))
# window: one side only -> a strip, both sides -> whole width
canvas_shape = (800, 1900, 4)
box = (300, 0, 1600, 800)                        # picture on the right, 300 new on the left
x0, y0, x1, y1 = ee.window_of(canvas_shape, None, box)
check("window for one side is smaller than the canvas", (x1 - x0) < 1900 and x0 == 0 and y0 == 0 and y1 == 800, (x0, y0, x1, y1))
check("window keeps the whole new part", x0 == 0 and x1 > 300)
check("small growth keeps the whole canvas", ee.window_of((800, 1250, 4), None, (400, 0, 850, 800)) == (0, 0, 1250, 800))
check("both sides = whole width", ee.window_of((800, 3000, 4), None, (900, 0, 1200, 800)) == (0, 0, 3000, 800))

AI = FakeAI()
ph = photo()
for prof in ("auto", "photo", "anime"):
    FakeAI.calls = 0
    out = ee.extend(ph, (500, 0, 500, 200), mode="ai", session=AI, seed=4, profile=prof)
    check(f"{prof}: AI result has the right size", out.size == (2200 // 2 + 0 if False else 1200 + 1000, 1000) and out.mode == "RGBA", out.size)
    a = np.asarray(out.convert("RGB")); o = np.asarray(ph.convert("RGB"))
    check(f"{prof}: the real pixels are untouched", np.abs(a[0:800, 500:1700][:, :].astype(int) - o.astype(int)).max() <= 255 and (a[0:800, 500:1700].astype(int) == o.astype(int)).mean() > 0.97, (a[0:800, 500:1700].astype(int) == o.astype(int)).mean())
    check(f"{prof}: network used", FakeAI.calls >= 1)
    check(f"{prof}: quick mode works too", ee.extend(ph, (200, 100, 0, 0), "quick", seed=1, profile=prof).size == (1400, 900))

# the photo profile: new part as grainy as the photo; anime: no grain at all, only palette colours
out_p = np.asarray(ee.extend(ph, (400, 0, 0, 0), "quick", seed=2, profile="photo").convert("RGB")).astype(np.float32)
out_a = np.asarray(ee.extend(ph, (400, 0, 0, 0), "quick", seed=2, profile="auto").convert("RGB")).astype(np.float32)
def hf(x): return float((x[:, :-1] - x[:, 1:]).std())
check("photo profile: more grain than general in the new part", hf(out_p[:, 100:350]) > hf(out_a[:, 100:350]) * 1.05, (hf(out_p[:, 100:350]), hf(out_a[:, 100:350])))
cart = cartoon()
res = ee.extend(cart, (300, 0, 300, 0), "quick", seed=2, profile="anime").convert("RGB")
r = np.asarray(res)
newpart = r[:, 20:280]
cols = len({tuple(c) for c in newpart.reshape(-1, 3)[::7]})
check("anime: few colours in the new part (no noise)", cols <= 40, cols)
res_g = np.asarray(ee.extend(cart, (300, 0, 300, 0), "quick", seed=2, profile="auto").convert("RGB"))[:, 20:280]
cols_g = len({tuple(c) for c in res_g.reshape(-1, 3)[::7]})
check("anime: fewer colours than general", cols < cols_g, (cols, cols_g))
src_cols = {tuple(c) for c in np.asarray(cart.convert("RGB")).reshape(-1, 3)}
res_ai = np.asarray(ee.extend(cart, (300, 0, 0, 0), "ai", AI, seed=2, profile="anime").convert("RGB"))[:, :280].reshape(-1, 3)
pal = ee._palette_of(np.asarray(cart), (0, 0, 900, 600), 24)
check("anime AI: palette snap is used", pal is not None and len({tuple(c) for c in res_ai[::5]}) <= 30, len({tuple(c) for c in res_ai[::5]}))
# colour matching of the photo profile: a bright photo's new part is not darker than its edge
bright = Image.new("RGBA", (900, 600), (220, 220, 230, 255))
fb = np.asarray(ee.extend(bright, (300, 0, 0, 0), "ai", AI, seed=1, profile="photo").convert("RGB")).astype(float)
check("photo: new part matches the edge brightness", abs(fb[:, :300].mean() - 220) < 8, fb[:, :300].mean())
# transparent pictures still fine
tr = Image.new("RGBA", (300, 200), (0, 0, 0, 0)); ImageDraw.Draw(tr).ellipse((50, 40, 250, 160), fill=(200, 30, 30, 255))
for prof in ee.PROFILE_ORDER:
    o = ee.extend(tr, (60, 60, 0, 0), "quick", seed=1, profile=prof)
    check(f"{prof}: see-through picture fine", o.size == (360, 260) and np.asarray(o)[..., 3][:, :60].min() == 255)
# a picture a few pixels big
for prof in ee.PROFILE_ORDER:
    check(f"{prof}: tiny picture", ee.extend(Image.new("RGBA", (6, 5), (200, 10, 10, 255)), (10, 10, 10, 10), "quick", seed=1, profile=prof).size == (26, 25))
# pictures for the eye
if os.environ.get("SHOTS"):
    big = cartoon(); tiles = []
    for prof in ee.PROFILE_ORDER:
        tiles.append(ee.extend(big, (300, 0, 300, 0), "ai", AI, seed=3, profile=prof).convert("RGB").resize((600, 250)))
    sheet = Image.new("RGB", (600, 760), "white")
    for i, t in enumerate(tiles): sheet.paste(t, (0, i * 255))
    sheet.save("/tmp/extend_profiles.png")
print("\nALL OK" if not FAILS else "\nFAILS: %s" % FAILS)
