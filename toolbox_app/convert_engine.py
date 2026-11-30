"""File conversion engine (no GUI): which formats can become which, and how.

Engines:  Pillow (images)  |  ffmpeg (audio / video / GIF)  |  PyMuPDF, python-docx, mammoth,
          pdf2docx (documents)  |  openpyxl + csv + json (data)  |  LibreOffice (optional; old
          Office / OpenDocument / presentations, and the best-looking DOCX -> PDF).
"""
import csv
import html as htmllib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from html.parser import HTMLParser
from pathlib import Path

from toolbox_app.core import find_ffmpeg, unique_path

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
QUALITIES = ("High", "Balanced", "Small")
PREFERRED_ORDER = ["pdf", "docx", "doc", "txt", "html", "md", "odt", "rtf", "png", "jpg", "jpeg", "webp", "gif",
                   "avif", "bmp", "tiff", "tga", "jp2", "ppm", "pcx", "ico", "icns", "mp4", "m4v", "mkv", "webm", "mov",
                   "avi", "wmv", "flv", "mpg", "ts", "3gp", "mp3", "wav", "flac", "m4a", "ogg", "opus", "aac", "wma",
                   "aiff", "ac3", "mp2", "au", "xlsx", "xls", "csv", "tsv", "json", "ods", "pptx", "ppt", "odp"]


class ConvertError(Exception):
    """A conversion failed; the message is meant to be shown to the user."""


class Cancelled(Exception):
    pass


def norm(ext):
    ext = ext.lower().lstrip(".")
    return {"jpeg": "jpg", "jfif": "jpg", "jpe": "jpg", "tif": "tiff", "htm": "html", "markdown": "md",
            "heif": "heic", "dib": "bmp", "targa": "tga", "pnm": "ppm", "j2k": "jp2", "jpx": "jp2", "aif": "aiff",
            "aifc": "aiff", "mpeg": "mpg", "m2ts": "ts", "mts": "ts", "ogm": "ogv", "text": "txt", "log": "txt",
            "mdown": "md", "svgz": "svg"}.get(ext, ext)


def norm_out(ext):
    """Like norm(), but for the format you convert TO: .jpeg stays .jpeg (same format as .jpg, other extension)."""
    e = ext.lower().lstrip(".")
    return "jpeg" if e == "jpeg" else norm(e)


def _check(stop):
    if stop is not None and stop.is_set():
        raise Cancelled()


def _qi(opts):
    try:
        return QUALITIES.index((opts or {}).get("quality", "Balanced"))
    except ValueError:
        return 1


# ----------------------------------------------------------------------------------------
# Tool discovery
# ----------------------------------------------------------------------------------------
def find_soffice():
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform.startswith("win"):
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                     os.environ.get("LOCALAPPDATA")):
            if base:
                cand = Path(base) / "LibreOffice" / "program" / "soffice.exe"
                if cand.is_file():
                    return str(cand)
    elif sys.platform == "darwin":
        cand = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
        if cand.is_file():
            return str(cand)
    return None


def _pymupdf():
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        try:
            import fitz as pymupdf
            return pymupdf
        except ImportError:
            raise ConvertError("PDF support needs the 'pymupdf' library. Run build.bat again "
                               "(or: py -m pip install pymupdf).") from None


def _need_lib(name, pip=None):
    try:
        return __import__(name)
    except ImportError:
        raise ConvertError(f"This conversion needs the '{pip or name}' library. Run build.bat "
                           f"again (or: py -m pip install {pip or name}).") from None


def _register_heif():
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
        return True
    except Exception:  # noqa: BLE001
        return False


# ----------------------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------------------
def read_text_file(path):
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeError:
            continue
    return data.decode("cp1252", errors="replace")


def _unique(out_dir, stem, ext):
    return unique_path(Path(out_dir), stem, "." + ext)


# ----------------------------------------------------------------------------------------
# Images (Pillow)
# ----------------------------------------------------------------------------------------
def _flatten(im, bg=(255, 255, 255)):
    """RGB copy of an image; transparency is painted onto a plain background."""
    from PIL import Image
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        base = Image.new("RGB", rgba.size, bg)
        base.paste(rgba, mask=rgba.split()[-1])
        return base
    return im.convert("RGB")


def _open_image(path):
    from PIL import Image, ImageOps
    _register_heif()
    im = Image.open(path)
    im.load() if not getattr(im, "is_animated", False) else None
    return im, ImageOps


