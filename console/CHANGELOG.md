# Changelog: Simple-ARS Console

## Unreleased

## 1.9.5 (2026-12-24)

Comes with simple-ars core 2.3.0 (the previous console release had 2.2.5).

### New
- Added a guide and one script for any AI agent that shows the console in its own app. The guide works in Muse.

<details>
<summary>All commits (5)</summary>

- Agent hosting: a guide and one script for any AI agent that shows the console in its own app (3164f49)
- Agent hosting guide: fixes from the first try on Linux (ports, repeated AI test, local network, PDF report) (e5d007f)
- Agent hosting: after a deliberate stop, the agent is no longer asked to start everything again (6b9ba26)
- Agent hosting guide: moved to docs/agent-hosting, next to the Muse space docs (a4a5eeb)
- Agent hosting guide works in Muse; it stays next to the Muse space docs and doesn't replace them (ac1cb11)

</details>

## 1.9.4 (2026-12-23)

Comes with simple-ars core 2.2.5 (the previous console release had 2.2.4).

## 1.9.3 (2026-12-23)

Comes with simple-ars core 2.2.4 (the previous console release had 2.2.2).

### Changed
- Set editor: a question's subtitle, ID and picture are right after its options, always shown, and the ID has a Copy button. A closed question shows its ID as a small tag that copies it when clicked, handy when you put questions on slides.

### Fixed
- Set editor: a long question title no longer pushes the Up, Down and Remove buttons to a second line, and in a narrow window or on a phone a long title no longer disappears from a closed question.

<details>
<summary>All commits (6)</summary>

- Muse space docs rewritten for hosted mode (core 2.2.2, console 1.9.2), with the old relay's test removed (091d586)
- Console: a question's subtitle, ID and picture sit right after its options, the ID has a Copy button and shows on closed questions, and long titles keep the buttons on their line (a123e33)
- Console: a closed question's ID is a small tag that copies it when clicked, and long titles stay visible on a phone (d925ddd)
- Console: on a phone, a closed question's ID tag and buttons stay together below its title (996df81)
- Console: in a narrow window a long question title no longer disappears beside its ID, and the browser checks run on Windows with output sent to a file (b087155)
- Console lock file: simple-ars core 2.2.3 (f882c09)

</details>

## 1.9.2 (2026-12-22)

Comes with simple-ars core 2.2.2 (the previous console release had 2.2.1).

### Changed
- The console now needs simple-ars core 2.2.2 or newer: wrong presenter keys from others behind the same address (a Pinggy tunnel, one classroom Wi-Fi) no longer pause the presenter.

<details>
<summary>All commits (2)</summary>

- Console: needs simple-ars core 2.2.2 or newer, where wrong presenter keys from others no longer pause the presenter (a7e96db)
- Console: lock file picks up simple-ars core 2.2.2 (3a6bee7)

</details>

## 1.9.1 (2026-12-22)

### Changed

