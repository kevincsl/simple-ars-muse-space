"""The support logs: log rotation, AI call logging, and the zip a teacher sends (no secrets, no answers)."""
import json
import os
import threading
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from simple_ars_console import aiq, settings
from simple_ars_console import app as app_module
from simple_ars_console.aidetect import AiStatus
from simple_ars_console.aiq import Proposals, ProposalError
from simple_ars_console.paths import data_dir
from simple_ars_console.sets import SetStore

BASE = "http://127.0.0.1:8300"
H = {"X-Console": "1"}
KEY = "sk-ant-TOPSECRET-123"
PRESENTER = "PRESENTERKEY9"
GOOD = 'title: "Planets"\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: "Biggest planet?"\n    options: ["Mars", "Jupiter"]\n'
BAD = 'title: "Planets"\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: "x"\n    options: ["Only"]\n'
REQUEST = "make-a-quiz-about-my-private-lesson-zebra"


@pytest.fixture
def data(tmp_path):
    return data_dir(str(tmp_path / "data"))


def lines(data):
    return (data / "console.log").read_text(encoding="utf-8")


def test_log_rotates_at_the_limit(data, monkeypatch):
    monkeypatch.setattr(settings, "LOG_LIMIT", 200)
    for i in range(10):
        settings.log(data, f"line {i} " + "x" * 50)
    assert (data / "console.log.1").is_file()
    assert (data / "console.log").stat().st_size <= 200 + 100
    settings.log(data, "after")
    assert "after" in lines(data)
    # an older .1 is replaced, never kept as .2
    for i in range(10):
        settings.log(data, f"again {i} " + "y" * 50)
    assert not (data / "console.log.2").exists()


def test_log_threads_do_not_lose_lines(data, monkeypatch):
    monkeypatch.setattr(settings, "LOG_LIMIT", 10_000_000)
    def work(n):
        for i in range(50):
            settings.log(data, f"t{n} {i}")
    ts = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(lines(data).splitlines()) == 200


def proposals(data, fake):
    p = Proposals(SetStore(data), fake)
    p.log = lambda m: settings.log(data, m)
    p.ai_label = "claude (sonnet)"
    return p


def fake_ok(prompt, attachments):
    return {"summary": "s", "proposal_yaml": GOOD, "embed": []}
fake_ok.supports_attachments = True


def test_ai_call_ok_is_logged_without_the_request(data):
    settings.write_env(data, {"SIMPLE_ARS_AI_API_KEY": KEY})
    p = proposals(data, fake_ok)
    p.start("create", REQUEST)
    p.wait(20)
    text = lines(data)
    assert "ai: write create, claude (sonnet)" in text and "ok" in text
    assert f"request {len(REQUEST)} characters" in text
    assert REQUEST not in text and "Jupiter" not in text


def test_ai_call_check_errors_are_logged(data):
    p = proposals(data, lambda prompt, att: {"summary": "", "proposal_yaml": BAD, "embed": []})
    p.start("create", REQUEST)
    p.wait(20)
    text = lines(data)
    assert "check errors, first:" in text and "try 3" in text and "ended with an error" in text
    assert REQUEST not in text


def test_ai_call_failure_logs_error_and_stderr_masked(data):
    settings.write_env(data, {"SIMPLE_ARS_AI_API_KEY": KEY})

    def boom(prompt, attachments):
        e = ProposalError(f"the AI call failed: bad key {KEY}")
        e.stderr = f"line one\nauth failed for {KEY}\n" + "z" * 3000
        raise e
    p = proposals(data, boom)
    p.start("create", REQUEST)
    p.wait(20)
    text = lines(data)
    assert "failed after" in text and "stderr: line one" in text
    assert KEY not in text and "***" in text and REQUEST not in text
    assert len(text) < 6000


def test_claude_failure_keeps_stderr(monkeypatch):
    class Done:
        returncode = 1
        stdout = b""
        stderr = b"first\nsecond problem\n"
    monkeypatch.setattr(aiq.subprocess, "run", lambda *a, **k: Done())
    with pytest.raises(ProposalError) as e:
        aiq.make_claude_call("claude")("p", [])
    assert "second problem" in e.value.stderr


# ---- the zip --------------------------------------------------------------------------------------------------

