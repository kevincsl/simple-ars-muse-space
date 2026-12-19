"""Settings › PowerPoint: adds the simple-ars add-in to PowerPoint on Windows, or removes it.

Add downloads the add-in's manifest from the website, checks it, saves it as `<data folder>/powerpoint/manifest.xml`
and registers that file for the current user under `HKCU\\Software\\Microsoft\\Office\\16.0\\WEF\\Developer`
(value name = value = the file's path), the place PowerPoint reads add-ins from. Every other value there whose file
holds this add-in's Id (for example an old test copy) is removed first; Remove takes away every such value and the
file. Values whose file is missing or unreadable are left alone. `install-windows.ps1` on the add-in's page follows
the same rule, so the two agree on "added".

On a Mac the console only links to the instructions (macOS lets only a person put files in PowerPoint's folder).
"""
from __future__ import annotations

import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import httpx

ADDIN_ID = "120D805B-FBC6-47AD-A2C9-394B2A3F5971"
HOME_URL = "https://samsonchen.github.io/simple-ars/powerpoint/"
MANIFEST_URL = "https://samsonchen.github.io/simple-ars/powerpoint/manifest.xml"
REG_PATH = r"Software\Microsoft\Office\16.0\WEF\Developer"
FETCH_TIMEOUT = 15.0


class PowerPointError(Exception):
    """code: "network", "cant_write" (the folder or the registry), or one of manifest_problem()'s codes."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


def platform_name(platform: str | None = None) -> str:
    platform = sys.platform if platform is None else platform
    return {"win32": "windows", "darwin": "mac"}.get(platform, "other")


class Registry:
    """The add-in values under HKCU\\<REG_PATH> (Windows only; winreg is imported when used)."""

    def values(self) -> dict[str, str]:
        import winreg
        found: dict[str, str] = {}
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH)
        except FileNotFoundError:
            return found
        with key:
            i = 0
            while True:
                try:
                    name, value, kind = winreg.EnumValue(key, i)
                except OSError:
                    break
                i += 1
                if kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) and isinstance(value, str):
                    found[name] = value
        return found

    def set(self, name: str, value: str) -> None:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def delete(self, name: str) -> None:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, name)  # exact name, no wildcards
        except FileNotFoundError:
            pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def manifest_problem(data: bytes) -> str | None:
    """None for this add-in's manifest; else "not_xml", "wrong_id" or "wrong_source"."""
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, ValueError):
        return "not_xml"
    ids = [(e.text or "").strip() for e in root if _local(e.tag) == "Id"]
    if not ids or ids[0].upper() != ADDIN_ID:
        return "wrong_id"
    sources = [e.get("DefaultValue") or "" for e in root.iter() if _local(e.tag) == "SourceLocation"]
    if not sources or not all(s.startswith(HOME_URL) for s in sources):
        return "wrong_source"
    return None


def _holds_our_id(path: str, read: Callable[[Path], bytes]) -> bool:
    """True when the file exists, can be read and holds this add-in's Id (as install-windows.ps1 checks)."""
    if not path:
        return False
    try:
        p = Path(path)
        if not p.is_file():
            return False
        text = read(p).decode("utf-8", errors="replace")
    except (OSError, ValueError):
        return False
    return ADDIN_ID.lower() in text.lower()


def ours(reg, read: Callable[[Path], bytes] = Path.read_bytes) -> list[str]:
    """Names of the values whose file (named by the value's name or its data) is this add-in's manifest."""
    return [name for name, value in reg.values().items()
            if name and (_holds_our_id(name, read) or _holds_our_id(value, read))]


def status(reg) -> bool:
    return bool(ours(reg))


def manifest_path(data_dir: Path) -> Path:
    return Path(data_dir) / "powerpoint" / "manifest.xml"


def fetch_manifest(url: str) -> bytes:
    try:
        r = httpx.get(url, timeout=FETCH_TIMEOUT, follow_redirects=True)
    except httpx.HTTPError as e:
        raise PowerPointError("network", str(e)) from None
    if r.status_code != 200:
        raise PowerPointError("network", f"HTTP {r.status_code}")
    return r.content


def _delete_all(reg, names: list[str]) -> None:
    for name in names:
        try:
            reg.delete(name)
        except OSError:
            pass  # one value that cannot be removed does not stop the others (as install-windows.ps1)


def add(data_dir: Path, reg, fetch: Callable[[str], bytes] = fetch_manifest) -> None:
    """Download and check the manifest, then register it (by its absolute path). Nothing is changed when the
    download or check fails, or when the file cannot be written."""
    data = fetch(MANIFEST_URL)
    problem = manifest_problem(data)
    if problem:
        raise PowerPointError(problem)
    path = manifest_path(data_dir).resolve()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)  # as downloaded (UTF-8), unchanged
    except OSError as e:
        raise PowerPointError("cant_write", str(e)) from None
    _delete_all(reg, ours(reg))
    try:
        reg.set(str(path), str(path))
    except OSError as e:
        raise PowerPointError("cant_write", str(e)) from None


def remove(data_dir: Path, reg) -> None:
    _delete_all(reg, ours(reg))
    path = manifest_path(data_dir)
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def powerpoint_running(*, platform: str | None = None, run=subprocess.run) -> bool:
    """True when PowerPoint is open (Windows); always False elsewhere or when tasklist cannot tell."""
    if (sys.platform if platform is None else platform) != "win32":
        return False
    try:
        r = run(["tasklist", "/FI", "IMAGENAME eq POWERPNT.EXE", "/NH", "/FO", "CSV"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return False
    return "powerpnt.exe" in (r.stdout or "").lower()
