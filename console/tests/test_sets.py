import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from simple_ars_console import setpaths
from simple_ars_console.sets import SetChanged, SetLocked, SetStore, has_comments

REPO = Path(__file__).resolve().parents[2]
PNG = (REPO / "questions" / "figures" / "sample-pictures" / "clock.png").read_bytes()


@pytest.fixture
def store(tmp_path):
    (tmp_path / "q").mkdir()
    return SetStore(tmp_path, tmp_path / "q")


def _mk(store, rel):
    store.sets_dir.joinpath(*rel.split("/")).mkdir(parents=True, exist_ok=True)
    return rel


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
    [s] = store.listing("").sets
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
    d = store.sets_dir
    (d / "figures").mkdir(parents=True)
    shutil.copy(REPO / "questions" / "sample-pictures.yaml", d / f"{stem}.yaml")
    shutil.copytree(REPO / "questions" / "figures" / "sample-pictures", d / "figures" / "sample-pictures")
    res = store.check(stem)
    assert res.ok, res.errors
    out = subprocess.run([sys.executable, "-m", "simple_ars", "--check", str(store.yaml_path(stem))],
                         capture_output=True, text=True, check=True).stdout
    assert res.pictures and res.pictures in out


def test_question_id_title_is_refused(store, tmp_path):
    from simple_ars_console.sets import check_text
    text = "title: T\nquestions:\n  - {id: title, type: choice, title: Q, options: [a, b]}\n"
    res = check_text(text, tmp_path)
    assert not res.ok and any("reserved" in e for e in res.errors), res.errors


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


def test_delete_moves_the_set_to_the_trash(store, fake_trash):
    stem = store.create("T", "en", _mk(store, "a"))
    store.add_picture(stem, "x.png", PNG)
    path = store.yaml_path(stem)
    figures = path.parent / "figures" / "T"
    store.delete(stem)
    assert store.all_sets() == [] and not path.exists() and not figures.exists()
    assert fake_trash == [path, figures]
    assert not (store.root / "backups" / "a" / "T").exists()  # no second copy kept by the console


def test_duplicate(store):
    stem = store.create("T", "en", _mk(store, "a"))
    rel = store.add_picture(stem, "x.png", PNG)
    data = store.get(stem)
    data["questions"][0]["image"] = rel
    store.save(stem, data)
    copy = store.duplicate(stem)
    assert copy == "a/T copy" and store.check(copy).ok
    assert store.get(copy)["questions"][0]["image"] == "figures/T copy/x.png"
    assert (store.sets_dir / "a" / "figures" / "T copy" / "x.png").is_file()
    assert store.all_sets() == ["a/T", "a/T copy"]


def test_add_picture_rejects_non_png_jpeg(store):
    stem = store.create("T", "en")
    with pytest.raises(ValueError):
        store.add_picture(stem, "a.png", b"GIF89a....")
    rel = store.add_picture(stem, "../My Clock!.png", PNG)
    assert rel == f"figures/{stem}/My-Clock.png"
    assert (store.sets_dir / rel).read_bytes() == PNG


def test_has_comments():
    assert has_comments("# hi\na: 1")
    assert has_comments("a: 1  # note")
    assert not has_comments('a: "x # y"\nb: 2')


def _pic(tmp_path):
    import struct, zlib
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    raw = b"\x00\xff\x00\x00"
    p = tmp_path / "outside.png"
    p.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                  + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return p


def _yaml(image="", logo=""):
    theme = f'theme:\n  logo: "{logo}"\n' if logo else ""
    img = f'    image: "{image}"\n' if image else ""
    return (f'title: "T"\nlanguage: en\n{theme}questions:\n  - id: q1\n    type: choice\n    title: "Q"\n{img}'
            '    options: ["A", "B"]\n')


def test_absolute_picture_path_refused(tmp_path):
    from simple_ars_console.sets import check_text
    pic = _pic(tmp_path)
    res = check_text(_yaml(pic.as_posix()), tmp_path / "set")  # as_posix: no YAML escapes on Windows
    assert not res.ok and "picture paths must be inside the set's folder" in res.errors[0]


def test_home_and_dotdot_picture_paths_refused(tmp_path):
    from simple_ars_console.sets import check_text
    _pic(tmp_path)
    for bad in ("~/x.png", "../outside.png", "figures/../../outside.png", "figures\\\\x.png", "C:/x.png"):
        res = check_text(_yaml(bad), tmp_path / "set")
        assert not res.ok and "inside the set's folder" in res.errors[0], bad