def fill(data):
    settings.write_env(data, {"SIMPLE_ARS_AI_API_KEY": KEY, "SIMPLE_ARS_AI_MODEL": "m"})
    (data / "settings.json").write_text('{"tunnel": "public_url", "public_url": "https://ars.example.org/x?key=%s"}' % PRESENTER)
    (data / "sets" / "mine").mkdir()
    (data / "sets" / "mine" / "mine.yaml").write_text(f"title: {KEY}\n")
    (data / "backups" / "b.yaml").write_text(KEY)
    (data / "class.json").write_text(KEY)
    (data / "console.log").write_text(f"old line key={PRESENTER} and {KEY}\n")
    (data / "console.log.1").write_text("older\n")
    runs = data / "runs"
    for i in range(7):
        p = runs / f"console-20261201-10000{i}-{i}.log"
        p.write_text(f"engine says http://x/present?key={PRESENTER} " + '{"presenter_key": "%s"}\n' % PRESENTER)
        os.utime(p, (1000 + i, 1000 + i))
    for i in range(5):
        r = runs / f"2026120{i + 1}-100000"
        r.mkdir()
        events = [
            {"type": "run_started", "question_file": "a.yaml", "questions": 2},
            {"type": "vote", "session_id": "s", "device_id": "dev", "ip": "1.2.3.4", "option": 1, "text": "STUDENTANSWER"},
            {"type": "name_set", "device_id": "dev", "name": "STUDENTNAME"},
            {"type": "names_checked", "results": [{"name": "STUDENTNAME"}]},
            {"type": "term_hidden", "term": "STUDENTANSWER"},
            {"type": "session_ended", "session_id": "s", "results": {"top": "STUDENTANSWER"}, "reason": "x"},
            {"type": "tunnel_url", "url": "https://abc.trycloudflare.com/?key=" + PRESENTER},
        ]
        (r / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\nnot json\n")
        for name in ("answers.csv", "sessions.csv", "names.csv", "ai_calls.jsonl", "state.json", "report.pdf"):
            (r / name).write_text(f"STUDENTANSWER {KEY} {PRESENTER}")


def test_zip_holds_only_allowed_files(data):
    fill(data)
    about = "about"
    z = zipfile.ZipFile(app_module.support.make_zip(data, about, secrets=[KEY]))
    names = sorted(z.namelist())
    assert names == sorted([
        "about.txt", "console.log", "console.log.1",
        *[f"runs/console-20261201-10000{i}-{i}.log" for i in range(2, 7)],
        *[f"runs/2026120{i}-100000/events.jsonl" for i in (3, 4, 5)],
    ])
    for n in names:
        body = z.read(n).decode("utf-8")
        for secret in (KEY, PRESENTER, "STUDENTANSWER", "STUDENTNAME", "dev", "1.2.3.4"):
            if n == "about.txt":
                continue
            assert secret not in body, (n, secret)
    events = z.read("runs/20261205-100000/events.jsonl").decode()
    assert "run_started" in events and "session_ended" in events and "vote" not in events


def test_support_endpoint(data, monkeypatch):
    fill(data)

    async def detect(env, api=None):
        return AiStatus(chosen="claude", available=["claude"], details={"antigravity": "Antigravity (agy) not found"},
                        missing=["antigravity"], api="anthropic")
    c = TestClient(app_module.create_app(data, detect=detect, port=8311), base_url="http://127.0.0.1:8311")
    import time
    for _ in range(200):
        if c.get("/api/state").json()["ai"]["state"] == "done":
            break
        time.sleep(0.05)
    r = c.post("/api/support/logs", json={}, headers=H)
    assert r.status_code == 200
    path = Path(r.json()["path"])
    assert path.parent == data / "exports" and path.name.startswith("support-logs-") and path.is_file()
    z = zipfile.ZipFile(path)
    about = z.read("about.txt").decode()
    for want in ("Console:", "simple-ars (core):", "Python:", "claude: ready", "antigravity: not ready",
                 "Tunnel: public_url (address host: ars.example.org, port 8000)", str(data), "Console port: 8311"):
        assert want in about, want
    for n in z.namelist():
        body = z.read(n).decode()
        assert KEY not in body and PRESENTER not in body, n
    assert c.post("/api/support/logs", json={}).status_code == 403  # needs X-Console
    log_text = lines(data)
    assert "ai: claude: ready" in log_text and "support: made support-logs-" in log_text


def test_settings_changes_are_logged_without_secrets(data):
    c = TestClient(app_module.create_app(data, detect=lambda env, api=None: _none()), base_url=BASE)
    assert c.post("/api/settings", json={"tunnel": "none", "public_url": "https://secret.example/?key=K9"}, headers=H).status_code == 200
    assert c.post("/api/settings/ai-env", json={"api_key": KEY, "model": "m"}, headers=H).status_code == 200
    text = lines(data)
    assert "settings: changed public_url, tunnel=none" in text
    assert "AI settings changed: api_key, model" in text
    assert KEY not in text and "secret.example" not in text


async def _none():
    return AiStatus()


def test_about_text_named_and_port_lines(tmp_path):
    from simple_ars_console import support
    common = dict(console_version="1", core_version="2", port=8300, os_name="x", python="3", ai_choice="none",
                  ai_lines=[])
    a = support.about_text(tmp_path, tunnel="named", public_url="", tunnel_config="/secret/folder/config.yml",
                           named_host="vote.example.com", **common)
    assert "Tunnel: named (config file: config.yml, host: vote.example.com)" in a
    assert "/secret/folder" not in a
    b = support.about_text(tmp_path, tunnel="public_url", public_url="https://a.example.org/x", public_port=8123,
                           **common)
    assert "Tunnel: public_url (address host: a.example.org, port 8123)" in b
