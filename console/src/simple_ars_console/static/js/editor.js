// The set editor: a form over the set's YAML data. Keys the form doesn't know are shown as "set in the file"
// and kept as they are. Every change is checked by the console (the engine's own rules) after a short pause.
import {S, t, el, clear, put, api, post, errorText, message, note, failed, fileToBase64, checkBox, confirmInline, select,
        field, itemCounts, countText, rememberTitle} from "./core.js";
import {openChange, openEditor} from "./sets.js";
import {usable, correctIndexes, isSelectAll} from "./proposal.js";
import {btn, icon} from "./ui.js";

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
  lookOpen: null,  // the Look section is open (null: open when the set has a theme)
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
                    msg: null, stamp: r.data.stamp ?? null, conflict: false, lookOpen: null});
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
  const backSlot = el("span", {class: "confirm-slot editor-confirm"});
  const aiSlot = el("span", {class: "confirm-slot editor-confirm end"});
  const toolbar = el("div", {class: "toolbar sticky editor-bar"},
    btn(t("editor.back"), {class: "ghost small", icon: "chevron-left", id: "editor-back", onclick: () => (E.dirty
      ? confirmInline(backSlot, t("editor.leave_q"), close) : close())}),
    el("span", {class: "editor-bar-sep", "aria-hidden": "true"}),
    el("h2", {class: "grow"}, String(m.title ?? E.stem)),
    el("span", {id: "editor-status", class: "editor-status"}),
    E.ai && !E.locked ? btn(t("sets.change_ai"), {class: "small", icon: "ai", id: "editor-change-ai", onclick: () => (E.dirty
      ? confirmInline(aiSlot, t("editor.leave_q"), changeWithAi) : changeWithAi())}) : null,
    btn(t("btn.save"), {class: "primary small", icon: "check", id: "editor-save", disabled: E.locked || !E.dirty,
                        onclick: save}),
    backSlot, aiSlot);
  const body = el("fieldset", {class: "plain editor-form", disabled: E.locked},
    setCard(m), themeCard(m), questionsCard(m), unknownCard(m, TOP_KEYS, t("editor.set_in_file_top")));
  put(main, el("div", {class: "editor"}, toolbar,
    E.locked ? el("div", {class: "notice info editor-locked"}, icon("info"),
                  el("div", {class: "grow"}, t("editor.locked"))) : null,
    el("div", {id: "editor-message"}),
    el("div", {id: "editor-check"}),
    body));
  showStatus();
  showMessage();
  showCheck();
  window.scrollTo(0, scroll);
}

function statusText() {
  if (E.locked) return t("editor.status_locked");
  return E.dirty ? t("editor.status_unsaved") : t("editor.status_saved");
}

// The save state in the toolbar: a small dot and the words (the dot carries no text).
function showStatus() {
  const node = document.getElementById("editor-status");
  if (!node) return;
  clear(node);
  node.className = `editor-status ${E.locked ? "locked" : E.dirty ? "unsaved" : "saved"}`;
  put(node, el("span", {class: "dot", "aria-hidden": "true"}), statusText());
}

function showMessage() {
  const slot = document.getElementById("editor-message");
  if (!slot) return;
  message(slot, E.msg?.text, E.msg?.kind);
  if (E.conflict) {
    put(slot, el("div", {class: "editor-conflict"},
      el("p", {class: "hint", id: "editor-reload-hint"}, t("editor.reload_drops")),
      el("div", {class: "actions", id: "editor-conflict"},
        btn(t("editor.reload"), {class: "small", icon: "refresh", id: "editor-reload", onclick: reload}),
        btn(t("editor.save_anyway"), {class: "small danger", id: "editor-save-anyway", onclick: () => save(true)}))));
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

// The check result as one notice: a single line when the set is fine, the full lists when it has errors or
// warnings. The pictures summary folds under a "Pictures" line.
function showCheck() {
  const slot = document.getElementById("editor-check");
  if (!slot) return;
  clear(slot);
  if (!E.check) return;
  const c = E.check;
  const kind = !c.ok ? "error" : c.warnings && c.warnings.length ? "warn" : "ok";
  const box = checkBox(c);
  const pictures = box.querySelector(".check-pictures");
  if (pictures) {
    const more = el("details", {class: "check-more"}, el("summary", {}, icon("chevron-right", 14), t("check.pictures")));
    pictures.replaceWith(more);
    more.append(pictures);
  }
  put(slot, el("div", {class: `notice ${kind} editor-check`, role: kind === "error" ? "alert" : null},
    icon(kind === "ok" ? "check-circle" : "alert"),
    el("div", {class: "grow"}, el("h3", {class: "sr-only"}, t("editor.check_title")), box)));
}

// After every change: mark unsaved and check again after a short pause.
function changed(redraw) {
  E.dirty = true;
  E.msg = null;
  E.conflict = false;
  if (redraw) draw();
  else {
    showStatus();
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
  return el("label", {class: "toggle"}, box,
    el("span", {class: "toggle-text"}, el("span", {class: "toggle-label"}, label),
       hint ? el("span", {class: "hint"}, hint) : null));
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
      el("code", {}, `${k}: ${shown(obj[k])}`),
      btn(t("btn.remove"), {class: "ghost small", onclick: () => { delete obj[k]; changed(true); }})))));
}

