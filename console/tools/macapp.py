"""Build the macOS app of the console: assemble "Simple-ARS Console.app", sign it, have Apple
notarize it, and put it in the Mac zip.

Called by tools/release.py. Needs a Mac with one "Developer ID Application" identity in the keychain
(or SIGN_IDENTITY set to its name) and a notarytool keychain profile (NOTARY_PROFILE, default
careactive-notary; made once with `xcrun notarytool store-credentials`). No Apple ID, password or
email is kept in this repository.
"""

from __future__ import annotations

import io
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

# Left out of app/ in the teacher zips: not needed to run anything.
EXCLUDE = (".github", ".superpowers", "site", "variants", "tests", "console/tests", "docs/muse-space",
           "docs/superpowers", "tools/site", "CLAUDE.md")
APP_NAME = "Simple-ARS Console"
BUNDLE_ID = "ai.careactive.simple-ars-console"
EXECUTABLE = "simple-ars-console"
MIN_MACOS = "12.0"
DEFAULT_PROFILE = "careactive-notary"
LAUNCHER_DIR = "console/launchers/macos"
IDENTITY = re.compile(r'"(Developer ID Application:[^"]*)"')


class MacError(Exception):
    """A problem with the Mac build, in plain words for the person running the release."""


@dataclass(frozen=True)
class Signing:
    identity: str
    profile: str


def excluded(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in EXCLUDE)


def repo_files(commit: str, root: Path) -> dict[str, tuple[bytes, int]]:
    """Every file of `commit` that goes into app/ (minus EXCLUDE): {path: (bytes, mode 0o755 or 0o644)}."""
    archive = subprocess.run(["git", "archive", "--format=tar", commit], cwd=root, check=True,
                             capture_output=True).stdout
    out: dict[str, tuple[bytes, int]] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            if member.isfile() and not excluded(member.name):
                out[member.name] = (tar.extractfile(member).read(), 0o755 if member.mode & 0o111 else 0o644)
    return out


