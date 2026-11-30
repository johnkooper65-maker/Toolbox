"""Sprite sheet maths (pure Pillow): cut a sheet into cells, pack frames into a sheet, guess the cell size, write an atlas."""
import json
import math

from PIL import Image

MAX_CELLS = 2000
MAX_SIDE = 8192


class SpriteError(Exception):
    pass


def is_blank(img):
    """True when no pixel of the picture is visible (fully transparent)."""
    return img.getchannel("A").getbbox() is None


def trim_box(img):
    """The box around the visible pixels, or None when there are none."""
    return img.getchannel("A").getbbox()


def grid_size(size, cw, ch, margin=0, spacing=0):
    """(columns, rows) of cells of cw x ch that fit into a picture of `size`."""
    if cw < 1 or ch < 1 or margin < 0 or spacing < 0:
        raise SpriteError("The cell size must be at least 1 x 1 pixel.")
    cols = max(0, (size[0] - 2 * margin + spacing) // (cw + spacing))
    rows = max(0, (size[1] - 2 * margin + spacing) // (ch + spacing))
    return cols, rows


def cell_box(col, row, cw, ch, margin=0, spacing=0):
    x = margin + col * (cw + spacing)
    y = margin + row * (ch + spacing)
    return (x, y, x + cw, y + ch)


def slice_grid(img, cw, ch, margin=0, spacing=0, skip_empty=True):
    """Cut the sheet into cells, left to right, top to bottom. Returns [(box, image)]."""
    img = img.convert("RGBA")
    cols, rows = grid_size(img.size, cw, ch, margin, spacing)
    if cols * rows > MAX_CELLS:
        raise SpriteError("That would make %d cells - the limit is %d. Use a bigger cell size." % (cols * rows, MAX_CELLS))
    out = []
    for r in range(rows):
        for c in range(cols):
            box = cell_box(c, r, cw, ch, margin, spacing)
            cell = img.crop(box)
            if skip_empty and is_blank(cell):
                continue
            out.append((box, cell))
    return out


def _runs(flags):
    """[(start, end)] of the stretches of True."""
    runs, start = [], None
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        elif not f and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(flags)))
    return runs


def _pitch(runs, total):
    """The cell size that the starts of the runs repeat at, or None."""
    if len(runs) < 2:
        return None
    gaps = [b[0] - a[0] for a, b in zip(runs, runs[1:])]
    if max(gaps) - min(gaps) > 1:
        return None
    pitch = round(sum(gaps) / len(gaps))
    return pitch if pitch >= 1 and runs[0][0] < pitch else None


def guess_cells(img):
    """A guess of the cell size (width, height) of a sheet, or None when it can't be told."""
    img = img.convert("RGBA")
    w, h = img.size
    alpha = img.getchannel("A")
    if alpha.getbbox() is None:
        return None
    col_flags = [alpha.crop((x, 0, x + 1, h)).getbbox() is not None for x in range(w)] if w <= 4096 else None
    row_flags = [alpha.crop((0, y, w, y + 1)).getbbox() is not None for y in range(h)] if h <= 4096 else None
    cw = _pitch(_runs(col_flags), w) if col_flags else None
    ch = _pitch(_runs(row_flags), h) if row_flags else None
    if cw is None and ch is None:                                   # a plain strip of squares
        if w > h and w % h == 0:
            return (h, h)
        if h > w and h % w == 0:
            return (w, w)
        return None
    return (cw or w, ch or h)


def pack(frames, cols, cell=None, padding=0, power_of_two=False, names=None):
    """Put the frames side by side into one sheet. Returns (sheet, atlas) - atlas = [{"name","x","y","w","h"}].
    Every frame goes into a cell the size of the biggest frame (or `cell`)."""
    if not frames:
        raise SpriteError("There are no frames to put into a sheet.")
    cols = max(1, min(int(cols), len(frames)))
    cw = cell[0] if cell else max(f.width for f in frames)
    ch = cell[1] if cell else max(f.height for f in frames)
    rows = math.ceil(len(frames) / cols)
    sw, sh = cols * cw + (cols - 1) * padding, rows * ch + (rows - 1) * padding
    if power_of_two:
        sw, sh = 1 << (sw - 1).bit_length(), 1 << (sh - 1).bit_length()
    if sw > MAX_SIDE or sh > MAX_SIDE:
        raise SpriteError("The sheet would be %d x %d pixels - the limit is %d. Use more columns or smaller frames." % (sw, sh, MAX_SIDE))
    sheet = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    atlas = []
    for i, f in enumerate(frames):
        x, y = (i % cols) * (cw + padding), (i // cols) * (ch + padding)
        f = f.convert("RGBA")
        sheet.paste(f, (x + (cw - f.width) // 2, y + (ch - f.height) // 2), f)
        atlas.append({"name": (names[i] if names and i < len(names) else "frame_%03d" % i), "x": x, "y": y, "w": cw, "h": ch})
    return sheet, atlas


def atlas_json(atlas, sheet_size, image_name="", fps=None):
    data = {"image": image_name, "size": {"w": sheet_size[0], "h": sheet_size[1]}, "frames": atlas}
    if fps:
        data["fps"] = fps
    return json.dumps(data, indent=2)
