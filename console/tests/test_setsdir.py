"""The question sets folder: choosing it, moving the sets there, and a chosen folder that went away."""
import sys
import time
from pathlib import Path, PureWindowsPath

import pytest
from fastapi.testclient import TestClient

from simple_ars_console import app as app_module
from simple_ars_console import setsdir
from simple_ars_console.aidetect import AiStatus
from simple_ars_console.classrun import ClassRun
from simple_ars_console.filedialog import NoDialog
from simple_ars_console.paths import data_dir
from simple_ars_console.settings import Settings
from simple_ars_console.sets import SetStore
from test_classrun import FAST, FakePopen

BASE = "http://127.0.0.1:8300"
H = {"X-Console": "1"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32


async def no_ai(env, api=None):
    return AiStatus()


def wait(cond, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = cond()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("timed out")


def post(c, path, body=None):
    return c.post(path, json=body or {}, headers=H)


@pytest.fixture
def data(tmp_path):
    return data_dir(str(tmp_path / "data"))


def make_client(data, **kw):
    c = TestClient(app_module.create_app(data, detect=no_ai, samples_dir=None, **kw), base_url=BASE)
    wait(lambda: c.get("/api/state").json()["ai"]["state"] == "done")
    return c


def two_sets(sets: Path) -> None:
    """Two sets with pictures, a shared logo and a subfolder, in the core's layout."""
    (sets / "figures" / "week-1").mkdir(parents=True)
    (sets / "figures" / "week-1" / "q1.png").write_bytes(PNG)
    (sets / "logos").mkdir()
    (sets / "logos" / "school.png").write_bytes(PNG + b"logo")
    (sets / "week-1.yaml").write_text("title: Week 1\nlanguage: en\nquestions: []\n", encoding="utf-8")
    (sets / "生物").mkdir()
    (sets / "生物" / "期中.yaml").write_text("title: 期中\nlanguage: zh-TW\nquestions: []\n", encoding="utf-8")
    (sets / ".DS_Store").write_bytes(b"x")


def test_state_shows_the_default_folder(data):
    c = make_client(data)
    assert c.get("/api/state").json()["sets_dir"] == {"path": str(data / "sets"), "available": True,
                                                      "default": True}


def test_settings_keep_sets_dir_and_open_folder(tmp_path):
    full = str(tmp_path / "x" / "y")  # a full path on every system ("/x/y" is not one on Windows)
    s = Settings(sets_dir=full, open_folder="生物/2026 秋")
    s.save(tmp_path)
    got = Settings.load(tmp_path)
    assert got.sets_dir == full and got.open_folder == "生物/2026 秋"
    assert Settings.load(tmp_path / "none").sets_dir == ""


def test_choose_only_asks(data, tmp_path):
    asked = []

    def chooser(title, start):
        asked.append((title, start))
        return str(tmp_path)

    c = make_client(data, choose_folder=chooser)
    assert post(c, "/api/sets_dir/choose").json() == {"chosen": True, "path": str(tmp_path)}
    assert asked and asked[0][1] == data / "sets"
    assert c.get("/api/state").json()["sets_dir"]["default"] is True  # nothing changed
    c2 = make_client(data, choose_folder=lambda t, s: None)
    assert post(c2, "/api/sets_dir/choose").json() == {"chosen": False}

    def none(t, s):
        raise NoDialog("no zenity")

    c3 = make_client(data, choose_folder=none)
    r = post(c3, "/api/sets_dir/choose")
    assert r.status_code == 409 and r.json()["error"] == "no_file_dialog"


def test_use_switches_the_folder(data, tmp_path):
    target = tmp_path / "Dropbox" / "題組"
    target.mkdir(parents=True)
    (target / "ready.yaml").write_text("title: Ready\nlanguage: en\nquestions: []\n", encoding="utf-8")
    two_sets(data / "sets")
    c = make_client(data)
    r = post(c, "/api/sets_dir/set", {"path": str(target), "mode": "use"})
    assert r.json() == {"ok": True, "moved": 0, "left": []}
    st = c.get("/api/state").json()
    assert st["sets_dir"] == {"path": str(target), "available": True, "default": False}
    assert [s["stem"] for s in st["sets"]] == ["ready"]
    assert (data / "sets" / "week-1.yaml").is_file()  # nothing moved
    assert Settings.load(data).sets_dir == str(target)
    # a new console reads the setting
    assert [s["stem"] for s in make_client(data).get("/api/state").json()["sets"]] == ["ready"]
    # and back to the default
    assert post(c, "/api/sets_dir/default", {"mode": "use"}).json()["ok"] is True
    st = c.get("/api/state").json()
    assert st["sets_dir"]["default"] is True and Settings.load(data).sets_dir == ""
    assert sorted(s["stem"] for s in st["sets"]) == ["week-1", "生物/期中"]


def _moved_ok(target: Path, old: Path) -> None:
    assert (target / "week-1.yaml").is_file() and (target / "生物" / "期中.yaml").is_file()
    assert (target / "figures" / "week-1" / "q1.png").read_bytes() == PNG
    assert (target / "logos" / "school.png").read_bytes() == PNG + b"logo"
    assert [p.name for p in old.iterdir()] == [".DS_Store"]  # only the dot-file stays


def test_move_on_the_same_disk(data, tmp_path):
    target = tmp_path / "new"
    target.mkdir()
    two_sets(data / "sets")
    c = make_client(data)
    r = post(c, "/api/sets_dir/set", {"path": str(target), "mode": "move"})
    assert r.json() == {"ok": True, "moved": 4, "left": []}
    _moved_ok(target, data / "sets")
    st = c.get("/api/state").json()
    assert sorted(s["stem"] for s in st["sets"]) == ["week-1", "生物/期中"]


def test_move_to_another_disk_copies_checks_and_trashes(data, tmp_path, monkeypatch, fake_trash):
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: False)
    target = tmp_path / "usb"
    target.mkdir()
    two_sets(data / "sets")
    c = make_client(data)
    r = post(c, "/api/sets_dir/set", {"path": str(target), "mode": "move"})
    assert r.json() == {"ok": True, "moved": 4, "left": []}
    _moved_ok(target, data / "sets")
    # a subfolder is made anew on the other disk: only its sets go, each checked and then trashed
    assert sorted(p.name for p in fake_trash) == ["figures", "logos", "week-1.yaml", "期中.yaml"]
    assert not (data / "sets" / "生物").exists()


def test_move_copy_that_differs_is_removed_and_original_kept(data, tmp_path, monkeypatch, fake_trash):
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: False)
    monkeypatch.setattr(setsdir, "same_files", lambda a, b: a.name != "logos")
    target = tmp_path / "usb"
    target.mkdir()
    two_sets(data / "sets")
    c = make_client(data)
    j = post(c, "/api/sets_dir/set", {"path": str(target), "mode": "move"}).json()
    assert j["moved"] == 3 and len(j["left"]) == 1 and "logos" in j["left"][0]
    assert not (target / "logos").exists() and (data / "sets" / "logos" / "school.png").is_file()
    assert "logos" not in [p.name for p in fake_trash]


