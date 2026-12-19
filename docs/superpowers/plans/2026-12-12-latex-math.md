# LaTeX math in question files — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With `math: true` in a question file, `$...$` inside titles, subtitles and options is drawn as real math
on the projector, phones, landing page and report, and `--check` catches broken LaTeX.

**Architecture:** A new `mathtext.py` splits strings into text/formula segments, converts formulas with
`latex2mathml`, and turns the MathML into an allow-listed JSON tree once at load time. The API keeps every plain
string and adds parallel `*_rich` fields only for math files. Each page builds the tree with `createElementNS`;
the report writes the same tree as escaped MathML.

**Tech Stack:** Python 3.12, `latex2mathml` (new), FastAPI, plain ES modules, pytest.

**Spec:** `docs/superpowers/specs/2026-12-12-latex-math-design.md`

## Global Constraints

- Phone page stays under 50 KB, one CSS + one JS module, no fonts, no CDN, no build step.
- No `innerHTML`, `outerHTML`, `insertAdjacentHTML` or `DOMParser` anywhere; DOM built node by node.
- Files without `math: true`: API JSON has no `_rich` keys and every page response is byte-identical to today.
- Plain strings (with raw LaTeX) stay the source for `answer:` matching, CSVs, logs, events and AI prompts.
- UI text English or Traditional Chinese (Taiwan) only. Shared docs and English samples English only.
- Never modify `docs/muse-space/`.
- One commit per task, plain-words subject (it becomes a changelog line), Claude attribution trailer. Never push.

## Review Focus

1. A Chinese sentence with a formula in the middle (`計算 $\lim_{x\to 2}\frac{x^2-4}{x-2}$ 為何？`): the text on
   both sides survives, spacing intact. → Task 1 `test_split_keeps_text_around_formula`.
2. A real dollar sign in a math file (`\$5`) and `$` in a non-math file stay text. → Task 1
   `test_escaped_dollar`, Task 2 `test_dollar_without_math_warns`.
3. `"\frac{1}{2}"` in double-quoted YAML becomes form feed + `rac` silently. → Task 2
   `test_double_quoted_backslash_warns`.
4. Own-result line on phones after Stop shows the right answer as math, not raw LaTeX. → Task 3
   `test_quiz_result_has_rich_answer`.
5. An option label that is a tall fraction still fits a bar row and the preview list on the 1280×720 stage. →
   Task 4 manual check step (no automated layout test in this repo).

---

### Task 1: `mathtext.py` — split, convert, allow-list

**Files:**
- Create: `src/simple_ars/mathtext.py`
- Modify: `pyproject.toml` (add `"latex2mathml>=3.77"` to `dependencies`; run `uv lock`)
- Test: `tests/test_mathtext.py`

**Interfaces:**
- Produces:
  - `class MathError(ValueError)` — message is plain English, names the problem (`"unclosed $"`,
    `"cannot read LaTeX: <formula>"`, `"unsupported MathML element <name>"`).
  - `Segment = dict` — either `{"t": str}` or `{"m": Node}`; `Node = list` shaped `[tag, attrs: dict[str,str],
    children: list[Node | str]]`.
  - `def rich(text: str) -> list[Segment]` — raises `MathError`. A string with no formula returns `[{"t": text}]`.
  - `def has_math(text: str) -> bool` — True if `text` has an unescaped `$`.
  - `def to_mathml(node: Node) -> str` — escaped MathML markup for the report.
  - `ALLOWED: dict[str, set[str]]` — element → allowed attributes.

- [ ] **Step 1: Write the failing tests** in `tests/test_mathtext.py`:

```python
from simple_ars.mathtext import MathError, has_math, rich, to_mathml
import pytest

def test_plain_text_is_one_segment():
    assert rich("Hello") == [{"t": "Hello"}]

def test_split_keeps_text_around_formula():
    segs = rich("計算極限值 $\\lim_{x\\to 2}\\frac{x^2-4}{x-2}$ 為何？")
    assert segs[0] == {"t": "計算極限值 "} and segs[2] == {"t": " 為何？"}
    assert segs[1]["m"][0] == "math"

def test_integral_converts():
    node = rich("$\\int_0^2 3x^2\\,dx$")[0]["m"]
    assert "msubsup" in repr(node)

def test_escaped_dollar():
    assert rich("Costs \\$5") == [{"t": "Costs $5"}]
    assert not has_math("Costs \\$5") and has_math("a $x$")

@pytest.mark.parametrize("bad", ["$x", "a $ b", "$\\frac{1}{$"])
def test_errors(bad):
    with pytest.raises(MathError):
        rich(bad)

def test_empty_formula_is_error():
    with pytest.raises(MathError):
        rich("$$")

def test_tree_has_only_allowed_elements_and_no_script_attrs():
    from simple_ars.mathtext import ALLOWED
    def walk(n):
        if isinstance(n, str): return
        tag, attrs, kids = n
        assert tag in ALLOWED and set(attrs) <= ALLOWED[tag]
        assert not any(a.startswith("on") or a == "href" for a in attrs)
        for k in kids: walk(k)
    walk(rich("$\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}$")[0]["m"])

def test_to_mathml_escapes_text():
    assert "&lt;" in to_mathml(["math", {}, [["mo", {}, ["<"]]]])
```