// One part of the editor: a heading line, then its body.
function part(attrs, title, hint, ...body) {
  return el("section", {...attrs, class: ["ed-part", attrs.class || ""].join(" ").trim()},
    el("div", {class: "ed-head"}, el("h3", {}, title), hint ? el("p", {class: "hint"}, hint) : null),
    body);
}

function unknownCard(obj, known, title) {
  const list = unknownList(obj, known);
  return list ? part({}, title, null, el("div", {class: "ed-panel"}, list)) : null;
}

function pictureUrl(path) {
  return `/api/sets/picture?stem=${encodeURIComponent(E.stem)}&path=${encodeURIComponent(path)}`;
}

// A picture: preview, the path in the set's folder, Choose picture, Remove. The file input stays hidden and is
// opened from our own button, so every word is in the page's language.
// opts.compact (options): only a small picture button, or the thumbnail and a remove button; opts.status is where
// upload messages go; opts.hint is a line under the field.
function pictureField(obj, key, label, onset, opts = {}) {
  const {compact, hint} = opts;
  const value = obj[key];
  const file = el("input", {type: "file", accept: "image/png,image/jpeg", class: "hidden", "data-key": key + "-file",
                            tabindex: "-1", "aria-hidden": "true"});
  const slot = opts.status || el("div", {class: "picture-status"});
  const choose = () => file.click();
  const remove = () => {
    if (onset) onset(undefined);
    else delete obj[key];
    changed(true);
  };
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
  const canShow = isString && /\.(png|jpe?g)$/i.test(value);
  if (compact) {
    let parts;
    if (value === undefined) {
      parts = [btn(label, {icon: "image", iconOnly: true, class: "ghost small", onclick: choose})];
    } else {
      parts = [
        canShow
          ? el("button", {type: "button", class: "thumb-button", title: value, "aria-label": t("editor.change_picture"),
                          onclick: choose}, el("img", {class: "thumb", src: pictureUrl(value), alt: ""}))
          : el("code", {class: "path", title: isString ? value : null}, isString ? value : shown(value)),
        canShow ? null : btn(t("editor.change_picture"), {icon: "image", iconOnly: true, class: "ghost small", onclick: choose}),
        btn(t("editor.remove_picture"), {icon: "x", iconOnly: true, class: "ghost small", onclick: remove})];
    }
    return el("div", {class: "picture compact", "data-picture": key}, parts, file, opts.status ? null : slot);
  }
  return el("div", {class: "picture", "data-picture": key},
    el("span", {class: "field-label"}, label),
    value === undefined
      ? el("div", {class: "picture-row"}, el("span", {class: "hint"}, t("editor.no_picture")),
          btn(t("editor.add_picture"), {class: "small", icon: "upload", onclick: choose}))
      : el("div", {class: "picture-row"},
          canShow ? el("img", {class: "thumb", src: pictureUrl(value), alt: ""}) : null,
          el("div", {class: "picture-main"},
            el("code", {class: "path"}, isString ? value : shown(value)),
            el("div", {class: "actions"},
              btn(t("editor.change_picture"), {class: "small", icon: "upload", onclick: choose}),
              btn(t("btn.remove"), {class: "small ghost", onclick: remove})))),
    hint ? el("p", {class: "hint"}, hint) : null,
    file, slot);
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
  const wide = (node) => { node.classList.add("span-3"); return node; };
  const third = (node) => { node.classList.add("span-2"); return node; };
  return part({id: "set-fields"}, t("editor.set_title"), null,
    el("div", {class: "ed-panel"},
      el("div", {class: "ed-grid six"},
        wide(field(t("set.title"), textInput(m, "title", {required: true, max: 200,
          after: () => { const h = E.root.querySelector(".toolbar h2"); if (h) h.textContent = m.title; }}))),
        wide(field(t("set.subtitle"), textInput(m, "subtitle", {max: 200}))),
        third(field(t("set.code"), textInput(m, "code", {max: 4, inputmode: "numeric", placeholder: "0520"}),
                    t("set.code_hint"))),
        third(field(t("set.language"), select(langChoices, language, (v) => { m.language = v; changed(false); },
                                              {"data-key": "language"}), t("set.language_hint"))),
        third(field(t("set.audience"), select([["anonymous", t("audience.anonymous")], ["named", t("audience.named")]],
          audience, (v) => { m.audience = v; changed(true); }, {"data-key": "audience"}), t("set.audience_hint")))),
      el("div", {class: "ed-toggles"},
        audience === "named" || hasTextQuestion(m) ? toggle(t("set.ai_check"), m.ai_moderation !== false, (on) => {
          if (on) delete m.ai_moderation;
          else m.ai_moderation = false;
          changed(false);
        }, "ai_moderation", t("set.ai_check_hint")) : null,
        toggle(t("set.math"), m.math === true, (on) => {
          if (on) m.math = true;
          else delete m.math;
          changed(false);
        }, "math", t("set.math_hint")))));
}

