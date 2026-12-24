"""add_boxes.py of the /make-ars-in-powerpoint skill: read a .pptx, and write a copy with simple-ars boxes."""

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".claude" / "skills" / "make-ars-in-powerpoint" / "add_boxes.py"
DECK = ROOT / "tests" / "fixtures" / "make-ars-in-powerpoint" / "deck.pptx"
QUESTIONS = ROOT / "questions" / "sample.yaml"
FULL = {"slides": {"2": "ai-dividend", "4": "compas-95"},
        "new": [{"after": 4, "id": "trucks-who-pays"}, {"after": 0, "id": "title"}, {"after": 5, "id": "your-questions"}]}


def run(*args, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", cwd=cwd)


def rows(deck):
    r = run("list", deck)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def build(tmp_path, deck, data, out="out.pptx", questions=QUESTIONS):
    (tmp_path / "map.json").write_text(json.dumps(data), encoding="utf-8")
    return run("build", deck, tmp_path / "map.json", "--questions", questions, "-o", tmp_path / out), tmp_path / out


def parts(deck):
    with zipfile.ZipFile(deck) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(set(z.namelist()))
        return {n: z.read(n) for n in z.namelist()}


def rewrite(tmp_path, change, name="in.pptx", source=DECK):
    """A copy of the deck with its parts changed by change(parts)."""
    data = parts(source)
    change(data)
    with zipfile.ZipFile(tmp_path / name, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in data.items():
            z.writestr(n, b)
    return tmp_path / name


def swap(part, old, new):
    def change(data):
        assert old.encode() in data[part]
        data[part] = data[part].replace(old.encode(), new.encode(), 1)
    return change


def refuses(r, out, text):
    assert r.returncode == 2 and text in r.stderr, r.stderr
    assert "Traceback" not in r.stderr and len(r.stderr.strip().splitlines()) == 1
    assert not out.exists() and not out.with_name(out.name + ".part").exists()


def test_list():
    got = rows(DECK)
    assert [r["n"] for r in got] == [1, 2, 3, 4, 5]
    assert got[0]["title"] == "A talk about AI 人工智慧"
    assert got[1]["text"] == ["Who gets the AI dividend?", "Everyone", "A few companies"]
    assert got[1]["note_ids"] == ["ai-dividend"] and "Ask this slowly." in got[1]["notes"]
    assert got[3]["note_ids"] == ["compas-95", "trucks-who-pays"]
    assert [r["hidden"] for r in got] == [False, False, True, False, False]
    assert all(r["box"] is None for r in got)


def test_list_to_a_file(tmp_path):
    out = tmp_path / "清單.json"
    r = run("list", DECK, "-o", out)
    assert r.returncode == 0 and r.stdout == "", r.stderr
    assert json.loads(out.read_text(encoding="utf-8")) == rows(DECK)
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(DECK.read_bytes())
    r = run("list", deck, "-o", deck)
    assert r.returncode == 2 and "must end in .json" in r.stderr
    assert deck.read_bytes() == DECK.read_bytes()


def test_build(tmp_path):
    before = DECK.read_bytes()
    r, out = build(tmp_path, DECK, FULL)
    assert r.returncode == 0, r.stderr
    assert DECK.read_bytes() == before
    got = rows(out)
    assert [x["box"] for x in got] == ["title", None, "ai-dividend", None, "compas-95", "trucks-who-pays", None,
                                       "your-questions"]
    assert json.loads(r.stdout) == [{"n": x["n"], "box": x["box"], "nav": "on"} for x in got if x["box"]]
    assert got[4]["note_ids"] == ["compas-95", "trucks-who-pays"] and got[3]["hidden"]


def test_box_is_what_powerpoint_wants(tmp_path):
    """Version, slide id and question id of each box; it fills the slide."""
    r, out = build(tmp_path, DECK, FULL)
    assert r.returncode == 0, r.stderr
    data = parts(out)
    ids = {i for i in re.findall(rb'<p:sldId [^>]*?\bid="(\d+)"', data["ppt/presentation.xml"])}
    boxes = [v.decode() for n, v in data.items() if re.fullmatch(r"ppt/webextensions/webextension\d+\.xml", n)]
    assert len(boxes) == 5
    assert len({re.search(r' id="(\{[^"]+\})"', b)[1] for b in boxes}) == 5
    slides = set()
    for b in boxes:
        assert ('<we:reference id="120d805b-fbc6-47ad-a2c9-394b2a3f5971" version="1.0.0.0" store="developer" '
                'storeType="Registry"/>') in b
        slides.add(re.search(r'name="slide" value="(\d+)"', b)[1].encode())
        assert re.search(r'name="qid" value="&quot;[\w-]+&quot;"', b)
    assert len(slides) == 5 and slides <= ids
    size = re.search(rb'<p:sldSz cx="(\d+)" cy="(\d+)"', data["ppt/presentation.xml"])
    slide = data["ppt/slides/slide2.xml"].decode()
    assert f'<a:off x="0" y="0"/><a:ext cx="{size[1].decode()}" cy="{size[2].decode()}"/>' in slide
    assert slide.count("<mc:AlternateContent") == 1 and 'name="simple-ars: ai-dividend"' in slide
    shape_ids = re.findall(r'cNvPr id="(\d+)"', re.sub(r"<mc:Fallback>.*?</mc:Fallback>", "", slide))
    assert len(shape_ids) == len(set(shape_ids))
    assert sum(n.startswith("ppt/media/") for n in data) == sum(n.startswith("ppt/media/") for n in parts(DECK)) + 1


def test_other_parts_are_untouched(tmp_path):
    r, out = build(tmp_path, DECK, FULL)
    assert r.returncode == 0, r.stderr
    old, new = parts(DECK), parts(out)
    assert not set(old) - set(new)
    assert {n for n in old if old[n] != new[n]} == {
        "[Content_Types].xml", "ppt/presentation.xml", "ppt/_rels/presentation.xml.rels",
        "ppt/slides/slide2.xml", "ppt/slides/_rels/slide2.xml.rels",
        "ppt/slides/slide4.xml", "ppt/slides/_rels/slide4.xml.rels"}


def test_new_slide_uses_the_blank_layout(tmp_path):
    r, out = build(tmp_path, DECK, {"new": [{"after": 1, "id": "title"}]})
    assert r.returncode == 0, r.stderr
    data = parts(out)
    layout = re.search(r'Target="\.\./(slideLayouts/[^"]+)"', data["ppt/slides/_rels/slide6.xml.rels"].decode())[1]
    assert b'type="blank"' in data["ppt/" + layout]


def test_deck_that_has_boxes_is_corrected_not_doubled(tmp_path):
    r, first = build(tmp_path, DECK, FULL, "first.pptx")
    assert r.returncode == 0, r.stderr
    old = "ppt/webextensions/webextension1.xml"
    stale = rewrite(tmp_path, lambda d: d.update({
        n: b.replace(b'version="1.0.0.0"', b'version="1.0.1.0"') for n, b in d.items() if "webextensions/webext" in n}),
        "stale.pptx", first)
    r, out = build(tmp_path, stale, {"slides": {"3": "your-questions", "5": "compas-95"}}, "second.pptx")
    assert r.returncode == 0, r.stderr
    assert [x["box"] for x in rows(out)] == ["title", None, "your-questions", None, "compas-95", "trucks-who-pays",
                                             None, "your-questions"]
    data = parts(out)
    assert set(data) == set(parts(first))
    assert data[old].count(b"<we:property ") == 2 and b'version="1.0.0.0"' in data[old]


def test_nav_off_is_kept_until_the_map_says_otherwise(tmp_path):
    """`nav: off` hides Previous and Next in one box, as the add-in keeps it; a box that is there keeps its setting."""
    r, first = build(tmp_path, DECK, {"slides": {"2": {"id": "ai-dividend", "nav": "off"}, "4": "compas-95"},
                                      "new": [{"after": 0, "id": "title", "nav": "off"}]}, "first.pptx")
    assert r.returncode == 0, r.stderr
    nav = lambda deck: [(x["box"], x["nav"]) for x in rows(deck)]  # noqa: E731
    assert nav(first) == [("title", "off"), (None, None), ("ai-dividend", "off"), (None, None), ("compas-95", "on"),
                          (None, None)]
    assert json.loads(r.stdout)[1] == {"n": 3, "box": "ai-dividend", "nav": "off"}
    boxes = [b.decode() for n, b in parts(first).items() if re.fullmatch(r"ppt/webextensions/webextension\d+\.xml", n)]
    assert sum('<we:property name="nav" value="&quot;off&quot;"/>' in b for b in boxes) == 2
    # a plain id keeps the setting, "on" takes it out, "off" adds it to a box without it
    r, second = build(tmp_path, first, {"slides": {"1": {"id": "title", "nav": "on"}, "3": "your-questions",
                                                   "5": {"id": "compas-95", "nav": "off"}}}, "second.pptx")
    assert r.returncode == 0, r.stderr
    assert [x for x in nav(second) if x[0]] == [("title", "on"), ("your-questions", "off"), ("compas-95", "off")]
    boxes = [b.decode() for n, b in parts(second).items() if re.fullmatch(r"ppt/webextensions/webextension\d+\.xml", n)]
    assert sorted(b.count('name="nav"') for b in boxes) == [0, 1, 1]


def test_other_addins_are_left_alone(tmp_path):
    r, first = build(tmp_path, DECK, {"slides": {"2": "ai-dividend"}}, "first.pptx")
    name = "ppt/webextensions/webextension1.xml"
    other = rewrite(tmp_path, swap(name, "120d805b", "999d805b"), "other.pptx", first)
    assert rows(other)[1]["box"] is None
    r, out = build(tmp_path, other, {"slides": {"2": "compas-95"}})
    assert r.returncode == 0, r.stderr
    assert parts(out)[name] == parts(other)[name] and rows(out)[1]["box"] == "compas-95"


SECTIONS = ('<p:extLst><p:ext uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"><p14:sectionLst '
            'xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main"><p14:section name="One" '
            'id="{11111111-1111-1111-1111-111111111111}"><p14:sldIdLst><p14:sldId id="256"/><p14:sldId id="257"/>'
            '</p14:sldIdLst></p14:section><p14:section name="Two" id="{22222222-2222-2222-2222-222222222222}">'
            '<p14:sldIdLst><p14:sldId id="258"/><p14:sldId id="259"/><p14:sldId id="260"/></p14:sldIdLst></p14:section>'
            '</p14:sectionLst></p:ext></p:extLst></p:presentation>')


def test_sections_keep_every_slide(tmp_path):
    def change(d):
        text = re.sub(r"<p:extLst>.*</p:extLst>", "", d["ppt/presentation.xml"].decode(), flags=re.S)
        d["ppt/presentation.xml"] = text.replace("</p:presentation>", SECTIONS).encode()
    deck = rewrite(tmp_path, change)
    r, out = build(tmp_path, deck, {"new": [{"after": 0, "id": "title"}, {"after": 2, "id": "compas-95"},
                                            {"after": 2, "id": "ai-dividend"}]})
    assert r.returncode == 0, r.stderr
    text = parts(out)["ppt/presentation.xml"].decode()
    assert re.findall(r'<p:sldId [^>]*?\bid="(\d+)"', text) == re.findall(r'<p14:sldId id="(\d+)"', text)
    one = text[text.index('name="One"'):text.index('name="Two"')]
    assert len(re.findall("<p14:sldId ", one)) == 5
    assert [x["box"] for x in rows(out)][:5] == ["title", None, None, "compas-95", "ai-dividend"]


def test_slide_with_extension_list_and_single_quotes(tmp_path):
    def change(d):
        s = d["ppt/slides/slide2.xml"].decode()
        s = s.replace("</p:spTree>", "<p:extLst><p:ext uri='{x}'/></p:extLst></p:spTree>")
        d["ppt/slides/slide2.xml"] = s.encode()
    r, out = build(tmp_path, rewrite(tmp_path, change), {"slides": {"2": "ai-dividend"}})
    assert r.returncode == 0, r.stderr
    s = parts(out)["ppt/slides/slide2.xml"].decode()
    assert "</mc:AlternateContent><p:extLst>" in s


@pytest.mark.parametrize("data, text", [
    ({"slides": {"9": "ai-dividend"}}, "no slide 9"),
    ({"slides": {"2": "nope"}}, "Slide 2: 'nope' is not an id"),
    ({"slides": {"2": "title2"}}, "is not an id"),
    ({"slides": {"2": "ai-dividend", "02": "compas-95"}}, "in the map twice"),
    ({"new": [{"after": 6, "id": "title"}]}, "no slide 6"),
    ({"new": [{"after": "1", "id": "title"}]}, 'Each row of "new"'),
    ({"new": [{"after": True, "id": "title"}]}, 'Each row of "new"'),
    ({"new": [{"after": 1, "id": "title", "nav": False}]}, '"nav" must be'),
    ({"new": [{"after": 1, "id": "title", "navi": "off"}]}, 'Each row of "new"'),
    ({"slides": {"2": {"id": "ai-dividend", "nav": "no"}}}, '"nav" must be'),
    ({"slides": {"2": {"id": "ai-dividend", "nav": ["off"]}}}, '"nav" must be'),
    ({"slides": {"2": {"nav": "off"}}}, "Slide 2: use"),
    ({"slides": {"2": {"id": "ai-dividend", "key": "x"}}}, "Slide 2: use"),
    ({"slides": {"2": {"id": "nope", "nav": "off"}}}, "is not an id"),
    ({"slides": {}}, "nothing to add"),
    ({"slide": {"2": "title"}}, "The map must be"),
    ([], "The map must be"),
])
def test_map_errors(tmp_path, data, text):
    r, out = build(tmp_path, DECK, data)
    refuses(r, out, text)


def test_refused_decks(tmp_path):
    main = "[Content_Types].xml"
    macro = rewrite(tmp_path, swap(main, "openxmlformats-officedocument.presentationml.presentation.main",
                                   "ms-powerpoint.presentation.macroEnabled.main"), "macro.pptx")
    strict = rewrite(tmp_path, swap("ppt/presentation.xml", "http://schemas.openxmlformats.org/presentationml/2006/main",
                                    "http://purl.oclc.org/ooxml/presentationml/main"), "strict.pptx")
    locked = tmp_path / "locked.pptx"
    locked.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600)
    text = tmp_path / "text.pptx"
    text.write_text("hello")
    plain = tmp_path / "plain.pptx"
    with zipfile.ZipFile(plain, "w") as z:
        z.writestr("a.txt", "a")
    for deck, words in ((macro, "with macros"), (strict, "Strict Open XML"), (locked, "password"),
                        (text, "not a PowerPoint deck"), (plain, "not a PowerPoint deck"),
                        (tmp_path / "none.pptx", "Cannot read the deck")):
        r, out = build(tmp_path, deck, {"slides": {"2": "ai-dividend"}})
        refuses(r, out, words)


def test_never_writes_over_a_file(tmp_path):
    copy = tmp_path / "deck.pptx"
    copy.write_bytes(DECK.read_bytes())
    r, out = build(tmp_path, copy, {"slides": {"2": "ai-dividend"}}, "deck.pptx")
    assert r.returncode == 2 and "already exists" in r.stderr
    assert copy.read_bytes() == DECK.read_bytes()
    r, out = build(tmp_path, copy, {"slides": {"2": "ai-dividend"}}, "deck.zip")
    refuses(r, out, "must end in .pptx")


def test_question_file_problems(tmp_path):
    empty = tmp_path / "empty.yaml"
    empty.write_text("title: x\n")
    r, out = build(tmp_path, DECK, {"slides": {"2": "ai-dividend"}}, questions=empty)
    refuses(r, out, "no question ids")
    r, out = build(tmp_path, DECK, {"slides": {"2": "ai-dividend"}}, questions=tmp_path / "none.yaml")
    refuses(r, out, "Cannot read the question file")


def test_script_needs_only_the_standard_library(tmp_path):
    r = subprocess.run([sys.executable, "-I", "-S", str(SCRIPT), "list", str(DECK)], capture_output=True, text=True,
                       encoding="utf-8", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
