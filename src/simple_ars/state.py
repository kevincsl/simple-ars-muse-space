"""Presenter state machine, sessions and votes (design-plan §4).

The Engine is synchronous and does no locking; the web app serialises calls behind one asyncio.Lock.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Protocol

from .cloud import raw_term, raw_terms
from .grouping import LIVE_SORT_GAP, MAX_FAILURES, term_lines
from .i18n import ui_strings
from .pictures import letter
from .players import NAME_MAX, Players, seconds_between
from .questions import Question, QuestionFile
from .storage import now_iso

TEXT_MAX = 140
MAX_SORT_TRIES = 2  # a sort call and one retry, then "Couldn't sort"
GRACE_SECONDS = 1.0  # votes are still accepted this long after a timed question's deadline (slow phones)
TITLE = -1  # current_index of the title page (no question, no session)
GOTO_TITLE = "title"  # goto target for the title page; a reserved word, never a question id (questions.RESERVED_IDS)


class Sink(Protocol):
    def event(self, type_: str, **data: Any) -> None: ...
    def save_state(self, snapshot: dict) -> None: ...
    def append_csv(self, name: str, header: list[str], rows: list[list[Any]]) -> None: ...
    def write_csv(self, name: str, header: list[str], rows: list[list[Any]]) -> None: ...
    def forget_session_rows(self, session_id: int) -> None: ...
    def ai_call(self, record: dict) -> None: ...


ACTIONS = ("start", "start_now", "stop", "clear", "next", "prev", "hide_term", "unhide_term", "hide_answer",
           "unhide_answer", "goto")


class ActionError(Exception):
    """Presenter action refused. code: stale | not_allowed | invalid."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class VoteError(Exception):
    """Vote or name refused. code: not_open | stale_session | already_voted | invalid | rate_limited | name_required | not_named."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass
class Vote:
    device_id: str
    at: str
    ip: str | None = None
    option: int | None = None
    text: str | None = None
    options: list[int] | None = None  # select-all questions only: the ticked options, sorted


@dataclass
class Session:
    id: int
    question_id: str
    state: str = "idle"  # idle | reading (quick-fire questions) | voting | stopped
    started_at: str | None = None
    stopped_at: str | None = None
    deadline: str | None = None  # ISO time the vote ends by itself (questions with time_limit)
    opens_at: str | None = None  # ISO time voting opens by itself after the reading time (quick-fire questions)
    votes: dict[str, Vote] = field(default_factory=dict)
    hidden_terms: set[str] = field(default_factory=set)
    hidden_answers: set[str] = field(default_factory=set)  # answer ids ("a3") the presenter hid one by one
    grouping: dict | None = None  # last good AI grouping (grouping.sanitize output), text questions only
    ai_failures: int = 0          # consecutive failed grouping calls; MAX_FAILURES → raw cloud for this session
    sorting: dict | None = None   # AI order of the answers after Stop (sorting.sanitize_sort output), sort_answers only
    sort_failures: int = 0        # failed sort calls; MAX_SORT_TRIES → "Couldn't sort"
    # `multiple: true` text questions: send_ids already stored per device, so a retried send counts once.
    # Memory only, not saved.
    sent_ids: dict[str, set[str]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = {
            "id": self.id,
            "question_id": self.question_id,
            "state": self.state,
            "started_at": self.started_at,
            "stopped_at": self.stopped_at,
            "deadline": self.deadline,
            "opens_at": self.opens_at,
            "votes": [_vote_dict(v) for v in self.votes.values()],
            "hidden_terms": sorted(self.hidden_terms),
            "grouping": self.grouping,
            "ai_failures": self.ai_failures,
            "sorting": self.sorting,
            "sort_failures": self.sort_failures,
        }
        if self.hidden_answers:  # only when used, so other files' state.json keeps its layout
            d["hidden_answers"] = sorted(self.hidden_answers, key=lambda a: int(a[1:]))
        return d

    @classmethod
    def from_dict(cls, d: dict) -> Session:
        s = cls(
            id=d["id"],
            question_id=d["question_id"],
            state=d["state"],
            started_at=d.get("started_at"),
            stopped_at=d.get("stopped_at"),
            deadline=d.get("deadline"),
            opens_at=d.get("opens_at"),
            hidden_terms=set(d.get("hidden_terms", [])),
            hidden_answers=set(d.get("hidden_answers", [])),
            grouping=d.get("grouping"),
            ai_failures=d.get("ai_failures", 0),
            sorting=d.get("sorting"),
            sort_failures=d.get("sort_failures", 0),
        )
        seen: dict[str, int] = {}
        for v in d.get("votes", []):
            n = seen[v["device_id"]] = seen.get(v["device_id"], 0) + 1
            s.votes[vote_key(v["device_id"], n)] = Vote(**v)
        return s

    def first_votes(self) -> dict[str, Vote]:
        """Each device's first vote, in insertion order (a `multiple: true` text question stores more)."""
        first: dict[str, Vote] = {}
        for v in self.votes.values():
            first.setdefault(v.device_id, v)
        return first


def vote_key(device_id: str, n: int) -> str:
    """Key of a device's n-th (1-based) vote in `Session.votes`: the device id, then `id#2`, `id#3`, ..."""
    return device_id if n == 1 else f"{device_id}#{n}"


def _vote_dict(v: Vote) -> dict:
    """A vote as stored in state.json; `options` only for select-all votes, so other votes stay as before."""
    d = dict(vars(v))
    if d["options"] is None:
        del d["options"]
    return d


