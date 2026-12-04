"""34: starting Minecraft from the Mod manager - loader versions, the game's files, Java, the loader, the account, the command line.
Everything on the network is replaced by a small fake world."""
import hashlib, io, json, os, sys, tempfile, threading, time, urllib.request, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from toolbox_app import mc_engine as mc, mc_launch as ml, modmgr_engine as me
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def sha(b): return hashlib.sha1(b).hexdigest()

# ================================================================== a fake world
FILES, JSON, CALLS = {}, {}, []
def serve_json(url, obj): JSON[url] = obj
def fake_fetch(url, timeout=30):
    CALLS.append(url)
    if url in FILES: return FILES[url]
    if url in JSON: return json.dumps(JSON[url]).encode()
    raise me.ModError("404 " + url)
def fake_download(url, dest, progress=None, stop=None):
    CALLS.append(url)
    data = fake_fetch(url)
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    Path(dest).write_bytes(data)
    return Path(dest)
me.fetch, me.download = fake_fetch, fake_download

def jar(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items(): z.writestr(n, d)
    return b.getvalue()

LIB1, LIBW, NAT = b"logging-jar", b"lwjgl-windows-only", jar({"lwjgl.dll": "dll", "META-INF/MANIFEST.MF": "x", "skip.txt": "no"})
CLIENT = b"client-jar-bytes"
ASSET_A, ASSET_B = b"sound-a", b"lang-b"
IDX = {"objects": {"minecraft/sounds/a.ogg": {"hash": sha(ASSET_A), "size": len(ASSET_A)}, "minecraft/lang/b.json": {"hash": sha(ASSET_B), "size": len(ASSET_B)}}}
IDX_B = json.dumps(IDX).encode()
LOGCFG = b"<Configuration/>"
V = {"id": "1.20.1", "type": "release", "mainClass": "net.minecraft.client.main.Main",
     "javaVersion": {"component": "java-runtime-gamma", "majorVersion": 17},
     "assetIndex": {"id": "8", "url": "https://p.test/idx8.json", "sha1": sha(IDX_B), "size": len(IDX_B)},
     "downloads": {"client": {"url": "https://p.test/client.jar", "sha1": sha(CLIENT), "size": len(CLIENT)}},
     "logging": {"client": {"argument": "-Dlog4j.configurationFile=${path}", "file": {"id": "client-1.12.xml", "url": "https://p.test/log.xml", "sha1": sha(LOGCFG), "size": len(LOGCFG)}}},
     "libraries": [
         {"name": "com.mojang:logging:1.1.1", "downloads": {"artifact": {"path": "com/mojang/logging/1.1.1/logging-1.1.1.jar", "url": "https://p.test/logging.jar", "sha1": sha(LIB1), "size": len(LIB1)}}},
         {"name": "org.lwjgl:lwjgl:3.3.1:natives-windows", "rules": [{"action": "allow", "os": {"name": "windows"}}],
          "downloads": {"artifact": {"path": "org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1-natives-windows.jar", "url": "https://p.test/lwjglw.jar", "sha1": sha(LIBW), "size": len(LIBW)}}},
         {"name": "org.old:native-lib:1.0", "natives": {"linux": "natives-linux", "windows": "natives-windows"}, "extract": {"exclude": ["skip"]},
          "downloads": {"classifiers": {"natives-linux": {"path": "org/old/native-lib/1.0/native-lib-1.0-natives-linux.jar", "url": "https://p.test/nat.jar", "sha1": sha(NAT), "size": len(NAT)},
                                        "natives-windows": {"path": "org/old/native-lib/1.0/native-lib-1.0-natives-windows.jar", "url": "https://p.test/nat.jar", "sha1": sha(NAT), "size": len(NAT)}}}}],
     "arguments": {"game": ["--username", "${auth_player_name}", "--version", "${version_name}", "--gameDir", "${game_directory}", "--assetsDir", "${assets_root}",
                            "--assetIndex", "${assets_index_name}", "--uuid", "${auth_uuid}", "--accessToken", "${auth_access_token}", "--userType", "${user_type}",
                            {"rules": [{"action": "allow", "features": {"is_demo_user": True}}], "value": "--demo"},
                            {"rules": [{"action": "allow", "features": {"has_custom_resolution": True}}], "value": ["--width", "${resolution_width}"]}],
                   "jvm": [{"rules": [{"action": "allow", "os": {"name": "osx"}}], "value": ["-XstartOnFirstThread"]},
                           "-Djava.library.path=${natives_directory}", "-Dminecraft.launcher.brand=${launcher_name}", "-cp", "${classpath}"]}}
serve_json(ml.MANIFEST, {"versions": [{"id": "1.20.1", "url": "https://p.test/1.20.1.json", "sha1": sha(json.dumps(V).encode())}]})
FILES["https://p.test/1.20.1.json"] = json.dumps(V).encode()
FILES.update({"https://p.test/logging.jar": LIB1, "https://p.test/lwjglw.jar": LIBW, "https://p.test/nat.jar": NAT, "https://p.test/client.jar": CLIENT,
              "https://p.test/idx8.json": IDX_B, "https://p.test/log.xml": LOGCFG,
              f"{ml.ASSET_URL}{sha(ASSET_A)[:2]}/{sha(ASSET_A)}": ASSET_A, f"{ml.ASSET_URL}{sha(ASSET_B)[:2]}/{sha(ASSET_B)}": ASSET_B})
JAVA_BIN = b"#!/bin/sh\necho fake java\n"
serve_json(ml.RUNTIME_ALL, {ml.runtime_platform(): {"java-runtime-gamma": [{"manifest": {"url": "https://p.test/rt.json"}}]}})
serve_json("https://p.test/rt.json", {"files": {"bin": {"type": "directory"}, "bin/java": {"type": "file", "executable": True, "downloads": {"raw": {"url": "https://p.test/java", "sha1": sha(JAVA_BIN), "size": len(JAVA_BIN)}}},
                                                 "bin/java.exe": {"type": "file", "downloads": {"raw": {"url": "https://p.test/java", "sha1": sha(JAVA_BIN), "size": len(JAVA_BIN)}}}}})
FILES["https://p.test/java"] = JAVA_BIN
# the loaders
serve_json(f"{ml.FABRIC_META}/versions/loader", [{"version": "0.16.0", "stable": True}, {"version": "0.16.1", "stable": False}, {"version": "0.15.11", "stable": True}, {"version": "0.9.3", "stable": True}])
FAB = {"id": "fabric-loader-0.15.11-1.20.1", "inheritsFrom": "1.20.1", "mainClass": "net.fabricmc.loader.impl.launch.knot.KnotClient",
       "arguments": {"game": [], "jvm": ["-DFabricMcEmu= net.minecraft.client.main.Main"]},
       "libraries": [{"name": "net.fabricmc:fabric-loader:0.15.11", "url": "https://maven.fabricmc.net/"}, {"name": "com.mojang:logging:1.2.0", "url": "https://maven.fabricmc.net/"}]}
serve_json(f"{ml.FABRIC_META}/versions/loader/1.20.1/0.15.11/profile/json", FAB)
FILES["https://maven.fabricmc.net/net/fabricmc/fabric-loader/0.15.11/fabric-loader-0.15.11.jar"] = b"fabric-loader"
FILES["https://maven.fabricmc.net/com/mojang/logging/1.2.0/logging-1.2.0.jar"] = b"newer-logging"
serve_json(f"{ml.QUILT_META}/versions/loader", [{"version": "0.27.0-beta.1"}, {"version": "0.26.4"}, {"version": "0.26.0"}])
FILES[ml.FORGE_MAVEN + "maven-metadata.xml"] = b"<metadata><versioning><versions><version>1.19.4-45.3.0</version><version>1.20.1-47.1.0</version><version>1.20.1-47.3.0</version><version>1.20.1-47.10.0</version><version>1.20.1-47.4.0-beta</version><version>1.20.2-48.1.0</version></versions></versioning></metadata>"
serve_json(ml.NEO_VERSIONS, {"isSnapshot": False, "versions": ["20.4.100", "21.0.5", "21.1.2", "21.1.77", "21.1.78-beta", "21.4.5"]})

# ================================================================== versions of a loader
check("fabric: stable ones, newest first", ml.loader_versions("fabric", "1.20.1") == ["0.16.0", "0.15.11", "0.9.3"], ml.loader_versions("fabric", "1.20.1"))
check("quilt: the newest stable first", ml.loader_versions("quilt", "1.20.1") == ["0.26.4", "0.26.0"], ml.loader_versions("quilt", "1.20.1"))
check("forge: only this Minecraft, numbers sorted as numbers", ml.loader_versions("forge", "1.20.1") == ["47.10.0", "47.3.0", "47.1.0"], ml.loader_versions("forge", "1.20.1"))
check("forge for another version", ml.loader_versions("forge", "1.19.4") == ["45.3.0"])
check("neoforge: matched to the Minecraft version", ml.loader_versions("neoforge", "1.21.1") == ["21.1.77", "21.1.2"] and ml.loader_versions("neoforge", "1.21") == ["21.0.5"] and ml.loader_versions("neoforge", "1.20.4") == ["20.4.100"])
try: ml.loader_versions("forge", "1.8.9"); check("no version for a Minecraft is an error with words", False)
except me.ModError as e: check("no version for a Minecraft is an error with words", "no Forge for Minecraft 1.8.9" in str(e), str(e))
try: ml.loader_versions("nothing", "1.20.1"); check("an unknown loader is refused", False)
except me.ModError: check("an unknown loader is refused", True)
check("neoforge_mc", [ml.neoforge_mc(v) for v in ("21.1.77", "21.0.5", "20.4.0", "26.3.0.119", "21.11.3")] == ["1.21.1", "1.21", "1.20.4", "26.3", "1.21.11"])
check("version ids", ml.version_id("fabric", "1.20.1", "0.15.11") == "fabric-loader-0.15.11-1.20.1" and ml.version_id("forge", "1.20.1", "47.3.0") == "1.20.1-forge-47.3.0"
      and ml.version_id("neoforge", "", "21.1.77") == "neoforge-21.1.77" and ml.version_id("quilt", "1.20.1", "0.26.4") == "quilt-loader-0.26.4-1.20.1")
check("installer addresses", ml.installer_url("forge", "1.20.1", "47.3.0").endswith("/1.20.1-47.3.0/forge-1.20.1-47.3.0-installer.jar")
      and ml.installer_url("neoforge", "1.21.1", "21.1.77").endswith("/21.1.77/neoforge-21.1.77-installer.jar"))

# ================================================================== rules, names
E_WIN = {"os": "windows", "is32": False, "arm": False, "osver": "10.0.19045"}
E_LIN = {"os": "linux", "is32": False, "arm": False, "osver": "6.1"}
check("no rules = yes", ml.rules_ok(None, E_WIN) and ml.rules_ok([], E_WIN))
check("an os rule", ml.rules_ok([{"action": "allow", "os": {"name": "windows"}}], E_WIN) and not ml.rules_ok([{"action": "allow", "os": {"name": "windows"}}], E_LIN))
check("allow everything, disallow one os", ml.rules_ok([{"action": "allow"}, {"action": "disallow", "os": {"name": "osx"}}], E_WIN) and not ml.rules_ok([{"action": "allow"}, {"action": "disallow", "os": {"name": "windows"}}], E_WIN))
check("a feature that is off does not fit", not ml.rules_ok([{"action": "allow", "features": {"is_demo_user": True}}], E_WIN) and ml.rules_ok([{"action": "allow", "features": {"is_demo_user": True}}], E_WIN, {"is_demo_user": True}))
check("an os version rule", ml.rules_ok([{"action": "allow", "os": {"name": "windows", "version": "^10\\."}}], E_WIN) and not ml.rules_ok([{"action": "allow", "os": {"name": "windows", "version": "^6\\."}}], E_WIN))
check("32 bit", ml.rules_ok([{"action": "allow", "os": {"arch": "x86"}}], dict(E_WIN, is32=True)) and not ml.rules_ok([{"action": "allow", "os": {"arch": "x86"}}], E_WIN))
check("maven_path", ml.maven_path("net.fabricmc:fabric-loader:0.15.11") == "net/fabricmc/fabric-loader/0.15.11/fabric-loader-0.15.11.jar"
      and ml.maven_path("org.lwjgl:lwjgl:3.3.1:natives-windows") == "org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1-natives-windows.jar"
      and ml.maven_path("a.b:c:1@zip") == "a/b/c/1/c-1.zip")
try: ml.maven_path("broken"); check("a broken library name is refused", False)
except me.ModError: check("a broken library name is refused", True)
check("platform key", ml.runtime_platform(E_WIN) == "windows-x64" and ml.runtime_platform(dict(E_WIN, arm=True)) == "windows-arm64" and ml.runtime_platform(E_LIN) == "linux")

# ================================================================== the account names
check("offline uuid is Minecraft's own (version 3, from OfflinePlayer:<name>)", ml.offline_uuid("Notch") == "b50ad385829d3141a2167e7d7539ba7f", ml.offline_uuid("Notch"))
check("player names are cleaned", ml.clean_player_name("Jo ey!! with a very long name") == "Joeywithaverylon" and ml.clean_player_name("") == "Player" and ml.clean_player_name("§§") == "Player")
check("offline account", ml.offline_account("Joey")["name"] == "Joey" and ml.offline_account("Joey")["online"] is False and ml.offline_account("Joey")["token"] == "0")
check("memory is kept in range", ml.clamp_memory("x") == 4096 and ml.clamp_memory(10) == 512 and ml.clamp_memory(8192) == 8192 and ml.clamp_memory(10**9) == 65536)

# ================================================================== getting everything ready (Fabric)
base = Path(tempfile.mkdtemp()) / "game"
saids, bars = [], []
ml_env = ml.env
ml.env = lambda: dict(E_LIN)                                       # (the fake world is a Linux one)
prep = ml.prepare(base, "fabric", "1.20.1", "0.15.11", say=saids.append, bar=bars.append)
vj = prep["version"]
check("the game version file is kept", (base / "versions" / "1.20.1" / "1.20.1.json").is_file())
check("the loader's version file is kept", (base / "versions" / "fabric-loader-0.15.11-1.20.1" / "fabric-loader-0.15.11-1.20.1.json").is_file())
check("merged: loader's main class, its id, the parent", vj["mainClass"].endswith("KnotClient") and vj["id"] == "fabric-loader-0.15.11-1.20.1" and vj["_parent"] == "1.20.1")
names = [l["name"] for l in vj["libraries"]]
check("merged: the loader's newer library replaces the game's", "com.mojang:logging:1.2.0" in names and "com.mojang:logging:1.1.1" not in names and "net.fabricmc:fabric-loader:0.15.11" in names, names)
check("the client jar is in place and right", (base / "versions" / "1.20.1" / "1.20.1.jar").read_bytes() == CLIENT)
check("libraries downloaded (the Windows-only one skipped on Linux)", (base / "libraries/net/fabricmc/fabric-loader/0.15.11/fabric-loader-0.15.11.jar").is_file()
      and not (base / "libraries/org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1-natives-windows.jar").exists())
check("old style natives are unpacked, minus META-INF and the excluded", (base / "versions/fabric-loader-0.15.11-1.20.1/natives/lwjgl.dll").is_file()
      and not (base / "versions/fabric-loader-0.15.11-1.20.1/natives/skip.txt").exists() and not (base / "versions/fabric-loader-0.15.11-1.20.1/natives/META-INF").exists())
check("assets downloaded by their hash", (base / "assets/objects" / sha(ASSET_A)[:2] / sha(ASSET_A)).read_bytes() == ASSET_A and (base / "assets/indexes/8.json").is_file())
check("Java comes from Mojang and is marked done", prep["java"].is_file() and (base / "runtime/java-runtime-gamma/.toolbox_ok").is_file() and os.access(prep["java"], os.X_OK))
check("the log settings are downloaded and named", prep["log_arg"].startswith("-Dlog4j.configurationFile=") and Path(prep["log_arg"].split("=", 1)[1]).read_bytes() == LOGCFG)
check("it said what it was doing and counted up", any("Downloading" in s for s in saids) and bars and bars[-1] == 100, (saids[-3:], bars[-3:]))
n0 = len(CALLS)
prep2 = ml.prepare(base, "fabric", "1.20.1", "0.15.11")
check("the second time nothing is asked of the network", CALLS[n0:] == [], CALLS[n0:])
serve_json(f"{ml.FABRIC_META}/versions/loader/1.20.1/0.16.0/profile/json", dict(FAB, id="fabric-loader-0.16.0-1.20.1"))
check("without a loader version the newest stable one is used", ml.prepare(base, "fabric", "1.20.1", "")["loader_version"] == "0.16.0")

acc = ml.offline_account("Joey")
inst = Path(tempfile.mkdtemp()) / "My Profile"
cmd = ml.build_command(base, vj, prep["java"], inst, acc, prep["classpath"], prep["assets_root"], prep["game_assets"], 6144, "-Dfoo=bar -XX:+UseG1GC", prep["log_arg"], E_LIN)
check("the command starts with Java, memory and the person's own arguments", cmd[0] == str(prep["java"]) and cmd[1] == "-Xmx6144M" and "-Dfoo=bar" in cmd and "-XX:+UseG1GC" in cmd, cmd[:6])
i = cmd.index("net.fabricmc.loader.impl.launch.knot.KnotClient")
check("main class sits between the Java arguments and the game's", "-cp" in cmd[:i] and "-XstartOnFirstThread" not in cmd and cmd[i + 1] == "--username" and cmd[i + 2] == "Joey")
cp = cmd[cmd.index("-cp") + 1].split(os.pathsep)
check("classpath: the libraries, then the game jar last", cp[-1].endswith("1.20.1.jar") and any(p.endswith("fabric-loader-0.15.11.jar") for p in cp) and len(cp) == len(set(cp)), cp)
check("the game folder is the profile folder", cmd[cmd.index("--gameDir") + 1] == str(inst))
check("the natives folder is named", any(a == f"-Djava.library.path={base / 'versions/fabric-loader-0.15.11-1.20.1/natives'}" for a in cmd))
check("ids and tokens are filled in, demo and window size are not", cmd[cmd.index("--uuid") + 1] == acc["uuid"] and cmd[cmd.index("--accessToken") + 1] == "0" and "--demo" not in cmd and "--width" not in cmd and cmd[cmd.index("--userType") + 1] == "legacy")
check("--version is the game's version, the assets are named", cmd[cmd.index("--version") + 1] == "1.20.1" and cmd[cmd.index("--assetIndex") + 1] == "8")
check("no placeholder is left", not any("${" in a for a in cmd), [a for a in cmd if "${" in a])
check("a Mac gets its extra argument", "-XstartOnFirstThread" in ml.build_command(base, vj, prep["java"], inst, acc, prep["classpath"], prep["assets_root"], prep["game_assets"], e=dict(E_LIN, os="osx")))
online = {"name": "Real", "uuid": "a" * 32, "token": "TOKEN", "type": "msa", "online": True}
c2 = ml.build_command(base, vj, prep["java"], inst, online, prep["classpath"], prep["assets_root"], prep["game_assets"], e=E_LIN)
check("a signed-in account passes its token", c2[c2.index("--accessToken") + 1] == "TOKEN" and c2[c2.index("--userType") + 1] == "msa")
# an old game (one string of arguments, no jvm list)
OLD = {"id": "1.7.10", "_parent": "1.7.10", "mainClass": "net.minecraft.client.main.Main", "minecraftArguments": "--username ${auth_player_name} --session ${auth_session} --gameDir ${game_directory}", "assetIndex": {"id": "1.7.10"}}
c3 = ml.build_command(base, OLD, "java", inst, acc, [], base / "assets", base / "assets", e=E_LIN)
check("an old version's argument string is split and filled", "--session" in c3 and c3[c3.index("--session") + 1].startswith("token:0:") and c3[c3.index("--gameDir") + 1] == str(inst) and "-Djava.library.path=" + str(base / "versions/1.7.10/natives") in c3 and "-cp" in c3)
# starting the process
started = []
class FakeProc:
    pid = 4242
ml.start_process(["echo", "hi"], inst, popen=lambda cmd, **kw: (started.append((cmd, kw)), FakeProc())[1])
check("the game starts in the profile folder and logs there", started[0][1]["cwd"] == str(inst) and (inst / "logs" / "toolbox_launch.log").parent.is_dir())

# ================================================================== a bad download is refused
BAD = Path(tempfile.mkdtemp()) / "bad.jar"
FILES["https://p.test/bad.jar"] = b"not what was promised"
try: ml.fetch_file("https://p.test/bad.jar", BAD, sha1="0" * 40); check("a file that fails its check is refused and removed", False)
except me.ModError as e: check("a file that fails its check is refused and removed", "check failed" in str(e) and not BAD.exists(), str(e))
try: ml.fetch_file("", Path(tempfile.mkdtemp()) / "x.jar"); check("nowhere to get a file from is an error", False)
except me.ModError: check("nowhere to get a file from is an error", True)

# ================================================================== Forge: the installer does the work
base2 = Path(tempfile.mkdtemp()) / "game"
FILES[ml.installer_url("forge", "1.20.1", "47.3.0")] = b"installer-jar"
ran = []
def fake_installer(cmd, cwd, timeout=0):
    ran.append(cmd)
    vid = "1.20.1-forge-47.3.0"
    (Path(cwd) / "versions" / vid).mkdir(parents=True, exist_ok=True)
    (Path(cwd) / "versions" / vid / f"{vid}.json").write_text(json.dumps({"id": vid, "inheritsFrom": "1.20.1", "mainClass": "cpw.mods.bootstraplauncher.BootstrapLauncher",
        "arguments": {"game": ["--launchTarget", "forgeclient"], "jvm": ["-DlibraryDirectory=${library_directory}", "-DignoreList=a,${version_name}.jar", "-p", "${library_directory}/x.jar${classpath_separator}${library_directory}/y.jar"]},
        "libraries": [{"name": "net.minecraftforge:forge:1.20.1-47.3.0:universal", "downloads": {"artifact": {"path": "net/minecraftforge/forge/1.20.1-47.3.0/forge-1.20.1-47.3.0-universal.jar", "url": "", "sha1": "", "size": 0}}}]}))
    (Path(cwd) / "libraries/net/minecraftforge/forge/1.20.1-47.3.0").mkdir(parents=True, exist_ok=True)
    (Path(cwd) / "libraries/net/minecraftforge/forge/1.20.1-47.3.0/forge-1.20.1-47.3.0-universal.jar").write_bytes(b"u")
    return 0, "done"
ml.run_installer = fake_installer
pf = ml.prepare(base2, "forge", "1.20.1", "47.3.0")
check("the installer was run with Java, its jar and the game folder", ran and ran[0][1:3] == ["-jar", str(base2 / "installers" / "forge-1.20.1-47.3.0-installer.jar")] and ran[0][3] == "--installClient" and ran[0][4] == str(base2), ran)
check("the installer needs a launcher_profiles.json: one is made", (base2 / "launcher_profiles.json").is_file())
check("the game's own jar is there before the installer runs", (base2 / "versions/1.20.1/1.20.1.jar").is_file())
cf = ml.build_command(base2, pf["version"], pf["java"], inst, acc, pf["classpath"], pf["assets_root"], pf["game_assets"], e=E_LIN)
check("Forge: main class, its arguments, placeholders filled", "cpw.mods.bootstraplauncher.BootstrapLauncher" in cf and f"-DlibraryDirectory={base2 / 'libraries'}" in cf and "-DignoreList=a,1.20.1.jar" in cf and not any("${" in a for a in cf), [a for a in cf if "${" in a or "ignoreList" in a])
check("Forge: its own library (no download address) is used from where the installer put it", any("forge-1.20.1-47.3.0-universal.jar" in p for p in cf[cf.index("-cp") + 1].split(os.pathsep)))
n1 = len(ran)
ml.prepare(base2, "forge", "1.20.1", "47.3.0")
check("the installer is not run twice", len(ran) == n1)
# NeoForge tries its own flag first, and the other when the installer does not know it
base3 = Path(tempfile.mkdtemp()) / "game"
FILES[ml.installer_url("neoforge", "1.21.1", "21.1.77")] = b"neo-installer"
flags = []
def neo_installer(cmd, cwd, timeout=0):
    flags.append(cmd[3])
    if cmd[3] == "--install-client": return 2, "Unrecognized option: --install-client"
    vid = "neoforge-21.1.77"
    (Path(cwd) / "versions" / vid).mkdir(parents=True, exist_ok=True)
    (Path(cwd) / "versions" / vid / f"{vid}.json").write_text(json.dumps({"id": vid, "inheritsFrom": "1.21.1", "mainClass": "x.Main", "libraries": []}))
    return 0, "ok"
ml.run_installer = neo_installer
V121 = dict(V, id="1.21.1")
serve_json(ml.MANIFEST, {"versions": [{"id": "1.20.1", "url": "https://p.test/1.20.1.json", "sha1": sha(json.dumps(V).encode())}, {"id": "1.21.1", "url": "https://p.test/1.21.1.json", "sha1": sha(json.dumps(V121).encode())}]})
FILES["https://p.test/1.21.1.json"] = json.dumps(V121).encode()
FILES["https://p.test/client.jar"] = CLIENT
pn = ml.prepare(base3, "neoforge", "1.21.1", "21.1.77")
check("NeoForge: the first flag is tried, then the other", flags == ["--install-client", "--installClient"] and pn["version"]["id"] == "neoforge-21.1.77", flags)
# an installer that fails says what it said
ml.run_installer = lambda cmd, cwd, timeout=0: (1, "Boom: something went wrong")
FILES[ml.installer_url("forge", "1.20.1", "47.1.0")] = b"i"
try: ml.prepare(Path(tempfile.mkdtemp()) / "g", "forge", "1.20.1", "47.1.0"); check("a failing installer is an error that says what it said", False)
except me.ModError as e: check("a failing installer is an error that says what it said", "did not finish" in str(e) and "Boom" in str(e), str(e))

# ================================================================== Java: fall back to the one on this PC
base4 = Path(tempfile.mkdtemp()) / "game"
JSON.pop(ml.RUNTIME_ALL)
fake_sys = Path(tempfile.mkdtemp()) / "java"
fake_sys.write_text("#!/bin/sh\necho 'openjdk version \"17.0.9\"' 1>&2\n"); fake_sys.chmod(0o755)
real_sys = ml.system_java
ml.system_java = lambda: fake_sys
check("java_major reads the version", ml.java_major(fake_sys) == 17)
j = ml.ensure_java(base4, V)
check("when Mojang's Java cannot be fetched a new enough Java of the PC is used", j == fake_sys)
fake_sys.write_text("#!/bin/sh\necho 'java version \"1.8.0_301\"' 1>&2\n")
try: ml.ensure_java(base4, V); check("one that is too old is not used", False)
except me.ModError as e: check("one that is too old is not used", "Java 17" in str(e), str(e))
ml.system_java = real_sys

# ================================================================== the Microsoft sign-in
ml.env = ml_env
log = []
def fake_http(url, payload=None, headers=None, form=False, timeout=30):
    log.append((url, payload, headers))
    if url == ml.MS_AUTH + "token":
        if payload.get("grant_type") == "authorization_code":
            return (200, {"access_token": "MSA1", "refresh_token": "R1", "expires_in": 3600}) if payload.get("code") == "CODE" and payload.get("code_verifier") else (400, {"error": "invalid_grant", "error_description": "bad code"})
        if payload.get("grant_type") == "refresh_token":
            return (200, {"access_token": "MSA2", "refresh_token": "R2", "expires_in": 3600}) if payload["refresh_token"] == "R1" else (400, {"error": "invalid_grant", "error_description": "expired"})
    if url == ml.XBL_URL:
        return 200, {"Token": "XBL", "DisplayClaims": {"xui": [{"uhs": "UHS"}]}}
    if url == ml.XSTS_URL:
        return (401, {"XErr": STATE["xerr"]}) if STATE["xerr"] else (200, {"Token": "XSTS", "DisplayClaims": {"xui": [{"uhs": "UHS"}]}})
    if url == ml.MC_LOGIN:
        return 200, {"access_token": "MCTOKEN", "expires_in": 86400}
    if url == ml.MC_PROFILE:
        return (404, {}) if STATE["notown"] else (200, {"id": "0123456789abcdef0123456789abcdef", "name": "Realname"})
    return 404, {}
STATE = {"xerr": 0, "notown": False}
ml.http = fake_http
acct = Path(tempfile.mkdtemp()) / "acc.json"
store = ml.AccountStore(acct)
def browser(url):
    import urllib.parse
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    CALLS.append(("auth", q))
    def go():
        time.sleep(.2)
        urllib.request.urlopen(q["redirect_uri"][0] + "/?code=CODE&state=" + q["state"][0], timeout=5).read()
    threading.Thread(target=go, daemon=True).start()
res = ml.MSLogin("my-app-id", open_url=browser, store=store).run(timeout=10)
authq = [c for c in CALLS if isinstance(c, tuple) and c[0] == "auth"][-1][1]
check("the sign-in page asks for the app, a localhost return address, PKCE and a state", authq["client_id"] == ["my-app-id"] and authq["redirect_uri"][0].startswith("http://localhost:") and authq["code_challenge_method"] == ["S256"] and authq["state"] and authq["scope"] == [ml.MS_SCOPE], authq)
check("the account is the Minecraft one", res["name"] == "Realname" and res["token"] == "MCTOKEN" and res["online"] and res["type"] == "msa" and res["uuid"] == "0123456789abcdef0123456789abcdef", res)
check("the chain: Microsoft token -> Xbox -> XSTS -> Minecraft -> profile", [u for u, _p, _h in log][-5:] == [ml.MS_AUTH + "token", ml.XBL_URL, ml.XSTS_URL, ml.MC_LOGIN, ml.MC_PROFILE])
xbl = next(p for u, p, h in log if u == ml.XBL_URL)
check("Xbox is asked with the Microsoft token", xbl["Properties"]["RpsTicket"] == "d=MSA1")
login = next(p for u, p, h in log if u == ml.MC_LOGIN)
check("Minecraft is asked with the Xbox tokens", login["identityToken"] == "XBL3.0 x=UHS;XSTS")
check("the account is kept", store.signed_in() and store.name() == "Realname" and acct.is_file())
a1 = store.account("my-app-id")
check("a good saved token is used as it is (nothing asked)", a1["token"] == "MCTOKEN" and a1["online"])
d = store.load(); d["expires"] = time.time() - 5; store.save(d)
n2 = len(log)
a2 = store.account("my-app-id")
check("an old token is renewed with the refresh token", a2["token"] == "MCTOKEN" and any(p and p.get("grant_type") == "refresh_token" for _u, p, _h in log[n2:]) and store.load()["refresh_token"] == "R2")
d = store.load(); d["expires"] = 0; store.save(d)
try: store.account(""); check("renewing without the app id says so", False)
except me.ModError as e: check("renewing without the app id says so", "app id" in str(e))
d = store.load(); d["refresh_token"] = "WRONG"; store.save(d)
try: store.account("my-app-id"); check("a refused refresh token is an error with words", False)
except me.ModError as e: check("a refused refresh token is an error with words", "did not accept" in str(e) and "expired" in str(e), str(e))
store.clear()
check("signing out forgets it", not store.signed_in() and not acct.exists())
STATE["xerr"] = 2148916233
try: ml.minecraft_login("t"); check("an Xbox problem is explained", False)
except me.ModError as e: check("an Xbox problem is explained", "no Xbox profile" in str(e), str(e))
STATE["xerr"] = 2148916238
try: ml.minecraft_login("t"); check("a child account is explained", False)
except me.ModError as e: check("a child account is explained", "family" in str(e).lower(), str(e))
STATE["xerr"] = 0; STATE["notown"] = True
try: ml.minecraft_login("t"); check("an account without the game is told so", False)
except me.ModError as e: check("an account without the game is told so", "does not own Minecraft" in str(e))
STATE["notown"] = False
try: ml.MSLogin("", open_url=browser).run(); check("no app id: asked for first", False)
except me.ModError as e: check("no app id: asked for first", "app id" in str(e))
# a wrong state (someone else's request) is refused
def bad_browser(url):
    import urllib.parse
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    threading.Thread(target=lambda: (time.sleep(.2), urllib.request.urlopen(q["redirect_uri"][0] + "/?code=CODE&state=WRONG", timeout=5).read()), daemon=True).start()
try: ml.MSLogin("my-app-id", open_url=bad_browser).run(timeout=10); check("a return with the wrong state is refused", False)
except me.ModError as e: check("a return with the wrong state is refused", "came back wrong" in str(e) or "refused" in str(e), str(e))
def denied_browser(url):
    import urllib.parse
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    threading.Thread(target=lambda: (time.sleep(.2), urllib.request.urlopen(q["redirect_uri"][0] + "/?error=access_denied&error_description=nope&state=" + q["state"][0], timeout=5).read()), daemon=True).start()
try: ml.MSLogin("my-app-id", open_url=denied_browser).run(timeout=10); check("a refusal in the browser is an error with its words", False)
except me.ModError as e: check("a refusal in the browser is an error with its words", "nope" in str(e), str(e))
try: ml.MSLogin("my-app-id", open_url=lambda u: None).run(timeout=1); check("no answer in time is an error", False)
except me.ModError as e: check("no answer in time is an error", "not finished in time" in str(e))

# ================================================================== profiles: the loader version
pbase = Path(tempfile.mkdtemp())
r = mc.create_profile(pbase, "Modded", "forge", "1.20.1", "47.3.0")
check("a profile remembers its loader version", mc.read_profile(r)["loader_version"] == "47.3.0" and mc.MCProfile(r).loader_version == "47.3.0" and "(47.3.0)" in mc.MCProfile(r).label())
r2 = mc.create_profile(pbase, "Plain", "fabric", "1.20.1")
check("and one without says nothing", "loader_version" not in mc.read_profile(r2) and mc.MCProfile(r2).label() == "Fabric 1.20.1")
mc.set_profile_values(r, loader_version="47.1.0", memory_mb=6000, java_args="-Dx=1")
p = mc.MCProfile(r)
check("it can go back to an older one and keeps the other settings", p.loader_version == "47.1.0" and p.memory_mb == 6000 and p.java_args == "-Dx=1" and p.name == "Modded")
mc.set_profile_values(r, java_args=None)
check("a value can be removed", mc.MCProfile(r).java_args == "" and mc.read_profile(r)["memory_mb"] == 6000)
print("FAILS", fails) if fails else print("ALL OK")
