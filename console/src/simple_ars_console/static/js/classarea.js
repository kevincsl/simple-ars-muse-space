// The Class area: start a class with a set, follow its start, open the presenter page, copy the links, stop it,
// and open the results. Also: a class from before (reconnect, or make its report) and downloading cloudflared.
import {S, t, el, clear, put, post, message, failed, aiName, setTitle, confirmInline,
        formatTime, formatDate, looseKey, hosted, canSave, openUrl, saveFrom} from "./core.js";
import {openEditor} from "./sets.js";
import {btn, icon, pageHeader, panel, panelHead, liveDot, notice, emptyState, keepFocus} from "./ui.js";

const ATTEMPTS = 3;
const C = {sig: "", msg: null, ticker: null};

export function build(main, st) {
  C.sig = "";
  put(main, el("div", {class: "class-area"},
    pageHeader(t("class.title"), t("page.class")),
    el("div", {id: "class-message"}),
    panel({id: "class-recovery", hidden: true}),
    panel({id: "class-cloudflared", hidden: true}),
    el("div", {id: "class-main"})));
  update(main, st);
}

export function update(main, st) {
  const sig = JSON.stringify([st.class, st.recovery, st.report, st.cloudflared, st.settings.tunnel, st.tunnel_status,
                              st.pinggy_token_set,
                              st.settings.public_url, st.settings.tunnel_config, st.tunnel_check, st.sets.map((s) => [s.stem, s.title]), st.ai.state,
                              st.ai.picked, st.welcome, S.lang]);
  if (sig !== C.sig) {
    C.sig = sig;
    drawRecovery(main.querySelector("#class-recovery"), st);
    drawCloudflared(main.querySelector("#class-cloudflared"), st);
    const box = main.querySelector("#class-main");
    keepFocus(box, () => drawMain(box, st));
  }
  showMessage();
  tick();
  if (!C.ticker && document.getElementById("class-elapsed")) C.ticker = setInterval(tick, 1000);
}

function say(text, kind) {
  C.msg = text ? {text, kind} : null;
  showMessage();
}

function showMessage() {
  const slot = document.getElementById("class-message");
  if (slot) message(slot, C.msg?.text, C.msg?.kind);
}

async function act(path, body) {
  const r = await post(path, body);
  if (!r.ok) say(failed(r.data), "error");
  else say(null, "");
  await S.refresh();
  return r;
}

// A button that shows a spinner while its action runs (the class view is drawn again when the state changes).
function busyClick(fn) {
  return async (e) => {
    const b = e.currentTarget;
    b.classList.add("busy");
    b.disabled = true;
    try { await fn(); } finally { b.classList.remove("busy"); b.disabled = false; }
  };
}

// The time since start, every second while it is on screen; the timer ends when it is not.
function tick() {
  const node = document.getElementById("class-elapsed");
  const st = S.state;
  if (!node || document.hidden) {
    clearInterval(C.ticker);
    C.ticker = null;
    return;
  }
  if (!st || !st.class.started_at) return;
  const started = new Date(st.class.started_at).getTime();
  if (Number.isNaN(started)) return;
  const seconds = (Date.now() - started) / 1000;
  node.textContent = formatTime(seconds);
  const slow = document.getElementById("class-slow");
  if (slow) slow.hidden = seconds < SLOW_START_S;
}

// A start that takes this long is often waiting for someone to allow network access: a firewall or security app on
// a computer, or an app's permission request that is easy to miss on a phone. The hint pulses until the start ends.
const SLOW_START_S = 15;
function slowHint(c) {
  const box = notice("warn", el("p", {}, t(hosted ? "class.slow_start_hosted" : "class.slow_start")));
  box.id = "class-slow";
  box.classList.add("pulse");
  box.setAttribute("role", "status");
  const started = c.started_at ? new Date(c.started_at).getTime() : NaN;  // the panel is redrawn often: no flicker
  box.hidden = Number.isNaN(started) || (Date.now() - started) / 1000 < SLOW_START_S;
  return box;
}

// ---- a class from before ---------------------------------------------------------------------------------------

