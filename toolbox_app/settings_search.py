"""The search box at the top of Settings: type "startup", "language" or "notifications" and jump to the setting.
This file only decides what matches and in which order; settings.py collects the texts and does the jumping."""
import re

# A word people type -> other words that mean the same in the settings texts.
SYNONYMS = {
    "startup": ("start", "login", "log in", "boot", "autostart", "launch"),
    "notifications": ("notification", "notify", "alert", "alerts", "toast"),
    "language": ("translation", "translate", "locale", "english", "dutch", "deutsch"),
    "theme": ("dark", "light", "colour", "color", "scheme", "accent", "appearance"),
    "dark": ("night", "theme", "automatic", "sunset"),
    "snow": ("winter", "december", "christmas", "falling"),
    "season": ("seasons", "winter", "spring", "summer", "autumn", "scheme"),
    "sound": ("audio", "jingle", "volume", "music"),
    "update": ("updates", "upgrade", "version", "rollback", "revert"),
    "backup": ("export", "import", "restore", "data"),
    "tray": ("background", "hidden", "notification area"),
    "text": ("font", "size", "bigger", "larger"),
    "font": ("text", "size"),
    "contrast": ("accessibility", "visibility", "colour"),
    "accessibility": ("contrast", "motion", "keyboard", "larger text", "animations"),
    "animation": ("animations", "motion", "intro", "effects"),
    "keyboard": ("tab", "shortcut", "focus"),
    "crash": ("safe mode", "repair", "troubleshooting"),
    "repair": ("fix", "corrupted", "missing", "troubleshooting"),
    "fix": ("repair", "safe mode", "troubleshooting"),
    "privacy": ("data", "clear", "delete"),
    "key": ("api", "token"),
    "rollback": ("previous version", "go back", "revert", "roll back", "older version"),
    "revert": ("previous version", "go back", "rollback"),
    "safe": ("safe mode",),
    "queue": ("jobs", "background"),
    "jobs": ("queue", "background"),
}


def normalize(text):
    """Lower case with everything that isn't a letter or digit removed: "Start-up" and "start up" both become "startup"."""
    return re.sub(r"[\W_]+", "", str(text or "").lower())


def words(query):
    return [w for w in re.split(r"\s+", str(query or "").strip().lower()) if w]


def _hit(word, norm_text, raw_text):
    """Does this word (or one of its synonyms) occur in the text?"""
    nw = normalize(word)
    if not nw:
        return True
    if nw in norm_text:
        return True
    if nw.endswith("s") and len(nw) > 3 and nw[:-1] in norm_text:
        return True
    for alt in SYNONYMS.get(word, ()) + SYNONYMS.get(word.rstrip("s"), ()):
        if normalize(alt) in norm_text:
            return True
    return False


def score(query, title, text="", page=""):
    """0 = no match; higher = a better match. Every word of the query must be found (in the title, the explaining text
    or the page name)."""
    ws = words(query)
    if not ws:
        return 0
    nt, nx, npg = normalize(title), normalize(text), normalize(page)
    total = 0
    for w in ws:
        nw = normalize(w)
        if _hit(w, nt, title):
            s = 100 + (40 if nt.startswith(nw) else 0) + (20 if re.search(r"\b" + re.escape(w), str(title).lower()) else 0)
        elif _hit(w, nx, text):
            s = 40
        elif _hit(w, npg, page):
            s = 15
        else:
            return 0
        total += s
    return total


def search(entries, query, limit=10):
    """entries: dicts with 'page', 'page_title', 'title' and 'text'. The best matches first, one per title."""
    scored = []
    seen = set()
    for e in entries:
        s = score(query, e["title"], e.get("text", ""), e.get("page_title", ""))
        if e.get("is_page"):
            s = s + 5 if s else 0
        if not s:
            continue
        key = (e["page"], e["title"])
        if key in seen:
            continue
        seen.add(key)
        scored.append((-s, len(scored), e))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [e for _s, _i, e in scored[:limit]]
