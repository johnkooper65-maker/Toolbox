"""Android-style layout of the main menu: tiles, folders and widgets sit on a grid of cells, with empty cells between
them. Everything here is plain data and arithmetic (no windows), so it can be tested on its own.

The saved state lives in the menu's `custom` dict:
  custom["place"]    {key: [row, col]}            where each tile / folder / widget wants to be
  custom["folders"]  [{"id", "name", "icon", "keys": [tool ids], "open": bool}]
  custom["widgets"]  [{"id", "kind"}]
A key is a tool id, "folder:<id>" or "widget:<id>". A place that no longer fits (the window got narrower) is only a
preference: the item sits in the first free spot meanwhile and goes back when there is room again."""
import itertools
import time

FOLDER = "folder:"
WIDGET = "widget:"
MAX_NAME = 40
DEFAULT_FOLDER_NAME = "Folder"
MAX_WIDGETS = 16

# kind -> (title, (cells wide, cells high), one-line description)
WIDGET_KINDS = {
    "nowplaying": ("Now playing", (2, 1), "The song playing in Spotify or the MP3 Player, with its album picture and previous, play / pause and next."),
    "wishlist": ("Steam wishlist deals", (2, 2), "Games from your wishlist where a key is cheaper than Steam."),
    "events": ("Upcoming events", (2, 2), "Your next scheduled tasks and reminders."),
    "jobs": ("Current jobs", (2, 2), "What is running and waiting in the job queue."),
    "clock": ("Clock and stopwatch", (2, 1), "The time, and a stopwatch you can start and stop right here."),
    "recent": ("Quick launch", (2, 1), "The tools you opened last, one click away."),
    "calendar": ("Calendar", (3, 2), "The month with a dot on every day that has a reminder, scheduled task or countdown."),
    "steamnow": ("Steam game", (2, 1), "The Steam game you are in right now and for how long."),
    "battery": ("Battery and power plan", (2, 1), "Battery level, charging state and the Windows power plan, with a button to switch plan."),
    "dice": ("Dice and coin", (2, 1), "Roll a d6, d20 or d100 or flip a coin."),
    "downloads": ("Downloads", (2, 2), "Your 5 newest downloads. Click one to open it, or drag it out to a folder or a chat."),
    "countdown": ("Countdowns", (2, 2), "Days left until a game release, a birthday or any date you add."),
    "quote": ("Quote or fact of the day", (2, 2), "A fresh quote or fact every day, read from a free site that needs no key."),
}


def is_folder_key(key):
    return str(key).startswith(FOLDER)


def is_widget_key(key):
    return str(key).startswith(WIDGET)


def folder_id(key):
    return str(key)[len(FOLDER):]


def widget_id(key):
    return str(key)[len(WIDGET):]


# the sizes a widget can be given from its right-click menu: label -> (cells wide, cells high)
WIDGET_SIZES = {"Small": (2, 1), "Medium": (2, 2), "Wide": (4, 1), "Large": (4, 2), "Tall": (2, 3), "Huge": (4, 3)}
MAX_WIDGET_W, MAX_WIDGET_H = 6, 4


def clean_size(size):
    """A saved size as (w, h), or None when it is missing or not a sensible size."""
    try:
        w, h = size
        w, h = int(w), int(h)
    except (TypeError, ValueError):
        return None
    if 1 <= w <= MAX_WIDGET_W and 1 <= h <= MAX_WIDGET_H:
        return w, h
    return None


def widget_size(kind, cols=99, size=None):
    """(cells wide, cells high) of a widget (its own size when it was resized), never wider than the grid."""
    w, h = clean_size(size) or WIDGET_KINDS.get(kind, ("", (2, 1), ""))[1]
    return max(1, min(w, cols)), h


def set_widget_size(custom, wid, w, h):
    """Resize a widget. Returns False for an unknown widget or a size that is not allowed."""
    new = clean_size((w, h))
    lst = widgets(custom)
    entry = next((x for x in lst if x["id"] == wid), None)
    if entry is None or new is None:
        return False
    if new == WIDGET_KINDS[entry["kind"]][1]:
        entry.pop("size", None)                       # the normal size is not saved
    else:
        entry["size"] = list(new)
    custom["widgets"] = lst
    return True


