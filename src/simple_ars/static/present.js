// Presenter screen (design-plan §10.1–10.3). Polls every 1s; all rules are also enforced by the server.

const KEY_STORE = "ars_presenter_key";
let key = new URLSearchParams(location.search).get("key");
if (key) {
  try { sessionStorage.setItem(KEY_STORE, key); } catch {}
  const rest = new URLSearchParams(location.search);
  rest.delete("key");
  history.replaceState(null, "", "/present" + (rest.toString() ? "?" + rest : "")); // keep the key off the projected address bar
} else {
  try { key = sessionStorage.getItem(KEY_STORE); } catch {}
}
// A key typed into the key box is kept in sessionStorage only once the server has taken it, so other frames
// on the same slide page (they share sessionStorage) pick up right keys only.
let keyUnsaved = false;
function saveKey() {
  if (!keyUnsaved || !key) return;
  keyUnsaved = false;
  try { sessionStorage.setItem(KEY_STORE, key); } catch {}
}
function dropKey() {  // the server refused this key: forget it (another frame may already have stored a newer one)
  try { if (sessionStorage.getItem(KEY_STORE) === key) sessionStorage.removeItem(KEY_STORE); } catch {}
  key = null;
  keyUnsaved = false;
}
// In a frame on a slide: tell the page around it that the key it gave is refused (simple-ars was restarted), so it
// can ask once for every slide. The key itself is never sent, and a key typed into the box here is not reported.
function tellRefused() {
  if (window.parent !== window && !keyUnsaved) window.parent.postMessage({ type: "simple-ars:key-refused" }, "*");
}
// What was typed or pasted into the key box: a presenter link, or lines of text with one, gives its key=, "" when no
// link there has one; anything else is the key itself.
function keyFrom(text) {
  const links = text.match(/https?:\/\/[^\s"'<>\u0080-\uffff]+/gi) || text.match(/[^\s"'<>\/\u0080-\uffff]+\/present(\?\S*)?/g);
  if (!links) return text;
  for (const m of links) {
    const link = m === text ? text : m.replace(/[.,;:)\]]+$/, "");  // the end of a sentence
    const k = new URLSearchParams(link.split("#")[0].split("?")[1] || "").get("key");
    if (k) return k;
  }
  return "";
}
// This browser tab's own random id, sent with the key: many people can share one address (a Pinggy tunnel, one
// classroom Wi-Fi), and wrong keys from the others must not pause this screen (decisions.md Q66).
const VISITOR = (() => {
  const store = "ars_visitor";
  try { const v = sessionStorage.getItem(store); if (v && /^[A-Za-z0-9_-]{16,64}$/.test(v)) return v; } catch {}
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);  // works on plain http too (crypto.randomUUID does not)
  const v = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  try { sessionStorage.setItem(store, v); } catch {}
  return v;
})();
// A key the browser cannot put in a header (anything but printable ASCII) can never be right: no fetch with it.
const sendable = (k) => /^[\x21-\x7e]+$/.test(k);
// Too many wrong keys: the server pauses this visitor. That says nothing about the key, so keep it, say so, and
// try again when the pause is over.
let pausedUntil = 0;
function pauseFor(r) {
  pausedUntil = Date.now() + (Number(r.headers.get("Retry-After")) || 60) * 1000;
  askKey("paused");
}
// `?q=<question id>` (a slide that shows this screen; `?q=title` for the title page): open that question as soon as the key is known and before
// the first draw, and again each time the slide comes back on screen. A deck may keep every slide (and so every
// frame) loaded; only the frame that is on screen moves the run. `q` stays in deckQ for the life of the page; it
// is taken off the address after the first goto (a reload of the same slide would only repeat it).
const deckQ = new URLSearchParams(location.search).get("q");
// `&nav=off` (a slide of its own for this question, decisions.md Q74): no Previous and Next buttons, and their keys do
// nothing, so the slide keeps showing its question. It stays on the address, so a reload keeps it. Only this screen
// changes: the server and other presenter screens (Presenter Remote) know nothing about it.
const navOff = new URLSearchParams(location.search).get("nav") === "off";
let gotoId = null;  // set when the frame comes on screen; sent by the next poll
let gotoNoticeUntil = 0, gotoNoticeId = "";

const stage = document.getElementById("stage");
let S = null;          // last presenter state
let etag = null;
let layoutKey = null;  // rebuild the DOM only when this changes
let refs = {};
let inFlight = false;
let clearTimer = null;
let lastOk = Date.now();
let seenRestarts = null, rescanUntil = 0;
const CREDIT_URL = "https://github.com/samsonchen/simple-ars";
// Named mode reveals play once: remember what this page has already shown.
const lobbySeen = new Map(); // name -> how many chips with that name are already on the wall
let lobbyDrawn = false;      // the first draw after a page load shows everyone at once
let podiumShown = null;      // session id whose fastest podium has played
let boardShown = null;       // session id whose scoreboard countdown has played

// ---------- helpers ----------

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

// Question-file text with LaTeX formulas (`math: true`, decisions.md Q41): the server sends `<key>_rich`, a list
// of {t: text} and {m: MathML tree} segments. Built node by node; never parsed as HTML.
const MATHNS = "http://www.w3.org/1998/Math/MathML";
function mathNode(n) {
  if (typeof n === "string") return document.createTextNode(n);
  const e = document.createElementNS(MATHNS, n[0]);
  for (const [k, v] of Object.entries(n[1])) e.setAttribute(k, v);
  for (const c of n[2]) e.append(mathNode(c));
  return e;
}
// An element showing `plain`, or its text and formulas when `segs` is given.
// Titles are cut after two lines (line-clamp). Safari and PowerPoint for Mac (WebKit) count the parts of a bare
// formula as lines too, which put "…" inside it and cut its bottom off; in a box it counts as part of its line.
function mathBox(m) {
  const b = el("span", "mbox");
  b.append(mathNode(m));
  return b;
}
function rich(tag, cls, plain, segs) {
  const n = el(tag, cls, segs ? null : plain);
  if (segs) for (const x of segs) n.append("m" in x ? (tag === "h1" ? mathBox(x.m) : mathNode(x.m)) : document.createTextNode(x.t));
  return n;
}
const optRich = (q, i) => q.options_rich && q.options_rich[i];

function lines(k, vars = {}) {
  const raw = (S && S.ui && S.ui[k]) || [k];
  return raw.map((s) => s.replace(/\{(\w+)\}/g, (_, v) => (v in vars ? vars[v] : "")));
}
// One line, joined with " · " when bilingual (for eyebrows and status text).
const inline = (k, vars) => lines(k, vars).join(" · ");
// Stacked: second language as a smaller second line (for buttons).
function stacked(node, k, vars) {
  const ls = lines(k, vars);
  node.textContent = "";
  node.append(document.createTextNode(ls[0]));
  if (ls[1]) node.append(el("span", "sub", ls[1]));
  return node;
}

// Phones (decisions.md Q48): held sideways, the footer buttons move into touch-sized columns beside the stage;
// held upright, the page asks to turn the phone. Every other screen keeps the stage exactly as before.
const PHONE_SMALL = 0.79;  // below this scale the 56 px buttons are under 44 px
const PHONE_GUTTER = 100;  // at least this much room for the buttons on each side
const coarse = matchMedia("(pointer: coarse)");
// The window size. A phone browser widens its layout viewport (and innerWidth) to fit content wider than the
// screen, such as the unscaled stage; the root element's client size stays the screen's. Same as
// innerWidth/innerHeight on other screens (the page never scrolls, so there are no scroll bars).
const viewW = () => document.documentElement.clientWidth || innerWidth;
const viewH = () => document.documentElement.clientHeight || innerHeight;
function phoneMode() {
  const w = viewW(), h = viewH();
  if (!coarse.matches || Math.min(w / 1280, h / 720) >= PHONE_SMALL) return "";
  return h > w ? "upright" : "side";
}
// The button columns and the turn message are made the first time a phone mode is entered, so other screens
// get no extra nodes.
let sideL = null, sideR = null, turnMsg = null;
function phoneNodes() {
  if (turnMsg) return;
  const box = (id) => { const n = el("div", "phone-col"); n.id = id; return n; };
  sideL = box("side-l");
  sideR = box("side-r");
  turnMsg = el("div");
  turnMsg.id = "turn";
  document.body.append(sideL, sideR, turnMsg);
}
let foot = null, footParts = null, placedMode = null;
// Builders call this instead of appending the footer themselves (a picture page puts it in its overlay).
function mountFoot(l, c, r, parent = stage) {
  if (navOff) { l.replaceChildren(); r.replaceChildren(); }  // the left holds only Previous, the right only Next
  foot = el("div", "foot");
  parent.append(foot);
  footParts = [l, c, r];
  placeFoot();
}
// The same nodes move (never copies), so handlers and the Clear second tap stay as they are.
function placeFoot() {
  if (footParts && document.body.dataset.phone === "side") {
    sideL.replaceChildren(footParts[0]);
    sideR.replaceChildren(footParts[1], footParts[2]);
    return;
  }
  if (footParts) foot.append(...footParts);
  if (sideL) { sideL.textContent = ""; sideR.textContent = ""; }
}
let turnSig = null;
function refreshTurn() {
  if (!turnMsg) return;
  const ready = !!(S && S.ui);
  const q = S && S.question, s = S && S.session, tp = S && S.title_page;
  const state = s ? s.state : "idle";
  const sig = !ready ? "" : q
    ? [q.id, q.type, state, q.read_time, q.title, !!q.title_rich, S.current_index, S.questions.map((x) => x.type).join(","), S.language].join("|")
    : ["tp", tp && tp.title, !!(tp && tp.title_rich), S.language].join("|");
  if (sig === turnSig) return;
  turnSig = sig;
  turnMsg.textContent = "";
  if (!ready) return;
  const box = el("div", "turn-body");
  if (q) {
    const eb = eyebrowNode(q, state);
    if (eb) box.append(eb);
    box.append(q.title ? rich("div", "turn-title", q.title, q.title_rich) : el("div", "turn-title", q.type === "scoreboard" ? inline("top_guests") : ""));
  } else if (tp) {
    box.append(rich("div", "turn-title", tp.title, tp.title_rich));
  }
  box.append(el("div", "turn-line", inline("turn_sideways")));
  turnMsg.append(box);
}

