// Audience question page (design-plan §10.4). Never shows results. Never opens or targets other tabs.
// When the presenter moves to another question, this tab follows by itself (Samson, 2026-12-02).

// ---------- shared helpers (kept inline: one JS module per page) ----------
const DID = "ars_did";
const getDevice = () => { try { return localStorage.getItem(DID); } catch { return null; } };
const saveDevice = (id) => { try { localStorage.setItem(DID, id); } catch {} };
function headers(extra = {}) {
  const h = { ...extra };
  const d = getDevice();
  if (d) h["X-ARS-Device"] = d;
  return h;
}
let UI = {};
const fill = (ls, vars = {}) => ls.map((l) => l.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)));
function say(node, key, vars) {
  const ls = fill(UI[key] || [key], vars);
  node.textContent = "";
  node.append(document.createTextNode(ls[0]));
  if (ls[1]) { const s = document.createElement("span"); s.className = "sub"; s.textContent = ls[1]; node.append(s); }
  return node;
}
// Every request gives up after 10s, so a frozen laptop or tunnel is noticed quickly and retried.
function fetchT(url, opts = {}, ms = 10000) {
  const c = new AbortController();
  const t = setTimeout(() => c.abort(), ms);
  return fetch(url, { ...opts, signal: c.signal }).finally(() => clearTimeout(t));
}
// Wait ms, then (if the tab is hidden) until it is visible again: no work while hidden.
const pause = (ms) => new Promise((res) => setTimeout(res, ms)).then(() => document.hidden && new Promise((res) => {
  const f = () => { if (!document.hidden) { document.removeEventListener("visibilitychange", f); res(); } };
  document.addEventListener("visibilitychange", f);
}));
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}
// Question-file text with LaTeX formulas (`math: true`, decisions.md Q41): `<key>_rich` is a list of {t: text}
// and {m: MathML tree} segments, built node by node (never parsed as HTML).
function mathNode(n) {
  if (typeof n === "string") return document.createTextNode(n);
  const e = document.createElementNS("http://www.w3.org/1998/Math/MathML", n[0]);
  for (const [k, v] of Object.entries(n[1])) e.setAttribute(k, v);
  for (const c of n[2]) e.append(mathNode(c));
  return e;
}
const richNodes = (segs) => segs.map((x) => ("m" in x ? mathNode(x.m) : document.createTextNode(x.t)));
function richInto(node, plain, segs) {
  node.textContent = segs ? "" : plain;
  if (segs) node.append(...richNodes(segs));
  return node;
}
// Replace each `mark` in node's text with the segments (for {answer} inside a UI sentence).
function swapIn(node, mark, segs) {
  const w = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  const hits = [];
  while (w.nextNode()) if (w.currentNode.data.includes(mark)) hits.push(w.currentNode);
  for (const t of hits) {
    const parts = t.data.split(mark);
    const out = [document.createTextNode(parts[0])];
    for (const p of parts.slice(1)) out.push(...richNodes(segs), document.createTextNode(p));
    t.replaceWith(...out);
  }
}
// Poll while visible; no timers at all while hidden.
function visiblePoll(fn, ms) {
  let timer = null, running = false, again = false;
  async function tick() {
    clearTimeout(timer); timer = null;
    if (document.hidden) return;
    if (running) { again = true; return; }
    running = true;
    try { await fn(); } catch {}
    running = false;
    if (again) { again = false; return tick(); }
    if (!document.hidden) timer = setTimeout(tick, ms);
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { clearTimeout(timer); timer = null; } else tick();
  });
  tick();
  return tick;
}

// Pictures ahead (decisions.md Q42, Q44): this question's own, then the next question's, also during the vote;
// one at a time, none while the tab is hidden; the browser cache keeps them. A failed one is tried again only
// when a later poll asks for it. Once every next picture is in, polls carry `X-ARS-Ready: <next_key>`.
const loaded = new Set();
let toLoad = [], loading = false, inFlight = null;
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
const readyKey = (d) => (d && d.next_key && (d.next_pictures || []).every((u) => loaded.has(u)) ? d.next_key : null);

