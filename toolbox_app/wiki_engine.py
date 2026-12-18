"""The Wiki tool's brains (no Tk in here, so it can be tested without a window).

* `Library`: the wikis in the grid (four come with the tool: Wikipedia, Terraria, Stardew Valley and Abiotic Factor; the person adds their own
  with a link and, if they like, a picture), saved in the Toolbox's data folder, each with its own shelf of bookmarks.
* Bookmarks are drawn as little books on a shelf: each has a place on the shelf (x), a size (w, h) and a colour. The maths for placing,
  moving and scaling them, and for finding the one under the mouse, is here.
* Getting a picture for a wiki from its website (the page's own preview picture, or its icon) is here too."""
import html
import json
import os
import re
import urllib.parse
import urllib.request
import uuid

from PIL import Image

from toolbox_app import wiki_art


class WikiError(Exception):
    """Something to tell the person as it is written."""


PRESETS = (
    {"id": "wikipedia", "name": "Wikipedia", "url": "https://en.wikipedia.org/wiki/Main_Page", "desc": "The free encyclopedia, in your own browser."},
    {"id": "terraria", "name": "Terraria Wiki", "url": "https://terraria.wiki.gg/wiki/Terraria_Wiki", "desc": "Items, bosses and guides for Terraria."},
    {"id": "stardew", "name": "Stardew Valley Wiki", "url": "https://stardewvalleywiki.com/Stardew_Valley_Wiki", "desc": "Crops, villagers, gifts and the calendar."},
    {"id": "abiotic", "name": "Abiotic Factor Wiki", "url": "https://abioticfactor.wiki.gg/wiki/Abiotic_Factor_Wiki", "desc": "The laboratory notebook for Abiotic Factor."},
)
PRESET_IDS = tuple(p["id"] for p in PRESETS)
MAX_BOOKS = 60
MAX_SITES = 80
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 Toolbox-Wiki/1.0"


def clean_url(text):
    """A web address from what was typed ('' when it is not one): https:// is added when it is left out."""
    text = " ".join(str(text or "").split())
    if not text or " " in text:
        return ""
    low = text.lower()
    if "://" in low:
        return text if low.startswith(("https://", "http://")) and urllib.parse.urlsplit(text).hostname else ""
    if low.startswith(("javascript:", "data:", "file:", "mailto:", "blob:", "vbscript:", "about:")):
        return ""
    host = text.split("/")[0].split("?")[0].split("#")[0]
    if "." not in host or host.startswith(".") or host.endswith("."):
        return ""
    return "https://" + text


# ================================================================================================ the shelf
BOOK_COLOURS = (("Red", "#b03a2e"), ("Orange", "#d9822b"), ("Gold", "#c9a227"), ("Green", "#2e8b57"), ("Teal", "#1f8a8a"), ("Blue", "#2f5fa8"),
                ("Purple", "#7b4aa0"), ("Pink", "#c8537f"), ("Brown", "#7a4b2a"), ("Black", "#26262e"), ("White", "#e8e4d8"), ("Grey", "#6c7580"))
SHELF_H = 130                       # the height of the shelf's space for books (the board is under it)
MIN_W, MAX_W = 16, 96
MIN_H, MAX_H = 36, 240
SHELF_MIN, SHELF_MAX = 70, 300       # how low or high the shelf can be dragged (the books are shown at most as tall as the shelf)
DEFAULT_W, DEFAULT_H = 34, 92
GAP = 3


