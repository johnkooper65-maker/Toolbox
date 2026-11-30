"""Frame-by-frame animation (pure Pillow): layers (a background that stays, a drawing layer per frame ...), frames, preview
composites, saving the animation as one file and exporting GIF / APNG / WebP / PNG frames / a sprite sheet."""
import io
import json
import os
import zipfile

from PIL import Image

from toolbox_app import sprite_engine as se

MAX_FRAMES = 500
MAX_SIDE = 2048
MAX_PIXELS = 4_000_000
FORMAT = 1
EXT = ".tbanim"
MAX_PART = 64 * 1024 * 1024


class AnimError(Exception):
    pass


def check_size(w, h):
    if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE) or w * h > MAX_PIXELS:
        raise AnimError("An animation can be up to %d x %d pixels (and about %d million pixels altogether)." % (MAX_SIDE, MAX_SIDE, MAX_PIXELS // 1_000_000))


class AnimLayer:
    """One layer of the animation. A normal layer has a picture per frame; a still layer has one picture that is shown
    under every frame (a background, say)."""
    def __init__(self, name, still=False, visible=True):
        self.name, self.still, self.visible = name, still, visible
        self.frames = []                      # picture per frame (None = nothing drawn); a still layer: just one entry


class Animation:
    def __init__(self, width=320, height=240, fps=12):
        check_size(width, height)
        self.width, self.height, self.fps, self.loop = int(width), int(height), int(fps), True
        self.layers = [AnimLayer("Background", still=True), AnimLayer("Drawing")]
        self.layers[0].frames = [None]
        self.count = 0
        self.path = None
        self.dirty = False

    @property
    def size(self):
        return (self.width, self.height)

    # ---------------------------------------------------------------- pictures
    def blank(self):
        return Image.new("RGBA", self.size, (0, 0, 0, 0))

    def fit(self, img):
        """The picture as RGBA exactly the size of the animation (smaller ones sit in the top left corner)."""
        img = img.convert("RGBA")
        if img.size == self.size:
            return img
        out = self.blank()
        out.paste(img, (0, 0))
        return out

    def image(self, layer, i):
        """The picture of a layer in frame i (a blank one when nothing is drawn there). Don't modify the result."""
        lay = self.layers[layer]
        img = lay.frames[0] if lay.still else (lay.frames[i] if 0 <= i < len(lay.frames) else None)
        return img if img is not None else self.blank()

    def has_image(self, layer, i):
        lay = self.layers[layer]
        slot = 0 if lay.still else i
        return 0 <= slot < len(lay.frames) and lay.frames[slot] is not None

    def compose(self, i, skip=(), only=None, background=None):
        """Frame i with the visible layers on top of each other (bottom first)."""
        out = Image.new("RGBA", self.size, tuple(background) + (255,) if background else (0, 0, 0, 0))
        for n, lay in enumerate(self.layers):
            if not lay.visible or n in skip or (only is not None and n != only):
                continue
            if not self.has_image(n, i):
                continue
            out = Image.alpha_composite(out, self.image(n, i))
        return out

    def guide_for(self, layer, i):
        """What to trace when drawing frame i of `layer`: the same layer's previous frame (None for the first frame)."""
        if self.layers[layer].still or i <= 0 or not self.has_image(layer, i - 1):
            return None
        return self.image(layer, i - 1)

    def context_for(self, layer, i):
        """The other layers as they look in frame i (None when there is nothing)."""
        img = self.compose(i, skip=(layer,))
        return img if img.getchannel("A").getbbox() else None

    # ---------------------------------------------------------------- layers
    def _free_name(self, base):
        names = {l.name for l in self.layers}
        n = 1
        while "%s %d" % (base, n) in names:
            n += 1
        return "%s %d" % (base, n)

    def add_layer(self, name=None, still=False, index=None):
        lay = AnimLayer(name or self._free_name("Still" if still else "Layer"), still=still)
        lay.frames = [None] if still else [None] * self.count
        at = len(self.layers) if index is None else max(0, min(index, len(self.layers)))
        self.layers.insert(at, lay)
        self.dirty = True
        return at

    def delete_layer(self, i):
        if len(self.layers) < 2:
            raise AnimError("An animation needs at least one layer.")
        del self.layers[i]
        self.dirty = True

    def move_layer(self, i, delta):
        j = i + delta
        if not (0 <= j < len(self.layers)):
            return i
        self.layers[i], self.layers[j] = self.layers[j], self.layers[i]
        self.dirty = True
        return j

    def set_still(self, i, still):
        """Turn a layer into a still layer (keeps its first picture) or back into a per-frame layer."""
        lay = self.layers[i]
        if lay.still == still:
            return
        if still:
            keep = next((f for f in lay.frames if f is not None), None)
            lay.frames = [keep]
        else:
            lay.frames = [lay.frames[0] if lay.frames else None] + [None] * (self.count - 1) if self.count else []
        lay.still = still
        self.dirty = True

    # ---------------------------------------------------------------- frames
    def _check_room(self):
        if self.count >= MAX_FRAMES:
            raise AnimError("An animation can have up to %d frames." % MAX_FRAMES)

    def insert_frame(self, at=None, images=None):
        """A new frame at position `at` (default: the end). `images` = {layer index: picture}. Returns its position."""
        self._check_room()
        at = self.count if at is None else max(0, min(at, self.count))
        for lay in self.layers:
            if not lay.still:
                lay.frames.insert(at, None)
        self.count += 1
        for n, img in (images or {}).items():
            self.set_image(n, at, img)
        self.dirty = True
        return at

    def set_image(self, layer, i, img):
        lay = self.layers[layer]
        img = None if img is None else self.fit(img)
        if lay.still:
            lay.frames = [img]
        else:
            if not (0 <= i < self.count):
                raise AnimError("There is no frame %d." % (i + 1))
            lay.frames[i] = img
        self.dirty = True

    def duplicate_frame(self, i):
        self._check_room()
        if not (0 <= i < self.count):
            raise AnimError("There is no frame %d." % (i + 1))
        for lay in self.layers:
            if not lay.still:
                lay.frames.insert(i + 1, lay.frames[i])         # pictures are never changed in place, so sharing is fine
        self.count += 1
        self.dirty = True
        return i + 1

    def delete_frame(self, i):
        if not (0 <= i < self.count):
            raise AnimError("There is no frame %d." % (i + 1))
        for lay in self.layers:
            if not lay.still:
                del lay.frames[i]
        self.count -= 1
        self.dirty = True

    def move_frame(self, i, j):
        if not (0 <= i < self.count and 0 <= j < self.count):
            return i
        for lay in self.layers:
            if not lay.still:
                lay.frames.insert(j, lay.frames.pop(i))
        self.dirty = True
        return j

    def find(self, layer, picture):
        """The frame whose picture on `layer` is exactly this object, or -1 (so an edit still lands on the right frame
        when frames were moved meanwhile)."""
        lay = self.layers[layer]
        if lay.still:
            return 0 if lay.frames and lay.frames[0] is picture else -1
        for i, f in enumerate(lay.frames):
            if f is picture and picture is not None:
                return i
        return -1

    def all_frames(self, scale=1, background=None):
        out = []
        for i in range(self.count):
            im = self.compose(i, background=background)
            if scale != 1:
                im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.NEAREST)
            out.append(im)
        return out

    # ---------------------------------------------------------------- exports
    def _need_frames(self):
        if not self.count:
            raise AnimError("There are no frames yet - make one with New frame first.")

    def export_gif(self, path, scale=1, background=None):
        self._need_frames()
        frames = [_to_gif_frame(f, background is not None) for f in self.all_frames(scale, background)]
        opts = {"transparency": 255, "disposal": 2} if background is None else {}
        if self.loop:
            opts["loop"] = 0                                    # a GIF without "loop" plays once
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=max(20, round(1000 / self.fps)),
                       optimize=False, **opts)

    def export_apng(self, path, scale=1, background=None):
        self._need_frames()
        frames = self.all_frames(scale, background)
        frames[0].save(path, format="PNG", save_all=True, append_images=frames[1:], duration=round(1000 / self.fps),
                       loop=0 if self.loop else 1)

    def export_webp(self, path, scale=1, background=None):
        self._need_frames()
        frames = self.all_frames(scale, background)
        frames[0].save(path, format="WEBP", save_all=True, append_images=frames[1:], duration=round(1000 / self.fps),
                       loop=0 if self.loop else 1, lossless=True)

    def export_frames(self, folder, base="frame", scale=1, background=None):
        """One PNG per frame. Returns the paths."""
        self._need_frames()
        os.makedirs(folder, exist_ok=True)
        paths = []
        for i, im in enumerate(self.all_frames(scale, background)):
            p = os.path.join(folder, "%s_%03d.png" % (base, i + 1))
            im.save(p)
            paths.append(p)
        return paths

    def sheet(self, cols, padding=0, power_of_two=False):
        self._need_frames()
        try:
            return se.pack(self.all_frames(), cols, padding=padding, power_of_two=power_of_two)
        except se.SpriteError as e:
            raise AnimError(str(e)) from None

    # ---------------------------------------------------------------- the animation as one file
    def save(self, path):
        data = {"format": FORMAT, "width": self.width, "height": self.height, "fps": self.fps, "loop": self.loop,
                "count": self.count, "layers": []}
        buf = {}
        for n, lay in enumerate(self.layers):
            names = []
            for i, img in enumerate(lay.frames):
                if img is None or (not lay.still and img.getchannel("A").getbbox() is None):
                    names.append(None)
                    continue
                key = "l%d_%d.png" % (n, i)
                b = io.BytesIO()
                img.save(b, format="PNG")
                buf[key] = b.getvalue()
                names.append(key)
            data["layers"].append({"name": lay.name, "still": lay.still, "visible": lay.visible, "frames": names})
        tmp = path + ".part"
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("animation.json", json.dumps(data))
                for k, v in buf.items():
                    z.writestr(k, v)
            os.replace(tmp, path)
        except OSError as e:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise AnimError("Could not save: %s" % e) from None
        self.path, self.dirty = path, False

    @classmethod
    def load(cls, path):
        try:
            with zipfile.ZipFile(path) as z:
                info = {i.filename: i for i in z.infolist()}
                if "animation.json" not in info or info["animation.json"].file_size > 4 * 1024 * 1024:
                    raise AnimError("This isn't a Toolbox animation file.")
                data = json.loads(z.read("animation.json").decode("utf-8"))
                if not isinstance(data, dict) or data.get("format") != FORMAT:
                    raise AnimError("This animation was made by a different version of Toolbox.")
                anim = cls(int(data["width"]), int(data["height"]), max(1, min(60, int(data.get("fps", 12)))))
                anim.loop = bool(data.get("loop", True))
                count = int(data.get("count", 0))
                if not (0 <= count <= MAX_FRAMES):
                    raise AnimError("This animation file looks damaged.")
                anim.layers, anim.count = [], count
                for ld in data["layers"][:64]:
                    lay = AnimLayer(str(ld["name"])[:60] or "Layer", still=bool(ld["still"]), visible=bool(ld.get("visible", True)))
                    slots = ld["frames"]
                    want = 1 if lay.still else count
                    slots = (list(slots) + [None] * want)[:want]
                    for key in slots:
                        if key is None:
                            lay.frames.append(None)
                            continue
                        if key not in info or info[key].file_size > MAX_PART:
                            raise AnimError("This animation file looks damaged.")
                        with Image.open(io.BytesIO(z.read(key))) as im:
                            im.load()
                            lay.frames.append(anim.fit(im))
                    anim.layers.append(lay)
                if not anim.layers:
                    raise AnimError("This animation file has no layers.")
        except AnimError:
            raise
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
            raise AnimError("Could not open this animation: %s" % (e.__class__.__name__)) from None
        anim.path, anim.dirty = path, False
        return anim

    @classmethod
    def from_images(cls, images, fps=12):
        if not images:
            raise AnimError("There are no pictures to make an animation from.")
        w, h = max(i.width for i in images), max(i.height for i in images)
        anim = cls(w, h, fps)
        for img in images[:MAX_FRAMES]:
            anim.insert_frame(images={1: img})
        anim.dirty = False
        return anim


def _to_gif_frame(img, opaque):
    """A palette picture for the GIF writer; transparent pixels get the colour index 255."""
    if opaque:
        return img.convert("RGB").quantize(256, method=Image.MEDIANCUT, dither=Image.NONE)
    alpha = img.getchannel("A")
    p = img.convert("RGB").quantize(255, method=Image.MEDIANCUT, dither=Image.NONE)
    pal = (p.getpalette() or [])[:765]
    p.putpalette(pal + [0] * (768 - len(pal)))
    p.paste(255, alpha.point(lambda a: 255 if a < 128 else 0))
    p.info["transparency"] = 255
    return p
