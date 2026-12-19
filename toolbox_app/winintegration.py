"""Windows integration: the right-click "Toolbox" menu, Toolbox as the PDF app and Toolbox as the .tbxlock app.

Everything is written under the current user's own part of the registry (HKEY_CURRENT_USER\\Software\\Classes), so no
administrator permission is needed, and Toolbox only ever removes keys it made itself (they carry a marker value).
`winreg_mod` and `notify` can be replaced in tests."""
import sys
from pathlib import Path

from toolbox_app import filetypes, system

IS_WIN = sys.platform.startswith("win")
CLASSES = "Software\\Classes\\"
MARK = "ToolboxManaged"                                  # a value on every key Toolbox makes, so it can tell them apart
MENU_KEY = "Toolbox"                                     # the cascading menu's key name under each file type's "shell"
ASSOC_PATH = "SystemFileAssociations\\"

VIEW_TOOL = "@view"                                      # not a tool: Toolbox's own quick viewer (main.py --view <file>)
# the things on the menu: (sort key, label, tool id). "Tool#tab" opens that tool on that tab.
ITEMS = {
    "viewer": ("000", "Open with Toolbox viewer", VIEW_TOOL),
    "book": ("00", "Read in Book reader", "Book reader"),
    "pdf": ("01", "Open with PDF editor", "PDF Editor"),
    "converter": ("02", "Open with Converter", "File Converter"),
    "upscaler": ("03", "Open with Upscaler", "AI Upscaler"),
    "slideshow": ("04", "Open with Slideshow creator", "Slideshow Maker"),
    "trimmer": ("05", "Send to Video trimmer", "Video trimmer"),
    "mp3": ("06", "Add to MP3 player", "MP3 Player"),
    "soundboard": ("07", "Send to Soundboard", "Soundboard"),
    "compress": ("08", "Compress with Toolbox", "AI Upscaler#compress"),
    "malware": ("09", "Scan this with Malware checker", "Malware Checker"),
    "paint": ("10", "Edit with Paint", "Paint"),
}
# Windows hides a right-click entry when more files are selected than its "selection model" allows: 15 for the
# default (Document), 100 for Player. Entries that can take many files at once (Toolbox gathers them into one window)
# use Player; the ones that only make sense for one file (Paint, PDF editor, Book reader, Video trimmer) say so.
MANY_OK = "Player"
ONE_ONLY = "Single"
SINGLE_ITEMS = ("paint", "pdf", "book", "trimmer")
IMAGES = (".png", ".jpg", ".jpeg", ".jfif", ".bmp", ".gif", ".webp", ".tif", ".tiff")
AUDIO = (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma")
VIDEO = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".m4v", ".flv", ".mpg", ".mpeg", ".ts", ".3gp")
MEDIA = AUDIO + VIDEO
SCAN_ONLY = (".exe", ".msi", ".dll", ".bat", ".cmd", ".ps1", ".vbs", ".jar", ".zip", ".rar", ".7z", ".iso", ".apk",
             ".docm", ".xlsm", ".scr", ".js", ".jse", ".vbe", ".wsf", ".hta", ".lnk", ".reg", ".com", ".pif", ".cpl",
             ".msix", ".appx", ".cab", ".img", ".gz", ".tar", ".xls", ".xlsx", ".ppt", ".pptx",
             ".pptm", ".rtf")
