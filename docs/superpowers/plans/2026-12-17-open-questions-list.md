# Open-ended answering, answer list, kept rounds and keyboard control — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A question can open by itself with no time limit, a text question can list its answers live instead of a word cloud (optionally AI-sorted while it runs), one person can send several answers, one `ai_moderation` switch covers names and answers, returning to a question shows its last round, and the presenter page takes keyboard and clicker keys.

**Architecture:** Everything extends the existing engine (`state.py`), question loader (`questions.py`), AI scheduler (`grouping.py` `Grouper`), API (`app.py`) and the two pages (`present.js`, `audience.js`). No new question type, no new process, polling only. Files that use none of the new keys keep their data layouts, except that `state.json` gains the kept rounds.

**Tech Stack:** Python 3.12, FastAPI, pytest; plain ES modules, no build step; Playwright for the browser check.

**Spec:** `docs/superpowers/specs/2026-12-17-open-questions-list-design.md` (read it first; this plan argues from it).

## Global Constraints

- Polling only; all engine state behind the one `asyncio.Lock`; presenter actions keep the `session_id` / `409 stale|not_allowed` rules.
- User text only through `textContent` / `createTextNode`, never HTML parsing.
- UI and docs: English or Traditional Chinese (Taiwan) only; every new UI string in both (`i18n.py`).
- Audience page stays < 50 KB, one CSS + one JS module; no work while `document.hidden`.
- No icons/emoji on the presenter stage (the ✕ on chips already exists; reuse that pattern only).
- Never edit anything under `docs/muse-space/`. Never edit the console in this plan.
- Files without the new keys: `events.jsonl`, `answers.csv`, `sessions.csv` layouts unchanged; vote dicts in `state.json` unchanged (`_vote_dict`).
- Retired keys are errors: `select:` → "select is no longer used: write `multiple: true`"; `name_check:` → "name_check is no longer used: write `ai_moderation: false` to turn off the AI checks" (exact wording may be polished, the replacement key must be named).
- `time_limit` answer seconds: `0` (no limit) or 5–600; reading 0–60; single number stays 5–600.
- Live sort: at most one AI call in flight; a live sort call starts ≥ 20 s after the previous sort call started.
- Commit after each task with a plain-words subject (it becomes a changelog line); stage files by name; never push.

## Review Focus

1. **A phone retries a text answer after a lost response on a `multiple: true` question** → the answer is stored once (Task 2: `send_id` dedupe test).
2. **`--resume` of a run with kept rounds and several answers per device** → the same answers, in the same order, come back for both the live and the kept rounds; a kept round whose question changed is dropped (Task 4 resume test).
3. **Named run, `multiple: true` text question** → the guest gets one round record / one podium entry, timed by their first answer (Task 2 players test).
4. **`ai_moderation` on, grouping fails 3 times during a list round** → the waiting answers appear instead of staying "being checked" forever (Task 5 test).
5. **Enter pressed on a stopped question, or ←/→ while voting** → nothing happens (never Clear, never a refused-then-retried move); a held key moves one question only (Task 8 browser check).

---

### Task 1: Question-file keys

**Files:**
- Modify: `src/simple_ars/questions.py` (`TOP_KEYS`, `QUESTION_KEYS`, `RETIRED_KEYS`, `Question`, `QuestionFile`, the `time_limit` / `select` parsing near lines 400–435, top-level `name_check` near 238)
- Modify: `src/simple_ars/state.py` (`names_unchecked`, `show_unchecked_names`, `_write_names` use `qfile.ai_moderation`), `src/simple_ars/grouping.py:433` (`wanted_names`)
- Modify every file that writes `select:` or `name_check:`: `questions/*.yaml` samples (both languages), `docs/questions.sample.yaml`, `tools/site/demo.*.yaml`, `tools/pictures_check.py`, `tests/conftest.py` (`MULTI`, `engine_no_check`), other tests that contain them (`git grep -n "select: many\|name_check" -- tests tools questions docs/questions.sample.yaml`)
- Test: `tests/test_questions.py`

