"""The run folder keeps a copy of the question file and its pictures."""

from pathlib import Path

from simple_ars.__main__ import keep_question_copy
from simple_ars.questions import load_questions
from simple_ars.state import Engine
from simple_ars.storage import QUESTION_COPY, RunStorage, copy_questions

from conftest import png_bytes

YAML = """title: Copy talk
theme:
  logo: logo.png
questions:
  - id: q1
    type: choice
    title: Pick
    image: "figures/a b/圖.png"
    options:
      - {text: Red, image: opt.png}
      - Blue
  - id: p1
    type: page
    title: Info
    image: page.png
"""


def make_talk(tmp_path, yaml=YAML):
    d = tmp_path / "talk"
    (d / "figures" / "a b").mkdir(parents=True)
    for rel in ("figures/a b/圖.png", "opt.png", "page.png", "logo.png"):
        (d / rel).write_bytes(png_bytes(8, 8))
    q = d / "talk.yaml"
    q.write_text(yaml, encoding="utf-8")
    return q


def test_copy_writes_yaml_and_pictures(tmp_path):
    q = make_talk(tmp_path)
    qfile, _ = load_questions(q)
    run = tmp_path / "run"
    assert copy_questions(q, qfile.picture_paths(), run) is None
    for rel in ("figures/a b/圖.png", "opt.png", "page.png", "logo.png"):
        assert (run / "questions" / rel).read_bytes() == (q.parent / rel).read_bytes()
    assert (run / QUESTION_COPY).read_bytes() == q.read_bytes()
    assert len(qfile.picture_paths()) == 4


def test_copy_skips_outside_pictures(tmp_path):
    q = make_talk(tmp_path)
    (tmp_path / "x.png").write_bytes(png_bytes(8, 8))
    run = tmp_path / "run"
    assert copy_questions(q, [tmp_path / "x.png"], run) is None
    assert not list((run / "questions").glob("*.png"))


def test_copy_replaces_old_copy(tmp_path):
    q = make_talk(tmp_path)
    run = tmp_path / "run"
    (run / "questions").mkdir(parents=True)
    (run / "questions" / "old.png").write_bytes(b"x")
    assert copy_questions(q, [], run) is None
    assert not (run / "questions" / "old.png").exists()


def test_copy_failure_returns_reason(tmp_path):
    q = make_talk(tmp_path)
    run = tmp_path / "run"
    run.mkdir()
    (run / "questions").write_text("a file", encoding="utf-8")
    # a file in the way is replaced; a missing source makes the failure real
    reason = copy_questions(tmp_path / "missing.yaml", [], run)
    assert isinstance(reason, str) and reason


def test_run_started_has_question_copy(qfile, tmp_path):
    for copy in (QUESTION_COPY, None):
        storage = RunStorage(tmp_path / f"r{bool(copy)}")
        e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=storage)
        e.question_copy = copy
        e.start()
        storage.close()
        import json
        ev = json.loads((storage.dir / "events.jsonl").read_text(encoding="utf-8").splitlines()[0])
        assert ev["type"] == "run_started"
        assert ("question_copy" in ev) == bool(copy)
        assert ev.get("question_copy") == copy or copy is None


def test_keep_question_copy_ok_and_warning(tmp_path, capsys):
    q = make_talk(tmp_path)
    qfile, _ = load_questions(q)
    run = tmp_path / "run"
    assert keep_question_copy(q, qfile, run) == QUESTION_COPY
    assert (run / QUESTION_COPY).is_file()
    # copying again into the same run folder works
    assert keep_question_copy(q, qfile, run) == QUESTION_COPY
    assert keep_question_copy(tmp_path / "missing.yaml", qfile, run) is None
    assert "warning: could not copy the question file into the run folder:" in capsys.readouterr().err


def test_failed_copy_keeps_the_previous_copy(tmp_path):
    q = make_talk(tmp_path)
    qfile, _ = load_questions(q)
    run = tmp_path / "run"
    assert copy_questions(q, qfile.picture_paths(), run) is None
    before = (run / QUESTION_COPY).read_bytes()
    assert copy_questions(tmp_path / "missing.yaml", [], run)
    assert (run / QUESTION_COPY).read_bytes() == before
    assert (run / "questions" / "opt.png").is_file()
    assert not (run / "questions.tmp").exists()


def test_source_inside_the_runs_own_copy(tmp_path):
    q = make_talk(tmp_path)
    qfile, _ = load_questions(q)
    run = tmp_path / "run"
    assert copy_questions(q, qfile.picture_paths(), run) is None
    own = run / QUESTION_COPY
    qfile2, _ = load_questions(own)
    assert copy_questions(own, qfile2.picture_paths(), run) is None
    assert own.read_bytes() == q.read_bytes()
    assert (run / "questions" / "figures" / "a b" / "圖.png").is_file()
    assert not (run / "questions.tmp").exists()
