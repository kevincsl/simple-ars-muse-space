// The console page: header (language menu, notices), the six areas, and polling GET /api/state.
// Every setting, the page language included, is saved through POST /api/settings; the page keeps nothing in
// the browser.
import {S, t, el, clear, put, api, post, errorText, select, rememberTitle} from "./js/core.js";
import * as sets from "./js/sets.js";
import * as ai from "./js/ai.js";
import * as classArea from "./js/classarea.js";
import * as results from "./js/results.js";
import * as settings from "./js/settings.js";
import * as about from "./js/about.js";
import * as welcome from "./js/welcome.js";

const AREAS = {sets, ai, class: classArea, results, settings, about};
const BUSY_CLASS = ["starting", "checking", "running", "stopping"];
const FAST_MS = 1000;
const SLOW_MS = 5000;

let pollTimer = null;
let polling = false;
let welcomeSig = "";
let errorShown = false;

async function loadText() {
  const [en, zh, engine] = await Promise.all(
    ["/i18n/en.json", "/i18n/zh-TW.json", "/i18n/engine.zh-TW.json"].map((p) => fetch(p).then((r) => r.json())));
  S.en = en;
  S.texts = {"en": en, "zh-TW": zh};
  S.engine = engine;
}

function browserLanguage() {
  const langs = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language];
  return String(langs[0] || "").toLowerCase().startsWith("zh") ? "zh-TW" : "en";
}

function useLanguage(lang) {
  S.lang = lang === "zh-TW" ? "zh-TW" : "en";
  S.dict = S.texts[S.lang];
  document.documentElement.lang = S.lang;
  document.title = t("app.title");
}

async function chooseLanguage(lang) {
  useLanguage(lang);
  rebuild();
  const r = await post("/api/settings", {ui_language: lang});
  if (!r.ok) notice(errorText(r.data), "error");
  else await refresh();
}

// ---- header ----------------------------------------------------------------------------------------------------

function header() {
  const st = S.state;
  const langMenu = select([["en", "English"], ["zh-TW", "中文"]], S.lang, chooseLanguage,
                          {id: "language", "aria-label": t("header.language")});
  const tabs = el("nav", {class: "tabs", role: "tablist"}, Object.keys(AREAS).map((name) =>
    el("button", {class: `tab${S.tab === name ? " active" : ""}`, role: "tab", "data-area": name,
                  "aria-selected": S.tab === name ? "true" : "false", onclick: () => show(name)},
       t("tab." + name))));
  return el("header", {class: "top"},
    el("div", {class: "top-row"},
      el("h1", {}, t("app.title")),
      el("label", {class: "lang"}, el("span", {}, t("header.language")), langMenu)),
    el("div", {id: "notices"}, notices(st)),
    tabs);
}

function notices(st) {
  const out = [];
  if (st && st.update) {
    out.push(el("p", {class: "notice info"}, t("header.update", {version: st.update}), " ",
      el("a", {href: "https://github.com/samsonchen/simple-ars/releases", target: "_blank", rel: "noopener"},
         t("header.update_link"))));
  }
  if (st && st.versions && !st.versions.core_ok) {
    out.push(el("p", {class: "notice error"},
      t("header.core_old", {have: st.versions.core_version, need: st.versions.min_core_version})));
  }
  return out;
}

function notice(text, kind) {
  const box = document.getElementById("page-message");
  if (!box) return;
  errorShown = kind === "error";
  clear(box);
  if (text) put(box, el("p", {class: `message ${kind}`, role: "alert"}, text));
}

// ---- areas -----------------------------------------------------------------------------------------------------

function show(name) {
  if (!AREAS[name]) return;
  S.tab = name;
  rebuild();
}

function drawWelcome() {
  const box = document.getElementById("welcome");
  if (!box) return;
  welcomeSig = JSON.stringify(S.state && S.state.welcome);
  clear(box);
  put(box, welcome.card(S.state, chooseLanguage, notice));
}

function rebuild() {
  const root = document.getElementById("app");
  clear(root);
  put(root, header(), el("section", {id: "welcome"}), el("div", {id: "page-message"}));
  drawWelcome();
  const main = el("main", {id: "area", "data-area": S.tab});
  put(root, main);
  if (S.state) AREAS[S.tab].build(main, S.state);
  else put(main, el("p", {class: "hint"}, t("msg.loading")));
}

function update() {
  const notes = document.getElementById("notices");
  if (notes) {
    clear(notes);
    put(notes, ...notices(S.state));
  }
  if (JSON.stringify(S.state.welcome) !== welcomeSig) drawWelcome();
  const main = document.getElementById("area");
  if (!main) return;
  if (!main.firstChild || main.firstChild.classList?.contains("hint")) {
    clear(main);
    AREAS[S.tab].build(main, S.state);
  } else {
    AREAS[S.tab].update(main, S.state);
  }
}

// ---- polling ---------------------------------------------------------------------------------------------------

function busy(st) {
  return BUSY_CLASS.includes(st.class.state) || st.proposal.state === "working" || st.ai.state === "checking"
    || st.cloudflared.state === "downloading" || st.report.state === "working";
}

async function refresh() {
  if (polling) return;
  polling = true;
  clearTimeout(pollTimer);
  try {
    const r = await api("GET", "/api/state");
    if (r.ok) {
      const first = S.state === null;
      S.state = r.data;
      for (const s of r.data.sets) rememberTitle(s.stem, s.title);
      if (S.folder === null) S.folder = r.data.settings.open_folder || "";
      if (r.data.sets_notice && r.data.sets_notice.length) S.setsNotice = r.data.sets_notice;
      if (first) {
        useLanguage(S.state.settings.ui_language || browserLanguage());
        rebuild();
      } else {
        update();
      }
      if (errorShown) notice("", "");
    } else {
      notice(errorText(r.data), "error");
    }
  } finally {
    polling = false;
    schedule();
  }
}

function schedule() {
  clearTimeout(pollTimer);
  if (document.hidden) return;
  pollTimer = setTimeout(refresh, S.state && busy(S.state) ? FAST_MS : SLOW_MS);
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(pollTimer);
  else refresh();
});

S.refresh = refresh;
S.rebuild = rebuild;
S.show = show;
S.tab = "sets";

async function start() {
  await loadText();
  useLanguage(browserLanguage());
  rebuild();
  await refresh();
}

start();