def test_move_leaves_a_name_already_in_the_target(data, tmp_path):
    target = tmp_path / "new"
    (target / "figures" / "other").mkdir(parents=True)
    (target / "WEEK-1.yaml").write_text("title: Theirs\nlanguage: en\nquestions: []\n", encoding="utf-8")
    two_sets(data / "sets")
    c = make_client(data)
    j = post(c, "/api/sets_dir/set", {"path": str(target), "mode": "move"}).json()
    assert j["ok"] is True and j["moved"] == 3  # figures/week-1, logos, 生物
    assert len(j["left"]) == 1 and "week-1.yaml" in j["left"][0]
    assert (data / "sets" / "week-1.yaml").is_file()
    assert (target / "WEEK-1.yaml").read_text(encoding="utf-8").startswith("title: Theirs")
    assert (target / "figures" / "week-1" / "q1.png").is_file()  # a folder in both is merged
    assert not (data / "sets" / "figures").exists()


@pytest.mark.parametrize("where", ["inside", "contains", "same", "missing", "file", "relative"])
def test_bad_folder_refused(data, tmp_path, where):
    c = make_client(data)
    sets = data / "sets"
    (sets / "sub").mkdir()
    (tmp_path / "f.txt").write_text("x")
    path = {"inside": str(sets / "sub"), "contains": str(data), "same": str(sets),
            "missing": str(tmp_path / "nope"), "file": str(tmp_path / "f.txt"), "relative": "sets"}[where]
    r = post(c, "/api/sets_dir/set", {"path": path, "mode": "use"})
    assert r.status_code == 400 and r.json()["error"] == "sets_dir_bad", where
    assert c.get("/api/state").json()["sets_dir"]["default"] is True


