"""The console API contract for AI agents (docs/for-ai-agents.md, decision C21).

The snapshot below is what agents may rely on at API_VERSION. Adding a field is fine and needs no change here.
Removing or renaming a field, or a request field that becomes required, breaks agents: then raise
`app.API_VERSION`, say what changed in docs/for-ai-agents.md, and write a new snapshot with the new version.
"""
import base64
import time

from fastapi.testclient import TestClient

from simple_ars_console import app as app_module
from simple_ars_console.aidetect import AiStatus
from simple_ars_console.paths import data_dir

H = {"X-Console": "1"}

SNAPSHOT = {
    "api_version": 1,
    "responses": {
        "GET /api/healthz": ["app", "core_ok", "core_version", "ok", "version"],
        "GET /api/state": ["agent_mode", "ai", "ai_env", "allowed_tunnels", "api_version", "class", "cloudflared",
                           "pinggy_token_set", "presenter_key_set", "proposal", "public_url", "recovery", "report",
                           "sets", "settings", "tunnel_status", "update", "url_generation", "versions", "warnings"],
        "GET /api/state class": ["ai", "attempt", "audience_url", "error", "gate", "presenter_remote_qr_url",
                                 "progress",
                                 "presenter_remote_url", "presenter_url", "public_url", "results", "set",
                                 "started_at", "state", "tunnel", "tunnel_status"],
        "GET /api/state class.results": ["report", "report_error", "run_dir", "zip"],
        "GET /api/state settings": ["agent_mode", "ai", "allow_cloudflared_download", "allowed_tunnels",
                                    "engine_port", "presenter_key", "public_port", "public_url", "tunnel",
                                    "tunnel_config", "ui_language", "update_check"],
        "GET /api/state versions": ["commit", "core_ok", "core_version", "version"],
        "GET /api/state cloudflared": ["download_allowed", "error", "found", "state"],
        "GET /api/state proposal": ["check", "error", "mode", "round", "set", "state", "summary", "target"],
        "GET /api/state sets[]": ["folder", "locked", "name", "stem", "title"],
        "GET /api/state ai": ["available", "chosen", "picked", "state", "wanted"],
        "POST /api/settings": ["agent_mode", "ai", "allow_cloudflared_download", "allowed_tunnels", "engine_port",
                               "pinggy_token_set", "presenter_key", "presenter_key_set", "public_port", "public_url",
                               "tunnel", "tunnel_config", "ui_language", "update_check"],
        "POST /api/settings/ai-env": ["key_set", "ok"],
        "POST /api/ai/check": ["ok"],
        "POST /api/ai/discard": ["ok"],
        "POST /api/import": ["check", "had_comments", "stem"],
        "GET /api/export headers": ["content-disposition", "content-type"],
        "error (POST /api/class/stop without a class)": ["detail", "error"],
        "GET /api/runs": ["busy", "last", "runs"],
        "POST /api/sets/create": ["stem"],
        "POST /api/samples/add": ["added", "failed", "folder", "skipped"],
    },
    # documented request bodies: every field agents may send, and the ones they must send
    "requests": {
        "POST /api/settings": (["ai", "allow_cloudflared_download", "engine_port", "pinggy_token", "presenter_key",
                                "public_port", "public_url", "tunnel", "ui_language", "update_check"], []),
        "POST /api/class/start": (["stem"], ["stem"]),
        "POST /api/import": (["data", "filename", "folder"], ["data", "filename"]),
        "POST /api/samples/add": (["language"], ["language"]),
        "POST /api/ai/propose": (["attachments", "mode", "prompt", "target"], ["mode", "prompt"]),
        "POST /api/ai/revise": (["attachments", "prompt"], ["prompt"]),
        "POST /api/ai/accept": (["folder"], []),
        "POST /api/settings/ai-env": (["api_key", "base_url", "model", "reasoning_effort", "sort_model", "timeout"],
                                      []),
        "POST /api/sets/create": (["folder", "language", "title"], ["title"]),
        "attachment": (["data", "mime", "name"], ["data", "mime", "name"]),
    },
    "tunnels": ["quick", "named", "pinggy", "pinggy-pro", "public_url", "none"],
    "tunnel_codes": ["token_missing", "token_invalid", "connection_blocked", "gate_failed_no_post",
                     "gate_failed_none", "session_expired", "ssh_missing", "cloudflared_missing", "tunnel_not_allowed"],
}

