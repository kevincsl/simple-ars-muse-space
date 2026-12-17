// The set editor: a form over the set's YAML data. Keys the form doesn't know are shown as "set in the file"
// and kept as they are. Every change is checked by the console (the engine's own rules) after a short pause.
import {S, t, el, clear, put, api, post, errorText, message, note, failed, fileToBase64, checkBox, confirmInline, select,
        field, itemCounts, countText, rememberTitle} from "./core.js";
import {openChange, openEditor} from "./sets.js";
import {usable, correctIndexes, isSelectAll} from "./proposal.js";

const TOP_KEYS = ["title", "subtitle", "code", "language", "audience", "ai_moderation", "math", "theme", "questions"];
const THEME_KEYS = ["accent", "background", "text", "font", "logo"];
const QUESTION_KEYS = {
  choice: ["id", "type", "title", "subtitle", "image", "options", "answer", "multiple", "hide_results", "time_limit"],
  text: ["id", "type", "title", "subtitle", "image", "word_cloud", "multiple", "sort_answers", "time_limit"],
  scoreboard: ["id", "type", "title", "subtitle"],
  page: ["id", "type", "title", "subtitle", "text", "image"],
};
const EVERY_QUESTION_KEY = [...new Set(Object.values(QUESTION_KEYS).flat())];
const ANY_QUESTION_KEYS = ["id", "type", "title", "subtitle"];
const MAX_OPTIONS = 8;
const CHECK_PAUSE_MS = 500;
const MAX_PAGE_TEXT = 1000;
// Small form state kept per question object (not written to the file): an info page's Text / Picture choice
// before a picture is chosen, and questions whose extra correct answers were dropped when select-all went off.
const pageMode = new WeakMap();
const answersDropped = new WeakSet();

const E = {
  stem: null,
  model: null,     // the set's data, changed in place by the form
  locked: false,
  dirty: false,
  check: null,
  seq: 0,          // the newest check request; older answers are dropped
  timer: null,
  msg: null,       // {text, kind}
  root: null,
  ai: false,       // an AI is ready: the Change with AI button is shown
  stamp: null,     // the file's stamp when it was read; a save with another stamp on disk is refused
  conflict: false, // the last save was refused because the file changed on disk: Reload / Save anyway
};

export function isOpen() {
  return E.stem !== null;
}

// The editor is open with changes that are not saved yet.
export function hasUnsaved() {
  return E.stem !== null && E.dirty;
}

// Open a set in the editor. Returns null, or the error answer when it could not be opened.
export async function open(stem) {
  const r = await api("GET", `/api/sets/get?stem=${encodeURIComponent(stem)}`);
  if (!r.ok) {
    E.stem = null;
    return r.data || {};
  }
  Object.assign(E, {stem: r.data.stem, model: r.data.data || {}, locked: r.data.locked, dirty: false, check: r.data.check,
                    msg: null, stamp: r.data.stamp ?? null, conflict: false});
  rememberTitle(E.stem, E.model.title ?? null);
  return null;
}

// Why a set could not be opened, as a message: a file with a mistake, a file that can't be read, or gone.
export function openProblem(err) {
  if (err?.error === "set_unreadable" && err.reason === "mistake") {
    return err.line ? note("editor.mistake_line", {line: err.line}) : note("editor.mistake");
  }
  if (err?.error === "set_unreadable") return failed(err);
  return null;
}

function close() {
  forget();
  S.rebuild();
}

// Close the editor without drawing (the question sets folder changed: the open set is not there any more).
export function closeEditor() {
  forget();
}

function forget() {
  clearTimeout(E.timer);
  Object.assign(E, {stem: null, model: null, dirty: false, check: null, msg: null, root: null, stamp: null,
                    conflict: false});
}

function changeWithAi() {
  const stem = E.stem;
  forget();
  openChange(stem);
}

export function build(main, st) {
  E.root = main;
  const info = st.sets.find((s) => s.stem === E.stem);
  if (info) E.locked = info.locked;
  E.ai = Boolean(usable(st));
  draw();
}

export function update(main, st) {
  const info = st.sets.find((s) => s.stem === E.stem);
  if (!info) {
    E.msg = {text: note("editor.gone"), kind: "error"};
    showMessage();
    return;
  }
  const ai = Boolean(usable(st));
  if (info.locked !== E.locked || ai !== E.ai) {
    E.locked = info.locked;
    E.ai = ai;
    draw();
  }
}

// ---- drawing -------------------------------------------------------------------------------------------------

