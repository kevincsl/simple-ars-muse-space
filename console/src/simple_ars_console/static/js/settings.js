// The Settings area: how students join (tunnel), the update check, the AI API settings (.env in the data
// folder), the data folder and versions. Everything is saved by the console in its data folder.
import {S, t, el, clear, put, post, errorText, message, field} from "./core.js";

const ENV_FIELDS = ["base_url", "model", "sort_model", "timeout", "reasoning_effort"];
const G = {sig: "", tunnel: null, env: null, key: "", tunnelMsg: null, envMsg: null, otherMsg: null};

export function build(main, st) {
  G.sig = "";
  put(main, 
    el("section", {class: "card", id: "settings-tunnel"}),
    el("section", {class: "card", id: "settings-ai-env"}),
    el("section", {class: "card", id: "settings-other"}));
  update(main, st, true);
}

// Forms the teacher is changing are drawn again only when the whole area is built (new language).
export function update(main, st, all) {
  const sig = JSON.stringify([st.settings, st.ai_env, st.versions, S.lang]);
  if (sig === G.sig && !all) return;
  G.sig = sig;
  if (all || !G.tunnel) drawTunnel(main.querySelector("#settings-tunnel"), st);
  if (all || !G.env) drawEnv(main.querySelector("#settings-ai-env"), st);
  drawOther(main.querySelector("#settings-other"), st);
}

function slotSay(id, text, kind) {
  const slot = document.getElementById(id);
  if (slot) message(slot, text, kind);
}

// ---- tunnel ----------------------------------------------------------------------------------------------------

function drawTunnel(box, st) {
  clear(box);
  const draft = G.tunnel || {tunnel: st.settings.tunnel, public_url: st.settings.public_url || ""};
  const url = el("input", {type: "url", id: "public-url", placeholder: "https://ars.example.org", value: draft.public_url,
                           disabled: draft.tunnel !== "public_url"});
  url.addEventListener("input", () => {
    draft.public_url = url.value;
    G.tunnel = draft;
  });
  const radio = (value, label, hint) => {
    const input = el("input", {type: "radio", name: "tunnel", value, checked: draft.tunnel === value, "data-tunnel": value});
    input.addEventListener("change", () => {
      draft.tunnel = value;
      G.tunnel = draft;
      url.disabled = value !== "public_url";
    });
    return el("label", {class: "radio"}, input, el("span", {}, el("strong", {}, label), el("span", {class: "hint"}, hint)));
  };
  put(box, 
    el("h2", {}, t("settings.tunnel_title")),
    el("p", {class: "hint"}, t("settings.tunnel_intro")),
    el("form", {class: "stack", onsubmit: async (e) => {
      e.preventDefault();
      const r = await post("/api/settings", {tunnel: draft.tunnel, public_url: draft.public_url.trim()});
      if (!r.ok) return slotSay("tunnel-message", errorText(r.data), "error");
      G.tunnel = null;
      await S.refresh();
      slotSay("tunnel-message", t("settings.saved"), "ok");
    }},
      radio("quick", t("settings.tunnel_quick"), t("settings.tunnel_quick_hint")),
      radio("public_url", t("settings.tunnel_public"), t("settings.tunnel_public_hint")),
      field(t("settings.public_url"), url),
      radio("none", t("settings.tunnel_none"), t("settings.tunnel_none_hint")),
      el("div", {class: "row"}, el("button", {class: "primary", type: "submit", id: "tunnel-save"}, t("btn.save")))),
    el("div", {id: "tunnel-message"}));
}

// ---- AI API settings -------------------------------------------------------------------------------------------

function drawEnv(box, st) {
  clear(box);
  const draft = G.env || Object.fromEntries(ENV_FIELDS.map((f) => [f, st.ai_env[f] || ""]));
  const input = (name, attrs) => {
    const node = el("input", {type: "text", "data-env": name, value: draft[name] || "", ...(attrs || {})});
    node.addEventListener("input", () => {
      draft[name] = node.value;
      G.env = draft;
    });
    return node;
  };
  const key = el("input", {type: "password", "data-env": "api_key", autocomplete: "off", value: G.key,
                           placeholder: st.ai_env.key_set ? t("settings.key_saved") : ""});
  key.addEventListener("input", () => {
    G.key = key.value;
    G.env = draft;
  });
  const saveEnv = async (body, done) => {
    const r = await post("/api/settings/ai-env", body);
    if (!r.ok) return slotSay("env-message", errorText(r.data), "error");
    G.env = null;
    G.key = "";
    await post("/api/ai/check");
    await S.refresh();
    slotSay("env-message", done, "ok");
  };
  put(box, 
    el("h2", {}, t("settings.ai_title")),
    el("p", {class: "hint"}, t("settings.ai_intro")),
    el("form", {class: "stack", onsubmit: (e) => {
      e.preventDefault();
      const body = Object.fromEntries(ENV_FIELDS.map((f) => [f, (draft[f] || "").trim()]));
      if (G.key.trim()) body.api_key = G.key.trim();
      saveEnv(body, t("settings.ai_saved"));
    }},
      el("div", {class: "grid2"},
        field(t("settings.base_url"), input("base_url", {placeholder: "https://api.anthropic.com"}), t("settings.base_url_hint")),
        field(t("settings.api_key"), key, st.ai_env.key_set ? t("settings.key_saved_hint") : t("settings.api_key_hint")),
        field(t("settings.model"), input("model"), t("settings.model_hint")),
        field(t("settings.sort_model"), input("sort_model"), t("settings.sort_model_hint")),
        field(t("settings.timeout"), input("timeout", {inputmode: "numeric", placeholder: "60"}), t("settings.timeout_hint")),
        field(t("settings.reasoning"), input("reasoning_effort", {placeholder: "low"}), t("settings.reasoning_hint"))),
      el("div", {class: "row"},
        el("button", {class: "primary", type: "submit", id: "env-save"}, t("btn.save")),
        st.ai_env.key_set ? el("button", {type: "button", id: "env-remove-key",
          onclick: () => saveEnv({api_key: ""}, t("settings.key_removed"))}, t("settings.remove_key")) : null)),
    el("div", {id: "env-message"}));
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
  const v = st.versions;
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
    el("p", {class: "hint"}, t("settings.versions", {console: v.version, core: v.core_version})),
    el("div", {id: "other-message"}));
}
