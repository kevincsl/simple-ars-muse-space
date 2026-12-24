# Changelog

Changes that matter to people running simple_ars. Newest first. The version is in `pyproject.toml`.

`uv run python tools/release.py [patch|minor|major]` makes each new version's section from the commit subjects since the last release and the notes written by hand under "Unreleased": `claude -p` sums them up, and the full commit list is folded below.

## Unreleased

## 2.3.0 — 2026-12-24

### New

- simple-ars in slides: add `&nav=off` to a slide's address (`/present?q=<id>&nav=off`) and that slide shows no Previous and Next buttons. Without it nothing changes. Both slide skills can set it for each slide, and suggest it for slides with one question. HTML decks made earlier have to be made again to get it.
- There is now an agent hosting guide in `docs/agent-hosting`, next to the Muse space docs. It works in Muse but does not replace the Muse space docs.
- The agent hosting guide has ready-to-paste build prompts in English and Chinese, and a separate build procedure for the agent.
- The agent hosting guide lists which agents work and three questions to ask an agent first. Vendors may change their policies.
- Google Antigravity works for agent hosting too. It needs at least the Google AI Pro plan, which is a paid plan.
- The agent hosting guide includes a result for OpenAI's DOT.
- The Muse section of the website now links to the guide for trying other AI agents, with a short note that names Google Antigravity (paid plan).

### Changed

- Question, scoreboard and text pages show the QR code without the address and session code under it. The session code stays in the top right corner and the address on the title page. The QR code gets smaller when a very tall title leaves too little room.
- With the agent hosting build prompts, the agent first checks whether simple-ars can run on its VM. A VM that is replaced now and then but keeps its files is fine.
- In agent hosting, the agent does not test the tunnel connection. The teacher tests it with the first class.
- The Muse space docs are now for core 2.2.5 and console 1.9.4.

### Fixed

- Formulas in titles: Safari and PowerPoint for Mac no longer show a stray "…" inside a formula or cut off the bottom of a fraction.
- Muse build prompts are in a text box again, with a copy button on GitHub.
- Muse space: timed-out AI requests are cleared.
- Muse space: the permission notice follows the console's language.

<details>
<summary>All commits (22)</summary>

- Muse space docs: now for core 2.2.5 and console 1.9.4 (693fc28)
- Muse build prompts are in a text box again, with a copy button on GitHub (6c0d6d4)
- Agent hosting guide: moved to docs/agent-hosting, next to the Muse space docs (a4a5eeb)
- Agent hosting: ready-to-paste build prompts in English and Chinese, and a separate build procedure for the agent (c59bcc7)
- Agent hosting: the agent doesn't test the tunnel connection, the teacher does with the first class (2c729d7)
- Agent hosting guide works in Muse; it stays next to the Muse space docs and doesn't replace them (ac1cb11)
- Agent hosting: three questions to ask an agent first, and which agents work (3cfe4b1)
- Agent hosting: the build prompts have the agent check first whether simple-ars can run on its VM (e3ba4b7)
- Agent hosting prompts: a VM that is replaced now and then but keeps its files is fine (700a980)
- Agent hosting: result for OpenAI's DOT (98c9a7b)
- Muse space: timed-out AI requests are cleared, and the permission notice follows the console's language (c68a695)
- Website: the Muse section links to the guide for trying other AI agents (b6bb090)
- Website: shorter note about trying other AI agents (2963d85)
- Agent hosting: the README says the build prompt asks the three questions, and that vendors may change their policies (18da11f)
- Slide skills: hide the Previous and Next buttons on chosen slides, suggested for slides with one question (3b4291a)
- simple-ars in slides: nav=off in the address hides the Previous and Next buttons on that slide (203a2d5)
- Agent hosting: Google Antigravity works too, with a paid plan (9fbb5aa)
- Agent hosting: credit Kevin for checking Google Antigravity (9573d17)
- Presenter screen: only the QR code beside a question, without the address and session code under it (cdc6e4e)
- Website: the note about other AI agents names Google Antigravity (paid plan) (e14f0eb)
- Formulas in titles are shown whole in Safari and PowerPoint for Mac, without a stray "…" inside them (8d5acad)
- Agent hosting: Google Antigravity needs at least the Google AI Pro plan (8bceadb)

</details>

## 2.2.5 — 2026-12-23

### Fixed
- Word cloud: when answers that mean the same thing are in two languages with the same alphabet, such as English and Spanish, the circle now shows both wordings. Before, only one was kept.
- Word cloud: with more than about 40 answers, the AI gets more time to group them (up to 90 seconds instead of 30), so a big audience is less likely to end up with an ungrouped cloud.

<details>
<summary>All commits (4)</summary>

- To-do: a deck made by /make-ars-in-powerpoint works in a live slide show on a Mac (f85449c)
- Website: new pictures of the Muse space, which now shows the console (74cb78e)
- Word cloud circles keep the wording of every language, also English with Spanish, and big audiences get more time for grouping (598f0e7)
- Website and README: the English word cloud picture shows English and Spanish (4dde570)

</details>

## 2.2.4 — 2026-12-23

### Fixed
- After an update, browsers, phones and PowerPoint no longer keep running the old pages for up to 4 hours when simple-ars has its own Cloudflare address. They load the new pages at once.

<details>
<summary>All commits (2)</summary>

- Changelog: skill names in 2.2.3 (6f40b77)
- After an update, browsers, phones and PowerPoint load the new pages at once, also behind Cloudflare (b9f2aa1)

</details>

## 2.2.3 — 2026-12-23

### New
- New skill `/make-ars-in-powerpoint`: takes your PowerPoint deck and your question file, and gives you a new copy of the deck with the simple-ars boxes in place. Download it from the website.

### Changed
- The presenter screen's key box takes the whole presenter link, or just the key. It says so, and a pasted link no longer counts as a wrong key. A whole terminal line, or several lines, works too, here and in slides.
- In slides (PowerPoint and decks made by `/make-ars-in-html-slides`), a class with a new presenter key asks for the new link once, and every question slide then uses it. HTML decks made before this need to be made again for that.
- Slides are now told when the presenter key is refused.
- The skills now have matching names: `/make-ars-questions`, `/make-ars-in-html-slides`, and `/make-ars-in-powerpoint`.
- The console quick start on the website now shows the set editor as it is now.

### Fixed
- `/make-ars-in-html-slides` on Windows no longer stops while listing a deck whose text the system's code page lacks (for example Chinese on an English Windows).
- PowerPoint add-in: decks keep working after an update, and the sample decks open on a Mac. The add-in manifest's version is now a deck format version (`1.0.0.0`) that releases leave alone.

<details>
<summary>All commits (20)</summary>

- To-do: the note on the separation test no longer names the console's folder (a546c01)
- Muse space docs rewritten for hosted mode (core 2.2.2, console 1.9.2), with the old relay's test removed (091d586)
- Project notes: which builder session to use for Windows and Linux work (5de6c81)
- Project notes: sessions working together commit and push on their own, releases stay with a person (47ade22)
- To-do: two finished items ticked off, the question ID test on Windows added (0a9c0c8)
- To-do: Windows results for the question ID layout and the slides sample deck (2729733)
- /make-ars-in-html-slides: listing a deck no longer stops on Windows when its text is not in the system's code page (3646e41)
- To-do: the fixes for the Windows results, to be confirmed there (b611468)
- PowerPoint add-in: the manifest's version is now a deck format version (1.0.0.0) that releases leave alone, so decks keep working after an update and the sample decks open on a Mac (5138075)
- To-do: the Windows fixes are confirmed, and why the run lock test fails now and then (c52bf5c)
- Tests: the run lock tests wait for the lock to go, which takes a few ms longer on Windows (a4c8295)
- Project notes: PowerPoint can only be tested on a Mac for now; the deck format fix is confirmed there (6bd6c2a)
- Skills have matching names: /make-ars-questions, /make-ars-in-html-slides, and /make-ars-in-powerpoint (planned) (010d732)
- Website: the console quick start shows the set editor as it is now (3dc614b)
- New skill /make-ars-in-powerpoint: puts your simple-ars questions into a copy of your PowerPoint deck (f6cbbdb)
- To-do: checks still open for /make-ars-in-powerpoint (90b976d)
- /make-ars-in-powerpoint can save the slide list to a file itself, so Windows PowerShell does not garble Chinese (b46cda7)
- The presenter key box takes the whole presenter link, and slides are told when the key is refused (24f9d15)
- /make-ars-in-html-slides: a deck asks once for the new link when the presenter key has changed (963eb7e)
- The presenter link can be pasted with the words around it, as whole terminal lines, in the presenter screen and in HTML decks (4652f3f)

</details>

## 2.2.2 — 2026-12-22

### Changed
- The Muse section of the website now describes the space as it is now. It covers the console's own page, downloads to the chat and the Pinggy Pro token in Settings.

### Fixed
- Wrong presenter keys from others behind the same address (a Pinggy tunnel, one classroom Wi-Fi) no longer pause the presenter.

<details>
<summary>All commits (4)</summary>

- Website: the Muse section describes the space as it is now, with the console's own page, downloads to the chat and the Pinggy Pro token in Settings (7eab219)
- To-do: review of the rewritten Muse docs, and the old Muse items closed (7527237)
- Wrong presenter keys from others behind the same address (a Pinggy tunnel, one classroom Wi-Fi) no longer pause the presenter (1090130)
- To-do: Muse's revision fixes the review items; what committing the rewrite needs (650f442)

</details>

## 2.2.1 — 2026-12-22

### New

- The console has a hosted mode. An app that reaches the console only through JSON calls can now show the console's own page.
- The console page now works on a phone.
- An app that draws its own controls over the bottom of the page can tell the console how tall they are. The selection bar and messages then stay above them.

### Changed

- The console now needs simple-ars 2.2.0 or newer for Pinggy tunnels and GIF pictures.
- A hosted page lists only the public presenter link.
- In hosted mode, Settings shows only what means something inside the app. The phone QR opens at the public address.
- When a hosted page can't reach the console, it says the app may be restarting it.
- The named-tunnel line on a hosted page now asks the app's AI agent.
- In hosted mode, About tells the teacher to ask the app's AI agent for the logs. It no longer says the console runs on this computer.
- On the website, the PowerPoint section now follows the Claude Slides section, so the two ways to present sit together.

### Fixed

- The public-link check now waits up to 20 seconds per request, which helps with slow proxies.
- The public-link check no longer stops on a `NO_PROXY` value that it can't read.

<details>
<summary>All commits (10)</summary>

