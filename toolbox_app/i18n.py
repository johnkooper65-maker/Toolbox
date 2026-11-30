"""Languages. Toolbox's own wording is English; this module shows it in the language chosen in Settings.

How it works: every text a window puts on a label, button, tick box, tab, menu entry, window title or message box goes
through t(). When the chosen language has a translation for exactly that wording (see toolbox_app/locales/) the
translation is shown, otherwise the English text stays. So a language can be completed bit by bit: add the wording and
its translation to that language's file and it is picked up everywhere it appears.

Arabic is written right to left. Tk can't join Arabic letters or turn the line around by itself, so the text is shaped
and put in display order here (see display()). The windows' layout is not mirrored."""
import os
import re
import sys
import tkinter as tk
from tkinter import messagebox, ttk

# code, the language written in itself, and whether it reads right to left
LANGUAGES = (("en", "English", False), ("nl", "Nederlands", False), ("de", "Deutsch", False),
             ("zh", "中文 (简体)", False), ("ja", "日本語", False),
             ("fr", "Français", False), ("sv", "Svenska", False), ("da", "Dansk", False),
             ("it", "Italiano", False), ("ru", "Русский", False),
             ("ar", "العربية", True))
CODES = [c for c, _n, _r in LANGUAGES]
# Windows' primary language ids (the low ten bits of a language id) of the languages above
_WIN_PRIMARY = {0x09: "en", 0x13: "nl", 0x07: "de", 0x04: "zh", 0x11: "ja", 0x0c: "fr", 0x1d: "sv", 0x06: "da",
                0x10: "it", 0x19: "ru", 0x01: "ar"}


def language_from_locale(name):
    """The language code for a locale name like "nl_NL", "de-AT.UTF-8" or "zh-Hans-CN": one of CODES, else "en"."""
    head = re.split(r"[_\-.@]", (name or "").strip().lower(), 1)[0]
    return head if head in CODES else "en"


def system_language():
    """The language of the computer (Windows' display language), when Toolbox has it; English otherwise."""
    try:
        if sys.platform.startswith("win"):
            import ctypes
            return _WIN_PRIMARY.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff, "en")
        import locale
        for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
            if os.environ.get(var):
                return language_from_locale(os.environ[var].split(":")[0])
        return language_from_locale((locale.getlocale()[0] or ""))
    except Exception:                                            # noqa: BLE001 - never let this stop a start-up
        return "en"

_lang = "en"
_table = {}                                                      # English wording -> translation (current language)
_patterns = []                                                   # [(compiled regex, translation template)] for "{}" wording
_installed = False
_recorded = None                                                 # a set while strings are being collected (tests, tooling)
_orig = {}


def language():
    return _lang


def is_rtl(code=None):
    code = code or _lang
    return any(c == code and r for c, _n, r in LANGUAGES)


def name_of(code):
    return next((n for c, n, _r in LANGUAGES if c == code), code)


def code_for(name):
    return next((c for c, n, _r in LANGUAGES if n == name), "en")


def load_catalog(code):
    """The {English: translation} table of a language ({} for English or an unknown code)."""
    if code == "en" or code not in CODES:
        return {}
    from toolbox_app import locales
    return dict(locales.catalog(code))


def set_language(code):
    """Switch the language (only the table changes: call retranslate(root) to refresh windows that are already open)."""
    global _lang, _table, _patterns
    code = code if code in CODES else "en"
    table = load_catalog(code)
    pats = []
    plain = {}
    for k, v in table.items():
        if "{}" in k:
            rx = "^" + re.escape(k).replace(re.escape("{}"), "(.+?)") + "$"
            pats.append((re.compile(rx, re.S), v))
        else:
            plain[k] = v
    _lang, _table, _patterns = code, plain, pats
    return code


def t(text):
    """The text in the chosen language (the same text when there is no translation)."""
    if _recorded is not None and isinstance(text, str) and text.strip():
        _recorded.add(text)
    if _lang == "en" or not isinstance(text, str) or not text:
        return text
    hit = _table.get(text)
    if hit is None:
        stripped = text.strip()
        if stripped and stripped != text:                        # "  Games  " -> keep its padding
            inner = _table.get(stripped)
            if inner is not None:
                hit = text[:len(text) - len(text.lstrip())] + inner + text[len(text.rstrip()):]
    if hit is None and _patterns:
        for rx, tpl in _patterns:
            m = rx.match(text)
            if m:
                parts = iter(m.groups())
                hit = re.sub(r"\{\}", lambda _m: next(parts, ""), tpl)
                break
    return text if hit is None else hit


