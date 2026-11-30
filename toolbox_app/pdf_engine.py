"""PDF editing - the engine behind the PDF editor.  No windows in here, so it can be tested on its own.

All positions you pass in are in *display space*: points (1/72 inch) on the page the way it is shown, with the
page's own rotation already applied, origin top-left.  The engine converts them for rotated pages.

Every change takes a snapshot first, so Undo / Redo work for everything (and a change that fails halfway leaves
the document exactly as it was).  The file is read into memory, so the original is never locked and is only
touched when you save.
"""
import io
import os
import re
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from toolbox_app.core import lazy_import

pymupdf = lazy_import("pymupdf", required=True)

PEN_COLORS = {"black": (0, 0, 0), "red": (0.85, 0.1, 0.1), "blue": (0.1, 0.3, 0.85), "green": (0.1, 0.55, 0.25),
              "yellow": (1.0, 0.9, 0.1), "orange": (1.0, 0.55, 0.0), "white": (1, 1, 1)}
FONT_FAMILIES = [("helv", "Sans-serif (Helvetica)"), ("tiro", "Serif (Times)"), ("cour", "Monospace (Courier)"),
                 ("unicode", "Any language (Arial)")]
UNDO_BYTES = 400 * 1024 * 1024          # snapshots older than this much memory are dropped
UNDO_STEPS = 60
MARKUPS = ("highlight", "underline", "strikeout", "squiggly")
SHAPES = ("rect", "ellipse", "line", "arrow")


class PdfError(Exception):
    """A problem with a message that is fine to show to the user."""


class NeedPassword(PdfError):
    pass


def rgb(color):
    """'#rrggbb' or (r, g, b) in 0-255 or 0-1 -> (r, g, b) floats 0-1."""
    if isinstance(color, str):
        c = color.lstrip("#")
        if c in PEN_COLORS:
            return PEN_COLORS[c]
        if len(c) == 6:
            return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
        raise PdfError("That isn't a colour.")
    r, g, b = color
    return (r / 255, g / 255, b / 255) if max(r, g, b) > 1 else (r, g, b)


def parse_ranges(text, count):
    """'1-3, 5, 8-' (1-based) -> sorted unique zero-based page numbers.  Raises PdfError with a friendly message."""
    text = (text or "").strip()
    if not text:
        raise PdfError("Type the pages you want, like 1-3, 5, 8-")
    out = []
    for part in re.split(r"[,\s;]+", text):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)", part)
        if m and (m.group(1) or m.group(2)):
            a = int(m.group(1)) if m.group(1) else 1
            b = int(m.group(2)) if m.group(2) else count
        elif part.isdigit():
            a = b = int(part)
        else:
            raise PdfError(f"I don't understand \"{part}\". Use page numbers like 1-3, 5, 8-")
        if a < 1 or b < 1 or a > count or b > count:
            raise PdfError(f"This document has {count} page{'s' if count != 1 else ''}; \"{part}\" is outside that.")
        if a > b:
            a, b = b, a
        out.extend(range(a - 1, b))
    return sorted(set(out))


def unicode_font():
    """A regular / bold / italic / bold-italic font file that covers many languages, if this computer has one."""
    sets = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/ariali.ttf",
         "C:/Windows/Fonts/arialbi.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
         "/System/Library/Fonts/Supplemental/Arial Italic.ttf", "/System/Library/Fonts/Supplemental/Arial Bold Italic.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf"),
    ]
    for s in sets:
        if os.path.exists(s[0]):
            return [p if os.path.exists(p) else s[0] for p in s]
    return None


def base_font(family, bold=False, italic=False):
    """PDF base-14 font code: helv/hebo/heit/hebi, tiro/tibo/tiit/tibi, cour/cobo/coit/cobi."""
    family = {"helv": "he", "tiro": "ti", "cour": "co"}.get(family, "he")
    style = "bi" if bold and italic else "bo" if bold else "it" if italic else "ro"
    code = {"he": {"ro": "helv", "bo": "hebo", "it": "heit", "bi": "hebi"},
            "ti": {"ro": "tiro", "bo": "tibo", "it": "tiit", "bi": "tibi"},
            "co": {"ro": "cour", "bo": "cobo", "it": "coit", "bi": "cobi"}}
    return code[family][style]


def fits_latin(text):
    try:
        text.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


DOCUMENT_EXTS = (".epub", ".docx", ".doc", ".mobi", ".fb2", ".xps", ".cbz")     # other documents the editor turns into a PDF
WORD_EXTS = (".doc", ".docx")
SAVE_EXTS = (".pdf", ".docx", ".doc")                                    # what Save as offers
PAGE_W, PAGE_H, PAGE_MARGIN = 595, 842, 56                            # A4, in points


