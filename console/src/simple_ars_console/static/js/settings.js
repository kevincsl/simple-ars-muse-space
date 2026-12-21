// The Settings area: how students join (tunnel), the presenter screen, PowerPoint, which AI to use (API settings
// go in .env in the data folder), the update check, the data folder and support logs. Everything is saved by the console in its data folder.
import {S, t, el, clear, put, api, post, errorText, message, field, aiName, note, failed, noteText, hosted} from "./core.js";
import {hasUnsaved, closeEditor} from "./editor.js";
import {btn, icon, pageHeader, section, badge, notice} from "./ui.js";

const ENV_FIELDS = ["base_url", "model", "sort_model", "timeout", "reasoning_effort"];
const G = {sig: "", aiSig: "", dirSig: "", checkSig: "", tunnel: null, edits: 0, presenter: null, replace: null, ai: null, logs: null, key: "", aiMsg: null, help: false,
           pp: null, ppBusy: "", ppMsg: null, ppRestart: false};
// The PowerPoint add-in's page (powerpoint.py's HOME_URL); its Mac part has the steps for a Mac.
const POWERPOINT_HOME = "https://samsonchen.github.io/simple-ars/powerpoint/";
// The user manual's section on getting a Pinggy Pro access token, in the console's language.
const PINGGY_GUIDE = {en: "https://github.com/samsonchen/simple-ars/blob/main/docs/user-manual.md#pinggy-pro",
                      "zh-TW": "https://github.com/samsonchen/simple-ars/blob/main/docs/user-manual.zh-TW.md#pinggy-pro"};

export function build(main, st) {
  G.sig = G.aiSig = G.dirSig = G.presenterSig = "";
  forgetSetsDirMessage();
  // Each section's controls are drawn into its body slot; the titles are drawn here (again for a new language).
  const slot = (id) => el("div", {class: "settings-slot", "data-slot": id});
  const help = el("div", {class: "settings-help", id: "settings-help", hidden: !G.help});
  put(main,
    pageHeader(t("tab.settings"), t(hosted ? "page.settings_hosted" : "page.settings")),
    el("div", {class: "sections settings"},
      // hosted mode: the app owns the VM's folders, ports, AI and updates; only what means something there is shown
      hosted ? null : section({id: "settings-sets-dir"}, t("setsdir.title"), t("setsdir.hint"), slot("sets-dir")),
      section({id: "settings-tunnel"}, t("settings.tunnel_title"), t("settings.tunnel_intro"), slot("tunnel")),
      section({id: "settings-presenter"}, t("settings.presenter_title"),
              t(hosted ? "settings.presenter_intro_hosted" : "settings.presenter_intro"), slot("presenter")),
      hosted ? null : section({id: "settings-powerpoint", hidden: !shownPowerPoint()}, t("settings.powerpoint_title"),
                              t("settings.powerpoint_intro"), slot("powerpoint")),
      section({id: "settings-ai"}, t("settings.ai_title"), t("settings.ai_intro"), slot("ai"), help),
      hosted ? null : section({id: "settings-other"}, t("settings.other_title"), t("settings.other_desc"), slot("other"))));
  drawHelp(help);
  update(main, st, true);
  if (!hosted) {  // PowerPoint is on the console's own computer
    drawPowerPoint();
    loadPowerPoint();
  }
}

// Forms the teacher is changing are drawn again only when the whole area is built (new language).
export function update(main, st, all) {
  const dirSig = JSON.stringify([st.sets_dir, S.lang]);
  if (dirSig !== G.dirSig || all) {
    G.dirSig = dirSig;
    drawSetsDir(bodyOf("sets-dir"), st);
  }
  // The AI card is drawn again when what was found changes, keeping what the teacher typed (G.ai).
  const aiSig = JSON.stringify([st.ai, st.settings.ai, st.ai_env, S.lang]);
  if (aiSig !== G.aiSig || all) {
    G.aiSig = aiSig;
    drawAi(bodyOf("ai"), st);
  }
  updatePresenter(st, all);
  const sig = JSON.stringify([st.settings, st.versions, st.tunnel_check, st.pinggy_token_set, st.allowed_tunnels,
                              st.warnings, S.lang]);
  if (sig === G.sig && !all) return;
  G.sig = sig;
  // A chosen config file changes what the card shows; an unsaved radio choice in the draft is kept.
  const checkSig = JSON.stringify([st.settings.tunnel_config, st.tunnel_check, st.pinggy_token_set, st.allowed_tunnels,
                                   st.warnings]);
  const checkChanged = checkSig !== G.checkSig;
  G.checkSig = checkSig;
  if (all || !G.tunnel || checkChanged) drawTunnel(bodyOf("tunnel"), st);
  drawOther(bodyOf("other"), st);
}

