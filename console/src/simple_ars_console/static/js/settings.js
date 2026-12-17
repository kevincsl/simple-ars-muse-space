// The Settings area: how students join (tunnel), which AI to use (API settings go in .env in the data folder),
// the update check, the data folder and support logs. Everything is saved by the console in its data folder.
import {S, t, el, clear, put, post, errorText, message, field, aiName, note, failed, noteText} from "./core.js";
import {hasUnsaved, closeEditor} from "./editor.js";

const ENV_FIELDS = ["base_url", "model", "sort_model", "timeout", "reasoning_effort"];
const G = {sig: "", aiSig: "", dirSig: "", checkSig: "", tunnel: null, replace: null, ai: null, logs: null, key: "", aiMsg: null, help: false};

export function build(main, st) {
  G.sig = G.aiSig = G.dirSig = "";
  forgetSetsDirMessage();
  put(main,
    el("section", {class: "card", id: "settings-sets-dir"}),
    el("section", {class: "card", id: "settings-tunnel"}),
    el("section", {class: "card", id: "settings-ai"}),
    el("section", {class: "card", id: "settings-help", hidden: !G.help}),
    el("section", {class: "card", id: "settings-other"}));
  drawHelp(main.querySelector("#settings-help"));
  update(main, st, true);
}

// Forms the teacher is changing are drawn again only when the whole area is built (new language).
export function update(main, st, all) {
  const dirSig = JSON.stringify([st.sets_dir, S.lang]);
  if (dirSig !== G.dirSig || all) {
    G.dirSig = dirSig;
    drawSetsDir(main.querySelector("#settings-sets-dir"), st);
  }
  // The AI card is drawn again when what was found changes, keeping what the teacher typed (G.ai).
  const aiSig = JSON.stringify([st.ai, st.settings.ai, st.ai_env, S.lang]);
  if (aiSig !== G.aiSig || all) {
    G.aiSig = aiSig;
    drawAi(main.querySelector("#settings-ai"), st);
  }
  const sig = JSON.stringify([st.settings, st.versions, st.tunnel_check, S.lang]);
  if (sig === G.sig && !all) return;
  G.sig = sig;
  // A chosen config file changes what the card shows; an unsaved radio choice in the draft is kept.
  const checkSig = JSON.stringify([st.settings.tunnel_config, st.tunnel_check]);
  const checkChanged = checkSig !== G.checkSig;
  G.checkSig = checkSig;
  if (all || !G.tunnel || checkChanged) drawTunnel(main.querySelector("#settings-tunnel"), st);
  drawOther(main.querySelector("#settings-other"), st);
}

function slotSay(id, text, kind) {
  const slot = document.getElementById(id);
  if (slot) message(slot, text, kind);
}

// ---- the question sets folder -------------------------------------------------------------------------------

// What is being asked or was answered about the folder; shared by Settings and the Question sets tab (a missing
// folder), so it stays when either is drawn again. ask: {path} for a chosen folder, {def: true} for the default.
const DIR = {ask: null, msg: null, busy: false};

function drawSetsDir(box, st) {
  if (!box) return;
  clear(box);
  const sd = st.sets_dir || {path: "", available: true, default: true};
  const redraw = () => drawSetsDir(document.getElementById("settings-sets-dir"), S.state);
  put(box,
    el("h2", {}, t("setsdir.title")),
    el("p", {}, el("span", {class: "mono path", id: "sets-dir-path"}, sd.path),
       sd.default ? el("span", {class: "hint"}, " ", t("setsdir.is_default")) : null),
    sd.available ? null : el("p", {class: "message error", id: "sets-dir-gone"}, t("setsdir.missing")),
    setsDirPart(st, redraw, true),
    el("p", {class: "hint"}, t("setsdir.hint")));
}

// An earlier answer about the folder is not shown again when the area is drawn anew.
export function forgetSetsDirMessage() {
  if (!DIR.busy) DIR.msg = null;
}