def is_colour(text):
    return isinstance(text, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", text) is not None


def new_book(title, url, colour=None, index=0, x=0, w=DEFAULT_W, h=None):
    """A bookmark as it is kept: {"id", "title", "url", "colour", "x", "w", "h"}."""
    colour = colour if is_colour(colour) else BOOK_COLOURS[index % len(BOOK_COLOURS)][1]
    sizes = (86, 98, 90, 104, 94, 100)
    return {"id": "b" + uuid.uuid4().hex[:10], "title": str(title or "Bookmark").strip()[:60] or "Bookmark", "url": str(url or ""), "colour": colour, "x": int(x),
            "w": int(w), "h": int(h if h is not None else sizes[index % len(sizes)])}


def clean_book(raw, index=0):
    """A saved bookmark made safe (None when it is not one)."""
    if not isinstance(raw, dict) or not clean_url(raw.get("url", "")):
        return None
    num = lambda k, d, lo, hi: max(lo, min(hi, int(raw[k]))) if isinstance(raw.get(k), (int, float)) and not isinstance(raw.get(k), bool) else d
    b = new_book(raw.get("title"), clean_url(raw["url"]), raw.get("colour"), index, num("x", 0, 0, 20000), num("w", DEFAULT_W, MIN_W, MAX_W), num("h", DEFAULT_H, MIN_H, MAX_H))
    if isinstance(raw.get("id"), str) and re.fullmatch(r"[A-Za-z0-9_-]{1,24}", raw["id"]):
        b["id"] = raw["id"]
    return b


def clamp_size(w, h):
    return max(MIN_W, min(MAX_W, int(round(w)))), max(MIN_H, min(MAX_H, int(round(h))))


def overlaps(a_x, a_w, b_x, b_w):
    return a_x < b_x + b_w + GAP and b_x < a_x + a_w + GAP


def place(books, book, x, shelf_w):
    """Move `book` to x on a shelf `shelf_w` wide: kept inside the shelf, and pushed to the nearest gap when it would sit on another book."""
    others = [b for b in books if b is not book and b.get("id") != book.get("id")]
    w = book["w"]
    hi = max(0, shelf_w - w)
    x = max(0, min(hi, int(round(x))))
    cands = {x}
    for o in others:
        cands.add(o["x"] + o["w"] + GAP)
        cands.add(o["x"] - w - GAP)
    cands.add(0)
    cands.add(hi)
    free = [c for c in cands if 0 <= c <= hi and not any(overlaps(c, w, o["x"], o["w"]) for o in others)]
    if free:
        book["x"] = min(free, key=lambda c: (abs(c - x), c))
    else:                                                        # no gap at all (the shelf is full): stay where it was asked, on top
        book["x"] = x
    return book["x"]


def next_free_x(books, w, shelf_w):
    """Where a new book fits: right after the last one (or the first gap that is wide enough)."""
    spans = sorted((b["x"], b["x"] + b["w"]) for b in books)
    x = 0
    for s, e in spans:
        if s - x >= w + GAP:
            return x
        x = max(x, e + GAP)
    return min(x, max(0, shelf_w - w))


def fit_to_shelf(books, shelf_w):
    """After the shelf got narrower: books that are off the end are moved back in (pushed left, nothing is lost)."""
    for b in sorted(books, key=lambda b: b["x"], reverse=True):
        if b["x"] + b["w"] > shelf_w:
            place(books, b, shelf_w - b["w"], shelf_w)


def clamp_shelf(h):
    """A height of the shelf that is allowed."""
    return int(max(SHELF_MIN, min(SHELF_MAX, round(h))))


def shown_h(book, shelf_h=SHELF_H):
    """How tall a book is drawn: never taller than the shelf (the book keeps its real height when the shelf is low)."""
    return int(min(book["h"], shelf_h - 6))


def book_at(books, x, y, shelf_h=SHELF_H):
    """The book under the point (x, y) of the shelf (y counted from the top of the space for books; the books stand on the board), or None. The last drawn wins."""
    for b in reversed(books):
        if b["x"] <= x <= b["x"] + b["w"] and shelf_h - shown_h(b, shelf_h) <= y <= shelf_h:
            return b
    return None


EDGE = 6                             # how close to the top or right edge of a book a press grabs the edge (to resize) in pixels


def grab_zone(book, x, y, shelf_h=SHELF_H):
    """What a press at (x, y) on `book` grabs: "top" (change the height), "right" (change the width) or "move"."""
    top = shelf_h - shown_h(book, shelf_h)
    if y - top <= EDGE:
        return "top"
    if book["x"] + book["w"] - x <= EDGE:
        return "right"
    return "move"


def scale_book(book, factor):
    """The whole book bigger or smaller (the wheel)."""
    book["w"], book["h"] = clamp_size(book["w"] * factor, book["h"] * factor)
    return book


def lighten(colour, f):
    """A colour made lighter (f > 1) or darker (f < 1)."""
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    if f >= 1:
        r, g, b = (int(c + (255 - c) * (f - 1)) for c in (r, g, b))
    else:
        r, g, b = (int(c * f) for c in (r, g, b))
    return "#%02x%02x%02x" % tuple(max(0, min(255, v)) for v in (r, g, b))


def text_colour(colour):
    """Black or white text for a book colour (whichever can be read)."""
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return "#1a1a1a" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#f6f1e4"


# ================================================================================================ pictures from websites
def http_get(url, timeout=10, max_bytes=3 * 1024 * 1024):
    """The bytes at an http(s) address. Raises WikiError."""
    if not clean_url(url):
        raise WikiError("That is not a web address.")
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(max_bytes + 1)
    except Exception as e:                                       # noqa: BLE001 - offline, blocked, 404...
        raise WikiError("Could not reach that website.") from e
    if len(data) > max_bytes:
        raise WikiError("That is too big.")
    return data


def _attrs(tag):
    return {k.lower(): html.unescape(v1 or v2 or "") for k, v1, v2 in re.findall(r"""([a-zA-Z:_-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag)}


def find_image_urls(page, base):
    """The picture addresses a page offers, best first: its preview picture (og:image), then touch icons, then icons."""
    if isinstance(page, bytes):
        page = page.decode("utf-8", "replace")
    preview, touch, icons = [], [], []
    for tag in re.findall(r"<meta\b[^>]*>", page, flags=re.I):
        a = _attrs(tag)
        if a.get("property", a.get("name", "")).lower() in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src") and a.get("content"):
            preview.append(a["content"])
    for tag in re.findall(r"<link\b[^>]*>", page, flags=re.I):
        a = _attrs(tag)
        rel = a.get("rel", "").lower()
        if not a.get("href"):
            continue
        if "apple-touch-icon" in rel:
            touch.append(a["href"])
        elif "icon" in rel:
            icons.append(a["href"])
    out = []
    for u in preview + touch + icons + ["/apple-touch-icon.png", "/favicon.ico"]:
        full = urllib.parse.urljoin(base, u)
        if clean_url(full) and full not in out:
            out.append(full)
    return out


def page_title(page):
    if isinstance(page, bytes):
        page = page.decode("utf-8", "replace")
    m = re.search(r"<title[^>]*>(.*?)</title>", page, flags=re.I | re.S)
    t = html.unescape(" ".join(m.group(1).split())) if m else ""
    return t[:80]


def short_name(title, url):
    """A wiki's name from its page title ("Terraria Wiki - Home" -> "Terraria Wiki"), or from its address."""
    t = re.split(r"\s+[-–—|:]\s+", title)[0].strip() if title else ""
    if 1 < len(t) <= 40:
        return t
    return wiki_art.host_of(url) or "Wiki"


def tile_from_image(im, name, url):
    """A picture of any size made into a tile: big ones are cropped to fill it, small ones (icons) sit on a coloured plate."""
    if min(im.size) < 180 or max(im.size) < 260:
        return wiki_art.icon_tile(im, name, url)
    return wiki_art.fit_cover(im)


def grab_site(url, fetch=http_get):
    """(a name from the page title, a tile picture or None) for a website. Never raises: it just comes back with less."""
    title, picture = "", None
    try:
        page = fetch(url)
    except Exception:                                            # noqa: BLE001
        return "", None
    try:
        title = page_title(page)
    except Exception:                                            # noqa: BLE001
        title = ""
    name = short_name(title, url)
    for cand in find_image_urls(page, url)[:6]:
        try:
            data = fetch(cand)
            import io
            im = Image.open(io.BytesIO(data))
            im.load()
            if im.width < 16 or im.height < 16:
                continue
            return name, tile_from_image(im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB"), name, url)
        except Exception:                                        # noqa: BLE001 - not a picture we can read: try the next one
            continue
    return name, picture


# ================================================================================================ the library
class Library:
    """The wikis of the grid and their bookmarks, kept in `folder` (wiki.json and images/)."""

    def __init__(self, folder):
        self.folder = folder
        self.path = os.path.join(folder, "wiki.json")
        self.images = os.path.join(folder, "images")
        self.sites = []
        self.hidden = []                                         # the presets the person removed
        self._cache = {}
        self.load()

    # ---- keeping it
    def load(self):
        raw = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            raw = {}
        sites = []
        seen = set()
        for s in raw.get("sites", []) if isinstance(raw, dict) and isinstance(raw.get("sites"), list) else []:
            site = self._clean_site(s)
            if site and site["id"] not in seen:
                seen.add(site["id"])
                sites.append(site)
        hidden = [h for h in (raw.get("hidden", []) if isinstance(raw, dict) else []) if h in PRESET_IDS]
        sh = raw.get("shelf_h") if isinstance(raw, dict) else None
        self.shelf_h = clamp_shelf(sh) if isinstance(sh, (int, float)) and not isinstance(sh, bool) else SHELF_H
        fresh = not sites and not hidden and not os.path.exists(self.path)
        self.hidden = hidden
        self.sites = sites
        for p in PRESETS:
            if p["id"] not in seen and p["id"] not in hidden:
                self.sites.append(dict(p, image="", preset=True, books=[]))
        if fresh:
            self.save()

    def _clean_site(self, s):
        if not isinstance(s, dict):
            return None
        url = clean_url(s.get("url", ""))
        sid = s.get("id")
        if not url or not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", sid):
            return None
        preset = sid in PRESET_IDS
        base = next((p for p in PRESETS if p["id"] == sid), None)
        books = [clean_book(b, i) for i, b in enumerate(s.get("books", []) if isinstance(s.get("books"), list) else [])][:MAX_BOOKS]
        image = s.get("image", "")
        return {"id": sid, "name": str(s.get("name") or (base or {}).get("name") or wiki_art.host_of(url))[:60], "url": url,
                "desc": str(s.get("desc", (base or {}).get("desc", "")))[:120], "image": image if isinstance(image, str) and re.fullmatch(r"[A-Za-z0-9_.-]{0,60}", image) else "",
                "preset": preset, "books": [b for b in books if b]}

    def save(self):
        try:
            os.makedirs(self.folder, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "hidden": self.hidden, "shelf_h": self.shelf_h, "sites": self.sites}, f, indent=1)
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False

    # ---- looking
    def site(self, sid):
        return next((s for s in self.sites if s["id"] == sid), None)

    def picture(self, sid):
        """The tile picture (PIL image, wiki_art.TILE_W x TILE_H) of a wiki: its own picture, else the preset's art, else a generated one."""
        site = self.site(sid)
        if site is None:
            return None
        if site["id"] in self._cache:
            return self._cache[site["id"]]
        im = None
        if site["image"]:
            try:
                with Image.open(os.path.join(self.images, site["image"])) as f:
                    im = f.convert("RGB")
                    im.load()
            except (OSError, ValueError):
                im = None
        if im is None and site["preset"]:
            im = wiki_art.preset_art(site["id"])
        if im is None:
            im = wiki_art.generated_tile(site["name"], site["url"])
        self._cache[site["id"]] = im
        return im

    # ---- changing
    def add(self, name, url, picture=None):
        """A new wiki. `picture`: a PIL image (already a tile or any picture: it is fitted), or None for a generated one. Returns the site."""
        link = clean_url(url)
        if not link:
            raise WikiError("That does not look like a web address. Try something like https://example.fandom.com")
        if len(self.sites) >= MAX_SITES:
            raise WikiError("That is a lot of wikis already. Remove one first.")
        sid = "w" + uuid.uuid4().hex[:10]
        site = {"id": sid, "name": (str(name or "").strip() or wiki_art.host_of(link) or "Wiki")[:60], "url": link, "desc": wiki_art.host_of(link), "image": "",
                "preset": False, "books": []}
        self.sites.append(site)
        self.set_picture(sid, picture if picture is not None else wiki_art.generated_tile(site["name"], link), save=False)
        self.save()
        return site

    def update(self, sid, name=None, url=None):
        site = self.site(sid)
        if site is None:
            raise WikiError("That wiki is gone.")
        if url is not None:
            link = clean_url(url)
            if not link:
                raise WikiError("That does not look like a web address.")
            site["url"] = link
            site["desc"] = wiki_art.host_of(link) if not site["preset"] else site["desc"]
        if name is not None and str(name).strip():
            site["name"] = str(name).strip()[:60]
        self._cache.pop(sid, None)
        self.save()
        return site

    def set_picture(self, sid, picture, save=True):
        """Give a wiki a picture (a PIL image: it is cropped to the tile's shape and kept as a PNG). None = back to the preset art / a generated one."""
        site = self.site(sid)
        if site is None:
            raise WikiError("That wiki is gone.")
        old = site["image"]
        if picture is None:
            site["image"] = ""
        else:
            os.makedirs(self.images, exist_ok=True)
            tile = wiki_art.fit_cover(picture) if picture.size != (wiki_art.TILE_W, wiki_art.TILE_H) else picture.convert("RGB")
            name = "%s-%s.png" % (sid, uuid.uuid4().hex[:6])
            tile.save(os.path.join(self.images, name))
            site["image"] = name
        if old and old != site["image"]:
            try:
                os.remove(os.path.join(self.images, old))
            except OSError:
                pass
        self._cache.pop(sid, None)
        if save:
            self.save()

    def remove(self, sid):
        """Take a wiki out of the grid (a preset can be brought back with restore_presets)."""
        site = self.site(sid)
        if site is None:
            return False
        self.sites.remove(site)
        if site["preset"] and sid not in self.hidden:
            self.hidden.append(sid)
        if site["image"]:
            try:
                os.remove(os.path.join(self.images, site["image"]))
            except OSError:
                pass
        self._cache.pop(sid, None)
        self.save()
        return True

    def restore_presets(self):
        """Bring the removed preset wikis back (at the end of the grid). Returns how many."""
        back = [p for p in PRESETS if p["id"] in self.hidden]
        for p in back:
            self.sites.append(dict(p, image="", preset=True, books=[]))
        self.hidden = []
        self.save()
        return len(back)

    def move(self, sid, step):
        """Move a wiki `step` places in the grid (negative = earlier)."""
        site = self.site(sid)
        if site is None:
            return False
        i = self.sites.index(site)
        j = max(0, min(len(self.sites) - 1, i + step))
        self.sites.insert(j, self.sites.pop(i))
        self.save()
        return i != j

    # ---- bookmarks
    def add_book(self, sid, title, url, colour=None, shelf_w=800):
        site = self.site(sid)
        link = clean_url(url)
        if site is None or not link:
            raise WikiError("That page cannot be bookmarked.")
        if len(site["books"]) >= MAX_BOOKS:
            raise WikiError("The shelf is full. Take a bookmark off first.")
        if any(b["url"] == link for b in site["books"]):
            raise WikiError("That page is on the shelf already.")
        book = new_book(title, link, colour, len(site["books"]))
        book["x"] = next_free_x(site["books"], book["w"], shelf_w)
        site["books"].append(book)
        self.save()
        return book

    def book(self, sid, bid):
        site = self.site(sid)
        return next((b for b in site["books"] if b["id"] == bid), None) if site else None

    def remove_book(self, sid, bid):
        site = self.site(sid)
        b = self.book(sid, bid)
        if b is None:
            return False
        site["books"].remove(b)
        self.save()
        return True
