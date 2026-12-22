import json
import os
import socket
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import httpx
import pytest

from simple_ars_console import classrun, settings, winjob
from simple_ars_console.classrun import ClassRun, free_port, ClassRunError, link_gate, pid_alive
from simple_ars_console.paths import data_dir
from simple_ars_console.sets import SetStore
from simple_ars_console.settings import Settings

FAKE = Path(__file__).with_name("fake_engine.py")
FAST = dict(ready_timeout_s=15, gate_budget_s=1.0, gate_interval_s=0.1, stop_wait_s=10)


class FakePopen:
    """Runs fake_engine.py in place of the engine and the report, and records every command."""

    def __init__(self):
        self.calls: list[tuple[list[str], dict]] = []
        self.procs: list[subprocess.Popen] = []

    def __call__(self, cmd, **kw):
        cmd = list(cmd)
        self.calls.append((cmd, kw))
        if cmd[1:3] == ["-m", "simple_ars"]:
            cmd = [cmd[0], str(FAKE), *cmd[3:]]
        elif cmd[1:3] == ["-m", "simple_ars.report"]:
            cmd = [cmd[0], str(FAKE), "report", *cmd[3:]]
        p = subprocess.Popen(cmd, **kw)
        self.procs.append(p)
        return p

    def engine_calls(self):
        return [c for c in self.calls if c[0][1:3] == ["-m", "simple_ars"]]

    def report_calls(self):
        return [c for c in self.calls if c[0][1:3] == ["-m", "simple_ars.report"]]


@pytest.fixture
def env(tmp_path):
    data = data_dir(str(tmp_path / "data"))
    store = SetStore(data)
    stem = store.create("Week 1", "en")
    fake = FakePopen()
    runs: list[ClassRun] = []

    def make(**kw):
        cr = ClassRun(data, store, popen=fake, **{**FAST, **kw})
        runs.append(cr)
        return cr

    yield data, store, stem, fake, make
    for p in fake.procs:
        if p.poll() is None:
            p.kill()
            p.wait()
    for pid in grandchildren(tmp_path / "grandchildren.txt"):
        if pid_alive(pid):
            os.kill(pid, signal.SIGKILL)


def grandchildren(pid_file: Path) -> list[int]:
    return [int(x) for x in pid_file.read_text().split()] if pid_file.exists() else []


def all_gone(pids: list[int], timeout: float = 5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not any(pid_alive(p) for p in pids):
            return True
        time.sleep(0.05)
    return False


def wait_state(cr, *states, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        st = cr.status()
        if st["state"] in states:
            return st
        time.sleep(0.05)
    raise AssertionError(f"still {cr.status()['state']!r}, wanted {states}")


def wait(cond, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.05)
    raise AssertionError("timed out")


def class_json(data: Path):
    p = data / "class.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def all_logs(data: Path) -> str:
    text = ""
    for p in [data / "console.log", *(data / "runs").glob("console-*.log")]:
        if p.exists():
            text += p.read_text(encoding="utf-8")
    return text


def test_start_reads_ready_json_and_gates(env, tmp_path):
    data, store, stem, fake, make = env
    cr = make()
    ai_dir = tmp_path / "claude-bin"
    cr.start(stem, ["--ai", "claude"], Settings(), ai_dirs=[ai_dir])
    st = wait_state(cr, "running")
    argv = json.loads(Path(st["results"]["run_dir"], "argv.json").read_text())["argv"]
    assert st["gate"] == "ok" and st["attempt"] == 1 and st["set"] == stem and st["ai"] == "claude"
    assert st["presenter_url"].endswith("/present?key=SECRETKEY")
    assert st["audience_url"].endswith("/join?code=1234") and st["presenter_remote_url"].startswith("http://127.0.0.1:")
    assert st["presenter_remote_qr_url"].endswith("/present/qr?key=SECRETKEY")
    assert st["started_at"] and st["error"] is None
    # with its zone: the page may be on a phone in another zone than the console (an app's VM runs in UTC)
    from datetime import datetime
    assert datetime.fromisoformat(st["started_at"]).utcoffset() is not None
    assert st["tunnel"] == Settings().tunnel  # how the audience joins this class (the page says what to expect)

    cmd, kw = fake.engine_calls()[0]
    p = cmd[cmd.index("--port") + 1]
    assert cmd == [sys.executable, "-m", "simple_ars", str(store.yaml_path(stem)), "--port", p,
                   "--runs-dir", str(data / "runs"), "--no-browser", "--no-update-check", "--ai", "claude"]
    assert argv[argv.index("--port") + 1] == p
    assert kw["env"]["PYTHONUNBUFFERED"] == "1" and kw["env"]["PYTHONIOENCODING"] == "utf-8"
    path = kw["env"]["PATH"].split(os.pathsep)
    assert path[0] == str(ai_dir) and str(data / "bin") in path
    if os.name == "nt":
        assert kw["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        assert kw["start_new_session"] is True

    saved = class_json(data)
    assert saved["pid"] == fake.procs[0].pid and saved["port"] == int(p) and saved["set"] == stem
    assert saved["run_dir"] == st["results"]["run_dir"] and saved["report_pending"] is False
    cr.stop()
    log = all_logs(data)
    assert "READY_JSON" in log and "SECRETKEY" not in log


def test_tunnel_args(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="public_url", public_url="https://ars.example.org",
                                               public_port=classrun.free_port()))  # 8000 may be taken here
    wait_state(cr, "running")
    cr.stop()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="none"))
    st = wait_state(cr, "running")
    assert st["gate"] is None and st["presenter_url"] and st["audience_url"]
    cr.stop()
    first, second = (c[0] for c in fake.engine_calls())
    assert first[-2:] == ["--public-url", "https://ars.example.org"]
    assert second[-1] == "--no-tunnel"


