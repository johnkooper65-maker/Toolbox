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

    # ---- the Mini arcade's cheat button (it is only there once the cheat code was typed inside the arcade, never in a daily challenge)
    CHEAT = None                       # (button text, what it does) - a game that has a cheat sets it
    cheating = False
    cheat_btn = None

    def install_cheat(self):
        """Add the cheat button to the game's bar (the arcade calls this when a game opens, and when the cheat code is typed)."""
        if self.CHEAT is None or self.cheat_btn is not None:
            return
        host = getattr(self, "bar", None) or self.frame
        self.cheat_btn = tk.Button(host, text="\u2605 " + self.CHEAT[0], command=self.cheat_toggle)
        if host is self.frame:
            self.cheat_btn.pack(side="top", anchor="e", padx=6, pady=(4, 0))
        else:
            self.cheat_btn.pack(side="right", padx=6)
        self.cheat_btn._fg_override = None
        self.cheat_show()

    cheat_touched = False              # a cheat was switched on in this game: the Mini arcade's achievements stay off for the rest of it

    def cheat_toggle(self):
        self.cheating = not self.cheating
        self.mark_cheat()
        self.cheat_changed()
        self.cheat_show()
        try:
            self.canvas.focus_set()
        except Exception:                                    # noqa: BLE001
            pass

    def mark_cheat(self):
        if self.cheating and not self.cheat_touched:
            self.cheat_touched = True
            try:
                self.tool.cheat_switched_on()
            except Exception:                                # noqa: BLE001 - the tool may be something else than the arcade
                pass

    def cheat_show(self):
        if self.cheat_btn is not None:
            self.cheat_btn.config(text="\u2605 " + self.CHEAT[0] + (": ON" if self.cheating else ""), relief="sunken" if self.cheating else "raised")

    def cheat_changed(self):
        """The cheat was switched on or off (games override this)."""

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
