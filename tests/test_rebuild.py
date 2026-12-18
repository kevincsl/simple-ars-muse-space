"""Rebuilding an Engine from a state.json (`Engine.resume`), which finish.py uses to finish a run that did not stop."""

import csv
import json

import pytest

from simple_ars.questions import parse_questions
from simple_ars.state import Engine, make_token
from simple_ars.storage import NullStorage, RunStorage

from conftest import MULTI, NAMED, QUICK, SAMPLE, TIMED


def act(e, action):
    e.action(action, e.session.id)


def vote(e, device, **kw):
    e.vote(e.current, device_id=device, session_id=e.session.id, **kw)


def rebuild(old, text=SAMPLE):
    """What finish.py does: a new Engine built from the old run's state.json."""
    snap = json.loads(json.dumps(old.sink.snapshot))  # the last state.json written, through JSON like the file
    qfile = parse_questions(text)[0]
    e = Engine(qfile, run_secret=bytes.fromhex(snap["run_secret"]), presenter_key=snap["presenter_key"],
               sink=NullStorage(), question_file=snap["question_file"], generated_code=snap["generated_code"])
    return e, e.resume(snap)


def test_rebuild_keeps_question_round_votes_key_tokens_and_code(engine):
    act(engine, "next")  # q2, round 2
    act(engine, "start")
    vote(engine, "d1", text="coding")
    vote(engine, "d2", text="寫程式")
    engine.set_tunnel("ready", "https://old.trycloudflare.com")
    engine.shutdown()  # Ctrl-C: ends the round in the log/CSV, leaves state.json as it was

    e, where = rebuild(engine)
    assert e.current.id == "q2"
    assert e.session.id == 2 and e.session.state == "voting"
    assert {v.text for v in e.session.votes.values()} == {"coding", "寫程式"}
    assert e.presenter_key == engine.presenter_key
    assert e.join_code == engine.join_code
    assert e.token_for("q2") == make_token(engine.run_secret, "q2")
    assert where == "question 2 of 3, voting, 2 votes"
    assert e.sink.events[-1]["type"] == "run_resumed"

    vote(e, "d3", text="debugging")  # voting goes on
    act(e, "stop"); act(e, "next")
    assert e.session.id == 3  # numbering continues


def test_snapshot_and_resume_keep_kept_rounds(engine):
    act(engine, "start"); vote(engine, "d1", option=2); act(engine, "stop")
    act(engine, "next"); act(engine, "start"); vote(engine, "d1", text="coding"); act(engine, "stop")
    act(engine, "next")  # q3; q1 and q2 kept
    e, where = rebuild(engine)
    assert e.current.id == "q3" and e.session.id == 3
    assert sorted(e.kept) == ["q1", "q2"]
    act(e, "prev")
    assert e.session.id == 2 and e.session.state == "stopped"
    assert [v.text for v in e.session.votes.values()] == ["coding"]
    act(e, "prev")
    assert e.session.id == 1 and [v.option for v in e.session.votes.values()] == [2]
    act(e, "clear")
    assert e.session.id == 4  # numbering continues


def test_rebuild_drops_kept_round_that_no_longer_fits(engine):
    act(engine, "start"); vote(engine, "d1", option=2); act(engine, "stop")  # option C
    act(engine, "next")
    e, where = rebuild(engine, SAMPLE.replace("options: [A, B, C]", "options: [A, B]"))
    assert e.current.id == "q2" and e.kept == {}
    assert "1 earlier round" in where
    act(e, "prev")
    assert e.session.id == 3 and e.session.state == "idle" and not e.session.votes


def test_rebuild_drops_kept_round_of_a_removed_question(engine):
    act(engine, "next"); act(engine, "next")  # q3; q1 and q2 kept (never opened)
    e, _ = rebuild(engine, SAMPLE.replace("  - id: q2\n    type: text\n    title: Second?\n", ""))
    assert sorted(e.kept) == ["q1"]


def test_rebuild_skips_a_kept_round_of_the_current_question_silently(engine):
    act(engine, "next")  # q2; q1 kept
    snap = engine.sink.snapshot
    snap["kept"].append({"id": 9, "question_id": "q2", "state": "idle"})  # cannot happen; ignored
    e, where = rebuild(engine)
    assert sorted(e.kept) == ["q1"] and e.session.id == 2
    assert "no longer fit" not in where