def make_token(run_secret: bytes, question_id: str) -> str:
    digest = hmac.new(run_secret, question_id.encode(), hashlib.sha256).digest()
    return base64.b32encode(digest).decode().lower()[:8]


def clean_text(text: str) -> str:
    # Drop control characters, collapse whitespace runs, trim.
    text = "".join(ch if ch.isprintable() or ch == " " else " " for ch in text)
    return " ".join(text.split())


class RateLimiter:
    """Sliding-window counter per key."""

    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        q = self.hits[key]
        while q and now - q[0] >= self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


class Engine:
    def __init__(
        self,
        qfile: QuestionFile,
        *,
        run_secret: bytes,
        presenter_key: str,
        sink: Sink,
        question_file: str = "",
        generated_code: str | None = None,
    ):
        self.qfile = qfile
        self.run_secret = run_secret
        self.presenter_key = presenter_key
        self.sink = sink
        self.question_file = question_file
        # Used when the file has no top-level `code`, so there is always a code on screen (decisions.md Q6).
        self.generated_code = generated_code or f"{secrets.randbelow(10000):04d}"
        self.current_index = TITLE  # the run opens on the title page
        self.session_counter = 0
        self.session: Session | None = None
        # Each question's last round while the presenter is elsewhere (question id → round). Going back to
        # the question brings it back as it was; only Clear Vote starts a new one.
        self.kept: dict[str, Session] = {}
        self.question_copy: str | None = None  # path of the question file's copy inside the run folder, once made
        self.clock: Callable[[], datetime] = lambda: datetime.now().astimezone()  # tests replace it
        self.v = 1
        # Called from _changed() once per moment voting opened or closed (see SignalHub); None = nobody listens.
        self.on_signal: Callable[[dict], None] | None = None
        self._pending_signals: list[dict] = []
        # Shown on the presenter screen; set by tunnel / AI / reload code.
        self.public_url: str | None = None
        self.tunnel_status = "none"
        self.tunnel_restarts = 0  # the presenter screen warns "audience needs to rescan" when this grows
        self.ai_available: bool | None = None
        self.ai_off = False  # started with --ai none: no AI on purpose (not a failure, no warnings)
        self.ai_busy = False
        self.sort_busy = False  # a sort call is running (set by grouping.Grouper)
        self.last_sort_start = -1e9  # time.monotonic() of the latest sort call's start (answer lists' live sort)
        self.reload_error: str | None = None
        self.players = Players()
        self._ranking: tuple[int, list[dict]] | None = None
        self.device_limiter = RateLimiter(10, 60.0)
        self.ip_limiter = RateLimiter(60, 1.0)
        self._tokens: dict[str, str] = {}
        self._rebuild_tokens()

    # ---- lookup ----------------------------------------------------------

    def _rebuild_tokens(self) -> None:
        self._tokens = {make_token(self.run_secret, q.id): q.id for q in self.qfile.questions}
        self._token_by_id = {qid: tok for tok, qid in self._tokens.items()}

    def token_for(self, question_id: str) -> str:
        return self._token_by_id[question_id]

    def question_by_token(self, token: str) -> Question | None:
        qid = self._tokens.get(token)
        if qid is None:
            return None
        i = self.qfile.index_of(qid)
        return self.qfile.questions[i] if i is not None else None

    @property
    def join_code(self) -> str:
        """The one session code for the whole talk: the file's `code`, or the one made up at start."""
        return self.qfile.code or self.generated_code

    @property
    def named(self) -> bool:
        return self.qfile.named

    @property
    def names_unchecked(self) -> bool:
        """The AI name check is wanted but not working: no AI at all, or it failed MAX_FAILURES calls in a row.
        The presenter screen warns about this; `ai_moderation: false` and `--ai none` are the presenter's
        choice and get no warning."""
        return (self.named and self.qfile.ai_moderation and not self.ai_off
                and (self.ai_available is False or self.players.check_failures >= MAX_FAILURES))

    @property
    def show_unchecked_names(self) -> bool:
        """Show names still waiting for the AI check: `ai_moderation: false`, or the check is not working."""
        return self.named and (not self.qfile.ai_moderation or self.ai_off or self.names_unchecked)

    @property
    def on_title(self) -> bool:
        return self.current_index == TITLE

    @property
    def current(self) -> Question | None:
        """The presenter's question, or None on the title page."""
        return None if self.on_title else self.qfile.questions[self.current_index]

    # ---- lifecycle -------------------------------------------------------

    def start(self) -> None:
        """Begin a fresh run on the title page."""
        self.sink.event("run_started", question_file=self.question_file, questions=len(self.qfile.questions),
                        language=self.qfile.language,
                        **({"question_copy": self.question_copy} if self.question_copy else {}))
        self._changed()

    def rebuild(self, snap: dict) -> str:
        """Rebuild the engine from a run's state.json (finish.py, for a run that did not stop) instead of start().

        The caller builds the Engine with the snapshot's run_secret, presenter_key and generated_code, so
        question tokens, the presenter link and the session code stay the same. Position is found by
        question id. The live round is kept with its votes unless its question was removed or changed so
        that the votes no longer fit; then the presenter is on that question with a fresh round (or on the
        title page if the question is gone). Kept rounds of other questions come back the same way; one whose
        question is gone or whose votes no longer fit is dropped. Returns a short description for the terminal.
        """
        self.session_counter = int(snap.get("session_counter") or 0)
        self.players = Players.from_dict(snap.get("players"))
        qid = snap.get("current_question_id")
        i = self.qfile.index_of(qid) if qid else None
        self.current_index = TITLE if i is None else i
        dropped = 0
        for d in snap.get("kept") or []:
            k = Session.from_dict(d)
            j = self.qfile.index_of(k.question_id)
            if j is not None and j == i:
                continue  # the current question's round is the live one, never a kept one
            if j is None or not self._votes_fit(k, self.qfile.questions[j]):
                dropped += 1
            else:
                self.kept[k.question_id] = k
        note = ""
        if i is not None:
            q = self.qfile.questions[i]
            d = snap.get("session")
            s = Session.from_dict(d) if d and d.get("question_id") == q.id else None
            if s is not None and not self._votes_fit(s, q):
                note = "; the question changed, so its votes were not kept"
                s = None
            if s is None:
                self._new_session()
            else:
                self.session = s
        elif qid:
            note = f"; question {qid!r} is no longer in the file, so back on the title page"
        if dropped:
            note += (f"; {dropped} earlier round{'s' if dropped != 1 else ''} no longer fit the file, so "
                     f"{'they start' if dropped != 1 else 'it starts'} again")
        s = self.session
        self._changed()
        if s is None:
            where = "title page"
        elif self.current.type == "page":
            where = f"info page: {self.current.title}"
        elif self.current.type == "scoreboard":
            where = "scoreboard"
        else:
            where = (f"question {self.qfile.number_of(self.current_index)} of {self.qfile.question_count}, "
                     f"{s.state}, {len(s.votes)} vote{'s' if len(s.votes) != 1 else ''}")
        return where + note

    @staticmethod
    def _votes_fit(s: Session, q: Question) -> bool:
        if q.type == "choice" and q.multi:
            return all(v.text is None and v.option is None and isinstance(v.options, list) and v.options
                       and len(set(v.options)) == len(v.options)
                       and all(isinstance(o, int) and not isinstance(o, bool) and 0 <= o < len(q.options)
                               for o in v.options)
                       for v in s.votes.values())
        if q.type == "choice":
            return all(v.text is None and v.options is None and isinstance(v.option, int)
                       and 0 <= v.option < len(q.options) for v in s.votes.values())
        return all(v.option is None and v.options is None and isinstance(v.text, str) for v in s.votes.values())

    def _new_session(self) -> None:
        q = self.current
        assert q is not None
        self.session_counter += 1
        self.session = Session(id=self.session_counter, question_id=q.id)
        self.sink.event("session_started", session_id=self.session.id, question_id=q.id)

    def _end_session(self, reason: str) -> None:
        if self.session is not None:
            self._end_round(self.session, reason)
        self.session = None

    def _end_round(self, s: Session, reason: str) -> None:
        """Log a round as over and write its CSV rows (Clear, leaving its question, or shutdown for the live round)."""
        i = self.qfile.index_of(s.question_id)
        q = self.qfile.questions[i] if i is not None else None
        summary = self.results(s, q) if q else {}
        self.sink.event("session_ended", session_id=s.id, question_id=s.question_id, reason=reason, results=summary)
        self._write_session_csv(s, q, reason, summary)

    def _write_session_csv(self, s: Session, q: Question | None, reason: str, summary: dict) -> None:
        if s.started_at is None:
            return  # never opened: nothing worth a row
        if q is not None and q.type == "choice":
            detail = "; ".join(f"{opt}: {n}" for opt, n in zip(q.options, summary.get("counts", [])))
        else:
            terms = summary.get("terms", [])[:10]
            detail = "; ".join(f"{t['label']}: {t['count']}" for t in terms)
        self.sink.append_csv(
            "sessions.csv",
            ["session_id", "question_id", "type", "title", "started_at", "stopped_at", "ended_reason", "total", "results"],
            [[s.id, s.question_id, q.type if q else "", q.title if q else "", s.started_at, s.stopped_at or "",
              reason, len(s.votes), detail]],
        )
        if q is not None and q.type == "choice" and q.multi:
            rows = [[s.id, s.question_id, v.at, v.device_id, "; ".join(q.options[o] for o in v.options), "", "", "",
                     "", self._typed_name(v.device_id), seconds_between(s.started_at, v.at),
                     ";".join(str(o + 1) for o in v.options),
                     "" if not q.is_quiz else "yes" if q.is_correct(None, v.options) else "no"]
                    for v in s.votes.values() if v.options and all(0 <= o < len(q.options) for o in v.options)]
        elif q is not None and q.type == "choice":
            rows = [[s.id, s.question_id, v.at, v.device_id, q.options[v.option], "", "", "", "",
                     self._typed_name(v.device_id), seconds_between(s.started_at, v.at), v.option + 1,
                     "" if q.answer is None else "yes" if v.option == q.answer else "no"]
                    for v in s.votes.values() if v.option is not None and 0 <= v.option < len(q.options)]
        elif q is not None and q.type == "text":
            rows = [[s.id, s.question_id, v.at, v.device_id, v.text, a["term"], a["theme"],
                     "ai: " + a["reason"] if a["moderated"] else "yes" if a["hidden"] else "",
                     "" if a["rank"] is None else a["rank"],
                     self._typed_name(v.device_id), seconds_between(s.started_at, v.at), "", ""]
                    for v, a in zip(self._text_votes(s), self.answers(s))]
        else:
            rows = []
        if rows:
            self.sink.append_csv(
                "answers.csv",
                ["session_id", "question_id", "at", "device_id", "answer", "term", "theme", "hidden", "rank",
                 "name", "seconds", "option", "correct"],
                rows,
            )

    def _typed_name(self, device_id: str) -> str:
        g = self.players.guests.get(device_id)
        return g.name if g else ""

    def _write_names(self) -> None:
        rows = []
        for g in self.players.guests.values():
            last = len(g.history) - 1
            for i, h in enumerate(g.history):
                check = "off" if h["check"] == "pending" and (not self.qfile.ai_moderation or self.ai_off) else h["check"]
                rows.append([g.device_id, g.number, h["name"], check, g.reason if i == last else "",
                             h["at"], "yes" if i == last else ""])
        self.sink.write_csv("names.csv", ["device_id", "guest_number", "name", "check", "reason", "set_at", "current"], rows)

    def _write_scores(self) -> None:
        if not self.named:
            return
        rows = [[r["place"], self._typed_name(r["device_id"]), r["device_id"], r["points"], r["answered"], r["correct"],
                 r["seconds"]]
                for r in self.ranking()]
        self.sink.write_csv("scores.csv", ["place", "name", "device_id", "points", "answered", "correct",
                                         "total_seconds"], rows)

    def _changed(self) -> None:
        self.v += 1
        self.sink.save_state(self.snapshot())
        pending, self._pending_signals = self._pending_signals, []
        for sig in pending:
            if sig["s"] == "open":
                sig["time_left_ms"] = self.time_left_ms() if sig.pop("_timed") else None
            sig["v"] = self.v
            if self.on_signal is not None:
                try:
                    self.on_signal(sig)
                except Exception as exc:  # a broken listener must never break the vote
                    self.sink.event("signal_failed", error=repr(exc))

    def bump(self) -> None:
        """Mark a display-only change (tunnel URL, AI status) so pollers refresh."""
        self.v += 1

    def set_tunnel(self, status: str, url: str | None) -> None:
        if url and url != self.public_url:
            if self.public_url is not None:
                self.tunnel_restarts += 1  # phones on the old address must rescan
            self.public_url = url
            self.sink.event("tunnel_url", url=url)
            self.sink.save_state(self.snapshot())  # so the state file knows the address phones had
        if status != self.tunnel_status:
            self.sink.event("tunnel_status", status=status)
        self.tunnel_status = status
        self.bump()

    def shutdown(self) -> None:
        """Log the live round as ended. Kept rounds already got their rows when the presenter left them.
        state.json is left as it was."""
        if self.session is not None:
            self._end_round(self.session, "shutdown")
        self.session = None
        self.kept = {}
        if self.named:
            self._write_names()
            self._write_scores()
        self.sink.event("run_stopped")

    # ---- presenter actions ----------------------------------------------

    def action(self, action: str, session_id: int | None, term: str | None = None, answer: str | None = None,
               question: str | None = None) -> None:
        if action == "goto":
            self._goto(question)
            return
        s = self.session
        if s is None:
            # Title page: the only move is Next to the first question. It carries session_id null.
            if session_id is not None:
                raise ActionError("stale")
            if action != "next" or not self.on_title:
                raise ActionError("not_allowed" if action in ACTIONS else "invalid")
            self.current_index = 0
            self.sink.event("left_title_page")
            self._arrive("next")
            self._changed()
            return
        if session_id != s.id:
            raise ActionError("stale")
        if action not in ACTIONS:
            raise ActionError("invalid")
        if (s.state == "reading") != (action == "start_now"):
            # While a quick-fire question is read, the only move is "start now". A separate action, so a
            # double-tapped Start (idle → reading) can't skip the reading time.
            raise ActionError("not_allowed")
        if action == "start":
            if s.state != "idle" or (self.current is not None and self.current.type in ("scoreboard", "page")):
                raise ActionError("not_allowed")  # nothing to answer on a scoreboard or an info page
            if self.current is not None and self.current.quick_fire:
                self._begin_reading()
            else:
                self._open_voting("presenter")
        elif action == "start_now":
            self._open_voting("presenter")
        elif action == "stop":
            if s.state != "voting":
                raise ActionError("not_allowed")
            self._stop("presenter")
        elif action == "clear":
            if s.state != "stopped":
                raise ActionError("not_allowed")
            self.players.drop_record(s.question_id)
            self._end_session("clear")
            self._new_session()
            if self.current is not None and self.current.quick_fire:
                self._begin_reading()  # Clear runs a quick-fire question again, as Next onto it does
        elif action in ("next", "prev"):
            if s.state == "voting":
                raise ActionError("not_allowed")
            target = self.current_index + (1 if action == "next" else -1)
            if not TITLE <= target < len(self.qfile.questions):
                raise ActionError("not_allowed")
            # Written now, so a crash loses no round the presenter has moved past; kept as it is, and its rows are
            # taken out again if the presenter comes back to it.
            self._end_round(s, "navigate")
            self.kept[s.question_id] = s
            self.session = None
            self.current_index = target
            if target == TITLE:
                self.sink.event("back_to_title_page")
            else:
                self._arrive(action)
        elif action in ("hide_term", "unhide_term"):
            if s.state == "idle" or self.current is None or self.current.type != "text" or not isinstance(term, str) or not term:
                raise ActionError("not_allowed")
            if action == "hide_term":
                s.hidden_terms.add(term)
                self.sink.event("term_hidden", session_id=s.id, term=term)
            else:
                s.hidden_terms.discard(term)
                self.sink.event("term_unhidden", session_id=s.id, term=term)
        elif action in ("hide_answer", "unhide_answer"):
            # One answer in the list, by its id; also while voting, so a bad one can go at once. Only on an answer
            # list: a word cloud hides terms instead.
            n = len(self._text_votes(s))
            if (s.state == "idle" or self.current is None or self.current.type != "text" or self.current.word_cloud
                    or not isinstance(answer, str)
                    or answer not in {f"a{i + 1}" for i in range(n)}):
                raise ActionError("not_allowed")
            if action == "hide_answer":
                s.hidden_answers.add(answer)
                self.sink.event("answer_hidden", session_id=s.id, answer=answer)
            else:
                s.hidden_answers.discard(answer)
                self.sink.event("answer_unhidden", session_id=s.id, answer=answer)
        else:
            raise ActionError("invalid")
        self._changed()

    def _goto(self, question: str | None) -> None:
        """Open the question with this id, whatever the state (a slide that shows the presenter screen sends it
        when it loads). The question already shown: nothing happens, so a reload never stops a vote. Another one:
        an open vote is stopped as by Stop Vote, a read round ends without being kept, then it is arrived at as by
        Next. Needs no session_id: the target says what is meant. `title` (GOTO_TITLE) goes to the title page the
        same way, arriving there as Previous from the first question does."""
        if question == GOTO_TITLE:
            target = TITLE
        else:
            target = self.qfile.index_of(question) if isinstance(question, str) else None
        if target is None:
            raise ActionError("unknown_question")
        if target == self.current_index:
            return
        s = self.session
        if s is None:
            self.current_index = target
            self.sink.event("left_title_page")
        else:
            if s.state == "voting":
                self._stop("presenter")
            self._end_round(s, "navigate")
            if s.state != "reading":
                self.kept[s.question_id] = s
            self.session = None
            self.current_index = target
        if target == TITLE:
            self.sink.event("back_to_title_page")
        else:
            self._arrive("next")
        self._changed()

    def _arrive(self, action: str) -> None:
        """Arrive at the current question by Next or Previous: bring back its kept round, or start a new one.
        A stopped round stays as it is. An idle round is a first arrival: Next starts a quick-fire question's
        reading time; `time_limit: [0, 0]` opens voting either way (no countdown, so nothing surprises)."""
        q = self.current
        assert q is not None
        s = self.kept.pop(q.id, None)
        if s is None:
            self._new_session()
        else:
            self.session = s
            self.sink.forget_session_rows(s.id)  # live again: it gets its rows when it ends again
            self.sink.event("session_returned", session_id=s.id, question_id=q.id)
        if self.session.state == "idle" and (q.opens_now or (action == "next" and q.quick_fire)):
            self._begin_reading()
        if q.type == "scoreboard":
            self._changed()  # so the ranking is fresh when it is written
            self._write_scores()

    def _begin_reading(self) -> None:
        """Quick-fire: show the question for its reading time; check_deadline() then opens voting.
        A reading time of 0 opens voting at once, with no reading view in between."""
        s, q = self.session, self.current
        assert s is not None and q is not None and q.read_time is not None
        if q.read_time == 0:
            self._open_voting("presenter")
            return
        s.state = "reading"
        s.opens_at = (self.clock() + timedelta(seconds=q.read_time)).isoformat(timespec="milliseconds")
        self.sink.event("reading_started", session_id=s.id, question_id=s.question_id, read_time=q.read_time)

    def _open_voting(self, by: str) -> None:
        """Start the vote (by "presenter", or "time" when a quick-fire reading time ends). The caller calls
        _changed(). By time, the vote is counted from opens_at, so a late tick gives no extra time."""
        s = self.session
        assert s is not None
        if by == "time":
            assert s.opens_at is not None
            start = datetime.fromisoformat(s.opens_at)
            s.started_at = s.opens_at
        else:
            start = self.clock()
            s.started_at = now_iso()
        s.state = "voting"
        limit = self.current.time_limit if self.current is not None else None
        s.deadline = (start + timedelta(seconds=limit)).isoformat(timespec="milliseconds") if limit else None
        self.sink.event("voting_started", session_id=s.id, question_id=s.question_id, by=by)
        self._pending_signals.append({"s": "open", "q": self.token_for(s.question_id), "session_id": s.id,
                                      "_timed": bool(s.deadline)})

    def _stop(self, by: str) -> None:
        """End the vote (by "presenter" or "time"). The caller calls _changed()."""
        s = self.session
        assert s is not None
        s.state = "stopped"
        s.stopped_at = now_iso()
        self.sink.event("voting_stopped", session_id=s.id, question_id=s.question_id, total=len(s.votes), by=by)
        self._pending_signals.append({"s": "close", "q": self.token_for(s.question_id), "session_id": s.id})
        if self.players.record_round(s):
            self.sink.event("round_recorded", session_id=s.id, question_id=s.question_id, entries=len(s.first_votes()))

    def check_deadline(self) -> bool:
        """Open a quick-fire vote once its reading time is over, and stop a timed vote once its deadline and
        the grace have passed (both in one call if both times passed, e.g. after a late tick). True if the state
        changed."""
        s = self.session
        if s is None:
            return False
        changed = False
        if s.state == "reading" and s.opens_at and self.clock() >= datetime.fromisoformat(s.opens_at):
            self._open_voting("time")  # no grace before opening: a vote before opens_at is not_open
            changed = True
        if (s.state == "voting" and s.deadline
                and self.clock() >= datetime.fromisoformat(s.deadline) + timedelta(seconds=GRACE_SECONDS)):
            self._stop("time")
            changed = True
        if changed:
            self._changed()
        return changed

    def read_left_ms(self) -> int | None:
        """Milliseconds of reading time left while a quick-fire question is being read, else None."""
        s = self.session
        if s is None or s.state != "reading" or not s.opens_at:
            return None
        return max(0, int((datetime.fromisoformat(s.opens_at) - self.clock()).total_seconds() * 1000))

    def time_left_ms(self) -> int | None:
        s = self.session
        if s is None or s.state != "voting" or not s.deadline:
            return None
        return max(0, int((datetime.fromisoformat(s.deadline) - self.clock()).total_seconds() * 1000))

    # ---- voting ----------------------------------------------------------

    def status_for(self, q: Question) -> str:
        if self.current is None or q.id != self.current.id or self.session is None:
            return "not_current"
        return self.session.state

    def has_voted(self, q: Question, device_id: str | None) -> bool:
        return (
            device_id is not None
            and self.session is not None
            and self.session.question_id == q.id
            and not (q.type == "text" and q.multi)  # several answers: the form stays open (see sent_count)
            and device_id in self.session.votes
        )

    def sent_count(self, q: Question, device_id: str | None) -> int:
        """How many answers this device has sent to the question in play (`multiple: true` text questions)."""
        if device_id is None or self.session is None or self.session.question_id != q.id:
            return 0
        return sum(v.device_id == device_id for v in self.session.votes.values())

    def vote(
        self,
        q: Question,
        *,
        device_id: str,
        session_id: Any,
        option: Any = None,
        options: Any = None,
        text: Any = None,
        send_id: Any = None,
        ip: str | None = None,
    ) -> None:
        self.check_deadline()
        s = self.session
        if s is None or self.current is None or q.id != self.current.id:
            raise VoteError("not_open")
        if session_id != s.id:
            raise VoteError("stale_session")
        if s.state != "voting":
            raise VoteError("not_open")
        if self.named and device_id not in self.players.guests:
            raise VoteError("name_required")
        several = q.type == "text" and q.multi
        if several:
            if not isinstance(send_id, str) or not 1 <= len(send_id) <= 40:
                raise VoteError("invalid")
            if send_id in s.sent_ids.get(device_id, ()):
                return  # the same send again (a retry): already stored
        if not self.device_limiter.allow(device_id) or (ip and not self.ip_limiter.allow(ip)):
            raise VoteError("rate_limited")
        if q.type == "choice" and q.multi:
            if (option is not None or text is not None or not isinstance(options, list)
                    or not 1 <= len(options) <= len(q.options)
                    or any(not isinstance(o, int) or isinstance(o, bool) or not 0 <= o < len(q.options) for o in options)
                    or len(set(options)) != len(options)):
                raise VoteError("invalid")
            vote = Vote(device_id=device_id, at=now_iso(), ip=ip, options=sorted(options))
        elif q.type == "choice":
            if (options is not None or not isinstance(option, int) or isinstance(option, bool)
                    or not 0 <= option < len(q.options)):
                raise VoteError("invalid")
            vote = Vote(device_id=device_id, at=now_iso(), ip=ip, option=option)
        else:
            if options is not None or not isinstance(text, str):
                raise VoteError("invalid")
            cleaned = clean_text(text)
            if not 1 <= len(cleaned) <= TEXT_MAX:
                raise VoteError("invalid")
            vote = Vote(device_id=device_id, at=now_iso(), ip=ip, text=cleaned)
        if several:
            key = vote_key(device_id, self.sent_count(q, device_id) + 1)
            s.sent_ids.setdefault(device_id, set()).add(send_id)
        else:
            key = device_id
            if device_id in s.votes:
                raise VoteError("already_voted")
        s.votes[key] = vote
        if vote.options is not None:
            self.sink.event("vote", session_id=s.id, question_id=q.id, device_id=device_id, ip=ip, options=vote.options)
        else:
            self.sink.event(
                "vote", session_id=s.id, question_id=q.id, device_id=device_id, ip=ip, option=vote.option, text=vote.text
            )
        self._changed()

    def set_name(self, device_id: str, raw: Any, *, ip: str | None = None) -> str:
        if not self.named:
            raise VoteError("not_named")
        name = clean_text(raw) if isinstance(raw, str) else ""
        if not 1 <= len(name) <= NAME_MAX:
            raise VoteError("invalid")
        if not self.device_limiter.allow(device_id) or (ip and not self.ip_limiter.allow(ip)):
            raise VoteError("rate_limited")
        known = self.players.guests.get(device_id)
        if known is not None and known.name != name and not self.can_change_name(device_id):
            raise VoteError("name_locked")
        guest = self.players.set_name(device_id, name, now_iso())
        self.sink.event("name_set", device_id=device_id, name=name, number=guest.number)
        self._changed()
        return name

    def can_change_name(self, device_id: str) -> bool:
        """A guest picks a name freely the first time; after that only on the title page, or when the
        AI turned the name down. Names stay put during the questions (decisions.md Q37)."""
        guest = self.players.guests.get(device_id)
        return guest is None or self.on_title or guest.check == "rejected"

    def names_checked(self, results: list[tuple[str, str, str, str]], seconds: float) -> None:
        for device_id, name, check, reason in results:
            self.players.set_check(device_id, name, check, reason)
        self.players.check_failures = 0
        self.sink.event("names_checked", results=[{"device_id": d, "name": n, "check": c, "reason": r}
                                                  for d, n, c, r in results], seconds=seconds)
        self._changed()

    def name_check_failed(self, reason: str) -> None:
        self.players.check_failures += 1
        self.sink.event("names_check_failed", reason=reason, failures=self.players.check_failures)
        self._changed()

    def display(self, device_id: str) -> str:
        """The name to show for a guest: their name once checked, else "Guest N". "" if they have no name."""
        shown = self.players.shown_name(device_id, self.show_unchecked_names)
        if shown is not None:
            return shown
        guest = self.players.guests.get(device_id)
        if guest is None:
            return ""
        return ui_strings(self.qfile.language)["guest_n"][0].replace("{n}", str(guest.number))

    def ranking(self) -> list[dict]:
        if self._ranking is None or self._ranking[0] != self.v:
            ids = {q.id for q in self.qfile.questions if q.type in ("choice", "text")}
            answers = ({q.id: q.answers if q.multi else q.answer for q in self.qfile.questions if q.is_quiz}
                       if self.qfile.has_quiz else None)
            rows = self.players.ranking(ids, answers)
            for place, row in enumerate(rows, 1):
                row["place"] = place
                row["name"] = self.display(row["device_id"])
            self._ranking = (self.v, rows)
        return self._ranking[1]

    def quiz_result(self, q: Question, device_id: str) -> dict | None:
        """This device's result for a quiz question, once the round is stopped; else None."""
        s = self.session
        if not q.is_quiz or s is None or s.question_id != q.id or s.state != "stopped":
            return None
        v = s.votes.get(device_id)
        answered = v is not None and (v.options if q.multi else v.option) is not None
        result = {"answered": answered, "correct": answered and q.is_correct(v.option, v.options),
                  "seconds": seconds_between(s.started_at, v.at) if answered and s.started_at else None}
        if q.multi:
            sep = "、" if self.qfile.language == "zh-TW" else ", "
            result["answer"] = sep.join(self._lettered(q, j) for j in q.answers)
            if self.qfile.math:
                rich: list[dict] = []
                for j in q.answers:
                    if rich:
                        rich.append({"t": sep})
                    if q.lettered and j in q.picture_only:
                        rich.append({"t": letter(j)})
                        continue
                    if q.lettered:
                        rich.append({"t": f"{letter(j)} · "})
                    rich += self.qfile.rich_of(q.options[j]) or []
                result["answer_rich"] = rich
        else:
            result["answer"] = q.options[q.answer]
            if q.lettered:
                result["letter"] = letter(q.answer)
            if self.qfile.math:
                result["answer_rich"] = self.qfile.rich_of(q.options[q.answer])
        if self.named:
            row = next((r for r in self.ranking() if r["device_id"] == device_id), None)
            if row is not None:
                result["place"] = row["place"]
                result["points"] = row["points"]
        return result

    @staticmethod
    def _lettered(q: Question, j: int) -> str:
        """An option as named in a select-all quiz result: "A · Red" when lettered, just "C" if picture-only."""
        if not q.lettered:
            return q.options[j]
        return letter(j) if j in q.picture_only else f"{letter(j)} · {q.options[j]}"

    # ---- results ---------------------------------------------------------

    def results(self, s: Session, q: Question, *, shown_only: bool = False) -> dict:
        """Counts (choice) or terms and themes (text). shown_only: leave out text answers still waiting for the
        AI check, so their words never reach the projector (answer lists, `word_cloud: false`)."""
        if q.type == "choice":
            counts = [0] * len(q.options)
            for v in s.votes.values():
                if v.options is not None:
                    for o in v.options:
                        if 0 <= o < len(counts):
                            counts[o] += 1
                elif v.option is not None and 0 <= v.option < len(counts):
                    counts[v.option] += 1
            return {"counts": counts}
        answers = self.answers(s)
        if shown_only:
            answers = [a for a in answers if not a["pending"]]
        texts = [a["text"] for a in answers]
        if s.grouping is None:
            return {"terms": raw_terms(texts, s.hidden_terms), "themes": [], "source": "raw", "moderated": 0}
        # AI terms for the answers the last grouping covered; answers that came in since then show raw
        # until the next call. Counts always come from the server, never from the model.
        counts: dict[str, int] = {}
        theme_of: dict[str, str | None] = {}
        lines_of = {t["label"]: term_lines(t) for t in s.grouping["terms"]}
        moderated = 0
        for a in answers:
            if a["moderated"]:
                moderated += 1
                continue
            counts[a["term"]] = counts.get(a["term"], 0) + 1
            theme_of.setdefault(a["term"], a["theme"] or None)
        terms = [{"label": t, "lines": lines_of.get(t, [t]), "count": n, "hidden": t in s.hidden_terms}
                 for t, n in counts.items()]
        terms.sort(key=lambda t: (-t["count"], t["label"]))
        theme_counts: dict[str, int] = {}
        for t in terms:
            th = theme_of[t["label"]]
            if th and not t["hidden"]:
                theme_counts[th] = theme_counts.get(th, 0) + t["count"]
        themes = [{"label": th, "count": n} for th, n in theme_counts.items() if n > 0]
        themes.sort(key=lambda t: (-t["count"], t["label"]))
        return {"terms": terms, "themes": themes, "source": "ai", "moderated": moderated}

    @staticmethod
    def _text_votes(s: Session) -> list[Vote]:
        # Insertion order: answer i is "a{i+1}" in grouping calls, so this order must never change.
        return [v for v in s.votes.values() if v.text]

    def text_answers(self, s: Session) -> list[str]:
        return [v.text for v in self._text_votes(s) if v.text]

    def answers(self, s: Session) -> list[dict]:
        """Text answers, oldest first, with their term/theme and whether they are hidden.

        moderated: hidden by the AI moderation pass (never with `ai_moderation: false`); hidden: moderated, its
        term was hidden by the presenter, or the presenter hid the answer itself. pending: still waiting for the
        AI check (a grouping pass that covers it), also while the AI itself is still being checked at start; False
        when there is no check to wait for (moderation off, no AI, or grouping gave up for this round), so nothing
        gets stuck.
        """
        g = s.grouping
        moderate = self.qfile.ai_moderation
        checking = moderate and self.ai_available is not False and s.ai_failures < MAX_FAILURES  # None: still being checked
        covered = g["covered"] if g else 0
        rank_of = {aid: n + 1 for n, aid in enumerate(s.sorting["order"])} if s.sorting else {}
        picked = s.sorting["picked"] if s.sorting else 0
        term_of: dict[str, tuple[str, str]] = {}
        if g:
            for t in g["terms"]:
                for aid in t["ids"]:
                    term_of[aid] = (t["label"], t["theme"])
        out = []
        for i, v in enumerate(self._text_votes(s)):
            aid = f"a{i + 1}"
            reason = g["hidden"].get(aid) if g and moderate else None
            term, theme = term_of.get(aid, (raw_term(v.text or ""), ""))
            moderated = reason is not None
            rank = rank_of.get(aid)
            out.append({"id": aid, "device_id": v.device_id, "rank": rank, "picked": rank is not None and rank <= picked,
                        "text": v.text, "at": v.at, "term": "" if moderated else term, "theme": "" if moderated else theme,
                        "moderated": moderated, "reason": reason or "",
                        "hidden": moderated or term in s.hidden_terms or aid in s.hidden_answers,
                        "pending": checking and i >= covered})
        return out

    def set_grouping(self, s: Session, result: dict, seconds: float) -> None:
        s.grouping = result
        s.ai_failures = 0
        self.sink.event("grouping_done", session_id=s.id, covered=result["covered"], terms=len(result["terms"]),
                        themes=len(result["themes"]), hidden=len(result["hidden"]), seconds=seconds)
        self._changed()
        self._rewrite_left_rows(s)

    def grouping_failed(self, s: Session, reason: str) -> None:
        s.ai_failures += 1
        self.sink.event("grouping_failed", session_id=s.id, reason=reason, failures=s.ai_failures)
        self._changed()

    def set_sorting(self, s: Session, result: dict, seconds: float, covered: int | None = None) -> None:
        """covered (answer lists only): how many text answers, by index, the sort saw; later ones ask for
        another sort. A good sort also ends a run of failed ones there."""
        if covered is not None:
            result = {**result, "covered": covered}
            s.sort_failures = 0
        s.sorting = result
        self.sink.event("sorting_done", session_id=s.id, answers=len(result["order"]), picked=result["picked"],
                        brief=result["brief"], seconds=seconds)
        self._changed()
        self._rewrite_left_rows(s)

    def _rewrite_left_rows(self, s: Session) -> None:
        """A round the presenter left got its final grouping or sort afterwards (grouping.Grouper.wanted_left):
        its CSV rows, written when it was left, are written again with it, so the round has them once."""
        if self.kept.get(s.question_id) is not s:
            return  # the live round: it gets its rows when it ends
        i = self.qfile.index_of(s.question_id)
        q = self.qfile.questions[i] if i is not None else None
        self.sink.forget_session_rows(s.id)
        self._write_session_csv(s, q, "navigate", self.results(s, q) if q else {})

    def sorting_failed(self, s: Session, reason: str) -> None:
        s.sort_failures += 1
        self.sink.event("sorting_failed", session_id=s.id, reason=reason, failures=s.sort_failures)
        self._changed()

    def sort_status(self, s: Session, q: Question) -> str | None:
        """None: no sort for this round (no sort_answers, nothing to sort, or no AI); otherwise "pending", "done"
        or "failed". Word clouds sort once after Stop. Answer lists (`word_cloud: false`) also sort while voting:
        "pending" when shown answers came after the last sort and a call is running or due (LIVE_SORT_GAP after
        the last one started; after Stop at once), else "done"."""
        if not q.sort_answers or self.ai_available is False:
            return None
        if q.word_cloud:
            if s.state != "stopped" or not self._text_votes(s):
                return None
            if s.sorting is not None:
                return "done"
            return "failed" if s.sort_failures >= MAX_SORT_TRIES else "pending"
        covered = s.sorting.get("covered", 0) if s.sorting else 0
        new = any(i >= covered and not a["pending"] and not a["moderated"] for i, a in enumerate(self.answers(s)))
        if new and s.state in ("voting", "stopped"):
            if s.sort_failures >= MAX_SORT_TRIES:
                return "failed"
            if s.state == "stopped" or self.sort_busy or time.monotonic() - self.last_sort_start >= LIVE_SORT_GAP:
                return "pending"
        return "done" if s.sorting is not None else None

    # ---- persistence -----------------------------------------------------

    def snapshot(self) -> dict:
        return {
            "saved_at": now_iso(),
            "presenter_key": self.presenter_key,
            "run_secret": self.run_secret.hex(),
            "question_file": self.question_file,
            "language": self.qfile.language,  # so a report made later uses the talk's language (report.py)
            "title": self.qfile.title,
            "generated_code": self.generated_code,
            "current_index": self.current_index,
            "current_question_id": self.current.id if self.current else None,
            "session_counter": self.session_counter,
            "public_url": self.public_url,
            "session": self.session.to_dict() if self.session else None,
            "kept": [k.to_dict() for k in sorted(self.kept.values(), key=lambda k: k.id)],
            "players": self.players.to_dict(),
        }
