"""A file explorer for archives (zip, rar, 7z, tar and friends) inside the quick viewer: folders on the left, what is in the
chosen folder on the right, extract everything or only what you pick, double-click a file to open it with whichever viewer or
editor handles it. Reading the list and unpacking run in the background, so the window never freezes."""
import hashlib
import secrets
from collections import OrderedDict
import os
import queue
import shutil
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import archive_engine as A
from toolbox_app import virtualdrag
from toolbox_app.rubberband import TreeBand

CHUNK_ROWS = 300                  # rows put into the list per slice, so a folder of 50,000 files still scrolls at once
CACHE_DAYS = 2
STAGE_MAX = 400_000_000           # selections bigger than this are unpacked when you copy / drag, not ahead of time
STAGE_DELAY_MS = 120              # how long a selection must stay put before it is quietly got ready
STAGE_KEEP_UNUSED = 2             # ready-but-never-used selections kept around


def cache_root():
    from toolbox_app.core import DATA_DIR
    return Path(DATA_DIR) / "arc_tmp"


def clean_cache(days=CACHE_DAYS, root=None):
    """Remove the folders this explorer unpacked for double-clicked files once they are a couple of days old."""
    root = Path(root) if root else cache_root()
    if not root.is_dir():
        return 0
    cutoff = time.time() - days * 86400
    n = 0
    for d in root.iterdir():
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
        except OSError:
            pass
    return n


def fmt_date(t):
    if not t:
        return ""
    try:
        y, mo, d, h, mi = (int(x) for x in tuple(t)[:5])
        return f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}" if y > 1900 else ""
    except (ValueError, TypeError):
        return ""


def default_dest(path):
    """Where 'Extract all' offers to put things: a new folder next to the archive, named after it."""
    p = Path(path)
    stem = p.name
    low = stem.lower()
    for ext in (".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst", ".tar.lz", ".tar.lzma"):
        if low.endswith(ext):
            stem = stem[:-len(ext)]
            break
    else:
        stem = p.stem
    return str(p.parent / (stem or "extracted"))


def unique_dir(path):
    """path, or 'path (2)', 'path (3)' ... when that folder already exists and isn't empty."""
    p = Path(path)
    if not p.exists() or (p.is_dir() and not any(p.iterdir())):
        return str(p)
    n = 2
    while True:
        q = p.with_name(f"{p.name} ({n})")
        if not q.exists():
            return str(q)
        n += 1


def cache_dir_for(archive_path, entry_name):
    key = hashlib.sha1(f"{os.path.abspath(archive_path)}|{os.path.getmtime(archive_path)}|{entry_name}".encode()).hexdigest()[:16]
    return cache_root() / key


def make_icons(root, scale=1.0):
    """Small folder / file / locked-file pictures for the lists (drawn with PIL, nothing to ship)."""
    from PIL import Image, ImageDraw, ImageTk
    s = max(16, int(round(16 * scale)))
    k = 4
    big = s * k
    out = {}

    def base():
        return Image.new("RGBA", (big, big), (0, 0, 0, 0))

    im = base()
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((big * .06, big * .24, big * .94, big * .86), radius=big * .08, fill=(240, 190, 70, 255))
    d.rounded_rectangle((big * .06, big * .16, big * .46, big * .36), radius=big * .06, fill=(226, 168, 48, 255))
    d.rounded_rectangle((big * .06, big * .34, big * .94, big * .86), radius=big * .08, fill=(250, 208, 96, 255))
    out["folder"] = im
    im = base()
    d = ImageDraw.Draw(im)
    d.polygon([(big * .2, big * .08), (big * .62, big * .08), (big * .82, big * .28), (big * .82, big * .92), (big * .2, big * .92)],
              fill=(236, 238, 242, 255), outline=(150, 156, 168, 255))
    d.polygon([(big * .62, big * .08), (big * .62, big * .28), (big * .82, big * .28)], fill=(190, 196, 208, 255))
    for y in (.46, .58, .70):
        d.rectangle((big * .3, big * y, big * .72, big * (y + .05)), fill=(170, 176, 188, 255))
    out["file"] = im
    im = out["file"].copy()
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((big * .46, big * .56, big * .92, big * .94), radius=big * .06, fill=(214, 150, 40, 255))
    d.arc((big * .53, big * .36, big * .85, big * .72), 180, 360, fill=(214, 150, 40, 255), width=int(big * .06))
    out["lock"] = im
    return {n: ImageTk.PhotoImage(i.resize((s, s), Image.LANCZOS), master=root) for n, i in out.items()}


