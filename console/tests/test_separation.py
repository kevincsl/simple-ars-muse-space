import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ALLOWED = {"tools/release.py", "tests/test_release.py", "CLAUDE.md"}


def test_nothing_outside_console_mentions_it():
    r = subprocess.run(
        ["git", "grep", "-l", "-E", "console/|simple-ars-console|simple_ars_console",
         "--", ".", ":(exclude)console"],
        cwd=REPO, capture_output=True, text=True,
    )
    assert r.returncode in (0, 1), r.stderr
    mentions = set(r.stdout.split())
    assert mentions <= ALLOWED, mentions - ALLOWED


@pytest.mark.slow
def test_core_works_without_console(tmp_path):
    if shutil.which("uv") is None or shutil.which("git") is None:
        pytest.skip("uv and git are needed")
    arc = subprocess.run(["git", "archive", "HEAD"], cwd=REPO, capture_output=True)
    assert arc.returncode == 0, arc.stderr
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=arc.stdout, check=True)
    shutil.rmtree(tmp_path / "console")
    sync = subprocess.run(["uv", "sync", "--locked"], cwd=tmp_path, capture_output=True, text=True)
    if sync.returncode != 0:
        if any(w in sync.stderr.lower() for w in ("failed to fetch", "dns error", "error sending request", "network is unreachable")):
            pytest.skip("uv cannot reach the network: " + sync.stderr.strip()[-200:])
        pytest.fail(sync.stderr)
    t = subprocess.run(["uv", "run", "pytest", "-q", "-x", "tests/test_questions.py"],
                       cwd=tmp_path, capture_output=True, text=True)
    assert t.returncode == 0, t.stdout + t.stderr
