"""Finish a run that did not stop: the computer shut down or simple-ars was killed before Ctrl-C.

Such a run has its state.json (rewritten after every change) but its live round never got its rows in
sessions.csv / answers.csv, and a named run has no up-to-date names.csv / scores.csv. Finishing does what
Ctrl-C would have done, from state.json alone: no server, tunnel, AI call or prompt. It never rewrites
state.json and never loses a vote: if the question file changed since the talk so that the live round no
longer fits it, that round's answers are written as recorded.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Callable

from .players import seconds_between
from .questions import QuestionFile, QuestionFileError, load_questions, parse_questions
from .state import Engine, Session
from .storage import QUESTION_COPY, RunLock, RunStorage, read_events, read_state


class FinishError(Exception):
    """The run can't be finished; the message is for the person who asked."""


def did_not_stop(run_dir: Path) -> bool:
    """state.json exists, and the run started again after it last stopped (or never stopped)."""
    if not (Path(run_dir) / "state.json").is_file():
        return False
    for rec in reversed(read_events(run_dir)):
        t = rec.get("type")
        if t == "run_stopped":
            return False
        if t and t.startswith("run_") and t != "run_finished_later":  # run_started, or an older folder's later start
            return True
    return False


def no_copy_note(run_dir: Path, state: dict) -> str | None:
    """The line to show when a run has no copy of its question file and its original is used as it is now."""
    if (Path(run_dir) / QUESTION_COPY).is_file():
        return None
    original = state.get("question_file")
    if not original or not Path(original).is_file():
        return None
    return f"This run has no copy of its question file; used {original} as it is now."


def load_run_questions(run_dir: Path, state: dict) -> tuple[QuestionFile | None, str | None]:
    """The run's questions: its own copy, else the file it was started from. Each is first loaded in full
    (with its pictures and logo checked), then, if neither loads, read as text alone (e.g. a logo moved away).
    Returns (questions, None), or (None, reason) with the reason the file can't be read."""
    paths = []
    if (Path(run_dir) / QUESTION_COPY).is_file():
        paths.append(Path(run_dir) / QUESTION_COPY)
    if state.get("question_file"):
        paths.append(Path(state["question_file"]))
    if not paths:
        return None, "state.json does not name a question file"
    first: str | None = None
    for p in paths:
        try:
            return load_questions(p)[0], None
        except QuestionFileError as e:
            first = first or (e.errors[0] if e.errors else "unknown error")
    parse_error: str | None = None
    for p in paths:
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        try:
            return parse_questions(text)[0], None
        except QuestionFileError as e:
            parse_error = parse_error or (e.errors[0] if e.errors else "unknown error")
    return None, parse_error or first


def questions_with_answers(run_dir: Path) -> int:
    path = Path(run_dir) / "sessions.csv"
    if not path.exists():
        return 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return len({r["question_id"] for r in rows if (r.get("total") or "0").isdigit() and int(r["total"]) > 0})


class _KeepState:
    """RunStorage as finishing uses it: everything is written except state.json, which stays as the run left it."""

    def __init__(self, storage: RunStorage):
        self._storage = storage

    def save_state(self, snapshot: dict) -> None:
        pass

    def __getattr__(self, name: str) -> Any:
        return getattr(self._storage, name)


def _write_as_recorded(engine: Engine, storage: RunStorage, s: Session) -> None:
    """Rows for a round whose question changed since the talk: question id and the votes as they were stored."""
    i = engine.qfile.index_of(s.question_id)
    q = engine.qfile.questions[i] if i is not None else None
    storage.event("session_ended", session_id=s.id, question_id=s.question_id, reason="shutdown", results={},
                  as_recorded=True)
    storage.append_csv(
        "sessions.csv",
        ["session_id", "question_id", "type", "title", "started_at", "stopped_at", "ended_reason", "total", "results"],
        [[s.id, s.question_id, q.type if q else "", q.title if q else "", s.started_at or "", s.stopped_at or "",
          "shutdown", len(s.votes), ""]],
    )
    rows = []
    for v in s.votes.values():
        picked = v.options if v.options is not None else [v.option] if v.option is not None else []
        rows.append([s.id, s.question_id, v.at, v.device_id, v.text if v.text is not None else "", "", "", "", "",
                     engine._typed_name(v.device_id),
                     seconds_between(s.started_at, v.at) if s.started_at else "",
                     ";".join(str(o + 1) for o in picked if isinstance(o, int)), ""])
    if rows:
        storage.append_csv(
            "answers.csv",
            ["session_id", "question_id", "at", "device_id", "answer", "term", "theme", "hidden", "rank",
             "name", "seconds", "option", "correct"],
            rows,
        )


def finish_run(run_dir: Path, log: Callable[[str], None] = print) -> int:
    """Write what Ctrl-C would have written for a run that did not stop. Holds the run's lock (raises RunLocked
    if a simple-ars holds it). Returns how many questions have answers in sessions.csv afterwards."""
    run_dir = Path(run_dir)
    try:
        with RunLock(run_dir):
            try:
                snap = read_state(run_dir)
            except (OSError, ValueError) as e:
                raise FinishError(f"This run did not stop, and its state.json can't be read: {e}") from e
            qfile, why = load_run_questions(run_dir, snap)
            if qfile is None:
                raise FinishError(f"This run did not stop, and its question file can't be read: {why}")
            note = no_copy_note(run_dir, snap)
            if note:
                log(note)
            storage = RunStorage(run_dir)
            try:
                engine = Engine(
                    qfile,
                    run_secret=bytes.fromhex(snap["run_secret"]),
                    presenter_key=snap["presenter_key"],
                    sink=_KeepState(storage),
                    question_file=snap.get("question_file") or "",
                    generated_code=snap.get("generated_code"),
                )
                engine.rebuild(snap)
                live = Session.from_dict(snap["session"]) if snap.get("session") else None
                lost = None
                if live is not None:
                    # Rows of the live round exist only if an earlier Ctrl-C wrote it as "shutdown" and a later start
                    # died before taking them out; either way it gets its rows once, below.
                    storage.forget_session_rows(live.id)
                    survived = engine.session is not None and engine.session.id == live.id
                    if not survived and (live.started_at or live.votes):
                        lost = live
                storage.event("run_finished_later")
                if lost is not None:
                    _write_as_recorded(engine, storage, lost)
                    log(f"The answers to question {lost.question_id!r} were written as recorded, because the "
                        f"question changed since the talk.")
                engine.shutdown()
            finally:
                storage.close()
    except OSError as e:
        raise FinishError(f"This run did not stop, and it can't be finished here: {e.strerror or e}") from e
    return questions_with_answers(run_dir)
