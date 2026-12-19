"""Workflow: chains of small steps ("blocks") that work on files - no coding needed.

A workflow is a graph: blocks (nodes) with connections between them. Every block gets a list of files from the block
before it, does one thing and hands a list of files on. Some blocks have two exits (for example "matches" and "the
rest"), so a workflow can branch. Blocks that start a workflow (a button, a folder that gets new files, a timer) have no
entrance.

    wf = {"id", "name", "enabled", "published", "nodes": [{"id", "type", "x", "y", "params"}],
          "edges": [{"from", "port", "to"}], "last_run": {...}}

This file is the engine only (no windows): building / checking / running workflows and keeping them in
DATA_DIR/workflows.json. The editor is tools/workflow.py, the background runner of published workflows is
workflow_runtime.py. A "dry run" does everything except the changes (nothing is moved, converted, deleted or started)."""
import copy
import fnmatch
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from pathlib import Path

from toolbox_app import core

MAX_NODES = 60
MAX_FILES = 5000

# ------------------------------------------------------------------------------ the blocks
CATEGORIES = [("Start", "#22c55e"), ("Filter", "#f59e0b"), ("Files", "#3b82f6"), ("Pictures", "#a855f7"),
              ("Safety", "#ef4444"), ("Tools", "#0ea5e9"), ("Actions", "#14b8a6")]
CAT_COLOR = dict(CATEGORIES)

BLOCKS = {}
ORDER = []


def _p(key, label, kind="text", default="", options=None, hint=""):
    return {"key": key, "label": label, "kind": kind, "default": default, "options": options or [], "hint": hint}


def block(bid, name, cat, desc, params=(), outs=("out",), trigger=False, glyph="•", needs=()):
    """Register a block. `needs` = parameters that must be filled in. The decorated function is
    fn(ctx, items, params) -> {port: [files]} (or a plain list for the single exit)."""
    def deco(fn):
        BLOCKS[bid] = {"id": bid, "name": name, "cat": cat, "desc": desc, "params": list(params), "outs": list(outs),
                       "trigger": trigger, "glyph": glyph, "needs": list(needs), "fn": fn}
        ORDER.append(bid)
        return fn
    return deco


OUT_LABELS = {"match": "matches", "other": "the rest", "clean": "clean", "flagged": "flagged", "out": ""}


class Stop(Exception):
    """The person pressed Stop."""


class Ctx:
    """What a running block can use: logging, the dry-run flag, stop button and hooks into the app."""

    def __init__(self, dry=False, log=None, cancel=None, hooks=None, state=None):
        self.dry = dry
        self._log = log or (lambda text: None)
        self.cancel = cancel or threading.Event()
        self.hooks = hooks or {}
        self.state = state if state is not None else {}
        self.changes = 0

    def log(self, text):
        self._log(str(text))

    def check(self):
        if self.cancel.is_set():
            raise Stop()

    def done(self, what):                       # a change that was made (or would be made in a dry run)
        self.changes += 1
        self.log(("[dry run] would " if self.dry else "") + what)


# ---------- helpers
def unique_path(directory, name):
    target = Path(directory) / name
    if not target.exists():
        return target
    stem, ext = os.path.splitext(name)
    n = 1
    while True:
        cand = Path(directory) / f"{stem} ({n}){ext}"
        if not cand.exists():
            return cand
        n += 1


def as_float(v, default=0.0):
    try:
        return float(str(v).replace(",", ".").strip())
    except (TypeError, ValueError):
        return default


def as_int(v, default=0):
    return int(as_float(v, default))


def split_list(text):
    out = []
    for part in re.split(r"[,;\s]+", str(text or "")):
        part = part.strip().lstrip(".").lower()
        if part and part not in out:
            out.append(part)
    return out


def files_of(items):
    return [str(i) for i in items if os.path.isfile(str(i))]


def fill(template, path, n=1, extra=None):
    """{name} {ext} {file} {folder} {n} {date} {time} in a text."""
    p = Path(path)
    now = time.localtime()
    data = {"name": p.stem, "ext": p.suffix.lstrip("."), "file": str(p), "filename": p.name, "folder": str(p.parent),
            "n": n, "nn": f"{n:02d}", "date": time.strftime("%Y-%m-%d", now), "time": time.strftime("%H-%M-%S", now),
            "year": time.strftime("%Y", now), "month": time.strftime("%m", now)}
    data.update(extra or {})
    return re.sub(r"\{(\w+)\}", lambda m: str(data.get(m.group(1), m.group(0))), str(template))


SAFE_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def clean_name(name):
    name = SAFE_NAME.sub("_", str(name)).strip().strip(".") or "file"
    return name[:150]


# ---------- starting blocks
@block("start", "Run button", "Start", "Starts when you press Run. Gives no files by itself.", glyph="▶", trigger=True)
def b_start(ctx, items, p):
    return []


@block("pick", "Choose files", "Start", "A list of files you pick.", glyph="🗎", trigger=True, needs=["files"],
       params=[_p("files", "Files", "files")])
def b_pick(ctx, items, p):
    files = [f for f in (p.get("files") or []) if os.path.isfile(str(f))]
    missing = len(p.get("files") or []) - len(files)
    if missing:
        ctx.log(f"{missing} chosen file(s) are no longer there.")
    return files


@block("folder", "Files in a folder", "Start", "Every file in a folder (optionally with its subfolders).", glyph="🗀",
       trigger=True, needs=["folder"],
       params=[_p("folder", "Folder", "folder"), _p("pattern", "Only names like", "text", "*", hint="* = anything, e.g. *.png"),
               _p("sub", "Include subfolders", "bool", False)])
def b_folder(ctx, items, p):
    root = str(p.get("folder") or "")
    if not os.path.isdir(root):
        raise ValueError("The folder is not there: " + root)
    pats = [x.strip() for x in str(p.get("pattern") or "*").split(";") if x.strip()] or ["*"]
    out = []
    walker = os.walk(root) if p.get("sub") else [(root, [], os.listdir(root))]
    for base, _dirs, names in walker:
        for n in sorted(names):
            full = os.path.join(base, n)
            if os.path.isfile(full) and any(fnmatch.fnmatch(n.lower(), pt.lower()) for pt in pats):
                out.append(full)
                if len(out) >= MAX_FILES:
                    ctx.log(f"Stopped at {MAX_FILES} files.")
                    return out
    return out


