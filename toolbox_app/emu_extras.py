"""EmuTool extras: the check for missing BIOS / key files, the save-state manager and the IGDB cover lookup.

Nothing here downloads a BIOS or a key: those have to come from the person's own console. The checker only says what is
missing and where the emulator looks for it."""
import os
import re
import shutil
import time
from pathlib import Path

from toolbox_app import emu_engine as ee
from toolbox_app.core import DATA_DIR, load_config

STATES_FOLDER = DATA_DIR / "emutool" / "states"
MB = 1024 * 1024


def _appdata():
    return Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))


def _exe_dir(emulator):
    exe = (emulator or {}).get("exe") or ""
    return Path(exe).parent if exe else None


def _unique(items):
    seen, out = set(), []
    for p in items:
        if p is None:
            continue
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            out.append(Path(p))
    return out


# ============================================================ BIOS / key files
# kind "any": at least one file of `names` (glob patterns) must exist; "all": every pattern must exist.
# sizes: allowed sizes in bytes for the files that match (a wrong size = a damaged or wrong dump).
def _ps1_dirs(exe, emulator):
    return _unique([d / "bios" for d in ee.duckstation_data_dirs(exe)] + [_exe_dir(emulator) and _exe_dir(emulator) / "bios"])


def _ps2_dirs(exe, emulator):
    return _unique([d / "bios" for d in ee.pcsx2_data_dirs(exe)] + [_exe_dir(emulator) and _exe_dir(emulator) / "bios"])


def _nds_dirs(exe, emulator):
    return _unique([_exe_dir(emulator), _appdata() / "melonDS", Path.home() / "Documents" / "melonDS"])


def _gba_dirs(exe, emulator):
    return _unique([_exe_dir(emulator), _appdata() / "mGBA", Path.home() / "Documents" / "mGBA"])


def _switch_dirs(exe, emulator):
    folder = _exe_dir(emulator)
    text = f"{(emulator or {}).get('label', '')} {Path(exe or '').stem}".lower()
    dirs = []
    if "ryujinx" in text:
        dirs += [folder and folder / "portable" / "system", _appdata() / "Ryujinx" / "system"]
    else:
        dirs += [folder and folder / "user" / "keys", _appdata() / "yuzu" / "keys", _appdata() / "suyu" / "keys"]
    return _unique(dirs)


def _wiiu_dirs(exe, emulator):
    return _unique([_exe_dir(emulator), _appdata() / "Cemu"])


def _ps3_dirs(exe, emulator):
    folder = _exe_dir(emulator)
    return _unique([folder and folder / "dev_flash" / "sys", _appdata() / "rpcs3" / "dev_flash" / "sys"])


BIOS_RULES = {
    "ps1": {"name": "PlayStation", "needed": "one PlayStation BIOS (scph1001.bin, scph5501.bin, scph5500.bin, scph5502.bin ...)",
            "kind": "any", "names": ["scph*.bin", "psxonpsp*.bin", "ps-*.bin"], "sizes": [512 * 1024], "dirs": _ps1_dirs,
            "hint": "Dump it from your own PlayStation, then put it in DuckStation's bios folder."},
    "ps2": {"name": "PlayStation 2", "needed": "one PlayStation 2 BIOS (about 4 MB, e.g. scph70012.bin)",
            "kind": "any", "names": ["scph*.bin", "ps2*.bin", "*.rom0"], "sizes": [4 * MB, 4 * MB + 1024], "dirs": _ps2_dirs,
            "hint": "Dump it from your own PlayStation 2, then put it in PCSX2's bios folder."},
    "nds": {"name": "Nintendo DS", "needed": "bios7.bin, bios9.bin and firmware.bin (melonDS can run without them, "
                                              "but a few games and the DS menu need them)",
            "kind": "all", "names": ["bios7.bin", "bios9.bin", "firmware.bin"], "optional": True,
            "sizes": {"bios7.bin": [16384], "bios9.bin": [4096], "firmware.bin": [131072, 262144, 524288]}, "dirs": _nds_dirs,
            "hint": "Dump them from your own DS and set their paths in melonDS > Config > Emu settings."},
    "gba": {"name": "Game Boy Advance", "needed": "gba_bios.bin (optional: the emulator has a replacement)",
            "kind": "all", "names": ["gba_bios.bin"], "optional": True, "sizes": [16384], "dirs": _gba_dirs,
            "hint": "Only needed for a few games that call the real BIOS."},
    "switch": {"name": "Nintendo Switch", "needed": "prod.keys (and the firmware installed inside the emulator)",
               "kind": "all", "names": ["prod.keys"], "dirs": _switch_dirs,
               "hint": "Dump the keys from your own Switch (Lockpick_RCM), then use File > Install Keys in the emulator."},
    "wiiu": {"name": "Wii U", "needed": "keys.txt next to Cemu", "kind": "all", "names": ["keys.txt"], "dirs": _wiiu_dirs,
             "hint": "Cemu needs the Wii U common key in keys.txt to decrypt some games."},
    "ps3": {"name": "PlayStation 3", "needed": "the PlayStation 3 firmware installed in RPCS3 (the dev_flash folder)",
            "kind": "dir", "names": ["*"], "dirs": _ps3_dirs,
            "hint": "In RPCS3 use File > Install Firmware with PS3UPDAT.PUP from Sony's own site."},
}


