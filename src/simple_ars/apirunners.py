"""AI over HTTP APIs instead of a local CLI (decisions.md Q40): `--ai openai` and `--ai anthropic`.

Both runners have the same interface as ClaudeRunner and AgyRunner (grouping.py, antigravity.py), so the
grouper, sorter, name check and report use them unchanged: one call returns bytes (the API's JSON
response), `parse` pulls the structured result out of it, and the server checks that result as before.

Settings come from the environment only, never from the question file or the command line, so the key
never ends up in a shared file, a shell history or ai_calls.jsonl. They can also be kept in a `.env` file
in the folder simple-ars runs from (copy `.env.example`; `.env` is git-ignored), see `load_env_file`:

    SIMPLE_ARS_AI_BASE_URL    where the API is (OpenAI default https://api.openai.com/v1;
                              Anthropic default: the SDK's own, https://api.anthropic.com)
    SIMPLE_ARS_AI_API_KEY     the key, if the server needs one (a local vLLM or Ollama doesn't)
    SIMPLE_ARS_AI_MODEL       the model for grouping and name checks (required for openai)
    SIMPLE_ARS_AI_SORT_MODEL  the model to sort answers and write the report summary (default: the model)
    SIMPLE_ARS_AI_TIMEOUT     seconds one call may take, at least (default 60; a local model may need more)
    SIMPLE_ARS_AI_REASONING_EFFORT  openai only: sent as `reasoning_effort` (low/medium/high) to servers
                              that support it, e.g. gpt-oss on vLLM; low makes grouping much faster

`--ai openai` speaks the OpenAI chat completions format, which OpenAI, Gemini's OpenAI-compatible
endpoint, OpenRouter, Ollama, vLLM and others accept. `--ai anthropic` uses the official Anthropic SDK.
Neither has tools: the model can only answer with text.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
from pathlib import Path
from typing import Any, Mapping, MutableMapping

import httpx

from .grouping import SCHEMA, TIMEOUT, GroupingError

ENV_BASE_URL = "SIMPLE_ARS_AI_BASE_URL"
ENV_API_KEY = "SIMPLE_ARS_AI_API_KEY"
ENV_MODEL = "SIMPLE_ARS_AI_MODEL"
ENV_SORT_MODEL = "SIMPLE_ARS_AI_SORT_MODEL"
ENV_TIMEOUT = "SIMPLE_ARS_AI_TIMEOUT"
ENV_REASONING = "SIMPLE_ARS_AI_REASONING_EFFORT"
DEFAULT_TIMEOUT = 60.0  # grouping through `claude -p` gets 30 s; an API, and above all a local model, can be slower

OPENAI_BASE_URL = "https://api.openai.com/v1"
ANTHROPIC_MODEL = "claude-haiku-5-5"       # many quick grouping calls
ANTHROPIC_SORT_MODEL = "claude-sonnet-5-5"  # one call that needs judgment, as with `claude -p`

# Schema keywords that structured-output modes reject or ignore. simple-ars checks lengths and counts
# itself after every call (grouping.sanitize and friends), so dropping them loses nothing.
UNSUPPORTED = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
               "minLength", "maxLength", "minItems", "maxItems", "pattern"}


def strict_schema(schema: dict) -> dict:
    """A copy of one of our schemas in the form strict structured outputs accept: unsupported
    constraints removed, every object closed (`additionalProperties: false`) with all its keys required."""
    def fix(node: Any) -> Any:
        if isinstance(node, dict):
            out = {k: fix(v) for k, v in node.items() if k not in UNSUPPORTED}
            if out.get("type") == "object":
                out["additionalProperties"] = False
                out["required"] = list(out.get("properties", {}))
            return out
        if isinstance(node, list):
            return [fix(v) for v in node]
        return node
    return fix(copy.deepcopy(schema))


def json_from_text(text: str) -> Any:
    """The JSON object in a model's reply, allowing for a ```json fence around it."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    try:
        return json.loads(t)
    except ValueError:
        start, end = t.find("{"), t.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(t[start:end + 1])
            except ValueError:
                pass
    raise GroupingError("the model's reply is not JSON")


ENV_FILE_PREFIX = "SIMPLE_ARS_"


