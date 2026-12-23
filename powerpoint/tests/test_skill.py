"""The /make-ars-in-powerpoint skill writes boxes that this add-in accepts."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / ".claude" / "skills" / "make-ars-in-powerpoint" / "add_boxes.py"


def test_id_and_deck_format_version_match_the_manifest():
    root = ET.parse(REPO / "powerpoint" / "site" / "manifest.xml").getroot()
    ns = root.tag.split("}")[0] + "}"
    text = SCRIPT.read_text(encoding="utf-8")
    assert re.search(r'^ADDIN_ID = "([^"]+)"', text, re.M)[1] == root.find(ns + "Id").text.strip().lower()
    assert re.search(r'^DECK_FORMAT = "([^"]+)"', text, re.M)[1] == root.find(ns + "Version").text.strip()
