"""Old Word (.doc) files and conversions between .doc / .docx / .pdf for the PDF editor.

Opening a .doc, best to worst:
  1. Microsoft Word itself (Windows, through its automation interface) - exact layout, pictures and tables
  2. LibreOffice (free) in the background - the same
  3. Toolbox's own reader of the old binary format - the text and paragraphs only (no pictures or layout)
Saving as .doc goes .docx -> .doc through Word or LibreOffice; saving as .docx from a PDF uses pdf2docx.
"""
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
WD_FORMATS = {"doc": 0, "docx": 16, "pdf": 17, "rtf": 6, "odt": 23}      # Word's SaveAs2 format numbers


class WordError(Exception):
    pass


# ------------------------------------------------------------------------------------------ tools on this PC
def word_installed():
    """Microsoft Word is on this (Windows) PC."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CLSID"):
            return True
    except OSError:
        return False


def find_soffice():
    from toolbox_app import convert_engine
    return convert_engine.find_soffice()


def can_convert():
    """True when .doc <-> .docx conversion is possible (Word or LibreOffice)."""
    return word_installed() or bool(find_soffice())


def _run(cmd, timeout, env=None):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, creationflags=NO_WINDOW, env=env)
    return proc.returncode, (proc.stdout + proc.stderr).decode("utf-8", "replace")


WORD_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$word = $null
try {
  $word = New-Object -ComObject Word.Application
  $word.Visible = $false
  $word.DisplayAlerts = 0
  $doc = $word.Documents.Open($env:TBX_SRC, $false, $true, $false)
  $doc.SaveAs2($env:TBX_DST, [int]$env:TBX_FMT)
  $doc.Close($false)
} finally {
  if ($word -ne $null) { $word.Quit() }
}
"""


def convert_with_word(src, dst, fmt):
    env = dict(os.environ, TBX_SRC=str(src), TBX_DST=str(dst), TBX_FMT=str(WD_FORMATS[fmt]))
    code, out = _run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", WORD_SCRIPT], 180, env)
    if code != 0 or not Path(dst).exists():
        raise WordError(f"Word couldn't convert it ({out.strip()[-200:] or 'no details'})")


LO_FILTERS = {"docx": "docx", "doc": "doc:MS Word 97", "pdf": "pdf", "odt": "odt", "rtf": "rtf"}


def convert_with_soffice(src, dst, fmt):
    soffice = find_soffice()
    if not soffice:
        raise WordError("LibreOffice isn't installed")
    tmp = Path(tempfile.mkdtemp(prefix="tbx_lo"))
    try:
        out = tmp / "out"
        out.mkdir()
        cmd = [soffice, f"-env:UserInstallation={(tmp / 'profile').as_uri()}", "--headless", "--norestore", "--convert-to",
               LO_FILTERS[fmt], "--outdir", str(out), str(src)]
        code, text = _run(cmd, 240)
        made = list(out.glob("*." + fmt))
        if not made:
            raise WordError(f"LibreOffice couldn't convert it ({text.strip()[-200:] or 'no details'})")
        shutil.move(str(made[0]), str(dst))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def convert(src, dst, fmt=None):
    """Convert a document file with Word (preferred) or LibreOffice. `fmt` = 'docx' / 'doc' / 'pdf'. Raises WordError."""
    fmt = fmt or Path(dst).suffix.lower().lstrip(".")
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    if word_installed():
        try:
            convert_with_word(src, dst, fmt)
            return dst
        except (WordError, OSError, subprocess.SubprocessError) as e:
            errors.append(str(e))
            dst.unlink(missing_ok=True)
    if find_soffice():
        try:
            convert_with_soffice(src, dst, fmt)
            return dst
        except (WordError, OSError, subprocess.SubprocessError) as e:
            errors.append(str(e))
    if not errors:
        raise WordError("This needs Microsoft Word or LibreOffice (free, libreoffice.org) installed.")
    raise WordError(errors[-1])


