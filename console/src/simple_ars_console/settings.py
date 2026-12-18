"""Console settings (settings.json), AI settings (.env) and a log without secrets."""

import json
import os
import re
import tempfile
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from simple_ars.apirunners import (
    ENV_API_KEY, ENV_BASE_URL, ENV_MODEL, ENV_REASONING, ENV_SORT_MODEL, ENV_TIMEOUT,
)

ENV_KEYS = (ENV_BASE_URL, ENV_API_KEY, ENV_MODEL, ENV_SORT_MODEL, ENV_TIMEOUT, ENV_REASONING)
LANGUAGES = ("en", "zh-TW")
KEY_MIN, KEY_MAX = 4, 200  # the core's limits for SIMPLE_ARS_PRESENTER_KEY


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
TUNNELS = ("quick", "named", "public_url", "none")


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


@dataclass
class Settings:
    ui_language: str | None = None
    ai: str | None = None
    tunnel: str = "quick"
    public_url: str = ""
    tunnel_config: str = ""
    public_port: int = 8000
    presenter_key: str = ""  # "": a new random key for each class
    engine_port: int = 8000  # the engine's port for Quick Tunnel and Same Wi-Fi classes
    update_check: bool = True
    sets_dir: str = ""  # the question sets folder's full path; "" for <data>/sets
    open_folder: str = ""  # the folder last open in the Question sets tab

    @classmethod
    def load(cls, dir: Path) -> "Settings":
        try:
            data = json.loads((Path(dir) / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        s = cls()
        if data.get("ui_language") in LANGUAGES:
            s.ui_language = data["ui_language"]
        if isinstance(data.get("ai"), str) and data["ai"]:
            s.ai = data["ai"]
        if data.get("tunnel") in TUNNELS:
            s.tunnel = data["tunnel"]
        if isinstance(data.get("public_url"), str):
            s.public_url = data["public_url"]
        if isinstance(data.get("tunnel_config"), str):
            s.tunnel_config = data["tunnel_config"]
        port = data.get("public_port")
        if isinstance(port, int) and not isinstance(port, bool) and 1024 <= port <= 65535:
            s.public_port = port
        port = data.get("engine_port")
        if isinstance(port, int) and not isinstance(port, bool) and 1024 <= port <= 65535:
            s.engine_port = port
        if isinstance(data.get("presenter_key"), str) and key_problem(data["presenter_key"]) is None:
            s.presenter_key = data["presenter_key"]
        if isinstance(data.get("update_check"), bool):
            s.update_check = data["update_check"]
        if isinstance(data.get("sets_dir"), str) and (not data["sets_dir"] or Path(data["sets_dir"]).is_absolute()):
            s.sets_dir = data["sets_dir"]
        if isinstance(data.get("open_folder"), str):
            s.open_folder = data["open_folder"]
        return s

    def save(self, dir: Path) -> None:
        text = json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n"
        _atomic_write(Path(dir) / "settings.json", text)


def read_env(dir: Path) -> dict[str, str]:
    try:
        lines = (Path(dir) / ".env").read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    out = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if k in ENV_KEYS:
            out[k] = v
    return out


def write_env(dir: Path, values: dict[str, str]) -> None:
    lines = []
    for k in ENV_KEYS:
        v = values.get(k)
        if v is None:
            continue
        if "\n" in v or "\r" in v:
            raise ValueError(f"{k}: a value cannot contain a line break")
        lines.append(f"{k}={v}\n")
    _atomic_write(Path(dir) / ".env", "".join(lines), mode=0o600)


_QUERY_SECRET = re.compile(r"\b(key|code)=[^&\s\"']*", re.IGNORECASE)
_JSON_SECRET = re.compile(r'("[A-Za-z_]*(?:key|code)"\s*:\s*)"[^"]*"', re.IGNORECASE)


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
    secrets = [read_env(dir).get(ENV_API_KEY, "")]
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
