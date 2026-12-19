# LaTeX math in question files — design

Date: 2026-12-12. Status: approved by Samson, 2026-12-12.

## Why

A math teacher wants to run a calculus quiz with simple_ars. The questions mix Chinese text and inline formulas,
for example 「計算極限值 $\lim_{x\to 2}\frac{x^2-4}{x-2}$ 為何？」 or 「利用微積分基本定理，計算定積分
$\int_0^2 3x^2\,dx$ 的值為何？」, and the options are mostly numbers or short formulas. Today every piece of question
text is drawn as plain text, so the formulas would appear as raw LaTeX.

## Goals

- Inline formulas inside ordinary sentences, in the talk title and subtitle, question titles and subtitles, and options
  (choice and scoreboard items too, wherever question-file text is shown).
- The same formula looks right on the projector, on phones (including the own-result view after Stop, Q35), on the
  landing page, and in the PDF/HTML report.
- `simple-ars --check` catches broken LaTeX before the talk.

## Non-goals

- Students typing formulas. Text answers are never treated as math.
- Display (block) math on its own line, multi-line derivations, `align` environments. Inline only for now.
- Formulas in AI-generated text (theme labels, report summary).

## Anti-goals

- A bigger phone page: it stays under 50 KB with one CSS and one JS module, no fonts, no CDN.
- Any change to files that don't turn math on: they must serve byte-identical pages, as with `theme:`.
- Inserting HTML strings into the page. Phones and the presenter keep building the DOM node by node.

## Approaches considered

- **A. Server converts LaTeX to MathML; browsers draw it with their own math support (chosen by Samson).** No extra
  code on phones, works in the Chromium-printed report, `--check` can validate. Looks slightly plainer than KaTeX
  and depends on each device's math font.
- B. A, plus KaTeX on the projector only. Nicer big screen, but about 400 KB vendored and two renderers that can
  disagree. Rejected.
- C. KaTeX everywhere. Breaks the phone-page size rule. Rejected.

## Design

**Turning it on.** A new top-level key `math: true` (default false). Only then does `$...$` mean math; `\$` is a
literal dollar sign. Without it, `$` is ordinary text everywhere, so prices and the like are never touched.

**Server.** A new module `mathtext.py`:
- Splits a string into segments: plain text and `$...$` formulas.
- Converts each formula with `latex2mathml` (new dependency: pure Python, MIT, no other dependencies; checked on
  2026-12-12 that it handles both examples above and a `pmatrix`).
- Parses the MathML with the standard XML parser and turns it into a small JSON tree
  (`["mfrac", {attrs}, [children…]]`) using an allow-list of MathML Core elements and attributes. Anything else is
  an error. Text nodes stay text.
- Done once, when the question file is loaded (and on hot reload), not per request.

**API.** Where a question-file string is sent today (`title`, `subtitle`, option labels, talk title/subtitle), the
plain string stays exactly as it is. When `math: true`, a parallel `*_rich` field carries the segment list
(`[{"t": "計算極限值 "}, {"m": <tree>}, {"t": " 為何？"}]`). Clients that see a `_rich` field use it; otherwise they
draw the plain string as now. The plain string is still what `answer:` matches against, what goes into the CSVs and
AI prompts, and what is logged, with the raw LaTeX inside it.

**Front end.** One small helper per page (inline, because each page is one module) that builds the tree with
`document.createElementNS("http://www.w3.org/1998/Math/MathML", …)` and text nodes. No `innerHTML`, no
`DOMParser`. A little CSS sets the math size to match the surrounding text and keeps formulas from breaking across
lines. The presenter's fixed 1280×720 stage and the bar labels must still fit: tall fractions get a line height that
doesn't push the options apart.

**Report.** `report.py` writes the MathML straight into its HTML (built from the same tree, escaped by construction),
so the PDF printed by Chromium shows the formulas.

**Checking.** `--check` and normal loading report, as errors with the question number: a `$` with no closing `$`, a
formula `latex2mathml` can't convert, or output with elements outside the allow-list. `$` signs in a file without
`math: true` give a warning that suggests `math: true`. A warning also covers YAML escapes that silently eat LaTeX:
a control character such as form feed in a math file usually means `"\frac"` was written in double quotes. The
sample header and skill tell people to use plain or single-quoted YAML for formulas.

**Docs and samples.** decisions.md gets Q41. New sample files `questions/sample-math.yaml` (English) and
`questions/sample-math.zh-TW.yaml` (Traditional Chinese), asked for by Samson: a short anonymous math quiz with
`math: true`, formulas inside sentences and in options, `answer:` on each question, and a header that explains every
question-file key in its own language like the other samples. Both are added to the `.gitignore` allow-list and
CLAUDE.md's sample list. The other samples' headers get one line on `math:` pointing to the math sample. The `/make-ars-questions` skill learns `math: true` and the quoting rule.
`docs/muse-space/` is not touched; if the Muse version should follow, Samson passes it on.

## Testing

- Unit tests for splitting (`\$`, unclosed `$`, empty `$$`), conversion, the allow-list, and that files without
  `math:` serve byte-identical pages.
- API tests for the `_rich` fields.
- A real-device check before release: the two example questions on an iPhone, an Android phone, and the projector
  screen in Chrome and Safari, plus the PDF report.

## Left to the builder

- The exact allow-list (start from MathML Core).
- Exact CSS sizes for math on each screen.
- Whether the report and presenter share one tree-to-markup helper or each has its own (Python vs. JS, so likely
  each its own).