// The presenter screen's section keeps its draft while the state refreshes; it is drawn again only for a new
// language, a saved change, or the tunnel's port changing.
function updatePresenter(st, all) {
  const sig = JSON.stringify([st.settings.presenter_key, st.settings.engine_port, st.settings.tunnel,
                              st.settings.public_port, st.tunnel_check, S.lang]);
  if (sig === G.presenterSig && !all) return;
  G.presenterSig = sig;
  drawPresenter(bodyOf("presenter"), st);
}

// The slot a section's controls are drawn in (null when Settings is not shown).
function bodyOf(name) {
  return document.querySelector(`#area [data-slot="${name}"]`);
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
  const redraw = () => drawSetsDir(bodyOf("sets-dir"), S.state);
  // The whole path, never cut: two folders whose paths end the same must not look the same. The console's own
  // folder says so in words first, with its path under it.
  const path = el("span", {class: "mono path", id: "sets-dir-path", title: sd.path}, breakablePath(sd.path));
  put(box,
    el("div", {class: `path-line${sd.available ? "" : " gone"}${sd.default ? " is-default" : ""}`},
      icon("folder"),
      sd.default ? el("div", {class: "path-stack"}, el("span", {class: "path-name", id: "sets-dir-default-name"},
                                                        t("setsdir.default_name")), path)
                 : path),
    sd.available ? null : withId(notice("error", t("setsdir.missing")), "sets-dir-gone"),
    setsDirPart(st, redraw, true));
}

// A path that may wrap only after a separator (never inside a folder name, not even at a space in it).
function breakablePath(path) {
  const parts = String(path || "").split(/(?<=[\\/])/);
  return parts.flatMap((part, i) => {
    const span = el("span", {class: "path-part"}, part);
    return i ? [el("wbr"), span] : [span];
  });
}

function withId(node, id) {
  node.id = id;
  return node;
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
  const question = !ask ? null : el("div", {class: "ask-box", id: "sets-dir-question"},
    el("p", {class: "strong"}, ask.def ? t("setsdir.ask_default") : t("setsdir.ask")),
    ask.def ? null : el("p", {class: "mono path"}, ask.path),
    DIR.busy ? el("p", {class: "status-line busy", id: "sets-dir-busy"}, t("setsdir.busy")) : el("div", {class: "actions"},
      sd.available ? btn(t("setsdir.move"), {class: "primary", id: "sets-dir-move", onclick: () => change("move")}) : null,
      btn(t("setsdir.use"), {id: "sets-dir-use", onclick: () => change("use")}),
      btn(t("btn.cancel"), {class: "ghost", id: "sets-dir-cancel", onclick: () => { DIR.ask = null; redraw(); }})),
    el("p", {class: "hint"}, sd.available ? t("setsdir.ask_hint") : t("setsdir.ask_hint_missing")));
  const msg = DIR.msg;
  const answer = !msg ? null : el("div", {class: "dir-answer", id: "sets-dir-message"},
    el("p", {class: `message ${msg.kind}`, role: msg.kind === "error" ? "alert" : "status"}, noteText(msg.text)),
    msg.left.length ? el("div", {class: "in-file"}, el("p", {class: "hint"}, t("setsdir.left")),
                         el("ul", {}, msg.left.map((line) => el("li", {class: "mono"}, line)))) : null);
  return el("div", {class: "sets-dir-part"},
    el("div", {class: "actions"},
      btn(t("setsdir.choose"), {icon: "folder", id: "sets-dir-choose", disabled: DIR.busy, onclick: choose}),
      full ? btn(t("setsdir.open"), {icon: "external", id: "sets-dir-open", class: "ghost", disabled: !sd.available, onclick: async () => {
        const r = await post("/api/sets_dir/open", {});
        if (!r.ok) say(failed(r.data), "error");
      }}) : null,
      full && !sd.default ? btn(t("setsdir.use_default"), {icon: "refresh", id: "sets-dir-default", class: "ghost", disabled: DIR.busy, onclick: () => {
        if (blocked()) return;
        DIR.ask = {def: true};
        DIR.msg = null;
        redraw();
      }}) : null),
    question, answer);
}

// ---- tunnel ----------------------------------------------------------------------------------------------------

// A redraw keeps the focused field, what is typed in it and where the cursor is.
function drawTunnel(box, st) {
  if (!box) return;
  const focus = document.activeElement;
  const kept = focus && box.contains(focus) && focus.id ? {id: focus.id, from: focus.selectionStart, to: focus.selectionEnd} : null;
  drawTunnelNow(box, st);
  const back = kept && document.getElementById(kept.id);
  if (back && !back.disabled) {
    back.focus();
    try {
      if (kept.from !== null) back.setSelectionRange(kept.from, kept.to);
    } catch { /* number fields have no selection */ }
  }
}

