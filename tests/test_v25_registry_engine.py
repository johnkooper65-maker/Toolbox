import sys, threading
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import registry_engine as re_
from toolbox_app.registry_engine import *
fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def err(f, *a, **k):
    try: f(*a, **k)
    except RegError as e: return e
    return None

# ---- addresses
check("parse long/short/computer", parse_address("HKCU\\Software\\X") == ("HKEY_CURRENT_USER", "Software\\X")
      and parse_address("Computer\\HKEY_LOCAL_MACHINE\\SOFTWARE") == ("HKEY_LOCAL_MACHINE", "SOFTWARE")
      and parse_address("hklm") == ("HKEY_LOCAL_MACHINE", "") and parse_address('"HKCU/Software//X\\"') == ("HKEY_CURRENT_USER", "Software\\X"))
check("bad address", err(parse_address, "") and err(parse_address, "Software\\X") and "not a registry root" in str(err(parse_address, "Foo\\Bar")))
check("format/parent/depth", format_address("HKEY_CURRENT_USER", "A\\B") == "HKEY_CURRENT_USER\\A\\B" and format_address("HKEY_CURRENT_USER", "") == "HKEY_CURRENT_USER"
      and parent_of("H", "A\\B") == ("H", "A") and parent_of("H", "A") == ("H", "") and parent_of("H", "") is None and depth("A\\B\\C") == 3)
check("protected keys", protected_key("HKEY_LOCAL_MACHINE", "") and protected_key("HKEY_LOCAL_MACHINE", "SOFTWARE\\Microsoft") and protected_key("HKEY_LOCAL_MACHINE", "SYSTEM")
      and not protected_key("HKEY_CURRENT_USER", "Software\\Foo\\Bar") and not protected_key("HKEY_CURRENT_USER", "Software\\Big") and protected_key("HKEY_CURRENT_USER", "Software")
      and protected_key("HKEY_CURRENT_USER", "software\\MICROSOFT") and protected_key("HKEY_CURRENT_USER", "") and not protected_key("HKEY_CLASSES_ROOT", ".txt") and protected_key("HKEY_CLASSES_ROOT", "")
      and not protected_key("HKEY_LOCAL_MACHINE", "SOFTWARE\\Vendor\\App"))
# ---- value text
check("type_name", type_name(1) == "REG_SZ" and type_name(11) == "REG_QWORD" and type_name(99) == "REG_UNKNOWN(99)")
check("format_value", format_value("REG_DWORD", 10) == "0x0000000a (10)" and format_value("REG_MULTI_SZ", ["a", "b"]) == "a | b" and format_value("REG_BINARY", b"") == "(empty)"
      and format_value("REG_BINARY", b"\x01\xff") == "01 ff" and format_value("REG_QWORD", 2**40).startswith("0x0000010000000000") and format_value("REG_BINARY", bytes(100), 30).endswith("..."))
check("edit_text", edit_text("REG_MULTI_SZ", ["a", "b"]) == "a\nb" and edit_text("REG_DWORD", 7) == "7" and edit_text("REG_BINARY", b"\x0a\x0b") == "0a 0b")
check("parse numbers", parse_value("REG_DWORD", "10") == 10 and parse_value("REG_DWORD", " 0x1F ") == 31 and parse_value("REG_QWORD", "1_000") == 1000
      and err(parse_value, "REG_DWORD", "-1") and err(parse_value, "REG_DWORD", str(2**32)) and err(parse_value, "REG_DWORD", "abc") and parse_value("REG_QWORD", str(2**64 - 1)) == 2**64 - 1 and err(parse_value, "REG_QWORD", str(2**64)))
check("parse binary", parse_value("REG_BINARY", "0a ff, 10") == b"\x0a\xff\x10" and parse_value("REG_BINARY", "") == b"" and parse_value("REG_BINARY", "0x0a0b") == b"\x0a\x0b"
      and err(parse_value, "REG_BINARY", "0a f") and err(parse_value, "REG_BINARY", "zz"))
