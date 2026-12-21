# Question file rules

The reference for writing a simple_ars question file. The app's loader is the authority; these rules match it. A file that breaks a rule does not start, so every rule here is a hard rule unless it says "warning".

The file is YAML, UTF-8. Put every text value in double quotes (titles, subtitles, options, the code, `answer` text). Inside a double-quoted value, write a double quote as `\"`.

Every key is also explained, for the presenter, on the website: English https://samsonchen.github.io/simple-ars/question-file.html and Traditional Chinese https://samsonchen.github.io/simple-ars/zh-tw/question-file.html. Point people there when they ask what a key does.

## Top-level keys

| Key | Required | Rule |
|---|---|---|
| `title` | yes | 1–200 characters. Shown on the title page and on phones. |
| `subtitle` | no | At most 200 characters. Second line on the title page (a place and date, a tagline). |
| `code` | no | The session code for the whole event: exactly 4 digits, in quotes (`code: "0520"`). Without quotes YAML reads it as a number and the file fails. Leave it out and the app makes one up at each start; set it if it will be printed on a slide or handout. |
| `language` | no | `en`, `zh-TW` or `bilingual`. Default `bilingual`. Sets the app's fixed text on phones and the projector and the language of AI theme labels. It does not translate the questions: write them in the language of the audience (for `bilingual`, put one language in `title` and the other in `subtitle`). |
| `audience` | no | `anonymous` (default) or `named`. `audience: named` makes the audience type a name (1 to 20 characters) before answering, shows a "Fastest" podium after each question, and allows scoreboards. |
| `ai_moderation` | no | `true` (default) or `false`. `true`: the AI checks each name (named files), and a name shows on the projector only after its check (a few seconds; longer in Muse); it also hides abusive, hateful, sexual or person-targeting text answers, and on an answer list (`word_cloud: false`) an answer shows only after its check. `false`: no AI check at all; names show at once and the AI hides no answers; fits a class the presenter knows. In a named file, and in an anonymous file with a text question, always ask the presenter which they want and write the key either way; never choose for them. An anonymous file with no text question leaves it out. The old key `name_check` is no longer accepted; never write it. |
| `questions` | yes | A list of 1 to 200 items (questions, scoreboards and info pages), in presentation order. |
| `theme` | no | Optional look: colors, a font style and a logo. See "Theme" below. Leave it out for the standard look. |
| `math` | no | `true` or `false` (default). With `math: true`, `$...$` in titles, subtitles and options is a LaTeX formula, e.g. `'Find $\int_0^2 3x^2\,dx$'`; write `\$` for a dollar sign. Write formulas in single quotes or without quotes, never in double quotes. Offer `math: true` when the questions have formulas (math, physics, chemistry); write each formula in LaTeX and check it with `--check`. |

Any other top-level key is ignored with a warning. Do not add one.

## Question keys

