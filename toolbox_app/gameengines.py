"""Game launcher: which engine a game was made with, and where each engine keeps its saves.

The engine is worked out from the files next to the game's .exe (nothing is run and nothing is changed). Every
engine has its own list of save files, so the saves of one kind of game can never show up in another kind's editor."""
import os
import re
from pathlib import Path

RPGM, RENPY, WOLF, UNITY, UNREAL, GODOT, OTHER = "rpgm", "renpy", "wolf", "unity", "unreal", "godot", "other"

# (id, name shown, plural for the section headings)
ENGINES = [
    (RPGM, "RPG Maker", "RPG Maker games"),
    (RENPY, "Ren'Py", "Ren'Py games"),
    (WOLF, "Wolf RPG", "Wolf RPG games"),
    (UNITY, "Unity", "Unity games"),
    (UNREAL, "Unreal", "Unreal games"),
    (GODOT, "Godot", "Godot games"),
    (OTHER, "Other", "Other games"),
]
LABELS = {k: n for k, n, _p in ENGINES}
SECTIONS = {k: p for k, _n, p in ENGINES}
ORDER = [k for k, _n, _p in ENGINES]
EDITABLE = (RPGM, RENPY, WOLF)                      # engines that have a save editor tab

# detection order: the most specific engine first (an RPG Maker folder is just 'data' + 'js', which is very common)
DETECT_ORDER = (RENPY, WOLF, UNITY, UNREAL, GODOT, RPGM)

# programs in a game folder that are not the game
HELPERS = ("unins", "uninst", "uninstall", "crashhandler", "crashreport", "unitycrashhandler", "zsync", "vc_redist",
           "vcredist", "dxsetup", "dxwebsetup", "dotnet", "ndp", "oalinst", "update", "updater", "launcher_helper",
           "notification_helper", "createprocessmonitor", "crs-handler", "ue4prereq", "ueprereq", "python",
           "pythonw", "steamcmd", "easyanticheat", "eac")
RPGM_SAVE_SUFFIXES = (".rpgsave", ".rmmzsave", ".rxdata", ".rvdata", ".rvdata2", ".lsd")   # the last four: XP, VX, VX Ace, 2000/2003
RPGM_NOT_A_SAVE = {"global", "config"}
RPGM_SAVE_FOLDERS = ("www/save", "save", "Save", "www/Save", "saves", "www/saves")
RENPY_SAVE_SUFFIX = ".save"
WOLF_SAVE_SUFFIXES = (".sav",)
WOLF_SAVE_FOLDERS = ("Save", "SaveData", "Data/SaveData", "Data/Save", "save", "savedata", "Saves")


def _has(folder, *names):
    return any((Path(folder) / n).exists() for n in names)


def _dirs_of(folder):
    try:
        return [p for p in Path(folder).iterdir() if p.is_dir()]
    except OSError:
        return []


def _files_of(folder, suffixes=None):
    try:
        out = [p for p in Path(folder).iterdir() if p.is_file()]
    except OSError:
        return []
    if suffixes:
        out = [p for p in out if p.suffix.lower() in suffixes]
    return out


def is_helper(name):
    stem = Path(name).stem.lower()
    return any(stem.startswith(h) for h in HELPERS)


# ---------- detection ----------
def _is_renpy(folder, exe=None):
    if not (Path(folder) / "renpy").is_dir():
        return False
    if _has(folder, "game", "lib"):
        return True
    return bool(exe and (Path(folder) / (Path(exe).stem + ".py")).exists())


def _is_wolf(folder, exe=None):
    f = Path(folder)
    if _files_of(f, (".wolf",)):
        return True
    return (f / "Data" / "BasicData").is_dir() or (f / "data" / "basicdata").is_dir()


def _is_unity(folder, exe=None):
    f = Path(folder)
    if (f / "UnityPlayer.dll").exists():
        return True
    if exe is not None:
        return (f / (Path(exe).stem + "_Data")).is_dir()
    return any(p.name.lower().endswith("_data") and _has(p, "Managed", "globalgamemanagers", "data.unity3d",
                                                        "level0", "Resources") for p in _dirs_of(f))


def _unreal_root(folder, exe=None):
    """The folder with 'Engine' and the game's own folder, for either the root program or the real one in
    <game>/Binaries/Win64."""
    f = Path(folder)
    for cand in (f, f.parent.parent, f.parent.parent.parent):
        try:
            if (cand / "Engine").is_dir() and any((d / "Binaries").is_dir() for d in _dirs_of(cand)
                                                  if d.name.lower() != "engine"):
                return cand
        except OSError:
            continue
    return None


def _is_unreal(folder, exe=None):
    if _unreal_root(folder, exe) is not None:
        return True
    if exe is not None and Path(exe).stem.lower().endswith("-shipping") and Path(folder).name.lower().startswith("win"):
        return True
    return any(p.name.lower().endswith("-win64-shipping.exe") for p in _files_of(folder))


