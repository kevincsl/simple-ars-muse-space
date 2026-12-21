// The Sets area: one folder of the question sets folder at a time (path line, subfolders, then sets), with
// new folder, rename, tick to move or delete, new set, import, export, duplicate; the editor and the Change with
// AI view open here.
import {S, t, el, clear, put, api, post, errorText, message, note, failed, noteText, fileToBase64, checkBox,
        confirmInline, formatDate, select, field, setTitle, looseKey, rememberTitle, countText,
        hosted, canSave, saveFrom} from "./core.js";
import * as editor from "./editor.js";
import {btn, icon, menu, filePicker, keepFocus, pageHeader, panel, badge, emptyState, skeleton, notice as noticeBox} from "./ui.js";
import {usable, active, errorPart, attachPart, attachments, send, proposalPart} from "./proposal.js";
import {setsDirPart, forgetSetsDirMessage} from "./settings.js";

const LANGS = ["bilingual", "en", "zh-TW"];
let listSignature = "";
let lastMessage = null;  // {text, kind, check, extra, open, lines}: the page toast after an action (notes, not text)
let shownToast = null;   // the toast element showing lastMessage (gone once closed or replaced)
let barShown = false;    // the selection bar was showing at the last draw (it rises in only when it appears)

// The Change with AI view: the set it is for (null: not open), the request and the revise box.
const C = {stem: null, prompt: "", files: [], revise: "", reviseFiles: [], sending: false, msg: null, sig: "",
           root: null};

// The open folder: its listing, what is ticked, and the inline forms (kept when the list is drawn again).
const F = {
  listing: null,     // GET /api/folder answer for S.folder, or null while it loads
  seq: 0,            // the newest listing request; older answers are dropped
  ticked: new Set(), // "set:<id>" and "folder:<path>"
  moving: null,      // the Move to… list: folder paths, or null when closed
  edit: null,        // {kind: "new" | "folder" | "set", key, value}: a name being typed
  form: null,        // the open form under the page header: "new" (a new set), "import" or null
  missing: false,    // the question sets folder is not there
};

// The search over every folder: the words typed, and the answer for them (null while it is read).
const Q = {text: "", result: null, seq: 0, timer: null};

// Known reasons from the console (in English) for items it did not move or delete.
const REASONS = {
  "in use in class": "reason.in_class",
  "not found": "reason.not_found",
  "a set with that name is already there": "reason.set_taken",
  "a folder with that name is already there": "reason.folder_taken",
  "is already in that folder": "reason.already_there",
  "can't go inside itself": "reason.inside_itself",
  // trash.NO_RECYCLE_BIN (Windows: a USB stick, network or virtual drive)
  "this drive has no Recycle Bin (a USB stick, a network or virtual drive), so nothing was deleted; delete it in File Explorer if you are sure": "reason.no_recycle_bin",
};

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
    pageHeader(t("sets.title"), t("page.sets"),
      btn(t("sets.new_folder"), {icon: "folder", id: "folder-new", onclick: openNewFolder}),
      btn(t("sets.import_title"), {icon: "upload", id: "sets-import-open", "aria-expanded": String(F.form === "import"),
                                   onclick: () => openForm("import")}),
      btn(t("sets.new_title"), {icon: "plus", class: "primary", id: "sets-new-open",
                                "aria-expanded": String(F.form === "new"), onclick: () => openForm("new")})),
    el("div", {id: "sets-forms"}),
    el("div", {class: "path-row", id: "sets-tools"}, el("nav", {class: "crumbs", id: "sets-path",
                                                               "aria-label": t("sets.path_label")}), searchBox()),
    el("div", {id: "sets-list"}));
  drawForms();
  if (lastMessage && shownToast?.isConnected) showMessage();  // the same toast, in the page's new language
  draw();  // the folder as last read, at once; update() reads it again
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
  if (S.setsNotice) {
    say(note("sets.notice_left"), "info", {lines: S.setsNotice});
    S.setsNotice = null;
  }
  const ai = usable(st);
  // Any set or folder added, removed or locked anywhere, or another question sets folder: read the open folder again.
  const signature = JSON.stringify([st.sets, st.folders, st.sets_dir, ai, S.lang]);
  if (signature === listSignature && listingAgrees(st)) return;
  listSignature = signature;
  reload();
}

