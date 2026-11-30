"""The small window that opens when you double-click a .tbxlock file: a password, one tick box (move the locked
file to the Recycle Bin afterwards, or keep it) and an Unlock button. Nothing else of Toolbox opens."""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

from toolbox_app import lock_engine as le
from toolbox_app import dpi, theme
from toolbox_app.core import load_config, save_config

SETTINGS_KEY = "lockwindow"
UI = "Segoe UI"


def show_in_folder(path):
    """Open the folder with the file selected (Windows). Quietly does nothing anywhere else."""
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer.exe", "/select,", os.path.normpath(path)])
            return True
    except OSError:
        pass
    return False


class UnlockWindow:
    unlocker = staticmethod(le.unlock)                           # tests replace these
    remover = staticmethod(le.recycle_only)
    shower = staticmethod(show_in_folder)

    def __init__(self, root, path, on_done=None, palette=None):
        self.root = root
        self.path = os.path.abspath(path)
        self.on_done = on_done
        self.q = queue.Queue()
        self.working = False
        self.result = None
        self.closed = False
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        self.pw = tk.StringVar()
        self.remove = tk.BooleanVar(value=bool(cfg.get("remove", True)))
        root.title("Open a locked file")
        root.resizable(False, False)
        body = tk.Frame(root)
        body.pack(fill="both", expand=True, padx=22, pady=18)
        tk.Label(body, text="This file is locked", font=(UI, 13, "bold"), anchor="w").pack(fill="x")
        self.name_label = tk.Label(body, text=os.path.basename(self.path), anchor="w", justify="left", wraplength=360)
        self.name_label.pack(fill="x", pady=(4, 12))
        tk.Label(body, text="Password", anchor="w").pack(fill="x")
        self.entry = tk.Entry(body, textvariable=self.pw, show="•", width=36)
        self.entry.pack(fill="x", pady=(2, 10))
        self.remove_box = tk.Checkbutton(body, text="Move the locked (.tbxlock) file to the Recycle Bin afterwards",
                                         variable=self.remove, anchor="w", justify="left", wraplength=340)
        self.remove_box.pack(fill="x")
        self.bar = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.bar.pack(fill="x", pady=(12, 0))
        self.status = tk.Label(body, text="", anchor="w", justify="left", wraplength=360)
        self.status.pack(fill="x", pady=(8, 0))
        row = tk.Frame(body)
        row.pack(fill="x", pady=(12, 0))
        self.go = tk.Button(row, text="Unlock", width=12, font=(UI, 10, "bold"), command=self.unlock)
        self.go.pack(side="left")
        self.show_btn = tk.Button(row, text="Show the file", command=self.show)
        self.close_btn = tk.Button(row, text="Close", width=10, command=self.close)
        self.close_btn.pack(side="right")
        root.bind("<Return>", lambda e: self.unlock())
        root.bind("<Escape>", lambda e: self.close())
        root.protocol("WM_DELETE_WINDOW", self.close)
        if palette is not False:
            theme.apply_theme_tree(root, palette or theme.PALETTES["dark"])
        if not os.path.isfile(self.path):
            self.say("That locked file could not be found.", True)
            self.go.config(state="disabled")
            self.entry.config(state="disabled")
        self.center()
        self.entry.focus_set()
        self._job = root.after(60, self.poll)

    def center(self):
        r = self.root
        r.update_idletasks()
        w, h = r.winfo_reqwidth(), r.winfo_reqheight()
        x = (r.winfo_screenwidth() - w) // 2
        y = (r.winfo_screenheight() - h) // 3
        r.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else self.name_label.cget("fg"))

    def poll(self):
        if self.closed:
            return
        try:
            while True:
                kind, *data = self.q.get_nowait()
                if kind == "progress":
                    done, total = data
                    self.bar.config(value=100 * done / total if total else 0)
                elif kind == "done":
                    self.finished(*data)
        except queue.Empty:
            pass
        self._job = self.root.after(60, self.poll)

    def unlock(self):
        if self.working or self.result is not None:
            return False
        password = self.pw.get()
        if not password:
            self.say("Type the password first.", True)
            return False
        remove = bool(self.remove.get())
        self.save()
        self.working = True
        self.go.config(state="disabled")
        self.entry.config(state="disabled")
        self.remove_box.config(state="disabled")
        self.bar.config(value=0)
        self.say("Unlocking...")
        cls = type(self)
        path = self.path

        def work():
            try:
                result = cls.unlocker(path, password, remover=cls.remover if remove else None,
                                      progress=lambda d, t: self.q.put(("progress", d, t)))
                self.q.put(("done", result, None))
            except BaseException as exc:                         # noqa: BLE001
                self.q.put(("done", None, exc))

        threading.Thread(target=work, daemon=True).start()
        return True

    def finished(self, result, error):
        self.working = False
        self.bar.config(value=0)
        if error is not None:
            self.go.config(state="normal")
            self.entry.config(state="normal")
            self.remove_box.config(state="normal")
            if isinstance(error, le.WrongPassword):
                self.say("That password does not match. Try again.", True)
                self.entry.focus_set()
                self.entry.select_range(0, "end")
            elif isinstance(error, le.LockError):
                self.say(str(error) or "That did not work.", True)
            else:
                self.say("That did not work. Nothing was changed.", True)
            return
        self.result = result
        self.pw.set("")
        text = "Opened: " + result["output"]
        if self.remove.get():
            text += ("\nThe locked file was moved to the Recycle Bin." if result["removed"]
                     else "\n" + (result["kept_reason"] or "The locked file was kept."))
        self.say(text)
        self.go.pack_forget()
        self.show_btn.pack(side="left")
        self.bar.config(value=100)
        if self.on_done:
            self.on_done(result)

    def show(self):
        if self.result:
            type(self).shower(self.result["output"])
            self.close()

    def save(self):
        try:
            old = load_config().get(SETTINGS_KEY, {})
            old = dict(old) if isinstance(old, dict) else {}
            old["remove"] = bool(self.remove.get())
            save_config({SETTINGS_KEY: old})
        except Exception:                                        # noqa: BLE001
            pass

    def close(self):
        if self.working:
            return False                                         # never walk away from a half-finished unlock
        self.closed = True
        self.save()
        try:
            self.root.after_cancel(self._job)
        except (tk.TclError, AttributeError, ValueError):
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        return True


