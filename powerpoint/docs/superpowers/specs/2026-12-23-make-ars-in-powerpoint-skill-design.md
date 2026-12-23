# /make-ars-in-powerpoint: design

Status: 2026-12-23, a skill of its own (approach A) chosen by Samson. Built the same day; the
live slide show with a running class is still to be checked by hand (see Testing).

## What it is for

A presenter has a PowerPoint deck and a simple-ars question file. Today they add the simple-ars box to every question
slide by hand and type each question ID. The skill does that part: it saves a new copy of the deck with the boxes in
place and the IDs filled in.

- **Goals:** no typing of IDs; the original deck is never changed; a clear list to confirm before anything is written.
- **Not goals:** making or restyling slides, writing questions (`/make-ars-questions` does), installing the add-in,
  working inside PowerPoint through the Claude add-in.
- **Must never happen:** the presenter link or key in any file; a deck PowerPoint wants to repair; a lost animation,
  note or picture.

## What the trial showed (2026-12-23, PowerPoint 16.118 for Mac)

A script added two boxes to a plain deck. PowerPoint opened it without a repair, and each box started the add-in with
its own ID. The version in the box must equal `<Version>` in the add-in's manifest (decision P7). Not tried yet: a
slide show with a running class, a real deck with animations, PowerPoint on Windows.

## Approaches

| | Approach | For | Against |
|---|---|---|---|
| **A (chosen)** | A new skill in `.claude/skills/make-ars-in-powerpoint/`, with its own zip on the website | One skill per kind of deck; short instructions; installs like the other two | A third skill to list on the website; a few lines of matching code repeated |
| B | Teach `/make-ars-in-html-slides` to take a `.pptx` too | One name to remember | Its result is an HTML file with its own player and link box; two very different flows in one skill |
| C | No skill, a script for the terminal | Least work | Matching slides to questions is the part Claude is good at; most teachers don't use a terminal |

People who present from PowerPoint seldom use HTML slides, so each has a skill of its own. The first line of the
skill's description says that it takes a `.pptx` file and gives back a new copy, because it does not run inside
PowerPoint.

## How a run goes

1. Say what it makes: a new `.pptx`, which needs PowerPoint for Microsoft 365 or Office 2021 and later, with the
   simple-ars add-in on every computer that presents it (link: https://samsonchen.github.io/simple-ars/#powerpoint).
2. Get the deck and the question file. No question file: suggest `/make-ars-questions` and stop.
3. List the slides: number, title, text, notes, hidden or not, and any simple-ars box with its ID.
4. Match, in this order: an existing box, a `simple-ars: <id>` line in the notes, the slide's text against the
   question titles, then ask.
5. Show one table and wait for a yes. For each question:
   - **On a slide:** the box fills the whole slide and covers what is there. The slide's own content stays under it.
   - **On a new slide** after a given slide: an empty slide in the deck's own design, with the box filling it. This is
     what a deck without question slides needs.
   - **Left out.**
6. Write `<deck name> (simple-ars).pptx` next to the original, check it, and say where it is.
7. Hand over in a few lines: add the add-in, start simple-ars, paste the presenter link once per computer, go through
   the deck once before class.

`title` as an ID gives the join page (QR code), as in the add-in.

## The script

`add_boxes.py`, Python 3.9 or newer, standard library only (it also runs in Claude's own workspace). Claude writes only
the map file and never edits the deck's XML.

- `list DECK` prints the slides as JSON, always UTF-8.
- `build DECK MAP --questions FILE -o OUT` writes the copy.
- The map: `{"slides": {"3": "ai-dividend"}, "new": [{"after": 5, "id": "compas-95"}]}`. Numbers are those of the
  original deck.
- A slide that has a simple-ars box gets its ID (and version) corrected; never a second box.
- Each box keeps `qid` and `slide` (the slide's own ID, so it also works on Windows, where the add-in compares it), a
  shipped placeholder picture, and an alternative text with the question ID.
- Every part of the deck the script does not need to change is copied byte for byte.
- It refuses, with one plain sentence and exit code 2: a file that is not a `.pptx` (`.ppt`, `.pptm`, `.key`), a
  password-protected deck, an unknown question ID, a slide number that does not exist, an output that is the original
  or already exists.
- Before it reports success it opens its own result and checks that every part is there and every link between parts
  leads somewhere.

## Files

- `.claude/skills/make-ars-in-powerpoint/`: `SKILL.md`, `reference.md`, `add_boxes.py`, `box.png`.
- `tests/test_make_ars_in_powerpoint.py` with small decks in `tests/fixtures/`.
- `tools/pack_skill.py` packs `downloads/make-ars-in-powerpoint.zip`; both website pages get a short section.
- A test in `powerpoint/tests/` checks that the script's version number equals the manifest's.
- Decisions: P8 in `powerpoint/docs/decisions.md`, and a core decision for the skill, as Q70 was.

## Testing

- **Automatic:** listing, matching data, boxes on existing and new slides, correcting a box, every refusal, untouched
  parts identical, Chinese text on a cp1252 system, the packed zip.
- **By hand on the Mac:** a real deck with animations, notes and pictures opens without a repair; a slide show with a
  running class shows the right question on each slide, forward and back.
- **Not possible now:** PowerPoint on Windows. The website says "tested on a Mac" until someone can.

Samson asked for the build before the live slide show was checked, so that check is still open.

## My calls, to correct if wrong

- The box fills the whole slide. It is the easiest to read from the back of a room, and is what `/make-ars-in-html-slides`
  does. A smaller box can still be made by resizing it in PowerPoint.
- New slides are part of the first version, because many decks have no question slides yet.
- A slide with several questions gets the first one; the others go on new slides after it.
