"""Pictures in questions: checking PNG, JPEG and GIF files (type from the file itself, size)."""
from __future__ import annotations

import base64
import hashlib
import io
import struct
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageOps

if TYPE_CHECKING:
    from .questions import Question

PICTURE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif")
PICTURE_MAX_BYTES = 20 * 1024 * 1024
SEND_TARGET_BYTES = 150 * 1024
PICTURE_WARN_BYTES = 300 * 1024
MAX_SIDE = 1600
MIN_SIDE = 800
PICTURES_TOTAL_WARN_BYTES = 10 * 1024 * 1024
# Animated GIFs are sent as they are (shrinking would keep only the first frame): a warning above this, never an
# error (decisions.md Q68).
ANIMATED_GIF_WARN_BYTES = 1024 * 1024
WARN_PHONES = 100  # the room size the animated GIF warning works out the cost for
MEDIA_TYPES = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif"}

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Start-of-frame markers carry the size; C4, C8 and CC share the range but are not frames.
SOF_MARKERS = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


@dataclass(frozen=True)
class Picture:
    path: Path
    kind: str = ""  # "png", "jpg" or "gif" from the signature; "" when not checked (no base_dir)
    width: int = 0
    height: int = 0
    size: int = 0


def letter(i: int) -> str:
    return chr(ord("A") + i)


def sniff(data: bytes) -> tuple[str, int, int] | None:
    """Kind, width and height from the file's header; None if it is not a PNG, JPEG or GIF."""
    if data.startswith(PNG_SIGNATURE):
        if len(data) < 24 or data[12:16] != b"IHDR":
            return None
        width, height = struct.unpack(">II", data[16:24])
        return "png", width, height
    if data.startswith(b"\xff\xd8"):
        size = _jpeg_size(data)
        return ("jpg", *size) if size else None
    if data[:6] in (b"GIF87a", b"GIF89a"):
        if len(data) < 13:  # signature and the logical screen descriptor
            return None
        width, height = struct.unpack("<HH", data[6:10])  # the logical screen size
        return ("gif", width, height) if width and height else None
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
        return None, [f"{where}: not a PNG, JPEG or GIF file: {path}"], []
    kind, width, height = found
    return Picture(path, kind, width, height, size), [], []


def data_url(pic: Picture | None) -> str | None:
    """The picture as a data: URL (shrunk, read from disk now; an animated GIF as it is), or None if it is gone
    or no longer a PNG, JPEG or GIF."""
    if pic is None or not pic.kind:
        return None
    try:
        sent = shrink(pic.path.read_bytes())
    except (OSError, ValueError):
        return None
    return f"data:{MEDIA_TYPES[sent.kind]};base64,{base64.b64encode(sent.data).decode('ascii')}"


# ---------------------------------------------------------------- shrinking and the store

@dataclass(frozen=True)
class Sent:
    """A picture as it is sent to the pages, with what the original file was."""
    data: bytes
    kind: str
    width: int
    height: int
    original_size: int
    original_kind: str
    original_width: int
    original_height: int
    animated: bool = False  # an animated GIF: always sent as it is

    @property
    def shrunk(self) -> bool:
        # A result is only used when it is smaller, so a different length means different bytes.
        return self.original_size != len(self.data)


def _open(data: bytes) -> Image.Image:
    try:
        return Image.open(io.BytesIO(data))
    except Exception as e:  # broken file, unknown format, Pillow's pixel limit
        raise ValueError(f"cannot open the picture: {e}") from e


def _upright_size(img: Image.Image) -> tuple[int, int]:
    width, height = img.size
    if img.getexif().get(0x0112, 1) in (5, 6, 7, 8):
        width, height = height, width
    return width, height


def _scaled(img: Image.Image, side: int) -> Image.Image:
    long = max(img.size)
    if long <= side:
        return img
    scale = side / long
    return img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                      Image.Resampling.LANCZOS)


