"""File Converter: turn documents, pictures, spreadsheets, audio and video into other formats."""
import threading
import tkinter as tk
import types
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk


from toolbox_app import convert_engine as ce
from toolbox_app import convert_trash, jobs_schedule
from toolbox_app.formatpicker import FormatPicker
from toolbox_app.core import BaseTool, load_config, open_folder, save_config

ALIASES = ["jpeg", "jfif", "tif", "htm", "markdown", "heif"]
GROUPS = [
    ("Documents", ["pdf", "docx", "doc", "odt", "rtf", "txt", "log", "md", "html", "htm", "pptx", "ppt", "odp", "wps",
                   "wpd", "dot", "dotx", "ott", "pps", "ppsx", "pot", "potx"]),
    ("E-books & drawings", ["epub", "mobi", "fb2", "xps", "cbz", "svg"]),
    ("Pictures", ["png", "jpg", "jpeg", "jfif", "webp", "gif", "avif", "bmp", "tiff", "tif", "tga", "jp2", "ppm", "pgm",
                  "pbm", "pcx", "ico", "icns", "dds", "heic", "heif"]),
    ("Spreadsheets & data", ["xlsx", "xls", "xlsm", "ods", "csv", "tsv", "json", "xlt", "xltx", "ots"]),
    ("Audio", ["mp3", "wav", "flac", "ogg", "m4a", "aac", "wma", "opus", "aiff", "aif", "ac3", "mp2", "au", "amr",
               "ape", "mka", "caf", "wv", "m4b", "mpc"]),
    ("Video", ["mp4", "mkv", "avi", "mov", "webm", "flv", "wmv", "m4v", "mpg", "mpeg", "ts", "3gp", "ogv", "vob",
               "asf", "f4v"]),
]
GROUP_OF = {e: name for name, exts in GROUPS for e in exts}
SETTINGS_KEY = "converter"


def dialog_filetypes():
    known = [e for _, exts in GROUPS for e in exts if ce.can_read(e)]
    types_ = [("All supported files", " ".join(f"*.{e}" for e in known))]
    for name, exts in GROUPS:
        ok = [e for e in exts if e in known]
        if ok:
            types_.append((name, " ".join(f"*.{e}" for e in ok)))
    types_.append(("All files", "*.*"))
    return types_


