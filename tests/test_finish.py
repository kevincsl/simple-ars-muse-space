"""Finishing a run that did not stop (power cut, killed process): what Ctrl-C would have written, from state.json."""

import csv
import json
import shutil
import subprocess
import sys

import pytest

from simple_ars import report
from simple_ars.finish import FinishError, did_not_stop, finish_run
from simple_ars.questions import load_questions
from simple_ars.state import Engine
from simple_ars.storage import QUESTION_COPY, RunStorage, copy_questions, read_state

from conftest import MULTI_TEXT, NAMED, SAMPLE

FINISH_LINE = ("This run did not stop (the computer may have shut down). Finished it from state.json: "
               "{n} questions with answers.")


def make_run(tmp_path, text=SAMPLE, name="run", copy=False):
    """A run folder made by a real engine; the caller never calls shutdown(), as after a power cut."""
    qpath = tmp_path / f"{name}.yaml"
    qpath.write_text(text, encoding="utf-8")
    qfile, _ = load_questions(qpath)
    d = tmp_path / "runs" / name
    storage = RunStorage(d)
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=storage, question_file=str(qpath))
    e.public_url = "http://test.local"
    if copy:
        assert copy_questions(qpath, [], d) is None
        e.question_copy = QUESTION_COPY
    e.start()
    return e, storage, d, qpath


def crash(storage):
    storage.close()  # files closed as the OS would; no shutdown(), no run_stopped


def stop(e, storage):
    e.shutdown()
    storage.close()


def events(d):
    return [json.loads(line) for line in (d / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def rows(d, name):
    p = d / name
    if not p.exists():
        return None
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def two_rounds(e):
    """q1: 2 votes, then Next (kept round, rows written); q2: open round with 3 answers."""
    e.action("next", None)
    sid = e.session.id
    e.action("start", sid)
    e.vote(e.current, device_id="d1", session_id=sid, option=0)
    e.vote(e.current, device_id="d2", session_id=sid, option=2)
    e.action("stop", sid)
    e.action("next", sid)
    sid = e.session.id
    e.action("start", sid)
    for dev, text in (("d1", "one"), ("d2", "two"), ("d3", "three")):
        e.vote(e.current, device_id=dev, session_id=sid, text=text)


def without_times(table):
    """CSV rows with timestamp-like columns blanked."""
    header, *body = table
    drop = {i for i, h in enumerate(header) if h in ("started_at", "stopped_at", "at", "seconds")}
    return [header] + [[c if i not in drop else "" for i, c in enumerate(r)] for r in body]


def test_did_not_stop_rules(tmp_path):
    e, storage, d, qpath = make_run(tmp_path)
    assert did_not_stop(d)
    stop(e, storage)
    assert not did_not_stop(d)

    snap = read_state(d)
    storage = RunStorage(d)
    e2 = Engine(load_questions(qpath)[0], run_secret=bytes.fromhex(snap["run_secret"]),
                presenter_key=snap["presenter_key"], sink=storage, question_file=snap["question_file"])
    e2.rebuild(snap)
    storage.event("run_started")  # a folder whose run began again after it stopped
    assert did_not_stop(d)

    assert not did_not_stop(tmp_path / "nothing-here")


def test_finish_writes_rows_like_ctrl_c(tmp_path):
    e, storage, d, _ = make_run(tmp_path, name="crashed")
    two_rounds(e)
    crash(storage)
    twin, twin_storage, twin_d, _ = make_run(tmp_path, name="stopped")
    two_rounds(twin)
    stop(twin, twin_storage)

    assert finish_run(d) == 2
    sessions = rows(d, "sessions.csv")
    assert [r[0] for r in sessions[1:]] == ["1", "2"]  # each round once
    assert len(rows(d, "answers.csv")) == 1 + 5
    types = [ev["type"] for ev in events(d)]
    assert types[-1] == "run_stopped" and "run_finished_later" in types
    assert types[types.index("run_finished_later"):] == ["run_finished_later", "session_ended", "run_stopped"]
    assert not did_not_stop(d)
    for name in ("sessions.csv", "answers.csv"):
        assert without_times(rows(d, name)) == without_times(rows(twin_d, name))


def test_finish_after_an_earlier_ctrl_c_and_a_later_start(tmp_path):
    """Stopped with Ctrl-C (live round written as "shutdown"), started again, more votes, then a power cut."""
    e, storage, d, qpath = make_run(tmp_path)
    two_rounds(e)
    stop(e, storage)
    snap = read_state(d)
    storage = RunStorage(d)
    e2 = Engine(load_questions(qpath)[0], run_secret=bytes.fromhex(snap["run_secret"]),
                presenter_key=snap["presenter_key"], sink=storage, question_file=snap["question_file"])
    e2.rebuild(snap)
    storage.event("run_started")
    storage.forget_session_rows(e2.session.id)  # the live round is open again
    e2.vote(e2.current, device_id="d4", session_id=e2.session.id, text="four")
    crash(storage)

    assert finish_run(d) == 2
    sessions = rows(d, "sessions.csv")
    assert [r[0] for r in sessions[1:]] == ["1", "2"]
    assert sessions[2][7] == "4"
    assert len(rows(d, "answers.csv")) == 1 + 6


def test_finish_drops_shutdown_rows_left_by_a_later_start_that_died_early(tmp_path):
    """Ctrl-C wrote the live round, then a later start died before taking those rows out: still once."""
    e, storage, d, _ = make_run(tmp_path)
    two_rounds(e)
    stop(e, storage)
    with open(d / "events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": "x", "type": "run_started"}) + "\n")
    assert did_not_stop(d)
    finish_run(d)
    assert [r[0] for r in rows(d, "sessions.csv")[1:]] == ["1", "2"]
    assert len(rows(d, "answers.csv")) == 1 + 5


