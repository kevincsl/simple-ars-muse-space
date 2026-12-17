// The Class area: start a class with a set, follow its start, open the presenter page, copy the links, stop it,
// and open the results. Also: a class from before (reconnect, or make its report) and downloading cloudflared.
import {S, t, el, clear, put, post, message, failed, select, field, aiName, setTitle, confirmInline,
        formatTime, formatDate} from "./core.js";
import {btn, icon, pageHeader, panel, panelHead, liveDot, notice, emptyState} from "./ui.js";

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
  const sig = JSON.stringify([st.class, st.recovery, st.report, st.cloudflared, st.settings.tunnel,
                              st.settings.public_url, st.settings.tunnel_config, st.tunnel_check, st.sets.map((s) => [s.stem, s.title]), st.ai.state,
                              st.ai.picked, st.welcome, S.lang, S.classSet]);
  if (sig !== C.sig) {
    C.sig = sig;
    drawRecovery(main.querySelector("#class-recovery"), st);
    drawCloudflared(main.querySelector("#class-cloudflared"), st);
    drawMain(main.querySelector("#class-main"), st);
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
  if (!Number.isNaN(started)) node.textContent = formatTime((Date.now() - started) / 1000);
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
        btn(t("class.open_folder"), {icon: "folder", id: "class-lost-open",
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
      pct !== null ? el("div", {class: "meter", "aria-hidden": "true"}, el("span", {style: `width: ${pct}%`})) : null);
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
  return t("class.via_quick");
}

function tunnelIcon(st) {
  return {none: "wifi", public_url: "link"}[st.settings.tunnel] || "cloud";
}

function drawMain(box, st) {
  clear(box);
  const c = st.class;
  if (c.state === "starting" || c.state === "checking") {
    put(box, startingPart(c));
    return;
  }
  if (c.state === "running") {
    put(box, runningPart(c));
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
      c.gate && c.gate !== "ok" ? el("p", {}, gateText(c.gate)) : null));
  }
  if (c.state === "finished") put(box, resultsPart(c));
  put(box, startPart(st));
}

function gateText(gate) {
  if (gate === "no_post") return t("class.gate_no_post");
  if (gate === "none") return t("class.gate_none");
  return t("class.gate_other", {code: gate});
}

// One quiet line under the set menu: an icon, the text, and a Change link to Settings.
function quietLine(iconName, text, changeLabel) {
  return el("div", {class: "class-line"},
    el("span", {class: "class-line-icon"}, icon(iconName, 16)),
    el("span", {class: "class-line-text"}, text),
    changeLabel ? btn(t("class.change_settings"), {class: "link", "aria-label": changeLabel,
                                                   onclick: () => S.show("settings")}) : null);
}

function startPart(st) {
  // folder path and set title ("a / b / title"), sorted by folder, then title; two sets with the same label
  // also show their file names
  const label = (s) => [...(s.folder ? s.folder.split("/") : []), s.title || s.name].join(" / ");
  const sets = [...st.sets].sort((x, y) => (x.folder || "").localeCompare(y.folder || "")
                                        || label(x).localeCompare(label(y)) || x.stem.localeCompare(y.stem));
  if (!sets.length) {
    // while the welcome card above offers the samples, it is the one action on the page
    if (st.welcome && (st.welcome.ask_language || st.welcome.ask_samples)) return null;
    return el("div", {class: "list class-empty"},
      emptyState("sets", t("class.no_sets_title"), t("class.no_sets"),
        btn(t("class.go_sets"), {class: "primary", icon: "sets", id: "class-go-sets", onclick: () => S.show("sets")})));
  }
  if (!sets.some((s) => s.stem === S.classSet)) S.classSet = sets[0].stem;
  const seen = {};
  for (const s of sets) seen[label(s)] = (seen[label(s)] || 0) + 1;
  const menu = select(sets.map((s) => [s.stem, seen[label(s)] > 1 ? `${label(s)} (${s.name})` : label(s)]),
                      S.classSet, (v) => { S.classSet = v; }, {id: "class-set"});
  const checking = st.ai.state === "checking";
  const blocked = ["quick", "named"].includes(st.settings.tunnel) && !st.cloudflared.found;
  return panel({id: "class-start-form", class: "class-start"},
    panelHead(t("class.start_title")),
    el("div", {class: "class-stack"},
      field(t("class.set"), menu),
      el("div", {class: "class-lines"},
        quietLine(tunnelIcon(st), tunnelText(st), t("class.change_join")),
        quietLine("ai", checking ? t("class.ai_checking") : t("class.ai_line", {name: aiName(st.ai.picked || "none")}),
                  t("class.change_ai")))),
    el("div", {class: "class-foot"},
      blocked ? el("p", {class: "class-blocked"}, icon("alert", 16), t("class.needs_cloudflared")) : null,
      btn(t("class.start"), {class: "primary big", icon: "play", id: "class-start", disabled: checking || blocked,
        onclick: busyClick(() => act("/api/class/start", {stem: S.classSet}))})));
}

