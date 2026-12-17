# Console redesign (2026-12-18)

Samson's brief: the console page looked "from the last century". It should look and work like the best
work tools (Linear, Vercel, Stripe, Raycast), with the frequent jobs (starting a class, quizzes, games)
fastest and clearest. Everything the page does today must still be possible; nothing new may be added.
Samson chose (2026-12-18) that the console gets its own design tokens and a small set of in-house line
icons (console decision C17), and left every UI call to the builder.

The inventory of today's page is `ui-parity-checklist.md`; screenshots before and after are made with
`tools/ui_screens.py`; the review rounds are in `review.md`; old place → new place is in `moved.md`.

## 1. What was wrong (audit of console 1.4.1)

1. **The frequent job is buried.** Starting a class is the third of six equal tabs, on a near-empty page.
   About has the same weight as Class.
2. **Everything is a card, and every card repeats its tab.** "Question sets" tab → "Question sets" card;
   "Class" → "Class"; four nested levels of white boxes on beige.
3. **Row actions drown the content.** Each set row has seven bordered buttons that wrap onto two lines; a
   filled blue Edit on every row, so the page has five primary buttons; a red Delete on every row.
4. **Noise in rows.** The file name is repeated in monospace under every title; the meta line wraps.
5. **No size system for controls.** Start class 46 px, Save 34 px, Copy 26 px, Stop 34 px outline: three
   heights and three styles for buttons of the same rank on one screen.
6. **Native, unstyled controls.** "Choose File / No file chosen", default select arrows, default
   checkboxes; disabled inputs are flat gray blocks that read as broken.
7. **Thin states.** No visible keyboard focus beyond the browser default, hover only on some buttons, no
   empty-state design (Class with nothing to do is a blank page), busy states only as text.
8. **Too many type sizes.** 22 / 19 / 16 / 15 / 14 / 13 / 12 plus monospace in running text; bold 13 px
   labels next to 15 px body.
9. **Width used badly.** A fixed 1100 px column with dead space at 1440, while single inputs stretch to
   1000 px (Settings → Address).
10. **Settings is one long scroll.** Four big cards, each with its own Save; option descriptions and the
    controls they enable drift apart (named tunnel config floats between radio options).

## 2. Directions considered

- **A. Quiet instrument (chosen).** Neutral cool grays on white, one blue accent, system UI fonts (PingFang
  TC / Microsoft JhengHei for Chinese), 14 px body, hairline dividers instead of boxes, a left sidebar with
  line icons, compact 32 px controls. Calm and dense, like Linear or Stripe's dashboard.
- **B. Warm classroom.** Keep the presenter's warm beige Course Deck palette and Manrope, 16 px body, roomy
  rounded cards, friendly and close to the projector look; lower density, and the beige makes AA contrast
  for secondary text harder.
- **C. Control room.** Dark sidebar, high-contrast bold labels, a color per area, 40 px touch-size controls.
  Energetic but loud for a page that is open next to a projected talk.

**Why A:** the console is the teacher's backstage; the presenter screen is the show and should be the only
loud thing. Teachers keep dozens of sets, so density matters; neutral surfaces make AA contrast easy and
let state colors (running, error) mean something. A is the only one that works at 1024 px with a sidebar.

## 3. Design tokens (`static/css/tokens.css`; every component uses only these)

**Type** (5 sizes; mono only for paths, codes and links):

| Token | Size / line height | Use |
|---|---|---|
| `--fs-xs` | 12 / 16 | meta lines, badges, captions |
| `--fs-sm` | 13 / 18 | hints, labels, table meta, small buttons, mono |
| `--fs-md` | 14 / 20 | body, inputs, buttons, nav |
| `--fs-lg` | 16 / 24 | section titles, row titles that lead |
| `--fs-xl` | 20 / 28 | page titles |

Weights: 400 text, 500 labels / buttons / nav / row titles, 600 page and section titles. Fonts:
`--font-sans` system UI stack with PingFang TC, Microsoft JhengHei, Noto Sans TC; `--font-mono`
ui-monospace stack. Chinese text uses the same sizes.

**Space** (4 px grid): `--sp-1` 4, `--sp-2` 8, `--sp-3` 12, `--sp-4` 16, `--sp-5` 20, `--sp-6` 24,
`--sp-8` 32, `--sp-10` 40, `--sp-12` 48.

**Color** (neutral first, one accent, three meanings):

