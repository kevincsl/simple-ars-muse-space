import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from simple_ars_console.sets import SetLocked, SetStore, has_comments, slugify

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def store(tmp_path):
    (tmp_path / "sets").mkdir()
    (tmp_path / "backups").mkdir()
    return SetStore(tmp_path)


def test_slugify_chinese_title():
    taken: set[str] = set()
    assert slugify("期中複習", taken) == "set"
    taken.add("set")
    assert slugify("期中複習", taken) == "set-2"


def test_slugify_punctuation_and_slashes():
    assert slugify("a/b\\c?..", set()) == "a-b-c"
    assert len(slugify("x" * 100, set())) <= 40


def test_create_get_save_roundtrip(store):
    stem = store.create("My Talk", "en")
    data = store.get(stem)
    assert data["title"] == "My Talk" and data["language"] == "en"
    assert store.check(stem).ok
    data["future_key"] = 1
    data["code"] = "1810"
    res = store.save(stem, data)
    assert res.ok
    again = store.get(stem)
    assert again["future_key"] == 1
    assert again["code"] == "1810"
    assert 'code: "1810"' in store.yaml_path(stem).read_text(encoding="utf-8")
    assert list(again)[0] == "title"
    [s] = store.list()
    assert (s.stem, s.title, s.questions, s.language, s.audience) == (stem, "My Talk", 1, "en", "anonymous")


def test_save_writes_backup_and_keeps_20(store):
    stem = store.create("T", "en")
    for i in range(25):
        data = store.get(stem)
        data["subtitle"] = f"v{i}"
        store.save(stem, data)
    backups = list((store.root / "backups" / stem).glob("*.yaml"))
    assert len(backups) == 20


def test_save_invalid_still_saves_and_reports(store):
    stem = store.create("T", "en")
    data = store.get(stem)
    data["questions"] = []
    res = store.save(stem, data)
    assert not res.ok and res.errors
    assert store.get(stem)["questions"] == []


def test_check_matches_engine_check(store):
    stem = "sample-pictures"
    d = store.root / "sets" / stem
    (d / "figures").mkdir(parents=True)
    shutil.copy(REPO / "questions" / "sample-pictures.yaml", d / f"{stem}.yaml")
    shutil.copytree(REPO / "questions" / "figures" / "sample-pictures", d / "figures" / "sample-pictures")
    res = store.check(stem)
    assert res.ok, res.errors
    out = subprocess.run([sys.executable, "-m", "simple_ars", "--check", str(store.yaml_path(stem))],
                         capture_output=True, text=True, check=True).stdout
    assert res.pictures and res.pictures in out


def test_locked_set_refuses_changes(store):
    stem = store.create("T", "en")
    store.lock(stem)
    assert store.locked(stem)
    with pytest.raises(SetLocked):
        store.save(stem, store.get(stem))
    with pytest.raises(SetLocked):
        store.delete(stem)
    with pytest.raises(SetLocked):
        store.add_picture(stem, "a.png", b"x")
    store.unlock(stem)
    assert not store.locked(stem)
    store.save(stem, store.get(stem))


def test_delete_keeps_a_copy(store):
    stem = store.create("T", "en")
    store.delete(stem)
    assert store.list() == []
    kept = list((store.root / "backups" / stem).glob("deleted-*/" + f"{stem}.yaml"))
    assert len(kept) == 1


def test_duplicate(store):
    stem = store.create("T", "en")
    copy = store.duplicate(stem)
    assert copy != stem and store.check(copy).ok
    assert len(store.list()) == 2


def test_add_picture_rejects_non_png_jpeg(store):
    stem = store.create("T", "en")
    with pytest.raises(ValueError):
        store.add_picture(stem, "a.png", b"GIF89a....")
    png = (REPO / "questions" / "figures" / "sample-pictures" / "clock.png").read_bytes()
    rel = store.add_picture(stem, "../My Clock!.png", png)
    assert rel == f"figures/{stem}/My-Clock.png"
    assert (store.root / "sets" / stem / rel).read_bytes() == png


def test_has_comments():
    assert has_comments("# hi\na: 1")
    assert has_comments("a: 1  # note")
    assert not has_comments('a: "x # y"\nb: 2')
