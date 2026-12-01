"""The browser extension's files, kept as text so the packaged app carries them. `build(dest, target)` writes a folder
the browser can load ("chrome" for Chrome, Brave, Opera, Edge, Vivaldi...; "firefox" for Firefox, Floorp, LibreWolf...)."""
import json
import zipfile
from pathlib import Path

NAME = "Toolbox helper"
VERSION = "1.1.0"
FIREFOX_ID = "toolbox-helper@toolbox.local"


LL_HOSTS = ["*://*.loverslab.com/*"]


def manifest(target):
    m = {
        "manifest_version": 3,
        "name": NAME,
        "version": VERSION,
        "description": "Opens your Toolbox tools, downloads the video you are watching, sets a volume for the page and can hand your "
                       "LoversLab login to Toolbox.",
        "action": {"default_popup": "popup.html", "default_title": NAME},
        "permissions": ["activeTab", "storage", "cookies"],
        # no port in these patterns: Firefox accepts a pattern with a port but then matches nothing
        "host_permissions": ["http://127.0.0.1/*"] + LL_HOSTS,
        "content_scripts": [{"matches": ["<all_urls>"], "js": ["content.js"], "all_frames": True, "match_about_blank": True,
                             "run_at": "document_start"}],
    }
    if target == "firefox":
        m["background"] = {"scripts": ["background.js"]}
        m["browser_specific_settings"] = {"gecko": {"id": FIREFOX_ID, "strict_min_version": "115.0"}}
    else:
        m["background"] = {"service_worker": "background.js"}
    return m


