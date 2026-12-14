"""Write or change a question set with AI, as a proposal the teacher accepts or rejects.

Nothing in the set store changes until `accept()`. A proposal is checked with the core loader (`check_text`)
and sent back to the AI with the errors, up to two retries, before it is shown.
"""
from __future__ import annotations

import asyncio
import base64
import copy
import json
import os
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml

import simple_ars
from simple_ars.pictures import sniff

from .aidetect import AiStatus
from .sets import CheckResult, SetStore, check_text, picture_values

MAX_ATTACHMENTS = 4
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
MIMES = ("image/png", "image/jpeg", "application/pdf")
RETRIES = 2
CLAUDE_TIMEOUT_S = 420
API_TIMEOUT_S = 300

PROMPT_FILE = Path(__file__).parent / "prompts" / "proposal.md"

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "proposal_yaml": {"type": "string"},
        "embed": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "attachment": {"type": "integer"}},
                "required": ["path", "attachment"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "proposal_yaml", "embed"],
    "additionalProperties": False,
}


class ProposalError(Exception):
    """A request the proposals cannot take; `code` is for the page."""
    code = "error"


class NoAi(ProposalError):
    code = "no_ai"


class Busy(ProposalError):
    code = "busy"


class AttachmentsNeedClaude(ProposalError):
    code = "attachments_need_claude"


class BadAttachment(ProposalError):
    code = "bad_attachment"


class NoProposal(ProposalError):
    code = "no_proposal"


class ProposalsUnsupported(ProposalError):
    code = "unsupported"


@dataclass
class Attachment:
    name: str
    mime: str
    raw: bytes


# ---- prompt ---------------------------------------------------------------

def rules_path() -> Path:
    return Path(simple_ars.__file__).parents[2] / ".claude" / "skills" / "make-ars-questions" / "rules.md"


def read_rules() -> str:
    return rules_path().read_text(encoding="utf-8")


def build_prompt(mode: str, current_yaml: str | None, request: str, attachments: list[Attachment],
                 errors: list[str] | None = None, kept_paths: list[str] | None = None) -> str:
    text = PROMPT_FILE.read_text(encoding="utf-8")
    if mode == "modify" or current_yaml is not None:
        mode_text = ("Mode: modify. Change the existing set below as the teacher asks, and keep everything "
                     "the teacher did not ask to change (ids, order, codes, themes, picture paths).")
    else:
        mode_text = "Mode: create. Write a new set from the teacher's request."
    current = ""
    if current_yaml is not None:
        current = "The current set (the file to start from):\n\n```yaml\n" + current_yaml.rstrip() + "\n```"
        if kept_paths:
            current += "\n\nThese picture paths in it already hold pictures; keep them as they are: " + ", ".join(kept_paths)
    listing = "\n".join(f"{i}. {a.name} ({a.mime})" for i, a in enumerate(attachments, 1)) or "None."
    err = ""
    if errors:
        err = ("Your previous answer was checked and broke these rules. Fix every one and return the whole "
               "corrected answer:\n" + "\n".join(f"- {e}" for e in errors))
    for key, value in (("{{mode}}", mode_text), ("{{current}}", current), ("{{rules}}", read_rules()),
                       ("{{attachments}}", listing), ("{{request}}", request.strip()), ("{{errors}}", err)):
        text = text.replace(key, value)
    return text


# ---- the AI calls ---------------------------------------------------------

def stream_message(prompt: str, attachments: list[Attachment]) -> str:
    """The one stream-json user message for `claude -p --input-format stream-json`."""
    content: list[dict] = [{"type": "text", "text": prompt}]
    for a in attachments:
        kind = "document" if a.mime == "application/pdf" else "image"
        content.append({"type": kind, "source": {"type": "base64", "media_type": a.mime,
                                                 "data": base64.b64encode(a.raw).decode("ascii")}})
    return json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"


