# Open-ended answering, answer list and keeping a question's round — design

Date: 2026-12-17. Asked for by Samson after a real talk the same day.

## Why

Samson wants a "Any questions?" moment in a talk: the audience sends questions from their phones while the
presenter talks, the projector lists them as they arrive (newest first, or kept in an AI order such as "most
people asked something like this first"), the presenter scrolls through and answers them. Today this cannot
be done:

- A vote has to be started with Start Vote; the only "opens by itself" form, `time_limit: [0, N]`, always
  stops after N seconds.
- A text question shows a word cloud while voting. The answers themselves are only shown after Stop, through
  [Show answers], and `sort_answers` only runs once, after Stop. A cloud of questions is meaningless.
- One answer per phone per round. A person with a second question has nowhere to put it.
- Going away from a question and back (an accidental Previous after Stop is easy) starts a fresh, empty round,
  so the collected questions vanish from the screen.

Success: in one question-file item the presenter gets a page that opens by itself, collects many questions per
person without a time limit, lists them live (optionally AI-ordered while it runs), and still shows them after
an accidental Previous/Next.

## Goals

1. **Open-ended answering via `time_limit`.** An answer time of `0` means "no time limit":
   - `time_limit: [0, 0]`: voting opens the moment the question is reached; it runs until Stop Vote.
   - `time_limit: [R, 0]` (R 1–60): reading time R, then voting opens by itself and runs until Stop Vote.
   - `[0, N]` / `[R, N]` with N 5–600: unchanged (Q38/Q39).
   - A single number `time_limit: 0` is an error (a single number means "answer time after Start"; 0 would
     equal leaving the key out). The message says to write `[0, 0]` for "opens at once, no limit".
   - A question with answer time 0 is **not** a speed round: no "speed round" label, no "Next: Quick-fire"
     wording for `[0, 0]` (the button may say what will happen in plain words; builder's call on the exact
     label, en + zh-TW), no countdown on either screen. `[R, 0]` shows the reading countdown as quick-fire
     does today, then no answer countdown.
   - No deadline is stored (`deadline: null`); `check_deadline` never stops it.
   - Usable on choice and text questions alike (as `time_limit` is today).
2. **`word_cloud: false`** (text questions only; default `true`). While voting and after Stop the projector
   shows the answers as a scrolling list instead of a cloud:
   - Without `sort_answers`: newest first, so the list visibly moves as answers arrive.
   - With `sort_answers`: the AI order (see 4).
   - With `hide_results: true`: only the count while voting, as today; the list after Stop.
   - `word_cloud: true` (or no key) keeps today's behavior byte for byte.
   - An error on choice questions, scoreboards and pages.
3. **`multiple: true`** replaces `select:` and is shared by choice and text questions (default `false`):
   - Choice: exactly today's `select: many` (select-all: tick several options; Q53). `answer: [1, 3]` still
     implies it, as today.
   - Text: one device may send any number of answers in a round. Each send is a separate answer. A sent answer
     can't be edited or withdrawn. The phone clears the box after each send and says how many it has sent
     ("Sent 3. You can send another." / zh-TW equivalent); it never shows the sent texts back. The usual
     per-device and per-IP rate limits apply.
   - Works with or without `word_cloud` (no forced combination).
   - `select:` becomes a **retired key**: loading a file that has it is an error whose message says to write
     `multiple: true` instead (`RETIRED_KEYS`). No backward compatibility (Samson: few users, he will tell them).
4. **Live AI sorting for list questions.** With `word_cloud: false` and `sort_answers`, the sort also runs while
   voting: a new sort call when there are answers the last sort didn't cover, at most one call in flight and at
   least 20 s after the previous call started; plus the final sort on Stop as today. Answers that arrived after
   the last sort are shown above the sorted ones, newest first (my call: keeps the list "alive"; they drop into
   place at the next sort). Uses the existing sort model, prompt and sanitizer (`sorting.py`,
   `Grouper.sort_once`); the picked highlight and brief work as today. On `word_cloud: true` questions sorting
   stays Stop-only.
5. **Returning to a question shows its last round** (all question types; replaces Q8's "the screen always starts
   empty" and the "arriving always creates a new session" rule):
   - Previous/Next onto a question that already has a round from this run brings that round back as it was left
     (idle or stopped, with its votes, grouping, sorting and hidden terms/answers). Only Clear Vote starts a new
     round. (Voting/reading can't be left — Prev/Next are refused then — so a kept round is never mid-vote.)
   - A kept round that has been opened (stopped) is **not** restarted by `time_limit: [0, 0]` / quick-fire on
     arrival. A kept round that was never opened (idle) behaves as a fresh arrival: Next starts quick-fire
     reading / `[0, 0]` voting as today; Previous starts nothing for `[R>0, N]` (Q39 unchanged) but **does**
     open `[0, 0]` (no countdown, so nothing can surprise the presenter).
   - A same question asked again at the end of a talk (before/after comparison) now needs Clear, or two items
     with different ids.
6. **One AI moderation switch: `ai_moderation`** (top level, default `true`) replaces `name_check` (Samson:
   checking names but not answers, or the other way round, makes no sense in one talk).
   - On: named runs check names as today (Q46's `name_check: true`); text answers are moderated by the grouping
     pass as today, on cloud and list questions alike. In list mode an answer is shown on the projector only once
     a grouping pass has covered it (a whole sentence on the projector can't be taken back); the list shows how
     many are waiting ("3 being checked" / zh-TW equivalent). When no AI is available, or grouping has given up
     for the round (`MAX_FAILURES`), answers are shown at once, so nothing gets stuck.
   - Off: no AI name calls (names as typed, as `name_check: false` today), and no answer is ever hidden by the
     AI (cloud or list); list answers appear the moment they arrive. Grouping still runs for cloud terms and
     report themes; whether its prompt drops the moderation part or its `hidden` result is ignored is the
     builder's call.
   - `name_check:` becomes a retired key: an error whose message says to write `ai_moderation: false`.
   - Unlike `name_check`, the key matters in anonymous files too (answers), so no "ignored here" warning.
   - The presenter can hide and unhide one answer in the list by tapping it (like tapping a cloud term today).
   - The live sort (goal 4) orders only answers that can be shown; how the one AI call slot is shared between
     grouping and the 20 s sort is the builder's call, as long as moderation of new answers is not starved.

7. **Keyboard and clicker control on the presenter page** (Samson, 2026-12-17; reverses Q17 "No keyboard or
   clicker shortcuts", which was decided before any real talk):
   - → and PageDown: Next. ← and PageUp: Previous (most presentation clickers send PageDown/PageUp, some ←/→).
   - Enter: Start Vote when idle, Stop Vote while voting, Start now while a quick-fire question is being read.
   - ↑ / ↓: scroll the answer list (goal 2) and the [Show answers] list.
   - Clear has no key.
   - Guards against accidental input: keys held down (auto-repeat, `event.repeat`) are ignored; after a key sends
     an action, no further action key is taken until the presenter page has the new state from the server (so a
     double Enter can't Start then Stop); keys with a modifier (Ctrl/Cmd/Alt) are left to the browser. The server
     rules stay the only real gate (e.g. ←/→ while voting do nothing, as the buttons do).
   - The keys send the same actions as the buttons; nothing new on the server.
   - Explained in both user manuals (`docs/user-manual.md`, `docs/user-manual.zh-TW.md`), with a line about
     clickers; also on the website if it lists presenter controls (builder checks).
   - Also update `docs/product-plan.md` (non-goals and "Accidental taps" row) and Q17 in decisions.md.

## Non-goals

- More than one open vote at a time, or switching questions while a vote is open (Samson: meaningless).
- Editing, withdrawing or upvoting sent answers; showing other people's answers on phones (Q7 stands).
- A separate `type: qa` question type.
- Shared scrolling between the projector and a phone showing the presenter page: each page scrolls on its own
  (Samson projects the phone itself via AirPlay, he doesn't use it as a remote).
- Reopening a stopped round. An accidental Stop ends the vote, as for every other question (Samson). Stop stays:
  it is the reveal moment (hide_results, quiz answer, final sort); merging it into Next was considered and
  rejected.
- Changes to the console (item 3 of Samson's list — past runs and re-making reports — is a separate design).

## Anti-goals

- Files that use none of the new keys must behave as before, except the deliberate change in 5, and keep their
  `state.json`, `events.jsonl`, `answers.csv` layout (as Q53 did for `options`).
- No new mutually exclusive options (Samson). Combinations that make sense must just work.
- No user text through HTML parsing (`textContent` only); English / Traditional Chinese (Taiwan) only.

## Approaches considered

- **A. Extend the existing keys (chosen).** Answer time 0 in `time_limit`, `word_cloud: false`, `multiple:` on
  the existing text/choice questions. Reuses the state machine, grouping, sorting, hiding and reports; each key
  is also useful on its own (e.g. a list of short answers in class).
- **B. A new `type: qa`.** Clean on paper, but redoes most of the text question (collecting, moderation,
  hiding, sorting, report) and the pieces would not be usable elsewhere. Rejected.
- **C. Separate keys** (`start: auto`, `show: list`, `answers: many`). Rejected by Samson: `start: auto` would
  exclude `time_limit`; `answers` is too close to the quiz key `answer`; `select` and a text-only key would be
  two names for one idea.

## Constraints

- Polling only, one process, all state behind the engine lock; presenter actions keep `session_id` / 409 rules.
- Kept rounds must survive `--resume` (state.json), and the report must still list each round once.
- `sessions.csv`/`answers.csv` rows: a kept round must not be written twice. When it gets written (on leaving,
  on Clear, at shutdown) is the builder's call, but the result after a normal Ctrl-C must hold every round
  exactly once, with all its answers.
- Audience page stays < 50 KB, one CSS + one JS module.
- Hot reload is not built; `--resume` with a changed file must still drop a kept round whose votes no longer fit
  (`_votes_fit`), as today for the live round.

## Documents and other places to update

- `docs/decisions.md`: new entries for open-ended `time_limit`, `word_cloud`, `multiple` (retiring `select`,
  amending Q53), `ai_moderation` (retiring `name_check`, amending Q46), live sorting (amending Q32), and keeping rounds (amending Q8 and the session rule in
  design-plan §); CLAUDE.md summary line.
- `docs/design-plan.md`, user manuals (en, zh-TW), README, `site/question-file.html` and
  `site/zh-tw/question-file.html`, samples and `docs/questions.sample.yaml` (every `select:` → `multiple:`, every `name_check:` → `ai_moderation:`),
  `tools/site/demo.*.yaml`, `tools/pictures_check.py`, tests.
- `/make-ars-questions` skill: `SKILL.md` and `rules.md` (memory: the skill follows question types).
- A sample for the Q&A use: my call is to add it to an existing sample (e.g. the end of `sample.yaml` /
  `.zh-TW.yaml`) rather than a new file; Samson to confirm when reviewing.
- `CHANGELOG.md` `## Unreleased`: a hand-written line saying `select:` is now `multiple: true`.
- **Console follow-up (separate console change, after the core release):** the console's question editor
  (`console/src/simple_ars_console/static/js/editor.js`) writes `name_check` and `select`, so sets it saves would
  fail to load on the new core. The console must switch to `ai_moderation` / `multiple`, show the new keys
  (`word_cloud`, `multiple` on text, `[R, 0]`), and raise `MIN_CORE_VERSION`. Until that console release, a
  console user who updates the core gets errors on such sets; the core release notes must say so.
- **Not touched, reported to Samson:** `docs/muse-space/` uses `select:` (and possibly `name_check:`) (specification, build procedure,
  `reference/relay.py`); Muse must change its own files. `console/` mentions `select` (and possibly `name_check`) in its decisions and
  `tools/ui_check.py`; that is a separate console change after the core release.

## Left to the builder

- How several answers per device are stored (today `Session.votes` is keyed by device id), as long as the
  layouts of files without `multiple: true` text questions stay as they are.
- Where kept rounds live in memory and in `state.json`; when their CSV rows are written.
- The list's look on the 1280×720 stage (Course Deck tokens, light theme), how it scrolls (mouse wheel, touch,
  the presenter-on-phone layout of Q48), and how the "new since last sort" answers are set apart, if at all.
- Exact wording of new labels and error messages (en + zh-TW).