def test_logo_outside_folder_refused(tmp_path):
    from simple_ars_console.sets import check_text
    pic = _pic(tmp_path)
    res = check_text(_yaml(logo=pic.as_posix()), tmp_path / "set")
    assert not res.ok and res.errors[0].startswith("theme: logo")


def test_option_image_outside_folder_refused(tmp_path):
    from simple_ars_console.sets import picture_path_errors
    data = {"questions": [{"options": ["A", {"image": "/etc/x.png"}, {"text": "B", "image": "../y.png"}]}]}
    assert len(picture_path_errors(data)) == 2


def test_stray_files_and_folders_are_left_out(store):
    sid = store.create("Real", "en")
    for hidden in (".hidden", "figures", "logos"):
        _mk(store, hidden)
        (store.sets_dir / hidden / "x.yaml").write_text("title: x\nquestions: []\n", encoding="utf-8")
    (store.sets_dir / "notes.txt").write_text("hi", encoding="utf-8")
    (store.sets_dir / ".Real.yaml.tmp").write_text("x", encoding="utf-8")
    assert store.all_sets() == [sid] and store.folders() == [""]


def test_ids_are_checked(store):
    store.create("T", "en")
    for bad in ("", "../T", "figures/T", "a\\T", "/T", "missing"):
        with pytest.raises(KeyError):
            store.yaml_path(bad)
    with pytest.raises(KeyError):
        store.create("X", "en", "no-such-folder")


def test_yml_file_is_a_set(store):
    (store.sets_dir / "old.yml").write_text("title: Old\nquestions: []\n", encoding="utf-8")
    assert store.all_sets() == ["old"] and store.yaml_path("old").name == "old.yml"
    store.save("old", store.get("old"))
    assert store.yaml_path("old").name == "old.yml" and not (store.sets_dir / "old.yaml").exists()


def test_writes_lf_and_leaves_no_temp_file(store):
    sid = store.create("T", "en")
    raw = store.yaml_path(sid).read_bytes()
    assert b"\r\n" not in raw
    assert sorted(os.listdir(store.sets_dir)) == ["T.yaml"]


def test_available_follows_the_folder(tmp_path):
    s = SetStore(tmp_path)
    assert s.sets_dir == tmp_path / "sets" and not s.available()
    s.sets_dir = tmp_path / "other"
    (tmp_path / "other").mkdir()
    assert s.available()


def test_discard_removes_for_good(store, fake_trash):
    sid = store.create("T", "en")
    store.add_picture(sid, "x.png", PNG)
    store.discard(sid)
    assert store.all_sets() == [] and not (store.sets_dir / "figures" / "T").exists() and fake_trash == []


def test_create_in_folder_named_after_title(store):
    (store.sets_dir / "生物" / "2026 秋").mkdir(parents=True)
    sid = store.create("第三週複習：植物", "zh-TW", "生物/2026 秋")
    assert sid == "生物/2026 秋/第三週複習：植物"
    assert (store.sets_dir / "生物" / "2026 秋" / "第三週複習：植物.yaml").is_file()
    assert store.create("第三週複習：植物", "zh-TW", "生物/2026 秋").endswith("第三週複習：植物-2")


def test_listing_reads_only_the_open_folder(store, monkeypatch):
    store.create("Top", "en"); store.create("Deep", "en", _mk(store, "a/b"))
    opened = []
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (opened.append(self.name), real(self, *a, **k))[1])
    lst = store.listing("")
    assert [f.name for f in lst.folders] == ["a"] and lst.folders[0].sets == 0
    assert [s.title for s in lst.sets] == ["Top"] and opened == ["Top.yaml"]
    assert store.all_sets() == ["Top", "a/b/Deep"] and opened == ["Top.yaml"]
    assert store.folders() == ["", "a", "a/b"]


def test_figures_logos_hidden_and_yml_clash(store):
    store.create("M", "en"); (store.sets_dir / "figures" / "M").mkdir(parents=True); (store.sets_dir / "logos").mkdir()
    (store.sets_dir / "M.yml").write_text("title: Other\nquestions: []\n", encoding="utf-8")
    lst = store.listing("")
    assert lst.folders == []
    assert [(s.name, s.problem) for s in lst.sets] == [("M", None), ("M", "same name as another set")]