class Progress:
    """The little window shown while unpacking: what is being written, a bar and a Stop button."""

    def __init__(self, parent, V, title, cancel):
        self.cancel = cancel
        self.top = tk.Toplevel(parent)
        self.top.title(title)
        self.top.configure(bg=V.BG)
        self.top.transient(parent.winfo_toplevel())
        self.top.resizable(False, False)
        self.top.protocol("WM_DELETE_WINDOW", self.stop)
        self.label = tk.Label(self.top, text="Starting...", bg=V.BG, fg=V.FG, font=("Segoe UI", 10), width=54, anchor="w", padx=16, pady=12)
        self.label.pack(fill="x")
        self.bar = ttk.Progressbar(self.top, length=420, mode="determinate", maximum=1000)
        self.bar.pack(padx=16)
        self.sub = tk.Label(self.top, text="", bg=V.BG, fg=V.MUTED, font=("Segoe UI", 9), anchor="w", padx=16)
        self.sub.pack(fill="x", pady=(4, 0))
        self.btn = tk.Button(self.top, text="Stop", command=self.stop, bg=V.SURFACE, fg=V.FG, activebackground=V.SELECT,
                             activeforeground=V.FG, relief="flat", bd=0, padx=18, pady=4, cursor="hand2", font=("Segoe UI", 10))
        self.btn.pack(pady=12)
        self.top.update_idletasks()
        try:
            p = parent.winfo_toplevel()
            x = p.winfo_rootx() + (p.winfo_width() - self.top.winfo_width()) // 2
            y = p.winfo_rooty() + (p.winfo_height() - self.top.winfo_height()) // 3
            self.top.geometry(f"+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            pass
        self.top.grab_set()

    def stop(self):
        self.cancel.set()
        self.label.configure(text="Stopping...")

    def update(self, done, total, name):
        self.bar["value"] = 1000 * min(1, done / total) if total else 0
        if name:
            self.label.configure(text=("Unpacking  " + name)[:80])
        self.sub.configure(text=f"{A.fmt_size(done)} of {A.fmt_size(total)}")

    def close(self):
        try:
            self.top.grab_release()
            self.top.destroy()
        except tk.TclError:
            pass


class ArchiveView:
    def __init__(self, parent, viewer, path):
        from toolbox_app import viewer as V
        self.V = V
        self.v, self.root = viewer, viewer.root
        self.path = str(path)
        self.arc = None
        self.tree = None
        self.cwd = ""
        self.alive = True
        self._ready = OrderedDict()               # selection -> files already unpacked, waiting to be copied / dragged
        self._pre = None                          # the selection being got ready right now
        self._vd_clip = None                      # the virtual-file offer last put on the clipboard (made when something pastes)
        self._vd_press = None
        self._vd_off = False
        self._pre_job = None
        self._copy_wait = False
        self.results = None                       # a list of Entry while a filter is on
        self.rows = []                            # what the right-hand list shows: [(name, is_dir, Entry|None)]
        self.row_of = {}                          # list item id -> row
        self.fill_job = None
        self.fill_gen = 0
        self.sort = ("name", False)
        self.busy = False
        self._prog = None
        self._quiet = False
        self.summary = ""
        self.cancel = threading.Event()
        self.q = queue.Queue()
        self.folder_ids = {}                      # folder path -> left tree item id
        self.frame = tk.Frame(parent, bg=V.BG)
        self.frame.pack(fill="both", expand=True)
        self.root.title(f"{Path(path).name}  -  Toolbox archive explorer")
        self._styles()
        try:
            from toolbox_app import dpi
            self.icons = make_icons(self.root, dpi.SCALE)
        except Exception:                                         # noqa: BLE001 - the lists work without pictures
            self.icons = {}
        self._build()
        self.say("Reading the archive...")
        threading.Thread(target=self._open_worker, args=(None,), daemon=True).start()
        threading.Thread(target=clean_cache, daemon=True).start()
        self.root.after(40, self._pump)

    # ------------------------------------------------------------------ look
    def _styles(self):
        V = self.V
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        try:
            from toolbox_app import dpi
            rh = dpi.px(24)
        except Exception:                                         # noqa: BLE001
            rh = 24
        st.configure("Arc.Treeview", background=V.BG, fieldbackground=V.BG, foreground=V.FG, borderwidth=0, rowheight=rh,
                     font=("Segoe UI", 10), bordercolor=V.BG, lightcolor=V.BG, darkcolor=V.BG, focuscolor=V.BG)
        st.layout("Arc.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        st.map("Arc.Treeview", background=[("selected", V.SELECT)], foreground=[("selected", V.FG)])
        st.configure("Arc.Treeview.Heading", background=V.SURFACE, foreground=V.FG, relief="flat", borderwidth=0,
                     font=("Segoe UI", 9, "bold"), padding=(8, 4))
        st.map("Arc.Treeview.Heading", background=[("active", V.TRACK)])
        for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
            st.configure(name, background=V.SURFACE, troughcolor=V.BG, bordercolor=V.BG, arrowcolor=V.MUTED, relief="flat",
                         lightcolor=V.SURFACE, darkcolor=V.SURFACE, gripcount=0)
            st.map(name, background=[("active", V.TRACK), ("pressed", V.TRACK)])
        st.configure("Horizontal.TProgressbar", background=V.ACCENT, troughcolor=V.SURFACE, bordercolor=V.SURFACE)

    def _button(self, parent, text, cmd):
        V = self.V
        return tk.Button(parent, text=text, command=cmd, bg=V.BG, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG,
                         relief="flat", bd=0, padx=12, pady=3, cursor="hand2", font=("Segoe UI", 10), disabledforeground=V.MUTED,
                         highlightthickness=0, takefocus=0)

    def _build(self):
        V = self.V
        bar = tk.Frame(self.frame, bg=V.SURFACE)
        bar.pack(side="top", fill="x")
        self.b_up = self._button(bar, "↑  Up", self.up)
        self.b_all = self._button(bar, "Extract all...", self.extract_all)
        self.b_sel = self._button(bar, "Extract selected...", self.extract_selected)
        self.b_open = self._button(bar, "Open", self.open_selected)
        for b in (self.b_up, self.b_all, self.b_sel, self.b_open):
            b.pack(side="left", padx=(6, 0), pady=5)
        self.filter_var = tk.StringVar()
        fe = tk.Entry(bar, textvariable=self.filter_var, bg=V.BG, fg=V.FG, insertbackground=V.FG, relief="flat", highlightthickness=1,
                      highlightbackground=V.TRACK, highlightcolor=V.ACCENT, font=("Segoe UI", 10), width=24)
        fe.pack(side="right", padx=8, ipady=3, pady=5)
        tk.Label(bar, text="Find:", bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 10)).pack(side="right")
        self.filter_entry = fe
        self.filter_var.trace_add("write", lambda *_: self._filter_soon())
        fe.bind("<Escape>", lambda e: (self.filter_var.set(""), self.list.focus_set(), "break")[1])
        self.where = tk.Label(self.frame, text="", bg=V.BG, fg=V.MUTED, font=("Segoe UI", 9), anchor="w", padx=10, pady=3)
        self.where.pack(side="top", fill="x")
        self.status = tk.Label(self.frame, bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9), anchor="w", padx=10, pady=2)
        self.status.pack(side="bottom", fill="x")
        pan = tk.PanedWindow(self.frame, orient="horizontal", bg=V.TRACK, sashwidth=4, bd=0, sashrelief="flat")
        pan.pack(side="top", fill="both", expand=True)
        left = tk.Frame(pan, bg=V.BG)
        self.dirs = ttk.Treeview(left, style="Arc.Treeview", show="tree", selectmode="browse")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.dirs.yview)
        self.dirs.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.dirs.pack(side="left", fill="both", expand=True)
        right = tk.Frame(pan, bg=V.BG)
        cols = ("size", "packed", "modified", "info")
        self.list = ttk.Treeview(right, style="Arc.Treeview", columns=cols, selectmode="extended")
        for c, t, w, anchor in (("#0", "Name", 340, "w"), ("size", "Size", 90, "e"), ("packed", "Packed", 90, "e"),
                                ("modified", "Modified", 130, "w"), ("info", "", 80, "w")):
            self.list.heading(c, text=t, anchor=anchor, command=(lambda k=c: self.sort_by(k)) if c != "info" else "")
            self.list.column(c, width=w, minwidth=40, anchor=anchor, stretch=(c == "#0"))
        sb2 = ttk.Scrollbar(right, orient="vertical", command=self.list.yview)
        self.list.configure(yscrollcommand=sb2.set)
        sb2.pack(side="right", fill="y")
        self.list.pack(side="left", fill="both", expand=True)
        pan.add(left, minsize=140, width=230)
        pan.add(right, minsize=300)
        self.dirs.bind("<<TreeviewSelect>>", self._dir_picked)
        self.dirs.bind("<<TreeviewOpen>>", self._dir_opened)
        self.list.bind("<Double-1>", lambda e: self._double(e))
        self.list.bind("<Return>", lambda e: (self.open_selected(), "break")[1])
        self.list.bind("<BackSpace>", lambda e: (self.up(), "break")[1])
        self.list.bind("<<TreeviewSelect>>", lambda e: self._sel_changed())
        self.list.bind("<Button-3>", self._menu)
        self._band = TreeBand(self.list, accent=lambda: V.ACCENT)
        self.list.bind("<ButtonPress-1>", self._band_press, add="+")
        self.list.bind("<B1-Motion>", self._band_motion, add="+")
        self.list.bind("<ButtonRelease-1>", self._band_release, add="+")
        self.list.bind("<Control-a>", lambda e: (self.list.selection_set(self.list.get_children()), "break")[1])
        self.dirs.bind("<Button-3>", self._dir_menu)
        self.list.bind("<Control-c>", self.copy_selected)
        self.list.bind("<Control-C>", self.copy_selected)
        self.list.bind("<Control-Insert>", self.copy_selected)
        self.dirs.bind("<Control-c>", self.copy_folder)
        self._setup_drag()
        for seq in ("<Control-f>",):
            self.root.bind(seq, lambda e: (self.filter_entry.focus_set(), "break")[1] if self.alive else None)
        self._buttons()

    # ------------------------------------------------------------------ opening
    def _open_worker(self, password):
        try:
            arc = A.open_archive(self.path, password)
            tree = arc.tree()                                     # built once; unpacking uses the same one
            self.q.put(("opened", arc, tree))
        except A.PasswordRequired as e:
            self.q.put(("need_password", str(e)))
        except Exception as e:                                    # noqa: BLE001
            self.q.put(("open_failed", str(e) or e.__class__.__name__))

    def _pump(self):
        if not self.alive:
            return
        try:
            while True:
                msg = self.q.get_nowait()
                getattr(self, "on_" + msg[0])(*msg[1:])
        except queue.Empty:
            pass
        except tk.TclError:
            return
        self.root.after(40, self._pump)

    def on_opened(self, arc, tree):
        self.arc, self.tree = arc, tree
        files = sum(1 for e in arc.entries if not e.is_dir)
        total = sum(e.size for e in arc.entries if not e.is_dir)
        self.summary = f"{files:,} file{'s' if files != 1 else ''}, {A.fmt_size(total)} unpacked"
        if arc.comment:
            self.summary += "   -   has a comment"
        self.dirs.delete(*self.dirs.get_children())
        top = f"{Path(self.path).name}"
        rid = self.dirs.insert("", "end", text=" " + top, image=self.icons.get("folder", ""), open=True, values=())
        self.folder_ids = {"": rid}
        self._fill_children("")
        self.dirs.selection_set(rid)
        self.go("")
        self._buttons()
        self.list.focus_set()

    def on_open_failed(self, msg):
        self.say(msg)
        self.where.configure(text="")
        self.busy = False
        self._buttons()
        messagebox.showerror("Can't open this archive", msg, parent=self.frame)

    def on_need_password(self, msg):
        pw = self.ask_password(msg)
        if pw is None:
            self.say(msg)
            return
        threading.Thread(target=self._open_worker, args=(pw,), daemon=True).start()

    def ask_password(self, msg="This archive is protected with a password."):
        V = self.V
        top = tk.Toplevel(self.frame)
        top.title("Password")
        top.configure(bg=V.BG)
        top.transient(self.root)
        top.resizable(False, False)
        tk.Label(top, text=msg, bg=V.BG, fg=V.FG, font=("Segoe UI", 10), padx=16, pady=10, justify="left", wraplength=360).pack()
        var = tk.StringVar()
        e = tk.Entry(top, textvariable=var, show="*", width=34, bg=V.SURFACE, fg=V.FG, insertbackground=V.FG, relief="flat",
                     highlightthickness=1, highlightbackground=V.TRACK, highlightcolor=V.ACCENT, font=("Segoe UI", 11))
        e.pack(padx=16, ipady=4)
        out = {"v": None}

        def ok(_e=None):
            out["v"] = var.get()
            top.destroy()
        row = tk.Frame(top, bg=V.BG)
        row.pack(pady=12)
        for text, cmd in (("OK", ok), ("Cancel", top.destroy)):
            self._button(row, text, cmd).pack(side="left", padx=6)
        e.bind("<Return>", ok)
        top.bind("<Escape>", lambda ev: top.destroy())
        top.update_idletasks()
        top.geometry(f"+{self.root.winfo_rootx() + 80}+{self.root.winfo_rooty() + 80}")
        e.focus_set()
        top.grab_set()
        self.root.wait_window(top)
        return out["v"]

    # ------------------------------------------------------------------ folders (left)
    def _fill_children(self, folder):
        """Put the subfolders of `folder` into the left tree (each gets a placeholder child so it can be opened)."""
        pid = self.folder_ids[folder]
        kids = self.dirs.get_children(pid)
        if kids and self.dirs.item(kids[0], "values") != ("__lazy__",):
            return
        for k in kids:
            self.dirs.delete(k)
        for name, _e in self.tree.folders(folder):
            full = f"{folder}/{name}" if folder else name
            iid = self.dirs.insert(pid, "end", text=" " + name, image=self.icons.get("folder", ""), values=(full,))
            self.folder_ids[full] = iid
            if self.tree.folders(full):
                self.dirs.insert(iid, "end", text="", values=("__lazy__",))

    def _dir_opened(self, _e=None):
        iid = self.dirs.focus()
        vals = self.dirs.item(iid, "values")
        if vals and vals[0] != "__lazy__":
            self._fill_children(vals[0])

    def _dir_picked(self, _e=None):
        sel = self.dirs.selection()
        if not sel or self.tree is None or self._quiet:
            return
        vals = self.dirs.item(sel[0], "values")
        folder = vals[0] if vals else ""
        if folder == "__lazy__":
            return
        if folder != self.cwd or self.results is not None:
            if self.results is None or not self.filter_var.get():
                self.go(folder, from_tree=True)

    def _reveal(self, folder):
        """Open the left tree down to `folder` and select it (without re-listing the right side)."""
        parts = folder.split("/") if folder else []
        cur = ""
        for p in parts:
            self._fill_children(cur)
            cur = f"{cur}/{p}" if cur else p
        iid = self.folder_ids.get(folder)
        if iid:
            parent = self.dirs.parent(iid)
            while parent:
                self.dirs.item(parent, open=True)
                parent = self.dirs.parent(parent)
            self._quiet = True
            self.dirs.selection_set(iid)
            self.dirs.see(iid)
            self.root.after_idle(lambda: setattr(self, "_quiet", False))

    # ------------------------------------------------------------------ the list (right)
    def go(self, folder, from_tree=False):
        if self.tree is None:
            return
        if self.filter_var.get():
            self.filter_var.set("")
        self.results = None
        self.cwd = folder
        if not from_tree:
            self._reveal(folder)
        self.rows = self.tree.listdir(folder)
        self._sort_rows()
        self._populate()
        shown = "/" + folder if folder else "/"
        self.where.configure(text=f"{Path(self.path).name}{shown}")
        self.say(f"{len(self.rows):,} item{'s' if len(self.rows) != 1 else ''} here   -   {self.summary}")
        self._buttons()

    def up(self):
        if self.tree is None or self.cwd == "" and self.results is None:
            return
        self.go(self.cwd.rsplit("/", 1)[0] if "/" in self.cwd else "")

    def _sort_rows(self):
        key, rev = self.sort

        def k(r):
            name, is_dir, e = r
            if key == "size":
                return e.size if e is not None else 0
            if key == "packed":
                return (e.packed or 0) if e is not None else 0
            if key == "modified":
                return tuple(e.mtime) if e is not None and e.mtime else ()
            return A.natural_key(name)
        folders = sorted((r for r in self.rows if r[1]), key=lambda r: A.natural_key(r[0]) if key != "modified" else k(r))
        files = sorted((r for r in self.rows if not r[1]), key=k, reverse=rev)
        if rev and key == "name":
            folders.reverse()
        self.rows = folders + files

    def sort_by(self, col):
        key = {"#0": "name"}.get(col, col)
        self.sort = (key, (not self.sort[1]) if self.sort[0] == key else False)
        self._sort_rows()
        self._populate()

    def _populate(self):
        self.fill_gen += 1
        gen = self.fill_gen
        self.row_of = {}
        self.list.delete(*self.list.get_children())
        self._fill_slice(gen, 0)

    def _fill_slice(self, gen, start):
        if gen != self.fill_gen or not self.alive:
            return
        rows = self.rows
        for i in range(start, min(len(rows), start + CHUNK_ROWS)):
            name, is_dir, e = rows[i]
            if is_dir:
                size = packed = ""
                mod = fmt_date(e.mtime) if e is not None else ""
                info = ""
                icon = self.icons.get("folder", "")
            else:
                size, packed = f"{e.size:,}", (f"{e.packed:,}" if e.packed is not None else "")
                mod, info = fmt_date(e.mtime), "Password" if e.encrypted else ""
                icon = self.icons.get("lock" if e.encrypted else "file", "")
            label = name if self.results is None else e.name
            iid = self.list.insert("", "end", text=" " + label, image=icon, values=(size, packed, mod, info))
            self.row_of[iid] = rows[i]
        if start + CHUNK_ROWS < len(rows):
            self.root.after(1, lambda: self._fill_slice(gen, start + CHUNK_ROWS))

    def _filter_soon(self):
        if self.fill_job is not None:
            self.root.after_cancel(self.fill_job)
        self.fill_job = self.root.after(180, self._apply_filter)

    def _apply_filter(self):
        self.fill_job = None
        if self.tree is None or not self.alive:
            return
        text = self.filter_var.get().strip()
        if not text:
            if self.results is not None:
                self.go(self.cwd)
            return
        hits = self.tree.search(text)
        self.results = hits
        self.rows = [(e.base, e.is_dir, e) for e in hits]
        self._populate()
        self.where.configure(text=f"Search results for \"{text}\"")
        self.say(f"{len(hits):,} match{'es' if len(hits) != 1 else ''}" + ("   (first 5,000 shown)" if len(hits) >= 5000 else ""))
        self._buttons()

    # ------------------------------------------------------------------ selection and buttons
    def selected(self):
        return [self.row_of[i] for i in self.list.selection() if i in self.row_of]

    def _sel_changed(self):
        self._buttons()
        self._sched_prestage()
        sel = self.selected()
        if sel and self.tree is not None:
            files = [r for r in sel if not r[1]]
            if files:
                self.say(f"{len(sel)} selected   -   {A.fmt_size(sum(r[2].size for r in files))}")

    def _buttons(self):
        ready = self.tree is not None and not self.busy
        has = ready and bool(self.selected())

        def st(b, on):
            b.configure(state="normal" if on else "disabled")
        st(self.b_all, ready)
        st(self.b_sel, has)
        st(self.b_open, has)
        st(self.b_up, ready and (self.cwd != "" or self.results is not None))

    def say(self, text):
        self.status.configure(text=text)

    def _double(self, e):
        iid = self.list.identify_row(e.y)
        if iid:
            self.open_selected()

    # ------------------------------------------------------------------ open a file from inside
    def open_selected(self):
        sel = self.selected()
        if not sel or self.busy:
            return
        name, is_dir, e = sel[0]
        if is_dir:
            self.go(e.name if e is not None else (f"{self.cwd}/{name}" if self.cwd else name))
            return
        self.open_entry(e)

    def open_entry(self, e, password=None):
        dest = cache_dir_for(self.path, e.name)
        target = A.safe_join(str(dest), e.base)
        if target and os.path.isfile(target) and os.path.getsize(target) == e.size:
            self._launch(target)
            return
        self.run_extract([e], str(dest), strip=e.parent, then=lambda: self._launch(A.safe_join(str(dest), e.base)),
                         title="Opening", quick=e.size < 4_000_000)

    def _launch(self, path):
        if not path or not os.path.exists(path):
            self.say("That file couldn't be opened.")
            return
        try:
            from toolbox_app import viewer as V
            V.spawn_view(path)
            self.say(f"Opened {Path(path).name}")
        except Exception as ex:                                   # noqa: BLE001
            messagebox.showerror("Couldn't open it", str(ex), parent=self.frame)

    # ------------------------------------------------------------------ extracting
    def extract_all(self):
        self.extract_dialog(None)

    def extract_selected(self):
        sel = self.selected()
        if sel:
            self.extract_dialog([r[2] if r[2] is not None else A.Entry(f"{self.cwd}/{r[0]}" if self.cwd else r[0], True) for r in sel])

    def extract_dialog(self, entries):
        if self.tree is None or self.busy:
            return
        V = self.V
        top = tk.Toplevel(self.frame)
        top.title("Extract")
        top.configure(bg=V.BG)
        top.transient(self.root)
        top.resizable(False, False)
        what = "everything in this archive" if entries is None else (f"{len(entries)} selected item{'s' if len(entries) != 1 else ''}")
        tk.Label(top, text=f"Extract {what} to:", bg=V.BG, fg=V.FG, font=("Segoe UI", 10), anchor="w", padx=16, pady=10).pack(fill="x")
        row = tk.Frame(top, bg=V.BG)
        row.pack(fill="x", padx=16)
        dest = tk.StringVar(value=default_dest(self.path) if entries is None else str(Path(self.path).parent))
        e = tk.Entry(row, textvariable=dest, width=56, bg=V.SURFACE, fg=V.FG, insertbackground=V.FG, relief="flat", highlightthickness=1,
                     highlightbackground=V.TRACK, highlightcolor=V.ACCENT, font=("Segoe UI", 10))
        e.pack(side="left", ipady=4, fill="x", expand=True)

        def browse():
            p = filedialog.askdirectory(parent=top, initialdir=str(Path(dest.get()).parent if not Path(dest.get()).is_dir() else dest.get()))
            if p:
                dest.set(os.path.normpath(p))
        self._button(row, "Browse...", browse).pack(side="left", padx=(8, 0))
        openafter = tk.BooleanVar(value=True)
        tk.Checkbutton(top, text="Show the folder when it's done", variable=openafter, bg=V.BG, fg=V.FG, selectcolor=V.SURFACE,
                       activebackground=V.BG, activeforeground=V.FG, font=("Segoe UI", 10)).pack(anchor="w", padx=12, pady=(8, 0))
        keep = tk.BooleanVar(value=True)
        if entries is not None:
            tk.Checkbutton(top, text="Keep the folders they were in", variable=keep, bg=V.BG, fg=V.FG, selectcolor=V.SURFACE,
                           activebackground=V.BG, activeforeground=V.FG, font=("Segoe UI", 10)).pack(anchor="w", padx=12)
        btns = tk.Frame(top, bg=V.BG)
        btns.pack(pady=14)

        def go(_e=None):
            d = dest.get().strip()
            if not d:
                return
            top.destroy()
            strip = None
            if entries is not None and not keep.get():
                strip = "*"
            st = self._ready_for(self._key(entries)) if entries is not None else None
            if st is not None and not self.busy:                  # already unpacked by selecting: just copy them across
                self._extract_from_stage(st, d, keep.get(), (lambda: self._reveal_folder(d)) if openafter.get() else None)
                return
            self.run_extract(entries, d, strip=strip, then=(lambda: self._reveal_folder(d)) if openafter.get() else None, title="Extracting")
        self._button(btns, "Extract", go).pack(side="left", padx=6)
        self._button(btns, "Cancel", top.destroy).pack(side="left", padx=6)
        e.bind("<Return>", go)
        top.bind("<Escape>", lambda ev: top.destroy())
        top.update_idletasks()
        top.geometry(f"+{self.root.winfo_rootx() + 60}+{self.root.winfo_rooty() + 70}")
        e.focus_set()
        e.select_range(0, "end")
        top.grab_set()

    def _extract_from_stage(self, st, dest, keep, then):
        """Extract selected, when the selection was already unpacked by selecting it: copy those files to `dest`."""
        self.busy = True
        self.cancel = threading.Event()
        self._buttons()
        self.say("Extracting...")
        tops = list(st["tops"])
        src = st["dest"]

        def work():
            try:
                os.makedirs(dest, exist_ok=True)
                if keep:
                    shutil.copytree(src, dest, dirs_exist_ok=True)
                else:
                    for t in tops:
                        name, n = os.path.basename(t), 1
                        target = os.path.join(dest, name)
                        while os.path.exists(target):             # same rule as the normal unpack: never overwrite by accident
                            n += 1
                            stem, ext = os.path.splitext(name)
                            target = os.path.join(dest, f"{stem} ({n}){ext}")
                        if os.path.isdir(t):
                            shutil.copytree(t, target)
                        else:
                            shutil.copy2(t, target)
                self.q.put(("extracted", None, then))
            except Exception as ex:                               # noqa: BLE001
                self.q.put(("extract_failed", None, None, str(ex) or ex.__class__.__name__))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ copy to the clipboard / drag out
    def _sel_entries(self):
        return [r[2] if r[2] is not None else A.Entry(f"{self.cwd}/{r[0]}" if self.cwd else r[0], True) for r in self.selected()]

    def _folder_entry(self):
        """The folder picked in the left-hand tree, as an entry (None = the top, i.e. everything)."""
        sel = self.dirs.selection()
        if not sel:
            return None
        vals = self.dirs.item(sel[0], "values")
        folder = vals[0] if vals and vals[0] != "__lazy__" else ""
        return (self.tree.by_name.get(folder) or A.Entry(folder, True)) if folder else None

    @staticmethod
    def _plan(entries, dest):
        """-> (strip, top-level paths or None). Items from one folder keep their names at the top of `dest`;
        items from different folders (search results) all land directly in `dest`."""
        parents = {e.parent for e in entries}
        if len(parents) == 1:
            strip = parents.pop()
            return strip, [os.path.join(dest, e.base) for e in entries]
        return "*", None

    @staticmethod
    def _tops(dest, tops):
        if tops is None:
            try:
                tops = [os.path.join(dest, n) for n in sorted(os.listdir(dest))]
            except OSError:
                tops = []
        return [p for p in tops if os.path.exists(p)]

    @staticmethod
    def _new_stage(prefix):
        d = cache_root() / f"{prefix}-{secrets.token_hex(5)}"
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    # ---- getting a selection ready ahead of time.  Selecting something quietly unpacks it in the background (keeping its
    # folders); Copy, drag-out and "Extract selected" then use those files at once instead of unpacking again.
    @staticmethod
    def _key(entries):
        return tuple(sorted(e.name for e in entries))

    @staticmethod
    def _stage_tops(dest, entries):
        tops = [A.safe_join(dest, e.name) for e in entries]
        if any(t is None for t in tops) or len({os.path.basename(t).lower() for t in tops}) != len(tops):
            return None                                           # two items with the same name: handled the old way
        return tops

    def _ready_for(self, key):
        st = self._ready.get(key)
        if st is None:
            return None
        if not all(os.path.exists(t) for t in st["tops"]):
            self._ready.pop(key, None)
            return None
        self._ready.move_to_end(key)
        return st

    def _sched_prestage(self):
        if self._pre_job is not None:
            try:
                self.root.after_cancel(self._pre_job)
            except tk.TclError:
                pass
            self._pre_job = None
        if not self.alive or self.tree is None:
            return
        try:
            self._pre_job = self.root.after(STAGE_DELAY_MS, self._prestage)
        except tk.TclError:
            pass

    def _prestage(self):
        self._pre_job = None
        if not self.alive or self.tree is None or self.arc is None or self.busy or self._copy_wait:
            return
        sel = self.selected()
        if not sel:
            return
        entries = self._sel_entries()
        key = self._key(entries)
        if self._ready_for(key) is not None:
            return
        pre = self._pre
        if pre is not None:
            if pre["key"] == key:
                return
            pre["cancel"].set()                                   # the selection moved on: stop, then start on the new one
            self._pre_job = self.root.after(150, self._prestage)
            return
        try:
            files = self.arc.want(entries)[0]
        except Exception:                                         # noqa: BLE001
            return
        if not files or sum(f.size for f in files) > STAGE_MAX:
            return
        dest = self._new_stage("stage")
        tops = self._stage_tops(dest, entries)
        if tops is None:
            shutil.rmtree(dest, ignore_errors=True)
            return
        cancel = threading.Event()
        box = {"done": False, "p": None}
        arc = self.arc

        def work():
            try:
                arc.extract(entries, dest, progress=lambda d, t, n: box.__setitem__("p", (d, t)), cancel=cancel)
                box["ok"] = True
            except Exception as ex:                               # noqa: BLE001 - cancelled, wrong password, ...: just not ready
                box["err"] = str(ex) or ex.__class__.__name__
            finally:
                box["done"] = True
        th = threading.Thread(target=work, daemon=True)
        self._pre = {"key": key, "dest": dest, "tops": tops, "cancel": cancel, "box": box, "thread": th}
        th.start()
        self.root.after(100, self._pre_check)

    def _pre_check(self):
        pre = self._pre
        if pre is None:
            return
        if not pre["box"]["done"]:
            if self.alive:
                try:
                    self.root.after(100, self._pre_check)
                except tk.TclError:
                    pass
            return
        self._finish_pre(pre)
        if self.alive and self.selected() and self._key(self._sel_entries()) != pre["key"]:
            self._sched_prestage()

    def _finish_pre(self, pre):
        if self._pre is not pre:
            return
        self._pre = None
        if pre["box"].get("ok") and self.alive:
            self._ready[pre["key"]] = {"dest": pre["dest"], "tops": pre["tops"], "used": False}
            self._evict()
        else:
            shutil.rmtree(pre["dest"], ignore_errors=True)

    def _evict(self):
        """Keep only the last couple of selections nobody has copied or dragged (those that were are left for the
        2-day clean-up, because Explorer may still be pasting from them)."""
        unused = [k for k, v in self._ready.items() if not v["used"]]
        for k in (unused[:-STAGE_KEEP_UNUSED] if len(unused) > STAGE_KEEP_UNUSED else []):
            shutil.rmtree(self._ready[k]["dest"], ignore_errors=True)
            self._ready.pop(k, None)

    def _stop_prestage(self, wait=True):
        """Call before anything else uses the archive: an archive can only be read by one thing at a time."""
        pre = self._pre
        if pre is None:
            return
        pre["cancel"].set()
        t0 = time.time()
        while wait and not pre["box"]["done"] and time.time() - t0 < 10:
            time.sleep(0.01)
        if pre["box"]["done"]:
            self._finish_pre(pre)

    def _remember(self, key, dest, tops):
        """Files unpacked for a copy / drag are kept for next time too."""
        self._ready[key] = {"dest": dest, "tops": tops, "used": True}
        self._ready.move_to_end(key)

    def copy_selected(self, _e=None):
        """Ctrl+C / Copy: put the selection on the clipboard as real files (ready ones go at once)."""
        if self.tree is None or self.busy:
            return "break"
        entries = self._sel_entries()
        if entries:
            self._copy_entries(entries)
        return "break"

    def copy_folder(self, _e=None):
        if self.tree is None or self.busy:
            return "break"
        e = self._folder_entry()
        self._copy_entries([e] if e is not None else None)
        return "break"

    def _copy_entries(self, entries):
        if entries is not None:
            key = self._key(entries)
            st = self._ready_for(key)
            if st is not None:
                self._copy_ready(st)
                return
            if self._vd_copy(entries):                            # at once; unpacked while it is pasted
                return
            if self._pre is not None and self._pre["key"] == key and not self._copy_wait:
                self._wait_copy(entries, key)
                return
        self._stop_prestage()
        if entries is None:                                       # the whole archive
            dest = self._new_stage("copy")
            self.run_extract(None, dest, title="Copying", then=lambda: self._to_clipboard(self._tops(dest, None)))
            return
        dest = self._new_stage("stage")
        tops = self._stage_tops(dest, entries)
        quick = all(not e.is_dir and e.size < 4_000_000 for e in entries)
        if tops is None:                                          # same name from different folders: flat, renamed
            strip, _t = self._plan(entries, dest)
            self.run_extract(entries, dest, strip="*" if strip == "*" else (strip or None),
                             then=lambda: self._to_clipboard(self._tops(dest, _t)), title="Copying", quick=quick)
            return
        key = self._key(entries)

        def done():
            self._remember(key, dest, tops)
            self._to_clipboard([t for t in tops if os.path.exists(t)])
        self.run_extract(entries, dest, then=done, title="Copying", quick=quick)

    def _copy_ready(self, st):
        st["used"] = True
        self._to_clipboard([t for t in st["tops"] if os.path.exists(t)])

    def _wait_copy(self, entries, key):
        """The selection is being got ready right now: copy the moment it is done."""
        self._copy_wait = True

        def poll():
            pre = self._pre
            if not self.alive:
                self._copy_wait = False
                return
            if pre is not None and pre["key"] == key and not pre["box"]["done"]:
                p = pre["box"].get("p")
                if p and p[1]:
                    self.say(f"Getting the files ready...  {min(99, 100 * p[0] // max(1, p[1]))}%")
                else:
                    self.say("Getting the files ready...")
                self.root.after(60, poll)
                return
            if pre is not None and pre["key"] == key:
                self._finish_pre(pre)
            self._copy_wait = False
            st = self._ready_for(key)
            if st is not None:
                self._copy_ready(st)
            else:                                                 # it failed (password, ...): the normal way, with its messages
                self._copy_entries(entries)
        poll()

    def _to_clipboard(self, paths):
        try:
            from toolbox_app import fileclip
            ok = fileclip.copy_files(paths, self.root.winfo_id())
        except Exception:                                         # noqa: BLE001
            ok = False
        if ok:
            self.say(f"Copied {len(paths)} item{'s' if len(paths) != 1 else ''}  -  paste with Ctrl+V in any folder")
        else:
            self.say("Couldn't put the files on the clipboard. Use Extract instead.")

    # drag files out of the window into Explorer (needs the optional tkinterdnd2 package; Copy works without it)
    def _setup_drag(self):
        self.drag_ok = False
        self._pressed = None
        self._vd_press = None
        self._vd_off = False
        tkdnd = False
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
            TkinterDnD._require(self.root)
            self.list.drag_source_register(1, DND_FILES)
            self.list.dnd_bind("<<DragInitCmd>>", self._drag_init)
            self._dnd_files = DND_FILES
            tkdnd = True
        except Exception:                                         # noqa: BLE001 - no tkinterdnd2: only the virtual drag (if any)
            pass
        virtual = virtualdrag.available()
        vtag = f"ArcVirtualDrag{id(self)}"
        if not tkdnd and not virtual:                             # no drag-out, everything else still works
            return
        self.drag_ok = True
        # a plain click on one of several selected rows must not shrink the selection before you can drag them all
        tags = list(self.list.bindtags())
        tag = f"ArcKeepSelection{id(self)}"                       # one per window: bind_class replaces earlier bindings of the same name
        i = tags.index("Treeview") if "Treeview" in tags else len(tags)
        tags.insert(i, tag)
        if virtual:
            tags.insert(0, vtag)                      # first in line: it can take the drag before tkdnd sees the motion
        self.list.bindtags(tuple(tags))
        self.list.bind_class(tag, "<ButtonPress-1>", self._press)
        self.list.bind_class(tag, "<ButtonRelease-1>", self._release)
        if virtual:
            self.list.bind_class(vtag, "<ButtonPress-1>", self._vd_down)
            self.list.bind_class(vtag, "<B1-Motion>", self._vd_motion)
            self.list.bind_class(vtag, "<ButtonRelease-1>", lambda e: setattr(self, "_vd_press", None))

    # ---- WinRAR-style drag and copy: the files are offered at once and only unpacked when the drop place asks for them
    def _vd_down(self, e):
        iid = self.list.identify_row(e.y)
        self._vd_press = (e.x, e.y) if iid else None
        return None

    def _vd_motion(self, e):
        p = self._vd_press
        if p is None or self._vd_off or not e.state & 0x100:
            return None
        if abs(e.x - p[0]) < 8 and abs(e.y - p[1]) < 8:
            return None
        self._vd_press = None
        self._pressed = None
        if self._virtual_drag():
            return "break"
        self._vd_off = True                                       # it can't run here: the older way takes over from now on
        return None

    def _vd_offer(self, entries):
        if self.tree is None or self.arc is None:
            return None
        built = virtualdrag.build_items(entries, self.tree)
        if built is None:
            return None
        items, tops = built
        return virtualdrag.Offer(items, tops, lambda: self._vd_ensure(entries))

    def _vd_ensure(self, entries):
        """Called when the drop place asks for the files: the folder they are unpacked in (waits for / does the unpacking)."""
        key = self._key(entries)
        st = self._ready_for(key)
        if st is None:
            pre = self._pre
            if pre is not None:
                if pre["key"] != key:
                    pre["cancel"].set()                           # busy with something else: stop that, this one matters now
                t0 = time.time()
                while not pre["box"]["done"] and time.time() - t0 < 3600:
                    time.sleep(0.02)
                self._finish_pre(pre)
                st = self._ready_for(key)
        if st is None:
            dest = self._new_stage("stage")
            tops = self._stage_tops(dest, entries)
            if tops is None:
                shutil.rmtree(dest, ignore_errors=True)
                raise A.ArchiveError("Two of these have the same name")
            try:
                self.arc.extract(entries, dest, cancel=threading.Event())
            except Exception:
                shutil.rmtree(dest, ignore_errors=True)
                raise
            self._remember(key, dest, tops)
            st = self._ready.get(key)
        st["used"] = True
        return st["dest"]

    def _virtual_drag(self):
        """Start the drag at once. False = it couldn't start (the caller uses the older way)."""
        if self.tree is None or self.busy or not self.selected() or not virtualdrag.available():
            return False
        entries = self._sel_entries()
        offer = self._vd_offer(entries)
        if offer is None:
            return False
        self._prestage_now()
        self.say(f"Dragging {len(entries)} item{'s' if len(entries) != 1 else ''}  -  drop them in a folder to copy them")
        ok = virtualdrag.start_drag(offer)
        if ok and offer.error is not None:
            self.say("Couldn't unpack the files: " + (str(offer.error) or offer.error.__class__.__name__))
        return ok

    def _prestage_now(self):
        """Don't wait for the pause after selecting: the files are wanted now."""
        if self._pre_job is not None:
            try:
                self.root.after_cancel(self._pre_job)
            except tk.TclError:
                pass
            self._pre_job = None
        self._prestage()

    def _vd_copy(self, entries):
        """Ctrl+C: put the selection on the clipboard as virtual files (nothing is unpacked until it is pasted)."""
        if not virtualdrag.available():
            return False
        offer = self._vd_offer(entries)
        if offer is None or not virtualdrag.copy_to_clipboard(offer):
            return False
        self._vd_clip = offer
        self._prestage_now()
        n = len(entries)
        self.say(f"Copied {n} item{'s' if n != 1 else ''}  -  paste with Ctrl+V in any folder")
        return True

    def _flush_virtual_clipboard(self):
        """Closing the window while the copied files are still on the clipboard: make them real files, so pasting later works."""
        offer, self._vd_clip = self._vd_clip, None
        if offer is None:
            return
        try:
            if not virtualdrag.clipboard_is_current():
                return
            paths = offer.top_paths()
            if paths:
                from toolbox_app import fileclip
                fileclip.copy_files(paths, self.root.winfo_id())
        except Exception:                                         # noqa: BLE001
            pass

    # ---- drag a box over the files to select them (from empty space, the last column, or anywhere when files
    #      can't be dragged out of the window anyway)
    def _band_press(self, e):
        L = self.list
        if L.identify_region(e.x, e.y) in ("heading", "separator"):
            return None
        iid = L.identify_row(e.y)
        if iid and getattr(self, "drag_ok", False) and L.identify_column(e.x) != "#4":
            return None                                          # a row: dragging it carries the files out
        ctrl = bool(e.state & 0x4)
        base = L.selection() if ctrl else ()
        if not self._band.press(e, base=base):
            return None
        self._vd_press = None
        self._pressed = None
        self._band_moved = False
        if not iid:
            if not ctrl:
                L.selection_remove(L.selection())
            L.focus_set()
            return "break"
        return None                                              # on a row: a plain click still selects it

    def _band_motion(self, e):
        if self._band.start is not None and self._band.motion(e):
            self._band_moved = True
            return "break"
        return None

    def _band_release(self, e):
        if self._band.start is not None and self._band.release(e):
            self.list.focus_set()
            return "break"
        self._band.cancel()
        return None

    def _press(self, e):
        self._pressed = None
        iid = self.list.identify_row(e.y)
        if iid and iid in self.list.selection() and len(self.list.selection()) > 1 and not (e.state & 0x5):
            self._pressed = iid
            self.list.focus_set()
            return "break"
        return None

    def _release(self, e):
        iid, self._pressed = self._pressed, None
        if iid and self.list.identify_row(e.y) == iid:
            self.list.selection_set(iid)

    def _drag_init(self, event):
        """Called when you start dragging.  Files that are already unpacked (selecting got them ready) are handed to
        Windows at once; otherwise they are unpacked right now while the mouse button is still down."""
        refuse = "refuse_drop"
        try:
            from tkinterdnd2 import COPY
        except Exception:                                         # noqa: BLE001
            return refuse
        if self.tree is None or self.busy or not self.selected():
            return refuse
        self._pressed = None
        entries = self._sel_entries()
        key = self._key(entries)
        st = self._ready_for(key)
        if st is None and self._pre is not None and self._pre["key"] == key:
            pre = self._pre                                       # nearly there: wait for it
            self.say("Getting the files ready to drag...")
            while self._pre is pre and not pre["box"]["done"]:
                self.root.update()
                p = pre["box"].get("p")
                if p and p[1]:
                    self.say(f"Getting the files ready to drag...  {min(99, 100 * p[0] // max(1, p[1]))}%")
                time.sleep(0.01)
            if self._pre is pre:
                self._finish_pre(pre)
            st = self._ready_for(key)
        if st is not None:
            st["used"] = True
            paths = [t for t in st["tops"] if os.path.exists(t)]
            if paths:
                self.say(f"Dragging {len(paths)} item{'s' if len(paths) != 1 else ''}  -  drop them in a folder to copy them")
                return (COPY, self._dnd_files, tuple(paths))
        self._stop_prestage()
        dest = self._new_stage("stage")
        tops = self._stage_tops(dest, entries)
        flat = tops is None
        strip = None
        if flat:
            strip, tops = self._plan(entries, dest)
        box = {}

        def work():
            try:
                if flat and strip == "*":
                    _flat_extract(self.arc, self.arc.want(entries)[0], dest, lambda d, t, n: box.__setitem__("p", (d, t)),
                                  threading.Event())
                else:
                    self.arc.extract(entries, dest, progress=lambda d, t, n: box.__setitem__("p", (d, t)),
                                     cancel=threading.Event(), strip=(strip or None) if flat else None)
            except A.PasswordRequired:
                box["pw"] = True
            except Exception as ex:                               # noqa: BLE001
                box["err"] = str(ex) or ex.__class__.__name__
        self.busy = True
        self._buttons()
        self.say("Getting the files ready to drag...")
        th = threading.Thread(target=work, daemon=True)
        th.start()
        try:
            while th.is_alive():
                self.root.update()
                p = box.get("p")
                if p and p[1]:
                    self.say(f"Getting the files ready to drag...  {min(99, 100 * p[0] // max(1, p[1]))}%")
                time.sleep(0.01)
        finally:
            self.busy = False
            self._buttons()
        if box.get("pw"):
            self.say("This archive needs its password: open or extract one file first, then drag.")
            return refuse
        if box.get("err"):
            self.say("Couldn't get the files ready: " + box["err"])
            return refuse
        paths = self._tops(dest, tops)
        if not paths:
            return refuse
        if not flat:
            self._remember(key, dest, paths)
        self.say(f"Dragging {len(paths)} item{'s' if len(paths) != 1 else ''}  -  drop them in a folder to copy them")
        return (COPY, self._dnd_files, tuple(paths))

    def _reveal_folder(self, d):
        try:
            if os.name == "nt":
                os.startfile(d)                                   # noqa: S606
            else:
                import subprocess
                subprocess.Popen(["xdg-open", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:                                         # noqa: BLE001
            pass

    def run_extract(self, entries, dest, strip=None, then=None, title="Extracting", quick=False, _retry=0):
        """Unpack in a thread; shows a progress window (not for a small single file, which just opens)."""
        if self.busy:
            return
        self._stop_prestage()                                     # the archive is read by one thing at a time
        self.busy = True
        self.cancel = threading.Event()
        self._buttons()
        arc = self.arc
        wipe = strip == "*"
        if wipe:                                                  # "don't keep folders": each file lands directly in dest
            strip = None
        prog = None if quick else Progress(self.frame, self.V, title, self.cancel)
        self.say(title + "...")

        def work():
            try:
                os.makedirs(dest, exist_ok=True)
                if wipe:
                    files = arc.want(entries)[0]
                    flat = _flat_extract(arc, files, dest, lambda d, t, n: self.q.put(("progress", d, t, n)), self.cancel)
                else:
                    arc.extract(entries, dest, progress=lambda d, t, n: self.q.put(("progress", d, t, n)), cancel=self.cancel, strip=strip)
                self.q.put(("extracted", prog, then))
            except A.Cancelled:
                self.q.put(("extract_failed", prog, None, "Stopped."))
            except A.PasswordRequired as e:
                self.q.put(("extract_failed", prog, (entries, dest, strip, then, title, quick), str(e)))
            except Exception as e:                                # noqa: BLE001
                self.q.put(("extract_failed", prog, None, str(e) or e.__class__.__name__))
        self._prog = prog
        threading.Thread(target=work, daemon=True).start()

    def on_progress(self, done, total, name):
        if self._prog is not None and self.busy:
            self._prog.update(done, total, name)

    def on_extracted(self, prog, then):
        self.busy = False
        if prog is not None:
            prog.close()
        self._prog = None
        self.say("Done.")
        self._buttons()
        if then:
            then()

    def on_extract_failed(self, prog, again, msg):
        self.busy = False
        if prog is not None:
            prog.close()
        self._prog = None
        self._buttons()
        if again is not None:
            pw = self.ask_password("This needs a password." if not self.arc.password else "That password didn't work. Try again:")
            if pw is not None:
                self.arc.password = pw
                entries, dest, strip, then, title, quick = again
                self.run_extract(entries, dest, strip=strip, then=then, title=title, quick=quick)
                return
            msg = "No password was given."
        self.say(msg)
        if msg != "Stopped.":
            messagebox.showwarning("Couldn't unpack", msg, parent=self.frame)

    # ------------------------------------------------------------------ menus
    def _menu(self, e):
        iid = self.list.identify_row(e.y)
        if iid and iid not in self.list.selection():
            self.list.selection_set(iid)
        sel = self.selected()
        V = self.V
        m = tk.Menu(self.root, tearoff=0, bg=V.SURFACE, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG, bd=0)
        if sel:
            m.add_command(label="Open", command=self.open_selected)
            m.add_command(label="Extract selected...", command=self.extract_selected)
            m.add_separator()
            m.add_command(label="Copy", accelerator="Ctrl+C", command=self.copy_selected)
            m.add_command(label="Copy name", command=lambda: self._copy("\n".join(r[0] for r in sel)))
        m.add_command(label="Extract all...", command=self.extract_all)
        if self.cwd or self.results is not None:
            m.add_command(label="Up one folder", command=self.up)
        m.tk_popup(e.x_root, e.y_root)

    def _dir_menu(self, e):
        iid = self.dirs.identify_row(e.y)
        if not iid:
            return
        self.dirs.selection_set(iid)
        vals = self.dirs.item(iid, "values")
        folder = vals[0] if vals and vals[0] != "__lazy__" else ""
        V = self.V
        m = tk.Menu(self.root, tearoff=0, bg=V.SURFACE, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG, bd=0)
        m.add_command(label="Extract this folder...", command=lambda: self.extract_dialog(
            [self.tree.by_name.get(folder) or A.Entry(folder, True)] if folder else None))
        m.add_command(label="Copy this folder", accelerator="Ctrl+C", command=lambda: self.copy_folder())
        m.tk_popup(e.x_root, e.y_root)

    def _copy(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    # ------------------------------------------------------------------ the host window's hooks
    def escape(self):
        if self.filter_var.get():
            self.filter_var.set("")
            return True
        return False

    def can_close(self):
        if self.busy:
            return messagebox.askyesno("Still unpacking", "Stop unpacking and close?", parent=self.root)
        return True

    def toggle_wrap_key(self):
        pass

    def destroy(self):
        self._flush_virtual_clipboard()
        self.alive = False
        self.cancel.set()
        if self._pre_job is not None:
            try:
                self.root.after_cancel(self._pre_job)
            except tk.TclError:
                pass
        self._stop_prestage()
        for st in list(self._ready.values()):                     # the ones nobody used are only scratch
            if not st["used"]:
                shutil.rmtree(st["dest"], ignore_errors=True)
        try:
            if self.arc is not None:
                self.arc.close()
        except Exception:                                         # noqa: BLE001
            pass
        try:
            self.frame.destroy()
        except tk.TclError:
            pass


def _flat_extract(arc, files, dest, progress, cancel):
    """Unpack files straight into `dest` (no folders); names that clash get ' (2)' added."""
    import tempfile
    total = sum(e.size for e in files) or 1
    done = 0
    used = set()
    with tempfile.TemporaryDirectory(prefix="tbx") as tmp:
        for e in files:
            if cancel.is_set():
                raise A.Cancelled("Stopped")
            sub = os.path.join(tmp, "x")
            os.makedirs(sub, exist_ok=True)
            arc.extract([e], sub, progress=lambda d, t, n, base=done: progress(base + d * e.size // max(1, t), total, e.name), cancel=cancel,
                        strip=e.parent)
            src = A.safe_join(sub, e.base)
            if not src or not os.path.exists(src):
                continue
            name, n = e.base, 1
            while name.lower() in used or os.path.exists(os.path.join(dest, name)):
                n += 1
                stem, ext = os.path.splitext(e.base)
                name = f"{stem} ({n}){ext}"
            used.add(name.lower())
            shutil.move(src, os.path.join(dest, name))
            done += e.size
    progress(total, total, "")
    return len(files)
