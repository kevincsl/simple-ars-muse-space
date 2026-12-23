/* The /make-ars-in-html-slides player (A1): shows a Claude Slides deck built by build_deck.py.
   Slides are <template class="pl-slide"> in #pl-slides, in the deck's order (skipped slides left out);
   #pl-deck holds the canvas size, title and language. One slide is cloned onto the stage at a time.
   Steps: .fragment (data-fragment-index first, lowest first, then file order; one index = one click),
   lists with "fragment by-point" (a click per point) or "by-line" (sub-items too), click-to-play videos.
   Keys: → ↓ Page Down Space next, ← ↑ Page Up back, Home End, F full screen, B black, N or S notes,
   ? or H keys help, Esc. L belongs to the simple-ars layer, which this player starts with its adapter.
   Deck text only comes from the deck's own files (cloned templates); everything else is textContent. */
(function () {
'use strict';

const STRINGS = {
  "en": {
    "keys": "Keys",
    "next": "Next",
    "back": "Back",
    "firstLast": "First / last slide",
    "full": "Full screen",
    "black": "Black screen",
    "notes": "Notes window",
    "help": "This help",
    "link": "simple-ars presenter link",
    "close": "Close",
    "space": "Space",
    "notesTitle": "Notes",
    "slide": "Slide {n} / {total}",
    "step": "step {n}/{total}",
    "nextSlide": "Next: {label}",
    "lastSlide": "Last slide",
    "time": "Time {t} (click to restart)"
  },
  "zh-TW": {
    "keys": "按鍵",
    "next": "下一步",
    "back": "上一步",
    "firstLast": "第一張／最後一張",
    "full": "全螢幕",
    "black": "黑畫面",
    "notes": "備忘稿視窗",
    "help": "這份說明",
    "link": "simple-ars 講者連結",
    "close": "關閉",
    "space": "空白鍵",
    "notesTitle": "備忘稿",
    "slide": "投影片 {n} / {total}",
    "step": "步驟 {n}/{total}",
    "nextSlide": "下一張：{label}",
    "lastSlide": "最後一張",
    "time": "時間 {t}（按一下重新計時）"
  }
}; // end STRINGS

function el(tag, attrs, text) {
  const e = document.createElement(tag);
  if (attrs) for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text != null) e.textContent = text;
  return e;
}
function fill(s, values) { for (const k in values) s = s.split('{' + k + '}').join(String(values[k])); return s; }

const info = JSON.parse(document.getElementById('pl-deck').textContent || '{}');
const W = Number(info.w) || 1920, H = Number(info.h) || 1080;
const lang = String(info.lang || document.documentElement.lang || navigator.language || 'en');
const T = lang.toLowerCase().indexOf('zh') === 0 ? STRINGS['zh-TW'] : STRINGS.en;
const templates = Array.from(document.querySelectorAll('#pl-slides > template.pl-slide'));
const labelOf = i => (templates[i] && (templates[i].dataset.label || templates[i].dataset.id)) || '';

/* ---------- page parts ---------- */
const stage = el('div', { id: 'pl-stage' });
stage.style.width = W + 'px';
stage.style.height = H + 'px';
const black = el('div', { id: 'pl-black' });
black.hidden = true;
const sink = el('button', { id: 'pl-sink', type: 'button', tabindex: '-1', 'aria-hidden': 'true' });
const KEY_ROWS = [
  [['\u2192', '\u2193', 'Page Down', T.space], T.next],
  [['\u2190', '\u2191', 'Page Up'], T.back],
  [['Home', 'End'], T.firstLast],
  [['F'], T.full],
  [['B'], T.black],
  [['N', 'S'], T.notes],
  [['?', 'H'], T.help],
  [['L'], T.link],
  [['Esc'], T.close]
];
function keysTable(doc) {
  const table = doc.createElement('table');
  for (const [keys, what] of KEY_ROWS) {
    const tr = doc.createElement('tr');
    const k = doc.createElement('td');
    keys.forEach((name, i) => {
      if (i) k.append(' ');
      const kbd = doc.createElement('kbd');
      kbd.textContent = name;
      k.append(kbd);
    });
    const w = doc.createElement('td');
    w.textContent = what;
    tr.append(k, w);
    table.append(tr);
  }
  return table;
}
const help = el('div', { id: 'pl-help', role: 'dialog', 'aria-label': T.keys });
help.hidden = true;
help.append(el('h2', null, T.keys), keysTable(document));
document.body.append(stage, black, help, sink);

/* ---------- videos: base64 blocks → blob URLs ---------- */
const videoUrls = {};
const videoReady = {};
for (const s of document.querySelectorAll('script[type="application/octet-stream"][data-vid]')) {
  const id = s.dataset.vid, mime = s.dataset.mime || 'video/mp4';
  videoReady[id] = fetch('data:' + mime + ';base64,' + s.textContent.trim())
    .then(r => r.blob())
    .then(b => { videoUrls[id] = URL.createObjectURL(b); s.remove(); return videoUrls[id]; })
    .catch(() => null);
}

/* ---------- layout ---------- */
function fit() {
  const s = Math.min(innerWidth / W, innerHeight / H);
  stage.style.transform = 'translate(' + (innerWidth - W * s) / 2 + 'px,' + (innerHeight - H * s) / 2 + 'px) scale(' + s + ')';
}
addEventListener('resize', fit);
fit();

/* ---------- steps ---------- */
let cur = -1, sec = null, steps = [], step = 0;

function listItems(list) {
  if (list.classList.contains('by-line')) return Array.from(list.querySelectorAll('li'));
  return Array.from(list.children).filter(c => c.tagName === 'LI');
}
function isPointList(e) {
  return /^(UL|OL)$/.test(e.tagName) && (e.classList.contains('by-point') || e.classList.contains('by-line'));
}
function buildSteps(s) {
  const list = [];
  for (const v of s.querySelectorAll('video.pl-video[data-start="click"]')) list.push({ kind: 'video', v: v });
  const frags = Array.from(s.querySelectorAll('.fragment'));
  const indexed = new Map(), plain = [];
  for (const f of frags) {
    const i = parseFloat(f.dataset.fragmentIndex);
    if (isNaN(i)) plain.push([f]);
    else { if (!indexed.has(i)) indexed.set(i, []); indexed.get(i).push(f); }
  }
  const groups = Array.from(indexed.keys()).sort((a, b) => a - b).map(k => indexed.get(k)).concat(plain);
  for (const g of groups) {
    if (g.length === 1 && isPointList(g[0])) {
      for (const li of listItems(g[0])) { li.classList.add('pl-pt'); list.push({ kind: 'pt', list: g[0], li: li }); }
    } else {
      list.push({ kind: 'frag', els: g });
    }
  }
  return list;
}
function doStep(s, on) {
  if (s.kind === 'frag') s.els.forEach(e => e.classList.toggle('visible', on));
  else if (s.kind === 'pt') {
    s.li.classList.toggle('pl-on', on);
    s.list.classList.toggle('visible', on || !!s.list.querySelector('li.pl-on'));
  } else if (on) playVideo(s.v);
  else { s.v.pause(); try { s.v.currentTime = 0; } catch (e) {} }
}
function markCurrent() {
  if (!sec) return;
  sec.querySelectorAll('.current-fragment').forEach(e => e.classList.remove('current-fragment'));
  const s = steps[step - 1];
  if (!s) return;
  if (s.kind === 'frag') s.els.forEach(e => e.classList.add('current-fragment'));
  else if (s.kind === 'pt') s.list.classList.add('current-fragment');
}

/* ---------- embeds and videos ---------- */
function mountEmbeds(s) {
  for (const t of s.querySelectorAll('template.pl-embed')) {
    const f = document.createElement('iframe');
    f.className = 'pl-embed';
    f.setAttribute('sandbox', 'allow-scripts');
    f.setAttribute('tabindex', '-1');
    f.setAttribute('aria-hidden', 'true');
    f.style.cssText = t.dataset.style || '';
    f.srcdoc = t.dataset.doc || '';
    t.after(f);
  }
}
function trimOf(v) {
  const m = String(v.dataset.trim || '').trim().split(/\s+/).map(Number);
  return m.length === 2 && m.every(x => isFinite(x) && x >= 0) && m[1] > m[0] ? m : null;
}
async function playVideo(v) {
  const url = videoUrls[v.dataset.vid] || await videoReady[v.dataset.vid];
  if (!url || !v.isConnected) return;
  if (v.src !== url) v.src = url;
  const trim = trimOf(v);
  try { v.currentTime = trim ? trim[0] : 0; } catch (e) {}
  v.play().catch(() => {});
}
function setupVideo(v) {
  const trim = trimOf(v);
  v.muted = v.dataset.sound !== 'on';
  v.loop = v.dataset.loop !== 'off' && !trim;
  if (trim) {
    v.addEventListener('timeupdate', () => {
      if (v.currentTime < trim[1]) return;
      if (v.dataset.loop !== 'off') { try { v.currentTime = trim[0]; } catch (e) {} }
      else v.pause();
    });
  }
  v.addEventListener('click', () => {
    const i = steps.findIndex(s => s.kind === 'video' && s.v === v);
    if (i >= 0 && i === step) { next(); return; }  // the click this video was waiting for
    if (v.paused) { if (v.getAttribute('src')) v.play().catch(() => {}); else playVideo(v); }
    else v.pause();
  });
}
function startVideos(s) {
  for (const v of s.querySelectorAll('video.pl-video')) {
    setupVideo(v);
    if (v.dataset.start === 'click') continue;
    const delay = Math.min(60, Math.max(0, parseFloat(v.dataset.delay) || 0));
    setTimeout(() => { if (v.isConnected) playVideo(v); }, delay * 1000);
  }
}
function stopVideos(s) {
  for (const v of s.querySelectorAll('video.pl-video')) { v.pause(); v.removeAttribute('src'); v.load(); }
}

/* ---------- navigation ---------- */
const listeners = [];
function go(n, atEnd) {
  if (!templates.length) return;
  n = Math.max(0, Math.min(templates.length - 1, n));
  if (n === cur && !atEnd) return;
  const old = sec;
  const fade = old && /^(fade|push|magic)$/.test(old.getAttribute('data-transition') || '');
  const frag = document.importNode(templates[n].content, true);
  const incoming = frag.querySelector('section');
  if (!incoming) return;
  cur = n;
  sec = incoming;
  steps = buildSteps(sec);
  step = 0;
  if (atEnd) { steps.forEach(s => { if (s.kind !== 'video') doStep(s, true); }); step = steps.length; markCurrent(); }
  mountEmbeds(sec);
  if (old) {
    stopVideos(old);
    if (fade) {
      const done = () => old.remove();
      sec.classList.add('pl-in');
      sec.addEventListener('animationend', done, { once: true });
      setTimeout(done, 800);
    } else old.remove();
  }
  stage.append(sec);
  startVideos(sec);
  history.replaceState(null, '', '#' + (cur + 1));
  listeners.forEach(cb => { try { cb(); } catch (e) {} });
  updateNotes();
}
function next() {
  if (step < steps.length) { doStep(steps[step], true); step++; markCurrent(); updateNotes(); }
  else if (cur < templates.length - 1) go(cur + 1);
}
function prev() {
  if (step > 0) { step--; doStep(steps[step], false); markCurrent(); updateNotes(); }
  else if (cur > 0) go(cur - 1, true);
}

/* ---------- keys ---------- */
function ownedElsewhere(t) {
  if (!t || t.nodeType !== 1) return false;
  const box = document.getElementById('ars-box');
  if (box && box.contains(t)) return true;  // keys typed in the layer's paste box are the box's
  return t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName);
}
function onKey(e) {
  if (e.ctrlKey || e.metaKey || e.altKey || ownedElsewhere(e.target)) return;
  const k = e.key;
  if (k === 'ArrowRight' || k === 'ArrowDown' || k === 'PageDown' || k === ' ' || k === 'Spacebar') { e.preventDefault(); next(); }
  else if (k === 'ArrowLeft' || k === 'ArrowUp' || k === 'PageUp') { e.preventDefault(); prev(); }
  else if (k === 'Home') { e.preventDefault(); go(0); }
  else if (k === 'End') { e.preventDefault(); go(templates.length - 1); }
  else if (k === 'f' || k === 'F') { e.preventDefault(); toggleFull(); }
  else if (k === 'b' || k === 'B' || k === '.') { e.preventDefault(); black.hidden = !black.hidden; }
  else if (k === 'n' || k === 'N' || k === 's' || k === 'S') { e.preventDefault(); openNotes(); }
  else if (k === '?' || k === 'h' || k === 'H') { e.preventDefault(); help.hidden = !help.hidden; }
  else if (k === 'Escape') { help.hidden = true; black.hidden = true; }  // not prevented: the layer closes its box too
}
document.addEventListener('keydown', onKey);
function toggleFull() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  else document.documentElement.requestFullscreen().catch(() => {});
}

