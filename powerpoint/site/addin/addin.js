// simple-ars for PowerPoint: the page PowerPoint shows in a slide (design: powerpoint/docs/design.md).
//
// While editing, the box shows its settings. In the slide show it shows the simple-ars presenter screen,
// <address>/present?key=<key>&q=<question id>, in a frame. The address and the presenter key are kept in this
// page's localStorage on this computer, shared by every slide and deck, never in the .pptx; each box keeps only
// its question id, whether Previous and Next are hidden, and the id of the slide it sits on (Office document settings).

// ---- Parts that need no page (exported for tools/addin_check.py) ----

// A pasted presenter link, or a whole terminal line, several lines or other text around one, taken apart: the origin
// (scheme, host, port), the key= and the q= values. No link in the text: all null. A link ends at a space, a quote, a
// non-ASCII character (full-width punctuation such as 。or ，) and loses trailing . , ; : ) ] (a link at the end of
// a sentence or in brackets). Of several links, one with a key wins, an https one first (PowerPoint for Mac does not
// show http://localhost). A link without http:// is taken when it has /present?.
export function takeApartLink(text) {
  text = String(text || "");
  let all = text.match(/https?:\/\/[^\s"'<>\u0080-\uffff]+/gi);
  if (!all) {
    const m = text.match(/[^\s"'<>/\u0080-\uffff]+\/present\?[^\s"'<>\u0080-\uffff]+/);
    all = m ? [(/^(localhost|[\d.]+)(:\d+)?\//.test(m[0]) ? "http://" : "https://") + m[0]] : [];
  }
  const links = [];
  for (const s of all) {
    try { links.push(new URL(s.replace(/[.,;:)\]]+$/, ""))); } catch { /* not a link after all */ }
  }
  const withKey = links.filter((l) => l.searchParams.get("key"));
  const u = withKey.find((l) => l.protocol === "https:") || withKey[0] || links[0];
  if (!u) return { origin: null, key: null, q: null };
  return { origin: u.origin, key: u.searchParams.get("key") || null, q: u.searchParams.get("q") || null };
}

// The core's rule for a presenter key: 4 to 200 printable ASCII characters (33 to 126), no spaces.
// Returns null for a good key, else "length", "no_spaces" or "characters".
export function keyProblem(key) {
  key = String(key || "");
  if (key.length < 4 || key.length > 200) return "length";
  if (/\s/.test(key)) return "no_spaces";
  if (!/^[\x21-\x7e]+$/.test(key)) return "characters";
  return null;
}

// The presenter screen's address for this box ("" when there is no address yet). navOff: without the Previous and
// Next buttons (simple-ars 2.3.0; an older one ignores it).
export function screenUrl(addr, key, qid, navOff) {
  addr = String(addr || "").trim();
  if (!addr) return "";
  try { addr = new URL(addr).origin; } catch { addr = addr.replace(/\/+$/, ""); }
  const p = new URLSearchParams();
  if (key) p.set("key", key);
  if (qid) p.set("q", qid);
  if (navOff) p.set("nav", "off");
  return addr + "/present" + (p.toString() ? "?" + p : "");
}

// ---- Text ----

const STRINGS = {
  en: {
    addrLabel: "Address of simple-ars (paste the presenter link as it is)",
    addrPh: "https://….trycloudflare.com/present?key=…",
    keyLabel: "Presenter key",
    keyPh: "filled in from the link, or type the key",
    keyPhKept: "kept on this computer (type a new one to change)",
    qidLabel: "Question id",
    qidHint: "title for the title page (needs simple-ars 2.1.0), empty for wherever the run is",
    qidPh: "trucks-who-pays",
    navOff: "Hide the Previous and Next buttons on this slide (needs simple-ars 2.3.0)",
    askEach: "Ask for the presenter link at every slide show",
    save: "Save for this slide",
    preview: "Show screen now",
    keptHint: "The address and the key stay on this computer, for every slide. The slide keeps only its question id and whether the buttons are hidden.",
    version: "Version {v}",
    saved: "Saved for this slide.",
    keyKept: "Key kept on this computer.",
    keyNotKept: "The key could not be kept on this computer.",
    fromLink: "Address taken from the link. Press Save for this slide to keep it.",
    fromLinkKey: "Address and key taken from the link. Press Save for this slide to keep them.",
    length: "The key needs 4 to 200 characters. Not kept.",
    no_spaces: "The key cannot have spaces. Not kept.",
    characters: "The key can use only letters, digits and symbols on a standard keyboard. Not kept.",
    notInOffice: "Open this inside PowerPoint to save it.",
    macLocal: "PowerPoint for Mac does not show http://localhost addresses. Paste the https link (the Presenter Remote link).",
    pasteTitle: "Paste this class's presenter link",
    pastePh: "https://….trycloudflare.com/present?key=…",
    pasteKeyPh: "presenter key (filled in from the link)",
    pasteKeyPhKept: "a key is kept on this computer (paste or type a new one to change)",
    use: "Use",
    noAddr: "No simple-ars address on this computer yet.",
    noAddrKey: "No simple-ars address or presenter key on this computer yet.",
    noKeyYet: "No presenter key on this computer yet.",
    ask: "Check the presenter link for this slide show: press Use to keep it, or paste a new one.",
    dead: "The saved address does not answer: {addr}",
    notLink: "That is not a link.",
    noKey: "No key: paste the whole presenter link, or type the key.",
    refused: "simple-ars has a new presenter key. Paste this class's presenter link; every simple-ars slide on this computer then uses it.",
    keyFromLink: "Key taken from the link.",
    redraw: "Redraw",
    settings: "Settings",
    frameTitle: "simple-ars presenter screen",
  },
  "zh-TW": {
    addrLabel: "simple-ars 的網址（把講者連結整個貼上）",
    addrPh: "https://….trycloudflare.com/present?key=…",
    keyLabel: "講者金鑰",
    keyPh: "會從連結自動填入，也可以輸入金鑰",
    keyPhKept: "已存在這台電腦上（要換就輸入新的）",
    qidLabel: "題目 id",
    qidHint: "title 是標題頁（需要 simple-ars 2.1.0），留空則顯示目前所在的題目",
    qidPh: "trucks-who-pays",
    navOff: "在這張投影片隱藏「上一題」和「下一題」按鈕（需要 simple-ars 2.3.0）",
    askEach: "每次播放投影片時都詢問講者連結",
    save: "儲存這張投影片",
    preview: "現在顯示畫面",
    keptHint: "網址和金鑰只存在這台電腦上，每張投影片共用；投影片裡只存題目 id 和是否隱藏按鈕。",
    version: "版本 {v}",
    saved: "已儲存這張投影片。",
    keyKept: "金鑰已存在這台電腦上。",
    keyNotKept: "金鑰無法存在這台電腦上。",
    fromLink: "已從連結取得網址，按「儲存這張投影片」保存。",
    fromLinkKey: "已從連結取得網址和金鑰，按「儲存這張投影片」保存。",
    length: "金鑰要 4 到 200 個字元，沒有保存。",
    no_spaces: "金鑰不可有空格，沒有保存。",
    characters: "金鑰只能用標準鍵盤上的英文字母、數字和符號，沒有保存。",
    notInOffice: "請在 PowerPoint 裡打開才能儲存。",
    macLocal: "Mac 版 PowerPoint 不會顯示 http://localhost 網址，請貼上 https 連結（Presenter Remote 連結）。",
    pasteTitle: "貼上這堂課的講者連結",
    pastePh: "https://….trycloudflare.com/present?key=…",
    pasteKeyPh: "講者金鑰（會從連結自動填入）",
    pasteKeyPhKept: "這台電腦上已存有金鑰（要換就貼上或輸入新的）",
    use: "使用",
    noAddr: "這台電腦上還沒有 simple-ars 網址。",
    noAddrKey: "這台電腦上還沒有 simple-ars 網址和講者金鑰。",
    noKeyYet: "這台電腦上還沒有講者金鑰。",
    ask: "確認這次播放的講者連結：按「使用」沿用，或貼上新的連結。",
    dead: "儲存的網址沒有回應：{addr}",
    notLink: "這不是連結。",
    noKey: "沒有金鑰：請貼上完整的講者連結，或輸入金鑰。",
    refused: "simple-ars 的講者金鑰已更新。請貼上這堂課的講者連結，這台電腦上的每張 simple-ars 投影片都會使用它。",
    keyFromLink: "已從連結取得金鑰。",
    redraw: "重畫",
    settings: "設定",
    frameTitle: "simple-ars 講者畫面",
  },
};
let T = STRINGS.en;

// ---- The page ----

const $ = (id) => document.getElementById(id);
const PIN_STORE = "simple_ars_presenter_key";
const ADDR_STORE = "simple_ars_address";
// "Ask at every slide show" (this computer, every slide). SHOW_OK says the link was confirmed in this slide show;
// any box that sees the editor again clears it, so the next show asks again.
const ASK_STORE = "simple_ars_ask_each_show", SHOW_OK = "simple_ars_show_ok";
const lsGet = (k) => { try { return localStorage.getItem(k) || ""; } catch { return ""; } };
const lsSet = (k, v) => {
  try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k); return true; } catch { return false; }
};
const readPin = () => lsGet(PIN_STORE);
const readAddr = () => lsGet(ADDR_STORE);

let settings = null;
let wantFrame = false;
let refusedKey = "";  // the kept key, once simple-ars has refused it: it no longer counts as kept
let mySlide = null, currentView = "edit", wasCurrent = null;

function applyStrings() {
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = T[el.dataset.t];
  for (const el of document.querySelectorAll("[data-ph]")) el.placeholder = T[el.dataset.ph];
  $("frame").title = T.frameTitle;
  const meta = document.querySelector('meta[name="version"]');
  $("version").textContent = T.version.replace("{v}", meta ? meta.content : "");
  keyPlaceholders();
}
function keyPlaceholders() {
  $("pin").placeholder = goodPin() ? T.keyPhKept : T.keyPh;
  $("pastekey").placeholder = goodPin() ? T.pasteKeyPhKept : T.pasteKeyPh;
}
const goodPin = () => (readPin() === refusedKey ? "" : readPin());
function say(lines) { $("msg").textContent = lines.join("\n"); }

const onMac = () => {
  try { return Office.context.platform === "Mac" || Office.context.platform === Office.PlatformType.Mac; }
  catch { return false; }
};
function isLocalhost(origin) {
  try {
    const u = new URL(origin);
    const h = u.hostname;
    return u.protocol === "http:" && (h === "localhost" || h.endsWith(".localhost") || h === "[::1]" ||
      /^127\.\d+\.\d+\.\d+$/.test(h));
  } catch { return false; }
}
const macLocal = (origin) => onMac() && isLocalhost(origin);

// Settings: a pasted link gives its key to the key box (masked, as if typed; kept only on Save), fills an empty
// question id from q=, and leaves only the origin in the address box.
function takeApartAddrBox() {
  const box = $("addr");
  const link = takeApartLink(box.value);
  if (!link.origin) return;
  if (link.key) $("pin").value = link.key;
  if (link.q && !$("qid").value.trim()) $("qid").value = link.q;
  const changed = box.value !== link.origin;
  box.value = link.origin;
  if (changed) {
    const lines = [link.key ? T.fromLinkKey : T.fromLink];
    if (macLocal(link.origin)) lines.push(T.macLocal);
    say(lines);
  }
}

// A link pasted into a key field gives only its key. A filled-in address stays: it may be a fixed address, and the
// link may be the localhost one. False when the link has no key (the field is emptied).
function takeApartKeyBox(keyBox, addrBox, tell) {
  const link = takeApartLink(keyBox.value);
  if (!link.origin) return true;
  keyBox.value = link.key || "";
  if (link.key && !addrBox.value.trim()) addrBox.value = link.origin;
  tell(link.key ? T.keyFromLink : T.noKey);
  return !!link.key;
}
const takeApartPin = () => takeApartKeyBox($("pin"), $("addr"), (t) => say([t]));
const takeApartPasteKey = () => takeApartKeyBox($("pastekey"), $("pastebox"), (t) => { $("pastemsg").textContent = t; });

function save() {
  if (!takeApartPin()) return;
  takeApartAddrBox();
  const lines = [];
  const pin = $("pin").value.trim();
  if (pin) {
    const problem = keyProblem(pin);
    if (problem) lines.push(T[problem]);
    else if (lsSet(PIN_STORE, pin)) { lines.push(T.keyKept); $("pin").value = ""; }
    else lines.push(T.keyNotKept);
  }
  keyPlaceholders();
  const addr = $("addr").value.trim();
  if (addr) {  // an empty box keeps the address already kept
    let origin = addr;
    try { origin = new URL(addr).origin; } catch {}
    lsSet(ADDR_STORE, origin);
    $("addr").value = origin;
    if (macLocal(origin)) lines.push(T.macLocal);
  }
  if (!settings) { lines.push(T.notInOffice); say(lines); return; }
  settings.remove("addr");  // the test add-in kept it per slide
  settings.remove("key");
  settings.set("qid", $("qid").value.trim());
  if ($("navoff").checked) settings.set("nav", "off"); else settings.remove("nav");
  currentSlide((id) => {  // the slide this box sits on: the one selected while its settings are saved
    if (id !== null) { mySlide = id; settings.set("slide", id); settings.saveAsync(() => {}); }
  });
  settings.saveAsync((r) => {
    if (r && r.status === "succeeded") lines.push(T.saved);
    say(lines);
  });
  say(lines);
}

// ---- The screen ----

const boxUrl = () => screenUrl(readAddr() || $("addr").value.trim(), readPin(), $("qid").value.trim(), $("navoff").checked);
let aliveSeq = 0;
function showFrame() {
  wantFrame = true;
  if (document.visibilityState === "hidden") return;  // visibilitychange loads it when the box is shown
  const url = boxUrl();
  if (!url) { showPaste(readPin() ? T.noAddr : T.noAddrKey); return; }
  const origin = new URL(url).origin;
  if (!readPin()) { showPaste(T.noKeyYet, origin); return; }
  if (lsGet(ASK_STORE) === "1" && lsGet(SHOW_OK) !== "1") { showPaste(T.ask, origin); return; }
  $("paste").style.display = "none";
  $("setup").style.display = "none";
  $("back").style.display = "block"; $("redraw").style.display = "block";
  const f = $("frame");
  f.style.display = "block";
  if (f.dataset.src === url) { nudge(); return; }  // already loaded: no load event will come
  f.src = url; f.dataset.src = url;
  checkAlive(url);
}
// Is anything answering at the address? A no-cors request cannot read the answer, but it fails when nothing is
// there (last class's Quick Tunnel name no longer exists, or a closed port). It runs alongside the frame's load,
// so the screen comes at once; when it fails, the paste box replaces the screen.
function checkAlive(url) {
  const seq = ++aliveSeq;
  const origin = new URL(url).origin;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 5000);
  fetch(origin + "/api/healthz?" + Date.now(), { mode: "no-cors", cache: "no-store", signal: ctl.signal })
    .then(() => clearTimeout(timer))
    .catch(() => {
      clearTimeout(timer);
      if (seq !== aliveSeq || !wantFrame) return;
      // the box stays empty: a pasted link must not be added to the dead address
      showPaste(T.dead.replace("{addr}", origin), "", origin);
    });
}
function releaseFrame() {  // stop the presenter screen in this box: it no longer polls or sends its question
  const f = $("frame");
  aliveSeq++;
  f.removeAttribute("src"); f.dataset.src = ""; f.src = "about:blank";
  f.style.display = "none";
}
function showSetup() {
  wantFrame = false;
  $("paste").style.display = "none";
  releaseFrame();
  $("setup").style.display = "flex"; $("back").style.display = "none"; $("redraw").style.display = "none";
}

// ---- The paste box in the slide show ----

// why: the reason shown; fill: the address put in the box; warnFor: the address the Mac localhost warning is about.
function showPaste(why, fill, warnFor = fill) {
  releaseFrame();
  $("setup").style.display = "none";
  $("pastewhy").textContent = why;
  $("pastebox").value = fill || "";
  $("pastekey").value = "";
  $("pastemsg").textContent = warnFor && macLocal(warnFor) ? T.macLocal : "";
  keyPlaceholders();
  $("paste").style.display = "flex";
  $("back").style.display = "block"; $("redraw").style.display = "none";
}
function takeApartPasteBox() {
  const box = $("pastebox");
  const link = takeApartLink(box.value);
  if (!link.origin) return;
  if (link.key) $("pastekey").value = link.key;  // shown masked, like a typed key
  box.value = link.origin;
  $("pastemsg").textContent = macLocal(link.origin) ? T.macLocal : "";
}
function usePaste() {
  if (!takeApartPasteKey()) return;
  takeApartPasteBox();
  const link = takeApartLink($("pastebox").value);
  if (!link.origin) { $("pastemsg").textContent = T.notLink; return; }
  const key = $("pastekey").value.trim();
  if (key && keyProblem(key)) { $("pastemsg").textContent = T[keyProblem(key)]; return; }
  if (!key && !goodPin()) { $("pastemsg").textContent = T.noKey; return; }
  lsSet(ADDR_STORE, link.origin);
  if (key) lsSet(PIN_STORE, key);
  refusedKey = "";
  lsSet(SHOW_OK, "1");
  $("addr").value = link.origin;
  $("pastebox").value = ""; $("pastekey").value = "";
  keyPlaceholders();
  $("frame").dataset.src = "";
  showFrame();
}

// A paste into an address box replaces what is there (a filled-in address plus a pasted link would make a
// broken address), then the link is taken apart.
function pasteInto(e, takeApart) {
  const text = e.clipboardData ? e.clipboardData.getData("text") : "";
  if (!text) { setTimeout(takeApart, 0); return; }
  e.preventDefault();
  e.target.value = text.replace(/[\r\n]+/g, " ").trim();  // joined lines would mix the next line into the key
  takeApart();
}

// ---- Redraw (PowerPoint for Mac sometimes draws the screen small, half or unpainted) ----

// A frame that has just loaded is hidden and shown again three times, so the screen inside redraws.
function repaint() {
  const f = $("frame");
  if (!f.dataset.src || f.style.display === "none") return;
  f.style.display = "none";
  void f.offsetHeight;  // let the browser take the frame away before it comes back
  requestAnimationFrame(() => { if (f.dataset.src) f.style.display = "block"; });
}
function nudge() {
  setTimeout(repaint, 300);
  setTimeout(repaint, 800);
  setTimeout(repaint, 2500);
}
// Load this slide's screen again (the same question, so nothing moves on the server).
function redraw() {
  const f = $("frame");
  if (f.dataset.src) f.src = f.dataset.src;
}

// ---- Which slide is showing ----

// Windows PowerPoint loads every box when the slide show starts and then tells them nothing on slide changes, so
// each box remembers its own slide and, in the show, asks PowerPoint twice a second which slide is current: its
// own slide coming up loads the screen fresh (that sends the slide's question); another slide unloads it.
function currentSlide(cb) {
  try {
    Office.context.document.getSelectedDataAsync(Office.CoercionType.SlideRange, (r) => {
      if (r.status !== "succeeded" || !r.value || !r.value.slides || !r.value.slides.length) { cb(null); return; }
      cb(r.value.slides[0].id);
    });
  } catch { cb(null); }
}
// PowerPoint for Mac shows and hides each box itself (visibilitychange) and answers the slide question wrongly
// for a moment after a box starts, so slide tracking is for Windows only.
function checkSlide() {
  if (currentView !== "read" || mySlide === null || onMac()) return;
  currentSlide((id) => {
    if (id === null) return;
    const isMine = id === mySlide;
    if (isMine === wasCurrent) return;
    wasCurrent = isMine;
    if (isMine) {
      $("frame").dataset.src = "";  // load it fresh, so the screen sends this slide's question
      showFrame();
    } else {
      wantFrame = false;
      releaseFrame();
    }
  });
}
function applyView(view) {
  currentView = view;
  wasCurrent = null;
  if (view === "read") {
    if (mySlide === null || onMac()) showFrame(); else checkSlide();
  } else { lsSet(SHOW_OK, ""); showSetup(); }
}

// ---- Keyboard ----

// A click inside the simple-ars frame moves the keyboard there, and then neither PowerPoint nor this page sees a
// key. So the keyboard is taken back a moment after it leaves for the frame (only when a key is kept, so the
// screen's own key box is never interrupted), and the slide keys move PowerPoint through Office.js.
function takeBack() {
  if (document.activeElement === $("frame") && $("frame").style.display !== "none" && readPin()) $("catcher").focus();
}
const NEXT_KEYS = new Set(["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"]);
const PREV_KEYS = new Set(["ArrowLeft", "ArrowUp", "PageUp", "Backspace"]);
function onKey(e) {
  const t = e.target;
  if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA")) return;  // typing in a box
  // Slide keys only in the slide show: in the editor (also Show screen now's preview) they do nothing here.
  if (currentView !== "read" || $("setup").style.display !== "none") return;
  // In the settings and the paste box, Enter and Space press the focused button; in the show they go to PowerPoint.
  const formShown = $("setup").style.display !== "none" || $("paste").style.display === "flex";
  if (formShown && t && t.tagName === "BUTTON" && t.id !== "catcher" && (e.key === "Enter" || e.key === " ")) return;
  if (e.key === "r" || e.key === "R") { e.preventDefault(); redraw(); return; }
  const dir = NEXT_KEYS.has(e.key) ? "next" : PREV_KEYS.has(e.key) ? "previous" : null;
  if (!dir || !window.Office || !Office.context || !Office.context.document) return;
  e.preventDefault();
  Office.context.document.goToByIdAsync(dir === "next" ? Office.Index.Next : Office.Index.Previous,
    Office.GoToType.Index, () => {});
}

// ---- Start ----

function start() {
  applyStrings();
  $("askeach").checked = lsGet(ASK_STORE) === "1";
  $("askeach").onchange = () => lsSet(ASK_STORE, $("askeach").checked ? "1" : "");
  $("save").onclick = save;
  $("preview").onclick = showFrame;
  $("back").onclick = showSetup;
  $("redraw").onclick = redraw;
  $("addr").addEventListener("paste", (e) => pasteInto(e, takeApartAddrBox));
  $("addr").addEventListener("change", takeApartAddrBox);
  $("pastebox").addEventListener("paste", (e) => pasteInto(e, takeApartPasteBox));
  $("pastebox").addEventListener("change", takeApartPasteBox);
  for (const [id, takeApart] of [["pin", takeApartPin], ["pastekey", takeApartPasteKey]]) {
    $(id).addEventListener("paste", (e) => pasteInto(e, takeApart));
    $(id).addEventListener("change", takeApart);
  }
  $("pasteuse").onclick = usePaste;
  // The screen says that the key kept here is refused (simple-ars was restarted with a new one): ask here, where the
  // new key is kept for every slide, instead of in the screen's own key box.
  addEventListener("message", (e) => {
    const f = $("frame");
    if (!f.dataset.src || e.source !== f.contentWindow || e.origin !== new URL(f.dataset.src).origin) return;
    if (!e.data || e.data.type !== "simple-ars:key-refused") return;
    refusedKey = readPin();
    showPaste(T.refused, e.origin);
  });
  for (const id of ["pastebox", "pastekey"]) {
    $(id).addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); usePaste(); } });
  }
  $("frame").addEventListener("load", () => { if ($("frame").dataset.src) nudge(); });

  // Another simple-ars box on this computer got a new address or key, or the link was confirmed: use it here too.
  addEventListener("storage", (e) => {
    if (e.key === ASK_STORE) $("askeach").checked = lsGet(ASK_STORE) === "1";
    if (e.key === PIN_STORE) keyPlaceholders();
    if (e.key !== ADDR_STORE && e.key !== PIN_STORE && !(e.key === SHOW_OK && lsGet(SHOW_OK) === "1")) return;
    if (e.key === ADDR_STORE) $("addr").value = readAddr();
    // One Use in another box can bring three events (address, key, confirmed): only a new screen address, or a
    // box not showing its screen yet, loads it, so the slide's question is not sent again for nothing.
    if (!wantFrame || document.visibilityState === "hidden") return;  // a hidden box waits for visibilitychange
    const url = boxUrl();
    if (url !== $("frame").dataset.src) showFrame();
  });
  // PowerPoint changes this box's size as a slide comes on screen, and the frame inside does not always hear of
  // it: after each size change, repaint, which makes it measure again.
  let resizeTimer = null;
  addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(repaint, 150); });
  // A hidden box stops its screen, so an off-screen slide never sends its question (Mac).
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") releaseFrame();
    else if (wantFrame) showFrame();
  });
  addEventListener("blur", () => setTimeout(takeBack, 250));
  setInterval(takeBack, 300);  // PowerPoint sends no blur when a click goes straight into the frame
  document.addEventListener("keydown", onKey);
  setInterval(checkSlide, 500);

  if (!window.Office) return;
  Office.onReady(() => {
    if (!Office.context || !Office.context.document) return;
    const lang = String(Office.context.displayLanguage || "");
    if (lang.toLowerCase().startsWith("zh")) {
      T = STRINGS["zh-TW"];
      document.documentElement.lang = "zh-Hant-TW";
      applyStrings();
    }
    settings = Office.context.document.settings;
    const oldAddr = settings.get("addr");
    $("addr").value = readAddr() || oldAddr || "";
    if (oldAddr != null || settings.get("key") != null) {  // left in the slide by the test add-in: take it out
      settings.remove("addr");
      settings.remove("key");
      settings.saveAsync(() => {});
    }
    $("qid").value = settings.get("qid") || "";
    $("navoff").checked = settings.get("nav") === "off";
    mySlide = settings.get("slide") ?? null;
    if (mySlide === null) {
      // Just started: PowerPoint starts a box when its slide is on screen (the editor's slide, or the slide the
      // show just reached), so the current slide is this box's own. Learn it once and keep it with the slide.
      currentSlide((id) => {
        if (id === null) return;
        mySlide = id; settings.set("slide", id); settings.saveAsync(() => {});
        if (currentView === "read") { wasCurrent = null; checkSlide(); }
      });
    }
    const doc = Office.context.document;
    if (doc.getActiveViewAsync) {
      doc.getActiveViewAsync((r) => applyView(r.status === "succeeded" ? r.value : "edit"));
      doc.addHandlerAsync(Office.EventType.ActiveViewChanged, (e) => applyView(e.activeView), () => {});
    }
  });
}

if (typeof document !== "undefined" && document.getElementById("setup")) start();
