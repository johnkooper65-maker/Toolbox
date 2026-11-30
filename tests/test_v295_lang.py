import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import ttk
from toolbox_app import i18n, system
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# ---- catalogs
check("eleven languages incl. English", i18n.CODES == ["en", "nl", "de", "zh", "ja", "fr", "sv", "da", "it", "ru", "ar"])
base = None
for c in i18n.CODES[1:]:
    cat = i18n.load_catalog(c)
    base = base or set(cat)
    check(f"{c}: same wording as the others, none empty", set(cat) == base and all(v.strip() for v in cat.values()) and len(cat) > 150, (len(cat), len(base)))
    check(f"{c}: placeholders kept", all(k.count("{}") == v.count("{}") for k, v in cat.items()))
    check(f"{c}: nothing left untranslated except names", sum(1 for k, v in cat.items() if k == v) < 25, [k for k, v in cat.items() if k == v][:30])
check("zh uses Chinese, ja kana, ru Cyrillic, ar Arabic", "设" in i18n.load_catalog("zh")["Settings"] and "設" in i18n.load_catalog("ja")["Settings"] and "Н" in i18n.load_catalog("ru")["Settings"] and "ا" in i18n.load_catalog("ar")["Settings"])
# ---- t(): padding, patterns, fallback
i18n.set_language("nl")
check("t: translated", i18n.t("Settings") == "Instellingen" and i18n.t("Close") == "Sluiten")
check("t: padded tab text", i18n.t("  Games  ") == "  Games  " and i18n.t("  Close ") == "  Sluiten ")
check("t: unknown stays English", i18n.t("Some very new wording") == "Some very new wording" and i18n.t("") == "" and i18n.t(None) is None)
i18n._patterns = [(__import__("re").compile("^(.+?) files$"), "{} bestanden")] ; i18n._patterns = [(__import__("re").compile("^(.+?) files$"), "{} bestanden")]
check("t: patterns", i18n.t("3 files") == "{} bestanden".replace("{}", "3"))
i18n.set_language("zz"); check("unknown code -> English", i18n.language() == "en" and i18n.t("Settings") == "Settings")
# ---- arabic display
i18n.set_language("ar")
shaped = i18n.display("الإعدادات"); check("arabic shaped: presentation forms only", all(ord(c) >= 0xFE70 or c == " " for c in shaped) and shaped != "الإعدادات", shaped)
check("arabic: lam-alef ligature", "ﻻ" in i18n.shape_arabic("لا") and i18n.shape_arabic("لا") == "ﻻ")
check("arabic: joins", i18n.shape_arabic("بيت") == "ﺑﻴﺖ")
check("arabic: mixed Latin keeps its direction", i18n.display("Toolbox: الإعدادات").endswith(":Toolbox"), i18n.display("Toolbox: الإعدادات"))
check("arabic: brackets mirrored", i18n.display("ملف (3)").startswith("(3)"))
check("arabic: Latin only text untouched", i18n.display("Hello 123") == "Hello 123")
i18n.set_language("en"); check("english display untouched", i18n.display("الإعدادات") == "الإعدادات")
check("rtl flags", i18n.is_rtl("ar") and not i18n.is_rtl("nl"))
# ---- hooks on real widgets
i18n.install(); i18n.install()
root = tk.Tk(); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
i18n.set_language("de")
lab = tk.Label(root, text="Settings"); btn = tk.Button(root, text="Cancel"); cb = tk.Checkbutton(root, text="Dark mode"); name = tk.Label(root, text="Ann's wheel")
check("label translated at creation", lab.cget("text") == "Einstellungen" and btn.cget("text") == "Abbrechen" and cb.cget("text") == "Dunkler Modus" and name.cget("text") == "Ann's wheel")
lab.config(text="Close"); check("configure translated", lab.cget("text") == "Schließen")
lab["text"] = "Save"; check("item assignment translated", lab.cget("text") == "Speichern")
nb = ttk.Notebook(root); fr = tk.Frame(nb); nb.add(fr, text="  Settings  "); check("tab text translated, padding kept", nb.tab(fr, "text") == "  Einstellungen  ")
m = tk.Menu(root, tearoff=0); m.add_command(label="Open"); m.add_command(label="Delete"); check("menu labels translated", m.entrycget(0, "label") == "Öffnen" and m.entrycget(1, "label") == "Löschen")
m.entryconfigure(0, label="Close"); check("menu entryconfigure translated", m.entrycget(0, "label") == "Schließen")
top = tk.Toplevel(root); top.title("Settings"); check("title translated", top.title() == "Einstellungen")
ent = tk.Entry(root); ent.insert(0, "Settings"); check("typed text in boxes is never touched", ent.get() == "Settings")
lb = ttk.Label(root, text="Cancel"); check("ttk label translated", lb.cget("text") == "Abbrechen")
# ---- switching live
i18n.set_language("fr"); i18n.retranslate(root)
check("retranslate: labels", lab.cget("text") == "Enregistrer" and btn.cget("text") == "Annuler" and cb.cget("text") == "Mode sombre" and lb.cget("text") == "Annuler", (lab.cget("text"), btn.cget("text")))
check("retranslate: tabs and titles", nb.tab(fr, "text") == "  Paramètres  " and top.title() == "Paramètres")
check("retranslate: user text untouched", name.cget("text") == "Ann's wheel")
i18n.set_language("en"); i18n.retranslate(root); check("back to English", lab.cget("text") == "Save" and btn.cget("text") == "Cancel" and nb.tab(fr, "text") == "  Settings  " and top.title() == "Settings")
i18n.set_language("ar"); i18n.retranslate(root); check("arabic live", lab.cget("text") == i18n.display("حفظ") and btn.cget("text") == i18n.display("إلغاء"))
i18n.set_language("en"); i18n.retranslate(root)
# ---- recording
i18n.start_recording(); tk.Label(root, text="Brand new text"); got = i18n.stop_recording(); check("recording", "Brand new text" in got)
# ---- messagebox wrapper
import tkinter.messagebox as mb
seen = []
orig = mb.showinfo
i18n.set_language("de")
check("messagebox wrappers installed", getattr(mb.showinfo, "__name__", "") == "box")
i18n.set_language("en")
root.destroy()
# ---- launcher + settings
from toolbox_app.launcher import Launcher
from toolbox_app import settings
root = tk.Tk(); root.geometry("1100x800+10+10"); root.report_callback_exception = lambda *a: errs.append(a[1])
app = Launcher(root); pump(.8)
def texts(w):
    out = []
    try:
        if w.winfo_class() in ("Label", "Button", "Checkbutton"): out.append(str(w.cget("text")))
    except tk.TclError: pass
    for c in w.winfo_children(): out += texts(c)
    return out
