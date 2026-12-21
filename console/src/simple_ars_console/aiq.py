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
import posixpath
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml


from . import paths, setmoves, sources
from .aidetect import AiStatus
from .sets import CheckResult, SetStore, check_text, picture_values
from .sources import SourceError, SourcePage

MAX_ATTACHMENTS = 4
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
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
                "properties": {
                    "path": {"type": "string"},
                    "page": {"type": "integer"},
                    "box": {"anyOf": [{"type": "array", "items": {"type": "number"}}, {"type": "null"}]},
                },
                "required": ["path", "page", "box"],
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


class AttachmentRefused(ProposalError):
    """An attachment the console cannot read (`needs_pdf`, `too_many_pages`, `bad_attachment`)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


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
    """The make-ars-questions skill's rules: from the source checkout when there is one, otherwise the copy
    the console's wheel carries."""
    source = paths.core_checkout() / ".claude" / "skills" / "make-ars-questions" / "rules.md"
    return source if source.is_file() else paths.BUNDLED / "rules.md"


def read_rules() -> str:
    return rules_path().read_text(encoding="utf-8")


def build_prompt(mode: str, current_yaml: str | None, request: str, pages: list[SourcePage],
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
    listing = sources.listing(pages)
    err = ""
    if errors:
        err = ("Your previous answer was checked and broke these rules. Fix every one and return the whole "
               "corrected answer:\n" + "\n".join(f"- {e}" for e in errors))
    for key, value in (("{{mode}}", mode_text), ("{{current}}", current), ("{{rules}}", read_rules()),
                       ("{{attachments}}", listing), ("{{request}}", request.strip()), ("{{errors}}", err)):
        text = text.replace(key, value)
    return text


# ---- the AI calls ---------------------------------------------------------

def page_attachments(pages: list[SourcePage]) -> list[Attachment]:
    """What the AI is sent: each source page's picture, named by its number and origin."""
    return [Attachment(f"Page {p.number} ({p.origin}, {p.width} x {p.height} pixels)", p.mime, p.raw) for p in pages]


def stream_message(prompt: str, attachments: list[Attachment]) -> str:
    """The one stream-json user message for `claude -p --input-format stream-json`: the prompt, then each
    attachment after a line with its name."""
    content: list[dict] = [{"type": "text", "text": prompt}]
    for a in attachments:
        content.append({"type": "text", "text": a.name + ":"})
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
        err_lines = (done.stderr or b"").decode("utf-8", errors="replace").strip().splitlines()
        try:
            if done.returncode != 0:
                try:
                    return parse_claude_output(out)
                except ProposalError:
                    tail = err_lines or out.strip().splitlines()
                    raise ProposalError(f"Claude Code exited with {done.returncode}: {tail[0] if tail else 'no output'}")
            return parse_claude_output(out)
        except ProposalError as e:
            e.stderr = "\n".join(err_lines[-20:])  # type: ignore[attr-defined]  # for the support log only
            raise
    call.supports_attachments = True  # type: ignore[attr-defined]
    return call


def make_runner_call(runner, timeout: float = API_TIMEOUT_S, model: str | None = None) -> Callable[[str, list[Attachment]], dict]:
    """Text only, through a core runner object (API or Antigravity): `await runner(prompt, schema, timeout)`."""
    def call(prompt: str, attachments: list[Attachment]) -> dict:
        if attachments:
            raise AttachmentsNeedClaude("attachments_need_claude")

        extra = {"model": model} if model else {}

        async def go():
            return runner.parse(await runner(prompt, schema=SCHEMA, timeout=timeout, **extra))
        try:
            out = asyncio.run(go())
        except Exception as e:
            raise ProposalError(f"the AI call failed: {e}") from e
        if not isinstance(out, dict):
            raise ProposalError("the AI answer is not the expected JSON")
        return out
    call.supports_attachments = False  # type: ignore[attr-defined]
    return call


PICTURE_TYPES = ("image/png", "image/jpeg")  # what sources.prepare makes of every attachment (PDF pages too)
VISION_HINT = ("the model may not read pictures: choose a model that can (a vision model), or send the request "
               "without attachments")


def openai_content(prompt: str, attachments: list[Attachment]) -> list[dict]:
    """A chat completions message's content: the prompt, then each page picture after a line with its name, as
    `image_url` parts with data URLs (the OpenAI-compatible way to send pictures)."""
    content: list[dict] = [{"type": "text", "text": prompt}]
    for a in attachments:
        if a.mime not in PICTURE_TYPES:
            raise BadAttachment(f"{a.name}: not a picture ({a.mime})")
        content.append({"type": "text", "text": a.name + ":"})
        content.append({"type": "image_url", "image_url": {
            "url": f"data:{a.mime};base64,{base64.b64encode(a.raw).decode('ascii')}"}})
    return content


def make_openai_call(env: Mapping[str, str] | None = None, transport=None,
                     timeout: float = API_TIMEOUT_S) -> Callable[[str, list[Attachment]], dict]:
    """The OpenAI-compatible API, with attachments: the core's runner (the same settings, structured output and
    fall-backs), whose message carries the page pictures as image parts."""
    from simple_ars.apirunners import ApiSettings, OpenAIRunner

    class PictureRunner(OpenAIRunner):
        def __init__(self, settings, pictures: list[Attachment], **kw):
            super().__init__(settings, **kw)
            self.pictures = pictures

        def body(self, prompt, schema, model, fmt):
            body = super().body(prompt, schema, model, fmt)
            if self.pictures:
                message = body["messages"][0]
                message["content"] = openai_content(message["content"], self.pictures)
            return body

    def call(prompt: str, attachments: list[Attachment]) -> dict:
        runner = PictureRunner(ApiSettings(env), attachments, transport=transport)

        async def go():
            return runner.parse(await runner(prompt, schema=SCHEMA, timeout=timeout))
        try:
            out = asyncio.run(go())
        except ProposalError:
            raise
        except Exception as e:
            hint = f" ({VISION_HINT})" if attachments and "HTTP 4" in str(e) else ""
            raise ProposalError(f"the AI call failed: {e}{hint}") from e
        if not isinstance(out, dict):
            raise ProposalError("the AI answer is not the expected JSON")
        return out
    call.supports_attachments = True  # type: ignore[attr-defined]
    return call


def make_call_ai(status: AiStatus, env: Mapping[str, str] | None = None, find_claude=None, find_codex=None):
    """The `call_ai` for the AI the console chose; None when there is none."""
    env = os.environ if env is None else env
    if status.chosen == "claude":
        from .aidetect import find_claude as default_find
        exe = (find_claude or default_find)()
        return make_claude_call(exe) if exe else None
    if status.chosen == "antigravity":
        from simple_ars.antigravity import AgyRunner
        return make_runner_call(AgyRunner())
    if status.chosen == "codex":
        from simple_ars.codex import CodexRunner
        from .aidetect import find_codex as default_find_codex
        exe = (find_codex or default_find_codex)()
        if not exe:
            return None
        runner = CodexRunner(exe=exe)
        return make_runner_call(runner, model=runner.sort_model)  # writing questions: medium effort
    if status.chosen == "openai":  # chat completions take pictures: attachments work (issue #5)
        return make_openai_call(env)
    if status.chosen == "anthropic":
        from simple_ars.apirunners import make_api_runner
        return make_runner_call(make_api_runner(status.chosen, env=env))
    return None


# ---- proposals ------------------------------------------------------------

def _cut(text: str, n: int = 2000) -> str:
    text = str(text).strip()
    return text if len(text) <= n else text[:n] + "..."


def _safe_embed_path(path: str) -> str | None:
    """The relative path if it is a plain png/jpg/gif path inside the set's folder, else None."""
    if not isinstance(path, str) or "\\" in path or ":" in path:
        return None
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".gif") or len(p.parts) < 2:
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
        if len(a.raw) > MAX_ATTACHMENT_BYTES:
            raise BadAttachment(f"{a.name}: larger than 20 MB")


