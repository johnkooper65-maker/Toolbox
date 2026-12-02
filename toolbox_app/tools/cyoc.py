"""CYOC reader (a hidden tool): choose-your-own stories in one easy window.

A chapter is downloaded the first time it is opened (only the chapters that are visited, never the whole story), kept on
this computer and read here: the chapter text, the ways on as a list under it, a way back, and a tree of the chapters found so far
(collapsed until opened) that shows which ones are fully read. Chapters can be starred and bookmarks remember the exact place, with a note.
Stories are added from CYOC chapter addresses; the Writing.com tab reads the Writing.com archive. The downloading and the library are in toolbox_app/cyoc_engine.py."""
import threading
import tkinter as tk
import urllib.request
import webbrowser
from tkinter import messagebox, simpledialog, ttk

from toolbox_app import core, theme
from toolbox_app import cyoc_engine as ce
from toolbox_app.core import BaseTool, load_config, save_config

SETTINGS_KEY = "cyoc"
DEFAULT_URL = "https://www.cyoc.net/interactives/chapter_9228.html"
DEFAULT_TITLE = "CYOC story from chapter 9228"
FONT_SIZES = (9, 10, 11, 12, 13, 14, 16, 18, 20, 24, 28)
READ_AT = 0.985                                           # scrolled this far down = read to the end
READ_AFTER_MS = 1200
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Toolbox-StoryReader"


def http_fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = r.read(4 * 1024 * 1024)
        charset = r.headers.get_content_charset() or "utf-8"
    return data.decode(charset, errors="replace")