def test_rebuild_keeps_the_rows_of_kept_rounds(tmp_path, qfile):
    st = RunStorage(tmp_path)
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=st)
    e.start(); e.action("next", None)
    act(e, "start"); vote(e, "d1", option=0); act(e, "stop"); act(e, "next")  # round 1 kept
    act(e, "start"); vote(e, "d1", text="coding")
    snap = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    e.shutdown()  # round 2 (live) written as "shutdown"; round 1 was written on leaving
    st.close()
    st = RunStorage(tmp_path)
    e2 = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=st)
    e2.resume(snap)
    st.forget_session_rows(e2.session.id)  # the live round is open again: it gets its real rows when it ends
    with open(tmp_path / "sessions.csv", encoding="utf-8-sig", newline="") as f:
        assert [r[0] for r in csv.reader(f)] == ["session_id", "1"]  # the kept round keeps its row
    act(e2, "stop")
    act(e2, "prev")  # round 1 live again: its rows go; round 2 written on leaving
    act(e2, "next")  # round 1 written again, round 2 live again
    e2.shutdown()
    st.close()
    with open(tmp_path / "sessions.csv", encoding="utf-8-sig", newline="") as f:
        assert sorted(r[0] for r in list(csv.reader(f))[1:]) == ["1", "2"]  # each round once
    with open(tmp_path / "answers.csv", encoding="utf-8-sig", newline="") as f:
        assert sorted(r[0] for r in list(csv.reader(f))[1:]) == ["1", "2"]


def test_crash_after_moving_on_keeps_the_round_for_the_report(tmp_path, qfile):
    from simple_ars.report import load_run
    st = RunStorage(tmp_path)
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=st)
    e.start(); e.action("next", None)
    act(e, "start"); vote(e, "d1", option=0); act(e, "stop"); act(e, "next")
    st.close()  # crash: no shutdown
    with open(tmp_path / "sessions.csv", encoding="utf-8-sig", newline="") as f:
        assert [r[0] for r in csv.reader(f)] == ["session_id", "1"]
    run = load_run(tmp_path)
    assert [r.session_id for r in run.rounds] == [1]


def test_rebuild_on_title_page(qfile):
    e0 = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=NullStorage())
    e0.start()
    e, where = rebuild(e0)
    assert e.on_title and e.session is None and where == "title page"


def test_rebuild_when_question_was_removed_goes_to_title_page(engine):
    act(engine, "next")  # q2
    e, where = rebuild(engine, SAMPLE.replace("  - id: q2\n    type: text\n    title: Second?\n", ""))
    assert e.on_title and e.session is None
    assert "no longer in the file" in where


def test_rebuild_when_options_changed_drops_votes(engine):
    act(engine, "start")
    vote(engine, "d1", option=2)  # option C
    e, where = rebuild(engine, SAMPLE.replace("options: [A, B, C]", "options: [A, B]"))
    assert e.current.id == "q1" and e.session.state == "idle" and not e.session.votes
    assert e.session.id == engine.session.id + 1
    assert "votes were not kept" in where


def test_rebuild_old_votes_without_options(engine):
    act(engine, "start")
    vote(engine, "d1", option=2)
    snap_votes = engine.sink.snapshot["session"]["votes"]
    assert "options" not in snap_votes[0]  # today's state.json format
    e, where = rebuild(engine)
    v = e.session.votes["d1"]
    assert (v.option, v.options, e.session.state) == (2, None, "voting")
    assert where == "question 1 of 3, voting, 1 vote"


def test_rebuild_multi_vote_round_trips_options(engine_multi):
    act(engine_multi, "start")
    vote(engine_multi, "d1", options=[2, 0])
    e, where = rebuild(engine_multi, MULTI)
    v = e.session.votes["d1"]
    assert (v.option, v.options) == (None, [0, 2])
    assert where == "question 1 of 3, voting, 1 vote"
    vote(e, "d2", options=[1])
    assert e.results(e.session, e.current) == {"counts": [1, 1, 1]}


def test_rebuild_drops_multi_vote_with_duplicate_options(engine_multi):
    act(engine_multi, "start")
    vote(engine_multi, "d1", options=[0, 2])
    snap = json.loads(json.dumps(engine_multi.sink.snapshot))
    snap["session"]["votes"][0]["options"] = [0, 0]
    e = Engine(parse_questions(MULTI)[0], run_secret=bytes.fromhex(snap["run_secret"]),
               presenter_key=snap["presenter_key"], sink=NullStorage(), question_file=snap["question_file"],
               generated_code=snap["generated_code"])
    where = e.resume(snap)
    assert not e.session.votes and "votes were not kept" in where


def test_reload_single_to_multi_ends_round(engine):
    text = SAMPLE.replace("options: [A, B, C]", "options: [A, B, C]\n    multiple: true")
    act(engine, "start")
    vote(engine, "d1", option=1)
    e, where = rebuild(engine, text)
    assert e.current.multi and e.session.state == "idle" and not e.session.votes
    assert "votes were not kept" in where
    act(e, "start")
    vote(e, "d1", options=[0, 1])
    e2, where = rebuild(e, SAMPLE)
    assert e2.session.state == "idle" and not e2.session.votes
    assert "votes were not kept" in where


