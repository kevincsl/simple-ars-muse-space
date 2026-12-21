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


# --- A1: build_deck.py (the shipped player) ---

import base64
import shutil
import subprocess
import sys

BUILD = SKILL / "build_deck.py"
DECK = ROOT / "tests" / "fixtures" / "add-ars-to-slides" / "deck"
SAMPLE_Q = ROOT / "questions" / "sample.yaml"
# A 1x1 PNG
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64


def _run(*args):
    return subprocess.run([sys.executable, str(BUILD), *map(str, args)], capture_output=True, text=True)


def _deck_copy(tmp_path):
    d = tmp_path / "deck"
    shutil.copytree(DECK, d)
    return d


def _edit_slide(d, sid, old, new):
    p = d / "project" / "slides" / f"{sid}.html"
    text = p.read_text(encoding="utf-8")
    assert old in text
    p.write_text(text.replace(old, new, 1), encoding="utf-8")


def _map(tmp_path, slides=None):
    p = tmp_path / "map.json"
    p.write_text(json.dumps({"slides": slides or {"2": "opening-most-complex", "3": "trucks-who-pays", "5": "title"}}),
                 encoding="utf-8")
    return p


def _build(tmp_path, d, *extra):
    out = tmp_path / "out.html"
    r = _run("build", d, _map(tmp_path), "--questions", SAMPLE_Q, "-o", out, *extra)
    return r, out


def _templates(html_text):
    import re

    return re.findall(r'<template class="pl-slide" data-id="([^"]+)"', html_text)


def test_list_counts_and_note_ids():
    r = _run("list", DECK)
    assert r.returncode == 0, r.stderr
    rows = json.loads(r.stdout)
    assert [x["id"] for x in rows] == ["cover", "q-opening", "two-questions", "shapes", "join"]
    assert [x["n"] for x in rows] == [1, 2, 3, 4, 5]
    assert [x["hidden"] for x in rows] == [False] * 5
    by = {x["id"]: x for x in rows}
    assert by["cover"]["label"] == "AI and the Future of Work"
    assert by["cover"]["notes"] == "The cover. No simple-ars here."
    assert by["q-opening"]["label"] == "What\u2019s the most complex thing you\u2019ve done with AI?"
    assert by["q-opening"]["note_ids"] == ["opening-most-complex"]
    assert by["two-questions"]["note_ids"] == ["trucks-who-pays", "ai-dividend"]
    assert by["join"]["note_ids"] == ["title"]
    assert by["cover"]["note_ids"] == []


def test_list_flags_unsupported():
    rows = {x["id"]: x for x in json.loads(_run("list", DECK).stdout)}
    assert "x-shape" in rows["shapes"]["unsupported"]
    assert all(rows[s]["unsupported"] == [] for s in ("cover", "q-opening", "two-questions", "join"))


def test_list_flags_inline_deck_and_other_features(tmp_path):
    d = _deck_copy(tmp_path)
    dj = d / "project" / "deck.json"
    data = json.loads(dj.read_text(encoding="utf-8"))
    del data["format"]
    dj.write_text(json.dumps(data), encoding="utf-8")
    _edit_slide(d, "cover", "<aside>", '<x-icon name="Check"></x-icon><p data-build-in="fade" data-timing="x">a</p>'
                '<div data-artifact="https://claude.ai/x" data-live></div><x-connector x1="0" y1="0" x2="9" y2="9">'
                '</x-connector><aside>')
    rows = {x["id"]: x for x in json.loads(_run("list", d).stdout)}
    assert set(rows["cover"]["unsupported"]) >= {"inline-styles", "x-icon", "x-connector", "data-timing",
                                                  "data-artifact", "data-build-in"}
    assert "inline-styles" in rows["join"]["unsupported"]