def test_bad_mode_refused(data, tmp_path):
    c = make_client(data)
    assert post(c, "/api/sets_dir/set", {"path": str(tmp_path), "mode": "copy"}).status_code == 400


def test_not_while_a_class_runs(data, tmp_path):
    store = SetStore(data)
    stem = store.create("Week 1", "en")
    fake = FakePopen()
    c = make_client(data, classrun=ClassRun(data, store, popen=fake, **FAST))
    try:
        assert post(c, "/api/settings", {"tunnel": "none"}).status_code == 200
        assert post(c, "/api/class/start", {"stem": stem}).status_code == 200
        wait(lambda: c.get("/api/state").json()["class"]["state"] == "running")
        r = post(c, "/api/sets_dir/set", {"path": str(tmp_path), "mode": "use"})
        assert r.status_code == 409 and r.json()["error"] == "class_running"
        r = post(c, "/api/sets_dir/default", {"mode": "use"})
        assert r.status_code == 409 and r.json()["error"] == "class_running"
    finally:
        for p in fake.procs:
            if p.poll() is None:
                p.kill()


class Waiting:
    """A proposal stand-in: only status() is read."""

    def __init__(self, mode, target):
        self.store = None
        self.mode, self.target = mode, target

    def status(self):
        return {"state": "ready", "mode": self.mode, "target": self.target}


def test_not_while_a_change_proposal_waits(data, tmp_path):
    store = SetStore(data)
    stem = store.create("Week 1", "en")
    w = Waiting("modify", stem)
    w.store = store
    c = make_client(data, proposals=w)
    other = tmp_path / "other"
    other.mkdir()
    r = post(c, "/api/sets_dir/set", {"path": str(other), "mode": "use"})
    assert r.status_code == 409 and r.json()["error"] == "sets_dir_busy"
    w.mode, w.target = "create", None  # a new set's proposal does not hold the folder
    assert post(c, "/api/sets_dir/set", {"path": str(other), "mode": "use"}).status_code == 200


def test_chosen_folder_gone(data, tmp_path):
    target = tmp_path / "Dropbox"
    target.mkdir()
    c = make_client(data)
    assert post(c, "/api/sets_dir/set", {"path": str(target), "mode": "use"}).status_code == 200
    target.rmdir()
    st = c.get("/api/state").json()
    assert st["sets_dir"] == {"path": str(target), "available": False, "default": False} and st["sets"] == []
    r = post(c, "/api/sets/create", {"title": "A", "language": "en"})
    assert r.status_code == 409 and r.json()["error"] == "sets_dir_missing"
    assert not target.exists()
    r = post(c, "/api/sets_dir/open")
    assert r.status_code == 409 and r.json()["error"] == "sets_dir_missing"


