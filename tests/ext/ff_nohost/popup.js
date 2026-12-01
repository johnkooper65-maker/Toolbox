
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