function startingPart(c) {
  const step = c.state === "starting" ? 1 : 2;
  return panel({class: "class-start class-starting"},
    panelHead(t("class.start_title")),
    el("div", {class: "class-stack"},
      el("p", {class: "status-line busy", id: "class-progress"}, t(c.state === "starting" ? "class.starting" : "class.checking",
        {n: c.attempt || 1, total: ATTEMPTS})),
      el("div", {class: "steps", "aria-hidden": "true"},
        el("span", {class: step > 1 ? "done" : "now"}), el("span", {class: step === 2 ? "now" : ""})),
      el("p", {class: "hint"}, t("class.set_line", {title: setTitle(c.set)}))),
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
  const open = (url) => () => window.open(url, "_blank", "noopener");
  const go = c.presenter_url || c.presenter_remote_qr_url;
  return el("div", {class: "class-running", id: "class-running"},
    // the running class is one panel: the status strip is its head, the two ways to present sit under it
    panel({class: "class-live"},
      el("div", {class: "class-status"},
        el("div", {class: "class-status-main"},
          el("p", {class: "live-line"}, liveDot(), t("nav.running")),
          el("p", {class: "class-status-title"}, setTitle(c.set)),
          el("dl", {class: "class-facts"},
            el("div", {}, el("dt", {}, t("class.elapsed")), el("dd", {id: "class-elapsed"}, "")),
            el("div", {}, el("dt", {}, t("class.ai_in_use")), el("dd", {}, aiName(c.ai || "none"))))),
        stopButton(true)),
      c.error ? notice("error", el("p", {}, c.error)) : null,
      go ? el("div", {class: "class-go"},
        el("div", {class: "actions"},
          c.presenter_url ? btn(t("class.open_presenter"), {class: "primary big", icon: "external",
            id: "class-open-presenter", onclick: open(c.presenter_url)}) : null,
          c.presenter_remote_qr_url ? btn(t("class.phone_qr"), {class: "big", icon: "phone", id: "class-phone-qr",
            onclick: open(c.presenter_remote_qr_url)}) : null),
        c.presenter_remote_qr_url ? el("p", {class: "hint"}, t("class.phone_qr_hint")) : null) : null),
    panel({class: "class-links"},
      panelHead(t("class.links_title"), t("class.join_hint")),
      el("div", {class: "link-rows"},
        c.presenter_url ? linkRow(t("class.presenter_link"), c.presenter_url, "link-presenter") : null,
        c.presenter_remote_url && c.presenter_remote_url !== c.presenter_url
          ? linkRow(t("class.presenter_remote_link"), c.presenter_remote_url, "link-presenter-remote") : null,
        c.audience_url ? linkRow(t("class.audience_link"), c.audience_url, "link-audience")
          : el("p", {class: "status-line busy links-wait"}, t("class.links_wait")))));
}

async function openPath(what, path) {
  const r = await post("/api/open", {what, path});
  if (!r.ok) say(failed(r.data), "error");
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
    res.run_dir || res.report || res.zip ? el("div", {class: "actions"},
      res.report ? btn(t("class.open_report"), {class: "primary", icon: "report", id: "open-report",
                                                onclick: () => openPath("report", res.report)}) : null,
      res.run_dir ? btn(t("class.open_folder"), {icon: "folder", id: "open-results", title: res.run_dir,
                                                 onclick: () => openPath("results", res.run_dir)}) : null,
      res.zip ? btn(t("class.open_zip"), {icon: "download", id: "open-zip",
                                          onclick: () => openPath("report", res.zip)}) : null) : null,
    // the folder, small and last: the buttons above open it
    res.run_dir ? el("p", {class: "path", title: res.run_dir}, el("bdi", {}, res.run_dir)) : null);
}
