"""The command palette (Ctrl+K): one box that jumps to a tool, a tab of a tool, a settings page, a setting, a running
job or a file opened recently. This file builds the list and the window; the launcher owns what each choice does."""
import os
import tkinter as tk

from toolbox_app import i18n, jobs, settings_search, system
from toolbox_app.registry import TOOLS, expand_tab_entries

MAX_ROWS = 9
RECENT_FILES_KEY = "recent_files"
RECENT_FILES_KEPT = 30
ROW_KINDS = {"tool": "▶", "tab": "▫", "page": "⚙", "setting": "⚙", "job": "⏳", "file": "▤"}


def remember_file(eid, path):
    """A file was opened in a tool: keep it (newest first) so the palette can offer it again."""
    path = os.path.normpath(str(path))
    rows = [r for r in system.get_setting(RECENT_FILES_KEY, []) if isinstance(r, list) and len(r) == 2 and r[1] != path]
    system.set_setting(RECENT_FILES_KEY, ([[eid, path]] + rows)[:RECENT_FILES_KEPT])


def recent_files():
    return [(r[0], r[1]) for r in system.get_setting(RECENT_FILES_KEY, [])
            if isinstance(r, list) and len(r) == 2 and os.path.isfile(r[1])]


def build_rows(app, query):
    entry_id = app.entry_key
    """Rows (kind, title, subtitle, action) that match the query, best first; nothing typed = what you used last."""
    query = query.strip()
    tools = [e for e in TOOLS if app.adult_allowed(e) and not app.is_disabled(e)]
    tabs = [e for e in expand_tab_entries(TOOLS) if e.get("tab") and app.adult_allowed(e) and not app.is_disabled(e)]
    rows = []
    if not query:
        by_id = {entry_id(e): e for e in tools}
        for eid in app.custom.get("recent", []):
            if eid in by_id:
                rows.append((0, "tool", app.title_for(by_id[eid]), i18n.t("Recently opened"), lambda e=by_id[eid]: app.open_entry(e)))
        for job in jobs.QUEUE.snapshot(statuses=jobs.LIVE):
            rows.append((0, "job", job.title, i18n.t("Running job") + " · " + job.tool, app.open_jobs))
        for eid, path in recent_files():
            rows.append((0, "file", os.path.basename(path), os.path.dirname(path), lambda a=eid, p=path: app.open_file_in_tool(a, p)))
        return rows[:MAX_ROWS]

    def add(kind, title, sub, action, text=""):
        s = settings_search.score(query, title, text, sub)
        if s:
            rows.append((s, kind, title, sub, action))

    for e in tools:
        add("tool", app.title_for(e), i18n.t("Tool"), lambda e=e: app.open_entry(e), i18n.tr(e.get("desc", "")))
    for e in tabs:
        parent = next((p for p in tools if entry_id(p) == e["parent"]), None)
        if parent is not None:
            add("tab", app.title_for(parent) + "  ›  " + i18n.tr(e["name"]), i18n.t("Tab"),
                lambda e=e: app.open_tool_tab(e["parent"], e["tab"]), i18n.tr(e.get("desc", "")))
    from toolbox_app.settings import SettingsWindow
    for key, title in SettingsWindow.PAGES:
        add("page", i18n.tr(title), i18n.t("Settings"), lambda k=key: app.open_settings_page(k))
    for job in jobs.QUEUE.snapshot():
        add("job", job.title, i18n.t("Job") + " · " + job.tool + " · " + job.status, app.open_jobs)
    for eid, path in recent_files():
        add("file", os.path.basename(path), os.path.dirname(path), lambda a=eid, p=path: app.open_file_in_tool(a, p))
    rows.sort(key=lambda r: -r[0])
    rows = rows[:MAX_ROWS - 1]
    rows.append((0, "setting", i18n.t("Search the settings for") + f' "{query}"', i18n.t("Settings"),
                 lambda q=query: app.open_settings_search(q)))
    return rows


