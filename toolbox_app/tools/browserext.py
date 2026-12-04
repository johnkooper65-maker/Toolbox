"""Browser extension: adds Toolbox to the browser (your tools, download the video you are watching, a volume slider for the page)."""
import os
import subprocess
import tkinter as tk
from tkinter import messagebox, ttk

from toolbox_app import extbridge, extfiles, system, theme
from toolbox_app.core import DATA_DIR, BaseTool

FOLDER = DATA_DIR / "browser-extension"


def open_folder(path):
    try:
        if os.name == "nt":
            os.startfile(str(path))                                   # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except OSError:
        return False


class BrowserExtensionTool(BaseTool):
    TITLE = "Browser extension"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        body = self.body
        top = tk.Frame(body)
        top._card = True
        top.pack(fill="x", padx=10, pady=(8, 0))
        inner = tk.Frame(top)
        inner.pack(fill="x", padx=14, pady=10)
        tk.Label(inner, text="Toolbox in your browser", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        self.intro = tk.Label(inner, anchor="w", justify="left", wraplength=640,
                              text="The extension puts your Toolbox tools in a popup, can download the video you are watching "
                                   "(MP4 or MP3) and has a volume slider for the page you are on (up to 600%). It talks to Toolbox on this PC "
                                   "only: nothing leaves your computer, and only an extension you paired with a code can use it. With 18+ on it can also hand "
                                   "your LoversLab login (captcha and 2-step included) to the Mod manager.")
        self.intro.pack(fill="x", pady=(2, 8))
        self.on_var = tk.BooleanVar(value=bool(system.get_setting("ext_enabled", False)))
        tk.Checkbutton(inner, text="Let the browser extension talk to Toolbox", variable=self.on_var, command=self.toggled).pack(anchor="w")
        row = tk.Frame(inner)
        row.pack(fill="x", pady=(6, 0))
        tk.Button(row, text="Show pairing code", command=self.show_code).pack(side="left")
        self.code_label = tk.Label(row, text="", font=("Consolas", 16, "bold"))
        self.code_label.pack(side="left", padx=12)
        self.copy_btn = tk.Button(row, text="Copy code", command=self.copy_code)
        self.left_label = tk.Label(row, text="", fg="#888888")
        row2 = tk.Frame(inner)
        row2.pack(fill="x", pady=(6, 0))
        tk.Button(row2, text="Show connection log", command=self.show_log).pack(side="left")
        tk.Button(row2, text="Forget paired browsers", command=self.forget).pack(side="left", padx=6)
        self.status = tk.Label(inner, anchor="w", justify="left", wraplength=640)
        self.status.pack(fill="x", pady=(6, 0))

        card = tk.Frame(body)
        card._card = True
        card.pack(fill="both", expand=True, padx=10, pady=10)
        ci = tk.Frame(card)
        ci.pack(fill="both", expand=True, padx=14, pady=10)
        tk.Label(ci, text="Add it to a browser", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(ci, anchor="w", justify="left", wraplength=640,
                 text="Install does it with one press in Brave, Edge, Opera, Opera GX and Vivaldi (close the browser first; Toolbox starts it "
                      "with the extension and pairs it). Chrome (version 137 and later) and Firefox, Floorp and LibreWolf do not let a "
                      "program add an extension, so there you get the two short steps that are left.").pack(fill="x", pady=(2, 6))
        self.list = tk.Frame(ci)
        self.list.pack(fill="x")
        self.steps = tk.Text(ci, height=11, wrap="word", relief="flat", padx=8, pady=6)
        self.steps.pack(fill="both", expand=True, pady=(8, 0))
        self.steps.configure(state="disabled")
        bottom = tk.Frame(ci)
        bottom.pack(fill="x", pady=(6, 0))
        tk.Button(bottom, text="Open the extension folder", command=self.open_ext_folder).pack(side="left")
        tk.Button(bottom, text="Copy path (Firefox)", command=lambda: self.copy_path("firefox")).pack(side="left", padx=6)
        tk.Button(bottom, text="Copy path (Chrome, Edge...)", command=lambda: self.copy_path("chrome")).pack(side="left")
        tk.Button(bottom, text="Refresh the browser list", command=self.fill_browsers).pack(side="left", padx=6)
        self.fill_browsers()
        self.refresh_status()
        self.start_polling()
        self._poll()
        self.apply_theme_extras(theme.LAST_PAL)

    # ---- the switch
    def bridge(self):
        return extbridge.CURRENT

    def toggled(self):
        b = self.bridge()
        system.set_setting("ext_enabled", bool(self.on_var.get()))
        if b is None:
            self.say("Toolbox can't start the extension server in this window.")
        elif self.on_var.get():
            if not b.start():
                self.on_var.set(False)
                system.set_setting("ext_enabled", False)
                self.say("Toolbox could not open its local port (47615-47619). Close the program that uses them and try again.")
            elif b.refresh_snapshot:
                b.refresh_snapshot()
        else:
            b.stop()
        self.refresh_status()

    def say(self, text):
        self.status.configure(text=text)

    def refresh_status(self):
        b = self.bridge()
        if b is None or not b.running:
            self.status.configure(text="Off. Switch it on, then add the extension to your browser below.")
        elif b.connected():
            self.status.configure(text="On - your browser is connected.")
        elif b.paired():
            self.status.configure(text="On and paired. Open the extension in your browser to connect.")
        else:
            self.status.configure(text="On. Not paired yet: add the extension below, press \"Show pairing code\" and type the code in the extension.")

    def _poll(self):
        try:
            self.refresh_status()
            b = self.bridge()
            if b is not None and self.code_label.cget("text"):
                left = int(b.pair_until - __import__("time").time())
                if left <= 0:
                    self.code_label.configure(text="")
                    self.copy_btn.pack_forget()
                    self.left_label.pack_forget()
                else:
                    self.left_label.configure(text=f"valid for {left // 60}:{left % 60:02d}")
            self.after(2000, self._poll)
        except tk.TclError:
            pass

    def show_code(self):
        b = self.bridge()
        if b is None or not b.running:
            self.say("Switch on \"Let the browser extension talk to Toolbox\" first.")
            return
        self.code_label.configure(text=b.new_pair_code())
        self.copy_btn.configure(text="Copy code")
        self.copy_btn.pack(side="left")
        self.left_label.pack(side="left", padx=8)
        self._poll_now()

    def _poll_now(self):
        b = self.bridge()
        if b is not None:
            left = int(b.pair_until - __import__("time").time())
            self.left_label.configure(text=f"valid for {max(0, left) // 60}:{max(0, left) % 60:02d}")

    def copy_code(self):
        code = self.code_label.cget("text")
        if not code:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(code)
            self.update()
            self.copy_btn.configure(text="Copied")
        except tk.TclError:
            self.copy_btn.configure(text="Could not copy")

    def show_log(self):
        b = self.bridge()
        lines = b.recent() if b is not None else []
        messagebox.showinfo("Connection log", "\n".join(lines[-15:]) if lines else
                            "Nothing has reached Toolbox yet. If the extension says it cannot connect, the browser is not getting "
                            "through to Toolbox (is the switch above on?).", parent=self)
    def forget(self):
        b = self.bridge()
        if b is not None and messagebox.askyesno("Forget browsers", "Every paired browser has to be paired again. Continue?", parent=self):
            b.forget()
            self.refresh_status()

    # ---- the browsers
    def fill_browsers(self):
        for w in self.list.winfo_children():
            w.destroy()
        found = extfiles.find_browsers()
        if not found:
            tk.Label(self.list, anchor="w", text="No browser was found in the usual places. Use \"Open the extension folder\" and "
                                                 "load it by hand.").pack(fill="x")
        for name, family, page, exe in found:
            row = tk.Frame(self.list)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=name, width=16, anchor="w").pack(side="left")
            tk.Button(row, text=f"Install in {name}", command=lambda n=name, f=family, p=page, e=exe: self.auto_install(n, f, p, e)).pack(side="left")
            tk.Button(row, text="Show the steps", command=lambda n=name, f=family, p=page, e=exe: self.add_to(n, f, p, e)).pack(side="left", padx=6)
            tk.Button(row, text=f"Close {name}", command=lambda n=name, e=exe: self.close_browser(n, e)).pack(side="left")
            tk.Button(row, text="Copy path", command=lambda n=name, f=family: self.copy_path(f, n)).pack(side="left", padx=6)
        theme.apply_theme_tree(self.list, theme.LAST_PAL)

    def close_browser(self, name, exe):
        """Kill the browser (all of its programs, also the ones left in the tray) so the extension can be installed: a browser that is
        already open ignores the switch that loads the extension."""
        pids = extfiles.browser_pids(exe)
        if pids is None:
            self.set_steps(f"Toolbox cannot look at the programs of this PC, so it cannot close {name}. Close it yourself (also in the tray next to the clock).")
            return
        if not pids:
            self.set_steps(f"{name} is not running.")
            return
        if not messagebox.askyesno(f"Close {name}", f"{name} will be closed right now, with all its windows. Pages that are open are "
                                   "lost (it asks for them back when it starts again, as after a crash), and a form you have not sent "
                                   f"is lost. Close {name}?", parent=self):
            return
        n = extfiles.kill_browser(exe)
        if n is None:
            self.set_steps(f"{name} could not be closed. Close it yourself (also in the tray next to the clock).")
        elif extfiles.browser_pids(exe):
            self.set_steps(f"{name} is still running ({len(extfiles.browser_pids(exe))} programs). Close it yourself, then press Install again.")
        else:
            self.set_steps(f"{name} was closed. Press \"Install in {name}\" now.")

    def pair_code(self):
        """Switch the server on if needed and make a code that stays valid for 15 minutes (written next to the extension)."""
        b = self.bridge()
        if b is None:
            return None
        if not b.running:
            self.on_var.set(True)
            self.toggled()
        return b.new_pair_code(900) if b.running else None

    def auto_install(self, name, family, page, exe):
        """One button: Chromium browsers that still have --load-extension get the extension loaded by starting the browser with
        it (Chrome 137+ and Firefox do not allow this, so those get the short steps instead)."""
        if name not in extfiles.FLAG_BROWSERS:
            self.add_to(name, family, page, exe)
            why = ("Chrome removed the way to load an extension from outside (in version 137), and Firefox only keeps an add-on from "
                   "outside until it is closed. Neither can be done by a program. ")
            self.set_steps(why + "These are the steps that are left:\n\n" + self.steps.get("1.0", "end"))
            return
        if extfiles.browser_running(exe):
            self.set_steps(f"{name} is open. Close it completely (also in the tray next to the clock; the button \"Close {name}\" does that) "
                           "and press the button again: a browser that is already running ignores the load switch.")
            return
        folder = extfiles.build(FOLDER / family, family, self.pair_code())
        try:
            import subprocess
            subprocess.Popen(extfiles.launch_args(exe, folder, page))
        except OSError:
            self.set_steps(f"{name} could not be started. Use \"Show the steps\".")
            return
        link = os.path.join(os.path.expanduser("~"), "Desktop", f"{name} with Toolbox helper.lnk")
        made = extfiles.make_shortcut(link, exe, folder)
        self.set_steps(f"{name} was started with the Toolbox helper loaded. Click the puzzle-piece icon and pin it; it pairs itself.\n\n"
                       "A browser only keeps an extension loaded this way when it is started with it, so "
                       + (f"use the shortcut \"{name} with Toolbox helper\" that was put on your Desktop to open {name}." if made else
                          "start it again the same way next time (the Install button does that)."))

    def add_to(self, name, family, page, exe):
        folder = extfiles.build(FOLDER / family, family, self.pair_code())
        extfiles.build_zip(FOLDER / ("toolbox-helper-firefox.xpi" if family == "firefox" else "toolbox-helper-chrome.zip"), family)
        try:
            self.clipboard_clear()
            self.clipboard_append(str(folder))
        except tk.TclError:
            pass
        try:
            subprocess.Popen([exe, page])
            opened = True
        except OSError:
            opened = False
        text = extfiles.STEPS[family].format(folder=folder)
        if not opened:
            text = f"{name} could not be started. Open its extensions page yourself ({page}).\n\n" + text
        self.set_steps(f"For {name}:\n\n" + text)

    def extension_path(self, family):
        """Where the extension of this kind of browser is saved: the manifest.json for Firefox-type browsers (their 'Load Temporary
        Add-on' window asks for that file), the folder for Chrome-type ones ('Load unpacked' asks for the folder). The files are
        written there first, so the path always exists."""
        fam = "firefox" if family == "firefox" else "chrome"
        folder = extfiles.build(FOLDER / fam, fam, self.pair_code())
        return str(folder / "manifest.json") if fam == "firefox" else str(folder)

    def copy_path(self, family, name=None):
        """Put the path of the saved extension on the clipboard, to paste into the browser's file window when loading it as a
        temporary add-on (Firefox: about:debugging > This Firefox > Load Temporary Add-on; Chrome: chrome://extensions > Load unpacked)."""
        path = self.extension_path(family)
        try:
            self.clipboard_clear()
            self.clipboard_append(path)
            self.update()
        except tk.TclError:
            pass
        where = ("In the file window that opens after Load Temporary Add-on, paste it into the file name box."
                 if family == "firefox" else "After Load unpacked, paste it into the folder box of the window that opens.")
        self.set_steps(f"{'Path of the ' + name + ' extension' if name else 'Path of the extension'} copied:\n\n{path}\n\n{where}")
        return path

    def set_steps(self, text):
        self.steps.configure(state="normal")
        self.steps.delete("1.0", "end")
        self.steps.insert("1.0", text)
        self.steps.configure(state="disabled")

    def open_ext_folder(self):
        for fam in ("chrome", "firefox"):
            extfiles.build(FOLDER / fam, fam)
        extfiles.build_zip(FOLDER / "toolbox-helper-firefox.xpi", "firefox")
        open_folder(FOLDER)

    def apply_theme_extras(self, pal):
        self.steps.configure(bg=pal["surface"], fg=pal["fg"], insertbackground=pal["fg"])
        self.code_label.configure(fg=pal.get("accent", pal["fg"]))
