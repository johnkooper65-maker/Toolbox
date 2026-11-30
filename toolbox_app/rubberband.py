"""Click-and-drag selection ("rubber band") for canvases that show tiles or rows: press on the background (or on a
tile and drag), pull a rectangle over some tiles and they are selected. Ctrl adds to what is selected. Near the edge
the canvas scrolls by itself so a long list can be selected in one drag.

The canvas owner supplies two things: `hits(x0, y0, x1, y1)` -> the set of ids whose tile touches that rectangle (in
canvas coordinates), and `on_select(ids)` which is told the new selection while the rectangle is being dragged."""
import tkinter as tk

THRESHOLD = 5            # pixels the pointer must travel before a press becomes a drag (a plain click is still a click)
EDGE = 24                # pixels from the canvas edge where it starts to scroll
SCROLL_MS = 40


class RubberBand:
    def __init__(self, canvas, hits, on_select, accent=None, scrollable=True, scroll_px=None):
        self.canvas = canvas
        self.hits = hits
        self.on_select = on_select
        self.accent = accent or (lambda: "#3b82f6")
        self.scrollable = scrollable
        self.scroll_px = scroll_px    # optional: a canvas with its own scrolling gives a function taking pixels (+ down)
        self.start = None             # (x, y) canvas coordinates of the press
        self.base = set()             # what was already selected (kept when Ctrl was held)
        self.active = False
        self.last = (0, 0)            # last pointer position in widget coordinates
        self._job = None
        self._rect = None

    # ---- the three mouse events (the owner binds them; each takes the Tk event)
    def press(self, event, additive=False, base=None):
        self.start = (self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        self.base = set(base) if (additive and base) else set()
        self.active = False
        self.last = (event.x, event.y)

    def motion(self, event):
        """Returns True while a rectangle is being dragged (the owner then ignores the event)."""
        if self.start is None:
            return False
        self.last = (event.x, event.y)
        if not self.active:
            sx = self.canvas.canvasx(event.x) - self.start[0]
            sy = self.canvas.canvasy(event.y) - self.start[1]
            if abs(sx) < THRESHOLD and abs(sy) < THRESHOLD:
                return False
            self.active = True
            self._start_scroll()
        self._update()
        return True

    def release(self, event=None):
        """Returns True when the press turned into a drag (so it must not also count as a click)."""
        was = self.active
        self.cancel()
        return was

    def cancel(self):
        self.active = False
        self.start = None
        if self._job is not None:
            try:
                self.canvas.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        try:
            self.canvas.delete("rubberband")
        except tk.TclError:
            pass
        self._rect = None

    # ---- inside
    def rect(self):
        """The rectangle in canvas coordinates: (x0, y0, x1, y1) with x0 <= x1, y0 <= y1."""
        cx = self.canvas.canvasx(self.last[0])
        cy = self.canvas.canvasy(self.last[1])
        return (min(self.start[0], cx), min(self.start[1], cy), max(self.start[0], cx), max(self.start[1], cy))

    def _update(self):
        x0, y0, x1, y1 = self.rect()
        c = self.canvas
        color = self.accent()
        if self._rect is None:
            self._rect = c.create_rectangle(x0, y0, x1, y1, outline=color, width=1, dash=(3, 2), fill=color,
                                            stipple="gray12", tags="rubberband")
        else:
            c.coords(self._rect, x0, y0, x1, y1)
            c.itemconfigure(self._rect, outline=color, fill=color)
        c.tag_raise("rubberband")
        self.on_select(self.base | set(self.hits(x0, y0, x1, y1)))

    def _start_scroll(self):
        if self.scrollable and self._job is None:
            self._job = self.canvas.after(SCROLL_MS, self._scroll_tick)

    def _scroll_tick(self):
        self._job = None
        if not self.active:
            return
        try:
            y = self.last[1]
            h = self.canvas.winfo_height()
            step = 0
            if y < EDGE:
                step = -max(1, (EDGE - y) // 4)
            elif y > h - EDGE:
                step = max(1, (y - (h - EDGE)) // 4)
            if step:
                before = self.canvas.canvasy(0)
                if self.scroll_px is not None:
                    self.scroll_px(step * 6)
                else:
                    self.canvas.yview_scroll(step, "units")
                if self.canvas.canvasy(0) != before:
                    self._update()
            self._job = self.canvas.after(SCROLL_MS, self._scroll_tick)
        except tk.TclError:
            self._job = None


def rects_hit(rects, x0, y0, x1, y1):
    """ids of the rectangles (id -> (x, y, w, h)) that touch the box (x0, y0, x1, y1)."""
    return {i for i, (x, y, w, h) in rects.items() if x <= x1 and x + w >= x0 and y <= y1 and y + h >= y0}


class TreeBand:
    """The same drag-a-box selection for a ttk.Treeview that lists rows of equal height (a flat list, like the files
    of an archive). The box is drawn with four thin frames laid over the tree. Rows are chosen by their place in the
    list, so a box can be pulled over rows that are scrolled out of view while the list scrolls by itself."""
    EDGE = 14
    TICK_MS = 45

    def __init__(self, tree, accent=None):
        self.tree = tree
        self.accent = accent or (lambda: "#3b82f6")
        self.start = None             # (x, content_y) of the press; content_y counts from the top of the whole list
        self.base = ()
        self.active = False
        self.last = (0, 0)
        self._job = None
        self._lines = []
        self._rh = 20

    # ---- geometry
    def _kids(self):
        return self.tree.get_children("")

    def _top(self, kids):
        """(index of the first row on screen, its y in the widget)."""
        tree = self.tree
        n = len(kids)
        g = max(0, min(n - 1, int(round(tree.yview()[0] * n))))
        for _ in range(n):
            box = tree.bbox(kids[g])
            if box:
                if g > 0 and tree.bbox(kids[g - 1]):
                    g -= 1
                    continue
                return g, box[1], box[3]
            # the guess was above or below the screen: walk toward it
            below = g + 1 < n and tree.bbox(kids[g + 1])
            g = g + 1 if below else max(0, g - 1)
            if g == 0 and not tree.bbox(kids[0]):
                break
        return 0, 0, self._rh

    def content_y(self, widget_y, kids=None):
        kids = kids if kids is not None else self._kids()
        if not kids:
            return 0
        g, y0, rh = self._top(kids)
        self._rh = rh or self._rh
        return g * self._rh + (widget_y - y0)

    # ---- the events (the owner binds them)
    def press(self, event, base=()):
        kids = self._kids()
        if not kids:
            return False
        self.start = (event.x, self.content_y(event.y, kids))
        self.base = tuple(base)
        self.active = False
        self.last = (event.x, event.y)
        return True

    def motion(self, event):
        if self.start is None:
            return False
        self.last = (event.x, event.y)
        if not self.active:
            if abs(event.x - self.start[0]) < THRESHOLD and abs(event.y - self._anchor_widget_y()) < THRESHOLD:
                return False
            self.active = True
            self._schedule()
        self._update()
        return True

    def release(self, event=None):
        was = self.active
        self.cancel()
        return was

    def cancel(self):
        self.active = False
        self.start = None
        if self._job is not None:
            try:
                self.tree.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        for line in self._lines:
            line.place_forget()

    # ---- inside
    def _anchor_widget_y(self):
        kids = self._kids()
        if not kids:
            return 0
        g, y0, _rh = self._top(kids)
        return self.start[1] - g * self._rh + y0

    def _update(self):
        kids = self._kids()
        if not kids or self.start is None:
            return
        cur_c = self.content_y(self.last[1], kids)
        lo, hi = sorted((self.start[1], cur_c))
        rh = max(1, self._rh)
        i0, i1 = max(0, int(lo // rh)), min(len(kids) - 1, int(hi // rh))
        chosen = list(self.base) + [k for k in kids[i0:i1 + 1] if k not in self.base] if i0 <= i1 else list(self.base)
        self.tree.selection_set(chosen)
        self._draw(self.start[0], self._anchor_widget_y(), self.last[0], self.last[1])

    def _draw(self, x0, y0, x1, y1):
        if not self._lines:
            self._lines = [tk.Frame(self.tree, bd=0, highlightthickness=0) for _ in range(4)]
        color = self.accent()
        w, h = self.tree.winfo_width(), self.tree.winfo_height()
        x0, x1 = sorted((max(0, min(w - 1, x0)), max(0, min(w - 1, x1))))
        y0, y1 = sorted((max(0, min(h - 1, y0)), max(0, min(h - 1, y1))))
        spec = ((x0, y0, x1 - x0 + 1, 1), (x0, y1, x1 - x0 + 1, 1), (x0, y0, 1, y1 - y0 + 1), (x1, y0, 1, y1 - y0 + 1))
        for line, (x, y, ww, hh) in zip(self._lines, spec):
            line.configure(bg=color)
            line.place(x=x, y=y, width=ww, height=hh)
            line.lift()

    def _schedule(self):
        if self._job is None:
            self._job = self.tree.after(self.TICK_MS, self._tick)

    def _tick(self):
        self._job = None
        if not self.active:
            return
        try:
            y = self.last[1]
            h = self.tree.winfo_height()
            head = 24
            if y < head + self.EDGE:
                self.tree.yview_scroll(-1, "units")
                self._update()
            elif y > h - self.EDGE:
                self.tree.yview_scroll(1, "units")
                self._update()
            self._job = self.tree.after(self.TICK_MS, self._tick)
        except tk.TclError:
            self._job = None
