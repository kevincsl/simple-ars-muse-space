import asyncio
import json
from pathlib import Path

import pytest

from simple_ars.antigravity import tools_locked
from simple_ars.codex import DISABLED_FEATURES, codex_args, codex_message, collect_events, install_hint, parse_codex_output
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
    assert a[a.index('web_search="disabled"') - 1] == "-c"
    assert a[a.index('model_reasoning_effort="low"') - 1] == "-c"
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
