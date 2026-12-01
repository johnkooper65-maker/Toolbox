"""Game launcher: the games you added (the game's .exe), with their favorites, pictures and names, and where each
game keeps its saves so the save editors can open the latest one.

A game is just its program file (Game.exe in an RPG Maker game, <Name>.exe in a Ren'Py, Unity, Unreal, Godot or Wolf
RPG game), so the name shown is taken from the folder it sits in; it can be renamed. The engine is worked out from the
files next to the program (see gameengines). Nothing is copied or changed in the game's own folder."""
import json
import re
import subprocess
import threading
import time
from pathlib import Path

from toolbox_app import emu_engine as ee
from toolbox_app import gameengines as ge
from toolbox_app.core import DATA_DIR

LIBRARY_FOLDER = DATA_DIR / "rpgm_games"
GENERIC_FOLDERS = {"game", "games", "www", "windows", "win", "win32", "win64", "app", "build", "release", "bin", "nwjs",
                   "program", "program files", "program files (x86)", "pc", "pc version", "windows version", "dist",
                   "package", "package.nw", "files", "data", "latest", "final", "full", "binaries", "winclient",
                   "windowsnoeditor", "windowsclient", "x64", "x86", "x86_64", "shipping", "pc64"}
MARKERS = ("www", "package.json", "Game.ini", "js", "data", "Game.rgss3a", "Game.rgss2a", "Game.rgssad", "RPG_RT.exe", "RPG_RT.ldb")
SAVE_SUFFIXES = (".rpgsave", ".rmmzsave", ".rxdata", ".rvdata", ".rvdata2", ".lsd")
NOT_A_SAVE = {"global", "config"}                    # the game's own settings files, not a playthrough
SAVE_FOLDERS = ("www/save", "save", "Save", "www/Save", "saves", "www/saves")
ICON_FILES = ("icon/icon.png", "www/icon/icon.png", "icon.png", "www/icon.png")
SORT_MODES = ee.SORT_MODES


class RpgmError(Exception):
    pass


def title_from_folder(exe):
    """The game's name: the name of the folder the .exe is in (one level up when that folder is just called
    'Game', 'windows', 'www' ... which says nothing about the game)."""
    folder = Path(exe).resolve().parent if Path(exe).exists() else Path(exe).parent
    for _ in range(4):
        name = folder.name.strip()
        if name and name.lower() not in GENERIC_FOLDERS and not re.fullmatch(r"v?\d+([._-]\d+)*", name.lower()):
            break
        if folder.parent == folder:
            break
        folder = folder.parent
    name = folder.name.strip() or Path(exe).stem
    if " " not in name and "_" in name:
        name = name.replace("_", " ").strip()
    return name or Path(exe).stem


def looks_like_game(folder):
    return any((Path(folder) / m).exists() for m in MARKERS)


def find_games(folder, depth=2, limit=200):
    """The program files of the games in `folder` and the folders under it (at most `depth` levels down), whatever
    engine they use."""
    return [exe for exe, _engine in ge.find_games(folder, depth, limit)]


def default_icon(exe):
    """The game's own icon.png (RPG Maker MV/MZ games ship one in 'icon'), or None."""
    base = Path(exe).parent
    for rel in ICON_FILES:
        f = base / rel
        if f.is_file():
            return f
    return None


def save_dirs(exe, engine=None, extra=()):
    return ge.save_dirs(exe, engine, extra)


def saves_of(exe, engine=None, extra=()):
    """The game's save files, newest first: [{"path","name","mtime","size"}]. Only the kind of save its own engine
    uses is listed, and RPG Maker's own 'global' and 'config' files are not playthroughs and are left out."""
    return ge.saves_of(exe, engine, extra)


def latest_save(exe, engine=None, extra=()):
    return ge.latest_save(exe, engine, extra)


def launch(exe):
    """Start the game the way double-clicking it would (in its own folder, so it finds its files)."""
    if not exe or not Path(exe).is_file():
        raise RpgmError("That game's program file can't be found anymore.")
    try:
        return subprocess.Popen([str(exe)], cwd=str(Path(exe).parent))
    except OSError as e:
        raise RpgmError(f"Couldn't start the game: {e}") from None


