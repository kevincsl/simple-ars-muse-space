// Landing page: 4-digit code box (design-plan §10.5). Moves to the presenter's question by itself
// as soon as the presenter is on one; on the title page it waits here.
const $ = (id) => document.getElementById(id);
let UI = {};
const DID = "ars_did"; // same key as audience.js (kept inline: one JS module per page)
const getDevice = () => { try { return localStorage.getItem(DID); } catch { return null; } };
const saveDevice = (id) => { try { localStorage.setItem(DID, id); } catch {} };
const fill = (ls, vars = {}) => ls.map((l) => l.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)));
function say(node, key, vars) {
  const ls = fill(UI[key] || [key], vars);
  node.textContent = "";
  node.append(document.createTextNode(ls[0]));
  if (ls[1]) { const s = document.createElement("span"); s.className = "sub"; s.textContent = ls[1]; node.append(s); }
  return node;
}

// Theme logo (only when the question file sets one): first thing on the page, above the title.
const logoMeta = document.querySelector('meta[name="ars-logo"]');
if (logoMeta) { const img = document.createElement("img"); img.className = "logo"; img.alt = ""; img.src = logoMeta.content; document.querySelector("main").prepend(img); }

const code = $("code"), form = $("form");
code.addEventListener("input", () => {
  code.value = code.value.replace(/\D/g, "").slice(0, 4);
  if (code.value.length === 4) form.submit(); // auto-submit on the 4th digit
});


// Name box (named runs): label, input, button, notice, error line.
function nameBox(onSaved, btnKey, preset = "", rejected = false) {
  const box = document.createElement("form");
  box.className = "namebox";
  const lbl = say(document.createElement("label"), "your_name");
  lbl.className = "lbl"; lbl.htmlFor = "nm";
  const inp = document.createElement("input");
  inp.id = "nm"; inp.type = "text"; inp.maxLength = 20; inp.autocomplete = "nickname"; inp.value = preset;
  const btn = say(document.createElement("button"), btnKey);
  btn.type = "submit"; btn.className = "btn";
  const info = say(document.createElement("div"), "name_shown");
  info.className = "hint";
  const err = document.createElement("div");
  err.className = "note"; err.hidden = true;
  box.append(lbl, inp, btn, info, err);
  if (rejected) { err.hidden = false; say(err, "choose_another"); } // the AI turned the name down
  box.onsubmit = async (e) => {
    e.preventDefault();
    const name = inp.value.trim();
    if (!name || btn.disabled) return;
    btn.disabled = true; err.hidden = true;
    let r = null, d = {};
    try {
      const h = { "Content-Type": "application/json" };
      const dv = getDevice(); if (dv) h["X-ARS-Device"] = dv;
      r = await fetch("/api/name", { method: "POST", headers: h, credentials: "same-origin", body: JSON.stringify({ name }) });
      d = await r.json().catch(() => ({}));
    } catch {}
    btn.disabled = false;
    if (r && r.ok) { if (d.device) saveDevice(d.device); onSaved(); return; }
    err.hidden = false;
    say(err, d.error === "invalid" ? "choose_another" : "send_failed");
  };
  return box;
}

// Named runs, after joining: "You: Amy · change" while the presenter is on the title page, or the name box
// when there is no usable name yet (first visit, or the AI turned the name down) or "change" was tapped.
let named = false, me = null, editing = false, meKey = null;
function renderMe() {
  const key = [me && me.name, me && me.rejected, me && me.can_change, editing].join("|");
  if (key === meKey) return; // rebuild only on a real change, so typing survives polls
  meKey = key;
  const area = $("me");
  area.textContent = "";
  const needName = !me || me.rejected;
  if (needName || editing) {
    const done = () => { editing = false; meKey = null; showJoined(); tick(); };
    area.append(nameBox(done, needName && !me ? "join_btn" : "save_name", me && !me.rejected ? me.name : "", !!(me && me.rejected)));
    return;
  }
  const line = document.createElement("div");
  line.className = "me-line";
  line.append(say(document.createElement("span"), "you_are", { name: me.name }));
  if (me.can_change) {
    const ch = say(document.createElement("button"), "change");
    ch.type = "button";
    ch.onclick = () => { editing = true; renderMe(); };
    line.append(" \u00b7 ", ch);
  }
  area.append(line);
}
const needsName = () => named && (!me || me.rejected);

async function loadMeta() {
  const r = await fetch("/api/meta", { cache: "no-store", credentials: "same-origin", headers: getDevice() ? { "X-ARS-Device": getDevice() } : {} });
  const m = await r.json();
  UI = m.ui || {};
  const t = $("title");
  t.textContent = m.title_rich ? "" : m.title || "";
  // `math: true` (decisions.md Q41): text and MathML segments, built node by node (never parsed as HTML).
  const mathNode = (n) => {
    if (typeof n === "string") return document.createTextNode(n);
    const e = document.createElementNS("http://www.w3.org/1998/Math/MathML", n[0]);
    for (const [k, v] of Object.entries(n[1])) e.setAttribute(k, v);
    for (const c of n[2]) e.append(mathNode(c));
    return e;
  };
  if (m.title_rich) t.append(...m.title_rich.map((x) => ("m" in x ? mathNode(x.m) : document.createTextNode(x.t))));
  if (m.title) document.title = m.title;
  say($("lbl"), "enter_code");
  if (new URLSearchParams(location.search).get("joined") === "1") {
    $("form").hidden = true; // session code accepted: nothing more to type
    named = !!m.named; me = m.me || null;
    if (named) renderMe();
    if (!needsName()) showJoined(); // named run without a name: ask for one before anything else
  }
  if (new URLSearchParams(location.search).get("err") === "unknown_code") {
    $("err").hidden = false;
    say($("err"), "unknown_code");
  }
}
function showJoined() { $("joined").hidden = false; say($("joined"), "joined"); }

