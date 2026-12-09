"""The Hammer in the Silly window (unlocked by a secret): pick it up and every click puts a crack in the Toolbox. They do nothing."""
import tkinter as tk

from toolbox_app import hammer
from toolbox_app.silly_base import App


class HammerApp(App):
    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.mode = hammer.get(tool.winfo_toplevel())
        tk.Label(self.frame, text="The Hammer", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(6, 0))
        tk.Label(self.frame, justify="left", anchor="w", wraplength=480, fg="#888888",
                 text="Pick it up, then click anywhere: every click puts a crack in the Toolbox. The cracks are only for show, "
                      "nothing breaks. Press Esc to put the hammer down.").pack(fill="x", pady=(2, 8))
        self.everywhere = tk.BooleanVar(value=hammer.HammerMode.everywhere())
        self.btn = tk.Button(self.frame, text="Pick up the hammer", font=("Segoe UI", 11, "bold"), command=self.toggle)
        self.btn.pack(fill="x", pady=2)
        tk.Checkbutton(self.frame, text="Use the hammer in the whole Toolbox (not just here)", variable=self.everywhere,
                       command=self.everywhere_changed).pack(anchor="w", pady=(6, 0))
        tk.Button(self.frame, text="Repair all the cracks", command=self.repair).pack(anchor="w", pady=(8, 2))
        self.status = tk.Label(self.frame, text="", anchor="w", fg="#888888")
        self.status.pack(fill="x", pady=(4, 0))
        self.pad = tk.Frame(self.frame, height=140)
        self.pad._card = True
        self.pad.pack(fill="x", pady=(10, 4))
        tk.Label(self.pad, text="(a spot to practise on)", fg="#888888").place(relx=0.5, rely=0.5, anchor="center")
        self.refresh()
        self.tick()

    def toggle(self):
        if self.mode is None:
            return
        if self.mode.active:
            self.mode.stop()
        else:
            self.mode.start(home=self.frame)
        self.refresh()

    def everywhere_changed(self):
        if self.mode is not None:
            self.mode.set_everywhere(self.everywhere.get())
        self.refresh()

    def repair(self):
        if self.mode is not None:
            self.mode.repair()
        self.refresh()

    def refresh(self):
        if self.mode is None:
            self.status.config(text="The hammer is not available right now.")
            return
        self.btn.config(text="Put the hammer down" if self.mode.active else "Pick up the hammer")
        self.status.config(text=f"{len(self.mode.cracks)} crack{'s' if len(self.mode.cracks) != 1 else ''} in the Toolbox"
                                + ("   -   hammer in hand" if self.mode.active else ""))

    def tick(self):
        if not self.ok():
            return
        self.refresh()
        self.later(400, self.tick)

    def close(self):
        if self.mode is not None and self.mode.active and not hammer.HammerMode.everywhere():
            self.mode.stop()                       # it only worked here, so it stays here
        super().close()


APPS = {"hammer": HammerApp}
