# simple-ars-console Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local web console in `console/` that lets a teacher keep question sets, write them with AI, and run a
simple-ars class with one button, in English and Traditional Chinese, on Windows and macOS, started from an
unzipped folder.

**Architecture:** An independent Python project in `console/` (own `pyproject.toml`, `uv.lock`, `.venv`) with a
path dependency on the core. A FastAPI app on `127.0.0.1:8300` serves one static page and a JSON API; it stores
sets as YAML folders in a per-user data folder, checks them with the core's own loader, and runs the engine as a
child process (`python -m simple_ars …`), reading its machine-readable start line. Three small core additions
come first, as separate commits written for any launcher.

**Tech Stack:** Python 3.12, FastAPI + uvicorn, httpx, pyyaml (all already core dependencies), plain
HTML/CSS/ES modules (no build step, no CDNs), pytest, Playwright (tools only, via `uv run --with playwright`).

**Spec:** `console/docs/design.md` (read it first; this plan argues from it).

## Global Constraints

- Branch `console` in the worktree `/Users/samson/caGit/simple-ars-wt/console`. Never merge to `main`; never push.
- Nothing outside `console/` imports, mentions or depends on `console/`, except the core `tools/release.py`
  filter (Task 4). The core `pyproject.toml` and `uv.lock` never change because of the console.
- Core additions (Tasks 1–3) are separate commits that never touch `console/` and never name the console.
- Console code, docs, comments and commit messages never mention any earlier experimental panel or the tool that
  built it; copy no code from `docs/muse-space/reference/`. Never edit anything under `docs/muse-space/`.
- UI text: English and Traditional Chinese (Taiwan) only; never Simplified Chinese. User text rendered with
  `textContent` only. No CDNs, no front-end build step, no icons or emoji.
- Console port `8300` (`--port` to change), bind `127.0.0.1` only.
- Every setting (UI language included) is stored in `<data>/settings.json` through the API; the page uses no
  browser storage at all (no localStorage, sessionStorage, IndexedDB or cookies).
- Data folder: `%APPDATA%\simple-ars-console` (Windows), `~/Library/Application Support/simple-ars-console`
  (macOS), `~/.local/share/simple-ars-console` (Linux); `--data-dir` overrides.
- Backups: newest 20 per set. Proposal attachments: up to 4 pictures/PDFs. Link gate: up to 3 attempts.
- Console version in `console/pyproject.toml`: `1.0.0.dev0` on the branch; first release 1.0.0.
- Commit after every task with a plain-words subject (it becomes a changelog line), ending with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. `git add` files by name, never `-a`.
- Console tests: `uv run --directory console pytest`. Core tests: `uv run pytest` (root). Both must pass at
  every commit.

## Review Focus

1. A web page in the teacher's browser sends requests to `http://127.0.0.1:8300` (cross-site POST or DNS
   rebinding): every API request without the right `Host` and the `X-Console: 1` header is refused (Task 12).
2. An imported zip with `../` paths, absolute paths, symlinks, a huge file or a non-PNG/JPEG picture: refused with
   a plain message, nothing written outside the new set folder (Task 7).
3. The start file double-clicked twice, or the console started while one is running: the second start opens the
   browser on the running console and exits (Task 14).
4. Set names in Chinese, with spaces, slashes or only punctuation, and two sets with the same name: each gets a
   safe, unique folder name; the title is kept as typed (Task 6).
5. The engine exits during a class, or all 3 link-gate attempts fail: the console shows the error, unlocks the
   set, and no engine or `cloudflared` process is left running (Task 10).

---

### Task 0: Ground rules and an empty console project

**Files:**
- Modify: `CLAUDE.md` (new section after "Website", before "Contributors")
- Create: `console/pyproject.toml`, `console/uv.lock` (generated), `console/.gitignore`, `console/README.md`,
  `console/src/simple_ars_console/__init__.py`, `console/src/simple_ars_console/__main__.py`,
  `console/tests/test_separation.py`, `console/docs/decisions.md`

**Interfaces:**
- Produces: package `simple_ars_console` with `__version__: str` (from package metadata, `"unknown"` fallback),
  `MIN_CORE_VERSION = "1.6.0"`; script `simple-ars-console = "simple_ars_console.__main__:main"`.

- [ ] **Step 1: Add the CLAUDE.md section** `## simple-ars-console (sub-project in console/)` with the rules from
  design §3 (all bullets), the commands `uv run --project console simple-ars-console` and
  `uv run --directory console pytest`, and one line: "Its design, plan and decisions are in `console/docs/`."
  Create `console/.gitignore` with `.venv/` and `dist/` (the root `.gitignore` is not touched).
