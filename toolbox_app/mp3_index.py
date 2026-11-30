"""The MP3 player's searchable metadata index, grouping, and tag editing. No screen code in here.

 * SearchIndex: one pre-folded text per song (title, artist, album, genre, composer, year, file name), built once and
   kept up to date as songs come and go. A search is then plain "is this word in that text" over ready-made strings -
   no accent folding, no file reading and no sorting per keystroke. A search that only adds letters to the last one
   looks only at the songs the last one found, and results are cached. A search can be cancelled while it runs.
 * Grouping: albums made from the Artist, the Album name, the Folder, the Genre, the Year or the Composer.
 * write_tags: changes the tags in the music file itself (mutagen) so other players see the same."""
import re
import threading
import unicodedata
from collections import OrderedDict
from pathlib import Path

try:
    import mutagen
except ImportError:                                        # pragma: no cover - the build has it
    mutagen = None

GROUP_KINDS = (                                            # (key, label shown, what a group is called)
    ("custom", "Custom albums", "album"),
    ("artist", "Artist", "artist"),
    ("album", "Album name", "album"),
    ("folder", "Folder", "folder"),
    ("genre", "Genre", "genre"),
    ("year", "Year", "year"),
    ("composer", "Composer", "composer"),
)
AUTO_KINDS = tuple(k for k, _l, _n in GROUP_KINDS if k != "custom")
UNKNOWN = {"artist": "Unknown artist", "album": "Unknown album", "folder": "No folder", "genre": "No genre",
           "year": "Unknown year", "composer": "No composer"}
CHECK_EVERY = 2000                                          # a running search looks at the cancel flag this often


class Cancelled(Exception):
    pass


_FOLD_CACHE = {}


def fold(text):
    """Lower case, accents removed ("Café" -> "cafe"). Cached: the same artist or album name is folded only once."""
    text = str(text or "")
    got = _FOLD_CACHE.get(text)
    if got is None:
        t = unicodedata.normalize("NFKD", text).casefold()
        got = "".join(c for c in t if not unicodedata.combining(c))
        if len(_FOLD_CACHE) > 200_000:
            _FOLD_CACHE.clear()
        _FOLD_CACHE[text] = got
    return got


def words(query):
    return fold(query).split()


def haystack(track):
    """The one string a song is searched in."""
    return " ".join(fold(x) for x in (track.get("title"), track.get("artist"), track.get("album"), track.get("genre"),
                                      track.get("composer"), track.get("year") or "", Path(track.get("path", "")).name))


def year_of(value):
    m = re.search(r"(\d{4})", str(value or ""))
    return m.group(1) if m else ""


class SearchIndex:
    """path -> folded text, with a result cache. Not thread-safe for changes: change it on one thread (the screen's)
    and search from any thread (a search works on a snapshot of the paths)."""

    def __init__(self, cache_size=64):
        self.hay = {}
        self.version = 0
        self._cache = OrderedDict()
        self._cache_size = cache_size
        self._lock = threading.Lock()

    def rebuild(self, tracks):
        """tracks: dict path -> track dict (or an iterable of track dicts)."""
        items = tracks.values() if isinstance(tracks, dict) else tracks
        self.hay = {t["path"]: haystack(t) for t in items}
        self._changed()

    def update(self, track):
        self.hay[track["path"]] = haystack(track)
        self._changed()

    def update_many(self, tracks):
        for t in tracks:
            self.hay[t["path"]] = haystack(t)
        self._changed()

    def remove(self, path):
        self.hay.pop(str(path), None)
        self._changed()

    def remove_many(self, paths):
        for p in paths:
            self.hay.pop(str(p), None)
        self._changed()

    def _changed(self):
        self.version += 1
        with self._lock:
            self._cache.clear()

    def __len__(self):
        return len(self.hay)

    # ---- searching
    def search(self, query, ordered_paths, cancel=None, scope=None):
        """The paths of `ordered_paths` (a list, in the order to keep) that match every word of `query`.
        `scope` names what the list is (a cache key part, e.g. ("all", "folder")). `cancel` is a callable that returns
        True when the answer isn't wanted any more: Cancelled is raised."""
        ws = words(query)
        if not ws:
            return list(ordered_paths)
        key = (scope, " ".join(ws), self.version, len(ordered_paths))
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return list(hit)
        base = ordered_paths
        # typing on: a search for "sunr" after one for "sun" only needs the songs "sun" found
        prev = self._narrow_source(scope, ws, len(ordered_paths))
        if prev is not None:
            allowed = set(prev)
            base = [p for p in ordered_paths if p in allowed]
        hay = self.hay
        out = []
        for i, p in enumerate(base):
            if cancel is not None and i % CHECK_EVERY == 0 and cancel():
                raise Cancelled()
            h = hay.get(p)
            if h is not None and all(w in h for w in ws):
                out.append(p)
        with self._lock:
            self._cache[key] = list(out)
            while len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)
        return out

    def _narrow_source(self, scope, ws, size):
        """The cached result of the longest earlier query that this one extends (same words + more letters)."""
        best = None
        with self._lock:
            for (sc, q, ver, n), res in self._cache.items():
                if sc != scope or ver != self.version or n != size:
                    continue
                old = q.split()
                if len(old) <= len(ws) and all(any(w.startswith(o) for w in ws) for o in old) and \
                        (best is None or len(q) > len(best[0])):
                    # every old word must still be contained in the new query's words (as their start)
                    best = (q, res)
        return best[1] if best else None


