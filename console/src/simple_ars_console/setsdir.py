"""The question sets folder the teacher chooses in Settings: which folders may be chosen, and moving the sets
from the current folder into the new one.

Nothing already in the new folder is overwritten: an item whose name (in any spelling of capitals) is taken
there stays where it is and is listed; a folder in both is merged item by item. Only set files, `figures`,
`logos` and subfolders move; other files (a PDF next to the sets) and links stay, one line per folder. On the same disk items are
moved; to another disk (or a synced folder on one) each is copied, checked against the original (same size and
bytes), and only then is the original moved to the system's trash (deleted, on a drive that has none)."""
from __future__ import annotations

import filecmp
import os
import shutil
import sys
import unicodedata
from pathlib import Path

from . import setpaths, trash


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
    for folder, dirs, files in os.walk(original):
        rel = Path(folder).relative_to(original)
        if not (copy / rel).is_dir():
            return False
        dirs[:] = [n for n in dirs if not setpaths.is_link(Path(folder) / n)]
        for name in files:
            if setpaths.is_link(Path(folder) / name):
                continue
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
        shutil.copytree(src, dst, dirs_exist_ok=True,  # links are never followed or copied
                        ignore=lambda d, names: [n for n in names if setpaths.is_link(Path(d) / n)])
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
    if not trash.has_recycle_bin(src):
        # A drive with no Recycle Bin (a USB stick): the copy is checked, so the original is deleted.
        try:
            if src.is_dir() and not src.is_symlink():
                shutil.rmtree(src)
            else:
                src.unlink()
        except OSError as e:  # the checked copy stays: nothing is lost
            return f"it was copied, but the original could not be deleted ({e})"
        return None
    try:
        trash.move(src)
    except Exception as e:  # never delete for good instead
        _remove_copy(dst)
        return f"the original could not be moved to the trash ({e})"
    return None


_SET_ENDINGS = (".yaml", ".yml")


def _kind(path: Path) -> str:
    """What an item in a folder of sets is: "set" (a set file), "assets" (`figures`, `logos`), "folder" (a
    subfolder) or "other" (any other file, and links, which are never moved or followed)."""
    if setpaths.is_link(path):
        return "other"
    if path.is_dir():
        return "assets" if path.name.casefold() in setpaths.RESERVED else "folder"
    if path.is_file() and path.suffix.casefold() in _SET_ENDINGS:
        return "set"
    return "other"


def move_all(current: Path, target: Path) -> tuple[int, list[str]]:
    """Move the sets in `current` into `target`: at each level only set files (`.yaml`/`.yml`), `figures`,
    `logos` and subfolders (inside a subfolder the same rule; names starting with "." and links stay). On the
    same disk a subfolder whose name is free moves whole; to another disk it is made anew and filled by the same
    rule. Other files stay, one line per folder. Returns (items moved, sentences about what was left)."""
    same = same_volume(current, target)
    moved, left = 0, []

    def where(rel: str) -> str:
        return f'"{rel.rstrip("/")}" in the old folder' if rel else "the old folder"

    def walk(src_dir: Path, dst_dir: Path, rel: str, sets_level: bool) -> None:
        nonlocal moved
        taken = {_name_key(n): n for n in _names(dst_dir)}
        others = False
        for name in _names(src_dir):
            src, shown = src_dir / name, f"{rel}{name}"
            try:
                if setpaths.is_link(src):
                    others = True
                    continue
                kind = _kind(src) if sets_level else ("folder" if src.is_dir() else "set")
                if kind == "other":
                    others = True
                    continue
                inner_sets = kind == "folder" and sets_level
                there = taken.get(_name_key(name))
                if there is not None:
                    if kind in ("folder", "assets") and (dst_dir / there).is_dir() \
                            and not setpaths.is_link(dst_dir / there):
                        walk(src, dst_dir / there, f"{shown}/", inner_sets)
                        try:
                            src.rmdir()  # only when everything in it moved
                        except OSError:
                            pass
                    else:
                        left.append(f'"{shown}" stays in the old folder: the new folder already has '
                                    f'"{rel}{there}".')
                    continue
                if inner_sets and not same:  # made anew on the other disk and filled by the same rule
                    try:
                        os.mkdir(dst_dir / name)
                    except FileExistsError:
                        reason = TAKEN
                    else:
                        walk(src, dst_dir / name, f"{shown}/", True)
                        for d in (dst_dir / name, src):
                            try:
                                d.rmdir()  # the new one when nothing moved into it, the old one when all did
                            except OSError:
                                pass
                        continue
                else:
                    reason = _carry(src, dst_dir / name, same)
            except OSError as e:  # anything unexpected: this item stays, the others still move
                reason = str(e) or type(e).__name__
            if reason:
                left.append(f'"{shown}" stays in the old folder: {reason}.')
            else:
                moved += 1
        if others:
            left.append(f"Other files were left in {where(rel)}.")

    walk(Path(current), Path(target), "", True)
    return moved, left


def folder_command(path: Path, platform: str = sys.platform) -> list[str] | str:
    """The program that shows a folder in Finder, Explorer or the file manager. On Windows a command line with
    the path always in quotes: Explorer takes an unquoted comma as a separator and opens Documents instead
    (`C:\\Sets,2026`). A Windows path can't contain a quote."""
    if platform == "win32":
        return f'explorer "{path}"'
    return ["open" if platform == "darwin" else "xdg-open", str(path)]
