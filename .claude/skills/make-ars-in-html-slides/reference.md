# /make-ars-in-html-slides: reference

Details for the steps in SKILL.md. Everything you say to the presenter is in their language; the wording below is English and is a guide, not a script.

## The scripts

Both scripts are in this skill folder and use only the Python standard library. Run them from the skill folder, or give their full path.

| Command | What it does |
|---|---|
| `python3 add_to_export.py list EXPORT` | The slides of a Slides web-page export, as JSON: `[{n, label, notes, note_ids}]`. |
| `python3 add_to_export.py build EXPORT MAP --questions FILE.yaml -o OUT` | A2: writes OUT, a copy of the export with simple-ars added. EXPORT is not changed. |
| `python3 build_deck.py list DECKDIR` | The slides of a deck folder, as JSON rows `{n, id, label, notes, note_ids, hidden, unsupported}`. `n` is `null` for a hidden (skipped) slide, which `build` leaves out; the other slides are numbered 1, 2, 3… in order. |
| `python3 build_deck.py build DECKDIR MAP --questions FILE.yaml -o OUT [--no-videos]` | A1: writes OUT, one HTML file with our own player, the deck's pictures, fonts and videos inside it, and simple-ars added. |

`--no-videos` keeps each video's still picture and lists the video slides on stderr; pass those slide numbers on to the presenter.

Slide numbers in the map are the `n` of the list: for A2 the export's slide numbers, for A1 the shown slides only (hidden slides have no number).

## When a script refuses

Exit 2 always comes with one plain sentence on stderr. Pass it on in the presenter's words; never work around it by editing files by hand.

- `add_to_export.py`: "not a Slides export, or Slides changed its export" (the markers it needs are missing: ask whether this is the file from Share › Export › Web page; if it is, Slides has changed its export, so offer A1 instead), OUT equal to EXPORT (pick a new name; the export is never written over), or a map error.
- `build_deck.py`: a missing asset, naming the slide (read that asset again, see "Reading a Slides deck into DECKDIR"), or a map error.
- A map error names the slide and why (a number that is not a slide, an id that is not in the question file). Fix the map and run again.

## The two ways

Say each in about two lines:

- **A2, Slides' own web-page export.** You export the deck with Share › Export › Web page and give me the file; I add simple-ars to a copy of it. Every slide looks exactly as in Slides. The file is as big as the export (tens of MB with videos), so in a plain chat it may be too big to upload.
- **A1, our own player.** I read the deck myself and build the file with simple-ars' own slide player; no export needed. Most decks look the same; I'll name any slide that may look different (shapes, icons, connectors, animations, live embeds).

The usual case: the deck was made in Claude, in a chat or in Cowork, and the file is saved on the presenter's computer. Cowork with a folder is the sure path for both ways; a plain chat with a big deck may not work (see "A plain chat").

## Reading a Slides deck into DECKDIR (A1)

Use the artifact tools on the deck's artifact (its slug or link). Make a new empty DECKDIR in your working area (never inside the skill folder) with this layout:

```
DECKDIR/
  project/deck.json
  project/deck.css
  project/slides/<id>.html     one per slide
  project/ds/...               design-system files, at the paths they are served at
  assets/<blob id>             one per /_blob/<id> the deck uses
```

1. `list_files` on the deck: every served path, with its size and sha256.
2. `read_file` with `paths` (up to 32 paths, 4 MB in all per call) for `project/deck.json`, `project/deck.css`, every `project/slides/<id>.html` and every file under `project/ds/`. Each comes back as a saved file; copy it to its path in DECKDIR, byte for byte.
3. Find every `/_blob/<id>` the deck uses (in the slides, `deck.css`, `deck.json` and the `ds` files). For each one, `read_asset` with that id: small ones whole; a big one (a video) in parts, `byte_offset` 0 with `max_bytes` up to 4194304 (4 MB), then each answer's `next_byte_offset`, until an answer has none. Join the parts in order into `assets/<blob id>` and check the joined file's sha256 against the answer's `sha256`. On a mismatch read it again; never build with a damaged asset.
4. Run `python3 build_deck.py list DECKDIR`.

