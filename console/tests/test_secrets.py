"""Secrets only in .env (decision C20): write_env keeps what it did not write, a real environment variable wins,
settings.json keeps unknown fields and never holds a secret."""
import json
import os
import stat
import sys

import pytest

from simple_ars_console import settings
from simple_ars_console.settings import Settings

TOKEN = "fakeTOKEN123"  # a placeholder, never a real Pinggy token


def test_write_env_keeps_lines_and_keys_it_did_not_write(tmp_path):
    (tmp_path / ".env").write_text(
        "# seeded by an agent\n"
        "SIMPLE_ARS_AI_MODEL=m1\n"
        "export SIMPLE_ARS_SOMETHING_ELSE=keep-me\n"
        "OTHER=1\n"
        "\n"
        "SIMPLE_ARS_AI_MODEL=duplicate\n", encoding="utf-8")
    settings.write_env(tmp_path, {"SIMPLE_ARS_AI_MODEL": "m2", settings.ENV_PINGGY_TOKEN: TOKEN})
    lines = (tmp_path / ".env").read_text(encoding="utf-8").splitlines()
    assert lines == ["# seeded by an agent", "SIMPLE_ARS_AI_MODEL=m2", "export SIMPLE_ARS_SOMETHING_ELSE=keep-me",
                     "OTHER=1", "", f"SIMPLE_ARS_PINGGY_TOKEN={TOKEN}"]
    settings.write_env(tmp_path, {settings.ENV_PINGGY_TOKEN: None, "SIMPLE_ARS_AI_MODEL": ""})
    text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert TOKEN not in text and "SIMPLE_ARS_AI_MODEL" not in text
    assert "export SIMPLE_ARS_SOMETHING_ELSE=keep-me" in text and "OTHER=1" in text


def test_read_env_reads_like_the_core(tmp_path):
    (tmp_path / ".env").write_text(
        "\ufeffexport SIMPLE_ARS_PRESENTER_KEY='slides-1'\n"
        "SIMPLE_ARS_PINGGY_TOKEN=abc # a comment\n"
        "SIMPLE_ARS_PRESENTER_KEY=second\n"
        "SIMPLE_ARS_AI_MODEL=\n", encoding="utf-8")
    from simple_ars.apirunners import load_env_file
    core: dict = {}
    load_env_file(tmp_path / ".env", core)
    mine = settings.read_env(tmp_path)
    assert mine == core == {"SIMPLE_ARS_PRESENTER_KEY": "slides-1", "SIMPLE_ARS_PINGGY_TOKEN": "abc"}


def test_write_env_refuses_line_breaks(tmp_path):
    with pytest.raises(ValueError):
        settings.write_env(tmp_path, {settings.ENV_PRESENTER_KEY: "a\nb"})


# Every character str.splitlines() breaks at (both .env readers use it), and other control characters.
BREAKS = ["\n", "\r", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029", "\x00", "\t", "\x1b",
          "\x7f"]


@pytest.mark.parametrize("ch", BREAKS)
def test_write_env_refuses_any_line_break_or_control_character(tmp_path, ch):
    (tmp_path / ".env").write_text("SIMPLE_ARS_AI_MODEL=m1\n", encoding="utf-8")
    with pytest.raises(ValueError) as ei:
        settings.write_env(tmp_path, {"SIMPLE_ARS_AI_MODEL": f"m{ch}SIMPLE_ARS_PINGGY_TOKEN=injected"})
    assert "injected" not in str(ei.value)
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "SIMPLE_ARS_AI_MODEL=m1\n"  # nothing written


ROUND_TRIP = ["'abcd'", '"abcd"', "a'b", "ab#c", "x #y", "'", '"', "''", "'a\"", " lead and trail ", TOKEN,
              "sk-ant-api03-ABC_def-123", "#first", "x\u00e9\u4e2d"]


@pytest.mark.parametrize("value", ROUND_TRIP)
def test_values_read_back_exactly_by_the_console_and_the_core(tmp_path, value):
    from simple_ars.apirunners import load_env_file
    settings.write_env(tmp_path, {"SIMPLE_ARS_AI_MODEL": value, settings.ENV_PRESENTER_KEY: "'abcd'"})
    core: dict = {}
    load_env_file(tmp_path / ".env", core)
    for got in (settings.read_env(tmp_path), core):
        assert got["SIMPLE_ARS_AI_MODEL"] == value
        assert got[settings.ENV_PRESENTER_KEY] == "'abcd'"


def test_plain_values_stay_unquoted(tmp_path):
    settings.write_env(tmp_path, {settings.ENV_PINGGY_TOKEN: TOKEN, "SIMPLE_ARS_AI_MODEL": "ab#c"})
    lines = (tmp_path / ".env").read_text(encoding="utf-8").splitlines()
    assert lines == [f"SIMPLE_ARS_PINGGY_TOKEN={TOKEN}", "SIMPLE_ARS_AI_MODEL=ab#c"]


