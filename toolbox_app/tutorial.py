"""The "Build a tool" window: a short step-by-step tutorial on making your own tool for Toolbox.
The code examples are real: they are tested, and "Save starter tool" writes the first one to a file."""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from toolbox_app import dpi, system
from toolbox_app.core import open_folder

HELLO_CODE = '''"""My first Toolbox tool: asks for a name and says hello."""
import tkinter as tk

from toolbox_app.core import BaseTool, load_config, save_config


class HelloTool(BaseTool):
    TITLE = "Hello"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)        # gives you the "Back to menu" bar and the scrolling area self.body
        saved = load_config().get("hello", {})   # whatever this tool saved last time
        tk.Label(self.body, text="What is your name?", font=("Segoe UI", 12, "bold")).pack(
            anchor="w", padx=16, pady=(16, 4))
        self.name = tk.StringVar(value=saved.get("name", ""))
        tk.Entry(self.body, textvariable=self.name, width=30).pack(anchor="w", padx=16)
        tk.Button(self.body, text="Say hello", command=self.say_hello).pack(anchor="w", padx=16, pady=10)
        self.result = tk.Label(self.body, text="", anchor="w")
        self.result.pack(fill="x", padx=16)

    def say_hello(self):
        name = self.name.get().strip() or "stranger"
        save_config({"hello": {"name": name}})   # remembered next time Toolbox starts
        self.result.configure(text=f"Hello, {name}!")
'''

REGISTRY_CODE = '''# 1) at the top of toolbox_app/registry.py, with the other imports:
from toolbox_app.tools.hello import HelloTool

# 2) inside the TOOLS list, one new entry:
    {"name": "Hello", "short": "Hello", "cls": HelloTool,
     "desc": "Says hello. A small example of a tool you made yourself",
     "icon": "person", "colors": ("#6aa8ff", "#2f6fe4")},
'''

THREAD_CODE = '''import threading
import time
import tkinter as tk

from toolbox_app.core import BaseTool


class SlowTool(BaseTool):
    TITLE = "Slow job"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.label = tk.Label(self.body, text="Press Start")
        self.label.pack(padx=16, pady=16)
        tk.Button(self.body, text="Start", command=self.start).pack()
        self.start_polling()                      # needed: this is what delivers messages to handle_message

    def start(self):
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):                               # runs in the background - never touch widgets here
        for step in range(1, 6):
            if self.cancel.is_set():              # the person left the tool
                return
            time.sleep(1)
            self.post("progress", step)           # hand the result over to the main thread

    def handle_message(self, msg):                # runs in the main thread - safe to change widgets
        kind, value = msg
        if kind == "progress":
            self.label.configure(text=f"Step {value} of 5")
'''

RUN_CODE = '''python main.py                 # try it: your tool is in the menu
build.bat                      # builds the program (Toolbox.exe)
make_installer.bat             # builds the installer ("Toolbox Setup.exe")
'''

