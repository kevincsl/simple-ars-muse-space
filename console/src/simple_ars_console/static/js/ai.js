// The AI area: which AI is used, Check again, how to add an AI, and writing a set with AI as a proposal the
// teacher accepts or rejects.
import {S, t, el, clear, put, post, message, note, failed, fileToBase64, checkBox, select, field, aiName,
        setTitle} from "./core.js";
import {openEditor} from "./sets.js";

const MAX_ATTACHMENTS = 4;
const AUTO = "auto";

const A = {
  prompt: "", mode: "create", target: "", files: [],
  revise: "", reviseFiles: [],
  sending: false, msg: null, accepted: null, help: false,
  statusSig: "", proposalSig: "",
};

export function build(main, st) {
  A.statusSig = A.proposalSig = "";
  put(main, 
    el("section", {class: "card", id: "ai-status"}),
    el("section", {class: "card", id: "ai-help", hidden: !A.help}),
    el("div", {id: "ai-message"}),
    el("section", {class: "card", id: "ai-proposal"}));
  update(main, st);
}

export function update(main, st) {
  const statusSig = JSON.stringify([st.ai, st.settings.ai, S.lang]);
  if (statusSig !== A.statusSig) {
    A.statusSig = statusSig;
    drawStatus(main.querySelector("#ai-status"), st);
    drawHelp(main.querySelector("#ai-help"));
  }
  const proposalSig = JSON.stringify([st.proposal, st.ai.state, st.ai.picked, st.ai.available, st.sets.map((s) => [s.stem, s.title, s.locked]),
                                      S.lang, A.sending, A.accepted]);
  if (proposalSig !== A.proposalSig) {
    A.proposalSig = proposalSig;
    drawProposal(main.querySelector("#ai-proposal"), st);
  }
  showMessage();
}

function say(text, kind) {
  A.msg = text ? {text, kind} : null;
  showMessage();
}

function showMessage() {
  const slot = document.getElementById("ai-message");
  if (slot) message(slot, A.msg?.text, A.msg?.kind);
}

function redraw() {
  A.proposalSig = "";
  const main = document.getElementById("area");
  if (main && S.state) update(main, S.state);
}

// ---- status ----------------------------------------------------------------------------------------------------

function drawStatus(box, st) {
  clear(box);
  const ai = st.ai;
  put(box, el("h2", {}, t("ai.title")));
  if (ai.state === "checking") {
    put(box, el("p", {class: "status-line"}, t("ai.checking")));
  } else if (ai.picked && ai.picked !== "none") {
    put(box, el("p", {class: "status-line ok", id: "ai-in-use"}, t("ai.in_use", {name: aiName(ai.picked)})));
  } else if (ai.available.length) {
    put(box, el("p", {class: "status-line", id: "ai-in-use"}, t("ai.off")));
  } else {
    put(box, el("p", {class: "status-line", id: "ai-in-use"}, t("ai.none_found")));
  }
  const wanted = st.settings.ai === null || st.settings.ai === undefined ? AUTO : st.settings.ai;
  const choices = [[AUTO, ai.chosen && ai.chosen !== "none" ? t("ai.auto_is", {name: aiName(ai.chosen)}) : t("ai.auto")],
                   ...ai.available.map((n) => [n, aiName(n)]), ["none", t("ai.choice_off")]];
  if (!choices.some(([v]) => v === wanted)) choices.push([wanted, t("ai.not_available", {name: aiName(wanted)})]);
  const menu = select(choices, wanted, async (v) => {
    const r = await post("/api/settings", {ai: v === AUTO ? null : v});
    if (!r.ok) say(failed(r.data), "error");
    await S.refresh();
  }, {id: "ai-choice", disabled: ai.state === "checking"});
  put(box, 
    el("div", {class: "row"},
      field(t("ai.choose"), menu),
      el("button", {id: "ai-check", disabled: ai.state === "checking", onclick: checkAgain}, t("ai.check_again")),
      el("button", {id: "ai-help-button", onclick: () => {
        A.help = !A.help;
        document.getElementById("ai-help").hidden = !A.help;
      }}, t("ai.how_to_add"))),
    el("p", {class: "hint"}, t("ai.class_note")));
  const reasons = Object.entries(ai.details || {});
  if (ai.state === "done" && reasons.length) {
    put(box, el("details", {}, el("summary", {}, t("ai.details")),
      el("ul", {}, reasons.map(([name, why]) => el("li", {}, el("strong", {}, aiName(name)), ": ", why)))));
  }
}

