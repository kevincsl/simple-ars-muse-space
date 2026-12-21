// A set proposal written by the AI, shared by Write with AI (new sets) and Question sets (Change with AI): the
// attachment picker, the working line, Accept / Reject, the preview of every question and the revise form.
// Each view keeps its own small state P = {revise, reviseFiles, sending} and passes ui = {redraw, say, accepted}.
import {S, t, el, put, post, note, failed, checkBox, field, fileToBase64, setTitle, rememberTitle, itemCounts, countText,
        picture} from "./core.js";
import {btn, icon, notice, filePicker} from "./ui.js";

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
  return notice("error", el("p", {class: "strong"}, t(key)),
                p.error ? el("p", {class: "mono error-detail"}, p.error) : null);
}

export function attachPart(list, onchange) {
  const input = el("input", {type: "file", multiple: true, accept: ACCEPT,
                             "data-key": "attachments"});
  input.addEventListener("change", () => {
    for (const f of input.files) if (list.length < MAX_ATTACHMENTS) list.push(f);
    input.value = "";
    onchange();
  });
  // The chosen files are listed under the button, so the picker itself only says when there are none.
  const full = list.length >= MAX_ATTACHMENTS;
  const picker = filePicker(input, t("file.choose_many"), {icon: "plus", empty: list.length ? "" : t("file.none")});
  if (full) picker.querySelector("button").disabled = true;
  return el("div", {class: "attachments"},
    el("div", {class: "field"},
      el("span", {class: "field-label"}, t("ai.attachments")),
      picker,
      el("span", {class: "hint"}, t("ai.attachments_hint", {n: MAX_ATTACHMENTS}))),
    list.length ? el("ul", {class: "file-list"}, list.map((f, i) => el("li", {},
      icon(/\.pdf$/i.test(f.name) ? "file" : "image"),
      el("span", {class: "grow file-name"}, f.name),
      btn(t("btn.remove"), {icon: "x", iconOnly: true, class: "ghost small",
                            onclick: () => { list.splice(i, 1); onchange(); }})))) : null,
    // Claude Code and an OpenAI-compatible service take the pages as pictures; that service's model must read them.
    !list.length ? null : S.state.ai.picked === "openai" ? notice("info", t("ai.attachments_openai"))
      : S.state.ai.picked !== "claude" ? notice("info", t("ai.attachments_need_claude")) : null);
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
// and the revise form. It sits inside one panel (Write with AI, or the Change with AI view).
export function proposalPart(st, P, ui) {
  const p = st.proposal;
  const box = el("div", {class: "proposal"});
  const what = p.mode === "modify" ? t("ai.mode_modify_of", {title: setTitle(p.target)}) : t("ai.mode_create_new");
  if (p.state === "working") {
    put(box, el("div", {class: "proposal-bar"},
      el("div", {class: "grow bar-text"}, el("p", {class: "bar-what"}, what),
        el("p", {class: "status-line busy", id: "ai-working"}, t("ai.working", {n: p.round})))));
    if (p.set) put(box, preview(p));
    return box;
  }
  const locked = p.mode === "modify" && Boolean(st.sets.find((s) => s.stem === p.target)?.locked);
  // A bar that stays at the top while the preview scrolls: what it is, the check in one line, Accept and Reject.
  if (p.set) {
    put(box, el("div", {class: "proposal-bar", id: "ai-decide"},
      el("div", {class: "grow bar-text"},
        el("p", {class: "bar-what"}, what),
        el("h3", {class: "bar-title"}, String(p.set.title ?? "")),
        checkLine(p.check)),
      p.state === "ready" ? btn(p.mode === "modify" ? t("ai.accept_modify", {title: setTitle(p.target)}) : t("ai.accept_create"),
        {icon: "check", class: "primary", id: "ai-accept", disabled: P.sending || locked,
         onclick: () => send(P, ui, "/api/ai/accept", {folder: S.folder || ""}, (d) => {
           if (p.set && p.set.title) rememberTitle(d.stem, p.set.title);
           ui.accepted(d.stem);
         })}) : null,
      btn(t("ai.reject"), {icon: "x", id: "ai-reject", disabled: P.sending,
                           onclick: () => send(P, ui, "/api/ai/discard", {}, () => ui.say(note("ai.rejected"), "info"))})));
  } else {
    put(box, el("div", {class: "proposal-bar"}, el("div", {class: "grow bar-text"}, el("p", {class: "bar-what"}, what))));
  }
  if (p.state === "error") put(box, errorPart(p));
  else if (p.error) put(box, errorPart(p, "ai.revise_failed"));  // a failed revise: the proposal below is unchanged
  if (!p.set) return box;
  if (locked) put(box, withId(notice("info", t("change.locked_accept")), "ai-target-locked"));
  put(box, preview(p));
  put(box, reviseForm(st, P, ui));
  return box;
}

// The check result in one line for the bar; the details stay in the check box under it.
function checkLine(check) {
  if (!check) return null;
  return el("p", {class: `bar-check ${check.ok ? "ok" : "bad"}`},
    icon(check.ok ? "check" : "alert", 14),
    el("span", {}, check.ok ? t("check.ok") : t("check.errors", {n: check.errors.length})));
}

function withId(node, id) {
  node.id = id;
  return node;
}

function reviseForm(st, P, ui) {
  const prompt = el("textarea", {id: "ai-revise", rows: "3", placeholder: t("ai.revise_placeholder"), value: P.revise});
  prompt.addEventListener("input", () => { P.revise = prompt.value; });
  const busy = P.sending || st.proposal.state === "working";
  return el("form", {class: "revise", onsubmit: async (e) => {
    e.preventDefault();
    if (!P.revise.trim()) return ui.say(note("ai.prompt_empty"), "error");
    const body = {prompt: P.revise, attachments: await attachments(P.reviseFiles)};
    await send(P, ui, "/api/ai/revise", body, () => {
      P.revise = "";
      P.reviseFiles = [];
    });
  }},
    el("h4", {}, t("ai.revise_title")),
    field(t("ai.revise_label"), prompt),
    attachPart(P.reviseFiles, ui.redraw),
    el("div", {class: "revise-foot"},
      btn(t("ai.revise_send"), {icon: "ai", type: "submit", id: "ai-revise-send", disabled: busy})));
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
    p.summary ? notice("info", el("p", {class: "strong"}, t("ai.summary")), el("p", {class: "pre"}, p.summary)) : null,
    // The bar says the check in one line; here only what it has beyond that (errors, warnings, pictures).
    p.check && (!p.check.ok || p.check.warnings?.length || p.check.pictures)
      ? el("div", {class: "preview-check"}, checkBox(p.check)) : null,
    el("article", {class: "preview-doc"},
      el("header", {class: "preview-set"},
        el("h3", {}, String(set.title ?? "")),
        set.subtitle ? el("p", {class: "preview-subtitle"}, String(set.subtitle)) : null,
        el("p", {class: "preview-facts"}, facts.join(" · "))),
      el("ol", {class: "preview-list"}, qs.map((q) => previewQuestion(q, p)))));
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
  const img = picture(url, {class: cls, alt: label, title: label, loading: "lazy"});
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
  if (!q || typeof q !== "object") return el("li", {class: "preview-q"}, el("div", {class: "pq-body"}, JSON.stringify(q)));
  const opts = Array.isArray(q.options) ? q.options : [];
  const letters = opts.some((o) => o && typeof o === "object" && o.image !== undefined);
  const correct = q.type === "page" ? [] : correctIndexes(q, opts);
  const extra = [t("qtype." + (KNOWN_TYPES.includes(q.type) ? q.type : "choice"))];
  if (q.type !== "page" && isSelectAll(q)) extra.push(t("preview.select_all"));
  if (q.time_limit !== undefined) extra.push(timeText(q.time_limit));
  if (q.hide_results === true) extra.push(t("q.hide_results"));
  return el("li", {class: q.type === "page" ? "preview-q preview-page" : "preview-q"},
    el("div", {class: "pq-body"},
      el("p", {class: "pq-title"}, String(q.title ?? "")),
      q.subtitle ? el("p", {class: "pq-subtitle"}, String(q.subtitle)) : null,
      el("p", {class: "pq-meta"}, extra.join(" · ")),
      q.type === "page" && typeof q.text === "string" && q.text.trim() ? pageText(q.text) : null,
      q.image ? picturePart(p, q.image, "preview-picture") : null,
      opts.length ? el("ul", {class: "preview-options"}, opts.map((o, j) => {
        const name = letters ? String.fromCharCode(65 + j) : String(j + 1);
        const image = o && typeof o === "object" && o.image ? o.image : null;
        const right = correct.includes(j);
        return el("li", {class: right ? "correct" : ""},
          el("div", {class: "opt-line"},
            el("span", {class: "opt-label"}, `${name}.`), " ",
            el("span", {class: "opt-text"}, optionText(o)),
            right ? el("span", {class: "badge success opt-correct"}, icon("check", 12), t("preview.correct")) : null),
          image ? picturePart(p, image, "preview-option-picture") : null);
      })) : null,
      q.sort_answers ? el("p", {class: "pq-meta"}, t("preview.sort", {text: String(q.sort_answers)})) : null));
}
