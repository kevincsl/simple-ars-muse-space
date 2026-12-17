"""Per-run persistence: events.jsonl, state.json, sessions.csv, answers.csv, ai_calls.jsonl (design-plan §9)."""

from __future__ import annotations

import csv
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")

QUESTION_COPY = "questions/questions.yaml"


def copy_questions(question_file: Path, pictures: Iterable[Path], run_dir: Path) -> str | None:
    """Keep a copy of the question file and its pictures in the run folder (`questions/`), so the run can be
    reported on after the originals change or move. Pictures keep their path relative to the question file's
    folder; pictures outside that folder are skipped. Replaces an older copy. Returns None, or a one-line
    reason when it failed (never raises OSError)."""
    dest = Path(run_dir) / "questions"
    tmp = Path(run_dir) / "questions.tmp"
    try:
        src = Path(question_file)
        base = src.resolve().parent
        if tmp.is_dir() and not tmp.is_symlink():
            shutil.rmtree(tmp)
        elif tmp.exists() or tmp.is_symlink():
            tmp.unlink()
        tmp.mkdir(parents=True)  # built beside the old copy: a failure leaves the old copy alone
        try:
            shutil.copyfile(src, tmp / "questions.yaml")
            for pic in pictures:
                try:
                    rel = Path(pic).resolve().relative_to(base)
                except ValueError:
                    continue
                target = tmp / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(pic, target)
            if dest.is_dir() and not dest.is_symlink():
                shutil.rmtree(dest)
            elif dest.exists() or dest.is_symlink():
                dest.unlink()
            tmp.rename(dest)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    except OSError as e:
        return f"{e.strerror or e}"
    return None


class RunLocked(Exception):
    """The run folder is held by another running simple-ars."""


class RunLock:
    """An operating-system lock on `<run>/run.lock`, held while simple-ars runs on that folder. The system
    drops it when the process ends, however it ends, so a crash never leaves a stale lock."""

    def __init__(self, run_dir: str | Path):
        self.path = Path(run_dir) / "run.lock"
        self._fh = None

    def acquire(self) -> bool:
        if self._fh is not None:
            return True
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+b")
        try:
            _lock_file(fh)
        except OSError:
            fh.close()
            return False
        self._fh = fh
        return True

    def release(self) -> None:
        fh, self._fh = self._fh, None
        if fh is None:
            return
        try:
            _unlock_file(fh)
        except OSError:
            pass
        fh.close()

    def __enter__(self) -> "RunLock":
        if not self.acquire():
            raise RunLocked(str(self.path.parent))
        return self

    def __exit__(self, *exc) -> None:
        self.release()


def _lock_file(fh) -> None:
    if os.name == "nt":
        import msvcrt
        fh.seek(0)  # msvcrt locks bytes from the current position: always the first byte
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_file(fh) -> None:
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def is_running(run_dir: str | Path) -> bool:
    """Whether a simple-ars holds this run folder now. Tries the lock and lets go at once; never creates it.
    False when the lock file can't be opened."""
    if not (Path(run_dir) / "run.lock").is_file():
        return False
    lock = RunLock(run_dir)
    try:
        if not lock.acquire():
            return True
    except OSError:  # e.g. a read-only folder: no simple-ars can be writing to it either
        return False
    lock.release()
    return False


class RunStorage:
    def __init__(self, run_dir: str | Path):
        self.dir = Path(run_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._events = open(self.dir / "events.jsonl", "a", encoding="utf-8")
        self._ai = open(self.dir / "ai_calls.jsonl", "a", encoding="utf-8")

    def event(self, type_: str, **data: Any) -> None:
        rec = {"at": now_iso(), "type": type_, **data}
        self._events.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._events.flush()

    def ai_call(self, record: dict) -> None:
        """Everything about one `claude -p` call: prompt, full output, timing, cost, errors."""
        self._ai.write(json.dumps({"at": now_iso(), **record}, ensure_ascii=False) + "\n")
        self._ai.flush()

    def save_state(self, snapshot: dict) -> None:
        path = self.dir / "state.json"
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def append_csv(self, name: str, header: list[str], rows: list[list[Any]]) -> None:
        path = self.dir / name
        new = not path.exists()
        # utf-8-sig writes a BOM only at the start of a new file, so Excel reads Chinese correctly.
        with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(header)
            w.writerows(rows)

    def write_csv(self, name: str, header: list[str], rows: list[list[Any]]) -> None:
        """Replace the whole file (names.csv, scores.csv), atomically."""
        path = self.dir / name
        tmp = path.with_suffix(".csv.tmp")
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        os.replace(tmp, path)

    def forget_session_rows(self, session_id: int) -> None:
        """Drop one round's rows from sessions.csv and answers.csv. Used when a round that already has rows is
        live again: the presenter came back to its question, or a resumed run reopens the round Ctrl-C had closed
        with reason "shutdown". It gets its real rows when it ends again."""
        for name in ("sessions.csv", "answers.csv"):
            path = self.dir / name
            if not path.exists():
                continue
            with open(path, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            kept = rows[:1] + [r for r in rows[1:] if not r or r[0] != str(session_id)]
            if len(kept) == len(rows):
                continue
            tmp = path.with_suffix(".csv.tmp")
            with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows(kept)
            os.replace(tmp, path)

    def close(self) -> None:
        self._events.close()
        self._ai.close()


def latest_run(runs_dir: str | Path, question_file: str) -> Path | None:
    """The newest run folder under runs_dir whose state.json was made from question_file (an absolute path)."""
    root = Path(runs_dir)
    if not root.is_dir():
        return None
    for d in sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True):
        try:
            snap = json.loads((d / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if snap.get("question_file") == question_file:
            return d
    return None


def read_events(run_dir: str | Path) -> list[dict]:
    """The run's events.jsonl as records; a torn last line (power cut) is skipped, a missing file is empty."""
    out = []
    try:
        lines = (Path(run_dir) / "events.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def read_state(run_dir: str | Path) -> dict:
    return json.loads((Path(run_dir) / "state.json").read_text(encoding="utf-8"))


class NullStorage:
    """Storage that keeps nothing; used by tests."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self.snapshot: dict | None = None
        self.csv: dict[str, list[list[Any]]] = {}
        self.files: dict[str, list[list[Any]]] = {}
        self.ai_calls: list[dict] = []

    def event(self, type_: str, **data: Any) -> None:
        self.events.append({"type": type_, **data})

    def ai_call(self, record: dict) -> None:
        self.ai_calls.append(record)

    def save_state(self, snapshot: dict) -> None:
        self.snapshot = snapshot

    def append_csv(self, name: str, header: list[str], rows: list[list[Any]]) -> None:
        self.csv.setdefault(name, []).extend(rows)

    def write_csv(self, name: str, header: list[str], rows: list[list[Any]]) -> None:
        self.files[name] = [header, *rows]

    def forget_session_rows(self, session_id: int) -> None:
        for name in ("sessions.csv", "answers.csv"):
            if name in self.csv:
                self.csv[name] = [r for r in self.csv[name] if r[0] != session_id]

    def close(self) -> None:
        pass
