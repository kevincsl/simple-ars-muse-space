# simple-ars-console: design

Status: draft for Samson's review (2026-12-14). Branch `console`; not merged to `main` until Samson has
tested it and says so. The first console release after the merge is 1.0.0.

## 1. Intent

simple-ars is a command-line program. Teachers who don't use Claude Code or a terminal, most of them on
Windows, can't use it today. simple-ars-console is a local web page on the teacher's own computer that does
everything a teacher needs before, during and after a class without a terminal:

- keep question sets: create, edit, duplicate, delete, import and export them;
- write a new set with AI (Write with AI), or change a set with AI (Question sets), from a prompt and optional
  pictures or PDFs, as a proposal the teacher accepts or rejects;
- start a class with one button (engine + Quick Tunnel + link check), then open the original presenter page;
- stop the class and get the results folder, the CSV files and the PDF report.

It is written new as a project inside this repository, in English and Traditional Chinese (Taiwan), for
Windows and macOS. It copies no code from the Muse reference code in `docs/muse-space/reference/`; it uses
the core's own functions instead.

## 2. Goals, non-goals, anti-goals

Goals

- A teacher downloads one zip, unzips it, double-clicks a start file, and gets the console in the browser.
- The same console page in English and Traditional Chinese, chosen by the user.
- AI is found automatically, Claude Code first; the console works with no AI at all.
- Teachers' sets, pictures and results survive replacing the unzipped folder with a newer version.

Non-goals

- No voting logic, scoring, presenter or audience screens in the console. The engine does all of that; the
  console starts it and opens its presenter page.
- No editing of a set while its class is running (the set is locked until Stop). The core's Q15 (no
  add-question UI in the presenter) still holds for the core.
- No hosting for other people, no accounts, no network access to the console (loopback only).
- No Linux launcher in 1.0 (the console itself should run on Linux; not tested or documented).
- Nothing for Muse: the Muse space keeps its own build in `docs/muse-space/`.

Anti-goals (a failure even if it works)

- Any change in how the core builds, installs, tests, releases or behaves because the console exists.
- Breaking the Muse build (`pip install -e ./simple-ars` plus its checks).
- A second set of question-file rules that drifts from the engine's.
- Simplified Chinese anywhere; secrets in the repo, logs or exported zips.
- A teacher losing sets on an update.

## 3. Constraints

The rules below go into `CLAUDE.md` as a ground-rules section on this branch (first commit):

- The console depends on the core, never the other way round. Nothing in `src/simple_ars/`, `tests/`,
  `docs/` (outside `console/`), `site/`, `tools/` or the root `pyproject.toml` may import, mention or depend
  on `console/`. One exception only: the core release script leaving out commits that only touch
  `console/`. The core's `pyproject.toml` and `uv.lock` never change because of the console.
- Deleting `console/` leaves the core building, installing (`pip install -e .`, `uv sync`), passing
  `pytest`, and releasing exactly as before.
- All console specs, plans, decisions, manuals and tests live under `console/`. Core decisions
  (`docs/decisions.md`) apply to the core only; console decisions go in `console/docs/decisions.md`.
- The console is its own project: own `pyproject.toml`, own `uv.lock`, own environment. It may refer to the
  core (a path dependency, public core functions, the engine as a child process), only where that is
  necessary or makes the design simpler. Anything new it needs from the core is a separate core commit
  first, written for any launcher (not naming the console), never in the same commit as console code.
- The console has its own version, changelog and release script, and states the lowest core version it needs.
- The Muse build (`docs/muse-space/`) keeps working unchanged with `console/` present. Nothing under
  `docs/muse-space/` is edited.

Other constraints carried from the core: no CDNs and no front-end build step; user text rendered with
`textContent` only; English or Traditional Chinese (Taiwan) only.

## 4. Approaches considered

1. **Separate repository.** Own pace and issues, but teachers install two things whose versions must match,
   and every new question-file feature has to be copied over by hand; the console falls behind quietly.