class Palette:
    def __init__(self, app):
        self.app = app
        root = app.root
        pal = app.pal
        self.rows = []
        self.top = tk.Toplevel(root)
        top = self.top
        top.withdraw()
        top.overrideredirect(True)
        top.transient(root)
        top.configure(bg=pal["border"])
        inner = tk.Frame(top, bg=pal["surface"])
        inner.pack(padx=1, pady=1, fill="both", expand=True)
        self.var = tk.StringVar()
        self.entry = tk.Entry(inner, textvariable=self.var, font=("Segoe UI", 14), bd=0, relief="flat",
                              bg=pal["surface"], fg=pal["fg"], insertbackground=pal["fg"])
        self.entry.pack(fill="x", padx=14, pady=(12, 8), ipady=4)
        tk.Frame(inner, height=1, bg=pal["border"]).pack(fill="x")
        self.list = tk.Listbox(inner, font=("Segoe UI", 11), bd=0, highlightthickness=0, activestyle="none",
                               bg=pal["surface"], fg=pal["fg"], selectbackground=pal["select"],
                               selectforeground=pal["fg"], height=MAX_ROWS)
        self.list.pack(fill="both", expand=True, padx=6, pady=6)
        hint = i18n.t("Enter to open  ·  Esc to close  ·  Ctrl+K again to close")
        tk.Label(inner, text=hint, font=("Segoe UI", 8), bg=pal["surface"], fg=pal["muted"], anchor="w").pack(fill="x", padx=12, pady=(0, 6))
        self.var.trace_add("write", lambda *_: self.refresh())
        for seq, fn in (("<Return>", self.go), ("<Escape>", self.close), ("<Down>", lambda e: self.move(1)),
                        ("<Up>", lambda e: self.move(-1)), ("<Control-k>", self.close), ("<Control-K>", self.close)):
            self.entry.bind(seq, lambda e, f=fn: (f(e), "break")[1])
        self.entry.bind("<FocusOut>", self._focus_out)
        self.list.bind("<ButtonRelease-1>", self.go)
        self.list.bind("<Double-Button-1>", self.go)
        self.refresh()
        width = max(420, min(640, root.winfo_width() - 40))
        top.geometry(f"{width}x{top.winfo_reqheight()}+{root.winfo_rootx() + (root.winfo_width() - width) // 2}+{root.winfo_rooty() + 70}")
        top.deiconify()
        top.lift()
        top.focus_force()
        self.entry.focus_set()

    def refresh(self):
        self.rows = build_rows(self.app, self.var.get())
        self.list.delete(0, "end")
        for _s, kind, title, sub, _fn in self.rows:
            self.list.insert("end", f"  {ROW_KINDS[kind]}   {title}    — {sub}" if sub else f"  {ROW_KINDS[kind]}   {title}")
        if self.rows:
            self.list.selection_set(0)
        self.list.configure(height=max(1, len(self.rows)))

    def move(self, step):
        if not self.rows:
            return
        cur = self.list.curselection()
        i = max(0, min(len(self.rows) - 1, (cur[0] if cur else -1) + step))
        self.list.selection_clear(0, "end")
        self.list.selection_set(i)
        self.list.see(i)

    def go(self, event=None):
        if event is not None and event.type == tk.EventType.ButtonRelease:
            i = self.list.nearest(event.y)
            self.list.selection_clear(0, "end")
            self.list.selection_set(i)
        cur = self.list.curselection()
        if not cur or not self.rows:
            return
        action = self.rows[cur[0]][4]
        self.close()
        self.app.root.after(30, action)

    def _focus_out(self, _event=None):
        self.top.after(120, lambda: self.top.winfo_exists() and self.top.focus_get() is None and self.close())

    def close(self, _event=None):
        if self.top.winfo_exists():
            self.top.destroy()
        if getattr(self.app, "_palette", None) is self:
            self.app._palette = None
