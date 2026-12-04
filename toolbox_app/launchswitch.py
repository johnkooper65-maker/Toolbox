"""The "Start when Toolbox starts" switch that sits inside a tool (Reminders, Automation Hub). It is the same setting as
"Launch when Toolbox launches" in Settings > Tools: turn it on in either place and the other follows at once."""
import tkinter as tk

from toolbox_app.theme import ToggleSwitch

UI = "Segoe UI"
HINT = ("Starts this tool quietly in the background every time Toolbox starts, so it keeps working without opening it. "
        "This also keeps the tool open in the background.")


def launcher_of(widget):
    """The launcher that owns the window `widget` is in, or None (a tool opened on its own, as in the tests)."""
    try:
        return getattr(widget.winfo_toplevel(), "toolbox_launcher", None)
    except tk.TclError:
        return None


class LaunchSwitchRow(tk.Frame):
    """A row with a title, a short explanation and a switch. `tool_id` is the id of the tool in the menu."""

    def __init__(self, parent, tool_id, pal=None):
        super().__init__(parent)
        self.tool_id = tool_id
        self.launcher = launcher_of(parent)
        self.switch = None
        if self.launcher is None or self.launcher.entry_by_id(tool_id) is None:
            self.configure(height=1)
            return
        text = tk.Frame(self)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text="Start when Toolbox starts", font=(UI, 10, "bold"), anchor="w").pack(fill="x")
        tk.Label(text, text=HINT, font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=520).pack(fill="x")
        self.switch = ToggleSwitch(self, on=self.current(), command=self.changed, pal=pal)
        self.switch.pack(side="right", padx=(12, 0))
        self.launcher.autolaunch_listeners.append(self.refresh)
        self.bind("<Destroy>", self._gone, add="+")

    def entry(self):
        return self.launcher.entry_by_id(self.tool_id) if self.launcher is not None else None

    def current(self):
        entry = self.entry()
        return bool(entry is not None and self.launcher.is_autolaunch(entry))

    def changed(self, on):
        entry = self.entry()
        if entry is not None:
            self.launcher.set_autolaunch(entry, bool(on))
        self.refresh()

    def refresh(self):
        """The setting changed somewhere (this row, Settings, or "keep open" was switched off): show it."""
        sw = self.switch
        if sw is None:
            return
        on = self.current()
        try:
            if bool(sw.on) != on:
                sw.on, sw._pos = on, 1.0 if on else 0.0
                sw.draw()
        except tk.TclError:
            pass

    def _gone(self, event):
        if event.widget is self and self.launcher is not None:
            try:
                self.launcher.autolaunch_listeners.remove(self.refresh)
            except ValueError:
                pass
