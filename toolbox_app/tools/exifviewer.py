"""EXIF tool: see what is written inside your pictures (camera, settings, date and the GPS location of where it was taken)
and remove it before you share them. Removing is done on a copy by default, JPEG and PNG pictures keep exactly the same
picture (it is checked), and the way a picture is turned always stays so it still shows the right way up."""
import itertools
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import exif_engine as xe
from toolbox_app import resizer
from toolbox_app.core import BaseTool, load_config, log_error, open_folder, save_config

SETTINGS_KEY = "exiftool"


def _card(parent, expand=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if expand else "x", expand=expand, padx=10, pady=(10, 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if expand else "x", expand=expand, padx=14, pady=12)
    return inner


def contains_text(info):
    parts = []
    if info["has_location"]:
        parts.append("location")
    if info["has_camera"]:
        parts.append("camera")
    if info["has_date"]:
        parts.append("date")
    if parts:
        return ", ".join(parts)
    return "other info" if info["has_any"] else "nothing"


class ExifTool(BaseTool):
    TITLE = "EXIF tool"
    ask_files = staticmethod(lambda **kw: filedialog.askopenfilenames(**kw))
    ask_folder = staticmethod(lambda **kw: filedialog.askdirectory(**kw))
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent, icon="warning", default="no"))
    open_url = staticmethod(lambda url: webbrowser.open(url))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg = cfg if isinstance(cfg, dict) else {}
        self.items = []                               # {"id", "path", "info", "status"}
        self._ids = itertools.count(1)
        self.busy = False
        self.last_dir = None
        body = self.body

        top = _card(body)
        tk.Label(top, text="Pictures often carry the camera, the date and the exact place they were taken. "
                           "Look at it here, and remove it before you share a picture.", anchor="w", justify="left",
                 wraplength=640).pack(fill="x")
        bar = tk.Frame(top)
        bar.pack(fill="x", pady=(8, 0))
        tk.Button(bar, text="Add pictures...", command=self.add_files).pack(side="left")
        tk.Button(bar, text="Add folder...", command=self.add_folder).pack(side="left", padx=6)
        tk.Button(bar, text="Clear", command=self.clear).pack(side="right")
        tk.Button(bar, text="Remove selected", command=self.remove_selected).pack(side="right", padx=6)
        box = tk.Frame(top)
        box.pack(fill="x", pady=(8, 0))
        self.tree = ttk.Treeview(box, columns=("picture", "has", "result"), show="headings", height=5, selectmode="extended")
        for col, text, w in (("picture", "Picture", 260), ("has", "Contains", 170), ("result", "Result", 220)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="w", stretch=col != "has")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="x", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_details())
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        resizer.make_resizable(self.tree, key="exif.list", min_size=(200, 60))

        det = _card(body, expand=True)
        self.banner = tk.Label(det, text="Add a picture and pick it in the list.", anchor="w", justify="left", wraplength=640)
        self.banner.pack(fill="x")
        self.map_row = tk.Frame(det)
        self.map_btn = tk.Button(self.map_row, text="Show on a map", command=self.show_map)
        self.map_btn.pack(side="left")
        self.copy_btn = tk.Button(self.map_row, text="Copy position", command=self.copy_position)
        self.copy_btn.pack(side="left", padx=6)
        dbox = tk.Frame(det)
        dbox.pack(fill="both", expand=True, pady=(8, 0))
        self.details = ttk.Treeview(dbox, columns=("value",), show="tree headings", height=9, selectmode="browse")
        self.details.heading("#0", text="Item")
        self.details.heading("value", text="Value")
        self.details.column("#0", width=200, anchor="w")
        self.details.column("value", width=420, anchor="w")
        sb2 = ttk.Scrollbar(dbox, orient="vertical", command=self.details.yview)
        self.details.configure(yscrollcommand=sb2.set)
        self.details.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")
        resizer.make_resizable(self.details, key="exif.details", min_size=(200, 80))

        rm = _card(body)
        tk.Label(rm, text="Remove from the pictures:", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
        self.loc_var = tk.BooleanVar(value=bool(cfg.get("location", True)))
        self.cam_var = tk.BooleanVar(value=bool(cfg.get("camera", False)))
        self.date_var = tk.BooleanVar(value=bool(cfg.get("date", False)))
        self.all_var = tk.BooleanVar(value=bool(cfg.get("everything", False)))
        row = tk.Frame(rm)
        row.pack(fill="x", pady=(4, 0))
        self.checks = []
        for text, var in (("Location (GPS)", self.loc_var), ("Camera and lens (make, model, serial numbers)", self.cam_var),
                          ("Date and time", self.date_var), ("Everything", self.all_var)):
            c = tk.Checkbutton(row, text=text, variable=var, command=self.options_changed)
            c.pack(side="left", padx=(0, 12))
            self.checks.append(c)
        tk.Label(rm, text="The picture itself isn't touched (JPEG and PNG only). The way it is turned stays, so it still shows "
                          "the right way up. A small preview inside the file is dropped.", anchor="w", justify="left",
                 wraplength=640, fg="#888888").pack(fill="x", pady=(4, 0))
        out = tk.Frame(rm)
        out.pack(fill="x", pady=(8, 0))
        tk.Label(out, text="Save:").pack(side="left")
        self.where_var = tk.StringVar(value=cfg.get("where") if cfg.get("where") in ("suffix", "folder", "replace") else "suffix")
        for value, text in (("suffix", "A copy next to it (ending in _clean)"), ("folder", "Into this folder:"),
                            ("replace", "Replace the original")):
            tk.Radiobutton(out, text=text, variable=self.where_var, value=value, command=self.options_changed).pack(side="left", padx=(8, 0))
        saved = cfg.get("folder")
        self.dest_var = tk.StringVar(value=saved if saved and Path(saved).exists() else str(Path.home() / "Pictures"))
        self.dest_entry = tk.Entry(rm, textvariable=self.dest_var)
        self.dest_btn = tk.Button(rm, text="Browse...", command=self.browse_dest)
        frow = tk.Frame(rm)
        frow.pack(fill="x", pady=(4, 0))
        self.dest_entry.pack(in_=frow, side="left", fill="x", expand=True)
        self.dest_btn.pack(in_=frow, side="left", padx=(6, 0))
        acts = tk.Frame(rm)
        acts.pack(fill="x", pady=(10, 0))
        self.go_sel_btn = tk.Button(acts, text="Remove from selected", width=20, command=lambda: self.start(False))
        self.go_sel_btn.pack(side="left")
        self.go_all_btn = tk.Button(acts, text="Remove from all", width=16, command=lambda: self.start(True))
        self.go_all_btn.pack(side="left", padx=6)
        tk.Button(acts, text="Open folder", command=self.open_dest).pack(side="right")
        self.status = tk.Label(rm, text="Ready.", anchor="w", fg="#888888")
        self.status.pack(fill="x", pady=(6, 0))
        self.options_changed()
        self.start_polling()

    # ---------------------------------------------------------------- the list
    def add_paths(self, paths):
        have = {i["path"] for i in self.items}
        added = 0
        for p in paths:
            p = Path(p)
            if p in have or not p.is_file() or p.suffix.lower() not in xe.READ_EXTS:
                continue
            try:
                info = xe.read(p)
            except xe.ExifError:
                continue
            item = {"id": str(next(self._ids)), "path": p, "info": info, "status": "" if info["editable"] else "Can be read, not changed"}
            self.items.append(item)
            self.tree.insert("", "end", iid=item["id"], values=(p.name, contains_text(info), item["status"]))
            have.add(p)
            added += 1
        if added and not self.tree.selection():
            self.tree.selection_set(self.items[0]["id"])
            self.show_details()
        self.options_changed()
        return added

    def open_file(self, path):
        return self.add_paths([path]) > 0

    def open_files(self, paths):
        return self.add_paths(paths) > 0

    def add_files(self):
        exts = " ".join(f"*{e}" for e in xe.READ_EXTS)
        self.add_paths(type(self).ask_files(parent=self, title="Choose pictures", filetypes=[("Pictures", exts), ("All files", "*.*")]))

    def add_folder(self):
        folder = type(self).ask_folder(parent=self, title="Choose a folder of pictures")
        if folder:
            self.add_paths(xe.list_pictures(folder))

    def remove_selected(self):
        if self.busy:
            return
        for iid in self.tree.selection():
            self.tree.delete(iid)
            self.items = [i for i in self.items if i["id"] != iid]
        self.show_details()
        self.options_changed()

    def clear(self):
        if self.busy:
            return
        self.items.clear()
        self.tree.delete(*self.tree.get_children())
        self.show_details()
        self.options_changed()

    def selected_items(self):
        sel = set(self.tree.selection())
        return [i for i in self.items if i["id"] in sel]

    def set_row(self, item, info=None, status=None):
        if info is not None:
            item["info"] = info
        if status is not None:
            item["status"] = status
        if self.tree.exists(item["id"]):
            self.tree.item(item["id"], values=(item["path"].name, contains_text(item["info"]), item["status"]))

    # ---------------------------------------------------------------- the details
    def show_details(self):
        self.details.delete(*self.details.get_children())
        self.map_row.pack_forget()
        sel = self.selected_items()
        if not sel:
            self.banner.config(text="Add a picture and pick it in the list." if not self.items else "Pick a picture in the list.")
            self.options_changed()
            return
        info = sel[0]["info"]
        notes = []
        if info["has_location"]:
            where = f" ({info['gps'][0]}, {info['gps'][1]})" if info["gps"] else ""
            notes.append(f"This picture says where it was taken{where}.")
        if info["has_camera"]:
            notes.append("It names the camera or lens.")
        if info["has_date"]:
            notes.append("It has the date and time.")
        self.banner.config(text=" ".join(notes) if notes else ("Nothing that points to you was found in this picture."
                                                               if not info["has_any"] else "Only technical details were found."))
        if info["gps"]:
            self.map_row.pack(fill="x", pady=(6, 0), after=self.banner)
        for group, rows in info["groups"].items():
            gid = self.details.insert("", "end", text=group, open=group in ("Location", "Camera and lens", "Date and time"))
            for label, value in rows:
                self.details.insert(gid, "end", text=label, values=(value,))
        self.options_changed()

    def show_map(self):
        sel = self.selected_items()
        if sel and sel[0]["info"]["gps"]:
            type(self).open_url(xe.osm_link(sel[0]["info"]["gps"]))
            return True
        return False

    def copy_position(self):
        sel = self.selected_items()
        if sel and sel[0]["info"]["gps"]:
            self.clipboard_clear()
            self.clipboard_append(f"{sel[0]['info']['gps'][0]}, {sel[0]['info']['gps'][1]}")
            self.say("Position copied.")
            return True
        return False

    # ---------------------------------------------------------------- removing
    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else "#888888")

    def options_changed(self):
        everything = bool(self.all_var.get())
        for c, var in zip(self.checks[:3], (self.loc_var, self.cam_var, self.date_var)):
            c.config(state="disabled" if everything or self.busy else "normal")
        self.checks[3].config(state="disabled" if self.busy else "normal")
        folder = "normal" if self.where_var.get() == "folder" and not self.busy else "disabled"
        self.dest_entry.config(state=folder)
        self.dest_btn.config(state=folder)
        can = not self.busy and bool(self.items)
        self.go_sel_btn.config(state="normal" if can and self.tree.selection() else "disabled")
        self.go_all_btn.config(state="normal" if can else "disabled")
        self.save()

    def save(self):
        try:
            save_config({SETTINGS_KEY: {"location": bool(self.loc_var.get()), "camera": bool(self.cam_var.get()),
                                        "date": bool(self.date_var.get()), "everything": bool(self.all_var.get()),
                                        "where": self.where_var.get(), "folder": self.dest_var.get()}})
        except Exception:                                      # noqa: BLE001
            pass

    def browse_dest(self):
        folder = type(self).ask_folder(parent=self, initialdir=self.dest_var.get() or None, title="Save into")
        if folder:
            self.dest_var.set(folder)

    def open_dest(self):
        target = self.last_dir or (self.dest_var.get() if self.where_var.get() == "folder" else
                                   (str(self.items[0]["path"].parent) if self.items else ""))
        if target and Path(target).exists():
            open_folder(Path(target))
        else:
            messagebox.showinfo(self.TITLE, "Nothing to open yet.", parent=self)

    def start(self, everyone):
        if self.busy:
            return False
        chosen = list(self.items) if everyone else self.selected_items()
        todo = [i for i in chosen if i["info"]["editable"]]
        skipped = len(chosen) - len(todo)
        if not chosen:
            self.say("Pick a picture first.", True)
            return False
        if not todo:
            self.say("Those pictures can be read but not changed here (only JPEG and PNG).", True)
            return False
        opts = dict(location=bool(self.loc_var.get()), camera=bool(self.cam_var.get()), date=bool(self.date_var.get()),
                    everything=bool(self.all_var.get()))
        if not any(opts.values()):
            self.say("Tick what to remove first.", True)
            return False
        where = self.where_var.get()
        out_dir = None
        if where == "folder":
            out_dir = Path(self.dest_var.get().strip() or ".")
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self.say(f"I can't use that folder ({exc.strerror or exc}).", True)
                return False
        if where == "replace" and not type(self).confirm(
                "Replace the originals", f"The info is removed from {len(todo)} original picture(s), and they are overwritten. "
                "The pictures themselves stay the same, but the removed info can't be brought back. Continue?", self):
            return False
        self.save()
        self.busy = True
        self.options_changed()
        self.say("Working...")
        paths = [(i, i["path"]) for i in todo]

        def work():
            results = []
            for item, path in paths:
                try:
                    r = xe.strip_file(path, where=where, out_dir=out_dir, **opts)
                    new = xe.read(r["dst"])
                    results.append((item, r, new, ""))
                except xe.ExifError as exc:
                    results.append((item, None, None, str(exc)))
                except Exception:                              # noqa: BLE001
                    log_error()
                    results.append((item, None, None, "That didn't work."))
            self.q.put(("done", results, skipped, str(out_dir) if out_dir else ""))

        threading.Thread(target=work, daemon=True).start()
        return True

    def handle_message(self, msg):
        if msg[0] != "done":
            return
        _k, results, skipped, folder = msg
        ok = 0
        for item, r, new, err in results:
            if r is None:
                self.set_row(item, status=err)
                continue
            ok += 1
            what = ", ".join(r["removed"]) if r["removed"] else "nothing was there to remove"
            self.set_row(item, info=new if r["dst"] == item["path"] else None,
                         status=f"Removed: {what}" + ("" if r["dst"] == item["path"] else f" -> {r['dst'].name}"))
            self.last_dir = str(r["dst"].parent)
        self.busy = False
        text = f"Done: {ok} of {len(results)} pictures cleaned."
        if skipped:
            text += f" {skipped} can't be changed here (only JPEG and PNG)."
        self.say(text, ok == 0)
        self.show_details()

    def destroy(self):
        self.save()
        self.stop_work()
        super().destroy()
