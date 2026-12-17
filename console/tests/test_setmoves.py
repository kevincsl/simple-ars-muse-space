import shutil
from pathlib import Path

import pytest

from simple_ars_console import setmoves, trash
from simple_ars_console.sets import SetLocked, SetStore

REPO = Path(__file__).resolve().parents[2]
PNG = (REPO / "questions" / "figures" / "sample-pictures" / "clock.png").read_bytes()


@pytest.fixture
def store(tmp_path):
    (tmp_path / "q").mkdir()
    return SetStore(tmp_path, tmp_path / "q")


def _mk(store, rel):
    store.sets_dir.joinpath(*rel.split("/")).mkdir(parents=True, exist_ok=True)
    return rel


def _set_with_picture(store, folder, name, rel, make_file=True, comment=""):
    base = store.sets_dir.joinpath(*folder.split("/")) if folder else store.sets_dir
    base.mkdir(parents=True, exist_ok=True)
    if make_file:
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_bytes(PNG)
    (base / f"{name}.yaml").write_text(
        f"{comment}\ntitle: {name}\nquestions:\n  - id: q1\n    type: choice\n    title: Q\n"
        f"    image: {rel}\n    options: [A, B]\n", encoding="utf-8")
    return f"{folder}/{name}" if folder else name


def _set_with_logo(store, folder, name, raw):
    base = store.sets_dir.joinpath(*folder.split("/")) if folder else store.sets_dir
    (base / "logos").mkdir(parents=True, exist_ok=True)
    (base / "logos" / "logo.png").write_bytes(raw)
    (base / f"{name}.yaml").write_text(
        f"title: {name}\ntheme:\n  logo: \"logos/logo.png\"  # the logo\nquestions:\n  - id: q1\n    type: choice\n"
        "    title: Q\n    options: [A, B]\n", encoding="utf-8")
    return f"{folder}/{name}" if folder else name


def test_move_takes_own_pictures(store, fake_trash):
    sid = _set_with_picture(store, "", "A", "figures/A/p.png")
    out = setmoves.move(store, ["set:" + sid], _mk(store, "生物"))
    assert out.done == ["set:A"] and out.refused == []
    assert (store.sets_dir / "生物" / "figures" / "A" / "p.png").is_file()
    assert not (store.sets_dir / "figures" / "A").exists()
    assert store.check("生物/A").ok
    assert fake_trash == []  # a move is not a delete


def test_shared_pictures_are_copied_not_moved(store):  # like sample-pictures.yaml / .zh-TW.yaml
    a = _set_with_picture(store, "", "sample-pictures", "figures/sample-pictures/p.png")
    b = _set_with_picture(store, "", "sample-pictures.zh-TW", "figures/sample-pictures/p.png", make_file=False)
    setmoves.move(store, ["set:" + b], _mk(store, "zh"))
    assert store.check(a).ok and store.check("zh/sample-pictures.zh-TW").ok
    setmoves.delete(store, ["set:" + a])
    assert not (store.sets_dir / "figures" / "sample-pictures").exists()  # no one left using it


def test_delete_keeps_pictures_another_set_uses(store, fake_trash):
    a = _set_with_picture(store, "", "a", "figures/shared/p.png")
    b = _set_with_picture(store, "", "b", "figures/shared/p.png", make_file=False)
    setmoves.delete(store, ["set:" + a])
    assert store.check(b).ok and [p.name for p in fake_trash] == ["a.yaml"]


def test_logo_clash_renames_and_rewrites(store):
    a = _set_with_logo(store, "", "a", b"one"); _set_with_logo(store, "x", "b", b"two")
    setmoves.move(store, ["set:" + a], "x")
    text = store.yaml_path("x/a").read_text(encoding="utf-8")
    assert "logos/logo-2.png" in text and "# the logo" in text
    assert (store.sets_dir / "x" / "logos" / "logo.png").read_bytes() == b"two"
    assert (store.sets_dir / "x" / "logos" / "logo-2.png").read_bytes() == b"one"


