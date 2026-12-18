"""The main-menu icon grid: generated icons, hover tooltips, right-click customization
(rename / change picture) and an optional background image."""
import math
import os
import re
import sys
import time
from pathlib import Path
import threading
import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont

from toolbox_app import dpi, media, menulayout, news, rainbow
from toolbox_app.core import DATA_DIR
from toolbox_app.rubberband import RubberBand
from toolbox_app.scroll import install_wheel, scroll_batched
from toolbox_app.secret_pickaxe import PickaxeSecret, TAG as SECRET_TAG
from toolbox_app.snow import Snow
from toolbox_app.theme import fnt, mix

def _ctrl_held(event):
    return bool(event.state & 0x4) or bool(event.state & 0x20000 and sys.platform.startswith("win"))


SEARCH_ROOM = 66          # free space kept for the floating search box (below the grid / above the list)
SEARCH_HINT = "Search apps…"
SEARCH_MARGIN = 16        # distance of the search bar from the edge of the menu
SEARCH_ANCHORS = ("tl", "t", "tr", "l", "r", "bl", "b", "br")      # where Shift+drag can put it (grid view only)
SEARCH_SIDES = ("l", "r")                  # on the sides it shrinks to a magnifying glass
SB_ANIM_S = 0.28          # seconds the bar takes to glide / grow / shrink
ANIM_MS = 320             # how long tiles take to glide to their new place
TILE_W, TILE_H = 132, 132
TILE_PAD = 4
ICON_PX = 84
LIST_ICON_PX = 46         # icon size in the list layout
LIST_ROW_H = 68
LIST_ROW_GAP = 6
LIST_MAX_W = 780
TOOLTIP_DELAY_MS = 700    # hover this long over an icon to see its description
RUNNING_TIP_TITLE = "App is running in the background"
RUNNING_TIP_HINT = "Right-click the app to close the background process."
RUNNING_TIP_TITLE = "App is running in the background"
RUNNING_TIP_HINT = "Right-click the app to close the background process."
LABEL_MAX_CHARS = 30      # longer (renamed) labels are shortened with "..." under the icon
MAX_NAME_CHARS = 40
BACKGROUND_MAX_PX = 2560
DEFAULT_COLORS = [("#ff9a9e", "#e0527e"), ("#a18cd1", "#5b5bd6"), ("#43e97b", "#0f9b8e"),
                  ("#4facfe", "#1a5fb4"), ("#f6d365", "#f08a24"), ("#fa709a", "#c2386c")]
WHITE = (255, 255, 255, 255)

_IMG = "*.png *.jpg *.jpeg *.jfif *.webp *.bmp *.tif *.tiff"
_ANIM = "*.gif *.mp4 *.m4v *.mov *.webm *.mkv"
IMAGE_FILETYPES = [("Pictures, GIFs and videos", f"{_IMG} {_ANIM}"), ("Pictures", _IMG),
                   ("GIFs and videos (MP4)", _ANIM), ("All files", "*.*")]
MAX_ICON_FRAMES = 100


# =============================== ICON DRAWING =================================
# All shapes are original and drawn with Pillow, so nothing has to ship next to the exe.

def _glyph_download(d, S, c):
    cx = S / 2
    d.rounded_rectangle([cx - .07 * S, .20 * S, cx + .07 * S, .52 * S], radius=.03 * S, fill=WHITE)
    d.polygon([(cx - .21 * S, .46 * S), (cx + .21 * S, .46 * S), (cx, .69 * S)], fill=WHITE)
    w = int(.07 * S)
    d.line([(.23 * S, .62 * S), (.23 * S, .79 * S), (.77 * S, .79 * S), (.77 * S, .62 * S)],
           fill=WHITE, width=w, joint="curve")
    for x, y in ((.23, .62), (.77, .62)):
        d.ellipse([x * S - w / 2, y * S - w / 2, x * S + w / 2, y * S + w / 2], fill=WHITE)


def _glyph_music(d, S, c):
    # two eighth-note heads joined by one beam; the beam spans exactly from the left stem to the right stem
    dx = .02
    sw = .055 * S                                          # stem width
    lx, rx = (.34 + dx) * S, (.66 + dx) * S                # centre of each note head
    for x in (lx, rx):
        d.ellipse([x - .11 * S, .62 * S, x + .07 * S, .78 * S], fill=WHITE)
    stems = [(x + .07 * S - sw, x + .07 * S) for x in (lx, rx)]
    xl, xr = stems[0][0], stems[1][1]
    d.rectangle([stems[0][0], .30 * S, stems[0][1], .70 * S], fill=WHITE)
    d.rectangle([stems[1][0], .24 * S, stems[1][1], .70 * S], fill=WHITE)
    d.polygon([(xl, .27 * S), (xr, .20 * S), (xr, .31 * S), (xl, .38 * S)], fill=WHITE)   # beam


def _glyph_tag(d, S, c):
    d.polygon([(.15 * S, .50 * S), (.34 * S, .27 * S), (.82 * S, .27 * S),
               (.82 * S, .73 * S), (.34 * S, .73 * S)], fill=WHITE)
    d.ellipse([.31 * S, .45 * S, .41 * S, .55 * S], fill=c)
    d.rounded_rectangle([.52 * S, .40 * S, .73 * S, .46 * S], radius=.02 * S, fill=c)
    d.rounded_rectangle([.52 * S, .54 * S, .67 * S, .60 * S], radius=.02 * S, fill=c)


def _glyph_slides(d, S, c):
    d.rounded_rectangle([.28 * S, .20 * S, .84 * S, .62 * S], radius=.05 * S, fill=(255, 255, 255, 150))
    d.rounded_rectangle([.16 * S, .34 * S, .74 * S, .80 * S], radius=.05 * S, fill=WHITE)
    d.ellipse([.25 * S, .41 * S, .35 * S, .51 * S], fill=c)
    d.polygon([(.20 * S, .76 * S), (.40 * S, .54 * S), (.51 * S, .67 * S),
               (.59 * S, .59 * S), (.70 * S, .76 * S)], fill=c)


def _glyph_person(d, S, c):
    d.ellipse([.37 * S, .20 * S, .63 * S, .46 * S], fill=WHITE)
    d.pieslice([.22 * S, .52 * S, .78 * S, 1.08 * S], 180, 360, fill=WHITE)


def _glyph_cube(d, S, c):
    cx, cy, r = S / 2, S / 2 + .01 * S, .30 * S
    top = [(cx, cy - r), (cx + .866 * r, cy - r / 2), (cx, cy), (cx - .866 * r, cy - r / 2)]
    left = [(cx - .866 * r, cy - r / 2), (cx, cy), (cx, cy + r), (cx - .866 * r, cy + r / 2)]
    right = [(cx + .866 * r, cy - r / 2), (cx + .866 * r, cy + r / 2), (cx, cy + r), (cx, cy)]
    d.polygon(top, fill=WHITE)
    d.polygon(left, fill=(255, 255, 255, 170))
    d.polygon(right, fill=(255, 255, 255, 110))
    gap = max(2, int(.012 * S))
    for a, b in (((cx, cy), (cx, cy + r)), ((cx, cy), (cx - .866 * r, cy - r / 2)),
                 ((cx, cy), (cx + .866 * r, cy - r / 2))):
        d.line([a, b], fill=c, width=gap)


def _glyph_mouse(d, S, c):
    x1, x2, y1, y2 = .32 * S, .68 * S, .15 * S, .85 * S
    d.rounded_rectangle([x1, y1, x2, y2], radius=.18 * S, fill=WHITE)
    d.line([(x1, .46 * S), (x2, .46 * S)], fill=c, width=max(2, int(.022 * S)))
    d.line([(S / 2, y1 + .02 * S), (S / 2, .46 * S)], fill=c, width=max(2, int(.022 * S)))
    d.rounded_rectangle([.47 * S, .26 * S, .53 * S, .38 * S], radius=.03 * S, fill=c)


def _glyph_keyboard(d, S, c):
    d.rounded_rectangle([.12 * S, .30 * S, .88 * S, .72 * S], radius=.07 * S, fill=WHITE)
    k, gap = .085 * S, .028 * S
    for row, (n, y) in enumerate(((6, .36), (5, .47))):
        x0 = .5 * S - (n * k + (n - 1) * gap) / 2
        for i in range(n):
            x = x0 + i * (k + gap)
            d.rounded_rectangle([x, y * S, x + k, y * S + k], radius=.015 * S, fill=c)
    d.rounded_rectangle([.30 * S, .585 * S, .70 * S, .585 * S + k * .85], radius=.015 * S, fill=c)


def _glyph_convert(d, S, c):
    h = .075 * S
    d.rounded_rectangle([.20 * S, .36 * S - h / 2, .62 * S, .36 * S + h / 2], radius=h / 3, fill=WHITE)
    d.polygon([(.58 * S, .22 * S), (.82 * S, .36 * S), (.58 * S, .50 * S)], fill=WHITE)
    d.rounded_rectangle([.38 * S, .66 * S - h / 2, .80 * S, .66 * S + h / 2], radius=h / 3, fill=WHITE)
    d.polygon([(.42 * S, .52 * S), (.18 * S, .66 * S), (.42 * S, .80 * S)], fill=WHITE)


def _glyph_mail(d, S, c):
    d.rounded_rectangle([.17 * S, .29 * S, .83 * S, .71 * S], radius=.05 * S, fill=WHITE)
    w = int(.045 * S)
    d.line([(.20 * S, .33 * S), (.50 * S, .56 * S), (.80 * S, .33 * S)], fill=c, width=w, joint="curve")


def _glyph_monitor(d, S, c):
    d.rounded_rectangle([.15 * S, .22 * S, .85 * S, .62 * S], radius=.05 * S, fill=WHITE)
    d.rounded_rectangle([.21 * S, .28 * S, .79 * S, .56 * S], radius=.025 * S, fill=c)
    d.rectangle([.45 * S, .62 * S, .55 * S, .72 * S], fill=WHITE)
    d.rounded_rectangle([.32 * S, .70 * S, .68 * S, .77 * S], radius=.03 * S, fill=WHITE)
    # a little pointer arrow on the screen
    d.polygon([(.42 * S, .34 * S), (.42 * S, .52 * S), (.47 * S, .47 * S), (.52 * S, .54 * S),
               (.55 * S, .52 * S), (.50 * S, .45 * S), (.57 * S, .45 * S)], fill=WHITE)


def _glyph_upscale(d, S, c):
    # a small picture growing into a big one, with a sparkle
    d.rounded_rectangle([.14 * S, .46 * S, .46 * S, .78 * S], radius=.04 * S, fill=(255, 255, 255, 150))
    d.rounded_rectangle([.30 * S, .22 * S, .82 * S, .74 * S], radius=.05 * S, fill=WHITE)
    d.polygon([(.34 * S, .68 * S), (.50 * S, .46 * S), (.60 * S, .58 * S), (.67 * S, .50 * S),
               (.78 * S, .68 * S)], fill=c)
    d.ellipse([.62 * S, .27 * S, .72 * S, .37 * S], fill=c)
    cx, cy, r = .25 * S, .27 * S, .12 * S
    d.polygon([(cx, cy - r), (cx + r * .28, cy - r * .28), (cx + r, cy), (cx + r * .28, cy + r * .28),
               (cx, cy + r), (cx - r * .28, cy + r * .28), (cx - r, cy), (cx - r * .28, cy - r * .28)],
              fill=WHITE)


def _glyph_sftp(d, S, c):
    # a slim server rack (three thin units) with an arrow going up and one going down beside it
    for top in (.26, .43, .60):
        d.rounded_rectangle([.12 * S, top * S, .46 * S, (top + .13) * S], radius=.03 * S, fill=WHITE)
        d.ellipse([.165 * S, (top + .035) * S, .205 * S, (top + .095) * S], fill=c)
        d.rectangle([.26 * S, (top + .052) * S, .40 * S, (top + .078) * S], fill=c)
    hw, sw = .078, .028                                    # half-width of an arrowhead / of a shaft
    for cx, up in ((.62, True), (.80, False)):
        y_tip, y_base, y_end = (.22, .40, .78) if up else (.78, .60, .22)
        d.polygon([(cx * S, y_tip * S), ((cx - hw) * S, y_base * S), ((cx + hw) * S, y_base * S)], fill=WHITE)
        d.rectangle([(cx - sw) * S, min(y_base, y_end) * S, (cx + sw) * S, max(y_base, y_end) * S], fill=WHITE)


def _glyph_pdf(d, S, c):
    # a sheet with a folded corner, a few lines of text and a pencil across it
    d.polygon([(.22 * S, .12 * S), (.58 * S, .12 * S), (.76 * S, .30 * S), (.76 * S, .88 * S), (.22 * S, .88 * S)], fill=WHITE)
    d.polygon([(.58 * S, .12 * S), (.58 * S, .30 * S), (.76 * S, .30 * S)], fill=(255, 255, 255, 150))
    for y, x1 in ((.40, .62), (.50, .66), (.60, .54)):
        d.rectangle([.30 * S, y * S, x1 * S, (y + .035) * S], fill=c)
    d.polygon([(.50 * S, .86 * S), (.54 * S, .70 * S), (.84 * S, .40 * S), (.92 * S, .48 * S), (.62 * S, .78 * S)], fill=(255, 255, 255, 235), outline=c)
    d.polygon([(.50 * S, .86 * S), (.54 * S, .75 * S), (.58 * S, .82 * S)], fill=c)


def _glyph_book(d, S, c):
    # an open book: two pages with a few lines of text, a dark spine and a small page edge below
    d.polygon([(.10 * S, .26 * S), (.47 * S, .34 * S), (.47 * S, .84 * S), (.10 * S, .76 * S)], fill=WHITE)
    d.polygon([(.90 * S, .26 * S), (.53 * S, .34 * S), (.53 * S, .84 * S), (.90 * S, .76 * S)], fill=WHITE)
    d.polygon([(.47 * S, .34 * S), (.53 * S, .34 * S), (.53 * S, .84 * S), (.47 * S, .84 * S)], fill=(255, 255, 255, 150))
    for k in range(3):
        y = .44 + k * .1
        d.line([(.17 * S, (y - .03) * S), (.40 * S, (y + .02) * S)], fill=c, width=max(1, int(S * .028)))
        d.line([(.83 * S, (y - .03) * S), (.60 * S, (y + .02) * S)], fill=c, width=max(1, int(S * .028)))
    d.polygon([(.10 * S, .78 * S), (.47 * S, .86 * S), (.47 * S, .90 * S), (.10 * S, .82 * S)], fill=(255, 255, 255, 190))
    d.polygon([(.90 * S, .78 * S), (.53 * S, .86 * S), (.53 * S, .90 * S), (.90 * S, .82 * S)], fill=(255, 255, 255, 190))


from toolbox_app.paintlogo import glyph_paint as _glyph_paint  # noqa: E402  (the Paint tool's logo; also used by the viewer)


def _glyph_gif(d, S, c):
    # corner brackets around a screen area, with a play triangle inside and a small record dot
    w = max(2, int(.07 * S))
    L = .22 * S
    for x0, y0, sx, sy in ((.14, .14, 1, 1), (.86, .14, -1, 1), (.14, .86, 1, -1), (.86, .86, -1, -1)):
        px, py = x0 * S, y0 * S
        d.line([(px, py + sy * L), (px, py), (px + sx * L, py)], fill=WHITE, width=w, joint="curve")
        d.ellipse([px - w / 2, py - w / 2, px + w / 2, py + w / 2], fill=WHITE)
        d.ellipse([px - w / 2, py + sy * L - w / 2, px + w / 2, py + sy * L + w / 2], fill=WHITE)
        d.ellipse([px + sx * L - w / 2, py - w / 2, px + sx * L + w / 2, py + w / 2], fill=WHITE)
    d.polygon([(.41 * S, .34 * S), (.41 * S, .66 * S), (.68 * S, .50 * S)], fill=WHITE)
    d.ellipse([.64 * S, .20 * S, .76 * S, .32 * S], fill=c)
    d.ellipse([.66 * S, .22 * S, .74 * S, .30 * S], fill=WHITE)


def _glyph_audio(d, S, c):
    # two speakers facing each other with sound waves between them: one sound, two outputs
    w = max(2, int(.06 * S))
    for mirror in (False, True):
        def X(x):
            return (1 - x if mirror else x) * S
        pts = [(.08, .42), (.17, .42), (.31, .30), (.31, .70), (.17, .58), (.08, .58)]
        d.polygon([(X(x), y * S) for x, y in pts], fill=WHITE)
        cx, cy = X(.31), .50 * S
        for r in (.10, .17):
            box = [cx - r * S, cy - r * S, cx + r * S, cy + r * S]
            if mirror:
                d.arc(box, 135, 225, fill=WHITE, width=w)
            else:
                d.arc(box, -45, 45, fill=WHITE, width=w)


def _glyph_soundboard(d, S, c):
    # a little pad grid, like a soundboard: three solid pads and one with a play triangle
    w = max(2, int(.05 * S))
    size, gap, left = .34, .08, .12
    for row in range(2):
        for col in range(2):
            x0, y0 = (left + col * (size + gap)) * S, (left + row * (size + gap)) * S
            box = [x0, y0, x0 + size * S, y0 + size * S]
            if (row, col) == (0, 1):
                d.rounded_rectangle(box, radius=int(.07 * S), outline=WHITE, width=w)
                cx, cy, r = x0 + size * S * .52, y0 + size * S * .5, size * S * .24
                d.polygon([(cx - r * .6, cy - r), (cx - r * .6, cy + r), (cx + r, cy)], fill=WHITE)
            else:
                d.rounded_rectangle(box, radius=int(.07 * S), fill=WHITE)


def _glyph_bell(d, S, c):
    # a notification bell: dome, flared body, rim and clapper
    d.ellipse([.27 * S, .17 * S, .73 * S, .60 * S], fill=WHITE)
    d.polygon([(.27 * S, .38 * S), (.73 * S, .38 * S), (.83 * S, .72 * S), (.17 * S, .72 * S)], fill=WHITE)
    d.rounded_rectangle([.13 * S, .68 * S, .87 * S, .77 * S], radius=int(.04 * S), fill=WHITE)
    d.ellipse([.42 * S, .76 * S, .58 * S, .92 * S], fill=WHITE)
    d.ellipse([.45 * S, .08 * S, .55 * S, .19 * S], fill=WHITE)


def _glyph_gamepad(d, S, c):
    # a game controller: body with two grips, a perfectly centred cross pad and two buttons
    d.rounded_rectangle([.08 * S, .30 * S, .92 * S, .70 * S], radius=int(.18 * S), fill=WHITE)
    d.ellipse([.10 * S, .48 * S, .36 * S, .84 * S], fill=WHITE)
    d.ellipse([.64 * S, .48 * S, .90 * S, .84 * S], fill=WHITE)
    cx, cy, arm, th = .30 * S, .50 * S, .095 * S, .038 * S    # one centre, four equal arms
    d.polygon([(cx - th, cy - arm), (cx + th, cy - arm), (cx + th, cy - th), (cx + arm, cy - th),
               (cx + arm, cy + th), (cx + th, cy + th), (cx + th, cy + arm), (cx - th, cy + arm),
               (cx - th, cy + th), (cx - arm, cy + th), (cx - arm, cy - th), (cx - th, cy - th)], fill=c)
    for bx, by in ((.665, .455), (.745, .545)):               # centred on the same height, mirrored around x = .705
        d.ellipse([(bx - .05) * S, (by - .05) * S, (bx + .05) * S, (by + .05) * S], fill=c)


def _glyph_arcade(d, S, c):
    # an old arcade machine, seen from the front: marquee on top, the screen, the control panel with a stick and buttons, the coin door
    d.rounded_rectangle([.20 * S, .06 * S, .80 * S, .21 * S], radius=int(.03 * S), fill=WHITE)             # the marquee
    d.rectangle([.27 * S, .105 * S, .73 * S, .165 * S], fill=c)
    d.rectangle([.26 * S, .21 * S, .74 * S, .93 * S], fill=WHITE)                                          # the cabinet
    d.rectangle([.31 * S, .25 * S, .69 * S, .53 * S], fill=c)                                              # the screen
    d.polygon([(.34 * S, .28 * S), (.46 * S, .28 * S), (.34 * S, .40 * S)], fill=(255, 255, 255, 120))      # a shine on the glass
    d.rounded_rectangle([.19 * S, .56 * S, .81 * S, .67 * S], radius=int(.025 * S), fill=WHITE)            # the control panel sticks out
    d.rectangle([.19 * S, .665 * S, .81 * S, .685 * S], fill=c)
    d.line([(.36 * S, .615 * S), (.36 * S, .57 * S)], fill=c, width=max(2, int(.03 * S)))                  # the joystick
    d.ellipse([.31 * S, .53 * S, .41 * S, .60 * S], fill=c)
    for bx in (.55, .66):
        d.ellipse([(bx - .04) * S, .585 * S, (bx + .04) * S, .65 * S], fill=c)                              # the buttons
    d.rectangle([.40 * S, .74 * S, .60 * S, .87 * S], fill=c)                                              # the coin door
    d.rectangle([.485 * S, .77 * S, .515 * S, .83 * S], fill=WHITE)


def _glyph_headphones(d, S, c):
    # headphones: an arched band and two ear cups
    w = max(2, int(.07 * S))
    d.arc([.18 * S, .14 * S, .82 * S, .86 * S], start=180, end=360, fill=WHITE, width=w)
    d.rounded_rectangle([.14 * S, .52 * S, .32 * S, .80 * S], radius=int(.06 * S), fill=WHITE)
    d.rounded_rectangle([.68 * S, .52 * S, .86 * S, .80 * S], radius=int(.06 * S), fill=WHITE)


def _glyph_microphone(d, S, c):
    # a microphone: a capsule with a grille, the holder arc under it, a stem and a foot
    w = max(2, int(.05 * S))
    d.rounded_rectangle([.37 * S, .10 * S, .63 * S, .56 * S], radius=int(.13 * S), fill=WHITE)
    for gy in (.22, .31, .40):
        d.line([.43 * S, gy * S, .57 * S, gy * S], fill=c, width=max(1, int(.025 * S)))
    d.arc([.26 * S, .30 * S, .74 * S, .74 * S], start=0, end=180, fill=WHITE, width=w)
    d.line([.5 * S, .74 * S, .5 * S, .88 * S], fill=WHITE, width=w)
    d.line([.34 * S, .89 * S, .66 * S, .89 * S], fill=WHITE, width=w)


def _glyph_dice(d, S, c):
    # a six-sided die (five pips) with a coin leaning against it
    d.rounded_rectangle([.10 * S, .12 * S, .60 * S, .62 * S], radius=int(.09 * S), fill=WHITE)
    for px, py in ((.21, .23), (.49, .23), (.35, .37), (.21, .51), (.49, .51)):
        d.ellipse([(px - .045) * S, (py - .045) * S, (px + .045) * S, (py + .045) * S], fill=c)
    d.ellipse([.50 * S, .52 * S, .90 * S, .92 * S], fill=c)                      # rim so the coin reads over the die
    d.ellipse([.53 * S, .55 * S, .87 * S, .89 * S], fill=WHITE)
    d.ellipse([.60 * S, .62 * S, .80 * S, .82 * S], outline=c, width=max(2, int(.025 * S)))


