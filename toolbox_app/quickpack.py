"""Right-click > "Archive with Toolbox" in Explorer: pack the selected files / folders into a ZIP, 7z, TAR, TAR.GZ,
TAR.BZ2 or TAR.XZ with the Toolbox compressor (the result is read back and compared with the originals).

Explorer starts one Toolbox per selected item, so the first one collects the others (same trick as the viewer's single
window), then shows a small progress window and writes the archive next to the first item.
Started as:  main.py --compress <type> "<file or folder>"      (type = a key of compress_engine.ARCHIVE_EXT)"""
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

IDLE = 1.5            # seconds without a new item before the group is complete (a slow PC starts them one by one)
MAX_WAIT = 45.0


def compress_arg(argv):
    """(type, path) after '--compress', or (None, None)."""
    args = list(argv[1:])
    if "--compress" not in args:
        return None, None
    i = args.index("--compress")
    if len(args) < i + 3:
        return None, None
    return args[i + 1], os.path.abspath(args[i + 2])


def _lock_file():
    from toolbox_app.core import DATA_DIR
    return Path(DATA_DIR) / "compress.lock"


def collect(fmt, path, lock_file=None, idle=IDLE, max_wait=MAX_WAIT):
    """-> None when another Toolbox collected this item for us, else the list of everything selected."""
    from toolbox_app import viewer as V
    group = "compress:" + fmt
    status, lock = V.claim_or_forward(path, group, lock_file=lock_file or _lock_file())
    if status == "forwarded":
        return None
    paths = [path]
    if status == "primary":
        server = V.GroupServer(lock, group, lambda p: True, dirs=True)
        try:
            t0 = time.time()
            while True:
                time.sleep(0.1)
                while True:
                    try:
                        paths.append(server.inbox.get_nowait())
                    except queue.Empty:
                        break
                wait = idle if len(paths) > 1 else min(idle, 0.9)       # a lone item doesn't wait as long
                if time.time() - server.stamp > wait or time.time() - t0 > max_wait:
                    break
        finally:
            server.close()                        # whatever is started after this makes an archive of its own
    seen, out = set(), []
    for p in sorted(paths, key=lambda q: os.path.basename(q).lower()):
        k = os.path.normcase(p)
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def destination(paths, fmt):
    """Where the archive goes: next to the first item (a folder you can't write to -> Documents)."""
    from toolbox_app import compress_engine as ce
    from toolbox_app.core import unique_path
    ext = ce.ARCHIVE_EXT.get(fmt, ".zip")
    first = Path(paths[0])
    if len(paths) == 1:
        stem = first.stem if first.is_file() else first.name
    else:
        stem = first.parent.name or "files"
    stem = stem or "files"
    base = first.parent
    try:
        probe = base / (".tbx-write-test-%d" % os.getpid())
        probe.write_bytes(b"")
        probe.unlink()
    except OSError:
        base = Path.home() / "Documents"
        base.mkdir(parents=True, exist_ok=True)
    return unique_path(base, stem, ext)


def reveal(path):
    try:
        if os.name == "nt":
            subprocess.Popen(["explorer.exe", "/select,", os.path.normpath(str(path))])
    except OSError:
        pass


def run(fmt, path):
    from toolbox_app import compress_engine as ce
    from toolbox_app import viewer as V
    from toolbox_app.core import Cancelled
    if fmt not in ce.ARCHIVE_EXT or not os.path.exists(path):
        return 1
    paths = collect(fmt, path)
    if paths is None:
        return 0
    V.use_palette()
    dest = destination(paths, fmt)
    root = tk.Tk()
    root.title("Toolbox - compress")
    root.configure(bg=V.BG)
    root.resizable(False, False)
    q = queue.Queue()
    cancel = threading.Event()
    label = tk.Label(root, text=f"Making {dest.name} ...", bg=V.BG, fg=V.FG, font=("Segoe UI", 10), anchor="w", padx=16, pady=12,
                     width=52)
    label.pack(fill="x")
    bar = ttk.Progressbar(root, length=420, mode="determinate", maximum=1000)
    bar.pack(padx=16)
    sub = tk.Label(root, text=f"{len(paths)} item{'s' if len(paths) != 1 else ''} selected", bg=V.BG, fg=V.MUTED,
                   font=("Segoe UI", 9), anchor="w", padx=16)
    sub.pack(fill="x", pady=(4, 0))
    btn = tk.Button(root, text="Cancel", command=cancel.set, bg=V.SURFACE, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG,
                    relief="flat", bd=0, padx=18, pady=4, cursor="hand2", font=("Segoe UI", 10))
    btn.pack(pady=12)
    root.protocol("WM_DELETE_WINDOW", cancel.set)
    root.update_idletasks()
    x = (root.winfo_screenwidth() - root.winfo_width()) // 2
    y = (root.winfo_screenheight() - root.winfo_height()) // 3
    root.geometry(f"+{max(0, x)}+{max(0, y)}")
    try:
        from PIL import ImageTk
        from toolbox_app.appicon import make_icon
        root._tb_icon = ImageTk.PhotoImage(make_icon(64))
        root.iconphoto(True, root._tb_icon)
    except Exception:                                             # noqa: BLE001 - the plain icon is fine
        pass
    result = {"dest": dest}

    def work():
        try:
            try:
                n, orig, packed = ce.pack_archive([Path(p) for p in paths], result["dest"], fmt,
                                                  lambda a, b: q.put(("progress", a, b)), cancel)
            except PermissionError:                               # the folder turned out not to be writable
                result["dest"] = destination([str(Path.home() / "Documents" / "x")], fmt)
                n, orig, packed = ce.pack_archive([Path(p) for p in paths], result["dest"], fmt,
                                                  lambda a, b: q.put(("progress", a, b)), cancel)
            q.put(("done", n, orig, packed))
        except Cancelled:
            q.put(("cancelled",))
        except Exception as e:                                    # noqa: BLE001
            q.put(("failed", str(e) or e.__class__.__name__))
    threading.Thread(target=work, daemon=True).start()
    state = {"code": 0}

    def poll():
        try:
            while True:
                kind, *a = q.get_nowait()
                if kind == "progress":
                    bar["value"] = 1000 * min(1, a[0] / max(1, a[1]))
                elif kind == "done":
                    bar["value"] = 1000
                    label.configure(text=f"Created {result['dest'].name}")
                    sub.configure(text=f"{a[0]} file{'s' if a[0] != 1 else ''}:  {ce.human(a[1])}  ->  {ce.human(a[2])}")
                    btn.configure(text="Close", command=root.destroy)
                    root.protocol("WM_DELETE_WINDOW", root.destroy)
                    reveal(result["dest"])
                    root.after(2500, root.destroy)
                    return
                elif kind == "cancelled":
                    root.destroy()
                    return
                elif kind == "failed":
                    state["code"] = 1
                    messagebox.showerror("Toolbox - compress", f"Couldn't make the archive.\n\n{a[0]}", parent=root)
                    root.destroy()
                    return
        except queue.Empty:
            pass
        root.after(60, poll)
    root.after(60, poll)
    root.mainloop()
    return state["code"]