def _write(path: Path, data: bytes, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


def check_signing(run=subprocess.run, env: Mapping[str, str] = os.environ, platform: str = sys.platform) -> Signing:
    """The signing identity and notary profile to use, or MacError saying what is missing."""
    if platform != "darwin":
        raise MacError("the Mac app can only be built and signed on a Mac (macOS).")
    profile = env.get("NOTARY_PROFILE") or DEFAULT_PROFILE
    identity = env.get("SIGN_IDENTITY")
    if not identity:
        out = run(["security", "find-identity", "-v", "-p", "codesigning"], capture_output=True, text=True).stdout
        found = sorted(set(IDENTITY.findall(out)))
        if not found:
            raise MacError('no "Developer ID Application" identity in the keychain. Install the certificate, '
                           "or set SIGN_IDENTITY to its name.")
        if len(found) > 1:
            raise MacError('several "Developer ID Application" identities in the keychain; set SIGN_IDENTITY to '
                           "the one to use:\n  " + "\n  ".join(found))
        identity = found[0]
    r = run(["xcrun", "notarytool", "history", "--keychain-profile", profile], capture_output=True, text=True)
    if r.returncode != 0:
        raise MacError(f"the notary profile {profile!r} does not work ({(r.stderr or r.stdout).strip()[:300]}). "
                       f"Make it with `xcrun notarytool store-credentials {profile}`, or set NOTARY_PROFILE.")
    return Signing(identity, profile)


def assemble_app(files: dict[str, tuple[bytes, int]], version: str, build_number: str, build: str,
                 out_dir: Path) -> Path:
    """Write out_dir/Simple-ARS Console.app from the repository `files` and the two launcher files."""
    for name in ("start.command", EXECUTABLE):
        if f"{LAUNCHER_DIR}/{name}" not in files:
            raise MacError(f"{LAUNCHER_DIR}/{name} is missing from the release commit; the app cannot be built.")
    app = Path(out_dir) / f"{APP_NAME}.app"
    if app.exists():
        shutil.rmtree(app)
    contents = app / "Contents"
    for rel, (data, mode) in files.items():
        _write(contents / "Resources" / "app" / rel, data, mode)
    _write(contents / "Resources" / "start.command", files[f"{LAUNCHER_DIR}/start.command"][0], 0o755)
    _write(contents / "MacOS" / EXECUTABLE, files[f"{LAUNCHER_DIR}/{EXECUTABLE}"][0], 0o755)
    info = {
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleExecutable": EXECUTABLE,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": build_number,
        "CFBundleDevelopmentRegion": "en",
        "LSMinimumSystemVersion": MIN_MACOS,
        "NSHumanReadableCopyright": f"© {date.today().year} Care Active Corp.",
    }
    _write(contents / "Info.plist", plistlib.dumps(info), 0o644)
    _write(contents / "Resources" / "app" / "console-build", (build + "\n").encode(), 0o644)
    return app


def sign_and_notarize(app: Path, signing: Signing, run=subprocess.run) -> None:
    """Sign the app, send it to Apple, wait for "Accepted", staple the ticket, and check Gatekeeper."""
    def step(cmd: list[str], what: str) -> subprocess.CompletedProcess:
        r = run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise MacError(f"{what} failed: {(r.stderr or r.stdout).strip()[:500]}")
        return r

    step(["codesign", "--force", "--timestamp", "--options", "runtime", "--sign", signing.identity, str(app)],
         "signing the app")
    step(["codesign", "--verify", "--strict", str(app)], "checking the signature")
    with tempfile.TemporaryDirectory(prefix="simple-ars-notarize-") as tmp:
        zip_path = Path(tmp) / f"{app.stem}.zip"
        step(["ditto", "-c", "-k", "--keepParent", str(app), str(zip_path)], "zipping the app for Apple")
        print("Notarizing (this takes a few minutes)…", flush=True)
        r = run(["xcrun", "notarytool", "submit", str(zip_path), "--keychain-profile", signing.profile,
                 "--wait", "--output-format", "json"], capture_output=True, text=True)
    try:
        result = json.loads(r.stdout)
    except ValueError:
        result = {}
    if not isinstance(result, dict):
        result = {}
    sub_id = result.get("id")
    if r.returncode != 0 or not sub_id:  # no submission was made: show the tool's own message
        raise MacError(f"notarizing could not start or finish: {(r.stderr or r.stdout).strip()[:500]}")
    # notarytool exits 0 even when Apple says "Invalid", so the status is what counts.
    if result.get("status") != "Accepted":
        raise MacError(f"Apple did not accept the app (status {result.get('status', 'unknown')}, id {sub_id}). "
                       f"See why with: xcrun notarytool log {sub_id} --keychain-profile {signing.profile}")
    step(["xcrun", "stapler", "staple", str(app)], "stapling the notarization ticket")
    step(["spctl", "--assess", "--type", "execute", "-v", str(app)], "the Gatekeeper check")


def make_mac_zip(app: Path, pages: list[tuple[str, bytes]], version: str, out_dir: Path,
                 run=subprocess.run) -> Path:
    """out_dir/simple-ars-console-<version>-mac.zip: the app and the quick-start pages in one folder,
    simple-ars-console/ (no version: Archive Utility names the unzipped folder after it)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = "simple-ars-console"
    out = out_dir / f"simple-ars-console-{version}-mac.zip"
    out.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="simple-ars-maczip-") as tmp:
        stage = Path(tmp) / name
        stage.mkdir()
        r = run(["ditto", str(app), str(stage / app.name)], capture_output=True, text=True)
        if r.returncode != 0:
            raise MacError(f"copying the app failed: {(r.stderr or r.stdout).strip()[:300]}")
        for fname, data in pages:
            (stage / fname).write_bytes(data)
        r = run(["ditto", "-c", "-k", "--keepParent", "--norsrc", "--noextattr", str(stage), str(out)], capture_output=True, text=True)
        if r.returncode != 0:
            raise MacError(f"making the zip failed: {(r.stderr or r.stdout).strip()[:300]}")
    return out


def build_mac(commit: str, version: str, out_dir: Path, root: Path, signing: Signing,
              pages: list[tuple[str, bytes]], run=subprocess.run) -> Path:
    """The signed, notarized Mac zip of `commit`. `pages` are the quick-start HTML pages to put beside the app."""
    short = subprocess.run(["git", "rev-parse", "--short=7", commit], cwd=root, check=True,
                           capture_output=True, text=True).stdout.strip()
    number = subprocess.run(["git", "rev-list", "--count", commit], cwd=root, check=True,
                            capture_output=True, text=True).stdout.strip()
    files = repo_files(commit, root)
    with tempfile.TemporaryDirectory(prefix="simple-ars-macapp-") as tmp:
        app = assemble_app(files, version, number, f"{version}-{short}", Path(tmp))
        sign_and_notarize(app, signing, run)
        return make_mac_zip(app, pages, version, Path(out_dir), run)
