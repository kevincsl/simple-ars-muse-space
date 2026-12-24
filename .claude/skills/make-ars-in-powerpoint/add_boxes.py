#!/usr/bin/env python3
"""Add simple-ars boxes (the PowerPoint add-in) to a copy of a .pptx.

    python3 add_boxes.py list DECK [-o FILE.json]
    python3 add_boxes.py build DECK MAP --questions FILE.yaml -o OUT

MAP is JSON: {"slides": {"3": "ai-dividend"}, "new": [{"after": 5, "id": "compas-95"}]}. Slide numbers are the
original deck's (hidden slides count, as in PowerPoint). "slides" puts a box on a slide, or corrects the box that is
there; "new" adds an empty slide with a box after a slide ("after": 0 is the front). {"id": "ai-dividend", "nav": "off"}
in place of an id, or "nav": "off" in a "new" row, hides Previous and Next on that slide; "on" shows them again; without
it a new box shows them and a box that is there keeps its setting. DECK is never changed, and every
part of it that needs no change is copied byte for byte. Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ADDIN_ID = "120d805b-fbc6-47ad-a2c9-394b2a3f5971"
# The add-in manifest's <Version>, a deck format version: PowerPoint refuses a box with another number.
DECK_FORMAT = "1.0.0.0"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
WE = "http://schemas.microsoft.com/office/webextensions/webextension/2010/11"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
WEBEXT_REL = "http://schemas.microsoft.com/office/2011/relationships/webextension"
MAIN_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
SLIDE_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
WEBEXT_TYPE = "application/vnd.ms-office.webextension+xml"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_ID = r"[A-Za-z0-9_-]+"
NOTE_ID = re.compile(rf"^\s*simple-ars:\s*({_ID})(?![A-Za-z0-9_-])")
QUESTION_ID = re.compile(rf"^\s*-?\s*id:\s*[\"']?({_ID})")


class DeckError(Exception):
    """The deck, the map or the output can't be used; the message is one plain sentence."""


def attr(tag: str, name: str) -> str | None:
    """An attribute of an XML start tag (as text), whatever quotes it uses."""
    m = re.search(rf"\s{re.escape(name)}\s*=\s*(\"[^\"]*\"|'[^']*')", tag)
    return m.group(1)[1:-1] if m else None


def rels_name(part: str) -> str:
    return posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")