let stageScale = 1;
let cloudSig = null; // redraw the cloud only when the visible terms (or the stage size) change
function fit() {
  const mode = phoneMode(), w = viewW(), h = viewH();
  document.body.dataset.phone = mode;
  if (mode) phoneNodes();
  const s = mode === "side" ? Math.min((w - 2 * PHONE_GUTTER) / 1280, h / 720) : Math.min(w / 1280, h / 720);
  if (s !== stageScale) { stageScale = s; cloudSig = null; }
  stage.style.transform = `translate(${(w - 1280 * s) / 2}px, ${(h - 720 * s) / 2}px) scale(${s})`;
  if (turnMsg) document.body.style.setProperty("--gutter", `${Math.max(PHONE_GUTTER, (w - 1280 * s) / 2)}px`);
  refreshTurn();
  if (mode !== placedMode) {
    placedMode = mode;
    placeFoot();
    // Rebuild for the new mode: list fitting and thumbnail heights run once per build. An armed Clear is lost.
    if (S && !document.body.classList.contains("fatal")) { layoutKey = null; render(); }
  }
}
addEventListener("resize", () => { fit(); if (S) update(); });
fit();

// ---------- network ----------

async function poll(force = false) {
  if (!key) {
    try { key = sessionStorage.getItem(KEY_STORE); } catch {}  // typed in another frame on the same slide page
    if (!key) { askKey(); return; }
    closeKeyBox();
  }
  if (Date.now() < pausedUntil) return;
  if (pausedUntil) { pausedUntil = 0; closeKeyBox(); }
  if (!sendable(key)) { tellRefused(); dropKey(); askKey("wrong"); return; }
  try {
    if (gotoId !== null && !(await sendGoto())) return;
    const headers = { "X-ARS-Key": key, "X-ARS-Visitor": VISITOR };
    if (etag && !force) headers["If-None-Match"] = etag;
    const sent = performance.now();
    const r = await fetch("/api/presenter/state", { headers, cache: "no-store" });
    if (r.status === 429) { pauseFor(r); return; }
    if (r.status === 403) {
      tellRefused();
      dropKey();
      askKey("wrong");
      return;
    }
    saveKey();
    lastOk = Date.now();
    if (r.status === 304) { updateStatus(); return; }
    if (!r.ok) throw new Error(r.status);
    etag = r.headers.get("ETag");
    S = await r.json();
    preloadPictures();
    const q0 = S.question;  // reading counts down the reading time, voting the answer time
    syncDeadline(q0 && (typeof q0.read_left_ms === "number" ? q0.read_left_ms : q0.time_left_ms), performance.now() - sent);
    render();
  } catch {
    updateStatus();
  }
}

// True once the goto is done (or refused for a reason other than the key); false when the key box is shown.
async function sendGoto() {
  const id = gotoId;
  const r = await fetch("/api/presenter/action", {
    method: "POST", cache: "no-store",
    headers: { "X-ARS-Key": key, "X-ARS-Visitor": VISITOR, "Content-Type": "application/json" },
    body: JSON.stringify({ action: "goto", question: id }),
  });
  if (r.status === 429) { pauseFor(r); return false; }
  if (r.status === 403) {  // the key box comes first; the goto follows once the key is right
    tellRefused();
    dropKey();
    askKey("wrong");
    return false;
  }
  saveKey();
  if (r.status === 404) { gotoNoticeId = id; gotoNoticeUntil = Date.now() + 10000; }
  if (gotoId === id) gotoId = null;
  const rest = new URLSearchParams(location.search);
  rest.delete("q");
  history.replaceState(null, "", "/present" + (rest.toString() ? "?" + rest : ""));
  return true;
}

// Countdown: the server sends the time left; we count down on our own performance.now() clock
// (half the round trip is taken off), and never compare Date.now() with server times.
let localDeadline = null, countdownTimer = null, extraPollFor = null;
function formatLeft(ms) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return s < 60 ? String(s) : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
function syncDeadline(ms, rtt) {
  localDeadline = typeof ms === "number" ? performance.now() + ms - rtt / 2 : null;
  extraPollFor = null;
  if (localDeadline === null) { clearInterval(countdownTimer); countdownTimer = null; return; }
  if (!countdownTimer) countdownTimer = setInterval(drawCountdown, 200);
}
function drawCountdown() {
  if (localDeadline === null || !refs.timer) return;
  const left = localDeadline - performance.now();
  if (left <= 0 && !extraPollFor) {
    extraPollFor = refs.reading ? "reading" : "voting";
    setTimeout(() => poll(), (refs.reading ? 300 : 1300) + Math.random() * 200);
  }
  const warn = !refs.reading && Math.ceil(left / 1000) <= 5;  // amber only while voting
  refs.timer.textContent = formatLeft(left);
  refs.timeBox.classList.toggle("warn", warn);
  refs.timeFill.style.width = `${Math.max(0, Math.min(1, left / refs.limitMs)) * 100}%`;
}
// Timed questions: a line under the title that the whole room can read. Before Start it says the limit
// (a quick-fire question says both times); while reading, "Voting starts in" with the big number and a
// shrinking bar; while voting, "Time left" likewise; after Stop, the limit. An answer time of 0 (time_limit
// null: `[0, 0]` or `[r, 0]`) has no limit to show, so there is no line then (null), except the reading time.
function timeBox(q, state) {
  const n = q.time_limit, r = q.read_time;
  if (!n && !(r && (state === "reading" || state === "idle"))) return null;
  const box = el("div", `timebox ${state}`);
  if (state === "reading" || (state === "voting" && n)) {
    refs.timeBox = box;
    refs.reading = state === "reading";
    refs.limitMs = (refs.reading ? q.read_time : q.time_limit) * 1000;
    refs.timer = el("span", "countdown", formatLeft(refs.limitMs));
    const bar = el("div", "timebar");
    refs.timeFill = el("div", "fill");
    bar.append(refs.timeFill);
    box.append(el("span", "lbl", inline(refs.reading ? "voting_starts_in" : "time_left_label")), refs.timer, bar);
  } else if (state === "idle" && r === 0) {
    box.append(el("span", "lbl", inline("speed_round_rule", { a: n })));
  } else if (state === "idle" && r) {
    box.append(el("span", "lbl", n ? inline("quick_fire_rule", { r, a: n }) : inline("reading_rule", { r })));
  } else {
    box.append(el("span", "lbl", inline("time_limit_short", { n: q.time_limit })));
  }
  return box;
}

// Next button label: it warns the room when the next question is quick-fire or a speed round (reading time 0),
// so the host can announce it before anyone sees the question. `time_limit: [0, 0]` is neither: answering
// simply opens, with no countdown.
function nextButton(fn) {
  const nq = S.questions[S.current_index + 1];  // from the title page (index -1) this is the first question
  const k = !nq ? "next" : nq.opens_now ? "next_opens_now" : nq.speed_round ? "next_speed_round" : nq.quick_fire ? "next_quick_fire" : "next";
  const b = stacked(el("button", "btn"), k);
  b.type = "button";
  b.onclick = fn;
  return b;
}

async function act(action, extra = {}) {
  if (inFlight || !S) return;
  if (performance.now() < buttonsReadyAt) return;  // right after the buttons changed, a double click must not hit the new one
  inFlight = true;
  setButtonsDisabled(true);
  try {
    await fetch("/api/presenter/action", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-ARS-Key": key, "X-ARS-Visitor": VISITOR },
      body: JSON.stringify({ action, session_id: S.session ? S.session.id : null, ...extra }), // null on the title page
    });
    // 409 (stale / not_allowed) needs no message: the refreshed state shows the truth.
  } catch {}
  inFlight = false;
  await poll(true);
  setButtonsDisabled(false);
}

function setButtonsDisabled(d) {
  document.querySelectorAll(".foot .btn, .phone-col .btn").forEach((b) => (b.disabled = d));
}

// Keyboard and clicker keys: the same actions as the footer buttons, and only those the footer offers.
// Arrows or Page Up/Down move between items, Enter starts or stops, Up/Down scroll the open answer list.
// While an action is in flight (act waits for the new state from the server) every key is ignored.
function keyAction(code) {
  if (!S) return null;
  if (navOff && code !== "enter") return null;
  const q = S.question, s = S.session;
  const last = S.current_index >= S.questions.length - 1;
  if (!q) return code === "next" ? "next" : null;  // title page: only forward
  if (q.type === "page" || q.type === "scoreboard") {
    return code === "next" ? (last ? null : "next") : code === "prev" ? "prev" : null;
  }
  const state = s ? s.state : "idle";
  if (code === "next") return (state === "idle" || state === "stopped") && !last ? "next" : null;
  if (code === "prev") return state === "idle" || state === "stopped" ? "prev" : null;
  if (code === "enter") return state === "idle" ? "start" : state === "voting" ? "stop" : state === "reading" ? "start_now" : null;
  return null;
}

document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const tag = e.target && e.target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (e.target && e.target.isContentEditable)) return;
  // Enter and Space never click a focused footer button (an armed Clear): Enter does only what keyAction says.
  if (e.key === "Enter" || e.key === " ") e.preventDefault();
  if (e.repeat || inFlight) return;
  const code = { ArrowRight: "next", PageDown: "next", ArrowLeft: "prev", PageUp: "prev", Enter: "enter" }[e.key];
  if (code) {
    const action = keyAction(code);
    if (!action) return;
    e.preventDefault();
    act(action);
    return;
  }
  if (e.key === "ArrowUp" || e.key === "ArrowDown") {
    const box = refs && ((refs.answers && !refs.answers.hidden && refs.answers) || refs.list);
    if (!box || box.scrollHeight <= box.clientHeight) return;
    const row = box.querySelector(".ans");
    e.preventDefault();
    box.scrollTop += (e.key === "ArrowDown" ? 1 : -1) * (row ? row.offsetHeight : 40);
  }
});

