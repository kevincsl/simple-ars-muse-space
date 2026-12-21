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
- Only PNG and JPEG. *(GIF added 2026-12-21, decisions.md Q68: a still GIF is treated like a PNG, an
  animated GIF is sent as it is, with a warning above 1 MB.)*
- On phones, a tap on any picture opens it full screen inside the page, with pinch zoom. It never opens a new tab.
- Phones load the **next** question's pictures ahead of time, so the pictures are already there when the presenter
  presses Next, without showing anything further ahead (Samson, 2026-12-12, see Early loading).
- **simple_ars shrinks large pictures itself** (Samson, 2026-12-12), in memory, so no teacher has to resize
  anything. The teacher's files are never changed. Rules under "Shrinking".
- `simple-ars --check` catches missing, wrong-type and oversized pictures, and reports what is shrunk and the total
  size phones will download.
- README and the website (both languages) say plainly that pictures cost bandwidth: simple_ars keeps each picture
  small, but every phone downloads every picture, so use fewer pictures or a fast network. That is the teacher's
  responsibility (Samson).

## Non-goals

- Pictures inside a sentence. The text says 「如圖」; the picture always goes in a fixed place.
- More than one picture per question or per option.
- SVG, WebP or other formats. (GIF was a non-goal here until 2026-12-21; reversed in decisions.md Q68.)
- Pictures on scoreboard items, or in typed answers.
- Cropping figures out of a PDF. That is the teacher's work for now (possibly a later skill feature).
- Changing, replacing or writing next to the teacher's picture files.
- A picture cache on disk. Shrinking runs at every start; add a cache only if start-up turns out slow.

## Anti-goals

- Tapping a picture to look closer must never count as a vote.
- A bigger phone page: still under 50 KB of code, one CSS, one JS module. Pictures are separate downloads.
- Any change for files without pictures: they serve byte-identical pages and the same API data.
- Opening another tab or window, or inserting HTML strings into the page.

## Approaches considered

- **A. Read every picture once at start, serve it from memory under a content-hash URL with an immutable cache
  header, like the theme logo (chosen).** `--check` and start-up catch problems before class; a phone never downloads
  the same file twice, even when a 題組 reuses one figure or the phone page reloads on the next question.
- Shrinking: done by simple_ars at start with **Pillow** (new dependency; Python's standard library cannot decode
  or encode JPEG/PNG). Chosen over relying on the skill or the teacher (Samson, 2026-12-12). Pillow is a required
  dependency, not optional, so a question file behaves the same on every computer.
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
file's first bytes are not a PNG or JPEG signature, an original file larger than 20 MB, a picture Pillow cannot
open (broken file, or over Pillow's pixel limit), `image:` on a scoreboard item, an option mapping without `image`,
more than one picture (e.g. a list) where one is allowed.

Warnings: a picture still over 300 KB after shrinking (rare). `--check` always prints one line with the total as
sent, e.g. `pictures: 38 files, 2.4 MB as sent (12 shrunk from 19.6 MB); every phone downloads these during the
quiz`, lists each shrunk picture (`figures/q49.png: 1.2 MB PNG 3000×2000 -> 96 KB PNG 1600×1067`), and warns when
the total as sent is over 10 MB.

### Shrinking

Done once per distinct file at start (and by `--check`), in memory; the original file is never touched.

1. A picture of **150 KB or less** is sent exactly as it is, PNG or JPEG, whatever its pixel size.
2. A **PNG over 150 KB** is scaled so its long side is at most 1600 px (never enlarged) and saved again as PNG,
   optimized, with a palette when it has few colors. If that is 150 KB or less, it stays PNG (crisp line
   drawings, the usual case for figures from review sheets).
3. Otherwise it becomes **JPEG**: transparent areas placed on white, quality 80, then 70 and 60 while still over
   150 KB, then the long side cut by 20% steps down to 800 px.
4. A **JPEG over 150 KB** goes through step 3 directly (scaled to at most 1600 px first). The EXIF orientation is
   applied first, so phone photos are not sideways.
5. The smaller of the original and the result is sent. If even the last step is over 300 KB, it is sent with a
   warning.

Width and height sent to the pages are those of the picture as sent.

### Server

- At start, each distinct picture file is read and shrunk once (see Shrinking); the bytes as sent are hashed
  (sha256, first 10 hex) and kept in memory with their type, width and height. Served at `/pic/<hash>.<png|jpg>` with `Cache-Control: public, max-age=31536000, immutable`,
  `X-Content-Type-Options: nosniff` and the right content type. Unknown names: 404.
- The question state sent to phones and the presenter gets, only when there are pictures:
  `image: {url, w, h}` on the question and `option_images: [ {url, w, h} | null, … ]`. Width and height let the
  pages reserve the right space before the picture arrives, so nothing jumps.
- `next_pictures`: the URLs of the next question's pictures (question picture and option pictures). The server sends
  it only when phones may load ahead (see Early loading); otherwise the key is absent. It is in `/api/current` (which the
  landing page polls) and in the question state. Phones never get URLs of any question further ahead.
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
- It copies the pictures as given; simple_ars shrinks them itself, so the skill needs no resizing tools.
- It puts pictures in a subfolder next to the question file (e.g. `figures/`) and runs `--check` when it can.
- **Where it can't write into the teacher's folders** (Claude Desktop chat, claude.ai, the downloaded skill zip), it
  returns **one zip** with the question file and its `figures/` folder, to be unzipped into
  `questions/`, so every path matches (Samson, 2026-12-12). In Claude Code it writes the files directly.
- Tells the teacher the `--check` picture line (when it can run it) and the bandwidth note.

### Docs, samples, website

- `docs/decisions.md`: Q42 with the rules above.
- Samples `questions/sample-pictures.yaml` (English) and `questions/sample-pictures.zh-TW.yaml` (Traditional
  Chinese): a short anonymous quiz with a question picture, picture-only options and one text-with-picture option,
  using a few small self-made line drawings in `questions/figures/` (never figures from the teachers' sheets).
  Added to the `.gitignore` allow-list and CLAUDE.md's sample list.
- README: a short "Pictures" section, with the bandwidth note.
- Website: the question-file reference pages (`site/question-file.html`, `site/zh-tw/question-file.html`) explain
  `image:` and option forms with the bandwidth note, and **say clearly that simple_ars shrinks large pictures by
  itself**: the rules in plain words (150 KB or less sent as is; bigger ones scaled to 1600 px, PNG kept when it
  stays small, else JPEG), that the teacher's files are never changed, and that `--check` shows what was shrunk
  (Samson, 2026-12-12: people won't know otherwise); the home pages get one line too. New screenshots of a picture
  question on the projector and a phone, and of the zoom view (`tools/site/screens.py`).
- `CHANGELOG.md` under Unreleased; CLAUDE.md status line.

## Left to the builder

- Exact tile and overlay CSS, sizes on the 1280×720 stage, and how mixed text/picture options line up.
- The pinch-zoom handler's details, as long as it stays small and needs no library.
- How the option label helper is threaded through `state.py`, CSV writing and the report.
