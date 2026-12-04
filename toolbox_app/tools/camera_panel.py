"""The camera box shared by Webcam Filters and the Barcode & QR: it stays OFF until the person presses the
button, shows what the camera sees, and lets go of the camera when turned off or when the tool is left."""
import tkinter as tk
from tkinter import ttk

from toolbox_app import camera_engine as ce
from toolbox_app import dpi, resizer

CONSENT = ("The camera stays off until you turn it on. While it's on, Toolbox only shows the picture here: nothing is "
           "recorded or sent anywhere.")


class CameraPanel(tk.Frame):
    FRAME_MS = 33

    def __init__(self, parent, tool, on_frame, size=(480, 360), last_camera=""):
        super().__init__(parent)
        size = (dpi.px(size[0]), dpi.px(size[1]))
        self.tool, self.on_frame, self.size = tool, on_frame, size
        self.stream = None
        self.starting = False
        self._token = 0
        self.cameras = []
        self.photo = None
        self._job = None
        self.last_camera = last_camera
        self.canvas = tk.Canvas(self, width=size[0], height=size[1], bg="#111111", highlightthickness=0)
        self.canvas.pack()
        self.text = self.canvas.create_text(size[0] // 2, size[1] // 2, fill="#bbbbbb", font=("Segoe UI", 12),
                                            width=size[0] - 60, justify="center", text="The camera is off.")
        self.image_item = self.canvas.create_image(size[0] // 2, size[1] // 2)
        resizer.make_resizable(self.canvas, key="camera.preview", min_size=(240, 180), on_resize=self._resized, wheel=True)
        row = tk.Frame(self)
        row.pack(fill="x", pady=(6, 0))
        self.button = tk.Button(row, text="Turn camera on", width=16, command=self.toggle)
        self.button.pack(side="left")
        self.camera_var = tk.StringVar()
        self.combo = ttk.Combobox(row, textvariable=self.camera_var, state="readonly", width=30, values=[])
        self.combo.bind("<<ComboboxSelected>>", lambda e: self.switch())
        self.status = tk.Label(self, text=CONSENT, anchor="w", justify="left", wraplength=size[0], fg="#888888")
        self.status.pack(fill="x", pady=(6, 0))

    def _resized(self, w, h):
        """The picture box was dragged to a new size: the camera picture and the text follow."""
        self.size = (int(w), int(h))
        self.canvas.coords(self.text, w // 2, h // 2)
        self.canvas.coords(self.image_item, w // 2, h // 2)
        self.canvas.itemconfig(self.text, width=max(60, w - 60))

    @property
    def running(self):
        return self.stream is not None

    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else "#888888")

    def toggle(self):
        if self.running or self.starting:
            self.turn_off()
        else:
            self.turn_on()

    def turn_on(self, name=None):
        if self.running or self.starting or not self.tool.alive:
            return False
        self.starting = True
        self._token += 1
        token = self._token
        self.button.config(state="normal", text="Cancel")
        self.canvas.itemconfig(self.text, text="Starting the camera...")
        self.say("Looking for cameras...")
        cls = type(self.tool)
        wanted = name or self.camera_var.get() or self.last_camera

        def work():
            names = cls.lister()
            if not names:
                raise ce.CameraError("No camera was found. Is it plugged in and switched on?")
            pick = wanted if wanted in names else names[0]
            return names, pick, cls.starter(pick)

        def done(result, error):
            if token != self._token:                            # turned off (or restarted) while it was starting
                if error is None:
                    discard(result)
                return
            self.starting = False
            self.button.config(state="normal", text="Turn camera on")
            if error is not None:
                self.canvas.itemconfig(self.text, text="The camera is off.")
                self.say(str(error) if isinstance(error, ce.CameraError) else "The camera couldn't be started.", True)
                return
            names, pick, stream = result
            self.cameras = names
            self.stream = stream
            self.last_camera = pick
            self.camera_var.set(pick)
            self.combo.config(values=names)
            self.combo.pack(side="left", padx=8) if len(names) > 1 else self.combo.pack_forget()
            self.button.config(text="Turn camera off")
            self.canvas.itemconfig(self.text, text="")
            self.say("The camera is on.")
            self._job = self.after(self.FRAME_MS, self._tick)

        def discard(result):                                    # the tool was closed while the camera was starting
            try:
                result[2].stop()
            except Exception:                                    # noqa: BLE001
                pass

        self.tool.background(work, done, discard)
        return True

    def switch(self):
        name = self.camera_var.get()
        if name and name != self.last_camera and self.running:
            self.turn_off(quiet=True)
            self.turn_on(name)

    def turn_off(self, quiet=False):
        self._token += 1                                        # forget any camera that is still starting
        self.starting = False
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:                                    # noqa: BLE001
                pass
            self._job = None
        if self.stream is not None:
            self.stream.stop()
            self.stream = None
        self.photo = None
        try:
            self.canvas.itemconfig(self.image_item, image="")
            self.canvas.itemconfig(self.text, text="The camera is off.")
            self.button.config(text="Turn camera on", state="normal")
            if not quiet:
                self.say(CONSENT)
        except tk.TclError:
            pass

    def _tick(self):
        self._job = None
        if self.stream is None or not self.tool.alive:
            return
        frame = self.stream.latest()
        if frame is None and not self.stream.alive:
            problem = self.stream.problem() if hasattr(self.stream, "problem") else "The camera stopped."
            self.turn_off(quiet=True)
            self.say(problem if problem != "The camera couldn't be started." else "The camera stopped. Was it unplugged?", True)
            return
        if frame is not None:
            try:
                arr = self.on_frame(ce.to_array(frame))
            except Exception:                                    # noqa: BLE001 - a filter must never kill the camera
                arr = None
            if arr is not None:
                self.show(arr)
        self._job = self.after(self.FRAME_MS, self._tick)

    def show(self, arr):
        try:
            from PIL import Image, ImageTk
            im = Image.fromarray(arr)
            if im.size != self.size:
                im = im.resize(self.size)
            self.photo = ImageTk.PhotoImage(im)
            self.canvas.itemconfig(self.image_item, image=self.photo)
        except Exception:                                        # noqa: BLE001
            pass

    def destroy(self):
        self.turn_off(quiet=True)
        super().destroy()
