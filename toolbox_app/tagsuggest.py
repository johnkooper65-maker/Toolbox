"""Tag suggestions under a text box, like the search box on rule34.xxx: type a few letters of the tag you are on and a
list of matching tags (from every category: general, character, artist, copyright, ...) drops down."""
import json
import re
import threading
import tkinter as tk
from urllib.parse import quote

AUTOCOMPLETE_URL = "https://api.rule34.xxx/autocomplete.php?q="
MIN_CHARS = 2
SKIP_KEYS = {"Up", "Down", "Return", "KP_Enter", "Escape", "Tab", "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L",
             "Alt_R", "Left", "Right", "Home", "End", "ISO_Left_Tab"}
LEAD = "-~("                                                     # a tag may start with - (leave out) or ~ (or)


def parse_suggestions(data, limit=15):
    """[(tag, label)] from rule34's answer: [{"label": "cat (1234)", "value": "cat"}, ...]. Anything else gives []."""
    if isinstance(data, (bytes, str)):
        try:
            data = json.loads(data)
        except ValueError:
            return []
    out, seen = [], set()
    if not isinstance(data, list):
        return out
    for item in data:
        if isinstance(item, dict):
            value = str(item.get("value") or item.get("name") or item.get("label") or "").strip()
            label = str(item.get("label") or value).strip()
        else:
            value = label = str(item).strip()
        if not value or " " in value or value in seen:
            continue
        seen.add(value)
        out.append((value, label))
        if len(out) >= limit:
            break
    return out


def rule34_tags(prefix, get=None, credentials=None):
    """Matching tags from every category on rule34.xxx for what has been typed so far (never raises)."""
    prefix = str(prefix or "").strip().lower()
    if len(prefix) < MIN_CHARS:
        return []
    url = AUTOCOMPLETE_URL + quote(prefix, safe="")
    uid, key = credentials if credentials is not None else _credentials()
    if uid and key:
        url += "&user_id=%s&api_key=%s" % (quote(str(uid)), quote(str(key)))
    try:
        if get is None:
            from toolbox_app import silly_engine as se
            get = se.http_get
        return parse_suggestions(get(url).decode("utf-8", errors="replace"))
    except Exception:                                            # noqa: BLE001 - suggestions are only a convenience
        return []


def _credentials():
    try:
        from toolbox_app.tools import r34
        return r34.credentials()
    except Exception:                                            # noqa: BLE001
        return "", ""


def split_token(text, cursor):
    """(start, end, lead, word) of the tag the cursor is in: lead is a leading - ~ ( and word is the rest."""
    cursor = max(0, min(cursor, len(text)))
    start = cursor
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    end = cursor
    while end < len(text) and not text[end].isspace():
        end += 1
    token = text[start:end]
    lead = ""
    while token and token[0] in LEAD:
        lead += token[0]
        token = token[1:]
    return start, end, lead, token


def apply_choice(text, cursor, value):
    """(new text, new cursor) with the tag at the cursor replaced by `value` plus a space."""
    start, end, lead, _word = split_token(text, cursor)
    rest = text[end:]
    new = text[:start] + lead + value + " " + rest.lstrip()
    return new, len(text[:start] + lead + value) + 1


