"""Console settings (settings.json), secrets (.env) and a log without secrets.

settings.json holds no secret: the AI settings, the Pinggy Pro token and the presenter key live only in
`<data>/.env` (owner-only, decision C20). A real environment variable set when the console starts wins over
`.env` for the Pinggy token and the presenter key, as the core's own `.env` reading does.
"""

import json
import os
import re
import sys
import subprocess
import stat
import tempfile
import threading
import unicodedata
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Mapping

from simple_ars.apirunners import (
    ENV_API_KEY, ENV_BASE_URL, ENV_MODEL, ENV_REASONING, ENV_SORT_MODEL, ENV_TIMEOUT,
)

ENV_PINGGY_TOKEN = "SIMPLE_ARS_PINGGY_TOKEN"  # the core's name (simple_ars.pinggy.TOKEN_ENV)
ENV_PRESENTER_KEY = "SIMPLE_ARS_PRESENTER_KEY"  # the core's name
AI_KEYS = (ENV_BASE_URL, ENV_API_KEY, ENV_MODEL, ENV_SORT_MODEL, ENV_TIMEOUT, ENV_REASONING)
SECRET_KEYS = (ENV_PINGGY_TOKEN, ENV_PRESENTER_KEY)
ENV_KEYS = AI_KEYS + SECRET_KEYS  # the .env keys the console reads and writes; other lines are kept as they are
SETTINGS_TOKEN_FIELDS = ("pinggy_token", ENV_PINGGY_TOKEN)  # a token seeded into settings.json: moved to .env
LANGUAGES = ("en", "zh-TW")
KEY_MIN, KEY_MAX = 4, 200  # the core's limits for SIMPLE_ARS_PRESENTER_KEY


def clean_token(raw) -> str:
    """A Pinggy token from settings.json, cleaned and checked with the core's own parse_token; "" when it is not
    text, fails the check, or the core has no Pinggy support."""
    if not isinstance(raw, str) or not raw.strip():
        return ""
    try:
        from simple_ars.pinggy import parse_token
        from simple_ars.tunnel import TunnelSetupError
    except ImportError:
        return ""
    try:
        return parse_token(raw)
    except TunnelSetupError:
        return ""


def key_problem(key: str) -> str | None:
    """Why this presenter key is refused ("" is fine: a random key for each class), or None."""
    if not key:
        return None
    if re.search(r"\s", key):
        return "no_spaces"
    if any(not 33 <= ord(c) <= 126 for c in key):  # a browser cannot send others in a header
        return "characters"
    if not KEY_MIN <= len(key) <= KEY_MAX:
        return "length"
    return None


# The menu order in Settings (design §3 of the Pinggy spec).
TUNNELS = ("quick", "named", "pinggy", "pinggy-pro", "public_url", "none")


