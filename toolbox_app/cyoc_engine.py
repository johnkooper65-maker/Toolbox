"""Interactive stories as a local library: a chapter of a choose-your-own story is downloaded the first time it is opened
(only the chapters that are visited, never the whole story), read in a window of Toolbox, and what was read, starred and
bookmarked is remembered.

Supported sites: cyoc.net chapters, writing.com interactive stories (a chapter is a page of the story's map) and
textadventures.co.uk games (those are programs that run in a web page, so they are played in an embedded web view
instead of being read; see webembed.py).

Nothing here touches a window or the network by itself: `fetch(url) -> text` is passed in, so the tests drive all of it
with stored pages."""
import json
import os
import re
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

PARSER_VERSION = 2                          # saved chapters made by an older reader are fetched again when they are opened
# a heading like these belongs to the site around the story, it is not the name of the chapter
GENERIC_TITLES = {"search", "menu", "main menu", "navigation", "home", "login", "log in", "sign in", "register", "sign up",
                  "cyoc", "choose your own chapter", "writing.com", "skip to content", "advanced search", "quick search",
                  "browse", "stories", "interactives", "chapters", "options", "choices", "comments", "reviews",
                  "advertisement", "loading", "contents", "table of contents"}
MAX_ROW = 160                               # a short line with a link in it is a way on (a choice), not story text
BACK_WORDS = re.compile(r"^\W*(back|previous|prev|go back|return|up|parent|undo|start over|home)\b", re.I)
SKIP_TAGS = {"script", "style", "noscript", "head", "nav", "header", "footer", "form", "select", "button", "iframe",
             "svg", "textarea", "aside"}
BLOCK_TAGS = {"p", "div", "td", "th", "tr", "li", "ul", "ol", "table", "article", "section", "blockquote", "br", "hr",
              "h1", "h2", "h3", "h4", "h5", "h6", "pre", "center", "main", "dd", "dt", "dl", "body"}
HEADINGS = {"h1", "h2", "h3"}
VOID = {"br", "hr", "img", "meta", "link", "input", "area", "base", "col", "embed", "source", "track", "wbr"}


class StoryError(Exception):
    pass


# ================================================================ the sites
class Site:
    key = name = ""
    kind = "chapters"                       # "chapters": read here; "web": played in a web view
    hosts = ()

    def matches(self, url):
        host = (urlparse(url or "").hostname or "").lower()
        return any(host == h or host.endswith("." + h) for h in self.hosts)

    def chapter_id(self, url):              # the chapter an address is, or None when it is something else
        raise NotImplementedError

    def canonical(self, url):
        return urldefrag(url)[0]


class CyocSite(Site):
    key, name, hosts = "cyoc", "CYOC", ("cyoc.net",)
    _rx = re.compile(r"/interactives/chapter_(\d+)\.html?$", re.I)

    def chapter_id(self, url):
        m = self._rx.search(urlparse(url or "").path)
        return m.group(1) if m and self.matches(url) else None

    def canonical(self, url):
        cid = self.chapter_id(url)
        return f"https://www.cyoc.net/interactives/chapter_{cid}.html" if cid else urldefrag(url)[0]


class WritingSite(Site):
    key, name, hosts = "writing", "Writing.com", ("writing.com",)
    _rx = re.compile(r"/main/interact/item_id/(\d+)(?:-[^/]*)?(?:/map/([\d-]+))?/?$", re.I)

    def chapter_id(self, url):
        if not self.matches(url):
            return None
        m = self._rx.search(urlparse(url).path)
        if not m:
            return None
        return m.group(1) + ("-" + m.group(2) if m.group(2) else "")

    def canonical(self, url):
        u = urlparse(urldefrag(url)[0])
        return f"https://www.writing.com{u.path.rstrip('/')}"


