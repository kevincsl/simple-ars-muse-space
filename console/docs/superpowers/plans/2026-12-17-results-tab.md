# Results tab and the core's renamed keys — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The console's question editor follows the core's renamed and new keys, and a new Results tab lists every class with Open folder, Open report and Make report (finishing a class that did not stop).

**Architecture:** The editor maps old keys on load and writes new ones. A `runs.py` module lists run folders through the core's public `simple_ars.report.run_summary`; `ClassRun` gets a report job for any run folder (report first, then the CSV zip); the page gets a Results tab. `MIN_CORE_VERSION` is raised later, after Samson's core release.

**Tech Stack:** Python 3.12, FastAPI, plain ES modules, pytest, Playwright (`tools/ui_check.py`).

**Spec:** `console/docs/superpowers/specs/2026-12-17-results-tab-design.md` (core side: `docs/superpowers/specs/2026-12-17-finish-runs-and-question-copy-design.md`, built first by `docs/superpowers/plans/2026-12-17-finish-runs-and-question-copy.md`).

## Global Constraints

- Work only in `console/` (and `site/console*.html`, `site/zh-tw/console*.html`, `site/img/*/console-*.png` for docs). Never change the core in this plan.
- The console may call public core functions: `simple_ars.report.run_summary(run_dir) -> dict` (keys `run_dir, started_at, title, question_file, answered, stopped, running, report, has_copy`; `ValueError` for a non-run folder) and the report module as a child process (`python -m simple_ars.report RUN [--no-ai | --ai X]`, exit 0 ok, 2 can't, 3 running).
- Do not change `MIN_CORE_VERSION` or the README "Needs simple-ars" line in this plan (after the core release; it is in `docs/todo.md`).
- No `confirm()`; user text via `textContent`; strings in `en.json` and `zh-TW.json`, Traditional Chinese (Taiwan) only, the UI says 中文; "audience"/聽眾, never guest/student or 學生/來賓 in new strings.
- Tab label: **Results** / 「結果」, after Class. Status labels (exact): Report ready / 報告已完成; No report yet / 尚未產生報告; Did not stop / 沒有正常結束; Running now / 正在上課; No answers / 沒有作答. Buttons: Open report / 開啟報告; Open folder / 打開資料夾 (reuse the existing key if one exists); Make report / 產生報告; Make report again / 重新產生報告. Did-not-stop hint: "The computer may have shut down during class. Make the report to finish it." / 「上課時電腦可能關機了。產生報告時會一併收尾。」 Empty: "No classes yet. They appear here after you start a class." / 「還沒有上過課。開始上課後，這裡就會列出來。」 Working: "Making the report…" / 「正在產生報告…」
- Editor: AI check box label **AI check (names and answers)** / 「AI 檢查（名字和回答）」, shown for named sets and for anonymous sets with a text question; writes `ai_moderation`. Select-all writes `multiple: true`. Old keys read: `select: many` → `multiple: true`, `name_check` → `ai_moderation`; saved with the new keys only.
- Commit each task with plain-words subjects; `git add` by name; never push. Tests: `uv run --directory console pytest -q` (all must pass by the end of Task 1, including the two failures that existed before).

## Review Focus

- A set saved with `select: many` and `name_check: false` before this release, opened and saved without changes: the file now has `multiple: true` / `ai_moderation: false` and loads in the core. Test in Task 1.
- The class that is running right now in the console: its row says Running now and offers no Make report (the core would exit 3 anyway). Test in Task 3.
- Make report on a did-not-stop run: the zip is made after the report, so it holds the rows the core just wrote. Test in Task 3.
- Two Make report clicks (same or different rows) close together: one runs, the other gets `409 report_busy`. Test in Task 3.
- A runs folder with stray files (`console-*.log`, a half-made folder without `state.json`): ignored, no error. Test in Task 3.

---

### Task 1: Editor and checks follow the core's renamed keys

**Files:**
- Modify: `console/src/simple_ars_console/static/js/editor.js`, `static/i18n/en.json`, `static/i18n/zh-TW.json`, `static/i18n/engine.zh-TW.json`, `console/tests/test_sets.py`, `console/tools/ui_check.py` (select-all step), any Python that writes or reads `select`/`name_check` (`git grep -n "name_check\|\"select\"\|select: many" console/`)
- Test: `console/tests/test_sets.py`, `console/tests/test_i18n.py` (existing engine-table test)

- [ ] **Step 1:** Make the two known failures pass for the right reason: `test_check_select_all_and_info_pages` uses `"multiple": True`; `engine.zh-TW.json` gets zh-TW for every core message its test lists as missing (read the test's failure output; wording plain Traditional Chinese (Taiwan)). Add `test_old_keys_saved_as_new(store)`: a set file written with `select: many` and `name_check: false` → `store.get` + `store.save` → file has `multiple: true` and `ai_moderation: false`, no old keys, and `store.check` is ok. If the mapping happens only in the page (editor.js), put it there and cover it in ui_check instead; prefer a Python-side mapping in `sets.py` if sets pass through it on load.
- [ ] **Step 2:** editor.js: `TOP_KEYS` `name_check` → `ai_moderation`; choice keys `select` → `multiple`; the select-all box writes `multiple: true`; the AI check box per Global Constraints (visibility rule, label, hint "Off: names and answers show at once, with no AI check." / 「關閉時，名字和回答會直接顯示，不經 AI 檢查。」).
- [ ] **Step 3:** ui_check select-all step writes and expects `multiple: true`; the full `tools/ui_check.py` run reaches its end again.
- [ ] **Step 4:** `uv run --directory console pytest -q` all pass (0 failures); `uv run --directory console --with playwright python tools/ui_check.py` passes.
- [ ] **Step 5: Commit** `Question editor: select-all saves multiple: true and the AI check (names and answers) saves ai_moderation; older sets still open`.

### Task 2: Editor offers the new question options

**Files:**
- Modify: `console/src/simple_ars_console/static/js/editor.js` (`QUESTION_KEYS.text` gets `word_cloud`, `multiple`; time-limit choices), i18n files, `console/tools/ui_check.py`
- Test: ui_check, and `console/tests/test_sets.py` round trip

- [ ] **Step 1:** Text questions get two boxes: **Show answers as a list** / 「以清單顯示回答」 (writes `word_cloud: false`; unchecked removes the key) and **Several answers per person** / 「每人可送多則」 (writes `multiple: true`). Time limit gets **Opens at once, no time limit** / 「直接開放作答，不限時」 (`[0, 0]`), and the quick-fire mode accepts answer time 0 shown as "no limit" / 「不限時」 (`[R, 0]`). Existing modes and the "set in file" display keep working.
- [ ] **Step 2:** `test_new_text_options_round_trip(store)`: a text question with `word_cloud: false`, `multiple: true`, `time_limit: [0, 0]` saves and checks ok. ui_check: set the three options in the editor, save, reopen, they are still set.
- [ ] **Step 3:** tests pass. **Commit** `Question editor: answer lists, several answers per person, and questions that open at once with no time limit`.

### Task 3: Run list and making a report for any class

**Files:**
- Create: `console/src/simple_ars_console/runs.py`
- Modify: `console/src/simple_ars_console/classrun.py` (`_report_and_zip` order; a report job for any run), `console/src/simple_ars_console/app.py` (routes, state), `static/i18n/*.json` (error strings)
- Test: `console/tests/test_runs.py`, `console/tests/test_app.py`, `console/tests/test_classrun.py`

**Interfaces:**
- Produces:
  - `runs.list_runs(runs_dir: Path) -> list[dict]` — every subfolder matching `^\d{8}-\d{6}$` with a `state.json`, newest first, each the core's `run_summary` plus `"name"` (folder name) and `"status"` in `report_ready | no_report | did_not_stop | running | no_answers` (order of precedence: running, no_answers, did_not_stop, report_ready, no_report). A folder whose summary raises is skipped.
  - `ClassRun._report_and_zip`: run the report first, then write the zip (so a finished run's new rows are in it).
  - `Console.make_run_report(name: str) -> None` starting a background job; one at a time across the class report and this one (`409 report_busy` otherwise); `name` must be a folder from `list_runs` (else `404 no_run`); a `running` run → `409 class_running`.
  - `GET /api/runs` → `{"runs": [...], "busy": name | null, "last": {"name", "ok", "error"} | null}`; `POST /api/runs/report {"name": str}` → `{"ok": true}`. AI from Settings now (`"none"` → `--no-ai`).
- [ ] **Step 1: Tests** (`test_runs.py` builds run folders with the core's `Engine` + `RunStorage`, as the core's tests do; use `simple_ars` imports): statuses for stopped+report, stopped without report, did-not-stop, title-only, running (lock held by a child process), stray `console-*.log` and a folder without `state.json` ignored, newest first. App: `/api/runs` lists them; `/api/runs/report` on a did-not-stop run (fake report child that writes `sessions.csv` rows then a PDF, using the existing fake popen pattern) → status becomes report_ready, zip contains the CSV written by the report step; busy → 409 `report_busy`; unknown name or `../x` → 404 `no_run`; running → 409.
- [ ] **Step 2–4:** fail, implement, pass; full console suite.
- [ ] **Step 5: Commit** `Results: list every class, and make the report for any of them, including a class that did not stop`.

### Task 4: Results tab and the start-of-console message

**Files:**
- Create: `console/src/simple_ars_console/static/js/results.js`
- Modify: `console/src/simple_ars_console/static/index.html` / `console.js` (tab), `classarea.js` (lost message: **Go to Results** / 「前往結果」 replaces OK and switches tab; it still dismisses the one-time message), i18n files, `console/tools/ui_check.py`
- Test: ui_check, `console/tests/test_i18n.py`

- [ ] **Step 1:** The tab per the spec's sketch and Global Constraints strings: header text "Your classes, newest first. Each class has its own folder with the answers (CSV files) and the report." / 「你上過的課，最新的在最上面。每堂課有自己的資料夾，裡面有作答資料（CSV 檔）和報告。」; one row per run: local date and time, title, "N questions answered" / 「N 題有作答」, status, buttons by status; polling `/api/runs` while a job runs; error text under the row.
- [ ] **Step 2:** ui_check: with runs prepared in the scratch data folder (stopped with report, did-not-stop, title-only), the tab shows three rows with the right statuses; Make report on the did-not-stop row turns it to Report ready (fake or `--no-ai` report); the lost message's Go to Results opens the tab. Screenshots en and zh-TW to the scratchpad.
- [ ] **Step 3:** tests and ui_check pass. **Commit** `Results tab: past classes with Open report, Open folder and Make report; the message about a lost class points there`.

### Task 5: Docs and screenshots

**Files:**
- Modify: `console/docs/quick-start.md`, `quick-start.zh-TW.md`, `site/console.html`, `site/console-quick-start.html`, their `site/zh-tw/` versions, `console/docs/decisions.md` (next C number), `console/CHANGELOG.md` (Unreleased), `console/tools/site_screens.py` (a Results screenshot) and `site/img/*/console-results.png` if the tool runs offline
- [ ] **Step 1:** Quick starts and site pages: the Results tab (where past classes are; making a report, also for a class that did not stop); the editor's new options and the AI check box. Plain what/how.
- [ ] **Step 2:** decisions entry (Results tab, report-then-zip, renamed keys mapping). CHANGELOG lines.
- [ ] **Step 3:** `uv run --directory console pytest -q` passes (test_separation included). **Commit** `Console docs: the Results tab and the new question options`.