def test_finish_multi_text_rows_once(tmp_path):
    e, storage, d, _ = make_run(tmp_path, text=MULTI_TEXT)
    e.action("next", None)
    e.action("next", e.session.id)  # q2: several answers per phone
    sid = e.session.id
    e.action("start", sid)
    for i, text in enumerate(("a", "b", "c")):
        e.vote(e.current, device_id="d1", session_id=sid, text=text, send_id=f"s{i}")
    crash(storage)

    assert finish_run(d) == 1
    assert [r[0] for r in rows(d, "sessions.csv")[1:]] == [str(sid)]
    assert len(rows(d, "answers.csv")) == 1 + 3


def test_finish_named_run_writes_names_and_scores(tmp_path):
    text = NAMED.replace("audience: named\n", "audience: named\nai_moderation: false\n")
    e, storage, d, _ = make_run(tmp_path, text=text)
    e.set_name("d1", "Amy")
    e.set_name("d2", "Ben")
    e.action("next", None)
    sid = e.session.id
    e.action("start", sid)
    e.vote(e.current, device_id="d1", session_id=sid, option=1)
    crash(storage)
    assert not (d / "names.csv").exists() or "Amy" not in (d / "names.csv").read_text(encoding="utf-8-sig")

    assert finish_run(d) == 1
    names = (d / "names.csv").read_text(encoding="utf-8-sig")
    assert "Amy" in names and "Ben" in names
    assert (d / "scores.csv").exists()
    assert "Amy" in "".join(",".join(r) for r in rows(d, "answers.csv"))


def test_finish_uses_copy_when_original_deleted(tmp_path):
    e, storage, d, qpath = make_run(tmp_path, copy=True)
    two_rounds(e)
    crash(storage)
    qpath.unlink()
    assert finish_run(d) == 2
    assert len(rows(d, "answers.csv")) == 1 + 5


def test_finish_without_questions_writes_nothing(tmp_path):
    e, storage, d, qpath = make_run(tmp_path)
    two_rounds(e)
    crash(storage)
    qpath.unlink()
    before = (d / "events.jsonl").read_bytes()
    state_before = (d / "state.json").read_bytes()
    with pytest.raises(FinishError) as err:
        finish_run(d)
    assert str(err.value).startswith("This run did not stop, and its question file can't be read: ")
    assert str(qpath) in str(err.value)
    assert (d / "events.jsonl").read_bytes() == before
    assert (d / "state.json").read_bytes() == state_before
    assert (d / "sessions.csv").exists()  # q1's kept round, written when the presenter left it
    assert len(rows(d, "sessions.csv")) == 2
    assert not (d / "answers.csv").read_text(encoding="utf-8-sig").count("three")


