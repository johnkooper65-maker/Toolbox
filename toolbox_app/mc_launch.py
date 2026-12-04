"""Starting Minecraft straight from the Mod manager (no other launcher needed), the way the CurseForge app does it.

No window code. Everything the game needs is kept in one shared folder (`base`: versions, libraries, assets, Java), and the
profile folder is the game's own folder, so worlds, config, resource packs, screenshots, logs and options all stay in the profile:

  <base>/versions/<id>/<id>.json      the game's and the loader's version files
  <base>/versions/<mc>/<mc>.jar       the game itself
  <base>/libraries, <base>/assets     what the game loads
  <base>/runtime/<component>          Java, the one Mojang ships for that game version
  <profile>/                          the game folder (mods, config, saves, ...)

Loaders: Fabric and Quilt come as a version file from their own servers; Forge and NeoForge are put in by their installer
(it needs Java, which is downloaded first). The signed-in account is a Microsoft one (needs a Microsoft app id, see MSLogin) or a
plain offline name. `me.fetch`, `me.download`, `http` and `run_installer` are module-level so tests can replace them."""
import base64
import hashlib
import json
import os
import platform
import re
import secrets
import shlex
import shutil
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from toolbox_app import mc_engine as mc
from toolbox_app import modmgr_engine as me
from toolbox_app.modmgr_engine import ModError

MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
RUNTIME_ALL = "https://launchermeta.mojang.com/v1/products/java-runtime/2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json"
ASSET_URL = "https://resources.download.minecraft.net/"
MC_LIBS = "https://libraries.minecraft.net/"
FABRIC_META = "https://meta.fabricmc.net/v2"
QUILT_META = "https://meta.quiltmc.org/v3"
FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge/"
NEO_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge/"
NEO_VERSIONS = "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge"
LAUNCHER_NAME = "Toolbox"
LAUNCHER_VERSION = "34"
DEFAULT_MEMORY_MB = 4096
MIN_MEMORY_MB, MAX_MEMORY_MB = 512, 65536
INSTALL_TIMEOUT = 40 * 60
NO_WINDOW = me.NO_WINDOW


# ================================================================== which version of a loader
def _key(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:8])


def neoforge_mc(v):
    """The Minecraft version a NeoForge version is for: 21.1.77 -> 1.21.1, 20.4.0 -> 1.20.4, 21.0.5 -> 1.21, 26.3.0.119 -> 26.3."""
    m = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", str(v))
    if not m:
        return ""
    a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if a >= 26:
        return f"{a}.{b}.{c}" if c else f"{a}.{b}"
    return f"1.{a}" if b == 0 else f"1.{a}.{b}"


def _newest_first(versions):
    out = sorted(set(versions), key=lambda v: (_key(v), "-" not in v), reverse=True)
    stable = [v for v in out if not re.search(r"(?i)beta|alpha|snapshot|rc|pre", v)]
    return stable or out


def loader_versions(loader, mc_version):
    """The versions of a loader that work with a Minecraft version, newest first. Raises ModError."""
    if loader == "fabric":
        data = me.get_json(f"{FABRIC_META}/versions/loader")
        rows = [d for d in data if isinstance(d, dict) and d.get("version")] if isinstance(data, list) else []
        vs = [d["version"] for d in rows if d.get("stable")] or [d["version"] for d in rows]
        out = sorted(set(vs), key=_key, reverse=True)
    elif loader == "quilt":
        data = me.get_json(f"{QUILT_META}/versions/loader")
        vs = [d["version"] for d in data if isinstance(d, dict) and d.get("version")] if isinstance(data, list) else []
        out = _newest_first(vs)
    elif loader == "forge":
        xml = me.fetch(FORGE_MAVEN + "maven-metadata.xml").decode("utf-8", "replace")
        pre = f"{mc_version}-"
        out = _newest_first(v[len(pre):] for v in re.findall(r"<version>([^<]+)</version>", xml) if v.startswith(pre))
    elif loader == "neoforge":
        data = me.get_json(NEO_VERSIONS)
        vs = [v for v in (data.get("versions") or []) if isinstance(v, str) and neoforge_mc(v) == mc_version] if isinstance(data, dict) else []
        out = _newest_first(vs)
    else:
        raise ModError("Pick a mod loader: Fabric, Forge, NeoForge or Quilt.")
    if not out:
        raise ModError(f"There is no {mc.loader_label(loader)} for Minecraft {mc_version} (yet).")
    return out


def version_id(loader, mc_version, lv):
    """The name of the loader's version file."""
    return {"fabric": f"fabric-loader-{lv}-{mc_version}", "quilt": f"quilt-loader-{lv}-{mc_version}",
            "forge": f"{mc_version}-forge-{lv}", "neoforge": f"neoforge-{lv}"}.get(loader, "")


