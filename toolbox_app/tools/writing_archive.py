"""Writing.com tab of the CYOC reader: the archived interactive stories of the Writing.com archive
(https://ackater.github.io/writing.com-archival/, whose index and stories are hosted at writingarchive.neocities.org and
archive.org) found with a grid like the archive's own and read with the same reader as the CYOC tab.

What it uses: `index.json` (every story: title, author, synopsis, dates, number of chapters - about 10 MB, kept on this computer
and refreshed on request), `categories.json` (the archive's category filters) and, for a story that is opened, its one file in the
archive's zip (its chapters, as one JSON block inside a page). Nothing else is downloaded: the chapters of a story are saved with the
other reader data, so a story that was opened can be read again offline."""
import datetime
import html
import json
import re
import threading
import tkinter as tk
import urllib.request
from tkinter import messagebox, ttk

from toolbox_app import core
from toolbox_app import cyoc_engine as ce
from toolbox_app.core import load_config, save_config
from toolbox_app.tools.cyoc import CyocTool, USER_AGENT

INDEX_URL = "https://writingarchive.neocities.org/index.json"
CATEGORIES_URL = "https://writingarchive.neocities.org/categories.json"
STORY_URL = "https://archive.org/download/writingnewdb_/stories-database.zip/%s.html"
CFG_KEY = "writing_archive"
PAGE = 100
SORTS = (("Last updated (newest)", "lastmod", True), ("Last updated (oldest)", "lastmod", False),
         ("Chapters (most)", "chapters", True), ("Chapters (fewest)", "chapters", False),
         ("Created (newest)", "created", True), ("Created (oldest)", "created", False),
         ("Title (A-Z)", "title", False), ("Title (Z-A)", "title", True))


class ArchiveError(Exception):
    pass


GOT = {"bytes": 0}                                           # how much of the page that is being fetched has arrived (for the status line)


