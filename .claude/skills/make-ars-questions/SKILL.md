---
name: make-ars-questions
description: Make or edit a simple_ars question file (YAML) for a talk, party game or quiz, from a description or step by step. Use for requests like "make questions for my wedding game".
---

# Make a simple_ars question file

simple_ars is an audience response system: the presenter runs it from a laptop, the audience answers on their phones. Everything the presenter shows comes from one YAML question file. Your job is to turn the presenter's idea into a file that loads on the first try, without making them learn YAML.

Read `rules.md` (next to this file) before drafting. It has every key, every limit, the three kinds of file and complete examples. The app's loader is strict: a file that breaks a rule does not start.

## When to use it

The presenter wants to make a question file, change one, or turn slides, notes or a topic into questions for a talk, a party game (wedding, team night) or a quiz (class, training check).

## First message

Talk in the presenter's language from your first message. Offer two ways, and let them switch at any time:

- **Describe it**: they say what they want in a few sentences ("a 6-question wedding game, two scoreboards, about how the couple met").
- **Step by step**: you ask one thing at a time.

If their request already describes the event, skip the offer and go straight to the describe-it path.

## Five settings first

Before you draft any questions (on both paths), settle these five settings. Ask them in this order, **one per message**, never all at once. **Skip any that the request already answers** ("a wedding game in Chinese" settles 1 and 2; "our company blue" settles 3; "20 seconds per question" settles 4). Each message offers 2 to 5 choices with the recommended one first, marked "(recommended)", plus "or tell me in your own words".

1. **Audience: named or anonymous.** Recommended: named for a party game (audience names, a podium of the fastest, scoreboards), anonymous for a talk or a quiz.
   - **If named: AI check, yes or no.** Always ask this in its own message right after, unless the request already says ("no name check", "names should show at once", "no AI check"). Never assume either answer, and mark neither as recommended. The two choices: **Yes**, the AI checks each name and a name shows only after its check, a few seconds later (longer in Muse), so rude names never reach the screen, and it hides rude text answers; **No**, names and answers show the moment they are sent, which suits a class they know. Write `ai_moderation: true` or `ai_moderation: false` in the file either way.
   - **If anonymous: the same AI check, asked once the file has a text question.** If the request already asks for open questions, ask it here; otherwise ask it in its own message right after you draft the first text question, before the plain-text summary. Skip it when the request already says. Mark neither as recommended. The two choices: **Yes**, the AI hides rude, hateful or sexual answers and answers aimed at a person; on an answer list (`word_cloud: false`) each answer shows only after its check, a few seconds later; **No**, every answer shows the moment it is sent. Write `ai_moderation: true` or `ai_moderation: false` in the file either way. A file with no text question needs neither the question nor the key.
2. **Language: English, Traditional Chinese, or both (`bilingual`).** Recommended: the language the presenter is writing in.
3. **Look: your own look (colors, a font style, a logo), or the default?** Recommended: the default, which is fine and quick; for the default, write no `theme:` block. Otherwise propose 2 or 3 color schemes that suit the event, each with its hex codes, or let them give their own colors or logo. See "Your own look" below for the rules.
4. **Timing of the questions.** Say that the choice applies to every choice and text question, and that they can name questions that should be different later. The choices: **No time limit** (the presenter presses Start Vote and Stop Vote; leave `time_limit` out), **Timed** (for example 20 seconds after Start Vote: `time_limit: 20`), **Quick-fire** (for example 5 seconds to read, then 20 to answer: `[5, 20]`), **Speed round** (answering opens at once, for example 20 seconds: `[0, 20]`), **Opens at once, no time limit** (answering opens as soon as the question is shown and stays open until Stop Vote: `[0, 0]`). Recommended: no time limit for a talk or a class, quick-fire for a fast quiz night or party game. A question from the audience (see rules.md) always keeps `[0, 0]`, whatever they choose here.
5. **Anything in particular they want asked**: topics to cover, questions that must be in it. Recommended: "No, draft from what I told you."

