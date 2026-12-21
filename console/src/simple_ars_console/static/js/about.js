// The About area: what simple-ars and the console are, who made them, where the code lives, and the versions.
import {S, t, el, put, hosted} from "./core.js";
import {btn, icon, pageHeader, notice} from "./ui.js";

const REPO = "https://github.com/samsonchen/simple-ars";
const SITE_EN = "https://samsonchen.github.io/simple-ars/";
const SITE_ZH = "https://samsonchen.github.io/simple-ars/zh-tw/";

const A = {sig: ""};

export function build(main, st) {
  A.sig = "";
  put(main, el("div", {class: "about-area"},
    pageHeader(t("about.title"), t(hosted ? "page.about_hosted" : "page.about")),
    el("div", {id: "about", class: "about"})));
  update(main, st);
}

// An address without "https://" and the last slash, for reading.
const short = (href) => href.replace(/^https?:\/\//, "").replace(/\/$/, "");

export function update(main, st) {
  const v = st.versions || {};
  const sig = JSON.stringify([v, st.update, S.lang]);
  if (sig === A.sig) return;
  A.sig = sig;
  const box = main.querySelector("#about");
  const link = (href, text, id) => el("a", {href, target: "_blank", rel: "noopener", id},
                                      el("span", {}, text), icon("external", 14));
  const site = S.lang === "zh-TW" ? SITE_ZH : SITE_EN;
  const fact = (label, value, ddAttrs) => el("div", {class: "about-fact"}, el("dt", {}, label), el("dd", ddAttrs || {}, value));
  box.replaceChildren(...[
    st.update ? notice("info", el("p", {id: "about-update"}, t("header.update", {version: st.update}), " ",
      el("a", {href: REPO + "/releases", target: "_blank", rel: "noopener"}, t("header.update_link")))) : null,
    el("div", {class: "about-text"}, el("p", {}, t(hosted ? "about.what_hosted" : "about.what")), el("p", {}, t("about.console"))),
    el("dl", {class: "about-facts", id: "about-facts"},
      fact(t("about.console_version"), v.version || "", {id: "about-console-version", class: "num"}),
      fact(t("about.core_version"), v.core_version || "", {id: "about-core-version", class: "num"}),
      fact(t("about.author"), "Samson Chen"),
      fact(t("about.license"), t("about.license_text")),
      fact(t("about.repo"), link(REPO, short(REPO), "about-repo")),
      fact(t("about.site"), link(site, short(site), "about-site")),
      fact(t("about.issues"), link(REPO + "/issues", short(REPO + "/issues"), "about-issues"))),
    // hosted mode: Settings has no Save logs there; the app's AI agent saves them (POST /api/support/logs)
    hosted ? el("p", {class: "about-hint"}, t("about.issues_hint_hosted"))
      : el("p", {class: "about-hint"}, t("about.issues_hint"), " ",
          btn(t("about.to_settings"), {class: "link", id: "about-to-settings", onclick: () => S.show("settings")})),
  ].filter(Boolean));
}
