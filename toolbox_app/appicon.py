"""The Toolbox app icon (a toolbox on a rounded gradient tile), drawn with Pillow.
Used for the exe, the taskbar / window icon, the installer and the tray."""
from PIL import Image, ImageDraw


def santa_hat(layer, S, cx, cy, width, angle):
    """A little Santa hat (red, white brim and pom-pom) drawn on `layer` (RGBA, S x S) with its brim's middle at (cx, cy), `width` wide,
    tilted by `angle` degrees (positive = to the right)."""
    hat = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(hat)
    u = width                                                      # everything below is in fractions of the hat's width

    def pt(x, y):
        return (cx + x * u, cy + y * u)
    red, shade, white = (222, 38, 52, 255), (160, 20, 36, 255), (255, 255, 255, 255)
    body = [pt(-.46, 0), pt(-.40, -.22), pt(-.26, -.46), pt(-.04, -.62), pt(.20, -.62), pt(.40, -.50), pt(.44, -.34),
            pt(.36, -.22), pt(.30, -.10), pt(.46, 0)]
    d.polygon(body, fill=red)
    d.polygon([pt(.10, -.60), pt(.40, -.50), pt(.44, -.34), pt(.36, -.22), pt(.30, -.10), pt(.46, 0), pt(.18, 0), pt(.22, -.20), pt(.20, -.40)], fill=shade)
    d.ellipse([*pt(.30, -.62), *pt(.58, -.34)], fill=white, outline=(150, 160, 235, 255), width=max(1, int(u * .025)))                                           # the pom-pom
    d.rounded_rectangle([*pt(-.56, -.12), *pt(.56, .10)], radius=u * .11, fill=white, outline=(150, 160, 235, 255), width=max(1, int(u * .025)))                  # the fur brim
    d.ellipse([*pt(-.34, -.05), *pt(-.22, .05)], fill=(226, 232, 244, 255))
    d.ellipse([*pt(.04, -.02), *pt(.16, .07)], fill=(226, 232, 244, 255))
    hat = hat.rotate(-angle, resample=Image.BICUBIC, center=(cx, cy))
    layer.alpha_composite(hat)


