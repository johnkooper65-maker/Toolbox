"""The document behind the Word editor: reads a .docx into plain blocks (paragraphs with formatted runs, tables,
things it can only keep) and writes the blocks back INTO THE ORIGINAL DOCUMENT.

Nothing the editor doesn't show is lost: headers, footers, page setup, styles, numbering, comments... stay in the file,
because saving only swaps the body's paragraphs/tables, and a paragraph / table that wasn't changed is put back as the
very same XML it was read from (same pictures, fields, hyperlinks, spacing).  A paragraph that WAS changed is written
fresh, but starts from its old paragraph properties.

Block kinds
  Para    style name, alignment, list (kind, level, numId, format), items = [("t", text, fmt) | ("img", ref) | ("opq", ref)]
  TableB  grid of plain cell texts (cells nobody touched keep their formatting)
  OpaqueB something in the body the editor can't edit (a table of contents, a content control...): kept as it is
"""
import copy
import io
import re

try:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Emu, Pt, RGBColor
    from docx.text.paragraph import Paragraph
except ImportError:                                           # the tool shows a message instead
    docx = None

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
OBJ_CHAR = "▣"            # stands for something inside a line the editor keeps but can't show (footnote mark, equation...)
SOFT_BREAK = "↵"          # a line break inside a paragraph
PAGE_BREAK = "⤓"
ALIGNS = {"left": WD_ALIGN_PARAGRAPH.LEFT if docx else None, "center": WD_ALIGN_PARAGRAPH.CENTER if docx else None,
          "right": WD_ALIGN_PARAGRAPH.RIGHT if docx else None, "both": WD_ALIGN_PARAGRAPH.JUSTIFY if docx else None}
HIGHLIGHTS = {"yellow": "ffff00", "green": "00ff00", "cyan": "00ffff", "magenta": "ff00ff", "blue": "0000ff", "red": "ff0000",
              "darkBlue": "000080", "darkCyan": "008080", "darkGreen": "008000", "darkMagenta": "800080", "darkRed": "800000",
              "darkYellow": "808000", "darkGray": "808080", "lightGray": "c0c0c0", "black": "000000", "white": "ffffff"}
HIGHLIGHT_NAMES = {v: k for k, v in HIGHLIGHTS.items()}
SKIP_BODY = {"sectPr", "bookmarkStart", "bookmarkEnd", "proofErr", "permStart", "permEnd", "commentRangeStart",
             "commentRangeEnd", "moveFromRangeStart", "moveFromRangeEnd", "moveToRangeStart", "moveToRangeEnd"}


class WordModelError(Exception):
    pass


def available():
    return docx is not None


# ================================================================ block types
def fmt_tuple(d):
    return tuple(sorted((k, v) for k, v in d.items() if v not in (None, False, "")))


class Para:
    __slots__ = ("style", "align", "lst", "items", "src")

    def __init__(self, style="Normal", align=None, lst=None, items=None, src=None):
        self.style, self.align, self.lst = style, align, lst        # lst: None or (kind 'b'|'n', level, numId|None, numFmt)
        self.items = items if items is not None else []
        self.src = src

    def text(self):
        return "".join(i[1] if i[0] == "t" else OBJ_CHAR for i in self.items)

    def sig(self):
        return ("p", self.style, self.align, self.lst, tuple(self.merged()))

    def merged(self):
        """items with neighbouring text of the same look joined (the form saved and compared)."""
        out = []
        for it in self.items:
            if it[0] == "t":
                if not it[1]:
                    continue
                if out and out[-1][0] == "t" and out[-1][2] == it[2]:
                    out[-1] = ("t", out[-1][1] + it[1], it[2])
                    continue
                out.append(("t", it[1], tuple(it[2])))
            else:
                out.append(tuple(it))
        return out


class TableB:
    __slots__ = ("grid", "src")

    def __init__(self, grid, src=None):
        self.grid, self.src = [list(r) for r in grid], src

    def sig(self):
        return ("t", tuple(tuple(r) for r in self.grid))


class OpaqueB:
    __slots__ = ("label", "src")

    def __init__(self, label, src):
        self.label, self.src = label, src

    def sig(self):
        return ("o", self.src)


# ================================================================ reading
def _local(el):
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _val(el, default=None):
    return el.get(qn("w:val"), default) if el is not None else default