class Deck:
    """The parts of a .pptx in memory. Changed and new parts are tracked, so the rest is written as it was read."""

    def __init__(self, path: Path) -> None:
        try:
            head = path.read_bytes()[:8]
        except OSError as e:
            raise DeckError(f"Cannot read the deck: {e}") from e
        if head.startswith(b"\xd0\xcf\x11\xe0"):
            raise DeckError("This deck has a password, or is an old .ppt file. Save it in PowerPoint as a .pptx without a "
                            "password first.")
        try:
            with zipfile.ZipFile(path) as z:
                self.infos = z.infolist()
                self.parts = {i.filename: z.read(i) for i in self.infos}
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as e:
            raise DeckError("This is not a PowerPoint deck (.pptx), or the file is damaged.") from e
        self.original = dict(self.parts)
        if "[Content_Types].xml" not in self.parts or "_rels/.rels" not in self.parts:
            raise DeckError("This is not a PowerPoint deck (.pptx).")
        main = [t for _, kind, t in self.rels("") if kind.endswith("/officeDocument")]
        self.main = main[0] if main else ""
        if self.main not in self.parts:
            raise DeckError("This is not a PowerPoint deck (.pptx).")
        kind = self.content_type(self.main)
        if kind != MAIN_TYPE:
            raise DeckError("This is a deck with macros, a slide show file or a template, or not a PowerPoint deck. Save "
                            "it in PowerPoint as a normal .pptx first.")
        root = self.xml(self.main)
        if root.tag != f"{{{P}}}presentation":
            raise DeckError('This deck is saved as "Strict Open XML". Save it in PowerPoint as a normal .pptx first.')
        targets = {i: t for i, _, t in self.rels(self.main)}
        self.slides = []  # (slide id, part name), in the deck's order
        for e in root.iterfind(f"{{{P}}}sldIdLst/{{{P}}}sldId"):
            part = targets.get(e.get(f"{{{R}}}id", ""), "")
            if part not in self.parts:
                raise DeckError("This deck is damaged: a slide is missing from the file.")
            self.slides.append((int(e.get("id", "0")), part))
        size = root.find(f"{{{P}}}sldSz")
        if size is None:
            raise DeckError("This deck does not say how big its slides are.")
        self.size = (int(size.get("cx", "0")), int(size.get("cy", "0")))

    def text(self, name: str) -> str:
        try:
            return self.parts[name].decode("utf-8-sig")
        except UnicodeDecodeError as e:
            raise DeckError(f"This deck has a part this script can't read ({name}).") from e

    def xml(self, name: str) -> ET.Element:
        text = self.text(name)
        if "<!DOCTYPE" in text:
            raise DeckError(f"This deck has a part this script can't read ({name}).")
        try:
            return ET.fromstring(text)
        except ET.ParseError as e:
            raise DeckError(f"This deck is damaged ({name}).") from e

    def put(self, name: str, text: str) -> None:
        self.parts[name] = text.encode("utf-8")

    def rels(self, part: str) -> list[tuple[str, str, str]]:
        """(id, type, target part) of a part's links inside the deck; web links are left out."""
        name = rels_name(part) if part else "_rels/.rels"
        if name not in self.parts:
            return []
        out = []
        for e in self.xml(name).iter(f"{{{REL}}}Relationship"):
            if e.get("TargetMode") == "External":
                continue
            target = e.get("Target", "")
            full = target.lstrip("/") if target.startswith("/") else \
                posixpath.normpath(posixpath.join(posixpath.dirname(part), target))
            out.append((e.get("Id", ""), e.get("Type", ""), full))
        return out

    def add_rel(self, part: str, kind: str, target: str) -> str:
        """Link part to target (both part names); returns the new link's id."""
        name = rels_name(part)
        text = self.text(name) if name in self.parts else HEAD + f'<Relationships xmlns="{REL}"></Relationships>'
        used = set(re.findall(r"\sId\s*=\s*[\"']([^\"']+)", text))
        n = 1
        while f"rId{n}" in used:
            n += 1
        path = posixpath.relpath(target, posixpath.dirname(part))
        row = f'<Relationship xmlns="{REL}" Id="rId{n}" Type="{kind}" Target="{escape(path)}"/>'
        text, done = re.subn(r"</((?:\w+:)?)Relationships\s*>\s*$", lambda m: row + m.group(0), text)
        if not done:  # an empty list written as one tag
            text = re.sub(r"<((?:\w+:)?)Relationships([^>]*)/>\s*$",
                          lambda m: f"<{m[1]}Relationships{m[2]}>{row}</{m[1]}Relationships>", text)
        self.put(name, text)
        return f"rId{n}"

    def content_type(self, part: str) -> str:
        root = self.xml("[Content_Types].xml")
        for e in root.iter(f"{{{CT}}}Override"):
            if e.get("PartName", "").lower() == "/" + part.lower():
                return e.get("ContentType", "")
        ext = part.rsplit(".", 1)[-1].lower()
        for e in root.iter(f"{{{CT}}}Default"):
            if e.get("Extension", "").lower() == ext:
                return e.get("ContentType", "")
        return ""

    def add_type(self, part: str, kind: str) -> None:
        text = self.text("[Content_Types].xml")
        row = f'<Override xmlns="{CT}" PartName="/{part}" ContentType="{kind}"/>'
        self.put("[Content_Types].xml", re.sub(r"</(?:\w+:)?Types\s*>\s*$", lambda m: row + m.group(0), text))

    def new_name(self, pattern: str) -> str:
        taken = {n.lower() for n in self.parts}
        n = 1
        while pattern.format(n).lower() in taken:
            n += 1
        return pattern.format(n)

    def boxes(self, slide: str) -> list[str]:
        """The simple-ars boxes on a slide (their webextension parts); other add-ins are not ours."""
        out = []
        for _, kind, target in self.rels(slide):
            if kind == WEBEXT_REL and target in self.parts:
                ref = self.xml(target).find(f"{{{WE}}}reference")
                if ref is not None and ref.get("id", "").strip("{}").lower() == ADDIN_ID:
                    out.append(target)
        return out


# ---- list ------------------------------------------------------------------------------------------------------

