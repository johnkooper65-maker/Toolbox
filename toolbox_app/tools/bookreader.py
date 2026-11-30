"""Book reader: read an EPUB (or MOBI / FB2) like a real book.  The pages are laid out for you and shown as an open book
on a desk: two pages side by side, the stack of pages on each side, the shading at the spine, and a page that turns when
you click, press an arrow or scroll.  Paper, sepia and night looks; contents, bookmarks, search; it remembers where you
were in every book.  The page drawing is in toolbox_app/book_engine.py."""
import time
from collections import OrderedDict
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk

from toolbox_app import book_engine as be
from toolbox_app import core
from toolbox_app.core import BaseTool, load_config, log_error, save_config

SETTINGS_KEY = "bookreader"
TURN_MS = 280
TURN_FAST_MS = 170                                            # when several turns are lined up
MAX_QUEUED = 4
MAX_RECENT = 14
SHELF_W, SHELF_H = 118, 168


class _Desk(tk.Canvas):
    """The table: it draws its own colours, so the app theme leaves it alone."""
    _own_bg = True

    def recolor(self, pal):
        pass


class BookReaderTool(BaseTool):
    TITLE = "Book reader"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.theme_chosen = self.cfg.get("theme") in be.THEMES          # until the person picks a look, it follows dark / light mode
        self.theme = self.cfg.get("theme") if self.theme_chosen else "paper"
        self.pal = None
        self.fontsize = self.cfg.get("fontsize") if self.cfg.get("fontsize") in be.FONT_SIZES else be.DEFAULT_FONT
        self.want_double = self.cfg.get("double", True) is not False
        self.book = None
        self.spread_list = [(None, None)]
        self.spread_i = 0
        self.busy = False
        self.photo = None
        self.anim = None
        self.queued = None                                        # a turn asked for while one is still running
        self._spread_cache = OrderedDict()
        self._prefetch_job = None
        self._key_ids = []
        self._save_job = None
        self._resize_job = None
        self._wheel_at = 0.0
        self._token = 0
        self._shelf_photos = []
        self._shelf_hits = []
        self.panel = None
        self.msg = ""
        self._build()
        self._bind_keys()
        self.show_shelf()
        self.start_polling()

    # ------------------------------------------------------------------ the window
    def _build(self):
        b = self.body
        self.canvas = _Desk(b, bg="#2a1c14", highlightthickness=0, bd=0, height=520)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self.on_wheel(e, 120))
        self.canvas.bind("<Button-5>", lambda e: self.on_wheel(e, -120))
        self.canvas.bind("<Button-3>", self.on_right_click)

        bar = tk.Frame(b)
        bar.pack(fill="x", padx=10, pady=(6, 0))
        self.open_btn = tk.Button(bar, text="Open a book...", command=self.open_dialog)
        self.open_btn.pack(side="left")
        self.shelf_btn = tk.Button(bar, text="Shelf", command=self.close_book)
        self.shelf_btn.pack(side="left", padx=(6, 0))
        self.toc_btn = tk.Button(bar, text="☰ Contents", command=self.toggle_panel)
        self.toc_btn.pack(side="left", padx=(14, 0))
        self.smaller_btn = tk.Button(bar, text="A−", width=3, command=lambda: self.change_font(-1))
        self.smaller_btn.pack(side="left", padx=(14, 0))
        self.bigger_btn = tk.Button(bar, text="A+", width=3, command=lambda: self.change_font(1))
        self.bigger_btn.pack(side="left", padx=(4, 0))
        self.theme_btn = tk.Button(bar, text="", width=11, command=self.cycle_theme)
        self.theme_btn.pack(side="left", padx=(14, 0))
        self.pages_btn = tk.Button(bar, text="", width=11, command=self.toggle_double)
        self.pages_btn.pack(side="left", padx=(6, 0))
        self.mark_btn = tk.Button(bar, text="\U0001F516 Bookmark", command=self.toggle_bookmark)
        self.mark_btn.pack(side="left", padx=(14, 0))
        self.find_var = tk.StringVar()
        self.find_entry = tk.Entry(bar, textvariable=self.find_var, width=18)
        self.find_entry.pack(side="right")
        self.find_entry.bind("<Return>", lambda e: self.find_next())
        tk.Button(bar, text="Find", command=self.find_next).pack(side="right", padx=(0, 4))

        row = tk.Frame(b)
        row.pack(fill="x", padx=10, pady=(6, 8))
        self.status = tk.Label(row, text="", anchor="w", font=("Segoe UI", 9), fg="#666666")
        self.status.pack(side="left")
        self.slider = tk.Scale(row, from_=0, to=1, orient="horizontal", showvalue=0, length=360, sliderlength=18,
                               command=lambda v: None)
        self.slider.pack(side="right", fill="x", expand=True, padx=(16, 0))
        self.slider.bind("<ButtonRelease-1>", self.on_slider)
        self.update_buttons()

    def _bind_keys(self):
        top = self.winfo_toplevel()

        def typing():
            try:
                return top.focus_get().winfo_class() in ("Entry", "Text", "TEntry", "Spinbox", "TCombobox")
            except (AttributeError, KeyError, tk.TclError):
                return False

        def bind(seq, fn, always=False):
            def run(e):
                if not self.winfo_exists() or not self.winfo_ismapped() or not self.is_foreground():
                    return None
                if not always and typing():
                    return None
                fn()
                return "break"
            self._key_ids.append((seq, top.bind(seq, run, add="+")))

        bind("<Right>", lambda: self.turn(1))
        bind("<Left>", lambda: self.turn(-1))
        bind("<space>", lambda: self.turn(1))
        bind("<Next>", lambda: self.turn(1))
        bind("<Prior>", lambda: self.turn(-1))
        bind("<Home>", lambda: self.goto_page(0))
        bind("<End>", lambda: self.goto_page(self.book.page_count - 1) if self.book else None)
        bind("<Control-o>", self.open_dialog, True)
        bind("<Control-f>", lambda: (self.find_entry.focus_set(), self.find_entry.select_range(0, "end")), True)
        bind("<Control-plus>", lambda: self.change_font(1))
        bind("<Control-equal>", lambda: self.change_font(1))
        bind("<Control-minus>", lambda: self.change_font(-1))
        bind("<t>", self.toggle_panel)
        bind("<b>", self.toggle_bookmark)
        bind("<n>", self.cycle_theme)
        bind("<Escape>", self._escape)

    def _unbind_keys(self):
        try:
            top = self.winfo_toplevel()
            for seq, fid in self._key_ids:
                top.unbind(seq, fid)
        except tk.TclError:
            pass
        self._key_ids = []

    def destroy(self):
        self._unbind_keys()
        self.alive = False
        self.save_now()
        if self.book is not None:
            self.book.close()
            self.book = None
        super().destroy()

    def _escape(self):
        if self.panel is not None:
            self.close_panel()

    # ------------------------------------------------------------------ the app's colours
    def apply_theme_extras(self, pal):
        """The desk, the ribbon, the panel and the default page look follow the app's mode, colour scheme and accent."""
        from toolbox_app.theme import luminance
        self.pal = pal
        dark = luminance(pal["bg"]) < .4
        be.set_desk(*be.desk_colors(pal["bg"], dark))
        if not self.theme_chosen:
            self.theme = "night" if dark else "paper"
            self.update_buttons()
        try:
            self.canvas.configure(bg=pal["bg"])
            if self.panel is not None:
                from toolbox_app.theme import apply_theme_tree
                apply_theme_tree(self.panel, pal)
            if self.book is None:
                self.show_shelf()
            elif not self.busy:
                self._drop_anim()
                self.show_spread()
        except tk.TclError:
            pass

    def accent(self):
        return (self.pal or {}).get("accent", "#c0392b")

    # ------------------------------------------------------------------ settings
    def remember(self, **kw):
        self.cfg.update(kw)
        save_config({SETTINGS_KEY: self.cfg})

    def recents(self):
        r = self.cfg.get("recent", [])
        return [x for x in r if isinstance(x, dict) and x.get("path")]

    def save_now(self):
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
            self._save_job = None
        if self.book is None or self.busy:
            return
        path = str(self.book.path)
        entry = {"path": path, "title": self.book.title, "author": self.book.author,
                 "frac": be.progress_fraction(self.current_page(), self.book.page_count), "t": time.time()}
        rec = [entry] + [x for x in self.recents() if x["path"] != path]
        self.remember(recent=rec[:MAX_RECENT], fontsize=self.fontsize, double=self.want_double,
                      **({"theme": self.theme} if self.theme_chosen else {}))

    def _save_soon(self):
        if self._save_job is None:
            self._save_job = self.after(900, self.save_now)

    # ------------------------------------------------------------------ opening books
    def open_dialog(self):
        path = filedialog.askopenfilename(parent=self, title="Open a book", initialdir=self.cfg.get("dir") or str(Path.home()),
                                          filetypes=[("Books", "*.epub *.mobi *.fb2"), ("All files", "*.*")])
        if path:
            self.open_file(path)

    def open_file(self, path):
        """From Explorer (a double-click when Toolbox is the book app) or the right-click Toolbox menu."""
        return self.open_book(path)

    def open_book(self, path, page=None):
        path = str(path)
        if self.busy:
            return False
        if not Path(path).is_file():
            messagebox.showinfo("Book reader", "I can't find that book any more.", parent=self)
            return False
        self.save_now()
        self._token += 1
        token = self._token
        saved = next((x for x in self.recents() if x["path"] == path), None)
        frac = saved["frac"] if saved else 0.0
        self.busy = True
        self.say("Opening the book...")
        fontsize = self.fontsize

        def work():
            book = be.Book(path)
            book.layout(fontsize)
            return book

        def done(book, err):
            self.busy = False
            if token != self._token:
                if book is not None:
                    book.close()
                return
            if err is not None or book is None:
                self.say("")
                self.show_shelf()
                messagebox.showinfo("Book reader", str(err) if isinstance(err, be.BookError) else
                                    "I couldn't open that book.", parent=self)
                return
            if self.book is not None:
                self.book.close()
            self.book = book
            self.remember(dir=str(Path(path).parent))
            self._save_cover(book)
            start = page if page is not None else be.page_from_fraction(frac, book.page_count)
            self.after_layout(start)
        self.background(work, done)
        return True

    def _save_cover(self, book):
        try:
            folder = Path(core.DATA_DIR) / "book_covers"
            folder.mkdir(parents=True, exist_ok=True)
            book.cover(SHELF_W * 2).save(folder / f"{be.book_key(book.path)}.png")
        except Exception:                                         # noqa: BLE001
            pass

    def after_layout(self, page):
        book = self.book
        self.close_panel()
        self.canvas.delete("all")
        self._shelf_hits = []
        self.double = self.effective_double()
        self.spread_list = be.spreads(book.page_count, self.double)
        self.spread_i = be.spread_of_page(page, book.page_count, self.double)
        self.slider.configure(to=max(1, book.page_count - 1))
        self.root_title(book.title)
        self.update_buttons()
        self.say("")
        self.show_spread()
        self.canvas.focus_set()

    def root_title(self, text):
        self.title_label.configure(text=f"{self.TITLE} - {text}" if text else self.TITLE)

    def close_book(self):
        if self.busy:
            return
        self.save_now()
        self._token += 1
        if self.book is not None:
            self.book.close()
            self.book = None
        self._drop_anim()
        self._spread_cache.clear()
        self.close_panel()
        self.root_title("")
        self.update_buttons()
        self.show_shelf()

    # ------------------------------------------------------------------ geometry / state helpers
    def effective_double(self):
        return bool(self.want_double and self.canvas.winfo_width() >= 640)

    def current_page(self):
        left, right = self.spread_list[self.spread_i]
        return right if right is not None else (left if left is not None else 0)

    def canvas_size(self):
        return max(200, self.canvas.winfo_width()), max(200, self.canvas.winfo_height())

    def say(self, text):
        self.msg = text
        self.canvas.delete("msg")
        if text:
            w, h = self.canvas_size()
            self.canvas.create_text(w // 2, h // 2, text=text, fill="#d8c8a8", font=("Georgia", 16, "italic"), tags="msg")

    def update_buttons(self):
        has = self.book is not None
        state = "normal" if has and not self.busy else "disabled"
        for b in (self.toc_btn, self.smaller_btn, self.bigger_btn, self.pages_btn, self.mark_btn, self.shelf_btn):
            b.configure(state=state)
        self.theme_btn.configure(text=f"Look: {be.THEMES[self.theme]['label']}")
        self.pages_btn.configure(text="Two pages" if self.want_double else "One page")
        self.open_btn.configure(state="disabled" if self.busy else "normal")

    # ------------------------------------------------------------------ the shelf (start screen)
    def show_shelf(self):
        c = self.canvas
        self._drop_anim()
        c.delete("all")
        w, h = self.canvas_size()
        self.photo = ImageTk.PhotoImage(be.desk_image((w, h), self.theme))
        c.create_image(0, 0, anchor="nw", image=self.photo, tags="bg")
        c.create_text(w // 2, 52, text="Book reader", fill="#f0e2c4", font=("Georgia", 26, "bold italic"))
        rec = self.recents()
        c.create_text(w // 2, 92, fill="#c9b894", font=("Georgia", 12, "italic"),
                      text="Open an EPUB, MOBI or FB2 book and read it like a real one." if not rec else
                      "Pick up where you left off, or open another book (Ctrl+O).")
        self._shelf_photos = []
        self._shelf_hits = []
        per = max(1, (w - 60) // (SHELF_W + 36))
        x0 = (w - min(len(rec), per) * (SHELF_W + 36) + 36) // 2
        for i, r in enumerate(rec[:per * 2]):
            col, row = i % per, i // per
            x = x0 + col * (SHELF_W + 36)
            y = 130 + row * (SHELF_H + 80)
            img = self._shelf_cover(r)
            ph = ImageTk.PhotoImage(img)
            self._shelf_photos.append(ph)
            c.create_rectangle(x + 5, y + 6, x + SHELF_W + 5, y + SHELF_H + 6, fill="#000000", stipple="gray25", outline="")
            c.create_image(x, y, anchor="nw", image=ph)
            c.create_text(x + SHELF_W // 2, y + SHELF_H + 16, text=(r.get("title") or "")[:26], fill="#f0e2c4",
                          font=("Georgia", 10, "bold"), width=SHELF_W + 20)
            c.create_text(x + SHELF_W // 2, y + SHELF_H + 40, fill="#bfae8a", font=("Georgia", 9),
                          text=f"{round(r.get('frac', 0) * 100)}% read")
            self._shelf_hits.append((x, y, x + SHELF_W, y + SHELF_H + 50, r["path"]))
        if not rec:
            c.create_text(w // 2, h // 2 + 10, text="\U0001F4D6", fill="#d8c8a8", font=("Segoe UI Emoji", 60))
        self.status.configure(text="")
        self.slider.configure(to=1)
        self.slider.set(0)

    def _shelf_cover(self, r):
        try:
            p = Path(core.DATA_DIR) / "book_covers" / f"{be.book_key(r['path'])}.png"
            if p.is_file():
                return Image.open(p).convert("RGB").resize((SHELF_W, SHELF_H), Image.LANCZOS)
        except Exception:                                         # noqa: BLE001
            pass
        img = Image.new("RGB", (SHELF_W, SHELF_H), (96, 62, 40))
        return img

    # ------------------------------------------------------------------ drawing the open book
    def pages_for(self, spread):
        pw = be.book_geometry(*self.canvas_size(), self.double)[0]
        left, right = spread
        L = self.book.render_page(left, pw, self.theme) if left is not None else None
        R = self.book.render_page(right, pw, self.theme) if right is not None else None
        return L, R

    def edges(self):
        n = self.book.page_count
        done = self.current_page()
        return be.edge_thickness(done, n)

    def draw_image(self, img):
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.delete("book")
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo, tags="book")
        self.canvas.tag_lower("book")

    def spread_image(self, i):
        """The whole picture of spread i (the book on the desk).  The last few are kept, so turning back and forth,
        and the page that lands after a turn, cost almost nothing."""
        size = self.canvas_size()
        key = (i, size, self.theme, self.double, self.fontsize, be.DESK, self.book.page_count)
        img = self._spread_cache.get(key)
        if img is not None:
            self._spread_cache.move_to_end(key)
            return img
        L, R = self.pages_for(self.spread_list[i])
        img = be.compose_spread(size, L, R, self.theme, self.double, self.edges_for(i))
        self._spread_cache[key] = img
        while len(self._spread_cache) > 4:
            self._spread_cache.popitem(last=False)
        return img

    def edges_for(self, i):
        left, right = self.spread_list[i]
        page = right if right is not None else (left if left is not None else 0)
        return be.edge_thickness(page, self.book.page_count)

    def show_spread(self):
        if self.book is None or self.busy:
            return
        self.canvas.delete("ribbon")
        self.draw_image(self.spread_image(self.spread_i))
        self.draw_ribbon()
        self.update_status()
        self._save_soon()
        self._prefetch_later()

    # ------------------------------------------------------------------ getting the next pages ready
    def _prefetch_later(self):
        """While you read, draw the pages either side of this spread (one small step at a time, when nothing else is
        happening) so the next turn does not have to wait for them."""
        if self._prefetch_job is not None:
            try:
                self.after_cancel(self._prefetch_job)
            except tk.TclError:
                pass
        steps = []
        for i in (self.spread_i + 1, self.spread_i - 1):
            if 0 <= i < len(self.spread_list):
                steps.append(("pages", i))
        for i in (self.spread_i + 1, self.spread_i - 1):
            if 0 <= i < len(self.spread_list):
                steps.append(("image", i))
        self._prefetch_steps = steps
        self._prefetch_job = self.after(120, self._prefetch_step)

    def _prefetch_step(self):
        self._prefetch_job = None
        if not self.alive or self.book is None or self.busy or self.anim is not None or not self._prefetch_steps:
            return
        kind, i = self._prefetch_steps.pop(0)
        try:
            if 0 <= i < len(self.spread_list):
                if kind == "pages":
                    self.pages_for(self.spread_list[i])
                else:
                    self.spread_image(i)
        except Exception:                                           # noqa: BLE001 - a missed prefetch costs nothing
            return
        if self._prefetch_steps:
            self._prefetch_job = self.after(30, self._prefetch_step)

    def draw_ribbon(self):
        self.canvas.delete("ribbon")
        if self.book is None:
            return
        pw, ph, x, y = be.book_geometry(*self.canvas_size(), self.double)
        left, right = self.spread_list[self.spread_i]
        for page, px in ((left, x), (right, x + (pw if self.double else 0))):
            if page is not None and self.has_bookmark(page):
                rx = px + pw - int(pw * .12)
                w = int(pw * .05)
                self.canvas.create_polygon(rx, y, rx + w, y, rx + w, y + int(ph * .09), rx + w // 2, y + int(ph * .07),
                                           rx, y + int(ph * .09), fill=self.accent(), outline=self.pal["accent_hover"] if self.pal else "#8e2418", tags="ribbon")

    def update_status(self):
        b = self.book
        left, right = self.spread_list[self.spread_i]
        pages = [p + 1 for p in (left, right) if p is not None]
        where = f"Page {pages[0]}" if len(pages) == 1 else f"Pages {pages[0]}-{pages[1]}"
        chapter = b.chapter_of(self.current_page())
        pct = round(be.progress_fraction(self.current_page(), b.page_count) * 100)
        self.status.configure(text=f"{where} of {b.page_count}   {pct}%" + (f"   -   {chapter[:48]}" if chapter else ""))
        self.slider.set(self.current_page())

    # ------------------------------------------------------------------ turning pages
    def turn(self, d):
        if self.book is None or self.busy:
            return
        base = self.queued if self.queued is not None else self.spread_i
        self.goto_spread(base + d)

    def goto_page(self, page):
        if self.book is None or self.busy:
            return
        page = max(0, min(self.book.page_count - 1, int(page)))
        target = be.spread_of_page(page, self.book.page_count, self.double)
        self.goto_spread(target, animate=abs(target - self.spread_i) <= 1)

    def goto_spread(self, i, animate=True):
        i = max(0, min(len(self.spread_list) - 1, i))
        if self.anim is not None:
            if animate and self.double and abs(i - self.spread_i) <= MAX_QUEUED + 1:
                # a page is already turning: this turn follows it (a quick run of turns just flows on, no stopping)
                i = max(self.spread_i - MAX_QUEUED, min(self.spread_i + MAX_QUEUED, i))
                self.queued = None if i == self.spread_i else i
                return
            self._drop_anim()
        if i == self.spread_i:
            return
        old = self.spread_i
        self.spread_i = i
        self.close_panel_if_small()
        if animate and self.double and abs(i - old) == 1:
            self.start_turn(old, i)
        else:
            self.show_spread()

    def close_panel_if_small(self):
        pass

    def start_turn(self, old, new, fast=False):
        forward = new > old
        ol, orr = self.pages_for(self.spread_list[old])
        nl, nr = self.pages_for(self.spread_list[new])
        if forward:
            under_l, under_r, front, back = ol, nr, orr, nl
        else:
            under_l, under_r, front, back = nl, orr, ol, nr
        e_old, e_new = self.edges_for(old), self.edges_for(new)
        edges = ((e_old[0] + e_new[0]) // 2, (e_old[1] + e_new[1]) // 2)
        fa = be.FlipAnimator(self.canvas_size(), under_l, under_r, front, back, forward, self.theme, edges)
        # a run of quick turns goes faster so it can keep up with your fingers
        self.anim = {"t0": time.perf_counter(), "fa": fa, "ms": TURN_FAST_MS if fast else TURN_MS,
                     "leaf": None, "shade": None, "photos": [None, None], "n": 0, "last": time.perf_counter()}
        self.canvas.delete("ribbon")
        self.draw_image(fa.base())
        self.anim["shade"] = self.canvas.create_image(0, 0, anchor="nw", state="hidden", tags="flip")
        self.anim["leaf"] = self.canvas.create_image(0, 0, anchor="nw", state="hidden", tags="flip")
        self.update_status()
        self._turn_frame()

    def _turn_frame(self):
        a = self.anim
        if a is None or not self.alive:
            return
        started = time.perf_counter()
        t = (started - a["t0"]) * 1000.0 / a["ms"]
        if t >= 1.0:
            self.finish_turn()
            return
        ease = t * t * (3 - 2 * t)                                 # starts and ends gently
        c = self.canvas
        try:
            leaf, shade = a["fa"].frame(ease)
            for k, part, slot in (("shade", shade, 0), ("leaf", leaf, 1)):
                if part is None:
                    c.itemconfigure(a[k], state="hidden")
                    continue
                img, px, py = part
                a["photos"][slot] = ImageTk.PhotoImage(img)           # kept so Tk does not lose it
                c.itemconfigure(a[k], image=a["photos"][slot], state="normal")
                c.coords(a[k], px, py)
        except tk.TclError:
            return
        cost = (time.perf_counter() - started) * 1000.0
        gap = (started - a["last"]) * 1000.0                       # time since the previous frame, Tk's drawing included
        a["last"] = started
        if a["n"]:
            a["fa"].tune(max(cost, gap), 38.0)                     # too slow twice running: simpler drawing for the rest
        a["n"] += 1
        self.after(max(1, int(16 - cost)), self._turn_frame)

    def finish_turn(self):
        """The turn has landed.  If more turns were asked for meanwhile, the next one starts straight away."""
        a = self.anim
        self._clear_flip_items(a)
        self.anim = None
        q, self.queued = self.queued, None
        if q is not None and q != self.spread_i and 0 <= q < len(self.spread_list) and self.double:
            old = self.spread_i
            step = old + (1 if q > old else -1)
            self.spread_i = step
            self.queued = q if q != step else None
            self.start_turn(old, step, fast=True)
            return
        self.show_spread()

    def _clear_flip_items(self, a):
        try:
            self.canvas.delete("flip")
        except tk.TclError:
            pass

    def _drop_anim(self):
        """Stop any turn at once (no more turns follow) and forget the queue."""
        a = self.anim
        self.anim = None
        self.queued = None
        if a is not None:
            self._clear_flip_items(a)

    # ------------------------------------------------------------------ mouse
    def on_click(self, e):
        self.canvas.focus_set()
        if self.book is None:
            for x0, y0, x1, y1, path in self._shelf_hits:
                if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                    self.open_book(path)
                    return
            return
        if self.busy:
            return
        w = self.canvas.winfo_width()
        if e.x < w * 0.33:
            self.turn(-1)
        elif e.x > w * 0.67:
            self.turn(1)

    def on_right_click(self, e):
        if self.book is None:
            for x0, y0, x1, y1, path in self._shelf_hits:
                if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                    m = tk.Menu(self, tearoff=0)
                    m.add_command(label="Open", command=lambda: self.open_book(path))
                    m.add_command(label="Take off the shelf", command=lambda: self.forget(path))
                    m.tk_popup(e.x_root, e.y_root)
                    return

    def forget(self, path):
        self.remember(recent=[x for x in self.recents() if x["path"] != path])
        self.show_shelf()

    def on_motion(self, e):
        if self.book is None:
            over = any(x0 <= e.x <= x1 and y0 <= e.y <= y1 for x0, y0, x1, y1, _p in self._shelf_hits)
            self.canvas.configure(cursor="hand2" if over else "arrow")
            return
        w = self.canvas.winfo_width()
        self.canvas.configure(cursor="hand2" if (e.x < w * .33 or e.x > w * .67) and not self.busy else "arrow")

    def on_wheel(self, e, delta=None):
        d = delta if delta is not None else e.delta
        if self.book is None or self.busy:
            return
        if e.state & 4:                                             # Ctrl + wheel: the text size
            self.change_font(1 if d > 0 else -1)
            return
        now = time.perf_counter()
        if now - self._wheel_at < 0.18:                            # one page turn per flick of the wheel
            return
        self._wheel_at = now
        self.turn(-1 if d > 0 else 1)

    def on_slider(self, _e=None):
        if self.book is not None and not self.busy:
            self.goto_page(int(self.slider.get()))

    def on_resize(self, _e=None):
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(60, self._resized)

    def _resized(self):
        self._resize_job = None
        if not self.alive:
            return
        if self.book is None:
            self.show_shelf()
            return
        if self.busy:
            return
        page = self.current_page()
        dbl = self.effective_double()
        if dbl != self.double:
            self.double = dbl
            self.spread_list = be.spreads(self.book.page_count, dbl)
            self.spread_i = be.spread_of_page(page, self.book.page_count, dbl)
        self._drop_anim()
        self.show_spread()

    # ------------------------------------------------------------------ look and text size
    def cycle_theme(self):
        i = be.THEME_ORDER.index(self.theme)
        self.theme = be.THEME_ORDER[(i + 1) % len(be.THEME_ORDER)]
        self.theme_chosen = True
        self.update_buttons()
        self.remember(theme=self.theme)
        if self.book is None:
            self.show_shelf()
        elif not self.busy:
            self._drop_anim()
            self.show_spread()

    def toggle_double(self):
        self.want_double = not self.want_double
        self.remember(double=self.want_double)
        self.update_buttons()
        if self.book is not None and not self.busy:
            self._resized()

    def change_font(self, step):
        if self.book is None or self.busy:
            return
        sizes = be.FONT_SIZES
        i = sizes.index(self.fontsize) if self.fontsize in sizes else sizes.index(be.DEFAULT_FONT)
        j = max(0, min(len(sizes) - 1, i + step))
        if j == i:
            return
        new = sizes[j]
        page = self.current_page()
        book = self.book
        self.busy = True
        self.update_buttons()
        self.say("Laying out the pages...")
        self._drop_anim()
        token = self._token

        def work():
            return book.relayout(new, page)

        def done(newpage, err):
            self.busy = False
            if token != self._token or self.book is not book:
                return
            if err is not None:
                log_error()
                self.say("")
                self.update_buttons()
                return
            self.fontsize = new
            self.remember(fontsize=new)
            self.after_layout(newpage)
        self.background(work, done)

    # ------------------------------------------------------------------ contents and bookmarks
    def toggle_panel(self):
        if self.book is None or self.busy:
            return
        if self.panel is not None:
            self.close_panel()
        else:
            self.open_panel()

    def open_panel(self):
        p = tk.Frame(self.canvas, bd=1, relief="solid")
        tk.Label(p, text="Contents", font=("Georgia", 12, "bold"), anchor="w").pack(fill="x", padx=10, pady=(8, 2))
        box = tk.Frame(p)
        box.pack(fill="both", expand=True, padx=8)
        sb = tk.Scrollbar(box)
        sb.pack(side="right", fill="y")
        self.toc_list = tk.Listbox(box, activestyle="none", exportselection=False, yscrollcommand=sb.set, borderwidth=0,
                                   highlightthickness=0, font=("Georgia", 10))
        sb.configure(command=self.toc_list.yview)
        self.toc_list.pack(side="left", fill="both", expand=True)
        items = self.book.toc_items or [(1, "Start of the book", 0)]
        self._toc_pages = []
        for lv, title, page in items:
            self.toc_list.insert("end", "    " * (min(lv, 4) - 1) + title)
            self._toc_pages.append(page)
        self.toc_list.bind("<<ListboxSelect>>", self._toc_pick)
        cur = self.book.chapter_of(self.current_page())
        for i, (_lv, t, _p) in enumerate(items):
            if t == cur:
                self.toc_list.selection_set(i)
                self.toc_list.see(i)
        tk.Label(p, text="Bookmarks", font=("Georgia", 12, "bold"), anchor="w").pack(fill="x", padx=10, pady=(8, 2))
        self.mark_list = tk.Listbox(p, height=5, activestyle="none", exportselection=False, borderwidth=0,
                                    highlightthickness=0, font=("Georgia", 10))
        self.mark_list.pack(fill="x", padx=8)
        self.mark_list.bind("<Double-Button-1>", self._mark_pick)
        self.mark_list.bind("<Delete>", lambda e: self._mark_delete())
        btns = tk.Frame(p)
        btns.pack(fill="x", padx=8, pady=8)
        tk.Button(btns, text="Go", command=self._mark_pick).pack(side="left")
        tk.Button(btns, text="Remove", command=self._mark_delete).pack(side="left", padx=6)
        tk.Button(btns, text="Close", command=self.close_panel).pack(side="right")
        self.panel = p
        self._fill_marks()
        w, h = self.canvas_size()
        p.place(x=8, y=8, width=min(330, max(220, w // 3)), height=h - 16)
        if self.pal:
            from toolbox_app.theme import apply_theme_tree
            apply_theme_tree(p, self.pal)

    def close_panel(self):
        if self.panel is not None:
            try:
                self.panel.destroy()
            except tk.TclError:
                pass
            self.panel = None
        if self.book is not None:
            try:
                self.canvas.focus_set()
            except tk.TclError:
                pass

    def _toc_pick(self, _e=None):
        sel = self.toc_list.curselection()
        if sel and not self.busy:
            self.goto_page(self._toc_pages[sel[0]])

    def bookmarks(self):
        data = self.cfg.get("bookmarks", {})
        marks = data.get(be.book_key(self.book.path), []) if isinstance(data, dict) else []
        return [m for m in marks if isinstance(m, dict) and "frac" in m]

    def _set_bookmarks(self, marks):
        data = dict(self.cfg.get("bookmarks", {})) if isinstance(self.cfg.get("bookmarks"), dict) else {}
        data[be.book_key(self.book.path)] = marks
        self.remember(bookmarks=data)

    def mark_page(self, mark):
        return be.page_from_fraction(mark["frac"], self.book.page_count)

    def has_bookmark(self, page):
        return any(self.mark_page(m) == page for m in self.bookmarks())

    def toggle_bookmark(self):
        if self.book is None or self.busy:
            return
        page = self.current_page()
        marks = self.bookmarks()
        if self.has_bookmark(page):
            marks = [m for m in marks if self.mark_page(m) != page]
        else:
            chapter = self.book.chapter_of(page)
            marks.append({"frac": be.progress_fraction(page, self.book.page_count),
                          "label": f"p. {page + 1}" + (f" - {chapter[:40]}" if chapter else "")})
            marks.sort(key=lambda m: m["frac"])
        self._set_bookmarks(marks)
        self.draw_ribbon()
        self._fill_marks()

    def _fill_marks(self):
        if self.panel is None:
            return
        self.mark_list.delete(0, "end")
        for m in self.bookmarks():
            self.mark_list.insert("end", f"p. {self.mark_page(m) + 1}" + m.get("label", "")[m.get("label", "").find(" - "):]
                                  if " - " in m.get("label", "") else f"p. {self.mark_page(m) + 1}")

    def _mark_pick(self, _e=None):
        sel = self.mark_list.curselection()
        marks = self.bookmarks()
        if sel and sel[0] < len(marks):
            self.goto_page(self.mark_page(marks[sel[0]]))

    def _mark_delete(self):
        sel = self.mark_list.curselection()
        marks = self.bookmarks()
        if sel and sel[0] < len(marks):
            del marks[sel[0]]
            self._set_bookmarks(marks)
            self._fill_marks()
            self.draw_ribbon()

    # ------------------------------------------------------------------ search
    def find_next(self):
        if self.book is None or self.busy:
            return
        text = self.find_var.get().strip()
        if not text:
            return
        book = self.book
        start = self.current_page() + 1
        self.status.configure(text=f"Looking for \"{text}\"...")

        def work():
            return book.find(text, start)

        def done(page, err):
            if self.book is not book:
                return
            if err is not None or page is None:
                self.status.configure(text=f"\"{text}\" isn't in this book.")
                return
            self.goto_page(page)
            self.status.configure(text=self.status.cget("text") + f"   (found \"{text}\")")
        self.background(work, done)