def tr(text):
    """t() plus display(): what to put on screen for this wording in the chosen language."""
    return display(t(text))


# ---------------------------------------------------------------- right to left (Arabic)
_AR_FORMS = {  # letter: (isolated, final, initial, medial)  (initial/medial None = does not join forward)
    "ء": ("ﺀ", None, None, None), "آ": ("ﺁ", "ﺂ", None, None), "أ": ("ﺃ", "ﺄ", None, None),
    "ؤ": ("ﺅ", "ﺆ", None, None), "إ": ("ﺇ", "ﺈ", None, None),
    "ئ": ("ﺉ", "ﺊ", "ﺋ", "ﺌ"), "ا": ("ﺍ", "ﺎ", None, None),
    "ب": ("ﺏ", "ﺐ", "ﺑ", "ﺒ"), "ة": ("ﺓ", "ﺔ", None, None),
    "ت": ("ﺕ", "ﺖ", "ﺗ", "ﺘ"), "ث": ("ﺙ", "ﺚ", "ﺛ", "ﺜ"),
    "ج": ("ﺝ", "ﺞ", "ﺟ", "ﺠ"), "ح": ("ﺡ", "ﺢ", "ﺣ", "ﺤ"),
    "خ": ("ﺥ", "ﺦ", "ﺧ", "ﺨ"), "د": ("ﺩ", "ﺪ", None, None),
    "ذ": ("ﺫ", "ﺬ", None, None), "ر": ("ﺭ", "ﺮ", None, None),
    "ز": ("ﺯ", "ﺰ", None, None), "س": ("ﺱ", "ﺲ", "ﺳ", "ﺴ"),
    "ش": ("ﺵ", "ﺶ", "ﺷ", "ﺸ"), "ص": ("ﺹ", "ﺺ", "ﺻ", "ﺼ"),
    "ض": ("ﺽ", "ﺾ", "ﺿ", "ﻀ"), "ط": ("ﻁ", "ﻂ", "ﻃ", "ﻄ"),
    "ظ": ("ﻅ", "ﻆ", "ﻇ", "ﻈ"), "ع": ("ﻉ", "ﻊ", "ﻋ", "ﻌ"),
    "غ": ("ﻍ", "ﻎ", "ﻏ", "ﻐ"), "ف": ("ﻑ", "ﻒ", "ﻓ", "ﻔ"),
    "ق": ("ﻕ", "ﻖ", "ﻗ", "ﻘ"), "ك": ("ﻙ", "ﻚ", "ﻛ", "ﻜ"),
    "ل": ("ﻝ", "ﻞ", "ﻟ", "ﻠ"), "م": ("ﻡ", "ﻢ", "ﻣ", "ﻤ"),
    "ن": ("ﻥ", "ﻦ", "ﻧ", "ﻨ"), "ه": ("ﻩ", "ﻪ", "ﻫ", "ﻬ"),
    "و": ("ﻭ", "ﻮ", None, None), "ى": ("ﻯ", "ﻰ", None, None),
    "ي": ("ﻱ", "ﻲ", "ﻳ", "ﻴ"), "ـ": ("ـ", "ـ", "ـ", "ـ"),
}
_LAM_ALEF = {"آ": ("ﻵ", "ﻶ"), "أ": ("ﻷ", "ﻸ"), "إ": ("ﻹ", "ﻺ"),
             "ا": ("ﻻ", "ﻼ")}                      # (isolated, final) of lam + that alef
_MARKS = set(chr(c) for c in range(0x064b, 0x0653)) | {"ٰ"}


def _joins_next(ch):
    f = _AR_FORMS.get(ch)
    return bool(f and f[2])                                       # has an initial form: it connects to the letter after it


