// The Results area: every class in the results folder, newest first, with its folder, its report, and a button
// that makes the report (also for a class that did not stop). The list comes from GET /api/runs; while a
// report is being made it is read again every second, and only while this area is on screen.
import {S, t, el, clear, put, api, post, errorText, failed, message, confirmInline} from "./core.js";

const POLL_MS = 1000;
const R = {runs: [], busy: null, last: null, loaded: false, sig: "", errors: {}, timer: null, seq: 0,
           classState: null, note: null, info: null, trash: "other"};

export function build(main, st) {
  clearTimeout(R.timer);
  R.timer = null;
  R.sig = "";
  R.info = null;
  R.classState = st.class.state;
  put(main, el("section", {class: "card", id: "results"},
    el("h2", {}, t("results.title")),
    el("p", {class: "hint"}, t("results.intro")),
    el("div", {id: "results-message"}),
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
  return d.toLocaleString(S.lang === "zh-TW" ? "zh-TW" : "en-US",
                          {year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"});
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
  return t("results.bin_" + R.trash);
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

function statusLine(run) {
  const working = R.busy === run.name;
  const key = working ? "working" : run.status;
  const cls = working ? "busy" : run.status === "report_ready" ? "ok" : run.status === "did_not_stop" ? "warn" : "";
  return el("span", {class: `status-line ${cls}`.trim(), "data-status": key}, t("results.status_" + key));
}

function buttons(run) {
  const working = R.busy === run.name;
  const folder = el("button", {class: "small", "data-act": "folder",
    onclick: () => openPath("results", run.run_dir, run.name)}, t("settings.support_open"));
  if (working || run.status === "running") return [folder];
  const slot = el("span", {class: "confirm-slot"});
  const del = el("button", {class: "small", "data-act": "delete", disabled: Boolean(R.busy),
    onclick: () => confirmInline(slot, t("results.delete_q", {bin: bin()}), () => deleteRun(run))}, t("btn.delete"));
  if (run.status === "no_answers") return [folder, del, slot];
  const make = (key, primary) => el("button", {class: `small${primary ? " primary" : ""}`, "data-act": "make",
    disabled: Boolean(R.busy), onclick: () => makeReport(run)}, t(key));
  if (run.status === "report_ready") {
    return [el("button", {class: "small primary", "data-act": "report",
      onclick: () => openPath("report", run.report, run.name)}, t("class.open_report")),
      folder, make("results.make_again", false), del, slot];
  }
  return [folder, make("results.make", true), del, slot];
}

function row(run) {
  const working = R.busy === run.name;
  const last = R.last && R.last.name === run.name && !R.last.ok && !working ? R.last.error : null;
  const problem = R.errors[run.name] || (last ? t("results.failed") : null);
  const title = run.title || sameFileName(run.question_file) || run.name;
  return el("li", {class: "run-row", "data-run": run.name},
    el("div", {class: "run-head"},
      el("span", {class: "run-when"}, when(run)),
      el("span", {class: "run-title"}, title),
      run.answered ? el("span", {class: "run-count"}, t(run.answered === 1 ? "results.answered_one"
        : "results.answered", {n: run.answered})) : null,
      statusLine(run)),
    !working && run.status === "did_not_stop" ? el("p", {class: "hint"}, t("results.hint_did_not_stop")) : null,
    el("div", {class: "row"}, ...buttons(run)),
    problem ? el("p", {class: "message error", role: "alert"}, problem) : null,
    problem && last ? el("p", {class: "hint mono"}, last) : null);
}

function draw() {
  const box = document.getElementById("results-list");
  if (!box) return;
  const sig = JSON.stringify([R.runs, R.busy, R.last, R.errors, R.loaded, R.note, R.info, S.lang]);
  if (sig === R.sig) return;
  R.sig = sig;
  message(document.getElementById("results-message"), R.note || R.info, R.note ? "error" : "info");
  clear(box);
  if (!R.loaded) return;
  if (!R.runs.length) {
    put(box, el("p", {class: "hint", id: "results-empty"}, t("results.empty")));
    return;
  }
  put(box, el("ul", {class: "run-list"}, R.runs.map(row)));
}
