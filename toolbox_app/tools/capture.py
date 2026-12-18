"""Capture Tool: screenshots of an area (with arrows, boxes, blur and text on top, and "copy the text from this area"),
scrolling screenshots, screen recordings as MP4 (with the computer's sound and / or the microphone, a pause button and a
trim step) and GIFs - saved as PNG, MP4 or GIF, optionally made small enough for a Discord upload.
The GIF recorder is the old GIF creator, and the Video trimmer can join in as one more tab (Settings > Content)."""
import os
import shutil
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from toolbox_app import audio_engine as ae
from toolbox_app import capture_engine as ce
from toolbox_app import dpi, system
from toolbox_app import gif_engine as ge
from toolbox_app import trim_engine as te
from toolbox_app.core import BaseTool, load_config, log_error, open_folder, save_config, unique_path
from toolbox_app.tools.gifcreator import START_GRACE_MS, GifCreatorTool, RecordingOverlay, RegionPicker
from toolbox_app.tools.videotrim import PREVIEW_DELAY_MS, RangeBar, VideoTrimTool

CONFIG_KEY = "capture"
MERGE_KEY = "capture_merge"                 # Settings > Content > "Put the Video trimmer into the Capture Tool"
DEFAULTS = {"delay": 0, "color": ce.DEFAULT_COLOR, "limit": "No limit", "fps": 30, "cursor": True, "system": False,
            "mic": False, "countdown": 3, "blur": "Medium"}
FPS_CHOICES = (15, 24, 30, 60)
COUNTDOWN_MAX = 30
SHOT_TOOLS = (("arrow", "↗  Arrow"), ("box", "▭  Box"), ("blur", "▒  Blur"), ("text", "T  Text"),
              ("ocr", "⌖  Copy text"))
TALL_RATIO = 2.2                            # taller than this (a scrolling capture): fit the width, scroll the height
MAX_PREVIEW_W = 640


def merged():
    """Settings > Content: the Video trimmer is a tab of the Capture Tool (and has no tile of its own)."""
    return bool(system.get_setting(MERGE_KEY, False))


def _clean(d, defaults):
    out = dict(defaults)
    if isinstance(d, dict):
        out.update({k: d[k] for k in defaults if k in d and isinstance(d[k], type(defaults[k]))})
    return out


def _card(parent):
    f = tk.Frame(parent)
    f._card = True
    return f


def _int(var, lo, hi, default):
    try:
        v = int(float(str(var.get()).strip().replace(",", ".")))
    except (ValueError, tk.TclError):
        return default
    return max(lo, min(hi, v))


