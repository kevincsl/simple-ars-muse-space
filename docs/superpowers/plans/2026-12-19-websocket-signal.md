# WebSocket Signals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Phones learn the moment voting opens or closes through a signal-only WebSocket, while HTTPS polling stays as it is and remains the source of truth.

**Architecture:** The engine queues a signal in `_open_voting` / `_stop` and hands it out from `_changed()` with the new `v`. A `SignalHub` (new `signals.py`) holds the open sockets of `/api/signal` and sends each signal to all of them from its own asyncio task, outside the engine lock. `audience.js` and `landing.js` open the socket, apply `open`/`close` at once and keep polling; a poll answer older than the last signal is ignored.

**Tech Stack:** Python 3.12, FastAPI/Starlette WebSocket, uvicorn (`websockets` already in `uv.lock` via `uvicorn[standard]`), plain ES module JS, pytest, Playwright for browser checks.

**Spec:** `docs/superpowers/specs/2026-12-19-websocket-signal-design.md`

## Global Constraints

- Branch `websocket-signal` only; never merge into `main`; push only to hand work to the Windows session.
- No new dependency: `pyproject.toml` and `uv.lock` stay unchanged.
- Signals only on voting opened / closed; nothing else is ever sent.
- Polling intervals, ETags, retries and the "Reconnecting…" note unchanged; a phone without a socket behaves exactly as today.
- No switch: no `--http-only` or similar flag.
- No WebSocket on the presenter page; no SSE.
- Audience page < 50 KB; one CSS + one JS module per page; `textContent` only; no work while hidden.
- Sends happen outside `app.state.lock`.
- Socket cap: 100 when simple-ars runs its own Quick Tunnel; 2000 otherwise (Samson, 2026-12-19).
- UI text English / Traditional Chinese (Taiwan) only (no new UI text is expected).
- Never edit `docs/muse-space/`.
- Commit subjects in plain words (they become changelog lines); stage files by name.

## Review Focus

- A phone whose socket is refused or blocked: it must still follow Start/Stop by polling with no error shown. (Task 6 blocks the socket.)
- A poll sent before Start and answered after the signal: the voting form must not flicker back to waiting. (Task 4 unit-style browser step, Task 6.)
- A named-run phone still typing its name when a speed round opens: it must stay on the name box. (Task 5, Task 6.)
- Ctrl-C with sockets open: simple-ars must still stop within a few seconds and write its results. (Task 3.)
- A phone that hides its tab and comes back: the socket closes while hidden and the phone catches up on return. (Task 6.)

---

### Task 0: Tunnel check (gate)

**Files:**
- Create: `tools/ws_tunnel_check.py`

**Interfaces:**
- Produces: a yes/no answer recorded in the spec: do WebSockets work through a Quick Tunnel and a named tunnel, and do open sockets count toward the Quick Tunnel's ~200 waiting-request limit.

- [ ] **Step 1: Write `tools/ws_tunnel_check.py`**: a tiny FastAPI app with `/ws` (sends `{"t": <server ms>}` every 5 s and on demand), `/poll` (returns JSON) and `/push` (sends one message to all sockets); it starts `cloudflared tunnel --url` itself (Quick Tunnel) or takes `--public-url URL` (named tunnel); then opens N sockets (`--sockets`, default 250) through the public URL with `websockets`, keeps them 5 minutes, calls `/push` and measures delivery time on every socket, and meanwhile runs 50 polls per second, counting non-200 answers.
- [ ] **Step 2: Run it outside the sandbox through a Quick Tunnel** (`uv run python tools/ws_tunnel_check.py --sockets 250`). Pass: all sockets stay open 5 min, every push arrives on every socket within 1 s, 0 non-200 polls.
- [ ] **Step 3: Run it through Samson's named tunnel** (`--public-url`), same pass rule.
- [ ] **Step 4: Record the numbers** under a "Tunnel check result" heading in the spec. If sockets count toward the limit (polls get 429s with 250 sockets open), **stop and report to Samson**; do not start Task 1.
- [ ] **Step 5: Commit** `tools/ws_tunnel_check.py` and the spec: "Tunnel check for WebSocket signals".

### Task 1: Engine queues voting open/close signals

**Files:**
- Modify: `src/simple_ars/state.py` (`Engine.__init__`, `_open_voting`, `_stop`, `_changed`)
- Test: `tests/test_signals.py` (new)