- Console needs simple-ars 2.2.0 or newer (Pinggy tunnels and GIF pictures) (54cb13e)
- docs(muse-space): console agent mode field report from a real Muse VM (2.2.0/1.8.0) (#7) (dedda16)
- Console: hosted mode, so an app that reaches the console only through JSON calls can show the console's own page (34fe9a4)
- Console: the page works on a phone, and a hosted page lists only the public presenter link (e2bfefc)
- Website: the PowerPoint section now follows the Claude Slides section, so the two ways to present sit together (23f8a1d)
- Console: in hosted mode Settings shows only what means something inside the app, and the phone QR opens at the public address (6e92eb7)
- The public-link check waits up to 20 s per request for slow proxies, and no longer stops on a NO_PROXY value httpx can't read (5f7d217)
- Console: a hosted page says the app may be restarting the console while it can't be reached, and the named-tunnel line asks the app's AI agent (42e2ff7)
- Console: an app that draws its own controls over the bottom of the page can say how tall they are, and the selection bar and messages stay above them (8426128)
- Console: in hosted mode About tells the teacher to ask the app's AI agent for the logs, and no longer says the console runs on this computer (03efbf7)

</details>

## 2.2.0 — 2026-12-21

### New

- Pictures can be GIF files, animated GIFs included, for questions, options and info pages. A still GIF is shrunk like a PNG. An animated GIF is always sent as it is, so every phone downloads the whole file (a 3 MB GIF to 100 phones is about 300 MB). `--check` and the start-up line name animated GIFs, and warn about any over 1 MB.
- New tunnel for places where Cloudflare can't be used: `--pinggy free` (no account, a plain http address that changes every 60 minutes) or `--pinggy pro` (a fixed https address, with your Pinggy Pro access token in `SIMPLE_ARS_PINGGY_TOKEN`). It uses the computer's own ssh and works through a proxy. Cloudflare stays the recommended tunnel: choose Pinggy only when ssh is the only way out. To get the token, see the "Pinggy Pro" section of the user manual.
- A Pinggy tunnel prints the same `PROGRESS_JSON` start stages as the Quick Tunnel, so launchers can show its progress.
- For scripts and AI agents: tunnel problems are also printed as `TUNNEL_JSON` lines with a code, such as `token_invalid` or `connection_blocked`. A `TUNNEL_JSON` line with the code `ok` says when the tunnel works again after a problem. See docs/for-ai-agents.md.
- New skill `/make-ars-in-html-slides`: puts the presenter screen into a Claude Slides deck, as one HTML file to present from Chrome. Download it, and a sample deck to try, from the website. It needs simple-ars 2.1.0.
- `/make-ars-questions` now writes notes lines with question ids, and points to `/make-ars-in-html-slides`.

### Changed

- The console marks the Quick Tunnel as recommended. Its Pinggy hints say to use Pinggy only where Cloudflare can't be used.
- The console clears a tunnel problem when the engine says the tunnel works again.
- A Pinggy Free session that ends after 60 minutes ("Time exceeded") is now recognized as the end of that session.
- A Pinggy reconnect leaves one line in the log, saying whether the address stayed the same.
- The link check also works for a plain-http address (Pinggy Free) behind a proxy that only allows CONNECT.
- Settings saved in the console's `.env` read back exactly as saved. A value with a line break or control character is refused.
- A Pinggy token put in the console's `settings.json` moves to `.env` at start and is never written back to `settings.json`.
- Phone pages show a link to the simple-ars website in their credit line.
- The website and user manual now cover presenter buttons, run folder files, AI calls and the embed details. The README is shorter, with a quick start, and links to the website, the user manual and the console's README. New users start with the console.
- New website screenshots, including Pinggy Free and Pinggy Pro in Settings.

### Fixed

- The PDF report works with snap browsers on Ubuntu.
- The PDF report's print browser no longer makes network calls while printing, so it can't call Google.
- Pinggy works on Windows even when the built-in OpenSSH is not in `PATH`.
- Pinggy through a proxy: a proxy address with an unencoded `/`, `#` or `?` in the password gives a fixed message and never shows any part of the address.
- Pinggy through a proxy also works when the login shell is fish, nushell or PowerShell.
- Pinggy works with a runs folder that has a double quote in its path. A runs folder with `${` in its path is refused with a clear message before anything starts.
- Two simple-ars runs with the same runs folder each keep their own ssh settings file, so stopping one no longer breaks the other.
- The Pinggy Pro access token is taken out of the environment once read, so the AI helpers, the PDF browser and ssh never get it.
- On Windows, the Pinggy key and settings file can be read only by the user.
- The `/make-ars-in-html-slides` skill works with Slides web-page exports, and with the python3 that comes with macOS. It gives a plain message for files that aren't UTF-8. It also finds the body tag in any letter case, accepts speaker-note ids with text after them, and no longer moves the slides when you click the link box or bar.

<details>
<summary>All commits (94)</summary>

- To do: new section since core 2.1.0 and console 1.7.0 (135fde3)
- Website and manual: presenter buttons, run folder files, AI calls and the embed details, which were only in the README (c162d8a)
- README: short quick start; everything else is on the website and in the user manual (6171bc7)
- README: timed questions and tips are on the website (04df710)
- README: a short section on the console, linking to its README (f0a5f75)
- Console separation rule: the root README may link to the console's README (c08c4fd)
- First-time users start with the console; the terminal quick start is for core-only use (13ee6de)
- docs(muse-space): update Muse Space reference to simple-ars 2.0.0 (#4) (02f8e1b)
- Design for Pinggy tunnels and agent mode (issue #5) (1549b7c)
- Add an ssh helper that connects through an HTTP proxy (https_proxy), for tunnels that run over ssh (8de82d5)
- ssh proxy helper: copy with buffered reads and flushes, as tested on Windows pipes (3407a44)
- Pictures can be GIF files; animated GIFs are sent as they are, with a warning above 1 MB (6981a71)
- Picture sample: a question with a small animated GIF of a bouncing ball (f4f40e5)
- Docs: pictures can be GIFs; animated GIFs are sent as they are and cost every phone their full size (8bd2345)
- To do: the console's lowest core version goes up with the GIF release (8141691)
- Pinggy tunnels through the system ssh: --pinggy free (plain http address) and --pinggy pro (fixed https address, token in SIMPLE_ARS_PINGGY_TOKEN) (a63e10b)
- Decision Q68: Pinggy as a built-in tunnel; spec updated after the Windows test (own ssh key, 127.0.0.1, -T) (60a0b01)
- Pinggy decision is Q69 (Q68 is taken by GIF pictures) (261d660)
- Pinggy on Windows: find the built-in OpenSSH even when PATH lacks it (37a04d6)
- Tests: skip the Muse tunnel-session tests on Windows, which has no fcntl (a01c499)
- Docs: Pinggy Free and Pinggy Pro in the tunnel setup guide, with their limits and measured speed (e47f883)
- User manual: how to get a Pinggy Pro access token and use it, and the --pinggy option (English and Chinese) (7045490)
- Docs for AI agents: starting simple-ars with --pinggy, the Pinggy token, proxies, TUNNEL_JSON codes and turning off the update check (853e55f)
- Decision Q69: Pinggy's limits and measured speed with 100 phones; Pinggy is for places where Cloudflare can't be used (1d5384b)
- README, changelog and CLAUDE.md: Pinggy tunnels (--pinggy free|pro) and the link to the Pinggy Pro manual section (2f51081)
- Signal socket limit for Pinggy: say why, as in Q69 (aa58abe)
- Console decisions C20 (secrets only in .env, presenter key moved) and C21 (agent mode, download opt-in, tunnel allow-list, api_version); changelog; Windows test items for Pinggy (606ff1f)
- Todo: name the console's MIN_CORE_VERSION without a console path (separation rule) (61a2509)
- Pinggy: say when the tunnel works again after a problem (TUNNEL_JSON code ok) (5570a7c)
- Console: clear the tunnel problem when the engine says the tunnel works again (d8315b3)
- CLAUDE.md: the agent docs may describe the console's API (058665c)
- Pinggy Free: recognize Pinggy's "Time exceeded" message as the end of a 60-minute session (0583929)
- Agent docs: how AI agents set up and drive the console (agent mode, seeding, tunnel codes, local API) (94ddf8a)
- Link check of a plain-http address (Pinggy Free) now also works behind an egress proxy that only allows CONNECT (33dee89)
- Agent docs: link checks go through the proxy, with CONNECT for Pinggy Free's plain-http address; the console's AI check calls the AI service (1e5a001)
- Console agent mode: check only the seeded AI at start, so no other AI service is called (05aff61)
- PDF report: the headless browser makes no background network calls while printing (3ac278e)
- PDF report works with snap browsers on Ubuntu: the page to print is written next to the PDF (e0d1c8c)
- Tests: ssh-missing tests no longer find Windows' built-in OpenSSH (one started a real tunnel) (4973f18)
- PDF report: the print browser's network goes nowhere, so it can't call Google while printing (253f83d)
- Pinggy: a reconnect leaves one line in the log, with whether the address stayed the same (3bf646a)
- Pinggy through a proxy: a proxy address with an unencoded / # or ? in the password gives a fixed message and never shows any part of the address (44ff29d)
- Pinggy through a proxy: ssh runs the proxy helper with /bin/sh, so it also works when the login shell is fish, nushell or PowerShell (0842939)
- Pinggy: a runs folder with a double quote in its path works, and one with "${" is refused with a clear message before anything starts (fcef93a)
- Pinggy: two simple-ars runs with the same runs folder each keep their own ssh settings file, so stopping one no longer breaks the other (f1250f3)
- Pinggy Pro: the access token is taken out of the environment once read, so the AI helpers, the PDF browser and ssh never get it (bcc3fb3)
- Windows: the Pinggy key and settings file are made readable by DOMAIN\user, and a failed icacls leaves a warning line (e45cda3)
- Console: settings saved in .env read back exactly (quotes, " #" and outer spaces kept), and a value with a line break or control character is refused (d9517c7)
- Console: a Pinggy token put in settings.json moves to .env at start and is never written back to settings.json (7cf5fa4)
- Pinggy on Windows: the key and config are readable by the user only (Administrators and SYSTEM removed too) (377f2f4)
- To do: the Windows Pinggy tests that passed on 2026-12-21 (d3f1ec6)
- Design: /make-ars-in-html-slides, the presenter screen inside a Claude Slides deck (b8013b1)
- Design: put the plain-chat section in order (9316b48)
- Docs: Cloudflare is the recommended tunnel; Pinggy is supported only because it needs nothing but ssh (6cecfac)
- Console: the Quick Tunnel is marked as recommended, and Pinggy says to use it only where Cloudflare can't be used (2aec3fd)
- Design: /make-ars-in-html-slides approved; the second Loom copy is the reference for the simple-ars part (77e616a)
- Plan: /make-ars-in-html-slides (f9d2ad4)
- Plan and design: a sample deck with simple-ars built in; no sub-project folder (6541366)
- Plan: the Slides export test file stays outside the repo (e2a7d19)
- Design: /make-ars-in-html-slides, the presenter screen inside a Claude Slides deck (154b33f)
- Design: put the plain-chat section in order (81536b8)
- Design: /make-ars-in-html-slides approved; the second Loom copy is the reference for the simple-ars part (3ef509f)
- Plan: /make-ars-in-html-slides (70ce100)
- Plan and design: a sample deck with simple-ars built in; no sub-project folder (3ab95d8)
- Plan: the Slides export test file stays outside the repo (804f3bf)
- Plan and design: the decision number is the next free one (Q68 and Q69 are taken) (367f8d3)
- Test fixtures: a small Claude Slides deck (2175fc7)
- Slides skill: read question ids from speaker notes and the question file (4755519)
- Slides skill: the simple-ars layer (paste box, frame per slide, corner bar, L key) (28213a9)
- Slides skill: build one HTML file from a Slides deck with the shipped player (cb659ed)
- Slides skill: browser check on our own player's output (3ee306c)
- Slides skill: a sample deck with simple-ars built in (b0bb091)
- Slides skill: instructions for Claude (75e6df9)
- Slides skill: ask for the export, where notes go, stricter key test (98845ec)
- /make-ars-questions: notes lines with question ids, and a pointer to /make-ars-in-html-slides (aad5877)
- Website download: the /make-ars-in-html-slides skill zip (7f31d01)
- Website download: the sample deck with simple-ars built in (d777d3a)
- Website and manual: present from a Claude Slides deck with /make-ars-in-html-slides (2641494)
- Records: decision, status, changelog and to-do for /make-ars-in-html-slides (f1d9883)
- Docs: /make-ars-in-html-slides needs simple-ars 2.1.0; tidy pack checks (7179f7e)
- Slides skill: add simple-ars to a Slides web-page export (209d0cd)
- Slides skill: in a Slides web-page export, clicks on the link box and bar no longer move the slides (aeb420d)
- Slides skill: browser check on a Slides web-page export (5123334)
- Slides skill: find the export's body tag in any letter case (3a7937b)
- Slides skill: an id in the speaker notes may have text after it (c3ef5bc)
- Slides skill: works with the python3 that comes with macOS; plain message for files that aren't UTF-8 (762abd5)
- A Pinggy tunnel prints its start progress (started, address, testing), like the Quick Tunnel (26adb5d)
- To do: the Muse docs still say pictures are PNG or JPEG only; where to change them for GIF (cacb2a7)
- /make-ars-in-html-slides points PowerPoint users to the website's PowerPoint section, so nothing outside the add-in names its pages (2db222e)
- Docs: no speed comparison for Pinggy; Cloudflare stays recommended, and Pinggy is the choice only when ssh is the only way out (94a1ada)
- Console: the Pinggy hints say to choose it only when ssh is the only way out, without a speed comparison (7b18fa7)
- Console: new website screenshots with Pinggy Free and Pinggy Pro in Settings; the editor shot no longer has the sticky bar across it (05b7fd4)
- Website: new screenshots; phone pages show the link to the simple-ars website in their credit line (8f42abe)
- To do: the console's website screenshots are retaken (d340ced)

</details>

## 2.1.0 — 2026-12-19

### New
- Phones see voting start and stop at once, also on speed rounds, where their network allows. Phones that cannot do this keep checking every 2 seconds as before. On the Quick Tunnel, the first 100 phones get this.
- Slides can show the title page. Use `/present?q=title` to go back to it. This stops an open vote first.
- Timed questions now open and close within a tenth of a second.
- The website has a new section on presenting from PowerPoint with simple-ars for PowerPoint.

### Changed
- The Quick Tunnel is for audiences of up to about 100 people. For more, use your own Cloudflare named tunnel. The docs and the console now say this.
- A question can no longer have the id `title`.
- Phones on a question page wait up to 0.6 seconds before following a speed round, so they do not all load the page at once.
- The website now says you run simple-ars alone, with no server or IT department, also for online talks.

### Fixed
- On Windows, Ctrl-C no longer hangs after a phone drops its connection, and no error trace shows in the window.

<details>
<summary>All commits (43)</summary>

- docs/todo.md: the console's required core version is raised (727236a)
- Website: say that you run it alone, with no server or IT department, also for online talks (e521647)
- Design for WebSocket signals when voting opens and closes (9d807d9)
- WebSocket signal design: no switch, each phone finds out for itself whether signals work (85e7188)
- Build plan for WebSocket signals (fc7f233)
- Tunnel check for WebSocket signals (576204a)
- WebSocket signal design: at most 100 signal connections on a Quick Tunnel; docs and console say the Quick Tunnel is for up to about 100 people (2ecd00a)
- Engine marks each moment voting opens or closes (4ff539b)
- Phones can listen for voting start and stop on /api/signal (cbce309)
- Signal sender never waits for a stalled phone's socket to close (7663d85)
- Timed questions open and close within a tenth of a second; signal sockets close on exit (ca8a12b)
- Question page shows voting start and stop the moment they happen (038ef8d)
- Phones the server has no room for wait a minute before asking for signals again (0ef03a4)
- Phones waiting on the title page move to a speed round at once (96152a0)
- Browser check for voting start and stop signals (9709ce0)
- Load check: 300 phones polling with signal sockets (78f0cdf)
- Load check can run without signal sockets, to compare (4b45abe)
- Docs: voting start and stop reach phones at once (c72ee83)
- Console: the Quick Tunnel choice says it is for up to about 100 people (d7f8a72)
- WebSocket signal plan: describe the console step without naming its folder (b91a4eb)
- Signal connection takes only small messages; a --public-url on a Quick Tunnel gets its signal limit too (3d48186)
- Phones spread their check after a signal and close the signal connection before moving (42dc668)
- Load check reacts to signals like real phones and ends with a pass or fail (d627a6d)
- Docs: WebSocket signals in the contributor and agent notes (421adbd)
- Question page waits up to 0.6 s before following a speed round, so phones do not all load the page at once (4e73a26)
- Spec: load check numbers with page reactions, and a softer reading of the named tunnel runs (405917d)
- Slides can show the title page: /present?q=_title goes back to it, stopping an open vote first (93d8b9f)
- The title page's slide address is /present?q=title; a question can no longer have the id title (4a14e8f)
- User manual: the title page slide (?q=title) is a step of its own in simple-ars embed (16a5bbd)
- Signal design: phones on a question page wait up to 0.6 s before following a speed round (decided) (b6a15e7)
- Load check: phones on the title page follow an opened vote at once, as the real page does (b30850e)
- Windows: Ctrl-C no longer hangs after a phone dropped its connection, and no error trace shows in the window (593520f)
- Signal check: a speed round is timed to the moment phones leave for the question, not to slow page drawing (70321df)
- Signal check: each phone's speed-round move is timed on its own; most within 300 ms, all within 1.5 s (5ff9e21)
- Website deploy also publishes the PowerPoint add-in's pages (1e10f7d)
- Core release notes leave out commits that only touch the PowerPoint add-in (6ac333e)
- Website: one line about simple-ars for PowerPoint (026d17f)
- CLAUDE.md: the PowerPoint add-in sub-project (e4fbc2b)
- docs/todo.md: the Windows tests of the signal branch are done (d333379)
- Website deploy still works without the PowerPoint add-in's folder (13b8585)
- Docs: the signal socket is on main now (a4efe9e)
- CLAUDE.md: the PowerPoint add-in is on main (af085d1)
- Website: a section on presenting from PowerPoint (c234771)

</details>

## 2.0.0 — 2026-12-18

### New
- `simple-ars embed`: put the presenter screen inside slides saved as a web page, with a frame to `http://localhost:<port>/present?q=<question id>`. A frame moves the run to its question when its slide is shown, not when it is only loaded. Reloading a slide never stops a vote. Moving to the slide of another question stops the open vote first, as Next does. A question id that is not in the file is reported in the frame.
- You can set your own presenter key with `--presenter-key` or `SIMPLE_ARS_PRESENTER_KEY` (also in `.env`). It must be 4 to 200 letters, digits or symbols from a standard keyboard, with no spaces. Without it the key is random on every run, as before.
- The presenter page asks for the key in a box when the address has none or the key is old. An eye icon in the box shows or hides what you typed. A key typed in one frame is used by the other frames on the page.
- After 8 wrong keys from one visitor (or 40 in all) within 10 minutes, key checks pause for a minute.
- Chinese pages call the presenter key 講者金鑰 everywhere.

### Changed
- Every start is a new run. Earlier versions could offer to continue a run. This is gone, and every start makes a new folder and a new session. `--resume`, `--resume-last` and `--new-session` now stop with a note. `simple-ars-report` still finishes the results of a run that did not stop.
- A text question left right after Stop Vote still gets its final AI grouping and sort.
- A round you have left no longer holds up the live round's AI call.
- Two runs started within the same second get their own folders. The second one gets `-2`.
- Browsers check simple-ars's scripts and styles before using a saved copy, so an update never runs with old ones.
- The presenter console's messages for a busy port or a bad key no longer say the same thing twice.

### Fixed
- A right presenter key no longer clears the count of wrong keys from the same address. A wrong key in the address counts once, and an old saved key is not counted as a wrong try.
- The presenter page keeps its key when a pause starts. It also rejects keys a browser cannot send, loads info-page pictures with the key, and ignores a page set to visibility hidden.
- On Windows, the presenter key box now shows only the eye icon, not Edge's own second one.
- The list of question sets no longer fails when its folder changes at the wrong moment.

<details>
<summary>All commits (42)</summary>

- simple-ars embed: design (presenter key you set, key box, /present?q=, resume removed) (2454bb5)
- Plans for simple-ars embed and the console's presenter key (5c714a1)
- You can set your own presenter key with --presenter-key or SIMPLE_ARS_PRESENTER_KEY (7a5b9dd)
- The presenter page asks for the key when the address has none, instead of an error (713056a)
- After 8 wrong presenter keys, the presenter page pauses that visitor for a minute (c0fbf8c)
- /present?q=<question id> opens that question (for slides that show the presenter screen) (d5d016b)
- A text question's final AI grouping still runs when the presenter moves on right after Stop (276068f)
- Resume is removed: --resume, --resume-last and --new-session now stop with a note; every start is a new run (ed25d37)
- Browser check for simple-ars embed (a3f5b6d)
- A right presenter key no longer clears the count of wrong ones from the same address (d6e4588)
- Decisions Q66 and CLAUDE.md: simple-ars embed, resume removed (9370e87)
- CLAUDE.md ground rules: goto is the one new presenter action (68345c8)
- Docs for simple-ars embed; resume removed from every manual (3cdf1de)
- To do and changelog for simple-ars embed (core 2.0.0) (5a90d9b)
- Browser checks on Windows stop simple-ars with Ctrl-Break, since Windows can't send Ctrl-C to another program (7d9f542)
- docs/todo.md: Windows results of simple-ars embed (core part) (8f706d2)
- Slides with the presenter screen: a frame moves the run only when its slide is shown, and a key typed in one frame opens the others (65eca44)
- Docs: a slide's frame moves the run when the slide is shown, and the key typed in one frame is used by the others (8e9a8c3)
- docs/todo.md: the slide-frame fixes checked on Windows (f89fb5e)
- Console docs: the Presenter screen settings (decision C18, quick starts, changelog) (c141a7e)
- Two runs started within the same second no longer share a run folder: the second gets -2 (9677582)
- Presenter key must be plain keyboard characters, a wrong key in the address counts once, a stale cookie is not a wrong try, a left round's AI call no longer holds up the live round, and --resume FILE gives the removed-flag note (936fbae)
- docs/todo.md: Windows results of the console's presenter key and port (0ce5f73)
- The presenter page keeps its key when a pause starts, rejects keys a browser cannot send, loads info-page pictures with the key, and ignores a page set to visibility hidden (ea446c5)
- Chinese pages call the presenter key 講者金鑰 everywhere (96ad77f)
- Console: the busy-port and bad-key messages no longer say the same thing twice; the key is 講者金鑰 in Chinese, as on the presenter page (90dd8e0)
- docs/todo.md: Windows retest of the embed fixes, and a second race in the sets list (5c80088)
- docs/todo.md: the Question sets folder race is fixed, to be confirmed on Windows (73e36ef)
- Browsers check simple-ars's scripts and styles before using a saved copy, so an update never runs with old ones (89501f2)
- docs/todo.md: the Question sets folder race is fixed on Windows; a new rare failure in the browser check (3c70846)
- Engine rebuild for unfinished runs keeps its own name (c337e31)
- Docs: only one way to start a talk (079b963)
- Presenter key box: a Show button to read the key you typed (c2a1554)
- Console docs: Show button, random key for each class, looking at a set during class (e8be29b)
- docs/todo.md: final Windows rerun of simple-ars embed (753972f)
- Presenter page key box: an eye icon inside the key field shows or hides the key (eba87cf)
- Presenter key box on Windows: only our eye button shows, not Edge's own second one (2a5d09a)
- docs/todo.md: Windows results of the key eye, random key and read-only set view (26f1ace)
- Console: random-key button only empties the field, Save keeps it; clearer text marking in read-only sets (c652cee)
- Docs for core 2.0.0: the key box's eye icon, the full changelog, the key rules in the design plan, and a to-do to raise the console's lowest core version (2f37301)
- Console quick start pages: the eye icon shows the presenter key (d51ccde)
- docs/todo.md: what the Muse build needs to know about core 2.0.0 (c693f28)

</details>

## 1.10.0 — 2026-12-18

### New
- While a Quick Tunnel starts, simple-ars prints a `PROGRESS_JSON` line at each stage (tunnel started, address received, waiting for the test, with the try number), so launchers can show progress. See `docs/for-ai-agents.md`.
- The console now offers the sample sets whenever there are no question sets. The choices are Add the samples or Don't ask again.
- After you delete a set that has pictures, the console page tells you its pictures are in the trash too, so you can put them back with the set.
- The set editor and Settings now have a Cancel button next to Save, to drop changes you have not saved yet.

### Changed
- `--ai codex` is no longer marked experimental: it works with a free ChatGPT account on macOS and Windows, and a paid account uses the same login. In the console, the AI choice is now "ChatGPT (Codex)".
- The console window and the quick starts now tell you to stop the class before closing the window. On Windows, closing the console window does not let simple-ars write its results, so stop it with Ctrl-C there.
- In the console quick start, the AI choices no longer link to the vendors' pages. The install commands below them are all you need.
- The console manuals and website pictures show the new look: the sidebar, the row menus and the proposal bar.
- The console manuals now explain the top level, the Samples folder, search in Question sets and the set picker on Class, and how the searches in Question sets, Class and Results work.

### Fixed
- On Windows, long paths now work.
- On Windows, the console starts again at once after Ctrl-C.
- Set titles and folder paths now work correctly on Windows.

<details>
<summary>All commits (28)</summary>

- docs/todo.md: question sets folder checked on Windows; long paths, pictures in the Recycle Bin and moving off a USB stick left for the main builder (9086497)
- docs/todo.md: long paths on Windows fixed (b9b22fe)
- Console quick start: the AI choices no longer link to the vendors' pages; the install commands below are all you need (bbcb6d4)
- docs/todo.md: console core floor raised, Windows fixes checked on macOS, trash message fixed (53a0b58)
- Console: after deleting a set with pictures, the page says its pictures are in the trash too, to put back with the set (0be5064)
- Console decision C16 and docs/todo.md: titles in the Class menu, pictures in the trash, moving off a USB stick (d246f22)
- Website: the console line on the home page no longer says it is new (425d352)
- docs/todo.md: the console browser check's flaky Change with AI step (cfbd3e9)
- Console: the sample sets are offered whenever there are no question sets (Add the samples or Don't ask again; no Not now) (07a2af8)
- docs/todo.md: check on Windows that the console starts again at once after Ctrl-C (349440d)
- Console: the offer of the sample sets is always there when there are no question sets (no Don't ask again) (6b9be29)
- docs/todo.md: the console starts again at once after Ctrl-C on Windows (73eef16)
- Console manuals and website pictures show the new look: the sidebar, the row menus and the proposal bar (f0c9ff9)
- docs/todo.md: closing the console's window on Windows, and what is left for the main builder (ca079e4)
- Console manuals: Top level, the Samples folder, search in Question sets and the set picker on Class (0dad5fa)
- Console manuals: how the searches in Question sets, Class and Results work (873a0dd)
- While a Quick Tunnel starts, simple-ars prints a PROGRESS_JSON line at each stage, so launchers can show where it is (c64de30)
- Docs: closing a Windows console window does not let simple-ars write its results; stop it with Ctrl-C there (5b0c346)
- Console: the window and the quick starts say to stop the class before closing the window (d606578)
- Console: Cancel next to Save in the set editor and in Settings, to drop changes not saved yet (e0493f3)
- docs/todo.md: what to check on Windows in the redesigned console (f2232aa)
- --ai codex is no longer marked experimental: it works with a free ChatGPT account on macOS and Windows (03870ca)
- Console: the AI choice is "ChatGPT (Codex)", no longer marked experimental (6f51c0a)
- docs/todo.md: Windows results of the redesigned console, and what is left for the main builder (8665bd6)
- docs/todo.md: set titles and folder paths fixed; what to try next for the Windows browser-check failure (ac59b6e)
- docs/todo.md: set titles and folder paths checked on Windows; why the browser check fails there (a7d389e)
- docs/todo.md: the Windows browser-check race is fixed, to be confirmed on Windows (e88a967)
- docs/todo.md: the console browser check passes on Windows (8144e00)

</details>

## 1.9.0 — 2026-12-17

### New

- New AI choice `--ai codex` (experimental): group text answers with OpenAI's Codex CLI logged in with a ChatGPT account (a free one works). Tested on macOS and Windows with a free account; not yet confirmed with paid accounts or on Linux. Setup is in the user manual §1.
- Questions from the audience: `time_limit: [0, 0]` opens answering as soon as you reach the question, with no time limit. `word_cloud: false` lists the answers on the projector instead of a word cloud. `multiple: true` on a text question lets each person send several answers. The last item of `questions/sample.yaml` shows all three.
- Text questions that take several answers each show both counts on the projector and in the report, for example "12 answers · 8 people".
- Answer lists show an answer only after the AI check. You can hide single answers from the presenter page. Hiding single answers is not available on word-cloud questions, where you hide terms instead.
- The presenter page takes keys and presentation clickers: → / Page Down for Next, ← / Page Up for Previous, Enter for Start Vote and Stop Vote.
- Each run folder now keeps a copy of the question file and its pictures in `questions/`, and the report is made from that copy, so editing or moving the question file afterwards no longer changes the report.
- `simple-ars-report` now finishes a run that did not stop (for example after the computer shut down) from `state.json`, then makes the report. No AI call is needed for that step. Votes are never lost and `state.json` is not rewritten, even if the question file changed after the talk.
- A running simple-ars locks its run folder: a second simple-ars on the same run (`--resume` twice) is refused, and `simple-ars-report` on a running run says it is still going.
- The console's Results tab, and folders in the Question sets tab under a folder you choose in Settings.
- Scripts to create and delete a presenter's Cloudflare named tunnel and pack its files into a zip. The delete script also removes the tunnel's DNS record when a Cloudflare API token is set up.

### Changed

- **Two keys are renamed. A question file that still uses an old key no longer loads**, and the error says what to write instead:
  - `select: many` → `multiple: true`
  - `name_check: false` → `ai_moderation: false` (it now also stops the AI from hiding text answers)
- Going back to a question now shows its last round. Only Clear Vote starts a new one.
- The AI sort of an answer list keeps running while people answer, keeps its numbers and brief, and leaves out answers you hid.
- Enter and Space on the presenter page no longer click a focused button such as an armed Clear.
- The `/make-ars-questions` skill now asks how the questions are timed and whether the AI checks answers.
- Console Results tab: Delete moves a class to the Trash (Recycle Bin on Windows), so it can be put back.
- **simple-ars-console users:** wait for the next console release before updating simple-ars. Question sets saved by console 1.2.0 or older may use `select` or `name_check` and would not load.

### Fixed

- A crash no longer loses the results of questions you have moved past. Each round is written when you leave it.
- Answer lists no longer show unchecked answers in the first seconds after start, while the AI is still being tested.
- Answers the AI check hid can no longer be tapped in the presenter's Hidden list, where a tap did nothing.
- The PDF report no longer asks macOS for a keychain, so there is no "Keychain Not Found" message when the report runs in an AI agent's sandbox or a remote login.
- The PDF report is now also written when the run folder is given as a relative path (Windows).
- On Windows, the console's file dialog now opens in a few seconds.
- A failed copy of the question file no longer destroys the run's earlier copy.
- Test runs on Windows now pass.

<details>
<summary>All commits (83)</summary>

- Design: questions that open by themselves, answer list without a word cloud, several answers per person, one AI moderation switch, and keeping a question's round (4c66baf)
- Design: keyboard and clicker control for the presenter page (7f5a775)
- Plan: open-ended questions, answer lists, several answers, ai_moderation, kept rounds, keyboard control (b901714)
- Question files: `multiple: true` replaces `select: many` and also works on text questions; `ai_moderation` replaces `name_check`; `word_cloud: false`; `time_limit` answer 0 means no time limit (4a9a9b2)
- Text questions with `multiple: true` take several answers from each person (d161f68)
- Add scripts that create and delete a presenter's Cloudflare named tunnel and pack its files into a zip (26ca45c)
- Phones can send another answer on `multiple: true` text questions (dbd7f41)
- Going back to a question shows its last round again; only Clear Vote starts a new one (b7ed162)
- Rounds are written to sessions.csv in round order at shutdown (bcb6ebf)
- Answer lists show an answer only after the AI check; the presenter can hide single answers; `ai_moderation: false` turns every AI check off (b8d0834)
- Answer lists keep unchecked answers off the projector's word data too (af5bc3e)
- AI sorting of an answer list keeps running while people answer (5c2774d)
- An answer list keeps its numbers and brief while the AI sorts it again (4592206)
- Text questions with `word_cloud: false` list the answers on the presenter screen as they arrive (5ebf1d9)
- Phone presenter check: going back to the last question now shows its stopped round (c564bfd)
- The Next button onto a question that opens at once gets the same arrow as the other Next labels (8a634a0)
- The presenter page takes keyboard and clicker keys: arrows or Page Up/Down for Previous/Next, Enter for Start/Stop (96ef64f)
- Enter and Space on the presenter page no longer click a focused button such as an armed Clear (997f4ee)
- Docs, samples and the question-file skill for open-ended questions, answer lists, `multiple`, `ai_moderation`, kept rounds and keyboard control (d79c1cb)
- A crash no longer loses the results of questions the presenter has moved past: a round is written when it is left and taken out again when it comes back (5190905)
- The round_recorded log line counts people, not answers, on questions that take several answers each (ea09078)
- Hiding single answers is refused on word-cloud questions, where terms are hidden instead (b2b95a7)
- The AI sort of an answer list leaves out answers the presenter hid (9e9327a)
- Answers the AI check hid can no longer be tapped in the presenter's Hidden list, where a tap did nothing (48b6049)
- CLAUDE.md: the open questions list is on main (5d15d0e)
- Answer lists no longer show answers unchecked in the first seconds after start, while the AI is still being tested (5193c11)
- The /make-ars-questions skill asks how the questions are timed and whether the AI checks answers, also for anonymous files with open questions (4a9955f)
- Text questions that take several answers each show both counts on the projector and in the report, for example "12 answers · 8 people" (7997e0e)
- Website: questions from the audience, questions that open at once with no time limit, several answers each, and keyboard and clicker control (3f36c02)
- Design notes no longer name paths inside the console folder (1e6462a)
- Tunnel create script: check the new address at Cloudflare's nameserver, so the local network does not remember it as missing for 30 minutes (06bda1f)
- Tunnel delete script: put "yes" in quotes in its confirmation prompt, so it is clear what to type (a2e7976)
- Tunnel delete script: also remove the tunnel's DNS record when a Cloudflare API token is set up, and explain the token in the README (1f8087b)
- Console docs: importing a named tunnel's zip (cc546c9)
- Add docs/todo.md: open work and messages for others, by version; Kevin now maintains the Muse space docs (31522f2)
- docs/todo.md groups items by topic (Muse, Windows), not by person (7769ec5)
- docs/todo.md: results of the Windows console test, and what is still open (084216e)
- docs/todo.md: what the main builder on macOS should pick up after the Windows test (378295c)
- Designs: a copy of the questions in every run, reports for runs that did not stop, and the console's Results tab (b18398a)
- Plans: question copy, run lock and finishing runs (core); Results tab and renamed keys (console) (01e4986)
- Core plan for finishing runs no longer names the console sub-project (ca28193)
- Each run folder keeps a copy of its question file and pictures, and the report reads that copy (498ae1e)
- A failed copy of the question file no longer destroys the run's earlier copy (42025b9)
- A running simple-ars locks its run folder, so nothing else changes it meanwhile (2f24b6b)
- simple-ars-report finishes a run that did not stop (for example after a shutdown) and then makes its report (7125981)
- run_summary for launchers, and docs for run copies, the run lock and finishing runs (c35e987)
- Finishing a run never loses votes or rewrites state.json, even when the question file changed after the talk (60bcb0c)
- Design: OpenAI's Codex CLI as an AI choice (--ai codex) (c075d3e)
- Plan: --ai codex in the core and the console (a88f824)
- Codex CLI support, part 1: locked-down command line and output reading (166d076)
- Codex CLI support, part 2: the runner (prompt on stdin, whole process tree stopped on Windows) (445c9e8)
- Codex runner: no quotes on its command line, safer stop on Windows, clearer error messages (f394794)
- New AI choice --ai codex (experimental): OpenAI's Codex CLI with a ChatGPT login, tools locked and tested at start (922c458)
- Docs: --ai codex (experimental) in the README, manuals, website and decisions (1efeeea)
- Docs: fix Codex links and its check command (f542608)
- Console: ChatGPT through Codex as an AI choice (experimental) (cd2d795)
- Plans: the console part of the Codex plan moves into the console's docs (df7ad5e)
- Console pages: keep the Settings screenshot text matching the picture; retake it later (c923ef8)
- Codex: stop the whole program on a timeout, clearer hints, Node.js only for npm (45b015b)
- Console: Codex question writing at medium effort; starts with an older core (1c037f1)
- Console docs: the Results tab and the new question options (93033dc)
- Console Results: a busy report no longer sticks, a report made there clears the Class tab's offer, fuller screenshots and notes (a90b43e)
- PDF report: the browser no longer asks macOS for a keychain, so no "Keychain Not Found" message when the report runs in an AI agent's sandbox or a remote login (57599c9)
- Console Results tab: Delete moves a class to the Trash (Recycle Bin on Windows), so it can be put back; new screenshots (8580b03)
- CLAUDE.md: question copy, run lock, finishing runs and the console's Results tab (7f8e504)
- Console on Windows: the file dialog opens in a few seconds (system dialog through a small Python helper instead of PowerShell) (6aeda99)
- docs/todo.md: the core test failures on Windows are for the Windows session to fix (2e69744)
- docs/todo.md: console tests on macOS after the Windows changes pass (72f218c)
- docs/todo.md: check on Windows that deleting a question set goes to the Recycle Bin (28f82d4)
- Core tests pass on Windows: a Python fake cloudflared, and paths written so Windows reads them (12748bb)
- docs/todo.md: core tests on Windows done (0f342bb)
- docs/todo.md: the Windows file dialog without PowerShell, partly checked (51f77a1)
- docs/todo.md: Results tab Delete and Restore checked on Windows (d6324bf)
- docs/todo.md: run lock checked on Windows (70f5db9)
- Ignore the .superpowers/ scratch folder (0bc731d)
- docs/todo.md: --ai codex checked on Windows; report PDF fails on Windows with a relative run folder (edbba94)
- Report: the PDF is written also when the run folder is given as a relative path (Windows) (d6e8e5d)
- docs/todo.md: macOS tests pass after the Windows test changes; report PDF path fixed (45d987e)
- Console web pages: folders in the Question sets tab and the question sets folder, with new screenshots (cb8ffd0)
- To do: Windows tests for the console's question sets folder (1765139)
- CLAUDE.md: the console keeps question sets in folders under a folder chosen in Settings (ae71c0d)
- To do: more Windows tests for the question sets folder (Documents, Chinese folder names, long paths, a comma in the path) (4b49101)
- docs/todo.md: tunnel import polish done; the old PowerShell dialog item replaced by the newer one (0adadbd)

</details>

## 1.8.3 — 2026-12-16

### Changed

- Phone pages: the credit line now links to the simple-ars website. For `zh-TW` question files, the link goes to the Chinese version of the site.

<details>
<summary>All commits (2)</summary>

- The release script ends with a reminder that the console may need a patch release, and its command (a230810)
- Phone pages: the credit line links to the simple-ars website, in Chinese for zh-TW question files (b6c7bb7)

</details>

## 1.8.2 — 2026-12-16

### New
- The Muse version offers the sample question sets on a welcome card when the space has none. It now starts with no question sets, so teachers see this card first.
- The Muse version now works with a Cloudflare named tunnel. Classes start much faster than with Pinggy, but slower than on your own computer.
- The console has a named tunnel choice, a port setting for your own address, and a 中文 menu choice.
- The Muse version follows simple-ars 1.8.1. It adds select-all questions, info pages and "audience" wording.
- The title page now shows how many phones have joined, even when the audience gives no names.

### Changed
- Both console zips unzip to a folder named `simple-ars-console`. Keep this folder and replace it when you update.
- On a Mac, the quick start now says to download the app zip, double-click it and click Open.
- The quick start explains how to remove the console completely, on Mac and Windows.
- The shared-domain guide now covers listing tunnels and addresses from Cloudflare, and getting lost files back. It also says to keep each presenter's files in `~/.cloudflared/`, with the key file named after its tunnel.

### Fixed
- The Muse version no longer asks for a permission card for the update check.
- Browsers no longer offer to translate the audience and presenter pages in Chinese talks. The pages now declare the talk's language.

<details>
<summary>All commits (18)</summary>

- Muse version follows simple-ars 1.8.1: select-all questions, info pages, and "audience" wording (24de900)
- Shared-domain guide: list tunnels and addresses from Cloudflare, and how to get lost files back (e78306a)
- Console docs: the welcome card with the sample sets, and the 中文 menu choice (ce47881)
- Console docs: the named tunnel choice and the port for my own address (a050f5e)
- Console page: mention the sample sets and the Cloudflare named tunnel; CLAUDE.md notes console 1.2.0 (d27f614)
- Muse version offers the sample question sets when the space has none (48d431a)
- Muse version starts with no question sets, so the welcome card offering the samples is the first thing teachers see (c12def8)
- Muse version starts classes faster on a Cloudflare named tunnel and no longer asks for a permission card for the update check (0db2cf5)
- Docs: with a Cloudflare named tunnel, a class in Muse starts much faster than with Pinggy but slower than on your own computer (ab040a1)
- Quick starts: on a Mac, download the app zip, double-click and click Open (0af4e79)
- Console docs: tighter quick-start checks; CLAUDE.md names both downloads (7f85ed1)
- Both console zips unzip to a folder named simple-ars-console, which teachers keep and replace on update (54d5d4a)
- Quick start explains how to remove the console completely, on Mac and Windows (a3c2423)
- Quick start: the removal steps just name the data folder to delete (371d35c)
- Shared-domain guide: keep each presenter's files in ~/.cloudflared/, key file named after its tunnel (5230b5d)
- Chinese talks no longer make browsers offer to translate the audience and presenter pages: the pages now declare the talk's language (802f272)
- The title page now shows how many phones have joined, also when the audience gives no names (0700100)
- Website: title-page screenshots show the number of phones that have joined (c2e244c)

</details>

## 1.8.1 — 2026-12-15

### New
- Select-all questions and info pages can now be added in the set editor in the console.

### Changed
- Screens, the report and the docs now say "audience" instead of "guest" or "student". Names not yet checked show as "Audience 7", and the title page says "12 in the audience".
- In the docs, a select-all question needs at least one tick. Use a "None of these" option for that answer.

### Fixed
- In the presenter view, a question with a long title, a picture and 8 options now shows all 8 options.

<details>
<summary>All commits (11)</summary>

- Website: select-all questions and info pages on the home page, with new screenshots (3de349f)
- README, manuals and question-file pages: 1.8.0 select-all questions and info pages (a66a7a2)
- Docs for AI agents: the READY_JSON example shows a version that prints it (f758193)
- English docs: word-cloud examples use a Spanish word instead of a Chinese one (23313c8)
- Docs: select-all questions need at least one tick; use a "None of these" option for that answer (5785a13)
- Console screenshots: a select-all question and an info page in the demo sets, and a new set editor picture (6df8c2c)
- Console web pages: select-all questions and info pages in the set editor, with the editor picture (79d4e7e)
- Screens and docs say "audience" instead of "guest" or "student" (34f24c3)
- Console pages and docs say "audience" instead of "guest" or "student" (f943d8c)
- Chinese talk sample: add the closing question the English sample has (a0d11b9)
- Presenter: a question with a long title, a picture and 8 options shows all 8 (80d1b85)

</details>

## 1.8.0 — 2026-12-14

### New

- Choice questions can be select-all. Use `select: many`, or give more than one `answer:` (`answer: [1, 3]`). Each guest ticks every option that applies and presses Send vote. Send stays off until something is ticked. The presenter screen shows "Select all that apply" and marks every right answer. Each bar shows the share of voters who ticked it. A quiz point needs exactly the right set. The report says which questions are select-all. The quiz samples, the question-file pages, the user manual and the question-making skill explain it.
- Info pages: an item `type: page` shows a text page (a break, a section title, a few bullet points) or a full-screen picture (a slide or a diagram) on the projector, between questions. Phones keep the waiting card, and latecomers can still type their name.
- Picture pages are shown full size and never sent to phones. They stay clean: no QR code, code or credit line. Only Previous, Next, the tunnel status and the download counter appear. They show briefly when the page opens and when you move the mouse, and they stay while the mouse is on them. On a touch screen, a tap shows them for 3 seconds. They stay up while the server is not responding.
- The report lists info pages by title. Each break is listed once, with no blank PDF pages. You get a warning for huge pictures and long text.
- New samples: the talk samples have a break page between the two parts, and the picture sample has a coffee break photo as its picture page. The picture sample, the question-file pages, the manuals and the question-making skill explain info pages.
- The simple-ars console is linked from the website home page: in the menu, at the top of the page, in its own section and in the quick start. This is in English and Chinese.
- The console quick start explains how to install and sign in to Claude Code or Gemini (Antigravity) on Windows and macOS. It also explains how to get cloudflared, which the start file does not install.
- The console downloads cloudflared by itself at the first start when students join over the internet. The Download cloudflared button stays for when that fails.
- New docs on sharing one domain among many presenters, each address pointing to its own Cloudflare named tunnel. Only the domain owner can add presenters. The docs give the owner's steps to set up, add a presenter, what to send them, and how to list and remove presenters.
- On phones and tablets, the website has a menu button that opens every menu link, on all pages in English and Chinese.

### Changed

- "Question n of m" now counts only choice and text questions. Scoreboards and info pages are skipped, in the report too. `--check` on a file with one question and a picture page says "1 question".
- In the report, select-all percentages are of the people who answered.
- The home page menu is shorter. It no longer has Question file, Party games or GitHub.
- The docs and website say that a Cloudflare named tunnel was much faster than the Quick Tunnel and Pinggy in our tests, wherever named tunnels come up.
- New doc tip: keep Cloudflare's Bot Fight Mode off on a named-tunnel domain, or a classroom's phones may be challenged or blocked.
- Muse version: the launcher also holds back the new READY_JSON line, which carries the presenter key, so it never reaches the log.

### Fixed

- Muse version: the space's starting and running panels now follow the tunnel in use. A Cloudflare named tunnel or Pinggy Pro shows fixed-address https wording instead of the free-Pinggy hint.

<details>
<summary>All commits (44)</summary>

- Website: link the new simple-ars console from the home page (menu, top of the page, its own section, and the quick start), in English and Chinese (07d24e2)
- Website: shorter menu on the home page, without Question file, Party games and GitHub (9defbd1)
- Website: a menu button on phones and tablets that opens every menu link, on all pages in English and Chinese (d9a2e14)
- Website tests: Question file is no longer in the home page menu; check the console links and the menu button on every page (82aac0e)
- Project notes: console 1.0.0 is released, which files outside console/ may mention it, and the console check and release commands (07a95d8)
- Console quick start: how to install and sign in to Claude Code or Gemini (Antigravity) on Windows and macOS, and how to get cloudflared, which the start file does not install (bcd4f4e)
- Docs: how one shared domain serves many presenters, each address pointing to its own Cloudflare named tunnel (32b1fdd)
- Console downloads cloudflared by itself at the first start when students join over the internet; the Download cloudflared button stays for when that fails (115cadc)
- Docs: sharing one domain now says only the owner can add presenters, and gives the owner's steps to set up, add a presenter, what to send them, list and remove presenters (04cd3ac)
- Muse version docs follow simple-ars 1.7.2: the launcher also holds back the new READY_JSON line, which carries the presenter key, so it never reaches the log (fe35995)
- Muse version: the space's starting and running panels follow the tunnel in use, so a Cloudflare named tunnel or Pinggy Pro shows fixed-address https wording instead of the free-Pinggy hint (issue #3) (12ce303)
- Docs and website: a Cloudflare named tunnel was much faster than the Quick Tunnel and Pinggy in our tests, said wherever named tunnels come up (1842125)
- Docs: keep Cloudflare's Bot Fight Mode off on a named-tunnel domain, or a classroom's phones may be challenged or blocked (be42237)
- Design for select-all-that-apply choice questions (e59b7d6)
- Build plan for select-all-that-apply choice questions (fd59a6c)
- Question files: a choice question can be select-all, with `select: many` or more than one `answer` (5a07a45)
- Select-all questions take several ticks per phone and score a point only for an exact match (f798d98)
- Phones tick every option that applies and press Send; the presenter shows "Select all that apply" and marks every right answer (5318348)
- Select-all polish: Send stays off with no ticks, Chinese answers joined with 、 (44501dd)
- Report: select-all questions say so, and their percentages are of the people who answered (89ea86a)
- Docs, website and quiz samples explain select-all questions (58ac0ca)
- User manual: select-all questions (861eb8f)
- Docs: select-all decision filed under question file, small wording fixes (3d1cdab)
- Select-all: clearer phone hint, stricter resume check, podium test (f86dbed)
- CLAUDE.md: note select-all questions in the status (9a22b9e)
- Design for info pages (type: page) and a question count that skips non-questions (6015558)
- Build plan for info pages (32cf291)
- Question files: info pages (`type: page`) with text or a picture; question numbers skip scoreboards and pages (276b07a)
- Info pages: phones show the waiting card, page pictures go only to the presenter, full size (243fc6f)
- Info pages: phones see nothing of the page, and latecomers can still type their name (a2d8989)
- Presenter: info pages show text or a full-screen picture whose buttons fade; "Question n of m" counts only questions (6a9ade7)
- Picture pages: buttons stay up while the server is not responding; QR line fits (440e95e)
- Report: info pages are listed by title, and question numbers skip scoreboards and pages (27c076e)
- Docs, website, skill and samples explain info pages (d3689c5)
- Info pages: report lists each break once without blank PDF pages; warnings for huge pictures and long text (92df36e)
- Talk samples: a break page between the two parts shows how to use an info page (75c566f)
- Picture pages stay clean and quiet: only Previous, Next and the status line, gone after 300 ms (3c39669)
- Picture pages: the buttons stay up only while the mouse is on them (a7bd3e6)
- Picture sample: a coffee break photo as the picture info page; --check says "1 question" (1698b12)
- Picture pages: the status line is a small box under Previous, not a strip across the picture (e42f88c)
- Picture pages: fix a stale style comment (249682c)
- Picture pages: tunnel status under Previous, download counter under Next (9993f5c)
- CLAUDE.md: info pages are on main (0cbc8ca)
- Changelog: picture pages show no QR code (265a527)

</details>

## 1.7.2 — 2026-12-14

### New
- `--ai none` runs simple-ars without any AI. Word clouds are raw, names stay as typed, nothing is sorted, and no AI calls are made.
- The Muse version can use your own Cloudflare named tunnel instead of Pinggy. You get a fixed HTTPS address and no time limit, and the permission card appears only once. The website and README explain how to set it up and what to give Muse.
- simple-ars prints a `READY_JSON` line with its addresses when it is ready, for launchers and scripts.
- When you make questions from a quiz sheet, PDF or photo, the question-making skill crops each figure into its own picture and leaves out the answer. It shows you the crops before saving.

### Changed
- With `--ai none`, `names.csv` says the name check was off instead of pending.

### Fixed
- simple-ars now saves its results when another program stops it. This also works on Windows (Ctrl-Break) and when its terminal window closes.

<details>
<summary>All commits (15)</summary>

- simple-ars-console: an empty project in console/ and the rules that keep it separate from simple-ars (8ed5fd8)
- simple-ars prints a READY_JSON line with its addresses when it is ready, for launchers and scripts (d709f52)
- simple-ars saves its results when another program stops it, also on Windows (Ctrl-Break) and when its terminal window closes (de8dd65)
- New --ai none: run without any AI (raw word clouds, names as typed, no sorting, no AI calls) (18a7dfb)
- Release script: the simple-ars changelog leaves out commits that only change console/ (e795916)
- With --ai none, names.csv says the name check was off instead of pending (17c48a1)
- Tests: the Windows stop-signal test also runs on Windows itself (d0b3eeb)
- Docs for launchers: the start line has addresses with --no-tunnel too, Windows also stops on Ctrl-C, and where the start line, stop signals and --ai none are defined (f4982df)
- Muse version docs follow simple-ars 1.7.1: the running panel shows the presenter phone QR link, the launcher holds back the QR line, and the build tests the phone presenter page (29323d3)
- Question-making skill: when questions come from a quiz sheet, PDF or photo, the AI crops each figure into its own picture, leaves out the answer, and shows the crops before saving (611f44e)
- Console: a script that takes the website's console screenshots in English and Traditional Chinese, with made-up sets and presenter keys hidden (73ff704)
- Website: pages for the simple-ars console in English and Traditional Chinese, with a quick start using the start files (66754f2)
- Website and README: the Muse version can also use your own Cloudflare named tunnel instead of Pinggy Pro; how to set it up and what to give Muse (0ee4488)
- Muse version can use the teacher's own Cloudflare named tunnel instead of Pinggy: fixed HTTPS address, no time limit, permission card only once (bc9df31)
- Website: shorter console pages with only what is needed: what it does, two pictures, what it needs and the download; the quick start keeps the start-file steps (0baa4cd)

</details>

## 1.7.1 — 2026-12-14

### Fixed
- The Presenter Remote QR page now opens from a link on another page, such as a launcher or Muse. It no longer shows "key missing".

<details>
<summary>All commits (2)</summary>

- Website (Traditional Chinese): new screenshot of the simple-ars space in Muse (2a6dcaa)
- Presenter Remote QR page also opens from a link on another page, such as a launcher or Muse, instead of showing "key missing" (c99d9de)

</details>

## 1.7.0 — 2026-12-14

### New
- You can now run the presenter page on a phone held sideways. The buttons are touch-sized and sit at the sides of the screen. Held upright, the page asks you to turn the phone. It shows the current question's title above that message.
- New terminal line `Presenter Remote QR`. It opens a QR code. Scan it with your phone to get the presenter page. The page keeps the key out of the address bar.

### Changed
- The Muse version's docs now cover the name-check checkbox, the engine version shown in the space, the update procedure, report formulas in the PDF, and how `Stop` works while a class is starting.
- The user manuals now describe the `Presenter Remote QR` line and presenting from a phone held sideways.

### Fixed
- On a phone, the presenter page now rebuilds the stage when you turn the phone, so long lists fit again.
- On a phone, word cloud screens keep their themes list in place.
- The projector page no longer gets extra parts from the phone layout.

<details>
<summary>All commits (17)</summary>

- Muse version docs follow simple-ars 1.6.0: a name-check checkbox (off by default in the space, imported files keep simple-ars's default of on), the space shows the engine version and any newer release, a documented update procedure, report formulas drawn properly in the PDF, and a Stop pressed while a class is starting is never lost and never resends an old report (b2797c9)
- Website: new English screenshot of the Muse space, showing the engine version, the finished-session panel and the AI panel (1cbfa92)
- Design for using the presenter screen on a phone held sideways (issue #2): touch-sized buttons at the sides, and a turn-sideways message when held upright (932956e)
- Build plan for the presenter screen on a phone (issue #2) (ad7a3ea)
- Presenter text asking to turn the phone sideways (84593e6)
- On a phone held sideways the presenter buttons are touch-sized at the sides of the screen; held upright, the page asks you to turn it (issue #2) (96c6e4a)
- Presenter page on a phone: the stage is rebuilt when the phone is turned, so long lists fit again (41a300c)
- Docs: the presenter page works on a phone held sideways (e4689cb)
- Presenter page on a phone: word cloud screens keep their themes list in place, and the projector page gets no extra parts (895d1c9)
- Design for a Presenter Remote QR link in the terminal, to open the presenter page on a phone by scanning (ac48288)
- Build plan for the Presenter Remote QR line (8451923)
- New terminal line Presenter Remote QR: opens a QR code to scan with your phone to get the presenter page (f16b916)
- Docs: the Presenter Remote QR line (bc3232b)
- Docs: user manuals show the Presenter Remote QR line and presenting from a phone held sideways (f46c9ee)
- Presenter Remote QR page keeps the key out of the address bar and marks its Chinese line as Traditional Chinese (f90d9d9)
- Presenter page on a phone held upright shows the current question's title above the turn-sideways message (2678ce4)
- Presenter page on a phone held upright: the turn-sideways message is the large line, the question title smaller above it (1ca495b)

</details>

## 1.6.0 — 2026-12-13

### New

- At start, simple-ars checks once whether a newer release exists and, if so, prints one line saying how to update (`git pull`). It never updates anything, says nothing when it can't reach GitHub, and `--no-update-check` (or `SIMPLE_ARS_NO_UPDATE_CHECK=1`) turns it off.
- Named files can turn off the AI name check with `name_check: false`: guest names show on the projector as soon as they are typed. Good for a class you know. The name check stays on by default.
- New sample `questions/sample-classroom.yaml` (and its Chinese version) for a class you know. Student names show at once with `name_check: false`. The sample says how to turn the name check back on.
- `/make-ars-questions` now includes the classroom sample. It always asks whether to check names in a named file and writes `name_check` either way.
- `/make-ars-questions` offers a zip of the question set when it has pictures or a logo. You can send it by email or upload it to the simple-ars space in Muse.
- `/make-ars-questions` now works on a computer without simple-ars. It saves in `questions/` of the current folder. The manual explains writing at home and running in class.

### Changed

- Muse version: free Pinggy makes Muse ask for network permission at every class start. Pinggy Pro's fixed address needs "always allow" only once. Approve Muse's permission card when a class starts. The Chinese website calls the card's button 一律允許.
- Muse version: the worker runs the start command exactly as written, so no extra permission cards appear. The permission card check is now part of the class start test, and the space's starting panel tells the teacher to approve the card.
- Muse version: before publishing links, the launcher checks the tunnel with `GET /api/healthz` and `POST /api/echo`. Every reference file now says it is Muse's code, not part of simple-ars.
- The AI summary prompt no longer asks for formulas in LaTeX, so reports printed without formula support stay readable.

### Fixed

- The report now draws formulas in the AI summary of a math run instead of showing raw LaTeX.

<details>
<summary>All commits (15)</summary>

- Muse version docs follow simple-ars 1.5.1: the launcher's link gate checks the tunnel with GET /api/healthz and POST /api/echo before publishing links, and every reference file says it is Muse's code, not part of simple-ars (e694816)
- Website and README: in the Muse version, free Pinggy makes Muse ask for network permission at every class start; Pinggy Pro's fixed address needs "always allow" only once (a8c6fc6)
- Chinese website: the Muse permission card's button is called 一律允許 (9fb44a2)
- Muse version docs: approve Muse's permission card when a class starts, and the worker runs the start command exactly as written so no extra permission cards appear (337b9db)
- Muse version docs: the permission card check is part of the class start test, and the space's starting panel tells the teacher to approve the card (fdb1cbb)
- Report draws formulas in the AI summary of a math run instead of showing raw LaTeX (c57296d)
- AI summary prompt no longer asks for formulas in LaTeX, so reports printed without formula support stay readable (f1072c4)
- Named files can turn off the AI name check with name_check: false, so guest names show on the projector as soon as they are typed (eee1c3b)
- New sample questions/sample-classroom.yaml (and its Chinese version) for a class you know: student names show at once with name_check: false (120104b)
- /make-ars-questions offers a zip of the question set when it has pictures or a logo, to send by email or upload to the simple-ars space in Muse (18797c5)
- Docs say the name check is on by default; /make-ars-questions always asks whether to check names in a named file and writes name_check either way (a568f30)
- Named samples say the name check is on by default and how to turn it off (a052e61)
- Classroom sample says how to turn the name check back on (d18375d)
- /make-ars-questions includes the classroom sample, and works on a computer without simple-ars: it saves in questions/ of the current folder and makes the zip for pictures or a logo; the manual explains writing at home and running in class (6985904)
- At start, simple-ars checks once whether a newer release exists and prints how to update; it never updates anything, stays silent when GitHub can't be reached, and --no-update-check turns it off (6caebdf)

</details>

## 1.5.1 — 2026-12-13

### New
- New self-test endpoints for launchers and AI agents: `GET /api/healthz` (ok and version) and `POST /api/echo` (sends a nonce back). The Quick Tunnel startup test now uses the POST echo, so it also proves that votes get through. With `--public-url` or a named Cloudflare tunnel, the startup check also sends the POST echo, and the status line warns "Public URL may not pass votes" when only GET works. Details for agents: `docs/for-ai-agents.md`.
- The user manual is now available in Traditional Chinese. It is linked from the Chinese website pages and the README.
- The website has a User manual button next to the intro video.

### Changed
- The user manuals now say what happens and what to do, without the design reasons behind it.

<details>
<summary>All commits (10)</summary>

- README describes the picture preload counter as the download icon and numbers (451617a)
- Website shows one phone screenshot for pictures and leaves the zoom view to the user manual (ad8f2b7)
- User manual says what happens and what to do, without the design reasons behind it (a0e369f)
- User manual in Traditional Chinese, linked from the Chinese website pages and the README (1910f2e)
- Both user manuals drop the reason why anonymous runs show only one preload number (2490c4e)
- Website has a User manual button next to the intro video (6234cce)
- Muse screenshots live only with the website: the README uses the website's copy, the Chinese page shows the new capture of the space, and docs/muse-space no longer holds them (130b769)
- Muse version docs follow simple-ars 1.5.0: picture and math quizzes, question sets as YAML or zip with pictures, and the student page is checked through the tunnel before links appear (c343af0)
- Launchers and AI agents can check a tunnel with GET /api/healthz and POST /api/echo; the Quick Tunnel test now uses the POST echo (1f3a6c2)
- Your own tunnel (--public-url or a named Cloudflare tunnel) is also checked with a POST echo, and the presenter screen warns when votes may not get through; new guide for AI agents and launchers in docs/for-ai-agents.md (1b0f9a8)

</details>

## 1.5.0 — 2026-12-13

### New
- Pictures in quizzes: a question can have a picture (`image:`), and options can be pictures with or without text (lettered A, B, C…). PNG and JPEG files work. Phones show them and open a picture full screen with a tap. Tapping beside an option's picture chooses that option. Only the picture itself opens the full-screen view. Try `questions/sample-pictures.yaml`.
- simple_ars shrinks large pictures by itself. It keeps a PNG when it stays small, and otherwise makes a JPEG. Your original files are never touched.
- `--check` shows which pictures get shrunk and the total every phone will download. Small totals show in KB. Picture errors name the question and the path as written, and a strange EXIF block gives a clean error.
- The projector shows question and option pictures, with small pictures beside the result bars. The report shows them too.
- Phones now load the next question's pictures while people are still answering the current one, so slow networks have more time. The presenter screen shows how many phones have them (a small download icon and `37 / 42`), so you can press Next when everyone is ready.
- The Quick Tunnel is tested before anything is shown: simple_ars sends a word through Cloudflare and checks it comes back, and replaces a tunnel that fails (up to 5 tunnels). The addresses and QR code appear only after a pass, usually within a minute. The terminal says "Waiting for the tunnel to be ready" during the check.
- New samples: a picture quiz (English and Chinese) with simple line drawings, and a math and electricity class quiz with circuit pictures. Every sample question file points to the picture quiz sample.
- `/make-ars-questions` handles pictures and gives you a zip in chat apps.
- When simple-ars runs in Muse, no AI tool is needed. Muse's own AI, Muse Spark, is used automatically.

### Changed
- On the presenter screen, the credit line moves to the center.
- In the report, text options in questions with option pictures show their letter, as on phones and the projector.

### Fixed
- A quiz answer given as text no longer lands on a picture-only option.
- Phones that join by QR code keep a saved copy of their device id again.
- The report keeps math formulas in lettered options.
- The presenter status line says "1 phone", not "1 phones".
- A phone's first poll on the title page is no longer counted as having the next pictures.
- Counting phones with the next pictures stays fast with many devices.
- Pressing Ctrl-C while cloudflared is starting no longer leaves it running.
- Phones no longer show an unused "Show larger" label on pictures.

<details>
<summary>All commits (51)</summary>

- Design: pictures in quiz questions and options (PNG/JPEG, tap to zoom on phones, next question loaded ahead) (7f7489e)
- Plan: pictures in quiz questions and options (08db3a1)
- Design and plan: simple_ars shrinks large pictures itself (Pillow), explained on the question-file pages (bc0e7d2)
- Pictures: check PNG and JPEG files (type from the file itself, size) (11aaa00)
- Large pictures are shrunk by simple_ars itself (PNG kept when it stays small, else JPEG); originals never touched (c9b354c)
- Pictures: a file sent unchanged is never counted as shrunk, even with an EXIF rotation (bda2c79)
- Question file: one picture per question (image:) and per option (picture only, or text with a picture) (7f9352a)
- Quiz answer given as text never lands on a picture-only option (d6458af)
- --check shows which pictures get shrunk and the total every phone will download (756303a)
- Pictures are served from memory, and phones are told only the next question's pictures (e166768)
- Design: next_pictures comes from /api/current, which the landing page already polls (bb8ff84)
- Phones show question and option pictures; tap a picture to see it full screen (7bc7d87)
- Projector shows question and option pictures, with small pictures beside the result bars (3588395)
- Report shows the pictures of each question and its options (b8cf912)
- /make-ars-questions handles pictures, and gives a zip in chat apps (04f0d32)
- Picture quiz sample (English and Chinese) with simple line drawings, also in the skill download (7b2b74a)
- Picture quiz sample, README and website pages about pictures and bandwidth (f076857)
- Website screenshots of a picture question on the projector and a phone, and of the full-screen view (077623a)
- --check shows small picture totals in KB, picture errors name the question and the path as written, and a strange EXIF block is a clean error (7fb30e9)
- Report shows the letter before text options in questions with option pictures, as phones and the projector do (5a47202)
- README says plainly when phones load pictures ahead of time (3d685ca)
- On phones, tapping beside an option's picture chooses that option; only the picture itself opens the full-screen view (6d247c1)
- Report keeps math formulas in lettered options: the letter is added when the bars are drawn (75ed722)
- Website and README: when simple-ars runs in Muse, no AI tool is needed; Muse's own AI, Muse Spark, is used automatically (7280265)
- Every sample question file points to the picture quiz sample (f00d94b)
- Phones no longer carry the unused "Show larger" label on pictures (db20b1a)
- Decisions grouped by topic: question-file features together, phone and presenter rules in their own sections (3436f72)
- New sample: a named math and electricity class quiz with circuit pictures (ce38686)
- The skill download leaves out the math and electricity class quiz sample (18d224f)
- The math and electricity class quiz sample names where its questions come from (440626a)
- Design: earlier picture preloading, a preload counter for the presenter, and a Quick Tunnel echo test (88579d7)
- Plan: earlier picture preloading, preload counter and Quick Tunnel echo test (677b4ac)
- Phones get the next question's pictures during the vote, and the server counts which phones have them (c23bc3f)
- Phones load the next question's pictures while people answer and tell the server when they have them (3c148dd)
- Quick Tunnel is proven with an echo through the tunnel before the addresses are shown; a tunnel that fails is replaced (7748905)
- Quick Tunnel test waits up to 90 s per tunnel, finds Cloudflare without looking up the new name, and Ctrl-C works while it runs (387ba14)
- Quick Tunnel progress lines count tries the same way, so the numbers agree (f6d2d6b)
- Presenter screen shows how many phones have the next question's pictures; the credit line moves to the center (c82b1e2)
- A phone's first title-page poll is not counted as a phone with the pictures; it is counted from its next poll (3d8a8b3)
- Manual, website and decisions explain earlier preloading, the Next pictures counter and the tunnel test (1127313)
- Website screenshots show the new presenter status line (9740cb1)
- Phones that join by QR code keep a saved copy of their device id again (24e40ff)
- Presenter status line says "1 phone", not "1 phones" (05ca811)
- Counting phones with the next pictures stays fast with many devices (f17d752)
- Design plan lists the picture preloading fields and the 2 s landing-page poll (55bd982)
- Ctrl-C while cloudflared is starting no longer leaves it running (4f5792e)
- Presenter screen shows the picture preload count as a small download icon and numbers, with the words only in the tooltip (f2d54da)
- Manual, website and decisions describe the preload icon on the presenter screen (a77a253)
- Terminal says "Waiting for the tunnel to be ready" while a new Quick Tunnel is being checked, so the presenter knows the wait is needed (0bf345b)
- Math and electricity sample starts with the circuit-picture question, so the title page already shows picture preloading (b358af1)
- Chinese math and electricity sample uses the same three picture options as the English one (94b234a)

</details>

## 1.4.1 — 2026-12-12

### New
- Math formulas (`math: true`) are now covered on the website under question types, with screenshots of a formula on the projector and on a phone.
- The website has a new section for the question file, with its own menu link.

### Changed
- The question-file reference is easier to read. Each key has a plain explanation, like the old sample headers. It also has short notes on math and themes.

### Fixed
- Function names such as sin, cos and log now get the small space around them that LaTeX gives. You now see 2x cos x, not 2xcosx.

<details>
<summary>All commits (4)</summary>

- Question-file reference: easier to read, laid out like the old sample headers (each key with a plain explanation), plus short math and theme notes (c9ca814)
- Website: the question file gets its own section and menu link, and math formulas (math: true) are mentioned under question types (caaf856)
- Website: screenshots of math formulas on the projector and a phone, from the math sample (screens.py --math) (afccdc7)
- Formulas: function names such as sin, cos and log get the small space around them that LaTeX gives (2x cos x, not 2xcosx) (c04eb73)

</details>

## 1.4.0 — 2026-12-12

### New
- **Math formulas in quizzes.** Add `math: true` to a question file and write LaTeX between dollar signs, e.g. `'What is $\int_0^2 3x^2\,dx$ ?'`. Formulas show as real math inside the sentence on the projector, on phones, on the landing page and in the report. Formulas always draw one line high, and `\dfrac` draws like `\frac`.
- `--check` reports broken LaTeX. It also catches misspelled LaTeX commands and formulas with a missing or empty part.
- New samples: `questions/sample-math.yaml` and `questions/sample-math.zh-TW.yaml`.
- A question-file reference page on the website, in English and Chinese, explains every key. The sample question files now have short headers that link to it.
- Muse version: AI can now change an existing question set, as well as write a new one. You preview its suggestion, ask for more changes, then accept or reject it. Nothing is saved before you accept.
- The website header has a Run in Muse link before Buy me a coffee.

### Changed
- On the presenter screen, option lists that would not fit (for example, 8 options with fractions) now shrink to fit.

### Fixed
- The website header no longer runs off the screen on tablets and phones.
- The website and README now describe the Muse version correctly. The space sends you to the presenter page, and its first page shows the QR code and session code. The space shows the elapsed time and sharing links instead of a countdown.

<details>
<summary>All commits (24)</summary>

- Website: the header has a Run in Muse link before Buy me a coffee, and the header no longer runs off the screen on tablets and phones (1e6d663)
- CLAUDE.md: files under docs/muse-space are written by Muse and are not changed here (ebf2760)
- Website and README: in the Muse version the QR code and session code are on the presenter page's first page, not in the space (47be3d5)
- Muse version docs: the space sends you to the presenter page, whose first page shows the QR code and session code; the space shows the elapsed time and sharing links instead of a countdown (b6c1dbc)
- Design for LaTeX math in question files (math: true, formulas drawn as MathML), with English and Chinese math sample quizzes (1c2a441)
- Build plan for LaTeX math in question files (d92bd82)
- Formulas: turn $...$ LaTeX in question text into MathML (new latex2mathml dependency) (1209938)
- Question files: math: true turns on formulas; --check reports broken LaTeX (b8e02a0)
- Phones and the presenter page get formulas as MathML data in math files (08e275c)
- Formulas show as math on the projector, phones and the landing page (22351c3)
- Reports show formulas from math question files (99aece0)
- Math sample quizzes in English and Chinese; docs and the question-writing skill know math: true (8441821)
- Muse version docs: AI can write a new question set or change an existing one; you preview its suggestion, ask for more changes, then accept or reject it, and nothing is saved before you accept (576e96a)
- Website and README: in the Muse version AI can also change an existing question set, and you accept or reject its suggestion before anything is saved (3e5373a)
- --check also catches misspelled LaTeX commands and formulas with a missing or empty part (0d8f7aa)
- Formulas always draw one line high, and the presenter screen shrinks option lists that would not fit (e.g. 8 options with fractions) (55fd3ee)
- User manual: \dfrac draws like \frac, and long option lists shrink to fit (16ac96a)
- Design for a question-file reference page on the website, in English and Chinese, replacing the long sample headers (dd8f98e)
- Build plan for the question-file reference page (aac3b2e)
- Muse version: new Chinese screenshot of the space, with the AI panel that writes or changes question sets (e4ed174)
- Website: a question-file reference page in English and Chinese, with every key explained (81061e5)
- Sample question files: short headers that link to the question-file reference page (cd80cf2)
- Question-file reference: logo sizes, what never changes and safe theme colors back on the page (b317bc4)
- Question-file reference: corrections (where the talk title shows, when the short-time warning appears, button names) and a few theme details (452ffb7)

</details>

## 1.3.0 — 2026-12-12

### New

- **Run simple-ars without a computer.** Paste one prompt into Muse and it builds simple-ars in a Muse space. You get a one-button class start, AI-made questions, and the report sent to the chat. The website and README show a screenshot of the English space during a class.
- **Muse setup prompt.** The website and README link only the prompt in the page's own language. The README also points to the Traditional Chinese prompt. On the website, the prompt is a button that opens its own file.
- **Pinggy limits explained.** The docs now say the Pinggy tunnel lasts one hour, and that Pinggy Pro is the option for classes with no time limit. The Pinggy address is written out in full.
- **Muse question sets.** Question sets import and export as simple-ars YAML. AI-made question sets are imported as YAML too.
- **Muse class status.** The class status can include the QR code.
- **Muse reports.** Reports always go to the main chat. If a session has no votes, only the results zip is sent.
- **Two copies at once.** A second copy of the Muse version can run beside the first.
- **Guest answers in the report.** In a run with guest names, the report ends with a table for each question. It shows each guest's answer, whether it was right, and their time.

<details>
<summary>All commits (12)</summary>

- added a document placeholder. (229d0cd)
- corrected the folder for the placeholder (de18cd3)
- Website and README: no computer? Paste one prompt into Muse and it builds simple-ars in a Muse space, with a one-button class start, AI questions and the report sent to the chat (b960efb)
- README: shows the presenter screen with a word cloud at the top, like the website (c27337c)
- refine the images (08e0cea)
- Website and README: the Muse setup links only the prompt in the page's own language, and explains the one-hour limit of the free Pinggy tunnel and Pinggy Pro for classes with no time limit (d84c999)
- Website and README: the Muse build prompt is now a clear link to its own file (a button on the website), and the README also points to the Traditional Chinese prompt (13136aa)
- Website and README: the Pinggy address is written out in full (edea225)
- Website and README: the Muse section shows a screenshot of the English space during a class (9dccc85)
- Muse version docs: question sets import and export as simple-ars YAML, reports always go to the main chat, sessions with no votes send the results zip only, and a second copy can run beside the first (8a50f51)
- Muse version docs: AI-made question sets are imported as YAML too, and the class status can include the QR code (6179e23)
- Report: in a run with guest names, the report ends with a table per question of each guest's answer, whether it was right, and their time (682d6a9)

</details>

## 1.2.1 — 2026-12-11

### Fixed
- AI API: If a proxy setting can't be read (for example `[::1]` in `NO_PROXY` on a VM), you now get a clear warning. Before, the AI check stopped without telling you.
- AI API: A server on the same computer now ignores proxy settings.

<details>
<summary>All commits (1)</summary>

- AI API: a proxy setting the HTTP library can't read (such as [::1] in NO_PROXY on a VM) now gives a clear warning instead of silently stopping the AI check; a server on the same computer ignores proxy settings (372ed34)

</details>

## 1.2.0 — 2026-12-11

### New
- Text answers can now be grouped with an AI API. Use `--ai openai` for any OpenAI-compatible API (OpenAI, Gemini, OpenRouter, Ollama, vLLM) or `--ai anthropic`. Set it up with `SIMPLE_ARS_AI_*` environment variables.
- You can keep the AI API settings in a `.env` file. Copy the documented `.env.example` to `.env` and fill it in. With `--ai anthropic`, you only need the API key. Leave the base URL empty unless you use a proxy.
- New sample: a pop-culture quiz night (1995–2005), with a US version in English and a Taiwan version in Chinese. Every question is quick-fire or a speed round. Answers are fast: 5 seconds on quick-fire questions and 10 on speed rounds. The word cloud keeps 10 seconds to type.
- New website section on question types: choice, open answer, quiz and scoreboard, plus hidden results, timed, quick-fire and speed round. It is in English and Chinese.
- The skill now explains timed, quick-fire and speed-round questions and when each one fits. It also says that `hide_results` keeps the options on screen.
- The website and README now link to intro videos on YouTube, in English and Chinese. The intro video button opens the video in a new tab.
- The website and README now tell you what to do if you have no computer. Kevin's ars-muse-space runs simple-ars in a Muse VM and swaps the tunnel for a Google Apps Script channel for questions and answers. A tablet works as the presenter screen.
- New `CONTRIBUTING.md` explains how to fork and send a pull request. A `variants/` folder holds versions for other platforms, and there are now issue and pull request templates.
- The website now counts visits and skill downloads with GoatCounter. It uses no cookies.
- The website and README now have a Buy me a coffee link, a personal thank-you and not a charity donation. On the website it is in the top menu and has its own section at the end of the page.

### Changed
- The sample notes for `hide_results` now say the options stay on screen.
- In the Chinese party sample, answer questions are now called 測驗題.
- The website and README now say to close other programs you don't need.
- The user manual now covers the AI API options and `.env` in the sorting, name check, report, cost, pre-talk checklist and troubleshooting sections.

### Fixed
- With the Anthropic API, the AI summary in the report after Ctrl-C no longer fails with "Connection error".
- In the word cloud, a term now shows only one wording for each language its answers use. The AI can no longer add a wording nobody typed, such as 神 next to 神明.

<details>
<summary>All commits (36)</summary>

- Skill: explains timed, quick-fire and speed-round questions, when each fits, and that hide_results keeps the options on screen (9fc57df)
- Website: a Question types section (choice, open answer, quiz, scoreboard; hidden results, timed, quick-fire, speed round) in English and Chinese (c179c5e)
- Samples: the hide_results note says the options stay on screen, and the Chinese party sample calls answer questions 測驗題 (401e719)
- New sample: a pop-culture quiz night (1995–2005), US in English and Taiwan in Chinese, every question quick-fire or a speed round (af6983d)
- Pop-culture sample (Chinese): the subtitle says 華語流行最快樂的那些年 (040973f)
- Pop-culture samples: faster answers, 5 seconds on quick-fire questions and 10 on speed rounds (the word cloud keeps 10 to type) (07921fc)
- Website: count visits and skill downloads with GoatCounter (no cookies) (6cea071)
- Website and README: a PayPal link to buy the author a coffee (a personal thank-you, not a charity donation) (41be00a)
- Website: Buy me a coffee in the top menu and its own section at the end of the page, instead of the footer (89ac9c9)
- README: a one-line Buy me a coffee link near the top (cc11eed)
- README: party popper instead of the coffee cup on the Buy me a coffee line (93329e4)
- Website: the Buy me a coffee link in the top menu goes to the coffee section at the end of the page, not straight to PayPal (6159ecb)
- Website: the opening sentence lists parties next to talks, classes and meetups (baa017c)
- Website: say parties once in the opening sentence (the word links to the party games section) (0ea1376)
- Website: back to the original opening sentence (talks, classes and meetups, and party games such as a wedding quiz) (7580cd7)
- Website and README: close other programs you don't need, instead of "close the video editor" (f3725e0)
- Release script stops before changing anything if GitHub has merged pull requests you haven't pulled yet (43bb82b)
- How to contribute: CONTRIBUTING.md (fork and pull request), a variants/ folder for versions on other platforms, and issue and pull request templates (b912eef)
- Website and README: no computer? Kevin's ars-muse-space runs a simple-ars-based ARS in a Muse space, with a tablet as the presenter screen (4e726fa)
- Contributing guide: a version for another platform can be a folder in variants/ or your own linked project (81edfa8)
- Website and README: ars-muse-space runs simple-ars itself in a Muse VM; it only replaces the tunnel with a Google Apps Script channel for questions and answers (a7a85fe)
- Website and README: the tablet section says "if you only have a tablet" and no longer names any group of people (994634f)
- Website and README: Kevin is introduced as a math teacher again (e9153e7)
- README: the quick start points to the tablet section, as on the website (04f3093)
- Website and README: links to the intro videos on YouTube (English and Chinese) (6a472d4)
- New guide: run simple-ars in GitHub Codespaces from a phone or tablet (#1) (b6bcb0a)
- Codespaces guide: phones show "Reconnecting…" when the codespace stops, no free-use numbers, simple-ars started inside tmux so errors stay on screen (e224eef)
- Website and README: the tablet section also offers GitHub Codespaces, with a link to the new guide (6d48c02)
- Website: the intro video button opens the video in a new tab (27898e4)
- Codespaces guide removed, with its links in the README, docs and website: simple-ars stays a laptop app (c8cf4c0)
- Text answers can be grouped through an AI API: --ai openai for any OpenAI-compatible API (OpenAI, Gemini, OpenRouter, Ollama, vLLM) or --ai anthropic, set up with SIMPLE_ARS_AI_* environment variables (3f99346)
- AI API settings can be kept in a .env file: copy the documented .env.example to .env and fill it in (.env is never committed) (098f671)
- .env.example: with --ai anthropic, only the API key is needed; the base URL stays empty unless you use a proxy (70919d3)
- Anthropic API: the report's AI summary after Ctrl-C no longer fails with "Connection error"; tests ignore the developer's .env (7b5057e)
- Word cloud: a term shows only one wording per language its answers use, so the AI can no longer add a wording nobody typed (such as 神 next to 神明) (02c09e6)
- User manual: the AI API options and .env in the sorting, name check, report, cost, pre-talk checklist and troubleshooting sections (8b3588f)

</details>

## 1.1.0 — 2026-12-09

### New

- Quick-fire questions: write `time_limit: [5, 20]` (seconds to read, 0 to 60, then seconds to answer, 5 to 600). A `0` reading time makes a speed round: "Next: Speed round" opens voting at once, so the host can announce it before anyone sees the question. Press "Next: Quick-fire" and the question shows with a "Voting starts in" countdown on the projector and phones. Then voting opens and stops by itself. [Start Vote] opens it early, and [Clear Vote] runs the question again from the reading time. The quiz and party samples show both forms, and `/make-ars-questions` can add it.
- Timed questions: add `time_limit` (whole seconds, 5 to 600) to a choice or text question. A countdown shows on the projector and on every phone, and the vote stops by itself at zero (1 second of grace for slow phones). Stop Vote still ends it early. The projector shows the time limit under the question, then the time left with a shrinking bar. Phones show the limit before voting starts. The quiz and party samples use it, and `/make-ars-questions` can add it.
- Quizzes: add `answer:` to a choice question (the option's number, or its exact text). The projector hides the bars while voting and marks the correct option after Stop. Each phone shows its own result: "Correct!" or the right answer. Points count correct answers only, and ties go to the faster total time. Text questions and questions without an `answer:` never count as correct. `answers.csv` and `scores.csv` get a `correct` column. Try `questions/sample-quiz.yaml`.
- Your own look: an optional `theme:` block in the question file sets the accent, background and text colors, a font style (`sans`, `serif`, `rounded`) and a logo for the projector and the phones. Ask `/make-ars-questions` to pick one. Colors that are hard to read only give a warning, and `--check` warns too. Files without `theme:` look as before. The party and quiz samples show a theme, and the wedding sample has a logo.
- Easier question files: ask Claude. The `/make-ars-questions` skill writes a talk, party game or quiz file with you, from a description or step by step. It comes with the repo for Claude Code and is a zip download on the website for Claude Desktop, claude.ai and Cowork. `uv run simple-ars --check FILE` checks a file without starting anything.
- `/make-ars-questions` now asks first, one question at a time with a suggested answer: named or anonymous, language, look, and anything in particular to cover. It always changes Simplified Chinese to Traditional, with your OK.
- Samples in Traditional Chinese: `questions/sample.zh-TW.yaml`, `sample-party.zh-TW.yaml` and `sample-quiz.zh-TW.yaml`. Each sample file now explains every question-file setting at the top.
- The website has a Party games section with screenshots and quiz results, and shows quizzes and making questions with Claude among its features.

### Changed

- Party games and quizzes: guests can fix their name on the title page and see right away if it is turned down. They can change it only while the title page is up. Latecomers still pick one when they join.
- The presenter screen shows the options while voting on quiz and `hide_results` questions, still without results.
- Phones show a space between English and Chinese in the name line.

### Fixed

- Quick-fire questions: a double click or double tap on Start can't skip the reading time. Phones open the vote right when the countdown ends.
- Timed questions: the timer keeps running after a rare error, and a phone clears its countdown on an unknown question.
- A wrong `font` value in `theme:` gives an error instead of a crash.

<details>
<summary>All commits (66)</summary>

- Website: a Party games section with screenshots of the guest list, fastest guests, scoreboard and phone name box (English and Chinese) (0005127)
- README: party games, and which sample question file to start from (33518f2)
- Docs: the quiz plan also updates the website's Party games section and screenshots (e7b522d)
- Question files: choice questions can have a correct answer (a92cfae)
- Quiz: points for correct answers, ties to the faster total time, and a correct column in the CSVs (e9e2d94)
- Quiz: text questions and questions without an answer never count as correct (60d06d5)
- Quiz: after Stop each phone gets its own result, and the projector gets the correct answer (ed0bffc)
- Quiz screens: phones show "Correct!" or the right answer after Stop, and the projector marks the correct option (ffe6591)
- Docs: quiz questions with a correct answer, and a separate quiz sample (8825e63)
- Website: quiz results in the Party games section (8ddf601)
- Docs: fix a repeated item in the product plan's non-goals (40249b2)
- Phones: a space between English and Chinese in the name line; tidy a projector style; test quiz scoreboard order (1cf2b37)
- Docs: the quiz is on main (c293615)
- Samples and docs in English only, for international users (the Chinese website is unchanged) (f2865b7)
- Samples in Traditional Chinese: questions/sample.zh-TW.yaml, sample-party.zh-TW.yaml and sample-quiz.zh-TW.yaml; the Chinese website points to them (72dc0a1)
- Docs: design for one Claude skill that writes a presenter's question file (d2ad82f)
- Docs: the question-file skill is named make-ars-questions (3b2e508)
- Docs: build plan for the /make-ars-questions skill and simple-ars --check (009de7b)
- New: simple-ars --check FILE checks a question file and exits without starting anything (d50f97d)
- New: the /make-ars-questions skill writes a question file with you, by description or step by step (a4c4036)
- Skill: Simplified Chinese is always changed to Traditional, with the presenter's OK; tighter skill tests (58dffd1)
- Website: the deploy packs the /make-ars-questions skill into a zip to download (432e08a)
- Website, README and manual: the easy way to make a question file is to ask Claude with /make-ars-questions (a295d5d)
- Skill and docs: Cowork saves the file directly; the skill checks by hand when the app isn't reachable (fea06a6)
- Website and README: the quick start with the samples comes first, then making your own questions with Claude (d62ad9f)
- Website: What it's for shows eight features in two even rows, including quizzes and making questions with Claude (37d3085)
- Design: presenter themes (colors, font style, logo) in the question file (077e767)
- Design: the app warns about hard-to-read theme colors but always starts (629ed96)
- Plan: presenter themes (5a35ab9)
- New: a theme: block in the question file sets colors, a font style and a logo; --check warns about hard-to-read colors (0dcd7e9)
- Theme: a wrong font value gives an error instead of a crash (91c4fa7)
- The app serves the theme's colors and logo once per phone, cached for the whole talk (13c0695)
- Presenter screen and phones show the theme's colors, font style and logo (6a4ff69)
- Samples: the party game and quiz samples show their own themes; the wedding sample has a logo (23168fd)
- Skill: /make-ars-questions can pick a theme (colors, font style, logo) that reads well (f57bf7e)
- README, manual and website: how to give the screens your own colors, font style and logo (fb427df)
- Themes: safer color suggestions in the skill and manual, and a clearer fix for look-alike color warnings (29d1cae)
- Party games and quizzes: guests can change their name only while the title page is up; latecomers still pick one when they join (a90b1e1)
- Party games and quizzes: on the title page, guests can fix their name and see right away when it is turned down (733417f)
- Samples: each sample file now explains every question-file setting at the top, in its own language (b4c07ab)
- Notes: themes and the name rule are on main (55f093f)
- Design: questions can have a time limit that stops the vote by itself, with a countdown on the screen and on phones (c1c04c9)
- Plan: build timed questions in four steps (b9e3184)
- Question files: a question can have a time_limit in seconds (5 to 600) (fb59114)
- Timed questions: the vote stops by itself when the time is up (1 second of grace for slow phones) (9db1b22)
- Timed questions: a countdown on the presenter screen and on every phone (d706d57)
- Skill: /make-ars-questions asks about names, language, look and must-have questions first, one at a time, with a suggested answer (0403fbf)
- Timed questions: the samples, the skill and the docs explain time_limit (b066526)
- Timed questions: the timer keeps running after a rare error, and a phone clears its countdown on an unknown question (6ee5e89)
- Timed questions: the projector says the time limit under the question, then shows the time left with a shrinking bar; phones show the limit before voting starts (b46c149)
- Design: quick-fire questions get reading time, then open and close voting by themselves (a784301)
- Plan: build quick-fire questions in three steps (4890e16)
- Quick-fire questions: time_limit: [read, answer] gives reading time, then voting opens and closes by itself (4245c12)
- Quick-fire questions: a double-tapped Start can't skip the reading time, and actions see a time limit that just ran out (6a9173f)
- Quick-fire questions: the Next button warns the room, and the projector and phones count down the reading time (51e1f51)
- Quick-fire questions: samples, the skill and the docs explain time_limit: [read, answer] (49a7a3a)
- Docs: the design plan's state machine includes quick-fire reading time (15d9d8e)
- Quick-fire questions: a double click can't skip the reading time, and phones open the vote right when the countdown ends (25c684a)
- Docs: decisions.md names the Start now button for quick-fire questions (cda4a7c)
- Docs: timed and quick-fire questions are on main (7a0afe2)
- Quick-fire questions: a reading time of 0 opens voting at once, and Clear Vote runs the question again from the reading time (d371577)
- Quiz samples: the last question is quick-fire with no reading time, time_limit: [0, 20] (d3830ba)
- Speed round: a quick-fire question with no reading time is called a speed round, so the host can announce it before anyone sees the question (d601577)
- The presenter screen shows the options while voting on quiz and hide_results questions, still without results (bba9c83)
- Release script: claude -p sums up the changelog section, with the full commit list folded below (625c2e5)
- Tests: release script test loads the script safely (496f44a)

</details>

## 1.0.0 — 2026-12-07

- Party games: add `audience: named` to a question file and guests type a name on their phone. The title page lists who has joined, the fastest guests appear after each question, `type: scoreboard` items show a top-10 countdown, names are checked by the AI, and `answers.csv` gets `name`, `seconds` and `option` columns plus new `names.csv` and `scores.csv`. Try `questions/sample-party.yaml`.

### Commits

- Docs: running simple-ars away from the venue works with any tunnel; keep it running, since it is hard to restart from the venue (6e3a735)
- Docs: Linux is tested with the Quick Tunnel and Claude Code (ARM64); how to pick the arm64 cloudflared; Linux fixes for cloudflared not found (20b980d)
- Docs: on Linux, install Chromium to get the PDF report (Chrome has no ARM64 Linux build) (79f73cb)
- Docs: implementation plan for named mode and quiz, with three party extras (lobby name wall, fastest podium, scoreboard countdown) (da4b398)
- Docs: the named-mode plan keeps its sample in a separate file, questions/sample-party.yaml; the anonymous samples stay simple (ed54975)
- Docs: the named-mode plan keeps one sample file per use (talk, party, quiz) with a table to pick one (888e719)
- Docs: named mode will be released as 1.0.0, the quiz as 1.1.0 (51bee4c)
- Question files: audience: named for party games, and scoreboard items (b089fb6)
- Named mode: guest names, one scored round per question, and ranking (no screens yet) (c708108)
- Named mode: names and scores are kept with the run, survive --resume, and are written to answers.csv, names.csv and scores.csv (3ceebfa)
- Named mode: phones can set a name, and the presenter screen gets the lobby, fastest guests and scoreboard data (dd7ad97)
- Named mode: guest names are checked by the AI in batches; rude names are not shown on the projector (838aecf)
- AI name check doesn't show as "Grouping…" on the projector, and keeps the 5 s gap after sort calls (a773153)
- Named mode: phones ask for a name before the first answer and show "You: name · change" (699ec69)
- Phones say "Please choose another name" when the AI turns a name down (8e2fcd8)
- Named mode on the projector: a lobby of guest names, the fastest guests podium, and a scoreboard that counts down to first place (128bbe0)
- Projector: the join address stays readable next to the fastest guests (54090b1)
- Docs: named mode for party games, a separate party sample, and a table to pick the right sample (1716079)
- "Grouping…" no longer stays on screen after the presenter moves on while names are being checked (56e0981)
- Name saving is rate-limited per address too, so a script can't flood the guest list (f05ab94)
- Docs: CLAUDE.md and the design plan know about named mode and the party sample (ab17e98)
- CLAUDE.md: named mode is on main (20188b1)

## 0.9.0 — 2026-12-06

- PDF report of a run, with an AI summary: offered when you press Ctrl-C (Enter skips it), or later with `uv run simple-ars-report runs/<folder>`.

### Commits

- CLAUDE.md: commit every change, never push unless asked or by the release script (02463fa)
- Linux install steps in the user manual, README and website (841d6a1)
- Docs: use the fastest network you can, and how to run simple-ars at home or the office instead of the venue (2bf66af)
- PDF report of a run with an AI summary: offered on Ctrl-C (Enter skips it), or later with simple-ars-report (42d968f)
- PDF report follows the question file's language (en, zh-TW or bilingual); runs now save the language in state.json (19d9115)
- Website: mention the PDF report (db29b8d)

## 0.8.0 — 2026-12-04

### Commits

- New option --resume-last: continue the last run of the same question file without asking (for scripts) (4183ed9)
- CLAUDE.md: mention --resume-last and --new-session (95bf6b4)
- CLAUDE.md: fix the status sentence about the script options (dbabf7e)

## 0.7.0 — 2026-12-04

### Commits

- The repo is now samsonchen/simple-ars (website: samsonchen.github.io/simple-ars); old links redirect (61c377d)
- README, website and user docs call it simple-ars, the repo's new name (bb37203)
- New option --new-session: always start a new session without asking about an earlier run (for scripts) (189f3b6)

## 0.6.0 — 2026-12-03

### Commits

- Design for sorting revealed text answers with an AI instruction (sort_answers) (c9780ec)
- Implementation plan for sort_answers (6e567bf)
- Question files: text questions can have sort_answers, an instruction for the AI to sort the revealed answers (49fbedb)
- AI sorting of answers: prompt, output schema and server-side checks (ae34389)
- Sorted answers are kept with the round, listed in order by the presenter API, and get a rank column in answers.csv (62f502b)
- On Stop, text questions with sort_answers are sorted by the AI after the final grouping pass (Claude: Sonnet; Antigravity: gemini-4-hydrogen-medium, or the --ai-model choice) (a521c6d)
- Show answers lists sorted answers numbered, with the AI's picks highlighted and a short summary of the rule (3dfb515)
- Docs and website: sort_answers (let the AI pick the best answers at the reveal), and resume only with a fixed address (c89aeaf)
- Sample question file explains sort_answers with examples; README and manual note that sorting uses Sonnet (Antigravity: gemini-4-hydrogen-medium) (7db97ec)
- Show answers: a slow or failed answer list no longer leaves it stuck on "Sorting…", and the label says "Sorting…" instead of "Grouping…" while the AI sorts (27a96ac)
- Sample question file reads as a public sample: generic title, no talk-specific notes (006ac79)
- README: an AI sorting cost section, and the Antigravity models for grouping and sorting (874db92)
- Docs: no prices (AI call costs and domain prices change, and the docs won't keep up) (258716d)

## 0.5.0 — 2026-12-03

### Commits

- Restart with the Quick Tunnel always starts a new session (it prints the --resume flag for the earlier run); the resume question is asked only with a fixed address (57e906b)

## 0.4.0 — 2026-12-03

### Commits

- Design for named mode and quiz (names, fastest guests, correct answers, scoreboard) (3b3ff30)
- New --cloudflare-tunnel-config option: simple-ars runs your Cloudflare named tunnel itself, one command with a fixed address (427eae6)
- Tunnel setup doc: separate example names for the tunnel, its config file and the address, and which name is which (8e1da89)

## 0.3.0 — 2026-12-03

### Commits

- Startup says how to stop (Ctrl-C); after a resume it says whether the audience must rescan the QR code (d8d3aa7)
- README: when to resume and when to start a new session (09cd23d)
- Resume question has a [q]uit choice; the Audience address in the terminal includes the session code, like the QR code (b208e10)

## 0.2.2 — 2026-12-03

### Commits

- Tunnel guide: cheap domains are fine to switch yearly; how a group can share one domain (543b8a9)
- New guide for sharing one domain with a group: setup and risks (f321497)
- Shared-domain guide: choose a domain name that doesn't point to your organization (ea1cbb1)
- Resume offers the last run of the same question file however old it is (no one-hour limit) (882265c)
- Startup output says "Presenter Remote" instead of "Remote" (bcbac8f)

## 0.2.1 — 2026-12-03

### Commits

- Show the version and release date at startup, and add --version (55a28ad)
- Print a Remote link to open the presenter page from another device (3042cf6)
- Tunnel guide: explain in plain steps what moving a domain to Cloudflare involves (da5adde)
- Tunnel guide: drop the paragraph about moving a domain's DNS (7be61a1)
- Tunnel guide: any domain works for a named tunnel; tips for choosing one (fefa160)

## 0.2.0 — 2026-12-03

### Added

- **Resume an interrupted run.** Run the same command again after Ctrl-C or a crash. If the same question file ran in the last hour, the terminal asks `[r]esume the previous session or is this a [n]ew session? [r/n, Enter to resume]`. Resuming keeps the question, the round and its votes, the presenter link, the session code and the results folder. `--resume RUN_DIR` continues any earlier run.
- **The phone page recovers by itself.** If sending an answer fails for a temporary reason (no signal, no response within 10 seconds, a Cloudflare error page), the answer stays on screen and is sent again automatically. After 2 failed updates in a row the page shows "Reconnecting…"; it goes away when the connection comes back. The audience never has to tap again.
- `tools/phone_recovery_check.py`: a browser check of the above.

### Fixed

- A typed text answer was lost, with no message, when Cloudflare returned an error page (for example 429) while sending.

### Docs

- New "More than 100 people?" section: 100 is the design size, not a limit in the code, and what actually limits it.
- New "If it stops by accident" section (README, website, user manual).
- The README starts with the website link.
- simple_ars has no server or domain of its own; use your own domain with `--public-url` if you want a fixed address.
- The Quick Tunnel limit is described as "200 HTTP requests waiting for a response at the same moment; more are refused, not queued".

### Commits

- Explain that rooms bigger than 100 people are fine (5377e0e)
- Docs: website link first, no personal domain, plainer tunnel limit (2b54365)
- Phone page recovers by itself from temporary failures (f3cff9b)
- Resume an interrupted run (crash recovery) (9f959ff)
- Add a changelog, a release script, and a testing and releasing guide (db6a2cd)
- Release script pushes every unpushed commit and checks nothing is left (a1d7fb2)

## 0.1.0 — 2026-12-02

First version.

- Multiple-choice polls with a live bar chart.
- Open-text questions with a word cloud. Answers that mean the same thing, in English or Chinese, are grouped by `claude -p` (Haiku) into circled terms, with themes beside the cloud and abusive answers hidden. Google's Antigravity CLI can be used instead (`--ai antigravity`). Without an AI CLI, polls work the same and text questions show a plain cloud.
- A title page with one QR code and one session code for the whole talk. Phones follow the presenter from question to question.
- Phones reach the laptop through a free Cloudflare Quick Tunnel by default, or `--public-url` / `--no-tunnel`.
- Results per run in `runs/<YYYYMMDD-HHMMSS>/`: `events.jsonl`, `sessions.csv`, `answers.csv`, `ai_calls.jsonl`.
- macOS, Windows 10/11 and Linux.
- User manual and website in English and Traditional Chinese.