function drawRecovery(box, st) {
  clear(box);
  const rec = st.recovery;
  const report = st.report;
  box.hidden = !rec && report.state === "idle";
  if (box.hidden) return;
  put(box, panelHead(t("class.recover_title")));
  const body = el("div", {class: "class-stack"});
  put(box, body);
  if (report.state === "working") {
    put(body, el("p", {class: "status-line busy"}, t("class.report_working")));
    return;
  }
  if (report.state === "error") {
    put(body, notice("error", el("p", {}, t("class.report_failed")),
                     report.error ? el("p", {class: "mono detail"}, report.error) : null));
  }
  if (rec && rec.kind === "live") {
    put(body, el("p", {}, t("class.recover_live", {title: setTitle(rec.set), time: rec.started_at || ""})),
      el("div", {class: "actions"},
        btn(t("class.reconnect"), {class: "primary", icon: "refresh", id: "class-reconnect",
                                   onclick: busyClick(() => act("/api/class/reconnect"))})),
      el("p", {class: "hint"}, t("class.recover_live_hint")));
  } else if (rec && rec.kind === "report_pending") {
    put(body, el("p", {}, t("class.recover_report", {title: setTitle(rec.set)})),
      el("div", {class: "actions"},
        btn(t("class.make_report"), {class: "primary", icon: "report", id: "class-make-report",
                                     onclick: busyClick(() => act("/api/report/make"))}),
        btn(t("class.skip_report"), {id: "class-skip-report", onclick: () => act("/api/report/discard")})));
  } else if (rec && rec.kind === "lost") {
    const lost = notice("error", el("p", {}, t("class.recover_lost", {folder: rec.run_dir})));
    lost.id = "class-lost";
    put(body, lost,
      el("div", {class: "actions"},
        btn(t("class.lost_results"), {class: "primary", icon: "results", id: "class-lost-results", onclick: async () => {
          await act("/api/report/discard");  // the message shows only once
          S.show("results");
        }}),
        hosted ? null : btn(t("class.open_folder"), {icon: "folder", id: "class-lost-open",
                                                     onclick: () => openPath("results", rec.run_dir)})));
  } else if (report.state === "done") {
    box.hidden = true;
  }
}

// ---- cloudflared -----------------------------------------------------------------------------------------------

function megabytes(n) {
  return (n / (1024 * 1024)).toFixed(1);
}

function drawCloudflared(box, st) {
  clear(box);
  const cf = st.cloudflared;
  box.hidden = !["quick", "named"].includes(st.settings.tunnel) || (cf.found && cf.state !== "downloading");
  if (box.hidden) return;
  put(box, panelHead(t("cf.title"), t("cf.needed")));
  const body = el("div", {class: "class-stack"});
  put(box, body);
  if (cf.state === "downloading") {
    const pct = cf.total ? Math.min(100, Math.round((cf.done / cf.total) * 100)) : null;
    put(body, el("p", {class: "status-line busy", id: "cf-progress"}, cf.total
      ? t("cf.progress", {done: megabytes(cf.done), total: megabytes(cf.total)})
      : t("cf.progress_unknown", {done: megabytes(cf.done)})),
      pct !== null ? el("div", {class: "meter", "aria-hidden": "true"}, meterBar(pct)) : null);
    return;
  }
  if (cf.state === "error") {
    put(body, notice("error", el("p", {}, t("cf.failed")), cf.error ? el("p", {class: "mono detail"}, cf.error) : null));
  }
  put(body,
    el("div", {class: "actions"},
      btn(t("cf.download"), {class: "primary", icon: "download", id: "cf-download",
                             onclick: busyClick(() => act("/api/cloudflared/download"))})),
    el("div", {class: "cf-manual"},
      el("p", {class: "hint"}, t("cf.manual")),
      el("pre", {class: "mono"}, "winget install --id Cloudflare.cloudflared\nbrew install cloudflared")));
}

// ---- the class -------------------------------------------------------------------------------------------------

function tunnelText(st) {
  if (st.settings.tunnel === "none") return t("class.via_none");
  if (st.settings.tunnel === "named") return t("class.via_named", {url: st.tunnel_check?.url || "-"});
  if (st.settings.tunnel === "public_url") return t("class.via_public", {url: st.settings.public_url || "-"});
  if (st.settings.tunnel === "pinggy") return t("class.via_pinggy");
  if (st.settings.tunnel === "pinggy-pro") return t("class.via_pinggy_pro");
  return t("class.via_quick");
}

function tunnelIcon(st) {
  return {none: "wifi", public_url: "link", "pinggy-pro": "key"}[st.settings.tunnel] || "cloud";
}

// The tunnel's last status (the engine's code, a failed link check, or a start the console refused), in words.
function tunnelNotice(st, kind) {
  const ts = st.tunnel_status;
  return ts ? notice(kind, el("p", {id: "class-tunnel-status", "data-code": ts.code}, ts.message)) : null;
}

