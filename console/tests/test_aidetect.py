import asyncio

import pytest

from simple_ars_console import aidetect
from simple_ars_console.aidetect import AiStatus, detect, engine_args, extra_path, pick

KEY = "SIMPLE_ARS_AI_API_KEY"


def fakes(**results):
    calls = []
    makers = {}
    for name in ("claude", "antigravity", "codex", "openai", "anthropic"):
        ok, why = results.get(name, (False, "no"))

        async def m(env, exe, name=name, ok=ok, why=why):
            calls.append((name, exe))
            return ok, why
        makers[name] = m
    return makers, calls


def run(env=None, which=lambda n: None, makers=None, exists=lambda p: False, api=None):
    return asyncio.run(detect(env or {}, which=which, makers=makers, exists=exists, api=api))


def test_claude_first_when_it_works():
    makers, calls = fakes(claude=(True, ""), antigravity=(True, ""))
    st = run(which=lambda n: "/bin/" + n, makers=makers)
    assert st.chosen == "claude" and st.available == ["claude", "antigravity"]
    assert engine_args(st) == ["--ai", "claude"]


def test_falls_back_to_agy():
    makers, _ = fakes(claude=(False, "not logged in\nmore"), antigravity=(True, ""))
    st = run(which=lambda n: "/bin/" + n, makers=makers)
    assert st.chosen == "antigravity"
    assert st.details["claude"] == "not logged in"


def test_agy_needs_tool_lock():
    makers, _ = fakes(antigravity=(False, "safety test failed: x"))
    st = run(which=lambda n: "/bin/agy" if n == "agy" else None, makers=makers)
    assert st.chosen == "none" and "safety" in st.details["antigravity"]


def test_api_from_env():
    makers, calls = fakes(anthropic=(True, ""))
    st = run({KEY: "sk-secret"}, makers=makers)
    assert st.chosen == "anthropic" and ("anthropic", None) in calls
    makers, calls = fakes(openai=(True, ""))
    st = run({KEY: "k", "SIMPLE_ARS_AI_BASE_URL": "http://x/v1", "SIMPLE_ARS_AI_MODEL": "m"}, makers=makers)
    assert st.chosen == "openai"


def test_openai_needs_model_and_no_key_leak():
    makers, calls = fakes(openai=(True, ""))
    st = run({KEY: "sk-secret", "SIMPLE_ARS_AI_BASE_URL": "http://x/v1"}, makers=makers)
    assert st.chosen == "none" and not calls
    assert "model" in st.details["openai"] and "sk-secret" not in str(st.details)


def test_none_when_nothing_works():
    makers, _ = fakes()
    st = run(makers=makers)
    assert st.chosen == "none" and st.available == []
    assert engine_args(st) == ["--ai", "none"]
    assert set(st.details) >= {"claude", "antigravity"}


def test_pick_respects_choice():
    st = AiStatus("claude", ["claude", "antigravity"])
    assert pick(st, "antigravity") == "antigravity"


def test_pick_never_replaces_an_unavailable_choice():
    st = AiStatus("claude", ["claude"])
    assert pick(st, "openai") == "none" and pick(st, "antigravity") == "none"
    assert pick(st, None) == "claude"  # never chosen: automatic


def test_pick_automatic_when_nothing_works():
    assert pick(AiStatus(), None) == "none"


def test_missing_lists_ais_not_found_or_not_set_up():
    makers, _ = fakes(antigravity=(False, "not signed in"))
    st = run(which=lambda n: "/bin/agy" if n == "agy" else None, makers=makers)
    assert set(st.missing) == {"claude", "codex", "anthropic"} and "antigravity" not in st.missing
    assert st.api == "anthropic"


def test_api_kind_given_by_the_teacher():
    makers, calls = fakes(openai=(True, ""))
    st = run({KEY: "k", "SIMPLE_ARS_AI_MODEL": "m"}, makers=makers, api="openai")  # no address: OpenAI itself
    assert st.api == "openai" and st.available == ["openai"] and ("openai", None) in calls
    makers, calls = fakes(anthropic=(True, ""))
    st = run({KEY: "k", "SIMPLE_ARS_AI_BASE_URL": "http://x/v1"}, makers=makers, api="anthropic")
    assert st.api == "anthropic" and st.available == ["anthropic"]


def test_claude_found_outside_path():
    makers, calls = fakes(claude=(True, ""))
    from simple_ars_console import aidetect
    target = aidetect.claude_candidates()[-1]
    st = run(makers=makers, exists=lambda p: p == target)
    assert st.chosen == "claude" and calls == [("claude", target)]
    from pathlib import Path
    assert extra_path(st) == [Path(target).parent]


