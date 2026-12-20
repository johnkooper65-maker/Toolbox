"""The looks of the slot machine: skins (the room and the cabinet), the effects that some upgrades unlock, the power-up orbs and the
finale. Everything is drawn with shapes on a Tk canvas (`p` is the Pen of slots_ui: it draws in the machine's own units, 640 x 520)."""
import math
import random
import time

from toolbox_app import slots_meta as meta

W, H = 640, 520


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def hsv(h, s=1.0, v=1.0):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


XMAS_LIGHTS = ("#ff4d4d", "#4dff7a", "#ffd84a", "#4da6ff")


# ================================================================ bulbs of the sign
def bulb_colors(skin_id, i, on, t):
    """(fill, glow, fill when off) of bulb i of the sign."""
    if skin_id == "christmas":
        c = XMAS_LIGHTS[i % 4]
        return c, mix(c, "#ffffff", 0.2), mix(c, "#000000", 0.78)
    if skin_id == "neon":
        c = "#35f2ff" if i % 2 else "#ff2bd6"
        return c, c, mix(c, "#000000", 0.8)
    if skin_id == "cosmic":
        c = hsv(0.6 + 0.12 * math.sin(t + i), 0.5, 1.0)
        return c, c, "#1a1650"
    if skin_id == "singularity":
        return "#ffffff", "#9a9ab0", "#222222"
    return "#ffe58a", "#ffcc33", "#6a4a10"