class BiosReport:
    def __init__(self, console, name, needed, status, found, searched, hint, problems=()):
        self.console, self.name, self.needed, self.status = console, name, needed, status
        self.found, self.searched, self.hint, self.problems = found, searched, hint, list(problems)

    @property
    def ok(self):
        return self.status in ("ok", "optional")

    def line(self):
        icon = {"ok": "OK", "optional": "Not needed", "missing": "MISSING", "damaged": "CHECK"}[self.status]
        return f"{icon}: {self.name} - {self.needed}"


def _size_ok(rule, path):
    sizes = rule.get("sizes")
    if isinstance(sizes, dict):
        sizes = sizes.get(path.name.lower())
    if not sizes:
        return True
    try:
        return path.stat().st_size in sizes
    except OSError:
        return False


def check_bios(console, emulator=None, exe=None):
    """A BiosReport for one console, or None when its emulators need no BIOS file."""
    rule = BIOS_RULES.get(console)
    if rule is None:
        return None
    exe = exe or (emulator or {}).get("exe") or ""
    dirs = rule["dirs"](exe, emulator)
    found, problems, matched = [], [], {}
    for d in dirs:
        try:
            if not d.is_dir():
                continue
        except OSError:
            continue
        for pattern in rule["names"]:
            try:
                hits = [p for p in d.glob(pattern) if p.is_file() or rule["kind"] == "dir"]
            except OSError:
                hits = []
            for p in hits:
                matched.setdefault(pattern, []).append(p)
    if rule["kind"] == "dir":
        okfiles = [d for d in dirs if d.is_dir()]
        for d in okfiles:
            try:
                if any(d.iterdir()):
                    found.append(d)
            except OSError:
                pass
        ready = bool(found)
    elif rule["kind"] == "any":
        for pattern, paths in matched.items():
            for p in paths:
                if _size_ok(rule, p):
                    found.append(p)
                else:
                    problems.append(f"{p.name} has the wrong size - it looks damaged or is not a BIOS dump.")
        ready = bool(found)
    else:                                                    # "all"
        missing = []
        for pattern in rule["names"]:
            good = [p for p in matched.get(pattern, []) if _size_ok(rule, p)]
            bad = [p for p in matched.get(pattern, []) if not _size_ok(rule, p)]
            if good:
                found.append(good[0])
            else:
                missing.append(pattern)
                for p in bad:
                    problems.append(f"{p.name} has the wrong size - it looks damaged or is not the right file.")
        ready = not missing
    if ready:
        status = "ok"
    elif problems:
        status = "damaged"
    else:
        status = "optional" if rule.get("optional") else "missing"
    return BiosReport(console, rule["name"], rule["needed"], status, found, dirs, rule["hint"], problems)


def check_library(library):
    """One BiosReport for every console that has games in the library (looking at the emulator each game uses)."""
    seen, out = set(), []
    for game in library.games.values():
        emu = library.emulators.get(game.get("emulator"))
        console = ee.console_of(game["path"], game.get("emulator", ""), emu)
        if console == "dolphin":
            continue
        key = (console, game.get("emulator"))
        if console is None or key in seen:
            continue
        seen.add(key)
        rep = check_bios(console, emu)
        if rep is not None:
            out.append(rep)
    order = {"missing": 0, "damaged": 1, "optional": 2, "ok": 3}
    return sorted(out, key=lambda r: (order[r.status], r.name))


def check_emulators(library):
    """Reports for every emulator that is set up (even without games): the emulator's console decides."""
    out, seen = [], set()
    for eid, emu in library.emulators.items():
        console = ee.emulator_console(eid, emu)
        if console in (None, "dolphin") or (console, eid) in seen:
            continue
        seen.add((console, eid))
        rep = check_bios(console, emu)
        if rep is not None:
            rep.emulator = emu.get("label") or eid
            out.append(rep)
    return out


