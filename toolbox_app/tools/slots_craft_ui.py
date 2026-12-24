"""The Crafting page of the slot machine shop (36.2): the three places for worn trinkets at the top, the crafting job, and the 30 trinkets as cards
(what each one does, what it costs, a Craft / Wear button). One canvas, redrawn every frame; the clickable boxes are in self.hits. The rules are in
slots_craft.py (no Tk there)."""
import time

from toolbox_app import slots_craft as sc
from toolbox_app import slots_garden as sg
from toolbox_app import slots_upgrades as su
from toolbox_app.slots_upgrades import short_number

FONT = "Segoe UI"
BG, PANEL, TXT, DIM, GOLD = "#0d0f16", "#141824", "#e6e8f0", "#8a90a4", "#ffd86b"
CARD_W, CARD_H = 300, 132
FILTERS = (("all", "All"), ("can", "Can craft"), ("made", "Made"), ("todo", "Not made"))
SORTS = (("tier", "Rarity"), ("name", "Name"))


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def dur(secs):
    secs = int(max(0, secs))
    if secs >= 3600:
        return "%dh %02dm" % (secs // 3600, secs % 3600 // 60)
    if secs >= 60:
        return "%dm %02ds" % (secs // 60, secs % 60)
    return "%ds" % secs


class CraftPage:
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
        self.filter = "all"
        self.sort = "tier"
        self.sel_slot = None                                 # the worn trinket that "Wear" on another one replaces
        self.msg, self.msg_until = "", 0.0
        self.pops = []

    @property
    def m(self):
        return self.shop.app.machine

    @property
    def c(self):
        return self.shop.app.machine.crafting

    def say(self, text, secs=4.0):
        self.msg, self.msg_until = text, time.perf_counter() + secs

    def scroll_by(self, px):
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + px))

    def icon(self, tid, scale, state="color"):
        return self.shop.photo("trinket_" + tid, scale, state)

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
        if self.shop.app.orb_try(self.cv, e):
            return
        for x0, y0, x1, y1, kind, arg in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                self.act(kind, arg, (x0 + x1) / 2.0, (y0 + y1) / 2.0)
                return
        self.sel_slot = None

    def act(self, kind, arg, cx, cy):
        m, app = self.m, self.shop.app
        if kind == "filter":
            self.filter = arg
            self.scroll = 0.0
        elif kind == "sort":
            self.sort = arg
            self.scroll = 0.0
        elif kind == "craft":
            if m.craft(arg):
                app.sfx("up")
                self.say("Started making the %s." % sc.TRINKET[arg][1])
                app.craft_changed()
            else:
                app.sfx("error")
                self.say(self.why_not(arg))
        elif kind == "wear":
            if len(self.c.worn) < self.c.max_worn:
                ok = m.wear(arg)
            elif self.sel_slot in self.c.worn:
                ok = m.swap_trinket(self.sel_slot, arg)
            else:
                app.sfx("error")
                self.say("All %d places are taken: click the trinket you want to replace, then click Wear." % self.c.max_worn)
                return
            if ok:
                app.sfx("tick")
                self.sel_slot = None
                app.craft_changed()
        elif kind == "unwear":
            if m.unwear(arg):
                app.sfx("tick")
                self.sel_slot = None
                app.craft_changed()
        elif kind == "slot":
            self.sel_slot = arg if self.sel_slot != arg else None

    def why_not(self, tid):
        m, c = self.m, self.c
        if tid in c.crafted:
            return "You made that one already."
        if c.job is not None:
            return "The workbench is busy: wait for the trinket that is being made."
        if not c.tier_open(tid, m.craft_tier()):
            return "A rarity that is still closed: buy more nodes of the Crafting branch in the prestige web."
        cost = m.craft_cost(tid)
        if not m.garden.has(cost["mats"]):
            return "Not enough materials: grow them in the garden."
        return "Not enough Fish coins."

    # ---------------------------------------------------------------- drawing
    def button(self, cv, x0, y0, x1, y1, text, kind, arg, enabled=True, col="#2a3350", size=9):
        hov = enabled and self.hover == (kind, arg)
        cv.create_rectangle(x0, y0, x1, y1, fill=mix(col, "#ffffff", .15) if hov else (col if enabled else "#171a24"), outline="#4a5478" if enabled else "#242836")
        cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, fill="#ffffff" if enabled else "#5a6070", font=(FONT, size, "bold"))
        if enabled:
            self.hits.append((x0, y0, x1, y1, kind, arg))

    def listing(self):
        c, m = self.c, self.m
        ids = [t[0] for t in sc.TRINKETS]
        tier = m.craft_tier()
        if self.filter == "made":
            ids = [t for t in ids if t in c.crafted]
        elif self.filter == "todo":
            ids = [t for t in ids if t not in c.crafted]
        elif self.filter == "can":
            ids = [t for t in ids if m.can_craft(t)]
        if self.sort == "name":
            ids.sort(key=lambda t: sc.TRINKET[t][1])
        else:
            ids.sort(key=lambda t: (sc.tier_of(t), sc.TRINKET[t][1]))
        return ids, tier

    def frame_update(self, now, dt):
        cv = self.cv
        m, c = self.m, self.c
        cv.delete("all")
        self.hits = []
        w, h = max(560, cv.winfo_width()), max(360, cv.winfo_height())
        cv.create_rectangle(0, 0, w, h, fill=BG, outline="")
        y = 10 - self.scroll
        pw = m.pbonus()["trinket_power"]
        # ---- the worn trinkets
        cv.create_text(14, y + 8, anchor="w", text="Worn (%d of %d)" % (len(c.worn), c.max_worn), fill=GOLD, font=(FONT, 12, "bold"))
        cv.create_text(w - 14, y + 8, anchor="e", text="Trinket power: +%d%% (the Enchanting table and Rune carving nodes make worn trinkets stronger)" % round(pw * 100),
                       fill=DIM, font=(FONT, 8))
        y += 24
        sw = min(380, (w - 28 - (c.max_worn - 1) * 10) // c.max_worn)
        for i in range(c.max_worn):
            x0 = 14 + i * (sw + 10)
            tid = c.worn[i] if i < len(c.worn) else None
            sel = tid is not None and self.sel_slot == tid
            cv.create_rectangle(x0, y, x0 + sw, y + 84, fill="#1a2032" if tid else "#111520", outline=GOLD if sel else (sc.TIER_COLORS[sc.tier_of(tid)] if tid else "#2a3048"),
                                width=2 if sel else 1, dash=() if tid else (4, 3))
            if tid:
                cv.create_image(x0 + 38, y + 42, image=self.icon(tid, 2))
                cv.create_text(x0 + 74, y + 16, anchor="w", text=sc.TRINKET[tid][1], fill=sc.TIER_COLORS[sc.tier_of(tid)], font=(FONT, 10, "bold"))
                cv.create_text(x0 + 74, y + 34, anchor="nw", text=self.effect_line(tid, pw), fill="#dfe3f0", font=(FONT, 8), width=sw - 86)
                self.button(cv, x0 + sw - 78, y + 58, x0 + sw - 6, y + 80, "Take off", "unwear", tid, True, "#6a3a3a", 8)
                self.hits.append((x0, y, x0 + sw - 80, y + 84, "slot", tid))
            else:
                cv.create_text(x0 + sw / 2, y + 42, text="Empty place", fill="#4a5070", font=(FONT, 10))
        y += 96
        # ---- the job
        job = c.job
        cv.create_rectangle(14, y, w - 14, y + 40, fill="#141a28", outline="#2a3048")
        if job:
            tid = job["id"]
            cv.create_image(40, y + 20, image=self.icon(tid, 1))
            cv.create_text(66, y + 12, anchor="w", text="Making: %s" % sc.TRINKET[tid][1], fill="#ffffff", font=(FONT, 10, "bold"))
            cv.create_text(w - 24, y + 12, anchor="e", text="%s left" % dur(job["left"]), fill=GOLD, font=(FONT, 10, "bold"))
            cv.create_rectangle(66, y + 26, w - 24, y + 34, fill="#0a0d14", outline="#2a3048")
            cv.create_rectangle(67, y + 27, 67 + (w - 24 - 67) * c.progress(), y + 33, fill=sc.TIER_COLORS[sc.tier_of(tid)], outline="")
        else:
            cv.create_text(24, y + 20, anchor="w", text="The workbench is free. Pick a trinket below and press Craft.  Trinkets you made stay yours for ever (also after a Transcend).",
                           fill=DIM, font=(FONT, 9))
        y += 52
        # ---- filter and sort
        x = 14
        cv.create_text(x, y + 12, anchor="w", text="Show:", fill=DIM, font=(FONT, 9))
        x += 44
        for key, label in FILTERS:
            bw = 14 + 7 * len(label)
            self.button(cv, x, y, x + bw, y + 24, label, "filter", key, True, "#2f5f8a" if self.filter == key else "#232a3e", 9)
            x += bw + 4
        x += 16
        cv.create_text(x, y + 12, anchor="w", text="Sort by:", fill=DIM, font=(FONT, 9))
        x += 54
        for key, label in SORTS:
            bw = 14 + 7 * len(label)
            self.button(cv, x, y, x + bw, y + 24, label, "sort", key, True, "#2f5f8a" if self.sort == key else "#232a3e", 9)
            x += bw + 4
        y += 36
        # ---- the trinkets
        ids, tier = self.listing()
        cols = max(1, (w - 28 + 10) // (CARD_W + 10))
        cw = (w - 28 - (cols - 1) * 10) // cols
        if not ids:
            cv.create_text(w / 2, y + 40, text="Nothing here.", fill=DIM, font=(FONT, 11))
        for n, tid in enumerate(ids):
            x0 = 14 + (n % cols) * (cw + 10)
            y0 = y + (n // cols) * (CARD_H + 10)
            if y0 + CARD_H >= 0 and y0 <= h:
                self.draw_card(cv, tid, x0, y0, cw, tier, pw)
        rows = (len(ids) + cols - 1) // cols
        end = y + rows * (CARD_H + 10) + 10
        self.max_scroll = max(0.0, end - h + self.scroll + 4)
        if time.perf_counter() < self.msg_until:
            cv.create_rectangle(10, h - 32, min(w - 10, 760), h - 8, fill="#0b0e14", outline="#2e3550")
            cv.create_text(18, h - 20, anchor="w", text=self.msg, fill=GOLD, font=(FONT, 10))
        self.shop.app.draw_orb(cv)

    def effect_line(self, tid, power):
        t = sc.text_of(tid)
        return t

    def draw_card(self, cv, tid, x0, y0, cw, tier, pw):
        m, c = self.m, self.c
        t = sc.tier_of(tid)
        col = sc.TIER_COLORS[t]
        made = tid in c.crafted
        worn = tid in c.worn
        open_ = t <= tier
        dim = not open_
        cv.create_rectangle(x0, y0, x0 + cw, y0 + CARD_H, fill="#161b2a" if not dim else "#10131c", outline=col if open_ else "#2a3048", width=2 if worn else 1)
        cv.create_rectangle(x0, y0, x0 + 5, y0 + CARD_H, fill=col if open_ else "#2a3048", outline="")
        cv.create_image(x0 + 42, y0 + 40, image=self.icon(tid, 2, "color" if open_ else "locked"))
        cv.create_text(x0 + 78, y0 + 14, anchor="w", text=sc.TRINKET[tid][1], fill=col if open_ else "#6a7086", font=(FONT, 10, "bold"))
        cv.create_text(x0 + cw - 8, y0 + 14, anchor="e", text=sc.TIER_NAMES[t] + (" \u00b7 worn" if worn else (" \u00b7 made" if made else "")), fill=DIM, font=(FONT, 8))
        cv.create_text(x0 + 78, y0 + 28, anchor="nw", text=sc.text_of(tid), fill="#dfe3f0" if open_ else "#6a7086", font=(FONT, 8), width=cw - 90)
        by = y0 + CARD_H - 28
        if made:
            if worn:
                self.button(cv, x0 + cw - 92, by, x0 + cw - 8, by + 22, "Take off", "unwear", tid, True, "#6a3a3a", 8)
            else:
                full = len(c.worn) >= c.max_worn
                self.button(cv, x0 + cw - 92, by, x0 + cw - 8, by + 22, "Swap in" if full else "Wear", "wear", tid, True, "#2d6a3a", 8)
            cv.create_text(x0 + 12, by + 11, anchor="w", text="Yours for ever", fill="#7dff8a", font=(FONT, 8))
        elif not open_:
            node = su.NODE_NAMES["Crafting"][{2: 2, 3: 4, 4: 6, 5: 7}[t]]
            cv.create_text(x0 + 12, by + 11, anchor="w", text="Needs the \u201c%s\u201d node (Crafting branch)" % node, fill="#9a7a6a", font=(FONT, 8), width=cw - 24)
        else:
            cost = m.craft_cost(tid)
            parts = []
            for cid, n in cost["mats"].items():
                have = m.garden.mats.get(cid, 0)
                parts.append((("%d %s" % (n, sg.mat_name(cid))) + (" (have %d)" % have if have < n else ""), have >= n))
            if cost["coins"]:
                parts.append(("%s Fish coins" % short_number(cost["coins"]), m.fish.coins >= cost["coins"]))
            lx = x0 + 10
            ly = y0 + CARD_H - 62
            for txt, ok_ in parts:
                cv.create_text(lx, ly, anchor="w", text="\u2022 " + txt, fill="#9be8a8" if ok_ else "#ff9a8a", font=(FONT, 8))
                ly += 13
            cv.create_text(x0 + 10, by + 11, anchor="w", text="Takes %s" % dur(sc.seconds_of(tid, m.pbonus()["craft_speed"])), fill=DIM, font=(FONT, 8))
            self.button(cv, x0 + cw - 92, by, x0 + cw - 8, by + 22, "Craft", "craft", tid, m.can_craft(tid), "#3a5a8a", 8)