function drawMain(box, st) {
  const reopen = P.open;  // the set picker was open: it opens again where it was
  P.open = false;
  P.wrap = null;
  clear(box);
  const c = st.class;
  if (c.state === "starting" || c.state === "checking") {
    put(box, startingPart(c));
    return;
  }
  if (c.state === "running") {
    put(box, tunnelNotice(st, "warn"), runningPart(c));
    return;
  }
  if (c.state === "stopping") {
    put(box, panel({class: "class-status"},
      el("div", {class: "class-status-main"},
        el("p", {class: "status-line busy", id: "class-stopping"}, t("class.stopping")),
        el("p", {class: "class-status-title"}, setTitle(c.set)))));
    return;
  }
  if (c.state === "error") {
    put(box, notice("error",
      el("p", {class: "strong"}, t("class.failed")),
      c.error ? el("p", {class: "mono detail"}, c.error) : null,
      st.tunnel_status ? el("p", {id: "class-tunnel-status", "data-code": st.tunnel_status.code}, st.tunnel_status.message)
        : c.gate && c.gate !== "ok" ? el("p", {}, gateText(c.gate)) : null));
  } else if (st.tunnel_status && c.state !== "finished") {
    put(box, tunnelNotice(st, "error"));  // a start the console refused before any engine ran
  }
  if (c.state === "finished") put(box, resultsPart(c));
  put(box, startPart(st));
  if (reopen && P.wrap) openPicker(true);
}

function gateText(gate) {
  if (gate === "no_post") return t("class.gate_no_post");
  if (gate === "none") return t("class.gate_none");
  return t("class.gate_other", {code: gate});
}

// One quiet line under the set menu: an icon and the text. No Change link: these are changed in Settings, and a
// link here only sent people there (Samson, 2026-12-21).
function quietLine(iconName, text) {
  return el("div", {class: "class-line"},
    el("span", {class: "class-line-icon"}, icon(iconName, 16)),
    el("span", {class: "class-line-text"}, text));
}

function startPart(st) {
  const sets = [...st.sets].sort((x, y) => (x.folder || "").localeCompare(y.folder || "")
                                        || titleOf(x).localeCompare(titleOf(y)) || x.stem.localeCompare(y.stem));
  if (!sets.length) {
    // while the welcome card above offers the samples, it is the one action on the page
    if (st.welcome && (st.welcome.ask_language || st.welcome.ask_samples)) return null;
    return el("div", {class: "list class-empty"},
      emptyState("sets", t("class.no_sets_title"), t("class.no_sets"),
        btn(t("class.go_sets"), {class: "primary", icon: "sets", id: "class-go-sets", onclick: () => S.show("sets")})));
  }
  if (!sets.some((s) => s.stem === S.classSet)) S.classSet = sets[0].stem;
  const menu = setPicker(sets);
  const checking = st.ai.state === "checking";
  const blocked = ["quick", "named"].includes(st.settings.tunnel) && !st.cloudflared.found;
  const noToken = st.settings.tunnel === "pinggy-pro" && !st.pinggy_token_set;
  return panel({id: "class-start-form", class: "class-start"},
    panelHead(t("class.start_title")),
    el("div", {class: "class-stack"},
      el("div", {class: "field"}, el("span", {class: "field-label", id: "class-set-label"}, t("class.set")), menu),
      el("div", {class: "class-lines"},
        quietLine(tunnelIcon(st), tunnelText(st)),
        quietLine("ai", checking ? t("class.ai_checking") : t("class.ai_line", {name: aiName(st.ai.picked || "none")})))),
    el("div", {class: "class-foot"},
      blocked ? el("p", {class: "class-blocked"}, icon("alert", 16), t("class.needs_cloudflared")) : null,
      noToken ? el("p", {class: "class-blocked", id: "class-needs-token"}, icon("alert", 16), t("class.needs_pinggy_token")) : null,
      S.contractOk ? null : el("p", {class: "class-blocked", id: "class-needs-page"}, icon("alert", 16), t("class.needs_page")),
      btn(t("class.start"), {class: "primary big", icon: "play", id: "class-start",
        disabled: checking || blocked || noToken || !S.contractOk,
        onclick: busyClick(() => act("/api/class/start", {stem: S.classSet}))})));
}

