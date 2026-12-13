"""The Jobs window: everything Toolbox is doing in the background and how earlier jobs ended.
Active, queued, completed, failed and cancelled jobs; filter by tool; pause / resume, cancel, retry, change the
priority, open the result's folder, and read the detailed error of a job that failed."""
import time
import tkinter as tk
from tkinter import ttk

from toolbox_app import jobs as J
from toolbox_app import theme

FILTERS = (("all", "All"), ("active", "Active"), ("queued", "Queued"), ("done", "Completed"), ("failed", "Failed"),
           ("cancelled", "Cancelled"))
ALL_TOOLS = "All tools"
LABEL = {"queued": "Queued", "active": "Working", "paused": "Paused", "done": "Completed", "failed": "Failed",
         "cancelled": "Cancelled"}
PRIORITY_LABEL = {"high": "High", "normal": "Normal", "low": "Low"}


def matches(job, flt):
    if flt == "all":
        return True
    if flt == "active":
        return job.status in ("active", "paused")
    return job.status == flt


def clock(seconds):
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


class JobsWindow:
    TICK_MS = 500

    def __init__(self, root, queue=None, pal=None):
        self.root = root
        self.queue = queue or J.QUEUE
        self.pal = pal
        self.alive = True
        self.flt = tk.StringVar(value="all")
        self.tool_var = tk.StringVar(value=ALL_TOOLS)
        self._seen = -1
        self._rows = {}
        self.dlg = tk.Toplevel(root)
        self.dlg.title("Jobs")
        self.dlg.geometry("860x560")
        self.dlg.minsize(640, 420)
        self.dlg.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self.refresh(force=True)
        if pal:
            theme.apply_theme_tree(self.dlg, pal)
        self._job = self.dlg.after(self.TICK_MS, self._tick)

    # ------------------------------------------------------------------ layout
    def _build(self):
        d = self.dlg
        top = tk.Frame(d)
        top.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(top, text="Jobs", font=("Segoe UI", 14, "bold")).pack(side="left")
        self.summary = tk.Label(top, text="", fg="#888888")
        self.summary.pack(side="left", padx=(12, 0))
        tk.Label(top, text="Show jobs of:").pack(side="right", padx=(0, 6))
        self.tool_box = ttk.Combobox(top, textvariable=self.tool_var, state="readonly", width=24, values=[ALL_TOOLS])
        self.tool_box.pack(side="right")
        self.tool_box.bind("<<ComboboxSelected>>", lambda e: self.refresh(force=True))
        self.tool_box.pack_configure(padx=(0, 6))
        bar = tk.Frame(d)
        bar.pack(fill="x", padx=12, pady=(0, 6))
        self.filter_buttons = {}
        for key, label in FILTERS:
            b = tk.Radiobutton(bar, text=label, variable=self.flt, value=key, indicatoron=False, padx=10, pady=3,
                               command=lambda: self.refresh(force=True))
            b.pack(side="left", padx=(0, 4))
            self.filter_buttons[key] = b
        mid = tk.Frame(d)
        mid.pack(fill="both", expand=True, padx=12)
        cols = ("tool", "job", "status", "progress", "priority", "time")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="browse", height=10)
        for c, label, w, anchor in (("tool", "Tool", 130, "w"), ("job", "Job", 300, "w"), ("status", "Status", 120, "w"),
                                    ("progress", "Progress", 80, "e"), ("priority", "Priority", 70, "w"), ("time", "Time", 70, "e")):
            self.tree.heading(c, text=label)
            self.tree.column(c, width=w, anchor=anchor, stretch=(c == "job"))
        ys = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ys.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._selected())
        self.tree.bind("<Double-1>", lambda e: self.open_result())
        self.tree.bind("<Delete>", lambda e: self.remove())
        self.tree.bind("<Button-3>", self._menu)
        btns = tk.Frame(d)
        btns.pack(fill="x", padx=12, pady=(8, 0))
        self.pause_btn = tk.Button(btns, text="Pause", width=9, command=self.pause_resume)
        self.cancel_btn = tk.Button(btns, text="Cancel", width=9, command=self.cancel)
        self.retry_btn = tk.Button(btns, text="Retry", width=9, command=self.retry)
        self.open_btn = tk.Button(btns, text="Open result location", command=self.open_result)
        self.prio_var = tk.StringVar(value="Normal")
        self.prio_btn = tk.Menubutton(btns, text="Priority \u25be", relief="raised", width=9)
        self.prio_menu = tk.Menu(self.prio_btn, tearoff=0)
        for p in J.PRIORITIES:
            self.prio_menu.add_command(label=PRIORITY_LABEL[p], command=lambda p=p: self.set_priority(p))
        self.prio_btn.configure(menu=self.prio_menu)
        for b in (self.pause_btn, self.cancel_btn, self.retry_btn, self.prio_btn, self.open_btn):
            b.pack(side="left", padx=(0, 6))
        self.clear_btn = tk.Button(btns, text="Clear finished", command=self.clear_finished)
        self.clear_btn.pack(side="right")
        tk.Label(d, text="Details", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x", padx=12, pady=(10, 0))
        box = tk.Frame(d)
        box.pack(fill="both", expand=True, padx=12, pady=(2, 12))
        self.details = tk.Text(box, height=7, wrap="word", state="disabled", relief="flat", font=("Segoe UI", 9))
        ys2 = ttk.Scrollbar(box, orient="vertical", command=self.details.yview)
        self.details.configure(yscrollcommand=ys2.set)
        self.details.pack(side="left", fill="both", expand=True)
        ys2.pack(side="left", fill="y")
        self._selected()

    # ------------------------------------------------------------------ what is shown
    def current_tool(self):
        t = self.tool_var.get()
        return None if t == ALL_TOOLS else t

    def shown(self):
        tool, flt = self.current_tool(), self.flt.get()
        jobs = [j for j in self.queue.snapshot(tool) if matches(j, flt)]
        active = [j for j in jobs if j.status in ("active", "paused")]
        queued = sorted((j for j in jobs if j.status == "queued"), key=lambda j: (J.PRIORITY_RANK[j.priority], j.id))
        finished = sorted((j for j in jobs if j.status in J.FINISHED), key=lambda j: -(j.finished or 0))
        return active + queued + finished

    def refresh(self, force=False):
        q = self.queue
        tools = q.tools()
        if self.tool_var.get() != ALL_TOOLS and self.tool_var.get() not in tools:
            self.tool_var.set(ALL_TOOLS)
        self.tool_box.configure(values=[ALL_TOOLS] + tools)
        counts = q.counts(self.current_tool())
        merged = {"all": sum(counts.values()), "active": counts["active"] + counts["paused"], "queued": counts["queued"],
                  "done": counts["done"], "failed": counts["failed"], "cancelled": counts["cancelled"]}
        for key, label in FILTERS:
            self.filter_buttons[key].configure(text="%s (%d)" % (label, merged[key]))
        self.summary.configure(text="%d working, %d waiting" % (merged["active"], merged["queued"]) if merged["active"] + merged["queued"]
                               else "Nothing is running.")
        sel = self.selected_job()
        shown = self.shown()
        want = [j.id for j in shown]
        have = list(self.tree.get_children())
        if have != [str(i) for i in want]:
            self.tree.delete(*have)
            for j in shown:
                self.tree.insert("", "end", iid=str(j.id), values=self._values(j))
        else:
            for j in shown:
                self.tree.item(str(j.id), values=self._values(j))
        if sel is not None and str(sel.id) in self.tree.get_children():
            self.tree.selection_set(str(sel.id))
        self._selected(redraw_details=True)

    def _values(self, j):
        status = LABEL[j.status]
        if j.status == "queued":
            status = "Queued (%s)" % PRIORITY_LABEL[j.priority].lower() if j.priority != "normal" else "Queued"
        prog = "%d%%" % round(j.progress) if j.progress is not None and j.status in ("active", "paused", "done") else ""
        return (j.tool, j.title, status, prog, PRIORITY_LABEL[j.priority], clock(j.elapsed()) if j.started else "")

    def selected_job(self):
        sel = self.tree.selection()
        if not sel:
            return None
        iid = int(sel[0])
        return next((j for j in self.queue.snapshot() if j.id == iid), None)

    def _selected(self, redraw_details=False):
        j = self.selected_job()
        none = j is None
        self.pause_btn.configure(state="disabled" if none or not (j.can_pause and j.status in ("active", "paused")) else "normal",
                                 text="Resume" if (not none and j.status == "paused") else "Pause")
        self.cancel_btn.configure(state="disabled" if none or not j.live else "normal")
        self.retry_btn.configure(state="disabled" if none or not j.retryable else "normal")
        self.prio_btn.configure(state="disabled" if none or j.status in J.FINISHED else "normal")
        self.open_btn.configure(state="disabled" if none or not j.result_path else "normal")
        self.clear_btn.configure(state="normal" if any(x.status in J.FINISHED for x in self.queue.snapshot(self.current_tool())) else "disabled")
        text = "Select a job to see its details." if none else self.describe(j)
        if text != getattr(self, "_detail_text", None):               # only when it changed: keeps the reader's place
            self._detail_text = text
            self.details.configure(state="normal")
            self.details.delete("1.0", "end")
            self.details.insert("1.0", text)
            self.details.configure(state="disabled")

    def describe(self, j):
        lines = ["%s - %s" % (j.tool, j.title), "Status: %s%s" % (LABEL[j.status], (" - " + j.message) if j.message and j.status != "done" else "")]
        if j.status == "failed":
            lines.append("")
            lines.append("What went wrong: " + (j.error or "no reason was given."))
        if j.errors and j.status != "failed":
            lines.append("")
            lines.append("Problems on the way:")
            lines += ["  - " + e for e in j.errors[:10]]
        elif j.errors and len(j.errors) > 1:
            lines.append("")
            lines += ["  - " + e for e in j.errors[:10]]
        if j.status == "cancelled" and not j.retryable and j.run is None:
            lines.append("")
            lines.append("It was stopped when Toolbox was closed, so it can't be retried from here.")
        if j.detached and j.live:
            lines.append("")
            lines.append("Its tool was closed; it carries on in the background.")
        if j.result_path:
            lines.append("")
            lines.append("Result: " + j.result_path)
        if j.log:
            lines.append("")
            lines.append("Log:")
            lines += ["  " + x for x in j.log[-12:]]
        if j.attempt > 1:
            lines.append("")
            lines.append("Attempt %d." % j.attempt)
        return "\n".join(lines)

    # ------------------------------------------------------------------ actions
    def pause_resume(self):
        j = self.selected_job()
        if j is None:
            return
        if j.status == "paused" or j.pause_requested:
            self.queue.resume(j)
        else:
            self.queue.pause(j)
        self.refresh(force=True)

    def cancel(self):
        j = self.selected_job()
        if j is not None:
            self.queue.cancel_job(j)
            self.refresh(force=True)

    def retry(self):
        j = self.selected_job()
        if j is not None and self.queue.retry(j) is not None:
            self.flt.set("all")
            self.refresh(force=True)

    def set_priority(self, p):
        j = self.selected_job()
        if j is not None:
            self.queue.set_priority(j, p)
            self.refresh(force=True)

    def open_result(self):
        j = self.selected_job()
        if j is not None and j.result_path:
            return J.reveal(j.result_path)
        return False

    def remove(self):
        j = self.selected_job()
        if j is not None and self.queue.remove(j):
            self.refresh(force=True)

    def clear_finished(self):
        self.queue.clear_finished(self.current_tool())
        self.refresh(force=True)

    def _menu(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            self.tree.selection_set(iid)
            self._selected()
        m = tk.Menu(self.dlg, tearoff=0)
        j = self.selected_job()
        if j is not None:
            if j.can_pause and j.status in ("active", "paused"):
                m.add_command(label="Resume" if j.status == "paused" else "Pause", command=self.pause_resume)
            if j.live:
                m.add_command(label="Cancel", command=self.cancel)
            if j.retryable:
                m.add_command(label="Retry", command=self.retry)
            if j.status not in J.FINISHED:
                sub = tk.Menu(m, tearoff=0)
                for p in J.PRIORITIES:
                    sub.add_command(label=PRIORITY_LABEL[p], command=lambda p=p: self.set_priority(p))
                m.add_cascade(label="Priority", menu=sub)
            if j.result_path:
                m.add_command(label="Open result location", command=self.open_result)
            if j.status in J.FINISHED:
                m.add_command(label="Remove from the list", command=self.remove)
        if m.index("end") is not None:
            try:
                m.tk_popup(event.x_root, event.y_root)
            finally:
                m.grab_release()

    # ------------------------------------------------------------------ keeping it current
    def _tick(self):
        self._job = None
        if not self.alive:
            return
        try:
            self.refresh()
        except tk.TclError:
            return
        self._job = self.dlg.after(self.TICK_MS, self._tick)

    def close(self):
        self.alive = False
        if self._job is not None:
            try:
                self.dlg.after_cancel(self._job)
            except tk.TclError:
                pass
        try:
            self.dlg.destroy()
        except tk.TclError:
            pass
