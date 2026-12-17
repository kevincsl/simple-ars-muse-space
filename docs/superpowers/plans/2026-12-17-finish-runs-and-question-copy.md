# Question copy in every run, run lock, and finishing runs that did not stop — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each run folder holds a copy of its question file and pictures, a running simple-ars locks its run folder, and `simple-ars-report` finishes a run that did not stop before making its report; launchers get `run_summary(run_dir)`.

**Architecture:** `storage.py` gains the copy and the lock; a new `finish.py` rebuilds the engine from `state.json` exactly as `--resume` does and calls `Engine.shutdown()` with no server; `report.py` checks the lock, finishes when needed, reads the copy first, and exposes `run_summary`.

**Tech Stack:** Python 3.12, `fcntl`/`msvcrt`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-17-finish-runs-and-question-copy-design.md`

## Global Constraints

- Core only: nothing in `src/`, `tests/`, `docs/` (outside `console/`), `site/`, `tools/` may import, mention or depend on `console/` (no `console/`, `simple-ars-console`, `simple_ars_console` strings).
- Copy folder `<run>/questions/`, file `<run>/questions/questions.yaml` (bytes as read); pictures at the same relative path; pictures that are absolute or leave the question file's folder are skipped. Written on a new run and on every `--resume` (replacing the copy). A copy failure prints one `warning:` line and the run goes on.
- `run_started` and `run_resumed` events gain `question_copy: "questions/questions.yaml"` when the copy was written. `state.json` format unchanged.
- Lock file `<run>/run.lock`, held from the time the run folder is used until exit; OS lock (`fcntl.flock` / `msvcrt.locking`), never a pid check.
- A run did not stop = `state.json` exists and `events.jsonl` has a `run_started` or `run_resumed` after its last `run_stopped` (or none).
- Finish line (exact): `This run did not stop (the computer may have shut down). Finished it from state.json: N questions with answers.`
- Locked-run message (exact): `This run is still going. Stop simple-ars first, then make the report.` exit code 3.
- Can't-load message (exact prefix): `This run did not stop, and its question file can't be read: ` + reason; nothing written; exit code 2.
- Extra event `run_finished_later` logged before `run_stopped` when finishing.
- No AI call, server, tunnel or prompt while finishing. User text and docs: English; zh-TW only in zh-TW docs; never Simplified Chinese; manuals say what and how, not why; "audience", never guest/student.
- Commit each task; subjects in plain words; `git add` by name; never push. Tests: `uv run pytest -q`.

## Review Focus

- A run resumed with `--resume` after this change but made before it (no copy yet): the resume writes the copy; finishing an old run without a copy reads the original path.
- A run whose open round is a `multiple: true` text question with several answers per device, or a kept round from going back: finishing writes each round once (no duplicate rows). Test in Task 3.
- Two simple-ars started on the same run folder (`--resume` twice): the second stops with a plain message instead of both writing. Test in Task 2.
- A question file whose picture paths contain spaces or Chinese characters: copied at the same relative path. Test in Task 1.
- Running the report tool twice on a run that did not stop: finishes once, second run only reports. Test in Task 3.

---

### Task 1: Copy the question file and its pictures into the run folder

**Files:**
- Modify: `src/simple_ars/questions.py` (method on `QuestionFile`), `src/simple_ars/storage.py`, `src/simple_ars/__main__.py`, `src/simple_ars/state.py` (event field), `src/simple_ars/report.py` (`load_run` reads the copy first)
- Test: `tests/test_storage.py` (or a new `tests/test_question_copy.py`), `tests/test_report.py`, `tests/test_main.py` if it exists for startup

**Interfaces:**
- Produces:
  - `QuestionFile.picture_paths() -> list[Path]` — resolved paths of every picture the file uses: question and option images, info-page images, `theme.logo`; each once, in file order.
  - `copy_questions(question_file: Path, pictures: Iterable[Path], run_dir: Path) -> str | None` in `storage.py` — writes `run_dir/questions/questions.yaml` and each picture under `run_dir/questions/<path relative to question_file's folder>`; skips pictures not inside that folder; replaces an older copy (remove `run_dir/questions` first); returns `None` on success or a one-line reason on failure (never raises `OSError`).
  - `QUESTION_COPY = "questions/questions.yaml"` constant in `storage.py`.
  - `Engine.question_copy: str | None` (default `None`); `start()` and `resume()` add `question_copy=...` to the `run_started` / `run_resumed` event when set.
  - `report.question_file_of(run_dir: Path, state: dict) -> Path` — the copy if present, else `state["question_file"]`; `load_run` uses it.