class LockFileWindow:
    """The small window for right-click > Lock with password: choose a password (twice), one tick box (move the
    original to the Recycle Bin once the locked copy is checked) and a Lock button. Nothing else of Toolbox opens."""
    locker = staticmethod(le.lock)                               # tests replace these
    remover = staticmethod(le.recycle_only)
    shower = staticmethod(show_in_folder)
    confirm = staticmethod(lambda title, text, parent: __import__("tkinter.messagebox", fromlist=["x"]).askyesno(
        title, text, parent=parent, icon="warning"))

    def __init__(self, root, path, on_done=None, palette=None):
        self.root = root
        self.path = os.path.abspath(path)
        self.on_done = on_done
        self.q = queue.Queue()
        self.working = False
        self.result = None
        self.closed = False
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        self.pw, self.pw2 = tk.StringVar(), tk.StringVar()
        self.show_pw = tk.BooleanVar(value=False)
        self.remove = tk.BooleanVar(value=bool(cfg.get("lock_remove", False)))
        is_dir = os.path.isdir(self.path)
        root.title("Lock with password")
        root.resizable(False, False)
        body = tk.Frame(root)
        body.pack(fill="both", expand=True, padx=22, pady=18)
        tk.Label(body, text="Lock this " + ("folder" if is_dir else "file"), font=(UI, 13, "bold"), anchor="w").pack(fill="x")
        self.name_label = tk.Label(body, text=os.path.basename(self.path.rstrip("\\/")) or self.path, anchor="w",
                                   justify="left", wraplength=360)
        self.name_label.pack(fill="x", pady=(4, 12))
        tk.Label(body, text="Password", anchor="w").pack(fill="x")
        self.entry = tk.Entry(body, textvariable=self.pw, show="\u2022", width=36)
        self.entry.pack(fill="x", pady=(2, 4))
        self.meter = ttk.Progressbar(body, mode="determinate", maximum=4)
        self.meter.pack(fill="x")
        self.strength_label = tk.Label(body, text="", anchor="w", font=(UI, 8))
        self.strength_label.pack(fill="x", pady=(0, 6))
        tk.Label(body, text="Type it again", anchor="w").pack(fill="x")
        self.entry2 = tk.Entry(body, textvariable=self.pw2, show="\u2022", width=36)
        self.entry2.pack(fill="x", pady=(2, 6))
        tk.Checkbutton(body, text="Show the password", variable=self.show_pw, command=self._show, anchor="w").pack(fill="x")
        self.remove_box = tk.Checkbutton(body, text="Move the original to the Recycle Bin once the locked file is checked",
                                         variable=self.remove, anchor="w", justify="left", wraplength=340)
        self.remove_box.pack(fill="x")
        self.bar = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.bar.pack(fill="x", pady=(12, 0))
        self.status = tk.Label(body, text="Without the password the locked file can't be opened. There is no way to "
                                          "get it back.", anchor="w", justify="left", wraplength=360)
        self.status.pack(fill="x", pady=(8, 0))
        row = tk.Frame(body)
        row.pack(fill="x", pady=(12, 0))
        self.go = tk.Button(row, text="Lock", width=12, font=(UI, 10, "bold"), command=self.lock)
        self.go.pack(side="left")
        self.show_btn = tk.Button(row, text="Show the locked file", command=self.show)
        self.close_btn = tk.Button(row, text="Close", width=10, command=self.close)
        self.close_btn.pack(side="right")
        self.pw.trace_add("write", lambda *a: self._strength())
        root.bind("<Return>", lambda e: self.lock())
        root.bind("<Escape>", lambda e: self.close())
        root.protocol("WM_DELETE_WINDOW", self.close)
        if palette is not False:
            theme.apply_theme_tree(root, palette or theme.PALETTES["dark"])
        if not os.path.exists(self.path):
            self.say("That file or folder could not be found.", True)
            self.go.config(state="disabled")
        elif self.path.lower().endswith(le.EXT):
            self.say("That one is already locked.", True)
            self.go.config(state="disabled")
        UnlockWindow.center(self)
        self.entry.focus_set()
        self._job = root.after(60, self.poll)

    STRENGTH = ("", "Weak", "Okay", "Good", "Strong")

    def _strength(self):
        s = le.password_strength(self.pw.get())
        self.meter.config(value=s)
        self.strength_label.config(text=self.STRENGTH[s])

    def _show(self):
        ch = "" if self.show_pw.get() else "\u2022"
        self.entry.config(show=ch)
        self.entry2.config(show=ch)

    say = UnlockWindow.say
    poll = UnlockWindow.poll

    def lock(self):
        if self.working or self.result is not None or str(self.go.cget("state")) == "disabled":
            return False
        try:
            le.check_password(self.pw.get(), self.pw2.get())
        except le.LockError as e:
            self.say(str(e), True)
            return False
        remove = bool(self.remove.get())
        cls = type(self)
        if remove and not cls.confirm("Lock", "The original will be moved to the Recycle Bin once the locked copy has "
                                              "been checked.\n\nRemember: without the password the locked file can't be "
                                              "opened. Go on?", self.root):
            return False
        self.save()
        password, path = self.pw.get(), self.path
        self.working = True
        for w in (self.go, self.entry, self.entry2, self.remove_box):
            w.config(state="disabled")
        self.bar.config(value=0)
        self.say("Locking...")

        def work():
            try:
                result = cls.locker(path, password, remover=cls.remover if remove else None,
                                    progress=lambda d, t: self.q.put(("progress", d, t)))
                self.q.put(("done", result, None))
            except BaseException as exc:                         # noqa: BLE001
                self.q.put(("done", None, exc))

        threading.Thread(target=work, daemon=True).start()
        return True

    def finished(self, result, error):
        self.working = False
        self.bar.config(value=0)
        if error is not None:
            for w in (self.go, self.entry, self.entry2, self.remove_box):
                w.config(state="normal")
            self.say(str(error) if isinstance(error, le.LockError) and str(error) else
                     "That did not work. Nothing was changed.", True)
            return
        self.result = result
        self.pw.set("")
        self.pw2.set("")
        text = "Locked: " + result["output"]
        if self.remove.get():
            text += ("\nThe original was moved to the Recycle Bin." if result["removed"]
                     else "\n" + (result["kept_reason"] or "The original was kept."))
        self.say(text)
        self.go.pack_forget()
        self.show_btn.pack(side="left")
        self.bar.config(value=100)
        if self.on_done:
            self.on_done(result)

    def show(self):
        if self.result:
            type(self).shower(self.result["output"])
            self.close()

    def save(self):
        try:
            old = load_config().get(SETTINGS_KEY, {})
            old = dict(old) if isinstance(old, dict) else {}
            old["lock_remove"] = bool(self.remove.get())
            save_config({SETTINGS_KEY: old})
        except Exception:                                        # noqa: BLE001
            pass

    close = UnlockWindow.close