- The console now needs simple-ars core 2.2.1 or newer, whose public-link check works behind slow proxies and odd `NO_PROXY` values (as on AI agents' VMs).

<details>
<summary>All commits (1)</summary>

- Console: needs simple-ars core 2.2.1 or newer, whose public-link check works behind slow proxies (cf7b521)

</details>

## 1.9.0 (2026-12-22)

Comes with simple-ars core 2.2.1 (the previous console release had 2.2.0).

### New
- Hosted mode: an app that runs the console in its own VM and reaches it only through JSON calls can show the console's own page. It copies the page's folder, which now uses relative paths and comes with `version.json`, and plugs in its own transport. In that mode pictures come as JSON, files are downloaded through the app, and items that act on the console's own computer are hidden. See `docs/for-ai-agents.md`, "Hosted mode".
- Pictures, Export, and a class's report and results zip can be asked for as JSON (`as=json`, `POST /api/runs/file`).
- The console page works on a phone: below 640 px wide the areas are one row of tabs, page headers and list rows stack, Settings is one column, and nothing is wider than the screen.
- A class start that takes more than 15 seconds shows a pulsing hint to allow network access if the computer, a security app or the hosting app is asking for it.
- In hosted mode, an app that draws its own controls over the bottom of the page can say how tall they are (`insets.bottom`). The selection bar, messages and the page's last line then stay above them.

### Changed
- In hosted mode, Settings shows only what means something inside the app: no question sets folder, presenter port, update check, "My own address" or "Same Wi-Fi only", and the AI is shown as provided by the app.
- In hosted mode, a named tunnel tells the teacher to send its tunnel file to the app's AI agent, and Run the class from my phone opens the QR page at the public address.
- A hosted page lists only the public presenter link.
- In hosted mode, About tells the teacher to ask the app's AI agent for the console's logs, and no longer says the console runs on this computer.
- In hosted mode, a console that can't be reached for a while is described as the app restarting it, and the page reconnects by itself.
- The Class page no longer has Change links on the "audience joins" and AI lines. Both are changed in Settings.
- The public-link check at class start waits up to 20 s per request, for slow egress proxies.

### Fixed
- The public-link check no longer stops on a `NO_PROXY` value that httpx can't read.
- The time since a class started is right when the page is open in another time zone than the console (an app's VM in UTC showed 8 hours too many on a phone in Taiwan).
- On a phone, "Stop the class now?" pops up under Stop class instead of squeezing the class's details.
- On a phone, the question-set picker no longer brings up the on-screen keyboard over its list.

<details>
<summary>All commits (12)</summary>

- Console: pictures, Export, and a class's report and results zip can be asked for as JSON (11ae5fd)
- Console: hosted mode, so an app that reaches the console only through JSON calls can show the console's own page (34fe9a4)
- Console: the page works on a phone, and a hosted page lists only the public presenter link (e2bfefc)
- Console browser checks find Playwright's browsers on Linux and Windows, and the hosted check runs its class on a free port (456c4fd)
- Console: in hosted mode Settings shows only what means something inside the app, and the phone QR opens at the public address (6e92eb7)
- Console: the public-link check waits up to 20 s per request and no longer stops on a NO_PROXY value httpx can't read (03c7ed4)
- Console: a hosted page says the app may be restarting the console while it can't be reached, and the named-tunnel line asks the app's AI agent (42e2ff7)
- Console: an app that draws its own controls over the bottom of the page can say how tall they are, and the selection bar and messages stay above them (8426128)
- Console: the Class page no longer has Change links next to how the audience joins and the AI; both are changed in Settings (24878e3)
- Console: in hosted mode About tells the teacher to ask the app's AI agent for the logs, and no longer says the console runs on this computer (03efbf7)
- Console: the time since a class started is right when the page is open in another time zone than the console (d937e16)
- Console: on a phone Stop class asks in a pop-up and the set picker doesn't bring up the keyboard; a slow class start shows a pulsing hint to allow network access (63a3a33)

</details>

## 1.8.0 (2026-12-21)

Comes with simple-ars core 2.2.0 (the previous console release had 2.1.0).

### New
- Question, option and info-page pictures can be GIF files, animated GIFs included. The editor's file picker offers them and shows them, and an animated GIF is saved as it is.
- Settings › How the audience joins has **Pinggy Free** and **Pinggy Pro**. They work through this computer's ssh and need a simple-ars core with Pinggy support. Pinggy Pro has a masked field for the access token, with a link to how to get it. Pasting the whole command from the Pinggy dashboard also works.
- Starting a class with Pinggy shows the same steps as the Quick Tunnel: getting an address from Pinggy, then waiting until it works (with the try number).
- Secrets are kept only in the data folder's `.env` file: the Pinggy Pro token, and now also the presenter key. The presenter key moves there from `settings.json` by itself at the first start. A Pinggy token found in `settings.json` also moves to `.env` and is never written back.
- Agent mode for AI agents that run the console in their own VM:
  - No downloads at start unless allowed, and no update check.
  - A list of allowed tunnels.
  - The start check looks only at the seeded AI, so no other AI service is called. AIs that were left out say "not checked".
  - The console state now includes `api_version`, the public address, a counter that moves when it changes, and the tunnel's status.
  - See `docs/for-ai-agents.md`.
- Write with AI takes PDFs and pictures with an OpenAI-compatible service too, if its model can read pictures.

### Changed
- The Quick Tunnel is marked as recommended. The Pinggy hints say to choose Pinggy only when ssh is the only way out, or where Cloudflare can't be used.
- On Windows, the `.env` file with the tokens can be read only by the user.
- The console needs simple-ars 2.2.0 or newer (for Pinggy tunnels and GIF pictures).

### Fixed
- AI settings and the presenter key are saved in `.env` exactly as typed. A value in quotes, one with ` #` in it, or one with spaces at either end now reads back unchanged. A value with a line break or another control character is refused.
- Installed with `pip install ./simple-ars ./simple-ars/console` from a copy of the repository, the console now finds the sample question sets and Write with AI works. The console carries its own copies of the samples and the question-writing rules.
- A tunnel problem message now goes away when the tunnel works again.
- The link check of a Pinggy Free address also works behind a proxy that only allows CONNECT.
- The check for a console that is already running no longer goes through a proxy.

<details>
<summary>All commits (26)</summary>

- Console separation rule: the root README may link to the console's README (c08c4fd)
- Console: question, option and info-page pictures can be GIF files, animated GIFs kept as they are (5a5384b)
- Console docs: GIF pictures in the changelog and the UI checklist (c1016b0)
- Console: Pinggy Free and Pinggy Pro tunnels; secrets only in .env (the presenter key moves there); agent mode, cloudflared download opt-in and tunnel allow-list for AI agents (e8ebdba)
- Console Settings: Pinggy Free and Pinggy Pro, with a masked field for the Pinggy Pro access token and a link to how to get it (492f495)
- Console: Write with AI takes PDFs and pictures with an OpenAI-compatible service too, as long as its model can read pictures (e13a5cc)
- Console decisions C20 (secrets only in .env, presenter key moved) and C21 (agent mode, download opt-in, tunnel allow-list, api_version); changelog; Windows test items for Pinggy (606ff1f)
- Console: clear the tunnel problem when the engine says the tunnel works again (d8315b3)
- Agent docs: how AI agents set up and drive the console (agent mode, seeding, tunnel codes, local API) (94ddf8a)
- Console: find the sample sets and Write with AI's rules when installed with pip from a copy of the repository (5b12477)
- Console: the link check of a Pinggy Free address also works behind an egress proxy that only allows CONNECT (4c4d513)
- Console agent mode: check only the seeded AI at start, so no other AI service is called (05aff61)
- Console: the check for a console already running never goes through a proxy (9e06dc2)
- Console agent mode: AIs left out of the start check say "not checked" (7cc079f)
- Console: plainer wording for AIs agent mode did not check (1698d14)
- Console on Windows: the .env file with the tokens is readable only by the user (4fcf983)
- Console: settings saved in .env read back exactly (quotes, " #" and outer spaces kept), and a value with a line break or control character is refused (d9517c7)
- Console: a Pinggy token put in settings.json moves to .env at start and is never written back to settings.json (7cf5fa4)
- Console changelog: .env values read back exactly (223defc)
- Console test: the port check test sets SO_REUSEADDR as the engine does, so it passes on Linux (0e08370)
- Console test: .env on Windows uses the core's owner-only rule with Administrators and SYSTEM removed (90e7581)
- Console: the Quick Tunnel is marked as recommended, and Pinggy says to use it only where Cloudflare can't be used (2aec3fd)
- Console: starting a class with Pinggy shows its steps (address from Pinggy, then waiting until it works) (63cc88e)
- Console: the Pinggy hints say to choose it only when ssh is the only way out, without a speed comparison (7b18fa7)
- Console: new website screenshots with Pinggy Free and Pinggy Pro in Settings; the editor shot no longer has the sticky bar across it (05b7fd4)
- Console needs simple-ars 2.2.0 or newer (Pinggy tunnels and GIF pictures) (54cb13e)

</details>

## 1.7.0 (2026-12-19)

Comes with simple-ars core 2.1.0 (the previous console release had 2.0.0).

### Changed

- The Quick Tunnel choice in Settings says it is for up to about 100 people. To reach more people, use your Cloudflare named tunnel. The quick start says the same.
- Settings has a new PowerPoint section. On Windows, **Add simple-ars to PowerPoint** adds the simple-ars add-in to PowerPoint. The add-in shows the presenter screen inside a slide. **Remove from PowerPoint** takes it away. On a Mac, **How to add simple-ars to PowerPoint** opens the steps on the add-in's page. On Linux the section is not shown.
- The PowerPoint section now handles a folder or registry it cannot write to.
- The editor's hint for a question's id says that `title` cannot be used, because it means the title page. With core 2.1.0 or newer, Check and Save refuse a question with the id `title`.

<details>
<summary>All commits (5)</summary>

- Console: the Quick Tunnel choice says it is for up to about 100 people (d7f8a72)
- Console editor: a question's id cannot be title (it means the title page) (c3a5362)
- Console separation test allows the PowerPoint add-in's design and plan (e55d3d3)
- Console: Settings adds simple-ars to PowerPoint on Windows, and shows how on a Mac (65c9669)
- Console: PowerPoint section handles a folder or registry it cannot write, and its Windows checklist (481b440)

</details>

## 1.6.1 (2026-12-18)

### Changed

- The quick start in the download ends with links to the website, the user manual, the question file reference, the tunnel guide, the changelogs and the Releases and Issues pages.

<details>
<summary>All commits (1)</summary>

- Console quick start ends with links to the website, the user manual and the other documents (824f1a4)

</details>

## 1.6.0 (2026-12-18)

Comes with simple-ars core 2.0.0 (the previous console release had 1.10.0).

Needs simple-ars core 2.0.0.

### New

- Settings has a Presenter screen section with a presenter key and a port. The key and the port stay the same from class to class, so a slide that shows the presenter screen keeps working. The key is passed to the engine in its environment, never on the command line. Leave the key empty for a new random key each class.
- The presenter key may only use letters, digits, and symbols found on a standard keyboard.

### Changed

- Settings: the presenter key field has an eye icon that shows or hides the key. With a key saved, a Use a random key for each class button empties the key field, and Save keeps that.
- A set that a running class uses can be opened to look at it (from Question sets, or Look at the set on the Class page). Every control is off except opening and closing a question. The set can be changed again after the class.
- Classes with a Quick Tunnel or Same Wi-Fi only start on the port from Settings (default 8000) instead of a random one. If that port is taken, the class does not start and the Class page names the port.
- The messages for a busy port and a bad presenter key no longer repeat themselves. In Chinese, the key is called 講者金鑰, as on the presenter page.

### Fixed

- Settings: what you typed in the tunnel section (for example the port of My own address) is no longer lost when the section is drawn again after a late answer, such as a tunnel zip import.
- A new try waits for the class's fixed port to be free again before it starts.
- Results now lists a second run that was started in the same second as another.
- Question sets reads a folder again when it would show folders or sets that no longer exist.
- On Windows, the presenter key field shows only one eye button, not a second one from Edge.

<details>
<summary>All commits (18)</summary>

- Console: design for the presenter key and a fixed port (8a89c8e)
- Plans for simple-ars embed and the console's presenter key (5c714a1)
- Console: Settings › Presenter screen sets the presenter key and the port, so slides keep working from class to class (fae4442)
- Console docs: the Presenter screen settings (decision C18, quick starts, changelog) (c141a7e)
- Console: a new try waits for the class's fixed port to be free again, and Results lists a second run started in the same second (1e74c00)
- Console: the presenter key may only use letters, digits and symbols on a standard keyboard (14782fd)
- Console: the busy-port and bad-key messages no longer say the same thing twice; the key is 講者金鑰 in Chinese, as on the presenter page (90dd8e0)
- Console: Question sets reads a folder again when it shows folders or sets the latest state no longer has (4d3247d)
- Console docs and support zip follow the single way to start (bc59116)
- Settings: what is typed in the tunnel section is kept when a late answer draws it again (22eb6f1)
- Console browser check: the tunnel file written to disk matches the zip on Windows too (no CRLF), so the late-import step runs there (b11a115)
- Console: Show button and a random-key button for the presenter key; a set in use can be looked at, read-only, from Question sets and the Class page (d94e319)
- Console docs: Show button, random key for each class, looking at a set during class (e8be29b)
- Console: eye icon inside the presenter key field, a real button for a random key, read-only text boxes for a set a class is using (fa5b21b)
- Console on Windows: the presenter key field shows only one eye button, not Edge's own second one (a960269)
- Console: random-key button only empties the field, Save keeps it; clearer text marking in read-only sets (c652cee)
- Console docs: the key field's eye icon, looking at a set in class from Question sets, the fixed port in the design, and a fix note in the changelog (33e2149)
- Console needs simple-ars 2.0.0 or newer (2f1affe)

</details>

## 1.5.0 (2026-12-18)

Comes with simple-ars core 1.10.0 (the previous console release had 1.9.0).

### New

- Search. Question sets has a search field that searches every folder, including the questions inside the sets. Results has one too. On Class, you choose the question set in a picker that opens folders or searches them.
- While a class starts, the Class page lists the steps with a clock. With a Quick Tunnel, it says this takes about a minute and points to the faster named tunnel. With core 1.10.0 or newer, it also shows the tunnel's own steps (address from Cloudflare, waiting until it works, and which try).
- The set editor and the Settings sections How the audience joins and AI have a Cancel button next to Save. In the editor, it asks first, then drops the changes since the last save and shows the set as saved. The editor stays open.
- The credit line from simple-ars's own pages is at the bottom of every page.

### Changed

- A new look. A sidebar on the left replaces the tabs, and the console opens on Class. Nothing was taken away: `docs/redesign/moved.md` lists where everything is now.
  - Question sets has one row per set with Use in class and Edit. The other actions are in a ⋯ menu.
  - In the editor, each question is one line until you open it.
  - Settings shows only the chosen option's fields.
  - The sidebar shows when a class is running.
  - File pickers use the page's language, and the audience is 聽眾 everywhere in Chinese.
- Ticking a set no longer moves the list. The selection bar floats at the bottom of the window, and messages show at the bottom too.
- Add the samples puts the sample sets in their own folder, **Samples** (範例題組). The top folder is now called **Top level** (最上層) instead of All sets.
- The AI choice "ChatGPT (Codex)" is no longer marked experimental.
- An error message stays until it is closed. Before, the page closed it on its own within a second or two (for example "The question sets folder is not there any more." after Add the sample sets). Opening Move to… or Delete on the selection bar closes an earlier message, since both open where the message is.
- Settings shows the question sets folder's whole path, never cut in the middle. It says "The console's own folder" in words when that is the default, so two folders whose paths end the same can't be mistaken for each other.
- The console's window says to stop the class before closing the window. On Windows, closing it during a class leaves the class without its results files. The next start says where its answers are, and Make report in Results finishes the class.

### Fixed

- A set no longer keeps its "In class now" tag in Question sets after a class that started and stopped within a few seconds.
- Question sets notices a folder added or removed outside the console (in Finder or Explorer), even an empty one. Before, the list kept showing a removed empty folder.
- On Windows, Chinese in paths and file names is drawn in Microsoft JhengHei, like the rest of the page, instead of MingLiU.
- Set titles in lists are no longer cut at the bottom.
- A folder path in Settings no longer wraps at a space inside a folder name.

<details>
<summary>All commits (42)</summary>

- Console: new look, part 1: sidebar, own design tokens and line icons, and a cleaner question sets list (551456d)
- Console: the page message stays when you switch areas; set rows keep the In class tag (c22a682)
- Console: own design tokens and line icons (decision C17); the core's tokens are no longer served (ee3c5c8)
- Console: file pickers in the page's language; a lighter selection bar in Question sets (a234730)
- Console: new look for Class, Results, About and the welcome card (6575e66)
- Console: new look for the set editor: a toolbar that stays at the top, the check as one line, Look that opens and closes, and compact questions and options (1a80a88)
- Console: new look for Settings and Write with AI: settings in sections with option cards, the AI as a badge, and a clearer proposal preview (55d0b60)
- Console browser check: wait until the chosen language is saved before reading settings.json (af69086)
- Console: quieter buttons in Results rows; unused styles removed (22b2340)
- Console: the keyboard focus ring shows on every button, and an open menu stays open when the list refreshes (bbb4c65)
- Console: the running class is one panel with its presenter buttons, a quieter finished class, and Start class without a gray band (4cbdd59)
- Console: Settings shows only the chosen option's own controls and saves when something changed; the AI proposal has a bar with Accept and Reject that stays at the top (3004d3b)
- Console: the set editor shows each question as one line until you open it, keeps subtitle, ID and picture under a fold, shows repeated hints once, and the check result looks the same everywhere (0b127dd)
- Console: set rows stay on one line at 1024 px, the welcome card is the page when nothing else is there, Running shows in the sidebar, shorter dates, and every keyboard stop shows its focus (044f1f5)
- Console: a Save or Start with nothing to do is quiet, the first start shows only the welcome card, and the audience is 聽眾 everywhere in Chinese (19b57ac)
- Console: Change with AI has the same width as the set editor (06e1720)
- Console redesign notes: review rounds with scores, every old feature's new place, and before/after screenshots (542f463)
- Console manuals and website pictures show the new look: the sidebar, the row menus and the proposal bar (f0c9ff9)
- Console on Windows: after the console's window is closed during a class, the next start says where its answers are (7cc1f7f)
- Console: the credit line at the bottom of every page, and a light page message that floats over the page and can hold more (7001c3d)
- Console: search all question sets, a selection bar that floats at the bottom, and the samples in their own folder (6b70d61)
- Console: choose the class's question set by folder or by search, and search the results (55b2424)
- Console: the floating selection bar no longer covers the credit line (d3eae70)
- Console: the set picker names the top folder with the same words as Question sets (2606ba1)
- Console: the set picker shows a set's file name only when it really differs from the title, as the set list does (b4024e9)
- Console manuals: Top level, the Samples folder, search in Question sets and the set picker on Class (0dad5fa)
- Console changelog: search, the set picker, the floating selection bar and the Samples folder (bf1b0a7)
- Console manuals: how the searches in Question sets, Class and Results work (873a0dd)
- Console: while a class starts through a Quick Tunnel, the Class page says it takes about a minute and where the faster named tunnel is chosen, with a clock since start (13f10e7)
- Console: while a class starts, the Class page lists the steps, with the Quick Tunnel's own steps and which try from simple-ars's progress lines (d6160aa)
- Console: the window and the quick starts say to stop the class before closing the window (d606578)
- Console: Settings shows the question sets folder's whole path, and names the console's own folder in words (d7bac75)
- Console: an error message stays until it is closed, instead of closing by itself a second later (2ecbe45)
- Console: Cancel next to Save in the set editor and in Settings, to drop changes not saved yet (e0493f3)
- Console: the AI choice is "ChatGPT (Codex)", no longer marked experimental (6f51c0a)
- Console: Question sets notices folders added or removed outside the console, even empty ones (ad0d32d)
- Console on Windows: Chinese in paths and file names is drawn in Microsoft JhengHei, like the rest of the page, instead of MingLiU (97db805)
- Console browser check: expect the page's own word for the system trash (Recycle Bin on Windows) (e9c12a9)
- Console: set titles in lists are no longer cut at the bottom, and a folder path in Settings no longer wraps at a space inside a folder name (dca373a)
- Console browser check: when a step fails, also print the errors the page threw (406656f)
- Console: a set no longer keeps its "In class now" tag after a class that started and stopped within a few seconds (cb75082)
- Console browser check: Open folder's check also reads the one-line Explorer command used on Windows (92110ab)

</details>

## 1.4.1 (2026-12-18)

### New
- On Windows, the question sets folder can now be a long path. Saving a set deep in folders works. If a path is too long for Windows, the console tells you.
- If you have no question sets, the console always offers the sample sets. Choose Add the samples to get them.

### Changed
- The Class tab's set menu now shows each set's title, with its folder, instead of its file name.
- The Save to exports folder and Open exports folder buttons are gone from Question sets. Use Export to download a set. Your sets are real files in the question sets folder.
- Save logs for support now puts its zip file in the logs folder inside the data folder. It used to go in the exports folder.
- After you delete a set with pictures, the page tells you the pictures are in the trash too. Put them back along with the set.
- When you move the question sets folder off a drive with no Recycle Bin, such as a USB stick, each original is deleted once its copy is checked.
- The console now needs core 1.9.0 or newer.

### Fixed
- On Windows, Open folder now opens a question sets folder with a comma in its name. It used to open Documents.
- On Windows, deleting on a drive with no Recycle Bin (a USB stick, or a network or virtual drive) now deletes nothing and tells you why. It used to delete for good.
- The message about a set or class that can't be deleted for lack of a Recycle Bin now appears in the page's language.
- When a set can't be moved to the trash, the message no longer calls it a class.
- If you start the console again right after pressing Ctrl-C, it now starts at once. It no longer says the port is in use for 30 seconds.

<details>
<summary>All commits (16)</summary>

- Console tests pass on Windows: a full path for the sets folder setting, a moment for a killed run's lock, no folder name ending in a space (f548258)
- Console on Windows: Open folder opens a question sets folder with a comma in its name, not Documents (93af4a2)
- Console on Windows: deleting on a drive without a Recycle Bin (USB stick, network or virtual drive) deletes nothing and says why, instead of deleting for good (c7f1214)
- Console: a set or class that can't be deleted because the drive has no Recycle Bin says so in the page's language (af64aaf)
- Console: the Class tab's set menu shows each set's title (with its folder) instead of its file name (c5fd25d)
- Console on Windows: saving a set deep in folders works (its backup path may pass 260 characters), and a path too long for Windows says so (20f3805)
- Console needs core 1.9.0 or newer (it writes multiple and ai_moderation and reads run summaries) (78c7d13)
- Console: when a set can't be moved to the trash, the message no longer calls it a class (aa5253d)
- Console: moving the question sets folder off a drive with no Recycle Bin (a USB stick) deletes each original once its copy is checked (063bb8d)
- Console: after deleting a set with pictures, the page says its pictures are in the trash too, to put back with the set (0be5064)
- Console decision C16 and docs/todo.md: titles in the Class menu, pictures in the trash, moving off a USB stick (d246f22)
- Console: the Save to exports folder and Open exports folder buttons are gone from Question sets (Export downloads the set; sets are real files in the question sets folder) (fc9b281)
- Console: Save logs for support puts its zip in the data folder's logs folder (was exports) (b8e6809)
- Console: starting again right after Ctrl-C works at once; it no longer says the port is in use for 30 seconds while the last connections close (30f319b)
- Console: the sample sets are offered whenever there are no question sets (Add the samples or Don't ask again; no Not now) (07a2af8)
- Console: the offer of the sample sets is always there when there are no question sets (no Don't ask again) (6b9be29)

</details>

## 1.4.0 (2026-12-17)

Comes with simple-ars core 1.9.0 (the previous console release had 1.8.3).

### New
- **Results** tab: every past class with **Open report**, **Open folder** and **Make report** (**Make report again** when a report exists), and **Delete**, which moves the class to the Trash (Recycle Bin on Windows). A class that did not stop, for example because the computer shut down, can be finished and get its report from here. The message about a lost class at start has a **Go to Results** button.
- **Question sets** has folders: open a folder, go back up with the line at the top, **New folder**, **Rename**, and tick sets and folders to **Move to…** another folder or **Delete** them. Deleting a folder asks first and shows how many sets are in it. A set row also has **Rename file**. New sets, imports and sets written with AI go into the open folder.
- Settings: **Question sets folder** chooses where your sets are kept, for example in Dropbox, Google Drive or iCloud, with **Move my sets there** or **Use this folder as it is**. A `.yaml` question file you put in that folder yourself shows up in the list.
- Settings: **ChatGPT (Codex, experimental)** as an AI choice, through OpenAI's Codex CLI with a ChatGPT login. The console finds `codex` on PATH or in the usual install folders. In the automatic choice it comes after Gemini (Antigravity) and before an API key. The quick start explains how to install it.
- Settings: **Import tunnel file (.zip)…** for a Cloudflare named tunnel. Choose the zip you were given and the console puts its files in the `.cloudflared` folder (making the folder if needed) and chooses the config file. Importing again asks before replacing a different file.
- Question editor: **Show answers as a list** and **Several answers per person** for free text questions, **Opens at once, no time limit**, and an answer time of 0 in quick-fire questions.

### Changed
- Deleting a question set moves it to the Trash (Recycle Bin on Windows), so you can put it back from there. Before, it went into the console's own backups folder.
- Each question set is now one `.yaml` file with its pictures in `figures/<file name>/` next to it, the same layout as simple-ars's `questions` folder. Your existing sets are moved into this layout once, at the first start. A new set's file is named after its title.
- Saving in the editor stops when the file was changed after you opened it (for example by cloud sync), and offers **Reload** or **Save anyway**. If a set file has a mistake or can't be read, the editor says so.
- Question editor: select-all questions are saved as `multiple: true` and the **AI check (names and answers)** box as `ai_moderation`. Older sets with `select` or `name_check` are not converted: the check names the new key to write. This needs the next simple-ars core release.

### Fixed
- Settings: when a tunnel zip is refused, the reason is shown in the console's language (it was English only), and a waiting **Replace** question goes away when another way to join is chosen.
- Windows: the file dialogs (**Choose file…** and **Import tunnel file (.zip)…**) now open in front of the browser and have a taskbar button, so it no longer looks as if the console has frozen. They also open in a few seconds instead of about 25: the console shows the system dialog itself instead of starting PowerShell.
- Question editor: changing a question between text and choice no longer carries over the "several answers" setting.

<details>
<summary>All commits (57)</summary>

- Console design: import a named tunnel from its zip, and a file dialog that stays in front on Windows (3370f57)
- Console plan: tunnel zip import and Windows file dialog (ab7d4e0)
- Windows: the file dialog opens in front of the browser, with a taskbar button (c94da3d)
- Check and install a named tunnel's zip into the .cloudflared folder (4cf79c9)
- Tunnel zip: accept only plain file names for the config file (a58831b)
- Settings: import a named tunnel from its zip file (02568ba)
- Settings page: Import tunnel file (.zip) button, with a question before replacing a different file (5576aa8)
- Console docs: importing a named tunnel's zip (cc546c9)
- Tunnel import and Windows dialog: safer PowerShell start, clearer zip and folder errors, tidier names (b67dae6)
- Windows: question sets keep their line endings, so an exported set is the same file; console tests pass on Windows (1d7257a)
- Designs: a copy of the questions in every run, reports for runs that did not stop, and the console's Results tab (b18398a)
- Plans: question copy, run lock and finishing runs (core); Results tab and renamed keys (console) (01e4986)
- Question editor: select-all saves multiple: true and the AI check (names and answers) saves ai_moderation; older sets still open (efd2679)
- Older question sets with select or name_check are rewritten to the new keys on disk when the console first reads, checks, imports or starts them (62dd87c)
- Rewriting older question sets to the new keys now touches only the real keys, never text inside a block, and works with Windows line endings (17ed834)
- Console: ChatGPT through Codex as an AI choice (experimental) (cd2d795)
- Plans: the console part of the Codex plan moves into the console's docs (df7ad5e)
- Question editor: answer lists, several answers per person, and questions that open at once with no time limit (39c2811)
- Question editor: changing a question between text and choice no longer carries over multiple (0ef1186)
- Console: Codex question writing at medium effort; starts with an older core (1c037f1)
- Results: list every class, and make the report for any of them, including a class that did not stop (c85dfc5)
- Results: the console still starts with an older simple-ars, and a report made from Results uses the AI the console found, as after Stop (9fc5f32)
- Results tab: past classes with Open report, Open folder and Make report; the message about a lost class points there (9b3dbf1)
- Console docs: the Results tab and the new question options (93033dc)
- Console Results: a busy report no longer sticks, a report made there clears the Class tab's offer, fuller screenshots and notes (a90b43e)
- Console no longer rewrites old question-set keys; sets with select or name_check show the check error that names the new key (b475266)
- Console Results tab: Delete moves a class to the Trash (Recycle Bin on Windows), so it can be put back; new screenshots (8580b03)
- Console on Windows: the file dialog opens in a few seconds (system dialog through a small Python helper instead of PowerShell) (6aeda99)
- Console: deleting a question set moves it to the Trash (Recycle Bin on Windows) instead of the console's backups folder (7ba495e)
- Console test for finding Codex passes on Windows (bca2519)
- Console: a half-made set from a failed AI accept is removed, not put in the Trash (7845df6)
- Design: question set folders and a question sets folder chosen in Settings (console) (ff77869)
- Design: set folders: imports and samples keep their own file names (dee5af1)
- Plan: question set folders and a chosen question sets folder (console) (b1448a4)
- Console: rules for folder and file names of question sets (e063176)
- Console: question sets are YAML files in a folder tree, named by their path (f1a8ce8)
- Console: question sets keep their class lock under any spelling, and odd file names are listed with a note (9ad6c03)
- Console: move, rename, copy and delete question sets with their pictures; folders (6b36abf)
- Console: copying a set with a long title gives a valid file; a picture written two ways moves once (db82ba8)
- Console: existing question sets are moved once into the new folder layout (14844e9)
- Console: choose where the question sets folder is (Dropbox, Google Drive, iCloud) (0580710)
- Console: moving the question sets folder never replaces what is already in the new folder (f2fecac)
- Console: question sets addressed by folder path everywhere (editor, class, AI, import, export, samples) (86d5337)
- Console: import takes pictures from any folder inside the set's zip, and a renamed import keeps its own picture paths (a01cd7b)
- Console: list every folder for Move to…, show which folders hold a set in class, and remember the open folder (2f03cfe)
- Console: folders in the Question sets tab: open, new, rename, move, delete; choose the question sets folder in Settings (756a7a5)
- Console docs: folders and the question sets folder (6d88e1b)
- Console web pages: folders in the Question sets tab and the question sets folder, with new screenshots (cb8ffd0)
- Console: links and junctions in the question sets folder are skipped, never listed or followed (98b7d00)
- Console: Move my sets there moves only question sets, their pictures and folders; other files stay and are listed (91fcbb4)
- Console: set files ending in .YAML or .Yml are question sets too; old backups never touch folders (bc81442)
- Console: moving or deleting a set keeps pictures a broken or unreadable set next to it may use, and refuses a move that would change more than picture paths (375ae19)
- Console: the list of sets is read from the question sets folder at most every 10 seconds and not again during a class, so synced folders stay quick (c1419df)
- Console: deleting a folder asks with the number of sets in it at any depth (0ecb504)
- Console editor: a set file with a mistake or one that can't be read says so, Reload warns that changes here are dropped, and the editor closes when the question sets folder changes (c6a6e4f)
- Console browser check: read the list of sets again after 1 s, since it writes sets straight to disk (8352a4c)
- Console: a refused tunnel zip says why in the console's language; the Replace question goes away when another way to join is chosen (2061017)

</details>

## 1.3.3 (2026-12-16)

### Fixed
- Windows: the first start no longer fails with "invalid peer certificate: UnknownIssuer" on networks that inspect HTTPS (some schools, offices and antivirus programs). The start file now trusts the Windows certificate store.

<details>
<summary>All commits (2)</summary>

- Console Windows launcher: trust the Windows certificate store, so installs work on networks that inspect HTTPS (c70016e)
- Console changelog: note the Windows certificate fix for the next release (1a49177)

</details>

## 1.3.2 (2026-12-16)

Comes with simple-ars core 1.8.3 (the previous console release had 1.8.2).

### Changed

- Each release's changelog now names the simple-ars core version that comes with it.
- A new simple-ars core now triggers a new Console release, so you get core updates sooner.

<details>
<summary>All commits (1)</summary>

- Console release: a newer simple-ars core is reason enough to release, and the changelog names the core it comes with (53aa216)

</details>

## 1.3.1 (2026-12-16)

### New
- The Quick start now explains how to remove the console completely, on Mac and Windows. The steps tell you which data folder to delete.

### Fixed
- The console page now declares its language from the start. Browsers set to Chinese no longer offer to translate it.

<details>
<summary>All commits (3)</summary>

- Quick start explains how to remove the console completely, on Mac and Windows (a3c2423)
- Quick start: the removal steps just name the data folder to delete (371d35c)
- Console: the page declares its language from the start, so browsers set to Chinese no longer offer to translate it (79f68ef)

</details>

## 1.3.0 (2026-12-15)

### New
- On a Mac, the console now comes as an app. Double-click it and click Open. You no longer need to change anything in Privacy & Security settings. The app is signed and notarized by Apple.
- The Mac app stays where you unzipped it. Keep it there.

### Changed
- The download is now `simple-ars-console-X.Y.Z-mac.zip` on a Mac and `simple-ars-console-X.Y.Z-windows.zip` on Windows.
- Both zips unzip to a folder named `simple-ars-console`. Keep this folder, and replace it when you update.
- The quick start guides now tell Mac users to download the app zip, double-click it, and click Open.

<details>
<summary>All commits (13)</summary>

- Console design: on macOS, ship a signed, notarized app in a zip so teachers no longer need Open Anyway (0c880ad)
- Console design: check the Mac zip after real Safari and Chrome downloads (04a2d3c)
- Console design: the Mac app stays where it was unzipped; the quick start says to keep it (ee439f0)
- Console plan: build the signed Mac app and its zip (fdc0669)
- Mac start script copies the console into the user folder and runs it from there (73f94ae)
- Mac start script stops when the app has no build line, and keeps its copies removable (16fea05)
- Release script can build the signed, notarized Mac app and its zip (392eee7)
- Release script shows Apple's own message when notarizing cannot start (e88209b)
- Console releases include a signed, notarized Mac app; nothing is published if notarizing fails (cf77704)
- Release script says which download failed, also after Ctrl-C (95eea00)
- Quick starts: on a Mac, download the app zip, double-click and click Open (0af4e79)
- Console docs: tighter quick-start checks; CLAUDE.md names both downloads (7f85ed1)
- Both console zips unzip to a folder named simple-ars-console, which teachers keep and replace on update (54d5d4a)

</details>

## 1.2.0 (2026-12-15)

### New
- When you start the console for the first time, a welcome card asks for your language and offers sample question sets in that language. If a sample can't be added, the card says so and keeps its buttons so you can try again.
- Settings now lets you choose your own Cloudflare named tunnel. A file dialog helps you pick the tunnel file, and the console reads its address and port for you. The tunnel runs along with your class.
- If you use your own address, Settings now has a port field. Classes on your own address start on that fixed port.

### Changed
- The language choice in the menu now reads 中文, matching what the screen shows.
- The quick start guide and docs now cover the welcome card, the 中文 menu choice, the named tunnel choice and the port for your own address.

### Fixed
- A wrong tunnel file no longer stops the console from starting.
- Tunnel settings show the new check for a fixed file, work even when macOS refuses browser control, and still save your other choices.

<details>
<summary>All commits (17)</summary>

- Console: design for the welcome card (language and sample sets) (78a4b24)
- Console: build plan for the welcome card (66cbe93)
- Console: add the sample question sets of one language from the simple-ars folder (426acdd)
- Console: tell the page when to ask the language and the samples question (32c3af0)
- Console: on first start, ask the language and offer the sample question sets; the menu says 中文 (f3f239e)
- Console docs: the welcome card with the sample sets, and the 中文 menu choice (ce47881)
- Console: welcome card keeps its buttons after an error and says when a sample could not be added (bb10ee6)
- Console quick start: name the language button 中文, as the screen shows it (f43a722)
- Console: design for the named Cloudflare tunnel choice and a fixed port for own addresses (534e76c)
- Console: build plan for the named tunnel choice and the fixed port (58a13ab)
- Console: open the system file dialog, and read a named tunnel's address and port (b0ff145)
- Console: file dialog filters on Linux, and safer reading of dialog output and tunnel configs (f684c8a)
- Console: run a named Cloudflare tunnel with the class, and start own-address classes on a fixed port (d1fe2cf)
- Console: a wrong tunnel file never stops the console, the port check sees every listener, and logs keep only the file name (6b4bdd8)
- Console: Settings offers my Cloudflare named tunnel with a file dialog, and a port for my own address (14c4572)
- Console docs: the named tunnel choice and the port for my own address (a050f5e)
- Console: tunnel settings show a fixed file's new check, work when macOS refuses browser control, and keep saving other choices (5386cdd)

</details>

## 1.1.1 (2026-12-15)

### Changed
- Console pages and docs now say "audience" instead of "guest" or "student". For example, you will see "Audience link" and "How the audience joins".

<details>
<summary>All commits (1)</summary>

- Console pages and docs say "audience" instead of "guest" or "student" (f943d8c)

</details>

## 1.1.0 (2026-12-15)

### New
- Set editor and AI preview now support select-all questions and info pages.
- Select-all questions loaded from files stay select-all while you edit their answers.
- The demo sets now include a select-all question and an info page. The Console web pages and screenshots show them, with a new set editor picture.

### Changed
- The Console now needs simple-ars 1.8.0.
- Set checks now read pictures on info pages. They also count questions the same way the engine does.
- Docs and website: a Cloudflare named tunnel was much faster than the Quick Tunnel and Pinggy in our tests. This is now stated wherever named tunnels come up.

<details>
<summary>All commits (6)</summary>

- Docs and website: a Cloudflare named tunnel was much faster than the Quick Tunnel and Pinggy in our tests, said wherever named tunnels come up (1842125)
- Console needs simple-ars 1.8.0; set checks read info-page pictures and count questions as the engine does (cf3e466)
- Set editor and AI preview: select-all questions and info pages (b2346bb)
- Set editor: select-all questions from files stay select-all while you edit their answers (7e7c537)
- Console screenshots: a select-all question and an info page in the demo sets, and a new set editor picture (6df8c2c)
- Console web pages: select-all questions and info pages in the set editor, with the editor picture (79d4e7e)

</details>

## 1.0.2 (2026-12-14)

### New
- The Console now downloads cloudflared by itself the first time you start it, when students join over the internet. If the download fails, the Download cloudflared button is still there so you can do it yourself.

<details>
<summary>All commits (1)</summary>

- Console downloads cloudflared by itself at the first start when students join over the internet; the Download cloudflared button stays for when that fails (115cadc)

</details>

## 1.0.1 (2026-12-14)

### New

- The console quick start now explains how to install and sign in to Claude Code or Gemini (Antigravity) on Windows and macOS. It also explains how to get cloudflared, which the start file does not install.

<details>
<summary>All commits (2)</summary>

- Project notes: console 1.0.0 is released, which files outside console/ may mention it, and the console check and release commands (07a95d8)
- Console quick start: how to install and sign in to Claude Code or Gemini (Antigravity) on Windows and macOS, and how to get cloudflared, which the start file does not install (bcd4f4e)

</details>

## 1.0.0 (2026-12-14)

### New
- First release: make, import and edit question sets, write them with AI, and run classes from a page in your browser, started by double-clicking a file on Windows or macOS.
- Question sets are saved as simple-ars files and checked with simple-ars's own rules. The console keeps backups.
- Import and export question sets as YAML, or as a zip when they have pictures. A damaged zip, or one with file names some computers cannot store, is refused with a plain message.
- Write with AI makes new question sets. To change a set, use Change with AI, next to Edit in Question sets and in the editor.
- The AI gives a proposal that you accept or reject. The preview shows every picture next to its question or option. Accept and Reject sit below the proposed set. If the AI cannot make a change, the earlier proposal stays and can still be accepted.
- Attach a quiz sheet as a PDF or photo (PNG, JPEG, WebP, GIF, BMP, TIFF or HEIC). The AI types the questions and cuts out each figure. Crops leave out the answer, the question text and nearby questions. Revising keeps the attached pages. For Word files, the console says "Save it as PDF first".
- Choose your AI in Settings: Claude Code, Gemini, an API key or no AI. Until you choose, the console looks for Claude Code first. The console works without any AI, and you can switch AI off in Settings. Check again and How to add an AI are in Settings.
- Start a class with one button. The console checks the link before showing it. When the class stops, it saves the results and report.
- The console downloads Cloudflare's cloudflared by itself when it is missing. If the download fails, you see an install hint.
- A "Run the class from my phone" button opens the QR code for the presenter page.
- If a class ends unexpectedly, the console tells you and shows where the votes are kept.
- simple-ars's own messages during a class also show in the console window.
- The console page is in English and Traditional Chinese, with a language menu. The start window uses your system's language: Traditional Chinese on a Chinese system, English otherwise.
- An About tab shows what simple-ars and the console are, the author, the license, links to the source code, website and issues, and both versions.
- Settings > Other makes one zip of the logs to send when something goes wrong. The logs record AI calls, AI detection and settings changes, but no keys, requests or answers.
- Only one console runs at a time. A notice tells you when a newer console is available. A running class is stopped cleanly when the console closes.
- Start files for Windows and macOS, with quick starts in both languages.

### Changed
- The console needs simple-ars 1.7.2 or newer.
- Pictures in a question set must come from the set's own folder.
- The presenter page opens without a link back to the console tab.
- Every setting, including the interface language, is saved in the console's own settings file, not in the browser.
- Traditional Chinese texts use Taiwan full-width punctuation.

### Fixed
- Other folders in `sets/` no longer break the set list.
- Notices now follow the language menu.
- Moving an option keeps the right answer.
- No tunnel or engine is left running when the engine stops by itself.
- A change written with AI cannot be saved over a set that a class is using.

<details>
<summary>All commits (58)</summary>

- simple-ars-console design draft: a separate project in console/ for teachers who don't use a terminal (8d96299)
- simple-ars-console build plan (2def8fc)
- simple-ars-console: an empty project in console/ and the rules that keep it separate from simple-ars (8ed5fd8)
- Separation test: skip only on clear network failures from uv (84ec10b)
- Console design: every setting, the interface language included, is saved in the console's own settings file, never in the browser (cbc6f7b)
- Console: per-user data folder, settings and a log without secrets (64deaa2)
- Console: question sets stored as simple-ars files, checked with simple-ars's own rules, with backups (0936f4f)
- Console: import and export question sets as YAML, or as a zip when they have pictures (0dd609d)
- Console: a damaged zip is refused with a plain message (0ff2638)
- Console: finds the AI to use by itself, Claude Code first, and works without any AI (11434ef)
- Console: AI check runs all AIs at once and remembers where Claude Code was found (b4d27e9)
- Console: write or change a question set with AI, as a proposal to accept or reject (de9b808)
- Console: pictures must come from the set's own folder (5dbbef3)
- Console: start a class with one button, check the link before showing it, and save the results and report when it stops (ecab4da)
- Console: no tunnel or engine is left running when the engine stops by itself (a8410ca)
- Console: downloads Cloudflare's cloudflared by itself when it is missing (1e415a9)
- Console: a broken cloudflared download always ends with the install hint (d47afe0)
- Console: the cloudflared size check ignores compressed answers (eb7dbbd)
- Console: the local web API, reachable only from this computer (34875e4)
- Console: AI can be switched off in settings, and unexpected errors still answer in the console's error format (5e774bd)
- Console: the console page, in English and Traditional Chinese with a language menu (3250a44)
- Console: Taiwan punctuation, notices follow the language menu, and moving an option keeps the right answer (1cff32f)
- Console: one console at a time, a notice when a newer console exists, and a running class is stopped cleanly when the console closes (2bf4461)
- Console: start files for Windows and macOS, quick starts in both languages, and the console release script that builds the teacher zip (048d2a9)
- Console release script: a failed step puts the files back and says how to recover (a898352)
- Console: README and the testing checklist, including Windows (50470ad)
- Console docs: correct the AI live check command (c571989)
- Console: other folders in sets/ no longer break the set list (1720ba7)
- Console: full-width punctuation in the Traditional Chinese texts (d52ea6f)
- Console: the presenter page opens without a link back to the console tab (9da30bf)
- Console: when the AI cannot make a change, the earlier proposal stays and can still be accepted (a4ba955)
- Console: a zip with file names some computers cannot store is refused with a plain message (6cbce7f)
- Console: after a class ended unexpectedly, the console says so and where its votes are kept (8d51de3)
- Console: the separation test runs all core tests without console/ and installs the core into a fresh environment (ebf5652)
- Console README: the console needs the simple-ars release with the start line (b20148e)
- Console: a "Run the class from my phone" button opens the QR code for the presenter page (ec3d839)
- Console docs: the console needs simple-ars 1.7.2, and the release order before console 1.0.0 (86f709a)
- Console: choose the AI in Settings — Claude Code, Gemini, API key or no AI (01f90d2)
- Console docs: the AI is chosen in Settings, Claude Code first until the teacher chooses (11b1c94)
- Console: the AI area only writes questions; Check again and How to add an AI are in Settings (39096fb)
- Console: the start window speaks the system's language (Traditional Chinese on a Chinese system, else English) instead of both (c4f71e3)
- Console: simple-ars's own messages during a class also show in the console window (bda9a48)
- Console tests: a change written with AI cannot be saved over a set a class is using (17bab31)
- Console: change a set with AI from Question sets (Change with AI next to Edit, and in the editor); Write with AI only writes new sets (9625083)
- Console docs: sets are changed with AI from Question sets; Write with AI makes new sets only (C7) (5bd9968)
- Console: attached PDFs and pictures (PNG, JPEG, WebP, GIF, BMP, TIFF, HEIC) are turned into numbered pages the AI can cut figures from (32991df)
- Console: the AI converts an attached quiz sheet (PDF or photo) into questions, typing the text and cutting out each figure; revising keeps the attached pages; Word files get "Save it as PDF first" (11f71ed)
- Console: the AI proposal preview shows every picture next to its question or option (9066e9e)
- Console: sharper figures from quiz sheets (PDF pages at 200 dpi), crops leave out the answer, the question text and nearby questions, and "pick N questions" takes only those (b083248)
- Console live check: converts a drawn 2-page quiz sheet PDF and a sideways phone photo with real Claude Code and measures each crop (101fce5)
- Console docs: attach a quiz sheet as a PDF or photo and the AI types the questions and cuts out each figure (C8) (0245970)
- Save logs for support: the console now logs every AI call for writing questions, AI detection and settings changes (no keys, requests or answers), and Settings > Other makes one zip of the logs to send when something goes wrong (deb106e)
- Console: an About tab with what simple-ars and the console are, the author, the license, links to the source code, website and issues, and both versions (97ea5ee)
- Console: Accept and Reject sit below the proposed set, not above it (6f44ad9)
- Console: a script that takes the website's console screenshots in English and Traditional Chinese, with made-up sets and presenter keys hidden (73ff704)
- Website: shorter console pages with only what is needed: what it does, two pictures, what it needs and the download; the quick start keeps the start-file steps (0baa4cd)
- Console needs simple-ars 1.7.2 or newer (32df760)
- Console release script no longer stops when console/uv.lock changed after a simple-ars release; it locks that file again anyway (1630cdc)

</details>