REQUEST_MODELS = {
    "POST /api/settings": app_module.SettingsBody, "POST /api/class/start": app_module.StemBody,
    "POST /api/import": app_module.ImportBody, "POST /api/samples/add": app_module.SamplesAddBody,
    "POST /api/ai/propose": app_module.ProposeBody, "POST /api/ai/revise": app_module.ReviseBody,
    "POST /api/ai/accept": app_module.AcceptBody, "POST /api/settings/ai-env": app_module.AiEnvBody,
    "POST /api/sets/create": app_module.CreateBody, "attachment": app_module.AttachmentBody,
}


async def _no_ai(env, api=None):
    return AiStatus()


def _shapes(tmp_path) -> dict[str, set]:
    c = TestClient(app_module.create_app(data_dir(str(tmp_path / "data")), detect=_no_ai),
                   base_url="http://127.0.0.1:8300")
    end = time.monotonic() + 20
    while c.get("/api/state").json()["ai"]["state"] != "done" and time.monotonic() < end:
        time.sleep(0.05)
    created = set(c.post("/api/sets/create", json={"title": "A"}, headers=H).json())
    st = c.get("/api/state").json()
    yaml_b64 = base64.b64encode(b"title: B\nquestions: []\n").decode()
    return {
        "GET /api/healthz": set(c.get("/api/healthz").json()),
        "GET /api/state": set(st),
        "GET /api/state class": set(st["class"]),
        "GET /api/state class.results": set(st["class"]["results"]),
        "GET /api/state settings": set(st["settings"]),
        "GET /api/state versions": set(st["versions"]),
        "GET /api/state cloudflared": set(st["cloudflared"]),
        "GET /api/state proposal": set(st["proposal"]),
        "GET /api/state sets[]": set(st["sets"][0]),
        "GET /api/state ai": set(st["ai"]),
        "POST /api/settings": set(c.post("/api/settings", json={}, headers=H).json()),
        "GET /api/runs": set(c.get("/api/runs").json()),
        "POST /api/sets/create": created,
        "POST /api/settings/ai-env": set(c.post("/api/settings/ai-env", json={}, headers=H).json()),
        "POST /api/ai/check": set(c.post("/api/ai/check", json={}, headers=H).json()),
        "POST /api/ai/discard": set(c.post("/api/ai/discard", json={}, headers=H).json()),
        "POST /api/import": set(c.post("/api/import", json={"filename": "B.yaml", "data": yaml_b64},
                                       headers=H).json()),
        "GET /api/export headers": set(c.get("/api/export", params={"stem": "A"}).headers),
        "error (POST /api/class/stop without a class)": set(c.post("/api/class/stop", json={}, headers=H).json()),
        "POST /api/samples/add": set(c.post("/api/samples/add", json={"language": "en"}, headers=H).json()),
    }


def test_api_contract_unchanged_or_version_raised(tmp_path):
    if app_module.API_VERSION != SNAPSHOT["api_version"]:
        assert app_module.API_VERSION > SNAPSHOT["api_version"], "API_VERSION only goes up"
        raise AssertionError(f"API_VERSION is {app_module.API_VERSION}: write the new snapshot for it here")
    broken = []
    shapes = _shapes(tmp_path)
    for name, keys in SNAPSHOT["responses"].items():
        missing = set(keys) - shapes[name]
        if missing:
            broken.append(f"{name}: no longer has {sorted(missing)}")
    for name, (fields, required) in SNAPSHOT["requests"].items():
        model = REQUEST_MODELS[name].model_fields
        if set(fields) - set(model):
            broken.append(f"{name}: no longer takes {sorted(set(fields) - set(model))}")
        now_required = {k for k, f in model.items() if f.is_required()}
        if now_required - set(required):
            broken.append(f"{name}: now requires {sorted(now_required - set(required))}")
    if set(SNAPSHOT["tunnels"]) - set(app_module.TUNNELS):
        broken.append("a tunnel name was removed")
    from simple_ars_console import tunnelcodes
    if set(SNAPSHOT["tunnel_codes"]) - set(tunnelcodes.CODES):
        broken.append("a tunnel status code was removed")
    assert not broken, ("The console API changed in a way that breaks agents. Raise app.API_VERSION and describe the "
                        "change in docs/for-ai-agents.md:\n" + "\n".join(broken))


def test_contract_test_notices_a_removed_field(tmp_path, monkeypatch):
    """The check above really fails when a documented field goes."""
    real = app_module.Console.state

    def without_public_url(self):
        st = real(self)
        st.pop("public_url")
        return st

    monkeypatch.setattr(app_module.Console, "state", without_public_url)
    try:
        test_api_contract_unchanged_or_version_raised(tmp_path)
    except AssertionError as e:
        assert "public_url" in str(e)
    else:
        raise AssertionError("the contract test did not notice")