- [ ] **Step 2: Write `console/pyproject.toml`**: name `simple-ars-console`, version `1.0.0.dev0`,
  `requires-python = ">=3.12"`, dependencies `simple-ars`, `fastapi>=0.115`, `uvicorn[standard]>=0.30`,
  `httpx>=0.27`, `pyyaml>=6.0`; `[tool.uv.sources] simple-ars = { path = "..", editable = true }`; dev group
  `pytest>=8`; hatchling with `packages = ["src/simple_ars_console"]`; pytest `testpaths = ["tests"]`.
- [ ] **Step 3: Write the separation test** `console/tests/test_separation.py`:

```python
def test_nothing_outside_console_mentions_it():
    # git grep -l -E 'console/|simple-ars-console|simple_ars_console' -- . ':(exclude)console'
    assert set(mentions) <= {"tools/release.py", "tests/test_release.py", "CLAUDE.md"}

@pytest.mark.slow
def test_core_works_without_console(tmp_path):
    # git archive HEAD | tar -x into tmp_path, rm -r console, then:
    # `uv sync --locked` (core lock still matches) and `uv run pytest -q -x tests/test_questions.py` pass
```

  (The bare word "console" is used in the core for other things, e.g. `grouping.console`; search only the
  folder and package names.)
- [ ] **Step 4:** `__main__.main()` prints `simple-ars-console <version>` for `--version`; run
  `uv lock --project console` then `uv run --directory console pytest` → PASS; `uv run pytest -q` (root) → PASS;
  `git diff main -- pyproject.toml uv.lock` → empty.
- [ ] **Step 5:** `console/docs/decisions.md`: table like the core's, with C1 "Set editor is part of the console;
  the core's Q15 is unchanged", C2 "Sets stored as YAML folders; comments not kept after editing", C3 "Closing
  the console stops a running class", C4 "Never updates itself", C5 "Own project, own lock file".
- [ ] **Step 6: Commit** `simple-ars-console: an empty project in console/ and the rules that keep it separate from simple-ars`

---

### Task 1: Core A — machine-readable start line

**Files:** Modify `src/simple_ars/__main__.py` (ready block ~line 514 and tunnel change ~line 485),
`docs/for-ai-agents.md`, `docs/decisions.md` (new Q48), `README.md` (one line, if it lists printed lines);
Test: `tests/test_cli.py`

**Interfaces:**
- Produces: on ready the engine prints one line `READY_JSON {json}` with keys `version`, `port`,
  `presenter_url` (local, with key), `presenter_remote_url` (or null), `audience_url` (or null), `public_url`
  (or null), `run_dir` (absolute); when a Quick Tunnel address changes it prints the same line again with
  `"changed": true`. No join code in it. Function `ready_info(engine, args, run_dir) -> dict` in `__main__.py`.

- [ ] **Step 1:** test `test_ready_info_fields` builds an engine like the existing CLI tests and asserts
  `set(ready_info(...)) == {"version","port","presenter_url","presenter_remote_url","audience_url","public_url","run_dir"}`,
  `"key=" in info["presenter_url"]`, `Path(info["run_dir"]).is_absolute()`.
- [ ] **Step 2:** run `uv run pytest tests/test_cli.py -k ready_info` → FAIL.
- [ ] **Step 3:** implement; print `f"READY_JSON {json.dumps(info)}"` right after the human `ready` block, flushed.
- [ ] **Step 4:** document in `docs/for-ai-agents.md` (new section "Start information"), Q48 in
  `docs/decisions.md` (for launchers: read `READY_JSON`, not the human lines). Run `uv run pytest` → PASS.
- [ ] **Step 5: Commit** `simple-ars prints a READY_JSON line with its addresses when it is ready, for launchers and scripts`

### Task 2: Core B — clean stop from another program on every platform

**Files:** Modify `src/simple_ars/__main__.py:240-245`, `docs/for-ai-agents.md`, `docs/decisions.md` (Q49);
Test: `tests/test_cli.py`

**Interfaces:**
- Produces: the engine treats `SIGTERM`, `SIGHUP` (POSIX) and `SIGBREAK` (Windows; also what Windows delivers
  when its console window closes) like Ctrl-C: results written. Helper `stop_signals() -> list[signal.Signals]`.
  Launchers on Windows start it with `CREATE_NEW_PROCESS_GROUP` and stop it with `CTRL_BREAK_EVENT`; on POSIX
  `start_new_session=True` and `SIGINT`.

- [ ] **Step 1:** tests: `test_stop_signals_posix` (`SIGTERM` and `SIGHUP` in list on non-Windows);
  `test_stop_signals_windows` (monkeypatch `sys.platform="win32"` and a fake `signal.SIGBREAK` → included).
  And `test_sighup_writes_results`: start the engine with `--no-tunnel --no-browser --new-session` on a free port
  in a subprocess with `start_new_session=True`, wait for `READY_JSON`, send `SIGHUP`, wait ≤20 s, assert
  `sessions.csv` exists in `run_dir` (skip on Windows).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** register `on_term` for each of `stop_signals()`.
