import json
import json
import os
import stat
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from simple_ars_console import paths, settings
from simple_ars_console.settings import Settings


def test_data_dir_windows():
    env = {"APPDATA": r"C:\Users\陳\AppData\Roaming"}
    base = paths.base_dir(platform="win32", env=env, home=PureWindowsPath(r"C:\Users\陳"))
    assert base == PureWindowsPath(r"C:\Users\陳\AppData\Roaming\simple-ars-console")


def test_data_dir_macos():
    base = paths.base_dir(platform="darwin", env={}, home=PurePosixPath("/Users/a"))
    assert base == PurePosixPath("/Users/a/Library/Application Support/simple-ars-console")


def test_data_dir_linux():
    base = paths.base_dir(platform="linux", env={}, home=PurePosixPath("/home/a"))
    assert base == PurePosixPath("/home/a/.local/share/simple-ars-console")


def test_data_dir_creates_subfolders(tmp_path):
    d = paths.data_dir(platform="linux", env={}, home=tmp_path)
    assert d == tmp_path / ".local/share/simple-ars-console"
    for sub in ("sets", "backups", "runs", "logs", "bin"):
        assert (d / sub).is_dir()


def test_data_dir_override(tmp_path):
    d = paths.data_dir(str(tmp_path / "mine"), platform="win32", env={}, home=tmp_path)
    assert d == tmp_path / "mine"
    assert (d / "sets").is_dir()


def test_settings_roundtrip(tmp_path):
    s = Settings(ui_language="zh-TW", ai="openai", tunnel="public_url",
                 public_url="https://x.example", update_check=False)
    s.save(tmp_path)
    assert Settings.load(tmp_path) == s
    assert not list(tmp_path.glob("*.tmp"))


def test_settings_engine_port_and_no_presenter_key_in_the_file(tmp_path):
    s = Settings(engine_port=8456)
    s.save(tmp_path)
    assert Settings.load(tmp_path) == s
    assert "presenter_key" not in (tmp_path / "settings.json").read_text(encoding="utf-8")
    assert Settings.__dataclass_fields__["engine_port"].default == 8000
    for key, port in (("a b", 80), ("abc", 70000), (5, "8000"), ("x" * 201, True)):
        (tmp_path / "settings.json").write_text(json.dumps({"presenter_key": key, "engine_port": port}))
        got = Settings.load(tmp_path)
        assert got.legacy_presenter_key == "" and got.had_presenter_key and got.engine_port != port, (key, port)


def test_settings_defaults_when_missing(tmp_path):
    s = Settings.load(tmp_path)
    assert (s.ui_language, s.ai, s.tunnel, s.public_url, s.update_check) == (
        None, None, "quick", "", True)


@pytest.mark.parametrize("text", ["{not json", "[]", '{"tunnel": "bogus", "ui_language": "fr"}'])
def test_settings_bad_json_gives_defaults(tmp_path, text):
    (tmp_path / "settings.json").write_text(text, encoding="utf-8")
    s = Settings.load(tmp_path)
    assert s.tunnel == "quick" and s.ui_language is None


def test_env_only_console_keys(tmp_path):
    settings.write_env(tmp_path, {
        "SIMPLE_ARS_AI_API_KEY": "sk-secret", "SIMPLE_ARS_AI_MODEL": "m1",
        "PATH": "/evil", "OTHER": "x",
    })
    text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "PATH" not in text and "OTHER" not in text
    assert settings.read_env(tmp_path) == {
        "SIMPLE_ARS_AI_API_KEY": "sk-secret", "SIMPLE_ARS_AI_MODEL": "m1"}
    (tmp_path / ".env").write_text('# c\nFOO=1\nSIMPLE_ARS_AI_MODEL="q"\n', encoding="utf-8")
    assert settings.read_env(tmp_path) == {"SIMPLE_ARS_AI_MODEL": "q"}
    assert settings.read_env(tmp_path / "nowhere") == {}


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_env_mode_0600(tmp_path):
    settings.write_env(tmp_path, {"SIMPLE_ARS_AI_API_KEY": "k"})
    assert stat.S_IMODE(os.stat(tmp_path / ".env").st_mode) == 0o600


def test_mask_hides_key_and_code():
    out = settings.mask("GET /p?key=abc123&x=1 and /join?code=WORD-9 done")
    assert "abc123" not in out and "WORD-9" not in out
    assert "key=***" in out and "code=***" in out and "x=1" in out
    assert "sk-zzz" not in settings.mask("failed with sk-zzz here", secrets=["sk-zzz"])


def test_log_masks_and_never_writes_api_key(tmp_path):
    settings.write_env(tmp_path, {"SIMPLE_ARS_AI_API_KEY": "sk-topsecret"})
    settings.log(tmp_path, "open /x?key=K1 using sk-topsecret")
    text = (tmp_path / "console.log").read_text(encoding="utf-8")
    assert "K1" not in text and "sk-topsecret" not in text and "key=***" in text