# ================================================================ the still picture of a skin
def backdrop(p, skin_id, ext=None):
    """Extra things on the wall and the floor (drawn before the cabinet). `ext` = (left, top, right, bottom) of the whole canvas in machine units,
    so the room fills a window of any shape."""
    ex0, ey0, ex1, ey1 = ext or (0, 0, W, H)
    ex0, ey0, ex1, ey1 = min(ex0, 0), min(ey0, 0), max(ex1, W), max(ey1, H)
    rnd = random.Random(sum(map(ord, skin_id)))
    if skin_id == "christmas":
        for cx, base, sz, flip in ((52, 498, 1.0, 1), (594, 500, 0.9, -1)):
            p.rect(cx - 5, base - 14, cx + 5, base, "#5a3a1a")
            for j, (wd, top, col) in enumerate(((46, 92, "#0f5a30"), (38, 70, "#15703a"), (28, 50, "#1a8a46"))):
                y0 = base - 14 - top * sz
                p.poly([(cx, y0 - 8 * sz), (cx + wd * sz * 0.55, y0 + 40 * sz), (cx - wd * sz * 0.55, y0 + 40 * sz)], col)
                p.poly([(cx, y0 - 8 * sz), (cx + 9 * sz, y0 + 6 * sz), (cx - 9 * sz, y0 + 6 * sz)], "#ffffff")
            for q in range(9):                                          # lights and baubles
                bx = cx + rnd.uniform(-20, 20) * sz
                by = base - 30 - rnd.uniform(0, 100) * sz
                if abs(bx - cx) < (by - (base - 150 * sz)) * 0.32:
                    p.circle(bx, by, 2.6, XMAS_LIGHTS[q % 4])
            p.poly([(cx, base - 160 * sz), (cx + 4, base - 152 * sz), (cx + 11, base - 152 * sz), (cx + 5, base - 147 * sz), (cx + 8, base - 140 * sz),
                    (cx, base - 145 * sz), (cx - 8, base - 140 * sz), (cx - 5, base - 147 * sz), (cx - 11, base - 152 * sz), (cx - 4, base - 152 * sz)], "#ffd84a")
        for x, y, w_, h_, c1 in ((84, 498, 26, 20, "#c81e3a"), (112, 502, 20, 14, "#2b8a4a"), (556, 500, 24, 18, "#2b6ac8"), (530, 503, 18, 13, "#c8a21e")):
            p.rect(x, y - h_, x + w_, y, c1, mix(c1, "#000000", .4), 1)
            p.rect(x + w_ / 2 - 2, y - h_, x + w_ / 2 + 2, y, "#ffe48a")
            p.rect(x, y - h_ / 2 - 2, x + w_, y - h_ / 2 + 2, "#ffe48a")
        for i in range(int(ex0 // 40) * 40 - 40, int(ex1) + 40, 40):    # snow on the floor
            p.oval(i - 24, 496, i + 24, 508, "#dfefff", stipple="gray50")
        for x_ in (ex0 + 30, ex1 - 30):                                 # (more room on the sides: a small tree on each side)
            if x_ < 20 - 1 or x_ > W + 1:
                p.rect(x_ - 4, 478, x_ + 4, 498, "#5a3a1a")
                for j, (wd, top_) in enumerate(((34, 70), (26, 48), (18, 30))):
                    p.poly([(x_, 498 - top_ - 8), (x_ + wd * .55, 498 - top_ + 26), (x_ - wd * .55, 498 - top_ + 26)], ("#0f5a30", "#15703a", "#1a8a46")[j])
    elif skin_id == "neon":
        span = max(8, int((ex1 - ex0) / 60))
        yb = max(H, ey1)
        for i in range(-span, span + 1):                                # a grid that runs to the horizon
            p.line([(W / 2 + i * 14, 300), (W / 2 + i * 70, yb + 10)], "#35f2ff", 1)
        for j in range(8):
            y = 300 + (j ** 2) * 3.4 * (yb - 300) / (H - 300.0)
            p.line([(ex0 - 2, y), (ex1 + 2, y)], "#ff2bd6" if j % 2 else "#35f2ff", 1)
        p.circle(W / 2, 300, 90, "#ff2bd6", stipple="gray12")
    elif skin_id == "retro":
        for i in range(int(ex0 // 32) * 32, int(ex1) + 32, 32):
            for j in range(0, 6 + int(max(0, ey1 - H) // 14) + 1):
                if (i // 32 + j) % 2:
                    p.rect(i, 440 + j * 14, i + 32, 454 + j * 14, "#2b1f55")
        for i in range(int(ex0 // 24) * 24, int(ex1) + 24, 24):
            p.rect(i, ey0, i + 12, 440, "#2a2070", stipple="gray12")
    elif skin_id == "royal":
        for side in (-1, 1):
            x = ex0 if side < 0 else ex1
            for j in range(5):
                w_ = 22 + j * 4
                p.poly([(x, ey0), (x + side * (w_ * (j + 1)), ey0), (x + side * (w_ * (j + 1) + 6), 200), (x + side * (w_ * (j + 1) - 6), ey1), (x, ey1)],
                       mix("#8a1030", "#4a0a1c", j / 4.0))
            p.line([(x + side * 8, 160), (x + side * 72, 190)], "#ffd86b", 4)
    elif skin_id == "midas":
        for i in range(int(ex0 // 36) * 36, int(ex1) + 36, 36):
            p.rect(i, ey0, i + 14, ey1, "#9a7000", stipple="gray12")
        for i in range(18):
            cx = 30 + rnd.uniform(0, 100) if i % 2 else 540 + rnd.uniform(0, 70)
            p.oval(cx - 11, 484 + rnd.uniform(-8, 8), cx + 11, 496, "#ffd23a", "#8a6614", 1)
    elif skin_id == "cosmic":
        for _ in range(int(90 * (ex1 - ex0) * (ey1 - ey0) / float(W * H))):
            x, y = rnd.uniform(ex0, ex1), rnd.uniform(ey0, max(480, ey1 - 40))
            p.circle(x, y, rnd.choice((.8, 1.0, 1.4)), mix("#5a5aa0", "#ffffff", rnd.random()))
        p.circle(76, 90, 38, "#3a2a8a")
        p.circle(66, 82, 30, "#5a44c0")
        p.oval(26, 80, 126, 100, "", "#b8a8ff", 2)
        p.circle(566, 130, 16, "#c85a8a")
    elif skin_id == "singularity":
        cx, cy = W / 2, 250
        for j in range(14, 0, -1):
            p.oval(cx - j * 30, cy - j * 7.5, cx + j * 30, cy + j * 7.5, "", mix("#ffffff", "#000000", min(1.0, j / 12.0 + .1)), 2)
        p.circle(cx, cy, 70, "#000000")


def front(p, skin_id, body, t):
    """Things on the cabinet itself (after the cabinet is drawn)."""
    x0, y0, x1, y1 = body
    if skin_id == "christmas":
        pts = [(x0 - 8, y0 - 2)]
        n = 14
        for i in range(n + 1):                                          # snow on the roof: a row of soft bumps
            x = x0 - 8 + (x1 - x0 + 16) * i / float(n)
            pts.append((x, y0 - 12 - (6 if i % 2 else 0)))
        pts.append((x1 + 8, y0 - 2))
        p.poly(pts, "#ffffff", "#c8defa", 1, smooth=True)
        gy = y0 + 18                                                    # a garland with baubles around the sign
        g = [(x0 + 8 + (x1 - x0 - 16) * i / 12.0, gy + 12 * math.sin(math.pi * (i % 4) / 3.0)) for i in range(13)]
        p.line(g, "#1f8a46", 5, smooth=True)
        p.line(g, "#7dff9a", 1, smooth=True)
        for i in range(0, 13, 2):
            p.circle(g[i][0], g[i][1] + 4, 4, XMAS_LIGHTS[(i // 2) % 4])
        p.poly([(x1 - 14, y0 + 2), (x1 - 4, y0 - 6), (x1 + 4, y0 + 4), (x1 - 6, y0 + 8)], "#ff3b3b")           # a bow
        p.poly([(x1 - 14, y0 + 2), (x1 - 24, y0 - 6), (x1 - 26, y0 + 6), (x1 - 12, y0 + 6)], "#e02a2a")
        p.circle(x1 - 10, y0 + 3, 4, "#ffd84a")
    elif skin_id == "royal":
        for j, hh in enumerate((16, 26, 16)):
            cx = 318 + (j - 1) * 34
            p.poly([(cx - 12, y0 - 4), (cx, y0 - 4 - hh), (cx + 12, y0 - 4)], "#ffd86b", "#8a6614", 1)
            p.circle(cx, y0 - 6 - hh, 3, "#ff4a6a")
    elif skin_id == "neon":
        for k_, c in ((6, "#ff2bd6"), (2, "#35f2ff")):
            p.rect(x0 - k_ * 2, y0 - k_ * 2, x1 + k_ * 2, y1 + k_ * 2, "", c, 2)


# ================================================================ the moving picture of a skin (snowfall, stars, ...)
def skin_dyn(p, skin_id, t, calm, ext=None):
    ex0, ey0, ex1, ey1 = ext or (0, 0, W, H)
    ex0, ey0, ex1, ey1 = min(ex0, 0), min(ey0, 0), max(ex1, W), max(ey1, H)
    ew, eh = ex1 - ex0, ey1 - ey0
    if calm and skin_id != "christmas":
        return
    if skin_id == "christmas":
        n = int((12 if calm else 46) * ew * eh / float(W * H))
        for i in range(n):
            sx = (i * 137.5) % ew
            sp = 16 + (i % 5) * 7
            y = ey0 + (t * sp + i * 53) % (eh + 20) - 10
            x = ex0 + (sx + math.sin(t * 0.8 + i) * 16) % ew
            r = 1.2 + (i % 3) * 0.8
            p.circle(x, y, r, "#ffffff")
    elif skin_id == "neon":
        k = 0.5 + 0.5 * math.sin(t * 2.4)
        p.rect(BODY_X0 - 4, BODY_Y0 - 4, BODY_X1 + 4, BODY_Y1 + 4, "", mix("#ff2bd6", "#ffffff", k * .5), 3)
        p.rect(BODY_X0 - 10, BODY_Y0 - 10, BODY_X1 + 10, BODY_Y1 + 10, "", mix("#35f2ff", "#000000", .45 - k * .3), 2)
    elif skin_id == "retro":
        y = ey0 + (t * 90) % (eh + 60) - 30
        p.rect(ex0, y, ex1, y + 14, "#ffffff", stipple="gray12")
        for i in range(int(ey0 // 12) * 12, int(ey1), 12):
            p.line([(ex0, i), (ex1, i)], "#000000", 1)
    elif skin_id == "royal":
        for i in range(7):
            ph = (t * 0.7 + i * 0.31) % 1.0
            x = 150 + (i * 79) % 340
            y = 40 + (i * 53) % 90
            if ph < 0.5:
                s = 5 * math.sin(ph * math.pi * 2)
                p.line([(x - s, y), (x + s, y)], "#ffe48a", 2)
                p.line([(x, y - s), (x, y + s)], "#ffe48a", 2)
    elif skin_id == "midas":
        for i in range(int(22 * ew / W)):
            x = ex0 + (i * 61 + math.sin(t + i) * 12) % ew
            y = ey1 - ((t * (24 + i % 5 * 6) + i * 41) % (eh + 10))
            p.circle(x, y, 1.6 + (i % 3) * .6, "#ffe14a")
    elif skin_id == "cosmic":
        for i in range(int(26 * ew * eh / (W * H))):
            x, y = ex0 + (i * 97.3) % ew, ey0 + (i * 41.7) % (eh - 50)
            k = 0.5 + 0.5 * math.sin(t * 2 + i)
            p.circle(x, y, 1.0 + k, mix("#5a5aa0", "#ffffff", k))
        f = (t % 7.0) / 1.4
        if f < 1:                                                        # a shooting star
            x, y = 40 + f * 520, 30 + f * 170
            p.line([(x - 40, y - 14), (x, y)], "#ffffff", 2)
    elif skin_id == "singularity":
        for i in range(30):
            a = t * (0.6 + (i % 5) * 0.1) + i * 0.7
            r = 60 + ((i * 37) % 260) * (1 - ((t * 0.12 + i * 0.13) % 1.0) * 0.8)
            x, y = W / 2 + math.cos(a) * r * 1.6, 250 + math.sin(a) * r * 0.4
            p.circle(x, y, 1.4, "#ffffff")


BODY_X0, BODY_Y0, BODY_X1, BODY_Y1 = 130, 22, 506, 494


# ================================================================ the effects that upgrades unlock
def effects_dyn(p, on, t, calm, win_run=0, powered=False, jackpot=False):
    """`on` = the effects that are switched on (slots_meta.EFFECTS ids)."""
    if "aura" in on:
        k = 0.5 + 0.5 * math.sin(t * 2.2)
        for j in range(4):
            g = 6 + j * 7 + k * 5
            p.rect(BODY_X0 - g, BODY_Y0 - g, BODY_X1 + g, BODY_Y1 + g, "", mix("#ffd23a", "#000000", 0.35 + j * 0.15), 3, )
    if "rain" in on:
        for i in range(20):
            x = (i * 83.3 + math.sin(t * 0.6 + i) * 20) % W
            y = (t * (70 + (i % 4) * 22) + i * 67) % (H + 30) - 15
            wd = abs(math.cos(t * 6 + i)) * 6 + 1
            p.oval(x - wd, y - 6, x + wd, y + 6, "#ffd23a", "#8a6614", 1)
    if "sparkle" in on:
        for i in range(16):
            ph = (t * 0.9 + i * 0.173) % 1.0
            if ph < 0.45:
                x = 177 + (i * 71) % 282 + 0.0
                y = 150 + (i * 47) % 282
                s = 8 * math.sin(ph / 0.45 * math.pi)
                p.line([(x - s, y), (x + s, y)], "#ffffff", 2)
                p.line([(x, y - s), (x, y + s)], "#ffffff", 2)
                p.line([(x - s * .6, y - s * .6), (x + s * .6, y + s * .6)], "#fff2a8", 1)
    if "flames" in on and win_run >= 2:
        power = min(1.0, win_run / 6.0)
        n = 16
        for i in range(n):
            x = BODY_X0 + (BODY_X1 - BODY_X0) * (i + .5) / n
            hh = (26 + 40 * power) * (.55 + .45 * math.sin(t * 9 + i * 1.7))
            p.poly([(x - 12, BODY_Y1 + 4), (x + math.sin(t * 7 + i) * 5, BODY_Y1 + 4 - hh), (x + 12, BODY_Y1 + 4)], "#ff6a1a")
            p.poly([(x - 7, BODY_Y1 + 4), (x + math.sin(t * 7 + i) * 3, BODY_Y1 + 4 - hh * .65), (x + 7, BODY_Y1 + 4)], "#ffd23a")
    if "lightning" in on and powered:
        seed = int(t * 9)
        rnd = random.Random(seed)
        for side in (-1, 1):
            x = BODY_X0 - 18 if side < 0 else BODY_X1 + 18
            pts = [(x + rnd.uniform(-10, 10), 10)]
            for j in range(1, 9):
                pts.append((x + rnd.uniform(-24, 24), 10 + j * 58))
            p.line(pts, "#7fdcff", 5)
            p.line(pts, "#ffffff", 2)
    if "orbit" in on:
        for i in range(6):
            a = t * 0.9 + i * math.pi / 3
            x, y = W / 2 + math.cos(a) * 250, 258 + math.sin(a) * 270
            r = 7 + 2 * math.sin(t * 4 + i)
            p.poly([(x, y - r), (x + r * .4, y - r * .4), (x + r, y), (x + r * .4, y + r * .4), (x, y + r), (x - r * .4, y + r * .4), (x - r, y), (x - r * .4, y - r * .4)],
                   hsv(0.12 + i * 0.03, 0.55, 1.0))


# ================================================================ power-up orbs
ORB_R = 26


def orb_box(cv_w, cv_h, orb, now, vx=0, vy=0, at=None):
    """(x, y) of the centre of the orb on a canvas of this size (it drifts a little). `at` = a place (in pixels) to float around instead."""
    if at is not None:
        return at[0] + math.sin(now * 1.1 + orb["x"] * 9) * 7, at[1] + math.sin(now * 1.7 + orb["y"] * 7) * 6
    r = ORB_R + 8
    x = vx + r + orb["x"] * max(1, cv_w - 2 * r) + math.sin(now * 1.1 + orb["x"] * 9) * 10
    y = vy + r + orb["y"] * max(1, cv_h - 2 * r) + math.sin(now * 1.7 + orb["y"] * 7) * 8
    return x, y


def draw_orb(cv, orb, now, tag="orb", vx=0, vy=0, w=None, h=None, at=None):
    """The orb as canvas items tagged `tag`. Returns True when it was drawn."""
    cv.delete(tag)
    if not orb:
        return False
    w = w or cv.winfo_width()
    h = h or cv.winfo_height()
    left = orb["until"] - now
    if left <= 0:
        return False
    if left < 3.5 and int(now * 7) % 2:                                 # blinks before it floats away
        return False
    name, short, col, _v, _s, _t = meta.POWERUPS[orb["kind"]]
    x, y = orb_box(w, h, orb, now, vx, vy, at)
    age = now - orb.get("born", now)
    grow = min(1.0, age / 0.4)
    R = ORB_R * (0.3 + 0.7 * grow) * (1 + 0.05 * math.sin(now * 6))
    pulse = 0.5 + 0.5 * math.sin(now * 4)
    cv.create_oval(x - R - 12 - 4 * pulse, y - R - 12 - 4 * pulse, x + R + 12 + 4 * pulse, y + R + 12 + 4 * pulse, fill=mix(col, "#000000", .6), outline="",
                   stipple="gray25", tags=tag)
    cv.create_oval(x - R - 5, y - R - 5, x + R + 5, y + R + 5, fill="#0b0e16", outline=mix(col, "#ffffff", .3), width=2, tags=tag)
    cv.create_oval(x - R, y - R, x + R, y + R, fill=mix(col, "#000000", .35), outline="", tags=tag)
    cv.create_oval(x - R * .7, y - R * .75, x + R * .2, y - R * .15, fill=mix(col, "#ffffff", .55), outline="", tags=tag)
    cv.create_arc(x - R - 5, y - R - 5, x + R + 5, y + R + 5, start=90, extent=360 * max(0.0, left / meta.ORB_LIFE), style="arc", outline="#ffffff", width=3, tags=tag)
    cv.create_text(x + 1, y + 1, text=short, fill="#000000", font=("Segoe UI", -int(R * .8), "bold"), tags=tag)
    cv.create_text(x, y, text=short, fill="#ffffff", font=("Segoe UI", -int(R * .8), "bold"), tags=tag)
    cv.create_text(x, y + R + 17, text=name, fill=col, font=("Segoe UI", -12, "bold"), tags=tag)
    cv.tag_raise(tag)
    return True


# ================================================================ the finale (after the 10th Transcend)
class Finale:
    """A full-screen animation on its own canvas, about 13 seconds. `done` is called when the player clicks the last screen."""
    LENGTH = 11.0

    def __init__(self, canvas, done, calm=False, unlocked_text=""):
        self.cv = canvas
        self.done = done
        self.calm = calm
        self.text_unlock = unlocked_text
        self.t0 = time.perf_counter()
        self.job = None
        self.over = False
        self.rnd = random.Random(10)
        self.stars = [(self.rnd.uniform(0, 6.283), self.rnd.uniform(0.05, 1.0), self.rnd.uniform(0.5, 1.5)) for _ in range(160)]
        canvas.bind("<Button-1>", self.click)

    def start(self):
        self.step()

    def now(self):
        return time.perf_counter() - self.t0

    def click(self, _e=None):
        t = self.now()
        if t > self.LENGTH:
            self.finish()
        elif t > 1.5:
            self.t0 -= self.LENGTH - t                                  # skip to the last screen

    def finish(self):
        if self.over:
            return
        self.over = True
        if self.job is not None:
            try:
                self.cv.after_cancel(self.job)
            except Exception:                                           # noqa: BLE001
                pass
        self.done()

    def step(self):
        if self.over:
            return
        try:
            self.draw(self.now())
        except Exception:                                               # noqa: BLE001 (the window went away)
            self.over = True
            return
        self.job = self.cv.after(33, self.step)

    def draw(self, t):
        cv = self.cv
        cv.delete("all")
        w, h = max(100, cv.winfo_width()), max(100, cv.winfo_height())
        cx, cy = w / 2.0, h / 2.0
        cv.create_rectangle(0, 0, w, h, fill="#000000", outline="")
        diag = math.hypot(w, h) / 2
        if self.calm:
            t = max(t, 8.0)
        # ---- the stars: they fly outwards (warp), slow down at the end
        warp = 1.0 if t < 6.5 else max(0.0, 1.0 - (t - 6.5) / 2.0)
        speed = (0.15 + min(t, 4.0) * 0.5) * warp + 0.03
        for ang, base, br in self.stars:
            f = (base + t * speed * 0.25) % 1.0
            r1 = f * f * diag
            r0 = max(0.0, (f - 0.05 * (0.2 + speed)) ** 2 * diag)
            col = mix("#202040", "#ffffff", min(1.0, f * 1.4 * br))
            cv.create_line(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0 * h / w * 1.2, cx + math.cos(ang) * r1, cy + math.sin(ang) * r1 * h / w * 1.2, fill=col,
                           width=1 + (f > 0.7))
        # ---- rings of every colour from the middle (3 to 8 s)
        if 2.5 < t < 9.0:
            for i in range(9):
                tt = ((t - 2.5) * 0.35 - i * 0.11) % 1.0
                a = min(1.0, (t - 2.5) / 1.0) * (1 - min(1.0, max(0.0, (t - 7.5) / 1.5)))
                r = tt * diag * 1.1
                cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=mix("#000000", hsv(tt + t * 0.1), a * (1 - tt)), width=3)
        # ---- ten medallions that circle the middle and fall in
        if 1.0 < t < 8.0:
            f = min(1.0, (t - 1.0) / 1.5)
            fall = max(0.0, (t - 6.0) / 2.0)
            for i in range(10):
                a = t * 1.1 + i * 6.283 / 10
                r = (60 + 190 * f) * (1 - fall) * min(w, h) / 600.0 * 1.6 + 1
                x, y = cx + math.cos(a) * r * 1.3, cy + math.sin(a) * r * 0.7
                rr = 17 * (1 - fall * .9)
                col = hsv(i / 10.0, 0.6, 1.0)
                cv.create_oval(x - rr - 4, y - rr - 4, x + rr + 4, y + rr + 4, fill=mix(col, "#000000", .7), outline="")
                cv.create_oval(x - rr, y - rr, x + rr, y + rr, fill=col, outline="#ffffff", width=2)
                cv.create_text(x, y, text=str(i + 1), fill="#000000", font=("Segoe UI", -int(max(6, rr * .9)), "bold"))
        # ---- words
        big = ("Segoe UI", -int(min(w, h) / 9), "bold")
        mid = ("Segoe UI", -int(min(w, h) / 22), "bold")
        if t < 3.0:
            a = min(1.0, t / 0.8) * (1 - max(0.0, (t - 2.4) / 0.6))
            n = min(10, 1 + int(t / 3.0 * 10))
            cv.create_text(cx, cy, text="x %d" % n, fill=mix("#000000", "#ffffff", a), font=big)
            cv.create_text(cx, cy + min(w, h) / 7, text="TRANSCENDED", fill=mix("#000000", "#b9b9ff", a), font=mid)
        elif 4.2 < t < 6.8:
            a = min(1.0, (t - 4.2) / 0.6) * (1 - max(0.0, (t - 6.2) / 0.6))
            cv.create_text(cx, cy, text="Ten times you gave it all up.", fill=mix("#000000", "#ffffff", a), font=mid)
        # ---- the flash and the name
        if 7.6 < t < 8.6:
            a = 1 - abs(t - 8.0) / 0.6
            if a > 0:
                cv.create_rectangle(0, 0, w, h, fill=mix("#000000", "#ffffff", min(1.0, a)), outline="")
        if t > 8.0:
            a = min(1.0, (t - 8.0) / 1.2)
            sp = max(0.0, 1.0 - a)
            title = "S I N G U L A R I T Y"
            cv.create_oval(cx - 70 * a, cy - 70 * a - 60, cx + 70 * a, cy + 70 * a - 60, fill="#000000", outline=mix("#000000", "#ffffff", a), width=3)
            cv.create_text(cx, cy + 20, text=title, fill=mix("#000000", "#ffffff", a), font=("Segoe UI", -int(min(w, h) / 12), "bold"))
            if t > 9.2:
                b = min(1.0, (t - 9.2) / 0.8)
                cv.create_text(cx, cy + min(w, h) / 6, text="The machine remembers.", fill=mix("#000000", "#b9b9ff", b), font=mid)
            if t > 10.0 and self.text_unlock:
                b = min(1.0, (t - 10.0) / 0.8)
                cv.create_text(cx, cy + min(w, h) / 4.2, text=self.text_unlock, fill=mix("#000000", "#ffd86b", b), font=("Segoe UI", -int(min(w, h) / 32), "bold"))
            if t > self.LENGTH and int(t * 2) % 2 == 0:
                cv.create_text(cx, h - 30, text="click to continue", fill="#8a8fa0", font=("Segoe UI", -14))
        elif t > 1.5 and int(t * 2) % 2 == 0 and not self.calm:
            cv.create_text(w - 12, h - 12, text="click to skip", fill="#4a4f60", font=("Segoe UI", -11), anchor="se")
