import os, sys, tempfile, zlib, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import rpgm
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
data = {"party": {"_gold": 5, "_items": {"1": 3}}, "actors": {"@a": [None, {"_name": "Héro ünï", "_level": 4}]}, "text": "é" * 300}
# how MZ writes it on a PC: the zlib bytes as one character each, saved as UTF-8
raw = zlib.compress(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), 1).decode("latin-1").encode("utf-8")
back, fmt = rpgm.decode_save(raw)
check("PC-style MZ save is read", fmt == "mzbin" and back == data, fmt)
check("it is labelled as MZ", "MZ" in rpgm.FORMAT_LABELS["mzbin"])
p = os.path.join(home, "file1.rmmzsave"); open(p, "wb").write(raw)
d, f = rpgm.load_file(p); d["party"]["_gold"] = 99
rpgm.save_file(p, d, f)
d2, f2 = rpgm.load_file(p)
check("saved in the same form and read back", f2 == "mzbin" and d2["party"]["_gold"] == 99 and d2["text"] == data["text"])
check("original kept as .bak", open(p + ".bak", "rb").read() == raw)
raw2 = open(p, "rb").read()
check("bytes are the MZ form (starts with x, no newline translation)", raw2[:1] == b"x" and raw2.decode("utf-8").encode("latin-1")[:2] == b"x\x01")
# the other forms still work
import base64
mz = base64.b64encode(zlib.compress(json.dumps(data).encode(), 1)).decode()
check("web-style MZ (base64) still works", rpgm.decode_save(mz) == (data, "mz"))
check("MV (LZString) still works", rpgm.decode_save(rpgm.encode_save(data, "mv")) == (data, "mv"))
check("plain JSON still works", rpgm.decode_save(json.dumps(data)) == (data, "json"))
for t in range(40):                      # whatever the last bytes are, whitespace characters included
    dd = {"a": "q" * t}
    if rpgm.decode_save(rpgm.encode_save(dd, "mzbin").encode("utf-8"))[0] != dd: check("round trip " + str(t), False)
try: rpgm.decode_save(b"x\x01garbage"); ok = False
except rpgm.SaveError: ok = True
check("a damaged one is still refused with a message", ok)
user = "/mnt/user-data/uploads/d1fe39b0-file5.rmmzsave"
if os.path.exists(user):
    u, uf = rpgm.load_file(user); check("the user's own save opens", uf == "mzbin" and "party" in u)
print("ALL OK" if not fails else f"FAILS: {fails}")
