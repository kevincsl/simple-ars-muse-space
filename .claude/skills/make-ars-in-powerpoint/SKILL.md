---
name: make-ars-in-powerpoint
description: Put simple-ars questions into a PowerPoint deck. Takes a .pptx file and gives back a new copy with the simple-ars boxes in place. Use for requests like "add my simple-ars questions to my PowerPoint".
---

# Add simple-ars to a PowerPoint deck

simple-ars is an audience response system: the presenter runs it on a laptop, the audience answers on their phones, and the presenter screen shows the question and the results. simple-ars for PowerPoint is an add-in that shows the presenter screen in a box on a slide; each box keeps one question id. This skill takes the presenter's `.pptx` and their simple-ars question file, and saves **a new copy of the deck with a box for every question**, the ids filled in. The presenter then runs the whole talk from PowerPoint.

You never write or change the deck's inside yourself. The skill folder ships a tested script, `add_boxes.py` (Python 3.9 or newer, standard library only); you write only the map and run it. `reference.md` (next to this file) has the details each step points to.

## Ground rules

- Talk in the presenter's language from your first message (English or Traditional Chinese, Taiwan; never Simplified Chinese). Ask **one thing per message**. When you offer choices, put the recommended one first, marked "(recommended)", plus "or tell me in your own words".
- **The presenter link and key never go into any file**: not the deck, not the map, not a note. If the presenter pastes their link into the chat, do not repeat it and do not use it; tell them to paste it into the box in the slide show.
- **Never change the original deck.** The result is a new file.
- Only the script writes the deck. Do not open and save the deck, or the result, with another library or tool: it may drop the boxes or the animations.
- Do not restyle, reorder or rewrite slides. If they also want that, it is a separate job: do it first, then run this skill on the finished deck.

## The conversation

### 1. What it makes

First message, in two or three lines: the result is a new `.pptx`; every computer that presents it needs PowerPoint for Microsoft 365, or Office 2021 or newer, on Windows or a Mac, with the simple-ars add-in (free, added once: https://samsonchen.github.io/simple-ars/#powerpoint). PowerPoint on the web, a phone or a tablet, Keynote and Google Slides do not show the live screen.

### 2. The deck

Ask for the `.pptx` (a path in the folder, or an upload).

- **A Claude Slides deck:** they can export it as PowerPoint and use that file here, or export it as a web page (HTML) and use `/make-ars-in-html-slides`, which needs only Chrome. Ask which program they will present from.
- **A PDF:** it can't show a live screen. Ask for the deck it was made from.
- **`.ppt`, `.pptm`, `.key`, a template or a slide show file:** ask them to save it as a normal `.pptx` first.

### 3. The question file

Required. Ask for it (a path in the folder, or an upload). If there is none, suggest `/make-ars-questions` first and stop here. Read its item ids, types and titles.

### 4. Match slides to questions

Run `python3 add_boxes.py list DECK`. Match in this order (reference.md, "Matching"): a simple-ars box that is already on the slide, a `simple-ars: <id>` line in the notes, the slide's text against the question titles, then ask.

Each question goes to one of these places:

- **On a slide that is there.** The box fills the whole slide and covers what is on it; the slide's own content stays underneath. Right for a slide that only shows the question.
- **On a new slide** after a slide you name. The new slide is empty and uses the deck's own design. Right for a deck without question slides, and for a slide whose content the audience should also see.
- **Left out.**

A slide with several questions gets the first one; the others go on new slides after it. Offer `title` (the join page with the QR code) on a new slide near the front.

The table also says for each slide whether the presenter screen's **Previous/Next** buttons are `hidden` or `shown`. Hidden, the box stays on its question; PowerPoint's own keys still move the slides (needs simple-ars 2.3.0 or newer). Suggest `hidden` for every box, and `shown` only where the presenter wants to go through several questions on one slide. Say in one line what it means; they can change any row.

Show **one table** and wait for a yes (reference.md, "The table"). Never build before the yes.

### 5. Build

Write the map (reference.md, "The map file"), then run:

`python3 add_boxes.py build DECK MAP --questions FILE.yaml -o OUT`

OUT is `<deck name> (simple-ars).pptx` next to the original, or in your working area when the presenter gets a download. Run the script from this skill folder, or give its full path. Exit 2 means the script printed one plain sentence and saved nothing: pass it on in the presenter's words and fix what it names (reference.md, "When the script refuses"). The script opens its own result and checks it before it says "Wrote".

Say where the file is, and which slides have which question, using the numbers the script printed: new slides move the later ones.

### 6. Hand over

A few lines, in the presenter's language (reference.md, "Hand-over"): add the add-in, start simple-ars, play the slide show and paste the presenter link once, and go through the whole deck once before the talk.