| Key | Required | Rule |
|---|---|---|
| `id` | yes | Matches `[a-z0-9-]{1,40}`: lowercase letters, digits and hyphens, at most 40 characters. Unique in the file. Never `title` (reserved for the title page). Make it from the question in English words (`how-we-met`), even in a Chinese file. |
| `type` | yes | `choice`, `text`, `scoreboard` or `page` (an info page, see "Info pages"). |
| `title` | yes | The question, 1–200 characters. On an info page, its heading. |
| `subtitle` | no | At most 200 characters. A hint ("Pick one.", "One sentence.") or a translation. On a page, only on a text page, never on a picture page. |
| `options` | `choice` only | A list of 2–8 options. Each is a string of 1–80 characters, `{image: path}` (a picture only) or `{text: "...", image: path}` (text and a picture). Not allowed on `text`, `scoreboard` or `page`. See "Pictures". |
| `image` | no | `choice`, `text` or `page`, never on `scoreboard`. One picture shown with the question: a path to a `.png`, `.jpg`, `.jpeg` or `.gif` file, relative to the question file's folder. See "Pictures". On a page it is the whole page, see "Info pages". |
| `text` | no | `page` only. The text of an info page, 1–1000 characters. Line breaks are kept; a line that starts with `- ` is a bullet. Write it as a YAML block (`text: |`). Never together with `image`. |
| `hide_results` | no | `true` or `false`. `true` hides the results (the count and bar for each option) until the presenter stops the vote; the options themselves and the total response count stay on the screen. Quiz questions (with `answer`) do the same by themselves. Not allowed on `scoreboard` or `page`. |
| `sort_answers` | no | `text` questions only, 1–200 characters. An instruction for the AI to order the answers after the vote stops. Two kinds: a pick, `"pick the 3 most innovative answers"` (the picks first, highlighted), or a ranking, `"most practical first"` (all answers numbered). |
| `time_limit` | no | `choice` or `text` only, never on `scoreboard` or `page`. Three kinds. **Timed**, one number, `time_limit: 20`: whole seconds to answer, 5–600; the presenter presses Start Vote, a countdown shows on the screen and on phones, and at zero the vote stops by itself. **Quick-fire**, two numbers, `time_limit: [5, 20]`: seconds to read (1–60), then seconds to answer (5–600); the Next button before it says "Next: Quick-fire", pressing it shows the question with a reading countdown, then voting opens and stops by itself. **Speed round**, reading time 0, `time_limit: [0, 20]`: the Next button says "Next: Speed round", so the host can announce it before anyone sees the question, and pressing it opens voting at once. For a speed round use at least 10 seconds to answer: phones need 1–3 seconds to reach a new question, and `--check` warns below 10. Clear Vote on a quick-fire question or speed round runs it again from the start. **Open-ended**, answer time 0: `time_limit: [0, 0]` opens voting the moment the question is reached and keeps it open until the presenter presses Stop Vote (the Next button before it says "Next: answering opens"; no countdown, not a speed round); `[5, 0]` gives a reading time, then answering with no limit. A single `time_limit: 0` is an error. |
| `answer` | no | `choice` only, never on `page`. The correct option: its number counting from 1 (`2` is the second option), or its exact text. Makes the question a quiz question. For a select-all question, a list of the correct options, `answer: [1, 3]` (numbers or exact texts, each option at most once, never empty). A list with two or more entries makes the question select-all by itself. |
| `multiple` | no | `true` or `false`, on `choice` and `text` questions. On a `choice` question `multiple: true` lets each audience member tick every option that applies. More than one `answer` does the same by itself. Points only for exactly the right set. Without `answer` it is a poll ("Which of these tools do you use?"); with a single `answer: 2` the one right set is option 2 alone. On a `text` question `multiple: true` lets each audience member send as many answers as they like (the phone clears the box after each send and says how many were sent). Not allowed on `scoreboard` or `page`. The old key `select` is no longer accepted; never write it. |
| `word_cloud` | no | `text` only, `true` (default) or `false`. `false` shows the answers as a scrolling list on the presenter screen, while voting and after Stop, instead of a word cloud: newest first, or with `sort_answers` in the AI's order, sorted again while people answer. The presenter taps an answer to hide it. Fits questions whose answers must be read whole, such as questions from the audience. Not allowed on `choice`, `scoreboard` or `page`. |

Which timing to suggest: a plain question needs none. Timed (`20`) keeps a talk or quiz moving. Quick-fire (`[5, 20]`) suits quiz rounds where everyone should read first, then answer fast. A speed round (`[0, 20]`) is a race; it fits named party games best, where the fastest appear after Stop. In an anonymous file it still works, but no one is named as the fastest. Suggest timing only when the presenter wants it; never add it unasked.

**Questions from the audience.** When the presenter wants the audience to send questions (a Q&A at the end of a talk), make one `text` question with `time_limit: [0, 0]`, `word_cloud: false` and `multiple: true`, and offer a `sort_answers` ranking such as `"most asked first; put questions that ask the same thing next to each other"` (without it the newest is on top). The last item of `sample.yaml` is this.

Any other question key is ignored with a warning. A `code` on a question is an old form: it is ignored with a warning. Never write one.

Other facts the presenter may ask about:

