"""Plugins: your own tools, added without touching Toolbox's files.

A plugin is a Python file plus a small manifest in the plugins folder (inside the data folder):

    plugins/my_tool.py        the tool: a class that extends toolbox_app.core.BaseTool
    plugins/my_tool.json      {"id": "my_tool", "name": "My tool", "short": "My tool", "desc": "What it does",
                               "icon": "tag", "colors": ["#7dd3fc", "#2563eb"], "version": "1.0", "author": "Me",
                               "class": "MyTool"}

Only "id" and "name" are needed. The tool gets its own tile in the menu. The file is not run until the person has said
yes to it once (the first-run warning shows the file's SHA-256 hash); a changed file asks again. Plugins run with the
same rights as Toolbox itself, so the warning says so.

A plugin can be shared as ONE file (`.tbxplugin`: the manifest and the code together); importing it puts the two files
into the plugins folder, still untrusted until it is opened and allowed.

Nothing here touches the screen: pluginui.py, the launcher, Settings and the tests use these functions."""
import hashlib
import json
import re
import shutil
import sys
import time
import traceback
import types
from pathlib import Path

from toolbox_app import core, system

EXT = ".tbxplugin"
FORMAT = 1
CONFIG_KEY = "plugins"
SETTING_ON = "plugins_enabled"              # the global switch (Settings > Content): off = no plugin tiles, nothing is run
ID_PREFIX = "plugin:"                       # the id of a plugin's tile: "plugin:<id>"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,38}$")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_PY = 1024 * 1024
MAX_JSON = 64 * 1024
MAX_SHARED = 2 * 1024 * 1024
REMOVED = "_removed"                        # removed plugins are moved in here, never deleted
DEFAULT_COLORS = ("#a3e635", "#3f6212")

RISK_TEXT = ("A plugin is a program. It runs with the same rights as Toolbox itself, so it can read and change your "
             "files and use your network. Only run plugins from people you trust, and only when you know what they "
             "are for.")


class PluginError(Exception):
    """A problem that is worth showing to the person as it is written."""


class Plugin:
    """What the manifest says, plus where the files are and the hash of what would be run."""

    def __init__(self, manifest, py_path, json_path):
        self.id = manifest["id"]
        self.name = manifest["name"]
        self.short = manifest["short"]
        self.desc = manifest["desc"]
        self.icon = manifest.get("icon")
        self.colors = tuple(manifest["colors"])
        self.version = manifest["version"]
        self.author = manifest["author"]
        self.class_name = manifest.get("class")
        self.keywords = manifest["keywords"]
        self.manifest = manifest
        self.py_path, self.json_path = Path(py_path), Path(json_path)

    @property
    def entry_id(self):
        return ID_PREFIX + self.id

    def digest(self):
        return hash_of(self.py_path.read_bytes(), self.manifest)