async function checkAgain() {
  const r = await post("/api/ai/check");
  if (!r.ok) say(failed(r.data), "error");
  else say(null, "");
  await S.refresh();
}

function drawHelp(box) {
  clear(box);
  const link = (href, text) => el("a", {href, target: "_blank", rel: "noopener"}, text);
  put(box, 
    el("h2", {}, t("help.title")),
    el("p", {}, t("help.intro")),
    el("h3", {}, t("help.claude_title")),
    el("p", {}, t("help.claude_text")),
    el("p", {}, link("https://claude.com/product/claude-code", t("help.claude_link"))),
    el("h3", {}, t("help.agy_title")),
    el("p", {}, t("help.agy_text")),
    el("p", {}, link("https://antigravity.google", t("help.agy_link"))),
    el("h3", {}, t("help.api_title")),
    el("p", {}, t("help.api_text")),
    el("p", {}, el("button", {class: "small", onclick: () => S.show("settings")}, t("help.api_button"))),
    el("p", {class: "hint"}, t("help.after")),
    el("p", {class: "hint"}, t("ai.skill_line")));
}

// ---- proposals ---------------------------------------------------------------------------------------------

function usable(st) {
  return st.ai.state === "done" && st.ai.picked && st.ai.picked !== "none";
}

function drawProposal(box, st) {
  clear(box);
  put(box, el("h2", {}, t("ai.write_title")));
  if (A.accepted) {
    put(box, el("p", {class: "message ok"}, t("ai.accepted", {title: setTitle(A.accepted)})),
      el("div", {class: "row"},
        el("button", {class: "primary", onclick: () => { const stem = A.accepted; A.accepted = null; openEditor(stem); }},
           t("ai.open_in_editor")),
        el("button", {onclick: () => { A.accepted = null; redraw(); }}, t("ai.write_another"))));
    return;
  }
  const p = st.proposal;
  if (p.state === "idle" || (p.state === "error" && !p.set)) {
    if (!usable(st)) {
      put(box, noAiNote(st));
      return;
    }
    if (p.state === "error") put(box, errorPart(p));
    put(box, startForm(st));
    return;
  }
  put(box, el("p", {class: "hint"}, p.mode === "modify"
    ? t("ai.mode_modify_of", {title: setTitle(p.target)}) : t("ai.mode_create_new")));
  if (p.state === "working") {
    put(box, el("p", {class: "status-line busy", id: "ai-working"}, t("ai.working", {n: p.round})));
    if (p.set) put(box, preview(p));
    return;
  }
  if (p.state === "error") put(box, errorPart(p));
  else if (p.error) put(box, errorPart(p, "ai.revise_failed"));  // a failed revise: the proposal below is unchanged
  if (p.set) {
    put(box, el("div", {class: "row"},
      p.state === "ready" ? el("button", {class: "primary", id: "ai-accept", disabled: A.sending, onclick: accept},
        p.mode === "modify" ? t("ai.accept_modify", {title: setTitle(p.target)}) : t("ai.accept_create")) : null,
      el("button", {id: "ai-reject", disabled: A.sending, onclick: reject}, t("ai.reject"))));
    put(box, preview(p));
    put(box, reviseForm(st));
  }
}

function errorPart(p, key = "ai.failed") {
  return el("div", {}, el("p", {class: "message error", role: "alert"}, t(key)),
            el("p", {class: "hint mono"}, p.error || ""));
}

function noAiNote(st) {
  if (st.ai.state === "checking") return el("p", {class: "hint"}, t("ai.checking"));
  const none = !st.ai.available.length;
  return el("div", {class: "no-ai", id: "no-ai"},
    el("p", {class: "strong"}, none ? t("ai.no_ai_note") : t("ai.off_note")),
    el("div", {class: "row"},
      el("button", {onclick: () => {
        A.help = true;
        document.getElementById("ai-help").hidden = false;
        document.getElementById("ai-help").scrollIntoView({block: "start"});
      }}, t("ai.how_to_add")),
      el("button", {onclick: checkAgain, disabled: st.ai.state === "checking"}, t("ai.check_again"))),
    el("p", {class: "hint"}, t("ai.skill_line")));
}

