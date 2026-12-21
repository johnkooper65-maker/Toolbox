"""The Shrine page of the slot machine shop (36.2): Wish tickets, the wish buttons, what the wishes gave (put one in a place, or leave it), the places for divine
blessings (each one can be switched on and off; a blessing only exists in a place) and the codex of all 30 blessings. One canvas, redrawn every frame; the clickable boxes are in self.hits. The rules are in slots_gacha.py (no Tk there)."""
import time

from toolbox_app import slots_gacha as sga
from toolbox_app import slots_upgrades as su

FONT = "Segoe UI"
BG, PANEL, TXT, DIM, GOLD = "#0d0f16", "#141824", "#e6e8f0", "#8a90a4", "#ffd86b"
GOOD, BAD = "#8dffa0", "#ff9a8a"
CARD_W, CARD_H = 300, 128
FILTERS = (("all", "All"), ("seen", "Wished for"), ("new", "Not yet"), ("on", "In a place"))
SORTS = (("stars", "Stars"), ("name", "Name"))
STAR_CH = "\u2605"


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class ShrinePage:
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
        self.sort = "stars"
        self.sel_pending = None                              # the wish result that is picked up (click a place to put it there)
        self.last = []                                       # the results of the last wishes
        self.sure = (-1, 0.0)                                # (place, until when): "Let go" asks once more
        self.flash = (0.0, "#ffffff")                        # (until when, colour): a flash over the results of a 4-star or 5-star
        self.msg, self.msg_until = "", 0.0

    @property
    def m(self):
        return self.shop.app.machine

    @property
    def g(self):
        return self.shop.app.machine.gacha

    def say(self, text, secs=4.0):
        self.msg, self.msg_until = text, time.perf_counter() + secs

    def scroll_by(self, px):
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + px))

    def icon(self, bid, scale, state="color"):
        return self.shop.photo("bless_" + bid, scale, state)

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
                self.act(kind, arg)
                return
        self.sel_pending = None

    def act(self, kind, arg):
        m, app, g = self.m, self.shop.app, self.g
        if kind == "filter":
            self.filter, self.scroll = arg, 0.0
        elif kind == "sort":
            self.sort, self.scroll = arg, 0.0
        elif kind == "wish":
            n = min(arg, g.tickets)
            if n <= 0:
                app.sfx("error")
                self.say("No Wish tickets. They turn up in big wins, in treasure chests while fishing and now and then in the garden.")
                return
            res = m.gacha_wish(n)
            self.last = res
            self.sel_pending = 0 if len(g.pending) == 1 else None
            best = max(r["stars"] for r in res)
            if best >= 5:
                self.flash = (time.perf_counter() + 2.5, sga.STAR_COLORS[5])
                app.sfx("jackpot")
            elif best == 4:
                self.flash = (time.perf_counter() + 1.5, sga.STAR_COLORS[4])
                app.sfx("good2")
            else:
                app.sfx("sparkle")
            back = sum(r["back"] for r in res)
            ups = sum(1 for r in res if r["held"] and not r["back"])
            if back or ups:
                self.say("%s%s" % ("%d blessing%s in your places got stronger. " % (ups, "" if ups == 1 else "s") if ups else "",
                                   "%d ticket%s came back from blessings that were at the top level." % (back, "" if back == 1 else "s") if back else ""))
            app.gacha_changed()
        elif kind == "pick":
            self.sel_pending = arg if self.sel_pending != arg else None
        elif kind == "put":
            if self.sel_pending is None or self.sel_pending >= len(g.pending):
                return
            bid = g.pending[self.sel_pending]["id"]
            old = m.gacha_take(self.sel_pending, arg)
            if old is not None:
                app.sfx("place")
                self.sel_pending = None
                self.say("%s is in place %d%s." % (sga.name(bid), arg + 1, (" (%s is gone)" % sga.name(old)) if old else ""))
                app.gacha_changed()
        elif kind == "toggle":
            r = m.gacha_toggle(arg)
            if r is not None:
                app.sfx("tick")
                app.gacha_changed()
        elif kind == "release":
            if self.sure[0] == arg and self.sure[1] > time.perf_counter():
                if m.gacha_release(arg):
                    app.sfx("tick")
                    self.sure = (-1, 0.0)
                    app.gacha_changed()
            else:
                self.sure = (arg, time.perf_counter() + 3.0)
        elif kind == "leave":
            g.leave_pending()
            self.sel_pending = None
            app.gacha_changed()

    # ---------------------------------------------------------------- drawing
    def button(self, cv, x0, y0, x1, y1, text, kind, arg, enabled=True, col="#2a3350", size=9):
        hov = enabled and self.hover == (kind, arg)
        cv.create_rectangle(x0, y0, x1, y1, fill=mix(col, "#ffffff", .15) if hov else (col if enabled else "#171a24"), outline="#4a5478" if enabled else "#242836")
        cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, fill="#ffffff" if enabled else "#5a6070", font=(FONT, size, "bold"))
        if enabled:
            self.hits.append((x0, y0, x1, y1, kind, arg))

    def listing(self):
        g = self.g
        ids = [b[0] for b in sga.BLESSINGS]
        if self.filter == "seen":
            ids = [b for b in ids if b in g.seen]
        elif self.filter == "new":
            ids = [b for b in ids if b not in g.seen]
        elif self.filter == "on":
            ids = [b for b in ids if b in g.slots]
        if self.sort == "name":
            ids.sort(key=lambda b: sga.name(b))
        else:
            ids.sort(key=lambda b: (-sga.stars(b), sga.name(b)))
        return ids

    def lines(self, bid, level, power, bad_only=False):
        good, bad = sga.text_of(bid, level, power)
        return good, bad

    def frame_update(self, now, dt):
        cv = self.cv
        m, g = self.m, self.g
        cv.delete("all")
        self.hits = []
        w, h = max(560, cv.winfo_width()), max(360, cv.winfo_height())
        cv.create_rectangle(0, 0, w, h, fill=BG, outline="")
        raw = m.pbonus()
        power = m._raw_pbonus()["gacha_power"]
        y = 10 - self.scroll
        # ---- tickets and the wish buttons
        cv.create_image(34, y + 26, image=self.shop.photo("ticket", 3, "color"))
        cv.create_text(64, y + 12, anchor="w", text="Wish tickets: %d" % g.tickets, fill=GOLD, font=(FONT, 16, "bold"))
        cv.create_text(64, y + 38, anchor="w", text="Found in big wins, in treasure chests while fishing and now and then when you harvest.   %d found in all, %d wishes made."
                       % (g.found, g.pulls), fill=DIM, font=(FONT, 9))
        bx = w - 14
        for n in (10, 1):
            bw = 118
            self.button(cv, bx - bw, y + 6, bx, y + 40, "Wish x%d" % n, "wish", n, g.tickets >= 1 and (n == 1 or g.tickets >= 1), "#7a4aa8" if n == 10 else "#3a5a8a", 11)
            bx -= bw + 8
        y += 52
        # ---- the pity
        r5 = m.gacha_rate5()
        cv.create_rectangle(14, y, w - 14, y + 44, fill="#141a28", outline="#2a3048")
        cv.create_text(24, y + 13, anchor="w", text="5 stars: chance on the next wish %.1f%%   \u00b7   %d wishes since the last one (a sure 5-star at %d)" % (r5 * 100, g.pity5, sga.HARD_PITY),
                       fill="#dfe3f0", font=(FONT, 9))
        cv.create_rectangle(24, y + 26, w - 24, y + 36, fill="#0a0d14", outline="#2a3048")
        cv.create_rectangle(25, y + 27, 25 + (w - 50) * min(1.0, g.pity5 / float(sga.HARD_PITY)), y + 35, fill=sga.STAR_COLORS[5], outline="")
        cv.create_text(w - 24, y + 13, anchor="e", text="4 stars or better at least every %d wishes (%d to go)" % (sga.FOUR_PITY, max(0, sga.FOUR_PITY - g.pity4)), fill=sga.STAR_COLORS[4], font=(FONT, 9))
        y += 56
        # ---- what the wishes gave
        n_open = m.gacha_slots()
        if self.last:
            show = self.last[-10:]
            cv.create_text(14, y + 8, anchor="w", text="Your last wish%s" % ("" if len(self.last) == 1 else "es"), fill=GOLD, font=(FONT, 11, "bold"))
            if g.pending:
                cv.create_text(150, y + 8, anchor="w", text="Click one, then click the place it goes to (it replaces what is there). Whatever you leave is gone with your next wish.",
                               fill=DIM, font=(FONT, 8))
                self.button(cv, w - 124, y - 4, w - 14, y + 20, "Leave them", "leave", None, True, "#5a4a3a", 8)
            y += 22
            fl = self.flash[0] > time.perf_counter()
            bw = 62
            pend_ids = [p["id"] for p in g.pending]
            used = set()
            for i, r in enumerate(show):
                x0 = 14 + i * (bw + 6)
                col = sga.STAR_COLORS[r["stars"]]
                pi = None
                if not r["held"]:                                   # (the wish is still waiting: find its place in the list of what waits)
                    for k, pid in enumerate(pend_ids):
                        if pid == r["id"] and k not in used:
                            pi = k
                            used.add(k)
                            break
                sel = pi is not None and pi == self.sel_pending
                gone = not r["held"] and pi is None
                cv.create_rectangle(x0, y, x0 + bw, y + 78, fill=mix("#141824", col, .35 if fl and r["stars"] >= 4 else .12), outline=GOLD if sel else col,
                                    width=3 if sel else (2 if r["stars"] >= 4 else 1))
                cv.create_image(x0 + bw / 2, y + 30, image=self.icon(r["id"], 2, "locked" if gone else "color"))
                cv.create_text(x0 + bw / 2, y + 56, text=STAR_CH * r["stars"], fill=col, font=(FONT, 7 if r["stars"] == 5 else 8, "bold"))
                cv.create_text(x0 + bw / 2, y + 69, text=("Lv %d" % r["level"] if r["held"] else ("taken" if gone else "tap")), fill="#ffffff" if not gone else DIM,
                               font=(FONT, 7, "bold"))
                if pi is not None:
                    self.hits.append((x0, y, x0 + bw, y + 78, "pick", pi))
            sel_id = pend_ids[self.sel_pending] if self.sel_pending is not None and self.sel_pending < len(pend_ids) else None
            nm = sel_id or show[-1]["id"]
            lvl = 1 if sel_id else show[-1]["level"]
            tx = 14 + len(show) * (bw + 6) + 8
            cv.create_text(tx, y + 14, anchor="w", text=sga.name(nm), fill=sga.STAR_COLORS[sga.stars(nm)], font=(FONT, 11, "bold"))
            gd, bd = self.lines(nm, lvl, power)
            cv.create_text(tx, y + 32, anchor="nw", text="\n".join(gd), fill=GOOD, font=(FONT, 9))
            cv.create_text(tx, y + 32 + 14 * max(1, len(gd)), anchor="nw", text="\n".join(bd), fill=BAD, font=(FONT, 9))
            y += 90
        # ---- the places
        cv.create_text(14, y + 8, anchor="w", text="Places for blessings (%d of %d open)" % (n_open, sga.MAX_SLOTS), fill=GOLD, font=(FONT, 12, "bold"))
        cv.create_text(w - 14, y + 8, anchor="e", text="A blessing only exists in a place. Switch one off and its price goes away with its good.   Blessings give +%d%% more good (Shrine nodes)." % round(power * 100),
                       fill=DIM, font=(FONT, 8))
        y += 24
        sw = min(380, (w - 28 - 2 * 10) // sga.MAX_SLOTS)
        have_pick = self.sel_pending is not None and self.sel_pending < len(g.pending)
        for i in range(sga.MAX_SLOTS):
            x0 = 14 + i * (sw + 10)
            if i >= n_open:
                cv.create_rectangle(x0, y, x0 + sw, y + 96, fill="#0f121b", outline="#242836", dash=(4, 3))
                node = su.NODE_NAMES["Shrine"][2 if i == 1 else 5]
                cv.create_text(x0 + sw / 2, y + 48, text="Closed: needs the \u201c%s\u201d node (Shrine branch)" % node, fill="#5a6070", font=(FONT, 9), width=sw - 20)
                continue
            bid = g.slots[i]
            on = g.is_on(i)
            col = sga.STAR_COLORS[sga.stars(bid)] if bid else "#2a3048"
            cv.create_rectangle(x0, y, x0 + sw, y + 96, fill="#1a2032" if bid else "#111520", outline=GOLD if have_pick else col, width=2 if have_pick or (bid and on) else 1,
                                dash=() if bid or have_pick else (4, 3))
            if bid:
                cv.create_image(x0 + 36, y + 38, image=self.icon(bid, 2, "color" if on else "locked"))
                cv.create_text(x0 + 70, y + 14, anchor="w", text=sga.name(bid), fill=col if on else "#6a7086", font=(FONT, 10, "bold"))
                cv.create_text(x0 + sw - 8, y + 14, anchor="e", text="%s  Lv %d" % (STAR_CH * sga.stars(bid), g.levels[bid]), fill=col, font=(FONT, 8))
                gd, bd = self.lines(bid, g.levels[bid], power)
                cv.create_text(x0 + 70, y + 30, anchor="nw", text="\n".join(gd), fill=GOOD if on else "#4a6a50", font=(FONT, 8), width=sw - 80)
                cv.create_text(x0 + 70, y + 30 + 12 * max(1, len(gd)), anchor="nw", text="\n".join(bd), fill=BAD if on else "#6a4a46", font=(FONT, 8), width=sw - 80)
                if have_pick:
                    self.button(cv, x0 + 8, y + 70, x0 + sw - 8, y + 90, "Put %s here (replaces this one)" % sga.name(g.pending[self.sel_pending]["id"]), "put", i, True, "#7a4aa8", 8)
                else:
                    self.button(cv, x0 + 8, y + 70, x0 + 90, y + 90, "On" if on else "Off", "toggle", i, True, "#2d6a3a" if on else "#5a4a3a", 8)
                    sure = self.sure[0] == i and self.sure[1] > time.perf_counter()
                    self.button(cv, x0 + sw - 96, y + 70, x0 + sw - 8, y + 90, "Sure?" if sure else "Let go", "release", i, True, "#a03a3a" if sure else "#6a3a3a", 8)
            else:
                cv.create_text(x0 + sw / 2, y + 40, text="Empty place", fill="#4a5070", font=(FONT, 10))
                if have_pick:
                    self.button(cv, x0 + 8, y + 70, x0 + sw - 8, y + 90, "Put %s here" % sga.name(g.pending[self.sel_pending]["id"]), "put", i, True, "#7a4aa8", 8)
        y += 108
        cv.create_text(14, y + 4, anchor="w", text="Codex: every blessing there is", fill=GOLD, font=(FONT, 12, "bold"))
        y += 22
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
        cv.create_text(w - 14, y + 12, anchor="e", text="%d of %d wished for" % (len(g.seen), len(sga.BLESSINGS)), fill=DIM, font=(FONT, 9))
        y += 36
        # ---- the collection
        ids = self.listing()
        cols = max(1, (w - 28 + 10) // (CARD_W + 10))
        cw = (w - 28 - (cols - 1) * 10) // cols
        if not ids:
            cv.create_text(w / 2, y + 40, text="Nothing here.", fill=DIM, font=(FONT, 11))
        for n, bid in enumerate(ids):
            x0 = 14 + (n % cols) * (cw + 10)
            y0 = y + (n // cols) * (CARD_H + 10)
            if y0 + CARD_H >= 0 and y0 <= h:
                self.draw_card(cv, bid, x0, y0, cw, power)
        rows = (len(ids) + cols - 1) // cols
        end = y + rows * (CARD_H + 10) + 10
        self.max_scroll = max(0.0, end - h + self.scroll + 4)
        if time.perf_counter() < self.msg_until:
            cv.create_rectangle(10, h - 32, min(w - 10, 900), h - 8, fill="#0b0e14", outline="#2e3550")
            cv.create_text(18, h - 20, anchor="w", text=self.msg, fill=GOLD, font=(FONT, 10))
        self.shop.app.draw_orb(cv)

    def draw_card(self, cv, bid, x0, y0, cw, power):
        g = self.g
        st = sga.stars(bid)
        col = sga.STAR_COLORS[st]
        seen = bid in g.seen
        placed = bid in g.slots
        lvl = g.levels.get(bid, 1)
        cv.create_rectangle(x0, y0, x0 + cw, y0 + CARD_H - 20, fill="#161b2a", outline=col if seen or placed else "#2a3048", width=2 if placed else 1)
        cv.create_rectangle(x0, y0, x0 + 5, y0 + CARD_H - 20, fill=col, outline="")
        cv.create_image(x0 + 42, y0 + 40, image=self.icon(bid, 2, "color" if seen or placed else "locked"))
        cv.create_text(x0 + 78, y0 + 14, anchor="w", text=sga.name(bid), fill=col, font=(FONT, 10, "bold"))
        cv.create_text(x0 + cw - 8, y0 + 14, anchor="e", text=STAR_CH * st, fill=col, font=(FONT, 9, "bold"))
        gd, bd = self.lines(bid, lvl, power)
        cv.create_text(x0 + 78, y0 + 30, anchor="nw", text="\n".join(gd), fill=GOOD, font=(FONT, 8), width=cw - 90)
        cv.create_text(x0 + 78, y0 + 30 + 12 * max(1, len(gd)), anchor="nw", text="\n".join(bd), fill=BAD, font=(FONT, 8), width=cw - 90)
        cv.create_text(x0 + 78, y0 + CARD_H - 62, anchor="nw", text=sga.BLESSING[bid][6], fill=DIM, font=(FONT, 7), width=cw - 90)
        cv.create_text(x0 + 12, y0 + CARD_H - 30, anchor="w", text=("In a place (Lv %d)" % lvl) if placed else ("Wished for" if seen else "Not wished for yet"),
                       fill="#7dff8a" if placed else (DIM if seen else "#7a7088"), font=(FONT, 8))
