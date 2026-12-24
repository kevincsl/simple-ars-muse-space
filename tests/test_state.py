import pytest

from simple_ars.questions import parse_questions
from simple_ars.state import ActionError, Engine, VoteError, make_token

from conftest import SAMPLE, make_engine


def act(e, action, **kw):
    e.action(action, e.session.id, **kw)


def vote(e, device, **kw):
    q = e.current
    e.vote(q, device_id=device, session_id=e.session.id, **kw)


def test_starts_idle_on_first_question(engine):
    assert engine.current.id == "q1"
    assert engine.session.state == "idle"
    assert engine.session.id == 1


def test_full_cycle(engine):
    act(engine, "start")
    assert engine.session.state == "voting"
    vote(engine, "d1", option=0)
    vote(engine, "d2", option=2)
    act(engine, "stop")
    assert engine.session.state == "stopped"
    assert engine.results(engine.session, engine.current) == {"counts": [1, 0, 1]}
    act(engine, "clear")
    assert engine.session.state == "idle" and engine.session.id == 2 and not engine.session.votes


@pytest.mark.parametrize(
    "setup, action",
    [
        ([], "stop"),
        ([], "clear"),
        (["start"], "start"),
        (["start"], "next"),
        (["start"], "prev"),
        (["start"], "clear"),
        (["start", "stop"], "start"),
        (["start", "stop"], "stop"),
    ],
)
def test_disallowed_actions(engine, setup, action):
    for a in setup:
        act(engine, a)
    before = (engine.session.id, engine.session.state, engine.current_index, engine.v)
    with pytest.raises(ActionError) as ei:
        act(engine, action)
    assert ei.value.code == "not_allowed"
    assert (engine.session.id, engine.session.state, engine.current_index, engine.v) == before


def test_next_hidden_on_last(engine):
    act(engine, "next")
    act(engine, "next")
    with pytest.raises(ActionError):
        act(engine, "next")


def test_stale_session_id_rejected(engine):
    old = engine.session.id
    act(engine, "next")
    with pytest.raises(ActionError) as ei:
        engine.action("next", old)  # double tap on Next must not skip two questions
    assert ei.value.code == "stale"
    assert engine.current_index == 1


def test_unknown_action(engine):
    with pytest.raises(ActionError) as ei:
        act(engine, "explode")
    assert ei.value.code == "invalid"


def test_prev_then_next_brings_back_the_stopped_round(engine, sink):
    act(engine, "start")
    vote(engine, "d1", option=1)
    act(engine, "stop")
    act(engine, "next")
    q2_round = engine.session.id
    act(engine, "prev")
    assert engine.current.id == "q1"
    assert engine.session.id == 1 and engine.session.state == "stopped"
    assert [v.option for v in engine.session.votes.values()] == [1]
    assert sink.events[-1] == {"type": "session_returned", "session_id": 1, "question_id": "q1"}
    ended = [(x["session_id"], x["reason"]) for x in sink.events if x["type"] == "session_ended"]
    assert ended == [(1, "navigate"), (2, "navigate")]  # written on leaving (q2's round never opened: no row) ...
    assert sink.csv["sessions.csv"] == [] and sink.csv["answers.csv"] == []  # ... and taken out again on return
    act(engine, "next")
    assert engine.session.id == q2_round and engine.session.state == "idle"
    assert sink.snapshot["session"]["id"] == q2_round
    assert [k["id"] for k in sink.snapshot["kept"]] == [1]


def test_clear_on_a_returned_round_starts_new(engine, sink):
    act(engine, "start")
    vote(engine, "d1", option=1)
    act(engine, "stop")
    act(engine, "next"); act(engine, "prev")
    act(engine, "clear")
    assert engine.session.id == 3 and engine.session.state == "idle" and not engine.session.votes
    act(engine, "start")
    vote(engine, "d1", option=1)  # same phone may vote again in the new round
    act(engine, "stop")
    engine.shutdown()
    assert [r[0] for r in sink.csv["sessions.csv"]] == [1, 3]
    assert [r[0] for r in sink.csv["answers.csv"]] == [1, 3]


def test_title_page_and_back_brings_back_the_first_round(engine):
    act(engine, "start")
    vote(engine, "d1", option=0)
    act(engine, "stop")
    act(engine, "prev")
    assert engine.on_title and engine.session is None
    engine.action("next", None)
    assert engine.session.id == 1 and engine.session.state == "stopped" and len(engine.session.votes) == 1


OPENS_NOW = SAMPLE.replace("    title: Second?\n", "    title: Second?\n    time_limit: [0, 0]\n")


def test_returning_to_opens_now_with_data_does_not_restart(sink):
    e = make_engine(OPENS_NOW, sink)
    act(e, "next")
    assert e.current.id == "q2" and e.session.state == "voting"
    vote(e, "d1", text="hello")
    act(e, "stop")
    sid = e.session.id
    act(e, "prev"); act(e, "next")
    assert e.session.id == sid and e.session.state == "stopped" and len(e.session.votes) == 1
    act(e, "next"); act(e, "prev")
    assert e.session.id == sid and e.session.state == "stopped"


def test_previous_onto_untouched_opens_now_opens_voting(sink):
    e = make_engine(OPENS_NOW, sink)
    act(e, "next"); act(e, "stop"); act(e, "next")  # q3
    e.kept.pop("q2")  # as if q2 had never been shown (e.g. after a rebuild that dropped its round)
    act(e, "prev")
    assert e.current.id == "q2" and e.session.state == "voting" and e.session.deadline is None


def test_previous_onto_quick_fire_starts_nothing(engine_quick):
    e = engine_quick
    act(e, "start_now"); act(e, "stop"); act(e, "next")  # q2 reading
    act(e, "start_now"); act(e, "stop"); act(e, "next")  # q3
    e.kept.pop("q2")  # never shown
    act(e, "prev")
    assert e.current.id == "q2" and e.session.state == "idle" and e.read_left_ms() is None
    act(e, "prev")  # q1's round comes back stopped: not read again
    assert e.current.id == "q1" and e.session.state == "stopped" and e.read_left_ms() is None


def test_next_onto_a_kept_idle_quick_fire_round_reads(engine_quick):
    e = engine_quick
    act(e, "start_now"); act(e, "stop"); act(e, "next")
    act(e, "start_now"); act(e, "stop"); act(e, "next")  # q3
    e.kept.pop("q2")
    act(e, "prev")  # q2 idle, new round
    sid = e.session.id
    act(e, "prev"); act(e, "next")  # q2's idle round comes back by Next: read as on a first arrival
    assert e.session.id == sid and e.session.state == "reading" and e.read_left_ms() == 10000


def test_every_round_is_written_exactly_once(engine, sink):
    act(engine, "start"); vote(engine, "d1", option=0); act(engine, "stop")
    act(engine, "next"); act(engine, "start"); vote(engine, "d1", text="hi"); act(engine, "stop")
    act(engine, "next"); act(engine, "start"); act(engine, "stop")
    act(engine, "prev")  # back on q2 (live, its rows taken out again); q1 and q3 kept with their rows
    assert sorted(r[0] for r in sink.csv["sessions.csv"]) == [1, 3]
    engine.shutdown()
    assert sorted(r[0] for r in sink.csv["sessions.csv"]) == [1, 2, 3]
    assert sorted(r[0] for r in sink.csv["answers.csv"]) == [1, 2]
    assert [r[6] for r in sorted(sink.csv["sessions.csv"])] == ["navigate", "shutdown", "navigate"]
    engine.shutdown()  # a second call writes nothing again
    assert len(sink.csv["sessions.csv"]) == 3


def test_return_then_clear_writes_each_round_once(engine, sink):
    act(engine, "start"); vote(engine, "d1", option=0); act(engine, "stop")
    act(engine, "next"); act(engine, "prev"); act(engine, "next"); act(engine, "prev")
    act(engine, "clear")
    act(engine, "start"); vote(engine, "d1", option=1); act(engine, "stop")
    engine.shutdown()
    assert [(r[0], r[6]) for r in sink.csv["sessions.csv"]] == [(1, "clear"), (3, "shutdown")]
    assert [r[0] for r in sink.csv["answers.csv"]] == [1, 3]


