"""Issue #5 for the console: Pinggy in Settings, secrets only in .env (C20), agent mode, the download opt-in and
the tunnel allow-list (C21), and the state fields agents read."""
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from simple_ars_console import __main__ as cli
from simple_ars_console import app as app_module
from simple_ars_console.aidetect import AiStatus
from simple_ars_console.classrun import ClassRun
from simple_ars_console.paths import data_dir
from simple_ars_console.sets import SetStore
from simple_ars_console.settings import TUNNELS, read_env
from test_classrun import FAST, FakePopen

BASE = "http://127.0.0.1:8300"
H = {"X-Console": "1"}
TOKEN = "fakeTOKEN42"  # a placeholder, never a real Pinggy token
PASTED = f"ssh -p 443 -R0:localhost:8000 -o StrictHostKeyChecking=no -o ServerAliveInterval=30 {TOKEN}@pro.pinggy.io"


async def no_ai(env, api=None):
    return AiStatus()


def wait(cond, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = cond()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("timed out")


@pytest.fixture(autouse=True)
def no_secrets_in_the_environment(monkeypatch):
    for key in ("SIMPLE_ARS_PINGGY_TOKEN", "SIMPLE_ARS_PRESENTER_KEY", "SIMPLE_ARS_CONSOLE_AGENT_MODE",
                "SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def data(tmp_path):
    return data_dir(str(tmp_path / "data"))


def seed(data: Path, **fields) -> str:
    text = json.dumps(fields, indent=2)
    (data / "settings.json").write_text(text, encoding="utf-8")
    return text


def make(data, **kw):
    c = TestClient(app_module.create_app(data, detect=no_ai, **kw), base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    return c


def post(c, path, body=None):
    return c.post(path, json=body or {}, headers=H)


def everything_written(data: Path) -> str:
    text = ""
    for p in [data / "settings.json", data / "console.log", *(data / "runs").glob("console-*.log")]:
        if p.exists():
            text += p.read_text(encoding="utf-8")
    return text


# ---- the presenter key moves to .env (decision C20) ----------------------------------------------------------

def test_old_presenter_key_moves_into_env_and_keeps_working(data):
    seed(data, tunnel="none", presenter_key="slides-2026", engine_port=8456, update_check=False)
    c = make(data)
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert "presenter_key" not in saved and saved["engine_port"] == 8456 and saved["update_check"] is False
    assert read_env(data)["SIMPLE_ARS_PRESENTER_KEY"] == "slides-2026"
    st = c.get("/api/state").json()
    assert st["settings"]["presenter_key"] == "slides-2026" and st["presenter_key_set"] is True
    assert "slides-2026" not in (data / "console.log").read_text(encoding="utf-8")
    # the class gets it, as before
    store = SetStore(data)
    stem = store.create("Week 1", "en")
    fake = FakePopen()
    cr = ClassRun(data, store, popen=fake, **FAST)
    c2 = make(data, classrun=cr)
    try:
        post(c2, "/api/settings", {"ai": "none"})
        assert post(c2, "/api/class/start", {"stem": stem}).status_code == 200
        wait(lambda: c2.get("/api/state").json()["class"]["state"] == "running")
        assert fake.engine_calls()[0][1]["env"]["SIMPLE_ARS_PRESENTER_KEY"] == "slides-2026"
        post(c2, "/api/class/stop")
        wait(lambda: c2.get("/api/state").json()["class"]["state"] == "finished")
    finally:
        for p in fake.procs:
            if p.poll() is None:
                p.kill()


def test_migration_keeps_a_key_already_in_env(data):
    (data / ".env").write_text("SIMPLE_ARS_PRESENTER_KEY=from-env\n", encoding="utf-8")
    seed(data, presenter_key="from-settings")
    make(data)
    assert read_env(data)["SIMPLE_ARS_PRESENTER_KEY"] == "from-env"
    assert "from-settings" not in (data / "settings.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("field", ["pinggy_token", "SIMPLE_ARS_PINGGY_TOKEN"])
def test_seeded_pinggy_token_moves_into_env(data, field):
    seed(data, tunnel="pinggy-pro", **{field: PASTED})
    c = make(data)
    assert field not in json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert read_env(data)["SIMPLE_ARS_PINGGY_TOKEN"] == TOKEN
    assert c.get("/api/state").json()["pinggy_token_set"] is True
    log_text = (data / "console.log").read_text(encoding="utf-8")
    assert "Pinggy token moved from settings.json to .env" in log_text
    assert TOKEN not in everything_written(data)


def test_seeded_pinggy_token_keeps_one_already_in_env_and_drops_a_bad_one(data):
    (data / ".env").write_text("SIMPLE_ARS_PINGGY_TOKEN=fromEnv1\n", encoding="utf-8")
    seed(data, pinggy_token=TOKEN)
    make(data)
    assert read_env(data)["SIMPLE_ARS_PINGGY_TOKEN"] == "fromEnv1"
    assert TOKEN not in (data / "settings.json").read_text(encoding="utf-8")
    (data / ".env").unlink()
    seed(data, pinggy_token="not a token")
    c = make(data)
    assert "pinggy_token" not in json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert c.get("/api/state").json()["pinggy_token_set"] is False
    assert "not a token" not in (data / "console.log").read_text(encoding="utf-8")


def test_ai_env_refuses_a_value_that_would_add_a_line(data):
    c = make(data)
    for ch in ("\u2028", "\x0b", "\x85", "\x1c"):
        r = post(c, "/api/settings/ai-env", {"model": f"m{ch}SIMPLE_ARS_PINGGY_TOKEN=injected"})
        assert r.status_code == 400 and "injected" not in r.text
        assert "SIMPLE_ARS_PINGGY_TOKEN" not in read_env(data)


def test_empty_presenter_key_field_just_goes(data):
    seed(data, presenter_key="")
    c = make(data)
    assert "presenter_key" not in json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert not (data / ".env").exists()
    st = c.get("/api/state").json()
    assert st["settings"]["presenter_key"] == "" and st["presenter_key_set"] is False


def test_presenter_key_from_the_environment_wins(data, monkeypatch):
    (data / ".env").write_text("SIMPLE_ARS_PRESENTER_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("SIMPLE_ARS_PRESENTER_KEY", "from-shell")
    st = make(data).get("/api/state").json()
    assert st["settings"]["presenter_key"] == "from-shell" and st["presenter_key_set"] is True


# ---- seeding ------------------------------------------------------------------------------------------------

def test_seeded_settings_file_is_not_overwritten_at_start(data):
    text = seed(data, ui_language="zh-TW", tunnel="pinggy-pro", agent_mode=True, update_check=False,
                allow_cloudflared_download=False, allowed_tunnels=["pinggy", "pinggy-pro"], engine_port=8123,
                agent_note="mine")
    c = make(data)
    assert (data / "settings.json").read_text(encoding="utf-8") == text
    st = c.get("/api/state").json()
    assert st["settings"]["tunnel"] == "pinggy-pro" and st["settings"]["ui_language"] == "zh-TW"
    assert st["agent_mode"] is True and st["allowed_tunnels"] == ["pinggy", "pinggy-pro"]
    assert "agent_note" in (data / "console.log").read_text(encoding="utf-8")  # unknown: logged
    post(c, "/api/settings", {"engine_port": 8124})
    again = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert again["agent_note"] == "mine" and again["engine_port"] == 8124  # unknown fields stay


# ---- the Pinggy Pro token -----------------------------------------------------------------------------------

def test_pinggy_token_saved_in_env_only_and_never_returned(data):
    c = make(data)
    for raw in (TOKEN, f"{TOKEN}@pro.pinggy.io", PASTED):
        r = post(c, "/api/settings", {"pinggy_token": raw})
        assert r.status_code == 200 and TOKEN not in r.text and r.json()["pinggy_token_set"] is True
        assert read_env(data)["SIMPLE_ARS_PINGGY_TOKEN"] == TOKEN
    st = c.get("/api/state")
    assert TOKEN not in st.text and st.json()["pinggy_token_set"] is True
    assert TOKEN not in everything_written(data)
    assert post(c, "/api/settings", {"pinggy_token": ""}).json()["pinggy_token_set"] is False
    assert "SIMPLE_ARS_PINGGY_TOKEN" not in read_env(data)


def test_pasted_command_with_extra_options_keeps_only_the_user_name(data):
    c = make(data)
    r = post(c, "/api/settings", {"pinggy_token": "ssh -o ProxyCommand=evil -p 443 -R0:localhost:8000 abc@pro.pinggy.io"})
    assert r.status_code == 200 and read_env(data)["SIMPLE_ARS_PINGGY_TOKEN"] == "abc"
    post(c, "/api/settings", {"pinggy_token": f"{TOKEN}+tcp@pro.pinggy.io"})  # Pro stays in HTTP mode
    assert read_env(data)["SIMPLE_ARS_PINGGY_TOKEN"] == TOKEN


@pytest.mark.parametrize("bad", ["tok en", "-oProxyCommand=x", "a@b", "$(whoami)", "`id`", "x" * 201, "ab\"cd",
                                 "100%", "it's", "a\\b", "tok\nen"])
def test_bad_pinggy_token_refused(data, bad):
    c = make(data)
    r = post(c, "/api/settings", {"pinggy_token": bad})
    assert r.status_code == 400 and r.json()["error"] == "token_invalid" and r.json()["reason"] == "rule"
    assert bad not in r.text or len(bad) < 3
    assert not (data / ".env").exists()


def test_pinggy_token_from_the_environment_counts(data, monkeypatch):
    monkeypatch.setenv("SIMPLE_ARS_PINGGY_TOKEN", TOKEN)
    st = make(data).get("/api/state")
    assert st.json()["pinggy_token_set"] is True and TOKEN not in st.text


# ---- the allow-list ------------------------------------------------------------------------------------------

def test_no_allow_list_accepts_every_tunnel(data):
    c = make(data)
    for tunnel in TUNNELS:
        assert post(c, "/api/settings", {"tunnel": tunnel}).status_code == 200, tunnel
    assert c.get("/api/state").json()["allowed_tunnels"] is None


def test_allow_list_refuses_other_tunnels(data):
    seed(data, tunnel="pinggy", allowed_tunnels=["pinggy", "pinggy-pro"])
    c = make(data)
    r = post(c, "/api/settings", {"tunnel": "named"})
    assert r.status_code == 400 and r.json()["error"] == "tunnel_not_allowed"
    assert r.json()["allowed"] == ["pinggy", "pinggy-pro"]
    assert post(c, "/api/settings", {"tunnel": "pinggy-pro"}).status_code == 200
    assert post(c, "/api/settings/tunnel-config/choose").json()["error"] == "tunnel_not_allowed"
    assert post(c, "/api/settings/tunnel-config/import").json()["error"] == "tunnel_not_allowed"
    assert c.get("/api/state").json()["settings"]["tunnel"] == "pinggy-pro"


def test_seeded_tunnel_outside_the_allow_list_is_replaced_and_said(data):
    seed(data, tunnel="quick", allowed_tunnels=["pinggy-pro", "named"])
    c = make(data)
    st = c.get("/api/state").json()
    assert st["settings"]["tunnel"] == "named"  # the first allowed one, in the menu's order
    assert [w["code"] for w in st["warnings"]] == ["tunnel_not_allowed"]
    assert "not in the allowed tunnels" in (data / "console.log").read_text(encoding="utf-8")
    post(c, "/api/settings", {"tunnel": "pinggy-pro"})
    assert c.get("/api/state").json()["warnings"] == []


def test_flag_allow_list_wins_over_the_file(data):
    seed(data, tunnel="pinggy", allowed_tunnels=["pinggy"])
    c = make(data, allowed_tunnels=["none"], agent_mode=True)
    st = c.get("/api/state").json()
    assert st["allowed_tunnels"] == ["none"] and st["settings"]["tunnel"] == "none" and st["agent_mode"] is True
    assert post(c, "/api/settings", {"tunnel": "pinggy"}).json()["error"] == "tunnel_not_allowed"


def test_agent_settings_are_not_changed_through_the_api(data):
    c = make(data)
    for body in ({"agent_mode": True}, {"allowed_tunnels": ["none"]}):
        assert post(c, "/api/settings", body).json()["error"] == "bad_request"
    assert post(c, "/api/settings", {"allow_cloudflared_download": False}).status_code == 200
    assert c.get("/api/state").json()["settings"]["allow_cloudflared_download"] is False


def test_command_line_and_environment_options():
    args = SimpleNamespace(agent_mode=False, allowed_tunnels=None)
    assert cli.agent_options(args, {}) == (None, None, [])
    assert cli.agent_options(args, {"SIMPLE_ARS_CONSOLE_AGENT_MODE": "1",
                                    "SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS": "pinggy-pro,pinggy"}) == (
        True, ["pinggy", "pinggy-pro"], [])
    flag = SimpleNamespace(agent_mode=True, allowed_tunnels="none,ngrok")
    agent, allowed, notes = cli.agent_options(flag, {"SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS": "pinggy"})
    assert agent is True and allowed == ["none"] and "ngrok" in notes[0]


def test_no_update_check_in_agent_mode(data, monkeypatch):
    started = []
    monkeypatch.setattr(cli.threading, "Thread", lambda *a, **k: started.append(1) or SimpleNamespace(start=lambda: None))
    monkeypatch.delenv("SIMPLE_ARS_CONSOLE_NO_UPDATE_CHECK", raising=False)
    cli._start_update_check([], data, agent=True)
    assert started == []
    cli._start_update_check([], data, agent=False)
    assert started == [1]


# ---- downloads and tunnel status codes -----------------------------------------------------------------------

def test_pinggy_never_fetches_cloudflared(data, monkeypatch):
    monkeypatch.setattr(app_module.cloudflared, "download", lambda *a, **k: pytest.fail("must not download"))
    for tunnel in ("pinggy", "pinggy-pro"):
        seed(data, tunnel=tunnel)
        c = make(data)
        assert c.app.state.console.fetch_cloudflared_if_needed(which=lambda name: None) is False


def test_agent_mode_downloads_only_when_allowed(data, monkeypatch):
    calls = []
    monkeypatch.setattr(app_module.cloudflared, "download", lambda d, progress=None: calls.append(d))
    seed(data, tunnel="quick", agent_mode=True)
    con = make(data).app.state.console
    assert con.fetch_cloudflared_if_needed(which=lambda name: None) is False and calls == []
    seed(data, tunnel="named", agent_mode=True, allow_cloudflared_download=True)
    con = make(data).app.state.console
    done = []
    assert con.fetch_cloudflared_if_needed(done.append, which=lambda name: None) is True
    wait(lambda: done)
    assert len(calls) == 1
    seed(data, tunnel="quick", allow_cloudflared_download=False)  # also outside agent mode, when switched off
    assert make(data).app.state.console.fetch_cloudflared_if_needed(which=lambda name: None) is False
    assert len(calls) == 1


def test_class_start_without_cloudflared_reports_cloudflared_missing(data, monkeypatch):
    monkeypatch.setattr(app_module.cloudflared, "find", lambda data, which=None: None)
    seed(data, tunnel="quick", agent_mode=True, ui_language="zh-TW")
    c = make(data)
    stem = c.app.state.console.store.create("Week 1", "en")
    post(c, "/api/settings", {"ai": "none"})
    r = post(c, "/api/class/start", {"stem": stem})
    assert r.status_code == 409 and r.json()["error"] == "cloudflared_missing" and r.json()["reason"] == "tunnel"
    status = c.get("/api/state").json()["tunnel_status"]
    assert status["code"] == "cloudflared_missing" and "cloudflared" in status["message"]
    assert "下載" in status["message"]  # in the console's language, naming both fixes
    assert "allow_cloudflared_download" in status["message"]


def test_class_start_pinggy_pro_without_token_reports_token_missing(data):
    seed(data, tunnel="pinggy-pro")
    c = make(data)
    stem = c.app.state.console.store.create("Week 1", "en")
    post(c, "/api/settings", {"ai": "none"})
    r = post(c, "/api/class/start", {"stem": stem})
    assert r.status_code == 409 and r.json()["error"] == "token_missing"
    assert c.get("/api/state").json()["tunnel_status"]["code"] == "token_missing"


def test_engine_tunnel_code_shows_in_the_state_in_the_console_language(data, monkeypatch):
    monkeypatch.setenv("FAKE_TUNNEL_CODE", "ssh_missing")
    monkeypatch.setenv("FAKE_TUNNEL_EXIT", "1")
    store = SetStore(data)
    stem = store.create("Week 1", "en")
    fake = FakePopen()
    cr = ClassRun(data, store, popen=fake, **FAST)
    seed(data, tunnel="pinggy", ui_language="zh-TW")
    c = make(data, classrun=cr)
    post(c, "/api/settings", {"ai": "none"})
    assert post(c, "/api/class/start", {"stem": stem}).status_code == 200
    st = wait(lambda: (s := c.get("/api/state").json())["class"]["state"] == "error" and s)
    assert st["tunnel_status"]["code"] == "ssh_missing" and "OpenSSH" in st["tunnel_status"]["message"]
    assert "找不到" in st["tunnel_status"]["message"]
    assert st["class"]["tunnel_status"] == st["tunnel_status"]
    assert len(fake.engine_calls()) == 1


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_env_readable_by_others_is_a_warning(data):
    (data / ".env").write_text("SIMPLE_ARS_AI_MODEL=m\n", encoding="utf-8")
    os.chmod(data / ".env", 0o644)
    c = make(data)
    assert [w["code"] for w in c.get("/api/state").json()["warnings"]] == ["env_readable"]
    assert "chmod 600" in (data / "console.log").read_text(encoding="utf-8")
    os.chmod(data / ".env", 0o600)
    assert c.get("/api/state").json()["warnings"] == []


def test_state_fields_for_agents(data):
    st = make(data).get("/api/state").json()
    assert st["api_version"] == app_module.API_VERSION == 1
    assert st["public_url"] is None and st["url_generation"] == 0 and st["tunnel_status"] is None
    assert st["pinggy_token_set"] is False and st["presenter_key_set"] is False
    assert st["agent_mode"] is False and st["allowed_tunnels"] is None and st["warnings"] == []
    assert "commit" in st["versions"]
    assert st["cloudflared"]["download_allowed"] is True


def test_public_url_and_generation_follow_the_class(data):
    store = SetStore(data)
    stem = store.create("Week 1", "en")
    fake = FakePopen()
    cr = ClassRun(data, store, popen=fake, **FAST)
    c = make(data, classrun=cr)
    try:
        post(c, "/api/settings", {"ai": "none", "tunnel": "none"})
        post(c, "/api/class/start", {"stem": stem})
        st = wait(lambda: (s := c.get("/api/state").json())["class"]["state"] == "running" and s)
        assert st["public_url"].startswith("http://127.0.0.1:") and st["url_generation"] == 1
        post(c, "/api/class/stop")
        st = wait(lambda: (s := c.get("/api/state").json())["class"]["state"] == "finished" and s)
        assert st["public_url"] is None and st["url_generation"] == 1
    finally:
        for p in fake.procs:
            if p.poll() is None:
                p.kill()


def test_agent_mode_checks_only_the_seeded_ai(data):
    """Agent mode: a seeded `ai` is the only AI checked at start ("none": none), so no other AI service is called.
    Outside agent mode, or with no `ai` seeded, every AI found is checked as before."""
    seen = []

    async def detect(env, api=None, only=None):
        seen.append(only)
        return AiStatus()

    for fields, expected in (({"agent_mode": True, "ai": "none"}, "none"),
                             ({"agent_mode": True, "ai": "codex"}, "codex"),
                             ({"agent_mode": True}, None),
                             ({"ai": "none"}, None)):
        seed(data, **fields)
        c = TestClient(app_module.create_app(data, detect=detect), base_url=BASE)
        wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
        assert seen[-1] == expected, fields