@block("watch", "New file in a folder", "Start",
       "Starts by itself when a new file lands in a folder (once the workflow is published).", glyph="◉", trigger=True,
       needs=["folder"], params=[_p("folder", "Folder", "folder"), _p("pattern", "Only names like", "text", "*")])
def b_watch(ctx, items, p):
    if items or not ctx.state.get("manual"):
        return list(items)                      # the runner hands the new files in
    return b_folder(ctx, items, p)              # pressing Run by hand: the files that are in the folder now


@block("every", "Repeat on a timer", "Start", "Starts again and again (once the workflow is published).", glyph="⟲",
       trigger=True, params=[_p("minutes", "Every (minutes)", "number", 60)])
def b_every(ctx, items, p):
    return []


DAY_CHOICES = ["Every day", "Weekdays", "Weekends", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@block("at_time", "At a set time", "Start", "Starts at a time of day (once the workflow is published and Toolbox is running). "
       "To run it while Toolbox is closed, use the Event Scheduler's \"Run a workflow\" task.", glyph="\u23f0", trigger=True,
       params=[_p("time", "Time (24 hour clock)", "text", "03:00"), _p("days", "On", "choice", "Every day", DAY_CHOICES)])
def b_at_time(ctx, items, p):
    return []


def day_matches(label, weekday):
    """weekday: 0 = Monday. True when the 'On' choice includes that day."""
    label = str(label or "Every day")
    if label == "Weekdays":
        return weekday < 5
    if label == "Weekends":
        return weekday >= 5
    if label in DAY_CHOICES[3:]:
        return DAY_CHOICES[3:].index(label) == weekday
    return True


def parse_hhmm(text):
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", str(text or ""))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return int(m.group(1)), int(m.group(2))


# ---------- filters
def _split(items, test):
    yes, no = [], []
    for f in files_of(items):
        (yes if test(f) else no).append(f)
    return {"match": yes, "other": no}


@block("f_ext", "Only these file types", "Filter", "Keeps files with these extensions; the others leave on the second exit.",
       outs=("match", "other"), glyph="≡", needs=["exts"],
       params=[_p("exts", "Extensions", "text", "jpg png gif webp", hint="separate with spaces or commas")])
def b_f_ext(ctx, items, p):
    exts = split_list(p.get("exts"))
    return _split(items, lambda f: os.path.splitext(f)[1].lstrip(".").lower() in exts)


@block("f_name", "Name contains", "Filter", "Keeps files whose name contains a word.", outs=("match", "other"), glyph="Aa",
       needs=["text"], params=[_p("text", "Word", "text"), _p("case", "Match capitals exactly", "bool", False)])
def b_f_name(ctx, items, p):
    word = str(p.get("text") or "")
    if p.get("case"):
        return _split(items, lambda f: word in os.path.basename(f))
    return _split(items, lambda f: word.lower() in os.path.basename(f).lower())


@block("f_size", "File size", "Filter", "Keeps files between a smallest and a largest size (megabytes, 0 = no limit).",
       outs=("match", "other"), glyph="⇔",
       params=[_p("min", "At least (MB)", "number", 0), _p("max", "At most (MB)", "number", 0)])
def b_f_size(ctx, items, p):
    lo, hi = as_float(p.get("min")) * 1048576, as_float(p.get("max")) * 1048576

    def ok(f):
        try:
            s = os.path.getsize(f)
        except OSError:
            return False
        return s >= lo and (hi <= 0 or s <= hi)
    return _split(items, ok)


@block("f_age", "File age", "Filter", "Keeps files that are older (or newer) than some days.", outs=("match", "other"),
       glyph="⏱", params=[_p("mode", "Keep files that are", "choice", "older than", ["older than", "newer than"]),
                          _p("days", "Days", "number", 30)])
def b_f_age(ctx, items, p):
    limit = time.time() - as_float(p.get("days"), 30) * 86400
    older = p.get("mode", "older than") == "older than"

    def ok(f):
        try:
            m = os.path.getmtime(f)
        except OSError:
            return False
        return m < limit if older else m >= limit
    return _split(items, ok)


# ---------- file actions
def _dest(p, key="dest"):
    d = str(p.get(key) or "").strip()
    if not d:
        raise ValueError("No folder chosen.")
    return Path(d)


@block("move", "Move to folder", "Files", "Moves the files into a folder (made if needed).", glyph="➜", needs=["dest"],
       params=[_p("dest", "Folder", "folder")])
def b_move(ctx, items, p):
    dest, out = _dest(p), []
    for f in files_of(items):
        ctx.check()
        target = unique_path(dest, os.path.basename(f))
        ctx.done(f"move {os.path.basename(f)} -> {dest}")
        if not ctx.dry:
            dest.mkdir(parents=True, exist_ok=True)
            try:
                os.replace(f, str(target))
            except OSError:
                shutil.copy2(f, str(target))
                os.remove(f)
        out.append(str(target) if not ctx.dry else f)
    return out


@block("copy", "Copy to folder", "Files", "Copies the files into a folder; the originals stay.", glyph="⧉", needs=["dest"],
       params=[_p("dest", "Folder", "folder")])
def b_copy(ctx, items, p):
    dest, out = _dest(p), []
    for f in files_of(items):
        ctx.check()
        target = unique_path(dest, os.path.basename(f))
        ctx.done(f"copy {os.path.basename(f)} -> {dest}")
        if not ctx.dry:
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, str(target))
        out.append(str(target) if not ctx.dry else f)
    return out


@block("rename", "Rename", "Files", "Gives files a new name. Use {name} {ext} {n} {date} {time} in the pattern.",
       glyph="✎", needs=["pattern"],
       params=[_p("pattern", "New name", "text", "{date}_{name}.{ext}", hint="{name} {ext} {n} {date} {time}")])
