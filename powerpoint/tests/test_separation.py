import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ALLOWED = {".github/workflows/pages.yml", "site/index.html", "site/zh-tw/index.html",
           "tools/release.py", "tests/test_release.py", "CLAUDE.md", "CHANGELOG.md"}


def _grep(pattern: str, *paths: str) -> set[str]:
    r = subprocess.run(["git", "grep", "-l", "-E", pattern, "--", *paths],
                       cwd=REPO, capture_output=True, text=True)
    assert r.returncode in (0, 1), r.stderr
    return set(r.stdout.split())


def test_nothing_outside_mentions_it():
    # not the skill folder make-ars-in-powerpoint/, nor Microsoft's .../office/powerpoint/... names in a deck
    mentions = _grep("(^|[^-/]|^/|[^c]e/|[^e]/)powerpoint/|simple-ars-powerpoint|simple_ars_powerpoint",
                     ".", ":(exclude)powerpoint", ":(exclude)console")
    assert mentions <= ALLOWED, mentions - ALLOWED


def test_no_console_words_inside():
    # the design and plan under docs/superpowers name the console while describing this rule
    pattern = "|".join(["console" + "/", "simple-ars" + "-console", "simple_ars" + "_console"])
    mentions = _grep(pattern, "powerpoint", ":(exclude)powerpoint/docs/superpowers")
    assert mentions == set()


NETWORK_WORDS = ("failed to fetch", "dns error", "error sending request", "network is unreachable",
                 "could not connect", "connection refused", "timed out")


def _skip_if_offline(result: subprocess.CompletedProcess) -> None:
    if result.returncode != 0 and any(w in result.stderr.lower() for w in NETWORK_WORDS):
        pytest.skip("uv cannot reach the network: " + result.stderr.strip()[-200:])


@pytest.mark.slow
def test_core_works_without_powerpoint(tmp_path):
    """The committed repo without powerpoint/ still syncs and passes its own tests."""
    if shutil.which("uv") is None or shutil.which("git") is None:
        pytest.skip("uv and git are needed")
    arc = subprocess.run(["git", "archive", "HEAD"], cwd=REPO, capture_output=True)
    assert arc.returncode == 0, arc.stderr
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=arc.stdout, check=True)
    shutil.rmtree(tmp_path / "powerpoint")
    sync = subprocess.run(["uv", "sync", "--locked"], cwd=tmp_path, capture_output=True, text=True)
    _skip_if_offline(sync)
    assert sync.returncode == 0, sync.stderr
    t = subprocess.run(["uv", "run", "pytest", "-q", "-m", "not slow"], cwd=tmp_path,
                       capture_output=True, text=True)
    assert t.returncode == 0, t.stdout[-3000:] + t.stderr[-2000:]
