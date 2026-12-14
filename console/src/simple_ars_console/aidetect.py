"""Finds the AI to use by itself: Claude Code, then Antigravity, then API settings, else none.

The checks are the core's own (the same ones `simple-ars` runs at start); this module only decides the
order and keeps a short reason for each AI that did not pass.
"""

import asyncio
import os
import shutil
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from simple_ars.antigravity import AgyRunner, tools_locked
from simple_ars.apirunners import ENV_API_KEY, ENV_BASE_URL, ENV_MODEL, make_api_runner
from simple_ars.grouping import ClaudeRunner, check_available

ORDER = ("claude", "antigravity", "openai", "anthropic")
CHECK_TIMEOUT_S = 120


@dataclass
class AiStatus:
    chosen: str = "none"
    available: list[str] = field(default_factory=list)
    details: dict[str, str] = field(default_factory=dict)
    exe_dirs: list[Path] = field(default_factory=list)


Maker = Callable[[Mapping[str, str], str | None], Awaitable[tuple[bool, str]]]


def _one_line(text: str) -> str:
    lines = (text or "").strip().splitlines()
    return (lines[0] if lines else "no answer")[:200]


async def _check_claude(env: Mapping[str, str], exe: str | None) -> tuple[bool, str]:
    return await check_available(ClaudeRunner(exe=exe))


async def _check_antigravity(env: Mapping[str, str], exe: str | None) -> tuple[bool, str]:
    runner = AgyRunner(exe=exe)
    ok, why = await check_available(runner)
    if ok:
        ok, why = await tools_locked(runner)
        if not ok:
            why = f"safety test failed: {why}"
    return ok, why


def _api_checker(name: str) -> Maker:
    async def check(env: Mapping[str, str], exe: str | None) -> tuple[bool, str]:
        try:
            runner = make_api_runner(name, env=env)
        except ValueError as e:
            return False, str(e)
        return await check_available(runner)
    return check


DEFAULT_MAKERS: dict[str, Maker] = {
    "claude": _check_claude,
    "antigravity": _check_antigravity,
    "openai": _api_checker("openai"),
    "anthropic": _api_checker("anthropic"),
}


def claude_candidates() -> list[str]:
    home = Path.home()
    out = []
    if os.environ.get("USERPROFILE"):
        out.append(str(Path(os.environ["USERPROFILE"]) / ".local" / "bin" / "claude.exe"))
    if os.environ.get("APPDATA"):
        out.append(str(Path(os.environ["APPDATA"]) / "npm" / "claude.cmd"))
    out += [str(home / ".local" / "bin" / "claude"), str(home / ".claude" / "local" / "claude")]
    return out


def find_claude(which=shutil.which, exists=os.path.isfile) -> str | None:
    found = which("claude")
    if found:
        return found
    return next((p for p in claude_candidates() if exists(p)), None)


def api_kind(env: Mapping[str, str]) -> str:
    base = (env.get(ENV_BASE_URL) or "").strip().lower()
    return "anthropic" if not base or "anthropic.com" in base else "openai"


async def detect(env: Mapping[str, str], which=shutil.which, makers: Mapping[str, Maker] = DEFAULT_MAKERS,
                 exists=os.path.isfile) -> AiStatus:
    status = AiStatus()
    key = (env.get(ENV_API_KEY) or "").strip()

    def note(name: str, why: str) -> None:
        line = _one_line(why)
        status.details[name] = line.replace(key, "***") if key else line

    async def run(name: str, exe: str | None) -> tuple[str, bool, str]:
        try:
            ok, why = await asyncio.wait_for(makers[name](env, exe), CHECK_TIMEOUT_S)
        except asyncio.TimeoutError:
            ok, why = False, f"no answer within {CHECK_TIMEOUT_S:g} s"
        except Exception as e:  # a check must never stop the console from starting
            ok, why = False, str(e)
        return name, ok, why

    jobs = []
    claude = find_claude(which, exists)
    if claude:
        jobs.append(run("claude", claude))
        if not which("claude"):
            status.exe_dirs.append(Path(claude).parent)
    else:
        note("claude", "Claude Code not found")
    agy = which("agy")
    if agy:
        jobs.append(run("antigravity", agy))
    else:
        note("antigravity", "Antigravity (agy) not found")

    api = api_kind(env)
    if not key:
        note(api, "no API key in the AI settings")
    elif api == "openai" and not (env.get(ENV_MODEL) or "").strip():
        note(api, "no model name in the AI settings")
    else:
        jobs.append(run(api, None))

    ok_names = set()
    for name, ok, why in await asyncio.gather(*jobs):
        if ok:
            ok_names.add(name)
        else:
            note(name, why)
    status.available = [n for n in ORDER if n in ok_names]
    status.chosen = status.available[0] if status.available else "none"
    return status


def extra_path(status: AiStatus) -> list[Path]:
    """Folders of CLIs found outside PATH; the engine's PATH gets them first."""
    return list(status.exe_dirs)


def engine_args(status: AiStatus) -> list[str]:
    return ["--ai", status.chosen]


def pick(status: AiStatus, wanted: str | None) -> str:
    """The AI to use: the teacher's choice when it is available ("none", AI switched off, always is)."""
    if wanted == "none":
        return "none"
    return wanted if wanted in status.available else status.chosen
