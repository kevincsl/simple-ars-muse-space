import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
MANIFEST = SITE / "manifest.xml"
BASE = "https://samsonchen.github.io/simple-ars/powerpoint/"
ADDIN_ID = "120D805B-FBC6-47AD-A2C9-394B2A3F5971"
NS = {"o": "http://schemas.microsoft.com/office/appforoffice/1.1"}


def _root():
    return ET.parse(MANIFEST).getroot()


def _png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_manifest_parses_and_has_fixed_id():
    assert _root().find("o:Id", NS).text == ADDIN_ID


def test_deck_format_version():
    """PowerPoint writes this number into every box of a deck and refuses a box with another one ("This add-in is no
    longer available"), so a new number breaks the decks people have: change it only when the add-in cannot work with older
    decks' boxes, and the sample decks with it (decisions.md P7)."""
    assert _root().find("o:Version", NS).text == "1.0.0.0"


def test_sample_decks_have_the_manifest_version():
    decks = sorted((ROOT / "site" / "samples").glob("*.pptx"))
    assert len(decks) == 2
    for deck in decks:
        with zipfile.ZipFile(deck) as z:
            assert z.testzip() is None
            boxes = [z.read(n).decode() for n in z.namelist() if re.fullmatch(r"ppt/webextensions/webextension\d+\.xml", n)]
        assert boxes and all('version="1.0.0.0"' in b for b in boxes), deck.name


def test_source_is_published_address():
    loc = _root().find("o:DefaultSettings/o:SourceLocation", NS)
    assert loc.get("DefaultValue") == BASE + "addin/index.html"


def test_icons_exist():
    root = _root()
    for tag, size in (("IconUrl", 32), ("HighResolutionIconUrl", 64)):
        url = root.find(f"o:{tag}", NS).get("DefaultValue")
        assert url.startswith(BASE)
        path = SITE / url[len(BASE):]
        assert path.is_file(), path
        assert _png_size(path) == (size, size)
    assert _png_size(SITE / "addin/icon-80.png") == (80, 80)


def test_zh_tw_override():
    for tag in ("DisplayName", "Description"):
        el = _root().find(f"o:{tag}", NS)
        locales = [o.get("Locale") for o in el.findall("o:Override", NS)]
        assert "zh-TW" in locales


def test_fixed_settings():
    root = _root()
    assert root.find("o:Hosts/o:Host", NS).get("Name") == "Presentation"
    assert root.find("o:Permissions", NS).text == "ReadWriteDocument"
    assert root.find("o:AllowSnapshot", NS).text == "true"
    assert root.find("o:DefaultSettings/o:RequestedWidth", NS).text == "960"
    assert root.find("o:DefaultSettings/o:RequestedHeight", NS).text == "540"


def test_dev_manifest_replaces_base(tmp_path):
    out = tmp_path / "m.xml"
    new = "https://example.trycloudflare.com/"
    subprocess.run([sys.executable, str(ROOT / "tools/dev_manifest.py"), "--base", new,
                    "--out", str(out)], check=True)
    text = out.read_text(encoding="utf-8")
    assert BASE not in text
    assert new + "addin/index.html" in text
    ET.fromstring(text)


def test_dev_manifest_needs_trailing_slash():
    r = subprocess.run([sys.executable, str(ROOT / "tools/dev_manifest.py"), "--base", "https://x.y"],
                       capture_output=True, text=True)
    assert r.returncode != 0
