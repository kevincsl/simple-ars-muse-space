"""--ai openai / --ai anthropic: settings from the environment, requests, parsing and errors (apirunners.py)."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from simple_ars import apirunners as ar
from simple_ars.grouping import SCHEMA, GroupingError, check_available
from simple_ars.sorting import SORT_SCHEMA

RESULT = {"terms": [{"labels": ["coding"], "theme": "Work", "answer_ids": ["a1"]}], "themes": ["Work"], "hidden": []}


def completion(content, finish="stop"):
    return {"choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


def openai_runner(handler, **env):
    env = {"SIMPLE_ARS_AI_BASE_URL": "http://llm.local:8000/v1/", "SIMPLE_ARS_AI_MODEL": "gpt-oss-120b", **env}
    return ar.OpenAIRunner(ar.ApiSettings(env), transport=httpx.MockTransport(handler))


def run(coro):
    return asyncio.run(coro)


# ---- settings and schema -----------------------------------------------------

def test_settings_come_from_the_environment_and_the_model_flag_wins():
    s = ar.ApiSettings({"SIMPLE_ARS_AI_BASE_URL": " http://x/v1/ ", "SIMPLE_ARS_AI_API_KEY": "k",
                        "SIMPLE_ARS_AI_MODEL": "m1", "SIMPLE_ARS_AI_SORT_MODEL": "m2"}, model="flag")
    assert (s.base_url, s.api_key, s.model, s.sort_model) == ("http://x/v1", "k", "flag", "m2")
    empty = ar.ApiSettings({})
    assert (empty.base_url, empty.api_key, empty.model, empty.sort_model) == (None, None, None, None)


def test_strict_schema_closes_objects_and_drops_unsupported_constraints():
    s = ar.strict_schema(SCHEMA)
    text = json.dumps(s)
    for key in ("maxLength", "minItems", "maxItems"):
        assert key not in text
    assert s["additionalProperties"] is False
    term = s["properties"]["terms"]["items"]
    assert term["additionalProperties"] is False and term["required"] == ["labels", "theme", "answer_ids"]
    assert "minimum" not in json.dumps(ar.strict_schema(SORT_SCHEMA))
    assert "maxLength" in json.dumps(SCHEMA)  # the original is untouched


def test_json_from_text_accepts_fences_and_surrounding_words():
    assert ar.json_from_text('```json\n{"a": 1}\n```') == {"a": 1}
    assert ar.json_from_text('Here you go: {"a": 1} done') == {"a": 1}
    with pytest.raises(GroupingError):
        ar.json_from_text("no json here")


# ---- OpenAI-compatible ---------------------------------------------------------

def test_openai_posts_chat_completions_with_schema_and_no_key_header_when_none():
    seen = []

    def handler(req: httpx.Request):
        seen.append(req)
        return httpx.Response(200, json=completion(json.dumps(RESULT)))

    r = openai_runner(handler)
    out = run(r("PROMPT", schema=SCHEMA))
    req = seen[0]
    assert str(req.url) == "http://llm.local:8000/v1/chat/completions"
    assert "authorization" not in req.headers
    body = json.loads(req.content)
    assert body["model"] == "gpt-oss-120b"
    assert body["messages"][0]["content"].startswith("PROMPT")
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    assert r.parse(out) == RESULT
    assert r.last["command"] == ["POST", "http://llm.local:8000/v1/chat/completions", "model=gpt-oss-120b"]
    assert r.usage(json.loads(out)) == {"usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


def test_openai_sends_the_key_as_bearer_and_never_logs_it():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json=completion("OK"))

    r = openai_runner(handler, SIMPLE_ARS_AI_API_KEY="sk-secret")
    run(r("Reply with the word OK.", schema=None))
    assert seen[0].headers["authorization"] == "Bearer sk-secret"
    assert "response_format" not in json.loads(seen[0].content)
    assert "sk-secret" not in json.dumps(r.last)


def test_openai_sort_call_uses_the_sort_model():
    seen = []

    def handler(req):
        seen.append(json.loads(req.content)["model"])
        return httpx.Response(200, json=completion("{}"))

    r = openai_runner(handler, SIMPLE_ARS_AI_SORT_MODEL="big-model")
    run(r("p", schema=SORT_SCHEMA, model=r.sort_model))
    assert seen == ["big-model"] and r.model == "gpt-oss-120b"


def test_openai_falls_back_when_the_server_rejects_json_schema_and_remembers():
    formats = []

    def handler(req):
        rf = json.loads(req.content).get("response_format", {}).get("type")
        formats.append(rf)
        if rf == "json_schema":
            return httpx.Response(400, json={"error": {"message": "response_format json_schema not supported"}})
        return httpx.Response(200, json=completion(json.dumps(RESULT)))

    r = openai_runner(handler)
    run(r("p", schema=SCHEMA))
    run(r("p", schema=SCHEMA))
    assert formats == ["json_schema", "json_object", "json_object"]


@pytest.mark.parametrize("status,needle", [(401, "API key"), (404, "SIMPLE_ARS_AI_MODEL"), (500, "HTTP 500")])
def test_openai_http_errors_say_what_to_fix(status, needle):
    r = openai_runner(lambda req: httpx.Response(status, json={"error": {"message": "nope"}}))
    with pytest.raises(GroupingError, match=needle):
        run(r("p", schema=None))


def test_openai_unreachable_and_timeout():
    def refuse(req):
        raise httpx.ConnectError("connection refused")

    with pytest.raises(GroupingError, match="can't reach http://llm.local:8000/v1"):
        run(openai_runner(refuse)("p", schema=None))

    def slow(req):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(asyncio.TimeoutError):
        run(openai_runner(slow)("p", schema=None))


def test_openai_without_a_model_fails_clearly():
    r = ar.OpenAIRunner(ar.ApiSettings({}), transport=httpx.MockTransport(lambda req: httpx.Response(200)))
    assert r.base_url == ar.OPENAI_BASE_URL
    with pytest.raises(GroupingError, match="SIMPLE_ARS_AI_MODEL"):
        run(r("p", schema=None))


def test_openai_empty_reply_is_an_error_not_a_crash():
    r = openai_runner(lambda req: httpx.Response(200, json=completion(None, finish="length")))
    out = run(r("p", schema=SCHEMA))
    with pytest.raises(GroupingError, match="finish_reason length"):
        r.parse(out)
    assert r.check_output(out)[0] is False


def test_openai_startup_check_passes_on_any_text():
    r = openai_runner(lambda req: httpx.Response(200, json=completion("OK")))
    assert run(check_available(r)) == (True, "")


# ---- Anthropic -----------------------------------------------------------------

class FakeMessages:
    def __init__(self, reply=None, raises=None):
        self.calls, self.reply, self.raises = [], reply, raises

    async def create(self, **kw):
        self.calls.append(kw)
        if self.raises:
            raise self.raises
        return self.reply


class FakeClient:
    def __init__(self, messages):
        self.messages = messages
        self.timeouts = []

    def with_options(self, timeout):
        self.timeouts.append(timeout)
        return self


def message(text, stop="end_turn"):
    data = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
            "content": [{"type": "text", "text": text}], "stop_reason": stop,
            "usage": {"input_tokens": 12, "output_tokens": 7}}
    return SimpleNamespace(stop_reason=stop, to_json=lambda: json.dumps(data))


def test_anthropic_defaults_use_haiku_with_structured_output_and_sonnet_to_sort():
    msgs = FakeMessages(message(json.dumps(RESULT)))
    client = FakeClient(msgs)
    r = ar.AnthropicRunner(ar.ApiSettings({}), client=client)
    assert (r.model, r.sort_model) == ("claude-haiku-5-5", "claude-sonnet-5-5")
    out = run(r("PROMPT", schema=SCHEMA, timeout=30))
    kw = msgs.calls[0]
    assert kw["model"] == "claude-haiku-5-5" and kw["messages"] == [{"role": "user", "content": "PROMPT"}]
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert kw["output_config"]["effort"] == "low"
    assert client.timeouts == [ar.DEFAULT_TIMEOUT]  # grouping asks for 30; API calls get at least 60
    assert r.parse(out) == RESULT
    assert r.usage(json.loads(out)) == {"usage": {"input_tokens": 12, "output_tokens": 7}}
    run(r("p", schema=SORT_SCHEMA, model=r.sort_model))
    assert msgs.calls[1]["model"] == "claude-sonnet-5-5" and msgs.calls[1]["output_config"]["effort"] == "medium"


def test_anthropic_chosen_model_gets_no_effort_and_is_used_for_sorting_too():
    msgs = FakeMessages(message("OK"))
    r = ar.AnthropicRunner(ar.ApiSettings({"SIMPLE_ARS_AI_MODEL": "claude-haiku-4-5"}), client=FakeClient(msgs))
    assert r.sort_model == "claude-haiku-4-5"
    run(r("Reply with the word OK.", schema=None))
    assert "output_config" not in msgs.calls[0]


def test_anthropic_refusal_and_auth_errors():
    r = ar.AnthropicRunner(ar.ApiSettings({}), client=FakeClient(FakeMessages(message("", stop="refusal"))))
    with pytest.raises(GroupingError, match="declined"):
        run(r("p"))
    import anthropic

    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.AuthenticationError("invalid x-api-key", response=httpx.Response(401, request=req), body=None)
    r2 = ar.AnthropicRunner(ar.ApiSettings({}), client=FakeClient(FakeMessages(raises=err)))
    with pytest.raises(GroupingError, match="API key was refused"):
        run(r2("p"))
    assert r2.last["returncode"] == 401


def test_anthropic_client_gets_key_and_base_url_from_settings():
    r = ar.AnthropicRunner(ar.ApiSettings({"SIMPLE_ARS_AI_API_KEY": "sk-ant-test",
                                           "SIMPLE_ARS_AI_BASE_URL": "http://proxy.local"}))
    c = r.client()
    assert c.api_key == "sk-ant-test" and str(c.base_url).startswith("http://proxy.local")
    assert c.max_retries == 0


def test_make_api_runner_picks_the_runner():
    assert isinstance(ar.make_api_runner("openai", "m", env={}), ar.OpenAIRunner)
    assert isinstance(ar.make_api_runner("anthropic", env={}), ar.AnthropicRunner)


def test_timeout_and_reasoning_effort_settings():
    s = ar.ApiSettings({})
    assert s.timeout == ar.DEFAULT_TIMEOUT and s.reasoning_effort is None
    assert ar.ApiSettings({"SIMPLE_ARS_AI_TIMEOUT": "120"}).timeout == 120
    assert ar.ApiSettings({"SIMPLE_ARS_AI_TIMEOUT": "1"}).timeout == 5  # at least 5 s
    with pytest.raises(ValueError, match="SIMPLE_ARS_AI_TIMEOUT"):
        ar.ApiSettings({"SIMPLE_ARS_AI_TIMEOUT": "soon"})
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json=completion("OK"))

    r = openai_runner(handler, SIMPLE_ARS_AI_REASONING_EFFORT="low")
    run(r("p", schema=None))
    assert bodies[0]["reasoning_effort"] == "low"
    run(openai_runner(handler)("p", schema=None))
    assert "reasoning_effort" not in bodies[1]


def test_calls_get_at_least_the_configured_timeout():
    msgs = FakeMessages(message("OK"))
    client = FakeClient(msgs)
    r = ar.AnthropicRunner(ar.ApiSettings({"SIMPLE_ARS_AI_TIMEOUT": "90"}), client=client)
    run(r("p", schema=None, timeout=30))   # grouping asks for 30: gets 90
    run(r("p", schema=None, timeout=240))  # the report asks for 240: keeps it
    assert client.timeouts == [90, 240]


# ---- .env --------------------------------------------------------------------

def test_load_env_file_reads_only_simple_ars_lines_and_never_overrides(tmp_path):
    f = tmp_path / ".env"
    f.write_text(
        "# comment\n\n"
        "SIMPLE_ARS_AI_BASE_URL=http://llm.local:8000/v1\n"
        "export SIMPLE_ARS_AI_MODEL=\"gpt-oss-120b\"\n"
        "SIMPLE_ARS_AI_API_KEY='sk-x # not a comment'\n"
        "SIMPLE_ARS_AI_TIMEOUT=120  # seconds\n"
        "SIMPLE_ARS_AI_SORT_MODEL=\n"
        "SIMPLE_ARS_AI_REASONING_EFFORT=high\n"
        "PATH=/evil\n"
        "not a setting\n", encoding="utf-8")
    env = {"SIMPLE_ARS_AI_REASONING_EFFORT": "low", "PATH": "/usr/bin"}
    loaded = ar.load_env_file(f, env)
    assert loaded == ["SIMPLE_ARS_AI_BASE_URL", "SIMPLE_ARS_AI_MODEL", "SIMPLE_ARS_AI_API_KEY", "SIMPLE_ARS_AI_TIMEOUT"]
    assert env["SIMPLE_ARS_AI_MODEL"] == "gpt-oss-120b"
    assert env["SIMPLE_ARS_AI_API_KEY"] == "sk-x # not a comment"
    assert env["SIMPLE_ARS_AI_TIMEOUT"] == "120"
    assert env["SIMPLE_ARS_AI_REASONING_EFFORT"] == "low"  # already set: the environment wins
    assert env["PATH"] == "/usr/bin" and "SIMPLE_ARS_AI_SORT_MODEL" not in env
    s = ar.ApiSettings(env)
    assert (s.base_url, s.model, s.timeout) == ("http://llm.local:8000/v1", "gpt-oss-120b", 120)
    assert ar.load_env_file(tmp_path / "missing.env", env) == []


def test_the_checked_in_sample_loads_nothing_until_filled_in():
    from pathlib import Path
    sample = Path(__file__).resolve().parents[1] / ".env.example"
    env: dict = {}
    assert ar.load_env_file(sample, env) == [] and env == {}
    keys = {line.split("=", 1)[0] for line in sample.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")}
    assert keys == {ar.ENV_BASE_URL, ar.ENV_API_KEY, ar.ENV_MODEL, ar.ENV_SORT_MODEL, ar.ENV_TIMEOUT, ar.ENV_REASONING}


def test_anthropic_makes_a_new_client_for_each_event_loop(monkeypatch):
    """The report after Ctrl-C runs in a new event loop; a client from the old one can't connect."""
    import anthropic
    made = []

    class Fake:
        def __init__(self, **kw):
            made.append(self)
            self.messages = FakeMessages(message("OK"))

        def with_options(self, timeout):
            return self

    monkeypatch.setattr(anthropic, "AsyncAnthropic", Fake)
    r = ar.AnthropicRunner(ar.ApiSettings({}))

    async def twice():
        await r("p", schema=None)
        await r("p", schema=None)

    run(twice())               # the talk: one loop, one client
    run(r("p", schema=None))   # the report: a new loop, a new client
    assert len(made) == 2