// ---------- pictures: shown in proportion, never enlarged, at most `vh` of the screen high ----------
function picture(p, vh) {
  const img = el("img");
  img.alt = ""; img.width = p.w; img.height = p.h; img.src = p.url; // width/height reserve the space before it loads
  img.style.width = vh ? `min(100%, ${p.w}px, ${(vh * p.w / p.h).toFixed(2)}vh)` : `min(100vw, ${(100 * p.w / p.h).toFixed(2)}vh)`;
  return img;
}
// A picture is its own button, just as big as the picture: tapping it opens the zoom view and never selects or
// sends a vote.
function picButton(p, cls, vh) {
  const b = el("button", cls), img = picture(p, vh);
  b.type = "button";
  b.style.width = img.style.width; img.style.width = "100%";
  b.append(img);
  b.onclick = (e) => { e.stopPropagation(); zoom(p); };
  return b;
}
// Zoom view: the picture fitted to the screen, pinch to zoom (1-6x), drag to pan; Close or a tap outside closes it.
function zoom(p) {
  const box = el("div", "zoom"), img = picture(p), close = say(el("button", "close"), "close");
  close.type = "button";
  box.append(img, close);
  const pts = new Map();
  let s = 1, x = 0, y = 0, last = null, moved = false;
  box.onpointerdown = (e) => { if (!pts.size) moved = false; pts.set(e.pointerId, [e.clientX, e.clientY]); last = null; };
  box.onpointermove = (e) => {
    const prev = pts.get(e.pointerId);
    if (!prev) return;
    pts.set(e.pointerId, [e.clientX, e.clientY]);
    const [a, b] = [...pts.values()];
    if (b) {
      const d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (last) s = Math.min(6, Math.max(1, s * d / last));
      last = d;
    } else if (s > 1) { x += e.clientX - prev[0]; y += e.clientY - prev[1]; }
    else return;
    moved = true;
    if (s === 1) x = y = 0;
    img.style.transform = `translate(${x}px, ${y}px) scale(${s})`;
  };
  box.onpointerup = box.onpointercancel = (e) => { pts.delete(e.pointerId); last = null; };
  box.onclick = (e) => { if (!moved && e.target !== img) box.remove(); };
  document.body.append(box);
}
const letterOf = (i) => String.fromCharCode(65 + i);
// Option buttons. With option pictures (decisions.md Q42): lettered tiles in 2 columns, each a picture button
// (zoom) above a select button with the letter and the text (none for picture-only options). The white area
// around the picture selects, like the letter.
function optionButtons(q) {
  const pics = q.option_images, only = q.picture_only || [];
  const list = el("div", pics ? "opts tiles" : "opts");
  const btns = q.options.map((o, i) => {
    const b = el("button", "opt");
    b.type = "button";
    const rich = q.options_rich && q.options_rich[i];
    if (!pics) { list.append(richInto(b, o, rich)); return b; }
    b.append(el("span", "letter", letterOf(i)));
    if (!only.includes(i)) b.append(richInto(el("span"), o, rich));
    const tile = el("div", "tile");
    if (pics[i]) {
      const area = el("div", "area");
      area.append(picButton(pics[i], "pic", 25));
      area.onclick = () => b.click(); // does nothing while the option is disabled
      tile.append(area);
    }
    tile.append(b);
    list.append(tile);
    return b;
  });
  return [list, btns];
}

// ---------- page ----------
// Theme logo (only when the question file sets one): first thing on the page, above the title.
const logoMeta = document.querySelector('meta[name="ars-logo"]');
if (logoMeta) { const img = document.createElement("img"); img.className = "logo"; img.alt = ""; img.src = logoMeta.content; document.querySelector("main").prepend(img); }
const token = location.pathname.split("/").filter(Boolean).pop();
const $ = (id) => document.getElementById(id);
const content = $("content"), note = $("note");