def test_same_logo_is_shared(store):
    a = _set_with_logo(store, "", "a", b"same"); _set_with_logo(store, "x", "b", b"same")
    setmoves.move(store, ["set:" + a], "x")
    assert "logos/logo.png" in store.yaml_path("x/a").read_text(encoding="utf-8")
    assert sorted(p.name for p in (store.sets_dir / "x" / "logos").iterdir()) == ["logo.png"]
    assert not (store.sets_dir / "logos" / "logo.png").exists()


def test_rename_keeps_comments_and_moves_pictures(store):
    sid = _set_with_picture(store, "", "old", "figures/old/p.png", comment="# keep me")
    new = setmoves.rename_set(store, sid, "新名字")
    text = store.yaml_path(new).read_text(encoding="utf-8")
    assert new == "新名字" and "# keep me" in text and "figures/新名字/p.png" in text
    assert store.check(new).ok and not (store.sets_dir / "figures" / "old").exists()
    assert store.all_sets() == ["新名字"]


def test_rename_refusals(store):
    sid = store.create("T", "en"); store.create("U", "en")
    with pytest.raises(ValueError):
        setmoves.rename_set(store, sid, "u")
    with pytest.raises(ValueError):
        setmoves.rename_set(store, sid, "a/b")
    store.lock(sid)
    with pytest.raises(SetLocked):
        setmoves.rename_set(store, sid, "V")
    store.unlock(sid)
    assert setmoves.rename_set(store, sid, "t") == "t"  # only the case changes
    assert sorted(store.all_sets()) == ["U", "t"]


def test_name_clash_refused_nothing_overwritten(store):
    store.create("Same", "en"); store.create("Same", "en", _mk(store, "x"))
    out = setmoves.move(store, ["set:Same"], "x")
    assert out.done == [] and out.refused[0][0] == "set:Same"
    assert store.all_sets() == ["Same", "x/Same"]


def test_move_refusals(store):
    sid = store.create("T", "en"); store.lock(sid); _mk(store, "x")
    out = setmoves.move(store, ["set:T", "set:nope", "set:U"], "x")
    assert out.refused == [("set:T", "in use in class"), ("set:nope", "not found"), ("set:U", "not found")]
    store.unlock(sid)
    assert setmoves.move(store, ["set:t"], "").refused == [("set:t", "is already in that folder")]


def test_failed_copy_leaves_the_set_whole(store, monkeypatch):
    sid = _set_with_picture(store, "", "A", "figures/A/p.png")
    (store.sets_dir / "figures" / "A" / "q.png").write_bytes(PNG)
    calls = []

    def copy(src, dst, *a, **k):
        calls.append(dst)
        if len(calls) == 2:
            raise OSError("disk full")
        return shutil.copyfile(src, dst)

    monkeypatch.setattr(setmoves.shutil, "copy2", copy)
    out = setmoves.move(store, ["set:" + sid], _mk(store, "x"))
    assert out.done == [] and "disk full" in out.refused[0][1]
    assert store.check(sid).ok and len(list((store.sets_dir / "figures" / "A").iterdir())) == 2
    assert list((store.sets_dir / "x").iterdir()) == []


def test_backups_move_with_the_set(store):
    sid = store.create("T", "en"); store.save(sid, store.get(sid))
    _mk(store, "x")
    setmoves.move(store, ["set:" + sid], "x")
    assert list((store.root / "backups" / "x" / "T").glob("*.yaml"))
    assert not (store.root / "backups" / "T").exists()
    store.save("x/T", store.get("x/T"))
    assert setmoves.rename_set(store, "x/T", "V") == "x/V"
    assert len(list((store.root / "backups" / "x" / "V").glob("*.yaml"))) == 2