def _png(img: Image.Image) -> bytes:
    if img.mode not in ("RGB", "RGBA", "L", "LA", "P"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    if img.mode in ("RGB", "RGBA") and img.getcolors(256) is not None:
        img = img.quantize(colors=256, method=Image.Quantize.FASTOCTREE if img.mode == "RGBA"
                           else Image.Quantize.MEDIANCUT)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()


def _on_white(img: Image.Image) -> Image.Image:
    if img.mode == "RGB":
        return img
    rgba = img.convert("RGBA")
    white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    return Image.alpha_composite(white, rgba).convert("RGB")


def _jpeg_steps(img: Image.Image) -> bytes:
    """JPEG on white: quality 80, 70, 60, then the long side 20% smaller, down to MIN_SIDE."""
    base = _on_white(img)
    side = min(max(base.size), MAX_SIDE)
    best = b""
    while True:
        small = _scaled(base, side)
        for quality in (80, 70, 60):
            out = io.BytesIO()
            small.save(out, "JPEG", quality=quality, optimize=True)
            best = out.getvalue()
            if len(best) <= SEND_TARGET_BYTES:
                return best
        side = int(side * 0.8)
        if side < MIN_SIDE or side >= max(small.size):
            return best


def shrink(data: bytes) -> Sent:
    """What to send for one picture file. Never enlarges, never sends more bytes than the original.
    An animated GIF is always sent as it is: re-encoding would keep only its first frame."""
    img = _open(data)
    original_kind = {"PNG": "png", "GIF": "gif"}.get(img.format or "", "jpg")
    original_width, original_height = img.size
    try:
        width, height = _upright_size(img)
        animated = original_kind == "gif" and getattr(img, "n_frames", 1) > 1
    except Exception as e:  # a strange EXIF block, or GIF frames Pillow cannot walk
        raise ValueError(f"cannot read the picture: {e}") from e
    as_is = Sent(data, original_kind, width, height, len(data), original_kind,
                 original_width, original_height, animated)
    if animated or len(data) <= SEND_TARGET_BYTES:
        return as_is
    try:
        img.load()
        img = ImageOps.exif_transpose(img)
        result = None
        if original_kind in ("png", "gif"):  # a still GIF is a drawing more often than a photo
            scaled = _scaled(img, MAX_SIDE)
            png = _png(scaled)
            if len(png) <= SEND_TARGET_BYTES:
                result = (png, "png", scaled.size)
        if result is None:
            jpg = _jpeg_steps(img)
            result = (jpg, "jpg", Image.open(io.BytesIO(jpg)).size)
    except Exception as e:  # truncated or corrupt pixel data
        raise ValueError(f"cannot read the picture: {e}") from e
    sent, kind, (w, h) = result
    if len(sent) >= len(data):
        return as_is
    return Sent(sent, kind, w, h, len(data), original_kind, original_width, original_height)


def _size_text(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(1, round(n / 1024))} KB"


def _animated_gif_cost(size: int) -> str:
    return f"every phone downloads it ({WARN_PHONES} phones: about {_size_text(size * WARN_PHONES)})"


def _shown(p: Path, base_dir: Path | None) -> Path:
    """The path relative to the question file's folder when it is inside it."""
    return p.relative_to(base_dir) if base_dir and p.is_relative_to(base_dir) else p


class PictureStore:
    """The pictures of a run, shrunk once at start and kept in memory under their hash."""

    def __init__(self) -> None:
        self._by_path: dict[Path, tuple[str, Sent]] = {}  # resolved path -> (url name, sent)
        self._by_name: dict[str, Sent] = {}
        self.errors: list[str] = []  # files that cannot be read or shrunk; the question file can't be used

    @classmethod
    def load(cls, questions: Iterable[Question],
             base_dir: Path | None = None) -> tuple[PictureStore, list[str]]:
        """Messages name the first question (and option) that uses each file, with the path as
        written relative to base_dir (the question file's folder)."""
        store, warnings = cls(), []
        for i, q in enumerate(questions):
            if q.type == "page":
                continue  # info-page pictures go only to the presenter, as they are (PagePictures)
            labelled = [(f"question {i + 1}", q.image),
                        *((f"question {i + 1}, option {j + 1}", p) for j, p in enumerate(q.option_images))]
            for where, pic in labelled:
                if pic is None or not pic.kind or pic.path in store._by_path:
                    continue
                shown = _shown(pic.path, base_dir)
                try:
                    sent = shrink(pic.path.read_bytes())
                except OSError as e:
                    store.errors.append(f"{where}: picture {shown}: cannot read it: {e.strerror or e}")
                    store._by_path[pic.path] = ("", None)  # type: ignore[assignment]
                    continue
                except ValueError as e:
                    store.errors.append(f"{where}: picture {shown}: {e}")
                    store._by_path[pic.path] = ("", None)  # type: ignore[assignment]
                    continue
                name = f"{hashlib.sha256(sent.data).hexdigest()[:10]}.{sent.kind}"
                store._by_path[pic.path] = (name, sent)
                store._by_name[name] = sent
                if sent.animated:
                    if len(sent.data) > ANIMATED_GIF_WARN_BYTES:
                        warnings.append(f"{where}: picture {shown} is an animated GIF of {_size_text(len(sent.data))}; "
                                        f"animated GIFs are sent as they are, never shrunk, and "
                                        f"{_animated_gif_cost(len(sent.data))}; keep it well under 1 MB")
                elif len(sent.data) > PICTURE_WARN_BYTES:
                    warnings.append(f"{where}: picture {shown} is still {_size_text(len(sent.data))} after "
                                    f"shrinking; phones will be slow to load it")
        store._by_path = {p: v for p, v in store._by_path.items() if v[1] is not None}
        return store, warnings

    def ref(self, pic: Picture | None) -> dict | None:
        found = self._by_path.get(pic.path) if pic else None
        if found is None:
            return None
        name, sent = found
        return {"url": f"/pic/{name}", "w": sent.width, "h": sent.height}

    def get(self, name: str) -> tuple[bytes, str] | None:
        sent = self._by_name.get(name)
        return (sent.data, MEDIA_TYPES[sent.kind]) if sent else None

    def urls(self, q: Question) -> list[str]:
        out: list[str] = []
        if q.type == "page":
            return out
        for pic in (q.image, *q.option_images):
            ref = self.ref(pic)
            if ref and ref["url"] not in out:
                out.append(ref["url"])
        return out

    def all_urls(self, questions: Iterable[Question]) -> list[str]:
        out: list[str] = []
        for q in questions:
            out.extend(u for u in self.urls(q) if u not in out)
        return out

    def summary(self, base_dir: Path | None = None) -> tuple[str | None, list[str]]:
        """First line, then one detail line per shrunk file (paths relative to base_dir when inside it)."""
        files = list(self._by_path.values())
        if not files:
            return None, []
        total = sum(len(s.data) for _, s in files)
        shrunk = [s for _, s in files if s.shrunk]
        line = f"pictures: {len(files)} file{'s' if len(files) != 1 else ''}, {_size_text(total)} as sent"
        if shrunk:
            line += f" ({len(shrunk)} shrunk from {_size_text(sum(s.original_size for s in shrunk))})"
        animated = [str(_shown(p, base_dir)) for p, (_, s) in self._by_path.items() if s.animated]
        if animated:
            line += f"; animated GIFs, sent as is: {', '.join(animated)}"
        line += "; every phone downloads these during the quiz"
        details = [f"  {_shown(p, base_dir)}: {_size_text(s.original_size)} {s.original_kind.upper()} "
                   f"{s.original_width}×{s.original_height} -> {_size_text(len(s.data))} "
                   f"{s.kind.upper()} {s.width}×{s.height}"
                   for p, (_, s) in self._by_path.items() if s.shrunk]
        warnings = []
        if total > PICTURES_TOTAL_WARN_BYTES:
            warnings.append(f"the pictures add up to {_size_text(total)} as sent; "
                            f"every phone downloads all of them, so over 10 MB can be slow on a weak network")
        return "\n".join([line, *details]), warnings


PAGE_PIC_PREFIX = "/present/page-pic/"
PAGE_PIC_WARN_WIDTH, PAGE_PIC_WARN_HEIGHT = 3840, 2160  # bigger than 4K: slow to load, and no sharper on a projector
PAGE_PIC_WARN_BYTES = 8 * 1024 * 1024


def _is_animated(data: bytes) -> bool:
    try:
        return getattr(Image.open(io.BytesIO(data)), "n_frames", 1) > 1
    except Exception:  # a broken GIF is not this warning's business; the page shows what the browser can
        return False


class PagePictures:
    """Info-page pictures: read once at start and kept as they are, for the presenter page only."""

    def __init__(self) -> None:
        self._by_path: dict[Path, tuple[str, Picture, bytes]] = {}  # resolved path -> (name, picture, bytes)
        self._by_name: dict[str, tuple[bytes, str]] = {}  # name -> (bytes, kind)
        self.errors: list[str] = []  # files that cannot be read; the question file can't be used

    @classmethod
    def load(cls, questions: Iterable[Question],
             base_dir: Path | None = None) -> tuple[PagePictures, list[str]]:
        store = cls()
        warnings: list[str] = []
        failed: set[Path] = set()
        for i, q in enumerate(questions):
            pic = q.image if q.type == "page" else None
            if pic is None or not pic.kind or pic.path in store._by_path or pic.path in failed:
                continue
            where, shown = f"question {i + 1}", _shown(pic.path, base_dir)
            try:
                data = pic.path.read_bytes()
            except OSError as e:
                store.errors.append(f"{where}: picture {shown}: cannot read it: {e.strerror or e}")
                failed.add(pic.path)
                continue
            found = sniff(data)
            if found is None:
                store.errors.append(f"{where}: picture {shown}: not a PNG, JPEG or GIF file")
                failed.add(pic.path)
                continue
            kind, width, height = found
            name = f"{hashlib.sha256(data).hexdigest()[:10]}.{kind}"
            store._by_path[pic.path] = (name, Picture(pic.path, kind, width, height, len(data)), data)
            store._by_name[name] = (data, kind)
            if kind == "gif" and len(data) > ANIMATED_GIF_WARN_BYTES and _is_animated(data):
                warnings.append(f"{where}: info-page picture {shown} is an animated GIF of {_size_text(len(data))}; "
                                "it goes to the presenter screen only, as it is (phones never get it), but it is "
                                "slow to load there and on Presenter Remote over the tunnel; keep it well under 1 MB")
            elif width > PAGE_PIC_WARN_WIDTH or height > PAGE_PIC_WARN_HEIGHT or len(data) > PAGE_PIC_WARN_BYTES:
                warnings.append(f"{where}: info-page picture {shown} is {width}×{height}, {_size_text(len(data))}; "
                                "it is sent as is, so the presenter screen (and Presenter Remote over the tunnel) "
                                "will be slow to load it; about 1920×1080 is enough")
        return store, warnings

    def ref(self, pic: Picture | None) -> dict | None:
        found = self._by_path.get(pic.path) if pic else None
        if found is None:
            return None
        name, kept, _ = found
        return {"url": f"{PAGE_PIC_PREFIX}{name}", "w": kept.width, "h": kept.height}

    def get(self, name: str) -> tuple[bytes, str] | None:
        found = self._by_name.get(name)
        return (found[0], MEDIA_TYPES[found[1]]) if found else None

    def summary(self) -> str | None:
        if not self._by_path:
            return None
        total = sum(len(data) for _, _, data in self._by_path.values())
        return f"Info-page pictures: {len(self._by_path)}, {_size_text(total)} in all (presenter only, not shrunk)"