def paragraphs(node: ET.Element) -> list[str]:
    """The text of every paragraph below node; the stand-ins for old programs (mc:Fallback) are left out."""
    out: list[str] = []

    def walk(e: ET.Element) -> None:
        if e.tag == f"{{{MC}}}Fallback":
            return
        if e.tag == f"{{{A}}}p":
            text = "".join(t.text or "" if t.tag == f"{{{A}}}t" else " " for t in e.iter()
                           if t.tag in (f"{{{A}}}t", f"{{{A}}}br")).strip()
            if text:
                out.append(text)
            return
        for child in e:
            walk(child)

    walk(node)
    return out


def placeholder(shape: ET.Element) -> str | None:
    ph = shape.find(f"{{{P}}}nvSpPr/{{{P}}}nvPr/{{{P}}}ph")
    return None if ph is None else ph.get("type", "body")


def box_id(deck: Deck, part: str, name: str = "qid") -> str:
    for e in deck.xml(part).iter(f"{{{WE}}}property"):
        if e.get("name") == name:
            try:
                return str(json.loads(e.get("value", '""')))
            except ValueError:
                return e.get("value", "")
    return ""


def list_slides(deck: Deck) -> list[dict]:
    rows = []
    for n, (_, part) in enumerate(deck.slides, 1):
        root = deck.xml(part)
        titles = [s for s in root.iter(f"{{{P}}}sp") if placeholder(s) in ("title", "ctrTitle")]
        title = " ".join(paragraphs(titles[0])) if titles else ""
        notes: list[str] = []
        for _, kind, target in deck.rels(part):
            if kind.endswith("/notesSlide") and target in deck.parts:
                for shape in deck.xml(target).iter(f"{{{P}}}sp"):
                    if placeholder(shape) == "body":
                        notes += paragraphs(shape)
        ids = [m.group(1) for m in map(NOTE_ID.match, notes) if m]
        boxes = deck.boxes(part)
        rows.append({"n": n, "title": title, "text": paragraphs(root), "notes": "\n".join(notes),
                     "note_ids": list(dict.fromkeys(ids)), "hidden": root.get("show") in ("0", "false"),
                     "box": box_id(deck, boxes[0]) if boxes else None,
                     "nav": None if not boxes else "off" if box_id(deck, boxes[0], "nav") == "off" else "on"})
    return rows


# ---- build -----------------------------------------------------------------------------------------------------

def load_map(path: Path, questions: Path, slides: int) -> tuple[dict[int, tuple], list[tuple]]:
    """{slide: (id, nav)} and [(after, id, nav)]; nav is "on", "off" or None (not said)."""
    try:
        known = [m.group(1) for m in map(QUESTION_ID.match, questions.read_text(encoding="utf-8-sig").splitlines()) if m]
    except (OSError, UnicodeDecodeError) as e:
        raise DeckError(f"Cannot read the question file (it must be UTF-8 text): {e}") from e
    if not known:
        raise DeckError("The question file has no question ids.")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise DeckError(f"Cannot read the map: {e}") from e
    if not isinstance(data, dict) or not data or set(data) - {"slides", "new"} \
            or not isinstance(data.get("slides", {}), dict) or not isinstance(data.get("new", []), list):
        raise DeckError('The map must be {"slides": {"<n>": "<id>"}, "new": [{"after": <n>, "id": "<id>"}]} and nothing '
                        "else.")

    def check(where: str, qid: object) -> str:
        if not isinstance(qid, str) or (qid != "title" and qid not in known):
            raise DeckError(f"{where}: {qid!r} is not an id in the question file.")
        return qid

    def check_nav(where: str, row: dict) -> str | None:
        if "nav" in row and row["nav"] not in ("on", "off"):
            raise DeckError(f'{where}: "nav" must be "on" or "off".')
        return row.get("nav")

    on: dict[int, tuple] = {}
    for key, qid in data.get("slides", {}).items():
        if not re.fullmatch(r"[0-9]+", key) or not 1 <= int(key) <= slides:
            raise DeckError(f"The deck has no slide {key} (it has {slides}).")
        if int(key) in on:
            raise DeckError(f"Slide {int(key)} is in the map twice.")
        nav = None
        if isinstance(qid, dict):
            if not {"id"} <= set(qid) <= {"id", "nav"}:
                raise DeckError(f'Slide {key}: use "<id>" or {{"id": "<id>", "nav": "off"}}.')
            nav, qid = check_nav(f"Slide {key}", qid), qid["id"]
        on[int(key)] = (check(f"Slide {key}", qid), nav)
    new: list[tuple] = []
    for row in data.get("new", []):
        if not isinstance(row, dict) or set(row) - {"nav"} != {"after", "id"} or type(row["after"]) is not int:
            raise DeckError('Each row of "new" must be {"after": <slide number>, "id": "<id>"}.')
        if not 0 <= row["after"] <= slides:
            raise DeckError(f"The deck has no slide {row['after']} (it has {slides}).")
        where = f"The new slide after slide {row['after']}"
        new.append((row["after"], check(where, row["id"]), check_nav(where, row)))
    if not on and not new:
        raise DeckError("The map is empty: there is nothing to add.")
    return on, new