let S = null, etag = null, viewKey = null, sending = false, selected = null, haveUI = false, lastSession, pendingNote = null;
let noteKey = null, failedPolls = 0, editingName = false, needName = false, meKey = null, titleKey = null;

// Problems that fix themselves are handled here, without asking the audience to do anything:
// after 2 failed polls in a row a small "Reconnecting…" note shows, and it goes away on the next good poll.
async function refreshSafe() {
  try {
    await refresh();
    failedPolls = 0;
    connectSignals(); // after the first good answer; does nothing when already open or waiting to retry
    if (noteKey === "reconnecting") setNote(null);
  } catch {
    failedPolls++;
    if (failedPolls >= 2 && !sending && (!noteKey || noteKey === "reconnecting")) setNote("reconnecting");
  }
}

// Countdown line: counts down on performance.now() (half the round trip taken off); redraws the one text
// node every 200 ms and not at all while the tab is hidden. It never triggers a re-render.
let localDeadline = null, countdownTimer = null, extraPollFor = null;
function syncDeadline(ms, rtt) {
  localDeadline = typeof ms === "number" ? performance.now() + ms - rtt / 2 : null;
  extraPollFor = null;
  startCountdown();
}
function startCountdown() {
  clearInterval(countdownTimer); countdownTimer = null;
  const t = $("timer");
  if (localDeadline === null) {
    // Before Start, a timed question says so: "Time limit: 20 seconds" (quick-fire: both times).
    const q = S && S.status === "idle" && S.question;
    const n = q && q.time_limit; // null: no limit on the answer (time_limit: [r, 0] or [0, 0])
    const r = q && q.read_time;
    let shown = true;
    if (n && r === 0) say(t, "speed_round_rule", { a: n });
    else if (n && r) say(t, "quick_fire_rule", { r, a: n });
    else if (n) say(t, "time_limit_short", { n });
    else if (r) say(t, "reading_rule", { r });
    else shown = false;
    t.hidden = !shown;
    return;
  }
  if (document.hidden) return;
  drawCountdown();
  countdownTimer = setInterval(drawCountdown, 200);
}
function drawCountdown() {
  const s = Math.max(0, Math.ceil((localDeadline - performance.now()) / 1000));
  if (s === 0 && S && !extraPollFor && !document.hidden) {
    // One extra poll just after the countdown ends (the server waits 1 s of grace before it stops), so the change shows promptly.
    extraPollFor = S.status;
    setTimeout(() => { if (!document.hidden) poll(); }, (S.status === "reading" ? 300 : 1300) + Math.random() * 200);
  }
  const t = $("timer");
  const shown = s < 60 ? String(s) : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  if (S && S.status === "reading") say(t, "reading_in", { t: shown });
  else say(t, s < 60 ? "time_left_s" : "time_left_m", { t: shown });
  t.hidden = false;
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) startCountdown(); else { clearInterval(countdownTimer); countdownTimer = null; } });

const ahead = (q) => loadPictures([q.image && q.image.url, ...(q.option_images || []).map((p) => p && p.url), ...(S.next_pictures || [])]);
async function refresh() {
  const h = headers();
  if (etag && haveUI) h["If-None-Match"] = etag;
  const rk = readyKey(S); // a 304 has no body: the last state's next_key and next_pictures still hold
  if (rk) h["X-ARS-Ready"] = rk;
  const sent = performance.now();
  const r = await fetchT(`/api/q/${token}/state${haveUI ? "" : "?ui=1"}`, { headers: h, cache: "no-store", credentials: "same-origin" });
  if (r.status === 304) { if (S && S.question) ahead(S.question); return; }
  if (!r.ok && r.status !== 404) throw new Error(`HTTP ${r.status}`); // e.g. a Cloudflare 429/5xx page: try again next poll
  const data = await r.json();
  if (data.ui) { UI = data.ui; haveUI = true; }
  if (r.status === 200 && data.v < signalV) return; // a poll answered before a signal we already applied
  if (r.status === 404) { $("title").textContent = ""; titleKey = null; S = null; syncDeadline(null, 0); showOnly("unknown_question"); return; }
  if (data.device) saveDevice(data.device);
  etag = r.headers.get("ETag");
  S = data;
  syncDeadline(data.status === "reading" ? data.read_left_ms : data.time_left_ms, performance.now() - sent);
  render();
}

