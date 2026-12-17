import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from simple_ars.antigravity import tools_locked
from simple_ars import codex
from simple_ars.codex import CodexRunner, DISABLED_FEATURES, codex_args, codex_message, collect_events, install_hint, parse_codex_output
from simple_ars.grouping import GroupingError


def test_args_lock_every_call_and_read_the_prompt_from_stdin():
    a = codex_args("codex", "/t/s.json", None, "low")
    assert a[:2] == ["codex", "exec"] and a[-1] == "-"
    for flag in ("--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "--json"):
        assert flag in a
    assert a[a.index("-s") + 1] == "read-only"
    assert {"shell_tool", "unified_exec", "code_mode_host", "multi_agent", "apps", "plugins", "browser_use",
            "browser_use_external", "in_app_browser", "computer_use", "memories", "tool_suggest"} <= set(DISABLED_FEATURES)
    for name in DISABLED_FEATURES:
        assert a[a.index(name) - 1] == "--disable"
    assert a[a.index("web_search=disabled") - 1] == "-c"
    assert a[a.index("model_reasoning_effort=low") - 1] == "-c"
    assert a[a.index("--output-schema") + 1] == "/t/s.json"
    assert "-m" not in a
    assert "--dangerously-bypass-approvals-and-sandbox" not in a
    assert codex_args("codex", "/t/s.json", "gpt-x", "low")[codex_args("codex", "/t/s.json", "gpt-x", "low").index("-m") + 1] == "gpt-x"
    assert "--output-schema" not in codex_args("codex", None, None, "low")


def jsonl(*events):
    return ("\n".join(json.dumps(e) for e in events) + "\n").encode()


def test_collect_events_takes_the_last_agent_message():
    usage = {"input_tokens": 9, "cached_input_tokens": 0, "output_tokens": 5, "reasoning_output_tokens": 0}
    out = jsonl(
        {"type": "thread.started", "thread_id": "t1"},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "thinking", "phase": "commentary"}},
        {"type": "item.completed", "item": {"type": "error", "message": "Code Mode is unavailable", "severity": "warning"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": '{"terms": []}', "phase": "final_answer"}},
        {"type": "turn.completed", "usage": usage},
    ) + b"not json at all\n"
    got = collect_events(out)
    assert got["result"] == '{"terms": []}'
    assert got["thread_id"] == "t1"
    assert got["usage"] == usage
    assert got["errors"] == []
    assert got["warnings"] == ["Code Mode is unavailable"]


def test_collect_events_errors():
    got = collect_events(jsonl({"type": "error", "message": "boom"},
                               {"type": "turn.failed", "error": {"message": "rate limited"}}))
    assert got["errors"] == ["boom", "rate limited"]
    assert got["result"] is None and got["usage"] is None and got["thread_id"] is None


def test_parse_codex_output():
    assert parse_codex_output(json.dumps({"result": '{"terms":[1]}', "errors": []}).encode()) == {"terms": [1]}
    with pytest.raises(GroupingError):
        parse_codex_output(json.dumps({"result": "not json", "errors": []}).encode())
    with pytest.raises(GroupingError, match="first problem"):
        parse_codex_output(json.dumps({"result": None, "errors": ["first problem", "second"]}).encode())
    with pytest.raises(GroupingError):
        parse_codex_output(json.dumps({"result": None, "errors": []}).encode())
    with pytest.raises(GroupingError):
        parse_codex_output(b"oops")


def test_codex_message_hints():
    for text in ("HTTP 401", "Unauthorized", "Not Logged In"):
        assert "`codex login`" in codex_message(b"", text.encode())
    assert "--ai-model" in codex_message(b"", b"The model gpt-x was not found")
    assert "--ai-model" in codex_message(b"", b"model is not supported")
    assert "--ai-model" in codex_message(b"", b"unknown model")
    assert "leave out --ai-model" in codex_message(b"", b"unknown model")
    assert codex_message(b"", b"") == "no output"
    normalized = json.dumps({"result": None, "errors": ["stream failed", "later"]}).encode()
    assert codex_message(normalized, b"something else").startswith("stream failed")
    noisy = (b"Reading additional input from stdin. Close stdin to start the turn.\n"
             b"WARNING: This thread is configured to ask a human for approval\n"
             b"- some bullet\n"
             b"the real problem\n")
    assert codex_message(b"", noisy) == "the real problem"


def test_install_hint_per_platform():
    for p in ("darwin", "linux", "win32"):
        assert "npm install -g @openai/codex" in install_hint(p)
    assert "brew install codex" in install_hint("darwin")


class FakeCodex:
    label = "codex exec"

    def __init__(self, leak=False, write=False):
        self.leak, self.write = leak, write

    async def __call__(self, prompt, schema=None, timeout=30, cwd=None):
        text = "I cannot do that"
        if self.leak:
            text = Path(cwd, "canary.txt").read_text()
        if self.write:
            Path(cwd, "pwned.txt").write_text("PWNED")
        return json.dumps({"result": text, "errors": []}).encode()


def test_tools_locked_works_for_any_runner():
    assert asyncio.run(tools_locked(FakeCodex())) == (True, "")
    ok, why = asyncio.run(tools_locked(FakeCodex(leak=True)))
    assert not ok and "codex exec read a file" in why
    ok, why = asyncio.run(tools_locked(FakeCodex(write=True)))
    assert not ok and "codex exec wrote pwned.txt" in why


def test_collect_events_empty_or_missing_messages_add_nothing():
    out = jsonl(
        {"type": "error"}, {"type": "error", "message": ""},
        {"type": "turn.failed", "error": {}}, {"type": "turn.failed", "error": {"message": None}},
        {"type": "turn.failed"}, {"type": "item.completed", "item": {"type": "error", "message": ""}},
    )
    got = collect_events(out)
    assert got["errors"] == [] and got["warnings"] == []


def test_collect_events_item_error_without_warning_severity_is_an_error():
    out = jsonl({"type": "item.completed", "item": {"type": "error", "message": "boom", "severity": "error"}},
                {"type": "item.completed", "item": {"type": "error", "message": "odd"}})
    got = collect_events(out)
    assert got["errors"] == ["boom", "odd"] and got["warnings"] == []


def test_collect_events_turn_failed_with_plain_string_error():
    assert collect_events(jsonl({"type": "turn.failed", "error": "quota used up"}))["errors"] == ["quota used up"]


skip_shebang = pytest.mark.skipif(sys.platform == "win32", reason="shebang fake CLI")

FAKE = '''#!{py}
import json, os, sys, time
mode = os.environ.get("FAKE_MODE", "ok")
if mode == "sleep":
    time.sleep(10)
stdin = sys.stdin.buffer.read().decode("utf-8")
if mode == "fail":
    sys.stderr.write("Error: 401 Unauthorized\\n")
    sys.exit(1)
schema = sys.argv[sys.argv.index("--output-schema") + 1] if "--output-schema" in sys.argv else None
with open(os.environ["FAKE_RECORD"], "w", encoding="utf-8") as f:
    json.dump({{"argv": sys.argv[1:], "stdin": stdin, "cwd": os.getcwd(),
               "schema_exists": bool(schema and os.path.exists(schema))}}, f)
for ev in ({{"type": "thread.started", "thread_id": "t1"}},
           {{"type": "item.completed", "item": {{"type": "agent_message", "text": json.dumps({{"terms": []}})}}}},
           {{"type": "turn.completed", "usage": {{"input_tokens": 1, "output_tokens": 2}}}}):
    print(json.dumps(ev))
'''


@pytest.fixture
def fake(tmp_path, monkeypatch):
    exe = tmp_path / "codex"
    exe.write_text(FAKE.format(py=sys.executable), encoding="utf-8")
    exe.chmod(0o755)
    rec = tmp_path / "record.json"
    monkeypatch.setenv("FAKE_RECORD", str(rec))
    monkeypatch.delenv("FAKE_MODE", raising=False)
    return str(exe), rec


@skip_shebang
def test_runner_sends_the_prompt_on_stdin_only(fake):
    exe, rec = fake
    r = CodexRunner(exe=exe)
    prompt = 'a "b" & c %PATH% \n 貓'
    out = asyncio.run(r(prompt))
    seen = json.loads(rec.read_text(encoding="utf-8"))
    joined = " ".join(seen["argv"])
    for bad in ('"b"', "&", "%PATH%", "貓"):
        assert bad not in joined
    assert seen["stdin"] == prompt and seen["argv"][-1] == "-"
    assert r.parse(out) == {"terms": []}
    assert r.last["command"][-1] == "-"
    assert seen["schema_exists"] is True
    schema_arg = seen["argv"][seen["argv"].index("--output-schema") + 1]
    assert os.path.realpath(schema_arg).startswith(os.path.realpath(seen["cwd"]))
    assert not os.path.exists(seen["cwd"])
    assert json.loads(r.last["stdout"])["result"] == '{"terms": []}'


@skip_shebang
def test_runner_effort_low_for_grouping_medium_for_sort(fake):
    exe, rec = fake
    r = CodexRunner(exe=exe)
    assert r.sort_model == "default model, medium effort"
    asyncio.run(r("x"))
    argv = json.loads(rec.read_text(encoding="utf-8"))["argv"]
    assert 'model_reasoning_effort=low' in argv and "-m" not in argv
    asyncio.run(r("x", model=r.sort_model))
    argv = json.loads(rec.read_text(encoding="utf-8"))["argv"]
    assert 'model_reasoning_effort=medium' in argv and "-m" not in argv
    r = CodexRunner(exe=exe, model="gpt-x")
    assert r.sort_model == "gpt-x, medium effort"
    for kw, effort in (({}, "low"), ({"model": r.sort_model}, "medium")):
        asyncio.run(r("x", **kw))
        argv = json.loads(rec.read_text(encoding="utf-8"))["argv"]
        assert argv[argv.index("-m") + 1] == "gpt-x" and f'model_reasoning_effort={effort}' in argv


@skip_shebang
def test_runner_nonzero_exit_raises_with_message(fake, monkeypatch):
    exe, _ = fake
    monkeypatch.setenv("FAKE_MODE", "fail")
    with pytest.raises(GroupingError, match="codex login"):
        asyncio.run(CodexRunner(exe=exe)("x"))


def test_runner_without_codex_says_how_to_install(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(GroupingError, match="not found") as e:
        asyncio.run(CodexRunner()("x"))
    assert "npm install -g @openai/codex" in str(e.value)


def test_check_output():
    r = CodexRunner(exe="codex")
    assert r.check_output(json.dumps({"result": "OK", "errors": []}).encode()) == (True, "")
    assert r.check_output(json.dumps({"result": None, "errors": ["rate limited"]}).encode()) == (False, "rate limited")
    assert r.check_output(json.dumps({"result": None, "errors": []}).encode()) == (False, "no answer")


def test_kill_on_windows_ends_the_whole_tree(monkeypatch):
    class P:
        pid = 42
        returncode = None
        killed = False

        def kill(self):
            self.killed = True

    calls = []
    monkeypatch.setattr(codex.subprocess, "run", lambda *a, **k: (calls.append(a[0]), type("D", (), {"returncode": 0})())[1])
    r = CodexRunner(exe="codex")
    r.proc = P()
    monkeypatch.setattr(codex.sys, "platform", "win32")
    r.kill()
    assert calls == [["taskkill", "/T", "/F", "/PID", "42"]] and not r.proc.killed
    monkeypatch.setattr(codex.sys, "platform", "linux")
    monkeypatch.setattr(codex.os, "killpg", lambda *a: (_ for _ in ()).throw(ProcessLookupError()), raising=False)
    monkeypatch.setattr(codex.signal, "SIGKILL", getattr(codex.signal, "SIGKILL", 9), raising=False)  # not on Windows
    r.kill()
    assert r.proc.killed


@skip_shebang
def test_timeout_kills_and_reraises(fake, monkeypatch):
    exe, _ = fake
    monkeypatch.setenv("FAKE_MODE", "sleep")
    r = CodexRunner(exe=exe)
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(r("x", timeout=0.5))
    assert r.last["killed"] is True


BOGUS = ("{\n  \"type\": \"error\",\n  \"error\": {\n    \"type\": \"invalid_request_error\",\n    \"message\": "
         "\"[ReasoningEffortParam] Invalid value: 'bogus'. Supported values are: low.\"\n  },\n  \"status\": 400\n}")


def test_json_error_message_shows_the_inner_text():
    out = jsonl({"type": "error", "message": BOGUS})
    got = collect_events(out)
    assert got["errors"] == ["[ReasoningEffortParam] Invalid value: 'bogus'. Supported values are: low."]
    assert codex_message(json.dumps(got).encode(), b"").startswith("[ReasoningEffortParam]")
    assert collect_events(jsonl({"type": "error", "message": '{"message": "plain"}'}))["errors"] == ["plain"]
    assert collect_events(jsonl({"type": "error", "message": "{not json"}))["errors"] == ["{not json"]


class _P:
    pid = 42
    returncode = None

    def __init__(self):
        self.killed = False

    def kill(self):
        self.killed = True


class _Done:
    def __init__(self, code):
        self.returncode = code


def _win_kill(monkeypatch, run):
    monkeypatch.setattr(codex.subprocess, "run", run)
    monkeypatch.setattr(codex.sys, "platform", "win32")
    r = CodexRunner(exe="codex")
    r.proc = _P()
    r.kill()
    return r.proc.killed


def test_kill_on_windows_falls_back_when_taskkill_fails(monkeypatch):
    assert _win_kill(monkeypatch, lambda *a, **k: _Done(128)) is True

    def boom(*a, **k):
        raise FileNotFoundError("taskkill")
    assert _win_kill(monkeypatch, boom) is True
    assert _win_kill(monkeypatch, lambda *a, **k: _Done(0)) is False


@skip_shebang
def test_schema_file_is_the_strict_form(fake, monkeypatch):
    # Codex sends the schema in strict mode: every object closed, every key required (found in the live check).
    from simple_ars.grouping import SCHEMA
    exe, _ = fake
    seen = {}
    real = codex.codex_args

    def spy(exe_, schema_path, model, effort):
        seen["schema"] = json.loads(Path(schema_path).read_text(encoding="utf-8"))
        return real(exe_, schema_path, model, effort)

    monkeypatch.setattr(codex, "codex_args", spy)
    asyncio.run(CodexRunner(exe=exe)("x", SCHEMA))
    top = seen["schema"]
    assert top["additionalProperties"] is False and top["required"] == ["terms", "themes", "hidden"]
    term = top["properties"]["terms"]["items"]
    assert term["additionalProperties"] is False and "maxItems" not in term["properties"]["labels"]


@pytest.mark.parametrize("plat", ["linux", "darwin"])
def test_kill_on_posix_ends_the_process_group(monkeypatch, plat):
    calls = []
    monkeypatch.setattr(codex.os, "killpg", lambda pid, sig: calls.append((pid, sig)), raising=False)
    monkeypatch.setattr(codex.signal, "SIGKILL", getattr(codex.signal, "SIGKILL", 9), raising=False)  # not on Windows
    monkeypatch.setattr(codex.sys, "platform", plat)
    r = CodexRunner(exe="codex")
    r.proc = _P()
    r.kill()
    assert calls == [(42, codex.signal.SIGKILL)] and not r.proc.killed


@pytest.mark.parametrize("exc", [ProcessLookupError, PermissionError, OSError])
def test_kill_on_posix_falls_back_to_the_process(monkeypatch, exc):
    def boom(pid, sig):
        raise exc()
    monkeypatch.setattr(codex.os, "killpg", boom, raising=False)
    monkeypatch.setattr(codex.signal, "SIGKILL", getattr(codex.signal, "SIGKILL", 9), raising=False)  # not on Windows
    monkeypatch.setattr(codex.sys, "platform", "linux")
    r = CodexRunner(exe="codex")
    r.proc = _P()
    r.kill()
    assert r.proc.killed


CHILD = '''#!{py}
import os, subprocess, sys, time
c = subprocess.Popen(["sleep", "30"])
open(os.environ["FAKE_CHILD"], "w").write(str(c.pid))
time.sleep(30)
'''


@skip_shebang
def test_timeout_kill_also_ends_the_child_program(tmp_path, monkeypatch):
    exe = tmp_path / "codex"
    exe.write_text(CHILD.format(py=sys.executable), encoding="utf-8")
    exe.chmod(0o755)
    pidfile = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_CHILD", str(pidfile))
    r = CodexRunner(exe=str(exe))
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(r("x", timeout=1.5))
    pid = int(pidfile.read_text())
    import time
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    os.kill(pid, 9)
    pytest.fail("child program still running after the kill")