function drawTunnelNow(box, st) {
  clear(box);
  const draft = G.tunnel || {tunnel: st.settings.tunnel, public_url: st.settings.public_url || "",
                             public_port: st.settings.public_port ?? 8000};
  const url = el("input", {type: "url", id: "public-url", placeholder: "https://ars.example.org", value: draft.public_url,
                           disabled: draft.tunnel !== "public_url"});
  // Save is on once something in the section changed (the draft G.tunnel exists), with "Saved." next to it after.
  const save = btn(t("btn.save"), {class: "primary", type: "submit", id: "tunnel-save", disabled: !G.tunnel});
  // Cancel puts the section back as saved; on, like Save, once something changed.
  const cancel = btn(t("btn.cancel"), {class: "ghost", id: "tunnel-cancel", disabled: !G.tunnel, onclick: () => {
    G.tunnel = null;
    G.replace = null;
    drawTunnel(bodyOf("tunnel"), S.state);
    slotSay("tunnel-message", "", "");
    document.getElementById("tunnel-cancel")?.focus();
  }});
  // What the teacher changes always goes into the section's one draft (G.tunnel once it exists), even when an
  // answer to an earlier action draws the section again first; G.edits counts the changes.
  const touched = () => {
    G.tunnel = G.tunnel || draft;
    G.edits++;
    save.disabled = cancel.disabled = false;
    const msg = document.querySelector("#tunnel-message .message.ok");
    if (msg) msg.remove();
  };
  url.addEventListener("input", () => {
    (G.tunnel || draft).public_url = url.value;
    touched();
  });
  const port = el("input", {type: "number", id: "public-port", min: 1024, max: 65535, step: 1, value: draft.public_port,
                            disabled: draft.tunnel !== "public_url"});
  port.addEventListener("input", () => {
    (G.tunnel || draft).public_port = port.value;
    touched();
  });
  // The Pinggy Pro token is masked like the AI key and never sent back by the console: a saved one only shows as
  // "saved"; what is typed replaces it on Save.
  const token = el("input", {type: "password", id: "pinggy-token", autocomplete: "off", spellcheck: "false",
                             value: draft.pinggy_token || "", disabled: draft.tunnel !== "pinggy-pro",
                             placeholder: st.pinggy_token_set ? t("settings.pinggy_token_placeholder") : ""});
  token.addEventListener("input", () => {
    (G.tunnel || draft).pinggy_token = token.value;
    touched();
  });
  const guide = el("a", {href: PINGGY_GUIDE[S.lang] || PINGGY_GUIDE.en, target: "_blank", rel: "noopener",
                         id: "pinggy-guide"}, t("settings.pinggy_guide"), icon("external", 14));
  const removeToken = !st.pinggy_token_set ? null : btn(t("settings.pinggy_remove"), {
    icon: "trash", class: "ghost danger small", id: "pinggy-token-remove", type: "button", onclick: async () => {
      const r = await post("/api/settings", {pinggy_token: ""});
      if (!r.ok) return slotSay("tunnel-message", errorText(r.data), "error");
      await S.refresh();
      drawTunnel(bodyOf("tunnel"), S.state);
      slotSay("tunnel-message", t("settings.pinggy_removed"), "ok");
    }});
  const choose = btn(t("settings.tunnel_config_choose"), {icon: "file", id: "tunnel-config-choose", disabled: draft.tunnel !== "named"});
  choose.addEventListener("click", async () => {
    choose.disabled = true;
    G.tunnel = G.tunnel || draft;
    const r = await post("/api/settings/tunnel-config/choose", {});
    if (!r.ok) slotSay("tunnel-message", errorText(r.data), "error");
    else slotSay("tunnel-message", "", "");
    await S.refresh();
    const now = document.getElementById("tunnel-config-choose");
    if (now) now.disabled = draft.tunnel !== "named";
  });
  const doImport = async (token, replace) => {
    const edits = G.edits;
    const r = token === undefined
      ? await post("/api/settings/tunnel-config/import", {})
      : await post("/api/settings/tunnel-config/import/replace", {token, replace});
    G.replace = null;
    let message = null;
    if (!r.ok) message = {text: errorText(r.data), kind: "error"};
    else if (r.data.replace) G.replace = {names: r.data.replace, token: r.data.token};
    else if (r.data.imported) {
      if (G.edits === edits) G.tunnel = null;  // typed in the meantime: keep what was typed
      message = {text: t("settings.tunnel_imported", {file: r.data.path.split(/[\\/]/).pop()}), kind: "ok"};
    }
    await S.refresh();
    drawTunnel(bodyOf("tunnel"), S.state);
    slotSay("tunnel-message", message ? message.text : "", message ? message.kind : "");
  };
  const importBtn = btn(t("settings.tunnel_import"), {icon: "upload", id: "tunnel-config-import", disabled: draft.tunnel !== "named"});
  importBtn.addEventListener("click", async () => {
    importBtn.disabled = choose.disabled = true;
    G.tunnel = G.tunnel || draft;
    G.replace = null;
    await doImport();
  });
  const question = !G.replace ? null : el("div", {class: "ask-box warn", id: "tunnel-import-replace", role: "group"},
    el("p", {class: "strong"}, t("settings.tunnel_import_replace", {files: G.replace.names.join(t("settings.and"))})),
    el("div", {class: "actions"},
      btn(t("settings.tunnel_import_replace_yes"), {class: "danger solid small", id: "tunnel-import-replace-yes", onclick: async (e) => {
        e.currentTarget.disabled = true;
        await doImport(G.replace.token, true);
      }}),
      btn(t("settings.tunnel_import_replace_no"), {class: "small", id: "tunnel-import-replace-no", onclick: async (e) => {
        e.currentTarget.disabled = true;
        await doImport(G.replace.token, false);
      }})));
  const radio = (value, label, hint, iconName, ...body) => {
    const input = el("input", {type: "radio", name: "tunnel", value, checked: draft.tunnel === value, "data-tunnel": value});
    input.addEventListener("change", () => {
      (G.tunnel || draft).tunnel = value;
      touched();
      url.disabled = port.disabled = value !== "public_url";
      choose.disabled = importBtn.disabled = value !== "named";
      token.disabled = value !== "pinggy-pro";
      // A Replace question belongs to the named tunnel; another choice drops it (the server forgets it on save).
      if (value !== "named" && G.replace) {
        G.replace = null;
        document.getElementById("tunnel-import-replace")?.remove();
      }
    });
    // An agent may allow only some tunnels: the others are not offered (the console refuses them anyway).
    const allowed = st.allowed_tunnels;
    if (allowed && !allowed.includes(value)) return null;
    // hosted mode: the audience's phones are outside the app's VM, which has no address of its own for them
    if (hosted && (value === "public_url" || value === "none")) return null;
    return choiceCard(input, label, hint, iconName, null, body);
  };
  const chosen = st.settings.tunnel_config || "";
  const check = st.tunnel_check || {};
  const checkLine = !chosen ? null : (check.ok
    ? el("p", {class: "message ok", id: "tunnel-config-check"}, t("settings.tunnel_config_ok", {url: check.url, port: check.port}))
    : el("p", {class: "message error", id: "tunnel-config-check"}, t("settings.tunnel_config_error"), " ",
         el("span", {class: "mono"}, check.error || "")));
  // What the console noticed about its settings (a tunnel outside the allowed ones, a .env others can read).
  const warnings = (st.warnings || []).map((w) => notice("warn", el("p", {"data-warning": w.code}, w.message)));
  put(box, ...warnings,
    el("form", {class: "settings-form", novalidate: true, onsubmit: async (e) => {
      e.preventDefault();
      const sent = G.tunnel || draft;
      const edits = G.edits;
      const body = {tunnel: sent.tunnel, public_url: sent.public_url.trim()};
      if (sent.tunnel === "public_url") body.public_port = parseInt(sent.public_port, 10);
      if (sent.tunnel === "pinggy-pro" && (sent.pinggy_token || "").trim()) body.pinggy_token = sent.pinggy_token.trim();
      const r = await post("/api/settings", body);
      if (!r.ok) return slotSay("tunnel-message", errorText(r.data), "error");
      if (G.edits === edits) G.tunnel = null;  // typed while saving: keep that as the new draft
      if (body.pinggy_token) drawTunnel(bodyOf("tunnel"), S.state);  // the typed token goes; "saved" shows
      await S.refresh();
      for (const id of ["tunnel-save", "tunnel-cancel"]) {
        const now = document.getElementById(id);
        if (now && !G.tunnel) now.disabled = true;
      }
      slotSay("tunnel-message", t("settings.saved"), "ok");
    }},
      el("div", {class: "choices", role: "radiogroup", "aria-label": t("settings.tunnel_title")},
        radio("quick", t("settings.tunnel_quick"), t("settings.tunnel_quick_hint"), "cloud"),
        radio("named", t("settings.tunnel_named"), t("settings.tunnel_named_hint"), "link",
          el("div", {class: "field"},
            el("span", {class: "field-label"}, t("settings.tunnel_config")),
            el("div", {class: "path-line"},
              icon("file"), el("span", {class: chosen ? "mono path" : "path-none", id: "tunnel-config-path"},
                               chosen || t("settings.tunnel_config_none"))),
            // hosted mode: no file dialogs on the console's computer; the app sets the config (docs/for-ai-agents.md)
            hosted ? null : el("div", {class: "actions"}, choose, importBtn),
            el("span", {class: "hint"}, t(hosted ? "settings.tunnel_config_hosted" : "settings.tunnel_import_hint"))),
          question,
          checkLine),
        radio("pinggy", t("settings.tunnel_pinggy"), t("settings.tunnel_pinggy_hint"), "cloud"),
        radio("pinggy-pro", t("settings.tunnel_pinggy_pro"), t("settings.tunnel_pinggy_pro_hint"), "key",
          el("div", {class: "field-with-action", id: "pinggy-pro-part"},
            field(t("settings.pinggy_token"), token, t("settings.pinggy_token_hint")),
            st.pinggy_token_set ? el("p", {class: "hint", id: "pinggy-token-saved"}, t("settings.pinggy_token_saved")) : null,
            removeToken),
          el("p", {class: "hint"}, guide)),
        radio("public_url", t("settings.tunnel_public"), t("settings.tunnel_public_hint"), "globe",
          el("div", {class: "address-row"},
            field(t("settings.public_url"), url),
            field(t("settings.public_port"), port))),
        radio("none", t("settings.tunnel_none"), t("settings.tunnel_none_hint"), "wifi")),
      el("div", {class: "section-foot"}, el("div", {id: "tunnel-message", class: "foot-message"}), cancel, save)));
}