def docx_to_pdf_bytes(path):
    """A Word (.docx) file as PDF bytes: mammoth turns it into clean HTML (headings, lists, tables, pictures) and
    PyMuPDF lays that out on A4 pages."""
    try:
        import mammoth
    except ImportError:
        raise PdfError("Reading Word files needs the 'mammoth' package, which isn't installed.") from None
    archive = pymupdf.Archive()
    count = [0]

    def keep(image):
        ext = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/bmp": "bmp"}.get(
            image.content_type, "png")
        with image.open() as fh:
            data = fh.read()
        if image.content_type not in ("image/png", "image/jpeg", "image/gif", "image/bmp"):
            try:                                         # e.g. EMF/WMF/TIFF: a PNG copy if PIL can read it
                im = Image.open(io.BytesIO(data))
                buf = io.BytesIO()
                im.convert("RGBA").save(buf, "PNG")
                data = buf.getvalue()
            except Exception:                            # noqa: BLE001
                return {"src": ""}
        count[0] += 1
        name = f"img{count[0]}.{ext}"
        archive.add(data, name)
        return {"src": name}
    try:
        with open(path, "rb") as fh:
            result = mammoth.convert_to_html(fh, convert_image=mammoth.images.img_element(keep))
    except Exception as exc:                             # noqa: BLE001
        raise PdfError(f"I couldn't read that Word file ({exc}).") from None
    return html_to_pdf_bytes(f"<html><body>{result.value or '<p></p>'}</body></html>", archive)


def html_to_pdf_bytes(html, archive=None):
    """HTML laid out on A4 pages as PDF bytes."""
    css = ("body{font-family:sans-serif;font-size:11pt;line-height:1.3} h1{font-size:20pt} h2{font-size:16pt} "
           "h3{font-size:13pt} table{border-collapse:collapse} td,th{border:1px solid #888;padding:3px} p{margin:0 0 7pt 0}")
    story = pymupdf.Story(html=html, user_css=css, archive=archive or pymupdf.Archive())
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    media = pymupdf.Rect(0, 0, PAGE_W, PAGE_H)
    where = media + (PAGE_MARGIN, PAGE_MARGIN, -PAGE_MARGIN, -PAGE_MARGIN)
    more = 1
    pages = 0
    while more and pages < 2000:
        dev = writer.begin_page(media)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
        pages += 1
    writer.close()
    return buf.getvalue()


def doc_to_pdf_bytes(path, notes=None):
    """An old Word (.doc) file as PDF bytes: converted to .docx by Word / LibreOffice when either is there (full layout),
    otherwise Toolbox reads the text itself (no pictures or layout). `notes` (a list) gets a line saying which happened."""
    from toolbox_app import word_engine as W
    work = Path(tempfile.mkdtemp(prefix="tbx_doc"))
    try:
        try:
            return docx_to_pdf_bytes(W.doc_to_docx(path, work))
        except (W.WordError, PdfError):
            pass
        try:
            data = html_to_pdf_bytes(W.doc_to_html(path))
        except W.WordError as exc:
            raise PdfError(str(exc)) from None
        except Exception as exc:                         # noqa: BLE001
            raise PdfError(f"I couldn't read that Word file ({exc}).") from None
        if notes is not None:
            notes.append("Shown as plain text - install Microsoft Word or LibreOffice (free) to see this old .doc file with its layout and pictures.")
        return data
    finally:
        shutil.rmtree(work, ignore_errors=True)


def document_to_pdf_bytes(path, notes=None):
    """EPUB (and MOBI, FB2, XPS, CBZ) as PDF bytes, and Word (.docx / .doc) files too."""
    path = Path(path)
    if path.suffix.lower() == ".docx":
        return docx_to_pdf_bytes(path)
    if path.suffix.lower() == ".doc":
        return doc_to_pdf_bytes(path, notes)
    try:
        doc = pymupdf.open(str(path))
        if getattr(doc, "is_reflowable", False):
            doc.layout(width=PAGE_W, height=PAGE_H, fontsize=11)         # A4 pages instead of a phone-sized one
        data = doc.convert_to_pdf()
        doc.close()
        return data
    except PdfError:
        raise
    except Exception:                                   # noqa: BLE001
        raise PdfError("I couldn't read that book. It may be damaged or protected (DRM).") from None


class Snapshot:
    __slots__ = ("data", "label")

    def __init__(self, data, label):
        self.data, self.label = data, label