- [ ] **Step 4:** document the stop recipe per OS in `docs/for-ai-agents.md`; Q49. `uv run pytest` → PASS.
- [ ] **Step 5: Commit** `simple-ars saves its results when another program stops it, also on Windows (Ctrl-Break) and when its terminal window closes`

### Task 3: Core C — `--ai none`

**Files:** Modify `src/simple_ars/__main__.py` (`--ai` choices, runner setup ~line 380), `src/simple_ars/state.py`
(`names_unchecked`, `show_unchecked_names`), `README.md` (options), `docs/for-ai-agents.md`, `docs/decisions.md`
(Q50), `docs/user-manual.md` (one line where `--ai` is listed, if it is); Test: `tests/test_cli.py`,
`tests/test_state.py`

**Interfaces:**
- Produces: `--ai none`: no runner, no AI check, no grouping loop, `engine.ai_off = True` and
  `engine.ai_available = False`; `names_unchecked` is False and names show as typed with no warning (like
  `name_check: false`); no answer sorting; after Ctrl-C the report offer has no AI summary. `--ai-model` with
  `none` is an argument error.

- [ ] **Step 1:** tests: `test_ai_none_parses`; `test_ai_none_rejects_ai_model`; in `test_state.py`
  `test_ai_off_names_not_unchecked` (named file with `name_check: true`, `ai_off=True` → `names_unchecked is False`
  and `show_unchecked_names is True`); `test_ai_off_no_sort` (stopped text question with `sort_answers` →
  no sort started).
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** docs + Q50; `uv run pytest` → PASS.
- [ ] **Step 5: Commit** `New --ai none: run without any AI (raw word clouds, names as typed, no sorting, no AI calls)`

### Task 4: Core release script leaves out console-only commits

**Files:** Modify `tools/release.py:108` (commit list), Test: `tests/test_release.py`

**Interfaces:** `commits_since(start)` lists only commits that touch something outside `console/`
(`git log … -- . ':(exclude)console'`).

- [ ] **Step 1:** test `test_commit_list_skips_console_only_commits` with a temp git repo: one commit touching
  `console/x`, one touching `src/y`, one touching both → list has the second and third.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** `uv run pytest tests/test_release.py` PASS.
- [ ] **Step 5: Commit** `Release script: the simple-ars changelog leaves out commits that only change console/`

---

### Task 5: Data folder and settings

**Files:** Create `console/src/simple_ars_console/paths.py`, `settings.py`; Test `console/tests/test_paths.py`

**Interfaces:**
- Produces: `data_dir(override: str | None = None, platform: str = sys.platform, env=os.environ, home=Path.home()) -> Path`
  (creates it; subfolders `sets backups runs exports bin`); `class Settings` (dataclass: `ui_language: str | None`,
  `ai: str | None` (chosen AI or None = auto), `tunnel: "quick"|"public_url"|"none"`, `public_url: str`,
  `update_check: bool = True`) with `Settings.load(dir) -> Settings` and `save(dir)` (atomic write of
  `settings.json`); `read_env(dir) -> dict[str,str]` / `write_env(dir, values)` for `<data>/.env`
  (`SIMPLE_ARS_AI_*` keys only; file mode 0600 on POSIX); `log(dir, msg)` appends to `console.log` with
  `mask(text)` (presenter `key=…` and `code=…` values replaced by `***`).
- [ ] **Steps:** tests `test_data_dir_windows` (`APPDATA=C:\Users\陳\AppData\Roaming` → `…\simple-ars-console`),
  `test_data_dir_macos`, `test_data_dir_linux`, `test_data_dir_override`, `test_settings_roundtrip`,
  `test_settings_bad_json_gives_defaults`, `test_env_only_ai_keys`, `test_mask_hides_key_and_code`; FAIL →
  implement → PASS → commit `Console: per-user data folder, settings and a log without secrets`.

### Task 6: Set store

**Files:** Create `console/src/simple_ars_console/sets.py`; Test `console/tests/test_sets.py`

**Interfaces:**
- Consumes: `data_dir` (Task 5); core `simple_ars.questions.parse_questions`, `QuestionFileError`,
  `simple_ars.pictures.PictureStore`.
