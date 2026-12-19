import importlib.util
import zipfile
from pathlib import Path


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


def test_run_folder_glob_and_recursive_zip(tmp_path):
    runs = tmp_path / "runs"
    first = runs / "20261219-120000"
    second = runs / "20261219-120000-2"
    for run in (first, second):
        (run / "questions").mkdir(parents=True)
        (run / "questions" / "questions.yaml").write_text("title: test\n")
        (run / "run.lock").write_text("")
        (run / ".ars-reported").write_text("{}")

    assert sorted(path.name for path in runs.glob("20*")) == [
        "20261219-120000",
        "20261219-120000-2",
    ]

    # Mirror the reference packaging rule: recursive, excluding the
    # local .ars-reported marker.
    archive = tmp_path / "results.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(second.rglob("*")):
            if path.is_file() and path.name != ".ars-reported":
                z.write(path, f"{second.name}/{path.relative_to(second).as_posix()}")

    with zipfile.ZipFile(archive) as z:
        assert sorted(z.namelist()) == [
            "20261219-120000-2/questions/questions.yaml",
            "20261219-120000-2/run.lock",
        ]
