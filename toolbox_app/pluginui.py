"""The screens of the plugin loader: the tool that wraps a plugin (and asks before the first run), the window that lists the
plugins, and the panel the "Import new tools" button opens. The logic is in plugin_engine.py."""
import tkinter as tk
from functools import partial
from tkinter import filedialog, messagebox, ttk

from toolbox_app import dpi, plugin_engine as pe, theme
from toolbox_app.core import BaseTool, log_error, open_folder

STATUS_TEXT = {"trusted": "Allowed", "new": "Not allowed yet", "changed": "Changed - asks again"}


# =============================================================================================== the wrapper tool
class PluginHost(BaseTool):
    """The tool a plugin's tile opens. It shows the first-run warning (with the file's hash) until the person allows the
    plugin, then runs the plugin's own tool inside itself. A plugin that fails to load or to start shows why, here."""

    def __init__(self, parent, on_back, plugin):
        self.plugin = plugin
        self.TITLE = plugin.name
        super().__init__(parent, on_back)
        self.inner = None
        self.scroller.pack_forget()
        self.card = tk.Frame(self)
        self.card.pack(fill="both", expand=True, padx=16, pady=12)
        if not pe.enabled():
            self._note("Plugins are switched off", "Plugins are switched off in Settings > Content, so this one is not run.")
        else:
            state = pe.status(plugin)
            if state == "trusted":
                self.start_plugin()
            else:
                self.show_warning(state)

    # -- the warning
    def _clear(self):
        for w in self.card.winfo_children():
            w.destroy()

    def _note(self, title, text):
        self._clear()
        tk.Label(self.card, text=title, font=("Segoe UI", 14, "bold"), anchor="w").pack(fill="x")
        tk.Label(self.card, text=text, anchor="w", justify="left", wraplength=620).pack(fill="x", pady=(8, 0))
        self._retheme()

    def show_warning(self, state="new"):
        p = self.plugin
        self._clear()
        c = self.card
        tk.Label(c, text="Run this plugin?", font=("Segoe UI", 15, "bold"), anchor="w").pack(fill="x")
        if state == "changed":
            tk.Label(c, text="This plugin's file is not the one you allowed before. Check it again.", fg="#d97706",
                     anchor="w", justify="left", wraplength=620).pack(fill="x", pady=(4, 0))
        info = tk.Frame(c)
        info.pack(fill="x", pady=(10, 0))
        rows = [("Name", p.name), ("Version", p.version), ("Made by", p.author or "not said"), ("File", p.py_path.name),
                ("What it says it does", p.desc)]
        for i, (k, v) in enumerate(rows):
            tk.Label(info, text=k, fg="#888888", anchor="w").grid(row=i, column=0, sticky="nw", padx=(0, 14), pady=1)
            tk.Label(info, text=v, anchor="w", justify="left", wraplength=480).grid(row=i, column=1, sticky="w", pady=1)
        tk.Label(c, text="Fingerprint of the file (SHA-256)", fg="#888888", anchor="w").pack(fill="x", pady=(10, 0))
        try:
            digest = p.digest()
        except OSError:
            digest = "(the file could not be read)"
        self.hash_box = tk.Entry(c, font=("Consolas", 9))
        self.hash_box.insert(0, digest)
        self.hash_box.configure(state="readonly")
        self.hash_box.pack(fill="x", pady=(2, 0))
        tk.Label(c, text=pe.RISK_TEXT, anchor="w", justify="left", wraplength=620).pack(fill="x", pady=(12, 0))
        row = tk.Frame(c)
        row.pack(fill="x", pady=(14, 0))
        self.allow_btn = tk.Button(row, text="Allow and run", font=("Segoe UI", 10, "bold"), padx=12, pady=3, command=self.allow)
        self.allow_btn.pack(side="left")
        self.deny_btn = tk.Button(row, text="Don't run it", padx=12, pady=3, command=self.go_back)
        self.deny_btn.pack(side="left", padx=8)
        self.code_btn = tk.Button(row, text="Show the code", padx=12, pady=3, command=self.show_code)
        self.code_btn.pack(side="left")
        self._retheme()

    def show_code(self):
        try:
            text = self.plugin.py_path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            messagebox.showwarning("Plugin", f"The file could not be read:\n{e}", parent=self)
            return
        win = tk.Toplevel(self.winfo_toplevel())
        win.title(self.plugin.py_path.name)
        box = tk.Text(win, width=100, height=34, font=("Consolas", 10), wrap="none")
        sb = tk.Scrollbar(win, command=box.yview)
        box.configure(yscrollcommand=sb.set)
        box.insert("1.0", text)
        box.configure(state="disabled")
        sb.pack(side="right", fill="y")
        box.pack(fill="both", expand=True)
        self.code_window = win
        self._retheme(win)

    def allow(self):
        try:
            pe.trust(self.plugin)
        except OSError as e:
            messagebox.showwarning("Plugin", f"Your choice could not be saved:\n{e}", parent=self)
            return
        self.start_plugin()

    # -- running it
    def start_plugin(self):
        p = self.plugin
        try:
            cls = pe.load_class(p, expected=pe.trusted_digest(p))
            inner = cls(self, self.go_back)
        except pe.PluginError as e:
            self._note("This plugin could not be started", str(e))
            return
        except Exception:                                          # noqa: BLE001 - a plugin must never take Toolbox down
            log_error()
            self._note("This plugin could not be started", "It stopped with an error while starting:\n\n" + pe._short_trace())
            return
        self._clear()
        self.card.pack_forget()
        self.inner = inner
        try:
            inner.top_bar.pack_forget()                           # this window has the Back button already
        except Exception:                                         # noqa: BLE001
            pass
        inner.pack(fill="both", expand=True)
        self._retheme()

    def _retheme(self, widget=None):
        if theme.LAST_PAL:
            try:
                theme.apply_theme_tree(widget or self.card, theme.LAST_PAL)
            except tk.TclError:
                pass

    # -- what the launcher asks every tool: handed on to the plugin
    def _call(self, name, *args, default=None):
        fn = getattr(self.inner, name, None) if self.inner is not None else None
        if fn is None:
            return default
        try:
            return fn(*args)
        except Exception:                                         # noqa: BLE001
            log_error()
            return default

    def is_working(self):
        return bool(self._call("is_working", default=False)) or super().is_working()

    def needs_saving(self):
        return bool(self._call("needs_saving", default=False))

    def save_for_close(self):
        return bool(self._call("save_for_close", default=True))

    def confirm_close(self):
        return bool(self._call("confirm_close", default=True))

    def open_file(self, path):
        return bool(self._call("open_file", path, default=False))

    def apply_theme_extras(self, pal):
        self._call("apply_theme_extras", pal)

    def stop_work(self):
        self._call("stop_work")
        super().stop_work()

    def go_back(self):
        if self.inner is not None and not self.keep_alive and not self.confirm_close():
            return
        super().go_back()

    def destroy(self):
        try:
            if self.inner is not None:
                self.inner.stop_work()
        except Exception:                                         # noqa: BLE001
            pass
        super().destroy()


