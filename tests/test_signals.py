from simple_ars.questions import parse_questions
from simple_ars.state import GRACE_SECONDS, Engine

from conftest import QUICK, SAMPLE, TIMED, FakeClock

OPEN_ENDED = SAMPLE.replace("    options: [A, B, C]\n", "    options: [A, B, C]\n    time_limit: [0, 0]\n")
SPEED = SAMPLE.replace("    options: [A, B, C]\n", "    options: [A, B, C]\n    time_limit: [0, 20]\n")


def build(text, sink, to_q1=True):
    """An engine with a fake clock and a signal list; on the title page, or (to_q1) after Next onto q1."""
    e = Engine(parse_questions(text)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.clock = FakeClock()
    e.start()
    sigs = []
    e.on_signal = sigs.append
    if to_q1:
        e.action("next", None)
    return e, sigs


def act(e, action, **kw):
    e.action(action, e.session.id, **kw)


def only(e, sigs, kind, qid, session_id):
    assert len(sigs) == 1
    sig = sigs[0]
    assert sig["s"] == kind and sig["q"] == e.token_for(qid)
    assert sig["session_id"] == session_id and sig["v"] == e.v
    return sig


def test_start_vote_sends_open(sink):
    e, sigs = build(SAMPLE, sink)
    act(e, "start")
    sig = only(e, sigs, "open", "q1", e.session.id)
    assert sig["time_left_ms"] is None


def test_stop_vote_sends_close(sink):
    e, sigs = build(SAMPLE, sink)
    act(e, "start")
    sigs.clear()
    act(e, "stop")
    sig = only(e, sigs, "close", "q1", e.session.id)
    assert "time_left_ms" not in sig


def test_next_onto_speed_round_sends_open(sink):
    e, sigs = build(SPEED, sink, to_q1=False)
    e.action("next", None)
    sig = only(e, sigs, "open", "q1", e.session.id)
    assert 19000 <= sig["time_left_ms"] <= 20000


def test_arrival_on_open_ended_question_sends_open(sink):
    e, sigs = build(OPEN_ENDED, sink, to_q1=False)
    e.action("next", None)  # Next
    sig = only(e, sigs, "open", "q1", e.session.id)
    assert sig["time_left_ms"] is None
    # Previous onto a question that has no round yet
    text = SAMPLE.replace("    title: Second?\n", "    title: Second?\n    time_limit: [0, 0]\n")
    e, sigs = build(text, sink)
    e.action("goto", e.session.id, question="q3")
    sigs.clear()
    act(e, "prev")
    sig = only(e, sigs, "open", "q2", e.session.id)
    assert sig["time_left_ms"] is None


def test_start_now_during_reading_sends_open(sink):
    e, sigs = build(QUICK, sink)
    assert e.session.state == "reading" and not sigs
    act(e, "start_now")
    sig = only(e, sigs, "open", "q1", e.session.id)
    assert 19000 <= sig["time_left_ms"] <= 20000


def test_reading_time_over_sends_open(sink):
    e, sigs = build(QUICK, sink)
    e.clock.advance(10.5)
    assert e.check_deadline()
    sig = only(e, sigs, "open", "q1", e.session.id)
    assert sig["time_left_ms"] is not None and sig["time_left_ms"] <= 20000


def test_time_limit_over_sends_close(sink):
    e, sigs = build(TIMED, sink)
    act(e, "start")
    sigs.clear()
    e.clock.advance(20 + GRACE_SECONDS + 0.1)
    assert e.check_deadline()
    only(e, sigs, "close", "q1", e.session.id)


def test_clear_on_self_opening_question_sends_open(sink):
    e, sigs = build(OPEN_ENDED, sink, to_q1=False)
    e.action("next", None)
    act(e, "stop")
    sigs.clear()
    act(e, "clear")
    sig = only(e, sigs, "open", "q1", e.session.id)
    assert sig["time_left_ms"] is None


def test_goto_onto_speed_round_sends_open(sink):
    e, sigs = build(SAMPLE.replace("    options: [Yes, No]\n", "    options: [Yes, No]\n    time_limit: [0, 20]\n"),
                    sink)
    e.action("goto", e.session.id, question="q3")
    sig = only(e, sigs, "open", "q3", e.session.id)
    assert 19000 <= sig["time_left_ms"] <= 20000


def test_goto_while_voting_sends_close_then_open(sink):
    e, sigs = build(SAMPLE.replace("    options: [Yes, No]\n", "    options: [Yes, No]\n    time_limit: [0, 20]\n"),
                    sink)
    act(e, "start")
    first = e.session
    sigs.clear()
    e.action("goto", first.id, question="q3")
    assert [x["s"] for x in sigs] == ["close", "open"]
    assert sigs[0]["q"] == e.token_for("q1") and sigs[0]["session_id"] == first.id
    assert sigs[1]["q"] == e.token_for("q3") and sigs[1]["session_id"] == e.session.id
    assert sigs[0]["v"] == sigs[1]["v"] == e.v


def test_goto_title_page_while_voting_sends_only_close(sink):
    e, sigs = build(SAMPLE, sink)
    act(e, "start")
    first = e.session
    sigs.clear()
    e.action("goto", None, question="title")
    assert e.on_title
    only(e, sigs, "close", "q1", first.id)


def test_no_signal_for_other_changes(sink):
    e, sigs = build(SAMPLE, sink)
    act(e, "next")  # q2, a plain text question
    act(e, "prev")
    act(e, "prev")  # title page
    assert e.on_title
    assert not sigs
    e.action("next", None)
    act(e, "next")
    assert not sigs
    e, sigs = build(SAMPLE, sink)
    act(e, "start")
    sigs.clear()
    e.vote(e.current, device_id="d1", session_id=e.session.id, option=0)
    assert not sigs


def test_reading_and_deadline_in_one_tick_sends_open_then_close(sink):
    e, sigs = build(QUICK, sink)
    e.clock.advance(10 + 20 + GRACE_SECONDS + 1)
    assert e.check_deadline()
    assert [x["s"] for x in sigs] == ["open", "close"]
    assert all(x["v"] == e.v and x["session_id"] == e.session.id for x in sigs)