function attachPart(list, onchange) {
  const input = el("input", {type: "file", multiple: true, accept: "image/png,image/jpeg,application/pdf",
                             "data-key": "attachments"});
  input.addEventListener("change", () => {
    for (const f of input.files) if (list.length < MAX_ATTACHMENTS) list.push(f);
    input.value = "";
    onchange();
  });
  return el("div", {class: "attachments"},
    field(t("ai.attachments"), input, t("ai.attachments_hint", {n: MAX_ATTACHMENTS})),
    list.length ? el("ul", {}, list.map((f, i) => el("li", {}, f.name, " ",
      el("button", {class: "small", type: "button", onclick: () => { list.splice(i, 1); onchange(); }},
         t("btn.remove"))))) : null,
    list.length && S.state.ai.picked !== "claude" ? el("p", {class: "message info"}, t("ai.attachments_need_claude")) : null);
}

async function attachments(list) {
  const out = [];
  for (const f of list) {
    out.push({name: f.name, mime: f.type || "application/octet-stream", data: await fileToBase64(f)});
  }
  return out;
}

function startForm(st) {
  const prompt = el("textarea", {id: "ai-prompt", rows: "5", placeholder: t("ai.prompt_placeholder"), value: A.prompt});
  prompt.addEventListener("input", () => { A.prompt = prompt.value; });
  const modeMenu = select([["create", t("ai.mode_create")], ["modify", t("ai.mode_modify")]], A.mode, (v) => {
    A.mode = v;
    redraw();
  }, {id: "ai-mode"});
  const targets = st.sets.map((s) => [s.stem, s.title]);
  if (A.mode === "modify" && !targets.some(([v]) => v === A.target)) A.target = targets.length ? targets[0][0] : "";
  const targetMenu = A.mode === "modify" ? field(t("ai.target"),
    targets.length ? select(targets, A.target, (v) => { A.target = v; }, {id: "ai-target"})
      : el("span", {class: "hint"}, t("ai.no_sets"))) : null;
  return el("form", {class: "stack", onsubmit: async (e) => {
    e.preventDefault();
    if (!A.prompt.trim()) return say(note("ai.prompt_empty"), "error");
    A.sending = true;
    redraw();
    const body = {mode: A.mode, prompt: A.prompt, target: A.mode === "modify" ? A.target : null,
                  attachments: await attachments(A.files)};
    const r = await post("/api/ai/propose", body);
    A.sending = false;
    if (!r.ok) say(failed(r.data), "error");
    else {
      say(null, "");
      A.files = [];
    }
    await S.refresh();
    redraw();
  }},
    el("div", {class: "row"}, field(t("ai.mode"), modeMenu), targetMenu),
    field(t("ai.prompt"), prompt, t("ai.prompt_hint")),
    attachPart(A.files, redraw),
    el("div", {class: "row"},
      el("button", {class: "primary", type: "submit", id: "ai-send", disabled: A.sending ||
        (A.mode === "modify" && !targets.length)}, A.sending ? t("ai.sending") : t("ai.send"))));
}

function reviseForm(st) {
  const prompt = el("textarea", {id: "ai-revise", rows: "3", placeholder: t("ai.revise_placeholder"), value: A.revise});
  prompt.addEventListener("input", () => { A.revise = prompt.value; });
  return el("form", {class: "stack revise", onsubmit: async (e) => {
    e.preventDefault();
    if (!A.revise.trim()) return say(note("ai.prompt_empty"), "error");
    A.sending = true;
    redraw();
    const r = await post("/api/ai/revise", {prompt: A.revise, attachments: await attachments(A.reviseFiles)});
    A.sending = false;
    if (!r.ok) say(failed(r.data), "error");
    else {
      say(null, "");
      A.revise = "";
      A.reviseFiles = [];
    }
    await S.refresh();
    redraw();
  }},
    el("h3", {}, t("ai.revise_title")),
    field(t("ai.revise_label"), prompt),
    attachPart(A.reviseFiles, redraw),
    el("button", {type: "submit", id: "ai-revise-send", disabled: A.sending || st.proposal.state === "working"},
       t("ai.revise_send")));
}

