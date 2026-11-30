"""The idle 'rainbow' around the search box on the home screen.

When nobody has touched the menu for IDLE_AFTER seconds, a rainbow ring runs around the search box for SHOW_FOR
seconds, then it is gone for PAUSE_FOR seconds, and it repeats until there is some input again. This file only holds
the timing and the geometry (no window code), so it can be tested without a screen.
"""
import colorsys
import math

IDLE_AFTER = 5.0        # seconds without input before the first rainbow
SHOW_FOR = 3.0          # how long one rainbow lasts
PAUSE_FOR = 5.0         # quiet time between two rainbows
MOVE_PIXELS = 3         # the pointer must really move this far to count as input


class IdleRainbow:
    """Idle timer. activity() on any input; tick(now, allowed) says what to draw right now.

    tick() returns None (draw nothing) or the progress 0..1 through the current rainbow."""

    def __init__(self, now):
        self.last_activity = now

    def activity(self, now):
        self.last_activity = now

    def tick(self, now, allowed=True):
        if not allowed:                       # a dialog is open, the window is hidden, the search box is in use...
            self.last_activity = now          # ...so the 5 seconds start again once it is free
            return None
        t = now - self.last_activity - IDLE_AFTER
        if t < 0:
            return None
        pos = t % (SHOW_FOR + PAUSE_FOR)
        return pos / SHOW_FOR if pos < SHOW_FOR else None


class PointerWatch:
    """Tells real pointer movement from the repeated 'motion' events Windows sends while the mouse stands still."""

    def __init__(self):
        self.last = None

    def moved(self, x, y):
        if self.last is None:
            self.last = (x, y)
            return False
        if abs(x - self.last[0]) >= MOVE_PIXELS or abs(y - self.last[1]) >= MOVE_PIXELS:
            self.last = (x, y)
            return True
        return False


def envelope(progress):
    """0 at the start and end of a rainbow, 1 in the middle (it swells in and fades out)."""
    return math.sin(math.pi * min(1.0, max(0.0, progress))) ** 0.6


EXPAND = 0.22           # share of one rainbow spent sliding out (and the same again sliding back in)
RING_WIDTH = 5.0        # thickness of the coloured band
RING_SHOWN = 3.0        # how far the middle of the band sits outside the search box when fully out


def ease(t):
    """Smooth start and stop (smoothstep)."""
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def reach(progress):
    """How far the ring is out: 0 = completely hidden behind the search box, 1 = fully out. It slides out smoothly
    at the start of a rainbow, stays, and slides back behind the box at the end."""
    p = min(1.0, max(0.0, progress))
    if p < EXPAND:
        return ease(p / EXPAND)
    if p > 1.0 - EXPAND:
        return ease((1.0 - p) / EXPAND)
    return 1.0


def ring_grow(r, width=RING_WIDTH):
    """Distance of the band's middle from the box edge for a reach r: negative while it is tucked away behind the
    box (the box is drawn on top of it), so its outer edge never shows at r = 0."""
    hidden = -(width / 2) - 1.5
    return hidden + (RING_SHOWN - hidden) * r


def spin_at(now, period=2.0):
    """The colours run around the box, once per `period` seconds (from the clock, so they never jump)."""
    return (now % period) / period


def hue_color(h, s=0.85, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def pill_points(x0, y0, x1, y1, n=72, grow=0.0, corner=1.0):
    """n evenly spaced points on the outline of a rounded rectangle, grown outwards by `grow`. corner=1.0 makes
    the ends fully round (a pill); a smaller value gives squarer ends. The first point is at the top middle; the
    list goes clockwise."""
    x0, y0, x1, y1 = x0 - grow, y0 - grow, x1 + grow, y1 + grow
    half_h = (y1 - y0) / 2
    r = max(0.5, half_h * min(1.0, max(0.05, corner)))
    xr, xl = x1 - r, x0 + r
    top_y, bot_y = y0 + r, y1 - r
    horiz = max(0.0, xr - xl)                 # length of the straight top / bottom edges
    vert = max(0.0, bot_y - top_y)            # length of the straight left / right sides
    arc = math.pi * r / 2
    # clockwise from the top middle: half top edge, corner, right side, corner, bottom edge, corner, left side,
    # corner, other half of the top edge
    parts = [("line", (xl + horiz / 2, y0), (xr, y0), horiz / 2),
             ("arc", (xr, top_y), -math.pi / 2, arc),
             ("line", (x1, top_y), (x1, bot_y), vert),
             ("arc", (xr, bot_y), 0.0, arc),
             ("line", (xr, y1), (xl, y1), horiz),
             ("arc", (xl, bot_y), math.pi / 2, arc),
             ("line", (x0, bot_y), (x0, top_y), vert),
             ("arc", (xl, top_y), math.pi, arc),
             ("line", (xl, y0), (xl + horiz / 2, y0), horiz / 2)]
    total = sum(p[-1] for p in parts)
    pts = []
    for i in range(n):
        d = total * i / n
        for part in parts:
            length = part[-1]
            if d <= length or part is parts[-1]:
                if part[0] == "line":
                    t = d / length if length else 0.0
                    (ax, ay), (bx, by) = part[1], part[2]
                    pts.append((ax + (bx - ax) * t, ay + (by - ay) * t))
                else:
                    cx, cy = part[1]
                    a = part[2] + d / r
                    pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
                break
            d -= length
    return pts