**Interfaces:**
- Produces: `Engine.on_signal: Callable[[dict], None] | None` (default `None`). Called once per signal from `_changed()`, after `v` is bumped, with
  `{"s": "open", "v": int, "q": str, "session_id": int, "time_left_ms": int | None}` or
  `{"s": "close", "v": int, "q": str, "session_id": int}`; `q` is `engine.token_for(question_id)`, `time_left_ms` is `engine.time_left_ms()`.

- [ ] **Step 1: Write failing tests** in `tests/test_signals.py` with a list-collecting `on_signal` and a fake clock (as in `tests/test_state.py`). One test each, asserting exactly one signal with the right `s`, `q`, `session_id` and `v == engine.v`:
  - `test_start_vote_sends_open`, `test_stop_vote_sends_close`
  - `test_next_onto_speed_round_sends_open` (`time_limit: [0, 20]`, `time_left_ms` between 19000 and 20000)
  - `test_arrival_on_open_ended_question_sends_open` (`[0, 0]`, `time_left_ms is None`), for Next and for Previous
  - `test_start_now_during_reading_sends_open`, `test_reading_time_over_sends_open` (advance clock, `check_deadline()`)
  - `test_time_limit_over_sends_close` (advance past deadline + grace)
  - `test_clear_on_self_opening_question_sends_open`
  - `test_goto_onto_speed_round_sends_open`, `test_goto_while_voting_sends_close_then_open`
  - `test_no_signal_for_other_changes`: Next onto a plain question, a vote, a name, hide/unhide, Previous to title page → no signal.
  - `test_reading_and_deadline_in_one_tick_sends_open_then_close` (both times passed in one `check_deadline()`): two signals in that order.
- [ ] **Step 2: Run** `uv run pytest tests/test_signals.py -v` → fails (`on_signal` not called).
- [ ] **Step 3: Implement**: `_open_voting` / `_stop` append to `self._pending_signals`; `_changed()` bumps `v`, saves state, then pops each pending signal, adds `v`, and calls `on_signal` (if set; exceptions caught and logged as event `signal_failed`).
- [ ] **Step 4: Run** `uv run pytest -q` → all pass.
- [ ] **Step 5: Commit**: "Engine marks each moment voting opens or closes".

### Task 2: `/api/signal` WebSocket and SignalHub

**Files:**
- Create: `src/simple_ars/signals.py`
- Modify: `src/simple_ars/app.py` (`create_app`)
- Test: `tests/test_signals_api.py` (new)

**Interfaces:**
- Consumes: `Engine.on_signal` (Task 1).
- Produces: `create_app(..., signal_cap: int = 2000)`; `class SignalHub` with `__init__(self, sink, cap: int = 2000, send_timeout: float = 1.0)`, `push(msg: dict) -> None` (sync, from inside the lock: queues only), `async serve(ws: WebSocket) -> None` (accept, register, read and discard until disconnect, unregister), `async close_all() -> None`, `count -> int`. `create_app` builds the hub with `cap=signal_cap`, sets `app.state.signals = hub` and `engine.on_signal = hub.push`; the hub's sender task starts lazily on first `push` or `serve` in the running loop.

- [ ] **Step 1: Write failing tests** with `TestClient.websocket_connect("/api/signal")`:
  - `test_socket_gets_open_and_close`: two sockets; presenter Start then Stop; each socket receives `{"s":"open",…}` then `{"s":"close",…}` with the current `v`.
  - `test_messages_from_phone_are_ignored`: send text; socket stays open, nothing echoed.
  - `test_cap_refuses_extra_socket`: hub with `cap=2`; third connect is closed (code 1013) and the first two still get signals.
  - `test_signal_sent_event`: after Start with two sockets, the sink has an event `signal_sent` with `kind="open"`, `session_id`, `sockets=2`.
  - `test_closed_socket_is_dropped`: close one socket; next signal goes to the other only; `hub.count == 1`.
- [ ] **Step 2: Run** `uv run pytest tests/test_signals_api.py -v` → fails.
- [ ] **Step 3: Implement** `signals.py` (an `asyncio.Queue` plus one sender task; each `send_text` wrapped in `asyncio.wait_for(…, send_timeout)`; failures drop the socket) and the `@app.websocket("/api/signal")` route in `create_app`.
- [ ] **Step 4: Run** `uv run pytest -q` → all pass.
- [ ] **Step 5: Commit**: "Phones can listen for voting start and stop on /api/signal".

### Task 3: Faster deadline ticks and clean shutdown

**Files:**
- Modify: `src/simple_ars/__main__.py` (`time_limit_ticks`, `shut_down`, the `create_app` call)
- Test: `tests/test_cli.py` (or a new test next to the existing shutdown tests)

**Interfaces:**
- Consumes: `app.state.signals.close_all()` (Task 2).

