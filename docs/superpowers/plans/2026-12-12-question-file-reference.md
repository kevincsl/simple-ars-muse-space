# Question file reference page — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One bilingual web reference for every question-file key; sample headers shrink to ~6 lines that link to it.

**Architecture:** Two static pages in `site/` (served by the existing Pages workflow), written from the current
sample headers and user-manual §2, checked against `questions.py`/`theme.py`. Tests pin that the pages cover every
key and that every sample links to the page in its language.

**Tech Stack:** Static HTML + existing `site/style.css`; pytest.

**Spec:** `docs/superpowers/specs/2026-12-12-question-file-reference-design.md`

## Global Constraints

- URLs: `https://samsonchen.github.io/simple-ars/question-file.html` (en) and
  `https://samsonchen.github.io/simple-ars/zh-tw/question-file.html` (zh-TW).
- Traditional Chinese (Taiwan) only on the Chinese page and zh-TW samples; English only in shared docs and English
  samples. No money amounts. No group labels for people.
- No CDN, no JS needed on the reference pages; reuse `site/style.css` (add rules there only if needed).
- Never modify `docs/muse-space/`. Stage files by name (never `git commit -a`: muse-space has unrelated edits).
- One commit per task, plain-words subject, Claude trailer. Never push.

## Review Focus

1. A key documented differently on the page than the code does (limits: title 1–200, options 2–8 × 1–80,
   time_limit 5–600 / read 0–60, code 4 digits quoted, name 1–20, logo ≤ 1 MB) → Task 1 step: cross-check list.
2. A zh-TW sample linking to the English page (or the reverse) → Task 2 `test_sample_header_links_reference`.
3. The language switch on a reference page going to the other home page instead of the other reference → Task 1
   manual check.
4. Anchors used in links that don't exist on the page → Task 1 `test_reference_anchor_links_exist`.
5. A sample header losing the "what it is for" line → existing `test_every_sample_says_what_it_is_for`.

---

### Task 1: The two reference pages

**Files:**
- Create: `site/question-file.html`, `site/zh-tw/question-file.html`
- Modify: `site/style.css` (only if the key sections need a rule), `site/index.html`, `site/zh-tw/index.html`
  (a link in the `#make-ars-questions` section)
- Test: `tests/test_site.py` (new)

**Interfaces:**
- Produces: anchors `#title #subtitle #code #language #audience #theme #math #questions #id #type #options
  #hide-results #answer #time-limit #sort-answers #samples #mistakes` on both pages (same ids in both languages).

- [ ] **Step 1: Write failing tests** in `tests/test_site.py`:
  - `test_reference_pages_mention_every_key` — for both pages, every name in
    `TOP_KEYS | QUESTION_KEYS | THEME_KEYS | set(FONTS)` appears inside `<code>` (`f"<code>{k}</code>"` or as the
    key in a YAML example `f"{k}:"`).
  - `test_reference_anchor_links_exist` — every `href="#x"` on each page has a matching `id="x"`.
  - `test_reference_pages_link_each_other` — the en page has `hreflang="zh-Hant-TW"` link to
    `zh-tw/question-file.html`; the zh page links `../question-file.html`.
  - `test_home_pages_link_reference` — `site/index.html` contains `question-file.html`,
    `site/zh-tw/index.html` contains `question-file.html`.
- [ ] **Step 2: Run** `uv run pytest tests/test_site.py -q` — FAIL (pages missing).
- [ ] **Step 3: Write the pages.** Header/nav like the home page (brand links back to `./` or `../`), sections in
  the spec's order. For each key: one-sentence purpose, a values line, a tiny YAML example, and its `--check`
  messages (copy the exact message text from `questions.py`, `theme.py`, `mathtext.py`). Cross-check every limit
  against the code before writing it. The Chinese page in natural zh-TW wording. Samples section links each file on
  GitHub (`https://github.com/samsonchen/simple-ars/blob/main/questions/<file>`).
- [ ] **Step 4: Run** `uv run pytest tests/test_site.py -q` — PASS. Open both pages in Chrome (file URL), check
  layout on desktop and a 390 px width, and that the language switch lands on the other reference page.
- [ ] **Step 5: Commit** — "Website: a question-file reference page in English and Chinese, with every key explained"

### Task 2: Short sample headers, manual, skill

**Files:**
- Modify: all ten `questions/sample*.yaml`, `docs/user-manual.md` §2, `.claude/skills/make-ars-questions/rules.md`,
  `tests/test_questions.py`, CLAUDE.md (the "Each sample file's header explains every key" sentence)
- Test: `tests/test_questions.py`

- [ ] **Step 1: Tests.** Remove `test_every_sample_header_explains_every_key`. Add
  `test_sample_header_links_reference`: for each `questions/sample*.yaml`, the leading comment block contains the
  zh-tw URL if the name ends in `.zh-TW.yaml`, otherwise the English URL, and not the other one; and the block is at
  most 10 lines.
- [ ] **Step 2: Run** — FAIL (headers are long and have no URL).
- [ ] **Step 3: Rewrite headers.** Keep the first lines that say what the sample is for and the copy/run lines; add
  the `--check` line and "Every key explained: <URL>" / 「每個設定的說明：<URL>」. Delete the long key list. Keep
  body comments. Manual §2: keep the skill instructions, the sample list and the short example; replace the key
  tables and the theme/math detail with a link to the English page (keep anything that is about using the app rather
  than a key). rules.md: one line under the key table pointing people to both URLs. CLAUDE.md: replace "Each sample
  file's header explains every question-file key in its own language" with "Every question-file key is explained on
  the website's question-file reference pages (site/question-file.html, site/zh-tw/question-file.html); sample headers
  only link there."
- [ ] **Step 4: Run** `uv run pytest -q` and `uv run simple-ars --check` on all ten samples — PASS, no warnings.
- [ ] **Step 5: Commit** — "Sample question files: short headers that link to the question-file reference page"
