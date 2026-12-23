# /make-ars-in-html-slides: the presenter screen inside a Claude Slides deck (design)

Date: 2026-12-21. Status: approved by Samson (2026-12-21).

## 1. Intent

Presenters who build their talk as a **Claude Slides** deck can't use the PowerPoint add-in, and a Slides artifact can't show the presenter screen: an artifact page blocks frames to `localhost` and `trycloudflare`, and a Slides slide only allows its own small sandboxed `<x-embed>`. This skill turns a Slides deck into **one local HTML file** that shows the simple-ars presenter screen on the question slides, so the presenter runs the whole talk from one browser tab. It behaves like the PowerPoint add-in, as tested on the Loom deck (2026-12-19/21).

It is a skill (`.claude/skills/make-ars-in-html-slides/`), next to `/make-ars-questions`, packed into its own zip for the website. It is not a sub-project: the add-in's folder is for the add-in only.

Why a skill with shipped code and not instructions only: two runs of the same request on the Loom deck produced two different players. The skill ships tested code; Claude only writes each deck's slide-to-question map and runs a script.

## 2. Goals, non-goals, anti-goals

Goals:
- A Claude Slides deck plus a question file become one HTML file that presents the deck and shows the presenter screen on the question slides.
- The same simple-ars behavior every time, tested in this repo (§6).
- The presenter is told at the start that the result can't be an artifact, and chooses a working folder or a download.
- Two ways to build, offered by the skill (§4): A2 (add simple-ars to Slides' own web-page export) and A1 (our own player built from the deck's files).

Non-goals:
- PowerPoint files: the skill says so and points to simple-ars for PowerPoint (`https://samsonchen.github.io/simple-ars/#powerpoint`).
- Other HTML decks are not supported. If the presenter insists, the skill says the result is not guaranteed and does its best (§4.4); it does not refuse.
- No core change. The core embed contract (`/present?key=&q=`, `q=title`, `goto`) is used as it is (decisions.md Q66, docs/for-ai-agents.md).
- No guessing of question ids from slide text without the question file.

Anti-goals (a failure even if it works):
- The presenter link or key ends up in the HTML file, in a map file, in the deck, or in anything Claude saves or uploads.
- A deck that looks different from the presenter's Slides deck without the skill saying so.
- The presenter can't find how to change the link after simple-ars restarts with a new key (the Loom bug).
- The original deck or the original export is changed.

## 3. Constraints