function showOnly(key, cls = "") {
  content.textContent = "";
  content.append(say(el("div", "msg " + cls), key));
}

// Quiz question, after Stop: this guest's own result (nothing about other guests).
function showResult(you) {
  content.textContent = "";
  const key = you.correct ? "you_correct" : you.answered ? "you_wrong" : "you_none";
  const mark = "\u0001";
  // Lettered question: "B · text" (just "B" for a picture-only option, whose text is its letter).
  const lt = you.letter && you.letter !== you.answer ? `${you.letter} · ` : "";
  const card = say(el("div", "msg " + (you.correct ? "ok" : "warn")), key, { s: you.seconds == null ? "" : you.seconds.toFixed(1), answer: you.answer_rich ? mark : lt + you.answer });
  if (you.answer_rich) swapIn(card, mark, lt ? [{ t: lt }, ...you.answer_rich] : you.answer_rich);
  content.append(card);
  if (S.named && you.place != null) {
    const k = you.points === 1 ? "you_place_1" : "you_place";
    content.append(say(el("div", "msg"), k, { place: you.place, points: you.points }));
  }
}

// On an info page the tab shows the talk title (as on the landing page), never the page's title.
let talkTitle = null;
function pageTabTitle() {
  if (talkTitle) { document.title = talkTitle; return; }
  fetchT("/api/meta", { credentials: "same-origin" }).then((r) => r.json()).then((m) => {
    talkTitle = m.title || "";
    if (talkTitle && S && S.question && S.question.type === "page") document.title = talkTitle;
  }).catch(() => {});
}

function setNote(key) {
  noteKey = key || null;
  if (!key) { note.hidden = true; return; }
  note.hidden = false;
  say(note, key);
}

function render() {
  // The presenter is on another question: follow (same tab, no history entry). This one is closed anyway;
  // an unsent answer is dropped. On the title page there is nowhere to go, so stay.
  if (S.current && S.current.token) { closeSignals(); location.replace(`/q/${S.current.token}`); return; }
  const q = S.question;
  ahead(q);
  const tk = [q.title, q.subtitle, !!q.title_rich, JSON.stringify(q.image || null)].join("\u0001");
  if (tk !== titleKey) {
    titleKey = tk;
    richInto($("title"), q.title, q.title_rich);
    $("title").hidden = q.type === "page"; // an info page does not go to the audience: no title line
    if (q.type === "page") pageTabTitle(); else document.title = q.title;
    const sub = $("subtitle");
    sub.hidden = !q.subtitle;
    richInto(sub, q.subtitle || "", q.subtitle_rich);
    const old = document.querySelector(".qpic");
    if (old) old.remove();
    if (q.image) sub.after(picButton(q.image, "qpic", 40));
  }
  const named = !!S.named && q.type !== "scoreboard";
  const me = S.me || null;
  needName = named && (!me || me.rejected);
  if (!(me && me.can_change)) editingName = false; // names stay put during the questions
  const showBox = named && (needName || editingName);
  // On an info page latecomers can still give a name; guests who have one see only the waiting card.
  const meShown = named && (q.type !== "page" || showBox);

  // Rebuild only when the view really changes, so typing and selection survive polls.
  // The name area has its own key, so a half-typed name survives the start of a new round.
  const mk = [meShown, me && me.name, me && me.rejected, me && me.can_change, showBox].join("|");
  if (mk !== meKey) { meKey = mk; renderMe(meShown, me, showBox); }
  const k = [S.status, S.session_id, S.has_voted, JSON.stringify(S.you || null), q.type, !!q.multi, S.sent, q.options.join("\u0001"), !!q.options_rich, needName,
    JSON.stringify([q.option_images, q.picture_only])].join("|");
  if (k === viewKey) return;
  if (S.session_id !== lastSession) { lastSession = S.session_id; selected = null; setNote(pendingNote); pendingNote = null; }
  viewKey = k;

  if (q.type === "scoreboard" || q.type === "page") return showOnly("waiting"); // nothing to answer here
  if (S.status === "voting" && !S.has_voted) return renderForm(q);
  if (S.status === "voting" && S.has_voted) return showOnly("voted", "ok");
  if (S.status === "stopped" && S.you) return showResult(S.you);
  if (S.status === "stopped") return showOnly("closed");
  if (S.status === "not_current") return showOnly("not_current");
  // idle or reading: question visible, options greyed out (reading: the timer line counts down)
  content.textContent = "";
  if (q.type === "choice") {
    const [list, btns] = optionButtons(q);
    btns.forEach((b) => { b.disabled = true; }); // pictures stay zoomable
    if (q.type === "choice" && q.multi) content.append(say(el("div", "select-all"), "select_all"));
    content.append(list);
  }
  if (S.status !== "reading") content.append(say(el("div", "msg"), "waiting"));
}

