/* simple-ars layer: shows the running simple-ars presenter screen on a deck's question slides.
   The presenter link (address and key) is never in the file: only this browser's local storage, or memory.
   A deck plugs in with ArsLayer.start({ map, adapter, lang }):
     map      {"<slide number>": "<question id>"}; "title" is the join page, "" is wherever the run is.
              {"id": "<question id>", "nav": "off"} in place of the id: no Previous and Next buttons there.
              Read from <script type="application/json" id="ars-map"> when left out.
     adapter  { getSlide() -> 1-based number, onSlideChange(cb), stageRect() -> DOMRect, refocus() }
     lang     the deck's language; else <html lang>, else the browser's. zh* gives Traditional Chinese (Taiwan).
   All text is written with textContent; the layer has no question or voting code of its own. */
(function () {
'use strict';

const STRINGS = {
  "en": {
    "heading": "simple-ars presenter link",
    "use": "Use this link",
    "forget": "Forget link",
    "notNow": "Not now",
    "askEach": "Ask me at every presentation (don\u2019t save the link)",
    "redraw": "Redraw",
    "redrawTip": "Reload the presenter screen for this question",
    "link": "Link\u2026",
    "linkTip": "Change or forget the presenter link. If the presenter screen asks for a key, simple-ars was restarted with a new key: paste the new link here.",
    "noAnswer": "simple-ars doesn\u2019t answer. To change the link, use \u201cLink\u2026\u201d at the bottom right.",
    "intro": "Paste the presenter link simple-ars printed, like http://localhost:8000/present?key=\u2026 (a trycloudflare.com address works too). It stays in this browser only.",
    "placeholder": "Paste the presenter link",
    "inputLabel": "Presenter link",
    "nowUsing": "Now using {host} \u00b7 key ",
    "sittingOnly": " (this session only)",
    "savedHere": " (saved in this browser)",
    "noLinkYet": "No presenter link yet. Without one, question slides show as plain slides.",
    "parsed": "Address {address} \u00b7 key ",
    "parsedQ": " \u00b7 q={q} (each slide sets its own question)",
    "errEmpty": "Paste the presenter link.",
    "errNotLink": "That is not a link. It should look like http://localhost:8000/present?key=\u2026",
    "errScheme": "The link must start with http:// or https://",
    "errNoKey": "This link has no key. Paste the presenter link that simple-ars printed (\u2026/present?key=\u2026).",
    "errFirst": "Paste the presenter link first.",
    "refused": "simple-ars has a new presenter key. Paste the new presenter link; every question slide then uses it.",
    "bar": "simple-ars \u00b7 {host} \u00b7 key ",
    "barNoLink": "simple-ars \u00b7 no presenter link",
    "frameTitle": "simple-ars presenter screen"
  },
  "zh-TW": {
    "heading": "simple-ars 講者連結",
    "use": "使用這個連結",
    "forget": "忘記連結",
    "notNow": "先不用",
    "askEach": "每次簡報都問我（不儲存連結）",
    "redraw": "重畫",
    "redrawTip": "重新載入這一題的講者畫面",
    "link": "連結\u2026",
    "linkTip": "變更或忘記講者連結。如果講者畫面要求輸入金鑰，表示 simple-ars 已用新的金鑰重新啟動：請在這裡貼上新的連結。",
    "noAnswer": "simple-ars 沒有回應。要變更連結，請用右下角的「連結\u2026」。",
    "intro": "貼上 simple-ars 印出的講者連結，例如 http://localhost:8000/present?key=\u2026（trycloudflare.com 網址也可以）。連結只存在這個瀏覽器裡。",
    "placeholder": "貼上講者連結",
    "inputLabel": "講者連結",
    "nowUsing": "目前使用 {host} \u00b7 金鑰 ",
    "sittingOnly": "（只用在這次簡報）",
    "savedHere": "（存在這個瀏覽器裡）",
    "noLinkYet": "還沒有講者連結。沒有連結時，題目投影片會照原樣顯示。",
    "parsed": "網址 {address} \u00b7 金鑰 ",
    "parsedQ": " \u00b7 q={q}（每張投影片有自己的題目）",
    "errEmpty": "請貼上講者連結。",
    "errNotLink": "這不是連結。連結看起來像 http://localhost:8000/present?key=\u2026",
    "errScheme": "連結必須以 http:// 或 https:// 開頭",
    "errNoKey": "這個連結沒有金鑰。請貼上 simple-ars 印出的講者連結（\u2026/present?key=\u2026）。",
    "errFirst": "請先貼上講者連結。",
    "refused": "simple-ars 的講者金鑰已更新。請貼上新的講者連結，每張題目投影片都會使用它。",
    "bar": "simple-ars \u00b7 {host} \u00b7 金鑰 ",
    "barNoLink": "simple-ars \u00b7 沒有講者連結",
    "frameTitle": "simple-ars 講者畫面"
  }
}; // end STRINGS

/* One link for every deck made by the skill. Never anything else in storage. */
const LS_LINK = 'simple-ars-deck-link', LS_ASK = 'simple-ars-deck-ask';
function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function lsSet(k, v) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {} }

function el(tag, attrs, text) {
  const e = document.createElement(tag);
  for (const a in attrs || {}) e.setAttribute(a, attrs[a]);
  if (text != null) e.textContent = text;
  return e;
}

function readMap() {
  const s = document.getElementById('ars-map');
  if (!s) return {};
  try { return JSON.parse(s.textContent || '{}') || {}; } catch (e) { return {}; }
}

// The links in a pasted text: one link, a whole terminal line or several of them, a link without http://.
function findLinks(text) {
  let all = text.match(/https?:\/\/[^\s"'<>\u0080-\uffff]+/gi);
  if (!all) {
    const m = text.match(/[^\s"'<>\/\u0080-\uffff]+\/present\?[^\s"'<>\u0080-\uffff]+/);
    all = m ? [(/^(localhost|[\d.]+)(:\d+)?\//.test(m[0]) ? 'http://' : 'https://') + m[0]] : [];
  }
  return all.map(function (s) {
    try { return new URL(s === text ? s : s.replace(/[.,;:)\]]+$/, '')); } catch (e) { return null; }
  }).filter(Boolean);
}
// known: the link in use, if any; then the key alone is enough.
function parseLink(text, T, known) {
  text = String(text || '').trim();
  if (!text) return { error: T.errEmpty };
  const links = findLinks(text);
  if (!links.length) {
    if (known && /^[\x21-\x7e]{4,200}$/.test(text) && text.indexOf('/') < 0) return { address: known.address, key: text, q: null };
    return { error: /^(?!https?:)[a-z][a-z\d+.-]*:\/\//i.test(text) ? T.errScheme : T.errNotLink };
  }
  const u = links.find(function (l) { return l.searchParams.get('key'); });
  if (!u) return { error: T.errNoKey };
  const key = u.searchParams.get('key');
  const path = u.pathname.replace(/\/+$/, '').replace(/\/present(\/qr)?$/, '');
  return { address: u.origin + path, key: key, q: u.searchParams.get('q') };
}
function mask(k) {
  return k.length <= 4 ? '\u2022'.repeat(k.length) : k.slice(0, 2) + '\u2022'.repeat(Math.min(8, k.length - 4)) + k.slice(-2);
}
function fill(s, name, value) { return s.split('{' + name + '}').join(value); }
function hostOf(a) { try { const u = new URL(a); return u.host + (u.pathname !== '/' ? u.pathname : ''); } catch (e) { return a; } }

let started = false;

function start(opts) {
  if (started) return;
  started = true;
  opts = opts || {};
  const adapter = opts.adapter;
  let map = opts.map || readMap();
  if (map && typeof map.slides === 'object' && map.slides) map = map.slides;  // deckmap.map_json's shape
  const lang = String(opts.lang || document.documentElement.lang || navigator.language || 'en');
  const T = lang.toLowerCase().indexOf('zh') === 0 ? STRINGS['zh-TW'] : STRINGS.en;

  function entry(n) { return Object.prototype.hasOwnProperty.call(map, String(n)) ? map[String(n)] : null; }
  function qOf(n) {
    const e = entry(n);
    return e === null ? null : String((typeof e === 'object' ? e.id : e) || '');
  }
  function navOff(n) { const e = entry(n); return !!e && typeof e === 'object' && e.nav === 'off'; }

  /* ---------- the link: local storage, or memory only ---------- */
  let askEach = lsGet(LS_ASK) === '1';
  let link = null;  // {address, key}
  if (!askEach) {
    try {
      const j = JSON.parse(lsGet(LS_LINK) || 'null');
      if (j && typeof j.address === 'string' && typeof j.key === 'string') link = { address: j.address, key: j.key };
    } catch (e) {}
  }
  let boxDismissed = false;
  function presentUrl(q) {
    return link.address + '/present?key=' + encodeURIComponent(link.key) + (q ? '&q=' + encodeURIComponent(q) : '')
      + (navOff(shown) ? '&nav=off' : '');
  }

  /* ---------- DOM ---------- */
  const layer = el('div', { id: 'ars-layer' });
  const bar = el('div', { id: 'ars-bar' });
  bar.hidden = true;
  const barText = el('span', { class: 't' });
  const redrawBtn = el('button', { type: 'button', class: 'redraw', title: T.redrawTip }, T.redraw);
  const linkBtn = el('button', { type: 'button', class: 'link', title: T.linkTip }, T.link);
  bar.append(barText, redrawBtn, linkBtn);
  layer.append(bar);

  const box = el('div', { id: 'ars-box', role: 'dialog', 'aria-label': T.heading });
  box.hidden = true;
  const form = el('form', { autocomplete: 'off' });
  const curEl = el('div', { class: 'cur' });
  const inp = el('input', { type: 'password', name: 'ars-link', autocomplete: 'off', spellcheck: 'false',
                            placeholder: T.placeholder, 'aria-label': T.inputLabel });
  const parsedEl = el('div', { class: 'parsed', 'aria-live': 'polite' });
  const label = el('label');
  const ask = el('input', { type: 'checkbox' });
  label.append(ask, ' ' + T.askEach);
  const row = el('div', { class: 'row' });
  const forgetBtn = el('button', { type: 'button', class: 'forget' }, T.forget);
  const closeBtn = el('button', { type: 'button', class: 'close' }, T.notNow);
  const saveBtn = el('button', { type: 'submit', class: 'save' }, T.use);
  row.append(forgetBtn, closeBtn, saveBtn);
  form.append(el('h2', null, T.heading), curEl, el('p', null, T.intro), inp, parsedEl, label, row);
  box.append(form);
  document.body.append(layer, box);

  function place() {
    let r;
    try { r = adapter.stageRect(); } catch (e) { r = null; }
    if (!r) r = { left: 0, top: 0, width: innerWidth, height: innerHeight };
    layer.style.left = r.left + 'px';
    layer.style.top = r.top + 'px';
    layer.style.width = r.width + 'px';
    layer.style.height = r.height + 'px';
  }
  addEventListener('resize', place);
  document.addEventListener('fullscreenchange', place);

  /* ---------- the presenter screen on question slides ---------- */
  let frame = null, msg = null, retry = 0, arrival = 0, shown = null;
  function clearArs() {
    clearTimeout(retry);
    if (frame) { frame.remove(); frame = null; }
    if (msg) { msg.remove(); msg = null; }
  }
  function arrive() {
    arrival++;
    clearArs();
    place();
    const q = qOf(shown);
    if (q === null) { bar.hidden = true; return; }
    renderBar();
    bar.hidden = false;
    if (!link) { if (!boxDismissed && box.hidden) openBox(); return; }
    probeAndLoad(q, arrival);
  }
  function probeAndLoad(q, token) {
    const ctl = typeof AbortController === 'function' ? new AbortController() : null;
    const t = setTimeout(function () { if (ctl) ctl.abort(); fail(); }, 4000);
    let done = false;
    function fail() {
      if (done) return;
      done = true;
      clearTimeout(t);
      if (token !== arrival || !link) return;
      showMsg();
      retry = setTimeout(function () { if (token === arrival && link) probeAndLoad(q, token); }, 4000);
    }
    fetch(link.address + '/', { mode: 'no-cors', cache: 'no-store', signal: ctl ? ctl.signal : undefined })
      .then(function () {
        if (done) return;
        done = true;
        clearTimeout(t);
        if (token === arrival && link) loadFrame(q);
      }, fail);
  }
  function loadFrame(q) {
    if (msg) { msg.remove(); msg = null; }
    if (frame) frame.remove();
    frame = el('iframe', { id: 'ars-frame', title: T.frameTitle, referrerpolicy: 'no-referrer',
                           sandbox: 'allow-scripts allow-same-origin allow-forms' });
    frame.src = presentUrl(q);
    layer.insertBefore(frame, bar);
  }
  function showMsg() {
    if (frame) { frame.remove(); frame = null; }
    if (!msg) {
      msg = el('div', { id: 'ars-msg', role: 'status' }, T.noAnswer);
      layer.insertBefore(msg, bar);
    }
  }
  function redraw() { arrive(); }

  function renderBar() {
    barText.textContent = '';
    if (link) {
      barText.append(fill(T.bar, 'host', hostOf(link.address)));
      barText.append(el('span', { class: 'k' }, mask(link.key)));
    } else {
      barText.append(T.barNoLink);
    }
    redrawBtn.hidden = !link;
  }
  redrawBtn.addEventListener('click', function () { redraw(); refocus(); });
  linkBtn.addEventListener('click', function () { openBox(); });

  /* ---------- the paste box ---------- */
  function renderBox() {
    curEl.textContent = '';
    if (link) {
      curEl.append(fill(T.nowUsing, 'host', hostOf(link.address)));
      curEl.append(el('span', { class: 'k' }, mask(link.key)), askEach ? T.sittingOnly : T.savedHere);
    } else {
      curEl.textContent = T.noLinkYet;
    }
    forgetBtn.hidden = !link;
    ask.checked = askEach;
    showParsed();
  }
  function showParsed() {
    parsedEl.textContent = '';
    if (!inp.value.trim()) return;
    const p = parseLink(inp.value, T, link);
    if (p.error) { parsedEl.append(el('span', { class: 'err' }, p.error)); return; }
    parsedEl.append(fill(T.parsed, 'address', p.address));
    parsedEl.append(el('span', { class: 'k' }, mask(p.key)));
    if (p.q) parsedEl.append(fill(T.parsedQ, 'q', p.q));
  }
  function openBox() {
    inp.value = '';
    renderBox();
    box.hidden = false;
    inp.focus();
  }
  function closeBox(dismiss) {
    box.hidden = true;
    inp.value = '';
    parsedEl.textContent = '';
    if (dismiss && !link) boxDismissed = true;
    refocus();
  }
  function saveLink() {
    if (inp.value.trim()) {
      const p = parseLink(inp.value, T, link);
      if (p.error) { showParsed(); inp.focus(); return; }
      link = { address: p.address, key: p.key };
    } else if (!link) {
      parsedEl.textContent = T.errFirst;
      inp.focus();
      return;
    }
    askEach = ask.checked;
    lsSet(LS_ASK, askEach ? '1' : null);
    lsSet(LS_LINK, askEach || !link ? null : JSON.stringify(link));
    closeBox(false);
    redraw();
  }
  function forgetLink() {
    link = null;
    lsSet(LS_LINK, null);
    boxDismissed = true;
    closeBox(false);
    redraw();
  }
  // The presenter screen says the link's key is refused (simple-ars was restarted with a new one): ask here, once
  // for every slide.
  addEventListener('message', function (e) {
    if (!frame || !link || e.source !== frame.contentWindow) return;
    if (e.origin !== new URL(link.address).origin) return;
    if (!e.data || e.data.type !== 'simple-ars:key-refused' || !box.hidden) return;
    openBox();
    parsedEl.append(el('span', { class: 'err' }, T.refused));
  });
  inp.addEventListener('input', showParsed);
  // Several lines pasted: a text field would join them, and the next line's first word would end up in the key.
  inp.addEventListener('paste', function (e) {
    const text = e.clipboardData ? e.clipboardData.getData('text') : '';
    if (!/[\r\n]/.test(text.trim())) return;
    e.preventDefault();
    inp.value = text.replace(/[\r\n]+/g, ' ').trim();
    showParsed();
  });
  form.addEventListener('submit', function (e) { e.preventDefault(); saveLink(); });
  closeBtn.addEventListener('click', function () { closeBox(true); });
  forgetBtn.addEventListener('click', forgetLink);
  // Keys typed in the box are the box's: the deck never sees them (no slide moves while pasting).
  box.addEventListener('keydown', function (e) {
    e.stopPropagation();
    if (e.key === 'Escape') { e.preventDefault(); closeBox(true); }
  });

  /* ---------- keys: L opens the box on any slide, Esc closes it ---------- */
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
    const t = e.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
    if (e.key === 'l' || e.key === 'L') { e.preventDefault(); openBox(); }
    else if (e.key === 'Escape' && !box.hidden) { e.preventDefault(); closeBox(true); }
  });

  /* ---------- the keyboard stays with the deck ---------- */
  // A click inside the presenter screen moves focus into the frame, where the deck can't hear keys.
  function refocus() { try { adapter.refocus(); } catch (e) {} }
  function reclaim() {
    const a = document.activeElement;
    if (!a || a.tagName !== 'IFRAME') return;
    if (!box.hidden && box.contains(a)) return;
    try { a.blur(); } catch (e) {}
    refocus();
  }
  addEventListener('blur', function () { setTimeout(reclaim, 0); });
  setInterval(function () { if (document.activeElement && document.activeElement.tagName === 'IFRAME') reclaim(); }, 500);

  /* ---------- follow the deck ---------- */
  function check() {
    let n;
    try { n = Number(adapter.getSlide()); } catch (e) { return; }
    if (n === shown) { place(); return; }
    shown = n;
    arrive();
  }
  adapter.onSlideChange(check);
  check();
}

window.ArsLayer = { start: start };
})();