- Audience text answers are up to 140 characters. The word cloud groups them with AI.
- Going back to a question shows its last round as it was left; only Clear Vote starts a new round. To ask the same question twice in one talk (before and after), use two items with different ids.
- The presenter page also takes keys and presentation clickers: → or Page Down for Next, ← or Page Up for Previous, Enter for Start Vote / Stop Vote, ↑ and ↓ to scroll an answer list. Clear Vote has no key.
- A quiz question hides its results while voting; after the vote stops the correct option is shown green.
- A select-all question (`multiple: true` or more than one `answer`): phones show "Select all that apply" (in Chinese in zh-TW files) above tick boxes and a "Send vote" button; the vote is final once sent. On the screen each bar is the share of voters who ticked that option, so the bars can add up to more than 100%. After Stop every correct option is shown green. A point only for exactly the right set ticked: no part points. At least one option must be ticked, so "none of them" can't be answered by ticking nothing: add an option such as "None of these" and make it the answer.
- Points: if any question has an `answer`, points are correct answers only (ties: less total time). Otherwise one point per answered question. Text questions never score.
- Anonymous files have no scoreboard; each phone shows only its own quiz result.
- "Question n of m" on the screen counts only `choice` and `text` questions. Scoreboards and info pages get no number: a scoreboard's top line reads "Scoreboard", an info page has none.

## The three kinds of file

- **Talk**: anonymous, no `answer`. Choice polls and text questions (word clouds). Sample: `sample.yaml`.
- **Party**: `audience: named`. The audience gives a name; choice questions with `answer`, text questions, and `scoreboard` items. Put one scoreboard about halfway and one at the end. Sample: `sample-party.yaml`.
- **Quiz**: anonymous, choice questions with `answer`. A class or a training check. Sample: `sample-quiz.yaml`. For a math or science class with formulas, add `math: true` (sample: `sample-math.yaml`). With figures or picture options, see "Pictures" (sample: `sample-pictures.yaml`). A class that wants names and a scoreboard is named instead (sample: `sample-classroom.yaml`).

A named file without any `answer` is also fine (points for answering), and a talk may have a few `answer` questions. Any kind of file can have info pages.

## Scoreboards

An item with `type: scoreboard` has only `id`, `type`, `title` and an optional `subtitle`. It shows the top 10 when the presenter arrives on it. Scoreboards are allowed only with `audience: named` at the top of the file.

## Info pages

An item with `type: page` is a slide for the projector only: a break, a section title, a diagram. It has `id`, `type`, `title`, and either `text` or `image`, never both. A page with only a title (and an optional `subtitle`) is fine: a section title. Info pages work in every kind of file, named or anonymous.

- **Text page** (`text`): the title, the optional subtitle and the text, with the QR code and the Previous and Next buttons as on other screens. In `math: true` files, `$...$` in the title and the text is a formula.
- **Picture page** (`image`): the picture fills the screen, keeping its shape. The title is not drawn on the screen; it is shown in the terminal, the report and the "turn your phone sideways" message, so still write a clear one. No `subtitle`. It shows no QR code, session code, logo or credit line, only the Previous and Next buttons, a small tunnel-status box under Previous and (when the next question has pictures) the download counter under Next, which show briefly when the page opens and whenever the mouse moves, stay while the mouse is on them, and fade 0.3 seconds after the mouse stops elsewhere (on a touch screen a tap shows them for 3 seconds).
- Picture page pictures are **never shrunk** and go only to the presenter's screen, as they are. Suggest pictures at the projector's size, about 1920×1080 (16:9). Same files as for pictures: `.png`, `.jpg`, `.jpeg` or `.gif`, at most 20 MB, in `questions/figures/<name>/`. An animated GIF moves on the projector; above 1 MB `--check` warns that it is slow to load.
- Phones show only the waiting card on a page: no title, text or picture. In a named file an audience member without a name can still type one there.
- Not allowed on a page: `options`, `answer`, `multiple`, `word_cloud`, `hide_results`, `sort_answers`, `time_limit`. Nothing is voted on a page, and points ignore it.

