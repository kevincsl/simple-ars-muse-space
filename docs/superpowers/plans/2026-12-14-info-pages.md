# Info Pages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `type: page` item that shows text or a full-size picture on the projector only. The "Question n of m" count skips everything that is not a question.

**Architecture:** `type: page` joins `TYPES` and behaves like a scoreboard in the engine: an idle session that never starts, with only Next and Previous. Page pictures are read as is into a new presenter-only store, `PagePictures`, served at `/present/page-pic/<name>` behind the presenter key. The phone picture store skips pages. The presenter page gets `buildInfoPage()`, with a fading overlay on picture pages. Question numbers are worked out from item types, the same way in Python and in JS.

**Tech Stack:** Python 3.12, FastAPI, pytest, Pillow (only to read width and height); plain ES modules.

**Spec:** `docs/superpowers/specs/2026-12-14-info-pages-design.md`

## Global Constraints

- **No change for other files:** files without `type: page` serve byte-identical pages and API data. The only deliberate change for every file is the question count and the scoreboard's top line.
- **Phones never get an info page's picture,** not even ahead of time: `next_pictures` is empty when the next item is a page.
- **UI and text rules:** English or Traditional Chinese (Taiwan) only. User text is set with `textContent`. Formulas use the existing `createElementNS` path. No keyboard shortcuts, no tap zones, no `confirm()`.
- **Audience page:** stays under 51200 bytes, with no new files.
- **New UI strings, exactly:** `"scoreboard": ("Scoreboard", "排行榜")`.
- **Never edit `docs/muse-space/`.** Stage files by name. One commit per task (fix rounds may add commits), with plain-words subjects, each ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never push.

## Review Focus

1. **An info page as the first or last item, or two in a row.** Previous and Next still work. The title page goes to it with Next. `--resume` while on an info page comes back to it. Task 2: `test_info_page_navigation_edges`, `test_resume_on_info_page`.
2. **A phone holding an old question URL while the presenter is on an info page.** The phone moves to the page's waiting card and never shows that page's title or text. Task 2: `test_phone_on_info_page_sees_waiting_only`.
3. **A first click or tap on a faded picture page** only shows the buttons, and never presses Next or Previous. Task 3 browser step.
4. **A very large original** (for example a 6000×4000 JPEG) loads and fits the stage without scrollbars or stretching. Task 3 browser step, with a big generated picture.
5. **A `--check` of a file with only info pages and scoreboards** (no questions) prints a clear OK line, not "0 questions". Task 1: `test_check_line_counts_kinds`.

---

### Task 1: Question file: `type: page`, `text`, numbering

**Files:**
- Modify: `src/simple_ars/questions.py` (`TYPES` at line 18, `QUESTION_KEYS` at line 23, `Question`, `QuestionFile`, the per-type checks at about lines 226–380, `rich_map` at about line 435)
- Modify: `src/simple_ars/__main__.py` (the `--check` OK line at line 169)
- Test: `tests/test_questions.py`, `tests/test_cli.py`

**Interfaces:**
- Produces:
  - `TYPES = ("choice", "text", "scoreboard", "page")`.
  - `Question.text: str = ""`: the raw text block of a page.
  - `Question.text_lines` (property) → `tuple[tuple[bool, str], ...]`: one `(is_bullet, line_text)` per line, with `- ` taken off bullets and blank lines kept as `(False, "")`.
  - `QuestionFile.number_of(index: int) -> int | None`: the 1-based number among choice and text items, `None` for scoreboards and pages.
  - `QuestionFile.question_count: int`.
  - In math files, each line of `text` is a key of `rich` (via `rich_of(line)`).

- [ ] **Step 1: Write the failing tests.**
  - `test_page_text`: `type: page`, `title`, and `text: "Coffee in 204\n- Room A\n- Room B"` → `text_lines == ((False, "Coffee in 204"), (True, "Room A"), (True, "Room B"))`.
  - `test_page_image`: `image: fig.png` (a real small PNG written in `tmp_path`) loads, and `q.image` is set.
  - `test_page_errors`: each of the following gives an error containing the quoted text:
    - `text` and `image` together → `"text or image, not both"`
    - `text` on a choice question → `"text is only for pages"`
    - `options`, `answer`, `select`, `hide_results`, `sort_answers` or `time_limit` on a page → `"pages have no <key>"`
    - `subtitle` on a picture page → `"picture pages have no subtitle"`
    - `text` over 1000 characters → `"text must be 1–1000 characters"`
  - `test_page_math_lines`: in a `math: true` file, `rich_of("$x^2$ grows")` for a text line is not plain text only.
  - `test_number_of`: items `[choice, scoreboard, text, page, choice]` (named file) → numbers `[1, None, 2, None, 3]` and `question_count == 3`.
  - `test_check_line_counts_kinds` (in `tests/test_cli.py`):
    - That file prints `OK: f.yaml: 3 questions, 1 scoreboard, 1 info page (party), language en`.
    - A file with 2 pages and no questions prints `OK: f.yaml: 0 questions, 2 info pages (talk), language en`.
    - Files with only questions print exactly what they print today.
    - The ", N select-all" part from earlier work still follows the kinds bracket.

