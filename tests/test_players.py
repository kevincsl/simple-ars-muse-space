from datetime import datetime, timedelta

from simple_ars.players import Players
from simple_ars.state import Session, Vote


def make_session(question_id="q1", offsets=None, session_id=1):
    """A stopped session started now; offsets maps device_id -> (seconds after start, option)."""
    t0 = datetime.fromisoformat("2026-12-07T22:41:03.000+08:00")

    def iso(d):
        return d.isoformat(timespec="milliseconds")

    s = Session(id=session_id, question_id=question_id, state="stopped",
                started_at=iso(t0), stopped_at=iso(t0 + timedelta(seconds=60)))
    for dev, (sec, option) in (offsets or {}).items():
        at = iso(t0 + timedelta(seconds=sec))
        if isinstance(option, list):  # a select-all vote
            s.votes[dev] = Vote(device_id=dev, at=at, options=option)
        else:
            s.votes[dev] = Vote(device_id=dev, at=at, option=option)
    return s


def test_set_name_numbers_guests_and_starts_pending():
    p = Players()
    g = p.set_name("d1", "Amy", "t1")
    p.set_name("d2", "Ben", "t2")
    assert (g.number, g.check, p.guests["d2"].number) == (1, "pending", 2)


def test_same_name_again_keeps_check():
    p = Players()
    p.set_name("d1", "Amy", "t1")
    p.set_check("d1", "Amy", "ok")
    g = p.set_name("d1", "Amy", "t2")
    assert g.check == "ok"
    assert len(g.history) == 1


def test_rename_resets_check_and_keeps_history():
    p = Players()
    p.set_name("d1", "Amy", "t1")
    p.set_check("d1", "Amy", "ok")
    g = p.set_name("d1", "Amy B", "t2")
    assert [h["name"] for h in g.history] == ["Amy", "Amy B"]
    assert g.check == "pending"
    assert (g.first_set_at, g.last_set_at) == ("t1", "t2")


def test_set_check_ignored_after_rename():
    p = Players()
    p.set_name("d1", "Amy", "t1")
    p.set_name("d1", "Zed", "t2")
    assert p.set_check("d1", "Amy", "ok") is False
    assert p.guests["d1"].check == "pending"
    assert p.set_check("d1", "Zed", "rejected", "rude") is True
    g = p.guests["d1"]
    assert (g.check, g.reason, g.history[-1]["check"]) == ("rejected", "rude", "rejected")


def test_pending_oldest_first_and_limit():
    p = Players()
    p.set_name("d1", "A", "t3")
    p.set_name("d2", "B", "t1")
    p.set_name("d3", "C", "t2")
    p.set_check("d3", "C", "ok")
    assert [g.device_id for g in p.pending()] == ["d2", "d1"]
    assert [g.device_id for g in p.pending(limit=1)] == ["d2"]


def test_shown_name_rules():
    p = Players()
    assert p.shown_name("nobody", True) is None
    p.set_name("d1", "Amy", "t1")
    assert p.shown_name("d1", False) is None
    p.set_check("d1", "Amy", "ok")
    assert p.shown_name("d1", False) == "Amy"
    p.set_name("d2", "Ben", "t2")
    assert p.shown_name("d2", True) == "Ben"
    p.set_check("d2", "Ben", "rejected")
    assert p.shown_name("d2", False) is None
    assert p.shown_name("d2", True) is None


def test_display_unchecked_mode():
    p = Players()
    p.set_name("d1", "Amy", "t1")
    p.set_name("d2", "Ben", "t2")
    p.set_name("d3", "Cat", "t3")
    p.set_check("d1", "Amy", "ok")
    p.set_check("d3", "Cat", "rejected")
    assert p.lobby(unchecked=False) == ["Amy"]
    assert p.lobby(unchecked=True) == ["Amy", "Ben"]


def test_lobby_limit_keeps_last():
    p = Players()
    for i in range(5):
        p.set_name(f"d{i}", f"N{i}", f"t{i}")
        p.set_check(f"d{i}", f"N{i}", "ok")
    assert p.lobby(unchecked=False, limit=2) == ["N3", "N4"]


def test_duplicate_names_numbered():
    p = Players()
    for dev, name in (("d1", "Amy"), ("d2", "amy"), ("d3", "Ben")):
        p.set_name(dev, name, "t")
        p.set_check(dev, name, "ok")
    assert [p.shown_name(d, False) for d in ("d1", "d2", "d3")] == ["Amy", "amy (2)", "Ben"]
    p.set_name("d1", "Cy", "t2")
    p.set_check("d1", "Cy", "ok")
    assert p.shown_name("d2", False) == "amy"


