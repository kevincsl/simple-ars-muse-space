import asyncio

import pytest

from simple_ars_console.aidetect import AiStatus, detect, engine_args, pick

KEY = "SIMPLE_ARS_AI_API_KEY"


def fakes(**results):
    calls = []
    makers = {}
    for name in ("claude", "antigravity", "openai", "anthropic"):
        ok, why = results.get(name, (False, "no"))

        async def m(env, exe, name=name, ok=ok, why=why):
            calls.append((name, exe))
            return ok, why
        makers[name] = m
    return makers, calls


def run(env=None, which=lambda n: None, makers=None, exists=lambda p: False):
    return asyncio.run(detect(env or {}, which=which, makers=makers, exists=exists))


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


def test_pick_ignores_unavailable_choice():
    st = AiStatus("claude", ["claude"])
    assert pick(st, "openai") == "claude" and pick(st, None) == "claude"


def test_claude_found_outside_path():
    makers, calls = fakes(claude=(True, ""))
    from simple_ars_console import aidetect
    target = aidetect.claude_candidates()[-1]
    st = run(makers=makers, exists=lambda p: p == target)
    assert st.chosen == "claude" and calls == [("claude", target)]


@pytest.mark.slow
def test_real_detection_if_claude_present():
    import shutil
    if not shutil.which("claude"):
        pytest.skip("claude not on PATH")
    st = asyncio.run(detect({}))
    assert st.chosen in ("claude", "antigravity", "anthropic", "none")