// Choose folder… with its question (Move my sets there / Use this folder as it is / Cancel) and the answer.
// full: also Open folder and Use the default folder (the Settings card). redraw() draws the part again.
export function setsDirPart(st, redraw, full) {
  const sd = st.sets_dir || {path: "", available: true, default: true};
  const say = (text, kind, left) => {
    DIR.msg = text ? {text, kind, left: left || []} : null;
    redraw();
  };
  // The page never changes the folder under the editor's unsaved changes.
  const blocked = () => {
    if (!hasUnsaved()) return false;
    DIR.ask = null;
    say(note("setsdir.unsaved"), "error");
    return true;
  };
  const choose = async () => {
    if (blocked()) return;
    DIR.msg = null;
    const r = await post("/api/sets_dir/choose", {});
    if (!r.ok) return say(failed(r.data), "error");
    if (r.data.chosen) {
      DIR.ask = {path: r.data.path};
      redraw();
    }
  };
  const change = async (mode) => {
    if (blocked() || !DIR.ask) return;
    const ask = DIR.ask;
    DIR.busy = true;
    DIR.msg = null;
    redraw();
    const r = ask.def ? await post("/api/sets_dir/default", {mode})
      : await post("/api/sets_dir/set", {path: ask.path, mode});
    DIR.busy = false;
    DIR.ask = null;
    if (!r.ok) return say(failed(r.data), "error");
    closeEditor();  // the set it had open belongs to the old folder
    S.folder = "";  // the console opens the new folder at its top
    await S.refresh();
    const left = r.data.left || [];
    say(note(mode === "move" ? "setsdir.moved" : "setsdir.changed", {n: r.data.moved || 0}), left.length ? "info" : "ok", left);
  };
  const ask = DIR.ask;
  const question = !ask ? null : el("div", {class: "field ask", id: "sets-dir-question"},
    el("p", {}, ask.def ? t("setsdir.ask_default") : t("setsdir.ask"),
       ask.def ? null : el("span", {class: "mono path"}, " ", ask.path)),
    DIR.busy ? el("p", {class: "status-line busy", id: "sets-dir-busy"}, t("setsdir.busy")) : el("div", {class: "row"},
      sd.available ? el("button", {class: "primary", id: "sets-dir-move", onclick: () => change("move")}, t("setsdir.move")) : null,
      el("button", {id: "sets-dir-use", onclick: () => change("use")}, t("setsdir.use")),
      el("button", {id: "sets-dir-cancel", onclick: () => { DIR.ask = null; redraw(); }}, t("btn.cancel"))),
    el("p", {class: "hint"}, sd.available ? t("setsdir.ask_hint") : t("setsdir.ask_hint_missing")));
  const msg = DIR.msg;
  const answer = !msg ? null : el("div", {id: "sets-dir-message"},
    el("p", {class: `message ${msg.kind}`, role: msg.kind === "error" ? "alert" : "status"}, noteText(msg.text)),
    msg.left.length ? el("div", {class: "in-file"}, el("p", {class: "hint"}, t("setsdir.left")),
                         el("ul", {}, msg.left.map((line) => el("li", {class: "mono"}, line)))) : null);
  return el("div", {class: "sets-dir-part"},
    el("div", {class: "row"},
      el("button", {id: "sets-dir-choose", disabled: DIR.busy, onclick: choose}, t("setsdir.choose")),
      full ? el("button", {id: "sets-dir-open", disabled: !sd.available, onclick: async () => {
        const r = await post("/api/sets_dir/open", {});
        if (!r.ok) say(failed(r.data), "error");
      }}, t("setsdir.open")) : null,
      full && !sd.default ? el("button", {id: "sets-dir-default", disabled: DIR.busy, onclick: () => {
        if (blocked()) return;
        DIR.ask = {def: true};
        DIR.msg = null;
        redraw();
      }}, t("setsdir.use_default")) : null),
    question, answer);
}

// ---- tunnel ----------------------------------------------------------------------------------------------------

