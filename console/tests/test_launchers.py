"""The double-click start files and the quick starts."""
from pathlib import Path

from test_i18n import SIMPLIFIED_ONLY

CONSOLE = Path(__file__).resolve().parents[1]
BAT = CONSOLE / "launchers" / "Start Simple-ARS Console.bat"
COMMAND = CONSOLE / "launchers" / "Start Simple-ARS Console.command"
QUICK_EN = CONSOLE / "docs" / "quick-start.md"
QUICK_ZH = CONSOLE / "docs" / "quick-start.zh-TW.md"


def test_launchers_use_project_path():
    for path in (BAT, COMMAND):
        assert "run --project app/console simple-ars-console" in path.read_text(encoding="utf-8"), path.name


def test_bat_is_crlf_utf8_and_installs_uv_for_the_user():
    raw = BAT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")  # a BOM would break the first line
    assert raw.count(b"\n") == raw.count(b"\r\n") > 0
    text = raw.decode("utf-8")
    assert text.splitlines()[1].startswith("chcp 65001")
    assert 'cd /d "%~dp0"' in text
    assert r"%USERPROFILE%\.local\bin\uv.exe" in text
    assert 'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"' in text
    assert "pause" in text


def test_command_is_lf_bash_and_installs_uv_for_the_user():
    raw = COMMAND.read_bytes()
    assert b"\r" not in raw
    text = raw.decode("utf-8")
    assert text.startswith("#!/bin/bash\n")
    assert 'cd "$(dirname "$0")"' in text
    assert "$HOME/.local/bin/uv" in text
    assert "curl -LsSf https://astral.sh/uv/install.sh | sh" in text
    assert "read -r" in text


def test_start_files_speak_both_languages():
    for path in (BAT, COMMAND):
        text = path.read_text(encoding="utf-8")
        assert "uv" in text and any("一" <= c <= "鿿" for c in text), path.name
        assert not {c for c in text if c in SIMPLIFIED_ONLY}, path.name


def test_no_simplified_in_quick_start_zh():
    text = QUICK_ZH.read_text(encoding="utf-8")
    assert not sorted({c for c in text if c in SIMPLIFIED_ONLY})
    assert "，" in text and "：" in text  # Taiwan full-width punctuation


def test_quick_start_en_is_english_only_and_covers_the_steps():
    text = QUICK_EN.read_text(encoding="utf-8")
    assert not any("　" <= c <= "鿿" or "＀" <= c <= "￯" for c in text)
    for needed in ("Extract All", "OneDrive", "More info", "Run anyway", "Open Anyway", "winget install --id Cloudflare.cloudflared",
                   "brew install cloudflared", "Claude Code", "Antigravity", "API", "/releases"):
        assert needed in text, needed
    assert "$" not in text  # no money amounts


def test_quick_start_zh_covers_the_steps():
    text = QUICK_ZH.read_text(encoding="utf-8")
    for needed in ("OneDrive", "SmartScreen", "winget install --id Cloudflare.cloudflared", "brew install cloudflared",
                   "Claude Code", "Antigravity", "API", "/releases"):
        assert needed in text, needed
