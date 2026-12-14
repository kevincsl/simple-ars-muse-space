// The Sets area: the list of question sets, new set, import, export, duplicate, delete; the editor opens here.
import {S, t, el, clear, put, post, errorText, message, note, failed, noteText, fileToBase64, checkBox, confirmInline, formatDate,
        select, field} from "./core.js";
import * as editor from "./editor.js";

const LANGS = ["bilingual", "en", "zh-TW"];
let listSignature = "";
let lastMessage = null;  // {text, kind, check, extra} shown above the list after an action (notes, not text)

export function build(main, st) {
  if (editor.isOpen()) {
    editor.build(main, st);
    return;
  }
  listSignature = "";
  put(main, 
    el("section", {class: "card"},
      el("h2", {}, t("sets.title")),
      el("div", {id: "sets-message"}),
      el("div", {id: "sets-list"})),
    el("section", {class: "card"}, el("h2", {}, t("sets.new_title")), newSetForm()),
    el("section", {class: "card"}, el("h2", {}, t("sets.import_title")), importForm()));
  showMessage();
  update(main, st);
}

export function update(main, st) {
  if (editor.isOpen()) {
    editor.update(main, st);
    return;
  }
  const signature = JSON.stringify([st.sets, S.lang]);
  if (signature === listSignature) return;
  listSignature = signature;
  const box = main.querySelector("#sets-list");
  if (box) drawList(box, st.sets);
}

export function openEditor(stem) {
  editor.open(stem).then(() => {
    S.tab = "sets";
    S.rebuild();
  });
}

function say(text, kind, extra) {
  lastMessage = text ? {text, kind, ...(extra || {})} : null;
  showMessage();
}

function showMessage() {
  const slot = document.getElementById("sets-message");
  if (!slot) return;
  if (!lastMessage) {
    clear(slot);
    return;
  }
  message(slot, lastMessage.text, lastMessage.kind);
  if (lastMessage.extra) put(slot, el("p", {class: "message info"}, noteText(lastMessage.extra)));
  if (lastMessage.check) put(slot, checkBox(lastMessage.check));
}

function drawList(box, list) {
  clear(box);
  if (!list.length) {
    put(box, el("p", {class: "hint"}, t("sets.empty")));
    return;
  }
  const rows = list.map((s) => {
    const confirmSlot = el("span", {class: "confirm-slot"});
    const actions = el("div", {class: "actions"},
      el("button", {class: "primary small", "data-act": "edit", onclick: () => openEditor(s.stem)}, t("btn.edit")),
      el("button", {class: "small", "data-act": "class", onclick: () => startClassFor(s.stem)}, t("sets.use_in_class")),
      el("a", {class: "button small", href: `/api/export/${encodeURIComponent(s.stem)}`, download: "",
               "data-act": "export"}, t("btn.export")),
      el("button", {class: "small", "data-act": "save-export", onclick: () => saveExport(s.stem)}, t("sets.save_export")),
      el("button", {class: "small", "data-act": "duplicate", onclick: () => duplicate(s.stem)}, t("btn.duplicate")),
      el("button", {class: "small danger", "data-act": "delete", disabled: s.locked,
                    onclick: () => confirmInline(confirmSlot, t("sets.delete_q", {title: s.title}),
                                                 () => remove(s.stem))}, t("btn.delete")),
      confirmSlot);
    return el("tr", {"data-stem": s.stem},
      el("td", {}, el("strong", {}, s.title), el("div", {class: "hint mono"}, s.stem),
         s.locked ? el("div", {class: "tag"}, t("sets.in_class")) : null),
      el("td", {}, t("sets.n_questions", {n: s.questions})),
      el("td", {}, t("lang." + (LANGS.includes(s.language) ? s.language : "bilingual"))),
      el("td", {}, t(s.audience === "named" ? "audience.named" : "audience.anonymous")),
      el("td", {class: "hint"}, formatDate(s.modified)),
      el("td", {}, actions));
  });
  put(box, el("table", {class: "sets"},
    el("thead", {}, el("tr", {},
      ["sets.col_title", "sets.col_questions", "sets.col_language", "sets.col_audience", "sets.col_modified", "sets.col_actions"]
        .map((k) => el("th", {}, t(k))))),
    el("tbody", {}, rows)));
}

function newSetForm() {
  const title = el("input", {type: "text", id: "new-set-title", maxlength: "200", placeholder: t("sets.new_placeholder")});
  let lang = S.lang === "zh-TW" ? "zh-TW" : "en";
  const langMenu = select(LANGS.map((l) => [l, t("lang." + l)]), lang, (v) => { lang = v; }, {id: "new-set-language"});
  const slot = el("div");
  const form = el("form", {class: "row", onsubmit: async (e) => {
    e.preventDefault();
    const r = await post("/api/sets/create", {title: title.value.trim(), language: lang});
    if (!r.ok) return message(slot, errorText(r.data), "error");
    await S.refresh();
    openEditor(r.data.stem);
  }},
    field(t("sets.new_name"), title), field(t("set.language"), langMenu),
    el("button", {class: "primary", type: "submit", id: "new-set-create"}, t("sets.create")));
  return el("div", {}, form, el("p", {class: "hint"}, t("sets.new_hint")), slot);
}

function importForm() {
  const input = el("input", {type: "file", id: "import-file", accept: ".yaml,.yml,.zip"});
  const slot = el("div");
  input.addEventListener("change", async () => {
    const file = input.files[0];
    if (!file) return;
    message(slot, t("sets.importing"), "info");
    const r = await post("/api/import", {filename: file.name, data: await fileToBase64(file)});
    input.value = "";
    clear(slot);
    if (!r.ok) return say(failed(r.data), "error");
    await S.refresh();
    say(note("sets.imported", {title: S.state.sets.find((s) => s.stem === r.data.stem)?.title || r.data.stem}), "ok",
        {extra: r.data.had_comments ? note("sets.comments_note") : null, check: r.data.check});
  });
  return el("div", {}, field(t("sets.import_label"), input), el("p", {class: "hint"}, t("sets.import_hint")), slot,
    el("p", {}, el("button", {class: "small", onclick: openExports}, t("sets.open_exports"))));
}

async function openExports() {
  const r = await post("/api/open", {what: "exports"});
  if (!r.ok) say(failed(r.data), "error");
}

async function saveExport(stem) {
  const r = await post("/api/export/save", {stem});
  if (!r.ok) return say(failed(r.data), "error");
  say(note("sets.saved_export", {name: r.data.name}), "ok");
}

async function duplicate(stem) {
  const r = await post("/api/sets/duplicate", {stem});
  if (!r.ok) return say(failed(r.data), "error");
  await S.refresh();
  say(note("sets.duplicated"), "ok");
}

async function remove(stem) {
  const r = await post("/api/sets/delete", {stem});
  if (!r.ok) return say(failed(r.data), "error");
  await S.refresh();
  say(note("sets.deleted"), "ok");
}

function startClassFor(stem) {
  S.classSet = stem;
  S.show("class");
}