def factory(plugin):
    """What goes in a plugin entry's "cls": builds the wrapper for that plugin."""
    return partial(_make, plugin)


def _make(plugin, parent, on_back):
    return PluginHost(parent, on_back, plugin)


# =============================================================================================== the list of plugins
class PluginsWindow(tk.Toplevel):
    """Settings for plugins: what is installed, whether each one is allowed, import / export, remove."""

    ask_open = staticmethod(filedialog.askopenfilename)
    ask_save = staticmethod(filedialog.asksaveasfilename)

    def __init__(self, host):
        super().__init__(host.root)
        self.host = host
        self.title("Plugins")
        self.transient(host.root)
        self.rows = {}
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=16, pady=14)
        tk.Label(body, text="Plugins", font=("Segoe UI", 14, "bold"), anchor="w").pack(fill="x")
        self.switch_note = tk.Label(body, text="", anchor="w", justify="left", wraplength=560, fg="#d97706")
        self.switch_note.pack(fill="x")
        tk.Label(body, text="A plugin is a Python file plus a small manifest in the plugins folder. Each one asks once before it runs.",
                 fg="#888888", anchor="w", justify="left", wraplength=560).pack(fill="x", pady=(2, 8))
        cols = ("name", "version", "author", "state", "hash")
        self.tree = ttk.Treeview(body, columns=cols, show="headings", height=8, selectmode="browse")
        for col, text, w in (("name", "Name", 170), ("version", "Version", 60), ("author", "Made by", 110),
                             ("state", "State", 130), ("hash", "Fingerprint", 130)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=dpi.px(w), anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.problem_label = tk.Label(body, text="", anchor="w", justify="left", wraplength=560, fg="#d97706")
        self.problem_label.pack(fill="x", pady=(6, 0))
        row = tk.Frame(body)
        row.pack(fill="x", pady=(10, 0))
        self.btn_import = tk.Button(row, text="Import a plugin file...", command=self.import_file)
        self.btn_import.pack(side="left")
        self.btn_export = tk.Button(row, text="Export as one file...", command=self.export_selected)
        self.btn_export.pack(side="left", padx=6)
        self.btn_forget = tk.Button(row, text="Ask again next time", command=self.forget_trust)
        self.btn_forget.pack(side="left")
        self.btn_remove = tk.Button(row, text="Remove", command=self.remove_selected)
        self.btn_remove.pack(side="left", padx=6)
        row2 = tk.Frame(body)
        row2.pack(fill="x", pady=(8, 0))
        tk.Button(row2, text="Open the plugins folder", command=lambda: open_folder(str(pe.plugins_folder()))).pack(side="left")
        tk.Button(row2, text="Rescan", command=self.rescan).pack(side="left", padx=6)
        tk.Button(row2, text="Close", width=10, command=self.close).pack(side="right")
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.fill()
        host.apply_theme(self)
        self.update_idletasks()
        root = host.root
        self.geometry(f"+{root.winfo_rootx() + 40}+{root.winfo_rooty() + 40}")

    def fill(self):
        self.plugins, problems = pe.discover()
        self.rows = {}
        self.tree.delete(*self.tree.get_children())
        for p in self.plugins:
            try:
                digest = pe.short_hash(p.digest())
            except OSError:
                digest = "?"
            iid = self.tree.insert("", "end", values=(p.name, p.version, p.author, STATUS_TEXT[pe.status(p)], digest))
            self.rows[iid] = p
        self.problem_label.configure(text="\n".join(f"{name}: {why}" for name, why in problems))
        self.switch_note.configure(text="" if pe.enabled() else "Plugins are switched off (Settings > Content), so none of them show up or run.")

    def selected(self):
        sel = self.tree.selection()
        return self.rows.get(sel[0]) if sel else None

    def refresh_menu(self):
        try:
            self.host.plugins_refresh()
        except Exception:                                          # noqa: BLE001
            log_error()

    def rescan(self):
        self.refresh_menu()
        self.fill()

    def import_file(self):
        path = type(self).ask_open(parent=self, title="Import a plugin", filetypes=[("Toolbox plugin", "*" + pe.EXT), ("All files", "*.*")])
        if not path:
            return
        self.host.import_plugin_file(path, parent=self)
        self.fill()

    def export_selected(self):
        p = self.selected()
        if p is None:
            messagebox.showinfo("Plugins", "Pick a plugin in the list first.", parent=self)
            return
        dst = type(self).ask_save(parent=self, title="Export the plugin", defaultextension=pe.EXT, initialfile=p.id + pe.EXT,
                                  filetypes=[("Toolbox plugin", "*" + pe.EXT)])
        if not dst:
            return
        try:
            out = pe.export_file(p, dst)
        except (OSError, pe.PluginError) as e:
            messagebox.showwarning("Plugins", f"The plugin could not be exported:\n{e}", parent=self)
            return
        messagebox.showinfo("Plugins", f"Saved as {out.name}. Send that one file to share the plugin.", parent=self)

    def forget_trust(self):
        p = self.selected()
        if p is None:
            return
        pe.untrust(p.id)
        self.fill()

    def remove_selected(self):
        p = self.selected()
        if p is None:
            return
        if not messagebox.askyesno("Plugins", f"Remove \"{p.name}\" from the menu?\n\nIts files are moved into the plugins folder's "
                                   f"\"{pe.REMOVED}\" folder, nothing is deleted.", parent=self):
            return
        try:
            pe.remove(p)
        except OSError as e:
            messagebox.showwarning("Plugins", f"The plugin could not be removed:\n{e}", parent=self)
            return
        self.refresh_menu()
        self.fill()

    def close(self):
        try:
            self.destroy()
        except tk.TclError:
            pass


# =============================================================================================== the Import button's panel
class ImportPanel(tk.Toplevel):
    """What the "Import new tools" button opens: import a plugin file, manage the plugins, open the plugins folder, and the
    "Build a tool" tutorial button (the same size it has had on the toolbar)."""

    def __init__(self, host):
        super().__init__(host.root)
        self.host = host
        self.title("Import new tools")
        self.transient(host.root)
        self.resizable(False, False)
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=16, pady=14)
        tk.Label(body, text="Import new tools", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text="Plugins are tools made by you or by someone else. Each one asks before it runs the first time.",
                 fg="#888888", anchor="w", justify="left", wraplength=360).pack(fill="x", pady=(2, 10))
        self.buttons = {}
        for key, text, cmd in (("import", "\U0001F4E5  Import a plugin file...", self.do_import),
                               ("manage", "\U0001F5C2  Manage plugins", self.do_manage),
                               ("folder", "\U0001F4C2  Open the plugins folder", self.do_folder)):
            b = tk.Button(body, text=text, anchor="w", font=("Segoe UI", 10), padx=8, pady=2, command=cmd)
            b.pack(fill="x", pady=3)
            self.buttons[key] = b
        ttk.Separator(body).pack(fill="x", pady=8)
        # the tutorial button, at the size and in the font it has on the toolbar
        self.tutorial_btn = tk.Button(body, text="\U0001F6E0  Build a tool", font=("Segoe UI", 10), padx=8, pady=2,
                                      command=self.do_tutorial)
        self.tutorial_btn.pack(anchor="w")
        tk.Button(body, text="Close", width=10, command=self.close).pack(side="right", pady=(12, 0))
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        host.apply_theme(self)
        self.update_idletasks()
        root = host.root
        x = root.winfo_rootx() + max(0, root.winfo_width() - self.winfo_reqwidth() - 20)
        self.geometry(f"+{x}+{root.winfo_rooty() + 50}")

    def do_import(self):
        self.close()
        self.host.import_plugin_dialog()

    def do_manage(self):
        self.close()
        self.host.open_plugins_window()

    def do_folder(self):
        self.close()
        open_folder(str(pe.plugins_folder()))

    def do_tutorial(self):
        self.close()
        self.host.open_tutorial()

    def close(self):
        try:
            self.destroy()
        except tk.TclError:
            pass