# what each kind of file gets (the menu only shows what makes sense for the file, e.g. no Paint for an .exe)
GROUPS = {
    "image": (IMAGES, ("converter", "upscaler", "slideshow", "compress", "malware", "paint")),
    "pdf": ((".pdf",), ("pdf", "converter", "compress", "malware")),
    "book": ((".epub", ".mobi", ".fb2"), ("book", "pdf", "malware")),
    "word": ((".docx", ".doc"), ("pdf", "malware")),
    "audio": (AUDIO, ("converter", "mp3", "soundboard", "malware")),
    "video": (VIDEO, ("converter", "trimmer", "compress", "malware")),
    "scan": (SCAN_ONLY, ("malware",)),
}
# a few kinds of file get one more entry than their group (GIFs can be trimmed; only mp4 and gif are compressed as media)
EXTRA = {".gif": ("trimmer",)}
NO_COMPRESS = tuple(e for e in VIDEO if e not in (".mp4", ".m4v"))
LOCK_VERB = "ToolboxLock"                                # "Lock with password" on every file and folder (its own verb)
LOCK_LABEL = "Lock with password (Toolbox)"
LOCK_BASES = ("*", "Directory")                          # all files, and folders
COMPRESS_VERB = "ToolboxCompress"                         # "Archive with Toolbox > ZIP / 7z / TAR ..." on every file and folder
COMPRESS_LABEL = "Archive with Toolbox"
COMPRESS_FORMATS = (("zip", "ZIP (.zip)"), ("7z", "7z (.7z)"), ("tar", "TAR (.tar)"), ("targz", "TAR.GZ (.tar.gz)"),
                    ("tarbz2", "TAR.BZ2 (.tar.bz2)"), ("tarxz", "TAR.XZ (.tar.xz, smallest)"))   # = compress_engine.ARCHIVE_EXT
PDF_EXT = ".pdf"
PDF_PROGID = "Toolbox.PDF"
APP_NAME = "Toolbox"
APP_KEY = "Software\\Toolbox"
CAPS_KEY = APP_KEY + "\\Capabilities"
REGISTERED = "Software\\RegisteredApplications"
USER_CHOICE = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\.pdf\\UserChoice"
SETTINGS_URI = "ms-settings:defaultapps?registeredAppUser=" + APP_NAME
SETTINGS_URI_FALLBACK = "ms-settings:defaultapps"


def _winreg(winreg_mod):
    if winreg_mod is not None:
        return winreg_mod
    if not IS_WIN:
        raise OSError("This only works on Windows.")
    import winreg
    return winreg


def command_for(tool_id, target=None, args=None):
    """What Windows runs for one menu item: Toolbox, told which tool to open and which file."""
    if target is None:
        target, args = system.app_launch_parts()
    if tool_id == VIEW_TOOL:                              # the viewer opens in its own small window, over nothing else of Toolbox's
        return f'"{target}" ' + (args + " " if args else "") + '--view "%1"'
    return f'"{target}" ' + (args + " " if args else "") + f'--tool "{tool_id}" "%1"'


def lock_command(target=None, args=None):
    """What Windows runs for "Lock with password": Toolbox's small lock window for the clicked file or folder."""
    if target is None:
        target, args = system.app_launch_parts()
    return f'"{target}" ' + (args + " " if args else "") + '--lock "%1"'


def compress_command(fmt, target=None, args=None):
    """What Windows runs for "Archive with Toolbox > <type>": Toolbox's compressor on the clicked file or folder."""
    if target is None:
        target, args = system.app_launch_parts()
    return f'"{target}" ' + (args + " " if args else "") + f'--compress {fmt} "%1"'


def compress_keys(command_builder=None, icon=None):
    """[(key path, {value name: value})] for the "Archive with Toolbox" sub-menu on files and folders."""
    build = command_builder or compress_command
    icon = icon or (str(sys.executable) + ",0")
    keys = []
    for base in LOCK_BASES:
        path = CLASSES + base + "\\shell\\" + COMPRESS_VERB
        keys.append((path, {"": "", "MUIVerb": COMPRESS_LABEL, "SubCommands": "", "Icon": icon,
                            "MultiSelectModel": MANY_OK, MARK: "1"}))
        for i, (fmt, label) in enumerate(COMPRESS_FORMATS, 1):
            verb = path + "\\shell\\" + f"{i:02d}{fmt}"
            keys.append((verb, {"": label, "MUIVerb": label, "MultiSelectModel": MANY_OK, MARK: "1"}))
            keys.append((verb + "\\command", {"": build(fmt)}))
    return keys


