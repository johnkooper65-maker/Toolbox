"""Cursor skins for inside the Toolbox (unlocked by a secret, then Settings > Appearance).

Every skin is a complete package: the normal pointer and a hover pointer (the same picture glowing), shown over anything that can be
pressed. They are drawn in cursor_art.py (no picture files shipped), saved as real Windows .cur files in DATA_DIR/cursor_skins and
handed to Tk (`cursor="@file.cur"`), so they are the real pointer: they follow the mouse with no lag. The default pointer is always one
pick away."""
import os
import struct
import tkinter as tk

from toolbox_app.core import DATA_DIR

SKIN_DIR = os.path.join(DATA_DIR, "cursor_skins3")
SIZE = 32
SETTING = "cursor_skin"                     # the chosen skin's id ("" = the normal pointer)
UNLOCK_SETTING = "secret_cursor"
HAND_NAMES = ("hand2", "hand1", "pointinghand")        # what the Toolbox's own widgets ask for over something that can be pressed

# id -> (name, drawn?, hotspot in the 32x32 picture: filled in below)
_NAMES = (("pixel", "Pixel arrow"), ("gold", "Golden arrow"), ("neon", "Neon arrow"), ("sword", "Sword"), ("pickaxe", "Pickaxe"),
          ("wand", "Magic wand"), ("saber", "Light sabre"), ("banana", "Banana"), ("carrot", "Carrot"), ("fish", "Fish"),
          ("plane", "Paper plane"), ("heart", "Heart"), ("star", "Star"), ("rocket", "Rocket"), ("donut", "Donut"), ("ghost", "Ghost"),
          ("crystal", "Crystal"), ("paw", "Cat paw"), ("hand", "Glove"), ("eye", "Eye"))
_PICTURES = (("outline", "Outline arrow"), ("buddy", "Blue buddy"))          # these two are pictures (cursor_skin_pics.py)
_CACHE = {}


def _hot32(hot128):
    return (max(0, min(SIZE - 1, int(round(hot128[0] / 4.0)))), max(0, min(SIZE - 1, int(round(hot128[1] / 4.0)))))


def _pic_hover(img, glow=(150, 210, 255)):
    from PIL import Image, ImageFilter
    big = img.resize((SIZE * 4, SIZE * 4), Image.NEAREST)
    halo = big.getchannel("A").filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(7))
    layer = Image.new("RGBA", big.size, tuple(glow) + (0,))
    layer.putalpha(halo.point(lambda v: min(255, int(v * 1.9))))
    out = Image.new("RGBA", big.size, (0, 0, 0, 0))
    out.alpha_composite(layer)
    out.alpha_composite(big)
    return out.resize((SIZE, SIZE), Image.LANCZOS)


def _art(sid):
    """(normal, hover, hotspot) of a skin as SIZE x SIZE pictures; cached. None for an unknown id."""
    if sid in _CACHE:
        return _CACHE[sid]
    out = None
    try:
        from PIL import Image
        from toolbox_app import cursor_art
        built = cursor_art.build(sid)
        if built is not None:
            n, h, hot = built
            out = (n.resize((SIZE, SIZE), Image.LANCZOS), h.resize((SIZE, SIZE), Image.LANCZOS), _hot32(hot))
        else:
            from toolbox_app.cursor_skin_pics import HOVER, PICS
            if sid in PICS:
                pic = picture(sid)
                hov = hover_picture(sid) or _pic_hover(pic)
                out = (pic, hov, tuple(PICS[sid][1]), tuple(HOVER[sid][1]) if sid in HOVER else tuple(PICS[sid][1]))
    except ImportError:
        out = None
    if out is not None:
        _CACHE[sid] = out
    return out


def _entry(sid, name, hot=(2, 2)):
    return (sid, name, None, hot)


REWARD_NAMES = (("ace", "Ace of spades"), ("joker", "Joker"), ("crown", "Golden crown"))    # the Daily challenge rewards (daily_engine.REWARD_SKINS)
SKINS = tuple(_entry(i, n) for i, n in _NAMES) + tuple(_entry(i, n) for i, n in _PICTURES) + tuple(_entry(i, n) for i, n in REWARD_NAMES)
HAMMER = ("hammer", "Hammer", None, (6, 17))                  # not one of the skins to pick: the hammer secret's pointer
IDS = tuple(s[0] for s in SKINS)
REWARD_IDS = tuple(i for i, _n in REWARD_NAMES)


def available(secret_found, reward_ids):
    """(ids, names) of the skins that can be picked: the ones the cursor secret opened (when found) and the Daily challenge rewards that were won."""
    out = [s for s in SKINS if (s[0] in REWARD_IDS and s[0] in reward_ids) or (s[0] not in REWARD_IDS and secret_found)]
    return [s[0] for s in out], [s[1] for s in out]


def skin(sid):
    if sid == HAMMER[0]:
        return HAMMER
    return next((s for s in SKINS if s[0] == sid), None)