function drawTunnel(box, st) {
  clear(box);
  const draft = G.tunnel || {tunnel: st.settings.tunnel, public_url: st.settings.public_url || "",
                             public_port: st.settings.public_port ?? 8000};
  const url = el("input", {type: "url", id: "public-url", placeholder: "https://ars.example.org", value: draft.public_url,
                           disabled: draft.tunnel !== "public_url"});
  url.addEventListener("input", () => {
    draft.public_url = url.value;
    G.tunnel = draft;
  });
  const port = el("input", {type: "number", id: "public-port", min: 1024, max: 65535, step: 1, value: draft.public_port,
                            disabled: draft.tunnel !== "public_url"});
  port.addEventListener("input", () => {
    draft.public_port = port.value;
    G.tunnel = draft;
  });
  const choose = el("button", {type: "button", id: "tunnel-config-choose", disabled: draft.tunnel !== "named"}, t("settings.tunnel_config_choose"));
  choose.addEventListener("click", async () => {
    choose.disabled = true;
    G.tunnel = draft;
    const r = await post("/api/settings/tunnel-config/choose", {});
    if (!r.ok) slotSay("tunnel-message", errorText(r.data), "error");
    else slotSay("tunnel-message", "", "");
    await S.refresh();
    const now = document.getElementById("tunnel-config-choose");
    if (now) now.disabled = draft.tunnel !== "named";
  });
  const doImport = async (token, replace) => {
    const r = token === undefined
      ? await post("/api/settings/tunnel-config/import", {})
      : await post("/api/settings/tunnel-config/import/replace", {token, replace});
    G.replace = null;
    let message = null;
    if (!r.ok) message = {text: errorText(r.data), kind: "error"};
    else if (r.data.replace) G.replace = {names: r.data.replace, token: r.data.token};
    else if (r.data.imported) {
      G.tunnel = null;
      message = {text: t("settings.tunnel_imported", {file: r.data.path.split(/[\\/]/).pop()}), kind: "ok"};
    }
    await S.refresh();
    drawTunnel(document.getElementById("settings-tunnel"), S.state);
    slotSay("tunnel-message", message ? message.text : "", message ? message.kind : "");
  };
  const importBtn = el("button", {type: "button", id: "tunnel-config-import", disabled: draft.tunnel !== "named"}, t("settings.tunnel_import"));
  importBtn.addEventListener("click", async () => {
    importBtn.disabled = choose.disabled = true;
    G.tunnel = draft;
    G.replace = null;
    await doImport();
  });
  const question = !G.replace ? null : el("div", {class: "field", id: "tunnel-import-replace"},
    el("p", {}, t("settings.tunnel_import_replace", {files: G.replace.names.join(t("settings.and"))})),
    el("div", {class: "row"},
      el("button", {type: "button", id: "tunnel-import-replace-yes", onclick: async (e) => {
        e.target.disabled = true;
        await doImport(G.replace.token, true);
      }}, t("settings.tunnel_import_replace_yes")),
      el("button", {type: "button", id: "tunnel-import-replace-no", onclick: async (e) => {
        e.target.disabled = true;
        await doImport(G.replace.token, false);
      }}, t("settings.tunnel_import_replace_no"))));
  const radio = (value, label, hint) => {
    const input = el("input", {type: "radio", name: "tunnel", value, checked: draft.tunnel === value, "data-tunnel": value});
    input.addEventListener("change", () => {
      draft.tunnel = value;
      G.tunnel = draft;
      url.disabled = port.disabled = value !== "public_url";
      choose.disabled = importBtn.disabled = value !== "named";
      // A Replace question belongs to the named tunnel; another choice drops it (the server forgets it on save).
      if (value !== "named" && G.replace) {
        G.replace = null;
        document.getElementById("tunnel-import-replace")?.remove();
      }
    });
    return el("label", {class: "radio"}, input, el("span", {}, el("strong", {}, label), el("span", {class: "hint"}, hint)));
  };
  const chosen = st.settings.tunnel_config || "";
  const check = st.tunnel_check || {};
  const checkLine = !chosen ? null : (check.ok
    ? el("p", {class: "message ok", id: "tunnel-config-check"}, t("settings.tunnel_config_ok", {url: check.url, port: check.port}))
    : el("p", {class: "message error", id: "tunnel-config-check"}, t("settings.tunnel_config_error"), " ",
         el("span", {class: "mono"}, check.error || "")));
  put(box, 
    el("h2", {}, t("settings.tunnel_title")),
    el("p", {class: "hint"}, t("settings.tunnel_intro")),
    el("form", {class: "stack", novalidate: true, onsubmit: async (e) => {
      e.preventDefault();
      const body = {tunnel: draft.tunnel, public_url: draft.public_url.trim()};
      if (draft.tunnel === "public_url") body.public_port = parseInt(draft.public_port, 10);
      const r = await post("/api/settings", body);
      if (!r.ok) return slotSay("tunnel-message", errorText(r.data), "error");
      G.tunnel = null;
      await S.refresh();
      slotSay("tunnel-message", t("settings.saved"), "ok");
    }},
      radio("quick", t("settings.tunnel_quick"), t("settings.tunnel_quick_hint")),
      radio("named", t("settings.tunnel_named"), t("settings.tunnel_named_hint")),
      el("div", {class: "field"},
        el("span", {class: "field-label"}, t("settings.tunnel_config")),
        el("div", {class: "row"},
          el("span", {class: "mono", id: "tunnel-config-path"}, chosen || t("settings.tunnel_config_none")), choose, importBtn),
        el("p", {class: "hint"}, t("settings.tunnel_import_hint")),
        question,
        checkLine),
      radio("public_url", t("settings.tunnel_public"), t("settings.tunnel_public_hint")),
      field(t("settings.public_url"), url),
      field(t("settings.public_port"), port),
      radio("none", t("settings.tunnel_none"), t("settings.tunnel_none_hint")),
      el("div", {class: "row"}, el("button", {class: "primary", type: "submit", id: "tunnel-save"}, t("btn.save")))),
    el("div", {id: "tunnel-message"}));
}