2. **Same repository, independent project in `console/`, command `simple-ars-console`** (chosen). One
   clone, one zip; the console uses the engine's own question-file check, so the rules can't drift; its own
   `pyproject.toml` and `uv.lock` (a uv workspace was considered and dropped: it would put the console's
   packages into the core's committed `uv.lock`); deleting `console/` changes nothing in the core.
3. **Subfolder with its own separate environment** (like `variants/`). Same repo but outside the tests and
   release tooling, with a second environment pointing at the engine; the costs of both 1 and 2.

Samson picked 2, with the separation rules in §3.

## 5. Layout

```
simple-ars/
  pyproject.toml, uv.lock  core; unchanged
  tools/release.py         core; leaves out commits that only touch console/
  console/
    pyproject.toml         name "simple-ars-console", depends on simple-ars (minimum: the core release
                           after the merge, §7), source { path = "..", editable = true }
    uv.lock                the console's own lock file
    README.md              for people reading the repo; links to docs/quick-start*.md
    CHANGELOG.md
    src/simple_ars_console/
      __main__.py          entry point `simple-ars-console`
      app.py               FastAPI app, loopback only
      sets.py              set store: YAML files + pictures, backups
      classrun.py          start/stop the engine, link gate, results
      aidetect.py          check which AIs work, pick the one to use
      aiq.py               AI proposals (create / modify a set)
      i18n.py + static/i18n/{en,zh-TW}.json
      static/              index.html, console.css, console.js (no build step)
    tests/                 pytest, run with the console package
    launchers/             Start Simple-ARS Console.bat / .command, first-run scripts
    tools/release.py       console release: version, changelog, teacher zip, GitHub release
    docs/                  design.md (this), plan.md, decisions.md, quick-start.md, quick-start.zh-TW.md
```

Command from the repo root: `uv run --project console simple-ars-console` (the start files run this;
teachers never type it). The console's environment is `console/.venv`, separate from the core's `.venv`.
The core wheel still contains only `src/simple_ars`.

## 6. Behavior

### 6.1 Set store

- Sets live in the question sets folder, chosen in Settings (default `sets/` in the data folder, §6.7; decision
  C16). A set is one `.yaml`/`.yml` file in the core's `questions/` layout: pictures in `figures/<file name>/`
  and logos in `logos/` next to the file. Subfolders (not `figures`, `logos` or names starting with `.`) are the
  folders shown in the Question sets tab, one folder at a time. A set's id is its path without the ending, for
  example `Biology/2026 fall/midterm` (`sets.py`, `setpaths.py`); moves, renames and deletes, with the pictures a set
  uses, are in `setmoves.py`, the folder change in `setsdir.py`. The YAML file is the source of truth; export is
  the file alone, or a zip with the pictures and logos it uses.
- Every check goes through the core's own loader (`simple_ars.questions.parse_questions` and the picture
  check `--check` uses). The console keeps no copy of the rules. Errors and warnings are shown as the engine
  gives them, in English; the common ones get a Traditional Chinese line from the console's message table
  (data, not regexes in code, keyed by a stable part of the engine message; unknown messages shown as is).
- The editor works on a form model and writes YAML. Comments in an imported, hand-written file are not kept
  once the set is edited in the console; the console says so on import when the file has comments.
- Before every change the previous YAML goes to `backups/<id>/<timestamp>.yaml` in the data folder; keep the newest
  20 per set. Backups follow a set that is moved or renamed.
- Every question-file key the core supports is editable (the list: choice/text/scoreboard/info page,
  select-all, subtitles, code, language, audience, name check, theme, logo, hide results, sort answers, answers,
  time limits and quick-fire, math, pictures). A key the editor doesn't know yet is kept as is and shown as
  "set in the file".

### 6.2 AI detection (`aidetect.py`)

Order used until the teacher chooses in Settings (first that passes wins):

1. Claude Code: `claude` found on PATH (and the usual Windows/macOS install places), and one tiny `claude -p`
   call with the JSON schema returns valid structured output.