def properties(qid: str, slide_id: int, nav: str | None) -> str:
    """What the add-in keeps in a box, as it writes it itself (no `nav`: Previous and Next are shown)."""
    rows = [("slide", str(slide_id)), ("qid", json.dumps(qid))] + ([("nav", '"off"')] if nav == "off" else [])
    return "".join(f'<we:property name="{n}" value="{escape(v, {chr(34): "&quot;"})}"/>' for n, v in rows)


def webextension(qid: str, slide_id: int, image_rel: str, nav: str | None) -> str:
    return (f'{HEAD}<we:webextension xmlns:we="{WE}" id="{{{str(uuid.uuid4()).upper()}}}"><we:reference id="{ADDIN_ID}" '
            f'version="{DECK_FORMAT}" store="developer" storeType="Registry"/><we:alternateReferences/><we:properties>'
            f'{properties(qid, slide_id, nav)}</we:properties>'
            f'<we:bindings/><we:snapshot xmlns:r="{R}" r:embed="{image_rel}"/></we:webextension>')


def frame(deck: Deck, shape_id: int, qid: str, box: str, image: str) -> str:
    """The box as PowerPoint writes it: the add-in, and a picture for programs without add-ins. It fills the slide."""
    names = f'id="{shape_id}" name="simple-ars: {escape(qid)}" descr="simple-ars presenter screen, question {escape(qid)}"'
    if qid == "title":
        names = f'id="{shape_id}" name="simple-ars: title" descr="simple-ars presenter screen, title page"'
    place = f'<a:off x="0" y="0"/><a:ext cx="{deck.size[0]}" cy="{deck.size[1]}"/>'
    return (
        f'<mc:AlternateContent xmlns:mc="{MC}" xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><mc:Choice xmlns:we="{WE}" '
        'xmlns:pca="http://schemas.microsoft.com/office/powerpoint/2013/contentapp" Requires="we pca"><p:graphicFrame>'
        f'<p:nvGraphicFramePr><p:cNvPr {names}/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/>'
        f'</p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr><p:xfrm>{place}</p:xfrm><a:graphic><a:graphicData uri="{WE}">'
        f'<we:webextensionref r:id="{box}"/></a:graphicData></a:graphic></p:graphicFrame></mc:Choice><mc:Fallback><p:pic>'
        f'<p:nvPicPr><p:cNvPr {names}/><p:cNvPicPr><a:picLocks noGrp="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill>'
        f'<a:blip r:embed="{image}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm>{place}</a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic></mc:Fallback></mc:AlternateContent>')


def picture(deck: Deck) -> str:
    """The placeholder picture's part, added once."""
    data = (HERE / "box.png").read_bytes()
    for name, old in deck.parts.items():
        if name.startswith("ppt/media/") and old == data:
            return name
    name = deck.new_name("ppt/media/simple-ars-box{}.png")
    deck.parts[name] = data
    if deck.content_type(name) != "image/png":
        deck.add_type(name, "image/png")
    return name


def add_box(deck: Deck, part: str, slide_id: int, qid: str, nav: str | None = None) -> None:
    text = deck.text(part)
    end = [m.start() for m in re.finditer(r"</(?:\w+:)?spTree\s*>", text)]
    tree = deck.xml(part).find(f"{{{P}}}cSld/{{{P}}}spTree")
    if tree is None or len(end) != 1:
        raise DeckError(f"This deck has a slide this script can't read ({part}).")
    at = end[0]
    if len(tree) and tree[-1].tag == f"{{{P}}}extLst":  # stays the last item of the list of shapes
        at = max(m.start() for m in re.finditer(r"<(?:\w+:)?extLst\b", text[:at]))
    image = picture(deck)
    box = deck.new_name("ppt/webextensions/webextension{}.xml")
    deck.put(box, "")
    deck.put(box, webextension(qid, slide_id, deck.add_rel(box, f"{R}/image", image), nav))
    deck.add_type(box, WEBEXT_TYPE)
    shape_id = 1 + max((int(i) for i in re.findall(r"<(?:\w+:)?cNvPr\b[^>]*?\sid\s*=\s*[\"'](\d+)", text)), default=1)
    xml = frame(deck, shape_id, qid, deck.add_rel(part, WEBEXT_REL, box), deck.add_rel(part, f"{R}/image", image))
    deck.put(part, text[:at] + xml + text[at:])