class Library:
    """The list of games, kept in LIBRARY_FOLDER/library.json."""
    COVER_MAX = 640

    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else LIBRARY_FOLDER
        self.games = {}                                     # exe path -> {"path","title","renamed","folder","size","favorite","cover"}
        self.play_log = ee.PlayLog(self.folder)
        self._lock = threading.RLock()
        self.load()

    @property
    def index_path(self):
        return self.folder / "library.json"

    def load(self):
        self.games = {}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        for path, g in ((data.get("games") if isinstance(data, dict) else None) or {}).items():
            if not isinstance(g, dict):
                continue
            game = {"path": path, "title": g.get("title") or title_from_folder(path), "folder": g.get("folder", ""),
                    "size": g.get("size") if isinstance(g.get("size"), int) else 0, "emulator": "rpgm",
                    "engine": g.get("engine") if g.get("engine") in ge.ORDER else ge.RPGM}      # older lists only had RPG Maker games
            folders = [f for f in (g.get("save_folders") or []) if isinstance(f, str) and f]
            if folders:
                game["save_folders"] = folders
            for key in ("favorite", "renamed", "engine_manual"):
                if g.get(key):
                    game[key] = True
            if isinstance(g.get("cover"), str) and g["cover"]:
                game["cover"] = g["cover"]
            self.games[path] = game

    def save(self):
        with self._lock:
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                self.index_path.write_text(json.dumps({"games": self.games}), encoding="utf-8")
            except OSError:
                pass

    # ---- adding and removing
    def add_game(self, exe, folder=""):
        exe = str(Path(exe))
        if not Path(exe).is_file() or Path(exe).suffix.lower() != ".exe":
            raise RpgmError("Pick the game's program file (it ends in .exe).")
        old = self.games.get(exe) or {}
        try:
            size = Path(exe).stat().st_size
        except OSError:
            size = 0
        game = {"path": exe, "emulator": "rpgm", "engine": ge.detect(exe), "folder": folder, "size": size}
        if old.get("renamed"):
            game["title"], game["renamed"] = old["title"], True
        else:
            game["title"] = title_from_folder(exe)
        for key in ("favorite", "cover", "save_folders"):
            if old.get(key):
                game[key] = old[key]
        if old.get("engine_manual") and old.get("engine") in ge.ORDER:
            game["engine"], game["engine_manual"] = old["engine"], True
        self.games[exe] = game
        self.save()
        return game

    def add_folder(self, folder):
        """Add every game found in this folder (and the folders under it). Returns how many were new or updated."""
        found = ge.find_games(folder)
        for exe, _engine in found:
            self.add_game(exe, folder=str(folder))
        return len(found)

    def folders(self):
        """The folders that were added with "+ Add folder of games" (games added one by one have none)."""
        return sorted({g["folder"] for g in self.games.values() if g.get("folder")})

    def folder_scan_plan(self):
        """The slow half of "Refresh folders": the games found in every added folder that can be reached right now.
        Touches nothing of the library, so it can run on a worker thread."""
        return [{"folder": f, "found": [str(Path(exe)) for exe, _engine in ge.find_games(f)]}
                for f in self.folders() if Path(f).is_dir()]

    def apply_folder_scan(self, plan):
        """Adds the new games a scan found and drops the ones whose file is gone from a folder that could be read.
        Returns (added, removed)."""
        added = removed = 0
        for part in plan:
            have = set(part["found"])
            for exe in part["found"]:
                if exe not in self.games:
                    try:
                        self.add_game(exe, folder=part["folder"])
                        added += 1
                    except RpgmError:
                        pass
            gone = [p for p, g in self.games.items() if g.get("folder") == part["folder"] and p not in have and not Path(p).exists()]
            removed += len(gone)
            if gone:
                self.remove_games(gone)
        return added, removed

    def remove_games(self, paths):
        for p in paths:
            self._drop_cover_file(self.games.get(str(p)))
            self.games.pop(str(p), None)
        self.save()

    # ---- names
    def set_title(self, path, title):
        g = self.games.get(str(path))
        title = " ".join(str(title or "").split())
        if g is None:
            return False
        if not title:
            return self.reset_title(path)
        g["title"], g["renamed"] = title[:120], True
        self.save()
        return True

    def reset_title(self, path):
        g = self.games.get(str(path))
        if g is None:
            return False
        g["title"] = title_from_folder(path)
        g.pop("renamed", None)
        self.save()
        return True

    # ---- favorites
    def is_favorite(self, path):
        return bool(self.games.get(str(path), {}).get("favorite"))

    def set_favorite(self, path, on=True):
        g = self.games.get(str(path))
        if g is None:
            return
        if on:
            g["favorite"] = True
        else:
            g.pop("favorite", None)
        self.save()

    # ---- engines and saves
    def engine_of(self, path):
        return (self.games.get(str(path)) or {}).get("engine") or ge.RPGM

    def engines_present(self):
        """The engines of the added games, in the order they are shown."""
        have = {g.get("engine") or ge.RPGM for g in self.games.values()}
        return [e for e in ge.ORDER if e in have]

    def set_engine(self, path, engine):
        g = self.games.get(str(path))
        if g is None or engine not in ge.ORDER:
            return False
        g["engine"], g["engine_manual"] = engine, True            # a choice made by hand is not guessed over again
        self.save()
        return True

    def save_folders(self, path):
        return list((self.games.get(str(path)) or {}).get("save_folders") or [])

    def set_save_folders(self, path, folders):
        g = self.games.get(str(path))
        if g is None:
            return
        folders = [str(f) for f in folders if f]
        if folders:
            g["save_folders"] = folders
        else:
            g.pop("save_folders", None)
        self.save()

    def saves_for(self, path):
        """The saves of this game, by the engine it was added with (never another engine's kind of save)."""
        return ge.saves_of(path, self.engine_of(path), self.save_folders(path))

    def latest_for(self, path):
        saves = self.saves_for(path)
        return saves[0] if saves else None

    # ---- listing
    def listing(self, sort="alpha", query="", favs_only=False, engine=None):
        items = list(self.games.values())
        if engine:
            items = [g for g in items if (g.get("engine") or ge.RPGM) == engine]
        q = query.strip().lower()
        if q:
            items = [g for g in items if q in g["title"].lower() or q in g["path"].lower()]
        if favs_only:
            items = [g for g in items if g.get("favorite")]
        items.sort(key=lambda g: g["title"].lower())
        if sort == "played":
            items.sort(key=lambda g: -self.play_log.get(g["path"])["played"])
        elif sort == "recent":
            items.sort(key=lambda g: -self.play_log.get(g["path"])["last"])
        items.sort(key=lambda g: not g.get("favorite"))
        return items

    # ---- pictures (the same idea as EmuTool: a picked picture is kept as a small copy in the library)
    def _drop_cover_file(self, game):
        name = (game or {}).get("cover")
        if name:
            try:
                (self.folder / "covers" / Path(name).name).unlink()
            except OSError:
                pass

    def cover_file(self, path):
        name = (self.games.get(str(path)) or {}).get("cover")
        if not name:
            return None
        f = self.folder / "covers" / Path(name).name
        return f if f.is_file() else None

    def set_cover(self, path, image_path):
        g = self.games.get(str(path))
        if g is None:
            raise RpgmError("That game is not in the list.")
        try:
            from PIL import Image
            with Image.open(image_path) as im:
                im.load()
                im = im.convert("RGBA")
        except Exception as e:                              # noqa: BLE001
            raise RpgmError(f"That file isn't a picture Toolbox can open ({e.__class__.__name__}).") from None
        im.thumbnail((self.COVER_MAX, self.COVER_MAX))
        import hashlib
        name = hashlib.sha1(str(path).encode("utf-8", "ignore")).hexdigest()[:16] + f"_{time.time_ns()}.png"
        folder = self.folder / "covers"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            im.save(folder / name, "PNG")
        except OSError as e:
            raise RpgmError(f"The picture couldn't be saved ({e.strerror or e.__class__.__name__}).") from None
        self._drop_cover_file(g)
        g["cover"] = name
        self.save()
        return folder / name

    def clear_cover(self, path):
        g = self.games.get(str(path))
        if g is not None and g.get("cover"):
            self._drop_cover_file(g)
            g.pop("cover", None)
            self.save()

    def picture_for(self, path):
        """The picture to show: the one the person picked, else the game's own icon, else None."""
        return self.cover_file(path) or default_icon(path)
