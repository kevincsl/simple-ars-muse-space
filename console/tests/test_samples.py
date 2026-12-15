import io
from pathlib import Path

import pytest

import simple_ars
from simple_ars_console import samples
from simple_ars_console.bundle import import_file
from simple_ars_console.samples import add, default_dir, files
from simple_ars_console.settings import Settings
from simple_ars_console.sets import SetStore


def _png() -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, "PNG")
    return buf.getvalue()


def _q(title, lang, extra=""):
    return (f"title: {title}\nlanguage: {lang}\n{extra}questions:\n"
            "  - id: q1\n    type: choice\n    title: Q\n    options: [Y, N]\n")


def make_samples(folder: Path) -> Path:
    """A fake questions/ folder: plain, pictures and party (with a logo) samples in both languages."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "figures/sample-pictures").mkdir(parents=True)
    (folder / "figures/sample-pictures/a.png").write_bytes(_png())
    (folder / "logos").mkdir()
    for lang, suffix, tag in (("en", ".yaml", "EN"), ("zh-TW", ".zh-TW.yaml", "ZH")):
        (folder / f"sample{suffix}").write_text(_q(f"Plain {tag}", lang), encoding="utf-8")
        pic = ("title: Pictures %s\nlanguage: %s\nquestions:\n  - id: q1\n    type: choice\n    title: Q\n"
               "    image: figures/sample-pictures/a.png\n    options: [Y, N]\n" % (tag, lang))
        (folder / f"sample-pictures{suffix}").write_text(pic, encoding="utf-8")
        logo = f"logos/sample-party{'' if lang == 'en' else '.zh-TW'}.svg"
        (folder / logo).write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
        (folder / f"sample-party{suffix}").write_text(
            _q(f"Party {tag}", lang, f"theme:\n  logo: {logo}\n"), encoding="utf-8")
    return folder


@pytest.fixture
def d(tmp_path):
    return make_samples(tmp_path / "questions")


@pytest.fixture
def store(tmp_path):
    return SetStore(tmp_path / "data")


STEMS = ["sample", "sample-party", "sample-pictures"]


def test_files_by_language(d):
    assert [p.name for p in files(d, "en")] == ["sample-party.yaml", "sample-pictures.yaml", "sample.yaml"]
    assert [p.name for p in files(d, "zh-TW")] == [
        "sample-party.zh-TW.yaml", "sample-pictures.zh-TW.yaml", "sample.zh-TW.yaml"]
    with pytest.raises(ValueError):
        files(d, "fr")


def test_add_english_only(d, store):
    r = add(store, d, "en")
    assert sorted(s.stem for s in store.list()) == STEMS
    assert {s.language for s in store.list()} == {"en"}
    assert r.skipped == r.failed == []


def test_add_chinese_uses_plain_stems(d, store):
    add(store, d, "zh-TW")
    assert sorted(s.stem for s in store.list()) == STEMS
    assert all(s.title.endswith("ZH") for s in store.list())


def test_add_copies_pictures_and_logo(d, store):
    add(store, d, "zh-TW")
    assert (store.yaml_path("sample-pictures").parent / "figures/sample-pictures/a.png").is_file()
    assert (store.yaml_path("sample-party").parent / "logos/sample-party.zh-TW.svg").is_file()
    assert all(store.check(stem).ok for stem in STEMS)


def test_add_twice_adds_nothing_new(d, store):
    add(store, d, "en")
    r = add(store, d, "en")
    assert r.added == []
    assert sorted(r.skipped) == ["Party EN", "Pictures EN", "Plain EN"]
    assert len(store.list()) == 3


def test_add_renames_when_stem_taken(d, store):
    import_file(store, "sample-party.yaml", _q("Other", "en").encode())
    r = add(store, d, "en")
    assert "sample-party-2" in r.added
    text = store.yaml_path("sample-party-2").read_text(encoding="utf-8")
    assert "logos/sample-party.svg" in text
    assert (store.yaml_path("sample-party-2").parent / "logos/sample-party.svg").is_file()
    assert store.check("sample-party-2").ok


def test_add_renames_pictures_when_stem_taken(d, store):
    import_file(store, "sample-pictures.yaml", _q("Other", "en").encode())
    add(store, d, "en")
    assert "figures/sample-pictures-2/a.png" in store.yaml_path("sample-pictures-2").read_text(encoding="utf-8")
    assert store.check("sample-pictures-2").ok


def test_add_reports_failed_sample(d, store):
    (d / "figures/sample-pictures/a.png").unlink()
    r = add(store, d, "en")
    assert r.failed == ["sample-pictures.yaml"]
    assert sorted(r.added) == ["sample", "sample-party"]


def test_default_dir_none_without_samples(tmp_path, monkeypatch):
    fake = tmp_path / "a/b/c/simple_ars/__init__.py"
    fake.parent.mkdir(parents=True)
    fake.write_text("")
    monkeypatch.setattr(simple_ars, "__file__", str(fake))
    assert default_dir() is None


@pytest.mark.parametrize("lang", ["en", "zh-TW"])
def test_real_samples_check_ok(lang, store):
    d = default_dir()
    assert d is not None
    r = add(store, d, lang)
    assert r.failed == []
    assert len(r.added) == len(files(d, lang))
    assert all(store.check(stem).ok for stem in r.added)


def test_ask_samples_round_trip(tmp_path):
    assert Settings().ask_samples is True
    Settings(ask_samples=False).save(tmp_path)
    assert Settings.load(tmp_path).ask_samples is False


def test_ask_samples_non_bool_loads_true(tmp_path):
    (tmp_path / "settings.json").write_text('{"ask_samples": "no"}', encoding="utf-8")
    assert Settings.load(tmp_path).ask_samples is True


def test_same_picture_twice_imports_without_warning(tmp_path):
    import warnings
    d = make_samples(tmp_path / "s")
    two = ("title: Twice\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: Q\n"
           "    image: figures/sample-pictures/a.png\n    options: [Y, N]\n"
           "  - id: q2\n    type: choice\n    title: Q2\n    image: figures/sample-pictures/a.png\n"
           "    options: [Y, N]\n")
    (d / "sample-twice.yaml").write_text(two, encoding="utf-8")
    store = SetStore(tmp_path / "data")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        r = add(store, d, "en")
    assert r.failed == []
    assert any(s.title == "Twice" for s in store.list())
