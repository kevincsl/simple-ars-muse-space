"""Attachments for Write with AI and Change with AI, turned into numbered source pages before the AI call.

Every PDF page is rendered to a PNG picture (pypdfium2) and keeps its text; every picture (PNG, JPEG, WebP,
GIF, BMP, TIFF, HEIC/HEIF) is turned upright and made a PNG, or kept a JPEG when it is a photo. The AI sees
these pages, not the original files, and cuts figures out of them with a box in page pixels (`crop`).
The format is sniffed from the content; the file name does not count.
"""
from __future__ import annotations

import io
import math
from collections.abc import Sequence
from dataclasses import dataclass

from PIL import Image, ImageOps

MAX_PDF_PAGES = 20
MAX_TOTAL_PAGES = 30
PDF_LONG_SIDE = 1600
PICTURE_LONG_SIDE = 2000
MAX_SOURCE_PIXELS = 80_000_000  # a bigger picture is refused rather than decoded
MAX_TEXT_CHARS = 4000  # of each PDF page's text, in the listing
# The size Claude reads an image at without shrinking it first (Claude 4.7 and later: long side 2576 px, at
# most 4784 tiles of 28 x 28 px). Pages are made to fit, so the pixels the AI names are the page's own pixels.
MAX_MODEL_SIDE = 2576
MAX_VISUAL_TOKENS = 4784
MIN_BOX = 24
JPEG_QUALITY = 90

PICTURE_FORMATS = ("PNG", "JPEG", "WEBP", "GIF", "BMP", "TIFF", "HEIF")
PHOTO_FORMATS = ("JPEG", "HEIF")

_heif_ready = False


class SourceError(Exception):
    """An attachment that cannot be used; `code` is the page's error code, the message names the file."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class SourcePage:
    number: int       # 1, 2, ... across all attachments of a proposal
    file: int         # which attachment, from 1
    file_name: str
    page: int | None  # the page of a PDF, from 1; None for a picture
    width: int
    height: int
    raw: bytes        # PNG, or JPEG for a photo
    photo: bool = False
    text: str = ""    # a PDF page's own text

    @property
    def mime(self) -> str:
        return "image/jpeg" if self.photo else "image/png"

    @property
    def origin(self) -> str:
        return f"file {self.file}" + (f", page {self.page}" if self.page is not None else "")


# ---- what a file is ------------------------------------------------------------------------------------------

def _register_heif() -> None:
    global _heif_ready
    if not _heif_ready:
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError:  # pragma: no cover - a dependency of the console
            pass
        _heif_ready = True


def is_pdf(raw: bytes) -> bool:
    return b"%PDF-" in raw[:1024]


def _open_picture(raw: bytes) -> Image.Image | None:
    _register_heif()
    try:
        im = Image.open(io.BytesIO(raw), formats=PICTURE_FORMATS)
        im.size  # noqa: B018 - read the header
        return im
    except Exception:
        return None


# ---- sizes ---------------------------------------------------------------------------------------------------

def _tokens(w: int, h: int) -> int:
    return math.ceil(w / 28) * math.ceil(h / 28)


def fit_size(w: int, h: int, long_side: int) -> tuple[int, int]:
    """The size a page is made: long side at most `long_side`, and small enough that the AI reads it as is."""
    scale = min(1.0, long_side / max(w, h), MAX_MODEL_SIDE / max(w, h))
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    while _tokens(nw, nh) > MAX_VISUAL_TOKENS:
        scale *= 0.98
        nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    return nw, nh


def _encode(im: Image.Image, photo: bool) -> bytes:
    b = io.BytesIO()
    if photo:
        im.save(b, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    else:
        im.save(b, format="PNG", optimize=True)
    return b.getvalue()


def _rgb(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        white = Image.new("RGB", im.size, (255, 255, 255))
        white.paste(im, mask=im.getchannel("A"))
        return white
    return im.convert("RGB")


# ---- preparing pages -----------------------------------------------------------------------------------------

def _pdf_page_count(raw: bytes, name: str):
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(raw)
    except Exception as e:
        raise SourceError("bad_attachment", f"{name}: the PDF cannot be opened (it may be broken or have a password)") from e
    return doc


def _pdf_pages(doc, file: int, name: str, first: int) -> list[SourcePage]:
    pages = []
    try:
        for i in range(len(doc)):
            page = doc[i]
            pw, ph = page.get_size()
            scale = PDF_LONG_SIDE / max(pw, ph, 1)
            im = page.render(scale=scale).to_pil()
            im = _rgb(im)
            size = fit_size(*im.size, PDF_LONG_SIDE)
            if size != im.size:
                im = im.resize(size, Image.LANCZOS)
            try:
                tp = page.get_textpage()
                text = tp.get_text_bounded().replace("\r\n", "\n").replace("\r", "\n").strip()
                tp.close()
            except Exception:
                text = ""
            page.close()
            pages.append(SourcePage(first + len(pages), file, name, i + 1, im.width, im.height,
                                    _encode(im, False), photo=False, text=text))
    except SourceError:
        raise
    except Exception as e:
        raise SourceError("bad_attachment", f"{name}: a page of the PDF cannot be read") from e
    finally:
        doc.close()
    return pages


def _picture_page(im: Image.Image, file: int, name: str, number: int) -> SourcePage:
    if im.width * im.height > MAX_SOURCE_PIXELS:
        raise SourceError("bad_attachment", f"{name}: the picture is too big ({im.width} x {im.height} pixels)")
    photo = im.format in PHOTO_FORMATS
    try:
        if im.format == "JPEG":
            im.draft("RGB", (PICTURE_LONG_SIDE, PICTURE_LONG_SIDE))  # quick decode at about the size needed
        im.seek(0)
        im = ImageOps.exif_transpose(im)
        im = _rgb(im)
    except Exception as e:
        raise SourceError("bad_attachment", f"{name}: the picture cannot be read") from e
    size = fit_size(*im.size, PICTURE_LONG_SIDE)
    if size != im.size:
        im = im.resize(size, Image.LANCZOS)
    return SourcePage(number, file, name, None, im.width, im.height, _encode(im, photo), photo=photo)


def prepare(attachments: Sequence, first: int = 1, file_offset: int = 0, already: int = 0) -> list[SourcePage]:
    """Numbered source pages for these attachments (objects with `name` and `raw`). `first` is the first page
    number, `file_offset` the number of files already attached, `already` the pages already made (for caps)."""
    opened = []
    total = already
    for a in attachments:
        if is_pdf(a.raw):
            doc = _pdf_page_count(a.raw, a.name)
            n = len(doc)
            if n == 0:
                doc.close()
                raise SourceError("bad_attachment", f"{a.name}: the PDF has no pages")
            if n > MAX_PDF_PAGES:
                doc.close()
                raise SourceError("too_many_pages", f"{a.name}: {n} pages; at most {MAX_PDF_PAGES} pages in one PDF")
            opened.append(("pdf", a, doc))
            total += n
        else:
            im = _open_picture(a.raw)
            if im is None:
                raise SourceError("needs_pdf", f"{a.name}: save it as PDF first, then attach it")
            opened.append(("picture", a, im))
            total += 1
    if total > MAX_TOTAL_PAGES:
        for kind, _, obj in opened:
            if kind == "pdf":
                obj.close()
        raise SourceError("too_many_pages", f"{total} pages in all; at most {MAX_TOTAL_PAGES} pages in all")
    pages: list[SourcePage] = []
    for i, (kind, a, obj) in enumerate(opened):
        file = file_offset + i + 1
        if kind == "pdf":
            pages += _pdf_pages(obj, file, a.name, first + len(pages))
        else:
            pages.append(_picture_page(obj, file, a.name, first + len(pages)))
    return pages


def listing(pages: Sequence[SourcePage]) -> str:
    """The list of pages for the prompt: number, origin, size in pixels, and a PDF page's text."""
    if not pages:
        return "None."
    out = []
    for p in pages:
        kind = "photo" if p.photo else "picture" if p.page is None else "PDF page"
        line = f"Page {p.number}: {p.origin} ({p.file_name}); {kind}, {p.width} x {p.height} pixels."
        if p.text:
            text = p.text if len(p.text) <= MAX_TEXT_CHARS else p.text[:MAX_TEXT_CHARS] + " ..."
            line += "\n  Text on this page (from the PDF, to help reading):\n  " + text.replace("\n", "\n  ")
        out.append(line)
    return "\n".join(out)


