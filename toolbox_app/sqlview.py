"""The viewer for .sql files: the script in an editor, Run it (or just the selected part) against a scratch database or a
SQLite file you pick, and see the results as a table. A picked file is opened read-only unless you allow changes; a script
either runs completely or changes nothing."""
import re
import sqlite3
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from urllib.parse import quote

from toolbox_app import dbview

MAX_SCRIPT = 8 * 1024 * 1024
ROW_LIMIT = 5000
TXN_WORDS = {"begin", "commit", "end", "rollback", "savepoint", "release"}
WRITE_WORDS = {"insert", "update", "delete", "replace", "create", "drop", "alter", "reindex"}
SKIP_WORDS = {"set", "use", "lock", "unlock"}          # lines of a MySQL / MariaDB dump that SQLite has no use for
_COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.S)


class SqlError(Exception):
    pass


# ================================================================ engine (no window)
def split_statements(sql):
    """The statements of a script, each as text. Semicolons inside strings, comments and trigger bodies don't split."""
    out, start = [], 0
    for i, ch in enumerate(sql):
        if ch == ";" and sqlite3.complete_statement(sql[start:i + 1]):
            out.append(sql[start:i + 1])
            start = i + 1
    rest = sql[start:]
    if _COMMENT.sub("", rest).strip():
        out.append(rest)
    return [s for s in out if _COMMENT.sub("", s).strip(" \t\r\n;")]


def first_word(stmt):
    m = re.match(r"\s*([A-Za-z]+)", _COMMENT.sub(" ", stmt))
    return m.group(1).lower() if m else ""


def deny_attach(action, *_args):
    """The authorizer: a script may not attach other files or load extensions (it could touch files nobody asked about)."""
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def scratch():
    con = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    con.text_factory = lambda b: b.decode("utf-8", errors="replace")
    con.set_authorizer(deny_attach)
    return con


def open_file(path, write=False):
    """A connection to a SQLite file: read-only unless `write`. Raises SqlError."""
    uri = "file:" + quote(Path(path).resolve().as_posix(), safe="/:") + ("?mode=rw" if write else "?mode=ro")
    try:
        con = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=3, isolation_level=None)
        if not write:
            con.execute("PRAGMA query_only = ON")
        con.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.DatabaseError as e:
        raise SqlError("That isn't a SQLite database (%s)." % e) from None
    except sqlite3.Error as e:
        raise SqlError("The database can't be opened (%s)." % e) from None
    con.text_factory = lambda b: b.decode("utf-8", errors="replace")
    con.set_authorizer(deny_attach)
    return con


class Outcome:
    """What running a script did: `log` lines, the last result table, whether it all went through."""

    def __init__(self):
        self.log, self.cols, self.rows, self.truncated = [], None, [], False
        self.ok, self.changed, self.stopped = True, 0, False


def run_script(con, sql, cancel=None, limit=ROW_LIMIT, wrap=True):
    """Run every statement. Stops at the first error and then undoes everything the script did (so it all went through, or
    nothing did). `cancel` = threading.Event. Returns an Outcome. Never raises for SQL problems."""
    out = Outcome()
    stmts = split_statements(sql)
    if not stmts:
        out.log.append("There is nothing to run.")
        return out
    own_txn = any(first_word(s) in TXN_WORDS for s in stmts)
    began = False
    try:
        for n, stmt in enumerate(stmts, 1):
            if cancel is not None and cancel.is_set():
                out.stopped, out.ok = True, False
                out.log.append("Stopped before statement %d." % n)
                break
            t0 = time.time()
            if first_word(stmt) in SKIP_WORDS:
                out.log.append("Statement %d: skipped (%s is not used by SQLite)" % (n, first_word(stmt).upper()))
                continue
            try:
                if wrap and not own_txn and not con.in_transaction and first_word(stmt) in WRITE_WORDS:
                    con.execute("BEGIN")                           # from the first change on, everything can be undone together
                    began = True
                con.set_progress_handler((lambda: 1 if cancel.is_set() else 0) if cancel is not None else None, 5000)
                cur = con.execute(stmt)
                if cur.description:
                    out.cols = [d[0] for d in cur.description]
                    rows = cur.fetchmany(limit + 1)
                    out.truncated = len(rows) > limit
                    out.rows = [[dbview.show_cell(v) for v in r] for r in rows[:limit]]
                    out.log.append("Statement %d: %s row%s%s (%.3f s)" % (n, format(len(out.rows), ","), "" if len(out.rows) == 1 else "s",
                                                                           ", the rest is cut off" if out.truncated else "", time.time() - t0))
                else:
                    changed = max(0, cur.rowcount)
                    out.changed += changed
                    out.log.append("Statement %d: done%s (%.3f s)" % (n, ", %d row%s changed" % (changed, "" if changed == 1 else "s") if changed else "",
                                                                      time.time() - t0))
            except sqlite3.Error as e:
                msg = str(e)
                if "interrupt" in msg.lower():
                    out.stopped = True
                    out.log.append("Stopped during statement %d." % n)
                elif "readonly" in msg.lower():
                    out.log.append("Statement %d: this database is open read-only - tick \"Allow changes\" to change it." % n)
                elif "not authorized" in msg.lower():
                    out.log.append("Statement %d: attaching other database files is not allowed here." % n)
                else:
                    out.log.append("Statement %d: %s" % (n, msg))
                out.ok = False
                break
            finally:
                con.set_progress_handler(None, 0)
        if began or (own_txn and con.in_transaction):
            if out.ok:
                con.execute("COMMIT")
            else:
                con.execute("ROLLBACK")
                if out.changed:
                    out.log.append("Nothing was changed: the script stopped, so its changes were undone.")
    except sqlite3.Error as e:
        out.ok = False
        out.log.append(str(e))
        try:
            if con.in_transaction:
                con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
    return out


