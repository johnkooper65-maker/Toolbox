"""The Fishing page of the slot machine shop: a pond with a dock (cast, wait for a bite, set the hook, reel the fish in with a little minigame), and
five tabs: the Pond (with the bag on the right), the Fish tree, the Shop (baits and cosmetics), the Market (stocks and the exchange) and the Codex.
One canvas, redrawn every frame; the clickable boxes are in self.hits. The rules are in slots_fish.py (no Tk there)."""
import math
import random
import time
import tkinter as tk

from PIL import Image, ImageTk

from toolbox_app import slots_fish as sf
from toolbox_app import slots_fish_art as art
from toolbox_app.slots_upgrades import short_number

FONT = "Segoe UI"
BG, PANEL, TXT, DIM, GOLD = "#0b0e14", "#141824", "#e6e8f0", "#8a90a4", "#ffd86b"
TABS = (("pond", "Pond"), ("tree", "Fish tree"), ("asc", "Ascend"), ("shop", "Shop"), ("market", "Market"), ("codex", "Codex"))
TOP = 40
CAST_ANGLE = 0.0


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def coin_text(n):
    n = int(n)
    return format(n, ",") if n < 10 ** 7 else short_number(n)


class FishPage:
    def __init__(self, shop, parent):
        self.shop = shop
        self.frame = tk.Frame(parent, bg=PANEL)
        self.frame._own_bg = True
        self.cv = tk.Canvas(self.frame, bg=BG, highlightthickness=0, takefocus=1)
        self.cv._own_bg = True
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<ButtonPress-1>", self.on_press)
        self.cv.bind("<ButtonRelease-1>", self.on_release)
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<Enter>", lambda e: self.cv.focus_set())
        self.cv.bind("<Leave>", lambda e: setattr(self, "hover", None))
        self.cv.bind("<MouseWheel>", self.on_wheel)
        self.cv.bind("<Button-4>", lambda e: self.scroll_by(-40))
        self.cv.bind("<Button-5>", lambda e: self.scroll_by(40))
        self.cv.bind("<KeyPress-space>", self.on_space)
        self.cv.bind("<KeyRelease-space>", self.on_space_up)
        self.cv.scroll_px = lambda px: self.scroll_by(px)
        self.hits = []
        self.hover = None
        self.tab = "pond"
        self.scroll = 0.0
        self.max_scroll = 0.0
        self.pops = []
        self.parts = []
        self.rnd = random.Random(11)
        self.t0 = time.perf_counter()
        self.msg, self.msg_until = "", 0.0
        self.pcache = {}
        self.sel = "kelp"                                   # the stock that is selected in the market
        self.codex_sel = None
        # the fishing itself
        self.state = "idle"                                 # idle / waiting / bite / reel / card
        self.timer = 0.0
        self.next_fish = None
        self.reel = None
        self.holding = False
        self.card = None                                    # the result of the last catch
        self.lost_text = ""
        self.cast_t = 0.0
        self.swimmers = [self._swimmer(True) for _ in range(7)]
        self.bubbles = [(self.rnd.random(), self.rnd.random(), self.rnd.uniform(.3, 1)) for _ in range(26)]
        self.tick_t = 0.0

    # ---------------------------------------------------------------- small things
    @property
    def m(self):
        return self.shop.app.machine

    @property
    def f(self):
        return self.shop.app.machine.fish

    @property
    def app(self):
        return self.shop.app

    def say(self, text, secs=4.0):
        self.msg, self.msg_until = text, time.perf_counter() + secs

    def scroll_by(self, px):
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + px))

    def on_wheel(self, e):
        self.scroll_by(-40 if e.delta > 0 else 40)

    def pop(self, x, y, text, col):
        self.pops.append({"x": x, "y": y, "text": text, "col": col, "t0": time.perf_counter()})

    def burst(self, x, y, col, n=14):
        for _ in range(n):
            a = self.rnd.uniform(0, 6.283)
            v = self.rnd.uniform(40, 150)
            self.parts.append({"x": x, "y": y, "vx": math.cos(a) * v, "vy": math.sin(a) * v - 70, "life": self.rnd.uniform(.5, 1.1), "col": col,
                               "r": self.rnd.uniform(1.5, 3.2)})

    def sprite(self, fid, scale, mode="color"):
        """The picture of a fish as a Tk image (cached). mode: color / sil (not caught yet) / dim (a swimmer in the background) / flip."""
        k = (fid, scale, mode)
        if k not in self.pcache:
            im = art.render(sf.spec_of(fid))
            if mode in ("flip", "dimflip"):
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            px = im.load()
            if mode in ("sil", "dim", "dimflip"):
                for y in range(im.height):
                    for x in range(im.width):
                        r, g, b, a = px[x, y]
                        if a:
                            px[x, y] = (16, 20, 34, a) if mode == "sil" else (int(r * .45 + 6), int(g * .45 + 24), int(b * .45 + 50), a)
            self.pcache[k] = ImageTk.PhotoImage(im.resize((im.width * scale, im.height * scale), Image.NEAREST))
        return self.pcache[k]

    def icon(self, key, scale=2, state="color"):
        return self.shop.photo(key, scale, state)

    def _swimmer(self, first=False):
        r = self.rnd
        f = self.f if self.shop.app.machine else None
        pool = [x for x in sf.IDS if f and f.caught.get(x, 0) > 0] or list(sf.IN_TIER[1])
        return {"fid": r.choice(pool), "x": r.random() if first else (-0.1 if r.random() < .5 else 1.1), "y": r.uniform(.25, .95), "v": r.uniform(.02, .06),
                "ph": r.random() * 6.28, "sc": 1 if r.random() < .6 else 2}

    # ---------------------------------------------------------------- the fishing
    def pb(self):
        return self.m.fish_pb()

    def can_cast(self):
        return self.state in ("idle", "card")

    def do_cast(self):
        f, app = self.f, self.app
        pb = self.pb()
        self.card = None
        luck = f.luck(pb["fish_luck"])
        self.next_fish = f.roll(luck)
        used = f.cast()
        self.state = "waiting"
        self.timer = f.wait_time(pb["fish_speed"])
        self.cast_t = time.perf_counter()
        app.sfx("cast")
        if used:
            self.say("%s on the hook (%d casts left)." % (sf.BAIT[used][1], f.bait_left))

    def do_hook(self):
        if self.state != "bite":
            return
        self.reel = sf.Reel(self.next_fish, self.f.total("zone"), self.f.total("grip"), self.f.total("calm"), self.rnd, chest=self.m.gacha_chest())
        self.state = "reel"
        self.holding = False
        self.app.sfx("reel")

    def finish_reel(self, res):
        f, app = self.f, self.app
        fid = self.next_fish
        if res == "won":
            got = f.land(fid, None, self.pb())
            f.streak += 1
            f.best_streak = max(f.best_streak, f.streak)
            self.card = got
            self.card["t0"] = time.perf_counter()
            self.state = "card"
            app.sfx("catch")
            col = sf.TIER_COLORS[got["tier"] - 1]
            self.burst(self.geom["bx"], self.geom["wy"], col, 10 + 6 * got["tier"])
            if got["chest"]:
                self.pop(self.geom["bx"], self.geom["wy"] - 90, "Treasure chest! +%s" % coin_text(got["chest"]), "#ffd23f")
            ch = self.reel.chest if self.reel else None
            if ch is not None and ch["got"]:                                  # (the chest of the bar was caught as well: a Wish ticket)
                n = self.m.gacha_chest_found()
                self.pop(self.geom["bx"], self.geom["wy"] - 120, "Wish ticket%s from the chest!" % ("" if n == 1 else "s: x%d" % n), "#ffe08a")
            app.fish_changed()
        else:
            f.streak = 0
            f.escaped += 1
            self.state = "idle"
            self.lost_text = "The %s got away..." % sf.BY_ID[fid][1]
            self.say(self.lost_text)
            app.sfx("lost")
        self.reel = None
        self.holding = False

    # ---------------------------------------------------------------- clicking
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
        if self.app.orb_try(self.cv, e):
            return
        for x0, y0, x1, y1, kind, arg in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                self.act(kind, arg, (x0 + x1) / 2.0, (y0 + y1) / 2.0)
                return
        if self.state == "reel":
            self.holding = True
        elif self.state == "card" and self.tab == "pond":
            self.state = "idle"

    def on_release(self, e):
        self.holding = False

    def on_space(self, e):
        if self.tab != "pond":
            return "break"
        if self.state == "reel":
            self.holding = True
        elif self.state == "bite":
            self.do_hook()
        elif self.can_cast():
            self.do_cast()
        return "break"

    def on_space_up(self, e):
        self.holding = False
        return "break"

    def act(self, kind, arg, cx, cy):
        m, f, app = self.m, self.f, self.app
        pb = self.pb()
        if kind == "tab":
            self.tab, self.scroll = arg, 0.0
            self.holding = False
        elif kind == "cast":
            if self.can_cast():
                self.do_cast()
        elif kind == "hook":
            self.do_hook()
        elif kind == "reelin":
            if self.state == "waiting":
                self.state = "idle"
                self.say("You pulled the line in.")
        elif kind == "sell":
            gain = f.sell(arg)
            if gain:
                app.sfx("sell")
                self.pop(cx, cy, "+%s coins" % coin_text(gain), "#7dffe0")
                app.fish_changed()
        elif kind == "sellall":
            gain = f.sell()
            if gain:
                app.sfx("sell")
                self.pop(cx, cy, "+%s coins" % coin_text(gain), "#7dffe0")
                app.fish_changed()
        elif kind == "bait":
            if f.use_bait(arg):
                app.sfx("tick")
                self.say("%s on the hook for %d casts." % (sf.BAIT[arg][1], f.bait_left))
                app.fish_changed()
            else:
                self.say("There is a bait on the hook already." if f.bait else "You do not have that bait.")
        elif kind == "buy_bait":
            if f.buy_bait(arg):
                app.sfx("buy")
                app.fish_changed()
            else:
                app.sfx("error")
                self.say("Not enough Fish coins.")
        elif kind == "buy_theme":
            if f.buy_theme(arg):
                app.sfx("buy")
                app.fish_changed()
            else:
                app.sfx("error")
                self.say("Not enough Fish coins.")
        elif kind == "set_theme":
            f.theme = arg
            app.fish_changed()
        elif kind == "buy_bobber":
            if f.buy_bobber(arg):
                app.sfx("buy")
                app.fish_changed()
            else:
                app.sfx("error")
                self.say("Not enough Fish coins.")
        elif kind == "set_bobber":
            f.bobber = arg
            app.fish_changed()
        elif kind == "up":
            if f.upgrade(arg):
                app.sfx("up")
                self.burst(cx, cy, sf.BRANCH_COLORS[sf.UP[arg][1]], 12)
                app.fish_changed()
            else:
                app.sfx("error")
                self.say("Not enough Fish coins." if f.coins < f.cost(arg) else "Buy the upgrade before it first.")
        elif kind == "ascend":
            g = f.ascend()
            if g:
                app.sfx("good2")
                self.say("Ascended! +%d Pearls. The tree starts again, and fish sell for 25%% more for good." % g)
                self.burst(cx, cy, "#ffffff", 30)
                app.fish_changed()
                app.achieve_fish() if hasattr(app, "achieve_fish") else None
            else:
                app.sfx("error")
                self.say("Max every upgrade of the Fish tree first.")
        elif kind == "pearl":
            if f.buy_pearl(arg) is None:
                app.sfx("error")
                self.say("Not enough Pearls.")
            else:
                app.sfx("up")
                self.burst(cx, cy, "#ffffff", 12)
                app.fish_changed()
        elif kind == "autosell":
            f.autosell = not f.autosell
            app.sfx("tick")
            app.fish_changed()
        elif kind == "sel":
            self.sel = arg
        elif kind == "buy_stock":
            sid, n = arg
            n = f.max_buy(sid) if n == 0 else n
            cost = f.buy_stock(sid, n) if n > 0 else None
            if cost:
                app.sfx("buy")
                self.pop(cx, cy, "-%s coins" % coin_text(cost), "#ff9a8a")
                app.fish_changed()
            else:
                app.sfx("error")
                self.say("Not enough Fish coins.")
        elif kind == "sell_stock":
            sid, n = arg
            gain = m.fish_sell_stock(sid, None if n == 0 else n)
            if gain is not None:
                app.sfx("sell")
                self.pop(cx, cy, "+%s coins" % coin_text(gain), "#7dffe0")
                app.fish_changed()
            else:
                app.sfx("error")
                self.say("You hold no shares of that.")
        elif kind == "skip":
            n0 = m.skips
            gain = m.time_skip(arg)
            if m.skips > n0:
                app.sfx("up")
                app.achieve("s_skips", m.skips)
                self.say("Skipped %s: +%s credits." % (sf.SKIPS[arg][1], short_number(gain)))
                self.pop(cx, cy, "+%s credits" % short_number(gain), "#ffd86b")
                app.fish_changed()
            else:
                app.sfx("error")
                self.say("Not enough Fish coins.")
        elif kind == "xchg":
            n = f.coins if arg == 0 else arg
            got = m.fish_exchange(n)
            if got:
                app.sfx("coin")
                self.pop(cx, cy, "+%s credits" % short_number(got), "#ffd86b")
                app.fish_changed()
            else:
                app.sfx("error")
                self.say("Not enough Fish coins.")
        elif kind == "codex":
            self.codex_sel = arg

    # ---------------------------------------------------------------- the clock
    def frame_update(self, now, dt):
        f, app = self.f, self.app
        cv = self.cv
        # the state of the fishing
        if self.state == "waiting":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "bite"
                self.timer = f.hook_window()
                app.sfx("bite")
                self.burst(self.geom["bx"], self.geom["wy"], "#ffffff", 8)
        elif self.state == "bite":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "idle"
                f.escaped += 1
                f.streak = 0
                self.say("Too slow: the fish took the bait and left.")
                app.sfx("lost")
        elif self.state == "reel" and self.reel:
            left = dt
            res = None
            while left > 0 and res is None:
                step = min(0.04, left)
                res = self.reel.update(step, self.holding)
                left -= step
            if res:
                self.finish_reel(res)
            else:
                self.tick_t -= dt
                if self.tick_t <= 0 and self.reel.inside:
                    self.tick_t = 0.45
                    app.sfx("bubble")
        for s in self.swimmers:
            s["x"] += s["v"] * dt * (1 if s["ph"] < 3.1 else -1)
        for i, s in enumerate(self.swimmers):
            if s["x"] > 1.2 or s["x"] < -0.2:
                self.swimmers[i] = self._swimmer()
        cv.delete("all")
        self.hits = []
        w, h = max(560, cv.winfo_width()), max(380, cv.winfo_height())
        self.size = (w, h)
        pw = int(max(300, min(410, w * 0.34)))
        sw = w - pw if self.tab == "pond" else w
        self.geom = self.scene_geom(sw, h)
        if self.tab == "pond":
            self.draw_scene(cv, sw, h, now)
            self.draw_reel_ui(cv, sw, h, now)
            self.draw_hud(cv, sw, h)
            self.draw_bag(cv, sw, 0, pw, h)
        else:
            cv.create_rectangle(0, 0, w, h, fill=BG, outline="")
            self.view = (0, TOP, w, h - 4)
            draw = {"tree": self.draw_tree, "asc": self.draw_asc, "shop": self.draw_shop, "market": self.draw_market, "codex": self.draw_codex}[self.tab]
            end = draw(cv, w, h, TOP + 8 - self.scroll)
            self.max_scroll = max(0.0, end - h + self.scroll + 10)
            cv.create_rectangle(0, 0, w, TOP - 1, fill=BG, outline="")
            cv.create_rectangle(0, h - 2, w, h, fill=BG, outline="")
            self.hits = [hh for hh in self.hits if hh[1] >= TOP - 2 and hh[3] <= h]
        self.draw_tabs(cv, w)
        self.draw_effects(cv, dt)
        if time.perf_counter() < self.msg_until:
            cv.create_rectangle(10, h - 30, min(w - 10, 700), h - 8, fill="#0b0e14", outline="#2e3550")
            cv.create_text(18, h - 19, anchor="w", text=self.msg, fill=GOLD, font=(FONT, 10))
        app.draw_orb(cv)

    def button(self, cv, x0, y0, x1, y1, text, kind, arg, enabled=True, col="#2a3350", size=9, fg="#ffffff"):
        hov = enabled and self.hover == (kind, arg)
        cv.create_rectangle(x0, y0, x1, y1, fill=mix(col, "#ffffff", .15) if hov else (col if enabled else "#171a24"), outline="#4a5478" if enabled else "#242836", width=1)
        cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, fill=fg if enabled else "#5a6070", font=(FONT, size, "bold"))
        if enabled:
            self.hits.append((x0, y0, x1, y1, kind, arg))

    def draw_tabs(self, cv, w):
        f = self.f
        cv.create_rectangle(0, 0, w, TOP - 2, fill=PANEL, outline="")
        x = 8
        for key, text in TABS:
            tw = 18 + 8 * len(text)
            self.button(cv, x, 6, x + tw, TOP - 8, text, "tab", key, True, "#2f5f8a" if self.tab == key else "#232a3e", 10)
            x += tw + 4
        cv.create_image(w - 206, 18, image=self.icon("fcoin", 1))
        cv.create_text(w - 192, 18, anchor="w", text="%s Fish coins" % coin_text(f.coins), fill="#7dffe0", font=(FONT, 12, "bold"))

    # ---------------------------------------------------------------- the scene
    def scene_geom(self, sw, h):
        wy = TOP + (h - TOP) * 0.34
        return {"sw": sw, "h": h, "wy": wy, "bx": sw * 0.52, "dock_x": sw * 0.04, "dx1": sw * 0.30}

    def theme(self):
        return sf.THEME[self.f.theme]

    def draw_scene(self, cv, sw, h, t):
        """The pond (36.3, restyled): a glowing sky with drifting clouds, layered mountains and a pine shore with a lighthouse, a water that shimmers under the
        sun (or the moon), a little sailboat, gulls, a lamp-lit dock with a bucket and a tackle box, and the angler."""
        th = self.theme()
        g = self.geom
        wy = g["wy"]
        key = self.f.theme
        night = key in ("night", "aurora", "cosmos")
        bright = key not in ("night", "aurora", "cosmos", "lava", "storm")
        # the sky
        n = 30
        for i in range(n):
            cv.create_rectangle(0, TOP + (wy - TOP) * i / n, sw, TOP + (wy - TOP) * (i + 1) / n + 1, fill=mix(th[3], th[4], (i / float(n - 1)) ** 1.3), outline="")
        for k in range(46 if night else 0):
            sx, sy = (k * 97 % 100) / 100.0 * sw, TOP + ((k * 53) % 100) / 100.0 * (wy - TOP) * .8
            tw = (int(t * 2 + k) % 5)
            if tw:
                big = 2 if k % 7 else 3
                cv.create_rectangle(sx, sy, sx + big, sy + big, fill="#ffffff" if tw > 1 else "#9ab0ff", outline="")
        if key == "aurora":
            for k in range(5):
                x0 = sw * (0.1 + 0.18 * k) + math.sin(t * .7 + k) * 30
                cv.create_polygon(x0, TOP + 10, x0 + 70, TOP + 10, x0 + 40 + math.sin(t + k) * 25, wy - 20, x0 - 20, wy - 20, fill=mix("#3affb0", "#a04aff", k / 4.0), stipple="gray25", outline="")
        # the sun or the moon with its glow
        cx, cy = sw * .78, TOP + 44 + (14 if key in ("sunset", "coral") else 0)
        body = "#f4f4ff" if night else ("#ffb04a" if key == "sunset" else "#fff4a0")
        if key not in ("lava", "storm"):
            for r, k in ((58, .10), (44, .16), (32, .26)):
                cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=mix(th[4], body, k), outline="")
            cv.create_oval(cx - 20, cy - 20, cx + 20, cy + 20, fill=body, outline="")
            if night:
                cv.create_oval(cx - 12, cy - 22, cx + 24, cy + 14, fill=mix(th[3], th[4], .3), outline="")           # a crescent
        if bright or key == "storm":
            cl = mix(th[4], "#ffffff", .75) if bright else mix(th[3], "#000000", .25)
            for k in range(5 if key != "storm" else 7):
                x = ((k * 211 + t * (7 + k * 2)) % (sw + 160)) - 80
                y = TOP + 18 + (k * 37) % 70
                for dx, dy, r in ((0, 0, 17), (20, -7, 20), (42, 0, 16), (21, 5, 18)):
                    cv.create_oval(x + dx - r, y + dy - r * .55, x + dx + r, y + dy + r * .55, fill=cl, outline="")
        # mountains, a pine shore and a lighthouse
        far = mix(th[4], th[5], .35)
        near = mix(th[3], th[6], .45) if not night else mix(th[4], "#000000", .55)
        for layer, (col, amp, seed) in enumerate(((far, 50, 3), (near, 30, 7))):
            pts = [0, wy]
            for k in range(0, int(sw // 40) + 2):
                px = k * 40
                py = wy - 12 - amp * (0.35 + 0.65 * abs(math.sin(k * 1.7 + seed))) * (1.0 if layer == 0 else .7)
                pts += [px, py]
            pts += [sw + 40, wy]
            cv.create_polygon(*pts, fill=col, outline="")
        shore = mix(near, "#000000", .25)
        for k in range(int(sw // 17)):
            px = k * 17 + (k * 5 % 7)
            if px < sw * .30 or (k % 3) == 0:
                hh = 12 + (k * 7) % 10
                cv.create_polygon(px, wy - 2, px + 7, wy - 2 - hh, px + 14, wy - 2, fill=shore, outline="")
        if key not in ("lava", "cosmos", "candy"):
            lx = sw * .86
            cv.create_polygon(lx - 7, wy - 2, lx - 4, wy - 44, lx + 4, wy - 44, lx + 7, wy - 2, fill="#e8e8e8", outline="")
            cv.create_rectangle(lx - 6, wy - 28, lx + 6, wy - 20, fill="#d04a3a", outline="")
            cv.create_rectangle(lx - 5, wy - 52, lx + 5, wy - 44, fill="#ffe27a" if int(t * 1.5) % 2 or not night else "#8a7a3a", outline="")
            cv.create_polygon(lx - 6, wy - 52, lx, wy - 60, lx + 6, wy - 52, fill="#d04a3a", outline="")
            if night:
                bl = 120 + 40 * math.sin(t * 1.5)
                cv.create_polygon(lx, wy - 48, lx - bl, wy - 70, lx - bl, wy - 36, fill=mix(th[4], "#ffe27a", .2), outline="", stipple="gray25")
        # the water
        n = 30
        for i in range(n):
            cv.create_rectangle(0, wy + (h - wy) * i / n, sw, wy + (h - wy) * (i + 1) / n + 1, fill=mix(th[5], th[6], (i / float(n - 1)) ** .9), outline="")
        if key not in ("lava", "storm"):                                                  # the glitter of the sun on the water
            for i in range(14):
                y = wy + 6 + i * (h - wy) * .035
                wdt = (6 + i * 3.5) * (0.6 + 0.4 * math.sin(t * 2.0 + i * 1.7))
                cv.create_rectangle(cx - wdt, y, cx + wdt, y + 2, fill=mix(th[5], body, .55 - i * .03), outline="")
        for row in range(4):                                                              # the waves
            col = mix(th[5], "#ffffff", .16 + row * .07)
            pts = []
            y0 = wy + 8 + row * (h - wy) * .06
            for xk in range(0, int(sw) + 14, 14):
                pts += [xk, y0 + math.sin(t * 1.4 + xk * .035 + row * 1.9) * (2 + row)]
            cv.create_line(*pts, fill=col, width=2, smooth=True)
        if key not in ("lava", "cosmos"):                                                  # a sailboat far away
            bx = ((t * 6 + 180) % (sw + 120)) - 60
            by = wy + 5 + math.sin(t * 1.3) * 1.5
            cv.create_polygon(bx - 10, by, bx + 12, by, bx + 8, by + 5, bx - 7, by + 5, fill="#5a3a22", outline="")
            cv.create_polygon(bx, by - 2, bx, by - 22, bx + 10, by - 2, fill="#f4f4f4", outline="")
            cv.create_polygon(bx - 1, by - 2, bx - 1, by - 15, bx - 8, by - 2, fill="#d8d8e8", outline="")
        if bright:                                                                         # gulls
            for k in range(3):
                gx = ((t * (22 + k * 5) + k * 260) % (sw + 80)) - 40
                gy = TOP + 40 + k * 22 + math.sin(t * 1.1 + k) * 6
                fl = math.sin(t * 7 + k * 2) * 4
                cv.create_line(gx - 7, gy + fl, gx, gy, gx + 7, gy + fl, fill="#f0f0f0", width=2, smooth=True)
        if key == "storm":
            for k in range(60):
                rx = ((k * 41 + t * 260) % (sw + 60)) - 30
                ry = TOP + ((k * 29 + t * 520) % (h - TOP))
                cv.create_line(rx, ry, rx - 5, ry + 12, fill="#9ab0c8")
            if int(t * 1.3) % 9 == 0 and (t * 1.3) % 1 < .12:
                cv.create_rectangle(0, TOP, sw, wy, fill="#e8f0ff", outline="", stipple="gray50")
        if key == "sakura":
            for k in range(26):
                px = ((k * 67 + t * 12 + math.sin(t + k) * 12) % (sw + 20)) - 10
                py = TOP + ((k * 43 + t * (18 + k % 5)) % (h - TOP - 20))
                cv.create_oval(px, py, px + 6, py + 4, fill="#ffc0d8", outline="")
        for s in self.swimmers:                                                        # fish in the background
            x = s["x"] * sw
            y = wy + 30 + s["y"] * (h - wy - 60) + math.sin(t * 1.3 + s["ph"]) * 5
            cv.create_image(x, y, image=self.sprite(s["fid"], s["sc"], "dim" if s["ph"] < 3.1 else "dimflip"))
        for bxn, byn, sp in self.bubbles:
            by = wy + (h - wy) * ((byn - t * .05 * sp) % 1.0)
            bx = bxn * sw + math.sin(t + bxn * 9) * 4
            r = 1.5 + sp * 1.5
            cv.create_oval(bx - r, by - r, bx + r, by + r, outline=mix(th[5], "#ffffff", .6), fill=mix(th[5], "#ffffff", .2))
        # the dock: a lit lamp post, planks, posts with ropes, a bucket and a tackle box
        dx1 = g["dx1"]
        wood = th[7]
        for px in (dx1 - 12, dx1 * .55, 14):
            cv.create_rectangle(px, wy - 2, px + 9, wy + 64, fill=mix(wood, "#000000", .55), outline="")
            cv.create_rectangle(px, wy - 2, px + 3, wy + 64, fill=mix(wood, "#000000", .4), outline="")
            cv.create_line(px - 2, wy + 12, px + 11, wy + 16, fill="#d8c8a0", width=2)
        cv.create_rectangle(0, wy - 16, dx1 + 6, wy - 9, fill=mix(wood, "#ffffff", .15), outline="")      # the top of the planks
        cv.create_rectangle(0, wy - 9, dx1 + 6, wy + 2, fill=wood, outline="")                           # the front
        for k in range(int(dx1 // 26) + 2):
            cv.create_line(k * 26, wy - 16, k * 26, wy - 9, fill=mix(wood, "#000000", .5))
            cv.create_line(k * 26 + 9, wy - 9, k * 26 + 9, wy + 2, fill=mix(wood, "#000000", .35))
        lx = dx1 * .3
        cv.create_rectangle(lx - 1, wy - 62, lx + 2, wy - 16, fill="#2a2a32", outline="")
        cv.create_rectangle(lx - 6, wy - 74, lx + 7, wy - 62, fill="#ffe27a" if night or key in ("storm", "sunset", "lava") else "#c8b878", outline="#2a2a32", width=2)
        if night or key in ("storm", "sunset", "lava"):
            for r, k in ((30, .08), (20, .14)):
                cv.create_oval(lx - r, wy - 68 - r, lx + r, wy - 68 + r, fill=mix(th[4], "#ffe27a", k), outline="", stipple="gray50")
        bkx = dx1 * .08
        cv.create_polygon(bkx, wy - 16, bkx + 22, wy - 16, bkx + 19, wy - 34, bkx + 3, wy - 34, fill="#8a8a96", outline="#4a4a56")        # a bucket
        cv.create_oval(bkx + 3, wy - 37, bkx + 19, wy - 31, fill="#2a3a4a", outline="#4a4a56")
        cv.create_rectangle(bkx + 30, wy - 28, bkx + 62, wy - 16, fill="#c8483a", outline="#5a1a12", width=2)                           # a tackle box
        cv.create_rectangle(bkx + 42, wy - 31, bkx + 50, wy - 28, fill="#5a1a12", outline="")
        tip = self.draw_angler(cv, dx1 * .62, wy - 16, t)
        self.draw_line(cv, tip, t)

    def draw_angler(self, cv, x, y, t):
        """The angler: boots, trousers, a jacket and scarf, a face, a hat with a brim, and a bendy rod with a reel (the rod bends while you reel)."""
        u = 4
        R = lambda gx, gy, w, hh, col: cv.create_rectangle(x + gx * u, y + gy * u, x + (gx + w) * u, y + (gy + hh) * u, fill=col, outline="")
        sway = math.sin(t * 1.6) * 0.5 if self.state in ("idle", "card", "waiting") else 0.0
        cv.create_oval(x - 14, y - 3, x + 18, y + 3, fill=mix(self.theme()[7], "#000000", .35), outline="")                 # the shadow
        R(-2, -2, 2, 2, "#2a2018"); R(0, -2, 2, 2, "#2a2018")                                         # boots
        R(-2, -5, 2, 3, "#3a4a7a"); R(0, -5, 2, 3, "#34436e")                                         # trousers
        R(-3, -10, 6, 5, "#d86a2a"); R(-3, -10, 6, 1, "#f08a4a"); R(-3, -6, 6, 1, "#a8481a")          # the jacket
        R(-1, -10, 2, 5, "#e8c8a0"); R(-3, -11, 6, 1, "#f4e8d0")                                      # the front and the scarf
        R(-4, -9, 1, 4, "#c85a20")                                                                    # the back arm
        R(-2, -15, 4, 4, "#e8b890"); R(0, -14, 1, 1, "#2a2a2a"); R(-1, -12, 2, 1, "#b8604a")           # the face: an eye and a smile
        R(-4, -17, 8, 2, "#c8483a"); R(-3, -18, 6, 1, "#d85a4a"); R(-5, -16, 10, 1, "#a8382a")          # the hat and its brim
        R(2, -13, 1, 3, "#e8b890")                                                                    # (a nose that sticks out)
        hx, hy = x + 3 * u, y - 8 * u
        R(1, -9, 3, 1, "#d86a2a")                                                                     # the arm that holds the rod
        ex, ey = hx + 4, hy - 2
        tipx, tipy = ex + 74 + sway * 2, ey - 62 + (math.sin(t * 2) * 1.5 if self.state == "waiting" else 0)
        bend = 0.0
        if self.state == "reel":
            tipy += 8 + math.sin(t * 14) * 3
            bend = 18
        elif self.state == "bite":
            tipy += 10 + math.sin(t * 30) * 4
            bend = 26
        mx, my = (ex + tipx) / 2 + bend * .4, (ey + tipy) / 2 + bend * .5
        cv.create_line(ex - 8, ey + 5, ex, ey, mx, my, tipx, tipy, fill="#7a4a22", width=4, smooth=True)
        cv.create_line(ex, ey, mx, my, tipx, tipy, fill="#a86a30", width=2, smooth=True)
        cv.create_oval(ex + 2, ey - 2, ex + 12, ey + 8, fill="#c8c8d4", outline="#4a4a56", width=2)                         # the reel
        cv.create_line(ex + 7, ey + 3, ex + 7 + math.cos(t * (18 if self.state == "reel" else 1)) * 4, ey + 3 + math.sin(t * (18 if self.state == "reel" else 1)) * 4, fill="#4a4a56", width=2)
        for q in (.45, .7, .9):                                                          # the rings the line goes through
            qx = ex + (tipx - ex) * q + bend * .4 * math.sin(q * math.pi) * .8
            qy = ey + (tipy - ey) * q + bend * .5 * math.sin(q * math.pi) * .8
            cv.create_oval(qx - 2, qy - 2, qx + 2, qy + 2, outline="#e8e8f0")
        return tipx, tipy

    def draw_line(self, cv, tip, t):
        g = self.geom
        wy, bx = g["wy"], g["bx"]
        b = self.f.bobber
        c1, c2 = sf.BOBBER[b][3], sf.BOBBER[b][4]
        bob = math.sin(t * 2.2) * 2
        if self.state == "idle" or self.state == "card":
            bx = tip[0] + 6
            by = tip[1] + 34
            cv.create_line(tip[0], tip[1], bx, by, fill="#e8e8f0")
            self.draw_bobber(cv, bx, by, c1, c2, False)
            return
        if self.state == "bite":
            bob = 8 + math.sin(t * 26) * 4
        elif self.state == "reel":
            bob = math.sin(t * 13) * 5
        by = wy + 2 + bob
        # a line that sags
        pts = []
        for i in range(13):
            u = i / 12.0
            pts += [tip[0] + (bx - tip[0]) * u, tip[1] + (by - tip[1]) * u + math.sin(u * math.pi) * 22]
        cv.create_line(*pts, fill="#e8e8f0")
        self.draw_bobber(cv, bx, by, c1, c2, True)
        if self.state in ("waiting", "bite"):
            for k in range(2):                                                          # rings in the water
                r = ((t * 0.7 + k * 0.5) % 1.0) * 26
                cv.create_oval(bx - r, wy + 4 - r * .25, bx + r, wy + 4 + r * .25, outline=mix("#ffffff", "#2a8ad0", (r / 26.0)), width=1)
        if self.state == "bite":
            fid = self.next_fish
            cv.create_image(bx + 40 + math.sin(t * 8) * 6, wy + 60, image=self.sprite(fid, 3, "sil"))
            cv.create_text(bx, wy - 50, text="!", fill="#ffffff", font=(FONT, 34, "bold"))

    def draw_bobber(self, cv, x, y, c1, c2, in_water):
        s = 5
        cv.create_rectangle(x - s, y - s * 2, x + s, y - s * .3, fill=c1, outline="#000000")
        cv.create_rectangle(x - s, y - s * .3, x + s, y + s * (0.2 if in_water else 1.6), fill=c2, outline="#000000")
        cv.create_rectangle(x - 1, y - s * 3, x + 1, y - s * 2, fill="#e8e8f0", outline="")

    def draw_reel_ui(self, cv, sw, h, t):
        g = self.geom
        if self.state == "reel" and self.reel:
            r = self.reel
            bx0, bx1 = sw * 0.66, sw * 0.66 + 78
            y0, y1 = TOP + 64, h - 96
            cv.create_rectangle(bx0 - 8, y0 - 8, bx1 + 34, y1 + 8, fill="#06101e", outline="#4a5478", width=2)
            n = 28
            for i in range(n):
                cv.create_rectangle(bx0, y0 + (y1 - y0) * i / n, bx1, y0 + (y1 - y0) * (i + 1) / n + 1, fill=mix("#0c3a78", "#06203a", i / float(n)), outline="")
            for i in range(11):
                cv.create_line(bx0, y0 + (y1 - y0) * i / 10.0, bx0 + 8, y0 + (y1 - y0) * i / 10.0, fill="#2a4a78")
            cy0 = y1 - (r.pos + r.size) * (y1 - y0)
            cy1 = y1 - r.pos * (y1 - y0)
            on = r.inside
            cv.create_rectangle(bx0 + 2, cy0, bx1 - 2, cy1, fill="#1f7a40" if on else "#7a4a20", outline="")
            cv.create_rectangle(bx0 + 2, cy0, bx1 - 2, cy1, outline="#ffffff" if on else "#ffd0a0", width=2)
            ch = r.chest
            if ch is not None and ch["shown"] and not ch["got"] and not ch.get("gone"):                 # the treasure of the bar: a Wish ticket, with its own meter
                chy = y1 - ch["pos"] * (y1 - y0)
                cv.create_image(bx0 + 16, chy, image=self.icon("chest", 2))
                cv.create_rectangle(bx0 + 30, chy - 5, bx0 + 72, chy + 5, fill="#10131c", outline="#ffd23f")
                cv.create_rectangle(bx0 + 31, chy - 4, bx0 + 31 + 40 * ch["fill"], chy + 4, fill="#ffd23f", outline="")
            fy = y1 - r.fish * (y1 - y0)
            cv.create_image((bx0 + bx1) / 2, fy, image=self.sprite(r.fid, 2))
            px0, px1 = bx1 + 10, bx1 + 24
            cv.create_rectangle(px0, y0, px1, y1, fill="#10131c", outline="#4a5478")
            segs = 20
            for q in range(int(r.progress * segs)):
                sy1 = y1 - (y1 - y0) * q / segs
                cv.create_rectangle(px0 + 2, sy1 - (y1 - y0) / segs + 1, px1 - 2, sy1 - 1, fill=sf.TIER_COLORS[sf.tier_of(r.fid) - 1], outline="")
            cv.create_text((bx0 + bx1) / 2, y1 + 22, text="Hold the mouse button or Space to lift the green bar", fill="#ffffff", font=(FONT, 9, "bold"))
            # the hooked fish struggles at the line
            cv.create_image(g["bx"] + math.sin(t * 7) * 10, g["wy"] + 70 + math.sin(t * 5) * 8, image=self.sprite(r.fid, 3))
        # the card of a catch
        if self.state == "card" and self.card:
            c = self.card
            fid = c["fish"]
            cx, cy = sw * .5, TOP + (h - TOP) * .52
            cw, ch = 340, 300
            col = sf.TIER_COLORS[c["tier"] - 1]
            age = time.perf_counter() - c["t0"]
            cv.create_rectangle(cx - cw / 2 - 3, cy - ch / 2 - 3, cx + cw / 2 + 3, cy + ch / 2 + 3, fill=col, outline="")
            cv.create_rectangle(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2, fill="#0e1424", outline="")
            cv.create_text(cx, cy - ch / 2 + 20, text=("NEW!  " if c["new"] else "") + sf.TIERS[c["tier"] - 1].upper(), fill=col, font=(FONT, 11, "bold"))
            bob = int(math.sin(age * 4) * 3)
            cv.create_image(cx, cy - 58 + bob, image=self.sprite(fid, 5))
            cv.create_text(cx, cy + 14, text=sf.BY_ID[fid][1] + ("  x2" if c["double"] else ""), fill="#ffffff", font=(FONT, 14, "bold"))
            cv.create_text(cx, cy + 40, text=sf.BY_ID[fid][9], fill=DIM, font=(FONT, 8), width=cw - 30)
            cv.create_text(cx, cy + 70, text="Size x%.2f%s   Worth %s Fish coins" % (c["size"], "  NEW RECORD" if c["record"] and not c["new"] else "", coin_text(c["value"])),
                           fill="#7dffe0", font=(FONT, 10, "bold"))
            if c["chest"]:
                cv.create_text(cx, cy + 90, text="Treasure chest: +%s Fish coins!" % coin_text(c["chest"]), fill="#ffd23f", font=(FONT, 10, "bold"))
            self.button(cv, cx - 70, cy + ch / 2 - 30, cx + 70, cy + ch / 2 - 6, "Cast again", "cast", None, True, "#2f5f8a", 10)

    def draw_hud(self, cv, sw, h):
        f = self.f
        g = self.geom
        # the big button
        cx, by = sw * 0.5, h - 70
        if self.state == "idle":
            self.button(cv, cx - 90, by - 22, cx + 90, by + 22, "Cast  (Space)", "cast", None, True, "#2f7a4a", 13)
        elif self.state == "waiting":
            self.button(cv, cx - 90, by - 22, cx + 90, by + 22, "Waiting for a bite...", "reelin", None, True, "#2a3350", 11)
        elif self.state == "bite":
            flash = int(time.perf_counter() * 6) % 2
            self.button(cv, cx - 110, by - 26, cx + 110, by + 26, "HOOK IT!  (Space)", "hook", None, True, "#d0402a" if flash else "#a02a1a", 15)
            left = max(0.0, self.timer / max(0.1, f.hook_window()))
            cv.create_rectangle(cx - 110, by + 30, cx + 110, by + 36, fill="#10131c", outline="")
            cv.create_rectangle(cx - 110, by + 30, cx - 110 + 220 * left, by + 36, fill="#ffd23f", outline="")
        # what is on the hook
        bits = []
        if f.bait and f.bait_left > 0:
            bits.append("Bait: %s (%d left)" % (sf.BAIT[f.bait][1], f.bait_left))
        pb = self.pb()
        bits.append("Luck +%d%%" % round(f.luck(pb["fish_luck"]) * 100))
        if f.auto_level():
            bits.append("Auto-fisher: a fish every %ds" % round(f.auto_gap(pb["fish_auto"])))
        cv.create_rectangle(8, TOP + 6, 440, TOP + 30, fill="#0b2038", outline="#2e3550")
        cv.create_text(14, TOP + 18, anchor="w", text="   ".join(bits), fill="#ffffff", font=(FONT, 9, "bold"))
        cv.create_text(14, TOP + 44, anchor="w", text="Fish caught: %d   Streak: %d (best %d)   Escaped: %d" % (f.fish_total, f.streak, f.best_streak, f.escaped),
                       fill="#ffffff", font=(FONT, 9, "bold"))

    # ---------------------------------------------------------------- the bag (on the right of the pond)
    def draw_bag(self, cv, px, py, pw, h):
        f = self.f
        cv.create_rectangle(px, TOP - 2, px + pw, h, fill=PANEL, outline="#2e3550")
        y = TOP + 6
        cv.create_text(px + 12, y + 8, anchor="w", text="Bag", fill=GOLD, font=(FONT, 12, "bold"))
        n, val = f.sellable()
        self.button(cv, px + pw - 190, y, px + pw - 10, y + 26, "Sell all  (%d fish, %s)" % (n, coin_text(val)), "sellall", None, n > 0, "#2d6a6a", 9)
        y += 36
        BCOLS = 3
        BROWS = (len(sf.BAITS) + BCOLS - 1) // BCOLS
        top, bottom = y, h - (36 + BROWS * 52 + 4)
        cv.create_rectangle(px + 6, top, px + pw - 6, bottom, fill="#0f1320", outline="#232a3e")
        rows = sorted(f.bag.items(), key=lambda kv: (-sf.tier_of(kv[0]), kv[0]))
        yy = top + 4 - self.scroll
        if not rows:
            cv.create_text(px + pw / 2, top + 40, text="Your bag is empty. Cast the line!", fill=DIM, font=(FONT, 10))
        for fid, (cnt, tot) in rows:
            if yy + 54 >= top and yy <= bottom:
                col = sf.TIER_COLORS[sf.tier_of(fid) - 1]
                cv.create_rectangle(px + 10, yy, px + pw - 10, yy + 50, fill="#171c2c", outline=col)
                cv.create_image(px + 44, yy + 25, image=self.sprite(fid, 2))
                cv.create_text(px + 84, yy + 16, anchor="w", text="%s  x%d" % (sf.BY_ID[fid][1], cnt), fill="#ffffff", font=(FONT, 9, "bold"))
                cv.create_text(px + 84, yy + 35, anchor="w", text="%s  \u00b7  %s coins" % (sf.TIERS[sf.tier_of(fid) - 1], coin_text(tot)), fill=col, font=(FONT, 8))
                if yy >= top - 2 and yy + 50 <= bottom + 2:
                    self.button(cv, px + pw - 70, yy + 12, px + pw - 14, yy + 38, "Sell", "sell", fid, True, "#2d5a6a", 9)
            yy += 56
        self.max_scroll = max(0.0, yy - bottom + self.scroll + 4)
        cv.create_rectangle(px + 6, top - 40, px + pw - 6, top - 1, fill=PANEL, outline="")
        cv.create_rectangle(px + 6, bottom + 1, px + pw - 6, h, fill=PANEL, outline="")
        cv.create_text(px + 12, y - 28 + 8, anchor="w", text="Bag (Sell all keeps Epic+)", fill=GOLD, font=(FONT, 10, "bold"))
        self.button(cv, px + pw - 190, y - 36, px + pw - 10, y - 10, "Sell all  (%d fish, %s)" % (n, coin_text(val)), "sellall", None, n > 0, "#2d6a6a", 9)
        # the baits
        by = bottom + 8
        cv.create_text(px + 12, by + 6, anchor="w", text="Baits (click to put one on the hook)", fill=GOLD, font=(FONT, 9, "bold"))
        bw = (pw - 20) / float(BCOLS)
        for k, b in enumerate(sf.BAITS):
            x0 = px + 10 + (k % BCOLS) * bw
            y0 = by + 16 + (k // BCOLS) * 52
            have = f.baits.get(b[0], 0)
            on = f.bait == b[0]
            cv.create_rectangle(x0, y0, x0 + bw - 4, y0 + 48, fill="#2a3a5a" if on else "#171c2c", outline="#6a7aa8" if on else "#2e3550")
            cv.create_image(x0 + 22, y0 + 24, image=self.icon("bait_" + b[0], 2, "color" if have or on else "locked"))
            cv.create_text(x0 + 44, y0 + 16, anchor="w", text=b[1], fill="#ffffff" if have else "#6a7080", font=(FONT, 7, "bold"))
            cv.create_text(x0 + 44, y0 + 34, anchor="w", text=("x%d" % have) if have else "none", fill="#7dffe0" if have else "#5a6070", font=(FONT, 8, "bold"))
            if have and not (f.bait and f.bait_left > 0):
                self.hits.append((x0, y0, x0 + bw - 4, y0 + 48, "bait", b[0]))

    # ---------------------------------------------------------------- the tree of upgrades
    def draw_tree(self, cv, w, h, y):
        f = self.f
        cv.create_text(14, y + 4, anchor="w", text="Fish tree: spend Fish coins. Every card has levels; the next ones open when the one before has enough levels.", fill=GOLD, font=(FONT, 10, "bold"))
        y += 24
        n = len(sf.BRANCHES)
        cw = (w - 20) / float(n)
        ch = 96
        cards = {}
        for ci, br in enumerate(sf.BRANCHES):
            x0 = 10 + ci * cw
            col = sf.BRANCH_COLORS[br]
            cv.create_rectangle(x0 + 2, y, x0 + cw - 6, y + 22, fill=mix(col, "#000000", .55), outline=col)
            cv.create_text(x0 + cw / 2 - 2, y + 11, text=br.upper(), fill="#ffffff", font=(FONT, 10, "bold"))
        y += 30
        for u in sf.UPGRADES:
            ci = sf.BRANCHES.index(u[1])
            x0 = 10 + ci * cw + 4
            y0 = y + u[2] * (ch + 22)
            cards[u[0]] = (x0, y0, x0 + cw - 12, y0 + ch)
        for u in sf.UPGRADES:                                                              # the lines first
            if u[9]:
                a, b = cards[u[9][0]], cards[u[0]]
                col = sf.BRANCH_COLORS[u[1]]
                ok = f.lv(u[9][0]) >= u[9][1]
                cv.create_line((a[0] + a[2]) / 2, a[3], (b[0] + b[2]) / 2, b[1], fill=col if ok else "#3a4058", width=3)
        for u in sf.UPGRADES:
            x0, y0, x1, y1 = cards[u[0]]
            lv = f.lv(u[0])
            col = sf.BRANCH_COLORS[u[1]]
            req_ok = u[9] is None or f.lv(u[9][0]) >= u[9][1]
            maxed = lv >= u[6]
            cost = f.cost(u[0])
            can = f.can_upgrade(u[0])
            hov = self.hover == ("up", u[0])
            body = "#1c2438" if req_ok else "#12151f"
            if can:
                body = mix(body, col, .22 if not hov else .34)
            cv.create_rectangle(x0, y0, x1, y1, fill=body, outline=col if (req_ok and (can or maxed)) else "#3a4058", width=2 if can else 1)
            cv.create_text(x0 + 8, y0 + 12, anchor="w", text=u[3], fill="#ffffff" if req_ok else "#6a7080", font=(FONT, 10, "bold"))
            cv.create_text(x1 - 8, y0 + 12, anchor="e", text="%d/%d" % (lv, u[6]), fill=col if lv else "#6a7080", font=(FONT, 9, "bold"))
            text = sf.up_text(u[0], max(1, lv or 1))
            if not req_ok:
                r = sf.UP[u[9][0]]
                text = "Needs %s level %d." % (r[3], u[9][1])
            cv.create_text(x0 + 8, y0 + 40, anchor="w", text=text, fill="#c8d0e0" if req_ok else "#6a7080", font=(FONT, 8), width=x1 - x0 - 14)
            for q in range(u[6]):                                                           # the level pips
                px = x0 + 8 + q * min(14, (x1 - x0 - 16) / float(u[6]))
                cv.create_rectangle(px, y1 - 30, px + 7, y1 - 24, fill=col if q < lv else "#2a3040", outline="")
            if maxed:
                cv.create_text((x0 + x1) / 2, y1 - 11, text="MAXED", fill=col, font=(FONT, 9, "bold"))
            elif req_ok:
                self.button(cv, x0 + 6, y1 - 21, x1 - 6, y1 - 3, "Buy  \u00b7  %s coins" % coin_text(cost), "up", u[0], can, "#2d5a6a", 8)
        return y + sf.TREE_ROWS * (ch + 22) + 10

    # ---------------------------------------------------------------- the Ascension
    def draw_asc(self, cv, w, h, y):
        f = self.f
        have, total = f.tree_progress()
        cv.create_text(14, y + 4, anchor="w", text="Ascension: max every upgrade of the Fish tree, then start it again for Pearls and a permanent bonus.", fill=GOLD, font=(FONT, 11, "bold"))
        y += 26
        cv.create_rectangle(10, y, w - 10, y + 92, fill="#12202e", outline="#2e5a7a")
        cv.create_text(22, y + 16, anchor="w", text="Ascensions: %d      Pearls: %d      Fish sell for %d%% more because of them" % (f.asc, f.pearls, round(sf.ASC_PRICE_BONUS * f.asc * 100)),
                       fill="#ffffff", font=(FONT, 10, "bold"))
        frac = have / float(max(1, total))
        cv.create_rectangle(22, y + 34, w - 160, y + 50, fill="#0b0e14", outline="#2e3550")
        cv.create_rectangle(22, y + 34, 22 + (w - 182) * frac, y + 50, fill="#4aa3ff", outline="")
        cv.create_text(22, y + 66, anchor="w", text="Tree: %d of %d levels bought.  The next Ascension gives %d Pearls." % (have, total, f.pearl_gain()), fill="#c8d0e0", font=(FONT, 9))
        can = f.can_ascend()
        self.button(cv, w - 150, y + 26, w - 18, y + 62, "ASCEND" if can else "Not ready", "ascend", None, can, "#3a7a4a", 11)
        if f.lv("auto5") > 0:
            self.button(cv, w - 270, y + 66, w - 18, y + 86, "Auto-seller: " + ("ON" if f.autosell else "OFF"), "autosell", None, True, "#2d5a6a" if f.autosell else "#5a2a2a", 8)
        y += 104
        cv.create_text(14, y + 4, anchor="w", text="Pearl shop (Pearls are never lost)", fill=GOLD, font=(FONT, 11, "bold"))
        y += 22
        per = max(1, int((w - 20) // 330))
        cw = (w - 20) / float(per) - 8
        for k, pr in enumerate(sf.PEARLS):
            x0 = 10 + (k % per) * (cw + 8)
            y0 = y + (k // per) * 70
            lv = f.pearl_lv.get(pr[0], 0)
            maxed = lv >= pr[2]
            price = None if maxed else sf.pearl_price(pr[0], lv)
            can = price is not None and f.pearls >= price
            cv.create_rectangle(x0, y0, x0 + cw, y0 + 64, fill="#1c2a3e" if can else "#151a28", outline="#7ad0ff" if (lv or can) else "#2e3550")
            cv.create_text(x0 + 8, y0 + 13, anchor="w", text=pr[1], fill="#ffffff", font=(FONT, 10, "bold"))
            cv.create_text(x0 + cw - 8, y0 + 13, anchor="e", text="%d/%d" % (lv, pr[2]), fill="#7ad0ff" if lv else "#6a7080", font=(FONT, 9, "bold"))
            cv.create_text(x0 + 8, y0 + 38, anchor="w", text=sf.pearl_text(pr[0]), fill="#c8d0e0", font=(FONT, 8), width=cw - 120)
            if maxed:
                cv.create_text(x0 + cw - 10, y0 + 44, anchor="e", text="MAXED", fill="#7ad0ff", font=(FONT, 9, "bold"))
            else:
                self.button(cv, x0 + cw - 98, y0 + 30, x0 + cw - 6, y0 + 56, "%d Pearls" % price, "pearl", pr[0], can, "#2d5a8a", 9)
        rows = (len(sf.PEARLS) + per - 1) // per
        return y + rows * 70 + 10

    # ---------------------------------------------------------------- the shop: baits, themes, bobbers
    def draw_shop(self, cv, w, h, y):
        f = self.f
        cw = 214
        per = max(1, int((w - 20) // (cw + 8)))
        cv.create_text(14, y + 4, anchor="w", text="Time skips: pay Fish coins to jump forward (income, garden, bench, workbench and night net all move on)", fill=GOLD, font=(FONT, 11, "bold"))
        y += 22
        for k, (hrs, name, cost) in enumerate(sf.SKIPS):
            x0 = 10 + (k % per) * (cw + 8)
            y0 = y + (k // per) * 86
            ok = self.m.can_skip(k)
            gain = int(self.m.flat_income() * hrs * 3600)
            cv.create_rectangle(x0, y0, x0 + cw, y0 + 78, fill="#171c2c", outline="#4a5478" if ok else "#2e3550")
            cv.create_image(x0 + 26, y0 + 28, image=self.icon("clock", 3))
            cv.create_text(x0 + 56, y0 + 16, anchor="w", text="Skip %s" % name, fill="#ffffff", font=(FONT, 10, "bold"))
            cv.create_text(x0 + 56, y0 + 34, anchor="w", text="about +%s credits" % short_number(gain), fill="#c8d0e0", font=(FONT, 8))
            self.button(cv, x0 + 8, y0 + 48, x0 + cw - 8, y0 + 70, "Skip  \u00b7  %s coins" % coin_text(cost), "skip", k, ok, "#6a4a8a", 9)
        y += ((len(sf.SKIPS) - 1) // per + 1) * 86 + 10
        cv.create_text(14, y + 4, anchor="w", text="Baits: more luck for a number of casts", fill=GOLD, font=(FONT, 11, "bold"))
        y += 22
        for k, b in enumerate(sf.BAITS):
            x0 = 10 + (k % per) * (cw + 8)
            y0 = y + (k // per) * 112
            have = f.baits.get(b[0], 0)
            cv.create_rectangle(x0, y0, x0 + cw, y0 + 104, fill="#171c2c", outline="#2e3550")
            cv.create_image(x0 + 30, y0 + 34, image=self.icon("bait_" + b[0], 3))
            cv.create_text(x0 + 62, y0 + 18, anchor="w", text=b[1], fill="#ffffff", font=(FONT, 10, "bold"))
            cv.create_text(x0 + 62, y0 + 38, anchor="w", text="+%d%% luck for %d casts" % (round(b[4] * 100), b[3]), fill="#c8d0e0", font=(FONT, 8))
            cv.create_text(x0 + 62, y0 + 54, anchor="w", text="You have %d" % have, fill="#7dffe0", font=(FONT, 8, "bold"))
            self.button(cv, x0 + 8, y0 + 72, x0 + cw - 8, y0 + 96, "Buy  \u00b7  %s coins" % coin_text(b[2]), "buy_bait", b[0], f.can_buy_bait(b[0]), "#2d5a6a", 9)
        y += ((len(sf.BAITS) - 1) // per + 1) * 112 + 10
        cv.create_text(14, y + 4, anchor="w", text="Ponds (the look of the fishing page)", fill=GOLD, font=(FONT, 11, "bold"))
        y += 22
        for k, t in enumerate(sf.THEMES):
            x0 = 10 + (k % per) * (cw + 8)
            y0 = y + (k // per) * 122
            owned = t[0] in f.themes
            cv.create_rectangle(x0, y0, x0 + cw, y0 + 114, fill="#171c2c", outline="#6a7aa8" if f.theme == t[0] else "#2e3550", width=2 if f.theme == t[0] else 1)
            for i in range(8):
                cv.create_rectangle(x0 + 8, y0 + 8 + i * 3, x0 + cw - 8, y0 + 11 + i * 3, fill=mix(t[3], t[4], i / 7.0), outline="")
            for i in range(8):
                cv.create_rectangle(x0 + 8, y0 + 32 + i * 3, x0 + cw - 8, y0 + 35 + i * 3, fill=mix(t[5], t[6], i / 7.0), outline="")
            cv.create_rectangle(x0 + 8, y0 + 28, x0 + 54, y0 + 33, fill=t[7], outline="")
            cv.create_text(x0 + 8, y0 + 66, anchor="w", text=t[1], fill="#ffffff", font=(FONT, 10, "bold"))
            cv.create_text(x0 + 8, y0 + 80, anchor="w", text=t[8], fill=DIM, font=(FONT, 8), width=cw - 16)
            if owned:
                self.button(cv, x0 + 8, y0 + 88, x0 + cw - 8, y0 + 108, "In use" if f.theme == t[0] else "Use", "set_theme", t[0], f.theme != t[0], "#2d6a3a", 9)
            else:
                self.button(cv, x0 + 8, y0 + 88, x0 + cw - 8, y0 + 108, "Buy  \u00b7  %s coins" % coin_text(t[2]), "buy_theme", t[0], f.coins >= t[2], "#2d5a6a", 9)
        y += ((len(sf.THEMES) - 1) // per + 1) * 122 + 10
        cv.create_text(14, y + 4, anchor="w", text="Bobbers", fill=GOLD, font=(FONT, 11, "bold"))
        y += 22
        for k, b in enumerate(sf.BOBBERS):
            x0 = 10 + (k % per) * (cw + 8)
            y0 = y + (k // per) * 90
            owned = b[0] in f.bobbers
            cv.create_rectangle(x0, y0, x0 + cw, y0 + 82, fill="#171c2c", outline="#6a7aa8" if f.bobber == b[0] else "#2e3550", width=2 if f.bobber == b[0] else 1)
            cv.create_image(x0 + 30, y0 + 30, image=self.icon("bobber_" + b[0], 3))
            cv.create_text(x0 + 62, y0 + 24, anchor="w", text=b[1], fill="#ffffff", font=(FONT, 10, "bold"))
            if owned:
                self.button(cv, x0 + 8, y0 + 52, x0 + cw - 8, y0 + 74, "In use" if f.bobber == b[0] else "Use", "set_bobber", b[0], f.bobber != b[0], "#2d6a3a", 9)
            else:
                self.button(cv, x0 + 8, y0 + 52, x0 + cw - 8, y0 + 74, "Buy  \u00b7  %s coins" % coin_text(b[2]), "buy_bobber", b[0], f.coins >= b[2], "#2d5a6a", 9)
        return y + ((len(sf.BOBBERS) - 1) // per + 1) * 90 + 10

    # ---------------------------------------------------------------- the market
    def locked_box(self, cv, x0, y0, x1, y1, title, text):
        cv.create_rectangle(x0, y0, x1, y1, fill="#12161f", outline="#3a4160", dash=(4, 3))
        cv.create_text((x0 + x1) / 2, y0 + 24, text="\U0001f512 " + title, fill=GOLD, font=(FONT, 12, "bold"))
        cv.create_text((x0 + x1) / 2, y0 + 56, text=text, fill=DIM, font=(FONT, 9), width=max(120, x1 - x0 - 30), justify="center")

    def draw_market(self, cv, w, h, y):
        f, mk = self.f, self.f.market
        lw = max(360, int(w * 0.46))
        if not self.m.fish_stocks_open():
            self.locked_box(cv, 10, y + 4, lw, y + 160, "The stock market is closed",
                            "Buy the Stock exchange node of the Fishing branch in the prestige web (it costs Fish coins as well) to open the market.")
            self.hits_market_closed = True
            return self.draw_exchange_only(cv, w, h, y, lw)
        cv.create_text(14, y + 4, anchor="w", text="Stock market (made up, just for fun and Fish coins). Prices move every few seconds; buy low, sell high. A trade costs %.1f%%." % (f.fee() * 100),
                       fill=GOLD, font=(FONT, 10, "bold"))
        y += 24
        y0 = y
        for sid, s in sf.STOCK.items():
            p = mk.price[sid]
            ch = mk.change(sid)
            on = self.sel == sid
            cv.create_rectangle(10, y, lw, y + 52, fill="#202a44" if on else "#171c2c", outline=s[6] if on else "#2e3550", width=2 if on else 1)
            cv.create_text(20, y + 14, anchor="w", text=s[2], fill=s[6], font=(FONT, 11, "bold"))
            cv.create_text(20, y + 34, anchor="w", text=s[1], fill=DIM, font=(FONT, 8))
            cv.create_text(lw - 150, y + 14, anchor="e", text="%s" % ("%.2f" % p if p < 100 else format(int(p), ",")), fill="#ffffff", font=(FONT, 11, "bold"))
            cv.create_text(lw - 150, y + 34, anchor="e", text="%+.1f%%" % (ch * 100), fill="#6fe08a" if ch >= 0 else "#ff7a7a", font=(FONT, 9, "bold"))
            if f.tips():
                d = mk.direction(sid)
                cv.create_text(lw - 128, y + 24, text="\u25b2" if d > 0 else ("\u25bc" if d < 0 else "\u25ac"), fill="#6fe08a" if d > 0 else ("#ff7a7a" if d < 0 else "#8a90a4"), font=(FONT, 12, "bold"))
            held = mk.held[sid]
            cv.create_text(lw - 12, y + 14, anchor="e", text="Held: %s" % coin_text(held), fill="#7dffe0" if held else DIM, font=(FONT, 9, "bold"))
            if held:
                gain = held * p - mk.paid[sid]
                cv.create_text(lw - 12, y + 34, anchor="e", text="%s%s" % ("+" if gain >= 0 else "-", coin_text(abs(gain))), fill="#6fe08a" if gain >= 0 else "#ff7a7a", font=(FONT, 9))
            self.hits.append((10, y, lw, y + 52, "sel", sid))
            y += 58
        # the chart and the trade buttons
        x0 = lw + 16
        cw = w - x0 - 10
        sid = self.sel
        s = sf.STOCK[sid]
        cv.create_rectangle(x0, y0, x0 + cw, y0 + 190, fill="#0f1320", outline="#2e3550")
        hist = mk.hist[sid]
        lo, hi = min(hist), max(hist)
        span = max(1e-6, hi - lo)
        pts = []
        for i, v in enumerate(hist):
            pts += [x0 + 10 + (cw - 20) * i / float(max(1, len(hist) - 1)), y0 + 176 - (v - lo) / span * 140]
        for k in range(4):
            cv.create_line(x0 + 10, y0 + 36 + k * 46, x0 + cw - 10, y0 + 36 + k * 46, fill="#1c2236")
        if len(pts) >= 4:
            cv.create_line(*pts, fill=s[6], width=2)
        cv.create_text(x0 + 12, y0 + 14, anchor="w", text="%s  %s" % (s[2], s[1]), fill=s[6], font=(FONT, 11, "bold"))
        cv.create_text(x0 + cw - 12, y0 + 14, anchor="e", text="high %s   low %s" % ("%.2f" % hi, "%.2f" % lo), fill=DIM, font=(FONT, 8))
        by = y0 + 200
        can1 = f.can_buy_stock(sid, 1)
        bw = (cw - 24) / 4.0
        for k, (txt, n) in enumerate((("Buy 1", 1), ("Buy 10", 10), ("Buy 100", 100), ("Buy max", 0))):
            ok = f.max_buy(sid) > 0 if n == 0 else f.can_buy_stock(sid, n)
            self.button(cv, x0 + k * (bw + 8), by, x0 + k * (bw + 8) + bw, by + 28, txt, "buy_stock", (sid, n), ok, "#2d6a3a", 9)
        for k, (txt, n) in enumerate((("Sell 1", 1), ("Sell 10", 10), ("Sell 100", 100), ("Sell all", 0))):
            ok = mk.held[sid] >= (n or 1)
            self.button(cv, x0 + k * (bw + 8), by + 34, x0 + k * (bw + 8) + bw, by + 62, txt, "sell_stock", (sid, n), ok, "#8a3a2a", 9)
        cv.create_text(x0 + 2, by + 78, anchor="w", text="Big trades move the price against you, so spread them out. Profit so far: %s%s coins." % ("+" if mk.profit >= 0 else "-", coin_text(abs(mk.profit))),
                       fill="#c8d0e0", font=(FONT, 8), width=cw)
        # the exchange
        ey = by + 100
        self.draw_exchange(cv, x0, ey, cw)
        # the news
        ny = ey + 108
        cv.create_text(x0 + 2, ny + 6, anchor="w", text="News", fill=GOLD, font=(FONT, 10, "bold"))
        for k, txt in enumerate(reversed(mk.news[-5:])):
            cv.create_text(x0 + 2, ny + 26 + k * 18, anchor="w", text="\u2022 " + txt, fill="#c8d0e0", font=(FONT, 8), width=cw)
        if not mk.news:
            cv.create_text(x0 + 2, ny + 26, anchor="w", text="Nothing happened yet.", fill=DIM, font=(FONT, 8))
        return max(y, ny + 120) + 6

    def draw_exchange(self, cv, x0, ey, cw):
        f = self.f
        if not self.m.fish_exchange_open():
            self.locked_box(cv, x0, ey, x0 + cw, ey + 96, "The exchange is closed",
                            "The Currency swap node of the Fishing branch (prestige web) lets you turn Fish coins into credits.")
            return
        r = f.exchange_share(self.pb()["fish_xchg"])
        cv.create_rectangle(x0, ey, x0 + cw, ey + 96, fill="#171c2c", outline="#4a5478")
        cv.create_text(x0 + 10, ey + 14, anchor="w", text="Exchange: Fish coins into credits", fill=GOLD, font=(FONT, 10, "bold"))
        cv.create_text(x0 + 10, ey + 32, anchor="w", text="1 Fish coin = %.3f%% of your credits (%s credits right now)" % (r * 100, short_number(int(self.m.credits * r))),
                       fill="#ffffff", font=(FONT, 9))
        for k, (txt, n) in enumerate((("100", 100), ("1,000", 1000), ("10,000", 10000), ("All", 0))):
            ok = f.coins >= (n or 1)
            bw2 = (cw - 20 - 18) / 4.0
            self.button(cv, x0 + 10 + k * (bw2 + 6), ey + 50, x0 + 10 + k * (bw2 + 6) + bw2, ey + 80, txt, "xchg", n, ok, "#6a5a1a", 9)

    def draw_exchange_only(self, cv, w, h, y, lw):
        x0 = lw + 16
        cw = w - x0 - 10
        self.draw_exchange(cv, x0, y + 4, cw)
        return y + 190

    # ---------------------------------------------------------------- the codex
    def draw_codex(self, cv, w, h, y):
        f = self.f
        cv.create_text(14, y + 4, anchor="w", text="Codex: %d of %d fish caught" % (f.codex_count(), sf.FISH_COUNT), fill=GOLD, font=(FONT, 11, "bold"))
        y += 22
        per = max(1, int((w - 20) // 112))
        cw, ch = (w - 20) / float(per) - 6, 106
        for t in range(1, 7):
            ids = sf.IN_TIER[t]
            col = sf.TIER_COLORS[t - 1]
            cv.create_text(14, y + 8, anchor="w", text="%s   %d/%d   (%s coins each, about)" % (sf.TIERS[t - 1].upper(), f.tier_count(t), len(ids), coin_text(sf.TIER_VALUE[t - 1])),
                           fill=col, font=(FONT, 10, "bold"))
            y += 22
            for k, fid in enumerate(ids):
                x0 = 10 + (k % per) * (cw + 6)
                y0 = y + (k // per) * (ch + 6)
                got = f.caught.get(fid, 0) > 0
                on = self.codex_sel == fid
                cv.create_rectangle(x0, y0, x0 + cw, y0 + ch, fill="#202a44" if on else "#171c2c", outline=col if got else "#2e3550", width=2 if on else 1)
                cv.create_image(x0 + cw / 2, y0 + 36, image=self.sprite(fid, 3 if cw >= 110 else 2, "color" if got else "sil"))
                cv.create_text(x0 + cw / 2, y0 + 78, text=sf.BY_ID[fid][1] if got else "???", fill="#ffffff" if got else "#5a6070", font=(FONT, 8, "bold"), width=cw - 8)
                if got:
                    cv.create_text(x0 + cw / 2, y0 + 96, text="x%d   best x%.2f" % (f.caught[fid], f.best.get(fid, 1.0)), fill="#7dffe0", font=(FONT, 7))
                self.hits.append((x0, y0, x0 + cw, y0 + ch, "codex", fid))
            y += ((len(ids) - 1) // per + 1) * (ch + 6) + 6
        sel = self.codex_sel
        if sel and f.caught.get(sel, 0) > 0:
            cv.create_rectangle(10, y, w - 10, y + 56, fill="#171c2c", outline=sf.TIER_COLORS[sf.tier_of(sel) - 1])
            cv.create_text(20, y + 16, anchor="w", text="%s  (%s)" % (sf.BY_ID[sel][1], sf.TIERS[sf.tier_of(sel) - 1]), fill="#ffffff", font=(FONT, 11, "bold"))
            cv.create_text(20, y + 38, anchor="w", text="%s   Worth about %s Fish coins." % (sf.BY_ID[sel][9], coin_text(sf.base_value(sel))), fill="#c8d0e0", font=(FONT, 9))
            y += 62
        return y

    # ---------------------------------------------------------------- effects
    def draw_effects(self, cv, dt):
        now = time.perf_counter()
        for p in list(self.parts):
            p["life"] -= dt
            if p["life"] <= 0:
                self.parts.remove(p)
                continue
            p["vy"] += 260 * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            cv.create_rectangle(p["x"], p["y"], p["x"] + p["r"] * 1.6, p["y"] + p["r"] * 1.6, fill=p["col"], outline="")
        for p in list(self.pops):
            age = now - p["t0"]
            if age > 1.8:
                self.pops.remove(p)
                continue
            y = p["y"] - age * 34
            col = mix(p["col"], "#000000", max(0.0, (age - 1.2) / .6))
            cv.create_text(p["x"] + 1, y + 1, text=p["text"], fill="#000000", font=(FONT, 11, "bold"))
            cv.create_text(p["x"], y, text=p["text"], fill=col, font=(FONT, 11, "bold"))
