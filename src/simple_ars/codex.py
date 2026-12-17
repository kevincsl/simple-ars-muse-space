"""AI grouping through OpenAI's Codex CLI (`codex exec`), as an alternative to `claude -p`.

Tested facts (2026-12-17): `-s read-only` alone is not safe, the model could still read a file in the
home folder. Turning off the features that give the model tools (shell, apps, plugins, browser, memories,
...) with `--disable` closes that. `--ephemeral` keeps no copy of the prompt (the audience answers) in
`~/.codex`. The prompt goes in through stdin (`-`), so no command-line length limit applies. `--json` prints
one event per line; the answer is the last `agent_message` item.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from .grouping import GroupingError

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
    args += ["-c", 'web_search="disabled"', "-c", f'model_reasoning_effort="{effort}"']
    if model:
        args += ["-m", model]
    if schema_path:
        args += ["--output-schema", schema_path]
    return args + ["-"]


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
            got["errors"].append(str(ev.get("message") or ""))
        elif kind == "turn.failed":
            err = ev.get("error")
            got["errors"].append(str(err.get("message") if isinstance(err, dict) else err or ""))
        elif kind == "item.completed" and isinstance(ev.get("item"), dict):
            item = ev["item"]
            if item.get("type") == "agent_message" and isinstance(item.get("text"), str):
                got["result"] = item["text"]
            elif item.get("type") == "error":
                key = "warnings" if item.get("severity") == "warning" else "errors"
                got[key].append(str(item.get("message") or ""))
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
        return line + " — pass another one with --ai-model"
    return line