def b_rename(ctx, items, p):
    out = []
    for n, f in enumerate(files_of(items), 1):
        ctx.check()
        new = clean_name(fill(p.get("pattern") or "{name}.{ext}", f, n))
        if new.endswith("."):
            new = new[:-1]
        target = unique_path(os.path.dirname(f), new) if new != os.path.basename(f) else Path(f)
        if str(target) != f:
            ctx.done(f"rename {os.path.basename(f)} -> {target.name}")
            if not ctx.dry:
                os.replace(f, str(target))
        out.append(str(target) if not ctx.dry else f)
    return out


@block("bin", "Throw away (to a folder)", "Files",
       "Moves files into Toolbox's workflow bin folder - nothing is erased, you can empty the folder yourself.",
       glyph="🗑")
def b_bin(ctx, items, p):
    bin_dir = core.DATA_DIR / "workflow_bin" / time.strftime("%Y-%m-%d")
    for f in files_of(items):
        ctx.check()
        ctx.done(f"throw away {os.path.basename(f)} (it goes to {bin_dir})")
        if not ctx.dry:
            bin_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(f, str(unique_path(bin_dir, os.path.basename(f))))
    return []


SORT_DEFAULT = {"Images": "jpg jpeg png gif bmp webp tif tiff heic svg ico avif", "Videos": "mp4 mkv avi mov wmv webm flv m4v mpg mpeg",
                "Documents": "pdf doc docx xls xlsx ppt pptx txt rtf odt csv md epub", "Archives": "zip rar 7z tar gz iso",
                "Music": "mp3 wav flac ogg m4a aac opus wma", "Programs": "exe msi apk"}


@block("sort", "Sort into folders by type", "Files", "Images, Videos, Documents, Archives, Music and Programs each get a folder.",
       glyph="⊞", needs=["dest"], params=[_p("dest", "Sort inside", "folder"),
                                          _p("other", "Unknown types go to a folder called", "text", "Other")])
def b_sort(ctx, items, p):
    base, out = _dest(p, "dest"), []
    for f in files_of(items):
        ctx.check()
        ext = os.path.splitext(f)[1].lstrip(".").lower()
        cat = next((n for n, e in SORT_DEFAULT.items() if ext in e.split()), str(p.get("other") or "Other"))
        target = unique_path(base / clean_name(cat), os.path.basename(f))
        ctx.done(f"move {os.path.basename(f)} -> {cat}")
        if not ctx.dry:
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.replace(f, str(target))
            except OSError:
                shutil.copy2(f, str(target))
                os.remove(f)
        out.append(str(target) if not ctx.dry else f)
    return out


@block("zip", "Zip the files", "Files", "Packs all the files into one zip file.", glyph="🗜", needs=["dest"],
       params=[_p("dest", "Save the zip in", "folder"), _p("name", "Zip name", "text", "files_{date}")])
def b_zip(ctx, items, p):
    files = files_of(items)
    if not files:
        ctx.log("No files to zip.")
        return []
    dest = _dest(p, "dest")
    name = clean_name(fill(p.get("name") or "files_{date}", files[0])) + ".zip"
    target = unique_path(dest, name)
    ctx.done(f"zip {len(files)} file(s) into {target.name}")
    if ctx.dry:
        return files
    dest.mkdir(parents=True, exist_ok=True)
    used = set()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            ctx.check()
            arc = os.path.basename(f)
            n = 1
            while arc in used:
                arc = f"{Path(f).stem} ({n}){Path(f).suffix}"
                n += 1
            used.add(arc)
            z.write(f, arc)
    return [str(target)]


# ---------- pictures
IMG_FORMATS = {"png": ("PNG", ".png"), "jpg": ("JPEG", ".jpg"), "webp": ("WEBP", ".webp"), "bmp": ("BMP", ".bmp"),
               "gif": ("GIF", ".gif")}
IMG_EXTS = "jpg jpeg png gif bmp webp tif tiff ico avif heic".split()


@block("img", "Convert / shrink pictures", "Pictures", "Saves pictures as another type and/or smaller. Other files pass by.",
       glyph="▣", params=[_p("fmt", "Save as", "choice", "webp", ["same", "png", "jpg", "webp", "bmp", "gif"]),
                          _p("side", "Longest side (pixels, 0 = keep)", "number", 0),
                          _p("quality", "Quality (1-100)", "number", 85),
                          _p("dest", "Save in (empty = next to the original)", "folder", "")])
def b_img(ctx, items, p):
    from PIL import Image
    out = []
    side, quality = as_int(p.get("side")), max(1, min(100, as_int(p.get("quality"), 85)))
    fmt = str(p.get("fmt") or "same")
    for f in files_of(items):
        ctx.check()
        ext = os.path.splitext(f)[1].lstrip(".").lower()
        if ext not in IMG_EXTS:
            continue
        out_ext = IMG_FORMATS[fmt][1] if fmt in IMG_FORMATS else "." + ext
        folder = Path(str(p.get("dest") or "").strip() or os.path.dirname(f))
        target = Path(f) if (fmt == "same" and not side and folder == Path(f).parent) else unique_path(folder, Path(f).stem + out_ext)
        ctx.done(f"convert {os.path.basename(f)} -> {target.name}" + (f" (longest side {side})" if side else ""))
        if ctx.dry:
            out.append(f)
            continue
        with Image.open(f) as im:
            im.load()
            if side and max(im.size) > side:
                k = side / max(im.size)
                im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
            pil = IMG_FORMATS[fmt][0] if fmt in IMG_FORMATS else (im.format or "PNG")
            if pil == "JPEG" and im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                bg = Image.new("RGB", im.size, (255, 255, 255))
                bg.paste(im, mask=im.getchannel("A"))
                im = bg
            elif pil in ("JPEG", "BMP") and im.mode != "RGB":
                im = im.convert("RGB")
            folder.mkdir(parents=True, exist_ok=True)
            kw = {"quality": quality} if pil in ("JPEG", "WEBP") else {}
            tmp = target.with_name(target.name + ".part")
            im.save(str(tmp), pil, **kw)
        os.replace(str(tmp), str(target))
        out.append(str(target))
    return out