function draw() {
  const main = E.root;
  if (!main) return;
  const scroll = window.scrollY;
  clear(main);
  const m = E.model;
  const backSlot = el("span", {class: "confirm-slot"});
  const toolbar = el("div", {class: "toolbar sticky"},
    el("button", {id: "editor-back", onclick: () => (E.dirty
      ? confirmInline(backSlot, t("editor.leave_q"), close) : close())}, t("editor.back")),
    backSlot,
    el("h2", {class: "grow"}, String(m.title ?? E.stem)),
    el("span", {id: "editor-status", class: "hint"}, statusText()),
    E.ai && !E.locked ? el("button", {id: "editor-change-ai", onclick: () => (E.dirty
      ? confirmInline(backSlot, t("editor.leave_q"), changeWithAi) : changeWithAi())}, t("sets.change_ai")) : null,
    el("button", {class: "primary", id: "editor-save", disabled: E.locked || !E.dirty, onclick: save}, t("btn.save")));
  const body = el("fieldset", {class: "plain", disabled: E.locked},
    setCard(m), themeCard(m), questionsCard(m), unknownCard(m, TOP_KEYS, t("editor.set_in_file_top")));
  put(main, toolbar,
    E.locked ? el("p", {class: "message info"}, t("editor.locked")) : null,
    el("div", {id: "editor-message"}),
    el("section", {class: "card check-card"}, el("h3", {}, t("editor.check_title")), el("div", {id: "editor-check"})),
    body);
  showMessage();
  showCheck();
  window.scrollTo(0, scroll);
}

function statusText() {
  if (E.locked) return t("editor.status_locked");
  return E.dirty ? t("editor.status_unsaved") : t("editor.status_saved");
}

function showMessage() {
  const slot = document.getElementById("editor-message");
  if (!slot) return;
  message(slot, E.msg?.text, E.msg?.kind);
  if (E.conflict) {
    put(slot, el("p", {class: "hint", id: "editor-reload-hint"}, t("editor.reload_drops")),
      el("div", {class: "row", id: "editor-conflict"},
      el("button", {id: "editor-reload", onclick: reload}, t("editor.reload")),
      el("button", {class: "danger", id: "editor-save-anyway", onclick: () => save(true)}, t("editor.save_anyway"))));
  }
}

// Read the file again (the changes made here are dropped).
async function reload() {
  const root = E.root;
  const stem = E.stem;
  await open(stem);
  if (!isOpen()) {
    openEditor(stem);  // tries once more and says why it can't be opened
    return;
  }
  E.root = root;
  draw();
}

function showCheck() {
  const slot = document.getElementById("editor-check");
  if (!slot) return;
  clear(slot);
  put(slot, checkBox(E.check));
}

// After every change: mark unsaved and check again after a short pause.
function changed(redraw) {
  E.dirty = true;
  E.msg = null;
  E.conflict = false;
  if (redraw) draw();
  else {
    const status = document.getElementById("editor-status");
    if (status) status.textContent = statusText();
    const saveButton = document.getElementById("editor-save");
    if (saveButton) saveButton.disabled = E.locked;
  }
  clearTimeout(E.timer);
  E.timer = setTimeout(runCheck, CHECK_PAUSE_MS);
}

async function runCheck() {
  const seq = ++E.seq;
  const r = await post("/api/sets/check", {stem: E.stem, data: E.model});
  if (seq !== E.seq || !isOpen()) return;
  if (r.ok) E.check = r.data;
  else E.msg = {text: failed(r.data), kind: "error"};
  showCheck();
  showMessage();
}

// Save; `anyway` saves over a file that was changed on disk since it was read.
async function save(anyway) {
  clearTimeout(E.timer);
  const body = {stem: E.stem, data: E.model};
  if (anyway !== true && E.stamp) body.expected = E.stamp;
  const r = await post("/api/sets/save", body);
  if (!r.ok) {
    E.conflict = r.status === 409 && r.data?.error === "set_changed";
    E.msg = E.conflict ? {text: note("editor.changed_on_disk"), kind: "error"} : {text: failed(r.data), kind: "error"};
    showMessage();
    return;
  }
  E.conflict = false;
  if (r.data.stamp) E.stamp = r.data.stamp;
  if (r.data.stem) E.stem = r.data.stem;
  rememberTitle(E.stem, E.model.title ?? null);
  E.seq++;
  E.check = r.data.check;
  E.dirty = false;
  E.msg = {text: note(r.data.check.ok ? "editor.saved" : "editor.saved_with_errors"), kind: r.data.check.ok ? "ok" : "error"};
  draw();
  S.refresh();
}

// ---- small form parts ----------------------------------------------------------------------------------------