# ---------------------------------------------------------------- placing
def resolve(items, place, cols):
    """Work out where every item goes.
    items: [(key, cells wide, cells high)] in the default order; place: {key: (row, col)} preferences; cols: grid width.
    Returns ({key: (row, col)}, number of rows used). An item takes its preferred spot when that is free and inside
    the grid; the others take the first free spot (scanning left to right, top to bottom) in default order."""
    cols = max(1, int(cols))
    sizes = {k: (max(1, min(w, cols)), max(1, h)) for k, w, h in items}
    order = {k: n for n, (k, _w, _h) in enumerate(items)}
    occ = set()
    done = {}

    def fits(row, col, w, h):
        if row < 0 or col < 0 or col + w > cols:
            return False
        return all((r, c) not in occ for r in range(row, row + h) for c in range(col, col + w))

    def take(key, row, col):
        w, h = sizes[key]
        for r in range(row, row + h):
            for c in range(col, col + w):
                occ.add((r, c))
        done[key] = (row, col)

    wanted = []
    for key in sizes:
        p = place.get(key) if isinstance(place, dict) else None
        if isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in p):
            wanted.append((p[0], p[1], order[key], key))
    wanted.sort()
    rest = []
    placed_keys = set()
    for row, col, _n, key in wanted:
        w, h = sizes[key]
        if fits(row, col, w, h):
            take(key, row, col)
            placed_keys.add(key)
    for key, _w, _h in items:
        if key not in placed_keys:
            rest.append(key)
    for key in rest:
        w, h = sizes[key]
        row = 0
        while True:
            hit = next((c for c in range(0, cols - w + 1) if fits(row, c, w, h)), None)
            if hit is not None:
                take(key, row, hit)
                break
            row += 1
    rows = max((r + sizes[k][1] for k, (r, _c) in done.items()), default=0)
    return done, rows


def occupancy(resolved, items):
    """{(row, col): key} for every cell an item covers."""
    sizes = {k: (w, h) for k, w, h in items}
    out = {}
    for key, (row, col) in resolved.items():
        w, h = sizes[key]
        for r in range(row, row + h):
            for c in range(col, col + w):
                out[(r, c)] = key
    return out


def fits_at(occ, row, col, w, h, cols, ignore=None):
    """Can a w x h item sit at (row, col)? Cells held by `ignore` count as free."""
    if row < 0 or col < 0 or col + w > cols:
        return False
    return all(occ.get((r, c)) in (None, ignore) for r in range(row, row + h) for c in range(col, col + w))