- Produces:
  - `slugify(title: str, taken: set[str]) -> str`: ASCII letters/digits/`-`, lower case, max 40 chars; non-ASCII
    titles become `set`; collision → `-2`, `-3`…
  - `class SetStore(root: Path)` with `list() -> list[SetSummary]` (`stem, title, questions, language, audience,
    modified`), `get(stem) -> dict` (the YAML as a dict, key order kept), `create(title: str, language: str) -> str`,
    `save(stem, data: dict) -> CheckResult` (backup first, then write YAML), `duplicate(stem) -> str`,
    `delete(stem)` (moves the folder to `backups/<stem>/deleted-<ts>/`), `add_picture(stem, name, raw: bytes) -> str`
    (returns the relative path `figures/<stem>/<safe name>`), `check(stem) -> CheckResult`, `yaml_path(stem) -> Path`,
    `lock(stem)/unlock(stem)/locked(stem) -> bool` (in memory; `save`, `delete`, `add_picture` raise
    `SetLocked` while locked).
  - `CheckResult` dataclass: `ok: bool, errors: list[str], warnings: list[str], pictures: str | None`.
  - `check_text(text: str, base_dir: Path) -> CheckResult`: `parse_questions`, then `PictureStore.load` and
    `.summary` — the same steps as the engine's `--check` (`__main__.py:146-170`).
  - YAML written with `yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000)`; `code` always
    written as a quoted string.
  - `has_comments(text) -> bool` (any line whose first non-space char is `#`, or ` #` outside quotes).
- [ ] **Steps:** tests `test_slugify_chinese_title` (`"期中複習"` → `"set"`, again → `"set-2"`),
  `test_slugify_punctuation_and_slashes` (`"a/b\\c?.."` → `"a-b-c"`), `test_create_get_save_roundtrip`
  (unknown key `future_key: 1` survives), `test_save_writes_backup_and_keeps_20`, `test_save_invalid_still_saves_and_reports`
  (an invalid set is saved, `ok False` with the core's error text), `test_check_matches_engine_check` (for
  `questions/sample-pictures.yaml` copied with its figures: `ok` and the same `pictures` line as
  `simple-ars --check`), `test_locked_set_refuses_changes`, `test_delete_keeps_a_copy`,
  `test_add_picture_rejects_non_png_jpeg`; FAIL → implement → PASS → commit
  `Console: question sets stored as simple-ars files, checked with simple-ars's own rules, with backups`.

### Task 7: Import and export

**Files:** Create `console/src/simple_ars_console/bundle.py`; Test `console/tests/test_bundle.py`

**Interfaces:**
- Consumes: `SetStore` (Task 6).
- Produces: `import_file(store, filename: str, raw: bytes) -> ImportResult` (`stem, check: CheckResult,
  had_comments: bool`); accepts `.yaml`/`.yml` (pictures referenced but missing → imported, check shows the
  error) and `.zip` in the upstream layout (root `<stem>.yaml` + `figures/<stem>/…` + `logos/…`; also accept one
  top folder wrapping that). `export_set(store, stem) -> tuple[str, bytes]` returns `("<stem>.yaml", yaml)` when no
  pictures or logo, else `("<stem>.zip", zip)` in the upstream layout. Limits: zip ≤ 100 MB, ≤ 500 entries, each
  picture ≤ 20 MB; refuse absolute paths, `..`, symlinks, backslashes, entries outside `<stem>.yaml`,
  `figures/`, `logos/`.
- [ ] **Steps:** tests `test_import_yaml`, `test_import_yaml_with_comments_flags_it`, `test_import_zip_upstream_layout`,
  `test_import_zip_with_top_folder`, `test_zip_slip_refused` (`../evil.png`, `/abs.png`, `figures\\x.png`),
  `test_zip_symlink_refused`, `test_zip_too_many_entries_refused`, `test_export_plain_yaml`,
  `test_export_zip_roundtrip` (export → import → same YAML dict and same picture bytes),
  `test_export_zip_runs_in_engine` (unzip into tmp, `simple_ars` `--check` → exit 0); FAIL → implement → PASS →
  commit `Console: import and export question sets as YAML, or as a zip when they have pictures`.

### Task 8: AI detection

**Files:** Create `console/src/simple_ars_console/aidetect.py`; Test `console/tests/test_aidetect.py`

**Interfaces:**
- Consumes: core `simple_ars.grouping.ClaudeRunner`, `check_available`; `simple_ars.antigravity.AgyRunner`,
  `tools_locked`; `simple_ars.apirunners.make_api_runner`, `ApiSettings`; `read_env` (Task 5).