def save_image(im, dst, ext, opts):
    """Write a PIL image in the requested format."""
    from PIL import Image
    q = (95, 85, 70)[_qi(opts)]
    ext = norm(ext)
    if ext == "jpg":
        _flatten(im).save(dst, "JPEG", quality=q, optimize=True)
    elif ext == "png":
        im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(dst, "PNG", optimize=True)
    elif ext == "webp":
        im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(dst, "WEBP", quality=q)
    elif ext == "bmp":
        _flatten(im).save(dst, "BMP")
    elif ext == "tiff":
        im.convert("RGBA" if im.mode in ("RGBA", "LA") else "RGB").save(dst, "TIFF", compression="tiff_lzw")
    elif ext == "gif":
        im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(dst, "GIF")
    elif ext == "ico":
        rgba = im.convert("RGBA")
        side = max(rgba.size)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        square.paste(rgba, ((side - rgba.width) // 2, (side - rgba.height) // 2))
        sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256) if s <= side] or [(side, side)]
        square.save(dst, "ICO", sizes=sizes)
    elif ext == "tga":
        im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(dst, "TGA")
    elif ext == "ppm":
        _flatten(im).save(dst, "PPM")
    elif ext == "pcx":
        _flatten(im).save(dst, "PCX")
    elif ext == "jp2":
        im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(
            dst, "JPEG2000", quality_mode="rates", quality_layers=[(5, 12, 30)[_qi(opts)]])
    elif ext == "avif":
        im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(dst, "AVIF", quality=q)
    elif ext == "icns":
        rgba = im.convert("RGBA")
        side = max(rgba.size)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        square.paste(rgba, ((side - rgba.width) // 2, (side - rgba.height) // 2))
        sizes = [(n, n) for n in (16, 32, 64, 128, 256, 512, 1024) if n <= side] or [(side, side)]
        square.save(dst, "ICNS", sizes=sizes)
    else:
        raise ConvertError(f"Can't save pictures as .{ext}")


def image_to_image(src, out_dir, dst_ext, opts, stop, progress):
    im, ImageOps = _open_image(src)
    dst = _unique(out_dir, Path(src).stem, dst_ext)
    try:
        if getattr(im, "is_animated", False) and dst_ext in ("gif", "webp"):
            frames, durations = [], []
            for i in range(im.n_frames):
                _check(stop)
                im.seek(i)
                frames.append(im.convert("RGBA"))
                durations.append(im.info.get("duration", 80))
            kw = {"quality": (95, 85, 70)[_qi(opts)]} if dst_ext == "webp" else {}
            frames[0].save(dst, save_all=True, append_images=frames[1:], duration=durations,
                           loop=0, disposal=2, **kw)
        else:
            if getattr(im, "is_animated", False):
                im.seek(0)
            im = ImageOps.exif_transpose(im)
            save_image(im, dst, dst_ext, opts)
    except Cancelled:
        dst.unlink(missing_ok=True)
        raise
    except OSError as e:
        dst.unlink(missing_ok=True)
        raise ConvertError(f"Couldn't convert this picture: {e}") from None
    return [dst]


def images_to_pdf(paths, dst, opts=None):
    """One PDF with one page per picture."""
    pages = []
    for p in paths:
        im, ImageOps = _open_image(p)
        if getattr(im, "is_animated", False):
            im.seek(0)
        pages.append(_flatten(ImageOps.exif_transpose(im)))
    pages[0].save(dst, "PDF", save_all=True, append_images=pages[1:], resolution=100.0)
    return dst


def image_to_pdf(src, out_dir, dst_ext, opts, stop, progress):
    dst = _unique(out_dir, Path(src).stem, "pdf")
    try:
        images_to_pdf([src], dst)
    except OSError as e:
        dst.unlink(missing_ok=True)
        raise ConvertError(f"Couldn't make a PDF from this picture: {e}") from None
    return [dst]


# ----------------------------------------------------------------------------------------
# PDF  ->  pictures / text / docx
# ----------------------------------------------------------------------------------------
def _open_pdf(src):
    pm = _pymupdf()
    what = "PDF" if Path(src).suffix.lower() == ".pdf" else "file"
    try:
        doc = pm.open(str(src))
    except Exception as e:  # noqa: BLE001
        raise ConvertError(f"Couldn't open this {what}: {e}") from None
    if doc.needs_pass:
        raise ConvertError(f"This {what} is password protected.")
    return pm, doc


def book_to_pdf(src, out_dir, dst_ext, opts, stop, progress):
    """e-books (epub, mobi, fb2), XPS, comic archives (cbz) and SVG pictures -> a PDF (PyMuPDF reads all of them)."""
    pm, doc = _open_pdf(src)
    dst = _unique(out_dir, Path(src).stem, "pdf")
    try:
        data = doc.convert_to_pdf()
        dst.write_bytes(data)
    except Exception as e:  # noqa: BLE001
        dst.unlink(missing_ok=True)
        raise ConvertError(f"Couldn't make the PDF: {e}") from None
    finally:
        doc.close()
    return [dst]


def pdf_to_images(src, out_dir, dst_ext, opts, stop, progress):
    from PIL import Image
    pm, doc = _open_pdf(src)
    dpi = (200, 150, 100)[_qi(opts)]
    n = doc.page_count
    stem = Path(src).stem
    if n == 1:
        folder, outs = Path(out_dir), []
    else:
        folder = Path(out_dir) / f"{stem} pages"
        i = 2
        while folder.exists():
            folder = Path(out_dir) / f"{stem} pages ({i})"
            i += 1
        folder.mkdir(parents=True)
        outs = [folder]
    try:
        for i, page in enumerate(doc, 1):
            _check(stop)
            pix = page.get_pixmap(matrix=pm.Matrix(dpi / 72, dpi / 72), alpha=False)
            im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            name = stem if n == 1 else f"{stem}_p{i:03d}"
            dst = _unique(folder, name, dst_ext)
            save_image(im, dst, dst_ext, opts)
            if n == 1:
                outs.append(dst)
            progress(i / n)
    except Cancelled:
        if n > 1:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        doc.close()
    return outs


def pdf_to_txt(src, out_dir, dst_ext, opts, stop, progress):
    pm, doc = _open_pdf(src)
    parts = []
    try:
        for i, page in enumerate(doc, 1):
            _check(stop)
            parts.append(page.get_text().rstrip())
            progress(i / doc.page_count)
    finally:
        doc.close()
    text = "\n\n".join(parts).strip()
    dst = _unique(out_dir, Path(src).stem, "txt")
    dst.write_text(text, encoding="utf-8")
    if not text:
        return [dst], "No text found - this PDF is probably scanned pictures."
    return [dst]


def pdf_to_docx(src, out_dir, dst_ext, opts, stop, progress):
    dst = _unique(out_dir, Path(src).stem, "docx")
    try:
        from pdf2docx import Converter
    except ImportError:
        Converter = None
    if Converter is not None:
        _open_pdf(src)[1].close()          # clear errors for broken / protected PDFs first
        try:
            cv = Converter(str(src))
            try:
                cv.convert(str(dst))
            finally:
                cv.close()
            return [dst]
        except Exception as e:  # noqa: BLE001
            dst.unlink(missing_ok=True)
            raise ConvertError(f"Couldn't convert this PDF to Word: {e}") from None
    # Fallback: text only, one page per page
    docx = _need_lib("docx", "python-docx")
    pm, doc = _open_pdf(src)
    out = docx.Document()
    try:
        for i, page in enumerate(doc):
            _check(stop)
            if i:
                out.add_page_break()
            for para in page.get_text().split("\n\n"):
                para = para.replace("\n", " ").strip()
                if para:
                    out.add_paragraph(para)
    finally:
        doc.close()
    out.save(str(dst))
    return [dst], "Plain-text version only (the layout engine 'pdf2docx' isn't installed)."


# ----------------------------------------------------------------------------------------
# Documents: text / markdown / html / docx
# ----------------------------------------------------------------------------------------
BASE_CSS = ("body{font-family:sans-serif;font-size:11pt;line-height:1.35}"
            "h1{font-size:20pt}h2{font-size:16pt}h3{font-size:13pt}"
            "table{border-collapse:collapse}td,th{border:1px solid #888;padding:3px 6px}"
            "pre,code{font-family:monospace}img{max-width:100%}")


def html_to_pdf(html, dst, archive=None):
    pm = _pymupdf()
    story = pm.Story(html=html, user_css=BASE_CSS, archive=archive)
    writer = pm.DocumentWriter(str(dst))
    media = pm.paper_rect("a4")
    where = media + (54, 54, -54, -54)
    more = 1
    while more:
        dev = writer.begin_page(media)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()


def text_to_html(text):
    body = htmllib.escape(text).replace("\t", "    ")
    return f"<html><body><pre style='font-family:monospace;font-size:10pt'>{body}</pre></body></html>"


def md_to_html(text):
    try:
        import markdown
        try:
            return markdown.markdown(text, extensions=["markdown.extensions.tables",
                                                       "markdown.extensions.fenced_code"])
        except Exception:  # noqa: BLE001 - e.g. extension lookup problems in a frozen build
            return markdown.markdown(text)
    except ImportError:
        out = []
        for line in text.splitlines():
            m = re.match(r"(#{1,6})\s+(.*)", line)
            out.append(f"<h{len(m.group(1))}>{htmllib.escape(m.group(2))}</h{len(m.group(1))}>"
                       if m else f"<p>{htmllib.escape(line)}</p>")
        return "\n".join(out)


class _TextExtractor(HTMLParser):
    BLOCKS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "pre"}

    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCKS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append("\t")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(html):
    p = _TextExtractor()
    p.feed(html)
    text = "".join(p.parts)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def text_like_to_pdf(src, out_dir, dst_ext, opts, stop, progress):
    ext = norm(Path(src).suffix)
    text = read_text_file(src)
    archive = None
    if ext == "md":
        html = md_to_html(text)
        archive = _pymupdf().Archive(str(Path(src).parent))
    elif ext == "html":
        html = text
        archive = _pymupdf().Archive(str(Path(src).parent))
    else:
        html = text_to_html(text)
    dst = _unique(out_dir, Path(src).stem, "pdf")
    try:
        html_to_pdf(html, dst, archive)
    except Exception as e:  # noqa: BLE001
        dst.unlink(missing_ok=True)
        raise ConvertError(f"Couldn't make the PDF: {e}") from None
    return [dst]


def text_like_to_html(src, out_dir, dst_ext, opts, stop, progress):
    text = read_text_file(src)
    body = md_to_html(text) if norm(Path(src).suffix) == "md" else \
        f"<pre>{htmllib.escape(text)}</pre>"
    dst = _unique(out_dir, Path(src).stem, "html")
    dst.write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{htmllib.escape(Path(src).stem)}"
                   f"</title></head><body>{body}</body></html>", encoding="utf-8")
    return [dst]


