"""Settings › PowerPoint: adding the simple-ars add-in to PowerPoint on Windows (registry behind a stand-in)."""
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from simple_ars_console import app as app_module
from simple_ars_console import powerpoint as pp
from simple_ars_console.aidetect import AiStatus
from simple_ars_console.paths import data_dir

H = {"X-Console": "1"}

MANIFEST = f"""<?xml version="1.0" encoding="UTF-8"?>
<OfficeApp xmlns="http://schemas.microsoft.com/office/appforoffice/1.1"
           xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="ContentApp">
  <Id>{pp.ADDIN_ID}</Id>
  <Version>1.0.0.0</Version>
  <DisplayName DefaultValue="simple-ars"/>
  <Description DefaultValue="在投影片中顯示 simple-ars 講者畫面"/>
  <DefaultSettings>
    <SourceLocation DefaultValue="{pp.HOME_URL}addin/index.html"/>
  </DefaultSettings>
</OfficeApp>
""".encode("utf-8")


class FakeRegistry:
    def __init__(self, values=None):
        self.data = dict(values or {})

    def values(self):
        return dict(self.data)

    def set(self, name, value):
        self.data[name] = value

    def delete(self, name):
        self.data.pop(name, None)


def fetch_ok(url):
    assert url == pp.MANIFEST_URL
    return MANIFEST


def fetch_down(url):
    raise pp.PowerPointError("network")


