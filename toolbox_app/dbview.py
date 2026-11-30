"""A read-only viewer for SQLite database files (.sqlite, .sqlite3, .db, .db3, .s3db) inside the quick viewer's window.
Tables and views on the left, their rows (a page at a time, so a huge table opens at once), the structure, and a box for
looking things up with a SELECT. The file is opened read-only: nothing can be changed, even by a typed query."""
import re
import sqlite3
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from urllib.parse import quote

PAGE = 200
CELL_MAX = 240
QUERY_SECONDS = 8
QUERY_ROWS = 2000
MAGIC = b"SQLite format 3\x00"


class DbError(Exception):
    pass


# ================================================================ engine (no window)
def is_sqlite(path):
    try:
        with open(path, "rb") as f:
            return f.read(16) == MAGIC
    except OSError:
        return False


def open_ro(path):
    """A read-only connection. Raises DbError with a plain sentence."""
    uri = "file:" + quote(Path(path).resolve().as_posix(), safe="/:") + "?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=2)
        con.execute("PRAGMA query_only = ON")
        con.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.DatabaseError as e:
        raise DbError("This isn't a database this viewer can open (%s)." % e) from None
    except sqlite3.Error as e:
        raise DbError("The database can't be opened (%s)." % e) from None
    con.text_factory = lambda b: b.decode("utf-8", errors="replace")
    return con


def quote_ident(name):
    return '"' + str(name).replace('"', '""') + '"'


def list_objects(con):
    """[(kind, name, sql)] for tables and views (not SQLite's own bookkeeping tables), tables first."""
    rows = con.execute("SELECT type, name, sql FROM sqlite_master WHERE type IN ('table','view') "
                       "AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' ORDER BY type = 'view', name COLLATE NOCASE").fetchall()
    return [(r[0], r[1], r[2] or "") for r in rows]


def count_rows(con, name):
    try:
        return con.execute("SELECT count(*) FROM %s" % quote_ident(name)).fetchone()[0]
    except sqlite3.Error:
        return None


def columns_of(con, name):
    """[(name, type, notnull, default, primary_key)]"""
    return [(r[1], r[2], bool(r[3]), r[4], bool(r[5])) for r in con.execute("PRAGMA table_info(%s)" % quote_ident(name))]


def show_cell(v):
    if v is None:
        return "NULL"
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "<binary, %s bytes>" % format(len(v), ",")
    if isinstance(v, float):
        return repr(v)
    s = str(v).replace("\r", " ").replace("\n", " ↵ ")
    return s if len(s) <= CELL_MAX else s[:CELL_MAX] + "..."


def fetch_page(con, name, offset=0, limit=PAGE):
    """(column names, rows as lists of shown strings) for one page of a table or view."""
    cur = con.execute("SELECT * FROM %s LIMIT ? OFFSET ?" % quote_ident(name), (limit, offset))
    cols = [d[0] for d in cur.description]
    return cols, [[show_cell(v) for v in row] for row in cur.fetchall()]


FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|vacuum|reindex|analyze)\b", re.I)


def check_query(sql):
    """None if the text is one harmless SELECT-like statement, else a sentence on why not."""
    s = sql.strip().rstrip(";").strip()
    if not s:
        return "Type a query first."
    if ";" in s:
        return "One statement at a time, please."
    first = s.split(None, 1)[0].lower()
    if first not in ("select", "with", "pragma", "explain", "values"):
        return "Only SELECT queries can be run here (this viewer is read-only)."
    if first == "pragma" and "=" in s:
        return "This viewer is read-only, so settings can't be changed."
    if FORBIDDEN.search(re.sub(r"'[^']*'|\"[^\"]*\"", "", s)) and first != "explain":
        return "This viewer is read-only: that query would change the database."
    return None