def test_rename_applies_everywhere():
    p = Players()
    p.set_name("d1", "Amy", "t1")
    p.set_check("d1", "Amy", "ok")
    p.record_round(make_session(offsets={"d1": (2.0, 0)}))
    before = p.ranking({"q1"})
    p.set_name("d1", "Amy B", "t2")
    p.set_check("d1", "Amy B", "ok")
    assert p.ranking({"q1"}) == before
    assert p.shown_name("d1", False) == "Amy B"


def test_record_round_seconds_and_once():
    p = Players()
    s = make_session(offsets={"d1": (2.1, 0), "d2": (3.0, None)})
    assert p.record_round(s) is True
    rec = p.records["q1"]
    assert rec["entries"] == {"d1": {"option": 0, "seconds": 2.1},
                              "d2": {"option": None, "seconds": 3.0}}
    assert rec["session_id"] == 1
    assert p.record_round(make_session(offsets={"d3": (1.0, 0)}, session_id=2)) is False
    assert "d3" not in p.records["q1"]["entries"]


def test_record_round_needs_started_at():
    p = Players()
    s = make_session()
    s.started_at = None
    assert p.record_round(s) is False
    assert p.records == {}


def test_drop_record():
    p = Players()
    p.record_round(make_session())
    p.drop_record("q1")
    p.drop_record("q1")
    assert p.records == {}


def test_ranking_answered_then_time():
    p = Players()
    p.record_round(make_session("q1", {"d1": (2.0, 0), "d2": (1.0, 0), "d3": (4.0, 0)}))
    p.record_round(make_session("q2", {"d1": (3.0, 0), "d2": (3.0, 0)}))
    rows = p.ranking({"q1", "q2"})
    assert [r["device_id"] for r in rows] == ["d2", "d1", "d3"]
    assert [r["points"] for r in rows] == [2, 2, 1]
    assert [r["seconds"] for r in rows] == [4.0, 5.0, 4.0]
    assert rows[0]["answered"] == 2 and rows[0]["correct"] == 0


def test_ranking_ignores_questions_not_in_file():
    p = Players()
    p.record_round(make_session("gone", {"d1": (1.0, 0)}))
    p.record_round(make_session("q1", {"d2": (1.0, 0)}))
    assert [r["device_id"] for r in p.ranking({"q1"})] == ["d2"]


def test_fastest_top_n():
    p = Players()
    offs = {f"d{i}": (float(i + 1), i % 2) for i in range(7)}
    s = make_session(offsets=offs)
    rows = p.fastest(s)
    assert rows == [("d0", 1.0), ("d1", 2.0), ("d2", 3.0), ("d3", 4.0), ("d4", 5.0)]
    assert p.fastest(s, correct=lambda v: v.option == 1) == [("d1", 2.0), ("d3", 4.0), ("d5", 6.0)]


def test_round_trip():
    p = Players()
    p.set_name("d1", "Amy", "t1")
    p.set_check("d1", "Amy", "ok")
    p.set_name("d2", "Ben", "t2")
    p.record_round(make_session(offsets={"d1": (1.5, 0)}))
    p.check_failures = 2
    q = Players.from_dict(p.to_dict())
    assert q.guests == p.guests
    assert q.records == p.records
    assert q.guests["d2"].check == "pending"
    assert q.check_failures == 0
    empty = Players.from_dict(None)
    assert empty.guests == {} and empty.records == {}


def quiz_players():
    p = Players()
    p.record_round(make_session("q1", {"d1": (3.0, 2), "d2": (2.0, 2), "d3": (1.0, 2), "d4": (1.0, 0)}))
    p.record_round(make_session("q2", {"d1": (3.0, 1), "d2": (3.0, 1), "d4": (1.0, 0)}))
    return p


