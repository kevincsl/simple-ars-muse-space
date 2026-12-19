"""Attachments turned into numbered source pages, and crops cut out of them."""
import io
import zipfile

import pytest
from PIL import Image, ImageDraw

from simple_ars_console import sources
from simple_ars_console.aiq import Attachment
from simple_ars_console.sources import SourceError, crop, crop_box, prepare


def picture(fmt: str, size=(300, 200), color="red", **save) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, format=fmt, **save)
    return b.getvalue()


def pdf(pages: int = 2, size=(595, 842), text=True) -> bytes:
    """A small hand-written PDF with `pages` pages, each with one line of text."""
    w, h = size
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{4 + 2 * i} 0 R" for i in range(pages)), pages),
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i in range(pages):
        stream = f"BT /F1 24 Tf 50 {h - 80} Td (Question {i + 1}: What is 2 + {i}?) Tj ET" if text else ""
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] "
                    f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>")
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out = b"%PDF-1.4\n"
    offsets = []
    for n, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def att(raw: bytes, name="file") -> Attachment:
    return Attachment(name, "application/octet-stream", raw)


def test_pdf_of_two_pages_gives_two_pages_with_sizes_and_text():
    pages = prepare([att(pdf(2), "quiz.pdf")])
    assert [p.number for p in pages] == [1, 2]
    for n, p in enumerate(pages, 1):
        # the sharp copy is 200 dpi (A4: 1654 x 2339); the AI's copy fits what the AI reads without shrinking
        assert abs(p.full_width - 1654) <= 1 and p.full_height == 2339
        assert Image.open(io.BytesIO(p.full)).size == (p.full_width, p.full_height)
        assert -(-p.width // 28) * -(-p.height // 28) <= sources.MAX_VISUAL_TOKENS
        assert p.height > p.width and p.height > 2000 and abs(p.width / p.height - 1654 / 2339) < 0.01
        assert p.origin == f"file 1, page {n}" and p.file_name == "quiz.pdf"
        assert f"Question {n}" in p.text
        im = Image.open(io.BytesIO(p.raw))
        assert im.format == "PNG" and im.size == (p.width, p.height) and p.mime == "image/png"


def test_numbering_continues_and_files_are_counted():
    pages = prepare([att(picture("PNG"), "a.png"), att(pdf(2), "b.pdf")], first=4, file_offset=1)
    assert [p.number for p in pages] == [4, 5, 6]
    assert [p.origin for p in pages] == ["file 2", "file 3, page 1", "file 3, page 2"]


def test_exif_rotation_is_made_upright():
    im = Image.new("RGB", (400, 200), "white")
    ImageDraw.Draw(im).rectangle((0, 0, 50, 50), fill="red")
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 degrees clockwise to show
    b = io.BytesIO()
    im.save(b, format="JPEG", exif=exif.tobytes())
    (page,) = prepare([att(b.getvalue(), "photo.jpg")])
    assert (page.width, page.height) == (200, 400)
    assert page.mime == "image/jpeg" and page.photo
    shown = Image.open(io.BytesIO(page.raw)).convert("RGB")
    r, g, _ = shown.getpixel((175, 25))  # the red corner is now top right
    assert r > 200 and g < 80


@pytest.mark.parametrize("fmt", ["WEBP", "GIF", "BMP", "TIFF"])
def test_other_picture_formats_become_png(fmt):
    (page,) = prepare([att(picture(fmt), f"x.{fmt.lower()}")])
    assert page.mime == "image/png" and (page.width, page.height) == (300, 200) and not page.photo
    assert Image.open(io.BytesIO(page.raw)).format == "PNG"


def test_heic_is_read():
    pytest.importorskip("pillow_heif")
    import pillow_heif
    pillow_heif.register_heif_opener()
    try:
        raw = picture("HEIF")
    except Exception:
        pytest.skip("this pillow-heif cannot write HEIC")
    (page,) = prepare([att(raw, "IMG_0001.HEIC")])
    assert (page.width, page.height) == (300, 200) and page.photo


def test_big_picture_shrunk_to_2000_and_within_model_limit():
    (page,) = prepare([att(picture("PNG", size=(4000, 3000)), "big.png")])
    assert max(page.width, page.height) <= 2000
    assert -(-page.width // 28) * -(-page.height // 28) <= sources.MAX_VISUAL_TOKENS
    assert (page.full_width, page.full_height) == (2000, 1500)
    (sq,) = prepare([att(picture("PNG", size=(2400, 2400)), "square.png")])
    assert -(-sq.width // 28) * -(-sq.height // 28) <= sources.MAX_VISUAL_TOKENS
    assert (sq.full_width, sq.full_height) == (2000, 2000) and sq.width < 2000
    assert Image.open(io.BytesIO(crop(sq, None))).size == (2000, 2000)


def test_crop_is_cut_from_the_sharp_copy():
    im = Image.new("RGB", (2400, 2400), "white")
    ImageDraw.Draw(im).rectangle((1200, 1200, 1599, 1599), fill="blue")
    b = io.BytesIO()
    im.save(b, format="PNG")
    (page,) = prepare([att(b.getvalue(), "sq.png")])
    f = page.width / 2000  # sharp copy 2000 x 2000, AI copy smaller
    box = [1000 * f, 1000 * f, 1333.33 * f, 1333.33 * f]  # the square, in the AI's pixels
    out = Image.open(io.BytesIO(crop(page, box))).convert("RGB")
    m = sources.margin(page.width, page.height) / f
    assert abs(out.width - (333.33 + 2 * m)) <= 4 and abs(out.height - out.width) <= 1
    assert out.getpixel((out.width // 2, out.height // 2)) == (0, 0, 255)


def test_transparent_png_on_white():
    b = io.BytesIO()
    Image.new("RGBA", (40, 40), (0, 0, 0, 0)).save(b, format="PNG")
    (page,) = prepare([att(b.getvalue(), "t.png")])
    assert Image.open(io.BytesIO(page.raw)).convert("RGB").getpixel((5, 5)) == (255, 255, 255)


def office_file() -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
    return b.getvalue()


@pytest.mark.parametrize("raw", [office_file(), b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100,
                                 b"hello, plain text", b"PK\x03\x04junk"])
def test_word_zip_and_other_files_refused(raw):
    with pytest.raises(SourceError) as e:
        prepare([att(raw, "quiz.docx")])
    assert e.value.code == "needs_pdf" and "quiz.docx" in str(e.value)


def test_name_does_not_matter_only_content():
    (page,) = prepare([att(picture("PNG"), "looks-like.docx")])
    assert page.mime == "image/png"


def test_broken_pdf_refused():
    with pytest.raises(SourceError) as e:
        prepare([att(b"%PDF-1.4\nnot really", "broken.pdf")])
    assert e.value.code == "bad_attachment"


def test_page_caps():
    with pytest.raises(SourceError) as e:
        prepare([att(pdf(21, size=(100, 100), text=False), "long.pdf")])
    assert e.value.code == "too_many_pages" and "long.pdf" in str(e.value)
    ok = prepare([att(pdf(20, size=(100, 100), text=False), "twenty.pdf")])
    assert len(ok) == 20
    with pytest.raises(SourceError) as e:
        prepare([att(pdf(11, size=(100, 100), text=False), "more.pdf")], already=20)
    assert e.value.code == "too_many_pages"
    with pytest.raises(SourceError):
        prepare([att(pdf(20, size=(100, 100), text=False)), att(pdf(11, size=(100, 100), text=False))])


# ---- crops ---------------------------------------------------------------------------------------------------

def test_crop_box_margin_and_clamp():
    # page 1000 x 800: margin is 2 % of 1000 = 20 px
    assert crop_box((100, 100, 300, 200), 1000, 800) == (80, 80, 320, 220)
    assert crop_box((0, 0, 1000, 800), 1000, 800) == (0, 0, 1000, 800)
    assert crop_box((5, 790, 100, 800), 1000, 800, ) is None  # 10 px high: too small
    # small page: at least 8 px margin
    assert crop_box((50, 50, 100, 100), 200, 150) == (42, 42, 108, 108)
    # given backwards: put in order
    assert crop_box((300, 200, 100, 100), 1000, 800) == (80, 80, 320, 220)


def test_crop_refuses_tiny_and_outside_boxes():
    (page,) = prepare([att(picture("PNG", size=(1000, 800)), "p.png")])
    for box, word in (((10, 10, 20, 200), "too small"), ((900, 700, 1300, 900), "outside"),
                      ((-200, 0, 100, 100), "outside"), ((1, 2, 3), "four numbers"),
                      (("a", 0, 10, 10), "four numbers"), ((True, 0, 100, 100), "four numbers")):
        with pytest.raises(ValueError) as e:
            crop(page, list(box))
        assert word in str(e.value), (box, str(e.value))


def test_crop_cuts_the_right_part_in_png():
    im = Image.new("RGB", (1000, 800), "white")
    ImageDraw.Draw(im).rectangle((400, 300, 599, 499), fill="blue")
    b = io.BytesIO()
    im.save(b, format="PNG")
    (page,) = prepare([att(b.getvalue(), "p.png")])
    out = Image.open(io.BytesIO(crop(page, [400, 300, 600, 500])))
    assert out.format == "PNG" and out.size == (240, 240)
    assert out.convert("RGB").getpixel((120, 120)) == (0, 0, 255)
    assert out.convert("RGB").getpixel((5, 5)) == (255, 255, 255)
    whole = Image.open(io.BytesIO(crop(page, None)))
    assert whole.size == (1000, 800)


def test_crop_of_photo_page_is_jpeg():
    (page,) = prepare([att(picture("JPEG", size=(1000, 800)), "p.jpg")])
    assert Image.open(io.BytesIO(crop(page, [100, 100, 500, 500]))).format == "JPEG"


def test_crop_slightly_past_the_edge_is_clamped():
    (page,) = prepare([att(picture("PNG", size=(1000, 800)), "p.png")])
    out = Image.open(io.BytesIO(crop(page, [900, 700, 1010, 805])))
    assert out.size == (120, 120)


def test_listing_gives_sizes_origin_and_text():
    pages = prepare([att(pdf(1), "quiz.pdf")])
    text = sources.listing(pages)
    assert "Page 1: file 1, page 1 (quiz.pdf)" in text and f"{pages[0].width} x {pages[0].height} pixels" in text
    assert "Question 1" in text


def test_margin_stops_before_nearby_ink():
    """A figure with question text just above and an answer mark just right: the margin does not reach them."""
    im = Image.new("RGB", (1000, 800), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((300, 300, 499, 499), outline="black", width=3)  # the figure
    d.rectangle((300, 280, 600, 288), fill="black")  # a line of text 12 px above it
    d.ellipse((510, 380, 530, 400), outline="green", width=3)  # an answer mark 11 px to the right
    b = io.BytesIO()
    im.save(b, format="PNG")
    (page,) = prepare([att(b.getvalue(), "p.png")])
    out = Image.open(io.BytesIO(crop(page, [298, 298, 502, 502]))).convert("L")
    # the margin (20 px) stops short above and to the right, and is whole below and to the left
    assert out.point(lambda v: 255 if v < 100 else 0).getbbox() is not None
    w, h = out.size
    # box 204 px; above: 9 clear rows, 3 kept clear of the text -> 6; right: 8 clear columns -> 5
    assert (w, h) == (204 + 20 + 5, 204 + 6 + 20), out.size
    top = out.crop((0, 0, w, 3))
    assert top.getextrema()[0] > 200  # no text line in the top rows


def test_margin_kept_when_the_figure_goes_past_the_box():
    im = Image.new("RGB", (1000, 800), "white")
    ImageDraw.Draw(im).rectangle((300, 300, 520, 499), fill="blue")
    b = io.BytesIO()
    im.save(b, format="PNG")
    (page,) = prepare([att(b.getvalue(), "p.png")])
    out = Image.open(io.BytesIO(crop(page, [300, 300, 500, 500])))
    assert out.size == (240, 240)
