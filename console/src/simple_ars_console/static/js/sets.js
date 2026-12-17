// The Sets area: the list of question sets, new set, import, export, duplicate, delete; the editor and the
// Change with AI view open here.
import {S, t, el, clear, put, post, errorText, message, note, failed, noteText, fileToBase64, checkBox, confirmInline, formatDate,
        select, field, setTitle, countText} from "./core.js";
import * as editor from "./editor.js";
import {usable, active, errorPart, attachPart, attachments, send, proposalPart} from "./proposal.js";

const LANGS = ["bilingual", "en", "zh-TW"];
let listSignature = "";
let lastMessage = null;  // {text, kind, check, extra, open} shown above the list after an action (notes, not text)

// The Change with AI view: the set it is for (null: not open), the request and the revise box.
const C = {stem: null, prompt: "", files: [], revise: "", reviseFiles: [], sending: false, msg: null, sig: "",
           root: null};

export function build(main, st) {
  if (editor.isOpen()) {
    editor.build(main, st);
    return;
  }
  if (C.stem !== null) {
    C.root = main;
    C.sig = "";
    updateChange(st);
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
  if (C.stem !== null) {
    updateChange(st);
    return;
  }
  const ai = usable(st);
  const signature = JSON.stringify([st.sets, ai, S.lang]);
  if (signature === listSignature) return;
  listSignature = signature;
  const box = main.querySelector("#sets-list");
  if (box) drawList(box, st.sets, ai);
}

export function openEditor(stem) {
  editor.open(stem).then(() => {
    if (editor.isOpen()) Object.assign(C, {stem: null, root: null, msg: null});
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
  if (lastMessage.open) {
    const stem = lastMessage.open;
    put(slot, el("p", {}, el("button", {class: "primary small", id: "sets-open-editor",
                                        onclick: () => { say(null); openEditor(stem); }}, t("ai.open_in_editor"))));
  }
}

function drawList(box, list, ai) {
  clear(box);
  if (!list.length) {
    put(box, el("p", {class: "hint"}, t("sets.empty")));
    return;
  }
  const rows = list.map((s) => {
    const confirmSlot = el("span", {class: "confirm-slot"});
    const actions = el("div", {class: "actions"},
      el("button", {class: "primary small", "data-act": "edit", onclick: () => openEditor(s.stem)}, t("btn.edit")),
      ai && !s.locked ? el("button", {class: "small", "data-act": "change-ai", onclick: () => openChange(s.stem)},
                           t("sets.change_ai")) : null,
      el("button", {class: "small", "data-act": "class", onclick: () => startClassFor(s.stem)}, t("sets.use_in_class")),
      el("a", {class: "button small", href: `/api/export?stem=${encodeURIComponent(s.stem)}`, download: "",
               "data-act": "export"}, t("btn.export")),
      el("button", {class: "small", "data-act": "save-export", onclick: () => saveExport(s.stem)}, t("sets.save_export")),
      el("button", {class: "small", "data-act": "duplicate", onclick: () => duplicate(s.stem)}, t("btn.duplicate")),
      el("button", {class: "small danger", "data-act": "delete", disabled: s.locked,
                    onclick: () => confirmInline(confirmSlot, t("sets.delete_q", {title: s.title, bin: bin()}),
                                                 () => remove(s.stem))}, t("btn.delete")),
      confirmSlot);
    return el("tr", {"data-stem": s.stem},
      el("td", {}, el("strong", {}, s.title), el("div", {class: "hint mono"}, s.stem),
         s.locked ? el("div", {class: "tag"}, t("sets.in_class")) : null),
      el("td", {}, countText(s)),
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

// What the system calls its trash: Trash, Recycle Bin.
function bin() {
  return t("bin." + (S.state?.trash || "other"));
}

async function remove(stem) {
  const r = await post("/api/sets/delete", {stem});
  if (!r.ok) return say(failed(r.data), "error");
  await S.refresh();
  say(note("sets.deleted", {bin: bin()}), "ok");
}

function startClassFor(stem) {
  S.classSet = stem;
  S.show("class");
}

// ---- Change with AI ------------------------------------------------------------------------------------------

// Open the Change with AI view for a set (from the list, the editor or Write with AI).
export function openChange(stem) {
  if (C.stem !== stem) Object.assign(C, {prompt: "", files: [], revise: "", reviseFiles: [], msg: null});
  C.stem = stem;
  S.tab = "sets";
  S.rebuild();
}

function closeChange() {
  Object.assign(C, {stem: null, root: null, msg: null});
  S.rebuild();
}

const ui = {
  redraw: () => {
    C.sig = "";
    if (S.state) updateChange(S.state);
  },
  say: (text, kind) => {
    C.msg = text ? {text, kind} : null;
    const slot = document.getElementById("change-message");
    if (slot) message(slot, C.msg?.text, C.msg?.kind);
  },
  accepted: (stem) => {
    const title = String(S.state?.proposal?.set?.title ?? setTitle(stem));  // the new title (the list is not reloaded yet)
    Object.assign(C, {stem: null, root: null, msg: null, prompt: "", files: [], revise: "", reviseFiles: []});
    lastMessage = {text: note("change.accepted", {title}), kind: "ok", open: stem};
    S.rebuild();
  },
};

function updateChange(st) {
  if (C.stem === null || !C.root) return;
  const info = st.sets.find((s) => s.stem === C.stem) || null;
  const sig = JSON.stringify([st.proposal, usable(st), info, st.sets.map((s) => [s.stem, s.title, s.locked]),
                              S.lang, C.sending]);
  if (sig === C.sig) return;
  C.sig = sig;
  drawChange(C.root, st, info);
}

function drawChange(main, st, info) {
  const scroll = window.scrollY;
  clear(main);
  const title = info ? info.title : C.stem;
  put(main,
    el("div", {class: "toolbar"},
      el("button", {id: "change-back", onclick: closeChange}, t("editor.back")),
      el("h2", {class: "grow"}, t("change.title", {title}))),
    el("div", {id: "change-message"}),
    put(el("section", {class: "card", id: "change-card"}), changeBody(st, info)));
  ui.say(C.msg?.text, C.msg?.kind);
  window.scrollTo(0, scroll);
}

function changeBody(st, info) {
  if (!info) return el("p", {class: "message error", role: "alert"}, t("editor.gone"));
  const p = st.proposal;
  if (active(p) && p.mode !== "modify") {
    return el("div", {class: "elsewhere", id: "change-elsewhere"},
      el("p", {}, t("change.create_elsewhere")),
      el("button", {id: "change-go-ai", onclick: () => S.show("ai")}, t("change.go_ai")));
  }
  if (active(p) && p.target !== C.stem) {
    return el("div", {class: "elsewhere", id: "change-elsewhere"},
      el("p", {}, t("change.other_set", {title: setTitle(p.target)})),
      el("button", {id: "change-go-other", onclick: () => openChange(p.target)}, t("change.go_other")));
  }
  if (active(p)) return proposalPart(st, C, ui);
  if (!usable(st)) return el("p", {class: "message info", id: "change-no-ai"}, t("change.no_ai"));
  if (info.locked) return el("p", {class: "message info", id: "change-locked"}, t("change.locked"));
  return el("div", {},
    p.state === "error" && p.mode === "modify" && p.target === C.stem ? errorPart(p) : null,
    changeForm());
}

function changeForm() {
  const prompt = el("textarea", {id: "change-prompt", rows: "5", placeholder: t("change.prompt_placeholder"),
                                 value: C.prompt});
  prompt.addEventListener("input", () => { C.prompt = prompt.value; });
  return el("form", {class: "stack", onsubmit: async (e) => {
    e.preventDefault();
    if (!C.prompt.trim()) return ui.say(note("ai.prompt_empty"), "error");
    const body = {mode: "modify", prompt: C.prompt, target: C.stem, attachments: await attachments(C.files)};
    await send(C, ui, "/api/ai/propose", body, () => { C.files = []; });
  }},
    field(t("change.prompt"), prompt, t("change.prompt_hint")),
    attachPart(C.files, ui.redraw),
    el("div", {class: "row"},
      el("button", {class: "primary", type: "submit", id: "change-send", disabled: C.sending},
         C.sending ? t("ai.sending") : t("ai.send"))));
}
