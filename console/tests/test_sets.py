import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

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


def test_stray_folders_do_not_break_list(store, tmp_path):
    stem = store.create("Real", "en")
    for bad in ("My Set", "my_quiz", "Upper", ".hidden"):
        (tmp_path / "sets" / bad).mkdir()
        (tmp_path / "sets" / bad / f"{bad}.yaml").write_text("title: x\nquestions: []\n", encoding="utf-8")
    (tmp_path / "sets" / "empty-folder").mkdir()  # well-named, but no YAML in it
    (tmp_path / "sets" / "loose.yaml").write_text("title: y\n", encoding="utf-8")
    assert [s.stem for s in store.list()] == [stem]


def test_new_set_does_not_land_in_a_stray_folder(store, tmp_path):
    (tmp_path / "sets" / "Quiz").mkdir()
    stem = store.create("Quiz", "en")
    assert stem == "quiz-2" and (tmp_path / "sets" / "Quiz").is_dir() and not any((tmp_path / "sets" / "Quiz").iterdir())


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
    [s] = store.list()
    assert (s.questions, s.scoreboards, s.pages) == (2, 1, 2)


def test_check_select_all_and_info_pages(store):
    stem = store.create("Quiz", "en")
    png = (REPO / "questions" / "figures" / "sample-pictures" / "clock.png").read_bytes()
    rel = store.add_picture(stem, "break.png", png)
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


def test_old_keys_saved_as_new(store):
    stem = store.create("Old", "en")
    path = store.yaml_path(stem)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["name_check"] = False
    data["audience"] = "named"
    data["questions"] = [{"id": "q1", "type": "choice", "title": "Pick", "options": ["A", "B", "C"],
                          "select": "many", "answer": [1, 2]}]
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    res = store.save(stem, store.get(stem))
    assert res.ok, res.errors
    saved = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert saved["ai_moderation"] is False and "name_check" not in saved
    assert saved["questions"][0]["multiple"] is True and "select" not in saved["questions"][0]


OLD_KEYS = (
    "# my notes\r\ntitle: T\r\naudience: named\r\nname_check: false  # keep\r\nquestions:\r\n"
    "  - id: q1\r\n    type: choice\r\n    title: Q\r\n    options: [A, B, C]\r\n"
    "    select: many  # all that apply\r\n    answer: [1, 2]\r\n")
NEW_KEYS = OLD_KEYS.replace("name_check", "ai_moderation").replace("select: many", "multiple: true")


def test_check_and_get_migrate_unsaved_old_file(store):
    stem = store.create("Old2", "en")
    path = store.yaml_path(stem)
    path.write_bytes(OLD_KEYS.encode())
    res = store.check(stem)
    assert res.ok, res.errors
    assert path.read_bytes().decode() == NEW_KEYS  # only the two keys changed; comments and CRLF kept
    path.write_bytes(OLD_KEYS.encode())
    assert store.get(stem)["questions"][0]["multiple"] is True
    assert path.read_bytes().decode() == NEW_KEYS


def test_select_other_than_many_stays_for_the_core(store):
    stem = store.create("Odd", "en")
    path = store.yaml_path(stem)
    path.write_text("title: T\nquestions:\n  - {id: q1, type: choice, title: Q, options: [A, B], select: one}\n",
                    encoding="utf-8")
    res = store.check(stem)
    assert not res.ok and "select" in res.errors[0]
    assert "select: one" in path.read_text()


def test_migration_only_touches_real_keys():
    from simple_ars_console.sets import migrate_text
    text = ("title: |\n  select: many\n  name_check: false\nquestions:\n"
            "  - id: q1\n    type: choice\n    title: |\n      select: many\n    options: [A, B]\n"
            "    select: many\n")
    out = migrate_text(text)
    assert out.count("select: many") == 2 and "    multiple: true\n" in out and out.endswith("multiple: true\n")
    assert "  name_check: false" in out  # the line in the block scalar


def test_migration_crlf_without_comments_and_flow():
    from simple_ars_console.sets import migrate_text
    text = ("title: T\r\nname_check: true\r\nquestions:\r\n  - id: q1\r\n    type: choice\r\n"
            "    select: many\r\n  - {id: q2, type: choice, title: Q, options: [A, B], select: 'many'}\r\n")
    out = migrate_text(text)
    assert out == (text.replace("name_check", "ai_moderation").replace("select: many", "multiple: true")
                   .replace("select: 'many'", "multiple: true"))


def test_new_text_options_round_trip(store):
    stem = store.create("T", "en")
    data = store.get(stem)
    data["questions"].append({"id": "q9", "type": "text", "title": "Ideas?", "word_cloud": False,
                              "multiple": True, "time_limit": [0, 0]})
    assert store.save(stem, data).ok
    q = store.get(stem)["questions"][-1]
    assert q["word_cloud"] is False and q["multiple"] is True and q["time_limit"] == [0, 0]
    assert store.check(stem).ok