| Token | Value | Use (contrast on white unless noted) |
|---|---|---|
| `--bg` | #f7f8fa | page background, sidebar |
| `--surface` | #ffffff | content panels, inputs |
| `--surface-2` | #f2f3f6 | hover, subtle fills, code |
| `--surface-3` | #e9ebef | pressed, selected rows |
| `--border` | #e4e7ec | dividers, panel edges (decorative) |
| `--border-strong` | #d0d5dd | button edges |
| `--border-input` | #8a909c | inputs, checkboxes, radios (3.2 : 1) |
| `--text-1` | #16181d | titles, body (17.8 : 1) |
| `--text-2` | #4b5162 | secondary text (7.9 : 1) |
| `--text-3` | #5f6574 | hints, meta (5.8 : 1; 5.3 on `--surface-2`) |
| `--text-placeholder` | #868c98 | placeholders only |
| `--accent` | #2f5fcc | primary buttons, links, focus, selection (5.8 : 1) |
| `--accent-hover` | #2a55b8 | |
| `--accent-soft` | #eef3fd | selected nav item, info notice |
| `--success` / `--success-soft` | #137a4b / #e9f6ef | running, ready, ok (5.4 / 4.8 : 1) |
| `--warning` / `--warning-soft` | #8f5400 / #fdf4e2 | warnings (5.6 : 1 on soft) |
| `--danger` / `--danger-soft` | #c2331d / #fdeeeb | errors, delete (5.6 : 1) |

**Radius:** `--r-sm` 4 (badges, checkboxes), `--r-md` 6 (buttons, inputs), `--r-lg` 8 (panels, menus),
`--r-xl` 12 (toast). **Shadow:** `--shadow-sm` on raised buttons only, `--shadow-md` menus and popovers,
`--shadow-lg` toast. Panels have no shadow. **Motion:** `--dur-fast` 150 ms (hover, focus), `--dur` 200
ms (menus, toast), `--dur-slow` 250 ms (panels opening); `--ease` cubic-bezier(.2, 0, 0, 1); all off with
`prefers-reduced-motion`. **Focus:** 2 px `--accent` ring with 2 px offset (`:focus-visible`), never
removed.

## 4. Components (`static/css/components.css`, helpers in `js/ui.js`, icons in `js/icons.js`)

- **App frame:** left sidebar 232 px (brand "simple-ars" + "Console"; nav Class, Question sets, Write with
  AI, Results; then Settings, About; language menu and version at the bottom). The Class item shows a green
  dot and "Running" while a class runs. Content column max 1040 px, 40 px side padding (24 px at ≤ 1180). Three page widths, each with a rule (tokens): 1040 px for lists and Settings (`--content-max`), 880 px for a set's own pages, the editor and Change with AI (`--subpage-max`), 760 px for documents and forms: Class, Write with AI, About (`--doc-max`); narrower pages sit at the left, lined up with their page header.
- **Page header:** title (`--fs-xl` 600), one short description line (`--fs-sm` `--text-3`), actions on the
  right. One per area; no repeated card title under it.
- **Buttons:** `primary` (accent fill), `secondary` (white, `--border-strong`, `--shadow-sm`), `ghost`
  (no border; toolbar and row actions), `danger` (red text, white; filled red only in a confirm). Sizes:
  `sm` 28 px, default 32 px, `lg` 40 px (only Start class and Write the proposal). Icon + text, or icon only
  with `aria-label` and a tooltip (`title`). Disabled: 45 % opacity, no hover, `cursor: not-allowed`.
- **Inputs:** 32 px, `--border-input`, white; hover darker border; focus ring; disabled = `--surface-2`
  fill with `--text-3` text and a dashed border (reads as "not used now", not broken); invalid = red
  border. Select with our own chevron. File inputs keep the native input, styled through
  `::file-selector-button` as a secondary button. Checkbox and radio use `accent-color` at 16 px.
- **Field:** label `--fs-sm` 500 above the control, hint `--fs-xs` `--text-3` below, 16 px between fields;
  forms are capped at 560 px wide (inputs never stretch across the page).
- **Panel:** white, `--border`, `--r-lg`, no shadow; used for groups that are one object (the start form,
  the running class, an editor section). **Section:** a title + description on the left (240 px) and its
  controls on the right, divided by a hairline (Settings). Not everything is a panel.