def test_finish_without_questions_and_no_rows_has_no_sessions_csv(tmp_path):
    e, storage, d, qpath = make_run(tmp_path)
    e.action("next", None)
    sid = e.session.id
    e.action("start", sid)
    e.vote(e.current, device_id="d1", session_id=sid, option=0)
    crash(storage)
    qpath.unlink()
    with pytest.raises(FinishError):
        finish_run(d)
    assert not (d / "sessions.csv").exists()


def test_report_main_finishes_then_reports(tmp_path, monkeypatch, capsys):
    e, storage, d, _ = make_run(tmp_path)
    two_rounds(e)
    crash(storage)
    monkeypatch.setenv("SIMPLE_ARS_BROWSER", str(tmp_path / "no-such-browser"))
    report.main([str(d), "--no-ai"])
    out = capsys.readouterr().out
    assert FINISH_LINE.format(n=2) in out
    assert (d / "ars_report_run.html").exists()
    report.main([str(d), "--no-ai"])
    out = capsys.readouterr().out
    assert "did not stop" not in out and "Report:" in out


def test_report_main_explains_a_run_it_cannot_finish(tmp_path, capsys):
    e, storage, d, qpath = make_run(tmp_path)
    two_rounds(e)
    crash(storage)
    qpath.unlink()
    with pytest.raises(SystemExit) as code:
        report.main([str(d), "--no-ai"])
    assert code.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("This run did not stop, and its question file can't be read: ")
    assert "Traceback" not in err


HOLDER = (
    "import sys, time\n"
    "from simple_ars.storage import RunLock\n"
    "l = RunLock(sys.argv[1]); assert l.acquire()\n"
    "print('held', flush=True)\n"
    "time.sleep(60)\n"
)


