"""The console's local web API, reachable only from this computer.

Every request must name this console in its Host header (no DNS rebinding), and every request that changes
something must carry `X-Console: 1` and a JSON body (no cross-site forms). No CORS headers, no cookies.
Long work (stopping a class, making a report, fetching cloudflared) runs in the background; the page follows
it through `GET /api/state`.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import io
import os
import platform
import re
import secrets
import subprocess
import shutil
import sys
import threading
import time
import traceback
import zipfile
from urllib.parse import urlparse
from collections.abc import Callable
from dataclasses import asdict, is_dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Literal

import yaml
from simple_ars.pictures import MEDIA_TYPES as PICTURE_MEDIA_TYPES, sniff as sniff_picture
from simple_ars.questions import LANGUAGES as QUESTION_LANGUAGES
from simple_ars.apirunners import (
    ENV_API_KEY, ENV_BASE_URL, ENV_MODEL, ENV_REASONING, ENV_SORT_MODEL, ENV_TIMEOUT,
)
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import MIN_CORE_VERSION, __version__, aidetect, aiq, cloudflared
from .aidetect import AiStatus
from .bundle import ImportRefused, export_set, import_file
from .classrun import BUSY, OFFLINE_HINT, ClassRun, ClassRunError
from .sets import SetChanged, SetLocked, SetStore, check_text, set_yaml
from . import filedialog, layout, powerpoint, runs, samples, setmoves, setpaths, setsdir, support, trash, tunnelcodes
from .tunnelcfg import named_tunnel_info
from .tunnelzip import TunnelZip, TunnelZipError, differing, install, read_zip
from .settings import (
    AI_KEYS, ENV_PINGGY_TOKEN, ENV_PRESENTER_KEY, LANGUAGES, TUNNELS, Settings, env_too_open, env_value, key_problem,
    log, mask, parse_allowed, read_env, secret_values, write_env,
)

MAX_BODY = 120 * 1024 * 1024
MAX_PICTURE_BYTES = 20 * 1024 * 1024
SEARCH_LIMIT = 200  # the most sets (and folders) one search answers with
STATIC = Path(__file__).parent / "static"
SAFE_METHODS = ("GET", "HEAD")
RUN_FOLDER = re.compile(r"^\d{8}-\d{6}")  # the engine names each run folder %Y%m%d-%H%M%S (maybe with "-2"…)
REPORT_SUFFIXES = (".pdf", ".html", ".zip", ".csv")  # never a program: the system would run it

ERROR_CODES = (
    "forbidden", "too_large", "bad_request", "not_found",
    "set_not_found", "set_locked", "import_refused", "bad_picture",
    "outside_data", "open_failed",
    "ai_checking", "no_ai", "busy", "attachments_need_claude", "bad_attachment", "no_proposal", "unsupported",
    "needs_pdf", "too_many_pages",
    "proposal_error",
    "class_running", "set_has_errors", "no_public_url", "nothing_to_reconnect", "no_pending_report", "no_class",
    "report_busy", "no_run", "trash_failed", "download_busy", "no_samples", "internal",
    "dialog_open", "no_file_dialog", "no_tunnel_config", "tunnel_config_bad", "port_busy", "bad_key", "bad_tunnel_zip", "cant_write_cloudflared", "nothing_to_replace",
    "sets_dir_bad", "sets_dir_busy", "sets_dir_missing", "set_changed", "name_refused", "set_unreadable",
    "not_windows", "network", "not_xml", "wrong_id", "wrong_source", "cant_write",
    "token_invalid", "token_missing", "tunnel_not_allowed", "cloudflared_missing",
)

# The console's API contract for agents (docs/for-ai-agents.md). Raised only when a documented request or answer
# changes in a way that breaks an agent (a field removed or renamed, a meaning changed); new fields don't count.
API_VERSION = 1

# The AI settings form's fields, and the .env keys they are kept under.
ENV_FIELDS = {"base_url": ENV_BASE_URL, "api_key": ENV_API_KEY, "model": ENV_MODEL,
              "sort_model": ENV_SORT_MODEL, "timeout": ENV_TIMEOUT, "reasoning_effort": ENV_REASONING}
assert set(ENV_FIELDS.values()) == set(AI_KEYS)


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str = "", **extra):
        super().__init__(detail)
        assert code in ERROR_CODES, code
        self.status, self.code, self.detail, self.extra = status, code, detail, extra


def _trash_reason(e: Exception) -> dict:
    """A trash failure the page can say in its own language (Windows: a drive without a Recycle Bin)."""
    return {"reason": "no_recycle_bin"} if trash.NO_RECYCLE_BIN in str(e) else {}


def _error(status: int, code: str, detail: str = "", **extra) -> JSONResponse:
    return JSONResponse({"error": code, "detail": detail, **extra}, status_code=status)


# ---- versions -------------------------------------------------------------------------------------------------

def core_version() -> str:
    try:
        return version("simple-ars")
    except PackageNotFoundError:
        return "unknown"


def version_at_least(have: str, need: str) -> bool:
    """Plain X.Y.Z comparison; anything after the numbers (a dev or pre-release) counts as older."""
    def parts(v: str):
        m = re.match(r"^(\d+(?:\.\d+)*)(.*)$", v.strip())
        if not m:
            return None
        nums = [int(x) for x in m.group(1).split(".")]
        return (nums + [0] * 3)[:3], bool(m.group(2))

    h, n = parts(have), parts(need)
    if h is None or n is None:
        return False
    if h[0] != n[0]:
        return h[0] > n[0]
    return not h[1] or n[1]


_COMMIT: list[str | None] = []


def git_commit() -> str | None:
    """The short git commit of the console's files when it runs from a clone (or from a copy that kept the commit
    in its folder name, as the Mac and Windows start scripts make: app/<version>-<commit>/); else None."""
    if _COMMIT:
        return _COMMIT[0]
    here = Path(__file__).resolve()
    found = None
    try:
        r = subprocess.run(["git", "rev-parse", "--show-toplevel", "--short", "HEAD"], cwd=here.parent,
                           capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
        lines = r.stdout.split("\n")
        # only this project's own clone (an installed copy may sit inside some other repository)
        if r.returncode == 0 and len(lines) >= 2 and re.fullmatch(r"[0-9a-f]{7,40}", lines[1].strip()) \
                and here.is_relative_to(Path(lines[0].strip()).resolve() / "console"):
            found = lines[1].strip()
    except (OSError, subprocess.SubprocessError):
        pass
    if found is None:
        for parent in here.parents:
            m = re.fullmatch(r"\d+\.\d+\.\d+[^-]*-([0-9a-f]{7,40})", parent.name)
            if m:
                found = m.group(1)
                break
    _COMMIT.append(found)
    return found


def _versions() -> dict:
    core = core_version()
    return {"version": __version__, "core_version": core, "core_ok": version_at_least(core, MIN_CORE_VERSION),
            "min_core_version": MIN_CORE_VERSION, "commit": git_commit()}


# ---- opening files with the system ------------------------------------------------------------------------------

def open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["xdg-open", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)


def _show_folder(argv: list[str] | str) -> None:
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def picture_media_type(raw: bytes) -> str:
    """The media type of a PNG, JPEG or GIF picture, from its first bytes (never from its name)."""
    found = sniff_picture(raw)
    return PICTURE_MEDIA_TYPES[found[0]] if found else "application/octet-stream"


HOSTED_MAX_BYTES = 20 * 1024 * 1024  # the largest file one JSON answer carries when the caller names no limit


def picture_json(raw: bytes, max_px: int | None = None) -> dict:
    """A picture as JSON, for a page whose app reaches the console only through JSON calls: {mime, data} with the
    data in base64. With max_px, a picture wider or taller than that is sent as a smaller still copy (a
    thumbnail; an animated GIF shows its first frame); the file itself is never changed."""
    if max_px:
        try:
            from PIL import Image
            with Image.open(io.BytesIO(raw)) as img:
                if max(img.size) > max_px:
                    img.seek(0)
                    small = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
                    small.thumbnail((max_px, max_px))
                    out = io.BytesIO()
                    if small.mode == "RGBA":
                        small.save(out, "PNG", optimize=True)
                        return {"mime": "image/png", "data": base64.b64encode(out.getvalue()).decode("ascii")}
                    small.save(out, "JPEG", quality=85)
                    return {"mime": "image/jpeg", "data": base64.b64encode(out.getvalue()).decode("ascii")}
        except Exception:  # a picture Pillow can't read is sent as it is
            pass
    return {"mime": picture_media_type(raw), "data": base64.b64encode(raw).decode("ascii")}


def file_json(name: str, mime: str, raw: bytes, max_bytes: int | None) -> dict:
    """A file to hand to the user as JSON: {filename, mime, data}; too_large when it is over the limit."""
    limit = max_bytes or HOSTED_MAX_BYTES
    if len(raw) > limit:
        size = f"{limit / (1024 * 1024):.3g} MB" if limit >= 1024 * 1024 else f"{max(1, round(limit / 1024))} KB"
        raise ApiError(413, "too_large", f"The file is {len(raw) / (1024 * 1024):.1f} MB; the limit here is {size}.",
                       reason="limit", vars={"size": size})
    return {"filename": name, "mime": mime, "data": base64.b64encode(raw).decode("ascii")}


def _inside(path: Path, folder: Path) -> bool:
    return path.resolve().is_relative_to(folder.resolve())


# ---- request bodies ---------------------------------------------------------------------------------------------

class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReplaceImportBody(_Body):
    token: str
    replace: StrictBool


class CreateBody(_Body):
    title: str
    language: Literal["en", "zh-TW", "bilingual"] = "bilingual"
    folder: str = ""


class StemBody(_Body):
    stem: str


class SaveBody(_Body):
    stem: str
    data: dict[str, Any]
    expected: str | None = None  # the "stamp" GET /api/sets/get gave; another stamp on disk answers set_changed


class RenameSetBody(_Body):
    stem: str
    name: str


class FolderCreateBody(_Body):
    parent: str = ""
    name: str


class FolderRenameBody(_Body):
    path: str
    name: str


class ItemsMoveBody(_Body):
    items: list[str]  # "set:<id>" and "folder:<path>"
    dest: str


class ItemsDeleteBody(_Body):
    items: list[str]


class OpenFolderBody(_Body):
    path: str = Field(max_length=1000)


class AcceptBody(_Body):
    folder: str = ""  # where a new set goes (a change proposal saves over its own set)


class CheckBody(_Body):
    stem: str
    data: dict[str, Any] | None = None


class PictureBody(_Body):
    stem: str
    name: str
    data: str


class ImportBody(_Body):
    filename: str
    data: str
    folder: str = ""


class RunReportBody(_Body):
    name: str


class RunFileBody(_Body):
    name: str
    what: Literal["report", "zip"]
    max_bytes: int | None = Field(default=None, ge=1)


class OpenBody(_Body):
    what: Literal["results", "report", "logs", "data"]
    path: str | None = None


class AttachmentBody(_Body):
    name: str
    mime: str
    data: str


class ProposeBody(_Body):
    mode: str
    prompt: str
    target: str | None = None
    attachments: list[AttachmentBody] = []


class ReviseBody(_Body):
    prompt: str
    attachments: list[AttachmentBody] = []


class SettingsBody(_Body):
    ui_language: Literal["en", "zh-TW"] | None = None
    ai: Literal["claude", "antigravity", "codex", "openai", "anthropic", "none"] | None = None  # None: choose by itself
    tunnel: Literal["quick", "named", "pinggy", "pinggy-pro", "public_url", "none"] | None = None
    public_url: str | None = None
    public_port: StrictInt | None = None
    presenter_key: str | None = None  # kept in .env (decision C20); "" for a random key each class
    pinggy_token: str | None = Field(default=None, max_length=2000)  # write-only, kept in .env; "" removes it
    engine_port: StrictInt | None = None
    update_check: StrictBool | None = None
    allow_cloudflared_download: StrictBool | None = None  # None: the default (yes, except in agent mode)


class SetsDirBody(_Body):
    path: str
    mode: Literal["move", "use"]


class SetsDirModeBody(_Body):
    mode: Literal["move", "use"]


class SamplesAddBody(_Body):
    language: Literal["en", "zh-TW"]




class AiEnvBody(_Body):
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    sort_model: str | None = None
    timeout: str | None = None
    reasoning_effort: str | None = None


# The literals above must stay the same as the settings module's lists and the detection order.
assert set(LANGUAGES) == {"en", "zh-TW"} and set(TUNNELS) == {"quick", "named", "pinggy", "pinggy-pro", "public_url",
                                                              "none"}
assert set(aidetect.ORDER) == {"claude", "antigravity", "codex", "openai", "anthropic"}
assert set(QUESTION_LANGUAGES) == {"en", "zh-TW", "bilingual"}


def _b64(text: str, limit: int) -> bytes:
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise ApiError(400, "bad_request", "the file data is not valid base64") from None
    if len(raw) > limit:
        raise ApiError(413, "too_large", f"larger than {limit // (1024 * 1024)} MB")
    return raw


def _plain(value):
    return asdict(value) if is_dataclass(value) else value


# ---- the guard on every request ---------------------------------------------------------------------------------

_EXTRA_HEADERS = [(b"x-frame-options", b"DENY"), (b"content-security-policy", b"frame-ancestors 'none'"),
                  (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff")]


class Guard:
    """Host check, `X-Console: 1` + JSON on every non-GET, body size limit, no cookies, no framing."""

    def __init__(self, app, port: int):
        self.app = app
        self.hosts = {f"127.0.0.1:{port}".encode(), f"localhost:{port}".encode()}

    @staticmethod
    def _refusal(scope, headers: dict, hosts: set) -> str | None:
        if headers.get(b"host", b"").lower() not in hosts:
            return "this console answers only to this computer's own address"
        if scope["method"] not in SAFE_METHODS:
            ctype = headers.get(b"content-type", b"").split(b";")[0].strip().lower()
            if headers.get(b"x-console") != b"1" or ctype != b"application/json":
                return "requests that change something must come from the console page"
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            return  # no websockets

        async def guarded_send(message):
            if message["type"] == "http.response.start":
                kept = [h for h in message.get("headers", []) if h[0].lower() != b"set-cookie"]
                message = {**message, "headers": kept + _EXTRA_HEADERS}
            await send(message)

        headers = dict(scope["headers"])
        refused = self._refusal(scope, headers, self.hosts)
        if refused:
            return await _error(403, "forbidden", refused)(scope, receive, guarded_send)
        if scope["method"] in SAFE_METHODS:
            return await self.app(scope, receive, guarded_send)

        too_large = _error(413, "too_large", "the request is too large")
        try:
            declared = int(headers.get(b"content-length", b"0") or 0)
        except ValueError:
            declared = 0
        if declared > MAX_BODY:
            return await too_large(scope, receive, guarded_send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return  # the browser went away
            chunks.append(message.get("body", b""))
            size += len(chunks[-1])
            if size > MAX_BODY:
                return await too_large(scope, receive, guarded_send)
            if not message.get("more_body"):
                break
        body = b"".join(chunks)
        given = False

        async def replay():
            nonlocal given
            if not given:
                given = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, guarded_send)


SETS_CACHE_SECONDS = 10.0  # how long /api/state may show the list of sets without reading the folder tree again
# POST routes that may change sets or folders: the list is read again after each (Console.forget_sets)
CHANGES_SETS = ("/api/sets/", "/api/folders/", "/api/items/", "/api/import", "/api/samples/add", "/api/ai/accept",
                "/api/sets_dir/set", "/api/sets_dir/default")
SETS_BUSY = "The question sets are busy (a folder change, or an AI proposal waiting). Try again in a moment."
LAYOUT_MARKER = "sets-layout"  # in the data folder: the sets were moved into the folder layout


# ---- the console ------------------------------------------------------------------------------------------------

class Console:
    """Everything the routes share. Background work reports through `state()`."""

    def __init__(self, data: Path, detect, classrun: ClassRun | None, proposals,
                 update_notice: Callable[[], str | None], samples_dir: Path | None = None,
                 agent_mode: bool | None = None, allowed_tunnels: list[str] | None = None):
        self.dialog_open = False
        self.pending_import: tuple[str, TunnelZip] | None = None
        self.data = Path(data)
        self.samples_dir = samples_dir
        self.samples_lock = threading.Lock()  # one sample import at a time
        self.detect = detect
        self.update_notice = update_notice
        if classrun is None:
            store = proposals.store if proposals is not None and hasattr(proposals, "store") else SetStore(data)
            classrun = ClassRun(self.data, store,
                                extra_path=lambda: [d for d in [cloudflared.cloudflared_dir(self.data)] if d])
        self.classrun = classrun
        self.store: SetStore = classrun.store
        self.settings = Settings.load(self.data)
        # A flag or environment value for this start wins over settings.json (decision C21).
        self.agent_override = agent_mode
        self.allowed_override = allowed_tunnels
        self.warnings: list[str] = []  # codes the state shows (in the console's language) until fixed
        self.refusal: str | None = None  # the tunnel code of the last class start the console refused itself
        self._settings_at_start()
        self.store.sets_dir = self.sets_dir()
        self.moving_sets = False  # the question sets folder is being changed
        # (when read, every (set id, title), every folder path) for state()
        self._sets_cache: tuple[float, list[tuple[str, str]], list[str]] | None = None
        self._sets_generation = 0  # forget_sets() counts up: a walk that started before is not kept
        self.sets_notice: list[str] = self._move_old_sets()  # shown once by state()
        self.own_proposals = proposals is None
        self.proposals = aiq.Proposals(self.store, None) if proposals is None else proposals
        self.lock = threading.RLock()
        self.tunnel_check = self.compute_tunnel_check()
        self.ai_state = "checking"
        self.ai_status: AiStatus | None = None
        self._detecting = False
        self.cf = {"state": "idle", "done": 0, "total": None, "error": None}
        self.report = {"state": "idle", "error": None}
        self.run_report = {"busy": None, "last": None}  # the Results tab's report job: one at a time with the above
        self.recovery = self.classrun.recover()
        self.check_ai()

    # -- settings, secrets, agent mode -------------------------------------------------------------------------

    def _settings_at_start(self) -> None:
        """Log what a seeded settings.json said that can't be used; move an old presenter key into .env; keep the
        chosen tunnel inside the allow-list. A seeded file is never replaced by defaults."""
        for note in self.settings.notes:
            log(self.data, "settings: " + note)
        if self.settings.had_presenter_key:  # decision C20: the key moves to .env, the field leaves settings.json
            if self.settings.legacy_presenter_key and not read_env(self.data).get(ENV_PRESENTER_KEY):
                write_env(self.data, {ENV_PRESENTER_KEY: self.settings.legacy_presenter_key})
            self.settings.save(self.data)
            log(self.data, "settings: the presenter key moved from settings.json to .env")
        if self.settings.had_pinggy_token:  # a token seeded into settings.json: to .env, never kept there
            token = self.settings.legacy_pinggy_token
            if token and not read_env(self.data).get(ENV_PINGGY_TOKEN):
                write_env(self.data, {ENV_PINGGY_TOKEN: token})
                log(self.data, "settings: the Pinggy token moved from settings.json to .env")
            elif token:
                log(self.data, "settings: the Pinggy token in settings.json was dropped; .env already has one")
            else:
                log(self.data, "settings: the Pinggy token in settings.json was dropped; it is not a valid token")
            self.settings.save(self.data)
        allowed = self.allowed()
        if allowed and self.settings.tunnel not in allowed:
            log(self.data, f"settings: tunnel {self.settings.tunnel} is not in the allowed tunnels "
                           f"({', '.join(allowed)}); {allowed[0]} is used")
            self.settings.tunnel = allowed[0]
            self.warnings.append("tunnel_not_allowed")
        if env_too_open(self.data):
            log(self.data, "settings: warning: .env can be read by other users of this computer; "
                           "make it owner-only (chmod 600 .env)")
        if self.agent_mode():
            log(self.data, "settings: agent mode (no downloads at start unless allowed, no update check)")

    def agent_mode(self) -> bool:
        return self.settings.agent_mode if self.agent_override is None else self.agent_override

    def allowed(self) -> list[str] | None:
        return self.settings.allowed_tunnels if self.allowed_override is None else self.allowed_override

    def download_allowed(self) -> bool:
        """May cloudflared be downloaded without being asked? Yes, except in agent mode, unless set."""
        wanted = self.settings.allow_cloudflared_download
        return (not self.agent_mode()) if wanted is None else wanted

    def refuse_tunnel(self, tunnel: str) -> None:
        allowed = self.allowed()
        if allowed and tunnel not in allowed:
            raise ApiError(400, "tunnel_not_allowed",
                           f"This console only allows these tunnels: {', '.join(allowed)}.", allowed=allowed,
                           reason="list", vars={"tunnels": ", ".join(allowed)})

    def language(self) -> str:
        return self.settings.ui_language or "en"

    def settings_view(self) -> dict:
        """The settings as the page and agents see them: settings.json's fields plus the presenter key (from .env
        or the environment; the Settings page shows it), never the Pinggy token."""
        return {**asdict(self.settings), "presenter_key": env_value(self.data, ENV_PRESENTER_KEY)}

    def tunnel_status(self) -> dict | None:
        """The last tunnel status code of the class, or of a start the console refused itself, with its message in
        the console's language."""
        code = (self.classrun.status().get("tunnel_status") or {}).get("code") or self.refusal
        return tunnelcodes.status(code, self.language())

    # -- AI ----------------------------------------------------------------------------------------------------

    def env(self) -> dict[str, str]:
        return {**os.environ, **read_env(self.data)}

    def check_ai(self) -> None:
        with self.lock:
            if self._detecting:
                return
            self._detecting, self.ai_state = True, "checking"
        threading.Thread(target=self._detect, daemon=True).start()

    def _detect(self) -> None:
        with self.lock:
            wanted = self.settings.ai
            only = wanted if self.agent_mode() and wanted else None  # agent mode: call no other AI service
        api = wanted if wanted in ("openai", "anthropic") else None
        try:
            kw = {"only": only} if only else {}
            status = asyncio.run(self.detect(self.env(), api=api, **kw))
        except Exception as e:  # detection must never take the console down
            status = AiStatus(details={"error": str(e)[:200]})
        with self.lock:
            self.ai_status, self.ai_state, self._detecting = status, "done", False
        log(self.data, f"ai: chosen {status.chosen}, available {', '.join(status.available) or 'none'}")
        for line in aidetect.describe(status):
            log(self.data, f"ai: {line}")

    def picked(self) -> str | None:
        with self.lock:
            if self.ai_state != "done" or self.ai_status is None:
                return None
            return aidetect.pick(self.ai_status, self.settings.ai)

    def _ai_block(self) -> dict:
        with self.lock:
            st = self.ai_status if self.ai_state == "done" else None
            return {"state": self.ai_state, "chosen": st.chosen if st else None,
                    "available": list(st.available) if st else [], "details": dict(st.details) if st else {},
                    "picked": aidetect.pick(st, self.settings.ai) if st else None, "wanted": self.settings.ai,
                    "missing": list(st.missing) if st else [], "api": st.api if st else None}

    def ready_proposals(self) -> None:
        """Proposals use the picked AI; refuse when there is none."""
        picked = self.picked()
        if picked is None:
            raise ApiError(409, "ai_checking", "the console is still looking for an AI")
        if picked == "none":
            raise ApiError(409, "no_ai", "AI question writing needs an AI on this computer")
        if self.own_proposals and self.proposals.status()["state"] != "working":
            env = self.env()
            self.proposals.call_ai = aiq.make_call_ai(AiStatus(chosen=picked), env=env)
            model = "sonnet" if picked == "claude" else (env.get(ENV_MODEL) or "").strip()
            self.proposals.ai_label = picked + (f" ({model})" if model else "")

    def compute_tunnel_check(self) -> dict:
        """What the chosen Cloudflare config file says: its address and port, or why it can't be used."""
        path = self.settings.tunnel_config
        if not path:
            return {"ok": False, "url": "", "port": None, "error": ""}
        try:
            info = named_tunnel_info(path)
        except Exception as e:  # a wrong file must never stop the console
            return {"ok": False, "url": "", "port": None, "error": str(e) or type(e).__name__}
        return {"ok": True, "url": info.url, "port": info.port, "error": ""}

    # -- background jobs ---------------------------------------------------------------------------------------

    def fetch_cloudflared_if_needed(self, after: Callable[[dict], None] | None = None,
                                    which=shutil.which) -> bool:
        """At start: when students join by Quick Tunnel and cloudflared is missing, fetch it in the background,
        the same way as the Download cloudflared button. False when nothing is needed. after(result) runs when
        the download ends; if it fails, the Class tab shows the button as before."""
        if self.settings.tunnel not in ("quick", "named") or cloudflared.find(self.data, which) is not None:
            return False
        if not self.download_allowed():
            log(self.data, "cloudflared: missing, and downloading it is not allowed (agent mode)")
            return False
        try:
            self.download_cloudflared(after)
        except ApiError:
            return False
        return True

    def download_cloudflared(self, after: Callable[[dict], None] | None = None) -> None:
        with self.lock:
            if self.cf["state"] == "downloading":
                raise ApiError(409, "download_busy", "cloudflared is already being downloaded")
            self.cf = {"state": "downloading", "done": 0, "total": None, "error": None}

        def progress(done, total):
            with self.lock:
                self.cf.update(done=done, total=total)

        def work():
            try:
                cloudflared.download(self.data, progress)
                result = {"state": "done", "error": None}
            except cloudflared.CloudflaredError as e:
                result = {"state": "error", "error": str(e)}
            except Exception as e:
                result = {"state": "error", "error": f"{e} {cloudflared.manual_hint()}"}
            with self.lock:
                self.cf.update(result)
            log(self.data, f"cloudflared: download {result['state']}")
            if after:
                after(result)

        threading.Thread(target=work, daemon=True).start()

    def make_report(self) -> None:
        with self.lock:
            if self.report["state"] == "working" or self.run_report["busy"]:
                raise ApiError(409, "report_busy", "the report is already being made")
            if not self.recovery or self.recovery.get("kind") != "report_pending":
                raise ApiError(409, "no_pending_report", "There is no report waiting to be made.")
            self.report = {"state": "working", "error": None}

        def work():
            try:
                self.classrun.make_pending_report()
                result = {"state": "done", "error": None}
            except Exception as e:
                result = {"state": "error", "error": str(e)}
            with self.lock:
                self.report = result
                self.recovery = self.classrun.recover()

        threading.Thread(target=work, daemon=False).start()

    def make_run_report(self, name: str) -> None:
        """Make the report (and zip) of any class in the results folder, in the background, with the AI chosen
        now. A class that did not stop is finished by the core's report tool first."""
        run = runs.find_run(self.data / "runs", name)
        if run is None:
            raise ApiError(404, "no_run", "There is no such class in the results folder.")
        if run["status"] == "running":
            raise ApiError(409, "class_running", "This class is still running. Stop it first.")
        with self.lock:
            if self.report["state"] == "working" or self.run_report["busy"]:
                raise ApiError(409, "report_busy", "the report is already being made")
            if self.classrun.status()["state"] == "stopping":  # the class that is stopping makes its own report
                raise ApiError(409, "report_busy", "the report is already being made")
            dirs = aidetect.extra_path(self.ai_status) if self.ai_status else []
            checking = self.ai_state != "done" or self.ai_status is None
            # as after Stop: the AI picked now ("none" when nothing works); while still looking, the one chosen in
            # Settings (None, automatic: no flag, the core's own default)
            ai = self.settings.ai if checking else aidetect.pick(self.ai_status, self.settings.ai)
            self.run_report = {"busy": name, "last": self.run_report["last"]}  # last: nothing above can fail now

        def work():
            try:
                res = self.classrun.make_run_report(Path(run["run_dir"]), ai, dirs)
                last = {"name": name, "ok": bool(res["report"]), "error": res["report_error"]}
                if res["report"]:  # the Class tab must not offer this same report again
                    self.classrun.forget_pending_for(Path(run["run_dir"]))
            except Exception as e:
                last = {"name": name, "ok": False, "error": str(e) or type(e).__name__}
            with self.lock:
                self.run_report = {"busy": None, "last": last}
                self.recovery = self.classrun.recover()

        threading.Thread(target=work, daemon=False).start()

    def delete_run(self, name: str) -> None:
        """Move a class's folder to the system's trash. Not while it runs or while a report is being made."""
        run = runs.find_run(self.data / "runs", name)
        if run is None:
            raise ApiError(404, "no_run", "There is no such class in the results folder.")
        if run["status"] == "running":
            raise ApiError(409, "class_running", "This class is still running. Stop it first.")
        with self.lock:
            if self.report["state"] == "working" or self.run_report["busy"] \
                    or self.classrun.status()["state"] == "stopping":
                raise ApiError(409, "report_busy", "the report is already being made")
            try:
                trash.move(Path(run["run_dir"]))
            except Exception as e:  # never fall back to deleting for good
                raise ApiError(500, "trash_failed", f"The class could not be moved to the trash: {e}",
                               **_trash_reason(e)) from None
            self.classrun.forget_pending_for(Path(run["run_dir"]))
            if self.run_report["last"] and self.run_report["last"]["name"] == name:
                self.run_report = {"busy": None, "last": None}
            self.recovery = self.classrun.recover()

    def runs_state(self) -> dict:
        with self.lock:
            job = {"busy": self.run_report["busy"], "last": self.run_report["last"]}
        return {"runs": runs.list_runs(self.data / "runs"), "trash": trash.kind(), **job}

    def stop_class(self) -> None:
        if self.classrun.status()["state"] not in BUSY:
            raise ApiError(409, "no_class", "No class is running.")
        threading.Thread(target=self.classrun.stop, daemon=False).start()

    # -- the question sets folder ------------------------------------------------------------------------------

    def sets_dir(self) -> Path:
        """The question sets folder: the one chosen in Settings, else `<data>/sets`."""
        return Path(self.settings.sets_dir) if self.settings.sets_dir else self.data / "sets"

    def refuse_while_moving(self) -> None:
        """Every route that changes a set or the folder answers `sets_dir_busy` while the folder is changed."""
        if self.moving_sets:
            raise ApiError(409, "sets_dir_busy", SETS_BUSY)

    def need_sets_dir(self) -> None:
        """Before a new set is written: the default folder is made when missing; a chosen folder never is (it may
        be a drive that is not connected), it answers `sets_dir_missing`."""
        if not self.store.available():
            if self.settings.sets_dir:
                raise ApiError(409, "sets_dir_missing", "The question sets folder is not there any more.")
            self.store.sets_dir.mkdir(parents=True, exist_ok=True)

    def change_sets_dir(self, target: Path, mode: str, default: bool = False) -> dict:
        """Make `target` the question sets folder; with mode "move", move everything there first. `default`:
        target is `<data>/sets`, the one folder inside the data folder that may be chosen."""
        with self.lock:
            if self.classrun.status()["state"] in BUSY:
                raise ApiError(409, "class_running", "The question sets folder can't change while a class runs.")
            waiting = self.proposals.status()
            if waiting.get("state") != "idle" and waiting.get("target"):
                raise ApiError(409, "sets_dir_busy", SETS_BUSY)
            self.refuse_while_moving()
            current = self.sets_dir()
            refused = setsdir.problem(current, target, self.data, self.data / "sets" if default else None)
            if refused:
                raise ApiError(400, "sets_dir_bad", refused)
            self.moving_sets = True
        try:
            moved, left = setsdir.move_all(current, target) if mode == "move" and current.is_dir() else (0, [])
            with self.lock:
                default = self.data / "sets"
                same_as_default = target.resolve() == default.resolve()
                self.settings.sets_dir = "" if same_as_default else str(target)
                self.settings.open_folder = ""
                self.settings.save(self.data)
                self.store.sets_dir = self.sets_dir()
        finally:
            with self.lock:
                self.moving_sets = False
            self.forget_sets()
        log(self.data, f"sets: question sets folder changed ({mode}): moved {moved}, left {len(left)}")
        for line in left:
            log(self.data, "sets: " + line)
        return {"ok": True, "moved": moved, "left": left}

    def _move_old_sets(self) -> list[str]:
        """Sets of earlier versions (`sets/<stem>/<stem>.yaml`) move once into the folder layout; the marker
        file keeps a teacher's later folder `quiz/quiz.yaml` where it is."""
        marker = self.data / LAYOUT_MARKER
        default = self.data / "sets"
        if marker.exists() or self.store.sets_dir.resolve() != default.resolve():
            return []
        problems = layout.migrate_old_layout(default, self.data / "backups")
        for p in problems:
            log(self.data, "sets: " + p)
        try:
            marker.write_text("2\n", encoding="utf-8")
        except OSError:
            pass  # tried again next start; only sets still in the old layout move then
        return problems

    # -- state -------------------------------------------------------------------------------------------------

    def forget_sets(self) -> None:
        """The list of sets is read again at the next state(): after anything that changes sets or folders."""
        with self.lock:
            self._sets_generation += 1
            self._sets_cache = None

    def set_ids(self) -> list[tuple[str, str]]:
        """Every set id with its title for state(), read from the folder tree at most every SETS_CACHE_SECONDS (a synced folder
        can be slow to list), and not at all while a class runs once it was read."""
        return self._tree()[0]

    def _tree(self) -> tuple[list[tuple[str, str]], list[str]]:
        """(every (set id, title), every folder path), cached as set_ids() says."""
        now = time.monotonic()
        with self.lock:
            cached, generation = self._sets_cache, self._sets_generation
        if cached is not None and (now - cached[0] < SETS_CACHE_SECONDS
                                   or self.classrun.status()["state"] in BUSY):
            return cached[1], cached[2]
        stems, folders = self.store.tree()
        ids = [(sid, self.store.title(sid)) for sid in stems]  # a file is read only when changed
        with self.lock:
            if generation == self._sets_generation:
                self._sets_cache = (now, ids, folders)
        return ids, folders

    def state(self) -> dict:
        ids, folders = self._tree()
        sets = [{"stem": sid, "title": title, "name": setpaths.split_id(sid)[1], "folder": setpaths.split_id(sid)[0],
                 "locked": self.store.locked(sid)} for sid, title in ids]
        proposal = {k: _plain(v) for k, v in self.proposals.status().items()}
        env = read_env(self.data)
        ai_env = {field: env.get(key, "") for field, key in ENV_FIELDS.items() if field != "api_key"}
        ai_env["key_set"] = bool(env.get(ENV_API_KEY))
        with self.lock:
            settings = self.settings_view()
            cf = {**self.cf, "found": cloudflared.find(self.data) is not None, "download_allowed": self.download_allowed()}
            report = dict(self.report)
            recovery = self.recovery
            tunnel_check = dict(self.tunnel_check)
            sets_notice, self.sets_notice = self.sets_notice, []
            sets_dir = {"path": str(self.sets_dir()), "available": self.store.available(),
                        "default": not self.settings.sets_dir}
            welcome = {"ask_language": self.settings.ui_language is None,
                       "ask_samples": self.samples_dir is not None and not sets}
            lang = self.language()
            warnings = list(self.warnings) + (["env_readable"] if env_too_open(self.data) else [])
            agent = {"agent_mode": self.agent_mode(), "allowed_tunnels": self.allowed()}
        klass = self.classrun.status()
        tunnel_status = self.tunnel_status()
        klass["tunnel_status"] = tunnel_status if klass.get("tunnel_status") else None
        return {"api_version": API_VERSION, "welcome": welcome, "sets": sets, "class": klass, "ai": self._ai_block(),
                "proposal": proposal, "settings": settings, "ai_env": ai_env, "update": self.update_notice(),
                "recovery": recovery, "cloudflared": cf, "report": report, "versions": _versions(),
                "tunnel_check": tunnel_check, "trash": trash.kind(), "sets_notice": sets_notice, "sets_dir": sets_dir,
                "folders": _tree_mark(folders), "public_url": klass.get("public_url"),
                "url_generation": self.classrun.url_generation, "tunnel_status": tunnel_status,
                "pinggy_token_set": bool(env_value(self.data, ENV_PINGGY_TOKEN)),
                "presenter_key_set": bool(settings["presenter_key"]), **agent,
                "warnings": [{"code": w, "message": tunnelcodes.message(w, lang)} for w in warnings]}