// ---- theme ---------------------------------------------------------------------------------------------------

// Look: a section that opens and closes (open at first when the set has a theme), every field inside it.
function lookPart(m, ...body) {
  const hasTheme = m.theme !== undefined && m.theme !== null &&
    !(typeof m.theme === "object" && !Array.isArray(m.theme) && !Object.keys(m.theme).length);
  const open = E.lookOpen ?? hasTheme;
  const box = el("details", {class: "ed-part look", id: "theme-fields", open},
    el("summary", {class: "ed-head"}, icon("chevron-right"),
      el("h3", {}, t("editor.theme_title")), el("p", {class: "hint"}, t("theme.hint"))),
    el("div", {class: "ed-panel"}, body));
  box.addEventListener("toggle", () => { E.lookOpen = box.open; });
  return box;
}

function themeCard(m) {
  if (m.theme !== undefined && m.theme !== null && (typeof m.theme !== "object" || Array.isArray(m.theme))) {
    return lookPart(m, el("div", {class: "in-file"}, el("p", {class: "hint"}, t("editor.set_in_file")),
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
  return lookPart(m,
    el("div", {class: "ed-grid four"},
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
    }, {hint: t("theme.logo_hint")}),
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
    return part({}, t("editor.questions_title"), null,
      el("div", {class: "in-file"}, el("code", {}, `questions: ${shown(m.questions)}`)));
  }
  const list = m.questions || (m.questions = []);
  const add = (id, type, label) => btn(label, {icon: "plus", class: "small", id, onclick: () => addQuestion(list, type)});
  return el("section", {class: "ed-part", id: "questions"},
    el("div", {class: "ed-head"},
      el("h3", {}, t("editor.questions_title"), " ", el("span", {class: "hint"}, countText(itemCounts(list))))),
    el("div", {class: "q-list"}, list.map((q, i) => questionCard(list, q, i))),
    el("div", {class: "add-row"},
      add("add-choice", "choice", t("editor.add_choice")),
      add("add-text", "text", t("editor.add_text")),
      add("add-scoreboard", "scoreboard", t("editor.add_scoreboard")),
      add("add-page", "page", t("editor.add_page")),
      m.audience !== "named" ? el("p", {class: "hint"}, t("editor.scoreboard_hint")) : null));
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

// The head line of a question: its number, the type menu, then Up, Down and Remove as small icon buttons.
function questionHead(list, q, i, typeMenu) {
  const removeSlot = el("span", {class: "confirm-slot"});
  return el("div", {class: "question-head"},
    el("h4", {}, t("editor.question_n", {n: i + 1})),
    typeMenu,
    el("span", {class: "grow"}),
    btn(t("btn.up"), {icon: "arrow-up", iconOnly: true, class: "ghost small", "data-act": "question-up",
                      disabled: i === 0, onclick: () => move(list, i, -1)}),
    btn(t("btn.down"), {icon: "arrow-down", iconOnly: true, class: "ghost small", "data-act": "question-down",
                        disabled: i === list.length - 1, onclick: () => move(list, i, 1)}),
    btn(t("btn.remove"), {icon: "trash", iconOnly: true, class: "ghost small danger", "data-act": "remove-question",
      onclick: () => confirmInline(removeSlot, t("editor.remove_question_q"), () => { list.splice(i, 1); changed(true); })}),
    removeSlot);
}

function questionCard(list, q, i) {
  if (!q || typeof q !== "object" || Array.isArray(q)) {
    return el("div", {class: "question", "data-q": String(i)}, questionHead(list, q, i, null),
      el("div", {class: "in-file"}, el("p", {class: "hint"}, t("editor.set_in_file")), el("code", {}, shown(q))));
  }
  const type = typeof q.type === "string" ? q.type : "";
  const typeChoices = [["choice", t("qtype.choice")], ["text", t("qtype.text")], ["scoreboard", t("qtype.scoreboard")],
                       ["page", t("qtype.page")]];
  if (!QUESTION_KEYS[type]) typeChoices.unshift([type, type || t("editor.no_type")]);
  const known = QUESTION_KEYS[type] || ANY_QUESTION_KEYS;
  const typeMenu = select(typeChoices, type, (v) => changeType(q, v),
                          {"data-key": "type", class: "q-type", "aria-label": t("q.type"), title: t("q.type")});
  const head = questionHead(list, q, i, typeMenu);
  if (type === "page") return pageCard(q, i, head, known);
  const votes = type === "choice" || type === "text";
  return el("div", {class: `question ${type || "unknown"}`, "data-q": String(i)}, head,
    type === "scoreboard" ? el("p", {class: "hint q-type-hint"}, t("q.scoreboard_hint")) : null,
    el("div", {class: "ed-grid two"},
      span2(field(t("q.title"), textInput(q, "title", {required: true, max: 200, multiline: true}))),
      field(t("q.subtitle"), textInput(q, "subtitle", {max: 200}), t("q.subtitle_hint")),
      field(t("q.id"), textInput(q, "id", {required: true, max: 40}), t("q.id_hint"))),
    votes ? pictureField(q, "image", t("q.image")) : null,
    type === "choice" ? optionsPart(q) : null,
    type === "choice" ? el("div", {class: "q-settings"},
      el("div", {class: "ed-toggles"},
        selectAllPart(q),
        toggle(t("q.hide_results"), q.hide_results === true, (on) => {
          if (on) q.hide_results = true;
          else delete q.hide_results;
          changed(false);
        }, "hide_results", t("q.hide_results_hint"))),
      answerPart(q),
      timePart(q)) : null,
    type === "text" ? el("div", {class: "q-settings"},
      el("div", {class: "ed-toggles"},
        toggle(t("q.answer_list"), q.word_cloud === false, (on) => {
          if (on) q.word_cloud = false;
          else delete q.word_cloud;
          changed(false);
        }, "word_cloud", t("q.answer_list_hint")),
        toggle(t("q.several_answers"), q.multiple === true, (on) => {
          if (on) q.multiple = true;
          else delete q.multiple;
          changed(false);
        }, "multiple", t("q.several_answers_hint"))),
      field(t("q.sort_answers"), textInput(q, "sort_answers", {max: 200,
            placeholder: t("q.sort_answers_placeholder")}), t("q.sort_answers_hint")),
      timePart(q)) : null,
    unknownList(q, known));
}

function span2(node) {
  node.classList.add("span-2");
  return node;
}

// ---- info pages ----------------------------------------------------------------------------------------------

// Text or Picture: a page has one of them, never both (a title-only page is allowed).
// Decided from the file the first time the card is drawn (a page with neither starts as Text), then kept for
// the question object: removing a picture leaves the card on Picture.
function pageKind(q) {
  if (!pageMode.has(q)) pageMode.set(q, "image" in q ? "picture" : "text");
  return pageMode.get(q);
}

function pageCard(q, i, head, known) {
  const kind = pageKind(q);
  const kindMenu = select([["text", t("page.kind_text")], ["picture", t("page.kind_picture")]], kind, (v) => {
    pageMode.set(q, v);
    if (v === "picture") delete q.text;  // the subtitle goes once a picture is chosen
    else delete q.image;
    changed(true);
  }, {"data-key": "page_kind"});
  const showText = kind === "text" || "text" in q;
  const showPicture = kind === "picture" || "image" in q;
  const showSubtitle = kind === "text" || "subtitle" in q;
  return el("div", {class: "question page", "data-q": String(i)}, head,
    el("p", {class: "hint q-type-hint"}, t("q.page_hint")),
    el("div", {class: "ed-grid two"},
      span2(field(t("q.page_title"), textInput(q, "title", {required: true, max: 200, multiline: true}))),
      field(t("page.kind"), kindMenu),
      field(t("q.id"), textInput(q, "id", {required: true, max: 40}), t("q.id_hint")),
      showSubtitle ? span2(field(t("q.subtitle"), textInput(q, "subtitle", {max: 200}), t("q.subtitle_hint"))) : null,
      kind === "picture" ? el("p", {class: "hint span-2", "data-hint": "no-subtitle"}, t("page.no_subtitle_hint")) : null),
    showText ? field(t("page.text"), textInput(q, "text", {multiline: true, rows: 6, max: MAX_PAGE_TEXT}),
                     t("page.text_hint")) : null,
    showPicture ? pictureField(q, "image", t("page.picture"), (path) => {
      if (path === undefined) delete q.image;
      else {
        q.image = path;
        delete q.subtitle;  // picture pages have no subtitle
      }
    }, {hint: t("page.picture_hint")}) : null,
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
      btn(t("q.options_reset"), {class: "small", onclick: () => { q.options = ["", ""]; changed(true); }}));
  }
  const opts = q.options;
  const letters = opts.some((o) => o && typeof o === "object" && o.image !== undefined);
  return el("div", {class: "options"},
    el("div", {class: "options-head"},
      el("span", {class: "field-label"}, t("q.options")),
      el("span", {class: "hint"}, letters ? t("q.options_letters_hint") : t("q.options_hint"))),
    el("div", {class: "option-list"}, opts.map((opt, j) => optionRow(q, opts, opt, j, letters))),
    btn(t("q.add_option"), {icon: "plus", class: "ghost small add-option", "data-act": "add-option",
                            disabled: opts.length >= MAX_OPTIONS, onclick: () => { opts.push(""); changed(true); }}));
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
  const label = letters ? String.fromCharCode(65 + j) : String(j + 1);
  const input = el("input", {type: "text", "data-key": "option", maxlength: "80", value: optionText(opt),
                             "aria-label": t("editor.option_n", {n: label}),
                             placeholder: holder.image !== undefined ? t("q.option_picture_only") : ""});
  input.addEventListener("input", () => {
    write(input.value, isObject ? opt.image : undefined);
    // keep the row bound to the current option object
    opt = opts[j];
    changed(false);
  });
  const status = el("div", {class: "option-status"});
  return el("div", {class: "option", "data-option": String(j)},
    el("span", {class: "option-label", "aria-hidden": "true"}, label),
    input,
    pictureField(holder, "image", t("q.option_picture"), (path) => write(optionText(opts[j]), path),
                 {compact: true, status}),
    btn(t("btn.up"), {icon: "arrow-up", iconOnly: true, class: "ghost small", "data-act": "option-up", disabled: j === 0,
      onclick: () => {
        // the correct answers move with their options
        moveAnswers(q, opts, (k) => (k === j ? j - 1 : k === j - 1 ? j : k));
        [opts[j - 1], opts[j]] = [opts[j], opts[j - 1]];
        changed(true);
      }}),
    btn(t("btn.remove"), {icon: "trash", iconOnly: true, class: "ghost small", "data-act": "option-remove",
      disabled: opts.length <= 2, onclick: () => {
        moveAnswers(q, opts, (k) => (k === j ? -1 : k > j ? k - 1 : k));
        opts.splice(j, 1);
        changed(true);
      }}),
    status);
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
    !on && answersDropped.has(q) ? el("p", {class: "message info answers-dropped", "data-note": "answers-dropped"},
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
  return el("div", {class: "ed-grid two"}, field(t("q.answer"), select(choices, current, (v) => {
    if (v === "") delete q.answer;
    else if (v !== "file") q.answer = Number(v);
    answersDropped.delete(q);
    changed(true);
  }, {"data-key": "answer"}), t("q.answer_hint")));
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
    return el("label", {class: "answer-tick"}, box, el("span", {}, optionName(opts, j)));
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
  return el("div", {class: "time"}, el("div", {class: "ed-grid time-grid"}, parts),
            mode === "quick" ? el("p", {class: "hint"}, t("time.quick_hint")) : null,
            mode === "open" ? el("p", {class: "hint"}, t("time.open_hint")) : null);
}
