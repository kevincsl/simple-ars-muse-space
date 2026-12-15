# Welcome Card (Language and Sample Sets) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On first start the console asks the interface language and whether to add the sample question sets; it asks the sample question again on later starts while the set list is empty, unless the teacher chose "Don't ask again". The console interface says 中文 instead of 繁體中文.

**Architecture:** A new `samples.py` finds the core's `questions/` folder from the installed `simple_ars` package and adds one language's samples by packing each into an in-memory zip and passing it to the existing `bundle.import_file`. `app.py` exposes a `welcome` block in `GET /api/state` and two routes; a new `static/js/welcome.js` draws the card above the areas.

**Tech Stack:** Python 3.12, FastAPI, PyYAML, pytest; plain ES modules (no build step).

**Spec:** `console/docs/superpowers/specs/2026-12-15-welcome-samples-design.md`

## Global Constraints

- Everything is under `console/`. Nothing in `src/simple_ars/`, `tests/`, `docs/`, `site/` (except `site/console-quick-start.html` and `site/zh-tw/console-quick-start.html`), `tools/` or the root `pyproject.toml` changes.
- Never edit `questions/sample*` or anything under `docs/muse-space/`.
- Interface text: English or Traditional Chinese (Taiwan) only; never Simplified Chinese. Say "audience"/聽眾, never guest/student/來賓/學生.
- Interface label for `zh-TW` is **中文** (and English "Chinese"); the code stays `zh-TW`. The note "中文 means Traditional Chinese (繁體中文)" goes in design/spec docs only, never in the interface or the quick starts.
- No browser `confirm()`/`alert()`, no browser storage; user text with `textContent` only (`el()` already does this).
- No network: samples come only from the local `questions/` folder.
- One commit per task, plain-words subject (it becomes a changelog line); `git add` files by name, never `-a`. Do not push.

## Review Focus

- The samples folder is missing (core installed without the repository): no sample step, no error; `POST /api/samples/add` answers 409 `no_samples`. → Task 1 `test_default_dir_none_without_samples`, Task 2 `test_add_samples_without_folder`.
- A set named like a sample already exists with a different title (stem `sample-party` taken): the sample lands as `sample-party-2` with its pictures still shown. → Task 1 `test_add_renames_when_stem_taken`.
- One sample is broken (e.g. a picture file missing): the others are still added and the broken one is reported, not a crash. → Task 1 `test_add_reports_failed_sample`.
- Double-click on "Add the samples": the second call must not duplicate the sets. → Task 1 `test_add_twice_adds_nothing_new` (title skip).
- The teacher already has sets but never saved a language (an upgrade from 1.1.x): only the language step shows. → Task 2 `test_welcome_flags`.

---

### Task 1: `samples.py`: find and add the samples, plus the `ask_samples` setting

**Files:**
- Create: `console/src/simple_ars_console/samples.py`
- Modify: `console/src/simple_ars_console/settings.py` (`Settings`)
- Test: `console/tests/test_samples.py` (new), `console/tests/test_settings*.py` if settings tests exist there, else in `test_samples.py`

**Interfaces:**
- Consumes: `bundle.import_file(store, filename, raw) -> ImportResult` (raises `ImportRefused`), `sets.picture_values(data)`, `SetStore.list()`.
- Produces:
  - `default_dir() -> Path | None`: `Path(simple_ars.__file__).resolve().parents[2] / "questions"` if it holds at least one `sample*.yaml`, else `None`.
  - `files(folder: Path, language: str) -> list[Path]`: `language == "zh-TW"` → `sample*.zh-TW.yaml`; `"en"` → `sample*.yaml` whose name does not end in `.zh-TW.yaml`; sorted by name; any other language → `ValueError`.
  - `@dataclass SamplesResult: added: list[str]` (stems) `, skipped: list[str]` (titles already in the list) `, failed: list[str]` (file names that could not be imported).
  - `add(store: SetStore, folder: Path, language: str) -> SamplesResult`.
  - `Settings.ask_samples: bool = True` (loaded only when the saved value is a bool, like `update_check`).

