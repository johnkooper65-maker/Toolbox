"""Paint engine: a picture made of layers with real transparency, drawing tools, selections, undo and file formats.

Pure Pillow (no numpy).  Every layer is an RGBA image the size of the picture.  Layer images are treated as
immutable once they sit in the undo history: a pixel edit first takes a private copy (see `PaintDocument.begin_edit`),
so undo only has to remember references, not copies of every layer.
"""
import io
import math
import os
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

MAX_PIXELS = 48_000_000          # refuse bigger pictures (a layer is 4 bytes per pixel)
MAX_UNDO = 60
UNDO_BYTES = 700 * 1024 * 1024   # the history may hold at most this much picture data
MAX_ZOOM, MIN_ZOOM = 32.0, 0.05

BLENDS = [("normal", "Normal"), ("multiply", "Multiply"), ("screen", "Screen"), ("overlay", "Overlay"),
          ("darken", "Darken"), ("lighten", "Lighten"), ("difference", "Difference")]
ORA_OPS = {"normal": "svg:src-over", "multiply": "svg:multiply", "screen": "svg:screen", "overlay": "svg:overlay",
           "darken": "svg:darken", "lighten": "svg:lighten", "difference": "svg:difference"}
ORA_BACK = {v: k for k, v in ORA_OPS.items()}
_BLEND_FUNCS = {"multiply": ImageChops.multiply, "screen": ImageChops.screen, "darken": ImageChops.darker,
                "lighten": ImageChops.lighter, "difference": ImageChops.difference,
                "overlay": getattr(ImageChops, "overlay", ImageChops.multiply)}

OPEN_TYPES = [("All pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff *.ico *.ora *.heic *.heif"),
              ("Layered picture (OpenRaster)", "*.ora"), ("PNG", "*.png"), ("JPEG", "*.jpg *.jpeg"),
              ("All files", "*.*")]
SAVE_TYPES = [("PNG (keeps transparency, flattens layers)", "*.png"),
              ("OpenRaster layered picture (keeps layers)", "*.ora"),
              ("JPEG", "*.jpg"), ("WebP", "*.webp"), ("BMP", "*.bmp"), ("GIF", "*.gif"), ("TIFF", "*.tif"),
              ("Icon", "*.ico")]


class PaintError(Exception):
    """Something the user should be told about in plain words."""


def _lut(factor):
    return [min(255, int(i * factor + 0.5)) for i in range(256)]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def hex_to_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(c):
    return "#%02x%02x%02x" % tuple(int(v) for v in c[:3])


# ---------------------------------------------------------------------------------------------- compositing
def blend_over(dst, src, opacity=1.0, mode="normal"):
    """Put `src` over `dst` (both RGBA, same size) with a layer opacity and blend mode."""
    sa = src.getchannel("A")
    if opacity < 1:
        sa = sa.point(_lut(opacity))
    if mode == "normal" or mode not in _BLEND_FUNCS:
        s = src.copy()
        s.putalpha(sa)
        return Image.alpha_composite(dst, s)
    drgb, srgb = dst.convert("RGB"), src.convert("RGB")
    blended = _BLEND_FUNCS[mode](drgb, srgb)
    mixed = Image.composite(blended, srgb, dst.getchannel("A"))     # over empty backdrop the layer keeps its colour
    s = mixed.convert("RGBA")
    s.putalpha(sa)
    return Image.alpha_composite(dst, s)


def _scale_alpha(img, factor):
    out = img.copy()
    out.putalpha(img.getchannel("A").point(_lut(factor)))
    return out


def _box_clip(box, size):
    l, t, r, b = box
    return (clamp(int(math.floor(l)), 0, size[0]), clamp(int(math.floor(t)), 0, size[1]),
            clamp(int(math.ceil(r)), 0, size[0]), clamp(int(math.ceil(b)), 0, size[1]))


