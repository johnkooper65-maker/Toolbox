"""The base of the little apps in the Silly window (shared by tools/silly.py and tools/silly_apps.py)."""
import tkinter as tk

KEY_POLL_MS = 50
FRAME_MS = 33


class App:
    """One micro app living in the Silly window."""

    def __init__(self, tool, parent):
        self.tool = tool
        self.frame = tk.Frame(parent)
        self.running = True
        self._jobs = set()

    def later(self, ms, fn):
        def run():
            self._jobs.discard(job)
            fn()
        job = self.tool.after(ms, run)
        self._jobs.add(job)
        return job

    def ok(self):
        return self.running and self.tool.alive

    def view(self, base):
        """(width, height, k) of the canvas: k = how much bigger than its starting size `base` (real pixels) it is now.
        Drawings multiply their sizes by k, so dragging the edge of the picture makes everything grow."""
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w < 60 or h < 60:
            w = h = base
        return w, h, min(w, h) / float(base)

    def retheme(self):
        """The colours changed (or the app was just built): repaint what the theme can't reach on its own."""

    def close(self):
        self.running = False
        for j in self._jobs:
            try:
                self.tool.after_cancel(j)
            except Exception:                                    # noqa: BLE001
                pass
        self._jobs = set()
        try:
            self.frame.destroy()
        except tk.TclError:
            pass
