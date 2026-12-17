"""Add the simple-ars sample question sets (one language) to the console's list."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

import simple_ars

from .bundle import ImportRefused, import_file
from .sets import SetStore, picture_values

ZH = ".zh-TW.yaml"


def default_dir() -> Path | None:
    """The core's questions/ folder next to a source checkout, if it holds samples."""
    folder = Path(simple_ars.__file__).resolve().parents[2] / "questions"
    return folder if folder.is_dir() and any(folder.glob("sample*.yaml")) else None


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
    skipped: list[str] = field(default_factory=list)  # file names already in the top folder
    failed: list[str] = field(default_factory=list)   # file names that could not be imported


def _bundle(path: Path, data: dict) -> bytes:
    """A zip of the sample file (its own name) and the pictures and logos it uses."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(path.name, path.read_bytes())
        pictures = dict.fromkeys(v for _, v in picture_values(data) if isinstance(v, str))
        for value in pictures:
            zf.write(path.parent / value, value)  # FileNotFoundError when missing
    return buf.getvalue()


def add(store: SetStore, folder: Path, language: str) -> SamplesResult:
    """Import the samples of one language into the top folder, keeping the core's file names. A sample whose
    file name is already a set in the top folder is skipped."""
    result = SamplesResult()
    top, _ = store._open_folder("")
    have = {Path(n).stem.casefold() for n in SetStore._scan(top)[0]}
    for path in files(folder, language):
        try:
            if path.stem.casefold() in have:
                result.skipped.append(path.name)
                continue
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a question file")
            set_id = import_file(store, path.stem + ".zip", _bundle(path, data), "").stem
            result.added.append(set_id)
            have.add(path.stem.casefold())
        except (ImportRefused, OSError, ValueError, yaml.YAMLError):
            result.failed.append(path.name)
    return result
