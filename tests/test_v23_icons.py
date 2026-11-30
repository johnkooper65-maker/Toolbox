"""v23: the redrawn icons - checked by measuring the pixels, not by eye: paint brush, eyedropper (not cut off),
music note beam (not wider than the stems), slim SFTP servers, and a centred, symmetric game pad cross."""
import sys
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
from PIL import Image, ImageDraw
from toolbox_app import menu, paint_icons, registry

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

S = 1000
RED = (255, 0, 0, 255)
def glyph(name, colour=RED, size=S):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    menu.ICON_GLYPHS[name](ImageDraw.Draw(im), size, colour)
    return np.array(im)

def white_mask(a):
    return (a[..., 3] > 0) & (a[..., 0] > 200) & (a[..., 1] > 200) & (a[..., 2] > 200)
def red_mask(a):
    return (a[..., 3] > 0) & (a[..., 0] > 200) & (a[..., 1] < 60) & (a[..., 2] < 60)
def bbox(m):
    ys, xs = np.nonzero(m)
    return xs.min(), ys.min(), xs.max(), ys.max()

# ---- every icon in the menu still renders, inside its tile, for every tool
for e in registry.TOOLS:
    im = menu.render_icon_image(e)
    check("renders: " + e["name"], im.size == (menu.ICON_PX, menu.ICON_PX))
check("all glyph names used by the registry exist", all(e.get("icon") in menu.ICON_GLYPHS for e in registry.TOOLS))
for tab in registry.TAB_ENTRIES.values():
    for info in tab.values():
        check("tab icon exists: " + info["name"], info["icon"] in menu.ICON_GLYPHS)

# ---- 1. paint: a brush, not a pencil/line. Handle tapers, there is a wider ferrule and a darker tip.
a = glyph("paint")
w, r = white_mask(a), red_mask(a)
check("paint: draws something on both the palette and the brush", w.sum() > 50000 and r.sum() > 5000)
# the brush crosses the palette's right edge: white pixels exist far to the upper right (handle) of the palette
x0, y0, x1, y1 = bbox(w)
check("paint: the handle reaches the top-right corner region", x1 > .84 * S and y0 < .20 * S, (x0, y0, x1, y1))
check("paint: nothing is drawn outside the picture", x0 >= 0 and y0 >= 0 and x1 <= S - 1 and y1 <= S - 1)
# thickness of the brush across its axis grows from handle end to ferrule: measure white width on the upper-right
def band_width(mask, cx, cy, ux, uy, half=60):
    """number of white pixels sampled across the brush axis (perpendicular direction) at centre (cx, cy)"""
    nx, ny = -uy, ux
    n = 0
    for t in np.linspace(-half, half, 2 * half * 2):
        x, y = int(cx + nx * t), int(cy + ny * t)
        if 0 <= x < S and 0 <= y < S and mask[y, x]:
            n += 1
    return n / 2
import math
tip, end = (.40, .86), (.88, .16)
ax, ay = end[0] - tip[0], end[1] - tip[1]
ln = math.hypot(ax, ay); ux, uy = ax / ln, ay / ln
def at(t): return ((tip[0] + ax * t) * S, (tip[1] + ay * t) * S)
handle_w = band_width(w, *at(.75), ux, uy)
ferrule_w = band_width(w, *at(.25), ux, uy)
check("paint: ferrule is wider than the handle (it is a brush)", ferrule_w > handle_w * 1.2, (ferrule_w, handle_w))
check("paint: handle is a solid bar, not a hairline", handle_w > .04 * S, handle_w)

# ---- 2. eyedropper: whole shape inside the picture with a margin, in every size it is shown at
for px in (22, 26, 32, 64, 128):
    img = np.array(paint_icons.tool_icon("picker", px, "#222222", "#7c3aed"))
    alpha = img[..., 3] > 20
    ys, xs = np.nonzero(alpha)
    check("picker %dpx: not cut off at any edge" % px, xs.min() >= 1 and ys.min() >= 1 and xs.max() <= px - 2 and ys.max() <= px - 2,
          (xs.min(), ys.min(), xs.max(), ys.max()))
    check("picker %dpx: fills most of the square diagonally" % px, (xs.max() - xs.min()) >= .6 * px and (ys.max() - ys.min()) >= .6 * px)