def _atomic_write(path: Path, text: str, mode: int | None = None) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        if mode is not None and os.name != "nt":
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _port(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1024 <= value <= 65535


@dataclass
class Settings:
    ui_language: str | None = None
    ai: str | None = None
    tunnel: str = "quick"
    public_url: str = ""
    tunnel_config: str = ""
    public_port: int = 8000
    engine_port: int = 8000  # the engine's port for Quick Tunnel, Pinggy and Same Wi-Fi classes
    update_check: bool = True
    sets_dir: str = ""  # the question sets folder's full path; "" for <data>/sets
    open_folder: str = ""  # the folder last open in the Question sets tab
    agent_mode: bool = False  # an AI agent runs this console (decision C21): no downloads at start, no update check
    allow_cloudflared_download: bool | None = None  # None: yes, except in agent mode
    allowed_tunnels: list[str] | None = None  # None: every tunnel; else only these (set by an agent)

    @classmethod
    def load(cls, dir: Path) -> "Settings":
        """The saved settings. Missing or wrong fields take their defaults; unknown fields are kept (and written
        back by save()) and named in `notes`; an old `presenter_key` is in `legacy_presenter_key`, and a Pinggy
        token seeded as `pinggy_token` or `SIMPLE_ARS_PINGGY_TOKEN` (cleaned and checked) in `legacy_pinggy_token`,
        for the console to move into .env (decision C20). Neither is ever written back."""
        s = cls()
        path = Path(dir) / "settings.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return s
        except (OSError, ValueError) as e:
            s.notes.append(f"settings.json could not be read ({type(e).__name__}); the defaults are used")
            return s
        if not isinstance(data, dict):
            s.notes.append("settings.json is not a JSON object; the defaults are used")
            return s
        if data.get("ui_language") in LANGUAGES:
            s.ui_language = data["ui_language"]
        if isinstance(data.get("ai"), str) and data["ai"]:
            s.ai = data["ai"]
        if data.get("tunnel") in TUNNELS:
            s.tunnel = data["tunnel"]
        elif "tunnel" in data:
            s.notes.append(f"settings.json: tunnel {data['tunnel']!r} is not one of {', '.join(TUNNELS)}; "
                           f"{s.tunnel} is used")
        if isinstance(data.get("public_url"), str):
            s.public_url = data["public_url"]
        if isinstance(data.get("tunnel_config"), str):
            s.tunnel_config = data["tunnel_config"]
        if _port(data.get("public_port")):
            s.public_port = data["public_port"]
        if _port(data.get("engine_port")):
            s.engine_port = data["engine_port"]
        if isinstance(data.get("update_check"), bool):
            s.update_check = data["update_check"]
        if isinstance(data.get("sets_dir"), str) and (not data["sets_dir"] or Path(data["sets_dir"]).is_absolute()):
            s.sets_dir = data["sets_dir"]
        if isinstance(data.get("open_folder"), str):
            s.open_folder = data["open_folder"]
        if isinstance(data.get("agent_mode"), bool):
            s.agent_mode = data["agent_mode"]
        if isinstance(data.get("allow_cloudflared_download"), bool):
            s.allow_cloudflared_download = data["allow_cloudflared_download"]
        if "allowed_tunnels" in data and data["allowed_tunnels"] is not None:
            s.allowed_tunnels, note = parse_allowed(data["allowed_tunnels"], "settings.json: allowed_tunnels")
            if note:
                s.notes.append(note)
        if "presenter_key" in data:
            s.had_presenter_key = True
            key = data["presenter_key"]
            if isinstance(key, str) and key_problem(key) is None:
                s.legacy_presenter_key = key
        for name in SETTINGS_TOKEN_FIELDS:
            if name in data:
                s.had_pinggy_token = True
                s.legacy_pinggy_token = s.legacy_pinggy_token or clean_token(data[name])
        known = {f.name for f in fields(cls)} | {"presenter_key", *SETTINGS_TOKEN_FIELDS}
        s.extra = {k: v for k, v in data.items() if k not in known}
        if s.extra:
            s.notes.append("settings.json: unknown fields kept but not used: " + ", ".join(sorted(s.extra)))
        return s

    def __post_init__(self):
        # Not dataclass fields: never in asdict(), never copied by Settings(**asdict(...)).
        self.extra: dict = {}
        self.notes: list[str] = []
        self.had_presenter_key = False
        self.legacy_presenter_key = ""
        self.had_pinggy_token = False
        self.legacy_pinggy_token = ""

    def save(self, dir: Path) -> None:
        """Write settings.json; unknown fields read by load() stay, and no secret is ever written."""
        data = {**self.extra, **asdict(self)}
        for name in ("presenter_key", *SETTINGS_TOKEN_FIELDS):
            data.pop(name, None)
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        _atomic_write(Path(dir) / "settings.json", text)


def parse_allowed(value, where: str) -> tuple[list[str] | None, str | None]:
    """An allow-list from settings.json, a flag or the environment: a list (or comma-separated text) of tunnel
    names. Unknown names are dropped; a list with no known name means every tunnel (with a note)."""
    if isinstance(value, str):
        value = [v.strip() for v in value.split(",") if v.strip()]
    if not isinstance(value, list):
        return None, f"{where} must be a list of tunnel names; every tunnel is allowed"
    names = [v for v in value if isinstance(v, str)]
    kept = [t for t in TUNNELS if t in names]
    dropped = [str(v) for v in value if v not in TUNNELS]
    if not kept:
        return None, f"{where} names no known tunnel ({', '.join(TUNNELS)}); every tunnel is allowed"
    note = f"{where}: unknown names ignored: {', '.join(dropped)}" if dropped else None
    return kept, note


def _env_line(line: str) -> tuple[str, str] | None:
    """(key, value) of a `KEY=value` line of .env, read as the core's load_env_file reads it; None for others."""
    line = line.strip().lstrip("\ufeff")
    if not line or line.startswith("#") or "=" not in line:
        return None
    k, v = line.split("=", 1)
    k, v = k.strip().removeprefix("export ").strip(), v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    elif " #" in v:
        v = v.split(" #", 1)[0].rstrip()  # a comment after an unquoted value
    return k, v


def read_env(dir: Path) -> dict[str, str]:
    """The console's keys in <dir>/.env (the first line of a key counts, as for the core); empty values are left
    out."""
    try:
        lines = (Path(dir) / ".env").read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    out: dict[str, str] = {}
    for line in lines:
        kv = _env_line(line)
        if kv and kv[0] in ENV_KEYS and kv[0] not in out and kv[1]:
            out[kv[0]] = kv[1]
    return out


def value_problem(value: str) -> bool:
    """True for a value that can't be one .env line: any character str.splitlines() breaks at (both readers use
    it: \\n \\r \\x0b \\x0c \\x1c-\\x1e \\x85 \\u2028 \\u2029) or any other control character."""
    return len(value.splitlines()) > 1 or any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in value)