/* ---------- notes window (with a timer) ---------- */
let notesWin = null, notesStart = 0, notesTimer = 0;
function notesKey(e) {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === 'l' || e.key === 'L') {  // the paste box lives in the deck window
    e.preventDefault();
    try { window.focus(); } catch (err) {}
    document.dispatchEvent(new KeyboardEvent('keydown', { key: e.key, bubbles: true, cancelable: true }));
    return;
  }
  onKey(e);
}
function openNotes() {
  if (notesWin && !notesWin.closed) { notesWin.focus(); return; }
  notesWin = window.open('', 'simple-ars-deck-notes', 'width=760,height=640');
  if (!notesWin) return;
  const d = notesWin.document;
  d.title = T.notesTitle + (info.title ? ' \u00b7 ' + info.title : '');
  while (d.head.firstChild) d.head.firstChild.remove();
  while (d.body.firstChild) d.body.firstChild.remove();
  const st = d.createElement('style');
  st.textContent = 'body{margin:0;padding:18px 22px;background:#111;color:#e6e6e6;font:20px/1.55 system-ui,-apple-system,"Segoe UI",Arial,sans-serif}' +
    'h1{font-size:15px;color:#e5bc7c;margin:0 0 4px;font-weight:700}#tm{font-size:14px;color:#9ad;margin:0 0 4px;cursor:pointer}' +
    '#nx{font-size:14px;color:#888;margin:0 0 14px}#notes{font-size:22px;white-space:pre-wrap}' +
    '.keys{margin-top:22px;font-size:13px;color:#aaa;border-top:1px solid #333;padding-top:10px}.keys td{padding:0 14px 0 0}' +
    'kbd{font:12px ui-monospace,Menlo,Consolas,monospace;background:#2a2a2a;border:1px solid #444;border-radius:5px;padding:0 5px;color:#fff}';
  d.head.append(st);
  const mk = (tag, id) => { const e = d.createElement(tag); if (id) e.id = id; return e; };
  const keys = mk('div');
  keys.className = 'keys';
  keys.append(keysTable(d));
  const tm = mk('p', 'tm');
  d.body.append(mk('h1', 'hd'), tm, mk('p', 'nx'), mk('div', 'notes'), keys);
  notesStart = Date.now();
  tm.addEventListener('click', () => { notesStart = Date.now(); tick(); });
  d.addEventListener('keydown', notesKey);
  clearInterval(notesTimer);
  notesTimer = setInterval(tick, 1000);
  tick();
  updateNotes();
}
function tick() {
  if (!notesWin || notesWin.closed) { clearInterval(notesTimer); return; }
  const s = Math.floor((Date.now() - notesStart) / 1000);
  const t = (s >= 3600 ? Math.floor(s / 3600) + ':' : '') + String(Math.floor(s / 60) % 60).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  const tm = notesWin.document.getElementById('tm');
  if (tm) tm.textContent = fill(T.time, { t: t });
}
function updateNotes() {
  if (!notesWin || notesWin.closed || !sec) return;
  const d = notesWin.document;
  const hd = d.getElementById('hd'), nx = d.getElementById('nx'), notes = d.getElementById('notes');
  if (!hd) return;
  hd.textContent = fill(T.slide, { n: cur + 1, total: templates.length }) + ' \u00b7 ' + labelOf(cur) +
    (steps.length ? ' \u00b7 ' + fill(T.step, { n: step, total: steps.length }) : '');
  nx.textContent = cur < templates.length - 1 ? fill(T.nextSlide, { label: labelOf(cur + 1) }) : T.lastSlide;
  const asides = Array.from(sec.children).filter(c => c.tagName === 'ASIDE');
  notes.textContent = asides.length ? asides[asides.length - 1].textContent.trim() : '';  // the deck's own notes
}
addEventListener('beforeunload', () => { if (notesWin && !notesWin.closed) notesWin.close(); });

/* ---------- start ---------- */
function fromHash() {
  const m = location.hash.match(/^#(\d+)$/);
  return m ? parseInt(m[1], 10) - 1 : null;
}
addEventListener('hashchange', () => { const n = fromHash(); if (n != null && n !== cur) go(n); });
go(fromHash() || 0);
sink.focus({ preventScroll: true });

if (window.ArsLayer) {
  window.ArsLayer.start({
    lang: info.lang || undefined,
    adapter: {
      getSlide: () => cur + 1,
      onSlideChange: cb => { listeners.push(cb); },
      stageRect: () => stage.getBoundingClientRect(),
      refocus: () => { sink.focus({ preventScroll: true }); }
    }
  });
}
})();