// Named runs: "You: Amy · change" ("change" only on the title page), or the name box when there is no usable
// name (or "change" was tapped).
function renderMe(named, me, showBox) {
  const area = $("me");
  area.textContent = "";
  if (!named) return;
  if (showBox) {
    area.append(nameBox(() => { editingName = false; etag = null; viewKey = null; meKey = null; poll(); }, "save_name", me && !me.rejected ? me.name : "", !!(me && me.rejected)));
    return;
  }
  const line = el("div", "me-line");
  line.append(say(el("span"), "you_are", { name: me.name }));
  if (me.can_change) { // only on the title page (the server says so)
    const ch = say(el("button"), "change");
    ch.type = "button";
    ch.onclick = () => { editingName = true; meKey = null; render(); };
    line.append(" \u00b7 ", ch);
  }
  area.append(line);
}

function nameBox(onSaved, btnKey, preset = "", rejected = false) {
  const box = el("form", "namebox");
  const lbl = say(el("label", "lbl"), "your_name");
  lbl.htmlFor = "nm";
  const inp = el("input");
  inp.id = "nm"; inp.type = "text"; inp.maxLength = 20; inp.autocomplete = "nickname"; inp.value = preset;
  const btn = say(el("button", "btn"), btnKey);
  btn.type = "submit";
  const info = say(el("div", "hint"), "name_shown");
  const err = el("div", "note");
  err.hidden = true;
  box.append(lbl, inp, btn, info, err);
  if (rejected) { err.hidden = false; say(err, "choose_another"); } // the AI turned the name down
  box.onsubmit = async (e) => {
    e.preventDefault();
    const name = inp.value.trim();
    if (!name || btn.disabled) return;
    btn.disabled = true; err.hidden = true;
    let r = null, d = {};
    try {
      r = await fetchT("/api/name", {
        method: "POST", headers: headers({ "Content-Type": "application/json" }),
        credentials: "same-origin", body: JSON.stringify({ name }),
      });
      d = await r.json().catch(() => ({}));
    } catch {}
    btn.disabled = false;
    if (r && r.ok) { if (d.device) saveDevice(d.device); onSaved(); return; }
    if (d.error === "name_locked") { onSaved(); return; } // the presenter moved on meanwhile: keep the old name
    err.hidden = false;
    say(err, d.error === "invalid" ? "choose_another" : "send_failed");
  };
  return box;
}

