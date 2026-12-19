# The console on macOS as a signed app in a zip (2026-12-15)

Design agreed with Samson on 2026-12-15.

## Why

On macOS 15 and later, the first double-click on **Start Simple-ARS Console.command** from the downloaded
zip is blocked: the teacher has to find System Settings → Privacy & Security → **Open Anyway**. Apple removed
the old right-click → Open way round, so the quick starts are also wrong for current Macs. Teachers may never
have used Terminal or System Settings; this step loses some of them at the very start.

Tests on 2026-12-15 (throwaway builds in a scratch folder, signed with the Care Active Developer ID):

- A signed `.command` cannot be notarized: Apple answers "no signed executables or bundles. No tickets can be
  generated." A signed but not notarized script still needs Open Anyway. So the `.command` route is closed.
- An `.app` whose program is a bash script, and one whose compiled program opens Terminal with a script inside
  the app, were both notarized ("Accepted"), stapled, and passed Gatekeeper after a simulated browser download
  ("source=Notarized Developer ID"). Double-clicking showed only "… is an app downloaded from the Internet.
  Apple checked it for malicious software and none was detected", and the script inside the app then ran in
  Terminal with no second warning.
- Opened from the download folder, macOS ran the app from a random read-only copy
  (`/var/folders/…/AppTranslocation/…`), at a new path each time. So the app must never write into itself,
  and the console must not run from inside the app.

## Goals

- A Mac teacher downloads `simple-ars-console-X.Y.Z-mac.zip` (Safari unzips it by itself; with other browsers
  they double-click it), double-clicks **Simple-ARS Console**, and clicks **Open** once. Nothing else: no
  dragging, no disk image, no System Settings.
- The app works from wherever it is: Downloads, Desktop, Applications, a USB stick, or the read-only copy
  macOS makes. Moving it to Applications is optional.
- After the Open, everything works as today: the same Terminal window with the same lines and languages
  (closing it quits the console), the same first-start install of uv, Python and the packages, the same data
  folder `~/Library/Application Support/simple-ars-console`, the same "already running" behavior.
- Updating: download the new zip, double-click the new app. Sets, results and settings stay.
- `console/tools/release.py` builds, signs, notarizes and staples the app, and puts the Mac zip on the GitHub
  release next to the Windows zip.

## Non-goals

- Windows is unchanged apart from its zip's name (the `.bat`; SmartScreen's More info → Run anyway stays).
- No disk image (`.dmg`) and no installer (`.pkg`): Samson found the open-drag-eject steps too confusing.
- No Homebrew cask for now. Teachers may never use a terminal. A cask can come later, in a separate
  `samsonchen/homebrew-simple-ars` repo (nothing outside `console/` may mention the console).
- No native window: the console stays a browser page plus the Terminal window. No Dock menu, no menu bar item.
- No self-update (decision C4 stands). The app copies its own files into the data folder (below); that is
  not an update, it only runs the version the teacher started.
- The app does not move or copy itself anywhere (Samson, 2026-12-15): like the Windows start file, it stays
  where the teacher unzipped it, unless they move it.
- No app icon design in this change: the standard macOS app icon (my call; a real icon can come later).
- The core (simple-ars) does not change.

## Anti-goals

- Anything that brings back a trip to System Settings, or a second warning after the first Open.
- A release that is signed but not notarized, or not stapled (stapling lets it open offline in a classroom).
- A start that breaks or changes files under a console that is still running.
- Secrets in the repo: only the keychain profile name and the certificate's common name appear; the Apple ID
  and password stay in Samson's keychain.

## Approaches considered

1. **Signed `.command` in the zip.** Smallest change, but Apple refuses to notarize a script (tested). Dropped.
2. **Signed app in a `.dmg`, dragged to Applications.** The usual Mac way, but the teacher must open the image,
   drag, find the app in Applications and later eject; started from inside the image, a class breaks when it
   is ejected. Samson: too confusing. Dropped.
3. **Signed `.pkg` installer.** Puts the app in Applications by itself, but adds installer screens and usually
   the Mac password. Dropped.
