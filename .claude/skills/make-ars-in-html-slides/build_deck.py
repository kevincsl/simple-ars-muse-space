"""A1 of /make-ars-in-html-slides: one HTML file from a Claude Slides deck's own files, with our player.

    python3 build_deck.py list DECKDIR
    python3 build_deck.py build DECKDIR MAP --questions FILE.yaml -o OUT [--no-videos]

DECKDIR holds what Claude read with the artifact tools: project/deck.json, project/deck.css,
project/slides/<id>.html, project/ds/... as served, and assets/<id> for every /_blob/<id>.
`list` prints the shown slides as JSON; `build` writes one file: the deck's CSS, the slides as
<template>s, pictures and fonts as data URIs, videos as base64 blocks (blob URLs at load), the
player, the simple-ars layer and the slide map. Exit 2 with a plain message on any problem.

Python 3 standard library only (runs in Claude's code-execution sandbox).
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import mimetypes
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True  # nothing written into the skill folder
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deckmap  # noqa: E402

SLIDE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
BLOB = r"/?_blob/[A-Za-z0-9_.-]+"
DS = r"project/ds/[A-Za-z0-9_./-]+"
ASSET_REF = re.compile(rf"({BLOB}|{DS})")
# an asset named in an attribute value or a CSS url(), not words on a slide
ASSET_USE = re.compile(rf"(?<=[\"'(=;])({BLOB}|{DS})")
TAG_ATTR = re.compile(r"""([^\s=/>"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?""")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# Slides features the player does not draw (format.md): reported per slide by `list`
UNSUPPORTED_TAGS = ("x-shape", "x-icon", "x-connector")
UNSUPPORTED_ATTRS = ("data-timing", "data-artifact", "data-build-in", "data-build-out", "data-trigger",
                     "data-advance", "data-video-after")


class BuildError(Exception):
    """Something in the deck folder can't be used; the message says what and where."""


# ---------------------------------------------------------------- reading the deck

def deck_size(size: str | None) -> tuple[int, int]:
    """Slide canvas in px: 16:9 by default, the shorter side 1080."""
    m = re.fullmatch(r"\s*(\d+)\s*:\s*(\d+)\s*", size or "16:9")
    if not m or int(m.group(1)) == 0 or int(m.group(2)) == 0:
        raise BuildError(f"deck.json: size {size!r} is not W:H.")
    w, h = int(m.group(1)), int(m.group(2))
    if w >= h:
        return round(1080 * w / h), 1080
    return 1080, round(1080 * h / w)


class _SlideReader(HTMLParser):
    """Reads one slide file: the section's attributes, its notes, a label and unsupported features."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.section: dict[str, str | None] | None = None
        self.stack: list[str] = []
        self.embed_depth = 0  # inside <x-embed>: its own page, not the slide
        self.asides: list[str] = []
        self.heading: str | None = None
        self.para: str | None = None
        self.unsupported: list[str] = []
        self._text: list[str] | None = None
        self._text_tag = ""
        self._aside: list[str] | None = None

    def _flag(self, name: str) -> None:
        if name not in self.unsupported:
            self.unsupported.append(name)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.section is None:
            if tag == "section":
                self.section = a
                self.stack.append(tag)
            return
        if self.embed_depth:
            if tag == "x-embed":
                self.embed_depth += 1
            return
        if tag == "x-embed":
            if a.get("id") == "scene":
                self._flag("scene")
            self.embed_depth = 1
            return
        if tag in UNSUPPORTED_TAGS:
            self._flag(tag)
        for name in UNSUPPORTED_ATTRS:
            if name in a:
                self._flag(name)
        if tag == "aside" and len(self.stack) == 1:
            self._aside = []
        elif self._text is None and self._aside is None:
            if tag in ("h1", "h2", "h3") and self.heading is None:
                self._text, self._text_tag = [], tag
            elif tag == "p" and self.para is None:
                self._text, self._text_tag = [], tag
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.section is None:
            return
        if self.embed_depth:
            if tag == "x-embed":
                self.embed_depth -= 1
            return
        if tag not in self.stack:
            return
        while self.stack:
            top = self.stack.pop()
            self._close(top)
            if top == tag:
                break

    def _close(self, tag):
        if tag == "aside" and self._aside is not None and len(self.stack) == 1:
            self.asides.append("".join(self._aside))
            self._aside = None
        elif self._text is not None and tag == self._text_tag:
            text = " ".join("".join(self._text).split())
            if tag == "p":
                self.para = text
            else:
                self.heading = text
            self._text = None

    def handle_data(self, data):
        if self.embed_depth:
            return
        if self._aside is not None:
            self._aside.append(data)
        elif self._text is not None:
            self._text.append(data)


def _slide_path(deckdir: Path, sid: str) -> Path:
    if not SLIDE_ID.fullmatch(sid):
        raise BuildError(f"deck.json: {sid!r} is not a slide id.")
    p = deckdir / "project" / "slides" / f"{sid}.html"
    if not p.is_file():
        raise BuildError(f"Slide {sid}: project/slides/{sid}.html is missing.")
    return p


def _unreadable(what: str, e: Exception) -> str:
    if isinstance(e, UnicodeDecodeError):
        return f"{what} is not a UTF-8 text file, so it cannot be read."
    return f"Cannot read {what}: {e}"


def read_deck(deckdir: Path) -> dict:
    """deck.json, deck.css and every slide in `order`, with what `list` reports."""
    try:
        meta = json.loads((deckdir / "project" / "deck.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise BuildError(f"Cannot read project/deck.json: {e}") from e
    if not isinstance(meta, dict) or not isinstance(meta.get("order"), list):
        raise BuildError("project/deck.json has no slide order.")
    inline = "format" not in meta
    css_path = deckdir / "project" / "deck.css"
    try:
        css = css_path.read_text(encoding="utf-8") if css_path.is_file() else ""
    except (OSError, UnicodeDecodeError) as e:
        raise BuildError(_unreadable("project/deck.css", e)) from e
    slides = []
    n = 0
    for sid in meta["order"]:
        try:
            text = _slide_path(deckdir, str(sid)).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise BuildError(_unreadable(f"The file of slide {sid}", e)) from e
        r = _SlideReader()
        r.feed(text)
        r.close()
        if r.section is None:
            raise BuildError(f"Slide {sid}: no <section> in the file.")
        hidden = "hidden" in r.section
        if not hidden:
            n += 1
        unsupported = (["inline-styles"] if inline else []) + r.unsupported
        notes = r.asides[-1].strip() if r.asides else ""
        slides.append({
            "n": None if hidden else n, "id": str(sid),
            "label": r.heading if r.heading is not None else (r.para or ""),
            "notes": notes, "note_ids": deckmap.note_ids(notes), "hidden": hidden,
            "unsupported": unsupported, "html": text, "lang": r.section.get("lang") or "",
        })
    return {"meta": meta, "css": css, "slides": slides}


# ---------------------------------------------------------------- assets

def _sniff(data: bytes) -> str | None:
    head = data[:16]
    if head.startswith(b"\x89PNG"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if head[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if head[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if head[:4] == b"wOF2":
        return "font/woff2"
    if head[:4] == b"wOFF":
        return "font/woff"
    if head[:4] in (b"\x00\x01\x00\x00", b"true"):
        return "font/ttf"
    if head[:4] == b"OTTO":
        return "font/otf"
    if data[4:8] == b"ftyp":
        return "video/mp4"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    if head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    start = data[:512].lstrip().lower()
    if start.startswith(b"<svg") or (start.startswith(b"<?xml") and b"<svg" in data[:4096].lower()):
        return "image/svg+xml"
    return None


class Assets:
    """Files the deck names, read once from DECKDIR: assets/<id> for /_blob/<id>, project/ds/... as is."""

    def __init__(self, deckdir: Path):
        self.deckdir = deckdir.resolve()
        self.cache: dict[str, tuple[str, bytes]] = {}

    def get(self, ref: str, where: str) -> tuple[str, bytes]:
        if ref in self.cache:
            return self.cache[ref]
        if re.fullmatch(BLOB, ref):
            p = self.deckdir / "assets" / ref.split("_blob/", 1)[1]
        else:
            if ".." in ref.split("/"):
                raise BuildError(f"{where}: {ref} is not a path in the deck.")
            p = self.deckdir / ref
        try:
            p.resolve().relative_to(self.deckdir)
            data = p.read_bytes()
        except (OSError, ValueError) as e:
            raise BuildError(f"{where}: the file for {ref} is missing (looked for {p}).") from e
        mime = _sniff(data) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        self.cache[ref] = (mime, data)
        return self.cache[ref]

    def data_uri(self, ref: str, where: str) -> str:
        mime, data = self.get(ref, where)
        return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def _inline_refs(text: str, assets: Assets, where: str) -> str:
    return ASSET_USE.sub(lambda m: assets.data_uri(m.group(1), where), text)


# ---------------------------------------------------------------- slide HTML for the player

def _attrs(tag_text: str) -> list[tuple[str, str | None]]:
    inner = re.sub(r"^<\s*[A-Za-z][\w-]*", "", tag_text).rstrip(">").rstrip("/")
    out = []
    for m in TAG_ATTR.finditer(inner):
        value = next((g for g in m.groups()[1:] if g is not None), None)
        out.append((m.group(1), None if value is None else html.unescape(value)))
    return out


def _tag(name: str, attrs: list[tuple[str, str | None]]) -> str:
    parts = [name] + [k if v is None else f'{k}="{html.escape(v, quote=True)}"' for k, v in attrs]
    return "<" + " ".join(parts) + ">"


TAG_RE = r"""(?:"[^"]*"|'[^']*'|[^'">])*>"""


def _videos(text: str, no_videos: bool, videos: dict[str, str], assets: Assets, where: str) -> tuple[str, bool]:
    """<img data-video> and <video src poster> → <video class="pl-video" data-vid=…> (or the still alone)."""
    found = False

    def one(still: str | None, clip: str, attrs: dict[str, str | None]) -> str:
        nonlocal found
        found = True
        rest = [(k, v) for k, v in attrs.items()
                if not k.startswith("data-video") and k not in ("src", "poster", "alt", "aria-label")]
        alt = attrs.get("alt") or attrs.get("aria-label")
        if no_videos or not re.fullmatch(BLOB, clip):
            if not re.fullmatch(BLOB, clip) and not no_videos:
                print(f"{where}: the video {clip} is not a deck asset; its still picture shows instead.",
                      file=sys.stderr)
            keep = [("src", still)] if still else []
            return _tag("img", keep + [("alt", alt or "")] + rest)
        vid = clip.split("_blob/", 1)[1]
        mime, _ = assets.get(clip, where)
        videos[vid] = mime if mime.startswith(("video/", "audio/")) else "video/mp4"
        settings = [(k.replace("data-video-", "data-"), v) for k, v in attrs.items()
                    if k.startswith("data-video-") and v is not None]
        a = [("class", "pl-video" + (" " + attrs["class"] if attrs.get("class") else "")), ("data-vid", vid)]
        a += [(k, v) for k, v in settings]
        if still:
            a.append(("poster", still))
        if alt:
            a.append(("aria-label", alt))
        a += [(k, v) for k, v in rest if k != "class"]
        a += [("playsinline", None), ("preload", "none")]
        return _tag("video", a) + "</video>"

    def img(m: re.Match) -> str:
        attrs = dict(_attrs(m.group(0)))
        if not attrs.get("data-video"):
            return m.group(0)
        return one(attrs.get("src"), attrs["data-video"], attrs)

    def video(m: re.Match) -> str:
        attrs = dict(_attrs(m.group(1)))
        clip = attrs.get("src")
        if not clip:
            src = re.search(r"<source\b" + TAG_RE, m.group(2) or "")
            clip = dict(_attrs(src.group(0))).get("src") if src else None
        if not clip:
            return m.group(0)
        return one(attrs.get("poster"), clip, attrs)

    text = re.sub(r"<img\b" + TAG_RE, img, text, flags=re.I)
    text = re.sub(r"(<video\b" + TAG_RE + r")(.*?)</video>", video, text, flags=re.I | re.S)
    return text, found


def _embeds(text: str) -> str:
    """<x-embed style>PAGE</x-embed> → <template class="pl-embed" data-style data-doc="PAGE">: the player runs it
    in a sandboxed srcdoc frame. The page is kept whole in an attribute (a template would drop <html>/<head>)."""

    def one(m: re.Match) -> str:
        attrs = dict(_attrs(m.group(1)))
        a = [("class", "pl-embed"), ("data-style", attrs.get("style") or ""), ("data-doc", m.group(2))]
        if attrs.get("id"):
            a.append(("data-embed-id", attrs["id"]))
        return _tag("template", a) + "</template>"

    return re.sub(r"(<x-embed\b" + TAG_RE + r")(.*?)</x-embed>", one, text, flags=re.I | re.S)


def _no_close(text: str, tag: str) -> str:
    """Keep text from closing the element it is written into."""
    return re.sub(rf"</({tag})", r"<\\/\1", text, flags=re.I)


# ---------------------------------------------------------------- build

def _faces(meta: dict, assets: Assets) -> tuple[list[str], str]:
    links, css = [], []
    faces = meta.get("faces") or {}
    if not isinstance(faces, dict):
        return links, ""
    for key, face in faces.items():
        if not isinstance(face, dict) or not isinstance(face.get("family"), str):
            continue
        family = face["family"]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,39}", family):
            continue
        where = f"deck.json face {key}"
        href = face.get("href")
        if isinstance(href, str) and href.startswith("https://fonts.googleapis.com/css2?"):
            links.append(f'<link rel="stylesheet" href="{html.escape(href, quote=True)}">')
            continue
        files = [f for f in (face.get("files") or []) if isinstance(f, dict) and isinstance(f.get("src"), str)]
        srcs = [f["src"] for f in files]
        if isinstance(face.get("src"), str) and face["src"] not in srcs:
            files.insert(0, {"src": face["src"]})
        for f in files:
            if not ASSET_REF.fullmatch(f["src"]):
                continue
            rule = f'@font-face{{font-family:"{family}";src:url({assets.data_uri(f["src"], where)})'
            if f.get("weight") is not None and re.fullmatch(r"\d{3}( \d{3})?", str(f["weight"])):
                rule += f";font-weight:{f['weight']}"
            if f.get("style") in ("normal", "italic", "oblique"):
                rule += f";font-style:{f['style']}"
            if f.get("stretch") is not None and re.fullmatch(r"\d{1,3}", str(f["stretch"])):
                rule += f";font-stretch:{f['stretch']}%"
            css.append(rule + ";font-display:swap}")
    return links, "\n".join(css)


def build(deckdir: Path, map_path: Path, questions: Path, out: Path, no_videos: bool = False) -> list[str]:
    """Write the one-file deck; returns the slides that show a still picture in place of a video."""
    try:
        ids = deckmap.question_ids(questions.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        raise BuildError(_unreadable("The question file", e)) from e
    try:
        slide_map = deckmap.load_map(map_path, ids)
    except deckmap.MapError as e:
        raise BuildError(str(e)) from e
    deck = read_deck(deckdir)
    meta = deck["meta"]
    shown = [s for s in deck["slides"] if not s["hidden"]]
    for n in slide_map:
        if n > len(shown):
            raise BuildError(f"The slide map names slide {n}, but the deck shows {len(shown)} slides.")
    w, h = deck_size(meta.get("size"))
    assets = Assets(deckdir)
    links, face_css = _faces(meta, assets)
    deck_css = _inline_refs(deck["css"], assets, "project/deck.css")

    videos: dict[str, str] = {}
    stills: list[str] = []
    templates = []
    for s in shown:
        where = f"Slide {s['n']} ({s['id']})"
        text, had_video = _videos(s["html"], no_videos, videos, assets, where)
        if had_video and no_videos:
            stills.append(f"{s['n']} {s['id']}")
        text = _inline_refs(_embeds(_no_close(text, "template")), assets, where)
        if re.search(r"_blob/", text):
            raise BuildError(f"{where}: an asset reference the player can't read is left: "
                             + re.search(r"\S*_blob/\S*", text).group(0)[:80])
        a = [("class", "pl-slide"), ("data-id", s["id"]), ("data-n", str(s["n"])), ("data-label", s["label"])]
        templates.append(_tag("template", a) + text + "</template>")

    blocks = []
    for vid, mime in videos.items():
        _, data = assets.get(f"/_blob/{vid}", "video")
        blocks.append(f'<script type="application/octet-stream" data-vid="{html.escape(vid, quote=True)}" '
                      f'data-mime="{mime}">{base64.b64encode(data).decode("ascii")}</script>')

    lang = next((s["lang"] for s in shown if s["lang"]), "")
    info = {"w": w, "h": h, "title": str(meta.get("title") or ""), "lang": lang}
    player_css = (HERE / "player.css").read_text(encoding="utf-8")
    layer_css = (HERE / "ars-layer.css").read_text(encoding="utf-8")
    player_js = (HERE / "player.js").read_text(encoding="utf-8")
    layer_js = (HERE / "ars-layer.js").read_text(encoding="utf-8")

    def js_json(obj_text: str) -> str:
        return obj_text.replace("<", "\\u003c")

    lang_attr = f' lang="{html.escape(lang, quote=True)}"' if lang else ""
    parts = [
        "<!DOCTYPE html>",
        f"<html{lang_attr}>",
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="generator" content="simple-ars /make-ars-in-html-slides (A1)">',
        f"<title>{html.escape(info['title'] or 'Slides')}</title>",
        *links,
        f"<style>{_no_close(face_css, 'style')}</style>" if face_css else "",
        f'<style id="pl-deck-css">{_no_close(deck_css, "style")}</style>',
        f'<style id="pl-player-css">{_no_close(player_css, "style")}</style>',
        f'<style id="ars-layer-css">{_no_close(layer_css, "style")}</style>',
        "</head>",
        "<body>",
        '<div id="pl-slides" hidden>',
        *templates,
        "</div>",
        *blocks,
        f'<script type="application/json" id="pl-deck">{js_json(json.dumps(info, ensure_ascii=False))}</script>',
        f'<script type="application/json" id="ars-map">{js_json(deckmap.map_json(slide_map))}</script>',
        f"<script>{_no_close(layer_js, 'script')}</script>",
        f"<script>{_no_close(player_js, 'script')}</script>",
        "</body>",
        "</html>",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    tmp.write_text("\n".join(p for p in parts if p) + "\n", encoding="utf-8")
    tmp.replace(out)
    return stills


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # slide text in any language, also where the system's code page lacks it (Windows)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="build_deck.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="the deck's slides as JSON")
    p_list.add_argument("deckdir", type=Path)
    p_build = sub.add_parser("build", help="write the one-file deck")
    p_build.add_argument("deckdir", type=Path)
    p_build.add_argument("map", type=Path)
    p_build.add_argument("--questions", type=Path, required=True)
    p_build.add_argument("-o", "--output", type=Path, required=True)
    p_build.add_argument("--no-videos", action="store_true", help="show each video's still picture only")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "list":
            deck = read_deck(args.deckdir)
            rows = [{k: s[k] for k in ("n", "id", "label", "notes", "note_ids", "hidden", "unsupported")}
                    for s in deck["slides"]]
            print(json.dumps(rows, ensure_ascii=False, indent=1))
            return 0
        stills = build(args.deckdir, args.map, args.questions, args.output, args.no_videos)
        if stills:
            print("Videos left out; these slides show the still picture instead:", file=sys.stderr)
            for line in stills:
                print("  slide " + line, file=sys.stderr)
        print(f"Wrote {args.output}", file=sys.stderr)
        return 0
    except BuildError as e:
        print(f"build_deck.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
