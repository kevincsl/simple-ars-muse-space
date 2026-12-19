# simple-ars-console: Testing

## Automated tests

```bash
uv run pytest                                   # core (repository root)
uv run --directory console pytest               # console, including the slow marker
uv run --directory console pytest -m "not slow" # console, without the slow tests
uv run --directory console --with playwright python tools/ui_check.py   # drives the page in a real browser
```

The core test `test_stop_signals_windows` (in `tests/test_cli.py`) checks that the engine stops cleanly on
`SIGBREAK` too.

## Live checks (macOS, outside the Claude Code sandbox)

These need the network (Quick Tunnel, real `claude -p`), so pytest never runs them.

1. AI proposals with real Claude Code: `uv run --directory console python tools/ai_live_check.py`
   (text, picture, modify and PDF attachments; every step prints PASS or FAIL). It first converts two quiz
   sheets it draws itself: a 2-page PDF (five numbered questions; a red circuit and a blue bar chart as
   figures, and a student's green answer marks next to them) and a photo-like JPEG of page 2 stored sideways
   with an EXIF turn; then only questions 2 and 5 from the PDF. A sheet passes when every question's text and
   options are found, each figure question has a picture and no other picture is made, and each crop holds at
   least 60 % of its figure's colored pixels, is at most 3 times the figure's area and holds at most 5 % of
   the green answer mark; the crop boxes are printed.
   `--sheet-only` runs only the sheets; `--out DIR` keeps the sheet files, the accepted sets and the crops there.
2. A class through a Quick Tunnel: start the console with a temporary `--data-dir`, make or import a set, start
   a class, open the audience link, vote on a choice question from a phone or a script, Stop, and confirm that
   `runs/<time>/sessions.csv` and `answers.csv` exist and the PDF report (or HTML where there is no browser)
   is made.
3. A named tunnel (added 2026-12-15): in Settings press "Choose file…" on macOS, reach a hidden folder such as
   `~/.cloudflared` in the dialog (⌘⇧.), choose a real config and check that the address and port show; start a
   class and open the audience link through the named address; end the class and confirm the tunnel stops.
4. Port in use: start a program on port 8000, choose "My own address" with port 8000, start a class and
   confirm the class does not start and says "The port is in use by another program."

## Windows checklist (Samson)

Use a clean Windows user account or machine without uv.

- [ ] Unzip `simple-ars-console-X.Y.Z.zip` with Extract All, into a folder outside OneDrive.
- [ ] Double-click the `.bat`: SmartScreen shows "Windows protected your PC"; More info, Run anyway.
- [ ] First run installs uv, Python and the packages; the browser opens the console page.
- [ ] With Windows display language 中文（台灣）, the start window's messages are in Traditional Chinese; with English, in English.
- [ ] Language menu: switch English and 中文; reload the page and the choice stays; the other browser sees it too.
- [ ] Fresh data folder: the welcome card asks the language, then the samples question.
- [ ] 中文, then Add the samples: only the Chinese samples are added, with their pictures.
- [ ] Delete every set: the samples question shows again at once (no restart).
- [ ] A Question sets list with one set never asks.
- [ ] AI detection without Claude Code installed: the page says no AI and the non-AI features work.
- [ ] AI detection with Claude Code installed and signed in: detected; a proposal with a PDF attachment works.
- [ ] Named tunnel: "Choose file…" opens the Windows Open dialog; a real config shows its address and port; a class runs through it.
- [ ] Cloudflared missing: the Download cloudflared button works and the version check passes.
- [ ] Start a class, join from a real phone through the public link, vote, see the answers on the presenter page.
- [ ] Close the console window during a class: the engine stops, results are saved (`sessions.csv` and
      `answers.csv` in the run folder), and the next start offers to make the report.
- [ ] Press Ctrl-C in the console window during a class: same result.
- [ ] Stop the engine with SIGBREAK or by closing the engine's own console window (run `simple-ars` by hand
      for this): results are saved in `sessions.csv`.
- [ ] Stop a class from the page, then open the results folder and the report.
- [ ] Settings > Other > Save logs for support: a zip appears in the logs folder, and Open folder opens it.
- [ ] A Windows user name with Chinese characters (user folder such as `C:\Users\王小明`): the console starts,
      saves sets and results, and makes the report.
- [ ] `uv run pytest tests/test_cli.py::test_stop_signals_windows` passes on Windows (and the rest of
      `tests/test_cli.py`).
- [ ] Start the file a second time while the console runs: it only opens the browser page.
- [ ] Try the same checks once with a standard (non-admin) user.
- [ ] Settings > PowerPoint on real Windows:
  - [ ] Add, then Add again: still one value under `HKCU\Software\Microsoft\Office\16.0\WEF\Developer`
        (the data folder's `powerpoint\manifest.xml`, an absolute path); Remove: the value and the file are gone.
  - [ ] An old test registration (added by the add-in page's test script, other path, same Id) is removed by Add.
  - [ ] After Remove the status says "Not added to PowerPoint"; after Add, "Added to PowerPoint".
  - [ ] Add while PowerPoint is open: done, and the note to quit and restart PowerPoint shows.
  - [ ] Add with the network off: the network message, nothing changed in the registry or the data folder.
  - [ ] After Add from the console, `install-windows.ps1` sees the add-in as added (it reports the registration it
        replaces); after the script adds it, the console shows "Added to PowerPoint".
  - [ ] After restarting PowerPoint, simple-ars is listed under Home > Add-ins, Developer Add-ins.

## Before releasing

- Order: release the core first (it brings the start line, the stop signals and `--ai none`), then the console.
  `MIN_CORE_VERSION` in `console/src/simple_ars_console/__init__.py` is 1.9.0: until the core release, a console
  run from the repo shows its "core too old" notice.
