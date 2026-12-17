"""Presenter theme: parse, check, derive tokens (theme.py)."""

import re
from pathlib import Path

import pytest

from simple_ars.questions import QuestionFileError, load_questions, parse_questions
from simple_ars.theme import Theme, contrast, theme_css

BASE = "title: T\nquestions:\n  - {id: a, type: choice, title: Q, options: [x, y]}\n"
QUIZ = "title: T\nquestions:\n  - {id: a, type: choice, title: Q, options: [x, y], answer: 1}\n"


def _file(theme: str, base: str = BASE) -> str:
    return base + "theme:\n" + "".join(f"  {line}\n" for line in theme.strip().splitlines())


def _warnings(theme: str, base: str = BASE) -> list[str]:
    return parse_questions(_file(theme, base))[1]


def test_no_theme_and_empty_theme_load_clean():
    for text in (BASE, BASE + "theme:\n", BASE + "theme: {}\n"):
        qf, warnings = parse_questions(text)
        assert qf.theme is None
        assert warnings == []


def test_colors_normalized():
    qf, warnings = parse_questions(_file('accent: "#8A6D3B"\nbackground: "#fff"'))
    assert qf.theme.accent == "#8a6d3b"
    assert qf.theme.background == "#ffffff"
    assert qf.theme.text is None and qf.theme.font == "sans" and qf.theme.logo is None


def test_unquoted_color_error_says_quote():
    with pytest.raises(QuestionFileError) as e:
        parse_questions(_file("accent: #8a6d3b"))
    assert "quoted hex color" in str(e.value)


def test_bad_color_and_bad_font_are_errors():
    with pytest.raises(QuestionFileError) as e:
        parse_questions(_file('accent: "blue"\nfont: comic'))
    assert len(e.value.errors) == 2
    assert any("accent" in err for err in e.value.errors)
    assert any("font" in err for err in e.value.errors)


def test_wrong_value_types_are_errors_not_crashes():
    for theme in ("font: [serif]", "font: {a: b}", "accent: [1, 2]", "background: 123", "logo: [a.png]"):
        with pytest.raises(QuestionFileError):
            parse_questions(_file(theme))


def _load(tmp_path: Path, logo: str):
    f = tmp_path / "q.yaml"
    f.write_text(_file(f"logo: {logo!r}".replace("'", '"')), encoding="utf-8")
    return load_questions(f)


def test_logo_checks(tmp_path):
    with pytest.raises(QuestionFileError, match="logo"):
        _load(tmp_path, "missing.png")
    (tmp_path / "a.gif").write_bytes(b"GIF89a")
    with pytest.raises(QuestionFileError, match="logo"):
        _load(tmp_path, "a.gif")
    (tmp_path / "big.png").write_bytes(b"\0" * 1_048_577)
    with pytest.raises(QuestionFileError, match="logo"):
        _load(tmp_path, "big.png")
    (tmp_path / "mid.png").write_bytes(b"\0" * 204_801)
    qf, warnings = _load(tmp_path, "mid.png")
    assert qf.theme.logo == (tmp_path / "mid.png").resolve()
    assert any("aim for under 200 KB" in w for w in warnings)
    (tmp_path / "logos").mkdir()
    (tmp_path / "logos" / "x.svg").write_text("<svg/>", encoding="utf-8")
    qf, warnings = _load(tmp_path, "logos/x.svg")
    assert qf.theme.logo == (tmp_path / "logos" / "x.svg").resolve()
    assert qf.theme.logo.is_absolute() and warnings == []
    other = tmp_path / "elsewhere"
    other.mkdir()
    (other / "y.png").write_bytes(b"\x89PNG")
    sub = tmp_path / "talk"
    sub.mkdir()
    f = sub / "q.yaml"
    f.write_text(_file(f'logo: "{(other / "y.png").as_posix()}"'), encoding="utf-8")  # no YAML escapes on Windows
    assert load_questions(f)[0].theme.logo == (other / "y.png").resolve()
    f.write_text(_file('logo: "../elsewhere/y.png"'), encoding="utf-8")
    assert load_questions(f)[0].theme.logo == (other / "y.png").resolve()


def test_logo_without_base_dir_checks_extension_only():
    qf, warnings = parse_questions(_file('logo: "nowhere/x.png"'))
    assert qf.theme.logo is not None and warnings == []
    with pytest.raises(QuestionFileError, match="logo"):
        parse_questions(_file('logo: "nowhere/x.gif"'))


def test_unknown_theme_key_warns():
    assert "theme: unknown key 'colour' ignored" in _warnings('colour: "#000"')


