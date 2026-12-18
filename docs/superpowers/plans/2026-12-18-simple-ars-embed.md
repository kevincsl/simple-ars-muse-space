# simple-ars embed Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A presenter key you set, a key box on `/present`, `/present?q=<id>` (action `goto`), a wrong-key pause, and resume removed (core 2.0.0).

**Architecture:** Key settings resolved in `__main__.py` before the engine starts; the key check in `app.py` gains a small in-memory limiter; `goto` is a new engine action reusing `_stop`, leave and `_arrive("next")`; `present.js` gets a key box and sends `goto` once on load. Resume CLI code goes; `Engine.snapshot/resume` stay for `finish.py`.

**Tech Stack:** Python 3.12, FastAPI, pytest, plain ES modules, Playwright browser checks.

**Spec:** `docs/superpowers/specs/2026-12-18-simple-ars-embed-design.md`.

## Global Constraints

- Worktree `/Users/samson/caGit/simple-ars-wt/embed`, branch `simple-ars-embed`. Commit each task; stage files by name only (never `git add -A`/`-a`); never push.
- Commit trailers on every commit:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01EQPZsPMoqMokBPDKMrNovp`
- Commit subjects in plain words for people running simple-ars (they become changelog lines).
- These commits never touch launchers built on simple-ars. The core `pyproject.toml`/`uv.lock` do not change.
- Never edit `docs/muse-space/`. UI text: English and Traditional Chinese (Taiwan) only; never Simplified Chinese. Say "audience"/聽眾, never guest/student in new text. Render user text with `textContent`. No `confirm()`, no CDNs, no build step.
- Exact values: env `SIMPLE_ARS_PRESENTER_KEY`; flag `--presenter-key`; key 4–200 chars, no whitespace/control chars inside; pause after **8** wrong tries per visitor or **40** in total within **10 minutes**, for **60 s**, HTTP 429 with `Retry-After: 60`; action name `goto` with field `question`; unknown id → 404 `{"error": "unknown_question"}`; decision number **Q66**.
- Core tests: `uv run pytest` (850 pass at start).

## Review Focus

- A reload of the frame on the question being voted on must never stop the vote (`goto` to the shown question is a no-op in every state).
- `goto` during a text vote must still run the final grouping/sort pass for the round it leaves.
- The pause must not lock out the presenter who already gave the right key during a total pause.
- `CF-Connecting-IP` must be trusted only from loopback; a LAN phone could otherwise pick any "visitor" name.
- `simple-ars-report` must still finish a run that did not stop (it uses `Engine.resume`).

---

### Task 1: Presenter key from flag, environment or .env

**Files:** Modify `src/simple_ars/__main__.py`, `.env.example`; Test `tests/test_cli.py` (or a new `tests/test_presenter_key.py`).

**Interfaces:** Produces `presenter_key_setting(args, environ) -> str | None` (raises/prints and exits 2 on a bad key) in `__main__.py`; the engine gets the set key or `secrets.token_urlsafe(18)`.

- [ ] Tests: flag wins over env; env from `./.env` works; `"  1234 "` → `"1234"`; `"123"`, `"12 34"`, a 201-char key → exit 2 with a message naming the rule; unset → random (18-byte urlsafe). Printed presenter addresses URL-encode the key (a key with `&`/`#`).
- [ ] Implement; add a commented `SIMPLE_ARS_PRESENTER_KEY=` block to `.env.example` (what it is, at least 4 characters).
- [ ] `uv run pytest` passes. Commit: "You can set your own presenter key with --presenter-key or SIMPLE_ARS_PRESENTER_KEY".

### Task 2: Key box on /present

**Files:** Modify `src/simple_ars/app.py` (`/present` route), `src/simple_ars/static/present.js`, `present.html`/`app.css` as needed; Test `tests/test_app.py` (or the file covering `/present`).

**Interfaces:** `GET /present` → 200 always; cookie only with a right `?key=`. `present.js`: `askKey(message?)` draws only the key form + credit line.

- [ ] Tests: `/present` without key → 200 and the page; with right `?key=` → cookie set; wrong `?key=` → 200, no cookie; presenter APIs still 403 without key.
- [ ] Implement the page: no key → key box; 403 on the first state call → box with "That key is not right." / 「金鑰不對。」; 429 → "Too many wrong keys. Try again in a minute." / 「錯誤次數太多，請一分鐘後再試。」; right key → stored in `sessionStorage` like a key from the address, then the normal page. Field `type=password`, label "Presenter key" / 「主持人金鑰」. Language as the rest of the page. Replace the old "Presenter key missing" fatal message.
- [ ] Commit: "The presenter page asks for the key when the address has none, instead of an error".

### Task 3: Wrong-key pause

**Files:** Modify `src/simple_ars/app.py` (`check_key` and the routes using it; a small limiter class, or in a new `src/simple_ars/keyguard.py`); Test new `tests/test_keyguard.py`.

