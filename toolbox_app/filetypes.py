"""The kinds of file Toolbox can be the default program for, and the icon each kind gets in Explorer.

Every kind has its own colour and picture (PDF: red page with text lines, video: orange with a play button, ...) so
files of different kinds are easy to tell apart. The icons are drawn here (no image files to ship) and written as .ico
files into Toolbox's data folder, which is what the registered file types point at. No tkinter in here."""
from pathlib import Path

from toolbox_app import core

ICON_VERSION = 1                                            # bump when the drawings change (new file names)
ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

IMAGE_ASSOC = (".png", ".jpg", ".jpeg", ".jfif", ".bmp", ".webp", ".tif", ".tiff", ".ico", ".heic", ".heif", ".avif")
VIDEO_ASSOC = (".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".m4v", ".mpg", ".mpeg", ".flv", ".3gp", ".ogv")
AUDIO_ASSOC = (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma")
# only files that are meant to be read: never scripts or web pages (double-clicking a .bat must still run it)
TEXT_ASSOC = (".txt", ".log", ".md", ".markdown", ".json", ".ini", ".cfg", ".conf", ".yml", ".yaml", ".toml", ".srt",
              ".vtt", ".nfo", ".lrc", ".properties")

# archives Toolbox's explorer opens (never .jar / .apk / .exe: double-clicking those must keep doing what it does now)
ARCHIVE_ASSOC = (".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".tbz2", ".txz", ".zst", ".lzh", ".cab", ".iso", ".cpio", ".wim")

# id -> (label, program id, extensions, what opens it, colour, darker colour, glyph, short label for the icon)
GROUPS = {
    "image": ("Pictures", "Toolbox.Image", IMAGE_ASSOC, "view", "#2fb170", "#17794a", "picture", "IMG"),
    "gif": ("GIFs", "Toolbox.Gif", (".gif",), "view", "#e0448f", "#a02a63", "loop", "GIF"),
    "video": ("Videos", "Toolbox.Video", VIDEO_ASSOC, "view", "#f08a24", "#b05a0c", "play", "VID"),
    "audio": ("Sound", "Toolbox.Audio", AUDIO_ASSOC, "view", "#3b82f6", "#1f4fb0", "note", "AUD"),
    "text": ("Text files", "Toolbox.Text", TEXT_ASSOC, "view", "#8a94a6", "#556072", "lines", "TXT"),
    "pdf": ("PDF documents", "Toolbox.PDF", (".pdf",), "PDF Editor", "#e53935", "#a01d1a", "doc", "PDF"),
    "epub": ("EPUB books", "Toolbox.EPUB", (".epub",), "Book reader", "#14b8a6", "#0b766b", "book", "EPUB"),
    "docx": ("Word documents", "Toolbox.Docx", (".docx", ".doc"), "PDF Editor", "#2b6cc4", "#1a438a", "doc", "DOCX"),
    "archive": ("Archives", "Toolbox.Archive", ARCHIVE_ASSOC, "view", "#d49a1a", "#8a5f0a", "zip", "ZIP"),
    "model": ("3D models", "Toolbox.Model", (".obj", ".stl", ".ply", ".off", ".3mf", ".gltf", ".glb", ".dxf", ".dwg", ".step", ".stp"), "view", "#06b6d4", "#0e7490", "cube", "3D"),
    "database": ("Databases", "Toolbox.Database", (".sqlite", ".sqlite3", ".db3", ".s3db"), "view", "#64748b", "#334155", "cylinder", "DB"),
    "cursor": ("Cursors", "Toolbox.Cursor", (".cur",), "view", "#84cc16", "#4d7c0f", "picture", "CUR"),     # registered with the pictures; its icon is the cursor itself
    "lock": ("Locked files", "Toolbox.LockedFile", (".tbxlock",), "lock", "#8b5cf6", "#5b34b8", "padlock", "LOCK"),
}
EXTRA_REGISTERED = ("cursor",)                                                                     # registered together with "image" (no button of their own)
ORDER = ("image", "gif", "video", "audio", "text", "pdf", "epub", "docx", "archive")             # the ones with a button in Settings
LABELS = {k: v[0] for k, v in GROUPS.items()}


def group_of(path):
    """The kind of file `path` is, as a group id (or None)."""
    ext = Path(str(path)).suffix.lower()
    for gid, g in GROUPS.items():
        if ext in g[2]:
            return gid
    return None


def extensions(gid):
    return GROUPS[gid][2]


def progid(gid):
    return GROUPS[gid][1]


def uses_viewer(gid):
    return GROUPS[gid][3] == "view"


def _rgb(hexcolor):
    h = hexcolor.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- drawing (everything in 0..1 units, drawn big and shrunk)
def _glyph(d, S, kind, white=(255, 255, 255, 255)):
    w = max(2, int(.045 * S))
    if kind == "play":
        d.polygon([(.40 * S, .32 * S), (.40 * S, .68 * S), (.68 * S, .50 * S)], fill=white)
    elif kind == "picture":
        d.ellipse([.34 * S, .28 * S, .44 * S, .38 * S], fill=white)
        d.polygon([(.28 * S, .70 * S), (.45 * S, .45 * S), (.55 * S, .60 * S), (.62 * S, .52 * S), (.72 * S, .70 * S)],
                  fill=white)
    elif kind == "loop":
        d.arc([.31 * S, .30 * S, .69 * S, .68 * S], start=40, end=330, fill=white, width=int(w * 1.6))
        d.polygon([(.63 * S, .30 * S), (.74 * S, .36 * S), (.63 * S, .43 * S)], fill=white)
    elif kind == "note":
        d.ellipse([.31 * S, .56 * S, .45 * S, .68 * S], fill=white)
        d.ellipse([.52 * S, .50 * S, .66 * S, .62 * S], fill=white)
        d.rectangle([.43 * S, .30 * S, .47 * S, .62 * S], fill=white)
        d.rectangle([.64 * S, .24 * S, .68 * S, .56 * S], fill=white)
        d.polygon([(.43 * S, .30 * S), (.68 * S, .24 * S), (.68 * S, .33 * S), (.43 * S, .39 * S)], fill=white)
    elif kind in ("lines", "doc"):
        n = 5 if kind == "doc" else 6
        top = .27 if kind == "doc" else .24
        for i in range(n):
            y = (top + i * .085) * S
            end = .70 if i % 3 != 2 else .60
            d.rounded_rectangle([.30 * S, y, end * S, y + .035 * S], radius=int(.015 * S), fill=white)
    elif kind == "book":
        d.polygon([(.30 * S, .30 * S), (.49 * S, .34 * S), (.49 * S, .72 * S), (.30 * S, .68 * S)], fill=white)
        d.polygon([(.70 * S, .30 * S), (.51 * S, .34 * S), (.51 * S, .72 * S), (.70 * S, .68 * S)], fill=white)
    elif kind == "zip":                                       # a zipper down the middle of the page
        for i in range(8):
            y = (.20 + i * .068) * S
            x = (.47 if i % 2 == 0 else .52) * S
            d.rectangle([x, y, x + .04 * S, y + .045 * S], fill=white)
        d.rounded_rectangle([.45 * S, .60 * S, .56 * S, .70 * S], radius=int(.02 * S), fill=white)
    elif kind == "cube":
        d.polygon([(.50 * S, .22 * S), (.70 * S, .33 * S), (.50 * S, .44 * S), (.30 * S, .33 * S)], fill=white)
        d.polygon([(.30 * S, .38 * S), (.47 * S, .48 * S), (.47 * S, .68 * S), (.30 * S, .58 * S)], fill=white)
        d.polygon([(.70 * S, .38 * S), (.53 * S, .48 * S), (.53 * S, .68 * S), (.70 * S, .58 * S)], fill=white)
    elif kind == "cylinder":
        d.ellipse([.33 * S, .24 * S, .67 * S, .36 * S], fill=white)
        for y in (.31, .43, .55):
            d.arc([.33 * S, y * S, .67 * S, (y + .12) * S], start=0, end=180, fill=white, width=int(w * 1.3))
        d.rectangle([.33 * S, .30 * S, .35 * S, .60 * S], fill=white)
        d.rectangle([.65 * S, .30 * S, .67 * S, .60 * S], fill=white)
    elif kind == "padlock":
        d.arc([.38 * S, .26 * S, .62 * S, .50 * S], start=180, end=360, fill=white, width=int(w * 1.4))
        d.rounded_rectangle([.34 * S, .44 * S, .66 * S, .70 * S], radius=int(.03 * S), fill=white)


_ICONS = {}


def make_icon(gid, size=256):
    """The icon of one kind of file as a PIL image (RGBA). Each one is drawn once and kept (Settings shows them all when it opens)."""
    key = (gid, size)
    if key not in _ICONS:
        _ICONS[key] = _draw_icon(gid, size)
    return _ICONS[key].copy()


def warm_icons(size=30):
    """Draw the icons Settings shows ahead of time (called from a background thread a little after start-up)."""
    for gid in GROUPS:
        try:
            make_icon(gid, size)
        except Exception:                                    # noqa: BLE001 - only a head start
            pass


def _draw_icon(gid, size=256):
    from PIL import Image, ImageDraw
    label, _pid, _exts, _how, base, dark, glyph, short = GROUPS[gid]
    S = 1024
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    base_rgb, dark_rgb = _rgb(base) + (255,), _rgb(dark) + (255,)
    x0, y0, x1, y1, fold = .17 * S, .05 * S, .83 * S, .95 * S, .26 * S
    # page with the top right corner cut off
    d.polygon([(x0 + .05 * S, y0), (x1 - fold, y0), (x1, y0 + fold), (x1, y1 - .05 * S), (x1 - .05 * S, y1),
               (x0 + .05 * S, y1), (x0, y1 - .05 * S), (x0, y0 + .05 * S)], fill=base_rgb)
    d.pieslice([x0, y0, x0 + .1 * S, y0 + .1 * S], 180, 270, fill=base_rgb)
    d.pieslice([x0, y1 - .1 * S, x0 + .1 * S, y1], 90, 180, fill=base_rgb)
    d.pieslice([x1 - .1 * S, y1 - .1 * S, x1, y1], 0, 90, fill=base_rgb)
    d.polygon([(x1 - fold, y0), (x1, y0 + fold), (x1 - fold, y0 + fold)], fill=dark_rgb)
    _glyph(d, S, glyph)
    # the label band along the bottom
    band = [x0, .74 * S, x1, y1 - .05 * S]
    d.rectangle(band, fill=dark_rgb)
    d.pieslice([x0, y1 - .1 * S, x0 + .1 * S, y1], 90, 180, fill=dark_rgb)
    d.pieslice([x1 - .1 * S, y1 - .1 * S, x1, y1], 0, 90, fill=dark_rgb)
    d.rectangle([x0 + .05 * S, y1 - .05 * S, x1 - .05 * S, y1], fill=dark_rgb)
    from toolbox_app.menu import _load_font
    font = _load_font(int(.115 * S))
    d.text(((x0 + x1) / 2, (.74 * S + y1) / 2 + .01 * S), short, fill=(255, 255, 255, 255), font=font, anchor="mm")
    return img.resize((size, size), Image.LANCZOS)


def icon_folder():
    return Path(core.DATA_DIR) / "filetype_icons"


def icon_path(gid):
    return icon_folder() / f"{gid}-v{ICON_VERSION}.ico"


def ensure_icon(gid):
    """The path of the .ico for this kind (drawn now if it isn't there yet). Returns None if it can't be made."""
    path = icon_path(gid)
    if path.is_file() and path.stat().st_size > 100:
        return str(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        make_icon(gid, 256).save(path, format="ICO", sizes=ICON_SIZES)
        return str(path)
    except Exception:                                         # noqa: BLE001 - the program icon is the fallback
        return None