def shape_arabic(text):
    """Arabic letters turned into their joined (isolated / initial / medial / final) forms, in logical order."""
    chars = [c for c in text]
    out = []
    i = 0
    n = len(chars)

    def prev_joins(idx):                                          # does the letter before connect into this one?
        j = idx - 1
        while j >= 0 and chars[j] in _MARKS:
            j -= 1
        return j >= 0 and _joins_next(chars[j])

    while i < n:
        ch = chars[i]
        if ch not in _AR_FORMS:
            out.append(ch)
            i += 1
            continue
        if ch == "ل":                                        # lam + alef is one joined shape
            j = i + 1
            while j < n and chars[j] in _MARKS:
                j += 1
            if j < n and chars[j] in _LAM_ALEF:
                iso, fin = _LAM_ALEF[chars[j]]
                out.append(fin if prev_joins(i) else iso)
                i = j + 1
                continue
        forms = _AR_FORMS[ch]
        j = i + 1
        while j < n and chars[j] in _MARKS:
            j += 1
        next_joins = j < n and chars[j] in _AR_FORMS and ch in _AR_FORMS and bool(forms[2])
        before = prev_joins(i)
        if before and next_joins:
            out.append(forms[3] or forms[1] or forms[0])
        elif before:
            out.append(forms[1] or forms[0])
        elif next_joins:
            out.append(forms[2] or forms[0])
        else:
            out.append(forms[0])
        i += 1
    return "".join(out)


def _is_rtl_char(ch):
    o = ord(ch)
    return 0x0590 <= o <= 0x08ff or 0xfb1d <= o <= 0xfdff or 0xfe70 <= o <= 0xfeff


def visual_order(text):
    """A right-to-left line in the order it is drawn from left to right (a small version of the Unicode bidi rules):
    Arabic runs read right to left, Latin words and numbers keep reading left to right, and spaces and punctuation
    between them follow the right-to-left flow."""
    kinds = []
    for ch in text:
        if _is_rtl_char(ch):
            kinds.append("R")
        elif ch.isdigit():
            kinds.append("D")
        elif ch.isalpha():
            kinds.append("L")
        else:
            kinds.append("N")
    levels = []
    n = len(text)
    for idx, k in enumerate(kinds):
        if k == "R":
            levels.append(1)
        elif k in ("L", "D"):
            levels.append(2)
        else:
            a = idx - 1
            while a >= 0 and kinds[a] == "N":
                a -= 1
            b = idx + 1
            while b < n and kinds[b] == "N":
                b += 1
            left = kinds[a] if a >= 0 else None
            right = kinds[b] if b < n else None
            levels.append(2 if (left == right == "L") else 1)
    order = list(range(n))
    for lvl in (2, 1):
        i = 0
        while i < n:
            if levels[order[i]] >= lvl:
                j = i
                while j < n and levels[order[j]] >= lvl:
                    j += 1
                order[i:j] = order[i:j][::-1]
                i = j
            else:
                i += 1
    mirror = {"(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{", "<": ">", ">": "<", "\u00ab": "\u00bb", "\u00bb": "\u00ab"}
    return "".join(mirror.get(text[k], text[k]) if levels[k] == 1 else text[k] for k in order)


def display(text):
    """What to hand to Tk so `text` reads correctly in the chosen language (Arabic is shaped and reordered)."""
    if _lang != "ar" or not isinstance(text, str) or not text:
        return text
    if not any("؀" <= c <= "ۿ" for c in text):
        return text
    lines = [visual_order(shape_arabic(line)) for line in text.split("\n")]
    return "\n".join(lines)


# ---------------------------------------------------------------- hooking Tk
def _fix_kw(cnf, kw, keys=("text",)):
    """(cnf, kw) with the wording translated (copies), and the English wording found there."""
    found = {}
    keep = _lang == "en" and _recorded is None                   # English: nothing to change, only note the wording
    if isinstance(cnf, dict) and any(isinstance(cnf.get(k), str) for k in keys):
        if not keep:
            cnf = dict(cnf)
        for k in keys:
            if isinstance(cnf.get(k), str):
                found[k] = cnf[k]
                if not keep:
                    cnf[k] = tr(cnf[k])
    if kw and any(isinstance(kw.get(k), str) for k in keys):
        if not keep:
            kw = dict(kw)
        for k in keys:
            if isinstance(kw.get(k), str):
                found[k] = kw[k]
                if not keep:
                    kw[k] = tr(kw[k])
    return cnf, kw, found


def _remember(widget, key, src):
    if widget is None:
        return
    try:
        d = widget.__dict__.setdefault("_i18n_src", {})
        d[key] = src
    except Exception:                                            # noqa: BLE001
        pass