def test_broken_file_is_listed(store):
    (store.sets_dir / "bad.yaml").write_text("title: [", encoding="utf-8")
    assert store.listing("").sets[0].problem


def test_save_refuses_a_file_changed_on_disk(store):
    sid = store.create("T", "en"); seen = store.stamp(sid)
    p = store.yaml_path(sid); st = p.stat()
    p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))  # same modified time, other size
    with pytest.raises(SetChanged):
        store.save(sid, store.get(sid), expected=seen)
    assert store.save(sid, store.get(sid)).ok  # Save anyway
    assert store.save(sid, store.get(sid), expected=store.stamp(sid)).ok  # unchanged: saves
    assert isinstance(store.modified(sid), float)


def test_case_different_ids_keep_the_lock(store, fake_trash):
    sid = store.create("T", "en", _mk(store, "a"))
    store.lock(sid)
    with pytest.raises(SetLocked):
        store.save("a/t", store.get(sid))
    with pytest.raises(SetLocked):
        store.delete("A/t")
    with pytest.raises(SetLocked):
        store.add_picture("a/t", "x.png", PNG)
    assert store.locked("A/T") and store.folder_locked("A") and fake_trash == []


def test_case_different_id_finds_the_real_file(store):
    sid = store.create("T", "en", _mk(store, "a"))
    assert store.yaml_path("A/t") == store.sets_dir / "a" / "T.yaml"
    store.save("A/t", store.get(sid))
    assert [p.relative_to(store.root / "backups").as_posix() for p in (store.root / "backups").glob("*/*")] == ["a/T"]


def test_unusable_names_are_listed_with_a_note(store):
    for name in ("midterm ", "CON"):
        (store.sets_dir / f"{name}.yaml").write_text("title: X\nquestions: []\n", encoding="utf-8")
    sets = {s.stem: s for s in store.listing("").sets}
    assert set(sets) == {"midterm ", "CON"}
    assert all(s.problem for s in sets.values())
    assert store.get("midterm ")["title"] == "X" and store.get("CON")["title"] == "X"
    if sys.platform == "win32":
        return  # Windows drops a trailing space from a folder name, so no such folder can be made there
    _mk(store, "2026 秋 ")
    (store.sets_dir / "2026 秋 " / "q.yaml").write_text("title: Q\nquestions: []\n", encoding="utf-8")
    assert [f.name for f in store.listing("").folders] == ["2026 秋 "]
    assert "2026 秋 /q" in store.all_sets()


def test_same_name_row_has_its_own_address(store, fake_trash):
    store.create("M", "en", _mk(store, "a"))
    (store.sets_dir / "a" / "M.yml").write_text("title: Other\nquestions: []\n", encoding="utf-8")
    assert [s.stem for s in store.listing("a").sets] == ["a/M", "a/M.yml"]
    assert store.get("a/M.yml")["title"] == "Other" and store.get("a/M")["title"] == "M"
    store.delete("a/M.yml")
    assert fake_trash == [store.sets_dir / "a" / "M.yml"] and store.all_sets() == ["a/M"]


def test_save_never_creates(store):
    with pytest.raises(KeyError):
        store.save("nope", {"title": "x"})
    with pytest.raises(KeyError):
        store.save("no/such", {"title": "x"})
    assert store.all_sets() == []


def test_picture_goes_next_to_the_file(store):
    sid = store.create("T", "en", _mk(store, "生物"))
    assert store.add_picture(sid, "a.png", PNG) == "figures/T/a.png"
    assert (store.sets_dir / "生物" / "figures" / "T" / "a.png").is_file()


def test_backups_follow_the_id(store):
    sid = store.create("T", "en", _mk(store, "生物")); store.save(sid, store.get(sid))
    assert list((store.root / "backups" / "生物" / "T").glob("*.yaml"))


def test_folder_locked(store):
    sid = store.create("T", "en", _mk(store, "a/b")); store.lock(sid)
    assert store.folder_locked("a") and store.folder_locked("a/b") and not store.folder_locked("")


def test_list_counts_only_choice_and_text_as_questions(store):
    stem = store.create("Party", "en")
    data = store.get(stem)
    data["audience"] = "named"
    data["questions"] += [
        {"id": "q2", "type": "text", "title": "One word?"},
        {"id": "board", "type": "scoreboard", "title": "Top audience"},
        {"id": "break", "type": "page", "title": "Break", "text": "Back at 10:30\n- get a coffee"},
        {"id": "end", "type": "page", "title": "Thanks"},
    ]
    assert store.save(stem, data).ok
    [s] = store.listing("").sets
    assert (s.questions, s.scoreboards, s.pages) == (2, 1, 2)


