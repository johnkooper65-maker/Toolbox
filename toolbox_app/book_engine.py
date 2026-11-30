"""Book reader engine: an EPUB (or MOBI / FB2) laid out into real pages, drawn on paper, and put on a desk as an open
book with a page that can turn.  No windows in here (only PIL images), so it can be tested on its own.

PyMuPDF does the text layout (fonts, pictures, the book's own styles); this file turns its pages into paper in one of
three looks, adds the running head and page number, the shading next to the spine, the stack of pages on each side and
the frames of a page turning."""
import hashlib
import math
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from toolbox_app.core import lazy_import

pymupdf = lazy_import("pymupdf", required=True)

BOOK_EXTS = (".epub", ".mobi", ".fb2")
PAGE_W, PAGE_H = 420, 600                         # one sheet of paper, in points
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 40, 46, 50
TEXT_W, TEXT_H = PAGE_W - 2 * MARGIN_X, PAGE_H - MARGIN_TOP - MARGIN_BOTTOM
FONT_SIZES = (9, 10, 11, 12, 13, 14, 16, 18, 20, 22, 24)
DEFAULT_FONT = 12

THEMES = {
    "paper": {"label": "Paper", "paper": (245, 238, 220), "ink": (46, 36, 28), "desk": (58, 40, 30), "desk2": (36, 24, 18),
              "edge": (222, 212, 188), "dark": False},
    "sepia": {"label": "Sepia", "paper": (232, 214, 178), "ink": (70, 48, 28), "desk": (70, 48, 32), "desk2": (42, 28, 18),
              "edge": (206, 186, 146), "dark": False},
    "night": {"label": "Night", "paper": (24, 26, 31), "ink": (196, 200, 208), "desk": (14, 15, 18), "desk2": (6, 6, 8),
              "edge": (46, 49, 58), "dark": True},
}
THEME_ORDER = ("paper", "sepia", "night")


class BookError(Exception):
    """Something the person can understand (shown as it is)."""


def is_book(path):
    return Path(str(path)).suffix.lower() in BOOK_EXTS


def book_key(path):
    return hashlib.sha1(str(Path(path)).lower().encode("utf-8", "ignore")).hexdigest()[:16]


def clean_title(text, fallback):
    text = re.sub(r"\s+", " ", (text or "")).strip()
    return text or fallback


def spreads(page_count, double=True):
    """The spreads of the book: [(left page or None, right page or None)].  The first page (the cover) sits on the right,
    like a real book, so every spread after it has an odd page on the left."""
    if page_count <= 0:
        return [(None, None)]
    if not double:
        return [(None, n) for n in range(page_count)]
    out = [(None, 0)]
    n = 1
    while n < page_count:
        out.append((n, n + 1 if n + 1 < page_count else None))
        n += 2
    return out


def spread_of_page(page, page_count, double=True):
    for i, (a, b) in enumerate(spreads(page_count, double)):
        if page in (a, b):
            return i
    return 0


def progress_fraction(page, page_count):
    return 0.0 if page_count <= 1 else max(0.0, min(1.0, page / (page_count - 1)))


def page_from_fraction(frac, page_count):
    return max(0, min(page_count - 1, int(round(max(0.0, min(1.0, frac)) * (page_count - 1))))) if page_count > 0 else 0


def edge_thickness(done, total, max_px=7):
    """How many pixels of stacked pages to show on each side: more on the side with more pages left."""
    if total <= 1:
        return 0, 0
    f = max(0.0, min(1.0, done / (total - 1)))
    return round(max_px * f) + (1 if f > 0.02 else 0), round(max_px * (1 - f)) + (1 if f < 0.98 else 0)


def _tint(img, rgb):
    return ImageChops.multiply(img, Image.new("RGB", img.size, rgb))