def _compress_state(w):
    """(how many of the compress entries exist, how many of those are right)."""
    have = good = 0
    for base in LOCK_BASES:
        path = CLASSES + base + "\\shell\\" + COMPRESS_VERB
        if _read(w, path, MARK) != "1":
            continue
        have += 1
        want = [(p, v[""]) for p, v in compress_keys() if p.startswith(path + "\\shell\\") and p.endswith("\\command")]
        good += all(_read(w, p, "") == c for p, c in want)
    return have, good


def _delete_own_compress(w):
    for base in LOCK_BASES:
        path = CLASSES + base + "\\shell\\" + COMPRESS_VERB
        if _read(w, path, MARK) == "1":
            _delete_tree(w, path)


def lock_keys(command_builder=None, icon=None):
    """[(key path, {value name: value})] for "Lock with password" on files and folders."""
    command = (command_builder or lock_command)()
    icon = icon or (str(sys.executable) + ",0")
    keys = []
    for base in LOCK_BASES:
        path = CLASSES + base + "\\shell\\" + LOCK_VERB
        keys.append((path, {"": LOCK_LABEL, "MUIVerb": LOCK_LABEL, "Icon": icon, "MultiSelectModel": "Single", MARK: "1"}))
        keys.append((path + "\\command", {"": command}))
    return keys


def _lock_state(w):
    """(how many of the lock entries exist, how many of those are right)."""
    have = good = 0
    for base in LOCK_BASES:
        path = CLASSES + base + "\\shell\\" + LOCK_VERB
        if _read(w, path, MARK) != "1":
            continue
        have += 1
        good += _read(w, path + "\\command", "") == lock_command()
    return have, good


def viewer_extensions():
    """Every kind of file the quick viewer opens in a window of its own (pictures, GIFs, video, sound, text, archives,
    documents, 3D models, databases, scripts ...): they all get "Open with Toolbox viewer"."""
    from toolbox_app import viewer as v
    return frozenset().union(v.IMAGE_EXTS, v.GIF_EXTS, v.VIDEO_EXTS, v.AUDIO_EXTS, v.TEXT_EXTS, v.ARCHIVE_EXTS,
                             v.DOCUMENT_EXTS, v.MODEL_EXTS, v.SQL_EXTS, v.DATABASE_EXTS, v.BOOK_EXTS)


def items_for(ext):
    """The item keys shown for this kind of file (in menu order), or ()."""
    ext = ext.lower()
    found = ()
    for exts, items in GROUPS.values():
        if ext in exts:
            found = [k for k in items if not (k == "compress" and ext in NO_COMPRESS)]
            for extra in EXTRA.get(ext, ()):
                at = next((i for i, k in enumerate(found) if ITEMS[k][0] > ITEMS[extra][0]), len(found))
                found.insert(at, extra)
            break
    found = list(found)
    if ext in viewer_extensions() and "viewer" not in found:
        found.insert(0, "viewer")
    return tuple(found)


def all_extensions():
    return sorted({e for exts, _items in GROUPS.values() for e in exts} | set(viewer_extensions()))


def menu_keys(ext, command_builder=None, icon=None):
    """[(key path, {value name: value})] that make up the Toolbox menu for one file type."""
    build = command_builder or command_for
    icon = icon or (str(sys.executable) + ",0")
    base = CLASSES + ASSOC_PATH + ext + "\\shell\\" + MENU_KEY
    keys = [(base, {"": "", "MUIVerb": "Toolbox", "SubCommands": "", "Icon": icon, "MultiSelectModel": MANY_OK, MARK: "1"})]
    for k in items_for(ext):
        sort, label, tool_id = ITEMS[k]
        # the same entry has the same key name for every kind of file, so a selection of different kinds can still agree on it
        verb = base + "\\shell\\" + sort + k
        model = ONE_ONLY if k in SINGLE_ITEMS else MANY_OK
        keys.append((verb, {"": label, "MUIVerb": label, "MultiSelectModel": model, MARK: "1"}))
        keys.append((verb + "\\command", {"": build(tool_id)}))
    return keys