class CyocTool(BaseTool):
    TITLE = "CYOC reader"
    fetch = staticmethod(http_fetch)                     # the tests put stored pages here
    ask_address = staticmethod(lambda parent: simpledialog.askstring(
        "Add a story", "Paste the address of a chapter (CYOC):", parent=parent))
    ask_text = staticmethod(lambda parent, title, prompt, initial="": simpledialog.askstring(title, prompt, parent=parent,
                                                                                            initialvalue=initial))
    confirm = staticmethod(lambda parent, title, text: messagebox.askyesno(title, text, parent=parent))
    inform = staticmethod(lambda parent, title, text: messagebox.showinfo(title, text, parent=parent))
    open_browser = staticmethod(webbrowser.open)
    CFG_KEY = SETTINGS_KEY                               # the Writing.com tab is the same reader with its own library and settings
    LIB_NAME = "cyoc"
    SEED_DEFAULT = True
    EMPTY_TEXT = "Nothing here yet. Use \"Add story...\" to add one."
    DL_PAUSE = 0.25
    EMBEDDED = False                                     # True: lives inside another tool's tab, so no header of its own

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        if self.EMBEDDED:
            self.top_bar.pack_forget()
        cfg = load_config().get(self.CFG_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.size = self.cfg.get("size") if self.cfg.get("size") in FONT_SIZES else 12
        first_run = self.SEED_DEFAULT and not (core.DATA_DIR / self.LIB_NAME / "library.json").exists()
        self.lib = ce.Library(core.DATA_DIR / self.LIB_NAME)
        if first_run:
            site, cid, url = ce.detect(DEFAULT_URL)
            self.lib.add(site, cid, url, DEFAULT_TITLE)
        self.story = None
        self.sid = ""
        self.cid = ""
        self.history = []
        self.busy = False
        self._read_job = None
        self._dl_stop = None
        self._fetching = set()
        self.marks_cache = []
        self._build()
        self.refresh_stories()

    # ------------------------------------------------------------------ the window
    def _build(self):
        b = self.body
        if not self.EMBEDDED:
            self.main_tabs = ttk.Notebook(b)
            self.main_tabs.pack(fill="both", expand=True)
            b = tk.Frame(self.main_tabs)
            self.main_tabs.add(b, text="CYOC")
            self.writing_page = tk.Frame(self.main_tabs)
            self.main_tabs.add(self.writing_page, text="Writing.com")
            self.spicy_page = tk.Frame(self.main_tabs)
            self.main_tabs.add(self.spicy_page, text="SpicyChat")
            self._writing_built = False
            self._spicy_built = False
            self.main_tabs.bind("<<NotebookTabChanged>>", self._tab_shown)
        top = tk.Frame(b)
        top.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(top, text="Story:").pack(side="left")
        self.story_box = ttk.Combobox(top, state="readonly", width=38)
        self.story_box.pack(side="left", padx=(6, 8))
        self.story_box.bind("<<ComboboxSelected>>", lambda e: self.pick_story())
        for text, cmd, attr in (("Add story...", self.add_story, "add_btn"), ("Rename", self.rename_story, "rename_btn"),
                                ("Remove", self.remove_story, "remove_btn")):
            btn = tk.Button(top, text=text, command=cmd)
            btn.pack(side="left", padx=2)
            setattr(self, attr, btn)
        self.dl_all_btn = tk.Button(top, text="Download all", command=self.download_all)
        self.dl_all_btn.pack(side="left", padx=(10, 2))
        info = tk.Frame(b)
        info.pack(fill="x", padx=10)
        self.progress_label = tk.Label(info, text="", anchor="w")
        self.progress_label.pack(side="left")
        self.bar = ttk.Progressbar(info, length=220, maximum=100)
        self.bar.pack(side="right")
        self.status = tk.Label(b, text="", anchor="w", fg="#888888")
        self.status.pack(fill="x", padx=10)
        self.panes = tk.PanedWindow(b, orient="horizontal", sashrelief="flat", sashwidth=6, height=560)
        self.panes.pack(fill="both", expand=True, padx=10, pady=(2, 8))
        self._build_side()
        self._build_reader()

    def _text_colors(self):
        pal = theme.LAST_PAL
        return pal.get("link", "#6ea8ff"), pal.get("muted", "#888888")

    def apply_theme_extras(self, pal):
        """The colours the text tags (links, notes) take from the theme; re-run whenever the theme changes."""
        self.pal = pal
        for reader in (self, getattr(getattr(self, "writing", None), "reader", None)):
            if reader is not None and hasattr(reader, "text"):
                link, muted = reader._text_colors()
                reader.text.tag_configure("end_note", foreground=muted)
                reader.text.tag_configure("choice_head", foreground=muted)
                for tag in reader.text.tag_names():
                    if tag.startswith("go_"):
                        reader.text.tag_configure(tag, foreground=link)

    def _tab_shown(self, _event=None):
        """The Writing.com tab (a whole second reader) and the SpicyChat tab (a built-in browser) are built the first time they are opened."""
        if self.main_tabs.select() == str(self.spicy_page) and not self._spicy_built:
            self._spicy_built = True
            from toolbox_app.tools.spicychat import SpicyChatTab
            self.spicy = SpicyChatTab(self.spicy_page)
            self.spicy.pack(fill="both", expand=True)
            if theme.LAST_PAL:
                theme.apply_theme_tree(self.spicy, theme.LAST_PAL)
            self.after(50, self.spicy.start)             # after the tab is on screen: the browser needs a window to sit in
        if self.main_tabs.select() == str(self.writing_page) and not self._writing_built:
            self._writing_built = True
            from toolbox_app.tools.writing_archive import WritingTab
            self.writing = WritingTab(self.writing_page, self.on_back)
            self.writing.pack(fill="both", expand=True)
            if theme.LAST_PAL:                               # built after the theme pass of the launcher: colour it like the rest
                theme.apply_theme_tree(self.writing, theme.LAST_PAL)
                self.apply_theme_extras(theme.LAST_PAL)

    def _build_side(self):
        side = tk.Frame(self.panes)
        self.panes.add(side, minsize=220, width=300)
        self.side_tabs = ttk.Notebook(side)
        self.side_tabs.pack(fill="both", expand=True)
        chapters = tk.Frame(self.side_tabs)
        marks = tk.Frame(self.side_tabs)
        favs = tk.Frame(self.side_tabs)
        self.side_tabs.add(chapters, text="Chapters")
        self.side_tabs.add(marks, text="Bookmarks")
        self.side_tabs.add(favs, text="Favorites")
        row = tk.Frame(chapters)
        row.pack(fill="x", pady=(4, 2))
        self.filter_var = tk.StringVar()
        entry = tk.Entry(row, textvariable=self.filter_var)
        entry.pack(side="left", fill="x", expand=True, padx=(2, 4))
        self.filter_var.trace_add("write", lambda *a: self.fill_chapters())
        self.unread_var = tk.BooleanVar(value=False)
        tk.Checkbutton(row, text="Unread only", variable=self.unread_var, command=self.fill_chapters).pack(side="left")
        wrap = tk.Frame(chapters)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        self.tree.bind("<<TreeviewOpen>>", lambda e: self._remember_open(True))
        self.tree.bind("<<TreeviewClose>>", lambda e: self._remember_open(False))
        self.open_nodes = set()
        self.tree_legend = tk.Label(chapters, text="✓ read   ★ favorite   🔖 bookmark", anchor="w", fg="#888888")
        self.tree_legend.pack(fill="x")
        self.marks_list = tk.Listbox(marks, activestyle="none", exportselection=False)
        self.marks_list.pack(fill="both", expand=True, pady=(4, 2))
        self.marks_list.bind("<Double-Button-1>", lambda e: self.jump_bookmark())
        mrow = tk.Frame(marks)
        mrow.pack(fill="x")
        for text, cmd in (("Jump", self.jump_bookmark), ("Edit note", self.edit_bookmark), ("Delete", self.delete_bookmark)):
            tk.Button(mrow, text=text, command=cmd).pack(side="left", padx=2, pady=2)
        self.favs_list = tk.Listbox(favs, activestyle="none", exportselection=False)
        self.favs_list.pack(fill="both", expand=True, pady=(4, 2))
        self.favs_list.bind("<Double-Button-1>", lambda e: self.open_favourite())
        tk.Button(favs, text="Open", command=self.open_favourite).pack(anchor="w", padx=2, pady=2)
        self.fav_ids, self.tree_ids = [], {}

    def _build_reader(self):
        right = tk.Frame(self.panes)
        self.panes.add(right, minsize=360)
        bar = tk.Frame(right)
        bar.pack(fill="x", pady=(0, 4))
        self.buttons = {}
        for key, text, cmd in (("back", "◀ Back", self.go_previous), ("up", "⬆ Up", self.go_up), ("start", "⌂ Start", self.go_start),
                               ("next", "⏭ Next unread", self.go_next_unread), ("fav", "☆ Favorite", self.toggle_fav),
                               ("mark", "🔖 Bookmark", self.add_bookmark), ("read", "✓ Mark read", self.toggle_read),
                               ("smaller", "A−", lambda: self.change_size(-1)), ("bigger", "A+", lambda: self.change_size(1)),
                               ("web", "Open in browser", self.open_in_browser)):
            btn = tk.Button(bar, text=text, command=cmd)
            btn.pack(side="left", padx=2)
            self.buttons[key] = btn
        self.title_label = tk.Label(right, text="", font=("Georgia", 16, "bold"), anchor="w", justify="left", wraplength=640)
        self.title_label.pack(fill="x", padx=6)
        self.page = tk.Frame(right)
        self.page.pack(fill="both", expand=True)
        self.text = tk.Text(self.page, wrap="word", padx=16, pady=10, borderwidth=0, state="disabled", spacing3=8,
                            font=("Georgia", self.size), cursor="arrow")
        tsb = ttk.Scrollbar(self.page, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=self._scrolled(tsb))
        self.text.pack(side="left", fill="both", expand=True)
        tsb.pack(side="right", fill="y")
        self.text.bind("<Control-MouseWheel>", lambda e: self.change_size(1 if e.delta > 0 else -1) or "break")
        self.text.bind("<Control-Button-4>", lambda e: self.change_size(1) or "break")
        self.text.bind("<Control-Button-5>", lambda e: self.change_size(-1) or "break")
        self.choice_targets = []
        link, muted = self._text_colors()
        self.text.tag_configure("end_note", foreground=muted)
        self.text.tag_configure("choice_head", foreground=muted, spacing1=10)
        self.text.tag_configure("choice", underline=False, lmargin1=18, lmargin2=34, spacing1=3, spacing3=3)
        self.text.tag_bind("choice", "<Enter>", lambda e: self.text.config(cursor="hand2"))
        self.text.tag_bind("choice", "<Leave>", lambda e: self.text.config(cursor="arrow"))
        self.text.mark_set("choices_at", "1.0")
        self.text.mark_gravity("choices_at", "left")

    def _scrolled(self, bar):
        def set_(a, b):
            bar.set(a, b)
            self.schedule_read_check()
        return set_

    # ------------------------------------------------------------------ the stories
    def say(self, text):
        self.status.config(text=text)

    def refresh_stories(self, select=None):
        titles = [e["title"] for e in self.lib.entries]
        self.story_box.config(values=titles)
        ids = self.lib.ids()
        if not ids:
            self.sid = ""
            self.story = None
            self.story_box.set("")
            self.clear_reader(self.EMPTY_TEXT)
            self.fill_chapters()
            self.update_buttons()
            return
        want = select or self.sid or (self.cfg.get("story") if self.cfg.get("story") in ids else ids[0])
        if want not in ids:
            want = ids[0]
        self.open_story(want)

    def pick_story(self):
        i = self.story_box.current()
        if 0 <= i < len(self.lib.entries):
            self.open_story(self.lib.entries[i]["id"])

    def open_story(self, sid):
        self.leave_chapter()
        self.sid = sid
        self.story = self.lib.story(sid)
        entry = self.lib.entry(sid)
        self.story_box.set(entry["title"])
        self.cfg["story"] = sid
        self.history.clear()
        self.save_cfg()
        self.fill_chapters()
        self.fill_side_lists()
        self.update_progress()
        self.update_buttons()
        last = self.lib.last(sid)
        start = last["cid"] if last and last["cid"] in self.story.chapters else self.story.start
        self.open_chapter(start, frac=last["frac"] if last and last["cid"] == start else 0.0, remember=False)

    def add_story(self):
        raw = self.ask_address(self)
        if not raw:
            return False
        found = ce.detect(raw)
        if found is None:
            self.inform(self, "Add a story", "That isn't an address Toolbox can read. It works with CYOC "
                        "chapters (Writing.com stories are in the Writing.com tab).")
            return False
        site, cid, url = found
        self.busy = True
        self.say("Getting the first chapter...")

        def work():
            story = ce.Story({"id": ce.story_id(site, cid), "start": cid})
            ce.fetch_chapter(self.fetch, site, url, story)
            return story

        def done(story, error):
            self.busy = False
            if error is not None:
                self.say("")
                self.inform(self, "Add a story", f"The first chapter couldn't be downloaded: {error}")
                return
            e = self.lib.add(site, cid, url, story.chapters[cid]["title"] or "")
            self.lib.save_story(story)
            self.refresh_stories(e["id"])
            self.say("Added. A chapter is downloaded when you open it.")
        self.background(work, done)
        return True

    def download_all(self):
        """Download every chapter that is linked to but not on this computer yet, one after another (a second click stops it)."""
        if self._dl_stop is not None:
            self._dl_stop.set()
            return False
        if not self.sid or self.story is None or self.busy:
            return False
        sid, site = self.sid, ce.site_of(self.lib.entry(self.sid)["url"])
        if site is None or not self.story.pending():
            self.say("Every chapter that is known is already downloaded." if site is not None else "This story can't be downloaded.")
            return False
        stop = self._dl_stop = threading.Event()
        work_story = ce.Story({"id": sid, "start": self.story.start}, dict(self.story.chapters))
        progress = {"done": 0, "failed": set()}
        self.dl_all_btn.config(text="Stop downloading")

        def work():
            labels = work_story.label_map()
            while not stop.is_set():
                todo = [c for c in work_story.pending() if c not in progress["failed"]]
                if not todo:
                    break
                cid = todo[0]
                try:
                    ce.fetch_chapter(self.fetch, site, cid, work_story, label=labels.get(cid, ""))
                    progress["done"] += 1
                except Exception:                      # noqa: BLE001 - this chapter is skipped, the rest goes on
                    progress["failed"].add(cid)
                labels = work_story.label_map()
                stop.wait(self.DL_PAUSE)                # not faster than a person clicking: easy on the site
            return True

        def watch():
            if self._dl_stop is stop and self.alive:
                left = len([c for c in work_story.pending() if c not in progress["failed"]])
                self.say(f"Downloading chapters... {progress['done']} done, {left} to go")
                self.after(700, watch)

        def done(_result, error):
            self._dl_stop = None
            self.dl_all_btn.config(text="Download all")
            if sid == self.sid and self.story is not None:
                self.story.chapters.update(work_story.chapters)
                self.lib.save_story(self.story)
                self.fill_chapters()
                self.update_progress()
            n, bad = progress["done"], len(progress["failed"])
            self.say(f"{n} chapters downloaded" + (f", {bad} couldn't be" if bad else "") + ("." if not stop.is_set() else " (stopped)."))
        self.background(work, done)
        watch()
        return True

    def rename_story(self):
        if not self.sid:
            return False
        name = self.ask_text(self, "Rename story", "Name:", self.lib.entry(self.sid)["title"])
        if name and self.lib.rename(self.sid, name):
            self.refresh_stories(self.sid)
            return True
        return False

    def remove_story(self):
        if not self.sid:
            return False
        if not self.confirm(self, "Remove story", f"Remove \"{self.lib.entry(self.sid)['title']}\" with all its downloaded "
                            "chapters, bookmarks and reading progress from this computer?"):
            return False
        self.leave_chapter(save=False)
        self.lib.remove(self.sid)
        self.sid = ""
        self.refresh_stories()
        return True

    # ------------------------------------------------------------------ the chapter list
    def label_for(self, cid, depth=0, sets=None, labels=None):
        read, fav, marks = sets or self.marker_sets()
        flags = ("✓ " if cid in read else "") + ("★ " if cid in fav else "") + ("🔖 " if cid in marks else "")
        later = "" if cid in self.story.chapters else "↧ "          # not downloaded yet: it is when it is opened
        return "   " * min(depth, 12) + flags + later + self.story.display_title(cid, labels)

    def marker_sets(self):
        return (self.lib.read_set(self.sid), set(self.lib.favourites(self.sid)),
                {m["cid"] for m in self.lib.bookmarks(self.sid)})

    def fill_chapters(self):
        self.tree.delete(*self.tree.get_children())
        self.tree_ids = {}
        if self.story is None:
            return
        needle = self.filter_var.get().strip().casefold()
        only_unread = self.unread_var.get()
        flat = bool(needle or only_unread)
        sets = self.marker_sets()
        read = sets[0]
        labels = self.story.label_map()
        stack = []                                  # (depth, cid): the chain of parents of the next chapter
        for cid, depth in self.story.outline():
            ch = self.story.chapters.get(cid, {})
            if needle and needle not in (self.story.display_title(cid, labels) + " " + ch.get("text", "")).casefold():
                continue
            if only_unread and cid in read:
                continue
            while stack and stack[-1][0] >= depth:
                stack.pop()
            parent = "" if flat or not stack else stack[-1][1]
            self.tree.insert(parent, "end", iid=cid, text=self.label_for(cid, 0, sets, labels), open=flat or cid in self.open_nodes)
            self.tree_ids[cid] = True
            stack.append((depth, cid))
        self.reselect(self.cid)

    def _remember_open(self, opened):
        sel = self.tree.focus()
        if sel:
            (self.open_nodes.add if opened else self.open_nodes.discard)(sel)

    def reselect(self, cid):
        if cid in self.tree_ids:
            self._selecting = True
            try:
                up = self.tree.parent(cid)
                while up:                           # the chapter being read is always visible: its ancestors open
                    self.tree.item(up, open=True)
                    self.open_nodes.add(up)
                    up = self.tree.parent(up)
                self.tree.selection_set(cid)
                self.tree.see(cid)
            finally:
                self._selecting = False

    _selecting = False

    def refresh_row(self, cid):
        if cid in self.tree_ids and self.story is not None:
            self.tree.item(cid, text=self.label_for(cid, 0))

    def on_tree_select(self, _event=None):
        if self._selecting:
            return
        sel = self.tree.selection()
        if sel and sel[0] != self.cid:
            self.open_chapter(sel[0])

    def fill_side_lists(self):
        self.marks_list.delete(0, "end")
        self.favs_list.delete(0, "end")
        self.fav_ids = []
        if self.story is None:
            return
        self.marks_cache = self.lib.bookmarks(self.sid)
        labels = self.story.label_map()
        for m in self.marks_cache:
            self.marks_list.insert("end", f"{self.story.display_title(m['cid'], labels)} - {int(m['frac'] * 100)}%" + (f"  \"{m['note']}\"" if m["note"] else ""))
        for cid in self.lib.favourites(self.sid):
            self.fav_ids.append(cid)
            self.favs_list.insert("end", self.story.display_title(cid, labels))

    def update_progress(self):
        if self.story is None:
            self.progress_label.config(text="")
            self.bar["value"] = 0
            return
        done, total = self.lib.progress(self.sid)
        pending = len(self.story.pending())
        self.progress_label.config(text=f"Read {done} of {total} saved chapters" + (f"  ({pending} more not opened yet)" if pending else ""))
        self.bar["value"] = 100 * done / total if total else 0

    def update_buttons(self):
        have = bool(self.sid) and self.story is not None
        for key in ("back", "up", "start", "next", "fav", "mark", "read", "smaller", "bigger"):
            self.buttons[key].config(state="normal" if have else "disabled")
        self.buttons["web"].config(state="normal" if have else "disabled")
        for btn in (self.rename_btn, self.remove_btn):
            btn.config(state="normal" if have else "disabled")
        if have and self.cid:
            on = self.cid in self.lib.favourites(self.sid)
            self.buttons["fav"].config(text="★ Favorite" if on else "☆ Favorite")
            isread = self.cid in self.lib.read_set(self.sid)
            self.buttons["read"].config(text="✓ Read" if isread else "✓ Mark read")

    # ------------------------------------------------------------------ reading a chapter
    def clear_reader(self, message=""):
        self.cid = ""
        self.title_label.config(text="")
        self.show_text(message)

    def show_text(self, text):
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.mark_set("choices_at", "end-1c")
        self.choice_targets = []
        self.text.config(state="disabled")

    def open_chapter(self, cid, frac=0.0, remember=True):
        """Show a chapter; when it hasn't been downloaded yet, get it first (this is the only time a chapter is downloaded)."""
        if self.story is None:
            return False
        if cid not in self.story.chapters:
            self.fetch_one(cid, frac, remember)
            return True
        self.leave_chapter()
        if remember and self.cid and self.cid != cid:
            self.history.append(self.cid)
        self.cid = cid
        ch = self.story.chapters[cid]
        self.title_label.config(text=self.story.display_title(cid))
        self.show_text(ch.get("text") or "This page only lists the ways on - pick one below.")
        self.text.yview_moveto(frac)
        self.make_choices(ch)
        self.reselect(cid)
        self.update_buttons()
        self.schedule_read_check()
        return True

    def make_choices(self, ch):
        """The ways on from this chapter, written as clickable lines at the end of the text itself; none means the path ends."""
        read = self.lib.read_set(self.sid)
        self.text.config(state="normal")
        self.text.delete("choices_at", "end")
        for tag in self.text.tag_names():
            if tag.startswith("go_"):
                self.text.tag_delete(tag)
        self.choice_targets = []
        choices = ch.get("choices", [])
        if not choices:
            self.text.insert("end", "\n— The end of this path. —", "end_note")
        else:
            self.text.insert("end", "\nWhat now?\n", "choice_head")
            link = self._text_colors()[0]
            for i, c in enumerate(choices):
                if not c["to"]:                                # words without a chapter behind them (never archived)
                    self.text.insert("end", f"▹ {c['label']}  (not available)\n", ("choice", "end_note"))
                    self.choice_targets.append("")
                    continue
                have = c["to"] in self.story.chapters
                mark = "✓ " if c["to"] in read else ("" if have else "↧ ")
                tag = f"go_{i}"
                self.text.tag_configure(tag, foreground=link)
                self.text.tag_bind(tag, "<Button-1>", lambda e, to=c["to"]: self.open_chapter(to))
                self.text.tag_bind(tag, "<Enter>", lambda e, t=tag: self.text.tag_configure(t, underline=True))
                self.text.tag_bind(tag, "<Leave>", lambda e, t=tag: self.text.tag_configure(t, underline=False))
                self.text.insert("end", f"▸ {mark}{c['label']}\n", ("choice", tag))
                self.choice_targets.append(c["to"])
        self.text.config(state="disabled")

    def fetch_one(self, cid, frac=0.0, remember=True):
        if cid in self._fetching:
            return
        self._fetching.add(cid)
        site = ce.site_of(self.lib.entry(self.sid)["url"])
        sid = self.sid
        label = self.story.label_map().get(cid, "")
        self.say("Downloading the chapter...")

        def work():
            story = ce.Story({"id": sid, "start": self.story.start}, {})
            ce.fetch_chapter(self.fetch, site, cid, story, label=label)
            return story.chapters[cid]

        def done(chapter, error):
            self._fetching.discard(cid)
            if error is not None:
                self.say(f"That chapter couldn't be downloaded: {error}")
                return
            if sid != self.sid:
                return
            self.story.chapters[cid] = chapter
            self.lib.save_story(self.story)
            self.fill_chapters()
            self.update_progress()
            self.say("")
            self.open_chapter(cid, frac, remember)
        self.background(work, done)

    def schedule_read_check(self):
        if self._read_job is None and self.cid:
            self._read_job = self.after(READ_AFTER_MS, self.check_read)

    def check_read(self):
        self._read_job = None
        if not self.alive or not self.cid or self.story is None or not self.winfo_exists():
            return
        if self.text.yview()[1] >= READ_AT and self.lib.set_read(self.sid, self.cid):
            self.refresh_row(self.cid)
            self.update_progress()
            self.update_buttons()
            self.make_choices(self.story.chapters[self.cid])

    def leave_chapter(self, save=True):
        """Remember the place in the chapter on screen."""
        if self._read_job is not None:
            self.after_cancel(self._read_job)
            self._read_job = None
        if save and self.cid and self.sid and self.lib.entry(self.sid) is not None:
            self.lib.set_last(self.sid, self.cid, self.text.yview()[0])

    def go_previous(self):
        while self.history:
            cid = self.history.pop()
            if cid in self.story.chapters:
                self.open_chapter(cid, remember=False)
                return True
        return False

    def go_up(self):
        parent = self.story.parent_of(self.cid) if self.cid else ""
        if parent:
            self.open_chapter(parent)
            return True
        return False

    def go_start(self):
        return self.open_chapter(self.story.start)

    def go_next_unread(self):
        nxt = self.story.next_unread(self.lib.read_set(self.sid), self.cid)
        if not nxt:
            self.say("Every chapter found so far has been read.")
            return False
        return self.open_chapter(nxt)

    def toggle_fav(self):
        if not self.cid:
            return False
        self.lib.toggle_fav(self.sid, self.cid)
        self.refresh_row(self.cid)
        self.fill_side_lists()
        self.update_buttons()
        return True

    def toggle_read(self):
        if not self.cid:
            return False
        self.lib.set_read(self.sid, self.cid, self.cid not in self.lib.read_set(self.sid))
        self.refresh_row(self.cid)
        self.update_progress()
        self.update_buttons()
        self.make_choices(self.story.chapters[self.cid])
        return True

    def add_bookmark(self):
        if not self.cid:
            return False
        note = self.ask_text(self, "Bookmark", "A note for this place (you can leave it empty):")
        if note is None:
            return False
        self.lib.add_bookmark(self.sid, self.cid, self.text.yview()[0], note)
        self.refresh_row(self.cid)
        self.fill_side_lists()
        self.say("Bookmarked.")
        return True

    def jump_bookmark(self):
        sel = self.marks_list.curselection()
        if not sel:
            return False
        m = self.marks_cache[sel[0]]
        return self.open_chapter(m["cid"], m["frac"])

    def edit_bookmark(self):
        sel = self.marks_list.curselection()
        if not sel:
            return False
        note = self.ask_text(self, "Bookmark", "Note:", self.marks_cache[sel[0]]["note"])
        if note is None:
            return False
        self.lib.edit_bookmark(self.sid, sel[0], note)
        self.fill_side_lists()
        return True

    def delete_bookmark(self):
        sel = self.marks_list.curselection()
        if not sel:
            return False
        cid = self.marks_cache[sel[0]]["cid"]
        self.lib.remove_bookmark(self.sid, sel[0])
        self.refresh_row(cid)
        self.fill_side_lists()
        return True

    def open_favourite(self):
        sel = self.favs_list.curselection()
        return bool(sel) and self.open_chapter(self.fav_ids[sel[0]])

    def change_size(self, step):
        i = FONT_SIZES.index(self.size) + step
        if 0 <= i < len(FONT_SIZES):
            self.size = FONT_SIZES[i]
            self.text.config(font=("Georgia", self.size))
            self.save_cfg()
        return "break"

    def open_in_browser(self):
        if not self.sid:
            return False
        url = (self.story.chapters[self.cid].get("url") if self.cid else "") or self.lib.entry(self.sid)["url"]
        self.open_browser(url)
        return True

    def save_cfg(self):
        self.cfg["size"] = self.size
        save_config({self.CFG_KEY: self.cfg})

    def destroy(self):
        if getattr(self, "writing", None) is not None:
            self.writing.destroy()
        self.leave_chapter()
        super().destroy()