// The open folder was read between two looks at the state (a class can start and stop, or a folder be added and
// removed on disk, in that time): if it shows the tree, its sets, or a set or folder in use, other than the state
// does now, it is read again.
function listingAgrees(st) {
  const L = F.listing;
  if (!L || !st.sets) return true;
  if (L.tree !== undefined && L.tree !== st.folders) return false;
  const here = (L.path || "").toLowerCase();
  const stateSets = st.sets.filter((s) => (s.folder || "").toLowerCase() === here).map((s) => s.stem.toLowerCase());
  const shownSets = L.sets.map((s) => s.stem.toLowerCase());
  if (stateSets.length !== shownSets.length || !shownSets.every((stem) => stateSets.includes(stem))) return false;
  const inUse = new Set(st.sets.filter((s) => s.locked).map((s) => s.stem.toLowerCase()));
  const folderInUse = (path) => [...inUse].some((stem) => stem.startsWith(path.toLowerCase() + "/"));
  return L.sets.every((s) => Boolean(s.locked) === inUse.has(s.stem.toLowerCase()))
    && L.folders.every((f) => Boolean(f.locked) === folderInUse(f.path));
}

export function openEditor(stem) {
  editor.open(stem).then((err) => {
    if (editor.isOpen()) Object.assign(C, {stem: null, root: null, msg: null});
    else say(editor.openProblem(err) || note("sets.not_found"), "error");
    S.tab = "sets";
    S.rebuild();
  });
}

function say(text, kind, extra) {
  lastMessage = text ? {text, kind, ...(extra || {})} : null;
  showMessage();
}

// The message after an action is the page toast: it floats over the page, so the list never moves for it.
function showMessage() {
  const m = lastMessage;
  if (!m) {
    if (shownToast?.isConnected) S.toast("");
    shownToast = null;
    return;
  }
  const kind = m.kind === "error" ? "error" : m.kind === "ok" ? "ok" : "info";
  S.toast(noteText(m.text), kind, [
    m.extra ? el("p", {}, noteText(m.extra)) : null,
    m.lines && m.lines.length ? el("ul", {class: "message-lines"}, m.lines.map((line) => el("li", {}, line))) : null,
    m.check ? checkBox(m.check) : null,
    m.open ? el("p", {class: "notice-actions"}, btn(t("ai.open_in_editor"), {class: "primary small", id: "sets-open-editor",
                                                    icon: "edit", onclick: () => { say(null); openEditor(m.open); }})) : null,
  ].filter(Boolean));
  shownToast = document.querySelector("#page-message .toast");
}

// ---- the open folder -----------------------------------------------------------------------------------------

// Read the open folder again and draw it. A folder that is gone opens the top instead.
async function reload() {
  const seq = ++F.seq;
  const st = S.state;
  if (st && st.sets_dir && !st.sets_dir.available) {
    if (!F.missing) forgetSetsDirMessage();
    F.missing = true;
    F.listing = null;
    draw();
    return;
  }
  const path = S.folder || "";
  const r = await api("GET", `/api/folder?path=${encodeURIComponent(path)}`);
  if (seq !== F.seq) return;
  if (!r.ok && r.data?.error === "not_found" && path !== "") {
    await go("");
    return;
  }
  if (!r.ok) {
    F.missing = r.data?.error === "sets_dir_missing";
    F.listing = null;
    if (!F.missing) say(failed(r.data), "error");
    draw();
    return;
  }
  F.missing = false;
  F.listing = r.data;
  for (const s of r.data.sets) rememberTitle(s.stem, s.title);
  draw();
}

// Open a folder ("" is the top) and keep it for the next visit.
async function go(path) {
  stopSearch();
  if (path !== (S.folder || "")) {
    F.ticked.clear();
    F.moving = null;
    F.edit = null;
  }
  S.folder = path;
  post("/api/sets/open_folder", {path});
  await reload();
}

// After an action: read the folder again, and the state (other tabs' set lists).
async function after() {
  await reload();
  if (searching()) await runSearch();
  S.refresh();
}

// An action's error: "not found" reads the folder again (the set or folder went away meanwhile).
async function failedAction(r) {
  say(r.data?.error === "not_found" ? note("sets.not_found") : failed(r.data), "error");
  if (r.data?.error === "not_found" || r.data?.error === "sets_dir_missing") await after();
}

function draw() {
  const box = document.getElementById("sets-list");
  if (!box) return;
  drawPath();
  keepFocus(box, () => drawList(box));
  const bar = Boolean(document.getElementById("sets-bar"));
  barShown = bar;
  box.classList.toggle("bar-space", bar);
  document.body.classList.toggle("bar-up", bar);
  if (bar) watchArea();
}