def ours_file(path, text=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(MANIFEST if text is None else text)
    return str(path)


def test_constants():
    assert pp.ADDIN_ID == "120D805B-FBC6-47AD-A2C9-394B2A3F5971"
    assert pp.MANIFEST_URL == "https://samsonchen.github.io/simple-ars/powerpoint/manifest.xml"
    assert pp.HOME_URL == "https://samsonchen.github.io/simple-ars/powerpoint/"
    assert pp.REG_PATH == r"Software\Microsoft\Office\16.0\WEF\Developer"


def test_manifest_problem():
    assert pp.manifest_problem(MANIFEST) is None
    assert pp.manifest_problem(b"\xef\xbb\xbf" + MANIFEST) is None  # a byte order mark is fine
    assert pp.manifest_problem(b"<html><body>404") == "not_xml"
    assert pp.manifest_problem(b"") == "not_xml"
    assert pp.manifest_problem(MANIFEST.replace(pp.ADDIN_ID.encode(), b"00000000-0000-0000-0000-000000000000")) == "wrong_id"
    assert pp.manifest_problem(MANIFEST.replace(pp.HOME_URL.encode(), b"https://evil.example/")) == "wrong_source"
    lower = MANIFEST.replace(pp.ADDIN_ID.encode(), pp.ADDIN_ID.lower().encode())
    assert pp.manifest_problem(lower) is None


def test_add_writes_file_and_registers(tmp_path):
    reg = FakeRegistry()
    pp.add(tmp_path, reg, fetch_ok)
    path = tmp_path / "powerpoint" / "manifest.xml"
    assert path.read_bytes() == MANIFEST  # as downloaded, byte for byte
    assert reg.values() == {str(path): str(path)}
    assert pp.status(reg) is True


def test_add_registers_the_absolute_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    reg = FakeRegistry()
    pp.add(pp.Path("data"), reg, fetch_ok)
    path = (tmp_path / "data" / "powerpoint" / "manifest.xml").resolve()
    assert reg.values() == {str(path): str(path)}
    assert pp.Path(next(iter(reg.values()))).is_absolute()


def test_add_cant_write_folder_changes_nothing(tmp_path):
    old = ours_file(tmp_path / "old.xml")
    reg = FakeRegistry({old: old})
    blocked = tmp_path / "data"
    blocked.write_text("a file where the folder should be")
    with pytest.raises(pp.PowerPointError) as e:
        pp.add(blocked, reg, fetch_ok)
    assert e.value.code == "cant_write"
    assert reg.values() == {old: old}


class ReadOnlyRegistry(FakeRegistry):
    def set(self, name, value):
        raise PermissionError("access denied")


def test_add_cant_write_registry(tmp_path):
    reg = ReadOnlyRegistry()
    with pytest.raises(pp.PowerPointError) as e:
        pp.add(tmp_path, reg, fetch_ok)
    assert e.value.code == "cant_write"
    assert reg.values() == {}


def test_add_replaces_old_registrations_of_our_id(tmp_path):
    old = ours_file(tmp_path / "old" / "test-manifest.xml")
    other = ours_file(tmp_path / "other.xml", b"<OfficeApp><Id>SOMETHING-ELSE</Id></OfficeApp>")
    reg = FakeRegistry({old: old, other: other, "by-value": old})
    pp.add(tmp_path, reg, fetch_ok)
    path = str(tmp_path / "powerpoint" / "manifest.xml")
    assert reg.values() == {other: other, path: path}


def test_add_leaves_values_with_missing_files(tmp_path):
    gone = str(tmp_path / "gone.xml")
    reg = FakeRegistry({gone: gone, "": "default value"})
    pp.add(tmp_path, reg, fetch_ok)
    path = str(tmp_path / "powerpoint" / "manifest.xml")
    assert reg.values() == {gone: gone, "": "default value", path: path}


def test_unreadable_file_is_left_alone(tmp_path):
    there = ours_file(tmp_path / "locked.xml")

    def read(p):
        raise PermissionError(str(p))
    reg = FakeRegistry({there: there})
    assert pp.ours(reg, read=read) == []
    assert pp.ours(reg) == [there]


@pytest.mark.parametrize("data, code", [
    (b"not a manifest", "not_xml"),
    (MANIFEST.replace(pp.ADDIN_ID.encode(), b"11111111-2222-3333-4444-555555555555"), "wrong_id"),
    (MANIFEST.replace(pp.HOME_URL.encode(), b"https://samsonchen.github.io/other/"), "wrong_source"),
])
def test_add_refuses_bad_manifest(tmp_path, data, code):
    old = ours_file(tmp_path / "old.xml")
    reg = FakeRegistry({old: old})
    with pytest.raises(pp.PowerPointError) as e:
        pp.add(tmp_path, reg, lambda url: data)
    assert e.value.code == code
    assert reg.values() == {old: old}
    assert not (tmp_path / "powerpoint").exists()


def test_add_network_error_changes_nothing(tmp_path):
    old = ours_file(tmp_path / "old.xml")
    reg = FakeRegistry({old: old})
    with pytest.raises(pp.PowerPointError) as e:
        pp.add(tmp_path, reg, fetch_down)
    assert e.value.code == "network"
    assert reg.values() == {old: old}
    assert not (tmp_path / "powerpoint").exists()


def test_fetch_manifest_turns_http_errors_into_network(monkeypatch):
    import httpx

    def boom(*a, **k):
        raise httpx.ConnectError("no route")
    monkeypatch.setattr(pp.httpx, "get", boom)
    with pytest.raises(pp.PowerPointError) as e:
        pp.fetch_manifest(pp.MANIFEST_URL)
    assert e.value.code == "network"

    class Answer:
        status_code = 404
        content = b"Not found"
    monkeypatch.setattr(pp.httpx, "get", lambda *a, **k: Answer())
    with pytest.raises(pp.PowerPointError) as e:
        pp.fetch_manifest(pp.MANIFEST_URL)
    assert e.value.code == "network"


def test_remove_takes_all_of_ours(tmp_path):
    reg = FakeRegistry()
    pp.add(tmp_path, reg, fetch_ok)
    old = ours_file(tmp_path / "old.xml")
    other = ours_file(tmp_path / "other.xml", b"<x>not ours</x>")
    gone = str(tmp_path / "gone.xml")
    reg.set(old, old)
    reg.set(other, other)
    reg.set(gone, gone)
    pp.remove(tmp_path, reg)
    assert reg.values() == {other: other, gone: gone}
    assert not (tmp_path / "powerpoint" / "manifest.xml").exists()
    pp.remove(tmp_path, reg)  # nothing left to remove: no error


def test_status(tmp_path):
    reg = FakeRegistry()
    assert pp.status(reg) is False
    gone = str(tmp_path / "gone.xml")
    reg.set(gone, gone)
    assert pp.status(reg) is False
    old = ours_file(tmp_path / "old.xml")
    reg.set(old, old)
    assert pp.status(reg) is True


def test_powerpoint_running():
    assert pp.powerpoint_running(platform="darwin") is False
    seen = {}

    def run(argv, **kw):
        seen["argv"], seen["kw"] = argv, kw
        return subprocess.CompletedProcess(argv, 0, '"POWERPNT.EXE","1234","Console","1","300,000 K"\n', "")
    assert pp.powerpoint_running(platform="win32", run=run) is True
    assert seen["argv"][:3] == ["tasklist", "/FI", "IMAGENAME eq POWERPNT.EXE"]
    assert "creationflags" in seen["kw"]
    none = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "INFO: No tasks are running which match the specified criteria.\n", "")
    assert pp.powerpoint_running(platform="win32", run=none) is False

    def fails(argv, **kw):
        raise OSError("no tasklist")
    assert pp.powerpoint_running(platform="win32", run=fails) is False