class TextAdventuresSite(Site):
    key, name, hosts, kind = "textadventures", "TextAdventures", ("textadventures.co.uk",), "web"
    _rx = re.compile(r"^/games/(?:view|play|cover)/([\w-]+)(?:/([\w-]+))?", re.I)

    def chapter_id(self, url):
        m = self._rx.match(urlparse(url or "").path) if self.matches(url) else None
        return m.group(1) if m else None

    def canonical(self, url):
        m = self._rx.match(urlparse(url or "").path)
        if not m:
            return urldefrag(url)[0]
        return "https://textadventures.co.uk/games/play/" + m.group(1) + (("/" + m.group(2)) if m.group(2) else "")


SITES = (CyocSite(), WritingSite(), TextAdventuresSite())


def site_of(url):
    return next((s for s in SITES if s.matches(url)), None)


def story_id(site, cid):
    return f"{site.key}:{cid}"


# ================================================================ reading a chapter page
class _Collector(HTMLParser):
    """Walks a page and keeps: the headings, the text blocks (with the box they sit in) and the links."""

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.title = ""
        self.in_title = False
        self.skip = 0
        self.stack = []                     # open container ids
        self.next_id = 1
        self.parts = []                     # text pieces of the block being built: (text, in_link)
        self.blocks = []                    # (container id, text, link share, heading level or 0, number of links)
        self.block_links = 0
        self.heading = 0
        self.links = []                     # (absolute href, label)
        self.a_href = None
        self.a_text = []
        self.headings = []

    def _flush(self):
        text = " ".join("".join(t for t, _l in self.parts).split())
        if text:
            linked = sum(len(t) for t, l in self.parts if l)
            total = sum(len(t) for t, _l in self.parts) or 1
            self.blocks.append((self.stack[-1] if self.stack else 0, text, linked / total, self.heading, self.block_links))
            if self.heading and not self.skip:
                self.headings.append(text)
        self.parts = []
        self.block_links = 0

    def _end_link(self):
        if self.a_href is not None and not self.skip:
            self.links.append((self.a_href, " ".join("".join(self.a_text).split())))
            self.block_links += 1
        self.a_href = None

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            if tag not in VOID:
                self.skip += 1
            return
        if tag == "title":
            self.in_title = True
        if tag == "a":
            self._end_link()
            href = dict(attrs).get("href")
            self.a_href = urljoin(self.base, href) if href and not href.lower().startswith(("javascript:", "mailto:", "#")) else None
            self.a_text = []
        if tag in BLOCK_TAGS:
            self._flush()
            if tag in HEADINGS:
                self.heading = int(tag[1])
            if tag not in ("br", "hr", "p", "li", "tr", "dd", "dt") and tag not in VOID:
                self.stack.append(self.next_id)
                self.next_id += 1

    def handle_startendtag(self, tag, attrs):
        if tag.lower() in BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if tag == "title":
            self.in_title = False
        if tag == "a":
            self._end_link()
        if tag in BLOCK_TAGS:
            self._flush()
            if tag in HEADINGS:
                self.heading = 0
            if tag not in ("br", "hr", "p", "li", "tr", "dd", "dt") and self.stack:
                self.stack.pop()

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if self.skip:
            return
        if self.a_href is not None:
            self.a_text.append(data)
        self.parts.append((data, self.a_href is not None))

    def close(self):
        super().close()
        self._end_link()
        self._flush()


def generic_title(text):
    """True for a heading that is part of the site around the story ("Search", "Menu" ...) or too short to be a name."""
    t = " ".join((text or "").split()).strip(" :.-").casefold()
    return len(t) < 2 or t in GENERIC_TITLES


def page_title(raw):
    """The chapter name out of the <title> of a page ("Chapter name - Story - CYOC"): the first part that isn't the site's."""
    parts = [p.strip() for p in re.split(r"\s+[|\-–—]\s+|\s*\|\s*", " ".join((raw or "").split()))]
    return next((p for p in parts if not generic_title(p) and not re.match(r"(?i)(cyoc|writing\.com)\b", p)), "")


