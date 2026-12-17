"""Deleting from the console moves things to the system's trash (Trash on macOS, Recycle Bin on Windows), so a
teacher can put them back from there. Nothing the console deletes is removed for good."""

from __future__ import annotations

import sys
from pathlib import Path

from send2trash import send2trash


def kind(platform: str = sys.platform) -> str:
    """What the system calls its trash, for the page's wording: mac, windows or other."""
    return "windows" if platform == "win32" else "mac" if platform == "darwin" else "other"


NO_RECYCLE_BIN = ("this drive has no Recycle Bin (a USB stick, a network or virtual drive), so nothing was deleted; "
                  "delete it in File Explorer if you are sure")


def has_recycle_bin(path: Path) -> bool:
    """False on Windows when the drive holding `path` has no Recycle Bin: send2trash would then delete for good,
    silently (seen on a subst drive, 2026-12-17). Always True elsewhere."""
    if sys.platform != "win32":
        return True
    import ctypes

    class _Info(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]

    info = _Info()
    info.cbSize = ctypes.sizeof(_Info)
    query = ctypes.windll.shell32.SHQueryRecycleBinW
    query.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(_Info)]
    query.restype = ctypes.c_long
    return query(str(path), ctypes.byref(info)) == 0


def move(path: Path) -> None:
    """Move a file or folder to the system's trash. Raises when that is not possible (never deletes instead)."""
    if not has_recycle_bin(path):
        raise OSError(NO_RECYCLE_BIN)
    send2trash(str(path))