def picture(sid):
    """A picture skin as a 32x32 RGBA image (None when sid is not one)."""
    import base64
    import io
    from PIL import Image
    from toolbox_app.cursor_skin_pics import PICS
    if sid not in PICS:
        return None
    return Image.open(io.BytesIO(base64.b64decode(PICS[sid][0]))).convert("RGBA")


def hover_picture(sid):
    """The hand-drawn hover pointer of a picture skin as a 32x32 RGBA image (None when it has none)."""
    import base64
    import io
    from PIL import Image
    from toolbox_app.cursor_skin_pics import HOVER
    if sid not in HOVER:
        return None
    return Image.open(io.BytesIO(base64.b64decode(HOVER[sid][0]))).convert("RGBA")


def hotspot(sid, hover=False):
    art = _art(sid)
    if not art:
        return (0, 0)
    return art[3] if hover and len(art) > 3 else art[2]


def render(sid, size=SIZE, hover=False):
    """The skin (or its hover version) as a PIL RGBA picture (size x size), or None for an unknown id."""
    from PIL import Image
    if skin(sid) is None:
        return None
    art = _art(sid)
    if art is None:
        return None
    pic = art[1] if hover else art[0]
    return pic if size == pic.width else pic.resize((size, size), Image.LANCZOS if sid not in ("outline", "buddy") else Image.NEAREST)


def cur_bytes(img, hotspot):
    """A Windows .cur file for a 32x32 RGBA picture: 32-bit pixels with alpha (bottom row first) and an empty AND mask."""
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    rows = []
    for y in range(h - 1, -1, -1):
        rows.append(b"".join(struct.pack("<BBBB", px[x, y][2], px[x, y][1], px[x, y][0], px[x, y][3]) for x in range(w)))
    xor = b"".join(rows)
    mask_row = ((w + 31) // 32) * 4
    mask = b"\x00" * (mask_row * h)
    header = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(xor) + len(mask), 0, 0, 0, 0)
    data = header + xor + mask
    hx, hy = max(0, min(w - 1, hotspot[0])), max(0, min(h - 1, hotspot[1]))
    entry = struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, hx, hy, len(data), 22)
    return struct.pack("<HHH", 0, 2, 1) + entry + data


def cur_path(sid, folder=None, hover=False):
    return os.path.join(folder or SKIN_DIR, f"{sid}{'_hover' if hover else ''}.cur")


def ensure_cur(sid, folder=None, hover=False):
    """The skin's .cur file (made when missing). Returns its path or None."""
    if skin(sid) is None:
        return None
    path = cur_path(sid, folder, hover)
    if not os.path.isfile(path):
        try:
            pic = render(sid, SIZE, hover)
            if pic is None:
                return None
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(cur_bytes(pic, hotspot(sid, hover)))
        except (OSError, ImportError):
            return None
    return path


def cursor_spec(sid, folder=None, hover=False):
    """What to give Tk as `cursor=` for a skin ('' = the normal pointer)."""
    path = ensure_cur(sid, folder, hover) if sid else None
    return "@" + path.replace("\\", "/") if path else ""


# ---- the hover pointer: every widget that asks for the "hand" gets the skin's hover version instead
_HOVER = [""]
_PATCHED = [False]


def hover_spec():
    return _HOVER[0]


def _install_patch():
    if _PATCHED[0]:
        return
    _PATCHED[0] = True
    original = tk.Misc._options

    def options(self, cnf, kw=None):
        res = original(self, cnf, kw)
        want = _HOVER[0]
        if want and "-cursor" in res:
            res = tuple(want if (i and res[i - 1] == "-cursor" and v in HAND_NAMES) else v for i, v in enumerate(res))
        return res
    tk.Misc._options = options


def _walk(w):
    yield w
    try:
        kids = w.winfo_children()
    except tk.TclError:
        return
    for k in kids:
        yield from _walk(k)


def apply(root, sid, folder=None):
    """Give the Toolbox window (and the windows opened from it) the skin, and every pressable widget its hover pointer.
    Returns True when Tk accepted it."""
    _install_patch()
    spec = cursor_spec(sid, folder)
    hover = cursor_spec(sid, folder, True) if spec else ""
    old = _HOVER[0]
    _HOVER[0] = hover
    ok = True
    for w in [root] + [c for c in root.winfo_children() if c.winfo_class() == "Toplevel"]:
        try:
            w.configure(cursor=spec)
        except Exception:                                    # noqa: BLE001 - Tk without Windows cursor files: the usual pointer stays
            ok = False
    try:
        for w in _walk(root):                                # widgets that are already there and show the hand
            try:
                now = str(w.cget("cursor"))
            except tk.TclError:
                continue
            if now in HAND_NAMES or (old and now == old):
                try:
                    w.configure(cursor=hover or "hand2")
                except tk.TclError:
                    pass
    except tk.TclError:
        pass
    if not ok:
        _HOVER[0] = ""
    return ok if spec else True