- [ ] **Step 1: Write a failing test** `test_shutdown_closes_signal_sockets`: start the app with uvicorn in-process on a free port, open 3 sockets, trigger shutdown, assert it finishes within 5 s and all sockets got a close.
- [ ] **Step 2: Run it** → fails or hangs past 5 s.
- [ ] **Step 3: Implement**: `create_app(..., signal_cap=QUICK_TUNNEL_SIGNAL_CAP)` (constant `100` in `signals.py`) when simple-ars starts its own Quick Tunnel, else the default 2000 (add a unit test on the function that picks the cap); `time_limit_ticks` sleeps 0.1 s instead of 0.25 s; `shut_down()` awaits `app.state.signals.close_all()` before cancelling side tasks.
- [ ] **Step 4: Run** `uv run pytest -q` → all pass; also run `uv run simple-ars questions/sample.yaml --no-tunnel --no-browser`, open a phone page, Ctrl-C: exits within 5 s and writes `answers.csv`.
- [ ] **Step 5: Commit**: "Timed questions open and close within a tenth of a second; signal sockets close on exit".

### Task 4: Question page listens for signals

**Files:**
- Modify: `src/simple_ars/static/audience.js`

**Interfaces:**
- Consumes: messages from Task 1/2.
- Produces: in `audience.js`, `let signalV = 0`; `function connectSignals()`; `function applySignal(m)`.

- [ ] **Step 1: Implement `connectSignals()`**: called after the first successful `refresh()`; opens `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/signal`; on close/error retries after 1, 2, 5, then every 10 s; closes on `visibilitychange` to hidden and reopens on visible; never touches the "Reconnecting…" note.
- [ ] **Step 2: Implement `applySignal(m)`**: ignore if `m.v <= signalV`; set `signalV = m.v`.
  - `open`, `m.q === token`: `S.status = "voting"`; if `m.session_id !== S.session_id` set `S.session_id`, `S.has_voted = false`, delete `S.you`; `syncDeadline(m.time_left_ms, 0)`; `render()`; then `poll()`.
  - `open`, other token: `location.replace("/q/" + m.q)`.
  - `close`, `m.q === token && m.session_id === S.session_id`: `S.status = "stopped"`; `syncDeadline(null, 0)`; `render()`; `poll()`.
  - anything else: ignore.
- [ ] **Step 3: Guard `refresh()`**: after parsing a 200 answer, if `data.v < signalV` return without assigning `S` (a poll from before the signal).
- [ ] **Step 4: Check size**: `wc -c src/simple_ars/static/audience.js src/simple_ars/static/audience.css src/simple_ars/static/audience.html` total < 50 000.
- [ ] **Step 5: Run** `uv run pytest -q` and `uv run --with playwright python tools/phone_recovery_check.py` → both pass (polling behaviour unchanged).
- [ ] **Step 6: Commit**: "Question page shows voting start and stop the moment they happen".

### Task 5: Landing page listens for signals

**Files:**
- Modify: `src/simple_ars/static/landing.js`

**Interfaces:**
- Consumes: messages from Task 1/2.

- [ ] **Step 1: Implement** the same socket lifecycle as Task 4 Step 1 (copied, one module per page); on `open`: if `!needsName()` then `location.replace("/q/" + m.q)`; `close` ignored.
- [ ] **Step 2: Run** `uv run pytest -q` → pass.
- [ ] **Step 3: Commit**: "Phones waiting on the title page move to a speed round at once".

### Task 6: Browser check

**Files:**
- Create: `tools/signal_check.py` (pattern: `tools/phone_recovery_check.py`, own port 8799)

- [ ] **Step 1: Write the check** with 5 phone pages and a presenter, each case printing PASS/FAIL:
  - phones on the title page; Next onto a `[0, 20]` speed round → all 5 show the answer form within 600 ms of the action's response;
  - Start Vote on a plain question → all show the form within 300 ms; Stop Vote → all show closed within 300 ms;
  - time limit runs out → all show closed within 400 ms of deadline + grace;
  - named run, one phone with the name box open → it stays on the name box when a speed round opens;
  - a phone with `/api/signal` blocked (`page.route` / WebSocket refused) → still shows the form within 2.5 s of Start;
  - a phone whose poll to `/state` is held 500 ms around Start → the form shows at signal time and does not disappear;
  - a hidden page (`page.evaluate` to dispatch `visibilitychange` with `document.hidden` faked, as the recovery check does) has no open socket; on return it shows the current state.