// The steps of starting a class, each done, now or still to come. A Quick Tunnel or Pinggy tunnel has two steps of its
// own, known from the engine's progress lines (core 1.10.0 and later; Pinggy since its first core); with an older core
// they are passed over together.
const OWN_STEPS = {quick: "class.step_address", pinggy: "class.step_address_pinggy", "pinggy-pro": "class.step_address_pinggy"};
function startSteps(c) {
  const checking = c.state === "checking";
  const p = c.progress;
  const start = {label: c.attempt > 1 ? t("class.step_start_try", {n: c.attempt, total: ATTEMPTS}) : t("class.step_start")};
  const check = {label: t("class.step_check"), state: checking ? "now" : "todo"};
  if (!OWN_STEPS[c.tunnel]) {
    start.state = checking ? "done" : "now";
    return [start, check];
  }
  const at = checking ? 3 : !p ? 0 : p.stage === "tunnel_starting" ? 1 : 2;  // the step now going on (0-based)
  const tries = p && p.attempt > 1 ? {n: p.attempt, total: p.attempts} : null;
  const steps = [start,
    {label: t(OWN_STEPS[c.tunnel])},
    {label: tries ? t("class.step_test_try", tries) : t("class.step_test")},
    check];
  steps.forEach((s, i) => { s.state = i < at ? "done" : i === at ? "now" : "todo"; });
  return steps;
}

function startingPart(c) {
  const steps = startSteps(c);
  return panel({class: "class-start class-starting"},
    panelHead(t("class.start_title")),
    el("div", {class: "class-stack"},
      el("p", {class: "start-head"}, t("class.starting_head"), el("span", {class: "elapsed", id: "class-elapsed"}, "")),
      el("ol", {class: "start-steps", "aria-label": t("class.starting_head")}, steps.map((s) =>
        el("li", {class: `start-step ${s.state}`, "aria-current": s.state === "now" ? "step" : null,
                  id: s.state === "now" ? "class-progress" : null},
          el("span", {class: "start-step-mark", "aria-hidden": "true"},
            s.state === "done" ? icon("check", 14) : null),
          el("span", {class: "start-step-label"}, s.label),
          s.state === "done" ? el("span", {class: "sr-only"}, t("class.step_done")) : null))),
      el("p", {class: "hint"}, t("class.set_line", {title: setTitle(c.set)})),
      slowHint(c),
      // a Quick Tunnel needs about a minute: say so, and where the faster way is
      c.tunnel === "quick" ? notice("info", el("p", {id: "class-quick-wait"}, t("class.quick_wait")),
        el("p", {}, btn(t("class.quick_faster"), {class: "link", onclick: () => S.show("settings")}))) : null),
    el("div", {class: "class-foot"}, stopButton(false)));
}

function stopButton(ask) {
  const slot = el("span", {class: "confirm-slot"});
  const stop = () => act("/api/class/stop");
  return el("div", {class: "stop-wrap"}, slot,
    btn(t("class.stop"), {class: "danger", icon: "stop", id: "class-stop", onclick: () => (ask
      ? confirmInline(slot, t("class.stop_q"), stop) : stop())}));
}

function copyButton(url) {
  const note = el("span", {class: "copy-note", role: "status"});
  const button = btn(t("class.copy"), {icon: "copy", iconOnly: true, class: "ghost", onclick: async () => {
    let ok = true;
    try {
      await navigator.clipboard.writeText(url);
    } catch (e) {
      ok = false;
    }
    note.textContent = ok ? t("class.copied") : t("class.copy_failed");
    button.replaceChildren(icon(ok ? "check" : "copy", 16));
    button.classList.toggle("copied", ok);
    clearTimeout(button.timer);
    button.timer = setTimeout(() => {
      note.textContent = "";
      button.replaceChildren(icon("copy", 16));
      button.classList.remove("copied");
    }, 2000);
  }});
  return [note, button];
}

function linkRow(label, url, id) {
  return el("div", {class: "link-row", id},
    el("span", {class: "link-label"}, label),
    el("input", {type: "text", readonly: true, class: "mono", value: url, "aria-label": label,
                 onfocus: (e) => e.target.select()}),
    copyButton(url));
}