def _tree_mark(folders: list[str]) -> str:
    """A short mark of every folder path in state(): the page reads the open folder again when it changes (a folder
    added or removed outside the console, even an empty one)."""
    return hashlib.sha1("\n".join(folders).encode("utf-8")).hexdigest()[:12]


# ---- the app ----------------------------------------------------------------------------------------------------

def _set_call(fn, *args, **kwargs):
    """Run a call that changes a set, answering `set_locked` while a class uses it. Whether the set exists is
    checked before (`_need`), so any other error is a real fault and answers `internal`."""
    try:
        return fn(*args, **kwargs)
    except SetLocked:
        raise ApiError(409, "set_locked", "This set is in use by the running class.") from None


def _attachments(items: list[AttachmentBody]) -> list[aiq.Attachment]:
    return [aiq.Attachment(a.name, a.mime, _b64(a.data, aiq.MAX_ATTACHMENT_BYTES)) for a in items]


_DEFAULT = object()


def create_app(data: Path, *, detect=aidetect.detect, classrun: ClassRun | None = None, proposals=None,
               update_notice: Callable[[], str | None] = lambda: None, port: int = 8300,
               samples_dir: Path | None | object = _DEFAULT, choose_file=filedialog.choose_file,
               choose_folder=filedialog.choose_folder, open_runner=None, agent_mode: bool | None = None,
               allowed_tunnels: list[str] | None = None) -> FastAPI:
    data = Path(data)
    if samples_dir is _DEFAULT:
        samples_dir = samples.default_dir()
    con = Console(data, detect, classrun, proposals, update_notice, samples_dir, agent_mode=agent_mode,
                  allowed_tunnels=allowed_tunnels)
    if isinstance(con.proposals, aiq.Proposals) and con.proposals.log is None:
        con.proposals.log = lambda msg: log(data, msg)
    api = FastAPI(title="simple-ars-console", docs_url=None, redoc_url=None, openapi_url=None)
    api.state.console = con

    @api.exception_handler(ApiError)
    async def _api_error(request: Request, e: ApiError):
        return _error(e.status, e.code, e.detail, **e.extra)

    @api.exception_handler(ClassRunError)
    async def _class_error(request: Request, e: ClassRunError):
        return _error(409, e.code, str(e), **e.extra)

    @api.exception_handler(aiq.ProposalError)
    async def _proposal_error(request: Request, e: aiq.ProposalError):
        code = "proposal_error" if e.code == "error" else e.code
        return _error(409, code, str(e))

    @api.exception_handler(Exception)
    async def _internal(request: Request, e: Exception):
        secrets = secret_values(data)
        log(data, f"error in {request.method} {request.url.path}:\n"
                  + "".join(traceback.format_exception(e)).rstrip())
        return _error(500, "internal", mask(f"{type(e).__name__}: {e}", secrets)[:300])

    @api.exception_handler(RequestValidationError)
    async def _bad_request(request: Request, e: RequestValidationError):
        problems = "; ".join(f"{'.'.join(str(x) for x in err['loc'][1:])}: {err['msg']}" for err in e.errors())
        return _error(400, "bad_request", problems[:500])

    @api.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, e: StarletteHTTPException):
        if e.status_code == 404:
            return _error(404, "not_found", "no such page")
        return _error(e.status_code, "bad_request", str(e.detail))

    # -- versions, state, look ----------------------------------------------------------------------------------

    @api.get("/api/healthz")
    def healthz():
        v = _versions()
        return {"ok": True, "app": "simple-ars-console", "version": v["version"], "core_version": v["core_version"],
                "core_ok": v["core_ok"]}

    @api.get("/api/state")
    def state():
        return con.state()

    # -- settings ----------------------------------------------------------------------------------------------

    @api.post("/api/settings")
    def save_settings(body: SettingsBody):
        given = body.model_fields_set
        if "tunnel" in given and body.tunnel is None:
            raise ApiError(400, "bad_request", "tunnel: choose " + ", ".join(TUNNELS))
        if "update_check" in given and body.update_check is None:
            raise ApiError(400, "bad_request", "update_check: true or false")
        if body.public_url is not None and len(body.public_url) > 500:
            raise ApiError(400, "bad_request", "public_url: too long")
        if "public_port" in given and (body.public_port is None or not 1024 <= body.public_port <= 65535):
            raise ApiError(400, "bad_request", "public_port: a number from 1024 to 65535")
        if "engine_port" in given and (body.engine_port is None or not 1024 <= body.engine_port <= 65535):
            raise ApiError(400, "bad_request", "engine_port: a number from 1024 to 65535")
        if "presenter_key" in given:
            if body.presenter_key is None:
                raise ApiError(400, "bad_request", "presenter_key: text, or empty for a new key each class")
            why = key_problem(body.presenter_key)
            if why:
                raise ApiError(400, "bad_key", "the presenter key needs 4 to 200 characters and no spaces", reason=why)
        token = None
        if "pinggy_token" in given:
            if body.pinggy_token is None:
                raise ApiError(400, "bad_request", "pinggy_token: text, or empty to remove it")
            token = _pinggy_token(body.pinggy_token)
        if "tunnel" in given:
            con.refuse_tunnel(body.tunnel)
        secrets_given = {"presenter_key": ENV_PRESENTER_KEY, "pinggy_token": ENV_PINGGY_TOKEN}
        with con.lock:
            changes = {}
            if "presenter_key" in given:
                changes[ENV_PRESENTER_KEY] = body.presenter_key
            if "pinggy_token" in given:
                changes[ENV_PINGGY_TOKEN] = token
            if changes:
                write_env(data, changes)
            for name in given - set(secrets_given):
                value = getattr(body, name)
                setattr(con.settings, name, "" if name == "public_url" and value is None else value)
            if given - set(secrets_given):
                con.settings.save(data)
            if "tunnel" in given and con.settings.tunnel in (con.allowed() or TUNNELS):
                if "tunnel_not_allowed" in con.warnings:
                    con.warnings.remove("tunnel_not_allowed")
            if con.settings.tunnel != "named":
                con.pending_import = None  # a waiting Replace question belongs to the named tunnel choice
            shown = [f"{n}={getattr(con.settings, n)}"
                     if n in ("tunnel", "ai", "update_check", "ui_language", "engine_port", "allow_cloudflared_download")
                     else n + (" (value not logged)" if n in secrets_given else "") for n in sorted(given)]
            log(data, "settings: changed " + ", ".join(shown))
            return {**con.settings_view(), "pinggy_token_set": bool(env_value(data, ENV_PINGGY_TOKEN)),
                    "presenter_key_set": bool(env_value(data, ENV_PRESENTER_KEY))}

    @api.post("/api/settings/tunnel-config/choose")
    def choose_tunnel_config(body: _Body):
        con.refuse_tunnel("named")
        with con.lock:
            if con.dialog_open:
                raise ApiError(409, "dialog_open", "A file dialog is already open.")
            con.dialog_open = True
        try:
            try:
                path = choose_file("Choose the Cloudflare tunnel config file", filedialog.default_start())
            except filedialog.NoDialog as e:
                raise ApiError(409, "no_file_dialog", str(e)) from None
        finally:
            with con.lock:
                con.dialog_open = False
        if path is None:
            return {"chosen": False}
        with con.lock:
            con.settings.tunnel_config = path
            con.settings.tunnel = "named"
            con.settings.save(data)
            con.tunnel_check = con.compute_tunnel_check()
            log(data, f"settings: changed tunnel=named, tunnel_config={Path(path).name}")
            return {"chosen": True, "path": path, "check": dict(con.tunnel_check)}

    def _installed(z: TunnelZip, replaced: bool):
        """Put the zip's two files in ~/.cloudflared and choose the config. Caller holds con.lock."""
        try:
            yml = install(z, Path.home() / ".cloudflared")
        except TunnelZipError as e:
            raise ApiError(400, "cant_write_cloudflared", str(e), reason=e.reason, vars=e.vars) from None
        con.settings.tunnel_config = str(yml)
        con.settings.tunnel = "named"
        con.settings.save(data)
        con.tunnel_check = con.compute_tunnel_check()
        log(data, f"settings: imported tunnel {z.yml_name}" + (", replaced" if replaced else ""))
        return {"imported": True, "path": str(yml), "check": dict(con.tunnel_check)}

    @api.post("/api/settings/tunnel-config/import")
    def import_tunnel_zip(body: _Body):
        con.refuse_tunnel("named")
        with con.lock:
            if con.dialog_open:
                raise ApiError(409, "dialog_open", "A file dialog is already open.")
            con.dialog_open = True
            con.pending_import = None
        try:
            try:
                path = choose_file("Choose the tunnel file (.zip)", filedialog.default_zip_start(), "zip")
            except filedialog.NoDialog as e:
                raise ApiError(409, "no_file_dialog", str(e)) from None
        finally:
            with con.lock:
                con.dialog_open = False
        if path is None:
            return {"chosen": False}
        try:
            z = read_zip(Path(path))
        except TunnelZipError as e:
            raise ApiError(400, "bad_tunnel_zip", str(e), reason=e.reason, vars=e.vars) from None
        with con.lock:
            dest = Path.home() / ".cloudflared"
            clash = differing(z, dest)
            if clash:
                token = secrets.token_urlsafe(16)
                con.pending_import = (token, z)
                return {"replace": clash, "token": token}
            return _installed(z, False)

    @api.post("/api/settings/tunnel-config/import/replace")
    def import_tunnel_zip_replace(body: ReplaceImportBody):
        with con.lock:
            pending = con.pending_import
            if pending is None or not hmac.compare_digest(pending[0].encode(), body.token.encode()):
                raise ApiError(409, "nothing_to_replace", "There is no tunnel file waiting to be replaced.")
            con.pending_import = None
            if not body.replace:
                return {"imported": False}
            return _installed(pending[1], True)

    @api.post("/api/sets_dir/choose")
    def choose_sets_dir(body: _Body):
        """The system folder dialog only; nothing changes until /api/sets_dir/set."""
        with con.lock:
            if con.dialog_open:
                raise ApiError(409, "dialog_open", "A file dialog is already open.")
            con.dialog_open = True
            current = con.sets_dir()
        try:
            try:
                path = choose_folder("Choose the question sets folder", current if current.is_dir() else None)
            except filedialog.NoDialog as e:
                raise ApiError(409, "no_file_dialog", str(e)) from None
        finally:
            with con.lock:
                con.dialog_open = False
        return {"chosen": True, "path": path} if path else {"chosen": False}

    @api.post("/api/sets_dir/set")
    def set_sets_dir(body: SetsDirBody):
        return con.change_sets_dir(Path(body.path), body.mode)

    @api.post("/api/sets_dir/default")
    def default_sets_dir(body: SetsDirModeBody):
        default = data / "sets"
        default.mkdir(parents=True, exist_ok=True)  # only the console's own folder is ever made again
        return con.change_sets_dir(default, body.mode, default=True)

    @api.post("/api/sets_dir/open")
    def open_sets_dir(body: _Body):
        folder = con.sets_dir()
        if not folder.is_dir():
            raise ApiError(409, "sets_dir_missing", "The question sets folder is not there any more.")
        try:
            (open_runner or _show_folder)(setsdir.folder_command(folder.resolve()))
        except OSError as e:
            raise ApiError(500, "open_failed", str(e)) from None
        return {"ok": True}

    @api.post("/api/samples/add")
    def add_samples(body: SamplesAddBody):
        con.refuse_while_moving()
        if con.samples_dir is None:
            raise ApiError(409, "no_samples", "The sample sets were not found.")
        con.need_sets_dir()
        with con.samples_lock:
            result = samples.add(con.store, con.samples_dir, body.language)
        note = f"sets: added {len(result.added)} samples ({body.language})"
        if result.failed:
            note += "; could not add: " + ", ".join(result.failed)
        log(data, note)
        return asdict(result)

    @api.post("/api/settings/ai-env")
    def save_ai_env(body: AiEnvBody):
        changes = {ENV_FIELDS[name]: (getattr(body, name) or "").strip() for name in body.model_fields_set}
        try:
            write_env(data, changes)
        except ValueError as e:
            raise ApiError(400, "bad_request", str(e).replace(changes.get(ENV_API_KEY) or "\0", "***")) from None
        values = read_env(data)
        log(data, "settings: AI settings changed: " + ", ".join(sorted(body.model_fields_set)) + " (values not logged)")
        return {"ok": True, "key_set": bool(values.get(ENV_API_KEY))}

    # -- PowerPoint (Settings › PowerPoint) --------------------------------------------------------------------

    pp_lock = threading.Lock()  # one Add or Remove at a time

    def _powerpoint_state() -> dict:
        plat = powerpoint.platform_name()
        if plat != "windows":
            return {"platform": plat, "added": None, "running": False}
        try:
            added = powerpoint.status(powerpoint.Registry())
        except OSError as e:  # the registry key cannot be read (for example no permission)
            log(data, f"powerpoint: cannot read the registry: {e}")
            added = None
        return {"platform": plat, "added": added, "running": powerpoint.powerpoint_running()}

    def _windows_only() -> None:
        if powerpoint.platform_name() != "windows":
            raise ApiError(409, "not_windows", "PowerPoint add-ins are added by the console on Windows only.")

    @api.get("/api/powerpoint")
    def powerpoint_state():
        return _powerpoint_state()

    @api.post("/api/powerpoint/add")
    def powerpoint_add(body: _Body):
        _windows_only()
        with pp_lock:
            try:
                powerpoint.add(data, powerpoint.Registry(), powerpoint.fetch_manifest)
            except powerpoint.PowerPointError as e:
                log(data, f"powerpoint: add failed: {e.code} {e.detail}".rstrip())
                raise ApiError(502, e.code, e.detail) from None
            log(data, "powerpoint: added the add-in")
            return _powerpoint_state()

    @api.post("/api/powerpoint/remove")
    def powerpoint_remove(body: _Body):
        _windows_only()
        with pp_lock:
            powerpoint.remove(data, powerpoint.Registry())
            log(data, "powerpoint: removed the add-in")
            return _powerpoint_state()

    # -- sets --------------------------------------------------------------------------------------------------

    @api.get("/api/folder")
    def folder_listing(path: str = ""):
        """One folder of the question sets folder: its subfolders, then its sets (only these files are read). The page
        now shows the folder as it is on disk, so the next state() reads the tree again too: otherwise a change made
        on disk within SETS_CACHE_SECONDS could leave state() unchanged and the page showing what is gone."""
        con.forget_sets()
        if not con.store.available() and not con.settings.sets_dir and not path:
            return {"path": "", "folders": [], "sets": []}  # the default folder is made with the first set
        listing = _found(con, con.store.listing, path)
        out = asdict(listing)
        for one in out["sets"]:
            one["locked"] = con.store.locked(one["stem"])
        for one in out["folders"]:
            one["locked"] = con.store.folder_locked(one["path"])
        out["tree"] = _tree_mark(con._tree()[1])  # the state's mark of the tree as read now: the page compares it
        return out

    @api.get("/api/folders")
    def all_folders():
        """Every folder path, "" (the question sets folder itself) first: the Move to… list."""
        if not con.store.available():
            return {"folders": [""]}
        return {"folders": con.store.folders()}

    @api.get("/api/sets/search")
    def search_sets(q: str = ""):
        """Sets and folders in every folder that have all the words of `q`: titles, file names, folder names and
        the sets' text. At most SEARCH_LIMIT of each; `more` says some were left out."""
        folders, found, more = con.store.search(q, SEARCH_LIMIT)
        out = {"query": q, "folders": [asdict(f) for f in folders], "sets": [asdict(s) for s in found], "more": more}
        for one in out["sets"]:
            one["locked"] = con.store.locked(one["stem"])
        for one in out["folders"]:
            one["locked"] = con.store.folder_locked(one["path"])
        return out

    @api.post("/api/sets/open_folder")
    def save_open_folder(body: OpenFolderBody):
        """The folder open in the Question sets tab, kept for the next visit."""
        with con.lock:
            if con.settings.open_folder != body.path:
                con.settings.open_folder = body.path
                con.settings.save(data)
        return {"ok": True}

    @api.get("/api/sets/get")
    def get_set(stem: str):
        _need(con, stem)
        path, sid, _ = con.store._locate(stem)
        try:
            loaded = con.store.get(sid)
            stamp, modified = con.store.stamp(sid), con.store.modified(sid)
        except OSError as e:
            raise ApiError(409, "set_unreadable", f"The question file {path.name} could not be read "
                                                  f"({e.strerror or e}). {OFFLINE_HINT}", reason="read") from None
        except (yaml.YAMLError, UnicodeDecodeError) as e:
            mark = getattr(e, "problem_mark", None)
            line = mark.line + 1 if mark is not None else None
            where = f" (line {line})" if line else ""
            raise ApiError(409, "set_unreadable", f"This file has a mistake{where}, so the editor can't open it. "
                                                  "Fix it in a text editor, or delete it.",
                           reason="mistake", line=line) from None
        return {"stem": sid, "data": loaded, "check": asdict(con.store.check(sid)),
                "locked": con.store.locked(sid), "stamp": stamp, "modified": modified}

    @api.get("/api/sets/picture")
    def get_picture(stem: str, path: str, as_: str | None = Query(None, alias="as"),
                    max_px: int | None = Query(None, ge=16, le=4096)):
        _need(con, stem)
        folder = con.store.yaml_path(stem).parent
        target = folder / path
        if (not _inside(target, folder) or not target.is_file()
                or target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".gif")):
            raise ApiError(404, "not_found", "no such picture")
        raw = target.read_bytes()
        if as_ == "json":
            return picture_json(raw, max_px)
        return Response(raw, media_type=picture_media_type(raw))

    @api.post("/api/sets/create")
    def create_set(body: CreateBody):
        con.refuse_while_moving()
        con.need_sets_dir()
        return {"stem": _found(con, con.store.create, body.title.strip() or "Untitled", body.language, body.folder)}

    @api.post("/api/sets/save")
    def save_set(body: SaveBody):
        con.refuse_while_moving()
        _need(con, body.stem)
        try:
            check = _set_call(con.store.save, body.stem, body.data, body.expected)
        except SetChanged:
            raise ApiError(409, "set_changed", "The file was changed on disk since it was opened.") from None
        return {"stem": con.store._locate(body.stem)[1], "check": asdict(check), "stamp": con.store.stamp(body.stem)}

    @api.post("/api/sets/duplicate")
    def duplicate_set(body: StemBody):
        con.refuse_while_moving()
        _need(con, body.stem)
        return {"stem": _set_call(con.store.duplicate, body.stem)}

    @api.post("/api/sets/delete")
    def delete_set(body: StemBody):
        con.refuse_while_moving()
        _need(con, body.stem)
        try:
            pictures = _set_call(con.store.delete, body.stem)
        except ApiError:
            raise
        except Exception as e:  # never fall back to deleting for good
            raise ApiError(500, "trash_failed", f"The set could not be moved to the trash: {e}",
                           **_trash_reason(e)) from None
        return {"ok": True, "pictures": bool(pictures)}

    @api.post("/api/sets/rename")
    def rename_set(body: RenameSetBody):
        con.refuse_while_moving()
        new = _named(_set_call, _found, con, setmoves.rename_set, con.store, body.stem, body.name)
        log(data, "sets: a set was renamed")
        return {"stem": new}

    @api.post("/api/folders/create")
    def create_folder(body: FolderCreateBody):
        con.refuse_while_moving()
        con.need_sets_dir()
        return {"path": _named(_found, con, setmoves.create_folder, con.store, body.parent, body.name)}

    @api.post("/api/folders/rename")
    def rename_folder(body: FolderRenameBody):
        con.refuse_while_moving()
        return {"path": _named(_set_call, _found, con, setmoves.rename_folder, con.store, body.path, body.name)}

    @api.post("/api/items/move")
    def move_items(body: ItemsMoveBody):
        con.refuse_while_moving()
        out = _found(con, setmoves.move, con.store, body.items, body.dest)
        log(data, f"sets: moved {len(out.done)} items, {len(out.refused)} refused")
        return _outcome(out)

    @api.post("/api/items/delete")
    def delete_items(body: ItemsDeleteBody):
        con.refuse_while_moving()
        out = setmoves.delete(con.store, body.items)
        log(data, f"sets: moved {len(out.done)} items to the trash, {len(out.refused)} refused")
        return {**_outcome(out), "pictures": out.pictures}

    @api.post("/api/sets/check")
    def check_set(body: CheckBody):
        _need(con, body.stem)
        if body.data is None:
            return asdict(con.store.check(body.stem))
        return asdict(check_text(set_yaml(body.data), con.store.yaml_path(body.stem).parent))

    @api.post("/api/sets/picture")
    def add_picture(body: PictureBody):
        con.refuse_while_moving()
        raw = _b64(body.data, MAX_PICTURE_BYTES)
        _need(con, body.stem)
        try:
            return {"path": _set_call(con.store.add_picture, body.stem, body.name, raw)}
        except ValueError as e:
            raise ApiError(400, "bad_picture", str(e)) from None

    # -- import and export -------------------------------------------------------------------------------------

    @api.post("/api/import")
    def import_set(body: ImportBody):
        con.refuse_while_moving()
        raw = _b64(body.data, MAX_BODY)
        con.need_sets_dir()
        try:
            result = _found(con, import_file, con.store, body.filename, raw, body.folder)
        except ImportRefused as e:
            raise ApiError(400, "import_refused", str(e)) from None
        log(data, "sets: imported a set")
        return {"stem": result.stem, "check": asdict(result.check), "had_comments": result.had_comments}

    @api.get("/api/export")
    def export(stem: str, as_: str | None = Query(None, alias="as"),
               max_bytes: int | None = Query(None, ge=1)):
        _need(con, stem)
        name, raw = export_set(con.store, stem)
        mime = "application/zip" if name.endswith(".zip") else "application/x-yaml"
        if as_ == "json":
            return file_json(name, mime, raw, max_bytes)
        return Response(raw, media_type=mime, headers={"Content-Disposition": _attachment(name)})

    # -- class -------------------------------------------------------------------------------------------------

    @api.post("/api/class/start")
    def class_start(body: StemBody):
        con.refuse_while_moving()
        _need(con, body.stem)
        picked = con.picked()
        if picked is None:
            raise ApiError(409, "ai_checking", "the console is still looking for an AI")
        with con.lock:
            tunnel = Settings(**asdict(con.settings))
            dirs = aidetect.extra_path(con.ai_status) if con.ai_status else []
            con.refusal = None
        _tunnel_ready(con, tunnel.tunnel)
        con.classrun.start(body.stem, ["--ai", picked], tunnel, ai_dirs=dirs)
        return {"ok": True}

    @api.post("/api/class/stop")
    def class_stop():
        con.stop_class()
        return {"ok": True}

    @api.post("/api/class/reconnect")
    def class_reconnect():
        con.classrun.reconnect()
        with con.lock:
            con.recovery = None
        return {"ok": True}

    @api.post("/api/report/make")
    def report_make():
        con.make_report()
        return {"ok": True}

    @api.get("/api/runs")
    def runs_list():
        return con.runs_state()

    @api.post("/api/runs/report")
    def runs_report(body: RunReportBody):
        con.make_run_report(body.name)
        return {"ok": True}

    @api.post("/api/runs/file")
    def runs_file(body: RunFileBody):
        """A class's report or its results zip (the CSV files) as JSON, to hand to the user: for a page whose
        app can't open files on this computer."""
        run = runs.find_run(data / "runs", body.name)
        if run is None:
            raise ApiError(404, "no_run", "There is no such class in the results folder.")
        folder = Path(run["run_dir"])
        if body.what == "report":
            report = Path(run["report"]) if run.get("report") else None
            if report is None or not report.is_file() or not _inside(report, folder):
                raise ApiError(404, "not_found", "This class has no report yet.")
            mime = "application/pdf" if report.suffix.lower() == ".pdf" else "text/html"
            return file_json(report.name, mime, report.read_bytes(), body.max_bytes)
        csvs = sorted(folder.glob("*.csv"))
        if not csvs:
            raise ApiError(404, "not_found", "This class has no results files yet.")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for csv in csvs:
                z.write(csv, csv.name)
        return file_json(f"results_{body.name}.zip", "application/zip", buf.getvalue(), body.max_bytes)

    @api.post("/api/runs/delete")
    def runs_delete(body: RunReportBody):
        con.delete_run(body.name)
        return {"ok": True}

    @api.post("/api/report/discard")
    def report_discard():
        con.classrun.discard_pending()
        with con.lock:
            con.recovery = con.classrun.recover()
        return {"ok": True}

    @api.post("/api/open")
    def open_(body: OpenBody):
        runs = data / "runs"
        if body.what in ("results", "report"):
            target = Path(body.path or "")
            real = target.resolve()
            if body.what == "results":  # a run folder the engine made, right inside runs/
                is_kind = real.is_dir() and real.parent == runs.resolve() and bool(RUN_FOLDER.match(real.name))
            else:
                is_kind = real.is_file() and real.suffix.lower() in REPORT_SUFFIXES
            if not body.path or not _inside(target, runs) or not is_kind:
                raise ApiError(400, "outside_data", "only files in the console's results folder can be opened")
        else:
            target = data / "logs" if body.what == "logs" else data
            target.mkdir(parents=True, exist_ok=True)
        try:
            open_path(target.resolve())
        except OSError as e:
            raise ApiError(500, "open_failed", str(e)) from None
        return {"ok": True}

    # -- support logs ------------------------------------------------------------------------------------------

    @api.post("/api/support/logs")
    def support_logs():
        with con.lock:
            st = con.ai_status if con.ai_state == "done" else None
            settings = Settings(**asdict(con.settings))
            named_host = urlparse(con.tunnel_check["url"]).hostname or ""
        about = support.about_text(
            data, console_version=__version__, core_version=core_version(), port=port, os_name=platform.platform(),
            python=sys.version.split()[0], ai_choice=settings.ai or (f"automatic ({st.chosen})" if st else "automatic"),
            ai_lines=aidetect.describe(st) if st else ["not checked yet"], tunnel=settings.tunnel,
            public_url=settings.public_url,
            tunnel_config=settings.tunnel_config, public_port=settings.public_port, named_host=named_host)
        target = support.make_zip(data, about, secrets=secret_values(data))
        log(data, f"support: made {target.name}")
        return {"name": target.name, "path": str(target)}

    # -- AI ----------------------------------------------------------------------------------------------------

    @api.post("/api/ai/check")
    def ai_check():
        con.check_ai()
        return {"ok": True}

    @api.post("/api/ai/propose")
    def ai_propose(body: ProposeBody):
        con.refuse_while_moving()
        attachments = _attachments(body.attachments)
        con.ready_proposals()
        if body.mode == "modify" and body.target:
            _need(con, body.target)
        _set_call(con.proposals.start, body.mode, body.prompt, target=body.target, attachments=attachments)
        return {"ok": True}

    @api.post("/api/ai/revise")
    def ai_revise(body: ReviseBody):
        attachments = _attachments(body.attachments)
        con.ready_proposals()
        con.proposals.revise(body.prompt, attachments=attachments)
        return {"ok": True}

    @api.get("/api/ai/proposal/picture")
    def ai_proposal_picture(path: str = "", as_: str | None = Query(None, alias="as"),
                            max_px: int | None = Query(None, ge=16, le=4096)):
        """A picture the current proposal would save on Accept, for its preview; nothing else."""
        raw = con.proposals.picture(path) if path else None
        if not raw:
            raise ApiError(404, "not_found", "no such picture")
        if as_ == "json":
            return picture_json(raw, max_px)
        return Response(raw, media_type=picture_media_type(raw))

    @api.post("/api/ai/accept")
    def ai_accept(body: AcceptBody):
        con.refuse_while_moving()
        if con.proposals.status().get("mode") != "modify":
            con.need_sets_dir()
        stem = _set_call(_found, con, con.proposals.accept, body.folder)
        log(data, "ai: proposal accepted")
        return {"stem": stem}

    @api.post("/api/ai/discard")
    def ai_discard():
        con.proposals.discard()
        return {"ok": True}

    # -- cloudflared -------------------------------------------------------------------------------------------

    @api.post("/api/cloudflared/download")
    def cloudflared_download():
        con.download_cloudflared()
        return {"ok": True}

    @api.get("/")
    @api.get("/index.html")
    def index(request: Request):
        # The page's language is in the HTML from the start: a browser that reads lang="en" on a page that
        # then turns Chinese offers to translate it. Same rule as the page itself: the saved choice, else
        # the browser's first language.
        lang = con.settings.ui_language or ("zh-TW" if request.headers.get("accept-language", "").strip().lower()
                                            .startswith("zh") else "en")
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        return Response(html.replace('<html lang="en">', f'<html lang="{lang}">', 1),
                        media_type="text/html; charset=utf-8")

    api.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    @api.middleware("http")
    async def _forget_sets_after_changes(request: Request, call_next):
        try:
            return await call_next(request)
        finally:
            if request.method == "POST" and request.url.path.startswith(CHANGES_SETS):
                con.forget_sets()

    api.add_middleware(Guard, port=port)
    return api


