"""Checks which AIs work on this computer: Claude Code, Antigravity, Codex and the API settings.

The checks are the core's own (the same ones `simple-ars` runs at start); this module only decides the
order and keeps a short reason for each AI that did not pass. The teacher chooses the AI in Settings; until
they do, the first that works in ORDER is used (`pick`).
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

ORDER = ("claude", "antigravity", "codex", "openai", "anthropic")
CHECK_TIMEOUT_S = 120


@dataclass
class AiStatus:
    chosen: str = "none"
    available: list[str] = field(default_factory=list)
    details: dict[str, str] = field(default_factory=dict)
    exe_dirs: list[Path] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # not found on this computer, or (API) not set up
    api: str = "anthropic"  # the API kind that was tested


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


async def _check_codex(env: Mapping[str, str], exe: str | None) -> tuple[bool, str]:
    from simple_ars.codex import CodexRunner  # the newest core part: older cores lack it, and the console must still start
    runner = CodexRunner(exe=exe)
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
    "codex": _check_codex,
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


def codex_candidates() -> list[str]:
    out = ["/opt/homebrew/bin/codex", "/usr/local/bin/codex", str(Path.home() / ".npm-global" / "bin" / "codex")]
    if os.environ.get("APPDATA"):
        out.append(str(Path(os.environ["APPDATA"]) / "npm" / "codex.cmd"))
    return out


def find_codex(which=shutil.which, exists=os.path.isfile) -> str | None:
    found = which("codex")
    if found:
        return found
    return next((p for p in codex_candidates() if exists(p)), None)


def api_kind(env: Mapping[str, str]) -> str:
    base = (env.get(ENV_BASE_URL) or "").strip().lower()
    return "anthropic" if not base or "anthropic.com" in base else "openai"


async def detect(env: Mapping[str, str], which=shutil.which, makers: Mapping[str, Maker] = DEFAULT_MAKERS,
                 exists=os.path.isfile, api: str | None = None, only: str | None = None) -> AiStatus:
    """`api`: the API kind the teacher chose ("openai" or "anthropic"); else it follows the service address.
    `only`: check just this AI ("none": no AI at all), so no other AI service is called (agent mode)."""
    status = AiStatus()
    if only == "none":
        return AiStatus(chosen="none", details={n: "not checked: agent mode with no AI" for n in ORDER})
    if only in ("openai", "anthropic"):
        api = only
    def skip(name: str) -> bool:
        if only is None or name == only:
            return False
        status.details[name] = f"not checked: agent mode checks only {only}"
        return True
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
    claude = None if skip("claude") else find_claude(which, exists)
    if claude:
        jobs.append(run("claude", claude))
        if not which("claude"):
            status.exe_dirs.append(Path(claude).parent)
    elif not skip("claude"):
        note("claude", "Claude Code not found")
        status.missing.append("claude")
    agy = None if skip("antigravity") else which("agy")
    if agy:
        jobs.append(run("antigravity", agy))
    elif not skip("antigravity"):
        note("antigravity", "Antigravity (agy) not found")
        status.missing.append("antigravity")

    codex = None if skip("codex") else find_codex(which, exists)
    if codex:
        jobs.append(run("codex", codex))
        if not which("codex"):
            status.exe_dirs.append(Path(codex).parent)
    elif not skip("codex"):
        note("codex", "Codex not found")
        status.missing.append("codex")

    api = api if api in ("openai", "anthropic") else api_kind(env)
    status.api = api
    if skip(api):
        pass
    elif not key:
        note(api, "no API key in the AI settings")
        status.missing.append(api)
    elif api == "openai" and not (env.get(ENV_MODEL) or "").strip():
        note(api, "no model name in the AI settings")
        status.missing.append(api)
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
    """The AI to use. Never chosen (None): the first that works. A choice that does not work gives "none";
    it is never replaced by another AI."""
    if wanted is None:
        return status.chosen
    return wanted if wanted in status.available else "none"


def describe(status: AiStatus) -> list[str]:
    """One plain line per AI that was looked for: ready, or why not (never a key; details are already masked)."""
    out = []
    for name in ("claude", "antigravity", "codex", status.api):
        if name in status.available:
            out.append(f"{name}: ready")
        else:
            out.append(f"{name}: not ready ({status.details.get(name) or 'no reason given'})")
    return out