def test_default_folder_is_made_again(data):
    (data / "sets").rmdir()
    c = make_client(data)
    assert post(c, "/api/sets/create", {"title": "A", "language": "en"}).status_code == 200
    assert (data / "sets" / "a.yaml").is_file() or any((data / "sets").iterdir())


def test_open_uses_the_system_file_manager(data):
    calls = []
    c = make_client(data, open_runner=calls.append)
    assert post(c, "/api/sets_dir/open").json() == {"ok": True}
    assert calls == [setsdir.folder_command(data / "sets", sys.platform)]


def test_folder_command():
    p = Path("/a/b c")
    assert setsdir.folder_command(p, "darwin") == ["open", str(p)]
    win = PureWindowsPath(r"C:\Users\me\Sets,2026")  # unquoted, Explorer would open Documents
    assert setsdir.folder_command(win, "win32") == r'explorer "C:\Users\me\Sets,2026"'
    assert setsdir.folder_command(p, "linux") == ["xdg-open", str(p)]


def test_new_error_codes():
    for code in ("sets_dir_bad", "sets_dir_busy", "sets_dir_missing", "set_changed", "name_refused"):
        assert code in app_module.ERROR_CODES


def test_problem_ignores_capitals_on_mac_and_windows(tmp_path):
    sets = tmp_path / "Sets"
    (sets / "Sub").mkdir(parents=True)
    upper = Path(str(sets).upper())
    if not upper.is_dir():
        pytest.skip("this disk tells capitals apart")
    assert setsdir.problem(sets, upper, platform="darwin") == "This is already the question sets folder."
    assert setsdir.problem(sets, Path(str(sets / "Sub").upper()), platform="win32") is not None


# ---- fix round 1: never replace what is in the new folder ---------------------------------------------------

import unicodedata


@pytest.mark.parametrize("same", [True, False])
def test_nfd_name_in_target_is_a_clash(tmp_path, monkeypatch, same):
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: same)
    old, new = tmp_path / "old", tmp_path / "new"
    nfc, nfd = unicodedata.normalize("NFC", "café"), unicodedata.normalize("NFD", "café")
    (old / nfc).mkdir(parents=True)
    (old / nfc / "a.yaml").write_text("mine", encoding="utf-8")
    (new / nfd).mkdir(parents=True)
    (new / nfd / "a.yaml").write_text("theirs", encoding="utf-8")
    moved, left = setsdir.move_all(old, new)
    assert moved == 0 and len(left) == 1  # merged folder, its a.yaml clashes
    assert (old / nfc / "a.yaml").read_text(encoding="utf-8") == "mine"
    assert (new / nfd / "a.yaml").read_text(encoding="utf-8") == "theirs"


def _late_file(monkeypatch, new: Path, name: str, raw: bytes):
    """A sync client adds `name` to the new folder right after the console listed it."""
    real = setsdir._names

    def names(folder):
        got = real(folder)
        if Path(folder) == new and not (new / name).exists():
            (new / name).write_bytes(raw)
        return got

    monkeypatch.setattr(setsdir, "_names", names)


@pytest.mark.parametrize("same", [True, False])
@pytest.mark.parametrize("checked", [True, False])
def test_item_appearing_after_listing_is_left(tmp_path, monkeypatch, fake_trash, same, checked):
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: same)
    if not checked:  # it appears even after the check: the exclusive move or copy still refuses it
        monkeypatch.setattr(setsdir, "_exists", lambda p: False)
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    (old / "week.yaml").write_bytes(b"mine")
    (old / "figures" / "week").mkdir(parents=True)
    (old / "figures" / "week" / "q1.png").write_bytes(PNG)
    _late_file(monkeypatch, new, "week.yaml", b"theirs")
    moved, left = setsdir.move_all(old, new)
    assert moved == 1 and len(left) == 1 and "week.yaml" in left[0]
    assert (new / "week.yaml").read_bytes() == b"theirs" and (old / "week.yaml").read_bytes() == b"mine"
    assert "week.yaml" not in [p.name for p in fake_trash]


