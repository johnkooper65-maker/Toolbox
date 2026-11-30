"""A hex view for any file the quick viewer has no better way to show (what makes "open any file" true). Only the rows on
screen are read and drawn, so a file of any size opens at once and scrolls smoothly. Offsets, hex bytes, text column,
go to an offset (Ctrl+G), find bytes or text (Ctrl+F)."""
import os
import re
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

PER_ROW = 16
WHEEL_ROWS = 3
CHUNK = 1 << 20

SIGNATURES = (
    (b"MZ", "Windows program (EXE / DLL)"), (b"\x7fELF", "Linux program (ELF)"), (b"SQLite format 3\x00", "SQLite database"),
    (b"%PDF-", "PDF document"), (b"PK\x03\x04", "ZIP-based file"), (b"Rar!", "RAR archive"), (b"7z\xbc\xaf", "7-Zip archive"),
    (b"\x89PNG", "PNG picture"), (b"\xff\xd8\xff", "JPEG picture"), (b"GIF8", "GIF picture"), (b"RIFF", "RIFF container (WAV / AVI / WebP)"),
    (b"OggS", "Ogg media"), (b"ID3", "MP3 sound"), (b"fLaC", "FLAC sound"), (b"\x1a\x45\xdf\xa3", "Matroska / WebM video"),
    (b"\xd0\xcf\x11\xe0", "Old Office file (DOC / XLS / PPT / MSI)"), (b"\x1f\x8b", "gzip data"), (b"BZh", "bzip2 data"),
    (b"\xfd7zXZ", "XZ data"), (b"MSCF", "Cabinet (CAB)"), (b"\xca\xfe\xba\xbe", "Java class / Mach-O"), (b"{\\rtf", "Rich text"),
    (b"\x00\x01\x00\x00\x00", "TrueType font"), (b"wOFF", "Web font"), (b"\x00\x00\x01\x00", "Windows icon (ICO)"),
    (b"BM", "Bitmap picture"), (b"L\x00\x00\x00\x01\x14\x02", "Windows shortcut (LNK)"), (b"regf", "Windows registry hive"),
    (b"\x80\x03", "Python pickle"), (b"\x00asm", "WebAssembly"), (b"dex\n", "Android Dalvik code"),
)


def describe(head, size):
    """A guess at what a file is from its first bytes (for the line above the hex view)."""
    for sig, name in SIGNATURES:
        if head.startswith(sig):
            return name
    if head[4:8] == b"ftyp":
        return "MP4 / MOV / M4A media"
    if head[257:262] == b"ustar":
        return "TAR archive"
    if size == 0:
        return "empty file"
    return "binary data"


def format_row(offset, data, per_row=PER_ROW):
    """'00000010  48 65 6c 6c ...   Hello...' for one row of bytes."""
    hexes = " ".join(f"{b:02x}" for b in data[:8])
    if len(data) > 8:
        hexes += "  " + " ".join(f"{b:02x}" for b in data[8:])
    width = per_row * 3 + 1
    text = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
    return f"{offset:08x}  {hexes:<{width}} {text}"


def parse_offset(s):
    """'0x1f40', '1F40h' or '8000' -> an int (None if it isn't one)."""
    s = s.strip().replace("_", "").replace(",", "")
    try:
        if s.lower().startswith("0x"):
            return int(s[2:], 16)
        if s.lower().endswith("h"):
            return int(s[:-1], 16)
        return int(s, 10)
    except ValueError:
        return None


def parse_needle(s, hexmode):
    """The bytes to look for: hex pairs ('DE AD be ef') or the text typed (UTF-8). None when it can't be read."""
    if hexmode:
        clean = re.sub(r"[\s,]|0x", "", s)
        if not clean or len(clean) % 2 or not re.fullmatch(r"[0-9a-fA-F]+", clean):
            return None
        return bytes.fromhex(clean)
    return s.encode("utf-8") if s else None