# (title, text, code, code file name)
PAGES = [
    ("What is a tool?",
     "Every tool in Toolbox is one small Python file in the folder  toolbox_app/tools/  with a class that builds the "
     "tool's screen. The menu is simply a list (in  toolbox_app/registry.py)  that points at those classes.\n\n"
     "So making a tool takes three steps:\n"
     "   1.  write the file,\n"
     "   2.  add one line to the list so it shows up in the menu,\n"
     "   3.  run Toolbox and try it.\n\n"
     "You only need to know a little Python and tkinter (the window toolkit). Toolbox gives you the Back button, the "
     "scrolling area, the colours (dark / light / your colour scheme), saving settings, and the rest for free.",
     None, None),
    ("Step 1: write the tool",
     "Create  toolbox_app/tools/hello.py  with this. The class extends  BaseTool; put everything you want on screen "
     "into  self.body  (it scrolls by itself when the window is small).\n\n"
     "load_config / save_config remember things between runs. Use your own key (here \"hello\") so tools never "
     "overwrite each other.",
     HELLO_CODE, "hello.py"),
    ("Step 2: show it in the menu",
     "Open  toolbox_app/registry.py  and add two things.\n\n"
     "name = the full name   |   short = the label under the icon   |   desc = the text on hover   |   "
     "icon = one of the built-in symbols (download, music, tag, slides, person, cube, mouse, keyboard, convert, mail, "
     "monitor, upscale, sftp, pdf, paint, gif, audio, soundboard) or the path of your own picture; leave it out and the tile shows the first "
     "letter   |   colors = the two gradient colours of the tile.\n\n"
     "Optional:  \"id\"  is the key that renames, pictures and favorites are saved under (it defaults to the name), and "
     "\"adult\": True  hides the tool unless \"Show 18+ tools\" is on.",
     REGISTRY_CODE, "registry_changes.txt"),
    ("Step 3: run it",
     "Start Toolbox from the folder with Python and open your new tool from the menu. Back to menu works already, and "
     "right-click on its tile lets you rename it, change its picture, favorite it, keep it open in the background, or "
     "put it on your desktop.\n\n"
     "When it works, build the program or the installer with the two .bat files.",
     RUN_CODE, "run.txt"),
    ("Doing slow work",
     "Never make the window wait: do slow things (downloads, big files, network) in a background thread. The thread "
     "must not touch any widget; it sends messages with  self.post(...)  and your  handle_message  shows them.\n\n"
     "self.cancel  is set when the person leaves the tool, so a long job can stop politely. Other helpers worth "
     "knowing: apply_theme_extras(pal) to paint your own canvases in the theme colours, and confirm_close() to ask "
     "about unsaved work before Toolbox quits.",
     THREAD_CODE, "slow_tool.py"),
    ("Make it yours",
     "That's all there is to it. A tool can be as small as a single button, and the quickest way to start is to copy "
     "the tool in  toolbox_app/tools/  that is closest to what you have in mind and change it step by step - they are "
     "all built the same way you just saw.\n\n"
     "Little things like the colours, the Back button and saving your settings are already taken care of, so you can "
     "spend your time on the part that makes your tool special.\n\n"
     "Is there something you'd love Toolbox to have but you don't want to build it yourself? Tell us with the "
     "Feedback button below - ideas are very welcome.",
     None, None),
]


def source_tools_folder():
    """The tools folder when Toolbox runs from its source files (None in the built program)."""
    if getattr(sys, "frozen", False):
        return None
    folder = Path(__file__).resolve().parent / "tools"
    return folder if folder.is_dir() else None