// A text input bound to obj[key]; an empty optional field removes the key.
function textInput(obj, key, opts = {}) {
  const value = obj[key];
  const input = el(opts.multiline ? "textarea" : "input", {
    type: opts.multiline ? null : "text", "data-key": key, maxlength: opts.max ? String(opts.max) : null,
    placeholder: opts.placeholder || null, inputmode: opts.inputmode || null,
    rows: opts.multiline ? String(opts.rows || 2) : null,
    value: value === undefined || value === null ? "" : String(value)});
  input.addEventListener("input", () => {
    if (input.value === "" && !opts.required) delete obj[key];
    else obj[key] = input.value;
    if (opts.after) opts.after();
    changed(false);
  });
  return input;
}

function toggle(label, checked, onchange, key, hint) {
  const box = el("input", {type: "checkbox", checked, "data-key": key});
  box.addEventListener("change", () => onchange(box.checked));
  return el("label", {class: "toggle"}, box, el("span", {}, label), hint ? el("span", {class: "hint"}, hint) : null);
}

function shown(value) {
  try {
    return JSON.stringify(value);
  } catch (e) {
    return String(value);
  }
}

// Keys the form doesn't edit: shown as they are in the file, kept, and removable.
function unknownList(obj, known) {
  const extra = Object.keys(obj).filter((k) => !known.includes(k));
  if (!extra.length) return null;
  return el("div", {class: "in-file"},
    el("p", {class: "hint"}, t("editor.set_in_file")),
    el("ul", {}, extra.map((k) => el("li", {"data-unknown": k},
      el("code", {}, `${k}: ${shown(obj[k])}`), " ",
      el("button", {class: "small", onclick: () => { delete obj[k]; changed(true); }}, t("btn.remove"))))));
}

function unknownCard(obj, known, title) {
  const list = unknownList(obj, known);
  return list ? el("section", {class: "card"}, el("h3", {}, title), list) : null;
}

function pictureUrl(path) {
  return `/api/sets/picture?stem=${encodeURIComponent(E.stem)}&path=${encodeURIComponent(path)}`;
}

// A picture: preview, the path in the set's folder, Choose picture, Remove.
// compact (options): no label and no "No picture" line, only the buttons until a picture is chosen.
function pictureField(obj, key, label, onset, compact) {
  const value = obj[key];
  const file = el("input", {type: "file", accept: "image/png,image/jpeg", class: "hidden", "data-key": key + "-file"});
  const slot = el("span");
  file.addEventListener("change", async () => {
    const f = file.files[0];
    if (!f) return;
    message(slot, t("editor.uploading"), "info");
    const r = await post("/api/sets/picture", {stem: E.stem, name: f.name, data: await fileToBase64(f)});
    if (!r.ok) return message(slot, errorText(r.data), "error");
    if (onset) onset(r.data.path);
    else obj[key] = r.data.path;
    changed(true);
  });
  const isString = typeof value === "string" && value;
  const preview = isString && /\.(png|jpe?g)$/i.test(value)
    ? el("img", {class: "thumb", src: pictureUrl(value), alt: ""}) : null;
  return el("div", {class: compact ? "picture compact" : "picture", "data-picture": key},
    compact ? null : el("span", {class: "field-label"}, label),
    el("div", {class: "picture-row"},
      preview,
      isString ? el("code", {class: "path"}, value) : value !== undefined ? el("code", {}, shown(value))
        : compact ? null : el("span", {class: "hint"}, t("editor.no_picture")),
      el("button", {class: "small", type: "button", onclick: () => file.click()},
         value !== undefined ? t("editor.change_picture") : compact ? label : t("editor.add_picture")),
      value !== undefined ? el("button", {class: "small", type: "button", onclick: () => {
        if (onset) onset(undefined);
        else delete obj[key];
        changed(true);
      }}, t("btn.remove")) : null,
      file, slot));
}

// ---- the set's own fields ------------------------------------------------------------------------------------

function hasTextQuestion(m) {
  return Array.isArray(m.questions) && m.questions.some((q) => q && q.type === "text");
}

