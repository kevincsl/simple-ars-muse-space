// The AI area: which AI is used (it is chosen, checked and added in Settings), and writing a new set with AI as
// a proposal the teacher accepts or rejects. Changing a set with AI is done from Question sets (sets.js).
import {S, t, el, clear, put, message, note, field, aiName, setTitle} from "./core.js";
import {btn, icon, pageHeader, badge} from "./ui.js";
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
  put(main, el("div", {class: "ai-area"},
    aiHeader(),
    el("div", {id: "ai-message", class: "area-message"}),
    el("section", {class: "panel ai-panel", id: "ai-proposal"}),
    el("p", {class: "hint ai-footnote"}, t("ai.class_note"))));
  update(main, st);
}

// The page header: title, what the page is for and that it only makes new sets, the AI in use on the right.
function aiHeader() {
  // The AI in use, and under it where it is chosen.
  const head = pageHeader(t("tab.ai"), t("page.ai"),
    el("div", {class: "ai-status-box", title: t("ai.settings_hint")},
       el("div", {class: "ai-status-slot", id: "ai-status"}),
       el("p", {class: "sr-only"}, t("ai.settings_hint"))));
  head.querySelector(".page-title").append(el("p", {class: "page-desc", id: "ai-new-only"}, t("ai.new_only")));
  return head;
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

// The AI in use as a badge in the page header (no buttons: the AI is chosen and checked in Settings).
function drawStatus(box, st) {
  if (!box) return;
  clear(box);
  const ai = st.ai;
  const missing = notReady(st);
  if (ai.state === "checking") {
    put(box, badge(t("ai.checking"), "", {class: "ai-badge checking"}));
  } else if (ai.picked && ai.picked !== "none") {
    put(box, badge(t("ai.in_use", {name: aiName(ai.picked)}), "success", {class: "ai-badge", id: "ai-in-use"}));
  } else if (missing) {
    put(box, badge(t("ai.badge_not_ready", {name: aiName(missing)}), "warn", {class: "ai-badge", id: "ai-in-use"}));
  } else if (st.settings.ai === "none") {
    put(box, badge(t("ai.off"), "", {class: "ai-badge", id: "ai-in-use"}));
  } else {
    put(box, badge(t("ai.none_found"), "", {class: "ai-badge", id: "ai-in-use"}));
  }
  const b = box.firstChild;
  if (b) b.prepend(el("span", {class: "dot", "aria-hidden": "true"}));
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
  // A proposal is the page's document itself; the other states sit in one panel.
  box.classList.toggle("panel", !(active(st.proposal) && st.proposal.mode !== "modify") || Boolean(A.accepted));
  if (A.accepted) {
    put(box, el("div", {class: "ai-done"},
      el("div", {class: "ai-done-icon", "aria-hidden": "true"}, icon("check", 20)),
      el("p", {class: "ai-done-title", role: "status"}, t("ai.accepted", {title: setTitle(A.accepted)})),
      el("div", {class: "actions"},
        btn(t("ai.open_in_editor"), {icon: "edit", class: "primary", onclick: () => { const stem = A.accepted; A.accepted = null; openEditor(stem); }}),
        btn(t("ai.write_another"), {icon: "ai", onclick: () => { A.accepted = null; redraw(); }}))));
    return;
  }
  const p = st.proposal;
  if (active(p) && p.mode === "modify") {
    put(box, el("div", {class: "ai-elsewhere", id: "ai-elsewhere"},
      el("p", {}, t("ai.modify_elsewhere", {title: setTitle(p.target)})),
      btn(t("ai.go_sets"), {icon: "chevron-right", id: "ai-go-sets", onclick: () => openChange(p.target)})));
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
  if (st.ai.state === "checking") {
    return el("div", {class: "empty"}, el("p", {class: "status-line busy"}, t("ai.checking")));
  }
  const missing = notReady(st);
  const text = missing ? t("ai.not_ready", {name: aiName(missing)})
    : st.settings.ai === "none" ? t("ai.off_note") : t("ai.no_ai_note");
  return el("div", {class: "empty", id: "no-ai"},
    el("div", {class: "empty-icon"}, icon("ai", 20)),
    el("div", {class: "empty-title"}, text),
    el("p", {}, t("ai.set_up_in_settings")),
    el("p", {}, t("ai.skill_line")));
}

function startForm() {
  const prompt = el("textarea", {id: "ai-prompt", rows: "6", placeholder: t("ai.prompt_placeholder"), value: A.prompt});
  prompt.addEventListener("input", () => { A.prompt = prompt.value; });
  return el("form", {class: "ai-form", onsubmit: async (e) => {
    e.preventDefault();
    if (!A.prompt.trim()) return say(note("ai.prompt_empty"), "error");
    const body = {mode: "create", prompt: A.prompt, target: null, attachments: await attachments(A.files)};
    await send(A, ui, "/api/ai/propose", body, () => { A.files = []; });
  }},
    field(t("ai.prompt"), prompt, t("ai.prompt_hint")),
    attachPart(A.files, redraw),
    el("div", {class: "ai-form-foot"},
      btn(A.sending ? t("ai.sending") : t("ai.send"), {icon: "ai", class: `primary big${A.sending ? " sending" : ""}`,
                                                       type: "submit", id: "ai-send", disabled: A.sending})));
}