function renderForm(q) {
  content.textContent = "";
  const send = el("button", "btn");
  send.type = "button";
  if (q.type === "choice") {
    say(send, "send_vote");
    const [list, btns] = optionButtons(q);
    if (q.multi) { // select-all: each tap ticks or unticks; the ticks survive a re-render and a retry
      if (!(selected instanceof Set)) selected = new Set();
      btns.forEach((b, i) => {
        b.setAttribute("aria-pressed", String(selected.has(i)));
        b.onclick = () => {
          if (sending) return; // the ticks being sent stay as they are
          selected.has(i) ? selected.delete(i) : selected.add(i);
          b.setAttribute("aria-pressed", String(selected.has(i)));
          send.disabled = selected.size === 0;
        };
      });
      send.disabled = selected.size === 0 || needName;
      send.onclick = async () => {
        await submit({ options: [...selected].sort((a, b) => a - b) }, send);
        if (selected instanceof Set && selected.size === 0) send.disabled = true; // never on with no ticks
      };
      content.append(say(el("div", "select-all"), "select_all"));
    } else {
      btns.forEach((b, i) => {
        b.setAttribute("aria-pressed", String(selected === i));
        b.onclick = () => { selected = i; btns.forEach((x, j) => x.setAttribute("aria-pressed", String(j === i))); send.disabled = false; };
      });
      send.disabled = selected === null || needName;
      send.onclick = () => submit({ option: selected }, send);
    }
    if (needName) btns.forEach((b) => { b.disabled = true; });
    content.append(list, send);
  } else {
    say(send, "send");
    const ta = el("textarea");
    ta.maxLength = 280; // server enforces 140 after trimming; counter shows the limit
    ta.placeholder = (UI.text_placeholder || [""])[0];
    const counter = el("div", "counter", "0/140");
    const upd = () => {
      const n = ta.value.trim().length;
      counter.textContent = `${n}/140`;
      counter.classList.toggle("over", n > 140);
      send.disabled = n === 0 || n > 140 || needName;
    };
    ta.disabled = needName;
    ta.oninput = upd;
    upd();
    const several = typeof S.sent === "number"; // multiple: true: the form stays after a send
    send.onclick = () => submit(several ? { text: ta.value, send_id: newSendId() } : { text: ta.value }, send);
    content.append(ta, counter, send);
    if (several && S.sent > 0) content.append(say(el("div", "msg"), S.sent === 1 ? "sent_1" : "sent_n", { n: S.sent }));
    if (several && refocus && !needName) ta.focus();
    refocus = false;
  }
  if (needName) content.append(say(el("div", "msg warn"), "name_first"));
}

// Send the answer. A temporary failure (no signal, timeout, Cloudflare 429/5xx, our rate limit) keeps the
// answer on screen and sends it again by itself until it gets through or the round moves on. A vote that
// did arrive before a lost response comes back as already_voted, so retrying never counts twice.
let refocus = false;
// A new id for each send; a retry of the same send reuses the payload, so the server stores it once.
function newSendId() {
  return (crypto.randomUUID && crypto.randomUUID()) || `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`;
}
async function submit(payload, btn) {
  if (sending) return;
  sending = true;
  btn.disabled = true;
  setNote(null);
  const sid = S.session_id;
  let note = null, refreshView = true, delay = 2000;
  for (;;) {
    let r = null, data = {};
    try {
      r = await fetchT(`/api/q/${token}/vote`, {
        method: "POST",
        headers: headers({ "Content-Type": "application/json" }),
        credentials: "same-origin",
        body: JSON.stringify({ session_id: sid, ...payload }),
      });
      data = await r.json().catch(() => ({}));
    } catch {}
    if (r && r.ok) { selected = null; refocus = !!payload.send_id; break; }
    if (data.error === "stale_session") { pendingNote = "round_changed"; break; } // shown when the new round renders
    if (data.error === "name_required") break; // the refreshed state has me = null: the name box shows
    if (data.error === "already_voted" || data.error === "not_open") break; // the refreshed state shows the right view
    if (data.error === "no_device") { note = "cookies_needed"; refreshView = false; break; }
    if (data.error === "invalid") { note = "send_failed"; refreshView = false; break; }
    // Temporary: say so, wait, and try again.
    setNote("sending_retry");
    await pause(delay);
    delay = Math.min(delay * 2, 10000); // stays under the server's 10 votes a minute per phone
    if (!S || S.session_id !== sid || S.status !== "voting" || S.has_voted) break; // round moved on
  }
  sending = false;
  if (noteKey === "sending_retry") setNote(null);
  if (refreshView) { etag = null; viewKey = null; meKey = null; await poll(); }
  else btn.disabled = false; // keep the typed answer / selection
  if (note) setNote(note);
}