def _glyph_calculator(d, S, c):
    # a pocket calculator: a screen and a grid of keys
    d.rounded_rectangle([.20 * S, .08 * S, .80 * S, .92 * S], radius=int(.08 * S), fill=WHITE)
    d.rounded_rectangle([.28 * S, .16 * S, .72 * S, .34 * S], radius=int(.03 * S), fill=c)
    for row in range(4):
        for col in range(3):
            x0, y0 = (.29 + col * .15) * S, (.42 + row * .12) * S
            d.rounded_rectangle([x0, y0, x0 + .11 * S, y0 + .08 * S], radius=int(.02 * S), fill=c)


def _glyph_wiki(d, S, c):
    # an open book with a bookmark ribbon
    d.polygon([(.08 * S, .24 * S), (.48 * S, .30 * S), (.48 * S, .84 * S), (.08 * S, .78 * S)], fill=WHITE)
    d.polygon([(.92 * S, .24 * S), (.52 * S, .30 * S), (.52 * S, .84 * S), (.92 * S, .78 * S)], fill=WHITE)
    for k in range(3):
        y = (.40 + k * .12) * S
        d.line([.15 * S, y, .42 * S, y + .03 * S], fill=c, width=max(1, int(.025 * S)))
        d.line([.58 * S, y + .03 * S, .85 * S, y], fill=c, width=max(1, int(.025 * S)))
    d.polygon([(.66 * S, .10 * S), (.78 * S, .10 * S), (.78 * S, .40 * S), (.72 * S, .34 * S), (.66 * S, .40 * S)], fill=c)


def _glyph_coin(d, S, c):
    # a coin: rim, inner ring and a star in the middle
    d.ellipse([.14 * S, .14 * S, .86 * S, .86 * S], fill=WHITE)
    d.ellipse([.24 * S, .24 * S, .76 * S, .76 * S], outline=c, width=max(2, int(.03 * S)))
    cx, cy, ro, ri = .5 * S, .5 * S, .17 * S, .07 * S
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        r = ro if k % 2 == 0 else ri
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    d.polygon(pts, fill=c)


def _glyph_shield(d, S, c):
    # a shield with a check mark: the Malware Checker
    d.polygon([(.50 * S, .10 * S), (.84 * S, .22 * S), (.84 * S, .50 * S), (.72 * S, .72 * S), (.50 * S, .90 * S),
               (.28 * S, .72 * S), (.16 * S, .50 * S), (.16 * S, .22 * S)], fill=WHITE)
    w = max(3, int(.07 * S))
    d.line([(.34 * S, .50 * S), (.46 * S, .63 * S), (.68 * S, .36 * S)], fill=c, width=w, joint="curve")


def _glyph_ascii(d, S, c):
    # angle brackets around a slash: text art / code
    w = max(3, int(.07 * S))
    d.line([(.38 * S, .26 * S), (.14 * S, .50 * S), (.38 * S, .74 * S)], fill=WHITE, width=w, joint="curve")
    d.line([(.62 * S, .26 * S), (.86 * S, .50 * S), (.62 * S, .74 * S)], fill=WHITE, width=w, joint="curve")
    d.line([(.56 * S, .22 * S), (.44 * S, .78 * S)], fill=WHITE, width=max(2, int(.05 * S)))


def _glyph_gauge(d, S, c):
    # a speedometer: half ring and a needle
    w = max(3, int(.09 * S))
    d.arc([.12 * S, .20 * S, .88 * S, .96 * S], start=180, end=360, fill=WHITE, width=w)
    d.line([(.50 * S, .58 * S), (.70 * S, .36 * S)], fill=WHITE, width=max(3, int(.06 * S)))
    d.ellipse([.43 * S, .51 * S, .57 * S, .65 * S], fill=WHITE)


def _glyph_link(d, S, c):
    # two chain links
    w = max(3, int(.075 * S))
    d.rounded_rectangle([.10 * S, .36 * S, .52 * S, .64 * S], radius=int(.14 * S), outline=WHITE, width=w)
    d.rounded_rectangle([.48 * S, .36 * S, .90 * S, .64 * S], radius=int(.14 * S), outline=WHITE, width=w)
    d.line([(.38 * S, .50 * S), (.62 * S, .50 * S)], fill=WHITE, width=w)


def _glyph_tree(d, S, c):
    # a tree of keys: the registry
    w = max(2, int(.05 * S))
    d.line([(.22 * S, .20 * S), (.22 * S, .78 * S)], fill=WHITE, width=w)
    for y in (.30, .55, .78):
        d.line([(.22 * S, y * S), (.46 * S, y * S)], fill=WHITE, width=w)
        d.rounded_rectangle([.46 * S, (y - .07) * S, .84 * S, (y + .07) * S], radius=int(.03 * S), fill=WHITE)
    d.ellipse([.12 * S, .10 * S, .32 * S, .30 * S], fill=WHITE)


def _glyph_nodes(d, S, c):
    # connected dots: a network
    w = max(2, int(.05 * S))
    pts = [(.50, .20), (.20, .72), (.80, .72)]
    for a, b in ((0, 1), (1, 2), (2, 0)):
        d.line([(pts[a][0] * S, pts[a][1] * S), (pts[b][0] * S, pts[b][1] * S)], fill=WHITE, width=w)
    for px, py in pts:
        d.ellipse([(px - .11) * S, (py - .11) * S, (px + .11) * S, (py + .11) * S], fill=WHITE)


def _glyph_workflow(d, S, c):
    # three blocks joined by lines (a flow chart)
    w = max(2, int(.05 * S))
    d.line([(.30 * S, .30 * S), (.52 * S, .30 * S), (.52 * S, .70 * S), (.70 * S, .70 * S)], fill=WHITE, width=w)
    d.line([(.52 * S, .50 * S), (.70 * S, .50 * S)], fill=WHITE, width=w)
    d.rounded_rectangle([.12 * S, .20 * S, .36 * S, .40 * S], radius=int(.04 * S), fill=WHITE)
    d.rounded_rectangle([.64 * S, .40 * S, .88 * S, .60 * S], radius=int(.04 * S), fill=WHITE)
    d.rounded_rectangle([.64 * S, .62 * S, .88 * S, .82 * S], radius=int(.04 * S), fill=WHITE)


def _glyph_bolt(d, S, c):
    # a lightning bolt (things that start by themselves)
    d.polygon([(.56 * S, .10 * S), (.24 * S, .55 * S), (.44 * S, .55 * S), (.36 * S, .90 * S), (.76 * S, .42 * S), (.54 * S, .42 * S)], fill=WHITE)


def _glyph_lock(d, S, c):
    # a padlock
    w = max(3, int(.07 * S))
    d.arc([.30 * S, .12 * S, .70 * S, .58 * S], start=180, end=360, fill=WHITE, width=w)
    d.line([(.31 * S, .36 * S), (.31 * S, .48 * S)], fill=WHITE, width=w)
    d.line([(.69 * S, .36 * S), (.69 * S, .48 * S)], fill=WHITE, width=w)
    d.rounded_rectangle([.22 * S, .46 * S, .78 * S, .88 * S], radius=int(.07 * S), fill=WHITE)
    d.ellipse([.45 * S, .58 * S, .55 * S, .68 * S], fill=c)
    d.rectangle([.48 * S, .64 * S, .52 * S, .78 * S], fill=c)


def _glyph_magnifier(d, S, c):
    # a magnifying glass
    w = max(3, int(.08 * S))
    d.ellipse([.14 * S, .14 * S, .62 * S, .62 * S], outline=WHITE, width=w)
    d.line([(.56 * S, .56 * S), (.86 * S, .86 * S)], fill=WHITE, width=int(w * 1.3))


def _glyph_camera(d, S, c):
    # a camera: body, bump and lens
    d.rounded_rectangle([.10 * S, .30 * S, .90 * S, .78 * S], radius=int(.08 * S), fill=WHITE)
    d.rectangle([.34 * S, .20 * S, .62 * S, .32 * S], fill=WHITE)
    d.ellipse([.34 * S, .38 * S, .66 * S, .70 * S], fill=c)
    d.ellipse([.42 * S, .46 * S, .58 * S, .62 * S], fill=WHITE)


def _glyph_qr(d, S, c):
    # a QR code: three finder squares and a few modules
    for x0, y0 in ((.12, .12), (.58, .12), (.12, .58)):
        d.rectangle([x0 * S, y0 * S, (x0 + .30) * S, (y0 + .30) * S], fill=WHITE)
        d.rectangle([(x0 + .06) * S, (y0 + .06) * S, (x0 + .24) * S, (y0 + .24) * S], fill=c)
        d.rectangle([(x0 + .10) * S, (y0 + .10) * S, (x0 + .20) * S, (y0 + .20) * S], fill=WHITE)
    for x, y in ((.58, .58), (.76, .58), (.67, .67), (.58, .76), (.76, .76)):
        d.rectangle([x * S, y * S, (x + .10) * S, (y + .10) * S], fill=WHITE)


def _glyph_smiley(d, S, c):
    # a smiley: the Silly tool
    d.ellipse([.12 * S, .12 * S, .88 * S, .88 * S], fill=WHITE)
    d.ellipse([.32 * S, .32 * S, .42 * S, .46 * S], fill=c)
    d.ellipse([.58 * S, .32 * S, .68 * S, .46 * S], fill=c)
    d.arc([.28 * S, .36 * S, .72 * S, .74 * S], start=20, end=160, fill=c, width=max(3, int(.05 * S)))


def _glyph_calendar(d, S, c):
    # a calendar page with a clock face: the Event Scheduler
    d.rounded_rectangle([.12 * S, .18 * S, .88 * S, .86 * S], radius=int(.07 * S), fill=WHITE)
    d.rectangle([.12 * S, .18 * S, .88 * S, .36 * S], fill=c)
    d.rounded_rectangle([.12 * S, .18 * S, .88 * S, .36 * S], radius=int(.07 * S), outline=WHITE, width=max(2, int(.03 * S)))
    for x in (.30, .68):
        d.rounded_rectangle([(x - .035) * S, .08 * S, (x + .035) * S, .26 * S], radius=int(.03 * S), fill=WHITE, outline=c, width=max(1, int(.02 * S)))
    cx, cy, r = .50 * S, .62 * S, .17 * S
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=c, width=max(2, int(.04 * S)))
    d.line([(cx, cy), (cx, cy - .11 * S)], fill=c, width=max(2, int(.035 * S)))
    d.line([(cx, cy), (cx + .09 * S, cy + .04 * S)], fill=c, width=max(2, int(.035 * S)))


def _glyph_folder(d, S, c):
    # a Windows-Explorer style folder: a yellow folder with its tab, a lighter front flap and a blue clip along the bottom
    yellow, light = (255, 204, 77, 255), (255, 227, 140, 255)
    d.rounded_rectangle([.12 * S, .20 * S, .46 * S, .40 * S], radius=int(.05 * S), fill=yellow)        # the tab
    d.rounded_rectangle([.12 * S, .28 * S, .88 * S, .74 * S], radius=int(.06 * S), fill=yellow)        # the back
    d.rounded_rectangle([.12 * S, .38 * S, .88 * S, .80 * S], radius=int(.06 * S), fill=light)         # the front flap
    d.rounded_rectangle([.12 * S, .70 * S, .88 * S, .82 * S], radius=int(.04 * S), fill=(59, 130, 246, 255))  # the clip


def _glyph_copies(d, S, c):
    # two overlapping pages: copies of a file
    w = max(2, int(.045 * S))
    d.rounded_rectangle([.18 * S, .14 * S, .56 * S, .66 * S], radius=int(.05 * S), outline=WHITE, width=w)
    d.rounded_rectangle([.40 * S, .32 * S, .80 * S, .86 * S], radius=int(.05 * S), fill=WHITE)
    for y in (.46, .58, .70):
        d.line([(.48 * S, y * S), (.72 * S, y * S)], fill=c, width=max(2, int(.04 * S)))


def _glyph_trim(d, S, c):
    # a video frame with a play triangle above a timeline whose two handles mark the piece that is kept
    w = max(2, int(.05 * S))
    d.rounded_rectangle([.14 * S, .12 * S, .86 * S, .56 * S], radius=int(.06 * S), outline=WHITE, width=w)
    d.polygon([(.43 * S, .24 * S), (.43 * S, .44 * S), (.60 * S, .34 * S)], fill=WHITE)
    y = .76 * S
    d.line([(.14 * S, y), (.86 * S, y)], fill=WHITE, width=max(2, int(.03 * S)))
    d.rectangle([.30 * S, y - .035 * S, .70 * S, y + .035 * S], fill=WHITE)
    for x in (.30, .70):
        d.rounded_rectangle([(x - .035) * S, y - .12 * S, (x + .035) * S, y + .12 * S], radius=int(.02 * S), fill=WHITE,
                            outline=c, width=max(1, int(.012 * S)))


def _glyph_clipper(d, S, c):
    # a screen with a play triangle, and a round "replay" arrow with its head under it
    w = max(2, int(.05 * S))
    d.rounded_rectangle([.12 * S, .12 * S, .88 * S, .60 * S], radius=int(.06 * S), outline=WHITE, width=w)
    d.polygon([(.43 * S, .24 * S), (.43 * S, .48 * S), (.62 * S, .36 * S)], fill=WHITE)
    d.arc([.30 * S, .62 * S, .70 * S, .94 * S], start=40, end=330, fill=WHITE, width=w)
    d.polygon([(.62 * S, .60 * S), (.76 * S, .70 * S), (.58 * S, .76 * S)], fill=WHITE)


def _glyph_jeopardy(d, S, c):
    # the game board as a screen with a big "?" on it (the clue), and a row of small bars on top (the categories)
    w = max(2, int(.04 * S))
    d.rounded_rectangle([.10 * S, .12 * S, .90 * S, .88 * S], radius=int(.07 * S), outline=WHITE, width=w)
    for i in range(3):
        x = .18 * S + i * .22 * S
        d.rounded_rectangle([x, .19 * S, x + .18 * S, .26 * S], radius=int(.02 * S), fill=WHITE)
    q = max(3, int(.085 * S))
    d.arc([.35 * S, .34 * S, .65 * S, .62 * S], start=180, end=70, fill=WHITE, width=q)
    d.line([(.57 * S, .56 * S), (.50 * S, .64 * S), (.50 * S, .70 * S)], fill=WHITE, width=q, joint="curve")
    r = .05 * S
    d.ellipse([.50 * S - r, .78 * S - r, .50 * S + r, .78 * S + r], fill=WHITE)


def _glyph_diskmap(d, S, c):
    # a treemap: one big block and a few smaller ones that fill a rounded box
    w = max(2, int(.04 * S))
    d.rounded_rectangle([.12 * S, .16 * S, .88 * S, .84 * S], radius=int(.05 * S), outline=WHITE, width=w)
    d.rectangle([.12 * S + w, .16 * S + w, .52 * S, .84 * S - w], fill=WHITE)
    d.line([(.52 * S, .50 * S), (.88 * S, .50 * S)], fill=WHITE, width=w)
    d.line([(.70 * S, .50 * S), (.70 * S, .84 * S)], fill=WHITE, width=w)


def _glyph_broom(d, S, c):
    # a broom: handle on a slant, bristles at the bottom
    w = max(3, int(.06 * S))
    d.line([(.72 * S, .14 * S), (.46 * S, .56 * S)], fill=WHITE, width=w)
    d.polygon([(.34 * S, .52 * S), (.58 * S, .62 * S), (.70 * S, .86 * S), (.20 * S, .86 * S)], fill=WHITE)
    for x in (.30, .40, .50, .60):
        d.line([(x * S, .66 * S), (x * S - .04 * S, .84 * S)], fill=c, width=max(1, int(.02 * S)))


def _glyph_cutout(d, S, c):
    # a person-shaped cutout (head and shoulders) with a dashed outline around it
    w = max(2, int(.035 * S))
    d.ellipse([.38 * S, .20 * S, .62 * S, .44 * S], fill=WHITE)
    d.pieslice([.24 * S, .48 * S, .76 * S, 1.00 * S], 180, 360, fill=WHITE)
    for x in range(int(.10 * S), int(.90 * S), max(6, int(.10 * S))):
        d.line([(x, .10 * S), (x + .05 * S, .10 * S)], fill=WHITE, width=w)
        d.line([(x, .90 * S), (x + .05 * S, .90 * S)], fill=WHITE, width=w)
    for y in range(int(.10 * S), int(.90 * S), max(6, int(.10 * S))):
        d.line([(.10 * S, y), (.10 * S, y + .05 * S)], fill=WHITE, width=w)
        d.line([(.90 * S, y), (.90 * S, y + .05 * S)], fill=WHITE, width=w)


def _glyph_exif(d, S, c):
    # a picture with a small "i" badge: what is written inside a photo
    w = max(2, int(.045 * S))
    d.rounded_rectangle([.12 * S, .20 * S, .88 * S, .80 * S], radius=int(.06 * S), outline=WHITE, width=w)
    d.polygon([(.18 * S, .74 * S), (.40 * S, .46 * S), (.55 * S, .64 * S), (.66 * S, .52 * S), (.82 * S, .74 * S)], fill=WHITE)
    d.ellipse([.62 * S, .28 * S, .78 * S, .44 * S], fill=WHITE)


def _glyph_imgbatch(d, S, c):
    # a stack of three pictures
    w = max(2, int(.04 * S))
    for k, off in enumerate((.0, .08, .16)):
        box = [(.14 + off) * S, (.12 + off) * S, (.62 + off) * S, (.56 + off) * S]
        d.rounded_rectangle(box, radius=int(.04 * S), outline=WHITE, width=w, fill=c if k < 2 else WHITE)
    d.polygon([(.34 * S, .66 * S), (.46 * S, .52 * S), (.54 * S, .62 * S), (.62 * S, .54 * S), (.72 * S, .66 * S)], fill=c)


def _glyph_collage(d, S, c):
    # four tiles of different sizes
    for box in ([.12, .12, .52, .50], [.56, .12, .88, .38], [.56, .42, .88, .88], [.12, .54, .52, .88]):
        d.rounded_rectangle([box[0] * S, box[1] * S, box[2] * S, box[3] * S], radius=int(.03 * S), fill=WHITE)


def _glyph_bug(d, S, c):
    # a beetle: round body with a centre line, a head, six legs and two feelers (a bug report)
    w = max(2, int(.045 * S))
    cx = S / 2
    d.ellipse([cx - .17 * S, .38 * S, cx + .17 * S, .80 * S], fill=WHITE)
    d.ellipse([cx - .10 * S, .22 * S, cx + .10 * S, .40 * S], fill=WHITE)
    d.line([(cx, .42 * S), (cx, .78 * S)], fill=c, width=max(1, int(.02 * S)))
    for y, dy in ((.48, -.06), (.58, 0.0), (.70, .07)):
        d.line([(cx - .15 * S, y * S), (cx - .31 * S, (y + dy) * S)], fill=WHITE, width=w)
        d.line([(cx + .15 * S, y * S), (cx + .31 * S, (y + dy) * S)], fill=WHITE, width=w)
    d.line([(cx - .05 * S, .24 * S), (cx - .13 * S, .13 * S)], fill=WHITE, width=w)
    d.line([(cx + .05 * S, .24 * S), (cx + .13 * S, .13 * S)], fill=WHITE, width=w)


def _glyph_spicychat(d, S, c):
    # a picture symbol (a white speech bubble kept as a smooth mask), centred on the tile at 56% of its height
    from toolbox_app import spicy_logo
    mask = spicy_logo.logo_mask()
    h = int(S * .56)
    mask = mask.resize((max(1, round(mask.width * h / mask.height)), h), _resample())
    d.bitmap(((S - mask.width) // 2, (S - mask.height) // 2), mask, fill=WHITE)


def _glyph_cards(d, S, c):
    # two flash cards: one tilted behind, one in front with a question mark's worth of lines and a tick
    d.polygon([(.22 * S, .30 * S), (.70 * S, .17 * S), (.80 * S, .54 * S), (.32 * S, .67 * S)], fill=(255, 255, 255, 150))
    d.polygon([(.16 * S, .36 * S), (.78 * S, .36 * S), (.78 * S, .82 * S), (.16 * S, .82 * S)], fill=WHITE)
    for k, wd in enumerate((.46, .36)):
        y = (.47 + k * .09) * S
        d.line([(.24 * S, y), ((.24 + wd) * S, y)], fill=c, width=max(1, int(S * .035)))
    d.line([(.28 * S, .70 * S), (.36 * S, .76 * S), (.52 * S, .62 * S)], fill=c, width=max(2, int(S * .05)), joint="curve")


ICON_GLYPHS = {"cards": _glyph_cards, "book": _glyph_book, "bug": _glyph_bug, "calendar": _glyph_calendar, "ascii": _glyph_ascii, "gauge": _glyph_gauge, "link": _glyph_link, "tree": _glyph_tree, "nodes": _glyph_nodes, "workflow": _glyph_workflow, "lock": _glyph_lock, "bolt": _glyph_bolt,
               "magnifier": _glyph_magnifier, "camera": _glyph_camera, "qr": _glyph_qr, "smiley": _glyph_smiley, "shield": _glyph_shield, "mail": _glyph_mail, "convert": _glyph_convert, "download": _glyph_download, "music": _glyph_music, "tag": _glyph_tag,
               "slides": _glyph_slides, "person": _glyph_person, "cube": _glyph_cube,
               "mouse": _glyph_mouse, "keyboard": _glyph_keyboard, "monitor": _glyph_monitor, "upscale": _glyph_upscale, "sftp": _glyph_sftp, "pdf": _glyph_pdf, "paint": _glyph_paint, "gif": _glyph_gif, "audio": _glyph_audio,
               "calculator": _glyph_calculator, "wiki": _glyph_wiki, "soundboard": _glyph_soundboard, "bell": _glyph_bell, "gamepad": _glyph_gamepad, "arcade": _glyph_arcade, "headphones": _glyph_headphones, "microphone": _glyph_microphone, "spicychat": _glyph_spicychat, "dice": _glyph_dice, "coin": _glyph_coin, "folder": _glyph_folder, "copies": _glyph_copies, "trim": _glyph_trim, "clipper": _glyph_clipper, "jeopardy": _glyph_jeopardy, "diskmap": _glyph_diskmap, "broom": _glyph_broom,
               "cutout": _glyph_cutout, "exif": _glyph_exif, "imgbatch": _glyph_imgbatch, "collage": _glyph_collage}


def _load_font(px):
    from PIL import ImageFont
    for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=px)
    except TypeError:
        return ImageFont.load_default()


def _resample():
    from PIL import Image
    return getattr(Image, "Resampling", Image).LANCZOS


def rounded_mask(size, radius_frac=.24):
    """Anti-aliased rounded-square mask."""
    from PIL import Image, ImageDraw
    S = size * 4
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * radius_frac), fill=255)
    return mask.resize((size, size), _resample())


def render_custom_icon(path):
    """Your own picture as a rounded-square icon (center-cropped to a square)."""
    from PIL import Image, ImageChops, ImageOps
    with Image.open(path) as im:
        try:
            im.seek(0)                      # animated GIF/WebP: use the first frame
        except (EOFError, AttributeError):
            pass
        im = ImageOps.exif_transpose(im).convert("RGBA")
    im = ImageOps.fit(im, (ICON_PX, ICON_PX), _resample())
    im.putalpha(ImageChops.multiply(im.getchannel("A"), rounded_mask(ICON_PX)))
    return im