// The page is drawn again for another area or the editor: the bar is gone, so the toast comes down again.
let areaWatch = null;
function watchArea() {
  const app = document.getElementById("app");
  if (areaWatch || !app) return;
  areaWatch = new MutationObserver(() => {
    if (!document.getElementById("sets-bar")) document.body.classList.remove("bar-up");
  });
  areaWatch.observe(app, {childList: true});
}

// What the list shows now: the search's answer, or the open folder.
function shown() {
  if (searching()) return Q.result && !Q.result.error ? Q.result : null;
  return F.listing;
}

// Only what is shown can stay ticked.
function keepTicks(L) {
  const here = new Set([...L.folders.map((f) => "folder:" + f.path), ...L.sets.map((s) => "set:" + s.stem)]);
  for (const item of [...F.ticked]) if (!here.has(item)) F.ticked.delete(item);
  if (!F.ticked.size) F.moving = null;
}

function drawList(box) {
  clear(box);
  if (F.missing) {
    const sd = S.state?.sets_dir || {path: ""};
    put(box, el("div", {class: "no-ai", id: "sets-missing"},
      el("p", {}, t("sets.missing")),
      el("p", {class: "mono path"}, sd.path),
      hosted ? null : setsDirPart(S.state, draw, false)));  // hosted mode: the app owns the VM's folders
    return;
  }
  const ai = usable(S.state);
  if (searching()) return drawResults(box, ai);
  const L = F.listing;
  if (!L) {
    put(box, skeleton(4));
    return;
  }
  keepTicks(L);
  put(box, newFolderForm(), tickBar(L));
  if (!L.folders.length && !L.sets.length) {
    put(box, el("div", {class: "list", id: "sets-empty"},
      emptyState(L.path ? "folder" : "sets", L.path ? t("sets.folder_empty_title") : t("sets.empty_title"),
        L.path ? t("sets.folder_empty") : t("sets.empty"),
        btn(t("sets.new_title"), {icon: "plus", class: "primary", onclick: () => openForm("new")}),
        btn(t("sets.import_title"), {icon: "upload", onclick: () => openForm("import")}))));
    return;
  }
  put(box, el("ul", {class: "item-list list"}, L.folders.map((f) => folderRow(f)), L.sets.map((s) => setRow(s, ai))));
}

// ---- search over every folder ----------------------------------------------------------------------------------

function searching() {
  return Boolean(Q.text.trim());
}

// The search field, always in the path row (so nothing moves when typing starts). Escape clears it.
function searchBox() {
  const input = el("input", {type: "search", id: "sets-search", value: Q.text, autocomplete: "off", spellcheck: "false",
                             placeholder: t("sets.search_placeholder"), "aria-label": t("sets.search_placeholder"),
                             "aria-controls": "sets-list"});
  const clearBtn = btn(t("sets.search_clear"), {icon: "x", iconOnly: true, class: "ghost small search-clear",
                                                 id: "sets-search-clear", hidden: !Q.text,
                                                 onclick: () => { stopSearch(); draw(); input.focus(); }});
  input.addEventListener("input", () => {
    Q.text = input.value;
    clearBtn.hidden = !Q.text;
    clearTimeout(Q.timer);
    Q.timer = setTimeout(runSearch, 200);
  });
  input.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !input.value) return;
    e.preventDefault();
    stopSearch();
    draw();
  });
  return el("div", {class: "search", role: "search"}, el("span", {class: "search-icon"}, icon("search", 16)), input,
            clearBtn);
}

function stopSearch() {
  clearTimeout(Q.timer);
  Q.seq++;
  Q.text = "";
  Q.result = null;
  const input = document.getElementById("sets-search");
  if (input) input.value = "";
  const clearBtn = document.getElementById("sets-search-clear");
  if (clearBtn) clearBtn.hidden = true;
}

async function runSearch() {
  clearTimeout(Q.timer);
  const q = Q.text.trim();
  const seq = ++Q.seq;
  if (!q) {
    Q.result = null;
    draw();
    return;
  }
  const r = await api("GET", `/api/sets/search?q=${encodeURIComponent(q)}`);
  if (seq !== Q.seq) return;
  Q.result = r.ok ? r.data : {error: r.data};
  if (r.ok) for (const s of r.data.sets) rememberTitle(s.stem, s.title);
  draw();
}

function foundText(R) {
  const n = (key, count) => t(count === 1 ? key + "_one" : key, {n: count});
  const sets = n("sets.n_sets", R.sets.length);
  const what = R.folders.length ? t("sets.found_and", {a: sets, b: n("sets.n_folders", R.folders.length)}) : sets;
  return t("sets.found", {what});
}