- [ ] **Step 1: Tests**
  - `test_copy_writes_yaml_and_pictures(tmp_path)`: a question file with a question image `figures/a b/圖.png`, an option image, a page image and a theme logo → all present under `run/questions/` at the same relative paths; `questions.yaml` bytes equal the source.
  - `test_copy_skips_outside_pictures(tmp_path)`: an image `../x.png` → not copied, returns `None`.
  - `test_copy_replaces_old_copy(tmp_path)`: a stale `run/questions/old.png` is gone after a second copy.
  - `test_copy_failure_returns_reason(tmp_path)`: `run/questions` is a file → returns a string, no exception.
  - `test_run_started_has_question_copy`: an engine with `question_copy` set logs it in `run_started`; without it the event has no such key.
  - `test_report_reads_copy_when_original_is_gone(run_dir)`: delete the original question file after the run → `render_html(load_run(run_dir))` still has the question titles.
  - In the startup path (existing `__main__` tests or a focused test of a helper you extract): a new run and a `--resume` both write the copy; a copy failure prints `warning:` and startup continues.
- [ ] **Step 2:** run, see them fail.
- [ ] **Step 3:** implement. In `__main__`, call `copy_questions` right after `storage = RunStorage(run_dir)`, set `engine.question_copy = QUESTION_COPY` when it returns `None`, else print `warning: could not copy the question file into the run folder: <reason>` to stderr.
- [ ] **Step 4:** focused tests pass; `uv run pytest -q` passes.
- [ ] **Step 5: Commit** `Each run folder keeps a copy of its question file and pictures, and the report reads that copy`.

### Task 2: Lock the run folder while simple-ars runs

**Files:**
- Modify: `src/simple_ars/storage.py`, `src/simple_ars/__main__.py`
- Test: `tests/test_storage.py`

**Interfaces:**
- Produces in `storage.py`:
  - `class RunLock`: `RunLock(run_dir: Path)`, `acquire() -> bool` (non-blocking; creates `run.lock`), `release() -> None`; usable as a context manager that raises `RunLocked` when `acquire()` is False.
  - `class RunLocked(Exception)`.
  - `is_running(run_dir: Path) -> bool` — tries the lock and releases it at once; `False` when the folder or lock file does not exist.
- `__main__`: acquire right after the run folder is chosen and before `RunStorage` writes anything; on failure print `This run is already open in another simple-ars.` to stderr and exit 2; release in the existing shutdown path (and on any exit).