function runningPart(c) {
  const open = (url) => () => openUrl(url);
  // hosted mode: the app's page is not on the console's computer, so its localhost address means nothing there
  const presenter = hosted ? c.presenter_remote_url : c.presenter_url;
  const qr = hosted ? publicQr(c.presenter_remote_url) : c.presenter_remote_qr_url;
  const go = presenter || qr;
  return el("div", {class: "class-running", id: "class-running"},
    // the running class is one panel: the status strip is its head, the two ways to present sit under it
    panel({class: "class-live"},
      el("div", {class: "class-status"},
        el("div", {class: "class-status-main"},
          el("p", {class: "live-line"}, liveDot(), t("nav.running")),
          el("p", {class: "class-status-title"}, setTitle(c.set)),
          btn(t("class.look_set"), {class: "ghost small", icon: "file", id: "class-look-set", onclick: () => openEditor(c.set)}),
          el("dl", {class: "class-facts"},
            el("div", {}, el("dt", {}, t("class.elapsed")), el("dd", {id: "class-elapsed"}, "")),
            el("div", {}, el("dt", {}, t("class.ai_in_use")), el("dd", {}, aiName(c.ai || "none"))))),
        stopButton(true)),
      c.error ? notice("error", el("p", {}, c.error)) : null,
      go ? el("div", {class: "class-go"},
        el("div", {class: "actions"},
          presenter ? btn(t("class.open_presenter"), {class: "primary big", icon: "external",
            id: "class-open-presenter", onclick: open(presenter)}) : null,
          qr ? btn(t("class.phone_qr"), {class: "big", icon: "phone", id: "class-phone-qr", onclick: open(qr)}) : null),
        qr ? el("p", {class: "hint"}, t(hosted ? "class.phone_qr_hint_hosted" : "class.phone_qr_hint")) : null) : null),
    panel({class: "class-links"},
      panelHead(t("class.links_title"), t("class.join_hint")),
      el("div", {class: "link-rows"},
        // hosted mode: the console's localhost address means nothing in the app, only the public one is listed
        c.presenter_url && !hosted ? linkRow(t("class.presenter_link"), c.presenter_url, "link-presenter") : null,
        c.presenter_remote_url && (hosted || c.presenter_remote_url !== c.presenter_url)
          ? linkRow(t("class.presenter_remote_link"), c.presenter_remote_url, "link-presenter-remote") : null,
        c.audience_url ? linkRow(t("class.audience_link"), c.audience_url, "link-audience")
          : el("p", {class: "status-line busy links-wait"}, t("class.links_wait")))));
}

async function openPath(what, path) {
  const r = await post("/api/open", {what, path});
  if (!r.ok) say(failed(r.data), "error");
}

// Hosted mode: the class's report or results zip, handed to the user through the app.
async function download(runDir, what) {
  const name = String(runDir || "").split(/[\\/]/).pop();
  const problem = await saveFrom("POST", "/api/runs/file", {name, what});
  if (problem) say(failed(problem), "error");
}

// The presenter QR page at the public address (the state's presenter_remote_qr_url is the console computer's
// localhost page; the engine serves the same page publicly): /present?key=… becomes /present/qr?key=….
function publicQr(remote) {
  if (!remote) return null;
  try {
    const url = new URL(remote);
    url.pathname = url.pathname.replace(/\/present\/?$/, "/present/qr");
    return url.pathname.endsWith("/present/qr") ? url.href : null;
  } catch {
    return null;
  }
}

function meterBar(pct) {
  const bar = el("span");
  bar.style.width = `${pct}%`;  // a style property, not a style attribute (allowed by a strict content policy)
  return bar;
}

function resultsPart(c) {
  const res = c.results || {};
  const started = c.started_at ? Date.parse(c.started_at) : NaN;
  return panel({class: "class-results", id: "class-results"},
    el("div", {class: "class-results-head"},
      el("span", {class: "class-results-icon"}, icon(res.report ? "check-circle" : "report", 20)),
      el("div", {class: "grow"},
        el("h3", {}, t("class.results_title", {title: setTitle(c.set)})),
        Number.isNaN(started) ? null : el("p", {class: "hint"}, formatDate(started / 1000)),
        res.run_dir ? null : el("p", {class: "hint"}, t("class.no_results")))),
    res.report_error ? notice("error", el("p", {}, t("class.report_failed")),
                              el("p", {class: "mono detail"}, res.report_error)) : null,
    hosted && res.run_dir ? (canSave && (res.report || res.zip) ? el("div", {class: "actions"},
      res.report ? btn(t("class.download_report"), {class: "primary", icon: "download", id: "open-report",
                                                    onclick: () => download(res.run_dir, "report")}) : null,
      res.zip ? btn(t("class.download_zip"), {icon: "download", id: "open-zip",
                                              onclick: () => download(res.run_dir, "zip")}) : null) : null)
    : res.run_dir || res.report || res.zip ? el("div", {class: "actions"},
      res.report ? btn(t("class.open_report"), {class: "primary", icon: "report", id: "open-report",
                                                onclick: () => openPath("report", res.report)}) : null,
      res.run_dir ? btn(t("class.open_folder"), {icon: "folder", id: "open-results", title: res.run_dir,
                                                 onclick: () => openPath("results", res.run_dir)}) : null,
      res.zip ? btn(t("class.open_zip"), {icon: "download", id: "open-zip",
                                          onclick: () => openPath("report", res.zip)}) : null) : null);
}

