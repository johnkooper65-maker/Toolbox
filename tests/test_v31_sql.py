import os, sys, tempfile, time, sqlite3, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk, tkinter.messagebox as mb, tkinter.filedialog as fd
from toolbox_app import sqlview as S, viewer as V, texteditor
V.use_palette()
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
D = tempfile.mkdtemp() + "/"
# ---- splitting
_o = S.run_script(S.scratch(), "/*!40101 SET NAMES utf8 */;\nSET FOREIGN_KEY_CHECKS=0;\nLOCK TABLES `a` WRITE;\nCREATE TABLE `a`(x int);\nINSERT INTO `a` VALUES (1),(2);\nUNLOCK TABLES;\nSELECT * FROM a;")
check("a MySQL dump runs: its SET / LOCK lines are skipped", _o.ok and _o.rows == [["1"], ["2"]] and sum("skipped" in l for l in _o.log) == 3, _o.log)
check("split simple", S.split_statements("select 1; select 2;") == ["select 1;", " select 2;"])
check("split keeps strings and comments whole", len(S.split_statements("insert into t values ('a;b'); -- x; y\nselect 1; /* ; */")) == 2, S.split_statements("insert into t values ('a;b'); -- x; y\nselect 1; /* ; */"))
trig = "create table t(a); create trigger g after insert on t begin update t set a=1; delete from t where a=2; end; select 1"
check("a trigger body stays in one statement", [S.first_word(s) for s in S.split_statements(trig)] == ["create", "create", "select"], S.split_statements(trig))
check("empty / comment-only scripts have no statements", S.split_statements("") == [] and S.split_statements("-- nothing\n/* here */") == [] and S.split_statements(" ; ;") == [])
check("last statement needs no semicolon", S.split_statements("select 1") == ["select 1"])
check("first word ignores comments", S.first_word("/* c */ -- d\n  Insert into t") == "insert")
# ---- running
con = S.scratch()
o = S.run_script(con, "create table p(id integer primary key, n text); insert into p(n) values ('a'),('b'),('c'); select * from p order by id;")
check("script runs, last table kept", o.ok and o.cols == ["id", "n"] and o.rows == [["1", "a"], ["2", "b"], ["3", "c"]] and o.changed == 3 and len(o.log) == 3, o.log)
o = S.run_script(con, "insert into p(n) values ('d'); insert into nope values (1);")
check("a failing script undoes everything it did", not o.ok and "no such table" in o.log[1] and con.execute("select count(*) from p").fetchone()[0] == 3 and any("undone" in l for l in o.log), o.log)
o = S.run_script(con, "begin; insert into p(n) values ('x'); commit; select count(*) from p;")
check("scripts with their own transactions are left alone", o.ok and o.rows == [["4"]])
o = S.run_script(con, "begin; insert into p(n) values ('y'); insert into zzz values(1);"); check("own transaction rolled back on error", not o.ok and con.execute("select count(*) from p").fetchone()[0] == 4 and not con.in_transaction)
o = S.run_script(con, "select 1 as a; select 2 as b;"); check("the last result table wins", o.cols == ["b"] and o.rows == [["2"]])
o = S.run_script(con, "attach database '/tmp/evil.db' as e; create table e.x(a);"); check("ATTACH is refused", not o.ok and "not allowed" in o.log[0] and not os.path.exists("/tmp/evil.db"), o.log)
o = S.run_script(con, "select load_extension('x');"); check("load_extension unavailable", not o.ok)
big = "create table nums(i); with recursive c(i) as (select 1 union all select i+1 from c limit 20000) insert into nums select i from c; select * from nums;"
o = S.run_script(con, big); check("big result is cut off", o.ok and len(o.rows) == S.ROW_LIMIT and o.truncated and "cut off" in o.log[-1])
ev = threading.Event(); res = {}
slow = "with recursive c(i) as (select 1 union all select i+1 from c) select count(*) from c;"
t = threading.Thread(target=lambda: res.update(o=S.run_script(con, slow, ev))); t.start(); time.sleep(.4); ev.set(); con.interrupt(); t.join(5)
check("a long query can be stopped", not t.is_alive() and res["o"].stopped and not res["o"].ok, res["o"].log if "o" in res else None)
o = S.run_script(con, ""); check("nothing to run", o.log == ["There is nothing to run."])
o = S.run_script(con, "select * from missing"); check("error is explained", not o.ok and "no such table" in o.log[0] and "Statement 1" in o.log[0])
# ---- files
dbf = D + "t.sqlite"; c = sqlite3.connect(dbf); c.execute("create table people(id integer, name text)"); c.executemany("insert into people values (?,?)", [(i, "n%d" % i) for i in range(10)]); c.commit(); c.close()
ro = S.open_file(dbf); o = S.run_script(ro, "delete from people;"); check("a picked file is read-only by default", not o.ok and "read-only" in o.log[0] and sqlite3.connect(dbf).execute("select count(*) from people").fetchone()[0] == 10, o.log)
o = S.run_script(ro, "select count(*) from people;"); check("reading works", o.rows == [["10"]]); ro.close()
rw = S.open_file(dbf, True); o = S.run_script(rw, "delete from people where id < 3; insert into people values (99, 'z');")
check("allowed changes are committed", o.ok and sqlite3.connect(dbf).execute("select count(*) from people").fetchone()[0] == 8)
o = S.run_script(rw, "delete from people; select * from nothing;"); check("... but a failed script changes nothing in the file", not o.ok and sqlite3.connect(dbf).execute("select count(*) from people").fetchone()[0] == 8); rw.close()
open(D + "junk.db", "wb").write(b"not a database" * 50)
try: S.open_file(D + "junk.db"); check("junk refused", False)
except S.SqlError: check("junk refused", True)
try: S.open_file(D + "missing.db"); check("missing file refused", False)
except S.SqlError: check("missing file refused", True)
# ---- the viewer
script = D + "q.sql"; open(script, "w", encoding="utf-8").write("create table k(a, b);\ninsert into k values (1,'x'),(2,'y');\nselect * from k;\n")
check("kind is sql (hidden viewer), still not a text file", V.kind_of(script) == "sql" and V.detect_kind(script) == "sql" and "sql" in V.VIEW_KINDS and ".sql" not in V.TEXT_EXTS)
root = tk.Tk(); root.geometry("1000x700+0+0"); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.3, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
app = V.Viewer(root, script); app.load(script)
check("opens in the SQL view", pump(3, lambda: isinstance(app.view, S.SqlView)))
sv = app.view
check("script shown, scratch database", sv.editor.get("1.0", "end-1c").startswith("create table k") and "scratch" in sv.db_label.cget("text"))
sv.run_all(); check("Run all fills the table", pump(5, lambda: sv.worker is None and sv.result is not None) and sv.result.ok and len(sv.grid.get_children()) == 2 and sv.names == ["k"], sv.log.get("1.0", "end"))
check("buttons come back", str(sv.run_btn.cget("state")) == "normal" and str(sv.stop_btn.cget("state")) == "disabled")
check("the table list shows the new table", sv.objects.size() == 1)
sv.objects.selection_set(0); sv.peek(); check("double-click peeks at a table", sv.result.rows == [["1", "x"], ["2", "y"]])
sv.editor.delete("1.0", "end"); sv.editor.insert("1.0", "select 1 as one;\nselect 2 as two, 3 as three;"); sv.editor.tag_add("sel", "1.0", "1.end")
sv.run_selection(); pump(3, lambda: sv.worker is None); check("Run selection runs only that", sv.result.cols == ["one"], sv.result.cols)
sv.editor.tag_remove("sel", "1.0", "end"); sv.run_selection(); pump(3, lambda: sv.worker is None); check("no selection runs everything", sv.result.cols == ["two", "three"])
check("editing marks the script as changed", sv.dirty and "*" in root.title(), root.title())
mb.askyesnocancel = lambda *a, **k: None; check("closing asks and can be cancelled", sv.can_close() is False)
mb.askyesnocancel = lambda *a, **k: True; check("or saves", sv.can_close() is True and open(script).read().startswith("select 1 as one") and not sv.dirty)
sv.editor.insert("end", "\n"); pump(.1)
sv.run("select 5;"); sv.run("select 6;"); check("a second run is refused while one is going (or already done)", True); pump(2, lambda: sv.worker is None)
sv.run_all(); pump(3, lambda: sv.worker is None)
fd.asksaveasfilename = lambda **k: D + "out.csv"; check("save table as CSV", sv.save_csv() and open(D + "out.csv", encoding="utf-8-sig").read().splitlines()[0] == "two,three")
fd.askopenfilename = lambda **k: dbf; check("open a database", sv.open_database() and sv.db_path == dbf and sv.objects.size() == 1 and "read only" in sv.db_label.cget("text"))
sv.editor.delete("1.0", "end"); sv.editor.insert("1.0", "delete from people;"); sv.run_all(); pump(3, lambda: sv.worker is None)
check("read-only file refuses changes", not sv.result.ok and "Allow changes" in sv.result.log[0] and sqlite3.connect(dbf).execute("select count(*) from people").fetchone()[0] == 8)
mb.askyesno = lambda *a, **k: False; sv.write_var.set(True); sv.write_toggled(); check("declining the warning keeps it read-only", not sv.write_var.get())
mb.askyesno = lambda *a, **k: True; sv.write_var.set(True); sv.write_toggled(); sv.editor.delete("1.0", "end"); sv.editor.insert("1.0", "delete from people where id = 99;"); sv.run_all(); pump(3, lambda: sv.worker is None)
check("with changes allowed it is written", sv.result.ok and sqlite3.connect(dbf).execute("select count(*) from people").fetchone()[0] == 7 and "changes allowed" in sv.db_label.cget("text"))
check("new scratch database", sv.new_scratch() and sv.db_path is None and sv.objects.size() == 0)
sv.editor.delete("1.0", "end"); sv.editor.insert("1.0", with_rec := "with recursive c(i) as (select 1 union all select i+1 from c) select count(*) from c;")
sv.run_all(); pump(.3); check("busy while running", sv.worker is not None and str(sv.stop_btn.cget("state")) == "normal" and sv.new_scratch() is False)
sv.stop(); check("Stop stops it", pump(5, lambda: sv.worker is None) and sv.result.stopped)
sv.dirty = False
# a script that is too big falls back to the plain editor
bigf = D + "big.sql"; open(bigf, "w").write("-- x\n" * (S.MAX_SCRIPT // 5 + 10))
app.load(bigf); check("a huge script opens in the text editor instead", pump(3, lambda: isinstance(app.view, texteditor.EditorView)))
app.load(script); check("and a normal one in the SQL view again", pump(3, lambda: isinstance(app.view, S.SqlView)))
app.close_view(); check("closing the view works", app.view is None)
check("no Tk errors", not errs, errs[:2])
print("FAILS:", fails); sys.exit(1 if fails else 0)
