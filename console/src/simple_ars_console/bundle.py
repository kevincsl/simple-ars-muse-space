"""Importing and exporting question sets: a YAML file, or a zip in simple-ars's own layout when a set has pictures."""
from __future__ import annotations

import io
import posixpath
import re
import shutil
import stat
import tempfile
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

import yaml
from simple_ars.pictures import sniff

from . import setmoves, setpaths
from .sets import CheckResult, SetStore, has_comments, picture_values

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


def import_file(store: SetStore, filename: str, raw: bytes, folder: str = "") -> ImportResult:
    """Import a YAML file or a zip into the folder `folder` (KeyError when it is missing). The set keeps the
    file's own name (`-2`, `-3` when taken); its pictures and logos are placed as when a set is moved there."""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    suffix = Path(name).suffix.lower()
    if suffix in (".yaml", ".yml"):
        old, ext, text, files = Path(name).stem, suffix, _decode(raw), {}
    elif suffix == ".zip":
        try:
            root, text, files = _read_zip(raw)
        except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError):
            raise ImportRefused("this zip is damaged or uses an unsupported feature") from None
        old, ext = Path(root).stem, Path(root).suffix.lower()
    else:
        raise ImportRefused("only .yaml, .yml and .zip files can be imported")
    dest, canon = store._open_folder(folder)
    base = setpaths.title_name(old) if setpaths.name_problem(old) else old
    files_here, dirs_here = SetStore._scan(dest)
    new = setpaths.unique(base, {Path(n).stem for n in files_here} | set(dirs_here))
    if new != old:  # its own pictures folder follows the new name, in the text and in the zip's files
        text = _own_paths_renamed(text, old, new)
        files = {_renamed(rel, old, new): data for rel, data in files.items()}
    store.root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".import-", dir=store.root))
    try:
        staged = tmp / f"{new}{ext}"
        staged.write_text(text, encoding="utf-8", newline="")  # same bytes on every system
        for rel, data in files.items():
            target = tmp / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        setmoves.carry(staged, dest, new)
    except OSError as e:
        raise ImportRefused(f"the set could not be written to the question sets folder: {e.strerror or e}") from None
    except ValueError as e:
        raise ImportRefused(f"the set could not be written to the question sets folder: {e}") from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    set_id = setpaths.join(canon, new)
    return ImportResult(set_id, store.check(set_id), has_comments(text))


def _renamed(rel: str, old: str, new: str) -> str:
    prefix = f"figures/{old}/"
    norm = posixpath.normpath(rel)
    return f"figures/{new}/" + norm[len(prefix):] if norm.startswith(prefix) else rel


def _own_paths_renamed(text: str, old: str, new: str) -> str:
    """Picture paths in `figures/<old>/` become `figures/<new>/`; only those exact path strings change."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return text
    mapping = {}
    for _, value in picture_values(data):
        if isinstance(value, str):
            v = value.strip()
            moved = _renamed(v, old, new)
            if moved != v:
                mapping[v] = moved
    return setmoves._rewrite(text, mapping)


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


def _picture_elsewhere(name: str) -> bool:
    """A picture outside figures/ and logos/ (a set may use any path inside its folder): a picture ending and
    only parts the console follows."""
    return (name.lower().endswith((".png", ".jpg", ".jpeg", ".gif"))
            and not any(setpaths.unsafe_part(p) for p in name.split("/")))


def _read_zip(raw: bytes) -> tuple[str, str, dict[str, bytes]]:
    """(the question file's name, its text, the other files by path)."""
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
        roots = [n for n in entries if "/" not in n and Path(n).suffix.lower() in (".yaml", ".yml")]
        if len(roots) != 1:
            raise ImportRefused("the zip must hold exactly one question file (.yaml) at its top level")
        files: dict[str, bytes] = {}
        total = 0
        for name, info in entries.items():
            if name == roots[0]:
                continue
            in_place = name.split("/", 1)[0] in ("figures", "logos") and "/" in name
            elsewhere = _picture_elsewhere(name)
            if not in_place and not elsewhere:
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
            if (name.startswith("figures/") or elsewhere) and sniff(data) is None:
                raise ImportRefused(f"{name} is not a PNG, JPEG or GIF picture")
            files[name] = data
        with zf.open(entries[roots[0]]) as f:
            text = _decode(f.read(MAX_ZIP_BYTES + 1))
    return roots[0], text, files


def export_set(store: SetStore, set_id: str) -> tuple[str, bytes]:
    """The set file alone when it uses no picture or logo files, else a zip of the file and exactly the files
    it uses, at the paths written in the file. Named after the set's file."""
    path = store.yaml_path(set_id)
    folder = path.parent
    extras: dict[str, Path] = {}
    for rel in setmoves.assets(store, set_id):
        p = folder / rel
        entry = posixpath.normpath(rel)
        if p.is_file() and entry not in extras:
            extras[entry] = p
    if not extras:
        return path.name, path.read_bytes()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(path, path.name)
        for entry, p in sorted(extras.items()):
            zf.write(p, entry)
    return path.name[: -len(path.suffix)] + ".zip", buf.getvalue()