- Produces: `async detect(env: dict[str,str], which=shutil.which, makers=DEFAULT_MAKERS) -> AiStatus`, where
  `AiStatus` = `chosen: "claude"|"antigravity"|"openai"|"anthropic"|"none"`, `available: list[str]`,
  `details: dict[str, str]` (why each failed, short). Order: claude → antigravity → api (`anthropic` when the
  base URL is empty or anthropic.com, else `openai`) → none. `engine_args(status) -> list[str]`
  (`["--ai", chosen]`, plus nothing else). `pick(status, wanted: str | None) -> str` (the user's choice if
  available, else `chosen`). Claude lookup also tries `%USERPROFILE%\.local\bin\claude.exe`,
  `%APPDATA%\npm\claude.cmd`, `~/.local/bin/claude`, `~/.claude/local/claude` when not on PATH.
- [ ] **Steps:** tests with fake makers: `test_claude_first_when_it_works`, `test_falls_back_to_agy`,
  `test_agy_needs_tool_lock`, `test_api_from_env`, `test_none_when_nothing_works`, `test_pick_respects_choice`,
  `test_pick_ignores_unavailable_choice`, `test_claude_found_outside_path`; FAIL → implement → PASS → commit
  `Console: finds the AI to use by itself, Claude Code first, and works without any AI`.

### Task 9: AI proposals

**Files:** Create `console/src/simple_ars_console/aiq.py`, `console/src/simple_ars_console/prompts/proposal.md`;
Test `console/tests/test_aiq.py`

**Interfaces:**
- Consumes: `check_text`, `SetStore` (Task 6); `AiStatus` (Task 8); rules file
  `<repo>/.claude/skills/make-ars-questions/rules.md` (found relative to the installed core:
  `Path(simple_ars.__file__).parents[2] / ".claude/skills/make-ars-questions/rules.md"`).
- Produces: `class Proposals(store, call_ai)` with `start(mode: "create"|"modify", prompt: str, target: str | None,
  attachments: list[Attachment]) -> None` (one at a time; refuses while one is running), `revise(prompt,
  attachments)`, `status() -> dict` (`state: idle|working|ready|error`, `round`, `mode`, `target`, `summary`,
  `set` (dict), `check` (CheckResult), `error`), `accept() -> str` (creates the set or saves over the target,
  with backup; returns stem), `discard()`. `Attachment(name, mime, raw)`; mimes `image/png`, `image/jpeg`,
  `application/pdf`; max 4, each ≤ 20 MB. The AI answers JSON `{summary, proposal_yaml, embed: [{path,
  attachment}]}`; `check_text` errors are sent back for up to 2 retries before showing an error.
  `call_ai` for Claude Code: `claude -p --model sonnet --tools "" --input-format stream-json --output-format json
  --json-schema <schema>` from a fresh temp dir, attachments as base64 image/document content blocks in the
  stream-json user message, 420 s timeout (verify these flags against `claude --help` first; adjust and note it in
  the code if they differ). Other AIs: text-only through the core runner's API (attachments refused with
  `attachments_need_claude`). `none`: `start` raises `NoAi`.
- [ ] **Steps:** tests with a fake `call_ai`: `test_create_proposal_then_accept`, `test_modify_keeps_target_and_backs_up`,
  `test_revise_increments_round`, `test_invalid_yaml_retried_twice_then_error`, `test_embed_attachment_as_picture`
  (embedded picture saved under `figures/<stem>/` on accept only), `test_discard_changes_nothing`,
  `test_attachments_refused_without_claude`, `test_no_ai_raises`, `test_rules_file_found`; FAIL → implement →
  PASS; one live check script `console/tools/ai_live_check.py` (real `claude -p`, run outside the sandbox) →
  commit `Console: write or change a question set with AI, as a proposal to accept or reject`.

### Task 10: Running a class

**Files:** Create `console/src/simple_ars_console/classrun.py`; Test `console/tests/test_classrun.py`

**Interfaces:**
- Consumes: `SetStore.lock/unlock/yaml_path` (Task 6); `engine_args` (Task 8); `Settings` (Task 5); core
  `READY_JSON` (Task 1), stop signals (Task 2), `--ai none` (Task 3); `cloudflared_dir()` (Task 11).
