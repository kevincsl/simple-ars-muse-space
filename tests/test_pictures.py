from conftest import jpeg_bytes, png_bytes
from simple_ars.pictures import check_picture, letter, sniff


def test_sniff_png_and_jpeg():
    assert sniff(png_bytes(640, 480)) == ("png", 640, 480)
    assert sniff(jpeg_bytes(800, 600)) == ("jpg", 800, 600)
    assert sniff(b"GIF89a....") is None and sniff(b"") is None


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
    (tmp_path / "pic.gif").write_bytes(b"GIF89a")
    (tmp_path / "big.png").write_bytes(png_bytes(10, 10) + b"\0" * (20 * 1024 * 1024))
    for value, needle in [("missing.png", "not found"), ("pic.gif", ".png, .jpg or .jpeg"),
                          ("fake.png", "not a PNG or JPEG"), ("big.png", "at most 20 MB"),
                          (["a.png", "b.png"], "one file path"), ("", "one file path"), (5, "one file path")]:
        pic, errors, _ = check_picture(value, tmp_path, "question 'q1': image")
        assert pic is None and len(errors) == 1 and needle in errors[0]
        assert errors[0].startswith("question 'q1': image")


def test_without_base_dir_checks_extension_only():
    pic, errors, _ = check_picture("x/y.jpg", None, "w")
    assert errors == [] and pic.kind == ""
    assert check_picture("x/y.gif", None, "w")[1]


def test_letter():
    assert [letter(i) for i in range(8)] == list("ABCDEFGH")
