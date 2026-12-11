"""Smooth movement for the card games: every action (a move, a draw, a deal, an undo, a new game, a card dropped in the wrong place) makes the cards
slide, fly out of the stock, or turn over, instead of jumping.

How it works, so the games need almost nothing of their own: draw() paints the cards with card() / back(), and this mixin writes down every call
(kind, card, place, size). Before an action the list of the last picture is kept (snap); after the action the game is "painted" once more
without showing anything (probe) to get the list of the new picture; then each card of the new list is matched to the same card of the old list
and slides from there. A card that was face-down in the same place turns over; cards that come from the stock fly out of it; cards that leave
fly to where the game says (or stay until the others have arrived). While it runs, the moving cards are painted last, so they are on top.

A game that uses it lists CardAnim before CardArt, calls end_anim() when the player touches the board, and in a method that changes the game:
    old = self.snap(); <change the game>; self.animate(old, origin=..., ghost_to=...)
It may define stock_pos() (where cards come from), vanish_pos(undo) (where removed cards go, (x, y) or (x, y, scale)) and deal_origin()."""
import time

import tkinter as tk

from toolbox_app import arcade_audio
from toolbox_app.tools.cardart import CardArt


class _Sink:
    """Stands in for the canvas while the picture is only measured: drawing does nothing."""

    def __init__(self, real):
        self._real = real

    def __getattr__(self, name):
        if name == "find_all":
            return lambda *a, **k: ()
        if name.startswith("create_") or name in ("delete", "move", "scale", "addtag_withtag", "tag_raise", "tag_lower", "itemconfig", "itemconfigure", "coords"):
            return lambda *a, **k: 0
        return getattr(self._real, name)


def ease(p):
    p = 0.0 if p < 0 else 1.0 if p > 1 else p
    return 1 - (1 - p) ** 3