def install():
    """Hook Tk once, so wording goes through t() wherever a window sets it. Cheap while the language is English."""
    global _installed
    if _installed:
        return
    _installed = True
    W, M = tk.Widget, tk.Misc
    _orig["widget_init"] = W.__init__
    _orig["configure"] = M._configure
    _orig["menu_add"] = tk.Menu.add
    _orig["menu_entryconfigure"] = tk.Menu.entryconfigure
    _orig["wm_title"] = tk.Wm.wm_title
    _orig["nb_add"] = ttk.Notebook.add
    _orig["nb_tab"] = ttk.Notebook.tab

    def widget_init2(self, master, widgetName, cnf={}, kw={}, extra=()):            # noqa: B006
        cnf, kw, found = _fix_kw(cnf, kw)
        _orig["widget_init"](self, master, widgetName, cnf, kw, extra)
        if "text" in found:
            _remember(self, "text", found["text"])

    def configure(self, cmd, cnf, kw):
        cnf, kw, found = _fix_kw(cnf, kw)
        res = _orig["configure"](self, cmd, cnf, kw)
        if "text" in found and res is None:
            _remember(self, "text", found["text"])
        return res

    def menu_add(self, itemType, cnf={}, **kw):                                      # noqa: B006
        cnf, kw, _f = _fix_kw(cnf, kw, ("label",))
        return _orig["menu_add"](self, itemType, cnf, **kw)

    def menu_entryconfigure(self, index, cnf=None, **kw):
        if (_lang != "en" or _recorded is not None) and (kw or isinstance(cnf, dict)):
            cnf2, kw, _f = _fix_kw(cnf if isinstance(cnf, dict) else {}, kw, ("label",))
            cnf = cnf2 if isinstance(cnf, dict) else cnf
        return _orig["menu_entryconfigure"](self, index, cnf, **kw)

    def wm_title(self, string=None):
        if isinstance(string, str):
            _remember(self, "title", string)
            string = tr(string)
        return _orig["wm_title"](self, string)

    def nb_add(self, child, **kw):
        if isinstance(kw.get("text"), str):
            _remember(child, "tab", kw["text"])
            kw = dict(kw, text=tr(kw["text"]))
        return _orig["nb_add"](self, child, **kw)

    W.__init__ = widget_init2
    M._configure = configure
    tk.Menu.add = menu_add
    tk.Menu.entryconfigure = menu_entryconfigure
    tk.Menu.entryconfig = menu_entryconfigure
    tk.Wm.wm_title = wm_title
    tk.Wm.title = wm_title
    ttk.Notebook.add = nb_add
    for name in ("showinfo", "showwarning", "showerror", "askquestion", "askokcancel", "askyesno", "askyesnocancel",
                 "askretrycancel"):
        _wrap_box(name)


def _wrap_box(name):
    orig = getattr(messagebox, name)

    def box(title=None, message=None, **options):
        if _lang != "en" or _recorded is not None:
            title = tr(title) if isinstance(title, str) else title
            message = tr(message) if isinstance(message, str) else message
        return orig(title, message, **options)

    setattr(messagebox, name, box)


def retranslate(root):
    """Show everything already on screen in the chosen language (the wording each widget was given is remembered)."""
    def walk(w):
        try:
            src = w.__dict__.get("_i18n_src")
        except Exception:                                        # noqa: BLE001
            src = None
        if src:
            try:
                if "text" in src:
                    _orig["configure"](w, "configure", None, {"text": tr(src["text"])})
                if "title" in src:
                    _orig["wm_title"](w, tr(src["title"]))
                if "tab" in src and isinstance(w.master, ttk.Notebook):
                    _orig["nb_tab"](w.master, w, text=tr(src["tab"]))
            except tk.TclError:
                pass
        try:
            kids = w.winfo_children()
        except tk.TclError:
            kids = []
        for k in kids:
            walk(k)
    try:
        walk(root)
    except tk.TclError:
        pass


def start_recording():
    """Collect every wording that goes through t() (for tests and for finding what still needs translating)."""
    global _recorded
    _recorded = set()
    return _recorded


def stop_recording():
    global _recorded
    got, _recorded = _recorded or set(), None
    return got