def test_platform_name():
    assert pp.platform_name("win32") == "windows"
    assert pp.platform_name("darwin") == "mac"
    assert pp.platform_name("linux") == "other"


# ---- through the console's API ----------------------------------------------------------------------------

async def no_ai(env, api=None):
    return AiStatus()


@pytest.fixture
def data(tmp_path):
    return data_dir(str(tmp_path / "data"))


@pytest.fixture
def client(data):
    c = TestClient(app_module.create_app(data, detect=no_ai), base_url="http://127.0.0.1:8300")
    end = time.monotonic() + 20
    while c.get("/api/state").json()["ai"]["state"] != "done" and time.monotonic() < end:
        time.sleep(0.05)
    return c


@pytest.fixture
def windows(monkeypatch):
    reg = FakeRegistry()
    state = {"running": False, "fetch": fetch_ok}
    monkeypatch.setattr(pp, "platform_name", lambda platform=None: "windows")
    monkeypatch.setattr(pp, "Registry", lambda: reg)
    monkeypatch.setattr(pp, "powerpoint_running", lambda **kw: state["running"])
    monkeypatch.setattr(pp, "fetch_manifest", lambda url: state["fetch"](url))
    return reg, state


def test_api_not_windows_on_mac(client, monkeypatch):
    monkeypatch.setattr(pp, "platform_name", lambda platform=None: "mac")
    assert client.get("/api/powerpoint").json() == {"platform": "mac", "added": None, "running": False}
    for path in ("/api/powerpoint/add", "/api/powerpoint/remove"):
        r = client.post(path, json={}, headers=H)
        assert r.status_code == 409 and r.json()["error"] == "not_windows", path
    monkeypatch.setattr(pp, "platform_name", lambda platform=None: "other")
    assert client.get("/api/powerpoint").json() == {"platform": "other", "added": None, "running": False}


def test_api_add_and_remove_on_windows(client, data, windows):
    reg, state = windows
    assert client.get("/api/powerpoint").json() == {"platform": "windows", "added": False, "running": False}
    state["running"] = True
    r = client.post("/api/powerpoint/add", json={}, headers=H)
    assert r.status_code == 200, r.text
    assert r.json() == {"platform": "windows", "added": True, "running": True}
    path = data / "powerpoint" / "manifest.xml"
    assert path.read_bytes() == MANIFEST and reg.values() == {str(path): str(path)}
    r = client.post("/api/powerpoint/remove", json={}, headers=H)
    assert r.json() == {"platform": "windows", "added": False, "running": True}
    assert reg.values() == {} and not path.exists()


def test_api_add_failures_on_windows(client, data, windows):
    reg, state = windows
    state["fetch"] = fetch_down
    r = client.post("/api/powerpoint/add", json={}, headers=H)
    assert r.status_code == 502 and r.json()["error"] == "network"
    state["fetch"] = lambda url: b"<html>"
    r = client.post("/api/powerpoint/add", json={}, headers=H)
    assert r.status_code == 502 and r.json()["error"] == "not_xml"
    assert reg.values() == {} and not (data / "powerpoint").exists()


def test_api_cant_write_on_windows(client, data, windows, monkeypatch):
    monkeypatch.setattr(pp, "Registry", lambda: ReadOnlyRegistry())
    r = client.post("/api/powerpoint/add", json={}, headers=H)
    assert r.status_code == 502 and r.json()["error"] == "cant_write"


def test_api_state_when_registry_cannot_be_read(client, data, windows, monkeypatch):
    class Unreadable(FakeRegistry):
        def values(self):
            raise PermissionError("access denied")
    monkeypatch.setattr(pp, "Registry", lambda: Unreadable())
    r = client.get("/api/powerpoint")
    assert r.status_code == 200
    assert r.json() == {"platform": "windows", "added": None, "running": False}


def test_cant_write_message_in_both_languages():
    import json
    from importlib.resources import files
    for lang in ("en", "zh-TW"):
        strings = json.loads(files("simple_ars_console").joinpath(f"static/i18n/{lang}.json").read_text("utf-8"))
        assert strings.get("error.cant_write"), lang


def test_api_needs_console_header(client, windows):
    assert client.post("/api/powerpoint/add", json={}).status_code == 403