function drawResults(box, ai) {
  const R = Q.result;
  if (!R) {
    put(box, el("p", {class: "search-line", id: "sets-search-count", role: "status"}, t("sets.searching")));
    return;
  }
  if (R.error) {
    put(box, el("p", {class: "message error", role: "alert"}, errorText(R.error)));
    return;
  }
  keepTicks(R);
  if (!R.folders.length && !R.sets.length) {
    put(box, el("p", {class: "search-line", id: "sets-search-count", role: "status"}, t("sets.search_none", {q: R.query.trim()})),
      el("div", {class: "list", id: "sets-search-empty"},
        emptyState("search", t("sets.search_none", {q: R.query.trim()}), t("sets.search_none_hint"))));
    return;
  }
  put(box,
    el("p", {class: "search-line", id: "sets-search-count", role: "status"}, foundText(R)),
    tickBar(R),
    el("ul", {class: "item-list list", id: "sets-results"}, R.folders.map((f) => folderRow(f, true)),
       R.sets.map((s) => setRow(s, ai, true))),
    R.more ? el("p", {class: "hint search-more"}, t("sets.search_more", {n: R.sets.length})) : null);
}

// "Biology › Week 1", or "Top level"
function folderName(path) {
  return path ? path.split("/").join(" › ") : t("sets.all");
}

// The path line: where the open folder is ("Top level › Biology"), each part a way back up.
function drawPath() {
  const nav = document.getElementById("sets-path");
  if (!nav) return;
  const tools = document.getElementById("sets-tools");
  if (tools) tools.hidden = F.missing;
  const path = F.listing ? F.listing.path : (S.folder || "");
  const parts = path ? path.split("/") : [];
  const step = (label, to, last) => (last
    ? el("strong", {class: "crumb current", "data-path": to, "aria-current": "location"}, label)
    : el("button", {class: "crumb link", "data-path": to, onclick: () => go(to)}, label));
  const crumbs = [step(t("sets.all"), "", parts.length === 0)];
  parts.forEach((name, i) => {
    crumbs.push(el("span", {class: "crumb-sep", "aria-hidden": "true"}, icon("chevron-right", 14),
                       el("span", {class: "sr-only"}, " › ")));
    crumbs.push(step(name, parts.slice(0, i + 1).join("/"), i === parts.length - 1));
  });
  clear(nav);
  put(nav, crumbs);
}

function openNewFolder() {
  if (searching()) {  // the new folder goes into the open folder: show it
    stopSearch();
    F.edit = null;
  }
  if (F.edit?.kind !== "new") {
    F.edit = {kind: "new", key: "", value: ""};
    draw();
  }
  document.getElementById("folder-new-name")?.focus();
}

// A name being typed: an input with Save and Cancel; onSave(name) does the work.
function nameForm(id, label, onSave) {
  const input = el("input", {type: "text", id, "data-key": "new-name", maxlength: "200", value: F.edit.value,
                             "aria-label": label});
  input.addEventListener("input", () => { F.edit.value = input.value; });
  input.addEventListener("keydown", (e) => { if (e.key === "Escape") { F.edit = null; draw(); } });
  setTimeout(() => { if (document.activeElement === document.body) input.focus(); });
  return el("form", {class: "name-form", onsubmit: async (e) => {
    e.preventDefault();
    const name = input.value.trim();
    if (!name) return;
    await onSave(name);
  }},
    input,
    el("button", {class: "primary", type: "submit", "data-act": "name-save"}, t("btn.save")),
    el("button", {class: "ghost", type: "button", "data-act": "name-cancel", onclick: () => { F.edit = null; draw(); }},
       t("btn.cancel")));
}

function newFolderForm() {
  if (F.edit?.kind !== "new") return null;
  return el("div", {class: "new-folder inline-form", id: "folder-new-form"},
    el("label", {class: "field-label", for: "folder-new-name"}, t("sets.new_folder_name")),
    nameForm("folder-new-name", t("sets.new_folder_name"), async (name) => {
      const r = await post("/api/folders/create", {parent: F.listing.path, name});
      if (!r.ok) return failedAction(r);
      F.edit = null;
      say(note("sets.folder_made", {name}), "ok");
      await after();
    }));
}

