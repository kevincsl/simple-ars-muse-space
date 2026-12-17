"""Finish a run that did not stop: the computer shut down or simple-ars was killed before Ctrl-C.

Such a run has its state.json (rewritten after every change) but its live round never got its rows in
sessions.csv / answers.csv, and a named run has no up-to-date names.csv / scores.csv. Finishing does what
Ctrl-C would have done, from state.json alone: no server, tunnel, AI call or prompt.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .questions import QuestionFileError, load_questions, parse_questions
from .state import Engine
from .storage import RunLock, RunStorage, read_state


class FinishError(Exception):
    """The run can't be finished; the message is for the person who asked."""


def _events(run_dir: Path) -> list[dict]:
    out = []
    try:
        lines = (Path(run_dir) / "events.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue  # a power cut can leave half a line at the end
        if isinstance(rec, dict):
            out.append(rec)
    return out


def did_not_stop(run_dir: Path) -> bool:
    """state.json exists, and the run started or resumed after it last stopped (or never stopped)."""
    if not (Path(run_dir) / "state.json").is_file():
        return False
    for rec in reversed(_events(run_dir)):
        t = rec.get("type")
        if t == "run_stopped":
            return False
        if t in ("run_started", "run_resumed"):
            return True
    return False


def _load(run_dir: Path, state: dict):
    from .report import question_file_of

    path = question_file_of(run_dir, state)
    try:
        return load_questions(path)[0]
    except QuestionFileError as e:
        first = e.errors[0] if e.errors else "unknown error"
        try:  # e.g. the theme logo was moved away: the questions themselves are enough here
            return parse_questions(path.read_text(encoding="utf-8"))[0]
        except (QuestionFileError, OSError, UnicodeDecodeError):
            raise FinishError(f"This run did not stop, and its question file can't be read: {first}") from e


def questions_with_answers(run_dir: Path) -> int:
    path = Path(run_dir) / "sessions.csv"
    if not path.exists():
        return 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return len({r["question_id"] for r in rows if (r.get("total") or "0").isdigit() and int(r["total"]) > 0})


def finish_run(run_dir: Path) -> int:
    """Write what Ctrl-C would have written for a run that did not stop. Holds the run's lock (raises RunLocked
    if a simple-ars holds it). Returns how many questions have answers in sessions.csv afterwards."""
    run_dir = Path(run_dir)
    try:
        with RunLock(run_dir):
            try:
                snap = read_state(run_dir)
            except (OSError, ValueError) as e:
                raise FinishError(f"This run did not stop, and its state.json can't be read: {e}") from e
            qfile = _load(run_dir, snap)
            storage = RunStorage(run_dir)
            try:
                engine = Engine(
                    qfile,
                    run_secret=bytes.fromhex(snap["run_secret"]),
                    presenter_key=snap["presenter_key"],
                    sink=storage,
                    question_file=snap.get("question_file") or "",
                    generated_code=snap.get("generated_code"),
                )
                engine.resume(snap)
                # The live round has rows only if an earlier Ctrl-C wrote it as "shutdown" and the rows were
                # not taken out again at the resume that followed; either way it gets its rows once, below.
                if engine.session is not None and engine.session.id == (snap.get("session") or {}).get("id"):
                    storage.forget_session_rows(engine.session.id)
                storage.event("run_finished_later")
                engine.shutdown()
            finally:
                storage.close()
    except OSError as e:
        raise FinishError(f"This run did not stop, and it can't be finished here: {e.strerror or e}") from e
    return questions_with_answers(run_dir)