def to_theme(img, theme):
    """A rendered page (black text on white) in the colours of the theme."""
    t = THEMES[theme]
    if t["dark"]:
        out = _tint(ImageChops.invert(img), t["ink"])
        return ImageChops.screen(out, Image.new("RGB", out.size, t["paper"]))
    paper, ink = t["paper"], t["ink"]
    out = _tint(img, paper)
    # black text becomes the ink colour (a printed page isn't pure black); pictures keep their colours
    bands = [band.point(lambda v, i=i, p=p: i + (v * (p - i)) // max(1, p)) for band, i, p in zip(out.split(), ink, paper)]
    return Image.merge("RGB", bands)


_FONT_CACHE = {}


def _font(px, italic=False):
    key = (px, italic)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    names = (("georgiai.ttf", "timesi.ttf", "DejaVuSerif-Italic.ttf") if italic else
             ("georgia.ttf", "times.ttf", "DejaVuSerif.ttf"))
    font = None
    for n in names:
        try:
            font = ImageFont.truetype(n, px)
            break
        except OSError:
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size=px)
        except TypeError:
            font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


class Book:
    """One book, laid out into pages."""

    def __init__(self, path):
        self.path = Path(path)
        try:
            self.doc = pymupdf.open(str(self.path))
        except Exception:                                         # noqa: BLE001
            raise BookError("I couldn't open that book. It may be damaged or protected (DRM).") from None
        if getattr(self.doc, "needs_pass", False):
            raise BookError("This book is protected (DRM) and can't be opened here.")
        if not getattr(self.doc, "is_reflowable", False):
            self.doc.close()
            raise BookError("That isn't a book Toolbox can read like this. Try the PDF editor for PDF files.")
        meta = self.doc.metadata or {}
        self.title = clean_title(meta.get("title"), self.path.stem)
        self.author = clean_title(meta.get("author"), "")
        self.fontsize = DEFAULT_FONT
        self.page_count = 0
        self.toc_items = []
        self._cache = {}
        self._cache_keys = []

    # ------------------------------------------------------------------ layout
    def layout(self, fontsize=None):
        """Lay the whole book out for the page size (a second or two for a long novel)."""
        self.fontsize = fontsize or self.fontsize
        self.doc.layout(width=TEXT_W, height=TEXT_H, fontsize=self.fontsize)
        self.page_count = self.doc.page_count
        try:
            self.toc_items = [(int(lv), clean_title(t, "Untitled"), max(0, int(p) - 1)) for lv, t, p in self.doc.get_toc()
                              if int(p) >= 1]
        except Exception:                                         # noqa: BLE001
            self.toc_items = []
        self.toc_items = [(lv, t, min(p, max(0, self.page_count - 1))) for lv, t, p in self.toc_items]
        self._cache.clear()
        self._cache_keys.clear()
        return self.page_count

    def relayout(self, fontsize, page):
        """Lay the book out again at another text size and return the page that holds the place you were reading."""
        try:
            mark = self.doc.make_bookmark(self.doc.location_from_page_number(page))
        except Exception:                                         # noqa: BLE001
            mark = None
        before = progress_fraction(page, self.page_count)
        self.layout(fontsize)
        if mark is not None:
            try:
                return max(0, min(self.page_count - 1, self.doc.page_number_from_location(self.doc.find_bookmark(mark))))
            except Exception:                                     # noqa: BLE001
                pass
        return page_from_fraction(before, self.page_count)

    def chapter_of(self, page):
        """The title of the chapter a page belongs to."""
        title = ""
        for _lv, t, p in self.toc_items:
            if p <= page:
                title = t
            else:
                break
        return title

    def page_text(self, page):
        try:
            return self.doc[page].get_text()
        except Exception:                                         # noqa: BLE001
            return ""

    def find(self, text, start=0, limit=None):
        """The first page at or after `start` (wrapping round) that contains `text`, or None."""
        if not text or self.page_count == 0:
            return None
        low = text.lower()
        for k in range(self.page_count):
            n = (start + k) % self.page_count
            if low in self.page_text(n).lower():
                return n
        return None

    # ------------------------------------------------------------------ pages
    def render_text(self, page, scale):
        """Just the printed part of a page, as an RGB image (black on white)."""
        pg = self.doc[page]
        pm = pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        return Image.frombytes("RGB", (pm.width, pm.height), pm.samples)

    def image_boxes(self, page, scale):
        """Where the pictures are on a page, as (left, top, right, bottom) in pixels at this scale."""
        try:
            infos = self.doc[page].get_image_info()
        except Exception:                                         # noqa: BLE001
            return []
        boxes = []
        for info in infos:
            x0, y0, x1, y1 = info.get("bbox", (0, 0, 0, 0))
            box = (int(x0 * scale), int(y0 * scale), int(x1 * scale + .999), int(y1 * scale + .999))
            if box[2] - box[0] > 2 and box[3] - box[1] > 2:
                boxes.append(box)
        return boxes

    def render_page(self, page, width_px, theme="paper"):
        """One sheet: the paper, the text in its margins, the chapter name on top and the page number at the bottom."""
        scale = width_px / PAGE_W
        key = (page, int(width_px), theme, self.fontsize)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        t = THEMES[theme]
        w, h = int(width_px), int(round(PAGE_H * scale))
        sheet = Image.new("RGB", (w, h), t["paper"])
        if 0 <= page < self.page_count:
            raw = self.render_text(page, scale)
            text = to_theme(raw, theme)
            if t["dark"]:                                         # pictures are not turned into negatives
                for box in self.image_boxes(page, scale):
                    text.paste(raw.crop(box), box[:2])
            sheet.paste(text, (int(MARGIN_X * scale), int(MARGIN_TOP * scale)))
            d = ImageDraw.Draw(sheet)
            muted = tuple(int(a * .55 + b * .45) for a, b in zip(t["ink"], t["paper"]))
            head = self.chapter_of(page) or self.title
            font_s = max(8, int(9.5 * scale))
            f = _font(font_s, italic=True)
            if page > 0:
                d.text((w // 2, int(22 * scale)), head[:70], fill=muted, font=f, anchor="mm")
            d.text((w // 2, h - int(24 * scale)), str(page + 1), fill=muted, font=_font(max(8, int(10 * scale))),
                   anchor="mm")
        self._cache[key] = sheet
        self._cache_keys.append(key)
        while len(self._cache_keys) > 24:
            self._cache.pop(self._cache_keys.pop(0), None)
        return sheet

    def cover(self, width_px=180, theme="paper"):
        """The cover (the first page) as a small picture for the shelf."""
        if self.page_count == 0:
            self.layout()
        return self.render_page(0, width_px, theme)

    def close(self):
        try:
            self.doc.close()
        except Exception:                                         # noqa: BLE001
            pass


# --------------------------------------------------------------------------------------------- the desk and the open book
_DESK_CACHE = {}


DESK = None                                   # (top colour, bottom colour) from the app theme; None = the book look's own wood


def set_desk(top, bottom):
    """Use these two RGB colours for the desk (the app's colour scheme), or None, None for the look's own wood."""
    global DESK
    DESK = (tuple(top), tuple(bottom)) if top and bottom else None
    _DESK_CACHE.clear()


def desk_colors(bg_hex, dark=False):
    """A desk made from the app's background colour: the scheme's hue, but dark enough for the pages to stand out."""
    bg = tuple(int(bg_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    k = (.62, .80) if not dark else (.30, .62)
    return tuple(round(c * (1 - k[0])) for c in bg), tuple(round(c * (1 - k[1])) for c in bg)


def desk_image(size, theme):
    """The table the book lies on: a dark gradient (wood, or the app's colours) with a soft grain."""
    key = (size, theme, DESK)
    if key in _DESK_CACHE:
        return _DESK_CACHE[key]
    t = THEMES[theme]
    w, h = size
    top, bot = DESK if DESK else (t["desk"], t["desk2"])
    grad = Image.linear_gradient("L").resize((1, h))                                  # 0 at the top, 255 at the bottom
    img = Image.composite(Image.new("RGB", (w, h), bot), Image.new("RGB", (w, h), top),
                          grad.resize((w, h)))
    # long soft streaks, like grain
    grain = Image.effect_noise((w, 24), 28).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(1))
    img = ImageChops.add(img, Image.merge("RGB", (grain.point(lambda v: v // 14),) * 3), 1, -8)
    if len(_DESK_CACHE) > 4:
        _DESK_CACHE.clear()
    _DESK_CACHE[key] = img
    return img


def _shadow(size, box, blur, strength):
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rectangle(box, fill=int(255 * strength))
    return mask.filter(ImageFilter.GaussianBlur(blur))


def book_geometry(canvas_w, canvas_h, double=True):
    """(page width, page height, x of the left page, y) so the open book fits the canvas with a little desk around it."""
    ratio = PAGE_H / PAGE_W
    pages = 2 if double else 1
    pw = min(int((canvas_w * 0.94) / pages), int(canvas_h * 0.93 / ratio))
    pw = max(120, pw)
    ph = int(round(pw * ratio))
    x = (canvas_w - pw * pages) // 2
    y = max(0, (canvas_h - ph) // 2)
    return pw, ph, x, y


def spine_shade(pw, ph, side, strength=0.30):
    """A soft shadow that is darkest at the spine and fades out across the page (side 'left' = the right edge of the
    left page, 'right' = the left edge of the right page)."""
    width = max(6, pw // 11)
    # a clean 0..1 ramp across the strip (1 at the spine); the left page's strip is the mirror image of the right page's
    ramp = [(1 - i / (width - 1)) ** 2.2 for i in range(width)]
    if side == "left":
        ramp.reverse()
    row = Image.new("L", (width, 1))
    row.putdata([int(strength * 255 * v) for v in ramp])
    shade = Image.new("RGBA", (width, ph), (0, 0, 0, 0))
    shade.putalpha(row.resize((width, ph), Image.NEAREST))
    return shade


def _crease(ph):
    """The fold itself: a thin, soft dark line (about 5 px) instead of a hard 1 px stroke."""
    shade = Image.new("RGBA", (5, ph), (0, 0, 0, 0))
    row = Image.new("L", (5, 1))
    row.putdata([34, 84, 128, 84, 34])
    shade.putalpha(row.resize((5, ph), Image.NEAREST))
    return shade


_BACKDROP = {}


def _backdrop(canvas_size, theme, double):
    """The desk with the shadow the book casts on it.  It never changes while you read, so it is made once."""
    key = (tuple(canvas_size), theme, double, DESK)
    hit = _BACKDROP.get(key)
    if hit is not None:
        return hit
    cw, ch = canvas_size
    pw, ph, x, y = book_geometry(cw, ch, double)
    book_w = pw * (2 if double else 1)
    img = desk_image(canvas_size, theme).copy()
    sh = _shadow(canvas_size, (x - 2 + 6, y + 10, x + book_w + 8, y + ph + 12), max(6, pw // 40), .55)
    img.paste(Image.new("RGB", canvas_size, (0, 0, 0)), (0, 0), sh)
    if len(_BACKDROP) > 3:
        _BACKDROP.clear()
    _BACKDROP[key] = img
    return img


def compose_spread(canvas_size, left, right, theme="paper", double=True, edges=(0, 0), under=None):
    """The open book on the desk.  `left` / `right` are page images (None = no page there).  Returns an RGB image."""
    cw, ch = canvas_size
    pw, ph, x, y = book_geometry(cw, ch, double)
    t = THEMES[theme]
    book_w = pw * (2 if double else 1)
    img = _backdrop(canvas_size, theme, double).copy()
    d = ImageDraw.Draw(img)
    el, er = edges
    # the stack of pages visible on both sides (and under the book)
    for i in range(er):
        shade = tuple(max(0, c - 10 * (i % 2) - 6) for c in t["edge"])
        d.rectangle([x + book_w + i, y + 2 + i, x + book_w + i + 1, y + ph - 2 + i], fill=shade)
    if double:
        for i in range(el):
            shade = tuple(max(0, c - 10 * (i % 2) - 6) for c in t["edge"])
            d.rectangle([x - i - 1, y + 2 + i, x - i, y + ph - 2 + i], fill=shade)
    px_left = x
    px_right = x + pw if double else x
    if double:
        if left is not None:
            img.paste(left, (px_left, y))
        else:
            d.rectangle([px_left, y, px_left + pw - 1, y + ph - 1], fill=t["paper"])
            d.rectangle([px_left, y, px_left + pw - 1, y + ph - 1], outline=tuple(max(0, c - 14) for c in t["paper"]))
    if right is not None:
        img.paste(right, (px_right, y))
    elif not double:
        d.rectangle([px_right, y, px_right + pw - 1, y + ph - 1], fill=t["paper"])
    if double:
        sl = spine_shade(pw, ph, "left", .34)
        sr = spine_shade(pw, ph, "right", .34)
        img.paste(sl, (px_left + pw - sl.width, y), sl)
        img.paste(sr, (px_right, y), sr)
        cr = _crease(ph)
        img.paste(cr, (px_right - 2, y), cr)
    return img


SHADOW_W = 26


def _shadow_template(ph):
    """The shadow a turning page throws on the page beneath it: darkest at the page's free edge, fading out across
    SHADOW_W pixels, and soft at the top and bottom.  Made once per page height, then only resized."""
    ramp = [(1 - i / (SHADOW_W - 1)) ** 2 for i in range(SHADOW_W)]
    row = Image.new("L", (SHADOW_W, 1))
    row.putdata([int(255 * v) for v in ramp])
    col_h = max(8, ph - 12)
    fade = max(1, min(14, col_h // 6))
    col = Image.new("L", (1, col_h))
    col.putdata([int(255 * min(1.0, (min(j, col_h - 1 - j) + 1) / fade)) for j in range(col_h)])
    return ImageChops.multiply(row.resize((SHADOW_W, col_h)), col.resize((SHADOW_W, col_h)))


class FlipAnimator:
    """A page turning, made cheap enough for slow computers.  The open book underneath is drawn ONCE (`base`); each
    frame only makes the small picture of the leaf and of the shadow it throws, and the reader moves those two pictures
    over the book.  `quality` 0 is the full look (shading, the leaf's free edge rising towards you); 1 and 2 drop details
    when the computer cannot keep up, so the turn always lasts the same time and never freezes."""

    def __init__(self, canvas_size, under_left, under_right, leaf_front, leaf_back, forward=True, theme="paper",
                 edges=(0, 0)):
        self.size = tuple(canvas_size)
        self.pw, self.ph, self.x, self.y = book_geometry(self.size[0], self.size[1], True)
        self.ul, self.ur, self.front, self.back = under_left, under_right, leaf_front, leaf_back
        self.forward = forward
        self.theme = theme
        self.edges = edges
        self.quality = 0
        self._slow = 0
        self._tpl = None

    def base(self):
        return compose_spread(self.size, self.ul, self.ur, self.theme, True, self.edges)

    def tune(self, ms, budget=34.0):
        """Tell it how long the last frame took.  Two slow frames in a row lower the quality one step."""
        if ms > budget:
            self._slow += 1
            if self._slow >= 2 and self.quality < 2:
                self.quality += 1
                self._slow = 0
        else:
            self._slow = 0

    def frame(self, t):
        """(leaf, shadow) for t in 0..1.  Each is (RGBA image, x, y) or None."""
        pw, ph, x, y = self.pw, self.ph, self.x, self.y
        q = self.quality
        ang = max(0.0, min(1.0, t)) * math.pi
        s = math.sin(ang)
        width = max(2, int(abs(math.cos(ang)) * pw))
        front = ang < math.pi / 2
        leaf = self.front if front else self.back
        if leaf is None:
            return None, None
        forward = self.forward
        far_right = (forward == front)                 # is the leaf's free edge on its right-hand side?
        spine_x = x + pw
        left_x = (spine_x if front else spine_x - width) if forward else (spine_x - width if front else spine_x)
        edge_x = left_x + width if far_right else left_x
        lift = int(ph * .04 * s) if q == 0 else 0      # the free edge is closer to the eye: a little taller
        if q >= 2:
            leaf_img = leaf.resize((width, ph), Image.NEAREST)
        else:
            shaded = Image.blend(leaf, Image.new("RGB", leaf.size, (0, 0, 0)), min(.25, .2 * s)) if s > .02 else leaf
            leaf_img = shaded.resize((width, ph + 2 * lift), Image.BILINEAR)
        if lift > 0:
            # cut the leaf into a trapezoid: full height at the spine side, taller at the free edge (drawn 3x tall, then
            # shrunk, so the slanted edges are smooth)
            out_h = ph + 2 * lift
            m = Image.new("L", (width, out_h * 3), 0)
            pts = [(0, lift * 3), (width, 0), (width, out_h * 3), (0, (lift + ph) * 3)] if far_right else \
                [(0, 0), (width, lift * 3), (width, (lift + ph) * 3), (0, out_h * 3)]
            ImageDraw.Draw(m).polygon(pts, fill=255)
            leaf_img.putalpha(m.resize((width, out_h), Image.BOX))
        else:
            leaf_img = leaf_img.convert("RGBA")
        leaf_out = (leaf_img, left_x, y - lift)
        shadow_out = None
        if q <= 1 and s > .03:
            if self._tpl is None:
                self._tpl = _shadow_template(ph)
            sw = max(4, int(SHADOW_W * s))
            a = self._tpl.resize((sw, self._tpl.height), Image.BILINEAR)
            k = .42 * s
            a = a.point([int(v * k) for v in range(256)])
            if not far_right:
                a = a.transpose(Image.FLIP_LEFT_RIGHT)
            sh = Image.new("RGBA", a.size, (0, 0, 0, 0))
            sh.putalpha(a)
            shadow_out = (sh, edge_x - 1 if far_right else edge_x - sw + 1, y + 6)
        return leaf_out, shadow_out


def flip_frame(canvas_size, under_left, under_right, leaf_front, leaf_back, t, forward=True, theme="paper"):
    """One whole frame of a page turning, as a single picture (used by tests and anywhere one picture is wanted)."""
    fa = FlipAnimator(canvas_size, under_left, under_right, leaf_front, leaf_back, forward, theme)
    img = fa.base()
    leaf, shadow = fa.frame(t)
    for part in (shadow, leaf):
        if part is not None:
            im, px, py = part
            img.paste(im, (px, py), im)
    return img
