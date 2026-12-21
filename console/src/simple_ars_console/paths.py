"""Where the console keeps its files."""

import os
import sys
from pathlib import Path, PurePath, PureWindowsPath

APP = "simple-ars-console"
SUBFOLDERS = ("sets", "backups", "runs", "logs", "bin")


def base_dir(platform: str = sys.platform, env=os.environ, home=None) -> PurePath:
    """The default folder for this platform; nothing is created."""
    home = Path.home() if home is None else home
    if platform == "win32":
        appdata = env.get("APPDATA")
        root = PureWindowsPath(appdata) if appdata else PureWindowsPath(home) / "AppData" / "Roaming"
        return root / APP
    if platform == "darwin":
        return home / "Library" / "Application Support" / APP
    return home / ".local" / "share" / APP


def data_dir(override: str | None = None, platform: str = sys.platform,
             env=os.environ, home=None) -> Path:
    """The data folder (the override, or the default), created with its subfolders."""
    d = Path(override) if override else Path(base_dir(platform, env, home))
    for sub in SUBFOLDERS:
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


# The copies of the core's sample question sets and question-writing rules that the console's wheel
# carries (pyproject.toml, force-include), for installs that are not a source checkout.
BUNDLED = Path(__file__).resolve().parent / "bundled"


def core_checkout() -> Path:
    """The folder the core would sit in if it is a source checkout (editable install or uv run):
    the folder above src/simple_ars/. For a core in site-packages this is not a checkout."""
    import simple_ars
    return Path(simple_ars.__file__).resolve().parents[2]
