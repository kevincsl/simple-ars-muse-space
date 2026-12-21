// The Results area: every class in the results folder, newest first, with its folder, its report, and a button
// that makes the report (also for a class that did not stop). The list comes from GET /api/runs; while a
// report is being made it is read again every second, and only while this area is on screen.
import {S, t, el, clear, put, api, post, errorText, failed, message, confirmInline, formatDate,
        hosted, canSave, pace, saveFrom} from "./core.js";
import {btn, icon, menu, pageHeader, badge, emptyState, skeleton, keepFocus} from "./ui.js";

const POLL_MS = pace(1000);
const R = {runs: [], busy: null, last: null, loaded: false, sig: "", errors: {}, timer: null, seq: 0,
           classState: null, note: null, info: null, trash: "other", query: "", searchTimer: null};
const SEARCH_MS = 150;

export function build(main, st) {
  clearTimeout(R.timer);
  R.timer = null;
  R.sig = "";
  R.info = null;
  R.query = "";
  R.classState = st.class.state;
  put(main, el("div", {class: "results-area", id: "results"},
    pageHeader(t("results.title"), t("results.intro")),
    el("div", {id: "results-message"}),
    searchRow(),
    el("div", {id: "results-list"})));
  draw();
  load();
}

export function update(main, st) {
  if (st.class.state !== R.classState) {  // a class started or stopped: the list has a new row or a new status
    R.classState = st.class.state;
    load();
  }
  draw();
}

async function load() {
  const mine = ++R.seq;
  const r = await api("GET", "/api/runs");
  if (mine !== R.seq || !document.getElementById("results")) return;
  if (r.ok) {
    R.runs = r.data.runs || [];
    R.busy = r.data.busy || null;
    R.last = r.data.last || null;
    R.trash = r.data.trash || "other";
    R.loaded = true;
    R.note = null;
  } else {
    R.note = failed(r.data);
  }
  draw();
  clearTimeout(R.timer);
  R.timer = null;
  if (R.busy && !document.hidden) R.timer = setTimeout(load, POLL_MS);
}

document.addEventListener("visibilitychange", () => {
  if (!document.hidden && R.busy && document.getElementById("results")) load();
});

function when(run) {
  let d = run.started_at ? new Date(run.started_at) : null;
  if (!d || Number.isNaN(d.getTime())) {
    const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})$/.exec(run.name);
    d = m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : null;
  }
  if (!d || Number.isNaN(d.getTime())) return run.name;
  return formatDate(d.getTime() / 1000);
}

function sameFileName(path) {
  return String(path || "").split(/[\\/]/).pop().replace(/\.[^.]+$/, "");
}

async function openPath(what, path, name) {
  const r = await post("/api/open", {what, path});
  if (!r.ok) {
    R.errors[name] = errorText(r.data);
    R.sig = "";
    draw();
  }
}

// Hosted mode: the report or the results zip, handed to the user through the app.
async function download(run, what) {
  delete R.errors[run.name];
  const problem = await saveFrom("POST", "/api/runs/file", {name: run.name, what});
  if (problem) R.errors[run.name] = errorText(problem);
  R.sig = "";
  draw();
}

async function makeReport(run) {
  delete R.errors[run.name];
  R.info = null;
  const r = await post("/api/runs/report", {name: run.name});
  if (!r.ok) {
    R.errors[run.name] = errorText(r.data);
    R.sig = "";
    draw();
    if (r.data && r.data.error === "report_busy") load();
    return;
  }
  R.busy = run.name;
  R.sig = "";
  draw();
  load();
}

function bin() {
  return t("bin." + R.trash);
}

async function deleteRun(run) {
  delete R.errors[run.name];
  const r = await post("/api/runs/delete", {name: run.name});
  if (!r.ok) {
    R.errors[run.name] = errorText(r.data);
    R.sig = "";
    draw();
    return;
  }
  R.info = t("results.deleted", {bin: bin()});
  R.sig = "";
  load();
}

const STATUS_KIND = {report_ready: "ok", did_not_stop: "warn", running: "accent", working: "", no_report: "",
                     no_answers: ""};

function statusBadge(run) {
  const working = R.busy === run.name;
  const key = working ? "working" : run.status;
  return badge(t("results.status_" + key), STATUS_KIND[key] ?? "",
               {class: `status-line${working ? " busy" : ""}`, "data-status": key});
}

// The row's actions: Open folder (quiet, always there), the one main action (Open report, or Make report), and
// the ⋯ menu with Make report again and Delete. A running class, or one whose report is being made, has only
// Open folder.
function actions(run, slot) {
  const working = R.busy === run.name;
  // hosted mode: no folder on this computer to open; files are downloaded instead (when the app can take them)
  const out = hosted ? [] : [btn(t("settings.support_open"), {class: "ghost small", icon: "folder",
    "data-act": "folder", onclick: () => openPath("results", run.run_dir, run.name)})];
  if (working || run.status === "running") return out;
  const make = () => makeReport(run);
  const zip = hosted && canSave && run.status !== "no_answers" && run.status !== "did_not_stop"
    ? {label: t("class.download_zip"), icon: "download", act: "zip", onclick: () => download(run, "zip")} : null;
  if (run.status === "report_ready" && hosted) {
    if (canSave) out.push(btn(t("class.download_report"), {class: "small", icon: "download", "data-act": "report",
      onclick: () => download(run, "report")}));
  } else if (run.status === "report_ready") {
    out.push(btn(t("class.open_report"), {class: "small", icon: "report", "data-act": "report",
      onclick: () => openPath("report", run.report, run.name)}));
  } else if (run.status !== "no_answers") {
    out.push(btn(t("results.make"), {class: "small", icon: "report", "data-act": "make",
      disabled: Boolean(R.busy), onclick: make}));
  }
  out.push(menu(t("btn.more"), [
    zip, zip ? "-" : null,
    run.status === "report_ready" ? {label: t("results.make_again"), icon: "refresh", act: "make",
                                     disabled: Boolean(R.busy), onclick: make} : null,
    run.status === "report_ready" ? "-" : null,
    {label: t("btn.delete"), icon: "trash", act: "delete", danger: true, disabled: Boolean(R.busy),
     onclick: () => confirmInline(slot, t("results.delete_q", {bin: bin()}), () => deleteRun(run))},
  ], {small: true}));
  return out;
}

