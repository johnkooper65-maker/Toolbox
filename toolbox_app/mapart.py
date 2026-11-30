"""Map art engine: turn a picture into Minecraft map colours and into a build (structure / schematic).

How Minecraft maps work (Java Edition): every block has a "base colour" and a map shows each block's colour
multiplied by 180/255, 220/255 or 255/255 depending on whether the block is lower than, level with, or higher
than the block to its north. So:
  * flat map art      - every block at the same height: only the 220 shade ("normal") is possible.
  * staircase map art - blocks go up and down: all three shades are possible (about 3x the colours).
Nothing here needs more than Pillow; the files are written with a tiny built-in NBT writer."""
import gzip
import io
import struct
from collections import Counter

MAP_SIZE = 128
SHADES = (180, 220, 255)                    # darker (lower than north), normal (level), lighter (higher)
DATA_VERSION = 3465                         # Minecraft 1.20.1 - newer versions upgrade the file when they load it
SUPPORT_BLOCK = "stone"                     # goes under blocks that would fall (sand)

# base colour id, name, (r, g, b), block to build it with, extra block properties
# (colours from the game's MapColor table; water (12) is left out because it can't be built with a plain block)
BASE_COLORS = [
    (1, "Grass", (127, 178, 56), "grass_block", {}),
    (2, "Sand", (247, 233, 163), "sand", {}),
    (3, "White", (199, 199, 199), "white_wool", {}),
    (4, "Redstone", (255, 0, 0), "redstone_block", {}),
    (5, "Ice", (160, 160, 255), "packed_ice", {}),
    (6, "Iron", (167, 167, 167), "iron_block", {}),
    (7, "Leaves", (0, 124, 0), "oak_leaves", {"persistent": "true"}),
    (8, "Snow", (255, 255, 255), "snow_block", {}),
    (9, "Clay", (164, 168, 184), "clay", {}),
    (10, "Dirt", (151, 109, 77), "dirt", {}),
    (11, "Stone", (112, 112, 112), "stone", {}),
    (13, "Oak planks", (143, 119, 72), "oak_planks", {}),
    (14, "Quartz", (255, 252, 245), "quartz_block", {}),
    (15, "Orange", (216, 127, 51), "orange_wool", {}),
    (16, "Magenta", (178, 76, 216), "magenta_wool", {}),
    (17, "Light blue", (102, 153, 216), "light_blue_wool", {}),
    (18, "Yellow", (229, 229, 51), "yellow_wool", {}),
    (19, "Lime", (127, 204, 25), "lime_wool", {}),
    (20, "Pink", (242, 127, 165), "pink_wool", {}),
    (21, "Gray", (76, 76, 76), "gray_wool", {}),
    (22, "Light gray", (153, 153, 153), "light_gray_wool", {}),
    (23, "Cyan", (76, 127, 153), "cyan_wool", {}),
    (24, "Purple", (127, 63, 178), "purple_wool", {}),
    (25, "Blue", (51, 76, 178), "blue_wool", {}),
    (26, "Brown", (102, 76, 51), "brown_wool", {}),
    (27, "Green", (102, 127, 51), "green_wool", {}),
    (28, "Red", (153, 51, 51), "red_wool", {}),
    (29, "Black", (25, 25, 25), "black_wool", {}),
    (30, "Gold", (250, 238, 77), "gold_block", {}),
    (31, "Diamond", (92, 219, 213), "diamond_block", {}),
    (32, "Lapis", (74, 128, 255), "lapis_block", {}),
    (33, "Emerald", (0, 217, 58), "emerald_block", {}),
    (34, "Spruce planks", (129, 86, 49), "spruce_planks", {}),
    (35, "Netherrack", (112, 2, 0), "netherrack", {}),
    (36, "White terracotta", (209, 177, 161), "white_terracotta", {}),
    (37, "Orange terracotta", (159, 82, 36), "orange_terracotta", {}),
    (38, "Magenta terracotta", (149, 87, 108), "magenta_terracotta", {}),
    (39, "Light blue terracotta", (112, 108, 138), "light_blue_terracotta", {}),
    (40, "Yellow terracotta", (186, 133, 36), "yellow_terracotta", {}),
    (41, "Lime terracotta", (103, 117, 53), "lime_terracotta", {}),
    (42, "Pink terracotta", (160, 77, 78), "pink_terracotta", {}),
    (43, "Gray terracotta", (57, 41, 35), "gray_terracotta", {}),
    (44, "Light gray terracotta", (135, 107, 98), "light_gray_terracotta", {}),
    (45, "Cyan terracotta", (87, 92, 92), "cyan_terracotta", {}),
    (46, "Purple terracotta", (122, 73, 88), "purple_terracotta", {}),
    (47, "Blue terracotta", (76, 62, 92), "blue_terracotta", {}),
    (48, "Brown terracotta", (76, 50, 35), "brown_terracotta", {}),
    (49, "Green terracotta", (76, 82, 42), "green_terracotta", {}),
    (50, "Red terracotta", (142, 60, 46), "red_terracotta", {}),
    (51, "Black terracotta", (37, 22, 16), "black_terracotta", {}),
    (52, "Crimson nylium", (189, 48, 49), "crimson_nylium", {}),
    (53, "Crimson stem", (148, 63, 97), "crimson_stem", {}),
    (54, "Crimson hyphae", (92, 25, 29), "crimson_hyphae", {}),
    (55, "Warped nylium", (22, 126, 134), "warped_nylium", {}),
    (56, "Warped stem", (58, 142, 140), "warped_stem", {}),
    (57, "Warped hyphae", (86, 44, 62), "warped_hyphae", {}),
    (58, "Warped wart", (20, 180, 133), "warped_wart_block", {}),
    (59, "Deepslate", (100, 100, 100), "deepslate", {}),
    (60, "Raw iron", (216, 175, 147), "raw_iron_block", {}),
    (61, "Glow lichen", (127, 167, 150), "verdant_froglight", {}),
]
BY_ID = {c[0]: c for c in BASE_COLORS}
NEEDS_SUPPORT = {2}                                           # sand falls without something under it
ALL_IDS = [c[0] for c in BASE_COLORS]
# blocks that are rare or only found in the Nether / End: left out of the "survival" palette
RARE_IDS = {30, 31, 32, 33, 35, 52, 53, 54, 55, 56, 57, 58, 61}
PRESETS = {
    "All colours (creative)": ALL_IDS,
    "Survival-friendly (no rare / Nether blocks)": [i for i in ALL_IDS if i not in RARE_IDS],
}
DEFAULT_PRESET = "Survival-friendly (no rare / Nether blocks)"