// The bar shown while anything is ticked: how many, Move to…, Delete. It floats at the bottom of the window, so the
// rows never move when it comes or goes; the Move to… list and the delete question open above it.
function tickBar(L) {
  if (!F.ticked.size) return null;
  const slot = el("span", {class: "confirm-slot"});
  const items = [...F.ticked];
  const bar = el("div", {class: `tick-bar float-bar${barShown ? "" : " enter"}`, id: "sets-bar", role: "region",
                         "aria-label": t("sets.ticked", {n: items.length})},
    el("span", {id: "sets-bar-count", role: "status"}, t(items.length === 1 ? "sets.ticked_one" : "sets.ticked", {n: items.length})),
    el("span", {class: "float-bar-sep", "aria-hidden": "true"}),
    btn(t("sets.move_to"), {class: "small ghost", icon: "move", id: "sets-move", "aria-expanded": String(Boolean(F.moving)),
                            onclick: () => (F.moving ? closeMove() : openMove())}),
    btn(t("btn.delete"), {class: "small ghost danger", icon: "trash", id: "sets-delete",
                          onclick: () => { F.moving = null; draw(); confirmAbove(items, L); }}),
    btn(t("sets.untick"), {class: "small ghost", icon: "x", id: "sets-untick",
                           onclick: () => { F.ticked.clear(); F.moving = null; draw(); }}),
    slot,
    moveList(L));
  bar.addEventListener("keydown", (e) => { if (e.key === "Escape" && F.moving) { e.stopPropagation(); closeMove(); } });
  return bar;
}

// The delete question in the bar's slot (drawn after the bar is in the page).
function confirmAbove(items, L) {
  const slot = document.querySelector("#sets-bar .confirm-slot");
  if (!slot) return;
  say(null);  // the question opens above the bar, where the toast is: an earlier message is closed
  confirmInline(slot, deleteQuestion(items, L), () => removeItems(items));
}

function closeMove() {
  F.moving = null;
  draw();
  document.getElementById("sets-move")?.focus();
}

function deleteQuestion(items, L) {
  if (items.length === 1 && items[0].startsWith("folder:")) {
    const path = items[0].slice(7);
    const row = (L?.folders || []).find((f) => f.path === path);
    return folderDeleteQuestion(row || {name: path.split("/").pop(), sets: 0});
  }
  if (items.length === 1) {
    const stem = items[0].slice(4);
    return t("sets.delete_q", {title: setTitle(stem), bin: bin()});
  }
  return t("sets.delete_items_q", {n: items.length, bin: bin()});
}

function folderDeleteQuestion(f) {
  const n = f.sets_total ?? f.sets;  // every set inside, at any depth
  const key = n === 0 ? "sets.delete_folder_empty_q" : n === 1 ? "sets.delete_folder_q_one" : "sets.delete_folder_q";
  return t(key, {name: f.name, n, bin: bin()});
}

async function openMove() {
  const r = await api("GET", "/api/folders");
  if (!r.ok) return failedAction(r);
  F.moving = r.data.folders;
  say(null);  // the list opens above the bar, where the toast is: an earlier message is closed
  draw();
}

// Every folder, indented by level, without the open folder (when the list shows it), the ticked folders and what is
// inside them.
function moveList() {
  if (!F.moving || !F.ticked.size) return null;
  const here = searching() ? null : F.listing?.path;
  const ticked = [...F.ticked].filter((i) => i.startsWith("folder:")).map((i) => i.slice(7));
  const inside = (path, folder) => path === folder || path.startsWith(folder + "/");
  const choices = F.moving.filter((p) => p !== here && !ticked.some((f) => inside(p, f)));
  return el("div", {class: "move-list", id: "sets-move-list"},
    el("p", {class: "field-label"}, t("sets.move_where")),
    choices.length ? el("ul", {}, choices.map((p) => {
      const depth = p ? p.split("/").length : 0;
      const button = btn(p ? p.split("/").pop() : t("sets.all"), {class: "ghost", icon: p ? "folder" : "sets",
                         "data-dest": p, onclick: () => moveItems([...F.ticked], p)});
      button.style.paddingLeft = `calc(var(--sp-2) + ${depth} * var(--sp-5))`;
      return el("li", {}, button);
    })) : el("p", {class: "hint"}, t("sets.move_nowhere")),
    btn(t("btn.cancel"), {class: "small", id: "sets-move-cancel", onclick: closeMove}));
}

// The name a refused item is shown with, and the reason in the page's language when it is a known one.
function refusedLines(refused) {
  return refused.map(({item, reason}) => {
    const name = item.slice(item.indexOf(":") + 1).split("/").pop();
    const why = REASONS[reason] ? t(REASONS[reason]) : reason;
    return t("sets.refused_line", {name, why});
  });
}

