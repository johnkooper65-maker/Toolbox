"""The shop of the incremental slot machine: a grid with all the upgrades (8-bit icons, a tooltip on hover, gray and black when you cannot
afford one, lit up when you can) and the prestige web (a spider web of nodes that you buy with Clover tokens, with a lot of glow).
The rules are in toolbox_app/silly_more.py (SlotMachine) and toolbox_app/slots_upgrades.py; this file only shows them and reports clicks."""
import math
import random
import time
import tkinter as tk
from tkinter import messagebox

from PIL import ImageTk

from toolbox_app import slots_fish as sfi
from toolbox_app import slots_garden as sg
from toolbox_app import slots_icons as icons
from toolbox_app import slots_meta as meta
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
        self._last_t = self.t0
        self.note_text, self.note_until = "", 0.0
        self.hits = []                                         # the clickable boxes of the Transcend / Skins page: (x0, y0, x1, y1, kind, arg)
        self.pg_hover = None
        self._hov = {}                                         # node id -> how much it is lifted (0..1), eased
        self._anchor = None
        self.zoom_t = 1.0
        self._disc_seen = None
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
        self.tr_btn = self._btn(top, "Transcend", lambda: self.show("tr"))
        self.tr_btn.pack(side="left", padx=2)
        self.skin_btn = self._btn(top, "Skins & rewards", lambda: self.show("skins"))
        self.skin_btn.pack(side="left", padx=2)
        self.garden_btn = self._btn(top, "Garden", lambda: self.show("garden"))
        self.garden_btn.pack(side="left", padx=2)
        self.fish_btn = self._btn(top, "Fishing", lambda: self.show("fish"))
        self.fish_btn.pack(side="left", padx=2)
        self.craft_btn = self._btn(top, "Crafting", lambda: self.show("craft"))
        self.craft_btn.pack(side="left", padx=2)
        self.shrine_btn = self._btn(top, "Shrine", lambda: self.show("shrine"))
        self.shrine_btn.pack(side="left", padx=2)
        self.arcade_btn = self._btn(top, "Arcade", lambda: self.show("arcade"))
        self.arcade_btn.pack(side="left", padx=2)
        self.house_btn = self._btn(top, "House", lambda: self.show("house"))
        self.house_btn.pack(side="left", padx=2)
        self.stats_btn = self._btn(top, "Stats", lambda: self.show("stats"))
        self.stats_btn.pack(side="left", padx=2)
        self.top_btn = self._btn(top, "", app.toggle_top)
        self.top_btn.pack(side="right", padx=(8, 0))
        self.filter = "all"                                    # the upgrade grid: all / owned / todo (not bought yet)
        subrow = tk.Frame(self, bg=PANEL)                      # (the filter sits on the line of the text, so that the top bar has room for every tab)
        subrow._own_bg = True
        subrow.pack(fill="x", padx=8)
        self.head = tk.Label(subrow, text="", anchor="e", font=(FONT, 11, "bold"), bg=PANEL, fg=GOLD_L)          # (credits and income: on the line under the tabs, where there is room)
        self.head._own_bg = True
        self.head.pack(side="right")
        self.filter_btn = self._btn(subrow, "Show: all", self.cycle_filter)
        self.sub = tk.Label(subrow, text="", anchor="w", fg=DIM, bg=PANEL)
        self.sub._own_bg = True
        self.sub.pack(side="left", fill="x", expand=True)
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
        self.grid_cv.bind("<Enter>", lambda e: self.grid_cv.focus_set())          # (on Windows the wheel goes to the widget that has the focus)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.grid_cv.bind(seq, self._grid_wheel)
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
        # ---- the Transcend and Skins pages (one canvas, drawn again every frame; the clickable boxes are in self.hits)
        self.pg_frame = tk.Frame(self, bg=PANEL)
        self.pg_frame._own_bg = True
        self.pg_cv = tk.Canvas(self.pg_frame, bg=BG, highlightthickness=0, takefocus=1)
        self.pg_cv._own_bg = True
        pgsb = tk.Scrollbar(self.pg_frame, orient="vertical", command=self.pg_cv.yview)
        self.pg_cv.configure(yscrollcommand=pgsb.set)
        pgsb.pack(side="right", fill="y")
        self.pg_cv.pack(side="left", fill="both", expand=True)
        self.pg_cv.scroll_px = lambda px: __import__("toolbox_app.scroll", fromlist=["x"]).canvas_scroll_px(self.pg_cv, px)
        self.pg_cv.bind("<Motion>", self._pg_motion)
        self.pg_cv.bind("<Enter>", lambda e: self.pg_cv.focus_set())
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.pg_cv.bind(seq, self._pg_wheel)
        self.pg_cv.bind("<Leave>", lambda e: setattr(self, "pg_hover", None))
        self.pg_cv.bind("<Button-1>", self._pg_click)
        from toolbox_app.tools import slots_garden_ui
        self.garden = slots_garden_ui.GardenPage(self, self)
        from toolbox_app.tools import slots_fish_ui
        self.fishing = slots_fish_ui.FishPage(self, self)
        from toolbox_app.tools import slots_craft_ui
        self.crafting = slots_craft_ui.CraftPage(self, self)
        from toolbox_app.tools import slots_gacha_ui
        self.shrine = slots_gacha_ui.ShrinePage(self, self)
        from toolbox_app.tools import slots_arcade_ui
        self.arcade = slots_arcade_ui.ArcadePage(self, self)
        self.house = slots_arcade_ui.HousePage(self, self)
        from toolbox_app.tools import slots_stats_ui
        self.stats = slots_stats_ui.StatsPage(self, self)
        self.top_changed()
        self.show("up")

    @staticmethod
    def _btn(parent, text, command, bold=False):
        b = tk.Button(parent, text=text, command=command, bg=BTN, fg=TXT, activebackground="#343c52", activeforeground="#ffffff",
                      disabledforeground="#5a6070", relief="raised", bd=2, font=(FONT, 11, "bold") if bold else (FONT, 9), padx=5 if not bold else 8)
        b._own_bg = True
        b._keep_colors = True
        return b

    # ---------------------------------------------------------------- showing
    @property
    def m(self):
        return self.app.machine

    def show(self, tab):
        self.tab = tab
        for f in (self.up_frame, self.web_frame, self.pg_frame, self.garden.frame, self.fishing.frame, self.crafting.frame, self.shrine.frame, self.arcade.frame, self.house.frame, self.stats.frame):
            f.pack_forget()
        {"up": self.up_frame, "web": self.web_frame, "garden": self.garden.frame, "fish": self.fishing.frame, "craft": self.crafting.frame, "shrine": self.shrine.frame, "arcade": self.arcade.frame, "house": self.house.frame, "stats": self.stats.frame}.get(tab, self.pg_frame).pack(fill="both", expand=True, padx=4, pady=4)
        for t, b in (("up", self.up_btn), ("web", self.web_btn), ("tr", self.tr_btn), ("skins", self.skin_btn), ("garden", self.garden_btn), ("fish", self.fish_btn), ("craft", self.craft_btn), ("shrine", self.shrine_btn), ("arcade", self.arcade_btn), ("house", self.house_btn), ("stats", self.stats_btn)):
            b.config(relief="sunken" if tab == t else "raised")
        self._hide_tip()
        if tab == "up":
            self.filter_btn.pack(side="right", padx=(0, 2), before=self.sub)
        else:
            self.filter_btn.pack_forget()
        self.update_idletasks()
        if tab == "up":
            self.layout_grid()
        elif tab == "web":
            self._web_fit()
        elif tab == "garden":
            self.garden.scroll = 0.0
        elif tab == "fish":
            self.fishing.scroll = 0.0
        elif tab == "craft":
            self.crafting.scroll = 0.0
        elif tab == "shrine":
            self.shrine.scroll = 0.0
        elif tab == "arcade":
            self.arcade.scroll = 0.0
        elif tab == "house":
            self.house.scroll = 0.0
        elif tab == "stats":
            self.stats.scroll = 0.0
            self.stats._last = 0.0
        else:
            self.pg_cv.yview_moveto(0)
        self.refresh()

    def top_changed(self):
        """The text of the button that hides or shows the Toolbox's bars (the ones with "Back to menu")."""
        self.top_btn.config(text="Show top bar" if self.app.top_hidden else "Hide top bar")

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
        self._job = self.after(33 if self.tab != "up" or self.sparks or self.fx or self.m.orb else 66, self._loop)

    def now(self):
        return time.perf_counter() - self.t0

    # ---------------------------------------------------------------- the texts at the top
    def note(self, text, secs=5.0):
        """A message over the line under the tabs (the banners of the machine are not on screen here)."""
        self.note_text, self.note_until = text, time.perf_counter() + secs
        self.refresh()

    def pu_summary(self):
        m = self.m
        out = []
        for kind, left, _total in m.active_powerups():
            val = m.fx[kind][1]
            out.append("%s %s %ds" % (meta.POWERUPS[kind][0], ("x%g" % val) if kind in ("frenzy", "lucky") else ("-%g%%" % val), math.ceil(left)))
        if m.free_left:
            out.append("Free spins %d" % m.free_left)
        return "   \u26a1 " + ", ".join(out) if out else ""

    def refresh(self):
        m = self.m
        su_n = su.short_number

        def big(n):
            n = int(n)
            return format(n, ",") if n < 10 ** 9 else su_n(n)
        self.head.config(text="Credits: %s     Income: %s a second%s" % (big(m.credits), big(m.income()), self.pu_summary()))
        self.tr_btn.config(state="normal" if (m.pbonus()["transcend"] or m.transcends or m.aether) else "disabled")
        self.garden_btn.config(state="normal" if m.garden_open() else "disabled", text="Garden" if m.garden_open() else "Garden (locked)")
        self.fish_btn.config(state="normal" if m.fish_open() else "disabled", text="Fishing" if m.fish_open() else "Fishing (locked)")
        self.craft_btn.config(state="normal" if m.craft_open() else "disabled", text="Crafting" if m.craft_open() else "Crafting (locked)")
        self.shrine_btn.config(state="normal" if m.gacha_open() else "disabled", text="Shrine" if m.gacha_open() else "Shrine (locked)")
        self.arcade_btn.config(state="normal" if m.arcade_open() else "disabled", text="Arcade")
        self.house_btn.config(state="normal" if m.house_open() else "disabled", text="House")
        if time.perf_counter() < self.note_until and self.note_text:
            self.sub.config(text=self.note_text, fg=GOLD_L)
            self._refresh_autos(m)
            return
        self.sub.config(fg=DIM)
        if self.tab == "tr":
            self.sub.config(text="Aether: %d to spend  \u00b7  %d earned in all  \u00b7  %d of %d Transcends." % (m.aether, m.aether_all, m.transcends, meta.FINALE_AT))
        elif self.tab == "skins":
            self.sub.config(text="%d of %d skins  \u00b7  %d of %d effects  \u00b7  %d of %d Toolbox rewards from the slot machine." % (
                len(m.skins), len(meta.SKINS), len(m.effects), len(meta.EFFECTS), len(m.unlocked), len(meta.UNLOCKS)))
        elif self.tab == "up":
            ready = sum(1 for uid in m.buyable())
            self.sub.config(text="%d of %d upgrades bought. Click one to buy it; a lit one can be bought now, a dark one costs more than you have." % (
                len(m.owned), sum(1 for u in su.UPGRADES if m.gate_open(u["id"]))) + ("   %d to buy now." % ready if ready else ""))
        elif self.tab == "web":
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
        self._refresh_autos(m)

    def _refresh_autos(self, m):
        pb = m.pbonus()
        for chk, on, var in ((self.lever_chk, m.lever_secs() > 0, self.lever_var), (self.buyer_chk, pb["autobuy"], self.buyer_var)):
            if on and not chk.winfo_ismapped():
                chk.pack(side="left", padx=4)
            elif not on and chk.winfo_ismapped():
                chk.pack_forget()
        self.lever_var.set(bool(self.app.auto_lever))
        self.buyer_var.set(bool(self.app.auto_buyer))

    @staticmethod
    def _need_text(m):
        pct = m.bonus()["token_pct"] + m.pbonus()["token_pct"] + m.gbonus()["token_pct"]
        need = su.credits_for_token(m.claimed, pct)
        return "The next Clover token needs a run worth %s credits (this run: %s). The more tokens you own, the dearer it gets." % (su.short_number(int(need)), su.short_number(int(m.run_best)))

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

    FILTERS = (("all", "Show: all"), ("owned", "Show: only owned"), ("todo", "Show: not bought"))

    def cycle_filter(self):
        keys = [k for k, _t in self.FILTERS]
        self.filter = keys[(keys.index(self.filter) + 1) % len(keys)]
        self.filter_btn.config(text=dict(self.FILTERS)[self.filter])
        self._cols = None                                      # (lay the grid out again with what passes the filter)
        self.layout_grid()
        self.grid_cv.yview_moveto(0)

    def _passes(self, uid):
        if not self.m.gate_open(uid):                          # (the upgrades of something that is not open yet stay hidden)
            return False
        return self.filter == "all" or (uid in self.m.owned) == (self.filter == "owned")

    def _gates_now(self):
        return tuple(self.m.gate_open(u["id"]) for u in su.UPGRADES if u.get("gate") and u["id"] not in self.m.owned)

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
        self._laid_gates = self._gates_now()
        self.order = [u["id"] for u in su.UPGRADES if self._passes(u["id"])]
        self._laid_owned = len(self.m.owned)
        if not self.order:
            cv.create_text(w // 2, 60, text="Nothing here yet." if self.filter == "owned" else "You bought everything.", fill="#9aa0b0", font=(FONT, 12, "bold"))
        for i, uid in enumerate(self.order):
            r, c = divmod(i, cols)
            x0 = self.GAP + c * (self.CW + self.GAP)
            y0 = self.GAP + r * (self.CH + self.GAP)
            u = su.UPGRADE[uid]
            box = (x0, y0, x0 + self.CW, y0 + self.CH)
            frame = cv.create_rectangle(*box, fill="#16161c", outline="#2a2a32", width=2)
            glow = cv.create_rectangle(x0 - 2, y0 - 2, x0 + self.CW + 2, y0 + self.CH + 2, outline="", width=0)
            img = cv.create_image(x0 + self.CW // 2, y0 + 30, image=self.photo(u["icon"], 3, "gray"))
            mats = self.m.mats_of("upgrade", uid)
            matimg = cv.create_image(x0 + self.CW - 11, y0 + 11, image=self.photo("crop_" + next(iter(mats)), 1, "gray")) if mats else None
            tier = cv.create_text(x0 + 4, y0 + 3, anchor="nw", text="", fill="#9aa0b0", font=(FONT, 7, "bold"))
            price = cv.create_text(x0 + self.CW // 2, y0 + self.CH - 10, text="", fill="#9aa0b0", font=(FONT, 8, "bold"))
            self.cells[uid] = {"box": box, "frame": frame, "glow": glow, "img": img, "tier": tier, "price": price, "state": None, "mat": matimg, "has": None}
        rows = (len(self.order) + cols - 1) // cols
        cv.configure(scrollregion=(0, 0, w, rows * (self.CH + self.GAP) + self.GAP))
        self.refresh_cells(force=True)

    def cell_state(self, uid):
        m = self.m
        if uid in m.owned:
            return "owned"
        if m.locked_by(uid):
            return "locked"
        return "ready" if m.credits >= m.price(uid) and m.has_mats("upgrade", uid) and m.fish.has_extra(sfi.extra_cost("upgrade", uid)) else "gray"

    def mat_line(self, kind, ident):
        """'Needs 2 Gold (you have 1)' for something that costs materials (an empty string for most things)."""
        mats = self.m.mats_of(kind, ident)
        extra = sfi.extra_cost(kind, ident)
        out = []
        if mats:
            have = self.m.garden.mats
            out.append("Needs: " + ", ".join("%d %s (you have %d)" % (n, sg.mat_name(c), have.get(c, 0)) for c, n in mats.items()))
        if extra:
            f = self.m.fish
            bits = []
            if extra.get("coins"):
                bits.append("%s Fish coins (you have %s)" % (format(extra["coins"], ","), format(f.coins, ",")))
            for fid, n in extra.get("fish", {}).items():
                bits.append("%d x %s (you have %d)" % (n, sfi.BY_ID[fid][1], f.bag.get(fid, [0, 0])[0]))
            out.append("Also needs: " + ", ".join(bits) + ("" if self.m.fish_open() else "  \u2014 open Fishing in the prestige web first"))
        return "\n".join(out)

    def refresh_cells(self, force=False):
        cv = self.grid_cv
        m = self.m
        gates = self._gates_now()
        if gates != getattr(self, "_laid_gates", gates):
            self._cols = None                                  # (a prestige node opened some more upgrades)
            self.layout_grid()
            return
        if self.filter != "all" and getattr(self, "_laid_owned", len(m.owned)) != len(m.owned):
            self._cols = None                                  # (something was bought or lost: the filter shows different upgrades now)
            self.layout_grid()
            return
        dint = int(round(m.discount() * 10000))
        if dint != self._disc_seen:
            self._disc_seen = dint
            force = True                                       # (a discount began or ended: every price changes)
        for uid, c in self.cells.items():
            st = self.cell_state(uid)
            has = self.m.has_mats("upgrade", uid) if c["mat"] else None
            if st == c["state"] and not force and has == c["has"]:
                continue
            c["state"] = st
            c["has"] = has
            if c["mat"]:
                cv.itemconfig(c["mat"], image=self.photo("crop_" + next(iter(self.m.mats_of("upgrade", uid))), 1, "color" if has else "gray"), state="hidden" if st == "locked" else "normal")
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
                cv.itemconfig(c["price"], text=su.short_number(max(1, u["cost"] * (10000 - dint) // 10000)),
                              fill=("#c9ffc9" if dint else "#ffe9a8") if st == "ready" else ("#7fbf8f" if dint else "#6a6f7e"), font=(FONT, 8, "bold"))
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

    def _grid_wheel(self, e):
        from toolbox_app import scroll
        d = scroll.wheel_delta(e)
        if d:
            self._hide_tip()
            self._grid_scroll_px(-d / 120.0 * scroll.WHEEL_PX)
        return "break"

    def _pg_wheel(self, e):
        from toolbox_app import scroll
        d = scroll.wheel_delta(e)
        if d:
            scroll.canvas_scroll_px(self.pg_cv, -d / 120.0 * scroll.WHEEL_PX)
        return "break"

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
        price = m.price(uid)
        lines = [u["desc"], "Price: %s credits" % format(price, ",") + ("  (usually %s)" % su.short_number(u["cost"]) if price != u["cost"] else "")]
        need = self.mat_line("upgrade", uid)
        if need:
            lines.append(need)
        if st == "owned":
            lines.append("Bought.")
        elif st == "ready":
            lines.append("You can buy this now: click it.")
        elif price > m.credits:
            lines.append("%s more credits needed." % su.short_number(price - m.credits))
        else:
            lines.append("Grow the materials in the garden first.")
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
        y_off = cv.bbox(items[0])[3] + 3 if cv.bbox(items[0]) else 18
        for ln in lines:                                        # (every line starts under the real bottom of the one before: long numbers and long names wrap)
            it = cv.create_text(0, y_off, anchor="nw", text=ln, fill="#dfe3f0", font=(FONT, 9), tags="tip", width=260)
            items.append(it)
            bb = cv.bbox(it)
            y_off = (bb[3] if bb else y_off + 15) + 3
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
        if self.app.orb_try(self.grid_cv, e):
            return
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
        radius = max(math.hypot(n["x"], n["y"]) for n in su.NODES.values()) + 46
        self.stretch = max(1.0, min(1.8, w / float(h) * 0.8))              # a wide window spreads the web sideways
        self.zoom = self.zoom_t = min(w / self.stretch, h) / (2.0 * radius)
        self.base_zoom = self.zoom
        self.pan = [0.0, 0.0]
        self._anchor = None

    def _zoom_by(self, f):
        """The wheel: the zoom eases towards its new value (see web_smooth) and the point under the pointer stays where it is."""
        base = getattr(self, "base_zoom", 1.0)
        self.zoom_t = max(base * 0.8, min(base * 3.0, self.zoom_t * f))
        cv = self.web_cv
        try:
            px, py = cv.winfo_pointerx() - cv.winfo_rootx(), cv.winfo_pointery() - cv.winfo_rooty()
        except tk.TclError:
            px, py = cv.winfo_width() / 2.0, cv.winfo_height() / 2.0
        st = getattr(self, "stretch", 1.0)
        wx = (px - cv.winfo_width() / 2.0 - self.pan[0]) / (self.zoom * st)
        wy = (py - cv.winfo_height() / 2.0 - self.pan[1]) / self.zoom
        self._anchor = (px, py, wx, wy)

    def web_smooth(self, dt):
        """Zoom and pan glide instead of jumping."""
        if abs(self.zoom_t - self.zoom) > 1e-4 * max(1.0, self.zoom_t):
            self.zoom += (self.zoom_t - self.zoom) * min(1.0, dt * 11.0)
        else:
            self.zoom = self.zoom_t
        if self._anchor and not (self._drag and self._drag["moved"]):
            px, py, wx, wy = self._anchor
            cv = self.web_cv
            st = getattr(self, "stretch", 1.0)
            self.pan = [px - cv.winfo_width() / 2.0 - wx * self.zoom * st, py - cv.winfo_height() / 2.0 - wy * self.zoom]
            if self.zoom == self.zoom_t:
                self._anchor = None

    def world_to_screen(self, x, y):
        cv = self.web_cv
        return (cv.winfo_width() / 2.0 + self.pan[0] + x * self.zoom * getattr(self, "stretch", 1.0),
                cv.winfo_height() / 2.0 + self.pan[1] + y * self.zoom)

    def node_at(self, sx, sy):
        rad = max(13.0, 16.0 * self.zoom)
        best, bd = None, rad * rad
        void = self.void_core()
        for nid, n in su.NODES.items():
            if (nid == su.CENTER and void) or (nid == su.TRANSCEND_NODE and not void):                # the Threshold takes the place of the core once the web is complete
                continue
            x, y = self.world_to_screen(n["x"], n["y"])
            d = (x - sx) ** 2 + (y - sy) ** 2
            if d <= bd:
                best, bd = nid, d
        return best

    def void_core(self):
        """The web is complete (or The Threshold is owned): the core is a void with The Threshold in it."""
        return su.TRANSCEND_NODE in self.m.nodes or su.void_open(self.m.nodes)

    def node_state(self, nid):
        m = self.m
        if nid == su.CENTER or nid in m.nodes:
            return "owned"
        if not su.can_reach(m.nodes, nid):
            return "far"
        return "ready" if m.tokens >= su.NODES[nid]["cost"] and m.has_mats("node", nid) and m.fish.coins >= m.node_coins(nid) else "reach"

    def _draw_void(self, cv, x, y, r, now, st, lod, lift):
        """The core when the web is complete: a black void that pulls purple and white specks in (they spiral to the middle and start again)."""
        glow = 0.5 + 0.5 * math.sin(now * 2.2)
        for k in range(3):
            rr = r * (2.3 - 0.5 * k) + 4 * glow
            cv.create_oval(x - rr, y - rr, x + rr, y + rr, fill=mix(BG, "#6a3cc8", 0.10 + 0.06 * k), outline="", stipple="gray25")
        edge = "#d8c4ff" if st == "ready" else ("#b48cff" if st == "owned" else "#5a4a80")
        cv.create_oval(x - r * (1 + 0.15 * lift), y - r * (1 + 0.15 * lift), x + r * (1 + 0.15 * lift), y + r * (1 + 0.15 * lift), fill="#020106", outline=edge, width=3 if st == "ready" else 2)
        if st == "ready":
            hr = 4 + 6 * glow
            cv.create_oval(x - r - hr, y - r - hr, x + r + hr, y + r + hr, outline=mix("#b48cff", "#ffffff", 0.4), width=2)
        n = 14 if lod else 34
        for i in range(n):
            ph = (now * (0.22 + 0.05 * (i % 5)) + i * 0.6180339) % 1.0            # 0 = far out, 1 = in the middle
            ang = i * 2.399963 + ph * 5.5 * (1 if i % 2 else -1) + now * 0.3
            rad = r * 2.4 * (1.0 - ph) ** 1.4 + 2
            px, py = x + math.cos(ang) * rad, y + math.sin(ang) * rad * 0.9
            sz = max(1.0, (3.0 - 2.0 * ph) * (0.6 + 0.4 * max(0.5, 1.0)))
            col = mix("#b48cff" if i % 3 else "#ffffff", "#020106", ph ** 2)
            cv.create_rectangle(px - sz, py - sz, px + sz, py + sz, fill=col, outline="")
        if not lod:
            cv.create_text(x, y + r + 16, text="THE THRESHOLD" if st != "owned" else "OPEN", fill="#d8c4ff" if st != "far" else "#5a4a80", font=(FONT, max(7, int(8 * self.zoom + 3)), "bold"))
            if st in ("ready", "reach"):
                cv.create_text(x, y + r + 30, text=str(su.NODES[su.TRANSCEND_NODE]["cost"]), fill="#ffe9a8" if st == "ready" else "#8a80a8", font=(FONT, max(7, int(8 * self.zoom + 2)), "bold"))

    def _web_motion(self, e):
        if self._drag and self._drag["moved"]:
            return
        self._hover_node = self.node_at(e.x, e.y)
        self.web_cv.config(cursor="hand2" if self._hover_node and self.node_state(self._hover_node) == "ready" else "")

    def _web_press(self, e):
        self.web_cv.focus_set()
        if self.app.orb_try(self.web_cv, e):
            self._drag = None
            return
        self._anchor = None
        self._drag = {"x": e.x, "y": e.y, "pan": list(self.pan), "moved": False, "node": self.node_at(e.x, e.y)}

    def _web_drag(self, e):
        d = self._drag
        if not d:
            return
        if abs(e.x - d["x"]) + abs(e.y - d["y"]) > 5:
            d["moved"] = True
        if d["moved"]:
            self._anchor = None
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
        owned = set(m.nodes) | {su.CENTER}
        for nid in owned:                                                      # a soft glow round every node you own
            if nid == su.CENTER and self.void_core():
                continue
            n = su.NODES[nid]
            gx, gy = P(n["x"], n["y"])
            gr = (26 if nid != su.CENTER else 60) * z
            cv.create_oval(gx - gr, gy - gr, gx + gr, gy + gr, fill=mix(BG, n["color"], 0.16), outline="", stipple="gray25")
        # the threads between the nodes
        edges = su.node_edges()
        void = self.void_core()
        for i, (a, b) in enumerate(edges):
            if su.TRANSCEND_NODE in (a, b):                                       # (it sits in the core: no thread)
                continue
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
        lod = z < 0.66                                                         # far out: plain dots (the icons would overlap), zoom in for the icons
        hk = 1.0
        if lod:
            rad = max(5.0, 11.0 * z + 1.0)
            hk = 0.5
        self._node_boxes = {}
        dt = min(0.1, max(0.001, now - getattr(self, "_hov_t", now)))
        self._hov_t = now
        for nid in su.NODES:                                                   # the node under the pointer lifts, and sinks back when it leaves
            k0 = self._hov.get(nid, 0.0)
            want = 1.0 if nid == self._hover_node else 0.0
            if k0 or want:
                self._hov[nid] = k0 + (want - k0) * min(1.0, dt * 12.0)
                if abs(self._hov[nid]) < 0.01 and not want:
                    self._hov.pop(nid, None)
        for nid, n in su.NODES.items():
            x, y = P(n["x"], n["y"])
            if x < -40 or y < -40 or x > w + 40 or y > h + 40:
                continue
            if (nid == su.CENTER and void) or (nid == su.TRANSCEND_NODE and not void):
                continue
            if nid == su.TRANSCEND_NODE:
                vr = max(8.0, 0.3 * su.FIRST * z)                                # (the particles reach 2.4 x this: never to the first nodes, 84 away)
                self._draw_void(cv, x, y, vr, now, self.node_state(nid), lod, self._hov.get(nid, 0.0))
                self._node_boxes[nid] = (x, y, vr)
                continue
            st = self.node_state(nid)
            col = n["color"]
            lift = self._hov.get(nid, 0.0)
            r = rad * (1.5 if nid == su.CENTER else (1.35 if nid == su.TRANSCEND_NODE else 1.0)) * (1 + 0.3 * lift)
            pulse = 0.5 + 0.5 * math.sin(now * 3.0 + n["ring"] * 0.6 + max(n["branch"], 0))
            if nid == su.TRANSCEND_NODE and st != "far":                       # rays out of the last node
                for q in range(12):
                    a = q * math.pi / 6 + now * 0.5
                    cv.create_line(x + math.cos(a) * (r + 6), y + math.sin(a) * (r + 6), x + math.cos(a) * (r + 16 + 10 * pulse), y + math.sin(a) * (r + 16 + 10 * pulse),
                                   fill=mix(BG, "#ffffff", 0.35 + 0.4 * pulse), width=2)
            if st == "owned":
                hr = (5 + 3 * pulse) * hk
                cv.create_oval(x - r - hr, y - r - hr, x + r + hr, y + r + hr, outline=mix(BG, col, 0.35 + 0.3 * pulse), width=2)
                fill, edge = mix("#10131c", col, 0.30), col
            elif st == "ready":
                hr = (4 + 5 * pulse) * hk
                cv.create_oval(x - r - hr, y - r - hr, x + r + hr, y + r + hr, outline=mix(col, "#ffffff", 0.4), width=2)
                fill, edge = mix("#10131c", col, 0.55 + 0.25 * pulse), mix(col, "#ffffff", 0.5)
            elif st == "reach":
                fill, edge = "#171a24", mix("#2a2e3c", col, 0.35)
            else:
                fill, edge = "#0b0c11", "#1b1e29"
            cv.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=edge, width=2)
            key = "core" if nid == su.CENTER else ("n_transcend" if nid == su.TRANSCEND_NODE else icons.BRANCH_ICONS[n["branch"]])
            if lod:
                if st in ("owned", "ready"):
                    cv.create_oval(x - r * .5, y - r * .5, x + r * .5, y + r * .5, fill=col if st == "owned" else mix(col, "#ffffff", 0.5), outline="")
            else:
                ph = self.photo(key, scale + (1 if lift > 0.6 and scale < 3 else 0), "color" if st in ("owned", "ready") else ("gray" if st == "reach" else "locked"))
                cv.create_image(x, y, image=ph)
            if st in ("ready", "reach") and not lod:
                cv.create_text(x, y + r + 8, text=str(n["cost"]), fill="#ffe9a8" if st == "ready" else "#6a6f7e", font=(FONT, max(7, int(8 * z + 2)), "bold"))
            if st in ("ready", "reach", "far") and not lod and self.m.mats_of("node", nid):
                cv.create_image(x + r * .8, y - r * .8, image=self.photo("crop_" + next(iter(self.m.mats_of("node", nid))), 1, "color" if self.m.has_mats("node", nid) else "gray"))
            if self.node_state(nid) == "owned" and n["ring"] == su.RINGS and not lod:
                cv.create_text(x, y - r - 7, text="\u2605", fill=col, font=(FONT, 9))
            if n["ring"] == su.RINGS and z > 0.28:                              # the name of the arm, next to its last node
                ox_, oy_ = n["x"], n["y"]
                ln = max(1.0, math.hypot(ox_, oy_))
                cv.create_text(x + ox_ / ln * (r + 30) * min(1.8, getattr(self, "stretch", 1.0)), y + oy_ / ln * (r + 14), text=su.BRANCHES[n["branch"]][0].upper(),
                               fill=mix(BG, col, 0.75 if st != "far" else 0.4), font=(FONT, max(7, int(8 * z + 3)), "bold"))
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
        self.app.draw_orb(cv)
        # the tooltip of the node under the pointer
        hn = self._hover_node
        if hn and hn in self._node_boxes and not (self._drag and self._drag["moved"]):
            x, y, r = self._node_boxes[hn]
            n = su.NODES[hn]
            st = self.node_state(hn)
            lines = [n["desc"]]
            if hn != su.CENTER:
                lines.append("Price: %d Clover token%s   (%s)" % (n["cost"], "" if n["cost"] == 1 else "s", su.BRANCHES[n["branch"]][0] if n["branch"] >= 0 else "the last node"))
                need = self.mat_line("node", hn)
                if need:
                    lines.append(need)
                if n.get("coins") and hn not in m.nodes:
                    lines.append("Also costs %s Fish coins (you have %s)." % (format(n["coins"], ","), format(m.fish.coins, ",")))
                lines.append({"owned": "Bought.", "ready": "You can buy this now: click it.",
                              "reach": ("%d more tokens needed." % (n["cost"] - m.tokens)) if m.tokens < n["cost"] else
                              ("Grow the materials in the garden first." if not m.has_mats("node", hn) else "You need more Fish coins: go fishing."),
                              "far": "Buy a node next to it first."}[st])
            self._draw_tip(cv, x + r, y, n["name"], lines, n["color"] if st != "far" else "#8a8fa0")

    # ================================================================ the Transcend and Skins pages
    def _pg_motion(self, e):
        x, y = self.pg_cv.canvasx(e.x), self.pg_cv.canvasy(e.y)
        self.pg_hover = None
        for x0, y0, x1, y1, kind, arg in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                self.pg_hover = (kind, arg)
                break
        self.pg_cv.config(cursor="hand2" if self.pg_hover else "")

    def _pg_click(self, e):
        self.pg_cv.focus_set()
        if self.app.orb_try(self.pg_cv, e):
            return
        self._pg_motion(e)
        if not self.pg_hover:
            return
        kind, arg = self.pg_hover
        app, m = self.app, self.m
        if kind == "giga":
            if app.buy_giga(arg):
                x0, y0, x1, y1 = next(h for h in self.hits if h[4] == "giga" and h[5] == arg)[:4]
                self.burst(self.pg_cv, (x0 + x1) / 2.0, (y0 + y1) / 2.0, "#b9b9ff", n=22)
        elif kind == "transcend":
            self.transcend_clicked()
        elif kind == "finale":
            app.play_finale(replay=True)
        elif kind == "skin":
            app.set_skin(arg)
        elif kind == "fx":
            app.toggle_effect(arg)
        elif kind == "web":
            self.show("web")
        self.refresh()

    def transcend_clicked(self):
        m = self.m
        gain = m.aether_gain()
        if not m.can_transcend():
            return False
        if not messagebox.askyesno("Transcend", "Transcend now for %d Aether?\n\nEverything is reset: credits, upgrades, the prestige web, your Clover tokens and your "
                                   "ascensions. Aether, the Aether upgrades, skins, effects and unlocks stay." % gain, parent=self):
            return False
        self.fx.append({"k": "transcend", "cv": self.pg_cv, "t0": self.now(), "life": 2.8, "col": "#ffffff", "done": False})
        self.start()
        return True

    def _wrap_height(self, text, width, size):
        return (1 + int(len(text) * size * 0.56 / max(40, width))) * (size + 4)

    def sky_speed(self, now):
        """How fast the clouds rush past: slowly, and very fast while you transcend."""
        for f in self.fx:
            if f["k"] == "transcend":
                t = max(0.0, min(1.0, (now - f["t0"]) / f["life"]))
                return 1.0 + 14.0 * math.sin(math.pi * t)
        return 1.0

    def draw_sky(self, cv, now):
        """The Transcend page: you rise through the clouds. The higher you got (Transcends 0 to 10), the darker the sky and the more stars."""
        vx, vy = cv.canvasx(0), cv.canvasy(0)
        ww, hh = max(100, cv.winfo_width()), max(100, cv.winfo_height())
        dt = min(0.1, max(0.0, now - getattr(self, "_sky_last", now)))
        self._sky_last = now
        spd = self.sky_speed(now)
        self.sky_t = getattr(self, "sky_t", 0.0) + dt * spd
        t = self.sky_t
        alt = min(1.0, self.m.transcends / float(meta.FINALE_AT))
        top = mix("#1c3a8a", "#05030f", alt)
        mid = mix("#4a74c8", "#22126a", alt)
        low = mix("#9ac0f0", "#4a3a9a", alt * .8)
        n = 28
        for i in range(n):
            f = i / float(n - 1)
            col = mix(top, mid, f * 2) if f < .5 else mix(mid, low, (f - .5) * 2)
            cv.create_rectangle(vx, vy + hh * i / n, vx + ww, vy + hh * (i + 1) / n + 1, fill=col, outline="")
        rnd = random.Random(7)
        for i in range(int(40 + 90 * alt)):                                      # the stars (more of them higher up)
            sx, sy = rnd.random() * ww, rnd.random() * hh * (0.75 if alt < .5 else .95)
            tw = 0.5 + 0.5 * math.sin(now * 2 + i)
            if rnd.random() < 0.25 + alt * .6:
                r = 0.8 + tw * (1.0 + alt)
                cv.create_oval(vx + sx - r, vy + sy - r, vx + sx + r, vy + sy + r, fill=mix(mid, "#ffffff", 0.4 + 0.6 * tw), outline="")
        for j in range(5):                                                       # soft rays of light from above
            x0 = ww * (0.1 + 0.2 * j) + math.sin(now * .3 + j) * 30
            cv.create_polygon(vx + x0 - 10, vy, vx + x0 + 20, vy, vx + x0 + 160, vy + hh, vx + x0 - 120, vy + hh, fill=mix(mid, "#ffffff", .5), outline="", stipple="gray12")
        for layer, (cnt, speed, size, lite) in enumerate(((9, 26, 1.0, .55), (7, 56, 1.5, .75), (5, 110, 2.2, .95))):    # three layers of clouds, the near ones faster
            rl = random.Random(100 + layer)
            for c in range(cnt):
                cx = (rl.random() * (ww + 240) - 120)
                base = rl.random() * (hh + 260)
                y = (base + t * speed) % (hh + 260) - 130
                sw = 1.0 + 0.04 * math.sin(now * .6 + c)
                col = mix(mix(mid, "#dfe8ff", lite), "#2a2f60", alt * .65)
                shade = mix(col, "#202a60", .35)
                sx = vx + cx
                for k, (dx, dy, rr) in enumerate(((0, 0, 46), (-44, 10, 34), (42, 12, 36), (-84, 22, 24), (82, 24, 26), (6, -22, 34), (-30, -10, 30))):
                    rr *= size
                    cv.create_oval(sx + dx * size * sw - rr, vy + y + dy * size - rr * .62 + 10, sx + dx * size * sw + rr, vy + y + dy * size + rr * .62 + 10, fill=shade, outline="")
                for k, (dx, dy, rr) in enumerate(((0, 0, 46), (-44, 10, 34), (42, 12, 36), (-84, 22, 24), (82, 24, 26), (6, -22, 34), (-30, -10, 30))):
                    rr *= size
                    cv.create_oval(sx + dx * size * sw - rr, vy + y + dy * size - rr * .62, sx + dx * size * sw + rr, vy + y + dy * size + rr * .62, fill=col, outline="")
        for i in range(18):                                                      # sparks of Aether rising
            px = vx + ((i * 97.3) % ww)
            py = vy + hh - ((t * (40 + (i % 5) * 18) + i * 53) % (hh + 20))
            cv.create_oval(px - 1.5, py - 1.5, px + 1.5, py + 1.5, fill=mix("#b9b9ff", "#ffffff", (i % 3) / 2.0), outline="")

    def draw_page(self, now):
        cv = self.pg_cv
        cv.delete("all")
        self.hits = []
        w = max(300, cv.winfo_width())
        if self.tab == "tr":
            self.draw_sky(cv, now)
        h = self.draw_transcend(cv, w, now) if self.tab == "tr" else self.draw_skins(cv, w, now)
        cv.configure(scrollregion=(0, 0, w, max(h + 12, cv.winfo_height())))
        # the transcension: white rings, then a flash, and in the middle of the flash the reset
        for f in list(self.fx):
            if f["k"] != "transcend":
                continue
            t = (now - f["t0"]) / f["life"]
            vx, vy = cv.canvasx(0), cv.canvasy(0)
            ww, hh = cv.winfo_width(), cv.winfo_height()
            cx, cy = vx + ww / 2.0, vy + hh / 2.0
            for i in range(7):
                tt = t * 1.7 - i * 0.12
                if 0 < tt < 1:
                    r = tt * max(ww, hh) * 0.9
                    cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=mix("#b9b9ff" if i % 2 else "#ffffff", BG, tt), width=5)
            a = 1 - abs(t - 0.5) / 0.4 if 0.1 < t < 0.9 else 0
            if a > 0:
                cv.create_rectangle(vx, vy, vx + ww, vy + hh, fill=mix(BG, "#ffffff", min(1.0, a)), outline="", stipple="" if a > 0.7 else "gray50")
            if t >= 0.5 and not f["done"]:
                f["done"] = True
                self.app.do_transcend()
                self.refresh_cells(force=True)
                self.refresh()
            if t >= 1:
                self.fx.remove(f)
        self.app.draw_orb(cv)

    def draw_transcend(self, cv, w, now):
        m = self.m
        pad = 18
        y = 14
        cv.create_rectangle(pad - 10, 6, w - pad - 240, 154, fill="#07091a", outline="#2a2e5a")       # (the writing stays easy to read over the clouds)
        cv.create_text(pad, y, anchor="nw", text="TRANSCEND", fill="#d8d8ff", font=(FONT, 20, "bold"))
        y += 36
        if not (m.pbonus()["transcend"] or m.transcends or m.aether):
            cv.create_image(w / 2, y + 60, image=self.photo("n_transcend", 6, "locked"))
            cv.create_text(w / 2, y + 150, text="This is locked.", fill="#d8dcec", font=(FONT, 13, "bold"))
            cv.create_text(w / 2, y + 178, width=min(560, w - 40), justify="center", fill=DIM, font=(FONT, 10),
                           text="Own every node of the prestige web and the core turns into a void: The Threshold (%d Clover tokens) is what is left to buy there. It opens Transcend: a reset of everything, "
                                "prestige included, for Aether, which buys 10 Aether upgrades that stay for ever." % su.TRANSCEND_COST)
            self.hits.append((w / 2 - 100, y + 215, w / 2 + 100, y + 247, "web", None))
            self._button(cv, w / 2 - 100, y + 215, w / 2 + 100, y + 247, "Open the prestige web", True, False)
            return y + 270
        gain = m.aether_gain()
        can = m.can_transcend()
        info = ("Transcending now gives %d Aether (half the square root of the Clover tokens you earned this cycle: you have %d; 100 give 5, 400 give 10)." % (gain, m.claimed)) \
            if can else ("You need more Clover tokens this cycle to earn Aether (%d now; 4 give your first Aether)." % m.claimed
                         if m.pbonus()["transcend"] else "Own every node of the prestige web again and buy The Threshold in the void of the core to transcend again (it was reset).")
        cv.create_text(pad, y, anchor="nw", width=w - 2 * pad - 250, fill="#d8dcec", font=(FONT, 10), text=info)
        cv.create_text(pad, y + 44, anchor="nw", width=w - 2 * pad - 250, fill=DIM, font=(FONT, 9),
                       text="It resets: credits, upgrades, the prestige web, Clover tokens and ascensions.  It keeps: Aether, the Aether upgrades, skins, effects, unlocks and achievements.")
        bx0, by0, bx1, by1 = w - pad - 230, y - 2, w - pad, y + 52
        self.hits.append((bx0, by0, bx1, by1, "transcend", None)) if can else None
        k = 0.5 + 0.5 * math.sin(now * 4)
        self._button(cv, bx0, by0, bx1, by1, "TRANSCEND  (+%d Aether)" % gain if can else "TRANSCEND", can, False, glow=k if can else 0.0)
        y += 74
        # ten pips: how many Transcends, and the finale at the end
        for i in range(meta.FINALE_AT):
            x = pad + i * 30
            on = i < m.transcends
            cv.create_oval(x, y, x + 22, y + 22, fill=mix("#10131c", "#ffffff", 0.9) if on else "#10131c", outline="#b9b9ff" if on else "#2a2e3c", width=2)
            cv.create_text(x + 11, y + 11, text=str(i + 1), fill="#10131c" if on else "#4a4f5e", font=(FONT, 8, "bold"))
        cv.create_text(pad + 10 * 30 + 6, y + 11, anchor="w", fill=DIM, font=(FONT, 9),
                       text="%d of %d  (the %dth Transcend ends with something special)" % (m.transcends, meta.FINALE_AT, meta.FINALE_AT))
        if m.finale_seen:
            self.hits.append((w - pad - 190, y - 2, w - pad, y + 24, "finale", None))
            self._button(cv, w - pad - 190, y - 2, w - pad, y + 24, "Watch the finale again", True, False)
        y += 40
        cv.create_rectangle(pad - 10, y - 6, pad + 330, y + 18, fill="#07091a", outline="")
        cv.create_text(pad, y, anchor="nw", text="AETHER UPGRADES   (%d Aether to spend)" % m.aether, fill="#d8d8ff", font=(FONT, 12, "bold"))
        y += 28
        cols = 5 if w > 760 else (3 if w > 480 else 2)
        gap = 24
        cw = (w - 2 * pad - gap * (cols - 1)) / float(cols)
        ch = 178
        for i, (gid, name, icon, cost, text, _fx) in enumerate(meta.GIGA):
            r, c = divmod(i, cols)
            x0, y0 = pad + c * (cw + gap), y + r * (ch + gap)
            x1, y1 = x0 + cw, y0 + ch
            owned = gid in m.giga
            ready = (not owned) and m.aether >= cost and m.has_mats("giga", gid)
            hov = self.pg_hover == ("giga", gid)
            k = 0.5 + 0.5 * math.sin(now * 4 + i)
            col = meta_color(i)
            fill = mix("#10131c", col, 0.3) if owned else (mix("#2a2a44", col, 0.35 + 0.25 * k) if ready else "#0e1018")
            edge = col if owned else (mix(col, "#ffffff", 0.4 + 0.4 * k) if ready else "#23263a")
            if ready:
                cv.create_rectangle(x0 - 3, y0 - 3, x1 + 3, y1 + 3, outline=mix("#4a4a7a", "#ffffff", k), width=2)
            cv.create_rectangle(x0, y0 - (3 if hov and (ready or owned) else 0), x1, y1, fill=fill, outline=edge, width=2)
            cv.create_image((x0 + x1) / 2, y0 + 40, image=self.photo(icon, 4, "color" if (owned or ready) else "gray"))
            cv.create_text((x0 + x1) / 2, y0 + 82, text=name, fill="#ffffff" if (owned or ready) else "#6a6f7e", font=(FONT, 10, "bold"))
            cv.create_text((x0 + x1) / 2, y0 + 100, anchor="n", width=cw - 14, text=text, justify="center", fill="#cfd5e6" if (owned or ready) else "#555a6a", font=(FONT, 8))
            mats = m.mats_of("giga", gid)
            if mats and not owned:
                cv.create_text((x0 + x1) / 2, y1 - 32, text=", ".join("%d %s" % (n_, sg.mat_name(c_)) for c_, n_ in mats.items()), width=cw - 10,
                               fill="#9aff9a" if m.has_mats("giga", gid) else "#ff9a8a", font=(FONT, 8, "bold"))
            cv.create_text((x0 + x1) / 2, y1 - 14, text="\u2713 yours" if owned else "%d Aether" % cost, fill=col if owned else ("#ffe9a8" if ready else "#6a6f7e"),
                           font=(FONT, 10, "bold"))
            if not owned:
                self.hits.append((x0, y0, x1, y1, "giga", gid))
        rows = (len(meta.GIGA) + cols - 1) // cols
        return y + rows * (ch + gap) + 10

    def _button(self, cv, x0, y0, x1, y1, text, enabled, hover, glow=0.0):
        fill = mix("#2a2a5a", "#5a5aa8", glow) if enabled else "#16161c"
        edge = mix("#8a8aff", "#ffffff", glow) if enabled else "#2a2a32"
        cv.create_rectangle(x0, y0, x1, y1, fill=fill, outline=edge, width=2)
        cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, fill="#ffffff" if enabled else "#5a5f70", font=(FONT, 10, "bold"))

    def draw_skins(self, cv, w, now):
        m = self.m
        pad = 18
        y = 14
        cv.create_text(pad, y, anchor="nw", text="SKINS", fill="#ffe48a", font=(FONT, 16, "bold"))
        y += 30
        cols = 4 if w > 820 else (3 if w > 600 else 2)
        gap = 12
        cw = (w - 2 * pad - gap * (cols - 1)) / float(cols)
        ch = 150
        f = m.facts()
        for i, sk in enumerate(meta.SKINS):
            r, c = divmod(i, cols)
            x0, y0 = pad + c * (cw + gap), y + r * (ch + gap)
            x1, y1 = x0 + cw, y0 + ch
            have = sk[0] in m.skins
            cur = m.skin == sk[0]
            hov = self.pg_hover == ("skin", sk[0])
            cv.create_rectangle(x0, y0, x1, y1, fill="#0e1018", outline=GOLD_L if cur else ("#8a7a3a" if hov and have else "#23263a"), width=3 if cur else 2)
            self._skin_preview(cv, sk, x0 + 6, y0 + 6, x1 - 6, y0 + 86, now, have)
            cv.create_text(x0 + 8, y0 + 92, anchor="nw", text=sk[1], fill="#ffffff" if have else "#6a6f7e", font=(FONT, 10, "bold"))
            status = "In use" if cur else ("Click to use it" if have else "Locked: " + sk[2])
            cv.create_text(x0 + 8, y0 + 110, anchor="nw", width=cw - 14, text=status, fill=GOLD_L if cur else (DIM if have else "#5a5f70"), font=(FONT, 8))
            if have and not cur:
                self.hits.append((x0, y0, x1, y1, "skin", sk[0]))
        y += ((len(meta.SKINS) + cols - 1) // cols) * (ch + gap) + 8
        cv.create_text(pad, y, anchor="nw", text="EFFECTS", fill="#c58bff", font=(FONT, 14, "bold"))
        cv.create_text(pad + 110, y + 4, anchor="nw", text="Some upgrades unlock a special effect for the machine. Click to switch it on or off.", fill=DIM, font=(FONT, 9))
        y += 28
        half = max(1, (w - 2 * pad) // 2)
        for i, (eid, name, uid, text) in enumerate(meta.EFFECTS):
            have = eid in m.effects
            on = eid in m.effects_on
            x0 = pad + (i % 2) * half
            y0 = y + (i // 2) * 34
            cv.create_rectangle(x0, y0, x0 + 18, y0 + 18, fill="#10131c", outline="#c58bff" if have else "#2a2e3c", width=2)
            if on:
                cv.create_line(x0 + 4, y0 + 10, x0 + 8, y0 + 14, x0 + 14, y0 + 4, fill="#7dff8a", width=3)
            cv.create_text(x0 + 26, y0 - 1, anchor="nw", text=name, fill="#ffffff" if have else "#6a6f7e", font=(FONT, 10, "bold"))
            cv.create_text(x0 + 26, y0 + 15, anchor="nw", width=half - 40, text=text if have else "Locked: buy %s." % su.UPGRADE[uid]["name"],
                           fill=DIM if have else "#5a5f70", font=(FONT, 8))
            if have:
                self.hits.append((x0, y0, x0 + half - 10, y0 + 32, "fx", eid))
        y += ((len(meta.EFFECTS) + 1) // 2) * 34 + 14
        cv.create_text(pad, y, anchor="nw", text="TOOLBOX REWARDS", fill="#ffd86b", font=(FONT, 14, "bold"))
        cv.create_text(pad + 260, y + 4, anchor="nw", text="Earned in the slot machine, used everywhere in the Toolbox (cursor trails, win effects, card looks, colours).", fill=DIM, font=(FONT, 9))
        y += 28
        for i, (uid, name, need, _check) in enumerate(meta.UNLOCKS):
            x0 = pad + (i % 2) * half
            y0 = y + (i // 2) * 22
            got = uid in m.unlocked
            cv.create_text(x0, y0, anchor="nw", text="\u2713" if got else "\u25cb", fill="#ffd86b" if got else "#3a3d4a", font=(FONT, 10, "bold"))
            cv.create_text(x0 + 20, y0, anchor="nw", width=half - 30, text=name if got else "%s  \u2014  %s" % (name, need), fill="#e8ecf8" if got else "#6a6f7e", font=(FONT, 9))
        y += ((len(meta.UNLOCKS) + 1) // 2) * 22 + 8
        return y

    def _skin_preview(self, cv, sk, x0, y0, x1, y1, now, have):
        """A little picture of the room: the wall, the cabinet with its sign, and a bit of what makes the skin special."""
        sid = sk[0]
        wt, wb = ("#06130c", "#020503") if sid == "classic" else (sk[3], sk[4])
        if not have:
            wt, wb = "#14151c", "#0a0a0e"
        n = 6
        for i in range(n):
            cv.create_rectangle(x0, y0 + (y1 - y0) * i / n, x1, y0 + (y1 - y0) * (i + 1) / n + 1, fill=mix(wt, wb, i / (n - 1.0)), outline="")
        cx = (x0 + x1) / 2
        top, bot = ("#8c1424", "#4a0a14") if sid == "classic" else (sk[6], sk[7])
        trim = "#e8b93a" if sid == "classic" else sk[9]
        if not have:
            top, bot, trim = "#22232c", "#15161c", "#33343e"
        bw = (x1 - x0) * 0.34
        cv.create_rectangle(cx - bw, y0 + 8, cx + bw, y1, fill=top, outline=trim, width=2)
        cv.create_rectangle(cx - bw + 6, y0 + 12, cx + bw - 6, y0 + 26, fill=mix(bot, "#000000", .5), outline=trim)
        label = "???" if not have else (sk[10] or "LUCKY CLOVER")
        cv.create_text(cx, y0 + 19, text=label[:14], fill=(sk[11] or "#7dff8a") if have else "#3a3d4a", font=(FONT, 6, "bold"))
        cv.create_rectangle(cx - bw + 10, y0 + 32, cx + bw - 10, y0 + 62, fill="#f1e9d4" if have else "#2a2b34", outline=trim)
        if not have:
            return
        if sid == "christmas":
            for i in range(14):
                fx_ = x0 + (i * 37 + now * 14 * (1 + i % 3)) % (x1 - x0)
                fy_ = y0 + (i * 23 + now * 20) % (y1 - y0)
                cv.create_oval(fx_, fy_, fx_ + 2.5, fy_ + 2.5, fill="#ffffff", outline="")
            cv.create_polygon(x0 + 14, y1, x0 + 28, y0 + 30, x0 + 42, y1, fill="#1a8a46", outline="")
            cv.create_polygon(x1 - 14, y1, x1 - 28, y0 + 38, x1 - 42, y1, fill="#15703a", outline="")
            for i in range(5):
                cv.create_oval(cx - bw + 8 + i * 12, y0 + 5, cx - bw + 13 + i * 12, y0 + 10, fill=("#ff4d4d", "#4dff7a", "#ffd84a", "#4da6ff")[i % 4], outline="")
        elif sid in ("cosmic", "singularity"):
            for i in range(18):
                sx = x0 + (i * 41) % (x1 - x0)
                sy = y0 + (i * 29) % (y1 - y0)
                cv.create_rectangle(sx, sy, sx + 1.5, sy + 1.5, fill=mix("#3a3a6a", "#ffffff", 0.5 + 0.5 * math.sin(now * 2 + i)), outline="")
            if sid == "singularity":
                cv.create_oval(cx - 46, y1 - 18, cx + 46, y1 - 6, outline="#ffffff", width=2)
        elif sid == "neon":
            cv.create_rectangle(cx - bw - 3, y0 + 5, cx + bw + 3, y1, outline=mix("#ff2bd6", "#ffffff", 0.5 + 0.5 * math.sin(now * 3)), width=2)
        elif sid == "midas":
            for i in range(8):
                gx = x0 + (i * 53 + now * 10) % (x1 - x0)
                cv.create_oval(gx, y1 - 6 - (i % 3) * 4, gx + 5, y1 - 1 - (i % 3) * 4, fill="#ffd23a", outline="")
        elif sid == "royal":
            cv.create_polygon(x0, y0, x0 + 18, y0, x0 + 24, y1, x0, y1, fill="#8a1030", outline="")
            cv.create_polygon(x1, y0, x1 - 18, y0, x1 - 24, y1, x1, y1, fill="#8a1030", outline="")

    def frame_update(self):
        now = self.now()
        m = self.m
        dt = min(0.1, max(0.0, now - getattr(self, "_fu_t", now)))
        self._fu_t = now
        if self.tab == "up":
            self.refresh_cells()
            self.animate_cells(now)
            self.draw_fx_grid(now)
            self.app.draw_orb(self.grid_cv)
        elif self.tab == "web":
            self.web_smooth(dt)
            self.draw_web(now)
        elif self.tab == "garden":
            self.garden.frame_update(now, dt)
        elif self.tab == "fish":
            self.fishing.frame_update(now, dt)
        elif self.tab == "craft":
            self.crafting.frame_update(now, dt)
        elif self.tab == "shrine":
            self.shrine.frame_update(now, dt)
        elif self.tab == "arcade":
            self.arcade.frame_update(now, dt)
        elif self.tab == "house":
            self.house.frame_update(now, dt)
        elif self.tab == "stats":
            self.stats.frame_update(now, dt)
        else:
            self.draw_page(now)
        if int(now * 4) != getattr(self, "_rt", None):                  # the texts four times a second
            self._rt = int(now * 4)
            self.refresh()


def meta_color(i):
    """One colour per giga upgrade (the same as the colour of its medallion)."""
    light = icons.GIGA_COLORS[i % len(icons.GIGA_COLORS)][0]
    return "#%02x%02x%02x" % tuple(light)
