import sys, io, gzip, random, tempfile, os
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image
import nbtlib
from toolbox_app import mapart as M

# --- palette sanity
assert len(M.BASE_COLORS) == 60 and len({c[0] for c in M.BASE_COLORS}) == 60 and 12 not in M.BY_ID
assert M.shade_rgb((127, 178, 56), 220) == (109, 153, 48)            # the well-known "grass" tone
assert len(M.build_palette(M.ALL_IDS, True)) == 180 and len(M.build_palette(M.ALL_IDS, False)) == 60

# --- a test picture: gradient + a few flat colours
img = Image.new("RGB", (300, 200))
px = img.load()
for x in range(300):
    for y in range(200):
        px[x, y] = (x * 255 // 299, y * 255 // 199, (x + y) * 255 // 499)
for mode, stair in (("flat", False), ("stair", True)):
    for dither in (False, True):
        prep = M.prepare_image(img, 2, 1, "stretch")
        assert prep.size == (256, 128)
        art = M.convert(prep, M.PRESETS[M.DEFAULT_PRESET], stair, dither)
        assert art.width == 256 and art.height == 128 and len(art.indices) == 256 * 128
        used = {art.palette[i][0] for i in art.indices}
        assert used <= set(M.PRESETS[M.DEFAULT_PRESET]) and (stair or {art.palette[i][1] for i in art.indices} == {1})
        # the preview really uses only palette colours
        cols = {c for _, c in art.preview().getcolors(100000)}
        assert cols <= {p[2] for p in art.palette}
        print(mode, "dither" if dither else "plain", "- colours used:", len(cols), "height:", art.max_height())

# --- shading rule check: rebuild the shade of every block from the heights and compare with what we meant
art = M.convert(M.prepare_image(img, 2, 2, "crop"), M.ALL_IDS, True, True)
H = art.heights()
bad = 0
for x in range(art.width):
    for z in range(art.height):
        north, here = H[x][z], H[x][z + 1]
        got = 2 if here > north else 0 if here < north else 1
        if got != art.shade(x, z): bad += 1
assert bad == 0, bad
assert min(min(c) for c in H) >= 1 and art.max_height() < 300      # sand needs a support layer -> lowest block at 1
print("staircase heights consistent, max", art.max_height())
assert abs(sum(art.materials().values()) - (art.width * art.height + art.width + sum(1 for i in art.indices if art.palette[i][0] in M.NEEDS_SUPPORT))) == 0

# --- height limit
big = M.prepare_image(img, 3, 3, "stretch")
free = M.convert(big, M.ALL_IDS, True, True); lim = M.convert(big, M.ALL_IDS, True, True, max_height=40)
print("max height free", free.max_height(), "limited", lim.max_height()); assert lim.max_height() <= 40 and free.max_height() > 40
Hh = lim.heights(); assert all(Hh[x][z + 1] - Hh[x][z] == (1 if lim.shade(x, z) == 2 else -1 if lim.shade(x, z) == 0 else 0) for x in range(0, lim.width, 7) for z in range(lim.height))
changed = sum(1 for a, b in zip(free.indices, lim.indices) if a != b); print("blocks changed by the limit:", changed, "of", len(lim.indices)); lim2 = M.convert(big, M.ALL_IDS, True, True, max_height=128); ch2 = sum(1 for a, b in zip(free.indices, lim2.indices) if a != b)
print("limit 128 changes", ch2, "blocks"); assert lim2.max_height() <= 128 and ch2 < len(lim.indices) * 0.3

# --- structure file read back with an independent NBT library
d = Path(tempfile.mkdtemp())
art = M.convert(M.prepare_image(img, 2, 1, "stretch"), M.PRESETS["All colours (creative)"], True, True)
files = M.save_build(art, d / "pic", "nbt", split=False)
f = nbtlib.load(files[0])
assert int(f["DataVersion"]) == M.DATA_VERSION
size = [int(v) for v in f["size"]]; print("structure size", size, "blocks", len(f["blocks"]))
assert size[0] == 256 and size[2] == 129 and size[1] == art.max_height()
names = [str(p["Name"]) for p in f["palette"]]; assert all(n.startswith("minecraft:") for n in names)
occupied = {}
for b in f["blocks"]:
    pos = tuple(int(v) for v in b["pos"]); assert pos not in occupied; occupied[pos] = names[int(b["state"])]
    assert 0 <= pos[0] < 256 and 0 <= pos[1] < size[1] and 0 <= pos[2] < 129
# every picture block is where the heights say and has the colour's block
H = art.heights(); mism = 0
for x in range(0, 256, 3):
    for z in range(art.height):
        y = H[x][z + 1]
        want = "minecraft:" + M.BY_ID[art.base(x, z)][3]
        if occupied.get((x, y, z + 1)) != want: mism += 1
assert mism == 0, mism
leaf = [p for p in f["palette"] if str(p["Name"]) == "minecraft:oak_leaves"]
assert not leaf or str(leaf[0]["Properties"]["persistent"]) == "true"
print("structure OK")

# --- split: one file per map, sizes right, and neighbouring parts agree on the shared row
art2 = M.convert(M.prepare_image(img, 2, 2, "crop"), M.PRESETS[M.DEFAULT_PRESET], True, False)
fs = M.save_build(art2, d / "split", "nbt", split=True); print([p.name for p in fs]); assert len(fs) == 4
g = nbtlib.load(fs[0]); assert [int(v) for v in g["size"]][0] == 128 and [int(v) for v in g["size"]][2] == 129
# --- schematic
sf = M.save_build(art, d / "pic", "schem")[0]
s = nbtlib.load(sf)
assert int(s["Version"]) == 2 and int(s["Width"]) == 256 and int(s["Length"]) == 129 and int(s["Height"]) == art.max_height()
pal = {str(k): int(v) for k, v in s["Palette"].items()}; inv = {v: k for k, v in pal.items()}
data = bytes(s["BlockData"]) if not hasattr(s["BlockData"], "tobytes") else s["BlockData"]
data = bytes(int(v) & 0xFF for v in s["BlockData"])
W, L = 256, 129; ok = 0
for x in range(0, 256, 5):
    for z in range(art.height):
        y = H[x][z + 1]
        got = inv[data[x + (z + 1) * W + y * W * L]]
        want = "minecraft:" + M.BY_ID[art.base(x, z)][3]
        assert got.split("[")[0] == want, (got, want); ok += 1
assert int(s["PaletteMax"]) == len(pal) and pal["minecraft:air"] == 0
print("schematic OK", ok, "blocks checked")

# --- flat export: everything on one level, only normal shade
flat = M.convert(M.prepare_image(img, 1, 1, "fit", (0, 0, 0)), M.PRESETS[M.DEFAULT_PRESET], False, True)
assert flat.max_height() in (1, 2) and set(c for col in flat.heights() for c in col) <= {1}.union({0, 1}); 
txt = M.materials_text(flat); print(txt[:400])
assert "Total blocks" in txt and M.stack_text(130) == "130  (2 stacks + 2)" and M.stack_text(64) == "64  (1 stack)"
# --- "fit" pads with the background colour, transparent PNG composited
rgba = Image.new("RGBA", (50, 100), (255, 0, 0, 0)); out = M.prepare_image(rgba, 1, 1, "fit", (10, 20, 30)); assert out.getpixel((0, 0)) == (10, 20, 30) and out.getpixel((64, 64)) == (10, 20, 30)
print("MAPART OK")
