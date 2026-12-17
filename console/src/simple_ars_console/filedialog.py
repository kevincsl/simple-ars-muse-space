"""Open the operating system's own file dialog on this computer and return the chosen path."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


class NoDialog(Exception):
    """There is no file dialog on this system (or it could not be started)."""


def default_start(home: Path | None = None) -> Path:
    home = home or Path.home()
    cf = home / ".cloudflared"
    return cf if cf.is_dir() else home


def default_zip_start(home: Path | None = None) -> Path:
    home = home or Path.home()
    dl = home / "Downloads"
    return dl if dl.is_dir() else home


# kind -> (Windows filter, zenity filters, kdialog filter)
_FILTERS = {
    "config": ("Cloudflare config (*.yml;*.yaml)|*.yml;*.yaml|All files (*.*)|*.*",
               ["Cloudflare config | *.yml *.yaml", "All files | *"],
               "*.yml *.yaml|Cloudflare config\n*|All files"),
    "zip": ("Tunnel file (*.zip)|*.zip|All files (*.*)|*.*",
            ["Tunnel file | *.zip", "All files | *"],
            "*.zip|Tunnel file\n*|All files"),
}

def _applescript_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def choose_file(title: str, start_dir: Path | None, kind: str = "config", *, platform: str = sys.platform,
                run=subprocess.run, which=shutil.which) -> str | None:
    """The chosen absolute path, or None when the teacher cancels. Raises NoDialog when no dialog can be shown."""
    win_filter, zen_filters, kde_filter = _FILTERS[kind]
    start = str(start_dir or default_start())
    kw: dict = dict(capture_output=True, text=True, encoding="utf-8", errors="replace")
    choose = ""
    if platform == "darwin":
        choose = (f"set f to choose file with prompt {_applescript_quote(title)} "
                  f"default location (POSIX file {_applescript_quote(start)}) with invisibles\n"
                  f"return POSIX path of f")
        script = f"tell application (path to frontmost application as text)\n{choose}\nend tell"
        argv = ["osascript", "-e", script]
    elif platform == "win32":
        # A child Python with the system dialog through ctypes (windialog.py): PowerShell took about 20 s to start.
        argv = [sys.executable, "-I", str(Path(__file__).with_name("windialog.py")), title, start, win_filter]
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    elif which("zenity"):
        argv = ["zenity", "--file-selection", f"--title={title}", f"--filename={start.rstrip('/')}/",
                *[f"--file-filter={f}" for f in zen_filters]]
    elif which("kdialog"):
        argv = ["kdialog", "--getopenfilename", start, kde_filter]
    else:
        raise NoDialog("no file dialog (zenity or kdialog) found")
    return _run(argv, choose, platform, run, kw)


def _run(argv: list[str], mac_plain: str, platform: str, run, kw: dict) -> str | None:
    """Run a dialog program: its printed path, or None on Cancel. Raises NoDialog when it cannot be shown."""
    try:
        r = run(argv, **kw)
    except OSError as e:  # includes FileNotFoundError
        raise NoDialog(str(e)) from e
    if r.returncode != 0 and platform == "darwin" and any(c in (r.stderr or "") for c in ("-1743", "-1728", "-1708")):
        # macOS refused browser control (Automation permission): ask again without it; the dialog may open behind.
        try:
            r = run(["osascript", "-e", mac_plain], **kw)
        except OSError as e:
            raise NoDialog(str(e)) from e
    if r.returncode != 0:
        if platform == "darwin":
            if "-128" in (r.stderr or ""):
                return None
            raise NoDialog((r.stderr or "").strip() or "osascript failed")
        if platform == "win32":
            raise NoDialog((r.stderr or "").strip() or "the Windows file dialog failed")
        if r.returncode == 1:
            return None
        raise NoDialog((r.stderr or "").strip() or "file dialog failed")
    out = (r.stdout or "").lstrip("\ufeff").rstrip("\r\n")
    return out or None


def choose_folder(title: str, start_dir: Path | None, *, platform: str = sys.platform,
                  run=subprocess.run, which=shutil.which) -> str | None:
    """The chosen folder's absolute path, or None when the teacher cancels. Raises NoDialog when no dialog can be
    shown."""
    start = str(start_dir or Path.home())
    kw: dict = dict(capture_output=True, text=True, encoding="utf-8", errors="replace")
    choose = ""
    if platform == "darwin":
        choose = (f"set f to choose folder with prompt {_applescript_quote(title)} "
                  f"default location (POSIX file {_applescript_quote(start)})\n"
                  f"return POSIX path of f")
        script = f"tell application (path to frontmost application as text)\n{choose}\nend tell"
        argv = ["osascript", "-e", script]
    elif platform == "win32":
        argv = [sys.executable, "-I", str(Path(__file__).with_name("windialog.py")), title, start, "", "folder"]
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    elif which("zenity"):
        argv = ["zenity", "--file-selection", "--directory", f"--title={title}", f"--filename={start.rstrip('/')}/"]
    elif which("kdialog"):
        argv = ["kdialog", "--getexistingdirectory", start, "--title", title]
    else:
        raise NoDialog("no folder dialog (zenity or kdialog) found")
    path = _run(argv, choose, platform, run, kw)
    if path and platform != "win32":
        path = path.rstrip("/") or "/"  # macOS ends a folder's POSIX path with "/"
    return path
