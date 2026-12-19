"""The double-click start files and the quick starts."""
from pathlib import Path

from test_i18n import SIMPLIFIED_ONLY

CONSOLE = Path(__file__).resolve().parents[1]
BAT = CONSOLE / "launchers" / "Start Simple-ARS Console.bat"
COMMAND = CONSOLE / "launchers" / "macos" / "start.command"
PROGRAM = CONSOLE / "launchers" / "macos" / "simple-ars-console"
QUICK_EN = CONSOLE / "docs" / "quick-start.md"
QUICK_ZH = CONSOLE / "docs" / "quick-start.zh-TW.md"


def test_launchers_use_project_path():
    assert "run --project app/console simple-ars-console" in BAT.read_text(encoding="utf-8")
    assert 'run --frozen --project "$TARGET/console" simple-ars-console' in COMMAND.read_text(encoding="utf-8")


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
    assert 'set "UV_SYSTEM_CERTS=1"' in text  # networks that inspect HTTPS


def test_command_is_lf_bash_and_installs_uv_for_the_user():
    raw = COMMAND.read_bytes()
    assert b"\r" not in raw
    text = raw.decode("utf-8")
    assert text.startswith("#!/bin/bash\n")
    assert 'RES="$(cd "$(dirname "$0")" && pwd)"' in text
    assert "$HOME/.local/bin/uv" in text
    assert "curl -LsSf https://astral.sh/uv/install.sh | sh" in text
    assert "read -r" in text


def test_start_files_speak_the_system_language():
    for path in (BAT, COMMAND):
        text = path.read_text(encoding="utf-8")
        assert "uv" in text and any("一" <= c <= "鿿" for c in text), path.name
        assert not {c for c in text if c in SIMPLIFIED_ONLY}, path.name
        assert 'SIMPLE_ARS_CONSOLE_LANG=zh-TW' in text.replace('"', ""), path.name
        assert 'SIMPLE_ARS_CONSOLE_LANG=en' in text.replace('"', ""), path.name
        # no line shows both languages at once
        for line in text.splitlines():
            if any("一" <= c <= "鿿" for c in line):
                assert "Console" not in line.split("=", 1)[-1].replace("Simple-ARS 主控台", ""), (path.name, line)
    assert "AppleLanguages" in COMMAND.read_text(encoding="utf-8")
    assert "Get-UICulture" in BAT.read_text(encoding="utf-8")


def test_command_picks_chinese_for_a_chinese_system(tmp_path):
    import subprocess
    import shutil
    import sys
    if sys.platform == "win32" or not shutil.which("bash"):
        return
    app = tmp_path / "start.command"
    text = COMMAND.read_text(encoding="utf-8")
    # stop right after the messages are chosen
    cut = text.index('echo "$M_TITLE"')
    body = text[:cut] + 'echo "$SIMPLE_ARS_CONSOLE_LANG|$M_START"\n'
    app.write_text(body.replace("defaults read -g AppleLanguages", "false"), encoding="utf-8")
    for lang, want in (("zh_TW.UTF-8", "zh-TW|正在啟動主控台"), ("zh_CN.UTF-8", "zh-TW|正在啟動主控台"),
                       ("en_US.UTF-8", "en|Starting the console")):
        out = subprocess.run(["bash", str(app)], env={"LANG": lang, "PATH": "/usr/bin:/bin"},
                             capture_output=True, text=True).stdout
        assert out.startswith(want), (lang, out)


BUILD = "1.3.0-ab12cd3"


def _setup(tmp_path, console_runs=False):
    import shutil
    import stat
    import sys
    import pytest
    if sys.platform != "darwin" or not shutil.which("ditto"):
        pytest.skip("needs macOS ditto")
    home = tmp_path / "home dir"
    home.mkdir()
    res = tmp_path / "App.app" / "Contents" / "Resources"
    (res / "app" / "console" / "src").mkdir(parents=True)
    (res / "app" / "console-build").write_text(BUILD + "\n")
    (res / "app" / "console" / "src" / "a.py").write_text("x = 1\n")
    shutil.copy(COMMAND, res / "start.command")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "uv.log"
    (bin_ / "uv").write_text(f'#!/bin/bash\necho "$@" > "{log}"\necho "ENV=$UV_PROJECT_ENVIRONMENT" >> "{log}"\n')
    reply = '{"app":"simple-ars-console"}' if console_runs else ""
    (bin_ / "curl").write_text(f"#!/bin/bash\necho '{reply}'\n")
    for f in bin_.iterdir():
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
    env = {"HOME": str(home), "PATH": f"{bin_}:/usr/bin:/bin", "LANG": "en_US.UTF-8"}
    data = home / "Library" / "Application Support" / "simple-ars-console"
    return res, data, env, log


def _run(res, env):
    import subprocess
    return subprocess.run(["bash", str(res / "start.command")], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)


def test_start_copies_once_and_runs_from_the_data_folder(tmp_path):
    res, data, env, log = _setup(tmp_path)
    out = _run(res, env)
    assert out.returncode == 0, out.stderr
    target = data / "app" / BUILD
    assert (target / "console" / "src" / "a.py").is_file()
    assert "Preparing this version of the console" in out.stdout
    got = log.read_text().splitlines()
    assert got[0] == f"run --frozen --project {target}/console simple-ars-console"
    assert got[1] == f"ENV={data}/python"
    assert "Preparing this version" not in _run(res, env).stdout