# ============================================================ save states
def _dolphin_dirs(exe, emulator):
    folder = _exe_dir(emulator)
    return _unique([folder and folder / "User" / "StateSaves", _appdata() / "Dolphin Emulator" / "StateSaves",
                    Path.home() / "Documents" / "Dolphin Emulator" / "StateSaves"])


class StateFile:
    def __init__(self, path, slot, emulator_kind):
        self.path = Path(path)
        self.slot = slot
        self.kind = emulator_kind
        try:
            st = self.path.stat()
            self.mtime, self.size = st.st_mtime, st.st_size
        except OSError:
            self.mtime, self.size = 0.0, 0

    def label(self):
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.mtime)) if self.mtime else "?"
        return f"Slot {self.slot}" if self.slot not in (None, "") else "State", when, ee.human_size(self.size)


def _slot_of(name, pattern):
    m = re.search(pattern, name, re.I)
    return str(int(m.group(1))) if m and m.group(1).isdigit() else (m.group(1) if m else "")


def find_states(game, emulator=None, console=None):
    """The save states the emulator made for a game: [StateFile], newest first. `game` is a library entry."""
    path = game["path"]
    emulator = emulator or {}
    exe = emulator.get("exe") or ""
    console = console or ee.console_of(path, game.get("emulator", ""), emulator)
    stem = Path(path).stem
    found = []

    def scan(dirs, test, kind, slot_re):
        for d in dirs:
            try:
                if not d.is_dir():
                    continue
                for p in d.iterdir():
                    if p.is_file() and test(p.name):
                        found.append(StateFile(p, _slot_of(p.name, slot_re), kind))
            except OSError:
                continue

    if console == "ps1":
        serial = ee.ps1_serial(path)
        if serial:
            scan([d / "savestates" for d in ee.duckstation_data_dirs(exe)],
                 lambda n: n.upper().startswith(serial.upper() + "_") and n.lower().endswith(".sav"), "DuckStation", r"_(\d+)\.sav$")
    elif console == "ps2":
        _key, serial = ee.ps1_art_key(path, game.get("title") or stem, "ps2")
        if serial:
            scan([d / "sstates" for d in ee.pcsx2_data_dirs(exe)],
                 lambda n: n.upper().startswith(serial.upper()) and n.lower().endswith(".p2s"), "PCSX2", r"\.(\d+)\.p2s$")
    elif console in ("gc", "wii", "dolphin"):
        gid = ee.gc_wii_game_id(path)
        if gid:
            scan(_dolphin_dirs(exe, emulator), lambda n: n.lower().startswith(gid.lower() + ".s"), "Dolphin", r"\.s(\d+)$")
    # files next to the game or in a "states"/"savestates" folder beside the emulator: mGBA, Snes9x, melonDS, VBA ...
    folder = Path(path).parent
    near = [folder]
    for extra in (_exe_dir(emulator),):
        if extra:
            near += [extra / "states", extra / "savestates", extra / "Saves", extra / "State"]
    near += [_appdata() / "mGBA" / "states", Path.home() / "Documents" / "mGBA" / "states"]
    rx = re.compile(re.escape(stem) + r"\.(ss(\d)|ml(\d)|sg(\d)|st(\d)|state(\d*)|00(\d)|zs(\d)|oops(\d*))$", re.I)

    def near_test(name):
        return bool(rx.fullmatch(name))
    for d in _unique(near):
        try:
            if not d.is_dir():
                continue
            for p in d.iterdir():
                if p.is_file() and near_test(p.name):
                    ext = p.suffix.lower()
                    digits = re.sub(r"\D", "", ext)
                    found.append(StateFile(p, str(int(digits)) if digits else "", "Emulator"))
        except OSError:
            continue
    seen, out = set(), []
    for s in sorted(found, key=lambda s: -s.mtime):
        if str(s.path).lower() not in seen:
            seen.add(str(s.path).lower())
            out.append(s)
    return out


def _game_folder(game):
    safe = re.sub(r"[^\w .-]+", "_", game.get("title") or Path(game["path"]).stem).strip(" .") or "game"
    return STATES_FOLDER / f"{safe}_{abs(hash(game['path'])) % 10 ** 6:06d}"


def backup_state(game, state, folder=None):
    """Copy a state file into Toolbox's own backup folder; returns the copy (named with the time it was saved)."""
    dest_dir = Path(folder) if folder else _game_folder(game)
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(time.time()))
    dest = dest_dir / f"{stamp}__{state.path.name}"
    n = 1
    while dest.exists():
        dest = dest_dir / f"{stamp}_{n}__{state.path.name}"
        n += 1
    shutil.copy2(state.path, dest)
    return dest


