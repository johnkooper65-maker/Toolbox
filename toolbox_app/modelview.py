"""A viewer for 3D model files (OBJ, STL, PLY, OFF, 3MF, glTF / GLB and CAD drawings: DXF, STEP), shown inside the quick viewer's
window. Drag to turn the model, scroll to zoom, right-drag (or Shift + drag) to move it, W A S D (Q / E) to fly about. Looking only: it never edits or saves a model."""
import math
import os
import queue
import threading
import time
import tkinter as tk
from pathlib import Path

from toolbox_app import model_engine

MOVING_FACES = 12000          # triangles drawn while the mouse is down (so turning stays smooth)
SETTLED_FACES = 150000        # triangles drawn once it stops
Z_UP = {".stl", ".3mf", ".off", ".ply", ".dxf", ".dwg", ".step", ".stp"}
FLY_KEYS = ("w", "a", "s", "d", "q", "e")
FLY_TICK = 8                  # ms between steps while a flying key is held (the pictures are drawn on another thread)
FLY_PAN = 10.0 * 30           # pixels moved per second (x3 with Shift)
FLY_DOLLY = 1.035 ** 30       # zoom factor per second for W (and its inverse for S); Shift raises it to the third power


class ModelView:
    def __init__(self, parent, viewer, path):
        from toolbox_app import viewer as V
        self.V = V
        self.v, self.root = viewer, viewer.root
        self.path = path
        self.alive = True
        self.model = None
        self.error = ""
        self.photo = None
        self.mode = tk.StringVar(value="shaded")
        self.zup = tk.BooleanVar(value=os.path.splitext(path)[1].lower() in Z_UP)
        self.auto = tk.BooleanVar(value=False)
        self.yaw, self.pitch, self.zoom, self.pan = 0.6, -0.35, 1.0, [0.0, 0.0]
        self._drag = None
        self._held = {}                       # fly keys that are down: key -> pending "released" job (or None)
        self._fly_job = None
        self._settle_job = None
        self._auto_job = None
        self._poll_job = None
        self._token = 0
        self._results = queue.Queue()
        self._lock = threading.Lock()
        self._want = None                     # the newest picture asked for while flying: (token, arguments, model)
        self._drawing = False                 # the drawing thread is busy
        self._fly_t = 0.0
        self.frame = tk.Frame(parent, bg=V.BG)
        self.frame.pack(fill="both", expand=True)
        self._build()
        self.root.title(f"{Path(path).name}  -  Toolbox 3D viewer")
        threading.Thread(target=self._load, daemon=True).start()
        self._poll_job = self.root.after(40, self._poll)

    # ------------------------------------------------------------------ window
    def _build(self):
        V = self.V
        head = tk.Frame(self.frame, bg=V.SURFACE)
        head.pack(side="top", fill="x")
        tk.Label(head, text=Path(self.path).name, bg=V.SURFACE, fg=V.FG, font=("Segoe UI", 11, "bold"), padx=10, pady=6).pack(side="left")
        self.info = tk.Label(head, text="Loading the model...", bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9))
        self.info.pack(side="left", padx=4)
        bar = tk.Frame(self.frame, bg=V.SURFACE)
        bar.pack(side="top", fill="x")
        for text, val in (("Solid", "shaded"), ("Wireframe", "wire"), ("Points", "points")):
            tk.Radiobutton(bar, text=text, variable=self.mode, value=val, command=self.redraw, bg=V.SURFACE, fg=V.FG,
                           selectcolor=V.BG, activebackground=V.SURFACE, activeforeground=V.FG, font=("Segoe UI", 9),
                           indicatoron=False, padx=8, pady=2, bd=0).pack(side="left", padx=2, pady=4)
        for text, var, cmd in (("Z is up", self.zup, self.redraw), ("Auto-turn", self.auto, self._auto_changed)):
            tk.Checkbutton(bar, text=text, variable=var, command=cmd, bg=V.SURFACE, fg=V.FG, selectcolor=V.BG,
                           activebackground=V.SURFACE, activeforeground=V.FG, font=("Segoe UI", 9)).pack(side="left", padx=8)
        tk.Button(bar, text="Reset view", command=self.reset, bg=V.BG, fg=V.FG, relief="flat", font=("Segoe UI", 9),
                  padx=8).pack(side="left", padx=4)
        tk.Label(bar, text="Drag: turn   Scroll: zoom   Right-drag: move   W A S D: fly (Q / E: down / up, Shift: faster)", bg=V.SURFACE, fg=V.MUTED,
                 font=("Segoe UI", 9)).pack(side="right", padx=10)
        self.canvas = tk.Canvas(self.frame, bg="#18181c", highlightthickness=0, cursor="fleur", takefocus=1)
        self.canvas.pack(side="top", fill="both", expand=True)
        c = self.canvas
        c.bind("<ButtonPress-1>", self._down)
        c.bind("<ButtonPress-3>", lambda e: self._down(e, pan=True))
        c.bind("<ButtonPress-2>", lambda e: self._down(e, pan=True))
        c.bind("<B1-Motion>", self._move)
        c.bind("<B3-Motion>", self._move)
        c.bind("<B2-Motion>", self._move)
        c.bind("<ButtonRelease-1>", self._up)
        c.bind("<ButtonRelease-3>", self._up)
        c.bind("<ButtonRelease-2>", self._up)
        c.bind("<MouseWheel>", lambda e: self.zoom_by(1.12 if e.delta > 0 else 1 / 1.12))
        c.bind("<Button-4>", lambda e: self.zoom_by(1.12))
        c.bind("<Button-5>", lambda e: self.zoom_by(1 / 1.12))
        c.bind("<Configure>", lambda e: self._soon())
        c.bind("<Left>", lambda e: self.turn(-0.12, 0))
        c.bind("<Right>", lambda e: self.turn(0.12, 0))
        c.bind("<Up>", lambda e: self.turn(0, 0.12))
        c.bind("<Down>", lambda e: self.turn(0, -0.12))
        c.bind("<plus>", lambda e: self.zoom_by(1.15))
        c.bind("<equal>", lambda e: self.zoom_by(1.15))
        c.bind("<minus>", lambda e: self.zoom_by(1 / 1.15))
        c.bind("<r>", lambda e: self.reset())
        c.bind("<m>", lambda e: self._cycle_mode())
        c.bind("<KeyPress>", self._key_event)
        c.bind("<KeyRelease>", self._key_event)
        c.bind("<FocusOut>", lambda e: self._release_all())
        c.bind("<space>", lambda e: self._toggle_auto())
        c.focus_set()

    # ------------------------------------------------------------------ loading
    def _load(self):
        try:
            self._results.put(("model", model_engine.load_model(self.path)))
        except model_engine.ModelError as e:
            self._results.put(("error", str(e)))
        except Exception as e:                                        # noqa: BLE001
            self._results.put(("error", f"This model can't be shown ({e.__class__.__name__})."))

    def _poll(self):
        self._poll_job = None
        if not self.alive:
            return
        try:
            while True:
                kind, payload = self._results.get_nowait()
                if kind == "model":
                    self.model = payload
                    self.info.configure(text=payload.summary())
                    self.redraw()
                elif kind == "error":
                    self.error = payload
                    self.info.configure(text="")
                    self._message(payload)
                elif kind == "image" and payload[0] == self._token:
                    newest = payload[1]
                    while True:                                   # several pictures waiting: only the last one is worth showing
                        try:
                            k2, p2 = self._results.get_nowait()
                        except queue.Empty:
                            break
                        if k2 == "image" and p2[0] == self._token:
                            newest = p2[1]
                        else:
                            self._results.put((k2, p2))
                            break
                    self._show(newest)
        except queue.Empty:
            pass
        self._poll_job = self.root.after(12, self._poll)

    def _message(self, text):
        self.canvas.delete("all")
        w, h = max(self.canvas.winfo_width(), 300), max(self.canvas.winfo_height(), 200)
        self.canvas.create_text(w // 2, h // 2, text=text, fill=self.V.MUTED, font=("Segoe UI", 13), width=max(200, w - 80),
                                justify="center")

    # ------------------------------------------------------------------ drawing
    def _args(self, moving):
        w, h = max(self.canvas.winfo_width(), 64), max(self.canvas.winfo_height(), 64)
        return dict(size=(w, h), yaw=self.yaw, pitch=self.pitch, zoom=self.zoom, pan=tuple(self.pan), mode=self.mode.get(),
                    up_axis="z" if self.zup.get() else "y", max_faces=MOVING_FACES if moving else SETTLED_FACES)

    def render_now(self, moving=False):
        """Draw the model right now (the window thread). Returns the PIL image, or None while there's no model."""
        if self.model is None:
            return None
        img = model_engine.render(self.model, **self._args(moving))
        self._show(img)
        return img

    def _show(self, img):
        from PIL import ImageTk
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")

    def redraw(self):
        """Draw at full detail (in the background so the window stays responsive)."""
        if self.model is None or not self.alive:
            return
        self._token += 1
        token, args, model = self._token, self._args(False), self.model

        def work():
            try:
                self._results.put(("image", (token, model_engine.render(model, **args))))
            except Exception:                                         # noqa: BLE001
                pass
        threading.Thread(target=work, daemon=True).start()

    def _draw_latest(self):
        """Ask for a picture while flying: drawn on another thread, only the newest request is ever drawn, so the
        movement itself never waits for the drawing (and the picture never lags further and further behind)."""
        if self.model is None or not self.alive:
            return
        with self._lock:
            self._want = (self._token, self._args(True), self.model)
            if self._drawing:
                return
            self._drawing = True
        threading.Thread(target=self._draw_loop, daemon=True).start()

    def _draw_loop(self):
        while True:
            with self._lock:
                job, self._want = self._want, None
                if job is None or not self.alive:
                    self._drawing = False
                    return
            token, args, model = job
            try:
                self._results.put(("image", (token, model_engine.render(model, **args))))
            except Exception:                                         # noqa: BLE001
                pass

    def _soon(self):
        if self._settle_job is not None:
            self.root.after_cancel(self._settle_job)
        self._settle_job = self.root.after(160, self._settled)

    def _settled(self):
        self._settle_job = None
        self.redraw()

    # ------------------------------------------------------------------ moving about
    def turn(self, dyaw, dpitch):
        self.yaw += dyaw
        self.pitch = max(-math.pi / 2, min(math.pi / 2, self.pitch + dpitch))
        self.render_now(moving=True)
        self._soon()

    def zoom_by(self, f):
        self.zoom = max(0.05, min(80.0, self.zoom * f))
        self.render_now(moving=True)
        self._soon()

    def reset(self):
        self.yaw, self.pitch, self.zoom, self.pan = 0.6, -0.35, 1.0, [0.0, 0.0]
        self.redraw()

    def _down(self, e, pan=False):
        self.canvas.focus_set()
        self._drag = (e.x, e.y, pan or bool(e.state & 0x1))

    def _move(self, e):
        if self._drag is None:
            return
        x0, y0, pan = self._drag
        dx, dy = e.x - x0, e.y - y0
        self._drag = (e.x, e.y, pan)
        if pan:
            self.pan[0] += dx
            self.pan[1] += dy
            self.render_now(moving=True)
            self._soon()
        else:
            self.turn(dx * 0.01, dy * 0.01)

    def _up(self, _e):
        self._drag = None
        self._soon()

    # ------------------------------------------------------------------ flying about (W A S D, Q / E)
    def _key_event(self, e):
        key = (e.keysym or "").lower()
        if key not in FLY_KEYS:
            return
        if e.type == tk.EventType.KeyPress:
            self.key_down(key, bool(e.state & 0x1))
        else:
            self.key_up(key)

    def key_down(self, key, shift=False):
        """A fly key went down (also called again by key auto-repeat, which is harmless)."""
        pending = self._held.get(key)
        if pending is not None:                       # X11 sends release + press pairs while a key repeats: it is still held
            self.root.after_cancel(pending)
        self._held[key] = None
        self._fast = shift
        if self._fly_job is None and self.alive:
            self._fly_t = time.perf_counter()
            self._fly_step()

    def key_up(self, key):
        """The key went up. It is dropped a moment later, unless a press follows at once (auto-repeat)."""
        if key in self._held and self._held[key] is None:
            self._held[key] = self.root.after(40, lambda: self._held.pop(key, None))

    def _release_all(self):
        for job in self._held.values():
            if job is not None:
                self.root.after_cancel(job)
        self._held.clear()

    _fast = False

    def _fly_step(self):
        self._fly_job = None
        if not self.alive or not self._held:
            return
        now = time.perf_counter()
        dt = min(0.1, max(0.0, now - self._fly_t))            # the speed depends on the clock, not on how fast pictures come
        self._fly_t = now
        keys = set(self._held)
        k = 3 if self._fast else 1
        move = FLY_PAN * k * dt
        if "w" in keys and "s" not in keys:
            self.zoom = min(80.0, self.zoom * FLY_DOLLY ** (k * dt))
        elif "s" in keys and "w" not in keys:
            self.zoom = max(0.05, self.zoom / FLY_DOLLY ** (k * dt))
        # the camera moves, so the picture slides the opposite way
        self.pan[0] += move * (("a" in keys) - ("d" in keys))
        self.pan[1] += move * (("e" in keys) - ("q" in keys))
        self._draw_latest()
        self._soon()
        self._fly_job = self.root.after(FLY_TICK, self._fly_step)

    def _cycle_mode(self):
        order = ["shaded", "wire", "points"]
        self.mode.set(order[(order.index(self.mode.get()) + 1) % 3])
        self.redraw()

    def _toggle_auto(self):
        self.auto.set(not self.auto.get())
        self._auto_changed()

    def _auto_changed(self):
        if self.auto.get() and self._auto_job is None and self.alive:
            self._auto_step()
        elif not self.auto.get() and self._auto_job is not None:
            self.root.after_cancel(self._auto_job)
            self._auto_job = None

    def _auto_step(self):
        self._auto_job = None
        if not self.alive or not self.auto.get():
            return
        self.yaw += 0.04
        self.render_now(moving=True)
        self._auto_job = self.root.after(60, self._auto_step)

    # ------------------------------------------------------------------ closing
    def destroy(self):
        self.alive = False
        self._release_all()
        for job in (self._settle_job, self._auto_job, self._poll_job, self._fly_job):
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except Exception:                                     # noqa: BLE001
                    pass
        try:
            self.frame.destroy()
        except Exception:                                             # noqa: BLE001
            pass