4. **Signed app in a zip that copies the console into the data folder and runs it from there.** Picked
   (Samson). The same steps as Windows (unzip, double-click), and where the app sits no longer matters.
5. **Homebrew cask.** Needs Terminal; later, as an extra (non-goals).

## The Mac zip

```
simple-ars-console/          (no version; Samson, 2026-12-15: the unzipped folder keeps one name, the teacher
                              moves it where they like and replaces it on update; same folder name in the Windows zip)
  Simple-ARS Console.app
  Quick start.html
  快速入門.html
```

Made with `ditto -c -k --keepParent` (keeps the app's signature intact). The app inside is signed, notarized
and stapled; the zip itself is not notarized separately (a zip cannot carry a stapled ticket, and the app's
own ticket is what Gatekeeper reads).

## The app

```
Simple-ARS Console.app/
  Contents/
    Info.plist
    MacOS/simple-ars-console        bash: opens Terminal with Resources/start.command, then exits
    Resources/start.command         the launcher (today's .command, changed as below)
    Resources/app/                  the repository at the release commit (the same files as the zip's app/ today)
    Resources/app/console-build     one line: the console version and the release commit's short hash
```

- `Info.plist`: `CFBundleIdentifier` `ai.careactive.simple-ars-console`, `CFBundleName` and
  `CFBundleDisplayName` "Simple-ARS Console", `CFBundleExecutable` `simple-ars-console`, `CFBundlePackageType`
  `APPL`, `CFBundleShortVersionString` the console version, `CFBundleVersion` the commit count,
  `CFBundleDevelopmentRegion` `en`, `LSMinimumSystemVersion` `12.0`, `NSHumanReadableCopyright`
  "© <year> Care Active Corp.".
- The program is a short bash script (proven by test app A): it finds `Resources/start.command` next to itself
  and runs `/usr/bin/open -a Terminal <that path>`. No compiled program, so nothing to build per processor.
  The test that opened Terminal used a compiled starter, so the plan's first step confirms the script version
  does the same after a simulated download; if it does not, use the compiled starter from the test, built for
  arm64 and x86_64.
- Each double-click opens a Terminal window, as each double-click on the `.command` does today.

### start.command inside the app

The same messages, language choice and uv install as `launchers/Start Simple-ARS Console.command`, plus a copy
step before the start:

1. `RES` is the folder that holds `start.command` (inside the app, possibly a read-only copy).
   `DATA="$HOME/Library/Application Support/simple-ars-console"`.
2. **Copy the console out of the app when needed.** The console runs from `"$DATA/app/<build>"`, where
   `<build>` is the line in `Resources/app/console-build`. If that folder is missing or incomplete, copy
   `Resources/app` there: first into a temporary folder next to it, then rename it into place, so an
   interrupted copy is never used. Copy without the download mark (`ditto --noqtn` or equivalent) so nothing
   in the copy is treated as downloaded. The window says so in one line, in the system language ("Preparing
   this version of the console…" / Chinese equivalent); it takes a second or two.
3. **Never touch a running console's files.** A new version goes into a new folder; the old folder is left as
   it is. Folders of other versions are removed only when no console is running (the console's port does not
   answer, as the "already running" check uses today), and never the folder being started.
4. Run `uv run --frozen --project "$DATA/app/<build>/console" simple-ars-console`, with
   `UV_PROJECT_ENVIRONMENT="$DATA/python"` (one Python environment for all versions; uv updates it when the
   version changes).
5. Both packages stay editable installs (`simple-ars = { path = "..", editable = true }`): the console finds the
   core's `questions/` and `.claude/skills/` folders through `simple_ars.__file__` (`samples.py`, `aiq.py`).
   They point into `$DATA/app/<build>`, a fixed path for each version.

`app/` and `python/` are new entries in the data folder. "Save logs for support" and any code that lists the
data folder must leave them out where it matters (the builder checks `support.py` and `paths.py`).

Keep one source for the launcher text: either `release.py` derives the in-app `start.command` from
`launchers/Start Simple-ARS Console.command` by fixed substitutions, or the file in `launchers/` becomes the
in-app one and the old `.command` goes. Builder's choice; tests cover the in-app script either way.

## The Windows zip

`simple-ars-console-X.Y.Z-windows.zip` (renamed from `simple-ars-console-X.Y.Z.zip`, so each download says
which system it is for), with the same layout as today, without the `.command`.

## Release script

`console/tools/release.py` gets, on macOS only:

1. **Checks before anything changes** (before the version commit): running on macOS; one
   "Developer ID Application" identity in the keychain (or `SIGN_IDENTITY`); `xcrun notarytool history
   --keychain-profile "$NOTARY_PROFILE"` works (default profile `careactive-notary`). On any other system, or
   if a check fails, it stops with a plain message and changes nothing.
2. After the release commit: build the Windows zip; assemble the app from the same commit, sign it
   (`codesign --force --timestamp --options runtime`), zip it with `ditto`, notarize (`notarytool submit
   --wait`), staple, check with `spctl --assess --type execute`; then build the Mac zip around the stapled app.
3. **No partial releases.** Everything is built, signed, notarized, stapled and checked before the push and the
   GitHub release. If any of it fails (including Apple's service being down), nothing is pushed or published,
   for Windows either; the script says so. Recovery is today's: `git reset --hard HEAD~1`, fix the cause, run
   the script again. Failures after the push keep today's messages (create the GitHub release by hand with
   both files).
4. `gh release create console-v<version>` with both zips. The notes gain one line: which file is for which
   system.
5. `--dry-run` also does the macOS checks and says whether signing would work.
6. Notarization takes minutes; the script says so while it waits.

Tests mock `codesign`, `notarytool`, `stapler`, `spctl` and check the order, the arguments, the app layout,
`Info.plist`, file modes (the program and `start.command` 0755), the zip layouts, and the in-app script (copy
step, environment lines, never removing the folder being started). One manual check before the first real
release: build, then after a real download in Safari and in Chrome (the tests above only simulated one)
unzip, double-click, Open, and run a class; then start a second version while the first runs.

## Docs to change

- Quick starts (`console/docs/quick-start.md`, `.zh-TW.md`) and the web pages (`site/console-quick-start.html`,
  `site/console.html` and their `site/zh-tw/` versions): download the `-mac.zip` on a Mac and the
  `-windows.zip` on Windows. Mac: unzip if the browser did not, double-click **Simple-ARS Console**, click
  **Open**. Keep the app: it is what starts the console each time (the downloaded zip can be deleted, as
  on Windows). Updating on a Mac: quit, download the new zip,
  start the new app; the old app can go to the Trash. Remove the right-click → Open and Open Anyway steps.
- `console/docs/design.md` §6.7 (data folder: `app/`, `python/`), §6.9 (layout and launcher), §6.10 (release),
  §8 (testing).
- `console/docs/decisions.md`: C12, the Mac download is a zip with a signed, notarized app that runs the
  console from the data folder; why (Open Anyway on macOS 15+; scripts cannot be notarized; a disk image's
  steps confuse teachers).
- `console/README.md` and `console/CHANGELOG.md` (under Unreleased).
- `CLAUDE.md`'s console section, one line.

## Calls made in the design (not discussed with Samson)

- The app keeps the Terminal window (same behavior as today; no native window).
- Standard app icon for now.
- The app and its zip have the English name "Simple-ARS Console" on every system (a product name, like the
  file names); no Chinese Finder name. The zh-TW quick start says 「Simple-ARS Console」 as Finder shows it.
- The app's program is a bash script, with the compiled starter as fallback.
- The console's files go to `$DATA/app/<version-commit>/`, the Python environment to `$DATA/python`.
- The Windows zip is renamed `-windows.zip`.
- No partial releases: if notarization fails, neither zip is published.
- Minimum macOS 12.
- Default notary profile `careactive-notary`, changeable with `NOTARY_PROFILE`; identity found in the keychain,
  changeable with `SIGN_IDENTITY`.

## Left to the builder

- Whether the launcher text has one source file used two ways, or the in-app one is derived by substitution.
- How the in-app script tells a complete copy from an incomplete one, and how it checks that no console is
  running before removing old versions.
- How `release.py` is split into functions and how the macOS steps are mocked in tests.
- The exact wording of new messages (plain words, like today's; both languages).
