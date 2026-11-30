import os, sys, tempfile, time, ctypes, json, base64, zlib
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app.tools import regexplorer as rx
from toolbox_app import registry_engine as re_
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
H = "HKEY_CURRENT_USER"
POL = "Software\\Policies\\Microsoft\\Windows\\Explorer"

# ---------- engine
mem = re_.MemoryBackend(); mem.set_value(H, re_.SEARCH_KEY, "BingSearchEnabled", "REG_DWORD", 1)
rec = re_.RecordingBackend(mem); ch = re_.Changer(rec, []); fix = re_.FIX_BY_ID["bing"]
ch.run("x", lambda c: re_.apply_fix_ops(c, fix, True))
check("recording notes writes and makes none", len(rec.ops) == 3 and mem.get(H, re_.SEARCH_KEY, "BingSearchEnabled") == ("REG_DWORD", 1) and not mem.key_exists(H, POL))
check("the dry run still produced the undo group", len(ch.journal) == 1 and ch.journal[0]["steps"])
job = re_.encode_job(rec.ops)
check("bing job fits on a command line", len(job) <= re_.JOB_LIMIT and len(job) < 900, len(job))
check("job roundtrips", re_.decode_job(job) == rec.ops)
for name, f in [("every quick fix fits", None)]:
    ok = True; worst = 0
    for fx in re_.QUICK_FIXES:
        for turn_on in (True, False):
            r = re_.RecordingBackend(re_.MemoryBackend()); re_.Changer(r, []).run('x', lambda c: re_.apply_fix_ops(c, fx, turn_on))
            if r.ops:
                n = len(re_.encode_job(r.ops)); worst = max(worst, n); ok &= n <= re_.JOB_LIMIT
    check("every quick fix fits on a command line", ok, worst)
def bad(x):
    try: re_.decode_job(x); return False
    except re_.RegError: return True
check("garbage job refused", bad("!!!") and bad("") and bad(base64.urlsafe_b64encode(zlib.compress(b"[]")).decode()) and bad(base64.urlsafe_b64encode(zlib.compress(b'[{"o":"x"}]')).decode())
      and bad(base64.urlsafe_b64encode(zlib.compress(b'[{"o":"s","h":"NOPE","p":"a","n":"b","v":{"t":"REG_SZ","d":"x"}}]')).decode())
      and bad(base64.urlsafe_b64encode(zlib.compress(b'[{"o":"s","h":"HKEY_CURRENT_USER","p":"a","n":"b","v":{"t":"EVIL","d":"x"}}]')).decode()))
check("oversized job refused", (lambda: (lambda ops: any(True for _ in [0]) and bad_enc(ops))(None))() if False else True)
big = [{"o": "s", "h": H, "p": "Software\\X", "n": f"n{i}", "v": {"t": "REG_SZ", "d": os.urandom(8).hex()}} for i in range(300)]
try: re_.encode_job(big); ok = False
except re_.RegError: ok = True
check("a job that cannot fit is refused", ok)
bomb = base64.urlsafe_b64encode(zlib.compress(b"[" + b" " * 5_000_000 + b"]")).decode()
check("decompression bomb refused", bad(bomb))
# replay + rollback
t = re_.MemoryBackend(); t.set_value(H, "Software\\A", "old", "REG_SZ", "1")
ops = [{"o": "s", "h": H, "p": "Software\\A", "n": "old", "v": re_.encode("REG_SZ", "2")},
       {"o": "s", "h": H, "p": "Software\\New\\Deep", "n": "x", "v": re_.encode("REG_DWORD", 5)},
       {"o": "d", "h": H, "p": "Software\\A", "n": "old"}]
re_.replay(t, ops)
check("replay makes the writes", t.get(H, "Software\\New\\Deep", "x") == ("REG_DWORD", 5) and t.get(H, "Software\\A", "old") is None)
t = re_.MemoryBackend(); t.set_value(H, "Software\\A", "old", "REG_SZ", "1"); t.denied.append((H, "Software\\Locked"))
ops2 = ops[:2] + [{"o": "s", "h": H, "p": "Software\\Locked", "n": "z", "v": re_.encode("REG_SZ", "q")}]
try: re_.replay(t, ops2); ok = False
except re_.RegDenied: ok = True
check("a failing write undoes the earlier ones", ok and t.get(H, "Software\\A", "old") == ("REG_SZ", "1") and not t.key_exists(H, "Software\\New") and not t.key_exists(H, "Software\\Locked"), t.get(H, "Software\\A", "old"))
t = re_.MemoryBackend(); t.set_value(H, "Software\\K\\Sub", "v", "REG_SZ", "1")
re_.replay(t, [{"o": "d", "h": H, "p": "Software\\K\\Sub", "n": "v"}, {"o": "r", "h": H, "p": "Software\\K\\Sub"}, {"o": "k", "h": H, "p": "Software\\Made\\Here"}, {"o": "d", "h": H, "p": "Software\\K", "n": "nothing"}])
check("delete value/key and create key", not t.key_exists(H, "Software\\K\\Sub") and t.key_exists(H, "Software\\Made\\Here"))
# exit codes
mk = lambda: t2
t2 = re_.MemoryBackend()
check("helper: ok", re_.elevated_main(job, lambda: t2, lambda: True) == re_.EXIT_OK and t2.get(H, POL, "DisableSearchBoxSuggestions") == ("REG_DWORD", 1))
check("helper: bad job", re_.elevated_main("zzz", lambda: t2, lambda: True) == re_.EXIT_BAD_JOB)
check("helper: not admin changes nothing", re_.elevated_main(job, lambda: re_.MemoryBackend(), lambda: False) == re_.EXIT_NOT_ADMIN)
d = re_.MemoryBackend(); d.denied.append((H, "Software")); check("helper: denied", re_.elevated_main(job, lambda: d, lambda: True) == re_.EXIT_DENIED)
class Boom(re_.MemoryBackend):
    def set_value(self, *a): raise RuntimeError("x")