# ------------------------------------------------------------------------------------------ the old binary format, read directly
class CFB:
    """Just enough of the OLE 'compound file' container (what .doc / .xls / .ppt are inside) to read named streams."""
    FREE, END = 0xFFFFFFFF, 0xFFFFFFFE

    def __init__(self, data):
        if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            raise WordError("This isn't an old Word (.doc) file.")
        self.d = data
        ver = struct.unpack_from("<H", data, 26)[0]
        self.ssz = 1 << struct.unpack_from("<H", data, 30)[0]
        self.mssz = 1 << struct.unpack_from("<H", data, 32)[0]
        n_fat, dir_start, _, self.cutoff, mini_start, n_mini, difat_start, n_difat = struct.unpack_from("<IIIIIIII", data, 44)
        self.fat = self._read_fat(n_fat, difat_start, n_difat)
        self.dir = self._read_dir(dir_start)
        self.mini_fat = []
        if mini_start != self.END and n_mini:
            raw = self._chain(mini_start)
            self.mini_fat = list(struct.unpack(f"<{len(raw) // 4}I", raw[:len(raw) // 4 * 4]))
        root = self.dir[0]
        self.ministream = self._chain(root["start"]) if root["start"] != self.END else b""

    def _sector(self, n):
        o = (n + 1) * self.ssz
        return self.d[o:o + self.ssz]

    def _read_fat(self, n_fat, difat_start, n_difat):
        difat = list(struct.unpack_from("<109I", self.d, 76))
        s = difat_start
        for _ in range(n_difat):
            if s in (self.END, self.FREE):
                break
            sec = self._sector(s)
            vals = struct.unpack(f"<{self.ssz // 4}I", sec)
            difat.extend(vals[:-1])
            s = vals[-1]
        fat = []
        for s in difat[:n_fat] if n_fat < len(difat) else difat:
            if s in (self.END, self.FREE):
                continue
            sec = self._sector(s)
            fat.extend(struct.unpack(f"<{len(sec) // 4}I", sec[:len(sec) // 4 * 4]))
        return fat

    def _chain(self, start, limit=1 << 28):
        out, seen, s = [], 0, start
        while s not in (self.END, self.FREE) and s < len(self.fat) and seen < limit // self.ssz + 2:
            out.append(self._sector(s))
            s = self.fat[s]
            seen += 1
        return b"".join(out)

    def _read_dir(self, start):
        raw = self._chain(start)
        out = []
        for i in range(0, len(raw) - 127, 128):
            e = raw[i:i + 128]
            nlen = struct.unpack_from("<H", e, 64)[0]
            name = e[:max(0, nlen - 2)].decode("utf-16le", "replace")
            kind = e[66]
            left, right, child = struct.unpack_from("<III", e, 68)
            start_sec = struct.unpack_from("<I", e, 116)[0]
            size = struct.unpack_from("<Q", e, 120)[0] & 0xFFFFFFFF
            out.append({"name": name, "type": kind, "start": start_sec, "size": size, "left": left, "right": right, "child": child})
        if not out:
            raise WordError("This old Word file's directory couldn't be read.")
        return out

    def stream(self, name):
        for e in self.dir:
            if e["type"] == 2 and e["name"].lower() == name.lower():
                size = e["size"]
                if size < self.cutoff:
                    out, s = [], e["start"]
                    guard = 0
                    while s not in (self.END, self.FREE) and s < len(self.mini_fat) and guard < size // self.mssz + 3:
                        out.append(self.ministream[s * self.mssz:(s + 1) * self.mssz])
                        s = self.mini_fat[s]
                        guard += 1
                    return b"".join(out)[:size]
                return self._chain(e["start"])[:size]
        return None


def doc_text(path):
    """The text of an old Word (.doc) file as a list of paragraphs, read from its piece table (None-safe; raises WordError)."""
    data = Path(path).read_bytes()
    cfb = CFB(data)
    word = cfb.stream("WordDocument")
    if not word or len(word) < 0x1A2 + 8:
        raise WordError("This doesn't look like a Word document.")
    if struct.unpack_from("<H", word, 0)[0] != 0xA5EC:
        raise WordError("This doesn't look like a Word 97-2003 document.")
    flags = struct.unpack_from("<H", word, 0x0A)[0]
    if flags & 0x0100:
        raise WordError("This document is password-protected. Open it in Word or LibreOffice.")
    table = cfb.stream("1Table" if flags & 0x0200 else "0Table")
    if table is None:
        raise WordError("The document's text index is missing.")
    csw = struct.unpack_from("<H", word, 32)[0]
    pos = 34 + csw * 2
    cslw = struct.unpack_from("<H", word, pos)[0]
    pos += 2
    ccp_text = struct.unpack_from("<i", word, pos + 12)[0]
    pos += cslw * 4
    cb_rg = struct.unpack_from("<H", word, pos)[0]
    pos += 2
    fc_clx, lcb_clx = struct.unpack_from("<II", word, pos + 33 * 8) if cb_rg >= 34 else (0, 0)
    clx = table[fc_clx:fc_clx + lcb_clx]
    i = 0
    while i < len(clx) and clx[i] == 1:                     # skip the formatting-property entries
        i += 3 + struct.unpack_from("<H", clx, i + 1)[0]
    if i >= len(clx) or clx[i] != 2:
        raise WordError("The document's text index couldn't be read.")
    lcb = struct.unpack_from("<I", clx, i + 1)[0]
    plc = clx[i + 5:i + 5 + lcb]
    n = (len(plc) - 4) // 12
    cps = struct.unpack_from(f"<{n + 1}I", plc, 0)
    pieces = []
    total = 0
    for k in range(n):
        if total >= ccp_text > 0:
            break
        fc = struct.unpack_from("<I", plc, (n + 1) * 4 + k * 8 + 2)[0]
        count = cps[k + 1] - cps[k]
        if ccp_text > 0:
            count = min(count, ccp_text - total)
        if fc & 0x40000000:                                  # 8-bit text (Windows-1252)
            off = (fc & 0x3FFFFFFF) // 2
            pieces.append(word[off:off + count].decode("cp1252", "replace"))
        else:
            off = fc & 0x3FFFFFFF
            pieces.append(word[off:off + count * 2].decode("utf-16le", "replace"))
        total += count
    text = "".join(pieces)
    text = re.sub(r"\x13[^\x14\x15]*\x14", "", text)         # field codes: keep what the field shows
    text = text.replace("\x13", "").replace("\x14", "").replace("\x15", "")
    text = text.replace("\x07\x07", "\r").replace("\x07", "\t").replace("\x0b", "\n").replace("\x0c", "\n")
    text = re.sub(r"[\x00-\x08\x0e-\x1f]", "", text)
    paras = text.replace("\r\n", "\r").split("\r")
    while paras and not paras[-1].strip():
        paras.pop()
    return paras


def doc_to_html(path):
    """Plain-text HTML of an old .doc file (the last-resort reader)."""
    import html
    body = "".join(f"<p>{html.escape(p).replace(chr(10), '<br>').replace(chr(9), '    ') or '&nbsp;'}</p>" for p in doc_text(path))
    return f"<html><body>{body or '<p></p>'}</body></html>"


def doc_to_docx(path, work_dir):
    """A .docx copy of an old .doc (via Word or LibreOffice) inside work_dir. Raises WordError."""
    dst = Path(work_dir) / (Path(path).stem + ".docx")
    return convert(path, dst, "docx")


def pdf_bytes_to_docx(pdf_bytes, dst):
    """Write PDF bytes as a Word (.docx) file with pdf2docx (layout kept as well as it can); text only if that isn't installed."""
    dst = Path(dst)
    tmp = Path(tempfile.mkdtemp(prefix="tbx_pd"))
    try:
        src = tmp / "in.pdf"
        src.write_bytes(pdf_bytes)
        out = tmp / "out.docx"
        try:
            from pdf2docx import Converter
        except ImportError:
            Converter = None
        if Converter is not None:
            cv = Converter(str(src))
            try:
                cv.convert(str(out))
            finally:
                cv.close()
        else:
            import pymupdf
            import docx
            d = docx.Document()
            with pymupdf.open(str(src)) as pdf:
                for n, page in enumerate(pdf):
                    if n:
                        d.add_page_break()
                    for para in page.get_text().split("\n\n"):
                        para = para.replace("\n", " ").strip()
                        if para:
                            d.add_paragraph(para)
            d.save(str(out))
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(out), str(dst))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dst


def pdf_bytes_to_doc(pdf_bytes, dst):
    """Write PDF bytes as an old Word (.doc) file (goes through .docx, then Word / LibreOffice)."""
    if not can_convert():
        raise WordError("Saving as .doc needs Microsoft Word or LibreOffice (free, libreoffice.org). "
                        "Save as .docx or PDF instead.")
    tmp = Path(tempfile.mkdtemp(prefix="tbx_dd"))
    try:
        mid = pdf_bytes_to_docx(pdf_bytes, tmp / "mid.docx")
        convert(mid, dst, "doc")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return Path(dst)
