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


# --- the simple-ars layer (ars-layer.js) ---

LAYER_JS = SKILL / "ars-layer.js"

# Exact strings from the reference copy and the spec (Global Constraints), by their STRINGS key
LAYER_EXACT = {
    "heading": "simple-ars presenter link",
    "use": "Use this link",
    "forget": "Forget link",
    "notNow": "Not now",
    "askEach": "Ask me at every presentation (don\u2019t save the link)",
    "redraw": "Redraw",
    "link": "Link\u2026",
    "linkTip": "Change or forget the presenter link. If the presenter screen asks for a key, "
               "simple-ars was restarted with a new key: paste the new link here.",
    "noAnswer": "simple-ars doesn\u2019t answer. To change the link, use \u201cLink\u2026\u201d at the bottom right.",
}


def _layer_strings():
    import re

    src = LAYER_JS.read_text(encoding="utf-8")
    m = re.search(r"const STRINGS = (\{.*?\n\}); // end STRINGS", src, re.S)
    assert m, "STRINGS block not found"
    return json.loads(m.group(1))


def test_layer_never_sets_innerhtml():
    src = LAYER_JS.read_text(encoding="utf-8")
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert bad not in src, bad


def test_layer_strings_exact():
    import re

    strings = _layer_strings()
    en, zh = strings["en"], strings["zh-TW"]
    assert set(en) == set(zh)
    for key, text in LAYER_EXACT.items():
        assert en[key] == text, key
    for key, text in zh.items():
        assert text and text != en[key], key
        assert not any(ch in text for ch in "们这说为个设简体湾连键画"), key  # never Simplified Chinese
    for key in LAYER_EXACT:
        assert re.search(r"[\u4e00-\u9fff]", zh[key]), key


def test_layer_storage_keys():
    import re

    src = LAYER_JS.read_text(encoding="utf-8")
    assert "sessionStorage" not in src and "document.cookie" not in src
    names = set(re.findall(r"['\"](simple-ars-deck-[\w-]*)['\"]", src))
    assert names == {"simple-ars-deck-link", "simple-ars-deck-ask"}
    # localStorage is only touched through one getter and one setter taking the key as a parameter
    calls = re.findall(r"localStorage\.(\w+)\(([^,)]*)", src)
    assert calls and all(arg.strip() == "k" for _, arg in calls), calls
    assert src.count("localStorage") == len(calls)
