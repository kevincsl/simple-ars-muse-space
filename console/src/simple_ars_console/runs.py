"""The classes the engine ran: one folder per run in `<data>/runs/`, described by the core's `run_summary`."""

from __future__ import annotations

import re
from pathlib import Path

from simple_ars.report import run_summary

RUN_NAME = re.compile(r"^\d{8}-\d{6}$")  # the engine names each run folder %Y%m%d-%H%M%S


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


def find_run(runs_dir: Path, name: str) -> dict | None:
    """One run as list_runs() shows it, or None when `name` is not a run folder there."""
    if not isinstance(name, str) or not RUN_NAME.match(name):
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
    if not runs_dir.is_dir():
        return []
    names = sorted((p.name for p in runs_dir.iterdir() if p.is_dir() and RUN_NAME.match(p.name)), reverse=True)
    return [run for run in (find_run(runs_dir, n) for n in names) if run is not None]