def test_moving_past_a_round_writes_its_rows_at_once(engine, sink):
    """A crash (no shutdown) after Stop and Next must not lose the round."""
    act(engine, "start"); vote(engine, "d1", option=2); act(engine, "stop")
    act(engine, "next")
    assert [(r[0], r[6]) for r in sink.csv["sessions.csv"]] == [(1, "navigate")]
    assert [r[0] for r in sink.csv["answers.csv"]] == [1]


def test_one_vote_per_device_per_session(engine):
    act(engine, "start")
    vote(engine, "d1", option=0)
    with pytest.raises(VoteError) as ei:
        vote(engine, "d1", option=1)
    assert ei.value.code == "already_voted"


def test_vote_before_start_or_after_stop(engine):
    with pytest.raises(VoteError) as ei:
        vote(engine, "d1", option=0)
    assert ei.value.code == "not_open"
    act(engine, "start")
    act(engine, "stop")
    with pytest.raises(VoteError) as ei:
        vote(engine, "d1", option=0)
    assert ei.value.code == "not_open"


def test_vote_with_stale_session(engine):
    act(engine, "start")
    old = engine.session.id
    act(engine, "stop")
    act(engine, "clear")
    act(engine, "start")
    with pytest.raises(VoteError) as ei:
        engine.vote(engine.current, device_id="d1", session_id=old, option=0)
    assert ei.value.code == "stale_session"


def test_vote_on_non_current_question(engine):
    act(engine, "start")
    q3 = engine.qfile.questions[2]
    with pytest.raises(VoteError) as ei:
        engine.vote(q3, device_id="d1", session_id=engine.session.id, option=0)
    assert ei.value.code == "not_open"


@pytest.mark.parametrize("option", [-1, 3, "1", None, True, 1.0])
def test_invalid_option(engine, option):
    act(engine, "start")
    with pytest.raises(VoteError) as ei:
        vote(engine, "d1", option=option)
    assert ei.value.code == "invalid"


def test_text_votes(engine):
    act(engine, "next")
    act(engine, "start")
    vote(engine, "d1", text="  cheap   and\nfast  ")
    assert engine.session.votes["d1"].text == "cheap and fast"
    vote(engine, "d2", text="x" * 140)
    for bad in ["", "   ", "x" * 141, None, 5]:
        with pytest.raises(VoteError) as ei:
            vote(engine, "d3", text=bad)
        assert ei.value.code == "invalid"


def test_device_rate_limit(engine):
    act(engine, "start")
    for _ in range(10):
        with pytest.raises(VoteError):
            vote(engine, "d1", option=9)  # invalid, but counts towards the cap
    with pytest.raises(VoteError) as ei:
        vote(engine, "d1", option=0)
    assert ei.value.code == "rate_limited"


def test_tokens_stable_and_distinct(engine):
    t = [engine.token_for(q.id) for q in engine.qfile.questions]
    assert len(set(t)) == 3 and all(len(x) == 8 for x in t)
    assert t[0] == make_token(b"s" * 32, "q1")
    assert engine.question_by_token(t[1]).id == "q2"


def test_join_code_uses_the_file_code_or_a_made_up_one(engine):
    assert engine.qfile.code is None and engine.join_code == engine.generated_code
    assert len(engine.join_code) == 4 and engine.join_code.isdigit()
    assert engine.snapshot()["generated_code"] == engine.generated_code
    engine.qfile = type(engine.qfile)(**{**vars(engine.qfile), "code": "2468"})
    assert engine.join_code == "2468"


def test_events_and_state_written(engine, sink):
    act(engine, "start")
    vote(engine, "d1", option=0)
    act(engine, "stop")
    act(engine, "next")
    types = [e["type"] for e in sink.events]
    assert types == ["run_started", "left_title_page", "session_started", "voting_started", "vote", "voting_stopped",
                     "round_recorded", "session_ended", "session_started"]
    assert sink.events[7]["reason"] == "navigate" and sink.events[7]["results"] == {"counts": [1, 0, 0]}
    assert sink.snapshot["current_question_id"] == "q2"
    assert sink.snapshot["kept"][0]["id"] == 1  # q1's round is kept, and its rows are already written
    row = sink.csv["sessions.csv"][0]
    assert row[1] == "q1" and row[7] == 1 and "A: 1" in row[8]


def test_hide_term_only_for_text(engine):
    act(engine, "start")
    with pytest.raises(ActionError):
        act(engine, "hide_term", term="x")


def test_shutdown_logs_session_but_keeps_state(engine, sink):
    act(engine, "start")
    vote(engine, "d1", option=0)
    saved = sink.snapshot
    engine.shutdown()
    assert sink.events[-2]["type"] == "session_ended" and sink.events[-2]["reason"] == "shutdown"
    assert sink.snapshot is saved and saved["session"]["state"] == "voting"
    assert sink.csv["sessions.csv"][0][6] == "shutdown"


def test_raw_cloud_merges_identical_answers(engine):
    act(engine, "next")
    act(engine, "start")
    for i, t in enumerate(["Cheap", "cheap ", "ＣＨＥＡＰ", "便宜", "a very long answer that goes past twenty chars"]):
        vote(engine, f"d{i}", text=t)
    terms = engine.results(engine.session, engine.current)["terms"]
    assert terms[0] == {"label": "cheap", "lines": ["cheap"], "count": 3, "hidden": False}
    assert {"label": "便宜", "lines": ["便宜"], "count": 1, "hidden": False} in terms
    assert any(t["label"] == "a very long answer t…" for t in terms)
    act(engine, "hide_term", term="cheap")
    terms = engine.results(engine.session, engine.current)["terms"]
    assert terms[0]["hidden"] is True
    ans = engine.answers(engine.session)
    assert [a["hidden"] for a in ans].count(True) == 3
    act(engine, "unhide_term", term="cheap")
    assert engine.results(engine.session, engine.current)["terms"][0]["hidden"] is False


def test_text_session_csv(engine, sink):
    act(engine, "next")
    act(engine, "start")
    vote(engine, "d1", text="Cheap")
    vote(engine, "d2", text="cheap")
    act(engine, "hide_term", term="cheap")
    act(engine, "stop")
    act(engine, "clear")
    assert "cheap: 2" in sink.csv["sessions.csv"][0][8]
    rows = sink.csv["answers.csv"]
    assert len(rows) == 2 and rows[0][5] == "cheap" and rows[0][7] == "yes"


def test_hide_term_not_in_idle(engine):
    act(engine, "next")
    with pytest.raises(ActionError):
        act(engine, "hide_term", term="x")


def test_title_page(qfile, sink):
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.start()
    assert e.on_title and e.current is None and e.session is None
    assert sink.snapshot["current_question_id"] is None
    q1 = qfile.questions[0]
    assert e.status_for(q1) == "not_current"
    with pytest.raises(VoteError):
        e.vote(q1, device_id="d1", session_id=None, option=0)
    for bad in ("prev", "start", "stop", "clear"):
        with pytest.raises(ActionError) as ei:
            e.action(bad, None)
        assert ei.value.code == "not_allowed"
    e.action("next", None)
    assert e.current.id == "q1" and e.session.id == 1
    with pytest.raises(ActionError) as ei:
        e.action("next", None)  # double tap on the title page's Next
    assert ei.value.code == "stale"
    e.action("prev", 1)  # Previous from the first question goes back to the title page
    assert e.on_title and e.session is None
    with pytest.raises(ActionError) as ei:
        e.action("prev", 1)
    assert ei.value.code == "stale"


# ---- sort_answers ------------------------------------------------------------

def stop_with_answers(e, texts):
    act(e, "next")  # q2, the text question
    act(e, "start")
    for i, t in enumerate(texts):
        vote(e, f"d{i}", text=t)
    act(e, "stop")


SORTED = {"order": ["a3", "a1", "a2"], "picked": 1, "brief": "Best first"}


def test_answers_carry_rank_and_picked(engine_sorting):
    e = engine_sorting
    stop_with_answers(e, ["x", "y", "z"])
    e.set_sorting(e.session, SORTED, seconds=1.0)
    a = e.answers(e.session)
    assert [(x["id"], x["rank"], x["picked"]) for x in a] == [("a1", 2, False), ("a2", 3, False), ("a3", 1, True)]