async function accept() {
  A.sending = true;
  redraw();
  const r = await post("/api/ai/accept");
  A.sending = false;
  if (!r.ok) say(failed(r.data), "error");
  else {
    say(null, "");
    A.accepted = r.data.stem;
    A.prompt = "";
  }
  await S.refresh();
  redraw();
}

async function reject() {
  const r = await post("/api/ai/discard");
  if (!r.ok) say(failed(r.data), "error");
  else say(note("ai.rejected"), "info");
  await S.refresh();
  redraw();
}

// ---- preview of every question -------------------------------------------------------------------------------

function optionText(opt) {
  if (opt && typeof opt === "object") return opt.text === undefined ? "" : String(opt.text);
  return String(opt);
}

function timeText(value) {
  if (typeof value === "number") return t("preview.time", {n: value});
  if (Array.isArray(value) && value.length === 2) {
    return value[0] === 0 ? t("preview.speed", {n: value[1]}) : t("preview.quick", {read: value[0], n: value[1]});
  }
  return JSON.stringify(value);
}

function preview(p) {
  const set = p.set || {};
  const qs = Array.isArray(set.questions) ? set.questions : [];
  const facts = [t("lang." + (["en", "zh-TW", "bilingual"].includes(set.language) ? set.language : "bilingual")),
                 t(set.audience === "named" ? "audience.named" : "audience.anonymous"),
                 t("sets.n_questions", {n: qs.length})];
  if (set.math === true) facts.push(t("preview.math"));
  if (set.theme && typeof set.theme === "object") facts.push(t("preview.theme"));
  return el("div", {class: "preview", id: "ai-preview"},
    p.summary ? el("div", {class: "summary"}, el("h3", {}, t("ai.summary")), el("p", {class: "pre"}, p.summary)) : null,
    p.check ? checkBox(p.check) : null,
    el("h3", {}, String(set.title ?? "")),
    set.subtitle ? el("p", {class: "hint"}, String(set.subtitle)) : null,
    el("p", {class: "hint"}, facts.join(" · ")),
    el("ol", {class: "preview-list"}, qs.map((q) => previewQuestion(q))));
}

function previewQuestion(q) {
  if (!q || typeof q !== "object") return el("li", {}, JSON.stringify(q));
  const opts = Array.isArray(q.options) ? q.options : [];
  const letters = opts.some((o) => o && typeof o === "object" && o.image !== undefined);
  let answer = typeof q.answer === "number" ? q.answer - 1 : opts.findIndex((o) => optionText(o) === q.answer);
  const extra = [t("qtype." + (["choice", "text", "scoreboard"].includes(q.type) ? q.type : "choice"))];
  if (q.time_limit !== undefined) extra.push(timeText(q.time_limit));
  if (q.hide_results === true) extra.push(t("q.hide_results"));
  return el("li", {class: "preview-q"},
    el("p", {class: "strong"}, String(q.title ?? "")),
    q.subtitle ? el("p", {class: "hint"}, String(q.subtitle)) : null,
    el("p", {class: "hint"}, extra.join(" · ")),
    q.image ? el("p", {class: "hint"}, t("preview.picture", {path: String(q.image)})) : null,
    opts.length ? el("ul", {class: "preview-options"}, opts.map((o, j) => {
      const name = letters ? String.fromCharCode(65 + j) : String(j + 1);
      const pic = o && typeof o === "object" && o.image ? ` [${t("preview.picture", {path: String(o.image)})}]` : "";
      return el("li", {class: j === answer ? "correct" : ""}, `${name}. ${optionText(o)}${pic}`,
                j === answer ? el("span", {class: "tag ok"}, t("preview.correct")) : null);
    })) : null,
    q.sort_answers ? el("p", {class: "hint"}, t("preview.sort", {text: String(q.sort_answers)})) : null);
}
