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
import unicodedata
from pathlib import Path

from . import trash


def _key(path: Path, platform: str = sys.platform) -> Path:
    """A resolved path for comparing: NFC (macOS may give names as NFD), and macOS and Windows file names
    ignore capitals."""
    text = unicodedata.normalize("NFC", str(Path(path).resolve()))
    return Path(text.casefold() if platform in ("darwin", "win32") else text)


def _name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def problem(current: Path, target: Path, data: Path | None = None, allowed: Path | None = None,
            platform: str = sys.platform) -> str | None:
    """Why `target` cannot become the question sets folder, or None. The console's data folder and anything in
    it are refused, except `allowed` (the default `<data>/sets`)."""
    if not Path(target).is_absolute():
        return "The folder must be given as a full path."
    if not Path(target).is_dir():
        return "There is no such folder."
    cur, new = _key(current, platform), _key(target, platform)
    if cur == new:
        return "This is already the question sets folder."
    if new.is_relative_to(cur):
        return "The folder is inside the current question sets folder."
    if cur.is_relative_to(new):
        return "The folder holds the current question sets folder."
    if data is not None and new.is_relative_to(_key(data, platform)) \
            and not (allowed is not None and new == _key(allowed, platform)):
        return "The folder is inside the console's own data folder."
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
    """Remove a copy this move made (never anything that was there before)."""
    if copy.is_dir() and not copy.is_symlink():
        shutil.rmtree(copy, ignore_errors=True)
    else:
        copy.unlink(missing_ok=True)


_exists = os.path.lexists  # a module name so tests can play a sync client adding a file just after the check
TAKEN = "the new folder already has an item with that name"


def _move_here(src: Path, dst: Path) -> None:
    """Move on the same disk without replacing anything at `dst` (FileExistsError when it is taken)."""
    if src.is_file() and not src.is_symlink():
        try:
            os.link(src, dst)  # fails when dst exists, on every system
        except FileExistsError:
            raise
        except OSError:  # a disk without hard links: rename right after the check
            if _exists(dst):
                raise FileExistsError(dst) from None
            os.rename(src, dst)
            return
        os.unlink(src)
        return
    if _exists(dst):
        raise FileExistsError(dst)
    os.rename(src, dst)  # a folder: Windows refuses a taken name; elsewhere only an empty folder could be replaced


def _copy_new(src: Path, dst: Path, made: list[Path]) -> None:
    """Copy to a name that must still be free; FileExistsError (with nothing made) when it is taken. `dst` is
    added to `made` as soon as this call has created it."""
    if src.is_dir() and not src.is_symlink():
        os.mkdir(dst)
        made.append(dst)
        shutil.copytree(src, dst, dirs_exist_ok=True)
        shutil.copystat(src, dst)
    else:
        with open(src, "rb") as fin:
            with open(dst, "xb") as fout:
                made.append(dst)
                shutil.copyfileobj(fin, fout)
        shutil.copystat(src, dst)


def _carry(src: Path, dst: Path, same: bool) -> str | None:
    """Move one item; a reason when it stays where it was."""
    if _exists(dst):
        return TAKEN
    if same:
        try:
            _move_here(src, dst)
        except FileExistsError:
            return TAKEN
        except OSError as e:
            return str(e) or type(e).__name__
        return None
    made: list[Path] = []
    try:
        _copy_new(src, dst, made)
    except OSError as e:
        if not made:  # nothing of ours is there: leave whatever is at dst alone
            return TAKEN if isinstance(e, FileExistsError) else f"it could not be copied ({e})"
        _remove_copy(dst)
        return f"it could not be copied ({e})"
    try:
        ok = same_files(src, dst)
    except OSError as e:
        _remove_copy(dst)
        return f"the copy could not be checked ({e})"
    if not ok:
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
        taken = {_name_key(n): n for n in _names(dst_dir)}
        for name in _names(src_dir):
            src, shown = src_dir / name, f"{rel}{name}"
            try:
                there = taken.get(_name_key(name))
                if there is not None:
                    if src.is_dir() and not src.is_symlink() and (dst_dir / there).is_dir():
                        walk(src, dst_dir / there, f"{shown}/")
                        try:
                            src.rmdir()  # only when everything in it moved
                        except OSError:
                            pass
                    else:
                        left.append(f'"{shown}" stays in the old folder: the new folder already has '
                                    f'"{rel}{there}".')
                    continue
                reason = _carry(src, dst_dir / name, same)
            except OSError as e:  # anything unexpected: this item stays, the others still move
                reason = str(e) or type(e).__name__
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
