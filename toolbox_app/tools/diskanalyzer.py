"""The 'Disk analyzer' tab of Explorer Tools: where did the space go? Pick a drive or folder and press Scan: the biggest
folders and files are drawn as a map (the bigger the block, the more space it takes) with a sortable list under it. Click
a block to select it, double-click a folder to look inside it. Filters show the biggest files, files not touched for a
year, big videos, installers left in Downloads and copies of the same file (the Duplicate Finder does that part).

Nothing is ever removed on its own: "Move to Quarantine" and "Delete" only act on what you selected, and delete asks twice
and uses the Recycle Bin."""
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from toolbox_app import core, resizer, theme
from toolbox_app import diskuse_engine as du
from toolbox_app import dupe_engine as de
from toolbox_app import malware_engine as me
from toolbox_app import quarantine_engine as qe
from toolbox_app.core import log_error, open_folder

MAP_H = 250
PALETTE = ("#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#ef4444", "#14b8a6", "#ec4899", "#84cc16", "#f97316", "#6366f1")
FILE_COLOR = "#64748b"
LUMP_COLOR = "#475569"
KIND_TEXT = {"dir": "Folder", "file": "File", "other": "Smaller files", "lump": "Smaller items"}


def _card(parent, expand=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if expand else "x", expand=expand, padx=6, pady=(8, 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if expand else "x", expand=expand, padx=12, pady=10)
    return inner


def _when(t):
    try:
        return time.strftime("%Y-%m-%d", time.localtime(t)) if t else ""
    except (OverflowError, OSError, ValueError):
        return ""


class DiskAnalyzerTab(tk.Frame):
    """Own frame with its own message queue so it can live inside another tool's notebook."""
    TITLE = "Disk analyzer"
    # the parts that touch the disk or ask the person: tests replace these
    scanner = staticmethod(du.scan)
    copies_scanner = staticmethod(de.scan)
    remover = staticmethod(du.remove_path)
    quarantiner = staticmethod(qe.quarantine)
    opener = staticmethod(open_folder)
    confirm_move = staticmethod(lambda text, parent: messagebox.askyesno("Move to Quarantine", text, parent=parent))
    confirm_delete = staticmethod(core.confirm_pc_delete)

    def __init__(self, parent):
        super().__init__(parent)
        self.q = queue.Queue()
        self.alive = True
        self.keep_alive = False
        self._after_id = None
        self.result = None                      # the finished Scan
        self.current = None                     # the Dir that is shown
        self.items = []                         # what the list and the map show
        self.blocks = []                        # [(Item, rect)] as drawn
        self.rows = {}                          # tree iid -> Item
        self.selected = None                    # iid
        self.scanning = False
        self.cancel = None
        self.filter = "folder"
        self.dup_groups = None                  # groups of identical files (the "copies" filter)
        self.dup_for = None
        self.sort_col, self.sort_rev = "size", True
        self.pal = None
        self.folder_var = tk.StringVar()
        self.filter_var = tk.StringVar(value=dict(du.FILTERS)["folder"])
        self.old_days = du.OLD_DAYS

        top = _card(self)
        row = tk.Frame(top)
        row.pack(fill="x")
        tk.Label(row, text="Scan").pack(side="left")
        self.drive_box = ttk.Combobox(row, values=du.drives(), width=6)
        self.drive_box.pack(side="left", padx=(8, 0))
        self.drive_box.bind("<<ComboboxSelected>>", lambda e: self.folder_var.set(self.drive_box.get()))
        tk.Entry(row, textvariable=self.folder_var).pack(side="left", fill="x", expand=True, padx=6)
        tk.Button(row, text="Folder...", command=self.pick_folder).pack(side="left")
        dl = du.download_folder()
        if dl:
            tk.Button(row, text="Downloads", command=lambda: self.folder_var.set(dl)).pack(side="left", padx=(6, 0))
        self.scan_btn = tk.Button(row, text="Scan", width=9, command=self.toggle_scan)
        self.scan_btn.pack(side="left", padx=(6, 0))
        self.status = tk.Label(top, text="Pick a drive or a folder and press Scan. Nothing is changed by scanning.",
                               anchor="w", fg="#888888")
        self.status.pack(fill="x", pady=(6, 0))
        self.disk_bar = ttk.Progressbar(top, mode="determinate", maximum=100)
        self.disk_label = tk.Label(top, text="", anchor="w", fg="#888888")

        view = _card(self, expand=True)
        bar = tk.Frame(view)
        bar.pack(fill="x")
        tk.Label(bar, text="Show").pack(side="left")
        self.filter_box = ttk.Combobox(bar, textvariable=self.filter_var, values=[t for _k, t in du.FILTERS],
                                       state="readonly", width=28)
        self.filter_box.pack(side="left", padx=(8, 12))
        self.filter_box.bind("<<ComboboxSelected>>", lambda e: self.filter_changed())
        self.up_btn = tk.Button(bar, text="Up", width=5, command=self.go_up, state="disabled")
        self.up_btn.pack(side="left")
        self.crumb = tk.Label(bar, text="", anchor="w")
        self.crumb.pack(side="left", padx=8, fill="x", expand=True)

        self.canvas = tk.Canvas(view, height=MAP_H, highlightthickness=0)
        self.canvas.pack(fill="x", pady=(8, 0))
        self.canvas.bind("<Configure>", lambda e: self.draw_map())
        self.canvas.bind("<Button-1>", self.map_click)
        self.canvas.bind("<Double-Button-1>", self.map_double)
        self.canvas.bind("<Button-3>", self.map_right)
        resizer.make_resizable(self.canvas, key="explorer.disk_map", min_size=(200, 120), horizontal=False)

        frame = tk.Frame(view)
        frame.pack(fill="both", expand=True, pady=(8, 0))
        cols = ("size", "share", "files", "changed", "kind")
        self.tree = ttk.Treeview(frame, columns=cols, show="tree headings", height=7, selectmode="browse")
        self.tree.heading("#0", text="Name", command=lambda: self.sort_by("name"))
        self.tree.column("#0", width=260, anchor="w")
        for col, text, w, a in (("size", "Size", 90, "e"), ("share", "Share", 60, "e"), ("files", "Files", 70, "e"),
                                ("changed", "Changed", 90, "w"), ("kind", "Kind", 90, "w")):
            self.tree.heading(col, text=text, command=lambda c=col: self.sort_by(c))
            self.tree.column(col, width=w, anchor=a)
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sy.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.tree_selected())
        self.tree.bind("<Double-1>", lambda e: self.open_selected())
        self.tree.bind("<Button-3>", self.tree_right)
        resizer.make_resizable(self.tree, key="explorer.disk_list", min_size=(200, 80))

        acts = tk.Frame(view)
        acts.pack(fill="x", pady=(8, 0))
        self.open_btn = tk.Button(acts, text="Open", command=self.open_selected)
        self.open_btn.pack(side="left")
        tk.Button(acts, text="Show in Explorer", command=self.show_selected).pack(side="left", padx=6)
        tk.Button(acts, text="Copy path", command=self.copy_path).pack(side="left")
        self.delete_btn = tk.Button(acts, text="Delete...", command=self.delete_selected)
        self.delete_btn.pack(side="right")
        self.quarantine_btn = tk.Button(acts, text="Move to Quarantine", command=self.quarantine_selected)
        self.quarantine_btn.pack(side="right", padx=6)
        self.note = tk.Label(view, text="", anchor="w", fg="#888888", justify="left", wraplength=640)
        self.note.pack(fill="x", pady=(6, 0))
        self._build_menu()
        self.update_buttons()
        self.start_polling()

    # ---------------------------------------------------------------- plumbing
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
            except Exception:                                  # noqa: BLE001 - one bad message must not stop the tab
                log_error()
        try:
            self._after_id = self.after(100, self._poll)
        except tk.TclError:
            pass

    def post(self, *msg):
        self.q.put(msg)

    def drain(self):
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                return
            self.handle_message(msg)

    def handle_message(self, msg):
        if msg and msg[0] == "progress" and self.scanning:
            _k, files, size, folder = msg
            self.say(f"Scanning...  {files:,} files, {du_size(size)}   {self._short(folder)}")

    def background(self, work, done):
        box = {}

        def runner():
            try:
                box["result"] = work()
            except Exception as e:                             # noqa: BLE001 - handed to done()
                box["error"] = e
            box["finished"] = True

        threading.Thread(target=runner, daemon=True).start()

        def poll():
            try:
                if not box.get("finished"):
                    if self.alive:
                        self.after(25, poll)
                    return
                if not self.alive or not self.winfo_exists():
                    return
                done(box.get("result"), box.get("error"))
            except tk.TclError:
                pass
            except Exception:                                  # noqa: BLE001
                log_error()

        self.after(25, poll)

    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else (theme.LAST_PAL.get("muted") or "#888888"))

    @staticmethod
    def _short(path, n=60):
        path = str(path)
        return path if len(path) <= n else "..." + path[-(n - 3):]

    # ---------------------------------------------------------------- scanning
    def pick_folder(self):
        p = filedialog.askdirectory(parent=self, title="Choose a drive or folder to analyze")
        if p:
            self.folder_var.set(os.path.normpath(p))

    def toggle_scan(self):
        if self.scanning:
            if self.cancel is not None:
                self.cancel.set()
            self.say("Stopping...")
            return False
        return self.start_scan()

    def start_scan(self):
        if self.scanning or not self.alive:
            return False
        path = self.folder_var.get().strip().strip('"')
        if not path or not os.path.isdir(path):
            self.say("Pick a drive or a folder that exists first.", True)
            return False
        self.scanning = True
        cancel = self.cancel = threading.Event()
        self.scan_btn.config(text="Stop")
        self.say("Scanning...")

        def work():
            return type(self).scanner(path, cancel=cancel,
                                      progress=lambda f, b, p: self.post("progress", f, b, p))

        def done(result, error):
            self.drain()
            self.scanning = False
            self.scan_btn.config(text="Scan")
            if isinstance(error, du.Cancelled) or cancel.is_set():
                self.say("Stopped.")
                return
            if error is not None:
                self.say(str(error) if isinstance(error, du.DiskUseError) else "The scan stopped because of a problem.", True)
                return
            self.set_result(result)

        self.background(work, done)
        return True

    def set_result(self, result):
        self.result = result
        self.current = result.root
        self.dup_groups = None
        self.show_disk_usage(result.root.path)
        extra = []
        if result.unreadable:
            extra.append(f"{result.unreadable} folders could not be read")
        if result.links:
            extra.append(f"{result.links} links skipped")
        self.say(f"{result.files:,} files, {du_size(result.bytes)} in {result.seconds:.1f} s"
                 + (" (" + ", ".join(extra) + ")" if extra else "") + ".")
        self.refresh()

    def show_disk_usage(self, path):
        info = du.usage(path)
        if not info:
            self.disk_bar.pack_forget()
            self.disk_label.pack_forget()
            return
        used, total = info
        self.disk_bar.config(value=100.0 * used / total if total else 0)
        self.disk_bar.pack(fill="x", pady=(6, 0))
        self.disk_label.config(text=f"The disk this folder is on: {du_size(used)} used of {du_size(total)}.")
        self.disk_label.pack(fill="x")

    # ---------------------------------------------------------------- what is shown
    def filter_key(self):
        for key, text in du.FILTERS:
            if text == self.filter_var.get():
                return key
        return "folder"

    def filter_changed(self):
        self.filter = self.filter_key()
        if self.filter == "duplicates":
            self.start_copies()
            return
        self.refresh()

    def refresh(self):
        self.selected = None
        self.items = self.compute_items()
        self.sort_items()
        self.fill_tree()
        self.draw_map()
        self.update_crumb()
        self.update_buttons()

    def compute_items(self):
        if self.result is None:
            return []
        if self.filter == "folder":
            return du.folder_items(self.current)
        if self.filter == "duplicates":
            return self.duplicate_items()
        return du.filter_items(self.result, self.filter, old_days=self.old_days)

    def duplicate_items(self):
        out = []
        for n, g in enumerate(self.dup_groups or [], 1):
            for f in g["files"]:
                it = du.Item("file", f"{os.path.basename(f['path'])}   (group {n})", f["path"], g["size"], 1, f["mtime"], n - 1)
                out.append(it)
        out.sort(key=lambda i: (i.ref, i.path))
        return out

    def sort_items(self):
        if self.filter == "duplicates":
            return
        col, rev = self.sort_col, self.sort_rev
        keys = {"name": lambda i: i.name.lower(), "size": lambda i: i.size, "share": lambda i: i.size,
                "files": lambda i: i.count, "changed": lambda i: i.mtime, "kind": lambda i: KIND_TEXT.get(i.kind, "")}
        self.items.sort(key=keys.get(col, keys["size"]), reverse=rev)

    def sort_by(self, col):
        if self.sort_col == col:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col, self.sort_rev = col, col in ("size", "share", "files", "changed")
        self.refresh()

    def fill_tree(self):
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        total = sum(i.size for i in self.items) or 1
        for n, it in enumerate(self.items):
            iid = f"i{n}"
            self.rows[iid] = it
            self.tree.insert("", "end", iid=iid, text=it.name,
                             values=(du_size(it.size), f"{100.0 * it.size / total:.1f}%",
                                     f"{it.count:,}" if it.kind != "file" else "", _when(it.mtime), KIND_TEXT.get(it.kind, "")))
        if not self.items and self.result is not None:
            self.note.config(text=self.empty_text())
        else:
            self.note.config(text=self.filter_hint())

    def empty_text(self):
        return {"folder": "This folder is empty.", "old": "No big file here is older than a year.",
                "videos": "No big videos found.", "installers": "No installers left in a Downloads folder were found. "
                "(Scan your Downloads folder or the whole drive to look for them.)",
                "duplicates": "No copies of the same file found."}.get(self.filter, "Nothing to show.")

    def filter_hint(self):
        return {"biggest": "The biggest files in the scan.", "old": "Big files that have not been changed for a year.",
                "videos": "The biggest video files.", "installers": "Setup files left behind in Downloads folders.",
                "duplicates": "Each group holds files that are exactly the same. Keep at least one of every group."}.get(self.filter, "")

    def update_crumb(self):
        if self.result is None:
            self.crumb.config(text="")
            self.up_btn.config(state="disabled")
            return
        if self.filter != "folder":
            self.crumb.config(text=f"{len(self.items)} files   ({du_size(sum(i.size for i in self.items))})")
            self.up_btn.config(state="disabled")
            return
        self.crumb.config(text=self._short(self.current.path, 80) + f"   -   {du_size(self.current.size)}")
        self.up_btn.config(state="normal" if self.current.parent is not None else "disabled")

    def go_up(self):
        if self.current is not None and self.current.parent is not None and self.filter == "folder":
            self.current = self.current.parent
            self.refresh()
            return True
        return False

    def enter(self, item):
        if item is not None and item.kind == "dir" and self.filter == "folder":
            self.current = item.ref
            self.refresh()
            return True
        return False

    # ---------------------------------------------------------------- the map
    def colors(self):
        pal = self.pal or theme.LAST_PAL or theme.PALETTES["dark"]
        return pal

    def draw_map(self):
        c = self.canvas
        c.delete("all")
        pal = self.colors()
        c.configure(bg=pal.get("surface", "#1f232a"))
        self.blocks = []
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20 or not self.items:
            if self.result is None:
                c.create_text(w // 2, h // 2, text="The map appears here after a scan.", fill=pal.get("muted", "#888"))
            return
        shown = du.block_items(self.items)
        rects = du.squarify([b.size for b in shown], 2, 2, w - 4, h - 4)
        di = 0
        for it, r in zip(shown, rects):
            x0, y0, x1, y1 = r
            if x1 - x0 < 1 or y1 - y0 < 1:
                continue
            color = LUMP_COLOR if it.kind in ("other", "lump") else FILE_COLOR
            if it.kind == "dir":
                color = PALETTE[di % len(PALETTE)]
                di += 1
            real = next((n for n, i in self.rows.items() if i is it), None)
            sel = real is not None and real == self.selected
            c.create_rectangle(x0, y0, x1, y1, fill=color, outline=pal.get("accent_fg", "#fff") if sel else pal.get("surface", "#222"),
                               width=3 if sel else 1)
            if x1 - x0 > 70 and y1 - y0 > 34:
                c.create_text(x0 + 6, y0 + 5, anchor="nw", fill="#ffffff", font=("Segoe UI", 9, "bold"),
                              text=self._fit(it.name, int((x1 - x0 - 10) / 7)), width=max(20, x1 - x0 - 10))
                c.create_text(x0 + 6, y0 + 22, anchor="nw", fill="#ffffff", font=("Segoe UI", 9), text=du_size(it.size))
            self.blocks.append((it, r))

    @staticmethod
    def _fit(text, chars):
        return text if len(text) <= max(4, chars) else text[:max(1, chars - 1)] + "..."

    def item_at(self, x, y):
        for it, (x0, y0, x1, y1) in reversed(self.blocks):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return it
        return None

    def select_item(self, item):
        for iid, it in self.rows.items():
            if it is item:
                self.tree.selection_set(iid)
                self.tree.see(iid)
                self.selected = iid                  # the tree reports it a moment later; the buttons need it now
                self.update_buttons()
                return iid
        return None

    def map_click(self, e):
        it = self.item_at(e.x, e.y)
        if it is not None:
            self.select_item(it)
        return it

    def map_double(self, e):
        it = self.item_at(e.x, e.y)
        if it is not None:
            self.select_item(it)
            self.open_selected()

    def map_right(self, e):
        it = self.map_click(e)
        if it is not None:
            self.popup(e)

    def tree_right(self, e):
        iid = self.tree.identify_row(e.y)
        if iid:
            self.tree.selection_set(iid)
            self.popup(e)

    def tree_selected(self):
        sel = self.tree.selection()
        self.selected = sel[0] if sel else None
        self.update_buttons()
        self.draw_map()

    # ---------------------------------------------------------------- actions
    def _build_menu(self):
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Open", command=self.open_selected)
        self.menu.add_command(label="Show in Explorer", command=self.show_selected)
        self.menu.add_command(label="Copy path", command=self.copy_path)
        self.menu.add_separator()
        self.menu.add_command(label="Move to Quarantine", command=self.quarantine_selected)
        self.menu.add_command(label="Delete...", command=self.delete_selected)

    def popup(self, e):
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def selected_item(self):
        return self.rows.get(self.selected) if self.selected else None

    def update_buttons(self):
        it = self.selected_item()
        real = it is not None and it.kind in ("dir", "file")
        self.open_btn.config(state="normal" if real else "disabled")
        self.delete_btn.config(state="normal" if real else "disabled")
        self.quarantine_btn.config(state="normal" if it is not None and it.kind == "file" else "disabled")

    def open_selected(self):
        it = self.selected_item()
        if it is None:
            self.say("Pick something in the list or on the map first.", True)
            return False
        if self.enter(it):
            return True
        if it.kind in ("dir", "file", "other"):
            type(self).opener(it.path if it.kind != "file" else it.path)
            return True
        return False

    def show_selected(self):
        it = self.selected_item()
        if it is None:
            self.say("Pick something in the list or on the map first.", True)
            return False
        folder = it.path if it.kind in ("dir", "other") else os.path.dirname(it.path)
        if folder:
            type(self).opener(folder)
        return bool(folder)

    def copy_path(self):
        it = self.selected_item()
        if it is None or not it.path:
            self.say("Pick something in the list or on the map first.", True)
            return False
        self.clipboard_clear()
        self.clipboard_append(it.path)
        self.say("Path copied.")
        return True

    def _forget(self, it):
        if self.result is not None:
            self.result.forget(it.path, size=it.size if it.kind == "file" else None)
        if self.filter == "duplicates" and self.dup_groups:
            for g in self.dup_groups:
                g["files"] = [f for f in g["files"] if os.path.normcase(f["path"]) != os.path.normcase(it.path)]
            self.dup_groups = [g for g in self.dup_groups if len(g["files"]) > 1]

    def quarantine_selected(self):
        it = self.selected_item()
        if it is None or it.kind != "file":
            self.say("Pick a file first. Folders can't go to Quarantine.", True)
            return False
        if self._would_lose_last_copy(it):
            return False
        if not type(self).confirm_move(f"Move this file to Quarantine?\n\n{it.path}\n\nIt is locked away there, and you can "
                                       "restore it from Malware Checker > Quarantine.", self):
            return False
        res = {"path": it.path, "name": os.path.basename(it.path), "verdict": me.CLEAN, "label": "Moved from Disk analyzer",
               "reason": "Moved from the Disk analyzer to free space.", "findings": []}
        try:
            type(self).quarantiner(res, source="diskanalyzer")
        except qe.QuarantineError as e:
            self.say(str(e), True)
            return False
        self._forget(it)
        self.refresh()
        self.say(f"Moved to Quarantine ({du_size(it.size)} freed). Restore it in Malware Checker > Quarantine.")
        return True

    def _would_lose_last_copy(self, it):
        """In the copies view every group keeps one file: refuse when this would be the last one."""
        if self.filter != "duplicates" or not self.dup_groups:
            return False
        gi = it.ref
        if not isinstance(gi, int) or gi >= len(self.dup_groups):
            return False
        left = [f for f in self.dup_groups[gi]["files"] if os.path.normcase(f["path"]) != os.path.normcase(it.path)]
        if not left:
            self.say("That is the last copy in its group. Keep at least one.", True)
            return True
        return False

    def delete_selected(self):
        it = self.selected_item()
        if it is None or it.kind not in ("dir", "file"):
            self.say("Pick a file or a folder first.", True)
            return False
        why = du.protected(it.path, self.result.root.path if self.result else None)
        if why:
            self.say(why, True)
            return False
        if self._would_lose_last_copy(it):
            return False
        what = f'the {"folder" if it.kind == "dir" else "file"} "{os.path.basename(it.path) or it.path}" ({du_size(it.size)})'
        if not type(self).confirm_delete(self, what, it.count if it.kind == "dir" else None):
            return False
        ok = type(self).remover(it.path)
        if not ok and os.path.lexists(it.path):
            self.say("It could not be deleted (is it open in another program?).", True)
            return False
        self._forget(it)
        self.refresh()
        self.say(f"Deleted {du_size(it.size)}." + (" It is in the Recycle Bin." if os.name == "nt" else ""))
        return True

    # ---------------------------------------------------------------- copies of the same file
    def start_copies(self):
        if self.result is None:
            self.say("Scan a folder first.", True)
            self.filter_var.set(dict(du.FILTERS)["folder"])
            self.filter = "folder"
            return False
        root = self.result.root.path
        if self.dup_groups is not None and self.dup_for == root:
            self.refresh()
            return True
        self.dup_groups = []
        self.refresh()
        self.say("Looking for files that are exactly the same (this reads the files, so it can take a while)...")
        cancel = self.cancel = threading.Event()
        self.scanning = True
        self.scan_btn.config(text="Stop")

        def work():
            return type(self).copies_scanner([root], min_size=1024 * 1024, cancel=cancel)

        def done(groups, error):
            self.scanning = False
            self.scan_btn.config(text="Scan")
            if cancel.is_set() or isinstance(error, de.Cancelled):
                self.say("Stopped.")
                return
            if error is not None:
                self.say("The search for copies stopped because of a problem.", True)
                return
            self.dup_groups, self.dup_for = list(groups), root
            if self.filter == "duplicates":
                self.refresh()
            free = sum(de.wasted(g) for g in self.dup_groups)
            self.say(f"{len(self.dup_groups)} groups of identical files; {du_size(free)} could be freed." if self.dup_groups
                     else "No copies of the same file found (files under 1 MB are ignored).")

        self.background(work, done)
        return True

    # ---------------------------------------------------------------- housekeeping
    def apply_theme_extras(self, pal):
        self.pal = pal
        self.draw_map()

    def leave(self):
        if self.scanning and not self.keep_alive and self.cancel is not None:
            self.cancel.set()

    def destroy(self):
        self.alive = False
        if self.cancel is not None:
            self.cancel.set()
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
        super().destroy()


def du_size(n):
    return de.format_size(n)
