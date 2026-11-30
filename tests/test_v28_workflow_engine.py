import os, sys, tempfile, time, zipfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image
from toolbox_app import core, workflow_engine as we, malware_engine as me
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = Path(tempfile.mkdtemp())
src = T / "src"; src.mkdir()
for n in ("a.png", "b.jpg"): Image.new("RGB", (400, 200), "red").save(src / n)
(src / "doc.txt").write_text("hello"); (src / "movie.mp4").write_bytes(b"x" * 10); (src / "old.log").write_text("old")
os.utime(src / "old.log", (time.time() - 200 * 86400,) * 2)
logs = []
def run(wf, **k): return we.run(wf, log=logs.append, **k)

def chain(*steps):
    wf = we.new_workflow("t"); wf["nodes"] = []; prev = None
    for bid, params in steps:
        n = we.new_node(bid, len(wf["nodes"]) * 200, 0); n["params"].update(params); wf["nodes"].append(n)
        if prev: assert we.add_edge(wf, prev["id"], we.outs_of(prev)[0], n["id"]) is None
        prev = n
    return wf

check("blocks registered", len(we.BLOCKS) >= 20 and all(b["cat"] in we.CAT_COLOR for b in we.BLOCKS.values()))
wf = chain(("folder", {"folder": str(src)}), ("f_ext", {"exts": "png, jpg"}), ("copy", {"dest": str(T / "out")}))
r = run(wf, dry=True)
check("dry run changes nothing", r["ok"] and not (T / "out").exists() and r["changes"] == 2, (r, logs[-4:]))
r = run(wf)
check("copy only pictures", r["ok"] and sorted(os.listdir(T / "out")) == ["a.png", "b.jpg"], os.listdir(T / "out") if (T/"out").exists() else None)
r = run(wf)
check("name clash gets (1)", sorted(os.listdir(T / "out")) == ["a (1).png", "a.png", "b (1).jpg", "b.jpg"], os.listdir(T / "out"))

# branching: filter other -> zip
wf = we.new_workflow("br"); wf["nodes"] = []
a = we.new_node("folder", 0, 0); a["params"]["folder"] = str(src)
f = we.new_node("f_ext", 200, 0); f["params"]["exts"] = "png jpg"
mv = we.new_node("move", 400, -50); mv["params"]["dest"] = str(T / "pics")
z = we.new_node("zip", 400, 50); z["params"].update({"dest": str(T / "zips"), "name": "rest"})
wf["nodes"] = [a, f, mv, z]
we.add_edge(wf, a["id"], "out", f["id"]); we.add_edge(wf, f["id"], "match", mv["id"]); we.add_edge(wf, f["id"], "other", z["id"])
r = run(wf)
zf = list((T / "zips").glob("*.zip"))
check("branches both run", r["ok"] and len(zf) == 1 and sorted(zipfile.ZipFile(zf[0]).namelist()) == ["doc.txt", "movie.mp4", "old.log"] and sorted(os.listdir(T / "pics")) == ["a.png", "b.jpg"],
      (zf, os.listdir(T / "pics") if (T/"pics").exists() else None))

# rename, img convert, sort, age
src2 = T / "s2"; src2.mkdir()
Image.new("RGBA", (800, 400), (0, 255, 0, 128)).save(src2 / "x.png")
wf = chain(("folder", {"folder": str(src2)}), ("img", {"fmt": "jpg", "side": 100, "quality": 80, "dest": ""}), ("rename", {"pattern": "pic_{n}.{ext}"}))
r = run(wf)
check("convert+rename", r["ok"] and sorted(os.listdir(src2)) == ["pic_1.jpg", "x.png"], os.listdir(src2))
im = Image.open(src2 / "pic_1.jpg"); check("shrunk to 100 longest side", im.size == (100, 50) and im.format == "JPEG", im.size)
wf = chain(("folder", {"folder": str(src)}), ("f_age", {"mode": "older than", "days": 90}), ("bin", {}))
r = run(wf); check("old file thrown into bin folder", r["ok"] and not (src / "old.log").exists() and list((core.DATA_DIR / "workflow_bin").rglob("old.log")))
wf = chain(("folder", {"folder": str(src)}), ("sort", {"dest": str(T / "sorted")}))
r = run(wf); check("sort by type", sorted(os.listdir(T / "sorted")) == ["Documents", "Videos"], os.listdir(T / "sorted"))

