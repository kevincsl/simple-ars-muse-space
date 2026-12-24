---
name: make-ars-in-html-slides
description: Put the simple-ars presenter screen into a Claude Slides deck, as one HTML file to present from Chrome. Use for requests like "add my simple-ars questions to my Claude Slides deck".
---

# Add simple-ars to a Claude Slides deck

simple-ars is an audience response system: the presenter runs it on a laptop, the audience answers on their phones, and the presenter screen (`<address>/present?key=…&q=<question id>`) shows the question and the results. This skill turns the presenter's **Claude Slides** deck plus their simple-ars question file into **one local HTML file**: the deck, with the presenter screen filling each question slide. The presenter runs the whole talk from one Chrome tab.

You never write the player or the simple-ars part yourself. The skill folder ships tested code (`add_to_export.py` with `export-adapter.js`, `build_deck.py`, `deckmap.py`, `ars-layer.js`/`.css`, `player.js`/`.css`); you write only the slide map and run a script. Read `reference.md` (next to this file) for the details each step points to.

It needs simple-ars 2.0.0 or newer (the join page on a slide, `title`, needs 2.1.0; hiding Previous and Next needs 2.3.0). Say this once, when it matters.

## Ground rules

- Talk in the presenter's language from your first message (English or Traditional Chinese, Taiwan; never Simplified Chinese). Ask **one thing per message**. When you offer choices, put the recommended one first, marked "(recommended)", plus "or tell me in your own words".
- **The presenter link and key never go into any file**: not the HTML, not the map, not the deck, not a note, not anything you save or upload. If the presenter pastes their link into the chat, do not repeat it and do not use it; tell them to paste it into the deck's own paste box when they open the file.
- **Never change the original deck or the original export.** Outputs are new files; a split deck is a new copy.
- Never edit an export or a built file by hand; only the scripts write them.
- Code execution must be on, as for `/make-ars-questions`. The scripts use only the Python standard library.

## Try the sample first

If the presenter wants to see the result before building their own, point them to `examples/simple-ars-sample-deck.html` in this skill folder. It works with `questions/sample.yaml` from the simple-ars folder: `uv run simple-ars questions/sample.yaml --no-tunnel --presenter-key <a key of their own>`, open the sample in Chrome, paste the presenter link.

## The conversation

### 1. What it makes, and where it goes

First message: the result is one HTML file to open in Chrome. It is not an artifact and can't be one, because an artifact page can't show the presenter screen (it blocks frames to the presenter's own address). Then ask where the file should go:

- **A working folder** (Cowork with a folder, Claude Code): the file is saved there. (recommended when available)
- **A download** (a plain chat in Claude Desktop or claude.ai).

### 2. The question file

Required. Ask for it (a path in the folder, or an upload). If there is none, suggest `/make-ars-questions` first and stop here. Read its item ids, types and titles.

### 3. The deck

- **A Claude Slides deck** (a link to the artifact, or the deck open in this conversation): go on.
- **A PowerPoint file** (`.pptx`): use `/make-ars-in-powerpoint`, which puts the questions into a copy of the `.pptx` (get it at https://samsonchen.github.io/simple-ars/#powerpoint), and stop. If the deck was made in Claude Slides, they can also export it as a web page and stay here.
- **A PDF**: it can't show a live screen. Ask for the deck it was made from.
- **Another HTML deck** (reveal.js, an exported page from another tool, a hand-made deck): see "Another HTML deck" below.

### 4. Which way: A2 or A1

Explain both in two lines each (the wording is in reference.md, "The two ways") and recommend one:

- **A2, add simple-ars to Slides' own web-page export.** Recommended when there is a working folder, or the export is small enough to upload.
- **A1, our own player built from the deck's files.** Recommended in a plain chat when the export is too big to upload, or when the presenter can't export.

Cowork with a folder is the sure path for both ways.

For A2, ask the presenter to export the deck with Share › Export › Web page and give you the file (in the working folder, or uploaded) before you run `add_to_export.py list`.

### 5. Match slides to questions

List the slides first: A2 with `python3 add_to_export.py list EXPORT`, A1 with `python3 build_deck.py list DECKDIR` after reading the deck into DECKDIR (reference.md, "Reading a Slides deck into DECKDIR"). Never read a big export whole; the list is enough.

Match in this order (reference.md, "Matching"): an id line in the slide's speaker notes (`simple-ars: <id>`, or the older `simple_ars 題目 <id>`), then the slide's question text against the question titles, then ask. Show the presenter **one table** (slide number, slide title, question id) and wait for a yes. A slide may also get `title` (the join page) or nothing (the presenter screen shows wherever the run is now). Every id must be in the question file, `title` excepted; info pages and scoreboards have ids too.

The table also has a column **Previous/Next**: `hidden` or `shown`. Hidden, the presenter screen on that slide has no Previous and Next buttons and stays on its question; the slides' own keys still move the slides. Suggest `hidden` for every slide with one item, and `shown` where one slide goes through several questions or shows wherever the run is. Say in one line what the column means; they can change any row.

### 6. A slide with several questions

Offer to split it into one slide per question, and ask first. The other choice: the slide shows the first question, and the presenter moves on with the presenter screen's own buttons (so they stay `shown` there). Never edit the original deck. For A2 the split is made in a new Slides artifact named "<deck title> (simple-ars)", which the presenter then exports; for A1 only in the build folder (reference.md, "Splitting a slide").

### 7. Build

Write the map file (reference.md, "The map file"): slide numbers to question ids, and `"nav": "off"` where Previous and Next are hidden; nothing else.

- **A2.** Before running, explain the one change the script makes to the export's security rules and ask for a yes (reference.md, "The CSP change"). Then run `python3 add_to_export.py build EXPORT MAP --questions FILE.yaml -o OUT`, with OUT a new file next to the export, `<export name> (simple-ars).html`.
- **A1.** Run `python3 build_deck.py build DECKDIR MAP --questions FILE.yaml -o OUT`. Then name every slide the list marked `unsupported`: it may look different from Slides; suggest A2 for it if that matters to them.

Run the scripts from this skill folder (or give their full path). Exit 2 means the script printed one plain sentence: pass it on in the presenter's words and fix what it names (reference.md, "When a script refuses"). Then say where the file is (the folder path, or the download).

### 8. Hand over

A few lines, in the presenter's language (reference.md, "Hand-over" has the full list):

1. Start simple-ars with `--presenter-key <a key of their own>`, so the key stays the same between runs and the saved link stays valid.
2. Open the file in Chrome. If Chrome asks to allow access to devices on the local network, allow it.
3. On the first question slide, paste the presenter link (the one simple-ars prints) into the box, once. It is kept only in this browser, for every deck made by this skill; "Ask me at every presentation" keeps it for this sitting only.
4. A new link (simple-ars restarted with another key): L on any slide, or "Link…" at the bottom right of a question slide. Redraw reloads the presenter screen.
5. The accepted limits (reference.md, "Accepted limits").

## Another HTML deck

Say plainly that this skill is made for Claude Slides decks and the result is **not guaranteed**, then do your best: find how that deck's player says which slide is showing, write a small adapter for it, and add the shipped layer to a **copy** of the deck (reference.md, "Another HTML deck"). Do not refuse.

## A plain chat

Copying a deck's videos into your workspace, and handing back a file of tens of MB, may not work in a plain chat. Try; if an asset can't be copied or the file can't be handed back, stop and say so in plain words, and offer two things (reference.md, "A plain chat"):

- open the same request in Cowork with a folder (recommended), or
- build without the videos (`--no-videos`): each video slide shows its still picture, and you name those slides.