def shade_rgb(rgb, shade):
    return tuple(min(255, c * shade // 255) for c in rgb)


def build_palette(ids, staircase):
    """[(base id, shade index 0..2, (r, g, b)), ...] for the chosen colours (flat = only the 220 shade)."""
    shades = (0, 1, 2) if staircase else (1,)
    out = []
    for i in ids:
        if i in BY_ID:
            for s in shades:
                out.append((i, s, shade_rgb(BY_ID[i][2], SHADES[s])))
    return out


# ------------------------------------------------------------------------------- converting a picture
def prepare_image(img, maps_w, maps_h, fit="stretch", background=(255, 255, 255),
                  brightness=1.0, contrast=1.0, saturation=1.0):
    """The picture resized to maps_w*128 x maps_h*128 (RGB) with the colour adjustments applied."""
    from PIL import Image, ImageEnhance, ImageOps
    resample = getattr(Image, "Resampling", Image).LANCZOS
    W, H = maps_w * MAP_SIZE, maps_h * MAP_SIZE
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        base = Image.new("RGBA", img.size, background + (255,))
        img = Image.alpha_composite(base, img)
    img = img.convert("RGB")
    if fit == "crop":
        img = ImageOps.fit(img, (W, H), resample)
    elif fit == "fit":
        img = ImageOps.pad(img, (W, H), resample, color=background)
    else:
        img = img.resize((W, H), resample)
    if brightness != 1.0:
        img = ImageEnhance.Brightness(img).enhance(brightness)
    if contrast != 1.0:
        img = ImageEnhance.Contrast(img).enhance(contrast)
    if saturation != 1.0:
        img = ImageEnhance.Color(img).enhance(saturation)
    return img


class MapArt:
    """The converted picture: for every pixel a (base colour id, shade index), plus the preview."""

    def __init__(self, width, height, palette, indices, staircase):
        self.width, self.height = width, height
        self.palette = palette                  # [(base id, shade, rgb)]
        self.indices = indices                  # bytes, one palette index per pixel (row by row)
        self.staircase = staircase
        self._heights = None

    # --- the picture as the map will show it
    def preview(self):
        from PIL import Image
        im = Image.new("RGB", (self.width, self.height))
        im.putdata([self.palette[i][2] for i in self.indices])
        return im

    def base(self, x, z):
        return self.palette[self.indices[z * self.width + x]][0]

    def shade(self, x, z):
        return self.palette[self.indices[z * self.width + x]][1]

    # --- heights (staircase): one continuous column per x, a reference block row north of the picture
    def heights(self):
        """heights[x][k]: k = 0 is the reference row north of the picture, k = z + 1 is picture row z.
        Every column starts at its lowest block at y = 0 (y = 1 when sand needs something under it)."""
        if self._heights is not None:
            return self._heights
        W, H = self.width, self.height
        cols = []
        lift = 1 if any(self.palette[i][0] in NEEDS_SUPPORT for i in set(self.indices)) else 0
        for x in range(W):
            ys = [0]
            if self.staircase:
                y = 0
                for z in range(H):
                    s = self.palette[self.indices[z * W + x]][1]
                    y += 1 if s == 2 else -1 if s == 0 else 0
                    ys.append(y)
                low = min(ys)
                ys = [v - low + lift for v in ys]
            else:
                ys = [lift] * (H + 1)
            cols.append(ys)
        self._heights = cols
        return cols

    def max_height(self):
        return max(max(c) for c in self.heights()) + 1

    # --- how many of each block
    def materials(self):
        """Counter {block name: count} (including support blocks and the reference row)."""
        count = Counter(self.palette[i][0] for i in self.indices)
        out = Counter()
        support = 0
        for base, n in count.items():
            out[BY_ID[base][3]] += n
            if base in NEEDS_SUPPORT:
                support += n
        out[SUPPORT_BLOCK] += support
        out[SUPPORT_BLOCK] += self.width                  # the reference row north of the picture
        return out


def convert(img, ids, staircase=False, dither=False, max_height=None):
    """Prepared RGB image -> MapArt using the chosen base colours.
    max_height (staircase only): no column may be taller than this; steps that would go past it are flattened."""
    from PIL import Image
    palette = build_palette(ids, staircase)
    if not palette:
        raise ValueError("Pick at least one colour.")
    flat = []
    for _, _, rgb in palette:
        flat.extend(rgb)
    flat.extend(list(palette[-1][2]) * (256 - len(palette)))      # unused slots repeat the last colour
    pimg = Image.new("P", (1, 1))
    pimg.putpalette(flat)
    method = getattr(Image, "Dither", Image)
    q = img.convert("RGB").quantize(palette=pimg, dither=method.FLOYDSTEINBERG if dither else method.NONE)
    raw = q.tobytes()
    # slots beyond the palette can't be picked (they equal the last colour); fold them onto the last entry
    last = len(palette) - 1
    indices = bytes(min(b, last) for b in raw) if len(palette) < 256 else raw
    if staircase and max_height:
        indices = _limit_height(indices, palette, q.width, q.height, max_height)
    return MapArt(q.width, q.height, palette, indices, staircase)


def _limit_height(indices, palette, W, H, max_height):
    """Keep every column within max_height blocks: a step up / down that would leave the allowed band becomes a
    level step (the same colour in its normal shade). Only the brightness of those few blocks changes."""
    lookup = {(b, s): i for i, (b, s, _) in enumerate(palette)}
    band = max(1, (int(max_height) - 2) // 2)             # y stays within -band..+band (+1 for sand support)
    out = bytearray(indices)
    for x in range(W):
        y = 0
        for z in range(H):
            pos = z * W + x
            base, shade, _ = palette[out[pos]]
            d = 1 if shade == 2 else -1 if shade == 0 else 0
            if d and abs(y + d) > band:
                out[pos] = lookup[(base, 1)]
                d = 0
            y += d
    return bytes(out)


# ------------------------------------------------------------------------------------------- NBT writer
def _s(text):
    b = text.encode("utf-8")
    return struct.pack(">H", len(b)) + b


def _tag(kind, value):
    """Payload bytes for a value of NBT type `kind`."""
    if kind == "byte":
        return struct.pack(">b", value)
    if kind == "int":
        return struct.pack(">i", value)
    if kind == "string":
        return _s(value)
    if kind == "bytearray":
        return struct.pack(">i", len(value)) + bytes(value)
    if kind == "intarray":
        return struct.pack(">i", len(value)) + b"".join(struct.pack(">i", v) for v in value)
    if kind == "compound":
        out = b""
        for name, (k, v) in value.items():
            out += bytes([_ID[k]]) + _s(name) + _tag(k, v)
        return out + b"\x00"
    if kind == "list":
        k, items = value                      # (element kind, [values])
        return bytes([_ID[k] if items else 0]) + struct.pack(">i", len(items)) + b"".join(_tag(k, v) for v in items)
    raise ValueError(kind)


_ID = {"byte": 1, "int": 3, "string": 8, "list": 9, "compound": 10, "bytearray": 7, "intarray": 11}


def nbt_bytes(root):
    """Gzipped NBT file for the compound `root` ({name: (kind, value)})."""
    raw = bytes([10]) + _s("") + _tag("compound", root)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as f:
        f.write(raw)
    return buf.getvalue()


def _props_of(name):
    for c in BASE_COLORS:
        if c[3] == name:
            return c[4]
    return {}


def _part_blocks(art, x0, x1, k0, k1):
    """[(x, y, z, block name)] for columns x0..x1-1 and height rows k0..k1-1 (k as in heights())."""
    heights = art.heights()
    W = art.width
    out = []
    for x in range(x0, x1):
        col = heights[x]
        for k in range(k0, k1):
            y = col[k]
            if k == 0:
                name = SUPPORT_BLOCK                         # the reference row (not part of the picture)
            else:
                base = art.palette[art.indices[(k - 1) * W + x]][0]
                name = BY_ID[base][3]
                if base in NEEDS_SUPPORT:
                    out.append((x - x0, y - 1, k - k0, SUPPORT_BLOCK))
            out.append((x - x0, y, k - k0, name))
    return out


def structure_nbt(art, x0, x1, k0, k1):
    """Vanilla structure (.nbt) bytes for one part of the build."""
    blocks = _part_blocks(art, x0, x1, k0, k1)
    names = []
    for _, _, _, n in blocks:
        if n not in names:
            names.append(n)
    index = {n: i for i, n in enumerate(names)}
    sy = max(b[1] for b in blocks) + 1
    palette = []
    for n in names:
        entry = {"Name": ("string", "minecraft:" + n)}
        props = _props_of(n)
        if props:
            entry["Properties"] = ("compound", {k: ("string", v) for k, v in props.items()})
        palette.append(entry)
    root = {
        "DataVersion": ("int", DATA_VERSION),
        "size": ("list", ("int", [x1 - x0, sy, k1 - k0])),
        "palette": ("list", ("compound", palette)),
        "blocks": ("list", ("compound", [
            {"pos": ("list", ("int", [x, y, z])), "state": ("int", index[n])} for x, y, z, n in blocks])),
        "entities": ("list", ("compound", [])),
    }
    return nbt_bytes(root)


def schematic_bytes(art, x0, x1, k0, k1):
    """Sponge schematic v2 (.schem, used by WorldEdit / FAWE / Litematica) bytes for one part."""
    blocks = _part_blocks(art, x0, x1, k0, k1)
    names = ["air"]
    for _, _, _, n in blocks:
        if n not in names:
            names.append(n)
    index = {n: i for i, n in enumerate(names)}
    width, length = x1 - x0, k1 - k0
    height = max(b[1] for b in blocks) + 1
    data = bytearray(width * height * length)                 # all air; ids stay below 128 so 1 byte each
    for x, y, z, n in blocks:
        data[x + z * width + y * width * length] = index[n]
    pal = {}
    for n, i in index.items():
        props = _props_of(n)
        key = "minecraft:" + n + ("[" + ",".join(f"{k}={v}" for k, v in props.items()) + "]" if props else "")
        pal[key] = ("int", i)
    root = {
        "Version": ("int", 2),
        "DataVersion": ("int", DATA_VERSION),
        "Width": ("int", width), "Height": ("int", height), "Length": ("int", length),
        "Offset": ("intarray", [0, 0, 0]),
        "PaletteMax": ("int", len(index)),
        "Palette": ("compound", pal),
        "BlockData": ("bytearray", data),
    }
    return nbt_bytes(root)


def parts(art, split):
    """[(label, x0, x1, k0, k1)] - the whole build, or one part per 128 x 128 map."""
    if not split:
        return [("", 0, art.width, 0, art.height + 1)]
    out = []
    for my in range(art.height // MAP_SIZE):
        for mx in range(art.width // MAP_SIZE):
            out.append((f"_map_{mx + 1}x{my + 1}", mx * MAP_SIZE, (mx + 1) * MAP_SIZE,
                        my * MAP_SIZE, (my + 1) * MAP_SIZE + 1))
    return out


def save_build(art, path_base, fmt="nbt", split=False):
    """Write the build file(s) next to path_base (no extension); returns the list of files written."""
    from pathlib import Path
    ext = ".nbt" if fmt == "nbt" else ".schem"
    written = []
    for label, x0, x1, k0, k1 in parts(art, split):
        data = structure_nbt(art, x0, x1, k0, k1) if fmt == "nbt" else schematic_bytes(art, x0, x1, k0, k1)
        p = Path(str(path_base) + label + ext)
        p.write_bytes(data)
        written.append(p)
    return written


# ------------------------------------------------------------------------------------------ materials
def stack_text(n):
    stacks, rest = divmod(n, 64)
    text = f"{n:,}"
    if stacks:
        text += f"  ({stacks} stack{'s' if stacks != 1 else ''}" + (f" + {rest})" if rest else ")")
    return text


def materials_text(art):
    mats = art.materials()
    nice = {c[3]: c[1] for c in BASE_COLORS}
    lines = [f"Map art: {art.width // MAP_SIZE} x {art.height // MAP_SIZE} maps "
             f"({art.width} x {art.height} blocks), {'staircase (3D)' if art.staircase else 'flat (2D)'}",
             f"Highest column: {art.max_height()} blocks tall",
             f"Total blocks: {sum(mats.values()):,}", "", "Materials:"]
    for name, n in sorted(mats.items(), key=lambda kv: -kv[1]):
        lines.append(f"  {name.replace('_', ' ').title():<28} {stack_text(n)}"
                     + (f"   [{nice[name]}]" if name in nice and nice[name].lower() != name.replace('_', ' ') else ""))
    lines += ["", "The extra row of stone along the north edge is only there so the first row of the picture "
                  "gets the right shade; it is not part of the picture."]
    return "\n".join(lines)
