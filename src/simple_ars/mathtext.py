"""LaTeX formulas in question text (`math: true`, decisions.md Q41).

A string is split into plain text and `$...$` formulas (`\\$` is a literal dollar sign). Each formula is converted
to MathML with latex2mathml and kept as a small JSON tree, `[tag, attrs, children]`, limited to MathML Core
elements and harmless attributes. The pages build that tree node by node (no HTML parsing), and the report writes
it back out as escaped MathML. Done once when the question file is loaded.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from latex2mathml.converter import convert

Node = list  # [tag: str, attrs: dict[str, str], children: list[Node | str]]
Segment = dict  # {"t": text} or {"m": Node}

# No displaystyle/scriptlevel: formulas stay inline, one line or a small fraction high (\dfrac draws like \frac),
# so tall rows never push options off the 1280x720 stage.
_COMMON = {"mathvariant", "mathcolor", "mathbackground"}
_MO = {"form", "fence", "separator", "stretchy", "symmetric", "lspace", "rspace", "minsize", "maxsize",
       "largeop", "movablelimits"}
_SPACE = {"width", "height", "depth"}
ALLOWED: dict[str, set[str]] = {
    "math": _COMMON | {"display"},
    **{t: set(_COMMON) for t in ("mrow", "mi", "mn", "mtext", "ms", "msqrt", "mroot", "mstyle", "mphantom",
                                  "merror", "msub", "msup", "msubsup", "semantics", "mtr")},
    "mo": _COMMON | _MO,
    "mspace": _COMMON | _SPACE,
    "mpadded": _COMMON | _SPACE | {"lspace", "voffset"},
    "mfrac": _COMMON | {"linethickness"},
    "munder": _COMMON | {"accentunder"},
    "mover": _COMMON | {"accent"},
    "munderover": _COMMON | {"accent", "accentunder"},
    "mtable": _COMMON | {"columnalign", "rowalign", "columnspacing", "rowspacing", "columnlines", "rowlines",
                         "frame", "framespacing", "equalrows", "equalcolumns"},
    "mtd": _COMMON | {"columnalign", "rowalign", "columnspan", "rowspan"},
    "annotation": {"encoding"},
}
_NS = "{http://www.w3.org/1998/Math/MathML}"
# latex2mathml does not raise on every mistake: a missing argument still gives an <mfrac> with one child, and an
# empty {} an empty <mrow>. These elements need exactly this many non-empty children.
_ARITY = {"mfrac": 2, "msub": 2, "msup": 2, "mroot": 2, "munder": 2, "mover": 2, "msubsup": 3, "munderover": 3,
          "msqrt": 1}
_TEXT_TAGS = {"mi", "mo", "mn", "mtext"}


# Names that LaTeX sets upright with a thin space around them. latex2mathml writes them as plain <mi>, which
# browsers space like a variable ("2xcos(x)"), so _space_functions adds the space: next to a letter, number or
# another group, not next to an operator or bracket (those space themselves), as LaTeX does.
_FUNCTIONS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh",
              "coth", "log", "ln", "lg", "exp", "det", "dim", "ker", "hom", "arg", "deg", "gcd", "Pr"}
_ROWS = {"math", "mrow", "mstyle", "msqrt", "mtd", "mpadded", "mphantom"}


def _thin() -> Node:
    return ["mspace", {"width": "0.1667em"}, []]


def _is_function(node: Any) -> bool:
    if not isinstance(node, list):
        return False
    tag, _, kids = node
    if tag in ("msub", "msup", "msubsup") and kids:
        return _is_function(kids[0])  # \log_2
    return tag == "mi" and len(kids) == 1 and kids[0] in _FUNCTIONS


def _space_functions(node: Any) -> None:
    if not isinstance(node, list):
        return
    tag, _, kids = node
    for kid in kids:
        _space_functions(kid)
    if tag not in _ROWS:
        return  # msub, mfrac ... have a fixed number of children
    out: list[Any] = []
    for i, kid in enumerate(kids):
        if _is_function(kid):
            prev = out[-1] if out else None
            if isinstance(prev, list) and prev[0] not in ("mo", "mspace"):
                out.append(_thin())
            out.append(kid)
            nxt = kids[i + 1] if i + 1 < len(kids) else None
            if isinstance(nxt, list) and nxt[0] != "mo":
                out.append(_thin())
        else:
            out.append(kid)
    kids[:] = out


class _Incomplete(Exception):
    pass


class MathError(ValueError):
    """A formula that can't be shown; the message is plain English."""


