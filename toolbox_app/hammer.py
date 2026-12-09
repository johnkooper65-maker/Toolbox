"""The hammer (unlocked by the crack secret): the pointer becomes a hammer and every click puts a crack in the Toolbox. The cracks are
only drawn: they do nothing. They live on a see-through, click-through window laid over the Toolbox (Windows)."""
import random
import time
import tkinter as tk

from toolbox_app import cursor_skins, sfx34, system
from toolbox_app.secret_crack import crack_field

EVERYWHERE = "hammer_everywhere"            # setting: True (the default) = the hammer works in the whole Toolbox
MAX_CRACKS = 60
REACH = 120                                 # how far one crack spreads (pixels, each way)
INSTANCES = {}                              # root -> HammerMode


def register(root, mode):
    INSTANCES[root] = mode


def get(root):
    return INSTANCES.get(root)


def crack_lines(seed, x, y):
    """The lines of one crack that starts at (x, y): [((x0, y0), (x1, y1))] in the same coordinates."""
    size = REACH * 2
    segs = crack_field(seed, size, size, (REACH, REACH), 0.55, rays=7)
    return [((a[0] + x - REACH, a[1] + y - REACH), (b[0] + x - REACH, b[1] + y - REACH)) for a, b in segs]


class HammerMode:
    allow_opaque = False                    # tests: draw on a window that is not see-through

    def __init__(self, app, restore_cursor=None, sound=True):
        self.app, self.root = app, app.root
        self.restore_cursor = restore_cursor or (lambda: None)
        self.sound = sound
        self.active = False
        self.home = None                    # the widget the hammer is limited to when "whole Toolbox" is off
        self.ignore = set()                 # controls the hammer never cracks (the page's own buttons: they must always work)
        self.cracks = []                    # [(x, y, seed)] relative to the Toolbox window
        self.overlay = None
        self.last = 0.0
        self.rng = random.Random()
        self.root.bind_all("<ButtonPress-1>", self._click, add="+")
        self.root.bind_all("<Escape>", self._escape, add="+")
        self.root.bind("<Configure>", self._moved, add="+")
        self.root.bind("<Unmap>", lambda e: self._show(False) if e.widget is self.root else None, add="+")
        self.root.bind("<Map>", lambda e: self._show(True) if e.widget is self.root else None, add="+")
        register(self.root, self)

    # ---- settings
    @staticmethod
    def everywhere():
        return bool(system.get_setting(EVERYWHERE, True))

    def set_everywhere(self, value):
        system.set_setting(EVERYWHERE, bool(value))
        if self.active:
            self._cursor(True)

    # ---- the hammer in hand
    def start(self, home=None):
        self.active = True
        self.home = home
        self._cursor(True)
        try:
            self._glass()                   # the glass is made now, not in the middle of the first click (a window that appears under
        except Exception:                   # noqa: BLE001 - the pointer can swallow that click)
            pass
        return True

    def stop(self):
        if not self.active:
            return False
        self.active = False
        self._cursor(False)
        return True

    def _cursor(self, on):
        spec = cursor_skins.cursor_spec(cursor_skins.HAMMER[0]) if on else ""
        targets = [self.root] + [c for c in self.root.winfo_children() if c.winfo_class() == "Toplevel"]
        if on and not self.everywhere() and self.home is not None:
            targets = [self.home]
        ok = True
        for w in targets:
            try:
                w.configure(cursor=spec)
            except Exception:                                  # noqa: BLE001 - Tk without Windows cursor files
                ok = False
        if not on:
            if self.home is not None:
                try:
                    self.home.configure(cursor="")
                except tk.TclError:
                    pass
            self.restore_cursor()
        return ok

    def _escape(self, _e):
        if self.active:
            self.stop()

    def _inside(self, widget):
        if self.home is None:
            return True
        try:
            return str(widget).startswith(str(self.home))
        except Exception:                                      # noqa: BLE001
            return False

    # ---- a click
    def _click(self, event):
        if not self.active:
            return
        if self._ignored(event.widget):
            return
        if not self.everywhere() and not self._inside(event.widget):
            return
        x, y = event.x_root - self.root.winfo_rootx(), event.y_root - self.root.winfo_rooty()
        if not (0 <= x <= self.root.winfo_width() and 0 <= y <= self.root.winfo_height()):
            return
        self.hit(x, y)

    def _ignored(self, widget):
        try:
            return any(str(widget) == str(w) for w in self.ignore)
        except Exception:                                      # noqa: BLE001
            return False

    def hit(self, x, y):
        """A crack at (x, y) of the Toolbox window."""
        seed = self.rng.randrange(1 << 30)
        self.cracks.append((x, y, seed))
        if len(self.cracks) > MAX_CRACKS:
            self.cracks.pop(0)
            self._redraw()
        else:
            self._draw_one(x, y, seed)
        now = time.perf_counter()
        if self.sound and now - self.last > 0.08:
            self.last = now
            sfx34.play(sfx34.crack(seed % 7))
        return True

    # ---- the glass
    def _glass(self):
        if self.overlay is not None:
            try:
                if self.overlay.win.winfo_exists():
                    return self.overlay
            except tk.TclError:
                pass
            self.overlay = None
        from toolbox_app.tools.silly import Overlay
        from toolbox_app.silly_engine import SillyError
        r = self.root
        r.update_idletasks()
        try:
            ov = Overlay(r, r.winfo_rootx(), r.winfo_rooty(), max(1, r.winfo_width()), max(1, r.winfo_height()),
                         allow_opaque=self.allow_opaque)
        except SillyError:
            return None                                        # no see-through windows here: the cracks are only heard
        try:
            ov.win.attributes("-topmost", False)
            ov.win.transient(r)
        except tk.TclError:
            pass
        self.overlay = ov
        return ov

    def _draw_one(self, x, y, seed):
        ov = self._glass()
        if ov is None:
            return
        c = ov.canvas
        for a, b in crack_lines(seed, x, y):
            c.create_line(a[0], a[1], b[0], b[1], fill="#0a0a0a", width=2, tags="crack")
            c.create_line(a[0] + 1, a[1] + 1, b[0] + 1, b[1] + 1, fill="#eef4fa", width=1, tags="crack")
        c.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#eef4fa", outline="#0a0a0a", tags="crack")

    def _redraw(self):
        ov = self._glass()
        if ov is None:
            return
        ov.canvas.delete("crack")
        for x, y, seed in self.cracks:
            self._draw_one(x, y, seed)

    def repair(self):
        """Take every crack away."""
        self.cracks = []
        if self.overlay is not None:
            try:
                self.overlay.canvas.delete("crack")
            except tk.TclError:
                pass
        return True

    def _moved(self, event):
        if event.widget is not self.root or self.overlay is None:
            return
        try:
            self.overlay.move(self.root.winfo_rootx(), self.root.winfo_rooty(), max(1, self.root.winfo_width()),
                              max(1, self.root.winfo_height()))
        except tk.TclError:
            pass

    def _show(self, visible):
        if self.overlay is None:
            return
        try:
            self.overlay.win.deiconify() if visible else self.overlay.win.withdraw()
        except tk.TclError:
            pass

    def close(self):
        self.stop()
        if self.overlay is not None:
            self.overlay.close()
            self.overlay = None
        INSTANCES.pop(self.root, None)