2. Gemini (Antigravity): `agy` found and the engine's own self-test passes.
3. API settings: `SIMPLE_ARS_AI_*` in the data folder's `.env` (editable in the console's settings page) →
   `--ai openai` or `--ai anthropic` (the service chosen in Settings, else from the service address), tested
   with one tiny call.
4. None: the engine runs with `--ai none` (core addition C, §7): raw word clouds, names as typed, no
   sorting, no AI calls. AI question writing is off: in its place the AI area shows a short note ("AI
   question writing needs an AI on this computer"), a "How to add an AI" link, a "Check again" button, and
   a line saying a set can also be written with the make-ars-questions skill in claude.ai and imported.

Runs once at console start and again from a "Check again" button, not before every class. The teacher
chooses the AI in Settings from four options that are always shown: Claude Code (recommended), Gemini
(Antigravity), API key (Anthropic or an OpenAI-compatible service, with its fields), or No AI, each with a
status from detection (Ready / Not found on this computer / Not set up / the test's failure). Until a choice
is saved (`settings.ai` null), the order above picks the AI and the card marks it "(chosen automatically)".
A saved choice that is not ready is never replaced by another AI: the AI in use is none (the engine gets
`--ai none`, AI question writing is off) and Settings and the AI area say that the chosen AI is not ready.
The AI area shows the AI in use and a "Change the AI in Settings" button. The AI in use is passed to the
engine as `--ai …` and used for proposals. A plain "How to add an AI" page (both languages) explains the
options.

### 6.3 AI proposals (`aiq.py`)

The flow: prompt + up to 4 PDFs or pictures → a proposal (summary + full set) → preview every
question → Accept / Reject, or send another prompt to revise (round after round); create mode or modify mode
with a target set, fixed for the whole proposal. Where each mode starts (C7, added 2026-12-14 (Samson)):

- Write with AI (the AI area) makes new sets only: no "What to do" or target menu, and its texts say it
  writes a new set. After Accept it shows the notice and "Open in the editor".
- A set is changed from Question sets: "Change with AI" right after Edit in each row, and in the editor's
  header (leaving the editor asks first when there are unsaved changes). Both are shown only while an AI is
  in use and ready and no class is using the set. The button opens a Change with AI view inside Question
  sets (Back to the list): the set's title, "What should change?", the same attachment picker, Send, then
  the same proposal flow (`static/js/proposal.js` is shared by both places). Accept saves over the set (the
  usual backup first) and goes back to the list with a notice and "Open in the editor". A proposal for a set
  a class starts using cannot be accepted until the class ends (the view says so; the server refuses with
  `set_locked`).
- There is still one proposal at a time. While a change is in progress, Write with AI shows "A change to
  <set> is being prepared in Question sets." with a button to go there instead of its form; while a new set
  is in progress, the Change with AI view says so with a button to Write with AI.

Rules come from
`.claude/skills/make-ars-questions/rules.md` in the repo; every proposal is checked with the core loader and
sent back to the AI with the errors (up to 2 retries) before it is shown. Nothing changes until Accept.
With Claude Code: Sonnet, attachments supported. With an OpenAI-compatible service: attachments supported (the
page pictures go as `image_url` parts with data URLs; the model must read pictures, and an HTTP 4xx answer says so,
issue #5). With other AIs: text only; the console says so instead of failing. The proposal language follows the set's language.

Attachments and quiz sheets (C8, added 2026-12-14 (Samson)):

- Formats: PDF, PNG, JPEG, WebP, GIF, BMP, TIFF and HEIC/HEIF, sniffed from the content (the name does not
  count). Word, PowerPoint and any other file are refused with "Save it as PDF first, then attach it."
  (`needs_pdf`). Limits: 4 files, 20 MB each (120 MB per request), at most 20 pages in one PDF and 30 pages in
  all (`too_many_pages`). Attachments need Claude Code or an OpenAI-compatible service.
- Source pages (`sources.py`): before the AI call every attachment becomes numbered pages (1, 2, ...). A PDF
  page is rendered with pypdfium2 at about 200 dpi (long side at most 2400 px) and keeps its text; a picture is
  turned upright by its EXIF turn, made RGB, and kept as PNG (JPEG for photos: JPEG and HEIC sources), long
  side at most 2000 px. Each page keeps two copies: the sharp one, and the one the AI sees, shrunk only as far
  as needed for Claude to read it as is (long side at most 2576 px and at most 4784 tiles of 28 x 28 px), so
  the pixels the AI names are the pixels of the picture it saw. The AI gets the page pictures (never the
  original files), each after a line "Page N (file F, page P, W x H pixels):", and the prompt lists every page
  with its size, origin and (for PDF pages) its text.
- Crop embeds: the answer's `embed` items are `{"path", "page", "box"}`; `box` is `[x0, y0, x1, y1]` in
  pixels of the AI's copy (origin top left), or null for the whole page. The console orders the corners, refuses
  a box that is outside the page or smaller than 24 px (a check error the AI is asked to fix, like the other
  errors), clamps it to the page, adds a margin (2 % of the page's long side, at least 8 px) and cuts that part
  from the sharp copy as PNG (JPEG for photo pages). On each side the margin stops 3 px before other ink it
  meets (nearby text, an answer mark), unless the box's own edge has ink (the figure goes on past the box);
  then the whole margin is kept. The paths follow the usual picture rules
  (`figures/<stem>/...`), and only pictures the YAML uses are saved on Accept.
- The prompt asks for one question per sheet question in order (or only the questions the teacher picks),
  with the text and options typed, and one crop per figure (one per option when the options are figures)
  holding only the figure with its own labels: never the answer mark, the question number or text, the
  option labels, nearby questions or page edges; logos and decorations are left out.
- Revise keeps the pages of earlier rounds (new attachments continue the numbering), so "the picture for
  question 2 cuts off the battery" works without attaching again. The pages live in memory in `Proposals` and
  are dropped on Accept, Reject or a new start.
- The preview shows each picture next to its question or option: pending crops through
  `GET /api/ai/proposal/picture?path=...` (only the current proposal's own pictures), pictures a changed set
  already has through the set's picture route.

### 6.4 Class run (`classrun.py`)

- The engine's terminal lines go to `<data>/runs/console-<time>-<pid>.log` (keys and codes masked) and are also
  shown in the console's own window, each starting with `[simple-ars] `, as the engine prints them (the
  `READY_JSON` line is not shown). Added 2026-12-14 (Samson).
- Start: lock the set and start the engine as a child process on the set's own YAML file (no copy; the set
  stays locked while the class runs):
  `simple-ars <yaml> --port <port> --runs-dir <data>/runs --ai <chosen> --no-update-check`
  (the console does its own update check), with Quick Tunnel by default. A settings page offers four
  choices (added 2026-12-15): Quick Tunnel; My Cloudflare named tunnel (`--cloudflare-tunnel-config FILE`);
  My own address (`--public-url URL`); Same Wi-Fi only (`--no-tunnel`). The named tunnel is chosen with
  "Choose file…", which opens the computer's own file dialog (macOS: a Finder-style dialog that can show hidden
  files and starts in `~/.cloudflared` when it exists; Windows: the Open dialog; Linux: zenity or kdialog).
  The console reads the config and checks it: its hostname must route to `http://127.0.0.1:<port>` (port
  1024-65535) and it needs a tunnel line and an existing credentials file; Settings shows the address and port,
  or the reason the file can't be used. The class runs on the config's port; each class starts the tunnel and
  stops it at the end. My own address has a "Port on this computer" field (default 8000, 1024-65535) and the
  teacher keeps their own tunnel running at `http://127.0.0.1:<port>`. For both fixed-port choices the class
  does not start when the port is in use ("The port is in use by another program."). Settings › Presenter screen (decision C18, added 2026-12-18) sets a presenter key (empty: a random key each class) and the port for Quick Tunnel and Same Wi-Fi only (default 8000, 1024-65535, `engine_port`; the class does not start when it is in use). The key goes to the engine as `SIMPLE_ARS_PRESENTER_KEY` in its environment, never as a flag, only when set; a key and a port that do not change make the presenter screen's address the same in every class, so slides that show it keep working. A set that a running class uses can be opened read-only. Support logs show only
  the config file's name and the host.
- Read the engine's start information from a machine-readable line (core addition A, §7), not from the
  human-readable lines.
- Link gate: `GET /api/healthz` + `POST /api/echo` (fresh nonce) through the public URL, up to
  3 attempts; links are shown only after a pass; on failure show the diagnosis (`no_post`, `none`).
- While running: "Open presenter page" button (opens the engine's presenter URL), presenter and audience
  links to copy, AI status, elapsed time. No QR or join code in the console (they are on the presenter
  page's first page).
- Stop: a clean stop that saves results on both Windows and macOS (core addition B, §7), then
  `simple-ars-report` for the PDF, a results zip of the run's CSV files (never `state.json`), and
  "Open results folder" / "Open report" buttons.
- Closing the console window (or stopping the console) while a class runs stops the class cleanly, so
  results are always saved; if the PDF report wasn't finished, the console offers to make it at the next
  start. Reconnecting to a still-running engine is only for a console crash: the console finds it from its
  saved status at start and offers to reconnect or stop it. No engine is ever left running without a
  console.
- Only one class at a time.

### 6.5 Language

One page, a language menu (English / 中文) in the header. 中文 in the interface means Traditional Chinese
(繁體中文, code `zh-TW`). The choice is saved in the console's
`settings.json` in the data folder (§6.7), like every other setting; until the first choice, the page follows
the browser language (any `zh` → 中文, else English). All interface text lives in
`static/i18n/en.json` and `zh-TW.json`; a test checks both have the same keys. The interface language is
separate from a set's `language:`.

Welcome card: while no interface language is saved, a card at the top of the page first asks the language
(English / 中文); the choice is saved at once. It then asks "Add the sample question sets?" with **Add the
samples**. Add the samples copies every sample of the chosen language,
with its pictures, into Question sets; a sample whose title is already listed is skipped. The samples come from
the `questions/` folder of the simple-ars installation the console runs on (no network). The question shows
whenever Question sets is empty (also after every set was deleted, without a restart), and cannot be turned
off. A teacher with at least one set is never asked.

### 6.6 Look

The console has its own design tokens (`static/css/tokens.css`: five type sizes, a 4 px spacing grid, neutral
grays with one blue accent and success, warning and danger colors, radii, shadows, motion) and its own
components (`static/css/components.css`, `static/js/ui.js`): a left sidebar with the areas, page headers,
buttons, fields, panels, settings sections, lists with a ⋯ menu per row, badges, notices, inline confirms and a
toast. It uses a small set of line icons drawn for the console (`static/js/icons.js`, built with
`createElementNS`); no emoji and no icon library. The core's presenter keeps its own Course Deck look. Details,
the audit that led here and the review scores are in `docs/redesign/` (decision C17).

### 6.7 Data folder

`%APPDATA%\simple-ars-console` (Windows), `~/Library/Application Support/simple-ars-console` (macOS),
`~/.local/share/simple-ars-console` (Linux); `--data-dir` overrides. Holds `sets/` (the default question sets
folder; a folder chosen in Settings is used instead, and only the sets move there), `backups/`, `runs/`,
`logs/`, `bin/` (downloaded `cloudflared`), `.env` (every secret, owner-only, never logged: the AI API settings,
`SIMPLE_ARS_PINGGY_TOKEN` and `SIMPLE_ARS_PRESENTER_KEY`; C20), `settings.json` (no secrets; agent-mode fields, C21),
`runs/.pinggy/` (the core's own ssh key, known-hosts file and, during a Pinggy class, its ssh config),
`console.log` (presenter key, join code and secrets masked), and, since the Mac app (C12), `app/<version-commit>/` (the
console's files for that version, copied from the Mac app) and `python/` (the uv environment the Mac start script
sets with `UV_PROJECT_ENVIRONMENT`). Nothing in the unzipped program folder or the Mac app is written to
except uv's environment on Windows. All settings live here; the page keeps nothing in the browser (no localStorage,
sessionStorage, IndexedDB or cookies), so another browser or a cleared browser sees the same settings.

**Logs.** `console.log` (masked: presenter keys, join codes and the API key never appear) records AI detection
per AI (ready or why not), settings changes (the keys, and the values of `tunnel`, `ai`, `update_check`,
`ui_language`; never secrets or addresses), every AI call for writing questions (which AI and model, new or
change, request length, number of attachment pages, time, result: ok, number of check errors with the first one,
or the failure with the AI's error text and the last stderr lines, cut to 2000 characters), class start, stop and
failures, and unexpected errors. The teacher's request text and the proposal's YAML are never logged, only their
length. Past 2 MB the file becomes `console.log.1` (replacing an older one) and a new one starts; a lock keeps
two threads from mixing lines. Settings > Other > Save logs for support (`POST /api/support/logs`) writes
`logs/support-logs-<time>.zip` (`support.py`): `about.txt` (time, system, versions, AI choice and detection,
tunnel setting with only the address's host, data folder, port), both console logs, the newest 5
`runs/console-*.log`, and for the newest 3 runs a cleaned `events.jsonl` (only event types without students'
text, and without names, answers, device ids and addresses). Never in it: `.env`, sets, figures, backups,
`class.json`, `answers.csv`, `sessions.csv`, `names.csv`, `ai_calls.jsonl`, `state.json`, reports. Every text
file is masked again on the way in.

### 6.8 cloudflared

If `cloudflared` is not on PATH or in `bin/` and students join by Quick Tunnel or a named tunnel, the console starts
downloading it in the background as soon as it starts (`Console.fetch_cloudflared_if_needed`, called from
`__main__`; the start window says so and says when it is done or failed). If that fails, or the setting
changes to Quick Tunnel or a named tunnel later, the Class tab offers the same download as a button: Cloudflare's own release
binary for the platform from Cloudflare's GitHub releases into `bin/`, checks it runs (`--version`), and
passes its folder on PATH to the engine. Manual fallback shown: `winget install --id Cloudflare.cloudflared`
/ `brew install cloudflared`.

### 6.9 Launcher and teacher zip

`console/tools/release.py` builds two zips into `console/dist/` (changed 2026-12-15, C12):

```
simple-ars-console-1.3.0-windows.zip
simple-ars-console/                    (no version: the folder keeps its name across updates)
  Start Simple-ARS Console.bat
  Quick start.html / 快速入門.html     (the two quick starts)
  app/                                 the repository at the release commit (no .git, no runs, no tests data)

simple-ars-console-1.3.0-mac.zip
simple-ars-console/                    (Archive Utility names the unzipped folder after it)
  Simple-ARS Console.app               signed, notarized and stapled; holds the console files
  Quick start.html / 快速入門.html
```

The Mac launcher sources are `console/launchers/macos/start.command` and `simple-ars-console`; `tools/macapp.py`
builds the app from them. On each start the app opens Terminal with its start script, which copies the console
into `$DATA/app/<version-commit>/` when that folder is missing (window line: "Preparing this version of the
console. This takes a few seconds.") and runs it with the Python environment in `$DATA/python`. Old version
folders are removed when no console is running. The app never writes into itself and does not move itself.

Windows, first run of the start file: if `uv` is missing, install it for the current user with Astral's official
installer (no admin), then `uv run --project app/console simple-ars-console` from the unzipped folder (uv fetches
Python 3.12 and the packages; a few minutes, needs internet), then open the browser. Later runs: a few
seconds. If the console is already running, just open the browser. The window that stays open says "Keep this window open during class; close it to quit". The start
files and the console's own lines in that window follow the system language (macOS: the first of the
preferred languages, else `LANG`; Windows: the display language): any Chinese setting gives Traditional Chinese,
anything else English. The start files pass it on as `SIMPLE_ARS_CONSOLE_LANG` (`zh-TW` or `en`). Added
2026-12-14 (Samson).

Quick starts (`console/docs/quick-start.md`, `quick-start.zh-TW.md`, also in the zip as HTML) cover:
extract first (Windows: right-click → Extract All; not a OneDrive-synced folder), the one-time security
prompts (Windows SmartScreen: More info → Run anyway; macOS: click Open when asked about an app downloaded from the
internet), keeping the Mac app, what installs itself (uv, Python, packages), what the console downloads by itself (cloudflared), and the
optional AI (Claude Code recommended, then Gemini (Antigravity), then an API key) with links to official install pages.

Update notice: the console checks the newest console release on GitHub at start (silent on failure, off by
setting) and shows "a newer version is available, download it"; it never updates itself.

### 6.10 Versions and releases

- `console/pyproject.toml` carries the console version; first release after the merge: 1.0.0. Commits on
  the branch before that need no version bumps.
- `console/tools/release.py [patch|minor|major]`: changelog from commits touching `console/` since the last
  `Console release X.Y.Z` commit (same AI summary style as the core script), commit `Console release X.Y.Z`,
  build both zips, push, create GitHub release `console-vX.Y.Z` with them (only when Samson runs it).
  When the core version (root `pyproject.toml`) changed since the last console release, the section opens with
  "Comes with simple-ars core X (the previous console release had Y).", and that alone is enough to release
  (added 2026-12-16, Samson: the core release script reminds about this console patch release).
  It runs on Samson's Mac: before changing anything it checks signing (one "Developer ID Application" identity
  or `SIGN_IDENTITY`; the notary keychain profile `NOTARY_PROFILE`, default `careactive-notary`), and it signs,
  notarizes and staples the app before pushing. If notarizing fails, nothing is published. `--build-only` builds
  both zips from HEAD without committing or pushing.
- Core `tools/release.py`: leaves out commits that touch only `console/` (one pathspec change; a separate
  commit; `Console release` subjects already don't match its `^Release X.Y.Z$`).
- The console checks the installed core version at start against its minimum and says "update simple-ars"
  if older (in the zip they always match).

### 6.11 PowerPoint (`powerpoint.py`, decision C19, added 2026-12-19)

- Settings › PowerPoint comes after Presenter screen. The page asks `GET /api/powerpoint` each time Settings is
  built (`{"platform": "windows"|"mac"|"other", "added": bool|null, "running": bool}`; not part of `/api/state`,
  since on Windows it runs `tasklist`); the section stays hidden until the answer, and for `other` (Linux).
- Windows: a status badge (Added to PowerPoint / Not added to PowerPoint, from the registry), **Add simple-ars
  to PowerPoint** and **Remove from PowerPoint** (`POST /api/powerpoint/add`, `/remove`, one at a time; `409
  not_windows` elsewhere). Add downloads `https://samsonchen.github.io/simple-ars/powerpoint/manifest.xml`
  (httpx, 15 s), checks that it parses, has the add-in's Id and every `SourceLocation` under the add-in's address
  (else `502 not_xml|wrong_id|wrong_source`; no answer: `502 network`), removes every registration of the add-in,
  writes the file as downloaded to `<data folder>/powerpoint/manifest.xml` and sets the value named by that path
  (value = the path) under `HKCU\Software\Microsoft\Office\16.0\WEF\Developer` (winreg, imported only on
  Windows; the `Registry` class is the only part that touches it, tests use a stand-in). A registration of the
  add-in is a value whose name or data is the path of an existing, readable file holding the add-in's Id; values
  whose file is missing or unreadable are left alone, as in the add-in page's `install-windows.ps1`. A failed
  download or check changes nothing. Remove deletes every registration of the add-in and the file. After either,
  when `tasklist` finds `POWERPNT.EXE`, a note says to quit PowerPoint and start it again.
- Mac: a link styled as a button, **How to add simple-ars to PowerPoint**, to the add-in page's Mac steps
  (`…/powerpoint/#mac`, `…/powerpoint/zh-tw/#mac` in 中文), in a new tab.
- One line on both: during a class the link to paste in a simple-ars slide is **Presenter page (other device)**
  on the Class tab (the https one; the Presenter page link is `localhost`).

## 7. Core additions (separate core commits, for any launcher)

Made on this branch, before the console code that uses them. After the merge Samson releases the core
(1.6.1 as a patch, or 1.7.0 by the usual new-options rule; his call at release time); that version is the
console's minimum core version, and console 1.0.0 is released after it.

A. **Machine-readable start line.** On ready, the engine prints one line `READY_JSON {...}` with presenter
   URL, presenter remote URL, audience URL, run folder, port and version (same style as
   `UPDATE_AVAILABLE_JSON`), documented in `docs/for-ai-agents.md`. Launchers stop parsing human text.
B. **Clean stop on Windows.** On Windows a terminate is a hard kill, so results (`sessions.csv`,
   `answers.csv`) would not be written. Add a stop the engine treats like Ctrl-C on every platform: handle
   `SIGBREAK` on Windows (launchers start it in a new process group and send `CTRL_BREAK_EVENT`), documented
   in `docs/for-ai-agents.md`. Test on Windows.

C. **`--ai none`.** No AI at all: raw word clouds, names shown as typed, no answer sorting, no AI calls,
   no AI warnings; the report has no AI summary. Documented in the README's options and
   `docs/for-ai-agents.md`.

Each gets a line in `docs/decisions.md` written for launchers in general.

## 8. Testing

- `console/tests/` with pytest (fake AI runner, fake engine for unit tests; real engine on `--no-tunnel`
  for API tests). Run: `uv run --package simple-ars-console pytest console/tests`. Core `uv run pytest`
  stays unchanged (testpaths `tests`).
- A separation test in `console/tests/`: copy the repo without `console/` to a scratch folder, run
  `uv sync --locked` (the core lock must still match), `pip install -e .` into a fresh venv, and the core
  `pytest`; must pass. Also: `git grep -i console` outside `console/` finds only the release-script filter.
- Muse check: the install and `--check` steps of `docs/muse-space/build-procedure.md` Stage 1 against a fresh
  clone with `console/` present (manual or scripted, in a scratch folder).
- `tests/test_launchers.py` runs the Mac start script with a fake `uv` and `curl` (copies once, read-only app,
  half copies, old folders kept while a console runs, empty build refused) and checks that the four quick
  starts name the `-mac.zip`, the `-windows.zip` and **Simple-ARS Console**, with no `.command` or Open Anyway
  steps; `tests/test_macapp.py` covers the app layout, the signing check and the sign, notarize and zip steps (with fake tools). Manual check on a Mac, once per release: download the
  zip through a browser, unzip, double-click the app, click Open, and see the console start.
- End-to-end with the tunnel and real AI: outside the sandbox, on macOS here; Windows by Samson on a Windows
  computer, following a written checklist in `console/docs/testing.md`.

## 9. Calls made in the design (not discussed with Samson)

- Closing the console stops the class cleanly (§6.4).
- Set locked while its class runs; comments in imported files not kept after editing (§6.1).
- Console update check: notice only, never self-updates (§6.9).
- No Linux launcher in 1.0.

## 10. Left to the builder

- Endpoint names and page layout (for example three areas: sets, AI, class).
- Exact first-run scripts, process-group handling on each OS, port choice.
- Backup count and log rotation details.
- Wording of messages (plain, both languages, no design reasons in the teacher-facing docs).