def _box_union(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _tiled(tile, w, h, mode=None):
    out = Image.new(mode or tile.mode, (max(1, w), max(1, h)))
    row = Image.new(tile.mode, (max(1, w), tile.height))
    for x in range(0, w, tile.width):
        row.paste(tile, (x, 0))
    for y in range(0, h, tile.height):
        out.paste(row, (0, y))
    return out


_CHECKER = {}


def checkerboard(w, h, square=8, c1=(255, 255, 255), c2=(204, 204, 204)):
    """The grey/white squares shown behind transparent areas."""
    key = (w, h, square, c1, c2)
    img = _CHECKER.get(key)
    if img is None:
        tile = Image.new("RGB", (square * 2, square * 2), c1)
        d = ImageDraw.Draw(tile)
        d.rectangle([square, 0, square * 2 - 1, square - 1], fill=c2)
        d.rectangle([0, square, square - 1, square * 2 - 1], fill=c2)
        img = _tiled(tile, w, h)
        if len(_CHECKER) > 12:
            _CHECKER.clear()
        _CHECKER[key] = img
    return img


_ANTS_TILE = None


def _ants(w, h):
    global _ANTS_TILE
    if _ANTS_TILE is None:
        tile = Image.new("L", (8, 8))
        tile.putdata([255 if ((x + y) // 4) % 2 == 0 else 0 for y in range(8) for x in range(8)])
        _ANTS_TILE = tile
    return _tiled(_ANTS_TILE, w, h)


# ---------------------------------------------------------------------------------------------- the document
class Layer:
    __slots__ = ("name", "image", "visible", "opacity", "blend")

    def __init__(self, name, image, visible=True, opacity=1.0, blend="normal"):
        self.name, self.image, self.visible, self.opacity, self.blend = name, image, visible, opacity, blend

    def info(self):
        return (self.name, self.image, self.visible, self.opacity, self.blend)

    def thumb(self, size=40):
        im = self.image.copy()
        im.thumbnail((size, size), Image.BILINEAR)
        bg = checkerboard(im.width, im.height, 4)
        out = bg.copy()
        out.paste(im, (0, 0), im)
        return out


class _State:
    __slots__ = ("layers", "active", "size", "selection")

    def __init__(self, layers, active, size, selection):
        self.layers, self.active, self.size, self.selection = layers, active, size, selection

    def images(self):
        return [info[1] for info in self.layers] + ([self.selection] if self.selection is not None else [])


class PaintDocument:
    def __init__(self, width=800, height=600, background=None):
        width, height = int(width), int(height)
        if width < 1 or height < 1:
            raise PaintError("The picture needs to be at least 1 x 1 pixels.")
        if width * height > MAX_PIXELS:
            raise PaintError(f"That is too big ({width} x {height}). The limit is about {MAX_PIXELS // 1_000_000} million pixels.")
        self.size = (width, height)
        bg = tuple(background) if background is not None else (0, 0, 0, 0)
        if len(bg) == 3:
            bg += (255,)
        self.layers = [Layer("Background", Image.new("RGBA", self.size, bg))]
        self.active = 0
        self.selection = None            # an "L" mask the size of the picture, or None
        self.path = None
        self.title = None                # a name to show while there is no file (a frame of an animation ...)
        self.dirty = False
        self.undo_stack, self.redo_stack = [], []
        self._flat = None

    # ------------------------------------------------------------------ basics
    @property
    def width(self):
        return self.size[0]

    @property
    def height(self):
        return self.size[1]

    @property
    def layer(self):
        return self.layers[self.active]

    def name(self):
        return os.path.basename(self.path) if self.path else (self.title or "Untitled")

    @classmethod
    def from_image(cls, img, name="Background"):
        img = img.convert("RGBA")
        doc = cls(img.width, img.height)
        doc.layers = [Layer(name, img)]
        return doc

    # ------------------------------------------------------------------ history
    def snapshot(self):
        return _State(tuple(l.info() for l in self.layers), self.active, self.size, self.selection)

    def restore(self, st):
        self.layers = [Layer(*info) for info in st.layers]
        self.active = clamp(st.active, 0, len(self.layers) - 1)
        self.size = st.size
        self.selection = st.selection
        self._flat = None

    def push_undo(self):
        """Call BEFORE every change: remembers how the picture looks now."""
        self.undo_stack.append(self.snapshot())
        self.redo_stack.clear()
        self.dirty = True
        self._trim()

    def _trim(self):
        while len(self.undo_stack) > MAX_UNDO:
            self.undo_stack.pop(0)
        while len(self.undo_stack) > 1 and self._history_bytes() > UNDO_BYTES:
            self.undo_stack.pop(0)

    def _history_bytes(self):
        seen, total = set(), 0
        for st in self.undo_stack + self.redo_stack:
            for im in st.images():
                if id(im) not in seen:
                    seen.add(id(im))
                    total += im.width * im.height * (4 if im.mode == "RGBA" else 1)
        return total

    def cancel_edit(self):
        """Throw away the step that was just started (nothing changed after all) without leaving a redo step."""
        if self.undo_stack:
            self.restore(self.undo_stack.pop())

    def can_undo(self):
        return bool(self.undo_stack)

    def can_redo(self):
        return bool(self.redo_stack)

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append(self.snapshot())
        self.restore(self.undo_stack.pop())
        self.dirty = True
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append(self.snapshot())
        self.restore(self.redo_stack.pop())
        self.dirty = True
        return True

    def begin_edit(self):
        """Start a pixel edit on the active layer: history gets the old picture, the layer gets a private copy."""
        self.push_undo()
        self.layer.image = self.layer.image.copy()
        return self.layer

    # ------------------------------------------------------------------ rendering
    def _compose(self, box, skip=()):
        w, h = box[2] - box[0], box[3] - box[1]
        out = None
        for layer in self.layers:
            if not layer.visible or layer.name in skip:
                continue
            reg = layer.image.crop(box)
            if out is None:
                out = reg if (layer.opacity >= 1 and layer.blend == "normal") else blend_over(
                    Image.new("RGBA", (w, h), (0, 0, 0, 0)), reg, layer.opacity, layer.blend)
            else:
                out = blend_over(out, reg, layer.opacity, layer.blend)
        return out if out is not None else Image.new("RGBA", (w, h), (0, 0, 0, 0))

    def flat(self):
        """All visible layers merged (transparent where nothing is painted).  Don't modify the result."""
        if self._flat is None:
            self._flat = self._compose((0, 0) + self.size)
            if self._flat is self.layers[0].image:      # a single plain layer: never hand out the layer itself
                self._flat = self._flat.copy()
        return self._flat

    def touch(self, box=None):
        """Tell the document that pixels changed (box = region, None = everything)."""
        if box is None or self._flat is None:
            if box is None:
                self._flat = None
            return
        box = _box_clip(box, self.size)
        if box[2] <= box[0] or box[3] <= box[1]:
            return
        self._flat.paste(self._compose(box), box[:2])

    def render_region(self, box):
        box = _box_clip(box, self.size)
        return self.flat().crop(box)

    def merged_without(self, names):
        """All visible layers except the ones called `names`, merged (a new picture)."""
        return self._compose((0, 0) + self.size, skip=set(names))

    def merged_image(self, background=None):
        img = self.flat().copy()
        if background is not None:
            bg = Image.new("RGBA", self.size, tuple(background)[:3] + (255,))
            img = Image.alpha_composite(bg, img)
        return img

    # ------------------------------------------------------------------ layers
    def add_layer(self, name=None, image=None, index=None):
        self.push_undo()
        if image is None:
            image = Image.new("RGBA", self.size, (0, 0, 0, 0))
        name = name or self._free_name("Layer")
        at = len(self.layers) if index is None else clamp(index, 0, len(self.layers))
        self.layers.insert(at, Layer(name, image))
        self.active = at
        self._flat = None
        return self.layer

    def _free_name(self, base):
        names = {l.name for l in self.layers}
        n = 1
        while f"{base} {n}" in names:
            n += 1
        return f"{base} {n}"

    def duplicate_layer(self):
        self.push_undo()
        src = self.layer
        dup = Layer(src.name + " copy", src.image, src.visible, src.opacity, src.blend)      # shares the image: edits copy it
        self.layers.insert(self.active + 1, dup)
        self.active += 1
        self._flat = None
        return dup

    def delete_layer(self):
        if len(self.layers) < 2:
            raise PaintError("A picture needs at least one layer.")
        self.push_undo()
        del self.layers[self.active]
        self.active = clamp(self.active, 0, len(self.layers) - 1)
        self._flat = None

    def move_layer(self, delta):
        """Move the active layer up (+1) or down (-1) in the stack."""
        new = self.active + delta
        if not 0 <= new < len(self.layers):
            return False
        self.push_undo()
        self.layers[self.active], self.layers[new] = self.layers[new], self.layers[self.active]
        self.active = new
        self._flat = None
        return True

    def reorder_layer(self, src, dst):
        if src == dst or not (0 <= src < len(self.layers)) or not (0 <= dst < len(self.layers)):
            return False
        self.push_undo()
        self.layers.insert(dst, self.layers.pop(src))
        self.active = dst
        self._flat = None
        return True

    def merge_down(self):
        if self.active == 0:
            raise PaintError("There is no layer below this one to merge into.")
        self.push_undo()
        top, below = self.layers[self.active], self.layers[self.active - 1]
        merged = blend_over(below.image, top.image, top.opacity if top.visible else 0.0, top.blend)
        if below.opacity < 1 or below.blend != "normal" or not below.visible:
            pass                                   # the merged layer keeps the lower layer's settings
        self.layers[self.active - 1] = Layer(below.name, merged, below.visible, below.opacity, below.blend)
        del self.layers[self.active]
        self.active -= 1
        self._flat = None

    def flatten(self):
        if len(self.layers) == 1:
            return
        self.push_undo()
        merged = self.merged_image().copy()
        self.layers = [Layer("Background", merged)]
        self.active = 0
        self._flat = None

    def set_layer(self, index, **props):
        """Change name / visible / opacity / blend of a layer (one undo step)."""
        self.push_undo()
        layer = self.layers[index]
        for k, v in props.items():
            if k == "opacity":
                v = clamp(float(v), 0.0, 1.0)
            if k not in ("name", "visible", "opacity", "blend"):
                raise KeyError(k)
            setattr(layer, k, v)
        self._flat = None

    def clear_layer(self):
        self.begin_edit()
        self.layer.image = Image.new("RGBA", self.size, (0, 0, 0, 0))
        self._flat = None

    # ------------------------------------------------------------------ selection
    def set_selection(self, mask, mode="replace"):
        """mode: replace | add | subtract | intersect.  mask None clears (replace only)."""
        self.push_undo()
        if mask is None or mode == "replace" or self.selection is None:
            if mask is not None and mode == "subtract" and self.selection is None:
                mask = None
            self.selection = mask
        elif mode == "add":
            self.selection = ImageChops.lighter(self.selection, mask)
        elif mode == "subtract":
            self.selection = ImageChops.subtract(self.selection, mask)
        elif mode == "intersect":
            self.selection = ImageChops.darker(self.selection, mask)
        if self.selection is not None and self.selection.getbbox() is None:
            self.selection = None

    def select_all(self):
        self.set_selection(Image.new("L", self.size, 255))

    def deselect(self):
        if self.selection is not None:
            self.set_selection(None)

    def invert_selection(self):
        if self.selection is None:
            self.select_all()
        else:
            self.push_undo()
            self.selection = ImageChops.invert(self.selection)
            if self.selection.getbbox() is None:
                self.selection = None

    def selection_box(self):
        return self.selection.getbbox() if self.selection is not None else None

    def shape_mask(self, kind, box, points=None):
        """An "L" mask for a rectangle / ellipse / polygon selection (anti-aliased)."""
        W, H = self.size
        ss = 4 if W * H * 16 <= 48_000_000 else (2 if W * H * 4 <= 48_000_000 else 1)
        mask = Image.new("L", (W * ss, H * ss), 0)
        d = ImageDraw.Draw(mask)
        if kind == "rect":
            d.rectangle([round(box[0] * ss), round(box[1] * ss), round(box[2] * ss) - 1, round(box[3] * ss) - 1], fill=255)
        elif kind == "ellipse":
            d.ellipse([box[0] * ss, box[1] * ss, box[2] * ss - 1, box[3] * ss - 1], fill=255)
        elif kind == "polygon":
            pts = [(x * ss, y * ss) for x, y in points]
            if len(pts) >= 3:
                d.polygon(pts, fill=255)
        if ss > 1:
            mask = mask.resize((W, H), Image.BOX)
        return mask

    def wand_mask(self, x, y, tolerance=32, sample_all=False, contiguous=True):
        src = self.flat() if sample_all else self.layer.image
        return region_mask(src, int(x), int(y), tolerance, contiguous)

    # ------------------------------------------------------------------ whole-picture changes
    def _all_layers(self, fn, new_size=None):
        self.push_undo()
        for layer in self.layers:
            layer.image = fn(layer.image)
        if self.selection is not None:
            self.selection = fn(self.selection)
        if new_size is not None:
            self.size = new_size
        self._flat = None

    def flip(self, horizontal=True, whole=True):
        op = ImageOps.mirror if horizontal else ImageOps.flip
        if whole:
            self._all_layers(op)
        else:
            self.begin_edit()
            self.layer.image = op(self.layer.image)
            self._flat = None

    def rotate90(self, clockwise=True):
        method = Image.Transpose.ROTATE_270 if clockwise else Image.Transpose.ROTATE_90
        self._all_layers(lambda im: im.transpose(method), (self.height, self.width))

    def rotate180(self, whole=True):
        if whole:
            self._all_layers(lambda im: im.transpose(Image.Transpose.ROTATE_180))
        else:
            self.begin_edit()
            self.layer.image = self.layer.image.transpose(Image.Transpose.ROTATE_180)
            self._flat = None

    def resize_image(self, width, height, resample=Image.LANCZOS):
        width, height = int(width), int(height)
        if width < 1 or height < 1 or width * height > MAX_PIXELS:
            raise PaintError("That size is not possible.")
        self._all_layers(lambda im: im.resize((width, height), resample if im.mode == "RGBA" else Image.BILINEAR), (width, height))

    def resize_canvas(self, width, height, anchor="tl"):
        """Change the size of the picture without scaling; anchor is two letters like tl, tc, tr, cl, c, cr, bl, bc, br."""
        width, height = int(width), int(height)
        if width < 1 or height < 1 or width * height > MAX_PIXELS:
            raise PaintError("That size is not possible.")
        ax = {"l": 0.0, "c": 0.5, "r": 1.0}[anchor[-1] if anchor != "c" else "c"]
        ay = {"t": 0.0, "c": 0.5, "b": 1.0}[anchor[0] if anchor != "c" else "c"]
        dx, dy = round((width - self.width) * ax), round((height - self.height) * ay)

        def fn(im):
            out = Image.new(im.mode, (width, height), 0)
            out.paste(im, (dx, dy))
            return out
        self._all_layers(fn, (width, height))

    def crop(self, box):
        box = _box_clip(box, self.size)
        if box[2] - box[0] < 1 or box[3] - box[1] < 1:
            raise PaintError("There is nothing to crop to.")
        self._all_layers(lambda im: im.crop(box), (box[2] - box[0], box[3] - box[1]))

    def crop_to_selection(self):
        box = self.selection_box()
        if box is None:
            raise PaintError("Select an area first.")
        self.crop(box)
        self.selection = None

    def transform_layer(self, angle=0.0, scale=1.0, dx=0, dy=0):
        """Rotate / scale the active layer about the centre of the picture and move it."""
        self.begin_edit()
        im = self.layer.image
        W, H = self.size
        if scale != 1.0:
            nw, nh = max(1, round(W * scale)), max(1, round(H * scale))
            scaled = im.resize((nw, nh), Image.BICUBIC)
            canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            canvas.paste(scaled, ((W - nw) // 2, (H - nh) // 2))
            im = canvas
        if angle:
            im = im.rotate(-angle, resample=Image.BICUBIC, expand=False)
        if dx or dy:
            canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            canvas.paste(im, (int(dx), int(dy)))
            im = canvas
        self.layer.image = im
        self._flat = None

    # ------------------------------------------------------------------ clipboard-style operations
    def copy_pixels(self, merged=False):
        """The selected pixels (or the whole picture) as an RGBA image + the position it came from."""
        src = self.flat() if merged else self.layer.image
        box = self.selection_box() or (0, 0) + self.size
        img = src.crop(box)
        if self.selection is not None:
            a = ImageChops.multiply(img.getchannel("A"), self.selection.crop(box))
            img.putalpha(a)
        return img, (box[0], box[1])

    def clear_pixels(self):
        """Delete the selected pixels of the active layer (everything if nothing is selected): they become transparent."""
        box = self.selection_box() or (0, 0) + self.size
        layer = self.begin_edit()
        reg = layer.image.crop(box)
        if self.selection is None:
            layer.image = Image.new("RGBA", self.size, (0, 0, 0, 0))
        else:
            inv = ImageChops.invert(self.selection.crop(box))
            reg.putalpha(ImageChops.multiply(reg.getchannel("A"), inv))
            layer.image.paste(reg, box[:2])
        self._flat = None

    def paste_image(self, img, pos=None, as_layer=True):
        """Put a picture on a new layer (at `pos`, default top-left) and select it so it can be moved."""
        img = img.convert("RGBA")
        if pos is None:
            pos = (0, 0)
        self.push_undo()
        layer_img = Image.new("RGBA", self.size, (0, 0, 0, 0))
        layer_img.paste(img, (int(pos[0]), int(pos[1])))
        self.layers.insert(self.active + 1, Layer(self._free_name("Pasted"), layer_img))
        self.active += 1
        box = (int(pos[0]), int(pos[1]), int(pos[0]) + img.width, int(pos[1]) + img.height)
        box = _box_clip(box, self.size)
        if box[2] > box[0] and box[3] > box[1]:
            self.selection = self.shape_mask("rect", box)
        self._flat = None

    def stamp(self, img, pos):
        """Paint a picture (e.g. text) onto the active layer at `pos`; it respects the selection."""
        img = img.convert("RGBA")
        layer = self.begin_edit()
        tmp = Image.new("RGBA", self.size, (0, 0, 0, 0))
        tmp.paste(img, (int(pos[0]), int(pos[1])))
        if self.selection is not None:
            tmp.putalpha(ImageChops.multiply(tmp.getchannel("A"), self.selection))
        layer.image = Image.alpha_composite(layer.image, tmp)
        self._flat = None

    def layer_from_picture(self, img, pos, name=None):
        """Put a picture on its own new layer above the active one (not selected)."""
        img = img.convert("RGBA")
        self.push_undo()
        canvas = Image.new("RGBA", self.size, (0, 0, 0, 0))
        canvas.paste(img, (int(pos[0]), int(pos[1])))
        at = self.active + 1
        self.layers.insert(at, Layer(name or self._free_name("Layer"), canvas))
        self.active = at
        self._flat = None

    def pick_color(self, x, y, merged=True):
        x, y = int(x), int(y)
        if not (0 <= x < self.width and 0 <= y < self.height):
            return None
        src = self.flat() if merged else self.layer.image
        return src.getpixel((x, y))

    # ------------------------------------------------------------------ colour adjustments of the active layer
    def adjust(self, kind, amount=0.0):
        """invert | grayscale | sepia | brightness | contrast | opacity-less colour effects, inside the selection."""
        layer = self.begin_edit()
        box = self.selection_box() or (0, 0) + self.size
        reg = layer.image.crop(box)
        a = reg.getchannel("A")
        rgb = reg.convert("RGB")
        if kind == "invert":
            out = ImageOps.invert(rgb)
        elif kind == "grayscale":
            out = ImageOps.grayscale(rgb).convert("RGB")
        elif kind == "sepia":
            g = ImageOps.grayscale(rgb)
            out = ImageOps.colorize(g, (30, 15, 0), (255, 235, 200))
        elif kind == "brightness":
            from PIL import ImageEnhance
            out = ImageEnhance.Brightness(rgb).enhance(max(0.0, 1 + float(amount) / 100))
        elif kind == "contrast":
            from PIL import ImageEnhance
            out = ImageEnhance.Contrast(rgb).enhance(max(0.0, 1 + float(amount) / 100))
        elif kind == "saturation":
            from PIL import ImageEnhance
            out = ImageEnhance.Color(rgb).enhance(max(0.0, 1 + float(amount) / 100))
        else:
            raise KeyError(kind)
        res = out.convert("RGBA")
        res.putalpha(a)
        if self.selection is not None:
            res = Image.composite(res, reg, self.selection.crop(box))
        layer.image.paste(res, box[:2])
        self.touch(box)

    # ------------------------------------------------------------------ drawing helpers for the user interface
    def bucket_fill(self, x, y, color, tolerance=32, sample_all=False, contiguous=True, grow=0):
        x, y = int(x), int(y)
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False
        src = self.flat() if sample_all else self.layer.image
        mask = region_mask(src, x, y, tolerance, contiguous)
        if self.selection is not None:
            mask = ImageChops.multiply(mask, self.selection)
        if grow > 0:
            mask = mask.filter(ImageFilter.MaxFilter(int(grow) * 2 + 1))
            if self.selection is not None:
                mask = ImageChops.multiply(mask, self.selection)
        box = mask.getbbox()
        if box is None:
            return False
        layer = self.begin_edit()
        col = tuple(color) if len(color) == 4 else tuple(color) + (255,)
        reg = layer.image.crop(box)
        fill = Image.new("RGBA", reg.size, col)
        layer.image.paste(Image.composite(fill, reg, mask.crop(box)), box[:2])
        self.touch(box)
        return True


# ---------------------------------------------------------------------------------------------- flood fill
def _similarity_mask(img, x, y, tolerance):
    """"L" image: 255 where a pixel's colour is within `tolerance` (0-255 scale) of the pixel at (x, y)."""
    a = img.getchannel("A")
    bands = [ImageChops.multiply(img.getchannel(i), a) for i in range(3)] + [a]       # premultiplied: transparent = black
    seed = [b.getpixel((x, y)) for b in bands]
    total = None
    for b, s in zip(bands, seed):
        diff = ImageChops.difference(b, Image.new("L", b.size, s))
        total = diff if total is None else ImageChops.add(total, diff)
    limit = int(clamp(tolerance, 0, 255))
    return total.point([255 if v <= limit else 0 for v in range(256)])


def flood_region(similar, x, y):
    """The 4-connected area of 255s in `similar` that contains (x, y), as an "L" mask (fast run-based scan-line fill)."""
    w, h = similar.size
    data = bytearray(similar.tobytes())
    out = bytearray(w * h)
    if not (0 <= x < w and 0 <= y < h) or data[y * w + x] == 0:
        return Image.frombytes("L", (w, h), bytes(out))
    stack = [(y, x)]
    pattern = re.compile(b"\xff+")
    while stack:
        y0, x0 = stack.pop()
        row = y0 * w
        if data[row + x0] == 0:
            continue
        left = data.rfind(b"\x00", row, row + x0)
        left = 0 if left < 0 else left - row + 1
        right = data.find(b"\x00", row + x0, row + w)
        right = w if right < 0 else right - row
        n = right - left
        out[row + left:row + right] = b"\xff" * n
        data[row + left:row + right] = bytes(n)
        for ny in (y0 - 1, y0 + 1):
            if 0 <= ny < h:
                base = ny * w
                seg = bytes(data[base + left:base + right])
                for m in pattern.finditer(seg):
                    stack.append((ny, left + m.start()))
    return Image.frombytes("L", (w, h), bytes(out))


def region_mask(img, x, y, tolerance=32, contiguous=True):
    sim = _similarity_mask(img, x, y, tolerance)
    return flood_region(sim, x, y) if contiguous else sim


# ---------------------------------------------------------------------------------------------- strokes
class Stroke:
    """One brush / pencil / eraser stroke on the active layer.  Create it when the mouse goes down, call `move` for
    every mouse movement, and that's all: the picture is updated live and the undo step is already recorded."""

    def __init__(self, doc, color=(0, 0, 0, 255), size=8, erase=False, hardness=1.0, antialias=True, pixel=False):
        self.doc = doc
        self.erase = erase
        self.size = max(1.0, float(size))
        self.hardness = clamp(float(hardness), 0.0, 1.0)
        self.aa = antialias and not pixel
        self.pixel = pixel
        c = tuple(color)
        self.alpha = c[3] if len(c) == 4 else 255
        self.rgb = tuple(c[:3])
        layer = doc.begin_edit()
        self.layer = layer
        self.base = doc.undo_stack[-1].layers[doc.active][1]          # how the layer looked before this stroke
        self.work = layer.image
        self.mask = Image.new("L", doc.size, 0)
        self.clip = doc.selection
        self.last = None
        self.box = None

    def move(self, x, y):
        """Add the next mouse position (picture coordinates, floats ok).  Returns the changed box."""
        p = (float(x), float(y))
        if self.last is None:
            box = self._segment(p, p)
        else:
            box = self._chunks(self.last, p)
        self.last = p
        self.box = _box_union(self.box, box)
        return box

    def _chunks(self, a, b):
        dist = math.hypot(b[0] - a[0], b[1] - a[1])
        step = max(24.0, self.size)
        n = max(1, int(math.ceil(dist / step)))
        box = None
        prev = a
        for i in range(1, n + 1):
            cur = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            box = _box_union(box, self._segment(prev, cur))
            prev = cur
        return box

    def _segment(self, a, b):
        r = self.size / 2.0
        blur = 0.0 if (self.hardness >= 0.999 or self.pixel) else (1 - self.hardness) * r
        pad = int(math.ceil(r + blur * 3 + 2))
        W, H = self.doc.size
        box = _box_clip((min(a[0], b[0]) - pad, min(a[1], b[1]) - pad, max(a[0], b[0]) + pad, max(a[1], b[1]) + pad), (W, H))
        if box[2] <= box[0] or box[3] <= box[1]:
            return None
        w, h = box[2] - box[0], box[3] - box[1]
        ss = 4 if self.aa else 1
        reg = Image.new("L", (w * ss, h * ss), 0)
        d = ImageDraw.Draw(reg)
        if self.pixel:
            pa = (int(math.floor(a[0])) - box[0], int(math.floor(a[1])) - box[1])
            pb = (int(math.floor(b[0])) - box[0], int(math.floor(b[1])) - box[1])
            n = max(1, int(self.size))
            off = (n - 1) / 2.0
            d.line([pa, pb], fill=255, width=n)
            for p in (pa, pb):                   # a size x size square at each end keeps even sizes crisp
                d.rectangle([p[0] - int(off), p[1] - int(off), p[0] - int(off) + n - 1, p[1] - int(off) + n - 1], fill=255)
        else:
            pa = ((a[0] - box[0] + 0.0) * ss, (a[1] - box[1] + 0.0) * ss)
            pb = ((b[0] - box[0] + 0.0) * ss, (b[1] - box[1] + 0.0) * ss)
            rr = r * ss
            d.line([pa, pb], fill=255, width=max(1, int(round(self.size * ss))))
            for p in (pa, pb):
                d.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr], fill=255)
        if ss > 1:
            reg = reg.resize((w, h), Image.BOX)
        if blur > 0:
            reg = reg.filter(ImageFilter.GaussianBlur(blur))
        self.mask.paste(ImageChops.lighter(self.mask.crop(box), reg), box[:2])
        self._apply(box)
        self.doc.touch(box)
        return box

    def _apply(self, box):
        m = self.mask.crop(box)
        if self.clip is not None:
            m = ImageChops.multiply(m, self.clip.crop(box))
        base = self.base.crop(box)
        if self.erase:
            if self.alpha < 255:
                m = m.point(_lut(self.alpha / 255.0))
            base.putalpha(ImageChops.multiply(base.getchannel("A"), ImageChops.invert(m)))
            out = base
        else:
            if self.alpha < 255:
                m = m.point(_lut(self.alpha / 255.0))
            col = Image.new("RGBA", m.size, self.rgb + (255,))
            col.putalpha(m)
            out = Image.alpha_composite(base, col)
        self.work.paste(out, box[:2])


class ShapeOp:
    """A line / rectangle / ellipse / rounded rectangle being dragged out.  `update` redraws it live."""

    def __init__(self, doc, kind, outline=(0, 0, 0, 255), fill=None, width=3, antialias=True):
        self.doc = doc
        self.kind = kind
        self.outline = tuple(outline) if outline is not None else None
        self.fill = tuple(fill) if fill is not None else None
        self.width = max(1, int(width))
        self.aa = antialias
        layer = doc.begin_edit()
        self.base = doc.undo_stack[-1].layers[doc.active][1]
        self.work = layer.image
        self.clip = doc.selection
        self.prev = None
        self.p0 = self.p1 = None

    def update(self, p0, p1, constrain=False):
        x0, y0 = p0
        x1, y1 = p1
        if constrain:
            if self.kind == "line":
                ang = round(math.atan2(y1 - y0, x1 - x0) / (math.pi / 4)) * (math.pi / 4)
                dist = math.hypot(x1 - x0, y1 - y0)
                x1, y1 = x0 + dist * math.cos(ang), y0 + dist * math.sin(ang)
            else:
                s = max(abs(x1 - x0), abs(y1 - y0))
                x1 = x0 + math.copysign(s, x1 - x0 or 1)
                y1 = y0 + math.copysign(s, y1 - y0 or 1)
        self.p0, self.p1 = (x0, y0), (x1, y1)
        pad = self.width + 3
        box = _box_clip((min(x0, x1) - pad, min(y0, y1) - pad, max(x0, x1) + pad + 1, max(y0, y1) + pad + 1), self.doc.size)
        old = self.prev
        self.prev = box
        dirty = _box_union(old, box)
        if dirty is not None and dirty[2] > dirty[0] and dirty[3] > dirty[1]:
            self.work.paste(self.base.crop(dirty), dirty[:2])           # take the previous preview away
        if box[2] <= box[0] or box[3] <= box[1]:
            self.doc.touch(dirty)
            return dirty
        self._render(box)
        self.doc.touch(dirty)
        return dirty

    def _render(self, box):
        w, h = box[2] - box[0], box[3] - box[1]
        area = w * h
        ss = 4 if (self.aa and area < 700_000) else (2 if (self.aa and area < 3_000_000) else 1)
        x0, y0 = (self.p0[0] - box[0]) * ss, (self.p0[1] - box[1]) * ss
        x1, y1 = (self.p1[0] - box[0]) * ss, (self.p1[1] - box[1]) * ss
        lx, rx, ty, by = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        W = max(1, self.width * ss)
        fill_m = Image.new("L", (w * ss, h * ss), 0)
        line_m = Image.new("L", (w * ss, h * ss), 0)
        df, dl = ImageDraw.Draw(fill_m), ImageDraw.Draw(line_m)
        if self.kind == "line":
            dl.line([(x0, y0), (x1, y1)], fill=255, width=W)
            r = W / 2.0
            for px, py in ((x0, y0), (x1, y1)):
                dl.ellipse([px - r, py - r, px + r, py + r], fill=255)
        else:
            rect = [lx, ty, max(lx, rx - ss + 1 if ss > 1 else rx), max(ty, by - ss + 1 if ss > 1 else by)]
            radius = min(rect[2] - rect[0], rect[3] - rect[1]) * 0.18
            if self.fill is not None:
                self._shape(df, rect, radius, fill=255)
            if self.outline is not None:
                self._shape(dl, rect, radius, outline=255, width=W)
        if ss > 1:
            fill_m = fill_m.resize((w, h), Image.BOX)
            line_m = line_m.resize((w, h), Image.BOX)
        out = self.base.crop(box)
        if self.fill is not None and self.kind != "line":
            out = self._paint(out, fill_m, self.fill, box)
        if self.outline is not None:
            out = self._paint(out, line_m, self.outline, box)
        self.work.paste(out, box[:2])

    def _shape(self, d, rect, radius, **kw):
        if self.kind == "ellipse":
            d.ellipse(rect, **kw)
        elif self.kind == "rounded":
            d.rounded_rectangle(rect, radius=radius, **kw)
        else:
            d.rectangle(rect, **kw)

    def _paint(self, base, mask, color, box):
        if self.clip is not None:
            mask = ImageChops.multiply(mask, self.clip.crop(box))
        alpha = color[3] if len(color) == 4 else 255
        if alpha < 255:
            mask = mask.point(_lut(alpha / 255.0))
        col = Image.new("RGBA", mask.size, tuple(color[:3]) + (255,))
        col.putalpha(mask)
        return Image.alpha_composite(base, col)


class MoveOp:
    """Drag the selected pixels (or the whole layer when nothing is selected)."""

    def __init__(self, doc):
        self.doc = doc
        doc.push_undo()
        layer = doc.layer
        self.layer = layer
        base = layer.image
        sel = doc.selection
        self.sel0 = sel
        self.moved_nothing = True
        if sel is None:
            self.floating, self.origin, self.remaining = base, (0, 0), None
        else:
            box = sel.getbbox()
            if box is None:
                self.floating, self.origin, self.remaining = None, (0, 0), base
            else:
                fl = base.crop(box)
                fl.putalpha(ImageChops.multiply(fl.getchannel("A"), sel.crop(box)))
                rem = base.copy()
                rem.putalpha(ImageChops.multiply(base.getchannel("A"), ImageChops.invert(sel)))
                self.floating, self.origin, self.remaining = fl, (box[0], box[1]), rem
        self.offset = (0, 0)

    def move_to(self, dx, dy):
        dx, dy = int(round(dx)), int(round(dy))
        self.offset = (dx, dy)
        self.moved_nothing = False
        W, H = self.doc.size
        if self.floating is None:
            return
        tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        tmp.paste(self.floating, (self.origin[0] + dx, self.origin[1] + dy))
        out = tmp if self.remaining is None else Image.alpha_composite(self.remaining, tmp)
        self.layer.image = out
        if self.sel0 is not None:
            m = Image.new("L", (W, H), 0)
            sb = self.sel0.getbbox()
            m.paste(self.sel0.crop(sb), (sb[0] + dx, sb[1] + dy))
            self.doc.selection = m
        self.doc.touch(None)


# ---------------------------------------------------------------------------------------------- text
_FONT_FILES = {
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "Courier New": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "Verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "Georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
    "Comic Sans MS": ("comic.ttf", "comicbd.ttf", "comici.ttf", "comicz.ttf"),
    "Consolas": ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"),
    "Impact": ("impact.ttf", "impact.ttf", "impact.ttf", "impact.ttf"),
    "DejaVu Sans": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf"),
}


def _font_dirs():
    dirs = []
    win = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if win:
        dirs.append(os.path.join(win, "Fonts"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
    dirs += ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/Library/Fonts", "/System/Library/Fonts/Supplemental"]
    return [d for d in dirs if os.path.isdir(d)]


def font_choices():
    """Names of the fonts that can be used on this computer."""
    dirs = _font_dirs()
    found = [name for name, files in _FONT_FILES.items() if any(os.path.exists(os.path.join(d, files[0])) for d in dirs)]
    return found or ["Default"]


def load_font(family, size, bold=False, italic=False):
    files = _FONT_FILES.get(family) or ()
    idx = (1 if bold else 0) + (2 if italic else 0)
    order = {0: 0, 1: 1, 2: 2, 3: 3}[idx]
    for d in _font_dirs():
        for name in ([files[order]] if files else []) + ([files[0]] if files else []):
            path = os.path.join(d, name)
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, int(size))
                except OSError:
                    pass
    try:
        return ImageFont.load_default(int(size))
    except TypeError:
        return ImageFont.load_default()


def text_image(text, family="Arial", size=32, bold=False, italic=False, color=(0, 0, 0, 255), align="left"):
    """The text as a tight RGBA picture (transparent around the letters)."""
    if not text.strip():
        raise PaintError("Type some text first.")
    font = load_font(family, size, bold, italic)
    probe = ImageDraw.Draw(Image.new("L", (8, 8)))
    spacing = max(2, int(size * 0.2))
    l, t, r, b = probe.multiline_textbbox((0, 0), text, font=font, spacing=spacing, align=align)
    pad = 2
    w, h = max(1, int(r - l) + pad * 2), max(1, int(b - t) + pad * 2)
    if w * h > MAX_PIXELS:
        raise PaintError("That text is too big.")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).multiline_text((pad - l, pad - t), text, font=font, fill=255, spacing=spacing, align=align)
    alpha = color[3] if len(color) == 4 else 255
    if alpha < 255:
        mask = mask.point(_lut(alpha / 255.0))
    out = Image.new("RGBA", (w, h), tuple(color[:3]) + (255,))
    out.putalpha(mask)
    return out


# ---------------------------------------------------------------------------------------------- view
REF_MAX_SIDE = 3000                # a bigger reference picture is shrunk once when loaded (it looks the same, draws fast)
REF_SCALE_MIN, REF_SCALE_MAX = 0.02, 20.0


class Reference:
    """A picture to look at while drawing (to trace or copy from). It is NOT part of the drawing: it has no layer, is
    never saved or exported and isn't touched by undo. It sits at picture position (x, y) at `scale`, shown faded by
    `opacity` either above the drawing (like tracing paper) or behind it (shining through the transparent parts)."""

    def __init__(self, image, path="", opacity=0.4, above=True):
        image = image.convert("RGBA")
        self.shrink = 1.0
        if max(image.size) > REF_MAX_SIDE:
            self.shrink = max(image.size) / REF_MAX_SIDE
            image = image.resize((max(1, round(image.width / self.shrink)), max(1, round(image.height / self.shrink))),
                                 Image.LANCZOS)
        self.image, self.path = image, str(path)
        self.x, self.y, self.scale = 0.0, 0.0, 1.0
        self.opacity, self.above, self.visible = clamp(float(opacity), 0.05, 1.0), bool(above), True

    @property
    def size(self):
        """Width and height in picture pixels (as it is placed right now)."""
        return self.image.width * self.scale * self.shrink, self.image.height * self.scale * self.shrink

    def fit(self, width, height):
        """Scale it to fit inside a width x height canvas and centre it."""
        w, h = self.image.width * self.shrink, self.image.height * self.shrink
        self.scale = clamp(min(width / w, height / h), REF_SCALE_MIN, REF_SCALE_MAX)
        sw, sh = self.size
        self.x, self.y = (width - sw) / 2, (height - sh) / 2

    def actual_size(self, width, height):
        """100%: one picture pixel per reference pixel, centred."""
        self.scale = 1.0
        sw, sh = self.size
        self.x, self.y = (width - sw) / 2, (height - sh) / 2

    def zoom_about(self, px, py, factor):
        """Resize by `factor` keeping the picture point (px, py) where it is."""
        new = clamp(self.scale * factor, REF_SCALE_MIN, REF_SCALE_MAX)
        f = new / self.scale
        self.x, self.y = px - (px - self.x) * f, py - (py - self.y) * f
        self.scale = new

    def flip(self):
        self.image = ImageOps.mirror(self.image)

    def render(self, ix0, iy0, vw, vh, zoom):
        """(faded RGBA piece, (left, top) in the view) for the part of the reference that is visible, or None."""
        if not self.visible:
            return None
        s = self.scale * self.shrink * zoom                          # view pixels per pixel of the stored image
        left, top = (self.x - ix0) * zoom, (self.y - iy0) * zoom
        right, bottom = left + self.image.width * s, top + self.image.height * s
        dl, dt = max(0, math.floor(left)), max(0, math.floor(top))
        dr, db = min(vw, math.ceil(right)), min(vh, math.ceil(bottom))
        if dr <= dl or db <= dt or s <= 0:
            return None
        box = (max(0.0, (dl - left) / s), max(0.0, (dt - top) / s),
               min(float(self.image.width), (dr - left) / s), min(float(self.image.height), (db - top) / s))
        if box[2] <= box[0] or box[3] <= box[1]:
            return None
        piece = self.image.resize((dr - dl, db - dt), Image.NEAREST if s >= 4 else Image.BILINEAR, box=box)
        return _scale_alpha(piece, self.opacity), (dl, dt)


def render_view(doc, ix0, iy0, vw, vh, zoom, bg=(40, 40, 44), grid=False, square=8, reference=None):
    """The picture as seen in a window `vw` x `vh` pixels whose top-left shows picture position (ix0, iy0).
    `reference` (a Reference) is drawn faded over the whole window, above or behind the picture."""
    view = Image.new("RGB", (max(1, vw), max(1, vh)), bg)
    ref_piece = reference.render(ix0, iy0, vw, vh, zoom) if reference is not None else None

    def with_ref(v):
        if ref_piece is not None:
            v.paste(ref_piece[0].convert("RGB"), ref_piece[1], ref_piece[0])
        return v

    W, H = doc.size
    sx0, sy0 = max(0.0, ix0), max(0.0, iy0)
    sx1, sy1 = min(float(W), ix0 + vw / zoom), min(float(H), iy0 + vh / zoom)
    if sx1 <= sx0 or sy1 <= sy0:
        return with_ref(view)
    dx0, dy0 = int(round((sx0 - ix0) * zoom)), int(round((sy0 - iy0) * zoom))
    dw, dh = max(1, int(round((sx1 - sx0) * zoom))), max(1, int(round((sy1 - sy0) * zoom)))
    dw, dh = min(dw, vw - dx0), min(dh, vh - dy0)
    if dw < 1 or dh < 1:
        return with_ref(view)
    cx0, cy0, cx1, cy1 = int(math.floor(sx0)), int(math.floor(sy0)), int(math.ceil(sx1)), int(math.ceil(sy1))
    region = doc.flat().crop((cx0, cy0, cx1, cy1))
    rbox = (sx0 - cx0, sy0 - cy0, sx1 - cx0, sy1 - cy0)
    resample = Image.NEAREST if zoom >= 1.0 else Image.BILINEAR
    img = region.resize((dw, dh), resample, box=rbox)
    view.paste(checkerboard(dw, dh, square), (dx0, dy0))
    if ref_piece is not None and not reference.above:
        with_ref(view)
    view.paste(img, (dx0, dy0), img)
    if ref_piece is not None and reference.above:
        with_ref(view)
    if grid and zoom >= 8:
        d = ImageDraw.Draw(view)
        gx = math.ceil(sx0)
        while gx <= sx1:
            x = int(round((gx - ix0) * zoom))
            if dx0 <= x < dx0 + dw:
                d.line([(x, dy0), (x, dy0 + dh - 1)], fill=(120, 120, 120))
            gx += 1
        gy = math.ceil(sy0)
        while gy <= sy1:
            y = int(round((gy - iy0) * zoom))
            if dy0 <= y < dy0 + dh:
                d.line([(dx0, y), (dx0 + dw - 1, y)], fill=(120, 120, 120))
            gy += 1
    sel = doc.selection
    if sel is not None:
        m = sel.crop((cx0, cy0, cx1, cy1)).resize((dw, dh), Image.NEAREST, box=rbox)
        edge = ImageChops.subtract(m.filter(ImageFilter.MaxFilter(3)), m.filter(ImageFilter.MinFilter(3)))
        edge = edge.point([255 if v > 0 else 0 for v in range(256)])
        if edge.getbbox() is not None:
            ants = _ants(dw, dh)
            white = Image.new("RGB", (dw, dh), (255, 255, 255))
            black = Image.new("RGB", (dw, dh), (0, 0, 0))
            region_px = Image.composite(white, black, ants)
            view.paste(region_px, (dx0, dy0), edge)
    return view


def fit_zoom(doc, vw, vh, margin=16, max_zoom=1.0):
    z = min((vw - margin) / doc.width, (vh - margin) / doc.height)
    return clamp(min(z, max_zoom), MIN_ZOOM, MAX_ZOOM)


# ---------------------------------------------------------------------------------------------- files
def _check_size(w, h):
    if w * h > MAX_PIXELS:
        raise PaintError(f"That picture is too big ({w} x {h}).")


def load_reference(path, opacity=0.4, above=True):
    """A Reference from any picture file Paint can open (a layered .ora is flattened)."""
    return Reference(open_document(path).merged_image(), path, opacity, above)


def open_document(path):
    """Open a picture (or a layered .ora file) as a PaintDocument."""
    path = str(path)
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".ora":
            doc = read_ora(path)
        else:
            if ext in (".heic", ".heif"):
                try:
                    import pillow_heif
                    pillow_heif.register_heif_opener()
                except ImportError:
                    pass
            with Image.open(path) as im:
                _check_size(*im.size)
                try:
                    im.seek(0)
                except EOFError:
                    pass
                im = ImageOps.exif_transpose(im)
                if im.mode == "P" and "transparency" in im.info:
                    im = im.convert("RGBA")
                doc = PaintDocument.from_image(im.convert("RGBA"))
    except PaintError:
        raise
    except Exception as exc:
        raise PaintError(f"Could not open this picture: {exc}") from exc
    doc.path = path
    doc.dirty = False
    return doc


def read_ora(path):
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise PaintError("This is not a valid layered picture (.ora) file.") from exc
    with zf:
        try:
            root = ET.fromstring(zf.read("stack.xml"))
        except (KeyError, ET.ParseError) as exc:
            raise PaintError("This layered picture has no readable stack.xml.") from exc
        w, h = int(root.get("w", "0")), int(root.get("h", "0"))
        if w < 1 or h < 1:
            raise PaintError("This layered picture has no size.")
        _check_size(w, h)
        doc = PaintDocument(w, h)
        found = []

        def walk(stack):
            for el in stack:                       # stack.xml lists the top layer first
                if el.tag == "stack":
                    walk(el)
                elif el.tag == "layer":
                    found.append(el)
        stack = root.find("stack")
        if stack is not None:
            walk(stack)
        layers = []
        for el in reversed(found):                  # bottom -> top
            src = el.get("src", "")
            try:
                info = zf.getinfo(src)
            except KeyError:
                continue
            if info.file_size > 400 * 1024 * 1024:
                raise PaintError("A layer in this file is too large.")
            with Image.open(io.BytesIO(zf.read(src))) as im:
                im = im.convert("RGBA")
                canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                canvas.paste(im, (int(float(el.get("x", "0"))), int(float(el.get("y", "0")))))
            op = ORA_BACK.get(el.get("composite-op", "svg:src-over"), "normal")
            try:
                opacity = clamp(float(el.get("opacity", "1")), 0.0, 1.0)
            except ValueError:
                opacity = 1.0
            layers.append(Layer(el.get("name") or f"Layer {len(layers) + 1}", canvas,
                                el.get("visibility", "visible") != "hidden", opacity, op))
        if not layers:
            raise PaintError("This layered picture has no layers.")
        doc.layers = layers
        doc.active = len(layers) - 1
    return doc


def write_ora(doc, path):
    root = ET.Element("image", {"version": "0.0.3", "w": str(doc.width), "h": str(doc.height)})
    stack = ET.SubElement(root, "stack")
    members = []
    for i, layer in enumerate(reversed(doc.layers)):       # top layer first
        src = f"data/layer{len(doc.layers) - 1 - i}.png"
        ET.SubElement(stack, "layer", {
            "name": layer.name, "src": src, "opacity": f"{layer.opacity:.4f}",
            "visibility": "visible" if layer.visible else "hidden", "x": "0", "y": "0",
            "composite-op": ORA_OPS.get(layer.blend, "svg:src-over")})
        members.append((src, layer.image))
    xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    fd, tmp = tempfile.mkstemp(suffix=".ora", dir=os.path.dirname(os.path.abspath(path)) or None)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w") as zf:
            zf.writestr(zipfile.ZipInfo("mimetype"), "image/openraster", compress_type=zipfile.ZIP_STORED)
            zf.writestr("stack.xml", xml, compress_type=zipfile.ZIP_DEFLATED)
            for name, img in members:
                buf = io.BytesIO()
                img.save(buf, "PNG")
                zf.writestr(name, buf.getvalue(), compress_type=zipfile.ZIP_STORED)
            merged = doc.merged_image()
            buf = io.BytesIO()
            merged.save(buf, "PNG")
            zf.writestr("mergedimage.png", buf.getvalue(), compress_type=zipfile.ZIP_STORED)
            thumb = merged.copy()
            thumb.thumbnail((256, 256))
            buf = io.BytesIO()
            thumb.save(buf, "PNG")
            zf.writestr("Thumbnails/thumbnail.png", buf.getvalue(), compress_type=zipfile.ZIP_STORED)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


FLAT_ONLY = {".jpg", ".jpeg", ".bmp"}            # formats that cannot keep transparency


def save_document(doc, path, background=(255, 255, 255), adopt=True):
    """Write the picture.  .ora keeps the layers; everything else is the merged picture.
    adopt=False only exports: the document keeps its own file name and unsaved-changes state."""
    path = str(path)
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".ora":
            write_ora(doc, path)
        else:
            img = doc.merged_image(background if ext in FLAT_ONLY else None)
            if ext in FLAT_ONLY:
                img = img.convert("RGB")
            fd, tmp = tempfile.mkstemp(suffix=ext or ".png", dir=os.path.dirname(os.path.abspath(path)) or None)
            os.close(fd)
            try:
                if ext in (".jpg", ".jpeg"):
                    img.save(tmp, "JPEG", quality=95, subsampling=0)
                elif ext == ".png" or ext == "":
                    img.save(tmp, "PNG", optimize=True)
                elif ext == ".webp":
                    img.save(tmp, "WEBP", lossless=True)
                elif ext == ".gif":
                    img.save(tmp, "GIF")
                elif ext in (".tif", ".tiff"):
                    img.save(tmp, "TIFF")
                elif ext == ".bmp":
                    img.save(tmp, "BMP")
                elif ext == ".ico":
                    ico = img
                    if max(ico.size) > 256:
                        ico = ico.copy()
                        ico.thumbnail((256, 256), Image.LANCZOS)
                    side = max(ico.size)
                    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
                    square.paste(ico, ((side - ico.width) // 2, (side - ico.height) // 2))
                    sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256) if s <= side] or [(side, side)]
                    square.save(tmp, "ICO", sizes=sizes)
                else:
                    raise PaintError(f"I can't save '{ext}' files. Use PNG, JPG, WebP, BMP, GIF, TIFF, ICO or ORA.")
                os.replace(tmp, path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
    except PaintError:
        raise
    except OSError as exc:
        raise PaintError(f"Could not save the picture: {exc}") from exc
    if adopt:
        doc.path = path
        doc.dirty = False