class PdfDocument:
    def __init__(self):
        self.doc = None
        self.path = None
        self.password = ""
        self.undo_stack, self.redo_stack = [], []
        self.dirty = False
        self.new_password = None            # set by the user: the saved copy will be locked with it
        self.remove_password = False
        self.source = None                  # the EPUB / Word file this PDF was made from (it has no PDF path yet)
        self.notice = ""                    # something to tell the person after opening (e.g. "shown as plain text")

    # ------------------------------------------------------------------ opening / saving
    @classmethod
    def open(cls, path, password=""):
        self = cls()
        path = Path(path)
        if path.suffix.lower() in DOCUMENT_EXTS:        # a book or Word file: shown as a PDF made from it
            notes = []
            self._load(document_to_pdf_bytes(path, notes), "")
            self.source = path                          # (so "Save" asks where to put it, starting from its own name)
            self.notice = " ".join(notes)
            return self
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise PdfError(f"I can't read that file ({exc.strerror or exc}).") from None
        self._load(data, password)
        self.path = path
        return self

    def _load(self, data, password=""):
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception:                               # noqa: BLE001
            raise PdfError("That doesn't look like a PDF file, or it is damaged.") from None
        if not doc.is_pdf:
            raise PdfError("That isn't a PDF file.")
        if doc.needs_pass:
            if not password or not doc.authenticate(password):
                doc.close()
                raise NeedPassword("This PDF is protected with a password." if not password
                                   else "That password isn't right.")
            self.password = password
        if doc.page_count == 0:
            doc.close()
            raise PdfError("This PDF has no pages.")
        if self.doc is not None:
            self.doc.close()
        self.doc = doc

    def close(self):
        if self.doc is not None:
            self.doc.close()
            self.doc = None

    @property
    def suggested(self):
        """Where Save as should start for a document made from another file: a Word file keeps its own name and extension
        (.doc / .docx); a book becomes the same name with .pdf."""
        if not self.source:
            return None
        return self.source if self.source.suffix.lower() in WORD_EXTS else self.source.with_suffix(".pdf")

    @property
    def format(self):
        """'pdf', 'docx' or 'doc': what Save writes (from the file name it was opened from / saved to)."""
        ext = (self.path or self.suggested or Path("x.pdf")).suffix.lower().lstrip(".")
        return ext if ext in ("doc", "docx") else "pdf"

    @property
    def page_count(self):
        return self.doc.page_count

    def _snapshot_bytes(self):
        return self.doc.tobytes(garbage=0, deflate=False)

    def _restore(self, data):
        doc = pymupdf.open(stream=data, filetype="pdf")
        if doc.needs_pass:
            doc.authenticate(self.password)
        self.doc.close()
        self.doc = doc

    class _Edit:
        def __init__(self, owner, label):
            self.owner, self.label = owner, label

        def __enter__(self):
            self.snap = Snapshot(self.owner._snapshot_bytes(), self.label)
            return self.owner.doc

        def __exit__(self, exc_type, exc, tb):
            o = self.owner
            if exc_type is not None:
                try:
                    o._restore(self.snap.data)          # leave it exactly as it was
                except Exception:                       # noqa: BLE001
                    pass
                return False
            o.undo_stack.append(self.snap)
            o.redo_stack.clear()
            o.dirty = True
            o._trim()
            return False

    def edit(self, label="Change"):
        return self._Edit(self, label)

    def _trim(self):
        while len(self.undo_stack) > UNDO_STEPS or (
                len(self.undo_stack) > 3 and sum(len(s.data) for s in self.undo_stack) > UNDO_BYTES):
            self.undo_stack.pop(0)

    @property
    def can_undo(self):
        return bool(self.undo_stack)

    @property
    def can_redo(self):
        return bool(self.redo_stack)

    def undo(self):
        if not self.undo_stack:
            return None
        snap = self.undo_stack.pop()
        self.redo_stack.append(Snapshot(self._snapshot_bytes(), snap.label))
        self._restore(snap.data)
        self.dirty = True
        return snap.label

    def redo(self):
        if not self.redo_stack:
            return None
        snap = self.redo_stack.pop()
        self.undo_stack.append(Snapshot(self._snapshot_bytes(), snap.label))
        self._restore(snap.data)
        self.dirty = True
        return snap.label

    def save(self, path=None, optimize=True):
        """Write the document to `path` (default: where it came from).  Returns the size in bytes."""
        path = Path(path or self.path or "")
        if not str(path):
            raise PdfError("Choose where to save it first.")
        if path.suffix.lower() in WORD_EXTS:
            return self._save_word(path)
        kwargs = dict(garbage=3 if optimize else 0, deflate=optimize, clean=False)
        if self.new_password:
            kwargs.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=self.new_password,
                          owner_pw=self.new_password)
        elif self.password and not self.remove_password:
            kwargs.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=self.password, owner_pw=self.password)
        else:
            kwargs.update(encryption=pymupdf.PDF_ENCRYPT_NONE)
        try:
            data = self.doc.tobytes(**kwargs)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tbtmp")
            try:
                tmp.write_bytes(data)
                os.replace(tmp, path)
            finally:
                if tmp.exists():
                    tmp.unlink()
        except PdfError:
            raise
        except PermissionError:
            raise PdfError("I can't write there - is the file open in another program, or the folder protected?") from None
        except Exception as exc:                        # noqa: BLE001
            raise PdfError(f"Saving failed ({exc}).") from None
        self.path = path
        if self.new_password:
            self.password, self.new_password = self.new_password, None
        if self.remove_password:
            self.password, self.remove_password = "", False
        self.dirty = False
        return len(data)

    def _save_word(self, path):
        """Save as Word: .docx through pdf2docx, .doc through .docx and then Word / LibreOffice."""
        from toolbox_app import word_engine as W
        try:
            data = self.doc.tobytes(garbage=0, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE)
            if path.suffix.lower() == ".docx":
                W.pdf_bytes_to_docx(data, path)
            else:
                W.pdf_bytes_to_doc(data, path)
        except W.WordError as exc:
            raise PdfError(str(exc)) from None
        except PermissionError:
            raise PdfError("I can't write there - is the file open in another program, or the folder protected?") from None
        except PdfError:
            raise
        except Exception as exc:                        # noqa: BLE001
            raise PdfError(f"Saving as Word failed ({exc}).") from None
        self.path = path
        self.dirty = False
        return path.stat().st_size

    def set_password(self, password):
        """Lock the next save with this password ('' = no change)."""
        self.new_password = password or None
        self.remove_password = False
        self.dirty = True

    def clear_password(self):
        self.new_password, self.remove_password = None, True
        self.dirty = True

    @property
    def locked(self):
        return bool(self.new_password or (self.password and not self.remove_password))

    # ------------------------------------------------------------------ looking at pages
    def _page(self, index):
        if not 0 <= index < self.doc.page_count:
            raise PdfError("That page doesn't exist.")
        return self.doc[index]

    def page_size(self, index):
        r = self._page(index).rect
        return r.width, r.height

    def render(self, index, scale=1.0):
        """The page as a PIL image; scale 1.0 = 72 dpi."""
        page = self._page(index)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False, annots=True)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    def search(self, text, limit=500):
        """{page index: [display rect (x0, y0, x1, y1)]} for every match."""
        found, n = {}, 0
        text = (text or "").strip()
        if not text:
            return found
        for i in range(self.doc.page_count):
            page = self.doc[i]
            rects = page.search_for(text)
            if rects:
                found[i] = [tuple(r * page.rotation_matrix) for r in rects]
                n += len(rects)
                if n >= limit:
                    break
        return found

    def _unrot(self, page, rect):
        r = pymupdf.Rect(rect) * page.derotation_matrix
        r.normalize()
        return r

    def _unrot_pt(self, page, pt):
        return pymupdf.Point(pt) * page.derotation_matrix

    # ------------------------------------------------------------------ text on the page
    def line_at(self, index, point):
        """The existing line of text under `point`: {"text", "rect", "size", "color", "font", "bold", "italic", "family"}"""
        page = self._page(index)
        pt = self._unrot_pt(page, point)
        for block in page.get_text("dict")["blocks"]:
            if block.get("type") != 0:
                continue
            for line in block["lines"]:
                r = pymupdf.Rect(line["bbox"])
                r.x0 -= 1
                r.x1 += 1
                if not r.contains(pt) or not line["spans"]:
                    continue
                spans = [s for s in line["spans"] if s["text"]]
                if not spans:
                    continue
                rm = page.rotation_matrix
                d = pymupdf.Point(line.get("dir", (1, 0))) * pymupdf.Matrix(rm.a, rm.b, rm.c, rm.d, 0, 0)
                if abs(d.x) < 0.95:                     # sideways / upside-down text can't be edited in place
                    continue
                first = spans[0]
                name = first["font"].lower()
                flags = first["flags"]
                color = first["color"]
                family = "cour" if (flags & 8 or "cour" in name or "mono" in name) else \
                    "tiro" if (flags & 4 or "times" in name or "serif" in name and "sans" not in name) else "helv"
                return {"text": "".join(s["text"] for s in spans), "rect": tuple(pymupdf.Rect(line["bbox"]) * page.rotation_matrix),
                        "size": round(first["size"], 1), "color": ((color >> 16) & 255, (color >> 8) & 255, color & 255),
                        "font": first["font"], "bold": bool(flags & 16 or "bold" in name),
                        "italic": bool(flags & 2 or "italic" in name or "oblique" in name), "family": family,
                        }
        return None

    def _background(self, page, rect):
        """The colour behind some text: the most common colour just around the rectangle."""
        clip = pymupdf.Rect(rect)
        clip = pymupdf.Rect(clip.x0 - 3, clip.y0 - 3, clip.x1 + 3, clip.y1 + 3) & page.rect
        pix = page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=clip, alpha=False, annots=True)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        w, h = im.size
        ring = []
        px = im.load()
        for x in range(w):
            ring += [px[x, 0], px[x, h - 1]]
        for y in range(h):
            ring += [px[0, y], px[w - 1, y]]
        counts = {}
        for c in ring:
            key = tuple(v // 8 * 8 for v in c)
            counts[key] = counts.get(key, 0) + 1
        best = max(counts, key=counts.get)
        samples = [c for c in ring if tuple(v // 8 * 8 for v in c) == best]
        return tuple(sum(c[i] for c in samples) / len(samples) / 255 for i in range(3))

    def replace_line(self, index, line, new_text, size=None, color=None, family=None, bold=None, italic=None):
        """Replace the line of text `line` (from line_at) with new text.  The old text is really removed."""
        new_text = new_text.replace("\r", "")
        with self.edit("Edit text") as doc:
            page = doc[index]
            r = pymupdf.Rect(line["rect"]) * page.derotation_matrix
            r.normalize()
            bg = self._background(page, r)
            cut = pymupdf.Rect(r.x0 - 0.5, r.y0 + 0.6, r.x1 + 0.5, r.y1 - 0.6)
            page.add_redact_annot(cut, fill=bg)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            if new_text.strip():
                self._put_text(page, line["rect"], new_text, size or line["size"], color or line["color"],
                               family or line["family"], line["bold"] if bold is None else bold,
                               line["italic"] if italic is None else italic, wrap=False)

    def _font_for(self, page, family, bold, italic, text):
        """(fontname, fontfile) to draw `text` with."""
        if family == "unicode" or not fits_latin(text):
            files = unicode_font()
            if files is None:
                if family == "unicode":
                    raise PdfError("There's no font for other languages on this computer.")
                raise PdfError("Some of those characters (like accents on capitals in other languages or non-Latin "
                               "letters) need the 'Any language' font, and this computer doesn't have one.")
            path = files[(1 if bold else 0) + (2 if italic else 0)]
            return "u" + str(abs(hash(path)) % 100000), path
        return base_font(family, bold, italic), None

    def _put_text(self, page, display_rect, text, size, color, family, bold, italic, wrap=True, align=0):
        """Write text into the page itself (not an annotation)."""
        fontname, fontfile = self._font_for(page, family, bold, italic, text)
        size = float(size)
        col = rgb(color)
        if fontfile:
            page.insert_font(fontname=fontname, fontfile=fontfile)
        # grow the box (in display space, where "right" and "down" are what you see) until the text fits
        x0, y0, x1, y1 = display_rect
        for _ in range(60):
            rect = self._unrot(page, (x0, y0, x1, y1))
            rc = page.insert_textbox(rect, text, fontsize=size, fontname=fontname, color=col, align=align,
                                     rotate=page.rotation)
            if rc >= 0:
                return
            if wrap:
                y1 += size * 1.3
            else:
                x1 += size * 2
                y0, y1 = y0 - 0.5, y1 + 0.5
        raise PdfError("That text doesn't fit on the page.")

    # ------------------------------------------------------------------ annotations
    def annots(self, index):
        """[{"xref", "kind", "rect", "text"}] for the editable things on the page (display space)."""
        page = self._page(index)
        out = []
        for a in page.annots() or []:
            if a.type[0] in (pymupdf.PDF_ANNOT_LINK, pymupdf.PDF_ANNOT_WIDGET, pymupdf.PDF_ANNOT_POPUP):
                continue
            out.append({"xref": a.xref, "kind": a.type[1], "rect": tuple(a.rect * page.rotation_matrix),
                        "text": a.info.get("content", "")})
        return out

    def annot_at(self, index, point):
        page = self._page(index)
        pt = pymupdf.Point(point)
        best = None
        for a in self.annots(index):
            r = pymupdf.Rect(a["rect"])
            r = pymupdf.Rect(r.x0 - 3, r.y0 - 3, r.x1 + 3, r.y1 + 3)
            if r.contains(pt) and (best is None or r.get_area() < pymupdf.Rect(best["rect"]).get_area()):
                best = a
        del page
        return best

    def delete_annot(self, index, xref):
        with self.edit("Remove") as doc:
            page = doc[index]
            for a in page.annots() or []:
                if a.xref == xref:
                    page.delete_annot(a)
                    return
        raise PdfError("That item isn't there any more.")

    def add_text(self, index, rect, text, size=12, color="black", family="helv", bold=False, italic=False,
                 fill=None, align=0):
        """Add a text box.  Latin text becomes an annotation you can select, edit and remove afterwards."""
        if not text.strip():
            raise PdfError("Type some text first.")
        fontname, fontfile = self._font_for(self._page(index), family, bold, italic, text)
        if fontfile:                                   # other languages: written into the page itself
            with self.edit("Add text") as doc:
                page = doc[index]
                if fill:
                    page.draw_rect(self._unrot(page, rect), color=None, fill=rgb(fill), overlay=True)
                self._put_text(page, rect, text, size, color, "unicode", bold, italic, align=align)
            return None
        size = float(size)
        x0, y0, x1, y1 = rect
        width = max(30.0, x1 - x0)
        lines = self._wrap(text, fontname, size, width - 6)
        height = max(y1 - y0, len(lines) * size * 1.25 + 6)
        with self.edit("Add text") as doc:
            page = doc[index]
            box = self._unrot(page, (x0, y0, x0 + width, y0 + height))
            annot = page.add_freetext_annot(box, text, fontsize=size, fontname=fontname, text_color=rgb(color),
                                            fill_color=rgb(fill) if fill else None, align=align, rotate=page.rotation)
            annot.update()
            return annot.xref

    @staticmethod
    def _wrap(text, fontname, size, width):
        lines = []
        for para in text.split("\n"):
            cur = ""
            for word in para.split(" "):
                trial = (cur + " " + word) if cur else word
                if cur and pymupdf.get_text_length(trial, fontname=fontname, fontsize=size) > width:
                    lines.append(cur)
                    cur = word
                else:
                    cur = trial
            lines.append(cur)
        return lines

    def edit_text_annot(self, index, xref, text):
        with self.edit("Edit text") as doc:
            page = doc[index]
            for a in page.annots() or []:
                if a.xref == xref and a.type[0] == pymupdf.PDF_ANNOT_FREE_TEXT:
                    da = doc.xref_get_key(xref, "DA")[1]
                    m = re.search(r"([\d.]+) ([\d.]+) ([\d.]+) rg /(\w+) ([\d.]+) Tf", da or "")
                    size = float(m.group(5)) if m else 12
                    col = tuple(float(m.group(i)) for i in (1, 2, 3)) if m else (0, 0, 0)
                    fontname = {"Helv": "helv", "HeBo": "hebo", "HeIt": "heit", "HeBi": "hebi", "TiRo": "tiro",
                                "TiBo": "tibo", "TiIt": "tiit", "TiBi": "tibi", "Cour": "cour", "CoBo": "cobo",
                                "CoIt": "coit", "CoBi": "cobi"}.get(m.group(4) if m else "Helv", "helv")
                    if not fits_latin(text):
                        raise PdfError("This kind of text box can't hold those characters. Remove it and add the text "
                                       "again with the 'Any language' font.")
                    fill = a.colors.get("stroke")                       # (fill of a FreeText is stored as stroke by MuPDF)
                    rect = a.rect
                    lines = self._wrap(text, fontname, size, rect.width - 6)
                    need = len(lines) * size * 1.25 + 6
                    if page.rotation in (0, 180):
                        if need > rect.height:
                            rect = pymupdf.Rect(rect.x0, rect.y0, rect.x1, rect.y0 + need)
                    elif need > rect.width:
                        rect = pymupdf.Rect(rect.x0, rect.y0, rect.x0 + need, rect.y1)
                    a.set_rect(rect)
                    a.set_info(content=text)
                    a.update(fontsize=size, text_color=col, fill_color=fill if fill else None, rotate=page.rotation)
                    return
        raise PdfError("That text box isn't there any more.")

    def add_markup(self, index, rect, kind="highlight", color="yellow", fallback=True):
        """Highlight / underline / strike through the text inside `rect`.  Returns how many words were marked.
        With no text there (a scanned page) a highlight becomes a see-through box, unless fallback is False."""
        if kind not in MARKUPS:
            raise PdfError("Unknown mark.")
        col = rgb(color)
        with self.edit(kind.capitalize()) as doc:
            page = doc[index]
            un = self._unrot(page, rect)
            words = page.get_text("words", clip=un)
            if not words:
                if kind != "highlight" or not fallback:
                    raise PdfError("There's no text there to mark (is this a scanned page?).")
                a = page.add_rect_annot(un)
                a.set_colors(stroke=col, fill=col)
                a.set_border(width=0)
                a.set_opacity(0.4)
                a.update()
                return 0
            # one quad per line of words
            quads, line = [], []
            for w in sorted(words, key=lambda w: (round(w[1] / 3), w[0])):
                if line and abs(w[1] - line[-1][1]) > 3:
                    quads.append(line)
                    line = []
                line.append(w)
            if line:
                quads.append(line)
            qs = [pymupdf.Rect(min(w[0] for w in l), min(w[1] for w in l), max(w[2] for w in l), max(w[3] for w in l)).quad
                  for l in quads]
            add = {"highlight": page.add_highlight_annot, "underline": page.add_underline_annot,
                   "strikeout": page.add_strikeout_annot, "squiggly": page.add_squiggly_annot}[kind]
            a = add(quads=qs)
            a.set_colors(stroke=col)
            a.update()
            return len(words)

    def add_shape(self, index, kind, p1, p2, color="red", width=2, fill=None):
        if kind not in SHAPES:
            raise PdfError("Unknown shape.")
        col = rgb(color)
        with self.edit("Shape") as doc:
            page = doc[index]
            a1, a2 = self._unrot_pt(page, p1), self._unrot_pt(page, p2)
            if kind in ("rect", "ellipse"):
                r = pymupdf.Rect(a1, a2)
                r.normalize()
                if r.width < 2 or r.height < 2:
                    raise PdfError("Drag a bit further to draw it.")
                a = page.add_rect_annot(r) if kind == "rect" else page.add_circle_annot(r)
                a.set_colors(stroke=col, fill=rgb(fill) if fill else None)
            else:
                if abs(a1.x - a2.x) + abs(a1.y - a2.y) < 3:
                    raise PdfError("Drag a bit further to draw it.")
                a = page.add_line_annot(a1, a2)
                a.set_colors(stroke=col)
                if kind == "arrow":
                    a.set_line_ends(pymupdf.PDF_ANNOT_LE_NONE, pymupdf.PDF_ANNOT_LE_OPEN_ARROW)
            a.set_border(width=float(width))
            a.update()

    def add_ink(self, index, points, color="red", width=2):
        """Freehand line through `points` [(x, y), ...]."""
        if len(points) < 2:
            raise PdfError("Draw a longer line.")
        with self.edit("Drawing") as doc:
            page = doc[index]
            stroke = [tuple(self._unrot_pt(page, p)) for p in points]
            a = page.add_ink_annot([stroke])
            a.set_colors(stroke=rgb(color))
            a.set_border(width=float(width))
            a.update()

    def add_image(self, index, rect, path, keep_aspect=True, clear_white=False):
        """Place a picture (a logo, a signature) in `rect`.  clear_white makes white / near-white transparent."""
        try:
            with Image.open(path) as im:
                im = im.convert("RGBA")
                if clear_white:
                    px = im.load()
                    for y in range(im.height):
                        for x in range(im.width):
                            r, g, b, a = px[x, y]
                            lum = (r + g + b) / 3
                            if lum > 235:
                                px[x, y] = (r, g, b, 0)
                            elif lum > 170:                       # soften the edge
                                px[x, y] = (r, g, b, int(a * (235 - lum) / 65))
                buf = io.BytesIO()
                im.save(buf, "PNG")
                size = im.size
        except Exception:                               # noqa: BLE001
            raise PdfError("I can't open that picture.") from None
        x0, y0, x1, y1 = rect
        if keep_aspect:                                 # fit inside the dragged box, from its top-left
            scale = min((x1 - x0) / size[0], (y1 - y0) / size[1])
            x1, y1 = x0 + size[0] * scale, y0 + size[1] * scale
        with self.edit("Picture") as doc:
            page = doc[index]
            page.insert_image(self._unrot(page, (x0, y0, x1, y1)), stream=buf.getvalue(), keep_proportion=False,
                              rotate=page.rotation, overlay=True)

    def cover(self, index, rect, color="white"):
        """Paint a box over something (the thing underneath is still in the file - use redact to remove it)."""
        with self.edit("Cover") as doc:
            page = doc[index]
            page.draw_rect(self._unrot(page, rect), color=None, fill=rgb(color), overlay=True)

    def redact(self, index, rect):
        """Black out an area AND delete the text / picture parts underneath it for good."""
        with self.edit("Redact") as doc:
            page = doc[index]
            page.add_redact_annot(self._unrot(page, rect), fill=(0, 0, 0))
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)

    # ------------------------------------------------------------------ form fields
    def fields(self, index):
        page = self._page(index)
        out = []
        for w in page.widgets() or []:
            out.append({"xref": w.xref, "name": w.field_name, "type": w.field_type_string,
                        "value": w.field_value, "rect": tuple(w.rect * page.rotation_matrix),
                        "choices": list(w.choice_values or []), "readonly": bool(w.field_flags & 1)})
        return out

    def field_at(self, index, point):
        pt = pymupdf.Point(point)
        for f in self.fields(index):
            if pymupdf.Rect(f["rect"]).contains(pt):
                return f
        return None

    def set_field(self, index, xref, value):
        with self.edit("Fill in") as doc:
            page = doc[index]
            for w in page.widgets() or []:
                if w.xref == xref:
                    if w.field_type_string in ("CheckBox", "RadioButton"):
                        value = w.on_state() if value in (True, "On", "Yes", "true", w.on_state()) else "Off"
                    w.field_value = value
                    w.update()
                    return
        raise PdfError("That field isn't there any more.")

    # ------------------------------------------------------------------ pages
    def rotate_pages(self, pages, degrees):
        with self.edit("Rotate") as doc:
            for i in pages:
                doc[i].set_rotation((doc[i].rotation + degrees) % 360)

    def delete_pages(self, pages):
        pages = sorted(set(pages))
        if len(pages) >= self.doc.page_count:
            raise PdfError("A PDF needs at least one page - you can't delete them all.")
        with self.edit("Delete pages") as doc:
            doc.delete_pages(pages)

    def reorder(self, order):
        """`order` = the new list of old page numbers (a page may appear twice to copy it)."""
        if not order or any(not 0 <= i < self.doc.page_count for i in order):
            raise PdfError("That isn't a valid page order.")
        with self.edit("Move pages") as doc:
            doc.select(list(order))

    def move_pages(self, pages, offset):
        """Move the chosen pages up (-1) or down (+1) by one place; returns their new numbers."""
        n = self.doc.page_count
        pages = sorted(set(pages))
        order = list(range(n))
        sel = set(pages)
        if offset < 0:
            for i in range(1, n):
                if order[i] in sel and order[i - 1] not in sel:
                    order[i - 1], order[i] = order[i], order[i - 1]
        else:
            for i in range(n - 2, -1, -1):
                if order[i] in sel and order[i + 1] not in sel:
                    order[i + 1], order[i] = order[i], order[i + 1]
        if order == list(range(n)):
            return pages
        self.reorder(order)
        return [order.index(p) for p in pages]

    def duplicate_pages(self, pages):
        pages = sorted(set(pages))
        order = []
        for i in range(self.doc.page_count):
            order.append(i)
            if i in pages:
                order.append(i)
        self.reorder(order)

    def insert_blank(self, after, size=None):
        """A blank page after page number `after` (-1 = at the very start)."""
        if size is None:
            ref = self.doc[max(0, min(after, self.doc.page_count - 1))]
            size = (ref.rect.width, ref.rect.height) if ref.rotation in (0, 180) else (ref.rect.height, ref.rect.width)
        with self.edit("Blank page") as doc:
            doc.new_page(pno=after + 1, width=size[0], height=size[1])

    def insert_pdf(self, path, after, pages_text="", password=""):
        """Insert pages of another PDF after page number `after` (-1 = at the start).  Returns how many were added."""
        src = PdfDocument.open(path, password)
        try:
            idx = parse_ranges(pages_text, src.page_count) if pages_text.strip() else list(range(src.page_count))
            with self.edit("Insert pages") as doc:
                at = after + 1
                for i in idx:
                    doc.insert_pdf(src.doc, from_page=i, to_page=i, start_at=at)
                    at += 1
            return len(idx)
        finally:
            src.close()

    def extract(self, pages, path):
        """Save the chosen pages as a new PDF."""
        pages = sorted(set(pages))
        if not pages:
            raise PdfError("Select some pages first.")
        tmp = pymupdf.open(stream=self.doc.tobytes(), filetype="pdf")
        try:
            tmp.select(pages)
            self._write(tmp, path)
        finally:
            tmp.close()

    def _write(self, doc, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        t = path.with_name(path.name + ".tbtmp")
        try:
            doc.save(str(t), garbage=3, deflate=True)
            os.replace(t, path)
        except PermissionError:
            raise PdfError("I can't write there - is the file open in another program?") from None
        finally:
            if t.exists():
                t.unlink()

    def split(self, spec, folder, stem):
        """spec: 'each' (every page its own file), 'every N', or a page list like '1-3, 4-6' (each comma = one file).
        Returns the files written."""
        n = self.doc.page_count
        folder = Path(folder)
        spec = (spec or "").strip().lower()
        if spec == "each":
            groups = [[i] for i in range(n)]
        elif spec.startswith("every"):
            try:
                k = int(spec.split()[1])
            except (IndexError, ValueError):
                raise PdfError("Say how many pages per file, like \"every 5\".") from None
            if k < 1:
                raise PdfError("That needs to be at least 1 page per file.")
            groups = [list(range(i, min(i + k, n))) for i in range(0, n, k)]
        else:
            groups = [parse_ranges(part, n) for part in spec.split(",") if part.strip()]
            if not groups:
                raise PdfError("Type the pages for each file, like 1-3, 4-6, 7-")
        out = []
        width = len(str(len(groups)))
        for gi, g in enumerate(groups, 1):
            name = f"{stem}_{gi:0{width}d}.pdf"
            dest = folder / name
            k = 2
            while dest.exists():
                dest = folder / f"{stem}_{gi:0{width}d} ({k}).pdf"
                k += 1
            self.extract(g, dest)
            out.append(dest)
        return out

    def export_images(self, pages, folder, stem, dpi=150, fmt="png"):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        out = []
        for i in sorted(set(pages)):
            im = self.render(i, dpi / 72)
            dest = folder / f"{stem}_page{i + 1}.{ 'jpg' if fmt == 'jpg' else 'png'}"
            k = 2
            while dest.exists():
                dest = folder / f"{stem}_page{i + 1} ({k}).{dest.suffix[1:]}"
                k += 1
            im.save(dest, "JPEG" if fmt == "jpg" else "PNG", **({"quality": 90} if fmt == "jpg" else {}))
            out.append(dest)
        return out

    # ------------------------------------------------------------------ document info
    def metadata(self):
        md = self.doc.metadata or {}
        return {k: md.get(k) or "" for k in ("title", "author", "subject", "keywords")}

    def set_metadata(self, title="", author="", subject="", keywords=""):
        with self.edit("Properties") as doc:
            md = dict(doc.metadata or {})
            md.update(title=title, author=author, subject=subject, keywords=keywords)
            doc.set_metadata(md)


def merge(paths, dest):
    """Join several PDFs (in this order) into one new file.  Returns the page count."""
    if len(paths) < 2:
        raise PdfError("Pick at least two PDF files to join.")
    out = pymupdf.open()
    try:
        for p in paths:
            try:
                d = pymupdf.open(str(p))
            except Exception:                           # noqa: BLE001
                raise PdfError(f"I can't open {Path(p).name}.") from None
            if d.needs_pass:
                d.close()
                raise PdfError(f"{Path(p).name} is password protected - open it in the editor first and save it unlocked.")
            out.insert_pdf(d)
            d.close()
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".tbtmp")
        try:
            out.save(str(tmp), garbage=3, deflate=True)
            os.replace(tmp, dest)
        finally:
            if tmp.exists():
                tmp.unlink()
        return out.page_count
    finally:
        out.close()


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


_ = (shutil, tempfile)