- [ ] **Step 1: Write the failing tests** in `test_samples.py`, using a fake samples folder built in `tmp_path` (`sample.yaml`, `sample.zh-TW.yaml`, `sample-pictures.yaml` + `.zh-TW.yaml` with `figures/sample-pictures/a.png` (a real tiny PNG from Pillow), `sample-party.yaml` + `.zh-TW.yaml` with `theme: {logo: logos/sample-party.svg}` / `logos/sample-party.zh-TW.svg`), and one test against the real repo folder:
  - `test_files_by_language`: `[p.name for p in files(d, "en")] == ["sample-party.yaml", "sample-pictures.yaml", "sample.yaml"]`; zh-TW gives the three `.zh-TW.yaml` names.
  - `test_add_english_only`: after `add(store, d, "en")`, `sorted(s.stem for s in store.list()) == ["sample", "sample-party", "sample-pictures"]`, every set's `language` is `en`, `result.skipped == result.failed == []`.
  - `test_add_chinese_uses_plain_stems`: after `add(store, d, "zh-TW")` the stems are the same three (no `-zh-tw` suffix), titles are the Chinese ones.
  - `test_add_copies_pictures_and_logo`: `store.yaml_path("sample-pictures").parent / "figures/sample-pictures/a.png"` exists; zh `sample-party` folder has `logos/sample-party.zh-TW.svg`; `store.check(stem).ok` for every added stem.
  - `test_add_twice_adds_nothing_new`: second `add` gives `added == []` and `skipped` equal to the three titles; `len(store.list()) == 3`.
  - `test_add_renames_when_stem_taken`: create a set titled "Other" in folder `sample-party` first; after `add`, a set `sample-party-2` exists, its YAML says `figures`/`logos` paths that exist on disk, and `store.check("sample-party-2").ok`.
  - `test_add_reports_failed_sample`: delete `figures/sample-pictures/a.png` from the fake folder; `add` returns `failed == ["sample-pictures.yaml"]` and the other two in `added`.
  - `test_default_dir_none_without_samples`: monkeypatch `simple_ars.__file__` to a path in an empty `tmp_path` tree → `default_dir() is None`.
  - `test_real_samples_check_ok`: `d = default_dir()`; `d is not None`; for both languages, `add` into a fresh store gives `failed == []`, `len(added) == len(files(d, lang))`, and every added set checks OK.
  - Settings: `ask_samples` round-trips through `save`/`load`; a non-bool saved value loads as `True`.

- [ ] **Step 2: Run and see them fail**

Run: `uv run --directory console pytest tests/test_samples.py -v`
Expected: FAIL (`ModuleNotFoundError: simple_ars_console.samples`).

- [ ] **Step 3: Implement `samples.py` and `Settings.ask_samples`**

`add`: titles already in `store.list()` are skipped. For each file, read the YAML (`yaml.safe_load`), collect every string from `sets.picture_values(data)` that names an existing file under `folder`, and write a zip in memory: `<base>.yaml` (base = file name without `.zh-TW.yaml`/`.yaml`) at the top, each picture at its own relative path. Pass it to `import_file(store, base + ".zip", raw)`. A missing picture file, an `ImportRefused` or a YAML error puts the file name in `failed` and goes on. No `had_comments` notice is used.

- [ ] **Step 4: Run and see them pass**

Run: `uv run --directory console pytest tests/test_samples.py -v` → all PASS; then `uv run --directory console pytest` → all PASS.

- [ ] **Step 5: Commit**

```bash
git add console/src/simple_ars_console/samples.py console/src/simple_ars_console/settings.py console/tests/test_samples.py
git commit -m "Console: add the sample question sets of one language from the simple-ars folder"
```

### Task 2: API: `welcome` in the state, add and dismiss routes

**Files:**
- Modify: `console/src/simple_ars_console/app.py` (`Console.__init__`, `Console.state`, `create_app`, two routes, body models)
- Test: `console/tests/test_app.py`

**Interfaces:**
- Consumes: Task 1's `samples.default_dir`, `samples.add`, `SamplesResult`, `Settings.ask_samples`.
- Produces:
  - `create_app(..., samples_dir: Path | None | object = <default>)`: default means `samples.default_dir()`; tests pass a folder or `None`. Kept on `Console.samples_dir`; `Console.samples_dismissed = False` (in memory only: "Not now" lasts until the console process ends).
  - `GET /api/state` gains `"welcome": {"ask_language": bool, "ask_samples": bool}`: `ask_language = settings.ui_language is None`; `ask_samples = samples_dir is not None and settings.ask_samples and not samples_dismissed and no sets`.
  - `POST /api/samples/add` body `{"language": "en" | "zh-TW"}` → `200 {"added": [...], "skipped": [...], "failed": [...]}`; `409 no_samples` when `samples_dir` is None. Logs `sets: added N samples (<language>)`.
  - `POST /api/samples/dismiss` body `{"never": StrictBool}` → `never: true` saves `ask_samples = false` in `settings.json` and logs `settings: changed ask_samples=False`; `never: false` sets `samples_dismissed`. Answers `{"ok": true}`.
  - `SettingsBody` does not take `ask_samples` (only the dismiss route changes it).