def list_backups(game, folder=None):
    """[(backup path, original file name, time, size)] newest first."""
    d = Path(folder) if folder else _game_folder(game)
    out = []
    try:
        for p in d.iterdir():
            if p.is_file() and "__" in p.name:
                st = p.stat()
                out.append((p, p.name.split("__", 1)[1], st.st_mtime, st.st_size))
    except OSError:
        return []
    return sorted(out, key=lambda t: -t[2])


def restore_backup(backup, target):
    """Put a backup back as `target`. The file it replaces is first kept next to the backups as '...replaced'."""
    backup, target = Path(backup), Path(target)
    if not backup.is_file():
        raise ee.EmuError("That backup is gone.")
    target.parent.mkdir(parents=True, exist_ok=True)
    kept = None
    if target.exists():
        kept = backup.parent / (time.strftime("%Y%m%d-%H%M%S") + "__" + target.name + ".replaced")
        shutil.copy2(target, kept)
    shutil.copy2(backup, target)
    return kept


def delete_backup(backup):
    try:
        Path(backup).unlink()
        return True
    except OSError:
        return False


# ============================================================ IGDB covers (the person's own free Twitch keys)
IGDB_TOKEN_URL = "https://id.twitch.tv/oauth2/token"
IGDB_GAMES_URL = "https://api.igdb.com/v4/games"
IGDB_IMAGE_URL = "https://images.igdb.com/igdb/image/upload/t_cover_big/{id}.jpg"
_token = {"value": "", "until": 0.0, "for": ""}


def igdb_keys():
    cfg = load_config()
    return str(cfg.get("igdb_client_id", "") or "").strip(), str(cfg.get("igdb_client_secret", "") or "").strip()


def _http_default(method, url, **kw):
    import requests
    return requests.request(method, url, timeout=12, **kw)


def igdb_token(client_id, secret, http=None, clock=time.time):
    http = http or _http_default
    if _token["value"] and _token["for"] == client_id and clock() < _token["until"]:
        return _token["value"]
    r = http("POST", IGDB_TOKEN_URL, params={"client_id": client_id, "client_secret": secret,
                                             "grant_type": "client_credentials"})
    if r.status_code != 200:
        raise ee.EmuError("IGDB did not accept the Client ID / secret.")
    data = r.json()
    _token.update(value=data.get("access_token", ""), until=clock() + float(data.get("expires_in", 0)) - 120, **{"for": client_id})
    if not _token["value"]:
        raise ee.EmuError("IGDB sent no access token.")
    return _token["value"]


def igdb_cover(title, client_id, secret, http=None):
    """The cover picture (bytes) IGDB has for a game title, or None. Raises EmuError for a key problem."""
    http = http or _http_default
    clean = re.sub(r'["\\]', " ", ee._TAGS_RE.sub("", str(title))).strip()      # no (USA) / [!] tags, no quotes
    if not clean:
        return None
    token = igdb_token(client_id, secret, http)
    r = http("POST", IGDB_GAMES_URL, headers={"Client-ID": client_id, "Authorization": f"Bearer {token}"},
             data=f'search "{clean}"; fields name,cover.image_id; limit 5;')
    if r.status_code in (401, 403):
        _token["value"] = ""
        raise ee.EmuError("IGDB did not accept the Client ID / secret.")
    if r.status_code != 200:
        return None
    best = None
    want = ee.art_name_key(clean)
    for rec in r.json() or []:
        image = (rec.get("cover") or {}).get("image_id")
        if not image:
            continue
        exact = ee.art_name_key(rec.get("name", "")) == want
        if best is None or (exact and not best[0]):
            best = (exact, image)
    if best is None:
        return None
    img = http("GET", IGDB_IMAGE_URL.format(id=best[1]))
    return img.content if img.status_code == 200 and img.content else None


def fetch_igdb_cover(key, title, http=None):
    """Download IGDB's cover into the art cache under `key` (same place as the other covers). None when the keys are
    not set, there is no cover or the service can't be reached. Never raises."""
    dest = ee.cached_art_path(key)
    if dest.is_file():
        return dest
    cid, secret = igdb_keys()
    if not cid or not secret:
        return None
    try:
        data = igdb_cover(title, cid, secret, http)
    except Exception:                                        # noqa: BLE001 - offline, wrong keys, odd answers
        return None
    if not data:
        return None
    try:
        ee.ART_FOLDER.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(dest)
    except OSError:
        return None
    return dest