def text_like_to_txt(src, out_dir, dst_ext, opts, stop, progress):
    ext = norm(Path(src).suffix)
    text = read_text_file(src)
    if ext == "html":
        text = html_to_text(text)
    dst = _unique(out_dir, Path(src).stem, "txt")
    dst.write_text(text, encoding="utf-8")
    return [dst]


def text_like_to_docx(src, out_dir, dst_ext, opts, stop, progress):
    docx = _need_lib("docx", "python-docx")
    ext = norm(Path(src).suffix)
    text = read_text_file(src)
    if ext == "html":
        text = html_to_text(text)
    doc = docx.Document()
    for line in text.splitlines():
        if ext == "md":
            m = re.match(r"(#{1,6})\s+(.*)", line)
            if m:
                doc.add_heading(m.group(2).strip(), level=min(len(m.group(1)), 4))
                continue
            m = re.match(r"\s*[-*+]\s+(.*)", line)
            if m:
                doc.add_paragraph(re.sub(r"[*_`]", "", m.group(1)), style="List Bullet")
                continue
            line = re.sub(r"(\*\*|__|`)", "", line)
        doc.add_paragraph(line)
    dst = _unique(out_dir, Path(src).stem, "docx")
    doc.save(str(dst))
    return [dst]


def _docx_text(path):
    docx = _need_lib("docx", "python-docx")
    doc = docx.Document(str(path))
    lines = []
    for block in doc.iter_inner_content():
        if hasattr(block, "text") and not hasattr(block, "rows"):
            lines.append(block.text)
        else:                                            # a table: one line per row, tab separated
            for row in block.rows:
                lines.append("\t".join(c.text.replace("\n", " ") for c in row.cells))
            lines.append("")
    return "\n".join(lines).strip()