- [ ] **Step 1: Write the failing tests** (fixture: `create_app(data, detect=no_ai, samples_dir=<fake folder from Task 1's helper, moved to a shared fixture or rebuilt>)`):
  - `test_welcome_flags`: fresh → `{"ask_language": True, "ask_samples": True}`; after `POST /api/settings {"ui_language": "en"}` → `ask_language` False; after creating one set → `ask_samples` False.
  - `test_add_samples_route`: `POST /api/samples/add {"language": "zh-TW"}` → 200, three stems in `added`; state `sets` has 3 entries and `welcome.ask_samples` is False.
  - `test_add_samples_bad_language`: `{"language": "bilingual"}` → 400.
  - `test_add_samples_without_folder`: app with `samples_dir=None` → state `ask_samples` False and add answers 409 with `error == "no_samples"`.
  - `test_dismiss_not_now`: `{"never": false}` → `ask_samples` False in state, `settings.json` has no `ask_samples: false`; a new `create_app` on the same data folder → `ask_samples` True again.
  - `test_dismiss_never`: `{"never": true}` → `settings.json` has `"ask_samples": false`; a new `create_app` on the same folder → `ask_samples` False.
  - Both routes refused without the `X-Console` header (same as other POSTs).

- [ ] **Step 2: Run and see them fail**

Run: `uv run --directory console pytest tests/test_app.py -k "welcome or samples or dismiss" -v` → FAIL.

- [ ] **Step 3: Implement** the routes, `state()` block and `create_app` parameter as above, following the existing route style (`ApiError`, `log`, `con.lock` around settings changes).

- [ ] **Step 4: Run and see them pass**

Run: `uv run --directory console pytest` → all PASS (including `test_separation.py`).

- [ ] **Step 5: Commit**

```bash
git add console/src/simple_ars_console/app.py console/tests/test_app.py
git commit -m "Console: tell the page when to ask the language and the samples question"
```

### Task 3: The welcome card on the page, and 中文 in the interface

**Files:**
- Create: `console/src/simple_ars_console/static/js/welcome.js`
- Modify: `console/src/simple_ars_console/static/console.js` (render the card; language menu label), `static/i18n/en.json`, `static/i18n/zh-TW.json`, `static/console.css` (card style in the existing look)
- Modify: `console/tools/ui_check.py` (new steps; docstring)
- Test: `console/tests/test_i18n.py` (existing tests must pass)

**Interfaces:**
- Consumes: `state.welcome` and the two routes from Task 2; `chooseLanguage(lang)` in `console.js`; `post`, `el`, `t`, `errorText` from `js/core.js`.
- Produces: `export function card(st, onLanguage) -> HTMLElement | null` in `welcome.js` (null when neither flag is set). `console.js` puts it in a `<section id="welcome">` between the header and `#page-message`, and redraws it in `update()` only when `st.welcome` changed.

Behaviour:
- Language step (when `ask_language`): text `welcome.language` and two buttons, **English** and **中文** (fixed labels, not translated); the one matching `S.lang` (browser language) is the primary button. A click calls `onLanguage(lang)` (saves `ui_language` as the header menu does).
- Samples step (when `ask_samples` and not `ask_language`): text `welcome.samples`, buttons **Add the samples** (primary), **Not now**, **Don't ask again**. Add: disable the buttons, show `welcome.adding`, `POST /api/samples/add {language: S.lang}`, then show Question sets and a page notice `welcome.added` (`{count}` = `added.length`); on error, the page notice with `errorText`. Not now / Don't ask again: `POST /api/samples/dismiss {never: false|true}`, then refresh.
- Labels: language menu `[["en", "English"], ["zh-TW", "中文"]]`; `zh-TW.json` `"lang.zh-TW": "中文"`; `en.json` `"lang.zh-TW": "Chinese"`.

