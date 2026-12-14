# Select-all-that-apply Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Choice questions where each guest ticks several options, switched on by `answer: [1, 3]` or `select: many`, and scored all or nothing.

**Architecture:** `Question` gains `multi` and `answers` (the correct set), and `Vote` gains `options`, a list used only by select-all questions. Single-choice data stays exactly as today. The engine, players ranking, API, phone page, presenter page and report each branch on `q.multi` / `v.options`.

**Tech Stack:** Python 3.12, FastAPI, pytest; plain ES modules in `src/simple_ars/static/`.

**Spec:** `docs/superpowers/specs/2026-12-14-select-all-design.md`

## Global Constraints

- Files without select-all produce byte-identical pages, API JSON, `events.jsonl`, `state.json`, CSVs and report: no new keys with `null`/`false` values. `Vote.options` is left out of `state.json` when it is `None`, and `multi` is added to question JSON only when true.
- UI text is English or Traditional Chinese (Taiwan) only: `"select_all": ("Select all that apply", "可複選")`.
- Render user text with `textContent` only. The audience page stays under 50 KB: one CSS and one JS module, no new files.
- No `confirm()` dialogs, no keyboard shortcuts, no results on phones except the guest's own quiz result.
- Shared docs and English samples are English only. Chinese goes in the `.zh-TW.yaml` samples and `site/zh-tw/`.
- Never edit `docs/muse-space/`. Stage files by name (no `git commit -a`). One commit per task, with a plain-words subject. Never push.

## Review Focus

1. Resuming an older run (its `state.json` votes have no `options` key) still loads, and a single-choice run's `state.json` never gains `"options"`. Tested in Task 2 (`test_state_json_has_no_options_key_for_single_choice`, `test_resume_old_votes_without_options`).
2. Hot reload that turns a live single-choice question into select-all, or back, ends the round instead of keeping votes that no longer fit. Tested in Task 2 (`test_reload_single_to_multi_ends_round`).
3. Bad `options` payloads (bools, strings, duplicates, empty list, out of range, `option` sent to a multi question, `options` sent to a single one) all get `invalid`. Tested in Task 2 (`test_multi_vote_rejects_bad_payloads`).
4. On the phone, unticking every box disables Submit again, and a retried send after a lost response keeps the ticks. Covered in Task 3's browser step.
5. With `select: many` and a single `answer`, ticking the right option plus a wrong one scores 0, and the podium lists only exact matches. Tested in Task 2 (`test_multi_ranking_exact_match_only`, `test_fastest_multi_exact_only`).

---

### Task 1: Question file: `select: many` and list `answer`

**Files:**
- Modify: `src/simple_ars/questions.py` (`QUESTION_KEYS`, `Question`, `QuestionFile.has_quiz`, the `answer` parsing near line 341)
- Modify: `src/simple_ars/__main__.py:166` (`--check` line)
- Test: `tests/test_questions.py`, `tests/test_cli.py`

**Interfaces:**
- Produces:
  - `Question.multi: bool = False`: true for select-all.
  - `Question.answers: tuple[int, ...] = ()`: the sorted 0-based correct set of a multi question. For multi questions `answer` stays `None`.
  - `Question.is_quiz` (property): `answer is not None or bool(answers)`.
  - `Question.is_correct(option: int | None, options: list[int] | None) -> bool`: exact match. Single uses `option == answer`, multi uses `sorted(options or []) == list(answers)`, and it is false when the question is not a quiz.
  - `QuestionFile.has_quiz` uses `is_quiz`.

- [ ] **Step 1: Write failing tests** in `tests/test_questions.py`:
  - `test_answer_list_makes_multi`: `answer: [1, 3]` → `multi is True`, `answers == (0, 2)`, `answer is None`, `is_quiz`.
  - `test_answer_list_by_text`: `answer: ["Red", "Blue"]` with those options → `answers` holds their indexes in sorted order.
  - `test_select_many_without_answer`: `multi is True`, `answers == ()`, `not is_quiz`.
  - `test_select_many_with_single_answer`: `select: many, answer: 2` → `answers == (1,)`, and `answer: [2]` gives the same.
  - `test_single_entry_list_without_select_is_single`: `answer: [2]` without `select` → `multi is False`, `answer == 1`.
  - `test_select_errors`: `select: one` → error containing `"select must be 'many'"`. `select` on text or scoreboard → `"select is only for choice questions"`. `answer: []`, `answer: [1, 1]` and `answer: [1, 9]` each give an error containing `"answer"`. A list answer on a picture-only option given by text gives the existing "picture options are given by number" error.
  - `test_is_correct`: multi `answers=(0,2)`: `is_correct(None,[2,0])` true, `[0]` false, `[0,1,2]` false. Single: `is_correct(1,None)` equals `answer == 1`.
  - In `tests/test_cli.py`, `test_check_counts_select_all`: `--check` on a file with one multi question prints `"1 select-all"` in the OK line, e.g. `OK: f.yaml: 3 questions (quiz), 1 select-all, language en`. Files without multi print the same line as today.

