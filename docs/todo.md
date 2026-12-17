# To do

Open work, grouped by version and then by topic. Each section starts at a released version
(core `X.Y.Z`, console `X.Y.Z`) and lists what is open since then, so a new session can see where to start.
When an item is done, mark it `[x]` with the date and the commit; when a section is all done, it can be
removed after the next release.

Items are grouped by topic (Muse, Windows, console, next design). Changes needed in `docs/muse-space/` go under
Muse; never edit those files here.

## Since core 1.8.3 and console 1.3.3 (main at b67dae6, 2026-12-17, not released)

### Muse: Muse space docs (`docs/muse-space/`)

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

### Windows: test of the console

- [ ] In Settings → How the audience joins → My Cloudflare named tunnel, both **Choose file…** and
      **Import tunnel file (.zip)…** open the file dialog in front of the browser (Edge and Chrome). If it
      still opens behind, its taskbar button has the dialog's title. The first dialog may take 1–2 s longer.
      Partly checked 2026-12-17 (Windows 11 VM, Claude Code session): both dialogs, opened by a running
      console through its API, became the foreground window over the terminal and stayed there; Cancel
      returns `{"chosen": false}`. Not checked with Edge or Chrome in front (the browser could not reach the
      VM). **Problem:** the dialog took about 25 s to appear, every time, not just the first. Most of it is
      `powershell.exe` starting (21 s for `powershell -NoProfile -Command exit` on this VM; Python with
      tkinter starts in 2 s). A teacher will think the console froze. Check on a real Windows laptop; if it
      is more than a few seconds there, decide whether to show the dialog without PowerShell (for example
      `GetOpenFileNameW` through ctypes in a child Python) or to show "Opening the file dialog…" in the page.
- [ ] With no `.cloudflared` folder in the home folder: import a zip from the tunnel-create script, check
      the folder was made, start a class on that tunnel, and join from a phone.
      Partly checked 2026-12-17 with a made-up zip (no real tunnel) and a temporary home folder: picking the
      zip in the real dialog made `.cloudflared`, wrote both files (no temp files left), chose the config
      and showed the address and port. Still to do with a real zip from the tunnel-create script: start a
      class and join from a phone. Also check that the script's yml has no `credentials-file:` with a
      macOS path, which would fail on Windows.
- [x] Import the same zip again: no question. Import a zip with different files: it asks Replace; try
      Cancel and Replace. (2026-12-17, made-up zips through the real dialog: same zip imported silently;
      a changed yml asked Replace; Cancel kept the old file; Replace wrote the new one; the token works
      once.)
- [x] Console tests on Windows (2026-12-17, 1d7257a): set files were written with CRLF on Windows, so an
      exported set was not the imported file; fixed. Tests that assumed macOS paths or exec bits now pass
      or are skipped on Windows. `test_check_select_all_and_info_pages` and the engine message table test
      still fail (console follow-up below).
- [ ] Core tests on Windows: `uv run pytest` in the core has 11 failures on Windows (run through the
      console's `test_separation.py::test_core_works_without_console`): 8 in `tests/test_tunnel.py` (the fake
      cloudflared cannot start: `WinError 193`, and timeouts), 2 in `tests/test_pictures.py`, 1 in
      `tests/test_theme.py::test_logo_checks`. Not looked into yet; probably test-only (shell scripts and
      POSIX paths), but check.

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