def _on(el):
    """A w:b / w:i style on-off element: present and not switched off."""
    return el is not None and (_val(el, "1") not in ("0", "false", "off"))


def _inside_skipped(run, para):
    el = run.getparent()
    while el is not None and el is not para:
        name = _local(el)
        if name in ("del", "txbxContent", "Fallback", "moveFrom", "delText"):
            return True
        el = el.getparent()
    return False


def read_fmt(rpr):
    """The look a run says for itself (no style lookups) as a dict of b i u s sz ff fg hl."""
    f = {}
    if rpr is None:
        return f
    if _on(rpr.find(qn("w:b"))):
        f["b"] = True
    if _on(rpr.find(qn("w:i"))):
        f["i"] = True
    u = rpr.find(qn("w:u"))
    if u is not None and _val(u, "single") not in ("none", "0", "false"):
        f["u"] = True
    if _on(rpr.find(qn("w:strike"))) or _on(rpr.find(qn("w:dstrike"))):
        f["s"] = True
    sz = rpr.find(qn("w:sz"))
    if sz is not None and (_val(sz) or "").isdigit():
        f["sz"] = int(_val(sz)) / 2
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is not None:
        name = fonts.get(qn("w:ascii")) or fonts.get(qn("w:hAnsi")) or fonts.get(qn("w:cs"))
        if name:
            f["ff"] = name
    col = rpr.find(qn("w:color"))
    if col is not None and re.fullmatch(r"[0-9A-Fa-f]{6}", _val(col, "") or ""):
        f["fg"] = _val(col).lower()
    hl = rpr.find(qn("w:highlight"))
    if hl is not None and _val(hl) in HIGHLIGHTS:
        f["hl"] = HIGHLIGHTS[_val(hl)]
    else:
        shd = rpr.find(qn("w:shd"))
        if shd is not None and re.fullmatch(r"[0-9A-Fa-f]{6}", shd.get(qn("w:fill"), "") or ""):
            f["hl"] = shd.get(qn("w:fill")).lower()
    return f


