// Shared helpers for the console page: text in two languages, building elements, calling the console's API.
// User text always goes in with textContent (never parsed as HTML).

import {icon} from "./icons.js";

export const S = {
  state: null,     // the last GET /api/state answer
  lang: "en",      // "en" or "zh-TW"
  dict: {},        // the chosen language's text
  en: {},          // English text, used when a key is missing
  engine: [],      // [[part of an engine message, Traditional Chinese line], ...]
  refresh: null,   // set by console.js: poll /api/state now
  rebuild: null,   // set by console.js: draw the whole page again
  show: null,      // set by console.js: switch to an area
  folder: null,    // the folder open in the Question sets tab ("" is the top; null until the first state)
  titles: {},      // set id -> title, for sets read in this visit (state lists sets without reading them)
  setsNotice: null, // lines about the earlier layout's sets that could not be moved (shown once in Question sets)
  page: null,      // this page's own version.json: {console, api_version}
  contractOk: true, // false in hosted mode when the console's API version is not this page's: no class starts
};

export function t(key, vars) {
  let text = S.dict[key] ?? S.en[key] ?? key;
  if (vars) {
    text = text.replace(/\{(\w+)\}/g, (m, name) => (name in vars ? String(vars[name]) : m));
  }
  return text;
}

// el("button", {class: "primary", onclick: fn}, "text", child, ...)
export function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on") && typeof value === "function") {
      node.addEventListener(name.slice(2), value);
    } else if (name === "class") {
      node.className = value;
    } else if (name === "text") {
      node.textContent = value;
    } else if (name === "value") {
      node.value = value;
    } else if (name === "checked" || name === "disabled" || name === "selected" || name === "multiple") {
      node[name] = Boolean(value);
    } else {
      node.setAttribute(name, value === true ? "" : String(value));
    }
  }
  add(node, children);
  return node;
}

function add(node, children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    if (Array.isArray(child)) add(node, child);
    else node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

// node.append that skips null, undefined and false (a plain append would show them as text).
export function put(node, ...children) {
  add(node, children);
  return node;
}

export function clear(node) {
  while (node.firstChild) node.firstChild.remove();
  return node;
}

export function option(value, label, selected) {
  return el("option", {value, selected: value === selected}, label);
}

// A select bound to a value; onchange(value).
export function select(choices, current, onchange, attrs) {
  const node = el("select", attrs || {}, choices.map(([v, label]) => option(v, label, current)));
  node.value = current;
  node.addEventListener("change", () => onchange(node.value));
  return node;
}

export function field(label, control, hint) {
  return el("label", {class: "field"}, el("span", {class: "field-label"}, label), control,
            hint ? el("span", {class: "hint"}, hint) : null);
}

// ---- hosted mode -----------------------------------------------------------------------------------------------
// An app that can reach the console only through its own JSON calls copies this folder into its own page and
// defines window.SIMPLE_ARS_CONSOLE_HOST before console.js runs (docs/for-ai-agents.md, "Hosted mode"):
// {request(method, path, body) -> {status, data}, openUrl(url), saveFile({filename, mime, data}), pollMs,
// maxFileBytes, insets}. Without it nothing here changes the page.

const HOST = typeof window !== "undefined" && window.SIMPLE_ARS_CONSOLE_HOST
  && typeof window.SIMPLE_ARS_CONSOLE_HOST.request === "function" ? window.SIMPLE_ARS_CONSOLE_HOST : null;
export const hosted = Boolean(HOST);
// Hosted mode can hand files to the user only through the app's saveFile; without it there are no downloads.
export const canSave = Boolean(HOST && typeof HOST.saveFile === "function");
const HOST_POLL_MS = HOST ? Math.max(1000, Number(HOST.pollMs) || 3000) : 0;
const MAX_FILE_BYTES = HOST && Number(HOST.maxFileBytes) > 0 ? Math.floor(Number(HOST.maxFileBytes)) : 20 * 1024 * 1024;
const THUMB_PX = 480;

// insets.bottom: how many CSS pixels at the bottom of the page the app draws its own controls over (a floating
// tab bar on a phone). Everything the console fixes to the bottom (the selection bar, messages) and the page's last
// line move up by that much. A function is asked again when the window changes size (a phone turned sideways).
function hostBottom() {
  let v = HOST && HOST.insets ? HOST.insets.bottom : 0;
  try { if (typeof v === "function") v = v(); } catch { v = 0; }
  const n = Number(v);
  return Number.isFinite(n) ? Math.min(400, Math.max(0, Math.round(n))) : 0;
}
function applyHostInsets() {
  if (!HOST || typeof document === "undefined") return;
  document.documentElement.style.setProperty("--host-bottom", hostBottom() + "px");
}
if (HOST && typeof window !== "undefined") {
  applyHostInsets();
  window.addEventListener("resize", applyHostInsets);
}

// How often to ask again: the area's own pace, never faster than the app allows.
export function pace(ms) {
  return Math.max(ms, HOST_POLL_MS);
}

// Opens an address in a new tab: through the app in hosted mode.
export function openUrl(url) {
  if (!url) return;
  if (HOST && typeof HOST.openUrl === "function") HOST.openUrl(String(url));
  else window.open(url, "_blank", "noopener");
}

// Links that open a new tab go through the app too (help pages, the release page).
if (HOST && typeof HOST.openUrl === "function") {
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[target=_blank]");
    if (!a || !/^https?:/i.test(a.href)) return;
    e.preventDefault();
    HOST.openUrl(a.href);
  }, true);
}

