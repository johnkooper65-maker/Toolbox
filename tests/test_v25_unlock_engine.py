import os, sys, tempfile, ctypes, types, subprocess
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import unlock_engine as ue
fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def err(f,*a,**k):
    try: f(*a,**k)
    except ue.UnlockError as e: return str(e)
    return None
S = types.SimpleNamespace
check("RM_PROCESS_INFO is 668 bytes", ctypes.sizeof(ue.RM_PROCESS_INFO) == ue.RM_PROCESS_INFO_SIZE, ctypes.sizeof(ue.RM_PROCESS_INFO))
check("RM_UNIQUE_PROCESS is 12 bytes", ctypes.sizeof(ue.RM_UNIQUE_PROCESS) == 12)
check("wstr", ue._wstr((ctypes.c_uint16 * 5)(72, 105, 0, 88, 0)) == "Hi")
try: ue.WinBackend(); ok = False
except ue.UnlockError as e: ok = "only works on Windows" in str(e)
if sys.platform != "win32": check("WinBackend refuses off Windows", ok)
T = Path(tempfile.mkdtemp())
f = T / "doc.docx"; f.write_text("x")
class FakeBackend:
    def __init__(s, table): s.table = table; s.calls = []
    def holders(s, paths):
        s.calls.append(list(paths)); out = []
        for p in paths:
            out += s.table.get(os.path.basename(p), [])
        return out
H = lambda pid, name, typ=1, rs=True: {"pid": pid, "name": name, "type": typ, "restartable": rs}
class FP:
    exes = {10: "C:\\Program Files\\Word\\WINWORD.EXE", 20: "C:\\Windows\\System32\\svchost.exe", 30: "C:\\Windows\\explorer.exe", 40: "C:\\Windows\\System32\\csrss.exe"}
    def __init__(s, pid):
        if pid not in s.exes: raise ProcessLookupError()
        s.pid = pid
    def exe(s): return s.exes[s.pid]
    def name(s): return os.path.basename(s.exes[s.pid].replace("\\", "/"))
    def cwd(s): raise PermissionError()
psx = S(Process=FP, process_iter=lambda attrs: [])
b = FakeBackend({"doc.docx": [H(10, "Microsoft Word"), H(20, "Windows Audio", 3), H(30, "Windows Explorer", 4), H(40, "csrss.exe", 0), H(10, "Microsoft Word")]})
r = ue.find_lockers(f, b, psx)
hs = {h["pid"]: h for h in r["holders"]}
check("duplicates merged, sorted by name", len(r["holders"]) == 4 and [h["name"] for h in r["holders"]] == sorted((h["name"] for h in r["holders"]), key=str.lower))
check("word can be closed", hs[10]["kind"] == "app" and hs[10]["can_close"] and hs[10]["exe_name"] == "WINWORD.EXE" and hs[10]["why_not"] == "")
check("service can't", hs[20]["kind"] == "service" and not hs[20]["can_close"] and "Services" in hs[20]["why_not"])
check("explorer can, with its own kind", hs[30]["kind"] == "explorer" and hs[30]["can_close"])
check("csrss is critical by name", hs[40]["kind"] == "critical" and not hs[40]["can_close"] and "part of Windows" in hs[40]["why_not"])
check("path returned absolute", r["path"] == str(f) and r["truncated"] is False)
check("quoted path accepted", len(ue.find_lockers('"' + str(f) + '"', b, psx)["holders"]) == 4)
check("missing path", "not found" in (err(ue.find_lockers, T / "nope", b, psx) or ""))
check("own process never closable", not ue.can_close({"pid": os.getpid(), "kind": "app", "name": "python", "exe_name": "python"}))
check("pid 4 and 0 never closable", not ue.can_close({"pid": 4, "kind": "app", "name": "x", "exe_name": ""}) and not ue.can_close({"pid": 0, "kind": "app", "name": "x", "exe_name": ""}))
check("critical by exe name even if the label differs", not ue.can_close({"pid": 99, "kind": "app", "name": "Windows thing", "exe_name": "lsass.exe"}))
nb = ue.find_lockers(f, b, False)["holders"]; check("no psutil: still works, names from Windows", len(nb) == 4 and nb[0]["exe"] == "" and any(h["name"] == "Microsoft Word" for h in nb))
# folders
d = T / "proj"; (d / "sub").mkdir(parents=True)
for i in range(5): (d / f"f{i}.txt").write_text("x")
(d / "sub" / "g.txt").write_text("x")
bf = FakeBackend({"f2.txt": [H(10, "Word")], "g.txt": [H(10, "Word"), H(50, "Notepad")]})
class CwdProc:
    def __init__(s, pid, name, cwd): s.info = {"pid": pid, "name": name}; s._c = cwd
    def cwd(s): 
        if s._c is None: raise PermissionError()
        return s._c