def correct_box(deck: Deck, box: str, slide_id: int, qid: str, nav: str | None = None) -> None:
    """Give an existing box its id, slide, version and, when said, nav; its place and size stay."""
    text = deck.text(box)
    text = re.sub(r"<we:reference\b[^>]*>",
                  lambda m: re.sub(r'(\sversion\s*=\s*)("[^"]*"|\'[^\']*\')', rf'\g<1>"{DECK_FORMAT}"', m[0]), text, count=1)
    props = properties(qid, slide_id, nav or box_id(deck, box, "nav"))
    text = re.sub(r"<we:property\b[^>]*\sname\s*=\s*[\"'](?:slide|qid|nav)[\"'][^>]*/>", "", text)
    text = re.sub(r"<we:properties\s*/>", "<we:properties></we:properties>", text)
    text, done = re.subn(r"<we:properties\s*>", lambda m: m[0] + props, text, count=1)
    if not done:
        raise DeckError("A simple-ars box in this deck can't be read. Delete that box in PowerPoint and try again.")
    deck.put(box, text)


def blank_layout(deck: Deck, slide: str) -> str:
    """The empty layout of the design that slide uses; without one, the slide's own layout."""
    own = next((t for _, kind, t in deck.rels(slide) if kind.endswith("/slideLayout")), "")
    if own not in deck.parts:
        raise DeckError(f"This deck has a slide without a layout ({slide}).")
    master = next((t for _, kind, t in deck.rels(own) if kind.endswith("/slideMaster")), "")
    for _, kind, layout in deck.rels(master) if master in deck.parts else []:
        if kind.endswith("/slideLayout") and layout in deck.parts and deck.xml(layout).get("type") == "blank":
            return layout
    return own


def add_slide(deck: Deck, after: int, before_id: int | None, qid: str, nav: str | None = None) -> int:
    """A new empty slide with a box, after the slide with the id before_id (None: at the front). Returns its id."""
    if not deck.slides:
        raise DeckError("This deck has no slides.")
    layout = blank_layout(deck, deck.slides[max(after, 1) - 1][1])
    text = deck.text(deck.main)
    first = re.search(r"<(\w+:)?sldIdLst\b[^>]*>", text)
    last = re.search(r"</(?:\w+:)?sldIdLst\s*>", text)
    items = {int(attr(m[0], "id") or 0): m for m in re.finditer(r"<(?:\w+:)?sldId\s[^>]*?/>", text)
             if first and last and first.end() <= m.start() < last.start()}
    if not first or not items or (before_id is not None and before_id not in items):
        raise DeckError("This deck's list of slides can't be read.")
    ids = list(items)
    slide_id = max([255, *ids]) + 1
    part = deck.new_name("ppt/slides/slide{}.xml")
    deck.put(part, f'{HEAD}<p:sld xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" '
                   'name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
                   '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr>'
                   "<a:masterClrMapping/></p:clrMapOvr></p:sld>")
    deck.add_type(part, SLIDE_TYPE)
    deck.add_rel(part, f"{R}/slideLayout", layout)
    link = deck.add_rel(deck.main, f"{R}/slide", part)
    row = f'<p:sldId xmlns:p="{P}" xmlns:r="{R}" id="{slide_id}" r:id="{link}"/>'
    at = items[before_id].end() if before_id is not None else first.end()
    text = text[:at] + row + text[at:]
    # PowerPoint's sections list every slide again
    sections = re.search(r"<(\w+):sectionLst\b.*?</\1:sectionLst\s*>", text, re.S)
    if sections:
        prefix, block = sections[1], sections[0]
        mark = rf"<{prefix}:sldId\s[^>]*?/>"
        rows = list(re.finditer(mark, block))
        near = next((m for m in rows if before_id is not None and attr(m[0], "id") == str(before_id)), None)
        spot = near.end() if near else rows[0].start() if rows else None
        if spot is not None:
            block = block[:spot] + f'<{prefix}:sldId id="{slide_id}"/>' + block[spot:]
            text = text[:sections.start()] + block + text[sections.end():]
    deck.put(deck.main, text)
    add_box(deck, part, slide_id, qid, nav)
    return slide_id