def _read(w, path, name=""):
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, path) as k:
            return w.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _delete_tree(w, path):
    """Delete a key and everything under it (only used on keys Toolbox made)."""
    try:
        k = w.OpenKey(w.HKEY_CURRENT_USER, path)
    except OSError:
        return
    with k:
        subs = []
        i = 0
        while True:
            try:
                subs.append(w.EnumKey(k, i))
            except OSError:
                break
            i += 1
    for s in subs:
        _delete_tree(w, path + "\\" + s)
    try:
        w.DeleteKey(w.HKEY_CURRENT_USER, path)
    except OSError:
        pass


def _notify():
    system._notify_assoc()


# ---------------------------------------------------------------- right-click menu
def context_menu_state(winreg_mod=None):
    """'on' (every file type has the menu with the right commands), 'partial' / 'stale' or 'off'."""
    w = _winreg(winreg_mod)
    have = ok = 0
    for ext in all_extensions():
        base = CLASSES + ASSOC_PATH + ext + "\\shell\\" + MENU_KEY
        if _read(w, base, MARK) != "1":
            continue
        have += 1
        expected = menu_keys(ext)
        good = True
        for path, values in expected:
            for name, value in values.items():
                if name in ("Icon",):
                    continue
                if _read(w, path, name) != value:
                    good = False
        ok += good
    lock_have, lock_good = _lock_state(w)
    comp_have, comp_good = _compress_state(w)
    if have == 0 and lock_have == 0 and comp_have == 0:
        return "off"
    if ok == len(all_extensions()) and lock_good == len(LOCK_BASES) and comp_good == len(LOCK_BASES):
        return "on"
    return "stale" if have == len(all_extensions()) else "partial"


def install_context_menu(winreg_mod=None, notify=None):
    """Add the Toolbox menu to the right-click menu of pictures, PDFs, sound/video files and files worth scanning."""
    w = _winreg(winreg_mod)
    for ext in all_extensions():
        _delete_own_menu(w, ext)                                 # start clean so a changed layout leaves nothing behind
        for path, values in menu_keys(ext):
            with w.CreateKey(w.HKEY_CURRENT_USER, path) as k:
                for name, value in values.items():
                    w.SetValueEx(k, name, 0, w.REG_SZ, value)
    _delete_own_lock(w)
    for path, values in lock_keys():
        with w.CreateKey(w.HKEY_CURRENT_USER, path) as k:
            for name, value in values.items():
                w.SetValueEx(k, name, 0, w.REG_SZ, value)
    _delete_own_compress(w)
    for path, values in compress_keys():
        with w.CreateKey(w.HKEY_CURRENT_USER, path) as k:
            for name, value in values.items():
                w.SetValueEx(k, name, 0, w.REG_SZ, value)
    try:
        install_open_with(w, lambda: None)
    except Exception:                                            # noqa: BLE001 - the menu above is what matters
        pass
    (notify or _notify)()
    return context_menu_state(w)


# ---------------------------------------------------------------- "Open with > Toolbox" for every kind of file
# Toolbox's quick viewer shows what it can (picture, video, text, archive) and a hex view of anything else, so it is offered
# in the Open with list of all files. It is only an entry in that list: no file type is taken over.
def open_with_name():
    target, _args = system.app_launch_parts()
    return Path(str(target)).name or "Toolbox.exe"


def open_with_keys(command=None):
    name = open_with_name()
    app = CLASSES + "Applications\\" + name
    return [
        (app, {"FriendlyAppName": "Toolbox viewer", MARK: "1"}),
        (app + "\\shell\\open", {"FriendlyAppName": "Toolbox viewer", "MultiSelectModel": MANY_OK}),
        (app + "\\shell\\open\\command", {"": command or view_command()}),
        (CLASSES + "*\\OpenWithList\\" + name, {}),
    ]


def open_with_state(winreg_mod=None):
    w = _winreg(winreg_mod)
    app = CLASSES + "Applications\\" + open_with_name()
    if _read(w, app, MARK) != "1":
        return "none"
    return "on" if _read(w, app + "\\shell\\open\\command", "") == view_command() else "stale"