- Produces: `class ClassRun(data: Path, store, popen=subprocess.Popen, http=httpx.Client)` with
  `start(stem, ai_args: list[str], tunnel: Settings) -> None` (one class at a time; locks the set; runs
  `[sys.executable, "-m", "simple_ars", yaml, "--port", free_port, "--new-session", "--runs-dir", data/runs,
  "--no-browser", "--no-update-check", *ai_args, *tunnel_args]` with env `PYTHONUNBUFFERED=1`,
  `PYTHONIOENCODING=utf-8`, PATH plus `data/bin`; Windows `creationflags=CREATE_NEW_PROCESS_GROUP`, POSIX
  `start_new_session=True`; a reader thread drains stdout+stderr to `data/runs/console-<ts>.log` (masked) and
  parses `READY_JSON`), `status() -> dict` (`state: idle|starting|checking|running|stopping|finished|error`,
  `set`, `attempt`, `presenter_url`, `presenter_remote_url`, `audience_url`, `ai`, `started_at`, `error`,
  `gate` (`ok|no_post|none`), `results` (run dir, report path, zip path)), `stop() -> None` (Windows
  `CTRL_BREAK_EVENT`, POSIX `SIGINT`; wait ≤ 45 s, then kill; then report and zip), `shutdown()` (stop without
  the report; records `report_pending` in `data/class.json`), `recover() -> dict | None` (at console start: a live
  engine from `data/class.json` → offer reconnect/stop; a `report_pending` run → offer to make the report).
  `link_gate(base: str, budget_s: float = 75, http) -> "ok"|"no_post"|"none"`: repeat `GET /api/healthz` and
  `POST /api/echo` with a fresh `secrets.token_urlsafe(16)` nonce until both pass or the budget ends. Up to 3
  attempts (each a fresh engine); links in `status()` only after `ok`. `--no-tunnel` skips the gate (local
  address). Report: `[sys.executable, "-m", "simple_ars.report", run_dir, *("--no-ai" if ai == "none" else
  ["--ai", ai])]`; results zip `results_<run>.zip` with the run's `*.csv` only. `data/class.json` holds pid,
  port, set, run_dir, presenter_url (private data folder; never in logs).
- [ ] **Steps:** tests with a fake engine script (prints `READY_JSON`, serves healthz/echo on the port, writes
  `sessions.csv` on SIGINT/CTRL_BREAK): `test_start_reads_ready_json_and_gates`, `test_set_locked_while_running`,
  `test_gate_no_post_retries_then_errors` (3 attempts, status `error`, gate `no_post`, set unlocked, no live
  child), `test_engine_dies_midclass` (status `error`, set unlocked), `test_stop_saves_results_report_and_zip`
  (zip has only CSVs, never `state.json`), `test_shutdown_marks_report_pending_and_recover_offers_it`,
  `test_recover_finds_live_engine`, `test_one_class_at_a_time`, `test_ai_none_uses_no_ai_report`; plus
  `test_real_engine_no_tunnel` (real core, `--no-tunnel`, start → stop → `sessions.csv` exists; mark `slow`);
  FAIL → implement → PASS → commit `Console: start a class with one button, check the link before showing it,
  and save the results and report when it stops`.

### Task 11: cloudflared

**Files:** Create `console/src/simple_ars_console/cloudflared.py`; Test `console/tests/test_cloudflared.py`

