import io
import os
import re
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from conftest import gif_bytes, jpeg_bytes, line_drawing_png, png_bytes
from simple_ars.pictures import PagePictures, Picture, PictureStore, check_picture, letter, shrink, sniff


def test_sniff_png_and_jpeg():
    assert sniff(png_bytes(640, 480)) == ("png", 640, 480)
    assert sniff(jpeg_bytes(800, 600)) == ("jpg", 800, 600)
    assert sniff(b"GIF89a....") is None and sniff(b"") is None


def test_sniff_gif87a_and_gif89a():
    header = struct.pack("<HH", 320, 200) + b"\x00\x00\x00"
    assert sniff(b"GIF87a" + header) == ("gif", 320, 200)
    assert sniff(b"GIF89a" + header) == ("gif", 320, 200)
    assert sniff(gif_bytes(64, 48, frames=3)) == ("gif", 64, 48)
    assert sniff(b"GIF89a\x40\x01") is None  # too short for the size
    assert sniff(b"GIF90a" + header) is None


def test_check_picture_accepts_gif_and_a_fake_gif_is_an_error(tmp_path):
    (tmp_path / "spin.gif").write_bytes(gif_bytes(64, 48, frames=3))
    pic, errors, _ = check_picture("spin.gif", tmp_path, "w")
    assert errors == [] and pic.kind == "gif" and (pic.width, pic.height) == (64, 48)
    (tmp_path / "fake.gif").write_bytes(b"this is not a picture at all")
    pic, errors, _ = check_picture("fake.gif", tmp_path, "question 'q1': image")
    assert pic is None and errors == [f"question 'q1': image: not a PNG, JPEG or GIF file: {tmp_path / 'fake.gif'}"]
    (tmp_path / "png.gif").write_bytes(png_bytes(10, 10))  # renamed: the file itself decides
    assert check_picture("png.gif", tmp_path, "w")[0].kind == "png"
    assert check_picture("x/y.GIF", None, "w")[1] == []


def test_check_picture_ok_relative_and_unicode(tmp_path):
    (tmp_path / "figs").mkdir()
    (tmp_path / "figs" / "圖 1.png").write_bytes(png_bytes(100, 50))
    pic, errors, warnings = check_picture("figs/圖 1.png", tmp_path, "question 'q1': image")
    assert errors == [] and warnings == []
    assert pic.kind == "png" and (pic.width, pic.height) == (100, 50) and pic.path.is_absolute()


def test_extension_that_lies_uses_signature(tmp_path):
    (tmp_path / "a.png").write_bytes(jpeg_bytes(10, 10))
    pic, errors, _ = check_picture("a.png", tmp_path, "w")
    assert errors == [] and pic.kind == "jpg"


def test_check_picture_errors(tmp_path):
    (tmp_path / "fake.png").write_bytes(b"GIF89a" + b"\0" * 20)
    (tmp_path / "pic.webp").write_bytes(b"RIFF")
    (tmp_path / "big.png").write_bytes(png_bytes(10, 10) + b"\0" * (20 * 1024 * 1024))
    for value, needle in [("missing.png", "not found"), ("pic.webp", ".png, .jpg, .jpeg or .gif"),
                          ("fake.png", "not a PNG, JPEG or GIF"), ("big.png", "at most 20 MB"),
                          (["a.png", "b.png"], "one file path"), ("", "one file path"), (5, "one file path")]:
        pic, errors, _ = check_picture(value, tmp_path, "question 'q1': image")
        assert pic is None and len(errors) == 1 and needle in errors[0]
        assert errors[0].startswith("question 'q1': image")


def test_without_base_dir_checks_extension_only():
    pic, errors, _ = check_picture("x/y.jpg", None, "w")
    assert errors == [] and pic.kind == ""
    assert check_picture("x/y.webp", None, "w")[1]


def test_letter():
    assert [letter(i) for i in range(8)] == list("ABCDEFGH")


# ---- shrinking and the store (real pixels made with Pillow)

def _save(img, fmt, **kw):
    out = io.BytesIO()
    img.save(out, fmt, **kw)
    return out.getvalue()


def _smooth_noise(w, h, mode="RGB"):
    """A photo-like picture: random colors at low resolution, blown up smoothly."""
    bands = len(mode)
    sw, sh = w // 100, h // 100
    small = Image.frombytes(mode, (sw, sh), os.urandom(sw * sh * bands))
    return small.resize((w, h), Image.Resampling.BICUBIC)