# ---------- safety
@block("scan", "Scan with Malware Checker", "Safety",
       "Checks every file. Clean files leave on the first exit, anything suspicious on the second.", outs=("clean", "flagged"),
       glyph="🛡", params=[_p("quarantine", "Move flagged files to quarantine", "bool", True)])
def b_scan(ctx, items, p):
    from toolbox_app import malware_engine as me
    scan = ctx.hooks.get("scan") or me.scan_file
    clean, flagged = [], []
    for f in files_of(items):
        ctx.check()
        if ctx.dry:
            ctx.log(f"[dry run] would scan {os.path.basename(f)}")
            clean.append(f)
            continue
        res = scan(f)
        verdict = res.get("verdict")
        if verdict == me.CLEAN:
            clean.append(f)
            ctx.log(f"clean: {os.path.basename(f)}")
            continue
        flagged.append(f)
        ctx.log(f"{res.get('label') or verdict}: {os.path.basename(f)} - {res.get('reason', '')}")
        if p.get("quarantine"):
            try:
                from toolbox_app import quarantine_engine as qe
                if qe.detected(verdict):
                    qe.quarantine(res, source="workflow")
                    flagged.remove(f)
                    ctx.log("   moved to quarantine")
            except Exception as exc:                                # noqa: BLE001
                ctx.log(f"   could not quarantine it: {exc}")
    return {"clean": clean, "flagged": flagged}


# ---------- Toolbox's own tools as blocks
VIDEO_EXTS = tuple("." + e for e in "mp4 mkv avi mov wmv webm flv m4v mpg mpeg ts 3gp".split())


def _folder_for(p, f):
    d = str(p.get("dest") or "").strip()
    return Path(d) if d else Path(f).parent


@block("convert", "Convert files", "Tools", "Converts every file to another format with the Toolbox converter (pictures, "
       "videos, sound, documents ...). Files it can't convert are skipped.", glyph="\u21c4", needs=["fmt"],
       params=[_p("fmt", "Convert to", "text", "png", hint="a file type, e.g. mp4, mp3, png, pdf, docx"),
               _p("dest", "Save into", "folder", "", hint="empty = next to the file"),
               _p("quality", "Quality", "choice", "Balanced", ["High", "Balanced", "Small"])])
def b_convert(ctx, items, p):
    from toolbox_app import convert_engine as ce
    fmt = str(p.get("fmt") or "").strip().lstrip(".").lower()
    out = []
    for f in files_of(items):
        ctx.check()
        try:
            if ctx.dry:
                if (ce.norm(os.path.splitext(f)[1]), ce.norm_out(fmt)) not in ce.ROUTES:
                    raise ce.ConvertError("can't convert " + os.path.splitext(f)[1] + " files to ." + fmt)
                ctx.done(f"convert {os.path.basename(f)} to .{fmt}")
                out.append(f)
                continue
            made, _note = ce.convert(f, fmt, _folder_for(p, f), {"quality": str(p.get("quality") or "Balanced")}, ctx.cancel)
        except ce.Cancelled:
            raise Stop()
        except ce.ConvertError as exc:
            ctx.log(f"  skipped {os.path.basename(f)}: {exc}")
            continue
        for m in made:
            ctx.done(f"convert {os.path.basename(f)} -> {m.name}")
            out.append(str(m))
    return out


@block("compress", "Compress losslessly", "Tools", "Makes pictures, GIFs and MP4 videos smaller without losing quality "
       "(the Toolbox lossless compressor). The smaller copy is saved as name_min.", glyph="\u21e5",
       params=[_p("dest", "Save into", "folder", "", hint="empty = next to the file, as name_min"),
               _p("effort", "Effort", "choice", "Balanced", ["Quick", "Balanced", "Maximum"])])
def b_compress(ctx, items, p):
    from toolbox_app import compress_engine as ce
    effort = {"Quick": "quick", "Balanced": "balanced", "Maximum": "max"}.get(str(p.get("effort")), "balanced")
    where = "folder" if str(p.get("dest") or "").strip() else "suffix"
    out = []
    for f in files_of(items):
        ctx.check()
        ext = os.path.splitext(f)[1].lower()
        if ext not in ce.PIC_EXTS and ext not in ce.MEDIA_EXTS:
            ctx.log(f"  skipped {os.path.basename(f)}: this kind of file isn't compressed here")
            continue
        if ctx.dry:
            ctx.done(f"compress {os.path.basename(f)}")
            out.append(f)
            continue
        try:
            opts = {"where": where, "out_dir": str(p.get("dest") or "").strip() or None, "effort": effort,
                    "cancel": ctx.cancel}
            res = ce.compress_picture(f, where=where, out_dir=opts["out_dir"], effort=effort) \
                if ext in ce.PIC_EXTS else ce.compress_media(f, **opts)
        except core.Cancelled:
            raise Stop()
        except ce.CompressError as exc:
            ctx.log(f"  skipped {os.path.basename(f)}: {exc}")
            continue
        dst = res.get("dst") if isinstance(res, dict) else None
        ctx.done(f"compress {os.path.basename(f)}" + (f" -> {Path(str(dst)).name}" if dst else " (nothing to gain)"))
        out.append(str(dst) if dst and os.path.exists(str(dst)) else f)
    return out


@block("upscale", "Upscale pictures", "Tools", "Makes pictures bigger (2x or 4x). Uses the AI engine when it is installed, "
       "otherwise the classic method.", glyph="\u2922",
       params=[_p("scale", "Make it", "choice", "2x", ["2x", "4x"]),
               _p("dest", "Save into", "folder", "", hint="empty = next to the file, as name_x2"),
               _p("ai", "Use the AI engine when installed", "bool", True)])