def make_icon(size=256, santa=False):
    ss = 4                                   # draw 4x larger, then shrink: smooth edges even at 16 px
    S = size * ss
    top, bottom = (110, 132, 255), (63, 52, 176)
    grad = Image.new("RGB", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / max(1, S - 1)
        gd.line([(0, y), (S, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.22), fill=255)
    tile = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    tile.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(tile)

    def box(x0, y0, x1, y1, **kw):
        return [x0 * S, y0 * S, x1 * S, y1 * S], kw

    white, shade, gold = (255, 255, 255, 255), (63, 52, 176, 255), (255, 196, 64, 255)
    # carrying handle
    xy, _ = box(.34, .17, .66, .45)
    d.rounded_rectangle(xy, radius=S * .07, outline=white, width=int(S * .06))
    # body of the box
    xy, _ = box(.12, .31, .88, .80)
    d.rounded_rectangle(xy, radius=S * .07, fill=white)
    # the seam between lid and base
    xy, _ = box(.12, .52, .88, .555)
    d.rectangle(xy, fill=(120, 130, 235, 255))
    # latch
    xy, _ = box(.42, .45, .58, .63)
    d.rounded_rectangle(xy, radius=S * .035, fill=gold, outline=shade, width=int(S * .018))
    # little corner rivets
    for cx in (.20, .80):
        for cy in (.38, .73):
            d.ellipse([(cx - .018) * S, (cy - .018) * S, (cx + .018) * S, (cy + .018) * S], fill=(190, 198, 245, 255))
    if santa:                                                 # a Santa hat on the lid, for the window and the tray (the exe keeps the plain icon)
        big = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        santa_hat(big, S, .66 * S, .29 * S, .48 * S, 18)
        tile.alpha_composite(big)
    return tile.resize((size, size), getattr(Image, "Resampling", Image).LANCZOS)


# One tile per kind of file the quick viewer opens: its own colour and picture, so the taskbar buttons of a picture, a
# video, a text file, an archive ... can be told apart at a glance.
KIND_STYLE = {
    "pic": ((96, 200, 120), (30, 120, 70)), "av": ((255, 120, 120), (170, 40, 60)),
    "text": ((120, 170, 255), (45, 80, 170)), "archive": ((255, 200, 90), (190, 110, 30)),
    "model": ((90, 215, 215), (20, 120, 140)), "database": ((190, 140, 255), (100, 60, 190)),
    "sql": ((255, 140, 200), (170, 50, 120)), "binary": ((170, 170, 180), (80, 80, 95)),
}


def make_kind_icon(group, size=64):
    """The tile for one viewer group ('pic', 'av', 'text', 'archive', 'model', 'database', 'sql', 'binary')."""
    top, bottom = KIND_STYLE.get(group, KIND_STYLE["binary"])
    ss = 4
    S = size * ss
    grad = Image.new("RGB", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / max(1, S - 1)
        gd.line([(0, y), (S, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.22), fill=255)
    tile = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    tile.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(tile)
    white = (255, 255, 255, 255)
    dark = bottom + (255,)
    p = lambda x, y: (x * S, y * S)             # noqa: E731

    if group == "pic":                                           # a framed picture: sun and two hills
        d.rounded_rectangle([*p(.16, .22), *p(.84, .78)], radius=S * .05, fill=white)
        d.ellipse([*p(.60, .30), *p(.74, .44)], fill=(255, 200, 64, 255))
        d.polygon([p(.20, .74), p(.42, .42), p(.62, .74)], fill=dark)
        d.polygon([p(.46, .74), p(.64, .54), p(.80, .74)], fill=(top[0], top[1], top[2], 255))
    elif group == "av":                                          # a play triangle in a ring
        d.ellipse([*p(.16, .16), *p(.84, .84)], outline=white, width=int(S * .06))
        d.polygon([p(.42, .32), p(.42, .68), p(.70, .50)], fill=white)
    elif group == "text":                                        # a page with lines of text
        d.rounded_rectangle([*p(.24, .14), *p(.76, .86)], radius=S * .05, fill=white)
        for i, w in enumerate((.50, .50, .50, .50, .34)):
            y = .27 + i * .12
            d.rounded_rectangle([*p(.31, y), *p(.31 + w * .88 * .9, y + .045)], radius=S * .02, fill=dark)
    elif group == "archive":                                     # a crate with a zipper
        d.rounded_rectangle([*p(.18, .20), *p(.82, .84)], radius=S * .06, fill=white)
        d.rectangle([*p(.18, .20), *p(.82, .32)], fill=(255, 235, 190, 255))
        for i in range(7):
            y = .34 + i * .075
            x = .50 - (.035 if i % 2 == 0 else 0)
            d.rectangle([*p(x, y), *p(x + .035, y + .04)], fill=dark)
        d.rounded_rectangle([*p(.44, .72), *p(.56, .84)], radius=S * .02, fill=dark)
    elif group == "model":                                       # a cube
        d.polygon([p(.50, .14), p(.82, .32), p(.50, .50), p(.18, .32)], fill=white)
        d.polygon([p(.18, .32), p(.50, .50), p(.50, .86), p(.18, .68)], fill=(220, 245, 245, 255))
        d.polygon([p(.82, .32), p(.50, .50), p(.50, .86), p(.82, .68)], fill=(150, 215, 220, 255))
    elif group in ("database", "sql"):                           # a stack of discs
        for i in range(3):
            y = .20 + i * .20
            d.rectangle([*p(.22, y + .06), *p(.78, y + .24)], fill=white)
            d.ellipse([*p(.22, y + .18), *p(.78, y + .30)], fill=white)
            d.ellipse([*p(.22, y), *p(.78, y + .12)], fill=(255, 255, 255, 255), outline=dark, width=int(S * .02))
        if group == "sql":                                       # the SQL one carries a little gold tag
            d.rounded_rectangle([*p(.52, .58), *p(.92, .86)], radius=S * .05, fill=(255, 196, 64, 255), outline=dark,
                                width=int(S * .02))
    else:                                                        # anything else: a hex-dump page
        d.rounded_rectangle([*p(.24, .14), *p(.76, .86)], radius=S * .05, fill=white)
        for i in range(4):
            y = .26 + i * .14
            for j in range(3):
                d.rectangle([*p(.31 + j * .14, y), *p(.31 + j * .14 + .09, y + .07)], fill=dark)
    return tile.resize((size, size), getattr(Image, "Resampling", Image).LANCZOS)
