"""Attachments for Write with AI and Change with AI, turned into numbered source pages before the AI call.

Every PDF page is rendered at about 200 dpi (pypdfium2) and keeps its text; every picture (PNG, JPEG, WebP,
GIF, BMP, TIFF, HEIC/HEIF) is turned upright and made a PNG, or kept a JPEG when it is a photo. Each page has
two copies: the sharp one crops are cut from, and the one the AI sees, made small enough that the AI reads it
without shrinking it. The AI names a box in pixels of its copy; `crop` cuts the same part from the sharp copy.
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
PDF_DPI = 200
PDF_LONG_SIDE = 2400  # the sharp copy of a PDF page: 200 dpi, but at most this long
PICTURE_LONG_SIDE = 2000  # the sharp copy of a picture
MAX_SOURCE_PIXELS = 80_000_000  # a bigger picture is refused rather than decoded
MAX_TEXT_CHARS = 4000  # of each PDF page's text, in the listing
# The size Claude reads an image at without shrinking it first (Claude 4.7 and later: long side 2576 px, at
# most 4784 tiles of 28 x 28 px). The AI's copy is made to fit, so the pixels the AI names are that copy's own.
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
    width: int        # the AI's copy, in pixels: boxes are in these pixels
    height: int
    raw: bytes        # the AI's copy: PNG, or JPEG for a photo
    photo: bool = False
    text: str = ""    # a PDF page's own text
    full: bytes = b""  # the sharp copy crops are cut from (same format); empty when it is `raw`
    full_width: int = 0
    full_height: int = 0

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


def _page(number: int, file: int, name: str, page: int | None, im: Image.Image, photo: bool,
          text: str = "") -> SourcePage:
    """A source page from its sharp copy: the AI's copy is made from it when the sharp one is too big."""
    size = fit_size(*im.size, MAX_MODEL_SIDE)
    full = _encode(im, photo)
    if size == im.size:
        return SourcePage(number, file, name, page, im.width, im.height, full, photo, text, b"", im.width, im.height)
    small = im.resize(size, Image.LANCZOS)
    return SourcePage(number, file, name, page, small.width, small.height, _encode(small, photo), photo, text,
                      full, im.width, im.height)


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
            scale = min(PDF_DPI / 72, PDF_LONG_SIDE / max(pw, ph, 1))
            im = _rgb(page.render(scale=scale).to_pil())
            try:
                tp = page.get_textpage()
                text = tp.get_text_bounded().replace("\r\n", "\n").replace("\r", "\n").strip()
                tp.close()
            except Exception:
                text = ""
            page.close()
            pages.append(_page(first + len(pages), file, name, i + 1, im, False, text))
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
    long = max(im.size)
    if long > PICTURE_LONG_SIDE:
        im = im.resize((max(1, round(im.width * PICTURE_LONG_SIDE / long)),
                        max(1, round(im.height * PICTURE_LONG_SIDE / long))), Image.LANCZOS)
    return _page(number, file, name, None, im, photo)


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
                raise SourceError("too_many_pages", f"{a.name}: {n} > {MAX_PDF_PAGES}")
            opened.append(("pdf", a, doc))
            total += n
        else:
            im = _open_picture(a.raw)
            if im is None:
                raise SourceError("needs_pdf", a.name)
            opened.append(("picture", a, im))
            total += 1
    if total > MAX_TOTAL_PAGES:
        for kind, _, obj in opened:
            if kind == "pdf":
                obj.close()
        raise SourceError("too_many_pages", f"{total} > {MAX_TOTAL_PAGES}")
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
    """The picture cut from a page's sharp copy (PNG, or JPEG for a photo page); box None is the whole page.
    The box is in pixels of the AI's copy. A ValueError says what is wrong with the box, in words the AI can fix."""
    if box is None:
        return page.full or page.raw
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
    fx = (page.full_width / page.width) if page.full else 1.0
    fy = (page.full_height / page.height) if page.full else 1.0
    with Image.open(io.BytesIO(page.full or page.raw)) as im:
        im = _rgb(im)
        bx0, bx1 = sorted((min(max(box[0], 0), page.width), min(max(box[2], 0), page.width)))
        by0, by1 = sorted((min(max(box[1], 0), page.height), min(max(box[3], 0), page.height)))
        inner = (math.floor(bx0 * fx), math.floor(by0 * fy), math.ceil(bx1 * fx), math.ceil(by1 * fy))
        outer = (max(0, math.floor(cut[0] * fx)), max(0, math.floor(cut[1] * fy)),
                 min(im.width, math.ceil(cut[2] * fx)), min(im.height, math.ceil(cut[3] * fy)))
        return _encode(im.crop(trim_margin(im, inner, outer)), page.photo)


INK = 40  # how far from the paper's shade a pixel must be to count as ink
GAP = 3   # pixels kept clear of other ink


def trim_margin(im: Image.Image, inner: tuple[int, int, int, int], outer: tuple[int, int, int, int]):
    """The cut with a margin that does not reach other ink. On each side the margin (inner -> outer) stops a few
    pixels before ink it meets: text of a nearby question, an answer mark. When the box's own edge has ink, the
    figure goes on past the box, and the whole margin is kept."""
    gray = im.convert("L")
    hist = gray.histogram()
    paper = max(range(256), key=lambda v: hist[v])
    mask = gray.point(lambda v: 255 if abs(v - paper) > INK else 0)

    def ink(x0, y0, x1, y1) -> bool:
        if x1 <= x0 or y1 <= y0:
            return False
        return mask.crop((x0, y0, x1, y1)).getbbox() is not None

    ix0, iy0, ix1, iy1 = inner
    ox0, oy0, ox1, oy1 = outer
    ix0, iy0 = max(ix0, ox0), max(iy0, oy0)
    ix1, iy1 = min(max(ix1, ix0 + 1), ox1), min(max(iy1, iy0 + 1), oy1)

    def reach(edge_has_ink: bool, strips) -> int:
        """How many of the margin's pixels to keep on one side; strips(k) is the k-th strip outward."""
        if edge_has_ink:
            return len(strips)
        for k, strip in enumerate(strips):
            if ink(*strip):
                return max(0, k - GAP)
        return len(strips)

    # top and bottom strips span the whole margin width, so ink in the corners counts too
    top = reach(ink(ix0, iy0, ix1, iy0 + 1), [(ox0, iy0 - k - 1, ox1, iy0 - k) for k in range(iy0 - oy0)])
    bottom = reach(ink(ix0, iy1 - 1, ix1, iy1), [(ox0, iy1 + k, ox1, iy1 + k + 1) for k in range(oy1 - iy1)])
    y0, y1 = iy0 - top, iy1 + bottom
    left = reach(ink(ix0, iy0, ix0 + 1, iy1), [(ix0 - k - 1, y0, ix0 - k, y1) for k in range(ix0 - ox0)])
    right = reach(ink(ix1 - 1, iy0, ix1, iy1), [(ix1 + k, y0, ix1 + k + 1, y1) for k in range(ox1 - ix1)])
    return (ix0 - left, y0, ix1 + right, y1)