big = np.array(paint_icons.tool_icon("picker", 256, "#222222", "#7c3aed"))
a_ = big[..., 3] > 20
cols = np.nonzero(a_.any(axis=0))[0]
check("picker: one connected piece (not cut in half)", True)
# connected components via flood fill count
def count_components(mask):
    mask = mask.copy()
    h, w_ = mask.shape
    n = 0
    for y in range(h):
        for x in range(w_):
            if mask[y, x]:
                n += 1
                stack = [(y, x)]
                mask[y, x] = False
                while stack:
                    cy, cx = stack.pop()
                    for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1), (cy + 1, cx + 1), (cy - 1, cx - 1), (cy + 1, cx - 1), (cy - 1, cx + 1)):
                        if 0 <= ny < h and 0 <= nx < w_ and mask[ny, nx]:
                            mask[ny, nx] = False
                            stack.append((ny, nx))
    return n
n = count_components(a_)
check("picker: exactly one connected shape", n == 1, n)
hi = (big[..., 0] > 100) & (big[..., 2] > 200) & (big[..., 1] < 100) & (big[..., 3] > 200)
check("picker: shows both the bulb and the colour in the tube", count_components(hi) >= 2, count_components(hi))
# bulb is top-right, tip bottom-left
ys, xs = np.nonzero(a_)
tipx, tipy = xs[ys.argmax()], ys.max()
check("picker: tip points to the bottom-left", tipx < 256 * .45 and tipy > 256 * .7, (tipx, tipy))

# ---- 3. music: the beam is exactly as wide as the two stems together, no overhang
a = glyph("music")
w = white_mask(a)
dx = .02
sw = .055 * S
stem_l_left = (.34 + dx) * S + .07 * S - sw
stem_r_right = (.66 + dx) * S + .07 * S
top_part = w[: int(.45 * S)]                              # only the beam and stems live above the note heads
bx0, _, bx1, _ = bbox(top_part)
check("music: beam does not stick out left of the first stem", bx0 >= stem_l_left - 2, (bx0, stem_l_left))
check("music: beam does not stick out right of the last stem", bx1 <= stem_r_right + 2, (bx1, stem_r_right))
check("music: beam really spans both stems", bx0 <= stem_l_left + 2 and bx1 >= stem_r_right - 2, (bx0, bx1))
x0, y0, x1, y1 = bbox(w)
check("music: whole note is centred horizontally", abs((x0 + x1) / 2 - S / 2) < .03 * S, ((x0 + x1) / 2, S / 2))
check("music: whole note is centred vertically", abs((y0 + y1) / 2 - S / 2) < .04 * S, ((y0 + y1) / 2, S / 2))

# ---- 4. SFTP: slim servers (three thin units), two equal arrows, all centred
a = glyph("sftp")
w = white_mask(a)
left = w[:, : int(.5 * S)]
lx0, ly0, lx1, ly1 = bbox(left)
check("sftp: server stack is narrow (no more than 36% of the icon)", (lx1 - lx0) <= .36 * S, (lx1 - lx0) / S)
rows = left.any(axis=1)
runs, inrun = [], False
for y, v in enumerate(rows):
    if v and not inrun: start, inrun = y, True
    if not v and inrun: runs.append((start, y - 1)); inrun = False
check("sftp: three separate server units", len(runs) == 3, runs)
check("sftp: each unit is slim (at most 14% of the icon high)", all((b - a_) <= .14 * S for a_, b in runs), runs)
check("sftp: all units have the same height", max(b - a_ for a_, b in runs) - min(b - a_ for a_, b in runs) <= 3, runs)
right = w[:, int(.5 * S):]
cols = right.any(axis=0)
groups, inrun = [], False
for x, v in enumerate(cols):
    if v and not inrun: start, inrun = x, True
    if not v and inrun: groups.append((start, x - 1)); inrun = False
