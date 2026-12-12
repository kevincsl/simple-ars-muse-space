"""Pictures in questions: checking PNG and JPEG files (type from the file itself, size)."""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

PICTURE_EXTENSIONS = (".png", ".jpg", ".jpeg")
PICTURE_MAX_BYTES = 20 * 1024 * 1024
SEND_TARGET_BYTES = 150 * 1024
PICTURE_WARN_BYTES = 300 * 1024
MAX_SIDE = 1600
MIN_SIDE = 800
PICTURES_TOTAL_WARN_BYTES = 10 * 1024 * 1024
MEDIA_TYPES = {"png": "image/png", "jpg": "image/jpeg"}

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Start-of-frame markers carry the size; C4, C8 and CC share the range but are not frames.
SOF_MARKERS = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


@dataclass(frozen=True)
class Picture:
    path: Path
    kind: str = ""  # "png" or "jpg" from the signature; "" when not checked (no base_dir)
    width: int = 0
    height: int = 0
    size: int = 0


def letter(i: int) -> str:
    return chr(ord("A") + i)


def sniff(data: bytes) -> tuple[str, int, int] | None:
    """Kind, width and height from the file's header; None if it is neither PNG nor JPEG."""
    if data.startswith(PNG_SIGNATURE):
        if len(data) < 24 or data[12:16] != b"IHDR":
            return None
        width, height = struct.unpack(">II", data[16:24])
        return "png", width, height
    if data.startswith(b"\xff\xd8"):
        size = _jpeg_size(data)
        return ("jpg", *size) if size else None
    return None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker in SOF_MARKERS:
            if i + 9 > len(data):
                return None
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return None


def check_picture(value: object, base_dir: Path | None,
                  where: str) -> tuple[Picture | None, list[str], list[str]]:
    """Check one picture path. Returns (picture, errors, warnings); errors start with `where`."""
    if not isinstance(value, str) or not value.strip():
        return None, [f"{where} must be one file path, e.g. figs/circuit.png"], []
    path = Path(value.strip()).expanduser()
    if path.suffix.lower() not in PICTURE_EXTENSIONS:
        return None, [f"{where} must be a {', '.join(PICTURE_EXTENSIONS[:-1])} or "
                      f"{PICTURE_EXTENSIONS[-1]} file (got {value!r})"], []
    if base_dir is None:
        return Picture(path), [], []
    if not path.is_absolute():
        path = Path(base_dir) / path
    try:
        path = path.resolve()
        if not path.exists():
            return None, [f"{where}: file not found: {path}"], []
        if not path.is_file():
            return None, [f"{where}: not a file: {path}"], []
        size = path.stat().st_size
        if size > PICTURE_MAX_BYTES:
            return None, [f"{where}: {path} is {size / 1024 / 1024:.1f} MB; at most 20 MB"], []
        data = path.read_bytes()
    except OSError as e:
        return None, [f"{where}: cannot read {path}: {e.strerror or e}"], []
    found = sniff(data)
    if found is None:
        return None, [f"{where}: not a PNG or JPEG file: {path}"], []
    kind, width, height = found
    return Picture(path, kind, width, height, size), [], []