- [ ] **Step 2: Run** `uv run pytest tests/test_questions.py tests/test_cli.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.**
  - Add `"text"` to `QUESTION_KEYS`.
  - Update the type error text to `"type must be 'choice', 'text', 'scoreboard' or 'page'"`.
  - Pages need `title`, the same as every item.
  - In the `--check` line, plurals are `scoreboard`/`scoreboards` and `info page`/`info pages`. Leave a part out when its count is 0.

- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all PASS, except tests that assert today's `--check` line for scoreboard files. Update those to the new line, because that change is deliberate.

- [ ] **Step 5: Commit.** Subject: "Question files: info pages (`type: page`) with text or a picture; question numbers skip scoreboards and pages".

### Task 2: Presenter-only page pictures, engine, API, phones

**Files:**
- Modify: `src/simple_ars/pictures.py`:
  - `PictureStore.load` skips `q.type == "page"`
  - new class `PagePictures`
- Modify: `src/simple_ars/state.py`:
  - `act` "start" at line 445: `not_allowed` on pages as on scoreboards
  - status line at line 292: use `number_of`
- Modify: `src/simple_ars/app.py`:
  - `create_app(engine, pictures=None, page_pictures=None)`
  - route `/present/page-pic/{name}`
  - presenter question JSON (about line 590)
  - phone question JSON (about line 318)
- Modify: `src/simple_ars/__main__.py`:
  - load `PagePictures` next to `PictureStore` at line 157
  - pass it to `create_app`
  - in `--check`, print its summary line after the picture line
- Modify: `src/simple_ars/static/audience.js:326`: `q.type === "page"` shows the waiting card, like a scoreboard.
- Test: `tests/test_pictures.py`, `tests/test_pictures_api.py`, `tests/test_state.py`, `tests/test_api.py`, `tests/test_resume.py`

**Interfaces:**
- Consumes: Task 1's `type == "page"`, `Question.text_lines`, `QuestionFile.number_of`.
- Produces:
  - `PagePictures.load(questions, base_dir=None) -> tuple[PagePictures, list[str]]`. It reads the bytes as they are, sniffs the type with `pictures.sniff`, and keeps width and height.
    - Errors go in `.errors`, with the same wording style as `PictureStore` ("question N: picture <path>: cannot read it").
    - Names are `<sha256[:10]>.<kind>`.
  - `PagePictures.ref(pic) -> {"url": "/present/page-pic/<name>", "w": int, "h": int} | None`.
  - `PagePictures.get(name) -> (bytes, media type) | None`.
  - `PagePictures.summary() -> str | None`: `"Info-page pictures: N, X MB in all (presenter only, not shrunk)"`, or `None` when there are none. Use the existing `_size_text` for the size.
  - The presenter and phone question JSON for a page:
    - `{"id", "type": "page", "title", "subtitle", "token", ...}`, plus `"text_lines": [{"bullet": bool, "text": str, **({"rich": [...]} if math)}]` when there is text, or `"page_image": ref` when there is a picture.
    - Phones get no `text_lines`, no `page_image` and no `subtitle`. The title stays, because the phone needs nothing more than the waiting card.
  - The route checks the key with the same `check_key` as `/present`: no key gives 403, and an unknown name gives 404. Successful replies are sent with `Cache-Control: private, max-age=31536000, immutable`.

- [ ] **Step 1: Write the failing tests.**
  - `test_page_pictures_not_shrunk`: a 3 MB PNG on a page is served byte-identical at `/present/page-pic/...` with the key. The same file on a choice question is shrunk by `PictureStore`, as today.
  - `test_page_picture_needs_key`: with no key → 403. With an `X-ARS-Key` header → 200. With the presenter cookie → 200. The phone route `/pic/<that name>` → 404.
  - `test_next_pictures_skip_pages`: the item after the current one is a page with a picture → the phone's `next_pictures == []`.
  - `test_page_start_not_allowed`: on a page, the actions `start`, `stop` and `clear` → 409 `not_allowed`, while `next` and `prev` work. No `sessions.csv` row is written for the page.
  - `test_info_page_navigation_edges`: a file `[page, choice, page, page]`. Next from the title page reaches the page. Prev from index 0 returns to the title page. Next through two pages in a row works. Next on the last item → `not_allowed`.
  - `test_resume_on_info_page`: resume a run stopped on index 2 (a page). The presenter is on that page.
  - `test_phone_on_info_page_sees_waiting_only`: the phone state for the page has no `text_lines`, `page_image` or `subtitle`, and the phone JSON for a question is unchanged (a key-set check).
  - `test_status_line_numbers`: the terminal `where` text for `[choice, scoreboard, choice]` at index 2 reads `question 2 of 2, ...`. On a page it reads `info page: <title>`, and on a scoreboard `scoreboard`.
  - `test_check_prints_page_picture_summary`: `--check` prints the `Info-page pictures: 1, … (presenter only, not shrunk)` line, and does not count that picture in the phone picture total.

- [ ] **Step 2: Run** `uv run pytest tests/test_pictures.py tests/test_pictures_api.py tests/test_state.py tests/test_api.py tests/test_resume.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement** the interfaces above.
  - The `with_pictures` helper must not add `image` for pages. Pages use `page_image` from `PagePictures`.
  - `next_pictures` needs no change once `PictureStore.urls` returns `[]` for pages.
  - Files without pages build no `PagePictures` entries, so their JSON stays unchanged.

- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all PASS.

- [ ] **Step 5: Commit.** Subject: "Info pages: phones show the waiting card, page pictures go only to the presenter, full size".

### Task 3: Presenter page: info pages, fading overlay, question count

**Files:**
- Modify: `src/simple_ars/static/present.js`:
  - `eyebrowNode` (line 436)
  - the view dispatch (line 349)
  - `refreshTurn` (line 122)
  - a new `buildInfoPage()`
  - the footer for pages
- Modify: `src/simple_ars/static/app.css`: the info page layout, plus `.overlay-fade`
- Modify: `src/simple_ars/i18n.py`: add the `scoreboard` key
- Create: `tools/info_page_check.py`, a Playwright browser check in the style of `tools/pictures_check.py`
- Test: `tests/test_api.py` (UI string present)

**Interfaces:**
- Consumes: the Task 2 JSON fields `text_lines` and `page_image`, and `S.questions[i].type` for numbering.
- Produces:
  - JS `questionNumber(index) -> {n, m} | null`, which counts `choice`/`text` in `S.questions`, the same rule as `QuestionFile.number_of`.
  - `eyebrowNode`:
    - uses `questionNumber`
    - for a scoreboard returns the eyebrow with `inline("scoreboard")`
    - for a page returns `null`, and callers must handle `null`

- [ ] **Step 1: Write the failing test.** `test_ui_has_scoreboard_string`: `ui_strings("zh-TW")["scoreboard"][0] == "排行榜"` and the English one is `"Scoreboard"`. Run it, and it fails.

- [ ] **Step 2: Implement the text page.**
  - It uses the normal stage: the logo/code/QR header as on question screens, the title in the question-title style, and the subtitle.
  - Then comes a text block:
    - each line is its own `div`
    - bullet lines get a leading accent-coloured dot
    - empty lines keep their height
    - `rich` segments are drawn with the existing formula builder
  - The footer has Previous (always: the title page is before every item) and Next (unless it is the last item). There is no middle button.

- [ ] **Step 3: Implement the picture page.**
  - The `<img>` fills the full 1280×720 stage with `object-fit: contain`, on the stage background colour.
  - The header (code/QR/logo), the footer and the status row go into one overlay with class `.overlay-fade`. It is visible on build and fades after 3000 ms.
  - Any `pointermove`, `pointerdown` or `click` on the stage shows it again and restarts the 3000 ms timer.
  - While it is hidden, `pointer-events: none` is set on the overlay, and the first `pointerdown` that reveals it calls `preventDefault()` and stops the event, so a hidden button is never pressed.
  - The timer is cleared when the view changes.
  - The side columns of a phone held sideways (Q48) stay visible, because they are outside the stage.

- [ ] **Step 4: Change the numbering.**
  - The eyebrow and the turn-sideways message use `questionNumber`.
  - On a page, the turn message shows the page title.
  - On a scoreboard, the eyebrow reads "Scoreboard" / 「排行榜」.
  - Add `q.text_lines`/`q.page_image` url and `q.type` to the view keys so a page re-renders when it changes.

- [ ] **Step 5: Write `tools/info_page_check.py` and run it.**
  - The script writes an anonymous question file in a temp folder with four items: a choice question, a text page with 2 bullets, a picture page (a 6000×4000 JPEG made with Pillow), and a second choice question.
  - Run: `uv run --with playwright python tools/info_page_check.py`.
  - It asserts:
    - question 1 shows "Question 1 of 2" and the last item shows "Question 2 of 2"
    - the text page shows both bullets and no eyebrow
    - the picture page's `<img>` natural width is 6000, and it fits inside the stage with no scrollbars
    - the overlay is visible at once and its opacity is 0 after 3.5 s
    - with the overlay hidden, one click at the Next button's position does not change `current_index`, but makes the overlay visible
    - a second click moves to the next item
    - a phone page opened at the same time shows the waiting card on both info pages
  - It also saves screenshots to a temp folder, and prints `OK` and their paths. Read the screenshots and describe them in the report. Also run `tools/phone_presenter_check.py` and `tools/pictures_check.py` to confirm they still pass.

