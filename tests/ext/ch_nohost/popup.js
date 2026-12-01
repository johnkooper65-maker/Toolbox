
const api = typeof browser !== "undefined" ? browser : chrome;
const PORTS = [47615, 47616, 47617, 47618, 47619];
const $ = (id) => document.getElementById(id);
let base = null, token = "", tab = null;

function say(t, bad) { const m = $("msg"); m.textContent = t || ""; m.className = bad ? "bad" : ""; }

async function call(path, body) {
  const opts = { headers: { "X-Toolbox-Token": token } };
  if (body !== undefined) { opts.method = "POST"; opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
  const r = await fetch(base + path, opts);
  let j = {}; try { j = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(j.error || ("Error " + r.status));
  return j;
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

async function sendToPage(msg) {
  if (!tab) return null;
  try { return await api.tabs.sendMessage(tab.id, msg); } catch (e) { return null; }
}

async function doPair(code) {
  const r = await fetch(base + "/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || "Pairing failed.");
  token = j.token; await api.storage.local.set({ token });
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
    const st = await api.storage.local.get("token");
    token = st.token || "";
    const v = await sendToPage({ type: "get-volume" });
    const pct = v && typeof v.value === "number" ? Math.round(v.value * 100) : 100;
    $("vslider").value = pct; $("volv").textContent = pct + "%";
    base = await findToolbox();
    if (!base) {
      $("pairmsg").textContent = "Toolbox is not running, or its browser extension switch is off (Toolbox > Browser extension). Switch it on and open this popup again.";
      $("code").hidden = $("pairbtn").hidden = true;
      return;
    }
    if (!token) await autoPair();
    if (!token) return;                         // the pairing box stays: type the code from Toolbox
    $("pair").hidden = true;
    await show();
  } catch (e) {
    say(e.message || String(e), true);
    if (/not paired/i.test(e.message || "")) { token = ""; await api.storage.local.remove("token"); $("pair").hidden = false; }
  }
}

async function show() {
  const s = await call("/state");
  $("main").hidden = false;
  $("heading").textContent = s.heading || "Your tools";
  const box = $("tools"); box.textContent = "";
  for (const it of s.items) {
    const b = document.createElement("button"); b.textContent = it.label;
    b.onclick = async () => { try { await call("/open", { id: it.id }); window.close(); } catch (e) { say(e.message, true); } };
    box.appendChild(b);
  }
  if (tab && /^https?:/i.test(tab.url || "")) $("dl").hidden = false;
}

$("pairbtn").onclick = async () => {
  try {
    await doPair($("code").value.trim());
    $("pair").hidden = true; say("Paired."); await show();
  } catch (e) { say(e.message, true); }
};
$("code").addEventListener("keydown", (e) => { if (e.key === "Enter") $("pairbtn").click(); });
$("show").onclick = async () => { try { await call("/open", { id: "show" }); window.close(); } catch (e) { say(e.message, true); } };
for (const kind of ["mp4", "mp3"]) {
  $(kind).onclick = async () => {
    try { await call("/download", { url: tab.url, title: tab.title || "", kind }); say("Toolbox is downloading it. You get a message when it is done."); }
    catch (e) { say(e.message, true); }
  };
}
$("vslider").oninput = async (e) => {
  const pct = Number(e.target.value); $("volv").textContent = pct + "%";
  await sendToPage({ type: "set-volume", value: pct / 100 });
};
init();
