import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "add-ars-to-slides"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SKILL / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


deckmap = _load("deckmap")


def test_note_ids_both_forms():
    text = "x\nsimple-ars: weaver-1820\nsimple_ars 題目 ai-dividend"
    assert deckmap.note_ids(text) == ["weaver-1820", "ai-dividend"]


def test_note_ids_variants_and_duplicates():
    text = "simple_ars 題目：a1\n  simple-ars: title\nsimple-ars: a1\nsimple-ars: A1"
    assert deckmap.note_ids(text) == ["a1", "title", "A1"]


def test_question_ids_from_sample():
    from simple_ars.questions import parse_questions

    text = (ROOT / "questions" / "sample.yaml").read_text(encoding="utf-8")
    qf, _ = parse_questions(text)
    assert deckmap.question_ids(text) == [q.id for q in qf.questions]


def _write(tmp_path, data):
    p = tmp_path / "map.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def test_load_map_rejects_unknown_id(tmp_path):
    p = _write(tmp_path, {"slides": {"3": "nope"}})
    with pytest.raises(deckmap.MapError):
        deckmap.load_map(p, ["a", "b"])
    assert deckmap.load_map(p, None) == {3: "nope"}


def test_load_map_allows_title_and_empty(tmp_path):
    p = _write(tmp_path, {"slides": {"1": "title", "2": "", "4": "a"}})
    assert deckmap.load_map(p, ["a"]) == {1: "title", 2: "", 4: "a"}


def test_load_map_rejects_bad_shapes(tmp_path):
    for data in ({"slides": {"x": "a"}}, {"slides": {"0": "a"}},
                 {"slides": {}, "other": 1}, {"slides": {"1": 5}}, [1]):
        with pytest.raises(deckmap.MapError):
            deckmap.load_map(_write(tmp_path, data), ["a"])


def test_map_json_has_no_other_keys():
    out = json.loads(deckmap.map_json({2: "a", 1: "title"}))
    assert out == {"slides": {"1": "title", "2": "a"}}
