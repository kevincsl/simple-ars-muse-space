# Review rounds

Rubric (the brief): 1 hierarchy (the page and its main action clear in 3 seconds) · 2 consistency · 3 whitespace
and alignment from tokens · 4 typography (at most 5–6 sizes) · 5 states (loading, empty, error, disabled,
hover) · 6 accessibility (WCAG AA, keyboard, visible focus) · 7 responsive (no breakage at 1024 px) · 8
restraint · 9 wording. Scores 1–5; anything under 4 gets fixed. Screenshots come from `tools/ui_screens.py` (18
states × English and 中文 × 1024 and 1440 px).

## Round 1 (the builder's own review, after the first build of every area)

| Page | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|
| Welcome (language, samples) | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| Class: start, running, finished | 4 | 4 | 4 | 4 | 4 | 4 | 5 | 4 | 4 |
| Question sets (list, folder, ticked, menu) | 5 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| Set editor | 4 | 4 | 3 | 4 | 4 | 4 | 4 | 3 | 4 |
| Change with AI, Write with AI, proposal | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| Results | 3 | 3 | 4 | 4 | 4 | 4 | 4 | 3 | 4 |
| Settings | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| About | 4 | 4 | 4 | 4 | 4 | 4 | 5 | 4 | 4 |

Fixed after round 1:

- Results: every row had a filled primary button (Open report / Make report), so the list showed three primary
  actions at once → normal buttons; Open folder stays quiet.
- Editor: old editor rules left in `console.css` were overridden by `editor.css` → removed (pixel-compared:
  no change on any editor screenshot); other unused rules (`.card`, `.grid2`, `.grid3`, `dl.facts`,
  `.run-head`, `.run-count`, `.button-row`, `.list-foot`, `.form.wide`, `.brand-sub`) removed.
- Change with AI: an undefined `busy-text` class removed.
- Keyboard (found by driving the page with the keyboard): a list drawn again by the poll while a ⋯ menu was open
  closed the menu and dropped the focus → `keepFocus()` restores the focused control and reopens the menu on the
  same item (Question sets, Results).
- Browser check: a timing gap when reading the saved language (the page shows the language before it saves it)
  → the check waits for the save.

Round 1 was the builder's own eye, and it missed what the independent round 2 found: see there.

## Round 2 (independent reviewer, not involved in the build)

The reviewer saw only the screenshots, the old screenshots, design.md and the code. Full text kept with the
work notes; scores as given:

| # | Page | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| 01 | welcome-language | 3 | 4 | 4 | 4 | 4 | 3 | 4 | 4 | 4 |
| 02 | welcome-samples | 3 | 4 | 4 | 4 | 2 | 3 | 4 | 4 | 4 |
| 03 | class-home | 4 | 3 | 4 | 4 | 4 | 3 | 5 | 4 | 4 |
| 04 | sets | 4 | 4 | 4 | 4 | 4 | 2 | 2 | 3 | 3 |
| 05 | sets-in-folder | 4 | 4 | 4 | 4 | 4 | 2 | 3 | 3 | 4 |
| 06 | sets-ticked | 4 | 4 | 4 | 4 | 4 | 2 | 2 | 3 | 4 |
| 07 | editor | 3 | 3 | 3 | 4 | 4 | 2 | 4 | 2 | 3 |
| 08 | sets-menu | 5 | 4 | 4 | 5 | 4 | 3 | 3 | 4 | 4 |
| 09 | change-with-ai | 4 | 2 | 4 | 4 | 4 | 3 | 4 | 4 | 3 |
| 10 | ai-write | 3 | 4 | 4 | 4 | 4 | 3 | 4 | 4 | 3 |
| 11 | ai-proposal | 3 | 2 | 4 | 3 | 4 | 3 | 4 | 3 | 4 |
| 12 | class-start | 4 | 3 | 4 | 4 | 4 | 3 | 5 | 4 | 4 |
| 13 | class-running | 3 | 3 | 4 | 4 | 4 | 3 | 4 | 4 | 3 |
| 14 | class-finished | 3 | 4 | 4 | 3 | 4 | 3 | 4 | 3 | 4 |
| 15 | results | 4 | 4 | 4 | 4 | 4 | 2 | 4 | 4 | 3 |
| 16 | settings | 3 | 2 | 3 | 4 | 3 | 3 | 4 | 3 | 3 |
| 17 | class-needs-cloudflared | n/a (the screenshot tool could not show it; fixed) |
| 18 | about | 4 | 4 | 4 | 4 | 5 | 3 | 5 | 4 | 4 |

What was under 4, and what was done:

