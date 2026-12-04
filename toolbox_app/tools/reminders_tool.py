"""Reminders: a subject and/or a link with a date (and time). When it is due Toolbox shows a Windows notification
(if notifications are on in Settings) and can open the link in your browser. Reminders you haven't marked as read
have a red dot."""
import calendar
import os
import tkinter as tk
import webbrowser
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox, ttk

from toolbox_app import resizer
from toolbox_app import core, notify, reminders as rm, unread
from toolbox_app.core import BaseTool, bind_delete, load_config, save_config
from toolbox_app.launchswitch import LaunchSwitchRow
from toolbox_app.theme import PALETTES, apply_theme_tree

SETTINGS_KEY = "reminders_ui"
UI = "Segoe UI"


class DatePicker(tk.Toplevel):
    """A small month calendar. on_pick(date) is called when a day is clicked."""

    def __init__(self, parent, start, on_pick, pal):
        super().__init__(parent)
        self.title("Pick a date")
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.on_pick, self.pal = on_pick, pal
        self.shown = date(start.year, start.month, 1)
        self.selected = start
        head = tk.Frame(self)
        head.pack(fill="x", padx=10, pady=(10, 4))
        tk.Button(head, text="◀", width=3, command=lambda: self.move(-1)).pack(side="left")
        self.title_label = tk.Label(head, font=(UI, 11, "bold"))
        self.title_label.pack(side="left", expand=True)
        tk.Button(head, text="▶", width=3, command=lambda: self.move(1)).pack(side="right")
        self.grid_frame = tk.Frame(self)
        self.grid_frame.pack(padx=10, pady=(0, 10))
        tk.Button(self, text="Today", command=lambda: self.pick(date.today())).pack(pady=(0, 10))
        self.bind("<Escape>", lambda e: self.destroy())
        self.draw()
        try:
            apply_theme_tree(self, pal)
        except tk.TclError:
            pass

    def move(self, step):
        month = self.shown.month - 1 + step
        self.shown = date(self.shown.year + month // 12, month % 12 + 1, 1)
        self.draw()

    def draw(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.title_label.configure(text=self.shown.strftime("%B %Y"))
        for col, name in enumerate(calendar.day_abbr):
            tk.Label(self.grid_frame, text=name[:2], font=(UI, 9), width=4).grid(row=0, column=col)
        for r, week in enumerate(calendar.Calendar(firstweekday=0).monthdayscalendar(self.shown.year, self.shown.month), 1):
            for col, day in enumerate(week):
                if not day:
                    continue
                d = date(self.shown.year, self.shown.month, day)
                b = tk.Button(self.grid_frame, text=str(day), width=3, relief="flat",
                              command=lambda d=d: self.pick(d))
                if d == self.selected:
                    b.configure(bg=self.pal["accent"], fg=self.pal["accent_fg"])
                b.grid(row=r, column=col, padx=1, pady=1)

    def pick(self, d):
        self.on_pick(d)
        self.destroy()


class RemindersTool(BaseTool):
    TITLE = "Reminders"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = PALETTES["dark"]
        self.editing = None                 # id of the reminder being edited, or None when adding a new one
        self.picker = None
        saved = load_config().get(SETTINGS_KEY)
        self.last_open = bool(saved.get("open_link", True)) if isinstance(saved, dict) else True
        b = self.body
        self.launch_row = LaunchSwitchRow(b, "Reminders")                 # the same setting as Settings > Tools > Launch when Toolbox launches
        self.launch_row.pack(fill="x", padx=14, pady=(10, 0))

        # --- the notifications banner
        self.banner = tk.Frame(b)
        self.banner_text = tk.Label(self.banner, anchor="w", justify="left", wraplength=640, fg="#b45309")
        self.banner_text.pack(side="left", fill="x", expand=True)
        self.banner_btn = tk.Button(self.banner, text="Turn notifications on", command=self.turn_on_notifications)
        self.banner_btn.pack(side="right", padx=(10, 0))

        # --- the form
        form = tk.Frame(b)
        form._card = True
        form.pack(fill="x", padx=10, pady=(10, 6))
        self.form_card = form
        inner = tk.Frame(form)
        inner.pack(fill="x", padx=12, pady=10)
        self.form_title = tk.Label(inner, text="New reminder", font=(UI, 11, "bold"), anchor="w")
        self.form_title.pack(fill="x")
        grid = tk.Frame(inner)
        grid.pack(fill="x", pady=(6, 0))
        grid.columnconfigure(1, weight=1)
        self.title_var, self.link_var = tk.StringVar(), tk.StringVar()
        self.date_var, self.time_var = tk.StringVar(), tk.StringVar()
        self.open_var = tk.BooleanVar(value=self.last_open)
        self.sound_var = tk.StringVar()
        tk.Label(grid, text="Subject").grid(row=0, column=0, sticky="w", pady=3)
        self.title_entry = tk.Entry(grid, textvariable=self.title_var)
        self.title_entry.grid(row=0, column=1, columnspan=3, sticky="ew", padx=(8, 0), ipady=2)
        tk.Label(grid, text="Link").grid(row=1, column=0, sticky="w", pady=3)
        self.link_entry = tk.Entry(grid, textvariable=self.link_var)
        self.link_entry.grid(row=1, column=1, columnspan=3, sticky="ew", padx=(8, 0), ipady=2)
        tk.Label(grid, text="Date").grid(row=2, column=0, sticky="w", pady=3)
        drow = tk.Frame(grid)
        drow.grid(row=2, column=1, columnspan=3, sticky="w", padx=(8, 0))
        self.date_entry = tk.Entry(drow, textvariable=self.date_var, width=12)
        self.date_entry.pack(side="left", ipady=2)
        tk.Button(drow, text="Pick…", command=self.pick_date).pack(side="left", padx=(6, 0))
        tk.Label(drow, text="  Time").pack(side="left")
        self.time_entry = tk.Entry(drow, textvariable=self.time_var, width=7)
        self.time_entry.pack(side="left", padx=(6, 0), ipady=2)
        tk.Label(drow, text="(optional, like 14:30)", fg="#666666", font=(UI, 9)).pack(side="left", padx=(6, 0))
        qrow = tk.Frame(grid)
        qrow.grid(row=3, column=1, columnspan=3, sticky="w", padx=(8, 0), pady=(4, 0))
        for text, fn in (("In 1 hour", self.quick_hour), ("Today", lambda: self.quick_day(0)),
                         ("Tomorrow", lambda: self.quick_day(1)), ("In a week", lambda: self.quick_day(7))):
            tk.Button(qrow, text=text, font=(UI, 9), command=fn).pack(side="left", padx=(0, 6))
        tk.Label(grid, text="Sound").grid(row=4, column=0, sticky="w", pady=(6, 3))
        srow = tk.Frame(grid)
        srow.grid(row=4, column=1, columnspan=3, sticky="ew", padx=(8, 0), pady=(4, 0))
        self.sound_btn = tk.Button(srow, text="Select from MP3 player", font=(UI, 9), command=self.select_sound)
        self.sound_btn.pack(side="left")
        self.sound_clear = tk.Button(srow, text="Remove", font=(UI, 9), command=lambda: self.set_sound(""))
        self.sound_label = tk.Label(srow, text="", fg="#666666", font=(UI, 9), anchor="w")
        self.sound_label.pack(side="left", padx=(10, 0))
        self.set_sound("")
        self.open_check = tk.Checkbutton(inner, text="Open the link in my browser when the reminder is due",
                                         variable=self.open_var, anchor="w")
        self.open_check.pack(fill="x", pady=(8, 0))
        brow = tk.Frame(inner)
        brow.pack(fill="x", pady=(8, 0))
        self.save_btn = tk.Button(brow, text="Add reminder", font=(UI, 10, "bold"), padx=14, command=self.save_form)
        self.save_btn.pack(side="left")
        self.cancel_btn = tk.Button(brow, text="Cancel edit", command=self.cancel_edit)
        self.form_msg = tk.Label(brow, text="", anchor="w", fg="#c0392b", wraplength=420, justify="left")
        self.form_msg.pack(side="left", padx=12)
        self.title_entry.bind("<Return>", lambda e: self.save_form())
        self.link_entry.bind("<Return>", lambda e: self.save_form())
        self.date_entry.bind("<Return>", lambda e: self.save_form())
        self.time_entry.bind("<Return>", lambda e: self.save_form())

        # --- the list
        bar = tk.Frame(b)
        bar.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(bar, text="Your reminders", font=(UI, 10, "bold")).pack(side="left")
        self.count_label = tk.Label(bar, text="", fg="#666666", font=(UI, 9))
        self.count_label.pack(side="left", padx=10)
        frame = tk.Frame(b)
        frame.pack(fill="x", padx=10)
        self.tree = ttk.Treeview(frame, columns=("subject", "when", "status"), show="tree headings",
                                 selectmode="browse", height=8)
        self.tree.column("#0", width=26, minwidth=26, stretch=False, anchor="center")
        self.tree.heading("#0", text="")
        for col, (label, width) in {"subject": ("Subject", 330), "when": ("Date", 150), "status": ("Status", 130)}.items():
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, anchor="w")
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="x", expand=True)
        resizer.make_resizable(self.tree, key="reminders.list", min_size=(200, 80))
        vsb.pack(side="right", fill="y")
        self.tree.tag_configure("unread", font=(UI, 10, "bold"))
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.selection_changed())
        self.tree.bind("<Double-1>", lambda e: self.edit_selected())
        bind_delete(self.tree, self.delete_selected)       # the Delete key does what the Delete button does
        row = tk.Frame(b)
        row.pack(fill="x", padx=10, pady=(6, 0))
        self.read_btn = tk.Button(row, text="Mark as read", command=self.mark_selected_read, state="disabled")
        self.read_btn.pack(side="left")
        self.read_all_btn = tk.Button(row, text="Mark all as read", command=self.mark_all_read)
        self.read_all_btn.pack(side="left", padx=6)
        self.edit_btn = tk.Button(row, text="Edit", command=self.edit_selected, state="disabled")
        self.edit_btn.pack(side="left")
        self.link_btn = tk.Button(row, text="Open link", command=self.open_selected_link, state="disabled")
        self.link_btn.pack(side="left", padx=6)
        self.del_btn = tk.Button(row, text="Delete", command=self.delete_selected, state="disabled")
        self.del_btn.pack(side="right")
        tk.Label(b, anchor="w", justify="left", wraplength=700, fg="#666666", font=(UI, 9),
                 text="Reminders go off while Toolbox is running (it can stay in the tray: Settings > Start-up). "
                      "One that came due while Toolbox was closed goes off the next time you start it. "
                      "A date without a time goes off from the start of that day."
                 ).pack(fill="x", padx=10, pady=(8, 10))

        self.refresh_banner()
        self.refresh_list()
        self.start_polling()
        self._clock_id = self.after(30_000, self._tick)

    # ---------- small helpers
    def apply_theme_extras(self, pal):
        self.pal = pal
        self.banner_text.configure(fg="#b45309")
        self.refresh_list()

    def _tick(self):
        if not self.alive:
            return
        self.refresh_list()                     # the "In 5 min" texts move on
        self._clock_id = self.after(30_000, self._tick)

    def external_change(self):
        """A reminder just came due (the launcher announced it): show its dot."""
        self.refresh_list()
        self.refresh_banner()

    def refresh_banner(self):
        if notify.enabled():
            self.banner.pack_forget()
            return
        self.banner_text.configure(
            text="Notifications are off, so Toolbox won't pop up when a reminder is due (it still gets a red dot "
                 "here, and links can still open)." if notify.IS_WIN else
            "Notifications only work on Windows. Reminders still get a red dot here, and links can still open.")
        self.banner_btn.configure(state="normal" if notify.IS_WIN else "disabled")
        self.banner.pack(fill="x", padx=10, pady=(10, 0), before=self.form_card)

    def turn_on_notifications(self):
        notify.set_enabled(True)
        launcher_hook = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
        if launcher_hook is not None:
            launcher_hook.notifications_changed()
        self.refresh_banner()

    # ---------- the form
    def quick_hour(self):
        t = datetime.now() + timedelta(hours=1)
        self.date_var.set(t.strftime("%d-%m-%Y"))
        self.time_var.set(t.strftime("%H:%M"))

    def quick_day(self, plus):
        self.date_var.set((date.today() + timedelta(days=plus)).strftime("%d-%m-%Y"))

    def pick_date(self):
        if self.picker is not None and self.picker.winfo_exists():
            self.picker.lift()
            return
        start = rm.parse_date(self.date_var.get()) or date.today()
        self.picker = DatePicker(self, start, lambda d: self.date_var.set(d.strftime("%d-%m-%Y")), self.pal)

    def form_error(self, text):
        self.form_msg.configure(text=text)

    def set_sound(self, path):
        """The song that plays when this reminder goes off (until it is marked as read). '' = none."""
        self.sound_var.set(path or "")
        if path:
            self.sound_label.config(text="\u266a  " + os.path.basename(path) + "  (plays until you mark it as read)")
            self.sound_clear.pack(side="left", padx=(8, 0), before=self.sound_label)
        else:
            self.sound_label.config(text="No sound. It only shows the pop-up.")
            self.sound_clear.pack_forget()

    def select_sound(self):
        """Open the MP3 Player to click a song; it comes back here with it. Without the MP3 Player: a file dialog."""
        if core.pick_mp3(self, self.set_sound, "this reminder"):
            return True
        path = filedialog.askopenfilename(parent=self.winfo_toplevel(), title="Choose a sound",
                                          filetypes=[("Audio files", "*.mp3 *.wav *.flac *.ogg *.m4a *.aac"), ("All files", "*.*")])
        if path:
            self.set_sound(path)
        return bool(path)

    def save_form(self):
        self.form_error("")
        day = rm.parse_date(self.date_var.get())
        if day is None:
            self.form_error("Type the date as day-month-year, like 24-12-2026, or press Pick.")
            return
        hm = None
        if self.time_var.get().strip():
            hm = rm.parse_time(self.time_var.get())
            if hm is None:
                self.form_error("Type the time like 14:30, or leave it empty.")
                return
        try:
            r = rm.make(self.title_var.get(), self.link_var.get(), day, hm, open_link=self.open_var.get(),
                        sound=self.sound_var.get())
            if self.editing:
                r["id"] = self.editing
                if rm.replace(r) is None:
                    self.form_error("That reminder no longer exists.")
                    self.cancel_edit()
                    return
            else:
                rm.add(r)
        except ValueError as e:
            self.form_error(str(e))
            return
        if r["link"]:
            save_config({SETTINGS_KEY: {"open_link": bool(self.open_var.get())}})
        self.last_open = bool(self.open_var.get())
        selected = r["id"]
        self.clear_form()
        self.refresh_list(select=selected)
        self.notify_launcher()

    def clear_form(self):
        self.editing = None
        for v in (self.title_var, self.link_var, self.date_var, self.time_var):
            v.set("")
        self.open_var.set(self.last_open)
        self.set_sound("")
        self.form_title.configure(text="New reminder")
        self.save_btn.configure(text="Add reminder")
        self.cancel_btn.pack_forget()

    def cancel_edit(self):
        self.clear_form()
        self.form_error("")

    def edit_selected(self):
        r = self.selected()
        if r is None:
            return
        self.editing = r["id"]
        d = rm.due_datetime(r)
        self.title_var.set(r["title"])
        self.link_var.set(r["link"])
        self.date_var.set(d.strftime("%d-%m-%Y"))
        self.time_var.set(d.strftime("%H:%M") if r["has_time"] else "")
        self.open_var.set(r["open_link"])
        self.set_sound(r.get("sound", ""))
        self.form_title.configure(text="Edit reminder")
        self.save_btn.configure(text="Save changes")
        self.cancel_btn.pack(side="left", padx=(8, 0), after=self.save_btn)
        self.title_entry.focus_set()
        self.form_error("")

    # ---------- the list
    def selected(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return next((r for r in rm.load() if r["id"] == sel[0]), None)

    def refresh_list(self, select=None):
        keep = select or (self.tree.selection()[0] if self.tree.selection() else None)
        items = sorted(rm.load(), key=rm.sort_key)
        now = datetime.now()
        self.tree.delete(*self.tree.get_children())
        for r in items:
            subject = r["title"] or r["link"]
            if r["title"] and r["link"]:
                subject += f"   → {rm.link_host(r['link'])}"
            is_unread = rm.is_unread(r)
            self.tree.insert("", "end", iid=r["id"], values=(subject, rm.when_text(r), rm.status_text(r, now)),
                             tags=("unread",) if is_unread else (),
                             image=unread.dot(self) if is_unread else unread.blank(self))
        if keep and self.tree.exists(keep):
            self.tree.selection_set(keep)
        n_unread = sum(1 for r in items if rm.is_unread(r))
        self.count_label.configure(
            text=(f"{len(items)} reminder{'s' if len(items) != 1 else ''}" if items else "nothing yet") +
                 (f", {n_unread} unread" if n_unread else ""))
        self.selection_changed()

    def selection_changed(self):
        r = self.selected()
        self.edit_btn.configure(state="normal" if r else "disabled")
        self.del_btn.configure(state="normal" if r else "disabled")
        self.link_btn.configure(state="normal" if r and r["link"] else "disabled")
        self.read_btn.configure(state="normal" if r and rm.is_unread(r) else "disabled")
        self.read_all_btn.configure(state="normal" if rm.unread_count() else "disabled")

    def mark_selected_read(self):
        r = self.selected()
        if r and rm.mark_read(r["id"]):
            self.refresh_list()
            self.notify_launcher()

    def mark_all_read(self):
        if rm.mark_all_read():
            self.refresh_list()
            self.notify_launcher()

    def open_selected_link(self):
        r = self.selected()
        if r and r["link"]:
            webbrowser.open(r["link"])

    def delete_selected(self):
        r = self.selected()
        if r is None:
            return
        if not messagebox.askyesno("Delete reminder", f"Delete \"{r['title'] or r['link']}\"?",
                                   parent=self.winfo_toplevel()):
            return
        rm.delete(r["id"])
        if self.editing == r["id"]:
            self.cancel_edit()
        self.refresh_list()
        self.notify_launcher()

    def notify_launcher(self):
        hook = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
        if hook is not None:
            hook.refresh_badges()

    def destroy(self):
        try:
            self.after_cancel(self._clock_id)
        except (AttributeError, tk.TclError):
            pass
        if self.picker is not None:
            try:
                self.picker.destroy()
            except tk.TclError:
                pass
        super().destroy()
