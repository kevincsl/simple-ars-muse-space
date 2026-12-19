# Question file reference page — design

Date: 2026-12-12. Status: approved by Samson, 2026-12-12 (published together with the math feature).

## Why

Every sample question file (`questions/sample*.yaml`, ten files in two languages) carries a 66–75 line comment
header that explains every key. Each new key (most recently `math:`) means editing all ten headers in step, and
the same reference also lives in `docs/user-manual.md` §2. It is hard to maintain and easy to let drift. Samson:
move the explanation to one place with a better format, in both languages, because explaining the question file
well matters.

## Goals

- One reference for every question-file key, in English and Traditional Chinese (Taiwan), easy to read: a section
  per key with what it does, allowed values, a short YAML example, and the common `--check` messages.
- Sample headers shrink to about six lines and point to the reference in their own language.
- Adding a key later means editing two pages (and the skill's `rules.md`), not ten files.

## Non-goals

- No change to what the keys do, to the skill's behavior, or to `docs/muse-space/`.
- No rewrite of the rest of the website or the README beyond adding links.

## Approaches considered

- **A. Website pages (chosen by Samson).** `site/question-file.html` and `site/zh-tw/question-file.html`,
  published by the existing Pages workflow. Both languages, real tables and examples, stable URLs.
- B. Keep it in `docs/user-manual.md` §2 and link there. Rejected: English only, so Chinese samples would point to
  an English page.

## Design

**Pages.** `site/question-file.html` (English) and `site/zh-tw/question-file.html` (Traditional Chinese), same header,
`style.css` and language switch as the home pages (the switch goes to the other language's reference page). Public
URLs: `https://samsonchen.github.io/simple-ars/question-file.html` and
`https://samsonchen.github.io/simple-ars/zh-tw/question-file.html`.

Content, in this order, each key with its own anchor (`#title`, `#code`, `#math`, `#time-limit`, …):
1. A minimal complete file, and the `--check` command.
2. Top-level keys: `title`, `subtitle`, `code`, `language`, `audience`, `theme` (with `accent`, `background`,
   `text`, `font`, `logo` and the color warnings), `math`, `questions`.
3. Question keys: `id`, `type` (`choice`, `text`, `scoreboard`), `title`, `subtitle`, `options`, `hide_results`,
   `answer`, `time_limit` (one number, `[read, answer]`, speed round), `sort_answers`.
4. The samples: which file is for what (talk, party, quiz, pop-culture quiz night, math), linking to each on GitHub.
5. Common mistakes and the messages `--check` prints for them.

The content comes from the current sample headers and user-manual §2, merged and checked against `questions.py`
and `theme.py`. Each page is written in its own language (not a word-for-word translation where that reads badly).

**Sample headers.** Each sample keeps: one or two lines on what it is for; the copy, run and `--check` commands;
and the line "Every key explained: <URL>" (the zh-TW files use the Chinese URL and Chinese wording). The short
comments next to keys in the body stay.

**Links to the pages.** The home pages link to the reference from the "Make questions" section (both languages).
`docs/user-manual.md` §2 keeps how to write a file (the skill, the samples, a short example) and replaces its key
tables and the theme and math details with a link to the English reference. The skill's `rules.md` keeps its own
key reference (the skill must work offline from the zip) and mentions the URLs for people who want to read more.

**Tests.**
- Remove `test_every_sample_header_explains_every_key` (added on 2026-12-12).
- New: every sample's header has the reference URL for its language (`.zh-TW.yaml` → the zh-tw URL).
- New: each reference page mentions every key in `TOP_KEYS`, `QUESTION_KEYS`, the theme keys and the font names.
- Existing tests that read sample headers (`test_every_sample_says_what_it_is_for`) stay.

**Timing.** Done now, including `math`, which is on main. This is separate from the math feature's README/website
update, which still waits until Samson calls the feature final; the reference page only documents keys.

## Left to the builder

- Page layout details within the existing site style.
- Whether `docs/questions.sample.yaml` gets the short header too (it is the design-doc sample, not a user sample).
- Re-running site screenshots is not needed: the new pages have no app screenshots.