# ================================================================ grouping: albums from a tag
def group_key(track, kind):
    """The group a song belongs to for this kind (a plain string; '' = none)."""
    if kind == "artist":
        return track.get("artist") or ""
    if kind == "album":
        return track.get("album") or ""
    if kind == "folder":
        return str(Path(track.get("path", "")).parent)
    if kind == "genre":
        return track.get("genre") or ""
    if kind == "year":
        return year_of(track.get("year"))
    if kind == "composer":
        return track.get("composer") or ""
    raise ValueError(kind)


def group_label(kind, key):
    if not key:
        return UNKNOWN.get(kind, "")
    if kind == "folder":
        p = Path(key)
        return p.name or key
    return key


def build_groups(tracks, kind):
    """[(key, label, count)] sorted by name (the 'no value' group last). tracks: iterable of track dicts."""
    counts = {}
    for t in tracks:
        k = group_key(t, kind)
        counts[k] = counts.get(k, 0) + 1
    rows = [(k, group_label(kind, k), n) for k, n in counts.items()]
    rows.sort(key=lambda r: (r[0] == "", fold(r[1]) if kind != "year" else r[1]))
    if kind == "year":                                      # newest year first
        rows.sort(key=lambda r: (r[0] == "", -(int(r[0]) if r[0] else 0)))
    return rows


def group_tracks(tracks, kind, key):
    return [t for t in tracks if group_key(t, kind) == key]


# ================================================================ editing the tags in the file
EDIT_FIELDS = (("title", "Title"), ("artist", "Artist"), ("album", "Album"), ("genre", "Genre"),
               ("composer", "Composer"), ("year", "Year"), ("track", "Track number"), ("disc", "Disc number"))
_EASY = {"title": "title", "artist": "artist", "album": "album", "genre": "genre", "composer": "composer",
         "year": "date", "track": "tracknumber", "disc": "discnumber"}


class TagError(Exception):
    """A problem the person can understand."""


def read_extra(path):
    """{"genre", "composer", "year"} read from the file (best effort, never raises)."""
    out = {"genre": "", "composer": "", "year": ""}
    if mutagen is None:
        return out
    try:
        f = mutagen.File(path, easy=True)
        if f is not None:
            for key, tag in (("genre", "genre"), ("composer", "composer")):
                v = f.get(tag)
                if v:
                    out[key] = re.sub(r"\s+", " ", str(v[0])).strip()[:120]
            v = f.get("date") or f.get("originaldate")
            if v:
                out["year"] = year_of(v[0])
    except Exception:                                       # noqa: BLE001
        pass
    return out


def write_tags(path, changes):
    """Write the fields in `changes` (names from EDIT_FIELDS, '' removes the tag) into the file. Raises TagError."""
    if mutagen is None:
        raise TagError("Editing tags needs the 'mutagen' library, which isn't available in this build.")
    unknown = [k for k in changes if k not in _EASY]
    if unknown:
        raise TagError("Unknown field: " + ", ".join(unknown))
    p = Path(path)
    if not p.is_file():
        raise TagError("That file isn't there any more.")
    try:
        f = mutagen.File(p, easy=True)
    except Exception as e:                                  # noqa: BLE001
        raise TagError(f"Toolbox can't read the tags of {p.name} ({e.__class__.__name__}).") from None
    if f is None:
        raise TagError(f"{p.name} is a kind of file whose tags Toolbox can't edit.")
    try:
        for key, value in changes.items():
            tag = _EASY[key]
            value = str(value).strip()
            if value:
                f[tag] = [value]
            elif tag in f:
                del f[tag]
        f.save()
    except PermissionError:
        raise TagError(f"{p.name} can't be changed right now (is it read-only or open in another program?).") from None
    except Exception as e:                                  # noqa: BLE001 - mutagen has many exception types
        raise TagError(f"The tags of {p.name} couldn't be saved ({e.__class__.__name__}: {e}).") from None
    return True


def apply_to_track(track, changes):
    """Put the changed fields in the library's track dict too (numbers become numbers)."""
    for key, value in changes.items():
        value = str(value).strip()
        if key in ("track", "disc"):
            m = re.match(r"\d+", value)
            track[key] = int(m.group()) if m else 0
            track["numbered"] = True
        elif key == "year":
            track["year"] = year_of(value)
        else:
            track[key] = value[:120] or (Path(track["path"]).stem if key == "title" else "")