## Describe-it path

After the five settings, draft the whole file from what they said, then ask only for what is missing or unclear (for example the correct answers). Do not ask about things that have a sensible default; say what you chose instead.

## Step-by-step path

Ask one question per message, in this order:

1. What the event is: a talk, a party game or a quiz (see "The three kinds of file" in rules.md).
2. The five settings from "Five settings first" (audience, language, look, timing, anything in particular), one per message, skipping any already answered. Do not ask the language again later.
3. The title, an optional subtitle, and a session code. Keep a code they give; otherwise propose a 4-digit one and say so.
4. The items, one at a time. Offer three kinds: a choice question, an open text question, or an info page (text or a picture, projector only). For a question: the question, for a choice question whether the audience picks one or ticks all that apply, the options, and for a party or quiz the correct answer, or answers. For an info page: its title, and its text or its picture (see "Info pages" below).
5. For a party: where the scoreboards go (suggest one halfway and one at the end).

## The presenter's own questions

When they bring their own questions, ask once: "Keep your wording exactly, or may I suggest improvements?"

- **Suggestions allowed**: show each suggested change next to the original; they keep or drop each one. Never apply a suggestion they have not accepted.
- **Keep exactly**: change nothing except what the format requires (for example 10 options when the limit is 8, an option over 80 characters). For each such change say which rule and propose the smallest fix; do not save until they agree.

Their wording is never changed silently. Their own text stays in their language even if it is not the file's main language, with one exception: Simplified Chinese is always changed to Traditional Chinese (Taiwan). Treat it like a format fix, even in keep-exactly mode: say what you changed and why, show it next to the original, and do not save until they agree.

## Drafting from a topic, slides, a PDF or notes

You may draft questions from material they give you. Prefer questions the audience can answer in seconds on a phone: short titles, 2 to 5 options, an open text question for opinions. When several options can be right, make it a select-all question (`answer: [1, 3]`, or `multiple: true` for a poll with no right answer) and say so in the summary; otherwise keep one answer. A select-all quiz question scores only an exact match, so keep its options few and clear. The presenter reviews and edits before anything is saved. When a question you take needs a figure from the material, cut it out as in "Pictures from a quiz sheet or document".

When you turn slides into a file, offer an info page (`type: page`) for each slide you want to keep that is not a question (a section title, a diagram, a summary), instead of leaving it out or forcing a question from it. Ask once which slides they want as pages; never add pages unasked.

When the questions come from slides or a deck, end the summary with a list of notes lines, one per question slide, in the order of the slides: `simple-ars: <id>` with that question's id. Tell them to paste each line into that slide's speaker notes; the `/make-ars-in-html-slides` and `/make-ars-in-powerpoint` skills read them.

## Info pages (optional)

An info page is shown on the projector only; phones keep the waiting card. The rules are in the "Info pages" section of rules.md.

- Use a text page (`text:`) for a break ("Break · back at 10:30"), a short list of points, or a section title (a title only, or a title and a subtitle).
- Use a picture page (`image:`) for a slide or a diagram. Picture pages are never shrunk and fill the screen, so suggest a picture at the projector's size, about 1920×1080 (16:9); a much bigger file only makes the start slower. Copy the picture into `questions/figures/<name>/` as for other pictures. A slide can be exported as a PNG from the presentation app.
- A page has text or a picture, never both. Still give a picture page a clear title: it is not drawn on the screen, but the terminal and the report show it.
- Pages are not counted in "Question n of m" and get no points.

## Facts about real people

Never invent a correct answer about a real person (a couple, a colleague, a team), and never invent the correct set of a select-all question about them ("Which of these does Ben like?"). You may suggest question ideas ("Where did they first meet?"), but ask the presenter for the options and the answer, or answers. If they don't know yet, leave `answer` out and tell them. For general-knowledge quizzes, use only answers you are sure of, and point out any you are unsure about.

## Language

