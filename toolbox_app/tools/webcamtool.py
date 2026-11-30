"""Webcam Filters: your camera with fun picture effects and the classic brightness / contrast / colour sliders, like
the old webcam programs. The camera is OFF until you turn it on."""
import os
import time
import tkinter as tk
from tkinter import filedialog, ttk

from toolbox_app import camera_engine as ce
from toolbox_app.core import BaseTool, load_config, save_config
from toolbox_app.tools.camera_panel import CameraPanel

SETTINGS_KEY = "webcam"


def _card(parent, **pack):
    card = tk.Frame(parent)
    card._card = True
    card.pack(padx=6, pady=(8, 0), **pack)
    inner = tk.Frame(card)
    inner.pack(fill="both", expand=True, padx=12, pady=10)
    return inner


def _snapshot_name():
    return time.strftime("webcam-%Y%m%d-%H%M%S.png")


class WebcamTool(BaseTool):
    TITLE = "Webcam Filters"
    lister = staticmethod(ce.list_cameras)                     # tests replace these
    starter = staticmethod(ce.open_camera)
    vstarter = staticmethod(ce.VirtualCamera)                  # sends pictures to other programs (tests replace it)
    saver = staticmethod(lambda parent: filedialog.asksaveasfilename(
        parent=parent, title="Save picture", defaultextension=".png", initialfile=_snapshot_name(),
        filetypes=[("PNG picture", "*.png"), ("JPEG picture", "*.jpg")]))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.ctx = ce.Context()
        self.last_output = None
        self.vcam = None
        self.share = tk.BooleanVar(value=False)
        fid = self.cfg.get("filter")
        self.filter_id = fid if fid in ce.FILTER_IDS else "normal"
        self.bright = tk.IntVar(value=self._num(self.cfg.get("brightness"), 0, -100, 100))
        self.contrast = tk.DoubleVar(value=self._num(self.cfg.get("contrast"), 1.0, 0.2, 3.0))
        self.saturation = tk.DoubleVar(value=self._num(self.cfg.get("saturation"), 1.0, 0.0, 3.0))
        self.mirror = tk.BooleanVar(value=bool(self.cfg.get("mirror", True)))
        self._build_ui()
        self.start_polling()

    @staticmethod
    def _num(v, default, lo, hi):
        try:
            return max(lo, min(hi, type(default)(v)))
        except (TypeError, ValueError):
            return default

    def _build_ui(self):
        outer = tk.Frame(self.body)
        outer.pack(fill="both", expand=True)
        left = _card(outer, side="left", fill="y", anchor="n")
        self.panel = CameraPanel(left, self, self.on_frame, last_camera=str(self.cfg.get("camera", "")))
        self.panel.pack()
        row = tk.Frame(left)
        row.pack(fill="x", pady=(8, 0))
        self.snap_btn = tk.Button(row, text="Save picture...", command=self.save_picture)
        self.snap_btn.pack(side="left")
        tk.Checkbutton(row, text="Mirror (like a mirror)", variable=self.mirror, command=self.save).pack(side="left", padx=10)
        share = tk.Frame(left)
        share.pack(fill="x", pady=(8, 0))
        self.share_box = tk.Checkbutton(share, text="Send to other programs (Discord, Zoom, OBS...)", variable=self.share,
                                        command=self.toggle_share)
        self.share_box.pack(side="left")
        self.how_btn = tk.Button(share, text="How?", command=self.toggle_help)
        self.how_btn.pack(side="left", padx=8)
        self.help = tk.Label(left, text=ce.SHARE_HELP, anchor="w", justify="left", wraplength=480, fg="#888888")
        self.note = tk.Label(left, text="", anchor="w", justify="left", wraplength=480)
        self.note.pack(fill="x", pady=(4, 0))
        right = _card(outer, side="left", fill="both", expand=True)
        tk.Label(right, text="Effect", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
        frame = tk.Frame(right)
        frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(frame, height=14, exportselection=False, activestyle="none")
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sy.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        for fid, name, _fn in ce.FILTERS:
            self.listbox.insert("end", name)
        self.listbox.selection_set(ce.FILTER_IDS.index(self.filter_id))
        self.listbox.see(ce.FILTER_IDS.index(self.filter_id))
        self.listbox.bind("<<ListboxSelect>>", lambda e: self.pick_filter())
        for text, var, lo, hi, step in (("Brightness", self.bright, -100, 100, 1), ("Contrast", self.contrast, 0.2, 3.0, 0.05),
                                        ("Colour", self.saturation, 0.0, 3.0, 0.05)):
            tk.Label(right, text=text, anchor="w").pack(fill="x", pady=(6, 0))
            tk.Scale(right, variable=var, from_=lo, to=hi, resolution=step, orient="horizontal", showvalue=False,
                     command=lambda v: self.save_later()).pack(fill="x")
        tk.Button(right, text="Reset sliders", command=self.reset_sliders).pack(anchor="w", pady=(6, 0))
        self._save_job = None

    # ------------------------------------------------------------ pictures
    def pick_filter(self):
        sel = self.listbox.curselection()
        if sel:
            self.filter_id = ce.FILTER_IDS[sel[0]]
            self.ctx = ce.Context()
            self.save()

    def reset_sliders(self):
        self.bright.set(0)
        self.contrast.set(1.0)
        self.saturation.set(1.0)
        self.save()

    def on_frame(self, arr):
        out = ce.process(arr, self.filter_id, self.ctx, int(self.bright.get()), float(self.contrast.get()),
                         float(self.saturation.get()), bool(self.mirror.get()))
        self.last_output = out
        if self.vcam is not None:
            try:
                self.vcam.send(out, mirrored=bool(self.mirror.get()))
            except ce.CameraError as e:
                self.stop_share(str(e), problem=True)
        return out

    # ------------------------------------------------------------ other programs
    def toggle_help(self):
        if self.help.winfo_manager():
            self.help.pack_forget()
        else:
            self.help.pack(fill="x", pady=(4, 0), before=self.note)
        return bool(self.help.winfo_manager())

    def toggle_share(self):
        if self.share.get():
            return self.start_share()
        self.stop_share("Stopped sending to other programs.")
        return False

    def start_share(self):
        if self.vcam is not None:
            return True
        try:
            self.vcam = type(self).vstarter(ce.WIDTH, ce.HEIGHT, 30)
        except ce.CameraError as e:
            self.vcam = None
            self.share.set(False)
            self.note.config(text=str(e), fg="#d9534f")
            return False
        except Exception:                                        # noqa: BLE001
            self.vcam = None
            self.share.set(False)
            self.note.config(text=ce.explain_virtual_error(""), fg="#d9534f")
            return False
        tail = "" if self.panel.running else " Turn the camera on to start the picture."
        self.note.config(text=f"Sending to other programs. In Discord, Zoom and the rest, pick \"{self.vcam.device}\" "
                              f"as the camera.{tail}", fg=self.title_label.cget("fg"))
        return True

    def stop_share(self, message="", problem=False):
        vcam, self.vcam = self.vcam, None
        if vcam is not None:
            vcam.close()
        try:
            self.share.set(False)
            if message:
                self.note.config(text=message, fg="#d9534f" if problem else self.title_label.cget("fg"))
        except tk.TclError:
            pass

    def save_picture(self):
        if self.last_output is None:
            self.note.config(text="Turn the camera on first. There's no picture to save yet.", fg="#d9534f")
            return False
        path = type(self).saver(self)
        if not path:
            return False
        try:
            from PIL import Image
            im = Image.fromarray(self.last_output)
            if path.lower().endswith((".jpg", ".jpeg")):
                im.save(path, quality=92)
            else:
                im.save(path if os.path.splitext(path)[1] else path + ".png")
        except Exception:                                        # noqa: BLE001
            self.note.config(text="The picture couldn't be saved there.", fg="#d9534f")
            return False
        self.note.config(text=f"Saved: {path}", fg=self.title_label.cget("fg"))
        return True

    # ------------------------------------------------------------ saving
    def save_later(self):
        if self._save_job is None:
            self._save_job = self.after(500, self._flush)

    def _flush(self):
        self._save_job = None
        self.save()

    def save(self):
        try:
            save_config({SETTINGS_KEY: {"filter": self.filter_id, "brightness": int(self.bright.get()),
                                        "contrast": round(float(self.contrast.get()), 2),
                                        "saturation": round(float(self.saturation.get()), 2),
                                        "mirror": bool(self.mirror.get()), "camera": self.panel.last_camera}})
        except Exception:                                        # noqa: BLE001
            pass

    def go_back(self):
        self.stop_share()
        self.panel.turn_off(quiet=True)
        self.save()
        super().go_back()

    def destroy(self):
        try:
            self.stop_share()
            self.panel.turn_off(quiet=True)
        except Exception:                                        # noqa: BLE001
            pass
        self.save()
        super().destroy()
