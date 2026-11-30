"""Minecraft crash analyser: reads a crash report and/or latest.log and works out the likely cause.

Pure text in, findings out (no tkinter, no network), so it is easy to test.  It is a rule-based
detective, not magic: it recognises the usual suspects (out of memory, wrong Java, missing mod
dependencies, mixin clashes, graphics drivers, corrupt chunks...) and points at the mod(s) named in
the stack trace.
"""
import re
from pathlib import Path

JAVA_FOR_CLASS = {44 + n: n for n in range(1, 9)}                 # 45 -> Java 1 ... 52 -> Java 8
JAVA_FOR_CLASS.update({55: 11, 56: 12, 57: 13, 58: 14, 59: 15, 60: 16, 61: 17, 62: 18, 63: 19, 64: 20,
                       65: 21, 66: 22, 67: 23, 68: 24, 69: 25, 70: 26})

# stack-frame package prefixes that are never "the mod that did it"
GENERIC_PREFIXES = (
    "java.", "javax.", "jdk.", "sun.", "com.sun.", "net.minecraft.", "com.mojang.", "net.minecraftforge.",
    "net.neoforged.", "net.fabricmc.", "org.quiltmc.", "org.spongepowered.", "cpw.mods.", "io.netty.",
    "org.lwjgl.", "com.google.", "it.unimi.", "org.apache.", "org.slf4j.", "org.objectweb.", "com.electronwill.",
    "oshi.", "org.joml.", "org.jetbrains.", "kotlin.", "org.lwjgl", "org.codehaus.", "com.ibm.", "org.xml.",
    "org.w3c.", "com.github.benmanes.", "org.openjdk.", "net.fabricmc",
)

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


class Finding:
    def __init__(self, key, title, why, fixes=None, evidence="", score=50, severity="medium", mods=None):
        self.key = key
        self.title = title
        self.why = why
        self.fixes = list(fixes or [])
        self.evidence = evidence
        self.score = score
        self.severity = severity
        self.mods = list(mods or [])

    def __repr__(self):
        return f"Finding({self.key!r}, score={self.score})"


class Report:
    def __init__(self):
        self.facts = {}
        self.findings = []
        self.suspects = []          # [(mod name or id, hits)]
        self.sources = []           # which inputs were used: "crash report", "latest.log"
        self.notes = []

    @property
    def top(self):
        return self.findings[0] if self.findings else None

    def to_text(self):
        out = []
        top = self.top
        if top:
            out.append(f"MOST LIKELY CAUSE: {top.title}")
        else:
            out.append("I couldn't pin down a clear cause.")
        out.append("")
        if self.facts:
            out.append("What I could see")
            for k, v in self.facts.items():
                out.append(f"  {k}: {v}")
            out.append("")
        if self.suspects:
            out.append("Mods named in the error: " + ", ".join(f"{n} (x{c})" if c > 1 else n
                                                                for n, c in self.suspects[:8]))
            out.append("")
        for i, f in enumerate(self.findings, 1):
            out.append(f"{i}. {f.title}  [{f.severity}]")
            out.append(f"   {f.why}")
            for fx in f.fixes:
                out.append(f"   - {fx}")
            if f.evidence:
                out.append(f"   Seen in the file: {f.evidence}")
            out.append("")
        for n in self.notes:
            out.append(n)
        return "\n".join(out).rstrip() + "\n"