def load_env_file(path: str | Path = ".env", environ: MutableMapping[str, str] | None = None) -> list[str]:
    """Put the SIMPLE_ARS_* lines of a .env file into the environment, and return their names.

    `KEY=value` per line; blank lines, `#` comments and an `export ` prefix are fine, and a value may be
    in single or double quotes. Only SIMPLE_ARS_* keys are read, and a variable that is already set
    wins over the file, so `SIMPLE_ARS_AI_MODEL=x uv run simple-ars …` still works. Empty values are
    skipped (the sample leaves most of them empty). No file: nothing."""
    environ = os.environ if environ is None else environ
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (FileNotFoundError, IsADirectoryError):
        return []
    loaded = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()  # a comment after an unquoted value
        if not key.startswith(ENV_FILE_PREFIX) or key in environ or not value:
            continue
        environ[key] = value
        loaded.append(key)
    return loaded


LOOPBACK = {"localhost", "127.0.0.1", "::1", "[::1]"}


def is_loopback(url: str | None) -> bool:
    """True for a server on this computer, which never needs a proxy."""
    if not url:
        return False
    try:
        return (httpx.URL(url).host or "").lower() in LOOPBACK
    except Exception:
        return False


def unexpected(e: Exception) -> GroupingError:
    """A GroupingError for an error the HTTP library raised outside its usual ones. The common one: it
    can't read the proxy settings, e.g. a NO_PROXY entry like [::1] (seen on a Muse VM)."""
    text = f"{type(e).__name__}: {e}"
    if type(e).__name__ == "InvalidURL":
        text += (" (often an entry in NO_PROXY, HTTP_PROXY or HTTPS_PROXY that the HTTP library can't read; "
                 "fix or remove it, or for a server on this computer use http://127.0.0.1:…)")
    return GroupingError(text)


class ApiSettings:
    """The four SIMPLE_ARS_AI_* settings. `model` from --ai-model wins over SIMPLE_ARS_AI_MODEL."""

    def __init__(self, env: Mapping[str, str] | None = None, model: str | None = None):
        env = os.environ if env is None else env
        self.base_url = (env.get(ENV_BASE_URL) or "").strip().rstrip("/") or None
        self.api_key = (env.get(ENV_API_KEY) or "").strip() or None
        self.model = model or (env.get(ENV_MODEL) or "").strip() or None
        self.sort_model = (env.get(ENV_SORT_MODEL) or "").strip() or None
        self.reasoning_effort = (env.get(ENV_REASONING) or "").strip() or None
        raw = (env.get(ENV_TIMEOUT) or "").strip()
        try:
            self.timeout = max(5.0, float(raw)) if raw else DEFAULT_TIMEOUT
        except ValueError:
            raise ValueError(f"{ENV_TIMEOUT} must be a number of seconds, not {raw!r}") from None