# ---- crops ---------------------------------------------------------------------------------------------------

def margin(w: int, h: int) -> int:
    return max(8, round(0.02 * max(w, h)))


def crop_box(box: Sequence[float], w: int, h: int) -> tuple[int, int, int, int] | None:
    """The pixels to cut: the box put in order, clamped to the page, plus a margin; None when it is too small."""
    x0, x1 = sorted((float(box[0]), float(box[2])))
    y0, y1 = sorted((float(box[1]), float(box[3])))
    x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(float(w), x1), min(float(h), y1)
    if x1 - x0 < MIN_BOX or y1 - y0 < MIN_BOX:
        return None
    m = margin(w, h)
    return (max(0, math.floor(x0) - m), max(0, math.floor(y0) - m),
            min(w, math.ceil(x1) + m), min(h, math.ceil(y1) + m))


def crop(page: SourcePage, box) -> bytes:
    """The picture cut from a page (PNG, or JPEG for a photo page); box None is the whole page. A ValueError
    says what is wrong with the box, in words the AI can fix."""
    if box is None:
        return page.raw
    if (not isinstance(box, (list, tuple)) or len(box) != 4
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in box)):
        raise ValueError(f"box must be four numbers [x0, y0, x1, y1] in pixels of page {page.number}, or null")
    x0, x1 = sorted((box[0], box[2]))
    y0, y1 = sorted((box[1], box[3]))
    tol = margin(page.width, page.height)
    if x0 < -tol or y0 < -tol or x1 > page.width + tol or y1 > page.height + tol or x0 >= page.width or y0 >= page.height:
        raise ValueError(f"box {list(box)} is outside page {page.number}, which is {page.width} x {page.height} pixels")
    cut = crop_box(box, page.width, page.height)
    if cut is None:
        raise ValueError(f"box {list(box)} on page {page.number} is too small; a figure box must be at least "
                         f"{MIN_BOX} pixels wide and high")
    with Image.open(io.BytesIO(page.raw)) as im:
        return _encode(_rgb(im.crop(cut)), page.photo)