- **List:** a panel whose rows are divided by hairlines; row 52–60 px; leading icon (folder or set);
  title `--fs-md` 500 and one meta line `--fs-xs` `--text-3`; actions on the right: at most two visible
  text buttons plus a "More" menu (⋯) holding the rest; hover fills `--surface-2`; a ticked row is
  `--accent-soft`. Folder rows first.
- **Menu:** a small popover from a ⋯ button; items are buttons with icon + text; opens below, right-aligned;
  Escape and a click outside close it; arrow keys move between items; focus returns to the ⋯ button.
  Items keep their `data-act`.
- **Badge:** `--fs-xs` 500, `--r-sm`, soft fill: neutral, success, warning, danger, accent (status of a
  run, "In class", "Ready").
- **Notice (inline):** a soft-filled box with a 3 px left rule in its meaning color; for page-level
  states (update available, core too old, folder missing, check results).
- **Confirm (inline, never `confirm()`):** the question and two buttons in a bordered strip that replaces
  the action row: `danger` filled Yes, secondary No; Escape = No. Keeps class `confirm`.
- **Toast:** `#page-message` becomes a toast at the bottom center: ok and info disappear after 8 s, errors
  stay until closed (× button); one at a time; `role="status"` / `role="alert"`.
- **Empty state:** a centered block with an icon, one line, and the action that fills it.
- **Busy:** a 14 px spinner inside the button that is working, plus the text that is there today; lists
  that are loading show 3 skeleton rows.

## 5. Areas

- **Class (first in the sidebar; the page opens here).** Not running: page header "Class"; one panel "Start
  a class": the set menu (large, full width of the panel), the way the audience joins and the AI as two
  quiet lines with "Change" links, and a large Start class button. Running: a status strip (green dot,
  "Running", set title, time since start) with Stop class on the right; Open presenter page (primary) and Run
  the class from my phone; the three links as rows (label, read-only mono field, copy icon button). After
  stopping: the results panel. Waiting/gate states and the cloudflared card keep their content in the
  same panel.
- **Question sets.** Header with New set (opens an inline form under the header), Import (file picker in the
  same inline form area), New folder. Path line as breadcrumbs. The list as in §4: a set row shows title,
  meta (counts · language · audience · date), "In class" badge when locked; visible actions Edit and Use in
  class; ⋯ menu: Change with AI, Export, Duplicate, Rename file, Delete. Folder rows: open on click; ⋯
  menu: Rename, Delete. Ticking shows a selection bar above the list (n selected · Move to… · Delete ·
  Clear). The file name shows only when it differs from the title.
- **Set editor.** A sticky toolbar (Back, set title, save state, Change with AI, Save) over a single
  column max 880 px: Check (as a notice), Set, Look, Questions. Question blocks with a header line (number,
  type badge, Up/Down/Remove as icon buttons); options as compact rows (number, text, picture, Up, Remove
  icons).
- **Write with AI.** Header with the AI in use as a badge and the line about Settings; the prompt form in
  a panel (prompt, attachments, Write the proposal); the proposal preview below it.
- **Results.** Header with the description; the classes as a list: date (mono-free, `--fs-sm`), title,
  answered count, status badge; Open report primary when there is one; ⋯ holds Open folder, Make report
  again, Delete.
- **Settings.** Sections (title + description left, controls right): Question sets folder, How the
  audience joins, AI, Other. Each option's own controls sit directly under it, indented. Save stays per
  section, right-aligned at its bottom.
- **About.** One quiet section with the versions and links.
- **Welcome card.** A centered panel in the content column (language step, then the samples offer).

## 6. Rules for building it

- Every row of `ui-parity-checklist.md` stays possible; nothing new is added (presentation only: states,
  hover, focus, menus that hold existing actions, responsive layout).
- Element ids, `data-act`, `data-key`, `data-stem`, `data-area`, `data-lang` stay as they are; the browser
  check (`tools/ui_check.py`) must pass; when an action moves into a menu, the check opens the menu first.
- Texts come from the i18n files in both languages; changed or new texts follow the samson-voice rules
  (plain, short, no selling) and the console's words ("audience" / 聽眾).
- User text with `textContent` only; icons are built with `createElementNS`; no CDNs, no build step, no
  emoji, no gradients, no glass, no decorative shadows.
- Works without breaking from 1024 px wide; at ≥ 1280 the content column centers.
- Keyboard: every action reachable with Tab; menus with arrows and Escape; visible focus everywhere.
