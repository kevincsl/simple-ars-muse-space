import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ALLOWED = {"tools/release.py", "tests/test_release.py", "CLAUDE.md", "CHANGELOG.md",
           # the root README's short console section links to console/README.md
           "README.md",
           # the console's own web pages
           "site/console.html", "site/console-quick-start.html",
           "site/zh-tw/console.html", "site/zh-tw/console-quick-start.html",
           # the PowerPoint add-in's design and plan name the console files its console task changes
           "powerpoint/docs/superpowers/specs/2026-12-19-powerpoint-addin-design.md",
           "powerpoint/docs/superpowers/plans/2026-12-19-powerpoint-addin.md",
           # issue #5: the Pinggy and agent-mode design has a console part, and the agent contract documents the
           # console's local API for AI agents
           "docs/superpowers/specs/2026-12-21-pinggy-agent-design.md", "docs/for-ai-agents.md"}
# issue #6: the Muse space docs (maintained by Muse) install the console from the clone and host its page
# C24: the guide for any AI agent that hosts the console's page sits next to them
ALLOWED_FOLDERS = ("docs/muse-space/", "docs/agent-hosting/")


def test_nothing_outside_console_mentions_it():
    r = subprocess.run(
        ["git", "grep", "-l", "-E", "console/|simple-ars-console|simple_ars_console",
         "--", ".", ":(exclude)console"],
        cwd=REPO, capture_output=True, text=True,
    )
    assert r.returncode in (0, 1), r.stderr
    mentions = {m for m in r.stdout.split() if not m.startswith(ALLOWED_FOLDERS)}
    assert mentions <= ALLOWED, mentions - ALLOWED


NETWORK_WORDS = ("failed to fetch", "dns error", "error sending request", "network is unreachable",
                 "could not connect", "connection refused", "timed out")


def _skip_if_offline(result: subprocess.CompletedProcess) -> None:
    if result.returncode != 0 and any(w in result.stderr.lower() for w in NETWORK_WORDS):
        pytest.skip("uv cannot reach the network: " + result.stderr.strip()[-200:])


@pytest.fixture(scope="module")
def core_copy(tmp_path_factory):
    """The committed repo without console/, in a scratch folder."""
    if shutil.which("uv") is None or shutil.which("git") is None:
        pytest.skip("uv and git are needed")
    folder = tmp_path_factory.mktemp("core")
    arc = subprocess.run(["git", "archive", "HEAD"], cwd=REPO, capture_output=True)
    assert arc.returncode == 0, arc.stderr
    subprocess.run(["tar", "-x", "-C", str(folder)], input=arc.stdout, check=True)
    shutil.rmtree(folder / "console")
    return folder


@pytest.mark.slow
def test_core_works_without_console(core_copy):
    sync = subprocess.run(["uv", "sync", "--locked"], cwd=core_copy, capture_output=True, text=True)
    _skip_if_offline(sync)
    assert sync.returncode == 0, sync.stderr
    t = subprocess.run(["uv", "run", "pytest", "-q"], cwd=core_copy, capture_output=True, text=True)
    assert t.returncode == 0, t.stdout[-3000:] + t.stderr[-2000:]


@pytest.mark.slow
def test_core_installs_into_a_fresh_venv(core_copy, tmp_path):
    venv = tmp_path / "venv"
    made = subprocess.run(["uv", "venv", "-q", str(venv)], capture_output=True, text=True)
    assert made.returncode == 0, made.stderr
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    inst = subprocess.run(["uv", "pip", "install", "-q", "--python", str(python), "-e", str(core_copy)],
                          capture_output=True, text=True)
    _skip_if_offline(inst)
    assert inst.returncode == 0, inst.stderr
    exe = venv / ("Scripts/simple-ars.exe" if os.name == "nt" else "bin/simple-ars")
    check = subprocess.run([str(exe), "--check", "questions/sample.yaml"], cwd=core_copy,
                           capture_output=True, text=True)
    assert check.returncode == 0 and "OK" in check.stdout, check.stdout + check.stderr