def test_set_has_errors_refused(env):
    data, store, stem, fake, make = env
    store.yaml_path(stem).write_text("title: x\nquestions: []\n", encoding="utf-8")
    cr = make()
    with pytest.raises(ClassRunError) as e:
        cr.start(stem, ["--ai", "none"], Settings())
    assert e.value.code == "set_has_errors"
    assert not store.locked(stem) and not fake.calls


def test_set_locked_while_running(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    assert store.locked(stem)
    wait_state(cr, "running")
    assert store.locked(stem)
    cr.stop()
    assert not store.locked(stem)


def test_gate_no_post_retries_then_errors(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_NO_POST", "1")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "error", timeout=40)
    assert st["gate"] == "no_post" and st["attempt"] == 3
    assert st["presenter_url"] is None and st["audience_url"] is None
    assert len(fake.engine_calls()) == 3
    assert all(p.poll() is not None for p in fake.procs)
    assert not store.locked(stem) and class_json(data) is None


def test_start_progress_from_the_engine(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_PROGRESS", "2")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not (cr.status().get("progress") or {}).get("attempt") == 2:
        time.sleep(0.05)
    st = cr.status()
    assert st["state"] == "starting"
    assert st["progress"] == {"stage": "tunnel_testing", "attempt": 2, "attempts": 5}  # the last line, the second tunnel
    wait_state(cr, "running")


def test_never_ready_errors(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_NEVER_READY", "1")
    cr = make(ready_timeout_s=0.5)
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "error", timeout=40)
    assert st["attempt"] == 3 and st["error"]
    assert all(p.poll() is not None for p in fake.procs)
    assert not store.locked(stem)


def test_engine_dies_midclass(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_DIE_AFTER", "1.5")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    st = wait_state(cr, "error")
    assert "3" in st["error"]
    assert not store.locked(stem) and class_json(data) is None


def test_address_change_updates_links(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_CHANGE_AFTER", "1.0")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    end = time.monotonic() + 10
    while not (cr.status()["audience_url"] or "").endswith("code=5678") and time.monotonic() < end:
        time.sleep(0.05)
    st = cr.status()
    assert st["audience_url"].endswith("code=5678") and st["gate"] == "ok" and st["state"] == "running"
    cr.stop()


def test_stop_saves_results_report_and_zip(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem, ["--ai", "claude"], Settings())
    st = wait_state(cr, "running")
    run_dir = Path(st["results"]["run_dir"])
    cr.stop()
    st = cr.status()
    assert st["state"] == "finished" and st["presenter_url"] is None
    assert (run_dir / "sessions.csv").exists()
    res = st["results"]
    assert Path(res["report"]).exists() and res["report_error"] is None
    assert Path(res["zip"]).name == f"results_{run_dir.name}.zip"
    with zipfile.ZipFile(res["zip"]) as z:
        assert sorted(z.namelist()) == ["answers.csv", "sessions.csv"]
    cmd, kw = fake.report_calls()[0]
    assert cmd == [sys.executable, "-m", "simple_ars.report", str(run_dir), "--ai", "claude"]
    assert all(p.poll() is not None for p in fake.procs)
    assert class_json(data) is None and not store.locked(stem)


def test_report_failure_does_not_fail_stop(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_REPORT_FAIL", "1")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    cr.stop()
    st = cr.status()
    assert st["state"] == "finished" and st["results"]["report"] is None
    assert "no browser" in st["results"]["report_error"] and Path(st["results"]["zip"]).exists()


def test_ai_none_uses_no_ai_report(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "running")
    cr.stop()
    cmd, _ = fake.report_calls()[0]
    assert cmd == [sys.executable, "-m", "simple_ars.report", st["results"]["run_dir"], "--no-ai"]


def test_run_report_finishes_first_then_zips(env):
    """A class that did not stop: the report step writes its CSV files, and the zip made after it holds them."""
    from test_runs import make_run

    data, store, stem, fake, make = env
    run_dir = make_run(data / "runs", "20261203-090000", stop=False)
    assert not (run_dir / "sessions.csv").exists()
    res = make().make_run_report(run_dir, "openai", ["/extra/bin"])
    assert Path(res["report"]).exists() and res["report_error"] is None
    with zipfile.ZipFile(res["zip"]) as z:
        assert "sessions.csv" in z.namelist()
    cmd, kw = fake.report_calls()[0]
    assert cmd == [sys.executable, "-m", "simple_ars.report", str(run_dir), "--ai", "openai"]
    assert kw["env"]["PATH"].startswith("/extra/bin")


def test_stop_while_checking_leaves_nothing_running(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_NO_POST", "1")
    cr = make(gate_budget_s=30)
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "checking")
    cr.stop()
    assert cr.status()["state"] == "finished"
    assert len(fake.engine_calls()) == 1 and all(p.poll() is not None for p in fake.procs)
    assert not store.locked(stem) and class_json(data) is None


def test_shutdown_marks_report_pending_and_recover_offers_it(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "running")
    run_dir = Path(st["results"]["run_dir"])
    cr.shutdown()
    assert (run_dir / "sessions.csv").exists() and not fake.report_calls()
    assert all(p.poll() is not None for p in fake.procs)
    saved = class_json(data)
    assert saved["report_pending"] is True and saved["run_dir"] == str(run_dir)

    later = make()
    offer = later.recover()
    assert offer == {"kind": "report_pending", "set": stem, "run_dir": str(run_dir)}
    res = later.make_pending_report()
    assert Path(res["report"]).exists() and Path(res["zip"]).exists()
    assert fake.report_calls()[0][0][-1] == "--no-ai"
    assert class_json(data) is None and later.recover() is None


def test_recover_finds_live_engine(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "running")
    # The console crashed: a new console finds the engine from class.json.
    later = make()
    offer = later.recover()
    assert offer["kind"] == "live" and offer["set"] == stem and offer["run_dir"] == st["results"]["run_dir"]
    assert "presenter_url" not in offer
    later.reconnect()
    again = later.status()
    assert again["state"] == "running" and again["presenter_url"] == st["presenter_url"]
    assert store.locked(stem)
    later.stop()
    assert later.status()["state"] == "finished"
    assert Path(st["results"]["run_dir"], "sessions.csv").exists()
    assert fake.procs[0].wait(timeout=5) is not None


def test_recover_tells_about_a_class_that_ended_unexpectedly(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "running")
    run_dir = Path(st["results"]["run_dir"])
    saved = (data / "class.json").read_text(encoding="utf-8")
    fake.procs[0].kill()  # the computer went down: engine and console both gone, no sessions.csv written
    fake.procs[0].wait(timeout=5)
    wait_state(cr, "error")  # this console noticed and forgot the class; a dead one would not have
    end = time.monotonic() + 5
    while (data / "class.json").exists() and time.monotonic() < end:
        time.sleep(0.05)
    (data / "class.json").write_text(saved, encoding="utf-8")  # what the dead console left behind
    assert run_dir.is_dir() and not (run_dir / "sessions.csv").exists()
    later = make()
    assert later.recover() == {"kind": "lost", "set": stem, "run_dir": str(run_dir)}
    assert class_json(data) is None and later.recover() is None  # told once, no report offered


@pytest.mark.skipif(os.name != "nt", reason="Windows: the exit code of a program whose window was closed")
def test_closing_the_window_keeps_the_class_for_the_next_start(env, monkeypatch):
    """The window closed: the engine is ended with exit code 0xC000013A, and the console a moment later, without
    stopping the class. The class record stays, so the next start says where the answers are."""
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_DIE_AFTER", "1.5")
    monkeypatch.setenv("FAKE_DIE_CODE", str(classrun.STATUS_CONTROL_C_EXIT - 2**32))  # os._exit takes a signed int
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "running")
    run_dir = Path(st["results"]["run_dir"])
    wait_state(cr, "error")
    assert fake.procs[0].returncode == classrun.STATUS_CONTROL_C_EXIT
    assert class_json(data) is not None and not (run_dir / "sessions.csv").exists()
    later = make()
    assert later.recover() == {"kind": "lost", "set": stem, "run_dir": str(run_dir)}
    assert class_json(data) is None


def test_recover_ignores_reused_pid(env):
    data, store, stem, fake, make = env
    (data / "class.json").write_text(json.dumps({
        "pid": os.getpid(), "port": 1, "set": stem, "run_dir": None, "presenter_url": None,
        "started_at": "x", "report_pending": False}), encoding="utf-8")
    assert make().recover() is None
    assert class_json(data) is None


def test_one_class_at_a_time(env):
    data, store, stem, fake, make = env
    other = store.create("Week 2", "en")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    with pytest.raises(ClassRunError) as e:
        cr.start(other, ["--ai", "none"], Settings())
    assert e.value.code == "class_running" and not store.locked(other)
    wait_state(cr, "running")
    cr.stop()


def test_link_gate_none_when_nothing_answers():
    assert link_gate("http://127.0.0.1:9", budget_s=0.3, interval_s=0.1) == "none"


def test_link_gate_survives_a_no_proxy_value_httpx_refuses(monkeypatch):
    """An AI agent's VM had bracketed IPv6 entries in NO_PROXY: httpx raised InvalidURL while making the client,
    and the class stayed at "testing"."""
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "127.0.0.1,localhost,[::1],[fd00::1]:8080")
    monkeypatch.setenv("https_proxy", "http://proxy.example:3128")
    with pytest.raises(httpx.InvalidURL):
        httpx.Client()
    made = []

    def handler(request):
        if request.url.path == "/api/healthz":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(200, json={"nonce": json.loads(request.content)["nonce"]})

    def http(**kw):
        made.append(kw)
        if kw.get("trust_env", True):
            return httpx.Client(**kw)  # raises, as the real one does here
        rest = {k: v for k, v in kw.items() if k != "proxy"}  # noted above; the stand-in network has no proxy
        return httpx.Client(transport=httpx.MockTransport(handler), **rest)

    assert link_gate("https://vote.example.site", budget_s=5, http=http, via_connect=False) == "ok"
    assert made[-1]["trust_env"] is False and made[-1]["proxy"] == "http://proxy.example:3128"
    assert made[-1]["timeout"] == 5  # never more than the budget; up to 20 s a request
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "vote.example.site,[::1]")
    assert link_gate("https://vote.example.site", budget_s=5, http=http, via_connect=False) == "ok"
    assert made[-1]["proxy"] is None  # the address is in NO_PROXY: no proxy


@pytest.mark.slow
def test_real_engine_no_tunnel(tmp_path):
    data = data_dir(str(tmp_path / "data"))
    store = SetStore(data)
    stem = store.create("Real", "en")
    cr = ClassRun(data, store, stop_wait_s=45)
    try:
        cr.start(stem, ["--ai", "none"], Settings(tunnel="none", engine_port=free_port()))
        st = wait_state(cr, "running", "error", timeout=90)
        assert st["state"] == "running", st["error"]
        url = st["presenter_url"]
        base, key = url.split("/present?key=")
        with httpx.Client(base_url=base.replace("localhost", "127.0.0.1"), headers={"X-ARS-Key": key}) as c:
            c.post("/api/presenter/action", json={"action": "next", "session_id": None}).raise_for_status()
            sid = c.get("/api/presenter/state").json()["session"]["id"]
            c.post("/api/presenter/action", json={"action": "start", "session_id": sid}).raise_for_status()
            c.post("/api/presenter/action", json={"action": "stop", "session_id": sid}).raise_for_status()
        cr.stop()
        st = cr.status()
        assert st["state"] == "finished"
        assert Path(st["results"]["run_dir"], "sessions.csv").exists()
        assert Path(st["results"]["zip"]).exists()
    finally:
        cr.shutdown()


posix_only = pytest.mark.skipif(os.name == "nt", reason="process groups are POSIX; Windows uses a job (winjob.py)")


@posix_only
def test_unclean_death_midclass_ends_what_the_engine_started(env, tmp_path, monkeypatch):
    data, store, stem, fake, make = env
    pid_file = tmp_path / "grandchildren.txt"
    monkeypatch.setenv("FAKE_GRANDCHILD", str(pid_file))
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    kids = grandchildren(pid_file)
    assert len(kids) == 1 and pid_alive(kids[0])
    os.kill(fake.procs[0].pid, signal.SIGKILL)
    wait_state(cr, "error")
    assert all_gone(kids)


@posix_only
def test_death_before_ready_ends_what_the_engine_started(env, tmp_path, monkeypatch):
    data, store, stem, fake, make = env
    pid_file = tmp_path / "grandchildren.txt"
    monkeypatch.setenv("FAKE_GRANDCHILD", str(pid_file))
    monkeypatch.setenv("FAKE_NEVER_READY", "1")
    monkeypatch.setenv("FAKE_DIE_AFTER", "0.5")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "error", timeout=40)
    assert "before it was ready" in st["error"]
    kids = grandchildren(pid_file)
    assert len(kids) == 3 and all_gone(kids)


def test_engine_dies_right_after_the_link_check(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_DIE_AFTER_ECHO", "1")
    real_gate = classrun.link_gate

    def gate_then_wait_for_death(*a, **kw):
        result = real_gate(*a, **kw)
        fake.procs[-1].wait(timeout=10)
        return result
    monkeypatch.setattr(classrun, "link_gate", gate_then_wait_for_death)
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "error", timeout=40)
    assert st["attempt"] == 3 and "before the class began" in st["error"]
    assert st["presenter_url"] is None and not store.locked(stem) and class_json(data) is None


def test_failed_recheck_hides_only_the_public_links(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_CHANGE_AFTER", "0.5")
    results = iter(["ok", "none"])
    monkeypatch.setattr(classrun, "link_gate", lambda *a, **kw: next(results))
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    end = time.monotonic() + 10
    while cr.status()["gate"] != "none" and time.monotonic() < end:
        time.sleep(0.05)
    st = cr.status()
    assert st["state"] == "running" and st["gate"] == "none" and st["error"]
    assert st["presenter_url"].endswith("key=SECRETKEY")
    assert st["presenter_remote_url"] is None and st["audience_url"] is None
    cr.stop()


@pytest.mark.skipif(os.name == "nt", reason="checks the off-Windows path")
def test_windows_job_is_a_no_op_elsewhere():
    assert winjob.Job.for_process(os.getpid()) is None


def test_engine_job_is_closed_when_the_engine_ends(env, monkeypatch):
    data, store, stem, fake, make = env
    made = []

    class FakeJob:
        def __init__(self, pid):
            self.pid, self.closed = pid, []

        def close(self, kill=False):
            self.closed.append(kill)
    monkeypatch.setattr(winjob.Job, "for_process", classmethod(lambda cls, pid: made.append(FakeJob(pid)) or made[-1]))
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    fake.procs[0].kill()
    wait_state(cr, "error")
    assert [j.pid for j in made] == [fake.procs[0].pid]
    assert made[0].closed == [True]


def test_engine_lines_are_shown_in_the_console_window(env):
    import io
    data, store, stem, fake, make = env
    cr = make()
    window = io.StringIO()
    cr.echo = window
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    cr.stop()
    wait_state(cr, "finished")
    shown = window.getvalue()
    assert "[simple-ars] simple-ars 9.9.9 ready" in shown
    assert "[simple-ars] Presenter: http://localhost:" in shown and "key=SECRETKEY" in shown  # as the engine prints it
    assert "READY_JSON" not in shown


def test_a_broken_window_never_stops_the_class(env):
    data, store, stem, fake, make = env
    cr = make()

    class Gone:
        encoding = "utf-8"

        def write(self, _):
            raise OSError("window closed")

        def flush(self):
            raise OSError("window closed")

    cr.echo = Gone()
    cr.start(stem, ["--ai", "none"], Settings())
    st = wait_state(cr, "running")
    assert st["presenter_url"]
    cr.stop()
    wait_state(cr, "finished")


def named_config(tmp_path, port=8123):
    (tmp_path / "cred.json").write_text("{}")
    p = tmp_path / "config.yml"
    p.write_text(f"tunnel: abc\ncredentials-file: {tmp_path / 'cred.json'}\ningress:\n"
                 f"  - hostname: vote.example.com\n    service: http://127.0.0.1:{port}\n"
                 "  - service: http_status:404\n")
    return p


def port_of(cmd):
    return cmd[cmd.index("--port") + 1]


def test_named_args_and_port(env, tmp_path):
    data, store, stem, fake, make = env
    cfg = named_config(tmp_path, 8123)
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="named", tunnel_config=str(cfg)))
    wait_state(cr, "running")
    cr.stop()
    cmd = fake.engine_calls()[0][0]
    assert cmd[cmd.index("--cloudflare-tunnel-config") + 1] == str(cfg)
    assert port_of(cmd) == "8123"


def test_public_url_uses_public_port(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="public_url", public_url="https://a.example", public_port=8124))
    wait_state(cr, "running")
    cr.stop()
    cmd = fake.engine_calls()[0][0]
    assert cmd[cmd.index("--public-url") + 1] == "https://a.example" and port_of(cmd) == "8124"