def b_upscale(ctx, items, p):
    from toolbox_app import upscale_engine as ue
    scale = 4 if str(p.get("scale")) == "4x" else 2
    exe = ue.find_engine() if p.get("ai", True) else None
    out = []
    for f in files_of(items):
        ctx.check()
        if os.path.splitext(f)[1].lower() not in ue.READ_EXTS:
            ctx.log(f"  skipped {os.path.basename(f)}: not a picture")
            continue
        dst = unique_path(_folder_for(p, f), f"{Path(f).stem}_x{scale}.png")
        ctx.done(f"upscale {os.path.basename(f)} -> {dst.name}")
        if ctx.dry:
            out.append(f)
            continue
        try:
            ue.upscale_file(f, dst, mode="ai" if exe else "classic", exe=exe, scale=scale, fmt="PNG", cancel=ctx.cancel)
        except ue.UpscaleError as exc:
            ctx.log(f"  skipped {os.path.basename(f)}: {exc}")
            continue
        except core.Cancelled:
            raise Stop()
        out.append(str(dst))
    return out


@block("sheet", "Video contact sheet", "Tools", "Makes one picture of screenshots from each video, with the details on top.",
       glyph="\u25a6", params=[_p("count", "Pictures", "number", 20), _p("dest", "Save into", "folder", "",
                                                                          hint="empty = next to the video")])
def b_sheet(ctx, items, p):
    from toolbox_app import contactsheet_engine as ce
    ffmpeg = core.find_ffmpeg()
    out = []
    for f in files_of(items):
        ctx.check()
        if os.path.splitext(f)[1].lower() not in VIDEO_EXTS:
            ctx.log(f"  skipped {os.path.basename(f)}: not a video")
            continue
        dst = unique_path(_folder_for(p, f), f"{Path(f).stem} contact sheet.png")
        ctx.done(f"make a contact sheet of {os.path.basename(f)} -> {dst.name}")
        if ctx.dry:
            out.append(f)
            continue
        if not ffmpeg:
            raise ValueError("ffmpeg was not found, so videos can't be read.")
        try:
            sheet, _info, _times = ce.build(ffmpeg, f, {"count": max(1, min(100, as_int(p.get("count"), 20)))},
                                            cancelled=ctx.cancel.is_set)
            dst.parent.mkdir(parents=True, exist_ok=True)
            ce.save_sheet(sheet, str(dst))
        except ce.Cancelled:
            raise Stop()
        except ce.SheetError as exc:
            ctx.log(f"  skipped {os.path.basename(f)}: {exc}")
            continue
        out.append(str(dst))
    return out


def _cipher_names():
    from toolbox_app import decrypt_engine as de
    return [c.name for c in de.CIPHERS]


@block("decode", "Decode or encode text files", "Tools", "Runs text files through a cipher or encoding from the Toolbox "
       "Decryptor (Caesar, ROT13, Base64, Morse ...). The result is saved as a new .txt file.", glyph="\U0001f513",
       params=[_p("cipher", "Cipher", "choice", "Base64", _cipher_names()),
               _p("mode", "Direction", "choice", "Decode", ["Decode", "Encode"]),
               _p("setting", "Key or shift (if the cipher needs one)", "text", ""),
               _p("dest", "Save into", "folder", "", hint="empty = next to the file")])
def b_decode(ctx, items, p):
    from toolbox_app import decrypt_engine as de
    cipher = de.cipher_by_name(str(p.get("cipher")))
    if cipher is None:
        raise ValueError("Pick a cipher.")
    decode = str(p.get("mode")) != "Encode"
    given = {cipher.params[0][0]: str(p.get("setting")).strip()} if cipher.params and str(p.get("setting") or "").strip() else {}
    out = []
    for f in files_of(items):
        ctx.check()
        if os.path.getsize(f) > 5 * 1048576:
            ctx.log(f"  skipped {os.path.basename(f)}: too big for a text cipher")
            continue
        dst = unique_path(_folder_for(p, f), f"{Path(f).stem} ({'decoded' if decode else 'encoded'}).txt")
        ctx.done(f"{'decode' if decode else 'encode'} {os.path.basename(f)} with {cipher.name} -> {dst.name}")
        if ctx.dry:
            out.append(f)
            continue
        text = Path(f).read_text(encoding="utf-8", errors="replace")
        try:
            result = de.run(cipher, text, decode, given)
        except de.DecryptError as exc:
            ctx.log(f"  skipped {os.path.basename(f)}: {exc}")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(result, encoding="utf-8")
        out.append(str(dst))
    return out


# ---------- actions
OPEN_TOOLS = [("Video trimmer", "Video trimmer"), ("MP3 Player", "MP3 Player"), ("Soundboard", "Soundboard"),
              ("Paint", "Paint"), ("Compress", "AI Upscaler#compress"), ("Malware Checker", "Malware Checker")]


@block("open", "Open in a Toolbox tool", "Actions", "Sends the files to another Toolbox tool (e.g. the video trimmer).",
       glyph="⇱", params=[_p("tool", "Tool", "choice", "Video trimmer", [n for n, _i in OPEN_TOOLS]),
                          _p("first", "Only the first file", "bool", True)])
def b_open(ctx, items, p):
    eid = dict(OPEN_TOOLS).get(str(p.get("tool")), "Paint")
    files = files_of(items)[: 1 if p.get("first") else 10]
    for f in files:
        ctx.done(f"open {os.path.basename(f)} in {p.get('tool')}")
        if not ctx.dry and ctx.hooks.get("open_tool"):
            ctx.hooks["open_tool"](eid, f)
    return list(items)


@block("run", "Run a program", "Actions", "Starts a program. {file} is replaced by each file's path.", glyph="⚙",
       needs=["command"],
       params=[_p("command", "Command", "text", "", hint='e.g. notepad.exe "{file}"'),
               _p("each", "Once for every file", "bool", True), _p("wait", "Wait until it finishes", "bool", True)])
def b_run(ctx, items, p):
    cmd = str(p.get("command") or "").strip()
    if not cmd:
        raise ValueError("No command typed.")
    files = files_of(items)
    jobs = [fill(cmd, f) for f in files] if (p.get("each") and "{file}" in cmd and files) else [cmd.replace("{file}", " ".join(f'"{f}"' for f in files))]
    for job in jobs:
        ctx.check()
        ctx.done(f"run {job}")
        if ctx.dry:
            continue
        proc = subprocess.Popen(job, shell=True)
        if p.get("wait"):
            while proc.poll() is None:
                ctx.check()
                time.sleep(0.2)
    return list(items)