def test_check_select_all_and_info_pages(store):
    stem = store.create("Quiz", "en")
    rel = store.add_picture(stem, "break.png", PNG)
    data = store.get(stem)
    data["questions"] = [
        {"id": "q1", "type": "choice", "title": "Which are prime?", "options": ["2", "4", "5"], "answer": [1, 3]},
        {"id": "q2", "type": "choice", "title": "Pick all you like", "options": ["A", "B"], "multiple": True,
         "answer": 1},
        {"id": "p1", "type": "page", "title": "Break", "text": "- coffee\n- tea"},
        {"id": "p2", "type": "page", "title": "Photo", "image": rel},
    ]
    res = store.save(stem, data)
    assert res.ok, res.errors
    out = subprocess.run([sys.executable, "-m", "simple_ars", "--check", str(store.yaml_path(stem))],
                         capture_output=True, text=True, check=True).stdout
    assert "2 questions, 2 info pages" in out and "2 select-all" in out, out
    assert res.pictures and "Info-page pictures: 1" in res.pictures and res.pictures in out

    data["questions"][3]["subtitle"] = "no subtitles on picture pages"
    data["questions"][2]["image"] = rel
    res = store.save(stem, data)
    assert not res.ok
    assert any("picture pages have no subtitle" in e for e in res.errors), res.errors
    assert any("a page has text or image, not both" in e for e in res.errors), res.errors


def test_check_reports_an_unreadable_page_picture(store):
    stem = store.create("T", "en")
    folder = store.yaml_path(stem).parent
    (folder / "figures").mkdir()
    (folder / "figures" / "fake.png").write_bytes(b"not a picture at all")
    data = store.get(stem)
    data["questions"].append({"id": "p1", "type": "page", "title": "Photo", "image": "figures/fake.png"})
    res = store.save(stem, data)
    assert not res.ok and res.errors, res


OLD_KEYS = (
    "title: T\naudience: named\nname_check: false\nquestions:\n"
    "  - {id: q1, type: choice, title: Q, options: [A, B, C], select: many}\n")


def test_old_keys_are_not_converted(store):
    """A set with the retired keys is left as it is; the check shows the core's error naming the new key."""
    stem = store.create("Old", "en")
    path = store.yaml_path(stem)
    path.write_text(OLD_KEYS, encoding="utf-8")
    res = store.check(stem)
    assert not res.ok
    assert any("ai_moderation" in e for e in res.errors) or any("multiple: true" in e for e in res.errors), res.errors
    store.get(stem)
    assert path.read_text(encoding="utf-8") == OLD_KEYS


def test_new_text_options_round_trip(store):
    stem = store.create("T", "en")
    data = store.get(stem)
    data["questions"].append({"id": "q9", "type": "text", "title": "Ideas?", "word_cloud": False,
                              "multiple": True, "time_limit": [0, 0]})
    assert store.save(stem, data).ok
    q = store.get(stem)["questions"][-1]
    assert q["word_cloud"] is False and q["multiple"] is True and q["time_limit"] == [0, 0]
    assert store.check(stem).ok


def test_links_inside_the_sets_folder_are_skipped(store, tmp_path):
    """A symlink (or Windows junction) is never listed or followed: one to a folder outside, two to the sets
    folder itself (a loop) and a linked set file."""
    sid = store.create("Real", "en")
    _mk(store, "a")
    store.create("Deep", "en", "a")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.yaml").write_text("title: X\nquestions: []\n", encoding="utf-8")
    os.symlink(outside, store.sets_dir / "away", target_is_directory=True)
    os.symlink(store.sets_dir, store.sets_dir / "loop1", target_is_directory=True)
    os.symlink(store.sets_dir, store.sets_dir / "a" / "loop2", target_is_directory=True)
    os.symlink(outside / "x.yaml", store.sets_dir / "linked.yaml")
    import time as _t
    t0 = _t.monotonic()
    assert store.all_sets() == ["Real", "a/Deep"]
    assert store.folders() == ["", "a"]
    assert _t.monotonic() - t0 < 2
    lst = store.listing("")
    assert [f.name for f in lst.folders] == ["a"] and [s.stem for s in lst.sets] == [sid]
    for bad in ("away/x", "loop1/Real", "linked"):
        with pytest.raises(KeyError):
            store.yaml_path(bad)
    with pytest.raises(KeyError):
        store.listing("loop1")


