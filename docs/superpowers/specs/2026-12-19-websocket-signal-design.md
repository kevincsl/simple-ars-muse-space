# WebSocket signals for voting start and stop — design

Date: 2026-12-19. Branch: `websocket-signal` (not merged into `main` until Samson decides to support it).

## Why

Audience members have asked why voting did not open on their phone the moment the presenter pressed Start Vote. With polling every 2 s, each phone learns about a change somewhere between 0 and 2 s late, depending on when its last poll happened. The fastest-audience podium times each vote from the server's `started_at`, so that delay is luck. Speed rounds (voting opens on Next) have the same gap. Samson also wants phones to show "voting closed" promptly on Stop.

Success: when voting opens or closes, every connected phone shows it within its own network delay, not up to 2 s later. Phones on different carriers will still differ a little; that is accepted and easy to explain.

## Goals

- A WebSocket from each audience phone that carries **signals only**: voting opened, voting closed.
- A phone already on the question applies the change at once, without waiting for a poll; a phone on another page moves to the question at once from the title page, and within a random 0 to 0.6 s from a question page (Samson, 2026-12-19).
- Polling stays exactly as it is today and remains the source of truth. If the WebSocket is blocked, fails or drops, the phone behaves exactly as today.
- Works on macOS, Linux and Windows.

## Non-goals

