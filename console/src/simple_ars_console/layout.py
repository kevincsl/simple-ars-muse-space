"""Moving the question sets of earlier console versions into the folder layout, once.

Earlier versions kept each set in its own folder: `sets/<stem>/<stem>.yaml` with `figures/<stem>/` and
`logos/` next to it. That is already the new layout inside a folder named `<stem>`, so moving a set means
carrying it from that folder to the top (`setmoves.carry`: pictures follow, logos with the clash rule)."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import setmoves, setpaths
from .sets import SetStore

_OLD_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
_JUNK = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})  # written by Finder and Explorer, never the teacher's


def _old_sets(sets_dir: Path) -> list[str]:
    try:
        names = sorted(os.listdir(sets_dir))
    except OSError:
        return []
    return [n for n in names
            if _OLD_NAME.fullmatch(n) and n not in setpaths.RESERVED
            and (sets_dir / n).is_dir() and not (sets_dir / n).is_symlink()
            and (sets_dir / n / f"{n}.yaml").is_file()]


def _remove_if_empty(folder: Path) -> None:
    """rmdir only; Finder and Explorer files alone do not keep a folder."""
    try:
        names = os.listdir(folder)
    except OSError:
        return
    if any(n not in _JUNK for n in names):
        return
    try:
        for n in names:
            (folder / n).unlink()
        folder.rmdir()
    except OSError:
        pass


def migrate_old_layout(sets_dir: Path, backups: Path) -> list[str]:
    """Move every old-layout set to the top of `sets_dir`. Returns problems in English, one per item left in
    place; a second call finds nothing and returns []."""
    sets_dir, backups = Path(sets_dir), Path(backups)
    problems: list[str] = []
    for stem in _old_sets(sets_dir):
        files, _ = SetStore._scan(sets_dir)
        taken = {os.path.splitext(n)[0] + ".yaml" for n in files}
        new = setpaths.unique(stem, taken, ".yaml")
        old = sets_dir / stem
        try:
            setmoves.carry(old / f"{stem}.yaml", sets_dir, new)
        except (ValueError, OSError) as e:
            problems.append(f'The question set "{stem}" could not be moved out of its folder "{stem}" '
                            f"({e}), so it stays there.")
            continue
        if new != stem:
            setmoves.move_backup_folder(backups / stem, backups / new)
        for d in (old / "figures" / stem, old / "figures", old / "logos", old):
            _remove_if_empty(d)
        if old.exists():
            problems.append(f'The question set "{stem}" was moved, but its old folder "{stem}" still holds other '
                            "files, so the folder was left in place.")
    return problems
