"""The Customization hub window (36.2): Settings > Appearance > Customization hub. All the cosmetics that can be unlocked for the Toolbox, in categories,
with previews, sorting and filters (the card games and the other arcade-only rewards have their own place in the arcade). Click a tile to put it on; a locked tile says what it needs. The rules are in customization.py (no Tk there)."""
import tkinter as tk
from tkinter import colorchooser, ttk

from toolbox_app import customization as cz

UI = "Segoe UI"
TILE_W, TILE_H = 132, 124
_OPEN = {}


def open_hub(launcher, parent=None):
    """Open the hub (or bring the open one forward)."""
    win = _OPEN.get("win")
    try:
        if win is not None and win.top.winfo_exists():
            win.top.deiconify()
            win.top.lift()
            return win
    except tk.TclError:
        pass
    win = Hub(launcher, parent)
    _OPEN["win"] = win
    return win


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Hub:
    def __init__(self, launcher, parent=None):
        self.app = launcher
        pal = getattr(launcher, "pal", None) or {}
        self.pal = pal
        self.bg = pal.get("bg", "#f3f3f3")
        self.surface = pal.get("surface", "#ffffff")
        self.fg = pal.get("fg", "#202020")
        self.muted = pal.get("muted", "#666666")
        self.accent = pal.get("accent", "#2f6fd0")
        self.button = pal.get("button", "#e6e6e6")
        top = self.top = tk.Toplevel(parent or getattr(launcher, "root", None))
        top.title("Customization hub")
        top.configure(bg=self.bg)
        top.geometry("900x640")
        top.minsize(640, 420)
        self.cat = cz.CATEGORIES[0][0]
        self.sort = tk.StringVar(value="default")
        self.show = tk.StringVar(value="all")
        self.status = tk.StringVar(value="")
        self.images = []
        self.cat_btns = {}
        self.tiles = []
        self.hover = None
        self._build()
        self.refresh()
        top.bind("<Escape>", lambda e: top.destroy())

    # ---------------------------------------------------------------- layout
    def _build(self):
        top = self.top
        head = tk.Frame(top, bg=self.bg)
        head.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(head, text="Customization hub", font=(UI, 15, "bold"), bg=self.bg, fg=self.fg).pack(side="left")
        self.total = tk.Label(head, text="", font=(UI, 10), bg=self.bg, fg=self.muted)
        self.total.pack(side="right")
        body = tk.Frame(top, bg=self.bg)
        body.pack(fill="both", expand=True, padx=14, pady=4)
        side = tk.Frame(body, bg=self.bg)
        side.pack(side="left", fill="y", padx=(0, 12))
        for cid, title, _hint in cz.CATEGORIES:
            b = tk.Button(side, text=title, anchor="w", width=24, relief="flat", bd=0, padx=10, pady=6, font=(UI, 10), bg=self.button, fg=self.fg,
                          activebackground=self.accent, activeforeground="#ffffff", command=lambda c=cid: self.pick_cat(c))
            b.pack(fill="x", pady=2)
            self.cat_btns[cid] = b
        main = tk.Frame(body, bg=self.bg)
        main.pack(side="left", fill="both", expand=True)
        self.title = tk.Label(main, text="", font=(UI, 13, "bold"), bg=self.bg, fg=self.fg, anchor="w")
        self.title.pack(fill="x")
        self.hint = tk.Label(main, text="", font=(UI, 9), bg=self.bg, fg=self.muted, anchor="w", justify="left", wraplength=620)
        self.hint.pack(fill="x", pady=(0, 6))
        main.bind("<Configure>", lambda e: (self.hint.config(wraplength=max(200, e.width - 16)), self.status_lbl.config(wraplength=max(200, e.width - 16))))
        bar = tk.Frame(main, bg=self.bg)
        bar.pack(fill="x", pady=(0, 6))
        tk.Label(bar, text="Show", font=(UI, 9), bg=self.bg, fg=self.muted).pack(side="left")
        self.show_box = ttk.Combobox(bar, state="readonly", width=12, values=[s[1] for s in cz.SHOWS])
        self.show_box.current(0)
        self.show_box.pack(side="left", padx=(4, 14))
        self.show_box.bind("<<ComboboxSelected>>", lambda e: self._filters())
        tk.Label(bar, text="Sort by", font=(UI, 9), bg=self.bg, fg=self.muted).pack(side="left")
        self.sort_box = ttk.Combobox(bar, state="readonly", width=20, values=[s[1] for s in cz.SORTS])
        self.sort_box.current(0)
        self.sort_box.pack(side="left", padx=4)
        self.sort_box.bind("<<ComboboxSelected>>", lambda e: self._filters())
        self.toggle_box = tk.Frame(main, bg=self.bg)
        self.toggle_box.pack(fill="x", pady=(0, 6))
        self.status_lbl = tk.Label(main, textvariable=self.status, font=(UI, 9), bg=self.bg, fg=self.fg, anchor="w", justify="left", wraplength=620)
        self.status_lbl.pack(side="bottom", fill="x", pady=(6, 0))
        holder = tk.Frame(main, bg=self.surface, highlightthickness=1, highlightbackground=self.pal.get("border", "#cccccc"))
        holder.pack(fill="both", expand=True)
        self.cv = tk.Canvas(holder, bg=self.surface, highlightthickness=0)
        sb = ttk.Scrollbar(holder, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self.draw())
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<Leave>", lambda e: self._set_hover(None))
        self.cv.bind("<Button-1>", self.on_click)
        for seq, d in (("<MouseWheel>", None), ("<Button-4>", -1), ("<Button-5>", 1)):
            self.cv.bind(seq, lambda e, d=d: self.cv.yview_scroll(d if d else (-1 if e.delta > 0 else 1), "units"))

    def pick_cat(self, cid):
        self.cat = cid
        self.cv.yview_moveto(0)
        self.refresh()

    def _filters(self):
        self.show.set(cz.SHOWS[self.show_box.current()][0])
        self.sort.set(cz.SORTS[self.sort_box.current()][0])
        self.refresh()

    # ---------------------------------------------------------------- content
    def refresh(self):
        counts = cz.counts(self.app)
        for cid, b in self.cat_btns.items():
            u, n = counts[cid]
            title = dict((c[0], c[1]) for c in cz.CATEGORIES)[cid]
            b.config(text="%s  (%d/%d)" % (title, u, n), bg=self.accent if cid == self.cat else self.button, fg="#ffffff" if cid == self.cat else self.fg)
        self.total.config(text="%d of %d unlocked" % (sum(c[0] for c in counts.values()), sum(c[1] for c in counts.values())))
        self.title.config(text=cz.CAT_TITLE[self.cat])
        self.hint.config(text=cz.CAT_HINT[self.cat])
        for w in self.toggle_box.winfo_children():
            w.destroy()
        self._toggle_vars = []
        row1 = tk.Frame(self.toggle_box, bg=self.bg)
        row2 = tk.Frame(self.toggle_box, bg=self.bg)
        row1.pack(fill="x")
        row2.pack(fill="x")
        if self.cat == "clock":
            sc = tk.Scale(row1, from_=8, to=40, orient="horizontal", length=120, showvalue=True, bg=self.bg, fg=self.fg, highlightthickness=0,
                          troughcolor=self.surface, command=lambda v: cz.set_clock_size(int(float(v)), self.app))
            sc.set(cz.clock_size(self.app))
            tk.Label(row1, text="Size", bg=self.bg, fg=self.muted, font=(UI, 9)).pack(side="left")
            sc.pack(side="left", padx=(4, 10))
        for tid, label, on, ok, need in cz.toggles(self.cat, self.app):
            v = tk.BooleanVar(value=on)
            cb = tk.Checkbutton(row2, text=label, variable=v, bg=self.bg, fg=self.fg, selectcolor=self.surface, activebackground=self.bg,
                                state="normal" if ok else "disabled", command=lambda t=tid, v=v: self._toggle(t, v))
            cb.pack(side="left", padx=(0, 10))
            self._toggle_vars.append(v)
        self.rows = cz.listing(self.cat, self.app, self.sort.get(), self.show.get())
        self.draw()

    def custom(self):
        res = colorchooser.askcolor(parent=self.top, title=cz.CAT_TITLE[self.cat])
        if res and res[1] and cz.apply_custom(self.cat, res[1], self.app):
            self.status.set("That colour is on.")
            self.changed()
            self.refresh()

    def changed(self):
        cb = getattr(self, "on_change", None)
        if cb is not None:
            try:
                cb()
            except Exception:                                # noqa: BLE001
                pass

    def _toggle(self, tid, var):
        cz.set_toggle(tid, var.get(), self.app)
        self.status.set("")
        self.changed()

    def draw(self):
        cv = self.cv
        cv.delete("all")
        self.images = []
        self.tiles = []
        w = max(300, cv.winfo_width())
        cols = max(1, (w - 12) // (TILE_W + 10))
        y = 10
        n = 0
        sec = object()
        for row in self.rows:
            if row.get("section") != sec:
                sec = row.get("section")
                y += ((n + cols - 1) // cols) * (TILE_H + 10)
                n = 0
                if sec:
                    cv.create_text(12, y + 8, text=sec, anchor="w", fill=self.fg, font=(UI, 11, "bold"))
                    cv.create_line(12 + 8 * len(sec) + 20, y + 9, w - 14, y + 9, fill=_mix(self.surface, self.fg, .15))
                    y += 26
            x0 = 10 + (n % cols) * (TILE_W + 10)
            y0 = y + (n // cols) * (TILE_H + 10)
            self.draw_tile(row, x0, y0)
            self.tiles.append((x0, y0, x0 + TILE_W, y0 + TILE_H, row))
            n += 1
        y += ((n + cols - 1) // cols) * (TILE_H + 10)
        cv.configure(scrollregion=(0, 0, w, y + 10))
        if not self.rows:
            cv.create_text(w / 2, 60, text="Nothing here.", fill=self.muted, font=(UI, 11))

    def draw_tile(self, row, x0, y0):
        cv = self.cv
        have = row["unlocked"]
        sel = row["selected"]
        hov = self.hover is row
        cv.create_rectangle(x0, y0, x0 + TILE_W, y0 + TILE_H, fill=_mix(self.surface, self.accent, .18) if hov else self.surface,
                            outline=self.accent if sel else (_mix(self.surface, self.fg, .3) if hov else _mix(self.surface, self.fg, .15)), width=3 if sel else 1)
        self.preview(row["preview"], x0 + 10, y0 + 8, TILE_W - 20, 58, have)
        cv.create_text(x0 + TILE_W / 2, y0 + 72, anchor="n", text=row["name"], fill=self.fg if have else self.muted, font=(UI, -12, "bold"), width=TILE_W - 10)
        sub = "In use" if sel else ("Click to pick" if row.get("custom") and have else ("Click to use" if have else (row["source"] if row["source"] != "Free" else "Locked")))
        cv.create_text(x0 + TILE_W / 2, y0 + TILE_H - 11, text=sub, fill=self.accent if sel else self.muted, font=(UI, -11), width=TILE_W - 8)
        if not have:
            cv.create_text(x0 + TILE_W - 14, y0 + 14, text="\U0001f512", fill=self.muted, font=(UI, -13))

    def preview(self, p, x, y, w, h, have):
        cv = self.cv
        dim = (lambda c: _mix(c, "#808080", .55)) if not have else (lambda c: c)
        k = p["kind"]
        if k == "picker":
            import math
            cx, cy = x + w / 2, y + h / 2
            cols = ("#ff5a5a", "#ff9f3a", "#ffe94a", "#9be84a", "#4acf6a", "#4ac8c8", "#4a9bff", "#6a6aff", "#a06bff", "#d06bff", "#ff6bd0", "#ff5a8a")
            for i in range(12):
                cv.create_arc(cx - 24, cy - 24, cx + 24, cy + 24, start=i * 30, extent=30, fill=dim(cols[i]), outline="")
            cv.create_oval(cx - 11, cy - 11, cx + 11, cy + 11, fill=self.surface, outline="")
            cv.create_text(cx, cy, text="+", fill=self.fg, font=(UI, -17, "bold"))
        elif k == "mode":
            dark = p["mode"] == "dark"
            bg, fg, bar = ("#1e2128", "#e6e8eb", "#2f6fd0") if dark else ("#f3f3f3", "#202020", "#2f6fd0")
            cv.create_rectangle(x + 20, y, x + w - 20, y + h, fill=dim(bg), outline="#888888")
            cv.create_rectangle(x + 20, y, x + w - 20, y + 10, fill=dim(bar), outline="")
            cv.create_rectangle(x + 28, y + 20, x + 70, y + 26, fill=dim(fg), outline="")
            cv.create_rectangle(x + 28, y + 32, x + 56, y + 38, fill=dim(fg), outline="")
        elif k == "swatch":
            cx, cy = x + w / 2, y + h / 2
            if p["rgb"]:
                import math
                for i in range(12):
                    a0 = i * 30
                    cols = ("#ff5a5a", "#ff9f3a", "#ffe94a", "#9be84a", "#4acf6a", "#4ac8c8", "#4a9bff", "#6a6aff", "#a06bff", "#d06bff", "#ff6bd0", "#ff5a8a")
                    cv.create_arc(cx - 24, cy - 24, cx + 24, cy + 24, start=a0, extent=30, fill=dim(cols[i]), outline="")
            else:
                cv.create_oval(cx - 24, cy - 24, cx + 24, cy + 24, fill=dim(p["a"]), outline=_mix(p["a"], "#000000", .3), width=2)
        elif k == "textcol":
            cv.create_text(x + w / 2, y + h / 2, text="Aa", fill=dim(p["a"] or self.fg), font=(UI, -35, "bold"))
        elif k == "font":
            cv.create_text(x + w / 2, y + h / 2, text="12:34:56", fill=dim(self.fg), font=(p["family"], -20))
        elif k == "words":
            cv.create_text(x + w / 2, y + h / 2, text=p["text"], fill=dim(self.fg), font=(UI, -16, "bold"), width=w)
        elif k == "titlecol":
            cols = ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff", "#ff6bd0")
            import random as _r
            rr = _r.Random(3)
            for i, ch in enumerate("Toolbox"):
                col = {"normal": self.fg, "rainbow": cols[i], "shimmer": cols[(i * 2) % 7], "random": "#%06x" % rr.randrange(0x404040, 0xffffff)}[p["mode"]]
                cv.create_text(x + w / 2 - 42 + i * 14 + 7, y + h / 2, text=ch, fill=dim(col), font=(UI, -16, "bold"))
        elif k == "trail":
            cv.create_rectangle(x, y, x + w, y + h, fill="#10131c", outline="")
            gl, cols = p["glyphs"], p["colors"]
            for i in range(9):
                t = i / 8.0
                cv.create_text(x + 8 + t * (w - 16), y + h * (0.75 - 0.5 * t) + (6 if i % 2 else -6), text=gl[i % len(gl)], fill=dim(cols[i % len(cols)]), font=(UI, -(8 + int(9 * t))))
        elif k == "wfx":
            cv.create_rectangle(x, y, x + w, y + h, fill="#10131c", outline="")
            cols = p["colors"]
            if not cols:
                cv.create_text(x + w / 2, y + h / 2, text="none", fill="#6a7086", font=(UI, -12))
            for i in range(14):
                cv.create_text(x + 8 + (i * 37) % (w - 16), y + 6 + (i * 23) % (h - 12), text=p["glyph"], fill=dim(cols[i % len(cols)]), font=(UI, -(11 + (i % 4) * 2)))
        elif k == "scheme":
            a = dim(p["a"])
            cv.create_rectangle(x, y, x + w, y + h, fill=_mix(a, "#ffffff", .85), outline="")
            cv.create_rectangle(x, y, x + w, y + 14, fill=a, outline="")
            cv.create_rectangle(x + 8, y + 24, x + 56, y + 38, fill=_mix(a, "#ffffff", .6), outline="")
            cv.create_rectangle(x + 62, y + 24, x + w - 8, y + 38, fill=a, outline="")
            cv.create_rectangle(x + 8, y + 44, x + w - 8, y + 52, fill=_mix(a, "#ffffff", .4), outline="")
        elif k == "skin":
            sid = p["skin"]
            img = None
            if sid:
                try:
                    from PIL import ImageTk
                    from toolbox_app import cursor_skins
                    pic = cursor_skins.render(sid, 32)
                    if pic is not None:
                        img = ImageTk.PhotoImage(pic.resize((48, 48)))
                except Exception:                            # noqa: BLE001
                    img = None
            if img is not None:
                self.images.append(img)
                cv.create_image(x + w / 2, y + h / 2, image=img)
            else:
                cv.create_polygon(x + w / 2 - 8, y + 8, x + w / 2 - 8, y + 44, x + w / 2 + 12, y + 30, fill=dim("#333333"), outline=dim("#ffffff"))

    # ---------------------------------------------------------------- mouse
    def tile_at(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        for x0, y0, x1, y1, row in self.tiles:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return row
        return None

    def _set_hover(self, row):
        if row is not self.hover:
            self.hover = row
            self.draw()
        self.cv.config(cursor="hand2" if row is not None and row["unlocked"] else "")

    def on_motion(self, e):
        self._set_hover(self.tile_at(e))

    def on_click(self, e):
        row = self.tile_at(e)
        if row is None:
            return
        if row.get("custom") and row["unlocked"]:
            self.custom()
            return
        if not row["unlocked"]:
            self.status.set("%s is locked. %s" % (row["name"], row["need"]))
            return
        if cz.select(self.cat, row["id"], self.app):
            self.status.set("%s is on." % row["name"] + (cz.trail_note() if self.cat == "trail" else ""))
            self.pal = getattr(self.app, "pal", None) or self.pal
            self.changed()
            self.refresh()