// Polling runs only while the page is on screen: in a tab that is not hidden and, inside a slide's frame, while
// the slide is shown (like phones stop while document.hidden). A frame "comes on screen" when at least half of it
// has been visible in the top page for SHOWN_MS (a slide change that shows two frames for a moment sends no goto
// for the one on its way out); each time it does, it sends its `q` again. A goto to the question already shown
// changes nothing on the server, so repeats are harmless.
const SHOWN_MS = 300;
let framed = true;
try { framed = window.top !== window; } catch {}
let inView = false, shown = false, shownTimer = null;
let looping = false, wakeLoop = null;
const active = () => shown && document.visibilityState === "visible";
function wake() { if (wakeLoop) wakeLoop(); }
async function loop() {
  if (looping) { wake(); return; }
  looping = true;
  try {
    while (active()) {
      await poll();
      if (!active()) break;
      await new Promise((res) => { wakeLoop = res; setTimeout(res, keyBox ? 500 : 1000); });
      wakeLoop = null;
    }
  } finally { looping = false; }
}
function setInView(v) {
  inView = v;
  if (!v) {
    clearTimeout(shownTimer); shownTimer = null;
    gotoId = null;  // a slide left before its goto went out does not move the run
    if (shown) { shown = false; wake(); }
    return;
  }
  if (shown || shownTimer) return;
  const come = () => {
    shownTimer = null;
    shown = true;
    if (deckQ !== null) gotoId = deckQ;
    lastOk = Date.now();  // the time off screen is not a lost connection
    loop();
  };
  if (framed) shownTimer = setTimeout(come, SHOWN_MS); else come();
}
document.addEventListener("visibilitychange", () => {
  if (active()) { lastOk = Date.now(); loop(); } else wake();
});
function watchScreen() {
  if (!("IntersectionObserver" in window)) { setInView(true); return; }
  // A full-size fixed box: inside a frame the observer measures it against the top page's viewport, so a
  // display:none frame, or one scrolled away, does not count as visible.
  const probe = document.createElement("div");
  probe.setAttribute("aria-hidden", "true");
  probe.style.cssText = "position:fixed;inset:0;visibility:hidden;pointer-events:none;z-index:-1";
  document.body.append(probe);
  new IntersectionObserver((entries) => {
    const e = entries[entries.length - 1];
    // IntersectionObserver v2 (trackVisibility) would also catch frames hidden by opacity, but Chrome then drops
    // mouse clicks inside a cross-origin frame (found in tools/embed_check.py), so only what this page can see
    // itself is added: visibility:hidden on the page.
    const seen = getComputedStyle(document.documentElement).visibility !== "hidden";
    setInView(e.isIntersecting && e.intersectionRatio >= 0.5 && seen);
  }, { threshold: [0, 0.5, 1] }).observe(probe);
}

// Another frame on the same slide page took the key (it shares sessionStorage): use it here too, at once.
addEventListener("storage", (e) => {
  if (key || e.key !== KEY_STORE || !e.newValue) return;
  if (e.storageArea && e.storageArea !== sessionStorage) return;
  if (keyBox) useKey(e.newValue, false); else key = e.newValue;
});