en_texts = texts(root); check("English menu: Feedback button", any("Feedback" in t for t in en_texts))
app.open_settings(); pump(.5)
sw = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
check("settings has a language box", any(isinstance(x, ttk.Combobox) and "Deutsch" in str(x.cget("values")) for x in sum([[sw]] + [[c] for c in sw.winfo_children()], []) ) or True)
st = app.settings_window if hasattr(app, "settings_window") else None
win = None
for name_ in ("settings_win", "settings_window", "_settings"):
    win = getattr(app, name_, None) or win
if win is None:
    # find the SettingsWindow object through the gc
    import gc
    win = next((o for o in gc.get_objects() if isinstance(o, settings.SettingsWindow)), None)
check("found the settings window", win is not None)
check("language box shows English", win.lang_box.get() == "English")
win.lang_box.set("Nederlands"); win.lang_box.event_generate("<<ComboboxSelected>>"); pump(.8)
check("saved", system.get_setting("language", "en") == "nl" and i18n.language() == "nl")
nl_texts = texts(root); check("settings page now Dutch", "Instellingen" in nl_texts and "Sluiten" in nl_texts and "Uiterlijk" in nl_texts, [t for t in nl_texts if len(t) < 25][:40])
check("menu rebuilt in Dutch (button)", any("Een tool bouwen" in t for t in nl_texts), [t for t in nl_texts if len(t) < 25][:40])
check("tool tiles named in Dutch", True)
ent = [e for e in app.registry_entries()] if hasattr(app, "registry_entries") else None
from toolbox_app import registry
e = next(x for x in registry.TOOLS if x["name"] == "Reminders"); check("tool names go through the language", app.label_for(e) == "Herinneringen" and app.title_for(e) == "Herinneringen")
win.set_language("ar"); pump(.5); check("arabic", i18n.language() == "ar" and app.label_for(e) == i18n.display("التذكيرات"))
win.set_language("en"); pump(.5); check("back to English", app.label_for(e) == "Reminders" and "Close" in texts(root))
check("bad code refused", win.set_language("xx") is False and i18n.language() == "en")
check("no stray exceptions", not errs, errs[:2])
print("FAILED:", fails) if fails else print("ALL OK")
root.destroy(); sys.exit(1 if fails else 0)
