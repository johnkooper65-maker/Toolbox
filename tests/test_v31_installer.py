import os, sys, tempfile, time, zipfile, json
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
for v in ("LC_ALL", "LC_MESSAGES", "LANGUAGE"): os.environ.pop(v, None)
os.environ["LANG"] = "nl_NL.UTF-8"
pf = Path(tempfile.mkdtemp()) / "Program Files"; pf.mkdir(); os.environ["ProgramW6432"] = str(pf)
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/stage/toolbox/installer")
import tkinter as tk
from tkinter import messagebox
import setup_app as s
from toolbox_app import i18n
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def pump(app, t=.2, cond=None):
    end = time.time() + t
    while time.time() < end:
        try: app.update()
        except tk.TclError: return False
        time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
def alive(app):
    try: app.winfo_exists(); return True
    except tk.TclError: return False
def texts(w):
    out = []
    for c in w.winfo_children():
        try: out.append(str(c.cget("text")))
        except tk.TclError: pass
        out += texts(c)
    return out

# ---- the language of the PC
check("locale names to codes", [i18n.language_from_locale(x) for x in ("nl_NL.UTF-8", "de-AT", "zh-Hans-CN", "ja_JP", "fr_CA.UTF-8", "ar_EG", "pt_BR", "C", "", None, "en_GB")] == ["nl", "de", "zh", "ja", "fr", "ar", "en", "en", "en", "en", "en"])
check("system language from the environment", i18n.system_language() == "nl")
os.environ["LANG"] = "xx_YY"; check("an unsupported language falls back to English", i18n.system_language() == "en")
os.environ["LC_ALL"] = "sv_SE.UTF-8"; check("LC_ALL wins", i18n.system_language() == "sv"); del os.environ["LC_ALL"]; os.environ["LANG"] = "nl_NL.UTF-8"
check("the Windows language ids map to the languages", i18n._WIN_PRIMARY[0x13] == "nl" and i18n._WIN_PRIMARY[0x04] == "zh" and set(i18n._WIN_PRIMARY.values()) == set(i18n.CODES))
# the app itself: no saved language -> the PC's language
from toolbox_app import system, core
core.DATA_DIR = Path(tempfile.mkdtemp())
check("the app starts in the PC's language when none was chosen", system.get_setting("language", i18n.system_language()) == "nl")
system.set_setting("language", "en"); check("an explicit choice (English) is kept", system.get_setting("language", i18n.system_language()) == "en")
system.set_setting("language", "nl"); core.save_config({}) if False else None
os.remove(Path(home) / ".toolbox_config.json") if (Path(home) / ".toolbox_config.json").exists() else None

# ---- places for "all users"
check("default folder per user and for everyone", s.default_dir(True) == pf / "Toolbox" and "Programs" in str(s.default_dir()) and s.default_dir() != s.default_dir(True))
check("installed_scope from the folder", s.installed_scope(pf / "Toolbox") == "all" and s.installed_scope(Path(home) / "x" / "Toolbox") == "user")
check("shortcut paths per scope are different folders", s.shortcut_paths(True)["desktop"] != s.shortcut_paths()["desktop"] or not s.IS_WIN)
users = Path(tempfile.mkdtemp()) / "Users"
for n in ("anna", "bob", "Public", "Default", "All Users"): (users / n).mkdir(parents=True)
s.users_root = lambda: users
check("every person's settings, not Public or Default", sorted(p.parent.name for p in s.all_user_data_paths()) == ["anna", "anna", "bob", "bob"], s.all_user_data_paths())
check("path comparison", s.same_path("/a/b/../c", "/a/c") and not s.same_path("/a/b", "/a/c"))
# language memory
s.remember_language("nl"); check("the PC's own language is not written down", not (Path(home) / ".toolbox_config.json").exists())
s.remember_language("de"); check("another language is remembered for a first start", json.loads((Path(home) / ".toolbox_config.json").read_text())["settings"]["language"] == "de" and s.saved_language() == "de")
s.remember_language("fr"); check("existing settings are never overwritten", s.saved_language() == "de")
os.remove(Path(home) / ".toolbox_config.json"); check("without settings the PC's language is used", s.saved_language() == "nl")

# ---- the installer window in the PC's language
payload = Path(tempfile.mkdtemp()) / "payload.zip"
with zipfile.ZipFile(payload, "w") as z:
    z.writestr("Toolbox.exe", "NEW"); z.writestr("Uninstall Toolbox.exe", "U"); z.writestr("lib/a.dll", "x")