def _godot_pck_in_exe(exe):
    try:
        with open(exe, "rb") as fh:
            fh.seek(-4, os.SEEK_END)
            return fh.read(4) == b"GDPC"
    except OSError:
        return False


def _is_godot(folder, exe=None):
    f = Path(folder)
    if _files_of(f, (".pck",)):
        return True
    return bool(exe and _godot_pck_in_exe(exe))


def _is_rpgm(folder, exe=None):
    f = Path(folder)
    if _has(f, "Game.rgss3a", "Game.rgss2a", "Game.rgssad", "www", "Game.ini", "RPG_RT.exe", "RPG_RT.ldb", "RPG_RT.lmt",
            "RPG_RT.ini"):
        return True
    if _files_of(f, (".rgssad", ".rgss2a", ".rgss3a")):           # an archive with another name than Game
        return True
    if _files_of(f, (".ldb",)) and _files_of(f, (".lmt",)):         # RPG Maker 2000/2003 whose program was renamed
        return True
    return (_has(f, "js") and _has(f, "data")) or (_has(f, "package.json") and _has(f, "data", "js"))


_CHECKS = {RENPY: _is_renpy, WOLF: _is_wolf, UNITY: _is_unity, UNREAL: _is_unreal, GODOT: _is_godot, RPGM: _is_rpgm}


def detect_folder(folder, exe=None):
    """The engine of the game whose program is `exe` (or the game in `folder`): one of the ids above, 'other' when
    nothing matches."""
    folder = Path(folder)
    for eid in DETECT_ORDER:
        try:
            if _CHECKS[eid](folder, exe):
                return eid
        except OSError:
            continue
    return OTHER


def detect(exe):
    exe = Path(exe)
    return detect_folder(exe.parent, exe)


def game_root(exe, engine=None):
    """The folder that holds the whole game (for an Unreal 'Shipping' program that is three levels up)."""
    exe = Path(exe)
    engine = engine or detect(exe)
    if engine == UNREAL:
        root = _unreal_root(exe.parent, exe)
        if root is not None:
            return root
    return exe.parent


def pick_program(folder, engine):
    """Which .exe in a game's folder starts the game (None when there is none)."""
    folder = Path(folder)
    exes = [p for p in _files_of(folder, (".exe",)) if not is_helper(p.name)]
    if not exes:
        return None
    if engine == RPGM:
        for stem in ("game", "rpg_rt"):                      # XP / VX / VX Ace start Game.exe, 2000 / 2003 start RPG_RT.exe
            pick = next((p for p in exes if p.stem.lower() == stem), None)
            if pick:
                return pick
    if engine == UNITY:
        pick = next((p for p in exes if (folder / (p.stem + "_Data")).is_dir()), None)
        if pick:
            return pick
    if engine == GODOT:
        pick = next((p for p in exes if (folder / (p.stem + ".pck")).exists()), None)
        if pick:
            return pick
    if engine == RENPY:
        pick = next((p for p in exes if (folder / (p.stem + ".py")).exists()), None)
        if pick:
            return pick
    if engine == UNREAL:
        pick = next((p for p in exes if not p.stem.lower().endswith("-shipping")), None)
        if pick:
            return pick
    name = folder.name.lower().replace(" ", "").replace("_", "")
    pick = next((p for p in exes if p.stem.lower().replace(" ", "").replace("_", "") == name), None)
    if pick:
        return pick
    try:
        return max(exes, key=lambda p: p.stat().st_size)
    except OSError:
        return exes[0]


