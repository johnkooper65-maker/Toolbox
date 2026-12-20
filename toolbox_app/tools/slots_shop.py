"""The shop of the incremental slot machine: a grid with all the upgrades (8-bit icons, a tooltip on hover, gray and black when you cannot
afford one, lit up when you can) and the prestige web (a spider web of nodes that you buy with Clover tokens, with a lot of glow).
The rules are in toolbox_app/silly_more.py (SlotMachine) and toolbox_app/slots_upgrades.py; this file only shows them and reports clicks."""
import math
import random
import time
import tkinter as tk
from tkinter import messagebox

from PIL import ImageTk

from toolbox_app import slots_icons as icons
from toolbox_app import slots_upgrades as su

FONT = "Segoe UI"
BG = "#07090f"
PANEL, TXT, DIM = "#0b0e16", "#d8dcec", "#8a90a4"
BTN = "#222838"
GOLD, GOLD_L = "#e8b93a", "#ffe48a"


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class SlotsShop(tk.Frame):
    CW, CH, GAP = 62, 84, 8                                     # one cell of the upgrade grid, and the space between cells

    def __init__(self, app, parent):
        super().__init__(parent, bg=PANEL)
        self._own_bg = True
        self.app = app
        self.tab = "up"
        self.running = False
        self._job = None
        self._photos = {}
        self.cells = {}
        self.order = []
        self._cols = 0
        self._tip = None
        self.fx = []                                           # effects: sparks, rings, the ascension flash
        self.sparks = []
        self.zoom, self.pan = 1.0, [0.0, 0.0]
        self._drag = None
        self._hover_node = None
        self._node_boxes = {}
        self._ascend_job = None
        self.t0 = time.perf_counter()
        rnd = random.Random(7)
        self.stars = [(rnd.random(), rnd.random(), rnd.random() * 6.28, rnd.choice((1, 1, 2))) for _ in range(90)]
        # ---- the top bar
        top = tk.Frame(self, bg=PANEL)
        top._own_bg = True
        top.pack(fill="x", padx=6, pady=(4, 2))
        self.back_btn = self._btn(top, "\u2190 Back to the machine", app.close_shop)
        self.back_btn.pack(side="left")
        self.up_btn = self._btn(top, "Upgrades", lambda: self.show("up"))
        self.up_btn.pack(side="left", padx=(14, 2))
        self.web_btn = self._btn(top, "Prestige web", lambda: self.show("web"))
        self.web_btn.pack(side="left", padx=2)
        self.head = tk.Label(top, text="", anchor="e", font=(FONT, 11, "bold"), bg=PANEL, fg=GOLD_L)
        self.head._own_bg = True
        self.head.pack(side="right")
        self.sub = tk.Label(self, text="", anchor="w", fg=DIM, bg=PANEL)
        self.sub._own_bg = True
        self.sub.pack(fill="x", padx=8)
        # ---- the upgrade grid
        self.up_frame = tk.Frame(self, bg=PANEL)
        self.up_frame._own_bg = True
        self.grid_cv = tk.Canvas(self.up_frame, bg=BG, highlightthickness=0, takefocus=1)
        self.grid_cv._own_bg = True
        sb = tk.Scrollbar(self.up_frame, orient="vertical", command=self.grid_cv.yview)
        self.grid_cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.grid_cv.pack(side="left", fill="both", expand=True)
        self.grid_cv.scroll_px = self._grid_scroll_px
        self.grid_cv.bind("<Configure>", lambda e: self.layout_grid())
        self.grid_cv.bind("<Motion>", self._grid_motion)
        self.grid_cv.bind("<Leave>", lambda e: self._hide_tip())
        self.grid_cv.bind("<Button-1>", self._grid_click)
        # ---- the prestige web
        self.web_frame = tk.Frame(self, bg=PANEL)
        self.web_frame._own_bg = True
        bar = tk.Frame(self.web_frame, bg=PANEL)
        bar._own_bg = True
        bar.pack(fill="x", pady=(0, 2))
        self.ascend_btn = self._btn(bar, "Ascend", self.ascend_clicked, bold=True)
        self.ascend_btn.pack(side="left", padx=(4, 8))
        self.web_info = tk.Label(bar, text="", anchor="w", justify="left", fg=TXT, bg=PANEL)
        self.web_info._own_bg = True
        self.web_info.pack(side="left")
        self.autos = tk.Frame(bar, bg=PANEL)
        self.autos._own_bg = True
        self.autos.pack(side="right", padx=6)
        self.lever_var = tk.BooleanVar(value=False)
        self.buyer_var = tk.BooleanVar(value=False)
        self.lever_chk = tk.Checkbutton(self.autos, text="Auto lever", variable=self.lever_var, command=self._autos_changed, bg=PANEL, fg=TXT, selectcolor=BTN, activebackground=PANEL, activeforeground=TXT)
        self.lever_chk._own_bg = True
        self.buyer_chk = tk.Checkbutton(self.autos, text="Auto buyer", variable=self.buyer_var, command=self._autos_changed, bg=PANEL, fg=TXT, selectcolor=BTN, activebackground=PANEL, activeforeground=TXT)
        self.buyer_chk._own_bg = True
        self.web_cv = tk.Canvas(self.web_frame, bg=BG, highlightthickness=0, takefocus=1)
        self.web_cv._own_bg = True
        self.web_cv.pack(fill="both", expand=True)
        self.web_cv.scroll_px = self._web_scroll_px
        self.web_cv.bind("<Configure>", lambda e: self._web_fit())
        self.web_cv.bind("<Motion>", self._web_motion)
        self.web_cv.bind("<Leave>", lambda e: setattr(self, "_hover_node", None))
        self.web_cv.bind("<ButtonPress-1>", self._web_press)
        self.web_cv.bind("<B1-Motion>", self._web_drag)
        self.web_cv.bind("<ButtonRelease-1>", self._web_release)
        self.web_cv.bind("<Double-Button-1>", lambda e: self._web_fit())
        self.show("up")

    @staticmethod
    def _btn(parent, text, command, bold=False):
        b = tk.Button(parent, text=text, command=command, bg=BTN, fg=TXT, activebackground="#343c52", activeforeground="#ffffff",
                      disabledforeground="#5a6070", relief="raised", bd=2, font=(FONT, 11, "bold") if bold else (FONT, 9))
        b._own_bg = True
        b._keep_colors = True
        return b

    # ---------------------------------------------------------------- showing
    @property
    def m(self):
        return self.app.machine

    def show(self, tab):
        self.tab = tab
        self.up_frame.pack_forget()
        self.web_frame.pack_forget()
        (self.up_frame if tab == "up" else self.web_frame).pack(fill="both", expand=True, padx=4, pady=4)
        self.up_btn.config(relief="sunken" if tab == "up" else "raised")
        self.web_btn.config(relief="sunken" if tab == "web" else "raised")
        self._hide_tip()
        self.update_idletasks()
        if tab == "up":
            self.layout_grid()
        else:
            self._web_fit()
        self.refresh()

    def start(self):
        self.running = True
        if self._job is None:
            self._loop()

    def stop(self):
        self.running = False
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def destroy(self):
        self.stop()
        super().destroy()

    def _loop(self):
        self._job = None
        if not self.running:
            return
        try:
            self.frame_update()
        except tk.TclError:
            return
        self._job = self.after(33 if self.tab == "web" or self.sparks or self.fx else 66, self._loop)

    def now(self):
        return time.perf_counter() - self.t0

    # ---------------------------------------------------------------- the texts at the top
    def refresh(self):
        m = self.m
        su_n = su.short_number

        def big(n):
            n = int(n)
            return format(n, ",") if n < 10 ** 9 else su_n(n)
        self.head.config(text="Credits: %s     Income: %s a second" % (big(m.credits), big(m.income())))
        if self.tab == "up":
            ready = sum(1 for uid in m.buyable())
            self.sub.config(text="%d of %d upgrades bought. Click one to buy it; a lit one can be bought now, a dark one costs more than you have." % (
                len(m.owned), len(su.UPGRADES)) + ("   %d to buy now." % ready if ready else ""))
        else:
            self.sub.config(text="Clover tokens: %d to spend  \u00b7  %d earned in all  \u00b7  %d ascension%s  \u00b7  Every token adds 2%% to your income.   "
                                 "Click a lit node to buy it, wheel = zoom, drag = move, double click = fit." % (
                m.tokens, m.claimed, m.ascensions, "" if m.ascensions == 1 else "s"))
            gain = m.token_gain()
            self.ascend_btn.config(text="Ascend  (+%d)" % gain if gain else "Ascend", state="normal" if gain >= 1 else "disabled")
            if gain:
                self.web_info.config(text="Ascending now gives %d Clover tokens. You start again with %s credits and no upgrades; the web stays." % (
                    gain, su_n(m.credits_after_ascend())))
            else:
                self.web_info.config(text=self._need_text(m))
        pb = m.pbonus()
        for chk, on, var in ((self.lever_chk, pb["lever"] > 0, self.lever_var), (self.buyer_chk, pb["autobuy"], self.buyer_var)):
            if on and not chk.winfo_ismapped():
                chk.pack(side="left", padx=4)
            elif not on and chk.winfo_ismapped():
                chk.pack_forget()
        self.lever_var.set(bool(self.app.auto_lever))
        self.buyer_var.set(bool(self.app.auto_buyer))

    @staticmethod
    def _need_text(m):
        have = m.banked + m.run_best
        need = su.TOKEN_DIVISOR * ((m.claimed + 1) / (1.0 + m.pbonus()["token_pct"])) ** 3
        return "The next Clover token needs %s credits earned in all (you have %s)." % (su.short_number(int(need)), su.short_number(int(have)))

    def _autos_changed(self):
        self.app.auto_lever = bool(self.lever_var.get())
        self.app.auto_buyer = bool(self.buyer_var.get())
        self.app.save()

    # ---------------------------------------------------------------- pictures
    def photo(self, key, scale, state):
        k = (key, scale, state)
        if k not in self._photos:
            im = icons.icon(key, scale)
            if state == "gray":
                im = icons.gray(im)
            elif state == "locked":
                im = icons.locked(im)
            self._photos[k] = ImageTk.PhotoImage(im)
        return self._photos[k]

    # ================================================================ the upgrade grid
    def _grid_scroll_px(self, px):
        from toolbox_app import scroll
        return scroll.canvas_scroll_px(self.grid_cv, px)

    def layout_grid(self):
        if self.tab != "up":
            return
        w = max(self.CW + 2 * self.GAP, self.grid_cv.winfo_width())
        cols = max(1, (w - self.GAP) // (self.CW + self.GAP))
        if cols == self._cols and self.cells:
            return
        self._cols = cols
        cv = self.grid_cv
        cv.delete("all")
        self.cells = {}
        self.order = [u["id"] for u in su.UPGRADES]
        for i, uid in enumerate(self.order):
            r, c = divmod(i, cols)
            x0 = self.GAP + c * (self.CW + self.GAP)
            y0 = self.GAP + r * (self.CH + self.GAP)
            u = su.UPGRADE[uid]
            box = (x0, y0, x0 + self.CW, y0 + self.CH)
            frame = cv.create_rectangle(*box, fill="#16161c", outline="#2a2a32", width=2)
            glow = cv.create_rectangle(x0 - 2, y0 - 2, x0 + self.CW + 2, y0 + self.CH + 2, outline="", width=0)
            img = cv.create_image(x0 + self.CW // 2, y0 + 30, image=self.photo(u["icon"], 3, "gray"))
            tier = cv.create_text(x0 + 4, y0 + 3, anchor="nw", text="", fill="#9aa0b0", font=(FONT, 7, "bold"))
            price = cv.create_text(x0 + self.CW // 2, y0 + self.CH - 10, text="", fill="#9aa0b0", font=(FONT, 8, "bold"))
            self.cells[uid] = {"box": box, "frame": frame, "glow": glow, "img": img, "tier": tier, "price": price, "state": None}
        rows = (len(self.order) + cols - 1) // cols
        cv.configure(scrollregion=(0, 0, w, rows * (self.CH + self.GAP) + self.GAP))
        self.refresh_cells(force=True)

    def cell_state(self, uid):
        m = self.m
        if uid in m.owned:
            return "owned"
        if m.locked_by(uid):
            return "locked"
        return "ready" if m.credits >= su.UPGRADE[uid]["cost"] else "gray"

    def refresh_cells(self, force=False):
        cv = self.grid_cv
        for uid, c in self.cells.items():
            st = self.cell_state(uid)
            if st == c["state"] and not force:
                continue
            c["state"] = st
            u = su.UPGRADE[uid]
            tint = {"owned": "#2a2410", "ready": "#6b5718", "gray": "#16161c", "locked": "#0b0b0f"}[st]
            edge = {"owned": "#a8842a", "ready": GOLD_L, "gray": "#2a2a32", "locked": "#17171d"}[st]
            cv.itemconfig(c["frame"], fill=tint, outline=edge)
            cv.itemconfig(c["img"], image=self.photo(u["icon"], 3, "color" if st in ("owned", "ready") else st))
            cv.itemconfig(c["tier"], text=su.roman(u["tier"]) if u["family"] != "omega" else "",
                          fill="#cfd5e6" if st in ("owned", "ready") else "#4a4f5e")
            if st == "owned":
                cv.itemconfig(c["price"], text="\u2713", fill=GOLD, font=(FONT, 11, "bold"))
            elif st == "locked":
                cv.itemconfig(c["price"], text="?", fill="#3a3d4a", font=(FONT, 10, "bold"))
            else:
                cv.itemconfig(c["price"], text=su.short_number(u["cost"]), fill="#ffe9a8" if st == "ready" else "#6a6f7e", font=(FONT, 8, "bold"))
            if st != "ready":
                cv.itemconfig(c["glow"], outline="", width=0)

    def animate_cells(self, t):
        """Every upgrade that can be bought now breathes: its panel and its edge light up and dim."""
        cv = self.grid_cv
        k = 0.5 + 0.5 * math.sin(t * 4.2)
        for uid, c in self.cells.items():
            if c["state"] == "ready":
                cv.itemconfig(c["frame"], fill=mix("#5a4a14", "#8c7424", k), outline=mix("#ffd23f", "#fff2b0", k))
                cv.itemconfig(c["glow"], outline=mix("#7a5c10", "#ffd23f", k), width=2)
        # (nothing else moves)

    def cell_at(self, x, y):
        """The id of the upgrade under a point of the grid canvas (canvas coordinates), or None."""
        for uid, c in self.cells.items():
            x0, y0, x1, y1 = c["box"]
            if x0 <= x <= x1 and y0 <= y <= y1:
                return uid
        return None

    def _grid_motion(self, e):
        uid = self.cell_at(self.grid_cv.canvasx(e.x), self.grid_cv.canvasy(e.y))
        self._show_tip(uid, self.grid_cv.canvasx(e.x), self.grid_cv.canvasy(e.y)) if uid else self._hide_tip()

    def tip_text(self, uid):
        """(title, lines, colour) of the tooltip of an upgrade."""
        m = self.m
        u = su.UPGRADE[uid]
        st = self.cell_state(uid)
        if st == "locked":
            prev = su.UPGRADE[m.locked_by(uid)]["name"]
            return "???", ["Locked: buy %s first." % prev], "#8a8fa0"
        lines = [u["desc"], "Price: %s credits" % format(u["cost"], ",")]
        if st == "owned":
            lines.append("Bought.")
        elif st == "ready":
            lines.append("You can buy this now: click it.")
        else:
            lines.append("%s more credits needed." % su.short_number(u["cost"] - m.credits))
        return u["name"], lines, GOLD_L if st in ("ready", "owned") else "#b8bccb"

    def _show_tip(self, uid, x, y):
        title, lines, col = self.tip_text(uid)
        key = (uid, title, tuple(lines))
        if self._tip and self._tip[0] == key and self._tip[1] == (round(x), round(y)):
            return
        self._hide_tip()
        self._draw_tip(self.grid_cv, x, y, title, lines, col)
        self._tip = (key, (round(x), round(y)))

    def _draw_tip(self, cv, x, y, title, lines, col):
        items = [cv.create_text(0, 0, anchor="nw", text=title, fill=col, font=(FONT, 10, "bold"), tags="tip", width=260)]
        y_off = 18
        for ln in lines:
            items.append(cv.create_text(0, y_off, anchor="nw", text=ln, fill="#dfe3f0", font=(FONT, 9), tags="tip", width=260))
            y_off += 15 * (1 + len(ln) // 38)
        x0, y0, x1, y1 = cv.bbox("tip")
        w, h = x1 - x0 + 16, y1 - y0 + 12
        vx0, vy0 = cv.canvasx(0), cv.canvasy(0)
        vx1, vy1 = vx0 + cv.winfo_width(), vy0 + cv.winfo_height()
        px = x + 16 if x + 16 + w < vx1 else x - 16 - w
        py = y + 12 if y + 12 + h < vy1 else y - 12 - h
        px, py = max(vx0 + 2, px), max(vy0 + 2, py)
        cv.move("tip", px + 8 - x0, py + 6 - y0)
        r = cv.create_rectangle(px, py, px + w, py + h, fill="#0e1018", outline=col, width=2, tags="tip")
        cv.tag_lower(r, items[0])
        cv.tag_raise("tip")

    def _hide_tip(self):
        self._tip = None
        for cv in (self.grid_cv, self.web_cv):
            cv.delete("tip")

    def _grid_click(self, e):
        self.grid_cv.focus_set()
        uid = self.cell_at(self.grid_cv.canvasx(e.x), self.grid_cv.canvasy(e.y))
        if uid:
            self.buy(uid)

    def buy(self, uid):
        ok = self.app.buy_upgrade(uid)
        if ok:
            self.refresh_cells()
            self.refresh()
            x0, y0, x1, y1 = self.cells[uid]["box"] if uid in self.cells else (0, 0, 0, 0)
            self.burst(self.grid_cv, (x0 + x1) / 2.0, (y0 + y1) / 2.0, GOLD_L)
            self._tip = None
        return ok

    # ================================================================ effects
    def burst(self, cv, x, y, color, n=16, ring=True):
        now = self.now()
        for _ in range(n):
            a = random.uniform(0, 6.283)
            v = random.uniform(40, 150)
            self.sparks.append({"cv": cv, "x": x, "y": y, "vx": math.cos(a) * v, "vy": math.sin(a) * v - 30, "t0": now,
                                "life": random.uniform(0.4, 0.9), "col": color, "r": random.uniform(1.5, 3.0)})
        if ring:
            self.fx.append({"k": "ring", "cv": cv, "x": x, "y": y, "t0": now, "life": 0.6, "col": color})

    def draw_fx_grid(self, now):
        cv = self.grid_cv
        cv.delete("fx")
        keep = []
        for s in self.sparks:
            if s["cv"] is not cv:
                keep.append(s)
                continue
            t = now - s["t0"]
            if t >= s["life"]:
                continue
            x = s["x"] + s["vx"] * t
            y = s["y"] + s["vy"] * t + 120 * t * t
            r = s["r"] * (1 - t / s["life"])
            cv.create_rectangle(x - r, y - r, x + r, y + r, fill=s["col"], outline="", tags="fx")
            keep.append(s)
        self.sparks = keep
        keepfx = []
        for f in self.fx:
            if f["k"] == "ring" and f["cv"] is cv:
                t = (now - f["t0"]) / f["life"]
                if t >= 1:
                    continue
                r = 10 + 40 * t
                cv.create_oval(f["x"] - r, f["y"] - r, f["x"] + r, f["y"] + r, outline=mix(f["col"], BG, t), width=2, tags="fx")
            keepfx.append(f)
        self.fx = keepfx
        cv.tag_raise("tip")

    # ================================================================ the prestige web
    def _web_scroll_px(self, px):
        self._zoom_by(0.9 if px > 0 else 1.1)
        return True

    def _web_fit(self):
        if self.tab != "web":
            return
        w, h = max(200, self.web_cv.winfo_width()), max(200, self.web_cv.winfo_height())
        radius = 46 + su.RINGS * 40 + 30
        self.zoom = min(w, h) / (2.0 * radius)
        self.base_zoom = self.zoom
        self.stretch = max(1.0, min(1.8, w / float(h) * 0.8))              # a wide window spreads the web sideways
        self.pan = [0.0, 0.0]

    def _zoom_by(self, f):
        base = getattr(self, "base_zoom", 1.0)
        self.zoom = max(base * 0.8, min(base * 3.0, self.zoom * f))

    def world_to_screen(self, x, y):
        cv = self.web_cv
        return (cv.winfo_width() / 2.0 + self.pan[0] + x * self.zoom * getattr(self, "stretch", 1.0),
                cv.winfo_height() / 2.0 + self.pan[1] + y * self.zoom)

    def node_at(self, sx, sy):
        rad = max(13.0, 16.0 * self.zoom)
        best, bd = None, rad * rad
        for nid, n in su.NODES.items():
            x, y = self.world_to_screen(n["x"], n["y"])
            d = (x - sx) ** 2 + (y - sy) ** 2
            if d <= bd:
                best, bd = nid, d
        return best

    def node_state(self, nid):
        m = self.m
        if nid == su.CENTER or nid in m.nodes:
            return "owned"
        if not su.can_reach(m.nodes, nid):
            return "far"
        return "ready" if m.tokens >= su.NODES[nid]["cost"] else "reach"

    def _web_motion(self, e):
        if self._drag and self._drag["moved"]:
            return
        self._hover_node = self.node_at(e.x, e.y)
        self.web_cv.config(cursor="hand2" if self._hover_node and self.node_state(self._hover_node) == "ready" else "")

    def _web_press(self, e):
        self.web_cv.focus_set()
        self._drag = {"x": e.x, "y": e.y, "pan": list(self.pan), "moved": False, "node": self.node_at(e.x, e.y)}

    def _web_drag(self, e):
        d = self._drag
        if not d:
            return
        if abs(e.x - d["x"]) + abs(e.y - d["y"]) > 5:
            d["moved"] = True
        if d["moved"]:
            self.pan = [d["pan"][0] + e.x - d["x"], d["pan"][1] + e.y - d["y"]]
            self._hover_node = None

    def _web_release(self, e):
        d, self._drag = self._drag, None
        if d and not d["moved"] and d["node"]:
            self.buy_node(d["node"])

    def buy_node(self, nid):
        ok = self.app.buy_node(nid)
        if ok:
            self.web_buy_fx(nid)
        return ok

    def web_buy_fx(self, nid):
        n = su.NODES[nid]
        now = self.now()
        x, y = self.world_to_screen(n["x"], n["y"])
        self.burst(self.web_cv, x, y, n["color"], n=26, ring=False)
        self.fx.append({"k": "wave", "cv": self.web_cv, "node": nid, "t0": now, "life": 1.1, "col": n["color"]})
        self.fx.append({"k": "ring", "cv": self.web_cv, "node": nid, "t0": now, "life": 0.9, "col": n["color"]})

    def ascend_clicked(self):
        m = self.m
        gain = m.token_gain()
        if gain < 1:
            return False
        if not messagebox.askyesno("Ascend", "Ascend now for %d Clover tokens?\n\nYour credits and all upgrades are reset (you start with %s credits). "
                                   "The prestige web and your tokens stay." % (gain, su.short_number(m.credits_after_ascend())), parent=self):
            return False
        self.start_ascension()
        return True

    def start_ascension(self):
        """The flash and the rings, and in the middle of them the reset (so the screen changes while nothing can be seen)."""
        if self._ascend_job is not None:
            return
        self.fx.append({"k": "ascend", "cv": self.web_cv, "t0": self.now(), "life": 2.0, "col": "#ffffff", "done": False})
        self.start()

    # ---- drawing (everything is drawn again every frame: a few hundred items)
    def draw_web(self, now):
        cv = self.web_cv
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        m = self.m
        # the stars of the background
        for sx, sy, ph, size in self.stars:
            k = 0.5 + 0.5 * math.sin(now * 1.3 + ph)
            col = mix("#10131c", "#5a6280", k)
            x, y = sx * w, sy * h
            cv.create_rectangle(x, y, x + size, y + size, fill=col, outline="")
        z = self.zoom
        P = self.world_to_screen
        # the rings of the web: a thread around the middle on every ring (the real links are brighter)
        for ring in range(1, su.RINGS + 1):
            pts = []
            for b in range(len(su.BRANCHES)):
                n = su.NODES["n%d_%d" % (b, ring)]
                pts.extend(P(n["x"], n["y"]))
            pts.extend(pts[:2])
            cv.create_line(*pts, fill="#171b28", width=1)
        owned = set(m.nodes) | {su.CENTER}
        # the threads between the nodes
        edges = su.node_edges()
        for i, (a, b) in enumerate(edges):
            na, nb = su.NODES[a], su.NODES[b]
            x0, y0 = P(na["x"], na["y"])
            x1, y1 = P(nb["x"], nb["y"])
            ao, bo = a in owned, b in owned
            if ao and bo:
                col = nb["color"] if nb["branch"] >= 0 else na["color"]
                cv.create_line(x0, y0, x1, y1, fill=mix(BG, col, 0.5), width=max(2, 3 * z))
                for j in range(2):                                      # light that runs along a thread that is in use
                    t = (now * 0.35 + i * 0.173 + j * 0.5) % 1.0
                    px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                    r = max(1.5, 2.2 * z)
                    cv.create_oval(px - r, py - r, px + r, py + r, fill=mix(col, "#ffffff", 0.6), outline="")
            elif ao or bo:
                far = nb if ao else na
                st = self.node_state(far["id"])
                col = far["color"]
                cv.create_line(x0, y0, x1, y1, fill=mix(BG, col, 0.45 if st == "ready" else 0.22), width=max(1, 2 * z), dash=(4, 4) if st != "ready" else ())
            else:
                cv.create_line(x0, y0, x1, y1, fill="#1c2030", width=1)
        # the wave of a bought node: it runs out along the threads
        for f in self.fx:
            if f["k"] == "wave" and f["cv"] is cv:
                t = (now - f["t0"]) / f["life"]
                n = su.NODES[f["node"]]
                cx, cy = P(n["x"], n["y"])
                r = t * 260 * z
                cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=mix(f["col"], BG, min(1.0, t)), width=2)
        # the nodes
        scale = 1 if z < 1.15 else (2 if z < 2.2 else 3)
        rad = max(9.0 * scale + 4, 14.0 * z)
        self._node_boxes = {}
        for nid, n in su.NODES.items():
            x, y = P(n["x"], n["y"])
            if x < -40 or y < -40 or x > w + 40 or y > h + 40:
                continue
            st = self.node_state(nid)
            col = n["color"]
            r = rad * (1.5 if nid == su.CENTER else 1.0)
            pulse = 0.5 + 0.5 * math.sin(now * 3.0 + n["ring"] * 0.6 + max(n["branch"], 0))
            if st == "owned":
                cv.create_oval(x - r - 5 - 3 * pulse, y - r - 5 - 3 * pulse, x + r + 5 + 3 * pulse, y + r + 5 + 3 * pulse, outline=mix(BG, col, 0.35 + 0.3 * pulse), width=2)
                fill, edge = mix("#10131c", col, 0.30), col
            elif st == "ready":
                cv.create_oval(x - r - 4 - 5 * pulse, y - r - 4 - 5 * pulse, x + r + 4 + 5 * pulse, y + r + 4 + 5 * pulse, outline=mix(col, "#ffffff", 0.4), width=2)
                fill, edge = mix("#10131c", col, 0.55 + 0.25 * pulse), mix(col, "#ffffff", 0.5)
            elif st == "reach":
                fill, edge = "#171a24", mix("#2a2e3c", col, 0.35)
            else:
                fill, edge = "#0b0c11", "#1b1e29"
            cv.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=edge, width=2)
            key = "core" if nid == su.CENTER else icons.BRANCH_ICONS[n["branch"]]
            ph = self.photo(key, scale, "color" if st in ("owned", "ready") else ("gray" if st == "reach" else "locked"))
            cv.create_image(x, y, image=ph)
            if st in ("ready", "reach"):
                cv.create_text(x, y + r + 8, text=str(n["cost"]), fill="#ffe9a8" if st == "ready" else "#6a6f7e", font=(FONT, max(7, int(8 * z + 2)), "bold"))
            if self.node_state(nid) == "owned" and n["ring"] == su.RINGS:
                cv.create_text(x, y - r - 7, text="\u2605", fill=col, font=(FONT, 9))
            self._node_boxes[nid] = (x, y, r)
        # sparks
        keep = []
        for s in self.sparks:
            if s["cv"] is not cv:
                keep.append(s)
                continue
            t = now - s["t0"]
            if t >= s["life"]:
                continue
            x = s["x"] + s["vx"] * t
            y = s["y"] + s["vy"] * t + 90 * t * t
            r = s["r"] * (1 - t / s["life"])
            cv.create_rectangle(x - r, y - r, x + r, y + r, fill=s["col"], outline="")
            keep.append(s)
        self.sparks = keep
        # the rings
        keepfx = []
        for f in self.fx:
            if f["cv"] is cv and f["k"] == "ring":
                t = (now - f["t0"]) / f["life"]
                if t >= 1:
                    continue
                if "node" in f:
                    n = su.NODES[f["node"]]
                    fx, fy = P(n["x"], n["y"])
                else:
                    fx, fy = f["x"], f["y"]
                r = 12 + 60 * t
                cv.create_oval(fx - r, fy - r, fx + r, fy + r, outline=mix(f["col"], BG, t), width=3)
                keepfx.append(f)
            elif f["cv"] is cv and f["k"] == "wave":
                if (now - f["t0"]) / f["life"] < 1:
                    keepfx.append(f)
            elif f["k"] == "ascend":
                keepfx.append(f)
            else:
                keepfx.append(f)
        self.fx = keepfx
        # the ascension: rings out of the middle, a white flash, and the reset when it is all white
        for f in list(self.fx):
            if f["k"] != "ascend":
                continue
            t = (now - f["t0"]) / f["life"]
            cx, cy = w / 2.0 + self.pan[0], h / 2.0 + self.pan[1]
            for i in range(4):
                tt = t * 1.6 - i * 0.18
                if 0 < tt < 1:
                    r = tt * max(w, h) * 0.8
                    cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=mix("#ffffff", BG, tt), width=4)
            a = 1 - abs(t - 0.45) / 0.45 if t < 0.9 else 0
            if a > 0:
                cv.create_rectangle(0, 0, w, h, fill=mix(BG, "#ffffff", min(1.0, a)), outline="", stipple="" if a > 0.7 else "gray50")
            if t >= 0.45 and not f["done"]:
                f["done"] = True
                self.app.do_ascend()
                self.refresh()
            if t >= 1:
                self.fx.remove(f)
        # the tooltip of the node under the pointer
        hn = self._hover_node
        if hn and hn in self._node_boxes and not (self._drag and self._drag["moved"]):
            x, y, r = self._node_boxes[hn]
            n = su.NODES[hn]
            st = self.node_state(hn)
            lines = [n["desc"]]
            if hn != su.CENTER:
                lines.append("Price: %d Clover token%s   (%s)" % (n["cost"], "" if n["cost"] == 1 else "s", su.BRANCHES[n["branch"]][0]))
                lines.append({"owned": "Bought.", "ready": "You can buy this now: click it.",
                              "reach": "%d more tokens needed." % (n["cost"] - m.tokens), "far": "Buy a node next to it first."}[st])
            self._draw_tip(cv, x + r, y, n["name"], lines, n["color"] if st != "far" else "#8a8fa0")

    def frame_update(self):
        now = self.now()
        m = self.m
        if self.tab == "up":
            self.refresh_cells()
            self.animate_cells(now)
            self.draw_fx_grid(now)
        else:
            self.draw_web(now)
        if int(now * 4) != getattr(self, "_rt", None):                  # the texts four times a second
            self._rt = int(now * 4)
            self.refresh()