def test_answers_unranked_without_sort(engine_sorting):
    e = engine_sorting
    stop_with_answers(e, ["x"])
    assert [(x["id"], x["rank"], x["picked"]) for x in e.answers(e.session)] == [("a1", None, False)]


def test_sort_status(engine_sorting, engine):
    e = engine_sorting
    act(e, "next")
    act(e, "start")
    vote(e, "d1", text="x")
    assert e.sort_status(e.session, e.current) is None  # voting
    act(e, "stop")
    assert e.sort_status(e.session, e.current) == "pending"
    e.ai_available = False
    assert e.sort_status(e.session, e.current) is None
    e.ai_available = True
    e.sorting_failed(e.session, "boom")
    assert e.sort_status(e.session, e.current) == "pending"
    e.sorting_failed(e.session, "boom")
    assert e.sort_status(e.session, e.current) == "failed"
    e.set_sorting(e.session, {"order": ["a1"], "picked": 0, "brief": "b"}, seconds=1.0)
    assert e.sort_status(e.session, e.current) == "done"
    act(e, "clear")
    act(e, "start")
    act(e, "stop")
    assert e.sort_status(e.session, e.current) is None  # no answers
    stop_with_answers(engine, ["x"])
    assert engine.sort_status(engine.session, engine.current) is None  # no sort_answers


def test_sorting_survives_snapshot_round_trip(engine_sorting):
    from simple_ars.state import Session

    e = engine_sorting
    stop_with_answers(e, ["x", "y", "z"])
    e.sorting_failed(e.session, "boom")
    e.set_sorting(e.session, SORTED, seconds=1.0)
    back = Session.from_dict(e.session.to_dict())
    assert back.sorting == SORTED and back.sort_failures == 1
    assert Session.from_dict({**e.session.to_dict(), "sorting": None}).sorting is None
    old = e.session.to_dict()
    del old["sorting"], old["sort_failures"]
    assert Session.from_dict(old).sort_failures == 0


def test_answers_csv_has_rank(engine_sorting, sink):
    e = engine_sorting
    stop_with_answers(e, ["x", "y", "z"])
    e.set_sorting(e.session, SORTED, seconds=1.0)
    act(e, "clear")
    assert [r[8] for r in sink.csv["answers.csv"]] == [2, 3, 1]


def test_answers_csv_rank_blank_without_sort(engine, sink):
    stop_with_answers(engine, ["x"])
    act(engine, "clear")
    assert sink.csv["answers.csv"][0][8] == ""


# ---- named mode: names, records, scoreboard, CSVs ----

def named_round(e, *who):
    """Start the current round, let each (device, option) vote, stop."""
    act(e, "start")
    for device, option in who:
        e.vote(e.current, device_id=device, session_id=e.session.id, option=option)
    act(e, "stop")


def test_set_name_only_in_named_runs(engine, engine_named):
    with pytest.raises(VoteError) as err:
        engine.set_name("d1", "Amy")
    assert err.value.code == "not_named"
    assert engine_named.set_name("d1", "  Amy  ") == "Amy"
    for bad in ("", "   ", "x" * 21, 5):
        with pytest.raises(VoteError) as err:
            engine_named.set_name("d2", bad)
        assert err.value.code == "invalid"
    assert engine_named.sink.events[-1]["type"] == "name_set"


def test_name_locked_during_questions(engine_named):
    e = engine_named  # standing on q1
    assert e.set_name("d1", "Amy") == "Amy"  # a newcomer may pick a name at any time
    assert e.set_name("d1", "Amy") == "Amy"  # sending the same name again is harmless
    with pytest.raises(VoteError) as err:
        e.set_name("d1", "Amelia")
    assert err.value.code == "name_locked"
    assert e.players.guests["d1"].name == "Amy" and not e.can_change_name("d1")
    assert e.can_change_name("d2")  # not joined yet
    e.names_checked([("d1", "Amy", "rejected", "rude")], 0.1)
    assert e.can_change_name("d1") and e.set_name("d1", "Amelia") == "Amelia"  # turned down: pick another
    act(e, "prev")  # back on the title page: anyone may change
    assert e.set_name("d1", "Mia") == "Mia"


def test_vote_needs_a_name(engine_named):
    e = engine_named
    act(e, "start")
    with pytest.raises(VoteError) as err:
        e.vote(e.current, device_id="d1", session_id=e.session.id, option=0)
    assert err.value.code == "name_required"
    e.set_name("d1", "Amy")
    e.vote(e.current, device_id="d1", session_id=e.session.id, option=0)


def test_record_once_unless_cleared(engine_named):
    e = engine_named
    e.set_name("d1", "Amy"); e.set_name("d2", "Bo")
    named_round(e, ("d1", 0))
    assert set(e.players.records["q1"]["entries"]) == {"d1"}
    act(e, "next"); act(e, "prev")  # q1's round comes back, stopped: not recorded again
    assert e.session.state == "stopped"
    assert set(e.players.records["q1"]["entries"]) == {"d1"} and e.players.records["q1"]["session_id"] == 1
    act(e, "clear")
    assert "q1" not in e.players.records
    named_round(e, ("d2", 1))
    assert set(e.players.records["q1"]["entries"]) == {"d2"}


def test_records_are_kept_in_anonymous_runs_too(engine):
    act(engine, "start")
    engine.vote(engine.current, device_id="d1", session_id=engine.session.id, option=0)
    act(engine, "stop")
    assert set(engine.players.records["q1"]["entries"]) == {"d1"}


def test_scoreboard_has_no_voting(engine_named):
    e = engine_named
    for _ in range(3):
        act(e, "next")
    assert e.current.type == "scoreboard"
    with pytest.raises(ActionError) as err:
        act(e, "start")
    assert err.value.code == "not_allowed"
    act(e, "prev"); act(e, "next")


def test_scores_csv_written_on_scoreboard_and_shutdown(engine_named, sink):
    e = engine_named
    e.set_name("d1", "Amy")
    named_round(e, ("d1", 0))
    for _ in range(3):
        act(e, "next")
    assert sink.files["scores.csv"][0] == ["place", "name", "device_id", "points", "answered", "correct",
                                         "total_seconds"]
    assert sink.files["scores.csv"][1][:2] == [1, "Amy"]
    del sink.files["scores.csv"]
    e.shutdown()
    assert sink.files["scores.csv"][1][:2] == [1, "Amy"]


def test_anonymous_run_writes_no_names_or_scores(engine, sink):
    engine.shutdown()
    assert sink.files == {}


def test_answers_csv_choice_rows_have_name_seconds_option(engine_named, sink):
    e = engine_named
    e.set_name("d1", "Amy")
    named_round(e, ("d1", 1))
    act(e, "clear")
    row = sink.csv["answers.csv"][0]
    assert row[:2] == [1, "q1"] and row[3:5] == ["d1", "B"]
    assert row[5:9] == ["", "", "", ""]
    assert row[9] == "Amy" and isinstance(row[10], float) and row[11] == 2


def test_answers_csv_anonymous_has_blank_name(engine, sink):
    act(engine, "next")
    act(engine, "start")
    engine.vote(engine.current, device_id="d1", session_id=engine.session.id, text="cheap")
    act(engine, "stop"); act(engine, "clear")
    row = sink.csv["answers.csv"][0]
    assert row[4] == "cheap" and row[9] == "" and isinstance(row[10], float) and row[11] == ""


def test_names_csv_has_history(engine_named, sink):
    e = engine_named
    act(e, "prev")  # renaming is allowed on the title page
    e.set_name("d1", "Amy"); e.set_name("d1", "Amelia")
    e.shutdown()
    header, *rows = sink.files["names.csv"]
    assert header == ["device_id", "guest_number", "name", "check", "reason", "set_at", "current"]
    assert [(r[2], r[6]) for r in rows] == [("Amy", ""), ("Amelia", "yes")]


