# Earlier picture preloading, a preload counter, and a Quick Tunnel echo test

Status: draft for Samson, 2026-12-13 (builder check done).

## Why

Samson tested pictures (decisions.md Q42) and found three things to improve before using it in class:

1. Phones start fetching the next question's pictures only after Stop. That leaves little time between Stop and Next on a slow network. Phones should start as soon as the current question and its own pictures are loaded, while people are still answering.
2. A few times a Quick Tunnel looked established but did not work. The audience must never scan a QR code for a broken tunnel and then wait while the presenter restarts everything.
3. The presenter has no way to tell when every phone has the next question's pictures. During a graded test the teacher wants to press Next only when everyone is ready.

## Goals

- Phones load the next question's pictures right after the current question's own pictures, whatever the vote state.
- The presenter screen shows how many phones have the next question's pictures, so the presenter knows when to press Next.
- With a Quick Tunnel, nothing is shown to anyone until a real round trip through the tunnel has worked; a tunnel that fails the test is replaced before anyone sees it.

## Non-goals

- No protection against a student who opens the browser's developer tools to look at the next question's pictures early (Samson: the teacher manages a graded test; the manual says plainly that the pictures are on the phones during the current vote).
- No change for named tunnels, `--public-url` or `--no-tunnel`.
- No test or restart of a Quick Tunnel after it has passed once (Samson: "just let it be"). If cloudflared exits later, today's behavior stays.
- No per-phone list for the presenter; only the counts.

## Anti-goals

- Phones must not poll more often or send extra requests for the counter.
- The counter must not make phones lose their 304 (not modified) answers: changing counts must not bump the global version `v` that phones use.
- A good tunnel must not be thrown away because the laptop's own DNS has not learned the new trycloudflare name yet (a known macOS delay of up to a minute).

## Approaches considered

Preload counter:

- **A. Ride on existing polling (chosen by Samson).** After a phone has loaded every picture of the next question, its regular poll requests carry a small tag naming what it has. The server keeps, per device, the last tag and when it was last seen, and counts. No extra requests; a phone that leaves stops polling and drops out after 30 s.
- B. One extra "done" request per phone when its preload finishes. Simpler to picture, but about 100 requests arrive together on every question, and a phone that leaves stays counted.

Tunnel test:

- **Echo through the tunnel, looking the name up with Cloudflare's public DNS (chosen).** It proves the whole public path works and avoids the laptop's DNS cache.
- Trusting cloudflared's "Registered tunnel connection" log line alone was rejected: it does not prove the public address answers.
- Testing with the laptop's normal DNS (today's `/healthz` check) was rejected: on macOS it can fail for a working tunnel and would make the tool throw good tunnels away.

## 1. Earlier preloading (changes Q42)

- The server's `next_pictures` lists the next question's pictures whenever there is a next question: on the title page (question 1's), on any question in any state (idle, reading, voting, stopped), and on a scoreboard. Never the question after the next one.
- The phone loads, one picture at a time, first the current question's own pictures and then the next question's. This order already exists in `audience.js`; it now applies during voting too. The landing page (title page) keeps loading question 1's pictures.
- Loading still pauses while the page is hidden.
- Decisions.md Q42 is amended: "only after Stop" becomes "right after the current question's own pictures". The reason: more time to load on slow networks. Fairness was weighed and left to the teacher (non-goals).

## 2. Preload counter on the presenter screen

What phones send:

- Along with `next_pictures` the server sends a short key that names that set of pictures (for example a hash of the URL list). Name and form are the builder's.
- When a phone has loaded every URL of the current `next_pictures` successfully, every following poll (`/api/current` from the landing page, `/api/q/<token>/state` from question pages) carries that key in a request header, `X-ARS-Ready`. A failed picture is retried on the next poll's `next_pictures` and the key is not sent until all are loaded.
- The header is read before the ETag check, so 304 answers still count.

What the server counts (in memory only, not in `state.json`, not logged per poll):

- For each device: when it was last seen polling, and its last `X-ARS-Ready` key.
- "Seen" means a poll within the last 30 s.
- **Ready** = devices seen whose key equals the key of the current `next_pictures`.
- **Total** (named runs only) = guests with a name who were seen. In named runs Ready also counts only guests with a name.
- Anonymous runs show Ready only.

What the presenter sees:

- The presenter state carries the two numbers only when the next question has pictures; otherwise nothing.
- The status line at the bottom of the presenter screen gets three parts: tunnel status on the left (as now), the credit line in the center, the counter on the right.

```
Public URL ready      Simple Audience Response System by Samson Chen, …      Next pictures: 37 / 42
```

  Anonymous: `Next pictures: 37 phones`. In zh-TW: `下一題圖片：37 / 42` and `下一題圖片：37 支手機`. Wording may be tuned by the builder within this meaning.
- The counter changes are carried in the presenter's own ETag, not by bumping `v`. The presenter polls every second, so the number is at most about 3 s behind (phones poll every 2 s).
- On the title page the counter is about question 1's pictures.
- Phones never see the counter (results stay presenter-only).

## 3. Quick Tunnel echo test

- `/healthz` takes an optional `echo` value (a short random word made at each test) and answers with it. Without `echo` it answers `ok` as now.
- When cloudflared prints the trycloudflare address, simple_ars:
  1. waits until cloudflared logs a registered connection (up to a limit the builder picks);
  2. finds an IP for the address without asking the laptop's DNS about the new name: first Cloudflare's public DNS over HTTPS at 1.1.1.1 (an IP, so no lookup is needed to reach it); if that is blocked (some school or company networks), the IP of `api.trycloudflare.com`, an old name the laptop already resolves fine, since Cloudflare's edge routes by host name. Never the normal lookup of the new name, which on macOS can fail for a working tunnel and cache "not found" (*builder-check answer, Claude's call*);
  3. sends `GET <address>/healthz?echo=<word>` to that IP with the right host name (TLS server name) and checks that the same word comes back;
  4. retries the request for up to about 30 s in all (new names can take a few seconds to work at Cloudflare).