def find_games(folder, depth=2, limit=200, include_other=False):
    """[(exe path, engine)] for the games in `folder` and the folders under it (at most `depth` levels down)."""
    found = []

    def walk(d, level):
        if len(found) >= limit:
            return
        try:
            entries = sorted(d.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return
        exes = [p for p in entries if p.is_file() and p.suffix.lower() == ".exe" and not is_helper(p.name)]
        if exes:
            eid = detect_folder(d)
            if eid == OTHER:
                eid = next((e for e in (detect_folder(d, x) for x in exes) if e != OTHER), OTHER)
            if eid != OTHER or include_other:
                exe = pick_program(d, eid)
                if exe is not None:
                    found.append((str(exe), eid))
                    return                                   # a game's own sub folders are not other games
        if level < depth:
            for p in entries:
                if p.is_dir() and not p.name.startswith("."):
                    walk(p, level + 1)
    walk(Path(folder), 0)
    return found


# ---------- save files ----------
def _entry(p):
    st = p.stat()
    return {"path": str(p), "name": p.name, "mtime": st.st_mtime, "size": st.st_size}


def _collect(dirs, accept):
    seen, out = set(), []
    for d in dirs:
        try:
            for p in Path(d).iterdir():
                if not p.is_file() or not accept(p):
                    continue
                key = os.path.normcase(str(p))
                if key in seen:
                    continue
                seen.add(key)
                out.append(_entry(p))
        except OSError:
            continue
    out.sort(key=lambda s: (-s["mtime"], s["name"].lower()))
    return out


def _existing(base, rels):
    out = []
    for rel in rels:
        d = Path(base) / rel
        if d.is_dir() and d not in out:
            out.append(d)
    return out


def rpgm_save_dirs(exe):
    dirs = _existing(Path(exe).parent, RPGM_SAVE_FOLDERS)
    root = Path(exe).parent                             # XP, VX, VX Ace, 2000 and 2003 keep their saves next to the game
    if root.is_dir() and root not in dirs:
        dirs.append(root)
    return dirs


def _renpy_save_directory_name(root):
    """config.save_directory from the game's options file (it names the folder under %APPDATA%/RenPy)."""
    g = Path(root) / "game"
    pat_text = re.compile(r"""config\.save_directory\s*=\s*(?:_\()?\s*(["'])(.+?)\1""")
    for name in ("options.rpy", "options.rpy.txt"):
        try:
            text = (g / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = pat_text.search(text)
        if m:
            return m.group(2)
    try:
        raw = (g / "options.rpyc").read_bytes()
    except OSError:
        return None
    # the compiled file keeps the text of the assignment: look for the value that follows 'save_directory'
    m = re.search(rb"save_directory.{0,80}?([A-Za-z0-9_.\- ]{3,80}-\d{6,})", raw, re.S)
    if m:
        return m.group(1).decode("ascii", "ignore")
    return None


def renpy_save_dirs(exe, extra=()):
    root = game_root(exe, RENPY)
    dirs = _existing(root, ("game/saves", "saves"))
    name = _renpy_save_directory_name(root)
    if name:
        bases = []
        appdata = os.environ.get("APPDATA")
        if appdata:
            bases.append(Path(appdata) / "RenPy")
        bases.append(Path.home() / ".renpy")
        bases.append(Path.home() / "Library" / "RenPy")
        for b in bases:
            d = b / name
            if d.is_dir() and d not in dirs:
                dirs.append(d)
    for e in extra or ():
        d = Path(e)
        if d.is_dir() and d not in dirs:
            dirs.append(d)
    return dirs


def wolf_save_dirs(exe, extra=()):
    root = game_root(exe, WOLF)
    dirs = _existing(root, WOLF_SAVE_FOLDERS)
    for e in extra or ():
        d = Path(e)
        if d.is_dir() and d not in dirs:
            dirs.append(d)
    return dirs


def _is_renpy_save(p):
    return p.suffix.lower() == RENPY_SAVE_SUFFIX


def _is_wolf_save(p):
    return p.suffix.lower() in WOLF_SAVE_SUFFIXES


def _is_rpgm_save(p):
    ext = p.suffix.lower()
    if ext in (".rxdata", ".rvdata", ".rvdata2"):      # the game's own data files have these endings too: saves are 'Save1...'
        return p.stem.lower().startswith("save")
    return ext in RPGM_SAVE_SUFFIXES and p.stem.lower() not in RPGM_NOT_A_SAVE


def save_dirs(exe, engine=None, extra=()):
    engine = engine or detect(exe)
    if engine == RPGM:
        return rpgm_save_dirs(exe)
    if engine == RENPY:
        return renpy_save_dirs(exe, extra)
    if engine == WOLF:
        return wolf_save_dirs(exe, extra)
    return []


def saves_of(exe, engine=None, extra=()):
    """The game's save files, newest first: [{"path","name","mtime","size"}]. Only the kind of save its own engine
    uses is listed (an RPG Maker game never lists Ren'Py saves and so on); engines without a save editor list none."""
    engine = engine or detect(exe)
    accept = {RPGM: _is_rpgm_save, RENPY: _is_renpy_save, WOLF: _is_wolf_save}.get(engine)
    if accept is None:
        return []
    return _collect(save_dirs(exe, engine, extra), accept)


def latest_save(exe, engine=None, extra=()):
    saves = saves_of(exe, engine, extra)
    return saves[0] if saves else None


def save_kind_ok(path, engine):
    """True when `path` is the kind of file this engine's editor opens (used before a save is handed over)."""
    p = Path(path)
    if engine == RPGM:
        return p.suffix.lower() in RPGM_SAVE_SUFFIXES or p.suffix.lower() == ".json"
    if engine == RENPY:
        return p.suffix.lower() == RENPY_SAVE_SUFFIX
    if engine == WOLF:
        return p.suffix.lower() in WOLF_SAVE_SUFFIXES
    return False


def engine_label(engine):
    return LABELS.get(engine, LABELS[OTHER])
