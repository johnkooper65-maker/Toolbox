"""The garden page of the slot machine shop: a picture of the plots with growing plants (drawn again every frame) and a column on the right with
the bag, the crossbreeding bench, the shop and the codex. One canvas; the clickable boxes are in self.hits."""
import math
import random
import time
import tkinter as tk

from toolbox_app import slots_garden as sg

FONT = "Segoe UI"
BG, PANEL, TXT, DIM, GOLD = "#0b0e14", "#141824", "#e6e8f0", "#8a90a4", "#ffd86b"
SUBTABS = (("bag", "Bag"), ("breed", "Crossbreed"), ("shop", "Shop"), ("heir", "Heirlooms"), ("codex", "Codex"))


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# the look of every garden skin: sky top, sky bottom, ground, soil, soil (wet / ripe), hill colours
LOOKS = {
    "meadow": {"top": "#6ab8ff", "bot": "#d8f0ff", "ground": "#4f9a45", "soil": "#6b4a2c", "soil2": "#8a6238", "hill": ("#6cb85c", "#58a64e")},
    "night": {"top": "#050a1e", "bot": "#1c2c58", "ground": "#14301f", "soil": "#2c2230", "soil2": "#44344a", "hill": ("#16402a", "#10321f")},
    "desert": {"top": "#ff9a4a", "bot": "#ffe2a0", "ground": "#d8aa5c", "soil": "#a8763a", "soil2": "#c8944c", "hill": ("#e6bc70", "#d4a85a")},
    "winter": {"top": "#8aa4c8", "bot": "#e6eefa", "ground": "#dfe9f6", "soil": "#7a6a68", "soil2": "#9a8a86", "hill": ("#f4f8ff", "#e0eaf8")},
    "crystal": {"top": "#0a0820", "bot": "#2a1858", "ground": "#241a48", "soil": "#3a2a5a", "soil2": "#54408a", "hill": ("#30206a", "#241858")},
    "alien": {"top": "#3a0a58", "bot": "#c860b0", "ground": "#38205a", "soil": "#4a2a58", "soil2": "#6a3a78", "hill": ("#5a2a78", "#481e66")},
}


