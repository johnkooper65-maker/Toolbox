"""The Paint tool's logo (an artist's palette with a paint brush), drawn with Pillow. Shared by the launcher tile and by the
quick viewer's 'open in Paint' button."""
import math

WHITE = (255, 255, 255, 255)


def brush_points(S, tip, end, pts):
    """Place a brush that is drawn along a straight axis: `pts` are (t, v) pairs where t runs 0 (tip) .. 1 (end of the
    handle) along the axis and v is the sideways offset in fractions of the icon size."""
    (x0, y0), (x1, y1) = tip, end
    ax, ay = x1 - x0, y1 - y0
    ln = math.hypot(ax, ay)
    ux, uy = ax / ln, ay / ln                              # along the brush
    nx, ny = -uy, ux                                       # sideways
    return [((x0 + ax * t + nx * v) * S, (y0 + ay * t + ny * v) * S) for t, v in pts]


def glyph_paint(d, S, c):
    # an artist's palette with paint dots (thumb hole included) and a real paint brush lying across it
    d.ellipse([.10 * S, .20 * S, .80 * S, .84 * S], fill=WHITE)
    d.ellipse([.54 * S, .60 * S, .68 * S, .74 * S], fill=c)                      # thumb hole
    for cx, cy in ((.24, .52), (.33, .36), (.49, .31), (.63, .40)):
        d.ellipse([(cx - .055) * S, (cy - .055) * S, (cx + .055) * S, (cy + .055) * S], fill=c)
    tip, end = (.40, .86), (.88, .16)
    ow = max(2, int(.020 * S))                                                   # outline, so it reads on the palette

    def part(pts, fill):
        poly = brush_points(S, tip, end, pts)
        d.polygon(poly, fill=fill)
        d.line(poly + [poly[0]], fill=c, width=ow, joint="curve")        # thin dark rim so it reads on the palette

    handle = [(.30, .040), (.97, .028), (1.0, 0.0), (.97, -.028), (.30, -.040)]
    ferrule = [(.17, .052), (.34, .052), (.34, -.052), (.17, -.052)]
    bristles = [(.0, .0), (.05, .030), (.12, .050), (.19, .052), (.19, -.052), (.12, -.050), (.05, -.030)]
    part(handle, WHITE)
    part(ferrule, WHITE)
    d.line(brush_points(S, tip, end, [(.21, .052), (.21, -.052)]), fill=c, width=ow)       # ferrule ridge
    d.line(brush_points(S, tip, end, [(.27, .052), (.27, -.052)]), fill=c, width=ow)
    part(bristles, c)                                                            # bristles dipped in paint
