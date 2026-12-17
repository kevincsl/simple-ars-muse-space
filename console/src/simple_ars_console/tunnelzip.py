"""Check a named tunnel's zip (config .yml + credentials .json) and install its two files.

The json holds the tunnel secret: its content is never put into a message, repr or log.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .tunnelcfg import TunnelConfigError, named_tunnel_info

MAX_ZIP_BYTES = 1_048_576
_JSON_NAME = re.compile(r"([0-9a-fA-F-]{36})\.json")
_YML_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.yml", re.IGNORECASE)
_RESERVED = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])$", re.IGNORECASE)
_SHAPE = "The zip must hold exactly one .yml and one .json file (named <tunnel id>.json), with no folders."


class TunnelZipError(Exception):
    """The zip can't be used; the message says why (English). `reason` and `vars` let the page say it in
    the teacher's language (`error.bad_tunnel_zip.<reason>`)."""

    def __init__(self, message: str, reason: str, **vars: str):
        super().__init__(message)
        self.reason, self.vars = reason, vars


@dataclass(frozen=True)
class TunnelZip:
    yml_name: str
    yml: bytes
    json_name: str
    json: bytes = field(repr=False)
    host: str
    port: int


def _bad_name(n: str) -> bool:
    return not n or "/" in n or "\\" in n or ".." in n


def read_zip(path: Path) -> TunnelZip:
    path = Path(path)
    try:
        if os.path.getsize(path) > MAX_ZIP_BYTES:
            raise TunnelZipError("This zip is too big (over 1 MB) to be a tunnel file.", "too_big")
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            names = [i.filename for i in infos]
            if len(infos) != 2 or any(_bad_name(n) for n in names):
                raise TunnelZipError(_SHAPE, "shape")
            ymls = [n for n in names if n.lower().endswith(".yml")]
            if any(not _YML_NAME.fullmatch(n) or _RESERVED.match(n.split(".", 1)[0]) for n in ymls):
                raise TunnelZipError(_SHAPE, "shape")
            jsons = [n for n in names if _JSON_NAME.fullmatch(n)]
            if len(ymls) != 1 or len(jsons) != 1:
                raise TunnelZipError(_SHAPE, "shape")
            if any(i.file_size > MAX_ZIP_BYTES for i in infos):
                raise TunnelZipError("This zip is too big (over 1 MB) to be a tunnel file.", "too_big")
            yml, cred = zf.read(ymls[0]), zf.read(jsons[0])
    except (RuntimeError, NotImplementedError, zlib.error) as e:
        raise TunnelZipError("This zip is password-protected or packed in a way the console can't read.", "packed") from e
    except zipfile.BadZipFile as e:
        raise TunnelZipError("This file is not a zip.", "not_zip") from e
    except OSError as e:
        why = str(e.strerror or e)
        raise TunnelZipError(f"Can't read the zip: {why}", "cant_read", why=why) from e
    yml_name, json_name = ymls[0], jsons[0]
    uuid = _JSON_NAME.fullmatch(json_name).group(1).lower()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "config.yml"
        tmp.write_bytes(yml)
        try:
            info = named_tunnel_info(tmp)
        except TunnelConfigError as e:
            why = str(e).replace(str(tmp), "the config")
            raise TunnelZipError(f"{yml_name}: {why}", "config", file=yml_name, why=why) from None
    try:
        tunnel = yaml.safe_load(yml).get("tunnel")
    except (yaml.YAMLError, AttributeError):
        tunnel = None
    if str(tunnel).strip().lower() != uuid:
        raise TunnelZipError(f"The tunnel id in {yml_name} does not match the name of {json_name}.", "id_mismatch",
                             yml=yml_name, json=json_name)
    try:
        data = json.loads(cred.decode("utf-8"))
    except ValueError:
        raise TunnelZipError(f"{json_name} is not valid json.", "json_bad", json=json_name) from None
    if not isinstance(data, dict) or str(data.get("TunnelID", "")).strip().lower() != uuid:
        raise TunnelZipError(f"The TunnelID inside {json_name} does not match its name.", "json_id", json=json_name)
    host = info.url.split("://", 1)[-1].split("/", 1)[0]
    return TunnelZip(yml_name, yml, json_name, cred, host, info.port)


def _files(z: TunnelZip) -> list[tuple[str, bytes]]:
    return [(z.yml_name, z.yml), (z.json_name, z.json)]


def differing(z: TunnelZip, dest: Path) -> list[str]:
    out = []
    for name, data in _files(z):
        f = Path(dest) / name
        try:
            if f.is_file() and f.read_bytes() != data:
                out.append(name)
        except OSError:
            out.append(name)
    return out


def install(z: TunnelZip, dest: Path) -> Path:
    dest = Path(dest)
    try:
        if dest.exists() and not dest.is_dir():
            raise NotADirectoryError(20, "it is not a folder")
        dest.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name, data in _files(z):
            fd, tmp = tempfile.mkstemp(dir=dest, prefix=".import-")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                os.chmod(tmp, 0o600)
                os.replace(tmp, dest / name)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
    except OSError as e:
        why = str(e.strerror or e)
        raise TunnelZipError(f"Can't write to {dest}: {why}", "cant_write", dest=str(dest), why=why) from e
    return dest / z.yml_name