// One option of a radio group as a card: the radio, an icon, its name and line, an optional status on the right,
// and the option's own controls directly under it (inside the card, indented to the text).
function choiceCard(input, label, hint, iconName, status, body) {
  const parts = (body || []).filter(Boolean);
  return el("div", {class: "choice"},
    el("label", {class: "radio"}, input,
      el("span", {class: "choice-icon", "aria-hidden": "true"}, iconName ? icon(iconName) : null),
      el("span", {class: "choice-text"}, el("strong", {}, label), hint ? el("span", {class: "hint"}, hint) : null),
      status),
    parts.length ? el("div", {class: "choice-body"}, parts) : null);
}

// ---- presenter screen ------------------------------------------------------------------------------------------

function drawPresenter(box, st) {
  if (!box) return;
  clear(box);
  const draft = G.presenter || {key: st.settings.presenter_key || "", port: st.settings.engine_port ?? 8000};
  const save = btn(t("btn.save"), {class: "primary", type: "submit", id: "presenter-save", disabled: !G.presenter});
  const cancel = btn(t("btn.cancel"), {class: "ghost", id: "presenter-cancel", disabled: !G.presenter, onclick: () => {
    G.presenter = null;
    drawPresenter(bodyOf("presenter"), S.state);
    slotSay("presenter-message", "", "");
    document.getElementById("presenter-cancel")?.focus();
  }});
  const touched = () => {
    G.presenter = draft;
    save.disabled = cancel.disabled = false;
    const msg = document.querySelector("#presenter-message .message.ok");
    if (msg) msg.remove();
  };
  const key = el("input", {type: "password", id: "presenter-key", autocomplete: "off", spellcheck: "false",
                           value: draft.key});
  key.addEventListener("input", () => {
    draft.key = key.value;
    touched();
    syncRandom();
  });
  // The eye inside the field: reads the key as typed; the field keeps focus and the cursor.
  const eye = btn(t("settings.key_show"), {class: "ghost small", type: "button", id: "presenter-key-show", icon: "eye",
    iconOnly: true, "aria-pressed": "false",
    onclick: () => {
      const [a, b] = [key.selectionStart, key.selectionEnd];
      const shown = key.type === "password";
      key.type = shown ? "text" : "password";
      const label = t(shown ? "settings.key_hide" : "settings.key_show");
      eye.setAttribute("aria-label", label);
      eye.title = label;
      eye.setAttribute("aria-pressed", String(shown));
      eye.replaceChildren(icon(shown ? "eye-off" : "eye", 16));
      key.focus();
      try { key.setSelectionRange(a, b); } catch { /* not supported for this type */ }
    }});
  // With a saved key: one button that empties the key in the draft (Save then saves it, like typing an empty key).
  const random = st.settings.presenter_key
    ? btn(t("settings.presenter_random"), { type: "button", id: "presenter-random", onclick: () => {
        key.value = "";
        draft.key = "";
        touched();
        syncRandom();
        save.focus();
      }}) : null;
  const randomRow = random ? el("div", {class: "key-random"}, random) : null;
  function syncRandom() { if (randomRow) randomRow.hidden = !draft.key; }
  syncRandom();
  const port = el("input", {type: "number", id: "presenter-port", min: 1024, max: 65535, step: 1, value: draft.port});
  port.addEventListener("input", () => {
    draft.port = port.value;
    touched();
  });
  // With the two choices that bring their own port, that port is the one used; say which.
  const own = st.settings.tunnel === "public_url" ? t("settings.presenter_port_own", {port: st.settings.public_port})
    : st.settings.tunnel === "named"
      ? (st.tunnel_check?.ok ? t("settings.presenter_port_named", {port: st.tunnel_check.port})
                             : t("settings.presenter_port_named_none")) : null;
  put(box,
    el("form", {class: "settings-form", novalidate: true, onsubmit: async (e) => {
      e.preventDefault();
      const value = parseInt(draft.port, 10);
      // hosted mode: the port is the app's (inside its VM); only the key is the teacher's
      const r = await post("/api/settings", hosted ? {presenter_key: draft.key} : {presenter_key: draft.key, engine_port: value});
      if (!r.ok) return slotSay("presenter-message", errorText(r.data), "error");
      G.presenter = null;
      await S.refresh();
      drawPresenter(bodyOf("presenter"), S.state);
      slotSay("presenter-message", t("settings.saved"), "ok");
    }},
      field(t("settings.presenter_key"), el("span", {class: "key-row"}, key, eye), t("settings.presenter_key_hint")),
      randomRow,
      hosted ? null : field(t("settings.presenter_port"), port, t("settings.presenter_port_hint")),
      own && !hosted ? el("p", {class: "hint", id: "presenter-port-own"}, own) : null,
      el("div", {class: "section-foot"}, el("div", {id: "presenter-message", class: "foot-message"}), cancel, save)));
}