def docx_to_txt(src, out_dir, dst_ext, opts, stop, progress):
    dst = _unique(out_dir, Path(src).stem, "txt")
    try:
        dst.write_text(_docx_text(src), encoding="utf-8")
    except ConvertError:
        raise
    except Exception as e:  # noqa: BLE001
        dst.unlink(missing_ok=True)
        raise ConvertError(f"Couldn't read this Word file: {e}") from None
    return [dst]


def _docx_to_html(src, image_dir):
    mammoth = _need_lib("mammoth")
    counter = [0]

    def handler(image):
        counter[0] += 1
        ext = (image.content_type or "image/png").split("/")[-1].replace("jpeg", "jpg")
        name = f"img{counter[0]}.{ext if ext in ('png', 'jpg', 'gif') else 'png'}"
        with image.open() as f:
            (Path(image_dir) / name).write_bytes(f.read())
        return {"src": name}

    with open(src, "rb") as f:
        return mammoth.convert_to_html(f, convert_image=mammoth.images.img_element(handler)).value


def docx_to_html(src, out_dir, dst_ext, opts, stop, progress):
    dst = _unique(out_dir, Path(src).stem, "html")
    img_dir = dst.with_name(dst.stem + "_files")
    img_dir.mkdir(exist_ok=True)
    try:
        body = _docx_to_html(src, img_dir)
    except ConvertError:
        raise
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(img_dir, ignore_errors=True)
        raise ConvertError(f"Couldn't read this Word file: {e}") from None
    body = body.replace('src="img', f'src="{img_dir.name}/img')
    if not any(img_dir.iterdir()):
        img_dir.rmdir()
    dst.write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{BASE_CSS}</style>"
                   f"</head><body>{body}</body></html>", encoding="utf-8")
    return [dst]


def docx_to_pdf(src, out_dir, dst_ext, opts, stop, progress):
    if find_soffice():
        return lo_convert(src, out_dir, "pdf", opts, stop, progress)
    dst = _unique(out_dir, Path(src).stem, "pdf")
    tmp = tempfile.mkdtemp(prefix="tb_docx_")
    try:
        body = _docx_to_html(src, tmp)
        html_to_pdf(f"<html><body>{body}</body></html>", dst, _pymupdf().Archive(tmp))
    except ConvertError:
        raise
    except Exception as e:  # noqa: BLE001
        dst.unlink(missing_ok=True)
        raise ConvertError(f"Couldn't make the PDF: {e}") from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return [dst], "Simple layout used. Install LibreOffice (free) for an exact copy of the Word layout."


