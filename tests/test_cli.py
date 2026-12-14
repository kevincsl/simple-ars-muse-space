"""Command-line details: version label."""


def test_version_label_reads_release_date_from_changelog(tmp_path):
    from importlib.metadata import version

    from simple_ars.__main__ import version_label
    v = version("simple-ars")
    log = tmp_path / "CHANGELOG.md"
    log.write_text(f"# Changelog\n\n## Unreleased\n\n## {v} — 2026-12-03\n\n- x\n", encoding="utf-8")
    assert version_label(log) == f"{v} (2026-12-03)"
    log.write_text("# Changelog\n\n## 9.9.9 — 2030-01-01\n", encoding="utf-8")
    assert version_label(log) == v  # no section for this version: version only
    assert version_label(tmp_path / "missing.md") == v


def test_tunnel_options_are_exclusive(capsys):
    import pytest
    from simple_ars.__main__ import parse_args
    a = parse_args(["q.yaml", "--cloudflare-tunnel-config", "x.yml"])
    assert a.cloudflare_tunnel_config == "x.yml"
    with pytest.raises(SystemExit):
        parse_args(["q.yaml", "--cloudflare-tunnel-config", "x.yml", "--public-url", "https://a.b"])


def _run_check(argv):
    from simple_ars.__main__ import main
    try:
        main(argv)
    except SystemExit as e:
        return e.code
    return 0


def test_check_ok_talk(capsys):
    assert _run_check(["--check", "questions/sample.yaml"]) == 0
    assert capsys.readouterr().out.startswith("OK: questions/sample.yaml: 7 questions (talk), language en")


def test_check_ok_party_quiz(capsys):
    assert _run_check(["--check", "questions/sample-party.yaml"]) == 0
    assert "(party, quiz)" in capsys.readouterr().out
    assert _run_check(["--check", "questions/sample-quiz.zh-TW.yaml"]) == 0
    assert "5 questions (quiz), language zh-TW" in capsys.readouterr().out


