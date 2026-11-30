"""Patch notes: every release of Toolbox on GitHub with the notes that were written for it, so people can read what
was added over time without going to GitHub.  The notes are the release text (release_notes.txt of each version).
The last list that was downloaded is kept, so it can still be read offline."""
import json
import re
import time

import requests

from toolbox_app.about import UPDATE_REPO
from toolbox_app.core import DATA_DIR
from toolbox_app.update import API, configured, parse_version

CACHE_PATH = DATA_DIR / "patch_notes.json"
PAGE_SIZE = 100
MAX_PAGES = 5
EMPTY_NOTE = "No notes were written for this version."


class PatchNotesError(Exception):
    pass


def parse_release(item):
    """One GitHub release (as the API gives it) -> {"tag", "title", "date", "body", "url"}, or None to skip it."""
    if not isinstance(item, dict) or item.get("draft"):
        return None
    tag = str(item.get("tag_name") or "").strip()
    if not parse_version(tag):
        return None
    body = str(item.get("body") or "").replace("\r\n", "\n").strip()
    if body.lower() in ("", f"toolbox {tag}".lower(), f"toolbox v{tag.lstrip('vV')}".lower()):
        body = ""                                              # the default text of publish_release.bat says nothing
    return {"tag": tag, "title": str(item.get("name") or f"Toolbox {tag}"),
            "date": str(item.get("published_at") or item.get("created_at") or "")[:10],
            "body": body, "url": str(item.get("html_url") or "")}


def sort_newest_first(releases):
    return sorted(releases, key=lambda r: parse_version(r["tag"]), reverse=True)


def fetch(repo=None, timeout=15):
    """All releases, newest version first. Raises PatchNotesError with a message that can be shown as it is."""
    repo = repo or UPDATE_REPO
    if not repo or not configured():
        raise PatchNotesError("Patch notes aren't set up in this build.")
    out = []
    for page in range(1, MAX_PAGES + 1):
        try:
            r = requests.get(f"{API}/repos/{repo}/releases", timeout=timeout,
                             params={"per_page": PAGE_SIZE, "page": page},
                             headers={"Accept": "application/vnd.github+json", "User-Agent": "Toolbox-patchnotes"})
        except requests.RequestException:
            raise PatchNotesError("Couldn't reach GitHub. Check your internet connection.") from None
        if r.status_code == 404:
            raise PatchNotesError("No releases were found (none published yet, or the repository is private).")
        if r.status_code in (403, 429):
            raise PatchNotesError("GitHub is limiting requests right now. Try again in a little while.")
        if r.status_code != 200:
            raise PatchNotesError(f"GitHub answered with an error ({r.status_code}).")
        try:
            items = r.json()
        except ValueError:
            raise PatchNotesError("GitHub's answer couldn't be read.") from None
        if not isinstance(items, list):
            raise PatchNotesError("GitHub's answer couldn't be read.")
        out += [x for x in (parse_release(i) for i in items) if x]
        if len(items) < PAGE_SIZE:
            break
    return sort_newest_first(out)


# ---------------------------------------------------------------- the saved copy
def load_cache():
    """(releases, saved at as seconds since 1970 or 0).  Empty when there is no usable copy."""
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        items = [x for x in data.get("releases", []) if isinstance(x, dict) and parse_version(x.get("tag"))]
        return sort_newest_first(items), float(data.get("saved", 0) or 0)
    except (OSError, ValueError, AttributeError, TypeError):
        return [], 0.0


def save_cache(releases):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps({"saved": time.time(), "releases": releases}), encoding="utf-8")
    except OSError:
        pass


# ---------------------------------------------------------------- showing it
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def pretty_date(iso):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", iso or "")
    if not m:
        return ""
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f"{d} {MONTHS[mo - 1]} {y}" if 1 <= mo <= 12 else ""


def note_lines(body):
    """The notes as (kind, text) lines for the viewer: 'bullet' (starts with - or *), 'text' or 'blank'.
    Lines that continue a bullet (indented) are joined to it, so it wraps as one paragraph."""
    lines = []
    for raw in (body or "").split("\n"):
        text = raw.rstrip()
        stripped = text.strip()
        if not stripped:
            if lines and lines[-1][0] != "blank":
                lines.append(("blank", ""))
            continue
        m = re.match(r"\s*[-*•]\s+(.*)", text)
        if m and not text.startswith("    "):
            lines.append(("bullet", m.group(1).strip()))
        elif lines and lines[-1][0] in ("bullet", "text") and text[:1] in (" ", "\t"):
            lines[-1] = (lines[-1][0], lines[-1][1] + " " + stripped)
        else:
            lines.append(("text", stripped.lstrip("#").strip() if stripped.startswith("#") else stripped))
    while lines and lines[-1][0] == "blank":
        lines.pop()
    return lines