- [ ] **Step 2: Run** `uv run pytest tests/test_mathtext.py -v` — expect FAIL (module missing).

- [ ] **Step 3: Implement.** Scan characters: `\$` → literal `$` in text; `$…$` → formula (no nesting, `$$`
  empty → error, unclosed → error). Convert with `latex2mathml.converter.convert(latex)`; catch any exception
  from it as `MathError("cannot read LaTeX: …")`. Parse the result with `xml.etree.ElementTree.fromstring`, strip
  the MathML namespace, and build `[tag, attrs, children]` keeping `.text`/`.tail` as string children in order.
  Allow-list: MathML Core elements (`math mrow mi mn mo ms mtext mspace msub msup msubsup munder mover
  munderover mfrac msqrt mroot mtable mtr mtd mstyle mpadded mphantom merror semantics annotation`) and
  attributes (`display mathvariant stretchy fence separator lspace rspace minsize maxsize movablelimits
  accent accentunder linethickness columnalign rowalign columnspacing rowspacing displaystyle scriptlevel width
  height depth`); anything else → `MathError("unsupported MathML element …")`, unknown attributes dropped
  silently. `math` root always gets `display="inline"`. `to_mathml` uses `xml.sax.saxutils.escape`/`quoteattr`.

- [ ] **Step 4: Run** `uv run pytest tests/test_mathtext.py -v` — expect PASS. If a needed element from the
  examples is rejected, add it to `ALLOWED` only if it is in MathML Core.

- [ ] **Step 5: Commit** — `git commit -m "Formulas: turn $...$ LaTeX in question text into MathML (new latex2mathml dependency)"`

---

### Task 2: `math:` key in question files and `--check`

**Files:**
- Modify: `src/simple_ars/questions.py` (`TOP_KEYS`, `QuestionFile`, `parse_questions`)
- Test: `tests/test_questions.py`

**Interfaces:**
- Consumes: `rich`, `has_math`, `MathError` (Task 1).
- Produces: `QuestionFile.math: bool = False`; `QuestionFile.rich: dict[str, list[Segment]]` — maps each
  distinct question-file string (talk title/subtitle, question titles/subtitles, options) to its segments;
  empty dict when `math` is false. Helper `QuestionFile.rich_of(text: str) -> list[Segment] | None`
  (None when math is off).