# =============================================================================================== the Screenshot tab
class ShotPanel(tk.Frame):
    """Capture an area (or the whole screen, or a long scrolling page), mark it up, copy text out of it, save it."""

    ask_save = staticmethod(filedialog.asksaveasfilename)
    ask_open = staticmethod(filedialog.askopenfilename)
    ask_text = staticmethod(lambda parent, title, prompt: simpledialog.askstring(title, prompt, parent=parent))
    ask_color = staticmethod(colorchooser.askcolor)

    def __init__(self, parent, host):
        super().__init__(parent)
        self.host = host
        self.cfg = host.cfg
        self.img = None                        # the picture as captured
        self.items = []                        # the marks on it
        self.saved = True
        self.last_path = None
        self.zoom, self.origin = 1.0, (0, 0)
        self._photo = None
        self._drag = None
        self._busy = False
        self._scroll = None                    # a scrolling capture in progress
        self.tool = tk.StringVar(value="arrow")
        self.v_delay = tk.StringVar(value=str(self.cfg["delay"]))
        self.v_limit = tk.StringVar(value=self.cfg["limit"] if self.cfg["limit"] in dict(ce.DISCORD_TARGETS) else "No limit")
        self.v_blur = tk.StringVar(value=self.cfg["blur"] if self.cfg["blur"] in ce.BLUR_LEVELS else "Medium")
        self.v_line = tk.StringVar(value="4")
        self.v_text = tk.StringVar(value="32")
        self.color = self.cfg["color"] if ce._color(self.cfg["color"], "") else ce.DEFAULT_COLOR
        self._build()

    # ------------------------------------------------------------ building the screen
    def _build(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=10, pady=(10, 0))
        self.btn_area = tk.Button(top, text="⌖  Capture area", font=("Segoe UI", 10, "bold"), padx=10, command=self.capture_area)
        self.btn_area.pack(side="left")
        self.btn_screen = tk.Button(top, text="Whole screen", command=self.capture_screen)
        self.btn_screen.pack(side="left", padx=6)
        self.btn_scroll = tk.Button(top, text="Scrolling capture", command=self.capture_scrolling)
        self.btn_scroll.pack(side="left")
        self.btn_open = tk.Button(top, text="Open picture...", command=self.open_dialog)
        self.btn_open.pack(side="left", padx=6)
        self.btn_paste = tk.Button(top, text="Paste", command=self.paste)
        self.btn_paste.pack(side="left")
        tk.Label(top, text="after").pack(side="left", padx=(14, 4))
        self.sp_delay = tk.Spinbox(top, from_=0, to=10, width=3, textvariable=self.v_delay)
        self.sp_delay.pack(side="left")
        tk.Label(top, text="seconds").pack(side="left", padx=(4, 0))

        self.hint = tk.Label(self, anchor="w", justify="left", fg="#666666", wraplength=760,
                             text="Capture an area of your screen, then draw on it, hide things with blur, or copy the text "
                                  "out of it. Scrolling capture scrolls the page under the area for you and joins the pictures.")
        self.hint.pack(fill="x", padx=12, pady=(6, 0))

        self.tools = tk.Frame(self)
        self.tools.pack(fill="x", padx=10, pady=(8, 0))
        self.tool_btns = {}
        for key, label in SHOT_TOOLS:
            b = tk.Radiobutton(self.tools, text=label, value=key, variable=self.tool, indicatoron=False, padx=9, pady=3,
                               command=self._tool_changed)
            b.pack(side="left", padx=(0, 4))
            self.tool_btns[key] = b
        self.color_btn = tk.Button(self.tools, text="Colour", width=7, command=self.pick_color)
        self.color_btn.pack(side="left", padx=(10, 2))
        self.swatch = tk.Label(self.tools, width=3, relief="solid", bd=1)
        self.swatch.pack(side="left")
        tk.Label(self.tools, text="Line").pack(side="left", padx=(10, 2))
        self.sp_line = tk.Spinbox(self.tools, from_=1, to=40, width=3, textvariable=self.v_line)
        self.sp_line.pack(side="left")
        tk.Label(self.tools, text="Text").pack(side="left", padx=(8, 2))
        self.sp_text = tk.Spinbox(self.tools, from_=8, to=300, width=4, textvariable=self.v_text)
        self.sp_text.pack(side="left")
        tk.Label(self.tools, text="Blur").pack(side="left", padx=(8, 2))
        self.cb_blur = ttk.Combobox(self.tools, textvariable=self.v_blur, values=list(ce.BLUR_LEVELS), state="readonly", width=8)
        self.cb_blur.pack(side="left")
        self.btn_undo = tk.Button(self.tools, text="Undo", command=self.undo)
        self.btn_undo.pack(side="left", padx=(10, 4))
        self.btn_clear = tk.Button(self.tools, text="Clear marks", command=self.clear_marks)
        self.btn_clear.pack(side="left")
        self._paint_swatch()

        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        self.canvas = tk.Canvas(mid, highlightthickness=1, bd=0, height=dpi.px(300), cursor="crosshair")
        self.vsb = ttk.Scrollbar(mid, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._refit())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda e: self._wheel(e, 1))
        self.canvas.bind("<Button-5>", lambda e: self._wheel(e, -1))

        bottom = tk.Frame(self)
        bottom.pack(fill="x", padx=10, pady=(8, 4))
        self.btn_copy = tk.Button(bottom, text="Copy picture", command=self.copy_picture)
        self.btn_copy.pack(side="left")
        self.btn_save = tk.Button(bottom, text="Save as...", font=("Segoe UI", 10, "bold"), padx=10, command=self.save_as)
        self.btn_save.pack(side="left", padx=6)
        self.btn_desktop = tk.Button(bottom, text="Save to desktop", command=self.save_to_desktop)
        self.btn_desktop.pack(side="left")
        tk.Label(bottom, text="Keep it under").pack(side="left", padx=(14, 4))
        self.cb_limit = ttk.Combobox(bottom, textvariable=self.v_limit, values=[n for n, _ in ce.DISCORD_TARGETS],
                                     state="readonly", width=28)
        self.cb_limit.pack(side="left")
        self.btn_paint = tk.Button(bottom, text="Open in Paint", command=self.send_to_paint)
        self.btn_paint.pack(side="left", padx=(14, 0))
        self.btn_discard = tk.Button(bottom, text="Discard", command=self.discard)
        self.btn_discard.pack(side="left", padx=6)
        self.status = tk.Label(self, text="", anchor="w", justify="left", wraplength=780)
        self.status.pack(fill="x", padx=12, pady=(0, 8))
        self._tool_changed()
        self._update_buttons()

    def apply_theme_extras(self, pal):
        self.canvas.configure(bg=pal["bg"], highlightbackground=pal["border"], highlightcolor=pal["border"])
        self._paint_swatch()
        self._draw()

    # ------------------------------------------------------------ small helpers
    def _say(self, text):
        self.status.configure(text=text)

    def _paint_swatch(self):
        try:
            self.swatch.configure(bg=self.color)
        except tk.TclError:
            pass

    def _tool_changed(self):
        tool = self.tool.get()
        self.canvas.configure(cursor="xterm" if tool == "text" else "crosshair")
        hints = {"arrow": "Drag from the tail to the tip.", "box": "Drag a box around it.",
                 "blur": "Drag over what you want to hide (names, numbers, faces).",
                 "text": "Click where the text goes, then type it.",
                 "ocr": "Drag a box around the text. It is read and copied to your clipboard."}
        if self.img is not None:
            self._say(hints.get(tool, ""))

    def pick_color(self):
        got = type(self).ask_color(color=self.color, parent=self, title="Colour of the marks")
        if got and got[1]:
            self.color = ce._color(str(got[1]).lower(), self.color)
            self._paint_swatch()

    def _line(self):
        return _int(self.v_line, 1, 40, 4)

    def _text_size(self):
        return _int(self.v_text, 8, 300, 32)

    def _update_buttons(self):
        have = self.img is not None
        state = "normal" if have and not self._busy else "disabled"
        for b in (self.btn_copy, self.btn_save, self.btn_desktop, self.btn_paint, self.btn_discard):
            b.configure(state=state)
        self.btn_undo.configure(state="normal" if self.items and not self._busy else "disabled")
        self.btn_clear.configure(state="normal" if self.items and not self._busy else "disabled")
        cap = "disabled" if self._busy or self._scroll is not None else "normal"
        for b in (self.btn_area, self.btn_screen, self.btn_scroll, self.btn_open, self.btn_paste):
            b.configure(state=cap)

    # ------------------------------------------------------------ getting a picture
    def set_picture(self, img, note=""):
        """Make `img` the picture to work on (a new capture, a file, a paste)."""
        self.img = img.convert("RGB")
        self.items = []
        self.saved = False
        self.last_path = None
        w = self.img.width
        self.v_line.set(str(max(3, round(w / 400))))
        self.v_text.set(str(max(18, min(120, round(w / 45)))))
        self._refit()
        self._update_buttons()
        self._say(note or f"{self.img.width} × {self.img.height} pixels. Pick a tool and draw on it, or save it.")

    def after_capture(self, img, note=""):
        self.host.show_window()
        self.host.select_tab("shot")
        self.set_picture(img, note)

    def open_dialog(self):
        path = type(self).ask_open(parent=self, title="Open a picture",
                                   filetypes=[("Pictures", "*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff"), ("All files", "*.*")])
        if path:
            self.open_file(path)

    def open_file(self, path):
        try:
            with Image.open(path) as im:
                im.load()
                pic = im.convert("RGB")
        except Exception:                                   # noqa: BLE001
            messagebox.showerror("Capture Tool", "That file could not be opened as a picture.", parent=self)
            return False
        self.set_picture(pic, f"{Path(path).name}: {pic.width} × {pic.height} pixels.")
        self.saved = True                                   # it is a file already
        self.host.select_tab("shot")
        return True

    def paste(self):
        from toolbox_app.tools.paint import _clip_get_image
        pic = _clip_get_image()
        if pic is None:
            self._say("There is no picture on the clipboard.")
            return
        self.set_picture(pic.convert("RGB"), "Pasted from the clipboard.")

    def _wait_then(self, fn):
        """The Toolbox window gets out of the way (and the delay set above runs) before `fn`."""
        delay = _int(self.v_delay, 0, 10, 0)
        self.host.hide_window()
        self.after(START_GRACE_MS + delay * 1000, fn)

    def capture_screen(self):
        self._save_cfg()
        if self._busy:
            return

        def shoot():
            try:
                img = ge.grab_screen()
            except Exception as exc:                        # noqa: BLE001
                log_error()
                self.host.show_window()
                messagebox.showerror("Capture Tool", f"The screen could not be read:\n\n{exc}", parent=self)
                return
            self.after_capture(img, f"Whole screen: {img.width} × {img.height} pixels.")
        self._wait_then(shoot)

    def capture_area(self):
        self._save_cfg()
        if self._busy:
            return
        self._wait_then(lambda: self.host.pick_region(self._area_picked, "Drag a box around what you want to capture     Esc = cancel"))

    def _area_picked(self, region, too_small, scale, error=None):
        if error or too_small or region is None:
            self.host.show_window()
            if error:
                messagebox.showerror("Capture Tool", f"The screen could not be read:\n\n{error}", parent=self)
            elif too_small:
                messagebox.showinfo("Capture Tool", f"That box is too small. Pick an area of at least {ge.MIN_REGION} × {ge.MIN_REGION} pixels.", parent=self)
            return
        bbox = ge.physical_bbox(region, scale)

        def shoot():                                        # the dimmed picker is gone by now
            try:
                img = self.host.grab(bbox)
            except Exception as exc:                        # noqa: BLE001
                log_error()
                self.host.show_window()
                messagebox.showerror("Capture Tool", f"The screen could not be read:\n\n{exc}", parent=self)
                return
            self.after_capture(img, f"{img.width} × {img.height} pixels.")
        self.after(180, shoot)

    # ------------------------------------------------------------ scrolling capture
    def capture_scrolling(self):
        self._save_cfg()
        if self._busy or self._scroll is not None:
            return
        self._wait_then(lambda: self.host.pick_region(
            self._scroll_picked, "Drag a box over the part that scrolls (the page or list). It is scrolled for you.     Esc = cancel"))

    def _scroll_picked(self, region, too_small, scale, error=None):
        if error or too_small or region is None:
            self.host.show_window()
            if error:
                messagebox.showerror("Capture Tool", f"The screen could not be read:\n\n{error}", parent=self)
            elif too_small:
                messagebox.showinfo("Capture Tool", f"That box is too small. Pick an area of at least {ge.MIN_REGION} × {ge.MIN_REGION} pixels.", parent=self)
            return
        bbox = ge.physical_bbox(region, scale)
        stop = threading.Event()
        esc, stop_listener = self.host.esc_listener()
        overlay = None
        try:
            overlay = self.host.overlay(region, stop.set)
            overlay.set_text("Scrolling...", recording=True)
        except Exception:                                   # noqa: BLE001 - the capture works without the frame
            overlay = None
        grab = lambda: self.host.grab(bbox)                 # noqa: E731
        scroller = self.host.make_scroller(region)
        job = ce.ScrollCapture(grab, scroller, delay=0.4)
        self._scroll = {"job": job, "stop": stop, "esc": esc, "overlay": overlay, "stop_listener": stop_listener}
        self._update_buttons()
        self._say("Scrolling and capturing... press Esc to stop.")

        def work():
            time.sleep(0.2)
            return job.run(cancelled=lambda: stop.is_set() or esc.is_set())

        def done(pic, err):
            self._scroll_done(pic, err)
        self.host.background(work, done)
        self.after(200, self._scroll_tick)

    def _scroll_tick(self):
        s = self._scroll
        if s is None or not self.host.alive:
            return
        if s["overlay"] is not None:
            s["overlay"].set_text(f"Scrolling... {len(s['job'].frames)} pictures", recording=True)
        self.after(250, self._scroll_tick)

    def _scroll_done(self, pic, err):
        s, self._scroll = self._scroll, None
        if s is not None:
            s["stop_listener"]()
            if s["overlay"] is not None:
                s["overlay"].destroy()
        self.host.show_window()
        self._update_buttons()
        if err is not None or pic is None:
            log_error()
            self._say("")
            messagebox.showerror("Capture Tool", f"The scrolling capture failed:\n\n{err}", parent=self)
            return
        n = len(s["job"].frames) if s else 0
        note = s["job"].note if s else ""
        self.host.select_tab("shot")
        self.set_picture(pic, f"{pic.width} × {pic.height} pixels from {n} pictures. {note}".strip())

    # ------------------------------------------------------------ showing it
    def _view(self):
        return max(50, self.canvas.winfo_width() - 2), max(50, self.canvas.winfo_height() - 2)

    def _refit(self):
        if self.img is None:
            self._draw()
            return
        cw, ch = self._view()
        iw, ih = self.img.size
        if ih / float(iw) > TALL_RATIO:
            z = min(1.0, cw / float(iw))
        else:
            z = min(1.0, cw / float(iw), ch / float(ih))
        self.zoom = max(0.02, z)
        self._draw()

    def _marked(self):
        return ce.render(self.img, self.items) if self.items else self.img

    def _draw(self):
        c = self.canvas
        c.delete("all")
        self._photo = None
        if self.img is None:
            self.vsb.pack_forget()
            c.configure(scrollregion=(0, 0, 1, 1))
            c.create_text(max(60, c.winfo_width() // 2), max(30, c.winfo_height() // 2),
                          text="Nothing captured yet.\nClick “Capture area”, then drag a box on your screen.",
                          justify="center", fill="#888888", font=("Segoe UI", 11))
            return
        cw, ch = self._view()
        iw, ih = self.img.size
        w, h = max(1, round(iw * self.zoom)), max(1, round(ih * self.zoom))
        shown = self._marked()
        shown = shown.resize((w, h), Image.LANCZOS) if (w, h) != shown.size else shown
        self._photo = ImageTk.PhotoImage(shown)
        tall = h > ch
        ox = max(0, (cw - w) // 2)
        oy = 0 if tall else max(0, (ch - h) // 2)
        self.origin = (ox, oy)
        c.create_image(ox, oy, image=self._photo, anchor="nw", tags="pic")
        c.configure(scrollregion=(0, 0, max(cw, w), max(ch, h + oy)))
        if tall:
            if not self.vsb.winfo_ismapped():
                self.vsb.pack(side="right", fill="y")
        else:
            self.vsb.pack_forget()
            c.yview_moveto(0)

    def _wheel(self, event, step=None):
        if self.img is None or not self.vsb.winfo_ismapped():
            return
        if step is None:
            step = 1 if event.delta > 0 else -1
        self.canvas.yview_scroll(-step * 3, "units")

    def _to_image(self, event):
        c = self.canvas
        x = (c.canvasx(event.x) - self.origin[0]) / self.zoom
        y = (c.canvasy(event.y) - self.origin[1]) / self.zoom
        return (max(0.0, min(self.img.width - 1.0, x)), max(0.0, min(self.img.height - 1.0, y)))

    def _to_canvas(self, p):
        return p[0] * self.zoom + self.origin[0], p[1] * self.zoom + self.origin[1]

    # ------------------------------------------------------------ drawing marks with the mouse
    def _press(self, event):
        if self.img is None or self._busy:
            return
        tool = self.tool.get()
        p = self._to_image(event)
        if tool == "text":
            self._add_text(p)
            return
        self._drag = {"tool": tool, "a": p, "b": p}

    def _motion(self, event):
        d = self._drag
        if d is None:
            return
        d["b"] = self._to_image(event)
        c = self.canvas
        c.delete("live")
        (x1, y1), (x2, y2) = self._to_canvas(d["a"]), self._to_canvas(d["b"])
        if d["tool"] == "arrow":
            c.create_line(x1, y1, x2, y2, fill=self.color, width=max(2, self._line() * self.zoom), arrow="last", tags="live")
        else:
            dash = (4, 3) if d["tool"] in ("blur", "ocr") else ()
            c.create_rectangle(x1, y1, x2, y2, outline=self.color if d["tool"] == "box" else "#ffffff",
                               width=max(2, self._line() * self.zoom) if d["tool"] == "box" else 2, dash=dash, tags="live")

    def _release(self, event):
        d, self._drag = self._drag, None
        self.canvas.delete("live")
        if d is None or self.img is None:
            return
        d["b"] = self._to_image(event)
        self.finish_drag(d["tool"], d["a"], d["b"])

    def finish_drag(self, tool, a, b):
        """A drag from image point a to b with `tool`: adds the mark (or reads the text)."""
        if tool == "ocr":
            self.copy_text((a[0], a[1], b[0], b[1]))
            return
        item = {"kind": tool, "p1": a, "p2": b, "color": self.color, "width": self._line()}
        if tool == "blur":
            item["strength"] = ce.BLUR_LEVELS.get(self.v_blur.get(), 12) * max(1, round(self.img.width / 1200))
        self.add_item(item)

    def _add_text(self, p):
        text = type(self).ask_text(self, "Text", "What should it say?")
        if text:
            self.add_item({"kind": "text", "p": p, "text": text, "color": self.color, "size": self._text_size()})

    def add_item(self, item):
        item = ce.normalize_item(item, self.img.size)
        if item is None:
            return False
        self.items.append(item)
        self.saved = False
        self._draw()
        self._update_buttons()
        return True

    def undo(self):
        if self.items:
            self.items.pop()
            self._draw()
            self._update_buttons()

    def clear_marks(self):
        if self.items:
            self.items = []
            self._draw()
            self._update_buttons()

    # ------------------------------------------------------------ text from an area
    def copy_text(self, box):
        """Read the text inside box = (x1, y1, x2, y2) of the picture (without the marks) and copy it."""
        if self.img is None:
            return
        pic = self.img.copy()
        self._busy = True
        self._update_buttons()
        self._say("Reading the text...")

        def work():
            return ce.text_from_area(pic, box)

        def done(text, err):
            self._busy = False
            self._update_buttons()
            if err is not None:
                self._say(str(err) if isinstance(err, ce.CaptureError) else "The text could not be read.")
                return
            if not text:
                self._say("No text was found in that area.")
                return
            self.clipboard_clear()
            self.clipboard_append(text)
            self.last_text = text
            self._say(f"Copied {len(text)} characters to the clipboard: " + (text if len(text) < 90 else text[:87] + "..."))
        self.host.background(work, done)

    # ------------------------------------------------------------ copy and save
    def copy_picture(self):
        if self.img is None:
            return
        from toolbox_app.tools.paint import _clip_set_image
        if _clip_set_image(self._marked().convert("RGBA"), int(self.winfo_id())) is None:
            self._say("Copying a picture only works on Windows. Use Save as... instead.")
            return
        self._say("The picture is on the clipboard.")

    def _default_name(self):
        return ce.default_name("scroll" if self.img is not None and self.img.height / float(self.img.width) > TALL_RATIO else "shot")

    def save_as(self):
        if self.img is None:
            return
        path = type(self).ask_save(parent=self, title="Save the picture", defaultextension=".png",
                                   filetypes=[("PNG picture", "*.png"), ("JPEG picture", "*.jpg *.jpeg")],
                                   initialdir=str(ge.desktop_folder()), initialfile=self._default_name() + ".png")
        if path:
            self.save_to(path)

    def save_to_desktop(self):
        if self.img is not None:
            self.save_to(str(unique_path(ge.desktop_folder(), self._default_name(), ".png")))

    def save_to(self, path):
        """Save the marked picture. A size limit may turn a PNG into a JPEG (the file name follows)."""
        if self.img is None:
            return False
        self._save_cfg()
        picture = self._marked()
        limit = ce.limit_from_label(self.v_limit.get())
        path = str(path)
        ext = Path(path).suffix.lower()
        try:
            if limit:
                data, real = ce.fit_picture(picture, limit)
                if real != ext and not (real == ".jpg" and ext == ".jpeg"):
                    path = str(Path(path).with_suffix(real))
                Path(path).write_bytes(data)
            elif ext in (".jpg", ".jpeg"):
                Path(path).write_bytes(ce.encode_jpeg(picture, 92))
            else:
                if ext != ".png":
                    path = str(Path(path).with_suffix(".png"))
                Path(path).write_bytes(ce.encode_png(picture))
        except ce.CaptureError as e:
            messagebox.showwarning("Capture Tool", str(e), parent=self)
            return False
        except OSError as e:
            messagebox.showerror("Capture Tool", f"The picture could not be saved:\n\n{e}", parent=self)
            return False
        self.saved = True
        self.last_path = Path(path)
        size = ge.human_size(self.last_path.stat().st_size)
        self._say(f"Saved: {self.last_path.name}  ({size})\nin {self.last_path.parent}")
        return True

    def send_to_paint(self):
        if self.img is None:
            return
        from toolbox_app import core
        folder = Path(tempfile.mkdtemp(prefix="tbx_shot_"))
        path = folder / (self._default_name() + ".png")
        path.write_bytes(ce.encode_png(self._marked()))
        if not core.send_to_paint(str(path)):
            self._say("Paint could not be opened with the picture.")

    def discard(self):
        if self.img is not None and not self.saved and not messagebox.askyesno(
                "Capture Tool", "Throw this picture away without saving it?", parent=self):
            return
        self.img, self.items, self.saved = None, [], True
        self._draw()
        self._update_buttons()
        self._say("")

    def _save_cfg(self):
        self.cfg.update({"delay": _int(self.v_delay, 0, 10, 0), "color": self.color, "limit": self.v_limit.get(),
                         "blur": self.v_blur.get()})
        self.host.save_cfg()

    # ------------------------------------------------------------ what the host asks
    def is_working(self):
        return self._busy or self._scroll is not None

    def needs_saving(self):
        return self.img is not None and not self.saved

    def save_for_close(self):
        if not self.needs_saving():
            return True
        return self.save_to(str(unique_path(ge.desktop_folder(), self._default_name(), ".png")))

    def confirm_close(self):
        if not self.needs_saving():
            return True
        return messagebox.askyesno("Capture Tool", "Your screenshot has not been saved yet. Leave without saving it?", parent=self)

    def stop_work(self):
        s = self._scroll
        if s is not None:
            s["stop"].set()


# =============================================================================================== the Video tab
class VideoPanel(tk.Frame):
    """Record an area of the screen as an MP4 - with the computer's sound and / or the microphone - pause it, trim the
    result and save it as an MP4 or a GIF (optionally small enough for Discord)."""

    ask_save = staticmethod(filedialog.asksaveasfilename)
    grab_fn = None                                    # tests hand in a fake screen
    audio_problem = staticmethod(ae.library_problem)
    make_backend = staticmethod(lambda: ae.PawBackend())

    def __init__(self, parent, host):
        super().__init__(parent)
        self.host = host
        self.cfg = host.cfg
        self.region = None
        self.scale = (1.0, 1.0)
        self.phase = "idle"                           # idle / picking / countdown / recording / finishing
        self.recorder = self.audio = self.overlay = None
        self._esc = threading.Event()
        self._f9 = threading.Event()
        self._stop_keys = lambda: None
        self._t_start = 0.0
        self.workdir = None
        self.raw_path = None                          # the finished recording (a temp file)
        self.info = None
        self.saved = True
        self.start = self.end = self.pos = 0.0
        self._photo = None
        self._pv_after, self._pv_busy, self._pv_want = None, False, None
        self._busy = False
        self.last_path = None
        self.v_fps = tk.StringVar(value=str(self.cfg["fps"] if self.cfg["fps"] in FPS_CHOICES else 30))
        self.v_cursor = tk.BooleanVar(value=bool(self.cfg["cursor"]))
        self.v_system = tk.BooleanVar(value=bool(self.cfg["system"]))
        self.v_mic = tk.BooleanVar(value=bool(self.cfg["mic"]))
        self.v_count = tk.StringVar(value=str(self.cfg["countdown"]))
        self.v_limit = tk.StringVar(value=self.cfg["limit"] if self.cfg["limit"] in dict(ce.DISCORD_TARGETS) else "No limit")
        self.v_start = tk.StringVar()
        self.v_end = tk.StringVar()
        self._build()

    # ------------------------------------------------------------ building the screen
    def _build(self):
        card = _card(self)
        card.pack(fill="x", padx=10, pady=(10, 0))
        inner = tk.Frame(card)
        inner.pack(fill="x", padx=12, pady=10)
        tk.Label(inner, text="1.  Record", font=("Segoe UI", 11, "bold"), anchor="w").grid(row=0, column=0, columnspan=6, sticky="w")
        self.area_btn = tk.Button(inner, text="Select area...", command=self.select_area)
        self.area_btn.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.area_label = tk.Label(inner, text="Nothing selected yet - click the button, then drag a box on your screen.",
                                   fg="#666666", anchor="w")
        self.area_label.grid(row=1, column=1, columnspan=5, sticky="w", padx=(10, 0), pady=(8, 0))
        tk.Label(inner, text="Frames per second").grid(row=2, column=0, sticky="w", pady=(10, 0))
        self.cb_fps = ttk.Combobox(inner, textvariable=self.v_fps, values=[str(f) for f in FPS_CHOICES], state="readonly", width=6)
        self.cb_fps.grid(row=2, column=1, sticky="w", padx=(10, 0), pady=(10, 0))
        tk.Label(inner, text="Start delay").grid(row=2, column=2, sticky="w", padx=(26, 0), pady=(10, 0))
        row = tk.Frame(inner)
        row.grid(row=2, column=3, sticky="w", padx=(10, 0), pady=(10, 0))
        self.sp_count = tk.Spinbox(row, from_=0, to=COUNTDOWN_MAX, width=4, textvariable=self.v_count)
        self.sp_count.pack(side="left")
        tk.Label(row, text="seconds").pack(side="left", padx=(6, 0))
        self.chk_cursor = tk.Checkbutton(inner, text="Show the mouse pointer", variable=self.v_cursor, anchor="w")
        self.chk_cursor.grid(row=2, column=4, columnspan=2, sticky="w", padx=(26, 0), pady=(10, 0))
        self.chk_system = tk.Checkbutton(inner, text="Record the computer's sound", variable=self.v_system, anchor="w")
        self.chk_system.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.chk_mic = tk.Checkbutton(inner, text="Record my microphone", variable=self.v_mic, anchor="w")
        self.chk_mic.grid(row=3, column=3, columnspan=3, sticky="w", pady=(8, 0))
        self.sound_note = tk.Label(inner, text="", fg="#666666", anchor="w", justify="left", wraplength=640)
        self.sound_note.grid(row=4, column=0, columnspan=6, sticky="w", pady=(4, 0))
        bottom = tk.Frame(inner)
        bottom.grid(row=5, column=0, columnspan=6, sticky="we", pady=(12, 0))
        self.rec_btn = tk.Button(bottom, text="●  Start recording", command=self.start_recording, padx=12, pady=3)
        self.rec_btn.pack(side="left")
        self.rec_note = tk.Label(bottom, text="Esc stops the recording, F9 pauses and resumes it.", fg="#666666", anchor="w")
        self.rec_note.pack(side="left", padx=12)

        ed = self.edit_card = _card(self)
        ed.pack(fill="both", expand=True, padx=10, pady=(10, 8))
        tk.Label(ed, text="2.  Trim and save", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x", padx=12, pady=(10, 0))
        self.placeholder = tk.Label(ed, text="Your recording shows up here when it is done, so you can cut off the start and "
                                             "the end and save it.", fg="#666666", anchor="w", justify="left", wraplength=700)
        self.placeholder.pack(fill="x", padx=12, pady=(6, 12))
        self.editor = tk.Frame(ed)
        self._build_editor()
        self.status = tk.Label(self, text="", anchor="w", justify="left", wraplength=780)
        self.status.pack(fill="x", padx=12, pady=(0, 8))
        self._sound_availability()

    def _build_editor(self):
        e = self.editor
        self.canvas = tk.Canvas(e, width=dpi.px(480), height=dpi.px(270), highlightthickness=1, bd=0)
        self.canvas.pack(padx=12, pady=(6, 0))
        self.bar = RangeBar(e, self._bar_moved)
        self.bar.pack(fill="x", padx=12, pady=(6, 0))
        times = tk.Frame(e)
        times.pack(fill="x", padx=12, pady=(4, 0))
        tk.Label(times, text="Start").pack(side="left")
        self.ent_start = tk.Entry(times, textvariable=self.v_start, width=9)
        self.ent_start.pack(side="left", padx=(4, 12))
        tk.Label(times, text="End").pack(side="left")
        self.ent_end = tk.Entry(times, textvariable=self.v_end, width=9)
        self.ent_end.pack(side="left", padx=(4, 12))
        for ent, which in ((self.ent_start, "start"), (self.ent_end, "end")):
            ent.bind("<Return>", lambda ev, w=which: self.typed(w))
            ent.bind("<FocusOut>", lambda ev, w=which: self.typed(w))
        self.length_label = tk.Label(times, text="", fg="#666666")
        self.length_label.pack(side="left")
        save = tk.Frame(e)
        save.pack(fill="x", padx=12, pady=(8, 10))
        self.save_btn = tk.Button(save, text="Save MP4...", font=("Segoe UI", 10, "bold"), padx=10, command=self.save_mp4)
        self.save_btn.pack(side="left")
        self.gif_btn = tk.Button(save, text="Save as GIF...", command=self.save_gif)
        self.gif_btn.pack(side="left", padx=6)
        self.desk_btn = tk.Button(save, text="Save to desktop", command=self.save_to_desktop)
        self.desk_btn.pack(side="left")
        tk.Label(save, text="Keep it under").pack(side="left", padx=(14, 4))
        self.cb_limit = ttk.Combobox(save, textvariable=self.v_limit, values=[n for n, _ in ce.DISCORD_TARGETS],
                                     state="readonly", width=28)
        self.cb_limit.pack(side="left")
        self.discard_btn = tk.Button(save, text="Discard", command=self.discard)
        self.discard_btn.pack(side="left", padx=(14, 0))
        self.show_btn = tk.Button(save, text="Show in folder", command=self.show_in_folder)
        self.show_btn.pack(side="left", padx=6)
        self.show_btn.pack_forget()

    def apply_theme_extras(self, pal):
        self.canvas.configure(bg=pal["bg"], highlightbackground=pal["border"], highlightcolor=pal["border"])
        c = self.bar.colors
        c["bg"], c["track"], c["dim"] = pal["bg"], pal["border"], pal.get("card", pal["bg"])
        c["keep"] = pal.get("accent", c["keep"])
        c["handle"] = pal.get("fg", c["handle"])
        self.bar.redraw()
        self._draw_preview()

    def _sound_availability(self):
        problem = type(self).audio_problem()
        if problem:
            self.v_system.set(False)
            self.v_mic.set(False)
            self.chk_system.configure(state="disabled")
            self.chk_mic.configure(state="disabled")
            self.sound_note.configure(text="Recording sound only works on Windows.")
        else:
            self.sound_note.configure(text="")
            self.chk_system.configure(state="normal")
            self.chk_mic.configure(state="normal")

    def _say(self, text):
        self.status.configure(text=text)

    # ------------------------------------------------------------ choosing the area
    def select_area(self):
        if self.phase != "idle" or self._busy:
            return
        self.phase = "picking"
        self._set_busy(True)
        self.host.hide_window()
        self.after(START_GRACE_MS, lambda: self.host.pick_region(self._picked, "Drag a box around what you want to record     Esc = cancel"))

    def _picked(self, region, too_small, scale, error=None):
        self.phase = "idle"
        self._set_busy(False)
        if error or too_small or region is None:
            self.host.show_window()
            if error:
                messagebox.showerror("Capture Tool", f"The screen could not be read:\n\n{error}", parent=self)
            elif too_small:
                messagebox.showinfo("Capture Tool", f"That box is too small. Pick an area of at least {ge.MIN_REGION} × {ge.MIN_REGION} pixels.", parent=self)
            return
        self.region, self.scale = region, scale
        pw, ph = ge.physical_size(region, scale)
        self.area_label.configure(text=f"Area: {pw} × {ph} pixels   (top-left corner at {region[0]}, {region[1]})")
        self.host.show_window()

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for w in (self.area_btn, self.rec_btn, self.sp_count, self.chk_cursor):
            w.configure(state=state)
        self.cb_fps.configure(state="disabled" if busy else "readonly")
        if not busy:
            self._sound_availability_state()

    def _sound_availability_state(self):
        if type(self).audio_problem():
            self.chk_system.configure(state="disabled")
            self.chk_mic.configure(state="disabled")
        else:
            self.chk_system.configure(state="normal")
            self.chk_mic.configure(state="normal")

    # ------------------------------------------------------------ recording
    def _settings(self):
        return (_int(self.v_fps, 1, 60, 30), _int(self.v_count, 0, COUNTDOWN_MAX, 3), bool(self.v_cursor.get()),
                bool(self.v_system.get()), bool(self.v_mic.get()))

    def _save_cfg(self):
        fps, count, cursor, system_on, mic_on = self._settings()
        self.cfg.update({"fps": fps, "countdown": count, "cursor": cursor, "system": system_on, "mic": mic_on,
                         "limit": self.v_limit.get()})
        self.host.save_cfg()

    def start_recording(self):
        if self.phase != "idle" or self._busy:
            return
        if not ge.valid_region(self.region):
            messagebox.showinfo("Capture Tool", "Choose the area to record first: click \"Select area...\" and drag a box on your screen.",
                                parent=self)
            return
        if self.raw_path is not None and not self.saved and not messagebox.askyesno(
                "Capture Tool", "Your current recording has not been saved. Replace it with a new one?", parent=self):
            return
        fps, count, cursor, want_system, want_mic = self._settings()
        self._save_cfg()
        audio = None
        if want_system or want_mic:
            try:
                audio = ce.AudioRecorder(type(self).make_backend(), system=want_system, mic=want_mic)
                audio.start()
            except Exception as e:                                  # noqa: BLE001
                if audio is not None:
                    audio.cleanup()
                messagebox.showwarning("Capture Tool", str(e) if isinstance(e, ae.AudioError) else f"The sound could not be started: {e}", parent=self)
                return
        self.discard_recording(ask=False)
        self.audio = audio
        self.workdir = tempfile.mkdtemp(prefix="tbx_rec_")
        self.raw_path = None
        bbox = ge.physical_bbox(self.region, self.scale)
        out = os.path.join(self.workdir, "recording.mp4")
        self.recorder = ce.VideoRecorder(bbox, out, fps=fps, cursor=cursor, grab=type(self).grab_fn,
                                         pointer_scale=self.scale)
        self.phase = "countdown"
        self._set_busy(True)
        self._esc.clear()
        self._f9.clear()
        self.host.hide_window()
        try:
            self.overlay = self.host.overlay(self.region, self.stop_recording, self.toggle_pause)
            self.overlay.hint.configure(text="or press Esc  •  F9 pauses")
        except Exception:                                           # noqa: BLE001 - recording works without the frame
            self.overlay = None
        self._stop_keys = self.host.key_listener(self._esc, self._f9)
        self._t_start = time.perf_counter() + count
        if audio is not None:
            audio.pause()                                           # the countdown is not recorded
        self._tick()

    def toggle_pause(self):
        r = self.recorder
        if r is None or self.phase != "recording":
            return
        if r.paused:
            r.resume()
            if self.audio is not None:
                self.audio.resume()
        else:
            r.pause()
            if self.audio is not None:
                self.audio.pause()
        if self.overlay is not None:
            self.overlay.set_paused(r.paused)

    def stop_recording(self):
        """The Stop button / Esc: cancels during the countdown, keeps what was recorded so far while recording."""
        self._esc.set()

    def _tick(self):
        if not self.host.alive or self.phase not in ("countdown", "recording"):
            return
        esc = self._esc.is_set()
        if self._f9.is_set():
            self._f9.clear()
            self.toggle_pause()
        r = self.recorder
        if self.phase == "countdown":
            if esc:
                self._abort_recording()
                return
            left = self._t_start - time.perf_counter()
            if left > 0:
                if self.overlay is not None:
                    self.overlay.set_text(f"Starting in {int(left) + 1}...")
                self.after(100, self._tick)
                return
            self.phase = "recording"
            r.start()
            r.started.wait(2)
            if self.audio is not None:
                self.audio.resume()
        if r.error or not r.is_alive():
            self._finish_recording()
            return
        if esc:
            self._finish_recording()
            return
        if self.overlay is not None:
            t = r.elapsed()
            self.overlay.set_text(("Paused  " if r.paused else "●  ") + te.format_time(t, 0), recording=not r.paused)
        self.after(150, self._tick)

    def _teardown(self):
        self._stop_keys()
        self._stop_keys = lambda: None
        if self.overlay is not None:
            self.overlay.destroy()
            self.overlay = None

    def _abort_recording(self):
        self._teardown()
        if self.audio is not None:
            self.audio.stop(0)
            self.audio.cleanup()
            self.audio = None
        shutil.rmtree(self.workdir or "", ignore_errors=True)
        self.workdir = self.recorder = None
        self.phase = "idle"
        self._esc.clear()
        self._set_busy(False)
        self.host.show_window()
        self._say("Recording cancelled.")

    def _finish_recording(self):
        """Stop the recorder, add the sound, then show the result (all off the screen thread: ffmpeg needs a moment)."""
        self._teardown()
        rec, audio, workdir = self.recorder, self.audio, self.workdir
        self.phase = "finishing"
        self._esc.clear()
        self.host.show_window()
        self._say("Finishing the video...")
        rec.stop()

        def work():
            rec.join(60)
            if rec.error and not os.path.isfile(rec.out_path):
                raise ce.CaptureError(rec.error)
            seconds = rec.seconds
            wav = audio.stop(seconds) if audio is not None else None
            final = rec.out_path
            if wav:
                final = os.path.join(workdir, "with_sound.mp4")
                ce.mux(rec.out_path, wav, final)
            if seconds <= 0 or not os.path.isfile(final):
                raise ce.CaptureError("Nothing was recorded.")
            return final, te.probe(final), rec.error

        def done(result, err):
            if audio is not None:
                audio.cleanup()
            self.audio = self.recorder = None
            self.phase = "idle"
            self._set_busy(False)
            if err is not None:
                shutil.rmtree(workdir or "", ignore_errors=True)
                self.workdir = None
                self._say("")
                messagebox.showerror("Capture Tool", str(err) if isinstance(err, (ce.CaptureError, te.TrimError)) else f"The recording failed:\n\n{err}", parent=self)
                return
            final, info, warn = result
            self.host.select_tab("video")
            self.load_recording(final, info)
            if warn:
                self._say(f"The recording stopped early: {warn}")
        self.host.background(work, done)

    # ------------------------------------------------------------ the finished recording
    def load_recording(self, path, info=None):
        """Put a video file into the trim-and-save part."""
        try:
            info = info or te.probe(path)
        except te.TrimError as e:
            messagebox.showerror("Capture Tool", str(e), parent=self)
            return False
        self.raw_path, self.info = str(path), info
        self.start, self.end, self.pos = 0.0, info.duration, 0.0
        self.saved = False
        self.last_path = None
        self.placeholder.pack_forget()
        self.editor.pack(fill="both", expand=True)
        self.show_btn.pack_forget()
        self.bar.set(duration=info.duration, start=0, end=info.duration, pos=0)
        self._sync_times()
        self._say(f"{info.width} × {info.height}, {te.format_time(info.duration, 1)}" + ("  •  with sound" if info.has_audio else ""))
        self.request_preview(0.0, now=True)
        return True

    def open_file(self, path):
        """A video file sent to the tool (or opened from Explorer): it can be trimmed and saved here."""
        if self.phase != "idle":
            return False
        if not Path(path).suffix.lower() in te.VIDEO_EXTS:
            return False
        if self.workdir is None:
            self.workdir = tempfile.mkdtemp(prefix="tbx_rec_")
        return self.load_recording(path)

    def _bar_moved(self, which, t):
        if self.info is None or self._busy:
            return
        d = self.info.duration
        if which == "start":
            self.start = min(max(0.0, t), max(0.0, self.end - te.MIN_CLIP))
            self.pos = self.start
        elif which == "end":
            self.end = max(min(d, t), min(d, self.start + te.MIN_CLIP))
            self.pos = self.end
        else:
            self.pos = min(max(0.0, t), d)
        self._sync_times()
        self.request_preview(self.pos)

    def typed(self, which):
        if self.info is None or self._busy:
            return
        sec = te.parse_time((self.v_start if which == "start" else self.v_end).get())
        if sec is not None:
            if which == "start":
                self.start = min(max(0.0, sec), max(0.0, self.end - te.MIN_CLIP))
                self.pos = self.start
            else:
                self.end = max(min(self.info.duration, sec), min(self.info.duration, self.start + te.MIN_CLIP))
                self.pos = self.end
            self.request_preview(self.pos, now=True)
        self._sync_times()

    def _sync_times(self):
        if self.info is None:
            return
        self.v_start.set(te.format_time(self.start, 2))
        self.v_end.set(te.format_time(self.end, 2))
        self.length_label.configure(text=f"Keeps {te.format_time(self.end - self.start, 2)} of {te.format_time(self.info.duration, 2)}")
        self.bar.set(start=self.start, end=self.end, pos=self.pos)

    def is_trimmed(self):
        return self.info is not None and (self.start > 0.01 or self.end < self.info.duration - 0.01)

    # -- the preview picture
    def request_preview(self, t, now=False):
        self._pv_want = t
        if self._pv_after is not None:
            try:
                self.after_cancel(self._pv_after)
            except tk.TclError:
                pass
        self._pv_after = self.after(0 if now else PREVIEW_DELAY_MS, self._start_preview)

    def _start_preview(self):
        self._pv_after = None
        if self._pv_busy or self._pv_want is None or self.info is None or not self.host.alive:
            return
        t, self._pv_want, info = self._pv_want, None, self.info
        self._pv_busy = True
        self.host.background(lambda: te.frame_at(info, t, MAX_PREVIEW_W), lambda img, err: self._preview_done(info, img))

    def _preview_done(self, info, img):
        self._pv_busy = False
        if info is self.info and img is not None:
            self.preview_image = img
            self._draw_preview()
        if self._pv_want is not None:
            self._pv_after = self.after(0, self._start_preview)

    def _draw_preview(self):
        c = self.canvas
        c.delete("all")
        self._photo = None
        img = getattr(self, "preview_image", None)
        if img is None or self.info is None:
            return
        cw, ch = max(50, c.winfo_width() - 2), max(50, c.winfo_height() - 2)
        scale = min(cw / float(img.width), ch / float(img.height), 1.0)
        shown = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS) if scale < 1.0 else img
        self._photo = ImageTk.PhotoImage(shown)
        c.create_image(cw // 2, ch // 2, image=self._photo)

    # -- saving
    def _default_name(self):
        return ce.default_name("video")

    def save_to_desktop(self):
        self._save("mp4", str(unique_path(ge.desktop_folder(), self._default_name(), ".mp4")))

    def save_mp4(self):
        if self.info is None:
            return
        path = type(self).ask_save(parent=self, title="Save the video", defaultextension=".mp4", filetypes=[("MP4 video", "*.mp4")],
                                   initialdir=str(ge.desktop_folder()), initialfile=self._default_name() + ".mp4")
        if path:
            self._save("mp4", path)

    def save_gif(self):
        if self.info is None:
            return
        path = type(self).ask_save(parent=self, title="Save as GIF", defaultextension=".gif", filetypes=[("GIF", "*.gif")],
                                   initialdir=str(ge.desktop_folder()), initialfile=self._default_name() + ".gif")
        if path:
            self._save("gif", path)

    def _save(self, fmt, dst):
        """Save the kept piece as an MP4 or a GIF at dst (made to fit under the chosen size when one is picked)."""
        if self.info is None or self._busy:
            return
        self._save_cfg()
        info, a, b = self.info, self.start, self.end
        limit = ce.limit_from_label(self.v_limit.get())
        trimmed = self.is_trimmed()
        mute = False
        dst = str(Path(dst).with_suffix("." + fmt))
        self._busy = True
        self._set_editor_state(False)
        self._say("Saving...")
        stop = self.host.cancel

        def work():
            work_dir = Path(tempfile.mkdtemp(prefix="tbx_save_"))
            try:
                if fmt == "mp4" and not trimmed:
                    piece = Path(info.path)
                else:
                    piece = work_dir / ("piece." + fmt)
                    te.trim(info, a, b, piece, fmt=fmt, mode="exact", quality=1, mute=mute, stop=stop)
                note = ""
                if limit:
                    note = ce.fit_file(piece, dst, limit, cancel=stop)
                else:
                    Path(dst).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(piece, dst)
                return dst, note
            finally:
                shutil.rmtree(work_dir, ignore_errors=True)

        def done(result, err):
            self._busy = False
            self._set_editor_state(True)
            if err is not None:
                self._say("")
                if "Cancel" in err.__class__.__name__:
                    return
                messagebox.showerror("Capture Tool", str(err) if isinstance(err, (ce.CaptureError, te.TrimError)) else f"The file could not be saved:\n\n{err}", parent=self)
                return
            path, note = result
            self.saved = True
            self.last_path = Path(path)
            size = ge.human_size(self.last_path.stat().st_size)
            self._say(f"Saved: {self.last_path.name}  ({size})\nin {self.last_path.parent}" + (f"\nMade smaller to fit: {note}" if note else ""))
            self.show_btn.pack(side="left", padx=6)
        self.host.background(work, done)

    def _set_editor_state(self, on):
        state = "normal" if on else "disabled"
        for b in (self.save_btn, self.gif_btn, self.desk_btn, self.discard_btn):
            b.configure(state=state)
        self.cb_limit.configure(state="readonly" if on else "disabled")

    def show_in_folder(self):
        if self.last_path is not None:
            open_folder(str(self.last_path.parent))

    def discard(self):
        self.discard_recording(ask=True)

    def discard_recording(self, ask=True):
        if self.raw_path is None:
            return True
        if ask and not self.saved and not messagebox.askyesno(
                "Capture Tool", "Throw this recording away without saving it?", parent=self):
            return False
        self.raw_path, self.info = None, None
        if self.workdir:
            shutil.rmtree(self.workdir, ignore_errors=True)
            self.workdir = None
        self.saved = True
        self.preview_image = None
        self.editor.pack_forget()
        self.placeholder.pack(fill="x", padx=12, pady=(6, 12))
        self._say("")
        return True

    # ------------------------------------------------------------ what the host asks
    def is_working(self):
        return self.phase != "idle" or self._busy

    def needs_saving(self):
        return self.raw_path is not None and not self.saved

    def save_for_close(self):
        if not self.needs_saving():
            return True
        try:
            dst = str(unique_path(ge.desktop_folder(), self._default_name(), ".mp4"))
            if self.is_trimmed():
                te.trim(self.info, self.start, self.end, dst, fmt="mp4", mode="exact", quality=1)
            else:
                shutil.copyfile(self.raw_path, dst)
        except Exception:                                           # noqa: BLE001
            log_error()
            return False
        self.saved = True
        return True

    def confirm_close(self):
        if not self.needs_saving():
            return True
        return messagebox.askyesno("Capture Tool", "Your recording has not been saved yet. Leave without saving it?", parent=self)

    def stop_work(self):
        self._esc.set()

    def cleanup(self):
        """The tool is closing: stop anything running and remove the temporary files."""
        self._teardown()
        r = self.recorder
        if r is not None:
            r.stop()
        if self.audio is not None:
            try:
                self.audio.stop(0)
            finally:
                self.audio.cleanup()
        if self.workdir:
            shutil.rmtree(self.workdir, ignore_errors=True)


# =============================================================================================== the tool
class CaptureTool(BaseTool):
    TITLE = "Capture Tool"
    TABS = [("shot", "Screenshot"), ("video", "Video"), ("gif", "GIF"), ("trim", "Video tools")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.cfg = _clean(load_config().get(CONFIG_KEY), DEFAULTS)
        self.scroller.pack_forget()                       # every tab scrolls (or fits) by itself
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self.shot = ShotPanel(self.nb, self)
        self.video = VideoPanel(self.nb, self)
        self.gif = GifCreatorTool(self.nb, on_back)
        self.gif.top_bar.pack_forget()
        self.trim = None
        if merged():
            self.trim = VideoTrimTool(self.nb, on_back)
            self.trim.top_bar.pack_forget()
        self.nb.add(self.shot, text="  Screenshot  ")
        self.nb.add(self.video, text="  Video  ")
        self.nb.add(self.gif, text="  GIF  ")
        tabs = [("shot", self.shot), ("video", self.video), ("gif", self.gif)]
        if self.trim is not None:
            self.nb.add(self.trim, text="  Video tools  ")
            tabs.append(("trim", self.trim))
        self.register_tabs(self.nb, tabs)
        self.start_polling()

    # -- the screen: what the tabs ask for
    def save_cfg(self):
        save_config({CONFIG_KEY: dict(self.cfg)})

    def select_tab(self, tab_id):
        frame = self._tab_frames.get(tab_id)
        if frame is not None and self.only_tab in (None, tab_id):
            try:
                self.nb.select(frame)
            except tk.TclError:
                pass

    def hide_window(self):
        root = self.winfo_toplevel()
        try:
            self._prev_state = root.state()
            root.iconify()
        except tk.TclError:
            pass

    def show_window(self):
        root = self.winfo_toplevel()
        try:
            root.deiconify()
            root.lift()
            root.focus_force()
        except tk.TclError:
            pass

    def grab(self, bbox):
        return ge.grab_region(bbox)

    def pick_region(self, on_done, hint):
        """A dimmed copy of the screen to drag a box on. on_done(region, too_small, scale)."""
        if not self.alive:
            return
        try:
            RegionPicker(self.winfo_toplevel(), on_done, hint)
        except Exception as exc:                          # noqa: BLE001
            log_error()
            on_done(None, False, (1.0, 1.0), f"{exc.__class__.__name__}: {exc}")

    def overlay(self, region, on_stop, on_pause=None):
        return RecordingOverlay(self.winfo_toplevel(), region, on_stop, on_pause)

    def esc_listener(self):
        """(event, stop function): the event is set when Esc is pressed in any program (needs pynput; optional)."""
        esc = threading.Event()
        stop = self.key_listener(esc, None)
        return esc, stop

    def key_listener(self, esc, f9):
        listener = None
        try:
            from pynput import keyboard

            def on_press(key):
                if key == keyboard.Key.esc:
                    esc.set()
                elif f9 is not None and key == keyboard.Key.f9:
                    f9.set()
            listener = keyboard.Listener(on_press=on_press)
            listener.daemon = True
            listener.start()
        except Exception:                                 # noqa: BLE001
            listener = None

        def stop():
            if listener is not None:
                try:
                    listener.stop()
                except Exception:                         # noqa: BLE001
                    pass
        return stop

    def make_scroller(self, region):
        """A function that turns the mouse wheel over the middle of the area (negative = down)."""
        x, y, w, h = region
        cx, cy = x + w // 2, y + h // 2
        state = {"mouse": None}

        def scroll(clicks):
            try:
                from pynput import mouse
                if state["mouse"] is None:
                    state["mouse"] = mouse.Controller()
                    state["start"] = state["mouse"].position
                state["mouse"].position = (cx, cy)
                state["mouse"].scroll(0, int(clicks))
            except Exception as exc:                      # noqa: BLE001
                raise ce.CaptureError("The mouse wheel could not be turned: " + str(exc)) from None
        return scroll

    # -- tabs that other parts ask for
    def open_file(self, path):
        ext = Path(path).suffix.lower()
        if ext in te.VIDEO_EXTS:
            if self.trim is not None:
                self.select_tab("trim")
                return bool(self.trim.open_file(path))
            self.select_tab("video")
            return self.video.open_file(path)
        return self.shot.open_file(path)

    # -- what the menu / launcher ask every tool
    def panels(self):
        return [p for p in (self.shot, self.video, self.gif, self.trim) if p is not None]

    def is_working(self):
        return any(p.is_working() for p in self.panels()) or super().is_working()

    def needs_saving(self):
        return any(getattr(p, "needs_saving", lambda: False)() for p in self.panels())

    def save_for_close(self):
        ok = True
        for p in self.panels():
            if getattr(p, "needs_saving", lambda: False)():
                ok = bool(p.save_for_close()) and ok
        return ok

    def confirm_close(self):
        for p in self.panels():
            fn = getattr(p, "confirm_close", None)
            if fn is not None and not fn():
                return False
        return True

    def _recording_now(self):
        return self.video.phase in ("picking", "countdown", "recording") or getattr(self.gif, "phase", "idle") in ("countdown", "recording", "picking") \
            or self.shot._scroll is not None

    def go_back(self):
        if self._recording_now():
            return
        if self.keep_alive:
            self.on_back()
            return
        if not self.confirm_close():
            return
        for p in self.panels():
            stop = getattr(p, "stop_work", None)
            if stop is not None:
                stop()
        super().go_back()

    def stop_work(self):
        for p in self.panels():
            fn = getattr(p, "stop_work", None)
            if fn is not None and p is not self.gif and p is not self.trim:
                fn()
        super().stop_work()

    def apply_theme_extras(self, pal):
        for p in self.panels():
            fn = getattr(p, "apply_theme_extras", None)
            if fn is not None:
                fn(pal)

    def destroy(self):
        try:
            self.video.cleanup()
        except Exception:                                 # noqa: BLE001
            pass
        super().destroy()
