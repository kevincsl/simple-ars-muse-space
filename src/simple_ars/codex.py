"""AI grouping through OpenAI's Codex CLI (`codex exec`), as an alternative to `claude -p`.

Tested facts (2026-12-17): `-s read-only` alone is not safe, the model could still read a file in the
home folder. Turning off the features that give the model tools (shell, apps, plugins, browser, memories,
...) with `--disable` closes that. `--ephemeral` keeps no copy of the prompt (the audience answers) in
`~/.codex`. The prompt goes in through stdin (`-`), so no command-line length limit applies. `--json` prints
one event per line; the answer is the last `agent_message` item.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .apirunners import strict_schema
from .grouping import SCHEMA, TIMEOUT, GroupingError, reap

GROUP_EFFORT = "low"
SORT_EFFORT = "medium"
DISABLED_FEATURES: tuple[str, ...] = (
    "shell_tool", "unified_exec", "code_mode_host", "multi_agent", "apps", "plugins", "browser_use",
    "browser_use_external", "in_app_browser", "computer_use", "memories", "tool_suggest",
)
INSTALL_DEFAULT = "npm install -g @openai/codex"
INSTALL_MAC = "brew install codex   or   " + INSTALL_DEFAULT


def install_hint(platform: str = sys.platform) -> str:
    return INSTALL_MAC if platform == "darwin" else INSTALL_DEFAULT


def codex_args(exe: str, schema_path: str | None, model: str | None, effort: str) -> list[str]:
    """Locked-down command line; the prompt is read from stdin (the final `-`)."""
    args = [exe, "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "-s", "read-only", "--json"]
    for name in DISABLED_FEATURES:
        args += ["--disable", name]
    args += ["-c", "web_search=disabled", "-c", f"model_reasoning_effort={effort}"]  # no quotes: cmd.exe on Windows
    if model:
        args += ["-m", model]
    if schema_path:
        args += ["--output-schema", schema_path]
    return args + ["-"]


def _inner_message(text: str) -> str:
    """An API failure comes as a JSON string; show its error.message, not the braces."""
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except ValueError:
            return text
        err = data.get("error") if isinstance(data, dict) else None
        inner = err.get("message") if isinstance(err, dict) else None
        inner = inner or (data.get("message") if isinstance(data, dict) else None)
        if isinstance(inner, str) and inner.strip():
            return inner.strip()
    return text


def _add(into: list, message: Any) -> None:
    text = _inner_message(str(message or "").strip())
    if text:
        into.append(text)


def collect_events(stdout: bytes) -> dict:
    """Read `codex exec --json` lines: last agent message, usage, thread id, errors and warnings."""
    got: dict = {"result": None, "usage": None, "thread_id": None, "errors": [], "warnings": []}
    for line in stdout.decode("utf-8", errors="replace").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        kind = ev.get("type")
        if kind == "thread.started":
            got["thread_id"] = ev.get("thread_id")
        elif kind == "turn.completed":
            got["usage"] = ev.get("usage")
        elif kind == "error":
            _add(got["errors"], ev.get("message"))
        elif kind == "turn.failed":
            err = ev.get("error")
            _add(got["errors"], err.get("message") if isinstance(err, dict) else err)
        elif kind == "item.completed" and isinstance(ev.get("item"), dict):
            item = ev["item"]
            if item.get("type") == "agent_message" and isinstance(item.get("text"), str):
                got["result"] = item["text"]
            elif item.get("type") == "error":
                key = "warnings" if item.get("severity") == "warning" else "errors"
                _add(got[key], item.get("message"))
    return got


def parse_codex_output(stdout: bytes) -> Any:
    """Pull the structured result out of the normalized output (`result`, `errors`)."""
    try:
        data = json.loads(stdout.decode("utf-8", errors="replace"))
    except ValueError as e:
        raise GroupingError("codex output is not JSON") from e
    if not isinstance(data, dict):
        raise GroupingError("codex output is not an object")
    result = data.get("result")
    if not isinstance(result, str):
        errors = data.get("errors") or []
        why = f": {str(errors[0])[:200]}" if errors else ""
        raise GroupingError(f"codex returned no answer{why}")
    try:
        return json.loads(result)
    except ValueError as e:
        raise GroupingError("codex answer is not JSON") from e


def _noise(line: str) -> bool:
    low = line.lower()
    return "approval" in low or "reading additional input" in low or line.startswith("- ")


def codex_message(out: bytes, err: bytes) -> str:
    """The reason a call failed: the first error in the normalized output, else the first useful stderr line."""
    line = ""
    try:
        data = json.loads(out.decode(errors="replace"))
        errors = data.get("errors") if isinstance(data, dict) else None
        if errors:
            line = str(errors[0]).strip().splitlines()[0]
    except (ValueError, IndexError):
        pass
    if not line:
        lines = [x.strip() for x in err.decode(errors="replace").splitlines() if x.strip()]
        line = next((x for x in lines if not _noise(x)), "")
    if not line:
        return "no output"
    low = line.lower()
    if "401" in low or "unauthorized" in low or "not logged in" in low:
        return line + " — run `codex login` in a terminal"
    if "model" in low and ("not found" in low or "not supported" in low or "unknown" in low):
        return line + " — check the model name, or leave out --ai-model to use your account's default"
    return line


class CodexRunner:
    """Runs one locked-down `codex exec` call at a time from a fresh temp dir (same interface as AgyRunner)."""

    name = "codex"
    label = "codex exec"
    login_hint = "run `codex login` in a terminal (a ChatGPT account works, even a free one), then restart."

    def __init__(self, exe: str | None = None, model: str | None = None):
        self.exe = exe or shutil.which("codex")
        self.model = model
        self.sort_model = f"{model or 'default model'}, {SORT_EFFORT} effort"  # tells the sort call apart: more effort
        self.proc: asyncio.subprocess.Process | None = None
        self.last: dict = {}

    async def __call__(self, prompt: str, schema: dict | None = SCHEMA, timeout: float = TIMEOUT,
                       cwd: str | None = None, model: str | None = None) -> bytes:
        if not self.exe:
            self.last = {"command": ["codex", "exec", "…"]}
            raise GroupingError("codex CLI not found — install it: " + install_hint())
        # a `model` other than sort_model only picks the grouping effort; -m always comes from self.model
        effort = SORT_EFFORT if model == self.sort_model else GROUP_EFFORT
        with tempfile.TemporaryDirectory(prefix="simple-ars-codex-", ignore_cleanup_errors=True) as tmp:
            schema_path = None
            if schema is not None:
                schema_path = str(Path(tmp) / "schema.json")
                Path(schema_path).write_text(json.dumps(strict_schema(schema)), encoding="utf-8")  # Codex sends it in strict mode
            args = codex_args(self.exe, schema_path, self.model, effort)
            self.last = {"command": list(args)}
            # own process group on POSIX: npm's `codex` is a Node wrapper around the real program, and a kill must reach both
            group = {} if sys.platform == "win32" else {"start_new_session": True}
            self.proc = await asyncio.create_subprocess_exec(
                *args, cwd=cwd or tmp, **group,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            try:
                out, err = await asyncio.wait_for(self.proc.communicate(prompt.encode("utf-8")), timeout)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self.kill()
                self.last["killed"] = True
                await reap(self.proc)
                raise
            finally:
                proc, self.proc = self.proc, None
        normalized = json.dumps(collect_events(out), ensure_ascii=False)
        self.last.update(returncode=proc.returncode, stdout=normalized, stderr=err.decode(errors="replace"))
        if proc.returncode != 0:
            raise GroupingError(f"codex exited with {proc.returncode}: {codex_message(normalized.encode(), err)}")
        return normalized.encode("utf-8")

    def parse(self, stdout: bytes) -> Any:
        return parse_codex_output(stdout)

    def check_output(self, stdout: bytes) -> tuple[bool, str]:
        """Startup check: did the 'Reply OK' call give an answer without errors?"""
        data = json.loads(stdout.decode(errors="replace"))
        errors = data.get("errors") or []
        if isinstance(data.get("result"), str) and data["result"] and not errors:
            return True, ""
        return False, str(errors[0]) if errors else "no answer"

    def message(self, out: bytes, err: bytes) -> str:
        return codex_message(out, err)

    def usage(self, cli_json: dict | None) -> dict:
        return {"usage": (cli_json or {}).get("usage")}

    def kill(self) -> None:
        p = self.proc
        if not p or p.returncode is not None:
            return
        if sys.platform == "win32":  # the CLI starts helper processes; stop the whole tree
            try:
                if subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True).returncode == 0:
                    return
            except OSError:
                pass  # fall back to killing just the process
        else:
            try:
                os.killpg(p.pid, signal.SIGKILL)
                return
            except (ProcessLookupError, PermissionError, OSError):
                pass  # fall back to killing just the process
        try:
            p.kill()
        except ProcessLookupError:
            pass