- [ ] **Step 1: Write failing tests** in `tests/test_questions.py`:
  - `test_math_off_by_default` — a minimal file: `qf.math is False`, `qf.rich == {}`.
  - `test_math_file_builds_rich` — `math: true`, title `'Area $\pi r^2$'` (single-quoted YAML):
    `qf.rich_of(qf.questions[0].title)[1]["m"][0] == "math"`.
  - `test_math_error_names_question` — `math: true`, option `'$\frac{1}{$'`: `QuestionFileError`, message
    contains `"question 1"` (match the existing label format) and `"option 1"`.
  - `test_dollar_without_math_warns` — no `math:`, title `'Pay $5 or $6'`: loads, a warning contains
    `"math: true"`.
  - `test_double_quoted_backslash_warns` — `math: true`, title written `"$\frac{1}{2}$"` in double quotes:
    a warning contains `"single quotes"`. (Detect control characters `\f \b \a \v \t` inside a `$…$` or any
    `\x0c`/`\x08`/`\x07`/`\x0b` in a math file's strings.)
  - `test_math_must_be_bool` — `math: yes` → error `"math: must be true or false"`.
  - `test_answer_text_matches_raw_latex` — `math: true`, options `['$\frac12$', '$2$']`, `answer: '$2$'` →
    `answer == 1`.

- [ ] **Step 2: Run** `uv run pytest tests/test_questions.py -v` — new tests FAIL.

- [ ] **Step 3: Implement.** Add `"math"` to `TOP_KEYS`; read it like other booleans; after the questions parse,
  if math is on, call `rich()` on every string and collect `MathError`s as errors labeled like existing ones
  (`question N (id): title|subtitle|option K: <msg>`). If math is off, warn once per file when any of those
  strings `has_math` (`"$ found in <where>: add math: true at the top to show it as a formula"`).

- [ ] **Step 4: Run** `uv run pytest tests/test_questions.py -v` and `uv run simple-ars --check
  questions/sample-quiz.yaml` — PASS, and the sample prints the same OK line as before.

- [ ] **Step 5: Commit** — `git commit -m "Question files: math: true turns on formulas; --check reports broken LaTeX"`

---

### Task 3: `_rich` fields in the API and the own result

**Files:**
- Modify: `src/simple_ars/app.py` (`/api/meta`, `/api/q/{token}/state`, `presenter_payload`),
  `src/simple_ars/state.py` (`Engine.quiz_result`)
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `QuestionFile.math`, `QuestionFile.rich_of` (Task 2).
- Produces (JSON, only when `qfile.math`): `title_rich`, `subtitle_rich` next to `title`/`subtitle` in
  `/api/meta`, `question`, and `title_page`; `options_rich: list[list[Segment]]` next to `options`;
  `you.answer_rich` next to `you.answer`. Subtitle keys only when the subtitle is non-empty.

- [ ] **Step 1: Write failing tests** in `tests/test_api.py`, with a fixture that builds an engine from a math
  file (follow `themed_engine`'s pattern with `replace(qfile, ...)` or parse a small YAML):
  - `test_no_rich_keys_without_math` — on the default engine, `"_rich"` does not appear in the JSON text of
    `/api/meta`, the phone state, and presenter state (title page and a question).
  - `test_rich_fields_with_math` — phone state `question.title_rich[1]["m"][0] == "math"` and
    `len(question.options_rich) == len(question.options)`; same on presenter state and `/api/meta`.
  - `test_quiz_result_has_rich_answer` — math quiz: vote, Stop, phone state `you.answer_rich` is a segment list
    and `you.answer` is still the raw string.
  - `test_pages_unchanged_without_math` — `/`, `/present?key=…` and a question page bodies equal the static
    files as served before (compare against reading the files the same way `page()` does).

- [ ] **Step 2: Run** `uv run pytest tests/test_api.py -v` — new tests FAIL.

- [ ] **Step 3: Implement.** One helper in `app.py`, `def _with_rich(qf, d: dict, *keys) -> dict` that adds
  `<key>_rich` for each non-empty string key when `qf.math`. For options, add `options_rich` the same way. In
  `quiz_result`, add `answer_rich` when `self.qfile.math`.

- [ ] **Step 4: Run** `uv run pytest -q` — all PASS.

- [ ] **Step 5: Commit** — `git commit -m "Phones and the presenter page get formulas as MathML data in math files"`

---

### Task 4: Draw formulas on the presenter, phone and landing pages

**Files:**
- Modify: `src/simple_ars/static/present.js`, `audience.js`, `landing.js`, `app.css`, `audience.css`
- Test: `tests/test_api.py` (size guard), manual browser check

**Interfaces:**
- Consumes: the `_rich` fields (Task 3).
- Produces in each JS file (inline, one module per page): `function richInto(node, segs, plain)` — clears
  `node`, appends text nodes and math built by `mathNode(tree)` via
  `document.createElementNS("http://www.w3.org/1998/Math/MathML", tag)` and `setAttribute`; when `segs` is
  missing, sets `node.textContent = plain`.

- [ ] **Step 1: Write failing test** `test_audience_page_stays_small` in `tests/test_api.py`: sum of
  `audience.html` + `audience.css` + `audience.js` bytes `< 50_000`; and `test_no_html_parsing_in_static`: none of
  `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `DOMParser` occurs in any `static/*.js`. (The second passes
  today; it guards this task.)

- [ ] **Step 2: Run** them — size test passes now; keep both green through the task.

- [ ] **Step 3: Implement.** Replace each text placement of question-file strings with `richInto`:
  present.js title page (`tp.title`, `tp.subtitle`), question title/subtitle, idle/reading preview options,
  hidden-results option list, bar labels (`lab.title` tooltip stays the plain string); scoreboard title/subtitle;
  audience.js title, subtitle, option buttons (enabled and grayed), and the `you_wrong` line: split the UI
  template at `{answer}` and put `richInto` output in its place when `you.answer_rich` exists; landing.js title.
  `document.title` stays the plain string. Include the `_rich` values in each page's redraw key (`k`) so a hot
  reload redraws. CSS (both files): `math { font-size: 1em; }` and `math { white-space: nowrap; }` plus a
  `line-height` on option and bar rows so a fraction doesn't push rows apart.

- [ ] **Step 4: Manual check.** Write `questions/scratch-math.yaml` (ignored by git) with both spec examples,
  run `uv run simple-ars questions/scratch-math.yaml --no-tunnel`, open the presenter page and a phone-sized
  window (Chrome and Safari). Check: title with formula, every option state (idle, voting, hidden results,
  stopped with bars, correct mark), the phone's own-result line, the landing title. A tall fraction must not
  overflow a bar row or the 1280×720 stage. Then the same file without `math: true` looks as before.

- [ ] **Step 5: Run** `uv run pytest -q` — all PASS.

- [ ] **Step 6: Commit** — `git commit -m "Formulas show as math on the projector, phones and the landing page"`

---

### Task 5: Formulas in the report

**Files:**
- Modify: `src/simple_ars/report.py` (`Run`, `load_run`, `render_html`)
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `QuestionFile.rich_of` (Task 2), `to_mathml` (Task 1).
- Produces: `def R(run: Run, text: str) -> str` in `report.py` — escaped HTML for `text`, with formulas as
  MathML when the run's question file has math; otherwise identical to `E(text)`.

- [ ] **Step 1: Write failing tests** in `tests/test_report.py` (reuse its run-folder fixture with a math question
  file): `test_report_draws_math` — `render_html(run)` contains `<math` in the question heading and the option bar
  label; `test_report_without_math_unchanged` — for a non-math run, output equals output from the current code for
  the same run (snapshot by computing with `E` path; simplest: assert `"<math" not in html` and the title is
  escaped as before).

- [ ] **Step 2: Run** `uv run pytest tests/test_report.py -v` — FAIL.

- [ ] **Step 3: Implement.** Keep the loaded `qfile` (or just its `rich` map) on `Run`; use `R` for the cover
  title/subtitle, question headings, subtitles and option labels in `_bars`. The overview list's truncated
  `r.title[:58]` stays plain text (a cut formula can't be drawn). Add `math{font-size:1em}` to the report CSS.

- [ ] **Step 4: Run** `uv run pytest -q` — PASS. Then make a report from the Task 4 scratch run
  (`uv run simple-ars-report runs/<ts> --no-ai`) and look at the PDF: formulas drawn.

- [ ] **Step 5: Commit** — `git commit -m "Reports show formulas from math question files"`

---

### Task 6: Math sample quizzes, docs, skill

**Files:**
- Create: `questions/sample-math.yaml`, `questions/sample-math.zh-TW.yaml`
- Modify: `.gitignore`, `tools/pack_skill.py` (`SAMPLES`), `tests/test_questions.py`,
  `.claude/skills/make-ars-questions/rules.md` (+ `SKILL.md` if it lists keys), `docs/decisions.md` (Q41),
  `docs/user-manual.md` §2 (new "Formulas" part) and §4 Quiz questions (one line), headers of the other
  sample files (one line each on `math:`), `CLAUDE.md` (status line + sample list), `CHANGELOG.md`
  (`## Unreleased`: one hand-written line)
- Test: `tests/test_questions.py`, `tests/test_pack_skill.py`, `tests/test_make_ars_questions_skill.py`

**Interfaces:**
- Consumes: everything above.

- [ ] **Step 1: Write failing test** `test_math_sample_loads` parametrized over both files: loads with no warnings,
  `qf.math is True`, `qf.has_quiz`, every question has `answer`, and at least one title has text both before and
  after a formula. Existing `test_every_sample_says_what_it_is_for` will cover the header.

- [ ] **Step 2: Write the samples.** Anonymous quiz, `language: en` / `language: zh-TW`, `math: true`, about five
  calculus questions in the teacher's style: the limit and the integral from the spec, a derivative, a
  sentence with a formula in the middle ("What is this equation describing: $…$ ?"), one with formula options.
  Formulas in single-quoted or plain YAML. Header like `sample-quiz.yaml`: what it is for, copy/run lines, every
  key explained in its own language, plus `math:` (how `$…$` and `\$` work, single quotes, `--check`). The zh-TW
  file in Traditional Chinese (Taiwan) wording.

- [ ] **Step 3: Wire up.** Add both to `.gitignore` allow-list and `pack_skill.SAMPLES` (update its docstring
  count); fix any test that counts samples. Skill `rules.md`: `math: true` key, quoting rule, the two new files in
  the sample table, and "offer math: true when the questions have formulas". decisions.md Q41: what, how
  (approach A, opt-in, `\$`, plain strings stay the source of truth), why, and rejected B/C. User manual: the
  formula section with one example and the quoting warning. Do not touch `docs/muse-space/`.

- [ ] **Step 4: Run** `uv run pytest -q` and `uv run simple-ars --check questions/sample-math.yaml` and
  `--check questions/sample-math.zh-TW.yaml` — PASS, OK lines with no warnings.

- [ ] **Step 5: Commit** — `git commit -m "Math sample quizzes in English and Chinese; docs and the question-writing skill know math: true"`

---

### Task 7: Real-device check (Samson)

- [ ] Run `uv run simple-ars questions/sample-math.zh-TW.yaml --no-tunnel` and open it on an iPhone and an Android
  phone on the same Wi-Fi, and on the projector. Note any formula that looks wrong or plain. Fixes from this go
  back through Task 4's CSS; nothing ships to a release before this check.