function setCard(m) {
  const language = typeof m.language === "string" ? m.language : "bilingual";
  const audience = m.audience === "named" ? "named" : "anonymous";
  const langChoices = ["bilingual", "en", "zh-TW"].map((l) => [l, t("lang." + l)]);
  if (!["bilingual", "en", "zh-TW"].includes(language)) langChoices.push([language, language]);
  return el("section", {class: "card", id: "set-fields"},
    el("h3", {}, t("editor.set_title")),
    el("div", {class: "grid2"},
      field(t("set.title"), textInput(m, "title", {required: true, max: 200,
        after: () => { const h = E.root.querySelector(".toolbar h2"); if (h) h.textContent = m.title; }})),
      field(t("set.subtitle"), textInput(m, "subtitle", {max: 200})),
      field(t("set.code"), textInput(m, "code", {max: 4, inputmode: "numeric", placeholder: "0520"}), t("set.code_hint")),
      field(t("set.language"), select(langChoices, language, (v) => { m.language = v; changed(false); },
                                      {"data-key": "language"}), t("set.language_hint")),
      field(t("set.audience"), select([["anonymous", t("audience.anonymous")], ["named", t("audience.named")]], audience,
        (v) => { m.audience = v; changed(true); }, {"data-key": "audience"}), t("set.audience_hint"))),
    audience === "named" || hasTextQuestion(m) ? toggle(t("set.ai_check"), m.ai_moderation !== false, (on) => {
      if (on) delete m.ai_moderation;
      else m.ai_moderation = false;
      changed(false);
    }, "ai_moderation", t("set.ai_check_hint")) : null,
    toggle(t("set.math"), m.math === true, (on) => {
      if (on) m.math = true;
      else delete m.math;
      changed(false);
    }, "math", t("set.math_hint")));
}

// ---- theme ---------------------------------------------------------------------------------------------------

function themeCard(m) {
  if (m.theme !== undefined && m.theme !== null && (typeof m.theme !== "object" || Array.isArray(m.theme))) {
    return el("section", {class: "card", id: "theme-fields"}, el("h3", {}, t("editor.theme_title")),
      el("div", {class: "in-file"}, el("p", {class: "hint"}, t("editor.set_in_file")),
         el("code", {}, `theme: ${shown(m.theme)}`)));
  }
  const theme = m.theme || {};
  const commit = (redraw) => {
    if (Object.keys(theme).length) m.theme = theme;
    else delete m.theme;
    changed(redraw);
  };
  const fontChoices = [["", t("theme.font_default")], ["sans", t("theme.font_sans")], ["serif", t("theme.font_serif")],
                       ["rounded", t("theme.font_rounded")]];
  if (typeof theme.font === "string" && !["sans", "serif", "rounded"].includes(theme.font)) {
    fontChoices.push([theme.font, theme.font]);
  }
  return el("section", {class: "card", id: "theme-fields"},
    el("h3", {}, t("editor.theme_title")),
    el("p", {class: "hint"}, t("theme.hint")),
    el("div", {class: "grid3"},
      colorField(theme, "accent", t("theme.accent"), "#2c5ea8", commit),
      colorField(theme, "background", t("theme.background"), "#f7f6f3", commit),
      colorField(theme, "text", t("theme.text"), "#111111", commit),
      field(t("theme.font"), select(fontChoices, typeof theme.font === "string" ? theme.font : "", (v) => {
        if (v) theme.font = v;
        else delete theme.font;
        commit(false);
      }, {"data-key": "font"}))),
    pictureField(theme, "logo", t("theme.logo"), (path) => {
      if (path === undefined) delete theme.logo;
      else theme.logo = path;
      if (Object.keys(theme).length) m.theme = theme;
      else delete m.theme;
    }),
    el("p", {class: "hint"}, t("theme.logo_hint")),
    unknownList(theme, THEME_KEYS));
}

