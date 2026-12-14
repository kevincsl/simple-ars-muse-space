# Presenter screen on a phone (issue #2) — short design

Approved by Samson on 2026-12-14. Recorded as decisions.md Q48.

## Intent

A teacher without a laptop runs a class from a phone (for example from the Muse space) and drives the
simple-ars presenter page on that phone, held sideways. Today the 1280×720 stage is scaled to fit: on a
phone held sideways (about 844×340 px in Safari with toolbars) the scale is about 0.47, so text is small
but readable, and the 56 px buttons become about 26 px, too small to tap reliably. Held upright the
scale is about 0.31 and the page looks almost empty.

## Goals

- On a phone held sideways, the presenter's control buttons are easy to tap (at least 44 px tall, about
  16 px labels).
- On a phone held upright, the page says to turn the phone sideways instead of showing a tiny stage.
- Projector, laptop, monitor, smartboard and tablet held sideways: exactly as today.

## Non-goals

- No separate phone layout of the stage (no one-column view, no second renderer).
- Holding the phone upright is not supported for presenting.
- No full-screen button (iPhone Safari does not allow it for pages).

## Anti-goals

- Anything that changes what the projector shows.
- Copies of the buttons that could drift from the real ones (a Clear that skips the second tap, a button
  shown in a state where it is not allowed).

## Approaches considered

1. **Separate phone control layout** (issue's proposal: one column, scrolling, buttons at the bottom).
   Needs its own rendering of every item type, because phones held upright would be the only screen.
   Dropped once the teacher said landscape is what they want.
2. **Bigger buttons inside the stage when it is shown small.** Takes room from content that must fit
   every item type (bars with pictures, eight options with formulas, scoreboards). Risky.
3. **Buttons moved to the empty side space at real size (picked).** Phones are wider than 16:9, so the
   stage leaves empty space at the sides. The stage stays as it is; only the footer buttons move.

## Design

**When it applies.** W and H are the page's visible size, `document.documentElement.clientWidth` and `clientHeight` (not `innerWidth`/`innerHeight`: in phone browsers the unscaled 1280 px stage can widen the layout viewport, so `innerWidth` comes back too large; on other screens the two are the same). Checked on load, on every resize and on every turn of the phone:

- *touch* = `matchMedia("(pointer: coarse)").matches` (true for phones and tablets; false for a laptop,
  even one with a touch screen, whose main input is the trackpad).
- *small* = the normal fit scale `min(W / 1280, H / 720)` is below 0.79, the point
  where the 56 px buttons drop under 44 px.
- *upright* = `H > W`.

| touch | small | upright | Shows |
|---|---|---|---|
| yes | yes | no | **Side-button mode** |
| yes | yes | yes | **Turn-sideways message** |
| any other | | | Today's page, unchanged |

**Side-button mode.** In this mode `#stage` is `position: fixed`, and a change of mode rebuilds the stage.

- A gutter of at least 100 px is kept on each side. The stage scale becomes
  `min((W - 2 × gutter) / 1280, H / 720)`, so a 16:9 phone (iPhone SE: 667×320)
  shrinks the stage a little to make room; wider phones have the room already.
- The stage's footer buttons are **moved** (the same DOM nodes, not copies) into two fixed side
  columns outside the scaled stage: Previous on the left; on the right, the main button (Start Vote,
  Stop Vote, Start now or Clear) with Next below it. Handlers, the Clear second tap (Q26) and the rule
  "only buttons allowed in this state are rendered" stay as they are, because they are the same buttons.
- Side buttons are at least 44 px tall with about 16 px labels; the bilingual second line stays.
- The status line and the small button on text questions stay inside the stage.
- Leaving the mode (phone turned, window resized) puts the buttons back in the stage footer.

**Turn-sideways message.** The stage is hidden and a centered message is shown at real size: "Turn your
device sideways to present" / 「請將裝置轉為橫向來簡報」, a new `i18n.py` key, shown like other UI text
(one or both languages, as the file's language says). Polling continues, so turning the phone shows the
current state at once. Held upright, the message also shows where the presenter is: the stage's question line (number, Voting / Voting closed) and the question title, or the talk title on the title page (added 2026-12-14).

**Unchanged.** Pages that are not in either mode build exactly the same DOM as today.

## Records and checks

- decisions.md Q48 (Presenter section). The "fixed 1280×720 stage" line in CLAUDE.md's front-end
  constraints gets a pointer to Q48.
- A browser check `tools/phone_presenter_check.py` (Playwright, like the other `tools/*_check.py`):
  phone sideways (touch, 844×390 and 667×320) shows the side buttons at ≥ 44 px and clicking them works
  (Start, Stop, Clear twice, Next, Previous); phone upright (390×844) shows the message; desktop
  1280×720 and a touch tablet sideways (1180×820) show no side buttons and no message.
- pytest for the new i18n key if the i18n tests list keys.

## Left to the builder

Exact gutter styling (it uses existing tokens and the theme's colors), the side-column spacing, and how
the move is wired into `fit()` and the footer build.
