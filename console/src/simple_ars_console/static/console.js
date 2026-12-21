// The console page: sidebar (areas, language menu), notices, the six areas, and polling GET /api/state.
// Every setting, the page language included, is saved through POST /api/settings; the page keeps nothing in
// the browser.
import {S, t, el, clear, put, api, post, errorText, select, rememberTitle, hosted, pace} from "./js/core.js";
import * as sets from "./js/sets.js";
import * as ai from "./js/ai.js";
import * as classArea from "./js/classarea.js";
import * as results from "./js/results.js";
import * as settings from "./js/settings.js";
import * as about from "./js/about.js";
import * as welcome from "./js/welcome.js";
import {icon, btn, liveDot, notice as uiNotice, skeleton} from "./js/ui.js";

const AREAS = {sets, ai, class: classArea, results, settings, about};
const BUSY_CLASS = ["starting", "checking", "running", "stopping"];
const FAST_MS = pace(1000);
const SLOW_MS = pace(5000);

let pollTimer = null;
let polling = false;
let welcomeSig = "";
let pollErrorShown = false;  // the toast shows the state poll's own error, which the next good poll closes

async function loadText() {
  const [en, zh, engine] = await Promise.all(
    ["i18n/en.json", "i18n/zh-TW.json", "i18n/engine.zh-TW.json"].map((p) => fetch(p).then((r) => r.json())));
  S.en = en;
  S.texts = {"en": en, "zh-TW": zh};
  S.engine = engine;
  // the page's own version (hosted mode: the app's copy of this folder may be older or newer than the console)
  S.page = await fetch("version.json").then((r) => r.json()).catch(() => null);
}