@block("notify", "Show a notification", "Actions", "A Windows notification. {count} = number of files.", glyph="🔔",
       params=[_p("title", "Title", "text", "Workflow"), _p("text", "Text", "text", "{count} file(s) done"),
               _p("skip_empty", "Skip when there are no files", "bool", False)])
def b_notify(ctx, items, p):
    files = files_of(items)
    if p.get("skip_empty") and not files:
        return list(items)
    title = fill(p.get("title") or "Workflow", files[0] if files else "", extra={"count": len(files)})
    text = fill(p.get("text") or "", files[0] if files else "", extra={"count": len(files)})
    ctx.done(f"show notification: {title} - {text}")
    if not ctx.dry and ctx.hooks.get("notify"):
        ctx.hooks["notify"](title, text)
    return list(items)


@block("logfile", "Write a list to a text file", "Actions", "Adds the file names to a text file.", glyph="☰", needs=["path"],
       params=[_p("path", "Text file", "text", ""), _p("full", "Full paths", "bool", False)])
def b_logfile(ctx, items, p):
    path = str(p.get("path") or "").strip()
    if not path:
        raise ValueError("No text file chosen.")
    lines = [str(i) if p.get("full") else os.path.basename(str(i)) for i in items]
    ctx.done(f"write {len(lines)} line(s) to {path}")
    if not ctx.dry and lines:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    return list(items)


@block("wait", "Wait", "Actions", "Pauses the workflow for some seconds.", glyph="⏳", params=[_p("seconds", "Seconds", "number", 5)])
def b_wait(ctx, items, p):
    end = time.time() + min(3600, max(0, as_float(p.get("seconds"), 5)))
    ctx.log(("[dry run] would wait " if ctx.dry else "waiting ") + f"{as_float(p.get('seconds'), 5):g} s")
    while not ctx.dry and time.time() < end:
        ctx.check()
        time.sleep(min(0.2, max(0.0, end - time.time())))
    return list(items)


@block("limit", "Take the first few", "Filter", "Keeps only the first N files (newest first if you like).", glyph="⌗",
       outs=("match", "other"), params=[_p("n", "How many", "number", 5), _p("newest", "Newest first", "bool", True)])
def b_limit(ctx, items, p):
    files = files_of(items)
    if p.get("newest", True):
        files.sort(key=lambda f: os.path.getmtime(f), reverse=True)
    n = max(0, as_int(p.get("n"), 5))
    return {"match": files[:n], "other": files[n:]}


# ------------------------------------------------------------------------------ the graph
def new_id(prefix="n"):
    return prefix + uuid.uuid4().hex[:8]


def default_params(bid):
    return {p["key"]: copy.deepcopy(p["default"]) for p in BLOCKS[bid]["params"]}


def new_node(bid, x=0.0, y=0.0):
    if bid not in BLOCKS:
        raise KeyError(bid)
    return {"id": new_id(), "type": bid, "x": float(x), "y": float(y), "params": default_params(bid)}


def new_workflow(name="New workflow"):
    start = new_node("start", 60, 120)
    return {"id": new_id("w"), "name": name, "enabled": True, "published": False, "nodes": [start], "edges": [],
            "last_run": None}


def node_of(wf, nid):
    return next((n for n in wf["nodes"] if n["id"] == nid), None)


def outs_of(node):
    return BLOCKS[node["type"]]["outs"] if node["type"] in BLOCKS else ["out"]


def add_edge(wf, src, port, dst):
    """Connect `src`'s exit `port` to `dst`. Returns an error text, or None when it worked."""
    a, b = node_of(wf, src), node_of(wf, dst)
    if a is None or b is None:
        return "That block is not there."
    if src == dst:
        return "A block can't connect to itself."
    if BLOCKS[b["type"]]["trigger"]:
        return "Start blocks have no entrance - they only start a workflow."
    if port not in outs_of(a):
        return "That exit does not exist."
    if any(e["from"] == src and e["port"] == port and e["to"] == dst for e in wf["edges"]):
        return "They are connected already."
    if _reaches(wf, dst, src):
        return "That would make a circle (the workflow would never end)."
    wf["edges"].append({"from": src, "port": port, "to": dst})
    return None


def _reaches(wf, a, b):
    seen, todo = set(), [a]
    while todo:
        cur = todo.pop()
        if cur == b:
            return True
        if cur in seen:
            continue
        seen.add(cur)
        todo += [e["to"] for e in wf["edges"] if e["from"] == cur]
    return False


def remove_node(wf, nid):
    wf["nodes"] = [n for n in wf["nodes"] if n["id"] != nid]
    wf["edges"] = [e for e in wf["edges"] if nid not in (e["from"], e["to"])]


def insert_on_edge(wf, edge, bid, x, y):
    """Put a new block in the middle of a connection."""
    node = new_node(bid, x, y)
    wf["nodes"].append(node)
    wf["edges"].remove(edge)
    wf["edges"].append({"from": edge["from"], "port": edge["port"], "to": node["id"]})
    wf["edges"].append({"from": node["id"], "port": outs_of(node)[0], "to": edge["to"]})
    return node


def problems(wf):
    """Things that stop the workflow from working: a list of (node id or None, text)."""
    out = []
    nodes = wf.get("nodes", [])
    if len(nodes) > MAX_NODES:
        out.append((None, f"Too many blocks (at most {MAX_NODES})."))
    if not any(BLOCKS.get(n["type"], {}).get("trigger") for n in nodes):
        out.append((None, "The workflow needs a Start block."))
    for n in nodes:
        b = BLOCKS.get(n["type"])
        if b is None:
            out.append((n["id"], "Unknown block."))
            continue
        for key in b["needs"]:
            v = n["params"].get(key)
            if v in (None, "", []):
                label = next((p["label"] for p in b["params"] if p["key"] == key), key)
                out.append((n["id"], f"{b['name']}: fill in \"{label}\"."))
        if not b["trigger"] and not any(e["to"] == n["id"] for e in wf["edges"]):
            out.append((n["id"], f"{b['name']} is not connected to anything before it."))
    return out