def hash_of(code_bytes, manifest):
    """SHA-256 over the code and the manifest (so changing either one asks the person again)."""
    h = hashlib.sha256()
    h.update(code_bytes)
    h.update(b"\0")
    h.update(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return h.hexdigest()


def short_hash(digest):
    return digest[:16]


# ------------------------------------------------------------------ the folder
def plugins_folder(create=True):
    folder = Path(core.DATA_DIR) / "plugins"
    if create:
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return folder


def enabled():
    return bool(system.get_setting(SETTING_ON, True))


# ------------------------------------------------------------------ manifests
def _text(d, key, default, limit):
    v = d.get(key, default)
    if v is None:
        return default
    if not isinstance(v, str):
        raise PluginError(f"\"{key}\" in the manifest has to be text.")
    return v.strip()[:limit] or default


def clean_manifest(d):
    """The manifest as it will be used (defaults filled in, limits applied); raises PluginError for what can't work."""
    if not isinstance(d, dict):
        raise PluginError("The manifest is not a JSON object ({ ... }).")
    pid = d.get("id")
    if not isinstance(pid, str) or not ID_RE.match(pid):
        raise PluginError("\"id\" is missing or not allowed: use 1 to 39 lowercase letters, digits, - or _ "
                          "(it has to start with a letter or a digit).")
    name = _text(d, "name", "", 40)
    if not name:
        raise PluginError("\"name\" is missing: it is the name under the tile.")
    colors = d.get("colors", DEFAULT_COLORS)
    if not (isinstance(colors, (list, tuple)) and len(colors) == 2 and all(isinstance(c, str) and HEX_RE.match(c) for c in colors)):
        raise PluginError("\"colors\" has to be two colours like [\"#7dd3fc\", \"#2563eb\"].")
    icon = d.get("icon")
    if icon is not None and not isinstance(icon, str):
        raise PluginError("\"icon\" has to be the name of one of Toolbox's built-in icons.")
    cls = d.get("class")
    if cls is not None and not (isinstance(cls, str) and re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,60}$", cls)):
        raise PluginError("\"class\" has to be the name of the tool's class in the file.")
    kw = d.get("keywords", "")
    if isinstance(kw, (list, tuple)):
        kw = " ".join(str(k) for k in kw)
    out = {"id": pid, "name": name, "short": _text(d, "short", name, 24), "desc": _text(d, "desc", "A plugin", 400),
           "colors": list(colors), "version": _text(d, "version", "1.0", 20), "author": _text(d, "author", "", 60),
           "keywords": str(kw)[:200]}
    if icon:
        out["icon"] = icon[:30]
    if cls:
        out["class"] = cls
    return out


def read_plugin(json_path):
    """The Plugin described by a manifest file (its .py file is the one next to it with the same name)."""
    json_path = Path(json_path)
    try:
        if json_path.stat().st_size > MAX_JSON:
            raise PluginError("The manifest is far too big.")
        raw = json.loads(json_path.read_text(encoding="utf-8-sig"))
    except PluginError:
        raise
    except (OSError, ValueError) as e:
        raise PluginError(f"The manifest could not be read: {e}") from None
    manifest = clean_manifest(raw)
    py = json_path.with_suffix(".py")
    if not py.is_file():
        raise PluginError(f"The tool's file {py.name} is missing next to the manifest.")
    if py.stat().st_size > MAX_PY:
        raise PluginError(f"{py.name} is far too big for a plugin.")
    return Plugin(manifest, py, json_path)


def discover(folder=None):
    """(plugins, problems): every plugin in the folder, and (file name, why) for the ones that can't be used."""
    folder = Path(folder) if folder else plugins_folder()
    plugins, problems, seen = [], [], set()
    try:
        files = sorted(p for p in folder.glob("*.json") if p.is_file())
    except OSError:
        return [], []
    for jp in files:
        try:
            p = read_plugin(jp)
        except PluginError as e:
            problems.append((jp.name, str(e)))
            continue
        if p.id in seen:
            problems.append((jp.name, f"Another plugin already uses the id \"{p.id}\"."))
            continue
        seen.add(p.id)
        plugins.append(p)
    return plugins, problems


# ------------------------------------------------------------------ trust
def _state():
    st = core.load_config().get(CONFIG_KEY)
    if not isinstance(st, dict):
        st = {}
    trusted = st.get("trusted")
    st["trusted"] = {k: v for k, v in trusted.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(trusted, dict) else {}
    return st


def is_trusted(plugin):
    try:
        return _state()["trusted"].get(plugin.id) == plugin.digest()
    except OSError:
        return False


def trust(plugin):
    st = _state()
    st["trusted"][plugin.id] = plugin.digest()
    core.save_config({CONFIG_KEY: st})


def untrust(pid):
    st = _state()
    st["trusted"].pop(pid, None)
    core.save_config({CONFIG_KEY: st})


def trusted_digest(plugin):
    """The hash the person allowed for this plugin (None if never)."""
    return _state()["trusted"].get(plugin.id)


def status(plugin):
    """'trusted' / 'new' (never allowed) / 'changed' (allowed once, the file is different now)."""
    st = _state()["trusted"]
    if plugin.id not in st:
        return "new"
    try:
        return "trusted" if st[plugin.id] == plugin.digest() else "changed"
    except OSError:
        return "changed"


# ------------------------------------------------------------------ menu entries
def entry_for(plugin, factory):
    """The menu entry (same fields as registry.TOOLS) for a plugin. `factory(plugin)` returns the tool's class/callable."""
    e = {"name": plugin.name, "short": plugin.short, "id": plugin.entry_id, "cls": factory(plugin), "desc": plugin.desc,
         "colors": plugin.colors, "plugin": True}
    if plugin.icon:
        e["icon"] = plugin.icon
    if plugin.keywords:
        e["keywords"] = plugin.keywords
    return e


def refresh(tools, factory, folder=None):
    """Put the plugins' entries into the `tools` list (in place; the earlier ones are replaced). Returns (plugins, problems)."""
    tools[:] = [e for e in tools if not e.get("plugin")]
    if not enabled():
        return [], []
    plugins, problems = discover(folder)
    taken = {e.get("id", e["name"]) for e in tools}
    for p in plugins:
        if p.entry_id in taken:
            continue
        tools.append(entry_for(p, factory))
    return plugins, problems


# ------------------------------------------------------------------ running one
def load_class(plugin, expected=None):
    """Import the plugin's file and return its tool class. Only call this after the person allowed the plugin.
    With `expected` (the hash that was allowed) the file is read once, checked against it, and that very text is run,
    so the file can't be swapped between the check and the run."""
    name = f"toolbox_plugin_{plugin.id.replace('-', '_')}"
    sys.modules.pop(name, None)
    try:
        raw = plugin.py_path.read_bytes()
    except OSError as e:
        raise PluginError(f"The plugin's file could not be read: {e}") from None
    if expected is not None and hash_of(raw, plugin.manifest) != expected:
        raise PluginError("The plugin's file has changed since you allowed it.")
    module = types.ModuleType(name)
    module.__file__ = str(plugin.py_path)
    sys.modules[name] = module
    try:
        exec(compile(raw, str(plugin.py_path), "exec"), module.__dict__)          # noqa: S102 - the person allowed this file
    except Exception:                                            # noqa: BLE001 - shown to the person, not a crash
        sys.modules.pop(name, None)
        raise PluginError("The plugin failed while loading:\n\n" + _short_trace()) from None
    wanted = plugin.class_name
    if wanted:
        cls = getattr(module, wanted, None)
        if cls is None:
            raise PluginError(f"The file has no class called {wanted}.")
    else:
        cls = None
        for obj in vars(module).values():
            if isinstance(obj, type) and issubclass(obj, core.BaseTool) and obj is not core.BaseTool and obj.__module__ == name:
                cls = obj
                break
        if cls is None:
            raise PluginError("The file has no tool in it: it needs a class that extends BaseTool "
                              "(or name the class in the manifest with \"class\").")
    if not (isinstance(cls, type) and issubclass(cls, core.BaseTool)):
        raise PluginError(f"{cls.__name__} has to extend BaseTool (from toolbox_app.core).")
    return cls


def _short_trace(limit=6):
    lines = traceback.format_exc().strip().splitlines()
    return "\n".join(lines[-limit:])


# ------------------------------------------------------------------ one-file sharing
def export_file(plugin, dst):
    """Write the plugin as a single .tbxplugin file (manifest and code together)."""
    code = plugin.py_path.read_text(encoding="utf-8")
    data = {"format": FORMAT, "toolbox_plugin": True, "manifest": plugin.manifest, "code": code}
    dst = Path(dst)
    if dst.suffix.lower() != EXT:
        dst = dst.with_suffix(EXT)
    dst.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return dst


def read_shared(path):
    """(manifest, code) from a .tbxplugin file, checked. Raises PluginError with a plain reason."""
    path = Path(path)
    try:
        if path.stat().st_size > MAX_SHARED:
            raise PluginError("That file is too big to be a plugin.")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except PluginError:
        raise
    except (OSError, ValueError):
        raise PluginError("That file is not a Toolbox plugin file.") from None
    if not (isinstance(data, dict) and data.get("toolbox_plugin") is True):
        raise PluginError("That file is not a Toolbox plugin file.")
    if data.get("format") != FORMAT:
        raise PluginError("That plugin file was made by a different version of Toolbox and can't be read.")
    code = data.get("code")
    if not isinstance(code, str) or not code.strip():
        raise PluginError("That plugin file has no code in it.")
    if len(code.encode("utf-8")) > MAX_PY:
        raise PluginError("The plugin's code is far too big.")
    return clean_manifest(data.get("manifest")), code


def import_file(path, folder=None, replace=False):
    """Put the plugin in a .tbxplugin file into the plugins folder. Returns the Plugin (not allowed to run yet)."""
    manifest, code = read_shared(path)
    folder = Path(folder) if folder else plugins_folder()
    folder.mkdir(parents=True, exist_ok=True)
    pid = manifest["id"]
    existing, _ = discover(folder)
    for p in existing:
        if p.id == pid and not replace:
            raise PluginError(f"A plugin with the id \"{pid}\" is already installed ({p.name}).")
    py, js = folder / f"{pid}.py", folder / f"{pid}.json"
    for old in existing:
        if old.id == pid:
            _move_away(old, folder)
    py.write_text(code, encoding="utf-8")
    js.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return read_plugin(js)


def _move_away(plugin, folder):
    gone = Path(folder) / REMOVED
    gone.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for f in (plugin.py_path, plugin.json_path):
        if f.exists():
            shutil.move(str(f), str(gone / f"{stamp}-{f.name}"))


def remove(plugin):
    """Take a plugin out of the menu: its files are moved into plugins/_removed (nothing is deleted) and it is forgotten."""
    _move_away(plugin, plugin.py_path.parent)
    untrust(plugin.id)