def test_contrast_known_values():
    assert contrast("#000000", "#ffffff") == pytest.approx(21.0, abs=0.01)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


def test_color_warnings():
    w = _warnings('background: "#ffffff"\ntext: "#bbbbbb"')
    assert any(x.startswith("theme: text on background is 1.9:1") for x in w)
    assert any("bars and buttons fade" in x for x in _warnings('accent: "#dddddd"\nbackground: "#ffffff"'))
    assert any("correct-answer green" in x for x in _warnings('accent: "#2f7d60"', QUIZ))
    assert not any("green" in x for x in _warnings('accent: "#2f7d60"'))
    assert any("error red" in x for x in _warnings('accent: "#b04e2c"', QUIZ))
    assert any("dark backgrounds are not fully supported" in x for x in _warnings('background: "#202020"'))
    assert _warnings('accent: "#1f3a8a"\nbackground: "#f8fafc"', QUIZ) == []


def _tokens(css: str) -> dict[str, str]:
    return dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;}]+)", css))


def test_missing_text_and_on_accent_pick_better_contrast():
    qf, _ = parse_questions(_file('background: "#202020"'))
    assert _tokens(theme_css(qf.theme))["--text-primary"].strip() == "#f7f6f3"
    assert _tokens(theme_css(qf.theme))["--text"].strip() == "#f7f6f3"
    assert _tokens(theme_css(Theme(accent="#f0d49e", background=None, text=None)))["--on-accent"] == "#111111"
    assert _tokens(theme_css(Theme(accent="#2c5ea8", background=None, text=None)))["--on-accent"] == "#ffffff"


def _root_tokens(path: str) -> dict[str, str]:
    css = Path(path).read_text(encoding="utf-8")
    root = re.search(r":root\s*\{(.*?)\}", css, re.S).group(1)
    return {k: v.strip() for k, v in _tokens(root).items()}


def _rgb(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def test_default_colors_reproduce_todays_tokens():
    css = theme_css(Theme(accent="#2c5ea8", background="#f7f6f3", text="#111111"))
    assert css.count(":root") >= 1
    ours = _tokens(css)
    checked = 0
    for path in ("src/simple_ars/static/app.css", "src/simple_ars/static/audience.css"):
        today = _root_tokens(path)
        for name, value in ours.items():
            if name in today and re.fullmatch(r"#[0-9a-f]{6}", today[name]):
                for a, b in zip(_rgb(value), _rgb(today[name])):
                    assert abs(a - b) <= 6, f"{path} {name}: {value} vs {today[name]}"
                checked += 1
    assert checked >= 25


def test_font_stacks():
    css = theme_css(Theme(accent=None, background=None, text=None, font="serif"))
    t = _tokens(css)
    assert "Georgia" in t["--font-sans"] and "Georgia" in t["--font"]
    css = theme_css(Theme(accent="#123456", background=None, text=None, font="sans"))
    assert "--font-sans:" not in css and "--font:" not in css
    assert theme_css(Theme(accent=None, background=None, text=None)) == ""


def test_theme_css_small():
    css = theme_css(Theme(accent="#8a6d3b", background="#fffaf0", text="#222222", font="rounded"))
    assert len(css.encode("utf-8")) < 2048


QDIR = Path(__file__).resolve().parent.parent / "questions"
PARTY_SAMPLES = ("sample-party.yaml", "sample-party.zh-TW.yaml")
QUIZ_SAMPLES = ("sample-quiz.yaml", "sample-quiz.zh-TW.yaml")
TALK_SAMPLES = ("sample.yaml", "sample.zh-TW.yaml")


def test_theme_samples():
    for name in PARTY_SAMPLES:
        qfile, warnings = load_questions(QDIR / name)
        assert warnings == []
        assert qfile.theme is not None and qfile.theme.logo is not None
        assert qfile.theme.logo.is_file()
        assert qfile.theme.logo.stat().st_size < 5000
        assert qfile.theme.font == "serif"
    for name in QUIZ_SAMPLES:
        qfile, warnings = load_questions(QDIR / name)
        assert warnings == []
        assert qfile.theme is not None and qfile.theme.logo is None
        assert qfile.theme.font == "rounded"
    for name in TALK_SAMPLES:
        qfile, warnings = load_questions(QDIR / name)
        assert warnings == []
        assert qfile.theme is None


def test_logo_permission_error_is_a_read_error(tmp_path, monkeypatch):
    from simple_ars.theme import parse_theme

    def boom(self):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "exists", boom)
    theme, errors, _ = parse_theme({"logo": "logo.png"}, tmp_path, False)
    assert theme is None
    assert errors and errors[0].startswith("theme: cannot read logo")
