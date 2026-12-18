"""Shared plumbing used by every tool: settings file, BaseTool, small helpers."""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path

import importlib
import importlib.util


class LazyModule:
    """Stands in for a heavy optional library until the first attribute access.

    Importing yt-dlp (and friends) costs a good fraction of a second, so the
    launcher only pays for it when a tool really uses it - or in the background
    warm-up started shortly after the menu is on screen (see `warm_up`)."""

    def __init__(self, name):
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_mod", None)
        object.__setattr__(self, "_lock", threading.Lock())

    def _load(self):
        mod = object.__getattribute__(self, "_mod")
        if mod is None:
            with object.__getattribute__(self, "_lock"):
                mod = object.__getattribute__(self, "_mod")
                if mod is None:
                    mod = importlib.import_module(object.__getattribute__(self, "_name"))
                    object.__setattr__(self, "_mod", mod)
        return mod

    def __getattr__(self, attr):
        return getattr(self._load(), attr)

    def __repr__(self):
        return "<lazy %s>" % object.__getattribute__(self, "_name")


def lazy_import(name, required=False):
    """The module `name`, imported on first use, or None when it isn't installed.

    With required=True a missing library raises ImportError right away, exactly
    like a normal `import` would."""
    if name in sys.modules:
        return sys.modules[name]
    try:
        found = importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        found = False
    if not found:
        if required or getattr(sys, "frozen", False):
            # a frozen exe may not answer find_spec: fall back to a real import
            try:
                return importlib.import_module(name)
            except ImportError:
                if required:
                    raise
        return None
    return LazyModule(name)


_WARM = ("yt_dlp", "pymupdf", "paramiko", "mcstatus")


def warm_up(names=_WARM):
    """Import the heavy libraries on a background thread so a tool opens instantly later."""
    def run():
        for name in names:
            try:
                importlib.import_module(name)
            except Exception:  # noqa: BLE001 - optional library missing or broken: tools report it themselves
                pass
    t = threading.Thread(target=run, name="warm-up", daemon=True)
    t.start()
    return t


# Optional libraries (installed by build.bat); tools check for None before using them
yt_dlp = lazy_import("yt_dlp")
imageio_ffmpeg = lazy_import("imageio_ffmpeg")        # imported the first time ffmpeg is looked for (it is slow to load, and most sessions never need it)


# Folder where the menu customizations (your icon pictures, background image) are stored
# (Portable mode keeps both next to the program instead; see portable.py. Decided once, here, when Toolbox starts.)
from toolbox_app import portable as _portable

LOCATION = _portable.resolve()
DATA_DIR = LOCATION.data_dir
CONFIG_PATH = LOCATION.config_path
PORTABLE = LOCATION.portable


def _backup_path():
    return CONFIG_PATH.with_name(CONFIG_PATH.name + ".bak")


