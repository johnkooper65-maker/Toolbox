"""V35.1: the startup manager engine (memory registry, fake folders)."""
import os, sys
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import registry_engine as re_, startup_engine as se
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)

HC, HL = se.HKCU, se.HKLM
b = re_.MemoryBackend()
b.set_value(HC, se.RUN_PATH, "Spotify", "REG_SZ", r'"C:\Users\joeyk\AppData\Roaming\Spotify\Spotify.exe" --autostart --minimized')
b.set_value(HC, se.RUN_PATH, "Discord", "REG_SZ", r"C:\Users\joeyk\AppData\Local\Discord\Update.exe --processStart Discord.exe")
b.set_value(HC, se.RUN_PATH, "MysteryThing", "REG_SZ", r"C:\Users\joeyk\Downloads\thing.exe")
b.set_value(HC, se.RUN_PATH, "NumberValue", "REG_DWORD", 5)                       # not a command: ignored
b.set_value(HL, se.RUN_PATH, "SecurityHealth", "REG_EXPAND_SZ", r"%windir%\system32\SecurityHealthSystray.exe")
b.set_value(HL, se.RUN_PATH, "RtkAudUService", "REG_SZ", r'"C:\Windows\System32\DriverStore\FileRepository\realtek\RtkAudUService64.exe" -background')
b.set_value(HL, se.RUN32_PATH, "Adobe Acrobat Synchronizer", "REG_SZ", r'"C:\Program Files (x86)\Adobe\Acrobat\AcroSync.exe"')
folders = [("user_folder", "U"), ("common_folder", "C")]
files = {"U": ["desktop.ini", "My script.ahk", "OBS Studio.lnk"], "C": ["Everything.lnk"]}
lister = lambda p: files.get(p, [])
items = se.entries(b, folders, lister)
names = {e["name"] for e in items}
check("registry + folder items are listed", names == {"Spotify", "Discord", "MysteryThing", "SecurityHealth", "RtkAudUService", "Adobe Acrobat Synchronizer", "My script", "OBS Studio", "Everything"}, names)
check("desktop.ini and non-text values are skipped", "desktop" not in " ".join(names).lower() and "NumberValue" not in names)
by = {e["name"]: e for e in items}
check("all start out enabled", all(e["enabled"] for e in items))
check("where / scope are set", by["Spotify"]["scope"] == "user" and by["SecurityHealth"]["scope"] == "machine" and by["Adobe Acrobat Synchronizer"]["where"].startswith("Registry, 32-bit") and by["Everything"]["scope"] == "machine")
check("exe_of handles quotes, arguments and spaces", se.exe_of('"C:\\A B\\x.exe" -min') == "C:\\A B\\x.exe" and se.exe_of("C:\\a\\b.exe /s") == "C:\\a\\b.exe" and se.exe_of("") == "" and se.exe_of('"C:\\x y\\z.exe') == "C:\\x y\\z.exe")
check("program_name", se.program_name('"C:\\Program Files\\Foo Bar\\foobar.exe" -x') == "foobar")
check("known programs get their own text", by["Spotify"]["title"] == "Spotify" and by["Discord"]["title"] == "Discord" and by["SecurityHealth"]["advice"] == "keep" and by["My script"]["title"] == "AutoHotkey script")
check("audio helper is recognised", by["RtkAudUService"]["title"] == "Audio driver helper", by["RtkAudUService"]["title"])
check("Adobe is recognised", by["Adobe Acrobat Synchronizer"]["title"] == "Adobe")
check("an unknown program in Downloads is flagged", by["MysteryThing"]["advice"] == "unknown" and "Downloads" in by["MysteryThing"]["title"], by["MysteryThing"]["title"])
check("short words only match whole words", se.describe("Jobsearch", r"C:\x\jobsearch.exe")[0] != "OBS Studio", se.describe("Jobsearch", r"C:\x\jobsearch.exe"))
check("a user name in the path does not fool it", se.describe("Thing", r"C:\Users\steam\Thing\thing.exe")[0] != "Steam")
check("an unknown program in Program Files", se.describe("Foo", r"C:\Program Files\Foo\foo.exe")[0] == "An installed program")
check("a Windows file", se.describe("Foo", r"C:\Windows\System32\foo.exe")[0] == "Part of Windows")
check("every KNOWN row is well formed", all(len(r) == 4 and r[3] in ("keep", "off", "maybe") and r[0] and r[1] and r[2] for r in se.KNOWN))
check("every advice has a text", all(r[3] in se.ADVICE_TEXT for r in se.KNOWN) and "unknown" in se.ADVICE_TEXT)
check("summary text", se.summary(items) == "9 start with Windows." and se.summary([]) .startswith("Nothing") and se.summary(items[:1]) == "1 starts with Windows.")