- Converse in the presenter's language.
- Anything you draft for the file is in English or Traditional Chinese (Taiwan). Never write Simplified Chinese, even if the presenter writes in it: use Traditional characters and Taiwan wording. For the presenter's own text this is the exception in "The presenter's own questions": explained and agreed before saving.
- Set `language` to match the audience: `en`, `zh-TW` or `bilingual`, from the answer to setting 2.
- Ids are always lowercase English words with hyphens, even in a Chinese file.

## Start from a sample

Start from the sample that matches the kind of event and the language (the English one, or the `.zh-TW` one):

- In `examples/` next to this SKILL.md, if it exists (the downloaded skill in Claude Desktop or Cowork).
- Otherwise in `questions/` of the simple-ars folder: `questions/sample.yaml`, `questions/sample-party.yaml`, `questions/sample-quiz.yaml`, `questions/sample-pop-culture.yaml` (a fast quiz night), `questions/sample-math.yaml` (a quiz with formulas), `questions/sample-pictures.yaml` (a quiz with pictures), `questions/sample-classroom.yaml` (a named class quiz without the name check), and their `.zh-TW.yaml` versions.

rules.md lists what each sample is for. If you can read neither, the complete examples in rules.md are enough.

## Your own look (optional)

This is setting 3 of "Five settings first", asked before the questions are drafted, not after. The default is fine and quick; for the default, write no `theme:` block.

- From a description ("our company blue", "sage and gold"), a brand color or a logo they give (read the image if you can), pick `accent`, `background`, optionally `text`, and `font`. The rules are in the "Theme" section of rules.md.
- Propose only themes that give no `--check` warnings: always a clearly light background, and the contrast and color rules in rules.md. Where you cannot run `--check`, work the contrast out by hand with the formula there.
- If they insist on colors that break the rules, say why once, then write what they asked.
- Logo: where you can write files, copy their logo into `questions/logos/` (never over an existing file; pick another name) and write `logo: logos/<name>`. In a chat app, tell them to put the file in `questions/logos/` of simple-ars under the name you wrote.
- "Use the theme from my last talk": copy the `theme:` block from that file as it is.

## Pictures (optional)

Offer pictures only when the presenter mentions them, has image files (a picture question, options as pictures), or asks for questions from a sheet whose questions have figures. Never add them unasked. The rules are in the "Pictures" section of rules.md.

