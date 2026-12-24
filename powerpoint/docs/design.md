# simple-ars for PowerPoint: How it works

This describes the add-in as built. The decisions behind it are in `decisions.md`; the original design is
`superpowers/specs/2026-12-19-powerpoint-addin-design.md`. Keep this file in step with the code.

## What it is

A PowerPoint content add-in. PowerPoint shows a web page in a box on a slide; the page is
`https://samsonchen.github.io/simple-ars/powerpoint/addin/index.html`. In the slide show the page shows the
simple-ars presenter screen, `<address>/present?key=<key>&q=<question id>`, in a frame (the core's "simple-ars
embed"), with `&nav=off` when the slide hides Previous and Next. While editing, the box shows its settings. Microsoft retired its free Web Viewer in December 2024, so
PowerPoint needs this add-in to show a web page in a slide.

## Files

- `site/manifest.xml`: the add-in manifest. Fixed `<Id>` `120D805B-FBC6-47AD-A2C9-394B2A3F5971` (the same as the
  throwaway test add-in, so slides made while testing keep working), `<Version>` is a
  deck format version, `1.0.0.0`, not the release version (decision P7), `SourceLocation` is the published page, `ReadWriteDocument`, 960 x 540.
- `site/addin/index.html`, `addin.js`, `addin.css`, icons: the page PowerPoint shows. `addin.js` is the only
  script besides Microsoft's Office.js (the one CDN, which Office requires). No `/log` calls; nothing is sent
  anywhere except to Office.js and to the presenter's own simple-ars address.
- `site/index.html`, `site/zh-tw/index.html`, `site/style.css`: the details pages (manual for people).
- `site/install-windows.ps1`: adds or removes the add-in on Windows without the console.
- `tools/addin_check.py` with `tools/office_stub.js`: browser check with a stand-in for Office.js.
- `tools/dev_manifest.py`: writes the manifest with another address, for trying the add-in before publishing.
- `tools/release.py`: version bump, changelog, commit, tag, push.
- `tests/`: manifest, site, separation and release tests.

## What is kept where

- The address and the presenter key: the page's `localStorage` on this computer, shared by every simple-ars box
  and every deck (`simple_ars_address`, `simple_ars_presenter_key`). Never in the .pptx, so a deck sent to someone
  carries no key. A key read back from storage is never shown; the key box says "kept on this computer".
- The question id and the id of the slide the box sits on: Office document settings of that box (`qid`, `slide`), and `nav`
  (`off`) when Previous and Next are hidden on that slide.
  Save also removes `addr` and `key` from them, which the test add-in kept per slide.
- "Ask at every slide show" (`simple_ars_ask_each_show`) and the "confirmed in this show" mark
  (`simple_ars_show_ok`): `localStorage`, this computer.
- `localStorage` belongs to the origin `https://samsonchen.github.io`, shared by every GitHub Pages site of that
  account. Any page there could read the kept key. Accepted: only Samson publishes there, and the core does not
  treat the presenter key as a strong secret. A custom domain would close this.

## The page

Text is English, or Traditional Chinese when `Office.context.displayLanguage` starts with `zh`.

**Settings** (edit view): address (paste the presenter link as it is), presenter key (masked; at least 4
characters, the core's rule), question id (`title` for the title page, empty for wherever the run is), the
"Hide the Previous and Next buttons on this slide" tick box (`nav=off`, core 2.3.0; an older core ignores it), the
"Ask at every slide show" tick box, **Save for this slide**, **Show screen now**, the version. A pasted link is
taken apart: the origin goes to the address box, `key=` to the key box, `q=` to an empty question id. Nothing is
kept until Save. An empty address box keeps the address already kept. The text boxes have auto-capitalize,
auto-correct, spell check and auto-complete off (macOS turned `compas-95` into `Compas-95`).

A link put in a key field gives only its key; a filled-in address stays (it may be a fixed one, and the link the
localhost one). When the screen reports a refused key (`simple-ars:key-refused`, core 2.2.3), the paste box takes its
place, so the new key is kept for every slide.

**Slide show**: the frame, with **Redraw** and **Settings** buttons small in a corner. The R key also redraws.

**Paste box**: shown instead of the screen when there is no address or no key on this computer, when the saved
address does not answer, or at the first simple-ars slide of each show when "Ask at every slide show" is on. It
takes a whole link (the key shown masked); **Use** or Enter keeps the address, and the key if there is one, then
shows the screen. Other boxes use the new address when their slide comes up, and loaded boxes hear of it through
the `storage` event, so a presenter with a Quick Tunnel pastes once per class, not once per question. Any box
seeing the editor again clears the "confirmed in this show" mark.

**Is the address alive**: the frame loads at once; alongside it a `no-cors` request goes to
`<address>/api/healthz`. If that fails (last class's Quick Tunnel name no longer exists, a closed port), the paste
box replaces the screen and is left empty, so a pasted link is not added to the dead address. A Cloudflare error
page (the tunnel is gone but something answers) is not told apart.

**`http://localhost` on a Mac**: PowerPoint for Mac blocks it. The page says so and asks for the https link (the
Presenter Remote link). On Windows it works and is accepted.

## Which slide is showing

Each box learns which slide it sits on when it first starts (PowerPoint starts a box when its slide is on screen,
so it is the current slide) and keeps the slide id in its settings.

- **Windows**: PowerPoint loads all boxes when the show starts and sends no slide-change events, so going back
  stayed on the last question. Each box asks PowerPoint twice a second which slide is current. Its own slide
  coming up loads the screen fresh, which sends the question (the core moves the run to it); any other slide
  unloads the frame (`about:blank`).
- **Mac**: PowerPoint shows and hides each box itself. Slide tracking is off (for about a second after a box
  starts it answers the slide question wrongly). The box follows `visibilitychange`: hidden unloads the frame
  (hidden boxes sending their question made the run jump back and forth), visible loads it fresh.
- `Office.context.platform` tells them apart.
- A box learns its slide only when none is remembered. A slide copied from another slide keeps the original's slide id, so on Windows the copy does not show on its own slide until **Save for this slide** is pressed on it once (Save learns the slide again). The Mac follows visibility and is not affected.
- A frame loaded fresh sends its question when it is on screen; the core does nothing when the run is already at
  that question, and stops an open vote first when it is at another.

## Keyboard

A click inside the frame moves the keyboard there, and then the arrows move simple-ars, not the slides. The page
takes the keyboard back within 300 ms (only when a key is kept, so the screen's own key box is not interrupted;
never from the paste box) and passes Next keys (right, down, Page Down, Space, Enter) and Previous keys (left, up,
Page Up, Backspace) to PowerPoint with `goToByIdAsync`. In the settings and the paste box, Enter and Space press the
focused button instead.

## Drawing on a Mac

PowerPoint for Mac sometimes draws the screen small or half when a slide is shown again. The page hides and shows
the frame again at 0.3, 0.8 and 2.5 s after a load and 150 ms after a resize, and has the Redraw button. There is no
cover panel and no delay: the real screen is shown at once. (A possible core change, so that the presenter screen
re-fits itself, is noted in the spec's follow-ups.)

## The simple-ars console

The simple-ars console adds a PowerPoint section to its Settings. On Windows its buttons add and remove the
add-in: it downloads the published `manifest.xml`, checks the Id and the `SourceLocation`, saves a copy in its data
folder and sets a value under `HKCU\Software\Microsoft\Office\16.0\WEF\Developer`; removing deletes both. On a Mac
its one button opens the details page's Mac part, because macOS lets only a person put the file in PowerPoint's
folder. `install-windows.ps1` works on its own: adding first removes every other
value whose manifest has our Id (for example a test's, pointing at a dead tunnel); removing takes away every such
value; values whose file is missing or unreadable are left alone. The console depends on the add-in, never the
other way round.

## Release

`tools/release.py` sets the version in `pyproject.toml` and `site/addin/index.html` (not in `site/manifest.xml`, whose version is the deck format's, decision P7), writes the
CHANGELOG section from the commits that touch `powerpoint/`, commits "PowerPoint add-in release X.Y.Z", tags
`powerpoint-vX.Y.Z` and pushes main. The Pages workflow then publishes `powerpoint/site/` at
`https://samsonchen.github.io/simple-ars/powerpoint/`. Work happens on branches and is merged when ready, because
every push of main with a change under `powerpoint/site/` goes live.

## Limits

- Needs simple-ars 2.0.0 or newer (`title` needs 2.1.0), and an https address (Quick Tunnel, named tunnel or own
  address); `http://localhost` works on Windows only.
- Microsoft 365 or Office 2021 and newer on Windows (Edge WebView2), and a current PowerPoint for Mac. Office
  2016 and 2019 run add-ins in Internet Explorer 11 or old Edge, where neither the page nor the presenter screen
  runs.
- Tested on Microsoft 365 version 2608 (Windows) and a current PowerPoint for Mac, 2026-12-19.