def parse_claude_output(stdout: str) -> dict:
    """The structured answer from `claude -p` output: one JSON object (`--output-format json`) or JSON
    lines (`stream-json`, whose last line is the `result` event)."""
    stdout = stdout.strip()
    events: list[dict] = []
    try:
        whole = json.loads(stdout)
        events = whole if isinstance(whole, list) else [whole]
    except ValueError:
        for line in stdout.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
    result = next((e for e in reversed(events) if isinstance(e, dict) and e.get("type") == "result"), None)
    if result is None:
        raise ProposalError("the AI gave no final answer")
    if result.get("is_error"):
        raise ProposalError(f"the AI reported an error: {str(result.get('result'))[:200]}")
    out = result.get("structured_output")
    if not isinstance(out, dict):
        text = result.get("result")
        try:
            out = json.loads(text) if isinstance(text, str) else None
        except ValueError:
            out = None
    if not isinstance(out, dict):
        raise ProposalError("the AI answer is not the expected JSON")
    return out


def claude_args(exe: str) -> list[str]:
    # stream-json input needs stream-json output (and --verbose with --print); the last `result`
    # line carries `structured_output`. The live check (tools/ai_live_check.py) proves this on a real call.
    return [exe, "-p", "--model", "sonnet", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
            "--no-session-persistence", "--input-format", "stream-json", "--output-format", "stream-json",
            "--verbose", "--json-schema", json.dumps(SCHEMA)]


def make_claude_call(exe: str, timeout: float = CLAUDE_TIMEOUT_S) -> Callable[[str, list[Attachment]], dict]:
    def call(prompt: str, attachments: list[Attachment]) -> dict:
        with tempfile.TemporaryDirectory(prefix="simple-ars-console-ai-", ignore_cleanup_errors=True) as cwd:
            try:
                done = subprocess.run(claude_args(exe), input=stream_message(prompt, attachments).encode(),
                                      cwd=cwd, capture_output=True, timeout=timeout)  # kills the child on timeout
            except subprocess.TimeoutExpired as e:
                raise ProposalError(f"the AI did not answer within {timeout:g} s") from e
            except OSError as e:
                raise ProposalError(f"cannot start Claude Code: {e}") from e
        out = done.stdout.decode("utf-8", errors="replace")
        if done.returncode != 0:
            try:
                return parse_claude_output(out)
            except ProposalError:
                tail = (done.stderr or done.stdout).decode("utf-8", errors="replace").strip().splitlines()
                raise ProposalError(f"Claude Code exited with {done.returncode}: {tail[0] if tail else 'no output'}")
        return parse_claude_output(out)
    call.supports_attachments = True  # type: ignore[attr-defined]
    return call


def make_runner_call(runner, timeout: float = API_TIMEOUT_S) -> Callable[[str, list[Attachment]], dict]:
    """Text only, through a core runner object (API or Antigravity): `await runner(prompt, schema, timeout)`."""
    def call(prompt: str, attachments: list[Attachment]) -> dict:
        if attachments:
            raise AttachmentsNeedClaude("attachments_need_claude")

        async def go():
            return runner.parse(await runner(prompt, schema=SCHEMA, timeout=timeout))
        try:
            out = asyncio.run(go())
        except Exception as e:
            raise ProposalError(f"the AI call failed: {e}") from e
        if not isinstance(out, dict):
            raise ProposalError("the AI answer is not the expected JSON")
        return out
    call.supports_attachments = False  # type: ignore[attr-defined]
    return call


def make_call_ai(status: AiStatus, env: Mapping[str, str] | None = None, find_claude=None):
    """The `call_ai` for the AI the console chose; None when there is none."""
    env = os.environ if env is None else env
    if status.chosen == "claude":
        from .aidetect import find_claude as default_find
        exe = (find_claude or default_find)()
        return make_claude_call(exe) if exe else None
    if status.chosen == "antigravity":
        from simple_ars.antigravity import AgyRunner
        return make_runner_call(AgyRunner())
    if status.chosen in ("openai", "anthropic"):
        from simple_ars.apirunners import make_api_runner
        return make_runner_call(make_api_runner(status.chosen, env=env))
    return None


# ---- proposals ------------------------------------------------------------