// ---- the set picker --------------------------------------------------------------------------------------------
// The question set of the class, for any number of sets in any number of folders: a button that shows the chosen
// set, and under it a popover with a search field, the folder you are in (its subfolders, then its sets), or,
// while the field has text, every set whose title, file name or folder has that text. At most PAGE rows are
// drawn at a time.

const PAGE = 200;
const P = {open: false, folder: "", query: "", active: 0, limit: PAGE, rows: [], sets: [], index: null, wrap: null};

function titleOf(s) {
  return s.title || s.name;
}

function folderText(path) {
  return path ? path.split("/").join(" / ") : "";
}

function folderName(path) {
  return path.split("/").pop();
}

function parentOf(path) {
  return path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
}

// every folder (with its subfolders, its own sets, and how many sets it holds in all) and the search text of
// each set; made once per list of sets, when the picker first needs it
function index() {
  if (P.index) return P.index;
  const folders = new Map();
  const node = (path) => {
    if (!folders.has(path)) folders.set(path, {subs: new Set(), sets: [], count: 0});
    return folders.get(path);
  };
  node("");
  const items = [];
  for (const s of P.sets) {
    const folder = s.folder || "";
    node(folder).sets.push(s);
    const parts = folder ? folder.split("/") : [];
    for (let i = 0; i <= parts.length; i++) {
      const path = parts.slice(0, i).join("/");
      node(path).count += 1;
      if (i < parts.length) node(path).subs.add(parts.slice(0, i + 1).join("/"));
    }
    const title = titleOf(s).toLowerCase();
    items.push({s, title, hay: [title, s.name.toLowerCase(), folder.toLowerCase()].join("\n")});
  }
  P.index = {folders, items};
  return P.index;
}

function findRows() {
  const ix = index();
  const q = P.query.trim().toLowerCase();
  if (q) {
    const hits = ix.items.filter((i) => i.hay.includes(q));
    const rank = (i) => (i.title.startsWith(q) ? 0 : i.title.includes(q) ? 1 : 2);
    hits.sort((a, b) => rank(a) - rank(b) || a.title.localeCompare(b.title) || a.s.stem.localeCompare(b.s.stem));
    return hits.map((i) => ({kind: "set", s: i.s}));
  }
  if (!ix.folders.has(P.folder)) P.folder = "";
  const here = ix.folders.get(P.folder);
  const subs = [...here.subs].sort((a, b) => folderName(a).localeCompare(folderName(b)))
    .map((path) => ({kind: "folder", path, count: ix.folders.get(path).count}));
  const sets = [...here.sets].sort((a, b) => titleOf(a).localeCompare(titleOf(b)) || a.stem.localeCompare(b.stem))
    .map((s) => ({kind: "set", s}));
  return [...subs, ...sets];
}

function setPicker(sets) {
  P.sets = sets;
  P.index = null;
  const chosen = sets.find((s) => s.stem === S.classSet);
  const trigger = el("button", {type: "button", id: "class-set", class: "set-picker-trigger",
    "aria-haspopup": "listbox", "aria-expanded": "false", "aria-labelledby": "class-set-label class-set",
    onclick: () => (P.open ? closePicker(true) : openPicker(false)),
    onkeydown: (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); openPicker(false); }
      else if (e.key.length === 1 && e.key !== " " && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();  // typing on the button starts a search
        P.query = e.key;
        openPicker(true);
      }
    }});
  showChosen(trigger, chosen);
  const input = el("input", {type: "text", id: "class-set-search", class: "set-picker-search", role: "combobox",
    autocomplete: "off", spellcheck: "false", "aria-expanded": "true", "aria-controls": "class-set-list",
    "aria-autocomplete": "list", "aria-label": t("class.picker_search"), placeholder: t("class.picker_search"),
    oninput: (e) => { P.query = e.target.value; P.active = 0; P.limit = PAGE; drawPicker(); },
    onkeydown: pickerKey});
  const pop = el("div", {class: "set-picker-pop", hidden: true},
    el("div", {class: "search-field"}, icon("search", 16), input),
    el("div", {class: "set-picker-head"}),
    el("ul", {class: "set-picker-list", id: "class-set-list", role: "listbox", "aria-label": t("class.set")}),
    el("div", {class: "set-picker-more"}));
  P.wrap = el("div", {class: "set-picker"}, trigger, pop);
  return P.wrap;
}