def test_check_warning_still_ok(tmp_path, capsys):
    f = tmp_path / "q.yaml"
    f.write_text('title: T\nquestions:\n  - id: a\n    type: choice\n    title: Q\n    code: "1234"\n'
                 '    options: [x, y]\n', encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("OK: ")
    assert "\n  warning: " in out


def test_check_errors_exit_2(tmp_path, capsys):
    f = tmp_path / "q.yaml"
    f.write_text("title: T\nquestions:\n  - id: s\n    type: scoreboard\n    title: S\n", encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 2
    assert "scoreboard items need `audience: named`" in capsys.readouterr().err


def test_check_missing_file_exit_2(tmp_path, capsys):
    assert _run_check(["--check", str(tmp_path / "nope.yaml")]) == 2
    err = capsys.readouterr().err
    assert "cannot read" in err and "Traceback" not in err


def test_check_starts_nothing(monkeypatch, capsys):
    import uvicorn
    import simple_ars.__main__ as m

    def boom(*a, **k):
        raise AssertionError("--check must not start anything")
    monkeypatch.setattr(uvicorn, "run", boom)
    monkeypatch.setattr(m, "RunStorage", boom)
    monkeypatch.setattr(m, "choose_resume_dir", boom)
    monkeypatch.setattr(m, "QuickTunnel", boom)
    monkeypatch.setattr(m, "check_available", boom)
    assert _run_check(["--check", "questions/sample.yaml"]) == 0


def test_check_prints_theme_warnings(tmp_path, capsys):
    f = tmp_path / "q.yaml"
    f.write_text('title: T\nquestions:\n  - {id: a, type: choice, title: Q, options: [x, y]}\n'
                 'theme:\n  background: "#ffffff"\n  text: "#bbbbbb"\n', encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 0
    assert "\n  warning: theme: text on background" in capsys.readouterr().out


def test_ai_api_options(monkeypatch, capsys):
    import pytest
    from simple_ars.__main__ import parse_args
    monkeypatch.delenv("SIMPLE_ARS_AI_MODEL", raising=False)
    with pytest.raises(SystemExit):
        parse_args(["q.yaml", "--ai", "openai"])  # no model anywhere
    assert "SIMPLE_ARS_AI_MODEL" in capsys.readouterr().err
    assert parse_args(["q.yaml", "--ai", "openai", "--ai-model", "gpt-oss-120b"]).ai_model == "gpt-oss-120b"
    monkeypatch.setenv("SIMPLE_ARS_AI_MODEL", "gpt-oss-120b")
    assert parse_args(["q.yaml", "--ai", "openai"]).ai == "openai"
    assert parse_args(["q.yaml", "--ai", "anthropic", "--ai-model", "claude-haiku-5-5"]).ai == "anthropic"
    with pytest.raises(SystemExit):
        parse_args(["q.yaml", "--ai-model", "x"])  # --ai claude takes no model


def _pictures_file(tmp_path, pics):
    import io

    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (100, 50), "navy").save(out, "PNG")
    for name, data in pics.items():
        (tmp_path / name).write_bytes(out.getvalue() if data is None else data)
    f = tmp_path / "q.yaml"
    f.write_text("title: T\nquestions:\n"
                 "  - id: a\n    type: choice\n    title: Q\n    image: a.png\n    options: [x, y]\n"
                 "  - id: b\n    type: choice\n    title: Q2\n    image: a.png\n"
                 "    options: [{image: b.png}, {image: b.png}]\n", encoding="utf-8")
    return f


def test_check_prints_picture_total(tmp_path, capsys):
    f = _pictures_file(tmp_path, {"a.png": None, "b.png": None})
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert "pictures: 2 files, 1 KB as sent; every phone downloads these during the quiz\n" in out
    assert "shrunk" not in out


def test_check_shows_shrunk_picture_with_relative_path(tmp_path, capsys):
    from conftest import line_drawing_png
    f = _pictures_file(tmp_path, {"a.png": line_drawing_png(6000, 4000), "b.png": None})
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert "(1 shrunk from" in out and "\n  a.png: " in out


def test_check_without_pictures_has_no_pictures_line(capsys):
    assert _run_check(["--check", "questions/sample.yaml"]) == 0
    assert "pictures:" not in capsys.readouterr().out


def test_check_broken_picture_is_an_error(tmp_path, capsys):
    from conftest import png_bytes
    f = _pictures_file(tmp_path, {"a.png": png_bytes(100, 50)[:40], "b.png": None})
    assert _run_check(["--check", str(f)]) == 2
    err = capsys.readouterr().err
    assert "has errors" in err and ": picture a.png: cannot open the picture" in err


def test_ready_info_fields(qfile, sink, tmp_path):
    import json
    from pathlib import Path
    from types import SimpleNamespace

    from simple_ars.__main__ import ready_info
    from simple_ars.state import Engine

    engine = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    args = SimpleNamespace(port=8123)
    info = ready_info(engine, args, tmp_path / "runs" / "x")
    assert set(info) == {"version", "port", "presenter_url", "presenter_remote_url",
                         "audience_url", "public_url", "run_dir"}
    assert info["port"] == 8123
    assert info["presenter_url"] == f"http://localhost:8123/present?key={'k' * 24}"
    assert "key=" in info["presenter_url"]
    assert Path(info["run_dir"]).is_absolute()
    assert info["presenter_remote_url"] is None and info["audience_url"] is None and info["public_url"] is None
    json.dumps(info)

    engine.set_tunnel("ready", "https://x.example")
    info = ready_info(engine, args, tmp_path)
    assert info["public_url"] == "https://x.example"
    assert info["presenter_remote_url"] == f"https://x.example/present?key={'k' * 24}"
    assert info["audience_url"].startswith("https://x.example/join")