async function moveItems(items, dest) {
  const r = await post("/api/items/move", {items, dest});
  F.moving = null;
  if (!r.ok) return failedAction(r);
  F.ticked.clear();
  const where = folderName(dest);
  outcome(r.data, note(r.data.done.length === 1 ? "sets.moved_one" : "sets.moved", {n: r.data.done.length, where}));
  await after();
}

async function removeItems(items) {
  const r = await post("/api/items/delete", {items});
  if (!r.ok) return failedAction(r);
  F.ticked.clear();
  F.moving = null;
  const key = (r.data.done.length === 1 ? "sets.trashed_one" : "sets.trashed") + (r.data.pictures ? "_pictures" : "");
  outcome(r.data, note(key, {n: r.data.done.length, bin: bin()}));
  await after();
}

function outcome(data, done) {
  if (!data.refused.length) return say(done, "ok");
  say(done, data.done.length ? "info" : "error", {extra: note("sets.not_done"), lines: refusedLines(data.refused)});
}

function tickBox(item, label, disabled) {
  const box = el("input", {type: "checkbox", "data-act": "tick", checked: F.ticked.has(item), disabled,
                           "aria-label": label});
  box.addEventListener("change", () => {
    if (box.checked) F.ticked.add(item);
    else F.ticked.delete(item);
    if (!F.ticked.size) F.moving = null;
    draw();
  });
  return box;
}

// A folder row; in search results (found) its meta line also says where the folder is.
function folderRow(f, found) {
  const slot = el("span", {class: "confirm-slot"});
  const editing = F.edit?.kind === "folder" && F.edit.key === f.path;
  const ticked = F.ticked.has("folder:" + f.path);
  return el("li", {class: `item list-row folder-row${ticked ? " selected" : ""}`, "data-folder": f.path},
    el("span", {class: "tick"}, tickBox("folder:" + f.path, f.name, f.locked)),
    el("span", {class: "row-icon folder-icon"}, icon("folder", 20)),
    el("div", {class: "item-main row-main"},
      editing ? nameForm("folder-rename-name", t("sets.rename"), async (name) => {
        const r = await post("/api/folders/rename", {path: f.path, name});
        if (!r.ok) return failedAction(r);
        F.edit = null;
        say(note("sets.renamed", {name}), "ok");
        await after();
      }) : el("button", {class: "folder-name row-title row-link", "data-act": "open", onclick: () => go(f.path)}, f.name),
      el("div", {class: "row-meta"}, found ? whereLabel(f.path.split("/").slice(0, -1).join("/")) : t("sets.folder_label"),
         " · ", t(f.sets === 1 ? "sets.n_sets_one" : "sets.n_sets", {n: f.sets}),
         f.locked ? badge(t("sets.in_class"), "ok", {class: "tag"}) : null)),
    el("div", {class: "actions row-actions"},
      editing ? null : btn(t("sets.open_folder"), {class: "ghost small", icon: "chevron-right", iconOnly: true,
                                                    tabindex: "-1", onclick: () => go(f.path)}),
      editing ? null : menu(t("btn.more"), [
        {label: t("sets.rename"), icon: "rename", act: "rename", disabled: f.locked, onclick: () => {
          F.edit = {kind: "folder", key: f.path, value: f.name};
          draw();
        }},
        "-",
        {label: t("btn.delete"), icon: "trash", act: "delete", danger: true, disabled: f.locked,
         onclick: () => confirmInline(slot, folderDeleteQuestion(f), () => removeItems(["folder:" + f.path]))},
      ], {small: true})),
    slot);
}

// A set row; in search results (found) its meta line starts with the folder it is in.
// Export: a download link on the console's own computer; in hosted mode the file goes through the app (and there
// is no Export when the app can't take files).
function exportItem(stem) {
  const path = `/api/export?stem=${encodeURIComponent(stem)}`;
  if (!hosted) return {label: t("btn.export"), icon: "download", act: "export", href: path};
  if (!canSave) return null;
  return {label: t("btn.export"), icon: "download", act: "export", onclick: async () => {
    const problem = await saveFrom("GET", path);
    if (problem) S.toast(errorText(problem), "error");
  }};
}