function longHex(value) {
  const v = String(value || "").trim();
  if (/^#[0-9a-f]{6}$/i.test(v)) return v.toLowerCase();
  if (/^#[0-9a-f]{3}$/i.test(v)) return "#" + [...v.slice(1)].map((c) => c + c).join("").toLowerCase();
  return null;
}

// A color: the text "#rrggbb" (empty: the standard color) and a color picker next to it.
function colorField(theme, key, label, standard, commit) {
  const text = el("input", {type: "text", "data-key": key, maxlength: "7", placeholder: standard,
                            value: theme[key] === undefined ? "" : String(theme[key])});
  const picker = el("input", {type: "color", "aria-label": label, value: longHex(theme[key]) || standard});
  text.addEventListener("input", () => {
    if (text.value.trim() === "") delete theme[key];
    else theme[key] = text.value.trim();
    const hex = longHex(text.value);
    if (hex) picker.value = hex;
    commit(false);
  });
  picker.addEventListener("input", () => {
    theme[key] = picker.value;
    text.value = picker.value;
    commit(false);
  });
  return field(label, el("span", {class: "color"}, picker, text));
}

// ---- questions -----------------------------------------------------------------------------------------------

function questionsCard(m) {
  if (m.questions !== undefined && !Array.isArray(m.questions)) {
    return el("section", {class: "card"}, el("h3", {}, t("editor.questions_title")),
      el("div", {class: "in-file"}, el("code", {}, `questions: ${shown(m.questions)}`)));
  }
  const list = m.questions || (m.questions = []);
  return el("section", {class: "card", id: "questions"},
    el("h3", {}, t("editor.questions_title"), " ", el("span", {class: "hint"}, countText(itemCounts(list)))),
    list.map((q, i) => questionCard(list, q, i)),
    el("div", {class: "row"},
      el("button", {type: "button", id: "add-choice", onclick: () => addQuestion(list, "choice")}, t("editor.add_choice")),
      el("button", {type: "button", id: "add-text", onclick: () => addQuestion(list, "text")}, t("editor.add_text")),
      el("button", {type: "button", id: "add-scoreboard", onclick: () => addQuestion(list, "scoreboard")},
         t("editor.add_scoreboard")),
      el("button", {type: "button", id: "add-page", onclick: () => addQuestion(list, "page")}, t("editor.add_page"))),
    m.audience !== "named" ? el("p", {class: "hint"}, t("editor.scoreboard_hint")) : null);
}

function newId(list) {
  const taken = new Set(list.map((q) => q && q.id));
  let n = list.length + 1;
  while (taken.has(`q${n}`)) n++;
  return `q${n}`;
}

function addQuestion(list, type) {
  const q = {id: newId(list), type, title: ""};
  if (type === "choice") q.options = ["", ""];
  list.push(q);
  changed(true);
  const cards = E.root.querySelectorAll(".question");
  const last = cards[cards.length - 1];
  if (last) {
    last.scrollIntoView({block: "center"});
    last.querySelector('[data-key="title"]')?.focus();
  }
}

function move(list, i, by) {
  const j = i + by;
  if (j < 0 || j >= list.length) return;
  [list[i], list[j]] = [list[j], list[i]];
  changed(true);
}

// A new type keeps only the keys it has; keys the form doesn't know stay. A question's picture and an info
// page's picture are not the same thing, so the picture goes when a page becomes a question or the other way.
function changeType(q, type) {
  const wasPage = q.type === "page";
  // `multiple` means select-all on a choice question and several answers on a text question: never carry it over.
  if (q.type !== type) delete q.multiple;
  q.type = type;
  const keep = QUESTION_KEYS[type] || ANY_QUESTION_KEYS;
  for (const key of Object.keys(q)) {
    if (EVERY_QUESTION_KEY.includes(key) && !keep.includes(key)) delete q[key];
  }
  if (wasPage !== (type === "page")) delete q.image;
  if (type === "choice" && !Array.isArray(q.options)) q.options = ["", ""];
  changed(true);
}

function questionCard(list, q, i) {
  const removeSlot = el("span", {class: "confirm-slot"});
  const head = el("div", {class: "question-head"},
    el("h4", {}, t("editor.question_n", {n: i + 1})),
    el("span", {class: "grow"}),
    el("button", {type: "button", class: "small", disabled: i === 0, onclick: () => move(list, i, -1)}, t("btn.up")),
    el("button", {type: "button", class: "small", disabled: i === list.length - 1, onclick: () => move(list, i, 1)},
       t("btn.down")),
    el("button", {type: "button", class: "small danger", onclick: () => confirmInline(removeSlot,
      t("editor.remove_question_q"), () => { list.splice(i, 1); changed(true); })}, t("btn.remove")),
    removeSlot);
  if (!q || typeof q !== "object" || Array.isArray(q)) {
    return el("div", {class: "question", "data-q": String(i)}, head,
      el("div", {class: "in-file"}, el("p", {class: "hint"}, t("editor.set_in_file")), el("code", {}, shown(q))));
  }
  const type = typeof q.type === "string" ? q.type : "";
  const typeChoices = [["choice", t("qtype.choice")], ["text", t("qtype.text")], ["scoreboard", t("qtype.scoreboard")],
                       ["page", t("qtype.page")]];
  if (!QUESTION_KEYS[type]) typeChoices.unshift([type, type || t("editor.no_type")]);
  const known = QUESTION_KEYS[type] || ANY_QUESTION_KEYS;
  const typeMenu = select(typeChoices, type, (v) => changeType(q, v), {"data-key": "type"});
  if (type === "page") return pageCard(q, i, head, typeMenu, known);
  return el("div", {class: "question", "data-q": String(i)}, head,
    el("div", {class: "grid2"},
      field(t("q.type"), typeMenu, type === "scoreboard" ? t("q.scoreboard_hint") : null),
      field(t("q.id"), textInput(q, "id", {required: true, max: 40}), t("q.id_hint")),
      field(t("q.title"), textInput(q, "title", {required: true, max: 200, multiline: true})),
      field(t("q.subtitle"), textInput(q, "subtitle", {max: 200}), t("q.subtitle_hint"))),
    type === "choice" || type === "text" ? pictureField(q, "image", t("q.image")) : null,
    type === "choice" ? optionsPart(q) : null,
    type === "choice" ? selectAllPart(q) : null,
    type === "choice" ? answerPart(q) : null,
    type === "text" ? toggle(t("q.answer_list"), q.word_cloud === false, (on) => {
      if (on) q.word_cloud = false;
      else delete q.word_cloud;
      changed(false);
    }, "word_cloud", t("q.answer_list_hint")) : null,
    type === "text" ? toggle(t("q.several_answers"), q.multiple === true, (on) => {
      if (on) q.multiple = true;
      else delete q.multiple;
      changed(false);
    }, "multiple", t("q.several_answers_hint")) : null,
    type === "text" ? field(t("q.sort_answers"), textInput(q, "sort_answers", {max: 200,
                              placeholder: t("q.sort_answers_placeholder")}), t("q.sort_answers_hint")) : null,
    type === "choice" ? toggle(t("q.hide_results"), q.hide_results === true, (on) => {
      if (on) q.hide_results = true;
      else delete q.hide_results;
      changed(false);
    }, "hide_results", t("q.hide_results_hint")) : null,
    type === "choice" || type === "text" ? timePart(q) : null,
    unknownList(q, known));
}

// ---- info pages ----------------------------------------------------------------------------------------------

// Text or Picture: a page has one of them, never both (a title-only page is allowed).
// Decided from the file the first time the card is drawn (a page with neither starts as Text), then kept for
// the question object: removing a picture leaves the card on Picture.
function pageKind(q) {
  if (!pageMode.has(q)) pageMode.set(q, "image" in q ? "picture" : "text");
  return pageMode.get(q);
}

function pageCard(q, i, head, typeMenu, known) {
  const kind = pageKind(q);
  const kindMenu = select([["text", t("page.kind_text")], ["picture", t("page.kind_picture")]], kind, (v) => {
    pageMode.set(q, v);
    if (v === "picture") delete q.text;  // the subtitle goes once a picture is chosen
    else delete q.image;
    changed(true);
  }, {"data-key": "page_kind"});
  const showText = kind === "text" || "text" in q;
  const showPicture = kind === "picture" || "image" in q;
  return el("div", {class: "question page", "data-q": String(i)}, head,
    el("div", {class: "grid2"},
      field(t("q.type"), typeMenu, t("q.page_hint")),
      field(t("q.id"), textInput(q, "id", {required: true, max: 40}), t("q.id_hint")),
      field(t("q.page_title"), textInput(q, "title", {required: true, max: 200, multiline: true})),
      kind === "text" || "subtitle" in q
        ? field(t("q.subtitle"), textInput(q, "subtitle", {max: 200}), t("q.subtitle_hint")) : null,
      field(t("page.kind"), kindMenu)),
    showText ? field(t("page.text"), textInput(q, "text", {multiline: true, rows: 6, max: MAX_PAGE_TEXT}),
                     t("page.text_hint")) : null,
    showPicture ? pictureField(q, "image", t("page.picture"), (path) => {
      if (path === undefined) delete q.image;
      else {
        q.image = path;
        delete q.subtitle;  // picture pages have no subtitle
      }
    }) : null,
    showPicture ? el("p", {class: "hint"}, t("page.picture_hint")) : null,
    kind === "picture" ? el("p", {class: "hint", "data-hint": "no-subtitle"}, t("page.no_subtitle_hint")) : null,
    unknownList(q, known));
}

// ---- options -------------------------------------------------------------------------------------------------

function optionText(opt) {
  if (opt && typeof opt === "object" && !Array.isArray(opt)) return opt.text === undefined ? "" : String(opt.text);
  return opt === undefined || opt === null ? "" : String(opt);
}

function optionsPart(q) {
  if (!Array.isArray(q.options)) {
    return el("div", {class: "in-file"}, el("p", {class: "hint"}, t("editor.set_in_file")),
      el("code", {}, `options: ${shown(q.options)}`), " ",
      el("button", {type: "button", class: "small", onclick: () => { q.options = ["", ""]; changed(true); }},
         t("q.options_reset")));
  }
  const opts = q.options;
  const letters = opts.some((o) => o && typeof o === "object" && o.image !== undefined);
  return el("div", {class: "options"},
    el("span", {class: "field-label"}, t("q.options")),
    el("p", {class: "hint"}, letters ? t("q.options_letters_hint") : t("q.options_hint")),
    opts.map((opt, j) => optionRow(q, opts, opt, j, letters)),
    el("button", {type: "button", class: "small", "data-act": "add-option", disabled: opts.length >= MAX_OPTIONS,
                  onclick: () => { opts.push(""); changed(true); }}, t("q.add_option")));
}

function optionRow(q, opts, opt, j, letters) {
  const isObject = opt && typeof opt === "object" && !Array.isArray(opt);
  const holder = isObject ? opt : {};
  const write = (text, image) => {
    if (image === undefined) {
      if (isObject && Object.keys(opt).some((k) => k !== "text" && k !== "image")) {
        const kept = {...opt};
        delete kept.image;
        kept.text = text;
        opts[j] = kept;
      } else {
        opts[j] = text;
      }
    } else {
      const next = isObject ? {...opt} : {};
      if (text === "") delete next.text;
      else next.text = text;
      next.image = image;
      opts[j] = next;
    }
  };
  const input = el("input", {type: "text", "data-key": "option", maxlength: "80", value: optionText(opt),
                             placeholder: holder.image !== undefined ? t("q.option_picture_only") : ""});
  input.addEventListener("input", () => {
    write(input.value, isObject ? opt.image : undefined);
    // keep the row bound to the current option object
    opt = opts[j];
    changed(false);
  });
  const label = letters ? String.fromCharCode(65 + j) : String(j + 1);
  return el("div", {class: "option", "data-option": String(j)},
    el("span", {class: "option-label"}, label),
    el("div", {class: "grow"}, input,
      pictureField(holder, "image", t("q.option_picture"), (path) => write(optionText(opts[j]), path), true)),
    el("button", {type: "button", class: "small", "data-act": "option-up", disabled: j === 0, onclick: () => {
      // the correct answers move with their options
      moveAnswers(q, opts, (k) => (k === j ? j - 1 : k === j - 1 ? j : k));
      [opts[j - 1], opts[j]] = [opts[j], opts[j - 1]];
      changed(true);
    }}, t("btn.up")),
    el("button", {type: "button", class: "small", "data-act": "option-remove", disabled: opts.length <= 2, onclick: () => {
      moveAnswers(q, opts, (k) => (k === j ? -1 : k > j ? k - 1 : k));
      opts.splice(j, 1);
      changed(true);
    }}, t("btn.remove")));
}

// Before options move or one is removed: where each correct answer goes. map(old 0-based index) is the new
// index, or -1 when that option is removed. Numbers follow their option; a text answer stays as it is unless
// its option is removed. Entries that name no option are kept for the check to report.
function moveAnswers(q, opts, map) {
  if (q.answer === undefined) return;
  keepSelectAll(q);
  const list = Array.isArray(q.answer) ? q.answer : [q.answer];
  const out = [];
  for (const v of list) {
    if (typeof v === "number" && Number.isInteger(v) && v >= 1 && v <= opts.length) {
      const k = map(v - 1);
      if (k >= 0) out.push(k + 1);
    } else if (typeof v === "string") {
      const k = opts.findIndex((o) => optionText(o) === v.trim());
      if (k < 0 || map(k) >= 0) out.push(v);
    } else {
      out.push(v);
    }
  }
  if (!out.length) delete q.answer;
  else if (!Array.isArray(q.answer) || (out.length === 1 && q.multiple !== true)) q.answer = out[0];
  else q.answer = out;
}

// A question shown as select-all only because its answer is a list (no `multiple` in the file) stays select-all
// when its answers are edited down to one.
function keepSelectAll(q) {
  if (isSelectAll(q)) q.multiple = true;
}

// Select all that apply: guests may tick several options (`multiple: true`). Turning it off keeps one correct
// answer, the first.
function selectAllPart(q) {
  const on = isSelectAll(q);
  return el("div", {},
    toggle(t("q.select_all"), on, (yes) => {
      if (yes) {
        q.multiple = true;
        answersDropped.delete(q);
      } else {
        delete q.multiple;
        if (Array.isArray(q.answer)) {
          // keep the correct answer with the lowest option number (an entry naming no option only if none does)
          const found = correctIndexes(q, Array.isArray(q.options) ? q.options : []);
          if (q.answer.length >= 2) answersDropped.add(q);
          if (found.length) q.answer = Math.min(...found) + 1;
          else if (q.answer.length) q.answer = q.answer[0];
          else delete q.answer;
        }
      }
      changed(true);
    }, "multiple", t("q.select_all_hint")),
    !on && answersDropped.has(q) ? el("p", {class: "message info", "data-note": "answers-dropped"},
                                      t("q.answers_dropped")) : null);
}

function optionName(opts, j) {
  const letters = opts.some((o) => o && typeof o === "object" && o.image !== undefined);
  const name = letters ? String.fromCharCode(65 + j) : String(j + 1);
  const text = optionText(opts[j]);
  return text ? `${name}. ${text}` : name;
}

function answerPart(q) {
  const opts = Array.isArray(q.options) ? q.options : [];
  if (isSelectAll(q)) return answerTicks(q, opts);
  let current = "";
  if (q.answer !== undefined) {
    const found = correctIndexes(q, opts);
    const entries = Array.isArray(q.answer) ? q.answer : [q.answer];
    current = found.length === 1 && entries.length === 1 ? String(found[0] + 1) : "file";
  }
  const choices = [["", t("q.answer_none")], ...opts.map((o, j) => [String(j + 1), optionName(opts, j)])];
  if (current === "file") choices.push(["file", `${t("editor.set_in_file")} ${shown(q.answer)}`]);
  return field(t("q.answer"), select(choices, current, (v) => {
    if (v === "") delete q.answer;
    else if (v !== "file") q.answer = Number(v);
    answersDropped.delete(q);
    changed(true);
  }, {"data-key": "answer"}), t("q.answer_hint"));
}

// Select-all: a tick box per option. One ticked is written as a number, two or more as a list, none removes
// the answer (a poll).
function answerTicks(q, opts) {
  const ticked = new Set(correctIndexes(q, opts));
  const entries = q.answer === undefined ? [] : Array.isArray(q.answer) ? q.answer : [q.answer];
  const unknown = entries.length > ticked.size;  // an entry that names no option
  const boxes = opts.map((o, j) => {
    const box = el("input", {type: "checkbox", checked: ticked.has(j), "data-key": "answer-tick", "data-option": String(j)});
    box.addEventListener("change", () => {
      keepSelectAll(q);
      if (box.checked) ticked.add(j);
      else ticked.delete(j);
      const list = [...ticked].sort((a, b) => a - b).map((k) => k + 1);
      if (!list.length) delete q.answer;
      else q.answer = list.length === 1 ? list[0] : list;
      changed(false);
    });
    return el("label", {}, box, el("span", {}, optionName(opts, j)));
  });
  return el("div", {class: "field", "data-answers": ""},
    el("span", {class: "field-label"}, t("q.answers")),
    el("div", {class: "answer-ticks"}, boxes),
    unknown ? el("p", {class: "hint"}, `${t("editor.set_in_file")} ${shown(q.answer)}`) : null,
    el("p", {class: "hint"}, t("q.answers_hint")));
}

// ---- time limit ----------------------------------------------------------------------------------------------

function timeMode(value) {
  if (value === undefined) return "none";
  if (typeof value === "number") return "timed";
  if (Array.isArray(value) && value.length === 2) return value[0] === 0 && value[1] === 0 ? "open" : "quick";
  return "file";
}

function seconds(text) {
  const v = text.trim();
  return /^\d+$/.test(v) ? Number(v) : v;
}

function numberInput(value, key, oninput) {
  const input = el("input", {type: "text", inputmode: "numeric", class: "num", "data-key": key,
                             value: value === undefined ? "" : String(value)});
  input.addEventListener("input", () => {
    oninput(seconds(input.value));
    changed(false);
  });
  return input;
}

function timePart(q) {
  const mode = timeMode(q.time_limit);
  const choices = [["none", t("time.none")], ["timed", t("time.timed")], ["quick", t("time.quick")],
                   ["open", t("time.open")]];
  if (mode === "file") choices.push(["file", `${t("editor.set_in_file")} ${shown(q.time_limit)}`]);
  const menu = select(choices, mode, (v) => {
    let answerSeconds = mode === "timed" ? q.time_limit : mode === "quick" ? q.time_limit[1] : 20;
    if (!answerSeconds) answerSeconds = 20;
    if (v === "none") delete q.time_limit;
    else if (v === "timed") q.time_limit = answerSeconds;
    else if (v === "quick") q.time_limit = [5, answerSeconds];
    else if (v === "open") q.time_limit = [0, 0];
    changed(true);
  }, {"data-key": "time_mode"});
  const parts = [field(t("time.label"), menu)];
  if (mode === "timed") {
    parts.push(field(t("time.answer"), numberInput(q.time_limit, "time_answer", (v) => { q.time_limit = v; }),
                     t("time.answer_hint")));
  } else if (mode === "quick") {
    const pair = q.time_limit;
    parts.push(field(t("time.read"), numberInput(pair[0], "time_read", (v) => { pair[0] = v; }), t("time.read_hint")),
               field(t("time.answer"), numberInput(pair[1], "time_answer", (v) => { pair[1] = v; }),
                     t("time.answer_hint")));
  }
  return el("div", {class: "time"}, el("div", {class: "grid3"}, parts),
            mode === "quick" ? el("p", {class: "hint"}, t("time.quick_hint")) : null,
            mode === "open" ? el("p", {class: "hint"}, t("time.open_hint")) : null);
}