def test_list_flags_code_frames(tmp_path):
    d = _deck_copy(tmp_path)
    _edit_slide(d, "cover", '<p class="eyebrow">', '<x-embed id="scene" style="position:absolute;left:0;top:0;'
                'width:1920px;height:1080px"><p>x</p></x-embed><p class="eyebrow">')
    rows = {x["id"]: x for x in json.loads(_run("list", d).stdout)}
    assert "scene" in rows["cover"]["unsupported"]


def test_hidden_slide_left_out(tmp_path):
    d = _deck_copy(tmp_path)
    _edit_slide(d, "two-questions", '<section id="two-questions">', '<section id="two-questions" hidden>')
    rows = json.loads(_run("list", d).stdout)
    by = {x["id"]: x for x in rows}
    assert by["two-questions"]["hidden"] is True and by["two-questions"]["n"] is None
    assert [by[s]["n"] for s in ("cover", "q-opening", "shapes", "join")] == [1, 2, 3, 4]
    out = tmp_path / "out.html"
    r = _run("build", d, _map(tmp_path, {"2": "opening-most-complex", "4": "title"}), "--questions", SAMPLE_Q,
             "-o", out)
    assert r.returncode == 0, r.stderr
    assert _templates(out.read_text(encoding="utf-8")) == ["cover", "q-opening", "shapes", "join"]


def test_build_one_file_in_order(tmp_path):
    r, out = _build(tmp_path, DECK)
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    assert text.startswith("<!DOCTYPE html>")
    assert _templates(text) == ["cover", "q-opening", "two-questions", "shapes", "join"]
    assert 'class="note fragment"' in text  # fragments are the player's steps
    import re

    m = re.search(r'<script type="application/json" id="ars-map">(.*?)</script>', text, re.S)
    assert json.loads(m.group(1)) == {"slides": {"2": "opening-most-complex", "3": "trucks-who-pays", "5": "title"}}
    assert "window.ArsLayer" in text and "ArsLayer.start" in text  # layer and player adapter
    assert "#ars-box" in text and "#pl-stage" in text  # both style sheets
    assert "simple-ars presenter link" in text  # keys help names L
    assert '<script src=' not in text and '<link rel="stylesheet" href="http' not in text  # nothing to fetch
    deck = json.loads(re.search(r'<script type="application/json" id="pl-deck">(.*?)</script>', text, re.S).group(1))
    assert (deck["w"], deck["h"]) == (1920, 1080)


def test_build_size_and_fonts(tmp_path):
    d = _deck_copy(tmp_path)
    (d / "assets").mkdir()
    (d / "assets" / "font1").write_bytes(b"wOF2" + b"\x00" * 40)
    (d / "project" / "ds" / "acme" / "fonts").mkdir(parents=True)
    (d / "project" / "ds" / "acme" / "fonts" / "Bold.woff2").write_bytes(b"wOF2" + b"\x01" * 40)
    dj = d / "project" / "deck.json"
    data = json.loads(dj.read_text(encoding="utf-8"))
    data["size"] = "4:3"
    data["faces"] = {
        "inter": {"family": "Inter", "href": "https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap"},
        "acme-sans": {"family": "Acme Sans", "src": "/_blob/font1",
                      "files": [{"src": "/_blob/font1", "weight": 400},
                                {"src": "project/ds/acme/fonts/Bold.woff2", "weight": 700, "style": "italic"}]},
    }
    dj.write_text(json.dumps(data), encoding="utf-8")
    r, out = _build(tmp_path, d)
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    assert '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&amp;display=swap">' in text
    assert text.count("font-family:\"Acme Sans\"") == 2 and "font/woff2;base64," in text
    assert "font-weight:700;font-style:italic" in text
    assert "_blob/" not in text and "project/ds/" not in text
    import re

    deck = json.loads(re.search(r'<script type="application/json" id="pl-deck">(.*?)</script>', text, re.S).group(1))
    assert (deck["w"], deck["h"]) == (1440, 1080)