def test_duplicate_keeps_comments(store):
    sid = _set_with_picture(store, "a", "T", "figures/T/p.png", comment="# keep me")
    copy = setmoves.duplicate(store, sid)
    assert copy == "a/T copy" and store.get(copy)["title"] == "T copy"
    text = store.yaml_path(copy).read_text(encoding="utf-8")
    assert "# keep me" in text and "figures/T copy/p.png" in text
    assert store.check(copy).ok and store.check(sid).ok


def test_folder_rules(store):
    _mk(store, "a/b"); sid = store.create("T", "en", "a/b"); store.lock(sid)
    assert setmoves.move(store, ["folder:a"], "a/b").refused
    assert setmoves.move(store, ["folder:a"], "").refused  # already there
    store.unlock(sid); _mk(store, "c")
    assert setmoves.move(store, ["folder:c"], "c").refused == [("folder:c", "can't go inside itself")]
    assert setmoves.move(store, ["folder:a"], "c").done == ["folder:a"]
    assert store.all_sets() == ["c/a/b/T"]
    assert setmoves.rename_folder(store, "c/a", "甲") == "c/甲"
    with pytest.raises(ValueError):
        setmoves.create_folder(store, "", "figures")
    assert setmoves.create_folder(store, "c", "新") == "c/新"
    with pytest.raises(ValueError):
        setmoves.create_folder(store, "c", "甲")
    with pytest.raises(ValueError):
        setmoves.rename_folder(store, "c/新", "甲")


def test_delete_folder(store, fake_trash):
    sid = store.create("T", "en", _mk(store, "a/b")); store.lock(sid)
    assert setmoves.delete(store, ["folder:a"]).refused == [("folder:a", "in use in class")]
    store.unlock(sid)
    assert setmoves.delete(store, ["folder:a"]).done == ["folder:a"]
    assert fake_trash == [store.sets_dir / "a"] and store.all_sets() == []


def test_failed_trash_deletes_nothing(store, monkeypatch):
    sid = store.create("T", "en")
    monkeypatch.setattr(trash, "send2trash", lambda p: (_ for _ in ()).throw(OSError("no trash")))
    out = setmoves.delete(store, ["set:" + sid])
    assert out.refused and store.yaml_path(sid).is_file()


def test_duplicate_of_a_folded_title(store):
    text = ("title: >\n  A long title that the editor's YAML writer\n  folded over two lines\nquestions:\n"
            "  - id: q1\n    type: choice\n    title: Q\n    options: [A, B]\n")
    (store.sets_dir / "long.yaml").write_text(text, encoding="utf-8")
    old_title = store.get("long")["title"]
    copy = setmoves.duplicate(store, "long")
    assert store.get(copy)["title"] == f"{old_title} copy" and store.check(copy).ok


def test_duplicate_of_a_file_with_a_document_marker(store):
    text = "# c\n---\nquestions:\n  - id: q1\n    type: choice\n    title: Q\n    options: [A, B]\n"
    (store.sets_dir / "m.yaml").write_text(text, encoding="utf-8")
    copy = setmoves.duplicate(store, "m")
    assert store.get(copy)["title"] == "m copy" and store.check(copy).ok


def test_one_picture_written_two_ways(store):
    sid = _set_with_picture(store, "", "A", "./figures/A/p.png")
    path = store.yaml_path(sid)
    path.write_text(path.read_text(encoding="utf-8")
                    + "  - id: q2\n    type: choice\n    title: Q2\n    image: figures/A/p.png\n    options: [A, B]\n",
                    encoding="utf-8")
    assert store.check(sid).ok
    out = setmoves.move(store, ["set:A"], _mk(store, "x"))
    assert out.done == ["set:A"], out.refused
    assert store.check("x/A").ok and not (store.sets_dir / "figures").exists()
    new = setmoves.rename_set(store, "x/A", "B")
    text = store.yaml_path(new).read_text(encoding="utf-8")
    assert text.count("figures/B/p.png") == 2 and store.check(new).ok


