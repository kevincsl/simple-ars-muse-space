"""A2 of /make-ars-in-html-slides: simple-ars added to a copy of a Claude Slides web-page export.

    python3 add_to_export.py list EXPORT
    python3 add_to_export.py build EXPORT MAP --questions FILE.yaml -o OUT

`list` prints the export's slides as JSON: [{n, label, notes, note_ids}].
`build` writes OUT: the export byte for byte, except that its Content-Security-Policy also allows
http: and https: in frame-src and connect-src, and that before </body> come the layer's CSS, the
slide map, the layer's JS and the export adapter. Never a link or a key. EXPORT is not changed.
Exit 2 with one plain sentence on any problem.

Python 3 standard library only (runs in Claude's code-execution sandbox).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True  # nothing written into the skill folder
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deckmap  # noqa: E402

NOT_EXPORT = ("This doesn't look like a Slides web-page export (Share \u203a Export \u203a Web page), "
              "or Slides changed its export.")
# A start tag, with quoted attribute values that may hold ">"
SECTION_TAG = re.compile(r"""<section\b(?:[^>"']|"[^"]*"|'[^']*')*>""", re.I)
CSP_META = re.compile(r"""<meta\b(?:[^>"']|"[^"]*"|'[^']*')*>""", re.I)
CONTENT = re.compile(r"""\scontent\s*=\s*("[^"]*"|'[^']*')""", re.I)
# Slides' player writes the slide number into the address: history.replaceState(…, "#" + n)
PLAYER_HASH = re.compile(r"""replaceState\([^;]{0,80}?["']#["']\s*\+""")
BODY_START = re.compile(r"<body\b", re.I)
BODY_END = re.compile(r"</body\s*>", re.I)
# Each relaxed directive and the directives it falls back to when missing (CSP 3)
RELAX = {"frame-src": ("child-src", "default-src"), "connect-src": ("default-src",)}
ADD = ("http:", "https:")


class ExportError(Exception):
    """The export or the map can't be used; the message is one plain sentence."""


# ---------------------------------------------------------------- reading the export

class _TagAttrs(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.attrs: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        self.attrs = {k.lower(): (v or "") for k, v in attrs}


def _attrs_of(tag_text: str) -> dict[str, str]:
    p = _TagAttrs()
    p.feed(tag_text)
    p.close()
    return p.attrs


def read_text(path: Path) -> str:
    try:
        data = path.read_bytes()
    except OSError as e:
        raise ExportError(f"Cannot read {path}: {e.strerror or e}.") from e
    # surrogateescape keeps any byte that is not UTF-8 as it was when written back
    return data.decode("utf-8", errors="surrogateescape")


def slides(text: str) -> list[dict]:
    """The export's slides in file order; ExportError if the export's markers are missing."""
    rows = []
    for m in SECTION_TAG.finditer(text):
        a = _attrs_of(m.group(0))
        if "deck-slide" not in a.get("class", "").split() or not re.fullmatch(r"[0-9]+", a.get("id", "")):
            continue
        notes = a.get("data-speaker-notes", "").replace("\r\n", "\n")
        rows.append({"n": int(a["id"]), "label": a.get("data-label", ""), "notes": notes,
                     "note_ids": deckmap.note_ids(notes)})
    if not rows or not PLAYER_HASH.search(text) or not BODY_END.search(text):
        raise ExportError(NOT_EXPORT)
    return rows


# ---------------------------------------------------------------- the CSP change

def relax_csp(policy: str) -> str:
    """frame-src and connect-src also allow http: and https: ('none' dropped); a missing one is added,
    starting from the directive it fell back to. Every other byte of the policy stays as it was."""
    parts = policy.split(";")
    found: dict[str, list[str]] = {}
    for i, part in enumerate(parts):
        tokens = part.split()
        if tokens:
            found.setdefault(tokens[0].lower(), tokens[1:])
            if tokens[0].lower() in RELAX:
                lead = part[: len(part) - len(part.lstrip())]
                tail = part[len(part.rstrip()):]
                parts[i] = lead + " ".join([tokens[0], *_allow(tokens[1:])]) + tail
    out = ";".join(parts)
    for name, fallbacks in RELAX.items():
        if name in found:
            continue
        base = next((found[f] for f in fallbacks if f in found), [])
        out = out.rstrip()
        out = (out.rstrip(";") + "; " if out.strip(" ;") else "") + " ".join([name, *_allow(base)])
    return out


def _allow(sources: list[str]) -> list[str]:
    kept = [s for s in sources if s.lower() != "'none'"]
    return kept + [s for s in ADD if s not in (k.lower() for k in kept)]


def _relax_meta(tag: str) -> str:
    a = _attrs_of(tag)
    if a.get("http-equiv", "").lower() != "content-security-policy":
        return tag
    m = CONTENT.search(tag)
    if not m:
        return tag
    quote = m.group(1)[0]
    raw = m.group(1)[1:-1]
    new = relax_csp(a["content"])
    if "&" in raw:  # written with character references: escape every "&" again
        new = new.replace("&", "&amp;")
    new = new.replace(quote, "&quot;" if quote == '"' else "&#39;")
    return tag[: m.start(1)] + quote + new + quote + tag[m.end(1):]


# ---------------------------------------------------------------- build

def _no_close(text: str, tag: str) -> str:
    """Keep text from closing the element it is written into."""
    return re.sub(rf"</({tag})", r"<\\/\1", text, flags=re.I)


def build(export: Path, map_path: Path, questions: Path, out: Path) -> None:
    if out.resolve() == export.resolve() or (out.exists() and export.exists() and out.samefile(export)):
        raise ExportError("The output must be a new file, not the export itself: pick a new name.")
    try:
        ids = deckmap.question_ids(questions.read_text(encoding="utf-8"))
    except UnicodeDecodeError as e:
        raise ExportError("The question file is not a UTF-8 text file, so it cannot be read.") from e
    except OSError as e:
        raise ExportError(f"Cannot read the question file: {e.strerror or e}.") from e
    try:
        slide_map = deckmap.load_map(map_path, ids)
    except deckmap.MapError as e:
        raise ExportError(str(e)) from e
    text = read_text(export)
    numbers = {s["n"] for s in slides(text)}
    for n in sorted(slide_map):
        if n not in numbers:
            raise ExportError(f"The slide map names slide {n}, but the export has no slide {n} "
                              f"(it has slides {min(numbers)} to {max(numbers)}).")

    body = BODY_START.search(text)
    head_end = body.start() if body else len(text)  # CSP metas are only read in the head
    head = CSP_META.sub(lambda m: _relax_meta(m.group(0)), text[:head_end])

    layer_css = (HERE / "ars-layer.css").read_text(encoding="utf-8")
    layer_js = (HERE / "ars-layer.js").read_text(encoding="utf-8")
    adapter_js = (HERE / "export-adapter.js").read_text(encoding="utf-8")
    added = "".join([
        f'<style id="ars-layer-css">{_no_close(layer_css, "style")}</style>\n',
        '<script type="application/json" id="ars-map">'
        + deckmap.map_json(slide_map).replace("<", "\\u003c") + "</script>\n",
        f"<script>{_no_close(layer_js, 'script')}</script>\n",
        f"<script>{_no_close(adapter_js, 'script')}</script>\n",
    ])
    rest = head + text[head_end:]
    body_end = list(BODY_END.finditer(rest))[-1].start()
    result = rest[:body_end] + added + rest[body_end:]

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    tmp.write_bytes(result.encode("utf-8", errors="surrogateescape"))
    tmp.replace(out)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # slide text in any language, also where the system's code page lacks it (Windows)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="add_to_export.py", description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="the export's slides as JSON")
    p_list.add_argument("export", type=Path)
    p_build = sub.add_parser("build", help="write a copy of the export with simple-ars added")
    p_build.add_argument("export", type=Path)
    p_build.add_argument("map", type=Path)
    p_build.add_argument("--questions", type=Path, required=True)
    p_build.add_argument("-o", "--output", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "list":
            print(json.dumps(slides(read_text(args.export)), ensure_ascii=False, indent=1))
            return 0
        build(args.export, args.map, args.questions, args.output)
        print(f"Wrote {args.output}", file=sys.stderr)
        return 0
    except ExportError as e:
        print(f"add_to_export.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
