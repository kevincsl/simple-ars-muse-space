# Select-all-that-apply choice questions — design

Date: 2026-12-14. Status: approved by Samson in conversation; to be recorded as decisions.md Q53.

## Why

Presenters asked for choice questions where a guest ticks every option that applies: quizzes with
more than one right answer, and polls such as "Which of these tools do you use?" that have no right answer.

## Goals

- A choice question can take several options per guest.
- Quiz version: `answer:` lists more than one option.
- Poll version (no right answer): `select: many`.
- Scoring is all or nothing: one point only when the ticked set equals the answer set exactly.

## Non-goals and anti-goals

- No partial credit, no fractional points.
- No new question type, and nothing for text questions or scoreboards.
- Files without select-all must produce byte-identical pages, API data, events, `state.json`, CSVs and report
  (the rule themes, pictures and math already follow).
- Votes stay final: one submission per device per session, as today. Phones still never show counts (Q7), apart
  from the guest's own quiz result (Q35).

## Question file

- `answer: [1, 3]`: a list of 1-based numbers or exact option texts (the same rules as a single `answer`). A list
  with two or more entries makes the question select-all.
- `select: many`: makes a choice question select-all with or without `answer`. With `select: many`, a single
  `answer: 2` (or `[2]`) means the one correct set is {2}.
- The only allowed value of `select` is `many`. `select:` or a list `answer` on a text question or scoreboard is
  an error, and so are duplicates, an empty list and out-of-range entries. Picture-only options are given by number, as today.
- `--check` reports select-all questions like any other. `/make-ars-questions` and the question-file reference
  pages (`site/question-file.html`, `site/zh-tw/question-file.html`) explain both keys.

## Approaches (storage of the vote)

- **A. Chosen:** a select-all vote stores `options: [0, 2]` (sorted, no duplicates). Every other vote keeps
  `option: 2` as today. Old runs still `--resume`, and files without select-all write the same data as before.
  The cost is a few code paths that branch on which field a vote has.
- B. Every choice vote stored as a list: one way to count, but it changes events, `state.json` and `answers.csv`
  for everyone and needs a resume converter. Rejected.
- C. A separate `type: multi`: duplicates the choice code. Rejected.

## Behaviour

- **Vote API:** a select-all question takes `options: [int, …]`: at least one entry, each in range, no
  duplicates. Anything else gets `invalid`, and so does a single `option` sent to it. A non-select-all question
  refuses `options`. The `vote` event carries `options` instead of `option`.
- **Phone:** tick boxes (same look as the option buttons, with a checked state), then one Submit button that
  stays disabled until at least one box is ticked. After Submit it shows the usual "voted" screen. Pictures,
  letters and math work as for single choice. Size budget (<50 KB) still holds.
- **Phone own result (quiz):** correct or not, the right answers (all of them, with letters when the question
  is lettered), time, and place and points in named files.
- **Presenter:** a short line under the title, "Select all that apply" / 「可複選」. Each bar is the share of
  voters who ticked that option, so the bars may add up to more than 100%. The count line shows voters, not
  ticks. After Stop a quiz marks every correct option. `hide_results` and quiz hiding while voting work as today.
- **Scoring:** `players.ranking` treats a select-all answer as correct when the ticked set equals the answer
  set. Ties and time are unchanged. The podium lists only exactly-correct guests.
- **CSVs:** in `answers.csv`, a select-all vote has `answer` as the ticked option texts joined with `; `,
  `option` as the 1-based numbers joined with `;` (e.g. `1;3`), and `correct` as yes/no by exact match.
  The `sessions.csv` `results` field keeps per-option counts, and `total` stays the number of voters.
- **Report:** bars as on the presenter (share of voters), plus the "Select all that apply" line. The AI
  summary input says the question allowed several picks.
- **Resume:** `state.json` round-trips `options`.

## Left to the builder

- The exact names in the session summary/API (`multi: true` on the question JSON for pages).
- The tick-box styling within the existing audience CSS.
- Test layout. Add a sample question in `questions/sample-quiz.yaml` (and the `.zh-TW.yaml`), and a poll one in
  `questions/sample.yaml` only if it keeps that file simple. Ask Samson before adding it to the skill's samples.
- Changelog line under `## Unreleased`, decisions.md Q53, README and website wording.
