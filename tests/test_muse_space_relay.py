import importlib.util
import json
import os
import types
import zipfile
from pathlib import Path

import pytest

# Muse's tunnel_session.py runs in Muse's Linux VM and imports fcntl, which Windows lacks.
needs_fcntl = pytest.mark.skipif(importlib.util.find_spec("fcntl") is None, reason="fcntl: POSIX only")


ROOT = Path(__file__).parents[1]
REFERENCE = ROOT / "docs" / "muse-space" / "reference"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


relay = load_module("muse_space_relay", REFERENCE / "relay.py")


def export_set(parsed):
    return relay.build_yaml(
        parsed["name"],
        parsed.get("subtitle", ""),
        parsed["language"],
        parsed.get("code", ""),
        parsed["questions"],
        audience=parsed["audience"],
        theme=parsed.get("theme"),
        append_scoreboard=False,
        math=parsed["math"],
        ai_moderation=parsed["aiModeration"],
    )


def test_relay_2_0_fields_round_trip():
    source = """
title: "2.0.0 fields"
language: en
audience: named
ai_moderation: false
questions:
  - id: pick
    type: choice
    title: "Pick all that apply"
    options: ["A", "B", "C"]
    multiple: true
    answer: [1, 3]
  - id: audience-questions
    type: text
    title: "Questions from the audience"
    time_limit: [0, 0]
    word_cloud: false
    multiple: true
  - id: read-first
    type: text
    title: "Read, then answer"
    time_limit: [10, 0]
"""
    parsed, warnings = relay.parse_yaml_set(source)

    assert warnings == []
    assert parsed["aiModeration"] is False
    assert parsed["nameCheck"] is False  # legacy alias only
    assert parsed["questions"][0]["multiple"] is True
    assert parsed["questions"][0]["selectMany"] is True  # legacy alias only
    assert parsed["questions"][1]["multiple"] is True
    assert parsed["questions"][1]["wordCloud"] is False
    assert parsed["questions"][1]["readTimeSec"] == 0
    assert parsed["questions"][1]["timeLimitSec"] == 0
    assert parsed["questions"][2]["readTimeSec"] == 10
    assert parsed["questions"][2]["timeLimitSec"] == 0

    exported = export_set(parsed)
    assert "ai_moderation: false" in exported
    assert exported.count("multiple: true") == 2
    assert "word_cloud: false" in exported
    assert "time_limit: [0, 0]" in exported
    assert "time_limit: [10, 0]" in exported
    assert "name_check" not in exported
    assert "select: many" not in exported

    reparsed, warnings = relay.parse_yaml_set(exported)
    assert warnings == []
    assert reparsed["aiModeration"] is False
    assert [q["multiple"] for q in reparsed["questions"]] == [True, True, False]
    assert reparsed["questions"][1]["wordCloud"] is False


def test_relay_legacy_yaml_migrates_with_warnings():
    source = """
title: "Legacy fields"
language: en
audience: named
name_check: false
questions:
  - id: pick
    type: choice
    title: "Pick all that apply"
    options: ["A", "B"]
    select: many
"""
    parsed, warnings = relay.parse_yaml_set(source)

    assert parsed["aiModeration"] is False
    assert parsed["questions"][0]["multiple"] is True
    assert len(warnings) == 2
    assert any("name_check" in warning for warning in warnings)
    assert any("select" in warning for warning in warnings)

    exported = export_set(parsed)
    assert "ai_moderation: false" in exported
    assert "multiple: true" in exported
    assert "name_check" not in exported
    assert "select: many" not in exported


def test_explicit_multiple_false_beats_legacy_aliases():
    exported = relay.build_yaml(
        "Canonical wins", "", "en", "", [
            {"id": "choice", "type": "choice", "title": "Pick one",
             "options": ["A", "B"], "answer": 0, "multiple": False,
             "selectMany": True, "select_many": True},
            {"id": "text", "type": "text", "title": "One answer",
             "multiple": False, "multipleAnswers": True,
             "selectMany": True, "select_many": True},
            {"id": "legacy-choice", "type": "choice", "title": "Pick many",
             "options": ["A", "B"], "selectMany": True},
            {"id": "legacy-text", "type": "text", "title": "Many answers",
             "multipleAnswers": True},
        ], audience="named", append_scoreboard=False)

    # Only the two alias-only questions export multiple: true.
    assert exported.count("multiple: true") == 2


def make_run(root, name, mtime):
    run = root / "runs" / name
    (run / "questions").mkdir(parents=True)
    (run / "questions" / "questions.yaml").write_text("title: test\n")
    (run / "run.lock").write_text("")
    (run / ".ars-reported").write_text("{}")
    os.utime(run, (mtime, mtime))
    return run


def test_package_latest_run_entry_point(tmp_path, monkeypatch):
    launch = load_module("muse_space_launch_tunnel",
                         REFERENCE / "launch_tunnel.py")
    monkeypatch.setattr(launch, "ROOT", tmp_path)
    make_run(tmp_path, "20261219-120000", 1000)
    make_run(tmp_path, "20261219-120000-2", 2000)

    launch.package_latest_run()

    archive = tmp_path / "exports" / "simple-ars-20261219-120000-2.zip"
    with zipfile.ZipFile(archive) as z:
        assert sorted(z.namelist()) == [
            "20261219-120000-2/questions/questions.yaml",
            "20261219-120000-2/run.lock",
        ]


