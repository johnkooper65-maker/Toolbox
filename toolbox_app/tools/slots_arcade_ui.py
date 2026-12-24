"""The Arcade page and the House page of the slot machine shop (36.3). One canvas each, redrawn every frame; the clickable boxes are in self.hits.

The Arcade: four little games (coin pusher, Plinko, Keno, Mines) that play by themselves; the page only shows them (and lets you play a round by hand);
the Chips go to the upgrades or are cashed in for credits. The House: buy Bricks with credits, Renovate for Alpha coins, spend them on the Alpha tree and cosmetics."""
import math
import random
import time

from toolbox_app import slots_arcade as sar
from toolbox_app import slots_house as sho
from toolbox_app import slots_upgrades as su

FONT = "Segoe UI"
BG, PANEL, TXT, DIM, GOLD = "#0d0f16", "#141824", "#e6e8f0", "#8a90a4", "#ffd86b"
GOOD, BAD = "#8dffa0", "#ff9a8a"


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class _Page:
    """The canvas, the clicking, the scrolling and the buttons that both pages share."""

    def __init__(self, shop, parent):
        import tkinter as tk
        self.shop = shop
        self.frame = tk.Frame(parent, bg=PANEL)
        self.frame._own_bg = True
        self.cv = tk.Canvas(self.frame, bg=BG, highlightthickness=0, takefocus=1)
        self.cv._own_bg = True
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<ButtonPress-1>", self.on_press)
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<Enter>", lambda e: self.cv.focus_set())
        self.cv.bind("<Leave>", lambda e: setattr(self, "hover", None))
        self.cv.bind("<MouseWheel>", lambda e: self.scroll_by(-60 if e.delta > 0 else 60))
        self.cv.bind("<Button-4>", lambda e: self.scroll_by(-60))
        self.cv.bind("<Button-5>", lambda e: self.scroll_by(60))
        self.cv.scroll_px = lambda px: self.scroll_by(px)
        self.hits = []
        self.hover = None
        self.scroll = 0.0
        self.max_scroll = 0.0
        self.msg, self.msg_until = "", 0.0

    @property
    def m(self):
        return self.shop.app.machine

    def say(self, text, secs=4.0):
        self.msg, self.msg_until = text, time.perf_counter() + secs

    def scroll_by(self, px):
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + px))

    def on_motion(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        self.hover = None
        for x0, y0, x1, y1, kind, arg in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                self.hover = (kind, arg)
                break
        self.cv.config(cursor="hand2" if self.hover else "")

    def on_press(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        if self.shop.app.orb_try(self.cv, e):
            return
        for x0, y0, x1, y1, kind, arg in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                self.act(kind, arg)
                return

    def button(self, cv, x0, y0, x1, y1, text, kind, arg, enabled=True, col="#2a3350", size=9):
        hov = enabled and self.hover == (kind, arg)
        cv.create_rectangle(x0, y0, x1, y1, fill=mix(col, "#ffffff", .15) if hov else (col if enabled else "#171a24"), outline="#4a5478" if enabled else "#242836")
        cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, fill="#ffffff" if enabled else "#5a6070", font=(FONT, size, "bold"))
        if enabled:
            self.hits.append((x0, y0, x1, y1, kind, arg))

    def card(self, cv, x0, y, cw, ch, title, level, top, text, price_text, kind, arg, enabled, col, maxed=False):
        """One upgrade card (click it to buy)."""
        hov = enabled and self.hover == (kind, arg)
        fill = "#1a2030" if enabled else "#12151e"
        if maxed:
            fill = "#14241a"
        cv.create_rectangle(x0, y, x0 + cw, y + ch, fill=mix(fill, "#ffffff", .06) if hov else fill, outline=col if enabled or maxed else "#242836", width=2 if hov else 1)
        cv.create_rectangle(x0, y, x0 + 5, y + ch, fill=col, outline="")
        cv.create_text(x0 + 14, y + 12, anchor="w", text=title, fill="#ffffff" if (enabled or maxed) else "#8a90a4", font=(FONT, 10, "bold"))
        cv.create_text(x0 + cw - 118, y + 12, anchor="e", text=("Lv %d/%d" % (level, top)) if top > 1 else ("Bought" if maxed else ""), fill=GOOD if maxed else DIM, font=(FONT, 8, "bold"))
        cv.create_text(x0 + 14, y + 29, anchor="nw", width=cw - 150, text=text, fill="#aab0c4", font=(FONT, 8))
        cv.create_text(x0 + cw - 10, y + ch - 14, anchor="e", text="MAX" if maxed else price_text, fill=GOOD if maxed else (GOLD if enabled else "#6a5a3a"), font=(FONT, 10, "bold"))
        if enabled and not maxed:
            self.hits.append((x0, y, x0 + cw, y + ch, kind, arg))

    def msg_bar(self, cv, w, y):
        if self.msg and time.perf_counter() < self.msg_until:
            cv.create_rectangle(14, y, w - 14, y + 24, fill="#1d2640", outline="#4a5478")
            cv.create_text(24, y + 12, anchor="w", text=self.msg, fill="#ffffff", font=(FONT, 9, "bold"))
            return 30
        return 0


# ====================================================================== the Arcade
class ArcadePage(_Page):
    PH = 206                                               # the height of a game panel

    def __init__(self, shop, parent):
        super().__init__(shop, parent)
        self.seen = {g: -1 for g in sar.GAMES}             # rounds played when the picture was started
        self.t0 = {g: 0.0 for g in sar.GAMES}
        self.rng = random.Random(7)
        self.paths = {}

    @property
    def a(self):
        return self.m.arcade

    # ---------------------------------------------------------------- clicking
    def act(self, kind, arg):
        m, app, a = self.m, self.shop.app, self.a
        if kind == "play":
            res = m.arcade_play(arg, time.perf_counter())
            if res is None:
                app.sfx("error")
                return
            app.arcade_result(res)
        elif kind == "cash":
            got = m.arcade_cash_in()
            if got:
                app.sfx("good")
                self.say("Cashed in: +%s credits" % su.short_number(got))
                app.arcade_changed()
            else:
                app.sfx("error")
                self.say("No Chips to cash in yet (or you have no income to turn them into).")
        elif kind == "up":
            c = a.buy(arg)
            if c:
                app.sfx("tick")
                app.arcade_changed()
            else:
                app.sfx("error")

    # ---------------------------------------------------------------- drawing the games
    def panel(self, cv, g, x0, y0, x1, y1, now):
        a = self.a
        col = sar.COLORS[g]
        cv.create_rectangle(x0, y0, x1, y1, fill="#10131c", outline=mix("#242836", col, .55), width=2)
        cv.create_text(x0 + 10, y0 + 12, anchor="w", text=sar.NAMES[g], fill=col, font=(FONT, 11, "bold"))
        cv.create_text(x1 - 10, y0 + 12, anchor="e", text="%d rounds   best %s" % (a.rounds[g], sar.short(a.best[g])), fill=DIM, font=(FONT, 8))
        if a.rounds[g] != self.seen[g]:
            self.seen[g] = a.rounds[g]
            self.t0[g] = now
        ph = now - self.t0[g]
        ax0, ay0, ax1, ay1 = x0 + 8, y0 + 26, x1 - 8, y1 - 46
        getattr(self, "draw_" + g)(cv, ax0, ay0, ax1, ay1, ph, now)
        gap = a.interval(g, self.m.house.arcade_bonus()["speed"])
        frac = min(1.0, a.acc[g] / gap) if gap > 0 else 0.0
        by = y1 - 38
        cv.create_rectangle(x0 + 8, by, x1 - 100, by + 8, fill="#0a0d14", outline="#242836")
        cv.create_rectangle(x0 + 9, by + 1, x0 + 9 + (x1 - x0 - 118) * frac, by + 7, fill=col, outline="")
        last = a.events and [e for e in a.events if e[1] == col]
        txt = last[-1][0] if last else "Waiting for the first round..."
        cv.create_text(x0 + 10, y1 - 14, anchor="w", text=txt, fill="#c8cee0", font=(FONT, 8), width=x1 - x0 - 120)
        self.button(cv, x1 - 92, by - 4, x1 - 8, y1 - 6, "Play now", "play", g, True, mix("#2a3350", col, .25), 9)

    def draw_pusher(self, cv, x0, y0, x1, y1, ph, now):
        a = self.a
        w, h = x1 - x0, y1 - y0
        cv.create_rectangle(x0, y0, x1, y1, fill="#1c1608", outline="#5a4a1a")
        shelf_y = y0 + h * 0.55
        cv.create_rectangle(x0, shelf_y, x1 - 26, y1, fill="#2c2410", outline="#7a6a2a")
        cv.create_rectangle(x1 - 26, shelf_y + 14, x1, y1, fill="#07060a", outline="#5a4a1a")
        cv.create_text(x1 - 13, y1 - 12, text="$", fill="#ffd23a", font=(FONT, 12, "bold"))
        pile = min(60, a.pile)
        rr = random.Random(11)
        for i in range(pile):                              # the coins on the shelf (the same places every frame)
            cx = x0 + 14 + rr.random() * (w - 80)
            cy = shelf_y + 8 + rr.random() * (h * 0.45 - 20)
            cv.create_oval(cx - 6, cy - 3, cx + 6, cy + 4, fill="#e0b020" if i % 7 else "#fff1a8", outline="#8a6a10")
        sx = x0 + 14 + (math.sin(now * 2.2) * 0.5 + 0.5) * (w - 100)
        cv.create_rectangle(sx, shelf_y - 8, sx + 14, shelf_y + 10, fill="#8a90a4", outline="#c8cee0")
        d = a.last.get("pusher")
        if d and ph < 1.2:
            for i in range(min(14, d["fell"])):            # coins fall off the edge
                t = max(0.0, ph - i * 0.05)
                cv.create_oval(x1 - 24 + (i % 3) * 5, shelf_y + 6 + t * (h * 0.5), x1 - 14 + (i % 3) * 5, shelf_y + 14 + t * (h * 0.5), fill="#ffd23a" if not (d["gem"] and i == 0) else "#7affd8", outline="#8a6a10")
        for i in range(PUSHER_DROP):
            cx = x0 + 30 + (i * 53) % max(1, int(w - 90))
            cv.create_oval(cx - 5, y0 + 4 + (now * 40 + i * 20) % 30, cx + 5, y0 + 12 + (now * 40 + i * 20) % 30, fill="#ffd23a", outline="")
        cv.create_text(x0 + 8, y1 - 8, anchor="w", text="%d on the shelf" % a.pile, fill="#c8b070", font=(FONT, 8, "bold"))

    def draw_plinko(self, cv, x0, y0, x1, y1, ph, now):
        a = self.a
        d = a.last.get("plinko")
        rows = d["rows"] if d else 8 + int(a.total("rows"))
        table = d["table"] if d else sar.plinko_table(rows)
        w, h = x1 - x0, y1 - y0
        top, bot = y0 + 6, y1 - 22
        dx = min(24.0, (w - 20) / (rows + 1.0))
        cx = (x0 + x1) / 2
        dy = (bot - top) / float(rows + 1)
        for r in range(rows):
            for k in range(r + 2):
                px = cx + (k - (r + 1) / 2.0) * dx
                cv.create_oval(px - 2, top + (r + 1) * dy - 2, px + 2, top + (r + 1) * dy + 2, fill="#8ab4d8", outline="")
        mx = max(table)
        for k, mval in enumerate(table):
            sx = cx + (k - rows / 2.0) * dx
            hit = d and k in d["slots"] and ph < 3.0
            c = mix("#1c2c3c", "#5ec8ff" if mval >= 1 else "#2a3a4c", min(1.0, mval / mx * 1.4) if mval >= 1 else 0.3)
            cv.create_rectangle(sx - dx / 2 + 1, bot + 2, sx + dx / 2 - 1, y1, fill="#ffd86b" if hit else c, outline="#0a0d14")
            if dx >= 17:
                cv.create_text(sx, bot + 10, text=("%.1f" % mval).rstrip("0").rstrip(".") if mval >= 1 else "%.1f" % mval, fill="#06080c" if hit else "#c8e8ff", font=(FONT, 6, "bold"))
        if d and ph < 1.4:                                 # the balls fall
            for bi, k in enumerate(d["slots"][:4]):
                key = (self.seen["plinko"], bi)
                if key not in self.paths:
                    steps = [1] * k + [0] * (rows - k)
                    random.Random(hash(key) & 0xffff).shuffle(steps)
                    self.paths = {key: steps}
                steps = self.paths[key]
                t = max(0.0, ph - bi * 0.12) / 1.2 * rows
                r = min(rows, int(t))
                rights = sum(steps[:r])
                f = t - r if r < rows else 0.0
                nxt = steps[r] if r < rows else 0
                px = cx + ((rights + nxt * f) - (r + f) / 2.0) * dx
                py = top + (r + f) * dy
                cv.create_oval(px - 4, py - 4, px + 4, py + 4, fill="#ffffff", outline="#5ec8ff")

    def draw_keno(self, cv, x0, y0, x1, y1, ph, now):
        a = self.a
        d = a.last.get("keno")
        cols, rws = 10, 4
        w, h = x1 - x0, y1 - y0
        cw, ch = w / cols, (h - 14) / rws
        shown = int(ph / 0.22) if d else 0
        drawn = d["drawn"] if d else []
        order = list(drawn)
        random.Random(self.seen["keno"]).shuffle(order)
        revealed = set(order[:shown])
        mine = set(d["mine"]) if d else set()
        for n in range(1, sar.KENO_FIELD + 1):
            r, c = divmod(n - 1, cols)
            bx, by = x0 + c * cw, y0 + r * ch
            if n in revealed and n in mine:
                fill, fg = "#44d27a", "#06100a"
            elif n in revealed:
                fill, fg = "#3a4a7a", "#e6e8f0"
            elif n in mine:
                fill, fg = "#2a1c44", "#c58bff"
            else:
                fill, fg = "#161a26", "#6a7088"
            cv.create_rectangle(bx + 1, by + 1, bx + cw - 1, by + ch - 1, fill=fill, outline="#c58bff" if n in mine else "#242836", width=2 if n in mine else 1)
            cv.create_text(bx + cw / 2, by + ch / 2, text=str(n), fill=fg, font=(FONT, 8, "bold"))
        if d:
            hits = len(mine & set(order[:shown]))
            cv.create_text(x0 + 2, y1 - 4, anchor="sw", text="%d of %d numbers matched" % (hits, len(mine)), fill="#c58bff", font=(FONT, 8, "bold"))

    def draw_mines(self, cv, x0, y0, x1, y1, ph, now):
        a = self.a
        d = a.last.get("mines")
        n = sar.MINES_N
        w, h = x1 - x0, y1 - y0
        side = min(h / float(n), (w - 120) / float(n))
        gx = x0 + 4
        shown = int(ph / 0.28) if d else 0
        opened = dict((t, kind) for t, kind in (d["opened"][:shown] if d else []))
        bombs = set(d["bombs"]) if d else set()
        done = d and shown >= len(d["opened"])
        for t in range(sar.MINES_TILES):
            r, c = divmod(t, n)
            bx, by = gx + c * side, y0 + r * side
            k = opened.get(t)
            fill, ch, fg = "#222a3c", "", "#ffffff"
            if k == "gem":
                fill, ch, fg = "#1f6a44", "\u25c6", "#8dffc0"
            elif k == "bomb":
                fill, ch, fg = "#8a1f1f", "\u2739", "#ffd0d0"
            elif k == "shield":
                fill, ch, fg = "#2a4a8a", "\u25cb", "#c8e0ff"
            elif done and t in bombs:
                fill, ch, fg = "#2a1618", "\u2739", "#6a3030"
            cv.create_rectangle(bx + 1, by + 1, bx + side - 1, by + side - 1, fill=fill, outline="#0a0d14")
            if ch:
                cv.create_text(bx + side / 2, by + side / 2, text=ch, fill=fg, font=(FONT, max(7, int(side * 0.45)), "bold"))
        tx = gx + n * side + 14
        cv.create_text(tx, y0 + 10, anchor="w", text="%d mine%s" % (max(1, sar.MINES_N - int(a.total("detect"))), "" if sar.MINES_N - int(a.total("detect")) == 1 else "s"), fill="#ff9a8a", font=(FONT, 9, "bold"))
        if d:
            cv.create_text(tx, y0 + 30, anchor="w", text="goal: %d safe" % d["goal"], fill=DIM, font=(FONT, 8))
            if done:
                cv.create_text(tx, y0 + 56, anchor="w", text="BOOM" if d["boom"] else "x%.1f" % d["mult"], fill="#ff6a6a" if d["boom"] else "#8dffa0", font=(FONT, 15, "bold"))

    # ---------------------------------------------------------------- the page
    def frame_update(self, now, dt):
        cv = self.cv
        m, a, app = self.m, self.a, self.shop.app
        cv.delete("all")
        self.hits = []
        w, h = max(640, cv.winfo_width()), max(360, cv.winfo_height())
        cv.create_rectangle(0, 0, w, h, fill=BG, outline="")
        y = 10 - self.scroll
        bonus = m.house.arcade_bonus()
        val = m.arcade_chip_value()
        cv.create_text(14, y + 14, anchor="w", text="Chips: %s" % su.short_number(int(a.chips)), fill=GOLD, font=(FONT, 18, "bold"))
        cv.create_text(14, y + 40, anchor="w", text="One Chip = %s credits when cashed in.   %d big rewards found, %s Chips made in all.%s" % (
            su.short_number(int(val)) if val >= 1 else "%.2f" % val, a.rewards, su.short_number(int(a.chips_total)),
            ("   Auto cash-in every %d s." % a.autocash_gap()) if a.autocash_gap() else ""), fill=DIM, font=(FONT, 9))
        self.button(cv, w - 214, y + 6, w - 14, y + 42, "Cash in %s Chips = %s" % (su.short_number(int(a.chips)), su.short_number(int(a.chips * val))), "cash", None, a.chips >= 1 and val > 0, "#3a7a4a", 10)
        y += 54
        y += self.msg_bar(cv, w, y)
        pw = (w - 14 * 3) / 2.0
        for i, g in enumerate(sar.GAMES):
            px = 14 + (i % 2) * (pw + 14)
            py = y + (i // 2) * (self.PH + 12)
            self.panel(cv, g, px, py, px + pw, py + self.PH, now)
        y += 2 * self.PH + 12 + 18
        cv.create_text(14, y + 8, anchor="w", text="Upgrades (bought with Chips)", fill=GOLD, font=(FONT, 13, "bold"))
        cv.create_text(w - 14, y + 8, anchor="e", text="The Alpha coins of the House make every game stronger too.", fill=DIM, font=(FONT, 8))
        y += 28
        cw = (w - 14 * 3) / 2.0
        for grp in ("all",) + sar.GAMES:
            ups = [u for u in sar.UPGRADES if u[1] == grp]
            cv.create_text(14, y + 8, anchor="w", text="All games" if grp == "all" else sar.NAMES[grp], fill=sar.COLORS.get(grp, "#ffffff"), font=(FONT, 10, "bold"))
            y += 22
            for i, u in enumerate(ups):
                x0 = 14 + (i % 2) * (cw + 14)
                lv = a.lv(u[0])
                maxed = lv >= u[3]
                cost = sar.up_cost(u[0], lv) if not maxed else 0
                text = sar.up_text(u[0])
                if u[0] == "g_auto":
                    text = "Cashes the Chips in by itself (every 2 minutes at level 1, then every minute, then every 20 seconds)."
                self.card(cv, x0, y + (i // 2) * 66, cw, 60, u[2], lv, u[3], text, "%s Chips" % su.short_number(cost), "up", u[0], a.chips >= cost,
                          sar.COLORS.get(grp, "#9aa4c0"), maxed)
            y += ((len(ups) + 1) // 2) * 66 + 8
        self.max_scroll = max(0.0, y + self.scroll - h + 10)


PUSHER_DROP = 3


# ====================================================================== the House
class HousePage(_Page):
    def __init__(self, shop, parent):
        super().__init__(shop, parent)
        self.sure = 0.0

    @property
    def hs(self):
        return self.m.house

    def act(self, kind, arg):
        m, app, hs = self.m, self.shop.app, self.hs
        if kind == "build":
            k = m.house_build(arg)
            if k:
                app.sfx("tick")
                app.house_changed()
            else:
                app.sfx("error")
                self.say("You cannot afford a brick yet: the next one costs %s credits." % su.short_number(int(hs.cost())))
        elif kind == "renovate":
            if not hs.can_renovate():
                app.sfx("error")
                self.say("You need %d bricks to renovate." % sho.MIN_BRICKS)
                return
            if self.sure < time.perf_counter():
                self.sure = time.perf_counter() + 4.0
                self.say("Renovating takes all %d bricks away (the Alpha coins, the tree and the cosmetics stay). Click again to do it." % hs.bricks, 4.0)
                return
            g = m.house_renovate()
            self.sure = 0.0
            app.sfx("jackpot")
            self.say("Renovated! +%d Alpha coins." % g)
            app.house_changed()
        elif kind == "tree":
            c = hs.buy(arg)
            if c:
                app.sfx("good")
                app.house_changed()
            else:
                app.sfx("error")
        elif kind == "cos":
            c = hs.buy_cosmetic(arg)
            if c:
                m.update_unlocks()
                app.sfx("good2")
                app.toast("Bought: %s" % sho.COSMETIC_BY_ID[arg][1], "#ffd86b")
                app.house_changed()
            else:
                app.sfx("error")

    def draw_house(self, cv, x0, y0, x1, y1, now):
        hs = self.hs
        w, h = x1 - x0, y1 - y0
        cv.create_rectangle(x0, y0, x1, y1, fill="#0a1020", outline="#242836")
        for i in range(30):                                  # a few stars
            sx = x0 + (i * 97) % int(w)
            sy = y0 + (i * 53) % int(h * 0.5)
            cv.create_oval(sx, sy, sx + 2, sy + 2, fill="#ffffff" if (i + int(now * 2)) % 5 else "#8a90a4", outline="")
        cv.create_rectangle(x0, y1 - 18, x1, y1, fill="#1c3a1c", outline="")
        floors = hs.floors()
        shown = min(max(1, floors + 1), 9)
        bw = w * 0.62
        bx = x0 + (w - bw) / 2
        fh = min(30, (h - 70) / 9.0 + 4)
        scale_note = floors > 8
        roof = "#7a2a1a"
        for lv, col in (("c_roof8", "#ffffff"), ("c_roof7", "#b06bff"), ("c_roof6", "#7affff"), ("c_roof5", "#e8e8f0"), ("c_roof1", "#ffd23a")):
            if hs.lv(lv):
                roof = col
                break
        cur = hs.bricks % sho.FLOOR
        for f in range(shown):
            fy = y1 - 18 - (f + 1) * fh
            full = f < floors
            n = sho.FLOOR if full else cur
            for b in range(n):
                bxw = bw / float(sho.FLOOR)
                off = (fh / 2.0) if False else 0
                cv.create_rectangle(bx + b * bxw + 1, fy + 1, bx + (b + 1) * bxw - 1, fy + fh - 1, fill="#b5472a" if (b + f) % 2 else "#c8553a", outline="#e8d8c0")
            if full and f % 2 == 0:
                cv.create_rectangle(bx + bw * 0.4, fy + 5, bx + bw * 0.6, fy + fh - 4, fill="#ffe08a" if int(now) % 6 else "#c8b070", outline="#3a2a1a")
        ty = y1 - 18 - shown * fh
        cv.create_polygon(bx - 8, ty, bx + bw + 8, ty, bx + bw / 2, ty - 34, fill=roof, outline="#2a1008")
        if scale_note:
            cv.create_text(x1 - 6, y0 + 8, anchor="ne", text="%d floors" % floors, fill="#c8b070", font=(FONT, 8, "bold"))

    def frame_update(self, now, dt):
        cv = self.cv
        m, hs, app = self.m, self.hs, self.shop.app
        cv.delete("all")
        self.hits = []
        w, h = max(640, cv.winfo_width()), max(360, cv.winfo_height())
        cv.create_rectangle(0, 0, w, h, fill=BG, outline="")
        y = 10 - self.scroll
        cv.create_text(14, y + 14, anchor="w", text="Alpha coins: %s" % su.short_number(hs.alpha), fill="#ffd23a", font=(FONT, 18, "bold"))
        cv.create_text(14, y + 40, anchor="w", text="%s Alpha in all, %d renovation%s. Alpha coins are never lost." % (su.short_number(hs.alpha_total), hs.renovations, "" if hs.renovations == 1 else "s"),
                       fill=DIM, font=(FONT, 9))
        y += 54
        y += self.msg_bar(cv, w, y)
        hw = min(300, w * 0.36)
        self.draw_house(cv, 14, y, 14 + hw, y + 250, now)
        x = 14 + hw + 16
        cost = hs.cost()
        cv.create_text(x, y + 14, anchor="w", text="Bricks: %d   (%d floors)" % (hs.bricks, hs.floors()), fill="#ffffff", font=(FONT, 15, "bold"))
        cv.create_text(x, y + 40, anchor="w", text="Income x%s from the house   (each brick +%g%%)" % (su.short_number(round(hs.income_mult(), 2)) if hs.income_mult() >= 1000 else "%.2f" % hs.income_mult(),
                                                                                                   round((sho.BRICK_INCOME + hs.total("brick_power")) * 100, 3)), fill=GOOD, font=(FONT, 10))
        cv.create_text(x, y + 62, anchor="w", text="Next brick: %s credits   (you have %s)" % (su.short_number(int(cost)), su.short_number(int(m.credits))), fill=GOLD, font=(FONT, 10, "bold"))
        bx = x
        for n, lab in ((1, "Buy 1"), (10, "Buy 10"), (100, "Buy 100"), (0, "Buy max")):
            self.button(cv, bx, y + 80, bx + 98, y + 112, lab, "build", n, m.credits >= cost, "#4a6a8a", 10)
            bx += 106
        gain = hs.alpha_gain()
        cv.create_text(x, y + 134, anchor="w", text="Renovate: start the house again for Alpha coins (you need %d bricks)." % sho.MIN_BRICKS, fill=DIM, font=(FONT, 9))
        self.button(cv, x, y + 150, x + 300, y + 190, "Renovate  +%d Alpha" % gain if gain else "Renovate (not enough bricks)", "renovate", None, hs.can_renovate(),
                    "#a8742a", 12)
        nxt = int(math.ceil(((gain + 1) / (1.0 + hs.total("alpha_gain"))) ** (1.0 / sho.ALPHA_EXP) * sho.MIN_BRICKS)) if hs.can_renovate() else sho.MIN_BRICKS
        cv.create_text(x, y + 204, anchor="w", text="The next Alpha coin comes at about %d bricks." % nxt, fill=DIM, font=(FONT, 9))
        if hs.autobuild_count():
            cv.create_text(x, y + 226, anchor="w", text="Your bricklayer buys up to %d brick%s a second by himself." % (hs.autobuild_count(), "" if hs.autobuild_count() == 1 else "s"), fill="#c8b070", font=(FONT, 9))
        y += 266
        cw = (w - 14 * 3) / 2.0
        bonus_pad = 6
        for grp in ("Arcade", "House", "Income"):
            ts = [t for t in sho.TREE if t[1] == grp]
            title = {"Arcade": "Alpha tree: the Arcade", "House": "Alpha tree: the House", "Income": "Alpha tree: income (these cost a lot)"}[grp]
            cv.create_text(14, y + 8, anchor="w", text=title, fill=GOLD, font=(FONT, 12, "bold"))
            y += 26
            for i, t in enumerate(ts):
                lv = hs.lv(t[0])
                maxed = lv >= t[3]
                c = sho.tree_cost(t[0], lv) if not maxed else 0
                col = {"Arcade": "#5ec8ff", "House": "#c8553a", "Income": "#ffd23a"}[grp]
                self.card(cv, 14 + (i % 2) * (cw + 14), y + (i // 2) * (62 + bonus_pad), cw, 62, t[2], lv, t[3], sho.tree_text(t[0]), "%s \u03b1" % su.short_number(c), "tree", t[0],
                          hs.alpha >= c, col, maxed)
            y += ((len(ts) + 1) // 2) * (62 + bonus_pad) + 10
        cv.create_text(14, y + 8, anchor="w", text="Cosmetics (bought with Alpha coins; they stay yours)", fill=GOLD, font=(FONT, 12, "bold"))
        cv.create_text(w - 14, y + 8, anchor="e", text="Find them in Skins & rewards, the Toolbox colour settings and the cursor trails.", fill=DIM, font=(FONT, 8))
        y += 26
        for i, c in enumerate(sho.COSMETICS):
            owned = c[0] in hs.cosmetics
            self.card(cv, 14 + (i % 2) * (cw + 14), y + (i // 2) * (62 + bonus_pad), cw, 62, c[1], 1 if owned else 0, 1, c[3], "%d \u03b1" % c[2], "cos", c[0], hs.alpha >= c[2], "#c58bff", owned)
        y += ((len(sho.COSMETICS) + 1) // 2) * (62 + bonus_pad) + 10
        self.max_scroll = max(0.0, y + self.scroll - h + 10)
