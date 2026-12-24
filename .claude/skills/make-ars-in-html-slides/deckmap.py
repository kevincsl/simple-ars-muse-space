"""Shared helpers for /make-ars-in-html-slides: question ids and the slide map.

Python 3 standard library only (runs in Claude's code-execution sandbox).
"""
from __future__ import annotations

import json
import re

_ID = r"[A-Za-z0-9_-]+"
# The id ends at the first character that can't be part of an id; any text may follow it.
_NOTE_RES = (
    re.compile(rf"^\s*simple-ars:\s*({_ID})(?![A-Za-z0-9_-])"),
    re.compile(rf"^\s*simple_ars 題目\s*[:：]?\s*({_ID})(?![A-Za-z0-9_-])"),
)
_QUESTION_ID_RE = re.compile(rf"^\s*-?\s*id:\s*[\"']?({_ID})")


class MapError(Exception):
    """The slide map is not valid; the message says why."""


def note_ids(notes: str) -> list[str]:
    """Question ids named in speaker notes, in order, without duplicates."""
    found: list[str] = []
    for line in notes.splitlines():
        for rx in _NOTE_RES:
            m = rx.match(line)
            if m:
                if m.group(1) not in found:
                    found.append(m.group(1))
                break
    return found


def question_ids(yaml_text: str) -> list[str]:
    """Item ids of a question file, read line by line (no YAML library)."""
    ids = []
    for line in yaml_text.splitlines():
        m = _QUESTION_ID_RE.match(line)
        if m:
            ids.append(m.group(1))
    return ids


def load_map(path, known_ids: list[str] | None) -> dict[int, str | dict]:
    """Read {"slides": {"<n>": "<id>"}}; values: a known id, "title" or "". {"id": "<id>", "nav": "off"} in place
    of the id hides the presenter screen's Previous and Next buttons on that slide and stays a dict in the result."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise MapError(f"Cannot read the slide map: {e}") from e
    if not isinstance(data, dict) or set(data) != {"slides"} or not isinstance(data["slides"], dict):
        raise MapError('The slide map must be {"slides": {"<n>": "<id>"}} and nothing else.')
    result: dict[int, str | dict] = {}
    for key, value in data["slides"].items():
        if not re.fullmatch(r"[0-9]+", str(key)) or int(key) < 1:
            raise MapError(f"Slide number {key!r} is not a whole number of 1 or more.")
        nav = "on"
        if isinstance(value, dict):
            if not {"id"} <= set(value) <= {"id", "nav"} or value.get("nav", "on") not in ("on", "off"):
                raise MapError(f'Slide {key}: use "<id>" or {{"id": "<id>", "nav": "off"}}.')
            value, nav = value["id"], value.get("nav", "on")
        if not isinstance(value, str):
            raise MapError(f"Slide {key}: the value must be text.")
        if value not in ("", "title") and known_ids is not None and value not in known_ids:
            raise MapError(f"Slide {key}: {value!r} is not an id in the question file.")
        result[int(key)] = {"id": value, "nav": "off"} if nav == "off" else value
    return result


def map_json(m: dict[int, str | dict]) -> str:
    """The JSON put into the output: {"slides": {...}} and nothing else."""
    return json.dumps({"slides": {str(n): m[n] for n in sorted(m)}}, ensure_ascii=False)
