import asyncio

import httpx
import pytest

from simple_ars import updatecheck
from simple_ars.__main__ import parse_args, update_check_wanted

PYPROJECT = '[project]\nname = "simple-ars"\nversion = "{v}"\n'


def fake(text=None, exc=None):
    calls = []

    async def fetch(url, timeout):
        calls.append((url, timeout))
        if exc:
            raise exc
        return text

    fetch.calls = calls
    return fetch


def run_check(current, fetch):
    lines = []
    latest = asyncio.run(updatecheck.check(current, lines.append, fetch))
    return latest, lines


def test_newer_release_prints_marker_and_plain_line():
    fetch = fake(PYPROJECT.format(v="1.6.0"))
    latest, lines = run_check("1.5.1", fetch)
    assert latest == "1.6.0"
    assert lines[0] == 'UPDATE_AVAILABLE_JSON {"current": "1.5.1", "latest": "1.6.0"}'
    assert "simple-ars 1.6.0 is available (you have 1.5.1)" in lines[1] and "git pull" in lines[1]
    assert fetch.calls == [(updatecheck.URL, updatecheck.TIMEOUT_S)]


@pytest.mark.parametrize("latest", ["1.5.1", "1.5.0", "1.4.9"])
def test_same_or_older_says_nothing(latest):
    assert run_check("1.5.1", fake(PYPROJECT.format(v=latest)))[1] == []


def test_versions_compare_as_numbers():
    assert updatecheck.newer("1.9.0", "1.10.0") and not updatecheck.newer("1.10.0", "1.9.0")


@pytest.mark.parametrize("fetch", [
    fake(exc=httpx.ConnectError("blocked")),
    fake(exc=httpx.ReadTimeout("slow")),
    fake(exc=httpx.HTTPStatusError("404", request=None, response=None)),
    fake("<html>not toml</html>"),
    fake('[project]\nname = "x"\n'),
    fake(PYPROJECT.format(v="2.0.0-beta")),
])
def test_any_failure_is_silent(fetch):
    assert run_check("1.5.1", fetch) == (None, [])


def test_unknown_installed_version_says_nothing():
    assert run_check("", fake(PYPROJECT.format(v="9.0.0")))[1] == []


def test_switches(monkeypatch):
    monkeypatch.delenv(updatecheck.ENV_OFF, raising=False)
    assert update_check_wanted(parse_args(["q.yaml"]))
    assert not update_check_wanted(parse_args(["q.yaml", "--no-update-check"]))
    monkeypatch.setenv(updatecheck.ENV_OFF, "1")
    assert not update_check_wanted(parse_args(["q.yaml"]))
    monkeypatch.setenv(updatecheck.ENV_OFF, "0")
    assert update_check_wanted(parse_args(["q.yaml"]))
