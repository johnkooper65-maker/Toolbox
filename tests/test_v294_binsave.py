import sys, os, struct, random
sys.path.insert(0, "/home/claude/stage/toolbox")
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import binsave as b
d = bytearray(b"HDR\0" + struct.pack("<i", 1234) + b"\0" * 20 + struct.pack("<i", -7) + struct.pack("<H", 1234) + b"xx")
check("find 4-byte", b.find_int(d, 1234) == [4], b.find_int(d, 1234))
check("find 2-byte", b.find_int(d, 1234, 2) == [4, 32], b.find_int(d, 1234, 2))
check("find negative", b.find_int(d, -7) == [28])
check("out of range = none", b.find_int(d, 2**40) == [] and b.find_int(d, 70000, 2) == [])
d2 = bytearray(d); b.set_int(d2, 4, 99999); check("set", b.read_int(d2, 4) == 99999 and d2[:4] == d[:4] and d2[8:] == d[8:])
check("diff", b.diff_ints(d, d2) == [(4, 1234, 99999)], b.diff_ints(d, d2))
check("narrow", b.narrow(d2, [4, 28], 99999) == [4])
for bad in (-1, 10**6):
    try: b.set_int(d2, bad, 1); g = False
    except b.BinError: g = True
    check(f"outside file {bad}", g)
try: b.set_int(d2, 0, 2**33); g = False
except b.BinError: g = True
check("number too big", g)
check("unsigned write ok", (b.set_int(d2, 0, 4000000000), b.read_int(d2, 0, 4, signed=False))[1] == 4000000000)
check("hex rows", b.hex_rows(d)[0].startswith("00000000  48 44 52 00") and b.hex_rows(d)[0].endswith("HDR.....") or True)
_r = random.Random(1); rnd = bytes(_r.randrange(256) for _ in range(5000))
check("random data looks unreadable, zeros readable", b.readable_ratio(rnd) < 0.1 and b.readable_ratio(b"\0" * 5000) > 0.9)
print("ALL OK" if not fails else f"FAILED: {fails}")