If an asset can't be copied (too big for this chat, refused), stop and say so: see "A plain chat".

## Matching

For each slide from the list, in this order:

1. **The notes id line.** `note_ids` in the list holds the ids named in the speaker notes by a line `simple-ars: <id>` (or the older `simple_ars 題目 <id>`). An id that is not in the question file is a mistake: say so and ask.
2. **The question text.** Compare the slide's title (`label`) and notes with the question titles; take only clear matches.
3. **Ask.** For a slide you are unsure about, ask.

Then show one table and wait for a yes:

| Slide | Slide title | Question id | Previous/Next |
|---|---|---|---|
| 1 | Welcome | title | hidden |
| 4 | Which tool do you use most? | tools-used | hidden |
| 7 | Two quick questions | lunch-choice, coffee-or-tea (several) | shown |

`hidden` takes the presenter screen's Previous and Next buttons, and their keys, off that slide (simple-ars 2.3.0 or newer; an older one shows them). Start, Stop and Clear stay, and the presenter's other screens (Presenter Remote on a phone) keep their buttons.

Value per slide in the map: a question id; `title` for the join page (QR code and session code; needs simple-ars 2.1.0); `""` for "wherever the run is now". Slides not in the map stay plain slides. Ask before mapping a slide nobody named.

## A slide with several questions (splitting a slide)

Ask first, with two choices: split it into one slide per question (recommended), or keep one slide that shows the first question, and the presenter moves on with the presenter screen's own buttons.

- **A2.** Never touch the original deck. Make a copy as a new Slides artifact named "<deck title> (simple-ars)" with the artifact tools: create it from the same Slides type, copy the deck's files and assets into it, then in the copy duplicate the slide once per question (same look, its own question text and a notes line `simple-ars: <id>`) and fix the slide order. Give the presenter the copy's link and ask them to export the copy as a web page. Match again on that export.
- **A1.** Split only in DECKDIR: copy `project/slides/<id>.html` to a new file per question, add the new ids to `order` in DECKDIR's `project/deck.json`, and change each copy's question text and notes line. The notes are the slide's last `<aside>` (build_deck.py reads them there), so the new `simple-ars: <id>` line goes in that `<aside>`. No artifact is made or changed.

## The map file

```json
{"slides": {"1": {"id": "title", "nav": "off"}, "4": {"id": "tools-used", "nav": "off"}, "7": "lunch-choice"}}
```

Slide numbers as text, values a question id, `"title"` or `""`; or `{"id": "<that value>", "nav": "off"}` to hide Previous and Next on that slide. A plain id shows them. Nothing else: never a link, an address or a key. Save it next to the output (for example `<deck name>.ars-map.json`) or in your working area.

## The CSP change (A2: ask before running)

A Slides export carries security rules (a Content-Security-Policy) that block frames and network calls. The presenter screen is a frame from the presenter's own simple-ars address, which is only known when they present, so `add_to_export.py` changes exactly two rules in the copy: `frame-src` and `connect-src` also allow `http:` and `https:`. Nothing else in the export changes, and the export itself stays as it was.

Explain it in about these words and wait for a yes: "The export blocks frames and network calls. To show the presenter screen, the copy must allow frames and calls to web addresses, because your simple-ars address is only known when you present. I change only those two rules, only in the copy. OK?" If they say no, offer A1 (which has no such rules to change).

## Accepted limits (say at hand-over)

- Enter goes to the deck, not to simple-ars: start and stop voting by clicking the presenter screen's button.
- Going back to a question slide moves the run to that question again (one move per arrival, as in the PowerPoint add-in).
- A new key is noticed only with simple-ars 2.2.3 or newer: the deck then asks for the new link once. With an older one, the presenter screen shows its own key box; paste the new link with "Link…" or L.
- A2: the file is as big as the export (60 MB with videos is possible); in a plain chat it may be too big to upload, then use A1.
- Chrome may ask to allow access to devices on the local network the first time; allow it.
- A1: slides that use features the player does not draw may look different (named at build time).
- Embedded pages (`<x-embed>`) in A1 are display only: they can't be clicked.