def fetch_text(url, limit=1024 * 1024 * 1024):
    """A page as text. It is read piece by piece (GOT says how far it is): the biggest stories are over 100 MB."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    GOT["bytes"] = 0
    parts = []
    with urllib.request.urlopen(req, timeout=60) as r:
        charset = r.headers.get_content_charset() or "utf-8"
        while True:
            piece = r.read(1024 * 1024)
            if not piece:
                break
            parts.append(piece)
            GOT["bytes"] += len(piece)
            if GOT["bytes"] > limit:
                raise ArchiveError("That page is too big.")
    data = b"".join(parts)
    del parts
    return data.decode(charset, errors="replace")


# ================================================================ reading the archive's data
def parse_mdy(s):
    """The archive writes dates as MM-DD-YYYY: (sortable number, YYYY-MM-DD to show)."""
    m = re.match(r"^\s*(\d{1,2})[/-](\d{1,2})[/-](\d{4})\s*$", str(s or ""))
    if not m:
        return 0, ""
    mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return y * 10000 + mo * 100 + d, f"{y:04d}-{mo:02d}-{d:02d}"


def norm_sep(s):
    return re.sub(r"[\s_\-]+", " ", str(s or "").lower()).strip()


def parse_index(text):
    """The rows of index.json, ready to sort and search."""
    try:
        raw = json.loads(text)
    except ValueError:
        raise ArchiveError("The story list isn't readable.")
    if not isinstance(raw, dict):
        raise ArchiveError("The story list isn't in the form expected.")
    rows = []
    for sid, v in raw.items():
        if not isinstance(v, dict):
            continue
        created, created_s = parse_mdy(v.get("creationdate") or v.get("date"))
        last, last_s = parse_mdy(v.get("lastmodified"))
        try:
            n = int(v.get("chapterCount") or 0)
        except (TypeError, ValueError):
            n = 0
        title, syn = str(v.get("title") or ""), str(v.get("synopsis") or "")
        author = str(v.get("authorcutename") or v.get("authorid") or "")
        rows.append({"id": str(sid), "title": title or "(untitled)", "synopsis": syn, "author": author, "chapters": n,
                     "created": created, "created_s": created_s, "lastmod": last, "lastmod_s": last_s,
                     "_search": " ".join(norm_sep(x) for x in (sid, title, syn, author, v.get("authorid")))})
    return rows


def compile_categories(text):
    """{name: compiled pattern} from categories.json (each category is words to look for in the title and synopsis)."""
    try:
        raw = json.loads(text)
    except ValueError:
        return {}
    out = {}
    for name, v in (raw.items() if isinstance(raw, dict) else []):
        words = "|".join(x for x in ((v or {}).get("title_only", ""), (v or {}).get("general_search", "")) if x)
        try:
            out[name] = re.compile(words, re.I) if words else None
        except re.error:
            out[name] = None
    return out


def in_category(row, pattern):
    return bool(pattern and (pattern.search(row["title"]) or pattern.search(row["synopsis"])))


def filter_rows(rows, needle="", only=None, hide=None, sort="lastmod", desc=True):
    out = rows
    if only is not None or hide is not None:
        out = [r for r in out if not (hide is not None and in_category(r, hide)) and (only is None or in_category(r, only))]
    nq = norm_sep(needle)
    if nq:
        out = [r for r in out if nq in r["_search"]]
    if sort == "title":
        return sorted(out, key=lambda r: r["title"].casefold(), reverse=desc)
    return sorted(out, key=lambda r: (r[sort], r["title"].casefold()), reverse=desc)


def clean_text(raw):
    """Chapter text: HTML turned into paragraphs of plain text."""
    raw = raw or ""
    if "<" in raw and ">" in raw:
        raw = re.sub(r"(?is)<(script|style).*?</\1>", "", raw)
        raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", raw)
        raw = re.sub(r"(?s)<[^>]+>", "", raw)
        raw = html.unescape(raw)
    raw = raw.replace("\xa0", " ")
    raw = re.sub(r"[ \t]+\n", "\n", raw)
    raw = re.sub(r"\n[ \t]+", "\n", raw)
    return re.sub(r"\n{3,}", "\n\n", raw).strip()


def parse_story(page):
    """(title, start chapter id, {chapter id: chapter}, address of the story on writing.com) from a story's archive page.

    A chapter's address on writing.com is its parent's plus the number of the choice that leads to it, so the choices of a
    chapter (which are only words in the data) lead to the chapters with those addresses; those that were never archived are
    kept as words without a way on."""
    page = page or ""
    m = re.search(r'<script id="embedded-story-data"[^>]*>', page)
    if not m:
        raise ArchiveError("The story's page doesn't hold the story.")
    try:                                                 # not "up to the first </script>": a chapter may contain those very words
        data, _end = json.JSONDecoder().raw_decode(page, m.end() + len(page[m.end():m.end() + 64]) - len(page[m.end():m.end() + 64].lstrip()))
    except ValueError:
        raise ArchiveError("The story's data isn't readable.")
    info, raw = data.get("info") or {}, data.get("chapters") or {}
    if not isinstance(raw, dict) or not raw:
        raise ArchiveError("This story has no chapters in the archive.")
    chapters = {}
    for cid in list(raw):
        v = raw[cid]
        v = v if isinstance(v, dict) else {}
        choices = []
        for i, label in enumerate(v.get("choices") or [], 1):
            child = f"{cid}{i}" if cid != "Intro" else str(i)
            choices.append({"label": clean_text(str(label)) or "Continue", "to": child if child in raw and child != cid else ""})
        parent = cid[:-1] if cid != "Intro" and len(cid) > 1 else ("Intro" if cid == "1" and "Intro" in raw else "")
        chapters[str(cid)] = {"url": str(v.get("chapter_url") or ""), "title": str(v.get("title") or ""),
                              "text": clean_text(v.get("content")), "choices": choices, "parent": parent if parent in raw else ""}
    if "Intro" in chapters and "1" in chapters and not any(c["to"] for c in chapters["Intro"]["choices"]):
        chapters["Intro"]["choices"].append({"label": "Begin the story", "to": "1"})
        chapters["1"]["parent"] = "Intro"
    start = "Intro" if "Intro" in chapters else ("1" if "1" in chapters else next(iter(chapters)))
    title = str(info.get("pretty_title") or info.get("title") or "Story")
    return title, start, chapters, str(info.get("source_url") or "")


# ================================================================ the reader of this tab
class ArchiveReader(CyocTool):
    TITLE = "Writing.com"
    CFG_KEY = CFG_KEY
    LIB_NAME = "writing_archive"
    SEED_DEFAULT = False
    EMBEDDED = True
    EMPTY_TEXT = "Nothing opened yet. Find a story under \"Find a story\" and open it."
    fetch_story = staticmethod(lambda sid: fetch_text(STORY_URL % sid))

    def __init__(self, parent, on_back, on_find=None):
        self.on_find = on_find or (lambda: None)
        super().__init__(parent, on_back)
        self.add_btn.config(text="Find stories...")
        self.dl_all_btn.pack_forget()                     # a story is opened whole: nothing is left to download

    def add_story(self):
        self.on_find()
        return True

    def open_story(self, sid):
        entry = self.lib.entry(sid)
        story = self.lib.story(sid) if entry else None
        if entry and story is not None and not story.chapters:          # erased in the settings: fetched from the archive again
            self.get_story(sid.split(":", 1)[1], then=lambda: CyocTool.open_story(self, sid))
            return
        super().open_story(sid)

    def get_story(self, aid, then=None, title=""):
        """Fetch a story of the archive, put it into the library and call then()."""
        if self.busy:
            return False
        self.busy = True
        self.say("Getting the story from the archive...")
        GOT["bytes"] = 0
        words = {}
        self.clear_reader("Getting the story from the archive...\n\nThe biggest stories are over 100 MB, so that can take a minute. "
                          "The story is kept on this computer afterwards.")

        def tick():                                      # a big story takes a while: show that something is coming in
            if not self.busy:
                return
            mb = GOT["bytes"] / 1048576
            self.say("Getting the story from the archive..." + (f" {mb:.0f} MB" if mb >= 1 else "")
                     if not words.get("parsing") else "Reading the story...")
            self.after(400, tick)

        def work():
            page = self.fetch_story(aid)
            words["parsing"] = True
            return parse_story(page)
        self.after(400, tick)

        def done(result, error):
            self.busy = False
            if error is not None:
                self.say("")
                self.clear_reader(f"The story couldn't be fetched: {error}\n\nOpen it again from \"Find a story\" to try again.")
                self.inform(self, "Writing.com", f"The story couldn't be fetched: {error}")
                return
            name, start, chapters, url = result
            self.say("Saving the story...")
            self.update_idletasks()

            class _Site:
                key, name = "wc", "Writing.com"
            e = self.lib.add(_Site, aid, url or STORY_URL % aid, name)
            e["start"], e["url"] = start, url or STORY_URL % aid
            self.lib.save_index()
            self.lib.save_story(ce.Story(e, chapters))
            self.say("")
            if then is not None:
                then()
            else:
                self.refresh_stories(e["id"])
        self.background(work, done)
        return True

    def open_archived(self, aid):
        sid = "wc:" + aid
        if self.lib.entry(sid) and (self.lib.story(sid) or ce.Story({})).chapters:
            self.refresh_stories(sid)
            return True
        return self.get_story(aid)


# ================================================================ the whole tab
class WritingTab(tk.Frame):
    inform = staticmethod(lambda parent, title, text: messagebox.showinfo(title, text, parent=parent))
    fetch_text = staticmethod(fetch_text)

    def __init__(self, parent, on_back):
        super().__init__(parent)
        cfg = load_config().get(CFG_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.rows, self.view = [], []
        self.cats = {}
        self.page = 0
        self._job = None
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.find_page = tk.Frame(self.tabs)
        self.read_page = tk.Frame(self.tabs)
        self.tabs.add(self.find_page, text="Find a story")
        self.tabs.add(self.read_page, text="Reader")
        self.reader = ArchiveReader(self.read_page, on_back, on_find=lambda: self.tabs.select(self.find_page))
        self.reader.pack(fill="both", expand=True)
        self._build_find()
        self.load_cached()
        if not self.rows:
            self.refresh_index()

    # ---- the files
    @property
    def folder(self):
        return core.DATA_DIR / "writing_archive"

    def load_cached(self):
        try:
            self.rows = parse_index((self.folder / "index.json").read_text(encoding="utf-8"))
        except (OSError, ArchiveError):
            self.rows = []
        try:
            self.cats = compile_categories((self.folder / "categories.json").read_text(encoding="utf-8"))
        except OSError:
            self.cats = {}
        self._cat_boxes()
        self.apply(reset=True)

    def refresh_index(self):
        """Get the story list (and the categories) again from the archive."""
        if getattr(self, "_getting", False):
            return False
        self._getting = True
        self.note.config(text="Getting the story list from the archive (about 10 MB)...")
        self.refresh_btn.config(state="disabled")

        def work():
            index = self.fetch_text(INDEX_URL)
            rows = parse_index(index)                       # only saved when it reads
            try:
                cats = self.fetch_text(CATEGORIES_URL)
                compile_categories(cats)
            except Exception:                               # noqa: BLE001 - the categories are only a filter
                cats = None
            return index, rows, cats

        def done(result, error):
            self._getting = False
            self.refresh_btn.config(state="normal")
            if error is not None:
                self.note.config(text=f"The story list couldn't be fetched: {error}" + ("" if not self.rows else " (the saved list is used)"))
                return
            index, self.rows, cats = result
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / "index.json").write_text(index, encoding="utf-8")
            if cats:
                (self.folder / "categories.json").write_text(cats, encoding="utf-8")
                self.cats = compile_categories(cats)
                self._cat_boxes()
            self.note.config(text="")
            self.apply(reset=True)
        self.reader.background(work, done)
        return True

    # ---- the window
    def _build_find(self):
        f = self.find_page
        row = tk.Frame(f)
        row.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(row, text="Search:").pack(side="left")
        self.search_var = tk.StringVar()
        tk.Entry(row, textvariable=self.search_var, width=32).pack(side="left", padx=(4, 10))
        self.search_var.trace_add("write", lambda *a: self._later())
        tk.Label(row, text="Sort by:").pack(side="left")
        self.sort_box = ttk.Combobox(row, state="readonly", width=22, values=[s[0] for s in SORTS])
        self.sort_box.set(SORTS[0][0])
        self.sort_box.pack(side="left", padx=4)
        self.sort_box.bind("<<ComboboxSelected>>", lambda e: self.apply(reset=True))
        self.refresh_btn = tk.Button(row, text="Refresh list", command=self.refresh_index)
        self.refresh_btn.pack(side="right", padx=2)
        row2 = tk.Frame(f)
        row2.pack(fill="x", padx=8, pady=2)
        tk.Label(row2, text="Only category:").pack(side="left")
        self.only_box = ttk.Combobox(row2, state="readonly", width=22, values=["Any"])
        self.only_box.set("Any")
        self.only_box.pack(side="left", padx=(4, 10))
        tk.Label(row2, text="Hide category:").pack(side="left")
        self.hide_box = ttk.Combobox(row2, state="readonly", width=22, values=["None"])
        self.hide_box.set("None")
        self.hide_box.pack(side="left", padx=4)
        for box in (self.only_box, self.hide_box):
            box.bind("<<ComboboxSelected>>", lambda e: self.apply(reset=True))
        self.next_btn = tk.Button(row2, text="Next ▶", command=lambda: self.turn(1))
        self.next_btn.pack(side="right", padx=2)
        self.page_label = tk.Label(row2, text="")
        self.page_label.pack(side="right", padx=6)
        self.prev_btn = tk.Button(row2, text="◀ Prev", command=lambda: self.turn(-1))
        self.prev_btn.pack(side="right", padx=2)
        wrap = tk.Frame(f)
        wrap.pack(fill="both", expand=True, padx=8, pady=(4, 0))
        self.grid = ttk.Treeview(wrap, columns=("title", "author", "chapters", "created", "lastmod"), show="headings",
                                 selectmode="browse", height=18)
        for c, text, w, anchor in (("title", "Story", 380, "w"), ("author", "Author", 130, "w"), ("chapters", "Chapters", 70, "e"),
                                   ("created", "Created", 90, "center"), ("lastmod", "Last updated", 100, "center")):
            self.grid.heading(c, text=text, command=lambda c=c: self.sort_by_heading(c))
            self.grid.column(c, width=w, anchor=anchor, stretch=(c == "title"))
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.grid.yview)
        self.grid.configure(yscrollcommand=sb.set)
        self.grid.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.grid.bind("<Double-Button-1>", lambda e: self.open_selected())
        self.grid.bind("<Return>", lambda e: self.open_selected())
        self.grid.bind("<<TreeviewSelect>>", lambda e: self.show_synopsis())
        self.synopsis = tk.Label(f, text="", anchor="w", justify="left", wraplength=900)
        self.synopsis.pack(fill="x", padx=8, pady=(2, 0))
        bot = tk.Frame(f)
        bot.pack(fill="x", padx=8, pady=4)
        self.open_btn = tk.Button(bot, text="Read this story", command=self.open_selected)
        self.open_btn.pack(side="left")
        self.note = tk.Label(bot, text="", anchor="w")
        self.note.pack(side="left", padx=10)

    def _cat_boxes(self):
        names = sorted(self.cats)
        self.only_box.config(values=["Any"] + names)
        self.hide_box.config(values=["None"] + names)

    # ---- the grid
    def _later(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(250, lambda: self.apply(reset=True))

    def current_sort(self):
        i = self.sort_box.current()
        return SORTS[i] if 0 <= i < len(SORTS) else SORTS[0]

    def sort_by_heading(self, col):
        key = {"title": "title", "chapters": "chapters", "created": "created", "lastmod": "lastmod"}.get(col)
        want = [i for i, s in enumerate(SORTS) if s[1] == key]
        if not want:
            return
        cur = self.sort_box.current()
        self.sort_box.current(want[1] if cur == want[0] else want[0])     # click again to turn it round
        self.apply(reset=True)

    def apply(self, reset=False):
        if reset:
            self.page = 0
        only, hide = self.only_box.get(), self.hide_box.get()
        _label, key, desc = self.current_sort()
        self.view = filter_rows(self.rows, self.search_var.get(),
                                self.cats.get(only) if only != "Any" and self.cats.get(only) else None,
                                self.cats.get(hide) if hide != "None" and self.cats.get(hide) else None, key, desc)
        self._fill()

    def _fill(self):
        self.grid.delete(*self.grid.get_children())
        for r in self.view[self.page * PAGE:(self.page + 1) * PAGE]:
            self.grid.insert("", "end", iid=r["id"], values=(r["title"], r["author"], r["chapters"], r["created_s"], r["lastmod_s"]))
        pages = max(1, -(-len(self.view) // PAGE))
        self.page_label.config(text=f"{self.page + 1} / {pages}   ({len(self.view):,} stories)")
        self.prev_btn.config(state="normal" if self.page > 0 else "disabled")
        self.next_btn.config(state="normal" if (self.page + 1) * PAGE < len(self.view) else "disabled")
        self.synopsis.config(text="")

    def turn(self, step):
        self.page = max(0, self.page + step)
        self._fill()

    def show_synopsis(self):
        sel = self.grid.selection()
        row = next((r for r in self.view if sel and r["id"] == sel[0]), None)
        self.synopsis.config(text=(row["synopsis"][:400] if row else ""))

    def open_selected(self):
        sel = self.grid.selection()
        if not sel:
            self.note.config(text="Pick a story in the list first.")
            return False
        self.note.config(text="")
        self.reader.open_archived(sel[0])
        self.tabs.select(self.read_page)
        return True

    def destroy(self):
        if self._job:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        super().destroy()