// ---- AI ----------------------------------------------------------------------------------------------------

const API_KINDS = ["anthropic", "openai"];

// What the card shows before the teacher changes it: their saved choice, or the automatic pick.
function fromState(st) {
  const wanted = st.settings.ai ?? null;
  const shown = wanted ?? (st.ai.state === "done" ? st.ai.chosen : null);
  const service = API_KINDS.includes(wanted) ? wanted : (API_KINDS.includes(st.ai.api) ? st.ai.api : "anthropic");
  return {choice: API_KINDS.includes(shown) ? "api" : shown, service,
          ...Object.fromEntries(ENV_FIELDS.map((f) => [f, st.ai_env[f] || ""]))};
}

function statusText(st, name) {
  const ai = st.ai;
  if (ai.state !== "done") return {text: t("settings.ai_checking"), kind: ""};
  const kind = name === "api" ? ai.api : name;
  if (ai.available.includes(kind)) return {text: t("settings.ai_ready"), kind: "ok"};
  if (name === "api" && ai.missing.includes(kind)) return {text: t("settings.ai_not_set"), kind: ""};
  if (ai.missing.includes(kind)) return {text: t("settings.ai_not_found"), kind: ""};
  return {text: t("settings.ai_failed", {why: ai.details[kind] || ""}), kind: "bad"};
}

// The "chosen but not ready" line, shared with the AI area.
export function notReady(st) {
  const wanted = st.settings.ai;
  return st.ai.state === "done" && wanted && wanted !== "none" && st.ai.picked === "none" ? wanted : null;
}