- `image:` on a `choice` or `text` question gives it one picture; an option can be a string, `{image: path}` (picture only, shown as its letter) or `{text: "...", image: path}`. Only `.png`, `.jpg`, `.jpeg` and `.gif` (animated GIFs too).
- Where you can write files, copy their pictures as given into `questions/figures/<name>/` (`<name>` is the question file's name without `.yaml`) and write paths like `figures/<name>/q3.png`. Never overwrite an existing file; pick another name. Do not resize them: simple_ars shrinks large pictures itself at start.
- A picture-only option can be the `answer` only by its number.
- Animated GIFs are never shrunk; every phone downloads the whole file. Take the presenter's GIF as it is, but when `--check` warns that one is over 1 MB, pass the warning on and suggest a smaller one or an info page. When you make an animated GIF yourself, keep it well under 1 MB (few frames, few colors, a small size).
- Tell them that every phone downloads all the pictures during the talk (info-page pictures excepted), so many pictures need a fast network. After `--check`, pass on its `pictures:` line.
- In a chat app (Claude Desktop chat, claude.ai), give one zip with `<name>.yaml` and `figures/<name>/...`, and tell them to unzip it into the `questions/` folder of simple-ars.

## Pictures from a quiz sheet or document

Often the presenter sends a whole quiz sheet, exam or handout (a PDF, a scan or a photo) and asks you to take questions from it, for example "pick 5 questions at random from this sheet". When a question you take has a figure, or its options are pictures, those pictures are only parts of the sheet. Cut each one out as its own picture file. This is cropping, not resizing: the rule against resizing is about picture files the presenter gives that can be used as they are.

Where you can run commands:

1. **Get the page as an image.** For a PDF, render the page at about 200 dpi in a scratch folder, not in `questions/figures/`. If the figure is a picture embedded in the PDF, take that picture out instead; it is sharper. For a photo or scan, use it as it is, rotated upright if it is sideways or upside down.
2. **Crop each figure into its own file.** Look at the page, crop, then look at the crop and adjust until the figure is complete (labels, axes and captions that belong to it included) and nothing else is in it: no text or figures from nearby questions, no page edges.
3. **Leave out the answer.** Sheets often show the answer: circled, ticked, filled in, highlighted or printed in an answer key. A crop must never show it. Also leave out the sheet's own question number and the question text; the title in the file carries the question.
4. **Pictures as options.** When the options are pictures, crop each one into its own file and leave out the sheet's labels (A, B, ①...); simple_ars shows its own letters.
5. **Name and save.** Save to `questions/figures/<name>/` with names like `q3.png` (question) and `q3-a.png`, `q3-b.png` (options), never over an existing file. PNG for drawings, diagrams and text; JPEG for photos. The presenter's sheet is never changed.
6. **Show the crops before saving the file.** In the plain-text summary, list each crop with the question or option it belongs to, and show the pictures if you can. Fix any crop the presenter does not like.

Tools: PyMuPDF renders PDF pages and takes out embedded pictures, Pillow crops and rotates (simple_ars already installs Pillow). For example `uv run --with pymupdf python -c "import fitz; fitz.open('sheet.pdf')[0].get_pixmap(dpi=200).save('page1.png')"`, then `Image.open('page1.png').crop((left, top, right, bottom)).save('questions/figures/<name>/q3.png')`. Without `uv`, use any Python with these packages.

Where you cannot run commands (a chat app without code), do not pretend to crop. Write the question file with the picture paths, and tell the presenter, for each file name, which page and which part of the sheet to cut out (for example "`figures/<name>/q3.png`: page 2, the triangle under question 7, without the circled answer"), or ask for a screenshot of each figure.

## Before saving: a plain-text summary

Show the presenter the file as plain text, not YAML, and ask if it is right:

- Title, subtitle, code, language, audience (anonymous or named), the AI check (on or off; for an anonymous file only when it has a text question), and the timing every question uses (for example "Timing: quick-fire, 5 s to read, 20 s to answer").
- The look, if they chose one, in plain words with the hex codes: `Accent: deep blue #1f4e79 · Background: white #ffffff · Font: sans · Logo: logos/acme.png`. Otherwise "Look: default".
- Each question in order: its type, title, options, and which option is correct (if any), marked with the word "(correct)", not a symbol or emoji. For a select-all question say "choice, select all that apply" and mark every correct option. For a text question say how its answers show ("word cloud" or "answer list"), and add "several answers per person" for `multiple: true` and "opens at once, no time limit" for `time_limit: [0, 0]`. Give a question's timing only where it differs from the timing above. Scoreboards as "Scoreboard: <title>". Info pages as "Info page (text): <title>" with the text, or "Info page (picture): <title>" with the picture's path.

After the summary, ask: "Every question uses <the timing>. Should any question be different?" Change only the ones they name. Then add one reminder line: if they want select-all questions where the audience ticks every option that applies (`multiple: true`, or a list of answers), questions from the audience (a text question that opens at once and lists the questions as they arrive: `time_limit: [0, 0]`, `word_cloud: false`, `multiple: true`), results hidden until Stop (`hide_results`), AI sorting of text answers (`sort_answers`), or other per-question settings, they can tell you and you will add them.

Save only after they agree.

## Saving

- Where you can write files (Claude Code, the Desktop Code tab, Cowork with the simple-ars folder): save `questions/<name>.yaml` in the simple-ars folder.
- Where you can write files but the folder is not a simple-ars folder (it has no `src/simple_ars/`; for example the skill is installed on a home computer and simple-ars runs on a classroom computer): save in a `questions/` folder inside the current folder, with the same layout (`questions/<name>.yaml`, `questions/figures/<name>/`, `questions/logos/`), and say where it is. The file will be run on another computer, so with pictures or a logo make the zip (see "Offer a zip") without asking; with only the YAML, tell them to copy `<name>.yaml` into the `questions/` folder of simple-ars on the computer that runs it. Make the name from the title: lowercase English words with hyphens (`amy-ben-wedding.yaml`). If the presenter names the file, use their name.
- Never overwrite an existing file without asking. Never write over a sample (`questions/sample*.yaml`); pick another name.
- Where you cannot write files (Claude Desktop or claude.ai chat): give the file for download, and tell them to put it in the `questions/` folder of simple-ars. If the file has pictures or a logo, give one zip instead, with `<name>.yaml` and `figures/<name>/...` (and `logos/...`), to unzip into the `questions/` folder.
- Write double-quoted text values, and a short comment only where it helps a later hand edit.

## Checking

Where you can run commands in the simple-ars folder, run:

```
uv run simple-ars --check questions/<name>.yaml
```

- `OK: ...` with no warnings: done.
- Errors (exit 2) or warnings: fix them and run it again, until it prints OK with no warnings. If a fix would change the presenter's wording, ask first. A `theme:` color warning means: change the colors, unless the presenter insisted on them. For a contrast warning, keep the hue and make the background lighter or the accent darker. For a "looks like the correct-answer green" or "looks like the error red" warning, pick another hue (for example navy or plum).

If `uv` or `simple-ars` is not available (for example "command not found" in a sandbox), do the manual check against rules.md instead. Do not treat that as a file error, and do not retry the command.

Where you cannot run commands, check the file against rules.md yourself, line by line, and tell the presenter to run the command above (or simply start the app, which prints the same errors).

## Offer a zip (pictures or a logo)

Where you can write files and run commands (Claude Code, the Desktop Code tab, Cowork or another agent), and the file uses pictures or a logo, the question set is more than one file. After `--check` passes (or your own check against rules.md, where `simple-ars` is not installed), ask once: "Do you want a zip of this question set, to send by email or upload to the simple-ars space in Muse?" If the file is only the YAML (no `image:`, no `logo:`), do not ask.

If they say yes, make `questions/<name>.zip` (never over an existing file without asking). Paths inside the zip are relative to `questions/`, the layout simple-ars and its Muse space both read:

- `<name>.yaml`
- `figures/<name>/...`: every picture the file uses
- `logos/<logo file>`: only the logo the file uses, if any

Make it with Python, so it works the same on every system. Run it from the folder that holds `questions/` with `uv run python -c "..."` or save it to a temporary script; fill in `name` and `logo` (`None` without a logo):

```python
import pathlib, zipfile
name, logo = "<name>", "logos/<logo file>"
q = pathlib.Path("questions")
files = [q / f"{name}.yaml", *sorted((q / "figures" / name).rglob("*"))] + ([q / logo] if logo else [])
with zipfile.ZipFile(q / f"{name}.zip", "x", zipfile.ZIP_DEFLATED) as z:
    for f in files:
        if f.is_file():
            z.write(f, f.relative_to(q).as_posix())
```

Tell them where the zip is, and that the person who gets it unzips it into the `questions/` folder of their simple-ars (or uploads it as is in the Muse space).

## Closing

End by telling them how to try it on their own laptop and phone on the same Wi-Fi:

```
uv run simple-ars questions/<name>.yaml --no-tunnel
```

Without `--no-tunnel` the app makes a public address for the audience (see the simple-ars README). You do not start the app yourself.

If the questions are for a Claude Slides deck, tell them that `/make-ars-in-html-slides` puts simple-ars into the deck as one HTML file to open in Chrome. If they are for a PowerPoint deck, tell them that `/make-ars-in-powerpoint` puts the questions into a copy of their `.pptx`.