// Hosted mode: the page copied into the app must match the console it talks to. A different API version stops
// class starts (S.contractOk); a different console version only shows the notice.
function pageMismatch(st) {
  if (!hosted || !st || !st.versions) return null;
  const page = S.page || {};
  if (page.api_version !== st.api_version) return "api";
  if (page.console !== st.versions.version) return "version";
  return null;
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

// ---- frame: sidebar, notices, toast -----------------------------------------------------------------------------

const NAV_MAIN = ["class", "sets", "ai", "results"];
const NAV_MORE = ["settings", "about"];

function navButton(name, st) {
  const running = name === "class" && st && BUSY_CLASS.includes(st.class.state);
  return el("button", {type: "button", class: `tab${S.tab === name ? " active" : ""}`, role: "tab", "data-area": name,
                       "aria-selected": S.tab === name ? "true" : "false",
                       "aria-current": S.tab === name ? "page" : null, onclick: () => show(name)},
    icon(name, 16), el("span", {class: "tab-label"}, t("tab." + name)),
    running ? el("span", {class: "live", "data-live": "class"}, liveDot(), t("nav.running")) : null);
}

function sidebar() {
  const st = S.state;
  const langMenu = select([["en", "English"], ["zh-TW", "中文"]], S.lang, chooseLanguage,
                          {id: "language", "aria-label": t("header.language")});
  const v = st && st.versions;
  return el("aside", {class: "sidebar"},
    el("div", {class: "brand"},
      el("span", {class: "brand-mark", "aria-hidden": "true"}, icon("class", 14)),
      el("h1", {}, t("app.title"))),
    el("nav", {class: "tabs", role: "tablist", "aria-label": t("app.title"), "aria-orientation": "vertical"},
      NAV_MAIN.map((n) => navButton(n, st)), el("div", {class: "tab-sep", role: "presentation"}),
      NAV_MORE.map((n) => navButton(n, st))),
    el("div", {class: "sidebar-foot"},
      el("label", {class: "lang"}, icon("globe", 16), el("span", {class: "sr-only"}, t("header.language")), langMenu),
      v && v.version ? el("p", {class: "version"}, `console ${v.version} · core ${v.core_version}`) : null));
}

function notices(st) {
  const out = [];
  if (st && st.update) {
    out.push(uiNotice("info", t("header.update", {version: st.update}), " ",
      el("a", {href: "https://github.com/samsonchen/simple-ars/releases", target: "_blank", rel: "noopener"},
         t("header.update_link"))));
  }
  const mismatch = pageMismatch(st);
  if (mismatch) {
    out.push(uiNotice(mismatch === "api" ? "error" : "info",
      t(mismatch === "api" ? "header.page_api" : "header.page_version",
        {page: (S.page && S.page.console) || "?", console: st.versions.version})));
  }
  if (st && st.versions && !st.versions.core_ok) {
    out.push(uiNotice("error",
      t("header.core_old", {have: st.versions.core_version, need: st.versions.min_core_version})));
  }
  return out;
}

// The page message is a toast at the bottom: it floats over the page, so nothing on the page moves when it comes or
// goes. ok and info go away after 8 seconds (never while the pointer or the focus is in it), errors and messages with
// more in them stay until closed. `more` is extra content under the text: lines, a check result, buttons.
// Areas call it as S.toast(text, kind, more); S.toast("") closes it.
let toastTimer = null;
function notice(text, kind, more) {
  const box = document.getElementById("page-message");
  if (!box) return;
  pollErrorShown = false;
  clearTimeout(toastTimer);
  clear(box);
  if (!text) return;
  const k = kind || "info";
  const extra = (Array.isArray(more) ? more : [more]).filter(Boolean);
  const toast = el("div", {class: `toast ${k}`},
    el("span", {class: "toast-icon"}, icon(k === "ok" ? "check-circle" : k === "error" ? "alert" : "info", 16)),
    el("div", {class: "toast-body"},
      el("p", {class: `message ${k}`, role: k === "error" ? "alert" : "status"}, text),
      extra.length ? el("div", {class: "toast-more"}, extra) : null),
    btn(t("btn.close"), {icon: "x", iconOnly: true, class: "toast-close", onclick: () => notice("", "")}));
  put(box, toast);
  if (k === "error" || extra.length) return;
  const later = () => { toastTimer = setTimeout(() => notice("", ""), 8000); };
  toast.addEventListener("mouseenter", () => clearTimeout(toastTimer));
  toast.addEventListener("focusin", () => clearTimeout(toastTimer));
  toast.addEventListener("mouseleave", later);
  later();
}
S.toast = notice;

// ---- areas -----------------------------------------------------------------------------------------------------

function show(name) {
  if (!AREAS[name]) return;
  S.tab = name;
  rebuild();
  window.scrollTo(0, 0);
}

function drawWelcome() {
  const box = document.getElementById("welcome");
  if (!box) return;
  welcomeSig = JSON.stringify(S.state && S.state.welcome);
  clear(box);
  put(box, welcome.card(S.state, chooseLanguage, notice));
  welcomeAlone();
}

// On Class, where the page opens, the welcome card is the page: with no sets Class has nothing to start, and its
// "no sets" panel would only repeat the card. A class running, a class to reconnect or a message keeps Class
// visible under the card. Other areas always stay, so a set can still be made or imported by hand.
function welcomeAlone() {
  const main = document.getElementById("area");
  const box = document.getElementById("welcome");
  if (!main || !box) return;
  const busy = main.querySelector("#class-running, #class-results, #class-recovery:not([hidden]), #class-message > *");
  main.hidden = Boolean(box.firstChild) && S.tab === "class" && !busy;
}

// The same one line as at the bottom of the core's pages.
function credit() {
  const site = S.lang === "zh-TW" ? "https://samsonchen.github.io/simple-ars/zh-tw/" : "https://samsonchen.github.io/simple-ars/";
  return el("footer", {class: "credit"}, "Simple Audience Response System by Samson Chen, ",
    el("a", {href: site, target: "_blank", rel: "noopener noreferrer"}, site));
}

function drawNav() {
  const nav = document.querySelector(".sidebar");
  if (nav) nav.replaceWith(sidebar());
  showActiveTab();
}

// On a phone the areas are one row that scrolls sideways: the chosen area's tab is always in view.
function showActiveTab() {
  const tabs = document.querySelector(".tabs");
  const tab = tabs && tabs.querySelector(".tab.active");
  if (!tab || tabs.scrollWidth <= tabs.clientWidth) return;
  const left = tab.offsetLeft - tabs.offsetLeft, right = left + tab.offsetWidth;
  if (left < tabs.scrollLeft) tabs.scrollLeft = left - 8;
  else if (right > tabs.scrollLeft + tabs.clientWidth) tabs.scrollLeft = right - tabs.clientWidth + 8;
}

function rebuild() {
  const root = document.getElementById("app");
  // the toast stays when the page is drawn again (another area, another language)
  const toast = document.getElementById("page-message") || el("div", {id: "page-message", "aria-live": "polite"});
  clear(root);
  const main = el("main", {id: "area", "data-area": S.tab});
  put(root, el("div", {class: "frame"},
    sidebar(),
    el("div", {class: "content"},
      el("div", {class: "content-inner"},
        el("div", {id: "notices"}, notices(S.state)),
        el("section", {id: "welcome"}),
        main),
      credit())),
    toast);
  if (S.state) AREAS[S.tab].build(main, S.state);
  else put(main, skeleton(4));
  drawWelcome();
  showActiveTab();
}

let navSig = "";
function update() {
  const notes = document.getElementById("notices");
  if (notes) {
    clear(notes);
    put(notes, ...notices(S.state));
  }
  const sig = JSON.stringify([S.state.class.state, S.state.versions]);
  if (sig !== navSig) { navSig = sig; drawNav(); }
  if (JSON.stringify(S.state.welcome) !== welcomeSig) drawWelcome();
  const main = document.getElementById("area");
  if (!main) return;
  if (!main.firstChild || main.firstChild.getAttribute?.("aria-busy") === "true") {
    clear(main);
    AREAS[S.tab].build(main, S.state);
  } else {
    AREAS[S.tab].update(main, S.state);
  }
  welcomeAlone();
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
      S.contractOk = pageMismatch(r.data) !== "api";
      for (const s of r.data.sets) rememberTitle(s.stem, s.title);
      if (S.folder === null) S.folder = r.data.settings.open_folder || "";
      if (r.data.sets_notice && r.data.sets_notice.length) S.setsNotice = r.data.sets_notice;
      if (first) {
        useLanguage(S.state.settings.ui_language || browserLanguage());
        rebuild();
      } else {
        update();
      }
      if (pollErrorShown) notice("", "");  // only the poll's own error: an action's error stays until closed
    } else {
      notice(errorText(r.data), "error");
      pollErrorShown = true;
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
S.tab = "class";

async function start() {
  await loadText();
  useLanguage(browserLanguage());
  rebuild();
  await refresh();
}

start();