@needs_fcntl
def test_tunnel_session_stop_entry_point(tmp_path, monkeypatch):
    tunnel_session = load_module("muse_space_tunnel_session_stop",
                                 REFERENCE / "tunnel_session.py")
    monkeypatch.setattr(tunnel_session, "ROOT", tmp_path)
    monkeypatch.setattr(tunnel_session, "TUNNEL", tmp_path / "tunnel")
    (tmp_path / "tunnel").mkdir()
    (tmp_path / "tunnel" / "session-started.json").write_text(
        json.dumps({"requested_at": 0}))
    make_run(tmp_path, "20261219-120000", 1000)
    latest = make_run(tmp_path, "20261219-120000-2", 2000)
    (latest / ".ars-reported").unlink()

    statuses = []
    monkeypatch.setattr(tunnel_session, "kill_existing", lambda: None)
    monkeypatch.setattr(tunnel_session, "post_status", statuses.append)
    monkeypatch.setattr(
        tunnel_session, "make_report",
        lambda run_dir: (None, None, "no votes recorded"))

    assert tunnel_session.stop() == 0

    archive = tmp_path / "exports" / "simple-ars-20261219-120000-2.zip"
    with zipfile.ZipFile(archive) as z:
        assert sorted(z.namelist()) == [
            "20261219-120000-2/questions/questions.yaml",
            "20261219-120000-2/run.lock",
        ]
    assert (latest / ".ars-reported").exists()
    assert statuses[0]["state"] == "idle"
    assert statuses[0]["report_skipped_reason"] == "no votes recorded"
    notify = json.loads((tmp_path / "tunnel" / "notify.json").read_text())
    assert notify["export"] == str(archive)


def load_tunnel_session_for_report(tmp_path, monkeypatch, fake_run):
    tunnel_session = load_module(
        f"muse_space_tunnel_session_{tmp_path.name}",
        REFERENCE / "tunnel_session.py")
    monkeypatch.setattr(tunnel_session, "ROOT", tmp_path)
    monkeypatch.setattr(tunnel_session, "TUNNEL", tmp_path / "tunnel")
    monkeypatch.setattr(tunnel_session, "REPORT_LOG",
                        tmp_path / "tunnel" / "report.log")
    monkeypatch.setattr(tunnel_session, "subprocess",
                        types.SimpleNamespace(run=fake_run))
    return tunnel_session


def completed(returncode=0, stdout="", stderr=""):
    return types.SimpleNamespace(
        returncode=returncode, stdout=stdout, stderr=stderr)


@needs_fcntl
def test_make_report_finishes_state_only_run_before_judging_votes(
        tmp_path, monkeypatch):
    run = tmp_path / "runs" / "20261219-120000"
    run.mkdir(parents=True)
    (run / "state.json").write_text("{}")
    # An earlier zero-vote round already has a sessions.csv row, while
    # the interrupted round's votes exist only in state.json. That
    # must not be mistaken for a finished zero-vote session.
    (run / "sessions.csv").write_text("question_id,total\nq0,0\n")
    (run / "answers.csv").write_text("question_id,answer\n")
    (run / "events.jsonl").write_text('{"type": "run_started"}\n')
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[0].endswith("simple-ars-report"):
            # Finishing the interrupted run materialises the votes and
            # the report HTML.
            (run / "answers.csv").write_text("question_id,answer\nq1,A\n")
            (run / "sessions.csv").write_text("question_id,total\nq1,1\n")
            (run / f"ars_report_{run.name}.html").write_text("<p>report</p>")
            return completed(stdout="Finished it from state.json")
        Path(cmd[-1]).write_bytes(b"%PDF-test")
        return completed()

    tunnel_session = load_tunnel_session_for_report(
        tmp_path, monkeypatch, fake_run)
    report, error, skipped = tunnel_session.make_report(run)

    assert calls[0][0].endswith("simple-ars-report")
    assert report == str(run / f"ars_report_{run.name}.pdf")
    assert error is None
    assert skipped is None


@needs_fcntl
def test_make_report_no_finished_questions_is_zip_only_skip(
        tmp_path, monkeypatch):
    run = tmp_path / "runs" / "20261219-120000"
    run.mkdir(parents=True)
    (run / "state.json").write_text("{}")
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return completed(
            returncode=2,
            stderr=f"{run} has no finished questions yet "
                   "(sessions.csv is written when simple-ars stops).")

    tunnel_session = load_tunnel_session_for_report(
        tmp_path, monkeypatch, fake_run)
    report, error, skipped = tunnel_session.make_report(run)

    assert len(calls) == 1
    assert report is None
    assert error is None
    assert "no votes were recorded" in skipped


@needs_fcntl
def test_make_report_finish_failure_is_not_no_votes(tmp_path, monkeypatch):
    run = tmp_path / "runs" / "20261219-120000"
    run.mkdir(parents=True)
    (run / "state.json").write_text("{}")

    def fake_run(cmd, **kwargs):
        return completed(
            returncode=2,
            stderr="This run did not stop, and its state.json can't be read")

    tunnel_session = load_tunnel_session_for_report(
        tmp_path, monkeypatch, fake_run)
    report, error, skipped = tunnel_session.make_report(run)

    assert report is None
    assert "state.json can't be read" in error
    assert skipped is None
