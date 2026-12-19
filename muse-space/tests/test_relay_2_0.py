import importlib.util
from pathlib import Path


RELAY = Path(__file__).parents[1] / "backend" / "relay.py"
spec = importlib.util.spec_from_file_location("ars_relay", RELAY)
relay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)


def test_new_fields_round_trip():
    source = """
title: "2.0.0 欄位測試"
language: zh-TW
audience: named
ai_moderation: false
questions:
  - id: pick
    type: choice
    title: "選出所有正確答案"
    options: ["甲", "乙", "丙"]
    multiple: true
    answer: [1, 3]
  - id: audience-questions
    type: text
    title: "大家的問題"
    time_limit: [0, 0]
    word_cloud: false
    multiple: true
  - id: read-then-answer
    type: text
    title: "閱讀後回答"
    time_limit: [10, 0]
"""
    parsed, warnings = relay.parse_yaml_set(source)
    assert warnings == []
    assert parsed["aiModeration"] is False
    assert parsed["questions"][0]["multiple"] is True
    assert parsed["questions"][1]["wordCloud"] is False
    assert parsed["questions"][1]["readTimeSec"] == 0
    assert parsed["questions"][1]["timeLimitSec"] == 0
    assert parsed["questions"][2]["readTimeSec"] == 10
    assert parsed["questions"][2]["timeLimitSec"] == 0

    exported = relay.build_yaml(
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
    assert "ai_moderation: false" in exported
    assert exported.count("multiple: true") == 2
    assert "word_cloud: false" in exported
    assert "time_limit: [0, 0]" in exported
    assert "time_limit: [10, 0]" in exported
    assert "name_check" not in exported
    assert "select: many" not in exported


def test_legacy_fields_migrate_with_warnings():
    source = """
title: "舊格式"
language: zh-TW
audience: named
name_check: false
questions:
  - id: pick
    type: choice
    title: "選出所有正確答案"
    options: ["甲", "乙"]
    select: many
"""
    parsed, warnings = relay.parse_yaml_set(source)
    assert parsed["aiModeration"] is False
    assert parsed["questions"][0]["multiple"] is True
    assert len(warnings) == 2