// Hosted mode only (with saveFile): hands a file from a JSON answer {filename, mime, data} to the user through
// the app. method/path/body are the API call that
// answers it; `as=json` or `max_bytes` are added here. Returns null when done, else the error answer.
export async function saveFrom(method, path, body) {
  let r;
  if (method === "GET") {
    r = await api("GET", `${path}${path.includes("?") ? "&" : "?"}as=json&max_bytes=${MAX_FILE_BYTES}`);
  } else {
    r = await api("POST", path, {...(body || {}), max_bytes: MAX_FILE_BYTES});
  }
  if (!r.ok) return r.data;
  HOST.saveFile({filename: r.data.filename, mime: r.data.mime, data: r.data.data});
  return null;
}

// Pictures in hosted mode come as JSON once per address and are kept for this visit (never part of the state
// poll); forgetPictures() after a picture was replaced.
const pictures = new Map();
export function forgetPictures() {
  pictures.clear();
}

// An <img> for a console picture address (/api/sets/picture?… or /api/ai/proposal/picture?…).
export function picture(url, attrs) {
  if (!HOST) return el("img", {...attrs, src: url});
  const img = el("img", attrs);
  if (!pictures.has(url)) {
    pictures.set(url, api("GET", `${url}&as=json&max_px=${THUMB_PX}`).then((r) => {
      if (r.ok) return `data:${r.data.mime};base64,${r.data.data}`;
      pictures.delete(url);  // tried again next time
      return null;
    }));
  }
  pictures.get(url).then((src) => {
    if (src) img.src = src;
    else img.dispatchEvent(new Event("error"));  // as a picture that could not be loaded from an address
  });
  return img;
}

// ---- the API ---------------------------------------------------------------------------------------------------

export async function api(method, path, body) {
  if (HOST) {
    let answer;
    try {
      answer = await HOST.request(method, path, method === "GET" ? undefined : (body ?? {}));
    } catch (e) {
      answer = null;
    }
    const status = answer && Number(answer.status) || 0;
    if (!status) return {ok: false, status: 0, data: {error: "offline", detail: ""}};
    const data = answer.data && typeof answer.data === "object" ? answer.data : {};
    return {ok: status >= 200 && status < 300, status, data};
  }
  const init = {method, headers: {}};
  if (method !== "GET") {
    init.headers["X-Console"] = "1";
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body ?? {});
  }
  let response;
  try {
    response = await fetch(path, init);
  } catch (e) {
    return {ok: false, status: 0, data: {error: "offline", detail: ""}};
  }
  let data = null;
  try {
    data = await response.json();
  } catch (e) {
    data = {};
  }
  return {ok: response.ok, status: response.status, data};
}

export const post = (path, body) => api("POST", path, body);

// The text for an error answer: the translated code, then the console's detail (in English).
export function errorText(data) {
  const code = (data && data.error) || "internal";
  // A class start the console refused for its tunnel: the same message the state gives agents.
  if (data && data.reason === "tunnel" && `tunnel.${code}` in S.en) return t(`tunnel.${code}`);
  // hosted mode: the app may be restarting the console (its VM was replaced); the page reconnects by itself
  const main = code === "offline" ? t(HOST ? "msg.offline_hosted" : "msg.offline") : t("error." + code);
  // An answer with a reason the page knows is said in the page's language instead of the English detail.
  const reasonKey = data && data.reason ? `error.${code}.${data.reason}` : "";
  if (reasonKey && reasonKey in S.en) return main + (S.lang === "zh-TW" ? "" : " ") + t(reasonKey, data.vars || {});
  const detail = data && data.detail ? String(data.detail) : "";
  return detail && detail !== main ? `${main} (${detail})` : main;
}

// A message kept by an area: note("key", vars) or failed(error answer). It is turned into text when drawn,
// so it follows the language menu.
export const note = (key, vars) => ({key, vars});
export const failed = (data) => ({error: data});

export function noteText(n) {
  if (!n) return "";
  if (typeof n === "string") return n;
  return n.error ? errorText(n.error) : t(n.key, n.vars);
}

// A message line inside an area: kind is "ok", "error" or "info"; text is a string or a note.
export function message(slot, text, kind) {
  clear(slot);
  text = noteText(text);
  if (!text) return;
  slot.append(el("p", {class: `message ${kind || "info"}`, role: kind === "error" ? "alert" : "status"}, text));
}