# --------------------------------------------------------------------------- reading files
def read_text(path, limit=6_000_000):
    """Read a log/crash file (plain text or .gz). Very big logs keep the first and last parts."""
    p = Path(path)
    if p.suffix.lower() == ".gz":
        import gzip
        with gzip.open(p, "rb") as fh:
            raw = fh.read(limit * 2)
    else:
        with open(p, "rb") as fh:
            raw = fh.read(limit * 2)
    text = raw.decode("utf-8", errors="replace")
    if len(text) > limit:
        text = text[:limit // 3] + "\n...\n" + text[-(limit * 2 // 3):]
    return text


def looks_like_crash_report(text):
    return "Minecraft Crash Report" in text[:2000] or "---- Minecraft Crash Report ----" in text


def looks_like_hs_err(text):
    return "A fatal error has been detected by the Java Runtime Environment" in text[:3000]


def find_minecraft_dirs():
    """Likely game folders on this PC (the default .minecraft plus a couple of launcher homes)."""
    import os
    cands = []
    appdata = os.environ.get("APPDATA")
    home = Path.home()
    if appdata:
        cands.append(Path(appdata) / ".minecraft")
    cands.append(home / ".minecraft")
    cands.append(home / "AppData" / "Roaming" / ".minecraft")
    seen, out = set(), []
    for c in cands:
        if str(c) not in seen and c.is_dir():
            seen.add(str(c))
            out.append(c)
    return out


def newest_files(mc_dir):
    """(latest_log, newest_crash_report) in a game folder; either can be None."""
    mc_dir = Path(mc_dir)
    log = mc_dir / "logs" / "latest.log"
    crashes = sorted((mc_dir / "crash-reports").glob("crash-*.txt"), key=lambda p: p.stat().st_mtime,
                     reverse=True) if (mc_dir / "crash-reports").is_dir() else []
    return (log if log.is_file() else None), (crashes[0] if crashes else None)


# --------------------------------------------------------------------------- facts
def _first(rx, text, flags=0):
    m = re.search(rx, text, flags)
    return m.group(1).strip() if m else ""


def extract_facts(text):
    facts = {}
    desc = _first(r"^Description:\s*(.+)$", text, re.M)
    if desc:
        facts["What it was doing"] = desc
    mcv = _first(r"Minecraft Version:\s*([\w.\-+ ]+)", text) or _first(r"Minecraft\s+([0-9]+\.[0-9]+(?:\.[0-9]+)?)\b", text)
    if mcv:
        facts["Minecraft"] = mcv
    loader = ""
    low = text.lower()
    if "neoforge" in low:
        loader = "NeoForge " + _first(r"neoforge[ :\-_]+([0-9][\w.\-+]*)", text, re.I)
    elif "quilt loader" in low or "quilt-loader" in low:
        loader = "Quilt"
    elif "fabric" in low and ("fabricloader" in low or "fabric loader" in low or "net.fabricmc.loader" in low
                              or "fabric mods:" in low):
        loader = "Fabric " + _first(r"fabricloader[ :\-_]+([0-9][\w.\-+]*)", text, re.I)
    elif "forge" in low and ("minecraftforge" in low or "forge mod loader" in low or "fml" in low
                             or "forge mods:" in low or "net.minecraftforge" in low):
        loader = "Forge " + _first(r"(?:forge|minecraftforge)[ :\-_]+(4[0-9]\.[\w.\-+]*|3[0-9]\.[\w.\-+]*)", text, re.I)
    if loader:
        facts["Mod loader"] = loader.strip()
    java = _first(r"Java Version:\s*(.+)$", text, re.M) or _first(r"Java is\s+(.+?),", text)
    if java:
        facts["Java"] = java[:80]
    mem = _first(r"Memory:\s*(.+)$", text, re.M)
    if mem:
        facts["Memory (bytes)"] = mem[:90]
    maxmem = _first(r"-Xmx(\d+[GgMm])", text)
    if maxmem:
        facts["Max memory flag"] = "-Xmx" + maxmem
    gpu = _first(r"GL Caps:.*?\n?", text) and _first(r"(?:Graphics card #0 name|GPU #0 name|GL_RENDERER)[: ]+(.+)$", text, re.M)
    if gpu:
        facts["Graphics"] = gpu[:80]
    osn = _first(r"Operating System:\s*(.+)$", text, re.M)
    if osn:
        facts["System"] = osn[:80]
    when = _first(r"^Time:\s*(.+)$", text, re.M)
    if when:
        facts["When"] = when
    return facts


_MODLIST_PATTERNS = [
    # Fabric:  "\t\tsodium: Sodium 0.5.3+mc1.20.4"
    re.compile(r"^\s*([a-z][a-z0-9_\-]{1,63}):\s+([^\n]+?)\s+([0-9][^\s]*)\s*$", re.M),
]


def parse_mod_list(text):
    """{modid: display name} from Fabric 'Fabric Mods:' blocks and Forge '|State|ID|Version|' tables."""
    mods = {}
    m = re.search(r"Fabric Mods:\s*\n((?:[ \t]+[^\n]+\n?)+)", text)
    if m:
        for line in m.group(1).splitlines():
            mm = re.match(r"\s*([a-z0-9_\-]+):\s+(.+?)\s+(\S+)\s*$", line)
            if mm:
                mods[mm.group(1)] = mm.group(2)
    for mm in re.finditer(r"^\s*\|\s*[A-Z]+\s*\|\s*([^|\n]+?)\s*\|\s*([a-z0-9_\-.]+)\s*\|\s*([^|\n]+?)\s*\|", text, re.M):
        mods[mm.group(2)] = mm.group(1)
    for mm in re.finditer(r"^\s*(?:[A-Z]{1,6}\s+)?\|?\s*([\w\-. ]+\.jar)\s*\|\s*([^|\n]+?)\s*\|\s*([a-z0-9_\-]+)\s*\|", text, re.M):
        mods.setdefault(mm.group(3), mm.group(2))
    return mods


def stack_mods(text, known=None):
    """Count mod hints in stack frames: {re:mod:id} tags, [jar] markers, and unfamiliar package roots."""
    hits = {}

    def bump(k, n=1):
        k = k.strip()
        if k:
            hits[k] = hits.get(k, 0) + n

    for mm in re.finditer(r"\{re:mod:([A-Za-z0-9_\-]+)", text):
        bump(mm.group(1))
    for mm in re.finditer(r"\bat\s+[\w.$]+\([^)]*\)\s+\[([\w.\-+ ]+?\.jar)", text):
        name = mm.group(1)
        bump(re.sub(r"[%#!/:].*$", "", name).replace(".jar", ""))
    for mm in re.finditer(r"Suspected Mods?:\s*\n?\s*([^\n]+)", text):
        line = mm.group(1).strip()
        if line and line.lower() != "none":
            for part in re.findall(r"([\w\-. ]+?)\s*\(([a-z0-9_\-]+)\)", line):
                bump(part[1], 3)
    ignore = {"minecraft", "forge", "fml", "fabricloader", "java", "mixin", "neoforge", "mixinextras",
              "fabric-api", "fabric", "quilt_loader", "minecraftforge"}
    for k in list(hits):
        if k.lower() in ignore:
            del hits[k]
    if not hits:                                               # fall back to package names
        for mm in re.finditer(r"^\s*(?:at|Caused by:.*?at)?\s*at\s+([a-z][\w]*(?:\.[\w$]+){2,})\.", text, re.M):
            cls = mm.group(1)
            if cls.startswith(GENERIC_PREFIXES):
                continue
            parts = cls.split(".")
            bump(".".join(parts[:3]) if len(parts) > 3 else ".".join(parts[:2]))
    if known:
        mapped = {}
        for k, c in hits.items():
            name = known.get(k) or known.get(k.lower()) or k
            mapped[name] = mapped.get(name, 0) + c
        hits = mapped
    return sorted(hits.items(), key=lambda kv: -kv[1])


def top_exception(text):
    """The first 'real' exception line (the root cause when a Caused by chain exists)."""
    lines = re.findall(r"(?:^|\s)([A-Za-z_][\w$]*(?:\.[\w$]+)+(?:Exception|Error|Throwable)(?::[^\n]*)?)$", text, re.M)
    causes = re.findall(r"^Caused by:\s*([\w.$]+(?:Exception|Error|Throwable)(?::[^\n]*)?)", text, re.M)
    if causes:
        return causes[-1][:240]
    return lines[0][:240] if lines else ""


def _evidence(text, rx, width=170, flags=0):
    m = re.search(rx, text, flags)
    if not m:
        return ""
    s = text.rfind("\n", 0, m.start()) + 1
    e = text.find("\n", m.end())
    line = text[s:e if e != -1 else len(text)].strip()
    return line[:width] + ("…" if len(line) > width else "")


# --------------------------------------------------------------------------- the rules
def _rule_oom(text):
    rx = r"java\.lang\.OutOfMemoryError|GC overhead limit|Could not reserve enough space|There is insufficient memory|Exit code:?\s*-805306369"
    if not re.search(rx, text):
        return None
    meta = re.search(r"Metaspace|PermGen", text)
    thread = re.search(r"unable to create (?:new )?native thread", text)
    reserve = re.search(r"Could not reserve enough space", text)
    if meta:
        fixes = ["Add -XX:MaxMetaspaceSize=512m (or larger) to your JVM arguments.",
                 "Remove very large or badly behaved mods if it keeps happening."]
        title = "Java ran out of Metaspace (class memory)"
    elif thread:
        fixes = ["Close other programs, or restart the PC: Windows ran out of resources for threads.",
                 "Lower the memory given to Minecraft slightly; a huge -Xmx can starve native memory."]
        title = "Windows would not give Java more threads/memory"
    elif reserve:
        fixes = ["Your -Xmx is bigger than the free RAM or than 32-bit Java allows. Lower it (e.g. -Xmx4G).",
                 "Make sure you use 64-bit Java."]
        title = "Minecraft asked for more memory than the PC could give"
    else:
        fixes = ["Give Minecraft more RAM in your launcher (usually 4-8 GB for modded; keep 2 GB for Windows).",
                 "Don't allocate more than ~75% of your total RAM; too much hurts performance.",
                 "Lower render distance or remove heavy mods/shaders; a leaking mod can also be the cause."]
        title = "Minecraft ran out of memory (RAM)"
    return Finding("oom", title, "The game used up the memory Java was allowed to use, so it had to stop.",
                   fixes, _evidence(text, rx), 88, "high")


def _rule_java_version(text):
    m = re.search(r"UnsupportedClassVersionError:?[^\n]*?class file version (\d+)\.\d+", text)
    m2 = re.search(r"has been compiled by a more recent version of the Java Runtime \(class file version (\d+)\.\d+", text)
    m3 = re.search(r"requires (?:Java|java)\s*(?:version\s*)?(\d+)\b", text) if not (m or m2) else None
    n = None
    if m or m2:
        major = int((m or m2).group(1))
        n = JAVA_FOR_CLASS.get(major)
    elif m3:
        n = int(m3.group(1))
    if not n:
        if re.search(r"Unrecognized VM option|Could not create the Java Virtual Machine|Unrecognized option", text):
            return Finding("jvmarg", "A Java launch option isn't understood",
                           "One of the JVM arguments isn't supported by the Java version you're running.",
                           ["Open the launcher's JVM arguments and remove old flags (e.g. -XX:+UseConcMarkSweepGC, "
                            "-XX:PermSize) or switch to the Java version the game expects."],
                           _evidence(text, r"Unrecognized VM option|Unrecognized option|Could not create the Java"),
                           80, "high")
        return None
    mc = {8: "Minecraft 1.16 and older", 17: "Minecraft 1.18 to 1.20.4", 21: "Minecraft 1.20.5 and newer"}.get(n, "")
    return Finding("java", f"Wrong Java version: this needs Java {n} or newer",
                   "A mod or the game was built for a newer Java than the one that started it."
                   + (f" ({mc} uses Java {n}.)" if mc else ""),
                   [f"Install Java {n} (Temurin/Adoptium is a good source) and pick it in your launcher's Java setting.",
                    "In most launchers: Installation > More options > Java executable."],
                   _evidence(text, r"UnsupportedClassVersionError|compiled by a more recent|requires (?:Java|java)"), 92, "high")


def _rule_dependency(text):
    out = []
    rx_list = [
        r"Missing or unsupported mandatory dependencies",
        r"Unmet dependency listing",
        r"requires (?:any version of|version [^\n]+ of|mod) ['\"]?[\w\-]+",
        r"Mod '[^']+' \([\w\-]+\) [^\n]*requires",
        r"Incompatible mods found",
        r"net\.fabricmc\.loader\.impl\.FormattedException",
        r"Mod ID: '[\w\-]+', Requested by: '[\w\-]+'",
        r"Missing Mods?:?",
    ]
    for rx in rx_list:
        if re.search(rx, text):
            ev = _evidence(text, rx)
            names = re.findall(r"requires (?:any version of|version [^\n]*? of|mod) ['\"]?([\w\-]+)", text)
            names += re.findall(r"Mod ID: '([\w\-]+)'", text)
            names = list(dict.fromkeys(names))[:6]
            who = f" Missing: {', '.join(names)}." if names else ""
            return Finding("deps", "A mod is missing a mod it depends on (or the wrong version of it)",
                           "The mod loader refused to start because the mods you installed don't fit together." + who,
                           ["Install the missing mod(s) listed above, matching your Minecraft version and mod loader.",
                            "If a mod 'requires version X', update (or downgrade) that dependency.",
                            "Fabric: you almost always need Fabric API. Forge/NeoForge: check the mod's page for 'Requires'."],
                           ev, 90, "high", names)
    return out or None


def _rule_duplicate(text):
    rx = r"Duplicate mods found|DuplicateModsFoundException|Duplicate ID|mods? with the same (?:id|ID)"
    if not re.search(rx, text):
        return None
    return Finding("dupe", "The same mod is installed twice",
                   "Two jar files in your mods folder contain the same mod (often two different versions).",
                   ["Open the mods folder and delete the older (or duplicate) copy.",
                    "Look for names like 'xyz-1.0.jar' and 'xyz-1.2.jar' or a copy ending in '(1)'."],
                   _evidence(text, rx), 88, "high")


def _rule_mixin(text):
    rx = r"Mixin apply failed|MixinApplyError|InvalidInjectionException|Mixin transformation of|MixinTransformerError|Critical injection failure|Mixin prepare failed|InvalidMixinException|@Mixin target [\w.$]+ was not found|Error loading class: .*\(mixin"
    if not re.search(rx, text):
        return None
    mods = re.findall(r"from mod ([\w\-]+)", text) + re.findall(r"mixins?\.([\w\-]+)\.json", text)
    mods = list(dict.fromkeys(m for m in mods if m not in ("minecraft", "fabric", "forge")))[:5]
    return Finding("mixin", "Two mods are fighting over the same piece of game code (mixin failure)",
                   "A mod tried to patch Minecraft code that has changed or that another mod already changed."
                   + (f" Mods named: {', '.join(mods)}." if mods else ""),
                   ["Update the named mod(s) to the version made for your exact Minecraft version.",
                    "If you recently added a mod, remove it and test; mixin clashes are usually caused by the newest addition.",
                    "Known clashes: OptiFine with Sodium/Iris/Embeddium; two performance mods doing the same job."],
                   _evidence(text, rx), 86, "high", mods)


def _rule_linkage(text):
    rx = r"java\.lang\.(NoSuchMethodError|NoSuchFieldError|NoClassDefFoundError|AbstractMethodError|IncompatibleClassChangeError)[^\n]*|ClassNotFoundException[^\n]*|IllegalAccessError[^\n]*"
    m = re.search(rx, text)
    if not m:
        return None
    return Finding("linkage", "A mod doesn't match the version of Minecraft or of another mod",
                   "The game couldn't find a piece of code a mod expected ('" + m.group(0)[:90] + "'). "
                   "This almost always means mismatched versions.",
                   ["Make sure every mod is built for your exact Minecraft version AND your mod loader.",
                    "Update the mods named in the stack trace (listed above) and their library mods (Fabric API, Cloth Config, Architectury...).",
                    "If it started after an update, roll back that mod."],
                   _evidence(text, rx), 70, "medium")


def _rule_gl(text):
    rx = r"GLFW error 65543|GLFW error 65542|GLFW error 65545|Pixel format not accelerated|OpenGL (?:is )?not supported|driver does not appear to support OpenGL|WGL: The driver|GLFW_VERSION_UNAVAILABLE|Failed to create window|GL_OUT_OF_MEMORY|Unable to switch to fullscreen|ig[0-9]+icd|atio6axx|nvoglv|EXCEPTION_ACCESS_VIOLATION"
    if not re.search(rx, text):
        return None
    ev = _evidence(text, rx)
    native = "EXCEPTION_ACCESS_VIOLATION" in text or "A fatal error has been detected" in text
    return Finding("gpu", "Graphics driver / OpenGL problem" if not native else "Native crash (usually graphics driver or an overlay)",
                   "The game crashed in or around the graphics driver, not in a mod's own code.",
                   ["Update your graphics driver from NVIDIA/AMD/Intel directly (not Windows Update).",
                    "Laptop with two GPUs: set javaw.exe to use the high-performance GPU in Windows Graphics settings.",
                    "Turn off overlays (Discord, Steam, NVIDIA, MSI Afterburner, RivaTuner) and test again.",
                    "Remove shaders/OptiFine/Iris as a test."], ev, 84, "high")


def _rule_shader(text):
    rx = r"Failed to compile shader|Shader compilation failed|Error compiling shader|Unable to link shader|ShaderCompileException|shaderpack"
    if not re.search(rx, text, re.I):
        return None
    return Finding("shader", "A shader (pack) failed to compile",
                   "The selected shaders can't run on this graphics card or this Minecraft/mod version.",
                   ["Switch shaders off in Video Settings (or delete the pack's name from optionsshaders.txt in the config folder).",
                    "Try a lighter shader pack or update Iris/OptiFine/Oculus.",
                    "Update the graphics driver."], _evidence(text, rx, flags=re.I), 72, "medium")


def _rule_world_object(text):
    out = []
    m = re.search(r"Ticking (entity|block entity)", text)
    if m:
        kind = m.group(1)
        etype = _first(r"Entity Type:\s*([^\n(]+)", text) or _first(r"Block entity type:\s*([^\n(]+)", text)
        loc = _first(r"Entity's Exact location:\s*([^\n]+)", text) or _first(r"Block location:\s*([^\n]+)", text)
        where = f" It was at {loc}." if loc else ""
        return Finding("ticking", f"A {kind} in the world crashed the game while updating" + (f": {etype}" if etype else ""),
                       "Something in your world (a mob, machine or block from a mod) broke while the game was running it."
                       + where, [
                           "Update or remove the mod that adds that entity/block (see the mods named above).",
                           "Back up the world first. Then, if needed, remove the thing with a tool like MCEdit/NBTExplorer, "
                           "or temporarily start the world with the mod removed.",
                           "Servers: set the entity's chunk to be skipped via the mod's config or use /kill on it once you can join."],
                       _evidence(text, r"Ticking (?:entity|block entity)"), 82, "high")
    if re.search(r"Exception ticking world", text):
        return Finding("tickworld", "The world crashed while updating (ticking)", "A mod or world file broke the main game loop.",
                       ["Update mods named above; try removing the last mod you added."],
                       _evidence(text, r"Exception ticking world"), 70, "medium")
    return None


def _rule_render(text):
    m = re.search(r"-- (Rendering entity|Rendering screen|Tesselating block model|Item being rendered|Block being tesselated|Screen render details|Gui render details|Affected level)[^\n]*", text)
    if not m:
        return None
    what = _first(r"Entity Type:\s*([^\n(]+)", text)
    title = {"Rendering entity": "A mob/entity failed to draw", "Rendering screen": "A menu screen failed to draw",
             "Tesselating block model": "A block model failed to draw", "Item being rendered": "An item failed to draw",
             "Block being tesselated": "A block failed to draw"}.get(m.group(1), "Something failed while drawing the game")
    return Finding("render", title + (f" ({what})" if what and "entity" in title else ""),
                   "The crash happened in the rendering code, which points to a mod's model/texture or a rendering mod clash.",
                   ["Remove or update rendering mods (OptiFine, Sodium, Iris, Embeddium, Oculus, Rubidium) and any mod that adds this entity/block.",
                    "Remove broken resource packs and test with the default pack."],
                   m.group(0)[:160], 60, "medium")


def _rule_chunk(text):
    rx = r"Failed to read chunk|Chunk file at [^\n]+ is in the wrong location|Corrupted chunk|Couldn't load chunk|Error reading chunk|Failed to store chunk|Exception loading blockentity|Invalid chunk|RegionFile|Couldn't load level|level\.dat|Failed to load level"
    if not re.search(rx, text):
        return None
    return Finding("world", "World save problem (a chunk or level file looks corrupt)",
                   "The game couldn't read part of the world.",
                   ["Make a copy of the whole world folder before doing anything else.",
                    "If level.dat is the problem, level.dat_old in the same folder is the previous save. Rename it to level.dat.",
                    "For a bad chunk, the world's 'region' backup, or a tool such as MCASelector can delete just that chunk."],
                   _evidence(text, rx), 78, "high")


def _rule_port(text):
    rx = r"FAILED TO BIND TO PORT|Address already in use|Perhaps a server is already running on that port"
    if not re.search(rx, text):
        return None
    return Finding("port", "The server's port is already in use",
                   "Another server (or a stuck copy of this one) is already using that port.",
                   ["Close the other server: look for a leftover java.exe/javaw.exe in Task Manager.",
                    "Or change server-port in server.properties."], _evidence(text, rx), 90, "high")


def _rule_eula(text):
    rx = r"You need to agree to the EULA"
    if not re.search(rx, text):
        return None
    return Finding("eula", "The server's EULA hasn't been accepted",
                   "Servers refuse to start until you accept Mojang's EULA.",
                   ["Open eula.txt next to the server jar and change eula=false to eula=true."], _evidence(text, rx), 95, "high")


def _rule_watchdog(text):
    rx = r"A single server tick took [\d.]+ seconds|Server Watchdog|Watching Server|Considering it to be crashed"
    if not re.search(rx, text):
        return None
    return Finding("watchdog", "The server froze (a single tick took far too long)",
                   "The server's watchdog stopped it because the main loop hung, often by a heavy mod, huge farm or slow disk.",
                   ["Look at the thread dump in the report: the mod/class at the top of 'Server thread' is the culprit.",
                    "Give the server more RAM and check for lag machines/huge entity counts.",
                    "Update the mod named above."], _evidence(text, rx), 80, "high")


def _rule_config(text):
    rx = r"ParsingException|Failed loading config file|Configuration file [^\n]+ is not correct|Failed to parse config|JsonSyntaxException[^\n]*config|MalformedJsonException|com\.moandjiezana\.toml|Unable to load config"
    if not re.search(rx, text):
        return None
    cfg = _first(r"(?:config(?:uration)? file|Failed loading config file)\s*[:\"']*\s*([^\s\"']+\.(?:toml|json|json5|cfg|properties))", text, re.I)
    return Finding("config", "A mod's config file is broken" + (f": {cfg}" if cfg else ""),
                   "A config file has a typo or an invalid value, so the mod couldn't load it.",
                   ["Open the config folder, delete (or rename) the named config file and start again: the mod writes a fresh one.",
                    "If you edited it by hand, check quotes, commas and brackets."],
                   _evidence(text, rx), 78, "high")


def _rule_registry(text):
    rx = r"Failed to load registries|Unbound values in registry|Registry (?:entry|id)[^\n]*not found|Mismatched? registr|missing registry|Failed to load datapacks|Failed to load data pack|registry (?:object|entry) .* does not exist"
    if not re.search(rx, text, re.I):
        return None
    return Finding("registry", "Data pack / registry problem",
                   "A data pack or mod referenced something that doesn't exist (often after removing or updating a mod).",
                   ["Re-add the mod that was removed, or remove the data pack that refers to it.",
                    "On servers, make sure client and server have the same mods and versions."],
                   _evidence(text, rx, flags=re.I), 66, "medium")


def _rule_loading(text):
    rx = r"ModLoadingException|LoadingFailedException|Mod loading has failed|Failed to load mod|ModResolutionException|Error during mod loading|Exception caught during firing event|Failed to start Minecraft|Error loading mod"
    if not re.search(rx, text):
        return None
    return Finding("loading", "A mod failed while the game was starting",
                   "The game got partway through loading and one of the mods threw an error.",
                   ["See 'Mods named in the error' above. Update it, or remove it, then start again.",
                    "If it names a version mismatch, download the build for your exact Minecraft version."],
                   _evidence(text, rx), 62, "medium")


def _rule_session(text):
    rx = r"Failed to verify username|Invalid session|Authentication servers are down|InsufficientPrivilegesException|Unverified username|multiplayer\.disconnect\.(?:unverified_username|invalid_session)|Bad login"
    if not re.search(rx, text):
        return None
    return Finding("auth", "Login / account problem",
                   "The session with Minecraft's login servers wasn't accepted.",
                   ["Restart the launcher and log in again.",
                    "Servers: online-mode=true needs an official account; check that Mojang/Microsoft services are up."],
                   _evidence(text, rx), 74, "medium")


def _rule_network(text):
    rx = r"DecoderException|Internal Exception: io\.netty|Connection reset|Connection refused|Connection timed out|Timed out|Received unknown packet|Invalid packet|multiplayer\.disconnect\.[a-z_.]+|Incompatible client|Outdated (?:server|client)|Mod rejections|network\.channel"
    if not re.search(rx, text):
        return None
    return Finding("net", "Connecting to a server went wrong",
                   "The client and server either don't speak the same version or don't have matching mods.",
                   ["Use the exact Minecraft version the server runs, and install the server's required mods (same versions).",
                    "Check your firewall and the address/port; 'Connection refused' means nothing is listening there."],
                   _evidence(text, rx), 55, "medium")


def _rule_disk(text):
    rx = r"No space left on device|There is not enough space on the disk|AccessDeniedException|Access is denied|FileSystemException|Permission denied|being used by another process"
    if not re.search(rx, text):
        return None
    return Finding("disk", "File or disk problem",
                   "Minecraft couldn't write or read a file (disk full, protected folder, or something else has it open).",
                   ["Free up disk space.", "Don't install the game in 'Program Files' or a OneDrive-synced folder.",
                    "Close other programs using the folder (a second Minecraft, backup tools, antivirus), then retry."],
                   _evidence(text, rx), 72, "medium")


def _rule_stack(text):
    rx = r"StackOverflowError"
    if not re.search(rx, text):
        return None
    return Finding("stackoverflow", "Infinite loop in a mod (stack overflow)",
                   "Some code called itself over and over until Java ran out of stack space.",
                   ["Update or remove the mod named in the repeating lines of the stack trace.",
                    "Two mods that hook the same thing can loop through each other: try removing the newest one."],
                   _evidence(text, rx), 66, "medium")


def _rule_concurrent(text):
    rx = r"ConcurrentModificationException"
    if not re.search(rx, text):
        return None
    return Finding("concurrent", "A mod changed a list while the game was reading it",
                   "A threading bug in a mod (or a mod clash); usually random and rare.",
                   ["Update the mod named above.", "If it keeps happening, remove that mod."],
                   _evidence(text, rx), 55, "medium")


def _rule_npe(text):
    rx = r"NullPointerException[^\n]*"
    m = re.search(rx, text)
    if not m:
        return None
    detail = m.group(0)[:150]
    return Finding("npe", "Something was missing where a mod expected it (NullPointerException)",
                   "A mod (or a clash between mods) used a value that didn't exist. " + detail,
                   ["Look at the mods named above: update them, and remove the most recently added one to test.",
                    "If it happens on opening a specific world, it may be an item/block from a removed mod."],
                   _evidence(text, rx), 40, "low")


def _rule_class_cast(text):
    rx = r"ClassCastException[^\n]*"
    m = re.search(rx, text)
    if not m:
        return None
    return Finding("cast", "A mod got the wrong kind of object (ClassCastException)",
                   "Usually a version mismatch between two mods. " + m.group(0)[:130],
                   ["Update both mods named above to matching versions."], _evidence(text, rx), 45, "low")


def _rule_known_clash(text, mods):
    low = {k.lower() for k in mods} | {v.lower() for v in mods.values()}
    blob = " ".join(low)
    has = lambda *a: any(x in blob for x in a)
    out = []
    if has("optifine", "optifabric") and has("sodium", "embeddium", "rubidium", "iris", "oculus"):
        out.append(Finding("clash_of", "OptiFine and Sodium/Iris-style mods are installed together",
                           "These replace each other's job and are well-known for crashing together.",
                           ["Pick one: OptiFine alone, or Sodium + Iris (Fabric) / Embeddium + Oculus (Forge)."],
                           "", 65, "medium"))
    if has("sodium") and has("rubidium"):
        out.append(Finding("clash_sr", "Sodium and Rubidium are both installed",
                           "They're ports of the same mod for different loaders.", ["Keep only the one for your loader."],
                           "", 60, "medium"))
    return out


RULES = [_rule_oom, _rule_java_version, _rule_dependency, _rule_duplicate, _rule_mixin, _rule_linkage, _rule_gl,
         _rule_shader, _rule_world_object, _rule_render, _rule_chunk, _rule_port, _rule_eula, _rule_watchdog,
         _rule_config, _rule_registry, _rule_loading, _rule_session, _rule_network, _rule_disk, _rule_stack,
         _rule_concurrent, _rule_npe, _rule_class_cast]


def log_error_summary(log_text, limit=5):
    """The most-repeated ERROR/FATAL lines in a log, as [(count, line)]."""
    counts = {}
    for line in log_text.splitlines():
        if re.search(r"/(ERROR|FATAL)\]", line) or " ERROR]" in line:
            msg = re.sub(r"^\[[^\]]*\]\s*\[[^\]]*\]\s*(?:\[[^\]]*\]:?)?\s*", "", line).strip()
            msg = re.sub(r"\d+", "#", msg)[:150]
            if msg:
                counts[msg] = counts.get(msg, 0) + 1
    return sorted(((c, m) for m, c in counts.items()), key=lambda x: -x[0])[:limit]


def analyze(crash_text="", log_text="", extra_texts=()):
    """Look at whatever was supplied and return a Report with ranked findings."""
    rep = Report()
    crash_text = crash_text or ""
    log_text = log_text or ""
    parts = []
    if crash_text.strip():
        rep.sources.append("crash report" if not looks_like_hs_err(crash_text) else "Java crash file (hs_err)")
        parts.append(crash_text)
    if log_text.strip():
        rep.sources.append("latest.log")
        parts.append(log_text)
    for t in extra_texts:
        if t and t.strip():
            parts.append(t)
    combined = "\n".join(parts)
    if not combined.strip():
        rep.notes.append("Nothing to look at yet: add a crash report and/or latest.log first.")
        return rep

    facts = extract_facts(crash_text + "\n" + log_text if crash_text else log_text)
    exc = top_exception(crash_text or log_text)
    if exc:
        facts["Root error"] = exc
    rep.facts = facts
    mods = parse_mod_list(combined)
    if mods:
        rep.facts["Mods seen"] = str(len(mods))
    # crash report first (it's the clean one); the log supplements it
    rep.suspects = stack_mods(crash_text or log_text, mods)[:10]
    if not rep.suspects and log_text and crash_text:
        rep.suspects = stack_mods(log_text, mods)[:10]

    finds = []
    for rule in RULES:
        try:
            r = rule(combined)
        except Exception:                                    # noqa: BLE001 - a rule must never sink the report
            r = None
        if r is None:
            continue
        for f in (r if isinstance(r, list) else [r]):
            finds.append(f)
    finds += _rule_known_clash(combined, mods)
    # boost findings that agree with where the crash report's own description points
    desc = facts.get("What it was doing", "").lower()
    for f in finds:
        if f.key == "ticking" and "tick" in desc:
            f.score += 8
        if f.key == "render" and "render" in desc:
            f.score += 8
        if f.key in ("oom",) and "memory" in exc.lower():
            f.score += 6
        if f.key == "gpu" and "access_violation" in combined.lower():
            f.score += 2
    if rep.suspects and finds:
        names = [n for n, _ in rep.suspects[:3]]
        for f in finds:
            if f.key in ("linkage", "npe", "cast", "stackoverflow", "concurrent", "render", "ticking", "loading",
                         "watchdog", "mixin"):
                f.mods = list(dict.fromkeys(f.mods + names))
    finds.sort(key=lambda f: (-f.score, SEVERITY_ORDER.get(f.severity, 3)))

    if not finds and exc:                                       # nothing recognised: say what we do know
        suspects = ", ".join(n for n, _ in rep.suspects[:3])
        finds.append(Finding("generic", f"Unrecognised error: {exc[:90]}",
                             "I don't have a specific rule for this one, but the error above is the root cause."
                             + (f" The mod(s) most often named in the stack trace: {suspects}." if suspects else ""),
                             ["Search the exact error line online together with the mod's name.",
                              "Update the mods named above; if you added one recently, remove it and test.",
                              "To find the bad mod: remove half of the mods, test, repeat (binary search)."],
                             exc, 20, "low"))
    if not finds and log_text and not crash_text:
        errs = log_error_summary(log_text)
        if errs:
            finds.append(Finding("logerrs", "No crash found in the log, but it has errors",
                                 "Most repeated error lines: " + " | ".join(f"{c}x {m}" for c, m in errs[:3]),
                                 ["If the game really crashed, also add the newest file from the crash-reports folder."],
                                 errs[0][1], 15, "low"))
    if crash_text and not log_text:
        rep.notes.append("Tip: adding latest.log as well often gives extra clues (mod loading errors show up there).")
    if not finds:
        rep.notes.append("I didn't find an error in what you gave me. Is it the right file? "
                         "Crash reports live in .minecraft/crash-reports and the log in .minecraft/logs/latest.log.")
    rep.findings = finds
    return rep