Add info pages only when the presenter asks for them; never add them unasked.

A class with a section title, a diagram and a break:

```yaml
title: "Science Class"
code: "1234"
language: en

questions:
  - id: welcome
    type: page
    title: "Water and Pumps"
    subtitle: "Lesson 4"

  - id: pump
    type: page
    title: "How the pump works"
    image: figures/science-class/pump.png

  - id: guess
    type: choice
    title: "Where does the water go in?"
    options: ["At the top", "At the bottom"]
    answer: 2

  - id: break
    type: page
    title: "Break · back at 10:30"
    text: |
      - Water is at the back of the room
      - Restrooms are down the hall
```

## Pictures

A `choice` or `text` question can have one `image:`, and each option of a `choice` question can have a picture. Never put `image` on a `scoreboard`.

Option forms (mix them freely in one list):

- A string: `"Paris"`.
- A picture only: `{image: figures/<name>/q3-a.png}`. It is shown, and recorded in results, as its letter (A, B, ...).
- Text and a picture: `{text: "Paris", image: figures/<name>/q3-b.png}`.

Rules:

- Only `.png`, `.jpg`, `.jpeg` and `.gif` (an animated GIF moves on the phones and the projector). SVG and WebP are not accepted. Paths are relative to the question file's folder. A missing or unreadable file, or another extension, is an error.
- When any option of a question has a picture, all options of that question show letters (A, B, ...).
- `answer` can point to a picture-only option only by its number (`3`). A text `answer` matches only options that have text.
- Do not resize or convert pictures. simple_ars shrinks large ones itself at start: a picture of 150 KB or less is sent as it is; a bigger one is scaled to at most 1600 pixels, kept as PNG if that fits 150 KB, otherwise made a JPEG. A still GIF (one frame) is treated like a PNG. **An animated GIF is never shrunk**: it is sent as it is, whatever its size. The original files are never changed. An original over 20 MB is an error. This is about pictures that can be used as they are. A figure that is only part of a bigger page (a quiz sheet, an exam, a handout) must be cropped into its own file first, without the answer; see "Pictures from a quiz sheet or document" in SKILL.md.
- Phones download every picture of the quiz during the talk, one question ahead (the next question's pictures while people answer the current one). Many pictures need a fast network; suggest fewer pictures when there are many.
- Animated GIFs cost the most: every phone downloads the whole file, so a 3 MB GIF shown to 100 phones is about 300 MB. Above 1 MB `--check` gives a warning (`... is an animated GIF of 3.0 MB; animated GIFs are sent as they are, never shrunk, and every phone downloads it (100 phones: about 300 MB); keep it well under 1 MB`); it is only a warning, the file is still used. Pass it on to the presenter, and suggest a smaller GIF, an info page (phones never download info-page pictures) or a fast network. An animated GIF you make yourself must be well under 1 MB: few frames, few colors, a small size.
- Where you can write files, put the pictures in `questions/figures/<question-file-name-without-.yaml>/` and write paths like `figures/<name>/q3.png`. Never overwrite an existing picture file; pick another name.
- `uv run simple-ars --check FILE` prints a line such as `pictures: 38 files, 2.4 MB as sent (12 shrunk from 19.6 MB); every phone downloads these during the quiz`, then one line per shrunk picture. Animated GIFs count at full size and are named in that line (`; animated GIFs, sent as is: figures/<name>/q4.gif`). Pass that line on to the presenter, with the note about fast networks if the total is large.
- Info-page pictures are different: phones never download them, and they are not shrunk (see "Info pages").

A quiz with pictures:

```yaml
title: "Flag Quiz"
code: "0714"
language: en

questions:
  - id: which-flag
    type: choice
    title: "Which flag is this?"
    image: figures/flag-quiz/q1.png
    options: ["Japan", "Taiwan", "Korea"]
    answer: 1

  - id: pick-flag
    type: choice
    title: "Which one is the flag of France?"
    options:
      - image: figures/flag-quiz/q2-a.png
      - image: figures/flag-quiz/q2-b.png
      - text: "Italy"
        image: figures/flag-quiz/q2-c.png
    answer: 1

  - id: favorite
    type: text
    title: "What does this picture remind you of?"
    image: figures/flag-quiz/q3.jpg
```

## Theme

The optional `theme:` block gives the event its own look on the projector and on phones. Every key is optional; leave out the whole block (or any key) for the standard look. An empty `theme:` is the same as none.

| Key | Rule |
|---|---|
| `accent` | Buttons, bars and highlights. A hex color in double quotes: `"#1f4e79"` or the short form `"#fff"`. Default `"#2c5ea8"`. |
| `background` | The page background. Same form. Default `"#f7f6f3"` (warm white). |
| `text` | The main text color. Same form. Left out: `#111111` or `#f7f6f3`, whichever reads better on the background. |
| `font` | `sans` (default, the standard system font), `serif` (a book-like style) or `rounded` (a friendly rounded style). System fonts only; no font files. |
| `logo` | A path to a `.png`, `.jpg`, `.jpeg`, `.webp` or `.svg` file, relative to the question file's folder (`logo: logos/acme.png`). At most 1 MB. Shown large on the title page and small in a corner of the other screens and on phones. |

Errors (the file does not start):

- A color that is not a quoted `#rgb` or `#rrggbb` hex code. Without quotes, YAML reads everything after `#` as a comment, so `accent: #1f4e79` is empty. Always write `accent: "#1f4e79"`.
- A `font` other than `sans`, `serif` or `rounded`.
- A `logo` that does not exist, is not a file, has another extension, or is over 1 MB.

Warnings (the file starts, but fix them; propose only themes that give none):

- Any other key under `theme:` is ignored.
- A logo over 200 KB: phones download it once; smaller loads faster.
- `text` on `background` below 4.5:1 contrast: hard to read.
- `accent` on `background` below 3:1 contrast: bars and buttons fade.
- Button text on `accent` below 4.5:1 contrast. Button text is white (`#ffffff`) or near-black (`#111111`), whichever has more contrast on the accent, so a middle-bright accent fails with both.
- Only in files with any `answer`: an accent that looks like the correct-answer green `#2f7d60` or the error red (terracotta) `#b04e2c`. "Looks like" means all three: HSL saturation at least 0.15, hue within 30° of that color, and HSL lightness within 0.15 of it. Grays never match.
- A dark background (relative luminance below 0.2): not fully supported; some parts stay light.

The correct-answer green, the error and warning colors and the QR code (black on white) never change with the theme.

Contrast is the WCAG ratio. For each color, take each channel c = value / 255, make it linear (c / 12.92 if c <= 0.04045, else ((c + 0.055) / 1.055) ^ 2.4), and get the relative luminance L = 0.2126 R + 0.7152 G + 0.0722 B. The ratio of two colors is (L of the lighter + 0.05) / (L of the darker + 0.05), from 1:1 to 21:1.

Safe choices: a clearly light background (near white, a light cream or a light gray-blue), dark text (or leave `text` out), and a deep accent (navy, indigo, plum, deep blue; these give no warning in any file). Avoid middle-bright accents (orange, light green, sky blue). Deep teal, dark green, dark brown and gold-brown are fine in plain polls and talks, but warn in files with `answer` (they look like the correct-answer green or the error red), so do not use them in quiz or party files.

A talk with a theme:

```yaml
title: "Acme Sales Kickoff"
code: "2207"
language: en

theme:
  accent: "#1f4e79"
  background: "#ffffff"
  font: sans
  logo: logos/acme.png

questions:
  - id: best-quarter
    type: choice
    title: "Which quarter was our best?"
    options: ["Q1", "Q2", "Q3", "Q4"]
```

## The samples

Seven samples, each in English and in Traditional Chinese (Taiwan), so fourteen files in all. Start from the one that matches the event and the language. They are in `examples/` next to SKILL.md (the downloaded skill), or in `questions/` of the simple-ars folder.

| File | For |
|---|---|
| `sample.yaml` | A talk: choice polls, text questions, `hide_results`, `sort_answers`, a text info page as a break between the two parts, and questions from the audience at the end (`time_limit: [0, 0]`, `word_cloud: false`, `multiple: true`). |
| `sample.zh-TW.yaml` | The same talk in Traditional Chinese. |
| `sample-party.yaml` | A wedding game: `audience: named`, quiz answers, a text question, two scoreboards, a theme with a logo, one timed question (`time_limit: 20`) and one quick-fire question (`[5, 20]`). |
| `sample-party.zh-TW.yaml` | The same party game in Traditional Chinese. |
| `sample-quiz.yaml` | An anonymous training check: six choice questions with `answer`, one of them select-all (`answer: [1, 2, 4]`), a theme without a logo, and all three timing kinds: timed (`20`), quick-fire (`[5, 20]`) and a speed round (`[0, 20]`). |
| `sample-quiz.zh-TW.yaml` | The same quiz in Traditional Chinese. |
| `sample-pop-culture.yaml` | A named pop-culture quiz night (happy US moments, 1995–2005): every question quick-fire (`[3, 10]`) or a speed round (`[0, 15]`), a word cloud, two scoreboards, a theme without a logo. |
| `sample-pop-culture.zh-TW.yaml` | The same kind of quiz night about Taiwan, in Traditional Chinese (its own questions, not a translation). |
| `sample-math.yaml` | An anonymous calculus quiz with `math: true`: formulas inside sentences, in a subtitle and as options, `answer` given as a number and as an option's exact text. |
| `sample-math.zh-TW.yaml` | The same math quiz in Traditional Chinese. |
| `sample-pictures.yaml` | An anonymous quiz with pictures: a question picture with text options, four picture-only options (`answer` by number), and text-with-picture options next to a text-only one, a question with a small animated GIF (a bouncing ball), plus a picture page and a text page. Its pictures are in `figures/sample-pictures/` next to it. |
| `sample-pictures.zh-TW.yaml` | The same picture quiz in Traditional Chinese, using the same pictures. |
| `sample-classroom.yaml` | A class the teacher knows: `audience: named` with `ai_moderation: false` (names show at once), three choice questions with `answer`, timed and quick-fire, a word cloud and a scoreboard at the end. |
| `sample-classroom.zh-TW.yaml` | The same class review in Traditional Chinese. |

Never write over a sample; save a new file. Only `sample-pictures.yaml` uses pictures; the "Pictures" section above has the rules.

## Complete examples

A talk:

```yaml
title: "AI at Work"
subtitle: "Team meeting, 12 May"
code: "1810"
language: en

questions:
  - id: warm-up
    type: choice
    title: "How often do you use an AI tool at work?"
    options: ["Every day", "Sometimes", "Never"]

  - id: one-word
    type: text
    title: "One word for AI in your work?"
    hide_results: true

  - id: ideas
    type: text
    title: "How could AI help our team?"
    subtitle: "One sentence."
    sort_answers: "pick the 3 most practical answers"
```

A party game:

```yaml
title: "Amy and Ben's Wedding Game"
subtitle: "How well do you know the couple?"
code: "0520"
language: en
audience: named
ai_moderation: true

questions:
  - id: how-we-met
    type: choice
    title: "Where did Amy and Ben first meet?"
    options: ["At university", "At work", "Through friends", "On a trip"]
    answer: 3

  - id: halftime
    type: scoreboard
    title: "Halftime"
    subtitle: "Who is ahead so far?"

  - id: said-it-first
    type: choice
    title: "Who said \"I love you\" first?"
    options: ["Amy", "Ben", "At the same time"]
    answer: "Ben"

  - id: wish
    type: text
    title: "One wish for the couple"
    hide_results: true

  - id: final
    type: scoreboard
    title: "Final standings"
```

A quiz:

```yaml
title: "Safety Training Check"
code: "0610"
language: en

questions:
  - id: extinguisher
    type: choice
    title: "Which extinguisher is safe on an electrical fire?"
    options: ["Water", "CO2", "Foam"]
    answer: "CO2"

  - id: lift
    type: choice
    title: "During a fire, which way do you leave?"
    options: ["The lift", "The stairs"]
    answer: 2

  - id: keep-clear
    type: choice
    title: "Which of these must never be blocked?"
    options: ["Fire exits", "Fire extinguishers", "The printer", "Alarm buttons"]
    answer: [1, 2, 4]   # select-all: a point only for ticking exactly these three
```

A select-all poll with no right answer, in a talk:

```yaml
title: "Team Tools"
code: "0315"
language: en

questions:
  - id: tools
    type: choice
    title: "Which of these tools do you use?"
    options: ["Email", "Chat", "Video calls", "Shared documents"]
    multiple: true
```

## Common mistakes

Each of these fails to load:

```yaml
# wrong: the code is not quoted, a scoreboard without `audience: named`, answer on a text question
title: "Team Night"
code: 0520

questions:
  - id: first
    type: text
    title: "Best moment this year?"
    answer: 1

  - id: final
    type: scoreboard
    title: "Final standings"
```

```yaml
# wrong: id with capitals and spaces, only one option, answer 4 of 3 options
title: "Quiz"
code: "1234"

questions:
  - id: "Question One"
    type: choice
    title: "Pick one"
    options: ["Only"]

  - id: q2
    type: choice
    title: "Which is right?"
    options: ["A", "B", "C"]
    answer: 4
```

```yaml
# wrong: the accent color is not quoted, an unknown font
title: "Team Night"

theme:
  accent: #6b3a5b
  font: handwriting

questions:
  - id: first
    type: text
    title: "Best moment this year?"
```

```yaml
# wrong: text and image on one page, options on a page
title: "Science Class"
code: "1234"

questions:
  - id: pump
    type: page
    title: "How the pump works"
    text: "Water goes in at the bottom."
    image: figures/science-class/pump.png

  - id: break
    type: page
    title: "Break"
    options: ["Coffee", "Tea"]
```

```yaml
# wrong: an empty answer list, an option listed twice, word_cloud other than true or false, the old key select
title: "Quiz"
code: "1234"

questions:
  - id: q1
    type: choice
    title: "Which are prime numbers?"
    options: ["2", "4", "5"]
    answer: []

  - id: q2
    type: choice
    title: "Which are fruits?"
    options: ["Apple", "Carrot", "Pear"]
    answer: [1, 3, "Apple"]

  - id: q3
    type: text
    title: "Your favorite fruit?"
    word_cloud: maybe

  - id: q4
    type: choice
    title: "Which do you use?"
    options: ["Email", "Chat"]
    select: many
```

The fixes: `code: "0520"`; add `audience: named` or remove the scoreboard; remove `answer` from text questions; ids like `question-one`; 2–8 options; `answer` from 1 to the number of options, or an option's exact text; `accent: "#6b3a5b"` in quotes; `font` is `sans`, `serif` or `rounded`; an `answer` list has at least one entry and each option once (`answer: [1, 3]`); `multiple` and `word_cloud` only as `true` or `false` (`word_cloud` only on `text` questions); `multiple: true` instead of the old `select: many`; a page has `text` or `image`, and no `options` (make a vote a `choice` question instead).

## Checking

`uv run simple-ars --check questions/<name>.yaml` loads the file the same way the app does and exits without starting anything.

- Valid: `OK: questions/<name>.yaml: 6 questions (party, quiz), language en` (the kinds are `talk`, or `party` and/or `quiz`; `, 2 select-all` follows the brackets when the file has select-all questions), then any `  warning: ...` lines. Exit 0. The count is only `choice` and `text` questions; scoreboards and info pages are listed after it, for example `8 questions, 2 scoreboards, 3 info pages`. A `pictures:` line follows when the file has pictures, and an `Info-page pictures: 1, 2.1 MB in all (presenter only, not shrunk)` line when it has picture pages. Fix warnings too: most mean a key is ignored; a `time_limit [0, N]` warning means the speed round's answer time is under 10 seconds.
- Invalid: `Question file ... has errors:` and one `  - ...` line per problem. Exit 2.