## Hand-over

In a few lines:

1. Start simple-ars with the question file and a key of their own: `uv run simple-ars questions/<name>.yaml --presenter-key <a key of their own>` (or set `SIMPLE_ARS_PRESENTER_KEY`). The same key every run keeps the saved link valid. Do not ask them for the key, and never write it anywhere.
2. Open the HTML file in Chrome (double-click, or drag it into Chrome). Allow the local-network prompt if Chrome shows one.
3. On the first question slide, a box asks for the presenter link: paste the presenter link simple-ars printed, then "Use this link". It is kept only in this browser, under one name for every deck made by this skill, so one paste serves every slide and every such deck. "Ask me at every presentation (don’t save the link)" keeps it for this sitting only. "Forget link" removes it.
4. Keys: arrows, Page Up/Down and the clicker move slides (in an A1 file also F full screen, B black screen, S a notes window with a timer). L on any slide opens the link box again. On a question slide the bar at the bottom right shows the address and the masked key, with Redraw (reloads the presenter screen) and "Link…" (change or forget the link).
5. If a slide says simple-ars doesn't answer, simple-ars is not running at that address: start it, or paste the new link with "Link…".
6. The accepted limits above.

Without a link the deck still works; question slides then show as they are.

## Another HTML deck

Say first: "This skill is made for Claude Slides decks. For this deck the result is not guaranteed, but I'll do my best." Then:

1. Read the deck's HTML and find how its player says which slide is showing: an address hash (`#3`, `#/3`), a class on the current slide (`present`, `active`), an event the player fires, or a function it offers.
2. Write a small adapter object for that player:
   - `getSlide()` returns the current slide, counting from 1.
   - `onSlideChange(cb)` calls `cb()` whenever the slide changes (listen to the player's event or `hashchange`; add a 250 ms check as a fallback).
   - `stageRect()` returns where the slide is drawn on the page (a DOMRect, for example `slideElement.getBoundingClientRect()`).
   - `refocus()` gives the keyboard back to the deck (focus its container or `document.body`).
3. Make a **copy** of the deck file and add before `</body>`, in this order: `ars-layer.css` in a `<style>`, the map as `<script type="application/json" id="ars-map">{"slides": {...}}</script>`, `ars-layer.js` in a `<script>`, then a `<script>` with the adapter and `window.ArsLayer.start({map, adapter, lang})` (`map` may be left out: the layer reads `#ars-map`; `lang` is the deck's language, else `<html lang>` is used). Inline both files as they are; do not edit them.
4. If the deck has its own Content-Security-Policy that blocks frames or network calls, explain and ask as in "The CSP change" before changing only `frame-src` and `connect-src` in the copy.
5. Tell them to try it with a test run of simple-ars before the talk.

## A plain chat

In a plain chat (Claude Desktop chat, claude.ai) it is not yet known whether a deck's videos can be copied into your workspace, or a file of tens of MB handed back as a download. Do not assume either. Try; if an asset can't be copied or the file can't be handed back, stop and say so in plain words, then offer:

- the same request in Cowork with a folder (recommended): both ways work there;
- A1 without the videos: `python3 build_deck.py build DECKDIR MAP --questions FILE.yaml -o OUT --no-videos`. Each video slide shows its still picture; name those slides (the script lists them).

## Unsupported features (A1)

`python3 build_deck.py list DECKDIR` marks each slide's `unsupported` features. Name every such slide at build time: it may look different from Slides, and A2 shows it exactly.

| In the list | What it is in Slides |
|---|---|
| `x-shape` | drawn shapes |
| `x-icon` | icons |
| `x-connector` | connector lines between items |
| `data-timing` | timed animations |
| `data-artifact` | a live embed of another artifact |
| `scene` | a scene embed (an `<x-embed id="scene">`) |
| `inline-styles` | an older "flat" deck without `format` in deck.json |
| `data-build-in`, `data-build-out`, `data-trigger`, `data-advance`, `data-video-after` | build animations, triggers and auto-advance |

Other `<x-embed>` pages are shown in a sandboxed frame, display only: they can't be clicked.
