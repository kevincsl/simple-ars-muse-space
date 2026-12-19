import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDIN = ROOT / "site" / "addin"
OFFICE_JS = "https://appsforoffice.microsoft.com/lib/1/hosted/office.js"
TEXT_FILES = ("index.html", "addin.js", "addin.css")


def _addin_texts() -> dict[str, str]:
    return {name: (ADDIN / name).read_text(encoding="utf-8") for name in TEXT_FILES}


def test_addin_page_has_no_log_calls():
    for name, text in _addin_texts().items():
        assert "/log" not in text, name


def test_addin_only_loads_office_js():
    for name, text in _addin_texts().items():
        for url in re.findall(r"""(?:src|href)\s*=\s*["']?(http[^"'\s>]*)""", text, flags=re.I):
            assert url == OFFICE_JS, (name, url)
        for url in re.findall(r"""url\(\s*["']?(http[^"')]*)""", text, flags=re.I):
            assert False, (name, url)


def test_text_boxes_have_no_autocorrect():
    html = (ADDIN / "index.html").read_text(encoding="utf-8")
    inputs = re.findall(r"<input\b[^>]*>", html, flags=re.I)
    assert inputs
    for tag in inputs:
        for attr in ('autocapitalize="off"', 'autocorrect="off"', 'spellcheck="false"', 'autocomplete="off"'):
            assert attr in tag, (tag, attr)


def test_addin_page_shows_its_version():
    import tomllib
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    html = (ADDIN / "index.html").read_text(encoding="utf-8")
    assert f'<meta name="version" content="{version}">' in html