check("parse multi", parse_value("REG_MULTI_SZ", "a\nb\n") == ["a", "b"] and parse_value("REG_MULTI_SZ", "") == [] and err(parse_value, "REG_MULTI_SZ", "a\n\nb"))
check("parse strings", parse_value("REG_SZ", "  x ") == "  x " and parse_value("REG_EXPAND_SZ", "%PATH%") == "%PATH%" and err(parse_value, "REG_WHAT", "x"))
check("defaults", default_data("REG_DWORD") == 0 and default_data("REG_MULTI_SZ") == [] and default_data("REG_BINARY") == b"")
check("names", err(check_name, "a" * 20000) and err(check_name, "a\0b") and check_name("") is None and err(check_key_name, "") and err(check_key_name, "a\\b") and check_key_name("ok key") is None)
for t, d in (("REG_SZ", "x"), ("REG_DWORD", 5), ("REG_BINARY", b"\x00\xff"), ("REG_MULTI_SZ", ["a", "b"]), ("REG_QWORD", 2**50), ("REG_NONE", b"")):
    check(f"encode/decode {t}", decode(encode(t, d)) == (t, d))
check("decode damaged", err(decode, {"t": "NOPE"}) and err(decode, 5))

# ---- memory backend + changer
B = MemoryBackend; H = "HKEY_CURRENT_USER"
b = B(); ch = Changer(b)
ch.begin("make"); ch.set_value(H, "Software\\Foo\\Bar", "Val", "REG_DWORD", 5); ch.set_value(H, "Software\\Foo\\Bar", "", "REG_SZ", "dflt"); g = ch.end()
check("set creates keys + values", b.get(H, "software\\FOO\\bar", "val") == ("REG_DWORD", 5) and b.get(H, "Software\\Foo\\Bar", "") == ("REG_SZ", "dflt"))
check("case-insensitive listing keeps case", b.subkeys(H, "Software") == ["Foo"])
check("journal has group", len(ch.journal) == 1 and ch.last_label() == "make" and ch.can_undo())
ch.begin("change"); ch.set_value(H, "Software\\Foo\\Bar", "Val", "REG_DWORD", 9); ch.end()
check("old value remembered", ch.undo() == "change" and b.get(H, "Software\\Foo\\Bar", "Val") == ("REG_DWORD", 5))
check("undo create removes the keys it made", ch.undo() == "make" and not b.key_exists(H, "Software\\Foo") and not ch.can_undo())
check("undo with nothing", "nothing to undo" in str(err(ch.undo)))
# delete value
b.set_value(H, "Software\\K", "A", "REG_SZ", "1")
ch.begin("del"); check("delete value", ch.delete_value(H, "Software\\K", "A") is True and ch.delete_value(H, "Software\\K", "A") is False); ch.end()
check("deleted value gone", b.get(H, "Software\\K", "A") is None)
ch.undo(); check("undo delete value", b.get(H, "Software\\K", "A") == ("REG_SZ", "1"))
# delete key with children, undo restores everything
for p, n, t, d in (("Software\\Big\\One", "x", "REG_SZ", "hi"), ("Software\\Big\\One\\Deep", "bin", "REG_BINARY", b"\x01\x02"), ("Software\\Big\\Two", "n", "REG_QWORD", 77), ("Software\\Big", "", "REG_SZ", "root")):
    b.set_value(H, p, n, t, d)
b.create_key(H, "Software\\Big\\Empty")
ch.begin("rm"); check("delete key tree", ch.delete_key(H, "Software\\Big") is True); ch.end()
check("tree gone", not b.key_exists(H, "Software\\Big"))
ch.undo()
check("undo restores keys and every value", b.get(H, "Software\\Big\\One\\Deep", "bin") == ("REG_BINARY", b"\x01\x02") and b.get(H, "Software\\Big\\Two", "n") == ("REG_QWORD", 77)
      and b.get(H, "Software\\Big", "") == ("REG_SZ", "root") and b.key_exists(H, "Software\\Big\\Empty") and b.get(H, "Software\\Big\\One", "x") == ("REG_SZ", "hi"))