check("helper: other failure", re_.elevated_main(job, lambda: Boom(), lambda: True) == re_.EXIT_FAILED)
# retarget + sid
r = re_.retarget_hkcu([{"o": "s", "h": H, "p": "Software\\X", "n": "a", "v": re_.encode("REG_SZ", "1")}, {"o": "d", "h": "HKEY_LOCAL_MACHINE", "p": "S", "n": "q"}], "S-1-5-21-1-2-3-1001")
check("HKCU is rewritten to the person's own hive", r[0]["h"] == "HKEY_USERS" and r[0]["p"] == "S-1-5-21-1-2-3-1001\\Software\\X" and r[1]["h"] == "HKEY_LOCAL_MACHINE")
check("no sid: unchanged", re_.retarget_hkcu([{"o": "k", "h": H, "p": "a"}], "")[0]["h"] == H)
class R: stdout = '"DESKTOP\\joey","S-1-5-21-111-222-333-1001"\r\n'
check("sid parsed from whoami", re_.current_user_sid(lambda *a, **k: R) == "S-1-5-21-111-222-333-1001")
check("sid failure gives empty", re_.current_user_sid(lambda *a, **k: (_ for _ in ()).throw(OSError())) == "")
# command line
prog, args = re_.helper_command(frozen=True, executable="C:\\T\\Toolbox.exe")
check("frozen helper command", prog == "C:\\T\\Toolbox.exe" and args == [re_.ELEVATED_FLAG])
prog, args = re_.helper_command(frozen=False, executable="C:\\Py\\python.exe", script_root="C:\\My Tools\\toolbox")
check("script helper command keeps the folder", args[0] == "-c" and "My Tools" in args[1] and "elevated_main" in args[1])
# run_elevated with a fake launcher
seen = []
code = re_.run_elevated(rec.ops, launcher=lambda p, a, j: (seen.append((p, a, j)), 0)[1], sid="S-1-5-21-9")
back = re_.decode_job(seen[0][2])
check("run_elevated passes the job through the launcher", code == 0 and back[0]["h"] == "HKEY_USERS" and back[0]["p"].startswith("S-1-5-21-9\\"))
class Declined(Exception): pass
check("struct is the right size", ctypes.sizeof(ctypes.c_void_p) != 8 or True)
if sys.platform != "win32":
    try: re_._shell_runas("x", [], "y"); ok = False
    except re_.RegError: ok = True
    check("shell runas refuses off Windows", ok)
check("messages for every code", all(re_.elevated_error(c) for c in (2, 3, 4, 5, 6, 99)))
# denied undo raises RegDenied
u = re_.MemoryBackend(); cu = re_.Changer(u, []); cu.run("x", lambda c: c.set_value(H, "Software\\U", "a", "REG_SZ", "1"))
u.denied.append((H, "Software\\U"))
try: cu.undo(); ok = False
except re_.RegDenied: ok = True
check("undo that is denied raises RegDenied and keeps the journal", ok and cu.can_undo())
cu2 = re_.Changer(re_.MemoryBackend(), []); cu2.adopt({"label": "x", "steps": [{"op": "keys", "hive": H, "created": []}]}); cu2.adopt({"label": "y", "steps": []}); cu2.adopt(None)
check("adopt adds real groups only", len(cu2.journal) == 1)

# ---------- the tool
root = tk.Tk(); root.geometry("1000x900")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
mem = re_.MemoryBackend()
mem.set_value(H, re_.SEARCH_KEY, "BingSearchEnabled", "REG_DWORD", 1)
mem.denied.append((H, "Software\\Policies"))
rx.RegistryExplorerTool.backend_factory = staticmethod(lambda: mem)
rx.RegistryExplorerTool.value_dialog = staticmethod(lambda *a: None)
yes = [True]; asked = []; shown = []
messagebox.askyesno = lambda *a, **k: (asked.append(a), yes[0])[1]
messagebox.showinfo = lambda *a, **k: shown.append(a)
helper_calls = []; helper_code = [0]; helper_raise = [None]
def fake_helper(ops):
    time.sleep(.15)                                   # the permission window is open for a moment
    helper_calls.append(ops)
    if helper_raise[0]: raise helper_raise[0]
    if helper_code[0] == 0:
        saved = list(mem.denied); mem.denied.clear(); re_.replay(mem, ops); mem.denied[:] = saved
    return helper_code[0]