// ---- PowerPoint ------------------------------------------------------------------------------------------------

// Asked once each time Settings is built (not with every state refresh: on Windows it looks for PowerPoint).
async function loadPowerPoint() {
  const r = await api("GET", "/api/powerpoint");
  if (r.ok) G.pp = r.data;
  drawPowerPoint();
}

// Windows and Mac only; on other systems (or before the answer) the section is hidden.
function shownPowerPoint() {
  return Boolean(G.pp) && (G.pp.platform === "windows" || G.pp.platform === "mac");
}

function drawPowerPoint() {
  const box = bodyOf("powerpoint");
  const sec = document.getElementById("settings-powerpoint");
  if (!box || !sec) return;
  sec.hidden = !shownPowerPoint();
  clear(box);
  if (sec.hidden) return;
  const pp = G.pp;
  const linkHint = el("p", {class: "hint", id: "powerpoint-link-hint"},
    t("settings.powerpoint_link_hint", {link: t("class.presenter_remote_link"), tab: t("tab.class")}));
  if (pp.platform === "mac") {
    const href = POWERPOINT_HOME + (S.lang === "zh-TW" ? "zh-tw/#mac" : "#mac");
    put(box,
      el("div", {class: "setting-line"},
        el("p", {class: "hint grow"}, t("settings.powerpoint_mac_hint")),
        el("a", {class: "button", id: "powerpoint-mac", href, target: "_blank", rel: "noopener"},
          icon("external", 16), t("settings.powerpoint_mac"))),
      linkHint);
    return;
  }
  const act = async (what) => {
    G.ppBusy = what;
    G.ppMsg = null;
    drawPowerPoint();
    const r = await post(`/api/powerpoint/${what}`, {});
    G.ppBusy = "";
    if (r.ok) {
      G.pp = r.data;
      G.ppRestart = Boolean(r.data.running);
      G.ppMsg = {text: note(what === "add" ? "settings.powerpoint_done_add" : "settings.powerpoint_done_remove"), kind: "ok"};
    } else {
      G.ppRestart = false;
      G.ppMsg = {text: failed(r.data), kind: "error"};
    }
    drawPowerPoint();
  };
  const busy = (what) => G.ppBusy === what ? " busy" : "";
  const msg = el("div", {id: "powerpoint-message", class: "settings-message"});
  put(box,
    el("div", {class: "setting-line"},
      badge(t(pp.added ? "settings.powerpoint_added" : "settings.powerpoint_not_added"), pp.added ? "success" : "",
            {id: "powerpoint-status"})),
    el("div", {class: "actions"},
      btn(t("settings.powerpoint_add"), {class: (pp.added ? "" : "primary") + busy("add"), id: "powerpoint-add",
                                          disabled: Boolean(G.ppBusy), onclick: () => act("add")}),
      btn(t("settings.powerpoint_remove"), {class: busy("remove").trim() || null, id: "powerpoint-remove",
                                            disabled: Boolean(G.ppBusy) || !pp.added, onclick: () => act("remove")})),
    G.ppRestart && pp.running ? withId(notice("warn", t("settings.powerpoint_restart")), "powerpoint-restart") : null,
    msg,
    linkHint);
  if (G.ppMsg) message(msg, G.ppMsg.text, G.ppMsg.kind);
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
  if (!box) return;
  clear(box);
  if (hosted) return drawHostedAi(box, st);
  const draft = G.ai || fromState(st);
  const auto = !G.ai && (st.settings.ai ?? null) === null;
  const change = (patch) => {
    Object.assign(draft, patch);
    G.aiMsg = null;
    G.ai = draft;
    drawAi(box, st);
  };
  const radio = (value, label, hint, ...body) => {
    const input = el("input", {type: "radio", name: "ai", value, checked: draft.choice === value, "data-ai": value});
    input.addEventListener("change", () => change({choice: value}));
    const status = value === "none" ? null : statusText(st, value);
    // A short status is a badge on the right; a reason why it is not ready is a line under the name.
    const statusNode = !status ? null : status.kind === "bad"
      ? el("span", {class: "ai-status bad", "data-ai-status": value}, status.text)
      : badge(status.text, status.kind === "ok" ? "success" : "", {class: "ai-status", "data-ai-status": value});
    // The line under the name: "Recommended", "Chosen automatically", the option's own hint, joined by " · ".
    const lines = [value === "claude" ? t("settings.ai_recommended") : null,
                   auto && draft.choice === value ? t("settings.ai_auto_line") : null, hint].filter(Boolean);
    const card = choiceCard(input, label, lines.join(" · "), null, status && status.kind !== "bad" ? statusNode : null, body);
    if (status && status.kind === "bad") card.querySelector(".choice-text").append(statusNode);
    return card;
  };
  const missingNote = notReady(st);
  const checking = st.ai.state !== "done";
  put(box,
    missingNote ? withId(notice("error", t("ai.not_ready", {name: aiName(missingNote)})), "settings-ai-not-ready") : null,
    el("form", {class: "settings-form", onsubmit: (e) => { e.preventDefault(); saveAi(draft); }},
      el("div", {class: "choices", role: "radiogroup", "aria-label": t("settings.ai_title")},
        radio("claude", aiName("claude")),
        radio("antigravity", t("settings.ai_antigravity")),
        radio("codex", t("settings.ai_codex")),
        radio("api", t("settings.ai_api"), null, draft.choice === "api" ? apiPart(draft, st, change) : null),
        radio("none", t("settings.ai_none"), t("settings.ai_none_hint"))),
      el("div", {class: "section-foot split"},
        btn(t("ai.check_again"), {icon: "refresh", id: "settings-ai-check", class: `ghost${checking ? " spinning" : ""}`,
                                  disabled: checking, onclick: async () => {
          const r = await post("/api/ai/check");
          if (!r.ok) aiSay(errorText(r.data), "error");
          await S.refresh();
        }}),
        btn(t("ai.how_to_add"), {icon: "info", id: "settings-ai-help", class: "ghost", "aria-expanded": String(G.help),
                                 "aria-controls": "settings-help", onclick: toggleHelp}),
        el("div", {id: "ai-settings-message", class: "foot-message grow"}),
        btn(t("btn.cancel"), {class: "ghost", id: "ai-cancel", disabled: !G.ai, onclick: () => {
          G.ai = null;
          G.key = "";
          G.aiMsg = null;
          drawAi(box, S.state);
          document.getElementById("ai-cancel")?.focus();
        }}),
        btn(t("btn.save"), {class: "primary", type: "submit", id: "ai-save", disabled: !draft.choice || !G.ai}))));
  aiSay(G.aiMsg?.text, G.aiMsg?.kind);
}