def test_seeded_pinggy_token_in_settings_json_is_taken_out(tmp_path):
    for key in ("pinggy_token", "SIMPLE_ARS_PINGGY_TOKEN"):
        (tmp_path / "settings.json").write_text(json.dumps({"tunnel": "pinggy-pro", key: f"  {TOKEN}@pro.pinggy.io"}),
                                                encoding="utf-8")
        s = Settings.load(tmp_path)
        assert s.had_pinggy_token and s.legacy_pinggy_token == TOKEN  # cleaned like a pasted token
        assert key not in s.extra and not any(key in n for n in s.notes)
        s.save(tmp_path)
        assert TOKEN not in (tmp_path / "settings.json").read_text(encoding="utf-8")
    (tmp_path / "settings.json").write_text(json.dumps({"pinggy_token": "bad token"}), encoding="utf-8")
    s = Settings.load(tmp_path)
    assert s.had_pinggy_token and s.legacy_pinggy_token == ""


def test_a_real_environment_variable_wins_over_env_file(tmp_path):
    settings.write_env(tmp_path, {settings.ENV_PINGGY_TOKEN: "from-file"})
    assert settings.env_value(tmp_path, settings.ENV_PINGGY_TOKEN, environ={}) == "from-file"
    assert settings.env_value(tmp_path, settings.ENV_PINGGY_TOKEN,
                              environ={settings.ENV_PINGGY_TOKEN: "from-env"}) == "from-env"
    assert settings.env_value(tmp_path, settings.ENV_PINGGY_TOKEN,
                              environ={settings.ENV_PINGGY_TOKEN: "  "}) == "from-file"  # empty is not set


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_env_readable_by_others_is_noticed(tmp_path):
    settings.write_env(tmp_path, {settings.ENV_PRESENTER_KEY: "slides-1"})
    assert stat.S_IMODE(os.stat(tmp_path / ".env").st_mode) == 0o600
    assert not settings.env_too_open(tmp_path)
    os.chmod(tmp_path / ".env", 0o644)
    assert settings.env_too_open(tmp_path)
    assert not settings.env_too_open(tmp_path / "nowhere")


def test_secrets_masked_in_the_log(tmp_path, monkeypatch):
    monkeypatch.delenv(settings.ENV_PRESENTER_KEY, raising=False)
    settings.write_env(tmp_path, {settings.ENV_PINGGY_TOKEN: TOKEN, settings.ENV_PRESENTER_KEY: "slides-key-1"})
    settings.log(tmp_path, f"ssh said {TOKEN}; key slides-key-1; " + '{"pinggy_token": "x1"}')
    text = (tmp_path / "console.log").read_text(encoding="utf-8")
    assert TOKEN not in text and "slides-key-1" not in text and "x1" not in text


def test_seeded_settings_missing_and_unknown_fields(tmp_path):
    seed = {"ui_language": "zh-TW", "tunnel": "pinggy-pro", "agent_mode": True, "update_check": False,
            "allow_cloudflared_download": False, "allowed_tunnels": ["pinggy", "pinggy-pro"], "engine_port": 8123,
            "muse_relay": {"port": 9}, "note": "seeded"}
    (tmp_path / "settings.json").write_text(json.dumps(seed), encoding="utf-8")
    s = Settings.load(tmp_path)
    assert (s.ui_language, s.tunnel, s.agent_mode, s.update_check, s.engine_port) == ("zh-TW", "pinggy-pro", True,
                                                                                       False, 8123)
    assert s.allow_cloudflared_download is False and s.allowed_tunnels == ["pinggy", "pinggy-pro"]
    assert s.public_port == 8000 and s.ai is None  # missing: defaults
    assert any("muse_relay" in n and "note" in n for n in s.notes)
    s.open_folder = "x"
    s.save(tmp_path)
    again = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert again["muse_relay"] == {"port": 9} and again["note"] == "seeded" and again["open_folder"] == "x"


def test_allowed_tunnels_parsing():
    assert settings.parse_allowed("pinggy, named", "x") == (["named", "pinggy"], None)
    kept, note = settings.parse_allowed(["pinggy", "ngrok"], "x")
    assert kept == ["pinggy"] and "ngrok" in note
    assert settings.parse_allowed([], "x")[0] is None
    assert settings.parse_allowed("ngrok", "x")[0] is None
    assert settings.parse_allowed(5, "x")[0] is None


def test_bad_settings_file_is_noted(tmp_path):
    (tmp_path / "settings.json").write_text("{nope", encoding="utf-8")
    s = Settings.load(tmp_path)
    assert s.tunnel == "quick" and s.notes


def test_env_is_owner_only_on_windows(tmp_path, monkeypatch):
    """Windows: POSIX modes mean nothing, so .env gets the core's icacls rule (inherited rights replaced)."""
    import subprocess
    calls = []
    monkeypatch.setattr(settings.sys, "platform", "win32")
    monkeypatch.setattr(settings.subprocess, "run",
                        lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", ""))
    monkeypatch.setenv("USERNAME", "teacher")
    monkeypatch.setenv("USERDOMAIN", "SCHOOL")
    settings.write_env(tmp_path, {settings.ENV_PRESENTER_KEY: "slides-1"})
    assert calls == [["icacls", str(tmp_path / ".env"), "/inheritance:r", "/grant:r", "SCHOOL\\teacher:F", "/remove:g", "*S-1-5-32-544", "*S-1-5-18"]]
