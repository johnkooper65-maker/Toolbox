"""RGB mode: a colour that glides smoothly through the whole rainbow, for the accent colour and the header clock
(Settings > Appearance). This file only holds the maths, so it can be tested without a screen.

Both the accent and the clock read the colour from the same clock, so they always show the same hue together."""
import colorsys

RGB = "rgb"                  # the value saved in the settings when RGB mode is on
PERIOD = 14.0                # seconds for one trip around the rainbow
STEPS = 360                  # the colour is rounded to one of this many hues (keeps the palette cache small)


def is_rgb(value):
    return isinstance(value, str) and value.lower() == RGB


def hue_at(now, period=PERIOD, steps=STEPS):
    """The hue (0..1) at time `now` (seconds), moving evenly round the colour wheel and rounded to `steps` steps."""
    return int(((now % period) / period) * steps) / steps


def _hex(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def accent_color(now):
    """The accent colour at time `now`: strong but not neon, so white / black text on it stays readable."""
    return _hex(hue_at(now), 0.78, 0.86)


def clock_color(now):
    """The clock text colour at time `now`: brighter, it is only text on a dark or light background."""
    return _hex(hue_at(now), 0.62, 1.0)
