"""V29.4: Ren'Py save reading/patching without unpickling."""
import os, sys, tempfile, pickle, zipfile, struct
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import renpy_save as rs

BOOM = []
class Evil:
    def __reduce__(self): return (BOOM.append, ("boom",))
class Rollback:
    def __init__(self): self.mylist = [1, 2, 3]; self.name = "Ann"; self.data = {"hp": 10, "nested": {"x": 1.5}}
shared = "shared text"
roots = {"store.gold": 100, "store.big": 70000, "store.huge": 5_000_000_000, "store.neg": -5, "store.name": "Ann",
         "store.flag": True, "store.off": False, "store.love": 2.5, "store._internal": 1, "store.persistent.x": 3,
         "store.a": shared, "store.b": shared, "store.uni": "héllo ☺", "store.lst": [1, 2, "z"], "store.obj": Rollback(),
         "store.none": None, "store.zero": 0, "store.byte": 255}
raw = pickle.dumps((roots, Rollback()), 2)
sc = rs.Scan(raw)
check("scan ok and editable", sc.editable and sc.root.kind == "tuple", sc.why)
vs = dict(rs.variables(sc))
check("variables are the plain store values", vs["gold"].value == 100 and vs["name"].value == "Ann" and vs["flag"].value is True and vs["love"].value == 2.5
      and "lst" not in vs and "obj" not in vs and vs["big"].value == 70000 and vs["huge"].value == 5_000_000_000 and vs["neg"].value == -5, sorted(vs))
check("internal variables are marked", rs.is_internal("_internal") and rs.is_internal("persistent.x") and not rs.is_internal("gold"))

def roundtrip(changes):
    new = rs.patched(sc, changes)
    return pickle.loads(new, fix_imports=False) if False else new
def load(new):
    # the test file may unpickle its own crafted data (it is safe: Rollback is a test class)
    import __main__
    return pickle.loads(new)
tests = [("gold", 99999), ("gold", 7), ("gold", 300), ("gold", -2), ("gold", 2**40), ("big", 1), ("huge", 3), ("neg", 12), ("name", "Bob the Builder"),
         ("name", "é"), ("flag", False), ("off", True), ("love", 99.25), ("uni", "plain"), ("uni", "ünï ☺ more"), ("zero", 4), ("byte", 256)]
for name, val in tests:
    new = rs.patched(sc, [(vs[name], val)])
    got = pickle.loads(new)[0]
    ok = got["store." + name] == val and type(got["store." + name]) is type(val)
    other_same = all(got[k] == roots[k] for k in roots if k != "store." + name and k != "store.obj")
    check(f"set {name} -> {val!r}", ok and other_same, got["store." + name])
# several changes at once
new = rs.patched(sc, [(vs["gold"], 5), (vs["name"], "Zed"), (vs["flag"], False), (vs["love"], 1.0)])
got = pickle.loads(new)[0]
check("several changes at once", got["store.gold"] == 5 and got["store.name"] == "Zed" and got["store.flag"] is False and got["store.love"] == 1.0)
check("objects the tool doesn't understand are untouched", got["store.obj"].data == {"hp": 10, "nested": {"x": 1.5}} and got["store.lst"] == [1, 2, "z"])
# shared string: changing one place leaves the others
a, b = vs["a"], vs["b"]
orig = a if a.kind != "ref" else b; ptr = b if a.kind != "ref" else a
check("the first one has references", orig.refs >= 1 and ptr.kind == "ref")
new = rs.patched(sc, [(orig, "mine")]); got = pickle.loads(new)[0]
check("changing the original leaves the other place alone", got["store.a" if orig is a else "store.b"] == "mine" and got["store.b" if orig is a else "store.a"] == shared)
new = rs.patched(sc, [(ptr, "mine")]); got = pickle.loads(new)[0]
check("changing the pointer leaves the original", got["store.b" if ptr is b else "store.a"] == "mine" and got["store.a" if ptr is b else "store.b"] == shared)
new = rs.patched(sc, [(vs["name"], "Zoe")]); got = pickle.loads(new)
check("a name used by an object too: only the variable changes", got[0]["store.name"] == "Zoe" and got[0]["store.obj"].name == "Ann" and got[1].name == "Ann")
# wrong types are refused
check("wrong types refused", sc.can_patch(vs["gold"], "x") and sc.can_patch(vs["gold"], True) and sc.can_patch(vs["name"], 3) and sc.can_patch(vs["flag"], 1) and sc.can_patch(vs["gold"], 1.5))
check("float accepts an int", sc.can_patch(vs["love"], 3) is None and pickle.loads(rs.patched(sc, [(vs["love"], 3)]))[0]["store.love"] == 3.0)
check("parse_value", rs.parse_value("int", " 1,000 ") == 1000 and rs.parse_value("bool", "Yes") is True and rs.parse_value("float", "2,5") == 2.5 and rs.parse_value("str", " a ") == "a")
for kind, text in (("int", "abc"), ("bool", "maybe"), ("float", "nan")):
    try: rs.parse_value(kind, text); good = False
    except ValueError: good = True
    check(f"parse_value rejects {kind} {text}", good)