def _make_root():
    cfg = load_config()
    mode = cfg.get("theme", "dark")
    try:
        pal = theme.build_palette(mode if mode in ("dark", "light") else "dark")
    except Exception:                                            # noqa: BLE001
        pal = theme.PALETTES["dark"]
    dpi.enable(dpi.setting_on(cfg))
    root = tk.Tk()
    dpi.apply(root)
    try:
        from toolbox_app.launcher import set_window_icon
        set_window_icon(root)
    except Exception:                                            # noqa: BLE001
        pass
    root.configure(bg=pal["bg"])
    try:
        theme.configure_ttk(ttk.Style(root), root, pal)
    except Exception:                                            # noqa: BLE001
        pass
    return root, pal


def run_lock(path):
    """Show the lock window for one file or folder and wait until it is closed (right-click > Lock with password)."""
    root, pal = _make_root()
    LockFileWindow(root, path, palette=pal)
    root.mainloop()


def run(path):
    """Show the window for one file and wait until it is closed (used when a .tbxlock file is double-clicked)."""
    cfg = load_config()
    mode = cfg.get("theme", "dark")
    try:
        pal = theme.build_palette(mode if mode in ("dark", "light") else "dark")
    except Exception:                                            # noqa: BLE001
        pal = theme.PALETTES["dark"]
    dpi.enable(dpi.setting_on(cfg))
    root = tk.Tk()
    dpi.apply(root)
    try:
        from toolbox_app.launcher import set_window_icon
        set_window_icon(root)
    except Exception:                                            # noqa: BLE001
        pass
    root.configure(bg=pal["bg"])
    try:
        theme.configure_ttk(ttk.Style(root), root, pal)
    except Exception:                                            # noqa: BLE001
        pass
    UnlockWindow(root, path, palette=pal)
    root.mainloop()