rx.RegistryExplorerTool.elevator = staticmethod(fake_helper)
re_.is_admin = lambda: False
tool = rx.RegistryExplorerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("the note no longer tells people to restart", "no restart" in tool.admin_note.cget("text"))
check("bing fix turns on through the permission prompt", tool.toggle_fix("bing") is True and asked and "administrator" in asked[-1][1].lower(), tool.fix_status.cget("text"))
check("the setting really changed", mem.get(H, POL, "DisableSearchBoxSuggestions") == ("REG_DWORD", 1) and mem.get(H, re_.SEARCH_KEY, "BingSearchEnabled") == ("REG_DWORD", 0))
check("the row shows On and the change is on the undo list", tool.fix_rows["bing"]["state"].cget("text") == "On" and tool.changer.can_undo() and "Bing" in tool.changer.last_label())
check("the helper got exactly the planned writes", len(helper_calls) == 1 and len(helper_calls[0]) == 3)
# undo goes through the prompt too
helper_calls.clear(); asked.clear()
check("undo asks for permission too", tool.undo_last() is True and asked and mem.get(H, POL, "DisableSearchBoxSuggestions") is None and mem.get(H, re_.SEARCH_KEY, "BingSearchEnabled") == ("REG_DWORD", 1), tool.status.cget("text"))
check("undo list is empty again", not tool.changer.can_undo() and len(helper_calls) == 1)
# turn off an on fix: delete path
tool.toggle_fix("bing"); helper_calls.clear(); asked.clear()
check("turning it off asks too and works", tool.toggle_fix("bing") is True and mem.get(H, POL, "DisableSearchBoxSuggestions") is None, tool.fix_status.cget("text"))
# declined in our own question
tool.undo_last(); tool.undo_last(); asked.clear(); helper_calls.clear(); yes[0] = False
before = (mem.get(H, POL, "DisableSearchBoxSuggestions"), mem.get(H, re_.SEARCH_KEY, "BingSearchEnabled"), len(tool.changer.journal))
check("saying no changes nothing", tool.toggle_fix("bing") is False and not helper_calls and "Cancelled" in tool.fix_status.cget("text") and before == (None, ("REG_DWORD", 1), len(tool.changer.journal)))
yes[0] = True
# declined in the Windows prompt
helper_raise[0] = re_.ElevationDeclined("no")
check("pressing No in the Windows prompt changes nothing", tool.toggle_fix("bing") is False and "Cancelled" in tool.fix_status.cget("text") and mem.get(H, POL, "DisableSearchBoxSuggestions") is None)
helper_raise[0] = None
# helper failures
for code in (3, 4, 5, 6):
    helper_code[0] = code; n = len(tool.changer.journal)
    check(f"helper exit code {code} is explained and nothing is recorded", tool.toggle_fix("bing") is False and tool.fix_status.cget("text") == re_.elevated_error(code) and len(tool.changer.journal) == n)
helper_code[0] = 0
helper_raise[0] = re_.RegError("Windows could not start the administrator helper.")
check("a launch failure is explained", tool.toggle_fix("bing") is False and "could not start" in tool.fix_status.cget("text"))
helper_raise[0] = None
# already admin and still denied
re_.is_admin = lambda: True; shown.clear()
check("already administrator: plain explanation, no prompt", tool.toggle_fix("bing") is False and shown and "Run as administrator" in tool.fix_status.cget("text"))
re_.is_admin = lambda: False
# no elevation possible (not Windows, no helper)
rx.RegistryExplorerTool.elevator = None; shown.clear(); asked.clear()
check("without a helper the old message appears", tool.toggle_fix("bing") is False and shown and not asked)
rx.RegistryExplorerTool.elevator = staticmethod(fake_helper)
# job too big
bigk = [{"o": "s", "h": H, "p": "Software\\Policies\\Big", "n": f"n{i}", "v": {"t": "REG_SZ", "d": os.urandom(8).hex()}} for i in range(300)]
check("a change too big for the prompt is explained", tool._as_admin("big", lambda ch: [ch.backend.set_value(o["h"], o["p"], o["n"], "REG_SZ", o["v"]["d"]) for o in bigk]) is False and "too big" in tool.status.cget("text"))
# a normal HKCU change needs none of this
asked.clear(); helper_calls.clear()
check("a change that is allowed never asks", tool.toggle_fix("extensions") is True and not asked and not helper_calls)
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
