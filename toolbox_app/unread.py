"""The little round 'unread' dot (a small picture, so it can sit in a list or a tile)."""
DOT_COLOR = "#e5484d"
_cache = {}


def _make(size, color):
    from PIL import Image, ImageDraw, ImageTk
    big = size * 4
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if color:
        pad = big // 6
        ImageDraw.Draw(im).ellipse((pad, pad, big - pad - 1, big - pad - 1), fill=color)
    return ImageTk.PhotoImage(im.resize((size, size), Image.LANCZOS))


def dot(root, size=14, color=DOT_COLOR):
    """A PhotoImage with the dot. Keep using the same one: it is cached per window."""
    key = (str(root), size, color)
    if key not in _cache:
        _cache[key] = _make(size, color)
    return _cache[key]


def blank(root, size=14):
    """An empty picture of the same size, so rows without a dot line up with rows that have one."""
    key = (str(root), size, None)
    if key not in _cache:
        _cache[key] = _make(size, None)
    return _cache[key]
