"""Rebuild the sample deck with simple-ars built in (spec docs/superpowers/specs/2026-12-21-make-ars-in-html-slides-design.md, §8b).

Runs the skill's build_deck.py (A1, our own player) on the small test deck tests/fixtures/make-ars-in-html-slides/deck,
each slide mapped to the first question id in its speaker notes, checked against questions/sample.yaml, into
.claude/skills/make-ars-in-html-slides/examples/simple-ars-sample-deck.html (packed in the skill's zip).
Re-run it after changing the player, the layer or the test deck; tests/test_make_ars_in_html_slides.py checks it is up to date.

    uv run python tools/make_slides_sample.py

Python standard library only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude" / "skills" / "make-ars-in-html-slides"
BUILD = SKILL / "build_deck.py"
DECK = ROOT / "tests" / "fixtures" / "make-ars-in-html-slides" / "deck"
QUESTIONS = ROOT / "questions" / "sample.yaml"
OUT = SKILL / "examples" / "simple-ars-sample-deck.html"
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}  # no __pycache__ next to the skill's scripts


def _run(*args: object) -> str:
    r = subprocess.run([sys.executable, str(BUILD), *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", env=ENV)
    if r.returncode != 0:
        raise SystemExit(f"build_deck.py {args[0]} failed:\n{r.stderr}")
    return r.stdout


def note_map(deck: Path = DECK) -> dict:
    """The slide map from the notes: each shown slide with an id line, mapped to its first id. A slide with one id
    hides the presenter screen's Previous and Next, as the skill suggests; a slide with several keeps them."""
    rows = json.loads(_run("list", deck))
    return {"slides": {str(r["n"]): {"id": r["note_ids"][0], "nav": "off"} if len(r["note_ids"]) == 1 else r["note_ids"][0]
                       for r in rows if r["n"] and r["note_ids"]}}


def build(out: Path, deck: Path = DECK) -> Path:
    """Build `deck` with its notes' map into `out`."""
    with tempfile.TemporaryDirectory(prefix="slides_sample_") as tmp:
        map_path = Path(tmp) / "map.json"
        map_path.write_text(json.dumps(note_map(deck)), encoding="utf-8")
        _run("build", deck, map_path, "--questions", QUESTIONS, "-o", out)
    return out


if __name__ == "__main__":
    build(OUT)
    print(f"Wrote {OUT.relative_to(ROOT)}")