def parse_page(html, url, site):
    """{"title", "text", "choices": [(label, address)], "parent": address or ""} of one chapter page. The story text is
    the box on the page that holds the most text that isn't a link; the choices are the links that lead to other chapters
    of the same story site; a link that reads "back" / "previous" is the way up, not a choice."""
    c = _Collector(url)
    try:
        c.feed(html or "")
        c.close()
    except Exception as e:                                   # noqa: BLE001 - html.parser can choke on very odd pages
        raise StoryError("This page could not be read.") from e
    own = site.chapter_id(url)
    groups = {}
    for box, text, link_share, level, nlinks in c.blocks:
        if link_share >= 0.6 or level:
            continue
        if nlinks and len(text) <= MAX_ROW and link_share >= 0.25:     # "Title  O  added 23 years ago": a way on, not text
            continue
        groups.setdefault(box, []).append(text)
    if groups:
        best = max(groups.values(), key=lambda texts: sum(len(t) for t in texts))
        paragraphs = best
    else:
        paragraphs = []
    title = next((h for h in c.headings if not generic_title(h)), "") or page_title(c.title)
    choices, parent, seen = [], "", set()
    for href, label in c.links:
        cid = site.chapter_id(href)
        if cid is None or cid == own:
            continue
        addr = site.canonical(href)
        if BACK_WORDS.match(label) and not parent:
            parent = addr
            continue
        if addr in seen:
            continue
        seen.add(addr)
        choices.append((label or f"Chapter {cid}", addr))
    return {"title": title, "text": "\n\n".join(paragraphs), "choices": choices, "parent": parent}


# ================================================================ the library
def _safe(name):
    return re.sub(r"[^\w.-]+", "_", name)[:80]


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _read(path, default):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


class Story:
    """One story: its chapters {chapter id: {url, title, text, choices [{label, to}], parent}} and where it starts."""

    def __init__(self, entry, chapters=None):
        self.entry = entry
        self.chapters = chapters if chapters is not None else {}

    @property
    def id(self):
        return self.entry["id"]

    @property
    def title(self):
        return self.entry.get("title") or self.entry["id"]

    @property
    def start(self):
        return self.entry["start"]

    @property
    def web(self):
        return self.entry.get("kind") == "web"

    def children(self, cid):
        """Where the choices of a chapter lead, downloaded or not."""
        return [c["to"] for c in self.chapters.get(cid, {}).get("choices", []) if c["to"]]

    def label_map(self):
        """{chapter id: the words of the first choice that leads there}: what a chapter that isn't downloaded yet is called."""
        out = {}
        for ch in self.chapters.values():
            for c in ch.get("choices", []):
                if c["to"] and c.get("label") and c["to"] not in out:
                    out[c["to"]] = c["label"]
        return out

    def display_title(self, cid, labels=None):
        """The name to show for a chapter: its own title, unless that is only the site's ("Search"), then the words of the
        choice that leads to it."""
        title = (self.chapters.get(cid) or {}).get("title") or ""
        if title and not generic_title(title):
            return title
        labels = labels if labels is not None else self.label_map()
        return labels.get(cid) or title or f"Chapter {cid}"

    def _walk(self):
        """([(chapter id, depth)], {chapter id: the chapter it was first reached from}) - first choice first. A chapter that
        can be reached by several routes is listed once, under the route found first. Chapters that are only linked to
        (not downloaded yet) are listed too, as the leaves they are for now."""
        out, seen, came = [], set(), {}
        stack = [(self.start, 0, "")]
        while stack:
            cid, depth, frm = stack.pop()
            if cid in seen:
                continue
            seen.add(cid)
            came[cid] = frm
            out.append((cid, depth))
            for to in reversed(self.children(cid)):
                stack.append((to, depth + 1, cid))
        for cid in self.chapters:                                        # downloaded but not linked from the start
            if cid not in seen:
                out.append((cid, 0))
                came[cid] = ""
        return out, came

    def outline(self):
        return self._walk()[0]

    def parent_of(self, cid):
        """The way up: the chapter the page itself says is the one before it, else the one it was first reached from."""
        explicit = (self.chapters.get(cid) or {}).get("parent")
        if explicit and explicit in self.chapters and explicit != cid:
            return explicit
        return self._walk()[1].get(cid, "")

    def pending(self):
        """Chapter ids that are linked to but not downloaded yet."""
        want = {c["to"] for ch in self.chapters.values() for c in ch.get("choices", [])}
        return sorted(want - set(self.chapters))

    def next_unread(self, read, after=None):
        """The next chapter, in outline order, that isn't read (wrapping around); "" when everything is read."""
        order = [cid for cid, _d in self.outline()]   # includes the chapters not downloaded yet: opening one downloads it
        if not order:
            return ""
        i = order.index(after) + 1 if after in order else 0
        for cid in order[i:] + order[:i]:
            if cid not in read and cid != after:
                return cid
        return ""


