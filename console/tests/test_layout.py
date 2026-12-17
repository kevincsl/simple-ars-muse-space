"""Today's sets (`sets/<stem>/<stem>.yaml`) are moved once into the folder layout."""
import time
from pathlib import Path

from fastapi.testclient import TestClient

from simple_ars_console import app as app_module
from simple_ars_console.aidetect import AiStatus
from simple_ars_console.layout import migrate_old_layout
from simple_ars_console.sets import SetStore

REPO = Path(__file__).resolve().parents[2]
PNG = (REPO / "questions" / "figures" / "sample-pictures" / "clock.png").read_bytes()
LOGO_A = PNG
LOGO_B = (REPO / "questions" / "figures" / "sample-pictures" / "hexagon.png").read_bytes()


def _old_set(sets: Path, stem: str, logo: bytes | None = LOGO_A, picture: bool = True) -> Path:
    folder = sets / stem
    folder.mkdir(parents=True)
    lines = [f"title: {stem}"]
    if logo is not None:
        (folder / "logos").mkdir()
        (folder / "logos" / "logo.png").write_bytes(logo)
        lines += ["theme:", '  logo: "logos/logo.png"  # the logo']
    lines += ["questions:", "  - id: q1", "    type: choice", "    title: Q"]
    if picture:
        (folder / "figures" / stem).mkdir(parents=True)
        (folder / "figures" / stem / "p.png").write_bytes(PNG)
        lines.append(f"    image: figures/{stem}/p.png")
    lines.append("    options: [A, B]")
    (folder / f"{stem}.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


def _tree(root: Path) -> list[tuple[str, bytes | None]]:
    return sorted((p.relative_to(root).as_posix(), p.read_bytes() if p.is_file() else None)
                  for p in root.rglob("*"))


def _dirs(tmp_path):
    sets = tmp_path / "sets"
    sets.mkdir()
    return sets, tmp_path / "backups"


def test_old_set_with_picture_and_logo_moves_to_the_top(tmp_path):
    sets, backups = _dirs(tmp_path)
    _old_set(sets, "midterm")
    assert migrate_old_layout(sets, backups) == []
    assert (sets / "midterm.yaml").is_file()
    assert (sets / "figures" / "midterm" / "p.png").read_bytes() == PNG
    assert (sets / "logos" / "logo.png").read_bytes() == LOGO_A
    assert not (sets / "midterm").exists()
    assert SetStore(tmp_path).check("midterm").ok
    assert SetStore(tmp_path).all_sets() == ["midterm"]
    assert "# the logo" in (sets / "midterm.yaml").read_text(encoding="utf-8")


def test_two_logos_with_the_same_name_and_different_bytes(tmp_path):
    sets, backups = _dirs(tmp_path)
    _old_set(sets, "a", logo=LOGO_A)
    _old_set(sets, "b", logo=LOGO_B)
    assert migrate_old_layout(sets, backups) == []
    assert (sets / "logos" / "logo.png").read_bytes() == LOGO_A
    assert (sets / "logos" / "logo-2.png").read_bytes() == LOGO_B
    assert "logos/logo-2.png" in (sets / "b.yaml").read_text(encoding="utf-8")
    assert "logos/logo.png" in (sets / "a.yaml").read_text(encoding="utf-8")
    store = SetStore(tmp_path)
    assert store.check("a").ok and store.check("b").ok


def test_same_logo_bytes_are_shared(tmp_path):
    sets, backups = _dirs(tmp_path)
    _old_set(sets, "a")
    _old_set(sets, "b")
    assert migrate_old_layout(sets, backups) == []
    assert sorted(p.name for p in (sets / "logos").iterdir()) == ["logo.png"]


def test_stray_file_keeps_the_old_folder_and_is_reported(tmp_path):
    sets, backups = _dirs(tmp_path)
    folder = _old_set(sets, "quiz")
    (folder / "notes.txt").write_text("mine", encoding="utf-8")
    problems = migrate_old_layout(sets, backups)
    assert (sets / "quiz.yaml").is_file() and SetStore(tmp_path).check("quiz").ok
    assert (folder / "notes.txt").read_text(encoding="utf-8") == "mine"
    assert not (folder / "quiz.yaml").exists() and not (folder / "figures").exists()
    assert len(problems) == 1 and '"quiz"' in problems[0]


def test_finder_files_do_not_keep_the_old_folder(tmp_path):
    sets, backups = _dirs(tmp_path)
    folder = _old_set(sets, "quiz")
    (folder / ".DS_Store").write_bytes(b"x")
    (folder / "figures" / ".DS_Store").write_bytes(b"x")
    assert migrate_old_layout(sets, backups) == []
    assert not folder.exists()


def test_name_clash_with_a_real_top_set_gets_2(tmp_path):
    sets, backups = _dirs(tmp_path)
    (sets / "quiz.yaml").write_text("title: top\nquestions: []\n", encoding="utf-8")
    _old_set(sets, "quiz", logo=None)
    (backups / "quiz").mkdir(parents=True)
    (backups / "quiz" / "20261201-000000-1.yaml").write_text("old", encoding="utf-8")
    assert migrate_old_layout(sets, backups) == []
    assert (sets / "quiz.yaml").read_text(encoding="utf-8") == "title: top\nquestions: []\n"
    text = (sets / "quiz-2.yaml").read_text(encoding="utf-8")
    assert "figures/quiz-2/p.png" in text
    assert (sets / "figures" / "quiz-2" / "p.png").is_file()
    assert not (sets / "figures" / "quiz").exists()
    assert SetStore(tmp_path).check("quiz-2").ok
    assert (backups / "quiz-2" / "20261201-000000-1.yaml").read_text(encoding="utf-8") == "old"
    assert not (backups / "quiz").exists()


def test_backups_of_the_same_id_stay(tmp_path):
    sets, backups = _dirs(tmp_path)
    _old_set(sets, "quiz")
    (backups / "quiz").mkdir(parents=True)
    (backups / "quiz" / "b.yaml").write_text("old", encoding="utf-8")
    migrate_old_layout(sets, backups)
    assert (backups / "quiz" / "b.yaml").is_file()


def test_second_run_finds_nothing_and_changes_nothing(tmp_path):
    sets, backups = _dirs(tmp_path)
    _old_set(sets, "a", logo=LOGO_A)
    _old_set(sets, "b", logo=LOGO_B)
    (sets / "b" / "stray.txt").write_text("x", encoding="utf-8")
    migrate_old_layout(sets, backups)
    before = _tree(tmp_path)
    assert migrate_old_layout(sets, backups) == []
    assert _tree(tmp_path) == before


def test_teacher_folders_are_left_alone(tmp_path):
    sets, backups = _dirs(tmp_path)
    (sets / "Week 1").mkdir()
    (sets / "Week 1" / "Week 1.yaml").write_text("title: w\nquestions: []\n", encoding="utf-8")
    (sets / "bio").mkdir()
    (sets / "bio" / "cells.yaml").write_text("title: c\nquestions: []\n", encoding="utf-8")
    before = _tree(tmp_path)
    assert migrate_old_layout(sets, backups) == []
    assert _tree(tmp_path) == before


def test_missing_sets_folder_is_fine(tmp_path):
    assert migrate_old_layout(tmp_path / "nope", tmp_path / "backups") == []


def test_a_set_that_cannot_be_moved_stays_and_the_next_one_moves(tmp_path):
    sets, backups = _dirs(tmp_path)
    bad = sets / "bad"
    bad.mkdir()
    (bad / "bad.yaml").write_bytes(b"\xff\xfe not utf-8")
    _old_set(sets, "good")
    problems = migrate_old_layout(sets, backups)
    assert (bad / "bad.yaml").is_file()
    assert (sets / "good.yaml").is_file()
    assert len(problems) == 1 and '"bad"' in problems[0]


# ---- the console runs it once and shows the problems once ----------------------------------------------------

async def _no_ai(env, api=None):
    return AiStatus()


def _client(data: Path) -> TestClient:
    c = TestClient(app_module.create_app(data, detect=_no_ai), base_url="http://127.0.0.1:8300")
    end = time.monotonic() + 20
    while c.get("/api/state").json()["ai"]["state"] != "done":
        assert time.monotonic() < end
        time.sleep(0.05)
    return c


def test_console_moves_old_sets_and_shows_the_notice_once(tmp_path):
    data = tmp_path / "data"
    sets = data / "sets"
    folder = _old_set(sets, "quiz")
    (folder / "notes.txt").write_text("mine", encoding="utf-8")
    app = app_module.create_app(data, detect=_no_ai)
    assert (sets / "quiz.yaml").is_file()
    c = TestClient(app, base_url="http://127.0.0.1:8300")
    first = c.get("/api/state").json()
    assert len(first["sets_notice"]) == 1 and '"quiz"' in first["sets_notice"][0]
    assert c.get("/api/state").json()["sets_notice"] == []


def test_console_runs_it_only_on_the_first_start(tmp_path):
    data = tmp_path / "data"
    sets = data / "sets"
    _old_set(sets, "quiz")
    _client(data)
    assert (sets / "quiz.yaml").is_file()
    _old_set(sets, "midterm")  # a teacher's folder made later, named like an old set
    c = _client(data)
    assert (sets / "midterm" / "midterm.yaml").is_file()
    assert c.get("/api/state").json()["sets_notice"] == []