def test_folder_appearing_after_listing_is_not_removed(tmp_path, monkeypatch, fake_trash):
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: False)
    monkeypatch.setattr(setsdir, "_exists", lambda p: False)
    old, new = tmp_path / "old", tmp_path / "new"
    (old / "生物").mkdir(parents=True)
    (old / "生物" / "a.yaml").write_bytes(b"mine")
    new.mkdir()
    real = setsdir._names

    def names(folder):
        got = real(folder)
        if Path(folder) == new and not (new / "生物").exists():
            (new / "生物").mkdir()
            (new / "生物" / "b.yaml").write_bytes(b"theirs")
        return got

    monkeypatch.setattr(setsdir, "_names", names)
    moved, left = setsdir.move_all(old, new)
    assert moved == 0 and len(left) == 1
    assert (new / "生物" / "b.yaml").read_bytes() == b"theirs" and (old / "生物" / "a.yaml").is_file()
    assert fake_trash == []


def test_an_error_on_one_item_leaves_it_and_goes_on(data, tmp_path, monkeypatch, fake_trash):
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: False)
    real = setsdir.same_files

    def check(a, b):
        if a.name == "logos":
            raise PermissionError("no access")
        return real(a, b)

    monkeypatch.setattr(setsdir, "same_files", check)
    target = tmp_path / "usb"
    target.mkdir()
    two_sets(data / "sets")
    c = make_client(data)
    j = post(c, "/api/sets_dir/set", {"path": str(target), "mode": "move"}).json()
    assert j["ok"] is True and j["moved"] == 3 and len(j["left"]) == 1 and "no access" in j["left"][0]
    assert not (target / "logos").exists() and (data / "sets" / "logos" / "school.png").is_file()
    assert c.get("/api/state").json()["sets_dir"]["path"] == str(target)  # the switch is saved


def test_set_changes_refused_while_moving(data, tmp_path):
    store = SetStore(data)
    stem = store.create("Week 1", "en")
    c = make_client(data)
    c.app.state.console.moving_sets = True
    for path, body in (("/api/sets/save", {"stem": stem, "data": store.get(stem)}),
                       ("/api/sets/create", {"title": "B", "language": "en"}),
                       ("/api/sets/duplicate", {"stem": stem}),
                       ("/api/sets/delete", {"stem": stem}),
                       ("/api/ai/accept", None),
                       ("/api/class/start", {"stem": stem}),
                       ("/api/sets/rename", {"stem": stem, "name": "X"}),
                       ("/api/folders/create", {"parent": "", "name": "F"}),
                       ("/api/folders/rename", {"path": "F", "name": "G"}),
                       ("/api/items/move", {"items": [f"set:{stem}"], "dest": "F"}),
                       ("/api/items/delete", {"items": [f"set:{stem}"]}),
                       ("/api/import", {"filename": "a.yaml", "data": "dGl0bGU6IHgK"}),
                       ("/api/samples/add", {"language": "en"})):
        r = post(c, path, body)
        assert r.status_code == 409 and r.json()["error"] == "sets_dir_busy", path
    c.app.state.console.moving_sets = False
    assert post(c, "/api/sets/create", {"title": "B", "language": "en"}).status_code == 200