def run_query(con, sql, limit=QUERY_ROWS, seconds=QUERY_SECONDS):
    """(columns, rows (shown strings), truncated). Raises DbError. A query that runs too long is stopped."""
    problem = check_query(sql)
    if problem:
        raise DbError(problem)
    deadline = time.time() + seconds
    con.set_progress_handler(lambda: 1 if time.time() > deadline else 0, 20000)
    try:
        cur = con.execute(sql.strip().rstrip(";"))
        cols = [d[0] for d in (cur.description or [])]
        rows = cur.fetchmany(limit + 1)
    except sqlite3.OperationalError as e:
        if "interrupt" in str(e).lower():
            raise DbError("That query took too long (over %d seconds) and was stopped." % seconds) from None
        raise DbError(str(e)) from None
    except sqlite3.Error as e:
        raise DbError(str(e)) from None
    finally:
        con.set_progress_handler(None, 0)
    return cols, [[show_cell(v) for v in r] for r in rows[:limit]], len(rows) > limit


def export_csv(cols, rows, path):
    import csv
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)


# ================================================================ the view
def dark_table_style(root, V, name):
    """Style `<name>.Treeview` and the scroll bars in the viewer's colours. Windows' own "vista" look ignores the colours
    (a white table and white scroll bars), so the plain "clam" look is used underneath."""
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    try:
        st.configure(name + ".Treeview", background=V.BG, foreground=V.FG, fieldbackground=V.BG, rowheight=22,
                     borderwidth=0, bordercolor=V.BG, lightcolor=V.BG, darkcolor=V.BG, focuscolor=V.BG)
        st.layout(name + ".Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        st.configure(name + ".Treeview.Heading", background=V.SURFACE, foreground=V.FG, relief="flat", borderwidth=0,
                     padding=(8, 4))
        st.map(name + ".Treeview", background=[("selected", V.ACCENT)], foreground=[("selected", "#ffffff")])
        st.map(name + ".Treeview.Heading", background=[("active", V.TRACK)])
        for sb in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
            st.configure(sb, background=V.SURFACE, troughcolor=V.BG, bordercolor=V.BG, arrowcolor=V.MUTED, relief="flat",
                         lightcolor=V.SURFACE, darkcolor=V.SURFACE, gripcount=0)
            st.map(sb, background=[("active", V.TRACK), ("pressed", V.TRACK)])
    except tk.TclError:
        pass