- [ ] **Step 1: Tests**
  - `test_lock_blocks_second_holder(tmp_path)`: first `acquire()` True, second `RunLock` on the same dir `acquire()` False; after `release()`, True.
  - `test_is_running(tmp_path)`: False with no lock file; True while held (from a separate process: use `multiprocessing` or `subprocess` holding the lock, since `fcntl.flock` locks are per open file and a same-process second open may succeed on some systems — make the test reliable on macOS/Linux and skip only what can't run on the platform).
  - `test_lock_released_when_process_dies`: a child process takes the lock and exits without releasing → `is_running` False.
  - A startup test: a held lock on the resume folder → exit 2 with the message.
- [ ] **Step 2–4:** fail, implement (`fcntl.flock(fd, LOCK_EX | LOCK_NB)`; Windows `msvcrt.locking(fd, LK_NBLCK, 1)`), pass; full suite.
- [ ] **Step 5: Commit** `A running simple-ars locks its run folder, so nothing else changes it meanwhile`.

### Task 3: Finish a run that did not stop

**Files:**
- Create: `src/simple_ars/finish.py`
- Modify: `src/simple_ars/state.py` only if `shutdown()` needs a hook for `run_finished_later`; `src/simple_ars/report.py` (`main`)
- Test: `tests/test_finish.py`, `tests/test_report.py`

**Interfaces:**
- Consumes: `RunLock`, `RunLocked`, `question_file_of`, `QUESTION_COPY` (Tasks 1–2), `Engine.resume(snap)`, `Engine.shutdown()`, `read_state` (in `__main__` or wherever it lives; move it to `storage.py` if `finish.py` would otherwise import `__main__`).
- Produces in `finish.py`:
  - `did_not_stop(run_dir: Path) -> bool` — the rule in Global Constraints.
  - `class FinishError(Exception)` — message is the user-facing text.
  - `finish_run(run_dir: Path) -> int` — holds the `RunLock` (raises `RunLocked`), loads questions via `question_file_of` (`load_questions`; any failure → `FinishError("This run did not stop, and its question file can't be read: <reason>")`, nothing written), builds `Engine(qfile, run_secret=…, presenter_key=…, sink=RunStorage(run_dir), question_file=state["question_file"], generated_code=…)` the same way `__main__` does for `--resume`, calls `resume(snap)`, logs `run_finished_later`, calls `shutdown()` (which logs `run_stopped`), closes the storage, and returns the number of questions with at least one vote in `sessions.csv` after finishing. Must not start the grouper or any AI.
- `report.main`: before the existing checks — if `is_running(run_dir)` print the locked message, exit 3; if `did_not_stop(run_dir)`: run `finish_run`, print the finish line with N; on `FinishError` print its message, exit 2. Then continue as today.

- [ ] **Step 1: Tests** (build run folders with a real `Engine` + `RunStorage`, vote, and simply never call `shutdown()`, so `state.json` and events are as after a power cut):
  - `test_did_not_stop_rules`: fresh run → True; after `shutdown()` → False; resumed after stop (a `run_resumed` after `run_stopped`) → True.
  - `test_finish_writes_rows_like_ctrl_c`: open round with 3 votes plus a kept round (went Next) → after `finish_run`, `sessions.csv` has each round once, `answers.csv` has the votes, events end with `run_finished_later`, `run_stopped`; returns 2. Compare against a twin run that was stopped with `shutdown()`: same CSV rows apart from timestamps.
  - `test_finish_multi_text_rows_once`: open round on a `multiple: true` text question, one device 3 answers → 3 answer rows, 1 session row.
  - `test_finish_named_run_writes_names_and_scores`.
  - `test_finish_uses_copy_when_original_deleted`.
  - `test_finish_without_questions_writes_nothing`: no copy, original deleted → `FinishError` with the exact prefix; `sessions.csv` absent; events unchanged.
  - `test_report_main_finishes_then_reports(capsys)` with `--no-ai`: prints the finish line, writes the report; running `main` again prints no finish line.
  - `test_report_main_refuses_locked_run`: hold `RunLock` in a child process → exit code 3 and the message.
  - `test_title_only_run`: a run that never left the title page → finishing writes no rows; `main` then prints the existing "no finished questions yet" message.
- [ ] **Step 2–4:** fail, implement, pass; full suite.
- [ ] **Step 5: Commit** `simple-ars-report finishes a run that did not stop (for example after a shutdown) and then makes its report`.

### Task 4: run_summary for launchers, and docs

**Files:**
- Modify: `src/simple_ars/report.py`, `docs/for-ai-agents.md`, `docs/design-plan.md` (§9), `docs/decisions.md` (new entry, next free Q number: another session may add one meanwhile), `docs/user-manual.md`, `docs/user-manual.zh-TW.md`, `CHANGELOG.md` (`## Unreleased`), `docs/todo.md`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `is_running`, `did_not_stop`, `question_file_of`.
- Produces: `run_summary(run_dir: Path) -> dict` with exactly the keys `run_dir, started_at, title, question_file, answered, stopped, running, report, has_copy` as in the spec; `ValueError` when there is no `state.json`. `started_at` from the first `run_started` event; `title` from the copy or question file (`""` if neither loads); `answered` = distinct session question ids with ≥1 vote: from `sessions.csv` when stopped, from `state.json` (live session + kept) when not; `report` = newest `ars_report_*.pdf`, else `.html`, else `None`.

- [ ] **Step 1: Tests:** `run_summary` on a stopped run with a report, a did-not-stop run (answered from state.json), a running run (child holds the lock), a title-only run (`answered` 0), a pre-change run (`has_copy` False), and a non-run folder (`ValueError`).
- [ ] **Step 2–4:** fail, implement, pass; full suite.
- [ ] **Step 5: Docs.**
  - `for-ai-agents.md`: `run_summary` fields; report exit codes 0/2/3; the finish line; `run.lock`; the `questions/` copy.
  - `design-plan.md` §9: `questions/` copy, `run.lock`, finishing.
  - `decisions.md` next free Q (2026-12-17, Samson): copy in every run (with pictures, replaced on resume); the report tool finishes a run that did not stop; the OS lock.
  - Manuals (en, zh-TW), report section: a run that did not stop (for example after the computer shut down) is finished by the report tool before the report is made; each run folder has a `questions` folder with the questions used. Plain what/how.
  - `CHANGELOG.md` Unreleased: one plain line for each of the three changes.
  - `docs/todo.md`, current section: under Muse, "Check whether the Muse build reads run folders or makes reports; run folders now have `questions/` and `run.lock`, and the report tool finishes runs that did not stop." Under Console follow-up: "After the core release, raise the console's lowest core version to it."
- [ ] **Step 6:** `uv run pytest -q` passes. **Commit** `run_summary for launchers, and docs for run copies, the run lock and finishing runs`.
