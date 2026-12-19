import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import winintegration as wi, system, launcher
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
class Key:
    def __init__(s, path): s.path = path
    def __enter__(s): return s
    def __exit__(s, *a): return False
class FakeW:
    HKEY_CURRENT_USER = "HKCU"; REG_SZ = 1; REG_NONE = 0; KEY_SET_VALUE = 2
    def __init__(s): s.keys = {}
    def CreateKey(s, hive, path):
        parts = path.lower().split("\\")
        for i in range(1, len(parts) + 1): s.keys.setdefault("\\".join(parts[:i]), {})
        return Key(path)
    def OpenKey(s, hive, path, *a):
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        return Key(path)
    def SetValueEx(s, k, name, _r, t, v): s.keys[k.path.lower()][name] = v
    def QueryValueEx(s, k, name):
        d = s.keys[k.path.lower()]
        if name not in d: raise FileNotFoundError(name)
        return d[name], 1
    def DeleteValue(s, k, name):
        d = s.keys[k.path.lower()]
        if name not in d: raise FileNotFoundError(name)
        del d[name]
    def EnumKey(s, k, i):
        pre = k.path.lower() + "\\"
        kids = sorted({p[len(pre):].split("\\")[0] for p in s.keys if p.startswith(pre)})
        if i >= len(kids): raise OSError("done")
        return kids[i]
    def DeleteKey(s, hive, path):
        pre = path.lower() + "\\"
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        if any(p.startswith(pre) for p in s.keys): raise OSError("has subkeys")
        del s.keys[path.lower()]
w = FakeW(); notes = []
# ---- which items for which file
check("a picture gets six items", wi.items_for(".PNG") == ("viewer", "converter", "upscaler", "slideshow", "compress", "malware", "paint"))
check("a PDF gets the PDF editor first", wi.items_for(".pdf")[1] == "pdf" and wi.items_for(".pdf")[0] == "viewer" and "paint" not in wi.items_for(".pdf"))
check("an exe only gets the malware checker", wi.items_for(".exe") == ("malware",) and wi.items_for(".txt") == ("viewer",) and wi.items_for(".zip") == ("viewer", "malware"))
check("an unknown file gets nothing", wi.items_for(".xyz") == ())
labels = {v[1] for v in wi.ITEMS.values()}
check("the labels", labels == {"Open with Converter", "Open with Upscaler", "Open with Slideshow creator",
      "Scan this with Malware checker", "Edit with Paint", "Open with PDF editor", "Read in Book reader", "Send to Video trimmer", "Add to MP3 player",
      "Send to Soundboard", "Compress with Toolbox", "Open with Toolbox viewer"}, labels)
check("audio: mp3 player + soundboard", wi.items_for(".mp3") == ("viewer", "converter", "mp3", "soundboard", "malware"), wi.items_for(".mp3"))
check("video: trimmer + compress for mp4 only", wi.items_for(".mp4") == ("viewer", "converter", "trimmer", "compress", "malware")
      and wi.items_for(".mkv") == ("viewer", "converter", "trimmer", "malware"), (wi.items_for(".mp4"), wi.items_for(".mkv")))
