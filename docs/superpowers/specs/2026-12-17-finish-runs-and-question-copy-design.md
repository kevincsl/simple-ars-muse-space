# A copy of the question file in every run, and reports for runs that did not stop (2026-12-17)

Design agreed with Samson on 2026-12-17. Core only; written for any launcher.

## Why

On 2026-12-17 a presenter shut the laptop down without stopping simple-ars. The run folder kept every vote in
`state.json`, but the round that was open never got its `sessions.csv`/`answers.csv` rows (they are written
when a round ends, or by Ctrl-C), so `simple-ars-report` said "no finished questions yet" and there was no
way to get a report. A second, quieter gap: the report reads titles and options from the question file at
its original path. If that file is edited, moved or deleted after the talk, the report no longer matches the
votes, or can't be made.

## Goals

1. **A copy of the questions in every run.** Each time a run starts (new or `--resume`), the core copies the
   question file it loaded into the run folder, with the pictures it refers to. The report, and finishing a
   run (goal 2), read the copy; runs made before this change still use the original path.
2. **`simple-ars-report` finishes a run that did not stop.** When the run folder shows that the run never
   stopped, the report tool first does what Ctrl-C would have done (end the open round, write its rows,
   names and scores, log `run_stopped`), from `state.json` and the copy, without starting a server or a
   tunnel. Then it makes the report as usual. It says so in one plain line.
3. **Never touch a run that is still going.** While simple-ars runs, the run folder is locked; the report
   tool refuses to finish or report a locked run, with a plain message.
4. **A summary of a run for launchers.** A public function returns what a launcher needs to list past
   runs without reading the files itself.

## Non-goals

- Continuing an interrupted talk from a launcher (`--resume` stays as it is).
- Deleting runs, listing runs in the terminal, or any new UI in the core.
- Changing what the report contains.

## Behaviour

### The copy (goal 1)

- Folder: `<run>/questions/`. The question file is saved as `<run>/questions/questions.yaml` (bytes as read,
  so comments and formatting stay). Every picture the file uses (question and option `image:`, `theme.logo`,
  info-page `image:`) is copied to `<run>/questions/<same relative path>`, so the copy loads with the same
  relative paths. Originals are copied as they are on disk (not the shrunk versions).
- A picture whose path is absolute or leaves the question file's folder (`..`) is not copied; the copy then
  has a missing picture, which the loader and the report already handle (the report builds without it).
- When: right after the question file passed its checks and the run folder exists, before the server
  starts — on a new run and on every `--resume` (a resume may use an edited file; the votes it keeps are the
  ones that fit that file, so the latest copy is the one that matches). A resume replaces the copy.
- A failure to copy (disk full, permission) prints one warning line and the run goes on; it never stops a
  talk.
- `state.json` and `events.jsonl` keep the original `question_file` path (unchanged format). `run_started`
  and `run_resumed` events gain `question_copy: "questions/questions.yaml"` when the copy was written.

### Finishing a run (goal 2)

- A run **did not stop** when its `events.jsonl` has a `run_started` or `run_resumed` after its last
  `run_stopped` (or no `run_stopped` at all), and it has a `state.json`.
- The report tool (`simple-ars-report` and the `simple_ars.report` module's `main`) checks this first. To
  finish: load the questions from the copy (else the original path), build the engine the same way
  `--resume` does (`Engine.resume(snapshot)`), call `Engine.shutdown()` with the run's storage, and log one
  extra event `run_finished_later` before `run_stopped`. No server, tunnel, AI call or terminal prompt.
- The rows written are exactly those Ctrl-C would have written: the live round as `shutdown`; kept rounds
  already have their rows. Named runs also get `names.csv` and `scores.csv`.
- Finishing never rewrites `state.json` and never loses a vote. If the question file changed since the talk
  (a run from before the copy existed, original edited) so that the live round no longer fits it (its
  question renamed or removed, or an option a vote used is gone), that round's rows are written as recorded:
  question id, the votes' option numbers or text, and type and title only if the question still exists by
  id. The terminal says so in one line (`The answers to question 'q1' were written as recorded, because the
  question changed since the talk.`).
- When the run has no copy of its question file, finishing and the report say once which file they used:
  `This run has no copy of its question file; used <path> as it is now.`
- Questions are loaded from the copy, then the original; each in full first, then as text alone (a moved
  logo). The "can't be read" message names the real error (for example the YAML syntax error).
- If the questions can't be loaded (no copy, original gone or broken), finishing stops with a plain message
  ("This run did not stop, and its question file can't be read: …") and no report; nothing is written.
- Terminal line when it finished a run: `This run did not stop (the computer may have shut down). Finished
  it from state.json: N questions with answers.` Then the usual report output.
- A run whose open round had no votes still gets its rows (as Ctrl-C would). A run that never left the
  title page gets no rows and the report tool says, as today, that there are no finished questions.

### The lock (goal 3)

- simple-ars holds an OS file lock on `<run>/run.lock` from the moment the run folder is used until exit
  (`fcntl.flock` on macOS/Linux, `msvcrt.locking` on Windows). The OS drops the lock if the process dies, so
  a crash or power cut never leaves a stale lock.
- The report tool and finishing try the lock without waiting. If it is held: `This run is still going.
  Stop simple-ars first, then make the report.` and exit code 3. `run_summary` reports `running: true`.
- The lock file stays in the folder (empty). It is not part of the results zip a launcher makes (launchers
  zip `*.csv`).

### Run summary (goal 4)

`simple_ars.report.run_summary(run_dir) -> dict`, cheap (reads `events.jsonl`, `state.json`, the copy or the
question file's title, and file names; no AI, no PDF):

```
{"run_dir": str, "started_at": ISO str | None, "title": str, "question_file": str,
 "answered": int,        # questions with at least one vote, counted from the CSV rows, or state.json when unfinished
 "stopped": bool,        # False: did not stop (finishing will be needed)
 "running": bool,        # the lock is held
 "report": str | None,   # path of the newest ars_report_*.pdf or .html in the folder
 "has_copy": bool}
```

A folder that is not a run (no `state.json`) raises `ValueError`. The function is documented in
`docs/for-ai-agents.md` with the report tool's exit codes.

## Docs

- `docs/design-plan.md` §9 (persistence): the `questions/` copy, `run.lock`, finishing a run.
- `docs/decisions.md`: a new entry (copy in every run; finishing in the report tool; lock).
- `docs/for-ai-agents.md`: `run_summary`, exit code 3, the finish line.
- User manuals (en, zh-TW): the report section says a run that did not stop is finished by the report
  tool; run folders hold a copy of the questions.
- CHANGELOG `## Unreleased`.
- `docs/todo.md`: the Muse item, if the Muse build reads run folders or makes reports (Kevin checks).

## Tests

- Copy: new run and resume write `questions/questions.yaml` and the pictures at their relative paths; a
  `..` picture is skipped with no error; a copy failure warns and the run starts.
- Finish: a run folder made by an engine that was never shut down (votes in the open round, a kept round, a
  named run) → the report tool writes the same rows Ctrl-C would, logs `run_finished_later` and
  `run_stopped`, then reports; running it twice finishes once. The question file deleted after the run →
  the report still has titles and options (from the copy). No copy and no original → plain message, nothing
  written.
- Lock: a held lock → exit 3 and the message; the lock is released when the engine exits.
- `run_summary` on stopped, unfinished, running, title-only and pre-change runs.

## Left to the builder

Where the copy and lock code live (`storage.py` is the natural home), the exact wording of `--help` text,
and how `main` shares the engine-building code with the finish path.