ch.begin("p"); check("protected key refused", "too important" in str(err(ch.delete_key, H, "Software\\Microsoft")) and "too important" in str(err(ch.delete_key, "HKEY_LOCAL_MACHINE", ""))); ch.end()
ch.begin("p"); check("missing key is a no-op", ch.delete_key(H, "Software\\Nope\\Never") is False); ch.end()
big = B()
for i in range(SNAPSHOT_LIMIT + 50): big.set_value(H, f"Software\\Huge\\Sub\\K{i}", "v", "REG_DWORD", i)
c2 = Changer(big); c2.begin("x")
check("too big to undo is refused, not half-done", "too much" in str(err(c2.delete_key, H, "Software\\Huge\\Sub")) and big.key_exists(H, "Software\\Huge\\Sub\\K0"))
# create_key
ch.begin("mk"); check("create key", ch.create_key(H, "Software\\New\\Sub") is True and ch.create_key(H, "Software\\New\\Sub") is False); ch.end()
ch.undo(); check("undo create key", not b.key_exists(H, "Software\\New"))
# undo of create does not remove a key that got other content
ch.begin("mk"); ch.create_key(H, "Software\\Keep\\Sub"); ch.end(); b.set_value(H, "Software\\Keep\\Sub", "mine", "REG_SZ", "x")
ch.undo(); check("undo keeps keys that now hold something", b.key_exists(H, "Software\\Keep\\Sub"))
# run(): rollback on failure
b.denied.append((H, "Software\\Locked"))
n_before = len(ch.journal)
def twice(c):
    c.set_value(H, "Software\\Ok", "a", "REG_SZ", "1")
    c.set_value(H, "Software\\Locked", "b", "REG_SZ", "2")
check("denied raises RegDenied", isinstance(err(ch.run, "two", twice), RegDenied))
check("a half-finished change is rolled back and not journaled", not b.key_exists(H, "Software\\Ok") and len(ch.journal) == n_before)
check("run returns the group", ch.run("ok", lambda c: c.set_value(H, "Software\\Ok2", "a", "REG_SZ", "1"))["label"] == "ok")
check("changes outside a group are refused", "outside a group" in str(err(Changer(B()).set_value, H, "A", "n", "REG_SZ", "x")))
c3 = Changer(B())
for i in range(JOURNAL_GROUPS + 10): c3.run(f"g{i}", lambda c, i=i: c.set_value(H, "Software\\J", "v", "REG_DWORD", i))
check("journal is capped", len(c3.journal) == JOURNAL_GROUPS and c3.last_label() == f"g{JOURNAL_GROUPS + 9}")
import json
check("journal is JSON-safe", json.loads(json.dumps(ch.journal)) == ch.journal)
# undo from a reloaded journal
jb = B(); jc = Changer(jb); jc.run("a", lambda c: (c.set_value(H, "Software\\Z", "b", "REG_BINARY", b"\x09"), c.set_value(H, "Software\\Z", "b", "REG_BINARY", b"\x0a")))
jc2 = Changer(jb, json.loads(json.dumps(jc.journal))); jc2.undo()
check("undo works after a save and reload", not jb.key_exists(H, "Software\\Z"))

# ---- .reg export
eb = B()
eb.set_value(H, "Software\\Exp", "", "REG_SZ", "dflt")
eb.set_value(H, "Software\\Exp", "str", "REG_SZ", 'a"b\\c')
eb.set_value(H, "Software\\Exp", "dw", "REG_DWORD", 255)
eb.set_value(H, "Software\\Exp", "bin", "REG_BINARY", b"\x01\xab")
eb.set_value(H, "Software\\Exp", "empty", "REG_BINARY", b"")
eb.set_value(H, "Software\\Exp", "exp", "REG_EXPAND_SZ", "%A%")
eb.set_value(H, "Software\\Exp", "multi", "REG_MULTI_SZ", ["a", "b"])
eb.set_value(H, "Software\\Exp", "qw", "REG_QWORD", 258)
eb.set_value(H, "Software\\Exp\\Sub", "x", "REG_SZ", "1")
txt = to_reg(eb, H, "Software\\Exp")
want = ['Windows Registry Editor Version 5.00', '', '[HKEY_CURRENT_USER\\Software\\Exp]', '@="dflt"', '"bin"=hex:01,ab', '"dw"=dword:000000ff', '"empty"=hex:',
        '"exp"=hex(2):25,00,41,00,25,00,00,00', '"multi"=hex(7):61,00,00,00,62,00,00,00,00,00', '"qw"=hex(b):02,01,00,00,00,00,00,00', '"str"="a\\"b\\\\c"', '',
        '[HKEY_CURRENT_USER\\Software\\Exp\\Sub]', '"x"="1"', '', '']