def test_display_falls_back_to_guest_number(engine_named):
    e = engine_named
    e.set_name("d1", "Amy")
    assert e.display("d1") == "Audience 1" and e.display("nobody") == ""
    e.ai_available = False
    assert e.names_unchecked and e.display("d1") == "Amy"
    e.ai_available = True
    e.names_checked([("d1", "Amy", "ok", "")], 1.0)
    assert e.display("d1") == "Amy"


def test_names_check_failures_make_names_unchecked(engine_named):
    e = engine_named
    e.ai_available = True
    for _ in range(3):
        e.name_check_failed("timeout")
    assert e.names_unchecked
    e.names_checked([], 1.0)
    assert not e.names_unchecked


def test_name_check_off_shows_names_at_once_without_warning(engine_no_check):
    e = engine_no_check
    e.ai_available = True
    e.set_name("d1", "Amy")
    assert e.display("d1") == "Amy" and e.players.lobby(e.show_unchecked_names) == ["Amy"]
    assert not e.names_unchecked  # the presenter chose this: no "Names are not being checked" warning
    e.ai_available = False
    assert not e.names_unchecked and e.display("d1") == "Amy"


def test_ai_off_names_not_unchecked(engine_named):
    e = engine_named  # ai_moderation is on in the file
    e.ai_off, e.ai_available = True, False
    e.set_name("d1", "Amy")
    assert e.names_unchecked is False  # AI was left off on purpose: no warning
    assert e.show_unchecked_names is True
    assert e.display("d1") == "Amy" and e.players.lobby(e.show_unchecked_names) == ["Amy"]


def test_ai_off_no_sort(engine_sorting):
    e = engine_sorting
    e.ai_off, e.ai_available = True, False
    stop_with_answers(e, ["x", "y"])
    assert e.sort_status(e.session, e.current) is None  # nothing to wait for, nothing to start


def test_ai_off_names_csv_says_off(engine_named, sink):
    e = engine_named  # ai_moderation is on in the file, but --ai none
    e.ai_off, e.ai_available = True, False
    e.set_name("d1", "Amy")
    e.shutdown()
    header, *rows = sink.files["names.csv"]
    assert [(r[2], r[3]) for r in rows] == [("Amy", "off")]


def test_ranking_cached_per_version(engine_named):
    e = engine_named
    e.set_name("d1", "Amy")
    named_round(e, ("d1", 0))
    first = e.ranking()
    assert e.ranking() is first
    assert (first[0]["place"], first[0]["name"]) == (1, "Audience 1")
    e.bump()
    assert e.ranking() is not first


def test_set_name_is_rate_limited_per_ip(engine_named):
    with pytest.raises(VoteError) as err:
        for i in range(200):
            engine_named.set_name(f"dev{i}", "Amy", ip="1.2.3.4")
    assert err.value.code == "rate_limited"
    engine_named.set_name("other", "Bo", ip="5.6.7.8")  # another address is fine


def test_quiz_result_only_after_stop(engine_quiz):
    e = engine_quiz
    act(e, "start")
    e.vote(e.current, device_id="d1", session_id=e.session.id, option=1)
    assert e.quiz_result(e.current, "d1") is None
    act(e, "stop")
    r = e.quiz_result(e.current, "d1")
    assert r["answered"] is True and r["correct"] is True and r["answer"] == "B"
    assert isinstance(r["seconds"], float)
    assert "place" not in r and "points" not in r


def test_quiz_result_none_without_answer_key(engine):
    named_round(engine, ("d1", 1))
    assert engine.quiz_result(engine.current, "d1") is None


def test_quiz_result_not_answered(engine_quiz):
    e = engine_quiz
    named_round(e, ("d1", 1))
    r = e.quiz_result(e.current, "d2")
    assert r["answered"] is False and r["correct"] is False and r["answer"] == "B"
    assert r["seconds"] is None
    act(e, "clear")
    named_round(e, ("d3", 0))
    assert e.quiz_result(e.current, "d3")["correct"] is False
    assert e.quiz_result(e.current, "d1")["answered"] is False  # this session only


def test_quiz_result_place_points_named_only(engine_quiz, engine_quiz_named):
    named_round(engine_quiz, ("d1", 1))
    assert "place" not in engine_quiz.quiz_result(engine_quiz.current, "d1")
    e = engine_quiz_named
    e.set_name("d1", "Amy")
    e.set_name("d2", "Bo")
    named_round(e, ("d1", 1), ("d2", 0))
    assert e.quiz_result(e.current, "d1")["place"] == 1 and e.quiz_result(e.current, "d1")["points"] == 1
    assert e.quiz_result(e.current, "d2")["place"] == 2 and e.quiz_result(e.current, "d2")["points"] == 0
    r = e.quiz_result(e.current, "d9")
    assert "place" not in r and "points" not in r


def test_answers_csv_correct_column(engine_quiz, sink):
    e = engine_quiz
    named_round(e, ("d1", 1), ("d2", 0))
    act(e, "next")
    act(e, "start")
    e.vote(e.current, device_id="d1", session_id=e.session.id, text="hi")
    act(e, "stop")
    e.shutdown()
    rows = sink.csv["answers.csv"]
    by_dev = {(r[1], r[3]): r for r in rows}
    assert by_dev[("q1", "d1")][12] == "yes" and by_dev[("q1", "d2")][12] == "no"
    assert by_dev[("q2", "d1")][12] == ""


def test_scores_csv_has_correct_column(engine_quiz_named, sink):
    e = engine_quiz_named
    e.set_name("d1", "Amy")
    named_round(e, ("d1", 1))
    e.shutdown()
    assert sink.files["scores.csv"][0] == ["place", "name", "device_id", "points", "answered", "correct", "total_seconds"]
    assert sink.files["scores.csv"][1][3:6] == [1, 1, 1]


# ---- timed questions ----

def test_start_sets_deadline_and_time_left(engine_timed, engine):
    e = engine_timed
    act(e, "start")
    assert e.session.deadline is not None
    assert e.time_left_ms() == 20000
    e.clock.advance(5.5)
    assert e.time_left_ms() == 14500
    act(engine, "start")  # no time_limit
    assert engine.session.deadline is None and engine.time_left_ms() is None


def test_time_stop_after_grace(engine_timed):
    e = engine_timed
    act(e, "start")
    e.clock.advance(20.9)
    assert e.check_deadline() is False and e.session.state == "voting"
    e.clock.advance(0.1)
    v = e.v
    assert e.check_deadline() is True and e.session.state == "stopped" and e.v > v
    stops = [x for x in e.sink.events if x["type"] == "voting_stopped"]
    assert len(stops) == 1 and stops[0]["by"] == "time"


def test_time_stop_records_the_round_in_a_named_run(engine_timed_named):
    n = engine_timed_named
    n.set_name("d1", "Amy")
    act(n, "start")
    vote(n, "d1", option=0)
    n.clock.advance(21)
    assert n.check_deadline() is True
    types = [x["type"] for x in n.sink.events]
    assert types.count("round_recorded") == 1
    assert set(n.players.records["q1"]["entries"]) == {"d1"}


def test_vote_in_grace_is_accepted_after_is_not_open(engine_timed):
    e = engine_timed
    act(e, "start")
    e.clock.advance(20.5)
    vote(e, "d1", option=0)
    e.clock.advance(0.5)
    with pytest.raises(VoteError) as err:
        vote(e, "d2", option=1)
    assert err.value.code == "not_open"
    assert e.session.state == "stopped"


def test_time_stop_then_presenter_stop_is_not_allowed(engine_timed):
    e = engine_timed
    act(e, "start")
    e.clock.advance(21)
    e.check_deadline()
    with pytest.raises(ActionError) as err:
        act(e, "stop")
    assert err.value.code == "not_allowed"
    assert len([x for x in e.sink.events if x["type"] == "voting_stopped"]) == 1


def test_presenter_stop_early(engine_timed):
    e = engine_timed
    act(e, "start")
    e.clock.advance(3)
    act(e, "stop")
    assert [x for x in e.sink.events if x["type"] == "voting_stopped"][-1]["by"] == "presenter"
    e.clock.advance(100)
    assert e.check_deadline() is False


def test_clear_and_start_gives_fresh_deadline(engine_timed):
    e = engine_timed
    act(e, "start")
    act(e, "stop")
    act(e, "clear")
    e.clock.advance(100)
    act(e, "start")
    assert e.time_left_ms() == 20000