class ConverterTool(BaseTool):
    TITLE = "File Converter"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.files = []
        self.busy = False
        self.job = threading.Event()
        self.last_dir = None
        cfg = load_config().get(SETTINGS_KEY, {})
        if not isinstance(cfg, dict):
            cfg = {}
        b = self.body

        # --- file list ---
        top = tk.Frame(b)
        top.pack(fill="x", padx=10, pady=(10, 2))
        tk.Label(top, text="Files to convert:").pack(side="left")
        self.clear_btn = tk.Button(top, text="Clear", command=self.clear_files)
        self.clear_btn.pack(side="right")
        self.remove_btn = tk.Button(top, text="Remove selected", command=self.remove_selected)
        self.remove_btn.pack(side="right", padx=6)
        self.folder_btn = tk.Button(top, text="Add folder...", command=self.add_folder)
        self.folder_btn.pack(side="right")
        self.add_btn = tk.Button(top, text="Add files...", command=self.add_files)
        self.add_btn.pack(side="right", padx=6)

        box = tk.Frame(b)
        box.pack(fill="both", expand=True, padx=10)
        self.listbox = tk.Listbox(box, height=7, selectmode="extended", activestyle="none",
                                  font=("Segoe UI", 10))
        sb = tk.Scrollbar(box, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.listbox.pack(side="left", fill="both", expand=True)
        self.listbox.bind("<Delete>", lambda e: self.remove_selected())

        # --- options ---
        pick = tk.Frame(b)
        pick.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(pick, text="Convert to:").pack(side="left", anchor="n")
        self.target_var = tk.StringVar()
        self.target_box = FormatPicker(pick, on_change=self.target_chosen)     # scroll it with the mouse wheel
        self.target_box.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.target_box.set_enabled(False)
        row = tk.Frame(b)
        row.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(row, text="Quality:").pack(side="left")
        self.quality_var = tk.StringVar(value=cfg.get("quality", "Balanced"))
        if self.quality_var.get() not in ce.QUALITIES:
            self.quality_var.set("Balanced")
        ttk.Combobox(row, textvariable=self.quality_var, values=list(ce.QUALITIES),
                     state="readonly", width=10).pack(side="left", padx=6)
        self.combine_var = tk.BooleanVar(value=False)
        self.combine_chk = tk.Checkbutton(row, text="Put all pictures into one PDF",
                                          variable=self.combine_var)
        self.hint = tk.Label(b, anchor="w", justify="left", wraplength=640, fg="#444444",
                             text="Add files to begin. Pictures, PDFs, e-books, Word/text files, "
                                  "spreadsheets, audio and video are supported.")
        self.hint.pack(fill="x", padx=10, pady=(4, 0))

        self.delete_var = tk.BooleanVar(value=bool(cfg.get("delete_original", False)))
        self.delete_chk = tk.Checkbutton(b, text="Delete the original after it has been converted "
                                                 "(you can undo this for 15 minutes)",
                                         variable=self.delete_var, anchor="w")
        self.delete_chk.pack(fill="x", padx=10, pady=(6, 0))
        self.undo_bar = tk.Frame(b)                         # shown while some originals can still be restored
        self.undo_label = tk.Label(self.undo_bar, anchor="w", justify="left")
        self.undo_label.pack(side="left", fill="x", expand=True)
        self.undo_btn = tk.Button(self.undo_bar, text="Restore the originals", command=self.restore_originals)
        self.undo_btn.pack(side="right")
        self._undo_job = None

        dest = tk.Frame(b)
        dest.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(dest, text="Save to:").pack(side="left")
        self.mode_var = tk.StringVar(value=cfg.get("mode", "same") if cfg.get("mode") in ("same", "folder") else "same")
        tk.Radiobutton(dest, text="Next to each original", variable=self.mode_var, value="same",
                       command=self.update_dest_state).pack(side="left", padx=(8, 0))
        tk.Radiobutton(dest, text="This folder:", variable=self.mode_var, value="folder",
                       command=self.update_dest_state).pack(side="left", padx=(8, 0))
        saved = cfg.get("folder")
        self.dest_var = tk.StringVar(value=saved if saved and Path(saved).exists()
                                     else str(Path.home() / "Documents"))
        self.dest_entry = tk.Entry(dest, textvariable=self.dest_var)
        self.dest_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.dest_btn = tk.Button(dest, text="Browse...", command=self.browse_dest)
        self.dest_btn.pack(side="left")

        btns = tk.Frame(b)
        btns.pack(fill="x", padx=10, pady=10)
        self.go_btn = tk.Button(btns, text="Convert", width=14, font=("Segoe UI", 10, "bold"),
                                command=self.start)
        self.go_btn.pack(side="left")
        self.cancel_btn = tk.Button(btns, text="Cancel", width=10, state="disabled", command=self.cancel_job)
        self.cancel_btn.pack(side="left", padx=6)
        self.sched = jobs_schedule.ScheduleBox(btns)
        self.sched.pack(side="left", padx=(12, 0))
        tk.Button(btns, text="Open folder", command=self.open_dest).pack(side="right")

        self.progress = ttk.Progressbar(b, maximum=100)
        self.progress.pack(fill="x", padx=10)
        self.status = tk.Label(b, text="Ready.", anchor="w", fg="#444444")
        self.status.pack(fill="x", padx=10, pady=(2, 4))
        self.log = scrolledtext.ScrolledText(b, height=7, wrap="word", state="disabled",
                                             font=("Segoe UI", 9))
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.update_dest_state()
        self.held_ids = []
        self.refresh_undo()
        self.start_polling()

    # ---------- small helpers ----------
    def write(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.config(state="disabled")
        self.log.see("end")

    def update_dest_state(self):
        state = "normal" if self.mode_var.get() == "folder" and not self.busy else "disabled"
        self.dest_entry.config(state=state)
        self.dest_btn.config(state=state)

    def set_busy(self, busy):
        self.busy = busy
        off = "disabled" if busy else "normal"
        for w in (self.add_btn, self.folder_btn, self.remove_btn, self.clear_btn, self.go_btn):
            w.config(state=off)
        self.cancel_btn.config(state="normal" if busy else "disabled")
        self.target_box.set_enabled(not busy and bool(self.target_box.formats()))
        self.update_dest_state()

    # ---------- the file list ----------
    def add_paths(self, paths):
        have = set(self.files)
        added = 0
        for p in paths:
            p = Path(p)
            if p.is_file() and p not in have:
                self.files.append(p)
                have.add(p)
                added += 1
        self.refresh_list()
        return added

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu: put this file in the list."""
        return self.add_paths([path])

    def open_files(self, paths):
        """Many files from the right-click menu: all of them go in the list."""
        return self.add_paths(paths)

    def add_files(self):
        picked = filedialog.askopenfilenames(parent=self.winfo_toplevel(), title="Choose files to convert",
                                             filetypes=dialog_filetypes())
        if picked:
            self.add_paths(picked)

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self.winfo_toplevel(), title="Add every file in a folder")
        if folder:
            added = self.add_paths(sorted(p for p in Path(folder).iterdir()
                                          if p.is_file() and ce.can_read(p.suffix)))
            if not added:
                self.hint.config(text="That folder has no files this tool can convert.")

    def remove_selected(self):
        for i in sorted(self.listbox.curselection(), reverse=True):
            del self.files[i]
        self.refresh_list()

    def clear_files(self):
        self.files.clear()
        self.refresh_list()

    def refresh_list(self):
        self.listbox.delete(0, "end")
        for p in self.files:
            note = "" if ce.targets_for(p.suffix) else "   (not supported)"
            self.listbox.insert("end", f"{p.name}{note}    -  {p.parent}")
        self.refresh_targets()

    def refresh_targets(self):
        exts = {ce.norm(p.suffix) for p in self.files}
        targets = set()
        for e in exts:
            targets |= ce.targets_for(e)
        ordered = ce.sort_formats(targets)
        groups = []
        for name, _exts in GROUPS:                                  # the chips are grouped like the file types are
            members = [f for f in ordered if (GROUP_OF.get(f) or self._group_of_target(f)) == name]
            if members:
                groups.append((name, members))
        rest = [f for f in ordered if not any(f in m for _n, m in groups)]
        if rest:
            groups.append(("Other", rest))
        self.target_var.set(self.target_box.set_options(groups, self.target_var.get()))
        self.target_box.set_enabled(bool(ordered) and not self.busy)
        self.update_hint()

    @staticmethod
    def _group_of_target(fmt):
        """Which heading a target format goes under (a few formats are only ever something you convert TO)."""
        return {"jpeg": "Pictures", "tif": "Pictures"}.get(fmt)

    def target_chosen(self):
        self.target_var.set(self.target_box.get())
        self.update_hint()

    def target_ext(self):
        return self.target_var.get().lower()

    def update_hint(self):
        dst = self.target_ext()
        if not self.files:
            self.hint.config(text="Add files to begin. Pictures, PDFs, e-books, Word/text files, "
                                  "spreadsheets, audio and video are supported.")
            self.combine_chk.pack_forget()
            return
        if not dst:
            self.hint.config(text="None of these files can be converted.")
            self.combine_chk.pack_forget()
            return
        ok, notes = 0, []
        for p in self.files:
            src = ce.norm(p.suffix)
            if src == ce.norm_out(dst):
                notes.append(f"{p.name} is already .{dst}")
                continue
            problem = ce.missing_requirement(src, dst)
            if problem:
                notes.append(f"{p.name}: {problem}")
            else:
                ok += 1
        text = f"{ok} of {len(self.files)} file(s) can be converted to {dst.upper()}."
        if notes:
            shown = "; ".join(notes[:3]) + (f"; and {len(notes) - 3} more" if len(notes) > 3 else "")
            text += "  Skipped: " + shown + "."
        self.hint.config(text=text)
        pics = [p for p in self.files if ce.norm(p.suffix) in ce.IMAGE_IN]
        if dst == "pdf" and len(pics) >= 2:
            if not self.combine_chk.winfo_ismapped():
                self.combine_chk.pack(side="left", padx=(18, 0))
        else:
            self.combine_chk.pack_forget()
            self.combine_var.set(False)

    # ---------- destination ----------
    def browse_dest(self):
        folder = filedialog.askdirectory(parent=self.winfo_toplevel(), initialdir=self.dest_var.get() or None,
                                         title="Choose where to save the converted files")
        if folder:
            self.dest_var.set(folder)

    def open_dest(self):
        folder = self.last_dir or (self.dest_var.get() if self.mode_var.get() == "folder" else
                                   (self.files[0].parent if self.files else None))
        if folder and Path(folder).exists():
            open_folder(folder)
        else:
            self.status.config(text="Nothing to open yet.")

    # ---------- running ----------
    def cancel_job(self):
        self.job.set()
        self.status.config(text="Cancelling...")

    def start(self):
        dst = self.target_ext()
        if not self.files or not dst:
            self.status.config(text="Add some files and pick a format first.")
            return
        ok, when = self.sched.read(self.status)
        if not ok:
            return
        mode = self.mode_var.get()
        out_dir = None
        if mode == "folder":
            out_dir = Path(self.dest_var.get().strip() or ".")
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                messagebox.showerror("Can't use that folder", str(e), parent=self.winfo_toplevel())
                return
        save_config({SETTINGS_KEY: {"mode": mode, "folder": self.dest_var.get(),
                                    "quality": self.quality_var.get(),
                                    "delete_original": bool(self.delete_var.get())}})
        self.job = threading.Event()
        self.last_dir = None
        self.progress["value"] = 0
        if when is None:
            self.set_busy(True)
        self.held_ids = []
        args = (list(self.files), dst, out_dir, {"quality": self.quality_var.get()},
                self.combine_var.get(), self.job, bool(self.delete_var.get()))
        names = [Path(f).name for f in self.files]
        self.start_job("Convert %s to %s" % (names[0] if len(names) == 1 else "%d files" % len(names), dst.upper()), self.worker, *args,
                       extra=(self.job,), result_path=str(out_dir) if out_dir else "", start_at=when)
        if when is not None:
            self.status.config(text=jobs_schedule.describe(when))

    def worker(self, files, dst, out_dir, opts, combine, job, delete_original=False):
        stop = types.SimpleNamespace(is_set=lambda: self.cancel.is_set() or job.is_set())
        ok = fail = skipped = 0
        dirs = []
        todo = list(files)
        if combine and dst == "pdf":
            pics = [p for p in todo if ce.norm(p.suffix) in ce.IMAGE_IN]
            if len(pics) >= 2:
                target_dir = out_dir or pics[0].parent
                self.post("status", f"Combining {len(pics)} pictures into one PDF...")
                try:
                    pdf = ce.combine_images_to_pdf(pics, target_dir)
                    self.post("log", f"✓ {len(pics)} pictures -> {pdf.name}")
                    dirs.append(str(target_dir))
                    ok += len(pics)
                    if delete_original:
                        for pic in pics:
                            self._hold_original(pic, pdf)
                    todo = [p for p in todo if p not in pics]
                except Exception as e:  # noqa: BLE001
                    self.post("log", f"✗ Couldn't combine the pictures: {e}")
                    fail += len(pics)
                    todo = [p for p in todo if p not in pics]
        total = len(todo) or 1
        for i, src in enumerate(todo, 1):
            if stop.is_set():
                break
            s = ce.norm(src.suffix)
            if s == ce.norm_out(dst):
                self.post("log", f"- {src.name}: already .{dst}, skipped")
                skipped += 1
                continue
            problem = ce.missing_requirement(s, dst)
            if problem:
                if problem.startswith("can't"):
                    self.post("log", f"- {src.name}: {problem}, skipped")
                    skipped += 1
                else:
                    self.post("log", f"✗ {src.name}: {problem}")
                    fail += 1
                continue
            self.post("status", f"[{i}/{len(todo)}] {src.name} -> {dst.upper()}")
            target_dir = out_dir or src.parent

            def progress(frac, i=i):
                self.post("progress", ((i - 1) + max(0.0, min(frac, 1.0))) * 100 / total)

            try:
                outs, note = ce.convert(src, dst, target_dir, opts, stop, progress)
                names = ", ".join(p.name for p in outs[:2]) + (" ..." if len(outs) > 2 else "")
                self.post("log", f"✓ {src.name} -> {names}" + (f"\n    note: {note}" if note else ""))
                dirs.append(str(outs[0].parent if outs and outs[0].is_file() else
                                (outs[0].parent if outs else target_dir)))
                ok += 1
                if delete_original and outs and all(Path(o).exists() for o in outs):
                    for o in outs[:1]:
                        self._hold_original(src, o)
            except ce.Cancelled:
                break
            except ce.ConvertError as e:
                self.post("log", f"✗ {src.name}: {e}")
                fail += 1
            except Exception as e:  # noqa: BLE001
                self.post("log", f"✗ {src.name}: unexpected error ({type(e).__name__}: {e})")
                fail += 1
            self.post("progress", i * 100 / total)
        self.post("finished", ok, fail, skipped, stop.is_set(), dirs[-1] if dirs else "")

    def _hold_original(self, src, out):
        """Move the original into the 15-minute holding folder (never when it is the converted file itself)."""
        try:
            if Path(src).resolve() == Path(out).resolve():
                return
        except OSError:
            return
        iid = convert_trash.hold(src)
        if iid:
            self.post("held", iid, Path(src).name)
        else:
            self.post("log", f"! Couldn't remove the original {Path(src).name}; it was left where it is.")

    # ---------- the undo bar ----------
    def restore_originals(self):
        n = convert_trash.restore_all()
        self.write(f"Restored {n} original file(s)." if n else "Nothing left to restore.")
        self.refresh_undo()

    def refresh_undo(self):
        if self._undo_job is not None:
            try:
                self.after_cancel(self._undo_job)
            except tk.TclError:
                pass
            self._undo_job = None
        try:
            convert_trash.purge_expired()
            rows = convert_trash.pending()
            if not rows:
                self.undo_bar.pack_forget()
                return
            left = rows[-1]["left"]
            self.undo_label.config(text=f"{len(rows)} original(s) removed. They can be restored for "
                                        f"{left // 60}:{left % 60:02d} more, then they are deleted for good.")
            if not self.undo_bar.winfo_ismapped():
                self.undo_bar.pack(fill="x", padx=10, pady=(4, 0), after=self.delete_chk)
            self._undo_job = self.after(1000, self.refresh_undo)
        except tk.TclError:
            self._undo_job = None

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "held":
            self.held_ids.append(msg[1])
            self.refresh_undo()
        elif kind == "progress":
            self.progress["value"] = msg[1]
        elif kind == "status":
            self.status.config(text=msg[1])
        elif kind == "log":
            self.write(msg[1])
        elif kind == "finished":
            ok, fail, skipped, cancelled, folder = msg[1:]
            self.set_busy(False)
            self.update_hint()
            if folder:
                self.last_dir = folder
            if cancelled:
                self.status.config(text="Cancelled.")
                self.write(f"Cancelled. {ok} file(s) were finished before that.")
                return
            self.progress["value"] = 100 if ok else 0
            summary = f"Done: {ok} converted" + (f", {fail} failed" if fail else "") + \
                      (f", {skipped} skipped" if skipped else "") + "."
            self.status.config(text=summary)
            self.write(summary)
            if ok and folder and messagebox.askyesno("Conversion complete", f"{summary}\n\nOpen the folder?\n{folder}",
                                                     parent=self.winfo_toplevel()):
                open_folder(folder)
