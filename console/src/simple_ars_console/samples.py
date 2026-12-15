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
    added: list[str] = field(default_factory=list)    # stems
    skipped: list[str] = field(default_factory=list)  # titles already in the list
    failed: list[str] = field(default_factory=list)   # file names that could not be imported


def _bundle(path: Path, data: dict) -> tuple[str, bytes]:
    name = path.name
    base = name[: -len(ZH)] if name.endswith(ZH) else name[: -len(".yaml")]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(base + ".yaml", path.read_bytes())
        pictures = dict.fromkeys(v for _, v in picture_values(data) if isinstance(v, str))
        for value in pictures:
            zf.write(path.parent / value, value)  # FileNotFoundError when missing
    return base, buf.getvalue()


def add(store: SetStore, folder: Path, language: str) -> SamplesResult:
    result = SamplesResult()
    titles = {s.title for s in store.list()}
    for path in files(folder, language):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a question file")
            title = str(data.get("title") or path.stem)
            if title in titles:
                result.skipped.append(title)
                continue
            base, raw = _bundle(path, data)
            result.added.append(import_file(store, base + ".zip", raw).stem)
            titles.add(title)
        except (ImportRefused, OSError, ValueError, yaml.YAMLError):
            result.failed.append(path.name)
    return result
