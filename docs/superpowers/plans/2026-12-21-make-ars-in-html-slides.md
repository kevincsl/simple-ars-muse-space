# /make-ars-in-html-slides Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A skill that turns a Claude Slides deck plus a question file into one local HTML file showing the simple-ars presenter screen on the question slides, either by adding a shipped layer to Slides' own web-page export (A2) or by building the file with a shipped player (A1).

**Architecture:** The skill folder `.claude/skills/make-ars-in-html-slides/` ships tested code: the simple-ars layer (`ars-layer.js`/`.css`, plugged into a deck through a four-function adapter), `add_to_export.py` (A2), `build_deck.py` + `player.js`/`.css` (A1) and a shared `deckmap.py`. Claude only writes the slide-to-question map and runs the scripts. The presenter screen always comes from the running simple-ars in an iframe; no core change.

**Tech Stack:** Python 3 standard library only (the scripts run in Claude's code-execution sandbox), plain JS/CSS (no build step, no CDN), pytest, Playwright for the browser check.

**Spec:** `docs/superpowers/specs/2026-12-21-make-ars-in-html-slides-design.md`. Reference for the layer's look and behavior: Samson's second Loom copy, `/Users/samson/Desktop/Softwares 1811 - The Loom (simple-ars).html` (private: read only, never copy its slides, text or media into the repo). Reference export: `/Users/samson/Desktop/Software's 1811 — The Loom (org).html` (private, read only).

## Global Constraints

- The presenter link and key never go into any file the skill writes: no HTML, map, deck, fixture or log. Only `localStorage` (or memory with "Ask me at every presentation").
- Pasted or deck text is only written with `textContent`, never `innerHTML`.
- English or Traditional Chinese (Taiwan) only; the layer's strings in both, chosen by the deck's `lang` (else `navigator.language` starting `zh` → zh-TW). Say "audience", never "guest" or "student".
- No CDN and no build step added by us; scripts use the Python standard library only.
- Needs core 2.0.0 or newer (`q=title` needs 2.1.0); no change under `src/simple_ars/`.
- The original deck and the original export are never changed; outputs are new files.
- Layer UI strings (exact, from the reference copy and the spec): box heading "simple-ars presenter link"; buttons "Use this link", "Forget link", "Not now"; checkbox "Ask me at every presentation (don’t save the link)"; bar buttons "Redraw", "Link…"; "Link…" tooltip "Change or forget the presenter link. If the presenter screen asks for a key, simple-ars was restarted with a new key: paste the new link here."; no-answer message "simple-ars doesn’t answer. To change the link, use “Link…” at the bottom right."
- CLAUDE.md: commit each finished change (git add by name), never push, never modify `docs/muse-space/`.

## Review Focus

1. A link pasted with spaces, a trailing `.`/`)`, or with `&q=foo` → address, key and `q` come out right; a link with no key asks for the key (Task 2 test).
2. The presenter flicks through several slides in under a second → at most one frame exists, and only the slide showing at the end gets a frame (Task 2 check).
3. simple-ars restarted on the same port with a new key → the bar's "Link…" and L still open the box; after pasting, the next frame uses the new key (Task 5 check).
4. `localStorage` throws (blocked storage) → the layer still works for the sitting, nothing crashes (Task 2 check).
5. An export whose CSP has no `frame-src` or no `connect-src` directive, or no CSP at all → the script adds or leaves the directive correctly instead of failing; a file without the export markers is refused (Task 3 test).

---

### Task 0 (controller and Samson, before Task 3): the sample deck fixture

Not an implementer task. The controller makes a small deck in Claude Slides with the artifact tools (create_from_type with the Slides type, publish_files), titled "simple-ars sample deck", basic fonts only (no `faces`), 16:9, matched to `questions/sample.yaml`:
1. cover; 2. a question slide whose notes end with `simple-ars: <first choice question id of sample.yaml>`; 3. one slide holding two questions (the next two ids), notes naming both; 4. a plain slide with an `<x-shape>` and a `class="fragment"` paragraph; 5. a slide whose notes say `simple-ars: title`.

Then:
- Read its files with list_files/read_file into `tests/fixtures/make-ars-in-html-slides/deck/` (`project/deck.json`, `project/deck.css`, `project/slides/*.html`; no assets needed).
- Ask Samson to open it, choose Share › Export › Web page, and save it outside the repo (Samson, 2026-12-21: the export holds Slides' own player code and stays out of the public repo). Tests and the browser check read it from the path in the environment variable `HTML_SLIDES_EXPORT` and skip the A2 parts, with a message naming the variable, when it is unset or the file is missing.
- Commit the deck fixtures only: "Test fixtures: a small Claude Slides deck".

Tasks 1, 2 and 4 don't need the export; Task 3's tests and Task 5's A2 half wait for it.

### Task 1: shared deck helpers (`deckmap.py`)

**Files:**
- Create: `.claude/skills/make-ars-in-html-slides/deckmap.py`
- Test: `tests/test_make_ars_in_html_slides.py`

**Interfaces:**
- Produces:
  - `note_ids(notes: str) -> list[str]`: ids from lines `simple-ars: <id>` and the older `simple_ars 題目 <id>` (also `題目：`), in order, no duplicates.
  - `question_ids(yaml_text: str) -> list[str]`: item ids of a question file by lines matching `^\s*-?\s*id:\s*["']?([A-Za-z0-9_-]+)`, no YAML library.
  - `load_map(path, known_ids: list[str] | None) -> dict[int, str]`: reads `{"slides": {"<n>": "<id>"}}`; values are a known id, `"title"` or `""` (wherever the run is); raises `MapError(message)` for a non-integer slide number, an id not in `known_ids` (when given), or any key other than `slides`.
  - `map_json(m: dict[int, str]) -> str`: the JSON put into the output, `{"slides": {...}}`, nothing else.

- [ ] **Step 1: Write failing tests** `test_note_ids_both_forms` (`"x\nsimple-ars: weaver-1820\nsimple_ars 題目 ai-dividend"` → `["weaver-1820", "ai-dividend"]`), `test_question_ids_from_sample` (on `questions/sample.yaml`, equals the ids `simple_ars.questions.parse_questions` returns), `test_load_map_rejects_unknown_id`, `test_load_map_allows_title_and_empty`, `test_map_json_has_no_other_keys`.
- [ ] **Step 2: Run** `uv run pytest tests/test_make_ars_in_html_slides.py -v` → FAIL (module missing). Tests import the module by path (`importlib.util.spec_from_file_location`).
- [ ] **Step 3: Implement** the four functions and `MapError`, standard library only.
- [ ] **Step 4: Run** the same command → PASS.
- [ ] **Step 5: Commit** "Slides skill: read question ids from speaker notes and the question file".

### Task 2: the simple-ars layer (`ars-layer.js`, `ars-layer.css`)

**Files:**
- Create: `.claude/skills/make-ars-in-html-slides/ars-layer.js`, `.claude/skills/make-ars-in-html-slides/ars-layer.css`
- Create: `tests/fixtures/make-ars-in-html-slides/layer-harness.html` (a fake deck: five 1920×1080 slides, ←/→ move, writes `#N` with `history.replaceState`, a minimal adapter, loads the two layer files by relative path)
- Create: `tools/slides_skill_check.py` (Playwright; layer part)
- Test: `tests/test_make_ars_in_html_slides.py` (static checks)

**Interfaces:**
- Produces: `window.ArsLayer.start({ map, adapter, lang })` where `map` is `{"<n>": "<id>"}` (from `<script type="application/json" id="ars-map">` when `map` is omitted) and `adapter` is `{ getSlide(): number /* 1-based */, onSlideChange(cb: () => void): void, stageRect(): DOMRect, refocus(): void }`. The layer makes all its own DOM (`#ars-layer`, `#ars-frame`, `#ars-msg`, `#ars-bar`, `#ars-box`), so a deck only needs the CSS, the JS, the map and an adapter.
- `localStorage` keys: `simple-ars-deck-link` (`{"address","key"}`), `simple-ars-deck-ask` (`"1"`). One link for every deck (spec §4.5).
- Behavior is spec §4.5, with the reference copy's look. Frame URL `<address>/present?key=<key>&q=<id>` (`q` left out for `""`); frame removed on leaving; the 4 s no-cors probe of `<address>/`; the bar always visible on mapped slides at a faint level; L opens the box on any slide; after the frame takes focus, `adapter.refocus()` is called (window `blur` + 0 ms check, as in the reference).

- [ ] **Step 1: Write failing static tests**: `test_layer_never_sets_innerhtml` (no `innerHTML`, `outerHTML`, `insertAdjacentHTML` or `document.write` in `ars-layer.js`), `test_layer_strings_exact` (each exact string of Global Constraints is in `ars-layer.js`, with a zh-TW counterpart), `test_layer_storage_keys` (only the two keys above appear with `localStorage`).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the layer and the harness. zh-TW strings: write them in Taiwan usage (主控台 not 控制台; 聽眾 for audience; 簡報 for deck).
- [ ] **Step 4: Run** the static tests → PASS.
- [ ] **Step 5: Write `tools/slides_skill_check.py` (layer part)**: start a real `simple-ars questions/sample.yaml --no-tunnel --port <free> --presenter-key <random>` (pattern of `tools/embed_check.py`), open the harness over `file://` and check: no link → box opens on a mapped slide, plain slide unchanged; paste `<presenter link>&q=zzz ` → saved, key masked in the bar; arrival on slide 2 → one `#ars-frame` with `q=<id>`, run moves there (`/api/presenter/state`); leave → no frame; five fast arrows → at most one frame, on the last slide; click in the frame then → → the harness moved a slide, the run did not move by itself; Redraw reloads; L opens the box; "Forget link" clears storage; `localStorage` replaced by a throwing stub (init script) → still works for the sitting; the HTML and storage never hold the key outside `simple-ars-deck-link`.
- [ ] **Step 6: Run** `uv run --with playwright python tools/slides_skill_check.py --layer` → all checks pass.
- [ ] **Step 7: Commit** "Slides skill: the simple-ars layer (paste box, frame per slide, corner bar, L key)".

### Task 3: A2, add simple-ars to a Slides web-page export (`add_to_export.py`)

The export fixture is the file at `$HTML_SLIDES_EXPORT` (outside the repo); never copy it, or any part of its player, into the repo.

**Files:**
- Create: `.claude/skills/make-ars-in-html-slides/add_to_export.py`, `.claude/skills/make-ars-in-html-slides/export-adapter.js`
- Test: `tests/test_make_ars_in_html_slides.py`

**Interfaces:**
- Consumes: `deckmap.note_ids`, `question_ids`, `load_map`, `map_json` (Task 1); `ars-layer.js`/`.css` (Task 2).
- Produces CLI:
  - `python3 add_to_export.py list EXPORT` → stdout JSON `[{"n": 1, "label": "...", "notes": "...", "note_ids": [...]}]` from `section.deck-slide[id=N]`'s `data-label` and `data-speaker-notes` (HTML-unescaped), read with `html.parser`, never loading the media.
  - `python3 add_to_export.py build EXPORT MAP --questions FILE.yaml -o OUT` → writes OUT; exit 2 with one plain sentence on stderr for: missing markers (no `section.deck-slide`, or no `replaceState(` with `"#"+` in the player), OUT equal to EXPORT, a map error.
- Changes to the export: only the CSP meta's `frame-src` and `connect-src` (`'none'` replaced; `about:` kept; add `http: https:`; a missing directive is added; no CSP meta → none added) and, before `</body>`, `<style>` (layer CSS), `<script type="application/json" id="ars-map">`, `<script>` (layer JS), `<script>` (export adapter). Nothing else in the file changes (test compares the rest byte for byte).
- `export-adapter.js`: `getSlide()` from `/^#(\d+)$/` on `location.hash`; `onSlideChange` wraps `history.replaceState`, listens to `hashchange` and checks every 250 ms; `stageRect()` is the visible `section.deck-slide`'s `.slide` box; `refocus()` focuses `document.body` (tabindex -1 if needed).

- [ ] **Step 1: Write failing tests** on the export at `$HTML_SLIDES_EXPORT` (read from `$HTML_SLIDES_EXPORT`; skip with a reason naming the variable if missing; see Task 0): `test_list_reads_labels_and_note_ids`, `test_build_changes_only_csp_and_end`, `test_csp_frame_and_connect_allow_http_https`, `test_csp_variants` (string fixtures in the test: no `frame-src`, no `connect-src`, no CSP), `test_refuses_non_export` (a plain HTML file → exit 2, message names Slides' export), `test_refuses_same_output`, `test_output_never_contains_key_word_values` (output has no `key=` outside the layer's code template), `test_unknown_id_refused`.
- [ ] **Step 2: Run** `uv run pytest tests/test_make_ars_in_html_slides.py -v` → new tests FAIL.
- [ ] **Step 3: Implement** `add_to_export.py` and `export-adapter.js`.
- [ ] **Step 4: Run** → PASS. Also run `list` on the reference export (Desktop, read only) and check 62 slides and the `simple_ars 題目` ids come out; do not commit anything from it.
- [ ] **Step 5: Commit** "Slides skill: add simple-ars to a Slides web-page export".

### Task 4: A1, the shipped player (`build_deck.py`, `player.js`, `player.css`)

**Files:**
- Create: `.claude/skills/make-ars-in-html-slides/build_deck.py`, `.claude/skills/make-ars-in-html-slides/player.js`, `.claude/skills/make-ars-in-html-slides/player.css`
- Test: `tests/test_make_ars_in_html_slides.py`

**Interfaces:**
- Consumes: Task 1 helpers; the layer (Task 2).
- DECKDIR layout (what Claude writes from the artifact tools): `project/deck.json`, `project/deck.css`, `project/slides/<id>.html`, `project/ds/...` as served, and `assets/<blob id>` for every `/_blob/<id>` asset read with `read_asset`.
- Produces CLI:
  - `python3 build_deck.py list DECKDIR` → JSON `[{"n", "id", "label", "notes", "note_ids", "hidden", "unsupported": [...]}]`; `n` counts shown slides only (hidden left out), `label` is the first `h1`/`h2`/`h3` text, `unsupported` names features the player doesn't draw: at least `x-shape`, `x-icon`, `x-connector`, `data-timing`, `data-artifact`, `scene` (code frames), and `inline-styles` for a deck without `format`.
  - `python3 build_deck.py build DECKDIR MAP --questions FILE.yaml -o OUT [--no-videos]` → one HTML file: deck CSS, slides in `order` as `<template>`s, images and fonts as data URIs, videos as base64 blocks turned into blob URLs at load (`--no-videos`: the still picture only, and the slide list printed on stderr), player, layer, map, and a player adapter. Exit 2 on a missing asset, naming the slide.
- The player: spec §4.3 (1920×1080 stage or `size`, fragments and `by-point`, click-to-play videos, `data-transition` fade, keys → ↓ Page Down Space / ← ↑ Page Up / Home End / F / B / N or S notes window / ? or H help / Esc, `#N`, `<x-embed>` in `sandbox="allow-scripts"` srcdoc frames). Keys help includes "L: simple-ars presenter link". Deck text goes in through the deck's own HTML (`template.innerHTML` of deck files only, never pasted text), as in the reference.

- [ ] **Step 1: Write failing tests** on `tests/fixtures/make-ars-in-html-slides/deck/`: `test_list_counts_and_note_ids`, `test_list_flags_unsupported` (the `x-shape` slide), `test_hidden_slide_left_out` (a copy of the fixture with one `<section hidden>`), `test_build_inlines_assets` (a copy with a tiny PNG at `assets/<id>` and `<img src="/_blob/<id>">` → data URI, no `/_blob/` left), `test_missing_asset_exit_2`, `test_no_videos_flag`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the script, player and player adapter.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** "Slides skill: build one HTML file from a Slides deck with the shipped player".

### Task 5: the browser check on real outputs

**Files:**
- Modify: `tools/slides_skill_check.py`

**Interfaces:**
- Consumes: Tasks 2 to 4.

- [ ] **Step 1: Extend the check** with `--a1` and `--a2` (default: all three parts): build the fixture with each script into a temp folder (map from `list`'s `note_ids`; the two-question slide mapped to its first id), open it in Chromium over `file://`, and run the layer checks of Task 2 against the real deck, plus: the export's own → / ← still move slides after a click in the frame (A2), fragments step before the next slide (A1), the `title` slide sends the run to the title page, and a restart of simple-ars with a new key on the same port → the frame shows the core's key box, "Link…" is visible without hovering, pasting the new link makes the next arrival work.
- [ ] **Step 2: Run** `uv run --with playwright python tools/slides_skill_check.py` → all pass (A2 part skipped with a message if the export fixture is missing).
- [ ] **Step 3: Commit** "Slides skill: browser check on both kinds of output".
- [ ] **Step 4: The sample HTML (Samson, 2026-12-21).** Build the fixture deck with A1 (`build_deck.py`, map from its notes) into `.claude/skills/make-ars-in-html-slides/examples/simple-ars-sample-deck.html`, for people to try with `questions/sample.yaml` before running the skill. A1 only, so the file holds only our code. Add `tools/make_slides_sample.py` that rebuilds it, and a test `test_sample_html_up_to_date` (rebuilding gives the same bytes). The browser check opens it once (paste, one question slide works).
- [ ] **Step 5: Commit** "Slides skill: a sample deck with simple-ars built in".

### Task 6: the skill's instructions

**Files:**
- Create: `.claude/skills/make-ars-in-html-slides/SKILL.md`, `.claude/skills/make-ars-in-html-slides/reference.md`
- Test: `tests/test_make_ars_in_html_slides_skill.py`

**Interfaces:**
- Consumes: the CLIs of Tasks 3 and 4, exactly as named there.

- [ ] **Step 1: Write failing tests**: `test_front_matter` (name `make-ars-in-html-slides`, a description that names Claude Slides decks and simple-ars), `test_mentions_every_script` (each CLI form of Tasks 3 and 4 appears), `test_says_not_an_artifact`, `test_names_powerpoint_addin_url`, `test_no_banned_words` (no "guest", "student", 來賓, 學生, and no Simplified-only characters from the list in `tests/test_make_ars_questions_skill.py` if it has one), `test_never_asks_to_save_key` (no instruction writes the key into a file).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Write SKILL.md** following spec §4.1 steps 1–8 in that order, §4.4 and §4.6, and the hand-over of §5; it reads `reference.md` for the details: the matching order, the A1/A2 explanations in two lines each, the CSP explanation the presenter is asked to approve, the split rules of §4.1 step 6 (A2: copy as a new Slides artifact "<deck title> (simple-ars)"; A1: build folder only), how to read a Slides deck into DECKDIR with the artifact tools (`list_files`, `read_file` with `paths`, `read_asset` in parts up to 4 MB, checking each sha256), the adapter interface for §4.4, and the accepted limits. Talk in the presenter's language; ask one thing per message, like `/make-ars-questions`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** "Slides skill: instructions for Claude".

### Task 7: /make-ars-questions points to the new skill

**Files:**
- Modify: `.claude/skills/make-ars-questions/SKILL.md` (section "Drafting from a topic, slides, a PDF or notes", and the end of the flow)
- Test: `tests/test_make_ars_questions_skill.py`

- [ ] **Step 1: Write failing tests** `test_gives_notes_id_lines` (SKILL.md tells Claude to list one `simple-ars: <id>` notes line per question slide when drafting from slides or a deck) and `test_points_to_make_ars_in_html_slides`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Edit** SKILL.md: those two instructions, a few lines, nothing else.
- [ ] **Step 4: Run** `uv run pytest tests/test_make_ars_questions_skill.py -v` → PASS.
- [ ] **Step 5: Commit** "/make-ars-questions: notes lines with question ids, and a pointer to /make-ars-in-html-slides".

### Task 8: packing

**Files:**
- Modify: `tools/pack_skill.py`, `tests/test_pack_skill.py`, `.github/workflows/pages.yml` (only if its `paths` don't already cover `.claude/skills/**`)

**Interfaces:**
- Produces: `site/downloads/make-ars-in-html-slides.zip` holding `make-ars-in-html-slides/` with every file of the skill folder (SKILL.md, reference.md, the three Python files, the five JS/CSS files, `examples/simple-ars-sample-deck.html`), nothing else. The existing zip and its `--out` option are unchanged; a second option `--slides-out PATH` sets the new zip's path.

- [ ] **Step 1: Write failing test** `test_pack_slides_skill` (exact name set of the new zip).
- [ ] **Step 2: Run** `uv run pytest tests/test_pack_skill.py -v` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS, and the old test still passes.
- [ ] **Step 5: Commit** "Website download: the /make-ars-in-html-slides skill zip".

### Task 9: docs and records

**Files:**
- Modify: `site/index.html`, `site/zh-tw/index.html` (a section `id="make-ars-in-html-slides"` right after `#make-ars-questions`, and its nav link if the page lists sections), `docs/user-manual.md` and `docs/user-manual.zh-TW.md` (a subsection after "simple-ars embed: the presenter screen in your slides"), `docs/decisions.md` (the next free number: Q68 and Q69 are already taken on other branches, so most likely Q70; check main and open branches), `CLAUDE.md` (status sentence and the `tools/slides_skill_check.py` command), `CHANGELOG.md` (Unreleased line), `docs/todo.md` (Windows: test an output in Chrome and Edge; plain chat: try a deck with videos in a plain claude.ai chat and write the result into the manual's limits)
- Test: `tests/test_site.py` (existing; must pass)

- [ ] **Step 1: Write** the site section in the style of the "Make your questions with Claude" section: what it does in one sentence, "the result is a file to open in Chrome, not an artifact", the zip link `downloads/make-ars-in-html-slides.zip`, install steps as for `/make-ars-questions`, the two ways in one line each, a "Try it first" link to the sample deck (also copied by the Pages deploy to `downloads/simple-ars-sample-deck.html`, or linked from the zip; pick one and say which), a link to the manual. Brief. zh-TW in Taiwan usage.
- [ ] **Step 2: Write** the manual subsections: how to use it, what to start simple-ars with (`--presenter-key` keeps the saved link valid), the L key and "Link…", and the limits of spec §5. No design reasons (memory: manual says what/how).
- [ ] **Step 3: Write** decisions.md entry (the skill, A1 and A2, the export's CSP change asked first, one saved link for every deck, no core change) and the other records.
- [ ] **Step 4: Run** `uv run pytest` (whole core suite) → all pass.
- [ ] **Step 5: Commit** "Website and manual: present from a Claude Slides deck with /make-ars-in-html-slides" (records may be a second commit).

### Task 10 (Samson): a real trial

Not an implementer task. Install the zip in Claude Desktop, run `/make-ars-in-html-slides` on a real deck both ways, present a few slides with simple-ars, and try a plain chat with a video deck. Results go into the manual's limits and `docs/todo.md`.
