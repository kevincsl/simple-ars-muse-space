import io
import os
import stat
import sys
import tarfile
from pathlib import Path

import httpx
import pytest

from simple_ars_console import cloudflared

POSIX = pytest.mark.skipif(sys.platform == "win32", reason="uses a shell-script fake binary")
SCRIPT = b'#!/bin/sh\necho "cloudflared version 2026.1.0 (built today)"\n'


def _exe(data):
    return data / "bin" / ("cloudflared.exe" if sys.platform == "win32" else "cloudflared")


def test_find_prefers_path(tmp_path):
    (tmp_path / "bin").mkdir()
    _exe(tmp_path).write_bytes(b"x")
    assert cloudflared.find(tmp_path, which=lambda n: "/usr/bin/cloudflared") == Path("/usr/bin/cloudflared")


def test_find_data_bin(tmp_path):
    assert cloudflared.find(tmp_path, which=lambda n: None) is None
    (tmp_path / "bin").mkdir()
    _exe(tmp_path).write_bytes(b"x")
    assert cloudflared.find(tmp_path, which=lambda n: None) == _exe(tmp_path)
    assert cloudflared.cloudflared_dir(tmp_path, which=lambda n: None) == tmp_path / "bin"
    assert cloudflared.cloudflared_dir(tmp_path, which=lambda n: "/usr/bin/cloudflared") is None


def test_download_url_each_platform():
    base = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
    assert cloudflared.download_url("win32", "AMD64") == base + "cloudflared-windows-amd64.exe"
    assert cloudflared.download_url("win32", "ARM64") == base + "cloudflared-windows-amd64.exe"
    assert cloudflared.download_url("darwin", "arm64") == base + "cloudflared-darwin-arm64.tgz"
    assert cloudflared.download_url("darwin", "x86_64") == base + "cloudflared-darwin-amd64.tgz"
    assert cloudflared.download_url("linux", "x86_64") == base + "cloudflared-linux-amd64"
    assert cloudflared.download_url("linux", "aarch64") == base + "cloudflared-linux-arm64"
    with pytest.raises(cloudflared.CloudflaredError) as e:
        cloudflared.download_url("linux", "riscv64")
    assert "cloudflared" in str(e.value)


def _tgz(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, content in members:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            t.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _as(monkeypatch, platform, machine):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(cloudflared.platform, "machine", lambda: machine)


@POSIX
def test_download_extracts_tgz_and_checks_version(tmp_path, monkeypatch):
    _as(monkeypatch, "darwin", "arm64")
    body = _tgz([("cloudflared", SCRIPT)])
    client = _client(lambda req: httpx.Response(200, content=body, headers={"content-length": str(len(body))}))
    progress = []
    p = cloudflared.download(tmp_path, lambda d, t: progress.append((d, t)), client=client)
    assert p == tmp_path / "bin" / "cloudflared"
    assert p.read_bytes() == SCRIPT
    assert os.access(p, os.X_OK) and stat.S_IMODE(p.stat().st_mode) == 0o755
    assert progress and progress[-1] == (len(body), len(body))
    assert [f.name for f in (tmp_path / "bin").iterdir()] == ["cloudflared"]


@POSIX
def test_download_plain_binary_linux(tmp_path, monkeypatch):
    _as(monkeypatch, "linux", "x86_64")
    p = cloudflared.download(tmp_path, client=_client(lambda req: httpx.Response(200, content=SCRIPT)))
    assert p.read_bytes() == SCRIPT


@POSIX
def test_tgz_with_unexpected_member_refused(tmp_path, monkeypatch):
    _as(monkeypatch, "darwin", "arm64")
    body = _tgz([("../evil", b"x")])
    with pytest.raises(cloudflared.CloudflaredError):
        cloudflared.download(tmp_path, client=_client(lambda req: httpx.Response(200, content=body)))
    assert not (tmp_path / "evil").exists()
    assert list((tmp_path / "bin").iterdir()) == []


@POSIX
def test_download_failure_gives_hint(tmp_path, monkeypatch):
    _as(monkeypatch, "darwin", "arm64")
    with pytest.raises(cloudflared.CloudflaredError) as e:
        cloudflared.download(tmp_path, client=_client(lambda req: httpx.Response(404)))
    assert "brew install cloudflared" in str(e.value)
    assert list((tmp_path / "bin").iterdir()) == []


@POSIX
def test_binary_without_version_gives_hint(tmp_path, monkeypatch):
    _as(monkeypatch, "linux", "x86_64")
    with pytest.raises(cloudflared.CloudflaredError) as e:
        cloudflared.download(tmp_path, client=_client(
            lambda req: httpx.Response(200, content=b"#!/bin/sh\nexit 3\n")))
    assert "developers.cloudflare.com" in str(e.value)
    assert not (tmp_path / "bin" / "cloudflared").exists()


def test_manual_hint():
    assert "winget install --id Cloudflare.cloudflared" in cloudflared.manual_hint("win32")
    assert "brew install cloudflared" in cloudflared.manual_hint("darwin")


@POSIX
def test_truncated_tgz_gives_hint(tmp_path, monkeypatch):
    _as(monkeypatch, "darwin", "arm64")
    body = _tgz([("cloudflared", SCRIPT * 200)])
    cut = body[: len(body) // 2]
    with pytest.raises(cloudflared.CloudflaredError) as e:
        cloudflared.download(tmp_path, client=_client(lambda req: httpx.Response(200, content=cut)))
    assert "brew install cloudflared" in str(e.value)
    assert list((tmp_path / "bin").iterdir()) == []


@POSIX
def test_size_mismatch_refused(tmp_path, monkeypatch):
    _as(monkeypatch, "linux", "x86_64")
    client = _client(lambda req: httpx.Response(
        200, content=SCRIPT, headers={"content-length": str(len(SCRIPT) + 50)}))
    with pytest.raises(cloudflared.CloudflaredError) as e:
        cloudflared.download(tmp_path, client=client)
    assert "developers.cloudflare.com" in str(e.value)
    assert list((tmp_path / "bin").iterdir()) == []


def test_windows_temp_file_ends_in_exe():
    assert cloudflared._part_suffix("win32").endswith(".exe")
    assert not cloudflared._part_suffix("linux").endswith(".exe")


@POSIX
def test_compressed_answer_is_not_size_checked(tmp_path, monkeypatch):
    import gzip
    _as(monkeypatch, "linux", "x86_64")
    enc = gzip.compress(SCRIPT)
    client = _client(lambda req: httpx.Response(
        200, content=enc, headers={"content-encoding": "gzip", "content-length": str(len(enc))}))
    p = cloudflared.download(tmp_path, client=client)
    assert p.read_bytes() == SCRIPT
