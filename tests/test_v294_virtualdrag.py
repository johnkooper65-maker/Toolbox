import os, sys, types, tempfile, struct
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import virtualdrag as V, archive_engine as A
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if (x and not c) else ""))
    if not c: fails.append(n)

# ---- a fake pywin32, enough to drive the data object the way Explorer would
class COMException(Exception):
    def __init__(self, hresult=None, **k): self.hresult = hresult
class STG:
    def set(self, t, d): self.tymed, self.data = t, d
pc = types.SimpleNamespace(DVASPECT_CONTENT=1, TYMED_HGLOBAL=1, TYMED_ISTREAM=4, DATADIR_GET=1, IID_IDataObject="IDO", IID_IDropSource="IDS",
    IID_IEnumFORMATETC="IEF", STGMEDIUM=STG, calls=[], OleInitialize=lambda: None)
pc.DoDragDrop = lambda d, s, e: pc.calls.append(("drag", d, s, e))
pc.OleSetClipboard = lambda d: pc.calls.append(("clip", d))
winerror = types.SimpleNamespace(DV_E_DVASPECT=-1, DV_E_TYMED=-2, DV_E_LINDEX=-3, DV_E_FORMATETC=-4, E_FAIL=-5, E_NOTIMPL=-6,
    DATA_S_SAMEFORMATETC=7, OLE_E_ADVISENOTSUPPORTED=-8, DRAGDROP_S_CANCEL=0x40101, DRAGDROP_S_DROP=0x40100, DRAGDROP_S_USEDEFAULTCURSORS=0x40102)
ids = {"FileGroupDescriptorW": 50001, "FileContents": 50002, "Preferred DropEffect": 50003}
shell = types.SimpleNamespace(FILEGROUPDESCRIPTORAsString=lambda d, uni: ("FGD", list(d), uni),
                              SHCreateStreamOnFileEx=lambda p, mode, attr, create, tpl: ("STREAM", p, mode))
V._mods = {"pythoncom": pc, "pywintypes": types.SimpleNamespace(Time=lambda dt: ("T", dt.year)), "clip": types.SimpleNamespace(RegisterClipboardFormat=lambda n: ids[n]),
           "winerror": winerror, "COMException": COMException, "NewEnum": lambda l, iid=None: ("ENUM", list(l)), "wrap": lambda o, iid=None, useDispatcher=None: o,
           "shell": shell}
V.IS_WIN = True