def test_data_folder_refused_but_default_allowed(data, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    c = make_client(data)
    assert post(c, "/api/sets_dir/set", {"path": str(other), "mode": "use"}).status_code == 200
    for inside in (data / "runs", data):
        r = post(c, "/api/sets_dir/set", {"path": str(inside), "mode": "use"})
        assert r.status_code == 400 and r.json()["error"] == "sets_dir_bad", inside
    r = post(c, "/api/sets_dir/set", {"path": str(data / "sets"), "mode": "use"})
    assert r.status_code == 400  # only through "Use the default"
    assert post(c, "/api/sets_dir/default", {"mode": "use"}).status_code == 200


def test_problem_normalizes_unicode(tmp_path):
    nfc = tmp_path / unicodedata.normalize("NFC", "題組café")
    nfc.mkdir()
    nfd = Path(str(tmp_path / unicodedata.normalize("NFD", "題組café")))
    if not nfd.is_dir():
        pytest.skip("this disk keeps NFC and NFD names apart")
    assert setsdir.problem(nfc, nfd, platform="linux") == "This is already the question sets folder."


@pytest.mark.parametrize("same", [True, False])
def test_only_sets_and_their_pictures_move(tmp_path, monkeypatch, fake_trash, same):
    """A PDF or other file next to the sets stays in the old folder and is reported, once per folder; links stay
    too. Inside a subfolder that is merged (or copied to another disk) the same rule applies."""
    import os
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: same)
    old, new = tmp_path / "old", tmp_path / "new"
    two_sets(old)
    new.mkdir()
    (old / "Quiz.YML").write_text("title: Q\nquestions: []\n", encoding="utf-8")
    (old / "syllabus.pdf").write_bytes(b"%PDF")
    (old / "notes.txt").write_text("x", encoding="utf-8")
    (old / "生物" / "slides.pdf").write_bytes(b"%PDF")
    os.symlink(tmp_path, old / "away", target_is_directory=True)
    if same:  # a subfolder in both is merged item by item
        (new / "生物").mkdir()
    moved, left = setsdir.move_all(old, new)
    assert (new / "week-1.yaml").is_file() and (new / "Quiz.YML").is_file() and (new / "生物" / "期中.yaml").is_file()
    assert (new / "figures" / "week-1" / "q1.png").is_file() and (new / "logos" / "school.png").is_file()
    assert (old / "syllabus.pdf").is_file() and (old / "notes.txt").is_file() and (old / "生物" / "slides.pdf").is_file()
    assert not (new / "syllabus.pdf").exists() and not (new / "生物" / "slides.pdf").exists()
    assert not os.path.lexists(new / "away") and os.path.islink(old / "away")
    assert moved == 5
    assert left == ['Other files were left in "生物" in the old folder.',
                    'Other files were left in the old folder.']
    assert all(p.suffix != ".pdf" for p in fake_trash)


def test_move_off_a_drive_without_recycle_bin_deletes_checked_originals(data, tmp_path, monkeypatch, fake_trash):
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: False)
    monkeypatch.setattr(setsdir.trash, "has_recycle_bin", lambda p: False)
    target = tmp_path / "disk"
    target.mkdir()
    two_sets(data / "sets")
    c = make_client(data)
    r = post(c, "/api/sets_dir/set", {"path": str(target), "mode": "move"})
    assert r.json() == {"ok": True, "moved": 4, "left": []}
    _moved_ok(target, data / "sets")
    assert fake_trash == []  # no trash there: each original is deleted once its copy is checked
    for name in ("week-1.yaml", "figures", "logos", "生物"):
        assert not (data / "sets" / name).exists()


def test_move_off_a_drive_without_recycle_bin_keeps_original_of_a_bad_copy(data, tmp_path, monkeypatch, fake_trash):
    monkeypatch.setattr(setsdir, "same_volume", lambda a, b: False)
    monkeypatch.setattr(setsdir.trash, "has_recycle_bin", lambda p: False)
    monkeypatch.setattr(setsdir, "same_files", lambda a, b: False)
    target = tmp_path / "disk"
    target.mkdir()
    two_sets(data / "sets")
    c = make_client(data)
    r = post(c, "/api/sets_dir/set", {"path": str(target), "mode": "move"})
    assert r.json()["moved"] == 0
    assert (data / "sets" / "week-1.yaml").exists() and (data / "sets" / "logos" / "school.png").exists()