| Finding | Fix |
|---|---|
| A1 Focus ring invisible on ghost buttons, nav, links, menu items (a later `box-shadow: none` won) | The ring is an `outline` now, which no component turns off; a browser-check step tabs through the page and fails on any control without a visible focus mark |
| R1 Set rows wrapped at 1024 px (actions dropped to a second line) | Rows are a grid that never wraps; the meta line shortens with an ellipsis |
| X1 A bordered Edit on every row; Use in class weaker than Edit | Both are quiet row actions; the set title opens the editor too |
| H1/S1 Welcome card over a stranded "Class" header | On Class the welcome card is the page while Class has nothing else to show |
| H2/X2/W1 Editor a 4,300 px wall; the same hints on every question; fields off the grid | Questions are one line until opened; Subtitle, ID and picture under a fold; repeated hints once; one six-column grid; Save quiet when nothing changed |
| H3/H4/C6 Write with AI repeats its title; Accept/Reject far below a long preview; four nested surfaces | No panel title; a bar with Accept and Reject that stays at the top; page → notice → one document card |
| H5/H6/C5 Running class in three competing blocks; a temp path the loudest line after class; a gray footer band only here | One running panel with its presenter buttons; the path only as a tooltip; no band |
| H7/C4/S2/W2 Settings: controls of unchosen options shown disabled; option cards not aligned; path broken mid-word | Only the chosen option's controls; same card anatomy; Save on when something changed; path cut in the middle |
| C1 Four column widths | Three, each with a rule: 1040 px lists and Settings, 880 px the set editor and Change with AI, 760 px documents (Class, Write with AI, About) |
| C2 Two sub-page headers | Change with AI uses the editor's toolbar |
| C3/T1 Three looks for the check result; engine lines in 13 px mono | One `checkBox()` look everywhere, in sans |
| X3 Selection bar with border, fill and shadow | Fill only |
| X4 Skeleton with a gradient shimmer | An opacity pulse |
| S3 Reduced motion stopped the busy spinner | Spinners keep turning, slowly |
| Running dot faded to near invisible; no "Running" text | A halo grows from a solid dot; "Running" next to Class in the sidebar |
| Dates "01:09 AM" with the year | "1:09 AM", the year only when not this year |
| "Named (the audience types a name)" in every row | "Named" in rows; the explanation stays in the editor |
| `Change "…" with AI` straight quotes | "Change with AI: …" |
| Chinese orphans ("…請勿投影這 / 個 QR code。") | `text-wrap: pretty` and `line-break: strict` |
| Raw hex colors on the toast | Tokens (`--on-dark-*`) |

## Round 3 (independent reviewer again, after the round-2 fixes)

| # | Page | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| 01 | welcome-language | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 5 | 4 |
| 02 | welcome-samples | 3 | 4 | 4 | 4 | 3 | 4 | 4 | 4 | 4 |
| 03 | class-home | 4 | 4 | 4 | 4 | 4 | 4 | 5 | 4 | 4 |
| 04 | sets | 4 | 4 | 4 | 4 | 4 | 4 | 5 | 4 | 4 |
| 05 | sets-in-folder | 4 | 4 | 4 | 4 | 4 | 4 | 5 | 4 | 4 |
| 06 | sets-ticked | 4 | 4 | 4 | 4 | 4 | 4 | 5 | 4 | 4 |
| 07 | editor | 4 | 3 | 4 | 4 | 4 | 4 | 4 | 4 | 3 |
| 08 | sets-menu | 5 | 4 | 4 | 5 | 4 | 4 | 4 | 4 | 4 |
| 09 | change-with-ai | 4 | 3 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| 10 | ai-write | 3 | 3 | 3 | 4 | 4 | 4 | 4 | 3 | 4 |
| 11 | ai-proposal | 4 | 3 | 4 | 4 | 4 | 4 | 4 | 3 | 4 |
| 12 | class-start | 4 | 4 | 4 | 4 | 4 | 4 | 5 | 4 | 4 |
| 13 | class-running | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 3 |
| 14 | class-finished | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 3 | 4 |
| 15 | results | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| 16 | settings | 4 | 3 | 4 | 4 | 3 | 4 | 4 | 4 | 4 |
| 17 | class-needs-cloudflared | 3 | 4 | 4 | 4 | 4 | 4 | 4 | 3 | 3 |
| 18 | about | 4 | 4 | 4 | 4 | 5 | 4 | 5 | 4 | 4 |

Of the 29 round-2 findings, 19 were fixed, 9 partly, 1 not. What was under 4, and what was done:

| Finding | Fix |
|---|---|
| 02 The welcome card over an empty Class header | On Class the welcome card is the whole page unless a class runs, a class waits to be reconnected or there is a message |
| 07/16/17 A Save or Start with nothing to do was a faded primary in Settings and on a blocked Start class, quiet in the editor | One rule: a disabled button is quiet everywhere |
| Checkbox and radio focus weak (`input:focus` beat `:focus-visible`) | An outline on checkbox and radio focus too |
| 07 zh-TW said 參加者 for the audience | 聽眾, in the editor and in the translated engine message |
| 10 Write with AI: four helper lines; fields stop short inside a wider panel | The page is one 760 px column, fields fill it, "where the AI is chosen" is the badge's tooltip |
| 09 Change with AI wider than Write with AI | It is a sub-page of a set, so it has the editor's width (rule above) |
| 13 "Pick a question set and start a class" while a class runs | The description hides while a class runs |
| 14 The run folder path still a line of its own | Only the Open results folder tooltip |
| 17 Panel titled "cloudflared"; two accent buttons | "Get cloudflared" / 「安裝 cloudflared」; Start class quiet while blocked |
| Row meta "Week 3 review plants" in mono beside "Week 3 review: plants" | The file name shows only when it differs in letters or digits |
| zh-TW 用這個題組上課 long | 拿去上課 |

Kept as they are, with the reason:

- 11 The set title in the proposal bar and on the preview card: the bar says what is being decided, the card is the set as it will be saved; the card is the parity item for the preview.
- 11 The check line in the proposal bar shows only "no errors" as text; errors, warnings and pictures use the same `checkBox()` as the editor.
- Checkbox column always shown on set rows: hover-only ticks hide the Move and Delete feature from keyboard and touch users.
- 760 px pages sit at the left of the content column, lined up with the page header, as in Linear and Stripe settings pages.

Checks after round 3: `pytest` 600 passed; `tools/ui_check.py` ALL STEPS OK, including the keyboard step (every Tab stop shows a focus mark).

Before and after, every page, English and 中文 at 1440 px: `screens/` (old on the left, new on the right, half size; tall
pages cut at 2,800 px).