- No other signal: no question changes, names, pictures, votes, results, word clouds or presenter screen updates over the WebSocket. Next onto an ordinary question still reaches phones by polling.
- No change to how often phones or the presenter poll.
- No WebSocket on the presenter page.
- No SSE (Quick Tunnels don't support it).
- Votes and names stay `POST` requests.
- The Muse build is not changed or tested now (todo item only).

## Anti-goals

- Anything that makes a phone worse off than today when the WebSocket does not work.
- A signal that can put a phone into a state the next poll disagrees with for longer than one poll.
- Any new package: `uvicorn[standard]` already brings in `websockets`; `pyproject.toml` and `uv.lock` stay as they are.

## Approaches considered

- **A. "Ask now" nudge**: the signal carries nothing; each phone polls at once. Smallest change, but one extra round trip after the signal, and every phone polls at the same instant (300 phones exceed the Quick Tunnel's 200 waiting requests; spreading them out brings the luck back).
- **B. The signal carries the change (chosen by Samson)**: "voting opened on question X, round N, T ms left" or "voting closed on question X, round N". A phone on that question applies it at once, then polls as usual to confirm. No extra round trip, no burst for Start and Stop.
- Full state over WebSocket: rejected, signals only. SSE: rejected, Quick Tunnels don't support it.

## Decided (Samson, 2026-12-19)

- No `--http-only` or other switch: each phone detects for itself whether the WebSocket works (see Server).
- Signals are sent at every moment voting opens or closes, whatever caused it:
  - **opens**: Start Vote; Next or Previous onto a question that opens on arrival (speed round `[0, N]`, `[0, 0]`); "Start now" during reading time; reading time running out; Clear on a question that opens by itself; `goto` onto such a question.
  - **closes**: Stop Vote (including the stop `goto` does while voting); the time limit running out.
- Nothing else is signalled.
- Q3 in `docs/decisions.md` is revised on this branch: polling stays; the "no WebSockets" part is replaced by this signal channel; "no SSE" stays.
- Muse: a todo item in `docs/todo.md` to test it there.

## Design

### Server

- New WebSocket endpoint `/api/signal` (no key: it only says what every phone's state poll already says). The server ignores anything a phone sends on it.
- One in-memory set of open sockets. When the engine opens or closes voting (`Engine._open_voting`, `Engine._stop`), it records a pending signal; after the state change, the app sends it to every socket, outside the lock, each send with a short timeout so one slow phone never holds up the others or the lock. Sockets that fail are dropped.
- Messages (JSON text frames):
  - `{"s": "open", "v": <engine v>, "q": <question token>, "session_id": <n>, "time_left_ms": <ms or null>}`
  - `{"s": "close", "v": <engine v>, "q": <question token>, "session_id": <n>}`
  - `v` is the engine's version number after the change, the same number the state poll returns, so a page can tell a poll answer from before the signal from one after it.
- **Timer-driven changes.** `__main__.py` already runs `time_limit_ticks()`, which calls `check_deadline()` under the lock every 0.25 s even when nobody polls. It is reused, with its interval lowered to 0.1 s, so "reading time ran out" and "time limit ran out" send their signals within about 0.1 s.
- Keep-alive: uvicorn's WebSocket ping (default every 20 s) keeps Cloudflare from closing idle connections.
- A cap on open sockets (builder's call, e.g. 2,000); beyond it new sockets are refused and those phones poll as today.
- **Quick Tunnel limit (decided by Samson, 2026-12-19, after the tunnel check).** Open WebSockets count toward the Quick Tunnel's limit of about 200 requests waiting at once (see Tunnel check result). So when simple-ars runs its own Quick Tunnel, the socket cap is **100**: the first 100 phones get signals, later phones poll as today, and at least 100 slots stay free for polls, votes and page loads. With a named tunnel (`--cloudflare-tunnel-config`), `--public-url` or `--no-tunnel` the cap stays 2,000. No setting.
- **Docs and console say it** (Samson, 2026-12-19): the Quick Tunnel is for audiences of up to about 100 people; for bigger audiences use a named tunnel. This goes in the user manuals, `docs/tunnel-setup.md`, the website's "More than 100 people?" section, and the console's Quick Tunnel choice in Settings (a separate console commit).
- **No switch** (Samson, 2026-12-19). Signals are always on, and each phone finds out for itself whether they work: a phone whose socket connects gets signals, and a phone whose socket fails or is blocked (its carrier, a school proxy, a tunnel that drops WebSockets) keeps polling as today. One room can have both kinds of phones at once. The server needs no start-up test or run-wide decision, since it sends only to sockets that are open. Tests block the socket in the browser to check the fallback.
- `events.jsonl`: one event per signal sent, `signal_sent` with `kind`, `session_id` and the number of sockets it went to, so real runs show how many phones were connected.

### Phone pages (`audience.js` and `landing.js`)

Both pages a phone can be on get the socket: the question page (`audience.js`) and the landing page (`landing.js`), where phones wait on the title page and where named-run phones type their name. The most common speed-round moment is Next from the title page onto question 1, when nearly every phone is on the landing page. The socket code is small and is written once in each page (one JS module per page, no shared file), or shared if that stays simple (builder's call).

On the landing page: on `open`, a phone that may move today (`c.token && !needsName()` in `landing.js`) does `location.replace("/q/" + q)` at once; a phone still entering its name stays, as today. `close` is ignored there.

On the question page:

- After the first successful poll, open `ws(s)://<host>/api/signal`. On close or error, reconnect with back-off (e.g. 1 s, 2 s, 5 s, then every 10 s); polling goes on regardless.
- While the tab is hidden: close the socket; reopen when visible (the page already polls once on becoming visible). No work while hidden.
- On `open`:
  - if `q` is this page's token: set `S.status = "voting"`, `S.session_id`, `has_voted = false` when the session id is new, sync the countdown from `time_left_ms`, render, then poll once to confirm, after a random 300 to 1500 ms;
  - otherwise: `location.replace("/q/" + q)` after a random 0 to 600 ms wait (the new page polls as today). **Decided by Samson, 2026-12-19:** the wait spreads the page loads of a speed round, which otherwise came all at once and slowed the Quick Tunnel (see the load check below); a phone may lose up to 0.6 s of answering time, still far less than the up to 2 s of polling alone.
- On `close`: if `q` is this page's token and `session_id` matches, set `S.status = "stopped"`, render, then poll once (the quiz result arrives with that poll). Otherwise ignore it.
- A poll answer older than the last signal applied (its `v` lower than the signal's `v`) is ignored, so a poll sent just before Start and answered just after the signal cannot flip the phone back to waiting. Any poll answer with the same or a higher `v` wins over the signal.
- The audience page stays under 50 KB.

### Presenter page

No change.

## Constraints

- Polling and its ETags, retries and "Reconnecting…" note stay as they are.
- Audience page rules: no new permissions, no wake lock, no work while hidden, `textContent` only.
- The single `asyncio.Lock`: sends happen after releasing it.
- Must work through a Quick Tunnel, a named tunnel and `--no-tunnel`; `--public-url` tunnels that block WebSockets fall back to polling.
- Windows: the Windows session runs the tests and a real-phone check on Windows on this branch.

## Testing

1. **First, a tunnel check** before building: a WebSocket through a Quick Tunnel and a named tunnel stays open for several minutes and delivers messages promptly (sandbox off).
2. Unit tests (fake clock): every opening and closing path sends exactly one signal with the right fields; nothing else sends one; the timer task opens and stops on time.
3. API tests with the TestClient's WebSocket.
4. Browser check `tools/signal_check.py` (Playwright): several phones, starting on the title page; Next onto a speed round moves all phones at once; Start Vote and Stop Vote show on all phones within ~300 ms; a named-run phone still entering its name does not move; with the WebSocket blocked, phones still follow by polling.
5. Load check: `tests/load_test.py` does not exist yet (CLAUDE.md lists it as planned), so a new `tools/signal_load_check.py` simulates about 300 phones that poll as the page does and each hold a signal socket; run through a real Quick Tunnel and a named tunnel: 0 errors, p95 < 500 ms, and every socket gets each signal.
6. Windows: pytest and the browser check on the Windows session.

## Docs to update

`docs/decisions.md` (Q3 revised, new decision for the signal channel), `docs/design-plan.md` (API and phone page), user manual (a short note that phones get voting start and stop at once where the network allows), `CHANGELOG.md` under Unreleased, `docs/todo.md` (Muse test; Windows test). `docs/for-ai-agents.md` only if the self-test contract changes (it does not). CLAUDE.md's architecture notes mention polling only; update them when this is merged.

## Claude's calls (from the builder check)

- The landing page gets the socket too (above).
- Messages carry `v`; older poll answers are ignored (above).
- A 300-phone load test with sockets is part of the testing.
- Open WebSockets count toward the Quick Tunnel limit; Samson chose a cap of 100 sockets on Quick Tunnels (above).

## Left to the builder

Reconnect timings, socket cap value, send timeout, how the pending signal is handed from the engine to the app, exact names in code.

## Tunnel check result

Measured 2026-12-19 with `tools/ws_tunnel_check.py` (sockets held open, pushes timed, 50 polls per second through the same public URL).

- Named tunnel (`vote.ars-voting.site`), 250 sockets held 5 minutes: all 250 opened, none dropped. Three pushes reached every socket in 86 to 119 ms (median about 99 ms, nothing over 1 s). 18000 polls, all 200.
- Quick Tunnel, 250 sockets held 5 minutes: only 200 sockets opened; the other 50 were refused with HTTP 429. While the 200 were open, 17602 of 18000 polls and all three `/push` calls also got 429.
- Quick Tunnel, 150 sockets held 60 seconds: all opened, no drops. Pushes reached all 150 in 10 to 20 ms (one 161 ms outlier). 6000 polls, all 200.

Conclusion: WebSockets work through both tunnels. Open sockets count toward the Quick Tunnel's limit of about 200 requests at once: with 200 open, ordinary requests are refused. The named tunnel has no such limit at 250 sockets. This is the stop condition above; Samson decides before Task 1.

### Load check

Measured 2026-12-19 with `tools/signal_load_check.py` (300 simulated phones, each polling every 2 s with its ETag, one vote per round and one signal socket; Start, Stop and Clear every 20 s for 3 minutes, 9 rounds; the quiz sample with `--ai none`).

- Local (`--no-tunnel`): 30313 polls, 0 errors, p50 4 ms, p95 17 ms, max 84 ms. All 300 sockets connected and every one of the 18 signals reached all 300, slowest delivery 35 ms. 2700 of 2700 votes accepted.
- Quick Tunnel (cap 100): 29182 polls, 0 errors, p50 34 ms, p95 103 ms (one poll took 6.3 s while 300 phones connected at once). Exactly 100 sockets connected and got every one of the 18 signals (slowest 45 ms); 198 were refused with 1013 and kept polling, and 2 sockets failed to connect in the first burst (those phones keep polling too). 2699 of 2700 votes accepted (one arrived just after Stop).
- Named tunnel (`vote.ars-voting.site`, same simple-ars, port 8011 through a copy of the config): 0 errors and all 300 sockets connected and got every signal, but it did not meet the speed rule. Two runs: p50 3.8 s, p95 8.4 to 9.0 s, max 19 to 20 s, about 52 polls a second (9210 and 9299 polls); signals arrived 0.2 to 11 s after the presenter's request, the same for every socket (the delay is on the way through the tunnel, not between sockets). With 100 phones the same tunnel gave p95 198 ms (all signals in time); with 200 phones p95 4.2 s. A plain `/api/healthz` loop through the same tunnel managed 539 requests a second at 177 ms, so the tunnel is not capped at 50 a second in general; the cause was not found (this Mac's connection, Cloudflare's path for this hostname, or many sockets together with many polls). The local and Quick Tunnel runs, with the same 300 phones and the same server, were fast.
- Votes: the server allows 60 votes a second from one address, and through a tunnel every simulated phone shares this Mac's address, so the script spreads votes over 6 s and retries a 429 as the page does; real phones have their own addresses.

Why 14 signals in the comparison runs and 18 in the first runs: not recorded. The script ran a fixed 20 s round and stopped starting rounds near the end, so 14 signals (7 rounds) means each round took about 25 s; the most likely reason is slow presenter calls through the congested named tunnel stretching the rounds (the script's presenter shared the phones' connection pool then). Not verified.

Quick Tunnel runs with the page reactions (2026-12-19, final review fixes; `tools/signal_load_check.py` as rewritten: phones send one confirming poll 300 to 1500 ms after a signal for their own question, and on a speed round they close the socket, load `/q/<token>` with `audience.js` and `audience.css`, make the first poll and reopen the socket; the question file alternates plain questions and speed rounds `time_limit: [0, 20]`; the presenter has its own HTTP client; 3 minutes each, a new Quick Tunnel each time, `--ai none`). Every question change makes every phone load the page, which is today's behaviour too, so the baseline is the same run with `--no-sockets`.

| Run | polls | p50 | p95 | page loads p95 | errors | sockets / signals |
|---|---|---|---|---|---|---|
| 100 phones, no sockets (baseline) | 10161 | 45 ms | 283 ms | 618 ms | none | - |
| 100 phones, sockets, page follows a speed round at once | 11527 | 36 ms | 1311 ms | 3120 ms | none, no 429 | 100 open, every signal reached every socket |
| 100 phones, sockets, 0 to 600 ms wait before following a speed round | 12114 | 34 ms | 419 ms | 1287 ms | none, no 429 | 100 open, every signal reached every socket (slowest 0.5 s while sockets reconnect, otherwise under 130 ms) |
| 300 phones, no sockets (baseline) | 14118 | 393 ms | 5058 ms | 6256 ms | none (19 vote 429s retried) | - |
| 300 phones, sockets (with the 0 to 600 ms wait) | 8326 | 2533 ms | 9939 ms | 10702 ms | 2 ReadError, no 429 | 100 open (251 refused with 1013, 59 failed to connect); 3 signals missed by a connected socket during reconnects |

The socket counts in the 300-phone row add up to more than 300 because a phone refused with 1013 tries again after its 60 s hold, and each try is counted.

Reading: with 100 phones, the signal made every phone load the page in the same instant on a speed round and the Quick Tunnel answered slowly for a few seconds (p95 1.3 s, no 429s); a random 0 to 600 ms wait on the question page (the landing page still moves at once) brings the p95 back under 500 ms. With 300 phones the Quick Tunnel is past what it is meant for (up to about 100 people): even without sockets, every question change makes 300 phones load the page and p95 is 5 s. The cap of 100 stayed; no run gave a 429 on a socket run, so the planned cap of 80 was not needed. Phones that only poll at the same time (all above 100) are slower with sockets open than without (p95 about 10 s against 5 s), which is another reason for a named tunnel above about 100 people.

Sockets or path? (second named-tunnel comparison, 2026-12-19, same server setup, 300 phones, 3 minutes, four runs back to back; `--no-sockets` makes the phones poll and vote the same but open no WebSocket, so delivery is not measured there):

| Run | polls/s | p50 | p95 | max | errors | signal delivery |
|---|---|---|---|---|---|---|
| Named, no sockets (1) | 63.3 | 0.66 s | 6.3 s | 21.8 s | 1 ConnectError | - |
| Named, sockets (2) | 43.3 | 3.8 s | 9.6 s | 19.7 s | none | 14 signals, 300 sockets each, slowest 11.5 s |
| Named, no sockets (3) | 61.6 | 1.65 s | 6.2 s | 20.2 s | 2 ConnectError | - |
| Named, sockets (4) | 40.9 | 3.9 s | 10.5 s | 22.4 s | none | 14 signals, 300 sockets each, slowest 11.8 s |
| Quick Tunnel, no sockets | 145.8 | 34 ms | 64 ms | 1.8 s | none | - |

Reading: through the named tunnel from this Mac, 300 polling phones are already slow without any socket (p95 about 6 s, about 62 polls a second). The 300 open sockets make it worse: polls a second fall by a third (62 to 42) and p50 doubles to triples. So the path is the main limit and the sockets add to it. The Quick Tunnel carries the same polling at 146 polls a second with p95 64 ms, so the limit seems to belong to the named tunnel route from this machine rather than to the server or the script; the cause was not found. Earlier, 100 phones through the named tunnel gave p95 198 ms.