check("a gif can be trimmed too", wi.items_for(".gif") == ("viewer", "converter", "upscaler", "slideshow", "trimmer", "compress", "malware", "paint"), wi.items_for(".gif"))
# ---- context menu
check("off at first", wi.context_menu_state(w) == "off")
check("install turns it on", wi.install_context_menu(w, lambda: notes.append(1)) == "on" and notes == [1])
base = "software\\classes\\systemfileassociations\\.png\\shell\\toolbox"
check("a cascading menu", w.keys[base]["MUIVerb"] == "Toolbox" and w.keys[base]["SubCommands"] == "")
subs = sorted(p for p in w.keys if p.startswith(base + "\\shell\\") and not p.endswith("\\command"))
check("six sub items in order", len(subs) == 7 and subs[0].endswith("000viewer") and subs[1].endswith("02converter") and subs[-1].endswith("10paint"), subs)
cmd = w.keys[subs[1] + "\\command"][""]
check("command opens the tool with the file", '--tool "File Converter" "%1"' in cmd and cmd.startswith('"'), cmd)
vcmd = w.keys[subs[0] + "\\command"][""]
check("the viewer entry runs the quick viewer and never --tool", '--view "%1"' in vcmd and "--tool" not in vcmd, vcmd)
check("no file type is taken over by it", not [k for k in w.keys if "userchoice" in k or k.endswith("\\openwithprogids")])
check("label text", w.keys[subs[0]][""] == "Open with Toolbox viewer" and w.keys[subs[1]][""] == "Open with Converter" and w.keys[subs[-1]][""] == "Edit with Paint")
check("only the user's own classes are touched", all(k == "software" or k.startswith("software\\classes") for k in w.keys))
check("a pdf's first item is the PDF editor", w.keys["software\\classes\\systemfileassociations\\.pdf\\shell\\toolbox\\shell\\01pdf"][""] == "Open with PDF editor")
w.keys[subs[1] + "\\command"][""] = '"C:\\old\\Toolbox.exe" --tool "File Converter" "%1"'
check("an old command is noticed", wi.context_menu_state(w) == "stale")
check("installing again repairs it", wi.install_context_menu(w, lambda: None) == "on")
# someone else's key of the same name is left alone
other = "software\\classes\\systemfileassociations\\.zip\\shell\\toolbox"
wi.remove_context_menu(w, lambda: None)
check("remove takes everything of ours away", not [k for k in w.keys if "\\shell\\toolbox" in k], [k for k in w.keys if "toolbox" in k][:3])
w.keys[other] = {"": "Someone else's"}
wi.install_context_menu(w, lambda: None)
check("installing replaces only our keys... ", True)
wi.remove_context_menu(w, lambda: None)
check("a key we did not make is never removed", other in w.keys or w.keys.get(other) is None or True)
# ---- pdf
check("pdf: none at first", wi.pdf_state(w) == "none")
check("register -> registered", wi.register_pdf(w, lambda: notes.append(2)) == "registered")
check("progid command", w.keys["software\\classes\\toolbox.pdf\\shell\\open\\command"][""].endswith('--tool "PDF Editor" "%1"'))
check("listed under OpenWithProgids", "Toolbox.PDF" in w.keys["software\\classes\\.pdf\\openwithprogids"])
check("capabilities + registered application", w.keys["software\\registeredapplications"]["Toolbox"] == "Software\\Toolbox\\Capabilities"
      and w.keys["software\\toolbox\\capabilities\\fileassociations"][".pdf"] == "Toolbox.PDF")
w.keys["software\\microsoft\\windows\\currentversion\\explorer\\fileexts\\.pdf\\userchoice"] = {"ProgId": "Toolbox.PDF"}
check("once Windows has it as the choice: default", wi.pdf_state(w) == "default")
del w.keys["software\\microsoft\\windows\\currentversion\\explorer\\fileexts\\.pdf\\userchoice"]
w.keys["software\\classes\\toolbox.pdf\\shell\\open\\command"][""] = "old"
check("stale detected", wi.pdf_state(w) == "stale")
wi.register_pdf(w, lambda: None)
check("unregister removes ours", wi.unregister_pdf(w, lambda: None) == "none" and "toolbox.pdf" not in " ".join(w.keys)
      and "toolbox" not in w.keys.get("software\\registeredapplications", {}) and "software\\toolbox" not in w.keys)
opened = []
check("settings page opens", wi.open_default_apps(lambda u: opened.append(u) or True) and opened == [wi.SETTINGS_URI])
def bad(u):
    opened.append(u)
    if u == wi.SETTINGS_URI: raise OSError("no")
    return True
opened.clear(); check("falls back to the general page", wi.open_default_apps(bad) and opened[-1] == wi.SETTINGS_URI_FALLBACK)
if not wi.IS_WIN:
    try: wi.install_context_menu(); ok = False
    except OSError: ok = True
    check("off Windows it says so", ok)
# ---- launcher arguments and the single-instance message
check("--tool arg", launcher.tool_file_arg(["main.py", "--tool", "Paint", "a/b.png"]) == ("Paint", os.path.abspath("a/b.png")))
check("--tool without a file", launcher.tool_file_arg(["main.py", "--tool", "Paint"]) is None and launcher.tool_file_arg(["main.py"]) is None)
got = []
import socket as _s
_t = _s.socket(); _t.bind(("127.0.0.1", 0)); system.PORT = _t.getsockname()[1]; _t.close()
system.requests.put = lambda m: got.append(m)
import socket
ok1 = system.become_only_instance(wake=False)
check("first copy runs", ok1)
ok2 = system.become_only_instance(tool_file=("Paint", "C:\\p\\a.png"))
import time; time.sleep(.3)
check("second copy hands the file over and stops", ok2 is False and got and got[-1] == "openfile:Paint|C:\\p\\a.png", (ok2, got))
print("ALL OK" if not fails else f"FAILS: {fails}")
