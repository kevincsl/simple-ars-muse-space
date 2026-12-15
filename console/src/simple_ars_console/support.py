"""The zip a teacher can send when something goes wrong: logs only, no secrets, no sets, no students' answers.

Only a short list of files goes in (never `.env`, sets, backups, `answers.csv`, `names.csv`, `sessions.csv`,
`ai_calls.jsonl`, `state.json` or reports). Every text file is masked again on the way in.
"""

import json
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from .settings import mask

CONSOLE_LOGS = 5   # newest run logs of the engine
EVENT_RUNS = 3     # newest run folders whose events go in
EVENT_LINES = 5000

# Events that never hold a student's text or name; the keys below are removed from them as well.
SAFE_EVENTS = {
    "run_started", "run_resumed", "run_stopped", "session_started", "session_ended", "reading_started",
    "voting_started", "voting_stopped", "round_recorded", "left_title_page", "back_to_title_page",
    "grouping_done", "grouping_failed", "sorting_done", "sorting_failed", "names_check_failed",
    "tunnel_status", "ai_check", "time_limit_tick_failed",
}
DROP_KEYS = {"results", "text", "term", "terms", "name", "names", "brief", "url", "device_id", "ip", "option"}


def clean_events(text: str) -> str:
    """events.jsonl without students' answers and names: only safe event types, minus risky fields."""
    out = []
    for line in text.splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if not isinstance(rec, dict) or rec.get("type") not in SAFE_EVENTS:
            continue
        rec = {k: v for k, v in rec.items() if k not in DROP_KEYS}
        if isinstance(rec.get("reason"), str):
            rec["reason"] = rec["reason"][:300]
        out.append(json.dumps(rec, ensure_ascii=False))
    return "\n".join(out[-EVENT_LINES:]) + ("\n" if out else "")


def about_text(data: Path, *, console_version: str, core_version: str, port: int, os_name: str, python: str,
               ai_choice: str, ai_lines: list[str], tunnel: str, public_url: str, tunnel_config: str = "",
               public_port: int = 8000, named_host: str = "") -> str:
    host = urlparse(public_url).hostname or "" if public_url else ""
    if tunnel == "named":
        tunnel_line = (f"Tunnel: named (config file: {Path(tunnel_config).name if tunnel_config else '-'}, "
                       f"host: {named_host or '-'})")
    elif tunnel == "public_url":
        tunnel_line = f"Tunnel: public_url (address host: {host or '-'}, port {public_port})"
    else:
        tunnel_line = f"Tunnel: {tunnel}"
    lines = [
        f"Made: {datetime.now().isoformat(timespec='seconds')}",
        f"Operating system: {os_name}",
        f"Python: {python}",
        f"Console: {console_version}",
        f"simple-ars (core): {core_version}",
        f"AI chosen: {ai_choice}",
        *[f"  {x}" for x in ai_lines],
        tunnel_line,
        f"Data folder: {data}",
        f"Console port: {port}",
    ]
    return "\n".join(lines) + "\n"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def make_zip(data: Path, about: str, secrets=()) -> Path:
    data = Path(data)
    folder = data / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    base = f"support-logs-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    target, n = folder / f"{base}.zip", 2
    while target.exists():
        target = folder / f"{base}-{n}.zip"
        n += 1
    members: list[tuple[str, str]] = [("about.txt", about)]
    for name in ("console.log", "console.log.1"):
        if (data / name).is_file():
            members.append((name, _read(data / name)))
    runs = data / "runs"
    run_logs = sorted(runs.glob("console-*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in run_logs[:CONSOLE_LOGS]:
        members.append((f"runs/{p.name}", _read(p)))
    folders = sorted((p for p in runs.iterdir() if p.is_dir() and (p / "events.jsonl").is_file()),
                     key=lambda p: p.name, reverse=True) if runs.is_dir() else []
    for p in folders[:EVENT_RUNS]:
        members.append((f"runs/{p.name}/events.jsonl", clean_events(_read(p / "events.jsonl"))))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in members:
            z.writestr(name, mask(text, secrets).encode("utf-8"))
    return target
