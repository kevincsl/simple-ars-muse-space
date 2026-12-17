"""Importing and exporting question sets: a YAML file, or a zip in simple-ars's own layout when a set has pictures."""
from __future__ import annotations

import io
import re
import shutil
import stat
import tempfile
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from simple_ars.pictures import sniff

from .sets import CheckResult, SetStore, has_comments, slugify

MAX_ZIP_BYTES = 100 * 1024 * 1024
MAX_ENTRIES = 500
MAX_PICTURE_BYTES = 20 * 1024 * 1024


class ImportRefused(ValueError):
    """The file was not imported; nothing was written."""


@dataclass
class ImportResult:
    stem: str
    check: CheckResult
    had_comments: bool


def import_file(store: SetStore, filename: str, raw: bytes) -> ImportResult:
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    suffix = Path(name).suffix.lower()
    if suffix in (".yaml", ".yml"):
        old_stem, text, files = Path(name).stem, _decode(raw), {}
    elif suffix == ".zip":
        try:
            old_stem, text, files = _read_zip(raw)
        except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError):
            raise ImportRefused("this zip is damaged or uses an unsupported feature") from None
    else:
        raise ImportRefused("only .yaml, .yml and .zip files can be imported")
    store._sets.mkdir(parents=True, exist_ok=True)
    stem = slugify(old_stem, store._taken())
    if stem != old_stem:
        text = re.sub(rf"figures/{re.escape(old_stem)}/", f"figures/{stem}/", text)
    tmp = Path(tempfile.mkdtemp(prefix=".import-", dir=store.root))
    try:
        folder = tmp / stem
        (folder / f"{stem}.yaml").parent.mkdir()
        (folder / f"{stem}.yaml").write_text(text, encoding="utf-8", newline="")  # same bytes on every system
        for rel, data in files.items():
            if stem != old_stem and rel.startswith(f"figures/{old_stem}/"):
                rel = f"figures/{stem}/" + rel[len(f"figures/{old_stem}/"):]
            target = folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        folder.rename(store._dir(stem))
    except OSError as e:
        raise ImportRefused(f"the set could not be written to the console's folder: {e.strerror or e}") from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ImportResult(stem, store.check(stem), has_comments(text))


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportRefused("the file is not UTF-8 text") from None


def _clean_name(name: str) -> str:
    if "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ImportRefused(f"unsafe path in the zip: {name}")
    parts = name.rstrip("/").split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ImportRefused(f"unsafe path in the zip: {name}")
    if any(_bad_on_some_system(p) for p in parts):
        raise ImportRefused(f"a file name in the zip cannot be used on every computer: {name}")
    return "/".join(parts)


_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def _bad_on_some_system(part: str) -> bool:
    """Names Windows (or another system) cannot store: <>:"|?* and control characters, a trailing dot or space,
    and the reserved device names CON, PRN, AUX, NUL, COM1-9, LPT1-9 in any case, with or without an extension."""
    return (bool(re.search(r'[<>:"|?*\x00-\x1f]', part)) or part.endswith((".", " "))
            or part.split(".", 1)[0].strip().lower() in _RESERVED)


def _read_zip(raw: bytes) -> tuple[str, str, dict[str, bytes]]:
    if len(raw) > MAX_ZIP_BYTES:
        raise ImportRefused("the zip is larger than 100 MB")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ImportRefused("this is not a valid zip file") from None
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ImportRefused(f"the zip has more than {MAX_ENTRIES} entries")
        entries: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            name = _clean_name(info.filename)
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ImportRefused(f"symbolic links are not allowed: {info.filename}")
            if not info.is_dir():
                entries[name] = info
        top = {n.split("/", 1)[0] for n in entries}
        if entries and not any("/" not in n for n in entries) and len(top) == 1:
            entries = {n.split("/", 1)[1]: i for n, i in entries.items()}
        roots = [n for n in entries if "/" not in n]
        if len(roots) != 1 or Path(roots[0]).suffix.lower() not in (".yaml", ".yml"):
            raise ImportRefused("the zip must hold exactly one question file (.yaml) at its top level")
        files: dict[str, bytes] = {}
        total = 0
        for name, info in entries.items():
            if name == roots[0]:
                continue
            if name.split("/", 1)[0] not in ("figures", "logos") or "/" not in name:
                raise ImportRefused(f"unexpected file in the zip: {name}")
            if info.file_size > MAX_PICTURE_BYTES:
                raise ImportRefused(f"{name} is larger than 20 MB")
            total += info.file_size
            if total > MAX_ZIP_BYTES:
                raise ImportRefused("the zip is larger than 100 MB when unpacked")
            with zf.open(info) as f:
                data = f.read(MAX_PICTURE_BYTES + 1)
            if len(data) > MAX_PICTURE_BYTES:
                raise ImportRefused(f"{name} is larger than 20 MB")
            if name.startswith("figures/") and sniff(data) is None:
                raise ImportRefused(f"{name} is not a PNG or JPEG picture")
            files[name] = data
        with zf.open(entries[roots[0]]) as f:
            text = _decode(f.read(MAX_ZIP_BYTES + 1))
    return Path(roots[0]).stem, text, files


def export_set(store: SetStore, stem: str) -> tuple[str, bytes]:
    path = store.yaml_path(stem)
    folder = path.parent
    extras = [p for sub in ("figures", "logos") for p in sorted((folder / sub).rglob("*")) if p.is_file()]
    if not extras:
        return f"{stem}.yaml", path.read_bytes()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(path, f"{stem}.yaml")
        for p in extras:
            zf.write(p, PurePosixPath(*p.relative_to(folder).parts).as_posix())
    return f"{stem}.zip", buf.getvalue()