# ---- turning off / on
ch = re_.Changer(b)
sp = by["Spotify"]
se.apply(ch, sp, False)
got = b.get(HC, se.APPROVED + r"\Run", "Spotify")
check("off writes StartupApproved\\Run (03 ...)", got and got[0] == "REG_BINARY" and len(got[1]) == 12 and got[1][0] == 3, got)
check("the Run value itself is untouched", b.get(HC, se.RUN_PATH, "Spotify") is not None)
items = se.entries(b, folders, lister)
check("it is listed as off, and listed last", se.find(items, sp["id"])["enabled"] is False and items[-1]["name"] == "Spotify" and "1 turned off" in se.summary(items), se.summary(items))
se.apply(ch, sp, True)
got = b.get(HC, se.APPROVED + r"\Run", "Spotify")
check("on writes 02 ...", got and got[1][0] == 2 and len(got[1]) == 12)
check("... and it is on again", se.find(se.entries(b, folders, lister), sp["id"])["enabled"])
check("is_enabled reads Windows' own values", se.is_enabled(bytes([2]) + bytes(11)) and se.is_enabled(bytes([6]) + bytes(11)) and not se.is_enabled(bytes([3]) + bytes(11)) and se.is_enabled(None) and se.is_enabled(b""))
# machine items and folders
for name in ("SecurityHealth", "Everything", "Adobe Acrobat Synchronizer", "OBS Studio"):
    se.apply(ch, by[name], False)
paths = {"SecurityHealth": (HL, "Run"), "Everything": (HL, "StartupFolder"), "Adobe Acrobat Synchronizer": (HL, "Run32"), "OBS Studio": (HC, "StartupFolder")}
for name, (hive, sub) in paths.items():
    v = b.get(hive, se.APPROVED + "\\" + sub, by[name]["value"])
    check("off goes to %s\\%s" % (hive[-7:], sub) + " for " + name, v and v[1][0] == 3, v)
items = se.entries(b, folders, lister)
check("all four show as off", sum(1 for e in items if not e["enabled"]) == 4)
check("needs_admin only for everyone's items", se.needs_admin(by["SecurityHealth"]) and not se.needs_admin(by["Spotify"]) and se.needs_admin(by["Everything"]) and not se.needs_admin(by["OBS Studio"]))
# undo through the journal
n = len(ch.journal)
check("every change is in the undo journal", n >= 6, n)
b2 = re_.MemoryBackend(); b2.root = b.root
b.denied.append((HL, se.APPROVED))
try:
    se.apply(ch, by["SecurityHealth"], True); ok = False
except re_.RegDenied:
    ok = True
check("a refused change raises RegDenied (the screen then asks for permission)", ok)
check("explorer_args is Windows only", se.explorer_args(by["Spotify"]) is None or sys.platform == "win32")
check("default_folders from the environment", se.default_folders({"APPDATA": "A", "PROGRAMDATA": "P"}) == [("user_folder", os.path.join("A", "Microsoft", "Windows", "Start Menu", "Programs", "Startup")), ("common_folder", os.path.join("P", "Microsoft", "Windows", "Start Menu", "Programs", "Startup"))] and se.default_folders({}) == [])
check("missing folder lists nothing", se.list_folder("/definitely/not/here") == [])
print("FAILS:", FAILS)
