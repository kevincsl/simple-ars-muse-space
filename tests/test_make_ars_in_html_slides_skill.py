"""The /make-ars-in-html-slides skill's instructions name the shipped scripts and keep the repo's rules."""

import re
from pathlib import Path

import yaml

SKILL = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "make-ars-in-html-slides"
FILES = ("SKILL.md", "reference.md")

# Characters that exist only in Simplified Chinese (their Traditional forms differ).
SIMPLIFIED_ONLY = "们这说时会对个国来过问还为关题动发现开无实选项请应让识读语简体听众"


def _read(name: str) -> str:
    return (SKILL / name).read_text(encoding="utf-8")


def _all() -> str:
    return "\n".join(_read(n) for n in FILES)


def test_front_matter():
    text = _read("SKILL.md")
    assert text.startswith("---\n")
    fields = yaml.safe_load(text.split("\n---\n", 1)[0][4:])
    assert fields["name"] == "make-ars-in-html-slides"
    desc = fields["description"]
    assert "Claude Slides" in desc and "simple-ars" in desc
    assert 0 < len(desc) < 300


def test_skill_md_is_focused():
    assert len(_read("SKILL.md").splitlines()) <= 200
    assert "reference.md" in _read("SKILL.md")


def test_mentions_every_script():
    text = _all()
    for form in (
        "python3 add_to_export.py list EXPORT",
        "python3 add_to_export.py build EXPORT MAP --questions FILE.yaml -o OUT",
        "python3 build_deck.py list DECKDIR",
        "python3 build_deck.py build DECKDIR MAP --questions FILE.yaml -o OUT",
        "--no-videos",
    ):
        assert form in text, form


def test_map_and_notes_formats():
    text = _all()
    assert '{"slides": {' in text
    assert "simple-ars: <id>" in text
    assert "simple_ars 題目 <id>" in text


def test_says_not_an_artifact():
    text = _read("SKILL.md")
    assert re.search(r"not an artifact|can't be an artifact|cannot be an artifact", text)
    assert "Chrome" in text


def test_names_powerpoint_addin_url():
    assert "https://samsonchen.github.io/simple-ars/#powerpoint" in _read("SKILL.md")


def test_names_sample_deck():
    assert "examples/simple-ars-sample-deck.html" in _read("SKILL.md")


def test_hand_over_points():
    text = _all()
    for s in ("--presenter-key", "local network", "Link…", "Redraw", "Ask me at every presentation"):
        assert s in text, s


def test_other_html_decks():
    text = _all()
    assert "not guaranteed" in text
    for s in ("window.ArsLayer.start", "getSlide()", "onSlideChange(", "stageRect()", "refocus()",
              'id="ars-map"'):
        assert s in text, s


def test_unsupported_features_listed():
    text = _read("reference.md")
    for s in ("x-shape", "x-icon", "x-connector", "data-timing", "data-artifact", "scene",
              "inline-styles", "data-build-in"):
        assert s in text, s


def test_no_banned_words():
    text = _all()
    for word in ("guest", "Guest", "student", "Student", "來賓", "學生"):
        assert word not in text, word
    assert [c for c in text if c in SIMPLIFIED_ONLY] == []


def test_never_asks_to_save_key():
    allowed = re.compile(r"never|only in this browser|localstorage|for this sitting|"
                         r"(don't|do not)\b.*\b(write|save|keep)")
    for name in FILES:
        for line in _read(name).splitlines():
            low = line.lower()
            if re.search(r"\b(write|save|store|put|keep|copy)\b.*\b(link|key)\b", low):
                assert allowed.search(low), f"{name}: {line}"


def test_no_key_in_map_or_commands():
    text = _all()
    maps = re.findall(r'\{"slides": \{.*', text)
    commands = [line for line in text.splitlines() if "python3 " in line]
    assert maps and commands
    for line in maps + commands:
        assert "key=" not in line, line