# ----------------------------------------------------------------------------------------
# Data: csv / xlsx / json
# ----------------------------------------------------------------------------------------
def _read_csv_rows(path):
    text = read_text_file(path)
    if Path(path).suffix.lower() == ".tsv":
        return [row for row in csv.reader(io.StringIO(text), delimiter="\t")]
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [row for row in csv.reader(io.StringIO(text), dialect)]


def _smart(value):
    """'12' -> 12, '3.5' -> 3.5; everything else stays text (keeps '007' and '1e5' as typed)."""
    if isinstance(value, str):
        if re.fullmatch(r"-?(0|[1-9]\d*)", value.strip()):
            return int(value)
        if re.fullmatch(r"-?(0|[1-9]\d*)\.\d+", value.strip()):
            return float(value)
    return value


def _read_xlsx_sheets(path):
    openpyxl = _need_lib("openpyxl")
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    sheets = []
    try:
        for ws in wb.worksheets:
            rows = [["" if v is None else v for v in row] for row in ws.iter_rows(values_only=True)]
            while rows and not any(str(c) != "" for c in rows[-1]):
                rows.pop()
            sheets.append((ws.title, rows))
    finally:
        wb.close()
    return sheets


def _rows_to_records(rows):
    if not rows:
        return []
    head = [str(h) if str(h) != "" else f"column{i + 1}" for i, h in enumerate(rows[0])]
    return [{h: (r[i] if i < len(r) else "") for i, h in enumerate(head)} for r in rows[1:]]


def _json_to_rows(path):
    try:
        data = json.loads(read_text_file(path))
    except ValueError as e:
        raise ConvertError(f"This isn't valid JSON: {e}") from None
    if isinstance(data, dict) and data and all(isinstance(v, list) for v in data.values()):
        keys = list(data)
        n = max(len(v) for v in data.values())
        return [keys] + [[data[k][i] if i < len(data[k]) else "" for k in keys] for i in range(n)]
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ConvertError("JSON must be a list of records (or an object of lists) to become a table.")
    if data and all(isinstance(r, dict) for r in data):
        keys = []
        for r in data:
            for k in r:
                if k not in keys:
                    keys.append(k)
        return [keys] + [[_cell(r.get(k, "")) for k in keys] for r in data]
    if data and all(isinstance(r, list) for r in data):
        return [[_cell(c) for c in r] for r in data]
    return [["value"]] + [[_cell(r)] for r in data]


def _cell(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v


def _write_csv(rows, dst):
    with open(dst, "w", newline="", encoding="utf-8-sig") as f:      # BOM: Excel opens it correctly
        csv.writer(f, delimiter="\t" if str(dst).lower().endswith(".tsv") else ",").writerows(
            [["" if c is None else c for c in r] for r in rows])


def _write_xlsx(sheets, dst):
    openpyxl = _need_lib("openpyxl")
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for i, (title, rows) in enumerate(sheets):
        ws = wb.create_sheet(re.sub(r"[\[\]\*\?/\\:]", "_", str(title))[:31] or f"Sheet{i + 1}")
        for r in rows:
            ws.append([_smart(c) for c in r])
    if not sheets:
        wb.create_sheet("Sheet1")
    wb.save(str(dst))


def _load_table(src):
    """-> list of (sheet name, rows) for csv / xlsx / json."""
    ext = norm(Path(src).suffix)
    if ext in ("csv", "tsv"):
        return [(Path(src).stem, _read_csv_rows(src))]
    if ext == "json":
        return [(Path(src).stem, _json_to_rows(src))]
    return _read_xlsx_sheets(src)


def data_convert(src, out_dir, dst_ext, opts, stop, progress):
    try:
        sheets = _load_table(src)
    except ConvertError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ConvertError(f"Couldn't read this file: {e}") from None
    stem = Path(src).stem
    if dst_ext == "xlsx":
        dst = _unique(out_dir, stem, "xlsx")
        _write_xlsx(sheets, dst)
        return [dst]
    outs = []
    many = len(sheets) > 1
    for title, rows in sheets:
        _check(stop)
        dst = _unique(out_dir, f"{stem} - {title}" if many else stem, dst_ext)
        if dst_ext in ("csv", "tsv"):
            _write_csv(rows, dst)
        else:
            recs = _rows_to_records(rows)
            payload = {t: _rows_to_records(r) for t, r in sheets} if many else recs
            dst.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str),
                           encoding="utf-8")
            outs.append(dst)
            break
        outs.append(dst)
    return outs, ("This workbook has several sheets - each became its own file." if many and dst_ext in ("csv", "tsv") else None)


