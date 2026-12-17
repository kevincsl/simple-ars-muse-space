"""Names, ids and paths for question set folders."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

RESERVED = frozenset({"figures", "logos"})
_BAD_CHARS = '/\\:*?"<>|'
_WINDOWS = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
WINDOWS_MAX_PATH = 260
TOO_LONG = "the path is too long for Windows (over 260 characters); use shorter folder names or fewer folders"


def long_form(path: Path, platform: str = sys.platform) -> Path:
    """On Windows the `\\\\?\\` form of a path, which is not held to 260 characters (long paths are off by default
    and need an administrator to turn on). Elsewhere the path as given."""
    if platform != "win32":
        return path
    s = os.path.abspath(path)
    if s.startswith("\\\\?\\"):
        return Path(s)
    return Path("\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s)


def os_problem(e: OSError, platform: str = sys.platform) -> str:
    """An OS error as a reason for the page: on Windows a path past 260 characters says so instead of the
    raw "[WinError 3] The system cannot find the path specified"."""
    # 3: path not found, 206: name too long; a folder's limit is 248 (260 less room for an 8.3 file name)
    if platform == "win32" and getattr(e, "winerror", None) in (3, 206) and any(
            isinstance(f, str) and len(f) >= WINDOWS_MAX_PATH - 12 for f in (e.filename, e.filename2)):
        return TOO_LONG
    return str(e) or type(e).__name__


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