# ---- proxy settings the HTTP library can't read (seen on a Muse VM) ------------

BAD_NO_PROXY = "localhost,127.0.0.1,[::1]"


def test_local_server_ignores_unreadable_proxy_settings(monkeypatch):
    monkeypatch.setenv("NO_PROXY", BAD_NO_PROXY)
    r = ar.OpenAIRunner(ar.ApiSettings({"SIMPLE_ARS_AI_BASE_URL": "http://127.0.0.1:8200/v1", "SIMPLE_ARS_AI_MODEL": "m"}),
                        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=completion("OK"))))
    assert run(check_available(r)) == (True, "")


def test_remote_server_with_unreadable_proxy_settings_fails_with_a_hint(monkeypatch):
    monkeypatch.setenv("NO_PROXY", BAD_NO_PROXY)
    r = ar.OpenAIRunner(ar.ApiSettings({"SIMPLE_ARS_AI_BASE_URL": "https://api.example.com/v1", "SIMPLE_ARS_AI_MODEL": "m"}))
    ok, why = run(check_available(r))
    assert ok is False and "NO_PROXY" in why


def test_anthropic_with_unreadable_proxy_settings_fails_with_a_hint(monkeypatch):
    monkeypatch.setenv("NO_PROXY", BAD_NO_PROXY)
    r = ar.AnthropicRunner(ar.ApiSettings({"SIMPLE_ARS_AI_API_KEY": "sk-ant-test"}))
    ok, why = run(check_available(r))
    assert ok is False and "NO_PROXY" in why


def test_startup_check_never_dies_silently():
    async def broken(prompt, **kw):
        raise KeyError("something odd")

    ok, why = run(check_available(broken))
    assert ok is False and "KeyError" in why


@pytest.mark.parametrize("url,local", [("http://127.0.0.1:8200/v1", True), ("http://localhost:11434/v1", True),
                                       ("http://[::1]:8000/v1", True), ("https://api.openai.com/v1", False),
                                       (None, False)])
def test_is_loopback(url, local):
    assert ar.is_loopback(url) is local
