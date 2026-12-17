// The welcome card shown at the first start: the language step, then the offer of the sample question sets.
import {S, t, el, clear, put, post, errorText} from "./core.js";

// st is the GET /api/state answer; onLanguage(lang) saves the language; notify(text, kind) shows a page notice.
// Returns null when there is nothing to ask.
export function card(st, onLanguage, notify) {
  const w = st && st.welcome;
  if (!w || (!w.ask_language && !w.ask_samples)) return null;
  if (w.ask_language) return languageStep(onLanguage);
  return samplesStep(notify);
}

function languageStep(onLanguage) {
  const button = (lang, label) => el("button", {class: S.lang === lang ? "primary" : "", "data-lang": lang,
                                                 onclick: () => onLanguage(lang)}, label);
  return el("div", {class: "card welcome"},
    el("h2", {}, t("welcome.title")),
    el("p", {}, t("welcome.language")),
    el("div", {class: "welcome-buttons"}, button("en", "English"), button("zh-TW", "中文")));
}

function samplesStep(notify) {
  const box = el("div", {class: "card welcome"});
  const buttons = () => Array.from(box.querySelectorAll("button"));

  async function add() {
    buttons().forEach((b) => { b.disabled = true; });
    put(box, el("p", {class: "hint", id: "welcome-adding"}, t("welcome.adding")));
    const r = await post("/api/samples/add", {language: S.lang});
    if (!r.ok) {
      notify(errorText(r.data), "error");
      buttons().forEach((b) => { b.disabled = false; });
      box.querySelector("#welcome-adding")?.remove();
      return;
    }
    S.tab = "sets";
    if (S.folder) {  // the samples go into the top folder: show it
      S.folder = "";
      post("/api/sets/open_folder", {path: ""});
    }
    await S.refresh();
    S.rebuild();
    const failed = (r.data.failed || []).length;
    notify(t("welcome.added", {count: r.data.added.length})
           + (failed ? " " + t("welcome.not_added", {count: failed}) : ""), "ok");
  }

  async function dismiss(never) {
    buttons().forEach((b) => { b.disabled = true; });
    const r = await post("/api/samples/dismiss", {never});
    if (!r.ok) {
      notify(errorText(r.data), "error");
      buttons().forEach((b) => { b.disabled = false; });
      return;
    }
    await S.refresh();
  }

  put(box,
    el("h2", {}, t("welcome.title")),
    el("p", {}, t("welcome.samples")),
    el("div", {class: "welcome-buttons"},
      el("button", {class: "primary", id: "welcome-add", onclick: add}, t("welcome.add")),
      el("button", {id: "welcome-not-now", onclick: () => dismiss(false)}, t("welcome.not_now")),
      el("button", {id: "welcome-never", onclick: () => dismiss(true)}, t("welcome.never"))));
  return box;
}
