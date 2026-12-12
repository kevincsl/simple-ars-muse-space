# Pictures in questions and options — design

Date: 2026-12-12. Status: approved by Samson, 2026-12-12.

## Why

Teachers want to run their paper review sheets as a live quiz. Two real examples, Taiwanese junior-high science
review sheets (第六單元 力與壓力, 161 questions; 第四章 電與電路, 156 questions), show what that needs:

- About a third of the questions point to a figure: 「如圖」, 「右圖」, 「下圖」. The figure always sits next to the
  question, never inside a sentence. Some figures are shared by a group of questions (題組, e.g. Q63–68).
- Many questions have options that are only pictures, labelled (A)–(D): four circuit diagrams, four dam cross-sections,
  four meter-wiring diagrams. Some options are text, a few would be text plus a picture.
- The figures are small line drawings with small labels and meter needles that students must read. One is a photo.

Students read the pictures **on their phones** (Samson, 2026-12-12), so phones must show them readably.

## Goals

- A question (choice or text) can have **one** optional picture.
- Each choice option can be text only, a picture only, or text with a picture: **one** picture per option at most.
- Only PNG and JPEG.
- On phones, a tap on any picture opens it full screen inside the page, with pinch zoom. It never opens a new tab.
- Phones load the **next** question's pictures ahead of time, so the pictures are already there when the presenter
  presses Next, without showing anything further ahead (Samson, 2026-12-12, see Early loading).
- `simple-ars --check` catches missing, wrong-type and oversized pictures, and reports the total picture weight.
- The `/make-ars-questions` skill shrinks pictures when it writes a question file.
- README and the website (both languages) say plainly that pictures cost bandwidth: make them small or use a fast
  network. That is the teacher's responsibility (Samson).

## Non-goals

- Pictures inside a sentence. The text says 「如圖」; the picture always goes in a fixed place.
- More than one picture per question or per option.
- SVG, GIF, WebP or other formats.
- Pictures on scoreboard items, or in typed answers.
- Cropping figures out of a PDF. That is the teacher's work for now (possibly a later skill feature).
- Resizing pictures on the server. The server only checks and serves what it is given.

## Anti-goals

- Tapping a picture to look closer must never count as a vote.
- A bigger phone page: still under 50 KB of code, one CSS, one JS module. Pictures are separate downloads.
- Any change for files without pictures: they serve byte-identical pages and the same API data.
- Opening another tab or window, or inserting HTML strings into the page.

## Approaches considered

- **A. Read every picture once at start, serve it from memory under a content-hash URL with an immutable cache
  header, like the theme logo (chosen).** `--check` and start-up catch problems before class; a phone never downloads
  the same file twice, even when a 題組 reuses one figure or the phone page reloads on the next question.
- B. Serve the files from disk on each request. No start-up memory, but no free caching, no early check, and a file
  edited during the talk would change under the audience. Rejected.
- Zoom in a new tab or the browser's own image viewer: ruled out by the phone-page rules and by Samson (a new tab
  makes voting harder and invites mistakes). Zoom stays inside the page.

## Design

### Question file

```yaml
- id: dam
  type: choice
  title: "下列哪一個圖，可表示水壩內壁所受水壓力的大小和方向？"
  image: figures/ch6/q49.png             # optional, one per question (choice or text)
  options:
    - image: figures/ch6/q49-a.png        # picture only: shown as "A"
    - "none of all"                       # text only, as today
    - {text: "maybe", image: figures/ch6/q49-c.png}   # text with a picture
  answer: 1
```

- `image:` on a question: a path to a `.png`, `.jpg` or `.jpeg` file.
- An option is either a string (as today) or a mapping with `image` and optional `text`. Other keys are an error.
- Paths follow the logo rule: relative to the question file's folder, any subfolders; absolute and `~` paths work.
- **Letters.** When any option of a question has a picture, every option of that question is shown with its letter
  A, B, C… (projector, phones, results, own result). A picture-only option's text form is its letter: that is what
  answers.csv, sessions.csv, logs, the report and AI prompts see. Questions without option pictures look as today.
- `answer:` can point to a picture-only option only by number. Matching by text works for options that have text;
  `--check` explains this if someone writes text that matches no option.
- Works together with `math: true`: option text and titles may still contain formulas.

### Checks (load and `--check`)

Errors (with the question number and the path): file not found, not a file, extension not `.png/.jpg/.jpeg`, the
file's first bytes are not a PNG or JPEG signature, larger than 2 MB, `image:` on a scoreboard item, an option
mapping without `image`, more than one picture (e.g. a list) where one is allowed.

Warnings: a picture over 300 KB; a picture whose long side is over 2000 px (width and height are read from the
PNG/JPEG header with the standard library, no new dependency). `--check` always prints one line with the total, e.g.
`pictures: 38 files, 3.1 MB; every phone downloads these during the quiz`, and warns when the total is over 10 MB.

### Server

