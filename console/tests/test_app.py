import base64
import io
import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from simple_ars_console.settings import Settings, read_env
from simple_ars_console import MIN_CORE_VERSION
from simple_ars_console import app as app_module
from simple_ars_console.aidetect import AiStatus
from simple_ars_console.classrun import ClassRun
from simple_ars_console.filedialog import NoDialog
from simple_ars_console.paths import data_dir
from simple_ars_console.sets import SetStore
from test_classrun import FAST, FakePopen
from test_samples import make_samples
from tunnelzip_util import HOST, ID, JSON, YML, good_zip, make_zip

BASE = "http://127.0.0.1:8300"
H = {"X-Console": "1"}


async def no_ai(env, api=None):
    return AiStatus()


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def wait(cond, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = cond()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("timed out")


@pytest.fixture
def data(tmp_path):
    return data_dir(str(tmp_path / "data"))


@pytest.fixture
def client(data):
    app = app_module.create_app(data, detect=no_ai)
    c = TestClient(app, base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    return c


@pytest.fixture
def has_cloudflared(monkeypatch):
    """cloudflared counts as installed, whatever this machine has (a class start without it is refused)."""
    monkeypatch.setattr(app_module.cloudflared, "find", lambda data, which=None: Path("/usr/bin/cloudflared"))


def post(c, path, body=None):
    return c.post(path, json=body or {}, headers=H)


# ---- who may talk to the console --------------------------------------------------------------------------

def test_post_without_header_refused(client):
    r = client.post("/api/sets/create", json={"title": "A", "language": "en"})
    assert r.status_code == 403 and r.json()["error"] == "forbidden"
    assert post(client, "/api/sets/create", {"title": "A", "language": "en"}).status_code == 200


def test_bad_host_refused(client):
    for host in ("evil.example:8300", "127.0.0.1:9999", "127.0.0.1", "localhost.evil.example:8300"):
        r = client.get("/api/state", headers={"Host": host})
        assert r.status_code == 403, host
        assert r.json()["error"] == "forbidden"
    assert client.get("/", headers={"Host": "evil.example:8300"}).status_code == 403
    assert client.get("/api/state", headers={"Host": "localhost:8300"}).status_code == 200


def test_cross_site_form_post_refused(client):
    r = client.post("/api/sets/create", content="title=A&language=en",
                    headers={**H, "Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 403
    r = client.post("/api/sets/create", content='{"title": "A", "language": "en"}',
                    headers={**H, "Content-Type": "text/plain"})
    assert r.status_code == 403
    assert client.get("/api/state").json()["sets"] == []


def test_no_cors_no_cookies_no_framing(client):
    r = client.get("/api/state", headers={"Origin": "http://evil.example"})
    assert not any(k.lower().startswith("access-control-") for k in r.headers)
    assert "set-cookie" not in r.headers
    assert r.headers["x-frame-options"] == "DENY"
    r = client.options("/api/sets/create", headers={"Origin": "http://evil.example",
                                                    "Access-Control-Request-Method": "POST"})
    assert r.status_code == 403


def test_body_too_large_refused(client, monkeypatch):
    monkeypatch.setattr(app_module, "MAX_BODY", 1000)
    r = post(client, "/api/import", {"filename": "a.yaml", "data": "A" * 2000})
    assert r.status_code == 413 and r.json()["error"] == "too_large"


# ---- versions and look -------------------------------------------------------------------------------------

def test_healthz(client):
    j = client.get("/api/healthz").json()
    assert j["ok"] is True and j["app"] == "simple-ars-console"
    assert j["version"] and j["core_version"]
    assert j["core_ok"] is app_module.version_at_least(j["core_version"], MIN_CORE_VERSION)


def test_core_version_too_old_reported(client, monkeypatch):
    monkeypatch.setattr(app_module, "core_version", lambda: "1.5.0")
    j = client.get("/api/healthz").json()
    assert j["core_version"] == "1.5.0" and j["core_ok"] is False
    assert client.get("/api/state").json()["versions"]["core_ok"] is False


def test_version_compare():
    assert app_module.version_at_least("1.6.0", "1.6.0")
    assert app_module.version_at_least("1.10.0", "1.6.0")
    assert not app_module.version_at_least("1.5.9", "1.6.0")
    assert not app_module.version_at_least("1.6.0.dev0", "1.6.0")
    assert not app_module.version_at_least("unknown", "1.6.0")


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "<html" in r.text.lower()


# ---- opening folders ---------------------------------------------------------------------------------------

def test_open_refuses_paths_outside_data(client, data, monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(app_module, "open_path", lambda p: opened.append(Path(p)))
    run = data / "runs" / "20261214-100000"
    run.mkdir()
    (run / "report.pdf").write_bytes(b"%PDF")
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    for body in ({"what": "results", "path": str(outside)},
                 {"what": "results", "path": str(data / "runs" / ".." / "sets")},
                 {"what": "results", "path": str(data)},
                 {"what": "report", "path": str(tmp_path / "x.pdf")},
                 {"what": "report", "path": "/etc/passwd"}):
        r = post(client, "/api/open", body)
        assert r.status_code == 400 and r.json()["error"] == "outside_data", body
    (run / "tool.sh").write_text("echo hi\n")
    assert post(client, "/api/open", {"what": "report", "path": str(run / "tool.sh")}).json()["error"] == "outside_data"
    nested = run / "20261214-110000"
    nested.mkdir()
    other = data / "runs" / "notes"
    other.mkdir()
    for folder in (nested, other):
        assert post(client, "/api/open", {"what": "results", "path": str(folder)}).json()["error"] == "outside_data"
    link = data / "runs" / "20261214-120000"
    link.symlink_to(outside)
    assert post(client, "/api/open", {"what": "results", "path": str(link)}).json()["error"] == "outside_data"
    assert opened == []
    assert post(client, "/api/open", {"what": "results", "path": str(run)}).status_code == 200
    assert post(client, "/api/open", {"what": "report", "path": str(run / "report.pdf")}).status_code == 200
    assert post(client, "/api/open", {"what": "logs"}).status_code == 200
    assert post(client, "/api/open", {"what": "data"}).status_code == 200
    assert post(client, "/api/open", {"what": "anything"}).status_code == 400
    assert [p.resolve() for p in opened] == [run.resolve(), (run / "report.pdf").resolve(),
                                              (data / "logs").resolve(), data.resolve()]


# ---- state and settings ------------------------------------------------------------------------------------

def test_state_shape(client):
    j = client.get("/api/state").json()
    assert set(j) >= {"sets", "class", "ai", "proposal", "settings", "ai_env", "update", "recovery",
                      "cloudflared", "report", "versions", "tunnel_check"}
    assert j["ai"] == {"state": "done", "chosen": "none", "available": [], "details": {}, "picked": "none",
                       "wanted": None, "missing": [], "api": "anthropic"}
    assert j["class"]["state"] == "idle"
    assert j["proposal"]["state"] == "idle"
    assert j["settings"] == {"ui_language": None, "ai": None, "tunnel": "quick", "public_url": "",
                             "tunnel_config": "", "public_port": 8000, "presenter_key": "",
                             "engine_port": j["settings"]["engine_port"], "update_check": True,
                             "sets_dir": "", "open_folder": "", "agent_mode": False,
                             "allow_cloudflared_download": None, "allowed_tunnels": None}
    assert j["ai_env"]["key_set"] is False
    assert j["update"] is None and j["recovery"] is None
    assert set(j["cloudflared"]) >= {"found", "state", "done", "total", "error"}
    assert j["report"]["state"] == "idle"
    assert set(j["welcome"]) == {"ask_language", "ask_samples"}


def test_update_notice_in_state(data):
    app = app_module.create_app(data, detect=no_ai, update_notice=lambda: "1.2.0")
    assert TestClient(app, base_url=BASE).get("/api/state").json()["update"] == "1.2.0"


def test_ai_checking_then_picked(data):
    gate = []

    async def slow(env, api=None):
        import asyncio
        while not gate:
            await asyncio.sleep(0.02)
        return AiStatus(chosen="claude", available=["claude", "openai"])

    c = TestClient(app_module.create_app(data, detect=slow), base_url=BASE)
    assert c.get("/api/state").json()["ai"]["state"] == "checking"
    gate.append(1)
    ai = wait(lambda: (a := c.get("/api/state").json()["ai"])["state"] == "done" and a)
    assert ai["picked"] == "claude"
    assert post(c, "/api/settings", {"ai": "openai"}).status_code == 200
    assert c.get("/api/state").json()["ai"]["picked"] == "openai"


def test_unavailable_choice_is_not_replaced(data):
    seen = []

    async def claude(env, api=None):
        seen.append(api)
        return AiStatus(chosen="claude", available=["claude"], missing=["antigravity"])

    store = SetStore(data)
    stem = store.create("Week 1", "en")
    fake = FakePopen()
    cr = ClassRun(data, store, popen=fake, **FAST)
    c = TestClient(app_module.create_app(data, detect=claude, classrun=cr), base_url=BASE)
    try:
        wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
        assert post(c, "/api/settings", {"ai": "codex", "tunnel": "none"}).status_code == 200
        assert post(c, "/api/settings", {"ai": "antigravity", "tunnel": "none"}).status_code == 200
        ai = c.get("/api/state").json()["ai"]
        assert ai["picked"] == "none" and ai["wanted"] == "antigravity" and ai["chosen"] == "claude"
        assert post(c, "/api/ai/propose", {"mode": "create", "prompt": "x"}).json()["error"] == "no_ai"
        assert post(c, "/api/class/start", {"stem": stem}).status_code == 200
        wait(lambda: c.get("/api/state").json()["class"]["state"] == "running")
        cmd = fake.engine_calls()[0][0]
        assert cmd[cmd.index("--ai") + 1] == "none"
        post(c, "/api/class/stop")
        wait(lambda: c.get("/api/state").json()["class"]["state"] == "finished")
        # a chosen API kind is the one tested
        assert post(c, "/api/settings", {"ai": "openai"}).status_code == 200
        post(c, "/api/ai/check")
        wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done" and seen[-1] == "openai")
        assert post(c, "/api/settings", {"ai": None}).status_code == 200
        assert c.get("/api/state").json()["ai"]["picked"] == "claude"  # back to automatic
    finally:
        for p in fake.procs:
            if p.poll() is None:
                p.kill()


def test_settings_saved_and_validated(client, data):
    r = post(client, "/api/settings", {"ui_language": "zh-TW", "tunnel": "public_url",
                                       "public_url": "https://ars.example.org"})
    assert r.status_code == 200
    s = client.get("/api/state").json()["settings"]
    assert s["ui_language"] == "zh-TW" and s["tunnel"] == "public_url"
    assert '"zh-TW"' in (data / "settings.json").read_text(encoding="utf-8")
    assert post(client, "/api/sets/create", {"title": "A", "language": "zh-CN"}).json()["error"] == "bad_request"
    for bad in ({"ui_language": "zh-CN"}, {"tunnel": "ngrok"}, {"ai": "gpt"}, {"update_check": "yes"},
                {"nonsense": 1}):
        r = post(client, "/api/settings", bad)
        assert r.status_code == 400 and r.json()["error"] == "bad_request", bad
    assert post(client, "/api/settings", {"ui_language": None}).status_code == 200
    assert client.get("/api/state").json()["settings"]["ui_language"] is None


def test_ai_env_key_never_echoed(client, data):
    r = post(client, "/api/settings/ai-env", {"base_url": "https://api.example.org/v1", "api_key": "sk-SECRET",
                                              "model": "m1"})
    assert r.status_code == 200 and "sk-SECRET" not in r.text
    j = client.get("/api/state")
    assert "sk-SECRET" not in j.text
    env = j.json()["ai_env"]
    assert env["key_set"] is True and env["model"] == "m1" and env["base_url"] == "https://api.example.org/v1"
    assert "sk-SECRET" in (data / ".env").read_text(encoding="utf-8")
    post(client, "/api/settings/ai-env", {"model": "m2"})  # no api_key: the key is kept
    assert "sk-SECRET" in (data / ".env").read_text(encoding="utf-8")
    post(client, "/api/settings/ai-env", {"api_key": ""})
    assert client.get("/api/state").json()["ai_env"]["key_set"] is False
    r = post(client, "/api/settings/ai-env", {"model": "a\nb"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"


# ---- sets --------------------------------------------------------------------------------------------------

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63f8"
                    "cfc0f01f0005000201ffa7c2d6f30000000049454e44ae426082")


def test_set_crud_through_api(client, data):
    stem = post(client, "/api/sets/create", {"title": "Week 1", "language": "en"}).json()["stem"]
    assert stem == "Week 1"
    one = client.get("/api/sets/get", params={"stem": stem}).json()
    assert one["data"]["title"] == "Week 1" and one["check"]["ok"] is True and one["locked"] is False
    assert isinstance(one["stamp"], str) and isinstance(one["modified"], float)
    data_ = one["data"]
    data_["questions"][0]["title"] = "How are you?"
    r = post(client, "/api/sets/save", {"stem": stem, "data": data_, "expected": one["stamp"]})
    assert r.status_code == 200 and r.json()["check"]["ok"] is True and r.json()["stamp"] != one["stamp"]
    assert client.get("/api/sets/get", params={"stem": stem}).json()["data"]["questions"][0]["title"] == "How are you?"
    assert len(list((data / "backups" / stem).glob("*.yaml"))) == 1

    broken = {**data_, "questions": []}
    r = post(client, "/api/sets/check", {"stem": stem, "data": broken})
    assert r.json()["ok"] is False and r.json()["errors"]
    assert post(client, "/api/sets/check", {"stem": stem}).json()["ok"] is True  # the saved file is unchanged

    path = post(client, "/api/sets/picture", {"stem": stem, "name": "cat.png", "data": b64(PNG)}).json()["path"]
    assert path == f"figures/{stem}/cat.png"
    r = client.get("/api/sets/picture", params={"stem": stem, "path": path})
    assert r.status_code == 200 and r.content == PNG
    assert client.get("/api/sets/picture", params={"stem": stem, "path": "../../settings.json"}).status_code == 404
    r = post(client, "/api/sets/picture", {"stem": stem, "name": "x.png", "data": b64(b"not a picture")})
    assert r.status_code == 400 and r.json()["error"] == "bad_picture"

    copy = post(client, "/api/sets/duplicate", {"stem": stem}).json()["stem"]
    assert copy == "Week 1 copy"
    assert client.get("/api/state").json()["sets"] == [
        {"stem": stem, "title": "Week 1", "name": stem, "folder": "", "locked": False},
        {"stem": copy, "title": "Week 1 copy", "name": copy, "folder": "", "locked": False}]
    assert post(client, "/api/sets/delete", {"stem": copy}).status_code == 200
    assert [s["stem"] for s in client.get("/api/state").json()["sets"]] == [stem]

    for route in ("/api/sets/save", "/api/sets/delete", "/api/sets/duplicate", "/api/sets/check"):
        body = {"stem": "no-such-set", **({"data": data_} if route.endswith(("save", "check")) else {})}
        r = post(client, route, body)
        assert r.status_code == 404 and r.json()["error"] == "set_not_found", route
    r = post(client, "/api/sets/delete", {"stem": "../sets"})
    assert r.status_code == 404 and r.json()["error"] == "set_not_found"
    assert client.get("/api/sets/get", params={"stem": "no-such-set"}).json()["error"] == "set_not_found"


def test_save_with_an_old_stamp_is_refused(client, data):
    stem = post(client, "/api/sets/create", {"title": "T", "language": "en"}).json()["stem"]
    one = client.get("/api/sets/get", params={"stem": stem}).json()
    path = data / "sets" / "T.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "# changed by the sync\n", encoding="utf-8")
    r = post(client, "/api/sets/save", {"stem": stem, "data": one["data"], "expected": one["stamp"]})
    assert r.status_code == 409 and r.json()["error"] == "set_changed"
    assert path.read_text(encoding="utf-8").endswith("# changed by the sync\n")
    r = post(client, "/api/sets/save", {"stem": stem, "data": one["data"]})  # Save anyway
    assert r.status_code == 200


def _real_png() -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, "PNG")
    return buf.getvalue()


def test_a_set_in_a_folder_round_trips(client, data):
    sets = data / "sets"
    PNG = _real_png()
    assert post(client, "/api/folders/create", {"parent": "", "name": "生物"}).json() == {"path": "生物"}
    assert post(client, "/api/folders/create", {"parent": "生物", "name": "2026 秋"}).json() == {"path": "生物/2026 秋"}
    stem = post(client, "/api/sets/create", {"title": "T", "language": "en", "folder": "生物/2026 秋"}).json()["stem"]
    assert stem == "生物/2026 秋/T" and (sets / "生物" / "2026 秋" / "T.yaml").is_file()
    one = client.get("/api/sets/get", params={"stem": stem}).json()
    path = post(client, "/api/sets/picture", {"stem": stem, "name": "cat.png", "data": b64(PNG)}).json()["path"]
    assert path == "figures/T/cat.png"
    one["data"]["questions"][0]["image"] = path
    r = post(client, "/api/sets/save", {"stem": stem, "data": one["data"], "expected": one["stamp"]})
    assert r.status_code == 200 and r.json()["check"]["ok"] is True, r.json()["check"]
    assert client.get("/api/sets/picture", params={"stem": stem, "path": path}).content == PNG

    r = client.get("/api/export", params={"stem": stem})
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert "filename*=UTF-8''T.zip" in r.headers["content-disposition"]
    assert sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist()) == ["T.yaml", "figures/T/cat.png"]

    post(client, "/api/folders/create", {"parent": "", "name": "x"})
    post(client, "/api/sets/create", {"title": "T", "language": "en", "folder": "x"})
    r = post(client, "/api/import", {"filename": "T.zip", "data": b64(r.content), "folder": "x"})
    assert r.status_code == 200 and r.json()["stem"] == "x/T-2" and r.json()["check"]["ok"] is True
    assert (sets / "x" / "figures" / "T-2" / "cat.png").read_bytes() == PNG
    assert client.get("/api/sets/get", params={"stem": "x/T-2"}).json()["data"]["questions"][0]["image"] == \
        "figures/T-2/cat.png"

    listing = client.get("/api/folder", params={"path": "生物"}).json()
    assert listing["path"] == "生物" and listing["sets"] == []
    assert listing["folders"] == [{"name": "2026 秋", "path": "生物/2026 秋", "sets": 1, "sets_total": 1, "locked": False}]
    listing = client.get("/api/folder", params={"path": "生物/2026 秋"}).json()
    [one] = listing["sets"]
    assert one["stem"] == stem and one["name"] == "T" and one["folder"] == "生物/2026 秋" and one["title"] == "T"
    assert one["questions"] == 1 and one["locked"] is False and one["problem"] is None
    assert set(one) == {"stem", "name", "folder", "title", "questions", "language", "audience", "modified",
                        "scoreboards", "pages", "problem", "locked"}
    top = client.get("/api/folder").json()
    assert [f["name"] for f in top["folders"]] == ["x", "生物"] and top["sets"] == []
    assert client.get("/api/folder", params={"path": "no/such"}).json()["error"] == "not_found"
    assert client.get("/api/folder", params={"path": "../.."}).json()["error"] == "not_found"
    assert {s["stem"] for s in client.get("/api/state").json()["sets"]} == {stem, "x/T", "x/T-2"}


def test_rename_move_and_delete_through_api(client, data, monkeypatch):
    from simple_ars_console import trash
    monkeypatch.setattr(trash, "move", lambda p: shutil.rmtree(p) if Path(p).is_dir() else Path(p).unlink())
    sets = data / "sets"
    post(client, "/api/folders/create", {"name": "a"})
    stem = post(client, "/api/sets/create", {"title": "T", "language": "en"}).json()["stem"]
    r = post(client, "/api/sets/rename", {"stem": stem, "name": "Week/1"})
    assert r.status_code == 400 and r.json()["error"] == "name_refused" and '"/"' in r.json()["detail"]
    assert post(client, "/api/sets/rename", {"stem": stem, "name": "a"}).json()["error"] == "name_refused"
    assert post(client, "/api/sets/rename", {"stem": "nope", "name": "b"}).json()["error"] == "not_found"
    assert post(client, "/api/sets/rename", {"stem": stem, "name": "Week 1"}).json() == {"stem": "Week 1"}
    assert post(client, "/api/folders/create", {"parent": "", "name": "figures"}).json()["error"] == "name_refused"
    assert post(client, "/api/folders/create", {"parent": "nope", "name": "b"}).json()["error"] == "not_found"
    assert post(client, "/api/folders/rename", {"path": "a", "name": "b"}).json() == {"path": "b"}
    assert post(client, "/api/folders/rename", {"path": "a", "name": "c"}).json()["error"] == "not_found"

    other = post(client, "/api/sets/create", {"title": "Other", "language": "en", "folder": "b"}).json()["stem"]
    post(client, "/api/sets/create", {"title": "Other", "language": "en"})
    r = post(client, "/api/items/move", {"items": ["set:Week 1", "set:Other", "set:nope"], "dest": "b"})
    assert r.status_code == 200
    assert r.json() == {"done": ["set:Week 1"], "refused": [{"item": "set:Other", "reason": "a set with that name is already there"},
                                                          {"item": "set:nope", "reason": "not found"}]}
    assert (sets / "b" / "Week 1.yaml").is_file()
    assert post(client, "/api/items/move", {"items": ["set:Other"], "dest": "nope"}).json()["error"] == "not_found"

    client.app.state.console.store.lock(other)
    r = post(client, "/api/folders/rename", {"path": "b", "name": "c"})
    assert r.status_code == 409 and r.json()["error"] == "set_locked"
    r = post(client, "/api/items/delete", {"items": ["folder:b", "set:Other"]})
    assert r.json() == {"done": ["set:Other"], "refused": [{"item": "folder:b", "reason": "in use in class"}],
                        "pictures": False}
    client.app.state.console.store.unlock(other)
    assert post(client, "/api/items/delete", {"items": ["folder:b"]}).json() == {"done": ["folder:b"], "refused": [], "pictures": False}
    assert client.get("/api/state").json()["sets"] == []


def test_folders_list_and_folder_lock(client, data):
    assert client.get("/api/folders").json() == {"folders": [""]}
    post(client, "/api/folders/create", {"name": "b"})
    post(client, "/api/folders/create", {"parent": "b", "name": "c"})
    post(client, "/api/folders/create", {"name": "a"})
    assert client.get("/api/folders").json() == {"folders": ["", "a", "b", "b/c"]}
    stem = post(client, "/api/sets/create", {"title": "T", "language": "en", "folder": "b/c"}).json()["stem"]
    client.app.state.console.store.lock(stem)
    rows = {f["path"]: f["locked"] for f in client.get("/api/folder").json()["folders"]}
    assert rows == {"a": False, "b": True}


def test_open_folder_is_saved(client, data):
    post(client, "/api/folders/create", {"name": "生物"})
    assert post(client, "/api/sets/open_folder", {"path": "生物"}).json() == {"ok": True}
    assert client.get("/api/state").json()["settings"]["open_folder"] == "生物"
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["open_folder"] == "生物"
    assert post(client, "/api/sets/open_folder", {"path": ""}).json() == {"ok": True}
    assert client.get("/api/state").json()["settings"]["open_folder"] == ""
    r = post(client, "/api/sets/open_folder", {"path": "x" * 5000})
    assert r.status_code == 400


def test_chosen_folder_missing_answers_sets_dir_missing(data, tmp_path):
    chosen = tmp_path / "Dropbox" / "sets"
    chosen.mkdir(parents=True)
    c = TestClient(app_module.create_app(data, detect=no_ai), base_url=BASE)
    assert post(c, "/api/sets_dir/set", {"path": str(chosen), "mode": "use"}).status_code == 200
    chosen.rmdir()
    for path, body in (("/api/sets/create", {"title": "T", "language": "en"}),
                       ("/api/folders/create", {"name": "x"}),
                       ("/api/import", {"filename": "a.yaml", "data": b64(b"title: x\n")}),
                       ("/api/items/move", {"items": [], "dest": ""})):
        r = post(c, path, body)
        assert r.status_code == 409 and r.json()["error"] == "sets_dir_missing", path
    assert c.get("/api/folder").json()["error"] == "sets_dir_missing"
    assert c.get("/api/state").json()["sets"] == []


def test_import_export_through_api(client, data):
    yaml_text = "title: Imported\nlanguage: en\nquestions:\n  - id: q1  # first\n    type: text\n    title: Hi\n"
    r = post(client, "/api/import", {"filename": "my-set.yaml", "data": b64(yaml_text.encode())})
    assert r.status_code == 200
    j = r.json()
    assert j["stem"] == "my-set" and j["check"]["ok"] is True and j["had_comments"] is True

    r = client.get("/api/export", params={"stem": "my-set"})
    assert r.status_code == 200 and r.content.decode() == yaml_text
    assert 'filename="my-set.yaml"' in r.headers["content-disposition"]

    assert post(client, "/api/export/save", {"stem": "my-set"}).status_code in (404, 405)  # removed 2026-12-17

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil.yaml", "title: x\n")
    r = post(client, "/api/import", {"filename": "bad.zip", "data": b64(buf.getvalue())})
    assert r.status_code == 400 and r.json()["error"] == "import_refused" and "unsafe path" in r.json()["detail"]
    r = post(client, "/api/import", {"filename": "a.yaml", "data": "%%% not base64"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    r = post(client, "/api/import", {"filename": "a.yaml", "data": b64(b"title: x\n"), "folder": "nope"})
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    assert client.get("/api/export", params={"stem": "no-such-set"}).json()["error"] == "set_not_found"


# ---- AI proposals ------------------------------------------------------------------------------------------

class FakeProposals:
    def __init__(self):
        self.calls = []

    def status(self):
        return {"state": "idle", "round": 0, "mode": None, "target": None, "summary": "", "set": None,
                "check": None, "error": ""}

    def start(self, mode, prompt, target=None, attachments=None):
        self.calls.append(("start", mode, prompt, target, attachments))

    def revise(self, prompt, attachments=None):
        self.calls.append(("revise", prompt, attachments))

    def accept(self, folder=""):
        self.calls.append(("accept", folder))
        return "new-set"

    def discard(self):
        self.calls.append(("discard",))


def test_proposals_need_an_ai(client):
    r = post(client, "/api/ai/propose", {"mode": "create", "prompt": "a quiz"})
    assert r.status_code == 409 and r.json()["error"] == "no_ai"


def test_proposals_through_api(data):
    async def claude(env, api=None):
        return AiStatus(chosen="claude", available=["claude"])

    fake = FakeProposals()
    c = TestClient(app_module.create_app(data, detect=claude, proposals=fake), base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    att = [{"name": "page.png", "mime": "image/png", "data": b64(PNG)}]
    assert post(c, "/api/ai/propose", {"mode": "create", "prompt": "a quiz", "attachments": att}).status_code == 200
    _, mode, prompt, target, atts = fake.calls[0]
    assert (mode, prompt, target) == ("create", "a quiz", None) and atts[0].raw == PNG and atts[0].mime == "image/png"
    assert post(c, "/api/ai/revise", {"prompt": "shorter"}).status_code == 200
    assert post(c, "/api/ai/accept").json() == {"stem": "new-set"}
    assert post(c, "/api/ai/accept", {"folder": "a/b"}).json() == {"stem": "new-set"}
    assert post(c, "/api/ai/discard").status_code == 200
    assert [x[0] for x in fake.calls] == ["start", "revise", "accept", "accept", "discard"]
    assert fake.calls[2][1] == "" and fake.calls[3][1] == "a/b"


def test_change_proposal_cannot_be_accepted_once_a_class_uses_the_set(data):
    from simple_ars_console.aiq import Proposals

    async def claude(env, api=None):
        return AiStatus(chosen="claude", available=["claude"])

    def call_ai(text, attachments):
        return {"summary": "Changed.", "embed": [],
                "proposal_yaml": "title: New\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n"
                                 "    title: Yes?\n    options: [\"Yes\", \"No\"]\n"}

    store = SetStore(data)
    stem = store.create("Old", "en")
    proposals = Proposals(store, call_ai)
    c = TestClient(app_module.create_app(data, detect=claude, proposals=proposals), base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    assert post(c, "/api/ai/propose", {"mode": "modify", "prompt": "change it", "target": stem}).status_code == 200
    st = wait(lambda: (s := c.get("/api/state").json())["proposal"]["state"] == "ready" and s)
    assert st["proposal"]["mode"] == "modify" and st["proposal"]["target"] == stem
    store.lock(stem)  # what starting a class does
    r = post(c, "/api/ai/accept")
    assert r.status_code == 409 and r.json()["error"] == "set_locked"
    assert store.get(stem)["title"] == "Old"
    assert c.get("/api/state").json()["proposal"]["state"] == "ready"  # kept; can be accepted after the class
    store.unlock(stem)
    assert post(c, "/api/ai/accept").json() == {"stem": stem}
    assert store.get(stem)["title"] == "New"


def test_proposal_errors_keep_their_codes(data):
    from simple_ars_console.aiq import AttachmentsNeedClaude, Busy

    async def api(env, api=None):
        return AiStatus(chosen="openai", available=["openai"])

    class Refusing(FakeProposals):
        def start(self, *a, **k):
            raise AttachmentsNeedClaude("attachments_need_claude")

        def revise(self, *a, **k):
            raise Busy("a proposal is already being written")

    c = TestClient(app_module.create_app(data, detect=api, proposals=Refusing()), base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    assert post(c, "/api/ai/propose", {"mode": "create", "prompt": "x"}).json()["error"] == "attachments_need_claude"
    assert post(c, "/api/ai/revise", {"prompt": "x"}).json()["error"] == "busy"


def test_proposal_picture_route_serves_only_pending_crops(data):
    from PIL import Image

    from simple_ars_console.aiq import Proposals

    async def claude(env, api=None):
        return AiStatus(chosen="claude", available=["claude"])

    def call_ai(text, attachments):
        return {"summary": "One.", "embed": [{"path": "figures/x/q1.png", "page": 1, "box": [10, 10, 60, 50]}],
                "proposal_yaml": "title: New\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n"
                                 "    title: Yes?\n    image: figures/x/q1.png\n    options: [\"Yes\", \"No\"]\n"}
    call_ai.supports_attachments = True

    store = SetStore(data)
    other = store.create("Other", "en")
    (store.yaml_path(other).parent / "figures").mkdir()
    (store.yaml_path(other).parent / "figures" / "q1.png").write_bytes(PNG)
    c = TestClient(app_module.create_app(data, detect=claude, proposals=Proposals(store, call_ai)), base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    url = "/api/ai/proposal/picture"
    assert c.get(url, params={"path": "figures/x/q1.png"}).status_code == 404  # no proposal yet
    page = io.BytesIO()
    Image.new("RGB", (200, 100), "blue").save(page, format="PNG")
    att = [{"name": "sheet.png", "mime": "image/png", "data": b64(page.getvalue())}]
    assert post(c, "/api/ai/propose", {"mode": "create", "prompt": "x", "attachments": att}).status_code == 200
    st = wait(lambda: (s := c.get("/api/state").json())["proposal"]["state"] == "ready" and s)
    assert st["proposal"]["pictures"] == ["figures/x/q1.png"]
    r = c.get(url, params={"path": "figures/x/q1.png"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(r.content)).size == (66, 56)
    for bad in ("figures/q1.png", "../figures/q1.png", f"sets/{other}/figures/q1.png", ""):
        assert c.get(url, params={"path": bad}).status_code == 404, bad
    assert c.get(url, params={"path": "figures/x/q1.png"}, headers={"host": "evil.example"}).status_code == 403
    post(c, "/api/ai/discard")
    assert c.get(url, params={"path": "figures/x/q1.png"}).status_code == 404


def test_word_file_attachment_refused_with_its_code(data):
    from simple_ars_console.aiq import Proposals

    async def claude(env, api=None):
        return AiStatus(chosen="claude", available=["claude"])

    def call_ai(text, attachments):
        raise AssertionError("not called")
    call_ai.supports_attachments = True

    c = TestClient(app_module.create_app(data, detect=claude, proposals=Proposals(SetStore(data), call_ai)),
                   base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    att = [{"name": "quiz.docx", "mime": "application/octet-stream", "data": b64(b"PK\x03\x04 word")}]
    r = post(c, "/api/ai/propose", {"mode": "create", "prompt": "x", "attachments": att})
    assert r.status_code == 409 and r.json()["error"] == "needs_pdf" and "quiz.docx" in r.json()["detail"]


def test_error_codes_listed():
    for code in ("forbidden", "too_large", "bad_request", "not_found", "set_not_found", "set_locked",
                 "import_refused", "no_ai", "busy", "attachments_need_claude", "class_running", "set_has_errors",
                 "no_public_url", "nothing_to_reconnect", "no_pending_report", "outside_data", "needs_pdf", "no_run",
                 "too_many_pages"):
        assert code in app_module.ERROR_CODES


# ---- class -------------------------------------------------------------------------------------------------

def test_class_start_stop_with_fake_engine(data):
    store = SetStore(data)
    stem = store.create("Week 1", "en")
    fake = FakePopen()
    cr = ClassRun(data, store, popen=fake, **FAST)
    c = TestClient(app_module.create_app(data, detect=no_ai, classrun=cr), base_url=BASE)
    try:
        wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
        assert post(c, "/api/settings", {"tunnel": "none"}).status_code == 200
        assert post(c, "/api/class/stop").json()["error"] == "no_class"
        assert post(c, "/api/class/start", {"stem": stem}).status_code == 200
        st = wait(lambda: (s := c.get("/api/state").json())["class"]["state"] == "running" and s)
        assert st["class"]["ai"] == "none" and st["class"]["presenter_url"]
        assert next(s for s in st["sets"] if s["stem"] == stem)["locked"] is True
        cmd = fake.engine_calls()[0][0]
        assert cmd[cmd.index("--ai") + 1] == "none" and "--no-tunnel" in cmd
        assert post(c, "/api/class/start", {"stem": stem}).json()["error"] == "class_running"
        r = post(c, "/api/sets/save", {"stem": stem, "data": store.get(stem)})
        assert r.status_code == 409 and r.json()["error"] == "set_locked"
        looked = c.get(f"/api/sets/get?stem={stem}")  # a set in use can be read (the editor shows it read-only)
        assert looked.status_code == 200 and looked.json()["locked"] is True and looked.json()["data"]

        t0 = time.monotonic()
        assert post(c, "/api/class/stop").status_code == 200
        assert time.monotonic() - t0 < 2  # the stop runs in the background
        st = wait(lambda: (s := c.get("/api/state").json())["class"]["state"] == "finished" and s)
        assert st["class"]["results"]["report"] and st["class"]["results"]["zip"]
        assert next(s for s in st["sets"] if s["stem"] == stem)["locked"] is False
    finally:
        for p in fake.procs:
            if p.poll() is None:
                p.kill()


def test_class_start_errors(client):
    r = post(client, "/api/class/start", {"stem": "no-such-set"})
    assert r.status_code == 404 and r.json()["error"] == "set_not_found"
    assert post(client, "/api/class/reconnect").json()["error"] == "nothing_to_reconnect"
    assert post(client, "/api/report/make").json()["error"] == "no_pending_report"


# ---- results ------------------------------------------------------------------------------------------------

def test_runs_list_and_report_for_a_class_that_did_not_stop(data, tmp_path, monkeypatch):
    from test_runs import HOLDER, make_run

    runs = data / "runs"
    make_run(runs, "20261201-090000", report=True)
    lost = make_run(runs, "20261203-090000", stop=False)
    held = make_run(runs, "20261204-090000", stop=False)
    gate = tmp_path / "go"
    monkeypatch.setenv("FAKE_REPORT_WAIT", str(gate))
    fake = FakePopen()
    cr = ClassRun(data, SetStore(data), popen=fake, **FAST)
    c = TestClient(app_module.create_app(data, detect=no_ai, classrun=cr), base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    post(c, "/api/settings", {"ai": "none"})
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(held)], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        j = c.get("/api/runs").json()
        assert j["busy"] is None and j["last"] is None
        assert [(r["name"], r["status"]) for r in j["runs"]] == [
            ("20261204-090000", "running"), ("20261203-090000", "did_not_stop"), ("20261201-090000", "report_ready")]

        for name in ("20990101-000000", "../x", "20261203-090000/.."):
            r = post(c, "/api/runs/report", {"name": name})
            assert r.status_code == 404 and r.json()["error"] == "no_run"
        r = post(c, "/api/runs/report", {"name": "20261204-090000"})
        assert r.status_code == 409 and r.json()["error"] == "class_running"

        assert post(c, "/api/runs/report", {"name": "20261203-090000"}).status_code == 200
        assert c.get("/api/runs").json()["busy"] == "20261203-090000"
        r = post(c, "/api/runs/report", {"name": "20261201-090000"})
        assert r.status_code == 409 and r.json()["error"] == "report_busy"
        assert post(c, "/api/report/make").json()["error"] == "report_busy"
        gate.write_text("go")
        j = wait(lambda: (x := c.get("/api/runs").json())["busy"] is None and x)
        assert j["last"] == {"name": "20261203-090000", "ok": True, "error": None}
        row = next(r for r in j["runs"] if r["name"] == "20261203-090000")
        assert row["status"] == "report_ready" and Path(row["report"]).exists()
        with zipfile.ZipFile(lost / "results_20261203-090000.zip") as z:
            assert "sessions.csv" in z.namelist()
        assert fake.report_calls()[0][0][-1] == "--no-ai"
    finally:
        holder.kill()
        holder.wait()


def test_run_report_failure_is_shown(data, monkeypatch):
    from test_runs import make_run

    make_run(data / "runs", "20261202-090000")
    monkeypatch.setenv("FAKE_REPORT_FAIL", "1")
    fake = FakePopen()
    cr = ClassRun(data, SetStore(data), popen=fake, **FAST)
    c = TestClient(app_module.create_app(data, detect=no_ai, classrun=cr), base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    assert post(c, "/api/runs/report", {"name": "20261202-090000"}).status_code == 200
    j = wait(lambda: (x := c.get("/api/runs").json())["busy"] is None and x)
    assert j["last"]["name"] == "20261202-090000" and j["last"]["ok"] is False
    assert "no browser" in j["last"]["error"]
    assert j["runs"][0]["status"] == "no_report"
    assert fake.report_calls()[0][0][-1] == "--no-ai"  # automatic, and no AI found: as after Stop


def test_run_report_busy_does_not_stick_when_picking_the_ai_fails(data, monkeypatch):
    from test_runs import make_run

    make_run(data / "runs", "20261202-090000")
    c = TestClient(app_module.create_app(data, detect=no_ai, classrun=ClassRun(data, SetStore(data), popen=FakePopen(), **FAST)),
                   base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")

    def boom(*a, **k):
        raise RuntimeError("pick failed")

    monkeypatch.setattr(app_module.aidetect, "pick", boom)
    with pytest.raises(RuntimeError):
        post(c, "/api/runs/report", {"name": "20261202-090000"})
    assert c.get("/api/runs").json()["busy"] is None


def test_run_report_for_the_pending_class_clears_the_class_tab_offer(data):
    from test_runs import make_run

    run = make_run(data / "runs", "20261202-090000")
    (data / "class.json").write_text(json.dumps({
        "pid": None, "port": 1, "set": "week-1", "run_dir": str(run), "presenter_url": None,
        "started_at": "x", "report_pending": True}), encoding="utf-8")
    fake = FakePopen()
    c = TestClient(app_module.create_app(data, detect=no_ai, classrun=ClassRun(data, SetStore(data), popen=fake, **FAST)),
                   base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    assert c.get("/api/state").json()["recovery"]["kind"] == "report_pending"
    assert post(c, "/api/runs/report", {"name": "20261202-090000"}).status_code == 200
    wait(lambda: c.get("/api/runs").json()["busy"] is None)
    assert c.get("/api/runs").json()["last"]["ok"] is True
    assert c.get("/api/state").json()["recovery"] is None
    assert not (data / "class.json").exists()


# ---- cloudflared -------------------------------------------------------------------------------------------

def test_cloudflared_download_in_background(client, monkeypatch, data):
    def fake_download(d, progress=None):
        progress(5, 10)
        progress(10, 10)
        return Path(d) / "bin" / "cloudflared"

    monkeypatch.setattr(app_module.cloudflared, "download", fake_download)
    assert post(client, "/api/cloudflared/download").status_code == 200
    cf = wait(lambda: (x := client.get("/api/state").json()["cloudflared"])["state"] == "done" and x)
    assert cf["done"] == 10 and cf["total"] == 10 and cf["error"] is None


def test_cloudflared_download_error_shown(client, monkeypatch):
    def broken(d, progress=None):
        raise app_module.cloudflared.CloudflaredError("Could not get cloudflared (offline). brew install cloudflared")

    monkeypatch.setattr(app_module.cloudflared, "download", broken)
    post(client, "/api/cloudflared/download")
    cf = wait(lambda: (x := client.get("/api/state").json()["cloudflared"])["state"] == "error" and x)
    assert "brew install cloudflared" in cf["error"]


def test_cloudflared_fetched_at_start_when_missing(client, monkeypatch):
    calls = []
    monkeypatch.setattr(app_module.cloudflared, "download", lambda d, progress=None: calls.append(d))
    results = []
    con = client.app.state.console
    assert con.settings.tunnel == "quick"
    assert con.fetch_cloudflared_if_needed(results.append, which=lambda name: None) is True
    wait(lambda: results)
    assert results[0]["state"] == "done" and len(calls) == 1
    assert client.get("/api/state").json()["cloudflared"]["state"] == "done"


def test_cloudflared_not_fetched_when_found_or_not_needed(client, monkeypatch, data):
    monkeypatch.setattr(app_module.cloudflared, "download", lambda *a, **k: pytest.fail("must not download"))
    con = client.app.state.console
    assert con.fetch_cloudflared_if_needed(which=lambda name: "/usr/local/bin/cloudflared") is False
    assert post(client, "/api/settings", {"tunnel": "none"}).status_code == 200
    assert con.fetch_cloudflared_if_needed(which=lambda name: None) is False
    assert client.get("/api/state").json()["cloudflared"]["state"] != "downloading"


def test_cloudflared_failed_fetch_at_start_leaves_the_button(client, monkeypatch):
    def broken(d, progress=None):
        raise app_module.cloudflared.CloudflaredError("Could not get cloudflared (offline).")

    monkeypatch.setattr(app_module.cloudflared, "download", broken)
    results = []
    assert client.app.state.console.fetch_cloudflared_if_needed(results.append, which=lambda name: None)
    wait(lambda: results)
    cf = client.get("/api/state").json()["cloudflared"]
    assert results[0]["state"] == "error" and cf["state"] == "error"  # the Class tab shows the button with this error


# ---- review fixes ------------------------------------------------------------------------------------------

def test_ai_can_be_switched_off(data):
    async def claude(env, api=None):
        return AiStatus(chosen="claude", available=["claude"])

    store = SetStore(data)
    stem = store.create("Week 1", "en")
    fake = FakePopen()
    cr = ClassRun(data, store, popen=fake, **FAST)
    c = TestClient(app_module.create_app(data, detect=claude, classrun=cr), base_url=BASE)
    try:
        wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
        assert c.get("/api/state").json()["ai"]["picked"] == "claude"
        assert post(c, "/api/settings", {"ai": "none", "tunnel": "none"}).status_code == 200
        assert c.get("/api/state").json()["ai"]["picked"] == "none"
        assert post(c, "/api/ai/propose", {"mode": "create", "prompt": "x"}).json()["error"] == "no_ai"
        assert post(c, "/api/class/start", {"stem": stem}).status_code == 200
        wait(lambda: c.get("/api/state").json()["class"]["state"] == "running")
        cmd = fake.engine_calls()[0][0]
        assert cmd[cmd.index("--ai") + 1] == "none"
        post(c, "/api/class/stop")
        wait(lambda: c.get("/api/state").json()["class"]["state"] == "finished")
    finally:
        for p in fake.procs:
            if p.poll() is None:
                p.kill()


def test_unexpected_error_answers_internal(data):
    (data / ".env").write_text("SIMPLE_ARS_AI_API_KEY=sk-SECRET\n", encoding="utf-8")
    app = app_module.create_app(data, detect=no_ai)
    c = TestClient(app, base_url=BASE, raise_server_exceptions=False)
    con = app.state.console
    stem = post(c, "/api/sets/create", {"title": "A", "language": "en"}).json()["stem"]

    def broken_list():
        raise RuntimeError("boom sk-SECRET")

    def broken_save(stem, data):
        raise KeyError("inside save")

    con.store.tree = broken_list
    con.store.save = broken_save
    r = c.get("/api/state")
    assert r.status_code == 500 and r.json()["error"] == "internal"
    assert "boom" in r.json()["detail"] and "sk-SECRET" not in r.text
    r = post(c, "/api/sets/save", {"stem": stem, "data": {"title": "A"}})
    assert r.status_code == 500 and r.json()["error"] == "internal"  # not set_not_found
    logged = (data / "console.log").read_text(encoding="utf-8")
    assert "Traceback" in logged and "RuntimeError" in logged and "sk-SECRET" not in logged


def test_stray_set_folders_do_not_break_state(client, data):
    sets = data / "sets"
    sets.mkdir(exist_ok=True)
    (sets / "My Set").mkdir()
    (sets / "my_quiz").mkdir()
    (sets / "empty-folder").mkdir()
    r = client.get("/api/state")
    assert r.status_code == 200 and r.json()["sets"] == []


def test_class_that_ended_unexpectedly_is_told_once(data, monkeypatch):
    opened = []
    monkeypatch.setattr(app_module, "open_path", lambda p: opened.append(Path(p)))
    run = data / "runs" / "20261214-090000"
    run.mkdir(parents=True)
    (run / "events.jsonl").write_text("{}\n")  # votes kept, but no sessions.csv: the engine was killed hard
    (data / "class.json").write_text(json.dumps({
        "pid": None, "port": 1, "set": "week-1", "run_dir": str(run), "presenter_url": None,
        "started_at": "x", "report_pending": False}), encoding="utf-8")
    c = TestClient(app_module.create_app(data, detect=no_ai), base_url=BASE)
    rec = c.get("/api/state").json()["recovery"]
    assert rec == {"kind": "lost", "set": "week-1", "run_dir": str(run)}
    assert post(c, "/api/open", {"what": "results", "path": rec["run_dir"]}).status_code == 200
    assert [p.resolve() for p in opened] == [run.resolve()]
    assert post(c, "/api/report/discard").status_code == 200  # the page's OK button
    assert c.get("/api/state").json()["recovery"] is None
    assert not (data / "class.json").exists()


# ---- the welcome card ----------------------------------------------------------------------------------------

def samples_client(data, folder):
    return TestClient(app_module.create_app(data, detect=no_ai, samples_dir=folder), base_url=BASE)


@pytest.fixture
def folder(tmp_path):
    return make_samples(tmp_path / "samples")


def welcome(c):
    return c.get("/api/state").json()["welcome"]


def test_welcome_flags(data, folder):
    c = samples_client(data, folder)
    assert welcome(c) == {"ask_language": True, "ask_samples": True}
    post(c, "/api/settings", {"ui_language": "en"})
    assert welcome(c)["ask_language"] is False
    post(c, "/api/sets/create", {"title": "Mine", "language": "en"})
    assert welcome(c)["ask_samples"] is False


def test_add_samples_route(data, folder):
    c = samples_client(data, folder)
    r = post(c, "/api/samples/add", {"language": "zh-TW"})
    assert r.status_code == 200
    assert sorted(r.json()["added"]) == ["範例題組/sample-party.zh-TW", "範例題組/sample-pictures.zh-TW",
                                         "範例題組/sample.zh-TW"]
    assert r.json()["folder"] == "範例題組"
    assert [s["folder"] for s in c.get("/api/state").json()["sets"]] == ["範例題組"] * 3
    assert welcome(c)["ask_samples"] is False


def test_add_samples_bad_language(data, folder):
    r = post(samples_client(data, folder), "/api/samples/add", {"language": "bilingual"})
    assert r.status_code == 400


def test_add_samples_without_folder(data):
    c = samples_client(data, None)
    assert welcome(c)["ask_samples"] is False
    r = post(c, "/api/samples/add", {"language": "en"})
    assert r.status_code == 409 and r.json()["error"] == "no_samples"


def test_samples_routes_need_header(data, folder):
    c = samples_client(data, folder)
    assert c.post("/api/samples/add", json={"language": "en"}).status_code == 403


def test_samples_offer_has_no_way_to_turn_it_off(data, folder):
    (data / "settings.json").write_text('{"ui_language": "en", "ask_samples": false}', encoding="utf-8")
    c = samples_client(data, folder)
    assert welcome(c)["ask_samples"] is True  # an old "Don't ask again" no longer hides it
    assert post(c, "/api/samples/dismiss", {}).status_code in (404, 405)


def test_samples_offer_comes_back_when_every_set_is_deleted(data, folder):
    c = samples_client(data, folder)
    stems = post(c, "/api/samples/add", {"language": "en"}).json()["added"]
    assert welcome(c)["ask_samples"] is False
    for stem in stems:
        assert post(c, "/api/sets/delete", {"stem": stem}).status_code == 200
    assert c.get("/api/state").json()["sets"] == []
    assert welcome(c)["ask_samples"] is True  # no restart needed


# ---- named tunnel and fixed port ------------------------------------------------------------------------

def named_config(tmp_path, service="http://127.0.0.1:8000"):
    (tmp_path / "cred.json").write_text("{}")
    p = tmp_path / "config.yml"
    p.write_text(f"tunnel: abc\ncredentials-file: {tmp_path / 'cred.json'}\ningress:\n"
                 f"  - hostname: vote.example.com\n    service: {service}\n  - service: http_status:404\n")
    return p


def dialog_client(data, chooser):
    app = app_module.create_app(data, detect=no_ai, choose_file=chooser)
    c = TestClient(app, base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    return c


def test_settings_named_and_port_round_trip(client):
    assert post(client, "/api/settings", {"tunnel": "named"}).status_code == 200
    r = post(client, "/api/settings", {"tunnel": "public_url", "public_url": "https://a.example",
                                       "public_port": 8123})
    assert r.status_code == 200
    s = client.get("/api/state").json()["settings"]
    assert s["tunnel"] == "public_url" and s["public_port"] == 8123 and s["tunnel_config"] == ""
    for bad in (80, 70000, "8000", True):
        r = post(client, "/api/settings", {"public_port": bad})
        assert r.status_code == 400 and r.json()["error"] == "bad_request", bad
    assert post(client, "/api/settings", {"tunnel_config": "x"}).status_code == 400


def test_settings_presenter_key_and_engine_port(client, data):
    r = post(client, "/api/settings", {"presenter_key": "slides 1"})
    assert r.status_code == 400 and r.json()["error"] == "bad_key" and r.json()["reason"] == "no_spaces"
    for bad in ("abc", "x" * 201):
        r = post(client, "/api/settings", {"presenter_key": bad})
        assert r.status_code == 400 and r.json()["reason"] == "length", bad
    for bad in ("主持人1234", "caf\u00e9123", "ab\x00cd"):
        r = post(client, "/api/settings", {"presenter_key": bad})
        assert r.status_code == 400 and r.json()["reason"] == "characters", bad
    assert post(client, "/api/settings", {"presenter_key": None}).status_code == 400
    r = post(client, "/api/settings", {"presenter_key": "slides-2026", "engine_port": 8456})
    assert r.status_code == 200
    s = client.get("/api/state").json()["settings"]
    assert s["presenter_key"] == "slides-2026" and s["engine_port"] == 8456
    assert read_env(data)["SIMPLE_ARS_PRESENTER_KEY"] == "slides-2026"  # in .env, never in settings.json
    assert "slides-2026" not in (data / "settings.json").read_text(encoding="utf-8")
    assert post(client, "/api/settings", {"presenter_key": ""}).status_code == 200  # empty: a random key each class
    assert client.get("/api/state").json()["settings"]["presenter_key"] == ""
    for bad in (80, 70000, "8000", True, None):
        r = post(client, "/api/settings", {"engine_port": bad})
        assert r.status_code == 400 and r.json()["error"] == "bad_request", bad
    assert "slides-2026" not in (data / "console.log").read_text(encoding="utf-8")


def test_class_start_engine_port_busy_says_which_port(tmp_path, data, has_cloudflared):
    import socket
    c = dialog_client(data, lambda t, s: None)
    stem = c.app.state.console.store.create("Week 1", "en")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        post(c, "/api/settings", {"engine_port": port, "ai": "none"})
        r = post(c, "/api/class/start", {"stem": stem})
    j = r.json()
    assert r.status_code == 409 and j["error"] == "port_busy" and j["reason"] == "engine" and j["vars"] == {"port": port}


def test_choose_saves_path_and_checks(tmp_path, data):
    cfg = named_config(tmp_path)
    calls = []
    c = dialog_client(data, lambda title, start: calls.append((title, start)) or str(cfg))
    r = post(c, "/api/settings/tunnel-config/choose")
    assert r.status_code == 200
    j = r.json()
    assert j["chosen"] is True and j["path"] == str(cfg)
    assert j["check"]["ok"] is True and j["check"]["url"] == "https://vote.example.com"
    assert j["check"]["port"] == 8000
    assert calls[0][0] == "Choose the Cloudflare tunnel config file"
    assert '"tunnel_config"' in (data / "settings.json").read_text(encoding="utf-8")
    st = c.get("/api/state").json()
    assert st["tunnel_check"] == j["check"] and st["settings"]["tunnel_config"] == str(cfg)
    log = (data / "console.log").read_text(encoding="utf-8")
    assert "settings: changed tunnel=named, tunnel_config=config.yml" in log and str(tmp_path) not in log
    assert st["settings"]["tunnel"] == "named"
    assert '"tunnel": "named"' in (data / "settings.json").read_text(encoding="utf-8")


def test_choose_cancel_changes_nothing(data):
    c = dialog_client(data, lambda title, start: None)
    r = post(c, "/api/settings/tunnel-config/choose")
    assert r.status_code == 200 and r.json() == {"chosen": False}
    assert c.get("/api/state").json()["settings"]["tunnel_config"] == ""


def test_choose_without_dialog(data):
    def none(title, start):
        raise NoDialog("no dialog")

    c = dialog_client(data, none)
    r = post(c, "/api/settings/tunnel-config/choose")
    assert r.status_code == 409 and r.json()["error"] == "no_file_dialog"
    assert client_dialog_open(c) is False


def client_dialog_open(c):
    return c.app.state.console.dialog_open


def test_choose_twice_refused(data):
    holder = {}

    def chooser(title, start):
        assert client_dialog_open(holder["c"]) is True
        r = post(holder["c"], "/api/settings/tunnel-config/choose")
        holder["second"] = (r.status_code, r.json()["error"])
        return None

    holder["c"] = c = dialog_client(data, chooser)
    r = post(c, "/api/settings/tunnel-config/choose")
    assert r.status_code == 200
    assert holder["second"] == (409, "dialog_open")
    assert client_dialog_open(c) is False


def test_tunnel_check_on_start_missing_file(tmp_path, data):
    (data / "settings.json").write_text(json.dumps({"tunnel": "named", "tunnel_config": str(tmp_path / "no.yml")}))
    c = dialog_client(data, lambda t, s: None)
    chk = c.get("/api/state").json()["tunnel_check"]
    assert chk["ok"] is False and chk["error"] and chk["url"] == ""


def test_tunnel_check_empty_without_file(client):
    assert client.get("/api/state").json()["tunnel_check"] == {"ok": False, "url": "", "port": None, "error": ""}


def test_choose_bad_config_shows_error(tmp_path, data):
    cfg = named_config(tmp_path, "http://192.168.1.5:8000")
    c = dialog_client(data, lambda t, s: str(cfg))
    j = post(c, "/api/settings/tunnel-config/choose").json()
    assert j["chosen"] is True and j["check"]["ok"] is False and "http://127.0.0.1:" in j["check"]["error"]


def test_class_start_port_busy_is_409(tmp_path, data):
    import socket
    c = dialog_client(data, lambda t, s: None)
    stem = c.app.state.console.store.create("Week 1", "en")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        post(c, "/api/settings", {"tunnel": "public_url", "public_url": "https://a.example", "public_port": port,
                                  "ai": "none"})
        r = post(c, "/api/class/start", {"stem": stem})
    assert r.status_code == 409 and r.json()["error"] == "port_busy"


def test_cloudflared_fetched_for_named(client, monkeypatch):
    calls = []
    monkeypatch.setattr(app_module.cloudflared, "download", lambda d, progress=None: calls.append(d))
    assert post(client, "/api/settings", {"tunnel": "named"}).status_code == 200
    results = []
    assert client.app.state.console.fetch_cloudflared_if_needed(results.append, which=lambda name: None) is True
    wait(lambda: results)
    assert len(calls) == 1


def test_binary_config_never_breaks_the_console(tmp_path, data):
    b = tmp_path / "x.pem"
    b.write_bytes(b"\xff\xfe\x00\x81")
    c = dialog_client(data, lambda t, s: str(b))
    r = post(c, "/api/settings/tunnel-config/choose")
    assert r.status_code == 200 and r.json()["check"]["ok"] is False and r.json()["check"]["error"]
    c2 = dialog_client(data, lambda t, s: None)  # starts again with the bad path saved
    assert c2.get("/api/state").json()["tunnel_check"]["ok"] is False


def test_class_start_binary_config_is_409(tmp_path, data, has_cloudflared):
    b = tmp_path / "x.pem"
    b.write_bytes(b"\xff\xfe\x00\x81")
    c = dialog_client(data, lambda t, s: None)
    stem = c.app.state.console.store.create("Week 1", "en")
    post(c, "/api/settings", {"tunnel": "named", "ai": "none"})
    c.app.state.console.settings.tunnel_config = str(b)
    r = post(c, "/api/class/start", {"stem": stem})
    assert r.status_code == 409 and r.json()["error"] == "tunnel_config_bad"


# ---- import a named tunnel from its zip ---------------------------------------------------------------------

IMPORT = "/api/settings/tunnel-config/import"


def import_client(tmp_path, data, monkeypatch, zip_path, seen=None, home=True):
    h = tmp_path / "home"
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))

    def chooser(title, start, kind="config"):
        if seen is not None:
            seen.append((title, kind))
        return None if zip_path is None else str(zip_path)
    return dialog_client(data, chooser), h / ".cloudflared"


def test_import_into_missing_cloudflared(tmp_path, data, monkeypatch):
    seen = []
    c, dest = import_client(tmp_path, data, monkeypatch, good_zip(tmp_path), seen)
    r = post(c, IMPORT)
    assert r.status_code == 200
    j = r.json()
    assert j["imported"] is True and j["path"] == str(dest / f"{HOST}.yml")
    assert j["check"]["ok"] is True and j["check"]["url"] == f"https://{HOST}"
    assert (dest / f"{HOST}.yml").read_bytes() == YML
    s = c.get("/api/state").json()["settings"]
    assert s["tunnel"] == "named" and s["tunnel_config"] == j["path"]
    assert seen == [("Choose the tunnel file (.zip)", "zip")]
    log = (data / "console.log").read_text(encoding="utf-8")
    assert f"imported tunnel {HOST}.yml" in log
    assert "s3cret" not in log and str(tmp_path) not in log
    assert "s3cret" not in r.text


def test_import_same_zip_twice_does_not_ask(tmp_path, data, monkeypatch):
    c, dest = import_client(tmp_path, data, monkeypatch, good_zip(tmp_path))
    assert post(c, IMPORT).json()["imported"] is True
    j = post(c, IMPORT).json()
    assert j["imported"] is True and "replace" not in j
    assert c.get("/api/state").json()["settings"]["tunnel"] == "named"


def _different(tmp_path, data, monkeypatch):
    c, dest = import_client(tmp_path, data, monkeypatch, good_zip(tmp_path))
    assert post(c, IMPORT).json()["imported"] is True
    new = YML + b"# changed\n"
    c2z = make_zip(tmp_path, {f"{HOST}.yml": new, f"{ID}.json": JSON}, "new.zip")
    c.app.state.console  # same app
    return c, dest, c2z, new


def test_import_different_file_asks_then_replace(tmp_path, data, monkeypatch):
    c, dest, newzip, new = _different(tmp_path, data, monkeypatch)
    # point the chooser at the new zip
    import shutil
    shutil.copy(newzip, tmp_path / "tunnel.zip")
    j = post(c, IMPORT).json()
    assert j["replace"] == [f"{HOST}.yml"] and j["token"]
    assert (dest / f"{HOST}.yml").read_bytes() == YML
    r = post(c, IMPORT + "/replace", {"token": j["token"], "replace": True})
    assert r.status_code == 200 and r.json()["imported"] is True
    assert (dest / f"{HOST}.yml").read_bytes() == new
    assert ", replaced" in (data / "console.log").read_text(encoding="utf-8")


def test_import_cancel_replace_writes_nothing(tmp_path, data, monkeypatch):
    c, dest, newzip, new = _different(tmp_path, data, monkeypatch)
    import shutil
    shutil.copy(newzip, tmp_path / "tunnel.zip")
    before = c.get("/api/state").json()["settings"]
    j = post(c, IMPORT).json()
    r = post(c, IMPORT + "/replace", {"token": j["token"], "replace": False})
    assert r.json() == {"imported": False}
    assert (dest / f"{HOST}.yml").read_bytes() == YML
    assert c.get("/api/state").json()["settings"] == before


def test_replace_token_works_once(tmp_path, data, monkeypatch):
    c, dest, newzip, new = _different(tmp_path, data, monkeypatch)
    import shutil
    shutil.copy(newzip, tmp_path / "tunnel.zip")
    tok = post(c, IMPORT).json()["token"]
    bad = post(c, IMPORT + "/replace", {"token": "nope", "replace": True})
    assert bad.status_code == 409 and bad.json()["error"] == "nothing_to_replace"
    assert post(c, IMPORT + "/replace", {"token": tok, "replace": True}).status_code == 200
    again = post(c, IMPORT + "/replace", {"token": tok, "replace": True})
    assert again.status_code == 409 and again.json()["error"] == "nothing_to_replace"


def test_new_import_clears_pending_token(tmp_path, data, monkeypatch):
    c, dest, newzip, new = _different(tmp_path, data, monkeypatch)
    import shutil
    shutil.copy(newzip, tmp_path / "tunnel.zip")
    tok = post(c, IMPORT).json()["token"]
    tok2 = post(c, IMPORT).json()["token"]
    assert tok != tok2
    r = post(c, IMPORT + "/replace", {"token": tok, "replace": True})
    assert r.status_code == 409 and r.json()["error"] == "nothing_to_replace"
    assert (dest / f"{HOST}.yml").read_bytes() == YML


def test_replace_with_non_ascii_token(tmp_path, data, monkeypatch):
    c, dest, newzip, new = _different(tmp_path, data, monkeypatch)
    r = post(c, IMPORT + "/replace", {"token": "\u00e9", "replace": True})
    assert r.status_code == 409 and r.json()["error"] == "nothing_to_replace"


def test_import_bad_zip(tmp_path, data, monkeypatch):
    bad = make_zip(tmp_path, {"a.txt": b"x"}, "bad.zip")
    c, dest = import_client(tmp_path, data, monkeypatch, bad)
    before = c.get("/api/state").json()["settings"]
    r = post(c, IMPORT)
    assert r.status_code == 400 and r.json()["error"] == "bad_tunnel_zip"
    assert "exactly one .yml" in r.json()["detail"]
    assert c.get("/api/state").json()["settings"] == before
    assert not dest.exists()


def test_import_cancel_dialog(tmp_path, data, monkeypatch):
    c, dest = import_client(tmp_path, data, monkeypatch, None)
    assert post(c, IMPORT).json() == {"chosen": False}


def test_import_when_cloudflared_is_a_file(tmp_path, data, monkeypatch):
    c, dest = import_client(tmp_path, data, monkeypatch, good_zip(tmp_path))
    dest.parent.mkdir()
    dest.write_text("x")
    before = c.get("/api/state").json()["settings"]
    r = post(c, IMPORT)
    assert r.status_code == 400 and r.json()["error"] == "cant_write_cloudflared"
    assert "Can't write to" in r.json()["detail"]
    assert c.get("/api/state").json()["settings"] == before


def test_import_no_dialog_and_busy(tmp_path, data, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path)); monkeypatch.setenv("USERPROFILE", str(tmp_path))

    def nodialog(title, start, kind="config"):
        raise NoDialog("none")
    c = dialog_client(data, nodialog)
    r = post(c, IMPORT)
    assert r.status_code == 409 and r.json()["error"] == "no_file_dialog"
    c.app.state.console.dialog_open = True
    assert post(c, IMPORT).json()["error"] == "dialog_open"


def test_delete_run_moves_it_to_the_trash(data, tmp_path, monkeypatch):
    from test_runs import HOLDER, make_run

    trashed = []
    monkeypatch.setattr(app_module.trash, "send2trash", lambda p: (trashed.append(p), shutil.rmtree(p)))
    runs = data / "runs"
    old = make_run(runs, "20261201-090000", report=True)
    held = make_run(runs, "20261204-090000", stop=False)
    (data / "class.json").write_text(json.dumps({
        "pid": None, "port": 1, "set": "week-1", "run_dir": str(old), "presenter_url": None,
        "started_at": "x", "report_pending": True}), encoding="utf-8")
    c = TestClient(app_module.create_app(data, detect=no_ai, classrun=ClassRun(data, SetStore(data), popen=FakePopen(), **FAST)),
                   base_url=BASE)
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(held)], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        assert c.get("/api/runs").json()["trash"] in ("mac", "windows", "other")
        for name in ("20990101-000000", "../x"):
            r = post(c, "/api/runs/delete", {"name": name})
            assert r.status_code == 404 and r.json()["error"] == "no_run"
        r = post(c, "/api/runs/delete", {"name": "20261204-090000"})
        assert r.status_code == 409 and r.json()["error"] == "class_running" and held.is_dir()
        assert c.get("/api/state").json()["recovery"]["kind"] == "report_pending"
        assert post(c, "/api/runs/delete", {"name": "20261201-090000"}).status_code == 200
        assert trashed == [str(old)] and not old.exists()
        assert [r["name"] for r in c.get("/api/runs").json()["runs"]] == ["20261204-090000"]
        assert (c.get("/api/state").json()["recovery"] or {}).get("kind") != "report_pending"
    finally:
        holder.kill()
        holder.wait()


def test_delete_run_never_deletes_for_good_when_the_trash_fails(data, monkeypatch):
    from test_runs import make_run

    def no_trash(p):
        raise OSError("no trash here")

    monkeypatch.setattr(app_module.trash, "send2trash", no_trash)
    run = make_run(data / "runs", "20261202-090000")
    c = TestClient(app_module.create_app(data, detect=no_ai, classrun=ClassRun(data, SetStore(data), popen=FakePopen(), **FAST)),
                   base_url=BASE)
    r = post(c, "/api/runs/delete", {"name": "20261202-090000"})
    assert r.status_code == 500 and r.json()["error"] == "trash_failed" and "no trash here" in r.json()["detail"]
    assert "reason" not in r.json() and run.is_dir()
    monkeypatch.setattr(app_module.trash, "has_recycle_bin", lambda p: False)  # Windows: a USB stick
    r = post(c, "/api/runs/delete", {"name": "20261202-090000"})
    assert r.json()["reason"] == "no_recycle_bin" and run.is_dir()


def test_delete_set_never_deletes_for_good_when_the_trash_fails(client, monkeypatch):
    def no_trash(p):
        raise OSError("no trash here")

    stem = post(client, "/api/sets/create", {"title": "Keep me", "language": "en"}).json()["stem"]
    monkeypatch.setattr(app_module.trash, "send2trash", no_trash)
    r = post(client, "/api/sets/delete", {"stem": stem})
    assert r.status_code == 500 and r.json()["error"] == "trash_failed" and "no trash here" in r.json()["detail"]
    assert any(s["stem"] == stem for s in client.get("/api/state").json()["sets"])
    assert client.get("/api/state").json()["trash"] in ("mac", "windows", "other")


def test_a_drive_without_a_recycle_bin_deletes_nothing(client, monkeypatch, fake_trash):
    """On Windows, send2trash deletes for good on a drive with no Recycle Bin (USB stick, network, subst)."""
    assert app_module.trash.has_recycle_bin(client.app.state.console.sets_dir())  # the test folder has one
    stem = post(client, "/api/sets/create", {"title": "Keep me", "language": "en"}).json()["stem"]
    monkeypatch.setattr(app_module.trash, "has_recycle_bin", lambda p: False)
    r = post(client, "/api/sets/delete", {"stem": stem})
    assert r.status_code == 500 and r.json()["error"] == "trash_failed" and r.json()["reason"] == "no_recycle_bin"
    r = post(client, "/api/items/delete", {"items": [f"set:{stem}"]})
    assert r.json()["done"] == [] and "no Recycle Bin" in r.json()["refused"][0]["reason"]
    assert fake_trash == [] and any(s["stem"] == stem for s in client.get("/api/state").json()["sets"])
    sets_js = (Path(app_module.__file__).parent / "static" / "js" / "sets.js").read_text(encoding="utf-8")
    assert f'"{app_module.trash.NO_RECYCLE_BIN}": "reason.no_recycle_bin"' in sets_js  # shown in the page's language


def test_refused_zip_answer_has_its_reason(tmp_path, data, monkeypatch):
    bad = make_zip(tmp_path, {f"{HOST}.yml": YML}, "bad.zip")
    c, dest = import_client(tmp_path, data, monkeypatch, bad)
    r = post(c, IMPORT)
    assert r.status_code == 400
    j = r.json()
    assert j["error"] == "bad_tunnel_zip" and j["reason"] == "shape" and j["vars"] == {}


def test_leaving_named_tunnel_drops_the_waiting_replace(tmp_path, data, monkeypatch):
    c, dest, newzip, new = _different(tmp_path, data, monkeypatch)
    import shutil
    shutil.copy(newzip, tmp_path / "tunnel.zip")
    tok = post(c, IMPORT).json()["token"]
    post(c, "/api/settings", {"tunnel": "quick"})
    r = post(c, IMPORT + "/replace", {"token": tok, "replace": True})
    assert r.status_code == 409 and r.json()["error"] == "nothing_to_replace"
    assert (dest / f"{HOST}.yml").read_bytes() == YML


def test_links_in_the_sets_folder_do_not_break_state(client, data, tmp_path):
    post(client, "/api/sets/create", {"title": "Real", "language": "en"})
    sets = data / "sets"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.yaml").write_text("title: X\nquestions: []\n", encoding="utf-8")
    import os
    os.symlink(outside, sets / "away", target_is_directory=True)
    os.symlink(sets, sets / "loop1", target_is_directory=True)
    os.symlink(sets, sets / "loop2", target_is_directory=True)
    r = client.get("/api/state")
    assert r.status_code == 200 and [s["stem"] for s in r.json()["sets"]] == ["Real"]
    assert client.get("/api/folders").json() == {"folders": [""]}
    assert [f["name"] for f in client.get("/api/folder").json()["folders"]] == []


def test_state_reads_the_sets_tree_once_in_a_while(client, data, monkeypatch):
    con = client.app.state.console
    walks = []
    real = SetStore.tree
    monkeypatch.setattr(SetStore, "tree", lambda self: (walks.append(1), real(self))[1])
    con.forget_sets()
    client.get("/api/state"); client.get("/api/state")
    assert len(walks) == 1
    stem = post(client, "/api/sets/create", {"title": "New", "language": "en"}).json()["stem"]
    assert [s["stem"] for s in client.get("/api/state").json()["sets"]] == [stem] and len(walks) == 2
    post(client, "/api/folders/create", {"name": "f"})
    post(client, "/api/items/move", {"items": ["set:" + stem], "dest": "f"})
    assert [s["stem"] for s in client.get("/api/state").json()["sets"]] == ["f/New"]
    monkeypatch.setattr(app_module, "SETS_CACHE_SECONDS", 0.0)
    n = len(walks)
    client.get("/api/state")
    assert len(walks) == n + 1  # old: read again
    real_status = con.classrun.status
    monkeypatch.setattr(con.classrun, "status", lambda: {**real_status(), "state": "running"})
    client.get("/api/state"); client.get("/api/state")
    assert len(walks) == n + 1  # in class: the list is not read again


def test_state_marks_folders_so_the_page_sees_a_folder_removed_on_disk(client, data):
    post(client, "/api/sets/create", {"title": "T", "language": "en"})
    before = client.get("/api/state").json()["folders"]
    empty = data / "sets" / "Empty"
    empty.mkdir()
    client.get("/api/folder")  # the page opened the top folder and sees Empty: state reads the tree again
    with_empty = client.get("/api/state").json()["folders"]
    assert with_empty != before
    empty.rmdir()  # removed outside the console, within the cache time
    client.get("/api/folder")
    assert client.get("/api/state").json()["folders"] == before


def test_folder_listing_carries_the_tree_mark_the_state_shows(client, data):
    """The page compares them: a folder read between two state polls that showed something since gone is read again."""
    post(client, "/api/sets/create", {"title": "T", "language": "en"})
    (data / "sets" / "Deep").mkdir()
    listing = client.get("/api/folder").json()
    assert listing["tree"] == client.get("/api/state").json()["folders"]
    (data / "sets" / "Deep").rmdir()
    client.get("/api/folder")
    assert client.get("/api/state").json()["folders"] != listing["tree"]


def test_a_set_that_cannot_be_opened_says_why(client, data, monkeypatch):
    sets = data / "sets"
    sets.mkdir(exist_ok=True)
    (sets / "bad.yaml").write_text("title: [broken\nquestions: []\n", encoding="utf-8")
    r = client.get("/api/sets/get", params={"stem": "bad"})
    assert r.status_code == 409 and r.json()["error"] == "set_unreadable" and r.json()["reason"] == "mistake"
    assert r.json()["detail"].startswith("This file has a mistake") and r.json()["line"] == 2
    post(client, "/api/sets/create", {"title": "T", "language": "en"})
    real = Path.read_text

    def read_text(self, *a, **k):
        if self.name == "T.yaml":
            raise OSError(5, "Input/output error")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", read_text)
    r = client.get("/api/sets/get", params={"stem": "T"})
    assert r.status_code == 409 and r.json()["error"] == "set_unreadable" and r.json()["reason"] == "read"
    assert "Input/output error" in r.json()["detail"] and "available offline" in r.json()["detail"]


def test_folder_rows_count_every_set_inside(client, data, tmp_path):
    import os
    post(client, "/api/folders/create", {"name": "a"})
    post(client, "/api/folders/create", {"parent": "a", "name": "b"})
    post(client, "/api/sets/create", {"title": "One", "language": "en", "folder": "a"})
    for title in ("Two", "Three"):
        post(client, "/api/sets/create", {"title": title, "language": "en", "folder": "a/b"})
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.yaml").write_text("title: X\nquestions: []\n", encoding="utf-8")
    os.symlink(outside, data / "sets" / "a" / "away", target_is_directory=True)
    [row] = client.get("/api/folder").json()["folders"]
    assert row["name"] == "a" and row["sets"] == 1 and row["sets_total"] == 3


def test_state_lists_each_set_with_its_title(client, data):
    (data / "sets" / "bio").mkdir(parents=True)
    (data / "sets" / "bio" / "week1.yaml").write_text("title: Photosynthesis quiz\nquestions: []\n", encoding="utf-8")
    client.app.state.console.forget_sets()
    entry = next(s for s in client.get("/api/state").json()["sets"] if s["stem"] == "bio/week1")
    assert entry["title"] == "Photosynthesis quiz" and entry["name"] == "week1" and entry["folder"] == "bio"


def test_delete_says_when_pictures_went_to_the_trash_too(client, data, fake_trash):
    sets = data / "sets"
    (sets / "figures" / "p").mkdir(parents=True)
    (sets / "figures" / "p" / "q1.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 32)
    (sets / "p.yaml").write_text("title: P\nlanguage: en\nquestions:\n  - title: Look\n    type: choice\n"
                                 "    image: figures/p/q1.png\n    options: [A, B]\n", encoding="utf-8")
    (sets / "plain.yaml").write_text("title: Plain\nlanguage: en\nquestions: []\n", encoding="utf-8")
    (sets / "plain2.yaml").write_text("title: Plain 2\nlanguage: en\nquestions: []\n", encoding="utf-8")
    client.app.state.console.forget_sets()
    assert post(client, "/api/sets/delete", {"stem": "plain"}).json() == {"ok": True, "pictures": False}
    assert post(client, "/api/sets/delete", {"stem": "p"}).json() == {"ok": True, "pictures": True}
    assert not (sets / "figures" / "p" / "q1.png").exists()
    r = post(client, "/api/items/delete", {"items": ["set:plain2"]}).json()
    assert r["done"] == ["set:plain2"] and r["pictures"] is False


# ---- search -----------------------------------------------------------------------------------------------

def _set_file(c, folder, name, title, question):
    r = post(c, "/api/import", {"filename": name + ".yaml", "folder": folder, "data": base64.b64encode((
        f"title: {title}\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: {question}\n"
        "    options: [Yes, No]\n").encode()).decode()})
    assert r.status_code == 200, r.text
    return r.json()["stem"]


def search(c, q):
    r = c.get("/api/sets/search", params={"q": q})
    assert r.status_code == 200
    return r.json()


def test_search_finds_sets_in_every_folder(client):
    assert post(client, "/api/folders/create", {"parent": "", "name": "Biology"}).status_code == 200
    assert post(client, "/api/folders/create", {"parent": "Biology", "name": "Week 1"}).status_code == 200
    deep = _set_file(client, "Biology/Week 1", "cells", "Cells", "Where is the Mitochondria?")
    top = _set_file(client, "", "plants", "Plants review", "What do roots take in?")
    # a word only inside a question, any case
    j = search(client, "mitochondria")
    assert [s["stem"] for s in j["sets"]] == [deep] and j["sets"][0]["folder"] == "Biology/Week 1"
    assert j["sets"][0]["locked"] is False and j["more"] is False
    # the title, the file name, the folder path; all words must be there
    assert [s["stem"] for s in search(client, "PLANTS")["sets"]] == [top]
    assert [s["stem"] for s in search(client, "cells")["sets"]] == [deep]
    j = search(client, "biology")
    assert [f["path"] for f in j["folders"]] == ["Biology"] and [s["stem"] for s in j["sets"]] == [deep]
    assert [f["path"] for f in search(client, "week")["folders"]] == ["Biology/Week 1"]
    assert search(client, "roots cells")["sets"] == []
    assert [s["stem"] for s in search(client, "roots  plants")["sets"]] == [top]
    # an empty query finds nothing
    assert search(client, "") == {"query": "", "folders": [], "sets": [], "more": False}
    assert search(client, "   ")["sets"] == []


def test_search_has_a_limit(client, monkeypatch):
    monkeypatch.setattr(app_module, "SEARCH_LIMIT", 2)
    for i in range(3):
        _set_file(client, "", f"quiz{i}", f"Quiz {i}", "Same question")
    j = search(client, "same question")
    assert len(j["sets"]) == 2 and j["more"] is True


def test_search_without_a_sets_folder(client):
    assert search(client, "anything")["sets"] == []


def test_gif_picture_uploaded_and_previewed_as_gif(client):
    import io as _io

    from PIL import Image as _Image
    imgs = [_Image.new("RGB", (8, 6), c).convert("P") for c in ("red", "blue", "green")]
    out = _io.BytesIO()
    imgs[0].save(out, "GIF", save_all=True, append_images=imgs[1:], duration=100, loop=0)
    gif = out.getvalue()
    stem = post(client, "/api/sets/create", {"title": "Gifs", "language": "en"}).json()["stem"]
    path = post(client, "/api/sets/picture", {"stem": stem, "name": "spin.gif", "data": b64(gif)}).json()["path"]
    assert path == f"figures/{stem}/spin.gif"
    r = client.get("/api/sets/picture", params={"stem": stem, "path": path})
    assert r.status_code == 200 and r.content == gif and r.headers["content-type"] == "image/gif"


def test_picture_media_type_comes_from_the_bytes():
    gif = b"GIF89a" + bytes([8, 0, 6, 0]) + b"\x00" * 3
    assert app_module.picture_media_type(gif) == "image/gif"
    assert app_module.picture_media_type(PNG) == "image/png"
    from PIL import Image as _Image
    jpg = io.BytesIO()
    _Image.new("RGB", (4, 4), "red").save(jpg, "JPEG")
    assert app_module.picture_media_type(jpg.getvalue()) == "image/jpeg"
    assert app_module.picture_media_type(b"not a picture") == "application/octet-stream"
