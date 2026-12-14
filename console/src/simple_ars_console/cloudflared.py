"""Finding cloudflared, and fetching Cloudflare's own release when it is missing."""

import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zlib
from pathlib import Path

import httpx

from simple_ars.tunnel import install_hint

BASE_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
TIMEOUT = httpx.Timeout(30.0, connect=15.0)


class CloudflaredError(Exception):
    """Raised with a message that already tells the user what to do by hand."""


def manual_hint(platform_name: str = sys.platform) -> str:
    return install_hint(platform_name)


def _name(platform_name: str = sys.platform) -> str:
    return "cloudflared.exe" if platform_name == "win32" else "cloudflared"


def find(data: Path, which=shutil.which) -> Path | None:
    """cloudflared on PATH, else the copy in the data folder's bin/."""
    on_path = which("cloudflared")
    if on_path:
        return Path(on_path)
    mine = Path(data) / "bin" / _name()
    return mine if mine.is_file() else None


def cloudflared_dir(data: Path, which=shutil.which) -> Path | None:
    """The folder to add to PATH for child processes; None when PATH already has it."""
    if which("cloudflared"):
        return None
    mine = Path(data) / "bin" / _name()
    return mine.parent if mine.is_file() else None


def download_url(platform_name: str, machine: str) -> str:
    m = machine.lower()
    arm = m in ("arm64", "aarch64")
    amd = m in ("x86_64", "amd64")
    if platform_name == "win32" and (arm or amd):
        # Windows on ARM runs the amd64 build under emulation.
        asset = "cloudflared-windows-amd64.exe"
    elif platform_name == "darwin" and (arm or amd):
        asset = f"cloudflared-darwin-{'arm64' if arm else 'amd64'}.tgz"
    elif platform_name.startswith("linux") and (arm or amd):
        asset = f"cloudflared-linux-{'arm64' if arm else 'amd64'}"
    else:
        raise CloudflaredError(
            f"No cloudflared download for {platform_name} / {machine}. {manual_hint(platform_name)}")
    return BASE_URL + asset


def _part_suffix(platform_name: str) -> str:
    # CreateProcess only runs files that end in .exe
    return ".part.exe" if platform_name == "win32" else ".part"


def _extract_tgz(archive: Path, target: Path) -> None:
    """Write the archive's single `cloudflared` file to target; refuse anything else."""
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        if len(members) != 1 or not members[0].isfile() or members[0].name not in ("cloudflared", "./cloudflared"):
            raise CloudflaredError("The downloaded archive has an unexpected layout.")
        src = tar.extractfile(members[0])
        with open(target, "wb") as out:
            shutil.copyfileobj(src, out)


def _check_version(path: Path) -> None:
    r = subprocess.run([str(path), "--version"], capture_output=True, text=True, timeout=20)
    if r.returncode != 0 or "version" not in (r.stdout + r.stderr).lower():
        raise CloudflaredError("The downloaded file does not run as cloudflared.")


def download(data: Path, progress=None, client: httpx.Client | None = None) -> Path:
    """Fetch the release for this machine into <data>/bin and check that it runs."""
    plat = sys.platform
    url = download_url(plat, platform.machine())
    bin_dir = Path(data) / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    final = bin_dir / _name(plat)
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=TIMEOUT)
    tmp_paths: list[Path] = []

    def temp() -> Path:
        fd, name = tempfile.mkstemp(dir=bin_dir, prefix=".cloudflared-", suffix=_part_suffix(plat))
        os.close(fd)
        tmp_paths.append(Path(name))
        return Path(name)

    try:
        raw = temp()
        with client.stream("GET", url, follow_redirects=True) as resp:
            resp.raise_for_status()
            total = int(resp.headers["content-length"]) if resp.headers.get("content-length") else None
            done = 0
            with open(raw, "wb") as f:
                for chunk in resp.iter_bytes(65536):
                    f.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
            encoded = resp.headers.get("content-encoding", "identity").strip().lower() not in ("", "identity")
            if total is not None and not encoded and done != total:
                raise CloudflaredError("The download ended early.")
        ready = raw
        if url.endswith(".tgz"):
            ready = temp()
            _extract_tgz(raw, ready)
        if plat != "win32":
            ready.chmod(0o755)
        if plat == "darwin":
            try:
                subprocess.run(["xattr", "-d", "com.apple.quarantine", str(ready)],
                               capture_output=True, timeout=20, check=False)
            except (OSError, subprocess.SubprocessError):
                pass  # no quarantine flag to clear, or no xattr tool
        _check_version(ready)
        os.replace(ready, final)
        return final
    except CloudflaredError as e:
        raise CloudflaredError(f"{e} {manual_hint(plat)}") from e
    except (httpx.HTTPError, OSError, EOFError, zlib.error, tarfile.TarError,
            subprocess.SubprocessError) as e:
        raise CloudflaredError(f"Could not get cloudflared ({e}). {manual_hint(plat)}") from e
    finally:
        for p in tmp_paths:
            p.unlink(missing_ok=True)
        if own:
            client.close()