# ---- an archive-like selection
stage = tempfile.mkdtemp()
def mk(rel, data=b"x"):
    p = os.path.join(stage, *rel.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(data)
E = A.Entry
ents = [E("game", True), E("game/data", True), E("game/data/a.json", False, 10, None, (2024, 5, 6, 7, 8, 9)), E("game/data/b.json", False, 20),
        E("game/emptydir", True), E("readme.txt", False, 5), E("pics/one.png", False, 7), E("pics/two.png", False, 9)]
tree = A.Tree(ents)
sel = [E("game", True), ents[5]]
items, tops = V.build_items([tree.by_name["game"], tree.by_name["readme.txt"]], tree)
rels = [i["rel"] for i in items]
check("a folder brings what is inside it", rels == ["game", "game/data", "game/data/a.json", "game/data/b.json", "game/emptydir", "readme.txt"], rels)
check("tops are the picked ones", tops == ["game", "readme.txt"], tops)
check("same base name twice -> None (older way)", V.build_items([tree.by_name["pics/one.png"], E("other/one.png", False, 1)], tree) is None)

ensured = []
def ensure():
    ensured.append(1)
    for i in items:
        if not i["is_dir"]: mk(i["arc"])
    os.makedirs(os.path.join(stage, "game", "emptydir"), exist_ok=True)
    return stage
offer = V.Offer(items, tops, ensure)
check("available() with the fake", V.available())
FileData, DropSource = V._classes()
d = FileData(offer)

# Explorer asks what is there
check("four formats listed", d.EnumFormatEtc(1)[0] == "ENUM" and len(d.EnumFormatEtc(1)[1]) == 4)
check("file group descriptor accepted", d.QueryGetData((50001, None, 1, -1, 1)) is None)
check("file contents (any) accepted", d.QueryGetData((50002, None, 1, -1, 4)) is None)
check("file contents of item 2 accepted", d.QueryGetData((50002, None, 1, 2, 4)) is None)
for bad, hr in (((50002, None, 1, 0, 4), -3), ((50002, None, 1, 99, 4), -3), ((50002, None, 1, 2, 1), -2), ((50001, None, 1, -1, 4), -2), ((12345, None, 1, -1, 1), -4), ((50001, None, 2, -1, 1), -1)):
    try: d.QueryGetData(bad); check(f"refused {bad}", False)
    except COMException as e: check(f"refused {bad}", e.hresult == hr, e.hresult)
check("nothing unpacked just by asking", not ensured)

# the descriptor list
g = d.GetData((50001, None, 1, -1, 1))
check("descriptors do not unpack anything", not ensured)
_n, descs, uni = g.data
check("descriptors are unicode and complete", uni is True and len(descs) == 6)
check("folder descriptor", descs[0]["cFileName"] == "game" and descs[0]["dwFileAttributes"] == 0x10 and "nFileSize" not in descs[0])
check("file descriptor has name, size, time", descs[2]["cFileName"] == "game\\data\\a.json" and descs[2]["nFileSize"] == 10 and descs[2]["ftLastWriteTime"] == ("T", 2024))
check("progress UI flag set", all(x["dwFlags"] & 0x4000 for x in descs))
check("size flag only on files", descs[2]["dwFlags"] & 0x40 and not descs[0]["dwFlags"] & 0x40)
check("no time -> no time flag", not descs[3]["dwFlags"] & 0x20 and "ftLastWriteTime" not in descs[3])
eff = d.GetData((50003, None, 1, -1, 1))
check("copy effect", struct.unpack("<I", eff.data)[0] == 1)

# the contents
s = d.GetData((50002, None, 1, 3, 4))
check("contents unpack on demand", ensured == [1])
check("contents are a stream on the right file", s.tymed == 4 and s.data[0] == "STREAM" and s.data[1] == os.path.join(stage, "game", "data", "b.json"), s.data)
d.GetData((50002, None, 1, 2, 4))
check("unpacked only once for all of them", ensured == [1])
try: d.GetData((50002, None, 1, 0, 4)); check("a folder has no contents", False)
except COMException as e: check("a folder has no contents", e.hresult == -3)
# the file-list fallback
h = d.GetData((15, None, 1, -1, 1))
names = h.data[20:].decode("utf-16-le").split("\0")
check("file list has the picked items", names[:2] == [os.path.normpath(os.path.join(stage, "game")), os.path.normpath(os.path.join(stage, "readme.txt"))], names)
check("DROPFILES header", struct.unpack("<IiiII", h.data[:20]) == (20, 0, 0, 0, 1))

# a failing unpack is an error for Explorer, not a crash
bad_offer = V.Offer(items, tops, lambda: (_ for _ in ()).throw(RuntimeError("password")))
bd = FileData(bad_offer)
try: bd.GetData((50002, None, 1, 3, 4)); check("failure -> E_FAIL", False)
except COMException as e: check("failure -> E_FAIL", e.hresult == -5)
check("failure remembered", isinstance(bad_offer.error, RuntimeError))

# drop source
ds = DropSource()
check("escape cancels", ds.QueryContinueDrag(1, 1) == 0x40101)
check("release drops", ds.QueryContinueDrag(0, 0) == 0x40100)
check("held continues", ds.QueryContinueDrag(0, 1) == 0)
check("default cursors", ds.GiveFeedback(1) == 0x40102)

# drag / clipboard
check("start_drag runs DoDragDrop with copy", V.start_drag(offer) and pc.calls[-1][0] == "drag" and pc.calls[-1][3] == 1)
check("copy_to_clipboard sets the clipboard", V.copy_to_clipboard(offer) and pc.calls[-1][0] == "clip")
pc.DoDragDrop = lambda *a: (_ for _ in ()).throw(RuntimeError("no ole"))
check("a failing DoDragDrop -> False (older way)", V.start_drag(offer) is False)
V._mods = False
check("without pywin32 -> unavailable", not V.available() and V.start_drag(offer) is False and V.copy_to_clipboard(offer) is False)
V._mods = None; V.IS_WIN = False
check("off Windows -> unavailable", not V.available())
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
