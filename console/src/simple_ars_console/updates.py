"""A notice when a newer console exists. Check only, never update; silent on any failure."""

import json
import re
import urllib.request
from collections.abc import Callable

URL = "https://api.github.com/repos/samsonchen/simple-ars/releases"
TIMEOUT_S = 5.0
USER_AGENT = "simple-ars-console"
_TAG = re.compile(r"^console-v(\d+(?:\.\d+){1,3})$")
_VERSION = re.compile(r"^(\d+(?:\.\d+)*)(?:\.?dev\d*)?$")


def fetch(url: str, timeout: float) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def _key(v: str) -> tuple[tuple[int, ...], int] | None:
    """Sort key: numbers, then 0 for a dev build (older than the same release), 1 for a release."""
    m = _VERSION.match(v.strip())
    if not m:
        return None
    return tuple(int(p) for p in m.group(1).split(".")), 0 if "dev" in v else 1


def newer(current: str, latest: str | None) -> bool:
    a, b = _key(current), _key(latest or "")
    if a is None or b is None:
        return False
    pad = max(len(a[0]), len(b[0]))
    pa, pb = a[0] + (0,) * (pad - len(a[0])), b[0] + (0,) * (pad - len(b[0]))
    return (pb, b[1]) > (pa, a[1])


def latest(fetch_fn: Callable[[str, float], str] = fetch) -> str | None:
    """The newest released console version, or None when it can't be read for any reason."""
    try:
        best: str | None = None
        for rel in json.loads(fetch_fn(URL, TIMEOUT_S)):
            if rel.get("draft") or rel.get("prerelease"):
                continue
            m = _TAG.match(str(rel.get("tag_name", "")))
            if m and (best is None or newer(best, m.group(1))):
                best = m.group(1)
        return best
    except Exception:
        return None