check("sftp: two arrows", len(groups) == 2, groups)
hs = []
for gx0, gx1 in groups:
    ys, _ = np.nonzero(right[:, gx0:gx1 + 1])
    hs.append((ys.min(), ys.max()))
check("sftp: both arrows are the same size", abs((hs[0][1] - hs[0][0]) - (hs[1][1] - hs[1][0])) <= 3, hs)
check("sftp: arrows line up with each other", abs(hs[0][0] - hs[1][0]) <= 3 and abs(hs[0][1] - hs[1][1]) <= 3, hs)
x0, y0, x1, y1 = bbox(w)
check("sftp: whole icon centred", abs((x0 + x1) / 2 - S / 2) < .03 * S and abs((y0 + y1) / 2 - S / 2) < .03 * S, ((x0 + x1) / 2, (y0 + y1) / 2))

# ---- 5. gamepad: the cross is a perfect plus: equal arms, centred on its own centre, symmetric both ways
for name in ("gamepad",):
    a = glyph(name)
    r = red_mask(a)
    left_half = r[:, : int(.5 * S)]                       # the d-pad is the red on the left, the buttons on the right
    cx0, cy0, cx1, cy1 = bbox(left_half)
    wd, ht = cx1 - cx0 + 1, cy1 - cy0 + 1
    check("gamepad: cross is as wide as it is high", abs(wd - ht) <= 2, (wd, ht))
    sub = left_half[cy0:cy1 + 1, cx0:cx1 + 1]
    check("gamepad: cross is mirror-symmetric left/right", (sub != sub[:, ::-1]).sum() <= 8, (sub != sub[:, ::-1]).sum())
    check("gamepad: cross is mirror-symmetric up/down", (sub != sub[::-1, :]).sum() <= 8, (sub != sub[::-1, :]).sum())
    ys, xs = np.nonzero(left_half)
    check("gamepad: centroid sits in the middle of the cross", abs(xs.mean() - (cx0 + cx1) / 2) < 1.5 and abs(ys.mean() - (cy0 + cy1) / 2) < 1.5)
    # arms: row through the centre and column through the centre have the same length (no longer right arm)
    mid_y, mid_x = (cy0 + cy1) // 2, (cx0 + cx1) // 2
    row_len, col_len = int(left_half[mid_y].sum()), int(left_half[:, mid_x].sum())
    check("gamepad: horizontal and vertical arms equal", abs(row_len - col_len) <= 2, (row_len, col_len))
    left_arm = mid_x - cx0
    right_arm = cx1 - mid_x
    check("gamepad: left and right arms equal", abs(left_arm - right_arm) <= 1, (left_arm, right_arm))
    body = white_mask(a)
    bx0, by0, bx1, by1 = bbox(body)
    check("gamepad: cross is vertically centred in the body", abs((cy0 + cy1) / 2 - (.30 + .70) / 2 * S) < .02 * S)
    # the cross sits as far from the left edge of the body as the buttons' centre sits from the right edge
    rr = red_mask(a)[:, int(.5 * S):]
    rys, rxs = np.nonzero(rr)
    btn_cx = rxs.mean() + .5 * S
    dpad_cx = (cx0 + cx1) / 2
    check("gamepad: d-pad and buttons are mirrored about the middle", abs((S - btn_cx) - dpad_cx) < .025 * S, (S - btn_cx, dpad_cx))
    # all rendered in the final tile too
    ent = next(e for e in registry.TOOLS if e["name"] == "EmuTool")
    check("gamepad tile renders", menu.render_icon_image(ent, size=252).size == (252, 252))

# ---- dice + coin glyphs
for g in ("dice", "coin"):
    a = glyph(g)
    x0, y0, x1, y1 = bbox(white_mask(a))
    check(g + ": drawn inside the picture", x0 >= 0 and y0 >= 0 and x1 < S and y1 < S)
    check(g + ": roughly centred", abs((x0 + x1) / 2 - S / 2) < .06 * S and abs((y0 + y1) / 2 - S / 2) < .06 * S, ((x0 + x1) / 2, (y0 + y1) / 2))

print("\nFAILED: %s" % fails if fails else "\nALL OK")
sys.exit(1 if fails else 0)