def test_set_endings_match_without_case(store):
    (store.sets_dir / "Quiz.YAML").write_text("title: Quiz\nquestions: []\n", encoding="utf-8")
    _mk(store, "a")
    (store.sets_dir / "a" / "Old.Yml").write_text("title: Old\nquestions: []\n", encoding="utf-8")
    assert store.all_sets() == ["Quiz", "a/Old"]
    assert [s.stem for s in store.listing("").sets] == ["Quiz"]
    assert store.yaml_path("quiz").name == "Quiz.YAML" and store.yaml_path("a/Old").name == "Old.Yml"
    store.save("Quiz", store.get("Quiz"))
    assert sorted(p.name for p in store.sets_dir.iterdir() if p.is_file()) == ["Quiz.YAML"]  # the ending as on disk


def test_old_backups_skip_folders(store):
    stem = store.create("T", "en")
    folder = store.root / "backups" / stem
    folder.mkdir(parents=True)
    (folder / "00000000-odd.yaml").mkdir()  # a folder named like a backup is never unlinked
    for i in range(22):
        store.save(stem, store.get(stem))
    assert (folder / "00000000-odd.yaml").is_dir()
    assert len([p for p in folder.glob("*.yaml") if p.is_file()]) == 20


def test_title_comes_from_the_file_and_follows_changes(store):
    d = store.sets_dir / "生物"
    d.mkdir()
    f = d / "w1.yaml"
    f.write_text("# notes\ntitle: \"細胞 # 1\"  # a comment\nquestions: []\n", encoding="utf-8")
    assert store.title("生物/w1") == "細胞 # 1"
    f.write_text("title: Cells, part 2\nquestions: []\n", encoding="utf-8")
    os.utime(f, ns=(1, 1))
    assert store.title("生物/w1") == "Cells, part 2"
    f.write_text("questions:\n  - title: not the set title\n", encoding="utf-8")
    os.utime(f, ns=(2, 2))
    assert store.title("生物/w1") == "w1"  # no title: the file name, as the Question sets tab shows
    assert store.title("生物/gone") == "gone"


def test_title_is_read_once_until_the_file_changes(store, monkeypatch):
    (store.sets_dir / "a.yaml").write_text("title: A\nquestions: []\n", encoding="utf-8")
    reads = []
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: (reads.append(self.name), real(self))[1])
    assert store.title("a") == "A" and store.title("a") == "A"
    assert reads == ["a.yaml"]


def test_backup_of_a_set_deep_in_folders(store):
    """A backup path is about 40 characters longer than the set's own path; on Windows it passes 260 first."""
    parts = []
    while len(str(store.sets_dir.joinpath(*parts, "f" * 9))) <= 220:
        parts.append("f" * 9)
    sid = store.create("Deep quiz long title", "en", _mk(store, "/".join(parts)))
    assert len(str(store.yaml_path(sid))) < 250  # the set itself is fine everywhere
    store.save(sid, store.get(sid))
    backups = setpaths.long_form(store.root.joinpath("backups", *sid.split("/")))
    assert len(str(backups)) > 230 and len(list(backups.glob("*.yaml"))) == 1


def _gif(frames=3) -> bytes:
    """A small real GIF: animated when frames > 1."""
    import io as _io

    from PIL import Image as _Image
    imgs = [_Image.new("RGB", (8, 6), c).convert("P") for c in ("red", "blue", "green", "gold")[:frames]]
    out = _io.BytesIO()
    imgs[0].save(out, "GIF", save_all=frames > 1, append_images=imgs[1:], duration=100, loop=0)
    return out.getvalue()


def test_add_picture_keeps_a_gif_as_it_is(store):
    stem = store.create("T", "en")
    gif = _gif()
    rel = store.add_picture(stem, "Spin.gif", gif)
    assert rel == f"figures/{stem}/Spin.gif" and (store.sets_dir / rel).read_bytes() == gif
    assert store.add_picture(stem, "still.png", _gif(1)).endswith("/still.gif")  # the file itself decides
    with pytest.raises(ValueError, match="PNG, JPEG and GIF"):
        store.add_picture(stem, "x.gif", b"not a picture")
