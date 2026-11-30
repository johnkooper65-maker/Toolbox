import sys, tempfile, json, hashlib
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import repair, rollback, update, safemode, core
d = Path(tempfile.mkdtemp()); cfg = d / "config.json"
cfg.write_text("{bad", encoding="utf-8"); (d / "config.json.bak").write_text('{"a": 1}', encoding="utf-8")
(d / "x.json").write_text("nope", encoding="utf-8"); (d / "ok.json").write_text("{}", encoding="utf-8")
pr = repair.check_data(d, cfg); kinds = sorted(p.kind for p in pr); print(kinds)
assert kinds == ["config", "data"]
out = repair.fix(pr); print(out)
assert json.loads(cfg.read_text()) == {"a": 1} and (d / "x.json.damaged").exists() and not (d / "x.json").exists()
assert (d / "config.json.damaged").exists()
assert repair.check_data(d, cfg) == []
# no good copy -> set aside
cfg.write_text("{bad", encoding="utf-8"); (d / "config.json.bak").write_text("{", encoding="utf-8")
pr = repair.check_data(d, cfg); assert [p.kind for p in pr] == ["config-reset"]; repair.fix(pr); assert not cfg.exists()
# program files
app = Path(tempfile.mkdtemp()); (app / "Toolbox.exe").write_bytes(b"MZ" + b"a" * 100); (app / "Uninstall.exe").write_bytes(b"MZ" + b"b" * 50)
def h(p): return [p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()]
(app / repair.HASHES).write_text(json.dumps({"Toolbox.exe": h(app / "Toolbox.exe"), "Uninstall.exe": h(app / "Uninstall.exe")}))
(app / repair.MANIFEST).write_text("Toolbox.exe\nUninstall.exe\n" + repair.HASHES + "\n" + repair.MANIFEST)
assert repair.check_program(app) == []
(app / "Toolbox.exe").write_bytes(b"MZ" + b"z" * 100)        # same size, different bytes
(app / "Uninstall.exe").unlink()
pr = repair.check_program(app); print(pr)
assert sorted(p.kind for p in pr) == ["changed", "missing"]
called = []
out = repair.fix(pr, reinstall=lambda: called.append(1) or "reinstalling")
assert called == [1] and out == ["reinstalling"]
assert repair.check_program(Path(tempfile.mkdtemp())) == []
# rollback script
sc = rollback.swap_script(r"C:\k\Toolbox.exe", r"C:\Program Files\Toolbox\Toolbox.exe")
assert "copy /y" in sc and "start \"\"" in sc and sc.count("\r\n") > 8
# safe mode
safemode._reset_for_tests()
tmp = Path(tempfile.mkdtemp()); core.CONFIG_PATH = tmp / "config.json"
assert safemode.init([], {}) == "" and not safemode.active()          # fails=1
assert safemode.init([], {}) == ""                                    # fails=2 (never marked healthy)
assert safemode.init([], {}) == "crash" and safemode.active()         # third start: automatic
assert safemode.override("tray") == (True, False) and safemode.override("language") == (False, None)
safemode.mark_healthy(); safemode._reset_for_tests()
assert safemode.init([], {}) == ""                                    # back to normal after a good run
safemode.mark_healthy(); safemode._reset_for_tests()
assert safemode.init(["--safe-mode"], {}) == "asked" and safemode.active()
safemode._reset_for_tests(); safemode.request_next()
assert safemode.init([], {}) == "asked"; safemode._reset_for_tests()
assert safemode.init([], {}) == ""                                    # the request was for one start only
safemode._reset_for_tests()
assert safemode.init([], {"TOOLBOX_SAFE_MODE": "1"}) == "asked"; safemode._reset_for_tests()
print("ok")