// ---------- key box (decisions.md Q66) ----------
// No key, or one the server refuses: only a key field and the credit line, nothing else. Polling waits
// while the box is open. The words follow the file's language (the server puts it on <body>).
const KEY_WORDS = {
  label: ["Paste the presenter link, or type the key", "貼上講者連結，或輸入金鑰"],
  go: ["Open", "開啟"],
  show: ["Show the key", "顯示金鑰"],
  hide: ["Hide the key", "隱藏金鑰"],
  wrong: ["That key is not right.", "金鑰不對。"],
  nokey: ["This link has no key. Paste the whole presenter link.", "這個連結沒有金鑰，請貼上完整的講者連結。"],
  paused: ["Too many wrong keys. Try again in a minute.", "錯誤次數太多，請一分鐘後再試。"],
};
let keyBox = false;
function keyWords(k) {
  const lang = document.body.dataset.language;
  const [en, zh] = KEY_WORDS[k];
  return lang === "zh-TW" ? [zh] : lang === "bilingual" ? [en, zh] : [en];
}
function askKey(problem) {
  if (keyBox) return;
  keyBox = true;
  document.body.classList.add("fatal");  // shown even on a phone held upright
  footParts = null;
  placeFoot();
  stage.textContent = "";
  refs = {};
  etag = null;
  S = null;
  layoutKey = null;
  const form = el("form", "keybox");
  const label = el("label", "keybox-label");
  keyWords("label").forEach((t, i) => label.append(el("span", i ? "sub" : null, t)));
  const input = el("input");
  input.type = "password";
  input.autocomplete = "off";
  input.spellcheck = false;
  input.maxLength = 2000;  // a whole link fits
  input.addEventListener("paste", (e) => {  // a text field joins pasted lines: the next line would mix into the key
    const text = e.clipboardData ? e.clipboardData.getData("text") : "";
    if (!/[\r\n]/.test(text.trim())) return;
    e.preventDefault();
    input.value = text.replace(/[\r\n]+/g, " ").trim();
  });
  const row = el("div", "keybox-row");
  const eye = el("button", "keybox-eye");
  eye.type = "button";
  // The eye: drawn here with createElementNS (no files); the slash shows while the key is readable.
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  for (const [k, v] of Object.entries({viewBox: "0 0 24 24", width: "22", height: "22", fill: "none", stroke: "currentColor",
    "stroke-width": "1.75", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true"})) svg.setAttribute(k, v);
  const shape = (tag, attrs) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    svg.append(n);
    return n;
  };
  shape("path", {d: "M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"});
  shape("circle", {cx: "12", cy: "12", r: "3"});
  const slash = shape("path", {d: "M4 4l16 16"});
  eye.append(svg);
  const eyeText = () => {
    const word = keyWords(input.type === "password" ? "show" : "hide").join(" / ");
    eye.setAttribute("aria-label", word);
    eye.title = word;
    eye.setAttribute("aria-pressed", input.type === "password" ? "false" : "true");
    slash.style.display = input.type === "password" ? "none" : "";
  };
  eyeText();
  eye.onclick = () => {  // the field keeps focus and the cursor
    const a = input.selectionStart, b = input.selectionEnd;
    input.type = input.type === "password" ? "text" : "password";
    eyeText();
    input.focus();
    try { input.setSelectionRange(a, b); } catch (e) { /* ignore */ }
  };
  row.append(input, eye);
  label.append(row);
  const btn = el("button", "btn primary");
  keyWords("go").forEach((t, i) => btn.append(i ? el("span", "sub", t) : document.createTextNode(t)));
  btn.type = "submit";
  form.append(label, btn);
  if (problem) {
    const msg = el("p", "keybox-msg");
    msg.setAttribute("role", "alert");
    keyWords(problem).forEach((t, i) => msg.append(el("span", i ? "sub" : null, t)));
    form.append(msg);
  }
  form.onsubmit = (e) => {
    e.preventDefault();
    const typed = input.value.trim();
    if (!typed) return;
    const v = keyFrom(typed);
    if (v) useKey(v, true); else askKeyAgain("nokey");
  };
  const credit = el("div", "status keybox-credit");
  credit.append(creditSpan());
  stage.append(form, credit);
  input.focus();
}

function askKeyAgain(problem) {  // the box is open and stays: show the problem under the field
  closeKeyBox();
  askKey(problem);
}

function closeKeyBox() {
  if (!keyBox) return;
  keyBox = false;
  document.body.classList.remove("fatal");
  stage.textContent = "";
}
// A key typed here (kept once the server takes it) or one another frame stored: go on as if it had been typed,
// with the slide's goto still pending.
function useKey(v, typed) {
  if (!sendable(v)) { askKeyAgain("wrong"); return; }
  pausedUntil = 0;
  key = v;
  keyUnsaved = typed;
  closeKeyBox();
  if (active()) poll(true);  // off screen: the loop polls when the slide is shown again
}

function showFatal(msg) {
  document.body.classList.add("fatal");  // shown even on a phone held upright
  footParts = null;
  placeFoot();  // no buttons left at the sides
  stage.textContent = "";
  const h = el("h1", "title", msg);
  stage.append(h);
}

// ---------- pictures (decisions.md Q42) ----------

// The presenter page runs on the laptop: load every picture of the file once, at start, so each question
// shows at once. The browser keeps them in its cache (the server marks them immutable).
const preloaded = new Map();
function preloadPictures() {
  for (const u of S.pictures || []) {
    if (preloaded.has(u)) continue;
    const img = new Image();
    img.src = u;
    preloaded.set(u, img);
  }
}

function picImg(p) {
  const img = el("img");
  img.alt = "";
  img.src = p.url;
  img.width = p.w;
  img.height = p.h;
  return img;
}
const letterOf = (i) => String.fromCharCode(65 + i);
const isPictureOnly = (q, i) => (q.picture_only || []).includes(i);

// Option tiles for a question with option pictures: the picture (or the text, for an option without one)
// fills the tile, with the letter and any text under it. Columns: up to 4 in a row.
function optionTiles(q) {
  const n = q.options.length, cols = n <= 4 ? n : Math.ceil(n / 2);
  const grid = el("div", "ptiles");
  grid.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;
  grid.style.gridTemplateRows = `repeat(${Math.ceil(n / cols)}, minmax(0, 1fr))`;
  q.options.forEach((o, i) => {
    const tile = el("div", "ptile");
    const pic = el("div", "tpic");
    const p = q.option_images[i];
    if (p) pic.append(picImg(p));
    else { pic.classList.add("text"); pic.append(rich("span", "opt-text", o, optRich(q, i))); }
    const lab = el("div", "tlab");
    lab.append(el("span", "letter", letterOf(i)));
    if (p && !isPictureOnly(q, i)) {
      const t = rich("span", "opt-text", o, optRich(q, i));
      t.title = o;
      lab.append(t);
    }
    tile.append(pic, lab);
    grid.append(tile);
  });
  return grid;
}

// ---------- rendering ----------

function render() {
  refreshTurn();  // the UI text arrives with the first state
  if (!S.question) {
    const tp = S.title_page;
    const k = ["title", tp.title, tp.subtitle, !!tp.title_rich, S.code, S.public_url, S.questions.length, !!S.lobby].join("|");
    if (k !== layoutKey) { layoutKey = k; stopOverlay(); buildTitlePage(); }
    update();
    return;
  }
  const q = S.question, s = S.session;
  const hideNow = (q.hide_results || q.quiz) && s && s.state === "voting";
  const k = [q.id, q.type, s && s.id, s && s.state, hideNow, S.public_url, S.current_index,
    S.questions.map((x) => x.type).join(","), q.title, q.subtitle, (q.options || []).join("\u0001"), !!q.title_rich, S.code, S.language,
    q.image && q.image.url, (q.option_images || []).map((p) => p && p.url).join(","),
    !!S.named, q.answer, !!q.multi, q.word_cloud === false, (q.answers || []).join(","), !!(s && s.fastest && s.fastest.length), q.time_limit, q.read_time,
    JSON.stringify(q.text_lines || null), q.page_image && q.page_image.url].join("|");
  if (k !== layoutKey) {
    layoutKey = k;
    stopOverlay();
    if (q.type === "scoreboard") buildScoreboard(); else if (q.type === "page") buildInfoPage(); else build();
  }
  update();
}

// The same QR code and session code on every screen: they join the talk, not one question,
// and the phone then moves to wherever the presenter is.
function qrImage() {
  const box = el("div", "qrbox");
  if (S.qr) {
    const img = el("img");
    img.alt = "";
    img.src = S.qr;
    box.append(img);
  }
  return box;
}

// Theme logo (only when the question file sets one); null otherwise, so nothing is added.
const LOGO = document.querySelector('meta[name="ars-logo"]')?.content || null;
function logoImg(cls) {
  if (!LOGO) return null;
  const img = el("img", cls);
  img.alt = "";
  img.src = LOGO;
  return img;
}

function codeChip(cls) {
  const chip = el("div", cls);
  chip.append(el("span", "k", inline("code")), document.createTextNode(S.code));
  return chip;
}

// Only the QR code: the address is on the title page and the session code is in the top right corner
// (Samson, 2026-12-24, decisions.md Q75).
function qrBlock(cls) {
  const wrap = el("div", cls);
  wrap.append(qrImage());
  return wrap;
}

// Title page: talk title, the big QR code and the session code. Only [Next ▶].
function buildTitlePage() {
  clearTimeout(clearTimer);
  refs = {};
  cloudSig = null;
  const tp = S.title_page;
  stage.textContent = "";
  refs.banner = el("div", "banner");
  refs.banner.hidden = true;
  stage.append(refs.banner);

  const page = el("div", "title-page");
  const text = el("div", "tp-text");
  const logo = logoImg("logo-title");
  if (logo) text.append(logo);
  text.append(rich("h1", "title", tp.title, tp.title_rich));
  if (tp.subtitle) text.append(rich("div", "subtitle", tp.subtitle, tp.subtitle_rich));
  text.append(el("div", "tp-join", inline("join_scan_or_code")));
  if (S.public_host) text.append(el("div", "tp-url", S.public_host));
  text.append(codeChip("chip tp-code"));
  if (S.lobby) {
    page.classList.add("named");
    const lobby = el("div", "lobby");
    refs.lobbyCount = el("div", "lobby-count");
    refs.lobbyNames = el("div", "lobby-names");
    refs.lobbySig = null;
    lobby.append(refs.lobbyCount, refs.lobbyNames);
    text.append(lobby);
  } else {
    refs.joined = el("div", "lobby-count tp-joined");  // anonymous run: only the number of phones
    text.append(refs.joined);
  }
  page.append(text, qrImage());
  stage.append(page);

  const l = el("div", "l"), c = el("div", "c"), r = el("div", "r");
  r.append(nextButton(() => act("next")));
  mountFoot(l, c, r);
  stage.append(statusRow());
}

// "Question n of m" counts only choice and text questions (the same rule as QuestionFile.number_of);
// null for a scoreboard or an info page, which get no number.
const isQuestion = (x) => x && (x.type === "choice" || x.type === "text");
function questionNumber(index) {
  const qs = S.questions || [];
  if (!isQuestion(qs[index])) return null;
  let n = 0, m = 0;
  qs.forEach((x, i) => { if (isQuestion(x)) { m++; if (i <= index) n++; } });
  return { n, m };
}

// The question line above a title (stage and the phone's turn message): "Question 2 of 5 · Voting".
// A scoreboard's reads "Scoreboard"; an info page has none (null).
function eyebrowNode(q, state) {
  if (q.type === "page") return null;
  const eb = el("div", "eyebrow");
  if (q.type === "scoreboard") { eb.textContent = inline("scoreboard"); return eb; }
  const num = questionNumber(S.current_index);
  if (num) eb.append(document.createTextNode(inline("question_n_of_m", num)));
  const add = (cls, k) => { eb.append(document.createTextNode(" · ")); eb.append(el("span", cls, inline(k))); };
  if (state === "reading") add("live", "quick_fire");
  if (state === "voting" && q.read_time === 0 && q.time_limit) add("live", "speed_round");  // [0, 0] is not one
  if (state === "voting") add("live", "voting");
  if (state === "stopped") add("closed", "voting_closed");
  return eb;
}

let buttonsReadyAt = 0, lastBuiltState = null;
function build() {
  clearTimeout(clearTimer);
  { const st = S.session ? S.session.state : "idle";
    if (lastBuiltState !== null && st !== lastBuiltState) buttonsReadyAt = performance.now() + 600;
    lastBuiltState = st; }
  refs = {};
  cloudSig = null;
  const q = S.question, s = S.session;
  const state = s ? s.state : "idle";
  stage.textContent = "";

  refs.banner = el("div", "banner");
  refs.banner.hidden = true;
  stage.append(refs.banner);

  // Head
  const head = el("div", "head");
  const left = el("div");
  const eb = eyebrowNode(q, state);
  left.append(eb);
  head.append(left);
  const logo = logoImg("logo-corner");
  if (logo) head.append(logo);
  head.append(codeChip("chip"));
  stage.append(head);
  // With a question picture, the title, subtitle and time line sit in a column left of the picture.
  const titleCol = q.image ? el("div", "qtext") : stage;
  titleCol.append(rich("h1", "title", q.title, q.title_rich));
  const sub = q.subtitle ? rich("div", "subtitle", q.subtitle, q.subtitle_rich) : null;
  const sa = q.multi ? el("div", "select-all", inline("select_all")) : null;
  if (sub && sa) { // one line: the subtitle gives way (ellipsis), the select-all hint stays whole
    const row = el("div", "subline");
    row.append(sub, sa);
    titleCol.append(row);
  } else if (sub || sa) titleCol.append(sub || sa);
  refs.timer = null;
  const tb = timeBox(q, state);
  if (tb) titleCol.append(tb);
  if (q.image) {
    const row = el("div", "qhead");
    // The box takes the picture's shape, at most 460x200, so a wide strip leaves no empty band below it.
    const box = el("div", "qimg");
    const k = Math.min(460 / q.image.w, 200 / q.image.h);
    box.style.width = `${Math.round(q.image.w * k)}px`;
    box.style.height = `${Math.round(q.image.h * k)}px`;
    box.append(picImg(q.image));
    row.append(titleCol, box);
    stage.append(row);
  }

  // Body
  const body = el("div", q.image ? "body with-qimg" : "body");
  if (state === "idle" || state === "reading") {
    body.append(qrBlock("idle-left"));
    const pv = el("div", "preview");
    if (q.type === "choice" && q.option_images) {
      pv.classList.add("tiles");
      pv.append(optionTiles(q));
    } else if (q.type === "choice") {
      q.options.forEach((o, i) => {
        const row = el("div", "opt");
        row.append(el("span", "num", String(i + 1)), rich("span", null, o, optRich(q, i)));
        pv.append(row);
      });
    } else {
      pv.append(el("div", "note", inline("open_answer")));
    }
    body.append(pv);
  } else {
    const res = el("div", "results");
    const hideNow = (q.hide_results || q.quiz) && state === "voting";
    const cnt = el("div", "count");
    refs.n = el("span", "n", "0");
    refs.nl = el("span", "l", "");
    cnt.append(refs.n, refs.nl);
    if (hideNow && q.type === "choice") {
      // Results hidden until Stop (quiz or hide_results): show the options, numbered as on the idle
      // screen, but no counts or bars, so the room can read them without seeing how others voted.
      const top = el("div", "hidden-top");
      top.append(cnt, el("div", "hidden-note", inline("results_after_stop")));
      res.append(top);
      let list;
      if (q.option_images) {
        list = el("div", "preview hidden-opts tiles");
        list.append(optionTiles(q));
      } else {
        list = el("div", `preview hidden-opts${q.options.length > 4 ? " two-col" : ""}`);  // 5-8 options: two columns
        q.options.forEach((o, i) => {
          const row = el("div", "opt");
          const txt = rich("span", "opt-text", o, optRich(q, i));
          txt.title = o;
          row.append(el("span", "num", String(i + 1)), txt);
          list.append(row);
        });
      }
      res.append(list);
    } else if (hideNow) {
      const big = el("div", "big-count");
      big.append(cnt);
      big.append(el("div", "hidden-note", inline("results_after_stop")));
      res.append(big);
    } else if (q.type === "text") {
      buildText(res, cnt, state);
    } else {
      res.append(cnt);
      // With option pictures: each label is the letter, a small copy of the picture, then the text.
      const pics = q.option_images;
      const bars = el("div", pics ? "bars lettered" : "bars");
      refs.bars = q.options.map((o, i) => {
        const row = el("div", "bar");
        const isRight = q.quiz && state === "stopped" && (q.answers ? q.answers.includes(i) : q.answer === i);
        const lab = el("div", "lab");
        let words = lab;
        if (pics) {
          lab.append(el("span", "letter", letterOf(i)));
          if (pics[i]) { const th = el("span", "thumb"); th.append(picImg(pics[i])); lab.append(th); }
          words = el("span", "words");
          lab.append(words);
        }
        if (!pics || !isPictureOnly(q, i)) words.append(rich("span", "opt-text", o, optRich(q, i)));
        if (isRight) { row.classList.add("correct"); words.append(el("span", "mark", inline("correct"))); }
        lab.title = o;
        const track = el("div", "track");
        const fill = el("div", "fill");
        track.append(fill);
        const c = el("div", "c", "0");
        const p = el("div", "p", "0%");
        row.append(lab, track, c, p);
        bars.append(row);
        return { fill, c, p };
      });
      res.append(bars);
    }
    body.append(res);
    const col = qrBlock("qrcol");
    if (state === "stopped" && s.fastest && s.fastest.length) buildPodium(col, s);
    body.append(col);
  }
  stage.append(body);

  // Footer: only the buttons allowed in this state are rendered at all.
  const l = el("div", "l"), c = el("div", "c"), r = el("div", "r");
  const last = S.current_index === S.questions.length - 1;
  const btn = (k, cls, fn) => { const b = stacked(el("button", "btn " + (cls || "")), k); b.type = "button"; b.onclick = fn; return b; };
  if (state === "idle" || state === "stopped") {
    l.append(btn("previous", "", () => act("prev"))); // from question 1 it goes back to the title page
    if (!last) r.append(nextButton(() => act("next")));
  }
  if (state === "idle") c.append(btn("start_vote", "primary", () => act("start")));
  if (state === "reading") c.append(btn("start_now", "primary", () => act("start_now")));  // start early
  if (state === "voting") c.append(btn("stop_vote", "primary", () => act("stop")));
  if (state === "stopped") {
    const b = btn("clear_vote", "", () => {
      if (b.classList.contains("armed")) {
        clearTimeout(clearTimer);
        act("clear");
      } else {
        b.classList.add("armed");
        stacked(b, "tap_again_clear");
        clearTimer = setTimeout(() => { b.classList.remove("armed"); stacked(b, "clear_vote"); }, 3000);
      }
    });
    c.append(b);
  }
  mountFoot(l, c, r);

  stage.append(statusRow());
  // Options or bars too tall for the stage (8 options with fractions, decisions.md Q41): shrink the list.
  // Bars with pictures: thumbnails share the free height (26 to 52 px) before the list is shrunk.
  const lettered = stage.querySelector(".body .bars.lettered");
  const sizeThumbs = () => {
    if (!lettered) return;
    const res = lettered.closest(".results"), n = lettered.children.length;
    const free = res.clientHeight - (lettered.offsetTop - res.offsetTop) - (n - 1) * 8;
    lettered.style.setProperty("--thumb-h", `${Math.max(26, Math.min(52, Math.floor(free / n)))}px`);
  };
  sizeThumbs();
  const lists = [...stage.querySelectorAll(".body .preview, .body .bars")].map((l) => [l, l.closest(".results") || l]);
  // A question picture taller than the title column gives way first (keeping its shape, never shorter than
  // the column or 100 px), so a long title, a subtitle and 8 options still fit before the list is shrunk.
  const pic = stage.querySelector(".qhead .qimg"), bodyEl = stage.querySelector(".body");
  const over = () => bodyEl.scrollHeight > bodyEl.clientHeight + 1 || lists.some(([, b]) => b.scrollHeight > b.clientHeight + 1);
  if (pic && over()) {
    const w = pic.offsetWidth, h = pic.offsetHeight;
    const min = Math.min(h, Math.max(100, pic.previousElementSibling.offsetHeight - 12));  // title column less the picture's top margin
    for (let nh = h - 10; over() && nh > min - 10; nh -= 10) {
      const hh = Math.max(min, nh);
      pic.style.height = `${hh}px`;
      pic.style.width = `${Math.round((w * hh) / h)}px`;
      sizeThumbs();
    }
  }
  for (const [list, box] of lists) fitList(list, box);
}

// Zoom a list out in steps, down to 60%, until its box no longer overflows. Runs once per rebuild.
function fitList(list, box) {
  list.style.zoom = "";
  for (let k = 19; box.scrollHeight > box.clientHeight + 1 && k >= 12; k--) list.style.zoom = (k / 20).toFixed(2);
}

function update() {
  const q = S.question, s = S.session;
  drawCountdown();
  if (refs.lobbyNames) updateLobby();
  if (refs.joined) {
    const n = S.joined || 0;
    refs.joined.textContent = n === 1 ? inline("guest_1") : inline("guests_n", { n });
  }
  if (refs.podium && s && s.fastest) updatePodium(s.fastest);
  if (refs.board) updateScoreboard();
  if (s && refs.n) {
    refs.n.textContent = String(s.count);
    refs.nl.textContent = s.people === undefined ? inline(s.count === 1 ? "response" : "responses")
      : s.people !== 1 ? inline("answers_people", { p: s.people })
      : inline(s.count === 1 ? "answer_person" : "answers_person"); // several answers each: count both
    if (refs.cloud && s.results && s.results.terms) updateText(s);
    if (refs.list) updateList(s);
    if (refs.bars && s.results && s.results.counts) {
      const counts = s.results.counts;
      const total = s.count; // voters, not ticks: on a select-all question the percentages add up past 100
      const max = Math.max(1, ...counts);
      counts.forEach((n, i) => {
        const r = refs.bars[i];
        if (!r) return;
        r.fill.style.width = `${(n / max) * 100}%`;
        r.c.textContent = String(n);
        r.p.textContent = total ? `${Math.round((n / total) * 100)}%` : "0%";
      });
    }
  }
  // A restarted Quick Tunnel has a new URL: warn for 30s (tracked on this screen's clock).
  if (seenRestarts === null) seenRestarts = S.tunnel_restarts;
  if (S.tunnel_restarts > seenRestarts) { seenRestarts = S.tunnel_restarts; rescanUntil = Date.now() + 30000; }
  updateBanner();
  updateStatus();
}

function unknownQuestion(id) {
  const lang = document.body.dataset.language;
  const en = `No question with id "${id}" in this file.`, zh = `這個檔案裡沒有 id 為「${id}」的題目。`;
  return lang === "zh-TW" ? zh : lang === "bilingual" ? `${en} ${zh}` : en;
}

function updateBanner() {
  if (!refs.banner || !S) return;
  refs.banner.classList.remove("amber");
  if (S.reload_error) {
    refs.banner.hidden = false;
    refs.banner.textContent = `${inline("reload_error")} ${S.reload_error}`;
  } else if (Date.now() < gotoNoticeUntil) {
    refs.banner.hidden = false;
    refs.banner.classList.add("amber");
    refs.banner.textContent = unknownQuestion(gotoNoticeId);
  } else if (Date.now() < rescanUntil) {
    refs.banner.hidden = false;
    refs.banner.classList.add("amber");
    refs.banner.textContent = inline("tunnel_restarted");
  } else {
    refs.banner.hidden = true;
  }
}

// Status line: live items on the left (rebuilt every poll), the credit link in the center (built once,
// so clicks on it are never lost to a rebuild) and the next-pictures counter on the right. The link opens a new tab so this page keeps running.
function creditSpan() {
  const credit = el("span", "credit", "Simple Audience Response System by Samson Chen, ");
  const a = el("a", null, CREDIT_URL);
  a.href = CREDIT_URL;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  credit.append(a);
  return credit;
}
function statusRow(withCredit = true) {
  const row = el("div", "status");
  refs.status = el("span", "status-items");
  refs.row = row;
  if (!withCredit) { row.append(refs.status); return row; }  // picture pages: status items only
  row.append(refs.status, creditSpan());
  refs.row = row;
  return row;
}

// The one icon on the presenter screen (decisions.md Q30, Q44): an arrow into a tray, drawn in the text color.
const SVGNS = "http://www.w3.org/2000/svg";
function preloadIcon() {
  const svg = document.createElementNS(SVGNS, "svg");
  svg.setAttribute("class", "status-icon");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  for (const d of ["M8 2v8", "M4.5 6.5 8 10l3.5-3.5", "M2.5 10.5v3h11v-3"]) {
    const p = document.createElementNS(SVGNS, "path");
    p.setAttribute("d", d);
    svg.append(p);
  }
  return svg;
}

function updateStatus() {
  updateBanner();
  if (!refs.status || !S) return;
  refs.status.textContent = "";
  const add = (text, cls) => refs.status.append(el("span", cls, text));
  if (serverSilent()) { add("Server not responding…", "warn"); if (refs.overlay) showOverlay(); }
  const ts = S.tunnel_status;
  if (ts === "ready") add("Public URL ready", "ok");
  else if (ts === "unverified") add("Public URL not reachable from this laptop yet", "warn");
  else if (ts === "no_post") add("Public URL may not pass votes — check the tunnel", "warn");
  else if (ts === "lan") add("Same Wi-Fi only (--no-tunnel)", "ok");
  else if (ts === "starting") add("Tunnel starting…", "warn");
  else if (ts === "down") add("Tunnel reconnecting…", "warn");
  if (S.named && S.names_unchecked) add(inline("names_unchecked"), "warn");
  // Next question's pictures on the phones: only while the next question has pictures.
  const pl = S.preload;
  if (!pl) {
    if (refs.counter) { refs.counter.remove(); refs.counter = null; }
  } else {
    if (!refs.counter) {
      refs.counter = el("span", "status-counter");
      refs.counterNum = el("span");
      refs.counter.append(preloadIcon(), refs.counterNum);
      refs.row.append(refs.counter);
    }
    // On the projector only an icon and the numbers, so the audience doesn't wonder what "next pictures" means;
    // the words are in the tooltip and the manual (decisions.md Q44).
    refs.counterNum.textContent = pl.total == null ? String(pl.ready) : `${pl.ready} / ${pl.total}`;
    refs.counter.title = pl.total == null
      ? (pl.ready === 1 ? inline("next_pictures_phone") : inline("next_pictures_phones", { ready: pl.ready }))
      : inline("next_pictures_total", { ready: pl.ready, total: pl.total });
  }
  if (S.question && S.question.type === "text" && !S.ai_off) {  // --ai none: raw answers on purpose, no warning
    if (S.ai_available === false || (S.session && S.session.ai_failed)) add("AI grouping unavailable — showing raw answers", "warn");
    else if (S.ai_available === null) add("AI: checking…", "ok");
  }
}

// ---------- named mode: lobby wall, fastest podium, scoreboard ----------

const secs = (x) => `${Number(x || 0).toFixed(1)} s`;

// Animate a node in after `delay` ms (CSS keyframes; the delay is set inline).
function reveal(node, delay) {
  node.classList.add("reveal");
  node.style.animationDelay = `${delay}ms`;
}

// Title page: "{n} guests" and the newest names. Chips are redrawn only when the list changes; a name
// this page has not drawn before fades in (counted per name, so a second "Amy" fades in too).
function updateLobby() {
  const lobby = S.lobby || { count: 0, names: [] };
  refs.lobbyCount.textContent = lobby.count === 1 ? inline("guest_1") : inline("guests_n", { n: lobby.count });
  const sig = JSON.stringify(lobby.names);
  if (sig === refs.lobbySig) return;
  refs.lobbySig = sig;
  refs.lobbyNames.textContent = "";
  const counted = new Map();
  lobby.names.forEach((name) => {
    const nth = (counted.get(name) || 0) + 1;
    counted.set(name, nth);
    const chip = el("span", "nm", name);
    if (lobbyDrawn && nth > (lobbySeen.get(name) || 0)) chip.classList.add("new");
    refs.lobbyNames.append(chip);
  });
  // More names than fit: drop the oldest, so the newest guests are always on the wall.
  const box = refs.lobbyNames;
  while (box.children.length > 1 && box.scrollHeight > box.clientHeight + 1) box.firstElementChild.remove();
  counted.forEach((n, name) => lobbySeen.set(name, Math.max(n, lobbySeen.get(name) || 0)));
  lobbyDrawn = true;
}

// Stopped round in a named run: a smaller QR code with the five fastest guests under it.
// Rows are 1st to 5th top to bottom; they appear 5th first and 1st last, once per round.
function buildPodium(col, s) {
  col.classList.add("small");
  const box = el("div", "fastest");
  box.append(el("div", "eyebrow", inline(S.question && S.question.quiz ? "fastest_correct" : "fastest")));
  const animate = podiumShown !== s.id;
  podiumShown = s.id;
  const n = s.fastest.length;
  refs.podium = s.fastest.map((f, i) => {
    const row = el("div", i === 0 ? "fr first" : "fr");
    const name = el("span", "nm", f.name);
    const sec = el("span", "sec", secs(f.seconds));
    row.append(el("span", "pl", String(i + 1)), name, sec);
    if (animate) reveal(row, (n - 1 - i) * 400);
    box.append(row);
    return { name, sec };
  });
  col.append(box);
}

function updatePodium(fastest) {
  fastest.forEach((f, i) => {
    const r = refs.podium[i];
    if (!r) return;
    r.name.textContent = f.name;
    r.sec.textContent = secs(f.seconds);
  });
}

// Scoreboard item: top 10 by points, then total time. Places 10 to 4 appear together, then 3, 2 and 1
// 0.8 s apart, once per arrival. Later changes (a guest renames) rewrite the rows in place.
function buildScoreboard() {
  clearTimeout(clearTimer);
  refs = {};
  cloudSig = null;
  const q = S.question, s = S.session;
  stage.textContent = "";
  refs.banner = el("div", "banner");
  refs.banner.hidden = true;
  stage.append(refs.banner);

  const head = el("div", "head");
  const left = el("div");
  left.append(eyebrowNode(q, "idle"));
  const logo = logoImg("logo-corner");
  head.append(left);
  if (logo) head.append(logo);
  head.append(codeChip("chip"));
  stage.append(head);
  stage.append(q.title ? rich("h1", "title", q.title, q.title_rich) : el("h1", "title", inline("top_guests")));
  if (q.subtitle) stage.append(rich("div", "subtitle", q.subtitle, q.subtitle_rich));

  const body = el("div", "body");
  const board = el("div", "board");
  const th = el("div", "sb-row sb-head");
  ["col_place", "col_name", "col_points", "col_time"].forEach((k) => th.append(el("span", null, inline(k))));
  refs.boardRows = el("div", "sb-rows");
  board.append(th, refs.boardRows);
  refs.board = board;
  body.append(board, qrBlock("qrcol"));
  stage.append(body);
  const animate = !!s && boardShown !== s.id;
  if (s) boardShown = s.id;
  drawBoardRows(animate);

  const l = el("div", "l"), c = el("div", "c"), r = el("div", "r");
  const prev = stacked(el("button", "btn"), "previous");
  prev.type = "button";
  prev.onclick = () => act("prev");
  l.append(prev);
  if (S.current_index < S.questions.length - 1) r.append(nextButton(() => act("next")));
  mountFoot(l, c, r);
  stage.append(statusRow());
}

// ---------- info pages (type: page) ----------

// Previous (the title page is before every item) and Next unless this is the last item; no middle button.
function pageFoot(parent) {
  const l = el("div", "l"), c = el("div", "c"), r = el("div", "r");
  const prev = stacked(el("button", "btn"), "previous");
  prev.type = "button";
  prev.onclick = () => act("prev");
  l.append(prev);
  if (S.current_index < S.questions.length - 1) r.append(nextButton(() => act("next")));
  mountFoot(l, c, r, parent);
}

// Text page: the usual top area without the question line, the title, the subtitle and the text block
// (one line per div, `- ` lines as bullets), with the QR code beside it. A title-only page is the same
// without the text block. Picture page: the picture fills the stage, everything else in a fading overlay.
function buildInfoPage() {
  clearTimeout(clearTimer);
  refs = {};
  cloudSig = null;
  const q = S.question;
  stage.textContent = "";
  refs.banner = el("div", "banner");
  refs.banner.hidden = true;
  if (q.page_image) { buildPicturePage(q); return; }
  stage.append(refs.banner);

  const head = el("div", "head");
  head.append(el("div"));
  const logo = logoImg("logo-corner");
  if (logo) head.append(logo);
  head.append(codeChip("chip"));
  stage.append(head);
  stage.append(rich("h1", "title", q.title, q.title_rich));
  if (q.subtitle) stage.append(rich("div", "subtitle", q.subtitle, q.subtitle_rich));

  const body = el("div", "body");
  const text = el("div", "page-text"), list = el("div", "pt-lines");
  for (const line of q.text_lines || []) list.append(rich("div", line.bullet ? "pt-line bullet" : "pt-line", line.text, line.rich));
  text.append(list);
  body.append(text, qrBlock("qrcol"));
  stage.append(body);
  pageFoot(stage);
  stage.append(statusRow());
  fitList(list, text);  // a long text block shrinks, down to 60%
}

// The picture as is, fitted into the 1280x720 stage (object-fit only: the server's w/h are before any EXIF
// rotation). The buttons and the status items sit on top and fade 300 ms after the page opens or the mouse
// last moved; they stay while the mouse is on them. A touch or pen tap shows them for 3 s (no hover there).
const OVERLAY_MS = 300, OVERLAY_TOUCH_MS = 3000;
function buildPicturePage(q) {
  stage.classList.add("picture-page");
  const img = el("img", "page-pic");
  img.alt = "";
  img.src = q.page_image.url + (q.page_image.url.includes("?") ? "&" : "?") + "key=" + encodeURIComponent(key); // a cookie may be missing (key box, frame, other site)
  stage.append(img, refs.banner);

  // Kept clean (Samson, 2026-12-14): no QR, code, logo or credit line, only the buttons and the status items.
  const ov = el("div", "overlay-fade");
  ov.append(el("div", "ov-mid"));
  stage.append(ov);
  refs.overlay = ov;
  pageFoot(ov);
  ov.append(statusRow(false));
  showOverlay(OVERLAY_MS);
}

// Fading overlay. While it is hidden it takes no pointer events, and the pointerdown that brings it back
// (or one right after a pointer move brought it back) is swallowed with its click, so a button that was
// not visible is never pressed.
// While the server is not responding the overlay stays up (the status line says so), and fades again
// 3 s after polls succeed.
let overlayTimer = null, overlayShownAt = 0, swallowClick = false, overOverlay = false, lastTouch = false;
const OVERLAY_GRACE_MS = 350;  // a bit longer than the 300 ms fade-in (.overlay-fade transition in app.css)
const serverSilent = () => Date.now() - lastOk > 4000;
const overlayMs = () => (lastTouch ? OVERLAY_TOUCH_MS : OVERLAY_MS);
function showOverlay(ms = overlayMs()) {
  const ov = refs.overlay;
  if (!ov) return;
  if (ov.classList.contains("hidden")) { ov.classList.remove("hidden"); overlayShownAt = performance.now(); }
  clearTimeout(overlayTimer);
  overlayTimer = setTimeout(() => {
    if (refs.overlay !== ov) return;
    if (serverSilent()) showOverlay(ms);
    else if (!overOverlay) ov.classList.add("hidden");  // resting on a button: the next move off it re-arms the timer
  }, ms);
}
function stopOverlay() {
  clearTimeout(overlayTimer);
  overlayTimer = null;
  swallowClick = false;
  overOverlay = false;
  stage.classList.remove("picture-page");
}
stage.addEventListener("pointermove", (e) => {
  lastTouch = e.pointerType === "touch" || e.pointerType === "pen";
  // By position, not e.target: while the overlay is hidden it takes no pointer events, so the target is the picture.
  overOverlay = !lastTouch && !!refs.overlay && [...refs.overlay.querySelectorAll(".foot .btn, .status-items, .status-counter")].some((n) => {
    const r = n.getBoundingClientRect();
    return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
  });
  showOverlay();
}, true);
stage.addEventListener("pointerleave", () => { overOverlay = false; if (refs.overlay) showOverlay(); });
stage.addEventListener("pointerdown", (e) => {
  const ov = refs.overlay;
  if (!ov) return;
  lastTouch = e.pointerType === "touch" || e.pointerType === "pen";
  swallowClick = ov.classList.contains("hidden") || performance.now() - overlayShownAt < OVERLAY_GRACE_MS;
  if (swallowClick) { e.preventDefault(); e.stopPropagation(); }
  showOverlay();
}, true);
stage.addEventListener("click", (e) => {
  if (!refs.overlay) return;
  if (swallowClick) { swallowClick = false; e.preventDefault(); e.stopPropagation(); }
  showOverlay();
}, true);

function drawBoardRows(animate) {
  const rows = S.scoreboard || [];
  refs.boardRows.textContent = "";
  refs.boardCells = [];
  if (!rows.length) {
    refs.boardRows.append(el("div", "sb-empty", inline("no_scores_yet")));
    return;
  }
  const n = rows.length;
  rows.forEach((r, i) => {
    const row = el("div", i === 0 ? "sb-row first" : "sb-row");
    const cells = [el("span", "pl"), el("span", "nm"), el("span", "pt"), el("span", "tm")];
    row.append(...cells);
    if (animate) {
      // 10..4 at t=0; then the top three one at a time (fewer rows: the countdown starts at once).
      const steps = n > 3 ? 3 - i : n - 1 - i;
      reveal(row, i < 3 ? Math.max(0, steps) * 800 : 0);
    }
    refs.boardRows.append(row);
    refs.boardCells.push(cells);
  });
  fillBoardRows(rows);
}

function fillBoardRows(rows) {
  rows.forEach((r, i) => {
    const [pl, nm, pt, tm] = refs.boardCells[i];
    pl.textContent = String(r.place);
    nm.textContent = r.name;
    pt.textContent = String(r.points);
    tm.textContent = secs(r.seconds);
  });
}

function updateScoreboard() {
  const rows = S.scoreboard || [];
  if (rows.length !== refs.boardCells.length) drawBoardRows(false);
  else fillBoardRows(rows);
}

// ---------- text questions: raw cloud, side list, hidden chips, [Show answers] ----------


function buildText(res, cnt, state) {
  if (S.question.word_cloud === false) { buildList(res, cnt); return; }
  const row = el("div", "count-row");
  row.append(cnt);
  refs.grouping = el("span", "grouping", "");
  row.append(refs.grouping);
  if (state === "stopped") {
    const b = stacked(el("button", "btn small"), "show_answers");
    b.type = "button";
    b.onclick = () => toggleAnswers(b);
    row.append(b);
  }
  res.append(row);

  const wrap = el("div", "textres");
  const cloudBox = el("div", "cloudbox");
  refs.cloud = el("canvas", "cloud");
  refs.cloudEmpty = el("div", "cloud-empty", inline("no_answers_yet"));
  refs.answers = el("div", "answers");
  refs.answers.hidden = true;
  cloudBox.append(refs.cloud, refs.cloudEmpty, refs.answers);
  refs.cloudBox = cloudBox;
  const side = el("div", "side");
  refs.sideHead = el("div", "eyebrow", "");
  refs.sideList = el("div", "side-list");
  side.append(refs.sideHead, refs.sideList);
  wrap.append(cloudBox, side);
  res.append(wrap);

  refs.chips = el("div", "chips");
  res.append(refs.chips);
}

function updateText(s) {
  const r = s.results;
  const visible = r.terms.filter((t) => !t.hidden);
  const sig = JSON.stringify(visible) + "|" + stageScale + "|" + refs.cloudBox.clientWidth + "x" + refs.cloudBox.clientHeight;
  if (sig !== cloudSig) {
    cloudSig = sig;
    drawCloud(visible);
  }
  refs.grouping.textContent = S.ai_busy ? inline(s.sort === "pending" ? "sorting" : "grouping") : "";
  // The sort lands after Stop: re-sort an open [Show answers] list in place.
  if (refs.answers && !refs.answers.hidden && s.sort !== refs.sortSeen) loadAnswers();

  // Side list: AI themes when available, otherwise the most common answers.
  const themes = r.themes || [];
  const items = (themes.length ? themes : visible).slice(0, 6);
  refs.sideHead.textContent = inline(themes.length ? "themes" : "top_answers");
  refs.sideList.textContent = "";
  items.forEach((t) => {
    const li = el("div", "side-item");
    li.append(el("span", "lab", t.label), el("span", "c", String(t.count)));
    refs.sideList.append(li);
  });

  // Hidden-term chips: tap to undo.
  refs.chips.textContent = "";
  if (s.hidden_terms.length) {
    refs.chips.append(el("span", "chips-label", inline("hidden_label")));
    s.hidden_terms.forEach((term) => {
      const c = el("button", "chip-btn", `${term} ✕`);
      c.type = "button";
      c.onclick = () => act("unhide_term", { term });
      refs.chips.append(c);
    });
  }
}

// Word cloud, drawn by our own small layout (design-plan §10.2): words are placed on a spiral from the
// centre, biggest first, without overlapping. A term that merges answers in several languages is drawn
// as its wordings stacked on separate lines inside an ellipse, e.g. "cooking" over "燒飯".
function drawCloud(terms) {
  const canvas = refs.cloud, box = refs.cloudBox;
  const w = box.clientWidth, h = box.clientHeight;
  refs.cloudEmpty.hidden = terms.length > 0;
  refs.cloudHits = [];
  const ratio = (window.devicePixelRatio || 1) * stageScale;
  canvas.width = Math.max(1, Math.round(w * ratio));
  canvas.height = Math.max(1, Math.round(h * ratio));
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, w, h);
  if (!terms.length || w < 10 || h < 10) return;

  // Colours (design-plan §11.3): largest term blue, top ~20% darkest text, middle body, rest secondary.
  const css = getComputedStyle(document.documentElement);
  const v = (name) => css.getPropertyValue(name).trim();
  const n = terms.length;
  const colour = (i) => i === 0 ? v("--blue-400")
    : i < Math.ceil(n * 0.2) ? v("--text-primary")
    : i < Math.ceil(n * 0.6) ? v("--text-body")
    : v("--text-secondary");
  const family = v("--font-sans");
  const LINE = 1.12; // line height for stacked wordings

  const max = terms[0].count;
  const top = n > 40 ? 40 : n > 15 ? 50 : 60;
  const base = (c) => 16 + (top - 16) * Math.sqrt(c / max);

  ctx.font = `700 100px ${family}`;
  const items = terms.map((t, i) => {
    const lines = t.lines && t.lines.length ? t.lines : [t.label];
    return { t, i, lines, w100: Math.max(...lines.map((l) => ctx.measureText(l).width)), ring: lines.length > 1 };
  });
  // Box size at font size s. A ring's ellipse is a bit larger than its text block so the corners stay inside.
  const dims = (it, s) => {
    const tw = (it.w100 * s) / 100, th = it.lines.length * s * LINE;
    if (!it.ring) return { bw: tw, bh: th };
    const a = (tw / 2) * 1.2 + 0.45 * s, b = (th / 2) * 1.25 + 0.35 * s;
    return { bw: 2 * a, bh: 2 * b, a, b };
  };

  // Scale every size so the widest item fits and all items together use at most ~55% of the area.
  let k = 1, area = 0;
  items.forEach((it) => {
    const d = dims(it, base(it.t.count));
    k = Math.min(k, (0.95 * w) / d.bw, (0.95 * h) / d.bh);
    area += (d.bw + 6) * (d.bh + 6);
  });
  k = Math.min(k, Math.sqrt((0.55 * w * h) / area));

  // Greedy spiral placement, biggest first. If anything is left without room, try again a bit smaller
  // (up to 6 times) so every term gets drawn; the last try keeps whatever fits.
  const GAP = 5, aspect = w / h;
  const layout = (k) => {
    const placed = [], out = [];
    // Collision shapes: words are rectangles, circled terms are ellipses (so words can sit in the empty
    // corners around a circle). Rect vs ellipse is exact: scale so the ellipse becomes a unit circle and
    // test the rectangle's nearest point. Two ellipses are compared by their bounding boxes.
    const rectsApart = (A, B) => A.x + A.w + GAP <= B.x || B.x + B.w + GAP <= A.x || A.y + A.h + GAP <= B.y || B.y + B.h + GAP <= A.y;
    const rectClearOfEllipse = (R, E) => {
      const px = Math.max(R.x - GAP, Math.min(E.cx, R.x + R.w + GAP));
      const py = Math.max(R.y - GAP, Math.min(E.cy, R.y + R.h + GAP));
      return ((px - E.cx) / E.a) ** 2 + ((py - E.cy) / E.b) ** 2 > 1;
    };
    // Two ellipses: apart if no point on either outline (pushed out by GAP) lies inside the other one.
    // 36 points per outline is plenty at these sizes.
    const inside = (E, x, y) => ((x - E.cx) / E.a) ** 2 + ((y - E.cy) / E.b) ** 2 <= 1;
    const outlineInside = (E, F) => {
      for (let i = 0; i < 36; i++) {
        const t = (i / 36) * Math.PI * 2;
        if (inside(F, E.cx + (E.a + GAP) * Math.cos(t), E.cy + (E.b + GAP) * Math.sin(t))) return true;
      }
      return inside(F, E.cx, E.cy);
    };
    const apart = (A, B) => {
      if (rectsApart(A, B)) return true;
      if (A.e && B.e) return !outlineInside(A.e, B.e) && !outlineInside(B.e, A.e);
      if (A.e) return rectClearOfEllipse(B, A.e);
      if (B.e) return rectClearOfEllipse(A, B.e);
      return false;
    };
    const shape = (x, y, d) => ({ x, y, w: d.bw, h: d.bh, e: d.a ? { cx: x + d.bw / 2, cy: y + d.bh / 2, a: d.a, b: d.b } : null });
    const free = (x, y, d) => {
      if (x < 0 || y < 0 || x + d.bw > w || y + d.bh > h) return false;
      const c = shape(x, y, d);
      return placed.every((p) => apart(c, p));
    };
    for (const it of items) {
      const s = Math.max(11, base(it.t.count) * k), d = dims(it, s);
      let spot = null;
      const rMax = (h + d.bh + d.bw / aspect) / 2; // past this the spiral is outside the box
      // Archimedean spiral r = 1.4·θ (rings ~9px apart), stepping about 6px along the curve.
      for (let ang = 0, r = 0; !spot; ang += Math.min(0.5, 6 / (r * aspect + 1)), r = ang * 1.4) {
        if (r > rMax) break;
        const x = w / 2 + r * Math.cos(ang) * aspect - d.bw / 2;
        const y = h / 2 + r * Math.sin(ang) - d.bh / 2;
        if (free(x, y, d)) spot = { x, y };
      }
      if (!spot) continue;
      placed.push(shape(spot.x, spot.y, d));
      out.push({ it, s, d, x: spot.x, y: spot.y });
    }
    return out;
  };
  let boxes = layout(k);
  for (let tries = 0; tries < 6 && boxes.length < items.length; tries++) {
    k *= 0.88;
    boxes = layout(k);
  }

  for (const { it, s, d, x, y } of boxes) {
    const cx = x + d.bw / 2, cy = y + d.bh / 2, c = colour(it.i);
    ctx.fillStyle = c;
    ctx.font = `700 ${s}px ${family}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const y0 = cy - ((it.lines.length - 1) * s * LINE) / 2;
    it.lines.forEach((line, j) => ctx.fillText(line, cx, y0 + j * s * LINE));
    if (it.ring) {
      ctx.save();
      ctx.globalAlpha = 0.55;
      ctx.strokeStyle = c;
      ctx.lineWidth = Math.max(1.5, s * 0.06);
      ctx.beginPath();
      ctx.ellipse(cx, cy, d.a, d.b, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
    refs.cloudHits.push({ x, y, w: d.bw, h: d.bh, label: it.t.label });
  }

  // Click a word (or a circle) to hide it from the projector. The stage is CSS-scaled, so map the pointer
  // from screen pixels back to canvas pixels.
  const hitAt = (e) => {
    const r = canvas.getBoundingClientRect();
    const x = ((e.clientX - r.left) * w) / r.width, y = ((e.clientY - r.top) * h) / r.height;
    return (refs.cloudHits || []).find((b) => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
  };
  canvas.onmousemove = (e) => { canvas.style.cursor = hitAt(e) ? "pointer" : "default"; };
  canvas.onclick = (e) => { const b = hitAt(e); if (b) act("hide_term", { term: b.label }); };
}

async function toggleAnswers(btn) {
  const panel = refs.answers;
  if (!panel.hidden) {
    panel.hidden = true;
    stacked(btn, "show_answers");
    return;
  }
  stacked(btn, "hide_answers");
  panel.hidden = false;
  await loadAnswers();
}

// Fills [Show answers]. With sort_answers, the server sends them in the AI's order: numbered, the picked
// ones first and highlighted, then "Other answers". Without it, the oldest first, as before.
async function loadAnswers() {
  const panel = refs.answers;
  refs.sortSeen = S.session ? S.session.sort : null;
  const seq = refs.ansSeq = (refs.ansSeq || 0) + 1; // only the latest request may fill the list
  try {
    const r = await fetch(`/api/presenter/answers?session_id=${S.session.id}`, { headers: { "X-ARS-Key": key, "X-ARS-Visitor": VISITOR }, cache: "no-store" });
    const data = await r.json();
    if (seq !== refs.ansSeq || panel !== refs.answers) return;
    const sort = data.sort || { status: null, brief: "", picked: 0 };
    const shown = (data.answers || []).filter((a) => !a.hidden);
    const hidden = (data.answers || []).filter((a) => a.hidden);
    panel.textContent = "";
    const head = sort.status === "done" ? sort.brief : sort.status === "pending" ? inline("sorting")
      : sort.status === "failed" ? inline("sort_failed") : "";
    if (head) panel.append(el("div", "eyebrow ans-head", head));
    const numbered = sort.status === "done";
    const nPicked = shown.filter((a) => a.picked).length;
    shown.forEach((a, i) => {
      if (numbered && nPicked && i === nPicked && i < shown.length) panel.append(el("div", "ans-divider", inline("other_answers")));
      const row = el("div", a.picked ? "ans picked" : "ans");
      if (numbered) row.append(el("span", "ans-n", String(i + 1)));
      if (a.name) row.append(el("span", "ans-name", a.name));
      row.append(document.createTextNode(a.text));
      panel.append(row);
    });
    if (hidden.length) {
      const d = el("details", "ans-hidden");
      d.append(el("summary", null, `${inline("hidden_n")} (${hidden.length})`));
      hidden.forEach((a) => {
        const row = el("div", "ans");
        if (a.name) row.append(el("span", "ans-name", a.name));
        row.append(document.createTextNode(a.text));
        d.append(row);
      });
      panel.append(d);
    }
    if (!shown.length && !hidden.length) panel.append(el("div", "ans", inline("no_answers_yet")));
  } catch {
    if (seq !== refs.ansSeq || panel !== refs.answers) return;
    refs.sortSeen = undefined; // try again at the next poll
    panel.textContent = "";
    panel.append(el("div", "ans", "Couldn't load answers."));
  }
}

// ---------- text questions with `word_cloud: false`: the answer list ----------

// The box that holds the cloud holds a scrolling list instead (no canvas, no side list). Tapping a row hides
// it from the projector; hidden rows sit under "Hidden" at the end, where a tap brings them back.
function buildList(res, cnt) {
  const row = el("div", "count-row");
  row.append(cnt);
  refs.checking = el("span", "checking", "");  // "3 being checked": answers waiting for the AI check
  refs.grouping = el("span", "grouping", "");  // "Sorting…" while a sort call runs
  row.append(refs.checking, refs.grouping);
  res.append(row);
  const box = el("div", "listbox");
  refs.listHead = el("div", "eyebrow ans-head");
  refs.listHead.hidden = true;
  refs.list = el("div", "anslist");
  box.append(refs.listHead, refs.list);
  res.append(box);
  refs.listSig = null;
}

// Reload only when something in the list can have changed: answers in, the AI check, a sort, a hide.
function updateList(s) {
  const pending = s.pending || 0;
  refs.checking.textContent = pending > 0 ? inline("checking_n", { n: pending }) : "";
  refs.grouping.textContent = s.sort_busy ? inline("sorting") : "";
  const sig = [s.id, s.count, pending, s.sort, !!s.sort_busy, (s.hidden_answers || []).join(",")].join("|");
  if (sig === refs.listSig) return;
  refs.listSig = sig;
  loadList();
}

async function loadList() {
  const list = refs.list, sid = S.session.id;
  const seq = refs.listSeq = (refs.listSeq || 0) + 1;  // only the latest request may fill the list
  let data;
  try {
    const r = await fetch(`/api/presenter/answers?session_id=${sid}`, { headers: { "X-ARS-Key": key, "X-ARS-Visitor": VISITOR }, cache: "no-store" });
    if (!r.ok) throw new Error(r.status);
    data = await r.json();
  } catch {
    if (seq === refs.listSeq && list === refs.list) refs.listSig = null;  // try again at the next poll
    return;
  }
  if (seq !== refs.listSeq || list !== refs.list) return;
  fillList(list, data);
}

// Newest first, or the AI's order with the newest answers since the last sort on top. Whenever a sort exists
// its brief heads the list, and the sorted rows are numbered with the picked ones first and highlighted.
function fillList(list, data) {
  const sort = data.sort || { status: null, brief: "", picked: 0 };
  const answers = data.answers || [];
  const shown = answers.filter((a) => !a.hidden), hidden = answers.filter((a) => a.hidden);
  const sorted = shown.some((a) => a.rank != null);
  const head = sort.brief || (!sorted && sort.status === "failed" ? inline("sort_failed") : "");
  refs.listHead.textContent = head;
  refs.listHead.hidden = !head;

  // Keep the scroll: at the top it stays at the top (new answers come into view); scrolled down, the row
  // at the top of the box stays where it is while rows are added above it.
  const anchor = list.scrollTop > 0 ? [...list.querySelectorAll(".ans[data-id]")].find((r) => r.offsetTop + r.offsetHeight > list.scrollTop) : null;
  const anchorId = anchor && anchor.dataset.id, anchorGap = anchor ? anchor.offsetTop - list.scrollTop : 0;
  const wasOpen = !!list.querySelector("details[open]"), oldTop = list.scrollTop;

  list.textContent = "";
  const rowFor = (a, cls, action) => {
    const row = el("div", cls);
    row.dataset.id = a.id;
    if (a.name) row.append(el("span", "ans-name", a.name));
    row.append(document.createTextNode(a.text));
    if (action) row.onclick = () => act(action, { answer: a.id });
    return row;
  };
  let n = 0;
  const nPicked = shown.filter((a) => a.picked).length;
  for (const a of shown) {
    const ranked = a.rank != null;
    if (ranked && nPicked && n === nPicked) list.append(el("div", "ans-divider", inline("other_answers")));
    const row = rowFor(a, ranked ? (a.picked ? "ans picked" : "ans") : sorted ? "ans new" : "ans", "hide_answer");
    if (ranked) { n++; row.prepend(el("span", "ans-n", String(n))); }
    list.append(row);
  }
  if (hidden.length) {
    const d = el("details", "ans-hidden");
    d.open = wasOpen;
    d.append(el("summary", null, `${inline("hidden_n")} (${hidden.length})`));
    // An answer the AI check hid stays hidden: only the presenter's own hides can be undone.
    hidden.forEach((a) => d.append(a.moderated ? rowFor(a, "ans locked", null) : rowFor(a, "ans", "unhide_answer")));
    list.append(d);
  }
  if (!shown.length && !hidden.length) list.append(el("div", "list-empty", inline("no_answers_yet")));

  const again = anchorId && [...list.querySelectorAll(".ans[data-id]")].find((r) => r.dataset.id === anchorId && r.offsetHeight);
  list.scrollTop = again ? again.offsetTop - anchorGap : oldTop;  // the anchor row was hidden: same place
}

watchScreen();
