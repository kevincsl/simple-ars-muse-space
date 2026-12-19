# Welcome card: language and sample sets (2026-12-15)

Short design, agreed with Samson on 2026-12-15.

## Why

A new console starts with an empty question-set list, although the unzipped package already holds every
simple-ars sample (`app/questions/sample*.yaml`, with `figures/` and `logos/`). Teachers should be able to start
from the samples without knowing where those files are, and should pick the interface language on purpose.

## Goals

- First start: ask the interface language, then whether to add the sample sets.
- "Yes" adds every sample in the chosen language only: English → the plain `sample*.yaml` files,
  中文 → the `sample*.zh-TW.yaml` files. Never both.
- A teacher who missed it gets the sample question again on a later start, without reinstalling.

## Non-goals

- No import-samples button in Settings or anywhere else (Samson: a teacher who missed the card would not
  find it there either).
- No downloading from GitHub.
- No Simplified Chinese.

## Behaviour

Welcome card, inside the console page (not a browser dialog):

- **Step 1, language** (only while `ui_language` is not saved): English / 中文, pre-selected from the browser
  language. Saved through the same path as the header menu (`POST /api/settings` `ui_language`).
- **Step 2, samples**: shown on the first start, and on every later start of the console (each run of the
  start file; reloading the page in the same run does not ask again) while the set list is empty and the
  teacher has not chosen "Don't ask again". Three buttons:
  - **Add the samples**: copies the samples of the interface language into the set list.
  - **Not now**: hides the card until the next start.
  - **Don't ask again**: saved in `settings.json`; the sample question never shows again.
- A teacher with at least one set is never asked.

Adding the samples:

- Source: the `questions/` folder of the simple-ars installation the console runs on (in the teacher zip,
  `app/questions/`), located from the installed `simple_ars` package. No network. If that folder or its
  samples are missing, step 2 is not shown.
- Each sample goes through the console's existing import code (`bundle.import_file`), with its pictures
  (`figures/<sample>/`) and logo (`logos/`), so it lands as a normal set and is checked like any import.
- A sample whose title already matches a set in the list is skipped (no duplicates).
- The samples' YAML comments are not kept once edited, as with any import; no notice is shown for that here.

## Wording: 中文

- Console interface: the language menu and the welcome card say **中文** (was 繁體中文), matching the website.
- Teacher-facing pages (the console quick starts on the site, both languages): name the menu choice 中文,
  with no explanation.
- Design and spec documents (`console/docs/design.md`, `plan.md`, `testing.md`, this file): note that
  中文 in the interface means Traditional Chinese (繁體中文, `zh-TW`). In the console interface, `zh-TW`
  continues to be the code.

## Approaches considered

- **Copy from the local `questions/` folder (chosen):** works offline, and the samples always match the
  engine version in the same package.
- Download from GitHub: needs the internet, and the samples could be newer than the installed engine.
- A separate first-run page: more screens for the same two questions.
- When to ask again: once ever (a teacher who missed it can't get it back), once per unzipped copy (asks
  again after every update), or on every start while the list is empty (chosen), plus "Don't ask again"
  (Samson).

## Left to the builder

- Exact card layout and wording (both languages, plain, in the console's existing style).
- How "asked this start" is remembered (in memory in the console process is enough).
- Tests: which files are picked per language, title skip, pictures/logo copied, card shown/hidden by
  empty list, setting and per-start flag; a step in `tools/ui_check.py`; testing.md checklist lines.
