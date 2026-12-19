# simple-ars for PowerPoint Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the tested PowerPoint add-in into the official sub-project `powerpoint/`, published with the website, added to PowerPoint by the simple-ars console.

**Architecture:** `powerpoint/site/` (add-in page, manifest, details pages, Windows script) is copied into the GitHub Pages site at `/powerpoint/` by the core's Pages workflow. The add-in page shows the core's `/present?key=…&q=…` in a frame. The console downloads the published manifest and registers it in the Windows registry, or opens the Mac instructions.

**Tech Stack:** plain HTML/CSS/ES (no build), Office.js from Microsoft's CDN, Python 3.12 + pytest (`powerpoint/` own uv project), Playwright for the browser check, PowerShell 5.1 for the Windows script; console: FastAPI, httpx, winreg.

**Spec:** `powerpoint/docs/superpowers/specs/2026-12-19-powerpoint-addin-design.md` (read it first; section numbers below refer to it). Source of the tested behaviour: `/private/tmp/claude-501/s/532284597215/scratchpad/pptx-addin-test/index.html` and `install-addin.ps1` (copy them into the branch at the start of Task 3; the scratch folder can vanish).

## Global Constraints

- Work only on branch `powerpoint-addin` in `/Users/samson/caGit/simple-ars-pptx`. Never push, never merge. Commit each finished task; `git add` files by name.
- Add-in Id `120D805B-FBC6-47AD-A2C9-394B2A3F5971` everywhere (manifest, script, console).
- Published base `https://samsonchen.github.io/simple-ars/powerpoint/`; add-in page `…/powerpoint/addin/index.html`; manifest `…/powerpoint/manifest.xml`.
- Storage keys stay as tested: `localStorage` `simple_ars_presenter_key`, `simple_ars_address`; Office document settings `qid`, `slide`. The key never goes into document settings.
- Presenter key rule (core's): 4 to 200 characters, printable ASCII (33–126), no spaces.
- Nothing outside `powerpoint/` mentions it except: `.github/workflows/pages.yml`, `site/index.html`, `site/zh-tw/index.html`, `tools/release.py`, `tests/test_release.py`, `CLAUDE.md`, `CHANGELOG.md`, and anything under `console/`. Each change outside `powerpoint/` is its own commit.
- Text in `powerpoint/` never contains `console/`, `simple-ars-console`, `simple_ars_console` (console's separation test).
- English or Traditional Chinese (Taiwan) only; UI says 中文, never 繁體中文 in labels; say "audience", never "guest"/"student" (聽眾). No prices. Manuals say what/how, never design reasons. No emoji.
- User text with `textContent` only. No CDN except `https://appsforoffice.microsoft.com/lib/1/hosted/office.js`.
- Supported: Microsoft 365 / Office 2021+ on Windows, current PowerPoint for Mac.
- The Mac console button is never called an install: label "How to add simple-ars to PowerPoint".

## Review Focus

1. A presenter key read from storage must never appear in any input value, message, URL shown, or log; a pasted key shows masked in the key box and is kept only on Save. (Task 3: `addin_check` asserts no element text contains the key and `#pin.value` is empty after load.)
2. A stale address (last class's Quick Tunnel, nothing answering) must show the in-show paste box, not a blank frame, and one paste must serve every slide. (Task 3: `addin_check` points the address at a closed port.)
3. A link pasted with extra text, trailing spaces, a `#fragment`, or `key=` percent-encoded must still split correctly. (Task 3: table test of `takeApartLink` cases.)
4. Windows registrations left by the test script (other path, same Id) and broken values (file missing) must not break Add, Remove or status. (Task 9: console tests with a fake registry holding such values; Task 4 script mirrors the rule.)
5. Two boxes in one deck, going backward through slides, must each send their own question exactly once per arrival. (Task 3: `addin_check` with two boxes forward then back, counting `goto` events in the run's `events.jsonl`.)

---

### Task 1: Sub-project skeleton and separation test

**Files:**
- Create: `powerpoint/pyproject.toml`, `powerpoint/uv.lock`, `powerpoint/README.md`, `powerpoint/CHANGELOG.md`, `powerpoint/docs/decisions.md`, `powerpoint/tests/test_separation.py`, `powerpoint/.gitignore` (if needed)

**Interfaces:**
- Produces: `powerpoint/pyproject.toml` `[project] name = "simple-ars-powerpoint"`, `version = "1.0.0"`, no runtime dependencies, dev group `pytest`; `ALLOWED` set in `test_separation.py` (later core tasks rely on it).

- [ ] **Step 1: Write `tests/test_separation.py`** modelled on `console/tests/test_separation.py`:
  - `test_nothing_outside_mentions_it`: `git grep -l -E "powerpoint/|simple-ars-powerpoint|simple_ars_powerpoint" -- . ":(exclude)powerpoint" ":(exclude)console"` ⊆ `ALLOWED = {".github/workflows/pages.yml", "site/index.html", "site/zh-tw/index.html", "tools/release.py", "tests/test_release.py", "CLAUDE.md", "CHANGELOG.md"}`.
  - `test_no_console_words_inside`: `git grep -l -E "console/|simple-ars-console|simple_ars_console" -- powerpoint` is empty.
  - `test_core_works_without_powerpoint` (`@pytest.mark.slow`): `git archive HEAD`, remove `powerpoint/`, `uv sync --locked` and `uv run pytest -q` pass (skip when offline, as the console does).
- [ ] **Step 2: Run** `uv run --directory powerpoint pytest -q -m "not slow"` → PASS (nothing mentions it yet). Then run the slow one once → PASS.
- [ ] **Step 3: Write README** (what it is in two lines, link to the details page, run tests, `tools/addin_check.py`, `tools/dev_manifest.py`, release, documents list), `CHANGELOG.md` (`## Unreleased` with "First version"), `docs/decisions.md` with P1–P6 from spec §3–§6 (own sub-project; key/address per computer; console adds it, Mac opens instructions; published with the website; same Id as the test; one paste per class with Quick Tunnel; supported versions).
- [ ] **Step 4: Commit** `PowerPoint add-in: own project folder with its rules and separation test`.

### Task 2: Manifest and icons

**Files:**
- Create: `powerpoint/site/manifest.xml`, `powerpoint/site/addin/icon-32.png`, `icon-64.png`, `icon-80.png`, `powerpoint/tools/dev_manifest.py`
- Test: `powerpoint/tests/test_manifest.py`

**Interfaces:**
- Produces: `dev_manifest.py --base URL [--out FILE]` writes the manifest with every `https://samsonchen.github.io/simple-ars/powerpoint/` replaced by `URL` (for testing on real PowerPoint through a tunnel before merging).

- [ ] **Step 1: Write tests**: `test_manifest_parses_and_has_fixed_id` (Id equals the constant), `test_version_matches_pyproject` (`<Version>` == `pyproject` version + `.0`), `test_source_is_published_address` (`SourceLocation` == `…/powerpoint/addin/index.html`), `test_icons_exist` (each `IconUrl`/`HighResolutionIconUrl` maps under `site/` to an existing PNG of the stated size), `test_zh_tw_override` (DisplayName/Description have a `zh-TW` `Override`), `test_dev_manifest_replaces_base`.
- [ ] **Step 2: Run** → FAIL (no files).
- [ ] **Step 3: Write manifest** per spec §6.2 (`ContentApp`, `Presentation` host, `ReadWriteDocument`, 960×540, `AllowSnapshot` true, `DisplayName` "simple-ars"). Icons: simple shapes in the site's accent colour, drawn by a short Pillow script run once (`uv run --with pillow`), not committed.
- [ ] **Step 4: Run** → PASS. **Commit** `PowerPoint add-in: manifest and icons`.

### Task 3: The add-in page and its browser check

**Files:**
- Create: `powerpoint/site/addin/index.html`, `addin.js`, `addin.css`, `powerpoint/tools/addin_check.py`, `powerpoint/tools/office_stub.js`
- Test: `powerpoint/tests/test_site.py` (add-in part)

**Interfaces:**
- Produces (exported from `addin.js` as an ES module for testing, also used by the page): `takeApartLink(text: string) -> {origin: string|null, key: string|null, q: string|null}`, `keyProblem(key: string) -> null|"length"|"characters"|"no_spaces"`, `screenUrl(addr: string, key: string, qid: string) -> string`.
- `office_stub.js`: stands in for Office.js; `window.__office = {view, slideId, settings, goto: []}`, `__office.setView("read"|"edit")`, `__office.setSlide(id)` (changes what `getSelectedDataAsync(SlideRange)` answers), records `goToByIdAsync` calls; `Office.context.platform` and `displayLanguage` settable before load.

- [ ] **Step 1: Write `test_site.py` add-in tests**: `test_addin_page_has_no_log_calls` (no `/log` in `addin/*`), `test_addin_only_loads_office_js` (every `src=`/`href=` with `http` in `addin/*` is the Office.js URL), `test_text_boxes_have_no_autocorrect` (each `input` has `autocapitalize="off" autocorrect="off" spellcheck="false" autocomplete="off"`).
- [ ] **Step 2: Write `addin_check.py`** (Chromium and WebKit): serves `powerpoint/site/` on a local port, routes the Office.js URL to `office_stub.js`, starts `uv run simple-ars questions/sample.yaml --no-tunnel --port <free> --presenter-key test1234` from the repo root in a temp `runs` folder, and checks:
  1. `takeApartLink` table: `"https://x.example/present?key=abc1&q=ai-dividend"`, the same with text before/after, trailing spaces, `#frag`, `key=a%2Bb` → origin `https://x.example`, key `abc1`/`a+b`, q as given; no URL → all null.
  2. Paste into the address box: key box gets the key (type password, value set), address becomes the origin, empty qid filled; storage unchanged until Save.
  3. Save: `localStorage.simple_ars_presenter_key == "test1234"`, document settings have only `qid` and `slide` (no key, no address); key box emptied, placeholder says it is kept; reload → no element's text or input value contains `test1234`.
  4. Two boxes (two pages, slide ids 1 and 2, qids `trucks-who-pays`, `compas-95`), view "read": slide 1 → 2 → 1 → 2: each arrival loads that box's frame, the other's frame is `about:blank`; the run's `events.jsonl` shows `goto` to each question once per arrival, in that order.
  5. Paste box in the show: no address (and, separately, a closed port) → the slide shows the "Paste this class's presenter link" box, no frame; paste `http://127.0.0.1:<run port>/present?key=test1234` into box 1 and press Enter → box 1 shows its question, `localStorage` has the address and key, and box 2 (already loaded) shows its question when its slide comes up, with no paste. Focus stays in the paste box while typing (no takeback).
  6. `platform = "Mac"` and a pasted `http://localhost:…` link → warning shown; `platform = "PC"` → no warning.
  7. Focus moved into the frame → within 600 ms focus is back in the page; ArrowRight → one `goToByIdAsync(Next)`; ArrowLeft → one Previous; R → frame reloaded.
  8. `displayLanguage = "zh-TW"` → Save button text is Traditional Chinese.
  9. No key kept (address kept) → paste box with the address filled in; Use without a key → "No key" message; key typed → kept, screen shown.
  10. "Ask at every slide show" ticked → the first box shows the paste box with the kept address; Enter → that box and an already loaded second box show their screens; view "edit" then "read" again → asks again.
  11. Save with an empty address box keeps the kept address.
  12. `platform = "Mac"`: slide tracking is off (setSlide changes nothing); `visibilitychange` hidden unloads the frame, visible loads it fresh and the run gets one `goto`. `platform = "PC"`: slide tracking as in check 4.
  13. The Question id box's hint names `title` (title page; needs simple-ars 2.1.0).
- [ ] **Step 3: Run** `uv run --directory powerpoint --with playwright python tools/addin_check.py` and the tests → FAIL.
- [ ] **Step 4: Build the page** from the tested `index.html`: same behaviours (spec §3, §6.3), minus `/log` and the on-screen log; short messages under Save; health check before showing the screen (`fetch(addr + "/api/healthz", {mode: "no-cors"})` with a 5 s timeout, then the frame's `load`); localhost warning on Mac; version shown in settings (read from a `<meta name="version">` that Task 6's release script bumps); EN/zh-TW strings in one object in `addin.js`.
- [ ] **Step 5: Run** check and tests → PASS. **Commit** `PowerPoint add-in: the add-in page, with a browser check`.

### Task 4: Windows script

**Files:**
- Create: `powerpoint/site/install-windows.ps1`
- Test: `powerpoint/tests/test_site.py` (script part)

- [ ] **Step 1: Tests**: `test_script_is_ascii`, `test_script_uses_published_manifest` (downloads `…/powerpoint/manifest.xml`), `test_script_matches_by_id` (contains the Id and `WEF\Developer`), `test_script_has_remove`.
- [ ] **Step 2: Write the script** from the tested `install-addin.ps1`: downloads the manifest (`Invoke-WebRequest`), checks the Id, writes `%LOCALAPPDATA%\simple-ars-powerpoint\manifest.xml`; first removes every value under `HKCU:\Software\Microsoft\Office\16.0\WEF\Developer` whose file exists and contains the Id; `-Remove` removes all such values and its own file; values with a missing file are left alone; refuses while `POWERPNT` runs.
- [ ] **Step 3: Run tests** → PASS. If a Windows machine is reachable (the Windows session), run it there; otherwise add it to `docs/testing.md`'s hand checklist. **Commit** `PowerPoint add-in: Windows script to add or remove it without the console`.

### Task 5: Details pages

**Files:**
- Create: `powerpoint/site/index.html`, `powerpoint/site/zh-tw/index.html`, `powerpoint/site/style.css` (small; links `../style.css` / `../../style.css` of the main site for the look), `powerpoint/site/img/` (screenshots, Task 10)
- Test: `powerpoint/tests/test_site.py` (pages part)

- [ ] **Step 1: Tests**: `test_pages_link_each_other`, `test_pages_link_manifest_and_script`, `test_pages_have_mac_anchor` (`id="mac"` in both), `test_pages_lang` (`lang="en"` / `lang="zh-Hant-TW"` as the main site uses), `test_zh_page_has_no_simplified` (none of a short list of simplified-only characters: 这 们 发 说 时 个 设 为 动 后 应 页 软 线).
- [ ] **Step 2: Write the pages** per spec §6.5, in the main site's style; back link to the main site; Mac steps with the folder path and Go to Folder; Windows: console (link `../console.html`) or the script (one command); using it; what is kept where; one paste per class with Quick Tunnel and how to avoid it (fixed key + named tunnel or own address); the Presenter Remote link is the one to paste; Redraw; removing; known limits (Mac localhost, Mac drawing, versions).
- [ ] **Step 3: Run tests** → PASS. **Commit** `PowerPoint add-in: details pages in English and Chinese`.

### Task 6: Release script

**Files:**
- Create: `powerpoint/tools/release.py`
- Test: `powerpoint/tests/test_release.py`

**Interfaces:**
- Produces: `release.py [patch|minor|major] [--dry-run] [--yes]`; `bump(version, part) -> str`; `set_version(root, new)` updates `pyproject.toml`, `site/manifest.xml` `<Version>`, `site/addin/index.html` `<meta name="version">`; `changelog_section(new, subjects) -> str`.

- [ ] **Step 1: Tests**: `test_bump`, `test_set_version_updates_three_places` (tmp copy), `test_changelog_section_moves_unreleased`, `test_refuses_off_main` (fake git runner).
- [ ] **Step 2: Implement** following `console/tools/release.py`'s checks (on main, clean, not behind GitHub) but simpler: subjects from `git log --no-merges --format=%s <last "PowerPoint add-in release X.Y.Z">..HEAD -- powerpoint`, plain list (no AI), commit `PowerPoint add-in release X.Y.Z`, tag `powerpoint-vX.Y.Z`, push main and the tag. Usage in the docstring.
- [ ] **Step 3: Run** → PASS. **Commit** `PowerPoint add-in: release script`.

### Task 7: Design and testing docs

**Files:**
- Create: `powerpoint/docs/design.md`, `powerpoint/docs/testing.md`

- [ ] **Step 1: Write `design.md`** from the spec and the built code (files, manifest, page behaviour, storage, slide tracking, keyboard, health check, console's part in one paragraph naming "the simple-ars console", release), and `testing.md` (automated: pytest, `addin_check`; real PowerPoint before merging: `dev_manifest.py --base <tunnel>/` serving `powerpoint/site/`, then the Mac and Windows checklist from the 2026-12-19 tests: insert, paste, Save, play forward/back, two boxes, click into the screen then arrows, Redraw, stale address, a second computer).
- [ ] **Step 2: Run** `uv run --directory powerpoint pytest -q -m "not slow"` → PASS (separation still clean). **Commit** `PowerPoint add-in: design and testing documents`.

### Task 8: Core-side hooks (four separate commits)

**Files:**
- Modify: `.github/workflows/pages.yml`; `tools/release.py:109` and `tests/test_release.py`; `site/index.html`, `site/zh-tw/index.html`; `CLAUDE.md`

- [ ] **Step 1: Pages workflow**: add `"powerpoint/site/**"` to `paths`, and before `upload-pages-artifact` a step `run: cp -R powerpoint/site site/powerpoint`. Check locally: `cp -R powerpoint/site /tmp/x/site/powerpoint` layout gives `site/powerpoint/addin/index.html`. Commit `Website deploy also publishes the PowerPoint add-in's pages`.
- [ ] **Step 2: Core release** leaves out `powerpoint/`: add `":(exclude)powerpoint"` next to the console exclusion; extend the existing test in `tests/test_release.py` that covers the console exclusion. Run `uv run pytest tests/test_release.py -q` → PASS. Commit `Core release notes leave out commits that only touch the PowerPoint add-in`.
- [ ] **Step 3: Main pages**: one line each near the console section, linking `powerpoint/` (EN) and `../powerpoint/` (zh-TW): "Present from PowerPoint: the simple-ars screen inside your slides. <a>simple-ars for PowerPoint</a>" / "在 PowerPoint 裡簡報:把 simple-ars 畫面放進投影片。<a>simple-ars for PowerPoint</a>". Nothing else. Commit `Website: one line about simple-ars for PowerPoint`.
- [ ] **Step 4: CLAUDE.md**: a short "simple-ars for PowerPoint (sub-project in powerpoint/)" section after the console's: same rules, allowed list, commands (`uv run --directory powerpoint pytest`, `addin_check.py`, `release.py`), status. Commit `CLAUDE.md: the PowerPoint add-in sub-project`.
- [ ] **Step 5: Verify** `uv run pytest -q` (core) PASS, `uv run --directory powerpoint pytest -q` PASS (incl. slow), `uv run --directory console pytest -q -m "not slow"` PASS.

### Task 9: Console: PowerPoint section in Settings

**Files:**
- Create: `console/src/simple_ars_console/powerpoint.py`, `console/tests/test_powerpoint.py`
- Modify: `console/src/simple_ars_console/app.py` (routes), `static/js/settings.js` (section), `static/i18n/en.json`, `zh-TW.json`, `console/docs/decisions.md` (C19), `console/docs/design.md`, `console/docs/quick-start.md`, `quick-start.zh-TW.md`, `console/CHANGELOG.md` (Unreleased), `console/tools/ui_check.py` if it walks Settings

**Interfaces:**
- Produces in `powerpoint.py`:
  - `ADDIN_ID`, `MANIFEST_URL = "https://samsonchen.github.io/simple-ars/powerpoint/manifest.xml"`, `HOME_URL = "https://samsonchen.github.io/simple-ars/powerpoint/"`, `REG_PATH = r"Software\Microsoft\Office\16.0\WEF\Developer"`.
  - `class Registry` with `values() -> dict[str, str]`, `set(name: str, value: str)`, `delete(name: str)` (winreg, HKCU); tests pass a dict-backed fake.
  - `manifest_problem(data: bytes) -> str | None` (`"not_xml"`, `"wrong_id"`, `"wrong_source"`).
  - `ours(reg, read=Path.read_bytes) -> list[str]`: value names whose file exists and has `ADDIN_ID`.
  - `status(reg) -> bool`; `add(data_dir: Path, reg, fetch) -> None` (raises `PowerPointError(code)`: `"network"`, plus `manifest_problem` codes; removes `ours()` first, writes `data_dir/"powerpoint"/"manifest.xml"`, sets name = value = that path); `remove(data_dir, reg) -> None`; `powerpoint_running() -> bool` (`tasklist` on Windows).
- Routes: `GET /api/powerpoint` → `{"platform": "windows"|"mac"|"other", "added": bool|null, "running": bool}`; `POST /api/powerpoint/add`, `POST /api/powerpoint/remove` → same shape, or `ApiError(502, "network")` / `ApiError(502, <problem>)`; Windows only (`409 not_windows` elsewhere).

- [ ] **Step 1: Tests** (`test_powerpoint.py`, fake registry and fetch): `test_add_writes_file_and_registers`, `test_add_replaces_old_registrations_of_our_id` (a value pointing at another file with the Id → gone), `test_add_leaves_values_with_missing_files`, `test_add_refuses_bad_manifest` (each problem; nothing written), `test_add_network_error_changes_nothing`, `test_remove_takes_all_of_ours`, `test_status`, API tests through the app's test client with platform patched (`test_api_not_windows_on_mac`).
- [ ] **Step 2: Run** `uv run --directory console pytest tests/test_powerpoint.py -q` → FAIL.
- [ ] **Step 3: Implement** module and routes (httpx GET with 15 s timeout; `fetch` injectable).
- [ ] **Step 4: Settings section** "PowerPoint" after Presenter screen: Windows — status line, **Add simple-ars to PowerPoint** / **Remove from PowerPoint**, restart hint when `running`; Mac — **How to add simple-ars to PowerPoint** link to `HOME_URL + "#mac"` (`zh-tw/#mac` when the console language is zh-TW), opens in a new tab; other — section hidden. One line: the link to paste in a class is the Presenter Remote link on the Class page. Keys in both i18n files (the i18n test checks they match).
- [ ] **Step 5: Docs**: C19 (Samson, 2026-12-19: console adds the PowerPoint add-in on Windows, opens the instructions on Mac; why: macOS lets only a person put files in PowerPoint's folder), design section, quick starts (a short "Present from PowerPoint" part), CHANGELOG Unreleased line.
- [ ] **Step 6: Run** `uv run --directory console pytest -q -m "not slow"` and `uv run --directory console --with playwright python tools/ui_check.py` → PASS. **Commit** `Console: Settings adds simple-ars to PowerPoint on Windows, and shows how on a Mac`.

### Task 10: Real PowerPoint check and screenshots

- [ ] **Step 1:** Serve `powerpoint/site/` locally with a Quick Tunnel (sandbox off), `tools/dev_manifest.py --base <tunnel>/`, install that manifest on the Mac (Samson drags it) and Windows (script with the dev manifest, or the Windows session), and run `docs/testing.md`'s checklist with Samson. Record results in `docs/testing.md`.
- [ ] **Step 2:** Screenshot of a slide with the screen and of the settings box for the details pages (`site/img/en/`, `zh-TW/`), from Samson's PowerPoint or a Playwright page with the stub. Commit `PowerPoint add-in: screenshots for the details pages`.
- [ ] **Step 3:** Final: all test suites and checks pass; branch ready for Samson. Nothing merged or pushed.
