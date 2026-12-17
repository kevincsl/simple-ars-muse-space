# Results tab: past classes and their reports, and the core's renamed keys (2026-12-17)

Design agreed with Samson on 2026-12-17. Needs the core change in
`docs/superpowers/specs/2026-12-17-finish-runs-and-question-copy-design.md` and the core release that
carries it.

## Why

On 2026-12-17 a teacher's laptop shut down during a class without Stop. Opening the console again, they
could not find that class anywhere (the console only remembers the last class, shows a one-time "lost"
message, and forgets it), and there was no way to make its report. The core now finishes such a run when
the report is made, and keeps a copy of the questions in each run folder; the console needs a place to find
past classes and make their reports.

The same console release must also follow the core's renamed question-file keys (`select` → `multiple`,
`name_check` → `ai_moderation`), or sets saved by the editor no longer load.

## Goals

1. A **Results** tab (「結果」) listing every class run in the console's `runs/` folder, newest first.
2. For each class: open its folder, open its report, and make the report (again), including a class that
   did not stop.
3. The one-time "lost" message at start points to the Results tab instead of forgetting the class.
4. The question editor writes `multiple` and `ai_moderation` and offers the new options; the console needs the new core version.

## Non-goals

- Continuing an interrupted class.
- Deleting runs, renaming them, or showing results inside the console (the report and CSV files do that).
- Runs made outside the console (terminal runs in other folders).

## Results tab

```
Results
Your classes, newest first. Each class has its own folder with the answers (CSV files) and the report.

17 Dec 2026 14:05   Wedding game                      6 questions answered   Report ready
                    [Open report] [Open folder] [Make report again]
17 Dec 2026 10:12   Intro to AI                       4 questions answered   Did not stop
                    [Open folder] [Make report]
16 Dec 2026 09:30   Intro to AI                       No answers
                    [Open folder]
```

- One row per run folder (`runs/YYYYMMDD-HHMMSS/`), from the core's `run_summary(run_dir)`; date and time
  from `started_at` (local time, the console's language), the title from the summary.
- Status, one of: **Report ready** (a report exists), **No report yet** (stopped, no report), **Did not
  stop** (finishing will happen when the report is made; hint: "The computer may have shut down during
  class. Make the report to finish it."), **Running now** (the class is running; no buttons but Open
  folder), **No answers** (0 questions answered; only Open folder).
- **Make report** / **Make report again** runs the same report-and-zip step the console uses after Stop
  (the core's report tool, then the results zip), in the background, one at a time, with the AI chosen in
  Settings now. While it runs the row says "Making the report…" and the other Make buttons are disabled.
  On success the row turns to Report ready and **Open report** opens it; on failure the row shows the
  error in plain words and the button stays.
- **Open folder** and **Open report** use the existing open-path API (results folder rules).
- The list refreshes when the tab opens, after a report is made, and after a class stops.
- Empty state: "No classes yet. They appear here after you start a class."

## Start of the console

- `recover()` "lost" (engine killed hard): the message says the class is in Results and that its report
  can be made there; the button **Go to Results** replaces **OK**. It still shows only once.
- "report_pending" stays as today (make the report now), and the class also appears in Results.

## Question editor and core version

- Select-all: the editor writes `multiple: true` (not `select: many`). The name check box becomes **AI check
  (names and answers)** / 「AI 檢查（名字和回答）」 and writes `ai_moderation` (not `name_check`). It shows for
  named sets and for anonymous sets that have a text question (the same rule as the `/make-ars-questions`
  skill); off means no AI name check and no AI check of text answers. Sets with the old keys are not converted (Samson, 2026-12-17): the
  check shows the core's error, which names the new key, and the file is changed by hand.
- New options in the editor: on text questions, **Show as a list** (`word_cloud: false`) and **Several
  answers per person** (`multiple: true`); time limit **Opens at once, no time limit** (`[0, 0]`) and a
  reading time with no answer limit (`[R, 0]`). Labels follow the core's manual wording.
- The engine message table (`engine.zh-TW.json`) follows the core's new and changed messages; its test and
  the select-all set check pass again. The browser check's select-all step writes `multiple: true`.
- `MIN_CORE_VERSION` and the README's "Needs simple-ars" line become the core release that has the copy,
  finishing and the renamed keys.

## Docs

Console quick start (en, zh-TW) and site pages (`site/console*.html`, zh-tw): the Results tab, making a
report for a class that did not stop. `console/docs/decisions.md` new entry. CHANGELOG. Screenshots of the
Results tab (`tools/site_screens.py`).

## Tests

- API: the list from a runs folder with stopped, did-not-stop, running (lock held), no-answer and
  pre-change runs; make report on a did-not-stop run finishes it and makes the PDF (fake AI); one report at
  a time; errors shown.
- Editor: new keys written; a set with old keys is left unchanged and its check names the new key; new
  options round-trip.
- Browser check: the Results tab rows, Make report, Open report, the lost message's Go to Results.

## Left to the builder

The tab's place in the tab bar (after Class), exact wording beyond the strings above, and how the list
is fetched (one endpoint returning all summaries is expected).
