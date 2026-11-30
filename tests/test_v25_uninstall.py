import os, sys, tempfile, zipfile, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/stage/toolbox/installer")
from pathlib import Path
import setup_app as s
from tkinter import messagebox, filedialog
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
(Path(home) / ".toolbox_config.json").write_text(json.dumps({"discord_token": "T", "settings": {"x": 1}}))
asked = []
def script(answers):
    it = iter(answers)
    def yn(title, msg, **kw):
        asked.append((msg, kw)); return next(it)
    return yn
infos = []
messagebox.showinfo = lambda *a, **k: infos.append(a)
messagebox.showwarning = lambda *a, **k: infos.append(("warn",) + a)
messagebox.askyesno = script([False]); check("no -> stop", s.uninstall_choices(None) == (False, False))
asked.clear(); messagebox.askyesno = script([True, False])
check("keep data", s.uninstall_choices(None) == (True, False))
check("keeping data is the highlighted default", asked[1][1].get("default") == "no", asked[1])
asked.clear(); messagebox.askyesno = script([True, True, False])
check("delete data without a copy", s.uninstall_choices(None) == (True, True) and len(asked) == 3)
out = Path(home) / "bk.zip"
filedialog.asksaveasfilename = lambda **k: str(out)
asked.clear(); messagebox.askyesno = script([True, True, True])
check("delete data after saving a copy", s.uninstall_choices(None) == (True, True))
check("copy is a real Toolbox backup", out.exists() and "manifest.json" in zipfile.ZipFile(out).namelist() and "config.json" in zipfile.ZipFile(out).namelist())
check("copy mentioned where to import it", any("Import" in str(i) for i in infos))
filedialog.asksaveasfilename = lambda **k: ""
asked.clear(); messagebox.askyesno = script([True, True, True, False])
check("cancelling the save then declining keeps data", s.uninstall_choices(None) == (True, False))
check("that confirmation defaults to No", asked[3][1].get("default") == "no")
asked.clear(); messagebox.askyesno = script([True, True, True, True])
check("cancelling the save then confirming deletes", s.uninstall_choices(None) == (True, True))
from toolbox_app import backup
def bad(*a, **k): raise backup.BackupError("disk full")
real = backup.export_backup; backup.export_backup = bad
filedialog.asksaveasfilename = lambda **k: str(Path(home) / "x.zip")
infos.clear(); messagebox.askyesno = script([True, True, True])
check("failed copy never deletes the data", s.uninstall_choices(None) == (True, False) and any("disk full" in str(i) for i in infos))
backup.export_backup = real
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