- At start, each distinct picture file is read once, hashed (sha256, first 10 hex) and kept in memory with its type,
  width and height. Served at `/pic/<hash>.<png|jpg>` with `Cache-Control: public, max-age=31536000, immutable`,
  `X-Content-Type-Options: nosniff` and the right content type. Unknown names: 404.
- The question state sent to phones and the presenter gets, only when there are pictures:
  `image: {url, w, h}` on the question and `option_images: [ {url, w, h} | null, … ]`. Width and height let the
  pages reserve the right space before the picture arrives, so nothing jumps.
- `next_pictures`: the URLs of the next question's pictures (question picture and option pictures). The server sends
  it only when phones may load ahead (see Early loading); otherwise the key is absent. It is in `/api/current` and
  `/api/meta` for the landing page and in the question state. Phones never get URLs of any question further ahead.
  Files without pictures get no new keys.
- `--resume` re-reads the pictures from the question file as it is now.

### Phones (audience.js, landing.js)

- **Question picture** under the title, full width, at most about 40% of the screen height, kept in proportion.
- **Picture options** in a 2-column grid: letter, picture, and text if any. Text-only options in the same question
  use the same tiles. The vote is given by tapping the tile's letter/text area or the tile outside the picture;
  tapping the **picture itself opens the zoom view** and never selects or sends a vote.
- **Zoom view**: an overlay over the whole page with the picture fitted to the screen, pinch zoom and pan (a small
  pointer-events handler; the page itself does not zoom), and one obvious close control ("Close" / 「關閉」 from the
  UI strings). Tap outside the picture or the close control to close. While it is open, the page keeps polling;
  if the presenter moves on, the overlay closes with the page.
- **Early loading** (Samson, 2026-12-12): one question ahead, never more.
  - On the title page, phones load Q1's pictures.
  - On a question, phones load that question's own pictures first. When its vote is **stopped**, they load the next
    question's pictures. While voting is open, nothing else is downloaded, so votes don't share the connection with
    downloads, and nobody sees the next options while still answering. A scoreboard item has no vote, so the
    next question's pictures load at once.
  - If the presenter jumps (e.g. to Q7), Q7's pictures load first, as the page needs them; Q8's load when Q7's vote
    is stopped.
  - The server decides: `next_pictures` is only sent on the title page, when the current question is Stopped, or on a
    scoreboard item. Phones load the list one picture at a time, pause while `document.hidden`, and rely on the
    browser cache (content-hash URLs) when they move to the next page with `location.replace`.
- The own quiz result after Stop shows the correct option's letter (and its text if any).

### Projector (present.js, app.css)

- Question picture to the right of the title, fitted into its box. Picture options appear in the option tiles with
  their letters. In results, each bar shows the letter and a small copy of its picture.
- Everything fits the fixed 1280×720 stage without scrolling; the QR code stays visible. The presenter page also
  loads every picture at start (it runs on the laptop and is never seen by the audience).

### Report

`report.py` shows the question picture and option pictures (small) next to each result, embedded in the HTML as
data URLs read from the question file, so the PDF stands alone. If a picture can no longer be read, the letter is
shown alone.

### Skill: `/make-ars-questions`

- Learns `image:` and the three option forms, and the letter and `answer:`-by-number rules.
- When pictures are given, it shrinks them before writing the file: long side at most 1600 px; PNG for line drawings
  (reduce colours where possible), JPEG about quality 80 for photos; aim under 150 KB each (Samson). It uses what the platform
  has (Python with Pillow, or `sips` on macOS); if nothing can resize, it says so and leaves the files as they are.
- It puts pictures in a subfolder next to the question file (e.g. `figures/`) and runs `--check` when it can.
- **Where it can't write into the teacher's folders** (Claude Desktop chat, claude.ai, the downloaded skill zip), it
  returns **one zip** with the question file and its `figures/` folder of shrunk pictures, to be unzipped into
  `questions/`, so every path matches (Samson, 2026-12-12). In Claude Code it writes the files directly.
- Tells the teacher the total size and the bandwidth note.

### Docs, samples, website

- `docs/decisions.md`: Q42 with the rules above.
- Samples `questions/sample-pictures.yaml` (English) and `questions/sample-pictures.zh-TW.yaml` (Traditional
  Chinese): a short anonymous quiz with a question picture, picture-only options and one text-with-picture option,
  using a few small self-made line drawings in `questions/figures/` (never figures from the teachers' sheets).
  Added to the `.gitignore` allow-list and CLAUDE.md's sample list.
- README: a short "Pictures" section, with the bandwidth note.
- Website: the question-file reference pages (`site/question-file.html`, `site/zh-tw/question-file.html`) explain
  `image:` and option forms with the bandwidth note; the home pages get one line too. New screenshots of a picture
  question on the projector and a phone, and of the zoom view (`tools/site/screens.py`).
- `CHANGELOG.md` under Unreleased; CLAUDE.md status line.

## Left to the builder

- Exact tile and overlay CSS, sizes on the 1280×720 stage, and how mixed text/picture options line up.
- The pinch-zoom handler's details, as long as it stays small and needs no library.
- How the option label helper is threaded through `state.py`, CSV writing and the report.