class TagSuggest:
    """Attach to a tk.Entry. fetch(prefix) -> [(tag, label)] runs in a thread. Up/Down pick, Tab or Enter (on a
    highlighted tag) or a click fills it in, Escape closes the list. enabled() can switch the help off."""

    def __init__(self, entry, owner, fetch, enabled=None, delay=220):
        self.entry, self.owner, self.fetch, self.enabled, self.delay = entry, owner, fetch, enabled, delay
        self.items, self.cache, self.pop, self.box = [], {}, None, None
        self._job = self._poll_job = None
        self._want = ""
        self._result = None
        self.chosen = -1
        tag = "TagSuggest%d" % id(self)
        self._tag = tag
        entry.bindtags((tag,) + tuple(entry.bindtags()))
        entry.bind_class(tag, "<KeyRelease>", self.on_key)
        entry.bind_class(tag, "<Down>", lambda e: self.move(1))
        entry.bind_class(tag, "<Up>", lambda e: self.move(-1))
        entry.bind_class(tag, "<Tab>", lambda e: self.accept_current())
        entry.bind_class(tag, "<Return>", lambda e: self.accept_current())
        entry.bind_class(tag, "<KP_Enter>", lambda e: self.accept_current())
        entry.bind_class(tag, "<Escape>", lambda e: self.escape())
        entry.bind_class(tag, "<FocusOut>", lambda e: self.entry.after(180, self.hide))
        entry.bind_class(tag, "<Destroy>", lambda e: self.close())

    # ---- typing
    def on_key(self, event):
        if event.keysym in SKIP_KEYS:
            return None
        if self._job is not None:
            self.entry.after_cancel(self._job)
        self._job = self.entry.after(self.delay, self.lookup)
        return None

    def current_word(self):
        text = self.entry.get()
        try:
            cursor = self.entry.index("insert")
        except tk.TclError:
            cursor = len(text)
        return split_token(text, cursor)[3].lower()

    def lookup(self):
        self._job = None
        if self.enabled is not None and not self.enabled():
            self.hide()
            return
        word = self.current_word()
        if len(word) < MIN_CHARS:
            self.hide()
            return
        if word in self.cache:
            self.show(self.cache[word], word)
            return
        self._want = word

        def run():
            try:
                res = list(self.fetch(word))
            except Exception:                                    # noqa: BLE001
                res = []
            self._result = (word, res)

        threading.Thread(target=run, daemon=True).start()
        if self._poll_job is None:
            self._poll_job = self.entry.after(40, self.poll)

    def poll(self):
        self._poll_job = None
        try:
            if not self.entry.winfo_exists():
                return
        except tk.TclError:
            return
        res = self._result
        if res is None:
            self._poll_job = self.entry.after(40, self.poll)
            return
        self._result = None
        word, items = res
        self.cache[word] = items
        if word == self.current_word():
            self.show(items, word)

    # ---- the list
    def show(self, items, word):
        items = [it for it in items if it[0].lower() != word][:12]
        self.items = items
        if not items:
            self.hide()
            return
        if self.pop is None:
            self.pop = tk.Toplevel(self.entry)
            self.pop.wm_overrideredirect(True)
            try:
                self.pop.attributes("-topmost", True)
            except tk.TclError:
                pass
            self.box = tk.Listbox(self.pop, activestyle="none", exportselection=False, borderwidth=1, relief="solid",
                                  font=("Segoe UI", 10))
            self.box.pack(fill="both", expand=True)
            self.box.bind("<ButtonRelease-1>", self.on_click)
        self.recolor()
        self.box.delete(0, "end")
        for _v, label in items:
            self.box.insert("end", label)
        self.box.configure(height=min(len(items), 10))
        self.chosen = -1
        self.place()

    def recolor(self):
        try:
            bg, fg = self.entry.cget("bg"), self.entry.cget("fg")
            sel = self.entry.cget("selectbackground")
            self.box.configure(bg=bg, fg=fg, selectbackground=sel, selectforeground=self.entry.cget("selectforeground"),
                               highlightthickness=0)
        except tk.TclError:
            pass

    def place(self):
        try:
            self.entry.update_idletasks()
            x = self.entry.winfo_rootx()
            y = self.entry.winfo_rooty() + self.entry.winfo_height()
            w = max(self.entry.winfo_width(), 220)
            self.pop.geometry("%dx%d+%d+%d" % (w, self.box.winfo_reqheight(), x, y))
        except tk.TclError:
            pass

    def visible(self):
        return self.pop is not None and bool(self.items)

    def hide(self):
        if self.pop is not None:
            try:
                self.pop.destroy()
            except tk.TclError:
                pass
        self.pop = self.box = None
        self.items, self.chosen = [], -1

    def move(self, step):
        if not self.visible():
            return None
        self.chosen = (self.chosen + step) % len(self.items) if self.chosen >= 0 else (0 if step > 0 else len(self.items) - 1)
        self.box.selection_clear(0, "end")
        self.box.selection_set(self.chosen)
        self.box.see(self.chosen)
        return "break"

    def accept_current(self):
        """Tab or Enter: fill in the highlighted tag (Tab takes the first one when none is highlighted)."""
        if not self.visible():
            return None
        if self.chosen < 0:
            return None                                          # Enter keeps meaning "search"
        self.accept(self.items[self.chosen][0])
        return "break"

    def on_click(self, event):
        try:
            i = self.box.nearest(event.y)
        except tk.TclError:
            return
        if 0 <= i < len(self.items):
            self.accept(self.items[i][0])

    def accept(self, value):
        text = self.entry.get()
        try:
            cursor = self.entry.index("insert")
        except tk.TclError:
            cursor = len(text)
        new, at = apply_choice(text, cursor, value)
        self.entry.delete(0, "end")
        self.entry.insert(0, new)
        self.entry.icursor(at)
        self.hide()
        self.entry.focus_set()

    def escape(self):
        if self.visible():
            self.hide()
            return "break"
        return None

    def close(self):
        for job in (self._job, self._poll_job):
            if job is not None:
                try:
                    self.entry.after_cancel(job)
                except Exception:                                # noqa: BLE001
                    pass
        self._job = self._poll_job = None
        self.hide()