def check_result(path: Path, deck: Deck, expected: list[tuple]) -> None:
    """Open the written file again: untouched parts are the same, links lead somewhere, the boxes are where they
    should be."""
    again = Deck(path)
    changed = {n for n, data in again.parts.items() if deck.original.get(n) != data}
    if set(deck.original) - set(again.parts) or again.parts != deck.parts:
        raise DeckError("The new deck came out wrong; nothing was saved.")
    for name in changed:
        if name.endswith((".xml", ".rels")):
            again.xml(name)
        if name.endswith(".rels"):
            folder, base = posixpath.split(name)
            for _, _, target in again.rels(posixpath.join(posixpath.dirname(folder), base[:-5])):
                if target not in again.parts and target in deck.parts:
                    raise DeckError("The new deck came out wrong; nothing was saved.")
    if [(row["box"], row["nav"]) for row in list_slides(again)] != expected:
        raise DeckError("The new deck came out wrong; nothing was saved.")


def build(source: Path, map_path: Path, questions: Path, out: Path) -> list[dict]:
    if out.suffix.lower() != ".pptx":
        raise DeckError("The new deck's name must end in .pptx.")
    if out.exists():
        raise DeckError(f"{out.name} already exists; choose another name (the original is never written over).")
    deck = Deck(source)
    on, new = load_map(map_path, questions, len(deck.slides))
    now = [(row["box"], row["nav"]) for row in list_slides(deck)]
    for n, (qid, nav) in on.items():
        slide_id, part = deck.slides[n - 1]
        boxes = deck.boxes(part)
        if len(boxes) > 1:
            raise DeckError(f"Slide {n} has more than one simple-ars box. Delete the extra ones in PowerPoint first.")
        if boxes:
            correct_box(deck, boxes[0], slide_id, qid, nav)
        else:
            add_box(deck, part, slide_id, qid, nav)
        now[n - 1] = (qid, nav or now[n - 1][1] or "on")
    order: list[tuple] = []
    for n in range(len(deck.slides) + 1):
        if n:
            order.append(now[n - 1])
        last = deck.slides[n - 1][0] if n else None
        for after, qid, nav in new:
            if after == n:
                last = add_slide(deck, n, last, qid, nav)
                order.append((qid, nav or "on"))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for info in deck.infos:
                z.writestr(info, deck.parts[info.filename])
            for name in deck.parts.keys() - deck.original.keys():
                z.writestr(name, deck.parts[name])
        check_result(tmp, deck, order)
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    return [{"n": n, "box": qid, "nav": nav} for n, (qid, nav) in enumerate(order, 1) if qid is not None]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # slide text in any language, also where the system's code page lacks it
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="add_boxes.py", description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="the deck's slides as JSON")
    p_list.add_argument("deck", type=Path)
    p_list.add_argument("-o", "--output", type=Path, help="write the list to this .json file (UTF-8), not the screen")
    p_build = sub.add_parser("build", help="write a copy of the deck with simple-ars boxes")
    p_build.add_argument("deck", type=Path)
    p_build.add_argument("map", type=Path)
    p_build.add_argument("--questions", type=Path, required=True)
    p_build.add_argument("-o", "--output", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "list":
            text = json.dumps(list_slides(Deck(args.deck)), ensure_ascii=False, indent=1)
            if args.output is None:
                print(text)
                return 0
            if args.output.suffix.lower() != ".json":  # never over the deck by mistake
                raise DeckError("The list's file name must end in .json.")
            try:
                args.output.write_text(text + "\n", encoding="utf-8")
            except OSError as e:
                raise DeckError(f"Cannot write the list: {e}") from e
            print(f"Wrote {args.output}", file=sys.stderr)
            return 0
        print(json.dumps(build(args.deck, args.map, args.questions, args.output), ensure_ascii=False))
        print(f"Wrote {args.output}", file=sys.stderr)
        return 0
    except DeckError as e:
        print(f"add_boxes.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
