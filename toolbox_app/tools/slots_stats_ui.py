"""The Stats page of the slot machine shop (36.2): every number behind the income and the payouts, the time played and the lifetime totals.
The rules for what is listed are in slots_stats.py (no Tk there). One canvas, redrawn four times a second."""
import time
import tkinter as tk

from toolbox_app import slots_stats

FONT = "Segoe UI"
BG, PANEL, DIM, GOLD = "#0d0f16", "#141824", "#8a90a4", "#ffd86b"
COLORS = ("#ffd86b", "#7dff8a", "#5ec8ff", "#ff9a8a", "#c58bff", "#ffb23a", "#7dffe0", "#d9a066")


class StatsPage:
    def __init__(self, shop, parent):
        self.shop = shop
        self.frame = tk.Frame(parent, bg=PANEL)
        self.frame._own_bg = True
        self.cv = tk.Canvas(self.frame, bg=BG, highlightthickness=0, takefocus=1)
        self.cv._own_bg = True
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Enter>", lambda e: self.cv.focus_set())
        self.cv.bind("<MouseWheel>", lambda e: self.scroll_by(-60 if e.delta > 0 else 60))
        self.cv.bind("<Button-4>", lambda e: self.scroll_by(-60))
        self.cv.bind("<Button-5>", lambda e: self.scroll_by(60))
        self.cv.bind("<ButtonPress-1>", self.on_press)
        self.cv.scroll_px = lambda px: self.scroll_by(px)
        self.scroll = 0.0
        self.max_scroll = 0.0
        self._last = 0.0
        self._boxes = []

    def scroll_by(self, px):
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + px))
        self._last = 0.0

    def on_press(self, e):
        self.shop.app.orb_try(self.cv, e)

    def frame_update(self, now, dt):
        t = time.perf_counter()
        if t - self._last < 0.25:
            return
        self._last = t
        cv = self.cv
        cv.delete("all")
        w, h = max(560, cv.winfo_width()), max(360, cv.winfo_height())
        cv.create_rectangle(0, 0, w, h, fill=BG, outline="")
        m = self.shop.app.machine
        rep = slots_stats.report(m)
        colw = w - 28
        cols = 2 if w >= 1100 else 1
        colw = (w - 28 - (cols - 1) * 16) // cols
        ys = [10 - self.scroll] * cols
        for i, (title, rows) in enumerate(rep):
            c = min(range(cols), key=lambda k: ys[k]) if cols > 1 else 0
            x0 = 14 + c * (colw + 16)
            y = ys[c]
            col = COLORS[i % len(COLORS)]
            cv.create_rectangle(x0, y, x0 + colw, y + 26, fill="#161b2a", outline=col)
            cv.create_text(x0 + 10, y + 13, anchor="w", text=title, fill=col, font=(FONT, 11, "bold"))
            y += 30
            for label, value, why in rows:
                rh = 38 if why else 24
                cv.create_rectangle(x0, y, x0 + colw, y + rh - 2, fill="#121623", outline="#20263a")
                cv.create_text(x0 + 10, y + 11, anchor="w", text=label, fill="#dfe3f0", font=(FONT, 9))
                cv.create_text(x0 + colw - 10, y + 11, anchor="e", text=value, fill="#ffffff", font=(FONT, 9, "bold"), width=int(colw * 0.55))
                if why:
                    cv.create_text(x0 + 10, y + 27, anchor="w", text=why, fill=DIM, font=(FONT, 7), width=colw - 20)
                y += rh
            ys[c] = y + 12
        end = max(ys)
        self.max_scroll = max(0.0, end - h + self.scroll + 6)
        self.shop.app.draw_orb(cv)