def _prepare(attachments: list[Attachment], before: list[SourcePage], files_before: int) -> list[SourcePage]:
    """The source pages of new attachments, numbered after the pages a proposal already has."""
    try:
        return sources.prepare(attachments, first=len(before) + 1, file_offset=files_before, already=len(before))
    except SourceError as e:
        raise AttachmentRefused(e.code, str(e)) from e


class Proposals:
    """One proposal at a time, worked on in a background thread; the page polls `status()`."""

    def __init__(self, store: SetStore, call_ai: Callable[[str, list[Attachment]], dict] | None):
        self.store = store
        self.call_ai = call_ai
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self.log: Callable[[str], None] | None = None  # the console's support log (already masked there)
        self.ai_label = "AI"  # which AI (and model), for the log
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
        self._pages: list[SourcePage] = []  # the attachments as numbered pages, kept for every round
        self._files = 0  # attachments sent so far

    # -- public ---------------------------------------------------------

    def start(self, mode: str, prompt: str, target: str | None = None,
              attachments: list[Attachment] | None = None) -> None:
        attachments = attachments or []
        if mode not in ("create", "modify"):
            raise ProposalError("mode must be create or modify")
        self._require_ai(attachments)
        _validate_attachments(attachments)
        with self._lock:
            if self._state == "working":
                raise Busy("a proposal is already being written")
        pages = _prepare(attachments, [], 0)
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
            self._pages, self._files = pages, len(attachments)
            self._launch(prompt, current)

    def revise(self, prompt: str, attachments: list[Attachment] | None = None) -> None:
        attachments = attachments or []
        self._require_ai(attachments or self._pages)  # the pages of earlier rounds are sent again
        _validate_attachments(attachments)
        with self._lock:
            if self._state == "working":
                raise Busy("a proposal is already being written")
            if self._set is None:
                raise NoProposal("there is no proposal to revise")
            before, files = list(self._pages), self._files
        added = _prepare(attachments, before, files)
        with self._lock:
            if self._state == "working":
                raise Busy("a proposal is already being written")
            if self._set is None or len(self._pages) != len(before):
                raise NoProposal("there is no proposal to revise")
            self._pages, self._files = before + added, files + len(attachments)
            self._state, self._error = "working", ""
            self._round += 1
            self._launch(prompt, self._yaml)

    def status(self) -> dict:
        with self._lock:
            return {"state": self._state, "round": self._round, "mode": self._mode, "target": self._target,
                    "summary": self._summary, "set": copy.deepcopy(self._set), "check": self._check,
                    "error": self._error, "pictures": sorted(self._pictures), "pages": len(self._pages)}

    def picture(self, path: str) -> bytes | None:
        """A picture the proposal would save on Accept (for the preview); None for any other path."""
        with self._lock:
            return self._pictures.get(path) if isinstance(path, str) else None

    def accept(self, folder: str = "") -> str:
        """Create the set in `folder` (named after its title; KeyError when the folder is missing), or save over
        the target (with a backup). Raises SetLocked while a class uses it. Returns the set's id."""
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
                stem = self.store.create(str(data.get("title") or "Untitled"), str(data.get("language") or "bilingual"),
                                         folder)
            used = {v for _, v in picture_values(data) if isinstance(v, str)}
            try:
                for path, raw in pictures.items():
                    if path in used:
                        data = _replace_strings(data, path, self.store.add_picture(stem, PurePosixPath(path).name, raw))
                self.store.save(stem, data)
            except Exception:
                if self._mode == "create":
                    self.store.discard(stem)  # made a moment ago and never shown: not for the trash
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

    def _require_ai(self, attachments: list) -> None:
        if self.call_ai is None:
            raise NoAi("no AI is available")
        if attachments and not getattr(self.call_ai, "supports_attachments", False):
            raise AttachmentsNeedClaude("attachments_need_claude")

    def _launch(self, prompt: str, current: str | None) -> None:
        pages = list(self._pages)
        self._thread = threading.Thread(target=self._work, args=(prompt, pages, current), daemon=True)
        self._thread.start()

    def _work(self, prompt: str, pages: list[SourcePage], current: str | None) -> None:
        try:
            result = self._ask_until_valid(prompt, pages, current)
        except Exception as e:
            self._note(f"ai: write ended with an error: {_cut(str(e) or type(e).__name__)}")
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

    def _ask_until_valid(self, prompt, pages: list[SourcePage], current):
        kept = dict(self._pictures)
        errors: list[str] | None = None
        last_errors: list[str] = []
        sent = page_attachments(pages)
        for attempt in range(1, RETRIES + 2):
            text = build_prompt(self._mode, current, prompt, pages, errors, sorted(kept))
            t0 = time.monotonic()
            head = (f"ai: write {self._mode}, {self.ai_label}, request {len(prompt)} characters, "
                    f"{len(sent)} attachment pages, try {attempt}")
            try:
                answer = self.call_ai(text, sent)
            except Exception as e:
                self._note(f"{head}: failed after {time.monotonic() - t0:.1f} s: {_cut(str(e) or type(e).__name__)}"
                           + (f"\nstderr: {_cut(getattr(e, 'stderr', ''))}" if getattr(e, "stderr", "") else ""))
                raise
            took = f"{time.monotonic() - t0:.1f} s"
            yaml_text = answer.get("proposal_yaml") if isinstance(answer, dict) else None
            if not isinstance(yaml_text, str) or not yaml_text.strip():
                errors = last_errors = ["proposal_yaml is missing or empty"]
                self._note(f"{head}: {took}, answer had no set")
                continue
            pictures, problems = self._resolve_embeds(answer.get("embed"), pages, kept)
            if problems:
                errors = last_errors = problems
                self._note(f"{head}: {took}, {len(problems)} picture problems, first: {_cut(problems[0], 300)}")
                continue
            check = self._check_with_pictures(yaml_text, pictures)
            if not check.ok:
                errors = last_errors = check.errors
                self._note(f"{head}: {took}, {len(check.errors)} check errors, first: {_cut(check.errors[0], 300)}")
                continue
            self._note(f"{head}: {took}, ok (set {len(yaml_text)} characters)")
            data = yaml.safe_load(yaml_text)
            return str(answer.get("summary") or ""), yaml_text, data, check, pictures
        raise ProposalError("the AI's set still broke the rules after retries: " + "; ".join(last_errors[:5]))

    def _note(self, msg: str) -> None:
        if self.log is not None:
            try:
                self.log(msg)
            except Exception:
                pass  # a log problem must never break writing questions

    @staticmethod
    def _resolve_embeds(embed, pages: list[SourcePage], kept: dict[str, bytes]):
        """The pictures to save: kept ones, plus each embed cut from its page. Problems go back to the AI."""
        pictures = dict(kept)
        problems: list[str] = []
        for item in embed if isinstance(embed, list) else []:
            path = _safe_embed_path(item.get("path")) if isinstance(item, dict) else None
            n = item.get("page") if isinstance(item, dict) else None
            if path is None:
                problems.append(f"embed path {item.get('path') if isinstance(item, dict) else item!r} must be a relative png, jpg or gif path like figures/name/q1.png")
            elif not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(pages):
                problems.append(f"embed {path}: page {n!r} does not exist" + (
                    f" (pages 1 to {len(pages)})" if pages else " (there are no attached pages)"))
            else:
                try:
                    pictures[path] = sources.crop(pages[n - 1], item.get("box"))
                except ValueError as e:
                    problems.append(f"embed {path}: {e}")
        return pictures, problems

    def _check_with_pictures(self, yaml_text: str, pictures: dict[str, bytes]) -> CheckResult:
        """Check in a scratch copy, so nothing touches the set store before Accept."""
        with tempfile.TemporaryDirectory(prefix="simple-ars-console-check-", ignore_cleanup_errors=True) as tmp:
            base = Path(tmp)
            if self._mode == "modify" and self._target:  # only the files the set uses, not its whole folder
                folder = self.store.yaml_path(self._target).parent
                for rel in setmoves.assets(self.store, self._target):
                    src = folder / rel
                    if src.is_file():
                        dest = base / posixpath.normpath(rel)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(src, dest)
            for path, raw in pictures.items():
                dest = base / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
            return check_text(yaml_text, base)