ps2 = S(Process=FP, process_iter=lambda attrs: [CwdProc(60, "cmd.exe", str(d / "sub")), CwdProc(61, "other.exe", str(T / "elsewhere")), CwdProc(62, "x.exe", None), CwdProc(63, "cmd2.exe", str(d) + "x")])
r = ue.find_lockers(d, bf, ps2)
pids = {h["pid"]: h for h in r["holders"]}
check("folder: files checked, merged by pid", set(pids) == {10, 50, 60} and len(bf.calls) == 1 and len(bf.calls[0]) == 6, (set(pids), bf.calls))
check("folder: working-folder holder noted", "working folder" in pids[60]["note"] and pids[60]["name"] == "cmd.exe" and pids[10]["note"] == "")
check("sibling folder with the same prefix is not matched", 63 not in pids)
big = T / "big"; big.mkdir()
for i in range(ue.BATCH * 2 + 50): (big / f"{i}.t").write_text("")
bb = FakeBackend({}); rr = ue.find_lockers(big, bb, False)
check("big folder is checked in batches", [len(c) for c in bb.calls] == [ue.BATCH, ue.BATCH, 50] and rr["truncated"] is False)
orig_max = ue.MAX_FILES; ue.MAX_FILES = 100; bb = FakeBackend({}); rr = ue.find_lockers(big, bb, False); ue.MAX_FILES = orig_max
check("too many files: limited and reported", rr["truncated"] is True and sum(len(c) for c in bb.calls) == 100)
# closing
def holder(pid=10, **k): h = {"pid": pid, "name": "Microsoft Word", "exe_name": "WINWORD.EXE", "kind": "app", "can_close": True, "why_not": ""}; h.update(k); return h
class R:
    def __init__(s, rc, out="", e=""): s.returncode = rc; s.stdout = out; s.stderr = e
cmds = []
def run_ok(cmd, **k): cmds.append(cmd); return R(0, "SUCCESS")
check("polite close command", ue.close_program(holder(), False, run_ok, psx, "win32") == "closed" and cmds[-1] == ["taskkill", "/PID", "10"])
check("force close command", ue.close_program(holder(), True, run_ok, psx, "win32") == "closed" and cmds[-1] == ["taskkill", "/PID", "10", "/F"])
check("refuses critical", "part of Windows" in (err(ue.close_program, holder(40, name="csrss.exe", exe_name="csrss.exe", kind="critical", can_close=False, why_not="This is part of Windows. Closing it could crash the computer, so Toolbox won't."), True, run_ok, psx, "win32") or "") and cmds[-1][2] != "40")
check("refuses when the flag is faked", "part of Windows" in (err(ue.close_program, holder(40, name="csrss.exe", exe_name="csrss.exe", can_close=True), True, run_ok, psx, "win32") or "") or "can't be closed" in (err(ue.close_program, holder(40, name="csrss.exe", exe_name="csrss.exe", can_close=True), True, run_ok, psx, "win32") or ""))
check("refuses services", err(ue.close_program, holder(20, kind="service", can_close=False, why_not="This is a Windows service. Stop it from the Services app instead."), False, run_ok, psx, "win32") is not None)
check("refuses off Windows", "closed on Windows" in (err(ue.close_program, holder(), False, run_ok, psx, "linux") or ""))
check("process already gone", ue.close_program(holder(11), False, run_ok, psx, "win32") == "gone")
check("pid reused by another program is refused", "already closed" in (err(ue.close_program, holder(30, name="Microsoft Word", exe_name="WINWORD.EXE"), False, run_ok, psx, "win32") or ""))
check("taskkill 128 means gone", ue.close_program(holder(), False, lambda c, **k: R(128, "", "ERROR: The process \"10\" not found."), psx, "win32") == "gone")
check("access denied explained", "administrator" in (err(ue.close_program, holder(), True, lambda c, **k: R(1, "", "ERROR: Access is denied."), psx, "win32") or ""))
check("polite close that did not work", "Force close" in (err(ue.close_program, holder(), False, lambda c, **k: R(1, "", "ERROR: This process can only be terminated forcefully"), psx, "win32") or ""))
check("force failure", "could not be closed" in (err(ue.close_program, holder(), True, lambda c, **k: R(1, "", "ERROR: something"), psx, "win32") or ""))
def oserr(c, **k): raise OSError()
check("taskkill missing", "would not run" in (err(ue.close_program, holder(), True, oserr, psx, "win32") or ""))
check("no psutil: skips the identity check", ue.close_program(holder(), False, run_ok, False, "win32") == "closed")
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
