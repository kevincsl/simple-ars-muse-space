import json

from simple_ars_console import updates


def releases(*items):
    return lambda url, timeout: json.dumps([
        {"tag_name": t, **extra} for t, extra in items])


def test_update_latest_picks_console_tags_only():
    fetch = releases(("v1.7.0", {}), ("console-v1.0.1", {}), ("console-v1.0.10", {}), ("console-v1.0.2", {}),
                     ("console-v2.0.0", {"draft": True}), ("console-v3.0.0", {"prerelease": True}))
    assert updates.latest(fetch) == "1.0.10"
    assert updates.latest(releases(("v1.0.0", {}))) is None


def test_update_silent_on_error():
    def boom(url, timeout):
        raise OSError("offline")
    assert updates.latest(boom) is None
    assert updates.latest(lambda u, t: "not json") is None
    assert updates.latest(lambda u, t: '{"a": 1}') is None


def test_dev_version_older():
    assert updates.newer("1.0.0.dev0", "1.0.0")
    assert updates.newer("1.0.0", "1.0.1")
    assert not updates.newer("1.0.0", "1.0.0")
    assert not updates.newer("1.0.1", "1.0.0")
    assert not updates.newer("1.0.0", None)
    assert not updates.newer("garbage", "1.0.0")