function setRow(s, ai, found) {
  const confirmSlot = el("span", {class: "confirm-slot"});
  const editing = F.edit?.kind === "set" && F.edit.key === s.stem;
  const lang = t("lang." + (LANGS.includes(s.language) ? s.language : "bilingual"));
  const actions = el("div", {class: "actions row-actions"},
    btn(t("sets.use_in_class"), {class: "ghost small use-in-class", icon: "play", "data-act": "class",
                                 "aria-label": t("sets.use_in_class"), title: t("sets.use_in_class"),
                                 onclick: () => startClassFor(s.stem)}),
    btn(t("btn.edit"), {class: "ghost small", icon: "edit", "data-act": "edit", onclick: () => openEditor(s.stem)}),
    menu(t("btn.more"), [
      ai && !s.locked ? {label: t("sets.change_ai"), icon: "ai", act: "change-ai", onclick: () => openChange(s.stem)} : null,
      exportItem(s.stem),
      {label: t("btn.duplicate"), icon: "duplicate", act: "duplicate", onclick: () => duplicate(s.stem)},
      editing ? null : {label: t("sets.rename_file"), icon: "rename", act: "rename-file", disabled: s.locked, onclick: () => {
        F.edit = {kind: "set", key: s.stem, value: s.name};
        draw();
      }},
      "-",
      {label: t("btn.delete"), icon: "trash", act: "delete", danger: true, disabled: s.locked,
       onclick: () => confirmInline(confirmSlot, t("sets.delete_q", {title: s.title, bin: bin()}), () => remove(s.stem))},
    ], {small: true}));
  const meta = [countText(s), lang, t(s.audience === "named" ? "audience.named_short" : "audience.anonymous"),
                s.modified ? formatDate(s.modified) : null].filter(Boolean).join(" · ");
  const ticked = F.ticked.has("set:" + s.stem);
  return el("li", {class: `item list-row set-row${ticked ? " selected" : ""}`, "data-stem": s.stem},
    // a set in use in class has no check box
    el("span", {class: "tick"}, s.locked ? null : tickBox("set:" + s.stem, s.title, false)),
    el("span", {class: "row-icon"}, icon("file", 20)),
    el("div", {class: "item-main row-main"},
      // the title opens the editor too (for the mouse; the Edit button is the keyboard's way)
      el("div", {class: "row-line"}, el("button", {class: "row-title row-link", tabindex: "-1", type: "button",
                                                  onclick: () => openEditor(s.stem)}, s.title),
        s.locked ? badge(t("sets.in_class"), "ok", {class: "tag"}) : null),
      editing ? nameForm("set-rename-name", t("sets.rename_file"), async (name) => {
        const r = await post("/api/sets/rename", {stem: s.stem, name});
        if (!r.ok) return failedAction(r);
        F.edit = null;
        say(note("sets.renamed", {name}), "ok");
        await after();
      }) : null,
      el("div", {class: "row-meta"}, found ? [whereLabel(s.folder), " · "] : null, meta,
         // the file name only when it says something the title does not
         !editing && looseKey(s.name) !== looseKey(s.title) ? [" · ", el("span", {class: "file-name", "data-key": "file-name",
                                                             title: t("sets.file_name")}, s.name)] : null),
      s.problem ? el("div", {class: "problem", "data-key": "problem"}, icon("alert", 14), s.problem) : null),
    actions,
    confirmSlot);
}

function whereLabel(path) {
  return el("span", {class: "row-where", "data-key": "where"}, icon("folder", 12), folderName(path));
}

// The New set or Import form under the page header (one at a time).
function openForm(which) {
  F.form = F.form === which ? null : which;
  drawForms();
  const focus = F.form === "new" ? "new-set-title" : null;
  if (focus) document.getElementById(focus)?.focus();
  else if (F.form === "import") document.querySelector("#sets-import-panel .file-picker button")?.focus();
  else document.getElementById(which === "new" ? "sets-new-open" : "sets-import-open")?.focus();
}

function drawForms() {
  const box = document.getElementById("sets-forms");
  if (!box) return;
  clear(box);
  for (const [id, which] of [["sets-new-open", "new"], ["sets-import-open", "import"]]) {
    document.getElementById(id)?.setAttribute("aria-expanded", String(F.form === which));
  }
  if (!F.form) return;
  const close = btn(t("btn.close"), {icon: "x", iconOnly: true, class: "ghost small", onclick: () => openForm(F.form)});
  const form = F.form === "new" ? newSetForm() : importForm();
  const node = panel({class: "sets-form", id: F.form === "new" ? "sets-new-panel" : "sets-import-panel"},
    el("div", {class: "panel-head"},
      el("h3", {}, F.form === "new" ? t("sets.new_title") : t("sets.import_title")), close),
    form);
  node.addEventListener("keydown", (e) => { if (e.key === "Escape") openForm(F.form); });
  put(box, node);
}