def test_ports_follow_the_tunnel_choice(env, tmp_path):
    data, store, stem, fake, make = env
    ports = {}
    for name, settings in {
            "quick": Settings(tunnel="quick", public_port=8123, engine_port=8456),
            "none": Settings(tunnel="none", public_port=8123, engine_port=8457),
            "public_url": Settings(tunnel="public_url", public_url="https://a.example", public_port=8123,
                                   engine_port=8456)}.items():
        cr = make()
        cr.start(stem, ["--ai", "none"], settings)
        wait_state(cr, "running")
        cr.stop()
        ports[name] = port_of(fake.engine_calls()[-1][0])
    assert ports == {"quick": "8456", "none": "8457", "public_url": "8123"}


def test_class_start_engine_port_busy_names_the_port(env):
    data, store, stem, fake, make = env
    cr = make()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        for tunnel in ("quick", "none"):
            with pytest.raises(ClassRunError) as e:
                cr.start(stem, ["--ai", "none"], Settings(tunnel=tunnel, engine_port=port))
            assert e.value.code == "port_busy" and str(port) in str(e.value)
            assert e.value.extra == {"reason": "engine", "vars": {"port": port}}
    assert not store.locked(stem) and not fake.calls and cr.status()["state"] == "idle"


def test_presenter_key_goes_in_the_environment_only(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.delenv("SIMPLE_ARS_PRESENTER_KEY", raising=False)
    settings.write_env(data, {"SIMPLE_ARS_PRESENTER_KEY": "slides-key"})
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    cmd, kw = fake.engine_calls()[0]
    cr.stop()
    assert kw["env"]["SIMPLE_ARS_PRESENTER_KEY"] == "slides-key"
    assert "slides-key" not in " ".join(cmd)
    monkeypatch.setenv("SIMPLE_ARS_PRESENTER_KEY", "from-the-shell")  # a real environment variable wins
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    cmd, kw = fake.engine_calls()[-1]
    cr.stop()
    assert kw["env"]["SIMPLE_ARS_PRESENTER_KEY"] == "from-the-shell"
    monkeypatch.delenv("SIMPLE_ARS_PRESENTER_KEY")
    settings.write_env(data, {"SIMPLE_ARS_PRESENTER_KEY": None})
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    cmd, kw = fake.engine_calls()[-1]
    cr.stop()
    assert "SIMPLE_ARS_PRESENTER_KEY" not in kw["env"]


def test_pinggy_token_goes_in_the_environment_only(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.delenv("SIMPLE_ARS_PINGGY_TOKEN", raising=False)
    settings.write_env(data, {"SIMPLE_ARS_PINGGY_TOKEN": "fakeTOKEN1"})
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy-pro"))
    wait_state(cr, "running")
    cmd, kw = fake.engine_calls()[0]
    cr.stop()
    assert kw["env"]["SIMPLE_ARS_PINGGY_TOKEN"] == "fakeTOKEN1"
    assert "fakeTOKEN1" not in " ".join(cmd) and "fakeTOKEN1" not in all_logs(data)
    monkeypatch.setenv("SIMPLE_ARS_PINGGY_TOKEN", "fakeFromShell")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy-pro"))
    wait_state(cr, "running")
    kw = fake.engine_calls()[-1][1]
    cr.stop()
    assert kw["env"]["SIMPLE_ARS_PINGGY_TOKEN"] == "fakeFromShell"


@pytest.mark.parametrize("tunnel, args", [
    ("quick", []), ("pinggy", ["--pinggy", "free"]), ("pinggy-pro", ["--pinggy", "pro"]),
    ("none", ["--no-tunnel"]), ("public_url", ["--public-url", "http://127.0.0.1:{port}"])])
def test_every_engine_start_gets_no_update_check(env, tunnel, args):
    data, store, stem, fake, make = env
    port = free_port()
    s = Settings(tunnel=tunnel, engine_port=port, public_port=port, public_url=f"http://127.0.0.1:{port}")
    cr = make()
    cr.start(stem, ["--ai", "none"], s)
    wait_state(cr, "running")
    cmd = fake.engine_calls()[0][0]
    cr.stop()
    assert "--no-update-check" in cmd
    assert cmd[-len(args):] == [a.format(port=port) for a in args] if args else "--pinggy" not in cmd
    assert "--cloudflare-tunnel-config" not in cmd


def test_tunnel_json_code_is_kept_in_the_status(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_TUNNEL_CODE", "session_expired")
    monkeypatch.setenv("FAKE_DIE_AFTER", "30")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy"))
    st = wait_state(cr, "running")
    # a code printed before the address passed its check: the working address clears it
    assert st["tunnel_status"] is None
    proc = fake.procs[0]
    cr._tunnel_line(proc, '{"code": "connection_blocked", "tunnel": "pinggy", "message": "m"}')
    assert cr.status()["tunnel_status"] == {"code": "connection_blocked", "message": "m"}
    cr._tunnel_line(proc, '{"code": "not_a_code"}')
    cr._tunnel_line(proc, "not json")
    assert cr.status()["tunnel_status"]["code"] == "connection_blocked"
    cr._tunnel_line(proc, '{"code": "ok", "tunnel": "pinggy", "message": "works again"}')  # the tunnel recovered
    assert cr.status()["tunnel_status"] is None
    cr.stop()


def test_fatal_tunnel_code_stops_trying(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_TUNNEL_CODE", "token_missing")
    monkeypatch.setenv("FAKE_TUNNEL_EXIT", "1")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy-pro"))
    st = wait_state(cr, "error")
    assert len(fake.engine_calls()) == 1  # no second try: a missing token stays missing
    assert st["tunnel_status"] == {"code": "token_missing", "message": "English message for token_missing"}
    assert "token_missing" in st["error"]


def test_gate_failure_is_a_tunnel_status(env, monkeypatch):
    data, store, stem, fake, make = env
    monkeypatch.setenv("FAKE_NO_POST", "1")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy"))
    st = wait_state(cr, "error", timeout=60)
    assert st["gate"] == "no_post" and st["tunnel_status"]["code"] == "gate_failed_no_post"


def test_url_generation_counts_real_changes(env, monkeypatch):
    data, store, stem, fake, make = env
    port = free_port()
    cr = make()
    assert cr.url_generation == 0
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy-pro", engine_port=port))
    st = wait_state(cr, "running")
    assert st["public_url"] == f"http://127.0.0.1:{port}" and cr.url_generation == 1
    cr.stop()
    assert cr.status()["public_url"] is None
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy-pro", engine_port=port))  # the same address again
    wait_state(cr, "running")
    assert cr.url_generation == 1
    cr.stop()
    # a reconnect that gives the same address: a "changed" line without a new URL is not a change
    monkeypatch.setenv("FAKE_CHANGE_AFTER", "0.3")
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy-pro", engine_port=port))
    wait_state(cr, "running")
    wait(lambda: (cr.status()["audience_url"] or "").endswith("code=5678"))
    assert cr.url_generation == 1
    cr.stop()
    monkeypatch.setenv("FAKE_CHANGE_URL", "1")  # Free: a new session, a new address
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy-pro", engine_port=port))
    wait_state(cr, "running")
    assert cr.url_generation == 1
    wait(lambda: cr.status()["public_url"] == f"http://localhost:{port}")
    assert cr.url_generation == 2 and cr.status()["tunnel_status"] is None
    cr.stop()
    other = free_port()
    monkeypatch.delenv("FAKE_CHANGE_AFTER")
    cr.start(stem, ["--ai", "none"], Settings(tunnel="pinggy-pro", engine_port=other))  # a new class, a new address
    wait_state(cr, "running")
    assert cr.url_generation == 3
    cr.stop()


def test_class_start_named_bad_config(env, tmp_path):
    data, store, stem, fake, make = env
    cr = make()
    with pytest.raises(ClassRunError) as e:
        cr.start(stem, ["--ai", "none"], Settings(tunnel="named", tunnel_config=str(tmp_path / "missing.yml")))
    assert e.value.code == "tunnel_config_bad" and "missing.yml" in str(e.value)
    assert not store.locked(stem) and not fake.calls


def test_named_without_config(env):
    data, store, stem, fake, make = env
    cr = make()
    with pytest.raises(ClassRunError) as e:
        cr.start(stem, ["--ai", "none"], Settings(tunnel="named"))
    assert e.value.code == "no_tunnel_config" and not store.locked(stem)


def test_class_start_port_busy(env):
    data, store, stem, fake, make = env
    cr = make()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        with pytest.raises(ClassRunError) as e:
            cr.start(stem, ["--ai", "none"], Settings(tunnel="public_url", public_url="https://a.example",
                                                      public_port=port))
    assert e.value.code == "port_busy" and str(port) in str(e.value)
    assert not store.locked(stem) and not fake.calls
    assert cr.status()["state"] == "idle"


def test_class_start_binary_config(env, tmp_path):
    data, store, stem, fake, make = env
    b = tmp_path / "x.pem"
    b.write_bytes(b"\xff\xfe\x00\x81")
    with pytest.raises(ClassRunError) as e:
        make().start(stem, ["--ai", "none"], Settings(tunnel="named", tunnel_config=str(b)))
    assert e.value.code == "tunnel_config_bad" and not store.locked(stem)


def test_start_log_has_only_the_config_file_name(env, tmp_path):
    data, store, stem, fake, make = env
    sub = tmp_path / "secretfolder"
    sub.mkdir()
    cfg = named_config(sub)
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings(tunnel="named", tunnel_config=str(cfg)))
    wait_state(cr, "running")
    cr.stop()
    text = (data / "console.log").read_text(encoding="utf-8")
    assert "config.yml" in text and "secretfolder" not in text


@pytest.mark.parametrize("host", ["0.0.0.0", "127.0.0.1"])
def test_port_free_sees_listeners(host):
    with socket.socket() as s:
        s.bind((host, 0))
        s.listen()
        assert classrun.port_free(s.getsockname()[1]) is False


def test_port_free_after_a_connection_closed():
    srv = socket.socket()
    if os.name != "nt":  # as uvicorn does; Linux lets a port in TIME_WAIT be bound again only then
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]
    cli = socket.create_connection(("127.0.0.1", port))
    conn, _ = srv.accept()
    conn.close()
    cli.close()
    srv.close()
    assert classrun.port_free(port) is True


# ---- sets in folders -----------------------------------------------------------------------------------------

def test_class_runs_on_a_set_in_a_folder(env):
    data, store, stem, fake, make = env
    folder = store.sets_dir / "a" / "b"
    folder.mkdir(parents=True)
    sid = store.create("T", "en", "a/b")
    assert sid == "a/b/T"
    cr = make()
    cr.start(sid, ["--ai", "none"], Settings())
    st = wait_state(cr, "running")
    assert st["set"] == "a/b/T" and store.locked("a/b/T")
    assert class_json(data)["set"] == "a/b/T"
    assert fake.engine_calls()[0][0][3] == str(folder / "T.yaml")
    cr.stop()
    assert not store.locked("a/b/T")


def test_class_start_locks_the_set_as_spelled_on_disk(env):
    data, store, stem, fake, make = env
    cr = make()
    cr.start(stem.upper(), ["--ai", "none"], Settings())
    st = wait_state(cr, "running")
    assert st["set"] == stem and class_json(data)["set"] == stem
    cr.stop()


def test_class_start_missing_set(env):
    data, store, stem, fake, make = env
    with pytest.raises(ClassRunError) as e:
        make().start("no/such", ["--ai", "none"], Settings())
    assert e.value.code == "set_not_found" and not fake.calls


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="needs a file the user cannot read")
def test_class_start_unreadable_file_says_make_it_available_offline(env):
    data, store, stem, fake, make = env
    path = store.yaml_path(stem)
    path.chmod(0)
    try:
        with pytest.raises(ClassRunError) as e:
            make().start(stem, ["--ai", "none"], Settings())
    finally:
        path.chmod(0o644)
    assert e.value.code == "set_unreadable"
    assert "If this file is in Dropbox, Google Drive or iCloud, make it available offline and try again." in str(e.value)
    assert not store.locked(stem) and not fake.calls


def test_recover_after_the_layout_move_finds_the_old_set(env):
    from simple_ars_console.layout import migrate_old_layout
    data, store, stem, fake, make = env
    old = data / "sets" / "x"
    old.mkdir(parents=True)
    (old / "x.yaml").write_text("title: X\nlanguage: en\nquestions:\n"
                                "  - {id: q1, type: choice, title: Q, options: [Y, N]}\n", encoding="utf-8")
    cr = make()
    cr.start(stem, ["--ai", "none"], Settings())
    wait_state(cr, "running")
    saved = class_json(data)
    # What an earlier console wrote for a class on its set "x" (old layout: sets/x/x.yaml).
    (data / "class.json").write_text(json.dumps({**saved, "set": "x"}), encoding="utf-8")
    # The console restarts while the class runs; the sets move into the new layout.
    assert migrate_old_layout(data / "sets", data / "backups") == []
    assert (data / "sets" / "x.yaml").is_file() and not old.exists()
    later = ClassRun(data, SetStore(data), popen=fake, **FAST)
    offer = later.recover()
    assert offer["kind"] == "live" and offer["set"] == "x"
    later.reconnect()
    assert later.store.locked("x") and later.store.yaml_path("x") == data / "sets" / "x.yaml"
    later.stop()
    assert not later.store.locked("x")
