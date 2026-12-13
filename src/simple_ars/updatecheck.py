"""Check once at start whether a newer simple-ars release exists (decisions.md Q47). Check only, never update.

The version on GitHub's main branch changes only when tools/release.py makes a release, so main's
pyproject.toml always holds the latest release. Any failure (offline, blocked, slow) is silent.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Awaitable, Callable

import httpx

URL = "https://raw.githubusercontent.com/samsonchen/simple-ars/main/pyproject.toml"
CHANGELOG_URL = "https://github.com/samsonchen/simple-ars/blob/main/CHANGELOG.md"
TIMEOUT_S = 3.0
ENV_OFF = "SIMPLE_ARS_NO_UPDATE_CHECK"
MARKER = "UPDATE_AVAILABLE_JSON"
_VERSION_RE = re.compile(r"^\d+(\.\d+){0,3}$")

Fetch = Callable[[str, float], Awaitable[str]]


async def _fetch(url: str, timeout: float) -> str:
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        r = await client.get(url, headers={"User-Agent": "simple-ars-update-check"})
        r.raise_for_status()
        return r.text


def parse_version(v: str) -> tuple[int, ...] | None:
    v = v.strip()
    return tuple(int(p) for p in v.split(".")) if _VERSION_RE.match(v) else None


async def latest_version(fetch: Fetch = _fetch, timeout: float = TIMEOUT_S) -> str | None:
    """The latest released version, or None when it can't be read for any reason."""
    try:
        version = tomllib.loads(await fetch(URL, timeout))["project"]["version"]
    except Exception:
        return None
    return version if isinstance(version, str) and parse_version(version) else None


def newer(current: str, latest: str | None) -> bool:
    a, b = parse_version(current), parse_version(latest or "")
    return a is not None and b is not None and b > a


def message(current: str, latest: str) -> list[str]:
    """The terminal lines: a marker line for launchers, then the same in plain words."""
    return [
        f"{MARKER} {json.dumps({'current': current, 'latest': latest})}",
        f"simple-ars {latest} is available (you have {current}). To update (not during a talk): run `git pull` in the simple-ars "
        f"folder. What's new: {CHANGELOG_URL}",
    ]


async def check(current: str, log: Callable[[str], None], fetch: Fetch = _fetch) -> str | None:
    """Print the lines when a newer release exists; return the latest version found (or None)."""
    latest = await latest_version(fetch)
    if latest is not None and newer(current, latest):
        for line in message(current, latest):
            log(line)
    return latest