def _pinggy_token(raw: str) -> str:
    """The Pinggy Pro token from what was typed or pasted (the core's own clean-up and check): "" removes it."""
    if not raw.strip():
        return ""
    try:
        from simple_ars.pinggy import parse_token
        from simple_ars.tunnel import TunnelSetupError
    except ImportError:  # a core before Pinggy support
        raise ApiError(400, "token_invalid", "This simple-ars core has no Pinggy support; update simple-ars.",
                       reason="core") from None
    try:
        return parse_token(raw)
    except TunnelSetupError as e:  # the rule, never the input
        raise ApiError(400, "token_invalid", str(e), reason="rule") from None


def _tunnel_ready(con: Console, tunnel: str) -> None:
    """Refuse a class start that can't work, before an engine starts: a tunnel outside the allow-list, a Cloudflare
    tunnel without cloudflared, Pinggy Pro without a token. The code shows as the state's tunnel_status."""
    def refuse(code: str, detail: str) -> None:
        with con.lock:
            con.refusal = code
        log(con.data, f"class: not started: {code}")
        raise ApiError(409, code, detail, reason="tunnel")

    allowed = con.allowed()
    if allowed and tunnel not in allowed:
        refuse("tunnel_not_allowed", f"This console only allows these tunnels: {', '.join(allowed)}.")
    if tunnel in ("quick", "named") and cloudflared.find(con.data) is None:
        refuse("cloudflared_missing", tunnelcodes.message("cloudflared_missing", "en"))
    if tunnel == "pinggy-pro" and not env_value(con.data, ENV_PINGGY_TOKEN):
        refuse("token_missing", tunnelcodes.message("token_missing", "en"))