def installer_url(loader, mc_version, lv):
    if loader == "forge":
        full = f"{mc_version}-{lv}"
        return f"{FORGE_MAVEN}{full}/forge-{full}-installer.jar"
    return f"{NEO_MAVEN}{lv}/neoforge-{lv}-installer.jar"


# ================================================================== this computer
def env():
    machine = platform.machine().lower()
    return {"os": "windows" if os.name == "nt" else ("osx" if platform.system() == "Darwin" else "linux"),
            "is32": struct.calcsize("P") == 4 or machine in ("i386", "i686", "x86"),
            "arm": machine in ("arm64", "aarch64"), "osver": platform.version()}


def rules_ok(rules, e=None, features=None):
    """Mojang's rules: the last rule that fits decides (allow / disallow); no rules means yes."""
    if not rules:
        return True
    e = e or env()
    features = features or {}
    allowed = False
    for r in rules:
        if not isinstance(r, dict):
            continue
        fits = True
        o = r.get("os")
        if isinstance(o, dict):
            if o.get("name") and o["name"] != e["os"]:
                fits = False
            if o.get("arch") and (o["arch"] == "x86") != e["is32"]:
                fits = False
            if o.get("version"):
                try:
                    if not re.search(o["version"], e.get("osver", "")):
                        fits = False
                except re.error:
                    fits = False
        for k, v in (r.get("features") or {}).items():
            if bool(features.get(k, False)) != bool(v):
                fits = False
        if fits:
            allowed = r.get("action") == "allow"
    return allowed


def maven_path(name):
    """group:artifact:version[:classifier][@ext] -> the path a Maven repository (and the libraries folder) uses."""
    ext = "jar"
    if "@" in name:
        name, ext = name.rsplit("@", 1)
    p = name.split(":")
    if len(p) < 3:
        raise ModError(f"The library name {name} is not one the Toolbox understands.")
    fn = f"{p[1]}-{p[2]}" + (f"-{p[3]}" if len(p) > 3 else "") + f".{ext}"
    return f"{p[0].replace('.', '/')}/{p[1]}/{p[2]}/{fn}"


def _lib_key(name):
    p = name.split("@")[0].split(":")
    return ":".join([p[0], p[1]] + ([p[3]] if len(p) > 3 else []))