const poll = visiblePoll(refreshSafe, 2000);

// ---------- signals: voting start and stop arrive at once over a WebSocket; polling stays as the safety net ----------
// The socket only carries {s: "open"|"close", v, q, session_id, time_left_ms}. If it cannot be had (a network or
// tunnel without WebSocket, too many listeners), it retries quietly and the 2 s polls do all the work.
let signalV = 0, leaving = false, sock = null, sockTimer = null, sockTries = 0, sockStable = null;
// A server with no room closes the socket with 1013 right after accepting it: this phone then stays off the
// signals for a minute, also on the next question pages (the time is kept in sessionStorage).
const NOSIG = "ars_nosignal";
const noSignalUntil = () => { try { return +sessionStorage.getItem(NOSIG) || 0; } catch { return 0; } };
const holdSignals = () => { try { sessionStorage.setItem(NOSIG, String(Date.now() + 60000)); } catch {} };
function connectSignals() {
  if (sock || sockTimer || document.hidden || Date.now() < noSignalUntil()) return;
  let ws;
  try { ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/signal`); } catch { return retrySignals(); }
  sock = ws;
  ws.onopen = () => { sockStable = setTimeout(() => { sockTries = 0; }, 5000); }; // back-off restarts only after 5 s open
  ws.onmessage = (e) => { try { applySignal(JSON.parse(e.data)); } catch {} };
  ws.onclose = (e) => {
    clearTimeout(sockStable);
    if (sock !== ws) return;
    sock = null;
    if (e.code === 1013) holdSignals(); else retrySignals();
  };
  ws.onerror = () => { try { ws.close(); } catch {} };
}
function retrySignals() {
  if (sockTimer) return;
  const wait = [1000, 2000, 5000][sockTries++] || 10000;
  sockTimer = setTimeout(() => { sockTimer = null; connectSignals(); }, wait);
}
// No work while hidden: close the socket, open it again when the tab is visible.
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    clearTimeout(sockTimer); clearTimeout(sockStable); sockTimer = null; sockTries = 0;
    const ws = sock; sock = null;
    if (ws) try { ws.close(); } catch {}
  } else if (S) connectSignals();
});
// Two signals of one change share a `v` (both are applied, in order); an older one is dropped.
function applySignal(m) {
  if (!m || typeof m.v !== "number" || m.v < signalV || !S) return;
  signalV = m.v;
  if (m.s === "open" && m.q !== token) {
    // Another question opened (a speed round): follow it. Wait 0-600 ms so that all phones do not load the page in the same instant.
    if (leaving) return;
    leaving = true; closeSignals();
    setTimeout(() => location.replace(`/q/${m.q}`), Math.random() * 600);
    return;
  }
  if (m.q !== token) return;
  if (m.s === "open") {
    S.status = "voting";
    if (m.session_id !== S.session_id) {
      S.session_id = m.session_id; S.has_voted = false; delete S.you;
      if (typeof S.sent === "number") S.sent = 0;
    }
    syncDeadline(m.time_left_ms, 0);
  } else if (m.s === "close" && m.session_id === S.session_id) {
    S.status = "stopped";
    syncDeadline(null, 0);
  } else return;
  render();
  // The state is already shown; this only confirms it. Spread it so all phones do not ask at once.
  setTimeout(poll, 300 + Math.random() * 1200);
}
// Leave no socket behind: its slot is free before the next page opens its own.
function closeSignals() {
  clearTimeout(sockTimer); clearTimeout(sockStable); sockTimer = null;
  const ws = sock; sock = null;
  if (ws) try { ws.close(); } catch {}
}
