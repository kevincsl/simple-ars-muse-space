// The Class area: start a class with a set, follow its start, open the presenter page, copy the links, stop it,
// and open the results. Also: a class from before (reconnect, or make its report) and downloading cloudflared.
import {S, t, el, clear, put, post, message, failed, select, field, aiName, setTitle, confirmInline,
        formatTime} from "./core.js";

const ATTEMPTS = 3;
const C = {sig: "", msg: null, ticker: null};

export function build(main, st) {
  C.sig = "";
  put(main, 
    el("div", {id: "class-message"}),
    el("section", {class: "card", id: "class-recovery", hidden: true}),
    el("section", {class: "card", id: "class-cloudflared", hidden: true}),
    el("section", {class: "card", id: "class-main"}));
  update(main, st);
}

export function update(main, st) {
  const sig = JSON.stringify([st.class, st.recovery, st.report, st.cloudflared, st.settings.tunnel,
                              st.settings.public_url, st.settings.tunnel_config, st.tunnel_check, st.sets.map((s) => [s.stem, s.title]), st.ai.state,
                              st.ai.picked, S.lang, S.classSet]);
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
  put(box, el("h2", {}, t("class.recover_title")));
  if (report.state === "working") {
    put(box, el("p", {class: "status-line busy"}, t("class.report_working")));
    return;
  }
  if (report.state === "error") {
    put(box, el("p", {class: "message error"}, t("class.report_failed")), el("p", {class: "hint mono"}, report.error || ""));
  }
  if (rec && rec.kind === "live") {
    put(box, el("p", {}, t("class.recover_live", {title: setTitle(rec.set), time: rec.started_at || ""})),
      el("div", {class: "row"},
        el("button", {class: "primary", id: "class-reconnect", onclick: () => act("/api/class/reconnect")},
           t("class.reconnect"))),
      el("p", {class: "hint"}, t("class.recover_live_hint")));
  } else if (rec && rec.kind === "report_pending") {
    put(box, el("p", {}, t("class.recover_report", {title: setTitle(rec.set)})),
      el("div", {class: "row"},
        el("button", {class: "primary", id: "class-make-report", onclick: () => act("/api/report/make")},
           t("class.make_report")),
        el("button", {id: "class-skip-report", onclick: () => act("/api/report/discard")}, t("class.skip_report"))));
  } else if (rec && rec.kind === "lost") {
    put(box, el("p", {class: "message error", id: "class-lost"}, t("class.recover_lost", {folder: rec.run_dir})),
      el("div", {class: "row"},
        el("button", {id: "class-lost-open", onclick: () => openPath("results", rec.run_dir)}, t("class.open_folder")),
        el("button", {class: "primary", id: "class-lost-results", onclick: async () => {
          await act("/api/report/discard");  // the message shows only once
          S.show("results");
        }}, t("class.lost_results"))));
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
  put(box, el("h2", {}, t("cf.title")), el("p", {}, t("cf.needed")));
  if (cf.state === "downloading") {
    put(box, el("p", {class: "status-line busy", id: "cf-progress"}, cf.total
      ? t("cf.progress", {done: megabytes(cf.done), total: megabytes(cf.total)})
      : t("cf.progress_unknown", {done: megabytes(cf.done)})));
    return;
  }
  if (cf.state === "error") put(box, el("p", {class: "message error"}, t("cf.failed")), el("p", {class: "hint mono"}, cf.error || ""));
  put(box, el("div", {class: "row"},
    el("button", {class: "primary", id: "cf-download", onclick: () => act("/api/cloudflared/download")}, t("cf.download"))),
    el("p", {class: "hint"}, t("cf.manual")),
    el("pre", {class: "mono"}, "winget install --id Cloudflare.cloudflared\nbrew install cloudflared"));
}

// ---- the class -------------------------------------------------------------------------------------------------

function tunnelText(st) {
  if (st.settings.tunnel === "none") return t("class.via_none");
  if (st.settings.tunnel === "named") return t("class.via_named", {url: st.tunnel_check?.url || "-"});
  if (st.settings.tunnel === "public_url") return t("class.via_public", {url: st.settings.public_url || "-"});
  return t("class.via_quick");
}

function drawMain(box, st) {
  clear(box);
  const c = st.class;
  put(box, el("h2", {}, t("class.title")));
  if (c.state === "starting" || c.state === "checking") {
    put(box, 
      el("p", {class: "status-line busy", id: "class-progress"}, t(c.state === "starting" ? "class.starting" : "class.checking",
        {n: c.attempt || 1, total: ATTEMPTS})),
      el("p", {class: "hint"}, t("class.set_line", {title: setTitle(c.set)})),
      stopButton(false));
    return;
  }
  if (c.state === "running") {
    put(box, runningPart(c));
    return;
  }
  if (c.state === "stopping") {
    put(box, el("p", {class: "status-line busy", id: "class-stopping"}, t("class.stopping")));
    return;
  }
  if (c.state === "error") {
    put(box, el("p", {class: "message error", role: "alert"}, t("class.failed")),
               el("p", {class: "hint mono"}, c.error || ""),
               c.gate && c.gate !== "ok" ? el("p", {}, gateText(c.gate)) : null);
  }
  if (c.state === "finished") put(box, resultsPart(c));
  put(box, startPart(st));
}

function gateText(gate) {
  if (gate === "no_post") return t("class.gate_no_post");
  if (gate === "none") return t("class.gate_none");
  return t("class.gate_other", {code: gate});
}

function startPart(st) {
  // folder path and set title ("a / b / title"), sorted by folder, then title; two sets with the same label
  // also show their file names
  const label = (s) => [...(s.folder ? s.folder.split("/") : []), s.title || s.name].join(" / ");
  const sets = [...st.sets].sort((x, y) => (x.folder || "").localeCompare(y.folder || "")
                                        || label(x).localeCompare(label(y)) || x.stem.localeCompare(y.stem));
  if (!sets.length) return el("p", {class: "hint"}, t("class.no_sets"));
  if (!sets.some((s) => s.stem === S.classSet)) S.classSet = sets[0].stem;
  const seen = {};
  for (const s of sets) seen[label(s)] = (seen[label(s)] || 0) + 1;
  const menu = select(sets.map((s) => [s.stem, seen[label(s)] > 1 ? `${label(s)} (${s.name})` : label(s)]),
                      S.classSet, (v) => { S.classSet = v; }, {id: "class-set"});
  const checking = st.ai.state === "checking";
  const blocked = ["quick", "named"].includes(st.settings.tunnel) && !st.cloudflared.found;
  return el("div", {class: "stack", id: "class-start-form"},
    el("h3", {}, t("class.start_title")),
    el("div", {class: "row"}, field(t("class.set"), menu),
      el("button", {class: "primary big", id: "class-start", disabled: checking || blocked, onclick: async () => {
        await act("/api/class/start", {stem: S.classSet});
      }}, t("class.start"))),
    el("p", {}, tunnelText(st), " ",
       el("button", {class: "small", onclick: () => S.show("settings")}, t("class.change_settings"))),
    el("p", {class: "hint"}, checking ? t("class.ai_checking")
      : t("class.ai_line", {name: aiName(st.ai.picked || "none")})),
    blocked ? el("p", {class: "hint"}, t("class.needs_cloudflared")) : null);
}

function stopButton(ask) {
  const slot = el("span", {class: "confirm-slot"});
  const stop = () => act("/api/class/stop");
  return el("div", {class: "row"},
    el("button", {class: "danger", id: "class-stop", onclick: () => (ask
      ? confirmInline(slot, t("class.stop_q"), stop) : stop())}, t("class.stop")), slot);
}

function copyButton(url) {
  const button = el("button", {class: "small", type: "button", onclick: async () => {
    try {
      await navigator.clipboard.writeText(url);
      button.textContent = t("class.copied");
    } catch (e) {
      button.textContent = t("class.copy_failed");
    }
    setTimeout(() => { button.textContent = t("class.copy"); }, 2000);
  }}, t("class.copy"));
  return button;
}

function linkRow(label, url, id) {
  return el("div", {class: "link-row", id},
    el("span", {class: "field-label"}, label),
    el("input", {type: "text", readonly: true, class: "mono", value: url, onfocus: (e) => e.target.select()}),
    copyButton(url));
}

function runningPart(c) {
  return el("div", {class: "stack", id: "class-running"},
    el("p", {class: "status-line ok"}, t("class.running", {title: setTitle(c.set)})),
    c.error ? el("p", {class: "message error"}, c.error) : null,
    el("div", {class: "row"},
      c.presenter_url ? el("button", {class: "primary big", id: "class-open-presenter",
        onclick: () => window.open(c.presenter_url, "_blank", "noopener")}, t("class.open_presenter")) : null,
      c.presenter_remote_qr_url ? el("button", {class: "big", id: "class-phone-qr",
        onclick: () => window.open(c.presenter_remote_qr_url, "_blank", "noopener")}, t("class.phone_qr")) : null),
    c.presenter_remote_qr_url ? el("p", {class: "hint"}, t("class.phone_qr_hint")) : null,
    c.presenter_url ? linkRow(t("class.presenter_link"), c.presenter_url, "link-presenter") : null,
    c.presenter_remote_url && c.presenter_remote_url !== c.presenter_url
      ? linkRow(t("class.presenter_remote_link"), c.presenter_remote_url, "link-presenter-remote") : null,
    c.audience_url ? linkRow(t("class.audience_link"), c.audience_url, "link-audience")
      : el("p", {class: "hint"}, t("class.links_wait")),
    el("p", {class: "hint"}, t("class.join_hint")),
    el("dl", {class: "facts"},
      el("dt", {}, t("class.ai_in_use")), el("dd", {}, aiName(c.ai || "none")),
      el("dt", {}, t("class.elapsed")), el("dd", {id: "class-elapsed"}, "")),
    stopButton(true));
}

async function openPath(what, path) {
  const r = await post("/api/open", {what, path});
  if (!r.ok) say(failed(r.data), "error");
}

function resultsPart(c) {
  const res = c.results || {};
  return el("div", {class: "results", id: "class-results"},
    el("h3", {}, t("class.results_title", {title: setTitle(c.set)})),
    res.run_dir ? el("p", {class: "hint mono"}, res.run_dir) : el("p", {class: "hint"}, t("class.no_results")),
    el("div", {class: "row"},
      res.run_dir ? el("button", {id: "open-results", onclick: () => openPath("results", res.run_dir)},
                       t("class.open_folder")) : null,
      res.report ? el("button", {class: "primary", id: "open-report", onclick: () => openPath("report", res.report)},
                      t("class.open_report")) : null,
      res.zip ? el("button", {id: "open-zip", onclick: () => openPath("report", res.zip)}, t("class.open_zip")) : null),
    res.report_error ? el("p", {class: "message error"}, t("class.report_failed")) : null,
    res.report_error ? el("p", {class: "hint mono"}, res.report_error) : null);
}
