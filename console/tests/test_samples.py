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
    s = SetStore(tmp_path / "data")
    s.sets_dir.mkdir(parents=True)
    return s


def summaries(store):
    return store.listing("").sets


STEMS = ["sample", "sample-party", "sample-pictures"]
ZH_STEMS = ["sample-party.zh-TW", "sample-pictures.zh-TW", "sample.zh-TW"]


def test_files_by_language(d):
    assert [p.name for p in files(d, "en")] == ["sample-party.yaml", "sample-pictures.yaml", "sample.yaml"]
    assert [p.name for p in files(d, "zh-TW")] == [
        "sample-party.zh-TW.yaml", "sample-pictures.zh-TW.yaml", "sample.zh-TW.yaml"]
    with pytest.raises(ValueError):
        files(d, "fr")


def test_add_english_only(d, store):
    r = add(store, d, "en")
    assert sorted(r.added) == STEMS == store.all_sets()  # in the top folder
    assert {s.language for s in summaries(store)} == {"en"}
    assert r.skipped == r.failed == []
    assert (store.sets_dir / "sample-party.yaml").is_file()


def test_add_chinese_keeps_the_core_file_names(d, store):
    add(store, d, "zh-TW")
    assert store.all_sets() == ZH_STEMS
    assert (store.sets_dir / "sample-party.zh-TW.yaml").is_file()
    assert all(s.title.endswith("ZH") for s in summaries(store))


def test_add_both_languages_share_pictures(d, store):
    add(store, d, "zh-TW")
    add(store, d, "en")
    assert len(store.all_sets()) == 6
    assert sorted(p.name for p in (store.sets_dir / "figures").iterdir()) == ["sample-pictures"]
    assert all(store.check(sid).ok for sid in store.all_sets())


def test_add_copies_pictures_and_logo(d, store):
    add(store, d, "zh-TW")
    assert (store.sets_dir / "figures/sample-pictures/a.png").is_file()
    assert (store.sets_dir / "logos/sample-party.zh-TW.svg").is_file()
    assert all(store.check(stem).ok for stem in ZH_STEMS)


def test_add_twice_adds_nothing_new(d, store):
    add(store, d, "en")
    r = add(store, d, "en")
    assert r.added == []
    assert sorted(r.skipped) == ["sample-party.yaml", "sample-pictures.yaml", "sample.yaml"]
    assert len(store.all_sets()) == 3


def test_add_skips_only_names_in_the_top_folder(d, store):
    (store.sets_dir / "old").mkdir()
    import_file(store, "sample.yaml", _q("Mine", "en").encode(), "old")
    r = add(store, d, "en")
    assert sorted(r.added) == STEMS and r.skipped == []


def test_add_skips_a_sample_whose_name_is_taken(d, store):
    import_file(store, "sample-party.yml", _q("Other", "en").encode())
    r = add(store, d, "en")
    assert r.skipped == ["sample-party.yaml"] and "sample-party-2" not in store.all_sets()
    assert store.get("sample-party")["title"] == "Other"


def test_add_logo_clash_gets_a_new_name(d, store):
    (store.sets_dir / "logos").mkdir()
    (store.sets_dir / "logos/sample-party.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'><g/></svg>",
                                                          encoding="utf-8")
    add(store, d, "en")
    assert store.get("sample-party")["theme"]["logo"] == "logos/sample-party-2.svg"
    assert store.check("sample-party").ok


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
    assert sorted(r.added) == sorted(p.name[: -len(".yaml")] for p in files(d, lang))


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
    store.sets_dir.mkdir(parents=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        r = add(store, d, "en")
    assert r.failed == []
    assert any(s.title == "Twice" for s in summaries(store))
