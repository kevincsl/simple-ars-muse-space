# /make-ars-in-powerpoint: reference

Details for the steps in SKILL.md. Everything you say to the presenter is in their language; the wording below is English and is a guide, not a script.

## The script

| Command | What it does |
|---|---|
| `python3 add_boxes.py list DECK [-o FILE.json]` | The slides as JSON rows `{n, title, text, notes, note_ids, hidden, box, nav}`. `n` is the slide's number in PowerPoint; hidden slides count. `box` is the question id of the simple-ars box on the slide, `""` for a box without an id, `null` for no box. `nav` is `"off"` when that box hides Previous and Next, `"on"` when it shows them, `null` for no box. To keep the list in a file, use `-o`, never `>`: Windows PowerShell garbles Chinese that way. |
| `python3 add_boxes.py build DECK MAP --questions FILE.yaml -o OUT` | Writes OUT, a copy of the deck with the boxes. Prints the slides of the new deck that have a box, `[{n, box, nav}]`, with their new numbers. |

On Windows without a `python3` command, use `py` or `python`.

`box.png`, next to the script, is the picture a box shows until the add-in has started, and in programs that have no add-ins.

## Matching

For each slide of the list, in this order:

1. **A box that is there** (`box`). Keep its id when the question file has it. An id the file does not have is a mistake: say so and ask.
2. **The notes line** (`note_ids`): a line `simple-ars: <id>` in the speaker notes. Several ids: the first goes on the slide, the others on new slides after it.
3. **The text.** Compare the slide's title and text with the question titles and options; take only clear matches.
4. **Ask** about the slides you are unsure about, and about questions that match no slide: a new slide (say after which one), or left out.

Do not put a box on a hidden slide unless they ask for it. Info pages (`type: page`) and scoreboards have ids too and can get a slide of their own.

## The table

One row per question, in the order of the deck:

| Question | Where | What happens | Previous/Next |
|---|---|---|---|
| title (join page) | new slide after slide 1 | new | hidden |
| Which tool do you use most? (`tools-used`) | slide 4, "Which tool do you use most?" | the box covers the slide | hidden |
| Lunch? (`lunch-choice`) | slide 7, "Two quick questions" | the box covers the slide | hidden |
| Coffee or tea? (`coffee-or-tea`) | new slide after slide 7 | new | hidden |
| Any questions? (`q-and-a`) | | left out | |

`hidden` takes the presenter screen's Previous and Next buttons, and their keys, off that slide (simple-ars 2.3.0 or newer; an older one shows them). Start, Stop and Clear stay, and the presenter's other screens (Presenter Remote on a phone) keep their buttons. For a box that is already in the deck, show its present setting and change it only if they say so.

Below it, name any slide whose picture, chart or text would be covered and is not only the question, and suggest a new slide for that question.

## The map file

```json
{"slides": {"4": {"id": "tools-used", "nav": "off"}, "7": {"id": "lunch-choice", "nav": "off"}},
 "new": [{"after": 1, "id": "title", "nav": "off"}, {"after": 7, "id": "coffee-or-tea", "nav": "off"}]}
```

- All numbers are the **original** deck's, also when new slides are added before them.
- `slides`: slide number (as text) to question id. A slide that has a simple-ars box gets its id corrected, never a second box.
- `new`: `after` is a slide number, `0` for the front. Several with the same `after` come in the order of the list.
- `nav`: `"off"` hides Previous and Next, `"on"` shows them. Without it (or with a plain id, `"4": "tools-used"`) a new box shows them, and a box that is already there keeps its setting.
- `title` is the join page. Nothing else goes in: never a link, an address or a key.

Save it in your working area.

## When the script refuses

Exit 2 comes with one plain sentence, and nothing is saved. Never work around it by changing the deck with another tool.

- **Not a normal `.pptx`** (macros, a slide show file, a template, a password, an old `.ppt`, "Strict Open XML"): ask the presenter to save it in PowerPoint as a normal `.pptx` without a password.
- **The output exists:** choose another name. Ask before replacing a file they made earlier; the presenter may have worked on it.
- **A map error** names the slide or the id: fix the map and run again.
- **More than one simple-ars box on a slide:** ask them to delete the extra ones in PowerPoint.
- **Damaged, or can't be read:** ask them to open the deck in PowerPoint, save it under a new name and send that file.

## Hand-over

1. **Add the add-in** on every computer that presents the deck, once: https://samsonchen.github.io/simple-ars/#powerpoint . Without it, PowerPoint does not show the live screen.
2. **Start simple-ars** with this question file: Start class in the console, or `uv run simple-ars questions/<name>.yaml`. With a presenter key of their own (`--presenter-key <a key of their own>`) and a fixed address, the pasted link stays valid. Do not ask them for the key, and never write it anywhere.
3. **Play the slide show from a question slide.** A box asks for the presenter link: paste the one simple-ars shows. Every simple-ars slide on that computer uses it. If a box asks for the key, the whole link can go there too. With a Quick Tunnel the address is new every time, so paste the new link for each talk.
4. **Go through the whole deck once** before the talk, with simple-ars running. Save the deck in PowerPoint before sharing it: it holds only question ids, never the link.
5. Going to the slide of another question stops an open vote and moves simple-ars to that question.

If PowerPoint says "This add-in is no longer available", the add-in on that computer is missing or not the current one: add it again from the page above.

If a slide's id is wrong or a question is added later, change the id in the box in PowerPoint, or run this skill again on the original deck.