// Hosted mode: the app provides the AI (its own service, seeded into the console), so the section only says which
// one is used and whether it works; there is nothing for the teacher to choose, check or set up.
function drawHostedAi(box, st) {
  const checking = st.ai.state !== "done";
  const picked = st.ai.picked || "none";
  const status = checking || picked === "none" ? null : statusText(st, picked);
  // "No AI" chosen by the app is not a problem; an AI that was asked for and doesn't work is
  const bad = !checking && st.settings.ai !== "none"
    && (picked === "none" || Boolean(notReady(st)) || Boolean(status && status.kind === "bad"));
  put(box,
    el("div", {class: "setting-line", id: "settings-ai-hosted"},
      el("p", {class: "grow"}, el("span", {class: "strong"}, checking ? t("class.ai_checking") : aiName(picked)),
         el("span", {class: "hint"}, " · " + t("settings.ai_hosted"))),
      status && !bad ? badge(status.text, status.kind === "ok" ? "success" : "", {class: "ai-status"}) : null),
    bad ? withId(notice("error", t("settings.ai_hosted_bad")), "settings-ai-hosted-bad") : null);
}

// Something in the AI section was typed: Save is on, an earlier "Saved." goes.
function aiTouched(draft) {
  G.ai = draft;
  const save = document.getElementById("ai-save");
  if (save) save.disabled = !draft.choice;
  const cancel = document.getElementById("ai-cancel");
  if (cancel) cancel.disabled = false;
  if (G.aiMsg?.kind === "ok") aiSay(null);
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
      aiTouched(draft);
    });
    return node;
  };
  const key = el("input", {type: "password", "data-env": "api_key", autocomplete: "off", value: G.key,
                           placeholder: st.ai_env.key_set ? t("settings.key_saved") : ""});
  key.addEventListener("input", () => {
    G.key = key.value;
    aiTouched(draft);
  });
  const service = (value, label) => {
    const node = el("input", {type: "radio", name: "ai-service", value, checked: draft.service === value, "data-service": value});
    node.addEventListener("change", () => change({service: value}));
    return el("label", {class: "segment"}, node, el("span", {}, label));
  };
  const openai = draft.service === "openai";
  return el("div", {class: "api-part", id: "ai-api"},
    el("div", {class: "field"},
      el("span", {class: "field-label", id: "ai-service-label"}, t("settings.ai_service")),
      el("div", {class: "segments", role: "radiogroup", "aria-labelledby": "ai-service-label"},
        service("anthropic", t("settings.ai_service_anthropic")),
        service("openai", t("settings.ai_service_openai")))),
    openai ? field(t("settings.base_url"), input("base_url", {placeholder: "https://api.openai.com/v1"}), t("settings.base_url_hint")) : null,
    el("div", {class: "field-with-action"},
      field(t("settings.api_key"), key, st.ai_env.key_set ? t("settings.key_saved_hint") : t("settings.api_key_hint")),
      st.ai_env.key_set ? btn(t("settings.remove_key"), {icon: "trash", class: "ghost danger small", id: "env-remove-key", onclick: async () => {
        const r = await post("/api/settings/ai-env", {api_key: ""});
        if (!r.ok) return aiSay(errorText(r.data), "error");
        G.key = "";
        await post("/api/ai/check");
        await S.refresh();
        aiSay(t("settings.key_removed"), "ok");
      }}) : null),
    el("div", {class: "field-pair"},
      field(t("settings.model"), input("model"), openai ? t("settings.model_hint") : t("settings.sort_model_hint")),
      field(t("settings.sort_model"), input("sort_model"), t("settings.sort_model_hint"))),
    el("div", {class: "field-pair"},
      field(t("settings.timeout"), input("timeout", {inputmode: "numeric", placeholder: "60"}), t("settings.timeout_hint")),
      openai ? field(t("settings.reasoning"), input("reasoning_effort", {placeholder: "low"}), t("settings.reasoning_hint")) : el("span")));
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
  for (const id of ["ai-save", "ai-cancel"]) {
    const now = document.getElementById(id);
    if (now) now.disabled = true;
  }
  aiSay(done, "ok");
}

