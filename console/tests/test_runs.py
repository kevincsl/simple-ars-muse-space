"""The Results tab's list of classes: real run folders made by the core's engine."""

import subprocess
import sys
from pathlib import Path

from simple_ars.questions import load_questions
from simple_ars.state import Engine
from simple_ars.storage import RunStorage

from simple_ars_console.runs import find_run, list_runs

QUESTIONS = """
title: Test talk
language: en
questions:
  - id: q1
    type: choice
    title: First?
    options: [A, B, C]
  - id: q2
    type: text
    title: Second?
"""

HOLDER = (
    "import sys, time\n"
    "from simple_ars.storage import RunLock\n"
    "l = RunLock(sys.argv[1]); assert l.acquire()\n"
    "print('held', flush=True)\n"
    "time.sleep(60)\n"
)


def make_run(runs_dir: Path, name: str, votes: bool = True, stop: bool = True, report: bool = False) -> Path:
    """A run folder written by a real engine. stop=False leaves it as after a power cut."""
    qpath = runs_dir.parent / f"{name}.yaml"
    qpath.write_text(QUESTIONS, encoding="utf-8")
    qfile, _ = load_questions(qpath)
    d = runs_dir / name
    storage = RunStorage(d)
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=storage, question_file=str(qpath))
    e.public_url = "http://test.local"
    e.start()
    if votes:
        e.action("next", None)
        sid = e.session.id
        e.action("start", sid)
        e.vote(e.current, device_id="d1", session_id=sid, option=0)
        e.vote(e.current, device_id="d2", session_id=sid, option=2)
        e.action("stop", sid)
    if stop:
        e.shutdown()
    storage.close()
    if report:
        (d / f"ars_report_{name}.pdf").write_bytes(b"%PDF")
    return d


def test_statuses_newest_first_and_strays_ignored(tmp_path):
    runs = tmp_path / "runs"
    make_run(runs, "20261201-090000", report=True)
    make_run(runs, "20261202-090000")
    make_run(runs, "20261203-090000", stop=False)
    make_run(runs, "20261204-090000", votes=False)
    make_run(runs, "20261205-090000", votes=False, stop=False)
    (runs / "console-20261206.log").write_text("x")
    (runs / "20261207-090000").mkdir()  # no state.json
    (runs / "20261208-090000-8000").mkdir()  # not a run folder name
    (runs / "20261208-090000-8000" / "state.json").write_text("{}")
    (runs / "20261209-090000").mkdir()  # a state.json the core can't read
    (runs / "20261209-090000" / "state.json").write_text("not json")
    got = list_runs(runs)
    assert [(r["name"], r["status"]) for r in got] == [
        ("20261205-090000", "no_answers"),
        ("20261204-090000", "no_answers"),
        ("20261203-090000", "did_not_stop"),
        ("20261202-090000", "no_report"),
        ("20261201-090000", "report_ready"),
    ]
    ready = got[-1]
    assert ready["title"] == "Test talk" and ready["answered"] == 1 and ready["report"].endswith(".pdf")
    assert ready["started_at"] and ready["run_dir"] == str(runs / "20261201-090000")
    assert got[2]["answered"] == 1 and got[2]["stopped"] is False


def test_running_run(tmp_path):
    runs = tmp_path / "runs"
    d = make_run(runs, "20261210-090000", stop=False)
    p = subprocess.Popen([sys.executable, "-c", HOLDER, str(d)], stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "held"
        assert [r["status"] for r in list_runs(runs)] == ["running"]
    finally:
        p.kill()
        p.wait()
    assert [r["status"] for r in list_runs(runs)] == ["did_not_stop"]


def test_missing_folder_and_bad_names(tmp_path):
    assert list_runs(tmp_path / "nothing") == []
    runs = tmp_path / "runs"
    make_run(runs, "20261211-090000")
    assert find_run(runs, "20261211-090000")["status"] == "no_report"
    for name in ("../x", "", "20261211-090000/..", "..", "nope"):
        assert find_run(runs, name) is None
