"""Add the simple-ars sample question sets (one language) to the console's list."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import paths
from .bundle import ImportRefused, import_file
from .sets import SetStore, picture_values

ZH = ".zh-TW.yaml"
# The folder in the top folder that the samples of each language go into.
FOLDER = {"en": "Samples", "zh-TW": "範例題組"}


def default_dir() -> Path | None:
    """The core's questions/ folder next to a source checkout, if it holds samples; otherwise the copy
    the console's wheel carries, if there is one."""
    for folder in (paths.core_checkout() / "questions", paths.BUNDLED / "questions"):
        if folder.is_dir() and any(folder.glob("sample*.yaml")):
            return folder
    return None


def files(folder: Path, language: str) -> list[Path]:
    if language == "zh-TW":
        found = Path(folder).glob("sample*" + ZH)
    elif language == "en":
        found = (p for p in Path(folder).glob("sample*.yaml") if not p.name.endswith(ZH))
    else:
        raise ValueError(f"unknown language: {language}")
    return sorted(found, key=lambda p: p.name)


@dataclass
class SamplesResult:
    added: list[str] = field(default_factory=list)    # set ids
    skipped: list[str] = field(default_factory=list)  # file names already in the samples folder
    failed: list[str] = field(default_factory=list)   # file names that could not be imported
    folder: str = ""                                  # the folder they went into


def _bundle(path: Path, data: dict) -> bytes:
    """A zip of the sample file (its own name) and the pictures and logos it uses."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(path.name, path.read_bytes())
        pictures = dict.fromkeys(v for _, v in picture_values(data) if isinstance(v, str))
        for value in pictures:
            zf.write(path.parent / value, value)  # FileNotFoundError when missing
    return buf.getvalue()


def _samples_folder(store: SetStore, language: str) -> str:
    """The samples folder of this language in the top folder, made when it is not there; an existing folder
    of that name (in any case) is used as it is."""
    name = FOLDER[language]
    store.sets_dir.mkdir(parents=True, exist_ok=True)
    found = store._entry(store.sets_dir, name, True)
    if found is None:
        (store.sets_dir / name).mkdir()
        found = name
    return found


def add(store: SetStore, folder: Path, language: str) -> SamplesResult:
    """Import the samples of one language into their own folder in the top folder ("Samples", 「範例題組」),
    keeping the core's file names. A sample whose file name is already a set in that folder is skipped."""
    files(folder, language)  # an unknown language is refused before any folder is made
    result = SamplesResult(folder=_samples_folder(store, language))
    where, result.folder = store._open_folder(result.folder)
    have = {Path(n).stem.casefold() for n in SetStore._scan(where)[0]}
    for path in files(folder, language):
        try:
            if path.stem.casefold() in have:
                result.skipped.append(path.name)
                continue
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a question file")
            set_id = import_file(store, path.stem + ".zip", _bundle(path, data), result.folder).stem
            result.added.append(set_id)
            have.add(path.stem.casefold())
        except (ImportRefused, OSError, ValueError, yaml.YAMLError):
            result.failed.append(path.name)
    return result
