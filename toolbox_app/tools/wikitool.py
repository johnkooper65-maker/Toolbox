"""Wiki: a grid of your wikis (Wikipedia, the Terraria wiki, the Stardew Valley wiki and the Abiotic Factor wiki come with the tool; you add your own with a
link and, if you like, a picture), and every wiki opens in a built-in browser with its own shelf of bookmarks that look like little books you can move,
scale and colour. The data and the rules are in wiki_engine, the pictures in wiki_art, the browser in webview_panel."""
import os
import threading
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog

from PIL import Image, ImageTk

from toolbox_app import core, dpi
from toolbox_app import wiki_art as wa
from toolbox_app import wiki_engine as we
from toolbox_app.core import BaseTool
from toolbox_app.tools import webview_panel as wv

UI = "Segoe UI"
W, PIC_H, NAME_H, DESC_H = 184, 92, 26, 54                  # the size of a tile: the same as the tiles of the Silly tool
H = PIC_H + NAME_H + DESC_H
COLUMNS = 4
PICTURES = [("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("PNG", "*.png"), ("All files", "*.*")]
PROFILE_FOLDER = "wiki_web"


def shade(color, f):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in (r, g, b))


# ================================================================================================ a tile of the grid
class WikiTile(tk.Canvas):
    """One wiki: its picture, its name and what it is. `site` is None for the "add a wiki" tile."""

    def __init__(self, parent, site, picture, command, menu=None):
        super().__init__(parent, width=dpi.px(W), height=dpi.px(H), highlightthickness=0, bd=0, bg="#26303a", cursor="hand2")
        self._own_bg = True
        self.site, self.command, self.hot, self.photo = site, command, False, None
        self.name = site["name"] if site else "Add a wiki"
        self.desc = site["desc"] if site else "Paste a link to any wiki or website. A picture is optional."
        self.key = site["id"] if site else "add"
        self.set_picture(picture)
        self.bind("<Button-1>", lambda e: self.invoke())
        self.bind("<Enter>", lambda e: self.set_hot(True))
        self.bind("<Leave>", lambda e: self.set_hot(False))
        if menu is not None and site is not None:
            self.bind("<Button-3>", lambda e: menu(self, e))

    def set_picture(self, im):
        self.photo = None
        if im is not None:
            self.photo = ImageTk.PhotoImage(im.resize((dpi.px(W), dpi.px(PIC_H)), Image.LANCZOS))
        self.draw()

    def invoke(self):
        return self.command()

    def set_hot(self, hot):
        self.hot = hot
        self.draw()

    def draw(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        base = "#26303a"
        hot = self.hot
        if self.photo is not None:
            self.create_image(0, 0, image=self.photo, anchor="nw")
        else:                                                    # the "add" tile
            self.create_rectangle(0, 0, dpi.px(W), dpi.px(PIC_H), fill=shade("#3a4a5c", 1.25 if hot else 1.0), outline="")
            cx, cy, s = dpi.px(W) / 2, dpi.px(PIC_H) / 2, dpi.px(22)
            self.create_rectangle(dpi.px(10), dpi.px(8), dpi.px(W - 10), dpi.px(PIC_H - 8), outline="#8fa6b3", dash=(5, 4), width=2)
            self.create_line(cx - s, cy, cx + s, cy, fill="#ffffff", width=dpi.px(5), capstyle="round")
            self.create_line(cx, cy - s, cx, cy + s, fill="#ffffff", width=dpi.px(5), capstyle="round")
        sx = dpi.px(W)
        self.create_rectangle(0, dpi.px(PIC_H), sx, dpi.px(H), fill=shade("#3a4a5c", 0.5), outline="")
        self.create_text(dpi.px(8), dpi.px(PIC_H + NAME_H / 2), text=self.name, anchor="w", fill="#ffffff", font=(UI, -dpi.px(14), "bold"), width=sx - dpi.px(12))
        self.create_text(dpi.px(8), dpi.px(PIC_H + NAME_H + 2), text=self.desc, anchor="nw", fill="#cfd8de", font=(UI, -dpi.px(11)), width=sx - dpi.px(14))
        self.create_rectangle(1, 1, sx - 1, dpi.px(H) - 1, outline="#ffd23a" if hot else shade(base, 1.6), width=3 if hot else 1)


# ================================================================================================ the shelf of books
class BookShelf(tk.Canvas):
    """The bookmarks of one wiki, standing on a shelf. Press a book to open it, drag it to move it, drag its top or its right edge to resize it, turn the
    mouse wheel on it to scale it, right-click it for its colour and the rest."""
    ask_string = staticmethod(lambda parent, title, prompt, initial="": simpledialog.askstring(title, prompt, initialvalue=initial, parent=parent))
    ask_colour = staticmethod(lambda parent, initial: colorchooser.askcolor(color=initial, parent=parent, title="Pick a colour")[1])

    def __init__(self, parent, books, on_open, on_changed, on_hover=None, shelf_h=we.SHELF_H):
        self.shelf_h = we.clamp_shelf(shelf_h)
        super().__init__(parent, height=dpi.px(self.shelf_h + 16), highlightthickness=0, bd=0, bg="#2b1d14", cursor="arrow")
        self._own_bg = True
        self.books = books
        self.on_open, self.on_changed, self.on_hover = on_open, on_changed, on_hover
        self.hover = None
        self.drag = None
        self.menu = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.motion)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<Motion>", self.moved)
        self.bind("<Leave>", self.left)
        self.bind("<Button-3>", self.right_click)
        self.bind("<MouseWheel>", self.wheel)
        self.bind("<Button-4>", self.wheel)
        self.bind("<Button-5>", self.wheel)

    # ---- sizes and positions (a book's numbers are for a 100% screen; the canvas is drawn bigger on a sharper one)
    @property
    def shelf_w(self):
        return max(100, int(self.winfo_width() / (dpi.SCALE or 1.0)))

    def logical(self, event):
        s = dpi.SCALE or 1.0
        return event.x / s, event.y / s

    def set_height(self, h):
        """The space for books is `h` tall (the person dragged the handle under the shelf)."""
        h = we.clamp_shelf(h)
        if h == self.shelf_h:
            return False
        self.shelf_h = h
        self.configure(height=dpi.px(h + 16))
        self.redraw()
        return True

    def set_books(self, books):
        self.books = books
        self.hover = None
        we.fit_to_shelf(self.books, self.shelf_w)
        self.redraw()

    # ---- drawing
    def redraw(self):
        c = self
        try:
            c.delete("all")
        except tk.TclError:
            return
        w = self.shelf_w
        c.create_rectangle(0, 0, w, self.shelf_h + 16, fill="#2b1d14", outline="")
        for x in range(0, w, 46):                                  # the planks of the back wall
            c.create_line(x, 0, x, self.shelf_h, fill="#33241a", width=2)
        c.create_rectangle(0, self.shelf_h, w, self.shelf_h + 14, fill="#8a5a33", outline="#5a3a1f")          # the board
        c.create_rectangle(0, self.shelf_h, w, self.shelf_h + 4, fill="#a9763f", outline="")
        if not self.books:
            c.create_text(w / 2, self.shelf_h - 40, text="Your bookmarks stand here. Open a page and press \"Bookmark this page\".", fill="#c8a57a", font=(UI, -13))
        for i, b in enumerate(self.books):
            self.draw_book(b, i)
        dpi.scale_canvas(self)

    def draw_book(self, b, i):
        c = self
        lift = 5 if (b is self.hover or (self.drag and self.drag["book"] is b)) else 0
        x0, x1, y1 = b["x"], b["x"] + b["w"], self.shelf_h
        bh = we.shown_h(b, self.shelf_h)
        y0 = y1 - bh - lift
        col = b["colour"]
        dark, light = we.lighten(col, 0.62), we.lighten(col, 1.35)
        c.create_rectangle(x0 + 3, y0 + 3, x1 + 3, y1 + 3 - lift, fill="#1a110b", outline="")             # shadow
        c.create_polygon(x0, y1 - lift, x0, y0 + 4, x0 + 4, y0, x1 - 4, y0, x1, y0 + 4, x1, y1 - lift, fill=col, outline=dark, width=1)
        c.create_line(x0 + 3, y0 + 5, x0 + 3, y1 - lift - 2, fill=light, width=2)                         # the light edge of the spine
        c.create_line(x1 - 3, y0 + 5, x1 - 3, y1 - lift - 2, fill=dark, width=2)
        style = sum(ord(ch) for ch in b["id"]) % 3
        gold = "#e6c75a" if we.text_colour(col) != "#1a1a1a" else "#7a5a10"
        ink = we.text_colour(col)
        if style == 0:                                             # two thin bands at the top and the bottom
            for yy in (y0 + 8, y0 + 12, y1 - lift - 14, y1 - lift - 10):
                c.create_line(x0 + 2, yy, x1 - 2, yy, fill=gold, width=1)
        elif style == 1:                                           # one wide band and a small crest
            c.create_rectangle(x0 + 2, y0 + 7, x1 - 2, y0 + 14, fill=dark, outline="")
            c.create_rectangle(x0 + 2, y1 - lift - 14, x1 - 2, y1 - lift - 7, fill=dark, outline="")
            c.create_oval(x0 + b["w"] / 2 - 3, y0 + 8, x0 + b["w"] / 2 + 3, y0 + 14, fill=gold, outline="")
        else:                                                      # a paper label on the spine
            c.create_rectangle(x0 + 4, y0 + 18, x1 - 4, y1 - lift - 18, fill=we.lighten(col, 1.7), outline=dark)
            ink = "#1a1a1a"
            c.create_line(x0 + 2, y1 - lift - 8, x1 - 2, y1 - lift - 8, fill=gold, width=2)
        size = max(8, min(15, int(b["w"] * 0.36)))
        room = max(20, bh - 40)
        chars = max(3, int(room / (size * 0.58)))
        title = b["title"] if len(b["title"]) <= chars else b["title"][:max(1, chars - 1)] + "…"
        c.create_text(x0 + b["w"] / 2, (y0 + y1 - lift) / 2, text=title, angle=90, fill=ink, font=(UI, -size, "bold"))
        if b is self.hover:
            c.create_rectangle(x0 - 1, y0 - 1, x1 + 1, y1 - lift, outline="#ffd23a", width=2)

    # ---- the mouse
    def moved(self, event):
        x, y = self.logical(event)
        b = we.book_at(self.books, x, y, self.shelf_h)
        if self.drag:
            return
        if b is not self.hover:
            self.hover = b
            self.redraw()
            if self.on_hover:
                self.on_hover(b)
        if b is None:
            self.configure(cursor="arrow")
        else:
            zone = we.grab_zone(b, x, y, self.shelf_h)
            self.configure(cursor={"top": "sb_v_double_arrow", "right": "sb_h_double_arrow", "move": "hand2"}[zone])

    def left(self, event=None):
        if self.hover is not None and not self.drag:
            self.hover = None
            self.redraw()
            if self.on_hover:
                self.on_hover(None)

    def press(self, event):
        x, y = self.logical(event)
        b = we.book_at(self.books, x, y, self.shelf_h)
        if b is None:
            return
        self.books.remove(b)                                        # (the one that is held is drawn last, on top)
        self.books.append(b)
        self.drag = {"book": b, "zone": we.grab_zone(b, x, y, self.shelf_h), "x": x, "y": y, "ox": b["x"], "ow": b["w"], "oh": we.shown_h(b, self.shelf_h), "moved": False}
        self.hover = b
        self.redraw()

    def motion(self, event):
        d = self.drag
        if not d:
            return
        x, y = self.logical(event)
        dx, dy = x - d["x"], y - d["y"]
        if not d["moved"] and abs(dx) + abs(dy) < 4:
            return
        d["moved"] = True
        b = d["book"]
        if d["zone"] == "move":
            b["x"] = max(0, min(max(0, self.shelf_w - b["w"]), int(d["ox"] + dx)))
        elif d["zone"] == "top":
            b["w"], b["h"] = we.clamp_size(b["w"], d["oh"] - dy)
        else:
            b["w"], b["h"] = we.clamp_size(d["ow"] + dx, b["h"])
            b["x"] = max(0, min(b["x"], self.shelf_w - b["w"]))
        self.redraw()

    def release(self, event):
        d, self.drag = self.drag, None
        if not d:
            return
        b = d["book"]
        if d["moved"]:
            we.place(self.books, b, b["x"], self.shelf_w)
            self.redraw()
            self.on_changed()
        else:
            self.redraw()
            self.on_open(b)

    def wheel(self, event):
        x, y = self.logical(event)
        b = we.book_at(self.books, x, y, self.shelf_h)
        if b is None:
            return
        up = getattr(event, "delta", 0) > 0 or getattr(event, "num", 0) == 4
        we.scale_book(b, 1.08 if up else 1 / 1.08)
        we.place(self.books, b, b["x"], self.shelf_w)
        self.redraw()
        self.on_changed()
        return "break"

    # ---- the menu of a book
    def right_click(self, event):
        x, y = self.logical(event)
        b = we.book_at(self.books, x, y, self.shelf_h)
        if b is None:
            return
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Open", command=lambda: self.on_open(b))
        m.add_command(label="Rename...", command=lambda: self.rename(b))
        m.add_command(label="Change the link...", command=lambda: self.relink(b))
        cm = tk.Menu(m, tearoff=0)
        for name, hexcol in we.BOOK_COLOURS:
            cm.add_command(label=name + ("  ✓" if b["colour"].lower() == hexcol else ""), foreground=hexcol if we.text_colour(hexcol) != "#1a1a1a" else "#555555",
                           command=lambda h=hexcol: self.set_colour(b, h))
        cm.add_separator()
        cm.add_command(label="Pick any colour...", command=lambda: self.pick_colour(b))
        m.add_cascade(label="Colour", menu=cm)
        sm = tk.Menu(m, tearoff=0)
        for label, (fw, fh) in (("Bigger", (1.15, 1.15)), ("Smaller", (1 / 1.15, 1 / 1.15)), ("Taller", (1, 1.15)), ("Shorter", (1, 1 / 1.15)), ("Wider", (1.2, 1)), ("Thinner", (1 / 1.2, 1))):
            sm.add_command(label=label, command=lambda a=fw, c=fh: self.resize(b, a, c))
        sm.add_separator()
        sm.add_command(label="Normal size", command=lambda: self.resize(b, None, None))
        m.add_cascade(label="Size", menu=sm)
        m.add_separator()
        m.add_command(label="Remove from the shelf", command=lambda: self.remove(b))
        self.menu = m
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def changed(self, b=None):
        if b is not None:
            we.place(self.books, b, b["x"], self.shelf_w)
        self.redraw()
        self.on_changed()

    def rename(self, b):
        t = type(self).ask_string(self, "Rename the bookmark", "Name on the book:", b["title"])
        if t and t.strip():
            b["title"] = t.strip()[:60]
            self.changed()
            return True
        return False

    def relink(self, b):
        t = type(self).ask_string(self, "Change the link", "Web address of the page:", b["url"])
        link = we.clean_url(t or "")
        if link:
            b["url"] = link
            self.changed()
            return True
        return False

    def set_colour(self, b, colour):
        if we.is_colour(colour):
            b["colour"] = colour.lower()
            self.changed()
            return True
        return False

    def pick_colour(self, b):
        col = type(self).ask_colour(self, b["colour"])
        return self.set_colour(b, col) if col else False

    def resize(self, b, fw, fh):
        if fw is None:
            b["w"], b["h"] = we.DEFAULT_W, we.DEFAULT_H
        else:
            b["w"], b["h"] = we.clamp_size(b["w"] * fw, b["h"] * fh)
        self.changed(b)

    def remove(self, b):
        if b in self.books:
            self.books.remove(b)
            self.changed()
            return True
        return False


# ================================================================================================ the window for adding / changing a wiki
class SiteDialog(tk.Toplevel):
    """Name, link and picture of a wiki. `result` is {"name", "url", "picture": ("none"|"file"|"site"|"default", path)} or None when cancelled."""

    def __init__(self, parent, title, site=None):
        super().__init__(parent)
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.result = None
        self.editing = site is not None
        self.name_var = tk.StringVar(value=site["name"] if site else "")
        self.url_var = tk.StringVar(value=site["url"] if site else "")
        self.path_var = tk.StringVar(value="")
        self.mode = tk.StringVar(value="keep" if site else "site")
        pad = {"padx": 12, "pady": 4}
        tk.Label(self, text="Link to the wiki (or any website)", anchor="w", font=(UI, 10, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", **pad)
        self.url_entry = tk.Entry(self, textvariable=self.url_var, width=52)
        self.url_entry.grid(row=1, column=0, columnspan=3, sticky="we", **pad)
        tk.Label(self, text="Name (leave empty to use the name of the website)", anchor="w", font=(UI, 10, "bold")).grid(row=2, column=0, columnspan=3, sticky="w", **pad)
        tk.Entry(self, textvariable=self.name_var, width=52).grid(row=3, column=0, columnspan=3, sticky="we", **pad)
        tk.Label(self, text="Picture of the tile", anchor="w", font=(UI, 10, "bold")).grid(row=4, column=0, columnspan=3, sticky="w", **pad)
        row = 5
        if self.editing:
            tk.Radiobutton(self, text="Keep the picture it has", value="keep", variable=self.mode, anchor="w").grid(row=row, column=0, columnspan=3, sticky="w", padx=12)
            row += 1
        tk.Radiobutton(self, text="Use the picture of the website (found automatically)", value="site", variable=self.mode, anchor="w").grid(row=row, column=0, columnspan=3, sticky="w", padx=12)
        row += 1
        tk.Radiobutton(self, text="Use my own picture (PNG or JPG):", value="file", variable=self.mode, anchor="w").grid(row=row, column=0, sticky="w", padx=12)
        tk.Button(self, text="Choose...", command=self.choose).grid(row=row, column=1, sticky="w")
        tk.Label(self, textvariable=self.path_var, fg="#888888", anchor="w", wraplength=260).grid(row=row, column=2, sticky="w", padx=6)
        row += 1
        if self.editing:
            tk.Radiobutton(self, text="Use the tool's own picture", value="default", variable=self.mode, anchor="w").grid(row=row, column=0, columnspan=3, sticky="w", padx=12)
            row += 1
        self.error = tk.Label(self, text="", fg="#c0392b", anchor="w", wraplength=420, justify="left")
        self.error.grid(row=row, column=0, columnspan=3, sticky="w", **pad)
        btns = tk.Frame(self)
        btns.grid(row=row + 1, column=0, columnspan=3, sticky="e", padx=12, pady=(4, 12))
        self.ok_btn = tk.Button(btns, text="Save" if self.editing else "Add the wiki", font=(UI, 10, "bold"), command=self.accept)
        self.ok_btn.pack(side="right")
        tk.Button(btns, text="Cancel", command=self.cancel).pack(side="right", padx=6)
        self.bind("<Return>", lambda e: self.accept())
        self.bind("<Escape>", lambda e: self.cancel())
        self.url_entry.focus_set()
        try:
            from toolbox_app import theme
            if theme.LAST_PAL:
                theme.apply_theme_tree(self, theme.LAST_PAL)
        except Exception:                                        # noqa: BLE001
            pass

    def choose(self):
        path = type(self).pick_file(self)
        if path:
            self.path_var.set(os.path.basename(path))
            self._path = path
            self.mode.set("file")

    pick_file = staticmethod(lambda parent: filedialog.askopenfilename(parent=parent, title="Choose a picture", filetypes=PICTURES))
    _path = ""

    def accept(self):
        link = we.clean_url(self.url_var.get())
        if not link:
            self.error.config(text="That does not look like a web address. Try something like https://example.fandom.com")
            return False
        mode = self.mode.get()
        if mode == "file" and not self._path:
            self.error.config(text="Choose a picture first, or pick another option.")
            return False
        self.result = {"name": self.name_var.get().strip(), "url": link, "picture": (mode, self._path if mode == "file" else "")}
        self.destroy()
        return True

    def cancel(self):
        self.result = None
        self.destroy()


# ================================================================================================ one wiki, open
class SiteView(tk.Frame):
    """The browser of one wiki with its shelf of bookmarks above it."""

    def __init__(self, tool, site):
        super().__init__(tool.content)
        self.tool, self.site = tool, site
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(6, 3))
        self.back_btn = tk.Button(bar, text="◀", width=3, command=lambda: self.panel.back(), state="disabled")
        self.fwd_btn = tk.Button(bar, text="▶", width=3, command=lambda: self.panel.forward(), state="disabled")
        self.reload_btn = tk.Button(bar, text="⟳", width=3, command=lambda: self.panel.reload())
        self.home_btn = tk.Button(bar, text="Home", command=self.go_home)
        for b in (self.back_btn, self.fwd_btn, self.reload_btn, self.home_btn):
            b.pack(side="left", padx=(0, 3))
        self.address = tk.StringVar(value=site["url"])
        self.entry = tk.Entry(bar, textvariable=self.address, font=(UI, 10))
        self.entry.pack(side="left", fill="x", expand=True, padx=6, ipady=3)
        self.entry.bind("<Return>", lambda e: self.go_typed())
        tk.Button(bar, text="Go", command=self.go_typed).pack(side="left")
        self.mark_btn = tk.Button(bar, text="\U0001F4D6 Bookmark this page", command=self.bookmark_page)
        self.mark_btn.pack(side="left", padx=(8, 0))
        tk.Button(bar, text="Open in my browser", command=lambda: self.panel.open_external()).pack(side="left", padx=(6, 0))
        self.shelf_on = True
        self.shelf_btn = tk.Button(bar, text="Hide shelf", command=self.toggle_shelf)
        self.shelf_btn.pack(side="left", padx=(6, 0))
        self.status = tk.Label(self, text="", anchor="w", fg="#888888")
        self.status.pack(fill="x", padx=10)
        self.shelf = BookShelf(self, site["books"], self.open_book, self.tool.library.save, self.hovered, shelf_h=self.tool.library.shelf_h)
        self.shelf.pack(fill="x", padx=8, pady=(0, 0))
        self.grip = tk.Canvas(self, height=dpi.px(10), highlightthickness=0, bd=0, cursor="sb_v_double_arrow", bg="#4a3320")
        self.grip._own_bg = True
        self.grip.pack(fill="x", padx=8, pady=(0, 4))
        self.grip.bind("<Configure>", lambda e: self.draw_grip())
        self.grip.bind("<ButtonPress-1>", self.grip_press)
        self.grip.bind("<B1-Motion>", self.grip_move)
        self.grip.bind("<ButtonRelease-1>", self.grip_release)
        self.grip_drag = None
        self.panel = wv.WebPanel(self, str(core.DATA_DIR / PROFILE_FOLDER), site["url"], on_url=self.url_changed, on_title=self.title_changed, height=dpi.px(480))
        self.panel.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.title_text = ""

    def start(self):
        self.panel.start(self.site["url"])
        self.refresh_buttons()

    # ---- the browser
    def url_changed(self, url):
        if url and url != "about:blank" and self.focus_get() is not self.entry:
            self.address.set(url)
        self.refresh_buttons()

    def title_changed(self, title):
        self.title_text = title
        self.status.config(text=title)

    def refresh_buttons(self):
        self.back_btn.config(state="normal" if self.panel.can_back() else "disabled")
        self.fwd_btn.config(state="normal" if self.panel.can_forward() else "disabled")

    def go_home(self):
        return self.go(self.site["url"])

    def go_typed(self):
        text = self.address.get().strip()
        link = we.clean_url(text)
        if not link:                                             # not an address: search in the wiki's own search page where there is one, else on the web
            from urllib.parse import quote_plus
            link = "https://duckduckgo.com/?q=" + quote_plus(text + " site:" + wa.host_of(self.site["url"])) if text else ""
        return self.go(link) if link else False

    def go(self, url):
        if self.panel.ok:
            self.address.set(url)
            return self.panel.load(url)
        self.panel.open_external(url)
        return False

    # ---- the shelf
    def current_page(self):
        """(title, address) of the page in the browser (the address bar when the browser is not running)."""
        url = self.panel.url or self.address.get().strip()
        title = self.title_text or ""
        if not title:
            from urllib.parse import unquote
            tail = unquote(url.rstrip("/").rsplit("/", 1)[-1]).replace("_", " ")
            title = tail or self.site["name"]
        return title.split(" - ")[0].strip(), url

    def bookmark_page(self):
        title, url = self.current_page()
        try:
            book = self.tool.library.add_book(self.site["id"], title, url, shelf_w=self.shelf.shelf_w)
        except we.WikiError as e:
            self.status.config(text=str(e))
            return None
        self.shelf.set_books(self.site["books"])
        self.status.config(text="Bookmarked: " + book["title"])
        return book

    def open_book(self, book):
        self.go(book["url"])

    def hovered(self, book):
        if book is None:
            self.status.config(text=self.title_text)
        else:
            self.status.config(text="%s  (%s)    Drag to move, drag the top or the right edge to resize, scroll to scale, right-click for colours." % (book["title"], wa.host_of(book["url"])))

    def draw_grip(self):
        g = self.grip
        try:
            g.delete("all")
            w, h = g.winfo_width(), g.winfo_height()
            g.create_rectangle(0, 0, w, h, fill="#4a3320", outline="")
            for dx in (-40, -20, 0, 20, 40):
                g.create_oval(w / 2 + dx * dpi.SCALE - 3, h / 2 - 2, w / 2 + dx * dpi.SCALE + 3, h / 2 + 2, fill="#c8a57a", outline="")
        except tk.TclError:
            pass

    # the handle under the shelf: drag it to make the shelf lower or higher
    def grip_press(self, event):
        self.grip_drag = (event.y_root, self.shelf.shelf_h)

    def grip_move(self, event):
        if self.grip_drag:
            y0, h0 = self.grip_drag
            self.shelf.set_height(h0 + (event.y_root - y0) / (dpi.SCALE or 1.0))

    def grip_release(self, event):
        if self.grip_drag and self.tool.library.shelf_h != self.shelf.shelf_h:
            self.tool.library.shelf_h = self.shelf.shelf_h
            self.tool.library.save()
        self.grip_drag = None

    def toggle_shelf(self):
        self.shelf_on = not self.shelf_on
        if self.shelf_on:
            self.shelf.pack(fill="x", padx=8, pady=(0, 0), before=self.panel)
            self.grip.pack(fill="x", padx=8, pady=(0, 4), before=self.panel)
            self.shelf_btn.config(text="Hide shelf")
        else:
            self.shelf.pack_forget()
            self.grip.pack_forget()
            self.shelf_btn.config(text="Show shelf")

    def clear_logins(self):
        return self.panel.clear_data()


# ================================================================================================ the tool
class WikiTool(BaseTool):
    TITLE = "Wiki"
    grab = staticmethod(we.grab_site)                           # (url) -> (name, picture or None): tests replace this (it uses the internet)
    data_folder = None                                          # None = the Toolbox's data folder
    ask_yes = staticmethod(lambda parent, title, text: messagebox.askyesno(title, text, parent=parent))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.library = we.Library(self.data_folder or str(core.DATA_DIR / "wiki"))
        self.view = None
        self.tiles = {}
        self.site_id = None
        self.back_btn = tk.Button(self.top_bar, text="← All wikis", command=self.show_grid)
        self.content = tk.Frame(self.body)
        self.content.pack(fill="both", expand=True, padx=10, pady=8)
        self.show_grid()
        self.start_polling()

    # ---- the grid
    def clear(self):
        if self.view is not None:
            try:
                self.view.destroy()
            except tk.TclError:
                pass
            self.view = None
        for w in self.content.winfo_children():
            w.destroy()
        self.tiles = {}

    def show_grid(self):
        self.clear()
        self.site_id = None
        self.back_btn.pack_forget()
        self.title_label.config(text=self.TITLE)
        tk.Label(self.content, text="Pick a wiki to open it here. Right-click a wiki to change its picture or to take it away.", fg="#888888", anchor="w").pack(fill="x", pady=(0, 6))
        grid = tk.Frame(self.content)
        grid.pack(anchor="n")
        n = 0
        for site in self.library.sites:
            t = WikiTile(grid, site, self.library.picture(site["id"]), lambda s=site["id"]: self.open_site(s), menu=self.tile_menu)
            t.grid(row=n // COLUMNS, column=n % COLUMNS, sticky="n", padx=6, pady=6)
            self.tiles[site["id"]] = t
            n += 1
        add = WikiTile(grid, None, None, self.add_site_dialog)
        add.grid(row=n // COLUMNS, column=n % COLUMNS, sticky="n", padx=6, pady=6)
        self.tiles["add"] = add
        self.note = tk.Label(self.content, text="", fg="#888888", anchor="w", wraplength=700, justify="left")
        self.note.pack(fill="x", pady=(4, 0))
        if self.library.hidden:
            self.restore_btn = tk.Button(self.content, text="Bring back the wikis that came with the tool (%d)" % len(self.library.hidden), command=self.restore)
            self.restore_btn.pack(anchor="w", pady=(4, 0))
        self.theme_it()

    def theme_it(self):
        try:
            from toolbox_app import theme
            if theme.LAST_PAL:
                theme.apply_theme_tree(self.content, theme.LAST_PAL)
        except Exception:                                        # noqa: BLE001
            pass

    def restore(self):
        n = self.library.restore_presets()
        self.show_grid()
        self.note.config(text="%d wiki%s came back." % (n, "" if n == 1 else "s"))

    # ---- a wiki open
    def open_site(self, sid):
        site = self.library.site(sid)
        if site is None:
            return False
        self.clear()
        self.site_id = sid
        self.back_btn.pack(side="left", before=self.title_label, padx=(10, 6))
        self.title_label.config(text=self.TITLE + ": " + site["name"])
        self.view = SiteView(self, site)
        self.view.pack(fill="both", expand=True)
        self.theme_it()
        self.after(100, self._start_view)
        return True

    def _start_view(self):
        if self.alive and self.view is not None and self.view.winfo_exists():
            self.view.start()

    # ---- adding and changing wikis
    def add_site_dialog(self):
        dlg = SiteDialog(self, "Add a wiki")
        self.wait_window(dlg)
        if dlg.result:
            self.add_site(dlg.result["name"], dlg.result["url"], dlg.result["picture"])
        return dlg.result

    def add_site(self, name, url, picture=("site", "")):
        """Add a wiki. picture = ("file", path) for the person's own picture, ("site", "") to take the website's (found in the background)."""
        mode, path = picture
        img = None
        if mode == "file":
            try:
                img = self.load_picture(path)
            except we.WikiError as e:
                self.note_text(str(e))
                return None
        try:
            site = self.library.add(name, url, img)
        except we.WikiError as e:
            self.note_text(str(e))
            return None
        if mode != "file":
            self.fetch_picture(site["id"], site["url"], rename=not str(name or "").strip())
        if self.view is None:
            self.show_grid()
            self.note_text("Added %s." % site["name"] + (" Looking for its picture..." if mode != "file" else ""))
        return site

    @staticmethod
    def load_picture(path):
        try:
            with Image.open(path) as im:
                out = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
                out.load()
        except Exception:                                        # noqa: BLE001
            raise we.WikiError("That file could not be opened as a picture.") from None
        return we.tile_from_image(out, "", "https://picture.local") if min(out.size) < 180 else out

    def fetch_picture(self, sid, url, rename=False):
        """Find the website's own picture in the background; the tile changes when it arrives."""
        def work():
            try:
                name, im = type(self).grab(url)
            except Exception:                                    # noqa: BLE001
                name, im = "", None
            self.post("picture", sid, name, im, rename)
        threading.Thread(target=work, daemon=True).start()

    def handle_message(self, msg):
        if msg and msg[0] == "picture":
            _k, sid, name, im, rename = msg
            site = self.library.site(sid)
            if site is None:
                return
            if im is not None:
                self.library.set_picture(sid, im)
            if rename and name:
                self.library.update(sid, name=name)
            if self.view is None:
                self.show_grid()
                self.note_text("Picture found for %s." % site["name"] if im is not None else "No picture found on that website, so %s got a made-up one." % site["name"])

    def note_text(self, text):
        try:
            self.note.config(text=text)
        except (AttributeError, tk.TclError):
            pass

    def tile_menu(self, tile, event):
        sid = tile.site["id"]
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Open", command=lambda: self.open_site(sid))
        m.add_command(label="Change name, link or picture...", command=lambda: self.edit_site_dialog(sid))
        m.add_command(label="Move earlier", command=lambda: self.move_site(sid, -1))
        m.add_command(label="Move later", command=lambda: self.move_site(sid, 1))
        m.add_separator()
        m.add_command(label="Remove from the grid", command=lambda: self.remove_site(sid))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def edit_site_dialog(self, sid):
        site = self.library.site(sid)
        if site is None:
            return None
        dlg = SiteDialog(self, "Change " + site["name"], site)
        self.wait_window(dlg)
        if dlg.result:
            self.edit_site(sid, dlg.result["name"], dlg.result["url"], dlg.result["picture"])
        return dlg.result

    def edit_site(self, sid, name, url, picture=("keep", "")):
        site = self.library.site(sid)
        if site is None:
            return False
        mode, path = picture
        try:
            img = self.load_picture(path) if mode == "file" else None
            self.library.update(sid, name=name or site["name"], url=url)
        except we.WikiError as e:
            self.note_text(str(e))
            return False
        if mode == "file":
            self.library.set_picture(sid, img)
        elif mode == "default":
            self.library.set_picture(sid, None)
        elif mode == "site":
            self.fetch_picture(sid, self.library.site(sid)["url"])
        self.show_grid()
        return True

    def move_site(self, sid, step):
        if self.library.move(sid, step):
            self.show_grid()

    def remove_site(self, sid):
        site = self.library.site(sid)
        if site is None:
            return False
        extra = " and its %d bookmark%s" % (len(site["books"]), "" if len(site["books"]) == 1 else "s") if site["books"] else ""
        if not type(self).ask_yes(self, "Remove " + site["name"], "Take %s%s out of the grid?%s" % (site["name"], extra, " You can bring it back later." if site["preset"] else "")):
            return False
        self.library.remove(sid)
        self.show_grid()
        return True

    def destroy(self):
        try:
            if self.view is not None:
                self.view.destroy()
        except tk.TclError:
            pass
        self.view = None
        try:
            wv.close_sessions()
        except Exception:                                        # noqa: BLE001
            pass
        super().destroy()