class Library:
    """The stories and the person's progress in them, in one folder."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.index_path = self.folder / "library.json"
        self.state_path = self.folder / "progress.json"
        self.entries = _read(self.index_path, [])
        self.state = _read(self.state_path, {})
        self.entries = [e for e in self.entries if isinstance(e, dict) and e.get("id") and e.get("start")]

    # ---- stories
    def ids(self):
        return [e["id"] for e in self.entries]

    def entry(self, sid):
        return next((e for e in self.entries if e["id"] == sid), None)

    def add(self, site, start_cid, start_url, title=""):
        sid = story_id(site, start_cid)
        e = self.entry(sid)
        if e is None:
            e = {"id": sid, "site": site.key, "kind": site.kind, "start": start_cid, "url": start_url,
                 "title": title or f"{site.name} {start_cid}", "added": int(time.time())}
            self.entries.append(e)
        elif title and e.get("title", "").startswith(site.name):
            e["title"] = title
        self.save_index()
        return e

    def rename(self, sid, title):
        e = self.entry(sid)
        title = " ".join((title or "").split())[:120]
        if e is None or not title:
            return False
        e["title"] = title
        self.save_index()
        return True

    def remove(self, sid):
        e = self.entry(sid)
        if e is None:
            return False
        self.entries.remove(e)
        self.state.pop(sid, None)
        try:
            (self.folder / f"{_safe(sid)}.json").unlink()
        except OSError:
            pass
        self.save_index()
        self.save_state()
        return True

    def story(self, sid):
        e = self.entry(sid)
        if e is None:
            return None
        data = _read(self.folder / f"{_safe(sid)}.json", {})
        chapters = data.get("chapters") if isinstance(data.get("chapters"), dict) and data.get("v") == PARSER_VERSION else {}
        return Story(e, {k: v for k, v in chapters.items() if isinstance(v, dict)})

    def save_story(self, story):
        _write(self.folder / f"{_safe(story.id)}.json", {"v": PARSER_VERSION, "chapters": story.chapters})

    def saved_chapters(self):
        """How many chapters are saved on this computer, over all stories."""
        n = 0
        for e in self.entries:
            story = self.story(e["id"])
            n += len(story.chapters) if story else 0
        return n

    def erase_chapters(self):
        """Delete every saved chapter. The stories stay in the list, with what was read, starred and bookmarked; a chapter is
        downloaded again when it is opened. Returns how many chapters were removed."""
        n = self.saved_chapters()
        for e in self.entries:
            try:
                (self.folder / f"{_safe(e['id'])}.json").unlink()
            except OSError:
                pass
        return n

    def save_index(self):
        _write(self.index_path, self.entries)

    # ---- progress: read chapters, favourites, bookmarks, the place left off
    def _st(self, sid):
        st = self.state.setdefault(sid, {})
        st.setdefault("read", [])
        st.setdefault("fav", [])
        st.setdefault("marks", [])
        return st

    def save_state(self):
        _write(self.state_path, self.state)

    def read_set(self, sid):
        return set(self._st(sid)["read"])

    def set_read(self, sid, cid, on=True):
        st = self._st(sid)
        have = cid in st["read"]
        if on and not have:
            st["read"].append(cid)
        elif not on and have:
            st["read"].remove(cid)
        else:
            return False
        self.save_state()
        return True

    def favourites(self, sid):
        return list(self._st(sid)["fav"])

    def toggle_fav(self, sid, cid):
        st = self._st(sid)
        if cid in st["fav"]:
            st["fav"].remove(cid)
            on = False
        else:
            st["fav"].append(cid)
            on = True
        self.save_state()
        return on

    def bookmarks(self, sid):
        return [dict(m) for m in self._st(sid)["marks"]]

    def add_bookmark(self, sid, cid, frac=0.0, note=""):
        """A bookmark is a chapter and the place in it. One per chapter and place: marking the same spot again changes the note."""
        frac = max(0.0, min(1.0, float(frac)))
        st = self._st(sid)
        for m in st["marks"]:
            if m["cid"] == cid and abs(m["frac"] - frac) < 0.02:
                m["note"] = note or m.get("note", "")
                self.save_state()
                return m
        m = {"cid": cid, "frac": round(frac, 3), "note": " ".join(note.split())[:120], "at": int(time.time())}
        st["marks"].append(m)
        self.save_state()
        return m

    def remove_bookmark(self, sid, index):
        marks = self._st(sid)["marks"]
        if 0 <= index < len(marks):
            del marks[index]
            self.save_state()
            return True
        return False

    def edit_bookmark(self, sid, index, note):
        marks = self._st(sid)["marks"]
        if 0 <= index < len(marks):
            marks[index]["note"] = " ".join((note or "").split())[:120]
            self.save_state()
            return True
        return False

    def last(self, sid):
        last = self._st(sid).get("last")
        return last if isinstance(last, dict) and last.get("cid") else None

    def set_last(self, sid, cid, frac=0.0):
        self._st(sid)["last"] = {"cid": cid, "frac": round(max(0.0, min(1.0, float(frac))), 3)}
        self.save_state()

    def progress(self, sid):
        """(chapters read, chapters downloaded)."""
        story = self.story(sid)
        total = len(story.chapters) if story else 0
        return len(self.read_set(sid) & set(story.chapters)) if story else 0, total


# ================================================================ downloading
def fetch_chapter(fetch, site, cid_or_url, story, base_url=None, label=""):
    """Download one chapter into `story` (when it isn't there yet). `label` is what the choice that led here said: it names
    the chapter when the page gives no name of its own. Returns its chapter id."""
    url = cid_or_url if "://" in cid_or_url else site_url(site, cid_or_url, base_url)
    cid = site.chapter_id(url)
    if cid is None:
        raise StoryError("That address isn't a chapter of this story site.")
    if cid in story.chapters:
        return cid
    page = parse_page(fetch(url), url, site)
    if not page["text"] and not page["choices"]:
        raise StoryError("No story text was found on that page.")
    story.chapters[cid] = {"url": site.canonical(url), "title": page["title"] or label or f"Chapter {cid}", "text": page["text"],
                           "choices": [{"label": lab, "to": site.chapter_id(addr)} for lab, addr in page["choices"]],
                           "parent": site.chapter_id(page["parent"]) if page["parent"] else ""}
    return cid


def site_url(site, cid, base_url=None):
    if site.key == "cyoc":
        return f"https://www.cyoc.net/interactives/chapter_{cid}.html"
    if site.key == "writing":
        item, _sep, path = cid.partition("-")
        return f"https://www.writing.com/main/interact/item_id/{item}" + (f"/map/{path}" if path else "")
    raise StoryError("Unknown site.")


def detect(url):
    """(site, chapter id, canonical address) for something pasted into "Add a story", or None."""
    url = (url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    site = site_of(url)
    if site is None:
        return None
    cid = site.chapter_id(url)
    return (site, cid, site.canonical(url)) if cid else None