# ----------------------------------------------------------------------------------------
# ffmpeg: audio / video / GIF
# ----------------------------------------------------------------------------------------
AUDIO_ARGS = {
    "mp3": lambda q: ["-c:a", "libmp3lame", "-q:a", ("2", "4", "6")[q]],
    "wav": lambda q: ["-c:a", "pcm_s16le"],
    "flac": lambda q: ["-c:a", "flac"],
    "ogg": lambda q: ["-c:a", "libvorbis", "-q:a", ("6", "4", "2")[q]],
    "m4a": lambda q: ["-c:a", "aac", "-b:a", ("256k", "160k", "96k")[q]],
    "aac": lambda q: ["-c:a", "aac", "-b:a", ("256k", "160k", "96k")[q], "-f", "adts"],
    "opus": lambda q: ["-c:a", "libopus", "-b:a", ("160k", "96k", "48k")[q]],
    "wma": lambda q: ["-c:a", "wmav2", "-b:a", ("256k", "160k", "96k")[q]],
    "aiff": lambda q: ["-c:a", "pcm_s16be", "-f", "aiff"],
    "ac3": lambda q: ["-c:a", "ac3", "-ar", "48000", "-b:a", ("448k", "192k", "128k")[q]],
    "mp2": lambda q: ["-c:a", "mp2", "-ar", "44100", "-b:a", ("256k", "192k", "128k")[q]],
    "au": lambda q: ["-c:a", "pcm_s16be", "-f", "au"],
}
EVEN = "scale=trunc(iw/2)*2:trunc(ih/2)*2"


def _video_args(dst_ext, q, src_is_gif):
    if dst_ext in ("mp4", "m4v", "mov", "mkv", "flv", "ts", "3gp"):
        a = ["-vf", EVEN, "-c:v", "libx264", "-preset", "veryfast", "-crf", ("19", "23", "28")[q],
             "-pix_fmt", "yuv420p"]
        a += ["-an"] if src_is_gif else ["-c:a", "aac", "-b:a", "160k"]
        return a + (["-movflags", "+faststart"] if dst_ext in ("mp4", "m4v") else [])
    if dst_ext == "wmv":
        a = ["-vf", EVEN, "-c:v", "wmv2", "-q:v", ("3", "5", "8")[q]]
        return a + (["-an"] if src_is_gif else ["-c:a", "wmav2", "-b:a", "160k"])
    if dst_ext == "mpg":
        a = ["-vf", EVEN, "-c:v", "mpeg2video", "-q:v", ("3", "5", "8")[q]]
        return a + (["-an"] if src_is_gif else ["-c:a", "mp2", "-b:a", "192k"])
    if dst_ext == "webm":
        a = ["-vf", EVEN, "-c:v", "libvpx-vp9", "-crf", ("28", "33", "40")[q], "-b:v", "0",
             "-deadline", "good", "-cpu-used", "5", "-row-mt", "1", "-pix_fmt", "yuv420p"]
        return a + (["-an"] if src_is_gif else ["-c:a", "libopus", "-b:a", "128k"])
    if dst_ext == "avi":
        a = ["-vf", EVEN, "-c:v", "mpeg4", "-q:v", ("3", "5", "8")[q]]
        return a + (["-an"] if src_is_gif else ["-c:a", "libmp3lame", "-q:a", "4"])
    if dst_ext == "gif":
        width = (640, 480, 320)[q]
        return ["-an", "-vf", f"fps=12,scale={width}:-1:flags=lanczos,split[s0][s1];"
                              "[s0]palettegen[p];[s1][p]paletteuse", "-loop", "0"]
    raise ConvertError(f"Can't make .{dst_ext} videos")


def _duration(ff, src):
    r = subprocess.run([ff, "-hide_banner", "-i", str(src)], capture_output=True, text=True,
                       errors="replace", creationflags=NO_WINDOW)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def run_ffmpeg(args, src, dst, stop, progress):
    ff = find_ffmpeg()
    if not ff:
        raise ConvertError("Audio and video conversion needs ffmpeg. Run build.bat again "
                           "(it installs imageio-ffmpeg).")
    total = _duration(ff, src)
    cmd = [ff, "-y", "-v", "error", "-nostdin", "-progress", "pipe:1", "-nostats",
           "-i", str(src)] + args + [str(dst)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            errors="replace", creationflags=NO_WINDOW)
    err_lines = []
    t = threading.Thread(target=lambda: err_lines.extend(proc.stderr.read().splitlines()), daemon=True)
    t.start()
    try:
        for line in proc.stdout:
            if stop is not None and stop.is_set():
                proc.terminate()
                raise Cancelled()
            m = re.match(r"out_time=(\d+):(\d+):(\d+(?:\.\d+)?)", line)
            if m and total:
                done = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                progress(min(done / total, 0.99))
        proc.wait()
    except Cancelled:
        proc.wait()
        Path(dst).unlink(missing_ok=True)
        raise
    finally:
        t.join(timeout=2)
    if proc.returncode != 0:
        Path(dst).unlink(missing_ok=True)
        msg = [ln for ln in err_lines if ln.strip()]
        raise ConvertError("ffmpeg couldn't convert this file: " + (msg[-1] if msg else "unknown error"))
    progress(1.0)