**Interfaces:** `KeyGuard(now=time.monotonic)` with `check(visitor: str, given: str, right: str) -> "ok" | "wrong" | "paused"`; routes map `paused` → 429 + `Retry-After: 60`, `wrong` → 403 as today. Visitor = `CF-Connecting-IP` only when `request.client.host` is loopback, else `request.client.host`.

- [ ] Tests (with a fake clock): 8 wrong → 9th try paused even with the right key; after 60 s right key works; right key resets the count; empty key never counts; 40 wrong from many visitors → a new visitor is paused, a visitor who gave the right key before is not; tries older than 10 min drop off; header ignored from a non-loopback client.
- [ ] Commit: "After 8 wrong presenter keys, the presenter page pauses that visitor for a minute".

### Task 4: goto and /present?q=

**Files:** Modify `src/simple_ars/state.py` (ACTIONS, `goto`), `src/simple_ars/app.py` (action route: `question` field, 404), `src/simple_ars/static/present.js`, and whatever triggers the final grouping/sort pass (`grouping.py`) if it only looks at the current round; Test `tests/test_state.py`, `tests/test_app.py`, grouping tests.

**Interfaces:** `Engine.act("goto", session_id=None, question="<id>")` (match the existing action signature); raises the existing not-found style error mapped to 404 `unknown_question`.

- [ ] Tests: same question in idle, voting, reading, stopped → nothing changes (no events); other question while voting → `voting_stopped` `by: presenter`, round kept, arrive at target; while reading → move, read round not kept; from title page → move; target with a kept round → it comes back; quick-fire target starts reading; unknown id → 404; a text question left by goto during voting still gets its final grouping (and sort when `sort_answers`) pass.
- [ ] `present.js`: read `q` on load; after the key is known send `goto` once, before the first draw; unknown → short notice "No question with id "x" in this file." / 「這個檔案裡沒有 id 為「x」的題目。」; then `history.replaceState` without `q` (keep other params).
- [ ] Commit: "/present?q=<question id> opens that question (for slides that show the presenter screen)".

### Task 5: Remove resume from the command line

**Files:** Modify `src/simple_ars/__main__.py`, `src/simple_ars/state.py` (only resume-CLI leftovers such as `resumed_url` if unused), `src/simple_ars/storage.py` (`latest_run` if unused); Tests `tests/test_resume.py`, `tests/test_cli.py`, `tests/test_storage.py`, `tests/test_finish.py`.

- [ ] Tests: `--resume X`, `--resume-last`, `--new-session` → exit 2 with "`--resume` was removed in 2.0.0. Start the talk again; `simple-ars-report RUN_DIR` makes the report of an earlier run." (name the flag used); a start never asks anything about earlier runs; `finish.py` tests still pass.
- [ ] Remove CLI-only code and tests; keep and rename engine rebuild tests that `finish.py` needs.
- [ ] Commit: "Resume is removed: --resume, --resume-last and --new-session now stop with a note; every start is a new run".

### Task 6: Browser check for embed

**Files:** Create `tools/embed_check.py`; adjust other `tools/*_check.py` only if they relied on the 403 page or resume.

- [ ] The check starts simple-ars `--no-tunnel --presenter-key 2468` on a free port with a sample file, serves an HTML page on another port with two iframes (`/present?q=<id1>`, `/present?q=<id2>`), types the key once in one frame and sees both frames work; starts a vote in frame 1, reloads frame 1 → still voting; clicks in frame 2 → vote 1 stopped and the run on question 2; a wrong key 8 times → the pause message.
- [ ] Run it and `keyboard_check.py`, `phone_presenter_check.py`. Commit: "Browser check for simple-ars embed".

### Task 7: Decisions and docs

**Files:** `docs/decisions.md`, `CLAUDE.md`, `README.md`, `docs/for-ai-agents.md`, `docs/user-manual.md`, `docs/user-manual.zh-TW.md`, `docs/design-plan.md`, `docs/product-plan.md`, `docs/tunnel-setup.md`, `docs/testing-and-releasing.md`, `site/index.html`, `site/zh-tw/index.html`, `docs/todo.md`, `CHANGELOG.md` (Unreleased).

- [ ] Q66 "simple-ars embed" and "Replaced 2026-12-18 by Q66" notes on Q16, Q17 (no-new-actions part), Q27, Q62 (survives --resume), Q64 (replaced on every --resume).
- [ ] Every mention of resume flags/prompt goes or becomes the new way (start again; report from the run folder). Manuals say what and how (an "Embed the presenter screen in slides" part: set the key, the address with `?q=`, type the key once). No prices.
- [ ] `docs/todo.md`: new section "Since core 1.10.0 and console 1.5.0 (main at 9fb0ec8, 2026-12-18)" with Windows test items for embed and a Muse item if `docs/muse-space/` mentions resume or the presenter key (`git grep -n -i "resume\|presenter key" docs/muse-space`).
- [ ] Commit: "Docs for simple-ars embed; resume removed from every manual".