def _split(text: str) -> list[tuple[str, str]]:
    """[("t", text) | ("m", latex)]. Raises MathError for an unclosed or empty formula."""
    parts: list[tuple[str, str]] = []
    buf: list[str] = []
    in_math = False
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text) and text[i + 1] == "$" and not in_math:
            buf.append("$")
            i += 2
            continue
        if c == "$":
            if in_math:
                latex = "".join(buf)
                if not latex.strip():
                    raise MathError("empty formula $$")
                parts.append(("m", latex))
            elif buf:
                parts.append(("t", "".join(buf)))
            buf = []
            in_math = not in_math
            i += 1
            continue
        buf.append(c)
        i += 1
    if in_math:
        raise MathError("unclosed $ (write \\$ for a dollar sign)")
    if buf:
        parts.append(("t", "".join(buf)))
    return parts


def has_math(text: str) -> bool:
    """True if the text has an unescaped `$`."""
    return any(c == "$" and (i == 0 or text[i - 1] != "\\") for i, c in enumerate(text))


def _tree(el: ET.Element) -> Node:
    tag = el.tag.removeprefix(_NS)
    if tag not in ALLOWED:
        raise MathError(f"unsupported MathML element <{tag}>")
    if tag in _TEXT_TAGS and el.text and len(el.text) > 1 and el.text[0] == "\\" and el.text[1].isalpha():
        raise MathError(f"unknown LaTeX command {el.text.split('{')[0]}")  # a typo such as \fracc, kept as text
    if tag in _ARITY:
        kids_el = list(el)
        if len(kids_el) != _ARITY[tag] or any(len(k) == 0 and not (k.text or "").strip() and k.tag.endswith("mrow")
                                               for k in kids_el):
            raise _Incomplete
    attrs = {k: v for k, v in el.attrib.items() if k in ALLOWED[tag]}
    kids: list[Any] = [el.text] if el.text else []
    for child in el:
        kids.append(_tree(child))
        if child.tail:
            kids.append(child.tail)
    return [tag, attrs, kids]


def formula(latex: str) -> Node:
    """One LaTeX formula (without the dollars) as an allow-listed MathML tree."""
    if any(ord(c) < 0x20 for c in latex):
        # "\frac" or "\beta" in a double-quoted YAML string became a control character.
        raise MathError("a formula lost its backslash: in YAML double quotes \\f, \\b, \\n, \\t ... are special; "
                        "write formulas in single quotes or without quotes")
    try:
        markup = convert(latex)
        root = ET.fromstring(markup)
    except Exception as e:  # latex2mathml raises many kinds of errors for bad input
        raise MathError(f"cannot read LaTeX: {latex}") from e
    try:
        node = _tree(root)
    except _Incomplete:
        raise MathError(f"incomplete formula: {latex} (a {{}} is empty or missing, e.g. \\frac needs two)") from None
    node[1]["display"] = "inline"
    _space_functions(node)
    return node


def rich(text: str) -> list[Segment]:
    """Text and formulas, in order. A string with no formula is one text segment."""
    return [{"t": v} if k == "t" else {"m": formula(v)} for k, v in _split(text)] or [{"t": ""}]


def to_mathml(node: Node | str) -> str:
    """Escaped MathML markup for a tree from formula()."""
    if isinstance(node, str):
        return escape(node)
    tag, attrs, kids = node
    a = "".join(f" {k}={quoteattr(v)}" for k, v in attrs.items())
    if tag == "math":
        a = ' xmlns="http://www.w3.org/1998/Math/MathML"' + a
    return f"<{tag}{a}>{''.join(to_mathml(k) for k in kids)}</{tag}>"