- **Pass:** the address is used. Only now does the terminal print the Presenter, Presenter Remote and Audience lines, does simple_ars open the presenter screen in the browser, and do QR codes exist.
- **Fail:** kill cloudflared, wait 3 s, start a new tunnel. At most 5 tunnels in all: the 5 tries count both kinds of failure, a tunnel that never prints an address (today's startup failures, such as Cloudflare's 429 "too many requests") and a tunnel that fails the echo. A tunnel that never printed an address keeps today's growing wait (2, 4, 8 s…) before the next try, so quick retries don't cause more 429s; a failed echo waits 3 s (*Claude's call*). The terminal shows progress: `Testing the tunnel (try 1 of 5)…`, `Tunnel failed its test; starting a new one in 3 s (try 2 of 5)`. After 5 failures it stops like today's startup failure: a plain message, the advice to try again or use `--public-url` / `--no-tunnel`, exit code 2.
- The startup time limit grows to fit 5 tries (today 120 s).
- A passed echo sets the tunnel status to ready at once; the old laptop-side `/healthz` check (and its "Public URL not reachable from this laptop yet" line) is skipped for that tunnel, since the echo already proved more (*Claude's call*).
- After the first pass the tunnel is never tested or killed by simple_ars again. If cloudflared exits later, today's restart (new address, back-off, status line) stays as it is.
- `--resume` with a Quick Tunnel always starts a new session today; nothing changes there.

## Docs

- `docs/user-manual.md`: when phones download pictures (now during the current vote, and the note that a determined student could find the next question's pictures in the browser's developer tools); what the Next pictures counter means and how to use it (press Next when Ready reaches the total; a phone that leaves drops out after 30 s; a slow phone stays in the total so the teacher can see it).
- Question-file reference pages (en and zh-TW), README and the `/make-ars-questions` rules: correct the loading sentence.
- `docs/tunnel-setup.md` and the manual: the startup echo test and the retries.
- `docs/decisions.md`: amend Q42; add Q43 (tunnel echo test) and Q44 (preload counter) in their topic sections (Hosting and network; Presenter).
- CHANGELOG `## Unreleased`, CLAUDE.md status line.
- Website screenshots of the presenter screen change (status line): re-run `tools/site/screens.py`.

## Testing

- Unit/API tests: `next_pictures` during voting; ready/total counts with fake devices, the 30 s window, named vs anonymous, header on a 304 poll still counted, `v` not bumped by count changes.
- Tunnel: tests with a fake cloudflared and a fake echo answer for pass, fail-then-pass, five fails; the DNS-over-HTTPS fallback.
- Browser check (`tools/pictures_check.py`): the phone fetches the next question's pictures while voting is open; the presenter counter goes to `1 / 1` (named) or `1 phones` (anonymous) and disappears when the next question has no pictures.
- One live run with a real Quick Tunnel (sandbox off).

## Left to the builder

- The key's form, the header handling code, where the per-device table lives.
- The exact presenter text and how the status line is laid out within the 1280×720 stage.
- How to send a request to an IP with the right TLS server name (for example httpx's `sni_hostname` request extension).
- The wait for cloudflared's registered-connection line and its limit.