def noise_png_rgba(w, h):
    img = _smooth_noise(w, h, "RGBA")
    img.paste((0, 0, 0, 0), (0, 0, w // 2, h // 4))  # transparent corner
    return _save(img, "PNG")


def noise_jpeg(w, h, exif_orientation=None, smooth=True):
    img = _smooth_noise(w, h) if smooth else Image.frombytes("RGB", (w, h), os.urandom(w * h * 3))
    exif = Image.Exif()
    if exif_orientation:
        exif[0x0112] = exif_orientation
    return _save(img, "JPEG", quality=95, exif=exif)


def small_jpeg():
    return _save(Image.new("RGB", (3000, 2000), "navy"), "JPEG")


def test_small_files_sent_as_is():
    for data in (_save(Image.new("RGB", (3000, 2000), "white"), "PNG"), small_jpeg()):
        assert len(data) <= 150 * 1024
        sent = shrink(data)
        assert sent.data == data and not sent.shrunk


def test_big_line_drawing_png_stays_png():
    data = line_drawing_png(6000, 4000)
    assert len(data) > 150 * 1024
    sent = shrink(data)
    assert sent.kind == "png" and max(sent.width, sent.height) == 1600 and len(sent.data) <= 150 * 1024
    assert sent.shrunk and sent.original_kind == "png" and (sent.original_width, sent.original_height) == (6000, 4000)


def test_big_photo_png_becomes_jpeg_on_white():
    data = noise_png_rgba(2400, 1800)
    assert len(data) > 150 * 1024
    sent = shrink(data)
    assert sent.kind == "jpg" and len(sent.data) <= 300 * 1024 and max(sent.width, sent.height) <= 1600
    img = Image.open(io.BytesIO(sent.data))
    assert img.mode == "RGB" and img.size == (sent.width, sent.height)
    assert img.getpixel((5, 5)) == (255, 255, 255)  # the transparent corner is white


def test_big_jpeg_shrunk_and_upright():
    data = noise_jpeg(4000, 3000, exif_orientation=6)
    assert len(data) > 150 * 1024
    sent = shrink(data)
    assert sent.kind == "jpg" and (sent.width, sent.height) == (1200, 1600)


def test_small_jpeg_with_exif_rotation_reports_upright_size(tmp_path):
    data = _save(Image.new("RGB", (300, 200), "red"), "JPEG", exif=_exif(6))
    sent = shrink(data)
    assert sent.data == data and (sent.width, sent.height) == (200, 300)
    assert not sent.shrunk
    path = tmp_path / "r.jpg"
    path.write_bytes(data)
    store, _ = PictureStore.load([_q(_pic(path))])
    text, _ = store.summary()
    assert text.startswith("pictures: 1 file, ") and "shrunk" not in text and len(text.splitlines()) == 1


def _exif(orientation):
    exif = Image.Exif()
    exif[0x0112] = orientation
    return exif


def test_never_enlarged_never_bigger():
    data = noise_jpeg(500, 400, smooth=False)
    assert len(data) > 150 * 1024
    sent = shrink(data)
    assert max(sent.width, sent.height) <= 500 and len(sent.data) <= len(data)


def test_broken_file_is_value_error():
    with pytest.raises(ValueError):
        shrink(png_bytes(10, 10)[:30])
    with pytest.raises(ValueError):
        shrink(b"GIF89a" + b"x" * 200)


def test_truncated_big_file_is_value_error():
    with pytest.raises(ValueError):
        shrink(noise_jpeg(2000, 1500)[:200 * 1024])


def _q(image=None, option_images=(), type="choice"):
    return SimpleNamespace(image=image, option_images=tuple(option_images), type=type)


def _pic(path):
    kind, w, h = sniff(path.read_bytes())
    return Picture(path, kind, w, h, path.stat().st_size)


def test_store_dedupes_and_summary(tmp_path):
    big = tmp_path / "圖 1.png"
    big.write_bytes(line_drawing_png(6000, 4000))
    small = tmp_path / "s.jpg"
    small.write_bytes(small_jpeg())
    qs = [_q(_pic(big), [_pic(small), None]), _q(_pic(big)), _q(None, [_pic(small)])]
    store, warnings = PictureStore.load(qs)
    assert warnings == []
    assert len(store.all_urls(qs)) == 2
    assert store.urls(qs[0]) == store.all_urls(qs)
    ref = store.ref(_pic(big))
    assert (ref["w"], ref["h"]) == (1600, 1067) and ref["url"].startswith("/pic/") and ref["url"].endswith(".png")
    assert len(ref["url"].removeprefix("/pic/").split(".")[0]) == 10
    data, media = store.get(ref["url"].removeprefix("/pic/"))
    assert media == "image/png" and data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) <= 150 * 1024
    assert store.get("nope.png") is None and store.ref(None) is None
    text, total_warnings = store.summary()
    assert text.startswith("pictures: 2 files, ") and "(1 shrunk from" in text
    lines = text.splitlines()
    assert len(lines) == 2 and "圖 1.png" in lines[1] and "-> " in lines[1] and "PNG 6000×4000" in lines[1]
    assert total_warnings == []


def test_store_without_pictures_and_unreadable(tmp_path):
    store, warnings = PictureStore.load([_q(), _q(Picture(tmp_path / "x.png"))])
    assert warnings == [] and store.summary() == (None, []) and store.all_urls([]) == []
    broken = tmp_path / "b.png"
    broken.write_bytes(png_bytes(10, 10)[:30])
    store, warnings = PictureStore.load([_q(Picture(broken, "png", 10, 10, 30))])
    assert warnings == [] and len(store.errors) == 1 and "b.png" in store.errors[0]
    assert store.summary()[0] is None


def test_store_warns_over_300_kb_and_over_10_mb(tmp_path, monkeypatch):
    import simple_ars.pictures as pictures
    monkeypatch.setattr(pictures, "PICTURE_WARN_BYTES", 1000)
    monkeypatch.setattr(pictures, "PICTURES_TOTAL_WARN_BYTES", 2000)
    path = tmp_path / "p.jpg"
    path.write_bytes(small_jpeg())
    big = tmp_path / "q.png"
    big.write_bytes(line_drawing_png(6000, 4000))
    store, warnings = PictureStore.load([_q(_pic(path), [_pic(big)])])
    assert len(warnings) >= 1 and "still" in warnings[0]
    assert store.summary()[1]


def test_summary_small_total_in_kb(tmp_path):
    path = tmp_path / "tiny.png"
    path.write_bytes(_save(Image.new("RGB", (10, 10), "red"), "PNG"))
    store, _ = PictureStore.load([_q(_pic(path))])
    text, _ = store.summary(tmp_path)
    assert text == "pictures: 1 file, 1 KB as sent; every phone downloads these during the quiz"


def test_summary_kb_total_and_shrunk_from_mb(tmp_path):
    big = tmp_path / "big.png"
    big.write_bytes(line_drawing_png(6000, 4000))
    store, _ = PictureStore.load([_q(_pic(big))])
    first = store.summary(tmp_path)[0].splitlines()[0]
    assert re.fullmatch(r"pictures: 1 file, \d+ KB as sent \(1 shrunk from (\d+ KB|\d+\.\d MB)\); "
                        r"every phone downloads these during the quiz", first)


def test_store_messages_name_question_and_relative_path(tmp_path):
    good = tmp_path / "ok.png"
    good.write_bytes(_save(Image.new("RGB", (10, 10), "red"), "PNG"))
    (tmp_path / "figures" / "x").mkdir(parents=True)
    bad = tmp_path / "figures" / "x" / "bad.png"
    bad.write_bytes(png_bytes(10, 10)[:30])
    qs = [_q(), _q(), _q(_pic(good), [None, Picture(bad, "png", 10, 10, 30)]),
          _q(Picture(bad, "png", 10, 10, 30))]
    store, _ = PictureStore.load(qs, tmp_path)
    assert len(store.errors) == 1
    shown = Path("figures", "x", "bad.png")  # the path as this system writes it
    assert store.errors[0].startswith(f"question 3, option 2: picture {shown}: cannot open the picture: ")


def test_store_warning_names_question_and_relative_path(tmp_path, monkeypatch):
    import simple_ars.pictures as pictures
    monkeypatch.setattr(pictures, "PICTURE_WARN_BYTES", 10)
    path = tmp_path / "p.jpg"
    path.write_bytes(small_jpeg())
    _, warnings = PictureStore.load([_q(), _q(_pic(path))], tmp_path)
    assert warnings[0].startswith("question 2: picture p.jpg is still ")


@pytest.mark.parametrize("exc", [SyntaxError("bad exif"), Exception("odd")])
def test_strange_exif_is_a_clean_error(tmp_path, monkeypatch, exc):
    import simple_ars.pictures as pictures

    def boom(img):
        raise exc
    monkeypatch.setattr(pictures, "_upright_size", boom)
    path = tmp_path / "p.png"
    path.write_bytes(_save(Image.new("RGB", (10, 10), "red"), "PNG"))
    store, _ = PictureStore.load([_q(_pic(path))], tmp_path)
    assert len(store.errors) == 1 and store.errors[0].startswith("question 1: picture p.png: cannot read the picture")
    assert pictures.data_url(_pic(path)) is None


# ---- info-page pictures: kept as they are, for the presenter only

def test_page_pictures_kept_as_is_and_skipped_by_the_store(tmp_path):
    big = tmp_path / "big.png"
    big.write_bytes(line_drawing_png(6000, 4000))
    jpg = tmp_path / "s.jpg"
    jpg.write_bytes(small_jpeg())
    qs = [_q(_pic(big), type="page"), _q(_pic(jpg), type="page"), _q(_pic(big), type="page")]
    store, _ = PictureStore.load(qs)
    assert store.summary() == (None, []) and store.all_urls(qs) == [] and store.urls(qs[0]) == []
    pages, warnings = PagePictures.load(qs)
    assert pages.errors == [] and len(warnings) == 1  # the 6000×4000 one, once
    ref = pages.ref(_pic(big))
    name = ref["url"].removeprefix("/present/page-pic/")
    assert ref["url"].startswith("/present/page-pic/") and name.endswith(".png") and len(name.split(".")[0]) == 10
    assert (ref["w"], ref["h"]) == (6000, 4000)
    assert pages.get(name) == (big.read_bytes(), "image/png")
    jref = pages.ref(_pic(jpg))
    assert jref["url"].endswith(".jpg") and pages.get(jref["url"].rsplit("/", 1)[1])[1] == "image/jpeg"
    total = big.stat().st_size + jpg.stat().st_size
    from simple_ars.pictures import _size_text
    assert pages.summary() == f"Info-page pictures: 2, {_size_text(total)} in all (presenter only, not shrunk)"
    assert pages.get("nope.png") is None and pages.ref(None) is None


def test_page_pictures_warn_when_huge(tmp_path):
    ok = tmp_path / "ok.png"
    ok.write_bytes(line_drawing_png(3840, 2160))
    tall = tmp_path / "tall.png"
    tall.write_bytes(line_drawing_png(1000, 2200))
    heavy = tmp_path / "heavy.png"
    heavy.write_bytes(line_drawing_png(800, 600) + b"\0" * (8 * 1024 * 1024))
    qs = [_q(_pic(ok), type="page"), _q(_pic(tall), type="page"), _q(_pic(heavy), type="page")]
    pages, warnings = PagePictures.load(qs, tmp_path)
    assert pages.errors == [] and len(warnings) == 2
    assert warnings[0].startswith("question 2: info-page picture tall.png is 1000×2200, ")
    assert warnings[1].startswith("question 3: info-page picture heavy.png is 800×600, 8.0 MB; it is sent as is")
    assert warnings[1].endswith("so the presenter screen (and Presenter Remote over the tunnel) will be slow to "
                                "load it; about 1920×1080 is enough")


def test_page_pictures_ignore_questions_and_report_errors(tmp_path):
    big = tmp_path / "big.png"
    big.write_bytes(line_drawing_png(600, 400))
    pages, _ = PagePictures.load([_q(_pic(big)), _q(None, [_pic(big)])])
    assert pages.summary() is None and pages.ref(_pic(big)) is None
    gone = Picture(tmp_path / "figs" / "gone.png", "png", 10, 10, 30)
    broken = tmp_path / "b.png"
    broken.write_bytes(b"not a picture")
    pages, _ = PagePictures.load([_q(), _q(gone, type="page"), _q(Picture(broken, "png", 1, 1, 13), type="page")],
                                 tmp_path)
    assert pages.errors[0].startswith(f"question 2: picture {Path('figs', 'gone.png')}: cannot read it")
    assert pages.errors[1] == "question 3: picture b.png: not a PNG, JPEG or GIF file"
    assert pages.summary() is None


# ---- GIF pictures: animated ones are sent as they are, still ones like any other picture

def test_animated_gif_sent_byte_for_byte_even_when_big():
    data = gif_bytes(300, 300, frames=5, noise=True)
    assert len(data) > 150 * 1024
    sent = shrink(data)
    assert sent.data == data and sent.kind == "gif" and sent.animated and not sent.shrunk
    assert (sent.width, sent.height) == (300, 300) and sent.original_kind == "gif"


def test_small_still_gif_sent_as_is():
    data = gif_bytes(64, 48)
    sent = shrink(data)
    assert sent.data == data and sent.kind == "gif" and not sent.animated and not sent.shrunk


def test_big_still_gif_is_shrunk_like_other_pictures():
    data = gif_bytes(2400, 1800, noise=True)
    assert len(data) > 150 * 1024
    sent = shrink(data)
    assert sent.shrunk and sent.kind in ("png", "jpg") and not sent.animated
    assert sent.original_kind == "gif" and (sent.original_width, sent.original_height) == (2400, 1800)
    assert max(sent.width, sent.height) <= 1600 and len(sent.data) < len(data)


def test_store_serves_animated_gif_unchanged_and_names_it(tmp_path):
    spin = tmp_path / "figs" / "spin.gif"
    spin.parent.mkdir()
    spin.write_bytes(gif_bytes(300, 300, frames=5, noise=True))
    still = tmp_path / "dot.gif"
    still.write_bytes(gif_bytes(64, 48))
    qs = [_q(_pic(spin), [_pic(still)])]
    store, warnings = PictureStore.load(qs, tmp_path)
    assert warnings == []  # over 300 KB, but animated GIFs only warn above 1 MB
    ref = store.ref(_pic(spin))
    assert ref["url"].endswith(".gif") and (ref["w"], ref["h"]) == (300, 300)
    assert store.get(ref["url"].removeprefix("/pic/")) == (spin.read_bytes(), "image/gif")
    assert store.get(store.ref(_pic(still))["url"].removeprefix("/pic/")) == (still.read_bytes(), "image/gif")
    text, _ = store.summary(tmp_path)
    from simple_ars.pictures import _size_text
    total = spin.stat().st_size + still.stat().st_size
    assert text.splitlines()[0] == (f"pictures: 2 files, {_size_text(total)} as sent; "
                                    f"animated GIFs, sent as is: {Path('figs', 'spin.gif')}; "
                                    "every phone downloads these during the quiz")


def test_animated_gif_over_1_mb_warns_with_the_cost(tmp_path, monkeypatch):
    import simple_ars.pictures as pictures
    assert pictures.ANIMATED_GIF_WARN_BYTES == 1024 * 1024
    path = tmp_path / "spin.gif"
    path.write_bytes(gif_bytes(300, 300, frames=5, noise=True))
    monkeypatch.setattr(pictures, "ANIMATED_GIF_WARN_BYTES", 100 * 1024)
    store, warnings = PictureStore.load([_q(), _q(None, [_pic(path)])], tmp_path)
    size = pictures._size_text(path.stat().st_size)
    hundred = pictures._size_text(path.stat().st_size * 100)
    assert store.errors == [] and warnings == [
        f"question 2, option 1: picture spin.gif is an animated GIF of {size}; animated GIFs are sent as they "
        f"are, never shrunk, and every phone downloads it (100 phones: about {hundred}); keep it well under 1 MB"]


def test_animated_gif_is_never_an_error_however_big(tmp_path):
    from simple_ars.pictures import PICTURE_MAX_BYTES
    path = tmp_path / "spin.gif"
    path.write_bytes(gif_bytes(300, 300, frames=5, noise=True))
    store, warnings = PictureStore.load([_q(_pic(path))], tmp_path)
    assert store.errors == [] and PICTURE_MAX_BYTES == 20 * 1024 * 1024  # only the 20 MB file limit remains


def test_data_url_embeds_gif_as_it_is(tmp_path):
    import base64

    from simple_ars.pictures import data_url
    path = tmp_path / "spin.gif"
    path.write_bytes(gif_bytes(300, 300, frames=5, noise=True))
    url = data_url(_pic(path))
    assert url.startswith("data:image/gif;base64,")
    assert base64.b64decode(url.split(",", 1)[1]) == path.read_bytes()


def test_page_pictures_keep_gifs_and_warn_over_1_mb(tmp_path, monkeypatch):
    import simple_ars.pictures as pictures
    spin = tmp_path / "spin.gif"
    spin.write_bytes(gif_bytes(300, 300, frames=5, noise=True))
    still = tmp_path / "still.gif"
    still.write_bytes(gif_bytes(2400, 1800, noise=True))
    qs = [_q(_pic(spin), type="page"), _q(_pic(still), type="page")]
    pages, warnings = PagePictures.load(qs, tmp_path)
    assert pages.errors == [] and warnings == []
    ref = pages.ref(_pic(spin))
    assert ref["url"].endswith(".gif") and pages.get(ref["url"].rsplit("/", 1)[1]) == (spin.read_bytes(), "image/gif")
    monkeypatch.setattr(pictures, "ANIMATED_GIF_WARN_BYTES", 100 * 1024)
    pages, warnings = PagePictures.load(qs, tmp_path)
    size = pictures._size_text(spin.stat().st_size)
    assert warnings == [  # the still GIF is big too, but only animated GIFs get this warning
        f"question 1: info-page picture spin.gif is an animated GIF of {size}; it goes to the presenter screen "
        "only, as it is (phones never get it), but it is slow to load there and on Presenter Remote over the "
        "tunnel; keep it well under 1 MB"]