def cell_at(x, y, x0, y0, cell_w, cell_h, cols):
    """The (row, col) under the point (x, y), or None outside the grid."""
    if cell_w <= 0 or cell_h <= 0:
        return None
    col = int((x - x0) // cell_w)
    row = int((y - y0) // cell_h)
    if x < x0 or y < y0 or col < 0 or col >= cols or row < 0:
        return None
    return row, col


def zone(x, y, left, top, right, bottom):
    """'center' when the point is in the middle half of the box, else 'edge'."""
    w, h = right - left, bottom - top
    if w <= 0 or h <= 0:
        return "edge"
    inner = left + w * 0.25 <= x <= right - w * 0.25 and top + h * 0.25 <= y <= bottom - h * 0.25
    return "center" if inner else "edge"


# ---------------------------------------------------------------- the saved state
def _clean_name(text, default=DEFAULT_FOLDER_NAME):
    text = " ".join(str(text or "").split())[:MAX_NAME]
    return text or default


def folders(custom):
    """The saved folders as a clean list (bad data is dropped). A tool can be in one folder only."""
    raw = custom.get("folders")
    out, seen = [], set()
    if not isinstance(raw, list):
        return out
    ids = set()
    for f in raw:
        if not isinstance(f, dict) or not isinstance(f.get("id"), str) or not f["id"] or f["id"] in ids:
            continue
        keys = []
        for k in f.get("keys") if isinstance(f.get("keys"), list) else []:
            if isinstance(k, str) and k and k not in seen and not is_folder_key(k) and not is_widget_key(k):
                keys.append(k)
                seen.add(k)
        ids.add(f["id"])
        out.append({"id": f["id"], "name": _clean_name(f.get("name")), "icon": f.get("icon") if isinstance(f.get("icon"), str) else "",
                    "keys": keys, "open": f.get("open", True) is not False,
                    "color": f.get("color") if f.get("color") in FOLDER_COLORS else ""})
    return out


# folder colours: name -> (top, bottom) of the folder tile's gradient. "" (not in the list) = the usual grey-blue.
FOLDER_COLORS = {"Blue": ("#60a5fa", "#1d4ed8"), "Green": ("#4ade80", "#15803d"), "Red": ("#f87171", "#b91c1c"),
                 "Orange": ("#fb923c", "#c2410c"), "Yellow": ("#facc15", "#a16207"), "Purple": ("#c084fc", "#7e22ce"),
                 "Pink": ("#f472b6", "#be185d"), "Teal": ("#2dd4bf", "#0f766e"), "Grey": ("#cbd5e1", "#64748b")}
DEFAULT_FOLDER_COLORS = ("#94a3b8", "#475569")


def folder_colors(name):
    return FOLDER_COLORS.get(name, DEFAULT_FOLDER_COLORS)


def set_folder_color(custom, fid, name):
    """Give a folder a colour (a name from FOLDER_COLORS; anything else puts the usual colour back)."""
    lst = folders(custom)
    f = next((f for f in lst if f["id"] == fid), None)
    if f is None:
        return False
    f["color"] = name if name in FOLDER_COLORS else ""
    save_folders(custom, lst)
    return True


def save_folders(custom, lst):
    custom["folders"] = [dict(f) for f in lst]


def folder_by_id(custom, fid):
    return next((f for f in folders(custom) if f["id"] == fid), None)


def folder_of(custom, key):
    """The folder a tool is in, or None."""
    return next((f for f in folders(custom) if key in f["keys"]), None)


def new_id(prefix, taken):
    taken = set(taken)
    for n in itertools.count(1):
        cand = f"{prefix}{int(time.time()) % 100000}{n}"
        if cand not in taken:
            return cand


def _drop_place(custom, key):
    place = custom.get("place")
    if isinstance(place, dict):
        place.pop(key, None)


def make_folder(custom, dragged, target, name=DEFAULT_FOLDER_NAME):
    """Drop tile `dragged` on tile `target`: a new folder takes the target's place and holds both. Returns the folder id."""
    if dragged == target or is_folder_key(dragged) or is_folder_key(target) or is_widget_key(dragged) or is_widget_key(target):
        return None
    lst = folders(custom)
    if any(dragged in f["keys"] or target in f["keys"] for f in lst):
        return None
    fid = new_id("f", [f["id"] for f in lst])
    lst.append({"id": fid, "name": _clean_name(name), "icon": "", "keys": [target, dragged], "open": True})
    place = custom.setdefault("place", {})
    if not isinstance(place, dict):
        place = custom["place"] = {}
    where = place.get(target)
    place.pop(target, None)
    place.pop(dragged, None)
    if where is not None:
        place[FOLDER + fid] = where
    save_folders(custom, lst)
    return fid


def add_to_folder(custom, fid, key):
    """Put a tile into an existing folder (it leaves its place on the grid)."""
    if is_folder_key(key) or is_widget_key(key):
        return False
    lst = folders(custom)
    for f in lst:
        if key in f["keys"]:
            return f["id"] == fid
    target = next((f for f in lst if f["id"] == fid), None)
    if target is None:
        return False
    target["keys"].append(key)
    _drop_place(custom, key)
    save_folders(custom, lst)
    return True


def remove_from_folder(custom, key, place=None):
    """Take a tile out of its folder and back onto the grid at `place` (row, col), or the first free spot. A folder left
    with fewer than two tools is dissolved: the last tool takes the folder's place. Returns True if something changed."""
    lst = folders(custom)
    f = next((f for f in lst if key in f["keys"]), None)
    if f is None:
        return False
    f["keys"].remove(key)
    pl = custom.setdefault("place", {})
    if not isinstance(pl, dict):
        pl = custom["place"] = {}
    if place is not None:
        pl[key] = list(place)
    if len(f["keys"]) < 2:
        where = pl.pop(FOLDER + f["id"], None)
        for k in f["keys"]:
            if where is not None:
                pl[k] = list(where)
        lst = [x for x in lst if x["id"] != f["id"]]
    save_folders(custom, lst)
    return True


def disband(custom, fid):
    """Break a folder up: its tools go back on the grid (the first one where the folder was)."""
    lst = folders(custom)
    f = next((f for f in lst if f["id"] == fid), None)
    if f is None:
        return False
    pl = custom.setdefault("place", {})
    if not isinstance(pl, dict):
        pl = custom["place"] = {}
    where = pl.pop(FOLDER + fid, None)
    if where is not None and f["keys"]:
        pl[f["keys"][0]] = list(where)
    save_folders(custom, [x for x in lst if x["id"] != fid])
    return True


def rename_folder(custom, fid, name):
    lst = folders(custom)
    f = next((f for f in lst if f["id"] == fid), None)
    if f is None:
        return False
    f["name"] = _clean_name(name, f["name"])
    save_folders(custom, lst)
    return True


def set_folder_icon(custom, fid, path):
    lst = folders(custom)
    f = next((f for f in lst if f["id"] == fid), None)
    if f is None:
        return False
    f["icon"] = path or ""
    save_folders(custom, lst)
    return True


def set_folder_open(custom, fid, is_open):
    lst = folders(custom)
    f = next((f for f in lst if f["id"] == fid), None)
    if f is None:
        return False
    f["open"] = bool(is_open)
    save_folders(custom, lst)
    return True


def reorder_in_folder(custom, fid, keys):
    """Give a folder's tools a new order (only keys it already holds are kept; any it holds that are missing go last)."""
    lst = folders(custom)
    f = next((f for f in lst if f["id"] == fid), None)
    if f is None:
        return False
    keep = [k for k in keys if k in f["keys"]]
    f["keys"] = keep + [k for k in f["keys"] if k not in keep]
    save_folders(custom, lst)
    return True


def widgets(custom):
    raw = custom.get("widgets")
    out, ids = [], set()
    if not isinstance(raw, list):
        return out
    for w in raw:
        if isinstance(w, dict) and isinstance(w.get("id"), str) and w["id"] and w["id"] not in ids and w.get("kind") in WIDGET_KINDS:
            ids.add(w["id"])
            item = {"id": w["id"], "kind": w["kind"]}
            if clean_size(w.get("size")):
                item["size"] = list(clean_size(w.get("size")))
            out.append(item)
    return out[:MAX_WIDGETS]


def add_widget(custom, kind):
    """Add a widget; it goes in the first free spot. Returns its id, or None (unknown kind, or too many)."""
    if kind not in WIDGET_KINDS:
        return None
    lst = widgets(custom)
    if len(lst) >= MAX_WIDGETS:
        return None
    wid = new_id("w", [w["id"] for w in lst])
    lst.append({"id": wid, "kind": kind})
    custom["widgets"] = lst
    return wid


def remove_widget(custom, wid):
    lst = widgets(custom)
    if not any(w["id"] == wid for w in lst):
        return False
    custom["widgets"] = [w for w in lst if w["id"] != wid]
    _drop_place(custom, WIDGET + wid)
    return True


def move(custom, key, row, col):
    pl = custom.setdefault("place", {})
    if not isinstance(pl, dict):
        pl = custom["place"] = {}
    pl[key] = [int(row), int(col)]


def swap(custom, a, b, resolved):
    """Two items of the same size trade places (`resolved` is the current {key: (row, col)})."""
    pa, pb = resolved.get(a), resolved.get(b)
    if pa is None or pb is None:
        return False
    move(custom, a, *pb)
    move(custom, b, *pa)
    return True


def clean_places(custom, valid_keys):
    """Forget places of things that no longer exist (an uninstalled tool, a deleted folder)."""
    pl = custom.get("place")
    if not isinstance(pl, dict):
        return
    for k in [k for k in pl if k not in valid_keys]:
        del pl[k]
    for k in [k for k, v in pl.items() if not (isinstance(v, (list, tuple)) and len(v) == 2)]:
        del pl[k]


def freeze(custom, resolved):
    """Remember where everything is right now (the first time the person moves something), so nothing else jumps."""
    pl = custom.setdefault("place", {})
    if not isinstance(pl, dict):
        pl = custom["place"] = {}
    for k, (r, c) in resolved.items():
        pl[k] = [int(r), int(c)]