def install_open_with(winreg_mod=None, notify=None):
    w = _winreg(winreg_mod)
    for path, values in open_with_keys():
        with w.CreateKey(w.HKEY_CURRENT_USER, path) as k:
            for name, value in values.items():
                w.SetValueEx(k, name, 0, w.REG_SZ, value)
    (notify or _notify)()
    return open_with_state(w)


def remove_open_with(winreg_mod=None, notify=None):
    w = _winreg(winreg_mod)
    app = CLASSES + "Applications\\" + open_with_name()
    if _read(w, app, MARK) == "1":
        _delete_tree(w, app)
    try:
        _delete_tree(w, CLASSES + "*\\OpenWithList\\" + open_with_name())
    except OSError:
        pass
    (notify or _notify)()
    return open_with_state(w)


def _delete_own_lock(w):
    for base in LOCK_BASES:
        path = CLASSES + base + "\\shell\\" + LOCK_VERB
        if _read(w, path, MARK) == "1":
            _delete_tree(w, path)


def _delete_own_menu(w, ext):
    base = CLASSES + ASSOC_PATH + ext + "\\shell\\" + MENU_KEY
    if _read(w, base, MARK) == "1":
        _delete_tree(w, base)
        return True
    return False


def remove_context_menu(winreg_mod=None, notify=None):
    """Take the Toolbox menu away again. A key of the same name that Toolbox did not make is left alone."""
    w = _winreg(winreg_mod)
    for ext in all_extensions():
        _delete_own_menu(w, ext)
    _delete_own_lock(w)
    _delete_own_compress(w)
    try:
        remove_open_with(w, lambda: None)
    except Exception:                                            # noqa: BLE001
        pass
    (notify or _notify)()
    return context_menu_state(w)


def ensure_default(get_setting, set_setting, winreg_mod=None, notify=None):
    """The right-click menu is on by default: the first time Toolbox runs on Windows it adds the menu. After that it only
    brings an older copy of the menu up to date. Someone who switched it off in Settings is never given it again.
    -> 'installed' | 'refreshed' | 'skipped'"""
    if winreg_mod is None and not IS_WIN:
        return "skipped"
    if get_setting("context_menu_off", False):
        return "skipped"
    w = _winreg(winreg_mod)
    state = context_menu_state(w)
    if state == "on":
        set_setting("context_menu_default_done", True)
        return "skipped"
    if state in ("stale", "partial"):
        install_context_menu(w, notify)
        return "refreshed"
    if get_setting("context_menu_default_done", False):
        return "skipped"                                         # it was removed some other way: not forced back
    install_context_menu(w, notify)
    set_setting("context_menu_default_done", True)
    return "installed"


# ---------------------------------------------------------------- Toolbox as the app for a kind of file
# one "group" = one kind of file (pictures, GIFs, videos, sound, text, PDF, EPUB, Word): its own program id (so it has
# its own icon and its own state), listed in Toolbox's capabilities so it shows up in Windows' default apps page.
USER_CHOICE_FMT = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\{ext}\\UserChoice"


def view_command(target=None, args=None):
    """What Windows runs to open a file in Toolbox's quick viewer (no launcher window)."""
    if target is None:
        target, args = system.app_launch_parts()
    return f'"{target}" ' + (args + " " if args else "") + '--view "%1"'


def group_command(gid):
    kind = filetypes.GROUPS[gid][3]
    return view_command() if kind == "view" else command_for(kind)


def group_keys(gid, command=None, icon=None):
    """[(key path, {value name: value})] that register Toolbox as an app that can open this kind of file."""
    label, progid, exts = filetypes.GROUPS[gid][:3]
    command = command or group_command(gid)
    if gid == "cursor":                                          # Explorer draws the cursor itself (like it does for a plain .cur)
        icon = "%1"
    icon = icon or filetypes.ensure_icon(gid) or (str(sys.executable) + ",0")
    prog = CLASSES + progid
    keys = [
        (prog, {"": f"{label} (Toolbox)", MARK: "1"}),
        (prog + "\\DefaultIcon", {"": icon}),
        (prog + "\\shell\\open", {"MultiSelectModel": MANY_OK}),
        (prog + "\\shell\\open\\command", {"": command}),
    ]
    for ext in exts:
        keys.append((CLASSES + ext + "\\OpenWithProgids", {progid: ""}))
    keys += [
        (APP_KEY, {"": "Toolbox"}),
        (CAPS_KEY, {"ApplicationName": APP_NAME,
                    "ApplicationDescription": "Open pictures, GIFs, videos, sound, text, PDF, EPUB, Word and archive "
                                              "files with Toolbox."}),
        (CAPS_KEY + "\\FileAssociations", {ext: progid for ext in exts}),
        (REGISTERED, {APP_NAME: CAPS_KEY}),
    ]
    return keys