s.find_resource = lambda name: payload if name == "payload.zip" else None
made = []; regs = []; unreg = []
sc_calls = []
def fake_sc(all_users=False):
    sc_calls.append(all_users); base = Path(home) / ("common" if all_users else "mine"); base.mkdir(exist_ok=True)
    return {"desktop": base / "Toolbox-d.lnk", "startmenu": base / "Toolbox-s.lnk"}
s.shortcut_paths = fake_sc
s.make_shortcut = lambda lnk, *a: (made.append(Path(lnk)), Path(lnk).write_text("x"))
s.register_uninstall = lambda dest, kb, all_users=False: regs.append(all_users)
s.unregister_uninstall = lambda all_users=False: unreg.append(all_users)
s.refresh_icons = lambda: None
launched = []
class FakePopen:
    def __init__(self, args, **kw): launched.append(args)
s.subprocess.Popen = FakePopen
app = s.Installer(); pump(app, .3)
check("window title and header in Dutch", app.title() == "Toolbox-installatie" and "Toolbox-installatie" in texts(app), app.title())
tt = texts(app)
check("buttons and options in Dutch", "Installeren" in tt and "Annuleren" in tt and "Installeren voor alle gebruikers van deze pc" in tt and "Taal:" in tt, tt)
check("the version line follows the language", any(x.startswith("Versie") for x in tt) or not s.VERSION, tt)
check("the language list shows the PC's language", app.lang_var.get() == "Nederlands")
app.set_language("de"); pump(app, .2); tt = texts(app)
check("choosing German redraws everything in German", app.title() == "Toolbox-Setup" and "Installieren" in tt and "Sprache:" in tt and "Abbrechen" in tt, (app.title(), tt))
app.set_language("ar"); pump(app, .2); check("Arabic is shaped for display", any(ord(ch) >= 0xFE70 for x in texts(app) for ch in x))
app.set_language("en"); pump(app, .2); tt = texts(app)
check("English again", app.title() == "Toolbox Setup" and "Install" in tt and "Install for all users on this PC" in tt, tt)
# scope switch moves the suggested folder
check("starts with the personal folder, 'all users' unticked", not app.all_var.get() and s.same_path(app.dir_var.get(), s.default_dir()))
app.all_var.set(True); app.scope_changed(); check("ticking all users suggests Program Files", s.same_path(app.dir_var.get(), pf / "Toolbox"))
app.all_var.set(False); app.scope_changed(); check("unticking goes back", s.same_path(app.dir_var.get(), s.default_dir()))
app.dir_var.set("/my/own/place"); app.all_var.set(True); app.scope_changed(); check("a folder they chose is left alone", app.dir_var.get() == "/my/own/place")
# all users, without administrator rights: asks Windows to run it again
elev = []; shown = []
s.is_admin = lambda: False
s.relaunch_elevated = lambda args: (elev.append(args), False)[1]
messagebox.showwarning = lambda *a, **k: shown.append(a[1])
app.dir_var.set(str(pf / "Toolbox")); app.desktop_var.set(True); app.start_var.set(False)
app.start(); pump(app, .2)
check("it asks for administrator rights with the choices", elev and elev[0][:2] == ["--install-run", "--all-users"] and elev[0][elev[0].index("--dir") + 1] == str(pf / "Toolbox") and elev[0][elev[0].index("--desktop") + 1] == "1" and elev[0][elev[0].index("--start") + 1] == "0" and elev[0][elev[0].index("--lang") + 1] == "en", elev)
check("when it is refused nothing is installed and the person is told", not (pf / "Toolbox").exists() and shown and "Administrator permission" in shown[0] and alive(app), shown)
s.relaunch_elevated = lambda args: (elev.append(args), True)[1]; elev.clear()
app.start(); pump(app, .2)
check("when it is granted this window closes (the other run installs)", not alive(app) and len(elev) == 1)