def _found(con: Console, fn, *args, **kwargs):
    """Run a call that names a set or folder; KeyError (no such set or folder) answers `not_found`, or
    `sets_dir_missing` when the question sets folder itself is gone."""
    try:
        return fn(*args, **kwargs)
    except KeyError:
        if not con.store.available():
            raise ApiError(409, "sets_dir_missing", "The question sets folder is not there any more.") from None
        raise ApiError(404, "not_found", "There is no such question set or folder.") from None


def _named(fn, *args, **kwargs):
    """Run a call that names a new file or folder: a refused name (ValueError with the reason) answers
    `name_refused`."""
    try:
        return fn(*args, **kwargs)
    except ValueError as e:
        raise ApiError(400, "name_refused", str(e)) from None


def _outcome(out: setmoves.Outcome) -> dict:
    return {"done": out.done, "refused": [{"item": item, "reason": reason} for item, reason in out.refused]}


def _attachment(name: str) -> str:
    """A Content-Disposition value for any file name: an ASCII stand-in plus the real name (RFC 6266)."""
    from urllib.parse import quote
    plain = re.sub(r'[^A-Za-z0-9._-]+', "_", name).strip("_") or "set"
    if plain.startswith("."):
        plain = "set" + plain
    return f'attachment; filename="{plain}"; filename*=UTF-8\'\'{quote(name, safe="")}'


def _exists(con: Console, stem: str) -> bool:
    try:
        return con.store.yaml_path(stem).is_file()
    except KeyError:
        return False


def _need(con: Console, stem: str) -> None:
    if not _exists(con, stem):
        raise ApiError(404, "set_not_found", "There is no such question set.")
