import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import menulayout as ml
fails = []
def check(c, m, extra=""):
    if not c: fails.append(m); print("FAIL", m, extra)
items = [(k, 1, 1) for k in "abcdefg"]
r, rows = ml.resolve(items, {}, 3)
check(r == {"a": (0, 0), "b": (0, 1), "c": (0, 2), "d": (1, 0), "e": (1, 1), "f": (1, 2), "g": (2, 0)} and rows == 3, "default flow", r)
r, rows = ml.resolve(items, {"c": [0, 2], "d": [3, 1]}, 3)
check(r["d"] == (3, 1) and r["c"] == (0, 2) and rows == 4, "preferred places kept", r)
check(len(set(r.values())) == 7, "no two share a cell", r)
r, _ = ml.resolve(items, {"a": [2, 2]}, 3)
check(r["a"] == (2, 2) and r["b"] == (0, 0), "moved item leaves a hole that the next takes", r)
# two want the same cell
r, _ = ml.resolve(items, {"a": [1, 1], "b": [1, 1]}, 3)
check(r["a"] == (1, 1) and r["b"] != (1, 1), "collision: first wins", r)
# preference outside the grid is only a preference
r, _ = ml.resolve(items, {"a": [0, 5]}, 3)
check(r["a"][1] < 3, "outside grid falls back", r)
r2, _ = ml.resolve(items, {"a": [0, 5]}, 8)
check(r2["a"] == (0, 5), "returns when wide enough", r2)
# wide / tall widgets
items2 = [("a", 1, 1), ("widget:w1", 2, 2), ("b", 1, 1), ("c", 1, 1), ("d", 1, 1)]
r, rows = ml.resolve(items2, {}, 3)
check(r["a"] == (0, 0) and r["widget:w1"] == (1, 0) or r["widget:w1"] == (0, 1), "widget placed", r)
occ = ml.occupancy(r, items2)
check(len(occ) == 4 + 4, "cells covered", len(occ))
check(all(occ[(rr, cc)] == "widget:w1" for rr in range(r["widget:w1"][0], r["widget:w1"][0] + 2) for cc in range(r["widget:w1"][1], r["widget:w1"][1] + 2)), "widget covers 2x2")
r, _ = ml.resolve([("widget:w", 2, 1), ("a", 1, 1)], {}, 1)
check(r["widget:w"] == (0, 0), "widget never wider than the grid", r)
r, _ = ml.resolve([], {}, 3); check(r == {}, "empty")
r, _ = ml.resolve(items, {"a": "junk", "b": [1], "c": [True, False], "d": None}, 3); check(len(set(r.values())) == 7, "junk places ignored")
# fits_at
occ = ml.occupancy(*[ml.resolve(items, {}, 3)[0], items])
check(ml.fits_at(occ, 2, 1, 1, 1, 3) and not ml.fits_at(occ, 0, 0, 1, 1, 3) and ml.fits_at(occ, 0, 0, 1, 1, 3, ignore="a") and not ml.fits_at(occ, 2, 2, 2, 1, 3) and not ml.fits_at(occ, -1, 0, 1, 1, 3), "fits_at")
# cell_at / zone
check(ml.cell_at(50, 50, 10, 10, 100, 100, 3) == (0, 0) and ml.cell_at(250, 150, 10, 10, 100, 100, 3) == (1, 2) and ml.cell_at(400, 50, 10, 10, 100, 100, 3) is None and ml.cell_at(5, 50, 10, 10, 100, 100, 3) is None, "cell_at")
check(ml.zone(50, 50, 0, 0, 100, 100) == "center" and ml.zone(5, 50, 0, 0, 100, 100) == "edge" and ml.zone(50, 95, 0, 0, 100, 100) == "edge", "zone")
# folders
c = {"place": {"a": [0, 0], "b": [0, 1]}}
fid = ml.make_folder(c, "a", "b", "My apps")
check(fid and ml.folder_by_id(c, fid)["keys"] == ["b", "a"] and c["place"] == {"folder:" + fid: [0, 1]}, "make folder takes target place", (fid, c))
check(ml.folder_of(c, "a")["id"] == fid and ml.folder_of(c, "z") is None, "folder_of")
check(ml.make_folder(c, "a", "z") is None, "a tile already in a folder can't start another")
check(ml.make_folder(c, "z", "z") is None and ml.make_folder(c, "folder:x", "z") is None and ml.make_folder(c, "widget:w", "z") is None, "invalid merges refused")
check(ml.add_to_folder(c, fid, "c") and ml.folder_by_id(c, fid)["keys"] == ["b", "a", "c"], "add to folder")
check(ml.add_to_folder(c, fid, "c") and ml.folder_by_id(c, fid)["keys"].count("c") == 1, "adding twice is fine")
c["place"]["d"] = [4, 4]; ml.add_to_folder(c, fid, "d"); check("d" not in c["place"], "tile leaves the grid when added")
check(not ml.add_to_folder(c, "nope", "e") and not ml.add_to_folder(c, fid, "folder:q"), "bad add refused")
check(ml.rename_folder(c, fid, "  Tools   I  use  ") and ml.folder_by_id(c, fid)["name"] == "Tools I use", "rename trims")
check(ml.rename_folder(c, fid, "   ") and ml.folder_by_id(c, fid)["name"] == "Tools I use", "empty name keeps old")
ml.rename_folder(c, fid, "x" * 100); check(len(ml.folder_by_id(c, fid)["name"]) == ml.MAX_NAME, "name capped")
check(ml.set_folder_icon(c, fid, "/p.png") and ml.folder_by_id(c, fid)["icon"] == "/p.png" and ml.set_folder_icon(c, fid, "") and ml.folder_by_id(c, fid)["icon"] == "", "icon")
check(ml.set_folder_open(c, fid, False) and ml.folder_by_id(c, fid)["open"] is False, "open flag")
check(ml.reorder_in_folder(c, fid, ["d", "c", "zzz"]) and ml.folder_by_id(c, fid)["keys"][:2] == ["d", "c"] and set(ml.folder_by_id(c, fid)["keys"]) == {"a", "b", "c", "d"}, "reorder inside folder", ml.folder_by_id(c, fid)["keys"])
check(ml.remove_from_folder(c, "d", (3, 0)) and c["place"]["d"] == [3, 0] and "d" not in ml.folder_by_id(c, fid)["keys"], "remove from folder with a place")
check(not ml.remove_from_folder(c, "zzz"), "remove unknown")
# dissolve when fewer than two
ml.remove_from_folder(c, "c"); ml.remove_from_folder(c, "a")
check(ml.folder_by_id(c, fid) is None and c["place"].get("b") == [0, 1] and "folder:" + fid not in c["place"], "folder dissolves at one tool, last takes its place", c)
c = {"place": {}}; f2 = ml.make_folder(c, "x", "y"); c["place"]["folder:" + f2] = [2, 2]
check(ml.disband(c, f2) and c["place"]["y"] == [2, 2] and not ml.folders(c) and "folder:" + f2 not in c["place"], "disband", c)
check(not ml.disband(c, "nope"), "disband unknown")
# bad data
c = {"folders": [None, {"id": "a", "keys": ["x", "x", 5, "folder:z"]}, {"id": "a", "keys": ["q"]}, {"id": "b", "keys": ["x", "y"]}, {"id": 3}, {"id": "c", "name": 5}]}
fs = ml.folders(c)
check([f["id"] for f in fs] == ["a", "b", "c"] and fs[0]["keys"] == ["x"] and fs[1]["keys"] == ["y"] and fs[2]["name"] == "5", "bad data cleaned; a tool in one folder only", fs)
check(ml.folders({}) == [] and ml.folders({"folders": "x"}) == [], "no folders")
# widgets
c = {}
w1 = ml.add_widget(c, "clock"); w2 = ml.add_widget(c, "clock")
check(w1 and w2 and w1 != w2 and len(ml.widgets(c)) == 2, "add widgets, same kind twice", ml.widgets(c))
check(ml.add_widget(c, "nope") is None, "unknown kind refused")
c["place"] = {"widget:" + w1: [1, 1]}
check(ml.remove_widget(c, w1) and len(ml.widgets(c)) == 1 and "widget:" + w1 not in c["place"] and not ml.remove_widget(c, "zz"), "remove widget")
for _ in range(20): ml.add_widget(c, "jobs")
check(len(ml.widgets(c)) == ml.MAX_WIDGETS and ml.add_widget(c, "jobs") is None, "widget cap")
check(ml.widget_size("clock") == (2, 1) and ml.widget_size("jobs") == (2, 2) and ml.widget_size("clock", 1) == (1, 1) and ml.widget_size("nope") == (2, 1), "widget sizes")
# move / swap / clean / freeze
c = {}
ml.move(c, "a", 2, 3); check(c["place"]["a"] == [2, 3], "move")
check(ml.swap(c, "a", "b", {"a": (0, 0), "b": (1, 1)}) and c["place"]["a"] == [1, 1] and c["place"]["b"] == [0, 0] and not ml.swap(c, "a", "q", {"a": (0, 0)}), "swap")
c = {"place": {"a": [0, 0], "gone": [1, 1], "bad": "x"}}; ml.clean_places(c, {"a", "bad"}); check(c["place"] == {"a": [0, 0]}, "clean places", c)
c = {}; ml.freeze(c, {"a": (0, 0), "b": (0, 2)}); check(c["place"] == {"a": [0, 0], "b": [0, 2]}, "freeze")
check(all(ml.is_folder_key(k) is False for k in ("a", "widget:x")) and ml.is_folder_key("folder:x") and ml.is_widget_key("widget:x") and ml.folder_id("folder:abc") == "abc" and ml.widget_id("widget:w1") == "w1", "key helpers")
print("FAILS:", fails)