def _safe_embed_path(path: str) -> str | None:
    """The relative path if it is a plain png/jpg path inside the set's folder, else None."""
    if not isinstance(path, str) or "\\" in path or ":" in path:
        return None
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or p.suffix.lower() not in (".png", ".jpg", ".jpeg") or len(p.parts) < 2:
        return None
    return str(p)


def _replace_strings(node, old: str, new: str):
    if isinstance(node, dict):
        return {k: _replace_strings(v, old, new) for k, v in node.items()}
    if isinstance(node, list):
        return [_replace_strings(v, old, new) for v in node]
    return new if node == old else node


def _validate_attachments(attachments: list[Attachment]) -> None:
    if len(attachments) > MAX_ATTACHMENTS:
        raise BadAttachment(f"at most {MAX_ATTACHMENTS} attachments")
    for a in attachments:
        if a.mime not in MIMES:
            raise BadAttachment(f"{a.name}: only PNG, JPEG and PDF can be attached")
        if len(a.raw) > MAX_ATTACHMENT_BYTES:
            raise BadAttachment(f"{a.name}: larger than 20 MB")


class Proposals:
    """One proposal at a time, worked on in a background thread; the page polls `status()`."""

    def __init__(self, store: SetStore, call_ai: Callable[[str, list[Attachment]], dict] | None):
        self.store = store
        self.call_ai = call_ai
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._reset()

    def _reset(self) -> None:
        self._state = "idle"
        self._round = 0
        self._mode: str | None = None
        self._target: str | None = None
        self._summary = ""
        self._yaml = ""
        self._set: dict | None = None
        self._check: CheckResult | None = None
        self._error = ""
        self._pictures: dict[str, bytes] = {}  # relative path -> picture to save on accept

    # -- public ---------------------------------------------------------

    def start(self, mode: str, prompt: str, target: str | None = None,
              attachments: list[Attachment] | None = None) -> None:
        attachments = attachments or []
        if mode not in ("create", "modify"):
            raise ProposalError("mode must be create or modify")
        self._require_ai(attachments)
        _validate_attachments(attachments)
        current = None
        if mode == "modify":
            if not target:
                raise ProposalError("modify needs a target set")
            current = self.store.yaml_path(target).read_text(encoding="utf-8")
        with self._lock:
            if self._state == "working":
                raise Busy("a proposal is already being written")
            self._reset()
            self._mode, self._target, self._state, self._round = mode, target if mode == "modify" else None, "working", 1
            self._launch(prompt, attachments, current)

    def revise(self, prompt: str, attachments: list[Attachment] | None = None) -> None:
        attachments = attachments or []
        self._require_ai(attachments)
        _validate_attachments(attachments)
        with self._lock:
            if self._state == "working":
                raise Busy("a proposal is already being written")
            if self._set is None:
                raise NoProposal("there is no proposal to revise")
            self._state, self._error = "working", ""
            self._round += 1
            self._launch(prompt, attachments, self._yaml)

    def status(self) -> dict:
        with self._lock:
            return {"state": self._state, "round": self._round, "mode": self._mode, "target": self._target,
                    "summary": self._summary, "set": copy.deepcopy(self._set), "check": self._check,
                    "error": self._error}

    def accept(self) -> str:
        """Create the set, or save over the target (with a backup). Raises SetLocked while a class uses it."""
        with self._lock:
            if self._state != "ready" or self._set is None or self._check is None or not self._check.ok:
                raise NoProposal("there is no proposal to accept")
            data = copy.deepcopy(self._set)
            pictures = dict(self._pictures)
            if self._mode == "modify":
                stem = self._target
                if self.store.locked(stem):
                    from .sets import SetLocked
                    raise SetLocked(stem)
            else:
                stem = self.store.create(str(data.get("title") or "Untitled"), str(data.get("language") or "bilingual"))
            used = {v for _, v in picture_values(data) if isinstance(v, str)}
            try:
                for path, raw in pictures.items():
                    if path in used:
                        data = _replace_strings(data, path, self.store.add_picture(stem, PurePosixPath(path).name, raw))
                self.store.save(stem, data)
            except Exception:
                if self._mode == "create":
                    self.store.delete(stem)
                raise
            self._reset()
            return stem

    def discard(self) -> None:
        with self._lock:
            if self._state == "working":
                raise Busy("a proposal is being written; wait for it to finish")
            self._reset()

    def wait(self, timeout: float | None = None) -> None:
        """For tests and scripts: wait for the background work to end."""
        t = self._thread
        if t:
            t.join(timeout)

    # -- inside ---------------------------------------------------------

    def _require_ai(self, attachments: list[Attachment]) -> None:
        if self.call_ai is None:
            raise NoAi("no AI is available")
        if attachments and not getattr(self.call_ai, "supports_attachments", False):
            raise AttachmentsNeedClaude("attachments_need_claude")

    def _launch(self, prompt: str, attachments: list[Attachment], current: str | None) -> None:
        self._thread = threading.Thread(target=self._work, args=(prompt, attachments, current), daemon=True)
        self._thread.start()

    def _work(self, prompt: str, attachments: list[Attachment], current: str | None) -> None:
        try:
            result = self._ask_until_valid(prompt, attachments, current)
        except Exception as e:
            with self._lock:
                self._error = str(e) or type(e).__name__
                if self._set is not None:  # a failed revise: the earlier proposal stays, and can still be accepted
                    self._state, self._round = "ready", self._round - 1
                else:
                    self._state = "error"
            return
        with self._lock:
            self._summary, self._yaml, self._set, self._check, self._pictures = result
            self._state = "ready"

    def _ask_until_valid(self, prompt, attachments, current):
        kept = dict(self._pictures)
        errors: list[str] | None = None
        last_errors: list[str] = []
        for _ in range(RETRIES + 1):
            text = build_prompt(self._mode, current, prompt, attachments, errors, sorted(kept))
            answer = self.call_ai(text, attachments)
            yaml_text = answer.get("proposal_yaml") if isinstance(answer, dict) else None
            if not isinstance(yaml_text, str) or not yaml_text.strip():
                errors = last_errors = ["proposal_yaml is missing or empty"]
                continue
            pictures, problems = self._resolve_embeds(answer.get("embed"), attachments, kept)
            if problems:
                errors = last_errors = problems
                continue
            check = self._check_with_pictures(yaml_text, pictures)
            if not check.ok:
                errors = last_errors = check.errors
                continue
            data = yaml.safe_load(yaml_text)
            return str(answer.get("summary") or ""), yaml_text, data, check, pictures
        raise ProposalError("the AI's set still broke the rules after retries: " + "; ".join(last_errors[:5]))

    @staticmethod
    def _resolve_embeds(embed, attachments: list[Attachment], kept: dict[str, bytes]):
        pictures = dict(kept)
        problems: list[str] = []
        for item in embed if isinstance(embed, list) else []:
            path = _safe_embed_path(item.get("path")) if isinstance(item, dict) else None
            n = item.get("attachment") if isinstance(item, dict) else None
            if path is None:
                problems.append(f"embed path {item.get('path') if isinstance(item, dict) else item!r} must be a relative png or jpg path like figures/name/q1.png")
            elif not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(attachments):
                problems.append(f"embed {path}: attachment {n!r} does not exist")
            elif sniff(attachments[n - 1].raw) is None:
                problems.append(f"embed {path}: attachment {n} is not a PNG or JPEG picture")
            else:
                pictures[path] = attachments[n - 1].raw
        return pictures, problems

    def _check_with_pictures(self, yaml_text: str, pictures: dict[str, bytes]) -> CheckResult:
        """Check in a scratch copy, so nothing touches the set store before Accept."""
        with tempfile.TemporaryDirectory(prefix="simple-ars-console-check-", ignore_cleanup_errors=True) as tmp:
            base = Path(tmp)
            if self._mode == "modify" and self._target:
                shutil.copytree(self.store.yaml_path(self._target).parent, base, dirs_exist_ok=True)
            for path, raw in pictures.items():
                dest = base / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
            return check_text(yaml_text, base)
