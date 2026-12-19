// The welcome card: the language step at the first start, then, whenever Question sets is empty, the offer of
// the sample question sets.
import {S, t, el, put, post, errorText} from "./core.js";
import {icon} from "./ui.js";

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
  return el("div", {class: "panel welcome", role: "region", "aria-label": t("welcome.title")},
    el("span", {class: "welcome-mark", "aria-hidden": "true"}, icon("globe", 20)),
    el("h2", {}, t("welcome.title")),
    el("p", {}, t("welcome.language")),
    el("div", {class: "welcome-buttons"}, button("en", "English"), button("zh-TW", "中文")));
}

function samplesStep(notify) {
  const box = el("div", {class: "panel welcome", role: "region", "aria-label": t("welcome.title")});
  const buttons = () => Array.from(box.querySelectorAll("button"));

  async function add() {
    buttons().forEach((b) => { b.disabled = true; });
    box.querySelector("#welcome-add")?.classList.add("busy");
    put(box, el("p", {class: "hint", id: "welcome-adding"}, t("welcome.adding")));
    const r = await post("/api/samples/add", {language: S.lang});
    if (!r.ok) {
      notify(errorText(r.data), "error");
      buttons().forEach((b) => { b.disabled = false; });
      box.querySelector("#welcome-add")?.classList.remove("busy");
      box.querySelector("#welcome-adding")?.remove();
      return;
    }
    S.tab = "sets";
    // the samples go into their own folder in the top folder: open it
    S.folder = r.data.folder || "";
    post("/api/sets/open_folder", {path: S.folder});
    await S.refresh();
    S.rebuild();
    const failed = (r.data.failed || []).length;
    notify(t("welcome.added", {count: r.data.added.length, folder: r.data.folder || t("sets.all")})
           + (failed ? " " + t("welcome.not_added", {count: failed}) : ""), "ok");
  }

  put(box,
    el("span", {class: "welcome-mark", "aria-hidden": "true"}, icon("sets", 20)),
    el("h2", {}, t("welcome.title")),
    el("p", {}, t("welcome.samples")),
    el("div", {class: "welcome-buttons"},
      el("button", {class: "primary", id: "welcome-add", onclick: add}, t("welcome.add"))));
  return box;
}
