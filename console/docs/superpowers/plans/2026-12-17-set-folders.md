# Question Set Folders Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The console keeps question sets as `.yaml` files in a folder tree the teacher chooses (layout of the core's `questions/` folder), and the Question sets tab browses, creates, renames, moves and deletes folders and sets.

**Architecture:** A new pure module `setpaths.py` holds names, ids and path checks. `SetStore` is rewritten around ids (`folder/sub/name`, the set's path without `.yaml`) in a chosen `sets_dir`, with asset-aware move, rename, duplicate and delete. A one-time `layout.py` moves today's `<stem>/<stem>.yaml` sets into the new layout. The API passes ids in bodies and query strings; the page browses one folder at a time.

**Tech Stack:** Python 3.12, FastAPI, PyYAML, send2trash (via `trash.py`), plain ES modules, Playwright for `tools/ui_check.py`.

**Spec:** `console/docs/superpowers/specs/2026-12-17-set-folders-design.md`

## Global Constraints

- Console only: nothing in `src/simple_ars/`, core `tests/`, `docs/` outside `console/`, root `pyproject.toml`; `console/tests/test_separation.py` must pass.
- A set is a `.yaml` or `.yml` file directly in a folder; its pictures in `figures/<file name>/`, logos in `logos/`, next to it.
- Folders `figures`, `logos` and names starting with `.` are never shown and never chosen as names for folders.
- Refused in names: `/ \ : * ? " < > |`, control characters, a trailing space or dot, `.`, `..`, Windows reserved names (`CON PRN AUX NUL COM1–COM9 LPT1–LPT9`, any case, with or without an ending). Names are unique in a folder compared with `casefold()`.
- A file name made from a title: refused characters removed (a full-width `：` stays), ends trimmed, at most 60 characters, empty → `set`, then `-2`, `-3` … when taken.
- Import keeps the imported file's own name (`-2` … when taken). Samples keep the core's English names and go to the top folder; their "already added" check looks at the top folder only.
- Nothing is deleted for good except a half-made set from a failed AI accept (`SetStore.discard`): deletes go through `trash.move`; when it raises, nothing is deleted.
- Never overwrite: a name already in the destination is refused for that item, and the message names it.
- A set moves as one unit (file + the pictures and logos it takes); a file used by another set in the same source folder is copied, not moved.
- Only the open folder's files are read; listing the tree never opens a file.
- Changing file text on move or rename: only exact path strings (`figures/<old>/…`, `logos/<old file>`) are replaced in the text; comments and all else stay.
- User text with `textContent`; English or Traditional Chinese (Taiwan); say "audience"; no `confirm()` (inline `confirmInline`); no CDN, no build step.
- Tests never touch the real trash (the autouse `fake_trash` fixture in `console/tests/conftest.py`).

## Review Focus

- A set whose pictures are also used by another set in its folder (the core's `sample-pictures.yaml` and `sample-pictures.zh-TW.yaml` share `figures/sample-pictures/`): moving, renaming or deleting one must leave the other working — tests in Task 3.
- Chinese folder and file names with spaces, on every route (ids in JSON bodies and URL query strings) — tests in Tasks 1, 2 and 6.
- The chosen folder gone (unplugged drive, Dropbox removed): the tab says so and nothing is written into a new empty folder — test in Task 5.
- A file changed on disk while open in the editor (sync from another computer): Save stops and offers Reload / Save anyway — tests in Tasks 6 and 7.
- Today's sets on first start: every set, picture and logo is in the new layout and still passes its check; a second start does nothing — tests in Task 4.

---

### Task 1: Names, ids and paths (`setpaths.py`)

**Files:**
- Create: `console/src/simple_ars_console/setpaths.py`
- Test: `console/tests/test_setpaths.py`

**Interfaces:**
- Produces:
  - `RESERVED: frozenset[str]` = `{"figures", "logos"}`
  - `name_problem(name: str) -> str | None`: `None` when allowed, else an English sentence naming the problem.
  - `title_name(title: str) -> str`: the file-name base from a title (rules in Global Constraints).
  - `unique(base: str, taken: set[str], suffix: str = "") -> str`: `base` or `base-2`… so that `(name + suffix).casefold()` is not in `{t.casefold() for t in taken}`.
  - `split_id(set_id: str) -> tuple[str, str]`: `("生物/2026 秋", "midterm")`; `("", "midterm")` at the top.
  - `join(folder: str, name: str) -> str`.
  - `resolve(root: Path, rel: str) -> Path`: the path under `root` for a folder path or id; raises `KeyError` for an empty part, `.`/`..`, a backslash, an absolute path, a part starting with `.`, a reserved part, or a result outside `root` (after `resolve()`). `rel == ""` is `root`.

- [ ] **Step 1: Write the failing tests**

```python
from pathlib import Path
import pytest
from simple_ars_console import setpaths as sp

def test_names():
    assert sp.name_problem("第三週複習：植物") is None
    assert sp.name_problem("2026 秋") is None
    for bad in ("a/b", "a\\b", "a:b", "a?", "a*", 'a"', "a<", "a|", "a.", "a ", ".", "..", "", "CON", "nul.yaml", "Com1", ".hidden", "figures", "LOGOS"):
        assert sp.name_problem(bad), bad

def test_title_name():
    assert sp.title_name("第三週複習：植物") == "第三週複習：植物"
    assert sp.title_name('  Quiz: "Week 3"?  ') == "Quiz Week 3"
    assert sp.title_name("???") == "set"
    assert len(sp.title_name("x" * 200)) == 60
    assert sp.title_name("CON") == "CON-set"  # reserved word is made safe

def test_unique_ignores_case():
    assert sp.unique("Midterm", {"midterm.yaml"}, ".yaml") == "Midterm-2"
    assert sp.unique("a", {"a", "A-2"}) == "a-3"

def test_ids_and_resolve(tmp_path):
    assert sp.split_id("生物/2026 秋/midterm") == ("生物/2026 秋", "midterm")
    assert sp.split_id("midterm") == ("", "midterm")
    assert sp.join("", "m") == "m" and sp.join("生物", "m") == "生物/m"
    assert sp.resolve(tmp_path, "生物/2026 秋") == tmp_path / "生物" / "2026 秋"
    assert sp.resolve(tmp_path, "") == tmp_path
    for bad in ("../x", "a/../../x", "/etc", "a\\b", "figures/x", "a//b", ".git", "a/."):
        with pytest.raises(KeyError):
            sp.resolve(tmp_path, bad)
```

- [ ] **Step 2: Run** `uv run --directory console pytest tests/test_setpaths.py -q` — expect ImportError.
- [ ] **Step 3: Implement `setpaths.py`** with the signatures above. A reserved Windows name as a whole title becomes `<name>-set`.
- [ ] **Step 4: Run** the same command — expect pass.
- [ ] **Step 5: Commit** `git add console/src/simple_ars_console/setpaths.py console/tests/test_setpaths.py` — "Console: rules for folder and file names of question sets".

---

### Task 2: `SetStore` on ids in a chosen folder

**Files:**
- Modify: `console/src/simple_ars_console/sets.py` (class `SetStore`, `SetSummary`, `slugify` removed when no longer used)
- Test: `console/tests/test_sets.py` (rewrite store fixtures for the new layout)

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `SetStore(root: Path, sets_dir: Path | None = None)`; `root` is the data folder (backups stay in `root/"backups"`); `sets_dir` defaults to `root/"sets"`; attribute `sets_dir: Path` (settable).
  - `available() -> bool`: `sets_dir.is_dir()`.
  - `SetSummary` gains `name: str` (file name without ending), `folder: str`, `problem: str | None`; field `stem` now holds the id.
  - `@dataclass FolderEntry(name: str, path: str, sets: int)`; `@dataclass FolderListing(path: str, folders: list[FolderEntry], sets: list[SetSummary])`.
  - `yaml_path(set_id) -> Path` (`.yaml` first, else `.yml`; `KeyError` when neither).
  - `all_sets() -> list[str]`: every id in the tree, sorted, from directory listings only.
  - `folders() -> list[str]`: every folder path, sorted, `""` first.
  - `listing(folder: str) -> FolderListing`: reads only that folder's set files. `name.yml` next to `name.yaml` gets `problem="same name as another set"`. Unreadable or invalid files are listed with `problem` set to the reason.
  - `create(title: str, language: str, folder: str = "") -> str` (file name from `title_name`).
  - `get(set_id) -> dict`, `modified(set_id) -> float` (mtime), `save(set_id, data, expected: float | None = None) -> CheckResult` raising `SetChanged` (new exception) when `expected` is given and differs from `modified(set_id)`.
  - `check(set_id) -> CheckResult`; `add_picture(set_id, name, raw) -> str` writing `figures/<name>/<file>` next to the set file and returning that relative path.
  - Backups in `root/"backups"/<id>/` (folders as folders) — today's `KEEP_BACKUPS`.
  - `lock/unlock/locked(set_id)`; `folder_locked(folder: str) -> bool` (any locked id inside it).
  - `discard(set_id)`: removes the file and its `figures/<name>/` for good (failed AI accept only).

- [ ] **Step 1: Write the failing tests** (`store` fixture: `SetStore(tmp_path, tmp_path / "q")` with `q` made):

```python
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
    sid = store.create("T", "en"); seen = store.modified(sid)
    p = store.yaml_path(sid); p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8"); os.utime(p, (seen + 5, seen + 5))
    with pytest.raises(SetChanged):
        store.save(sid, store.get(sid), expected=seen)
    assert store.save(sid, store.get(sid)).ok  # Save anyway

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
```

(`_mk(store, rel)` makes the folder and returns `rel`; `PNG` is the small PNG the existing tests already build.) Keep the existing tests that still apply (check rules, locks, round trips) moved to ids.

- [ ] **Step 2: Run** `uv run --directory console pytest tests/test_sets.py -q` — expect failures.
- [ ] **Step 3: Implement** the interfaces above in `sets.py`. `listing` uses one `os.scandir` of the folder plus one per subfolder (counts of `.yaml`/`.yml` entries only).
- [ ] **Step 4: Run** the test file — expect pass. (Other console tests still fail until Task 6; do not fix them here.)
- [ ] **Step 5: Commit** — "Console: question sets are YAML files in a folder tree, named by their path".

---

### Task 3: Move, rename, duplicate and delete with their pictures; folders

**Files:**
- Create: `console/src/simple_ars_console/setmoves.py` (functions over a `SetStore`)
- Test: `console/tests/test_setmoves.py`

**Interfaces:**
- Consumes: Tasks 1–2; `sets.picture_values(data)`; `trash.move(path)`.
- Produces:
  - `assets(store, set_id) -> list[str]`: relative picture and logo paths the set's file uses (from `picture_values`), only those inside its folder.
  - `@dataclass Outcome(done: list[str], refused: list[tuple[str, str]])` — items as `"set:<id>"` / `"folder:<path>"`, reason in English.
  - `move(store, items: list[str], dest: str) -> Outcome`
  - `rename_set(store, set_id, new_name) -> str` (new id); `duplicate(store, set_id) -> str` (same folder, title + " copy", file name from the new title)
  - `delete(store, items: list[str]) -> Outcome` (to the trash)
  - `create_folder(store, parent: str, name: str) -> str`; `rename_folder(store, path, new_name) -> str`
  - `SetStore.delete(set_id)` now calls `delete(store, ["set:" + set_id])` and raises when refused.
- Rules (from the spec): a file used by no other set in the source folder moves; a used-by-another file is copied; `logos/x.png` clashing with a different file at the destination becomes `logos/x-2.png` and the text follows; same bytes → shared, nothing written. Path text changes replace only exact strings. A set moves as one unit: prepare every copy first, then move; on any error undo what was done and refuse the item. Locked sets and folders holding a locked set are refused with "in use in class". A folder cannot move into itself or below itself. Delete: the file goes to the trash, and each asset only when no other set in that folder uses it; an emptied `figures/<name>/` goes too. Backups move with a moved or renamed set.

- [ ] **Step 1: Write the failing tests:**

```python
def test_move_takes_own_pictures(store, fake_trash):
    sid = _set_with_picture(store, "", "A", "figures/A/p.png")
    out = setmoves.move(store, ["set:" + sid], _mk(store, "生物"))
    assert out.done == ["set:A"] and out.refused == []
    assert (store.sets_dir / "生物" / "figures" / "A" / "p.png").is_file()
    assert not (store.sets_dir / "figures" / "A").exists()
    assert store.check("生物/A").ok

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
    assert "logos/logo-2.png" in store.yaml_path("x/a").read_text(encoding="utf-8")
    assert (store.sets_dir / "x" / "logos" / "logo.png").read_bytes() == b"two"

def test_rename_keeps_comments_and_moves_pictures(store):
    sid = _set_with_picture(store, "", "old", "figures/old/p.png", comment="# keep me")
    new = setmoves.rename_set(store, sid, "新名字")
    text = store.yaml_path(new).read_text(encoding="utf-8")
    assert new == "新名字" and "# keep me" in text and "figures/新名字/p.png" in text

def test_name_clash_refused_nothing_overwritten(store):
    store.create("Same", "en"); store.create("Same", "en", _mk(store, "x"))
    out = setmoves.move(store, ["set:Same"], "x")
    assert out.done == [] and out.refused[0][0] == "set:Same"

def test_folder_rules(store):
    _mk(store, "a/b"); sid = store.create("T", "en", "a/b"); store.lock(sid)
    assert setmoves.move(store, ["folder:a"], "a/b").refused
    assert setmoves.move(store, ["folder:a"], "").refused  # already there
    store.unlock(sid); _mk(store, "c")
    assert setmoves.move(store, ["folder:a"], "c").done == ["folder:a"]
    assert store.all_sets() == ["c/a/b/T"]
    assert setmoves.rename_folder(store, "c/a", "甲") == "c/甲"
    with pytest.raises(ValueError):
        setmoves.create_folder(store, "", "figures")

def test_failed_trash_deletes_nothing(store, monkeypatch):
    sid = store.create("T", "en")
    monkeypatch.setattr(trash, "send2trash", lambda p: (_ for _ in ()).throw(OSError("no trash")))
    out = setmoves.delete(store, ["set:" + sid])
    assert out.refused and store.yaml_path(sid).is_file()
```

- [ ] **Step 2: Run** `uv run --directory console pytest tests/test_setmoves.py -q` — expect ImportError.
- [ ] **Step 3: Implement** `setmoves.py` with the interfaces and rules above.
- [ ] **Step 4: Run** — expect pass.
- [ ] **Step 5: Commit** — "Console: move, rename, copy and delete question sets with their pictures; folders".

---

### Task 4: Today's sets into the new layout (once)

**Files:**
- Create: `console/src/simple_ars_console/layout.py`
- Modify: `console/src/simple_ars_console/app.py` (call it once at start, before the store is used)
- Test: `console/tests/test_layout.py`

**Interfaces:**
- Produces: `migrate_old_layout(sets_dir: Path, backups: Path) -> list[str]` — problems in English, one per item left in place. Old set: a folder `<stem>` matching `[a-z0-9][a-z0-9-]*` that holds `<stem>.yaml`. Moves `<stem>.yaml` to `sets_dir/<stem>.yaml` (name clash → `-2`, the text follows as in Task 3), `<stem>/figures/<stem>/` to `sets_dir/figures/<stem>/`, `<stem>/logos/*` into `sets_dir/logos/` with the logo clash rule, then removes the emptied `<stem>` folder (rmdir only, never a non-empty folder); backups `backups/<stem>/` stay where they are (the id is the same `<stem>`). A second call finds nothing and returns `[]`. `Console` keeps the problems and the `/api/state` `sets_notice` shows them once.

- [ ] **Step 1: Write the failing tests:** an old set with a picture and a logo → new files in place, `SetStore(...).check(stem).ok`, old folder gone; two old sets with logos of the same name and different bytes → second gets `logo-2.png` in its text; an old folder holding a stray extra file → the set moves, the folder stays, a problem names it; second run returns `[]` and changes nothing (compare a tree listing before/after).
- [ ] **Step 2: Run** `uv run --directory console pytest tests/test_layout.py -q` — expect ImportError.
- [ ] **Step 3: Implement** `layout.py`, reusing Task 3's text and logo helpers; call it in `create_app` for the default `sets_dir`.
- [ ] **Step 4: Run** — expect pass.
- [ ] **Step 5: Commit** — "Console: existing question sets are moved once into the new folder layout".

---

### Task 5: The question sets folder setting, and folder dialogs

**Files:**
- Modify: `console/src/simple_ars_console/settings.py` (`Settings.sets_dir: str = ""`, `Settings.open_folder: str = ""`), `filedialog.py` (`choose_folder(title, start_dir, *, platform, run, which) -> str | None`), `windialog.py` (folder mode: 4th argument `folder`, `SHBrowseForFolderW` with `BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE`, owned by the same front window), `app.py`
- Test: `console/tests/test_filedialog.py`, `console/tests/test_app.py`

**Interfaces:**
- Produces:
  - `Console.sets_dir() -> Path` (setting or `<data>/sets`).
  - `POST /api/sets_dir/choose` → `{"chosen": bool, "path"?: str}` (dialog only, nothing changes).
  - `POST /api/sets_dir/set {path, mode: "move" | "use"}` → `{"ok": true, "moved": n, "left": [problems]}`; errors `409 class_running`, `409 sets_dir_busy` (an AI proposal for an existing set waiting), `400 sets_dir_bad` (not a folder, inside the current one, or containing it).
  - "move": same volume → `os.replace` per top-level item; otherwise copy each set as a unit (Task 3), compare size and bytes, then `trash.move` the originals.
  - `/api/state` gains `sets_dir: {path, available}`.
- macOS `choose folder` via `osascript` (as `choose_file`); Linux `zenity --file-selection --directory` / `kdialog --getexistingdirectory`.

- [ ] **Step 1: Write the failing tests:** `choose_folder` argv per platform (as the existing `choose_file` tests); `windialog.main([title, start, "", "folder"])` calls a monkeypatched `choose_folder` helper; API: `set` with "use" switches the store and `/api/state` shows the new path; "move" moves two sets with pictures and the old folder is empty after; a folder inside the current one → `400 sets_dir_bad`; during a running class (FakePopen) → `409 class_running`; removing the chosen folder → `/api/state` `sets_dir.available` is false and `POST /api/sets/create` answers `409 sets_dir_missing` without making the folder.
- [ ] **Step 2: Run** `uv run --directory console pytest tests/test_filedialog.py tests/test_app.py -q -k "folder or sets_dir"` — expect failures.
- [ ] **Step 3: Implement.** Add `sets_dir_bad`, `sets_dir_busy`, `sets_dir_missing`, `set_changed`, `name_refused` to `ERROR_CODES`.
- [ ] **Step 4: Run** — expect pass.
- [ ] **Step 5: Commit** — "Console: choose where the question sets folder is (Dropbox, Google Drive, iCloud)".

---

### Task 6: The API on ids; class, AI, import, export and samples

**Files:**
- Modify: `console/src/simple_ars_console/app.py`, `bundle.py`, `samples.py`, `aiq.py`, `classrun.py`
- Test: `console/tests/test_app.py`, `test_bundle.py`, `test_samples.py`, `test_aiq.py`, `test_classrun.py`

**Interfaces:**
- Consumes: Tasks 2, 3, 5.
- Produces (ids are strings like `生物/2026 秋/T`; `stem` keeps its name in bodies and answers):
  - `GET /api/sets/get?stem=…` (replaces `/api/sets/{stem}`) → adds `"modified"`.
  - `GET /api/sets/picture?stem=…&path=…`, `GET /api/export?stem=…`.
  - `GET /api/folder?path=…` → `FolderListing` as JSON, each set with `locked`.
  - `POST /api/sets/create {title, language, folder}`; `POST /api/import {filename, data, folder}`; `POST /api/ai/accept {folder}`.
  - `POST /api/sets/save {stem, data, expected?: float}` → `409 set_changed` on `SetChanged`.
  - `POST /api/sets/rename {stem, name}` → `{stem}`; `POST /api/folders/create {parent, name}`; `POST /api/folders/rename {path, name}`; `POST /api/items/move {items, dest}` → `Outcome`; `POST /api/items/delete {items}` → `Outcome`. Name problems → `400 name_refused` with the sentence from `name_problem`.
  - `/api/state` `sets` becomes `[{stem, name, folder, locked}]` from `all_sets()` (no file reads); `welcome.ask_samples` uses it.
  - `import_file(store, filename, raw, folder="")`: keeps the file's own name (`unique`), writes `figures/<name>/` and `logos/` with the logo clash rule.
  - `export_set` builds the zip from `assets()` with paths as in the file.
  - `samples.add` imports into `""` and skips a sample whose title is already a set in the top folder.
  - `aiq._check_with_pictures` copies only the target's `assets()` into the scratch folder (not the whole folder).
  - Class start: when `check` cannot read the file, the message adds: "If this file is in Dropbox, Google Drive or iCloud, make it available offline and try again."
- [ ] **Step 1: Update and add tests:** every existing route test moves to ids; a set in `生物/2026 秋` with a picture round-trips get → save → picture → export → import into `x` (name `T-2` when `T` exists); `save` with an old `expected` → `409 set_changed`; `items/move` and `items/delete` return the `Outcome`; samples go to the top folder and keep `sample-quiz.yaml`; a class runs on `a/b/T` and `class.json` holds `"set": "a/b/T"`; AI accept with `folder` puts the set there.
- [ ] **Step 2: Run** `uv run --directory console pytest -q` — expect failures in the touched files.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run --directory console pytest -q` — expect all pass.
- [ ] **Step 5: Commit** — "Console: question sets addressed by folder path everywhere (editor, class, AI, import, export, samples)".

---

### Task 7: The page

**Files:**
- Modify: `console/src/simple_ars_console/static/js/sets.js`, `editor.js`, `classarea.js`, `settings.js`, `proposal.js` (accept with folder), `welcome.js` if needed, `static/app.css`, `static/i18n/en.json`, `static/i18n/zh-TW.json`
- Test: `console/tools/ui_check.py`

**Interfaces:**
- Consumes: Task 6 routes.
- Behavior (spec "The Question sets tab"): path line (「全部題組 › 生物 › 2026 秋」, English "All sets › …"), folder rows then set rows, check boxes, bar with count + **Move to…** + **Delete**, Move to… list of `folders()` indented, without the open folder, ticked folders and their subfolders; **New folder**; folder row **Rename** and **Delete** (「要把「2026 秋」和裡面的 4 個題組移到{bin}嗎？」); set row **Rename file**; the open folder is saved in `settings.open_folder`; missing folder notice with **Choose folder…**; an action on a set or folder that is gone (`404`) shows "not found" and reads the folder again. Settings refuses to change the folder while the editor has unsaved changes (the page checks before calling `/api/sets_dir/set`). Editor: on `409 set_changed` show 「這個檔案在你開啟之後被改過（例如雲端同步）。」 with **Reload** and **Save anyway**. Class tab menu: `folder / name`, sorted by id. Settings: "Question sets folder" card (path, **Choose folder…**, **Open folder**, inline Move my sets there / Use this folder as it is / Cancel).
- New strings in both languages; Traditional Chinese, "audience" never guest/student.

- [ ] **Step 1: Add ui_check steps:** make folder 「生物」, open it, New set inside, path line shows 「全部題組 › 生物」 in zh; tick the set and a second one, Move to… top, both gone from 「生物」; rename a folder; delete a folder with one set (fake trash gets it); rename a set file; editor Save after the file changed on disk shows Reload / Save anyway; Settings Choose folder (fake dialog returns a scratch folder) → Use this folder as it is → the tab lists that folder.
- [ ] **Step 2: Run** `uv run --directory console --with playwright python tools/ui_check.py` — expect the new steps to fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — expect `ALL STEPS OK`; look at the new screenshots.
- [ ] **Step 5: Commit** — "Console: folders in the Question sets tab: open, new, rename, move, delete; choose the question sets folder in Settings".

---

### Task 8: Docs, screenshots, Windows items

**Files:**
- Modify: `console/docs/quick-start.md`, `quick-start.zh-TW.md`, `site/console-quick-start.html`, `site/zh-tw/console-quick-start.html`, `site/console.html`, `site/zh-tw/console.html`, `console/docs/decisions.md` (C16), `console/docs/design.md` (set store and data folder sections), `console/CHANGELOG.md`, `console/tools/site_screens.py` (Question sets shot with a folder), `docs/todo.md` (Windows section), `CLAUDE.md` status line
- [ ] **Step 1:** Quick starts: a short "Folders" paragraph (what and how, no why), the Settings folder line; site pages the same; C16 records the choices in the spec's Approaches section with Samson's choices and the builder's calls.
- [ ] **Step 2:** `docs/todo.md` Windows items: the folder dialog (`SHBrowseForFolderW`) opens in front and returns a Chinese path; a sets folder on another drive and in OneDrive or Google Drive: Move my sets there copies and puts the originals in the Recycle Bin; delete in a Google Drive streaming folder shows the trash message and deletes nothing.
- [ ] **Step 3:** `uv run --directory console --with playwright python tools/site_screens.py`; look at the changed pictures.
- [ ] **Step 4:** `uv run --directory console pytest -q` and `uv run pytest -q` (core, unchanged) — expect all pass.
- [ ] **Step 5: Commit** each file group by name — "Console docs: folders and the question sets folder".