def _read_json_dict(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


# The settings file is asked for hundreds of times while the menu is drawn, so what was read last stays in memory for as long as the file
# is the same (its size, modification time and file id are looked at every time: a program that changes the file by hand is noticed).
_CFG = {"stamp": None, "path": None, "text": None, "parsed": None}


def _stamp(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size, getattr(st, "st_ino", 0))


def _config_cache():
    """(text of the settings file, shared parsed dict) from the memory copy, or None when the file changed / cannot be read."""
    stamp = _stamp(CONFIG_PATH)
    if stamp is not None and _CFG["stamp"] == stamp and _CFG["path"] == str(CONFIG_PATH) and _CFG["parsed"] is not None:
        return _CFG["text"], _CFG["parsed"]
    return None


def _remember_config(text, parsed):
    _CFG["stamp"], _CFG["path"], _CFG["text"], _CFG["parsed"] = _stamp(CONFIG_PATH), str(CONFIG_PATH), text, parsed


def peek_config():
    """The saved settings WITHOUT copying them: for reading only (do not change what comes back; load_config() gives a copy you may change).
    Cheap enough to ask for in a loop."""
    hit = _config_cache()
    if hit is not None:
        return hit[1]
    try:
        text = CONFIG_PATH.read_text(encoding="utf-8")
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            _remember_config(text, parsed)
            return parsed
    except (OSError, ValueError):
        pass
    data = _read_json_dict(_backup_path())
    return data if data is not None else {}


def load_config():
    """The saved settings. If the file is damaged (a crash or a full disk while it was written), the copy kept from
    the save before it is used instead of starting from nothing. The dict is yours to change."""
    hit = _config_cache()
    if hit is not None:
        try:
            return json.loads(hit[0])                    # a fresh copy, parsed from the text already in memory (much cheaper than reading the file)
        except ValueError:
            pass
    peek_config()
    hit = _config_cache()
    if hit is not None:
        return json.loads(hit[0])
    data = _read_json_dict(_backup_path())
    return data if data is not None else {}


def save_config(cfg):
    """Merge `cfg` into the saved settings so tools don't overwrite each other. The file is written whole under
    another name and swapped in, so it is never left half-written; the previous good file stays as a .bak copy."""
    data = load_config()
    data.update(cfg)
    tmp = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")
    text = json.dumps(data)
    try:
        tmp.write_text(text, encoding="utf-8")
        if _config_cache() is not None or _read_json_dict(CONFIG_PATH) is not None:      # the file now is a good one: keep it as the backup
            try:
                shutil.copyfile(CONFIG_PATH, _backup_path())
            except OSError:
                pass
        os.replace(tmp, CONFIG_PATH)
        _remember_config(text, json.loads(text))
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        try:                                                   # the swap failed: write it the plain way
            CONFIG_PATH.write_text(text, encoding="utf-8")
        except OSError:
            pass


# ---- MP3 Player integration. The launcher fills these in; a tool just calls the two functions below.
mp3_picker = None          # fn(tool, callback, purpose) -> bool: show the MP3 Player to choose a song, then come back
mp3_sender = None          # fn(paths) -> bool: open the MP3 Player with these songs added
paint_sender = None        # fn(path) -> bool: open Paint with this picture (a cutout goes in as a layer)


def pick_mp3(tool, callback, purpose="this"):
    """Let the person choose a song in the MP3 Player and come back to `tool` with it (callback(path)).
    False if that is not possible here (the caller then falls back to a file dialog)."""
    fn = mp3_picker
    if fn is None:
        return False
    try:
        return bool(fn(tool, callback, purpose))
    except Exception:                                            # noqa: BLE001
        return False


def send_to_mp3(paths):
    """Open the MP3 Player with these songs added to its library. False if that is not possible here."""
    fn = mp3_sender
    if fn is None:
        return False
    try:
        return bool(fn(list(paths)))
    except Exception:                                            # noqa: BLE001
        return False


def send_to_paint(path):
    """Open Paint with this picture: as its own picture when Paint has an empty one, else as a new layer (transparent
    parts stay transparent). False if that is not possible here."""
    fn = paint_sender
    if fn is None:
        return False
    try:
        return bool(fn(str(path)))
    except Exception:                                            # noqa: BLE001
        return False


def search_match(query, *texts):
    """True when every word of `query` is somewhere in `texts` (any order, ignoring case and accents).
    An empty query matches everything."""
    import unicodedata

    def fold(t):
        t = unicodedata.normalize("NFKD", str(t or "")).casefold()
        return "".join(c for c in t if not unicodedata.combining(c))

    words = fold(query).split()
    if not words:
        return True
    hay = fold(" ".join(str(t or "") for t in texts))
    return all(w in hay for w in words)


def delete_config_keys(keys):
    """Forget these saved settings (the opposite of save_config). Keys that aren't there are ignored."""
    data = load_config()
    gone = [k for k in keys if k in data]
    for k in gone:
        data.pop(k, None)
    if gone:
        try:
            CONFIG_PATH.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            return []
    return gone


def to_float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def log_error():
    """Write the current exception to ~/.toolbox_data/error.log (the .exe has no console)."""
    import traceback
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(DATA_DIR / "error.log", "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
    except OSError:
        pass


class Cancelled(Exception):
    pass


def find_ffmpeg():
    """ffmpeg bundled via imageio-ffmpeg, else one on the system PATH."""
    if imageio_ffmpeg is not None:
        try:
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            pass
    return shutil.which("ffmpeg")


def bind_delete(widget, command):
    """Make the Delete key run `command` while `widget` has the keyboard focus (a list, table or tile grid).
    Only that widget is bound, so Delete keeps deleting letters inside text boxes."""
    def handler(event=None):
        command()
        return "break"
    widget.bind("<Delete>", handler)


_TEXT_CLASSES = ("Entry", "Text", "TEntry", "Spinbox", "TSpinbox", "TCombobox")


def focus_when_idle(widget):
    """Give `widget` (a tile grid) the keyboard focus when the mouse moves over it - unless the person is in the
    middle of typing in a text box - so hovering a tile and pressing Delete works without clicking first."""
    def enter(event):
        try:
            current = widget.focus_get()
        except (KeyError, tk.TclError):
            current = None
        if current is None or current.winfo_class() not in _TEXT_CLASSES:
            widget.focus_set()
    widget.bind("<Enter>", enter, add="+")
    widget.bind("<Button-1>", lambda e: widget.focus_set(), add="+")
    widget.bind("<Button-3>", lambda e: widget.focus_set(), add="+")


def open_folder(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


def fs_delete(paths):
    """Deletes files from the PC. On Windows they go to the Recycle Bin (so a mistake can be undone); anywhere
    else, or if the Recycle Bin call fails, they are removed outright. Returns (deleted, failed) path lists."""
    paths = [str(p) for p in paths]
    done, failed = [], []
    for p in paths:
        if not os.path.lexists(p):
            done.append(p)                          # already gone: nothing left to delete
            continue
        ok = False
        if sys.platform.startswith("win"):
            ok = _recycle(p)
        if not ok:
            try:
                os.remove(p)
                ok = True
            except OSError:
                ok = False
        (done if ok else failed).append(p)
    return done, failed


def _recycle(path):
    """Sends one file to the Windows Recycle Bin. True on success."""
    try:
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                        ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort),
                        ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                        ("lpszProgressTitle", wintypes.LPCWSTR)]
        FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
        op = SHFILEOPSTRUCTW()
        op.wFunc = FO_DELETE
        op.pFrom = os.path.abspath(path) + "\0"      # the list is double-NUL terminated
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        return rc == 0 and not op.fAnyOperationsAborted and not os.path.lexists(path)
    except Exception:
        return False


def confirm_pc_delete(parent, what, count_files=None):
    """Asks twice before files are deleted from the PC, so one stray click can't do it. `what` names the
    item(s), e.g. 'the song "X"' or '3 games'. True only when both questions are answered Yes."""
    from tkinter import messagebox
    extra = f" ({count_files} files)" if count_files and count_files > 1 else ""
    if not messagebox.askyesno("Delete from PC",
                               f"Delete {what}{extra} from your PC? It will also be removed from the Toolbox.",
                               icon="warning", default="no", parent=parent):
        return False
    return messagebox.askyesno("Delete from PC - are you sure?",
                               f"This deletes {what}{extra} from your computer.\n\nAre you absolutely sure?",
                               icon="warning", default="no", parent=parent)


def unique_path(dest_dir, stem, ext):
    """dest_dir/stem+ext, or 'stem (2)+ext' etc. if that name is already taken."""
    path = dest_dir / f"{stem}{ext}"
    n = 2
    while path.exists():
        path = dest_dir / f"{stem} ({n}){ext}"
        n += 1
    return path


# 'Combine the Game launcher and EmuTool' (Settings > Content, first-run window): off by default
COMBINE_KEY = "combine_game_emu"


class PreviewCanvas(tk.Canvas):
    """A picture-preview canvas that takes the theme's colour (a plain tk.Canvas stays the system's light grey, which showed
    up as a white box in the dark themes)."""

    def recolor(self, pal):
        try:
            self.configure(bg=pal["surface"], highlightbackground=pal["border"], highlightcolor=pal["border"])
        except tk.TclError:
            pass


def widget_bg_hex(widget, fallback="#202020"):
    """The background of a widget as #rrggbb (Windows reports names like 'systembuttonface' that Pillow cannot read)."""
    try:
        r, g, b = widget.winfo_rgb(widget.cget("bg"))
        return "#%02x%02x%02x" % (r >> 8, g >> 8, b >> 8)
    except tk.TclError:
        return fallback


class BaseTool(tk.Frame):
    """Shared plumbing: header with Back button, background-thread messages,
    and clean cancellation when you leave the tool."""
    TITLE = "Tool"
    TABS = []          # [(tab id, label)] of the tool's tabs, so the kill switch can switch single tabs off
    in_workspace = False           # True while the tool lives in a window of the Workspace display mode
    workspace_active = True        # ... and then: is it the window that has the keyboard right now?

    def __init__(self, parent, on_back):
        super().__init__(parent)
        self.on_back = on_back
        self._tab_notebook, self._tab_frames, self._tab_text, self._tab_locks = None, {}, {}, {}
        self.only_tab = None         # set when the menu opened just one tab of this tool (Settings > Content)
        self.q = queue.Queue()
        self.cancel = threading.Event()
        self.alive = True
        self.keep_alive = False      # the launcher sets this when the person wants the tool to stay open in the background
        self.keep_open_request = None   # the launcher sets this: keep_open_request(True) makes this tool "keep open" for good
        self._after_id = None

        top = tk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 0))
        self.top_bar = top                      # the launcher puts the "swap back to the previous tool" button here
        tk.Button(top, text="\u2190 Back to menu", command=self.go_back).pack(side="left")
        self.title_label = tk.Label(top, text=self.TITLE, font=("Segoe UI", 12, "bold"))
        self.title_label.pack(side="left", padx=12)

        # the tool's content goes in `body`; it gets a scrollbar when the window is too small to show it all
        from toolbox_app.scroll import ScrollFrame
        self.scroller = ScrollFrame(self)
        self.scroller.pack(fill="both", expand=True)
        self.body = self.scroller.inner

    # ---------- tabs the kill switch can switch off ----------
    def register_tabs(self, notebook, tabs):
        """Tell the tool which notebook tab is which: `tabs` = [(tab id, tab frame)]. Once the tabs exist,
        apply_locks() can grey single tabs out (the maintainer's kill switch, e.g. only 'Map art')."""
        self._tab_notebook = notebook
        self._tab_frames = {tid: frame for tid, frame in tabs}
        self._tab_text = {tid: notebook.tab(frame, "text") for tid, frame in tabs}
        notebook.bind("<Button-1>", self._tab_click, add="+")
        notebook.bind("<<NotebookTabChanged>>", self._tab_changed, add="+")      # keyboard / any other way in
        self._tab_drag = None
        notebook.bind("<ButtonPress-1>", self._tab_press, add="+")
        notebook.bind("<B1-Motion>", self._tab_motion, add="+")
        notebook.bind("<ButtonRelease-1>", self._tab_release, add="+")
        notebook.bind("<Button-3>", self._tab_menu, add="+")
        self._news_setup(notebook)
        self.apply_tab_order()

    # ---------- the blue "new" star on tabs (see news.py) ----------
    STAR = "\u2605 "

    def _news_key(self, tid):
        return "%s::%s" % (getattr(self, "NEWS_ID", None) or self.TITLE, tid)

    def _news_setup(self, notebook):
        """Tabs with news get a star in front of their name until they have been opened once."""
        try:
            from toolbox_app import news
            self._news_tip_tab = None
            self._news_tip = news.Tip(notebook, lambda: news.tip_for(self._news_key(self._news_tip_tab)) if self._news_tip_tab else "")
            for tid, frame in self._tab_frames.items():
                if news.is_new(self._news_key(tid)):
                    self._tab_text[tid] = self.STAR + self._tab_text[tid].lstrip()
                    notebook.tab(frame, text=self._tab_text[tid])
            notebook.bind("<<NotebookTabChanged>>", self._news_tab_seen, add="+")
            notebook.bind("<Motion>", self._news_motion, add="+")
            notebook.bind("<Leave>", lambda e: self._news_tip.cancel(), add="+")
            notebook.after_idle(self._news_tab_seen)
        except Exception:                                  # noqa: BLE001 - a star must never break a tool
            pass

    def _news_tab_seen(self, event=None):
        nb = self._tab_notebook
        if nb is None:
            return
        try:
            from toolbox_app import news
            cur = str(nb.select())
            for tid, frame in self._tab_frames.items():
                if str(frame) == cur and self._tab_text.get(tid, "").startswith(self.STAR):
                    news.mark_seen(self._news_key(tid))
                    self._tab_text[tid] = self._tab_text[tid][len(self.STAR):]
                    if tid not in self._tab_locks:
                        nb.tab(frame, text=self._tab_text[tid])
        except (tk.TclError, ImportError):
            pass

    def _news_motion(self, event):
        nb = self._tab_notebook
        try:
            idx = nb.index("@%d,%d" % (event.x, event.y))
            frame = str(nb.tabs()[idx])
            tid = next((t for t, f in self._tab_frames.items() if str(f) == frame), None)
        except (tk.TclError, IndexError):
            tid = None
        if tid is not None and self._tab_text.get(tid, "").startswith(self.STAR):
            if self._news_tip_tab != tid:
                self._news_tip.cancel()
                self._news_tip_tab = tid
                self._news_tip.schedule(event.x_root, event.y_root)
        elif self._news_tip_tab is not None:
            self._news_tip_tab = None
            self._news_tip.cancel()

    # ---------- rearranging the tabs (the one on the far left is the page the tool opens on) ----------
    TAB_ORDER_KEY = "tab_order"

    def saved_tab_order(self):
        data = load_config().get(self.TAB_ORDER_KEY, {})
        order = data.get(self.TITLE) if isinstance(data, dict) else None
        return [t for t in order if isinstance(t, str)] if isinstance(order, list) else []

    def current_tab_order(self):
        nb = self._tab_notebook
        if nb is None:
            return []
        by_path = {str(f): tid for tid, f in self._tab_frames.items()}
        return [by_path[str(t)] for t in nb.tabs() if str(t) in by_path]

    def apply_tab_order(self, select_first=True):
        """Put the tabs in the order the person chose (new tabs the tool gained since go to the end) and open on the
        first one."""
        nb = self._tab_notebook
        if nb is None:
            return False
        saved = self.saved_tab_order()
        now = self.current_tab_order()
        order = [t for t in saved if t in now] + [t for t in now if t not in saved]
        try:
            if order != now:
                for i, tid in enumerate(order):
                    nb.insert(i, self._tab_frames[tid])
            if select_first and self.only_tab is None:
                for tid in order:
                    if tid not in self._tab_locks:
                        nb.select(self._tab_frames[tid])
                        break
        except tk.TclError:
            return False
        return True

    def save_tab_order(self, order=None):
        order = order or self.current_tab_order()
        data = load_config().get(self.TAB_ORDER_KEY, {})
        data = dict(data) if isinstance(data, dict) else {}
        data[self.TITLE] = list(order)
        save_config({self.TAB_ORDER_KEY: data})

    def reset_tab_order(self):
        data = load_config().get(self.TAB_ORDER_KEY, {})
        data = dict(data) if isinstance(data, dict) else {}
        data.pop(self.TITLE, None)
        save_config({self.TAB_ORDER_KEY: data})
        nb = self._tab_notebook
        try:
            for i, (tid, _label) in enumerate(self.TABS):
                if tid in self._tab_frames:
                    nb.insert(i, self._tab_frames[tid])
        except tk.TclError:
            pass

    def _tab_at(self, nb, x, y):
        try:
            if nb.identify(x, y) not in ("label", "tab"):
                return None
            return nb.index(f"@{x},{y}")
        except tk.TclError:
            return None

    def _tab_press(self, event):
        nb = self._tab_notebook
        idx = self._tab_at(nb, event.x, event.y) if nb is not None else None
        self._tab_drag = None if idx is None or self.only_tab is not None else {"x": event.x, "y": event.y, "idx": idx, "on": False}
        return None

    def _tab_motion(self, event):
        d = self._tab_drag
        nb = self._tab_notebook
        if not d or nb is None:
            return None
        if not d["on"]:
            if abs(event.x - d["x"]) < 8:
                return None
            d["on"] = True
            try:
                nb.configure(cursor="fleur")
            except tk.TclError:
                pass
        try:
            tabs = nb.tabs()
            try:
                target = nb.index(f"@{event.x},{d['y']}")
            except tk.TclError:                                  # beside the tabs: the first or the last place
                target = 0 if event.x < d["x"] else len(tabs) - 1
            if target != d["idx"]:
                nb.insert(target, tabs[d["idx"]])
                d["idx"] = target
        except tk.TclError:
            pass
        return "break"

    def _tab_release(self, event):
        d, self._tab_drag = self._tab_drag, None
        nb = self._tab_notebook
        if not d or not d["on"]:
            return None
        try:
            nb.configure(cursor="")
        except tk.TclError:
            pass
        self.save_tab_order()
        return "break"

    def _tab_menu(self, event):
        nb = self._tab_notebook
        idx = self._tab_at(nb, event.x, event.y) if nb is not None and self.only_tab is None else None
        if idx is None:
            return None
        frame = nb.tabs()[idx]
        m = tk.Menu(self, tearoff=0)
        if idx > 0:
            m.add_command(label="Make this the first tab (the tool opens on it)",
                          command=lambda: (nb.insert(0, frame), self.save_tab_order()))
        else:
            m.add_command(label="This is the tab the tool opens on", state="disabled")
        m.add_command(label="Put the tabs back in their normal order", command=self.reset_tab_order)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()
        return "break"

    def show_only_tab(self, tab_id):
        """Open the tool showing just this one tab (the others are hidden). False if the tool has no such tab."""
        nb = self._tab_notebook
        if nb is None or tab_id not in self._tab_frames:
            return False
        for tid, frame in self._tab_frames.items():
            if tid != tab_id:
                try:
                    nb.hide(frame)
                except tk.TclError:
                    pass
        try:
            nb.select(self._tab_frames[tab_id])
        except tk.TclError:
            return False
        self.only_tab = tab_id
        return True

    def selected_tab_id(self):
        nb = self._tab_notebook
        try:
            current = str(nb.select()) if nb is not None else ""
        except tk.TclError:
            return None
        for tid, frame in self._tab_frames.items():
            if str(frame) == current:
                return tid
        return None

    def tab_label(self, tab_id):
        for tid, label in self.TABS:
            if tid == tab_id:
                return label
        return tab_id

    def lock_notice(self, tab_id):
        why = self._tab_locks.get(tab_id, "")
        return (f"'{self.tab_label(tab_id)}' has been switched off by the Toolbox administrator."
                + (f"\n\n{why}" if why else ""))

    def apply_locks(self, locks):
        """`locks` = {tab id: message}. Greys out those tabs; moves to another tab if the open one was switched off.
        Returns the ids of tabs that were switched off just now."""
        nb = self._tab_notebook
        if nb is None:
            return []
        old = set(self._tab_locks)
        self._tab_locks = {tid: msg for tid, msg in locks.items() if tid in self._tab_frames}
        for tid, frame in self._tab_frames.items():
            if self.only_tab not in (None, tid):          # hidden: the menu opened just one tab of this tool
                continue
            try:
                if tid in self._tab_locks:
                    nb.tab(frame, state="disabled", text=self._tab_text[tid].rstrip() + " (off)  ")
                else:
                    nb.tab(frame, state="normal", text=self._tab_text[tid])
            except tk.TclError:
                return []
        try:
            current = nb.select()
            if current and any(str(f) == str(current) and t in self._tab_locks for t, f in self._tab_frames.items()):
                for tid, frame in self._tab_frames.items():
                    if tid not in self._tab_locks and self.only_tab in (None, tid):
                        nb.select(frame)
                        break
        except tk.TclError:
            pass
        return sorted(set(self._tab_locks) - old)

    def _tab_changed(self, event=None):
        """Safety net: whatever way a switched-off tab got selected (click, Ctrl+Tab, code), step back out of it."""
        tid = self.selected_tab_id()
        if tid is None or tid not in self._tab_locks:
            return
        nb = self._tab_notebook
        for other, frame in self._tab_frames.items():
            if other not in self._tab_locks and self.only_tab in (None, other):
                try:
                    nb.select(frame)
                except tk.TclError:
                    return
                break
        from tkinter import messagebox
        self.after_idle(lambda: self.alive and messagebox.showinfo(self.tab_label(tid), self.lock_notice(tid), parent=self))

    def _tab_click(self, event):
        nb = self._tab_notebook
        try:
            if nb.identify(event.x, event.y) != "label":
                return None
            frame = nb.tabs()[nb.index(f"@{event.x},{event.y}")]
        except tk.TclError:
            return None
        for tid, f in self._tab_frames.items():
            if str(f) == str(frame) and tid in self._tab_locks:
                from tkinter import messagebox
                messagebox.showinfo(self.tab_label(tid), self.lock_notice(tid), parent=self)
                return "break"
        return None

    def start_polling(self):
        self._after_id = self.after(100, self._poll)

    def _poll(self):
        if not self.alive:
            return
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle_message(msg)
            except Exception:              # noqa: BLE001 - never let one bad message stop the tool
                log_error()
        self._after_id = self.after(100, self._poll)

    def handle_message(self, msg):  # override in subclasses
        pass

    def post(self, *msg):  # thread-safe: send a message to the UI thread
        from toolbox_app import jobs
        jobs.observe(msg)                      # when this runs inside a queued job, the job reads the message (and may pause here)
        self.q.put(msg)

    def start_job(self, title, target, *args, can_pause=False, result_path="", scale=100.0, extra=(), start_at=None):
        """Give a long piece of work to the job queue instead of starting a thread of its own: the queue runs it (a few
        at a time), shows it in the Jobs window and, unless switched off, lets it finish after this tool is closed.
        `target(*args)` runs in a worker thread and reports with self.post(...) as before. `scale` is what a "progress"
        message counts up to (100 for percent, 1 for fractions). `start_at` (a time.time() value) makes it wait in the
        queue until then. Returns the Job."""
        from toolbox_app import jobs
        return jobs.QUEUE.submit(self.TITLE, title, lambda: target(*args), self.cancel, owner=self, can_pause=can_pause,
                                 result_path=result_path, scale=scale, extra=extra, start_at=start_at)

    def stop_work(self):
        """The tool is being left or closed: stop its background work - except queued jobs that are meant to carry on."""
        from toolbox_app import jobs
        if jobs.keeps_running(self):
            return
        self.cancel.set()

    def background(self, work, done, discard=None):
        """Run work() in a thread so the window never waits for it; done(result, error) is then called on the UI
        thread (error is None when it worked). If the tool was closed in the meantime done() is not called, and
        discard(result) gets the result instead, so whatever work() opened can be closed again."""
        box = {}
        lock = threading.Lock()

        def drop():                                     # the tool is gone: hand the result to discard(), once
            with lock:
                if box.get("dropped"):
                    return
                box["dropped"] = True
            if discard is not None and "error" not in box:
                try:
                    discard(box.get("result"))
                except Exception:                        # noqa: BLE001
                    log_error()

        def runner():
            try:
                box["result"] = work()
            except Exception as e:                      # noqa: BLE001 - handed to done()
                box["error"] = e
            box["finished"] = True
            if not self.alive:                          # closed while it was working
                drop()

        threading.Thread(target=runner, daemon=True).start()

        def poll():
            try:
                if not box.get("finished"):
                    if self.alive:
                        self.after(25, poll)
                    return
                if not self.alive or not self.winfo_exists():
                    drop()
                    return
                done(box.get("result"), box.get("error"))
            except tk.TclError:
                if box.get("finished"):
                    drop()
            except Exception:                            # noqa: BLE001 - never let a callback kill the loop
                log_error()


        self.after(25, poll)

    # what the launcher asks a tool that has been waiting in the background ("Recently used tools" in Settings)
    BUSY_FLAGS = ("busy", "working", "running", "scanning", "playing", "recording", "searching", "loading",
                  "reading", "downloading", "converting")

    def is_working(self):
        """True while the tool is in the middle of something (a conversion, a scan, music playing, ...), so it must
        not be closed just because nobody looked at it for a while."""
        for name in self.BUSY_FLAGS:
            v = getattr(self, name, False)
            if isinstance(v, (bool, int)) and v:
                return True
        return False

    def needs_saving(self):
        """True when closing the tool now would lose work that could still be saved. Tools with work to lose say so."""
        return False

    def save_for_close(self):
        """Save that work (the launcher asked the person first). True when it is saved and the tool can close now;
        False when it could not be (or is still being) saved, so the tool stays open."""
        return True

    def is_foreground(self):
        """False for a tool in a workspace window that is not the active one: its keyboard shortcuts stay quiet."""
        return bool(self.workspace_active)

    def go_back(self):
        if self.keep_alive:           # stay open (and keep working) behind the menu
            self.on_back()
            return
        self.stop_work()  # stops any search/download in progress (but not a job that was set to carry on)
        self.alive = False
        self.on_back()

    def destroy(self):
        self.stop_work()
        self.alive = False
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
        super().destroy()