function newSetForm() {
  const title = el("input", {type: "text", id: "new-set-title", maxlength: "200", placeholder: t("sets.new_placeholder")});
  let lang = S.lang === "zh-TW" ? "zh-TW" : "en";
  const langMenu = select(LANGS.map((l) => [l, t("lang." + l)]), lang, (v) => { lang = v; }, {id: "new-set-language"});
  const slot = el("div");
  const create = el("button", {class: "primary", type: "submit", id: "new-set-create"}, t("sets.create"));
  const form = el("form", {class: "new-set-row", onsubmit: async (e) => {
    e.preventDefault();
    create.classList.add("busy");
    const r = await post("/api/sets/create", {title: title.value.trim(), language: lang, folder: S.folder || ""});
    create.classList.remove("busy");
    if (!r.ok) return message(slot, errorText(r.data), "error");
    F.form = null;
    await S.refresh();
    openEditor(r.data.stem);
  }},
    field(t("sets.new_name"), title), field(t("set.language"), langMenu), create);
  return el("div", {class: "stack"}, form, el("p", {class: "hint"}, t("sets.new_hint"),
    S.folder ? [" ", t("sets.goes_into", {folder: S.folder.split("/").join(" › ")})] : null), slot);
}

function importForm() {
  const input = el("input", {type: "file", id: "import-file", accept: ".yaml,.yml,.zip"});
  const slot = el("div");
  input.addEventListener("change", async () => {
    const file = input.files[0];
    if (!file) return;
    message(slot, t("sets.importing"), "info");
    const r = await post("/api/import", {filename: file.name, data: await fileToBase64(file), folder: S.folder || ""});
    input.value = "";
    clear(slot);
    if (!r.ok) return failedAction(r);
    F.form = null;
    drawForms();
    await after();
    say(note("sets.imported", {title: setTitle(r.data.stem)}), "ok",
        {extra: r.data.had_comments ? note("sets.comments_note") : null, check: r.data.check});
  });
  return el("div", {class: "stack"},
    el("div", {class: "field"}, el("span", {class: "field-label"}, t("sets.import_label")),
      filePicker(input, t("file.choose"), {class: "primary"}), el("span", {class: "hint"}, t("sets.import_hint"))),
    slot);
}

async function duplicate(stem) {
  const r = await post("/api/sets/duplicate", {stem});
  if (!r.ok) return failedAction(r);
  say(note("sets.duplicated"), "ok");
  await after();
}

// What the system calls its trash: Trash, Recycle Bin.
function bin() {
  return t("bin." + (S.state?.trash || "other"));
}

async function remove(stem) {
  const r = await post("/api/sets/delete", {stem});
  if (!r.ok) return failedAction(r);
  F.ticked.delete("set:" + stem);
  say(note(r.data.pictures ? "sets.deleted_pictures" : "sets.deleted", {bin: bin()}), "ok");
  await after();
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
    rememberTitle(stem, title);
    Object.assign(C, {stem: null, root: null, msg: null, prompt: "", files: [], revise: "", reviseFiles: []});
    S.rebuild();
    say(note("change.accepted", {title}), "ok", {open: stem});
  },
};

function updateChange(st) {
  if (C.stem === null || !C.root) return;
  const info = st.sets.find((s) => s.stem === C.stem) || null;
  const sig = JSON.stringify([st.proposal, usable(st), info, st.sets.map((s) => [s.stem, s.locked]),
                              S.lang, C.sending]);
  if (sig === C.sig) return;
  C.sig = sig;
  drawChange(C.root, st, info);
}

function drawChange(main, st, info) {
  const scroll = window.scrollY;
  clear(main);
  const title = setTitle(C.stem);
  put(main, el("div", {class: "subpage"},
    el("div", {class: "toolbar sticky editor-bar"},
      btn(t("editor.back"), {class: "ghost small", icon: "chevron-left", id: "change-back", onclick: closeChange}),
      el("span", {class: "editor-bar-sep", "aria-hidden": "true"}),
      el("h2", {}, t("change.title", {title}))),
    el("div", {id: "change-message"}),
    put(el("section", {class: "panel", id: "change-card"}), changeBody(st, info))));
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
      el("button", {class: "primary big", type: "submit", id: "change-send", disabled: C.sending},
         icon("ai"), C.sending ? t("ai.sending") : t("ai.send"))));
}
