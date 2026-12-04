"""Barcode & QR: read codes from a picture, or from your camera (which stays OFF until you turn it on), and make your
own QR codes and barcodes on the picture tab."""
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from toolbox_app import dpi
from toolbox_app import resizer
from toolbox_app import camera_engine as ce
from toolbox_app import qr_engine as qe
from toolbox_app.core import BaseTool, load_config, save_config
from toolbox_app.tools.camera_panel import CameraPanel

SETTINGS_KEY = "qrscanner"
PICTURES = [("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"), ("All files", "*.*")]
SCAN_EVERY = 6                              # look at every 6th camera picture


def _card(parent, **pack):
    card = tk.Frame(parent)
    card._card = True
    card.pack(padx=6, pady=(8, 0), **pack)
    inner = tk.Frame(card)
    inner.pack(fill="both", expand=True, padx=12, pady=10)
    return inner


class QrScannerTool(BaseTool):
    TITLE = "Barcode & QR"
    lister = staticmethod(ce.list_cameras)                     # tests replace these
    starter = staticmethod(ce.open_camera)
    scanner = staticmethod(qe.scan_image)
    array_scanner = staticmethod(qe.scan_array)
    code_saver = staticmethod(lambda parent: filedialog.asksaveasfilename(
        parent=parent, title="Save code", defaultextension=".png", initialfile="code.png",
        filetypes=[("PNG picture", "*.png"), ("JPEG picture", "*.jpg")]))
    picker = staticmethod(lambda parent: filedialog.askopenfilename(parent=parent, title="Choose a picture", filetypes=PICTURES))
    browser = staticmethod(webbrowser.open)
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.results = []                       # every code found so far
        self.shown = {}
        self.photo = None
        self.scanning = False
        self.frame_no = 0
        self.made = None                        # the last code made (a picture)
        kind = self.cfg.get("make_kind")
        self.kind_var = tk.StringVar(value=next((l for l, k, _h in qe.GENERATE_KINDS if k == kind), qe.GENERATE_KINDS[0][0]))
        self.make_text = tk.StringVar()
        self.stop_var = tk.BooleanVar(value=bool(self.cfg.get("stop_when_found", True)))
        self._build_ui()
        self.start_polling()

    def _build_ui(self):
        outer = tk.Frame(self.body)
        outer.pack(fill="both", expand=True)
        left = _card(outer, side="left", fill="y", anchor="n")
        nb = ttk.Notebook(left)
        nb.pack()
        pic, cam = tk.Frame(nb), tk.Frame(nb)
        nb.add(pic, text="  From a picture  ")
        nb.add(cam, text="  From the camera  ")
        self.notebook = nb
        row = tk.Frame(pic)
        row.pack(fill="x", pady=(8, 0))
        tk.Button(row, text="Open picture...", command=self.open_picture).pack(side="left")
        tk.Button(row, text="Paste picture", command=self.paste_picture).pack(side="left", padx=6)
        self.canvas = tk.Canvas(pic, width=dpi.px(480), height=dpi.px(300), bg="#111111", highlightthickness=0)
        self.canvas.pack(pady=8)
        self.canvas_text = self.canvas.create_text(dpi.px(240), dpi.px(150), fill="#bbbbbb", font=("Segoe UI", 12),
                                                   width=dpi.px(400),
                                                   text="Open or paste a picture with a QR code or barcode in it, or make a code below.")
        self.canvas_image = self.canvas.create_image(dpi.px(240), dpi.px(150))
        self._shown = None
        resizer.make_resizable(self.canvas, key="qr.picture", min_size=(240, 150), on_resize=self._pic_resized, wheel=True)
        make = tk.Frame(pic)
        make.pack(fill="x")
        tk.Label(make, text="Make a code", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
        row = tk.Frame(make)
        row.pack(fill="x", pady=(2, 0))
        self.make_entry = tk.Entry(row, textvariable=self.make_text, width=34)
        self.make_entry.pack(side="left", fill="x", expand=True)
        self.make_entry.bind("<Return>", lambda e: self.make_code())
        tk.Button(row, text="Make code", command=self.make_code).pack(side="left", padx=(6, 0))
        row = tk.Frame(make)
        row.pack(fill="x", pady=(4, 0))
        self.kind_box = ttk.Combobox(row, textvariable=self.kind_var, state="readonly", width=30,
                                     values=[l for l, _k, _h in qe.GENERATE_KINDS])
        self.kind_box.pack(side="left")
        self.kind_box.bind("<<ComboboxSelected>>", lambda e: self.kind_changed())
        self.save_code_btn = tk.Button(row, text="Save code...", state="disabled", command=self.save_code)
        self.save_code_btn.pack(side="left", padx=6)
        self.kind_hint = tk.Label(make, text="", anchor="w", justify="left", wraplength=460, fg="#888888")
        self.kind_hint.pack(fill="x")
        self.kind_changed(save=False)
        self.panel = CameraPanel(cam, self, self.on_camera_frame, last_camera=str(self.cfg.get("camera", "")))
        self.panel.pack(pady=(8, 0))
        tk.Checkbutton(cam, text="Turn the camera off when a code is found", variable=self.stop_var,
                       command=self.save).pack(anchor="w", pady=(6, 0))
        right = _card(outer, side="left", fill="both", expand=True)
        tk.Label(right, text="Found", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
        frame = tk.Frame(right)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=("what", "text"), show="headings", height=8, selectmode="browse")
        self.tree.heading("what", text="Type")
        self.tree.heading("text", text="Content")
        self.tree.column("what", width=130)
        self.tree.column("text", width=240)
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sy.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_detail())
        self.detail = tk.Text(right, height=6, width=40, wrap="word", state="disabled")
        self.detail.pack(fill="x", pady=(6, 0))
        resizer.make_resizable(self.detail, key="qr.detail", min_size=(200, 50))
        row = tk.Frame(right)
        row.pack(fill="x", pady=(6, 0))
        self.copy_btn = tk.Button(row, text="Copy", command=self.copy)
        self.copy_btn.pack(side="left")
        self.pw_btn = tk.Button(row, text="Copy Wi-Fi password", command=self.copy_password)
        self.link_btn = tk.Button(row, text="Open link", command=self.open_link)
        tk.Button(row, text="Clear", command=self.clear).pack(side="right")
        self.status = tk.Label(right, text="", anchor="w", justify="left", wraplength=360)
        self.status.pack(fill="x", pady=(6, 0))

    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else self.title_label.cget("fg"))

    # ------------------------------------------------------------ pictures
    def open_picture(self, path=None):
        path = path or type(self).picker(self)
        if not path:
            return False
        return self.scan_picture(path)

    def paste_picture(self):
        try:
            from PIL import ImageGrab
            im = ImageGrab.grabclipboard()
        except Exception:                                        # noqa: BLE001
            im = None
        if im is None or isinstance(im, list):
            self.say("There's no picture on the clipboard. Copy one first (or use Open picture).", True)
            return False
        return self.scan_picture(im)

    def scan_picture(self, source):
        if self.scanning:
            return False
        self.scanning = True
        self.say("Looking for codes...")
        cls = type(self)

        def work():
            from PIL import Image
            im = source
            if isinstance(source, (str, bytes)) or hasattr(source, "__fspath__"):
                im = Image.open(source)
                im.load()
            im = im.convert("RGB")
            found = cls.scanner(im)
            return im, found

        def done(result, error):
            self.scanning = False
            if error is not None:
                self.say(str(error) if isinstance(error, qe.ScanError) else "That picture couldn't be opened.", True)
                return
            im, found = result
            self.show_picture(im, found)
            if not found:
                self.say("No QR code or barcode was found in that picture. Try a sharper, closer picture.", True)
            else:
                self.add_results(found)
                self.say(f"Found {len(found)} code{'s' if len(found) != 1 else ''}.")

        self.background(work, done)
        return True

    def _pic_resized(self, w, h):
        self.canvas.coords(self.canvas_text, w // 2, h // 2)
        self.canvas.coords(self.canvas_image, w // 2, h // 2)
        self.canvas.itemconfig(self.canvas_text, width=max(60, w - 80))
        if self._shown is not None:
            self.show_picture(*self._shown)

    def show_picture(self, im, found):
        self._shown = (im, found)
        try:
            from PIL import ImageTk
            marked = qe.draw_boxes(im, found) if found else im
            marked = marked.copy()
            cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
            marked.thumbnail((cw, ch) if cw > 60 and ch > 60 else (dpi.px(480), dpi.px(300)))
            self.photo = ImageTk.PhotoImage(marked)
            self.canvas.itemconfig(self.canvas_image, image=self.photo)
            self.canvas.itemconfig(self.canvas_text, text="")
        except Exception:                                        # noqa: BLE001
            pass

    # ------------------------------------------------------------ making codes
    def kind_id(self):
        return next((k for l, k, _h in qe.GENERATE_KINDS if l == self.kind_var.get()), "QRCode")

    def kind_changed(self, save=True):
        hint = next((h for _l, k, h in qe.GENERATE_KINDS if k == self.kind_id()), "")
        self.kind_hint.config(text="This kind can hold: " + hint)
        if save:
            self.save()

    def make_code(self):
        """Draw the code for the typed text in the picture area."""
        text = self.make_text.get()
        try:
            im = qe.generate(text.strip() if self.kind_id() != "QRCode" else text, self.kind_id(), 300)
        except qe.ScanError as e:
            self.say(str(e), True)
            return False
        self.made = im
        self.show_picture(im, [])
        self.save_code_btn.config(state="normal")
        self.say("Code made. Save it as a picture with \"Save code...\" (scan it with a phone to check).")
        return True

    def save_code(self):
        if self.made is None:
            self.say("Make a code first.", True)
            return False
        path = type(self).code_saver(self)
        if not path:
            return False
        try:
            import os
            if not os.path.splitext(path)[1]:
                path += ".png"
            im = self.made
            if path.lower().endswith((".jpg", ".jpeg")):
                im.save(path, quality=95)
            else:
                im.save(path)
        except Exception:                                        # noqa: BLE001
            self.say("The code couldn't be saved there.", True)
            return False
        self.say(f"Saved: {path}")
        return True

    # ------------------------------------------------------------ camera
    def on_camera_frame(self, arr):
        self.frame_no += 1
        if self.frame_no % SCAN_EVERY == 0 and not self.scanning:
            self.scanning = True
            cls = type(self)
            snap = arr.copy()

            def done(found, error):
                self.scanning = False
                if error is None and found:
                    new = self.add_results(found)
                    if new:
                        self.say(f"Found {len(new)} new code{'s' if len(new) != 1 else ''}.")
                        if self.stop_var.get():
                            self.panel.turn_off(quiet=True)
                            self.panel.say("The camera was turned off because a code was found.")

            self.background(lambda: cls.array_scanner(snap), done)
        return arr

    # ------------------------------------------------------------ results
    def add_results(self, found):
        new = []
        for r in found:
            key = (r["text"], r["format_id"])
            if any((x["text"], x["format_id"]) == key for x in self.results):
                continue
            self.results.append(r)
            new.append(r)
            iid = str(len(self.results) - 1)
            self.shown[iid] = r
            self.tree.insert("", "end", iid=iid, values=(qe.describe(r), r["text"].replace("\n", " ")[:80]))
        if new:
            last = str(len(self.results) - 1)
            self.tree.selection_set(last)
            self.tree.see(last)
        return new

    def selected(self):
        sel = self.tree.selection()
        return self.shown.get(sel[0]) if sel else None

    def show_detail(self):
        r = self.selected()
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        for b in (self.pw_btn, self.link_btn):
            b.pack_forget()
        if r:
            text = r["text"]
            wifi = qe.parse_wifi(text) if r["kind"] == "wifi" else None
            if wifi:
                text = (f"Network: {wifi['ssid']}\nSecurity: {wifi['security']}\n"
                        f"Password: {wifi['password'] or '(none)'}\n{'Hidden network' if wifi['hidden'] else ''}").strip()
                if wifi["password"]:
                    self.pw_btn.pack(side="left", padx=6)
            self.detail.insert("1.0", f"{r['format']}\n\n{text}")
            if r["kind"] == "link" and qe.safe_link(r["text"]):
                self.link_btn.pack(side="left", padx=6)
        self.detail.config(state="disabled")

    def copy(self):
        r = self.selected()
        if not r:
            self.say("Pick a code in the list first.")
            return False
        self.clipboard_clear()
        self.clipboard_append(r["text"])
        self.say("Copied.")
        return True

    def copy_password(self):
        r = self.selected()
        w = qe.parse_wifi(r["text"]) if r else None
        if not w or not w["password"]:
            return False
        self.clipboard_clear()
        self.clipboard_append(w["password"])
        self.say("Wi-Fi password copied.")
        return True

    def open_link(self):
        r = self.selected()
        if not r or not qe.safe_link(r["text"]):
            self.say("Only ordinary web links can be opened from here.", True)
            return False
        if not type(self).confirm("Open link", f"Open this link in your browser?\n\n{r['text']}\n\nOnly open links from codes you trust.", self):
            return False
        type(self).browser(r["text"].strip())
        return True

    def clear(self):
        self.results = []
        self.shown = {}
        self.tree.delete(*self.tree.get_children())
        self.show_detail()
        self.say("")

    # ------------------------------------------------------------ saving
    def save(self):
        try:
            save_config({SETTINGS_KEY: {"stop_when_found": bool(self.stop_var.get()), "camera": self.panel.last_camera,
                                        "make_kind": self.kind_id()}})
        except Exception:                                        # noqa: BLE001
            pass

    def go_back(self):
        self.panel.turn_off(quiet=True)
        self.save()
        super().go_back()

    def destroy(self):
        try:
            self.panel.turn_off(quiet=True)
        except Exception:                                        # noqa: BLE001
            pass
        self.save()
        super().destroy()
