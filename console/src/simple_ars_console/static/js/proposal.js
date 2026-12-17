// A set proposal written by the AI, shared by Write with AI (new sets) and Question sets (Change with AI): the
// attachment picker, the working line, Accept / Reject, the preview of every question and the revise form.
// Each view keeps its own small state P = {revise, reviseFiles, sending} and passes ui = {redraw, say, accepted}.
import {S, t, el, put, post, note, failed, checkBox, field, fileToBase64, setTitle, rememberTitle, itemCounts, countText} from "./core.js";

export const MAX_ATTACHMENTS = 4;
// PDF and pictures; the server reads the content, so a file the browser does not know is still checked there.
const ACCEPT = "application/pdf,image/png,image/jpeg,image/webp,image/gif,image/bmp,image/tiff,image/heic,image/heif," +
  ".pdf,.png,.jpg,.jpeg,.webp,.gif,.bmp,.tif,.tiff,.heic,.heif";

// An AI is in use and ready for writing questions.
export function usable(st) {
  return st.ai.state === "done" && st.ai.picked && st.ai.picked !== "none";
}

// The proposal on the server is still going: being written, or ready to accept. A first round that failed is
// over (starting a new one replaces it).
export function active(p) {
  return p.state !== "idle" && !(p.state === "error" && !p.set);
}

export function errorPart(p, key = "ai.failed") {
  return el("div", {}, el("p", {class: "message error", role: "alert"}, t(key)),
            el("p", {class: "hint mono"}, p.error || ""));
}

