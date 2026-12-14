// The About area: what simple-ars and the console are, who made them, where the code lives, and the versions.
import {S, t, el, put} from "./core.js";

const REPO = "https://github.com/samsonchen/simple-ars";
const SITE_EN = "https://samsonchen.github.io/simple-ars/";
const SITE_ZH = "https://samsonchen.github.io/simple-ars/zh-tw/";

const A = {sig: ""};

export function build(main, st) {
  A.sig = "";
  put(main, el("section", {class: "card", id: "about"}));
  update(main, st);
}

export function update(main, st) {
  const v = st.versions || {};
  const sig = JSON.stringify([v, st.update, S.lang]);
  if (sig === A.sig) return;
  A.sig = sig;
  const box = main.querySelector("#about");
  const link = (href, text, id) => el("a", {href, target: "_blank", rel: "noopener", id}, text);
  const site = S.lang === "zh-TW" ? SITE_ZH : SITE_EN;
  box.replaceChildren(...[
    el("h2", {}, t("about.title")),
    el("p", {}, t("about.what")),
    el("p", {}, t("about.console")),
    el("dl", {class: "facts", id: "about-facts"},
      el("dt", {}, t("about.console_version")), el("dd", {id: "about-console-version"}, v.version || ""),
      el("dt", {}, t("about.core_version")), el("dd", {id: "about-core-version"}, v.core_version || ""),
      el("dt", {}, t("about.author")), el("dd", {}, "Samson Chen"),
      el("dt", {}, t("about.license")), el("dd", {}, t("about.license_text")),
      el("dt", {}, t("about.repo")), el("dd", {}, link(REPO, REPO, "about-repo")),
      el("dt", {}, t("about.site")), el("dd", {}, link(site, site, "about-site")),
      el("dt", {}, t("about.issues")), el("dd", {}, link(REPO + "/issues", REPO + "/issues", "about-issues"))),
    st.update ? el("p", {class: "notice info", id: "about-update"}, t("header.update", {version: st.update}), " ",
      link(REPO + "/releases", t("header.update_link"))) : null,
    el("p", {class: "hint"}, t("about.issues_hint"))].filter(Boolean));
}