def test_shutdown_rows_of_the_resumed_round_are_removed(tmp_path, qfile):
    st = RunStorage(tmp_path)
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=st)
    e.start(); e.action("next", None)
    act(e, "start"); vote(e, "d1", option=0); act(e, "stop"); act(e, "next")  # round 1 ends normally
    act(e, "start"); vote(e, "d1", text="coding")
    e.shutdown()  # round 2 written as "shutdown"
    st.close()
    st = RunStorage(tmp_path)
    st.forget_session_rows(2)
    with open(tmp_path / "sessions.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert [r[0] for r in rows] == ["session_id", "1"]
    with open(tmp_path / "answers.csv", encoding="utf-8-sig", newline="") as f:
        assert [r[0] for r in csv.reader(f)] == ["session_id", "1"]  # round 1 (a poll) is kept
    assert open(tmp_path / "sessions.csv", "rb").read(3) == b"\xef\xbb\xbf"  # still opens in Excel
    st.close()


def test_players_survive_rebuild(engine_named):
    e = engine_named
    e.set_name("d1", "Amy"); e.set_name("d2", "Bo")
    e.names_checked([("d1", "Amy", "ok", ""), ("d2", "Bo", "rejected", "rude")], 1.0)
    act(e, "start"); vote(e, "d1", option=0); act(e, "stop")
    e2, _ = rebuild(e, text=NAMED)
    assert [(g.name, g.number, g.check) for g in e2.players.guests.values()] == [("Amy", 1, "ok"), ("Bo", 2, "rejected")]
    assert set(e2.players.records["q1"]["entries"]) == {"d1"}
    assert e2.display("d2") == "Audience 2"


def test_rebuild_keeps_deadline(engine_timed):
    act(engine_timed, "start")
    engine_timed.clock.advance(8)
    e, _ = rebuild(engine_timed, TIMED)
    e.clock = engine_timed.clock
    assert e.time_left_ms() == 12000


def test_rebuild_after_deadline_stops_on_first_check(engine_timed):
    act(engine_timed, "start")
    e, _ = rebuild(engine_timed, TIMED)
    e.clock = engine_timed.clock
    e.clock.advance(21)
    assert e.check_deadline() is True
    assert e.session.state == "stopped"


def test_rebuild_during_reading_keeps_opens_at(engine_quick):
    engine_quick.clock.advance(4)
    opens_at = engine_quick.session.opens_at
    e, where = rebuild(engine_quick, QUICK)
    e.clock = engine_quick.clock
    assert "reading" in where
    assert e.session.state == "reading" and e.session.opens_at == opens_at and e.read_left_ms() == 6000
    e.clock.advance(6)
    assert e.check_deadline() is True and e.session.state == "voting" and e.time_left_ms() == 20000


def test_rebuild_after_reading_and_answering_passed(engine_quick):
    e, _ = rebuild(engine_quick, QUICK)
    e.clock = engine_quick.clock
    e.clock.advance(15)  # reading is over, answering is not: voting with the anchored deadline
    assert e.check_deadline() is True and (e.session.state, e.time_left_ms()) == ("voting", 15000)
    e2, _ = rebuild(engine_quick, QUICK)
    e2.clock = engine_quick.clock
    e2.clock.advance(20)  # 35 s after Next: both over
    assert e2.check_deadline() is True and e2.session.state == "stopped"


PAGES = """
title: Pages
language: en
questions:
  - id: c1
    type: choice
    title: Pick?
    options: [A, B]
  - id: p1
    type: page
    title: Read me
    text: Hello
  - id: p2
    type: page
    title: Break
"""


def test_rebuild_on_info_page():
    e0 = Engine(parse_questions(PAGES)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=NullStorage())
    e0.start()
    e0.action("next", None)
    act(e0, "next"); act(e0, "next")
    assert e0.current_index == 2
    e, where = rebuild(e0, PAGES)
    assert e.current.id == "p2" and e.session.state == "idle"
    assert where == "info page: Break"


def test_status_line_numbers():
    text = NAMED.replace("""  - id: q3
    type: choice
    title: Third?
    hide_results: true
    options: [Yes, No]
""", "").replace("  - id: q2\n    type: text\n    title: Second?\n", "") + """  - id: q4
    type: choice
    title: Fourth?
    options: [Yes, No]
"""
    e0 = Engine(parse_questions(text)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=NullStorage())
    e0.start()
    e0.action("next", None)
    assert [q.type for q in e0.qfile.questions] == ["choice", "scoreboard", "choice"]
    act(e0, "next")
    assert rebuild(e0, text)[1] == "scoreboard"
    act(e0, "next")
    assert rebuild(e0, text)[1] == "question 2 of 2, idle, 0 votes"