def test_start_from_a_read_only_app(tmp_path):
    import shutil
    import subprocess
    res, data, env, log = _setup(tmp_path)
    before = sorted(p for p in res.rglob("*"))
    subprocess.run(["chmod", "-R", "a-w", str(res)], check=True)
    try:
        out = _run(res, env)
        assert out.returncode == 0, out.stderr
        assert sorted(p for p in res.rglob("*")) == before
        assert (data / "app" / BUILD / "console").is_dir()
        shutil.rmtree(data / "app" / BUILD)
    finally:
        subprocess.run(["chmod", "-R", "u+w", str(res)], check=True)


def test_start_ignores_a_half_copy(tmp_path):
    res, data, env, log = _setup(tmp_path)
    half = data / "app" / ".incoming-123"
    half.mkdir(parents=True)
    (half / "x").write_text("half")
    assert _run(res, env).returncode == 0
    assert not half.exists()
    assert (data / "app" / BUILD / "console" / "src" / "a.py").is_file()
    assert f"{data}/app/{BUILD}/console" in log.read_text()


def test_start_keeps_folders_while_a_console_runs(tmp_path):
    res, data, env, log = _setup(tmp_path, console_runs=True)
    old = data / "app" / "1.2.0-old"
    old.mkdir(parents=True)
    assert _run(res, env).returncode == 0
    assert old.is_dir()


def test_start_removes_old_folders_when_no_console_runs(tmp_path):
    res, data, env, log = _setup(tmp_path)
    old = data / "app" / "1.2.0-old"
    old.mkdir(parents=True)
    assert _run(res, env).returncode == 0
    assert not old.exists()
    assert (data / "app" / BUILD).is_dir()


def test_start_refuses_an_empty_build(tmp_path):
    res, data, env, log = _setup(tmp_path)
    (res / "app" / "console-build").write_text("\n")
    old = data / "app" / "1.2.0-old"
    old.mkdir(parents=True)
    out = _run(res, env)
    assert out.returncode == 1
    assert "could not be copied" in out.stdout
    assert old.is_dir()
    assert not log.exists()


def test_start_with_an_old_data_folder(tmp_path):
    res, data, env, log = _setup(tmp_path)
    (data / "sets" / "demo").mkdir(parents=True)
    (data / "sets" / "demo" / "questions.yaml").write_text("q")
    (data / "runs").mkdir()
    (data / "bin").mkdir()
    (data / "bin" / "cloudflared").write_text("c")
    assert _run(res, env).returncode == 0
    assert (data / "sets" / "demo" / "questions.yaml").read_text() == "q"
    assert (data / "runs").is_dir()
    assert (data / "bin" / "cloudflared").read_text() == "c"


def test_app_program_opens_terminal_with_start_command():
    raw = PROGRAM.read_bytes()
    assert b"\r" not in raw
    text = raw.decode("utf-8")
    assert text.startswith("#!/bin/bash\n")
    assert "open -a Terminal" in text and "../Resources" in text and "start.command" in text


def test_no_simplified_in_quick_start_zh():
    text = QUICK_ZH.read_text(encoding="utf-8")
    assert not sorted({c for c in text if c in SIMPLIFIED_ONLY})
    assert "，" in text and "：" in text  # Taiwan full-width punctuation


def test_quick_start_en_is_english_only_and_covers_the_steps():
    text = QUICK_EN.read_text(encoding="utf-8")
    assert "**中文**" in text  # the language button is named as the screen shows it
    assert not any("　" <= c <= "鿿" or "＀" <= c <= "￯" for c in text.replace("**中文**", ""))
    for needed in ("Extract All", "OneDrive", "More info", "Run anyway", "-mac.zip", "winget install --id Cloudflare.cloudflared",
                   "brew install cloudflared", "Claude Code", "Antigravity", "API", "/releases"):
        assert needed in text, needed
    import re
    prose = re.sub(r"```.*?```", "", text, flags=re.S)  # shell lines in code blocks use $ for variables
    assert "$" not in prose  # no money amounts


def test_quick_start_zh_covers_the_steps():
    text = QUICK_ZH.read_text(encoding="utf-8")
    for needed in ("OneDrive", "SmartScreen", "winget install --id Cloudflare.cloudflared", "brew install cloudflared",
                   "Claude Code", "Antigravity", "API", "/releases"):
        assert needed in text, needed


def test_quick_starts_match_the_mac_app():
    root = CONSOLE.parent
    pages = [(QUICK_EN, "**Simple-ARS Console**"), (QUICK_ZH, "Simple-ARS Console"),
             (root / "site" / "console-quick-start.html", "<b>Simple-ARS Console</b>"),
             (root / "site" / "zh-tw" / "console-quick-start.html", "Simple-ARS Console")]
    for page, label in pages:
        text = page.read_text(encoding="utf-8")
        for want in ("-mac.zip", "-windows.zip", label):
            assert want in text, (page.name, want)
        for gone in (".command", "Open Anyway", "強制打開", "隱私權與安全性", "Privacy & Security",
                     "Privacy &amp; Security", "right-click **Start", "right-click <b>Start"):
            assert gone not in text, (page.name, gone)


def test_quick_starts_explain_removing_everything():
    repo = CONSOLE.parent
    for path in (QUICK_EN, QUICK_ZH, repo / "site" / "console-quick-start.html",
                 repo / "site" / "zh-tw" / "console-quick-start.html"):
        text = path.read_text(encoding="utf-8")
        for needed in ("%APPDATA%", "~/Library/Application Support", "uv cache clean", "python dir", "tool dir",
                       "uvx.exe", "uvw.exe", "~/.local/bin/uvx", "sets", "runs"):
            assert needed in text, (path.name, needed)
    for path in (repo / "site" / "console-quick-start.html", repo / "site" / "zh-tw" / "console-quick-start.html"):
        text = path.read_text(encoding="utf-8")
        assert 'href="#remove"' in text and '<section id="remove">' in text, path.name
