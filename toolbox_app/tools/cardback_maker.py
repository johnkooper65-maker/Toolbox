"""The window where you make your own card back (the day 125 reward): pick a picture, move and zoom it inside the shape of a card back, choose a
frame. The picture is made by card_back_engine (no Tk); this is only the window."""
import tkinter as tk
from tkinter import filedialog, messagebox

from toolbox_app import card_back_engine as cbe, dpi

PREVIEW_W = 216                                    # the preview is this wide at 100% (a card back is 72 x 100)
PREVIEW_H = round(PREVIEW_W * cbe.INNER_H / cbe.INNER_W)
TYPES = [("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"), ("All files", "*.*")]


class BackMaker:
    """Opens the window and waits for it. `.saved` is True when a card back was made (or removed)."""

    def __init__(self, parent, apply_theme=None, picture=None):
        self.saved = False
        self.src = None                            # the picture (a PIL image, made smaller to stay quick)
        self.name = ""
        self.photo = None
        self.drag = None
        self.apply_theme = apply_theme
        top = self.top = tk.Toplevel(parent)
        top.title("Your own card back")
        top.transient(parent.winfo_toplevel())
        top.resizable(False, False)
        body = tk.Frame(top)
        body.pack(padx=16, pady=14)
        left = tk.Frame(body)
        left.pack(side="left", anchor="n")
        self.cv = tk.Canvas(left, width=dpi.px(PREVIEW_W), height=dpi.px(PREVIEW_H), highlightthickness=1, bg="#222222", cursor="fleur")
        self.cv._own_bg = True
        self.cv.pack()
        self.cv.bind("<ButtonPress-1>", self.press)
        self.cv.bind("<B1-Motion>", self.move)
        self.cv.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
        tk.Label(left, text="Drag the picture to move it.", fg="#888888").pack(pady=(4, 0))
        right = tk.Frame(body)
        right.pack(side="left", anchor="n", padx=(16, 0))
        tk.Label(right, text="Your own card back", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        tk.Label(right, text="Pick a picture. It is cut to the shape of a card back, and\nthe card games draw it on the back of every card.",
                 justify="left", fg="#888888").pack(anchor="w", pady=(2, 8))
        self.file_label = tk.Label(right, text="No picture yet", anchor="w")
        self.file_label.pack(fill="x")
        tk.Button(right, text="Choose a picture...", command=self.choose).pack(anchor="w", pady=(4, 10))
        self.zoom = tk.DoubleVar(value=1.0)
        self.cx = tk.DoubleVar(value=0.5)
        self.cy = tk.DoubleVar(value=0.5)
        self.frame = tk.StringVar(value="thin")
        for text, var, lo, hi in (("Zoom", self.zoom, 1.0, cbe.MAX_ZOOM), ("Left / right", self.cx, 0.0, 1.0), ("Up / down", self.cy, 0.0, 1.0)):
            row = tk.Frame(right)
            row.pack(fill="x")
            tk.Label(row, text=text, width=11, anchor="w").pack(side="left")
            tk.Scale(row, variable=var, from_=lo, to=hi, resolution=0.01, orient="horizontal", showvalue=False, length=190,
                     command=lambda v: self.draw()).pack(side="left")
        tk.Label(right, text="Frame", anchor="w").pack(anchor="w", pady=(8, 0))
        fr = tk.Frame(right)
        fr.pack(anchor="w")
        for key in cbe.FRAMES:
            tk.Radiobutton(fr, text=cbe.FRAME_NAMES[key], value=key, variable=self.frame, command=self.draw).pack(side="left", padx=(0, 8))
        foot = tk.Frame(top)
        foot.pack(fill="x", padx=16, pady=(0, 14))
        self.save_btn = tk.Button(foot, text="Use as my card back", font=("Segoe UI", 10, "bold"), command=self.save, state="disabled")
        self.save_btn.pack(side="right")
        tk.Button(foot, text="Cancel", command=top.destroy).pack(side="right", padx=8)
        self.remove_btn = tk.Button(foot, text="Remove my card back", command=self.remove, state="normal" if cbe.exists() else "disabled")
        self.remove_btn.pack(side="left")
        top.bind("<Escape>", lambda e: top.destroy())
        if apply_theme:
            apply_theme(top)
        self.centre(parent)
        self.draw()
        if picture:
            self.load(picture)
        try:
            top.grab_set()
        except tk.TclError:
            pass

    def centre(self, parent):
        """Put the window in the middle of the Toolbox window."""
        try:
            top, host = self.top, parent.winfo_toplevel()
            top.update_idletasks()
            x = host.winfo_rootx() + max(0, (host.winfo_width() - top.winfo_reqwidth()) // 2)
            y = host.winfo_rooty() + max(0, (host.winfo_height() - top.winfo_reqheight()) // 2)
            top.geometry("+%d+%d" % (x, y))
        except tk.TclError:
            pass

    # ---- the picture
    def choose(self):
        path = filedialog.askopenfilename(parent=self.top, title="Choose a picture for your card back", filetypes=TYPES)
        if path:
            self.load(path)

    def load(self, path):
        try:
            im = cbe.open_picture(path)
        except ValueError as e:
            messagebox.showerror("Your own card back", str(e), parent=self.top)
            return False
        big = max(im.size)
        if big > 1600:                              # the preview stays quick; the saved back is cut from this size (plenty for 288 x 400)
            from PIL import Image
            f = 1600.0 / big
            im = im.resize((max(1, round(im.size[0] * f)), max(1, round(im.size[1] * f))), Image.LANCZOS)
        self.src = im
        from pathlib import Path
        self.name = Path(str(path)).name
        self.file_label.config(text=self.name)
        self.zoom.set(1.0)
        self.cx.set(0.5)
        self.cy.set(0.5)
        self.save_btn.config(state="normal")
        self.draw()
        return True

    def settings(self):
        return dict(zoom=self.zoom.get(), cx=self.cx.get(), cy=self.cy.get(), frame=self.frame.get())

    def draw(self):
        cv = self.cv
        try:
            cv.delete("all")
        except tk.TclError:
            return
        w, h = dpi.px(PREVIEW_W), dpi.px(PREVIEW_H)
        if self.src is None:
            cv.create_text(w // 2, h // 2, text="Choose a picture", fill="#aaaaaa", font=("Segoe UI", -14, "bold"))
            return
        from PIL import ImageTk
        out = cbe.make_back(self.src, size=(w, h), **self.settings())
        self.photo = ImageTk.PhotoImage(out)
        cv.create_image(0, 0, image=self.photo, anchor="nw")

    # ---- moving the picture with the mouse
    def press(self, e):
        self.drag = (e.x, e.y, self.cx.get(), self.cy.get())

    def move(self, e):
        if not self.drag or self.src is None:
            return
        x0, y0, cx0, cy0 = self.drag
        l, t, r, b = cbe.box(self.src.size, self.zoom.get(), cx0, cy0)
        pw, ph = dpi.px(PREVIEW_W), dpi.px(PREVIEW_H)
        spare_x, spare_y = self.src.size[0] - (r - l), self.src.size[1] - (b - t)
        if spare_x > 1:
            self.cx.set(cbe.clamp(cx0 - (e.x - x0) * (r - l) / pw / spare_x, 0.0, 1.0))
        if spare_y > 1:
            self.cy.set(cbe.clamp(cy0 - (e.y - y0) * (b - t) / ph / spare_y, 0.0, 1.0))
        self.draw()

    # ---- keeping it
    def save(self):
        if self.src is None:
            return
        try:
            cbe.save(self.src, **self.settings())
        except Exception as e:                      # noqa: BLE001 - tell the player, never crash
            messagebox.showerror("Your own card back", "The card back could not be saved:\n%s" % e, parent=self.top)
            return
        self.saved = True
        self.top.destroy()

    def remove(self):
        if messagebox.askyesno("Your own card back", "Remove your card back? The card games go back to the other backs.", parent=self.top):
            cbe.remove()
            self.saved = True
            self.top.destroy()

    def wait(self):
        self.top.wait_window()
        return self.saved
