"""Guest names, one scored record per question, and ranking for named mode (pure: no I/O, no events).

`Engine` owns one `Players`, logs the events and saves `to_dict()` in the snapshot.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .state import Session, Vote

NAME_MAX = 20


def seconds_between(start_iso: str, at_iso: str) -> float:
    """Seconds from start to at (server timestamps), to the millisecond, never negative."""
    delta = datetime.fromisoformat(at_iso) - datetime.fromisoformat(start_iso)
    return max(0.0, round(delta.total_seconds(), 3))


def _entry(v: Vote, started_at: str) -> dict:
    """A record entry; `options` only for select-all votes, so other records stay as before."""
    seconds = seconds_between(started_at, v.at)
    if v.options is None:
        return {"option": v.option, "seconds": seconds}
    return {"option": v.option, "options": list(v.options), "seconds": seconds}


def _matches(entry: dict, answer: int | tuple[int, ...]) -> bool:
    if isinstance(answer, tuple):
        options = entry.get("options")
        return options is not None and tuple(sorted(options)) == answer
    return entry["option"] == answer


@dataclass
class Guest:
    device_id: str
    number: int
    name: str
    check: str  # "pending" | "ok" | "rejected"
    reason: str = ""
    first_set_at: str = ""
    last_set_at: str = ""
    history: list[dict] = field(default_factory=list)  # {"name", "at", "check"}


@dataclass
class Players:
    guests: dict[str, Guest] = field(default_factory=dict)
    records: dict[str, dict] = field(default_factory=dict)
    check_failures: int = 0

    def set_name(self, device_id: str, name: str, at: str) -> Guest:
        """Save a cleaned, validated name. A new or changed name starts as pending."""
        guest = self.guests.get(device_id)
        if guest is None:
            guest = Guest(device_id, len(self.guests) + 1, name, "pending", first_set_at=at)
            self.guests[device_id] = guest
        elif guest.name == name:
            return guest
        guest.name = name
        guest.check = "pending"
        guest.reason = ""
        guest.last_set_at = at
        guest.history.append({"name": name, "at": at, "check": "pending"})
        return guest

    def pending(self, limit: int = 40) -> list[Guest]:
        waiting = [g for g in self.guests.values() if g.check == "pending"]
        return sorted(waiting, key=lambda g: g.last_set_at)[:limit]

    def set_check(self, device_id: str, name: str, check: str, reason: str = "") -> bool:
        """Store the AI verdict, unless the guest has renamed meanwhile."""
        guest = self.guests.get(device_id)
        if guest is None or guest.name != name:
            return False
        guest.check = check
        guest.reason = reason
        guest.history[-1]["check"] = check
        return True

    def shown_name(self, device_id: str, unchecked: bool) -> str | None:
        guest = self.guests.get(device_id)
        if guest is None or guest.check == "rejected" or (guest.check == "pending" and not unchecked):
            return None
        same = sorted(g.number for g in self.guests.values() if g.name.casefold() == guest.name.casefold())
        rank = same.index(guest.number) + 1
        return guest.name if rank == 1 else f"{guest.name} ({rank})"

    def lobby(self, unchecked: bool, limit: int = 30) -> list[str]:
        """Shown names in the order they were first set, the last `limit` of them."""
        names = []
        for g in sorted(self.guests.values(), key=lambda g: g.first_set_at):
            shown = self.shown_name(g.device_id, unchecked)
            if shown is not None:
                names.append(shown)
        return names[-limit:]

    def record_round(self, s: Session) -> bool:
        """Keep this round as the question's record, once. False if one exists or the round never started."""
        if s.started_at is None or s.question_id in self.records:
            return False
        self.records[s.question_id] = {
            "session_id": s.id,
            "started_at": s.started_at,
            "stopped_at": s.stopped_at,
            "entries": {d: _entry(v, s.started_at) for d, v in s.first_votes().items()},
        }
        return True

    def drop_record(self, question_id: str) -> None:
        self.records.pop(question_id, None)

    def ranking(self, question_ids: set[str], answers: dict[str, int | tuple[int, ...]] | None = None) -> list[dict]:
        """Rows sorted best first. Without `answers`: one point per question answered, ties by total time.
        With `answers` ({question id: correct option, or a tuple of the correct options of a select-all
        question, matched exactly}): one point per correct answer, ties by the total time of the correct
        answers, then by questions answered."""
        rows: dict[str, dict] = {}
        for qid, rec in self.records.items():
            if qid not in question_ids:
                continue
            for device_id, entry in rec["entries"].items():
                row = rows.setdefault(device_id, {"device_id": device_id, "points": 0, "answered": 0,
                                                  "correct": 0, "seconds": 0.0})
                row["answered"] += 1
                if not answers:
                    row["points"] += 1
                    row["seconds"] = round(row["seconds"] + entry["seconds"], 3)
                elif qid in answers and _matches(entry, answers[qid]):
                    row["correct"] += 1
                    row["points"] += 1
                    row["seconds"] = round(row["seconds"] + entry["seconds"], 3)
        return sorted(rows.values(), key=lambda r: (-r["points"], r["seconds"], -r["answered"], r["device_id"]))

    def fastest(self, s: Session, n: int = 5, *, correct: Callable[[Vote], bool] | None = None
                ) -> list[tuple[str, float]]:
        """The n fastest votes of this round (optionally only those `correct` accepts), fastest first."""
        if s.started_at is None:
            return []
        times = [(d, seconds_between(s.started_at, v.at)) for d, v in s.first_votes().items()
                 if correct is None or correct(v)]
        return sorted(times, key=lambda t: (t[1], t[0]))[:n]

    def to_dict(self) -> dict:
        return {"guests": [asdict(g) for g in self.guests.values()], "records": self.records}

    @classmethod
    def from_dict(cls, d: dict | None) -> Players:
        """Restore from a snapshot: pending names stay pending, the failure count starts over."""
        d = d or {}
        guests = {g["device_id"]: Guest(**g) for g in d.get("guests", [])}
        return cls(guests=guests, records=d.get("records", {}))
