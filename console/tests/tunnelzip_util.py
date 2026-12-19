"""Helpers that build tunnel zips for tests."""
from __future__ import annotations

import zipfile
from pathlib import Path

ID = "0a1b2c3d-1111-2222-3333-444455556666"
OTHER = "ffffffff-1111-2222-3333-444455556666"
HOST = "room7.example.site"
YML = (f"tunnel: {ID}\ningress:\n  - hostname: {HOST}\n    service: http://127.0.0.1:8000\n"
       "  - service: http_status:404\n").encode()
JSON = ('{"AccountTag":"a","TunnelSecret":"s3cret","TunnelID":"%s"}' % ID).encode()


def make_zip(tmp_path: Path, files: dict[str, bytes], name: str = "tunnel.zip") -> Path:
    p = tmp_path / name
    with zipfile.ZipFile(p, "w") as zf:
        for n, data in files.items():
            zf.writestr(n, data)
    return p


def good_zip(tmp_path: Path) -> Path:
    return make_zip(tmp_path, {f"{HOST}.yml": YML, f"{ID}.json": JSON})