def find_in_file(path, needle, start, backwards=False):
    """Offset of the next (or previous) place `needle` occurs in the file, searched in pieces; None if there is none."""
    n = len(needle)
    if not n:
        return None
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if not backwards:
            pos = max(0, start)
            while pos < size:
                f.seek(pos)
                buf = f.read(CHUNK + n)
                i = buf.find(needle)
                if i >= 0:
                    return pos + i
                if len(buf) <= n:
                    break
                pos += CHUNK
            return None
        end = min(size, start + n - 1) if start >= 0 else size
        while end > 0:
            lo = max(0, end - CHUNK - n)
            f.seek(lo)
            buf = f.read(end - lo)
            i = buf.rfind(needle)
            if i >= 0:
                return lo + i
            if lo == 0:
                break
            end = lo + n - 1
    return None


class HexView:
    def __init__(self, parent, viewer, path):
        from toolbox_app import viewer as V
        self.V = V
        self.v, self.root = viewer, viewer.root
        self.path = path
        self.size = os.path.getsize(path)
        self.f = open(path, "rb")
        self.f.seek(0)
        self.head = self.f.read(512)
        self.kind = describe(self.head, self.size)
        self.total_rows = max(1, (self.size + PER_ROW - 1) // PER_ROW)
        self.top = 0
        self.rows = 30
        self.hit = None                               # (offset, length) of the last find
        self.alive = True
        self._job = None
        self.hexmode = tk.BooleanVar(value=True)
        self.frame = tk.Frame(parent, bg=V.BG)
        self.frame.pack(fill="both", expand=True)
        self._build()
        self.root.title(f"{Path(path).name}  -  Toolbox hex view")
        self.text.bind("<Configure>", self._resized)
        self.render()

    def _build(self):
        V = self.V
        head = tk.Frame(self.frame, bg=V.SURFACE)
        head.pack(side="top", fill="x")
        tk.Label(head, text=f"{Path(self.path).name}", bg=V.SURFACE, fg=V.FG, font=("Segoe UI", 11, "bold"), padx=10, pady=6).pack(side="left")
        tk.Label(head, text=f"{self.size:,} bytes   -   {self.kind}   -   no picture, sound or text view for this kind of file, so here are its bytes",
                 bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9)).pack(side="left", padx=4)
        bar = tk.Frame(self.frame, bg=V.SURFACE)
        bar.pack(side="top", fill="x")
        self.find_entry = tk.Entry(bar, bg=V.BG, fg=V.FG, insertbackground=V.FG, relief="flat", highlightthickness=1,
                                   highlightbackground=V.TRACK, highlightcolor=V.ACCENT, font=("Segoe UI", 10), width=28)
        tk.Label(bar, text="Find:", bg=V.SURFACE, fg=V.FG, font=("Segoe UI", 10), padx=8).pack(side="left")
        self.find_entry.pack(side="left", ipady=2, pady=4)
        for text, val in (("Hex", True), ("Text", False)):
            tk.Radiobutton(bar, text=text, variable=self.hexmode, value=val, bg=V.SURFACE, fg=V.FG, selectcolor=V.BG,
                           activebackground=V.SURFACE, activeforeground=V.FG, font=("Segoe UI", 9)).pack(side="left", padx=2)
        for text, cmd in (("Next", lambda: self.find(False)), ("Previous", lambda: self.find(True)), ("Go to offset...", self.goto)):
            tk.Button(bar, text=text, command=cmd, bg=V.BG, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG, relief="flat",
                      bd=0, padx=10, pady=2, cursor="hand2", font=("Segoe UI", 9)).pack(side="left", padx=3)
        self.note = tk.Label(bar, bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9), padx=8)
        self.note.pack(side="left")
        self.find_entry.bind("<Return>", lambda e: (self.find(False), "break")[1])
        self.find_entry.bind("<Shift-Return>", lambda e: (self.find(True), "break")[1])
        self.status = tk.Label(self.frame, bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9), anchor="w", padx=10)
        self.status.pack(side="bottom", fill="x")
        fam = next((f for f in ("Consolas", "Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono", "Courier New")
                    if f in set(tkfont.families(self.root))), "TkFixedFont")
        self.font = tkfont.Font(family=fam, size=11)
        body = tk.Frame(self.frame, bg=V.BG)
        body.pack(side="top", fill="both", expand=True)
        self.sb = tk.Scrollbar(body, command=self._scroll)
        self.sb.pack(side="right", fill="y")
        self.text = tk.Text(body, bg=V.BG, fg=V.FG, font=self.font, borderwidth=0, highlightthickness=0, wrap="none", padx=12, pady=6,
                            selectbackground=V.SELECT, selectforeground=V.FG, cursor="arrow", insertwidth=0, exportselection=True)
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("zero", foreground=V.MUTED)
        self.text.tag_configure("offset", foreground=V.ACCENT)
        self.text.tag_configure("hit", background=V.blend(V.BG, V.ACCENT, .5), foreground=V.FG)
        self.text.bind("<MouseWheel>", lambda e: (self._scroll("scroll", -WHEEL_ROWS if e.delta > 0 else WHEEL_ROWS, "units"), "break")[1])
        self.text.bind("<Button-4>", lambda e: (self._scroll("scroll", -WHEEL_ROWS, "units"), "break")[1])
        self.text.bind("<Button-5>", lambda e: (self._scroll("scroll", WHEEL_ROWS, "units"), "break")[1])
        self.text.bind("<Key>", self._key)
        self.text.bind("<Button-1>", lambda e: self.text.focus_set())
        for seq, fn in (("<Control-g>", self.goto), ("<Control-f>", lambda: self.find_entry.focus_set()), ("<F3>", lambda: self.find(False)),
                        ("<Shift-F3>", lambda: self.find(True))):
            self.root.bind(seq, lambda e, fn=fn: (fn(), "break")[1] if self.alive else None)
        self.text.focus_set()

    def _resized(self, _e=None):
        h = max(1, self.text.winfo_height() - 12)
        self.rows = max(4, h // max(1, self.font.metrics("linespace")))
        self._later()

    def _later(self):
        if self._job is None and self.alive:
            self._job = self.root.after(8, self._do)

    def _do(self):
        self._job = None
        if self.alive:
            self.render()

    def _key(self, e):
        k = e.keysym
        step = {"Up": -1, "Down": 1, "Prior": -self.rows + 1, "Next": self.rows - 1}.get(k)
        if step is not None:
            self.top = max(0, min(self.total_rows - 1, self.top + step))
            self._later()
        elif k == "Home" or (k == "Home" and e.state & 4):
            self.top = 0
            self._later()
        elif k == "End":
            self.top = max(0, self.total_rows - self.rows)
            self._later()
        elif e.state & 4:
            return None                              # Ctrl+C / Ctrl+A ...
        return "break"

    def _scroll(self, *args):
        if args[0] == "moveto":
            self.top = int(float(args[1]) * self.total_rows)
        elif args[0] == "scroll":
            n = int(args[1])
            self.top += n * (self.rows - 1 if args[2] == "pages" else 1)
        self.top = max(0, min(max(0, self.total_rows - 1), self.top))
        self._later()

    def read_rows(self, first, count):
        self.f.seek(first * PER_ROW)
        return self.f.read(count * PER_ROW)

    def render(self):
        t = self.text
        data = self.read_rows(self.top, self.rows)
        lines = []
        for i in range(0, len(data), PER_ROW):
            lines.append(format_row((self.top * PER_ROW) + i, data[i:i + PER_ROW]))
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", "\n".join(lines))
        for i, line in enumerate(lines, 1):
            t.tag_add("offset", f"{i}.0", f"{i}.8")
            row = data[(i - 1) * PER_ROW:i * PER_ROW]
            for j, b in enumerate(row):
                if b == 0:
                    col = 10 + j * 3 + (1 if j >= 8 else 0)
                    t.tag_add("zero", f"{i}.{col}", f"{i}.{col + 2}")
        if self.hit:
            off, n = self.hit
            for b in range(off, off + n):
                row, j = divmod(b, PER_ROW)
                if self.top <= row < self.top + self.rows:
                    ln = row - self.top + 1
                    col = 10 + j * 3 + (1 if j >= 8 else 0)
                    t.tag_add("hit", f"{ln}.{col}", f"{ln}.{col + 2}")
                    ac = 10 + PER_ROW * 3 + 2 + j
                    t.tag_add("hit", f"{ln}.{ac}", f"{ln}.{ac + 1}")
        t.configure(state="disabled")
        self.sb.set(self.top / self.total_rows, min(1.0, (self.top + self.rows) / self.total_rows))
        a = self.top * PER_ROW
        self.status.configure(text=f"Offset {a:#x} ({a:,})   -   rows {self.top + 1:,} to {min(self.total_rows, self.top + self.rows):,} of {self.total_rows:,}"
                                   f"   -   Ctrl+G go to an offset   Ctrl+F find")

    def goto(self):
        s = self.v_ask("Go to offset", f"Offset (decimal, or hex like 0x1F40), 0 - {max(0, self.size - 1):,}")
        if s is None:
            return
        off = parse_offset(s)
        if off is None or off < 0:
            self.note.configure(text="Not an offset", fg="#ff6b6b")
            return
        off = min(off, max(0, self.size - 1))
        self.top = max(0, off // PER_ROW - self.rows // 2)
        self.hit = (off, 1)
        self.render()

    def v_ask(self, title, label):
        V = self.V
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=V.SURFACE)
        win.transient(self.root)
        win.resizable(False, False)
        tk.Label(win, text=label, bg=V.SURFACE, fg=V.FG, font=("Segoe UI", 10), padx=14, pady=10).pack()
        e = tk.Entry(win, bg=V.BG, fg=V.FG, insertbackground=V.FG, relief="flat", highlightthickness=1,
                     highlightbackground=V.TRACK, highlightcolor=V.ACCENT, font=("Segoe UI", 11), width=24)
        e.pack(padx=14, ipady=3, pady=(0, 12))
        res = {"v": None}

        def ok(_e=None):
            res["v"] = e.get()
            win.destroy()
        e.bind("<Return>", ok)
        win.bind("<Escape>", lambda _e: win.destroy())
        win.update_idletasks()
        win.geometry(f"+{self.root.winfo_rootx() + 140}+{self.root.winfo_rooty() + 140}")
        e.focus_set()
        try:
            win.grab_set()
        except tk.TclError:
            pass
        self.root.wait_window(win)
        return res["v"]

    def find(self, backwards):
        needle = parse_needle(self.find_entry.get(), self.hexmode.get())
        if needle is None:
            self.note.configure(text="Type hex pairs like DE AD BE EF (or choose Text)" if self.hexmode.get() else "Type something to find",
                                fg="#ff6b6b")
            return
        cur = self.hit[0] if self.hit else self.top * PER_ROW
        start = cur - 1 if backwards else cur + 1
        pos = find_in_file(self.path, needle, start, backwards)
        if pos is None:                                           # wrap around
            pos = find_in_file(self.path, needle, self.size if backwards else 0, backwards)
        if pos is None:
            self.note.configure(text="Not found", fg="#ff6b6b")
            return
        self.hit = (pos, len(needle))
        self.top = max(0, pos // PER_ROW - self.rows // 2)
        self.note.configure(text=f"Found at {pos:#x}", fg=self.V.MUTED)
        self.render()

    def escape(self):
        return False

    def can_close(self):
        return True

    def destroy(self):
        self.alive = False
        try:
            self.f.close()
        except OSError:
            pass
        try:
            self.frame.destroy()
        except tk.TclError:
            pass