async function pollCurrent() {
  try {
    const c0 = new AbortController();
    const t = setTimeout(() => c0.abort(), 10000); // give up after 10s; the next poll tries again
    const h = getDevice() ? { "X-ARS-Device": getDevice() } : {};
    if (next.key && next.urls.every((u) => loaded.has(u))) h["X-ARS-Ready"] = next.key;
    const r = await fetch("/api/current", { cache: "no-store", credentials: "same-origin", headers: h, signal: c0.signal }).finally(() => clearTimeout(t));
    const c = await r.json();
    if (c.device) saveDevice(c.device);
    next = { key: c.next_key || null, urls: c.next_pictures || [] };
    if (named && "me" in c) {
      me = c.me || null;
      if (!(me && me.can_change)) editing = false;
      if (needsName()) $("joined").hidden = true;
      renderMe(); // shows the name box again if the AI turned the name down
    }
    // Follow the presenter, but a guest still without a usable name stays here to type it first.
    if (c.token && !needsName()) { closeSignals(); location.replace(`/q/${c.token}`); }
    else { loadPictures(next.urls); connectSignals(); } // on the title page: Q1's pictures; listen for the presenter
  } catch {}
}

// Pictures ahead (decisions.md Q42, Q44): one at a time, none while the tab is hidden; the browser cache keeps them.
// A failed one is tried again only when a later poll asks for it. Once every one of them is in, polls carry
// `X-ARS-Ready: <next_key>`.
const loaded = new Set();
let toLoad = [], loading = false, inFlight = null, next = { key: null, urls: [] };
async function loadPictures(urls) {
  toLoad = [...new Set(urls)].filter((u) => u && u !== inFlight && !loaded.has(u));
  if (loading) return;
  loading = true;
  while (toLoad.length) {
    while (document.hidden) await new Promise((res) => document.addEventListener("visibilitychange", res, { once: true }));
    const u = inFlight = toLoad.shift();
    if (await new Promise((res) => { const i = new Image(); i.onload = () => res(true); i.onerror = () => res(false); i.src = u; })) loaded.add(u);
    inFlight = null;
  }
  loading = false;
}

let timer = null;
function tick() {
  clearTimeout(timer); timer = null;
  if (document.hidden) return;
  pollCurrent().finally(() => { if (!document.hidden) timer = setTimeout(tick, 2000); });
}
document.addEventListener("visibilitychange", () => { if (document.hidden) { clearTimeout(timer); timer = null; } else tick(); });

loadMeta().catch(() => {}).then(tick);

// ---------- signals (same lifecycle as audience.js): a speed round opens while this phone waits on the title page ----------
// If the socket cannot be had, it retries quietly and the 2 s polls do all the work.
let sock = null, sockTimer = null, sockTries = 0, sockStable = null;
const NOSIG = "ars_nosignal"; // shared with audience.js: a full server holds this phone off for a minute
const noSignalUntil = () => { try { return +sessionStorage.getItem(NOSIG) || 0; } catch { return 0; } };
const holdSignals = () => { try { sessionStorage.setItem(NOSIG, String(Date.now() + 60000)); } catch {} };
function connectSignals() {
  if (sock || sockTimer || document.hidden || Date.now() < noSignalUntil()) return;
  let ws;
  try { ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/signal`); } catch { return retrySignals(); }
  sock = ws;
  ws.onopen = () => { sockStable = setTimeout(() => { sockTries = 0; }, 5000); };
  ws.onmessage = (e) => {
    try {
      const m = JSON.parse(e.data);
      if (m && m.s === "open" && m.q && !needsName()) { closeSignals(); location.replace(`/q/${m.q}`); }
    } catch {}
  };
  ws.onclose = (e) => {
    clearTimeout(sockStable);
    if (sock !== ws) return;
    sock = null;
    if (e.code === 1013) holdSignals(); else retrySignals();
  };
  ws.onerror = () => { try { ws.close(); } catch {} };
}
function closeSignals() {
  clearTimeout(sockTimer); clearTimeout(sockStable); sockTimer = null;
  const ws = sock; sock = null;
  if (ws) try { ws.close(); } catch {}
}
function retrySignals() {
  if (sockTimer) return;
  const wait = [1000, 2000, 5000][sockTries++] || 10000;
  sockTimer = setTimeout(() => { sockTimer = null; connectSignals(); }, wait);
}
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    clearTimeout(sockTimer); clearTimeout(sockStable); sockTimer = null; sockTries = 0;
    const ws = sock; sock = null;
    if (ws) try { ws.close(); } catch {}
  } else connectSignals();
});
