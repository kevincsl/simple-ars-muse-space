# To do

Open work and messages for other people, grouped by version. Each section starts at a released version
(core `X.Y.Z`, console `X.Y.Z`) and lists what is open since then, so a new session can see where to start.
When an item is done, mark it `[x]` with the date and the commit; when a section is all done, it can be
removed after the next release.

Who:
- **Kevin** maintains `docs/muse-space/`. Anything there is written here for Kevin; never edit those files.
- **Samson** runs tests on Windows and runs the releases.

## Since core 1.8.3 and console 1.3.3 (main at b67dae6, 2026-12-17, not released)

### For Kevin: Muse space docs (`docs/muse-space/`)

- [ ] Question-file keys were renamed in the core and the old names are now errors:
      `select: many` → `multiple: true`, and `name_check:` → `ai_moderation:` (one switch for the AI name check
      and the AI check of text answers). Files that still use the old names: `specification.md`,
      `build-procedure.md`, `prompts/build-en.md`, `prompts/build-zh-TW.md`, `reference/README.md`,
      `reference/relay.py` (about 35 places). Check with `git grep -n "select\|name_check" docs/muse-space`.
- [ ] New question-file options the Muse build may want to offer: `time_limit: [0, 0]` (answering opens at
      once, no time limit; `[R, 0]` reads first), `word_cloud: false` (an answer list instead of a word cloud),
      `multiple: true` on text questions (several answers per person; the projector shows "12 answers ·
      8 people"). See `docs/decisions.md` Q57–Q62 and the question-file pages on the website.
- [ ] `build-procedure.md` (around line 309) says the question creator has "four settings"; the
      `/make-ars-questions` skill now asks five (timing was added, and the AI check is also asked for
      anonymous files that have a text question).

### For Samson: Windows test of the console

- [ ] In Settings → How the audience joins → My Cloudflare named tunnel, both **Choose file…** and
      **Import tunnel file (.zip)…** open the file dialog in front of the browser (Edge and Chrome). If it
      still opens behind, its taskbar button has the dialog's title. The first dialog may take 1–2 s longer.
- [ ] With no `.cloudflared` folder in the home folder: import a zip from the tunnel-create script, check
      the folder was made, start a class on that tunnel, and join from a phone.
- [ ] Import the same zip again: no question. Import a zip with different files: it asks Replace; try
      Cancel and Replace.

### Console follow-up (needs a core release first)

- [ ] The console's question editor still writes `select` and `name_check`; switch to `multiple` and
      `ai_moderation`, show the new keys (`word_cloud`, `multiple` on text, `[R, 0]`), fix its two failing
      tests (engine message table, select-all set check) and its browser check's select-all step, and raise
      the lowest core version it needs after the core release.
- [ ] Small polish left from the tunnel import review: the reason a zip is rejected is English only;
      the Replace question can outlive a change of join option; CHANGELOG "Fixed" line says "has" (should
      be "have").

### Next design: past runs and making the report again

- [ ] Agreed scope (2026-12-17): a list of past runs in the console, open each one's results, and make its
      report again, also for a run that ended without Stop (laptop shut down). No continuing an interrupted
      class. First a core change that any launcher can use: finish an unfinished run from `state.json`
      (write the missing `sessions.csv`/`answers.csv` rows), then the console screens.
