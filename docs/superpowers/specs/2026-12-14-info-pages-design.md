# Info pages (`type: page`): design

Date: 2026-12-14. Status: agreed with Samson in conversation, to be recorded as decisions.md Q54.

## Why

Presenters want a slide or a break page between questions ("Break · back at 10:30", a diagram, a
section title) without switching to another app. These pages are for the projector only.

## Goals

- A new item `type: page` with either text or a picture, never both.
- **Text page:**
  - shows a big `title` and an optional `text` block
  - keeps the normal layout, with the footer buttons and the QR
- **Picture page:**
  - the picture fills the 1280×720 stage, keeping its proportions, with plain edges where the shapes differ
  - the footer buttons and the QR fade: they show for 3 s when the page opens, then come back for 3 s
    after any mouse move, tap or click on the page
  - **Changed 2026-12-14 (Samson):** the overlay holds only the Previous/Next buttons and the status items
    (preload counter, tunnel status, warnings). No QR, session code, theme logo or credit line, even while
    the overlay shows. Timing: it shows 300 ms on arrival and fades 300 ms after the last mouse move, but stays
    while the pointer is over the buttons or status line; a touch or pen tap shows it for 3 s. First press
    while hidden still only reveals; it stays up while the server is not responding.
- **The picture is never shrunk.** It goes only to the presenter page, as is.
- **Phones** show the same waiting card as on a scoreboard.
- **"Question n of m"** counts only choice and text questions. Scoreboards and info pages get no number.
  - A scoreboard's top line reads "Scoreboard" / 「排行榜」.
  - An info page has no top line.
  - The terminal status line and `--check` use the same count.
  - `--check` lists the other kinds separately, e.g. `8 questions, 2 scoreboards, 3 info pages`.
- **The `/make-ars-questions` skill is revised:** rules.md (key table, right and wrong examples) and SKILL.md
  (the step-by-step kinds and the drafting advice). Samson asked for the skill to follow every new kind.

## Non-goals and anti-goals

- No text plus picture on one page, no layouts, no Markdown beyond `- ` bullets, no animations or
  transitions, no countdown timer on break pages.
- No keyboard shortcuts and no tap zones (decisions.md).
- **Phones never get an info page's picture,** not even ahead of time (`next_pictures` skips info pages).
- Files without `type: page` must serve byte-identical pages and API data. The one deliberate change for
  every file is the question count and the scoreboard's top line.

## Question file

```yaml
- id: break
  type: page
  title: "Break · back at 10:30"
  text: |
    - Coffee is in room 204
    - Restrooms are down the hall
- id: diagram
  type: page
  title: "How the pump works"   # not drawn on a picture page; used in the terminal, report and turn message
  image: figures/pump.png
```

- **Keys:** `id`, `type`, `title` (required, as for every item), `text` (optional, 1 to 1000 characters),
  `image` (optional).
- **Errors:**
  - `text` and `image` together.
  - `text` on any other type.
  - On a page: `options`, `answer`, `select`, `hide_results`, `sort_answers` and `time_limit`.
  - `subtitle` is allowed on text pages only.
- **Text:** line breaks are kept. A line starting with `- ` is a bullet. In `math: true` files, `$...$` in
  the title and text is a formula, as elsewhere.
- **Image:** PNG or JPEG, path relative to the question file. Type from the first bytes, and the 20 MB
  original limit, as for pictures (decisions.md Q42).
- **`--check`** reports the size of info-page pictures separately from what phones download.

## Approaches (how the full-size picture is served)

- **A. Chosen (Samson: "make it simple"):** each info-page picture is read into memory at start, as is.
  It is served at `/present/page-pic/<hash>`, which needs the presenter key (`?key=`, the `X-ARS-Key`
  header or the presenter cookie, the same check as `/present`). Phones cannot fetch it, and the picture
  code for phones is untouched.
- B. Reuse the picture store with a "don't shrink" switch. Rejected: its addresses are public and are
  fetched one question ahead, so it would need special cases in the code every phone picture goes through.
- C. Read the file from disk each time it is shown. Rejected: a file moved during a talk would break the
  slide, and every other picture is read once at start.

## Behaviour

- **Engine:** an info page behaves like a scoreboard.
  - Next or Previous onto it makes an idle session that never starts, so it gets no `sessions.csv` row.
  - Only Next and Previous are allowed. Start is `not_allowed`.
  - Points and rankings ignore it.
- **Presenter, text page:**
  - the usual top area without the "Question n of m" line, then the title, the subtitle and the text block
  - the footer with Previous and Next, and no middle button
  - the QR as on other screens
- **Presenter, picture page:**
  - the picture fills the whole stage (`object-fit: contain`)
  - the footer buttons and status items sit on top and fade out together (no QR, code, logo or credit, see the 2026-12-14 change)
  - when a phone holds the presenter screen sideways, the side-column buttons stay visible (they are
    outside the stage)
  - the turn-sideways message shows the title
- **Phones:**
  - the waiting card, as on a scoreboard
  - `next_pictures` is empty when the next item is an info page (no looking further ahead)
- **Report:** an info page is listed by its title only, in order, with no results section. Its picture is
  not embedded.
- **Terminal status:**
  - "question 3 of 10" uses the new count
  - on an info page it reads "info page: <title>"; on a scoreboard, "scoreboard"

## Left to the builder

- The exact fade (CSS opacity transition, timing, `pointer-events` while hidden). The first tap on a
  hidden button only shows the buttons and must not press it.
- Text page typography within the existing tokens (title as on question screens, text at a readable size,
  bullets with the theme accent).
- Samples:
  - add one text page and one picture page to `questions/sample.yaml` and its zh-TW copy only if it keeps
    them simple; otherwise put them in an existing sample that already has a `figures/` folder
  - make the picture with `tools/make_sample_figures.py` style self-made drawings
  - ask Samson before adding a new sample file to the skill's sample list
- Docs:
  - decisions.md Q54, with a note that it amends the "QR visible in every state" rule for picture pages
  - CLAUDE.md front-end constraints line
  - the question-file reference pages (en and zh-TW)
  - both user manuals
  - the changelog under `## Unreleased`