def env_line_value(value: str) -> str:
    """A value as written after `KEY=`, so that both readers give it back exactly: they strip spaces, one pair
    of matching outer quotes, and an unquoted value's ` #` comment. Such a value is wrapped in quotes, the other
    kind when it already starts and ends with double quotes; any other value is written as it is."""
    if (value[0] == value[-1] and value[0] in "\"'") or " #" in value or value != value.strip():
        q = "'" if value[0] == value[-1] == '"' else '"'
        return q + value + q
    return value


def write_env(dir: Path, changes: Mapping[str, str | None]) -> None:
    """Set (or, with None or "", remove) these console keys in <dir>/.env, owner-only. Every other line, and any
    key the console does not know (an agent may seed more SIMPLE_ARS_* settings), stays as it was. A value with a
    line break or a control character raises ValueError (naming the key, never the value); nothing is written."""
    changes = {k: v for k, v in changes.items() if k in ENV_KEYS}
    for k, v in changes.items():
        if v and value_problem(v):
            raise ValueError(f"{k}: a value cannot contain a line break or a control character")
    path = Path(dir) / ".env"
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        lines = []
    out, done = [], set()
    for line in lines:
        kv = _env_line(line)
        key = kv[0] if kv else None
        if key not in changes:
            out.append(line)
            continue
        if key not in done:  # the first line of a key is replaced in place; later copies go
            done.add(key)
            if changes[key]:
                out.append(f"{key}={env_line_value(changes[key])}")
    out += [f"{k}={env_line_value(v)}" for k, v in changes.items() if k not in done and v]
    _atomic_write(path, "".join(line + "\n" for line in out), mode=0o600)
    _owner_only_on_windows(path)


def _owner_only_on_windows(path: Path) -> None:
    """Windows ignores the 0600 mode: replace the inherited rights with the user's own, as the core does for its
    Pinggy files (a core without that helper leaves the folder's rights)."""
    if sys.platform != "win32":
        return
    try:
        from simple_ars.pinggy import owner_only
    except ImportError:
        return
    owner_only(path, run=subprocess.run, platform="win32")


def env_value(dir: Path, key: str, environ: Mapping[str, str] | None = None) -> str:
    """A secret's value: a real environment variable (not empty) wins over .env."""
    environ = os.environ if environ is None else environ
    return (environ.get(key) or "").strip() or read_env(dir).get(key, "")


def secret_values(dir: Path) -> list[str]:
    """Every secret value to hide in logs and support zips: from .env and the environment."""
    env = read_env(dir)
    found = [env.get(ENV_API_KEY, ""), *(env.get(k, "") for k in SECRET_KEYS),
             *((os.environ.get(k) or "").strip() for k in SECRET_KEYS)]
    return [s for s in dict.fromkeys(found) if s]


def env_too_open(dir: Path) -> bool:
    """macOS and Linux: .env can be read by its group or by others (it should be 0600)."""
    if os.name == "nt":
        return False
    try:
        mode = (Path(dir) / ".env").stat().st_mode
    except OSError:
        return False
    return bool(stat.S_IMODE(mode) & 0o077)


_QUERY_SECRET = re.compile(r"\b(key|code)=[^&\s\"']*", re.IGNORECASE)
_JSON_SECRET = re.compile(r'("[A-Za-z_]*(?:key|code|token)"\s*:\s*)"[^"]*"', re.IGNORECASE)


def mask(text: str, secrets=()) -> str:
    """Hide presenter keys, session codes and any given secret values."""
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    text = _JSON_SECRET.sub(lambda m: m.group(1) + '"***"', text)
    return _QUERY_SECRET.sub(lambda m: m.group(1) + "=***", text)


LOG_LIMIT = 2 * 1024 * 1024  # console.log passes this: it becomes console.log.1 and a new file starts
_log_lock = threading.Lock()


def log(dir: Path, msg: str) -> None:
    secrets = secret_values(dir)
    line = f"{datetime.now().isoformat(timespec='seconds')} {mask(msg, secrets)}\n"
    path = Path(dir) / "console.log"
    with _log_lock:
        try:
            if path.stat().st_size > LOG_LIMIT:
                os.replace(path, path.with_name("console.log.1"))
        except OSError:
            pass
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