def test_report_main_refuses_locked_run(tmp_path, capsys):
    e, storage, d, _ = make_run(tmp_path)
    two_rounds(e)
    crash(storage)
    p = subprocess.Popen([sys.executable, "-c", HOLDER, str(d)], stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "held"
        events_before = (d / "events.jsonl").read_bytes()
        with pytest.raises(SystemExit) as code:
            report.main([str(d), "--no-ai"])
        assert code.value.code == 3
        assert "This run is still going. Stop simple-ars first, then make the report." in capsys.readouterr().err
        assert (d / "events.jsonl").read_bytes() == events_before
    finally:
        p.kill()
        p.wait()


def test_title_only_run(tmp_path, capsys):
    e, storage, d, _ = make_run(tmp_path)
    crash(storage)
    assert finish_run(d) == 0
    assert not (d / "sessions.csv").exists()
    assert [ev["type"] for ev in events(d)][-2:] == ["run_finished_later", "run_stopped"]
    with pytest.raises(SystemExit) as code:
        report.main([str(d), "--no-ai"])
    assert code.value.code == 2
    captured = capsys.readouterr()
    assert "has no finished questions yet" in captured.err
    assert "did not stop" not in captured.out  # finished already, so no finish line the second time


def test_finish_turns_os_errors_into_a_plain_message(tmp_path, monkeypatch):
    e, storage, d, _ = make_run(tmp_path)
    crash(storage)

    def no_lock(self):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("simple_ars.storage.RunLock.acquire", no_lock)
    with pytest.raises(FinishError, match="Permission denied"):
        finish_run(d)


def test_is_running_false_when_the_lock_cannot_be_opened(tmp_path, monkeypatch):
    from simple_ars.storage import is_running

    (tmp_path / "run.lock").write_text("")

    def no_lock(self):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("simple_ars.storage.RunLock.acquire", no_lock)
    assert not is_running(tmp_path)


def test_finish_keeps_votes_when_the_question_was_renamed_since(tmp_path, monkeypatch, capsys):
    """A run from before run copies: the original was edited after the talk (q1 renamed). Nothing is lost."""
    e, storage, d, qpath = make_run(tmp_path)
    e.action("next", None)
    sid = e.session.id
    e.action("start", sid)
    e.vote(e.current, device_id="d1", session_id=sid, option=1)
    e.vote(e.current, device_id="d2", session_id=sid, option=2)
    crash(storage)
    state_before = (d / "state.json").read_bytes()
    qpath.write_text(SAMPLE.replace("id: q1", "id: first"), encoding="utf-8")
    lines = []

    assert finish_run(d, log=lines.append) == 1
    assert (d / "state.json").read_bytes() == state_before
    assert lines[0] == f"This run has no copy of its question file; used {qpath} as it is now."
    assert "'q1'" in lines[1] and "written as recorded" in lines[1]
    session = rows(d, "sessions.csv")[1]
    assert session[:4] == [str(sid), "q1", "", ""] and session[7] == "2"
    answers = rows(d, "answers.csv")
    assert [(r[1], r[3], r[11]) for r in answers[1:]] == [("q1", "d1", "2"), ("q1", "d2", "3")]

    monkeypatch.setenv("SIMPLE_ARS_BROWSER", str(tmp_path / "no-such-browser"))
    report.main([str(d), "--no-ai"])
    out = capsys.readouterr().out
    assert "Report:" in out and f"used {qpath} as it is now" in out


def test_finish_keeps_votes_when_an_option_was_removed_since(tmp_path):
    e, storage, d, qpath = make_run(tmp_path)
    e.action("next", None)
    sid = e.session.id
    e.action("start", sid)
    e.vote(e.current, device_id="d1", session_id=sid, option=2)  # "C"
    crash(storage)
    state_before = (d / "state.json").read_bytes()
    qpath.write_text(SAMPLE.replace("options: [A, B, C]", "options: [A, B]"), encoding="utf-8")

    assert finish_run(d, log=lambda line: None) == 1
    assert (d / "state.json").read_bytes() == state_before
    session = rows(d, "sessions.csv")[1]
    assert session[:4] == [str(sid), "q1", "choice", "First?"]  # the question is still there by id
    assert [(r[3], r[11]) for r in rows(d, "answers.csv")[1:]] == [("d1", "3")]


def test_finish_never_rewrites_state_json_even_when_kept_rounds_no_longer_fit(tmp_path):
    e, storage, d, qpath = make_run(tmp_path)
    two_rounds(e)  # q1 kept with 2 votes (rows written when left), q2 live
    crash(storage)
    state_before = (d / "state.json").read_bytes()
    qpath.write_text(SAMPLE.replace("id: q1", "id: first"), encoding="utf-8")
    assert finish_run(d, log=lambda line: None) == 2
    assert (d / "state.json").read_bytes() == state_before
    assert [r[0] for r in rows(d, "sessions.csv")[1:]] == ["1", "2"]
    assert len(rows(d, "answers.csv")) == 1 + 5


def test_cannot_read_names_the_parse_error(tmp_path):
    e, storage, d, qpath = make_run(tmp_path)
    crash(storage)
    qpath.write_text("questions: [unclosed\n", encoding="utf-8")
    with pytest.raises(FinishError) as err:
        finish_run(d, log=lambda line: None)
    assert "YAML syntax error" in str(err.value)


def test_a_copy_that_does_not_load_falls_back_to_the_original(tmp_path):
    from simple_ars.finish import load_run_questions

    e, storage, d, qpath = make_run(tmp_path, copy=True)
    crash(storage)
    (d / QUESTION_COPY).write_text("questions: [unclosed\n", encoding="utf-8")
    qfile, why = load_run_questions(d, read_state(d))
    assert why is None and qfile.title == "Test talk"


def test_report_on_a_stopped_run_without_copy_says_which_file_it_used(tmp_path, monkeypatch, capsys):
    e, storage, d, qpath = make_run(tmp_path)
    two_rounds(e)
    stop(e, storage)
    monkeypatch.setenv("SIMPLE_ARS_BROWSER", str(tmp_path / "no-such-browser"))
    report.main([str(d), "--no-ai"])
    assert f"This run has no copy of its question file; used {qpath} as it is now." in capsys.readouterr().out