**Interfaces:**
- Produces: `Question.multi: bool` (now set by `multiple: true` on choice **and** text), `Question.word_cloud: bool = True`, `Question.read_time`/`time_limit` with `time_limit=None` meaning no limit when `read_time` is set, `Question.opens_now -> bool` (`read_time == 0 and time_limit is None`), `Question.speed_round` now `read_time == 0 and time_limit is not None`, `QuestionFile.ai_moderation: bool = True` (field `name_check` removed).

- [ ] **Step 1: Write failing tests in `tests/test_questions.py`**

```python
def test_multiple_true_on_choice_is_select_all(): q = load("multiple: true", options=[A,B,C]); assert q.multi
def test_multiple_true_on_text(): assert load_text("multiple: true").multi
def test_multiple_must_be_bool(): errors contain "multiple must be true or false"
def test_select_is_retired(): errors contain "multiple: true"
def test_name_check_is_retired(): errors contain "ai_moderation: false"
def test_ai_moderation_default_true_and_false(): qf.ai_moderation is True / False; no warning in an anonymous file
def test_word_cloud_false_on_text(): q.word_cloud is False
def test_word_cloud_on_choice_is_error(): errors contain "word_cloud is only for text questions"
def test_time_limit_0_0(): q.read_time == 0 and q.time_limit is None and q.opens_now and not q.speed_round
def test_time_limit_r_0(): [10, 0] → read_time 10, time_limit None, quick_fire, not opens_now
def test_time_limit_single_zero_is_error(): error text mentions "[0, 0]"
def test_time_limit_answer_1_to_4_still_error(): [0, 3] is an error
def test_answer_list_still_implies_multi(): answer: [1, 3] → multi, answers (0, 2)
```
(Write them with the file's existing helpers; the lines above give name and assertion.)

- [ ] **Step 2: Run** `uv run pytest tests/test_questions.py -q` — the new tests fail.
- [ ] **Step 3: Implement.** `multiple` replaces `select` in `QUESTION_KEYS` and the page "pages have no …" list; `word_cloud` added there too (error on choice/scoreboard, ignored like others on pages). `_whole(value[1], 5, 600)` becomes "0 or 5–600". Remove the "ignored here" warning. Rename `name_check` → `ai_moderation` in `state.py` and `grouping.py`; `names.csv` keeps writing `off` when `ai_moderation` is false.
- [ ] **Step 4: Migrate** every `select: many` → `multiple: true` and `name_check: false` → `ai_moderation: false` in the files listed above (samples' comment headers too). Run `uv run simple-ars --check` on every changed sample: each prints its OK line.
- [ ] **Step 5: Run** `uv run pytest -q` — all pass.
- [ ] **Step 6: Commit** — "Question files: `multiple: true` replaces `select: many` and also works on text questions; `ai_moderation` replaces `name_check`; `word_cloud: false`; `time_limit` answer 0 means no time limit"

### Task 2: Several answers per person (engine, API)

**Files:**
- Modify: `src/simple_ars/state.py` (`Session.from_dict`, `vote`, `has_voted`, new `sent_count`, new `Session.first_votes`), `src/simple_ars/players.py` (`record_round` line ~112, `fastest` line ~146), `src/simple_ars/app.py` (`q_state` body, `q_vote` passes `send_id`)
- Test: `tests/test_state.py`, `tests/test_players.py`, `tests/test_api.py`, `tests/conftest.py` (new fixture `engine_multi_text`: q2 text with `multiple: true`)

**Interfaces:**
- Produces: `Engine.vote(..., send_id: Any = None)`; `Engine.sent_count(q, device_id) -> int`; `Session.first_votes() -> dict[str, Vote]` (device id → its first vote, insertion order); state API field `"sent": n` on `multiple: true` text questions (instead of relying on `has_voted`, which stays `False` there so the form keeps showing); vote body field `send_id` (string, 1–40 chars) **required** on such questions, else `400 invalid`.
- Storage: further answers of a device are stored under the key `f"{device_id}#{n}"` (n = 2, 3, …) in `Session.votes`; `Vote.device_id` stays the real id; `from_dict` rebuilds the same keys by counting per device in list order. Duplicate `send_id` per (session, device) returns ok without storing (kept in an in-memory set on the Session, not saved).

- [ ] **Step 1: Write failing tests**

```python
def test_multi_text_accepts_several_answers(engine_multi_text): three votes, send_ids s1 s2 s3 → engine.text_answers(s) == [t1, t2, t3]; sent_count == 3
def test_multi_text_same_send_id_counts_once(...): vote twice with send_id "s1" → one answer, no error
def test_multi_text_needs_send_id(...): VoteError("invalid")
def test_single_text_still_already_voted(engine): second vote → VoteError("already_voted")
def test_multi_text_resume_keeps_keys_and_order(...): Session.from_dict(s.to_dict()) has the same keys and text_answers
def test_multi_text_rate_limited_after_10_per_minute(...): 11th → VoteError("rate_limited")
# test_players.py
def test_record_round_counts_a_guest_once_with_several_answers(...): entries keyed by device id, timed by the first answer
def test_fastest_lists_a_guest_once(...)
# test_api.py
def test_state_reports_sent_count_on_multi_text(...): body["sent"] == 2, body["has_voted"] is False
```

- [ ] **Step 2: Run** `uv run pytest tests/test_state.py tests/test_players.py tests/test_api.py -q` — new tests fail.
- [ ] **Step 3: Implement** as in Interfaces. `answers.csv` rows already come from `_text_votes`, so each answer gets its own row with the real device id.
- [ ] **Step 4: Run** `uv run pytest -q` — all pass.
- [ ] **Step 5: Commit** — "Text questions with `multiple: true` take several answers from each person"

### Task 3: Several answers on the phone

**Files:**
- Modify: `src/simple_ars/static/audience.js` (`render` key line ~333, the voting branch ~340, `renderForm` text part ~448, `submit` ~470), `src/simple_ars/i18n.py`
- Test: `tests/test_api.py` (audience page size stays < 50 KB — extend the existing size test if there is one, else add it)

**Interfaces:**
- Consumes: state field `sent`, vote body `send_id` (Task 2).
- Produces: UI strings `sent_n` ("Sent {n}. You can send another." / 「已送出 {n} 則，可以再送」) and `sent_1` (singular / same Chinese with 1).

- [ ] **Step 1:** On a `multi` text question while voting, always show the text form; after a successful send clear the box, keep focus, and show `sent_n` from the refreshed state. Each send gets a new `send_id` (`crypto.randomUUID()` if present, else time + random); a retry of the same send reuses it.
- [ ] **Step 2:** Run `uv run pytest -q` and check the audience page size test.
- [ ] **Step 3:** Manually with `uv run simple-ars questions/sample.yaml --no-tunnel` (after Task 9 adds the Q&A item, or a scratch file with `multiple: true`): send three answers from one browser; the line reads "Sent 3".
- [ ] **Step 4: Commit** — "Phones can send another answer on `multiple: true` text questions"

### Task 4: Returning to a question shows its last round

**Files:**
- Modify: `src/simple_ars/state.py` (`Engine.__init__` new `self.kept: dict[str, Session]`, `action` next/prev branch, `shutdown`, `snapshot`, `resume`), `src/simple_ars/__main__.py` (resume summary line if it counts sessions)
- Test: `tests/test_state.py`, `tests/test_resume.py`, `tests/test_report.py`

**Interfaces:**
- Produces: `Engine.kept: dict[str, Session]` (question id → its last round when not current); `state.json` key `"kept": [session dicts]`.
- Rules (spec goal 5): leaving a question (Prev/Next) moves its round into `kept` without writing CSV rows or a `session_ended` event; arriving restores `kept.pop(id)` if present (event `session_returned` with `session_id`, `question_id`), else a new round. Restored idle round: Next runs quick-fire/opens-now as a fresh arrival; Previous starts nothing except `opens_now`. Restored stopped round: nothing starts. Clear ends the live round as today (CSV + `session_ended`) and starts a new one. `shutdown` ends the live round and then every kept round (reason `shutdown`), in session-id order. Resume restores `kept`, dropping rounds whose question is gone or whose votes don't fit (`_votes_fit`).

- [ ] **Step 1: Write failing tests**

```python
def test_prev_then_next_brings_back_the_stopped_round(engine): votes and state "stopped", same session id
def test_clear_on_a_returned_round_starts_new(engine): new session id; old one in sessions.csv once
def test_returning_to_opens_now_with_data_does_not_restart(...): state stays "stopped"
def test_previous_onto_untouched_opens_now_opens_voting(...)
def test_previous_onto_quick_fire_starts_nothing(engine_quick): unchanged Q39 rule
def test_shutdown_writes_every_kept_round_once(engine, sink): sessions.csv rows == rounds started, no duplicates
def test_snapshot_and_resume_keep_kept_rounds(...); test_resume_drops_kept_round_that_no_longer_fits(...)
def test_report_lists_a_returned_round_once(tmp_path): via load_run on a run folder made with the real sink
def test_page_returned_to_is_listed_once(...)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_state.py tests/test_resume.py tests/test_report.py -q` — new tests fail.
- [ ] **Step 3: Implement** per the rules above. A grouping/sort call in flight for a round that is moved to `kept` is cancelled as today (the `Grouper` compares `e.session.id`); on return, `wanted()` sees the uncovered answers and runs the final pass again.
- [ ] **Step 4: Run** `uv run pytest -q` — all pass.
- [ ] **Step 5: Commit** — "Going back to a question shows its last round again; only Clear Vote starts a new one"

### Task 5: Moderation gate, per-answer hiding and the list data

**Files:**
- Modify: `src/simple_ars/state.py` (`answers`, `results`, `Session` new `hidden_answers: set[str]`, `to_dict` writes it only when non-empty, `action` new `hide_answer`/`unhide_answer`), `src/simple_ars/app.py` (`presenter_action` passes `data.get("answer")`; `presenter_answers` list mode; `presenter_payload` session field `pending`)
- Test: `tests/test_state.py`, `tests/test_api.py`

**Interfaces:**
- Produces:
  - `Engine.answers(s)` entries gain `"pending": bool` — True when `ai_moderation` is on, AI is available, `s.ai_failures < MAX_FAILURES`, and the answer's index ≥ the last grouping's `covered`. With `ai_moderation` off, `moderated` is always False (the grouping's `hidden` is ignored, for cloud and list alike); `hidden` = moderated or term hidden or id in `hidden_answers`.
  - `Engine.action(action, session_id, term=None, answer=None)`; `hide_answer`/`unhide_answer` need a text question, state ≠ idle, and an existing id `aN`; events `answer_hidden`/`answer_unhidden`.
  - `GET /api/presenter/answers`: pending answers are left out entirely; response gains `"pending": n`; without `sort_answers`, a `word_cloud: false` question lists newest first; with a sort, answers in the sort's `order` first, then the unsorted ones newest first above them (spec goal 4: new ones on top).
  - Presenter state `session.pending` = n for `word_cloud: false` questions; `session.count` = all answers.

- [ ] **Step 1: Write failing tests**

```python
def test_list_answer_waits_for_grouping(...): before set_grouping: pending True and absent from /api/presenter/answers, "pending": 1
def test_list_answer_shown_after_grouping_covers_it(...)
def test_pending_answers_show_after_grouping_gives_up(...): ai_failures = MAX_FAILURES → pending False
def test_no_ai_shows_at_once(...): ai_available False → pending False
def test_ai_moderation_false_ignores_hidden(...): grouping hidden {"a1": "x"} → a1 not moderated, cloud counts it
def test_hide_answer_and_unhide(...); test_hide_answer_unknown_id_not_allowed(...)
def test_hidden_answers_not_in_state_json_when_empty(...): "hidden_answers" not in s.to_dict()
def test_list_newest_first_without_sort(...)
```

- [ ] **Step 2: Run** the two test files — new tests fail.
- [ ] **Step 3: Implement** per Interfaces. `answers.csv` "hidden" column: `yes` also for presenter-hidden answers.
- [ ] **Step 4: Run** `uv run pytest -q` — all pass.
- [ ] **Step 5: Commit** — "Answer lists show an answer only after the AI check; the presenter can hide single answers; `ai_moderation: false` turns every AI check off"

### Task 6: Live sorting for list questions

**Files:**
- Modify: `src/simple_ars/grouping.py` (`Grouper.wanted_sort`, `step`, new `self.last_sort_start`), `src/simple_ars/state.py` (`sort_status`, `set_sorting` stores `covered`)
- Test: `tests/test_grouping.py`

**Interfaces:**
- Consumes: `answers(s)[…]["pending"]` (Task 5).
- Produces: `LIVE_SORT_GAP = 20.0` in `grouping.py`; `s.sorting["covered"]` = how many text answers (by index) the sort saw — written only for `word_cloud: false` questions; `sort_status` on such a question: `None` while there's nothing to sort, `"pending"` when shown answers exist past `covered` and a call is due or running, `"done"` otherwise (also while voting).
- Rules: during voting, a list question with `sort_answers` wants a sort when some shown, unmoderated answer has index ≥ `covered` and `time.monotonic() - last_sort_start ≥ LIVE_SORT_GAP`; when due, it goes **before** grouping (so steady answers can't starve it). After Stop, a final sort runs if any shown answer is past `covered` (after grouping's final pass, as today). Items sent = shown, unmoderated answers only. Cloud questions: unchanged Stop-only behavior.

- [ ] **Step 1: Write failing tests** (fake runner, fake monotonic as the file already does)

```python
def test_live_sort_runs_while_voting_for_list_question(...)
def test_live_sort_waits_20s_between_calls(...)
def test_live_sort_goes_before_grouping_when_due(...)
def test_live_sort_skips_pending_answers(...)
def test_final_sort_after_stop_only_when_new_answers(...)
def test_cloud_question_still_sorts_only_after_stop(...)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_grouping.py -q` — new tests fail.
- [ ] **Step 3: Implement** per Interfaces.
- [ ] **Step 4: Run** `uv run pytest -q` — all pass.
- [ ] **Step 5: Commit** — "AI sorting of an answer list keeps running while people answer"

### Task 7: The answer list on the presenter screen

**Files:**
- Modify: `src/simple_ars/static/present.js` (`build` text branch, `buildText`, `update`, `updateText`, `loadAnswers`, `nextButton`), `src/simple_ars/static/app.css`, `src/simple_ars/i18n.py`, `src/simple_ars/app.py` (`presenter_payload` question entries gain `opens_now`, question gains `word_cloud: false` only when false, `multi` for text)
- Create: `tools/answer_list_check.py` (Playwright, pattern of `tools/info_page_check.py`)

**Interfaces:**
- Consumes: Task 5 API (`pending`, list order, `hide_answer`), Task 6 `sort`.
- Produces: UI strings `checking_n` ("{n} being checked" / 「{n} 則審核中」), `next_opens_now` ("Next: answering opens" / 「下一題：直接開放作答」), and the Previous-onto-opens-now needs no label.
- Behavior: on a `word_cloud: false` question the cloud box holds the answer list instead (no canvas, no side list), in every state except when `hide_results` hides it while voting (count only). The list reloads from `/api/presenter/answers` when `count`, `pending`, `sort` or `hidden_answers` change (not every poll); it keeps the scroll position across reloads; tapping a row hides it (`hide_answer`), hidden ones go under the existing "Hidden" details with tap-to-unhide. The `checking_n` line shows when `pending > 0`. Sorted view keeps the numbering/picked/brief look of today's [Show answers]. The [Show answers] button is not shown for list questions. `nextButton` uses `next_opens_now` when the next item has `opens_now`. No countdown is drawn when `time_left_ms` is null.

- [ ] **Step 1:** Implement the list mode and labels.
- [ ] **Step 2:** Write `tools/answer_list_check.py`: starts simple-ars `--no-tunnel --ai none` on a scratch file (`time_limit: [0, 0]`, `word_cloud: false`, `multiple: true`), sends 30 answers through the API, and checks with Playwright that the presenter list shows 30 rows newest first, scrolls, keeps its scroll after a new answer arrives, that a tap hides a row, and that there is no countdown. Also a phone-layout pass (sideways phone viewport, Q48).
- [ ] **Step 3: Run** `uv run --with playwright python tools/answer_list_check.py` — prints its pass line; `uv run pytest -q` passes.
- [ ] **Step 4: Commit** — "Text questions with `word_cloud: false` list the answers on the presenter screen as they arrive"

### Task 8: Keyboard and clicker keys

**Files:**
- Modify: `src/simple_ars/static/present.js` (one `keydown` listener next to `loop()`; `act` unchanged)
- Modify: `tools/answer_list_check.py` (add the key checks) or create `tools/keyboard_check.py`

**Interfaces:**
- Keys (spec goal 7): `ArrowRight`/`PageDown` → `next`; `ArrowLeft`/`PageUp` → `prev`; `Enter` → `start` (idle), `stop` (voting), `start_now` (reading), nothing in the stopped state, on pages, scoreboards or the title page (→/PageDown still moves on from the title page); `ArrowUp`/`ArrowDown` → scroll the open answer list by one row height. Ignore `event.repeat`, events with `ctrlKey`/`metaKey`/`altKey`, and all keys while `inFlight`. Only send an action the current footer offers (same rule as the buttons, e.g. no Next on the last question, no move while voting/reading). `preventDefault` only for keys that were used.

- [ ] **Step 1:** Implement the listener.
- [ ] **Step 2:** Browser checks: → moves one question; holding → (repeat events) moves one; Enter starts, Enter again (after the state arrives) stops; Enter on stopped does nothing (session id and state unchanged, no Clear); ← while voting does nothing; PageDown works like →.
- [ ] **Step 3: Run** the check — pass line; `uv run pytest -q` passes.
- [ ] **Step 4: Commit** — "The presenter page takes keyboard and clicker keys: arrows or Page Up/Down for Previous/Next, Enter for Start/Stop"

### Task 9: Docs, samples, skill, website

**Files:**
- Modify: `docs/decisions.md` (new Q57 open-ended time_limit; Q58 `word_cloud`; Q59 `multiple` retiring `select`, amending Q53; Q60 `ai_moderation` retiring `name_check`, amending Q46; Q61 live sort, amending Q32; Q62 kept rounds, amending Q8; Q17 reversed with date and reason), `docs/design-plan.md` (session rule, question keys, presenter controls), `docs/product-plan.md` (lines 33, 104, 212), `docs/user-manual.md` and `docs/user-manual.zh-TW.md` (new keys, Q&A recipe, keyboard/clicker section), `README.md`, `site/question-file.html`, `site/zh-tw/question-file.html` (every new/renamed key), `site/index.html` / `site/zh-tw/index.html` (where they mention `select`), `.claude/skills/make-ars-questions/SKILL.md` and `rules.md`, `questions/sample.yaml` + `questions/sample.zh-TW.yaml` (Q&A item at the end: `time_limit: [0, 0]`, `word_cloud: false`, `multiple: true`, a `sort_answers` line), `CHANGELOG.md` `## Unreleased` (hand-written: `select:` → `multiple: true`, `name_check:` → `ai_moderation:`, console users should wait for the next console release before updating the core), `CLAUDE.md` status paragraph.
- Test: `tests/test_site.py`, `tests/test_make_ars_questions_skill.py`, `tests/test_pack_skill.py` (update expectations that mention `select`/`name_check`)

- [ ] **Step 1:** Update the docs. Manuals say what and how, no design reasons; English docs quote screen labels as shown.
- [ ] **Step 2:** `uv run simple-ars --check questions/sample.yaml` and the zh-TW one print OK lines; `uv run pytest -q` passes; `git grep -n "select: many\|name_check" -- . ':!docs/muse-space' ':!console' ':!CHANGELOG.md' ':!docs/superpowers'` finds nothing outside history.
- [ ] **Step 3: Commit** — "Docs, samples and the question-file skill for open-ended questions, answer lists, `multiple`, `ai_moderation`, kept rounds and keyboard control"
- [ ] **Step 4:** Tell Samson (final report, not a file): Muse files that use `select:`/`name_check:` (`git grep -l "select\|name_check" docs/muse-space`), and the console editor follow-up (both break on the renamed keys).