class DbView:
    def __init__(self, parent, viewer, path):
        from toolbox_app import viewer as V
        self.V = V
        self.v, self.root = viewer, viewer.root
        self.path = path
        self.alive = True
        self.con = open_ro(path)                                      # raises DbError -> the viewer falls back to the hex view
        self.objects = list_objects(self.con)
        self.current = None
        self.offset = 0
        self.total = 0
        self.cols, self.rows = [], []
        self.qcols = self.qrows = None
        self.frame = tk.Frame(parent, bg=V.BG)
        self.frame.pack(fill="both", expand=True)
        self._build()
        self.root.title(f"{Path(path).name}  -  Toolbox database viewer")
        if self.objects:
            self.select(0)

    def _build(self):
        V = self.V
        head = tk.Frame(self.frame, bg=V.SURFACE)
        head.pack(side="top", fill="x")
        tk.Label(head, text=Path(self.path).name, bg=V.SURFACE, fg=V.FG, font=("Segoe UI", 11, "bold"), padx=10, pady=6).pack(side="left")
        tk.Label(head, text="SQLite database - read only: nothing here can change the file", bg=V.SURFACE, fg=V.MUTED,
                 font=("Segoe UI", 9)).pack(side="left", padx=4)
        body = tk.PanedWindow(self.frame, orient="horizontal", bg=V.TRACK, sashwidth=4, bd=0)
        body.pack(side="top", fill="both", expand=True)
        left = tk.Frame(body, bg=V.BG)
        self.listbox = tk.Listbox(left, bg=V.BG, fg=V.FG, selectbackground=V.ACCENT, selectforeground="#ffffff", relief="flat",
                                  highlightthickness=0, font=("Segoe UI", 10), activestyle="none", exportselection=False, width=26)
        self.listbox.pack(fill="both", expand=True)
        for kind, name, _sql in self.objects:
            self.listbox.insert("end", ("view: " if kind == "view" else "") + name)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._picked())
        body.add(left, minsize=140)
        right = tk.Frame(body, bg=V.BG)
        body.add(right, minsize=300)
        tabs = tk.Frame(right, bg=V.SURFACE)
        tabs.pack(side="top", fill="x")
        self.tab = tk.StringVar(value="data")
        for text, val in (("Rows", "data"), ("Structure", "schema"), ("Query", "query")):
            tk.Radiobutton(tabs, text=text, variable=self.tab, value=val, command=self._show_tab, indicatoron=False, bg=V.SURFACE,
                           fg=V.FG, selectcolor=V.BG, activebackground=V.SURFACE, activeforeground=V.FG, bd=0, padx=14, pady=4,
                           font=("Segoe UI", 9)).pack(side="left", padx=1, pady=3)
        self.status = tk.Label(tabs, text="", bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9))
        self.status.pack(side="right", padx=10)
        self.pages = {}
        # rows page
        data = tk.Frame(right, bg=V.BG)
        nav = tk.Frame(data, bg=V.BG)
        nav.pack(side="top", fill="x")
        self.prev_btn = tk.Button(nav, text="< Previous", command=lambda: self.page(-1), bg=V.SURFACE, fg=V.FG, relief="flat", padx=8)
        self.prev_btn.pack(side="left", padx=4, pady=3)
        self.next_btn = tk.Button(nav, text="Next >", command=lambda: self.page(1), bg=V.SURFACE, fg=V.FG, relief="flat", padx=8)
        self.next_btn.pack(side="left", padx=2)
        self.where = tk.Label(nav, text="", bg=V.BG, fg=V.MUTED, font=("Segoe UI", 9))
        self.where.pack(side="left", padx=8)
        tk.Button(nav, text="Save these rows as CSV", command=self.save_csv, bg=V.SURFACE, fg=V.FG, relief="flat", padx=8).pack(side="right", padx=4)
        self.grid = self._make_tree(data)
        self.pages["data"] = data
        # structure page
        schema = tk.Frame(right, bg=V.BG)
        self.schema_text = tk.Text(schema, bg=V.BG, fg=V.FG, relief="flat", font=("Consolas", 10), wrap="none", state="disabled",
                                   highlightthickness=0, insertbackground=V.FG)
        self.schema_text.pack(fill="both", expand=True)
        self.pages["schema"] = schema
        # query page
        q = tk.Frame(right, bg=V.BG)
        top = tk.Frame(q, bg=V.BG)
        top.pack(side="top", fill="x")
        self.query = tk.Text(top, height=4, bg=V.SURFACE, fg=V.FG, insertbackground=V.FG, relief="flat", font=("Consolas", 10),
                             highlightthickness=1, highlightbackground=V.TRACK, highlightcolor=V.ACCENT)
        self.query.pack(side="left", fill="x", expand=True, padx=4, pady=4)
        self.query.bind("<Control-Return>", lambda e: (self.run(), "break")[1])
        tk.Button(top, text="Run (Ctrl+Enter)", command=self.run, bg=V.ACCENT, fg="#ffffff", relief="flat", padx=10).pack(side="right", padx=4)
        self.qgrid = self._make_tree(q)
        self.pages["query"] = q
        self._show_tab()

    def _make_tree(self, host):
        V = self.V
        dark_table_style(self.root, V, "Db")
        box = tk.Frame(host, bg=V.BG)
        box.pack(side="top", fill="both", expand=True)
        tree = ttk.Treeview(box, show="headings", style="Db.Treeview", selectmode="extended")
        ys = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
        xs = ttk.Scrollbar(box, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        tree.pack(side="left", fill="both", expand=True)
        return tree

    def _show_tab(self):
        for k, f in self.pages.items():
            f.pack_forget()
        self.pages[self.tab.get()].pack(side="top", fill="both", expand=True)

    # ------------------------------------------------------------------ data
    def _fill(self, tree, cols, rows):
        tree.delete(*tree.get_children())
        ids = [f"c{i}" for i in range(len(cols))]
        tree.configure(columns=ids)
        for cid, name in zip(ids, cols):
            tree.heading(cid, text=name)
        for i, (cid, name) in enumerate(zip(ids, cols)):
            widest = max([len(name)] + [len(r[i]) for r in rows[:60]])
            tree.column(cid, width=max(60, min(360, widest * 8 + 16)), stretch=False)
        for r in rows:
            tree.insert("", "end", values=r)

    def _picked(self):
        sel = self.listbox.curselection()
        if sel:
            self.select(sel[0], from_list=True)

    def select(self, index, from_list=False):
        kind, name, sql = self.objects[index]
        self.current = name
        self.offset = 0
        if not from_list:
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(index)
        cols = columns_of(self.con, name)
        lines = [sql.strip() or "(no definition)", "", "Columns:"]
        for c in cols:
            extra = ("  PRIMARY KEY" if c[4] else "") + ("  NOT NULL" if c[2] else "") + (f"  DEFAULT {c[3]}" if c[3] is not None else "")
            lines.append(f"  {c[0]:<24} {c[1] or '(any)'}{extra}")
        idx = [r[0] for r in self.con.execute("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (name,))]
        if idx:
            lines += ["", "Indexes:"] + ["  " + s for s in idx]
        self.schema_text.configure(state="normal")
        self.schema_text.delete("1.0", "end")
        self.schema_text.insert("1.0", "\n".join(lines))
        self.schema_text.configure(state="disabled")
        self.total = count_rows(self.con, name) or 0
        self.load_page()

    def load_page(self):
        try:
            self.cols, self.rows = fetch_page(self.con, self.current, self.offset)
        except sqlite3.Error as e:
            self.cols, self.rows = ["error"], [[str(e)]]
        self._fill(self.grid, self.cols, self.rows)
        last = min(self.total, self.offset + len(self.rows))
        self.where.configure(text=(f"rows {self.offset + 1:,} - {last:,} of {self.total:,}" if self.rows else "no rows"))
        self.prev_btn.configure(state="normal" if self.offset > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.offset + PAGE < self.total else "disabled")
        self.status.configure(text=f"{len(self.objects)} tables and views")

    def page(self, d):
        new = self.offset + d * PAGE
        if 0 <= new < max(1, self.total):
            self.offset = new
            self.load_page()

    def run(self):
        sql = self.query.get("1.0", "end")
        try:
            cols, rows, cut = run_query(self.con, sql)
        except DbError as e:
            self.status.configure(text=str(e))
            self._fill(self.qgrid, ["message"], [[str(e)]])
            return None
        self.qcols, self.qrows = cols, rows
        self._fill(self.qgrid, cols or ["(no columns)"], rows)
        self.status.configure(text=f"{len(rows):,} rows" + (f" (showing the first {QUERY_ROWS:,})" if cut else ""))
        return cols, rows

    def save_csv(self):
        from tkinter import filedialog
        use_query = self.tab.get() == "query" and self.qrows is not None
        cols, rows = (self.qcols, self.qrows) if use_query else (self.cols, self.rows)
        dest = filedialog.asksaveasfilename(parent=self.root, defaultextension=".csv", filetypes=[("CSV file", "*.csv")],
                                            initialfile=(self.current or "rows") + ".csv")
        if dest:
            export_csv(cols, rows, dest)
            self.status.configure(text=f"Saved {len(rows):,} rows")

    def destroy(self):
        self.alive = False
        try:
            self.con.close()
        except Exception:                                             # noqa: BLE001
            pass
        try:
            self.frame.destroy()
        except Exception:                                             # noqa: BLE001
            pass