def summary(node):
    """One short line for the block on the canvas."""
    b = BLOCKS.get(node["type"])
    if b is None:
        return "unknown block"
    p = node.get("params", {})
    t = node["type"]
    if t in ("folder", "watch"):
        return os.path.basename(str(p.get("folder", "")).rstrip("\\/")) or "choose a folder"
    if t == "pick":
        n = len(p.get("files") or [])
        return f"{n} file(s)" if n else "choose files"
    if t in ("f_ext",):
        return str(p.get("exts") or "set the types")
    if t == "f_name":
        return f"contains \"{p.get('text', '')}\"" if p.get("text") else "set a word"
    if t in ("move", "copy", "sort", "zip"):
        return "-> " + (os.path.basename(str(p.get("dest", "")).rstrip("\\/")) or "choose a folder")
    if t == "rename":
        return str(p.get("pattern", ""))
    if t == "img":
        return f"to {p.get('fmt', 'same')}" + (f", {p.get('side')} px" if as_int(p.get("side")) else "")
    if t == "every":
        return f"every {as_float(p.get('minutes'), 60):g} min"
    if t == "at_time":
        return f"{p.get('time', '')} - {str(p.get('days', 'Every day')).lower()}"
    if t in ("convert", "decode"):
        return str(p.get("fmt") or p.get("cipher") or "")
    if t == "upscale":
        return str(p.get("scale", ""))
    if t == "open":
        return str(p.get("tool", ""))
    if t == "run":
        return str(p.get("command") or "type a command")[:30]
    if t == "notify":
        return str(p.get("title", ""))
    if t == "wait":
        return f"{as_float(p.get('seconds'), 5):g} s"
    if t == "scan":
        return "quarantine on" if p.get("quarantine") else "just report"
    if t == "start":
        return "press Run to begin"
    return b["desc"]


# ------------------------------------------------------------------------------ running
def run(wf, dry=False, log=None, cancel=None, hooks=None, on_status=None, start_node=None, start_items=None):
    """Run a workflow. Returns {"ok", "ran", "errors", "changes", "files", "seconds"}.
    start_node/start_items: begin only at that Start block and give it these files (used by folder watching)."""
    t0 = time.time()
    ctx = Ctx(dry=dry, log=log, cancel=cancel, hooks=hooks)
    status = on_status or (lambda nid, state: None)
    bad = problems(wf)
    if bad:
        for _nid, text in bad:
            ctx.log("Problem: " + text)
        return {"ok": False, "ran": 0, "errors": len(bad), "changes": 0, "files": 0, "seconds": 0.0}
    nodes = {n["id"]: n for n in wf["nodes"]}
    incoming = {nid: [] for nid in nodes}
    for e in wf["edges"]:
        if e["from"] in nodes and e["to"] in nodes:
            incoming[e["to"]].append(e)
    starts = [start_node] if start_node else [n["id"] for n in wf["nodes"] if BLOCKS[n["type"]]["trigger"]]
    ctx.state["manual"] = start_node is None
    # which blocks are reachable from the chosen starts
    live = set()
    todo = list(starts)
    while todo:
        cur = todo.pop()
        if cur in live:
            continue
        live.add(cur)
        todo += [e["to"] for e in wf["edges"] if e["from"] == cur]
    order, indeg = [], {nid: len([e for e in incoming[nid] if e["from"] in live]) for nid in live}
    ready = [nid for nid in live if indeg[nid] == 0]
    while ready:
        ready.sort(key=lambda i: (nodes[i]["x"], nodes[i]["y"]))
        cur = ready.pop(0)
        order.append(cur)
        for e in wf["edges"]:
            if e["from"] == cur and e["to"] in live:
                indeg[e["to"]] -= 1
                if indeg[e["to"]] == 0:
                    ready.append(e["to"])
    results, ran, errors, last = {}, 0, 0, []
    try:
        for nid in order:
            ctx.check()
            node, b = nodes[nid], BLOCKS[nodes[nid]["type"]]
            if b["trigger"]:
                items = list(start_items or []) if nid == start_node else []
            else:
                items, seen = [], set()
                for e in incoming[nid]:
                    for f in results.get((e["from"], e["port"]), []):
                        if f not in seen:
                            seen.add(f)
                            items.append(f)
            status(nid, "running")
            ctx.log(f"> {b['name']} ({len(items)} file{'s' if len(items) != 1 else ''} in)")
            try:
                got = b["fn"](ctx, items, node["params"])
            except Stop:
                raise
            except Exception as exc:                                    # noqa: BLE001 - one broken block must not crash the app
                errors += 1
                status(nid, "error")
                ctx.log(f"  Problem: {exc}")
                got = {p: [] for p in b["outs"]}
            else:
                status(nid, "done")
            ran += 1
            if not isinstance(got, dict):
                got = {b["outs"][0]: list(got or [])}
            for port in b["outs"]:
                results[(nid, port)] = list(got.get(port, []))
            last = results[(nid, b["outs"][0])]
    except Stop:
        ctx.log("Stopped.")
        return {"ok": False, "ran": ran, "errors": errors, "changes": ctx.changes, "files": len(last), "seconds": time.time() - t0,
                "stopped": True}
    ctx.log(f"Done: {ran} block(s), {ctx.changes} change(s)" + (f", {errors} problem(s)" if errors else "") + ".")
    return {"ok": errors == 0, "ran": ran, "errors": errors, "changes": ctx.changes, "files": len(last),
            "seconds": time.time() - t0}