POPUP_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>Toolbox</title>
<style>
body{font:13px system-ui,sans-serif;margin:0;width:300px;background:#1e1e24;color:#eee}
h1{font-size:14px;margin:0;padding:10px 12px;background:#2a2a33}
section{padding:10px 12px;border-top:1px solid #333}
button{background:#3b82f6;color:#fff;border:0;border-radius:6px;padding:6px 10px;margin:2px 4px 2px 0;cursor:pointer}
button.alt{background:#3a3a46}
#tools button{display:block;width:100%;text-align:left;margin:3px 0;background:#3a3a46}
input[type=range]{width:100%}
small,#msg{color:#a0a0ad}
#msg.bad{color:#f87171}
input[type=text]{width:90px;padding:4px;border-radius:4px;border:1px solid #555;background:#111;color:#eee}
</style></head><body>
<h1>Toolbox</h1>
<section id="pair">
  <div id="pairmsg">Toolbox is not paired with this browser yet. In Toolbox open <b>Browser extension</b>, press
  <b>Show pairing code</b>, then type the code here.</div>
  <p><input type="text" id="code" maxlength="6" inputmode="numeric" placeholder="123456"> <button id="pairbtn">Pair</button></p>
</section>
<section id="main" hidden>
  <div><b id="heading"></b></div>
  <div id="tools"></div>
  <button class="alt" id="show">Open Toolbox</button>
</section>
<section id="dl" hidden>
  <div><b>Download this page</b></div>
  <button id="mp4">MP4 video</button><button id="mp3">MP3 audio</button>
</section>
<section id="ll" hidden>
  <div><b>LoversLab (18+)</b></div>
  <small id="llmsg">Sign in on loverslab.com in this browser (captcha and 2-step work there), then press the button. Toolbox then downloads LoversLab mods for you.</small>
  <p><button id="llsend">Send my LoversLab login to Toolbox</button></p>
</section>
<section id="allow" hidden>
  <small>The browser may be blocking the connection to Toolbox on this PC. Allow it here, then try again.</small>
  <p><button class="alt" id="allowbtn">Allow talking to Toolbox</button></p>
</section>
<section id="vol">
  <div><b>Volume of this page</b> <span id="volv">100%</span></div>
  <input type="range" id="vslider" min="0" max="600" value="100" step="5">
  <small>Above 100% makes it louder than the page allows. A few sites play silent then; set it back to 100%.</small>
</section>
<section><div id="msg"></div></section>
<script src="popup.js"></script>
</body></html>
"""

POPUP_JS = r"""
const api = typeof browser !== "undefined" ? browser : chrome;
const PORTS = [47615, 47616, 47617, 47618, 47619];
const $ = (id) => document.getElementById(id);
let base = null, token = "", tab = null;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function say(t, bad) { const m = $("msg"); m.textContent = t || ""; m.className = bad ? "bad" : ""; }

function blocked(e) { return e && (e.name === "AbortError" || e instanceof TypeError); }
function why(e) {
  const n = (e && e.name) || "Error", m = (e && e.message) || String(e);
  if (n === "TimeoutError") return m;
  if (n === "AbortError" || /abort/i.test(m)) return "The browser stopped the request to Toolbox (" + n + ": " + m + "). Press the button again. If it keeps happening, press \"Allow talking to Toolbox\" below and look at \"Show connection log\" in Toolbox > Browser extension.";
  if (e instanceof TypeError) return "The browser could not reach Toolbox (" + m + "). Is Toolbox open, with the browser extension switched on?";
  return m;
}
function fail(e) {
  say(why(e), true);
  if (blocked(e)) $("allow").hidden = false;
}

// every request is a "simple" one (plain text body, token in the address or the body), so the browser never has to ask first
async function http(url, opts, ms) {
  const ctl = new AbortController();
  let late = false;
  const timer = setTimeout(() => { late = true; ctl.abort(); }, ms || 15000);
  try { return await fetch(url, Object.assign({}, opts, { signal: ctl.signal })); }
  catch (e) {
    if (late) { const x = new Error("Toolbox did not answer in time. It may be busy; try again."); x.name = "TimeoutError"; throw x; }
    throw e;
  }
  finally { clearTimeout(timer); }
}

async function call(path, body, ms) {
  let r;
  if (body === undefined) {
    const url = base + path + (path.includes("?") ? "&" : "?") + "t=" + encodeURIComponent(token);
    try { r = await http(url, {}, ms); }
    catch (e) { if (!blocked(e)) throw e; await sleep(500); r = await http(url, {}, ms); }   // a read can safely be asked twice
  } else {
    r = await http(base + path, { method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify(Object.assign({ token }, body)) }, ms);
  }
  let j = {}; try { j = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(j.error || ("Error " + r.status));
  return j;
}

async function findToolbox() {
  for (const p of PORTS) {
    try {
      const r = await http(`http://127.0.0.1:${p}/ping`, {}, 4000);
      const j = await r.json();
      if (j.toolbox) return `http://127.0.0.1:${p}`;
    } catch (e) {}
  }
  return null;
}

async function loadToken() {
  try { const st = await api.storage.local.get("token"); if (st && st.token) return st.token; } catch (e) {}
  try { return localStorage.getItem("token") || ""; } catch (e) {}
  return "";
}
async function saveToken(t) {
  token = t;                                  // kept for this popup even if the browser refuses to store it
  try { await api.storage.local.set({ token: t }); return; } catch (e) {}
  try { localStorage.setItem("token", t); } catch (e) {}
}
async function dropToken() {
  token = "";
  try { await api.storage.local.remove("token"); } catch (e) {}
  try { localStorage.removeItem("token"); } catch (e) {}
}

async function sendToPage(msg) {
  if (!tab) return null;
  try { return await api.tabs.sendMessage(tab.id, msg); } catch (e) { return null; }
}

async function doPair(code) {
  const r = await http(base + "/pair", { method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify({ code }) }, 15000);
  let j = {}; try { j = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(j.error || "Pairing failed.");
  await saveToken(j.token);
  return true;
}

async function autoPair() {                   // Toolbox puts a short-lived code next to the extension when it installs it
  try {
    const r = await fetch(api.runtime.getURL("pair.json"));
    const j = await r.json();
    if (j && j.code) return await doPair(String(j.code));
  } catch (e) {}
  return false;
}

async function init() {
  $("pair").hidden = false;                   // always something to see: the pairing box is the default
  try {
    const tabs = await api.tabs.query({ active: true, currentWindow: true });
    tab = tabs[0] || null;
    token = await loadToken();
    const v = await sendToPage({ type: "get-volume" });
    const pct = v && typeof v.value === "number" ? Math.round(v.value * 100) : 100;
    $("vslider").value = pct; $("volv").textContent = pct + "%";
    base = await findToolbox();
    if (!base) {
      $("pairmsg").textContent = "Toolbox is not running, or its browser extension switch is off (Toolbox > Browser extension). Switch it on and open this popup again.";
      $("code").hidden = $("pairbtn").hidden = true;
      $("allow").hidden = false;
      return;
    }
    if (!token) await autoPair();
    if (!token) return;                         // the pairing box stays: type the code from Toolbox
    $("pair").hidden = true;
    await show();
  } catch (e) {
    fail(e);
    if (/not paired/i.test(e.message || "")) { await dropToken(); $("pair").hidden = false; say("Toolbox does not know this browser any more. Pair it again with a new code.", true); }
  }
}

async function show() {
  const s = await call("/state");
  $("main").hidden = false;
  $("heading").textContent = s.heading || "Your tools";
  const box = $("tools"); box.textContent = "";
  for (const it of s.items) {
    const b = document.createElement("button"); b.textContent = it.label;
    b.onclick = async () => { try { await call("/open", { id: it.id }); window.close(); } catch (e) { fail(e); } };
    box.appendChild(b);
  }
  if (tab && /^https?:/i.test(tab.url || "")) $("dl").hidden = false;
  $("ll").hidden = !s.adult;
  if (s.adult && s.ll_wait) $("llmsg").textContent = "Toolbox is waiting for your LoversLab login. Sign in on loverslab.com in this browser: it is sent by itself. Or press the button once you are signed in.";
}

$("pairbtn").onclick = async () => {
  try {
    say("Pairing...");
    await doPair($("code").value.trim());
    $("pair").hidden = true; $("allow").hidden = true; say("Paired."); await show();
  } catch (e) { fail(e); }
};
$("code").addEventListener("keydown", (e) => { if (e.key === "Enter") $("pairbtn").click(); });
$("show").onclick = async () => { try { await call("/open", { id: "show" }); window.close(); } catch (e) { fail(e); } };
for (const kind of ["mp4", "mp3"]) {
  $(kind).onclick = async () => {
    try { await call("/download", { url: tab.url, title: tab.title || "", kind }); say("Toolbox is downloading it. You get a message when it is done."); }
    catch (e) { fail(e); }
  };
}
$("vslider").oninput = async (e) => {
  const pct = Number(e.target.value); $("volv").textContent = pct + "%";
  await sendToPage({ type: "set-volume", value: pct / 100 });
};
$("allowbtn").onclick = async () => {
  try {
    const ok = await api.permissions.request({ origins: ["http://127.0.0.1/*"] });
    say(ok ? "Allowed. Try again." : "The browser did not allow it.", !ok);
    if (ok) { $("allow").hidden = true; init(); }
  } catch (e) { say(why(e), true); }
};
$("llsend").onclick = async () => {
  try {
    say("");
    let granted = true;                                       // Firefox asks the person here; Chrome already allowed it
    try { granted = await api.permissions.request({ origins: ["*://*.loverslab.com/*"] }); } catch (e) {}
    if (!granted) throw new Error("Allow the extension to read the LoversLab cookies when the browser asks.");
    const list = await api.cookies.getAll({ domain: "loverslab.com" });
    if (!list.length) throw new Error("This browser has no LoversLab cookies. Sign in on loverslab.com in this browser first.");
    const slim = list.map((c) => ({ name: c.name, value: c.value, domain: c.domain, path: c.path, secure: !!c.secure, expirationDate: c.expirationDate || null }));
    say("Sending...");
    const r = await call("/ll/cookies", { cookies: slim, ua: navigator.userAgent }, 60000);
    say("Done: Toolbox is signed in to LoversLab" + (r.name ? " as " + r.name : "") + ".");
  } catch (e) { fail(e); }
};
init();
"""

BACKGROUND_JS = r"""
// Hands the browser's LoversLab login to Toolbox, but only while Toolbox is waiting for it (the person pressed "Sign in with my
// browser" there) and only when a LoversLab page has just loaded in a browser that is signed in.
const api = typeof browser !== "undefined" ? browser : chrome;
const PORTS = [47615, 47616, 47617, 47618, 47619];
let busy = false;

async function stored() {
  try { const s = await api.storage.local.get("token"); if (s && s.token) return s.token; } catch (e) {}
  return "";
}
async function findToolbox() {
  for (const p of PORTS) {
    try {
      const r = await fetch(`http://127.0.0.1:${p}/ping`);
      const j = await r.json();
      if (j.toolbox) return `http://127.0.0.1:${p}`;
    } catch (e) {}
  }
  return null;
}
async function maybeSend() {
  if (busy) return;
  busy = true;
  try {
    const token = await stored();
    if (!token) return;
    const base = await findToolbox();
    if (!base) return;
    const st = await (await fetch(`${base}/state?t=${encodeURIComponent(token)}`)).json();
    if (!st || !st.ll_wait) return;
    const list = await api.cookies.getAll({ domain: "loverslab.com" });
    if (!list.some((c) => c.name === "ips4_member_id" && /^[1-9][0-9]*$/.test(c.value))) return;
    const slim = list.map((c) => ({ name: c.name, value: c.value, domain: c.domain, path: c.path, secure: !!c.secure, expirationDate: c.expirationDate || null }));
    await fetch(`${base}/ll/cookies`, { method: "POST", headers: { "Content-Type": "text/plain" },
                                        body: JSON.stringify({ token, cookies: slim, ua: navigator.userAgent }) });
  } catch (e) {
  } finally { busy = false; }
}
api.tabs.onUpdated.addListener((id, info, tab) => {
  if (info && info.status === "complete" && tab && /^https?:\/\/([^/:]*\.)?loverslab\.com(:[0-9]+)?\//i.test(tab.url || "")) maybeSend();
});
"""

CONTENT_JS = r"""
(() => {
  if (window.__toolboxVolume) return;
  window.__toolboxVolume = true;
  const api = typeof browser !== "undefined" ? browser : chrome;
  let volume = 1;
  let ctx = null;
  const gains = new WeakMap();          // media element -> GainNode (once an element is in the audio graph it stays there)

  function engage(el) {
    if (gains.has(el)) return gains.get(el);
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
      const src = ctx.createMediaElementSource(el);
      const g = ctx.createGain();
      src.connect(g); g.connect(ctx.destination);
      gains.set(el, g);
      return g;
    } catch (e) { return null; }
  }

  function apply(el) {
    if (volume > 1) {
      const g = engage(el);
      if (g) { g.gain.value = volume; el.volume = 1; if (ctx && ctx.state === "suspended") ctx.resume().catch(() => {}); return; }
    }
    const g = gains.get(el);
    if (g) { g.gain.value = volume; return; }
    try { el.volume = Math.min(1, volume); } catch (e) {}
  }

  function all(root) { return root.querySelectorAll ? root.querySelectorAll("video,audio") : []; }
  function applyAll() { all(document).forEach(apply); }

  new MutationObserver((muts) => {
    if (volume === 1) return;
    for (const m of muts) for (const n of m.addedNodes) {
      if (n.nodeType !== 1) continue;
      if (n.matches && n.matches("video,audio")) apply(n);
      all(n).forEach(apply);
    }
  }).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("play", (e) => { if (volume !== 1 && e.target && e.target.matches && e.target.matches("video,audio")) apply(e.target); }, true);
  document.addEventListener("volumechange", (e) => { const t = e.target; if (volume !== 1 && t && t.matches && t.matches("video,audio") && !gains.has(t) && t.volume > volume) apply(t); }, true);

  api.runtime.onMessage.addListener((msg, sender, reply) => {
    if (!msg) return;
    if (msg.type === "set-volume") {
      const v = Number(msg.value);
      volume = Number.isFinite(v) ? Math.max(0, Math.min(6, v)) : 1;
      applyAll();
      reply({ ok: true });
    } else if (msg.type === "get-volume") {
      reply({ value: volume });
    }
    return false;
  });
})();
"""

FILES = {"popup.html": POPUP_HTML, "popup.js": POPUP_JS, "content.js": CONTENT_JS, "background.js": BACKGROUND_JS}


def build(dest, target="chrome", pair_code=None):
    """Write the extension into folder `dest` (made if needed). `pair_code`: a short-lived code Toolbox made, written next to the
    extension so it pairs itself the first time it opens. Returns the folder."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    pair_file = dest / "pair.json"
    if pair_code:
        pair_file.write_text(json.dumps({"code": str(pair_code)}), encoding="utf-8")
    elif pair_file.exists():
        pair_file.unlink()
    for name, text in FILES.items():
        (dest / name).write_text(text, encoding="utf-8")
    (dest / "manifest.json").write_text(json.dumps(manifest(target), indent=2), encoding="utf-8")
    return dest


def build_zip(path, target="firefox", pair_code=None):
    """The same files as one .zip/.xpi (the file Firefox-type browsers install)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in FILES.items():
            z.writestr(name, text)
        z.writestr("manifest.json", json.dumps(manifest(target), indent=2))
        if pair_code:
            z.writestr("pair.json", json.dumps({"code": str(pair_code)}))
    return path


# ------------------------------------------------------------------ the browsers
# name, family ("chrome" or "firefox"), the page where extensions are managed, program locations
# (%VAR% is filled in from the environment), steps to finish adding it.
BROWSERS = (
    ("Google Chrome", "chrome", "chrome://extensions", ("%PROGRAMFILES%/Google/Chrome/Application/chrome.exe", "%PROGRAMFILES(X86)%/Google/Chrome/Application/chrome.exe", "%LOCALAPPDATA%/Google/Chrome/Application/chrome.exe")),
    ("Brave", "chrome", "brave://extensions", ("%PROGRAMFILES%/BraveSoftware/Brave-Browser/Application/brave.exe", "%LOCALAPPDATA%/BraveSoftware/Brave-Browser/Application/brave.exe")),
    ("Microsoft Edge", "chrome", "edge://extensions", ("%PROGRAMFILES(X86)%/Microsoft/Edge/Application/msedge.exe", "%PROGRAMFILES%/Microsoft/Edge/Application/msedge.exe")),
    ("Opera", "chrome", "opera://extensions", ("%LOCALAPPDATA%/Programs/Opera/opera.exe", "%PROGRAMFILES%/Opera/opera.exe")),
    ("Opera GX", "chrome", "opera://extensions", ("%LOCALAPPDATA%/Programs/Opera GX/opera.exe", "%PROGRAMFILES%/Opera GX/opera.exe")),
    ("Vivaldi", "chrome", "vivaldi://extensions", ("%LOCALAPPDATA%/Vivaldi/Application/vivaldi.exe", "%PROGRAMFILES%/Vivaldi/Application/vivaldi.exe")),
    ("Firefox", "firefox", "about:debugging#/runtime/this-firefox", ("%PROGRAMFILES%/Mozilla Firefox/firefox.exe", "%PROGRAMFILES(X86)%/Mozilla Firefox/firefox.exe")),
    ("Floorp", "firefox", "about:debugging#/runtime/this-firefox", ("%PROGRAMFILES%/Ablaze Floorp/floorp.exe", "%LOCALAPPDATA%/Ablaze Floorp/floorp.exe", "%PROGRAMFILES%/Floorp/floorp.exe")),
    ("LibreWolf", "firefox", "about:debugging#/runtime/this-firefox", ("%PROGRAMFILES%/LibreWolf/librewolf.exe",)),
)

STEPS = {
    "chrome": ("1. Switch on \"Developer mode\" (top right of the extensions page that just opened).\n"
               "2. Press \"Load unpacked\" and pick this folder (its path is on your clipboard - paste it into the folder box):\n   {folder}\n"
               "3. Click the puzzle-piece icon in the toolbar and pin \"Toolbox helper\".\n"
               "4. Open the extension: it pairs itself (if it asks for a code, press \"Show pairing code\" in Toolbox and type it)."),
    "firefox": ("1. On the page that just opened press \"Load Temporary Add-on...\" and pick the file manifest.json in this folder "
                "(its path is on your clipboard):\n   {folder}\n"
                "2. Open the extension (puzzle-piece icon): it pairs itself (if it asks for a code, press \"Show pairing code\" in Toolbox and type it).\n"
                "Firefox only keeps temporary add-ons until it is closed, so repeat step 1 after a restart. A permanent install needs "
                "an add-on signed by Mozilla, or Firefox Developer Edition / Nightly / ESR with xpinstall.signatures.required set to false."),
}


# Chrome removed the --load-extension switch in version 137; the other Chromium browsers still have it.
FLAG_BROWSERS = ("Brave", "Microsoft Edge", "Opera", "Opera GX", "Vivaldi")


def find_browsers(env=None, exists=None):
    """[(name, family, extensions page, program path)] of the browsers found on this PC."""
    import os
    env = {k.upper(): v for k, v in (env if env is not None else os.environ).items()}
    exists = exists or os.path.exists
    found = []
    for name, family, page, paths in BROWSERS:
        for tpl in paths:
            path = tpl
            for var in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
                path = path.replace(f"%{var}%", env.get(var, ""))
            if env.get("PROGRAMFILES", "x") == "" and "%" in tpl:
                continue
            if exists(path):
                found.append((name, family, page, path))
                break
    return found


def launch_args(exe, folder, page=""):
    """The command that starts a Chromium browser with the extension loaded."""
    args = [str(exe), f"--load-extension={folder}"]
    if page:
        args.append(page)
    return args


def browser_running(exe):
    """True when a program with this file name is running (Windows). The switch is ignored by a browser that is already open."""
    import os
    import subprocess
    if os.name != "nt":
        return False
    name = os.path.basename(str(exe))
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH"], capture_output=True, text=True, timeout=10,
                             creationflags=0x08000000).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return name.lower() in out.lower()


def browser_pids(exe, psutil_mod=None):
    """The programs of this one browser that are running (every process started from this exact file, so Opera and Opera GX, which
    are both opera.exe, are told apart): [pid, ...]; None when the PC's programs can't be looked at."""
    import os
    if psutil_mod is None:
        try:
            import psutil as psutil_mod
        except ImportError:
            return None
    want = os.path.normcase(os.path.abspath(str(exe)))
    me_pid = os.getpid()
    out = []
    try:
        for p in psutil_mod.process_iter(["pid", "exe"]):
            try:
                path = p.info.get("exe") or ""
                if path and p.info["pid"] != me_pid and os.path.normcase(os.path.abspath(path)) == want:
                    out.append(p.info["pid"])
            except Exception:                                       # noqa: BLE001 - one program we may not look at
                continue
    except Exception:                                               # noqa: BLE001
        return None
    return out


def kill_browser(exe, psutil_mod=None):
    """Stop the browser completely (its windows, its helpers and what it keeps running in the tray): asks nicely, then forces.
    Returns how many programs were stopped; None when the PC's programs can't be looked at."""
    pids = browser_pids(exe, psutil_mod)
    if pids is None:
        return None
    if not pids:
        return 0
    from toolbox_app import modmgr_engine as me
    return me.kill_pids(pids, psutil_mod=psutil_mod)


def make_shortcut(link_path, exe, folder):
    """A shortcut that starts the browser with the extension loaded (the switch is needed every time the browser starts)."""
    import os
    import subprocess
    if os.name != "nt":
        return False
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($args[0]);$s.TargetPath=$args[1];"
          "$s.Arguments='--load-extension=\"'+$args[2]+'\"';$s.IconLocation=$args[1]+',0';$s.Save()")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps, str(link_path), str(exe), str(folder)],
                           capture_output=True, timeout=30, creationflags=0x08000000)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