export function attachPart(list, onchange) {
  const input = el("input", {type: "file", multiple: true, accept: ACCEPT,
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

export async function attachments(list) {
  const out = [];
  for (const f of list) {
    out.push({name: f.name, mime: f.type || "application/octet-stream", data: await fileToBase64(f)});
  }
  return out;
}

// POST to an /api/ai/ route; while it runs P.sending is true. onOk(answer) runs when it worked.
export async function send(P, ui, path, body, onOk) {
  P.sending = true;
  ui.redraw();
  const r = await post(path, body);
  P.sending = false;
  if (!r.ok) ui.say(failed(r.data), "error");
  else {
    ui.say(null, "");
    if (onOk) onOk(r.data);
  }
  await S.refresh();
  ui.redraw();
}

// The proposal in progress (active(p) is true): what it is, the working line or Accept / Reject, the preview
// and the revise form.
export function proposalPart(st, P, ui) {
  const p = st.proposal;
  const box = el("div", {class: "stack"});
  put(box, el("p", {class: "hint"}, p.mode === "modify"
    ? t("ai.mode_modify_of", {title: setTitle(p.target)}) : t("ai.mode_create_new")));
  if (p.state === "working") {
    put(box, el("p", {class: "status-line busy", id: "ai-working"}, t("ai.working", {n: p.round})));
    if (p.set) put(box, preview(p));
    return box;
  }
  if (p.state === "error") put(box, errorPart(p));
  else if (p.error) put(box, errorPart(p, "ai.revise_failed"));  // a failed revise: the proposal below is unchanged
  if (!p.set) return box;
  const locked = p.mode === "modify" && Boolean(st.sets.find((s) => s.stem === p.target)?.locked);
  // The proposal first, then what to do with it: Accept or Reject at its end, then the revise form.
  put(box, preview(p));
  if (locked) put(box, el("p", {class: "message info", id: "ai-target-locked"}, t("change.locked_accept")));
  put(box, el("div", {class: "row", id: "ai-decide"},
    p.state === "ready" ? el("button", {class: "primary", id: "ai-accept", disabled: P.sending || locked,
                                        onclick: () => send(P, ui, "/api/ai/accept", {folder: S.folder || ""}, (d) => {
                                          if (p.set && p.set.title) rememberTitle(d.stem, p.set.title);
                                          ui.accepted(d.stem);
                                        })},
      p.mode === "modify" ? t("ai.accept_modify", {title: setTitle(p.target)}) : t("ai.accept_create")) : null,
    el("button", {id: "ai-reject", disabled: P.sending,
                  onclick: () => send(P, ui, "/api/ai/discard", {}, () => ui.say(note("ai.rejected"), "info"))},
       t("ai.reject"))));
  put(box, reviseForm(st, P, ui));
  return box;
}

function reviseForm(st, P, ui) {
  const prompt = el("textarea", {id: "ai-revise", rows: "3", placeholder: t("ai.revise_placeholder"), value: P.revise});
  prompt.addEventListener("input", () => { P.revise = prompt.value; });
  return el("form", {class: "stack revise", onsubmit: async (e) => {
    e.preventDefault();
    if (!P.revise.trim()) return ui.say(note("ai.prompt_empty"), "error");
    const body = {prompt: P.revise, attachments: await attachments(P.reviseFiles)};
    await send(P, ui, "/api/ai/revise", body, () => {
      P.revise = "";
      P.reviseFiles = [];
    });
  }},
    el("h3", {}, t("ai.revise_title")),
    field(t("ai.revise_label"), prompt),
    attachPart(P.reviseFiles, ui.redraw),
    el("button", {type: "submit", id: "ai-revise-send", disabled: P.sending || st.proposal.state === "working"},
       t("ai.revise_send")));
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

export function preview(p) {
  const set = p.set || {};
  const qs = Array.isArray(set.questions) ? set.questions : [];
  const facts = [t("lang." + (["en", "zh-TW", "bilingual"].includes(set.language) ? set.language : "bilingual")),
                 t(set.audience === "named" ? "audience.named" : "audience.anonymous"),
                 countText(itemCounts(qs))];
  if (set.math === true) facts.push(t("preview.math"));
  if (set.theme && typeof set.theme === "object") facts.push(t("preview.theme"));
  return el("div", {class: "preview", id: "ai-preview"},
    p.summary ? el("div", {class: "summary"}, el("h3", {}, t("ai.summary")), el("p", {class: "pre"}, p.summary)) : null,
    p.check ? checkBox(p.check) : null,
    el("h3", {}, String(set.title ?? "")),
    set.subtitle ? el("p", {class: "hint"}, String(set.subtitle)) : null,
    el("p", {class: "hint"}, facts.join(" · ")),
    el("ol", {class: "preview-list"}, qs.map((q) => previewQuestion(q, p))));
}

// Where a picture of the proposal can be seen: a picture cut by the AI (saved on Accept), or, when a set is
// being changed, one the set already has. null when there is none.
function pictureUrl(p, path) {
  if (typeof path !== "string" || !path) return null;
  if (Array.isArray(p.pictures) && p.pictures.includes(path)) {
    return `/api/ai/proposal/picture?path=${encodeURIComponent(path)}&round=${encodeURIComponent(p.round)}`;
  }
  if (p.mode === "modify" && p.target) {
    return `/api/sets/picture?stem=${encodeURIComponent(p.target)}&path=${encodeURIComponent(path)}`;
  }
  return null;
}

function picturePart(p, path, cls) {
  const url = pictureUrl(p, path);
  const label = t("preview.picture", {path: String(path)});
  if (!url) return el("p", {class: "hint"}, t("preview.picture_missing", {path: String(path)}));
  const img = el("img", {class: cls, src: url, alt: label, title: label, loading: "lazy"});
  img.addEventListener("error", () => img.replaceWith(el("p", {class: "hint"},
    t("preview.picture_missing", {path: String(path)}))));
  return img;
}

// The correct options of a choice question as 0-based indexes; `answer` is one entry or a list, each a 1-based
// number or an option's exact text.
export function correctIndexes(q, opts) {
  if (q.answer === undefined || q.answer === null) return [];
  const list = Array.isArray(q.answer) ? q.answer : [q.answer];
  return list.map((v) => (typeof v === "number" ? v - 1 : opts.findIndex((o) => optionText(o) === String(v).trim())))
    .filter((j) => j >= 0 && j < opts.length);
}

export function isSelectAll(q) {
  return q.multiple === true || (Array.isArray(q.answer) && q.answer.length >= 2);
}

// An info page's text: lines that start with "- " are bullets, the others plain lines.
export function pageText(text) {
  const box = el("div", {class: "page-text"});
  let list = null;
  for (const raw of String(text).replace(/^\n+|\s+$/g, "").split("\n")) {
    const line = raw.trim();
    if (line.startsWith("- ")) {
      if (!list) box.append(list = el("ul", {}));
      list.append(el("li", {}, line.slice(2).trim()));
    } else {
      list = null;
      box.append(el("p", {}, line || "\u00a0"));
    }
  }
  return box;
}

const KNOWN_TYPES = ["choice", "text", "scoreboard", "page"];

function previewQuestion(q, p) {
  if (!q || typeof q !== "object") return el("li", {}, JSON.stringify(q));
  const opts = Array.isArray(q.options) ? q.options : [];
  const letters = opts.some((o) => o && typeof o === "object" && o.image !== undefined);
  const correct = q.type === "page" ? [] : correctIndexes(q, opts);
  const extra = [t("qtype." + (KNOWN_TYPES.includes(q.type) ? q.type : "choice"))];
  if (q.type !== "page" && isSelectAll(q)) extra.push(t("preview.select_all"));
  if (q.time_limit !== undefined) extra.push(timeText(q.time_limit));
  if (q.hide_results === true) extra.push(t("q.hide_results"));
  return el("li", {class: q.type === "page" ? "preview-q preview-page" : "preview-q"},
    el("p", {class: "strong"}, String(q.title ?? "")),
    q.subtitle ? el("p", {class: "hint"}, String(q.subtitle)) : null,
    el("p", {class: "hint"}, extra.join(" · ")),
    q.type === "page" && typeof q.text === "string" && q.text.trim() ? pageText(q.text) : null,
    q.image ? picturePart(p, q.image, "preview-picture") : null,
    opts.length ? el("ul", {class: "preview-options"}, opts.map((o, j) => {
      const name = letters ? String.fromCharCode(65 + j) : String(j + 1);
      const image = o && typeof o === "object" && o.image ? o.image : null;
      const right = correct.includes(j);
      return el("li", {class: right ? "correct" : ""}, `${name}. ${optionText(o)}`,
                right ? el("span", {class: "tag ok"}, t("preview.correct")) : null,
                image ? picturePart(p, image, "preview-option-picture") : null);
    })) : null,
    q.sort_answers ? el("p", {class: "hint"}, t("preview.sort", {text: String(q.sort_answers)})) : null);
}