// ---- other -----------------------------------------------------------------------------------------------------

function drawOther(box, st) {
  if (!box) return;
  clear(box);
  const update = el("input", {type: "checkbox", id: "update-check", checked: st.settings.update_check});
  update.addEventListener("change", async () => {
    const r = await post("/api/settings", {update_check: update.checked});
    if (!r.ok) slotSay("other-message", errorText(r.data), "error");
    await S.refresh();
  });
  const openFolder = async (what) => {
    const r = await post("/api/open", {what});
    if (!r.ok) slotSay("other-message", errorText(r.data), "error");
  };
  // A line of text on the left and its button on the right.
  const line = (text, button) => el("div", {class: "setting-line"}, el("p", {class: "hint grow"}, text), button);
  put(box,
    el("label", {class: "check-line setting-line"}, update,
       el("span", {class: "grow"}, el("span", {class: "strong"}, t("settings.update_check")),
          el("span", {class: "hint"}, t("settings.update_check_hint")))),
    line(t("settings.data_hint"), btn(t("settings.open_data"), {icon: "folder", id: "open-data", onclick: () => openFolder("data")})),
    line(t("settings.support_logs_hint"), btn(t("settings.support_logs"), {icon: "download", id: "support-logs", onclick: async (e) => {
      const button = e.currentTarget;
      button.classList.add("busy");
      const r = await post("/api/support/logs");
      button.classList.remove("busy");
      if (!r.ok) return slotSay("other-message", errorText(r.data), "error");
      G.logs = r.data.path;
      drawOther(box, st);
    }})),
    G.logs ? el("div", {class: "message ok support-result", id: "support-result", role: "status"},
      icon("check"),
      el("span", {class: "grow mono", id: "support-path"}, t("settings.support_saved", {path: G.logs})),
      btn(t("settings.support_open"), {icon: "external", class: "small", id: "support-open", onclick: () => openFolder("logs")})) : null,
    el("div", {id: "other-message", class: "settings-message"}));
}