function showChosen(trigger, s) {
  trigger.setAttribute("data-value", s ? s.stem : "");
  clear(trigger);
  put(trigger,
    el("span", {class: `set-picker-title${s ? "" : " empty"}`}, s ? titleOf(s) : t("class.picker_choose")),
    s && s.folder ? el("span", {class: "set-picker-path"}, folderText(s.folder)) : null,
    icon("chevron-down", 16));
}

function parts() {
  const w = P.wrap;
  return {trigger: w.querySelector("#class-set"), pop: w.querySelector(".set-picker-pop"),
          input: w.querySelector("#class-set-search"), head: w.querySelector(".set-picker-head"),
          list: w.querySelector(".set-picker-list"), more: w.querySelector(".set-picker-more")};
}

// keep: open with the folder and search text the picker had (typing on the button, or drawn again)
function openPicker(keep) {
  if (!P.wrap) return;
  const {trigger, pop, input} = parts();
  if (!keep) {
    const chosen = P.sets.find((s) => s.stem === S.classSet);
    P.folder = chosen ? chosen.folder || "" : "";
    P.query = "";
    P.limit = PAGE;
  }
  P.open = true;
  pop.hidden = false;
  trigger.setAttribute("aria-expanded", "true");
  input.value = P.query;
  drawPicker();
  if (!keep) {
    const at = P.rows.findIndex((r) => r.kind === "set" && r.s.stem === S.classSet);
    P.active = Math.max(0, at);
    if (at >= P.limit) P.limit = at + 1;
    drawPicker();
  }
  if (!TOUCH) {
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  }
}

// The picker's search box takes the focus only with a mouse or keyboard: on a touch screen the on-screen keyboard
// would come up and cover the list.
const TOUCH = typeof matchMedia === "function" && matchMedia("(hover: none) and (pointer: coarse)").matches;
function focusSearch(input) {
  if (!TOUCH) input.focus();
}

function closePicker(focusTrigger) {
  if (!P.wrap) return;
  const {trigger, pop} = parts();
  P.open = false;
  pop.hidden = true;
  trigger.setAttribute("aria-expanded", "false");
  if (focusTrigger) trigger.focus();
}

document.addEventListener("click", (e) => {
  if (P.open && P.wrap && P.wrap.isConnected && !P.wrap.contains(e.target)) closePicker(false);
}, true);

function goTo(folder, focusPath) {
  P.folder = folder;
  P.query = "";
  P.limit = PAGE;
  const {input} = parts();
  input.value = "";
  focusSearch(input);
  drawPicker();
  const at = focusPath ? P.rows.findIndex((r) => r.kind === "folder" && r.path === focusPath) : -1;
  setActive(Math.max(0, at));
}

function choose(i) {
  const row = P.rows[i];
  if (!row) return;
  if (row.kind === "folder") { goTo(row.path); return; }
  S.classSet = row.s.stem;
  showChosen(parts().trigger, row.s);
  closePicker(true);
}

function pickerKey(e) {
  const empty = !e.target.value;
  const shown = Math.min(P.rows.length, P.limit);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    let at = P.active + (e.key === "ArrowDown" ? 1 : -1);
    if (at >= shown && shown < P.rows.length) { P.limit += PAGE; drawPicker(); }  // the next rows come in
    at = Math.max(0, Math.min(at, Math.min(P.rows.length, P.limit) - 1));
    setActive(at);
  } else if (e.key === "Enter") {
    e.preventDefault();
    choose(P.active);
  } else if (e.key === "Escape") {
    e.preventDefault();
    e.stopPropagation();
    closePicker(true);
  } else if (e.key === "ArrowRight" && empty && P.rows[P.active]?.kind === "folder") {
    e.preventDefault();
    goTo(P.rows[P.active].path);
  } else if ((e.key === "ArrowLeft" || e.key === "Backspace") && empty && P.folder) {
    e.preventDefault();
    goTo(parentOf(P.folder), P.folder);
  } else if (e.key === "Tab") {
    closePicker(false);
  }
}