- [ ] **Step 2: Run** `uv run --with playwright python tools/signal_check.py` → all PASS.
- [ ] **Step 3: Run the existing checks**: `keyboard_check.py`, `answer_list_check.py`, `embed_check.py`, `phone_recovery_check.py` → all pass.
- [ ] **Step 4: Commit**: "Browser check for voting start and stop signals".

### Task 7: Load check with 300 phones

**Files:**
- Create: `tools/signal_load_check.py`

- [ ] **Step 1: Write it**: N simulated phones (`--phones`, default 300) with `httpx` + `websockets`, each polling `/api/q/<token>/state` every 2 s with its ETag and holding one socket; a presenter does Start/Stop every 20 s for 3 minutes; reports errors, p95 poll time, and for each signal how many sockets got it and the slowest delivery. Target: `--base URL` (local or public).
- [ ] **Step 2: Run locally** (`--no-tunnel` app on 8000) → 0 errors, p95 < 500 ms, every socket gets every signal.
- [ ] **Step 3: Run through a Quick Tunnel (cap 100) and the named tunnel** (sandbox off) → same pass rule, except that on the Quick Tunnel exactly 100 phones get signals and the other 200 still poll with 0 errors; write the numbers in the spec's "Tunnel check result".
- [ ] **Step 4: Commit**: "Load check: 300 phones polling with signal sockets".

### Task 8: Docs and decisions

**Files:**
- Modify: `docs/decisions.md` (Q3 row; new Q67 row), `docs/design-plan.md` (API list, phone page section), `docs/user-manual.md` and `docs/user-manual.zh-TW.md` (one short note on signals; the Quick Tunnel is for up to about 100 people, use a named tunnel for more), `docs/tunnel-setup.md` (same note in the table and §1), `site/index.html` and `site/zh-tw/index.html` (the "More than 100 people?" section: the Quick Tunnel is meant for up to about 100 people), `CHANGELOG.md` (`## Unreleased`), `docs/todo.md` (Muse: test signals in Muse; Windows: run pytest, `signal_check.py`, real phones), `CLAUDE.md` (stack/architecture lines: polling plus signal socket; new tool commands).

- [ ] **Step 1: Q3** becomes: "Short polling (phones 2s, presenter 1s) is the source of truth. No SSE. A signal-only WebSocket tells phones when voting opens or closes (Q67)." Why column: keep "Quick Tunnels don't support SSE; polling is simplest and adequate for 100 users." and add "Signals remove the 0–2 s wait at Start and Stop."
- [ ] **Step 2: Q67** row, dated 2026-12-19 (Samson): what is signalled (the list from the spec), message format, no switch, each phone detects for itself, title page included, `v` guard; why: audience asked why voting did not open when Start was pressed; fastest podium and speed rounds fairer.
- [ ] **Step 3: The rest** of the files above, plain words, no design reasons in the manual.
- [ ] **Step 4: Run** `uv run pytest -q` (site and docs tests) → pass.
- [ ] **Step 5: Commit**: "Docs: voting start and stop reach phones at once".

### Task 9: Console: Quick Tunnel choice says up to about 100 people

**Files:**
- Modify: `console/src/simple_ars_console/static/i18n/en.json` and `zh-TW.json` (`settings.tunnel_quick_hint`), `console/CHANGELOG.md` (Unreleased), console manuals under `console/docs/` where they describe the Quick Tunnel choice.

- [ ] **Step 1:** `settings.tunnel_quick_hint` becomes "Works on any network. A new address for every class. For up to about 100 people; for more, use your Cloudflare named tunnel." / 「任何網路都可以用，每堂課的網址都不同。適合 100 人左右；人更多時請用你的 Cloudflare 具名 tunnel。」 (the console's existing wording: 具名 tunnel).
- [ ] **Step 2:** Same note in the console manuals and changelog.
- [ ] **Step 3: Run** `uv run --directory console pytest -q` and `uv run --directory console --with playwright python tools/ui_check.py` → pass.
- [ ] **Step 4: Commit** (console files only, separate from core commits): "Console: the Quick Tunnel choice says it is for up to about 100 people".

### Task 10: Windows handoff

- [ ] **Step 1:** `git fetch`, confirm nothing to merge, `uv run pytest -q`, then `git push -u origin websocket-signal`.
- [ ] **Step 2:** Message the Windows session (SendMessage): check out `websocket-signal`, run `uv run pytest`, `uv run --with playwright python tools/signal_check.py`, a real run with `--no-tunnel` and two phones (Start/Stop/speed round), Ctrl-C exits cleanly; push any fixes to the branch and report.
- [ ] **Step 3:** Pull its commits (fetch + merge, never `pull --rebase`), re-run the tests, mark the Windows todo item done.