# ---- YouTube needs a JavaScript runtime (Deno) + the yt-dlp-ejs helper ----
def _exe_dirs():
    """Folders where a bundled / neighbouring runtime could live."""
    dirs = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(Path(meipass))
    dirs.append(Path(sys.executable).resolve().parent)
    dirs.append(Path(sys.argv[0]).resolve().parent if sys.argv and sys.argv[0] else Path.cwd())
    return dirs


def find_js_runtime():
    """Return (name, path) of a JavaScript runtime yt-dlp can use, or None."""
    exe = ".exe" if os.name == "nt" else ""
    for folder in _exe_dirs():
        cand = folder / ("deno" + exe)
        if cand.is_file():
            return "deno", str(cand)
    try:
        import deno  # the pip package 'deno' ships the real binary
        cand = deno.find_deno_bin()
        if cand and os.path.isfile(cand):
            return "deno", cand
    except Exception:
        pass
    for name in ("deno", "node", "bun"):
        found = shutil.which(name)
        if found:
            return name, found
    return None


def have_ejs():
    try:
        return importlib.util.find_spec("yt_dlp_ejs") is not None
    except (ImportError, ValueError):
        return False


def youtube_options():
    """Extra yt-dlp options so YouTube works on a fresh PC."""
    opts = {}
    rt = find_js_runtime()
    if rt:
        opts["js_runtimes"] = {rt[0]: {"path": rt[1]}}
    if not have_ejs():
        # let yt-dlp fetch its solver script itself if the pip package is missing
        opts["remote_components"] = ["ejs:github"]
    return opts


def youtube_setup_problem():
    """A short human message if YouTube downloads are unlikely to work, else ''."""
    if yt_dlp is None:
        return ""
    if find_js_runtime() is None:
        return ("No JavaScript runtime (Deno) found - YouTube will fail. "
                "Rebuild with build.bat (v6) or install Deno from deno.com.")
    return ""


def explain_youtube_error(message):
    """Add a plain-language hint to the known fresh-install YouTube errors."""
    low = message.lower()
    if "page needs to be reloaded" in low:
        hint = ("YouTube rejected the request. Usually this means yt-dlp is out of date "
                "or has no JavaScript runtime (Deno). Re-run build.bat to update, "
                "then try again.")
    elif "javascript runtime" in low or "challenge solving failed" in low \
            or "n challenge" in low or "ejs" in low:
        hint = ("yt-dlp couldn't solve YouTube's JavaScript check. Re-run build.bat "
                "(installs Deno + yt-dlp-ejs) or install Deno from deno.com.")
    elif "sign in to confirm" in low:
        hint = ("YouTube wants a login for this video/network (not a Toolbox bug). "
                "Try again later or another link.")
    else:
        return message
    return f"{message}\n    -> {hint}"