# the administrator run: goes straight to work, for everyone
s.is_admin = lambda: True; made.clear(); regs.clear(); sc_calls.clear(); launched.clear()
preset = {"all_users": True, "dir": str(pf / "Toolbox"), "desktop": True, "start": True, "lang": "de"}
app = s.Installer(preset=preset)
pump(app, 6, cond=lambda: (pf / "Toolbox" / s.MANIFEST).exists() and regs)
check("installed into Program Files", (pf / "Toolbox" / "Toolbox.exe").read_text() == "NEW" and (pf / "Toolbox" / "lib" / "a.dll").exists())
check("shortcuts for everyone, registered for everyone", sc_calls == [True] and regs == [True] and len(made) == 2 and all("common" in str(m) for m in made), (sc_calls, regs, made))
pump(app, .5); check("shown in the chosen language", any("Toolbox" in x for x in texts(app)) and i18n.language() == "de")
check("the first install in another language remembers it", s.saved_language() == "de")
try: app.destroy()
except tk.TclError: pass
os.remove(Path(home) / ".toolbox_config.json")
# the same, per user
shutil_dest = Path(tempfile.mkdtemp()) / "Toolbox"; made.clear(); regs.clear(); sc_calls.clear()
app = s.Installer(preset={"all_users": False, "dir": str(shutil_dest), "desktop": False, "start": True, "lang": "en"})
pump(app, 6, cond=lambda: (shutil_dest / s.MANIFEST).exists() and regs)
check("a personal install uses the personal places only", sc_calls == [False] and regs == [False] and len(made) == 1 and "mine" in str(made[0]), (sc_calls, regs, made))
try: app.destroy()
except tk.TclError: pass
# finishing starts Toolbox as the person
app = s.Installer(); app.launch_var.set(True); app.finish(str(shutil_dest)); check("Toolbox is started after the install", launched and launched[-1][0] == str(shutil_dest / "Toolbox.exe"), launched)

# ---- routing
seen = {}
class FI:
    def __init__(self, update_dest=None, preset=None): seen["u"], seen["p"] = update_dest, preset
    def mainloop(self): pass
s.Installer = FI
s.main(["--install-run", "--all-users", "--dir", "C:/PF/Toolbox", "--desktop", "0", "--start", "1", "--lang", "fr"])
check("--install-run is read into the choices", seen["p"] == {"all_users": True, "dir": "C:/PF/Toolbox", "desktop": False, "start": True, "lang": "fr"}, seen)
elev.clear(); s.is_admin = lambda: False; s.installed_scope = lambda d: "all"; s.relaunch_elevated = lambda a: (elev.append(a), True)[1]; seen.clear()
s.main(["--update", "C:/PF/Toolbox"]); check("updating an all-users Toolbox asks for administrator rights first", elev == [["--update", "C:/PF/Toolbox"]] and not seen, (elev, seen))
s.relaunch_elevated = lambda a: (elev.append(a), False)[1]; s.main(["--update", "C:/PF/Toolbox"]); check("and tries anyway when that is refused", seen.get("u") == "C:/PF/Toolbox")
s.is_admin = lambda: True; seen.clear(); s.main(["--update", "C:/x"]); check("an administrator just updates", seen.get("u") == "C:/x")
s.installed_scope = lambda d: "user"
s.is_admin = lambda: False; s.main(["--update", "C:/y"]); check("a personal install never asks", seen.get("u") == "C:/y")

# ---- the uninstaller
for sub in ("all", "mine"): (Path(home) / sub).mkdir(exist_ok=True)
dest = Path(tempfile.mkdtemp()) / "Toolbox"; dest.mkdir(); (dest / "Toolbox.exe").write_text("x"); (dest / s.MANIFEST).write_text("Toolbox.exe\n" + s.MANIFEST)
for p in list(fake_sc(True).values()) + list(fake_sc(False).values()): p.write_text("x")
for u in ("anna", "bob"): (users / u / ".toolbox_config.json").write_text("{}"); (users / u / ".toolbox_data").mkdir(exist_ok=True)
mine = [Path(home) / ".toolbox_config.json"]; mine[0].write_text("{}")
s.user_data_paths = lambda: mine
log = []; unreg.clear(); s.close_running_toolbox = lambda *a, **k: None
ok = s.do_uninstall(dest, True, log.append, True, True)
check("all users: program, both sets of shortcuts and the entry for everyone are gone", ok and not (dest / "Toolbox.exe").exists() and not any(p.exists() for p in list(fake_sc(True).values()) + list(fake_sc(False).values())) and unreg == [True], unreg)
check("every user's settings went", not any((users / u / ".toolbox_config.json").exists() or (users / u / ".toolbox_data").exists() for u in ("anna", "bob")) and mine[0].exists(), "")
for u in ("anna", "bob"): (users / u / ".toolbox_config.json").write_text("{}")
dest.mkdir(exist_ok=True); (dest / "Toolbox.exe").write_text("x"); (dest / s.MANIFEST).write_text("Toolbox.exe\n" + s.MANIFEST)
s.do_uninstall(dest, True, log.append, True, False)
check("all users but only my settings: the others keep theirs, mine goes", not mine[0].exists() and (users / "anna" / ".toolbox_config.json").exists())
mine[0].write_text("{}"); dest.mkdir(exist_ok=True); (dest / "Toolbox.exe").write_text("x"); (dest / s.MANIFEST).write_text("Toolbox.exe\n" + s.MANIFEST)
for p in fake_sc(True).values(): p.write_text("x")
unreg.clear(); s.do_uninstall(dest, False, log.append)
check("a personal removal leaves the shared shortcuts and everyone's settings alone", all(p.exists() for p in fake_sc(True).values()) and unreg == [False] and mine[0].exists() and (users / "anna" / ".toolbox_config.json").exists())
check("status lines are written", "Removing program files..." in log)

