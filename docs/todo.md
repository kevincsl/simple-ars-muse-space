# To do

Open work, grouped by version and then by topic. Each section starts at a released version
(core `X.Y.Z`, console `X.Y.Z`) and lists what is open since then, so a new session can see where to start.
When an item is done, mark it `[x]` with the date and the commit; when a section is all done, it can be
removed after the next release.

Items are grouped by topic (Muse, Windows, console, next design). Changes needed in `docs/muse-space/` go under
Muse; never edit those files here.

## Since core 2.3.0 and console 1.9.5 (main at 2080789, 2026-12-24)

### Slides: Previous and Next hidden on a slide (`nav=off`, decisions.md Q74)

- [x] (2026-12-24, Samson, with the released versions) **PowerPoint for Mac:** in a slide show, the ticked slide has
      no Previous and Next and the other slide has both; the tick is kept after closing and opening the deck.
- [ ] **PowerPoint on Windows:** not tested (no PowerPoint on Windows here). The same steps as on the Mac.

## Since core 2.2.1 and console 1.9.1 (main at 7a6f13e, 2026-12-22)

The Muse docs were rewritten from scratch for hosted mode (issue #6) on 2026-12-22; Kevin's last version is tagged
`kevin_original_muse_space`. Items below are from reviewing the rewrite against the code. The older Muse items in
the sections below were about the old relay and the space's own question writing, and no longer apply.

### Muse: review of the hosted-mode rewrite

- [x] (2026-12-22: fixed in Muse's revision; my note on the key was wrong: the console's AI check refuses `openai` without `SIMPLE_ARS_AI_API_KEY`, so the placeholder `muse-bridge` is needed) **The seeds disagree between files.** `specification.md` (Seeded `settings.json`, Seeded `.env`),
      `build-procedure.md` §3, `reference/settings.example.json` and `reference/env.example` give different
      versions: `engine_port: 8000` is in the spec and the example but not in the build procedure; `ui_language`
      is `"zh-TW"` in the spec and the example but the teacher's language in the build procedure; the API key is
      absent (spec), `muse-bridge` (build procedure) or `unused-placeholder-bridge-ignores-this` (example). Pick
      one and use it everywhere. For `ai: "openai"` the console needs only `SIMPLE_ARS_AI_BASE_URL` and
      `SIMPLE_ARS_AI_MODEL`; the key is optional, so the build procedure's reason for a dummy key ("the client
      expects a non-empty key") is not right (a dummy key does no harm).
- [x] (2026-12-22: fixed in Muse's revision) **`reference/env.example` has no `SIMPLE_ARS_AI_TIMEOUT`.** Without it the console gives up on an AI call
      after 60 s, long before the bridge's 280 s wait, so a build copied from the example fails grouping and
      proposals whenever the worker is slow. Add `SIMPLE_ARS_AI_TIMEOUT=300` as in the spec.
- [x] (2026-12-22: fixed in Muse's revision) **Python version:** `build-procedure.md` §1 says Python 3.11+; core and console need Python 3.12 or newer
      (`requires-python = ">=3.12"`).
- [x] (2026-12-22: fixed in Muse's revision) (a `notify.d/` queue, one file per notice) **Files can be lost on the way to the main chat.** `shim.py` writes every notice to one `notify.json`
      (each write replaces the last), and `hooks/ars-send-files.sh` looks every 5 s and compares the file's
      modification time in whole seconds. Two notices within one poll are one notice: tapping Download report and
      then Download results (CSV zip) quickly delivers only the zip, and a class start's permission notice can
      replace an export. Write one file per notice (for example `notify/<time>-<n>.json`) and delete each after
      delivering it.
- [x] (2026-12-22: fixed in Muse's revision) **Run the class from my phone, on a phone.** `host.js` (`isPresenterUrl`) treats `/present/qr` as a
      presenter link, so on a phone the interstitial offers the QR page's link. On the same phone the teacher
      needs the presenter page itself: for `/present/qr`, offer the address with `/qr` taken off (the query with
      the key stays), or say plainly that the QR code is for scanning with another phone.
- [x] (2026-12-22: fixed in Muse's revision) **AI bridge hook prompt** (`build-procedure.md` §7 item 3, `reference/hooks/prompts.md`): it names
      grouping, the report summary and proposals. Name checks (named mode) and answer sorting (`sort_answers`)
      also come through the bridge, and the console sends a JSON schema with most calls; the worker's reply must
      match that schema exactly.
- [x] (2026-12-22: fixed in Muse's revision) **Layout list in `build-procedure.md`** ("Expected layout of these documents") leaves out
      `reference/env.example`, `settings.example.json`, `hooks/` and `hooks/prompts.md`, which the folder has.
- [ ] (Optional) **The page shell lists the stylesheets by hand** (`reference/index.html`). It matches console
      1.9.1; a later console that adds a stylesheet would be missed. Building the shell from the installed
      console's own `index.html` (adding only the favicon, the style and `host.js`) keeps it in step.
- [ ] (Optional) **Two slow-start hints.** The host shows its permission hint as soon as a class start is sent,
      and the console shows its own after 15 s. Showing the host's only on `connection_blocked` (or after the
      console's) would avoid two hints for one wait.

### Main builder: committing the Muse rewrite

- [x] (2026-12-22: done with the rewrite's commit) `tests/test_muse_space_relay.py` tests the old `docs/muse-space/reference/relay.py`, which the rewrite
      deletes: with the new docs in the tree the core test run stops at collection. Remove the test in the same
      commit as the rewrite.
- [x] (2026-12-22: done with the rewrite's commit) The console's separation test fails with the new docs in the tree: they name the console's folder in
      their paths (installing the console from the clone). Add `docs/muse-space/` to its allowed
      list, as for `docs/for-ai-agents.md`, if Samson agrees.

## Since core 2.2.2 and console 1.9.2 (main at 091d586, 2026-12-22)

### Windows: PowerPoint decks and the add-in's version

- [ ] (needs a Windows PC with PowerPoint: neither Samson nor windows-builder has one since 2026-12-23) On a Mac, PowerPoint refused boxes whose recorded add-in version was not
      the installed one ("This add-in is no longer available"), so the sample decks (`1.0.0.0`) did not work with the
      add-in 1.0.1 (`1.0.1.0`). The manifest is `1.0.0.0` again and stays so (confirmed
      on a Mac 2026-12-23, PowerPoint 16.118). On Windows: do the sample decks fail
      with the old manifest (commit b611468), and work with the new one?

### PowerPoint: decks made by /make-ars-in-powerpoint

- [x] (2026-12-23, Samson, core 2.2.4 before its release, PowerPoint 16.118) On a Mac: play a deck the skill made with a class running; each box shows its own question, forward and back.
- [ ] On a Mac: a real deck with animations, notes, pictures and sections opens without a repair message.
- [ ] (needs a Windows PC with PowerPoint; not tested) The same on Windows.
- [x] (2026-12-23, passed on Windows at 90b976d) `add_boxes.py`: list and build in a folder with a space and Chinese in
      its name, the map with and without a BOM, a second build refused; the core tests, and the run-lock tests 5 times.

### Windows: question ID in the console's set editor

- [x] (2026-12-23, passed on Windows at b611468) Set editor at 996df81: subtitle, ID and picture above Type in every
      question type; the ID's Copy button; the click-to-copy ID tag on closed questions, also in a set a class is
      using; long titles keep the tag and the buttons on their line; both languages.
      Tested 2026-12-23 at 0a9c0c8 (Windows 11 26300, Edge 159 and Chrome 153, both languages): everything passes
      but the long title. With a 40-character ID, the title of a choice question shrinks to nothing in windows
      640 to about 660 px and 880 px wide (English; 52 to 61 px is left in Chinese), and at 640 px the facts
      run under the ID tag. Below 640 px and from about 1140 px it is fine. (Fixed in
      b087155; confirmed on Windows in Edge, Chinese page, at 640, 660, 880 and 900 px.)
- [x] (2026-12-23, passed on Windows at b611468: 104 of 104 steps, 3 runs, output to a file, no `PYTHONUTF8`) The console's browser check (`ui_check.py`) on Windows: with its output sent to a pipe or a file it stops at step 2
      (`UnicodeEncodeError`, cp1252) unless `PYTHONUTF8=1` is set. With it, 104 of 104 steps pass (2 runs of 3);
      the third stopped after step 6 with `PermissionError` on the scratch `settings.json`, probably the check
      reading the file while the console replaces it (not confirmed).
- [x] (2026-12-23, fixed in 3646e41, passed on Windows at b611468 without `PYTHONUTF8`) Core tests on Windows (0a9c0c8): `test_sample_html_up_to_date` and `test_list_reads_labels_and_note_ids` in
      `tests/test_make_ars_in_html_slides.py` fail without `PYTHONUTF8=1`. The second is a real fault for users:
      `add_to_export.py list` stops with `UnicodeEncodeError` when the deck has text the system's code page lacks.
- [x] (2026-12-23: the test now waits up to 2 s for the lock) `tests/test_storage.py::test_is_running` fails now and then on Windows (1 of 10 alone at b611468), at the last
      line, `assert not is_running(tmp_path)` after `p.kill(); p.wait()`. A timing fault in the test: the virtual
      environment's `python.exe` is a launcher that starts the real Python, and the real one ends a moment later, so
      the lock is held a few ms longer (still locked in 42 of 184 tries; 0 of 184 with the real Python started
      directly). Let the test wait up to a second or so for the lock to go.

## Since core 2.1.0 and console 1.7.0 (main at 3601c75, 2026-12-19)

The items in the older sections below are still open.

### Windows: /make-ars-in-html-slides

- [ ] Open an `/make-ars-in-html-slides` output (the sample deck `downloads/simple-ars-sample-deck.html`, and a file made
      from a Slides web-page export) in Chrome and in Edge on Windows, with simple-ars started with
      `--presenter-key`: paste the link, the presenter screen on each question slide, arrows and the clicker after
      a click in the frame, L and "Link…", the local-network prompt.
      The sample deck passed 2026-12-23 at 0a9c0c8 in Chrome 153 and Edge 159, opened from disk with a `localhost`
      link: no local-network prompt appeared in either. Left: a file made from a Slides web-page export.

### Next design: /make-ars-in-html-slides

- [ ] Try a deck with videos in a plain claude.ai chat (not Cowork): can the videos be copied and the file handed
      back as a download? Write the result into the limits in both user manuals.
- [ ] Try the split of a slide with several questions for A2 (a copy of the deck as a new Slides artifact named
      "<deck title> (simple-ars)") with the real artifact tools, and note what fails.

### Muse: GIF pictures

- [x] (2026-12-22: the rewritten Muse docs say PNG, JPEG or GIF) Pictures may now be GIF files, animated GIFs included (decisions.md Q68, on main since 2026-12-21), but the
      Muse docs still say pictures are PNG or JPEG only: `docs/muse-space/README.md` (line 19, options with
      pictures), `architecture.md` (line 519, the size caps), `specification.md` (line 110, the `image` field) and
      `build-procedure.md` (lines 195 and 342). Line numbers are as of Muse update #4 (02f8e1b). Each should say
      PNG, JPEG or GIF. Animated GIFs are sent as they are (never shrunk), with a warning above 1 MB but never an
      error, so a Muse build that makes pictures should keep animated GIFs well under 1 MB.

### Console follow-up: GIF pictures

- [x] (2026-12-21: 2.2.0) After the core release with GIF pictures (decisions.md Q68), raise the console's lowest core version to it
      (and its README's "Needs simple-ars" line): with an older core the console refuses GIF uploads.

### Windows: Pinggy tunnels and the console's Pinggy choices

Pinggy (issue #5, decisions.md Q69, console C20/C21; on main since 2026-12-21). Test on Windows 11 and note what fails:

- [x] (tested 2026-12-21 on Windows 11 by the Windows builder, pinggy-agent 90e7581) ssh with simple-ars's own key: the first `--pinggy free` start makes `runs/.pinggy/pinggy_key`, and the `icacls` rule leaves it readable only by you (`icacls runs\.pinggy\pinggy_key` shows only your user, as `DOMAIN\user`; no "could not make pinggy_key readable only by you" warning in the terminal); ssh accepts it without "UNPROTECTED PRIVATE KEY FILE".
- [x] (tested 2026-12-21 on Windows 11 by the Windows builder, pinggy-agent 90e7581) ProxyCommand through a proxy, with a Python path that has spaces (for example a user name with a space, or Python under `C:\Program Files`): set `https_proxy` to a local HTTP proxy and start `--pinggy free`; the tunnel comes up through the proxy.
- [x] (tested 2026-12-21 on Windows 11 by the Windows builder, pinggy-agent 90e7581) Pinggy Free end to end: `uv run simple-ars questions/sample.yaml --pinggy free`; the plain http address opens on a phone, votes arrive.
- [x] (tested 2026-12-21 on Windows 11 by the Windows builder, pinggy-agent 90e7581) Pinggy Pro end to end with a real token in `SIMPLE_ARS_PINGGY_TOKEN` (never in a file in the repo): the fixed https address works; a wrong token stops with `token_invalid`.
- [x] (tested 2026-12-21 on Windows 11 by the Windows builder, pinggy-agent 90e7581) Ctrl-C during a Pinggy class stops ssh and the proxy helper (no `ssh.exe` or `python.exe` left in Task Manager), and `runs/.pinggy/ssh_config.<process id>` is gone.
- [x] (tested 2026-12-21 on Windows 11 by the Windows builder, pinggy-agent 90e7581) Console: Settings shows Pinggy Free and Pinggy Pro after the named tunnel; the Pinggy Pro access token field is masked, "How to get the token" opens the user manual's Pinggy Pro section, a pasted dashboard command saves only the token (in `.env`, not `settings.json`), and Remove the saved token works.
- [ ] (2026-12-21: the refused token in both languages and the Pro-without-token message passed on Windows; `ssh_missing` and `connection_blocked` passed in the core on Windows and Linux, not yet through the console on Windows) Console messages in both languages: a refused token (`tok en`), Pinggy Pro with no token (the Class tab asks for one), no ssh (rename `ssh.exe` out of the way or use a user without OpenSSH Client: `ssh_missing`), and no network (`connection_blocked`).
- [x] (tested 2026-12-21 on Windows 11 by the Windows builder, pinggy-agent 90e7581) Console: a class started with Pinggy Free and with Pinggy Pro from the Class tab runs, shows the links, and stops cleanly.

### Console follow-up (needs the core release with Pinggy first)

- [x] (2026-12-21, 05b7fd4) Re-run the console's website screenshots after the merge: the Settings picture on the quick-start pages (and its alt text) still shows the tunnel choices without Pinggy Free and Pinggy Pro.
- [x] (2026-12-21: 2.2.0) Raise the console's `MIN_CORE_VERSION` (its `__init__.py`) and the console README's "Needs simple-ars" line to the core release that has `--pinggy` and `TUNNEL_JSON`. Until then a Pinggy choice with an older core fails at class start (the engine does not know `--pinggy`), and the token field says the core has no Pinggy support.
- [x] (2026-12-21, done on pinggy-agent: the core prints `TUNNEL_JSON {"code": "ok"}` and the console clears the status) The core prints no line when a Pinggy Pro tunnel comes back on the same address after `connection_blocked`, so the console's `tunnel_status` keeps `connection_blocked` until the next address change or class. A `TUNNEL_JSON` line with a recovery code (for example `{"code": "ok"}`) would let launchers clear it.

## Since core 2.0.0 and console 1.6.1 (main at e521647, 2026-12-19)

### Muse

- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) **`title` is a reserved question id:** `/present?q=title` (goto with `"question": "title"`) goes to the
      title page, stopping an open vote first. A question file with `id: title` is now an error. If the Muse
      build writes or checks question ids, it should never make `title`, and its docs may mention `?q=title`.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) Test the signal socket in Muse (decisions.md Q67, merged into main 2026-12-19). The engine now has a
      WebSocket `/api/signal` that tells phones at once when voting opens or closes. Check that the relay (`relay.py`)
      passes WebSocket connections through to the engine, or that phones fall back to polling without errors
      (nothing else changes for them). Muse's own limits are not known; only about 100 phones are expected there.

### Windows: signal socket

Signal socket (decisions.md Q67, built on branch `websocket-signal`, merged 2026-12-19). Test on Windows 11 and note what fails:

- [x] (2026-12-19, 7a3b0f4: 913 passed, 9 skipped) `uv run pytest -q` passes. The shutdown test that sends SIGINT is skipped on Windows (as for the embed tests).
- [x] (2026-12-19, 5ff9e21: 13/13 on Edge in 3 runs; a 4-core VM sometimes delivers one phone's signal 0.6–1.1 s late) `uv run --with playwright python tools/signal_check.py` passes (use Edge with `channel="msedge"` if Playwright's own Chromium is not installed, as for the other browser checks).
- [x] (2026-12-19, two Edge windows as phones: Start 32–46 ms, Stop 23–30 ms, speed round 0.5–0.75 s) A real run with `--no-tunnel` and two phones on the same Wi-Fi: Start Vote and Stop Vote show on both phones at once; a speed round (`time_limit: [0, 20]`) opens on both when Next is pressed from the title page.
- [x] (2026-12-19, fixed in 593520f, `winfix.py`: it hung when a phone had reset its connection; main at e521647 did not hang) Ctrl-C with phones connected (sockets open) exits cleanly and writes the results files.

## Since core 1.10.0 and console 1.5.0 (main at 9fb0ec8, 2026-12-18)

### Console follow-up (needs core 2.0.0 released first)

- [x] After the core 2.0.0 release, raise the console's `MIN_CORE_VERSION` and the "Needs simple-ars" line of the
      console README to 2.0.0. The console's Settings › Presenter screen passes the key in
      `SIMPLE_ARS_PRESENTER_KEY`, which older cores ignore. Release the console only after that core release. Done 2026-12-18 (2f1affe).

### Windows: simple-ars embed

Branch `simple-ars-embed` (core 2.0.0, decisions.md Q66). Test on Windows 11 and note what fails:

- [x] `uv run pytest -q` passes; `uv run --with playwright python tools/embed_check.py` passes (it launches Playwright's Chromium; if that fails on Windows, say so).
      (2026-12-18, Windows 11 VM, Edge through Playwright, branch at 5a90d9b: pytest 874 passed, 8 skipped. Playwright's own Chromium is not installed here, so the
      browser checks ran with the installed Edge (`channel="msedge"`, given by a wrapper). `embed_check`,
      `keyboard_check` and `answer_list_check` ran every step and passed, then crashed at the very end:
      `stop_server()` sent `signal.SIGINT`, which Python can't send to another process on Windows
      ("ValueError: Unsupported signal: 2"). **Fixed (7d9f542):** these and `info_page_check` start simple-ars
      in its own process group and stop it with Ctrl-Break on Windows (Q51); all four then end OK, and
      `phone_presenter_check` passed as it was.)
- [x] By hand: start with `--presenter-key 1234`, open `http://localhost:8000/present` with no key: only the key box shows. A wrong key says "That key is not right."; the right one opens the presenter screen. After 8 wrong keys the box says to wait a minute.
      (2026-12-18: with no key the page shows only "Presenter key", the Open button and the credit line; a wrong
      key says "That key is not right.", the right one opens the screen and the address shows no key. The
      8-wrong-keys pause passed in `embed_check`.)
- [x] A key in `.env` (`SIMPLE_ARS_PRESENTER_KEY=1234`) works; a key with a space or shorter than 4 characters stops at start with exit code 2.
      (2026-12-18: `.env` key 5678: the presenter state answers 200 with it and 403 with another. `--presenter-key
      12` and a `.env` key `12`: "The presenter key must be at least 4 characters.", exit 2; `"ab cd"`: "The
      presenter key must not contain spaces or other whitespace.", exit 2; `ab_cd` starts.)
- [x] Ctrl-C a run, say yes to the report: the PDF (or HTML) is made as before. `simple-ars-report` on a run folder of a process that was killed still finishes it.
      (2026-12-18, in a classic console window: Ctrl-C after one round → "simple-ars stopped. Results: …", "Make
      a PDF report of this run? [y/N]", y → `ars_report_….pdf` made. Without any round no question is asked,
      as before. A run killed with `taskkill /F` after a round: `simple-ars-report RUN --no-ai` said "This run did
      not stop (the computer may have shut down). Finished it from state.json" and made the PDF.)
- [x] An HTML file opened from disk (`file://`) with two `<iframe src="http://localhost:8000/present?q=<id>">` frames: the key is typed once, reloading the page during a vote does not stop it, moving to the other question's frame stops the vote first.
      Partly checked 2026-12-18 (Edge, a `file://` page with both frames visible side by side, questions
      `opening-most-complex` and `trucks-who-pays`). Works from `file://`: the key box, the key shared through
      sessionStorage, Start inside a frame, and moving to the other frame's question stops the running vote
      first (`voting_stopped … by presenter`, then the question changes). Not as listed, the same on any system:
      - **A frame already loaded keeps its key box** (fixed 2026-12-18, 65eca44; checked on Windows 2026-12-18 at 8e9a8c3) after the key is typed in the other frame (still there 5 s
        later), until it is loaded again. `embed_check` reloads frame 2 after the key, so it never sees this. If a
        deck loads all its frames at once, the presenter types the key once per frame, or reloads. Perhaps listen
        for the `storage` event, or poll sessionStorage while the key box shows.
      - **Reloading the whole page during a vote stopped it** (fixed 2026-12-18, 65eca44; checked on Windows 2026-12-18 at 8e9a8c3) here: both frames load again, each sends its
        `goto`, the last one loaded wins (here question 2's frame moved the run away from question 1's vote).
        So any deck page that keeps more than one `?q=` frame loaded (many exported decks load every slide at
        start) jumps to whichever frame loads last, at page load and on reload. Perhaps send the `goto` only
        while the frame is on screen (IntersectionObserver / `document.visibilityState`), or say in the manual
        that only the shown slide's frame may be loaded.
      - Fix (65eca44): a frame sends its `goto` only when it is shown (at least half visible for 0.3 s), again
        each time it comes back on screen, and does not poll while off screen; a frame showing the key box takes
        a key another frame stored at once. `embed_check` now covers both (a deck page with one frame shown).

      Retest on Windows 2026-12-18 (branch at 8e9a8c3, a visible Edge window): `embed_check` ALL STEPS OK (26).
      Side by side from `file://`: the key typed in frame 1, frame 2's key box went away within 0.1 s by itself.
      A deck-like `file://` page (a title slide without a frame, then 3 slides each with a `?q=` frame, every
      frame loaded at start, one slide shown at a time with `display:none`): loading the deck moved nothing;
      showing slide 1 moved the run there; Start Vote clicked in its frame started the vote; reloading the deck
      during the vote (title slide shown) kept it running, and showing slide 1 again kept it too; slide 2 shown for
      0.2 s moved nothing yet, then moved the run after about 300 ms, its question 1 vote stopped by the
      presenter first; slide 3 and back to slide 1 brought back each round. No real exported deck tried (no
      PowerPoint on this VM). A note for tests only: with Playwright's viewport emulation in a visible Edge on a
      display scaled to 114 %, the cross-origin frame drew its page at 1094×616 inside a 960×540 frame, so the
      buttons sat below the frame's visible area and clicks missed; with `no_viewport=True` (a real-size
      window) the frame is 960×540 and clicks work. `embed_check` runs headless and is not affected.
- [x] Console (branch at 67cc273): `uv run --directory console pytest -q` and `tools/ui_check.py`.
      (2026-12-18, Windows 11 VM, Edge: console tests 588 passed, 26 skipped. `ui_check` ALL STEPS OK (93) twice;
      one earlier run failed at "search finds a set in a subfolder …": after `shutil.rmtree(sets/Deep)` the
      folder row was still listed 20 s later. Not seen again in the next two runs; nothing on this branch touches
      that code, so a timing flake, like the step-41 race. Noting it in case it comes back.)
- [x] Console: Settings › Presenter screen with key 2468 and port 8000, a Same Wi-Fi class.
      (2026-12-18: the class runs at `http://localhost:8000/present?key=2468`; `/present` without the key shows
      only the key box, 2468 opens the screen. The engine's command lines (`Get-CimInstance Win32_Process`, both
      the venv launcher and the Python it starts) hold no key: `-m simple_ars …sample-quiz.yaml --port 8000
      --runs-dir …`, no `--presenter-key`.)
- [x] Console: stop the class and start another: same port and key; an open tab keeps working.
      (2026-12-18: the presenter tab opened in the first class, reloaded during the second, came up with its
      buttons and no key box. A new tab with `/present?q=extinguisher` asks for the key first, as a new tab has
      its own sessionStorage.)
- [x] Console: port 8000 taken by `python -m http.server 8000`, then Start.
      (2026-12-18: the class does not start; the Class page says "The port is in use by another program, or by a
      class from before. Port 8000 is in use by another program, or by a class from before. Choose another port
      in Settings › Presenter screen." and in 中文 "這個連接埠正被其他程式或之前的課堂使用。連接埠 8000 正被其他程式或之前的課堂
      使用。請到「設定 › 簡報畫面」選擇其他連接埠。" **For the main builder:** the headline and the detail say the same
      thing twice; perhaps keep only the detail. With port 8001 saved, the class started and answered on 8001.)
- [x] Console: "My own address" and "My Cloudflare named tunnel" name their port; Cancel; refused keys.
      (2026-12-18: with My own address on port 8123 the section says "With "My own address" the port is 8123, set
      under How the audience joins."; with a named tunnel and no config yet, "…the port is the one in its config
      file." (no config file on this VM, so the port-from-config line was not seen). `abc` → "The presenter key
      needs 4 to 200 characters. Use 4 to 200 characters." (the same idea twice again), `ab cd` → "… It cannot
      contain spaces."; nothing saved. Cancel after changing the key and port put back the saved values and
      greyed out Save and Cancel.)

- [x] Fix wave (branch at 90dd8e0), retest on Windows.
      (2026-12-18, Windows 11 VM, Edge: core pytest 885 passed, 8 skipped; console pytest 588 passed, 26 skipped.
      `embed_check` ALL STEPS OK (27), with "info page picture loads in a frame after the key was typed in the
      box". `--presenter-key 講者1234` and `SIMPLE_ARS_PRESENTER_KEY=講者1234` stop with "The presenter key may only
      use letters, digits and symbols on a standard keyboard, no spaces.", exit 2. Settings › Presenter screen refuses 講者1234 with "This presenter
      key can't be used. Use only letters, digits and symbols on a standard keyboard." / "這個講者金鑰不能使用。只能
      使用標準鍵盤上的英文字母、數字和符號。", and `abc` with "… Use 4 to 200 characters." / "…請使用 4 到 200 個字元。";
      nothing saved. The busy-port message now reads once: "The port is in use by another program, or by a class
      from before. It is port 8000. You can choose another port in Settings › Presenter screen." / "這個連接埠正被
      其他程式或之前的課堂使用。這是連接埠 8000。可以到「設定 › 簡報畫面」選擇其他連接埠。" Small note: the key is 講者金鑰 but
      its hint, like the Class page, says 簡報者頁面 for the presenter page.)
- [x] `ui_check` on Windows: 2 of 6 runs today failed at the same step, "search finds a set in a subfolder by a
      word only in its question; Escape goes back to the open folder": after `shutil.rmtree(sets/Deep)` the
      `Deep` folder row stays (still there 20 s later); the other 4 runs and steps 1–50 pass. Likely the same
      kind of race as step 41 (from reading `sets.js`, not proven with logging): the check makes `Deep/Inner/
      light.yaml` and deletes it a few seconds later. The folder read after Escape shows `Deep`, but if no
      `/api/state` poll (every 5 s) saw `Deep` in between, `st.sets`/`st.folders` are the same before and after,
      so `update()`'s signature does not change and `locksAgree()` only compares lock tags; the folder is never
      read again. Possible fix: like `locksAgree()`, read the folder again when the sets or folders it shows
      differ from the state's (here a folder the state does not have). In real use: a folder made and removed
      within one poll by a sync client stays listed until something else changes.
      Fixed 2026-12-18 (4d3247d): the folder listing carries the state's tree mark, and the page reads the
      folder again when the mark or the sets it shows differ from the latest state. Mac: 3 of 3 runs OK.
      Checked on Windows 2026-12-18 (73e36ef), 6 runs of `ui_check` with Edge: that step passed in all 6;
      5 runs ALL STEPS OK (93), one failed later at the step below.
- [x] `ui_check` on Windows, 1 of 6 runs (branch at 73e36ef): after step 66 ("settings: import a tunnel zip …"),
      the next part chooses My own address, fills `#public-port` with 80 and presses Save, expecting "Something
      in the request is not right."; the page said "Saved." instead (the message was empty, then "Saved."), so the
      Save sent a valid port, not 80. This expect came with fae4442 (Presenter screen). Not looked into further;
      a guess: the section was drawn again between the radio click, the fill and the Save (the step before
      changes the tunnel config and refreshes the state), so the typed 80 did not reach the draft that was sent.
      The other 5 runs passed it.
      Fixed 2026-12-18 (22eb6f1): a late answer to the tunnel zip import cleared the draft and drew the section
      from the saved settings; now an answer clears it only if nothing was typed since, and the focused field
      is kept. Checked on Windows 2026-12-18: the new step ("what is typed in my own address survives a late
      import answer") first failed in 6 of 6 runs, from a Windows-only bug in the check: it wrote the tunnel
      file with `write_text`, which writes CRLF on Windows, so the file no longer matched the zip's copy and the
      console rightly asked the Replace question instead of "Imported room7.example.site.yml." Fixed in b11a115
      (`newline=""`); then 6 of 6 runs ALL STEPS OK (94).

- [x] Final rerun on Windows (branch at 22eb6f1, continuing a run removed).
      (2026-12-18: core pytest 880 passed, 8 skipped (888); console pytest 589 passed, 26 skipped (one run before
      had 1 failure that did not repeat in a full rerun; which test was not recorded). `embed_check` ALL STEPS OK
      (27). `ui_check` 6 of 6 ALL STEPS OK (94) after b11a115. the old continue-a-run flags are refused:
      "simple-ars: error: unrecognized arguments", exit 2.)

- [x] Three small changes with the design polish (branch at fa5b21b): eye in the key field, random-key button,
      the set a class is using shown read-only.
      (2026-12-18, Windows 11 VM, Edge: console pytest 589 passed, 26 skipped; `embed_check` ALL STEPS OK (30);
      `ui_check` 2 of 2 ALL STEPS OK (98). By hand, in a visible Edge window, en and 中文:
      - Eye: in Settings › Presenter screen and on the `/present` key box it switches the key between dots and
        text ("Show the key"/"Hide the key", 顯示金鑰/隱藏金鑰), keeps focus, the cursor and a selected range. The
        key field has the same left edge and width as Port (550/640 px). **Fixed, Windows only (2a5d09a core,
        a960269 console):** Edge on Windows adds its own reveal eye to every password field, so both fields
        showed two eyes side by side; `::-ms-reveal { display: none }` hides Edge's one.
      - Random key: not shown without a saved key; with 2468 saved, "Use a random key for each class" /
        "每堂課使用隨機金鑰" is a bordered button; it cleared the key at once with "Saved." / "已儲存。" and went away.
      - In class: "Look at the set" on the Class page and Edit on the "In class now" row open the set with "This
        set is in use by the class now. You can look at it, but not change it."; 0 of 14 fields editable, Save
        off, "Choose picture" off, the 6 text boxes read-only (not disabled) with a text cursor. Ctrl+A, Ctrl+C
        copied "Safety Training Check"; typing changed nothing. After Stop the notice went away and all 14 fields
        were editable again.)
- [x] (2026-12-23: already fixed in c652cee) **The selection in a read-only text box cannot be seen** (found on Windows 2026-12-18, the same on macOS):
      the text is selected (Ctrl+A gives 0–21 of 21, the box has focus) and copies, but no highlight shows in a
      visible, focused Edge window. `components.css` paints `::selection` with `--accent-soft` (#eef3fd), and the
      read-only box's background is `--surface-2` (#f2f3f6), nearly the same color. In the `/present` key box the
      selection shows in strong blue. Perhaps a stronger `::selection` inside `.editor-form.read-only` (or for
      every field), for example the accent at about 25 %.

### Muse

- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) `docs/muse-space/` (`relay.py`, `architecture.md`, `specification.md`) says the presenter side is protected by the presenter key. Since core 2.0.0 `GET /present` is served without a key (it shows only a key box); `/present/qr`, `/present/page-pic/...` and `/api/presenter/*` still answer 403 without it. Check that the relay still blocks the presenter side as intended. Core 2.0.0 also lets a launcher set the key with `SIMPLE_ARS_PRESENTER_KEY`.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) **Wrong-key pause and the relay (important):** core 2.0.0 pauses a visitor for one minute after 8 wrong
      presenter keys within 10 minutes (and everyone without a right key after 40 in total). The visitor is the
      `CF-Connecting-IP` header when the request comes from the same computer, else the client address. If
      `relay.py` forwards presenter requests from its own address without that header, every visitor looks like
      the relay: 8 wrong keys from anyone pause the presenter too. The relay should pass the real visitor's
      address in `CF-Connecting-IP` (it is trusted only from 127.0.0.1/::1), or keep the presenter side closed to
      the public as it does today. Check that `429` with `Retry-After: 60` passes through the relay unchanged.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) **Presenter key rules:** a key set by a launcher (`SIMPLE_ARS_PRESENTER_KEY` or `--presenter-key`) must be
      4 to 200 characters of printable ASCII (letters, digits and symbols on a standard keyboard, no spaces);
      anything else stops the engine at start with exit code 2. Without one, the key is random as before.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) **New presenter address forms the docs may mention or the relay may need to allow:** `/present?q=<question
      id>` opens that question (action `goto` on `POST /api/presenter/action` with `{"action": "goto",
      "question": "<id>"}`, no `session_id`; an unknown id answers 404 `unknown_question`). The presenter page can
      be shown in an `<iframe>` on another page (simple-ars embed); a key typed in its key box is kept for that
      browser tab only.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) **Run folders:** two runs started within the same second now get their own folders (`20261218-150000`,
      `20261218-150000-2`). Anything in the Muse build that finds run folders by the name pattern
      `YYYYMMDD-HHMMSS` should also accept the `-2`… ending.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) **Caching:** the engine now sends `Cache-Control: no-cache` (with an ETag) for `/static/*` files. If the
      relay caches or rewrites headers, it should keep these so phones and the presenter never run old scripts.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) **Version notes:** `architecture.md` names the engine as 1.8.1 and the docs describe the 1.x presenter
      page; update them for 2.0.0 (the key box, `?q=`, the pause) where they describe the presenter side.

### Next design

- [ ] Try exporting a slide deck as a web page and adding the `<iframe>` by hand: does the exported HTML stay easy to edit, and do the clicker keys feel right after clicking into the frame (focus is inside the frame, so the slide deck may not get the key)?
- [ ] PowerPoint needs an https address (a named tunnel) for its web add-in; it is not part of simple-ars embed.

## Since core 1.9.0 and console 1.4.1 (main at ca079e4, 2026-12-18, not released)

### Windows: test of the redesigned console (merged 2026-12-18)

The console's pages were redesigned (sidebar, new layout of every tab). Run the console from main, in
English and in 中文, at a usual laptop window size, and check:

- [x] Every tab reads well: no text cut off or overlapping, the Chinese text in a proper font, the credit
      line "Simple Audience Response System by Samson Chen, …" at the bottom of every page.
      (2026-12-18, Windows 11 VM, Edge at 1366×768 and 1024×768, console 1.4.1 on main at a7bc271, through Playwright with screenshots; console tests on Windows 581 passed, 26 skipped.) All six areas in English and 中文: nothing overlaps, the credit
      line is at the bottom of each, with the zh-tw address on Chinese pages. Chinese is drawn in Microsoft
      JhengHei (微軟正黑體) on both pages, asked from Edge per text node. **Fixed (97db805):** Chinese in the
      monospace font (the Settings path, set file names, code fields) was drawn in MingLiU (細明體), since
      `--font-mono` had no Chinese font and Windows falls back to MingLiU; now `"PingFang TC", "Microsoft
      JhengHei", "Noto Sans TC"` follow Consolas (Latin stays Consolas; a Mac falls back to PingFang as before).
      **For the main builder:** set titles in Question sets are cut at the bottom (see the console follow-up
      item "Set titles are cut at the bottom").
- [ ] Settings → Question sets folder: with the console's own folder it says "The console's own folder" and
      shows the whole `…\AppData\…` path under it, wrapping only between folder names; the same for a folder
      you choose.
      Partly checked 2026-12-18 (same setup): the own folder is named in words with the whole path under it,
      and a chosen folder shows its path. **Wraps inside a folder name that has a space:** with
      `…\scratchpad\教學 資料\第一學期 課程題組\普通物理 一 (週二班)` the line broke inside "第一學期 課程題組" at
      1366 px and inside "教學 資料" at 1024 px. Not Windows only (macOS has "My Drive", "Google Drive"); see the
      console follow-up item "Paths wrap inside a folder name".
- [x] Question sets: Add the sample sets puts them in a folder "Samples" (範例題組). Tick sets: the selection bar
      floats at the bottom without moving the list; Move to… and Delete work (Delete puts them in the Recycle
      Bin), and a message shows above the bar. Search finds sets by title, file name and folder.
      (2026-12-18, Windows 11 VM, Edge at 1366×768 and 1024×768, console 1.4.1 on main at a7bc271, through Playwright with screenshots; the same for the items below.) Add the samples made `Samples` from the English page and `範例題組`
      from the Chinese one (folder name checked on disk). Ticking two sets: the bar floats at the bottom and the
      rows do not move (the credit line moves down under it). New folder `測試 資料夾` (Chinese and a space), Move
      to… it: "2 items moved to Samples › 測試 資料夾." and the files moved; Delete asks "Move … to the Recycle Bin?
      You can put it back from there.", then the set was in the Recycle Bin with its original location in that
      folder, and "1 item moved to the Recycle Bin." showed. Search found sets by title (`plants`, `wedding
      game`), file name (`sample-quiz`) and folder (`測試`, `資料夾`, which also lists the set inside).
- [x] An error message stays until it is closed (for example: choose a question sets folder, quit the
      console, delete that folder, start the console again, press Add the sample sets).
      (2026-12-18: exactly that, on the Chinese page: the message "找不到題組資料夾。請接上磁碟，或到「設定」重新選擇資料夾。"
      was still there 9.6 s later, with its close button. It ends with the English "(The question sets folder
      is not there any more.)", as other error messages do.)
- [x] The set editor and Settings (How the audience joins, AI) have Cancel next to Save: in the editor it
      asks, then shows the set as saved; in Settings it puts the section back.
      (2026-12-18: How the audience joins: Same Wi-Fi only → Cancel → Quick Tunnel again; AI: No AI → Cancel →
      Claude Code again. Editor: title changed, Cancel asked "Drop your changes and go back to the set as
      saved?", Yes put the title back and took "Unsaved changes" away; the file was not touched.)
- [ ] Class: the set picker opens folders, searches, and works with the keyboard (arrows, Enter, Esc).
      Start a class with the Quick Tunnel: the page lists the steps with a clock (Start simple-ars, Get an
      address from Cloudflare, Wait until the address works, Check the audience link), says "(tunnel 2 of 5)"
      when a tunnel is replaced, and shows the "Please be patient" note.
      Partly checked 2026-12-18: the picker opened with focus in its search; arrows moved the highlight, Enter
      chose a set and closed it, Enter on `測試 資料夾` opened that folder, Esc closed it with the set unchanged,
      typing `safety` then Enter chose Safety Training Check, and `測試` found the set in that folder. Two Quick
      Tunnel starts (English 45 s, 中文 73 s, core from main with `PROGRESS_JSON`): the four steps ticked off one
      by one with the clock, and the note and its link showed, in both languages. Not seen: "(tunnel 2 of 5)",
      as the first tunnel worked both times.
- [x] The console's window says "Keep this window open during class. Stop the class first, then close this
      window to quit." (in Chinese too, without broken characters).
      (2026-12-18: read from the console window's own text: the English line as written, and
      "上課時請保持此視窗開啟。要結束時，請先結束上課，再關閉這個視窗。" with `chcp 65001` as the start file does and also with
      the default code page 437.)
- [x] Results: search by title, file name or date.
      (2026-12-18: two classes found by `wedding`, `sample-party`, `Dec 18` and the folder date `20261218`,
      none by `xyz`; on the Chinese page by `12月18日` and `12月18`. `2026-12-18` finds nothing, which is fine as
      the page never shows that form.)

### Console follow-up

- [x] **Set titles are cut at the bottom** (found on Windows 2026-12-18, probably on macOS too): in Question
      sets the title is a button, and every button has `line-height: 1` (`components.css` `button, .button`),
      while `.list-row .row-title` has `overflow: hidden` for the "…". So the box is 14 px for 16 px of text, and
      the tails of g, y, p, Q (and Chinese) are cut off: "Electricity Quick Quiz" loses the tail of the y and the
      Q (seen enlarged, with and without the clipping). Results titles are spans and are fine. Probably
      `line-height: var(--lh-md)` on `.list-row .row-title`. (Done 2026-12-18, dca373a: that line height.)
      Checked on Windows 2026-12-18 (ac59b6e, Edge): all 16 sample set titles, English and Chinese, now have a
      20 px box for 20 px of text (was 14 for 16).
- [x] **Paths wrap inside a folder name** (found on Windows 2026-12-18, the same on macOS): `breakablePath()` in
      `settings.js` adds a break after each `\` or `/`, but the browser still breaks at a space inside a name
      (`word-break: keep-all` only stops breaks between Chinese characters). Maybe put each part in a span with
      `white-space: nowrap`. (Done 2026-12-18, dca373a: each part is a `span.path-part` with `white-space: nowrap`.)
      Checked on Windows 2026-12-18 (ac59b6e, Edge): the same `…\教學 資料\第一學期 課程題組\普通物理 一 (週二班)` at
      1366, 1024 and 800 px wide breaks only after a `\`, never inside a part.
- [x] The browser check fails on Windows every time (5 of 5, with Edge) at "a set a class is using has no
      Change with AI", the step already noted as flaky on macOS. What it showed: the "In class now" tag was
      already on the Plants review row before `store.lock(plants)` (the lock step passed at once, before any
      poll), so the list was stale from an earlier step. After `store.unlock`, `/api/state` and `/api/folder`
      both said `locked: false`, the page polled `/api/state` every 5 s and read `/api/folder` again 20 s
      later, yet the row kept the tag and had no Change with AI 35 s after the unlock. No search was active.
      Steps 1–40 passed. To run the check with Edge on Windows the browser needs the real `USERPROFILE`
      (the check points HOME and USERPROFILE at a scratch folder, and Edge then refuses to start); Playwright's
      own Chromium was not installed here.
      Not reproduced on macOS (passes every run). The row is drawn from `/api/folder`'s `locked`, so a row that
      stays tagged after a fresh read points to the redraw throwing. Since 406656f a failing check also prints
      the errors the page threw; ad0d32d (folders seen when changed on disk) may also help. Rerun on Windows and
      note the "errors in the page:" line, if any.
      **Cause found on Windows 2026-12-18 (ac59b6e): a timing race in the check and in `sets.js`, not Windows.**
      No "errors in the page:" line (the page threw nothing). Logging each reply the page got, with the console's
      own lock list: after `#change-back` the page reads `/api/folder` again, and on Windows that reply came after
      `store.lock(plants)`, so it said `locked: true` and the row got its tag at once. `store.unlock` then came
      before the next `/api/state` poll (every 5 s), so every `/api/state` the page saw said `locked: false`, before
      and after. The state signature in `update()` never changed, so `reload()` never ran, and nothing read
      `/api/folder` again (none in the 20 s after the unlock). On macOS the folder reply probably lands before the
      lock. My earlier note that the tag was stale "from an earlier step" was wrong: the lock list was empty until
      step 41's `store.lock`. The same can happen for real when a class starts and stops within one poll (a set
      stays "In class now" until something else changes). Possible fixes: keep the `locked` values a folder reply
      showed in the signature `update()` compares (so a state that disagrees causes a reload), or in the check,
      wait until `/api/state` shows the lock before unlocking.
      Fixed 2026-12-18 (cb75082): `update()` also reads the folder again when the lock tags it shows disagree with
      the latest state. The check itself is unchanged, so it still tests this. Close after a Windows rerun passes.
      Checked on Windows 2026-12-18 (e88a967, Edge): step 41 passes. The check then stopped at step 81 (Open
      folder), a Windows-only bug in the check: there the command is one Explorer command line, not a list, and
      `" ".join()` spread it out letter by letter. Fixed in 92110ab; after that ALL STEPS OK (93), and the console
      tests 582 passed, 26 skipped.
- [x] (2026-12-23: done; the console reads `PROGRESS_JSON` and its lowest core, 2.2.2, sends it) The Quick Tunnel's own steps on the Class page need the core's `PROGRESS_JSON` lines (on main since
      c64de30, not released). With core 1.9.0 those steps tick off together when the link check starts. No need
      to raise the console's lowest core version for it.

## Since core 1.8.3 and console 1.3.3 (main at b67dae6, 2026-12-17, not released)

### Muse: Muse space docs (`docs/muse-space/`)

- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) Question-file keys were renamed in the core and the old names are now errors:
      `select: many` → `multiple: true`, and `name_check:` → `ai_moderation:` (one switch for the AI name check
      and the AI check of text answers). Files that still use the old names: `specification.md`,
      `build-procedure.md`, `prompts/build-en.md`, `prompts/build-zh-TW.md`, `reference/README.md`,
      `reference/relay.py` (about 35 places). Check with `git grep -n "select\|name_check" docs/muse-space`.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) New question-file options the Muse build may want to offer: `time_limit: [0, 0]` (answering opens at
      once, no time limit; `[R, 0]` reads first), `word_cloud: false` (an answer list instead of a word cloud),
      `multiple: true` on text questions (several answers per person; the projector shows "12 answers ·
      8 people"). See `docs/decisions.md` Q57–Q62 and the question-file pages on the website.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) Check whether the Muse build reads run folders or makes reports; run folders now have `questions/` and
      `run.lock`, and the report tool finishes runs that did not stop.
- [x] (2026-12-22: no longer applies; the Muse docs were rewritten for hosted mode, with no relay, and the console owns question files, runs and reports) `build-procedure.md` (around line 309) says the question creator has "four settings"; the
      `/make-ars-questions` skill now asks five (timing was added, and the AI check is also asked for
      anonymous files that have a text question).

### Windows: test of the console

- [x] (Replaced 2026-12-17 by the item "Console file dialog without PowerShell" below: the PowerShell dialog
      this item describes is gone.) In Settings → How the audience joins → My Cloudflare named tunnel, both
      **Choose file…** and **Import tunnel file (.zip)…** open the file dialog in front of the browser (Edge and Chrome). If it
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
- [x] Core tests on Windows: `uv run pytest` in the core has 11 failures on Windows (run through the
      console's `test_separation.py::test_core_works_without_console`): 8 in `tests/test_tunnel.py` (the fake
      cloudflared cannot start: `WinError 193`, and timeouts), 2 in `tests/test_pictures.py`, 1 in
      `tests/test_theme.py::test_logo_checks`. Not looked into yet; probably test-only (shell scripts and
      POSIX paths), but check.
      **For Windows to fix (2026-12-17):** `git pull`, run `uv run pytest` in the core, and fix the
      failures there. Fix the tests (for example a fake cloudflared that Windows can start, paths built with
      `pathlib`), not the core's behavior; if a failure is a real core bug on Windows, write it here instead
      of changing the core. The tests must still pass on macOS. Commit; do not push. Mark this item done
      with the commit.
      **Done 2026-12-17 (12748bb core tests, bca2519 console test).** All test-only: `test_tunnel.py` now
      uses a Python fake cloudflared started with `sys.executable` (an autouse fixture routes `.py` programs
      through it); theme and storage tests wrote Windows paths into YAML/JSON without escaping. The merge of
      results-tab/codex-ai added 7 more Windows failures, also fixed: 6 in `test_codex.py` (tests that pretend
      to be Linux need `os.killpg`/`signal.SIGKILL`, which Windows lacks) and 1 in `test_storage.py`; and
      the console test `test_aidetect.py::test_codex_candidates_and_find`. On Windows: core 841 passed,
      8 skipped; console 414 passed (+ the 2 fixed), 24 skipped. On macOS after the merge (ca24858): core 849 passed, console 442 passed. No core bug found. One
      behavior to decide: `pictures.py` names a picture in messages with the system's path form, so Windows
      shows `figures\x\bad.png` although the question file says `figures/x/bad.png`; the test now expects the
      system's form. If messages should show the path as written, that is a core change.
- [ ] Console file dialog without PowerShell (`windialog.py`, 2026-12-17): in Settings → My Cloudflare named
      tunnel, **Choose file…** and **Import tunnel file (.zip)…** should open in a few seconds (was about
      25 s), in front of Edge and Chrome, with a taskbar button that has the dialog's title. Check: the
      file filter (yml / zip, and All files); Cancel; a file in a folder with a Chinese name and spaces;
      hidden `.cloudflared` shown; text sharp on a scaled (125 %/150 %) screen; no black console window
      flashes. If it fails, the page shows the dialog's error message.
      Partly checked 2026-12-17 (Windows 11 VM at 100 % scale, console 1.3.3 at 2e69744, Chrome and Edge;
      buttons pressed through the console's API with the browser in front, windows measured with Win32
      calls): the dialog showed in 0.46–0.82 s (PowerShell: about 25 s), was the foreground window over
      Chrome and over Edge for the whole 3 s watched, and its owner window has a taskbar button
      (`WS_EX_APPWINDOW`) with the dialog's title. Filters: "Cloudflare config (*.yml;*.yaml)" / "Tunnel
      file (*.zip)", then "All files (*.*)". Cancel → `{"chosen": false}`. A file in
      `…\測試 資料夾 tunnel\.cloudflared\課堂 tunnel.yml` came back intact and passed the config check. A hidden
      `.cloudflared` folder was listed although Explorer hides hidden files here (`Hidden = 2`). No new
      console window appeared. The dialog is per-monitor DPI aware. Still for a person: text sharp at
      125 %/150 % (this screen is 100 %), and a look at the screen to confirm what the measurements say.
- [x] Console Results tab: **Delete** on a class moves its folder to the Recycle Bin (Restore puts it back in
      the results folder and the class shows again); Delete is refused while that class is running.
      (2026-12-17, Windows 11, console at 2e69744, through the console's API with a test class started with
      join option "none": while it ran, Delete gave 409 "This class is still running. Stop it first." and
      left the folder; after Stop, Delete moved it to the Recycle Bin with its original location; the
      Recycle Bin's Restore put it back and `/api/runs` listed it again with its title.)
- [x] Console Question sets tab: **Delete** on a set moves its folder to the Recycle Bin; Restore puts it back
      and it shows again in the tab (the class part of this item was checked, see below).
      (2026-12-17, Windows 11 VM, console 1.4.0 / core 1.9.0 at ec1f621 plus the fixes below, a console with its own data folder driven through its API): deleting a set moved its `.yaml` and each of its pictures to the
      Recycle Bin with their original folder (`教學\生物 秋季`); restoring them all brought the set back in the
      tab and it passed the check. A deleted folder is one Recycle Bin item and comes back whole. Note: a set's
      pictures are separate Recycle Bin items (10 for `sample-pictures`), so restoring only the `.yaml` gives
      a set without pictures (see Main builder below).
- [ ] Console question sets folder (console with question set folders, 2026-12-17): in Settings → **Question sets folder**,
      press **Choose folder…**. The folder dialog (`windialog.py`, `SHBrowseForFolderW`) opens in front of
      Edge and Chrome within a few seconds, starts in the current question sets folder, and returns a folder
      with a Chinese name and spaces (for example `D:\教學 資料\題組`): the page shows that path exactly.
      Cancel changes nothing. Text sharp on a scaled (125 %/150 %) screen; no black console window flashes.
      Partly checked 2026-12-17 (Windows 11 VM at 100 % scale; the button pressed through the console's API
      with the browser in front, windows measured with Win32 calls): the "Browse For Folder" dialog was the
      foreground window after 0.86 s over Edge and 0.93 s over Chrome and stayed there; its owner window has a
      taskbar button titled "Choose the question sets folder"; no console window appeared. It opened at the
      current folder `…\教學 資料\題組` and OK returned that path exactly; Cancel → `{"chosen": false}` and
      nothing changed. Still for a person: text sharp at 125 %/150 %, and choosing a folder by clicking in the
      tree.
- [ ] Choose a question sets folder on another drive (a USB stick or `D:`), with a few sets (one with a
      picture) and a subfolder in the old folder. Press **Move my sets there**: everything appears in the new
      folder, the sets open and pass the check, and the originals are in the Recycle Bin (not deleted for
      good). **Open folder** opens the new folder in File Explorer.
      Partly checked 2026-12-17: this VM has no second disk (D: and E: are CD drives). Moving to a folder on
      the same drive (`…\Sets,2026`) moved 8 items, the old folder was left empty, and the sets passed the
      check. **Found and fixed (c7f1214):** on a drive without a Recycle Bin (tried with a `subst` drive;
      USB sticks, network drives and probably Google Drive's `G:` are the same) Delete removed the set for
      good, silently: send2trash's Windows call deletes when it can't recycle. The console now asks Windows
      first (`SHQueryRecycleBinW`) and refuses with "this drive has no Recycle Bin…, so nothing was
      deleted" (in Chinese on a Chinese page, af64aaf); checked live on the `subst` drive for a set and a
      folder.
      Still for a person with a USB stick: the move itself, and that Delete there is refused.
- [ ] The same with a folder inside OneDrive and inside Google Drive for desktop (streaming mode, `G:\My
      Drive\…`): **Move my sets there** copies the sets and puts the originals in the Recycle Bin. Then put a
      file there from another computer (or the web) and check it shows up in the Question sets tab after
      opening the tab again.
- [ ] With the question sets folder in a Google Drive streaming folder, delete a set and a folder in the
      Question sets tab. If Windows can't move them to the Recycle Bin there, the page shows the trash
      message and nothing is deleted (the files are still in the folder).
      (2026-12-17: not checked, no Google Drive here. Since c7f1214 a drive without a Recycle Bin is refused
      before anything is touched; check that `G:` is refused this way and that a OneDrive folder on `C:` still
      goes to the Recycle Bin.)
- [x] Choose a question sets folder, quit the console, then rename or remove that folder in File Explorer.
      Start the console: the Question sets tab says the folder is not there and offers **Choose folder…**;
      the folder dialog still opens (in a folder that exists) and choosing a folder works.
      (2026-12-17, Windows 11 VM, console 1.4.0 / core 1.9.0 at ec1f621 plus the fixes below, a console with its own data folder driven through its API): after the folder was renamed the console started with
      `available: false`; listing and New set said "The question sets folder is not there any more." and the
      folder was not made again. The folder dialog opened (at `C:\Users\<me>` when the current folder is
      missing) and choosing an existing folder made the tab work again.
- [x] Choose **Documents** as the question sets folder. Its hidden `My Music`, `My Pictures` and `My Videos`
      junctions must not break the Question sets tab: the tab lists the sets and folders, and the junctions are
      not shown as folders.
      (2026-12-17, console at ec1f621: with Documents chosen (mode "use"), the tab listed only `PowerShell` and
      `WindowsPowerShell`; the three junctions were not listed and `My Music` gives "no such folder";
      nothing in Documents changed.)
- [x] In folders with Chinese names on an NTFS drive (for example `D:\教學\生物`), move, rename and delete a set
      that has pictures: the pictures follow (or go to the Recycle Bin with the set), and the set still passes
      the check.
      (2026-12-17, on `C:` (NTFS), console at ec1f621: made `教學\生物 2026`, moved `sample-pictures.zh-TW` and
      `sample-math-ee.zh-TW` there (their `figures\…` followed), renamed the set to `看圖 回答` and the folder to
      `生物 秋季`: the check passed after each step; delete and restore as in the Delete item above.)
- [ ] A deep OneDrive path longer than 260 characters (folders inside folders): the sets there are listed,
      open, save, move and delete without errors.
      Partly checked 2026-12-17 on `C:` (not OneDrive), `LongPathsEnabled` = 0 (the Windows default):
      **problems, see Main builder below.** New folder past 260 characters → 400 with the raw
      "[WinError 3] The system cannot find the path specified: '…'". A set whose own path was 252 characters
      opened and passed the check, but **Save gave 500**: the backup copy goes to
      `<data>\backups\<the set's folder path>\<set>\<time>.yaml`, which was past 260. Move and delete
      worked. Fixed in 20f3805, see Main builder below.
- [x] **Open folder** on a question sets folder whose path has a comma (for example `C:\Users\me\Sets, 2026`)
      opens that folder in File Explorer, not another one.
      (2026-12-17, fixed in 93af4a2: `C:\…\Sets, 2026` (comma and space) already worked, because Python
      quotes a path with a space; `C:\…\Sets,2026` (no space) opened **Documents**, since Explorer took the
      unquoted comma as a separator. The console now always quotes the path for Explorer; checked live.)
- [x] Console tests on Windows after the question set folders (2026-12-17, f548258): 3 test-only failures
      fixed (a sets-folder setting of `/x/y` is not a full path on Windows; a killed run's lock is freed a
      moment after the process ends; a folder name ending in a space can't be made on Windows). Console
      568 passed, 26 skipped; core 842 passed, 8 skipped.

- [ ] On a USB stick (no Recycle Bin), with sets and pictures on it: Settings → Question sets folder → a folder on
      `C:`, **Move my sets there**. Every set and picture is in the new folder and opens, and the originals are
      gone from the stick (deleted, since the stick has no Recycle Bin). (Console after 2026-12-17.)

- [x] Start the console, open its page, press Ctrl-C, and start it again at once (30f319b): it should start
      without "Port 8300 is already used by another program". On Windows the port check binds without
      `SO_REUSEADDR` (there it would let two programs share a port), as the server does; check that a port whose
      connections are closing does not block it.
      (2026-12-18, Windows 11 VM, console 1.4.1 at 98f25f6: the console ran in its own console window, with 4
      keep-alive connections and, the second time, Edge on its page; a real Ctrl-C was sent to that window. It
      stopped in 0.35–0.59 s; port 8300 then held only closing connections (`TIME_WAIT`, `FIN_WAIT_2`,
      `CLOSE_WAIT`), and a new console started at once and answered after 4.9 s, as long as a first start,
      with no port message. Still refused, as they should be: another program listening on `127.0.0.1:8301`,
      one on `0.0.0.0:8301`, and a socket only bound there (exit 2, "Port 8301 is already used…"). The same
      check for a class on a fixed port (My own address, port 8400): stopping a class and starting another at
      once passed the check while 8400 still had closing connections. Console tests on Windows: 575 passed,
      26 skipped. Testing note: a program started from a shell that ignores Ctrl-C inherits that, and then
      Ctrl-C does nothing; a teacher's own terminal is not like that.)

- [x] Close the console's window (its X) during a class, instead of pressing Ctrl-C. (Asked by Samson
      2026-12-18; fixed in 7cc1f7f.) Found on the Windows 11 VM, console 1.4.1, a class with "No tunnel" and three
      text answers, the console in its own console window: closing it is not like Ctrl-C. The console and the
      engine were gone in 0.1–1 s, the class was not stopped ("class: stopping" was never logged), and the run
      folder had `events.jsonl` and `state.json` with the answers but no `sessions.csv`/`answers.csv`. In 4 of
      5 tries the engine died first (exit code 3221225786, 0xC000013A), the console took that for a crash and
      deleted `class.json`, so the next start said nothing; the Results tab listed the class as "did not
      stop", and Make report there finishes it. Fixed for Windows only: when the engine ends with that exit
      code the console keeps `class.json`, so the next start shows "The last class ended unexpectedly…" with
      the folder (checked live 5 times, and with a new test; console tests 576 passed, 26 skipped). A clean stop
      when the window closes can't be done in the console: Windows ends the process as soon as its console
      handler returns (Python's only sets a flag), and the console's Python runs in a kill-on-close job of its
      launcher (`uv run`, and also the venv's `python.exe`), which gets the same close event and is ended
      within about 1 s. Tried a handler that stops the class before returning; it was cut off that way, so it
      is not in the fix. See the main builder item below for what is left.

### Windows: test of --ai codex

- [x] Install Codex with npm (`codex.cmd`), run `codex login`, then start with `--ai codex`: check the
      startup safety test says `tools locked`, a grouping call works, a call that times out stops the whole
      process tree (no leftover `codex` process), and `simple-ars-report --ai codex` works.
      (2026-12-17, Windows 11, codex-cli 0.178.0 from npm, core at 2e69744: startup printed "AI grouping
      ready (codex exec answered, model account default, tools locked)"; a text question with 12 answers was
      grouped in 7.7 s, all 12 covered, and the sort after Stop took 5.2 s; a `CodexRunner` call with a 6 s
      limit stopped after 7 s and its `cmd.exe` → `node.exe` → `codex.exe` chain was gone 3 s later;
      `simple-ars-report --ai codex` wrote the AI summary in 6.4 s.)
- [x] **Core bug on Windows (found 2026-12-17; fixed 2026-12-17 in d6e8e5d: the browser gets the full PDF path; check on Windows):**
      `simple-ars-report runs/<run>` with a relative run folder (as the README shows) gives no PDF on
      Windows: Edge prints "Failed to write file runs\<run>\ars_report_<run>.pdf: The system cannot find the
      path specified." and the report falls back to HTML. With an absolute folder the PDF is written. In
      `report.py` (around line 814) `--print-to-pdf={pdf_path}` gets a relative path, and Edge does not
      resolve it against the current folder; `pdf_path.resolve()` would probably fix it. The PDF offered
      after Ctrl-C probably has the same problem, since the default runs folder is `runs`; not checked. The
      console passes absolute paths, so it is not affected.

### Codex: confirm with users

- [x] Confirm `--ai codex` with a paid ChatGPT account and on Linux, then remove "experimental". (2026-12-18,
      Samson: works on macOS and Windows with a free account; a paid account uses the same CLI and login, so
      "experimental" is removed from the program, the console, the README, manuals and website.)
- [ ] Try `--ai codex` on Linux once: the startup safety test, the default model, and that grouping, sorting
      and name checks work.
- [ ] Try the console's AI question writing with Codex (not tested live).

### Console follow-up (needs a core release first)

- [x] After the core release, raise the console's lowest core version to it. (2026-12-17, 78c7d13: 1.9.0;
      console 1.4.0 went out still saying 1.8.0, so this ships with the next console release.)
- [x] Release the console only after the core release that has the copy/finishing/renamed keys, together with
      raising `MIN_CORE_VERSION`: the console writes `multiple`/`ai_moderation`, which core 1.8.x rejects,
      and its Results tab needs the core's `run_summary`. (Done: core 1.9.0, then console 1.4.0, 2026-12-17.)
- [x] The console's question editor switched to `multiple` and `ai_moderation`, shows the new keys
      (`word_cloud`, `multiple` on text, `[R, 0]`), and its two failing tests and the browser check's
      select-all step are fixed (2026-12-17, branch results-tab). Still open: raise the lowest core
      version it needs after the core release (first item above).
- [x] Retake the console screenshots (tools/site_screens.py in the console project) once its demo sets no longer write the retired `select` key: Settings now has the "ChatGPT (Codex, experimental)" choice; then put it in the Settings screenshot's alt text on the console quick-start pages (en, zh-tw). (2026-12-17, branch results-tab.)
- [x] Small polish left from the tunnel import review: the reason a zip is rejected is English only;
      the Replace question can outlive a change of join option; CHANGELOG "Fixed" line says "has" (should
      be "have"). (The CHANGELOG "have" slip is fixed, 2026-12-17; the other two fixed 2026-12-17 in 2061017.)

### Main builder (macOS): left from the Windows test on 2026-12-17

- [x] Run the console tests on macOS once after 1d7257a: it changed `tests/test_filedialog.py` (macOS and
      Linux dialog tests now use `PurePosixPath`), `tests/test_release.py`, `tests/test_macapp.py`,
      `tests/test_bundle.py`, `tests/test_sets.py`, and how `sets.py`/`bundle.py` write set files
      (`newline=""`). It was only run on Windows.
      (2026-12-17: 410 passed on main after 1d7257a; the 3 failures were the two known editor tests and
      test_separation, fixed in ca28193 and on branch results-tab; main at 6aeda99: 440 passed.)
- [x] Decide how to fix the slow Windows file dialog (about 25 s, see the first Windows item above):
      a dialog without PowerShell, or an "Opening the file dialog…" note in the page. Can be written on
      macOS; its speed must be checked on Windows. (2026-12-17, Samson chose no PowerShell: the console runs
      `windialog.py` in a child Python, the system dialog through ctypes; to be checked on Windows, see the
      Windows item.)
- [x] Look into the 11 core test failures on Windows: moved to the Windows section ("Core tests on
      Windows"), to be fixed on Windows where the failures can be seen (2026-12-17).

### Main builder (macOS): left from the Windows test of the question sets folder (2026-12-17)

- [x] Run the console tests on macOS after f548258, 93af4a2, c7f1214, af64aaf and 20f3805 (`setsdir.folder_command`
      now returns a command line string on Windows; `trash.move` checks `trash.has_recycle_bin` first, always
      True off Windows; new keys `reason.no_recycle_bin` (also in `sets.js`) and
      `error.trash_failed.no_recycle_bin`, sent as `reason` by `/api/sets/delete` and `/api/runs/delete`;
      20f3805: `setpaths.long_form` (the path as given off Windows) for backups, `setpaths.os_problem` for OS
      errors in `setmoves.py`).
      (2026-12-17, main at fcb82f8: console 600 passed, core 850 passed, browser check ALL STEPS OK; one earlier
      browser-check run failed once at step 6 and once at step 40, then passed twice; not looked into further.)
- [x] Long paths on Windows: Save gave 500 once a set's backup path (`<data>\\backups\\` + the set's folder path)
      passed 260 characters, and a folder past 260 showed the raw "[WinError 3] …". Fixed on Windows
      (20f3805, 2026-12-17): backups are written and moved with the `\\?\` form of their path (Windows only;
      the backup layout is unchanged), and such errors say "the path is too long for Windows (over 260
      characters); use shorter folder names or fewer folders". Checked live: a set at 247 characters saved,
      renamed, saved again and moved down and back, with backups at 270 characters. Not changed: a set whose
      own path passes 260 still can't be made on Windows (it gets that message). Like the other name
      messages, it is in English on a Chinese page.
- [x] A deleted set's pictures go to the Recycle Bin one by one (each is its own item, 10 for
      `sample-pictures`), so a teacher who restores only the `.yaml` gets a set without pictures. Maybe
      say in the page that its pictures are in the Recycle Bin too, or trash a set and its pictures as one
      folder. (2026-12-17, Samson: keep the system's way; the page now says the pictures are in the trash too
      and to put them back with the set.)
- [x] With c7f1214, **Move my sets there** from a drive without a Recycle Bin (a USB stick) can't put the
      originals in the trash, so every set is left where it was (the copy is removed and the reason listed).
      Decide whether that is right or whether a checked copy may delete the original there.
      (2026-12-17, Samson: a checked copy may delete the original there; done.)
- [x] English `error.trash_failed` says "The class could not be moved to the trash" also when the Delete
      button of one set fails (`sets.js` `remove()` uses `/api/sets/delete`). (2026-12-17, aa5253d: "It could
      not be moved to the trash. Nothing was deleted.", as the Chinese already said.)

- [ ] The console browser check sometimes fails at "a set a class is using has no Change with AI"
      (`tools/ui_check.py`: after `store.unlock(plants)`, the row's Change with AI button does not come back
      within 20 s). Seen 2026-12-17 four times in about a dozen runs on macOS, twice in a row once; then 4 passes
      with debug output added, so not caught. Also once at step 6. Find the cause (the page's reload after a
      lock change, or the state cache) before trusting a failure there.

### Main builder (macOS): left from the Windows test of closing the console window (2026-12-18)

- [x] On Windows, closing the console's window during a class does not stop the class: the console and the
      engine are ended at once, the results files and the report are not written, and since 7cc1f7f the next
      start says "The last class ended unexpectedly…" (see the Windows item "Close the console's window").
      Left for you to decide:
      - The console prints "Keep this window open during class; close it to quit." (`KEEP_OPEN` in the console's
        `__main__.py`, also in Chinese). That is right on macOS (closing
        Terminal sends SIGHUP, which the console catches and then stops the class cleanly; not checked on a
        Mac in this test) but on Windows it tells the teacher to do the one thing that skips the clean stop.
        Maybe say on Windows "stop the class first, then close this window", or "press Ctrl-C to quit", or
        add a Quit button to the page.
      - Core: `stop_signals()` in `src/simple_ars/__main__.py` says SIGBREAK is "also what a closing console
        window delivers". Python does get it as SIGBREAK, but Windows ends the process as soon as the C
        handler returns, before Python runs the handler: the engine the console starts died that way, exit
        code 0xC000013A, no results written. simple-ars run in its own terminal on Windows probably does the
        same when its window is closed (not tested). A blocking
        `SetConsoleCtrlHandler` handler would have up to about 5 s, but under `uv run` (and a venv's
        `python.exe`) the launcher's kill-on-close job ends the process within about 1 s anyway. So probably
        only the comment and the docs need to change (Windows: use Ctrl-C; a run that did not stop is
        finished by `simple-ars-report`). The core is yours, so this is not changed here.
      Done 2026-12-18 on branch console-redesign: the console's window line now says "Keep this window open during
      class. Stop the class first, then close this window to quit." on every system, and the quick starts say to
      press Stop class before closing the window (on Windows, closing it during a class leaves the class for Make
      report in Results). No Quit button (that would be a new feature). Core: the `stop_signals()` comment,
      docs/for-ai-agents.md and decisions.md Q51 now say that closing a Windows console window is not a clean
      stop (5b0c346).

### Next design: past runs and making the report again

- [x] Built on branch results-tab (2026-12-17). Agreed scope (2026-12-17): a list of past runs in the console, open each one's results, and make its
      report again, also for a run that ended without Stop (laptop shut down). No continuing an interrupted
      class. First a core change that any launcher can use: finish an unfinished run from `state.json`
      (write the missing `sessions.csv`/`answers.csv` rows), then the console screens.