# ---- quick-fire questions ----

def events(e, type_):
    return [x for x in e.sink.events if x["type"] == type_]


def test_next_onto_quick_fire_starts_reading(engine_quick):
    e = engine_quick  # Next from the title page
    assert e.current.id == "q1" and e.session.state == "reading"
    assert e.read_left_ms() == 10000 and e.time_left_ms() is None
    assert events(e, "reading_started")[-1]["question_id"] == "q1"
    e.clock.advance(4)
    assert e.read_left_ms() == 6000
    act(e, "start_now"); act(e, "stop"); act(e, "next")  # Next from a question
    assert e.current.id == "q2" and e.session.state == "reading" and e.read_left_ms() == 10000
    assert len(events(e, "reading_started")) == 2


def test_no_reading_on_plain_or_untimed_questions(engine_timed, engine):
    assert engine_timed.session.state == "idle" and engine_timed.read_left_ms() is None
    act(engine_timed, "start")
    assert engine_timed.session.state == "voting" and engine_timed.session.opens_at is None
    assert events(engine_timed, "voting_started")[-1]["by"] == "presenter"
    assert engine.read_left_ms() is None


def test_reading_blocks_navigation_and_votes(engine_quick):
    e = engine_quick
    for action in ("start", "next", "prev", "stop", "clear", "hide_term", "unhide_term"):
        with pytest.raises(ActionError) as err:
            act(e, action, **({"term": "x"} if "term" in action else {}))
        assert err.value.code == "not_allowed", action
    with pytest.raises(VoteError) as err:
        vote(e, "d1", option=0)
    assert err.value.code == "not_open"
    assert e.current.id == "q1" and e.session.state == "reading" and not e.session.votes


def test_double_next_onto_quick_fire_never_skips_it(engine_quick):
    e = engine_quick
    act(e, "start_now"); act(e, "stop")
    sid = e.session.id
    e.action("next", sid)
    with pytest.raises(ActionError) as err:
        e.action("next", sid)  # the second tap still carries q1's session id
    assert err.value.code == "stale"
    with pytest.raises(ActionError) as err:
        act(e, "next")  # even with the new session id
    assert err.value.code == "not_allowed"
    assert e.current.id == "q2"


def test_reading_ends_opens_voting_anchored(engine_quick):
    e = engine_quick
    opens_at = e.session.opens_at
    e.clock.advance(9.9)
    assert e.check_deadline() is False and e.session.state == "reading"
    e.clock.advance(0.4)  # the tick came 0.3 s late
    v = e.v
    assert e.check_deadline() is True and e.v > v
    assert e.session.state == "voting" and e.session.started_at == opens_at
    assert e.time_left_ms() == 19700 and e.read_left_ms() is None
    assert events(e, "voting_started")[-1]["by"] == "time"
    vote(e, "d1", option=1)
    e.clock.advance(19.7 + 1.0)
    assert e.check_deadline() is True and e.session.state == "stopped"
    assert events(e, "voting_stopped")[-1]["by"] == "time"


def test_vote_opens_voting_when_reading_is_over(engine_quick):
    e = engine_quick
    e.clock.advance(10)
    vote(e, "d1", option=0)  # vote() checks the time first
    assert e.session.state == "voting" and "d1" in e.session.votes


def test_start_during_reading_opens_now(engine_quick):
    e = engine_quick
    e.clock.advance(3)
    act(e, "start_now")
    assert e.session.state == "voting" and e.time_left_ms() == 20000
    assert events(e, "voting_started")[-1]["by"] == "presenter"
    e.clock.advance(10)
    assert e.check_deadline() is False and e.session.state == "voting"  # opens_at passing changes nothing


def idle_on_untouched_q1(e):
    """From a quick-fire q1 in reading: answer q1 and q2, then Previous onto q1 as if it had never been shown."""
    act(e, "start_now"); act(e, "stop"); act(e, "next")  # q2 reading
    act(e, "start_now"); act(e, "stop")
    e.kept.pop("q1")
    act(e, "prev")


def test_prev_lands_idle_then_start_reads(engine_quick):
    e = engine_quick
    idle_on_untouched_q1(e)
    assert e.current.id == "q1" and e.session.state == "idle" and e.read_left_ms() is None
    e.clock.advance(60)
    assert e.check_deadline() is False and e.session.state == "idle"
    act(e, "start")
    assert e.session.state == "reading" and e.read_left_ms() == 10000


def test_clear_restarts_the_reading_time(engine_quick):
    e = engine_quick
    act(e, "start_now"); vote(e, "d1", option=0); act(e, "stop")
    e.clock.advance(30)
    act(e, "clear")
    assert e.session.state == "reading" and e.read_left_ms() == 10000 and not e.session.votes
    assert len(events(e, "reading_started")) == 2


