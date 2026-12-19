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


# --- install-windows.ps1 (static checks; the real run is on the Windows hand checklist) ---

SCRIPT = ROOT / "site" / "install-windows.ps1"
ADDIN_ID = "120D805B-FBC6-47AD-A2C9-394B2A3F5971"
PUBLISHED_MANIFEST = "https://samsonchen.github.io/simple-ars/powerpoint/manifest.xml"


def test_script_is_ascii():
    SCRIPT.read_bytes().decode("ascii")


def test_script_uses_published_manifest():
    text = SCRIPT.read_text(encoding="ascii")
    assert PUBLISHED_MANIFEST in text
    assert "Invoke-WebRequest" in text and "-UseBasicParsing" in text
    assert "Tls12" in text
    assert "$ManifestUrl" in text


def test_script_matches_by_id():
    text = SCRIPT.read_text(encoding="ascii")
    assert ADDIN_ID in text
    assert "WEF\\Developer" in text
    assert "POWERPNT" in text
    assert "LocalAppData".lower() in text.lower()
    assert "simple-ars-powerpoint" in text


def test_script_has_remove():
    text = SCRIPT.read_text(encoding="ascii")
    assert "[switch]$Remove" in text


def test_script_is_windows_powershell_5_compatible():
    text = SCRIPT.read_text(encoding="ascii")
    assert "??" not in text
    assert not re.search(r"\bif\s*\([^)]*\)\s*\{[^}]*\}\s*\?", text)
    assert "ForEach-Object -Parallel" not in text


def test_script_id_matches_manifest():
    manifest = (ROOT / "site" / "manifest.xml").read_text(encoding="utf-8")
    assert f"<Id>{ADDIN_ID}</Id>" in manifest


def test_script_removes_by_exact_name_and_reads_raw_bytes():
    text = SCRIPT.read_text(encoding="ascii")
    assert "DeleteValue(" in text
    assert "SetValue(" in text
    assert "Remove-ItemProperty" not in text
    assert "New-ItemProperty" not in text
    assert "RawContentStream" in text
    assert "$response.Content" not in text