def test_deck_size_values():
    bd = _load("build_deck")
    assert bd.deck_size(None) == (1920, 1080)
    assert bd.deck_size("16:9") == (1920, 1080)
    assert bd.deck_size("4:3") == (1440, 1080)
    assert bd.deck_size("16:10") == (1728, 1080)
    assert bd.deck_size("9:16") == (1080, 1920)
    assert bd.deck_size("210:297") == (1080, 1527)


def test_build_inlines_assets(tmp_path):
    d = _deck_copy(tmp_path)
    (d / "assets").mkdir()
    (d / "assets" / "abc123").write_bytes(PNG)
    _edit_slide(d, "cover", "<aside>", '<img src="/_blob/abc123" alt="a dot" style="width:10px;height:10px"><aside>')
    r, out = _build(tmp_path, d)
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    assert "data:image/png;base64," + base64.b64encode(PNG).decode() in text
    assert "_blob/" not in text


def test_missing_asset_exit_2(tmp_path):
    d = _deck_copy(tmp_path)
    _edit_slide(d, "shapes", "<aside>", '<img src="/_blob/nothere" alt="x"><aside>')
    r, out = _build(tmp_path, d)
    assert r.returncode == 2
    assert "shapes" in r.stderr and "nothere" in r.stderr
    assert not out.exists()


def test_build_rejects_unknown_question_id(tmp_path):
    out = tmp_path / "out.html"
    r = _run("build", DECK, _map(tmp_path, {"2": "no-such-question"}), "--questions", SAMPLE_Q, "-o", out)
    assert r.returncode == 2 and "no-such-question" in r.stderr
    r = _run("build", DECK, _map(tmp_path, {"9": "title"}), "--questions", SAMPLE_Q, "-o", out)
    assert r.returncode == 2 and "9" in r.stderr


def _video_deck(tmp_path):
    d = _deck_copy(tmp_path)
    (d / "assets").mkdir()
    (d / "assets" / "still1").write_bytes(PNG)
    (d / "assets" / "clip1").write_bytes(MP4)
    _edit_slide(d, "shapes", "<aside>", '<img src="/_blob/still1" data-video="/_blob/clip1" data-video-start="click" '
                'data-video-sound="on" alt="a clip" style="width:400px;height:300px"><aside>')
    return d


def test_videos_become_blocks(tmp_path):
    d = _video_deck(tmp_path)
    r, out = _build(tmp_path, d)
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    assert base64.b64encode(MP4).decode() in text
    assert '<script type="application/octet-stream" data-vid="clip1" data-mime="video/mp4">' in text
    assert '<video class="pl-video" data-vid="clip1"' in text and 'data-start="click"' in text
    assert "_blob/" not in text


def test_no_videos_flag(tmp_path):
    d = _video_deck(tmp_path)
    (d / "assets" / "clip1").unlink()  # not needed without videos
    r, out = _build(tmp_path, d, "--no-videos")
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    assert '<script type="application/octet-stream"' not in text and "<video " not in text
    assert base64.b64encode(MP4).decode() not in text
    assert "data:image/png;base64," in text and "data-video" not in text and "_blob/" not in text
    assert "4" in r.stderr and "shapes" in r.stderr  # the slides that show a still picture instead


# --- the sample deck in the skill's examples/ (spec §8b) ---

SAMPLE_HTML = SKILL / "examples" / "simple-ars-sample-deck.html"


def _make_sample():
    spec = importlib.util.spec_from_file_location("make_slides_sample", ROOT / "tools" / "make_slides_sample.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_sample_html_up_to_date(tmp_path):
    out = tmp_path / "sample.html"
    _make_sample().build(out)
    assert out.read_bytes() == SAMPLE_HTML.read_bytes(), "run: uv run python tools/make_slides_sample.py"
    text = out.read_text(encoding="utf-8")
    assert '<script type="application/json" id="ars-map">{"slides": {"2": "opening-most-complex", ' \
           '"3": "trucks-who-pays", "5": "title"}}</script>' in text
    assert 'generator" content="simple-ars /add-ars-to-slides (A1)"' in text