def ffmpeg_convert(src, out_dir, dst_ext, opts, stop, progress):
    q = _qi(opts)
    src_ext = norm(Path(src).suffix)
    dst = _unique(out_dir, Path(src).stem, dst_ext)
    if dst_ext in AUDIO_ARGS:
        args = ["-vn"] + AUDIO_ARGS[dst_ext](q)
    else:
        args = _video_args(dst_ext, q, src_ext == "gif")
    run_ffmpeg(args, src, dst, stop, progress)
    return [dst]


# ----------------------------------------------------------------------------------------
# LibreOffice (optional)
# ----------------------------------------------------------------------------------------
LO_FILTER = {"pdf": "pdf", "docx": "docx", "odt": "odt", "rtf": "rtf", "txt": "txt:Text",
             "html": "html", "xlsx": "xlsx", "ods": "ods", "csv": "csv", "pptx": "pptx", "odp": "odp",
             "doc": "doc:MS Word 97", "xls": "xls:MS Excel 97", "ppt": "ppt:MS PowerPoint 97"}


def lo_convert(src, out_dir, dst_ext, opts, stop, progress):
    soffice = find_soffice()
    if not soffice:
        raise ConvertError("This conversion needs LibreOffice (free, libreoffice.org). "
                           "Install it and try again.")
    tmp = Path(tempfile.mkdtemp(prefix="tb_lo_"))
    try:
        profile = (tmp / "profile").as_uri()
        out = tmp / "out"
        out.mkdir()
        cmd = [soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore",
               "--convert-to", LO_FILTER[dst_ext], "--outdir", str(out), str(src)]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                errors="replace", creationflags=NO_WINDOW)
        waited = 0
        while True:
            try:
                proc.communicate(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                waited += 0.5
                if (stop is not None and stop.is_set()):
                    proc.kill()
                    raise Cancelled() from None
                if waited > 600:
                    proc.kill()
                    raise ConvertError("LibreOffice took too long.") from None
                progress(min(0.9, waited / 60))
        made = list(out.glob("*." + ("txt" if dst_ext == "txt" else dst_ext)))
        if not made:
            raise ConvertError("LibreOffice couldn't convert this file.")
        dst = _unique(out_dir, Path(src).stem, dst_ext)
        shutil.move(str(made[0]), str(dst))
        return [dst]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ----------------------------------------------------------------------------------------
# Route table  (src, dst) -> (function, requirement)    first registration wins
# ----------------------------------------------------------------------------------------
ROUTES = {}


def _add(srcs, dsts, fn, need=None):
    for s in srcs:
        for d in dsts:
            if s != d:
                ROUTES.setdefault((s, d), (fn, need))


IMAGE_IN = {"png", "jpg", "webp", "bmp", "gif", "tiff", "ico", "heic", "tga", "ppm", "pgm", "pbm", "pcx", "jp2", "avif",
            "icns", "dds"}
IMAGE_OUT = {"png", "jpg", "jpeg", "webp", "bmp", "gif", "tiff", "ico", "tga", "ppm", "pcx", "jp2", "avif", "icns"}
AUDIO_IN = {"mp3", "wav", "flac", "ogg", "m4a", "aac", "wma", "opus", "aiff", "ac3", "mp2", "au", "amr", "ape", "mka",
            "caf", "wv", "m4b", "mpc"}
VIDEO_IN = {"mp4", "mkv", "avi", "mov", "webm", "flv", "wmv", "m4v", "mpg", "ts", "3gp", "ogv", "vob", "asf", "f4v"}
VIDEO_OUT = {"mp4", "m4v", "mkv", "avi", "mov", "webm", "wmv", "flv", "mpg", "ts", "3gp"}
BOOK_IN = {"epub", "mobi", "fb2", "xps", "cbz", "svg"}              # read by PyMuPDF
# formats that also need the picture library to have been built with support for them (checked when listing)
NEEDS_FEATURE = {"avif": "avif", "jp2": "jpg_2000"}

_add(IMAGE_IN, IMAGE_OUT, image_to_image)
_add(IMAGE_IN, {"pdf"}, image_to_pdf)
_add({"pdf"}, {"png", "jpg", "jpeg", "webp", "bmp", "tiff"}, pdf_to_images)
_add({"pdf"}, {"txt"}, pdf_to_txt)
_add({"pdf"}, {"docx"}, pdf_to_docx)
_add({"gif"}, VIDEO_OUT, ffmpeg_convert, "ffmpeg")
_add(VIDEO_IN, VIDEO_OUT | {"gif"}, ffmpeg_convert, "ffmpeg")
_add(VIDEO_IN, set(AUDIO_ARGS), ffmpeg_convert, "ffmpeg")
_add(AUDIO_IN, set(AUDIO_ARGS), ffmpeg_convert, "ffmpeg")
_add({"txt", "md", "html"}, {"pdf"}, text_like_to_pdf)
_add({"txt", "md"}, {"html"}, text_like_to_html)
_add({"md", "html"}, {"txt"}, text_like_to_txt)
_add({"txt", "md", "html"}, {"docx"}, text_like_to_docx)
_add({"docx"}, {"txt"}, docx_to_txt)
_add({"docx"}, {"html"}, docx_to_html)
_add({"docx"}, {"pdf"}, docx_to_pdf)
_add({"csv", "xlsx", "json", "tsv"}, {"csv", "xlsx", "json", "tsv"}, data_convert)
_add(BOOK_IN, {"pdf"}, book_to_pdf)
_add(BOOK_IN, {"txt"}, pdf_to_txt)
_add(BOOK_IN, {"png", "jpg", "jpeg", "webp", "bmp", "tiff"}, pdf_to_images)
_add({"txt"}, {"pdf"}, text_like_to_pdf)
# LibreOffice: everything it is good at that isn't covered above
_WRITER_IN = {"doc", "docx", "odt", "rtf", "wps", "wpd", "dot", "dotx", "ott", "sxw"}
_WRITER_OUT = {"pdf", "docx", "doc", "odt", "rtf", "txt", "html"}
_CALC_IN = {"xls", "xlsx", "ods", "xlsm", "xlt", "xltx", "ots", "sxc"}
_CALC_OUT = {"pdf", "xlsx", "xls", "ods", "csv", "html"}
_IMPRESS_IN, _IMPRESS_OUT = {"ppt", "pptx", "odp", "pps", "ppsx", "pot", "potx", "sxi"}, {"pdf", "pptx", "ppt", "odp"}
_add(_WRITER_IN, _WRITER_OUT, lo_convert, "libreoffice")
_add(_CALC_IN, _CALC_OUT, lo_convert, "libreoffice")
_add(_IMPRESS_IN, _IMPRESS_OUT, lo_convert, "libreoffice")
_add({"txt"}, {"odt", "rtf", "doc"}, lo_convert, "libreoffice")


_FEATURES = {}


def _have_feature(fmt):
    """Whether this PC's picture library can handle a format that depends on an optional codec (AVIF, JPEG 2000)."""
    need = NEEDS_FEATURE.get(fmt)
    if need is None:
        return True
    if need not in _FEATURES:
        try:
            from PIL import features
            _FEATURES[need] = bool(features.check(need))
        except Exception:  # noqa: BLE001
            _FEATURES[need] = False
    return _FEATURES[need]


def can_read(ext):
    ext = norm(ext)
    if ext == "heic":
        return _register_heif()
    if not _have_feature(ext):
        return False
    return any(s == ext for s, _ in ROUTES)


def targets_for(ext):
    """Formats a file of this type can be turned into (including ones needing LibreOffice)."""
    ext = norm(ext)
    if ext == "heic" and not _register_heif():
        return set()
    return {d for (s, d) in ROUTES if s == ext and _have_feature(d)}


def sort_formats(formats):
    order = {f: i for i, f in enumerate(PREFERRED_ORDER)}
    return sorted(formats, key=lambda f: (order.get(f, 999), f))


def missing_requirement(src_ext, dst_ext):
    """Human text if this conversion can't run on this PC right now, else None."""
    route = ROUTES.get((norm(src_ext), norm_out(dst_ext)))
    if route is None:
        return f"can't convert .{norm(src_ext)} to .{norm_out(dst_ext)}"
    need = route[1]
    if need == "libreoffice" and not find_soffice():
        return "needs LibreOffice (free, libreoffice.org)"
    if need == "ffmpeg" and not find_ffmpeg():
        return "needs ffmpeg (re-run build.bat)"
    return None


def convert(src, dst_ext, out_dir, opts=None, stop=None, progress=lambda f: None):
    """Convert one file. Returns (list of output paths, note or None)."""
    src = Path(src)
    s, d = norm(src.suffix), norm_out(dst_ext)
    route = ROUTES.get((s, d))
    if route is None:
        raise ConvertError(f"Can't convert .{s or '?'} files to .{d}.")
    problem = missing_requirement(s, d)
    if problem:
        raise ConvertError(f"This conversion {problem}.")
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    result = route[0](src, Path(out_dir), d, opts or {}, stop, progress)
    outs, note = result if isinstance(result, tuple) else (result, None)
    return [Path(p) for p in outs], note


def combine_images_to_pdf(paths, out_dir, name=None):
    """All pictures in one PDF (one page each). Returns the PDF path."""
    paths = [Path(p) for p in paths]
    dst = _unique(out_dir, name or (paths[0].stem + " (combined)"), "pdf")
    images_to_pdf(paths, dst)
    return dst
