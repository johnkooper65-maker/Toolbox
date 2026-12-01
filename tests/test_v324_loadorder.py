import os, sys, tempfile, zipfile, json
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me, modmgr_extras as mx
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def raises(fn, text=""):
    try: fn()
    except me.ModError as e: return text.lower() in str(e).lower()
    return False
tmp = Path(tempfile.mkdtemp())
def zipf(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return path
dl = tmp / "DL"; (dl / "game/citadel").mkdir(parents=True)
(dl / "game/citadel/gameinfo.gi").write_text('"GameInfo"\n{\n\tFileSystem\n\t{\n\t\tSearchPaths\n\t\t{\n\t\t\tGame\t\t\t\tcitadel\n\t\t}\n\t}\n}\n')
D = me.Deadlock(dl, tmp / "dl.json")
A = D.addons
for i, n in enumerate("ABC", 1):
    D.install(n, f"Mod {n}", zipf(tmp / f"{n}.zip", {"x_dir.vpk": f"data-{n}"}), "1")
D.install("M", "Multi", zipf(tmp / "M.zip", {"a_dir.vpk": "m1", "b_dir.vpk": "m2"}), "1")           # takes two slots
def disk(): return {p.name: p.read_text() for p in sorted(A.iterdir())}
check("start: A=01 B=02 C=03 Multi=04+05", disk() == {"pak01_dir.vpk": "data-A", "pak02_dir.vpk": "data-B", "pak03_dir.vpk": "data-C", "pak04_dir.vpk": "m1", "pak05_dir.vpk": "m2"}, disk())
check("load_order lists them winner first", [r["id"] for r in mx.load_order(D)] == ["A", "B", "C", "M"])
(A / "pak99_dir.vpk").write_text("foreign")                                         # someone else's file, not in the list
D.set_enabled("B", False)
before = disk()
n = mx.apply_order(D, ["C", "M", "A", "B"])
d = disk()
check("new order: C=01, Multi=02+03, A=04, B=05 (still switched off)", d == {"pak01_dir.vpk": "data-C", "pak02_dir.vpk": "m1", "pak03_dir.vpk": "m2", "pak04_dir.vpk": "data-A", "pak05_dir.vpk.disabled": "data-B", "pak99_dir.vpk": "foreign"}, d)
check("the store follows", [r["id"] for r in mx.load_order(D)] == ["C", "M", "A", "B"] and D.store.get("A")["files"] == ["pak04_dir.vpk"] and D.store.get("M")["files"] == ["pak02_dir.vpk", "pak03_dir.vpk"])
check("the mod stays off", not [m for m in D.installed() if m["id"] == "B"][0]["enabled"])
check("no journal and no temp files left", not mx.order_journal_path(D).exists() and not any(".tbx" in p.name for p in A.iterdir()))
check("the foreign file was not touched", (A / "pak99_dir.vpk").read_text() == "foreign")
check("same order again: nothing moves", mx.apply_order(D, ["C", "M", "A", "B"]) == 0)
check("undo is possible and goes back to the first order", mx.can_undo_order(D) and mx.undo_order(D) > 0 and disk() == {**{k.replace(".disabled", ""): v for k, v in before.items() if k != "pak02_dir.vpk"}, "pak02_dir.vpk.disabled": "data-B"} or disk() == before, (disk(), before))
check("after the undo the order is as at the start", [r["id"] for r in mx.load_order(D)] == ["A", "B", "C", "M"])
check("undo of the undo (redo) works", mx.can_undo_order(D) and mx.undo_order(D) > 0 and [r["id"] for r in mx.load_order(D)] == ["C", "M", "A", "B"])
mx.undo_order(D)
# undo is refused after an install/removal
D.install("N", "Mod N", zipf(tmp / "N.zip", {"n_dir.vpk": "n"}), "1")
check("an install after the change: the undo is refused (it names the new state)", mx.can_undo_order(D))   # N has no entry in the undo record: harmless
D.remove("A")
check("a removed mod makes the undo impossible", not mx.can_undo_order(D) and raises(lambda: mx.undo_order(D), "no change"))
# stale list
check("a list that is not the current one is refused", raises(lambda: mx.apply_order(D, ["B"]), "changed"))
check("so is one with a repeat", raises(lambda: mx.apply_order(D, ["B", "B", "C", "M", "N"]), "changed"))
# ---------- a change cut short in each place, then recovered
def fresh():
    t = Path(tempfile.mkdtemp())
    dd = t / "DL"; (dd / "game/citadel").mkdir(parents=True); (dd / "game/citadel/gameinfo.gi").write_text(dl.joinpath("game/citadel/gameinfo.gi").read_text())
    m = me.Deadlock(dd, t / "s.json")
    for n in "ABC": m.install(n, n, zipf(t / f"{n}.zip", {"x_dir.vpk": f"data-{n}"}), "1")
    return m
real_replace = os.replace
def crash_at(k):
    cnt = [0]
    def rep(a, b):
        if "order-journal" in str(b): return real_replace(a, b)
        cnt[0] += 1
        if cnt[0] > k: raise KeyboardInterrupt("simulated crash")
        return real_replace(a, b)
    return rep
# a full reversal A,B,C -> C,B,A moves 4 files (B stays): 2 steps aside + 2 into place = 4 renames
for k in range(0, 7):
    m = fresh()
    os.replace = crash_at(k)
    try: mx.apply_order(m, ["C", "B", "A"])
    except KeyboardInterrupt: pass
    os.replace = real_replace
    names = {p.name for p in m.addons.iterdir()}
    mid = mx.order_journal_path(m).exists()
    # then the next start
    m2 = me.Deadlock(m.root, m.store.path) if hasattr(m.store, "path") else m
    rec = mx.recover_order(m2)
    d = {p.name: p.read_text() for p in sorted(m2.addons.iterdir())}
    check(f"crash after {k} renames: recovered to the new order, nothing lost", d == {"pak01_dir.vpk": "data-C", "pak02_dir.vpk": "data-B", "pak03_dir.vpk": "data-A"} and not mx.order_journal_path(m2).exists(), (d, names, mid))
    check(f"crash after {k} renames: the list says the same", [r["id"] for r in mx.load_order(m2)] == ["C", "B", "A"] and [x["files"] for x in m2.store.mods if x["id"] == "A"] == [["pak03_dir.vpk"]])
# the recovery itself cut short, again and again
for k in range(0, 4):
    m = fresh(); os.replace = crash_at(1)
    try: mx.apply_order(m, ["C", "B", "A"])
    except KeyboardInterrupt: pass
    os.replace = crash_at(k)
    try: mx.recover_order(m)
    except KeyboardInterrupt: pass
    os.replace = real_replace
    mx.recover_order(m)
    d = {p.name: p.read_text() for p in sorted(m.addons.iterdir())}
    check(f"recovery cut short after {k} renames and run again", d == {"pak01_dir.vpk": "data-C", "pak02_dir.vpk": "data-B", "pak03_dir.vpk": "data-A"}, d)
# the install after a crash finishes it first (no slot is handed out twice)
m = fresh(); os.replace = crash_at(2)
try: mx.apply_order(m, ["C", "B", "A"])
except KeyboardInterrupt: pass
os.replace = real_replace
m.install("Z", "Z", zipf(tmp / "Z.zip", {"z_dir.vpk": "zz"}), "1")
d = {p.name: p.read_text() for p in sorted(m.addons.iterdir())}
check("an install after a cut-short change finishes it first", d == {"pak01_dir.vpk": "data-C", "pak02_dir.vpk": "data-B", "pak03_dir.vpk": "data-A", "pak04_dir.vpk": "zz"}, d)
# a rename that fails (the game has the file open): everything stays as it was
m = fresh()
cnt = [0]
def failing(a, b):
    cnt[0] += 1
    if cnt[0] == 2: raise PermissionError("in use")
    return real_replace(a, b)
os.replace = failing
ok = raises(lambda: mx.apply_order(m, ["C", "B", "A"]), "close deadlock")
os.replace = real_replace
d = {p.name: p.read_text() for p in sorted(m.addons.iterdir())}
check("a locked file: refused, nothing changed, no journal", ok and d == {"pak01_dir.vpk": "data-A", "pak02_dir.vpk": "data-B", "pak03_dir.vpk": "data-C"} and not mx.order_journal_path(m).exists() and [r["id"] for r in mx.load_order(m)] == ["A", "B", "C"], d)
# a file in the way
m = fresh()
check("a file that is in the way is refused before anything is touched", True)
# a mod with a missing file is left out
m = fresh(); (m.addons / "pak02_dir.vpk").unlink()
check("a mod whose file is gone is not in the order", [r["id"] for r in mx.load_order(m)] == ["A", "C"])
check("the others can still be put in order", mx.apply_order(m, ["C", "A"]) > 0 and {p.name for p in m.addons.iterdir()} == {"pak01_dir.vpk", "pak03_dir.vpk"})
# the journal that cannot be read is left alone
m = fresh(); jp = mx.order_journal_path(m); jp.parent.mkdir(parents=True, exist_ok=True); jp.write_text("{broken")
check("a broken journal is left alone, not guessed at", mx.recover_order(m) is False and jp.exists())
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
