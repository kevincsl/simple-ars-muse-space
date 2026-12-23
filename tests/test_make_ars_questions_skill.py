"""The /make-ars-questions skill stays in step with the question-file loader."""

import re
from pathlib import Path

import pytest
import yaml

from simple_ars.questions import QUESTION_KEYS, TOP_KEYS, QuestionFileError, parse_questions
from simple_ars.theme import FONTS, THEME_KEYS

SKILL = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "make-ars-questions"
FILES = ("SKILL.md", "rules.md")


def _read(name: str) -> str:
    return (SKILL / name).read_text(encoding="utf-8")


def _yaml_blocks() -> list[tuple[str, int, str]]:
    blocks = []
    for name in FILES:
        for n, m in enumerate(re.finditer(r"^```yaml\n(.*?)^```", _read(name), re.M | re.S)):
            blocks.append((name, n + 1, m.group(1)))
    return blocks


def test_front_matter():
    text = _read("SKILL.md")
    assert text.startswith("---\n")
    fields = yaml.safe_load(text.split("\n---\n", 1)[0][4:])
    assert fields["name"] == "make-ars-questions"
    assert 0 < len(fields["description"]) < 200


def test_yaml_blocks_load():
    blocks = _yaml_blocks()
    assert any(b.startswith("# wrong:") for _, _, b in blocks), "need at least one # wrong: example"
    assert sum(not b.startswith("# wrong:") for _, _, b in blocks) >= 3, "need one valid example per kind"
    for name, n, block in blocks:
        if block.startswith("# wrong:"):
            # The comment lists the block's mistakes, separated by ", ": each must give exactly one error,
            # so a block that goes stale (a mistake that no longer fails) breaks this test.
            mistakes = block.splitlines()[0].removeprefix("# wrong:").split(", ")
            with pytest.raises(QuestionFileError) as e:
                parse_questions(block)
            assert len(e.value.errors) == len(mistakes), f"{name} yaml block {n}: {e.value.errors}"
        else:
            _, warnings = parse_questions(block)
            assert warnings == [], f"{name} yaml block {n}: {warnings}"


def test_rules_mention_every_key():
    rules = _read("rules.md")
    missing = [k for k in sorted(TOP_KEYS | QUESTION_KEYS | THEME_KEYS | set(FONTS)) if f"`{k}`" not in rules]
    assert missing == []


def test_rules_state_the_limits():
    rules = _read("rules.md")
    for text in ("200", "2–8", "80", "[a-z0-9-]{1,40}", "4 digits", "audience: named",
                 "4.5:1", "3:1", "1 MB", "200 KB", "#2f7d60", "#b04e2c", "30°", "0.15"):
        assert text in rules, text


def test_english_only():
    for name in FILES:
        cjk = [c for c in _read(name) if "㐀" <= c <= "鿿"]
        assert cjk == [], name


def test_skill_points_to_examples():
    text = _read("SKILL.md")
    assert "examples/" in text
    assert "questions/sample" in text


def test_wrong_examples_cover_theme_errors():
    wrong = [b for _, _, b in _yaml_blocks() if b.startswith("# wrong:") and "theme:" in b]
    assert wrong, "need a # wrong: example with a theme block"
    errors = []
    for block in wrong:
        with pytest.raises(QuestionFileError) as e:
            parse_questions(block)
        errors += e.value.errors
    assert any("quoted hex color" in m for m in errors), errors
    assert any("font must be one of" in m for m in errors), errors


def test_skill_offers_a_theme():
    text = _read("SKILL.md")
    for phrase in ("own look", "questions/logos/", "--check", "last talk"):
        assert phrase in text, phrase


def test_skill_asks_five_settings_first():
    text = _read("SKILL.md")
    assert "Five settings first" in text
    for phrase in ("named or anonymous", "bilingual", "Look:", "Timing of the questions", "Anything in particular",
                   "one per message", "(recommended)", "`time_limit`", "`hide_results`", "`sort_answers`"):
        assert phrase in text, phrase
    assert text.index("Five settings first") < text.index("## Describe-it path")


def test_skill_asks_timing_and_ai_check():
    text = _read("SKILL.md")
    # every timing choice is offered, and the summary asks which questions differ
    for phrase in ("No time limit", "`time_limit: 20`", "`[5, 20]`", "`[0, 20]`", "`[0, 0]`",
                   "Should any question be different?"):
        assert phrase in text, phrase
    # the AI check is asked for named files and for anonymous files with a text question
    assert "If named: AI check" in text
    assert "If anonymous: the same AI check" in text
    assert "anonymous file with a text question" in _read("rules.md")


def test_picture_examples_present():
    blocks = [b for _, _, b in _yaml_blocks() if not b.startswith("# wrong:")]
    assert any("\n    image: " in b for b in blocks), "need a question with image:"
    assert any("- image: " in b for b in blocks), "need a picture-only option"
    assert any('- text: "' in b and "image: " in b for b in blocks), "need a text-and-picture option"
    text = _read("rules.md") + _read("SKILL.md")
    assert "zip" in text and "figures/" in text
    assert "shrinks" in text


def test_skill_covers_info_pages():
    rules, skill = _read("rules.md"), _read("SKILL.md")
    assert "`page`" in rules and "## Info pages" in rules
    assert "never shrunk" in rules and "1920×1080" in rules
    assert "an info page (text or a picture, projector only)" in skill
    assert "1920×1080" in skill and "slides" in skill
    blocks = [b for _, _, b in _yaml_blocks()]
    assert any("type: page" in b and "text: |" in b for b in blocks if not b.startswith("# wrong:"))
    assert any("type: page" in b for b in blocks if b.startswith("# wrong:"))


def test_gives_notes_id_lines():
    skill = _read("SKILL.md")
    assert "`simple-ars: <id>`" in skill
    assert "speaker notes" in skill


def test_points_to_make_ars_in_html_slides():
    assert "/make-ars-in-html-slides" in _read("SKILL.md")
