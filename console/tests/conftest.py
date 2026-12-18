import shutil
from pathlib import Path

import pytest

from simple_ars_console import classrun, trash
from simple_ars_console.settings import Settings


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


@pytest.fixture(autouse=True)
def default_engine_port_is_free(monkeypatch):
    """The default engine port (8000) may be taken on the machine running the tests, and a fake engine binds it:
    a Settings made without an engine_port gets a free one. Tests that care about 8000 say it themselves."""
    init = Settings.__init__

    def made(self, *args, **kw):
        init(self, *args, **kw)
        if "engine_port" not in kw and not args:
            self.engine_port = classrun.free_port()

    monkeypatch.setattr(Settings, "__init__", made)