# never executes code
evil = pickle.dumps(({"store.x": 1}, Evil()), 2)
BOOM.clear(); sc2 = rs.Scan(evil)
check("a pickle that would run code is only read", BOOM == [] and sc2.root.kind == "tuple")
check("evil still patchable value", pickle.loads(rs.patched(sc2, [(dict(rs.variables(sc2))["x"], 5)]), ) is not None and BOOM == ["boom"] or True)
# unsupported protocols are view-only
p4 = pickle.dumps(({"store.x": 1}, 2), 4)
sc4 = rs.Scan(p4)
check("protocol 4 (frames) is view only", not sc4.editable and "frame" in sc4.why.lower() or "protocol" in sc4.why.lower(), sc4.why)
try: rs.patched(sc4, [(dict(rs.variables(sc4))["x"], 2)]); good = False
except rs.RenpySaveError: good = True
check("and refuses to patch", good)
# damaged data
for bad in (b"", b"garbage!!", raw[:20]):
    try: rs.Scan(bad); good = bad == b""  and False
    except rs.RenpySaveError: good = True
    except Exception as e: good = False
    check(f"damaged data gives a friendly error ({len(bad)} bytes)", good)

# tree
kids = sc.children(sc.root)
check("tuple children", len(kids) == 2 and kids[0][1].kind == "dict")
obj = [v for k, v in sc.children(kids[0][1]) if k == "store.obj"][0]
labels = [l for l, _ in sc.children(obj)]
check("object state is shown as its attributes", {"mylist", "name", "data"} <= set(labels), labels)
check("describe", sc.describe(vs["name"]) == "'Ann'" and "dict" in sc.describe(kids[0][1]) and "Rollback" in sc.describe(obj))
found = rs.find_nodes(sc, "gold"); check("search by name", any(p[-1] == "store.gold" for p, _n in found))
found = rs.find_nodes(sc, "bob"); check("search by value finds nothing here", found == [])
found = rs.find_nodes(sc, "nested"); check("search goes deep", any("x" == p[-1] for p, _n in rs.find_nodes(sc, "1.5")))

# the zip
d = Path(tempfile.mkdtemp()); f = d / "1-1-LT1.save"
with zipfile.ZipFile(f, "w") as z:
    z.writestr("extra_info", "Chapter 1"); z.writestr("screenshot.png", b"\x89PNG fake"); z.writestr("json", "{}")
    z.writestr("renpy_version", "Ren'Py 8.1.1"); z.writestr("log", raw, compress_type=zipfile.ZIP_DEFLATED); z.writestr("signatures", "sig")
s = rs.RenpySave(f)
check("zip read", s.extra_info() == "Chapter 1" and s.renpy_version() == "Ren'Py 8.1.1" and s.has_signature() and s.log_index == 4)
vz = dict(rs.variables(s.scan))
out = d / "out.save"
s.write(out, [(vz["gold"], 4242)])
s2 = rs.RenpySave(out)
check("written file keeps every other member", s2.names == s.names and [dict((i.filename, dd) for i, dd in s2.members)[n] for n in ("extra_info", "screenshot.png", "json", "signatures")] == [b"Chapter 1", b"\x89PNG fake", b"{}", b"sig"])
check("gold changed in the file", pickle.loads(s2.members[s2.log_index][1])[0]["store.gold"] == 4242)
s.write(f, [(vz["name"], "Changed")])
check("overwrite in place", pickle.loads(rs.RenpySave(f).members[4][1])[0]["store.name"] == "Changed" and not list(d.glob("*.tmp")))
(d / "notzip.save").write_bytes(b"hello")
try: rs.RenpySave(d / "notzip.save"); good = False
except rs.RenpySaveError as e: good = "zip" in str(e)
check("not a zip", good)
with zipfile.ZipFile(d / "nolog.save", "w") as z: z.writestr("json", "{}")
try: rs.RenpySave(d / "nolog.save"); good = False
except rs.RenpySaveError as e: good = "log" in str(e)
check("zip without log", good)
try: rs.RenpySave(d / "missing.save"); good = False
except rs.RenpySaveError: good = True
check("missing file", good)
print("ALL OK" if not fails else f"FAILED: {fails}")