class DocModel:
    def __init__(self):
        self.doc = None                 # the python-docx document being edited (None = a plain text one with no file behind)
        self.blocks = []
        self.src = []                   # the body elements the blocks were read from (index = Para.src)
        self.src_sigs = []
        self.refs = {}                  # pictures / kept inline objects: ref -> {"el", "blob", "w", "h"}
        self._next_ref = 1
        self.defaults = {"ff": "Calibri", "sz": 11.0}
        self.plain = False              # only the text of an old .doc is here (no formatting could be read)
        self._style_cache = {}

    # ---------------------------------------------------------------- creating
    @classmethod
    def blank(cls):
        self = cls()
        self._require()
        self.doc = docx.Document()
        self._after_open()
        self.blocks = [Para()]
        return self

    @classmethod
    def from_paragraphs(cls, paragraphs):
        """Text only (what the old .doc reader gives): no file behind it, so saving starts a new document."""
        self = cls()
        self._require()
        self.doc = docx.Document()
        self._after_open()
        self.blocks = [Para(items=[("t", p, ())] if p else []) for p in paragraphs] or [Para()]
        self.plain = True
        return self

    @classmethod
    def open(cls, path):
        self = cls()
        self._require()
        try:
            self.doc = docx.Document(str(path))
        except Exception as exc:                                   # noqa: BLE001
            raise WordModelError("That doesn't look like a Word (.docx) file, or it is damaged.") from exc
        self._after_open()
        self._read_body()
        return self

    @staticmethod
    def _require():
        if docx is None:
            raise WordModelError("The Word editor needs the python-docx library, which isn't in this build.")

    def _after_open(self):
        self._style_ids = {}
        for st in self.doc.styles:
            try:
                self._style_ids[st.style_id] = st
            except Exception:                                      # noqa: BLE001
                pass
        root = self.doc.styles.element
        sz = root.xpath("w:docDefaults/w:rPrDefault/w:rPr/w:sz")
        if sz and (_val(sz[0]) or "").isdigit():
            self.defaults["sz"] = int(_val(sz[0])) / 2
        fonts = root.xpath("w:docDefaults/w:rPrDefault/w:rPr/w:rFonts")
        if fonts:
            name = fonts[0].get(qn("w:ascii"))
            if name:
                self.defaults["ff"] = name
        try:
            normal = self.doc.styles["Normal"]
            if normal.font.size:
                self.defaults["sz"] = normal.font.size.pt
            if normal.font.name:
                self.defaults["ff"] = normal.font.name
        except Exception:                                          # noqa: BLE001
            pass

    # ---------------------------------------------------------------- styles
    def style_names(self):
        """Paragraph styles to offer: the common ones first, then the rest the document has."""
        names = []
        try:
            for st in self.doc.styles:
                if st.type == 1 and st.name and st.name not in names:
                    names.append(st.name)
        except Exception:                                          # noqa: BLE001
            pass
        common = ["Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3", "Heading 4", "Heading 5",
                  "Heading 6", "Quote", "Intense Quote", "No Spacing"]
        return [n for n in common if n in names] + sorted(n for n in names if n not in common)

    def style_props(self, name):
        """What a paragraph style says (own and inherited): sz, b, i, ff, fg, align, before, after (pt), left (pt)."""
        if name in self._style_cache:
            return self._style_cache[name]
        props = {}
        chain = []
        try:
            st = self.doc.styles[name]
            while st is not None and len(chain) < 12:
                chain.append(st)
                st = st.base_style
        except Exception:                                          # noqa: BLE001
            chain = []
        for st in reversed(chain):                                 # the base first, so the style itself wins
            try:
                f = st.font
                if f.size:
                    props["sz"] = f.size.pt
                if f.bold is not None:
                    props["b"] = bool(f.bold)
                if f.italic is not None:
                    props["i"] = bool(f.italic)
                if f.name:
                    props["ff"] = f.name
                if f.color is not None and f.color.type is not None and f.color.rgb is not None:
                    props["fg"] = str(f.color.rgb).lower()
                pf = st.paragraph_format
                if pf.alignment is not None:
                    props["align"] = {v: k for k, v in ALIGNS.items()}.get(pf.alignment)
                if pf.space_before is not None:
                    props["before"] = pf.space_before.pt
                if pf.space_after is not None:
                    props["after"] = pf.space_after.pt
                if pf.left_indent is not None:
                    props["left"] = pf.left_indent.pt
            except Exception:                                      # noqa: BLE001
                continue
        self._style_cache[name] = props
        return props

    def _style_name_of(self, p):
        ppr = p.find(qn("w:pPr"))
        sid = _val(ppr.find(qn("w:pStyle"))) if ppr is not None else None
        st = self._style_ids.get(sid) if sid else None
        if st is None:
            return "Normal"
        return st.name or "Normal"

    def _style_numpr(self, style_name):
        """(numId, ilvl) a style carries (List Bullet, List Number...) or None."""
        try:
            st = self.doc.styles[style_name]
        except Exception:                                          # noqa: BLE001
            return None
        for _ in range(8):
            if st is None:
                return None
            ppr = st.element.find(qn("w:pPr"))
            num = ppr.find(qn("w:numPr")) if ppr is not None else None
            if num is not None:
                nid = _val(num.find(qn("w:numId")))
                ilvl = _val(num.find(qn("w:ilvl")), "0")
                return (nid, ilvl) if nid else None
            st = st.base_style
        return None

    # ---------------------------------------------------------------- numbering lookups
    def _numbering(self):
        try:
            return self.doc.part.numbering_part.element
        except Exception:                                          # noqa: BLE001
            return None

    def num_format(self, num_id, lvl):
        """(numFmt, start) of a list level, e.g. ('decimal', 1) or ('bullet', 1)."""
        root = self._numbering()
        if root is None or num_id is None:
            return ("bullet", 1)
        absid = root.xpath(f'w:num[@w:numId="{num_id}"]/w:abstractNumId/@w:val')
        if not absid:
            return ("decimal", 1)
        lv = root.xpath(f'w:abstractNum[@w:abstractNumId="{absid[0]}"]/w:lvl[@w:ilvl="{lvl}"]')
        if not lv:
            return ("decimal", 1)
        fmt = _val(lv[0].find(qn("w:numFmt")), "decimal")
        start = _val(lv[0].find(qn("w:start")), "1")
        return (fmt, int(start) if str(start).isdigit() else 1)

    def _list_of(self, p, style_name):
        ppr = p.find(qn("w:pPr"))
        num = ppr.find(qn("w:numPr")) if ppr is not None else None
        nid = ilvl = None
        if num is not None:
            nid = _val(num.find(qn("w:numId")))
            ilvl = _val(num.find(qn("w:ilvl")), "0")
            if nid == "0":
                return None
        if nid is None:
            sn = self._style_numpr(style_name)
            if sn is None:
                return None
            nid, ilvl = sn
        lvl = int(ilvl) if str(ilvl).isdigit() else 0
        fmt, _start = self.num_format(nid, lvl)
        return ("b" if fmt == "bullet" else "n", lvl, nid, fmt)

    # ---------------------------------------------------------------- reading the body
    def _new_ref(self, **kw):
        ref = self._next_ref
        self._next_ref += 1
        self.refs[ref] = kw
        return ref

    def _image_of(self, run):
        """(blob, width px, height px) of a picture inside this run, or None."""
        rid = None
        for el in run.iter():
            name = _local(el)
            if name == "blip":
                rid = el.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
                break
            if name == "imagedata":
                rid = el.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                break
        if not rid:
            return None
        try:
            blob = self.doc.part.related_parts[rid].blob
        except Exception:                                          # noqa: BLE001
            return None
        w = h = None
        for el in run.iter():
            if _local(el) == "extent" and el.get("cx"):
                try:
                    w, h = int(el.get("cx")) / 9525, int(el.get("cy")) / 9525
                except ValueError:
                    pass
                break
        return blob, w, h

    def _read_para(self, p, index):
        style = self._style_name_of(p)
        ppr = p.find(qn("w:pPr"))
        jc = _val(ppr.find(qn("w:jc"))) if ppr is not None else None
        align = {"left": "left", "start": "left", "center": "center", "right": "right", "end": "right", "both": "both",
                 "distribute": "both"}.get(jc)
        para = Para(style, align, self._list_of(p, style), [], index)
        for run in p.iter(qn("w:r")):
            if _inside_skipped(run, p):
                continue
            fmt = fmt_tuple(read_fmt(run.find(qn("w:rPr"))))
            text = []
            special = None
            for child in run:
                name = _local(child)
                if name == "t":
                    text.append(child.text or "")
                elif name == "tab":
                    text.append("\t")
                elif name in ("br", "cr"):
                    text.append(PAGE_BREAK if child.get(qn("w:type")) == "page" else SOFT_BREAK)
                elif name == "noBreakHyphen":
                    text.append("-")
                elif name in ("drawing", "pict", "object"):
                    special = special or ("img" if self._image_of(run) else "opq")
                elif name in ("footnoteReference", "endnoteReference", "sym", "ptab"):
                    special = special or "opq"
            if text:
                para.items.append(("t", "".join(text), fmt))
            if special == "img":
                blob, w, h = self._image_of(run)
                para.items.append(("img", self._new_ref(el=run, blob=blob, w=w, h=h)))
            elif special == "opq":
                para.items.append(("opq", self._new_ref(el=run)))
        para.items = para.merged()
        return para

    def _read_table(self, tbl, index):
        grid = []
        for tr in tbl.iterchildren(qn("w:tr")):
            row = []
            for tc in tr.iterchildren(qn("w:tc")):
                row.append("\n".join(self._cell_para_text(p) for p in tc.iterchildren(qn("w:p"))))
            grid.append(row)
        return TableB(grid, index)

    @staticmethod
    def _cell_para_text(p):
        out = []
        for run in p.iter(qn("w:r")):
            if _inside_skipped(run, p):
                continue
            for child in run:
                name = _local(child)
                if name == "t":
                    out.append(child.text or "")
                elif name == "tab":
                    out.append("\t")
                elif name in ("br", "cr"):
                    out.append(" ")
        return "".join(out)

    def _read_body(self):
        body = self.doc.element.body
        self.blocks, self.src, self.src_sigs = [], [], []
        for child in list(body.iterchildren()):
            name = _local(child)
            if name in SKIP_BODY:
                continue
            index = len(self.src)
            if name == "p":
                block = self._read_para(child, index)
            elif name == "tbl":
                block = self._read_table(child, index)
            else:
                label = "Table of contents" if name == "sdt" else "Part of the document the editor can't change"
                block = OpaqueB(label, index)
            self.src.append(copy.deepcopy(child))
            self.src_sigs.append(block.sig())
            self.blocks.append(block)
        if not self.blocks:
            self.blocks = [Para()]

    # ---------------------------------------------------------------- pictures for the editor
    def image(self, ref):
        """A PIL image of a picture block, or None."""
        info = self.refs.get(ref)
        if not info or not info.get("blob"):
            return None
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(info["blob"]))
            img.load()
            return img
        except Exception:                                          # noqa: BLE001
            return None

    def add_picture(self, path):
        """A new picture to put in a paragraph: returns its ref."""
        from PIL import Image
        blob = open(path, "rb").read()
        img = Image.open(io.BytesIO(blob))
        w, h = img.size
        scale = min(1.0, 480.0 / max(w, 1))
        return self._new_ref(el=None, blob=blob, w=w * scale, h=h * scale, name=str(path))

    # ================================================================ writing
    def save(self, path, blocks):
        """Write `blocks` (what the editor shows) into the document and save it as .docx. Afterwards the blocks are the
        new 'original': returns the saved size."""
        self._require()
        body = self.doc.element.body
        sect = body.find(qn("w:sectPr"))
        for child in list(body.iterchildren()):
            if child is not sect:
                body.remove(child)
        emitted = []
        for block in blocks:
            el = self._build(block)
            if sect is not None:
                sect.addprevious(el)
            else:
                body.append(el)
            emitted.append(el)
        base = len(self.src)                    # the list only grows: an older restore point still points at what it read
        for i, (block, el) in enumerate(zip(blocks, emitted)):
            block.src = base + i
            self.src.append(copy.deepcopy(el))
            self.src_sigs.append(block.sig())
        try:
            self.doc.save(str(path))
        except PermissionError:
            raise WordModelError("I can't write there - is the file open in another program, or the folder protected?") from None
        except OSError as exc:
            raise WordModelError(f"Saving failed ({exc.strerror or exc}).") from None
        self.blocks = blocks
        self.plain = False
        for ref, info in self.refs.items():                      # a new picture is now part of the file
            if info.get("el") is None:
                info["el"] = "saved"
        return len(open(path, "rb").read())

    def _build(self, block):
        if block.src is not None and block.src < len(self.src) and self.src_sigs[block.src] == block.sig():
            return copy.deepcopy(self.src[block.src])             # nobody touched it: exactly as it was
        if isinstance(block, OpaqueB):
            return copy.deepcopy(self.src[block.src])
        if isinstance(block, TableB):
            return self._build_table(block)
        return self._build_para(block)

    # ---- paragraphs
    def _parent(self):
        return self.doc._body

    def _build_para(self, para):
        old = self.src[para.src] if para.src is not None and para.src < len(self.src) else None
        if old is not None and _local(old) == "p":
            p = copy.deepcopy(old)
            for child in list(p):
                if _local(child) != "pPr":
                    p.remove(child)
        else:
            p = OxmlElement("w:p")
        wrap = Paragraph(p, self._parent())
        self._apply_para_props(wrap, p, para)
        for item in para.merged():
            if item[0] == "t":
                self._add_text(wrap, item[1], dict(item[2]))
            elif item[0] in ("img", "opq"):
                info = self.refs.get(item[1]) or {}
                el = info.get("el")
                if el is not None and not isinstance(el, str):
                    p.append(copy.deepcopy(el))
                elif item[0] == "img" and info.get("blob"):
                    run = wrap.add_run()
                    run.add_picture(io.BytesIO(info["blob"]), width=Emu(int((info.get("w") or 300) * 9525)))
                elif info.get("blob"):                           # a saved picture whose element was kept as "saved"
                    run = wrap.add_run()
                    run.add_picture(io.BytesIO(info["blob"]), width=Emu(int((info.get("w") or 300) * 9525)))
        return p

    def _apply_para_props(self, wrap, p, para):
        style_ok = True
        try:
            if para.style and para.style != "Normal":
                wrap.style = self.doc.styles[para.style]
            else:
                wrap.style = None
        except Exception:                                          # noqa: BLE001
            style_ok = False
        try:
            wrap.paragraph_format.alignment = ALIGNS.get(para.align) if para.align else None
        except Exception:                                          # noqa: BLE001
            pass
        ppr = p.get_or_add_pPr()
        if para.lst is None:
            ppr._remove_numPr()
            if style_ok and self._style_numpr(para.style or "Normal"):
                try:                                                # "List Bullet" with the bullet taken away is just Normal
                    wrap.style = None
                except Exception:                                  # noqa: BLE001
                    pass
        else:
            kind, lvl, num_id, _fmt = para.lst
            style_has = self._style_numpr(para.style or "Normal")
            if num_id is None or str(num_id) == "0":
                num_id = self.ensure_numbering(kind)
            if not (style_has and str(style_has[0]) == str(num_id) and int(style_has[1] or 0) == lvl):
                num = ppr.get_or_add_numPr()
                num.get_or_add_ilvl().val = lvl
                num.get_or_add_numId().val = int(num_id)

    def ensure_numbering(self, kind):
        """The numId of a bullet ('b') or numbered ('n') list in this document; makes one when there is none."""
        part = self.doc.part.numbering_part
        root = part.element
        want = "bullet" if kind == "b" else "decimal"
        for num in root.findall(qn("w:num")):
            nid = num.get(qn("w:numId"))
            fmt, _ = self.num_format(nid, 0)
            if fmt == want or (kind == "n" and fmt not in ("bullet", "none")):
                return int(nid)
        abstract_ids = [int(a.get(qn("w:abstractNumId"))) for a in root.findall(qn("w:abstractNum"))]
        num_ids = [int(n.get(qn("w:numId"))) for n in root.findall(qn("w:num"))]
        aid, nid = (max(abstract_ids) + 1 if abstract_ids else 0), (max(num_ids) + 1 if num_ids else 1)
        levels = []
        for i in range(9):
            if kind == "b":
                text, fmt, font = ("•", "◦", "▪")[i % 3], "bullet", ""
            else:
                text, fmt, font = f"%{i + 1}.", ("decimal", "lowerLetter", "lowerRoman")[i % 3], ""
            levels.append(
                f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{text}"/>'
                f'<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{720 * (i + 1)}" w:hanging="360"/></w:pPr></w:lvl>')
        from docx.oxml import parse_xml
        absnum = parse_xml(f'<w:abstractNum xmlns:w="{W_NS}" w:abstractNumId="{aid}"><w:multiLevelType w:val="hybridMultilevel"/>'
                           + "".join(levels) + "</w:abstractNum>")
        first_num = root.find(qn("w:num"))
        if first_num is not None:
            first_num.addprevious(absnum)
        else:
            root.append(absnum)
        root.append(parse_xml(f'<w:num xmlns:w="{W_NS}" w:numId="{nid}"><w:abstractNumId w:val="{aid}"/></w:num>'))
        return nid

    def _add_text(self, wrap, text, fmt):
        """Runs for a piece of text: tabs and line breaks become real tabs / breaks."""
        for piece in re.split(f"([\t{SOFT_BREAK}{PAGE_BREAK}])", text):
            if piece == "":
                continue
            run = wrap.add_run()
            if piece == "\t":
                run.add_tab()
            elif piece == SOFT_BREAK:
                run.add_break()
            elif piece == PAGE_BREAK:
                from docx.enum.text import WD_BREAK
                run.add_break(WD_BREAK.PAGE)
            else:
                run.text = piece
            self._apply_fmt(run, fmt)

    def _apply_fmt(self, run, fmt):
        f = run.font
        if fmt.get("b"):
            f.bold = True
        if fmt.get("i"):
            f.italic = True
        if fmt.get("u"):
            f.underline = True
        if fmt.get("s"):
            f.strike = True
        if fmt.get("sz"):
            f.size = Pt(fmt["sz"])
        if fmt.get("ff"):
            f.name = fmt["ff"]
            rpr = run._r.get_or_add_rPr()
            fonts = rpr.find(qn("w:rFonts"))
            if fonts is not None:
                fonts.set(qn("w:cs"), fmt["ff"])
        if fmt.get("fg"):
            f.color.rgb = RGBColor.from_string(fmt["fg"].upper())
        if fmt.get("hl"):
            name = HIGHLIGHT_NAMES.get(fmt["hl"])
            if name:
                from docx.enum.text import WD_COLOR_INDEX
                member = {"yellow": "YELLOW", "green": "BRIGHT_GREEN", "cyan": "TURQUOISE", "magenta": "PINK", "blue": "BLUE",
                          "red": "RED", "darkBlue": "DARK_BLUE", "darkCyan": "TEAL", "darkGreen": "GREEN",
                          "darkMagenta": "VIOLET", "darkRed": "DARK_RED", "darkYellow": "DARK_YELLOW",
                          "darkGray": "GRAY_50", "lightGray": "GRAY_25", "black": "BLACK", "white": "WHITE"}[name]
                f.highlight_color = getattr(WD_COLOR_INDEX, member)
            else:
                rpr = run._r.get_or_add_rPr()
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear")
                shd.set(qn("w:color"), "auto")
                shd.set(qn("w:fill"), fmt["hl"])
                rpr.append(shd)

    # ---- tables
    def _build_table(self, block):
        old = self.src[block.src] if block.src is not None and block.src < len(self.src) else None
        if old is not None and _local(old) == "tbl":
            tbl = copy.deepcopy(old)
        else:
            tbl = self._new_table(len(block.grid), max((len(r) for r in block.grid), default=1))
        rows = tbl.findall(qn("w:tr"))
        while len(rows) < len(block.grid):                       # a row was added: a copy of the last one, emptied
            new = copy.deepcopy(rows[-1])
            for tc in new.findall(qn("w:tc")):
                self._set_cell(tc, "")
            rows[-1].addnext(new)
            rows.append(new)
        for tr in rows[len(block.grid):]:
            tbl.remove(tr)
        rows = rows[:len(block.grid)]
        want_cols = max((len(r) for r in block.grid), default=1)
        for tr, cells in zip(rows, block.grid):
            tcs = tr.findall(qn("w:tc"))
            while len(tcs) < len(cells):
                new = copy.deepcopy(tcs[-1])
                self._set_cell(new, "")
                tcs[-1].addnext(new)
                tcs.append(new)
            for tc in tcs[len(cells):]:
                tr.remove(tc)
            for tc, text in zip(tcs, cells):
                if self._cell_text(tc) != text:
                    self._set_cell(tc, text)
        grid = tbl.find(qn("w:tblGrid"))
        if grid is not None:
            cols = grid.findall(qn("w:gridCol"))
            while len(cols) < want_cols and cols:
                new = copy.deepcopy(cols[-1])
                cols[-1].addnext(new)
                cols.append(new)
            for c in cols[want_cols:]:
                grid.remove(c)
        return tbl

    def _cell_text(self, tc):
        return "\n".join(self._cell_para_text(p) for p in tc.iterchildren(qn("w:p")))

    def _set_cell(self, tc, text):
        """Put text in a cell: the first paragraph and its first run's look are kept."""
        paras = list(tc.iterchildren(qn("w:p")))
        if not paras:
            paras = [OxmlElement("w:p")]
            tc.append(paras[0])
        lines = text.split("\n")
        while len(paras) < len(lines):
            new = copy.deepcopy(paras[-1])
            paras[-1].addnext(new)
            paras.append(new)
        for p in paras[len(lines):]:
            tc.remove(p)
        for p, line in zip(paras, lines):
            runs = [r for r in p.iter(qn("w:r")) if not _inside_skipped(r, p)]
            model = copy.deepcopy(runs[0].find(qn("w:rPr"))) if runs and runs[0].find(qn("w:rPr")) is not None else None
            for child in list(p):
                if _local(child) != "pPr":
                    p.remove(child)
            for piece in re.split("(\t)", line):
                if piece == "":
                    continue
                r = OxmlElement("w:r")
                if model is not None:
                    r.append(copy.deepcopy(model))
                if piece == "\t":
                    r.append(OxmlElement("w:tab"))
                else:
                    t = OxmlElement("w:t")
                    t.text = piece
                    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    r.append(t)
                p.append(r)

    def _new_table(self, rows, cols):
        t = self.doc.add_table(rows=rows, cols=cols)
        try:
            t.style = self.doc.styles["Table Grid"]
        except Exception:                                          # noqa: BLE001
            tblpr = t._tbl.tblPr
            borders = OxmlElement("w:tblBorders")
            for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
                b = OxmlElement(f"w:{side}")
                b.set(qn("w:val"), "single")
                b.set(qn("w:sz"), "4")
                b.set(qn("w:space"), "0")
                b.set(qn("w:color"), "808080")
                borders.append(b)
            tblpr.append(borders)
        el = t._tbl
        el.getparent().remove(el)
        return el