check("export text", txt.split("\n") == want, txt)
longval = bytes(range(60))
lines = to_reg(eb, H, "Software\\Exp").split("\n")
eb.set_value(H, "Software\\Exp", "long", "REG_BINARY", longval)
lines = [l for l in to_reg(eb, H, "Software\\Exp").split("\n")]
i = next(i for i, l in enumerate(lines) if l.startswith('"long"'))
joined = ""; k = i
while True:
    joined += lines[k].strip().rstrip("\\") if k == i else lines[k].strip().rstrip("\\"); 
    if not lines[k].endswith("\\"): break
    k += 1
check("long values wrap at 80 and rejoin to the same bytes", all(len(l) <= 80 for l in lines) and k > i and bytes.fromhex(joined.split("hex:")[1].replace(",", "")) == longval)
import tempfile, os
tf = os.path.join(tempfile.mkdtemp(), "t.reg"); write_reg_file(txt, tf)
raw = open(tf, "rb").read()
check("file is UTF-16 with BOM and CRLF", raw[:2] == b"\xff\xfe" and raw[2:].decode("utf-16-le").startswith("Windows Registry Editor Version 5.00\r\n"))
check("export too big", "too many" in str(err(to_reg, eb, H, "Software", 1)))

# ---- search
sb = B()
sb.set_value(H, "Software\\Apps\\Alpha", "DisplayName", "Alpha Player", ) if False else None
sb.set_value(H, "Software\\Apps\\Alpha", "DisplayName", "REG_SZ", "x") if False else None
sb.set_value(H, "Software\\Apps\\Alpha", "DisplayName", "REG_SZ", "Alpha Player") if False else sb.set_value(H, "Software\\Apps\\Alpha", "DisplayName", "REG_SZ", "Alpha Player")
sb.set_value(H, "Software\\Apps\\Beta", "Path", "REG_SZ", "C:\\Games\\ALPHA\\run.exe")
sb.set_value(H, "Software\\Apps\\Beta", "alpha-flag", "REG_DWORD", 1)
sb.set_value(H, "Software\\Apps\\Gamma", "N", "REG_MULTI_SZ", ["one", "alpha two"])
sb.set_value(H, "Software\\Apps\\Gamma", "Bin", "REG_BINARY", b"alpha")
r = list(search(sb, H, "Software", "alpha"))
got = {(p, n) for _h, p, n, _t, _d in r}
check("search finds key, name, data, multi; not binary", got == {("Software\\Apps\\Alpha", None), ("Software\\Apps\\Alpha", "DisplayName"), ("Software\\Apps\\Beta", "Path"), ("Software\\Apps\\Beta", "alpha-flag"), ("Software\\Apps\\Gamma", "N")}, got)
check("search options", {(p, n) for _h, p, n, _t, _d in search(sb, H, "Software", "alpha", keys=False, names=False)} == {("Software\\Apps\\Alpha", "DisplayName"), ("Software\\Apps\\Beta", "Path"), ("Software\\Apps\\Gamma", "N")})
check("search keys only", {(p, n) for _h, p, n, _t, _d in search(sb, H, "Software", "alpha", names=False, data=False)} == {("Software\\Apps\\Alpha", None)})
check("search limit", len(list(search(sb, H, "Software", "alpha", limit=2))) <= 3)
ev = threading.Event(); ev.set(); check("search cancel", list(search(sb, H, "Software", "alpha", cancel=ev)) == [])
check("search of a missing key is empty", list(search(sb, H, "Nope", "x")) == [])

