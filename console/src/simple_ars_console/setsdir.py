"""The question sets folder the teacher chooses in Settings: which folders may be chosen, and moving the sets
from the current folder into the new one.

Nothing already in the new folder is overwritten: an item whose name (in any spelling of capitals) is taken
there stays where it is and is listed; a folder in both is merged item by item. On the same disk items are
moved; to another disk (or a synced folder on one) each is copied, checked against the original (same size and
bytes), and only then is the original moved to the system's trash."""
from __future__ import annotations

import filecmp
import os
import shutil
import sys
from pathlib import Path

from . import trash


def _key(path: Path, platform: str = sys.platform) -> str:
    """A resolved path for comparing: macOS and Windows file names ignore capitals."""
    text = str(Path(path).resolve())
    return text.casefold() if platform in ("darwin", "win32") else text


def problem(current: Path, target: Path, platform: str = sys.platform) -> str | None:
    """Why `target` cannot become the question sets folder, or None."""
    if not Path(target).is_absolute():
        return "The folder must be given as a full path."
    if not Path(target).is_dir():
        return "There is no such folder."
    cur, new = Path(_key(current, platform)), Path(_key(target, platform))
    if cur == new:
        return "This is already the question sets folder."
    if new.is_relative_to(cur):
        return "The folder is inside the current question sets folder."
    if cur.is_relative_to(new):
        return "The folder holds the current question sets folder."
    return None


def same_volume(a: Path, b: Path) -> bool:
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def same_files(original: Path, copy: Path) -> bool:
    """The copy has every file of the original with the same size and bytes."""
    if original.is_file():
        return (copy.is_file() and original.stat().st_size == copy.stat().st_size
                and filecmp.cmp(original, copy, shallow=False))
    if not copy.is_dir():
        return False
    for folder, _dirs, files in os.walk(original):
        rel = Path(folder).relative_to(original)
        if not (copy / rel).is_dir():
            return False
        for name in files:
            if not same_files(Path(folder) / name, copy / rel / name):
                return False
    return True


def _names(folder: Path) -> list[str]:
    try:
        return sorted(n for n in os.listdir(folder) if not n.startswith("."))
    except OSError:
        return []


def _remove_copy(copy: Path) -> None:
    if copy.is_dir() and not copy.is_symlink():
        shutil.rmtree(copy, ignore_errors=True)
    else:
        copy.unlink(missing_ok=True)


def _carry(src: Path, dst: Path, same: bool) -> str | None:
    """Move one item; a reason when it stays where it was."""
    if same:
        try:
            os.replace(src, dst)
        except OSError as e:
            return str(e) or type(e).__name__
        return None
    try:
        if src.is_dir() and not src.is_symlink():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    except OSError as e:
        _remove_copy(dst)
        return f"it could not be copied ({e})"
    if not same_files(src, dst):
        _remove_copy(dst)
        return "the copy was not the same as the original"
    try:
        trash.move(src)
    except Exception as e:  # never delete for good instead
        _remove_copy(dst)
        return f"the original could not be moved to the trash ({e})"
    return None


def move_all(current: Path, target: Path) -> tuple[int, list[str]]:
    """Move everything in `current` (names starting with "." stay) into `target`. Returns (items moved,
    sentences about the items left in the old folder)."""
    same = same_volume(current, target)
    moved, left = 0, []

    def walk(src_dir: Path, dst_dir: Path, rel: str) -> None:
        nonlocal moved
        taken = {n.casefold(): n for n in _names(dst_dir)}
        for name in _names(src_dir):
            src, shown = src_dir / name, f"{rel}{name}"
            there = taken.get(name.casefold())
            if there is not None:
                if src.is_dir() and not src.is_symlink() and (dst_dir / there).is_dir():
                    walk(src, dst_dir / there, f"{shown}/")
                    try:
                        src.rmdir()  # only when everything in it moved
                    except OSError:
                        pass
                else:
                    left.append(f'"{shown}" stays in the old folder: the new folder already has "{rel}{there}".')
                continue
            reason = _carry(src, dst_dir / name, same)
            if reason:
                left.append(f'"{shown}" stays in the old folder: {reason}.')
            else:
                moved += 1

    walk(Path(current), Path(target), "")
    return moved, left


def folder_command(path: Path, platform: str = sys.platform) -> list[str]:
    """The program that shows a folder in Finder, Explorer or the file manager."""
    program = "open" if platform == "darwin" else "explorer" if platform == "win32" else "xdg-open"
    return [program, str(path)]