New keys (both files; use the console's existing word 題組 for a question set):

| key | en | zh-TW |
|---|---|---|
| `welcome.title` | Welcome | 歡迎 |
| `welcome.language` | Which language do you want for the console? | 主控台要用哪種語言？ |
| `welcome.samples` | Add the sample question sets? They show what the console can do: a talk, a quiz, party games, a class, pictures and math. You can change or delete them later. | 要加入範例題組嗎？範例示範主控台能做的事：演講、測驗、派對遊戲、課堂、圖片和數學式。之後可以修改或刪除。 |
| `welcome.add` | Add the samples | 加入範例 |
| `welcome.not_now` | Not now | 現在不要 |
| `welcome.never` | Don't ask again | 不要再問 |
| `welcome.adding` | Adding the samples… | 正在加入範例… |
| `welcome.added` | Added {count} sample sets. | 已加入 {count} 個範例題組。 |
| `error.no_samples` | The sample sets were not found in this copy of simple-ars. | 這份 simple-ars 裡找不到範例題組。 |

- [ ] **Step 1: Update `ui_check.py`** so the start of `run()` checks the card (fresh data folder, real repo samples via the default):
  - the card shows the language step with English as primary; click 中文 → `settings.json` `ui_language == "zh-TW"`, heading `simple-ars 主控台`, card now shows the samples step in Chinese; screenshot `welcome`.
  - the language menu's option text for `zh-TW` is `中文`.
  - click 現在不要 → card gone; reload → still gone (same run); `settings.json` has no `ask_samples: false`.
  - then the existing language steps (rename the step text "繁體中文 saved" to "中文 saved").
  - at the end of `run()` (after the class steps), in a second console on a new empty data folder: choose English, press Add the samples → Question sets lists every English sample title, none in Chinese; then a third fresh folder: Don't ask again → `settings.json` `ask_samples == false`. (If starting extra consoles is awkward in `run()`, call the API on a second `create_app` and drive only the button clicks in the page.)

- [ ] **Step 2: Run it and see it fail**

Run: `uv run --directory console --with playwright python tools/ui_check.py` → fails at the first welcome step.

- [ ] **Step 3: Implement** `welcome.js`, the `console.js` wiring, CSS and the i18n keys above.

- [ ] **Step 4: Run and see it pass**

Run: `uv run --directory console pytest` → all PASS (`test_i18n.py` checks equal keys and no Simplified Chinese).
Run: `uv run --directory console --with playwright python tools/ui_check.py` → every step OK. Look at the `welcome` screenshots in both languages.
Run: `uv run --directory console --with playwright python tools/site_screens.py` only if it shows the card (it seeds sets and saves `ui_language`, so it should not); if the screenshots change, keep them in this commit.

- [ ] **Step 5: Commit**

```bash
git add console/src/simple_ars_console/static/js/welcome.js console/src/simple_ars_console/static/console.js \
  console/src/simple_ars_console/static/console.css console/src/simple_ars_console/static/i18n/en.json \
  console/src/simple_ars_console/static/i18n/zh-TW.json console/tools/ui_check.py
git commit -m "Console: on first start, ask the language and offer the sample question sets; the menu says 中文"
```

### Task 4: Docs

**Files:**
- Modify: `console/docs/design.md` (§6.5 Language and the sets section), `console/docs/plan.md` (the language line near 385), `console/docs/testing.md`, `console/docs/quick-start.md`, `console/docs/quick-start.zh-TW.md`, `site/console-quick-start.html`, `site/zh-tw/console-quick-start.html`

- [ ] **Step 1: Design/spec docs.** `design.md` §6.5: the menu shows English / 中文; add one sentence: "中文 in the interface means Traditional Chinese (繁體中文, code `zh-TW`)." Add the welcome card (language step, samples step, when it shows again, "Don't ask again" in `settings.json` as `ask_samples`, samples from the core's `questions/` folder, title skip). `plan.md`: 繁體中文 → 中文 for the menu label, with the same one-line note. `testing.md`: replace "English and 繁體中文" with "English and 中文" and add checklist lines: fresh data folder shows the card; 中文 then Add the samples gives only the Chinese samples with pictures; Not now asks again on the next start; Don't ask again never asks again; a set list with one set never asks.

- [ ] **Step 2: Teacher docs** (no explanation of what 中文 means, no design reasons). Site quick starts line 103: "English or 中文" / 「English」或「中文」, and change that step to say the console asks it on the first start (the menu at the top right changes it later). Add one step after it: on the first start the console also offers the sample question sets in that language; "Don't ask again" stops the question. Add the same two points to `quick-start.md` / `quick-start.zh-TW.md` where they describe opening the console for the first time.

- [ ] **Step 3: Check**

Run: `grep -rn "繁體中文" console/src console/docs/quick-start*.md site/console-quick-start.html site/zh-tw/console-quick-start.html` → no matches.
Run: `uv run --directory console pytest` → all PASS.

- [ ] **Step 4: Commit**

```bash
git add console/docs/design.md console/docs/plan.md console/docs/testing.md console/docs/quick-start.md \
  console/docs/quick-start.zh-TW.md site/console-quick-start.html site/zh-tw/console-quick-start.html
git commit -m "Console docs: the welcome card with the sample sets, and the 中文 menu choice"
```
