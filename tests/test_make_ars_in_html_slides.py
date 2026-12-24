import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "make-ars-in-html-slides"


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


def test_load_map_nav_off(tmp_path):
    """`nav: off` hides Previous and Next on one slide; `on` and a plain id are the same, as before."""
    p = _write(tmp_path, {"slides": {"1": {"id": "title", "nav": "off"}, "2": {"id": "a", "nav": "on"}, "3": {"id": "a"},
                                     "4": "a", "5": {"id": "", "nav": "off"}}})
    m = deckmap.load_map(p, ["a"])
    assert m == {1: {"id": "title", "nav": "off"}, 2: "a", 3: "a", 4: "a", 5: {"id": "", "nav": "off"}}
    assert json.loads(deckmap.map_json(m)) == {"slides": {"1": {"id": "title", "nav": "off"}, "2": "a", "3": "a", "4": "a",
                                                         "5": {"id": "", "nav": "off"}}}


def test_load_map_rejects_bad_nav(tmp_path):
    for value in ({"nav": "off"}, {"id": "a", "nav": False}, {"id": "a", "nav": "of"}, {"id": "a", "key": "x"},
                  {"id": 5, "nav": "off"}, {"id": "nope", "nav": "off"}, {"id": "a", "nav": ["off"]}):
        with pytest.raises(deckmap.MapError):
            deckmap.load_map(_write(tmp_path, {"slides": {"1": value}}), ["a"])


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
import os
import subprocess
import sys

BUILD = SKILL / "build_deck.py"
DECK = ROOT / "tests" / "fixtures" / "make-ars-in-html-slides" / "deck"
SAMPLE_Q = ROOT / "questions" / "sample.yaml"
# A 1x1 PNG
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64


def _run(*args):
    return subprocess.run([sys.executable, str(BUILD), *map(str, args)], capture_output=True, text=True, encoding="utf-8")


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
    assert '<script type="application/json" id="ars-map">{"slides": {"2": {"id": "opening-most-complex", "nav": "off"}, ' \
           '"3": "trucks-who-pays", "5": {"id": "title", "nav": "off"}}}</script>' in text
    assert 'generator" content="simple-ars /make-ars-in-html-slides (A1)"' in text


# --- A2: add_to_export.py on Slides' web-page export (spec §4.2) ---
# A small stand-in for the export with just the markers the script reads; the real export is checked by
# tools/slides_skill_check.py --a2 (HTML_SLIDES_EXPORT).

EXPORT = ROOT / "tests" / "fixtures" / "make-ars-in-html-slides" / "export.html"
ADD = SKILL / "add_to_export.py"
EXPORT_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; "
              "frame-src about:; child-src about:; worker-src 'none'; connect-src 'none'; object-src 'none'")


def _add(*args):
    return subprocess.run([sys.executable, str(ADD), *map(str, args)], capture_output=True, text=True, encoding="utf-8")


def _export_build(tmp_path, src=EXPORT, slides=None):
    out = tmp_path / "out.html"
    m = tmp_path / "map.json"
    m.write_text(json.dumps({"slides": slides or {"2": "opening-most-complex", "3": "trucks-who-pays", "4": "title"}}),
                 encoding="utf-8")
    return _add("build", src, m, "--questions", SAMPLE_Q, "-o", out), out