function drawAi(box, st) {
  clear(box);
  const draft = G.ai || fromState(st);
  const auto = !G.ai && (st.settings.ai ?? null) === null;
  const change = (patch) => {
    Object.assign(draft, patch);
    G.aiMsg = null;
    G.ai = draft;
    drawAi(box, st);
  };
  const radio = (value, label, hint) => {
    const input = el("input", {type: "radio", name: "ai", value, checked: draft.choice === value, "data-ai": value});
    input.addEventListener("change", () => change({choice: value}));
    const status = value === "none" ? null : statusText(st, value);
    return el("label", {class: "radio"}, input, el("span", {},
      el("strong", {}, label, auto && draft.choice === value ? el("span", {class: "auto"}, S.lang === "zh-TW" ? "" : " ", t("settings.ai_auto")) : null),
      status ? el("span", {class: `ai-status ${status.kind}`, "data-ai-status": value}, status.text) : null,
      hint ? el("span", {class: "hint"}, hint) : null));
  };
  const missingNote = notReady(st);
  put(box,
    el("h2", {}, t("settings.ai_title")),
    el("p", {class: "hint"}, t("settings.ai_intro")),
    missingNote ? el("p", {class: "message error", id: "settings-ai-not-ready"}, t("ai.not_ready", {name: aiName(missingNote)})) : null,
    el("form", {class: "stack", onsubmit: (e) => { e.preventDefault(); saveAi(draft); }},
      radio("claude", t("settings.ai_claude")),
      radio("antigravity", t("settings.ai_antigravity")),
      radio("codex", t("settings.ai_codex")),
      radio("api", t("settings.ai_api")),
      draft.choice === "api" ? apiPart(draft, st, change) : null,
      radio("none", t("settings.ai_none"), t("settings.ai_none_hint")),
      el("div", {class: "row"},
        el("button", {class: "primary", type: "submit", id: "ai-save", disabled: !draft.choice}, t("btn.save")),
        el("button", {type: "button", id: "settings-ai-check", disabled: st.ai.state !== "done", onclick: async () => {
          const r = await post("/api/ai/check");
          if (!r.ok) aiSay(errorText(r.data), "error");
          await S.refresh();
        }}, t("ai.check_again")),
        el("button", {type: "button", id: "settings-ai-help", onclick: toggleHelp}, t("ai.how_to_add")))),
    el("div", {id: "ai-settings-message"}));
  aiSay(G.aiMsg?.text, G.aiMsg?.kind);
}

// The card's message is kept so it stays when the card is drawn again (e.g. when a check ends).
function aiSay(text, kind) {
  G.aiMsg = text ? {text, kind} : null;
  slotSay("ai-settings-message", text, kind);
}

function apiPart(draft, st, change) {
  const input = (name, attrs) => {
    const node = el("input", {type: "text", "data-env": name, value: draft[name] || "", ...(attrs || {})});
    node.addEventListener("input", () => {
      draft[name] = node.value;
      G.ai = draft;
    });
    return node;
  };
  const key = el("input", {type: "password", "data-env": "api_key", autocomplete: "off", value: G.key,
                           placeholder: st.ai_env.key_set ? t("settings.key_saved") : ""});
  key.addEventListener("input", () => {
    G.key = key.value;
    G.ai = draft;
  });
  const service = (value, label) => {
    const node = el("input", {type: "radio", name: "ai-service", value, checked: draft.service === value, "data-service": value});
    node.addEventListener("change", () => change({service: value}));
    return el("label", {class: "radio inline"}, node, el("span", {}, label));
  };
  const openai = draft.service === "openai";
  return el("div", {class: "api-part", id: "ai-api"},
    el("div", {class: "row", role: "radiogroup", "aria-label": t("settings.ai_service")},
      el("span", {class: "field-label"}, t("settings.ai_service")),
      service("anthropic", t("settings.ai_service_anthropic")),
      service("openai", t("settings.ai_service_openai"))),
    el("div", {class: "grid2"},
      openai ? field(t("settings.base_url"), input("base_url", {placeholder: "https://api.openai.com/v1"}), t("settings.base_url_hint")) : null,
      field(t("settings.api_key"), key, st.ai_env.key_set ? t("settings.key_saved_hint") : t("settings.api_key_hint")),
      field(t("settings.model"), input("model"), openai ? t("settings.model_hint") : t("settings.sort_model_hint")),
      field(t("settings.sort_model"), input("sort_model"), t("settings.sort_model_hint")),
      field(t("settings.timeout"), input("timeout", {inputmode: "numeric", placeholder: "60"}), t("settings.timeout_hint")),
      openai ? field(t("settings.reasoning"), input("reasoning_effort", {placeholder: "low"}), t("settings.reasoning_hint")) : null),
    st.ai_env.key_set ? el("div", {class: "row"}, el("button", {type: "button", id: "env-remove-key", onclick: async () => {
      const r = await post("/api/settings/ai-env", {api_key: ""});
      if (!r.ok) return aiSay(errorText(r.data), "error");
      G.key = "";
      await post("/api/ai/check");
      await S.refresh();
      aiSay(t("settings.key_removed"), "ok");
    }}, t("settings.remove_key"))) : null);
}

