"""The /make-ars-in-powerpoint skill's instructions name the shipped script and keep the repo's rules."""

import json
import re
from pathlib import Path

import yaml

SKILL = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "make-ars-in-powerpoint"
FILES = ("SKILL.md", "reference.md")

# Characters that exist only in Simplified Chinese (their Traditional forms differ).
SIMPLIFIED_ONLY = "们这说时会对个国来过问还为关题动发现开无实选项请应让识读语简体听众"


def _read(name: str) -> str:
    return (SKILL / name).read_text(encoding="utf-8")


def _all() -> str:
    return "\n".join(_read(n) for n in FILES)


def test_front_matter():
    text = _read("SKILL.md")
    fields = yaml.safe_load(text.split("\n---\n", 1)[0][4:])
    assert fields["name"] == "make-ars-in-powerpoint"
    for word in ("PowerPoint", ".pptx", "new copy", "simple-ars"):
        assert word in fields["description"]
    assert len(fields["description"]) < 300
    assert len(text.splitlines()) <= 200


def test_names_the_script_and_the_other_skills():
    text = _all()
    for s in ("python3 add_boxes.py list DECK", "python3 add_boxes.py build DECK MAP --questions FILE.yaml -o OUT",
              "simple-ars: <id>", "/make-ars-questions", "/make-ars-in-html-slides", "--presenter-key",
              "https://samsonchen.github.io/simple-ars/#powerpoint"):
        assert s in text, s


def test_map_example_is_a_valid_map():
    data = json.loads(re.search(r"```json\n(.*?)\n```", _read("reference.md"), re.S)[1])
    assert set(data) == {"slides", "new"} and all(set(r) == {"after", "id", "nav"} for r in data["new"])
    assert all(r["nav"] == "off" for r in [*data["slides"].values(), *data["new"]])


def test_every_section_it_points_to_exists():
    headings = set(re.findall(r"^## (.+)$", _read("reference.md"), re.M))
    named = set(re.findall(r'reference\.md, "([^"]+)"', _read("SKILL.md")))
    assert named and named <= headings


def test_no_banned_words():
    text = _all()
    for word in ("guest", "Guest", "student", "Student", "來賓", "學生"):
        assert word not in text, word
    assert [c for c in text if c in SIMPLIFIED_ONLY] == []


def test_no_key_in_map_or_commands():
    assert "key=" not in _all()