class CardAnim:
    ANIM_BASE, ANIM_PER_UNIT, ANIM_MAX = 0.15, 0.00055, 0.42
    FLIP_S = 0.22
    items = ()                                         # the cards of the last picture: ("c", card, x, y, w, h, shown_height) or ("b", 0, x, y, w, h, None)
    tw = None
    _rec = None
    anim_on = True

    # ---- recording
    def card(self, x, y, n, h=None):
        rec = self._rec
        if rec is not None:
            i = len(rec)
            rec.append(("c", n, x, y, self.CW, self.CH, h))
            if self.tw is not None and i in self.tw["t"]:      # painted later, on top
                return
        CardArt.card(self, x, y, n, h)

    def back(self, x, y):
        rec = self._rec
        if rec is not None:
            i = len(rec)
            rec.append(("b", 0, x, y, self.CW, self.CH, None))
            if self.tw is not None and i in self.tw["t"]:
                return
        CardArt.back(self, x, y)

    def draw_now(self):
        if not self.ok():
            return
        self._rec = []
        try:
            self.draw()
            self.items = self._rec
            if self.tw is not None:
                self.draw_tweens()
        except tk.TclError:
            pass
        finally:
            self._rec = None

    def probe(self):
        """The list of cards the picture would have now, without painting anything."""
        real, self.canvas = self.canvas, _Sink(self.canvas)
        self._rec = []
        saved_tw, self.tw = self.tw, None
        try:
            self.draw()
            return self._rec
        except tk.TclError:
            return []
        finally:
            self.canvas, self.tw, self._rec = real, saved_tw, None

    # ---- hooks for the games
    def stock_pos(self):
        return None

    def vanish_pos(self, undo=False):
        return None

    def deal_origin(self):
        p = self.stock_pos()
        return p if p else (self.BASE[0] / 2 - self.CW / 2, -self.CH - 8)

    def stock_len(self):
        return len(getattr(getattr(self, "game", None), "stock", None) or ())

    # ---- asking for a movement
    def snap(self):
        return {"items": list(self.items), "stock": self.stock_len()}

    def drag_snap(self, d, step):
        """snap() for the moment a dragged stack is let go: the picked-up cards are where the pointer has them."""
        s = self.snap()
        k = len(d["cards"])
        items = s["items"]
        if k and len(items) >= k:
            for j in range(k):
                kind, n, _x, _y, w, h, sh = items[len(items) - k + j]
                items[len(items) - k + j] = (kind, n, d["x"], d["y"] + j * step, w, h, sh)
        return s

    def animate(self, old, origin=None, ghost_to=None, fresh=False, stagger=0.0, undo=None, speed=1.0):
        """The game has changed since `old` (from snap()): paint it and let the cards move from the old places. Returns how long it takes (seconds)."""
        self.tw = None
        if not self.anim_on or not old:
            self.draw_now()
            return 0.0
        new = self.probe()
        if undo is not None:                                     # work out where cards come from / go to from the stock count
            ds = self.stock_len() - old["stock"]
            if ds < 0:
                origin = origin or self.stock_pos()
            elif ds > 0:
                ghost_to = ghost_to or self.stock_pos()
            if undo and ds == 0 and origin is None:
                origin = self.vanish_pos(True)
            if not undo and ds <= 0 and ghost_to is None:
                ghost_to = self.vanish_pos(False)
        tw = self._build(old["items"], new, origin, ghost_to, fresh, stagger, speed)
        if not tw["t"] and not tw["ghosts"]:
            self.draw_now()
            return 0.0
        tw["t0"] = time.perf_counter()
        self.tw = tw
        self.items = new
        self.deal_sound(tw, origin)
        self.start_loop()
        self.draw_now()
        return tw["total"]

    @staticmethod
    def sfx(name):
        """The card games make card sounds (the games ask for their old beeps by name: they are turned into card sounds)."""
        return arcade_audio.play_card(name)

    def deal_sound(self, tw, origin):
        """A whole deal is a shuffle or a riffle, not a click per card."""
        if not origin:
            return
        n = sum(1 for v in tw["t"].values() if abs(v["x0"] - origin[0]) < 1 and abs(v["y0"] - origin[1]) < 1)
        if n >= 20:
            self.sfx("card_shuffle")
        elif n >= 6:
            self.sfx("card_fan")

    def end_anim(self):
        """Finish at once (the player did something): the cards are where they belong."""
        if self.tw is not None:
            self.tw = None
            self.draw_now()

    def anim_tick(self):
        tw = self.tw
        if tw is not None and time.perf_counter() - tw["t0"] >= tw["total"]:
            self.tw = None

    def anim_busy(self):
        return self.tw is not None

    # ---- building
    def _dur(self, x0, y0, x1, y1, speed):
        dist = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        return min(self.ANIM_MAX, self.ANIM_BASE + dist * self.ANIM_PER_UNIT) / speed

    def _build(self, old, new, origin, ghost_to, fresh, stagger, speed):
        t, ghosts = {}, []
        used_old, done_new = set(), set()

        def add(ni, x0, y0, w0, h0, delay=0.0, flip=None, kind=None):
            kd, n, x1, y1, w1, h1, sh = new[ni]
            dur = self.FLIP_S / speed if flip else self._dur(x0, y0, x1, y1, speed)
            t[ni] = {"kind": kd, "n": n, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "w0": w0, "h0": h0, "w1": w1, "h1": h1, "delay": delay, "dur": dur, "flip": flip}

        if not fresh:
            groups = {}
            for i, it in enumerate(old):
                groups.setdefault((it[0], it[1] if it[0] == "c" else 0), []).append(i)
            newg = {}
            for i, it in enumerate(new):
                newg.setdefault((it[0], it[1] if it[0] == "c" else 0), []).append(i)
            for key, nis in newg.items():
                ois = groups.get(key, [])
                if not ois:
                    continue
                pairs = sorted(((new[ni][2] - old[oi][2]) ** 2 + (new[ni][3] - old[oi][3]) ** 2, oi, ni) for oi in ois for ni in nis)
                for _d, oi, ni in pairs:
                    if oi in used_old or ni in done_new:
                        continue
                    used_old.add(oi)
                    done_new.add(ni)
                    o, nw = old[oi], new[ni]
                    if abs(o[2] - nw[2]) > 0.5 or abs(o[3] - nw[3]) > 0.5 or abs(o[4] - nw[4]) > 0.5:
                        add(ni, o[2], o[3], o[4], o[5])
            # a card that was face-down in the same place is turned over (and the other way round)
            rest_old = [i for i in range(len(old)) if i not in used_old]
            for ni in [i for i in range(len(new)) if i not in done_new]:
                nw = new[ni]
                for oi in rest_old:
                    o = old[oi]
                    if o[0] != nw[0] and abs(o[2] - nw[2]) < 3 and abs(o[3] - nw[3]) < 3:
                        used_old.add(oi)
                        rest_old.remove(oi)
                        done_new.add(ni)
                        add(ni, o[2], o[3], o[4], o[5], flip="open" if nw[0] == "c" else "close")
                        t[ni]["old_n"] = o[1]
                        break
        # cards that come from the stock (or from above, in a new deal)
        fresh_new = sorted((i for i in range(len(new)) if i not in done_new), key=lambda i: (new[i][3], new[i][2], i))
        if origin and fresh_new:
            ox, oy = origin[0], origin[1]
            for rank, ni in enumerate(fresh_new):
                add(ni, ox, oy, new[ni][4], new[ni][5], delay=rank * stagger / speed)
        # cards that are gone
        for oi in range(len(old)):
            if oi in used_old:
                continue
            o = old[oi]
            if ghost_to:
                gs = ghost_to[2] if len(ghost_to) > 2 else 1.0
                dur = self._dur(o[2], o[3], ghost_to[0], ghost_to[1], speed)
                ghosts.append({"kind": o[0], "n": o[1], "x0": o[2], "y0": o[3], "x1": ghost_to[0], "y1": ghost_to[1], "w0": o[4], "h0": o[5],
                               "w1": o[4] * gs, "h1": o[5] * gs, "delay": 0.0, "dur": dur, "flip": None})
            elif not fresh:
                ghosts.append({"kind": o[0], "n": o[1], "x0": o[2], "y0": o[3], "x1": o[2], "y1": o[3], "w0": o[4], "h0": o[5], "w1": o[4], "h1": o[5],
                               "delay": 0.0, "dur": 0.0, "flip": None, "hold": True})
        total = max([d["delay"] + d["dur"] for d in t.values()] + [d["delay"] + d["dur"] for d in ghosts if not d.get("hold")] + [0.0])
        for g in ghosts:
            if g.get("hold"):
                g["dur"] = total
        return {"t": t, "ghosts": ghosts, "total": total + 0.02}

    # ---- painting the moving cards
    def draw_tweens(self):
        tw = self.tw
        now = time.perf_counter() - tw["t0"]
        for g in tw["ghosts"]:
            self._draw_tween(g, now, ghost=True)
        for ni in sorted(tw["t"], key=lambda i: (tw["t"][i]["delay"], i)):
            self._draw_tween(tw["t"][ni], now)

    def _draw_tween(self, d, now, ghost=False):
        p = (now - d["delay"]) / d["dur"] if d["dur"] > 0 else 1.0
        e = ease(p)
        x = d["x0"] + (d["x1"] - d["x0"]) * e
        y = d["y0"] + (d["y1"] - d["y0"]) * e
        w = d["w0"] + (d["w1"] - d["w0"]) * e
        h = d["h0"] + (d["h1"] - d["h0"]) * e
        kind, sx = d["kind"], 1.0
        n = d["n"]
        if d["flip"]:
            q = 0.0 if p < 0 else 1.0 if p > 1 else p
            sx = max(0.04, abs(1 - 2 * q))
            if d["flip"] == "open":                                # face-down turning face-up: the back first, then the card
                show_front = q >= 0.5
            else:                                                  # face-up turning face-down: the card first, then the back
                show_front = q < 0.5
                n = d.get("old_n", n)
            kind = "c" if show_front else "b"
        saved = (self.CW, self.CH)
        self.CW, self.CH = w, h
        c = self.canvas
        try:
            last = max(c.find_all(), default=0) if sx != 1.0 else 0
            if kind == "c":
                CardArt.card(self, x, y, n)
            else:
                CardArt.back(self, x, y)
            if sx != 1.0:
                tag = "flip%d" % id(d)
                for item in c.find_all():
                    if item > last:
                        c.addtag_withtag(tag, item)
                c.scale(tag, self.ox + (x + w / 2) * self.k, 0, sx, 1)
        finally:
            self.CW, self.CH = saved