**Interfaces:**
- Produces: `find(data: Path, which=shutil.which) -> Path | None` (PATH, then `data/bin`); `download_url(platform,
  machine) -> str` (Cloudflare's GitHub release `latest/download/` asset: `cloudflared-windows-amd64.exe`,
  `cloudflared-darwin-arm64.tgz` / `-amd64.tgz`, `cloudflared-linux-amd64`/`-arm64`); `download(data, progress)
  -> Path` (to `data/bin/cloudflared[.exe]`, extracts the tgz, `chmod +x`, then runs `--version` and fails if it
  doesn't); `cloudflared_dir(data) -> Path | None` (for PATH). `manual_hint(platform) -> str`.
- [ ] **Steps:** tests `test_find_prefers_path`, `test_find_data_bin`, `test_download_url_each_platform`,
  `test_download_extracts_tgz_and_checks_version` (fake HTTP + fake binary), `test_download_failure_gives_hint`;
  FAIL → implement → PASS → commit `Console: downloads Cloudflare's cloudflared by itself when it is missing`.

### Task 12: Console web API

**Files:** Create `console/src/simple_ars_console/app.py`; Test `console/tests/test_app.py`

**Interfaces:**
- Consumes: Tasks 5–11.
- Produces: `create_app(data: Path, *, detect=aidetect.detect, classrun=None, proposals=None) -> FastAPI`.
  Every `/api/*` request must have `Host` `127.0.0.1:<port>` or `localhost:<port>`; every POST must have
  `X-Console: 1` and `Content-Type: application/json`; otherwise 403. No CORS headers. Uploads as base64 in JSON
  (body ≤ 120 MB). Routes (JSON): `GET /api/healthz` (`ok`, `version`, `core_version`, `core_ok`),
  `GET /api/state` (sets, class status, AI status, proposal status, settings, update notice, recovery offer),
  `POST /api/sets/create|save|duplicate|delete|check|picture`, `POST /api/import`, `GET /api/export/{stem}`
  (download), `POST /api/export/save` (to `data/exports/`), `POST /api/class/start|stop|reconnect`,
  `POST /api/report/make`, `POST /api/open` (`what: results|report|exports|data`; opens with `os.startfile` /
  `open` / `xdg-open`; only paths inside the data folder), `POST /api/ai/check|propose|revise|accept|discard`,
  `POST /api/settings`, `POST /api/cloudflared/download`, `GET /core/tokens.css` (the `:root { … }` block of the
  core's `static/app.css`, read at start), static files at `/`. Errors: `{"error": code, "detail": text}` with a
  stable `code` the page translates.
- [ ] **Steps:** tests `test_post_without_header_refused`, `test_bad_host_refused` (DNS rebinding:
  `Host: evil.example:8300`), `test_cross_site_form_post_refused` (`Content-Type: application/x-www-form-urlencoded`),
  `test_tokens_css_is_root_block_only`, `test_open_refuses_paths_outside_data`, `test_state_shape`,
  `test_set_crud_through_api`, `test_import_export_through_api`, `test_class_start_stop_with_fake_engine`,
  `test_core_version_too_old_reported` (monkeypatched core version `1.5.0` → `core_ok False`); FAIL → implement →
  PASS → commit `Console: the local web API, reachable only from this computer`.

### Task 13: The console page in two languages

**Files:** Create `console/src/simple_ars_console/static/index.html`, `console.css`, `console.js`,
`i18n/en.json`, `i18n/zh-TW.json`; `console/tools/ui_check.py` (Playwright); Test `console/tests/test_i18n.py`

**Interfaces:**
- Consumes: the API of Task 12 (send `X-Console: 1` on every POST).
- Produces: one page, three areas — **Sets** (list; editor for every key the core supports: title, subtitle,
  code, language, audience, name check, math, theme colors/font/logo, questions: type, title, subtitle, options
  with pictures, answer, hide results, sort answers, time limit / quick-fire; keys the editor doesn't know shown
  read-only as "set in the file"; check result shown live; import (with the "comments are not kept" note when
  the file had comments), export, save export, duplicate, delete),
  **AI** (status and choice, Check again, "How to add an AI" help panel (Claude Code, Antigravity, API key;
  links to official install pages); prompt, mode create/modify + target, attachments, proposal preview of
  every question, revise, accept, reject; with no AI: the note from design §6.2), **Class** (start, progress
  with attempt, Open presenter page, presenter/audience links with Copy, AI in use, elapsed time, stop, results
  with Open folder / Open report; recovery offer; cloudflared download). Header: language menu (English /
  中文, meaning Traditional Chinese (繁體中文, code `zh-TW`); saved only via `POST /api/settings` `ui_language` into `settings.json`; while `ui_language` is
  null: any `zh*` browser language → 中文, else English), update notice, settings (tunnel: Quick Tunnel / own address / same Wi-Fi only; AI API settings
  form writing `.env`). `<html lang>` follows the choice. Polls `GET /api/state` every 1 s while a class or
  proposal is busy, else every 5 s, and not while hidden. Look: `/core/tokens.css` variables, light, plain.
- [ ] **Steps:** `test_i18n.py`: `test_same_keys_in_both_languages`, `test_no_simplified_chinese` (a list of
  common Simplified-only characters, e.g. `们 这 说 题 设 开 关 图 选 项 语 时 间 数 学`, absent from
  `zh-TW.json`), `test_every_key_used_in_js_exists` (grep `t("…")` in `console.js`), `test_error_codes_translated`
  (every `error` code from `app.py` has a key), `test_no_browser_storage` (no `localStorage`, `sessionStorage`,
  `indexedDB` or `document.cookie` in `console.js`/`index.html`; the server sets no cookies); FAIL → write page → PASS. `ui_check.py` drives a real console
  (fake AI, `--no-tunnel`) through: switch language, create set, add choice question with picture, check error
  shown in both languages, export, import, start and stop a class, screenshot each area in both languages to
  a scratch folder. Run `uv run --directory console --with playwright python tools/ui_check.py` → all steps OK.
  Commit `Console: the console page, in English and Traditional Chinese with a language menu`.

### Task 14: Start, single instance, update notice, clean exit

**Files:** Modify `console/src/simple_ars_console/__main__.py`; Create `updates.py`; Test
`console/tests/test_main.py`, `test_updates.py`

**Interfaces:**
- Produces: `main(argv)` options `--port 8300`, `--data-dir`, `--no-browser`, `--version`. If
  `GET http://127.0.0.1:<port>/api/healthz` answers as the console: open the browser there and exit 0. Else run
  uvicorn on `127.0.0.1:<port>` (port taken by something else → plain error in both languages, exit 2), open the
  browser once ready, print in both languages "Keep this window open during class; close it to quit." On
  Ctrl-C, SIGTERM, SIGHUP, SIGBREAK / console close: `classrun.shutdown()` then exit. At start: AI detection in
  the background; `recover()`; update check unless off. `updates.latest(fetch) -> str | None` reads GitHub's
  releases list for `samsonchen/simple-ars`, keeps tags `console-vX.Y.Z`, returns the newest; silent on any
  failure; `newer(current, latest)` treats `1.0.0.dev0` as older than `1.0.0`.
- [ ] **Steps:** tests `test_second_start_opens_browser_and_exits`, `test_port_taken_by_other_program`,
  `test_shutdown_called_on_exit_signal`, `test_update_latest_picks_console_tags_only`, `test_update_silent_on_error`,
  `test_dev_version_older`; FAIL → implement → PASS → commit `Console: one console at a time, a notice when a
  newer console exists, and a running class is stopped cleanly when the console closes`.

### Task 15: Start files, quick starts and the release script

**Files:** Create `console/launchers/Start Simple-ARS Console.bat`, `console/launchers/Start Simple-ARS Console.command`,
`console/docs/quick-start.md`, `console/docs/quick-start.zh-TW.md`, `console/tools/release.py`,
`console/CHANGELOG.md` (`## Unreleased`); Test `console/tests/test_release.py`, `test_launchers.py`

**Interfaces:**
- Start files (zip layout of design §6.9: they sit next to `app/`): if `uv` not found (PATH, then
  `%USERPROFILE%\.local\bin\uv.exe` / `~/.local/bin/uv`), install it with Astral's official installer for the
  current user (`powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"` /
  `curl -LsSf https://astral.sh/uv/install.sh | sh`), saying so in both languages; then
  `uv run --project app/console simple-ars-console`. The `.bat` sets `chcp 65001`. The `.command` `cd`s to its
  own folder. Both keep the window open with a message if the console exits with an error.
- Quick starts: design §6.9 list, plain steps, no design reasons; both languages; rendered to HTML for the zip by
  the release script (simple Markdown → HTML: headings, lists, links, code; no new dependency).
- `console/tools/release.py [patch|minor|major] [--dry-run] [--no-ai]`: refuses unless on `main`, clean, and not
  behind GitHub; version from `console/pyproject.toml` (`1.0.0.dev0` → `1.0.0` whatever the part); changelog from
  `git log -- console` since the last `Console release X.Y.Z` commit (AI summary with `claude -p` like the core
  script, full list folded below); `uv lock --project console`; commit `Console release X.Y.Z`; build
  `dist/simple-ars-console-X.Y.Z.zip` (`git archive HEAD` → `app/`, minus `.github`, `site`, `variants`,
  `tests`, `console/tests`; start files and quick starts at the top; `.command` mode 0755 in the zip); push; `gh
  release create console-vX.Y.Z dist/…zip --notes <section>`. `dist/` ignored via `console/.gitignore`.
- [ ] **Steps:** tests `test_dev_version_releases_as_is`, `test_bump_parts`, `test_commit_list_console_only`,
  `test_zip_layout` (top: two start files, two quick-start HTML, `app/`; `app/console/pyproject.toml` and
  `app/pyproject.toml` present; no `tests/`; `.command` executable bit), `test_launchers_use_project_path`
  (both files contain `--project app/console`), `test_no_simplified_in_quick_start_zh`; FAIL → implement → PASS
  → commit `Console: start files for Windows and macOS, quick starts in both languages, and the console release
  script that builds the teacher zip`.

### Task 16: Final checks and docs

**Files:** Create `console/docs/testing.md`; Modify `console/README.md`

- [ ] **Step 1:** `console/README.md`: what it is, the two commands, links to quick starts, design, decisions,
  testing; English only.
- [ ] **Step 2:** `console/docs/testing.md`: automated tests; the live checks (tunnel and real AI, outside the
  sandbox, macOS); a Windows checklist for Samson: unzip, SmartScreen, first-run install, language menu, AI
  detection with and without Claude Code, cloudflared download, start class from a phone, close the console
  window during a class (results saved, report offered at next start), stop, open results; a reminder to set
  `MIN_CORE_VERSION` to the released core version before console 1.0.0.
- [ ] **Step 3:** run all: `uv run pytest` (root) PASS; `uv run --directory console pytest` PASS (including
  `slow`); Muse check: in a scratch folder clone the branch, `python3.12 -m venv venv && ./venv/bin/pip install -e
  ./simple-ars && ./venv/bin/simple-ars --check simple-ars/questions/sample.yaml` → OK;
  `git diff main -- pyproject.toml uv.lock` → empty.
- [ ] **Step 4:** live run outside the sandbox: console → Quick Tunnel class → phone vote → stop → PDF.
- [ ] **Step 5: Commit** `Console: README and the testing checklist, including Windows`.
