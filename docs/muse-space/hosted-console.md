# Hosted console: what changes from the original

Hosted mode (simple-ars issue #6; this setup installs core ≥ 2.2.2 and
console ≥ 1.9.2) lets an app that reaches the console only through its own JSON calls
show **the console's own page** instead of rebuilding its screens. This
document lists every difference between that page in the Muse space and the
original console page opened from the console in a browser. Normal use of
the console on a desktop is unchanged upstream; everything below is either
the console's own hosted-mode behaviour or the Muse host shell around it.

## Modifications to the console bundle: none

The bundle in the space — `console.js`, `console.css`, `css/`, `js/`,
`i18n/`, `version.json` — is copied from the console package's `static/`
folder **byte-identical**. No bundle file is edited, patched or
reimplemented on the Muse side, for any reason. The page
uses relative paths, has no inline scripts or handlers, no `eval` and no
remote addresses, and works under
`default-src 'self'; img-src 'self' data:`.

The only Muse-side page code is the host shell:

- **`index.html`** — the shell around the bundle: title (ARS 即時投票）,
  `lang="zh-TW"` before the console loads, viewport with
  `viewport-fit=cover`, an empty inline favicon (stops a `/favicon.ico`
  fetch outside the space's routes), the bundle stylesheets by relative
  path (copied from the bundle's own `index.html` link tags, not listed
  by hand), one small style keeping the console footer clear of the Muse phone
  bottom bar, and the module scripts in order: `host.js`, then
  `console.js`, so `window.SIMPLE_ARS_CONSOLE_HOST` exists when the page
  runs. This shell is the only adaptation of the console's own
  `index.html`.
- **`host.js`** — the host object (`request` / `openUrl` / `saveFile`,
  `pollMs` 3000, `maxFileBytes` 20 MB, `insets.bottom` 72 px on
  phone-width frames, 0 on desktop; contract in
  [specification.md](specification.md#host-object)), plus four host-side
  behaviours that touch no bundle code:
  - answers the page's four static-JSON fetches (`i18n/en.json`,
    `i18n/zh-TW.json`, `i18n/engine.zh-TW.json`, `version.json`) from
    copies imported from the same bundle files, because the space serves
    the built page and its assets, not loose files;
  - sizes the console frame to the visible height inside the Muse shell
    (viewport minus shell header and bottom bar) so the footer and
    sidebar foot are never under the phone's bottom bar;
  - the save toast, presenter interstitial and permission hint below, all
    single-language by `ui_language`.

## What hosted mode hides

The app owns the VM's folders, ports and AI setup, so the page hides
everything that acts on the console computer or cannot work for an
audience joining through a tunnel:

- **Question sets folder** — seeded by the agent (`<data-dir>/sets`); the
  teacher works with sets, not paths.
- **System file dialogs, Open folder, Open logs, and the data folder** —
  there is no desktop to open them on; files move through `saveFile` to
  the main chat and import through the page's own upload.
- **PowerPoint section** — not offered on Linux at all, hosted or not.
- **Presenter/engine port** (`engine_port`, fixed at 8000) — the presenter
  **key** stays visible and editable in Settings; only the port is hidden.
- **Update check — the whole "Other" section** — agent mode turns the
  check off; the teacher never has to think about versions.
- **"My own address" (`public_url`) and "Same Wi-Fi only" (`none`)
  tunnels** — the audience's phones cannot reach the VM. The tunnel menu
  shows only `allowed_tunnels`: `named`, `pinggy`, `pinggy-pro`.
- **Change links on the Class page** — the "audience joins" and AI lines
  have no Change links; both are changed in Settings.

And three sections change their wording instead of disappearing:

- **AI is read-only**: the AI in use, "provided by your app", and whether
  it works. No provider choices, no **Check again**, no setup help; when
  it doesn't work, the page tells the teacher to ask the app. (The AI is
  Muse's own, via the bridge — there is no key for the teacher to fix.)
- **My Cloudflare named tunnel** tells the teacher to ask the app's AI
  agent in the chat to set it up (send the tunnel file to the agent). The
  agent installs cloudflared and the tunnel files and sets
  `tunnel_config`, which cannot be set through the API. Free Pinggy and
  Pinggy Pro need no such help: Pro's token field stays in Settings.
- **About** no longer says the console runs on this computer; it tells the
  teacher to ask the app's AI agent for the console's logs when something
  goes wrong. The agent calls `POST /api/support/logs` (secrets removed
  from the zip) and hands the file to the teacher.

## Transport differences the teacher can feel

- **Pictures come as JSON** (set editor, AI proposals): once per picture
  per visit, thumbnails at most 480 px, never in the state poll. An
  animated GIF shows its first frame as a thumbnail; the set keeps the
  animated file itself.
- **Downloads go to the main chat.** Export, **Download report** and
  **Download results (CSV zip)** are handed to `saveFile`, written by the
  shim and delivered to the Muse main chat with a toast — never a blob
  download, which the space webview blocks. Files over 20 MB are refused
  with the limit named.
- **Only the public presenter link is listed.** **Open presenter page**
  opens `class.presenter_remote_url`; **Run the class from my phone**
  opens the QR page at the public address (`presenter_remote_url` with
  `/present` changed to `/present/qr` — the state's
  `presenter_remote_qr_url` is the console computer's localhost page and
  is not what the phone needs). Both go through `openUrl`; on a phone
  the host interstitial rewrites the QR link back to `/present?key=…`,
  because the teacher holding that phone needs the presenter page
  itself, not a QR code to scan with it.
- **Polling instead of a socket.** There are no WebSockets in either mode;
  hosted, the page asks for state every `pollMs` (3000 ms here) while
  something is going on, every 5 s otherwise, and not at all while hidden.
- **Offline means "restarting", not "window closed".** While `request`
  cannot reach the console (status 0 — VM replaced, services healing), the
  page says the app may be restarting it, keeps asking at its usual pace,
  and goes on by itself when answers return. No reload, no desktop wording
  about a console window. A class that was running when the console
  stopped has ended; its votes are kept and Results makes its report.
- **Version mismatch blocks class starts, not the page.** If the state's
  `api_version` is not the bundle's, the page shows a notice and does not
  start classes; everything else keeps working. A different console
  version alone only shows the notice. Either way the bundle in the space
  does not match the installed console — copy the bundle from the
  installed console's `static/` folder and rebuild the space.
- **Slow class starts explain themselves.** A start taking more than 15 s
  shows the console's pulsing hint to allow network access if the
  computer, a security app or the hosting app is asking (upstream). On top
  of that, the host shows its permission-card hint on class start and on
  tunnel code `connection_blocked` — dismissing after 12 s, before the
  console hint, and suppressed while `#class-slow` is showing, so one
  wait never shows two hints — and the shim posts a notice to the
  main chat — because on mobile the Muse permission card itself can wait
  silently. See
  [architecture.md](architecture.md#the-permission-card-on-free-pinggy).

## Phone behaviour

The console page works on a phone (360 px wide and up) in both modes; the
space keeps its own frame around it and leaves the page's width to the
screen. What the teacher gets, and which side provides it:

| Behaviour | Provided by |
|---|---|
| Below 640 px the areas are one row of tabs (the tab bar); headers and list rows stack; Settings is one column; nothing wider than the screen | Console bundle |
| "Stop the class now?" pops up under **Stop class** instead of squeezing the class details | Console bundle |
| The question-set picker does not bring up the on-screen keyboard over its list | Console bundle |
| Elapsed time since class start is right when the page's time zone differs from the console's (a UTC VM vs a phone in Taiwan showed 8 hours too many) | Console bundle |
| Selection bar, messages and last line stay above Muse's bottom controls (`insets.bottom` = 72 px at ≤ 768 px width, 0 on desktop, re-asked on rotation) | Host option, console layout |
| Footer and sidebar foot never under the phone bottom bar (frame sized to visible height) | Host shell CSS |
| Presenter link shows a copy-link interstitial — copy, paste into Safari/Chrome, rotate to landscape; **no "open anyway"** — because the embedded browser cannot rotate. The phone-QR link is rewritten to the presenter page itself | Host (`openUrl`) |
| Permission-card hint and main-chat notice on free-Pinggy starts | Host + shim |
