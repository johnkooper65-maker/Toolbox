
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
