import shutil
from pathlib import Path

import pytest

from simple_ars_console import trash


@pytest.fixture(autouse=True)
def fake_trash(tmp_path_factory, monkeypatch):
    """Tests never touch the real Trash or Recycle Bin: a deleted folder goes to a scratch folder instead."""
    bin_dir = tmp_path_factory.mktemp("trash")
    moved: list[Path] = []

    def move(path):
        moved.append(Path(path))
        shutil.move(str(path), str(bin_dir / f"{len(moved)}-{Path(path).name}"))

    monkeypatch.setattr(trash, "send2trash", move)
    return moved
