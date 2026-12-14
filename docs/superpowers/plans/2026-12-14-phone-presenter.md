# Presenter Screen on a Phone Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On a phone held sideways, the presenter's buttons sit at touch size in the empty side space; held upright, the page asks to turn the phone; every other screen is unchanged.

**Architecture:** `present.js` decides a phone mode (`""`, `"side"`, `"upright"`) in `fit()` and writes it to `document.body.dataset.phone`. Every builder hands its footer parts to one new function, `mountFoot(l, c, r)`, which either leaves them in the stage footer or moves the same nodes into two fixed side columns outside the scaled stage. CSS keyed on `body[data-phone]` styles the columns and the turn-sideways message.

**Tech Stack:** Plain ES module + CSS (no build step), Python `i18n.py`, pytest, Playwright browser check (`uv run --with playwright`).

**Spec:** `docs/superpowers/specs/2026-12-14-phone-presenter-design.md` (decisions.md Q48)

## Global Constraints

- Mode rule: touch = `matchMedia("(pointer: coarse)").matches`; small = `min(innerWidth/1280, innerHeight/720) < 0.79`; upright = `innerHeight > innerWidth`. touch+small+not upright → `side`; touch+small+upright → `upright`; anything else → `""` (today's page).
- Side gutter at least 100 px each side; in side mode the stage scale is `min((innerWidth - 200) / 1280, innerHeight / 720)`, centered.
- Side buttons ≥ 44 px tall, about 16 px labels, the bilingual second line kept.
- Buttons are **moved, never copied**. Status line and the small text-question button stay in the stage.
- Mode `""` must build exactly today's DOM inside `#stage` (side columns empty and hidden).
- New UI string: key `turn_sideways` = ("Turn your device sideways to present", "請將裝置轉為橫向來簡報"). Traditional Chinese only.
- No icons/emoji, no `confirm()`, no keyboard shortcuts, no CDN. Text only through `textContent`.
- Commit after each task, staging files by name (other sessions share the tree). Never push.

## Review Focus

- A rebuild in side mode (Start → Stop → Clear) must leave only the new state's buttons in the side columns, no stale ones. → Task 2 check.
- Clear armed (first tap) then a resize that keeps side mode: the second tap still clears (same node, Q26). → Task 2 check.
- Wrong presenter key on a phone held upright: the "Wrong presenter key" message must show, not the turn-sideways message. → Task 2 check.
- Title page (only Next) and last question (no Next) in side mode: the right column shows exactly what the stage would. → Task 2 check.
- Scoreboard items build their own footer: Previous left, Next right in side mode. → Task 2 check.

---

### Task 1: `turn_sideways` UI string

**Files:**
- Modify: `src/simple_ars/i18n.py` (presenter block, after `"tap_again_clear"`)
- Test: `tests/test_api.py`

**Interfaces:**
- Produces: `S.ui.turn_sideways` (list of 1 or 2 lines, as for every other key), used by Task 2.

- [ ] **Step 1: Write the failing test** in `tests/test_api.py`:

```python
def test_turn_sideways_string():
    from simple_ars import i18n

    assert i18n.ui_strings("en")["turn_sideways"] == ["Turn your device sideways to present"]
    assert i18n.ui_strings("zh-TW")["turn_sideways"] == ["請將裝置轉為橫向來簡報"]
```

- [ ] **Step 2:** `uv run pytest tests/test_api.py::test_turn_sideways_string -v` → FAIL (KeyError).
- [ ] **Step 3:** Add `"turn_sideways": ("Turn your device sideways to present", "請將裝置轉為橫向來簡報"),` to `STRINGS`.
- [ ] **Step 4:** `uv run pytest tests/test_api.py -q` → all pass.
- [ ] **Step 5: Commit** `git add src/simple_ars/i18n.py tests/test_api.py` — subject: "Presenter text asking to turn the phone sideways".

---

### Task 2: Side buttons and turn-sideways message

**Files:**
- Create: `tools/phone_presenter_check.py`
- Modify: `src/simple_ars/static/present.js` (`fit()` ~line 72, `setButtonsDisabled` ~182, `showFatal` ~190, footers in `buildTitlePage` ~343, `build` ~491, `buildScoreboard` ~750, `render` ~249)
- Modify: `src/simple_ars/static/app.css` (after `.foot` rules ~line 135)

**Interfaces:**
- Consumes: `S.ui.turn_sideways` (Task 1).
- Produces (inside `present.js`): `phoneMode(): "" | "side" | "upright"`; `mountFoot(l, c, r): void` (creates `.foot`, appends it to `#stage`, places the parts); `placeFoot(): void` (moves the current parts to the stage footer or the side columns for the current mode). DOM: `<div id="side-l" class="side">`, `<div id="side-r" class="side">`, `<div id="turn">` created once by `present.js` as children of `body` (present.html unchanged); `document.body.dataset.phone`; `body.fatal` class set by `showFatal`.

- [ ] **Step 1: Write the browser check** `tools/phone_presenter_check.py`, modelled on `tools/pictures_check.py` (own temp question file, `create_app` + uvicorn on `127.0.0.1:8797`, no tunnel, no AI; prints PASS/FAIL per check, exit 1 on any failure, screenshots to `$TMPDIR/phone_presenter_*.png`). Question file: `language: en`, code `"4321"`, questions `q1` choice (2 options), `q2` scoreboard (named file: `audience: named`, `name_check: false`), `q3` choice (last). Phone contexts use `is_mobile=True, has_touch=True`. Checks:
  1. Touch matching: in a `has_touch` context `matchMedia("(pointer: coarse)").matches` is true (if not, the check fails with that message: the emulation, not the app, needs fixing).
  2. Desktop 1280×720 (no touch): `body.dataset.phone == ""`, `#side-l` and `#side-r` have no children, `#turn` not visible, the title page's Next is inside `#stage .foot`.
  3. Touch tablet 1180×820: same as 2.
  4. Phone sideways 844×390: `data-phone == "side"`; title page: `#side-l` empty, `#side-r` holds exactly Next; every visible `.side .btn` bounding box height ≥ 44 and lies outside the stage's bounding box; stage box left ≥ 100.
  5. Same phone: Next → q1: left has Previous; right has Start Vote then Next. Start → right has exactly Stop Vote. Stop → right has Clear Vote then Next. Tap Clear once (label becomes "Tap again to clear"), resize to 915×412 (still side), tap again → state is idle (server `GET /api/presenter/state` with the key shows `session.state == "idle"`).
  6. Next → q2 scoreboard: left Previous, right Next. Next → q3 (last): right has Start Vote and no Next.
  7. 667×320 (16:9 phone): `side`, stage box left ≥ 100 and right edge ≤ 567.
  8. Phone upright 390×844: `data-phone == "upright"`, `#turn` visible with text "Turn your device sideways to present", `#stage` not visible. Resize to 844×390 → `side`, buttons in the side columns, current question shown.
  9. Upright 390×844 with `/present?key=wrong`: "Wrong presenter key" visible, `#turn` not visible.
  10. Back to desktop size in a touch-less context after side mode is not needed (contexts are fixed); instead in the phone context resize to 1280×720 with touch: scale is 1 → `data-phone == ""` and the buttons are back in `#stage .foot`.

- [ ] **Step 2:** `uv run --with playwright python tools/phone_presenter_check.py` → FAIL on checks 4–10 (no side mode yet); 1–3 PASS.

- [ ] **Step 3: Implement the mode in `present.js`.** Constants `PHONE_SMALL = 0.79`, `PHONE_GUTTER = 100`. `phoneMode()` applies the Global Constraints rule. `fit()` computes the mode, sets `body.dataset.phone`, uses the side-mode scale formula in `side`, keeps the current translate-centering, sets CSS variable `--gutter` on `body` to `max(100, (innerWidth - 1280*s) / 2)` px, refreshes the `#turn` text with `inline("turn_sideways")`, and calls `placeFoot()` when the mode changed. `render()` also refreshes the `#turn` text (S.ui arrives after the first `fit()`).

- [ ] **Step 4: Footer through `mountFoot`.** Replace the three `foot.append(l, c, r); stage.append(foot);` pairs with `mountFoot(l, c, r)`. `placeFoot()`: in `side`, empty both side columns, put `l` in `#side-l` and `c` then `r` in `#side-r`; otherwise put `l, c, r` back into the footer in that order and empty the side columns. Because builders clear `#stage` and then call `mountFoot`, the side columns are refreshed on every rebuild. `setButtonsDisabled` selects `.foot .btn, .side .btn` from `document`.

- [ ] **Step 5: `showFatal`** adds class `fatal` to `body` (and stays as is otherwise).

- [ ] **Step 6: CSS in `app.css`.**
  - `.side` hidden by default; `body[data-phone="side"] .side` shown: `position: fixed; top: 0; bottom: 0; width: var(--gutter); display: flex; flex-direction: column; justify-content: center; gap: 12px; padding: 8px; box-sizing: border-box;` with `#side-l { left: 0 }`, `#side-r { right: 0 }`; inner `.l/.c/.r` wrappers as plain flex columns with the same gap.
  - `.side .btn { height: auto; min-height: 48px; min-width: 0; width: 100%; padding: 6px 8px; font-size: 16px; white-space: normal; }`, `.side .btn .sub { font-size: 12px; }`.
  - `#turn` hidden by default; `body[data-phone="upright"] #turn` shown full-window, centered, `font: 700 22px/1.4 var(--font-sans)`, `color: var(--text-primary)`, padding 24px; `body[data-phone="upright"] #stage { display: none; }`.
  - `body.fatal #stage { display: flex; }` and `body.fatal #turn { display: none; }` (after the upright rules).
  - Only existing tokens; nothing that matches when `data-phone` is `""`.

- [ ] **Step 7:** `uv run --with playwright python tools/phone_presenter_check.py` → all PASS. Look at the 844×390 and 390×844 screenshots.

- [ ] **Step 8: No regressions.** `uv run pytest -q` → all pass; `uv run --with playwright python tools/pictures_check.py` → PASS (its 1280×720 projector checks prove mode `""` is unchanged).

- [ ] **Step 9: Commit** `git add tools/phone_presenter_check.py src/simple_ars/static/present.js src/simple_ars/static/app.css` — subject: "On a phone held sideways the presenter buttons are touch-sized at the sides of the screen; held upright, the page asks you to turn it (issue #2)".

---

### Task 3: Docs

**Files:**
- Modify: `CLAUDE.md` (Front-end constraints, "fixed 1280×720 stage" line; Status paragraph one sentence)
- Modify: `docs/design-plan.md:423`
- Modify: `README.md` (after line 94, the `Presenter Remote` paragraph)
- Modify: `site/index.html` and `site/zh-tw/index.html` (the Presenter Remote steps, ~lines 404–406)

- [ ] **Step 1:** CLAUDE.md: after "fixed 1280×720 stage scaled by CSS transform" add "(on a touch phone held sideways the footer buttons move to side columns, held upright a turn-sideways message shows; decisions.md Q48)"; add to Status: "Presenter on a phone (2026-12-14, issue #2, decisions.md Q48): side buttons when held sideways, turn-sideways message when upright; browser check `tools/phone_presenter_check.py`."
- [ ] **Step 2:** design-plan line 423: append one sentence pointing to Q48 with the same rule.
- [ ] **Step 3:** README, site EN, site zh-TW: one sentence each, what/how only (no reasons): "You can also open it on a phone held sideways; the buttons then sit at the sides of the screen." / 「也可以在橫拿的手機上打開，按鈕會移到畫面兩側。」
- [ ] **Step 4:** `uv run pytest tests/test_site.py -q` → pass.
- [ ] **Step 5: Commit** the five files by name — subject: "Docs: the presenter page works on a phone held sideways".