export function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const url = String(reader.result);
      resolve(url.slice(url.indexOf(",") + 1));
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

// How many questions, scoreboards and info pages a set has, as the engine's check counts them: only choice and
// text items are questions.
export function itemCounts(list) {
  const types = (Array.isArray(list) ? list : []).filter((q) => q && typeof q === "object").map((q) => q.type);
  return {questions: types.filter((x) => x === "choice" || x === "text").length,
          scoreboards: types.filter((x) => x === "scoreboard").length,
          pages: types.filter((x) => x === "page").length};
}

// "3 questions, 1 scoreboard, 1 info page"; scoreboards and info pages only when there are some.
export function countText({questions = 0, scoreboards = 0, pages = 0}) {
  const one = (key, n) => t(n === 1 ? key + "_one" : key, {n});
  const parts = [one("sets.n_questions", questions)];
  if (scoreboards) parts.push(one("sets.n_scoreboards", scoreboards));
  if (pages) parts.push(one("sets.n_pages", pages));
  return parts.join(t("sets.count_sep"));
}

// A Traditional Chinese line for a common engine message (data from i18n/engine.zh-TW.json), or null.
export function engineLine(text) {
  if (S.lang !== "zh-TW") return null;
  const row = S.engine.find(([part]) => String(text).includes(part));
  return row ? row[1] : null;
}

// Engine errors and warnings as a list; each in English as the engine gives it, plus a Chinese line if known.
export function checkList(items, kind) {
  return el("ul", {class: `check-list ${kind}`}, items.map((text) => {
    const line = engineLine(text);
    return el("li", {}, el("span", {class: "engine-text"}, text),
              line ? el("span", {class: "engine-zh"}, line) : null);
  }));
}

// The engine's check of a set, the same everywhere (editor, AI proposal, import message): one line with an icon
// when the set is fine; errors and warnings listed in full; the pictures summary folded under "Pictures".
export function checkBox(check) {
  if (!check) return el("div", {class: "check"});
  const warnings = check.warnings && check.warnings.length ? check.warnings : null;
  const box = el("div", {class: `check ${check.ok ? (warnings ? "ok warn" : "ok") : "bad"}`});
  const title = (kind, text) => el("p", {class: `check-title ${kind}`},
    icon(kind === "ok" ? "check-circle" : "alert"), el("span", {}, text));
  if (check.ok) box.append(title("ok", t("check.ok")));
  else box.append(title("bad", t("check.errors", {n: check.errors.length})), checkList(check.errors, "errors"));
  if (warnings) box.append(title("warn", t("check.warnings", {n: warnings.length})), checkList(warnings, "warnings"));
  if (check.pictures) {
    // question pictures and info-page pictures: one Chinese line for each line that has one
    const lines = String(check.pictures).split("\n").map(engineLine).filter(Boolean);
    box.append(el("details", {class: "check-more"},
      el("summary", {}, icon("chevron-right", 14), t("check.pictures")),
      el("div", {class: "check-pictures"},
        el("p", {class: "engine-text pre"}, check.pictures), lines.map((line) => el("p", {class: "engine-zh"}, line)))));
  }
  return box;
}

// A set's title when it has been read in this visit, else its folder path and file name ("a / b / name").
export function setTitle(stem) {
  if (stem === null || stem === undefined) return "";
  return S.titles[stem] ?? String(stem).split("/").join(" / ");
}

export function rememberTitle(stem, title) {
  if (stem && title !== undefined && title !== null) S.titles[stem] = String(title);
}

export function aiName(name) {
  return t("ai.name." + (name || "none"));
}

// Inline "Are you sure? [Yes] [No]" in place of a dialog.
// Escape answers No; Yes gets the focus.
export function confirmInline(slot, question, onYes) {
  clear(slot);
  const yes = el("button", {type: "button", class: "danger small", onclick: () => { clear(slot); onYes(); }}, t("btn.yes"));
  const box = el("span", {class: "confirm", role: "group"}, el("span", {class: "confirm-q"}, question), yes,
    el("button", {type: "button", class: "small", onclick: () => clear(slot)}, t("btn.no")));
  box.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); clear(slot); } });
  slot.append(box);
  yes.focus({preventScroll: true});
}

export function formatTime(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const two = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(r)}` : `${m}:${two(r)}`;
}

// "Dec 18, 1:09 AM" this year, "Dec 18, 2025, 1:09 AM" before (zh-TW: 12月18日 上午1:09).
export function formatDate(epochSeconds) {
  const d = new Date(epochSeconds * 1000);
  const opts = {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"};
  if (d.getFullYear() !== new Date().getFullYear()) opts.year = "numeric";
  return d.toLocaleString(S.lang === "zh-TW" ? "zh-TW" : "en-US", opts);
}

// "Week 3 review: plants" and the file "Week 3 review plants" are the same name to a reader: compare letters and
// digits only, so a list shows a set's file name only when it really says something else.
export function looseKey(text) {
  return String(text || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
}
