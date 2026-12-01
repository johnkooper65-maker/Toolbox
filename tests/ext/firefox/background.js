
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