def _csp_of(text):
    import re

    return re.findall(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', text)


def _added_block(text):
    start = text.index('<style id="ars-layer-css">')
    end = text.rindex("</body>")
    return start, end


def test_list_reads_labels_and_note_ids():
    r = _add("list", EXPORT)
    assert r.returncode == 0, r.stderr
    rows = json.loads(r.stdout)
    assert [s["n"] for s in rows] == [1, 2, 3, 4]
    assert rows[0]["label"] == "Cover & welcome"
    assert rows[0]["notes"] == "The cover.\nNo question here."
    assert [s["note_ids"] for s in rows] == [[], ["opening-most-complex"], ["trucks-who-pays", "ai-dividend"], ["title"]]
    assert set(rows[0]) == {"n", "label", "notes", "note_ids"}


def test_build_changes_only_csp_and_end(tmp_path):
    before = EXPORT.read_bytes()
    r, out = _export_build(tmp_path)
    assert r.returncode == 0, r.stderr
    assert EXPORT.read_bytes() == before, "the export itself is never changed"
    text = out.read_bytes().decode("utf-8")
    start, end = _added_block(text)
    added = text[start:end]
    assert added.index('<style id="ars-layer-css">') < added.index('<script type="application/json" id="ars-map">') \
        < added.index("window.ArsLayer = { start: start };") < added.rindex("window.ArsLayer.start({")
    assert '<script type="application/json" id="ars-map">{"slides": {"2": "opening-most-complex", ' \
           '"3": "trucks-who-pays", "4": "title"}}</script>' in added
    adapter = (SKILL / "export-adapter.js").read_text(encoding="utf-8")
    assert adapter.strip() in added
    rest = text[:start] + text[end:]
    [csp] = _csp_of(rest)
    assert rest.replace(csp, EXPORT_CSP) == before.decode("utf-8")


def test_build_keeps_crlf_bytes(tmp_path):
    src = tmp_path / "crlf.html"
    src.write_bytes(EXPORT.read_bytes().replace(b"\n", b"\r\n"))
    r, out = _export_build(tmp_path, src)
    assert r.returncode == 0, r.stderr
    text = out.read_bytes().decode("utf-8")
    start, end = _added_block(text)
    rest = text[:start] + text[end:]
    [csp] = _csp_of(rest)
    assert rest.replace(csp, EXPORT_CSP).encode("utf-8") == src.read_bytes()


def test_csp_frame_and_connect_allow_http_https(tmp_path):
    r, out = _export_build(tmp_path)
    assert r.returncode == 0, r.stderr
    [csp] = _csp_of(out.read_text(encoding="utf-8"))
    d = {p.split()[0]: p.split()[1:] for p in (x.strip() for x in csp.split(";")) if p}
    assert d["frame-src"] == ["about:", "http:", "https:"]
    assert d["connect-src"] == ["http:", "https:"]
    assert d["child-src"] == ["about:"]
    assert d["default-src"] == ["'none'"] and d["worker-src"] == ["'none'"] and d["object-src"] == ["'none'"]


def test_csp_variants(tmp_path):
    add = _load("add_to_export")
    # no frame-src: from child-src (its fallback); no connect-src: from default-src
    assert add.relax_csp("default-src 'none'; child-src about:") == \
        "default-src 'none'; child-src about:; frame-src about: http: https:; connect-src http: https:"
    assert add.relax_csp("default-src 'self' data:") == \
        "default-src 'self' data:; frame-src 'self' data: http: https:; connect-src 'self' data: http: https:"
    assert add.relax_csp("frame-src https:; connect-src 'none';") == "frame-src https: http:; connect-src http: https:;"
    page = ('<!doctype html><html><head><meta charset="utf-8"><title>x</title><script>history.replaceState(null,"",'
            '"#"+String(1))</script></head><body><section class="deck-slide" id="1" data-label="A" '
            'data-speaker-notes=""><div class="slide"></div></section></body></html>')
    src = tmp_path / "nocsp.html"
    src.write_text(page, encoding="utf-8")
    r, out = _export_build(tmp_path, src, {"1": "title"})
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    assert "Content-Security-Policy" not in text
    start, end = _added_block(text)
    assert text[:start] + text[end:] == page


def test_refuses_non_export(tmp_path):
    for page in ("<!doctype html><html><body><p>Hello</p></body></html>",
                 '<html><body><section class="deck-slide" id="1"></section></body></html>',  # no player
                 '<html><head><script>history.replaceState(null,"","#"+1)</script></head><body></body></html>'):
        src = tmp_path / "plain.html"
        src.write_text(page, encoding="utf-8")
        for cmd in (["list", src], None):
            r = _add(*cmd) if cmd else _export_build(tmp_path, src)[0]
            assert r.returncode == 2
            assert "Slides web-page export" in r.stderr and len(r.stderr.strip().splitlines()) == 1, r.stderr
    assert not (tmp_path / "out.html").exists()


def test_refuses_same_output(tmp_path):
    src = tmp_path / "export.html"
    src.write_bytes(EXPORT.read_bytes())
    m = tmp_path / "map.json"
    m.write_text('{"slides": {"2": "title"}}', encoding="utf-8")
    for out in (src, tmp_path / "." / "export.html"):
        r = _add("build", src, m, "--questions", SAMPLE_Q, "-o", out)
        assert r.returncode == 2 and "new name" in r.stderr, r.stderr
    assert src.read_bytes() == EXPORT.read_bytes()


def test_output_never_contains_key_word_values(tmp_path):
    r, out = _export_build(tmp_path)
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    code = (SKILL / "ars-layer.js").read_text(encoding="utf-8") + (SKILL / "export-adapter.js").read_text(encoding="utf-8")
    for word in ("key=", "localhost", "trycloudflare"):
        assert text.count(word) == EXPORT.read_text(encoding="utf-8").count(word) + code.count(word), word


def test_unknown_id_refused(tmp_path):
    r, out = _export_build(tmp_path, slides={"2": "no-such-question"})
    assert r.returncode == 2 and "no-such-question" in r.stderr and len(r.stderr.strip().splitlines()) == 1
    r, out = _export_build(tmp_path, slides={"9": "title"})
    assert r.returncode == 2 and "9" in r.stderr and len(r.stderr.strip().splitlines()) == 1, r.stderr
    assert not out.exists()


def test_note_ids_text_after_the_id():
    assert deckmap.note_ids("simple_ars 題目 weaver-1820，選擇題，開票前隱藏。") == ["weaver-1820"]
    assert deckmap.note_ids("simple-ars: q1 (two options)") == ["q1"]
    assert deckmap.note_ids("simple-ars: q1x") == ["q1x"]


def test_deckmap_has_future_import():
    assert "from __future__ import annotations" in (SKILL / "deckmap.py").read_text(encoding="utf-8")


def test_lists_run_with_python39():
    import shutil as sh

    py = sh.which("python3.9") or ("/usr/bin/python3" if Path("/usr/bin/python3").exists() else None)
    if not py:
        pytest.skip("no python3.9 or /usr/bin/python3")
    for script, target in ((ADD, EXPORT), (BUILD, DECK)):
        r = subprocess.run([py, "-I", str(script), "list", str(target)], capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr


def test_list_prints_any_text_whatever_the_system_code_page(tmp_path):
    """Windows' cp1252 has no Chinese: the list is UTF-8 there too."""
    export = tmp_path / "export.html"
    export.write_text(EXPORT.read_text(encoding="utf-8").replace("Cover &amp; welcome", "封面 ✓"), encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    r = subprocess.run([sys.executable, str(ADD), "list", str(export)], capture_output=True, env=env)
    assert r.returncode == 0, r.stderr
    assert "封面 ✓" in r.stdout.decode("utf-8")
    r = subprocess.run([sys.executable, str(BUILD), "list", str(DECK)], capture_output=True, env=env)
    assert r.returncode == 0, r.stderr
    json.loads(r.stdout.decode("utf-8"))


def test_question_file_not_utf8_exit_2(tmp_path):
    bad = tmp_path / "q.yaml"
    bad.write_bytes(b"- id: \xff\xfe\n")
    m = tmp_path / "map.json"
    m.write_text('{"slides": {}}', encoding="utf-8")
    for script, target in ((ADD, EXPORT), (BUILD, DECK)):
        r = subprocess.run([sys.executable, str(script), "build", str(target), str(m), "--questions", str(bad),
                            "-o", str(tmp_path / "o.html")], capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 2 and "question file" in r.stderr and "UTF-8" in r.stderr, r.stderr


def test_deck_css_and_slide_not_utf8_exit_2(tmp_path):
    d = _deck_copy(tmp_path)
    (d / "project" / "deck.css").write_bytes(b"/* \xff */")
    r = _run("list", d)
    assert r.returncode == 2 and "deck.css" in r.stderr and "UTF-8" in r.stderr, r.stderr
    (tmp_path / "x").mkdir()
    d2 = _deck_copy(tmp_path / "x")
    next((d2 / "project" / "slides").glob("*.html")).write_bytes(b"<section>\xff</section>")
    r = _run("list", d2)
    assert r.returncode == 2 and "UTF-8" in r.stderr, r.stderr
