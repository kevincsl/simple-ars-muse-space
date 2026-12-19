# simple-ars embed: design

Approved by Samson on 2026-12-18. Release: core **2.0.0** (command-line flags are removed).

## Why

Samson presents from slides and today switches desktops to reach the presenter screen. Goal: the live presenter
screen inside the slides. A slide deck exported as an HTML page gets an `<iframe>` to
`http://localhost:<port>/present?q=<question id>` on chosen slides and is played in a browser on the laptop that
runs simple-ars (localhost works with any tunnel). Name of the feature everywhere: **simple-ars embed**.

## Goals

1. A presenter key the presenter chooses, so the address in the slides works on every run.
2. A key box on `/present` when no key is given, so the slide file need not contain the key.
3. `/present?q=<id>` opens that question.

## Non-goals

- Exporting decks or editing them (tests only, outside this repo). PowerPoint (its web add-in needs https).
- New presenter behaviors beyond `goto`: arriving at a question works exactly as Next/Previous do today.
- Treating the key like a password: it is a light lock. No hashing, no lockouts, no account features.

## 1. Presenter key you can set

- `--presenter-key KEY` or the environment variable `SIMPLE_ARS_PRESENTER_KEY` (also read from `./.env`, which
  already reads every `SIMPLE_ARS_*` key; add it to `.env.example`). The flag wins over the environment.
- Surrounding spaces are removed. At least 4 characters (a 4-digit PIN is fine), at most 200, no spaces or
  control characters inside. Anything else: an error at start, exit code 2, nothing started.
- Not set: a random key as today.
- Never in the question file (question files are shared and copied into run folders, Q64).
- Printed addresses put the key in URL-encoded form. `READY_JSON` keeps its keys and shapes.

## 2. Key box

- `GET /present` always serves the presenter page (no more 403 page there). With a right `?key=` it sets the
  `ars_pk` cookie as today. `/present/qr`, `/present/page-pic/…` and the `/api/presenter/*` routes still need the key.
- The page takes its key as today: from `?key=` (kept in `sessionStorage`, removed from the address), else from
  `sessionStorage`.
- No key, or a key the server refuses (403): the page shows **only** a key field (`type=password`) with a button
  and the credit line at the bottom. Nothing else: no title page, QR, code or logo. A refused key: the box again,
  with "That key is not right." Paused (429): "Too many wrong keys. Try again in a minute."
- A right key: kept like a key from the address, then the page goes on (to `q=` if given, else where the run is).
- The page's language follows the question file, like the rest of the presenter page (English or Traditional
  Chinese).
- Frames on one page from the same address share `sessionStorage`, so the key is typed once per talk; this is
  checked in the browser check (section 5).

## 3. Wrong-key pause

- Every presenter-key check that fails with a key given (an empty key is not a try) counts one wrong try for the
  visitor and one in total.
- Visitor: the `CF-Connecting-IP` header when the request comes from the computer itself (cloudflared), else the
  client address.
- 8 wrong tries from one visitor within 10 minutes: that visitor's key checks answer 429 (`Retry-After: 60`) for
  60 seconds, whatever key they send. A right key does not clear the count (others may share that address).
- 40 wrong tries in total within 10 minutes: for 60 seconds, key checks answer 429 for every visitor that has not
  given the right key before in this run. Visitors that have keep working.
- Kept in memory only.

## 4. `/present?q=<question id>` and the `goto` action

- New presenter action `goto` with `question: "<id>"`. It needs no `session_id` (the target says what is meant,
  so a repeat is harmless).
- The id is the question's `id` in the question file (choice, text, page and scoreboard items alike). Unknown id:
  `404 {"error": "unknown_question"}`; the page shows a short notice ("No question with id "x" in this file.")
  and stays where the run is.
- The question already shown: nothing happens, in any state (a reload of the same slide must never stop a vote).
- Another question while a vote is open: as if Stop Vote was pressed (`voting_stopped` with `by: "presenter"`,
  the round recorded for players, the usual final grouping and sort pass of text questions, which must still run
  although the round is left at once), then the move.
- Another question while the shown one is still in its reading time: the move. The read round had no votes; it
  ends and is not kept (Next onto it later reads again).
- From the title page: the move.
- **Amended 2026-12-19:** `question: "title"` (`/present?q=title`) is the title page. Already there: nothing
  happens. From a question: the same rules as above (an open vote is stopped first, the round kept, a read round
  not kept), then the run is on the title page as after Previous from the first question (`back_to_title_page`).
  `title` is reserved: the question-file check refuses a question with `id: title`.
- Arriving is exactly arriving by Next/Previous today (`_arrive("next")`): kept rounds come back (Q62), a
  quick-fire question starts reading, a speed round opens, phones follow.
- `present.js` reads `q` on load, sends `goto` once the key is known and before the first draw of the run's
  screen, then removes `q` from the address with `history.replaceState`.

## 5. Checks

- Unit/API tests for: key from flag/env/.env, too short/space refused, random when unset; `/present` without
  key serves the page; the pause (per visitor, total, `CF-Connecting-IP` only from loopback, reset on a right
  key, the right-key visitor keeps working); `goto` in each case above, including the final grouping pass after
  a goto during a text vote.
- A new browser check `tools/embed_check.py`: a page on another port with two frames to `/present?q=…`; the key
  is typed once and both frames work; a reload of the frame during a vote does not stop it; moving to the other
  frame's question stops the vote; clicks inside the frame work. Existing browser checks that open
  `/present?key=` keep passing.

## 6. Decisions and docs

- New `docs/decisions.md` entry **Q66 simple-ars embed** (key, key box, pause, `goto`). It
  replaces Q17's "no new actions" (for `goto` only) and Q16's random-only key. Mark each with "Replaced 2026-12-18 by Q66".
- Update: CLAUDE.md (status, commands, persistence paragraph), README, `docs/for-ai-agents.md` (key variable,
  `goto`), both user manuals, design-plan, product-plan and tunnel-setup, the website (both languages), `.env.example`.
- `docs/todo.md`: a new section for this version; a Muse item if `docs/muse-space/` mentions the key;
  Windows test items.