function setActive(i) {
  const {list, input} = parts();
  P.active = i;
  for (const node of list.querySelectorAll(".active")) node.classList.remove("active");
  const node = list.querySelector(`#class-set-opt-${i}`);
  if (node) {
    node.classList.add("active");
    input.setAttribute("aria-activedescendant", node.id);
    node.scrollIntoView({block: "nearest"});
  } else {
    input.removeAttribute("aria-activedescendant");
  }
}

function drawPicker() {
  const {head, list, more} = parts();
  P.rows = findRows();
  const q = P.query.trim();
  // the line above the list: where you are, or how many sets the search found
  if (q) {
    head.replaceChildren(el("span", {class: "set-picker-found", role: "status"},
      t(P.rows.length === 1 ? "class.picker_found_one" : "class.picker_found", {n: P.rows.length})));
  } else {
    const crumbs = [el("button", {type: "button", class: "crumb", tabindex: "-1", onmousedown: keepInput, onclick: () => goTo("")},
                      t("sets.all"))];
    const segs = P.folder ? P.folder.split("/") : [];
    segs.forEach((name, i) => {
      const path = segs.slice(0, i + 1).join("/");
      crumbs.push(el("span", {class: "crumb-sep", "aria-hidden": "true"}, "/"),
                  el("button", {type: "button", class: "crumb", tabindex: "-1", onmousedown: keepInput,
                                      onclick: () => goTo(path)}, name));
    });
    crumbs[crumbs.length - 1].setAttribute("aria-current", "location");
    head.replaceChildren(el("nav", {class: "crumbs", "aria-label": t("class.set")}, crumbs));
  }
  const shown = P.rows.slice(0, P.limit);
  list.replaceChildren(...shown.map((row, i) => pickerRow(row, i, Boolean(q))));
  if (!P.rows.length) {
    list.replaceChildren(el("li", {class: "set-picker-none", role: "presentation"}, t("class.picker_none", {q})));
  }
  const left = P.rows.length - shown.length;
  clear(more);
  put(more, left > 0 ? btn(t("class.picker_more", {n: Math.min(left, PAGE)}),
    {class: "ghost small", tabindex: "-1", onmousedown: keepInput,
     onclick: () => { P.limit += PAGE; drawPicker(); focusSearch(parts().input); }}) : null);
  more.hidden = left <= 0;
  setActive(Math.min(P.active, Math.max(0, shown.length - 1)));
}

// the search field keeps the focus when a row, a folder name or Show more is clicked
function keepInput(e) {
  e.preventDefault();
}

function pickerRow(row, i, searching) {
  const attrs = {id: `class-set-opt-${i}`, role: "option", class: "set-picker-row",
    onmousedown: keepInput,
    onmousemove: () => { if (P.active !== i) setActive(i); },
    onclick: () => choose(i)};
  if (row.kind === "folder") {
    return el("li", {...attrs, "data-kind": "folder", "data-value": row.path, "aria-selected": "false"},
      el("span", {class: "set-picker-icon"}, icon("folder", 16)),
      el("span", {class: "set-picker-main"}, el("span", {class: "set-picker-name"}, folderName(row.path))),
      el("span", {class: "set-picker-meta"},
        t(row.count === 1 ? "class.picker_count_one" : "class.picker_count", {n: row.count})),
      icon("chevron-right", 16));
  }
  const s = row.s;
  const picked = s.stem === S.classSet;
  // under the title: its folder while searching, and the file name when it is not the title
  const meta = [searching ? (folderText(s.folder) || t("sets.all")) : null,
                looseKey(s.name) !== looseKey(titleOf(s)) ? s.name : null].filter(Boolean).join(" · ");
  return el("li", {...attrs, "data-kind": "set", "data-value": s.stem, "aria-selected": picked ? "true" : "false"},
    el("span", {class: "set-picker-icon"}, icon("file", 16)),
    el("span", {class: "set-picker-main"},
      el("span", {class: "set-picker-name"}, titleOf(s)),
      meta ? el("span", {class: "set-picker-sub"}, meta) : null),
    picked ? el("span", {class: "set-picker-check"}, icon("check", 16)) : null);
}