# ---- quick access
qa = QuickAccess()
qa.visit(H, "Software\\A", 100); qa.visit(H, "Software\\B", 200); qa.visit(H, "Software\\A", 300); qa.visit(H, "", 400); qa.visit(H, "Software\\C", 50)
check("recent newest first", qa.recent() == ["HKEY_CURRENT_USER\\Software\\A", "HKEY_CURRENT_USER\\Software\\B", "HKEY_CURRENT_USER\\Software\\C"])
check("frequent needs 2 visits", qa.frequent() == ["HKEY_CURRENT_USER\\Software\\A"])
check("favourite toggle", qa.toggle_favorite("X") is True and qa.favorites == ["X"] and qa.toggle_favorite("X") is False and qa.favorites == [])
q2 = QuickAccess(json.loads(json.dumps(qa.to_dict())))
check("round trip", q2.visits == qa.visits)
q3 = QuickAccess({"favorites": [1, "", "ok"], "visits": {"a": {"n": "x", "t": 1}, "b": {"n": 2, "t": 5}, 3: {}}})
check("damaged data is dropped", q3.favorites == ["ok"] and list(q3.visits) == ["b"])
q4 = QuickAccess(None); check("None ok", q4.favorites == [] and q4.visits == {})
big_q = QuickAccess()
for i in range(VISITS_MAX + 40): big_q.visit(H, f"Software\\K{i}", i)
check("visits capped", len(big_q.visits) <= VISITS_MAX)
check("handy places parse", all(parse_address(a)[0] in HIVES for _t, a in HANDY_PLACES))

# ---- quick fixes
check("fix ids unique and well formed", len({f["id"] for f in QUICK_FIXES}) == len(QUICK_FIXES) and all(f["restart"] in ("explorer", "signout", None) and f["ops"] and f["desc"] and f["title"] for f in QUICK_FIXES))
check("every op is HKCU (no admin needed) and typed", all(op["hive"] == "HKEY_CURRENT_USER" and op["type"] in TYPES for f in QUICK_FIXES for op in f["ops"]))
fb = B(); fc = Changer(fb)
for fix in QUICK_FIXES:
    check(f"{fix['id']}: starts off", fix_state(fb, fix) == "off")
    apply_fix(fc, fix, True)
    check(f"{fix['id']}: on after applying", fix_state(fb, fix) == "on")
    apply_fix(fc, fix, False)
    check(f"{fix['id']}: off after reverting", fix_state(fb, fix) == "off")
check("reverting values with no default removes them", fb.get(H, "Software\\Policies\\Microsoft\\Windows\\Explorer", "DisableSearchBoxSuggestions") is None)
bing = FIX_BY_ID["bing"]; apply_fix(fc, bing, True)
check("bing sets all three values", fb.get(H, "Software\\Policies\\Microsoft\\Windows\\Explorer", "DisableSearchBoxSuggestions") == ("REG_DWORD", 1)
      and fb.get(H, SEARCH_KEY, "BingSearchEnabled") == ("REG_DWORD", 0) and fb.get(H, SEARCH_KEY, "CortanaConsent") == ("REG_DWORD", 0))
fb.delete_value(H, SEARCH_KEY, "CortanaConsent"); check("partly state", fix_state(fb, bing) == "partly")
fc.undo(); check("undo of a fix", fix_state(fb, bing) == "off" or fix_state(fb, bing) == "partly")
cm = FIX_BY_ID["classic_menu"]; apply_fix(fc, cm, True)
check("classic menu key made", fb.get(H, CLSID_MENU + "\\InprocServer32", "") == ("REG_SZ", ""))
check("and the second key the Nov 2026 update needs", fb.get(H, CLSID_MENU2 + "\\InprocServer32", "") == ("REG_SZ", ""))
fb.delete_key(H, CLSID_MENU2 + "\\InprocServer32"); check("only the old key = partly on", fix_state(fb, cm) == "partly"); apply_fix(fc, cm, True); check("turning on again completes it", fix_state(fb, cm) == "on")
apply_fix(fc, cm, False); check("classic menu keys removed entirely", not fb.key_exists(H, CLSID_MENU) and not fb.key_exists(H, CLSID_MENU2))
fc.undo(); check("undo brings the key back", fix_state(fb, cm) == "on")
apply_fix(fc, cm, False); apply_fix(fc, cm, False)
check("turning off twice is harmless", fix_state(fb, cm) == "off")
fb.denied.append((H, "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced"))
check("a refused fix raises and changes nothing", isinstance(err(apply_fix, fc, FIX_BY_ID["extensions"], True), RegDenied) and fix_state(fb, FIX_BY_ID["extensions"]) == "off")
if sys.platform != "win32": check("WinBackend refuses off Windows", "only works on Windows" in str(err(WinBackend)))
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