def group_state(gid, winreg_mod=None):
    """'default' (Windows opens every extension of this kind with Toolbox), 'partial' (some of them), 'registered'
    (Toolbox is in the list but not chosen), 'stale' (registered for an older copy) or 'none'."""
    w = _winreg(winreg_mod)
    label, progid, exts = filetypes.GROUPS[gid][:3]
    if _read(w, CLASSES + progid, MARK) != "1":
        return "none"
    if _read(w, CLASSES + progid + "\\shell\\open\\command", "") != group_command(gid):
        return "stale"
    chosen = [_read(w, USER_CHOICE_FMT.format(ext=ext), "ProgId") == progid for ext in exts]
    if all(chosen):
        return "default"
    return "partial" if any(chosen) else "registered"


def groups_state(winreg_mod=None):
    return {gid: group_state(gid, winreg_mod) for gid in filetypes.ORDER}


def register_group(gid, winreg_mod=None, notify=None):
    """Put Toolbox in Windows' list of apps for this kind of file. Windows itself keeps the final choice (it protects
    that choice from programs on purpose), so the person still picks Toolbox once in Settings; see open_default_apps."""
    w = _winreg(winreg_mod)
    for path, values in group_keys(gid):
        with w.CreateKey(w.HKEY_CURRENT_USER, path) as k:
            for name, value in values.items():
                if path.endswith("OpenWithProgids"):               # an empty value whose NAME is the program id
                    w.SetValueEx(k, name, 0, w.REG_NONE, b"")
                else:
                    w.SetValueEx(k, name, 0, w.REG_SZ, value)
    if gid == "image":                                           # the cursors go along with the pictures
        for extra in filetypes.EXTRA_REGISTERED:
            register_group(extra, w, lambda: None)
    (notify or _notify)()
    return group_state(gid, w)


def register_groups(gids=None, winreg_mod=None, notify=None):
    w = _winreg(winreg_mod)
    for gid in (gids or filetypes.ORDER):
        register_group(gid, w, lambda: None)
    (notify or _notify)()
    return groups_state(w)


def unregister_group(gid, winreg_mod=None, notify=None):
    """Take Toolbox out of the list of apps for this kind of file (only the entries Toolbox made)."""
    w = _winreg(winreg_mod)
    label, progid, exts = filetypes.GROUPS[gid][:3]
    if _read(w, CLASSES + progid, MARK) == "1":
        _delete_tree(w, CLASSES + progid)
    for ext in exts:
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, CLASSES + ext + "\\OpenWithProgids", 0, w.KEY_SET_VALUE) as k:
                w.DeleteValue(k, progid)
        except OSError:
            pass
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, CAPS_KEY + "\\FileAssociations", 0, w.KEY_SET_VALUE) as k:
                w.DeleteValue(k, ext)
        except OSError:
            pass
    if gid == "image":
        for extra in filetypes.EXTRA_REGISTERED:
            unregister_group(extra, w, lambda: None)
    others = any(_read(w, CLASSES + filetypes.GROUPS[g][1], MARK) == "1" for g in filetypes.GROUPS
                 if g != gid and g != "lock")
    if not others:                                               # the last kind of file: Toolbox leaves the app list
        _delete_tree(w, APP_KEY)
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, REGISTERED, 0, w.KEY_SET_VALUE) as k:
                w.DeleteValue(k, APP_NAME)
        except OSError:
            pass
    (notify or _notify)()
    return group_state(gid, w)


