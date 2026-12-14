// The AI area: which AI is used (it is chosen, checked and added in Settings), and writing a new set with AI as
// a proposal the teacher accepts or rejects. Changing a set with AI is done from Question sets (sets.js).
import {S, t, el, clear, put, message, note, field, aiName, setTitle} from "./core.js";
import {openEditor, openChange} from "./sets.js";
import {notReady} from "./settings.js";
import {usable, active, errorPart, attachPart, attachments, send, proposalPart} from "./proposal.js";

const A = {
  prompt: "", files: [],
  revise: "", reviseFiles: [],
  sending: false, msg: null, accepted: null,
  statusSig: "", proposalSig: "",
};

export function build(main, st) {
  A.statusSig = A.proposalSig = "";
  put(main, 
    el("section", {class: "card", id: "ai-status"}),
    el("div", {id: "ai-message"}),
    el("section", {class: "card", id: "ai-proposal"}));
  update(main, st);
}

export function update(main, st) {
  const statusSig = JSON.stringify([st.ai, st.settings.ai, S.lang]);
  if (statusSig !== A.statusSig) {
    A.statusSig = statusSig;
    drawStatus(main.querySelector("#ai-status"), st);
  }
  const proposalSig = JSON.stringify([st.proposal, st.ai.state, st.ai.picked, st.ai.available, st.settings.ai, st.sets.map((s) => [s.stem, s.title, s.locked]),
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
  const missing = notReady(st);
  put(box, el("h2", {}, t("ai.title")));
  if (ai.state === "checking") {
    put(box, el("p", {class: "status-line"}, t("ai.checking")));
  } else if (ai.picked && ai.picked !== "none") {
    put(box, el("p", {class: "status-line ok", id: "ai-in-use"}, t("ai.in_use", {name: aiName(ai.picked)})));
  } else if (missing) {
    put(box, el("p", {class: "status-line", id: "ai-in-use"}, t("ai.not_ready", {name: aiName(missing)})));
  } else if (st.settings.ai === "none") {
    put(box, el("p", {class: "status-line", id: "ai-in-use"}, t("ai.off")));
  } else {
    put(box, el("p", {class: "status-line", id: "ai-in-use"}, t("ai.none_found")));
  }
  put(box, el("p", {class: "hint"}, t("ai.settings_hint")), el("p", {class: "hint"}, t("ai.class_note")));
}

// ---- proposals ---------------------------------------------------------------------------------------------

const ui = {
  redraw: () => redraw(),
  say: (text, kind) => say(text, kind),
  accepted: (stem) => {
    A.accepted = stem;
    A.prompt = "";
  },
};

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
  if (active(p) && p.mode === "modify") {
    put(box, el("div", {class: "elsewhere", id: "ai-elsewhere"},
      el("p", {}, t("ai.modify_elsewhere", {title: setTitle(p.target)})),
      el("button", {id: "ai-go-sets", onclick: () => openChange(p.target)}, t("ai.go_sets"))));
    return;
  }
  if (active(p)) {
    put(box, proposalPart(st, A, ui));
    return;
  }
  if (!usable(st)) {
    put(box, noAiNote(st));
    return;
  }
  if (p.state === "error" && p.mode !== "modify") put(box, errorPart(p));
  put(box, startForm());
}

function noAiNote(st) {
  if (st.ai.state === "checking") return el("p", {class: "hint"}, t("ai.checking"));
  const missing = notReady(st);
  const text = missing ? t("ai.not_ready", {name: aiName(missing)})
    : st.settings.ai === "none" ? t("ai.off_note") : t("ai.no_ai_note");
  return el("div", {class: "no-ai", id: "no-ai"},
    el("p", {class: "strong"}, text),
    el("p", {}, t("ai.set_up_in_settings")),
    el("p", {class: "hint"}, t("ai.skill_line")));
}

function startForm() {
  const prompt = el("textarea", {id: "ai-prompt", rows: "5", placeholder: t("ai.prompt_placeholder"), value: A.prompt});
  prompt.addEventListener("input", () => { A.prompt = prompt.value; });
  return el("form", {class: "stack", onsubmit: async (e) => {
    e.preventDefault();
    if (!A.prompt.trim()) return say(note("ai.prompt_empty"), "error");
    const body = {mode: "create", prompt: A.prompt, target: null, attachments: await attachments(A.files)};
    await send(A, ui, "/api/ai/propose", body, () => { A.files = []; });
  }},
    el("p", {class: "hint", id: "ai-new-only"}, t("ai.new_only")),
    field(t("ai.prompt"), prompt, t("ai.prompt_hint")),
    attachPart(A.files, redraw),
    el("div", {class: "row"},
      el("button", {class: "primary", type: "submit", id: "ai-send", disabled: A.sending},
         A.sending ? t("ai.sending") : t("ai.send"))));
}