- English or Traditional Chinese (Taiwan) only, in the skill's text, its messages to the presenter and the shipped UI strings. The skill talks in the presenter's language; the shipped layer's strings come in both languages and follow the deck's `lang` (else the browser's language).
- Say "audience", never "guest" or "student".
- Pasted text is only ever written with `textContent`, never `innerHTML`.
- No CDNs added by us. (A Slides export may itself load Google Fonts; that is the deck's own choice and stays as it is.)
- Needs a core with simple-ars embed: core 2.0.0 or newer (`q=title` needs 2.1.0). The skill says this once.
- Runs where skills run: Claude Desktop chat, claude.ai, Cowork (from the zip) and Claude Code (from the repo). Code execution must be on, as for `/make-ars-questions`.

## 4. How it works

### 4.1 The skill's conversation (SKILL.md)

1. **What it makes, and where it goes.** First message: the result is one HTML file to open in Chrome, not an artifact, because an artifact can't show the presenter screen. Ask: a working folder (Cowork or Claude Code: the file is saved there) or a download (chat).
2. **The question file.** Required. If there is none, suggest `/make-ars-questions` first and stop. Read its item ids, types and titles.
3. **The deck.** A Claude Slides deck (a link or the open deck). A `.pptx`: say it can't, point to the add-in. Another HTML deck: §4.4.
4. **Which way: A2 or A1.** Explain both in two lines each and recommend one:
   - A2 (recommended when there is a working folder, or the export is small enough to upload): the presenter exports the deck as a web page; every slide looks exactly as in Slides.
   - A1 (recommended in a plain chat when the export is too big to upload, or the presenter can't export): Claude builds the file from the deck itself with our own player; most decks look the same, and the skill names any slide that may look different (§4.3).
   - The usual case (Samson, 2026-12-21): the deck was made in Claude, in a chat or in Cowork, and the result is saved on the presenter's computer. Cowork with a folder is the sure path for both ways. A plain chat is not yet tested with big decks (§4.6).
5. **Match slides to questions.** In this order: an id line in the slide's speaker notes (`simple-ars: <id>`; the older `simple_ars 題目 <id>` is also read), then the slide's question text against the file's titles, then ask. Show the presenter one table (slide number, slide title, question id) and wait for a yes. A slide may also get `title` (the join page) or no id (wherever the run is now). Ids must exist in the question file, `title` excepted.
6. **A slide with several questions.** Offer to split it into one slide per question, and ask first. The other choice: show the first question there and move on with the presenter screen's own buttons. Never edit the original deck. Where the split happens (my call): for A2, Claude makes a copy of the deck as a new Slides artifact with the artifact tools, named "<deck title> (simple-ars)", splits the slide there, and the presenter exports that copy; for A1, Claude splits it only in its build folder, and no artifact is made or changed.
7. **Build** (§4.2 or §4.3) and say where the file is.
8. **Hand over** in a few lines: how to start simple-ars (`--presenter-key` keeps one key across runs so the saved link stays valid), open the file in Chrome, paste the presenter link once, the L key and "Link…" for a new link, and the accepted limits (§5).

### 4.2 A2: add simple-ars to Slides' web-page export

The presenter uses Share › Export › Web page on the deck (or its split copy) and gives Claude the file (in the working folder, or uploaded). Claude runs the shipped `add_to_export.py EXPORT MAP -o OUT` and never edits the export by hand.

What the export looks like (checked on the Loom export, 2026-12-21):
- `<section class="deck-slide" id="N">` per slide, `N` counting from 1, with `data-label` (the slide title) and `data-speaker-notes`.
- Slides' own player moves between slides and writes `#N` into the address with `history.replaceState` on every move; it also listens to `hashchange`.
- A `<meta http-equiv="Content-Security-Policy">` that blocks frames (`frame-src about:`) and network calls (`connect-src 'none'`).

`add_to_export.py`:
- Refuses with a plain message if the markers above are missing ("this doesn't look like a Slides web-page export, or Slides changed its export"), so a changed export is caught instead of half-working.
- Changes only the CSP's `frame-src` and `connect-src` to also allow `http:` and `https:` (the presenter's address is only known at presenting time). The skill explains this change and asks before running the script.
- Adds before `</body>`: the slide map as JSON (`{"7": "skill-ai-does-better", …}`, slide numbers to ids; never a link or key), the shipped layer's CSS and JS inline, and a small A2 adapter: the current slide comes from `#N` (wrapping `history.replaceState`, plus `hashchange`, plus a 250 ms check as a fallback).
- Writes a new file next to the export (`<name> (simple-ars).html`); the export is not changed.
- Can also list the export's slides (number, label, notes) as JSON, so Claude matches slides without reading a 60 MB file.

### 4.3 A1: our own player from the deck's files

Claude reads the deck with the artifact tools (`project/deck.json`, `project/deck.css`, `project/slides/<id>.html`, assets with `read_asset`, design-system files under `project/ds/`) into a folder, then runs the shipped `build_deck.py DECKDIR MAP -o OUT`. It packs pictures and fonts as data URIs and videos as base64 turned into blob URLs at load, as in the Loom copy.

The shipped player: 1920×1080 stage scaled to the window (other `size` values from `deck.json`), slide order from `order`, skipped (`hidden`) slides left out, fragments as clicker steps (reveal.js words, as the Slides type defines them), click-to-play videos, `data-transition` fade, keys (→/Page Down/Space next, ←/Page Up back, F full screen, B black, S notes window with a timer), `#N` in the address. Small `<x-embed>` pages run in a sandboxed frame.

Slides features the player does not draw (at least `<x-shape>`, `<x-icon>`, `<x-connector>`, `data-timing` animations, `data-artifact` live embeds, code frames, inline "flat" slides without `format`): `build_deck.py` lists every slide that uses one, and the skill tells the presenter those slides may look different and suggests A2. The exact list is the builder's, checked against the Slides type's `format.md`.

### 4.4 Another HTML deck

The skill says the result is not guaranteed, then fits the same shipped layer into that deck: it finds how the deck's player says which slide is showing (an address hash, a class on the current slide, an event) and writes a small adapter for it. Nothing about this path is tested here.

### 4.5 The simple-ars layer (shared by A1, A2 and §4.4)

`ars-layer.js` and `ars-layer.css`, the same behavior Samson approved in the second Loom copy. That copy is the reference for how this part looks and behaves (Samson, 2026-12-21: "just use how I see in that HTML"): its paste box ("simple-ars presenter link", "Use this link", "Forget link", "Not now"), corner bar and keys help. The layer has no question or voting code: the presenter screen always comes from the running simple-ars in a frame.

- **The link is never in the file.** A paste box asks for the presenter link when none is saved. One paste serves every slide. The link (address and key) is kept only in this browser's `localStorage`, under one name for every deck made by this skill (one paste per run, not per deck). An "Ask me at every presentation" box keeps it for this sitting only.
- **A pasted link is taken apart** into address, key and `q` (ignored). The key is shown masked. A link without a key asks for the key.
- **On a question slide** the presenter screen fills the slide in an iframe: `<address>/present?key=<key>&q=<id>`, loaded on arrival, removed on leaving, so each arrival moves the run once. Without a link the slide shows as it is, so the deck works without simple-ars.
- **Changing the link is always easy to find.**
  - A corner bar at the bottom right on question slides: the address, the masked key, Redraw, and "Link…". It is always visible at a faint level and never hidden as idle (the deck can't see mouse moves over the frame).
  - L on any slide opens the paste box; L is listed in the notes window or keys help.
  - When the address doesn't answer (a no-cors request, 4 s), the slide shows a short message in the middle: "simple-ars doesn't answer. To change the link, use “Link…” at the bottom right." No button in it.
  - The deck can't tell a wrong key (the address still answers), so the "Link…" tooltip says: "Change or forget the presenter link. If the presenter screen asks for a key, simple-ars was restarted with a new key: paste the new link here."
- **The keyboard stays with the deck.** After a click inside the presenter screen, focus returns to the deck, so arrows and the clicker move slides, not questions.
- An adapter interface so A1, A2 and §4.4 plug in the same way: `getSlide() -> number`, `onSlideChange(callback)`, `stageRect() -> where the slide is drawn`, `refocus()`.

### 4.6 A plain chat (my call)

Whether a plain chat can copy a deck's videos into Claude's workspace, and hand back a file of tens of MB as a download, is not tested yet. The skill does not assume it: it tries, and if an asset can't be copied or the file can't be handed back, it stops and says so in plain words. It then offers two things: open the same request in Cowork with a folder, or build without the videos, with each video slide showing its still picture and the skill naming those slides. The builder tests both in a real chat and writes the result into the manual's limits.

## 5. Accepted limits (said at hand-over)

- Enter goes to the deck, not to simple-ars: start and stop voting by clicking the presenter screen's button.
- Going back to a question slide moves the run to that question again (one move per arrival, as in the add-in).
- A wrong saved key is not detected; the presenter screen's own key box is the sign.
- A2 file size is the export's size (60 MB with the Loom videos); in a plain chat it may be too big to upload, then use A1.
- Chrome may ask to allow access to devices on the local network the first time; allow it.

## 6. Tests

- `tests/test_make_ars_in_html_slides.py` (pytest, core tests): `add_to_export.py` on a small fixture export (markers found, CSP changed only in `frame-src`/`connect-src`, map and layer added, refusal on a non-export, original unchanged, no `key` anywhere in the output); `build_deck.py` on a small fixture deck folder (slides in order, hidden left out, fragments, assets inlined, unsupported features listed).
- `tools/slides_skill_check.py` (Playwright, like `tools/embed_check.py`): a real simple-ars run (`--no-tunnel --presenter-key`), both fixture outputs in Chrome: paste, frame per arrival with the right `q`, unload on leave, keys after a click in the frame, Redraw, L, the no-answer message, a restart with a new key then "Link…", localStorage only.
- Fixtures (my call): the builder makes a small sample deck in Claude Slides with the artifact tools (a cover, a question slide with an id line in its notes, a slide with two questions, a slide with a shape and a fragment), with basic fonts only so nothing loads from the network; matched to `questions/sample.yaml`. Its deck files are read with the artifact tools. Samson exports it as a web page (one manual step); the A2 tests wait for that file, so the plan builds the layer and A1 first. No hand-made imitation of an export: the tests must catch a real change in Slides' export.

## 7. Changes to /make-ars-questions

- When it drafts questions from slides or a deck, it ends by listing one notes line per question slide, `simple-ars: <id>`, for the presenter to paste into that slide's speaker notes.
- At the end, one line: presenting from a Claude Slides deck? `/make-ars-in-html-slides` puts the presenter screen into it.
- `rules.md` unchanged. Same commit as the new skill or just after (memory: skill follows question types does not apply; this is a flow change).

## 8. Packing, docs and records

- `tools/pack_skill.py` packs both skills: `site/downloads/make-ars-in-html-slides.zip` (SKILL.md, reference files, the shipped scripts and layer). `pages.yml` runs it as now.
- Website (English and `zh-tw/`): a section "Present from a Claude Slides deck" right after "Make your questions with Claude": what it does, the zip link, install steps as for `/make-ars-questions`, and the two ways in one line each. Brief, in the site's style.
- User manuals (`docs/user-manual.md`, `docs/user-manual.zh-TW.md`): a section with the same steps and the limits of §5.
- `docs/decisions.md`: the next free number, most likely Q70 (this skill; A2 and A1; the export's CSP change; no core change). CLAUDE.md status line. `CHANGELOG.md` Unreleased line.
- `docs/todo.md`: Muse items if any; Windows: test the output in Chrome and Edge on Windows.

## 8b. Sample HTML (Samson, 2026-12-21)

A ready-made sample deck with simple-ars built in, made with A1 from the small test deck and matched to `questions/sample.yaml`, so people can try it before using the skill: in the skill's `examples/` folder (so it is in the zip) and linked from the website section. Built with A1 so it holds only our own code. No sub-project folder: the skill stays in `.claude/skills/make-ars-in-html-slides/` (Samson, 2026-12-21).

## 9. Approaches considered

- **A. Ship tested code; Claude writes only the map (chosen).** Same behavior every time, testable here.
- B. Instructions only; Claude writes the player and the layer each time. Rejected: two Loom runs gave two different programs, and the hidden "Link…" bug could come back.
- C. Ship only the layer; Claude writes the player each time. Rejected: the player is most of the work and would still differ.

Within A, two ways to draw the slides, both offered by the skill (Samson, 2026-12-21):
- **A2: add the layer to Slides' own web-page export.** Every slide looks as in Slides and our code is small; costs one manual export, a large file to hand over, and a dependency on the export's markers (caught by the script and the tests).
- **A1: our own player from the deck's files.** No manual step and works in a plain chat; costs a player to keep up with Slides, and some Slides features are not drawn (listed per deck).

## 10. Left to the builder

- File names inside the skill folder, apart from SKILL.md and the scripts named here.
- The exact unsupported-feature list for A1, from the Slides type's `format.md`.
- The layer's look (sizes, colors) within §4.5: readable on a projector, faint but visible.
- How the A1 player handles `size` other than 16:9 and design-system fonts.