def unregister_groups(gids=None, winreg_mod=None, notify=None):
    w = _winreg(winreg_mod)
    for gid in (gids or filetypes.ORDER):
        unregister_group(gid, w, lambda: None)
    (notify or _notify)()
    return groups_state(w)


# the PDF card in Settings keeps its own names
def pdf_keys(command=None, icon=None):
    return group_keys("pdf", command, icon)


def pdf_state(winreg_mod=None):
    """'default', 'registered', 'stale' or 'none' (for .pdf)."""
    st = group_state("pdf", winreg_mod)
    return "registered" if st == "partial" else st


def register_pdf(winreg_mod=None, notify=None):
    return register_group("pdf", winreg_mod, notify)


def unregister_pdf(winreg_mod=None, notify=None):
    return unregister_group("pdf", winreg_mod, notify)


def open_default_apps(opener=None):
    """Open Windows Settings on Toolbox's 'default apps' page (falls back to the general page)."""
    def start(uri):
        if opener is not None:
            return opener(uri)
        import os
        os.startfile(uri)                                        # noqa: S606  (Windows only)
        return True
    try:
        return start(SETTINGS_URI)
    except Exception:                                            # noqa: BLE001
        try:
            return start(SETTINGS_URI_FALLBACK)
        except Exception:                                        # noqa: BLE001
            return False


# ---------------------------------------------------------------- Windows 11: the full right-click menu
# Windows 11 shows a short right-click menu and hides everything programs add behind "Show more options". A real
# Toolbox entry in that short menu needs a signed Windows 11 shell extension (a packaged app), which a single program
# file can't carry. What can be done is to bring the full menu (where Toolbox is) back as the normal one. That is one
# registry value in the user's own account, and it is removed again by switching the option off.
CLASSIC_CLSID = "{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"
CLASSIC_KEY = CLASSES + "CLSID\\" + CLASSIC_CLSID
CLASSIC_SUB = CLASSIC_KEY + "\\InprocServer32"
# The November 2026 Windows 11 update (KB5132061, builds 24H2 / 25H2 / 26H2) stopped honouring the first key alone: a
# second, newer menu object has to be switched off the same way. On Windows without that update the second key does
# nothing, so both are always written and both are removed.
CLASSIC_CLSID2 = "{51668040-5e31-4023-bbe3-149163bd80f1}"
CLASSIC_KEY2 = CLASSES + "CLSID\\" + CLASSIC_CLSID2
CLASSIC_SUB2 = CLASSIC_KEY2 + "\\InprocServer32"


def windows_build():
    try:
        return sys.getwindowsversion().build if IS_WIN else 0
    except AttributeError:
        return 0


def is_windows_11(build=None):
    return (windows_build() if build is None else build) >= 22000


def classic_menu_state(winreg_mod=None):
    """True when the full (classic) right-click menu is the normal one for this Windows account (both keys are set)."""
    w = _winreg(winreg_mod)
    for sub in (CLASSIC_SUB, CLASSIC_SUB2):
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, sub) as k:
                if w.QueryValueEx(k, "")[0] != "":
                    return False
        except OSError:
            return False
    return True


def set_classic_menu(on, winreg_mod=None, notify=None):
    """Switch the full right-click menu on (Windows 11) or back off. Explorer shows the change after it restarts."""
    w = _winreg(winreg_mod)
    if on:
        for sub in (CLASSIC_SUB, CLASSIC_SUB2):
            with w.CreateKey(w.HKEY_CURRENT_USER, sub) as k:
                w.SetValueEx(k, "", 0, w.REG_SZ, "")
    else:
        _delete_tree(w, CLASSIC_KEY)
        _delete_tree(w, CLASSIC_KEY2)
    (notify or _notify)()
    return classic_menu_state(w)


def restart_explorer(runner=None):
    """Restart Windows Explorer so the right-click change shows (the taskbar blinks for a second)."""
    import subprocess
    run = runner or subprocess.Popen
    run("taskkill /f /im explorer.exe & start explorer.exe", shell=True, creationflags=0x08000000 if IS_WIN else 0)
