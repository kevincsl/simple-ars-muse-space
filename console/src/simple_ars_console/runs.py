"""The classes the engine ran: one folder per run in `<data>/runs/`, described by the core's `run_summary`."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from send2trash import send2trash

RUN_NAME = re.compile(r"\d{8}-\d{6}")  # the engine names each run folder %Y%m%d-%H%M%S


def status_of(summary: dict) -> str:
    """One word for the Results tab, in order of precedence."""
    if summary.get("running"):
        return "running"
    if not summary.get("answered"):
        return "no_answers"
    if not summary.get("stopped"):
        return "did_not_stop"
    if summary.get("report"):
        return "report_ready"
    return "no_report"


def _run_summary():
    """The core's run_summary, or None for a core too old to have it (the console still starts and says the
    core needs updating)."""
    try:
        from simple_ars.report import run_summary
    except ImportError:
        return None
    return run_summary


def find_run(runs_dir: Path, name: str) -> dict | None:
    """One run as list_runs() shows it, or None when `name` is not a run folder there (or the core is too old)."""
    run_summary = _run_summary()
    if run_summary is None or not isinstance(name, str) or not RUN_NAME.fullmatch(name):
        return None
    folder = Path(runs_dir) / name
    if not (folder / "state.json").is_file():
        return None
    try:
        summary = run_summary(folder)
    except Exception:  # a broken folder must never break the list
        return None
    return {**summary, "name": name, "status": status_of(summary)}


def list_runs(runs_dir: Path) -> list[dict]:
    """Every run folder in `runs_dir`, newest first; folders that are not runs, or can't be read, are left out."""
    runs_dir = Path(runs_dir)
    if _run_summary() is None or not runs_dir.is_dir():
        return []
    names = sorted((p.name for p in runs_dir.iterdir() if p.is_dir() and RUN_NAME.fullmatch(p.name)), reverse=True)
    return [run for run in (find_run(runs_dir, n) for n in names) if run is not None]


def trash_kind(platform: str = sys.platform) -> str:
    """What the system calls its trash, for the page's wording."""
    return "windows" if platform == "win32" else "mac" if platform == "darwin" else "other"


def trash_run(folder: Path) -> None:
    """Move a run folder to the system's trash (never deleted for good, so it can be put back from there)."""
    send2trash(str(folder))
