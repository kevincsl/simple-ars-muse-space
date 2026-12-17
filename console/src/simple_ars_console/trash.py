"""Deleting from the console moves things to the system's trash (Trash on macOS, Recycle Bin on Windows), so a
teacher can put them back from there. Nothing the console deletes is removed for good."""

from __future__ import annotations

import sys
from pathlib import Path

from send2trash import send2trash


def kind(platform: str = sys.platform) -> str:
    """What the system calls its trash, for the page's wording: mac, windows or other."""
    return "windows" if platform == "win32" else "mac" if platform == "darwin" else "other"


def move(path: Path) -> None:
    """Move a file or folder to the system's trash. Raises when that is not possible (never deletes instead)."""
    send2trash(str(path))