// ---- how to add an AI --------------------------------------------------------------------------------------

function toggleHelp() {
  G.help = !G.help;
  const box = document.getElementById("settings-help");
  document.getElementById("settings-ai-help")?.setAttribute("aria-expanded", String(G.help));
  if (!box) return;
  box.hidden = !G.help;
  if (G.help) box.scrollIntoView({block: "nearest", behavior: "smooth"});
}

function drawHelp(box) {
  clear(box);
  const link = (href, text) => el("a", {href, target: "_blank", rel: "noopener"}, text, icon("external", 14));
  const step = (title, text, a) => el("li", {}, el("h4", {}, title), el("p", {}, text), a ? el("p", {}, a) : null);
  put(box,
    el("h3", {}, t("help.title")),
    el("p", {class: "hint"}, t("help.intro")),
    el("ol", {class: "help-steps"},
      step(t("help.claude_title"), t("help.claude_text"), link("https://claude.com/product/claude-code", t("help.claude_link"))),
      step(t("help.agy_title"), t("help.agy_text"), link("https://antigravity.google", t("help.agy_link"))),
      step(t("help.codex_title"), t("help.codex_text"), link("https://github.com/openai/codex", t("help.codex_link"))),
      step(t("help.api_title"), t("help.api_text"))),
    el("p", {class: "hint"}, t("help.after")),
    el("p", {class: "hint"}, t("ai.skill_line")));
}
