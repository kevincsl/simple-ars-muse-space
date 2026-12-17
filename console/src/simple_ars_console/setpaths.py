"""Names, ids and paths for question set folders."""
from __future__ import annotations

import os
import re
from pathlib import Path

RESERVED = frozenset({"figures", "logos"})
_BAD_CHARS = '/\\:*?"<>|'
_WINDOWS = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}


def _has_control(s: str) -> bool:
    return any(ord(c) < 32 or ord(c) == 127 for c in s)


def name_problem(name: str) -> str | None:
    """None when the name is allowed, else a plain English sentence."""
    if not name or not name.strip():
        return "A name cannot be empty"
    if _has_control(name):
        return "A name cannot contain control characters"
    for c in _BAD_CHARS:
        if c in name:
            return f'A name cannot contain "{c}"'
    if name in (".", ".."):
        return f'"{name}" is not a usable name'
    if name.startswith("."):
        return 'A name cannot start with "."'
    if name.endswith(" ") or name.endswith("."):
        return "A name cannot end with a space or a dot"
    if name.casefold() in RESERVED:
        return f'"{name}" is kept for the app'
    if name.split(".")[0].strip().casefold() in _WINDOWS:
        return f'"{name}" is a reserved name on Windows'
    return None


def title_name(title: str) -> str:
    """File-name base made from a question set title."""
    s = "".join(c for c in title if c not in _BAD_CHARS and not _has_control(c))
    s = re.sub(r" {2,}", " ", s.replace("\t", " "))
    s = s.strip().lstrip(". ")
    s = s[:60].rstrip(". ")
    if not s:
        return "set"
    if name_problem(s):
        s = (s[:56].rstrip(". ") or "set") + "-set"
    return s


def unique(base: str, taken: set[str], suffix: str = "") -> str:
    low = {t.casefold() for t in taken}
    name, n = base, 1
    while (name + suffix).casefold() in low:
        n += 1
        name = f"{base}-{n}"
    return name


def split_id(set_id: str) -> tuple[str, str]:
    folder, _, name = set_id.rpartition("/")
    return folder, name


def join(folder: str, name: str) -> str:
    return f"{folder}/{name}" if folder else name


def is_link(entry) -> bool:
    """A symlink or (Windows) junction: an os.DirEntry or a path. Links inside the question sets folder are
    never listed or followed."""
    try:
        if entry.is_symlink():
            return True
        if isinstance(entry, os.DirEntry):
            junction = getattr(entry, "is_junction", None)
            return bool(junction and junction())
        return bool(getattr(os.path, "isjunction", lambda _p: False)(entry))
    except OSError:
        return True


def unsafe_part(part: str) -> bool:
    """A path part the console never follows. Looser than name_problem: a name the console would not give a
    new item (trailing space or dot, CON, ...) is still safe to read, list and fix."""
    return (not part or part in (".", "..") or part.startswith(".") or any(c in part for c in "/\\:")
            or _has_control(part) or part.casefold() in RESERVED)


def resolve(root: Path, rel: str) -> Path:
    if rel == "":
        return root
    if "\\" in rel:
        raise KeyError(rel)
    for part in rel.split("/"):
        if unsafe_part(part):
            raise KeyError(rel)
    path = root.joinpath(*rel.split("/"))
    base = root.resolve()
    if not path.resolve().is_relative_to(base):
        raise KeyError(rel)
    return path