def test_no_extra_path_when_on_path():
    makers, _ = fakes(claude=(True, ""))
    assert extra_path(run(which=lambda n: "/bin/" + n, makers=makers)) == []


def test_slow_check_times_out_and_others_still_pass(monkeypatch):
    import time
    monkeypatch.setattr(aidetect, "CHECK_TIMEOUT_S", 0.2)
    makers, _ = fakes(antigravity=(True, ""))

    async def slow(env, exe):
        await asyncio.sleep(5)
        return True, ""
    makers["claude"] = slow
    t0 = time.monotonic()
    st = run(which=lambda n: "/bin/" + n, makers=makers)
    assert time.monotonic() - t0 < 2
    assert st.chosen == "antigravity" and "no answer within" in st.details["claude"]


def test_api_key_masked_in_details():
    async def bad(env, exe):
        return False, "401 for key sk-secret-1"
    makers, _ = fakes()
    makers["anthropic"] = bad
    st = run({KEY: "sk-secret-1"}, makers=makers)
    assert "sk-secret-1" not in st.details["anthropic"] and "***" in st.details["anthropic"]


@pytest.mark.slow
def test_real_detection_if_claude_present():
    import shutil
    if not shutil.which("claude"):
        pytest.skip("claude not on PATH")
    st = asyncio.run(detect({}))
    assert st.chosen in ("claude", "antigravity", "anthropic", "none")


def test_pick_none_switches_ai_off():
    st = AiStatus(chosen="claude", available=["claude"])
    assert pick(st, "none") == "none"


def test_codex_before_api_when_only_codex_and_openai_pass():
    makers, _ = fakes(codex=(True, ""), openai=(True, ""))
    st = run({KEY: "k", "SIMPLE_ARS_AI_MODEL": "m"}, which=lambda n: "/bin/" + n, makers=makers, api="openai")
    assert st.chosen == "codex" and st.available == ["codex", "openai"]


def test_codex_not_found():
    makers, _ = fakes()
    st = run(which=lambda n: None, makers=makers)
    assert "codex" in st.missing and st.details["codex"] == "Codex not found"


def test_pick_codex_only_when_available():
    assert pick(AiStatus("claude", ["claude", "codex"]), "codex") == "codex"
    assert pick(AiStatus("claude", ["claude"]), "codex") == "none"


def test_codex_found_outside_path():
    makers, calls = fakes(codex=(True, ""))
    target = aidetect.codex_candidates()[0]
    st = run(makers=makers, exists=lambda p: p == target)
    assert st.chosen == "codex" and calls == [("codex", target)]
    from pathlib import Path
    assert extra_path(st) == [Path(target).parent]


def test_codex_candidates_and_find():
    c = aidetect.codex_candidates()
    assert "/opt/homebrew/bin/codex" in c and "/usr/local/bin/codex" in c
    assert any(p.replace("\\", "/").endswith(".npm-global/bin/codex") for p in c)
    assert aidetect.find_codex(which=lambda n: "/on/path/codex") == "/on/path/codex"
    assert aidetect.find_codex(which=lambda n: None, exists=lambda p: p == "/usr/local/bin/codex") == "/usr/local/bin/codex"
    assert aidetect.find_codex(which=lambda n: None, exists=lambda p: False) is None


def test_codex_windows_candidate(monkeypatch):
    monkeypatch.setenv("APPDATA", "C:\\Users\\t\\AppData\\Roaming")
    assert any(p.endswith("codex.cmd") for p in aidetect.codex_candidates())


def test_codex_on_path_adds_no_extra_dir():
    makers, _ = fakes(codex=(True, ""))
    assert extra_path(run(which=lambda n: "/bin/" + n, makers=makers)) == []


def test_only_checks_just_that_ai():
    """Agent mode with a seeded `ai`: only that AI is checked, so no other AI service is called at start."""
    makers, calls = fakes(claude=(True, ""), codex=(True, ""))
    st = asyncio.run(detect({}, which=lambda n: "/bin/" + n, makers=makers, exists=lambda p: False, only="codex"))
    assert [c[0] for c in calls] == ["codex"] and st.chosen == "codex"
    assert st.missing == []  # AIs not checked are not called "not found"
    assert st.details["claude"] == "not checked: agent mode checks only codex"
    makers, calls = fakes(claude=(True, ""))
    st = asyncio.run(detect({}, which=lambda n: "/bin/" + n, makers=makers, exists=lambda p: False, only="none"))
    assert calls == [] and st.chosen == "none" and st.available == []
    assert st.details["claude"] == "not checked: agent mode with no AI"