class TutorialWindow:
    """Paged window: Back / Next, a code box with Copy, and 'Save starter tool'."""

    def __init__(self, launcher):
        self.app = launcher
        root = launcher.root
        self.dlg = dlg = tk.Toplevel(root)
        dlg.title("Build your own tool")
        dlg.transient(root)
        dlg.resizable(True, True)
        self.index = 0
        outer = tk.Frame(dlg)
        outer.pack(fill="both", expand=True, padx=20, pady=16)
        self.step_label = tk.Label(outer, text="", font=("Segoe UI", 9), fg="#666666", anchor="w")
        self.step_label.pack(fill="x")
        self.title = tk.Label(outer, text="", font=("Segoe UI", 16, "bold"), anchor="w")
        self.title.pack(fill="x", pady=(2, 8))
        self.text = tk.Label(outer, text="", font=("Segoe UI", 10), anchor="nw", justify="left", wraplength=560)
        self.text.pack(fill="x")
        self.code_frame = tk.Frame(outer)
        self.code = tk.Text(self.code_frame, height=14, width=70, wrap="none", font=("Consolas", 10), padx=8, pady=6,
                            state="disabled", cursor="arrow")
        ysb = tk.Scrollbar(self.code_frame, orient="vertical", command=self.code.yview)
        xsb = tk.Scrollbar(self.code_frame, orient="horizontal", command=self.code.xview)
        self.code.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.code_frame.rowconfigure(0, weight=1)
        self.code_frame.columnconfigure(0, weight=1)
        self.code.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="we")
        self.code_tools = tk.Frame(outer)
        self.copy_btn = tk.Button(self.code_tools, text="Copy the code", command=self.copy_code)
        self.copy_btn.pack(side="left")
        self.save_btn = tk.Button(self.code_tools, text="Save starter tool…", command=self.save_code)
        self.save_btn.pack(side="left", padx=(8, 0))
        folder = source_tools_folder()
        self.folder_btn = tk.Button(self.code_tools, text="Open the tools folder",
                                    command=lambda: open_folder(str(folder)))
        if folder is not None:
            self.folder_btn.pack(side="left", padx=(8, 0))
        self.notice = tk.Label(self.code_tools, text="", fg="#666666")
        self.notice.pack(side="left", padx=10)
        # on the last page: the Feedback button right here, so nobody has to close this window to find it
        self.feedback_btn = tk.Button(outer, text="\U0001F4AC  Send feedback", font=("Segoe UI", 10, "bold"),
                                      padx=12, pady=4, command=self.app.open_feedback)
        nav = tk.Frame(outer)
        nav.pack(side="bottom", fill="x", pady=(14, 0))
        tk.Button(nav, text="Close", width=9, command=dlg.destroy).pack(side="right")
        self.next_btn = tk.Button(nav, text="Next  →", width=10, command=lambda: self.go(1))
        self.next_btn.pack(side="right", padx=(0, 8))
        self.back_btn = tk.Button(nav, text="←  Back", width=10, command=lambda: self.go(-1))
        self.back_btn.pack(side="right", padx=(0, 8))
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.bind("<Left>", lambda e: self.go(-1))
        dlg.bind("<Right>", lambda e: self.go(1))
        self.show()
        launcher.apply_theme(dlg)
        self._paint_code()
        dlg.update_idletasks()
        w, h = max(dpi.px(660), dlg.winfo_reqwidth()), max(dpi.px(560), dlg.winfo_reqheight())
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        w, h = min(w, sw - 60), min(h, sh - 120)
        x = root.winfo_rootx() + max(0, (root.winfo_width() - w) // 2)
        y = root.winfo_rooty() + 30
        dlg.geometry(f"{w}x{h}+{min(max(x, 0), max(0, sw - w - 10))}+{min(max(y, 0), max(0, sh - h - 70))}")
        dlg.minsize(min(dpi.px(560), w), min(dpi.px(420), h))

    def _paint_code(self):
        """The code box gets its own calm colours (and stays that way after a theme change)."""
        pal = self.app.pal
        try:
            self.code.configure(bg=pal["surface"], fg=pal["fg"], insertbackground=pal["fg"], relief="flat",
                                highlightthickness=1, highlightbackground=pal["border"])
        except tk.TclError:
            pass

    def go(self, step):
        new = self.index + step
        if 0 <= new < len(PAGES):
            self.index = new
            self.show()
        return "break"

    def show(self):
        title, text, code, _name = PAGES[self.index]
        self.step_label.configure(text=f"{self.index + 1} of {len(PAGES)}")
        self.title.configure(text=title)
        self.text.configure(text=text)
        self.code_frame.pack_forget()
        self.code_tools.pack_forget()
        self.feedback_btn.pack_forget()
        if self.index == len(PAGES) - 1:
            self.feedback_btn.pack(anchor="w", pady=(16, 0))
            self._read()
        if code:
            self.code.configure(state="normal")
            self.code.delete("1.0", "end")
            self.code.insert("1.0", code)
            self.code.configure(state="disabled")
            self.code_frame.pack(fill="both", expand=True, pady=(10, 0))
            self.code_tools.pack(fill="x", pady=(8, 0))
            self.save_btn.configure(text="Save starter tool…" if self.index == 1 else "Save this as a file…")
            self.notice.configure(text="")
        self.back_btn.configure(state="normal" if self.index > 0 else "disabled")
        last = self.index == len(PAGES) - 1
        self.next_btn.configure(state="disabled" if last else "normal")
        self.app.apply_theme(self.dlg)
        self._paint_code()

    def _read(self):
        """The last page was reached: the toolbar's Import button takes this tutorial button's place from now on."""
        if not system.get_setting("tutorial_read", False):
            system.set_setting("tutorial_read", True)
        try:
            self.app.update_import_button()
        except Exception:                                        # noqa: BLE001
            pass

    def current_code(self):
        return PAGES[self.index][2] or ""

    def copy_code(self):
        code = self.current_code()
        if not code:
            return
        self.dlg.clipboard_clear()
        self.dlg.clipboard_append(code)
        self.notice.configure(text="Copied.")

    def save_code(self):
        code, name = self.current_code(), PAGES[self.index][3]
        if not code:
            return
        start = source_tools_folder()
        path = filedialog.asksaveasfilename(parent=self.dlg, title="Save", initialfile=name or "my_tool.py",
                                            initialdir=str(start) if start and name and name.endswith(".py") else None)
        if not path:
            return
        try:
            Path(path).write_text(code, encoding="utf-8")
        except OSError as e:
            messagebox.showwarning("Build a tool", f"Couldn't save the file:\n{e}", parent=self.dlg)
            return
        self.notice.configure(text=f"Saved {Path(path).name}")