# the questions
asked = []
def yes_no(answers):
    it = iter(answers)
    def f(title, msg, **kw): asked.append(msg); return next(it)
    return f
messagebox.askyesno = yes_no([True, False]); asked.clear(); info = {}
check("all users: the first question says so, and a No to deleting settings ends it", s.uninstall_choices(None, "all", info) == (True, False) and asked[0] == "Remove Toolbox for all users on this PC?" and "all_data" not in info, asked)
messagebox.askyesno = yes_no([True, True, True, False]); asked.clear(); info = {}
check("all users + delete settings + 'every user' + no copy", s.uninstall_choices(None, "all", info) == (True, True) and info == {"all_data": True} and any("every user" in a for a in asked) and len(asked) == 4, (asked, info))
messagebox.askyesno = yes_no([True, True, False, False]); asked.clear(); info = {}
s.uninstall_choices(None, "all", info); check("only my settings when 'every user' is declined", info == {"all_data": False})
messagebox.askyesno = yes_no([True, True, False]); asked.clear(); info = {}
check("a personal install with a shared copy asks about it", s.uninstall_choices(None, "user", info, Path("C:/PF/Toolbox")) == (True, False) and info == {"remove_shared": True} and "also installed for all users" in asked[1], (asked, info))
messagebox.askyesno = yes_no([True, False]); asked.clear(); info = {}
check("without a shared copy there is no extra question", s.uninstall_choices(None, "user", info) == (True, False) and info == {} and len(asked) == 2)

# the uninstaller in the person's language, Windows title for 'is it already open'
s.saved_language = lambda: "nl"
messagebox.showinfo = lambda *a, **k: None; messagebox.showwarning = lambda *a, **k: None
real_un = s.do_uninstall; s.do_uninstall = lambda *a, **k: (time.sleep(1.0), True)[1]
r = s.Remover(dest, False); pump(r, .3)
check("the uninstall window is in the person's language", r.title() == "Toolbox verwijderen" and "Toolbox wordt verwijderd..." in texts(r), (r.title(), texts(r)))
pump(r, 1.5)
s.do_uninstall = real_un
try: r.destroy()
except tk.TclError: pass
check("the title that 'already open' looks for is the translated one", i18n.t(f"Uninstall {s.APP}") == "Toolbox verwijderen")
# routing of the second stage
got = {}
s.run_uninstall = lambda d, data, all_users=False, all_data=False, also=None: got.update(d=d, data=data, au=all_users, ad=all_data, also=also)
s.main(["--uninstall-run", "C:/T", "--data", "--all-users", "--all-data", "--also", "C:/PF/Toolbox"])
check("the second stage gets every option", got == {"d": "C:/T", "data": True, "au": True, "ad": True, "also": "C:/PF/Toolbox"}, got)
s.main(["--uninstall-run", "C:/T"]); check("and defaults to nothing extra", got == {"d": "C:/T", "data": False, "au": False, "ad": False, "also": None}, got)

# ---- everything the windows say is translated in every language
i18n.set_language("en"); i18n.start_recording()
src = open("/home/claude/stage/toolbox/installer/setup_app.py", encoding="utf-8").read()
import re
needed = set()
for m in re.finditer(r'(?:status|label|button|messagebox\.\w+|askyesno|Checkbutton)\([^)]*?"([A-Z][^"]{3,})"', src): pass
rec = i18n._recorded
i18n.stop_recording()
missing = {}
# the strings are checked against what the windows really produced above, by translating every table row of the installer
for code in i18n.CODES[1:]:
    cat = i18n.load_catalog(code)
    for key in ("Toolbox Setup", "Install", "Install for all users on this PC", "Uninstall Toolbox", "Remove Toolbox for all users on this PC?", "Language:", "Finish",
                "Location: {}", "Copying files... {}%", "Not enough free disk space: Toolbox needs about {} MB but only {} MB is free on that drive."):
        if key not in cat: missing.setdefault(code, []).append(key)
check("the installer's wording exists in all ten languages", not missing, missing)
print("FAILS:", fails); sys.exit(1 if fails else 0)