def render_icon_image(entry, custom_path=None, size=ICON_PX):
    """A rounded gradient tile with a white symbol (or your own picture). Returns a PIL image."""
    im = _render_icon_image(entry, custom_path)
    return im if size == ICON_PX else im.resize((size, size), _resample())


ICON_CACHE_REV = 1                     # raise it when a tool symbol is redrawn: the saved pictures of the old drawing are then made again
_ICON_CACHE = {"dir": None, "pruned": False}


def _icon_cache_dir():
    """The folder the finished tool pictures are kept in (so starting Toolbox does not draw them all again), or None."""
    if _ICON_CACHE["dir"] is None:
        try:
            folder = DATA_DIR / "iconcache"
            folder.mkdir(parents=True, exist_ok=True)
            _ICON_CACHE["dir"] = folder
        except OSError:
            _ICON_CACHE["dir"] = False
    return _ICON_CACHE["dir"] or None


def _icon_cache_path(entry, spec, colors):
    import hashlib
    try:
        from toolbox_app import about
        ver = str(about.VERSION)
    except Exception:                                    # noqa: BLE001
        ver = "0"
    folder = _icon_cache_dir()
    if folder is None:
        return None
    raw = f"{ICON_CACHE_REV}|{ver}|{ICON_PX}|{entry['name'][:1].upper() if not ICON_GLYPHS.get(spec) else ''}|{spec}|{colors}"
    tag = re.sub(r"[^0-9A-Za-z.]", "_", ver)
    if not _ICON_CACHE["pruned"]:                        # pictures of an older version are not needed any more
        _ICON_CACHE["pruned"] = True
        try:
            for f in os.listdir(folder):
                if f.endswith(".png") and not f.startswith(f"v{tag}_"):
                    try:
                        os.remove(folder / f)
                    except OSError:
                        pass
        except OSError:
            pass
    return folder / f"v{tag}_{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:16]}.png"


def _gradient_tile(S, top, bot, radius_frac=.24):
    """A rounded square tile S x S: a vertical gradient from top to bot, transparent outside the corners."""
    from PIL import Image, ImageDraw
    col = bytearray()
    for y in range(S):
        t = y / (S - 1)
        col += bytes(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
    tile = Image.frombytes("RGB", (1, S), bytes(col)).resize((S, S))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * radius_frac), fill=255)
    tile.putalpha(mask)
    return tile


def _render_icon_image(entry, custom_path=None):
    from PIL import Image, ImageColor, ImageDraw
    if custom_path and os.path.isfile(custom_path):
        return render_custom_icon(custom_path)
    spec = entry.get("icon")
    if spec and os.path.isfile(str(spec)):           # an image file named in the TOOLS list
        return render_custom_icon(str(spec))
    c1, c2 = entry.get("colors") or DEFAULT_COLORS[sum(map(ord, entry["name"])) % len(DEFAULT_COLORS)]
    cache = _icon_cache_path(entry, spec, (c1, c2))
    if cache is not None and cache.is_file():
        try:
            with Image.open(cache) as im:
                im.load()
                if im.size == (ICON_PX, ICON_PX):
                    return im.convert("RGBA")
        except Exception:                            # noqa: BLE001 - a damaged picture is just drawn again
            pass
    S = ICON_PX * 4
    top, bot = ImageColor.getrgb(c1), ImageColor.getrgb(c2)
    tile = _gradient_tile(S, top, bot)
    overlay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    drawer = ICON_GLYPHS.get(spec)
    if drawer:
        drawer(od, S, bot + (255,))
    else:                                            # no symbol given: use the first letter
        od.text((S / 2, S / 2), entry["name"][:1].upper(), font=_load_font(int(S * .5)),
                fill=WHITE, anchor="mm")
    result = Image.alpha_composite(tile, overlay).resize((ICON_PX, ICON_PX), _resample())
    if cache is not None:
        try:
            tmp = cache.with_name(cache.name + ".tmp")
            result.save(tmp, format="PNG")
            os.replace(tmp, cache)
        except Exception:                            # noqa: BLE001 - not being able to keep it only costs the drawing next time
            pass
    return result


def render_folder_icon(kids, size=ICON_PX, colors=("#64748b", "#334155")):
    """A folder tile: a rounded tile with the pictures of up to nine of its tools (2 x 2 up to four, then 3 x 3). `kids` is a list of
    (entry, custom picture path or None). Returns a PIL image."""
    from PIL import Image, ImageColor, ImageDraw
    S = ICON_PX * 2
    top, bot = ImageColor.getrgb(colors[0]), ImageColor.getrgb(colors[1])
    tile = _gradient_tile(S, top, bot)
    shade = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rounded_rectangle([S * .08, S * .08, S * .92, S * .92], radius=int(S * .18), fill=(255, 255, 255, 38))
    tile = Image.alpha_composite(tile, shade)
    per = 2 if len(kids) <= 4 else 3                       # 2 x 2 for up to four tools, 3 x 3 (up to nine) for more
    cell = int(S * (.38 if per == 2 else .25))
    gap = int(S * (.06 if per == 2 else .04))
    start = (S - per * cell - (per - 1) * gap) // 2
    for n, (entry, path) in enumerate(kids[:per * per]):
        try:
            pic = render_icon_image(entry, path, cell)
        except Exception:                                  # noqa: BLE001 - a tool without a picture leaves its cell empty
            continue
        x = start + (n % per) * (cell + gap)
        y = start + (n // per) * (cell + gap)
        tile.alpha_composite(pic.convert("RGBA"), (x, y))
    return tile.resize((ICON_PX, ICON_PX), _resample()) if size == ICON_PX else tile.resize((size, size), _resample())


class AnimatedIcon:
    """The frames (PhotoImages) and per-frame delays of an animated icon."""

    def __init__(self, frames, delays):
        self.frames, self.delays = frames, delays


def load_animation(path):
    """Frames (RGBA) and delays (ms) of an animated image file, or None if it isn't animated."""
    from PIL import Image
    with Image.open(path) as im:
        n = getattr(im, "n_frames", 1)
        if n <= 1:
            return None
        step = -(-n // MAX_ICON_FRAMES)                 # too many frames: keep every step-th one
        frames, delays = [], []
        for i in range(0, n, step):
            im.seek(i)
            frames.append(im.convert("RGBA"))
            d = im.info.get("duration", 100) or 100
            delays.append(max(20, d * step if d > 10 else 100 * step))
    return frames, delays


def icon_animation(path, size=ICON_PX):
    """An AnimatedIcon for a saved custom icon, or None when the file is a still picture."""
    from PIL import ImageChops, ImageOps, ImageTk
    anim = load_animation(path)
    if not anim:
        return None
    mask = rounded_mask(size)
    photos = []
    for fr in anim[0]:
        fr = ImageOps.fit(fr, (size, size), _resample())
        fr.putalpha(ImageChops.multiply(fr.getchannel("A"), mask))
        photos.append(ImageTk.PhotoImage(fr))
    return AnimatedIcon(photos, anim[1])


def make_tool_icon(entry, custom_path=None, size=ICON_PX):
    """A PhotoImage, an AnimatedIcon (GIF/video pictures), or None (the tile shows a letter)."""
    try:
        from PIL import ImageTk
        if custom_path and os.path.isfile(custom_path):
            anim = icon_animation(custom_path, size)
            if anim:
                return anim
        return ImageTk.PhotoImage(render_icon_image(entry, custom_path, size))
    except Exception:
        return None


def make_card_image(w, h, color, alpha, radius=18):
    """A rounded, semi-transparent card drawn behind a tile (so labels stay readable)."""
    from PIL import Image, ImageColor, ImageDraw, ImageTk
    S = 3
    rgb = ImageColor.getrgb(color)
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=radius * S,
                                         fill=tuple(rgb) + (alpha,))
    return ImageTk.PhotoImage(im.resize((w, h), _resample()))


# ========================= STORING YOUR CUSTOM IMAGES =========================
def _slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "tool"


def store_custom_icon(src_path, key):
    """Copy your picture into the app's data folder (as a small square PNG; GIFs and videos
    become a small animated PNG) so it keeps working even if you later move or delete the
    original. Returns the new path."""
    from PIL import Image, ImageOps
    folder = DATA_DIR / "icons"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{_slug(key)}_{time.time_ns()}.png"   # new name each time: no stale cache
    if Path(str(src_path)).suffix.lower() in media.VIDEO_EXT:
        frames, delays = media.video_to_icon_frames(src_path)
        _save_animated_png(frames, delays, dest)
        return str(dest)
    anim = load_animation(src_path)
    if anim:
        frames = [ImageOps.fit(f, (128, 128), _resample()) for f in anim[0]]
        _save_animated_png(frames, anim[1], dest)
        return str(dest)
    with Image.open(src_path) as im:
        try:
            im.seek(0)
        except (EOFError, AttributeError):
            pass
        im = ImageOps.exif_transpose(im).convert("RGBA")
    im = ImageOps.fit(im, (256, 256), _resample())
    im.save(dest, "PNG")
    return str(dest)


def _save_animated_png(frames, delays, dest):
    frames[0].save(dest, "PNG", save_all=True, append_images=frames[1:], duration=delays, loop=0)


def store_background(src_path):
    """Save a downscaled copy of the background. Videos and GIFs become a silent, looping
    MP4 (audio removed). Returns the new path."""
    from PIL import Image, ImageOps
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if media.is_animated_file(src_path):
        return media.make_background_video(src_path, DATA_DIR / f"background_{time.time_ns()}.mp4")
    with Image.open(src_path) as im:
        try:
            im.seek(0)
        except (EOFError, AttributeError):
            pass
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            im = im.convert("RGBA")
            flat = Image.new("RGB", im.size, (0, 0, 0))
            flat.paste(im, mask=im.getchannel("A"))
            im = flat
        else:
            im = im.convert("RGB")
        im.thumbnail((BACKGROUND_MAX_PX, BACKGROUND_MAX_PX), _resample())
        dest = DATA_DIR / f"background_{time.time_ns()}.jpg"
        im.save(dest, "JPEG", quality=90)
    return str(dest)


def delete_quietly(path):
    """Remove a file we created in the data folder (never anything outside it)."""
    try:
        p = os.path.abspath(path)
        if p.startswith(os.path.abspath(str(DATA_DIR)) + os.sep) and os.path.isfile(p):
            os.remove(p)
    except OSError:
        pass


# ============================= THEMED HELPERS =================================
def themed_menu(parent, pal):
    return tk.Menu(parent, tearoff=0, bg=pal["surface"], fg=pal["fg"],
                   activebackground=pal["accent"], activeforeground=pal["accent_fg"],
                   disabledforeground=pal["muted"], bd=0, relief="flat", font=("Segoe UI", 10))


def popup(menu, x, y):
    try:
        menu.tk_popup(x, y)
    finally:
        menu.grab_release()


def ask_name(parent, title, prompt, initial, apply_theme, hint=None, max_chars=MAX_NAME_CHARS):
    """A small themed 'type a name' dialog. Returns the text, or None if cancelled.
    `hint` replaces the grey line under the box (the default one is about menu names)."""
    top = parent.winfo_toplevel()
    dlg = tk.Toplevel(top)
    dlg.title(title)
    dlg.transient(top)
    dlg.resizable(False, False)
    body = tk.Frame(dlg)
    body.pack(padx=18, pady=16)
    tk.Label(body, text=prompt, anchor="w", justify="left").pack(fill="x")
    var = tk.StringVar(value=initial)
    entry = tk.Entry(body, textvariable=var, width=34, font=("Segoe UI", 11))
    entry.pack(pady=(8, 4), ipady=3)
    tk.Label(body, text=hint if hint is not None else f"Up to {MAX_NAME_CHARS} characters. Leave it empty to go "
                                                      "back to the original name.", anchor="w", justify="left",
             fg="#666666",
             font=("Segoe UI", 9)).pack(fill="x", pady=(0, 12))
    row = tk.Frame(body)
    row.pack(fill="x")
    result = {"value": None}

    def ok(event=None):
        result["value"] = var.get().strip()[:max_chars]
        dlg.destroy()

    def cancel(event=None):
        dlg.destroy()

    tk.Button(row, text="OK", width=10, font=("Segoe UI", 10, "bold"), command=ok).pack(side="right")
    tk.Button(row, text="Cancel", width=10, command=cancel).pack(side="right", padx=(0, 8))
    entry.bind("<Return>", ok)
    dlg.bind("<Escape>", cancel)
    apply_theme(dlg)
    dlg.update_idletasks()
    x = top.winfo_rootx() + (top.winfo_width() - dlg.winfo_reqwidth()) // 2
    y = top.winfo_rooty() + (top.winfo_height() - dlg.winfo_reqheight()) // 3
    dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    try:
        dlg.grab_set()
    except tk.TclError:
        pass
    entry.focus_set()
    entry.select_range(0, "end")
    top.wait_window(dlg)
    return result["value"]


class ReorderDialog:
    """'Arrange tools': drag a tool up/down in the list, or use the arrow buttons.
    The menu updates live. `host` supplies ordered_tools(), label_for(entry), is_favorite(entry),
    set_order(list of ids), reset_order(), apply_theme(widget), root."""

    def __init__(self, host):
        self.host = host
        top = host.root
        self.dlg = dlg = tk.Toplevel(top)
        dlg.title("Arrange tools")
        dlg.transient(top)
        dlg.minsize(dpi.px(320), dpi.px(340))
        body = tk.Frame(dlg)
        body.pack(fill="both", expand=True, padx=16, pady=14)
        tk.Label(body, text="Put your tools in the order you want", font=("Segoe UI", 11, "bold"),
                 anchor="w").pack(fill="x")
        tk.Label(body, text="Drag a tool up or down, or pick it and use the arrows. "
                            "Favorites (\u2605) are always shown first.\n"
                            f"Shortcut: hold Shift and drag the apps in the menu ({REORDER_SHORTCUT}) - no window needed.",
                 fg="#666666", font=("Segoe UI", 9), anchor="w", justify="left", wraplength=330).pack(fill="x", pady=(2, 8))
        buttons = tk.Frame(body)
        buttons.pack(side="bottom", fill="x", pady=(10, 0))
        mid = tk.Frame(body)
        mid.pack(fill="both", expand=True)
        self.lb = tk.Listbox(mid, activestyle="none", exportselection=False, font=("Segoe UI", 11),
                             height=11, bd=0, highlightthickness=1)
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.lb.yview)
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        side = tk.Frame(mid)
        side.pack(side="left", fill="y", padx=(10, 0))
        self.up_btn = tk.Button(side, text="\u25B2  Up", width=9, command=lambda: self.move_by(-1))
        self.up_btn.pack()
        self.down_btn = tk.Button(side, text="\u25BC  Down", width=9, command=lambda: self.move_by(1))
        self.down_btn.pack(pady=(6, 0))
        tk.Button(buttons, text="Done", width=10, font=("Segoe UI", 10, "bold"),
                  command=dlg.destroy).pack(side="right")
        tk.Button(buttons, text="Reset to default order", command=self.reset).pack(side="left")
        self.entries = []
        self.fill()
        self.lb.bind("<ButtonPress-1>", self._press)
        self.lb.bind("<B1-Motion>", self._drag)
        self.lb.bind("<<ListboxSelect>>", lambda e: self._buttons())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        host.apply_theme(dlg)
        dlg.update_idletasks()
        x = top.winfo_rootx() + max(0, (top.winfo_width() - dlg.winfo_reqwidth()) // 2)
        y = top.winfo_rooty() + max(0, (top.winfo_height() - dlg.winfo_reqheight()) // 3)
        dlg.geometry(f"+{x}+{y}")
        self._drag_index = None

    def fill(self, select=None):
        self.entries = list(self.host.ordered_tools())
        self.lb.delete(0, "end")
        for n, e in enumerate(self.entries, 1):
            star = "  \u2605" if self.host.is_favorite(e) else ""
            hid = "  (hidden)" if getattr(self.host, "is_hidden", lambda x: False)(e) else ""
            self.lb.insert("end", f" {n}.  {self.host.label_for(e)}{star}{hid}")
        if select is not None and 0 <= select < len(self.entries):
            self.lb.selection_set(select)
            self.lb.activate(select)
            self.lb.see(select)
        self._buttons()

    def selected(self):
        sel = self.lb.curselection()
        return sel[0] if sel else None

    def _buttons(self):
        i = self.selected()
        self.up_btn.config(state="normal" if i not in (None, 0) else "disabled")
        self.down_btn.config(state="normal" if i is not None and i < len(self.entries) - 1 else "disabled")

    def move_to(self, i, j):
        """Move the tool at position i to position j and tell the menu."""
        if i == j or not (0 <= i < len(self.entries)) or not (0 <= j < len(self.entries)):
            return
        item = self.entries.pop(i)
        self.entries.insert(j, item)
        self.host.set_order([entry_key(e) for e in self.entries])
        self.fill(select=j)

    def move_by(self, step):
        i = self.selected()
        if i is not None:
            self.move_to(i, i + step)

    def _press(self, event):
        i = self.lb.nearest(event.y)
        self._drag_index = i if 0 <= i < len(self.entries) else None
        if self._drag_index is not None:
            self.lb.selection_clear(0, "end")
            self.lb.selection_set(self._drag_index)
            self._buttons()
        return "break"

    def _drag(self, event):
        if self._drag_index is None:
            return
        j = max(0, min(len(self.entries) - 1, self.lb.nearest(event.y)))
        if j != self._drag_index:
            self.move_to(self._drag_index, j)
            self._drag_index = j

    def reset(self):
        self.host.reset_order()
        self.fill(select=self.selected())


def entry_key(entry):
    return entry.get("id", entry["name"])


def run_task(root, message, work, done, apply_theme):
    """Run work() in a thread while a small 'please wait' window is shown, then call
    done(result, error) on the main thread."""
    dlg = tk.Toplevel(root)
    dlg.title("Please wait")
    dlg.transient(root)
    dlg.resizable(False, False)
    dlg.protocol("WM_DELETE_WINDOW", lambda: None)
    body = tk.Frame(dlg)
    body.pack(padx=24, pady=18)
    tk.Label(body, text=message, justify="left").pack(anchor="w")
    bar = ttk.Progressbar(body, mode="indeterminate", length=300)
    bar.pack(pady=(12, 0))
    bar.start(12)
    apply_theme(dlg)
    dlg.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - dlg.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + (root.winfo_height() - dlg.winfo_reqheight()) // 3
    dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    try:
        dlg.grab_set()
    except tk.TclError:
        pass
    box = {}

    def runner():
        try:
            box["result"] = work()
        except Exception as e:                      # noqa: BLE001 - shown to the user
            box["error"] = e
        box["done"] = True

    threading.Thread(target=runner, daemon=True).start()

    def poll():
        if not box.get("done"):
            root.after(100, poll)
            return
        bar.stop()
        dlg.destroy()
        done(box.get("result"), box.get("error"))
    root.after(100, poll)


class WidgetTip:
    """A small themed hint that appears when the pointer rests on a normal widget (a button, say)."""

    def __init__(self, widget, text, get_pal, delay=450):
        self.widget, self.text, self.get_pal, self.delay = widget, text, get_pal, delay
        self.job, self.win = None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")
        widget.bind("<Destroy>", self.hide, add="+")

    def _enter(self, _e=None):
        self.hide()
        self.job = self.widget.after(self.delay, self._show)

    def _show(self):
        self.job = None
        try:
            if not self.widget.winfo_exists():
                return
            pal = self.get_pal()
            self.win = tk.Toplevel(self.widget)
            self.win.wm_overrideredirect(True)
            tk.Label(self.win, text=self.text() if callable(self.text) else self.text, bg=pal["surface"], fg=pal["fg"],
                     padx=9, pady=5, justify="left", wraplength=300, highlightthickness=1,
                     highlightbackground=pal["border"], font=fnt(9)).pack()
            self.win.update_idletasks()
            sw = self.widget.winfo_screenwidth()
            x = self.widget.winfo_rootx()
            x = max(0, min(x, sw - self.win.winfo_reqwidth() - 4))
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            self.win.geometry(f"+{x}+{y}")
        except tk.TclError:
            self.win = None

    def hide(self, _e=None):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None


REORDER_SHORTCUT = "Shift + drag"
REORDER_TIP = ("Rearrange your apps.\nShortcut: hold Shift and drag an app in the menu to put it where you want it "
               "- no window needed.")


class ThemedCanvas(tk.Canvas):
    """Canvas that the theme code can recolor (it calls recolor() on theme changes)."""
    on_recolor = None

    def recolor(self, pal):
        self.configure(bg=pal["bg"])
        if self.on_recolor:
            self.on_recolor()


class HoverTip:
    """The description card that appears after hovering over an icon for a moment."""

    def __init__(self, widget, get_pal):
        self.widget, self.get_pal = widget, get_pal
        self._after = None
        self._win = None

    def schedule(self, title, desc, anchor_rect):
        self.cancel()
        self._after = self.widget.after(
            TOOLTIP_DELAY_MS, lambda: self._show(title, desc, anchor_rect))

    def cancel(self):
        if self._after:
            try:
                self.widget.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        if self._win is not None:
            try:
                self._win.destroy()
            except tk.TclError:
                pass
            self._win = None

    @property
    def visible(self):
        return self._win is not None

    def _show(self, title, desc, rect):
        self._after = None
        pal = self.get_pal()
        win = tk.Toplevel(self.widget)
        win.withdraw()                       # build and position it while hidden (it used to flash at the top-left)
        win.wm_overrideredirect(True)
        win.configure(bg=pal["border"])
        body = tk.Frame(win, bg=pal["surface"])
        body.pack(padx=1, pady=1)
        tk.Label(body, text=title, font=fnt(10, "bold"), anchor="w",
                 bg=pal["surface"], fg=pal["fg"]).pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(body, text=desc, font=fnt(9), justify="left", wraplength=260,
                 anchor="w", bg=pal["surface"], fg=pal["muted"]).pack(fill="x", padx=12, pady=(2, 9))
        win.update_idletasks()
        self._win, self._size, self._rect = win, (win.winfo_reqwidth(), win.winfo_reqheight()), rect
        self._place(*self.widget.winfo_pointerxy())
        try:
            win.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        win.deiconify()

    def _place(self, px, py):
        """Put the card just below-right of the mouse pointer (flipped if it would leave the screen)."""
        w, h = self._size
        sw, sh = self.widget.winfo_screenwidth(), self.widget.winfo_screenheight()
        if px == 0 and py == 0:                         # pointer position unknown: use the icon instead
            rx, ry, rw, rh = self._rect
            px, py = rx + rw // 2, ry + rh // 2
        x, y = px + 14, py + 20
        if x + w > sw - 4:
            x = px - w - 10
        if y + h > sh - 4:
            y = py - h - 12
        self._win.wm_geometry(f"+{max(4, x)}+{max(4, y)}")

    def follow(self, x_root, y_root):
        """Move the card along with the mouse while it is showing."""
        if self._win is not None:
            self._place(x_root, y_root)


def _ellipsize(text, limit=LABEL_MAX_CHARS):
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


_FONTS = {}


def _font(spec):
    """A tkinter Font for a font tuple (kept, so measuring text is cheap)."""
    f = _FONTS.get(spec)
    if f is None:
        if len(_FONTS) > 40:
            _FONTS.clear()
        f = _FONTS[spec] = tkfont.Font(font=spec)
    return f


CUT_MARK = " ..."


_FIT_CACHE = {}
_LINE_H = {}


def line_height(font):
    """Height of one line of text in a tkinter Font (kept: asking Tk is slow compared to a dictionary)."""
    h = _LINE_H.get(font.name)
    if h is None:
        h = _LINE_H[font.name] = max(1, font.metrics("linespace"))
    return h


def fit_text(text, font, width, max_lines):
    """Same as _fit_text, remembered: the menu is drawn again for every search letter, resize and hover, and
    measuring text with Tk is the slowest part of drawing it."""
    key = (font.name, text, int(width), int(max_lines))
    hit = _FIT_CACHE.get(key)
    if hit is None:
        if len(_FIT_CACHE) > 3000:
            _FIT_CACHE.clear()
        hit = _FIT_CACHE[key] = _fit_text(text, font, width, max_lines)
    return hit


def _fit_text(text, font, width, max_lines):
    """Word-wrap `text` into at most `max_lines` lines that are each at most `width` pixels wide.
    Returns (text with newlines, was_cut). When the text does not fit it ends in "..." (Windows style), for
    example "Steam Wishlist Prices" in a one-line space becomes "Steam Wishlist ...". `font` is a tkinter Font."""
    widths = {}

    def measure(t):                                    # each piece of text is measured once
        w = widths.get(t)
        if w is None:
            w = widths[t] = font.measure(t)
        return w
    width = max(8, int(width))
    max_lines = max(1, int(max_lines))
    lines, cur = [], ""
    for word in text.split():
        while measure(word) > width:                   # one word wider than the whole line: break it
            k = len(word)
            while k > 1 and measure(word[:k]) > width:
                k -= 1
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:k])
            word = word[k:]
        if not word:
            continue
        trial = word if not cur else cur + " " + word
        if measure(trial) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur or not lines:
        lines.append(cur)
    if len(lines) <= max_lines:
        return "\n".join(lines), False
    last = lines[max_lines - 1]
    # the text goes on beyond the last line that fits: close that line with "..."
    while last and measure(last + CUT_MARK) > width:
        if " " in last:
            last = last.rsplit(" ", 1)[0]
        else:
            last = last[:-1]
    kept = lines[:max_lines - 1] + [(last + CUT_MARK) if last else CUT_MARK.strip()]
    return "\n".join(kept), True