# scan with fake scanner + quarantine off
src3 = T / "s3"; src3.mkdir(); (src3 / "bad.exe").write_bytes(b"MZ"); (src3 / "ok.txt").write_text("x")
def fake(path): return {"path": path, "verdict": me.CLEAN if path.endswith(".txt") else me.MALICIOUS, "label": "x", "reason": "r"}
wf = we.new_workflow("sc"); wf["nodes"] = []
a = we.new_node("folder", 0, 0); a["params"]["folder"] = str(src3)
sc = we.new_node("scan", 200, 0); sc["params"]["quarantine"] = False
c = we.new_node("copy", 400, 0); c["params"]["dest"] = str(T / "safe")
fl = we.new_node("logfile", 400, 100); fl["params"]["path"] = str(T / "flagged.txt")
wf["nodes"] = [a, sc, c, fl]
we.add_edge(wf, a["id"], "out", sc["id"]); we.add_edge(wf, sc["id"], "clean", c["id"]); we.add_edge(wf, sc["id"], "flagged", fl["id"])
r = run(wf, hooks={"scan": fake})
check("scan splits clean and flagged", os.listdir(T / "safe") == ["ok.txt"] and (T / "flagged.txt").read_text().strip() == "bad.exe", logs[-6:])

# errors don't crash; problems
wf = chain(("folder", {"folder": str(T / "nope")}), ("notify", {}))
r = run(wf); check("missing folder is a reported problem, not a crash", not r["ok"] and r["errors"] == 1)
wf = chain(("folder", {"folder": ""}), ("move", {"dest": ""}))
check("problems lists empty settings", len(we.problems(wf)) == 2, we.problems(wf))
r = run(wf); check("won't run with problems", not r["ok"] and r["ran"] == 0)
wf = we.new_workflow("c"); n2 = we.new_node("wait", 100, 0); n3 = we.new_node("wait", 200, 0); wf["nodes"] += [n2, n3]
check("connect ok", we.add_edge(wf, n2["id"], "out", n3["id"]) is None)
check("no circle", "circle" in (we.add_edge(wf, n3["id"], "out", n2["id"]) or ""))
check("no self connect", we.add_edge(wf, n2["id"], "out", n2["id"]) is not None)
check("start has no entrance", we.add_edge(wf, n2["id"], "out", wf["nodes"][0]["id"]) is not None)
check("no duplicates", we.add_edge(wf, n2["id"], "out", n3["id"]) is not None)
# insert on edge / remove node
wf = chain(("folder", {"folder": str(src)}), ("notify", {}))
e = wf["edges"][0]; mid = we.insert_on_edge(wf, e, "f_ext", 100, 0)
check("insert on edge", len(wf["edges"]) == 2 and any(x["to"] == mid["id"] for x in wf["edges"]) and any(x["from"] == mid["id"] for x in wf["edges"]))
we.remove_node(wf, mid["id"]); check("remove node removes its edges", len(wf["edges"]) == 0 and len(wf["nodes"]) == 2)

# stop
import threading
wf = chain(("start", {}), ("wait", {"seconds": 30}))
ev = threading.Event(); t0 = time.time(); threading.Timer(0.4, ev.set).start()
r = run(wf, cancel=ev); check("stop works", r.get("stopped") and time.time() - t0 < 5)

# watch
w = we.Watch(str(src2), "*.txt"); (src2 / "pre.txt").write_text("a")
check("existing files are not new", w.poll() == [])
(src2 / "new.txt").write_text("hi")
check("grows/settles: first sight not ready", w.poll() == [])
check("second look: ready once", w.poll() == [str(src2 / "new.txt")] and w.poll() == [])
wf = chain(("watch", {"folder": str(src2), "pattern": "*.txt"}), ("copy", {"dest": str(T / "wcopy")}))
r = run(wf, start_node=wf["nodes"][0]["id"], start_items=[str(src2 / "new.txt")])
check("run from a watch trigger with given files", os.listdir(T / "wcopy") == ["new.txt"])
r = run(wf); check("manual run of watch uses folder contents", sorted(os.listdir(T / "wcopy")) == ["new (1).txt", "new.txt", "pre (1).txt"] or len(os.listdir(T / "wcopy")) >= 3, os.listdir(T / "wcopy"))

# storage
wf = chain(("folder", {"folder": str(src)}), ("notify", {})); wf["name"] = "Mine"
check("save/load", we.save_one(wf) and [w["name"] for w in we.load_all()] == ["Mine"])
wf["name"] = "Mine2"; we.save_one(wf); check("replace by id", [w["name"] for w in we.load_all()] == ["Mine2"])
we.store_path().write_text("{broken"); check("broken file -> empty", we.load_all() == [])
we.save_one(wf); we.delete_one(wf["id"]); check("delete", we.load_all() == [])
for name, mk in we.templates().items():
    w = mk(); check(f"template {name} builds & has only known blocks", all(n["type"] in we.BLOCKS for n in w["nodes"]) and w["edges"])
check("summary", we.summary(we.new_node("every")) == "every 60 min")
print("ALL OK" if not fails else f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