def test_failed_write_leaves_no_temp_file(store, monkeypatch):
    sid = store.create("T", "en"); _mk(store, "x")
    real = Path.write_text

    def write_text(self, *a, **k):
        if self.name.endswith(".tmp"):
            self.write_bytes(b"half")
            raise OSError("disk full")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "write_text", write_text)
    out = setmoves.move(store, ["set:" + sid], "x")
    assert "disk full" in out.refused[0][1]
    assert list((store.sets_dir / "x").iterdir()) == [] and store.yaml_path(sid).is_file()


@pytest.mark.parametrize("bad", ["figures", "logos", "CON", "a:b", "x.", ""])
def test_renames_follow_the_name_rules(store, bad):
    sid = store.create("T", "en"); _mk(store, "f")
    with pytest.raises(ValueError):
        setmoves.rename_set(store, sid, bad)
    with pytest.raises(ValueError):
        setmoves.rename_folder(store, "f", bad)
    assert store.all_sets() == ["T"] and store.folders() == ["", "f"]


def test_a_link_in_own_pictures_is_not_carried(store, tmp_path):
    import os
    sid = _set_with_picture(store, "", "A", "figures/A/p.png")
    secret = tmp_path / "secret.png"
    secret.write_bytes(PNG)
    os.symlink(secret, store.sets_dir / "figures" / "A" / "linked.png")
    assert setmoves.move(store, ["set:" + sid], _mk(store, "b")).done == ["set:A"]
    assert (store.sets_dir / "b" / "figures" / "A" / "p.png").is_file()
    assert not os.path.lexists(store.sets_dir / "b" / "figures" / "A" / "linked.png")


def test_a_broken_sibling_that_names_the_picture_keeps_it(store, fake_trash):
    a = _set_with_picture(store, "", "a", "figures/shared/p.png")
    (store.sets_dir / "b.yaml").write_text("title: [broken\nimage: figures/shared/p.png\n", encoding="utf-8")
    out = setmoves.move(store, ["set:" + a], _mk(store, "x"))
    assert out.done == ["set:a"]
    assert (store.sets_dir / "figures" / "shared" / "p.png").is_file()  # copied, not moved
    assert (store.sets_dir / "x" / "figures" / "shared" / "p.png").is_file()
    c = _set_with_picture(store, "", "c", "figures/shared/p.png", make_file=False)
    setmoves.delete(store, ["set:" + c])
    assert (store.sets_dir / "figures" / "shared" / "p.png").is_file() and [p.name for p in fake_trash] == ["c.yaml"]


def test_an_unreadable_sibling_keeps_every_picture(store, fake_trash, monkeypatch):
    a = _set_with_picture(store, "", "a", "figures/a/p.png")
    (store.sets_dir / "b.yaml").write_text("title: B\nquestions: []\n", encoding="utf-8")
    real = setmoves._load

    def load(path):
        if path.name == "b.yaml":
            raise PermissionError("no access")
        return real(path)

    monkeypatch.setattr(setmoves, "_load", load)
    out = setmoves.move(store, ["set:" + a], _mk(store, "x"))
    assert out.done == ["set:a"]
    assert (store.sets_dir / "figures" / "a" / "p.png").is_file() and (store.sets_dir / "x" / "figures" / "a" / "p.png").is_file()
    c = _set_with_picture(store, "", "c", "figures/c/p.png")
    setmoves.delete(store, ["set:" + c])
    assert [p.name for p in fake_trash] == ["c.yaml"] and (store.sets_dir / "figures" / "c" / "p.png").is_file()


def test_a_title_that_spells_a_changed_path_is_refused(store):
    a = _set_with_logo(store, "", "a", b"one"); _set_with_logo(store, "x", "b", b"two")
    path = store.yaml_path(a)
    path.write_text(path.read_text(encoding="utf-8").replace("title: a", "title: logos/logo.png"), encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    out = setmoves.move(store, ["set:" + a], "x")
    assert out.done == [] and out.refused == [("set:a", setmoves.PATHS_NOT_CHANGED)]
    assert path.read_text(encoding="utf-8") == before and not (store.sets_dir / "x" / "logos" / "logo-2.png").exists()