- [ ] **Step 2: Run** `uv run pytest tests/test_questions.py tests/test_cli.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** Add `"select"` to `QUESTION_KEYS`. Parse `answer` lists entry by entry with the existing single-entry rules. A list of 2 or more entries, or `select: many`, gives `multi=True` and `answers`. Otherwise keep today's single `answer`. Error texts:
  - `"{label}: select must be 'many'"`
  - `"{label}: select is only for choice questions"`
  - `"{label}: answer list must not be empty"`
  - `"{label}: answer lists an option twice"`
  - Out-of-range entries reuse the existing `"answer must be 1–N …"` wording.

  In `--check`, add `, N select-all` after the kinds only when N > 0.

- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all PASS.

- [ ] **Step 5: Commit** `src/simple_ars/questions.py src/simple_ars/__main__.py tests/test_questions.py tests/test_cli.py`. Subject: "Question files: a choice question can be select-all, with `select: many` or more than one `answer`".

### Task 2: Engine: votes, results, scoring, CSV, resume

**Files:**
- Modify: `src/simple_ars/state.py` (`Vote`, `Session.to_dict`/`from_dict` at 85–119, `_votes_fit` 287, `_write_session_csv` 324–328, `vote` 559, `ranking` 645, `quiz_result` 657, `results` 680)
- Modify: `src/simple_ars/players.py` (`record_round`, `ranking`, `fastest`)
- Test: `tests/test_state.py`, `tests/test_players.py`, `tests/test_resume.py`

**Interfaces:**
- Consumes: `Question.multi`, `.answers`, `.is_quiz` and `.is_correct` from Task 1.
- Produces:
  - `Vote.options: list[int] | None = None` (sorted).
  - `Engine.vote(q, *, device_id, session_id, option=None, options=None, text=None, ip=None)`.
  - The `vote` event has `options=[…]` instead of `option` for multi votes.
  - Player record entries gain `"options": [...]` only for multi votes.
  - `Players.ranking(question_ids, answers: dict[str, int | tuple[int, ...]] | None)`: a tuple value means exact-set match.
  - `Players.fastest(s, n, *, correct: Callable[[Vote], bool] | None = None)` replaces the `option=` filter. `app.py` passes `lambda v: q.is_correct(v.option, v.options)` when `q.is_quiz`.
  - `Engine.quiz_result` for multi returns `answer` as the correct options joined with `", "`, each prefixed `"A · "` when lettered (a picture-only option is just its letter). There is no `letter` key for multi. In math files, `answer_rich` holds the same as segments with `{"t": ", "}` separators.

- [ ] **Step 1: Write failing tests:**
  - `test_multi_vote_counts`: three votes `[0,2]`, `[2]`, `[0,1,2]` → `results == {"counts": [2,1,3]}`, `len(s.votes) == 3`.
  - `test_multi_vote_rejects_bad_payloads`: each of `options=[]`, `[0,0]`, `[True]`, `["0"]`, `[0,9]`, `option=0` on a multi question, and `options=[0]` on a single one raises `VoteError("invalid")`.
  - `test_multi_vote_event_and_csv`: the event has `options == [0,2]` and no `option` key. In the `answers.csv` row, `answer == "Red; Blue"`, `option == "1;3"` and `correct == "yes"` when `answers == (0,2)`.
  - `test_state_json_has_no_options_key_for_single_choice`: `"options" not in` any single-choice vote dict in `Session.to_dict()`.
  - `test_resume_old_votes_without_options` (`tests/test_resume.py`): a `state.json` written in today's format resumes with votes intact. A multi vote round-trips `options`.
  - `test_reload_single_to_multi_ends_round`: hot-reloading a voting single question into `select: many` ends the round ("votes were not kept"), and back again does the same.
  - `test_multi_ranking_exact_match_only` (`tests/test_players.py`): with answers `{"q1": (1,)}`, an entry `[1]` scores 1 and `[0,1]` scores 0. With `{"q1": (0,2)}`, `[0,2]` scores 1.
  - `test_fastest_multi_exact_only`: only exact-match votes are listed.
  - `test_quiz_result_multi`: wrong ticks give `correct False` and `answer == "Red, Blue"`. A lettered question gives `"A · Red, C"` for a picture-only C.

- [ ] **Step 2: Run** `uv run pytest tests/test_state.py tests/test_players.py tests/test_resume.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** The `vote` validation for multi: `isinstance(options, list)`, 1 ≤ len ≤ len(q.options), every entry an `int` and not a `bool`, in range, no duplicates. Store it sorted. `Session.to_dict` drops the `options` key when it is `None`. `_votes_fit`: a multi question needs every vote to have `options` in range, and a single question needs `options is None`. `Engine.ranking` passes `q.answers` (tuple) for multi quiz questions and `q.answer` for single ones, and uses `q.is_quiz`. Replace the remaining `q.answer is None` checks in `quiz_result` with `not q.is_quiz`.

- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all PASS.

- [ ] **Step 5: Commit.** Subject: "Select-all questions take several ticks per phone and score a point only for an exact match".

### Task 3: API, phone page, presenter page

**Files:**
- Modify: `src/simple_ars/app.py` (vote endpoint near 374, presenter state 575–600, the phone's question JSON builder that calls `quiz_result` near 337)
- Modify: `src/simple_ars/static/audience.js` (`renderForm`, near 398), `src/simple_ars/static/present.js` (choice bars near 550, `eyebrowNode`/title area, view key at 346), `src/simple_ars/static/app.css`, `src/simple_ars/static/audience.css` (only if needed), `src/simple_ars/i18n.py`
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `Engine.vote(..., options=)`, `Question.multi/.answers/.is_quiz`, `Players.fastest(correct=)`.
- Produces (JSON):
  - The question dict (presenter and phone) gets `"multi": true` only for multi questions.
  - `quiz` is `q.is_quiz`.
  - After Stop, a multi quiz sends `"answers": [0, 2]` in place of `"answer"`.
  - The vote body accepts `"options": [...]`.

- [ ] **Step 1: Write failing tests** in `tests/test_api.py`:
  - `test_vote_options_api`: POST `{"session_id", "options": [0, 2]}` → 200. A second POST gives 409 `already_voted`, and `{"options": "x"}` gives 400 `invalid`.
  - `test_question_json_multi_flag`: the multi question JSON has `multi: True`, and a single question's JSON has no `multi` key.
  - `test_presenter_answers_after_stop_multi`: after Stop, `question["answers"] == [0, 2]` and `"answer" not in question`.
  - `test_phone_you_multi`: the phone state `you.answer == "Red, Blue"`.
  - `test_single_choice_json_unchanged`: the presenter state JSON for `questions/sample-quiz.yaml` question 1 has the same keys as before (a snapshot of the key set taken before this change).

- [ ] **Step 2: Run** `uv run pytest tests/test_api.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement the server side.** Pass `options=data.get("options")` to `engine.vote`, and in `fastest`, filter by `q.is_correct` when `q.is_quiz`. Add `"select_all": ("Select all that apply", "可複選")` to `i18n.py`.

- [ ] **Step 4: Implement the phone.** In `renderForm`, when `q.multi`:
  - `selected` becomes a `Set` of indexes, and tapping an option toggles its `aria-pressed`.
  - Send stays disabled while the set is empty (or `needName`).
  - `send.onclick = () => submit({ options: [...selected].sort((a,b)=>a-b) }, send)`.
  - A `select_all` hint line goes above the options. This is my call, beyond the spec: phones also need to know they can tick several.
  - `submit` keeps the ticks on a retry. Reset `selected` to `null`/an empty set exactly where single choice resets it today.

- [ ] **Step 5: Implement the presenter.**
  - For `q.multi`, show the `select_all` line under the title (styling like the subtitle, smaller).
  - The correct mark at line 550 uses `q.answers ? q.answers.includes(i) : q.answer === i`.
  - Bar percentages divide by the session `count` (voters). Check that the existing code already does this, and change it if it divides by the sum of counts.
  - Add `q.multi` to the view key at 346.

- [ ] **Step 6: Run** `uv run pytest -q`. Expected: all PASS. Check the audience page size: `wc -c src/simple_ars/static/audience.{html,css,js}` must total under 51200.

- [ ] **Step 7: Browser check.** Run `uv run simple-ars questions/sample-quiz.yaml --no-tunnel` (after Task 5 adds a select-all question there, or use a scratch file in the scratchpad). On a phone-sized Playwright page:
  - Tick two options, untick one, then untick the other: Submit is disabled.
  - Tick again and send: the presenter shows the bars, with the percentages of voters.
  - Stop: both correct options are marked, and the phone shows its own result with both answers.

  Take screenshots in light theme and check zh-TW with `sample-quiz.zh-TW.yaml`.

- [ ] **Step 8: Commit.** Subject: "Phones tick every option that applies and press Send; the presenter shows "Select all that apply" and marks every right answer".

### Task 4: Report

**Files:**
- Modify: `src/simple_ars/report.py` (`Round`, `load_run` near 318, summary data near 372, choice section near 678)
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `Question.multi`, `Question.answers`.
- Produces: `Round.multi: bool = False`. When true, the summary item gets `"select_all": true`.

- [ ] **Step 1: Write failing tests:**
  - `test_report_select_all_line`: a run with a multi question renders HTML containing `"Select all that apply"`, and its bar percentages use `total` voters (3 voters with counts `[2,1,3]` show `67%`, `33%`, `100%`).
  - `test_report_summary_marks_select_all`: the AI summary data item has `select_all: True`, and single choice has no such key.

- [ ] **Step 2: Run** `uv run pytest tests/test_report.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement.** Add `"select_all": ("Select all that apply", "可複選")` to the report's strings, show it under the subtitle of a multi round, and set `item["select_all"] = True`. Add one sentence to `SUMMARY_PROMPT`: for a select-all question, counts are per option and can add up to more than the number of voters.

- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all PASS.

- [ ] **Step 5: Commit.** Subject: "Report: select-all questions say so, and their percentages are of the people who answered".

### Task 5: Samples, skill rules, docs, website

**Files:**
- Modify: `questions/sample-quiz.yaml`, `questions/sample-quiz.zh-TW.yaml` (add one select-all quiz question each, with `answer: [..]`)
- Modify: `.claude/skills/make-ars-questions/rules.md`:
  - the key table: `select`, list `answer`
  - a correct example and a wrong one (an empty list, a repeated option, `select` on a text question)
- Modify: `.claude/skills/make-ars-questions/SKILL.md`. Samson asked for this, 2026-12-14: the skill must follow every new question kind.
  - Step-by-step step 4 ("choice or open text") also offers "pick one or tick all that apply".
  - "For a party or quiz the correct answer" becomes "the correct answer, or answers".
  - The drafting advice says to use select-all when several options can be right, and never to invent the correct set about real people.
  - No new sample file is added to the skill's sample list: ask Samson first.
- Modify: `site/question-file.html`, `site/zh-tw/question-file.html` (the `answer` entry, a new `select` entry)
- Modify: `docs/decisions.md` (add Q53, linking the spec), `docs/design-plan.md` (the choice question/vote API section: `options`), `CHANGELOG.md` (`## Unreleased` line), `README.md` (one line where question types are listed, if it lists them), `docs/questions.sample.yaml` (only if it documents every key)
- Test: `tests/test_make_ars_questions_skill.py`, `tests/test_site.py`

- [ ] **Step 1: Run** `uv run pytest tests/test_make_ars_questions_skill.py::test_rules_mention_every_key -q`. Expected: FAIL, because `select` is not mentioned yet.

- [ ] **Step 2: Write the docs and samples.**
  - Q53 text: the spec's decisions in a few lines.
  - Wording in rules.md and the website: "`select: many` lets each guest tick every option that applies. More than one `answer` does the same by itself. Points only for exactly the right set."
  - The zh-TW page uses 「可複選」 and Traditional Chinese throughout.

- [ ] **Step 3: Run** `uv run pytest -q` and `uv run simple-ars --check questions/sample-quiz.yaml` and `uv run simple-ars --check questions/sample-quiz.zh-TW.yaml`. Expected: all PASS, and both OK lines include `1 select-all`.

- [ ] **Step 4: Re-run the site screenshots only if a sample used in them changed** (`tools/site/demo.*.yaml` are separate, so most likely no change).

- [ ] **Step 5: Commit.** Subject: "Docs, website and quiz samples explain select-all questions".