class GardenPage:
    def __init__(self, shop, parent):
        self.shop = shop
        self.frame = tk.Frame(parent, bg=PANEL)
        self.frame._own_bg = True
        self.cv = tk.Canvas(self.frame, bg=BG, highlightthickness=0, takefocus=1)
        self.cv._own_bg = True
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Button-1>", self.on_click)
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<Enter>", lambda e: self.cv.focus_set())
        self.cv.bind("<Leave>", lambda e: setattr(self, "hover", None))
        self.cv.bind("<MouseWheel>", self.on_wheel)
        self.cv.bind("<Button-4>", lambda e: self.scroll_by(-40))
        self.cv.bind("<Button-5>", lambda e: self.scroll_by(40))
        self.cv.scroll_px = lambda px: self.scroll_by(px)
        self.hits = []
        self.hover = None
        self.sub = "bag"
        self.owned = False                                  # the "show only what I own" filter of the shop and the codex
        self.tool = None                                   # ("seed", id) or ("fert", id): what a click on a plot does
        self.pick = []                                     # the two seeds chosen for the bench
        self.scroll = 0.0
        self.max_scroll = 0.0
        self.pops = []                                     # floating texts: {"x","y","text","col","t0"}
        self.parts = []                                    # sparkles
        self.rnd = random.Random(5)
        self.t0 = time.perf_counter()
        self.msg, self.msg_until = "", 0.0
        self.sky_bits = [(self.rnd.random(), self.rnd.random(), self.rnd.random() * 6.28, self.rnd.uniform(.4, 1.0)) for _ in range(46)]
        self.geom = None

    # ---------------------------------------------------------------- small things
    @property
    def m(self):
        return self.shop.app.machine

    @property
    def g(self):
        return self.shop.app.machine.garden

    def say(self, text, secs=4.0):
        self.msg, self.msg_until = text, time.perf_counter() + secs

    def photo(self, key, scale):
        return self.shop.photo(key, scale, "color")

    def gray(self, key, scale):
        return self.shop.photo(key, scale, "locked")

    def scroll_by(self, px):
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + px))

    def on_wheel(self, e):
        self.scroll_by(-40 if e.delta > 0 else 40)

    def pop(self, x, y, text, col):
        self.pops.append({"x": x, "y": y, "text": text, "col": col, "t0": time.perf_counter()})

    def burst(self, x, y, col, n=14):
        for _ in range(n):
            a = self.rnd.uniform(0, 6.283)
            v = self.rnd.uniform(40, 140)
            self.parts.append({"x": x, "y": y, "vx": math.cos(a) * v, "vy": math.sin(a) * v - 60, "life": self.rnd.uniform(.5, 1.1), "max": 1.1,
                               "col": col, "r": self.rnd.uniform(1.5, 3.2)})

    # ---------------------------------------------------------------- clicking
    def on_motion(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        self.hover = None
        for x0, y0, x1, y1, kind, arg in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                self.hover = (kind, arg)
                break
        self.cv.config(cursor="hand2" if self.hover else "")

    def on_click(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        if self.shop.app.orb_try(self.cv, e):
            return
        for x0, y0, x1, y1, kind, arg in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                self.act(kind, arg, (x0 + x1) / 2.0, (y0 + y1) / 2.0)
                return

    def plot_xy(self, i):
        gm = self.geom
        if not gm:
            return 0, 0
        r, c = divmod(i, 4)
        return gm["x0"] + (c + .5) * gm["cell"], gm["y0"] + r * gm["pitch"] + gm["cell"] * .78

    def act(self, kind, arg, cx, cy):
        m, g, app = self.m, self.g, self.shop.app
        if kind == "sub":
            self.sub, self.scroll = arg, 0.0
        elif kind == "owned":
            self.owned, self.scroll = not self.owned, 0.0
        elif kind == "plot":
            self.click_plot(arg)
        elif kind == "tool":
            self.tool = None if self.tool == arg else arg
            self.say("Click a plot to %s." % ("plant it" if arg[0] == "seed" else "use it") if self.tool else "Nothing selected.")
        elif kind == "harvest_all":
            got = m.garden.harvest_all(m.garden_plots(), m.pbonus()["garden_yield"], m.pbonus()["garden_mut"])
            for r in got:
                self.after_harvest(r)
            if got:
                app.sfx("sparkle")
                app.garden_changed()
            else:
                self.say("Nothing is ripe yet.")
        elif kind == "sell":
            cid, n = arg
            gain = g.sell(cid, n)
            if gain:
                app.sfx("coin")
                self.pop(cx, cy, "+%d sprouts" % gain, "#7dff8a")
                app.garden_changed()
        elif kind == "pick":
            if arg in self.pick:
                self.pick.remove(arg)
            else:
                self.pick = (self.pick + [arg])[-2:]
        elif kind == "breed_go":
            a, b = self.pick if len(self.pick) == 2 else (None, None)
            if a and m.garden_breed(a, b, arg) is not None:
                self.pick = []
                self.say("The seeds are on the bench. Come back when it is done.")
                app.sfx("tick")
                app.garden_changed()
            else:
                app.sfx("error")
                self.say("Pick two different seeds you have, and a free bench.")
        elif kind == "collect":
            r = g.collect(arg)
            if r:
                nm = sg.name(r["crop"])
                self.say("A new batch: 2 seeds of %s!%s" % (nm, "  New recipe found!" if r["new"] else ""))
                self.burst(cx, cy, sg.CROP[r["crop"]][8], 24)
                app.sfx("good2" if r["new"] else "good")
                app.achieve_garden()
                app.garden_changed()
        elif kind == "buy":
            what, ident = arg
            got = {"seed": g.buy_seed, "fert": g.buy_fert, "up": g.buy_upgrade, "skin": g.buy_skin}[what](ident)
            if got is None:
                app.sfx("error")
                self.say("Not enough sprouts.")
            else:
                app.sfx("coin")
                if what == "skin":
                    g.set_skin(ident)
                app.garden_changed()
        elif kind == "setskin":
            g.set_skin(arg)
            app.garden_changed()
        elif kind == "heir":
            if g.buy_heir(arg) is None:
                app.sfx("error")
                self.say("Not enough sprouts.")
            else:
                app.sfx("good")
                self.say("%s is yours for good." % sg.HEIR[arg][1])
                app.garden_changed()
        elif kind == "keep":
            ch = sg.KEEP_CHOICES
            g.keep = ch[(ch.index(g.keep) + 1) % len(ch)] if g.keep in ch else 25
            app.sfx("tick")
            app.garden_changed()

    def click_plot(self, i):
        m, g, app = self.m, self.g, self.shop.app
        n = m.garden_plots()
        if i >= n:
            self.say("This plot is locked: raised beds in the shop and the Garden branch of the prestige web give more.")
            return
        x, y = self.plot_xy(i)
        if g.ready(i):
            self.after_harvest(m.garden_harvest(i))
            app.sfx("sparkle")
            app.garden_changed()
        elif g.plots[i] is None:
            if self.tool and self.tool[0] == "seed":
                if g.plant(i, self.tool[1], n):
                    self.burst(x, y, "#8a6238", 8)
                    app.sfx("plant")
                    if g.seeds.get(self.tool[1], 0) <= 0:
                        self.tool = None
                    app.garden_changed()
            else:
                self.say("Pick a seed in the bag first.")
        elif self.tool and self.tool[0] == "fert":
            if g.fertilize(i, self.tool[1], n):
                self.burst(x, y, sg.FERT_COLORS[self.tool[1]], 14)
                app.sfx("good")
                if g.ferts.get(self.tool[1], 0) <= 0:
                    self.tool = None
                app.garden_changed()
            else:
                self.say("That plant has this fertilizer already (or is finished).")
        else:
            self.say("%s: %d%% grown." % (sg.name(g.plots[i]["crop"]), int(g.progress(i) * 100)))

    def after_harvest(self, r):
        if not r:
            return
        x, y = self.plot_xy(r["plot"])
        col = sg.CROP[r["crop"]][8]
        self.pop(x, y - 60, "+%d %s" % (r["amount"], sg.mat_name(r["crop"])), col)
        self.burst(x, y - 40, col, 18)
        for cid, n in r["seeds"].items():
            self.pop(x, y - 36, "+%d seed: %s" % (n, sg.name(cid)), "#c8ffc8")
        self.shop.app.achieve_garden()

    # ---------------------------------------------------------------- drawing
    def frame_update(self, now, dt):
        cv = self.cv
        cv.delete("all")
        self.hits = []
        w, h = max(500, cv.winfo_width()), max(360, cv.winfo_height())
        pw = int(max(310, min(430, w * 0.36)))
        gw = w - pw
        t = now
        self.draw_scene(cv, gw, h, t)
        self.draw_plots(cv, gw, h, t)
        self.draw_effects(cv, dt)
        self.draw_hud(cv, gw, h)
        self.draw_panel(cv, gw, 0, pw, h)
        self.shop.app.draw_orb(cv)

    def look(self):
        return LOOKS[self.g.skin if self.g.skin in LOOKS else "meadow"]

    def draw_scene(self, cv, gw, h, t):
        """The backdrop, drawn like an 8-bit game: a banded sky, square suns and clouds, stair-step hills and a dithered ground (everything sits on a grid of PX pixels)."""
        lk = self.look()
        sk = self.g.skin
        PX = 8
        gw, h = int(gw), int(h)

        def R(x, y, w_, h_, col):
            cv.create_rectangle(int(x // PX * PX), int(y // PX * PX), int(x // PX * PX + max(1, round(w_ / PX)) * PX), int(y // PX * PX + max(1, round(h_ / PX)) * PX), fill=col, outline="")
        horizon = int(h * 0.55) // PX * PX
        self._layer(cv, "sky", gw, h, sk, self._paint_sky)
        # sun / moons / stars: squares of pixels
        if sk in ("meadow", "desert"):
            sx, sy = int(gw * .82) // PX * PX, int(h * .14) // PX * PX
            R(sx - 3 * PX, sy - PX, 7 * PX, 3 * PX, mix(lk["bot"], "#ffffff", .5))
            R(sx - PX, sy - 3 * PX, 3 * PX, 7 * PX, mix(lk["bot"], "#ffffff", .5))
            R(sx - 2 * PX, sy - 2 * PX, 5 * PX, 5 * PX, "#ffe86a")
            R(sx - PX, sy - PX, 3 * PX, 3 * PX, "#fff6b0")
            for j in range(3):                                # blocky clouds, drifting
                cx = (gw * (0.2 + 0.3 * j) + t * (6 + j * 3)) % (gw + 200) - 100
                cy = h * (0.08 + 0.07 * j)
                R(cx, cy + 2 * PX, 7 * PX, PX, "#ffffff")
                R(cx + PX, cy + PX, 5 * PX, PX, "#ffffff")
                R(cx + 2 * PX, cy, 3 * PX, PX, "#ffffff")
                R(cx, cy + 3 * PX, 7 * PX, PX, "#c8dcf0")
        elif sk in ("night", "alien", "crystal"):
            for x, y, ph, sz in self.sky_bits:
                if sk == "crystal":
                    continue
                tw = .5 + .5 * math.sin(t * 2 + ph)
                if tw > 0.25:
                    R(x * gw, y * h * .5, PX if sz < .8 else PX, PX if sz < .8 else PX, mix(lk["top"], "#ffffff", .35 + .6 * tw))
            if sk == "night":
                mx, my = int(gw * .78) // PX * PX, int(h * .15) // PX * PX
                R(mx - PX, my - 2 * PX, 3 * PX, 5 * PX, "#f4f0d8")
                R(mx - 2 * PX, my - PX, 5 * PX, 3 * PX, "#f4f0d8")
                R(mx, my, PX, PX, "#cfc9a8")
                R(mx - PX, my + PX, PX, PX, "#cfc9a8")
            elif sk == "alien":
                for mx, my, r, c in ((gw * .74, h * .16, 3, "#ffb0e8"), (gw * .6, h * .1, 1, "#a0f0ff")):
                    mx, my = int(mx) // PX * PX, int(my) // PX * PX
                    R(mx - (r - 1) * PX, my - r * PX, (2 * r - 1) * PX, (2 * r + 1) * PX, c)
                    R(mx - r * PX, my - (r - 1) * PX, (2 * r + 1) * PX, (2 * r - 1) * PX, c)
        elif sk == "winter":
            sx, sy = int(gw * .8) // PX * PX, int(h * .14) // PX * PX
            R(sx - PX, sy - 2 * PX, 3 * PX, 5 * PX, "#f6f6ff")
            R(sx - 2 * PX, sy - PX, 5 * PX, 3 * PX, "#f6f6ff")
        self._layer(cv, "hills", gw, h, sk, self._paint_hills)
        if sk == "crystal":
            rr = random.Random(3)
            for i in range(9):
                x = int(gw * (i + 0.5) / 9.0) // PX * PX
                rows = rr.randint(4, 12)
                glow = .5 + .5 * math.sin(t * 1.6 + i)
                col = mix("#5a3aa8", "#c8a8ff", glow)
                for r in range(rows):                         # a crystal that gets thinner towards the tip
                    wdt = max(1, 3 - r * 3 // rows)
                    R(x - (wdt // 2) * PX, horizon + 30 - r * PX, wdt * PX, PX, col if r % 3 else mix(col, "#ffffff", .4))
        if sk == "desert":
            for x in (gw * .12, gw * .9):
                x = int(x) // PX * PX
                R(x, horizon - 50, PX, 11 * PX, "#3a8a3a")
                R(x - 2 * PX, horizon - 30, 2 * PX, PX, "#3a8a3a")
                R(x - 2 * PX, horizon - 30 - 3 * PX, PX, 4 * PX, "#3a8a3a")
                R(x + PX, horizon - 10, 2 * PX, PX, "#3a8a3a")
                R(x + 2 * PX, horizon - 10 - 3 * PX, PX, 4 * PX, "#3a8a3a")
        gy = (horizon + 28) // PX * PX
        self._layer(cv, "ground", gw, h, sk, self._paint_ground)
        for i in range(30):                                  # ambient: pollen, snow, fireflies, spores, light drops: all square
            ph = self.sky_bits[i % len(self.sky_bits)]
            if sk == "winter":
                x = (ph[0] * gw + math.sin(t + ph[2]) * 18) % gw
                y = (ph[1] * h + t * (20 + 30 * ph[3])) % h
                R(x, y, PX // 2 or 1, PX // 2 or 1, "#ffffff")
            elif sk in ("night", "alien"):
                x = ph[0] * gw + math.sin(t * .7 + ph[2]) * 30
                y = h * .5 + ph[1] * h * .45 + math.cos(t * .5 + ph[2]) * 18
                tw = .5 + .5 * math.sin(t * 3 + ph[2])
                if tw > .3:
                    R(x, y, PX // 2 or 1, PX // 2 or 1, mix(lk["ground"], "#d8ff7a" if sk == "night" else "#7affd8", .3 + .7 * tw))
            elif sk == "crystal":
                x = ph[0] * gw
                y = (ph[1] * h * .5 + t * 30 * ph[3]) % (h * .6) + h * .1
                R(x, y, PX // 2 or 1, PX // 2 or 1, "#c8b0ff")
            elif i < 14:
                x = (ph[0] * gw + t * 14 * ph[3]) % gw
                y = h * .35 + ph[1] * h * .5 + math.sin(t + ph[2]) * 10
                R(x, y, PX // 2 or 1, PX // 2 or 1, mix(lk["bot"], "#ffffff", .7))

    # ---- the parts of the backdrop that never move are painted once into a picture (about 2,500 rectangles a frame made the page lag) and only drawn as pictures
    def _layer(self, cv, name, gw, h, sk, painter):
        key = (name, gw, h, sk)
        cache = self.__dict__.setdefault("_scene_cache", {})
        ph = cache.get(key)
        if ph is None:
            for k in [k for k in cache if k[0] == name]:
                cache.pop(k)                                  # only the one that fits the window now
            from PIL import Image, ImageDraw, ImageTk
            img = Image.new("RGBA", (max(1, gw), max(1, h)), (0, 0, 0, 0))
            dr = ImageDraw.Draw(img)

            class Rec:
                @staticmethod
                def create_rectangle(x0, y0, x1, y1, fill="", outline=""):
                    dr.rectangle([int(x0), int(y0), max(int(x0), int(x1) - 1), max(int(y0), int(y1) - 1)], fill=fill)
            painter(Rec, gw, h, sk)
            ph = cache[key] = ImageTk.PhotoImage(img)
        cv.create_image(0, 0, image=ph, anchor="nw")

    def _paint_sky(self, cv, gw, h, sk):
        lk = self.look()
        PX = 8
        bands = 8
        sky_h = int(h * 0.62)
        for i in range(bands):                                # a sky of a few flat colours (no smooth gradient)
            y0 = sky_h * i // bands // PX * PX
            y1 = sky_h * (i + 1) // bands // PX * PX + (PX if i == bands - 1 else 0)
            cv.create_rectangle(0, y0, gw, y1 + 1, fill=mix(lk["top"], lk["bot"], i / float(bands - 1)), outline="")
            if i < bands - 1:                                 # a dithered edge between two bands
                for x in range(0, gw, PX * 2):
                    cv.create_rectangle(x + (PX if (y1 // PX) % 2 else 0), y1, x + (PX if (y1 // PX) % 2 else 0) + PX, y1 + PX,
                                        fill=mix(lk["top"], lk["bot"], (i + 1) / float(bands - 1)), outline="")

    def _paint_hills(self, cv, gw, h, sk):
        lk = self.look()
        PX = 8
        horizon = int(h * 0.55) // PX * PX
        # hills / dunes / cave walls: stair steps, PX wide
        for k, col in enumerate(lk["hill"]):
            for x in range(0, gw, PX):
                i = x / float(gw) * 16.0
                top = horizon - 30 + k * 26 - 26 * math.sin(i * 0.9 + k * 2.0) - (18 if sk == "desert" else 0) * math.cos(i * .5)
                top = int(top) // PX * PX
                cv.create_rectangle(x, top, x + PX, h, fill=col, outline="")
                if k == 0:                                    # a lighter top row of the hill
                    cv.create_rectangle(x, top, x + PX, top + PX // 2, fill=mix(col, "#ffffff", .18), outline="")

    def _paint_ground(self, cv, gw, h, sk):
        lk = self.look()
        PX = 8
        horizon = int(h * 0.55) // PX * PX

        def R(x, y, w_, h_, col):
            cv.create_rectangle(int(x // PX * PX), int(y // PX * PX), int(x // PX * PX + max(1, round(w_ / PX)) * PX), int(y // PX * PX + max(1, round(h_ / PX)) * PX), fill=col, outline="")
        gy = (horizon + 28) // PX * PX
        cv.create_rectangle(0, gy, gw, h, fill=lk["ground"], outline="")
        dark = mix(lk["ground"], "#000000", .14)
        light = mix(lk["ground"], "#ffffff", .12)
        for yy in range(gy, h, PX):                           # a dithered, checkered ground with little tufts
            for xx in range((yy // PX % 2) * PX, gw, PX * 2):
                cv.create_rectangle(xx, yy, xx + PX, yy + PX, fill=dark, outline="")
        for k in range(14):
            tx = int((k * 197 + 40) % max(1, gw - PX)) // PX * PX
            ty = gy + PX * (1 + (k * 5) % max(1, (h - gy) // PX - 1))
            R(tx, ty, PX, PX, light)
            R(tx + PX, ty - PX, PX, PX, light)
        cv.create_rectangle(0, gy, gw, gy + PX // 2, fill=light, outline="")

    def draw_plots(self, cv, gw, h, t):
        g, m = self.g, self.m
        lk = self.look()
        n = m.garden_plots()
        cell = max(52, min((gw - 60) / 4.0, (h - 150) / 3.45, 150))
        x0 = (gw - cell * 4) / 2.0
        y0 = max(52 + cell * .25, (h - cell * 3.4) / 2.0 + cell * .15)
        self.geom = {"x0": x0, "y0": y0, "cell": cell, "pitch": cell * .8}
        scale = 3 if cell >= 96 else 2
        for i in range(sg.MAX_PLOTS):                        # (top row first, so the plants of a lower row stand in front of the one above)
            r, c = divmod(i, 4)
            px0, py0 = x0 + c * cell, y0 + r * cell * .8
            px1, py1 = px0 + cell, py0 + cell * .86
            pad = cell * .07
            sx0, sy0, sx1, sy1 = px0 + pad, py0 + cell * .34, px1 - pad, py1
            hov = self.hover == ("plot", i)
            if i >= n:
                cv.create_rectangle(sx0, sy0, sx1, sy1, fill=mix(lk["ground"], "#000000", .45), outline=mix(lk["ground"], "#000000", .7), width=2)
                cv.create_text((sx0 + sx1) / 2, (sy0 + sy1) / 2, text="\U0001f512", fill="#8a8f9a", font=(FONT, int(cell * .22)))
                self.hits.append((px0, py0, px1, py1, "plot", i))
                continue
            p = g.plots[i]
            ripe = g.ready(i)
            soil = lk["soil2"] if (p and not ripe) else lk["soil"]
            cv.create_rectangle(sx0 - 3, sy0 - 3, sx1 + 3, sy1 + 4, fill=mix(lk["soil"], "#000000", .55), outline="")           # the frame of the bed
            cv.create_rectangle(sx0, sy0, sx1, sy1, fill=soil, outline=mix(soil, "#ffffff", .25 if hov else .1), width=2 if hov else 1)
            for k in range(6):
                dx = (i * 37 + k * 53) % 100 / 100.0
                dy = (i * 17 + k * 29) % 100 / 100.0
                ex, ey = int(sx0 + 6 + dx * (sx1 - sx0 - 12)) // 3 * 3, int(sy0 + 5 + dy * (sy1 - sy0 - 10)) // 3 * 3
                cv.create_rectangle(ex, ey, ex + 3, ey + 3, fill=mix(soil, "#000000", .3), outline="")
            if hov and self.tool and p is None and self.tool[0] == "seed":                    # a ghost of the seed
                cv.create_image((sx0 + sx1) / 2, (sy0 + sy1) / 2, image=self.shop.photo("crop_" + self.tool[1], 2, "gray"))
            if p is not None:
                prog = g.progress(i)
                tier = sg.tier(p["crop"])
                self.draw_plant(cv, p["crop"], prog, ripe, (sx0 + sx1) / 2, sy1 - cell * .12, cell, t, i, scale)
                bx0, bx1, by = sx0 + 6, sx1 - 6, sy1 - 5
                cv.create_rectangle(bx0, by - 4, bx1, by, fill="#10131c", outline="")
                segs = 10
                sw = (bx1 - bx0) / float(segs)
                for q in range(int(prog * segs + (0.999 if ripe else 0))):
                    cv.create_rectangle(bx0 + q * sw + 1, by - 4, bx0 + (q + 1) * sw - 1, by, fill=sg.TIER_COLORS[tier] if not ripe else "#ffffff", outline="")
                for k, f in enumerate(p["ferts"]):
                    cv.create_rectangle(sx0 + 5 + k * 11, sy0 + 4, sx0 + 13 + k * 11, sy0 + 12, fill=sg.FERT_COLORS[f], outline="#000000")
                if ripe:
                    cv.create_text(sx0 + 6, sy1 - 17, anchor="w", text="READY", fill="#ffffff", font=(FONT, max(7, int(cell * .08)), "bold"))
            self.hits.append((px0, py0 - cell * .2, px1, py1, "plot", i))

    def draw_plant(self, cv, cid, prog, ripe, cx, by, cell, t, i, scale):
        """A plant in 8-bit style: everything is a block on a grid of u pixels, so the stems match the pixel icons of the crops."""
        crop = sg.CROP[cid]
        leaf, c1, c2, tier = crop[10], crop[8], crop[9], crop[3]
        u = max(2, int(cell / 20))
        ox, oy = int(cx // u) * u, int(by // u) * u

        def R(gx, gy, w, h, col):
            cv.create_rectangle(ox + gx * u, oy + gy * u, ox + (gx + w) * u, oy + (gy + h) * u, fill=col, outline="")
        dirt, dirt2 = "#6a4a2c", "#8a6238"
        if prog < 0.08:                                        # a seed under a little mound of soil
            R(-3, -1, 6, 1, dirt); R(-2, -2, 4, 1, dirt2); R(-1, -3, 2, 1, dirt)
            R(0, -4, 1, 1, c1); R(0, -4, 1, 1, mix(c1, "#ffffff", .25))
            return
        dark, mid, lite = mix(leaf, "#000000", .45), mix(leaf, "#000000", .15), mix(leaf, "#ffffff", .2)
        H = max(4, int(cell * (0.16 + 0.42 * min(1.0, prog / 0.92)) / u))
        amp = math.sin(t * 1.4 + i * 1.3) * 1.7 * min(1.0, prog * 1.5)

        def off(r):                                            # the sway, in whole pixels (the higher up, the more)
            return int(round(amp * (r / float(H)) ** 1.5))
        R(-3, -1, 6, 1, dirt); R(-2, -2, 4, 1, dirt2)          # the mound
        for r in range(H):
            o = off(r)
            R(o, -2 - r, 1, 1, dark)
            R(o + 1, -2 - r, 1, 1, mid if r % 3 else lite)
        n_leaf = 2 + int(min(1.0, prog) * 4)
        for k in range(n_leaf):
            row = 2 + int((H - 3) * (0.12 + 0.72 * k / max(1, n_leaf)))
            side = -1 if k % 2 == 0 else 1
            L = max(2, int(cell * (.17 + .05 * (n_leaf - k) / n_leaf) * min(1.0, .5 + prog) / u))
            lift = 1 if math.sin(t * 2 + k + i) > .6 else 0
            x_start = off(row) + (2 if side > 0 else -1)
            for j in range(L):
                x = x_start + side * j
                y = -2 - row - (j * 2) // 3 - lift
                R(x, y, 1, 1, lite if j else mid)
                if j < L - 1:
                    R(x, y + 1, 1, 1, dark if j % 2 == 0 else mid)
            R(x_start + side * (L - 1), -2 - row - ((L - 1) * 2) // 3 - lift - 1, 1, 1, mix(leaf, "#ffffff", .4))
        tx, ty = ox + off(H) * u + u, oy - (2 + H) * u            # the top of the stem (centre)
        if ripe:
            bob = (1 if math.sin(t * 2.4 + i) > 0 else 0) * u
            fx, fy = tx, ty - cell * .06 + bob - u
            glow = .5 + .5 * math.sin(t * 3 + i)
            r = int(cell * (.17 + .02 * glow) / u) * u
            g_ = r * 1.35
            cv.create_rectangle(fx - g_, fy - g_, fx + g_, fy + g_, fill=mix(c1, "#000000", .55), outline="", stipple="gray25")
            cv.create_image(fx, fy, image=self.photo("crop_" + cid, scale))
            if tier >= 3:
                for k in range(tier - 1):
                    a = t * (1.2 + .2 * k) + k * 6.283 / max(1, tier - 1) + i
                    rr = cell * (.26 + .03 * k)
                    sx = int((fx + math.cos(a) * rr) // u) * u
                    sy = int((fy + math.sin(a) * rr * .55) // u) * u
                    cv.create_rectangle(sx, sy, sx + u, sy + u, fill=mix(c2, "#ffffff", .5), outline="")
            if tier >= 5:
                q = r * 2
                cv.create_rectangle(fx - q, fy - q, fx + q, fy + q, outline=mix(c1, "#ffffff", .3 + .4 * glow), width=max(2, u // 2 * 2))
        else:
            bw = 2 if prog < .6 else (3 if prog < .85 else 4)
            bx, byy = int(tx // u) * u - (bw // 2) * u, int(ty // u) * u - bw * u
            cv.create_rectangle(bx - u, byy, bx + (bw + 1) * u, byy + (bw + 1) * u, fill=mix(c1, "#000000", .5), outline="")
            cv.create_rectangle(bx, byy, bx + bw * u, byy + bw * u, fill=c1, outline="")
            cv.create_rectangle(bx, byy, bx + u, byy + u, fill=mix(c1, "#ffffff", .5), outline="")
            if prog > .85:
                cv.create_rectangle(bx + bw * u - u, byy + bw * u - u, bx + bw * u, byy + bw * u, fill=c2, outline="")

    def draw_effects(self, cv, dt):
        now = time.perf_counter()
        for q in self.parts[:]:
            q["life"] -= dt
            q["vy"] += 220 * dt
            q["x"] += q["vx"] * dt
            q["y"] += q["vy"] * dt
            if q["life"] <= 0:
                self.parts.remove(q)
                continue
            f = max(0.0, q["life"] / q["max"])
            r = q["r"] * (.4 + f)
            r = max(2, int(r) // 2 * 2)
            cv.create_rectangle(int(q["x"]) // 2 * 2, int(q["y"]) // 2 * 2, int(q["x"]) // 2 * 2 + r, int(q["y"]) // 2 * 2 + r, fill=q["col"] if f > .3 else mix(q["col"], "#000000", .5), outline="")
        for p in self.pops[:]:
            age = now - p["t0"]
            if age > 1.8:
                self.pops.remove(p)
                continue
            y = p["y"] - age * 36
            col = mix(p["col"], "#000000", max(0.0, (age - 1.2) / .6))
            cv.create_text(p["x"] + 1, y + 1, text=p["text"], fill="#000000", font=(FONT, 11, "bold"))
            cv.create_text(p["x"], y, text=p["text"], fill=col, font=(FONT, 11, "bold"))

    def button(self, cv, x0, y0, x1, y1, text, kind, arg, enabled=True, col="#2a3350", size=9):
        hov = enabled and self.hover == (kind, arg)
        cv.create_rectangle(x0, y0, x1, y1, fill=mix(col, "#ffffff", .15) if hov else (col if enabled else "#171a24"), outline="#4a5478" if enabled else "#242836", width=1)
        cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, fill="#ffffff" if enabled else "#5a6070", font=(FONT, size, "bold"))
        if enabled:
            self.hits.append((x0, y0, x1, y1, kind, arg))

    def draw_hud(self, cv, gw, h):
        g, m = self.g, self.m
        cv.create_rectangle(8, 8, 318, 40, fill="#0b0e14", outline="#2e3550", stipple="gray75")
        cv.create_image(26, 24, image=self.photo("sprout", 2))
        cv.create_text(48, 24, anchor="w", text="%s sprouts" % format(g.sprouts, ","), fill="#b8ffb8", font=(FONT, 12, "bold"))
        ready = sum(1 for i in range(m.garden_plots()) if g.ready(i))
        self.button(cv, 190, 12, 314, 36, "Harvest all (%d)" % ready, "harvest_all", None, ready > 0, "#2d6a3a", 9)
        speed = g.speed(m.pbonus()["garden_speed"])
        txt = "Growth speed x%.2f   Plots %d/%d" % (speed, m.garden_plots(), sg.MAX_PLOTS)
        if self.tool:
            nm = sg.name(self.tool[1]) if self.tool[0] == "seed" else sg.FERT[self.tool[1]][1]
            txt += "     Holding: %s" % nm
        cv.create_text(10, h - 22, anchor="w", text=txt, fill="#ffffff", font=(FONT, 10, "bold"))
        if time.perf_counter() < self.msg_until:
            cv.create_rectangle(10, h - 58, gw - 10, h - 36, fill="#0b0e14", outline="#2e3550")
            cv.create_text(18, h - 47, anchor="w", text=self.msg, fill=GOLD, font=(FONT, 10))

    # ---------------------------------------------------------------- the panel on the right
    def row_icon(self, cv, x, y, cid, size_scale=2):
        cv.create_image(x, y, image=self.photo("crop_" + cid, size_scale))

    def draw_panel(self, cv, px, py, pw, h):
        cv.create_rectangle(px, py, px + pw, h, fill=PANEL, outline="#2e3550")
        tw = (pw - 16) / float(len(SUBTABS))
        for k, (key, text) in enumerate(SUBTABS):
            x0 = px + 8 + k * tw
            on = self.sub == key
            self.button(cv, x0, 8, x0 + tw - 4, 34, text, "sub", key, True, "#4a5a9a" if on else "#232a3e", 10)
        filt = self.sub in ("shop", "codex")
        top, bottom = (72 if filt else 44), h - 6
        self.view = (px, top, px + pw, bottom)
        y = top - self.scroll
        draw = {"bag": self.panel_bag, "breed": self.panel_breed, "shop": self.panel_shop, "heir": self.panel_heir, "codex": self.panel_codex}[self.sub]
        end = draw(cv, px, y, pw)
        self.max_scroll = max(0.0, end - bottom + self.scroll + 10)
        cv.create_rectangle(px, 0, px + pw, top - 2, fill=PANEL, outline="")            # (cover what scrolled above the tabs and below the panel)
        cv.create_rectangle(px, bottom + 2, px + pw, h, fill=PANEL, outline="")
        for k, (key, text) in enumerate(SUBTABS):
            x0 = px + 8 + k * tw
            on = self.sub == key
            self.button(cv, x0, 8, x0 + tw - 4, 34, text, "sub", key, True, "#4a5a9a" if on else "#232a3e", 10)
        if filt:
            self.button(cv, px + 8, 40, px + pw - 8, 64, ("[x]  " if self.owned else "[  ]  ") + "Show only what I own", "owned", None, True, "#2d5a6a" if self.owned else "#232a3e", 9)
        self.hits = [hh for hh in self.hits if hh[4] in ("plot", "harvest_all", "sub", "owned") or (hh[1] >= top - 1 and hh[3] <= bottom + 1)]

    def head(self, cv, px, y, pw, text, sub=""):
        cv.create_text(px + 12, y + 6, anchor="w", text=text, fill=GOLD, font=(FONT, 11, "bold"))
        if sub:
            cv.create_text(px + pw - 12, y + 6, anchor="e", text=sub, fill=DIM, font=(FONT, 8))
        return y + 20

    def panel_bag(self, cv, px, y, pw):
        g = self.g
        y = self.head(cv, px, y, pw, "Seeds", "click one, then click an empty plot")
        seeds = sorted(g.seeds.items(), key=lambda kv: (sg.tier(kv[0]), kv[0]))
        if not seeds:
            cv.create_text(px + 12, y + 8, anchor="w", text="No seeds. Buy some in the shop.", fill=DIM, font=(FONT, 9))
            y += 22
        for cid, n in seeds:
            y = self.item_row(cv, px, y, pw, "crop_" + cid, sg.name(cid), "x%d" % n, sg.TIER_COLORS[sg.tier(cid)], ("tool", ("seed", cid)),
                              self.tool == ("seed", cid), "%s, %s" % (sg.TIER_NAMES[sg.tier(cid)], self.dur(sg.grow_seconds(cid))))
        y = self.head(cv, px, y + 6, pw, "Fertilizer", "click one, then a growing plant")
        fe = [(f, n) for f, n in g.ferts.items()]
        if not fe:
            cv.create_text(px + 12, y + 8, anchor="w", text="None. They are in the shop.", fill=DIM, font=(FONT, 9))
            y += 22
        for fid, n in fe:
            y = self.item_row(cv, px, y, pw, "fert_" + fid, sg.FERT[fid][1], "x%d" % n, sg.FERT_COLORS[fid], ("tool", ("fert", fid)), self.tool == ("fert", fid),
                              sg.FERT[fid][3])
        y = self.head(cv, px, y + 6, pw, "Materials", "sell them for sprouts, or keep them for upgrades")
        if g.levels["seller"]:
            x1 = px + pw - 10
            cv.create_rectangle(px + 8, y, x1, y + 34, fill="#1d2a22", outline="#3a6a4a")
            cv.create_text(px + 16, y + 17, anchor="w", text="Auto-seller: sells everything above %d of each material" % g.keep, fill="#9aff9a", font=(FONT, 9, "bold"), width=pw - 150)
            self.button(cv, x1 - 118, y + 5, x1 - 6, y + 29, "Keep %d" % g.keep, "keep", None, True, "#2d5a3a", 9)
            y += 40
        mats = sorted(g.mats.items(), key=lambda kv: (-sg.tier(kv[0]), kv[0]))
        if not mats:
            cv.create_text(px + 12, y + 8, anchor="w", text="Nothing harvested yet.", fill=DIM, font=(FONT, 9))
            y += 22
        for cid, n in mats:
            x1 = px + pw - 10
            cv.create_rectangle(px + 8, y, x1, y + 44, fill="#1a1f2e", outline="#2a3048")
            cv.create_image(px + 30, y + 22, image=self.photo("crop_" + cid, 2))
            cv.create_text(px + 54, y + 13, anchor="w", text=sg.mat_name(cid), fill=sg.TIER_COLORS[sg.tier(cid)], font=(FONT, 10, "bold"))
            cv.create_text(px + 54, y + 31, anchor="w", text="x%d  (%d sprouts each)" % (n, int(round(sg.sell_price(cid) * g.sell_mult()))), fill=DIM, font=(FONT, 8))
            self.button(cv, x1 - 118, y + 10, x1 - 62, y + 34, "Sell 1", "sell", (cid, 1), True, "#2a3350", 8)
            self.button(cv, x1 - 58, y + 10, x1 - 4, y + 34, "Sell all", "sell", (cid, n), True, "#3a2a50", 8)
            y += 50
        return y + 8

    @staticmethod
    def dur(secs):
        secs = int(secs)
        return "%d s" % secs if secs < 90 else ("%d min" % round(secs / 60.0) if secs < 5400 else "%.1f h" % (secs / 3600.0))

    def item_row(self, cv, px, y, pw, icon, name, right, col, hit, selected, sub=""):
        x1 = px + pw - 10
        hov = self.hover == hit
        cv.create_rectangle(px + 8, y, x1, y + 40, fill="#2a3a5a" if selected else ("#212840" if hov else "#1a1f2e"), outline="#7aa0ff" if selected else "#2a3048", width=2 if selected else 1)
        cv.create_image(px + 28, y + 20, image=self.photo(icon, 2))
        cv.create_text(px + 52, y + 12, anchor="w", text=name, fill=col, font=(FONT, 10, "bold"))
        cv.create_text(px + 52, y + 28, anchor="w", text=sub, fill=DIM, font=(FONT, 8), width=pw - 120)
        cv.create_text(x1 - 8, y + 20, anchor="e", text=right, fill="#ffffff", font=(FONT, 11, "bold"))
        self.hits.append((px + 8, y, x1, y + 40, hit[0], hit[1]))
        return y + 46

    def panel_breed(self, cv, px, y, pw):
        g, m = self.g, self.m
        y = self.head(cv, px, y, pw, "Crossbreeding bench", "two seeds make a new crop")
        for slot in range(g.bench_count()):
            x1 = px + pw - 10
            cv.create_rectangle(px + 8, y, x1, y + 104, fill="#1a1f2e", outline="#2a3048")
            b = g.bench[slot]
            cv.create_text(px + 16, y + 12, anchor="w", text="Bench %d" % (slot + 1), fill=GOLD, font=(FONT, 10, "bold"))
            if b is None:
                for k in range(2):
                    cx = px + 50 + k * 100
                    cv.create_rectangle(cx - 30, y + 26, cx + 30, y + 78, fill="#10131c", outline="#3a4260")
                    if k < len(self.pick):
                        cv.create_image(cx, y + 44, image=self.photo("crop_" + self.pick[k], 2))
                        cv.create_text(cx, y + 68, text=sg.name(self.pick[k]), fill="#ffffff", font=(FONT, 7), width=60)
                    else:
                        cv.create_text(cx, y + 52, text="seed %s" % "AB"[k], fill="#4a5070", font=(FONT, 9))
                cv.create_text(px + 100, y + 52, text="+", fill="#8a90a4", font=(FONT, 16, "bold"))
                cv.create_text(px + 100, y + 90, text="", fill=DIM)
                ok = len(self.pick) == 2 and g.can_breed(self.pick[0], self.pick[1], slot)
                self.button(cv, x1 - 100, y + 30, x1 - 8, y + 56, "Crossbreed", "breed_go", slot, ok, "#2d6a3a", 9)
                if len(self.pick) == 2:
                    rec = sg.RECIPES.get(frozenset(self.pick))
                    txt = ("Known recipe: %s" % sg.name(rec) if rec and rec in g.found else "A surprise! (a new recipe if you are lucky)") + "  \u00b7  takes %s" % self.dur(sg.breed_seconds(*self.pick) / max(0.01, g.speed(m.pbonus()["garden_speed"])))
                    cv.create_text(px + 16, y + 92, anchor="w", text=txt, fill="#c8ffc8" if rec and rec in g.found else DIM, font=(FONT, 8))
            else:
                done = b["left"] <= 0
                frac = 1.0 - b["left"] / max(1.0, b["total"])
                for k, cid in enumerate((b["a"], b["b"])):
                    cv.create_image(px + 36 + k * 44, y + 48, image=self.photo("crop_" + cid, 2))
                cv.create_text(px + 128, y + 48, text="\u2192", fill="#8a90a4", font=(FONT, 16, "bold"))
                cv.create_rectangle(px + 146, y + 28, px + 200, y + 72, fill="#10131c", outline="#3a4260")
                if done or b["child"] in g.found or b["child"] in g.codex:
                    cv.create_image(px + 173, y + 50, image=self.photo("crop_" + b["child"], 2))
                else:
                    cv.create_text(px + 173, y + 50, text="?", fill=DIM, font=(FONT, 20, "bold"))
                if done:
                    self.button(cv, x1 - 100, y + 30, x1 - 8, y + 56, "Collect", "collect", slot, True, "#3a6a2a", 9)
                else:
                    cv.create_text(x1 - 54, y + 40, text=self.dur(b["left"] / g.speed(m.pbonus()["garden_speed"])), fill="#ffffff", font=(FONT, 11, "bold"))
                cv.create_rectangle(px + 16, y + 84, x1 - 8, y + 94, fill="#10131c", outline="")
                cv.create_rectangle(px + 16, y + 84, px + 16 + (x1 - 8 - px - 16) * frac, y + 94, fill=sg.TIER_COLORS[sg.tier(b["child"])] if done or b["child"] in g.codex else "#6a7090", outline="")
            y += 112
        y = self.head(cv, px, y + 4, pw, "Pick two seeds", "rare crops take longer")
        seeds = sorted(g.seeds.items(), key=lambda kv: (sg.tier(kv[0]), kv[0]))
        if not seeds:
            cv.create_text(px + 12, y + 8, anchor="w", text="You have no seeds.", fill=DIM, font=(FONT, 9))
            y += 22
        for cid, n in seeds:
            y = self.item_row(cv, px, y, pw, "crop_" + cid, sg.name(cid), "x%d" % n, sg.TIER_COLORS[sg.tier(cid)], ("pick", cid), cid in self.pick,
                              "%s \u00b7 bench time for its seeds %s" % (sg.TIER_NAMES[sg.tier(cid)], self.dur(sg.grow_seconds(cid) * 2)))
        return y + 6

    def panel_shop(self, cv, px, y, pw):
        g = self.g
        x1 = px + pw - 10
        cv.create_image(px + 20, y + 12, image=self.photo("sprout", 1))
        cv.create_text(px + 36, y + 12, anchor="w", text="%s sprouts to spend (sell materials in the bag)" % format(g.sprouts, ","), fill="#b8ffb8", font=(FONT, 9, "bold"))
        y += 30

        def row(icon, name, text, price, kind, arg, can, done=False):
            nonlocal y
            cv.create_rectangle(px + 8, y, x1, y + 48, fill="#1a1f2e", outline="#2a3048")
            cv.create_image(px + 28, y + 24, image=self.photo(icon, 2))
            cv.create_text(px + 52, y + 13, anchor="w", text=name, fill="#ffffff", font=(FONT, 10, "bold"))
            cv.create_text(px + 52, y + 33, anchor="w", text=text, fill=DIM, font=(FONT, 8), width=pw - 170)
            if done:
                cv.create_text(x1 - 12, y + 24, anchor="e", text="\u2713 yours", fill="#7dff8a", font=(FONT, 9, "bold"))
            else:
                self.button(cv, x1 - 92, y + 12, x1 - 6, y + 36, "%d" % price if price is not None else "-", "buy", arg, can and price is not None, "#2d6a3a", 10)
            y += 54
        own = self.owned

        def none_text():
            nonlocal y
            cv.create_text(px + 12, y + 8, anchor="w", text="Nothing here is yours yet.", fill=DIM, font=(FONT, 9))
            y += 22
        y = self.head(cv, px, y, pw, "Seeds", "the ones you hold" if own else "")
        shown = 0
        for t in (1, 2):
            for cid in sg.by_tier(t):
                if not sg.shop_sells(cid):
                    continue
                if own and g.seeds.get(cid, 0) <= 0:
                    continue
                shown += 1
                row("crop_" + cid, sg.name(cid), "%s \u00b7 grows in %s" % (sg.TIER_NAMES[t], self.dur(sg.grow_seconds(cid))), sg.SEED_PRICE[t], None, ("seed", cid),
                    g.sprouts >= sg.SEED_PRICE[t])
        if own and not shown:
            none_text()
        y = self.head(cv, px, y + 6, pw, "Fertilizer", "the ones you hold" if own else "")
        shown = 0
        for fid, nm, price, text in sg.FERTS:
            if own and g.ferts.get(fid, 0) <= 0:
                continue
            shown += 1
            row("fert_" + fid, nm, text, price, "buy", ("fert", fid), g.sprouts >= price)
        if own and not shown:
            none_text()
        y = self.head(cv, px, y + 6, pw, "The garden", "the ones you bought" if own else "")
        shown = 0
        for uid, nm, prices, text in sg.UPGRADES:
            lv = g.levels[uid]
            if own and lv <= 0:
                continue
            shown += 1
            price = g.next_price(uid)
            label = nm + ("  (%d/%d)" % (lv, len(prices)) if len(prices) > 1 else "")
            row("sprout" if uid in ("beds", "sprinkler") else "seed", label, text, price, "buy", ("up", uid), price is not None and g.sprouts >= price, price is None)
        if own and not shown:
            none_text()
        y = self.head(cv, px, y + 6, pw, "Garden skins", "the ones you have" if own else "")
        for sid, nm, price, text in sg.SKINS:
            have = sid in g.skins
            if own and not have:
                continue
            if have:
                cv.create_rectangle(px + 8, y, x1, y + 48, fill="#2a3a5a" if g.skin == sid else "#1a1f2e", outline="#7aa0ff" if g.skin == sid else "#2a3048")
                cv.create_text(px + 16, y + 13, anchor="w", text=nm, fill="#ffffff", font=(FONT, 10, "bold"))
                cv.create_text(px + 16, y + 33, anchor="w", text=text, fill=DIM, font=(FONT, 8), width=pw - 140)
                if g.skin == sid:
                    cv.create_text(x1 - 12, y + 24, anchor="e", text="in use", fill="#7aa0ff", font=(FONT, 9, "bold"))
                else:
                    self.button(cv, x1 - 80, y + 12, x1 - 6, y + 36, "Use", "setskin", sid, True, "#2a3350", 9)
                y += 54
            else:
                cv.create_rectangle(px + 8, y, x1, y + 48, fill="#1a1f2e", outline="#2a3048")
                cv.create_text(px + 16, y + 13, anchor="w", text=nm, fill="#ffffff", font=(FONT, 10, "bold"))
                cv.create_text(px + 16, y + 33, anchor="w", text=text, fill=DIM, font=(FONT, 8), width=pw - 140)
                self.button(cv, x1 - 92, y + 12, x1 - 6, y + 36, "%d" % price, "buy", ("skin", sid), g.sprouts >= price, "#2d6a3a", 10)
                y += 54
        return y + 6

    def panel_heir(self, cv, px, y, pw):
        g = self.g
        y = self.head(cv, px, y, pw, "Heirlooms", "permanent: nothing takes these away")
        x1 = px + pw - 10
        for h in sg.HEIRLOOMS:
            lv = g.heir.get(h[0], 0)
            maxed = lv >= h[2]
            price = None if maxed else sg.heir_price(h[0], lv)
            can = price is not None and g.sprouts >= price
            cv.create_rectangle(px + 8, y, x1, y + 56, fill="#2a2440" if can else "#1a1f2e", outline="#b48cff" if (lv or can) else "#2a3048")
            cv.create_text(px + 16, y + 14, anchor="w", text=h[1], fill="#ffffff", font=(FONT, 10, "bold"))
            cv.create_text(x1 - 98, y + 14, anchor="e", text="%d/%d" % (lv, h[2]), fill="#b48cff" if lv else DIM, font=(FONT, 9, "bold"))
            cv.create_text(px + 16, y + 38, anchor="w", text=sg.heir_text(h[0]), fill=DIM, font=(FONT, 8), width=pw - 140)
            if maxed:
                cv.create_text(x1 - 8, y + 28, anchor="e", text="MAXED", fill="#b48cff", font=(FONT, 9, "bold"))
            else:
                self.button(cv, x1 - 92, y + 18, x1 - 6, y + 42, "%s" % format(price, ","), "heir", h[0], can, "#5a3a8a", 10)
            y += 62
        return y + 6

    def panel_codex(self, cv, px, y, pw):
        g = self.g
        y = self.head(cv, px, y, pw, "Codex", "%d of %d crops seen" % (len(g.codex), len(sg.CROPS)))
        own = self.owned
        needs = {}
        for kind, d in sg.costs().items():
            for ident, mats in d.items():
                for cid in mats:
                    needs[cid] = needs.get(cid, 0) + 1
        x1 = px + pw - 10
        for t in range(1, 7):
            if own and not any(c in g.codex for c in sg.by_tier(t)):
                continue
            cv.create_text(px + 12, y + 8, anchor="w", text="%s  (grows in %s)" % (sg.TIER_NAMES[t], self.dur(sg.grow_seconds(sg.by_tier(t)[0]))), fill=sg.TIER_COLORS[t], font=(FONT, 9, "bold"))
            y += 20
            for cid in sg.by_tier(t):
                seen = cid in g.codex
                if own and not seen:
                    continue
                cv.create_rectangle(px + 8, y, x1, y + 52, fill="#1a1f2e", outline="#2a3048")
                cv.create_image(px + 28, y + 26, image=self.photo("crop_" + cid, 2) if seen else self.gray("crop_" + cid, 2))
                if seen:
                    cv.create_text(px + 52, y + 12, anchor="w", text="%s \u2192 %s" % (sg.name(cid), sg.mat_name(cid)), fill="#ffffff", font=(FONT, 9, "bold"))
                    rec = sg.CHILD_RECIPE.get(cid)
                    if rec is None:
                        how = "Bought as a seed."
                    elif cid in g.found:
                        how = "Recipe: %s + %s" % (sg.name(rec[0]), sg.name(rec[1]))
                    else:
                        how = "Recipe not found yet."
                    cv.create_text(px + 52, y + 28, anchor="w", text=how, fill="#c8ffc8" if cid in g.found else DIM, font=(FONT, 8), width=pw - 80)
                    cv.create_text(px + 52, y + 42, anchor="w", text="Needed for %d thing%s  \u00b7  you have %d" % (needs.get(cid, 0), "" if needs.get(cid, 0) == 1 else "s", g.mats.get(cid, 0)), fill=DIM, font=(FONT, 8))
                else:
                    cv.create_text(px + 52, y + 18, anchor="w", text="???", fill="#6a6f80", font=(FONT, 11, "bold"))
                    cv.create_text(px + 52, y + 36, anchor="w", text="Sold by the trader." if sg.shop_sells(cid) else "Crossbreed to find it.", fill="#555a6a", font=(FONT, 8))
                y += 58
        return y + 6