async function saveAi(draft) {
  const fail = (r) => aiSay(errorText(r.data), "error");
  let done = t("settings.saved");
  if (draft.choice === "api") {
    const openai = draft.service === "openai";
    const body = Object.fromEntries(["model", "sort_model", "timeout"].map((f) => [f, (draft[f] || "").trim()]));
    body.base_url = openai ? (draft.base_url || "").trim() : "";
    if (openai) body.reasoning_effort = (draft.reasoning_effort || "").trim();
    if (G.key.trim()) body.api_key = G.key.trim();
    const r = await post("/api/settings/ai-env", body);
    if (!r.ok) return fail(r);
    const s = await post("/api/settings", {ai: draft.service});
    if (!s.ok) return fail(s);
    await post("/api/ai/check");
    done = t("settings.ai_saved");
  } else {
    const r = await post("/api/settings", {ai: draft.choice});
    if (!r.ok) return fail(r);
  }
  G.ai = null;
  G.key = "";
  await S.refresh();
  aiSay(done, "ok");
}

// ---- other -----------------------------------------------------------------------------------------------------

function drawOther(box, st) {
  clear(box);
  const update = el("input", {type: "checkbox", id: "update-check", checked: st.settings.update_check});
  update.addEventListener("change", async () => {
    const r = await post("/api/settings", {update_check: update.checked});
    if (!r.ok) slotSay("other-message", errorText(r.data), "error");
    await S.refresh();
  });
  put(box, 
    el("h2", {}, t("settings.other_title")),
    el("label", {class: "toggle"}, update, el("span", {}, t("settings.update_check")),
       el("span", {class: "hint"}, t("settings.update_check_hint"))),
    el("div", {class: "row"},
      el("button", {id: "open-data", onclick: async () => {
        const r = await post("/api/open", {what: "data"});
        if (!r.ok) slotSay("other-message", errorText(r.data), "error");
      }}, t("settings.open_data"))),
    el("p", {class: "hint"}, t("settings.data_hint")),
    el("div", {class: "row"},
      el("button", {id: "support-logs", onclick: async () => {
        const r = await post("/api/support/logs");
        if (!r.ok) return slotSay("other-message", errorText(r.data), "error");
        G.logs = r.data.path;
        drawOther(box, st);
      }}, t("settings.support_logs"))),
    el("p", {class: "hint"}, t("settings.support_logs_hint")),
    G.logs ? el("div", {class: "row", id: "support-result"},
      el("span", {id: "support-path"}, t("settings.support_saved", {path: G.logs})),
      el("button", {id: "support-open", onclick: async () => {
        const r = await post("/api/open", {what: "exports"});
        if (!r.ok) slotSay("other-message", errorText(r.data), "error");
      }}, t("settings.support_open"))) : null,
    el("div", {id: "other-message"}));
}

// ---- how to add an AI --------------------------------------------------------------------------------------

function toggleHelp() {
  G.help = !G.help;
  const box = document.getElementById("settings-help");
  if (!box) return;
  box.hidden = !G.help;
  if (G.help) box.scrollIntoView({block: "start"});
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
    el("h3", {}, t("help.codex_title")),
    el("p", {}, t("help.codex_text")),
    el("p", {}, link("https://github.com/openai/codex", t("help.codex_link"))),
    el("h3", {}, t("help.api_title")),
    el("p", {}, t("help.api_text")),
    el("p", {class: "hint"}, t("help.after")),
    el("p", {class: "hint"}, t("ai.skill_line")));
}