- [ ] **Step 6: Run** `uv run pytest -q`. Expected: all PASS.

- [ ] **Step 7: Commit.** Subject: "Presenter: info pages show text or a full-screen picture whose buttons fade; "Question n of m" counts only questions".

### Task 4: Report

**Files:**
- Modify: `src/simple_ars/report.py`:
  - `load_run` (labels at line 313)
  - the rounds list
  - `render_html`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `QuestionFile.number_of`, and the `session_started` events (`session_id`, `question_id`) in `events.jsonl`.
- Produces:
  - Round labels are `Q{number_of(idx)}` instead of `Q{idx + 1}`.
  - Info pages that were shown appear as `Round(type="page", label="", title=…)` entries. There is one entry for each `session_started` of a page. They are placed among the rounds in session-id order, and are rendered as a heading line only (the title, with no results, no picture and no AI summary item).

- [ ] **Step 1: Write the failing tests.**
  - `test_report_labels_skip_non_questions`: in a run of `[choice, page, choice]`, the third item is labelled `Q2`.
  - `test_report_lists_info_pages`: the HTML holds the page title between the two questions' sections, with no `bars` table for it. The AI summary data has no item for the page.
  - `test_report_without_pages_unchanged`: for a run of a file with only choice and text questions, the round labels are the same as with today's `Q{idx + 1}` rule, and no page entries are added.

- [ ] **Step 2: Run** `uv run pytest tests/test_report.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** Keep the round-repeat labels ("Q3 (round 2)") working with the new numbers.

- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all PASS.

- [ ] **Step 5: Commit.** Subject: "Report: info pages are listed by title, and question numbers skip scoreboards and pages".

### Task 5: Skill, samples, docs, website

**Files:**
- Modify: `.claude/skills/make-ars-questions/rules.md`:
  - key table: `type: page`, `text`, and `image` on pages
  - one right example and one wrong example: text and image together, and `options` on a page
- Modify: `.claude/skills/make-ars-questions/SKILL.md`:
  - The step-by-step kinds offer "an info page: text or a picture, projector only".
  - Drafting advice: use a text page for a break or a section title, and a picture page for a slide or diagram. Pictures are not shrunk, so suggest images at the projector's size (about 1920×1080).
  - When turning slides into a file, offer pages for slides that are not questions.
  - No new sample file goes in its sample list (ask Samson first).
- Modify: `questions/sample.yaml` and `questions/sample.zh-TW.yaml`. Add one text page (a short break page) only if the file stays simple. Otherwise use `questions/sample-pictures.yaml` and its `.zh-TW.yaml` for one text page and one picture page.
- Create: a self-made drawing for that picture page, under `questions/figures/sample-pictures/` (via `tools/make_sample_figures.py`, adding one figure function).
- Modify: `site/question-file.html`, `site/zh-tw/question-file.html` (the `page` type, and the `text` key)
- Modify: `docs/user-manual.md`, `docs/user-manual.zh-TW.md` (a short "Info pages" section, what/how only)
- Modify: `docs/decisions.md`. Add Q54 in the "Question file" table, linking the spec. It must say it amends the "QR visible in every state" rule (CLAUDE.md front-end constraints) for picture pages, and that "Question n of m" now skips scoreboards and pages.
- Modify: `CLAUDE.md`:
  - the front-end constraints line "QR visible in every state" gets "(except while a picture page's overlay is faded, Q54)"
  - one Status sentence
- Modify: `docs/design-plan.md` (the item types), `CHANGELOG.md` (a line under `## Unreleased`), `README.md` (one bullet where item kinds are listed)
- Test: `tests/test_make_ars_questions_skill.py`, `tests/test_site.py`

- [ ] **Step 1: Run** `uv run pytest tests/test_make_ars_questions_skill.py tests/test_site.py -q`. Expected: the key-coverage tests FAIL for `text`/`page`.

- [ ] **Step 2: Write** all of the above. Shared docs and English samples in English. zh-TW pages, samples and the manual in Traditional Chinese (Taiwan). No money amounts. The manual says what/how only.

- [ ] **Step 3: Run** `uv run pytest -q` and `uv run simple-ars --check` on every changed sample. Expected: all PASS, and the OK lines show the info page counts.

- [ ] **Step 4: Run** `uv run --with playwright python tools/site/screens.py` only if a demo file it uses changed (most likely not).

- [ ] **Step 5: Commit.** Subject: "Docs, website, skill and samples explain info pages".