# ================================================================== files
def sha1_of(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _have(dest, sha1, size):
    try:
        if not dest.is_file():
            return False
        if size and dest.stat().st_size == int(size):
            return True
        if sha1 and not size:
            return sha1_of(dest) == sha1
        return not sha1 and not size
    except OSError:
        return False


def fetch_file(url, dest, sha1="", size=0, progress=None):
    """Download a file unless the right one is already there; checks the SHA-1 when it is known."""
    dest = Path(dest)
    if _have(dest, sha1, size):
        return dest
    if not url:
        raise ModError(f"{dest.name} is missing and there is nowhere to get it from.")
    me.download(url, dest, progress)
    if sha1:
        try:
            ok = sha1_of(dest) == sha1
        except OSError:
            ok = False
        if not ok:
            try:
                dest.unlink()
            except OSError:
                pass
            raise ModError(f"{dest.name} did not download correctly (the check failed). Try again.")
    return dest


def download_all(jobs, say=None, label="files", stop=None, workers=8, bar=None):
    """jobs: [(url, dest, sha1, size)]. Downloads the missing ones in parallel; raises ModError for the first that fails."""
    todo = [j for j in jobs if not _have(Path(j[1]), j[2], j[3])]
    if not todo:
        return 0
    done = [0]
    lock = threading.Lock()

    def one(j):
        if stop and stop():
            raise ModError("Cancelled.")
        try:
            fetch_file(j[0], j[1], j[2], j[3])
        except ModError:
            raise
        except OSError as e:
            raise ModError(f"{Path(j[1]).name} could not be saved: {e}") from e
        with lock:
            done[0] += 1
            n = done[0]
        if say and (n % 25 == 0 or n == len(todo)):
            say(f"Downloading {label} ({n}/{len(todo)})...")
        if bar and len(todo):
            bar(n * 100 // len(todo))

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    return len(todo)


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path):
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


# ================================================================== the game's version files
def vanilla_json(base, mc_version, say=None):
    path = Path(base) / "versions" / mc_version / f"{mc_version}.json"
    d = read_json(path)
    if d and d.get("mainClass"):
        return d
    if say:
        say(f"Looking up Minecraft {mc_version}...")
    man = me.get_json(MANIFEST)
    entry = next((v for v in (man.get("versions") or []) if isinstance(v, dict) and v.get("id") == mc_version), None) if isinstance(man, dict) else None
    if not entry or not entry.get("url"):
        raise ModError(f"Minecraft {mc_version} is not in Mojang's list.")
    raw = me.fetch(entry["url"])
    if entry.get("sha1") and hashlib.sha1(raw).hexdigest() != entry["sha1"]:
        raise ModError("The version file of Minecraft did not download correctly. Try again.")
    try:
        d = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise ModError("Mojang's version file could not be read.") from None
    if not isinstance(d, dict) or not d.get("mainClass"):
        raise ModError("Mojang's version file could not be read.")
    write_json(path, d)
    return d


def merged_version(loader_data, vanilla):
    """The loader's version file on top of the game's own (inheritsFrom): one set of libraries, arguments and main class."""
    if not loader_data:
        out = dict(vanilla)
        out["_parent"] = vanilla["id"]
        return out
    out = dict(vanilla)
    out["id"] = loader_data.get("id") or vanilla["id"]
    out["_parent"] = vanilla["id"]
    out["mainClass"] = loader_data.get("mainClass") or vanilla["mainClass"]
    libs, seen = [], set()
    for lib in list(loader_data.get("libraries") or []) + list(vanilla.get("libraries") or []):
        if not isinstance(lib, dict) or not lib.get("name"):
            continue
        key = _lib_key(lib["name"])
        if key in seen:
            continue
        seen.add(key)
        libs.append(lib)
    out["libraries"] = libs
    va, la = vanilla.get("arguments"), loader_data.get("arguments")
    if va or la:
        va, la = va or {}, la or {}
        out["arguments"] = {"game": list(va.get("game") or []) + list(la.get("game") or []),
                            "jvm": list(va.get("jvm") or []) + list(la.get("jvm") or [])}
        out.pop("minecraftArguments", None)
        if loader_data.get("minecraftArguments") and not va:
            out["minecraftArguments"] = loader_data["minecraftArguments"]
    elif loader_data.get("minecraftArguments"):
        out["minecraftArguments"] = loader_data["minecraftArguments"]
    for k in ("javaVersion",):
        if loader_data.get(k):
            out[k] = loader_data[k]
    return out


def library_jobs(base, version, e=None):
    """(downloads, classpath files, native jars to unpack) for a merged version file."""
    base = Path(base)
    e = e or env()
    jobs, cp, natives = [], [], []
    for lib in version.get("libraries") or []:
        if not rules_ok(lib.get("rules"), e):
            continue
        dl = lib.get("downloads") or {}
        name = lib["name"]
        nat = lib.get("natives")
        if isinstance(nat, dict):
            key = nat.get(e["os"])
            if key:
                key = key.replace("${arch}", "32" if e["is32"] else "64")
                art = (dl.get("classifiers") or {}).get(key)
                if art:
                    path, url, sha1, size = art.get("path") or maven_path(f"{name}:{key}"), art.get("url", ""), art.get("sha1", ""), art.get("size", 0)
                else:
                    path = maven_path(f"{name}:{key}")
                    url, sha1, size = (lib.get("url") or MC_LIBS) + path, "", 0
                jobs.append((url, base / "libraries" / path, sha1, size))
                natives.append((base / "libraries" / path, (lib.get("extract") or {}).get("exclude") or []))
        art = dl.get("artifact")
        if isinstance(art, dict):
            path, url, sha1, size = art.get("path") or maven_path(name), art.get("url", ""), art.get("sha1", ""), art.get("size", 0)
        elif not dl and not isinstance(nat, dict):
            path = maven_path(name)
            url, sha1, size = (lib.get("url") or MC_LIBS) + path, lib.get("sha1", ""), lib.get("size", 0)
        else:
            continue
        dest = base / "libraries" / path
        jobs.append((url, dest, sha1, size))
        cp.append(dest)
    return jobs, cp, natives


def unpack_natives(natives, dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for jar, exclude in natives:
        try:
            with zipfile.ZipFile(jar) as z:
                for n in z.namelist():
                    if n.endswith("/") or any(n.startswith(x) for x in exclude) or n.startswith("META-INF"):
                        continue
                    target = (dest / n).resolve()
                    if dest.resolve() not in target.parents:
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(n) as src, open(target, "wb") as out:
                        shutil.copyfileobj(src, out)
        except (OSError, zipfile.BadZipFile) as ex:
            raise ModError(f"A game library ({Path(jar).name}) could not be unpacked: {ex}") from ex


def ensure_assets(base, version, say=None, stop=None, bar=None):
    """Download the sounds, languages and pictures the game asks for. Returns (assets root, the folder old versions read)."""
    base = Path(base)
    ai = version.get("assetIndex") or {}
    if not ai.get("id") or not ai.get("url"):
        raise ModError("This Minecraft version names no assets.")
    root = base / "assets"
    idx_path = fetch_file(ai["url"], root / "indexes" / f"{ai['id']}.json", ai.get("sha1", ""), ai.get("size", 0))
    idx = read_json(idx_path)
    if not idx or not isinstance(idx.get("objects"), dict):
        raise ModError("The asset list of Minecraft could not be read.")
    jobs = []
    for name, o in idx["objects"].items():
        h = str(o.get("hash", ""))
        if not re.fullmatch(r"[0-9a-f]{40}", h):
            continue
        jobs.append((f"{ASSET_URL}{h[:2]}/{h}", root / "objects" / h[:2] / h, h, int(o.get("size", 0))))
    download_all(jobs, say, "sounds and pictures", stop, bar=bar)
    game_assets = root
    if idx.get("virtual") or idx.get("map_to_resources"):
        game_assets = root / "virtual" / ai["id"]
        for name, o in idx["objects"].items():
            h = str(o.get("hash", ""))
            src = root / "objects" / h[:2] / h
            dst = (game_assets / name).resolve()
            if game_assets.resolve() in dst.parents and src.is_file() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
    return root, game_assets


def ensure_client_jar(base, version, say=None):
    d = version.get("downloads") or {}
    c = d.get("client") or {}
    mcv = version["_parent"]
    dest = Path(base) / "versions" / mcv / f"{mcv}.jar"
    if not c.get("url"):
        if dest.is_file():
            return dest
        raise ModError("The game file of this Minecraft version is not listed.")
    if not _have(dest, c.get("sha1", ""), c.get("size", 0)) and say:
        say(f"Downloading Minecraft {mcv}...")
    return fetch_file(c["url"], dest, c.get("sha1", ""), c.get("size", 0))


def ensure_logging(base, version, say=None):
    """The log settings Mojang ships for a version (they close the Log4Shell hole in the older ones). Returns a Java argument or ''."""
    cl = ((version.get("logging") or {}).get("client")) or {}
    f = cl.get("file") or {}
    if not f.get("url") or not cl.get("argument"):
        return ""
    dest = fetch_file(f["url"], Path(base) / "assets" / "log_configs" / (f.get("id") or "client-log.xml"), f.get("sha1", ""), f.get("size", 0))
    return cl["argument"].replace("${path}", str(dest))


# ================================================================== Java
def runtime_platform(e=None):
    e = e or env()
    if e["os"] == "windows":
        return "windows-arm64" if e["arm"] else ("windows-x86" if e["is32"] else "windows-x64")
    if e["os"] == "osx":
        return "mac-os-arm64" if e["arm"] else "mac-os"
    return "linux-i386" if e["is32"] else "linux"


def java_exe(root):
    root = Path(root)
    first = ("bin/java.exe", "bin/java") if os.name == "nt" else ("bin/java", "bin/java.exe")
    for rel in first + ("jre.bundle/Contents/Home/bin/java", "Contents/Home/bin/java"):
        p = root / rel
        if p.is_file():
            return p
    return None


def java_major(exe):
    """The major version of a java program (8, 17, 21...), or 0 when it cannot be told."""
    try:
        r = subprocess.run([str(exe), "-version"], capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
        m = re.search(r'version "(\d+)(?:\.(\d+))?', r.stderr + r.stdout)
        if not m:
            return 0
        return int(m.group(2) or 8) if m.group(1) == "1" else int(m.group(1))
    except (OSError, subprocess.SubprocessError):
        return 0


def system_java():
    cands = []
    jh = os.environ.get("JAVA_HOME")
    if jh:
        cands.append(Path(jh) / "bin" / ("java.exe" if os.name == "nt" else "java"))
    w = shutil.which("java")
    if w:
        cands.append(Path(w))
    return next((c for c in cands if c.is_file()), None)


def ensure_java(base, version, say=None, stop=None, bar=None):
    """The Java the game version asks for (the one Mojang ships, downloaded once). Falls back to the Java on this PC when the
    download is not possible and that one is new enough. Returns the path of the java program."""
    jv = version.get("javaVersion") or {"component": "jre-legacy", "majorVersion": 8}
    comp, need = str(jv.get("component") or "jre-legacy"), int(jv.get("majorVersion") or 8)
    root = Path(base) / "runtime" / re.sub(r"[^A-Za-z0-9._-]", "_", comp)
    exe = java_exe(root)
    if exe is not None and (root / ".toolbox_ok").is_file():
        return exe
    try:
        if say:
            say(f"Downloading Java {need} (once)...")
        allj = me.get_json(RUNTIME_ALL)
        entry = ((allj.get(runtime_platform()) or {}).get(comp) or [None])[0] if isinstance(allj, dict) else None
        if not entry:
            raise ModError("Mojang has no Java for this computer.")
        mf = me.get_json(entry["manifest"]["url"]).get("files") or {}
        jobs, execs, dirs = [], [], []
        for rel, f in mf.items():
            dest = (root / rel).resolve()
            if root.resolve() not in dest.parents:
                continue
            if f.get("type") == "directory":
                dirs.append(dest)
            elif f.get("type") == "file":
                raw = (f.get("downloads") or {}).get("raw") or {}
                jobs.append((raw.get("url", ""), dest, raw.get("sha1", ""), raw.get("size", 0)))
                if f.get("executable"):
                    execs.append(dest)
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
        download_all(jobs, say, f"Java {need}", stop, bar=bar)
        for p in execs:
            try:
                p.chmod(0o755)
            except OSError:
                pass
        exe = java_exe(root)
        if exe is None:
            raise ModError("The downloaded Java is not complete.")
        (root / ".toolbox_ok").write_text(str(need), encoding="utf-8")
        return exe
    except ModError as err:
        sysj = system_java()
        if sysj is not None and java_major(sysj) >= need:
            return sysj
        raise ModError(f"Java {need} could not be downloaded ({err}) and there is no usable Java on this PC.") from None


# ================================================================== the loader
def run_installer(cmd, cwd, timeout=INSTALL_TIMEOUT):
    """Run a loader installer. Returns (exit code, the end of its output)."""
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW,
                       stdin=subprocess.DEVNULL)
    return r.returncode, ((r.stdout or "") + (r.stderr or ""))[-1500:]


def _version_dirs(base):
    try:
        return {p.name for p in (Path(base) / "versions").iterdir() if p.is_dir()}
    except OSError:
        return set()


def ensure_loader(base, loader, mc_version, lv, java, say=None, stop=None):
    """Put the loader in. Returns its version file's content (None for no loader)."""
    base = Path(base)
    vid = version_id(loader, mc_version, lv)
    if not vid:
        raise ModError("Pick a mod loader: Fabric, Forge, NeoForge or Quilt.")
    done = read_json(base / "versions" / vid / f"{vid}.json")
    if done and done.get("mainClass"):
        return done
    if loader in ("fabric", "quilt"):
        if say:
            say(f"Getting {mc.loader_label(loader)} {lv}...")
        meta = FABRIC_META if loader == "fabric" else QUILT_META
        url = f"{meta}/versions/loader/{urllib.parse.quote(mc_version, safe='')}/{urllib.parse.quote(lv, safe='')}/profile/json"
        try:
            data = json.loads(me.fetch(url).decode("utf-8"))
        except ValueError:
            raise ModError(f"{mc.loader_label(loader)} answered with something unexpected.") from None
        if not isinstance(data, dict) or not data.get("mainClass"):
            raise ModError(f"{mc.loader_label(loader)} {lv} is not available for Minecraft {mc_version}.")
        write_json(base / "versions" / data.get("id", vid) / f"{data.get('id', vid)}.json", data)
        return data
    # Forge / NeoForge: their installer unpacks and patches everything itself
    jar = fetch_file(installer_url(loader, mc_version, lv), base / "installers" / f"{loader}-{mc_version}-{lv}-installer.jar")
    if not (base / "launcher_profiles.json").is_file():
        write_json(base / "launcher_profiles.json", {"profiles": {}, "version": 3})
    if say:
        say(f"Installing {mc.loader_label(loader)} {lv} (the first time takes a few minutes)...")
    before = _version_dirs(base)
    flags = ["--installClient", "--install-client"] if loader == "forge" else ["--install-client", "--installClient"]
    out = ""
    for flag in flags:
        if stop and stop():
            raise ModError("Cancelled.")
        try:
            rc, out = run_installer([str(java), "-jar", str(jar), flag, str(base)], base)
        except (OSError, subprocess.SubprocessError) as e:
            raise ModError(f"The {mc.loader_label(loader)} installer could not run: {e}") from e
        new = _version_dirs(base) - before
        if rc == 0 or new:
            break
    got = read_json(base / "versions" / vid / f"{vid}.json")
    if not got:
        for name in sorted(_version_dirs(base) - before - {mc_version}):
            got = read_json(base / "versions" / name / f"{name}.json")
            if got:
                break
    if not got or not got.get("mainClass"):
        tail = " ".join(out.split())[-300:]
        raise ModError(f"The {mc.loader_label(loader)} installer did not finish." + (f" It said: {tail}" if tail else ""))
    return got


# ================================================================== accounts
def offline_uuid(name):
    """The id Minecraft itself gives a player name on a server without sign-in (a version 3 UUID of OfflinePlayer:<name>)."""
    return uuid.UUID(bytes=hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest(), version=3).hex


def clean_player_name(name):
    return re.sub(r"[^A-Za-z0-9_]", "", str(name or ""))[:16] or "Player"


def offline_account(name):
    n = clean_player_name(name)
    return {"name": n, "uuid": offline_uuid(n), "token": "0", "type": "legacy", "online": False}


def default_http(url, payload=None, headers=None, form=False, timeout=30):
    """(status, parsed JSON) of a POST (payload given) or GET. Errors from the site (4xx) still give their JSON."""
    h = {"User-Agent": me.USER_AGENT, "Accept": "application/json"}
    h.update(headers or {})
    data = None
    if payload is not None:
        if form:
            data = urllib.parse.urlencode(payload).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(payload).encode()
            h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code, raw = r.status, r.read(4 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read(1024 * 1024)
    except (urllib.error.URLError, OSError) as e:
        raise ModError("Could not reach Microsoft or Minecraft. Check your internet connection.") from e
    try:
        return code, json.loads(raw.decode("utf-8", "replace") or "{}")
    except ValueError:
        return code, {}


http = default_http
MS_AUTH = "https://login.microsoftonline.com/consumers/oauth2/v2.0/"
XBL_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_LOGIN = "https://api.minecraftservices.com/authentication/login_with_xbox"
MC_PROFILE = "https://api.minecraftservices.com/minecraft/profile"
MS_SCOPE = "XboxLive.signin offline_access"
XERR = {2148916233: "This Microsoft account has no Xbox profile yet. Sign in once at minecraft.net or xbox.com to make one.",
        2148916235: "Xbox Live is not available in the country of this account.",
        2148916236: "This account needs adult verification on the Xbox page first.",
        2148916237: "This account needs adult verification on the Xbox page first.",
        2148916238: "This is a child account: an adult has to add it to a Microsoft family first."}


def _ms_token(client_id, **form):
    code, obj = http(MS_AUTH + "token", dict(form, client_id=client_id), form=True)
    if code != 200 or "access_token" not in obj:
        raise ModError("Microsoft did not accept the sign-in" + (f": {str(obj.get('error_description') or obj.get('error'))[:160]}" if obj else "."))
    return obj


def minecraft_login(ms_access):
    """A Microsoft access token -> Xbox Live -> XSTS -> Minecraft. Returns {"name","uuid","token","expires"}."""
    code, xbl = http(XBL_URL, {"Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com", "RpsTicket": "d=" + ms_access},
                               "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"})
    if code != 200 or not xbl.get("Token"):
        raise ModError("Xbox Live did not accept the sign-in.")
    uhs = ((xbl.get("DisplayClaims") or {}).get("xui") or [{}])[0].get("uhs", "")
    code, xsts = http(XSTS_URL, {"Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl["Token"]]},
                                 "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"})
    if code != 200 or not xsts.get("Token"):
        raise ModError(XERR.get(xsts.get("XErr"), "Xbox Live did not give access to Minecraft."))
    uhs = ((xsts.get("DisplayClaims") or {}).get("xui") or [{}])[0].get("uhs", uhs)
    code, m = http(MC_LOGIN, {"identityToken": f"XBL3.0 x={uhs};{xsts['Token']}"})
    if code != 200 or not m.get("access_token"):
        raise ModError("Minecraft did not accept the sign-in. The Microsoft app id may not be approved by Mojang yet.")
    token = m["access_token"]
    code, p = http(MC_PROFILE, headers={"Authorization": "Bearer " + token})
    if code == 404:
        raise ModError("This Microsoft account does not own Minecraft: Java Edition.")
    if code != 200 or not p.get("id") or not p.get("name"):
        raise ModError("Minecraft did not give the player profile.")
    return {"name": p["name"], "uuid": p["id"], "token": token, "expires": time.time() + int(m.get("expires_in") or 86000)}


class AccountStore:
    """The signed-in account, kept in a file of its own (refresh token + the Minecraft token)."""

    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        return read_json(self.path) or {}

    def save(self, data):
        write_json(self.path, data)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def clear(self):
        try:
            self.path.unlink()
        except OSError:
            pass

    def signed_in(self):
        return bool(self.load().get("refresh_token"))

    def name(self):
        return str(self.load().get("name") or "")

    def account(self, client_id):
        """The account to play with: the saved Minecraft token when it is still good, else a fresh one from the refresh token."""
        d = self.load()
        if not d.get("refresh_token"):
            raise ModError("Not signed in.")
        if d.get("token") and float(d.get("expires") or 0) > time.time() + 300:
            return {"name": d["name"], "uuid": d["uuid"], "token": d["token"], "type": "msa", "online": True}
        if not client_id:
            raise ModError("The Microsoft app id is missing (Play settings).")
        tok = _ms_token(client_id, grant_type="refresh_token", refresh_token=d["refresh_token"], scope=MS_SCOPE)
        mcl = minecraft_login(tok["access_token"])
        d.update({"refresh_token": tok.get("refresh_token") or d["refresh_token"], "name": mcl["name"], "uuid": mcl["uuid"],
                  "token": mcl["token"], "expires": mcl["expires"]})
        self.save(d)
        return {"name": d["name"], "uuid": d["uuid"], "token": d["token"], "type": "msa", "online": True}


class MSLogin:
    """Signing in with Microsoft in the person's own browser (where they are already signed in, with 2-step and all). The browser
    comes back to a small address on this PC (http://localhost:<port>), which hands the code to this object. It needs a Microsoft
    app id (an Azure 'public client' app with the redirect http://localhost and personal accounts allowed) that Mojang has approved
    for Minecraft sign-in; without that approval Minecraft refuses the login."""

    def __init__(self, client_id, open_url=None, store=None):
        self.client_id = client_id.strip()
        self.open_url = open_url
        self.store = store
        self.verifier = secrets.token_urlsafe(64)[:96]
        self.state = secrets.token_urlsafe(16)
        self.event = threading.Event()
        self.code, self.error = "", ""
        self.server = None
        self.port = 0

    def redirect(self):
        return f"http://localhost:{self.port}"

    def url(self):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).rstrip(b"=").decode()
        q = {"client_id": self.client_id, "response_type": "code", "redirect_uri": self.redirect(), "scope": MS_SCOPE,
             "code_challenge": challenge, "code_challenge_method": "S256", "state": self.state, "prompt": "select_account"}
        return MS_AUTH + "authorize?" + urllib.parse.urlencode(q)

    def listen(self):
        me_ = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if urllib.parse.urlparse(self.path).path != "/" or not (q.get("code") or q.get("error")):
                    self.send_response(404)
                    self.end_headers()
                    return
                ok = (q.get("state") or [""])[0] == me_.state
                if ok and q.get("code"):
                    me_.code = q["code"][0]
                else:
                    me_.error = "The sign-in was refused or came back wrong." if not ok else str((q.get("error_description") or q.get("error") or [""])[0])[:160]
                body = ("<html><body style='font-family:sans-serif;background:#1b1219;color:#eee;text-align:center;padding-top:15vh'>"
                        "<h2>" + ("Signed in." if me_.code else "Sign-in did not work.") + "</h2><p>You can close this tab and go back to the Toolbox.</p></body></html>").encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                me_.event.set()

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def run(self, timeout=300):
        """Open the browser and wait for it to come back. Returns the account; raises ModError."""
        if not self.client_id:
            raise ModError("Enter the Microsoft app id first.")
        self.listen()
        try:
            url = self.url()
            if self.open_url:
                self.open_url(url)
            if not self.event.wait(timeout):
                raise ModError("The sign-in was not finished in time.")
            if not self.code:
                raise ModError(self.error or "The sign-in did not work.")
            tok = _ms_token(self.client_id, grant_type="authorization_code", code=self.code, redirect_uri=self.redirect(),
                            code_verifier=self.verifier, scope=MS_SCOPE)
            acc = minecraft_login(tok["access_token"])
            if self.store is not None:
                self.store.save({"refresh_token": tok.get("refresh_token", ""), "name": acc["name"], "uuid": acc["uuid"],
                                 "token": acc["token"], "expires": acc["expires"]})
            return {"name": acc["name"], "uuid": acc["uuid"], "token": acc["token"], "type": "msa", "online": True}
        finally:
            srv, self.server = self.server, None
            if srv is not None:
                threading.Thread(target=srv.shutdown, daemon=True).start()
                try:
                    srv.server_close()
                except OSError:
                    pass


# ================================================================== the start command
def _expand(items, vars_, e, features=None):
    out = []
    for it in items or []:
        if isinstance(it, str):
            vals = [it]
        elif isinstance(it, dict):
            if not rules_ok(it.get("rules"), e, features):
                continue
            v = it.get("value")
            vals = [v] if isinstance(v, str) else [x for x in (v or []) if isinstance(x, str)]
        else:
            continue
        for v in vals:
            out.append(re.sub(r"\$\{([A-Za-z_]+)\}", lambda m: str(vars_.get(m.group(1), m.group(0))), v))
    return out


def clamp_memory(mb):
    try:
        return max(MIN_MEMORY_MB, min(MAX_MEMORY_MB, int(mb)))
    except (TypeError, ValueError):
        return DEFAULT_MEMORY_MB


def build_command(base, version, java, instance, account, classpath, assets_root, game_assets, memory_mb=DEFAULT_MEMORY_MB,
                  extra_java="", log_arg="", e=None):
    """The full command line that starts the game. `version` is the merged version file, `classpath` the library files."""
    e = e or env()
    base, instance = Path(base), Path(instance)
    natives = base / "versions" / version["id"] / "natives"
    jar = base / "versions" / version["_parent"] / f"{version['_parent']}.jar"
    cp = []
    for p in list(classpath) + [jar]:
        if str(p) not in cp:
            cp.append(str(p))
    vars_ = {"auth_player_name": account["name"], "version_name": version["_parent"], "game_directory": str(instance),
             "assets_root": str(assets_root), "assets_index_name": (version.get("assetIndex") or {}).get("id", ""),
             "auth_uuid": account["uuid"], "auth_access_token": account["token"], "clientid": "", "auth_xuid": "",
             "user_type": account.get("type", "legacy"), "version_type": version.get("type", "release"), "user_properties": "{}",
             "game_assets": str(game_assets), "auth_session": f"token:{account['token']}:{account['uuid']}",
             "natives_directory": str(natives), "launcher_name": LAUNCHER_NAME, "launcher_version": LAUNCHER_VERSION,
             "classpath": os.pathsep.join(cp), "library_directory": str(base / "libraries"), "classpath_separator": os.pathsep}
    args = version.get("arguments")
    if args:
        jvm = _expand(args.get("jvm"), vars_, e)
        game = _expand(args.get("game"), vars_, e)
    else:
        jvm = _expand(["-Djava.library.path=${natives_directory}", "-cp", "${classpath}"], vars_, e)
        game = [re.sub(r"\$\{([A-Za-z_]+)\}", lambda m: str(vars_.get(m.group(1), m.group(0))), a)
                for a in str(version.get("minecraftArguments") or "").split()]
    if "-cp" not in jvm and "-classpath" not in jvm:
        jvm += ["-cp", vars_["classpath"]]
    mem = clamp_memory(memory_mb)
    pre = [f"-Xmx{mem}M", "-Xms256M"]
    try:
        more = shlex.split(extra_java or "", posix=os.name != "nt")
    except ValueError:
        more = []
    return [str(java)] + pre + more + ([log_arg] if log_arg else []) + jvm + [version["mainClass"]] + game


def prepare(base, loader, mc_version, lv, say=None, stop=None, bar=None):
    """Everything the game needs, downloaded and put in (the first start takes a while, later ones are quick). Returns a dict
    for build_command: version, java, classpath, assets, loader_version."""
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    say = say or (lambda t: None)
    if not lv:
        lv = loader_versions(loader, mc_version)[0]
    vanilla = vanilla_json(base, mc_version, say)
    java = ensure_java(base, vanilla, say, stop, bar)
    ensure_client_jar(base, dict(vanilla, _parent=vanilla["id"]), say)
    loader_data = ensure_loader(base, loader, mc_version, lv, java, say, stop)
    version = merged_version(loader_data, vanilla)
    jobs, cp, natives = library_jobs(base, version)
    download_all(jobs, say, "game libraries", stop, bar=bar)
    if natives:
        unpack_natives(natives, base / "versions" / version["id"] / "natives")
    else:
        (base / "versions" / version["id"] / "natives").mkdir(parents=True, exist_ok=True)
    assets_root, game_assets = ensure_assets(base, version, say, stop, bar)
    log_arg = ensure_logging(base, version, say)
    return {"version": version, "java": java, "classpath": cp, "assets_root": assets_root, "game_assets": game_assets,
            "log_arg": log_arg, "loader_version": lv}


def start_process(cmd, instance, popen=None):
    """Start the game in the profile's folder; what it prints goes to <profile>/logs/toolbox_launch.log."""
    instance = Path(instance)
    log_dir = instance / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log = open(log_dir / "toolbox_launch.log", "w", encoding="utf-8", errors="replace")
    try:
        return (popen or subprocess.Popen)(cmd, cwd=str(instance), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=NO_WINDOW, close_fds=True)
    finally:
        log.close()