class _HttpRunnerBase:
    """What the two API runners share: logging details for ai_calls.jsonl and the runner interface."""

    name = "api"
    label = "AI API"

    def __init__(self, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.last: dict = {}
        self.timeout = timeout  # every call gets at least this long (sorting and the report ask for more)

    def kill(self) -> None:
        """Nothing to kill: cancelling the call's task closes its connection."""

    def usage(self, response: dict | None) -> dict:
        return {"usage": (response or {}).get("usage")}

    def check_output(self, stdout: bytes) -> tuple[bool, str]:
        """Startup check: did the 'Reply OK' call come back with any text?"""
        try:
            self.text(json.loads(stdout.decode(errors="replace")))
        except (ValueError, GroupingError) as e:
            return False, str(e)
        return True, ""

    def parse(self, stdout: bytes) -> Any:
        try:
            data = json.loads(stdout.decode("utf-8", errors="replace"))
        except ValueError as e:
            raise GroupingError(f"{self.label} response is not JSON") from e
        return json_from_text(self.text(data))

    def text(self, data: Any) -> str:
        raise NotImplementedError

    def message(self, out: bytes, err: bytes) -> str:
        return (err or out).decode(errors="replace").strip().splitlines()[0] if (err or out) else "no output"


class OpenAIRunner(_HttpRunnerBase):
    """POSTs to {base}/chat/completions. Structured output is asked for as a JSON schema; servers
    that don't support that get `json_object`, then plain text, and the first that works is kept."""

    name = "openai"
    login_hint = (f"check {ENV_BASE_URL} (e.g. http://localhost:11434/v1), {ENV_MODEL} and, if the server "
                  f"needs one, {ENV_API_KEY}; then restart.")
    FORMATS = ("json_schema", "json_object", "none")

    def __init__(self, settings: ApiSettings | None = None, transport: httpx.AsyncBaseTransport | None = None):
        s = settings or ApiSettings()
        super().__init__(s.timeout)
        self.reasoning_effort = s.reasoning_effort
        self.base_url = s.base_url or OPENAI_BASE_URL
        self.api_key = s.api_key
        self.model = s.model
        self.sort_model = s.sort_model or s.model
        self.label = f"OpenAI-compatible API ({self.model} at {self.base_url})"
        self.transport = transport
        self.format = 0  # index into FORMATS: the best one this server accepted so far

    def body(self, prompt: str, schema: dict | None, model: str, fmt: str) -> dict:
        body: dict = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        if schema is not None:
            body["messages"][0]["content"] = (
                prompt + "\n\nReply with only one JSON object that matches this JSON Schema, and nothing else:\n"
                + json.dumps(strict_schema(schema), ensure_ascii=False))
            if fmt == "json_schema":
                body["response_format"] = {"type": "json_schema", "json_schema": {
                    "name": "result", "schema": strict_schema(schema), "strict": True}}
            elif fmt == "json_object":
                body["response_format"] = {"type": "json_object"}
        return body

    async def __call__(self, prompt: str, schema: dict | None = SCHEMA, timeout: float = TIMEOUT,
                       model: str | None = None, **_: Any) -> bytes:
        model = model or self.model
        timeout = max(timeout, self.timeout)
        url = f"{self.base_url}/chat/completions"
        self.last = {"command": ["POST", url, f"model={model}"]}
        if not model:
            raise GroupingError(f"no model: set {ENV_MODEL}, or start with --ai-model")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            # No proxy for a server on this computer; a proxy setting httpx can't read would stop it too.
            client_cm = httpx.AsyncClient(timeout=timeout, transport=self.transport,
                                          trust_env=not is_loopback(self.base_url))
        except Exception as e:
            raise unexpected(e) from e
        async with client_cm as client:
            while True:
                fmt = self.FORMATS[self.format] if schema is not None else "none"
                try:
                    r = await client.post(url, json=self.body(prompt, schema, model, fmt), headers=headers)
                except httpx.TimeoutException as e:
                    raise asyncio.TimeoutError() from e
                except httpx.HTTPError as e:
                    self.last.update(stderr=str(e))
                    raise GroupingError(f"can't reach {self.base_url}: {e}") from e
                except Exception as e:  # e.g. httpx.InvalidURL, which is not an HTTPError
                    self.last.update(stderr=str(e))
                    raise unexpected(e) from e
                self.last.update(returncode=r.status_code, stdout=r.text, format=fmt)
                if r.status_code == 400 and schema is not None and self.format < len(self.FORMATS) - 1 \
                        and "format" in r.text.lower():
                    self.format += 1  # this server doesn't take that response_format; try the next one
                    continue
                if r.status_code >= 400:
                    raise GroupingError(self.http_message(r.status_code, r.text))
                return r.content

    def http_message(self, status: int, text: str) -> str:
        detail = text.strip()[:200]
        try:
            err = json.loads(text).get("error")
            detail = (err.get("message") if isinstance(err, dict) else str(err or "")) or detail
        except (ValueError, AttributeError):
            pass
        if status in (401, 403):
            return f"HTTP {status}: the server refused the API key ({ENV_API_KEY}): {detail}"
        if status == 404:
            return f"HTTP 404: no such model or address (check {ENV_MODEL} and {ENV_BASE_URL}): {detail}"
        return f"HTTP {status}: {detail}"

    def text(self, data: Any) -> str:
        try:
            choice = data["choices"][0]
            content = choice["message"].get("content")
        except (KeyError, IndexError, TypeError, AttributeError) as e:
            raise GroupingError("the response has no choices") from e
        if not isinstance(content, str) or not content.strip():
            raise GroupingError(f"the model returned no text (finish_reason {choice.get('finish_reason')})")
        return content


class AnthropicRunner(_HttpRunnerBase):
    """The Messages API through the official Anthropic SDK, with structured output (output_config.format).
    Without SIMPLE_ARS_AI_API_KEY the SDK finds credentials itself (ANTHROPIC_API_KEY, `ant auth login`)."""

    name = "anthropic"
    login_hint = (f"set {ENV_API_KEY} (or ANTHROPIC_API_KEY, or run `ant auth login`); "
                  f"for another server, {ENV_BASE_URL}. Then restart.")

    def __init__(self, settings: ApiSettings | None = None, client: Any = None):
        s = settings or ApiSettings()
        super().__init__(s.timeout)
        self.base_url = s.base_url
        self.custom_model = s.model is not None
        self.model = s.model or ANTHROPIC_MODEL
        self.sort_model = s.sort_model or s.model or ANTHROPIC_SORT_MODEL
        where = f" at {self.base_url}" if self.base_url else ""
        self.label = f"Anthropic API ({self.model}{where})"
        self._settings = s
        self._client = client
        self._fixed_client = client is not None  # tests pass a fake client
        self._client_loop: asyncio.AbstractEventLoop | None = None

    def client(self) -> Any:
        """The SDK client for the running event loop. Its connections belong to the loop that made it,
        so a call from a new loop (the report after Ctrl-C runs in one) gets a new client."""
        try:
            loop: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
        except RuntimeError:  # not inside a loop (a test looking at the settings)
            loop = None
        if self._client is None or (not self._fixed_client and self._client_loop is not loop):
            import anthropic
            self._client_loop = loop
            kw: dict = {"max_retries": 0}  # the grouper decides when to try again
            if self._settings.api_key:
                kw["api_key"] = self._settings.api_key
            if self.base_url:
                kw["base_url"] = self.base_url
            self._client = anthropic.AsyncAnthropic(**kw)
        return self._client

    def request(self, prompt: str, schema: dict | None, model: str) -> dict:
        kw: dict = {"model": model, "max_tokens": 16000, "messages": [{"role": "user", "content": prompt}]}
        config: dict = {}
        if schema is not None:
            config["format"] = {"type": "json_schema", "schema": strict_schema(schema)}
        if model in (ANTHROPIC_MODEL, ANTHROPIC_SORT_MODEL):
            # The default models: grouping is quick work, sorting needs a bit more thought. A model the
            # presenter picked gets no effort setting, since older models reject it.
            config["effort"] = "low" if model == ANTHROPIC_MODEL else "medium"
        if config:
            kw["output_config"] = config
        return kw

    async def __call__(self, prompt: str, schema: dict | None = SCHEMA, timeout: float = TIMEOUT,
                       model: str | None = None, **_: Any) -> bytes:
        import anthropic

        model = model or self.model
        timeout = max(timeout, self.timeout)
        self.last = {"command": ["POST", f"{self.base_url or 'https://api.anthropic.com'}/v1/messages",
                                 f"model={model}"]}
        try:
            client = self.client()
            msg = await client.with_options(timeout=timeout).messages.create(**self.request(prompt, schema, model))
        except anthropic.APITimeoutError as e:
            raise asyncio.TimeoutError() from e
        except anthropic.AuthenticationError as e:
            self.last.update(returncode=e.status_code, stderr=str(e))
            raise GroupingError(f"the API key was refused: {e.message}") from e
        except anthropic.APIStatusError as e:
            self.last.update(returncode=e.status_code, stderr=str(e))
            raise GroupingError(f"HTTP {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            self.last.update(stderr=str(e))
            raise GroupingError(f"can't reach the Anthropic API: {e}") from e
        except anthropic.AnthropicError as e:  # e.g. no credentials at all
            self.last.update(stderr=str(e))
            raise GroupingError(str(e).splitlines()[0]) from e
        except (asyncio.CancelledError, GroupingError):
            raise
        except Exception as e:  # e.g. the HTTP library can't read the proxy settings
            self.last.update(stderr=str(e))
            raise unexpected(e) from e
        out = msg.to_json().encode()
        self.last.update(returncode=200, stdout=out.decode())
        if msg.stop_reason == "refusal":
            raise GroupingError("the model declined this request (stop_reason refusal)")
        return out

    def text(self, data: Any) -> str:
        try:
            parts = [b["text"] for b in data["content"] if b.get("type") == "text"]
        except (KeyError, TypeError) as e:
            raise GroupingError("the response has no content") from e
        if not parts or not "".join(parts).strip():
            raise GroupingError(f"the model returned no text (stop_reason {data.get('stop_reason')})")
        return "".join(parts)


def make_api_runner(ai: str, model: str | None = None, env: Mapping[str, str] | None = None):
    settings = ApiSettings(env, model)
    return OpenAIRunner(settings) if ai == "openai" else AnthropicRunner(settings)