def selection_or_all(text, selected):
    return selected if selected and selected.strip() else text


# ================================================================ the view
class SqlView:
    def __init__(self, parent, viewer, path):
        from toolbox_app import viewer as V
        self.V = V
        self.v, self.root = viewer, viewer.root
        self.path = path
        self.alive = True
        self.con = scratch()
        self.db_path = None
        self.worker = None
        self.cancel = threading.Event()
        self.last = None
        self.result = None
        self.dirty = False
        self.poll_job = None
        self.write_var = tk.BooleanVar(value=False)
        try:
            if Path(path).stat().st_size > MAX_SCRIPT:
                raise SqlError("This script is too big for the SQL viewer.")
            text = Path(path).read_bytes().decode("utf-8-sig", errors="replace")
        except OSError as e:
            raise SqlError("Couldn't read the file (%s)" % e) from None
        self.frame = tk.Frame(parent, bg=V.BG)
        self.frame.pack(fill="both", expand=True)
        self._build()
        self.editor.insert("1.0", text)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self._title()
        self._refresh_objects()

    # ------------------------------------------------------------------ building
    def _btn(self, parent, text, cmd, primary=False):
        V = self.V
        b = tk.Button(parent, text=text, command=cmd, bg=V.ACCENT if primary else V.SURFACE, fg="#ffffff" if primary else V.FG,
                      relief="flat", padx=10, pady=2)
        b.pack(side="left", padx=(6, 0), pady=4)
        return b

    def _build(self):
        V = self.V
        head = tk.Frame(self.frame, bg=V.SURFACE)
        head.pack(side="top", fill="x")
        self.run_btn = self._btn(head, "Run all (F5)", self.run_all, True)
        self.sel_btn = self._btn(head, "Run selection (Ctrl+Enter)", self.run_selection)
        self.stop_btn = self._btn(head, "Stop", self.stop)
        self.stop_btn.configure(state="disabled")
        self._btn(head, "Save script (Ctrl+S)", self.save_script)
        head2 = tk.Frame(self.frame, bg=V.SURFACE)               # a second row: the window may be narrow
        head2.pack(side="top", fill="x")
        self._btn(head2, "Open database...", self.open_database)
        self._btn(head2, "New scratch database", self.new_scratch)
        self.allow = tk.Checkbutton(head2, text="Allow changes", variable=self.write_var, command=self.write_toggled, bg=V.SURFACE, fg=V.FG,
                                    selectcolor=V.BG, activebackground=V.SURFACE, activeforeground=V.FG, bd=0)
        self.allow.pack(side="left", padx=(10, 0))
        self.db_label = tk.Label(head2, text="", bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9))
        self.db_label.pack(side="right", padx=10)
        body = tk.PanedWindow(self.frame, orient="horizontal", bg=V.TRACK, sashwidth=4, bd=0)
        body.pack(side="top", fill="both", expand=True)
        left = tk.Frame(body, bg=V.BG)
        tk.Label(left, text="Tables and views (double-click for 100 rows)", bg=V.BG, fg=V.MUTED, font=("Segoe UI", 8), anchor="w").pack(fill="x", padx=4)
        self.objects = tk.Listbox(left, bg=V.BG, fg=V.FG, selectbackground=V.ACCENT, selectforeground="#ffffff", relief="flat",
                                  highlightthickness=0, font=("Segoe UI", 10), activestyle="none", exportselection=False, width=24)
        self.objects.pack(fill="both", expand=True)
        self.objects.bind("<Double-Button-1>", lambda e: self.peek())
        body.add(left, minsize=120)
        right = tk.PanedWindow(body, orient="vertical", bg=V.TRACK, sashwidth=4, bd=0)
        body.add(right, minsize=300)
        top = tk.Frame(right, bg=V.BG)
        self.editor = tk.Text(top, wrap="none", undo=True, bg=V.SURFACE, fg=V.FG, insertbackground=V.FG, relief="flat",
                              font=("Consolas", 11), highlightthickness=0, selectbackground=V.SELECT, tabs=("1c",))
        ys = ttk.Scrollbar(top, orient="vertical", command=self.editor.yview)
        xs = ttk.Scrollbar(top, orient="horizontal", command=self.editor.xview)
        self.editor.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.editor.pack(side="left", fill="both", expand=True)
        right.add(top, minsize=100, height=260)
        bottom = tk.Frame(right, bg=V.BG)
        right.add(bottom, minsize=100)
        bar = tk.Frame(bottom, bg=V.SURFACE)
        bar.pack(side="top", fill="x")
        self.status = tk.Label(bar, text="Press F5 to run the script.", bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9), anchor="w")
        self.status.pack(side="left", padx=8, pady=3)
        tk.Button(bar, text="Save the table as CSV", command=self.save_csv, bg=V.SURFACE, fg=V.FG, relief="flat", padx=8).pack(side="right", padx=4)
        dbview.dark_table_style(self.root, V, "Sql")
        box = tk.Frame(bottom, bg=V.BG)
        box.pack(side="top", fill="both", expand=True)
        self.grid = ttk.Treeview(box, show="headings", style="Sql.Treeview", selectmode="extended")
        gy = ttk.Scrollbar(box, orient="vertical", command=self.grid.yview)
        gx = ttk.Scrollbar(box, orient="horizontal", command=self.grid.xview)
        self.grid.configure(yscrollcommand=gy.set, xscrollcommand=gx.set)
        gy.pack(side="right", fill="y")
        gx.pack(side="bottom", fill="x")
        self.grid.pack(side="left", fill="both", expand=True)
        self.log = tk.Text(bottom, height=5, bg=V.BG, fg=V.MUTED, relief="flat", font=("Consolas", 9), state="disabled", highlightthickness=0,
                           wrap="word")
        self.log.pack(side="bottom", fill="x")
        for seq, fn in (("<F5>", self.run_all), ("<Control-Return>", self.run_selection), ("<Control-s>", self.save_script)):
            self.editor.bind(seq, lambda e, fn=fn: (fn(), "break")[1])
        self.editor.bind("<<Modified>>", self._modified)
        self.editor.focus_set()

    def _modified(self, _e=None):
        if self.editor.edit_modified():
            self.dirty = True
            self._title()
            self.editor.edit_modified(False)

    def _title(self):
        try:
            self.root.title(f"{Path(self.path).name}{' *' if self.dirty else ''}  -  Toolbox SQL viewer")
        except tk.TclError:
            pass
        name = Path(self.db_path).name if self.db_path else ""
        if not self.db_path:
            text = "Database: scratch (lives only while this window is open)"
        elif self.write_var.get():
            text = f"Database: {name} (changes allowed)"
        else:
            text = f"Database: {name} (read only)"
        self.db_label.configure(text=text)

    # ------------------------------------------------------------------ the database
    def _refresh_objects(self):
        self.objects.delete(0, "end")
        self.names = []
        try:
            for kind, name, _sql in dbview.list_objects(self.con):
                self.names.append(name)
                self.objects.insert("end", ("view: " if kind == "view" else "") + name)
        except sqlite3.Error:
            pass

    def peek(self):
        sel = self.objects.curselection()
        if sel and not self.worker:
            self.show_outcome(run_script(self.con, "SELECT * FROM %s LIMIT 100;" % dbview.quote_ident(self.names[sel[0]]), wrap=False))

    def _swap(self, con, path, write):
        old, self.con = self.con, con
        try:
            old.close()
        except sqlite3.Error:
            pass
        self.db_path = path
        self.write_var.set(write)
        self.allow.configure(state="normal" if path else "disabled")
        self._refresh_objects()
        self._title()

    def new_scratch(self):
        if self.busy():
            return False
        self._swap(scratch(), None, True)
        self.say("A new empty scratch database. It disappears when this window closes.")
        return True

    def open_database(self, path=None):
        if self.busy():
            return False
        path = path or filedialog.askopenfilename(parent=self.root, title="Open a SQLite database",
                                                  filetypes=[("SQLite database", "*.sqlite *.sqlite3 *.db *.db3 *.s3db"), ("All files", "*.*")])
        if not path:
            return False
        try:
            con = open_file(path)
        except SqlError as e:
            self.say(str(e))
            return False
        self._swap(con, path, False)
        self.say("Opened %s read-only. Tick \"Allow changes\" if the script should change it." % Path(path).name)
        return True

    def write_toggled(self):
        if not self.db_path:
            self.write_var.set(True)
            return
        want = self.write_var.get()
        if want and not messagebox.askyesno("Allow changes", "Scripts you run will change %s for good.\nA script that fails changes nothing.\n\n"
                                            "Allow changes?" % Path(self.db_path).name, icon="warning", parent=self.root):
            self.write_var.set(False)
            return
        try:
            con = open_file(self.db_path, want)
        except SqlError as e:
            self.write_var.set(not want)
            self.say(str(e))
            return
        self._swap(con, self.db_path, want)

    # ------------------------------------------------------------------ running
    def busy(self):
        if self.worker is not None:
            self.say("A script is still running - press Stop first.")
            return True
        return False

    def say(self, text):
        self.status.configure(text=text)

    def run_all(self):
        return self.run(self.editor.get("1.0", "end-1c"))

    def run_selection(self):
        try:
            chosen = self.editor.get("sel.first", "sel.last")
        except tk.TclError:
            chosen = ""
        return self.run(selection_or_all(self.editor.get("1.0", "end-1c"), chosen))

    def run(self, sql):
        if self.busy():
            return False
        self.cancel = threading.Event()
        box = {}
        con, cancel = self.con, self.cancel

        def work():
            try:
                box["out"] = run_script(con, sql, cancel)
            except Exception as e:                                    # noqa: BLE001 - a worker must always report back
                out = Outcome()
                out.ok = False
                out.log.append("%s: %s" % (e.__class__.__name__, e))
                box["out"] = out

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self.run_btn.configure(state="disabled")
        self.sel_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.say("Running ...")
        self._wait(box)
        return True

    def _wait(self, box):
        if not self.alive:
            return
        if "out" not in box:
            self.poll_job = self.root.after(60, lambda: self._wait(box))
            return
        self.worker = None
        self.poll_job = None
        self.run_btn.configure(state="normal")
        self.sel_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.show_outcome(box["out"])

    def stop(self):
        self.cancel.set()
        try:
            self.con.interrupt()
        except sqlite3.Error:
            pass

    def show_outcome(self, out):
        self.result = out
        if out.cols is not None:
            self._fill(out.cols or ["(no columns)"], out.rows)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("1.0", "\n".join(out.log))
        self.log.configure(state="disabled")
        self.say(("Done. " if out.ok else "Stopped with a problem. ") + (out.log[-1] if out.log else ""))
        self._refresh_objects()

    def _fill(self, cols, rows):
        g = self.grid
        g.delete(*g.get_children())
        ids = ["c%d" % i for i in range(len(cols))]
        g.configure(columns=ids)
        for i, (cid, name) in enumerate(zip(ids, cols)):
            g.heading(cid, text=name)
            widest = max([len(name)] + [len(r[i]) for r in rows[:60]])
            g.column(cid, width=max(60, min(360, widest * 8 + 16)), stretch=False)
        for r in rows:
            g.insert("", "end", values=r)

    # ------------------------------------------------------------------ files
    def save_script(self):
        try:
            Path(self.path).write_text(self.editor.get("1.0", "end-1c"), encoding="utf-8")
        except OSError as e:
            self.say("Couldn't save: %s" % e)
            return False
        self.dirty = False
        self._title()
        self.say("Saved %s." % Path(self.path).name)
        return True

    def save_csv(self):
        out = self.result
        if out is None or out.cols is None:
            self.say("Run a query first - there is no table to save.")
            return False
        dest = filedialog.asksaveasfilename(parent=self.root, defaultextension=".csv", filetypes=[("CSV file", "*.csv")],
                                            initialfile=Path(self.path).stem + ".csv")
        if not dest:
            return False
        dbview.export_csv(out.cols, out.rows, dest)
        self.say("Saved %s rows." % format(len(out.rows), ","))
        return True

    def can_close(self):
        """False when the person chose to keep the window (unsaved script)."""
        if not self.dirty:
            return True
        ans = messagebox.askyesnocancel("Toolbox SQL viewer", "Save changes to %s?" % Path(self.path).name, parent=self.root)
        if ans is None:
            return False
        return self.save_script() if ans else True

    def destroy(self):
        self.alive = False
        self.cancel.set()
        if self.poll_job is not None:
            try:
                self.root.after_cancel(self.poll_job)
            except tk.TclError:
                pass
        try:
            self.con.interrupt()
            self.con.close()
        except sqlite3.Error:
            pass
        try:
            self.frame.destroy()
        except Exception:                                             # noqa: BLE001
            pass