def test_zero_zero_opens_voting_with_no_limit_and_never_stops_by_time(sink):
    from conftest import QUICK0, FakeClock
    from simple_ars.questions import parse_questions
    e = Engine(parse_questions(QUICK0.replace("[0, 20]", "[0, 0]"))[0], run_secret=b"s" * 32,
               presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.clock = FakeClock()
    e.start()
    e.action("next", None)
    assert e.session.state == "voting" and e.time_left_ms() is None and e.session.deadline is None
    e.clock.advance(100000)
    assert e.check_deadline() is False and e.session.state == "voting"


def test_zero_reading_time_opens_voting_at_once(engine_quick0):
    e = engine_quick0  # Next from the title page
    assert e.session.state == "voting" and e.time_left_ms() == 20000 and e.read_left_ms() is None
    assert not events(e, "reading_started")
    assert events(e, "voting_started")[-1]["by"] == "presenter"
    act(e, "stop"); act(e, "next")  # Next from a question
    assert e.current.id == "q2" and e.session.state == "voting" and e.time_left_ms() == 20000
    act(e, "stop"); act(e, "clear")
    assert e.session.state == "voting" and e.time_left_ms() == 20000
    act(e, "stop")
    e.kept.pop("q1")  # as if q1 had never been shown
    act(e, "prev")
    assert e.current.id == "q1" and e.session.state == "idle"
    act(e, "start")
    assert e.session.state == "voting" and e.time_left_ms() == 20000
    with pytest.raises(ActionError) as err:
        act(e, "start_now")
    assert err.value.code == "not_allowed"


def test_check_deadline_does_both_steps_at_once(engine_quick):
    e = engine_quick
    e.clock.advance(10 + 20 + 1)
    assert e.check_deadline() is True
    assert e.session.state == "stopped"
    assert [x["type"] for x in e.sink.events if x["type"].startswith("voting_")][-2:] == ["voting_started", "voting_stopped"]


def test_session_opens_at_round_trips():
    from simple_ars.state import Session

    s = Session(id=1, question_id="q1", state="reading", opens_at="2026-12-09T12:00:10.000+08:00")
    assert Session.from_dict(s.to_dict()).opens_at == s.opens_at
    assert Session.from_dict({"id": 1, "question_id": "q1", "state": "idle"}).opens_at is None


def test_double_start_on_idle_quick_fire_keeps_reading(engine_quick):
    e = engine_quick
    idle_on_untouched_q1(e)
    sid = e.session.id  # q1, idle
    e.action("start", sid)
    with pytest.raises(ActionError) as err:
        e.action("start", sid)  # the double tap
    assert err.value.code == "not_allowed"
    assert e.session.state == "reading" and e.read_left_ms() == 10000


def test_start_now_only_while_reading(engine_quick, engine_timed):
    for e in (engine_timed, engine_quick):
        if e is engine_quick:
            idle_on_untouched_q1(e)
        with pytest.raises(ActionError) as err:
            act(e, "start_now")
        assert err.value.code == "not_allowed"


def test_unknown_action_in_reading_is_invalid(engine_quick):
    with pytest.raises(ActionError) as err:
        act(engine_quick, "bogus")
    assert err.value.code == "invalid"


def test_names_csv_says_off_with_name_check_off(engine_no_check, sink):
    e = engine_no_check
    e.set_name("d1", "Amy")
    e.shutdown()
    header, *rows = sink.files["names.csv"]
    assert [(r[2], r[3]) for r in rows] == [("Amy", "off")]


# ---- select-all questions ----

def test_multi_vote_counts(engine_multi):
    e = engine_multi
    act(e, "start")
    vote(e, "d1", options=[2, 0])
    vote(e, "d2", options=[2])
    vote(e, "d3", options=[0, 1, 2])
    s = e.session
    assert e.results(s, e.current) == {"counts": [2, 1, 3]}
    assert len(s.votes) == 3
    assert s.votes["d1"].options == [0, 2]  # stored sorted


@pytest.mark.parametrize("kw", [
    {"options": []}, {"options": [0, 0]}, {"options": [True]}, {"options": ["0"]}, {"options": [0, 9]},
    {"options": [-1]}, {"options": (0, 1)}, {"options": [0, 1, 2, 3]}, {"option": 0}, {"option": 0, "options": [0]},
    {"text": "hi"},
])
def test_multi_vote_rejects_bad_payloads(engine_multi, kw):
    e = engine_multi
    act(e, "start")
    with pytest.raises(VoteError) as ei:
        vote(e, "d1", **kw)
    assert ei.value.code == "invalid"
    assert not e.session.votes


def test_single_vote_rejects_options(engine):
    act(engine, "start")
    for kw in ({"options": [0]}, {"option": 0, "options": [0]}):
        with pytest.raises(VoteError) as ei:
            vote(engine, "d1", **kw)
        assert ei.value.code == "invalid"
    assert not engine.session.votes


def test_multi_vote_event_and_csv(engine_multi_quiz, sink):
    e = engine_multi_quiz
    act(e, "start")
    vote(e, "d1", options=[2, 0])
    vote(e, "d2", options=[0])
    ev = [x for x in sink.events if x["type"] == "vote"]
    assert ev[0]["options"] == [0, 2] and "option" not in ev[0]
    act(e, "stop"); act(e, "clear")
    rows = {r[3]: r for r in sink.csv["answers.csv"]}
    assert rows["d1"][4] == "Red; Blue" and rows["d1"][11] == "1;3" and rows["d1"][12] == "yes"
    assert rows["d2"][4] == "Red" and rows["d2"][11] == "1" and rows["d2"][12] == "no"
    session_row = sink.csv["sessions.csv"][-1]
    assert session_row[7] == 2 and session_row[8] == "Red: 2; Green: 0; Blue: 1"


def test_single_vote_event_and_csv_unchanged(engine_quiz, sink):
    e = engine_quiz
    act(e, "start")
    vote(e, "d1", option=1)
    ev = [x for x in sink.events if x["type"] == "vote"][0]
    assert ev["option"] == 1 and "text" in ev and "options" not in ev
    act(e, "stop"); act(e, "clear")
    row = sink.csv["answers.csv"][0]
    assert row[4] == "B" and row[11] == 2 and row[12] == "yes"


def test_state_json_has_no_options_key_for_single_choice(engine, engine_multi):
    act(engine, "start")
    vote(engine, "d1", option=0)
    for v in engine.session.to_dict()["votes"]:
        assert "options" not in v
    assert set(engine.sink.snapshot["session"]["votes"][0]) == {"device_id", "at", "ip", "option", "text"}
    act(engine_multi, "start")
    vote(engine_multi, "d1", options=[1])
    assert engine_multi.session.to_dict()["votes"][0]["options"] == [1]


def test_multi_records_carry_options(engine_multi):
    e = engine_multi
    act(e, "start")
    vote(e, "d1", options=[0, 2])
    act(e, "stop")
    entry = e.players.records["q1"]["entries"]["d1"]
    assert entry["options"] == [0, 2] and entry["option"] is None


def test_single_records_have_no_options_key(engine):
    named_round(engine, ("d1", 1))
    assert set(engine.players.records["q1"]["entries"]["d1"]) == {"option", "seconds"}


def test_multi_ranking_uses_exact_set(sink):
    from conftest import MULTI_QUIZ, make_engine
    e = make_engine(MULTI_QUIZ.replace("language: en\n", "language: en\naudience: named\n"), sink)
    for d, n in (("d1", "Amy"), ("d2", "Bo")):
        e.set_name(d, n)
    act(e, "start")
    vote(e, "d1", options=[0, 2])
    vote(e, "d2", options=[0, 1, 2])
    act(e, "stop")
    points = {r["device_id"]: r["points"] for r in e.ranking()}
    assert points == {"d1": 1, "d2": 0}


def _multi_stopped(e, *who):
    act(e, "start")
    for d, opts in who:
        vote(e, d, options=opts)
    act(e, "stop")


def test_quiz_result_multi(engine_multi_quiz):
    e = engine_multi_quiz
    _multi_stopped(e, ("d1", [0]), ("d2", [0, 2]))
    r = e.quiz_result(e.current, "d1")
    assert r["answered"] is True and r["correct"] is False and r["answer"] == "Red, Blue"
    assert "letter" not in r and "answer_rich" not in r
    assert e.quiz_result(e.current, "d2")["correct"] is True
    r = e.quiz_result(e.current, "d9")
    assert r["answered"] is False and r["correct"] is False and r["answer"] == "Red, Blue"


def test_quiz_result_multi_lettered(sink):
    from dataclasses import replace

    from conftest import MULTI_QUIZ, make_engine
    from simple_ars.questions import parse_questions
    qf = parse_questions(MULTI_QUIZ)[0]
    q1 = replace(qf.questions[0], options=("Red", "Green", "C"), option_images=(None, None, None), picture_only=(2,))
    qf = replace(qf, questions=(q1, *qf.questions[1:]))
    e = Engine(qf, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.start(); e.action("next", None)
    _multi_stopped(e, ("d1", [0, 2]))
    r = e.quiz_result(e.current, "d1")
    assert r["correct"] is True and r["answer"] == "A · Red, C" and "letter" not in r


def test_quiz_result_multi_math(sink):
    from conftest import MULTI_QUIZ, make_engine
    e = make_engine(MULTI_QUIZ.replace("language: en\n", "language: en\nmath: true\n"), sink)
    _multi_stopped(e, ("d1", [0]))
    r = e.quiz_result(e.current, "d1")
    assert r["answer_rich"] == [{"t": "Red"}, {"t": ", "}, {"t": "Blue"}]


def test_quiz_result_multi_zh_tw_joins_with_ideographic_comma(sink):
    from conftest import MULTI_QUIZ, make_engine
    e = make_engine(MULTI_QUIZ.replace("language: en\n", "language: zh-TW\nmath: true\n"), sink)
    _multi_stopped(e, ("d1", [0]))
    r = e.quiz_result(e.current, "d1")
    assert r["answer"] == "Red、Blue"
    assert r["answer_rich"] == [{"t": "Red"}, {"t": "、"}, {"t": "Blue"}]
    b = make_engine(MULTI_QUIZ.replace("language: en\n", "language: bilingual\n"), sink)
    _multi_stopped(b, ("d1", [0]))
    assert b.quiz_result(b.current, "d1")["answer"] == "Red, Blue"


def test_fastest_multi_exact_only(engine_multi_quiz):
    e = engine_multi_quiz
    _multi_stopped(e, ("d1", [0, 2]), ("d2", [0]), ("d3", [0, 1, 2]), ("d4", [2, 0]))
    q = e.current
    got = e.players.fastest(e.session, 5, correct=lambda v: q.is_correct(v.option, v.options))
    assert [d for d, _ in got] == ["d1", "d4"]


# ---- info pages (`type: page`)

PAGES = """
title: Pages
language: en
questions:
  - id: p1
    type: page
    title: Welcome
    text: |
      - one
      - two
  - id: c1
    type: choice
    title: Pick?
    options: [A, B]
  - id: p2
    type: page
    title: Break
  - id: p3
    type: page
    title: Thanks
"""


def _pages_engine(sink):
    from simple_ars.questions import parse_questions
    e = Engine(parse_questions(PAGES)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.start()
    return e


def test_page_start_not_allowed(tmp_path):
    from simple_ars.questions import parse_questions
    from simple_ars.storage import RunStorage
    sink = RunStorage(tmp_path / "run")
    e = Engine(parse_questions(PAGES)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.start()
    e.action("next", None)
    assert e.current.id == "p1" and e.session.state == "idle"
    for action in ("start", "stop", "clear"):
        with pytest.raises(ActionError) as err:
            act(e, action)
        assert err.value.args[0] == "not_allowed"
    act(e, "next")
    assert e.current.id == "c1"
    act(e, "prev")
    assert e.current.id == "p1"
    act(e, "next"); act(e, "next")  # through c1 (never started) onto p2
    e.shutdown()
    assert not (tmp_path / "run" / "sessions.csv").exists()


def test_info_page_navigation_edges(sink):
    e = _pages_engine(sink)
    e.action("next", None)
    assert e.current.id == "p1"
    act(e, "prev")
    assert e.on_title and e.session is None
    e.action("next", None)
    act(e, "next"); act(e, "next")
    assert e.current.id == "p2"
    act(e, "next")
    assert e.current.id == "p3"
    with pytest.raises(ActionError) as err:
        act(e, "next")
    assert err.value.args[0] == "not_allowed"


def test_pages_write_no_scores_and_are_not_ranked(sink):
    from simple_ars.questions import parse_questions
    text = PAGES.replace("language: en\n", "language: en\naudience: named\n")
    e = Engine(parse_questions(text)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.start()
    written = []
    e._write_scores = lambda: written.append(e.current.id)
    e.action("next", None)
    act(e, "next"); act(e, "next"); act(e, "next")
    assert written == []
    seen = {}
    orig = e.players.ranking

    def spy(ids, answers):
        seen["ids"] = ids
        return orig(ids, answers)
    e.players.ranking = spy
    e.ranking()
    assert seen["ids"] == {"c1"}


# ---- several answers per person (text, `multiple: true`) ----

def _send(e, device, text, send_id):
    vote(e, device, text=text, send_id=send_id)


def test_multi_text_accepts_several_answers(engine_multi_text):
    e = engine_multi_text
    act(e, "start")
    for n, t in enumerate(["one", "two", "three"], 1):
        _send(e, "d1", t, f"s{n}")
    assert e.text_answers(e.session) == ["one", "two", "three"]
    assert e.sent_count(e.current, "d1") == 3
    assert e.sent_count(e.current, "d2") == 0
    assert e.has_voted(e.current, "d1") is False
    assert list(e.session.votes) == ["d1", "d1#2", "d1#3"]
    assert all(v.device_id == "d1" for v in e.session.votes.values())


def test_multi_text_same_send_id_counts_once(engine_multi_text):
    e = engine_multi_text
    act(e, "start")
    _send(e, "d1", "one", "s1")
    _send(e, "d1", "one", "s1")
    assert e.text_answers(e.session) == ["one"]
    assert e.sent_count(e.current, "d1") == 1


def test_multi_text_needs_send_id(engine_multi_text):
    e = engine_multi_text
    act(e, "start")
    for bad in (None, "", 5, "x" * 41):
        with pytest.raises(VoteError) as ei:
            vote(e, "d1", text="hi", send_id=bad)
        assert ei.value.code == "invalid"


def test_single_text_still_already_voted(engine):
    engine.action("next", engine.session.id)
    act(engine, "start")
    vote(engine, "d1", text="one")
    with pytest.raises(VoteError) as ei:
        vote(engine, "d1", text="two")
    assert ei.value.code == "already_voted"


def test_multi_text_round_roundtrip_keeps_keys_and_order(engine_multi_text):
    from simple_ars.state import Session

    e = engine_multi_text
    act(e, "start")
    _send(e, "d1", "a", "s1")
    _send(e, "d2", "b", "s2")
    _send(e, "d1", "c", "s3")
    s2 = Session.from_dict(e.session.to_dict())
    assert list(s2.votes) == list(e.session.votes) == ["d1", "d2", "d1#2"]
    assert [v.text for v in s2.votes.values()] == ["a", "b", "c"]


def test_multi_text_rate_limited_after_10_per_minute(engine_multi_text):
    e = engine_multi_text
    act(e, "start")
    for n in range(10):
        _send(e, "d1", f"t{n}", f"s{n}")
    with pytest.raises(VoteError) as ei:
        _send(e, "d1", "more", "s10")
    assert ei.value.code == "rate_limited"


# ---- AI moderation gate and per-answer hiding ------------------------------

LIST_TEXT = SAMPLE.replace("    title: Second?\n", "    title: Second?\n    word_cloud: false\n    multiple: true\n")


def _list_engine(sink, text=LIST_TEXT, ai=True):
    e = make_engine(text, sink)
    e.ai_available = ai
    act(e, "next")
    act(e, "start")
    return e


def _grouping(covered, hidden=None):
    ids = [f"a{i + 1}" for i in range(covered) if f"a{i + 1}" not in (hidden or {})]
    return {"covered": covered, "terms": [{"label": "t", "lines": ["t"], "theme": "", "ids": ids}] if ids else [],
            "themes": [], "hidden": hidden or {}}


def test_list_answer_waits_while_the_ai_start_check_runs(sink):
    """At start the AI is still being checked (ai_available None): answers wait, they are not shown unchecked."""
    e = _list_engine(sink, ai=None)
    vote(e, "d1", text="one", send_id="s1")
    assert e.answers(e.session)[0]["pending"] is True
    e.ai_available = False  # the check failed: nothing to wait for
    assert e.answers(e.session)[0]["pending"] is False


def test_list_answer_waits_for_grouping(sink):
    e = _list_engine(sink)
    vote(e, "d1", text="one", send_id="s1")
    assert [a["pending"] for a in e.answers(e.session)] == [True]
    e.set_grouping(e.session, _grouping(1), seconds=1.0)
    vote(e, "d1", text="two", send_id="s2")
    assert [a["pending"] for a in e.answers(e.session)] == [False, True]


def test_pending_answers_show_after_grouping_gives_up(sink):
    from simple_ars.grouping import MAX_FAILURES

    e = _list_engine(sink)
    vote(e, "d1", text="one", send_id="s1")
    for _ in range(MAX_FAILURES):
        e.grouping_failed(e.session, "boom")
    assert e.answers(e.session)[0]["pending"] is False


def test_no_ai_shows_at_once(sink):
    e = _list_engine(sink, ai=False)
    vote(e, "d1", text="one", send_id="s1")
    assert e.answers(e.session)[0]["pending"] is False


def test_ai_moderation_false_ignores_hidden(sink):
    e = _list_engine(sink, LIST_TEXT.replace("language: en\n", "language: en\nai_moderation: false\n"))
    vote(e, "d1", text="one", send_id="s1")
    assert e.answers(e.session)[0]["pending"] is False  # no AI check to wait for
    e.set_grouping(e.session, _grouping(1, {"a1": "x"}), seconds=1.0)
    a = e.answers(e.session)[0]
    assert a["moderated"] is False and a["hidden"] is False
    r = e.results(e.session, e.current)
    assert r["moderated"] == 0 and sum(t["count"] for t in r["terms"]) == 1


def test_ai_moderation_on_hides_moderated(sink):
    e = _list_engine(sink)
    vote(e, "d1", text="one", send_id="s1")
    e.set_grouping(e.session, _grouping(1, {"a1": "x"}), seconds=1.0)
    a = e.answers(e.session)[0]
    assert a["moderated"] is True and a["hidden"] is True and a["pending"] is False


def test_hide_answer_and_unhide(sink):
    e = _list_engine(sink, ai=False)
    vote(e, "d1", text="one", send_id="s1")
    vote(e, "d2", text="two", send_id="s2")
    act(e, "hide_answer", answer="a2")  # allowed while voting
    assert [a["hidden"] for a in e.answers(e.session)] == [False, True]
    assert sink.events[-1]["type"] == "answer_hidden" and sink.events[-1]["answer"] == "a2"
    assert e.session.to_dict()["hidden_answers"] == ["a2"]
    from simple_ars.state import Session
    assert Session.from_dict(e.session.to_dict()).hidden_answers == {"a2"}
    act(e, "stop")
    act(e, "unhide_answer", answer="a2")
    assert [a["hidden"] for a in e.answers(e.session)] == [False, False]
    assert sink.events[-1]["type"] == "answer_unhidden"


def test_hidden_answer_marked_in_answers_csv(sink):
    e = _list_engine(sink, ai=False)
    vote(e, "d1", text="one", send_id="s1")
    act(e, "hide_answer", answer="a1")
    act(e, "stop")
    act(e, "clear")
    assert sink.csv["answers.csv"][0][7] == "yes"


def test_hide_answer_unknown_id_not_allowed(sink):
    e = _list_engine(sink, ai=False)
    vote(e, "d1", text="one", send_id="s1")
    for bad in ("a2", "a0", "x1", "", None, 5):
        with pytest.raises(ActionError) as ei:
            act(e, "hide_answer", answer=bad)
        assert ei.value.code == "not_allowed"


def test_hide_answer_not_in_idle_or_on_choice(engine):
    with pytest.raises(ActionError):
        act(engine, "hide_answer", answer="a1")  # choice question
    act(engine, "next")
    with pytest.raises(ActionError):
        act(engine, "hide_answer", answer="a1")  # idle


def test_hide_answer_not_on_a_word_cloud_question(engine):
    act(engine, "next")  # q2: a text question with a word cloud
    act(engine, "start")
    vote(engine, "d1", text="hi")
    for action in ("hide_answer", "unhide_answer"):
        with pytest.raises(ActionError) as ei:
            act(engine, action, answer="a1")
        assert ei.value.code == "not_allowed"


def test_hidden_answers_not_in_state_json_when_empty(sink):
    e = _list_engine(sink, ai=False)
    vote(e, "d1", text="one", send_id="s1")
    assert "hidden_answers" not in e.session.to_dict()


def test_multi_text_round_recorded_counts_people(engine_multi_text, sink):
    e = engine_multi_text
    act(e, "start")
    for n, t in enumerate(["one", "two", "three"], 1):
        _send(e, "d1", t, f"s{n}")
    _send(e, "d2", "four", "s1")
    act(e, "stop")
    rec = [x for x in sink.events if x["type"] == "round_recorded"]
    assert rec[-1]["entries"] == 2  # people, not answers


# ---- goto: open a question by id (slides that show the presenter screen) --------------------------------

def goto(e, qid):
    e.action("goto", None, question=qid)


def test_goto_the_shown_question_changes_nothing_in_any_state(engine, sink):
    def same():
        n, snap, v = len(sink.events), dict(sink.snapshot or {}), engine.v
        goto(engine, "q1")
        assert len(sink.events) == n and engine.v == v and engine.current.id == "q1"
    same()  # idle
    act(engine, "start")
    vote(engine, "d1", option=0)
    same()  # voting
    assert engine.session.state == "voting" and len(engine.session.votes) == 1
    act(engine, "stop")
    same()  # stopped


def test_goto_the_shown_question_changes_nothing_while_reading(engine_quick, sink):
    e = engine_quick
    assert e.session.state == "reading"
    n, v = len(sink.events), e.v
    goto(e, "q1")
    assert len(sink.events) == n and e.v == v and e.session.state == "reading"


def test_goto_another_question_while_voting_stops_the_vote_and_keeps_the_round(engine, sink):
    act(engine, "start")
    vote(engine, "d1", option=1)
    goto(engine, "q3")
    assert engine.current.id == "q3" and engine.session.state == "idle" and engine.session.id == 2
    stops = [x for x in sink.events if x["type"] == "voting_stopped"]
    assert len(stops) == 1 and stops[0]["by"] == "presenter" and stops[0]["total"] == 1
    assert [(x["session_id"], x["reason"]) for x in sink.events if x["type"] == "session_ended"] == [(1, "navigate")]
    assert [k["id"] for k in sink.snapshot["kept"]] == [1]
    goto(engine, "q1")  # the kept, stopped round comes back
    assert engine.session.id == 1 and engine.session.state == "stopped"
    assert [v.option for v in engine.session.votes.values()] == [1]
    assert sink.events[-1]["type"] == "session_returned"


def test_goto_is_the_same_as_stop_then_next(qfile):
    from simple_ars.state import Engine
    from simple_ars.storage import NullStorage

    def run(move):
        sink = NullStorage()
        e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
        e.public_url = "http://test.local"
        e.start()
        e.action("next", None)
        act(e, "start")
        vote(e, "d1", option=2)
        move(e)
        return [(x["type"], x.get("reason"), x.get("by")) for x in sink.events], e.current.id, e.session.id

    def stop_next(e):
        act(e, "stop")
        act(e, "next")
    assert run(lambda e: goto(e, "q2")) == run(stop_next)


def test_goto_while_reading_moves_and_does_not_keep_the_read_round(engine_quick):
    e = engine_quick
    assert e.session.state == "reading"
    goto(e, "q3")
    assert e.current.id == "q3" and e.kept == {}
    goto(e, "q1")  # a new round that reads again
    assert e.session.id != 1 and e.session.state == "reading"


def test_goto_from_the_title_page_moves(qfile, sink):
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    assert e.on_title
    goto(e, "q3")
    assert e.current.id == "q3" and e.session.state == "idle" and not e.on_title
    assert {"type": "left_title_page"} in sink.events


def test_goto_opens_a_scoreboard_and_an_info_page_by_id(sink):
    """A slide of its own for a scoreboard or an info page: goto takes the id of any item, and coming back works."""
    qf, _ = parse_questions("""
title: T
audience: named
questions:
  - {id: q1, type: choice, title: Q, options: [a, b]}
  - {id: halftime, type: scoreboard, title: Halftime}
  - {id: about, type: page, title: About, text: Hello}
""")
    e = Engine(qf, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    for qid in ("halftime", "about", "halftime", "q1", "about"):
        goto(e, qid)
        assert e.current.id == qid and e.session is not None and e.session.question_id == qid


def test_goto_a_quick_fire_question_starts_reading(engine_quick):
    e = engine_quick
    act(e, "start_now")
    act(e, "stop")
    goto(e, "q2")
    assert e.current.id == "q2" and e.session.state == "reading"


def test_goto_title_page_is_the_same_as_stop_then_previous(qfile):
    from simple_ars.state import Engine
    from simple_ars.storage import NullStorage

    def run(move):
        sink = NullStorage()
        e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
        e.public_url = "http://test.local"
        e.start()
        e.action("next", None)
        act(e, "start")
        vote(e, "d1", option=2)
        move(e)
        return [(x["type"], x.get("reason"), x.get("by")) for x in sink.events], e.on_title, e.session, sorted(e.kept)

    def stop_prev(e):
        act(e, "stop")
        act(e, "prev")
    got = run(lambda e: goto(e, "title"))
    assert got == run(stop_prev)
    assert got[1] is True and got[2] is None and got[3] == ["q1"]


def test_goto_title_page_from_a_later_question_keeps_the_round(engine, sink):
    act(engine, "next")
    act(engine, "next")
    assert engine.current.id == "q3"
    sid = engine.session.id
    goto(engine, "title")
    assert engine.on_title and engine.session is None and engine.kept["q3"].id == sid
    assert sink.events[-1] == {"type": "back_to_title_page"}
    goto(engine, "q3")  # its round comes back
    assert engine.current.id == "q3" and engine.session.id == sid


def test_goto_title_page_on_the_title_page_changes_nothing(qfile, sink):
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    n, v = len(sink.events), e.v
    goto(e, "title")
    assert e.on_title and len(sink.events) == n and e.v == v


def test_goto_title_page_while_reading_does_not_keep_the_read_round(engine_quick):
    e = engine_quick
    assert e.session.state == "reading"
    goto(e, "title")
    assert e.on_title and e.kept == {}


def test_goto_title_word_is_a_reserved_id():
    from simple_ars.questions import RESERVED_IDS
    from simple_ars.state import GOTO_TITLE
    assert GOTO_TITLE == "title" and GOTO_TITLE in RESERVED_IDS


def test_goto_unknown_question(engine, sink):
    n = len(sink.events)
    for bad in ("nope", "", None, 5):
        with pytest.raises(ActionError) as ei:
            goto(engine, bad)
        assert ei.value.code == "unknown_question"
    assert len(sink.events) == n and engine.current.id == "q1"