# ================================== THE GRID ==================================
class ToolGrid(tk.Frame):
    """Scrollable, centered grid of tool icons, drawn on one canvas so that a background
    image can show behind it. `host` (the launcher) supplies the data:
      host.pal, host.layout ('grid' or 'list'), host.tool_icon(entry, size), host.label_for(entry), host.title_for(entry),
      host.visible_tools(), host.is_favorite(entry), host.background_source(),
      host.open_entry(entry), host.context_menu(entry, x, y), host.selection_context_menu(entries, x, y)"""

    def __init__(self, parent, host):
        super().__init__(parent)
        self.host = host
        self.tools = host.visible_tools()
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.canvas = ThemedCanvas(self, highlightthickness=0, bd=0)
        self.canvas.on_recolor = self.redraw
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._on_yscroll)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.vsb.grid_remove()

        self.tip = HoverTip(self.canvas, lambda: self.host.pal)
        self._rects = []          # canvas-space rectangle of each tile
        self._items = []          # (card, icon, label) canvas item ids per tile
        self._photos = []         # keep references, or Tk drops the images
        self._bg_item = None
        self._bg_cache = (None, None, None)
        self.bg_player = media.VideoPlayer()   # plays a video background
        self._bg_photo = None
        self._restart_after = None
        self._anims = []                       # animated icons: [item, AnimatedIcon, frame, due]
        self.snow = Snow(self)                 # December snow behind the tiles
        self._tick_after = None
        self._cards = {}
        self._hover = None
        self._lift = {}                        # tile index -> {"dy", "goal", "shadow"}: the hover lift (see _lift_set)
        self._lift_job = None
        self._shadows = {}                     # (w, h) -> PhotoImage of a soft shadow
        self._drag = None                      # a Shift+drag in progress (see _drag_start)
        self._drag_job = None
        self._cut = {}
        self._expanded = None                  # canvas items of the full name shown while hovering a shortened one
        self._dot_rects = {}                   # tile index -> box of its green "running in the background" dot
        self._dot_over = False
        self._star_rects = {}                  # tile index -> box of its blue "new" star
        self._star_over = False
        self._busy = False
        self._redraw_after = None
        self.listing = False
        self._pos = {}                         # final top-left corner of every tile: {tool key: (x, y)}
        self._disp = {}                        # where each tile is drawn right now (differs while it glides)
        self._layout_key = None
        self._anim_job = None
        self._anim = None
        self._search_ph = False                # becomes True while the search box shows its grey hint text
        self._search_job = None
        self._search_state = None
        self._sb = {"cur": None, "anim": None, "job": None, "open": False, "drag": None, "want_focus": False,
                    "pending": "", "mk": 0.0, "mk_goal": 0.0, "loop": None, "close_job": None}
        self.selected = set()                  # entry keys picked with Ctrl+click, for the bulk right-click menu
        self.android = False                   # Android view: tiles, folders and widgets on a grid with empty cells
        self._cells = []                       # per tile: (row, col, cells wide, cells high)
        self._geom = None                      # (x0, y0, cell width, cell height, columns, rows) of the Android grid
        self._occ = {}                         # (row, col) -> tile index, for the Android grid
        self._resolved = {}                    # tool key -> (row, col) as drawn now
        self._pairs = []                       # per tile: (normal card, hover card)
        self._wmeta = {}                       # tile index -> (entry, x, y, w, h) of a widget
        self._wregions = {}                    # tile index -> [(x1, y1, x2, y2, action)] clickable parts of a widget
        self._wlast = {}                       # tile index -> what the widget showed last (to skip needless repaints)
        self._plus_glide = None                # the + button gliding to its new corner: {'box': ...}
        self._plus_secret = {"clicks": 0, "last": 0.0, "shaking": False, "until": 0.0}
        self._plus_jit = (0.0, 0.0)            # how far the shaking + button is off its place
        self._pd = None                        # the + button being carried (Shift + drag) once it broke free
        self._fdrag = None                     # a press on a download in the Downloads widget (click opens it, a drag takes it out)
        self._wjob = None
        self._adrag = None                     # an Android-view drag in progress
        self._plus_cur = None

        c = self.canvas
        c.bind("<Configure>", self._on_configure)
        c.bind("<Motion>", self._on_motion)
        c.bind("<Leave>", lambda e: self._set_hover(None))
        c.bind("<Button-1>", self._on_click)
        c.bind("<Shift-ButtonPress-1>", self._drag_start)       # Shift + drag: move a tool to another place
        c.bind("<Control-ButtonPress-1>", self._ctrl_press)     # Ctrl + drag on the search bar moves it too
        c.bind("<B1-Motion>", self._drag_motion)
        c.bind("<ButtonRelease-1>", self._drag_release)
        for seq in ("<Button-3>", "<Button-2>"):   # Windows/Linux, macOS
            c.bind(seq, self._on_context)
        install_wheel(self)
        for seq in ("<Control-MouseWheel>", "<Control-Button-4>", "<Control-Button-5>"):
            c.bind(seq, self._on_zoom)
        self._build_search()
        self._build_plus()
        self.secret = PickaxeSecret(self)
        self._start_idle_rainbow()
        self._esc_bind = self.winfo_toplevel().bind("<Escape>", self._clear_selection_key, add="+")
        self._band = RubberBand(c, self._band_hits, self._band_select, accent=lambda: self.host.pal.get("accent", "#4f8cff"),
                                scroll_px=lambda px: self.scroll_px(px))
        self._band_keys = set()

    # ---- drag a box over the tools to select them ----
    def _band_hits(self, x0, y0, x1, y1):
        keys = set()
        for i, (rx1, ry1, rx2, ry2) in enumerate(self._rects):
            if i < len(self.tools) and rx1 <= x1 and rx2 >= x0 and ry1 <= y1 and ry2 >= y0 and self._kind(self.tools[i]) == "tool":
                keys.add(self.host.entry_key(self.tools[i]))
        return keys

    def _band_select(self, keys):
        """Live feedback while the box is dragged: a frame around each tool inside it (the real selection is
        made when the mouse button is let go)."""
        self._band_keys = set(keys)
        c = self.canvas
        c.delete("bandsel")
        accent = self.host.pal.get("accent", "#4f8cff")
        for i, (rx1, ry1, rx2, ry2) in enumerate(self._rects):
            if i < len(self.tools) and self.host.entry_key(self.tools[i]) in keys:
                c.create_rectangle(rx1 - 3, ry1 - 3, rx2 + 3, ry2 + 3, outline=accent, width=3, tags="bandsel")
        c.tag_raise("rubberband")

    def _band_finish(self, event=None):
        """The mouse button went up: True when it ended a box (the tools inside stay selected)."""
        if self._band.start is None:
            return False
        was = self._band.release(event)
        self.canvas.delete("bandsel")
        if was:
            self.selected = set(self._band_keys)
            self.redraw()
        return was

    # ---- the idle rainbow around the search box (see rainbow.py) ----
    RAINBOW_SEGMENTS = 120

    def _start_idle_rainbow(self):
        self._rb = rainbow.IdleRainbow(time.monotonic())
        self._rb_pointer = rainbow.PointerWatch()
        self._rb_items = []
        self._rb_retract = None
        self._rb_reach = 0.0
        self._rb_grow = None
        self._rb_box = None
        self._rb_job = None
        self._rb_binds = []
        top = self.winfo_toplevel()
        for seq in ("<Key>", "<ButtonPress>", "<MouseWheel>", "<Button-4>", "<Button-5>"):
            self._rb_binds.append((seq, top.bind(seq, self._rb_input, add="+")))
        self._rb_binds.append(("<Motion>", top.bind("<Motion>", self._rb_motion, add="+")))
        self._rb_job = self.after(250, self._rb_tick)

    RETRACT_S = 0.3             # sliding back behind the search box when somebody touches the menu

    def _rb_input(self, _e=None):
        now = time.monotonic()
        self._rb.activity(now)
        if not self._rb_items:
            return
        if self._rb_retract is None:
            if self._rb_reach > 0.03:                            # slide away instead of vanishing
                self._rb_retract = (now, self._rb_reach)
                if self._rb_job is not None:
                    try:
                        self.after_cancel(self._rb_job)
                    except tk.TclError:
                        pass
                self._rb_job = self.after(1, self._rb_tick)
            else:
                self._rb_clear()

    def _rb_motion(self, e):
        if self._rb_pointer.moved(e.x_root, e.y_root):
            self._rb_input()

    def _rb_allowed(self):
        """Only when the home screen is really sitting there waiting: visible, no dialog on top, search box unused."""
        try:
            top = self.winfo_toplevel()
            if not self.winfo_viewable() or top.state() in ("iconic", "withdrawn"):
                return False
            focus = top.focus_displayof()
            if focus is not None and focus.winfo_toplevel() is not top:
                return False                                  # a dialog (Settings, a picker...) has the focus
            if focus is self.search_entry or self.search_text():
                return False
            if not self._sb_visible() or self._sb["drag"] is not None:
                return False
        except tk.TclError:
            return False
        return True

    def _rb_clear(self):
        self._rb_retract = None
        self._rb_reach = 0.0
        self._rb_grow = None
        if self._rb_items:
            try:
                self.canvas.delete("rainbow")
            except tk.TclError:
                pass
            self._rb_items = []

    def _rb_tick(self):
        self._rb_job = None
        try:
            now = time.monotonic()
            if self._rb_retract is not None:
                t0, r0 = self._rb_retract
                t = (now - t0) / self.RETRACT_S
                if t >= 1.0:
                    self._rb_clear()
                    delay = 250
                else:
                    self._rb_paint(r0 * (1.0 - rainbow.ease(t)), now)
                    delay = 16
            else:
                progress = self._rb.tick(now, self._rb_allowed())
                if progress is None:
                    self._rb_clear()
                    delay = 250
                else:
                    self._rb_paint(rainbow.reach(progress), now)
                    delay = 16 if progress < rainbow.EXPAND or progress > 1 - rainbow.EXPAND else 40
            self._rb_job = self.after(delay, self._rb_tick)
        except tk.TclError:
            pass                                                # the window is going away

    def _rb_paint(self, r, now):
        """Draw the coloured ring with reach r (0 = hidden behind the search box ... 1 = fully out)."""
        box = getattr(self, "_search_box", None)
        if box is None or not self._sb_visible():
            return
        c = self.canvas
        n = self.RAINBOW_SEGMENTS
        self._rb_reach = r
        grow = rainbow.ring_grow(r)
        if not self._rb_items:
            for i in range(n):
                self._rb_items.append(c.create_line(0, 0, 0, 0, 0, 0, width=rainbow.RING_WIDTH, capstyle="round",
                                                    tags=("rainbow",)))
            self._rb_grow = None
        if grow != self._rb_grow or box != self._rb_box:          # only the colours move while it holds still
            bw, bh = box[2] - box[0], box[3] - box[1]
            round_ = min(1.0, max(0.0, 1.0 - (bw - bh) / (bh * 0.6)))      # the glass button is a circle
            pts = rainbow.pill_points(*box, n, grow=grow, corner=0.8 + 0.2 * round_)
            for i, item in enumerate(self._rb_items):
                a, b = pts[i], pts[(i + 1) % n]
                c.coords(item, a[0], a[1], b[0], b[1])
            self._rb_grow, self._rb_box = grow, box
        spin = rainbow.spin_at(now)
        for i, item in enumerate(self._rb_items):
            c.itemconfigure(item, fill=rainbow.hue_color(i / n - spin))
        c.tag_lower("rainbow", self._s_fill)

    def _on_zoom(self, event):
        """Ctrl + mouse wheel over the menu: bigger / smaller tiles (the normal wheel scrolling is skipped)."""
        if self.secret.busy():
            return "break"
        up = getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0
        zoom = getattr(self.host, "zoom_menu", None)
        if zoom is not None:
            self.tip.cancel()
            zoom(1 if up else -1)
        return "break"

    # ---- drawing ----
    def _on_configure(self, event=None):
        if self._redraw_after:
            try:
                self.after_cancel(self._redraw_after)
            except tk.TclError:
                pass
        self._redraw_after = self.after(40, self.redraw)

    def redraw(self, animate=False):
        """Draw everything again. With animate=True the tiles that changed place glide to their new spot."""
        self._redraw_after = None
        if self._busy:
            return
        self._busy = True
        try:
            self._redraw(animate)
        except tk.TclError:
            pass   # window is closing
        finally:
            self._busy = False

    def _card_image(self, key, color, alpha, w=TILE_W, h=TILE_H):
        key = key + (w, h)
        if key not in self._cards:
            try:
                self._cards[key] = make_card_image(w, h, color, alpha)
            except Exception:
                self._cards[key] = None
        return self._cards[key]

    def _scaled_background(self, src, width, height):
        cached = self._bg_cache
        if cached[0] is not src or cached[1] != (width, height):
            from PIL import Image, ImageOps, ImageTk
            resample = getattr(Image, "Resampling", Image).BILINEAR
            photo = ImageTk.PhotoImage(ImageOps.fit(src, (width, height), resample))  # "cover" fit
            self._bg_cache = (src, (width, height), photo)
        return self._bg_cache[2]

    def _redraw(self, animate=False):
        c = self.canvas
        width, height = c.winfo_width(), c.winfo_height()
        if width < 40 or height < 40:
            return
        if self._drag is not None and self._drag.get("moved"):
            self._drag_cancel_state()                 # the menu changed under the pointer: drop the drag
            c.configure(cursor="")
        if self._adrag is not None and self._adrag.get("moved"):
            self._a_end()
        prev_pos, prev_key = dict(self._disp), self._layout_key      # where the tiles are on screen right now
        self._stop_anim()
        pal = self.host.pal
        c.configure(bg=pal["bg"])
        self.tools = (getattr(self.host, "menu_entries", None) or self.host.visible_tools)()
        if self.selected:
            self.selected &= {self.host.entry_key(e) for e in self.tools if self._kind(e) == "tool"}
        n = len(self.tools)
        self.listing = getattr(self.host, "layout", "grid") == "list"
        ms = getattr(self.host, "menu_scale", 1.0) * dpi.SCALE       # menu size setting / Ctrl + wheel / 4K screens
        ts = getattr(self.host, "text_scale", 1.0)       # text size setting
        S = lambda v: max(1, round(v * ms))              # noqa: E731 - scale a pixel size
        self._ms, self._S = ms, S
        extra_text = max(0.0, ts - 1.0)
        tile_pad = max(2, S(TILE_PAD))
        icon_px = S(ICON_PX)
        list_icon_px = S(LIST_ICON_PX)
        self._icon_px_grid, self._icon_px_list = icon_px, list_icon_px
        row_h = S(LIST_ROW_H) + round(extra_text * 30)
        row_gap = max(3, S(LIST_ROW_GAP))
        # the search bar keeps its own strip free: at the top, the bottom, or a column on the left / right side
        left_room, top_room, right_room, bottom_room = self._sb_rooms()
        _pt, _pb = self._plus_rooms()
        top_room, bottom_room = max(top_room, _pt), max(bottom_room, _pb)
        avail_w = max(120, width - left_room - right_room)
        self.android, self._geom, cells = False, None, None
        if self.listing:
            row_w = max(200, min(round(LIST_MAX_W * max(1.0, ms)), avail_w - 24))
            x0 = left_room + (avail_w - row_w) // 2
            need = n * (row_h + row_gap) + 12 + top_room
            tile_w, tile_h = row_w, row_h
        else:
            tile_w = S(TILE_W) + round(extra_text * 40 * ms)
            tile_h = S(TILE_H) + round(extra_text * 40 * ms)
            cell_w, cell_h = tile_w + 2 * tile_pad, tile_h + 2 * tile_pad
            self.android = bool(getattr(self.host, "android_active", lambda: False)())
            if self.android:
                cols = max(1, (avail_w - 16) // cell_w)
                cells, rows = self._android_cells(cols)
                x0 = left_room + (avail_w - cols * cell_w) // 2
                need = rows * cell_h + 12 + top_room + bottom_room
                if need > height or need + cell_h <= height:
                    need += cell_h        # one spare row to drop things into (only when it is not what makes the menu scroll)
                self._geom = (x0, 6 + top_room, cell_w, cell_h, cols, rows)
            else:
                cols = max(1, min(max(n, 1), (avail_w - 16) // cell_w))
                rows = (n + cols - 1) // cols
                cells = [(k // cols, k % cols, 1, 1) for k in range(n)]
                x0 = left_room + (avail_w - cols * cell_w) // 2
                need = rows * cell_h + 12 + top_room + bottom_room
            self._cells = list(cells)
        layout_key = (self.listing, tile_w, tile_h, cols if not self.listing else 0, self.android)

        for item in c.find_all():                 # everything but the floating search box is drawn again
            if "search" not in c.gettags(item) and SECRET_TAG not in c.gettags(item) and "plus" not in c.gettags(item):
                c.delete(item)
        self._photos = []
        self._rects, self._items, self._pairs = [], [], []
        self._wmeta, self._wregions, self._wlast = {}, {}, {}
        self._dot_rects, self._dot_over = {}, False
        self._star_rects, self._star_over = {}, False
        self._cut = {}                            # tiles whose name had to be shortened: index -> data for the full name
        self._expanded = None
        self._rb_items = []                       # the rainbow ring was deleted with the rest: draw it again if due
        self._rb_grow, self._rb_retract = None, None
        self._hover = None
        self._lift_reset()
        self.tip.cancel()

        # background picture or video (kept in view while scrolling, see _on_yscroll)
        bg = self.host.background_source()
        has_bg = False
        self._bg_item = None
        self._anims = []
        if bg is not None and bg[0] == "video":
            self._ensure_video(bg[1], width, height)
            self._bg_item = c.create_image(0, c.canvasy(0), image=self._bg_photo or "", anchor="nw",
                                           tags="bg")
            has_bg = True
        else:
            self._stop_video()
            if bg is not None:
                try:
                    photo = self._scaled_background(bg[1], width, height)
                    self._bg_item = c.create_image(0, c.canvasy(0), image=photo, anchor="nw", tags="bg")
                    has_bg = True
                except Exception:
                    self._bg_item = None

        self._card_normal = (self._card_image(("n", pal["surface"], has_bg), pal["surface"], 185, tile_w, tile_h)
                             if has_bg else None)
        self._card_hover = self._card_image(("h", pal["button"], has_bg), pal["button"], 238 if has_bg else 255,
                                            tile_w, tile_h)

        new_pos = {}
        self._resolved = {}
        for i, entry in enumerate(self.tools):
            kind = self._kind(entry)
            if self.listing:
                indent = S(28) if entry.get("_indent") else 0
                x = x0 + indent
                y = 6 + top_room + i * (row_h + row_gap)
                ew, eh = tile_w - indent, tile_h
            else:
                row, col, cw, ch = cells[i]
                x = x0 + col * cell_w + tile_pad
                y = 6 + top_room + row * cell_h + tile_pad
                ew, eh = cw * cell_w - 2 * tile_pad, ch * cell_h - 2 * tile_pad
                self._resolved[self.host.entry_key(entry)] = (row, col)
            self._rects.append((x, y, x + ew, y + eh))
            tg = f"tile{i}"
            new_pos[self.host.entry_key(entry)] = (x, y)
            if kind == "widget":
                card = self._draw_widget(i, entry, x, y, ew, eh, tg, has_bg)
                self._items.append((card, card, card))
                self._pairs.append((None, None))
                continue
            if (ew, eh) == (tile_w, tile_h):
                normal, hover = self._card_normal, self._card_hover
            else:
                normal = (self._card_image(("n", pal["surface"], has_bg), pal["surface"], 185, ew, eh) if has_bg else None)
                hover = self._card_image(("h", pal["button"], has_bg), pal["button"], 238 if has_bg else 255, ew, eh)
            self._pairs.append((normal, hover))
            card = c.create_image(x, y, image=normal or "", anchor="nw", tags=tg,
                                  state="normal" if normal else "hidden")
            if self.listing:
                px = list_icon_px
                photo = self.host.tool_icon(entry, px)
                cx, cy = x + S(16) + px // 2, y + eh // 2
            else:
                px = icon_px
                photo = self.host.tool_icon(entry, px)
                cx, cy = x + ew // 2, y + S(12) + px // 2
            if isinstance(photo, AnimatedIcon):
                icon = c.create_image(cx, cy, image=photo.frames[0], tags=tg)
                self._anims.append([icon, photo, 0, time.perf_counter() + photo.delays[0] / 1000])
            elif photo is not None:
                self._photos.append(photo)
                icon = c.create_image(cx, cy, image=photo, tags=tg)
            else:
                icon = c.create_text(cx, cy, text=entry["name"][:1].upper(),
                                     font=("Segoe UI", max(8, round((18 if self.listing else 30) * ms)), "bold"),
                                     fill=pal["fg"], tags=tg)
            off = getattr(self.host, "is_disabled", lambda e: False)(entry)       # switched off by the maintainer
            name = ("\u26D4 " if off else "") + self.host.label_for(entry)
            colour = pal["muted"] if off else pal["fg"]
            if self.listing:
                tx = x + S(16) + px + 14
                avail = max(60, x + ew - 44 - tx)
                f_name, f_desc = fnt(11, "bold"), fnt(9)
                desc_text = "Switched off by the administrator." if off else entry.get("desc", "")
                name_text, cut1 = fit_text(name, _font(f_name), avail, 1)
                desc_top = S(12) + round(21 * ts)
                desc_lines = max(1, int((eh - desc_top - S(3) + S(4)) // line_height(_font(f_desc))))
                desc_fit, cut2 = fit_text(desc_text, _font(f_desc), avail, desc_lines)
                label = c.create_text(tx, y + S(12), text=name_text, font=f_name, fill=colour, anchor="nw", tags=tg)
                c.create_text(tx, y + desc_top, text=desc_fit, font=f_desc, fill=pal["muted"], anchor="nw", tags=tg)
                if cut1 or cut2:
                    self._cut[i] = None                      # the tip shows the whole name and description
            else:
                f_lab = fnt(10)
                lab_w = ew - 8
                lab_top = y + S(12) + icon_px + S(5)
                line_h = line_height(_font(f_lab))
                # how many lines fit under the icon without leaving the tile (a few pixels of slack)
                room = (y + eh - S(2)) - lab_top + S(6)
                name_fit, was_cut = fit_text(name, _font(f_lab), lab_w, max(1, int(room // line_h)))
                label = c.create_text(cx, lab_top, text=name_fit, font=f_lab, fill=colour,
                                      justify="center", anchor="n", tags=tg)
                if was_cut:
                    self._cut[i] = (name, cx, lab_top, lab_w, x, ew)
            self._items.append((card, icon, label))
            if self.host.entry_key(entry) in self.selected:
                c.create_rectangle(x - 3, y - 3, x + ew + 3, y + eh + 3, outline=pal["accent"],
                                   width=3, tags=tg)
            if self.listing and kind == "folder":
                c.create_text(x + ew - 20, y + eh // 2, text="\u25BE" if entry.get("open", True) else "\u25B8",
                              fill=pal["muted"], font=fnt(14), tags=tg)
            if self.host.is_favorite(entry):
                if self.listing:
                    c.create_text(x + ew - 20, y + eh // 2, text="\u2605", fill="#f5b301",
                                  font=fnt(14), tags=tg)
                else:
                    c.create_text(x + ew - 13, y + S(12), text="\u2605", fill="#f5b301",
                                  font=fnt(13), tags=tg)
            if getattr(self.host, "has_badge", lambda e: False)(entry):       # unread reminders / e-mails: a red dot
                bd = max(9, S(13))
                if self.listing:
                    bx, by = x + ew - S(52), y + eh // 2 - bd // 2
                else:
                    bx, by = cx + icon_px // 2 - bd // 2, y + S(12) - bd // 3
                c.create_oval(bx, by, bx + bd, by + bd, fill="#e5484d", outline=pal["bg"] if not has_bg else "#ffffff",
                              width=2, tags=tg)
            new_star = bool(getattr(self.host, "is_new", lambda e: False)(entry))
            if new_star:                                                     # something new in it (see news.py): a small blue star
                sd = max(14, S(18))
                if self.listing:
                    sx, sy = x + ew - S(84), y + eh // 2
                else:
                    sx, sy = x + S(8) + sd // 2, y + S(8) + sd // 2
                news.draw_star(c, sx, sy, sd, tags=(tg,))
                self._star_rects[i] = (sx - sd / 2, sy - sd / 2, sx + sd / 2, sy + sd / 2)
            if getattr(self.host, "is_open", lambda e: False)(entry):       # kept open in the background
                dot = max(6, S(9))
                dx, dy = (x + S(8), y + S(8)) if not self.listing else (x + S(6), y + S(6))
                if new_star and not self.listing:
                    dx += max(14, S(18)) + S(4)
                c.create_oval(dx, dy, dx + dot, dy + dot, fill="#34c759", outline=pal["bg"] if not has_bg else "#ffffff",
                              width=1, tags=tg)
                self._dot_rects[i] = (dx, dy, dx + dot, dy + dot)
        self._photos.extend(p for p in (self._card_normal, self._card_hover) if p is not None)
        if self._bg_item is not None:
            if bg[0] != "video":
                self._photos.append(self._bg_cache[2])
            c.tag_lower(self._bg_item)
        self.snow.attach()
        self._start_tick()

        if n == 0:
            q = getattr(self.host, "query", "")
            c.create_text(width // 2, height // 2 - 20, text=f"No apps match \u201c{q}\u201d" if q else "No apps to show",
                          font=fnt(12), fill=pal["muted"], justify="center")
        c.configure(scrollregion=(0, 0, width, max(need, height)))
        if need > height:
            self.vsb.grid()
        else:
            self.vsb.grid_remove()
            c.yview_moveto(0)
        self._layout_key = layout_key
        self._pos = new_pos
        self._disp = dict(new_pos)
        self._place_search(pal, animate=animate)
        self._place_plus(pal)
        self.secret.after_redraw()
        if animate and prev_pos and prev_key is not None and prev_key[:3] == layout_key[:3]:
            self._start_anim(prev_pos)

    # ---- video background and animated icons ----
    def _ensure_video(self, path, w, h):
        p = self.bg_player
        if p.active and p.path == str(path):
            if p.size == (w, h):
                self._cancel_restart()
            else:                       # window resized: restart once it stops changing
                self._cancel_restart()
                self._restart_after = self.after(300, lambda: self._restart_video(path))
            return
        self._cancel_restart()
        self._bg_photo = None
        p.start(path, w, h)

    def _restart_video(self, path):
        self._restart_after = None
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w >= 40 and h >= 40:
            self.bg_player.start(path, w, h)

    def _cancel_restart(self):
        if self._restart_after:
            try:
                self.after_cancel(self._restart_after)
            except tk.TclError:
                pass
            self._restart_after = None

    def _stop_video(self):
        self._cancel_restart()
        self.bg_player.stop()
        self._bg_photo = None

    def _start_tick(self):
        if self._tick_after is None and (self._anims or self.bg_player.active):
            self._tick_after = self.after(30, self._tick)

    def _tick(self):
        self._tick_after = None
        c = self.canvas
        if self.secret.busy():                 # the locked menu holds still (animated icons, background video)
            self._tick_after = self.after(250, self._tick)
            return
        try:
            if self._bg_item is not None and self.bg_player.active:
                fr = self.bg_player.take()
                if fr:
                    from PIL import Image, ImageTk
                    w, h, data = fr
                    img = Image.frombytes("RGB", (w, h), data)
                    if self._bg_photo is None or (self._bg_photo.width(), self._bg_photo.height()) != (w, h):
                        self._bg_photo = ImageTk.PhotoImage(img)
                        c.itemconfigure(self._bg_item, image=self._bg_photo)
                    else:
                        self._bg_photo.paste(img)
            now = time.perf_counter()
            for a in self._anims:
                item, anim, idx, due = a
                if now >= due:
                    idx = (idx + 1) % len(anim.frames)
                    c.itemconfigure(item, image=anim.frames[idx])
                    a[2], a[3] = idx, now + anim.delays[idx] / 1000
        except tk.TclError:
            return
        self._start_tick()

    def _on_yscroll(self, first, last):
        self.vsb.set(first, last)
        try:
            if self._bg_item is not None:
                self.canvas.coords(self._bg_item, 0, self.canvas.canvasy(0))
            self._place_search()
            self._place_plus()
            if getattr(self, "secret", None) is not None:
                self.secret.sync()
        except tk.TclError:
            pass

    # ---- Android view: tiles, folders and widgets on a grid with empty cells ----
    @staticmethod
    def _kind(entry):
        if entry.get("widget"):
            return "widget"
        if entry.get("folder"):
            return "folder"
        return "tool"

    def _android_cells(self, cols):
        """Where every entry goes on a grid `cols` wide: ([(row, col, cells wide, cells high)], rows used)."""
        host = self.host
        items = []
        for e in self.tools:
            w, h = menulayout.widget_size(e["widget"], cols, e.get("size")) if e.get("widget") else (1, 1)
            items.append((host.entry_key(e), w, h))
        custom = getattr(host, "custom", None)
        place = custom.get("place") if isinstance(custom, dict) else None
        resolved, rows = menulayout.resolve(items, place if isinstance(place, dict) else {}, cols)
        self._sizes = {k: (w, h) for k, w, h in items}
        self._occ = menulayout.occupancy(resolved, items)
        self._index_of = {k: n for n, (k, _w, _h) in enumerate(items)}
        return [(resolved[k][0], resolved[k][1], w, h) for k, w, h in items], rows

    def resolved_places(self):
        """{key: (row, col)} of everything as drawn now (the Android view)."""
        return dict(self._resolved)

    # ---- the "+" button (add widgets, the App screen) ----
    def _build_plus(self):
        c = self.canvas
        self._p_shadow = c.create_oval(0, 0, 0, 0, fill="#000000", stipple="gray25", outline="", tags="plus")
        self._p_border = c.create_oval(0, 0, 0, 0, fill="#888888", outline="", tags="plus")
        self._p_fill = c.create_oval(0, 0, 0, 0, fill="#ffffff", outline="", tags="plus")
        self._p_h = c.create_line(0, 0, 0, 0, fill="#888888", width=3, capstyle="round", tags="plus")
        self._p_v = c.create_line(0, 0, 0, 0, fill="#888888", width=3, capstyle="round", tags="plus")
        c.itemconfigure("plus", state="hidden")
        for it in (self._p_border, self._p_fill, self._p_h, self._p_v):
            c.tag_bind(it, "<Button-1>", self._plus_click)
            c.tag_bind(it, "<Enter>", lambda e: self._plus_hover(True))
            c.tag_bind(it, "<Leave>", lambda e: self._plus_hover(False))

    def _plus_wanted(self):
        return bool(getattr(self.host, "plus_visible", lambda: False)())

    def _plus_anchor_box(self, a):
        """The button's box (view coordinates) at one of the eight anchors (the same places the search bar can go)."""
        width, height, H, _W, _WE = self._sb_dims()
        m = SEARCH_MARGIN
        top, bottom = 12, height - H - 16
        x_l, x_r, x_c = m, width - m - H, (width - H) / 2
        y_c = (height - H) / 2
        pos = {"tl": (x_l, top), "t": (x_c, top), "tr": (x_r, top), "l": (x_l, y_c), "r": (x_r, y_c),
               "bl": (x_l, bottom), "b": (x_c, bottom), "br": (x_r, bottom)}[a]
        return (pos[0], pos[1], pos[0] + H, pos[1] + H)

    def _plus_clash(self, box, sbox):
        """Do the button and the search bar's box get in each other's way?"""
        if sbox is None:
            return False
        return not (box[2] + 8 < sbox[0] or box[0] - 8 > sbox[2] or box[3] + 8 < sbox[1] or box[1] - 8 > sbox[3])

    def _sb_wide_box(self):
        """The most room the search bar can take where it is now (a side icon opens wider): used to keep the + out of it."""
        if not self._sb_visible():
            return None
        a = self._sb_anchor()
        x0, y0, x1, y1 = self._sb_target(a, True if a in SEARCH_SIDES else None)
        return (x0, y0, x1, y1)

    def _plus_anchor(self):
        a = getattr(self.host, "plus_anchor", None)
        return a if a in SEARCH_ANCHORS and getattr(self.host, "plus_free", lambda: False)() else None

    def _plus_box(self):
        """Where the button goes (view coordinates): its own anchor once it broke free, else a corner the search bar is not in."""
        if self._plus_glide is not None:
            return self._plus_glide["box"]
        width, height, H, _W, _WE = self._sb_dims()
        m = SEARCH_MARGIN
        sbox = self._sb_wide_box()
        a = self._plus_anchor()
        if a is not None:
            box = self._plus_anchor_box(a)
            if not self._plus_clash(box, sbox):
                return box
        cands = [(width - m - H, height - H - 16), (m, height - H - 16), (width - m - H, 12), (m, 12)]
        for x, y in cands:
            box = (x, y, x + H, y + H)
            if not self._plus_clash(box, sbox):
                return box
        x, y = cands[0]
        return (x, y, x + H, y + H)

    def _plus_rooms(self):
        """(top, bottom) the tiles keep free so that the button never sits on top of one."""
        if not self._plus_wanted() or self.canvas.winfo_height() < 40:
            return 0, 0
        box = self._plus_box()
        room = (box[3] - box[1]) + 26
        if self._plus_anchor() in ("l", "r"):
            return 0, 0                                      # at a side the button just floats over the edge
        return (room, 0) if box[1] < self.canvas.winfo_height() / 2 else (0, room + self._taskbar_lift())

    def _place_plus(self, pal=None):
        c = self.canvas
        pal = pal or self.host.pal
        if not self._plus_wanted() or c.winfo_width() < 40 or c.winfo_height() < 40:
            c.itemconfigure("plus", state="hidden")
            self._plus_cur = None
            return
        x0, y0, x1, y1 = self._plus_box()
        top = c.canvasy(0)
        y0, y1 = y0 + top, y1 + top
        self._plus_cur = (x0, y0, x1, y1)
        x0, x1 = x0 + self._plus_jit[0], x1 + self._plus_jit[0]
        y0, y1 = y0 + self._plus_jit[1], y1 + self._plus_jit[1]
        c.itemconfigure("plus", state="normal")
        c.coords(self._p_shadow, x0 + 1, y0 + 4, x1 + 1, y1 + 4)
        c.coords(self._p_border, x0 - 1, y0 - 1, x1 + 1, y1 + 1)
        c.coords(self._p_fill, x0, y0, x1, y1)
        cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * 0.22
        c.coords(self._p_h, cx - r, cy, cx + r, cy)
        c.coords(self._p_v, cx, cy - r, cx, cy + r)
        c.itemconfigure(self._p_border, fill=pal["border"])
        c.itemconfigure(self._p_fill, fill=pal["surface"])
        c.itemconfigure(self._p_h, fill=pal["accent"] if "accent" in pal else pal["muted"])
        c.itemconfigure(self._p_v, fill=pal["accent"] if "accent" in pal else pal["muted"])
        c.tag_raise("plus")

    def _plus_hover(self, on):
        try:
            pal = self.host.pal
            self.canvas.itemconfigure(self._p_fill, fill=pal["button"] if on else pal["surface"])
            self.canvas.configure(cursor="hand2" if on else "")
        except tk.TclError:
            pass

    def _plus_hit(self, x, y, margin=2):
        box = self._plus_cur
        if box is None or not self._plus_wanted():
            return False
        cx, cy = self.canvas.canvasx(x), self.canvas.canvasy(y)
        return box[0] - margin <= cx <= box[2] + margin and box[1] - margin <= cy <= box[3] + margin

    PLUS_POKES = 5                 # pokes in a row that make the button shake
    PLUS_GAP_S = 2.5               # a longer pause between two pokes starts counting again
    PLUS_SHAKE_S = 20.0            # it shakes this long, waiting for one more poke

    def _plus_click(self, event):
        if self.secret.busy() or self._pd is not None:
            return
        self.tip.cancel()
        freed = getattr(self.host, "plus_free", lambda: False)() and not self._plus_again()
        if freed:
            if event.state & 0x1:                                   # Shift + click is for carrying the button, not for pressing it
                return
            if time.time() - getattr(self, "_plus_dragged_at", 0.0) < 0.4:
                return                                              # the click that ended a carry
            self.host.open_add_panel()
            return
        sec = self._plus_secret
        now = time.time()
        if sec["shaking"] and now <= sec["until"]:                 # the one more poke: it breaks free
            self._plus_stop_shaking()
            self._plus_break_free()
            return
        if sec["shaking"]:
            self._plus_stop_shaking()
        sec["clicks"] = sec["clicks"] + 1 if now - sec["last"] <= self.PLUS_GAP_S else 1
        sec["last"] = now
        if sec["clicks"] == 1:
            self.host.open_add_panel()                              # the first poke is a normal press
        elif sec["clicks"] >= self.PLUS_POKES:
            sec["clicks"] = 0
            try:
                self.host.close_panels()
            except Exception:                                       # noqa: BLE001
                pass
            self._plus_start_shaking()

    def _plus_again(self):
        hub = getattr(self.host, "secrets", None)
        try:
            return bool(hub is not None and hub.again("plus"))
        except Exception:                                           # noqa: BLE001
            return False

    def plus_secret_reset(self):
        """The RESET code: the five pokes count from the start again."""
        self._plus_stop_shaking()
        self._plus_secret.update({"clicks": 0, "last": 0.0, "shaking": False, "until": 0.0})

    def _plus_start_shaking(self):
        sec = self._plus_secret
        sec["shaking"], sec["until"] = True, time.time() + self.PLUS_SHAKE_S
        self._plus_shake_tick()

    def _plus_shake_tick(self):
        sec = self._plus_secret
        if not sec["shaking"]:
            return
        if time.time() > sec["until"]:
            self._plus_stop_shaking()
            return
        t = time.time() * 38
        self._plus_jit = (math.sin(t) * 3.0, math.cos(t * 1.3) * 2.0)
        try:
            self._place_plus()
            self._plus_job = self.after(30, self._plus_shake_tick)
        except tk.TclError:
            sec["shaking"] = False

    def _plus_stop_shaking(self):
        self._plus_secret["shaking"] = False
        self._plus_jit = (0.0, 0.0)
        try:
            self._place_plus()
        except tk.TclError:
            pass

    def _plus_other_corner(self):
        """The corner the button breaks free to: across from where it is (same edge first), never one the search bar is in."""
        cur = self._plus_box()
        width, height = self._sb_dims()[:2]
        right, bottom = cur[0] > width / 2, cur[1] > height / 2
        sbox = self._sb_wide_box()
        order = [("b" if bottom else "t") + ("l" if right else "r"), ("t" if bottom else "b") + ("l" if right else "r"),
                 ("t" if bottom else "b") + ("r" if right else "l"), ("b" if bottom else "t") + ("r" if right else "l")]
        for a in order:
            if not self._plus_clash(self._plus_anchor_box(a), sbox):
                return a
        return order[0]

    def _plus_break_free(self):
        """The sixth poke: the button jumps to the other corner, and from now on it can be carried."""
        target = self._plus_other_corner()
        start = self._plus_box()
        end = self._plus_anchor_box(target)
        t0 = time.perf_counter()

        def step():
            k = min(1.0, (time.perf_counter() - t0) / 0.5)
            e = 1 - (1 - k) ** 3
            lift = math.sin(k * math.pi) * 40                    # a little hop on the way
            self._plus_glide = {"box": tuple(start[i] + (end[i] - start[i]) * e - (lift if i in (1, 3) else 0.0) for i in range(4))}
            try:
                self._place_plus()
            except tk.TclError:
                self._plus_glide = None
                return
            if k < 1.0:
                self.after(16, step)
            else:
                self._plus_glide = None
                setter = getattr(self.host, "set_plus_anchor", None)
                if setter is not None:
                    setter(target)
                self.redraw(animate=True)
                self.host.secrets.clear_again("plus")
                self.host.secrets.unlock("secret_plus_free", "plus")
        step()

    # ---- the freed + button: Shift + drag it to any anchor, never onto the search bar
    def _plus_allowed(self, a):
        return not self._plus_clash(self._plus_anchor_box(a), self._sb_wide_box())

    def _plus_nearest(self, x, y):
        best, best_d = None, None
        for a in SEARCH_ANCHORS:
            if not self._plus_allowed(a):
                continue
            b = self._plus_anchor_box(a)
            d = (x - (b[0] + b[2]) / 2) ** 2 + (y - (b[1] + b[3]) / 2) ** 2
            if best_d is None or d < best_d:
                best, best_d = a, d
        return best

    def _plus_drag_start(self, x, y):
        if not getattr(self.host, "plus_free", lambda: False)() or self._plus_cur is None:
            return False
        self._pd = {"x0": x, "y0": y, "moved": False, "near": self._plus_anchor() or None, "orig": self._plus_anchor()}
        return True

    def _plus_drag_move(self, x, y):
        d = self._pd
        if d is None:
            return False
        if not d["moved"]:
            if abs(x - d["x0"]) < self.DRAG_PIXELS and abs(y - d["y0"]) < self.DRAG_PIXELS:
                return True
            d["moved"] = True
            self.canvas.configure(cursor="fleur")
        d["near"] = self._plus_nearest(x, y)
        _w, _h, H, _W, _WE = self._sb_dims()
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        cx, cy = min(max(x, H / 2), w - H / 2), min(max(y, H / 2), h - H / 2)
        self._plus_glide = {"box": (cx - H / 2, cy - H / 2, cx + H / 2, cy + H / 2)}
        self._plus_marks(d["near"])
        self._place_plus()
        return True

    def _plus_marks(self, near):
        c = self.canvas
        pal = self.host.pal
        top = c.canvasy(0)
        c.delete("pmark")
        for a in SEARCH_ANCHORS:
            if not self._plus_allowed(a):
                continue
            b = self._plus_anchor_box(a)
            on = a == near
            c.create_oval(b[0], b[1] + top, b[2], b[3] + top, outline=pal["accent"] if on else pal["muted"], width=2,
                          dash=() if on else (4, 3), fill="", tags=("pmark",))

    def _plus_drag_end(self, x, y, cancel=False):
        d = self._pd
        if d is None:
            return False
        self._pd = None
        self._plus_dragged_at = time.time()
        self.canvas.delete("pmark")
        try:
            self.canvas.configure(cursor="")
        except tk.TclError:
            pass
        self._plus_glide = None
        if d["moved"] and not cancel and d["near"]:
            setter = getattr(self.host, "set_plus_anchor", None)
            if setter is not None:
                setter(d["near"])
        self.redraw(animate=True)
        return True

    # ---- widgets drawn on the canvas ----
    def _draw_widget(self, i, entry, x, y, w, h, tg, has_bg):
        c = self.canvas
        pal = self.host.pal
        photo = self._card_image(("w", pal["surface"], has_bg), pal["surface"], 232 if has_bg else 255, w, h)
        if photo is not None:
            card = c.create_image(x, y, image=photo, anchor="nw", tags=tg)
        else:
            card = c.create_rectangle(x, y, x + w, y + h, fill=pal["surface"], outline=pal["border"], tags=tg)
        self._wmeta[i] = (entry, x, y, w, h)
        self._widget_fill(i)
        self._start_wtick()
        return card

    def _widget_fill(self, i):
        meta = self._wmeta.get(i)
        if meta is None:
            return
        entry, x, y, w, h = meta
        c, pal, S = self.canvas, self.host.pal, self._S
        data = self.host.widget_content(entry)
        ipath = data.get("image_path") or ""
        sig = repr((data["title"], data["big"], data["rows"], data["empty"], data["buttons"],
                    [(self.host.entry_key(e), a) for e, a in data["tools"]], pal["bg"], w, h, ipath,
                    data.get("files"), data.get("calendar")))
        if sig == self._wlast.get(i):
            return
        self._wlast[i] = sig
        c.delete(f"wc{i}")
        tg = (f"tile{i}", f"wc{i}")
        pad = S(12)
        inner = max(40, w - 2 * pad)
        regions = []
        f_title, f_big, f_row = fnt(9, "bold"), fnt(16, "bold"), fnt(10)
        lh_t, lh_b, lh_r = line_height(_font(f_title)), line_height(_font(f_big)), line_height(_font(f_row))
        cy = y + S(10)
        c.create_text(x + pad, cy, text=data["title"], anchor="nw", fill=pal["muted"], font=f_title, tags=tg)
        cy += lh_t + S(4)
        foot = 0
        if data["buttons"]:
            foot = S(34)
        if data["tools"]:
            foot = max(foot, S(52))
        limit = y + h - foot - S(6)
        art_photo, art_size = None, 0
        if ipath:                                              # a cover picture at the right (the song's album)
            art_size = max(S(30), min(S(64), int(limit - (y + S(10)))))
            art_photo = self._widget_art(ipath, art_size)
            if art_photo is not None:
                c.create_image(x + w - pad - art_size, y + S(10), image=art_photo, anchor="nw", tags=tg)
            else:
                art_size = 0
        inner_text = inner - (art_size + S(8) if art_size else 0)
        if data["big"]:
            text, _cut = fit_text(data["big"], _font(f_big), inner_text, 1)
            c.create_text(x + pad, cy, text=text, anchor="nw", fill=pal["fg"], font=f_big, tags=tg)
            cy += lh_b + S(2)
        cal = data.get("calendar")
        if cal:
            cy = self._widget_calendar(cal, tg, x, w, cy, limit, pad, regions)
        shown = 0
        for row in data["rows"]:
            if cy + lh_r > limit + S(4):
                break
            text, _cut = fit_text(row, _font(f_row), inner_text, 1)
            c.create_text(x + pad, cy, text=text, anchor="nw", fill=pal["fg"], font=f_row, tags=tg)
            cy += lh_r + S(3)
            shown += 1
        files = data.get("files")
        if files:
            for path, label, sub in files:
                if cy + lh_r > limit + S(4):
                    break
                sub_w = _font(f_title).measure(sub)
                text, _cut = fit_text(label, _font(f_row), max(40, inner_text - sub_w - S(8)), 1)
                c.create_text(x + pad, cy, text=text, anchor="nw", fill=pal["fg"], font=f_row, tags=tg)
                c.create_text(x + w - pad, cy + S(2), text=sub, anchor="ne", fill=pal["muted"], font=f_title, tags=tg)
                regions.append((x, cy - S(2), x + w, cy + lh_r + S(2), "file:" + path))
                cy += lh_r + S(5)
                shown += 1
        if not shown and not data["big"] and not data["tools"] and not cal and data["empty"]:
            text, _cut = fit_text(data["empty"], _font(f_row), inner, max(1, int((limit - cy) // lh_r)))
            c.create_text(x + pad, cy, text=text, anchor="nw", fill=pal["muted"], font=f_row, tags=tg)
        photos = [art_photo] if art_photo is not None else []
        if data["tools"]:
            size = S(34)
            gap = S(10)
            tx = x + pad
            ty = y + h - foot + S(2)
            for e, action in data["tools"]:
                if tx + size > x + w - pad:
                    break
                ph = self.host.tool_icon(e, size)
                if isinstance(ph, AnimatedIcon):
                    ph = ph.frames[0]
                if ph is not None:
                    photos.append(ph)
                    c.create_image(tx + size // 2, ty + size // 2, image=ph, tags=tg)
                regions.append((tx, ty, tx + size, ty + size, action))
                tx += size + gap
        if data["buttons"]:
            f_btn = fnt(10, "bold")
            bx = x + pad
            by0, by1 = y + h - S(32), y + h - S(8)
            for label, action in data["buttons"]:
                tw = _font(f_btn).measure(label)
                bw = max(S(34), tw + S(22))
                if bx + bw > x + w - pad:
                    break
                c.create_rectangle(bx, by0, bx + bw, by1, fill=pal["button"], outline=pal["border"], tags=tg)
                c.create_text(bx + bw / 2, (by0 + by1) / 2, text=label, fill=pal["fg"], font=f_btn, tags=tg)
                regions.append((bx, by0, bx + bw, by1, action))
                bx += bw + S(8)
        self._wregions[i] = regions
        self._wphotos = getattr(self, "_wphotos", {})
        self._wphotos[i] = photos

    def _widget_calendar(self, cal, tg, x, w, cy, limit, pad, regions):
        """A month: the weekday letters and the days, a dot under a day that has something. Returns the next free y."""
        c, pal, S = self.canvas, self.host.pal, self._S
        f_h, f_d = fnt(8, "bold"), fnt(9)
        lh = line_height(_font(f_d))
        weeks = cal["weeks"]
        room = max(S(40), limit - cy)
        step = max(lh + S(3), min(S(24), (room - lh - S(2)) // max(1, len(weeks))))
        colw = max(S(16), min(S(34), (w - 2 * pad) // 7))
        c.create_text(x + w - pad, cy - S(14), text=cal["title"], anchor="ne", fill=pal["fg"], font=fnt(9, "bold"), tags=tg)
        for k, name in enumerate(cal["weekdays"]):
            c.create_text(x + pad + k * colw + colw / 2, cy, text=name, anchor="n", fill=pal["muted"], font=f_h, tags=tg)
        cy += lh + S(2)
        for week in weeks:
            if cy + lh > limit + S(2):
                break
            for k, (day, marked, today) in enumerate(week):
                if not day:
                    continue
                cx = x + pad + k * colw + colw / 2
                if today:
                    c.create_oval(cx - lh * .7, cy - 1, cx + lh * .7, cy + lh + 1, fill=pal["accent"], outline="", tags=tg)
                c.create_text(cx, cy, text=str(day), anchor="n", fill="#ffffff" if today else pal["fg"], font=f_d, tags=tg)
                if marked:
                    c.create_oval(cx - 2, cy + lh + 1, cx + 2, cy + lh + 5, fill=pal["accent"] if not today else "#ffffff", outline="", tags=tg)
            cy += step
        regions.append((x, cy, x, cy, "noop"))
        return cy

    @staticmethod
    def _widget_art(path, size):
        """A cover picture file as a square PhotoImage (None when it cannot be read)."""
        try:
            from PIL import Image, ImageOps, ImageTk
            with Image.open(path) as im:
                im = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (size, size))
            return ImageTk.PhotoImage(im)
        except Exception:                                      # noqa: BLE001 - a broken picture: no picture
            return None

    def _start_wtick(self):
        if self._wjob is None:
            self._wjob = self.after(1000, self._wtick)

    def _wtick(self):
        self._wjob = None
        if not self._wmeta:
            return
        try:
            if self._adrag is None or not self._adrag.get("moved"):
                for i in list(self._wmeta):
                    self._widget_fill(i)
        except tk.TclError:
            return
        self._wjob = self.after(1000, self._wtick)

    def _widget_click(self, i, event):
        meta = self._wmeta.get(i)
        if meta is None:
            return
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        for x1, y1, x2, y2, action in self._wregions.get(i, []):
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                if action == "noop":
                    return
                if action.startswith("file:"):                   # pressed on a download: a click opens it, a drag takes it along
                    self._fdrag = {"entry": meta[0], "action": action, "x": event.x, "y": event.y, "i": i}
                    return
                self.host.widget_act(meta[0], action)
                self._wlast.pop(i, None)
                try:
                    self._widget_fill(i)
                except tk.TclError:
                    pass
                return
        self.host.widget_open(meta[0])

    # ---- Android view: Shift + drag a tile to an empty cell, onto another tile (folder) or to swap ----
    def _a_start(self, i, event):
        c = self.canvas
        entry = self.tools[i]
        self._lift_drop_all()
        self._adrag = {"i": i, "key": self.host.entry_key(entry), "kind": self._kind(entry), "moved": False,
                       "x0": c.canvasx(event.x), "y0": c.canvasy(event.y), "dx": 0.0, "dy": 0.0, "wx": event.x,
                       "wy": event.y, "target": None, "job": None}
        return "break"

    def _a_motion(self, event):
        d = self._adrag
        d["wx"], d["wy"] = event.x, event.y
        if not d["moved"]:
            if abs(event.x - (d["x0"] - self.canvas.canvasx(0))) < self.DRAG_PIXELS and \
               abs(event.y - (d["y0"] - self.canvas.canvasy(0))) < self.DRAG_PIXELS:
                return "break"
            d["moved"] = True
            self.tip.cancel()
            self._set_hover(None)
            self.canvas.configure(cursor="fleur")
            self._a_show_cells()
            self.canvas.tag_raise(f"tile{d['i']}")
            d["job"] = self.after(30, self._a_loop)
        self._a_follow(event.x, event.y)
        return "break"

    def _a_follow(self, wx, wy):
        d = self._adrag
        c = self.canvas
        cx, cy = c.canvasx(wx), c.canvasy(wy)
        ndx, ndy = cx - d["x0"], cy - d["y0"]
        c.move(f"tile{d['i']}", ndx - d["dx"], ndy - d["dy"])
        d["dx"], d["dy"] = ndx, ndy
        base = self._pos.get(d["key"])
        if base is not None:                                  # remember where the held tile is drawn: after the drop it
            self._disp[d["key"]] = (base[0] + ndx, base[1] + ndy)   # slides from HERE to its place, not from where it was lifted
        self._a_target(cx, cy)

    def _a_loop(self):
        d = self._adrag
        if d is None:
            return
        d["job"] = None
        c = self.canvas
        try:
            h = c.winfo_height()
            wy = d["wy"]
            speed = 0.0
            if wy < self.EDGE_SCROLL:
                speed = -(self.EDGE_SCROLL - wy) / self.EDGE_SCROLL * 18
            elif wy > h - self.EDGE_SCROLL:
                speed = (wy - (h - self.EDGE_SCROLL)) / self.EDGE_SCROLL * 18
            if speed and self.vsb.winfo_ismapped():
                region = [float(v) for v in str(c.cget("scrollregion")).split()]
                total = max(1.0, region[3] - region[1])
                c.yview_moveto(c.yview()[0] + speed / total)
                self._a_follow(d["wx"], d["wy"])
            d["job"] = self.after(30, self._a_loop)
        except tk.TclError:
            pass

    def _a_show_cells(self):
        """While a tile is carried, every empty cell shows a faint frame (like Android's home screen)."""
        if self._geom is None:
            return
        c = self.canvas
        x0, y0, cw, ch, cols, rows = self._geom
        pad = max(2, self._S(TILE_PAD))
        pal = self.host.pal
        c.delete("adrop_bg")
        for r in range(rows + 1):
            for col in range(cols):
                if (r, col) in self._occ:
                    continue
                x, y = x0 + col * cw + pad, y0 + r * ch + pad
                c.create_rectangle(x, y, x + cw - 2 * pad, y + ch - 2 * pad, outline=pal["border"], dash=(3, 4), tags="adrop_bg")

    def _a_target(self, cx, cy):
        """What would happen if the tile were dropped here: ('cell', row, col) / ('merge', key) / ('swap', key) / None."""
        d = self._adrag
        c = self.canvas
        c.delete("adrop")
        d["target"] = None
        if self._geom is None:
            return
        x0, y0, cw, ch, cols, _rows = self._geom
        cell = menulayout.cell_at(cx, cy, x0, y0, cw, ch, cols)
        if cell is None:
            return
        key = d["key"]
        w, h = self._sizes.get(key, (1, 1))
        other = self._occ.get(cell)
        pad = max(2, self._S(TILE_PAD))
        acc = self.host.pal.get("accent", "#4f8cff")
        if other is None or other == key:
            row, col = cell
            if other == key:                      # over its own spot: keep the grab point inside the tile
                row, col = self._resolved.get(key, cell)
            if not menulayout.fits_at(self._occ, row, col, w, h, cols, ignore=key):
                return
            d["target"] = ("cell", row, col)
            c.create_rectangle(x0 + col * cw + pad, y0 + row * ch + pad, x0 + (col + w) * cw - pad, y0 + (row + h) * ch - pad,
                               outline=acc, width=3, tags="adrop")
            return
        j = self._index_of.get(other)
        if j is None:
            return
        rect = self._rects[j]
        kd, ko = d["kind"], self._kind(self.tools[j])
        z = menulayout.zone(cx, cy, *rect)
        if kd == "tool" and ko in ("tool", "folder") and z == "center":
            d["target"] = ("merge", other)
            c.create_rectangle(rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4, outline=acc, width=4, tags="adrop")
        elif self._sizes.get(other, (1, 1)) == (w, h):
            d["target"] = ("swap", other)
            c.create_rectangle(rect[0] - 2, rect[1] - 2, rect[2] + 2, rect[3] + 2, outline=acc, width=2, dash=(5, 3), tags="adrop")
        c.tag_raise(f"tile{d['i']}")

    def _a_end(self):
        d = self._adrag
        self._adrag = None
        if d is not None and d.get("job") is not None:
            try:
                self.after_cancel(d["job"])
            except tk.TclError:
                pass
        try:
            self.canvas.delete("adrop")
            self.canvas.delete("adrop_bg")
            self.canvas.configure(cursor="")
        except tk.TclError:
            pass
        return d

    def _a_release(self, event):
        d = self._a_end()
        if d is None or not d["moved"]:
            return "break"
        if d["target"] is None:
            self.redraw(animate=True)                        # nothing fits here: back where it was
            return "break"
        self.host.android_drop(d["key"], d["target"])
        return "break"

    # ---- the floating search box ----
    def _build_search(self):
        c = self.canvas
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(c, textvariable=self.search_var, relief="flat", bd=0, highlightthickness=0,
                                     font=fnt(11))
        self._mute = False
        self._s_shadow = c.create_polygon(0, 0, 0, 0, 0, 0, smooth=True, fill="#000000", stipple="gray25", outline="",
                                          tags="search")
        self._s_border = c.create_polygon(0, 0, 0, 0, 0, 0, smooth=True, fill="#888888", outline="", tags="search")
        self._s_fill = c.create_polygon(0, 0, 0, 0, 0, 0, smooth=True, fill="#ffffff", outline="", tags="search")
        self._s_lens = c.create_oval(0, 0, 0, 0, outline="#888888", width=2, tags="search")
        self._s_handle = c.create_line(0, 0, 0, 0, fill="#888888", width=2, capstyle="round", tags="search")
        self._s_clear = c.create_text(0, 0, text="\u2715", fill="#888888", font=fnt(11), state="hidden", tags="search")
        self._s_win = c.create_window(0, 0, window=self.search_entry, anchor="w", tags="search")
        c.tag_bind(self._s_clear, "<Button-1>", lambda e: self.clear_search(focus=True))
        c.tag_bind(self._s_clear, "<Enter>", lambda e: c.configure(cursor="hand2"))
        c.tag_bind(self._s_clear, "<Leave>", lambda e: c.configure(cursor=""))
        for it in (self._s_border, self._s_fill, self._s_lens, self._s_handle):
            c.tag_bind(it, "<Button-1>", self._sb_click)             # the glass opens, the bar takes the focus
        e = self.search_entry
        e.bind("<Shift-ButtonPress-1>", self._sb_entry_press)          # Shift+drag moves the bar from the text too
        e.bind("<Control-ButtonPress-1>", self._sb_entry_press)
        e.bind("<B1-Motion>", self._sb_entry_motion, add="+")
        e.bind("<ButtonRelease-1>", self._sb_entry_release, add="+")
        self._sv_trace = self.search_var.trace_add("write", self._search_typed)
        e.bind("<FocusIn>", self._search_focus_in)
        e.bind("<FocusOut>", self._search_focus_out)
        e.bind("<Return>", lambda ev: (self.host.open_first_match(), "break")[1])
        e.bind("<Escape>", lambda ev: (self.clear_search(), self.canvas.focus_set(), "break")[2])
        e.bind("<Down>", lambda ev: (self.canvas.focus_set(), "break")[1])
        self._ph_show()

    # ---- where the search bar sits: its look, its anchors, and how it glides there ----
    def _sb_visible(self):
        return bool(getattr(self.host, "search_visible", True))

    def _sb_anchor(self):
        """The anchor in use: always top-middle in the list view, else the one the person picked (bottom-middle)."""
        if self.listing:
            return "t"
        a = getattr(self.host, "search_anchor", "b")
        return a if a in SEARCH_ANCHORS else "b"

    def _sb_is_side(self, anchor=None):
        return (anchor or self._sb_anchor()) in SEARCH_SIDES

    def _taskbar_lift(self, height=None):
        """Pixels of the menu's bottom the taskbar covers right now (the host knows; 0 when it does not say)."""
        ask = getattr(self.host, "bottom_inset", None)
        if ask is None:
            return 0
        try:
            lift = int(ask())
        except Exception:                                    # noqa: BLE001
            return 0
        height = self.canvas.winfo_height() if height is None else height
        return max(0, min(lift, int(height * 0.5)))

    def _sb_dims(self):
        """(view width, view height, bar height, normal bar width, width of the bar when opened at a side)."""
        c = self.canvas
        width, height = c.winfo_width(), c.winfo_height()
        height -= self._taskbar_lift(height)                 # the taskbar covers the bottom: the search bar and + stay above it
        ts = max(1.0, getattr(self.host, "text_scale", 1.0))
        H = round(40 * min(ts, 1.5))
        W = round(max(220, min(460 * min(ts, 1.3), width - 36)))
        W = min(W, width - 16)
        WE = round(max(H + 130, min(290 * min(ts, 1.3), width / 2 - 24)))
        return width, height, H, W, WE

    def _sb_target(self, anchor=None, opened=None):
        """Where the bar belongs (view coordinates, not scrolled): (x0, y0, x1, y1)."""
        width, height, H, W, WE = self._sb_dims()
        anchor = anchor or self._sb_anchor()
        m = SEARCH_MARGIN
        if anchor in SEARCH_SIDES:
            opened = self._sb["open"] if opened is None else opened
            w = WE if opened else H
            y0 = (height - H) / 2
            x0 = m if anchor == "l" else width - m - w
            return (x0, y0, x0 + w, y0 + H)
        y0 = 12 if anchor.startswith("t") else height - H - 16
        if anchor in ("t", "b"):
            x0 = (width - W) / 2
        elif anchor.endswith("l"):
            x0 = m
        else:
            x0 = width - m - W
        return (x0, y0, x0 + W, y0 + H)

    def _sb_rooms(self):
        """The strip the tools must keep free: (left, top, right, bottom)."""
        if not self._sb_visible():
            return 0, 0, 0, 0
        anchor = self._sb_anchor()
        _w, _h, H, _W, WE = self._sb_dims()
        if anchor in SEARCH_SIDES:
            room = (WE if self._sb["open"] else H) + SEARCH_MARGIN + 14
            return (room, 0, 0, 0) if anchor == "l" else (0, 0, room, 0)
        room = max(SEARCH_ROOM, H + 26)
        return (0, room, 0, 0) if anchor.startswith("t") else (0, 0, 0, room + self._taskbar_lift())

    def _place_search(self, pal=None, animate=False):
        """Put the search bar where it belongs. With animate=True it glides / grows / shrinks there."""
        c = self.canvas
        pal = pal or self.host.pal
        width, height = c.winfo_width(), c.winfo_height()
        if width < 40 or height < 40:
            return
        sb = self._sb
        if not self._sb_visible():
            c.itemconfigure("search", state="hidden")
            self._search_box = None
            sb["cur"] = None
            self._sb_stop_anim()
            if self._rb_items:
                self._rb_clear()
            return
        for it in (self._s_shadow, self._s_border, self._s_fill, self._s_lens, self._s_handle):
            c.itemconfigure(it, state="normal")
        self._sb_style(pal)
        if sb["drag"] is not None:                           # being carried: the drag loop draws it
            c.tag_raise("search")
            return
        target = self._sb_target()
        cur = sb["cur"]
        if cur is None:
            sb["cur"] = target
        elif animate and max(abs(a - b) for a, b in zip(cur, target)) > 0.5:
            self._sb_start_anim(target)
        elif sb["anim"] is not None:
            sb["anim"]["to"] = target
        else:
            sb["cur"] = target
        self._sb_draw()
        c.tag_raise("search")

    def _sb_style(self, pal):
        c = self.canvas
        c.itemconfigure(self._s_shadow, fill="#000000")
        c.itemconfigure(self._s_border, fill=pal["border"])
        c.itemconfigure(self._s_fill, fill=pal["surface"])
        c.itemconfigure(self._s_lens, outline=pal["muted"])
        c.itemconfigure(self._s_handle, fill=pal["muted"])
        c.itemconfigure(self._s_clear, fill=pal["muted"])
        try:
            self.search_entry.configure(bg=pal["surface"], insertbackground=pal["fg"], selectbackground=pal["select"],
                                        selectforeground=pal["fg"], disabledbackground=pal["surface"], font=fnt(11),
                                        fg=pal["muted"] if self._search_ph else pal["fg"])
            self.search_entry.after_idle(self._flatten_entry)      # the theme pass may add a border: take it off
        except tk.TclError:
            pass

    def _sb_pill(self, item, a, b, c2, d, rr):
        rr = max(0.5, min(rr, (d - b) / 2, (c2 - a) / 2))
        self.canvas.coords(item, a + rr, b, c2 - rr, b, c2, b, c2, b + rr, c2, d - rr, c2, d, c2 - rr, d, a + rr, d,
                           a, d, a, d - rr, a, b + rr, a, b)

    def _sb_draw(self):
        """Draw the bar in sb["cur"] (a box in view coordinates). Wide: a pill with the text field. Narrow (a side
        anchor): a round button with just the magnifying glass."""
        sb = self._sb
        box = sb["cur"]
        if box is None:
            return
        c = self.canvas
        top = c.canvasy(0)
        x0, y0, x1, y1 = box[0], box[1] + top, box[2], box[3] + top
        W, H = x1 - x0, y1 - y0
        r = H / 2
        ts = max(1.0, getattr(self.host, "text_scale", 1.0))
        self._search_box = (x0, y0, x1, y1)
        self._sb_pill(self._s_shadow, x0 + 1, y0 + 4, x1 + 1, y1 + 4, r)
        self._sb_pill(self._s_border, x0 - 1, y0 - 1, x1 + 1, y1 + 1, r + 1)
        self._sb_pill(self._s_fill, x0, y0, x1, y1, r)
        cy = (y0 + y1) / 2
        ls = 6.5 * min(ts, 1.4)
        o = min(1.0, max(0.0, (W - H) / (H * 0.6)))              # 0 = round button ... 1 = full bar
        lx = x0 + (H / 2 - 0.225 * ls) * (1 - o) + 18 * o
        c.coords(self._s_lens, lx - ls, cy - ls - 1, lx + ls, cy + ls - 1)
        c.coords(self._s_handle, lx + ls * 0.72, cy + ls * 0.72 - 1, lx + ls * 1.45, cy + ls * 1.45 - 1)
        wide = W > H + 100
        c.coords(self._s_clear, x1 - 20, cy)
        c.itemconfigure(self._s_clear, state="normal" if wide and self.search_var.get() and not self._search_ph
                        else "hidden")
        c.coords(self._s_win, x0 + 40, cy)
        c.itemconfigure(self._s_win, state="normal" if wide else "hidden", width=max(40, W - 80), height=max(18, H - 14))
        if self._rb_items:                                        # the rainbow ring follows the bar
            self._rb_paint(self._rb_reach, time.monotonic())
        if sb["want_focus"] and wide:
            self._sb_do_focus()

    def _sb_do_focus(self):
        sb = self._sb
        sb["want_focus"] = False
        e = self.search_entry
        self._ph_hide()
        e.focus_set()
        if sb["pending"]:
            e.insert("end", sb["pending"])
            sb["pending"] = ""
        e.icursor("end")

    # ---- gliding / growing / shrinking ----
    def _sb_start_anim(self, to):
        sb = self._sb
        sb["anim"] = {"t0": time.perf_counter(), "from": tuple(sb["cur"]), "to": tuple(to), "dur": SB_ANIM_S}
        if sb["job"] is None:
            self._sb_step()

    def _sb_stop_anim(self):
        sb = self._sb
        sb["anim"] = None
        if sb["job"] is not None:
            try:
                self.after_cancel(sb["job"])
            except tk.TclError:
                pass
            sb["job"] = None

    def _sb_step(self):
        sb = self._sb
        sb["job"] = None
        a = sb["anim"]
        if a is None:
            return
        t = (time.perf_counter() - a["t0"]) / a["dur"]
        done = t >= 1.0
        k = 1.0 if done else rainbow.ease(t)
        sb["cur"] = tuple(f + (g - f) * k for f, g in zip(a["from"], a["to"]))
        if done:
            sb["anim"] = None
        try:
            self._sb_draw()
            self.canvas.tag_raise("search")
        except tk.TclError:
            return
        if not done:
            sb["job"] = self.after(15, self._sb_step)

    # ---- opening / closing the bar that has shrunk to a magnifying glass ----
    def _sb_open(self, char=""):
        """Side anchor: the magnifying glass grows into the text field (and the tools make room)."""
        sb = self._sb
        sb["want_focus"], sb["pending"] = True, char
        if self._sb_is_side() and not sb["open"]:
            sb["open"] = True
            self.redraw(animate=True)
        else:
            self._sb_draw()

    def _sb_close_check(self):
        """The text field lost the focus: a side bar with nothing typed in it shrinks back to the glass."""
        sb = self._sb
        sb["close_job"] = None
        try:
            if not (self._sb_is_side() and sb["open"]) or sb["drag"] is not None:
                return
            if sb["want_focus"] or self.canvas.focus_get() is self.search_entry or self.search_text():
                return
            sb["open"] = False
            self.redraw(animate=True)
        except tk.TclError:
            pass

    def _sb_close_soon(self):
        sb = self._sb
        if sb["close_job"] is None and sb["open"]:
            try:
                sb["close_job"] = self.after(90, self._sb_close_check)
            except tk.TclError:
                pass

    def _sb_hit(self, x, y, margin=3):
        """Is the point (view coordinates) on the search bar?"""
        box = self._sb["cur"]
        if box is None or not self._sb_visible():
            return False
        return box[0] - margin <= x <= box[2] + margin and box[1] - margin <= y <= box[3] + margin

    def _sb_click(self, event):
        if self.secret.busy():
            return
        if event.state & 0x5:                      # Shift or Ctrl: that is for moving it
            return
        if self._sb_is_side() and not self._sb["open"]:
            self._sb_open()
        else:
            self._sb["want_focus"] = True
            self._sb_draw()
            if not self._sb["want_focus"]:
                return
            self._sb["want_focus"] = False
            self.search_entry.focus_set()

    # ---- Shift + drag: carry the bar to one of the anchors (grid view only) ----
    def _sb_marker_box(self, a):
        """The outline shown for an anchor while carrying: a shorter capsule on the top / bottom edge, so the three
        of them never run into each other in a narrow window."""
        x0, y0, x1, y1 = self._sb_target(a, False)
        if a in SEARCH_SIDES:
            return x0, y0, x1, y1
        width = self._sb_dims()[0]
        mw = min(x1 - x0, max(60.0, (width - 2 * SEARCH_MARGIN) / 3 - 10))
        if a in ("t", "b"):
            cx = (x0 + x1) / 2
            return cx - mw / 2, y0, cx + mw / 2, y1
        return (x0, y0, x0 + mw, y1) if a.endswith("l") else (x1 - mw, y0, x1, y1)

    def _sb_blocked(self, a):
        """True when the search bar at anchor `a` would land on the + button (once that is freed and parked somewhere)."""
        if self._plus_anchor() is None or not self._plus_wanted():
            return False
        pbox = self._plus_anchor_box(self._plus_anchor())
        x0, y0, x1, y1 = self._sb_target(a, True if a in SEARCH_SIDES else None)
        return self._plus_clash(pbox, (x0, y0, x1, y1))

    def _sb_nearest(self, x, y):
        best, best_d = None, None
        free = [a for a in SEARCH_ANCHORS if not self._sb_blocked(a)] or list(SEARCH_ANCHORS)
        for a in free:
            bx = self._sb_marker_box(a)
            d = (x - (bx[0] + bx[2]) / 2) ** 2 + (y - (bx[1] + bx[3]) / 2) ** 2
            if best_d is None or d < best_d:
                best, best_d = a, d
        return best

    def _sb_drag_start(self, x, y, ctrl=False):
        sb = self._sb
        if self.listing or not self._sb_visible() or sb["cur"] is None or sb["drag"] is not None:
            return "break"
        self._drag_cancel_state()
        self._sb_stop_anim()
        x0, y0, x1, y1 = sb["cur"]
        sb["drag"] = {"x0": x, "y0": y, "px": x, "py": y, "gx": x - (x0 + x1) / 2, "gy": y - (y0 + y1) / 2,
                      "w": x1 - x0, "w0": max(1.0, x1 - x0), "moved": False, "near": self._sb_anchor(),
                      "last": time.perf_counter(), "orig": self._sb_anchor(), "ctrl": ctrl}
        return "break"

    def _sb_drag_move(self, x, y):
        d = self._sb["drag"]
        if d is None:
            return None
        d["px"], d["py"] = x, y
        if not d["moved"]:
            if abs(x - d["x0"]) < self.DRAG_PIXELS and abs(y - d["y0"]) < self.DRAG_PIXELS:
                return "break"
            d["moved"] = True
            d["last"] = time.perf_counter()
            self.tip.cancel()
            self._set_hover(None)
            self.canvas.configure(cursor="fleur")
            self._sb["mk_goal"] = 1.0
            self._sb_markers_make()
            self._sb_loop_start()
        return "break"

    def _sb_drag_end(self, x=None, y=None, cancel=False):
        sb = self._sb
        d = sb["drag"]
        if d is None:
            return None
        if x is not None:
            d["px"], d["py"] = x, y
        sb["drag"] = None
        try:
            self.canvas.configure(cursor="")
        except tk.TclError:
            pass
        if not d["moved"]:
            return "break"
        anchor = d["orig"] if cancel else (self._sb_nearest(d["px"], d["py"]) or d["orig"])
        sb["mk_goal"] = 0.0
        sb["open"] = False
        sb["want_focus"] = False
        self._sb_loop_start()
        setter = getattr(self.host, "set_search_anchor", None)
        if setter is not None:
            setter(anchor)
        self.redraw(animate=True)                  # the bar glides in, the tools glide out of its way
        if d["ctrl"] and not cancel:
            self.secret.bar_moved(d.get("orig"))
        return "break"

    def sb_drag_cancel(self):
        if self._pd is not None:
            return self._plus_drag_end(0, 0, cancel=True)
        d = self._sb["drag"]
        if d is None:
            return False
        self._sb_drag_end(cancel=True)
        return True

    def _sb_entry_press(self, ev):
        c = self.canvas
        if self.secret.busy():
            return "break"
        self._sb_drag_start(ev.x_root - c.winfo_rootx(), ev.y_root - c.winfo_rooty(), bool(ev.state & 0x4))
        return "break"

    def _sb_entry_motion(self, ev):
        if self._sb["drag"] is None:
            return None
        c = self.canvas
        return self._sb_drag_move(ev.x_root - c.winfo_rootx(), ev.y_root - c.winfo_rooty())

    def _sb_entry_release(self, ev):
        if self._sb["drag"] is None:
            return None
        c = self.canvas
        return self._sb_drag_end(ev.x_root - c.winfo_rootx(), ev.y_root - c.winfo_rooty())

    def _sb_markers_make(self):
        c = self.canvas
        for a in SEARCH_ANCHORS:
            if not c.find_withtag(f"sbm_{a}"):
                c.create_polygon(0, 0, 0, 0, 0, 0, smooth=True, fill="", outline="#888888", width=2, dash=(5, 4),
                                 tags=("sbmark", f"sbm_{a}"))
        c.tag_lower("sbmark", self._s_shadow)

    def _sb_markers_paint(self):
        c = self.canvas
        sb = self._sb
        pal = self.host.pal
        top = c.canvasy(0)
        near = sb["drag"]["near"] if sb["drag"] else None
        k = sb["mk"]
        self._sb_markers_make()
        for a in SEARCH_ANCHORS:
            x0, y0, x1, y1 = self._sb_marker_box(a)
            item = c.find_withtag(f"sbm_{a}")[0]
            if self._sb_blocked(a):                              # the + button is there: not a place for the bar
                c.itemconfigure(item, state="hidden")
                continue
            c.itemconfigure(item, state="normal")
            self._sb_pill(item, x0, y0 + top, x1, y1 + top, (y1 - y0) / 2)
            if a == near:
                c.itemconfigure(item, outline=mix(pal["bg"], pal["accent"], k), fill=pal["accent"] if k > 0.3 else "",
                                stipple="gray25", dash=())
            else:
                c.itemconfigure(item, outline=mix(pal["bg"], pal["muted"], 0.8 * k), fill="", dash=(5, 4))
        c.tag_lower("sbmark", self._s_shadow)

    def _sb_loop_start(self):
        if self._sb["loop"] is None:
            self._sb_loop()

    def _sb_loop(self):
        """~60 times a second while the bar is carried (or its anchor markers fade in / out)."""
        sb = self._sb
        sb["loop"] = None
        d = sb["drag"]
        now = time.perf_counter()
        try:
            if d is not None and d["moved"]:
                dt = max(0.001, now - d["last"])
                d["last"] = now
                width, height, H, W, WE = self._sb_dims()
                d["near"] = self._sb_nearest(d["px"], d["py"])
                goal_w = H if d["near"] in SEARCH_SIDES else W
                d["w"] += (goal_w - d["w"]) * (1 - math.exp(-dt / 0.07))
                w = d["w"]
                cx = d["px"] - d["gx"] * w / d["w0"]
                cy = d["py"] - d["gy"]
                cx = min(max(cx, w / 2 + 4), width - w / 2 - 4)
                cy = min(max(cy, H / 2 + 4), height - H / 2 - 4)
                sb["cur"] = (cx - w / 2, cy - H / 2, cx + w / 2, cy + H / 2)
                self._sb_draw()
                self.canvas.tag_raise("search")
            step = 0.08                                         # the anchor markers fade in / out in about 0.2 s
            if sb["mk"] < sb["mk_goal"]:
                sb["mk"] = min(sb["mk_goal"], sb["mk"] + step)
            elif sb["mk"] > sb["mk_goal"]:
                sb["mk"] = max(sb["mk_goal"], sb["mk"] - step)
            if sb["mk"] > 0 or sb["mk_goal"] > 0:
                self._sb_markers_paint()
            if sb["mk"] <= 0 and sb["mk_goal"] <= 0:
                self.canvas.delete("sbmark")
            if d is not None or sb["mk"] != sb["mk_goal"]:
                sb["loop"] = self.after(16, self._sb_loop)
        except tk.TclError:
            pass

    def _sb_menu(self, event):
        """Right-click on the search bar: hide it, or (grid view) send it to another anchor."""
        pal = self.host.pal
        m = tk.Menu(self, tearoff=0, bg=pal["surface"], fg=pal["fg"], activebackground=pal["accent"],
                    activeforeground="#ffffff", bd=0)
        m.add_command(label="Hide the search bar", command=lambda: self.host.toggle_search())
        if not self.listing:
            sub = tk.Menu(m, tearoff=0, bg=pal["surface"], fg=pal["fg"], activebackground=pal["accent"],
                          activeforeground="#ffffff", bd=0)
            for a, label in (("tl", "Top left"), ("t", "Top"), ("tr", "Top right"), ("l", "Left side (icon)"),
                             ("r", "Right side (icon)"), ("bl", "Bottom left"), ("b", "Bottom"), ("br", "Bottom right")):
                if not self._sb_blocked(a):
                    sub.add_command(label=label, command=lambda a=a: self.move_search_to(a))
            m.add_cascade(label="Move to", menu=sub)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()
        return "break"

    def move_search_to(self, anchor):
        """Send the bar to an anchor with a glide (also what Shift+drag ends in)."""
        if anchor not in SEARCH_ANCHORS or self.listing or self._sb_blocked(anchor):
            return
        sb = self._sb
        sb["open"] = False
        setter = getattr(self.host, "set_search_anchor", None)
        if setter is not None:
            setter(anchor)
        self.redraw(animate=True)

    def _flatten_entry(self):
        try:
            self.search_entry.configure(highlightthickness=0, bd=0, relief="flat")
        except tk.TclError:
            pass

    def _ph_show(self):
        """Grey hint text while the box is empty and not being used."""
        if self.search_var.get() == "" and not self._search_ph:
            self._mute = True
            self.search_var.set(SEARCH_HINT)
            self._mute = False
            self._search_ph = True
            self.search_entry.configure(fg=self.host.pal["muted"])
            self.canvas.itemconfigure(self._s_clear, state="hidden")

    def _ph_hide(self):
        if self._search_ph:
            self._mute = True
            self.search_var.set("")
            self._mute = False
            self._search_ph = False
            self.search_entry.configure(fg=self.host.pal["fg"])

    def _search_focus_in(self, _e=None):
        self._ph_hide()

    def _search_focus_out(self, _e=None):
        if self.search_var.get() == "":
            self._ph_show()
        self._sb_close_soon()

    def search_text(self):
        return "" if self._search_ph else self.search_var.get().strip()

    def _search_typed(self, *_a):
        if self._mute:
            return
        self.canvas.itemconfigure(self._s_clear, state="normal" if self.search_var.get() else "hidden")
        if self._search_job is not None:
            try:
                self.after_cancel(self._search_job)
            except tk.TclError:
                pass
        self._search_job = self.after(45, self._search_apply)

    def _search_apply(self):
        self._search_job = None
        self.host.set_query(self.search_text())

    def focus_search(self, first_char=""):
        """Put the cursor in the search box (optionally with the first letter the person just typed)."""
        if not self._sb_visible():
            return
        if self._sb_is_side() and not self._sb["open"]:
            self._sb_open(first_char)                  # the glass grows into the text field first
            return
        e = self.search_entry
        self._ph_hide()
        e.focus_set()
        if first_char:
            e.insert("end", first_char)
        e.icursor("end")

    def clear_search(self, focus=False):
        self._ph_hide()
        self._mute = True
        self.search_var.set("")
        self._mute = False
        self.canvas.itemconfigure(self._s_clear, state="hidden")
        if self._search_job is not None:
            try:
                self.after_cancel(self._search_job)
            except tk.TclError:
                pass
            self._search_job = None
        self.host.set_query("")
        if focus:
            self.search_entry.focus_set()
        else:
            self._ph_show()
            self._sb_close_soon()

    # ---- gliding tiles ----
    def _stop_anim(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except tk.TclError:
                pass
            self._anim_job = None
        self._anim = None

    def _start_anim(self, prev):
        """Tiles that were somewhere else glide to where they belong; new tiles pop in as the others make room."""
        c = self.canvas
        moves, appear = [], []
        for i, entry in enumerate(self.tools):
            key = self.host.entry_key(entry)
            new = self._pos.get(key)
            if new is None:
                continue
            if key in prev:
                dx, dy = prev[key][0] - new[0], prev[key][1] - new[1]
                if abs(dx) >= 1 or abs(dy) >= 1:
                    moves.append([f"tile{i}", key, dx, dy, dx, dy])      # tag, key, start offset, offset still to go
            else:
                appear.append(f"tile{i}")
        if not moves and not appear:
            return
        for tag, _k, dx, dy, _a, _b in moves:
            c.move(tag, dx, dy)                                       # start at the old place ...
        for tag in appear:
            c.itemconfigure(tag, state="hidden")                      # ... new tiles wait a moment
        self._anim = {"moves": moves, "appear": appear, "t0": time.perf_counter(), "shown": False}
        self._set_hover(None)
        self._anim_step()

    def _anim_step(self):
        self._anim_job = None
        a = self._anim
        if a is None:
            return
        c = self.canvas
        t = (time.perf_counter() - a["t0"]) / (ANIM_MS / 1000.0)
        done = t >= 1.0
        k = 1.0 if done else 1 - (1 - t) ** 3                         # eases out: fast start, soft landing
        try:
            for m in a["moves"]:
                tag, key, sx, sy, rx, ry = m
                nx, ny = sx * (1 - k), sy * (1 - k)
                if nx != rx or ny != ry:
                    c.move(tag, nx - rx, ny - ry)
                    m[4], m[5] = nx, ny
                fx, fy = self._pos[key]
                self._disp[key] = (fx + nx, fy + ny)
            if not a["shown"] and t >= 0.45:
                a["shown"] = True
                for tag in a["appear"]:
                    c.itemconfigure(tag, state="normal")
            if done:
                for tag in a["appear"]:
                    c.itemconfigure(tag, state="normal")
                self._disp = dict(self._pos)
                self._anim = None
                self._hover = None
                return
        except tk.TclError:
            self._anim = None
            return
        self._anim_job = self.after(14, self._anim_step)

    # ---- finding the tile under the mouse ----
    def _tile_at(self, event):
        if self._anim is not None:           # tiles are still gliding: don't hover or click the wrong one
            return None
        if self._sb_hit(event.x, event.y) or self._plus_hit(event.x, event.y):   # these float over the tools: they get the pointer
            return None
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        for i, (x1, y1, x2, y2) in enumerate(self._rects):
            if x1 <= cx < x2 and y1 <= cy < y2:
                return i
        return None

    def tile_origin(self, key):
        """(x, y, width, height) on the screen of the tile with this key, or None (a folder window grows from it)."""
        for i, e in enumerate(self.tools):
            if self.host.entry_key(e) == key and i < len(self._rects):
                try:
                    return self._screen_rect(i)
                except tk.TclError:
                    return None
        return None

    def _screen_rect(self, i):
        x1, y1, x2, y2 = self._rects[i]
        c = self.canvas
        return (c.winfo_rootx() + int(x1 - c.canvasx(0)), c.winfo_rooty() + int(y1 - c.canvasy(0)),
                x2 - x1, y2 - y1)

    def _collapse(self):
        """Take the full-name overlay (see _expand) away again."""
        if self._expanded:
            try:
                self.canvas.delete("expanded")
            except tk.TclError:
                pass
            self._expanded = None

    def _expand(self, i):
        """Like Windows icons: while the pointer is on a tile whose name was shortened ("Steam Wishlist ..."), the whole
        name is shown, on a panel that may grow below the tile."""
        self._collapse()
        info = self._cut.get(i)
        if not info:
            return
        name, cx, top, width, x, tile_w = info
        c = self.canvas
        pal = self.host.pal
        font = fnt(10)
        full, _ = fit_text(name, _font(font), width, 12)
        n_lines = full.count("\n") + 1
        line_h = line_height(_font(font))
        bottom = top + n_lines * line_h + 4
        c.create_rectangle(x, top - 3, x + tile_w, bottom, fill=pal["button"], outline=pal["border"],
                           tags=("expanded",))
        c.create_text(cx, top, text=full, font=font, fill=pal["fg"], justify="center", anchor="n",
                      tags=("expanded",))
        self._expanded = True

    # ---- the hover lift: the tile under the pointer rises a few pixels and a soft shadow appears under it ----
    LIFT_PX = 4
    LIFT_TICK_MS = 15

    def _lift_reset(self):
        """Forget every lift without touching the canvas (it was just cleared, or a drag takes over)."""
        if self._lift_job is not None:
            try:
                self.after_cancel(self._lift_job)
            except tk.TclError:
                pass
            self._lift_job = None
        self._lift = {}

    def _shadow_image(self, w, h):
        key = (w, h)
        photo = self._shadows.get(key)
        if photo is None:
            from PIL import Image, ImageDraw, ImageFilter, ImageTk
            m = 10
            im = Image.new("RGBA", (w + 2 * m, h + 2 * m), (0, 0, 0, 0))
            ImageDraw.Draw(im).rounded_rectangle((m + 2, m + 4, m + w - 2, m + h), radius=14, fill=(0, 0, 0, 120))
            photo = ImageTk.PhotoImage(im.filter(ImageFilter.GaussianBlur(5)))
            if len(self._shadows) > 12:
                self._shadows.clear()
            self._shadows[key] = photo
        return photo

    def _disp_rect(self, i):
        """Where tile i is drawn right now (its place, or where it is gliding to)."""
        x1, y1, x2, y2 = self._rects[i]
        pos = self._disp.get(self.host.entry_key(self.tools[i]))
        if pos is not None:
            return pos[0], pos[1], pos[0] + (x2 - x1), pos[1] + (y2 - y1)
        return x1, y1, x2, y2

    def _lift_set(self, i, up):
        if i is None or i >= len(self._items):
            return
        c = self.canvas
        st = self._lift.get(i)
        if st is None:
            if not up:
                return
            st = {"dy": 0.0, "goal": 0.0, "shadow": None}
            try:
                x1, y1, x2, y2 = self._disp_rect(i)
                w, h = int(x2 - x1), int(y2 - y1)
                if w > 4 and h > 4:
                    st["shadow"] = c.create_image(x1 - 10, y1 - 10, image=self._shadow_image(w, h), anchor="nw")
                    c.tag_lower(st["shadow"], self._items[i][0])
            except Exception:                                  # noqa: BLE001 - a lift without a shadow is fine
                st["shadow"] = None
            self._lift[i] = st
        st["goal"] = -float(self.LIFT_PX) if up else 0.0
        if self._lift_job is None:
            self._lift_job = self.after(self.LIFT_TICK_MS, self._lift_tick)

    def _lift_tick(self):
        self._lift_job = None
        c = self.canvas
        try:
            for i in list(self._lift):
                st = self._lift[i]
                d = st["goal"] - st["dy"]
                step = d if abs(d) < 0.4 else d * 0.55
                if step:
                    c.move(f"tile{i}", 0, step)
                    st["dy"] += step
                if st["goal"] == 0.0 and st["dy"] == 0.0:       # back down: the shadow goes
                    if st["shadow"] is not None:
                        c.delete(st["shadow"])
                    del self._lift[i]
            if any(st["dy"] != st["goal"] for st in self._lift.values()):
                self._lift_job = self.after(self.LIFT_TICK_MS, self._lift_tick)
        except tk.TclError:
            self._lift = {}

    def _lift_drop_all(self):
        """Put every lifted tile back at once (a drag starts)."""
        c = self.canvas
        for i, st in list(self._lift.items()):
            try:
                if st["dy"]:
                    c.move(f"tile{i}", 0, -st["dy"])
                if st["shadow"] is not None:
                    c.delete(st["shadow"])
            except tk.TclError:
                pass
        self._lift_reset()

    def _set_hover(self, i):
        if i is not None and i < len(self.tools) and self._kind(self.tools[i]) == "widget":
            i = None                                   # a widget has its own buttons: no lift, no description
        if i == self._hover:
            return
        c = self.canvas
        self._collapse()
        self._lift_set(self._hover, False)
        if self._hover is not None and self._hover < len(self._items):
            card = self._items[self._hover][0]
            normal = self._pairs[self._hover][0] if self._hover < len(self._pairs) else self._card_normal
            if normal is not None:
                c.itemconfigure(card, image=normal)
            else:
                c.itemconfigure(card, state="hidden")
        self._hover = i
        self._dot_over = False
        self._star_over = False
        self.tip.cancel()
        if i is None:
            c.configure(cursor="")
            return
        c.configure(cursor="hand2")
        if self._drag is None:
            self._lift_set(i, True)
        hov = self._pairs[i][1] if i < len(self._pairs) else self._card_hover
        if hov is not None:
            c.itemconfigure(self._items[i][0], image=hov, state="normal")
        if i in self._cut and not self.listing:
            self._expand(i)
        self._schedule_tip(i)

    def _schedule_tip(self, i, over_dot=False, over_star=False):
        """The description card for tile i - or, with the pointer on its green dot, the 'running' note (on its blue star: what is new)."""
        entry = self.tools[i]
        if over_star:
            self.tip.schedule(self.host.title_for(entry), getattr(self.host, "new_tip", lambda e: "")(entry), self._screen_rect(i))
        elif over_dot:
            self.tip.schedule(RUNNING_TIP_TITLE, RUNNING_TIP_HINT, self._screen_rect(i))
        elif not self.listing or i in self._cut:    # the list already shows each description (unless it was cut)
            off = getattr(self.host, "is_disabled", lambda e: False)(entry)
            self.tip.schedule(self.host.title_for(entry),
                              "Switched off by the administrator." if off else entry.get("desc", ""),
                              self._screen_rect(i))

    def _over_star(self, i, event):
        box = self._star_rects.get(i)
        if box is None:
            return False
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        return box[0] - 3 <= cx <= box[2] + 3 and box[1] - 3 <= cy <= box[3] + 3

    def _over_dot(self, i, event):
        box = self._dot_rects.get(i)
        if box is None:
            return False
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        m = 4                                  # the dot is tiny: be a little generous
        return box[0] - m <= cx <= box[2] + m and box[1] - m <= cy <= box[3] + m

    # ---- mouse events ----
    def _on_motion(self, event):
        if self.secret.busy():                 # the menu is locked: no hover, no description
            return
        i = self._tile_at(event)
        if i is not None and i == self._hover and self.tip.visible:
            self.tip.follow(event.x_root, event.y_root)     # the description follows the mouse
        self._set_hover(i)
        over = i is not None and self._over_dot(i, event)
        if over != self._dot_over and i is not None:        # moved onto / off the green dot of this tile
            self._dot_over = over
            self.tip.cancel()
            self._schedule_tip(i, over_dot=over)
        star = i is not None and self._over_star(i, event)
        if star != self._star_over and i is not None:       # moved onto / off the blue "new" star of this tile
            self._star_over = star
            self.tip.cancel()
            self._schedule_tip(i, over_star=star)

    def _on_click(self, event):
        if self.secret.click(event):
            return
        if self._sb_hit(event.x, event.y) or self._plus_hit(event.x, event.y):
            return                                # on the search bar or the + button (they handle their own clicks)
        if self.canvas.focus_get() is self.search_entry:
            self.canvas.focus_set()
        self._sb["want_focus"], self._sb["pending"] = False, ""      # clicked away before the glass finished opening
        self._sb_close_soon()
        i = self._tile_at(event)
        if i is None:
            if self._anim is None and not getattr(self.host, "query", ""):
                ctrl = _ctrl_held(event)
                if not ctrl:
                    self.clear_selection()
                self._band.press(event, additive=ctrl, base=self.selected)         # a drag from here selects a box of tools
            else:
                self.clear_selection()
            return
        kind = self._kind(self.tools[i])
        if _ctrl_held(event):
            if kind == "tool":                        # folders and widgets can't be part of a selection
                key = self.host.entry_key(self.tools[i])
                self.selected.symmetric_difference_update({key})
                self.redraw()
            return
        self.clear_selection(redraw=False)
        self.tip.cancel()
        if kind == "widget":
            self._widget_click(i, event)
            return
        self.host.open_entry(self.tools[i])

    # ---- Shift + drag: put the tools where you want them, without the Reorder window ----
    DRAG_PIXELS = 5            # moving less than this is still a click
    EDGE_SCROLL = 30           # near the top / bottom edge the menu scrolls along
    DRAG_TICK_MS = 16          # the drag loop: tiles gliding, the wiggle, scrolling at the edges
    GLIDE_TAU = 0.065          # seconds: how quickly the other tiles slide into their new places
    WIGGLE_DEG = 4.5           # how far the picked icon tilts to either side
    WIGGLE_FRAMES = 12         # pictures per wiggle (one full swing to the left and right)
    WIGGLE_STEP_MS = 36        # time per wiggle picture
    STACK_OFFSET = 7           # Ctrl-selected tools carried along sit stacked behind the held one, this far apart

    def _drag_group(self, i):
        """The run of tiles around tile i that may be swapped with it: favorites stay above the others and
        switched-off tools stay at the end (that is the order they are shown in anyway)."""
        host = self.host
        kind = lambda e: (bool(getattr(host, "is_disabled", lambda x: False)(e)), not host.is_favorite(e))  # noqa: E731
        want = kind(self.tools[i])
        lo = hi = i
        while lo > 0 and kind(self.tools[lo - 1]) == want:
            lo -= 1
        while hi < len(self.tools) - 1 and kind(self.tools[hi + 1]) == want:
            hi += 1
        return lo, hi

    def _ctrl_press(self, event):
        """Ctrl + press: on the search bar it carries the bar, anywhere else it is the usual Ctrl+click."""
        if self._sb_hit(event.x, event.y) and not self.secret.busy():
            return self._sb_drag_start(event.x, event.y, True)
        return self._on_click(event)

    def _drag_start(self, event):
        if self.secret.busy():
            return "break"
        if self._plus_hit(event.x, event.y) and self._plus_drag_start(event.x, event.y):
            return "break"                                     # Shift+drag on the freed + button: carry it
        if self._sb_hit(event.x, event.y):
            return self._sb_drag_start(event.x, event.y)       # Shift+drag on the search bar: move the bar
        self._drag_cancel_state()
        if getattr(self.host, "query", ""):    # a search result list has its own order: nothing to arrange
            return "break"
        i = self._tile_at(event)
        if i is None:
            return "break"
        if self.android:
            return self._a_start(i, event)
        if any(self._kind(e) != "tool" for e in self.tools):       # folders in the list view: arranged in Android view
            return "break"
        self._lift_drop_all()
        lo, hi = self._drag_group(i)
        c = self.canvas
        moving = [i]
        if self.host.entry_key(self.tools[i]) in self.selected:
            # Ctrl+clicked tools come along (the ones of the same kind: favorites and the rest stay apart)
            moving = [k for k in range(lo, hi + 1) if self.host.entry_key(self.tools[k]) in self.selected]
        self._drag = {"i": i, "lo": lo, "hi": hi, "moving": moving,
                      "slot": None, "moved": False, "ox": 0.0, "oy": 0.0,
                      "x0": c.canvasx(event.x), "y0": c.canvasy(event.y), "wx": event.x, "wy": event.y,
                      "goal": {}, "last": time.perf_counter(), "wig": 0, "wig_due": 0.0, "frames": None}
        return "break"

    def _file_drag_motion(self, event):
        d = getattr(self, "_fdrag", None)
        if d is None:
            return False
        if abs(event.x - d["x"]) + abs(event.y - d["y"]) >= 8:
            self._fdrag = None
            fn = getattr(self.host, "drag_out", None)
            if fn is not None:
                fn([d["action"][5:]])
        return True

    def _file_drag_release(self, event):
        d = getattr(self, "_fdrag", None)
        if d is None:
            return False
        self._fdrag = None
        self.host.widget_act(d["entry"], d["action"])
        return True

    def _drag_motion(self, event):
        if self._file_drag_motion(event):
            return "break"
        if self._pd is not None:
            self._plus_drag_move(event.x, event.y)
            return "break"
        if self._sb["drag"] is not None:
            return self._sb_drag_move(event.x, event.y)
        if self._band.start is not None:
            if self._band.motion(event):
                return "break"
        if self._adrag is not None:
            return self._a_motion(event)
        d = self._drag
        if d is None:
            return
        d["wx"], d["wy"] = event.x, event.y
        if not d["moved"]:
            if abs(event.x - (d["x0"] - self.canvas.canvasx(0))) < self.DRAG_PIXELS and \
               abs(event.y - (d["y0"] - self.canvas.canvasy(0))) < self.DRAG_PIXELS:
                return
            d["moved"] = True
            self.tip.cancel()
            self._set_hover(None)
            self.canvas.configure(cursor="fleur")
            self._drag_stack()
            self._drag_prepare_wiggle()
            d["last"] = time.perf_counter()
            self._drag_loop()
        self._drag_update()
        return "break"

    def _drag_stack(self):
        """Several tools are being carried: the others pile up behind the held one (labels hidden so the pile
        stays tidy) and a small badge on the held tile says how many there are."""
        d = self._drag
        c = self.canvas
        i, followers = d["i"], [k for k in d["moving"] if k != d["i"]]
        for k in reversed(followers):
            c.tag_raise(f"tile{k}")
            try:
                c.itemconfigure(self._items[k][2], state="hidden")
            except (tk.TclError, IndexError):
                pass
        c.tag_raise(f"tile{i}")
        if followers:
            bbox = c.bbox(f"tile{i}")
            if bbox:
                r = max(9, self._S(11))
                cx, cy = bbox[2] - r, bbox[1] + r
                accent = self.host.pal.get("accent", "#4f8cff")
                c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=accent, outline="#ffffff", width=2,
                              tags=("dragbadge", f"tile{i}"))
                c.create_text(cx, cy, text=str(len(d["moving"])), fill="#ffffff", font=("Segoe UI", 9, "bold"),
                              tags=("dragbadge", f"tile{i}"))

    # -- where every tile should be while one is held --
    def _drag_goals(self):
        """Target corner of every tile of the held tile's group. The held tile is out of the flow: the others
        close up around its old place, and once the pointer is over another place a gap opens there."""
        d = self._drag
        i, lo, hi, slot = d["i"], d["lo"], d["hi"], d["slot"]
        moving = d["moving"]
        mset = set(moving)
        rest = [k for k in range(lo, hi + 1) if k not in mset]
        if slot is None:                                      # just picked up: the others fill the empty place(s)
            seq = rest
            at = {k: lo + n for n, k in enumerate(seq)}
        else:                                                 # a gap at `slot`, as wide as what is being carried
            seq = rest[:slot - lo] + [None] * len(moving) + rest[slot - lo:]
            at = {k: lo + n for n, k in enumerate(seq) if k is not None}
        goals = {}
        for k, place in at.items():
            r = self._rects[place]
            goals[self.host.entry_key(self.tools[k])] = (float(r[0]), float(r[1]))
        held = self._disp.get(self.host.entry_key(self.tools[i]))
        if held is not None:                                  # the carried ones gather behind the held one
            n = 0
            for k in moving:
                if k == i:
                    continue
                n += 1
                off = min(n, 3) * self.STACK_OFFSET
                goals[self.host.entry_key(self.tools[k])] = (held[0] + off, held[1] + off)
        return goals

    def _drag_update(self):
        d = self._drag
        c = self.canvas
        cx, cy = c.canvasx(d["wx"]), c.canvasy(d["wy"])
        dx, dy = cx - d["x0"], cy - d["y0"]
        c.move(f"tile{d['i']}", dx - d["ox"], dy - d["oy"])        # the held tile sticks to the pointer
        d["ox"], d["oy"] = dx, dy
        r0 = self._rects[d["i"]]
        self._disp[self.host.entry_key(self.tools[d["i"]])] = (r0[0] + dx, r0[1] + dy)
        best, best_dist = d["i"], None
        for j in range(d["lo"], d["hi"] + 1):                      # the place whose middle is nearest the pointer
            x1, y1, x2, y2 = self._rects[j]
            dist = (cx - (x1 + x2) / 2) ** 2 + (cy - (y1 + y2) / 2) ** 2
            if best_dist is None or dist < best_dist:
                best, best_dist = j, dist
        if d["slot"] is None and best == d["i"]:
            pass                                                   # still over its old place: the others stay closed up
        else:                                                      # the held tool lands on `best`; carried ones around it
            moving = d["moving"]
            d["slot"] = min(max(best - moving.index(d["i"]), d["lo"]), d["hi"] - len(moving) + 1)
        d["goal"] = self._drag_goals()

    def _drag_step(self, now):
        """Moves every other tile a little closer to its goal (an easing glide that can be re-aimed at any time)."""
        d = self._drag
        dt = max(0.001, now - d["last"])
        d["last"] = now
        k = 1.0 - math.exp(-dt / self.GLIDE_TAU)
        c = self.canvas
        for tag_i, tile in enumerate(self.tools):
            if tag_i == d["i"]:
                continue
            key = self.host.entry_key(tile)
            goal = d["goal"].get(key)
            if goal is None:
                continue
            cur = self._disp.get(key) or self._pos.get(key)
            if cur is None:
                continue
            nx, ny = cur[0] + (goal[0] - cur[0]) * k, cur[1] + (goal[1] - cur[1]) * k
            if abs(goal[0] - nx) < 0.6 and abs(goal[1] - ny) < 0.6:
                nx, ny = goal
            if nx != cur[0] or ny != cur[1]:
                c.move(f"tile{tag_i}", nx - cur[0], ny - cur[1])
                self._disp[key] = (nx, ny)

    # -- the wiggle of the held icon --
    def _drag_prepare_wiggle(self):
        d = self._drag
        i = d["i"]
        icon = self._items[i][1]
        d["icon"] = icon
        d["anim_entry"] = None
        for a in self._anims:                                      # an animated icon holds still while it wiggles
            if a[0] == icon:
                self._anims.remove(a)
                break
        if self.canvas.type(icon) == "text":
            d["frames"] = "text"
            return
        try:
            from PIL import Image, ImageTk
            px = (self._icon_px_list if self.listing else self._icon_px_grid)
            entry = self.tools[i]
            path = getattr(self.host, "custom", {}).get("icons", {}).get(self.host.entry_key(entry))
            base = render_icon_image(entry, path, px)
            pad = max(4, px // 6)                                  # room for the corners to swing out
            big = Image.new("RGBA", (px + 2 * pad, px + 2 * pad), (0, 0, 0, 0))
            big.paste(base, (pad, pad))
            frames = []
            for n in range(self.WIGGLE_FRAMES):
                angle = self.WIGGLE_DEG * math.sin(2 * math.pi * n / self.WIGGLE_FRAMES)
                frames.append(ImageTk.PhotoImage(big.rotate(angle, resample=Image.BICUBIC)))
            d["frames"] = frames
        except Exception:                                          # noqa: BLE001 - no wiggle is better than no drag
            d["frames"] = None

    def _drag_wiggle(self, now):
        d = self._drag
        if d.get("frames") is None or now < d["wig_due"]:
            return
        d["wig_due"] = now + self.WIGGLE_STEP_MS / 1000.0
        d["wig"] = (d["wig"] + 1) % self.WIGGLE_FRAMES
        try:
            if d["frames"] == "text":
                self.canvas.itemconfigure(d["icon"],
                                          angle=self.WIGGLE_DEG * math.sin(2 * math.pi * d["wig"] / self.WIGGLE_FRAMES))
            else:
                self.canvas.itemconfigure(d["icon"], image=d["frames"][d["wig"]])
        except tk.TclError:
            pass

    def _drag_loop(self):
        """While a tile is held: the others glide, the held icon wiggles, and near the top / bottom edge the menu
        scrolls along so a tool can be taken far."""
        self._drag_job = None
        d = self._drag
        if d is None or not d["moved"]:
            return
        try:
            now = time.perf_counter()
            d["ticks"] = d.get("ticks", 0) + 1
            if d["ticks"] % 2 == 0 and self.vsb.winfo_ismapped():
                h = self.canvas.winfo_height()
                if d["wy"] < self.EDGE_SCROLL:
                    self.canvas.yview_scroll(-1, "units")
                    self._drag_update()
                elif d["wy"] > h - self.EDGE_SCROLL:
                    self.canvas.yview_scroll(1, "units")
                    self._drag_update()
            self._drag_step(now)
            self._drag_wiggle(now)
            self._drag_job = self.after(self.DRAG_TICK_MS, self._drag_loop)
        except tk.TclError:
            pass

    def _drag_finish(self):
        """Common end of a drop / cancel: stop the loop. The tiles' current places stay in _disp, so the redraw that
        follows glides everything on from exactly where it is."""
        self._drag_cancel_state()
        self.canvas.delete("dropbar")
        self.canvas.delete("dragbadge")
        self.canvas.configure(cursor="")

    def _drag_release(self, event):
        if self._file_drag_release(event):
            return "break"
        if self._pd is not None:
            self._plus_drag_end(event.x, event.y)
            return "break"
        if self._sb["drag"] is not None:
            return self._sb_drag_end(event.x, event.y)
        if self._band_finish(event):
            return "break"
        if self._adrag is not None:
            return self._a_release(event)
        d = self._drag
        if d is None:
            return
        if not d["moved"]:
            self._drag_cancel_state()
            return "break"
        i, moving = d["i"], d["moving"]
        j = d["slot"]
        self._drag_finish()
        drop_out = getattr(self.host, "drop_out", None)
        if drop_out is not None and self._outside(event):      # carried out of an opened folder: they leave the folder
            drop_out([self.host.entry_key(self.tools[k]) for k in moving])
            return "break"
        if d["slot"] is None:
            self.redraw(animate=True)                      # put back where it was
            return "break"
        ids = self._reordered_ids(i, j, d["lo"], d["hi"], moving)
        if ids != [self.host.entry_key(e) for e in self.host.ordered_tools()]:
            self.host.set_order(ids)
        else:
            self.redraw(animate=True)
        return "break"

    def _outside(self, event):
        """Is the pointer (while a drag ends) beyond the edge of this grid?"""
        try:
            return (event.x < 0 or event.y < 0 or event.x > self.canvas.winfo_width() or event.y > self.canvas.winfo_height())
        except tk.TclError:
            return False

    def _reordered_ids(self, i, j, lo, hi, moving=None):
        """The saved order with the carried tools (just tile i, or every Ctrl-selected one) put down starting at
        place j. Only the places of this group's tools change, so hidden tools and the other groups keep their spots."""
        keys = [self.host.entry_key(e) for e in self.tools[lo:hi + 1]]
        old = set(keys)
        carried = {keys[k - lo] for k in (moving or [i])}
        block = [k for k in keys if k in carried]
        rest = [k for k in keys if k not in carried]
        keys = rest[:j - lo] + block + rest[j - lo:]
        full = [self.host.entry_key(e) for e in self.host.ordered_tools()]
        slots = [n for n, k in enumerate(full) if k in old]
        for n, k in zip(slots, keys):
            full[n] = k
        return full

    def _drag_cancel_state(self):
        if self._drag_job is not None:
            try:
                self.after_cancel(self._drag_job)
            except tk.TclError:
                pass
            self._drag_job = None
        self._drag = None

    def drag_cancel(self):
        """Escape while dragging: everything glides back and nothing changes."""
        if self.sb_drag_cancel():
            return True
        if self._adrag is not None:
            moved = self._adrag["moved"]
            self._a_end()
            if moved:
                self.redraw(animate=True)
            return True
        d = self._drag
        if d is None:
            return False
        if d["moved"]:
            self._drag_finish()
            self.redraw(animate=True)
        else:
            self._drag_cancel_state()
        return True

    def _on_context(self, event):
        if self.secret.busy():
            return
        if self._sb_hit(event.x, event.y):
            return self._sb_menu(event)
        i = self._tile_at(event)
        if i is None:
            return
        entry = self.tools[i]
        key = self.host.entry_key(entry)
        if len(self.selected) >= 2 and key in self.selected:
            entries = [e for e in self.tools if self.host.entry_key(e) in self.selected]
            self._set_hover(i)
            self.tip.cancel()
            self.host.selection_context_menu(entries, event.x_root, event.y_root)
            return
        self.clear_selection(redraw=False)
        self._set_hover(i)
        self.tip.cancel()
        self.host.context_menu(entry, event.x_root, event.y_root)

    def clear_selection(self, redraw=True):
        if not self.selected:
            return
        self.selected = set()
        if redraw:
            self.redraw()

    def _clear_selection_key(self, _event=None):
        if self.drag_cancel():
            return
        self.clear_selection()

    def wheel_notch(self):
        """Pixels for one click of a mouse wheel: a fifth of the view, as before."""
        return max(80, self.canvas.winfo_height() // 5)

    def scroll_by(self, units):
        """One click's worth up / down (kept for callers that think in steps)."""
        return self.scroll_px((-1 if units < 0 else 1) * self.wheel_notch())

    def scroll_px(self, px):
        """Called by the shared mouse-wheel handler (see scroll.py): smooth, in proportion to the wheel / touchpad movement."""
        if not self.vsb.winfo_ismapped():
            return False
        self.tip.cancel()
        return scroll_batched(self.canvas, px)

    def destroy(self):
        self._drag_cancel_state()
        self._a_end()
        if self._wjob is not None:
            try:
                self.after_cancel(self._wjob)
            except tk.TclError:
                pass
            self._wjob = None
        self.tip.cancel()
        self._stop_anim()
        if getattr(self, "_rb_job", None) is not None:
            try:
                self.after_cancel(self._rb_job)
            except tk.TclError:
                pass
            self._rb_job = None
        try:
            top = self.winfo_toplevel()
            for seq, fid in getattr(self, "_rb_binds", []):
                top.unbind(seq, fid)
        except tk.TclError:
            pass
        self._rb_binds = []
        if getattr(self, "_esc_bind", None) is not None:
            try:
                self.winfo_toplevel().unbind("<Escape>", self._esc_bind)
            except tk.TclError:
                pass
            self._esc_bind = None
        if self._search_job is not None:
            try:
                self.after_cancel(self._search_job)
            except tk.TclError:
                pass
        self._sb_stop_anim()
        for key in ("loop", "close_job"):
            if self._sb.get(key) is not None:
                try:
                    self.after_cancel(self._sb[key])
                except tk.TclError:
                    pass
                self._sb[key] = None
        self._stop_video()
        if self._tick_after:
            try:
                self.after_cancel(self._tick_after)
            except tk.TclError:
                pass
            self._tick_after = None
        if self._redraw_after:
            try:
                self.after_cancel(self._redraw_after)
            except tk.TclError:
                pass
        super().destroy()
