# Earlier preloading, preload counter, Quick Tunnel echo test — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Phones preload the next question's pictures during the current vote, the presenter sees how many phones have them, and a Quick Tunnel is proven by an echo round trip before anything is shown.

**Architecture:** `next_pictures` drops its state condition and gains a `next_key`; phones send `X-ARS-Ready: <key>` on their normal polls once every next picture loaded; a small in-memory `PreloadTracker` (new `preload.py`) counts devices seen in the last 30 s, and the presenter payload/ETag carry the counts without touching `v`. `tunnel.py` gets `echo_test()` (IP found via DoH at 1.1.1.1, else `api.trycloudflare.com`'s IP, request sent with the new host name as TLS server name) and `QuickTunnel` only resolves `first_url` after a pass, killing and retrying otherwise.

**Tech Stack:** Python 3.12, FastAPI, httpx, plain ES modules; pytest, Playwright check scripts.

**Spec:** `docs/superpowers/specs/2026-12-13-preload-and-tunnel-check-design.md`

## Global Constraints

- Work on main, commit per task with plain-words subjects ending `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; never push; never modify `docs/muse-space/`.
- English in shared docs; Traditional Chinese (Taiwan) only in zh-TW text; never Simplified. No prices, no group labels.
- Phones: no extra requests, poll every 2 s as now, no work while `document.hidden`, no `innerHTML`, phone page stays under 50 KB (`tests/test_api.py` budget test).
- Counter changes must not bump `engine.v`; phones keep their 304s.
- "Seen" window: 30 s. Ready = seen devices whose last `X-ARS-Ready` equals the current `next_key`. Named runs: Ready and Total count only guests with a name; anonymous: Ready only, no total.
- Counter shown only when the next question has pictures (title page → question 1). Text: `Next pictures: 37 / 42` / `Next pictures: 37 phones`; zh-TW `下一題圖片：37 / 42` / `下一題圖片：37 支手機`.
- Status line: tunnel status left, credit line centered, counter right; inside the 1280×720 stage.
- Tunnel: at most 5 tunnels in all (no-address failures and failed echoes share the count); after a failed echo kill cloudflared and wait 3 s; no-address failures keep today's 2/4/8… s back-off; echo retried for about 30 s per tunnel; a pass sets status `ready` and skips `_verify` for that tunnel; after the first pass simple_ars never tests or kills the tunnel; later cloudflared exits behave as today.
- Nothing printed (Presenter, Presenter Remote, Audience lines), no browser opened, until the first pass. Named tunnels, `--public-url`, `--no-tunnel` unchanged.
- `/healthz` without `echo` still answers `ok` (used by `--public-url` and today's `_verify`).

## Review Focus

1. A poll with no device id (first visit, cookies blocked) or a malformed `X-ARS-Ready` value must not crash or count — Task 1 test `test_tracker_ignores_missing_device_and_junk_key`.
2. A key for an older set (presenter moved on, phone still sends the previous key) must not count as ready — Task 1 test `test_old_key_not_ready`.
3. A next picture that fails to load: the phone never sends the key and does not hammer the server; it retries only via the next poll's list — Task 2 check in `tools/pictures_check.py` (block one URL, assert no key header, request count stays ≤ polls).
4. `/healthz?echo=` with odd characters or overlong values must not reflect arbitrary text — Task 3 test `test_healthz_echo_only_safe_words`.
5. A machine where 1.1.1.1 is blocked must still test through `api.trycloudflare.com`'s IP and never look up the new name with the system resolver — Task 3 test `test_edge_ip_falls_back_without_resolving_new_name`.

---

### Task 1: Server — earlier `next_pictures`, `next_key`, preload tracker, presenter counts

**Files:**
- Create: `src/simple_ars/preload.py`
- Modify: `src/simple_ars/app.py` (`next_pictures`, `/api/current`, `/api/q/{token}/state`, `/api/presenter/state`, `presenter_payload`)
- Test: `tests/test_preload.py`; update existing `next_pictures` tests in `tests/test_pictures_api.py` that assert "empty while voting".

**Interfaces:**
- Produces:
  - `preload.WINDOW_S = 30.0`
  - `preload.next_key(urls: list[str]) -> str` — first 10 hex chars of sha256 of `"\n".join(urls)`; `""` for an empty list.
  - `class PreloadTracker`: `seen(device: str | None, ready: str | None, now: float | None = None) -> None` (ignores `None` device; keeps only a ready value matching `^[0-9a-f]{10}$`, else stores None); `counts(key: str, guests: set[str] | None, now: float | None = None) -> tuple[int, int | None]` (ready, total; total None when `guests is None`; with `guests` both numbers count only devices in it). Prunes entries older than the window.
  - Phone JSON (`/api/current` and question state): `next_pictures` (as now) plus `next_key` when non-empty.
  - Presenter JSON: `"preload": {"ready": int, "total": int | None}` only when the next question has pictures. Presenter ETag becomes `f'"{engine.v}-{ready}-{total}"'` (or `"{v}"` with no preload).
  - `app.state.preload` holds the tracker (Task 4 checks may read it).
- `next_pictures(engine, store)` now: title page → question 1's; any question in any state or a scoreboard → next question's; last item → `[]`.

- [ ] **Step 1: Write failing tests** in `tests/test_preload.py`:
  - `test_next_key_stable_and_empty`: same list → same 10-hex key; `[]` → `""`.
  - `test_counts_named_and_anonymous`: d1, d2, d3 seen with key K, d4 seen with another key; `counts(K, None) == (3, None)`; `counts(K, {"d1", "d2", "d4", "d9"}) == (2, 3)` (d9 never seen, d3 not a guest).
  - `test_window_drops_gone_phones`: a device seen at t=0 is gone from both numbers at t=31.
  - `test_old_key_not_ready` (Review Focus 2).
  - `test_tracker_ignores_missing_device_and_junk_key` (Review Focus 1): `seen(None, K)` adds nothing; `seen("d", "<script>")` counts as seen, not ready.
  - API (use the app fixtures in `tests/test_pictures_api.py`): `test_next_pictures_while_voting` — after `start`, question state has the next question's URLs and `next_key`; `test_ready_header_counts_on_304` — a phone poll with `If-None-Match` that returns 304 but carries `X-ARS-Ready` still makes presenter `preload.ready == 1`; `test_counts_do_not_bump_v` — `engine.v` unchanged by polls with headers; presenter ETag changes when ready changes; `test_no_preload_without_next_pictures` — last question or next without pictures → no `preload` key.
- [ ] **Step 2:** Run `uv run pytest tests/test_preload.py -q` — expect failures (module missing).
- [ ] **Step 3:** Implement `preload.py`; in `app.py` create the tracker in `create_app`, call `seen(device, request.headers.get("x-ars-ready"))` in `/api/current` and `/api/q/{token}/state` **before** the 304 check, simplify `next_pictures`, add `next_key`, add `preload` to `presenter_payload` (guests = `set(engine.players.guests)` filtered to named guests when `engine.named`, else None) and the ETag change.
- [ ] **Step 4:** `uv run pytest -q` — all green (update the old "empty while voting" expectations to the new rule).
- [ ] **Step 5:** Commit: "Phones get the next question's pictures during the vote, and the server counts which phones have them".

### Task 2: Phones — preload during the vote and send `X-ARS-Ready`

**Files:**
- Modify: `src/simple_ars/static/audience.js`, `src/simple_ars/static/landing.js`
- Test: `tools/pictures_check.py`

**Interfaces:**
- Consumes: `next_pictures`, `next_key` (Task 1).
- Produces: header `X-ARS-Ready: <next_key>` on every poll once all URLs of that `next_pictures` loaded successfully (both pages). No header otherwise.

- [ ] **Step 1:** Extend `tools/pictures_check.py`: while voting is open on question 1, the phone requests question 2's pictures (server-side request counter) after question 1's own; after they load, the phone's next poll carries `X-ARS-Ready` equal to the state's `next_key`; Review Focus 3: with one next URL made to fail (route abort), no `X-ARS-Ready` is sent and that URL is requested at most once per poll.
- [ ] **Step 2:** Run `uv run --with playwright python tools/pictures_check.py` — new checks fail.
- [ ] **Step 3:** Implement: the loader records which `next_key` is complete (all its URLs in `loaded`); the poll functions add the header when the current `next_key` is complete. Current question's own pictures still load first (existing order). Keep the loader's hidden-pause; update the Q42 comment.
- [ ] **Step 4:** Re-run the picture check and `uv run --with playwright python tools/phone_recovery_check.py`; `uv run pytest -q` (page-size budget).
- [ ] **Step 5:** Commit: "Phones load the next question's pictures while people answer and tell the server when they have them".

### Task 3: Quick Tunnel echo test

**Files:**
- Modify: `src/simple_ars/tunnel.py`, `src/simple_ars/app.py` (`/healthz`), `src/simple_ars/__main__.py` (startup wait/prints)
- Test: `tests/test_tunnel.py`, `tests/test_api.py` (healthz)

**Interfaces:**
- Produces:
  - `/healthz?echo=<w>`: answers `w` when `w` matches `^[A-Za-z0-9]{8,32}$`; otherwise `ok` (as without echo).
  - `tunnel.ECHO_RETRY_WAIT_S = 3.0`, `tunnel.ECHO_TIMEOUT_S = 30.0`, `tunnel.REGISTER_TIMEOUT_S = 20.0`, `STARTUP_ATTEMPTS = 5` (shared).
  - `async def edge_ip(host: str) -> str | None` — A record from `https://1.1.1.1/dns-query?name=<host>&type=A` (`accept: application/dns-json`); if that fails, the IP of `api.trycloudflare.com` via the normal resolver; never resolves `host` itself.
  - `async def echo_test(url: str, timeout: float = ECHO_TIMEOUT_S) -> bool` — random word (`secrets.token_hex(8)`), GET `https://<ip>/healthz?echo=<word>` with `Host: <host>` and httpx request extension `sni_hostname=<host>`, retried until `timeout`; True only when the body equals the word.
  - `QuickTunnel`: `first_url` resolves only after the first passed echo; `on_status("ready", url)` on pass; progress lines on stderr: `Testing the tunnel (try N of 5)…`, `Tunnel failed its test; starting a new one in 3 s (try N of 5)`; after 5 tries `TunnelSetupError` naming the last reason. After the first pass, later URLs use today's `_verify` path.
- `__main__`: startup wait for `first_url` raised from 120 s to 600 s; message text otherwise unchanged.

- [ ] **Step 1: Write failing tests:**
  - `test_healthz_echo_only_safe_words` (Review Focus 4): `abc123def456` → echoed; `<b>x</b>`, a 100-char word, empty → `ok`; no `echo` → `ok`.
  - `test_echo_pass_resolves_first_url`: fake cloudflared prints URL and a `Registered tunnel connection` line; `echo_test` patched True → `first_url` is the URL, statuses end with `ready`, cloudflared started once.
  - `test_failed_echo_restarts_after_3s`: patched echo False then True → two cloudflared starts, a recorded sleep of 3.0, first_url is the second URL.
  - `test_five_failures_shared_count`: 2 no-address failures + 3 failed echoes → `TunnelSetupError` with "5 tries"; exactly 5 cloudflared starts.
  - `test_no_retest_after_pass`: after pass, the fake's process exits; the restart uses `_verify` (patched) and `echo_test` is not called again.
  - `test_edge_ip_falls_back_without_resolving_new_name` (Review Focus 5): DoH request raises; `socket.getaddrinfo`/resolver patched to record names → only `api.trycloudflare.com` asked, returned IP used.
  - `test_echo_test_requires_same_word`: mock transport answering `ok` → False; answering the word → True; Host header and `sni_hostname` set to the trycloudflare host.
- [ ] **Step 2:** `uv run pytest tests/test_tunnel.py tests/test_api.py -q` — new tests fail.
- [ ] **Step 3:** Implement as in Interfaces. The fake cloudflared in tests needs the registered line; keep `sleep 30` behavior. Wait for the registered line up to `REGISTER_TIMEOUT_S`, then run `echo_test` anyway (it is the real proof).
- [ ] **Step 4:** `uv run pytest -q` all green. Then one live run with the sandbox disabled: `uv run simple-ars questions/sample-pictures.yaml` → terminal shows the test line, then the addresses; open the Audience URL from a phone or `curl`. Record the result in the report.
- [ ] **Step 5:** Commit: "Quick Tunnel is proven with an echo through the tunnel before the addresses are shown; a tunnel that fails is replaced".

### Task 4: Presenter status line — credit centered, counter right

**Files:**
- Modify: `src/simple_ars/static/present.js` (`updateStatus`), `src/simple_ars/static/app.css` (`.status`), `src/simple_ars/i18n.py` (two strings)
- Test: `tools/pictures_check.py`

**Interfaces:**
- Consumes: presenter `preload` (Task 1).
- Produces: i18n keys `next_pictures_total` (`"Next pictures: {ready} / {total}"`, `"下一題圖片：{ready} / {total}"`) and `next_pictures_phones` (`"Next pictures: {ready} phones"`, `"下一題圖片：{ready} 支手機"`), shown through the same `inline()` helper as `names_unchecked` (bilingual files follow its existing rule).

- [ ] **Step 1:** Extend `tools/pictures_check.py`: on the title page and while voting on question 1 the presenter shows `Next pictures: 1 / 1` (named file) or `Next pictures: 1 phones` (anonymous) after the phone preloaded; on a question whose next has no pictures the counter is absent; status line stays inside 1280×720, credit horizontally centered within ±4 px of the stage center; a file without pictures has no counter.
- [ ] **Step 2:** Run the check — new assertions fail.
- [ ] **Step 3:** Implement: status line as three areas (left items, centered credit, right counter) in CSS grid or flex; counter element only when `S.preload` exists.
- [ ] **Step 4:** Re-run `tools/pictures_check.py` and `uv run pytest -q`. Take screenshots of the status line (named and anonymous) to `$TMPDIR` and look at them.
- [ ] **Step 5:** Commit: "Presenter screen shows how many phones have the next question's pictures; the credit line moves to the center".

### Task 5: Docs, decisions, screenshots

**Files:**
- Modify: `docs/user-manual.md`, `docs/tunnel-setup.md`, `docs/decisions.md` (amend Q42; add Q43 under Hosting and network, Q44 under Presenter), `README.md`, `site/question-file.html`, `site/zh-tw/question-file.html`, `.claude/skills/make-ars-questions/rules.md`, `CHANGELOG.md` (`## Unreleased`), `CLAUDE.md` (Status sentence), website screenshots via `uv run --with playwright python tools/site/screens.py` (and `--pictures`).

- [ ] **Step 1:** Update every sentence that says phones load pictures "only on the title page, after Stop, or on a scoreboard" / "never while a vote is open" (grep for `after Stop`, `never while a vote`, `停止投票後`, `one question ahead`) to: right after the current question's own pictures, also during the vote. Manual: a plain note that the next question's pictures are on the phones during the current vote, so a determined student could find them in the browser's developer tools; the teacher decides whether that matters.
- [ ] **Step 2:** Manual: a "Next pictures" counter section — what the numbers mean (ready / phones seen in the last 30 s; anonymous: ready only), when to press Next, that a phone that leaves drops out after 30 s, and a slow phone stays in the total. zh-TW pages only where they already describe loading.
- [ ] **Step 3:** Manual and `tunnel-setup.md`: the startup echo test, `Testing the tunnel (try N of 5)…`, retries, what to do after 5 failures (`--public-url` / `--no-tunnel`).
- [ ] **Step 4:** decisions.md Q42 amendment (dated 2026-12-13, Samson) and Q43, Q44 with their whys; CHANGELOG line; CLAUDE.md status sentence.
- [ ] **Step 5:** Re-run the screenshot script (both modes), look at the presenter PNGs, `uv run pytest -q` (site tests), commit: "Manual, website and decisions explain earlier preloading, the Next pictures counter and the tunnel test".