def test_quiz_ranking_correct_then_time_then_answered():
    # d1: 2 correct 6.0s; d2: 2 correct 5.0s; d3: 1 correct; d4: answered more but 0 correct
    p = Players()
    p.record_round(make_session("q1", {"d1": (3.0, 2), "d2": (2.0, 2), "d3": (1.0, 2), "d4": (1.0, 0)}))
    p.record_round(make_session("q2", {"d1": (3.0, 1), "d2": (3.0, 1), "d4": (1.0, 0), "d3": (9.0, 0)}))
    rows = p.ranking({"q1", "q2"}, {"q1": 2, "q2": 1})
    assert [r["device_id"] for r in rows] == ["d2", "d1", "d3", "d4"]
    assert [r["points"] for r in rows] == [2, 2, 1, 0]
    assert [r["correct"] for r in rows] == [2, 2, 1, 0]
    assert [r["answered"] for r in rows] == [2, 2, 2, 2]
    assert [r["seconds"] for r in rows] == [5.0, 6.0, 1.0, 0.0]


def test_quiz_ranking_uses_current_answer_key():
    p = quiz_players()
    first = p.ranking({"q1", "q2"}, {"q1": 2})
    assert first[0]["device_id"] == "d3"
    changed = p.ranking({"q1", "q2"}, {"q1": 0})
    assert [r["device_id"] for r in changed][0] == "d4" and changed[0]["points"] == 1


def test_quiz_ranking_text_and_unkeyed_questions_never_correct():
    p = Players()
    p.record_round(make_session("q1", {"d1": (2.0, 1)}))
    p.record_round(make_session("txt", {"d1": (3.0, None)}))
    p.record_round(make_session("nokey", {"d1": (4.0, 0)}))
    rows = p.ranking({"q1", "txt", "nokey"}, {"q1": 1})
    assert rows[0]["points"] == 1 and rows[0]["correct"] == 1
    assert rows[0]["answered"] == 3 and rows[0]["seconds"] == 2.0


def test_multi_record_entries_carry_options():
    p = Players()
    p.record_round(make_session("q1", {"d1": (1.0, [0, 2]), "d2": (2.0, 1)}))
    entries = p.records["q1"]["entries"]
    assert entries["d1"] == {"option": None, "options": [0, 2], "seconds": 1.0}
    assert entries["d2"] == {"option": 1, "seconds": 2.0}


def test_multi_ranking_exact_match_only():
    p = Players()
    p.record_round(make_session("q1", {"d1": (1.0, [1]), "d2": (2.0, [0, 1])}))
    points = {r["device_id"]: r["points"] for r in p.ranking({"q1"}, {"q1": (1,)})}
    assert points == {"d1": 1, "d2": 0}
    p = Players()
    p.record_round(make_session("q1", {"d1": (1.0, [0, 2]), "d2": (2.0, [2]), "d3": (3.0, [0, 1, 2])}))
    rows = p.ranking({"q1"}, {"q1": (0, 2)})
    assert {r["device_id"]: r["points"] for r in rows} == {"d1": 1, "d2": 0, "d3": 0}
    assert all(r["answered"] == 1 for r in rows)


def test_multi_ranking_mixed_with_single():
    p = Players()
    p.record_round(make_session("q1", {"d1": (1.0, [0, 2])}))
    p.record_round(make_session("q2", {"d1": (2.0, 1)}))
    rows = p.ranking({"q1", "q2"}, {"q1": (0, 2), "q2": 1})
    assert rows[0]["points"] == 2 and rows[0]["seconds"] == 3.0


def test_fastest_multi_exact_only():
    p = Players()
    s = make_session("q1", {"d1": (3.0, [0, 2]), "d2": (1.0, [0]), "d3": (2.0, [0, 1, 2]), "d4": (4.0, [0, 2])})
    assert p.fastest(s, correct=lambda v: v.options == [0, 2]) == [("d1", 3.0), ("d4", 4.0)]


def test_record_round_counts_a_guest_once_with_several_answers():
    p = Players()
    s = make_session(offsets={"d1": (2.0, None), "d2": (3.0, None)})
    t0 = datetime.fromisoformat(s.started_at)
    s.votes["d1#2"] = Vote(device_id="d1", at=(t0 + timedelta(seconds=9)).isoformat(timespec="milliseconds"), text="x")
    assert p.record_round(s) is True
    assert p.records["q1"]["entries"] == {"d1": {"option": None, "seconds": 2.0},
                                          "d2": {"option": None, "seconds": 3.0}}


def test_fastest_lists_a_guest_once():
    p = Players()
    s = make_session(offsets={"d1": (2.0, None), "d2": (3.0, None)})
    t0 = datetime.fromisoformat(s.started_at)
    s.votes["d2#2"] = Vote(device_id="d2", at=(t0 + timedelta(seconds=9)).isoformat(timespec="milliseconds"), text="x")
    assert p.fastest(s) == [("d1", 2.0), ("d2", 3.0)]