function row(run) {
  const working = R.busy === run.name;
  const last = R.last && R.last.name === run.name && !R.last.ok && !working ? R.last.error : null;
  const problem = R.errors[run.name] || (last ? t("results.failed") : null);
  const title = run.title || sameFileName(run.question_file) || run.name;
  const slot = el("span", {class: "confirm-slot"});
  const meta = [when(run), run.answered ? t(run.answered === 1 ? "results.answered_one" : "results.answered",
                                            {n: run.answered}) : null].filter(Boolean).join(" · ");
  return el("li", {class: "list-row run-row", "data-run": run.name},
    el("span", {class: "row-icon"}, icon("report", 20)),
    el("div", {class: "row-main"},
      el("div", {class: "row-line"}, el("span", {class: "row-title run-title"}, title), statusBadge(run)),
      el("div", {class: "row-meta run-when"}, meta),
      !working && run.status === "did_not_stop"
        ? el("div", {class: "row-note"}, t("results.hint_did_not_stop")) : null,
      problem ? el("div", {class: "row-note error", role: "alert"}, icon("alert", 14),
                   el("span", {}, problem)) : null,
      problem && last ? el("div", {class: "row-note mono"}, last) : null),
    el("div", {class: "actions row-actions"}, actions(run, slot)),
    slot);
}

// ---- search ----------------------------------------------------------------------------------------------------
// A search field above the list (always there, so nothing moves when typing starts) that keeps the classes whose
// title, date as shown or folder name has the text; Escape clears it.

function searchRow() {
  const clearBtn = btn(t("results.search_clear"), {icon: "x", iconOnly: true, class: "ghost small search-clear",
    id: "results-search-clear", hidden: true, onclick: () => setQuery("", true)});
  const input = el("input", {type: "search", id: "results-search", autocomplete: "off", spellcheck: "false",
    placeholder: t("results.search"), "aria-label": t("results.search"), "aria-controls": "results-list",
    oninput: (e) => {
      clearBtn.hidden = !e.target.value;
      clearTimeout(R.searchTimer);
      R.searchTimer = setTimeout(() => setQuery(e.target.value, false), SEARCH_MS);
    },
    onkeydown: (e) => {
      if (e.key === "Escape" && e.target.value) {
        e.preventDefault();
        e.stopPropagation();
        setQuery("", false);
      }
    }});
  return el("div", {class: "results-tools"},
    el("p", {class: "results-count", id: "results-count", "aria-live": "polite"}),
    el("div", {class: "search-field"}, icon("search", 16), input, clearBtn));
}

function setQuery(text, focus) {
  clearTimeout(R.searchTimer);
  const input = document.getElementById("results-search");
  if (input && input.value !== text) input.value = text;
  const clearBtn = document.getElementById("results-search-clear");
  if (clearBtn) clearBtn.hidden = !text;
  if (focus) input?.focus();
  R.query = text;
  draw();
}

function matches(run, q) {
  const title = run.title || sameFileName(run.question_file) || run.name;
  return [title, run.title, sameFileName(run.question_file), when(run), run.name]
    .some((v) => v && String(v).toLowerCase().includes(q));
}

function draw() {
  const box = document.getElementById("results-list");
  if (!box) return;
  const sig = JSON.stringify([R.runs, R.busy, R.last, R.errors, R.loaded, R.note, R.info, R.query, S.lang]);
  if (sig === R.sig) return;
  R.sig = sig;
  message(document.getElementById("results-message"), R.note || R.info, R.note ? "error" : "info");
  keepFocus(box, () => drawList(box));
}

function drawList(box) {
  clear(box);
  const input = document.getElementById("results-search");
  const count = document.getElementById("results-count");
  if (input) input.disabled = R.loaded && !R.runs.length && !R.query;
  const q = R.query.trim().toLowerCase();
  const runs = q ? R.runs.filter((run) => matches(run, q)) : R.runs;
  if (count) count.textContent = q && R.loaded ? t("results.count", {n: runs.length, m: R.runs.length}) : "";
  if (!R.loaded) {
    if (!R.note) put(box, skeleton(3));
    return;
  }
  if (!R.runs.length) {
    const empty = emptyState("results", t("results.empty_title"), t("results.empty_text"),
      btn(t("class.start_title"), {icon: "play", onclick: () => S.show("class")}));
    empty.id = "results-empty";
    put(box, el("div", {class: "list"}, empty));
    return;
  }
  if (!runs.length) {
    const none = emptyState("search", t("results.none", {q: R.query.trim()}), t("results.none_hint"),
      btn(t("results.search_clear"), {icon: "x", onclick: () => setQuery("", true)}));
    none.id = "results-none";
    put(box, el("div", {class: "list"}, none));
    return;
  }
  put(box, el("ul", {class: "list run-list"}, runs.map(row)));
}
