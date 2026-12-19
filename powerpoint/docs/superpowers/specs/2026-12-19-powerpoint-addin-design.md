# simple-ars for PowerPoint: design

Date: 2026-12-19. Status: approved by Samson (2026-12-19). Branch `powerpoint-addin`.

## 1. Intent

A presenter who talks from PowerPoint wants the simple-ars presenter screen inside the slides, not in a
second window: one slide per question, showing that question's live screen, and moving through the deck
moves simple-ars with it. Core 2.0.0 made this possible ("simple-ars embed": `/present?q=<question id>`, a
presenter key the presenter sets, a key box). Microsoft retired its free Web Viewer in December 2024, so
PowerPoint needs our own add-in to show a web page in a slide.

A throwaway test add-in (2026-12-19, scratch folder, never committed) proved it on PowerPoint for Mac and for
Windows (Microsoft 365, version 2608). This design turns that test into an official part of simple-ars.

Success: a presenter adds the add-in once per computer, inserts it on the slides that should show
simple-ars, types each slide's question id, pastes the presenter link once per computer, and then presents
the deck with the keyboard or clicker as usual; each simple-ars slide shows its own question, live.

## 2. Goals, non-goals, anti-goals

Goals

- A PowerPoint content add-in, "simple-ars", for PowerPoint on Windows and Mac (desktop).
- Its own sub-project in `powerpoint/`, under the same rules as `console/` (section 4).
- The simple-ars console adds it to PowerPoint: one click on Windows; on a Mac the button opens the
  instructions page (macOS allows only a person to put the file in PowerPoint's folder).
- Everything about it on its own web pages (English and Traditional Chinese, Taiwan), published with the
  website at `https://samsonchen.github.io/simple-ars/powerpoint/`.

Non-goals

- Microsoft's add-in store (AppSource) and deployment by a school's IT department.
- PowerPoint on the web, iPad, Keynote, Google Slides, Canva.
- Any change to the core (a separate request may follow, section 9).

Anti-goals (failures even if it works)

- The presenter key ends up in the .pptx file, or anywhere but the presenting computer.
- The add-in sends anything anywhere except to Microsoft's Office.js and to the presenter's own simple-ars
  address (the test's log lines are removed).
- The core names, links to or depends on the add-in.
- Long text about the add-in on the main web pages.
- The Mac button is called an install or a one-click install (Samson, 2026-12-19).

## 3. What the tests settled (keep as is)

| Behaviour | Why |
|---|---|
| The address and the presenter key are kept in the add-in's browser storage (`localStorage`) on this computer, shared by every simple-ars slide and deck; never in the .pptx. Each computer asks once. | Samson: "it is important". A deck sent to someone carries no key. |
| Only the question id is kept in the slide (Office document settings, per add-in box), plus the slide id the box learned (below). | The id is what differs per slide. |
| Pasting the whole presenter link (`https://…/present?key=…`, even with other text around it) fills the address with the origin, puts the key into the key box shown masked like typed input, and fills an empty question id from `q=`. The key is kept only when **Save for this slide** is pressed. A key read back from storage is never shown, only "kept on this computer". | Samson: teachers paste what simple-ars or the console shows; no new UI in core or console. "Key is not displayed only when the data is obtained from the slides itself." |
| Text boxes have auto-capitalize, auto-correct, spell check and auto-complete off. | macOS turned `compas-95` into `Compas-95`. |
| In the slide show the screen is `<address>/present?key=<key>&q=<id>` in a frame. While editing, the box shows its settings. | The core's embed contract. |
| Each box learns which slide it sits on when it first starts (the current slide at that moment), keeps that slide id in its settings, and in the slide show asks PowerPoint twice a second which slide is showing: its own slide coming up loads the screen fresh (so it sends its question); any other slide unloads it. | Windows PowerPoint loads all boxes when the show starts and reports no slide changes, so going back stayed on the last question. |
| Slide tracking is for Windows only (`Office.context.platform` is not Mac). On a Mac the box follows its own visibility: PowerPoint shows and hides each box itself, and for about a second after a box starts it answers the slide question wrongly (a box unloaded its own screen in the 14:31 test). | Slides 5 and 7 stayed blank on Mac. |
| When the page becomes hidden, the frame is unloaded (`about:blank`). | Mac: hidden boxes sending their question caused jumps back and forth. |
| Keyboard: if the frame takes the keyboard (the presenter clicked into the screen), the add-in takes it back within 300 ms and passes Next/Previous keys (→ ↓ Page Down Space Enter / ← ↑ Page Up Backspace) to PowerPoint (`goToByIdAsync`). | After a click the arrows moved simple-ars instead of the slides. |
| A **Redraw** button and the R key reload the screen; a **Settings** button goes to the settings. | Mac PowerPoint sometimes draws the screen small or half when a slide is shown again; Samson likes the button. |
| Mac repaint nudges (display toggle at 0.3, 0.8, 2.5 s, and after a resize); no cover panel, no delay. | Samson: "I want to see the real one." Windows does not need them; they do no harm there. |
| https addresses are what the add-in is for. `http://localhost` works on Windows (2608) but is blocked on Mac; the page says so and treats it as unsupported. | Samson: "I rather consider it does not support localhost." |

## 4. Project rules (as the console's)

- `powerpoint/` is its own project: own README, design, decisions, CHANGELOG, version, tests, and release
  script. It may refer to the core (the embed contract, the website); the core never refers to it.
- Nothing outside `powerpoint/` mentions it, except this allowed list (checked by
  `powerpoint/tests/test_separation.py`, the way `console/tests/test_separation.py` does):
  - `.github/workflows/pages.yml`: one step that copies `powerpoint/site/` into the published site, and the
    path trigger;
  - `site/index.html`, `site/zh-tw/index.html`: one short line with a link (below);
  - `tools/release.py` and `tests/test_release.py`: core releases leave out commits that only touch
    `powerpoint/`, as they do for `console/`;
  - `CLAUDE.md`: a short section, as for the console;
  - the core `CHANGELOG.md` (history);
  - `console/`: the console depends on the add-in (it installs it), never the other way round.
- Each change outside `powerpoint/` is its own commit, never mixed with `powerpoint/` or `console/` code.
- Deleting `powerpoint/` leaves the core and the console building, testing and releasing as before (the
  console's button then fails with its normal "could not get the add-in" message).
- `powerpoint/` text must not contain `console/`, `simple-ars-console` or `simple_ars_console` (the console's
  separation test forbids them outside `console/`). It may say "the simple-ars console" in words and link to
  the website's `console.html`.
- English or Traditional Chinese (Taiwan) only. No front-end build step. User text with `textContent` only.
  The one CDN is Microsoft's Office.js (`https://appsforoffice.microsoft.com/lib/1/hosted/office.js`), which
  Office add-ins must load from there.

## 5. Approaches considered

- **A. Own sub-project `powerpoint/`, published with the website** (chosen by Samson: "make this like
  console on its own subfolder"). Clean separation; costs a third set of docs and an allowed list.
- B. Inside `console/`: one fewer project, but the add-in has users without the console and its pages would
  live under the console. Rejected by Samson.
- C. Hosted outside GitHub Pages (another host): nothing gained; Pages already deploys the site.

Installing: the console button (chosen by Samson) over Microsoft's store (review effort, store add-ins often
blocked at schools, not easier for teachers) and a school's IT deployment (depends on others).

## 6. The design

### 6.1 Files

```
powerpoint/
  README.md                 what it is, how to run its tests and checks, release, documents
  CHANGELOG.md
  pyproject.toml, uv.lock   own environment: pytest (dev), playwright only via `uv run --with`
  docs/
    design.md               how it works (from this spec and the code), kept in step with the code
    decisions.md            P1, P2, … (first ones from this spec)
    testing.md              automated checks + the Mac and Windows hand checklist
    superpowers/specs/, plans/
  site/                     published at https://samsonchen.github.io/simple-ars/powerpoint/
    index.html              details page (English)
    zh-tw/index.html        details page (Traditional Chinese)
    style.css               may @import or link ../style.css of the main site
    img/                    screenshots (made by tools/screens.py, or hand-made by Samson)
    addin/index.html        the add-in's page (what PowerPoint shows), addin.js, addin.css
    addin/icon-32.png, icon-64.png, icon-80.png
    manifest.xml            the add-in manifest (points at addin/index.html)
    install-windows.ps1     adds/removes it on Windows without the console
  tools/
    release.py              version bump, changelog, commit (section 6.7)
    addin_check.py          browser check with a stand-in for Office.js (section 6.8)
  tests/
    test_separation.py, test_manifest.py, test_site.py
```

### 6.2 The manifest

- Same `<Id>` as the test (`120D805B-FBC6-47AD-A2C9-394B2A3F5971`), so slides made during testing keep
  working once the official manifest is installed.
- `DisplayName` "simple-ars", `ProviderName` "simple-ars", description in English with a zh-TW override,
  `<Version>` = the sub-project's version as `X.Y.Z.0`, icons, `SourceLocation`
  `https://samsonchen.github.io/simple-ars/powerpoint/addin/index.html`, `AppDomains` for nothing else,
  `Permissions` ReadWriteDocument, `RequestedWidth` 960, `RequestedHeight` 540, `AllowSnapshot` true.

### 6.3 The add-in page

- The test page, cleaned: no `/log` calls, no status log on screen except short messages under Save (saved,
  key kept, key too short, address taken from the link). Code split into `addin.js` and `addin.css`.
- Text in English, or Traditional Chinese when `Office.context.displayLanguage` starts with `zh` (all `zh-*`
  get Traditional Chinese).
- Settings screen (edit view): Address of simple-ars (paste the presenter link as it is), Presenter key
  (password box; "kept on this computer" placeholder when one is kept; at least 4 characters, the core's rule),
  Question id, **Save for this slide**, **Show screen now** (preview while editing), and a one-line hint that
  the key and address stay on this computer.
- Slide show: the screen in a frame, **Redraw** and **Settings** buttons small in a corner (as tested).
- Shows the add-in's version in the settings screen.
- Pasting the link (Samson, 2026-12-19): the address and key are shared by every slide, so one paste into any
  one simple-ars slide's settings covers the whole deck. With a Quick Tunnel the address changes at every
  start (and the key too when none is set), so those presenters paste once per class; the details page
  suggests a fixed presenter key, and a named tunnel or own address to paste only once ever.
- A saved address that no longer answers (for example last class's Quick Tunnel): the add-in checks it while the
  screen loads (a `no-cors` request to `<address>/api/healthz`; the frame loads at once, with no delay, and if
  the check fails the paste box replaces it).
- Paste box in the slide show (Samson, 2026-12-19): when there is no address, no presenter key, or the saved
  address does not answer,
  the slide shows, instead of the screen, a box "Paste this class's presenter link" with a **Use** button
  (Enter works too). Pasting takes the link apart as in Settings (the key shown masked, like typing); Use keeps
  the address, and the key when the link has one (or typed in the box's key field, which is required when no
  key is kept), on this computer, and the slide shows its question at once.
  Every other simple-ars box uses the new address when its slide comes up, and boxes already loaded hear of it
  through the `storage` event. So the address box in Settings may stay empty: a presenter with a Quick Tunnel
  pastes once per class during the show, never per question. The keyboard takeback never takes focus from
  this box.
- **Ask at every slide show** (Samson, 2026-12-19): a tick box in Settings, kept on this computer for every
  slide. When on, the first simple-ars slide of each slide show shows the paste box filled in with the kept
  address (the kept key masked, as "kept"); **Use** or Enter keeps them, or a new link replaces them; the other
  slides then follow without asking (a "confirmed in this show" mark in `localStorage`, heard by loaded boxes
  through the `storage` event). Any box seeing the editor again clears the mark. For presenters whose address
  stays the same but whose key changes each class, which the add-in cannot detect.
- An empty address box in Settings keeps the address already kept (Save never erases it).
- Question id `title` opens the title page (QR code) and goes back there when the slide returns (core 2.1.0,
  Q66 amendment, on core main at 4a14e8f; a question file with `id: title` is an error). The Question id box's hint names it ("`title` for the title page,
  empty for wherever the run is"); the details page says it needs simple-ars 2.1.0 or newer, the rest 2.0.0. *Builder's call:* how the check is timed and how a Cloudflare error page (the request answers
  but the tunnel is gone) is told apart, if at all.
- A pasted `http://localhost` link: on a Mac (`Office.context.platform` is Mac) the add-in says it will not
  work there and asks for the https link (Presenter Remote link); on Windows it is accepted.

### 6.4 The console

- Settings gets a section **PowerPoint** (EN) / **PowerPoint** (zh-TW), after Presenter screen.
- Windows: **Add simple-ars to PowerPoint** and **Remove from PowerPoint**, with a status line (added / not
  added, read from the registry). Add downloads
  `https://samsonchen.github.io/simple-ars/powerpoint/manifest.xml` (httpx, already a console dependency),
  checks it parses and has the expected Id and a `SourceLocation` under that address, writes it to
  `<data folder>/powerpoint/manifest.xml`, and sets the value named by that path under
  `HKCU\Software\Microsoft\Office\16.0\WEF\Developer` (winreg). If PowerPoint is running, the page says to
  restart it. Remove deletes the registry value and the file. Failures (no network, bad file) show a message
  and change nothing.
- *Builder's call:* other registrations of the same add-in. Add first removes every value under
  `WEF\Developer` whose manifest file has our Id (for example the test's, pointing at a dead tunnel), then
  registers its own; Remove takes away every value whose file has our Id; the status is "added" when any value
  points at an existing file with our Id. `install-windows.ps1` does exactly the same, so the console and the
  script agree on "added". Values whose file is missing or unreadable are left alone.
- Mac: one button **How to add simple-ars to PowerPoint** that opens the details page's Mac part in the
  browser (`…/powerpoint/#mac`, `zh-tw/#mac` for a Chinese console). Never called install.
- Linux: the section is not shown.
- The section also says, in one line, that during a class the link to paste is the **Presenter Remote link**
  on the Class page (the https one; the Presenter link is `localhost`).
- A separate console commit, with console decision C19, console design and quick starts updated (EN and
  zh-TW), console CHANGELOG under Unreleased, console tests (registry calls behind a stand-in), and the
  console's browser check if it covers Settings.

### 6.5 The details page

One page per language, everything about the add-in:
what it does (one picture of a slide with the screen), what you need (Microsoft 365 or Office 2021 or newer on
Windows, a current PowerPoint for Mac, simple-ars 2.0.0 or newer, an https address: Quick Tunnel, named tunnel or own address),
adding it (Windows: with the console, or `install-windows.ps1`; Mac: download the manifest, open
`~/Library/Containers/com.microsoft.Powerpoint/Data/Documents/wef/` with Finder's Go to Folder, drag the file
in, restart PowerPoint; the folder is made if missing), using it (insert on a slide: Home › Add-ins; type the
question id; paste the presenter link once per computer; present), the keys, Redraw, what is kept where (key
and address on the computer, question id in the slide), slides made on one computer work on another once the
add-in is added there, a slide copied from another slide (on Windows, press Save for this slide once on the copy), removing it, and known limits
(localhost on Mac; the first look of a slide on Mac may need Redraw). No design reasons (manual style).

### 6.6 The main web pages

`site/index.html` and `site/zh-tw/index.html` get one line each with a link, e.g. "Present from PowerPoint:
the simple-ars screen inside your slides → <a>simple-ars for PowerPoint</a>" (zh-TW the same in Traditional
Chinese), placed with the other "ways to use it" (near the console section). Nothing else. The console's web
pages (`site/console*.html`) are the console's; they may get one line too, in the console commit.

### 6.7 Versions and releases

- Version `1.0.0` at first release, in `pyproject.toml` and the manifest.
- `powerpoint/tools/release.py [patch|minor|major]`: on main, clean and up to date with GitHub; writes the
  CHANGELOG section from commits that touch `powerpoint/` since the last `PowerPoint add-in release X.Y.Z`
  commit, bumps both version places, commits, pushes main (which deploys the pages). Runs when Samson runs it.
- The add-in page goes live whenever main is pushed with a change under `powerpoint/site/` (the Pages
  deploy). So add-in work happens on branches and is merged when ready, like the website.

### 6.8 Tests and checks

- `test_separation.py`: nothing outside `powerpoint/` mentions it except the allowed list; nothing in
  `powerpoint/` contains the console's forbidden words; deleting `powerpoint/` from a copy leaves the core's
  `pytest` passing (slow, as the console's).
- `test_manifest.py`: the manifest parses, has the fixed Id, the version matches `pyproject.toml`, the source
  is the published address, icons exist.
- `test_site.py`: the details pages exist in both languages, link to each other and to the manifest and
  script; the add-in page has no `/log`, no address but Office.js and the configured one.
- `tools/addin_check.py` (Playwright, Chromium and WebKit): the add-in page with a stand-in Office.js and a
  real simple-ars run on `--no-tunnel`: pasting a link fills the boxes and masks the key; Save keeps the key in
  localStorage and puts only the question id and slide id in the document settings; slide changes load and
  unload the frame and the run moves to each slide's question, forward and back; keyboard takeback passes
  Next/Previous to the stand-in.
- `docs/testing.md`: the hand checklist on real PowerPoint (Mac and Windows), from the tests of 2026-12-19.

## 7. Constraints

- `localStorage` belongs to the origin `https://samsonchen.github.io`, which every GitHub Pages site of that
  account shares. Any page on that origin could read the kept key. Accepted for now: only Samson publishes
  there, and the core already treats the key as not a strong secret (console C18). A custom domain later
  would close this.
- macOS refuses scripts (and Finder driven by a script) writing into PowerPoint's folder (tested
  2026-12-19); only a person dragging in Finder works.
- Windows registry entry path tested on Microsoft 365 2608 only.
- Office.js must come from Microsoft's CDN.
- *Builder's call:* supported versions are Microsoft 365 or Office 2021 and newer on Windows (Edge WebView2)
  and a current PowerPoint for Mac. Office 2016/2019 bought outright run add-ins in Internet Explorer 11 or old
  Edge, where neither the add-in page nor the core's presenter screen runs; the details page lists that as a
  known limit. `addin.js` uses current JavaScript.

## 8. Left to the builder

The exact wording of buttons and messages (in the tone of the console and the site), the details page layout
(reuse the main site's style), the icons (from the site's existing look), screenshots, file split inside
`addin/`, how `addin_check.py` stands in for Office.js, and the order of commits within the rules above.

## 9. Follow-ups (not in this work)

- A possible core request, written for any page that embeds the presenter screen (not naming the add-in):
  the presenter screen re-fits when its own size changes, and sends its question again when its page becomes
  visible. That would end the Mac small/half drawing. Only if Samson agrees.
- PowerPoint on the web, and Microsoft's store, if teachers ask.