# ------------------------------------------------------------------------------ watching folders / timers
class Watch:
    """Finds new, finished files in a folder: a file counts as new when it was not there at the start and has stopped
    growing between two looks."""

    def __init__(self, folder, pattern="*"):
        self.folder, self.pattern = folder, pattern
        self.seen, self.sizes, self.started = set(), {}, False

    def _list(self):
        try:
            pats = [x.strip().lower() for x in str(self.pattern or "*").split(";") if x.strip()] or ["*"]
            return [os.path.join(self.folder, n) for n in os.listdir(self.folder)
                    if os.path.isfile(os.path.join(self.folder, n)) and any(fnmatch.fnmatch(n.lower(), pt) for pt in pats)]
        except OSError:
            return []

    def poll(self):
        files = self._list()
        if not self.started:                                     # what is already there is not "new"
            self.started = True
            self.seen = set(files)
            return []
        ready = []
        for f in files:
            if f in self.seen:
                continue
            try:
                size = os.path.getsize(f)
            except OSError:
                continue
            if size > 0 and self.sizes.get(f) == size:
                ready.append(f)
                self.seen.add(f)
                self.sizes.pop(f, None)
            else:
                self.sizes[f] = size
        self.seen &= set(files) | set(ready)
        return ready


# ------------------------------------------------------------------------------ storage
LOCK = threading.RLock()


def store_path():
    return core.DATA_DIR / "workflows.json"


def clean(wf):
    """A workflow read from disk, made safe (unknown blocks are kept so nothing is lost, but they can't run)."""
    if not isinstance(wf, dict):
        return None
    nodes = []
    for n in wf.get("nodes", []) if isinstance(wf.get("nodes"), list) else []:
        if not isinstance(n, dict) or not n.get("id") or not n.get("type"):
            continue
        params = n.get("params") if isinstance(n.get("params"), dict) else {}
        base = default_params(n["type"]) if n["type"] in BLOCKS else {}
        base.update(params)
        nodes.append({"id": str(n["id"]), "type": str(n["type"]), "x": as_float(n.get("x")), "y": as_float(n.get("y")), "params": base})
    ids = {n["id"] for n in nodes}
    edges = [{"from": str(e["from"]), "port": str(e.get("port", "out")), "to": str(e["to"])}
             for e in (wf.get("edges") if isinstance(wf.get("edges"), list) else [])
             if isinstance(e, dict) and str(e.get("from")) in ids and str(e.get("to")) in ids]
    return {"id": str(wf.get("id") or new_id("w")), "name": str(wf.get("name") or "Workflow")[:60],
            "enabled": bool(wf.get("enabled", True)), "published": bool(wf.get("published", False)), "nodes": nodes, "edges": edges,
            "last_run": wf.get("last_run") if isinstance(wf.get("last_run"), dict) else None}


def load_all():
    with LOCK:
        try:
            data = json.loads(store_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = []
    items = data.get("workflows") if isinstance(data, dict) else data
    return [w for w in (clean(x) for x in (items if isinstance(items, list) else [])) if w]


def save_all(workflows):
    with LOCK:
        try:
            core.DATA_DIR.mkdir(parents=True, exist_ok=True)
            tmp = store_path().with_suffix(".tmp")
            tmp.write_text(json.dumps({"workflows": workflows}, indent=1), encoding="utf-8")
            os.replace(tmp, store_path())
            return True
        except OSError:
            return False


def save_one(wf):
    """Write one workflow into the file (replacing the one with the same id)."""
    with LOCK:
        items = load_all()
        for i, w in enumerate(items):
            if w["id"] == wf["id"]:
                items[i] = wf
                break
        else:
            items.append(wf)
        return save_all(items)


def delete_one(wid):
    with LOCK:
        return save_all([w for w in load_all() if w["id"] != wid])


# ------------------------------------------------------------------------------ ready-made workflows
def _chain(name, steps, published=False):
    """steps: [(block id, params dict)] connected one after the other (first = start)."""
    wf = new_workflow(name)
    wf["nodes"] = []
    prev = None
    for i, (bid, params) in enumerate(steps):
        n = new_node(bid, 60 + i * 250, 140)
        n["params"].update(params)
        wf["nodes"].append(n)
        if prev is not None:
            wf["edges"].append({"from": prev["id"], "port": outs_of(prev)[0], "to": n["id"]})
        prev = n
    return wf


def templates():
    """name -> function that builds a fresh copy."""
    def tidy():
        wf = _chain("Tidy a folder", [("folder", {"folder": "", "pattern": "*"}), ("sort", {"dest": ""}),
                                      ("notify", {"title": "Tidied", "text": "Sorted {count} file(s)"})])
        return wf

    def webp():
        return _chain("Pictures to WebP", [("folder", {"folder": "", "pattern": "*.png;*.jpg;*.jpeg"}),
                                            ("img", {"fmt": "webp", "side": 0, "quality": 85}),
                                            ("notify", {"title": "Converted", "text": "{count} picture(s) converted"})])

    def safe_downloads():
        wf = _chain("Safe new downloads", [("watch", {"folder": "", "pattern": "*"}), ("scan", {"quarantine": True})])
        scan = wf["nodes"][1]
        sort = new_node("sort", 60 + 2 * 250, 100)
        note = new_node("notify", 60 + 3 * 250, 100)
        note["params"].update({"title": "New download is safe", "text": "{count} file(s) sorted"})
        wf["nodes"] += [sort, note]
        wf["edges"] += [{"from": scan["id"], "port": "clean", "to": sort["id"]},
                        {"from": sort["id"], "port": "out", "to": note["id"]}]
        return wf

    def zip_old():
        return _chain("Zip old files", [("folder", {"folder": "", "pattern": "*"}), ("f_age", {"mode": "older than", "days": 90}),
                                         ("zip", {"dest": "", "name": "old_files_{date}"})])
    return {"Tidy a folder": tidy, "Pictures to WebP": webp, "Safe new downloads": safe_downloads, "Zip old files": zip_old}


# ------------------------------------------------------------------------------ what the last run did (kept apart from the workflows,
# so a background run never overwrites something you are editing)
def runs_path():
    return core.DATA_DIR / "workflow_runs.json"


def load_runs():
    with LOCK:
        try:
            data = json.loads(runs_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return data if isinstance(data, dict) else {}


def save_run(wid, info):
    with LOCK:
        data = load_runs()
        data[wid] = info
        for stale in [k for k in data if k not in {w["id"] for w in load_all()} and k != wid]:
            data.pop(stale, None)
        try:
            core.DATA_DIR.mkdir(parents=True, exist_ok=True)
            tmp = runs_path().with_suffix(".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp, runs_path())
        except OSError:
            pass
