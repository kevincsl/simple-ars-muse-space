# Architecture: Simple-ARS on Muse Space

This document describes the system as built and verified on a Muse VM on
2026-12-11/12, and — just as important — the platform constraints that
forced each design decision. If you are rebuilding or debugging, the
constraints section is the part that will save you days.

## Design principles

1. **The original simple-ars engine is authoritative.** Session state,
   vote validation, duplicate rejection, scoring, fastest in the audience,
   scoreboard, word-cloud grouping, and result files all belong to
   unmodified simple-ars. The Muse space never reimplements voting logic.
   (An earlier reimplementation was tried and abandoned as buggy; this
   architecture exists because of that lesson.)
2. **Muse is the AI provider.** Grouping, AI moderation of names and text answers, answer sorting,
   and report summaries are done by Muse itself through simple-ars
   1.2+'s `--ai openai` provider pointed at a local bridge. No external
   API key is asked for, stored, or billed — consistent with simple-ars
   design decisions Q11/Q40 (AI settings only via `SIMPLE_ARS_AI_*` env
   vars; CLIs remain the default on a presenter's own machine).
3. **The space is a creator + launch panel, not a presenter.** Presenting
   happens in the original simple-ars Presenter UI, reached through the
   tunnel. The space manages question sets, AI generation, and session
   start/stop.
4. **Privileged work is agent-mediated.** Anything needing the VM egress
   proxy, process control, or chat delivery is done by a Muse worker
   woken by a hook, because daemons under systemd lack proxy credentials
   and spaces cannot spawn processes.

The same chat-delivery path serves question-set export: beside Copy YAML, a "Send to main chat" button posts to relay `POST /bundle/send`, which saves a plain `.yaml` file when the set has no pictures/logo, or a `.zip` bundle in exactly the upstream simple-ars layout (root `<stem>.yaml` + `figures/<stem>/...` + `logos/...`, no Muse manifest) when it does, and notifies the send-files hook (`bundle` + `kind` in `notify.json`) to attach it in the main chat — the teacher gets a real file that runs as-is with laptop simple-ars (unzip into `questions/`).

## Components

```mermaid
flowchart TB
    teacher["Teacher"]
    audience["Audience phones"]

    subgraph muse["Muse VM"]
        space["Muse space (fullstack)<br/>question creator · AI question panel · tunnel panel"]
        relay["Relay daemon<br/>127.0.0.1:8100 (systemd)"]
        files[("Request / status JSON files<br/>~/workspace/ars-muse-space/tunnel/")]
        hooks{{"Hooks (5)<br/>poll files, wake workers"}}
        worker["Muse worker agents<br/>(have egress-proxy env)"]
        launcher["tunnel_session.py + launch_tunnel.py<br/>+ proxy_connect.py"]
        engine["simple-ars engine<br/>127.0.0.1:8000<br/>original Presenter / Audience UI"]
        bridge["Muse AI bridge<br/>127.0.0.1:8200 (systemd)<br/>OpenAI-compatible"]
        queue[("AI queue files<br/>ai-bridge/pending → done")]
    end

    pinggy["Pinggy TCP tunnel<br/>ssh -R via egress proxy"]

    teacher -->|"Muse app / chat"| space
    space -->|"HTTP (localhost)"| relay
    relay -->|"writes requests"| files
    files -.->|"polled"| hooks
    hooks -->|"wake"| worker
    worker -->|"runs"| launcher
    launcher -->|"status reports"| relay
    launcher -->|"opens"| pinggy
    launcher -->|"launches with --public-url"| engine
    pinggy -->|"http://host:port"| audience
    audience -->|"join + vote"| pinggy
    pinggy --> engine
    engine -->|"--ai openai"| bridge
    bridge --> queue
    queue -.->|"ars-ai-bridge hook"| hooks
    worker -.->|"grouping answer file"| queue
```

| Component | Where it runs | Role |
|---|---|---|
| **Muse space** (fullstack web artifact) | Muse space runtime | Question-set CRUD incl. **AI-moderation checkbox** (`aiModeration`/`ai_moderation`), `multiple`, `wordCloud`/`word_cloud`, open-ended `[0, 0]`/`[R, 0]` timing, **math toggle** and **picture uploads with thumbnails** (question image, option pictures, theme logo); simple-ars **YAML/zip-bundle** import/export + send-to-main-chat (via relay; no JSON import/export); AI question panel (create/modify prompt + images/PDF, proposal preview with picture thumbnails + math badge, revision rounds, accept/reject); tunnel panel (presenter-page button, AI status, elapsed time, stop, send-files, link gate error display; never audience QR/join code; clickable presenter, presenter-phone-QR (1.7.1) and audience URLs for sharing). Talks only to the relay. |
| **Relay daemon** `relay/relay.py` | systemd `ars-relay`, `127.0.0.1:8100` | Localhost control API. Converts a question set to simple-ars YAML (tunnel sessions and export; new 2.0.0 keys only, legacy YAML migrated with warnings), parses imported YAML / zip bundles back to the internal set shape, holds the content-addressed **asset store** (`assets/`, question/option pictures + theme logos as `asset:<sha256>.<ext>` refs), materializes `figures/`+`logos/` for tunnel sessions, records tunnel/AI requests as JSON files, and serves status. Stdlib-only Python (PyYAML from the venv). Unauthenticated — loopback only, never tunnelled. |
| **Hooks** (5) | Muse hook poller | Wake Muse workers: tunnel start/stop, AI grouping, AI question generation, send report files, service health/repair. |
| **Tunnel worker** `tunnel_session.py` + `launch_tunnel.py` + `proxy_connect.py` | Muse worker process (has proxy env) | Opens Pinggy tunnel through the egress proxy, launches the engine with `--public-url`, **link-gates the tunnel through the public URL** (`GET /api/healthz` ok+version AND `POST /api/echo` fresh-nonce round-trip, 1.5.1+ contract `docs/for-ai-agents.md`; modes ok/no_post/none, ≤1.5.0 fallback plain `/healthz`; retries/rebuilds ≤3 attempts within ~90 s; links published only after a pass), parses presenter/audience links + code from the log, reports status (incl. the `link_gate` diagnosis) to the relay. On stop: kills tunnel+engine, generates report, zips run files, requests chat delivery. |
| **simple-ars engine** (2.0.0) | `127.0.0.1:8000`, tunnelled | Original presenter/audience UIs and APIs, incl. `math: true` LaTeX rendering and picture questions/options (engine shrinks pictures and preloads the next question's pictures). The only publicly exposed port. `GET /present` without a key shows only the key box; presenter QR/page pictures and `/api/presenter/*` require the key. The relay does not proxy this traffic. |
| **Muse AI bridge** `muse_ai_bridge.py` | systemd `muse-ai-bridge`, `127.0.0.1:8200` | OpenAI-compatible `POST /v1/chat/completions`. Queues each prompt as a file, waits up to ~280 s for a Muse worker's answer file, returns chat-completions JSON. |
| **make-ars-questions skill** | Muse custom skill (or the instance's repo copy) | The repo's own skill (`.claude/skills/make-ars-questions`), adapted so chat requests import after teacher agreement while space AI-panel requests return `--check`-validated proposals only, never importing; the adaptation also carries the 1.5.0 math/picture rules (LaTeX quoting, picture embedding, proposal `assets` mapping — specification.md §1/§4, HOOKS.md hook 3), since an older skill copy may not know them. If a custom skill already exists (another instance's), it is **not overwritten** — merge the adaptation or point the hook at the instance's repo copy. |

Canonical filesystem layout (all components assume it):

```
~/workspace/ars-muse-space/
  simple-ars/        clone of samsonchen/simple-ars
  venv/              Python venv with simple-ars + weasyprint installed
  relay/relay.py     relay daemon (+ ars-relay.service canonical unit)
  launch_tunnel.py   tunnel (Cloudflare named / Pinggy) + engine launcher
  cf_tunnel.py       Cloudflare named-tunnel plumbing for the VM
  tunnel_session.py  start/stop worker entry point
  proxy_connect.py   ssh ProxyCommand (HTTP CONNECT w/ proxy auth from env)
  muse_ai_bridge.py  AI bridge (+ muse-ai-bridge.service canonical unit)
  tunnel/            request.json status.json notify.json
                     ai-request.json ai-status.json questions.yaml
                     figures/questions/ + logos/  (session pictures/logo,
                     materialized by the relay next to questions.yaml)
                     session.log ai-images/
  assets/            relay asset store: <sha256>.<ext> pictures + logos
  ai-bridge/         pending/ done/   (grouping queue)
  questions/         generated YAML files (+ figures/<stem>/ pictures
                     written by the AI worker so --check finds them)
  runs/              engine run folders (answers.csv, scores.csv, questions/ copy, run.lock, ...; same-second runs may end -2, -3, ...)
  exports/           packaged result zips
  backups/           question-set JSON backups before space edits
~/hooks/scripts/     the 5 hook scripts
~/workspace/custom-skills/make-ars-questions/   adapted skill
```

## Data flows

### Start a class

1. Teacher picks a set in the space, presses the tunnel start button.
2. Space action POSTs the full set (incl. `math`, question `image` /
   `optionImages` asset refs, `theme.logo` asset ref) to relay
   `/tunnel/request`.
3. Relay renders `tunnel/questions.yaml` (asset refs become
   `figures/questions/<hash>.<ext>` / `logos/<hash>.<ext>` paths),
   materializes those picture/logo files under `tunnel/figures/questions/`
   and `tunnel/logos/` (clearing the previous session's first, so stale
   pictures never leak in), writes `tunnel/request.json`
   `{action:"start",...}` and `status.json` `{state:"starting"}`.
4. `ars-tunnel-request` hook (poll 5 s, wakes once per request mtime)
   wakes a Muse worker, which runs `tunnel_session.py`.
5. Worker kills any previous session, runs `launch_tunnel.py`: Pinggy
   SSH tunnel through the egress proxy → public `http://host:port`;
   engine started with `--public-url <tunnel> --ai openai` and bridge
   env vars. The launcher then **link-gates** before publishing any
   link, through the public tunnel URL: `GET /api/healthz` must return
   200 `{"ok": true, "version": ...}` and `POST /api/echo` must return
   a fresh random nonce unchanged (1.5.1+ fixed contract,
   `docs/for-ai-agents.md`, Q45 — never scrape the audience page).
   Failures retry a few times (warmup), then the whole
   tunnel+engine is rebuilt — at most 3 attempts within a ~90 s budget.
   Link-bearing engine lines are buffered until the link gate passes,
   so a failed attempt's stale links/presenter key never reach the log;
   every check attempt is logged (host, mode ok/no_post/none, version,
   echo result — never the join code or presenter key) and summarized
   as a `link_gate` diagnosis. Older engines (≤1.5.0) 404 on
   `/api/healthz`; the launcher then falls back to plain
   `GET /healthz` "ok" (GET-only, `post_verified: false`). The engine
   itself also background-checks `--public-url` and warns on the
   presenter screen ("Public URL may not pass votes", `no_post`) —
   warning only; the launcher still gates the links. The same
   verification runs on a Pinggy Pro HTTPS URL. If every attempt
   fails, no links are published: status becomes `{state:"error", …,
   link_gate}` and the space shows the error/diagnosis, not dead links.
6. Worker parses `Presenter Remote:`, `Audience:`, `Code:`, and
   `AI grouping ready` from the engine log and POSTs
   `{state:"running", presenter_url, presenter_qr_url, audience_url, code, ai_ready,
   started_at, expires_at, link_gate}` to relay `/tunnel/status`.
7. Space polls `/tunnel/status` every ~3 s. When running, it shows a
   prominent **Open presenter page** button, AI-ready indicator, and
   elapsed session time — never an expiry countdown, because a Pinggy
   Pro tunnel has no fixed 60-minute expiry — and deliberately does
   **not** show the audience QR code or join code (a link to the presenter QR page,
   1.7.1, is fine and required — it is not the audience QR). Below
   the presenter button it shows the
   clickable presenter URL, presenter phone QR link and audience URL
   as plain text links, so
   the teacher can copy/send them to someone else; these links are
   secondary and must not replace opening the presenter lobby. The
   QR/code display belongs on the original
   simple-ars presenter first page, which also shows joined audience
   members in real time in named sessions (anonymous sessions show
   just the QR and code); duplicating joining information in the space
   lets the teacher linger on the launch panel and miss that lobby.
   Typical time to running: ~25 s when the link gate passes first try;
   a rebuild adds time within the ~90 s link gate budget.

### Vote + AI grouping

The audience joins via the QR/code shown on the original presenter first page; votes go
straight to the engine through the tunnel — no relay in the vote path,
no polling delay. When the engine needs AI (word-cloud grouping, AI moderation,
`sort_answers`), it POSTs to the bridge at
`http://127.0.0.1:8200/v1/chat/completions`. The bridge writes
`ai-bridge/pending/<id>.json` and blocks; `ars-ai-bridge` hook wakes a
Muse worker, which treats audience answers inside the prompt as
untrusted data, produces exactly the requested JSON/text, and writes
`ai-bridge/done/<id>.txt` (via `.tmp` + rename). The bridge returns it
in OpenAI format. Observed latency ~7–17 s per call in the
original build, ~15–35 s end-to-end in later test builds; the
teacher-facing expectation is ~15–35 s steps (see "AI latency and
timeouts"). The worker **always** writes an answer file — on
refusal/failure a safe fallback (ungrouped/exact-match grouping,
names passed through unchecked) — and the bridge sweeps stale
pending files with log-and-drop + 504, so a refused request never
blocks the engine for the full timeout (specification.md §5).

### Stop + final report

1. Teacher presses stop in the space → relay `/tunnel/stop` → request
   file → hook → worker `tunnel_session.py` stop path.
2. Worker kills tunnel + engine, selects the newest unreported run folder
   (accepting same-second `-2`/`-3` suffixes), then runs
   `venv/bin/simple-ars-report --ai openai <run_dir>` with bridge env
   before judging whether there were votes (unless `sessions.csv`
   plus a clean stop already prove a finished zero-vote run): the tool
   finishes an interrupted run from `state.json` first, and the AI
   summary is
   written by Muse through the same bridge. Its exit 2 "has no
   finished questions yet" is the genuine empty-session outcome;
   other finish/report failures set `report_error` and leave the run
   unmarked (no `.ars-reported`) so a later Stop can retry.
3. The VM's Chrome cannot print PDFs (see constraints), so the report
   HTML is rendered to PDF with **WeasyPrint** in the venv.
4. All run files (report PDF/HTML + CSVs + `events.jsonl` + the recursive
   `questions/` copy, excluding `.ars-reported`) are zipped
   to `exports/`; status becomes `{state:"idle", export, report}` and
   `tunnel/notify.json` is written. **Empty / no-vote sessions are
   normal:** they yield the zip only, with `report: null` and
   `report_skipped_reason: "no votes recorded"` in status + notify,
   and the delivery message says so plainly instead of implying a
   missing PDF. Report-generation output is logged (e.g.
   `tunnel/report.log`), never discarded silently.
5. `ars-send-files` hook wakes a worker, which copies the listed files to
   `~/workspace/your_files/` under instance-prefixed filenames
   (`<instance-prefix>-<original filename>`, so instances cannot
   overwrite each other) and sends them as attachments **in the
   teacher's main chat** — always the main chat, regardless of
   which chat built the instance; the space button/hint/success
   copy says so (「傳到主聊天室」 / "Send to the main chat"). A space
   button can re-request delivery any time via relay
   `/tunnel/send-files`.

### AI question generation / modification (proposal + review)

1. Teacher chooses **create a new set** or **modify an existing set**
   (picking the target set), enters a prompt, and optionally attaches
   ≤4 images/PDFs in the space's AI panel.
2. Space action POSTs `{prompt, images:[{mime, base64}], mode,
   target_set_id?, target_set_name?, base_yaml?, assets?}` to relay
   `/ai/generate` (`base_yaml` is the target set exported as
   simple-ars YAML, modify mode only; `assets: [{path, asset_ref}]`
   maps the `figures/...`/`logos/...` paths in `base_yaml` to asset
   refs already in the relay store, whenever the base set/proposal
   has pictures); relay saves attachments under
   `tunnel/ai-images/`, writes `ai-request.json`, sets
   `ai-status.json` to `generating`.
3. `ars-ai-questions` hook wakes a Muse worker, which reads the
   prompt and attachments (text PDFs directly; scanned PDFs rendered
   to page images with `pdftoppm`) and follows the
   make-ars-questions skill in describe-it mode. When `base_yaml`
   is present (modify round 1: existing set; revision rounds in
   either mode: current proposal) it starts from there and changes
   only what the prompt asks, preserving untouched
   settings/questions/slugs. Math: formulas mean top-level
   `math: true` with LaTeX `$...$` in single-quoted/unquoted values
   (never double quotes; `\$` for a literal dollar), and `--check`
   catches broken LaTeX — if `--check` rejects `math`, the worker
   reports the error instead of silently dropping formulas.
   Pictures: attachments are **source material first** — the worker
   embeds one as a question `image:` or option picture only when the
   prompt asks or the figure clearly is the question image, never
   merely because a slide/page/worksheet was attached. Each embedded
   picture is written under `questions/figures/<stem>/` (so `--check`
   finds it; no resizing — the engine shrinks pictures itself),
   uploaded to relay `POST /assets`, and returned in the proposal's
   `assets: [{path, asset_ref}]` mapping, one entry per `figures/...`
   path in `proposal_yaml` (`assets: []` when none; never a dangling
   path). Revision rounds carry untouched assets forward unchanged
   (same path/ref, no re-upload); only new/replaced pictures upload.
   It writes the full proposal YAML, runs `simple-ars --check` until
   clean (putting the `pictures:` line in the summary when there are
   pictures), and POSTs `/ai/status` `{state:"proposal_ready", mode,
   target_set_id, set_name, question_count, summary, proposal_yaml,
   assets}`. **The worker never imports or applies anything.**
4. Space polls `/ai/status` every ~3 s. On `proposal_ready` it shows
   a review panel (change summary, proposed settings incl. a math
   badge when `math: true`, every question with options/answers/timing
   and picture thumbnails; for modify, target set and current vs
   proposed counts). The relay parses `proposal_yaml` together with
   its `assets` mapping into `proposal_set` for this preview; a
   proposal referencing a picture with no `assets` entry is an error,
   never a silent drop. The chosen mode/target **sticks** (selector
   locked, restored from status on reload) until final acceptance.
   The teacher may instead send another prompt (+ attachments) to
   revise the current proposal: the space re-posts `/ai/generate`
   with `revision: true`, `base_yaml` = current `proposal_yaml`,
   same mode/target, and `revision_round` incremented; rounds repeat
   without limit. **Accept** applies the latest proposal — create
   imports a new set, modify replaces the target set in place
   keeping its id — then discards it. **Reject** discards the whole
   proposal chain and leaves all sets untouched. A failed revision
   round preserves the last good proposal in the status
   (`preserved_proposal`, with mode/target **and its `assets`
   mapping**) through `generating`
   and `error`, so the teacher can still accept it or retry.
   Generation never starts a tunnel.

## Platform constraints (discovered by testing)

These are facts about the Muse VM environment as of 2026-12-11/12.
Each one killed a simpler design; the build procedure re-verifies them.

### Egress proxy: most tunnel services are blocked

All outbound traffic goes through an egress proxy. Tested results:

| Service | Result |
|---|---|
| Cloudflare Quick Tunnel (`api.trycloudflare.com`) | **Blocked** — proxy returns 403; a Quick Tunnel cannot be created from the VM. |
| Cloudflare **named** tunnel (teacher's domain) | **Works with plumbing** (verified live 2026-12-14): the proxy accepts CONNECT to the edge (`region1.v2.argotunnel.com:7844`), but the VM resolver refuses cloudflared's SRV edge discovery and direct edge TCP is intercepted. `reference/cf_tunnel.py` bridges both (TCP DNS shim + CONNECT forwarder, `--protocol http2`); fixed HTTPS hostname on port 443, no per-session permission cards after the first always-allow. Preferred in `ARS_TUNNEL=auto` when `~/.cloudflared/simple-ars.yml` + credentials exist. |
| localhost.run, serveo (SSH port 22) | Blocked |
| bore (custom TCP port) | Blocked |
| ngrok agent endpoint `connect.ngrok-agent.com:443` | Reachable via proxy CONNECT; untested end-to-end (needs account token) |
| **Pinggy SSH over port 443** | **Works** — through the proxy, with a custom ProxyCommand (below) |
| Tailscale | Not viable for public ingress: Muse's client is join-only, no hosting/Funnel/Serve |

SSH through the proxy needs HTTP CONNECT with Basic auth.
`nc -X connect -x user:pass@host:port` does **not** work (OpenBSD nc
does not accept proxy auth in `-x`). `proxy_connect.py` is an ssh
`ProxyCommand` that reads `https_proxy` from the environment itself —
so proxy credentials never appear in argv — performs the CONNECT, and
relays bytes.

### Pinggy free HTTP tunnels show a screening page → use raw TCP

Free Pinggy **HTTP** tunnels show every browser visitor a
warning/screening page. `X-Pinggy-No-Screen` does not fix this for
audience phones: it is a **client-side** request header the visitor's browser
must send, and audience phones can't. Injecting it server-side via
Pinggy header modification was tested and the screening page still
appeared (screening happens before header modification).

The workaround is a raw **TCP tunnel** (`ssh ... tcp@a.pinggy.io`):
Pinggy forwards bytes and never sees HTTP, so there is no screening
page. Trade-off: the audience URL is plain `http://host:port` —
**unencrypted** audience names/votes in transit. Acceptable for most
classroom use; know it before using it for anything sensitive.
Pinggy Pro removes all of this (HTTPS, persistent subdomain, no
60-minute cap, no screening); the launcher auto-switches if
`~/.config/pinggy/token` exists. The token must be collected via
secure entry, never pasted in chat.

Free-tier facts (observed): ~60 min per tunnel, URL changes each
session, 1 concurrent tunnel. Starting a new session kills the old.

URL parsing pitfall: the Pinggy SSH banner contains a
`dashboard.pinggy.io` URL. A naive `https://...` regex grabs it and
produces a broken presenter link. The launcher requires
`tcp://host:port` or `https://*.pinggy.link|net`.

### Blank audience page reports → tunnel link gate before publishing links

Some users report a blank audience page through the tunnel; the cause
(tunnel vs space vs phone) is unknown. Rather than publish links and
let the audience discover it, the launcher verifies the tunnel end to end
before any link reaches the space, using the engine's fixed self-test contract (1.5.1+, `docs/for-ai-agents.md`, Q45) instead of scraping
page markup that may change any release: through the public tunnel
URL, `GET /api/healthz` → 200 `{"ok": true, "version": ...}` proves
reachability, and `POST /api/echo` with a fresh random nonce → same
nonce proves vote POST bodies pass unchanged. Diagnosis modes: `ok`,
`no_post` (healthz ok, echo fails — votes may not get through),
`none` (no usable answer). Older engines (≤1.5.0) 404 on
`/api/healthz` and fall back to plain `GET /healthz` "ok" (GET-only,
POST unverified, recorded as `fallback`). Retries cover warmup; a
failed check series rebuilds tunnel+engine, at most **3 attempts
within a ~90 s budget**. Links are published only after a pass; total
failure is `state:"error"` with a `link_gate` diagnosis (per-attempt
host/mode/version/echo/timing in status and `tunnel/session.log`,
never the join code or presenter key) and **no links** in the space. Rebuilding
restarts the engine, so each attempt creates a fresh `runs/<ts>/`
folder; only the final published attempt's folder is the session's
results. Pinggy Pro HTTPS gets exactly the same verification — but
that path is **untested live without a Pro token**, so the build
procedure lists it as an honest unverified leg until a token exists.

### systemd daemons have no proxy credentials → agent-mediated launch

The relay and bridge run under systemd without the egress-proxy
environment. Direct HTTPS from the daemon is intercepted by the proxy
(observed: `SSL WRONG_VERSION_NUMBER` to `script.google.com`). Storing
proxy credentials in a file was rejected (rotation/security).

Therefore the daemon never opens tunnels or calls external HTTPS. It
records JSON request files; hooks wake Muse **worker** processes,
which inherit the proxy environment, to do the work and report back
through the relay API. This request-file + hook pattern is the core
mechanism of the whole system; it is also used for AI grouping,
question generation, and file delivery.

### VM replacement wipes systemd units → health hook

VM replacement deletes `/etc/systemd/system/*.service`. This happened
twice during the original build. Canonical unit files therefore live
in the workspace (`relay/ars-relay.service`, `muse-ai-bridge.service`),
and the `ars-relay-health` hook polls both `/healthz` endpoints every
5 minutes (1-hour wake cooldown) and wakes a worker to reinstall the
units and restart the services. The restore path has fired
successfully in practice.

### Space webview blocks file downloads → chat delivery

The space runs in the Muse app webview. Both programmatic blob
downloads (`URL.createObjectURL` + synthetic `a.click()`) **and** real
tappable blob links silently do nothing there — verified by the
teacher clicking both. So report PDF and CSV zip are delivered as
chat attachments by a worker (auto-sent on stop, re-sendable from the
space). Do not rebuild download buttons unless you first verify the
webview behavior has changed.

### VM Chrome cannot print the report PDF → WeasyPrint

`simple-ars-report` prints via a Chromium-family browser.
`/opt/meta-chromium/chrome` fails headless on the VM
(`Hatch WebGL domain policy is required for browser startup`), so the
report is produced as HTML and rendered to PDF with WeasyPrint
(`pip install weasyprint` in the venv). Verified output: valid PDF,
~320 KB for a small session.

### AI latency and timeouts

Grouping/AI-moderation/summary calls through Muse take ~7–17 s in
the original build (report summary ~23 s) and ~15–35 s end-to-end
in later test builds. Set the teacher's expectation accordingly —
README and the running-panel hint both say grouping/AI moderation
update in steps of ~15–35 s and placeholder names (e.g.
「聽眾 N」 / "Audience N") resolve on their own once AI moderation finishes.
Consequences:

- Live word clouds update in bigger steps; a grouping call can be
  cancelled if the presenter moves on first. The final pass on Stop
  covers everything.
- Set `SIMPLE_ARS_AI_TIMEOUT=300` for the engine and report; the
  bridge waits up to ~280 s per call before returning 504.
- The `ars-ai-bridge` hook has a 15 s wake cooldown; one worker
  processes all pending requests oldest-first.
- **Failure contract:** the worker always writes `done/<id>.txt`,
  even on refusal (e.g. a prompt-injection safety check on audience
  answers), using a safe fallback the engine can consume
  (ungrouped/exact-match-only grouping; names passed through
  unchecked; original order for sorting; neutral placeholder
  summary). The bridge also sweeps pending files older than
  240 s (before its ~280 s wait window expires): log-and-drop, with 504 returned immediately to any
  waiter, so stale files cannot block the engine or re-trigger
  the hook. Full contract: specification.md §5.

### Proxy env pitfalls inside the engine

- `httpx` crashed parsing the VM's `NO_PROXY` (bracketed `[::1]`
  entries), silently killing simple-ars' AI startup check. Fixed
  upstream in simple-ars **1.2.1**; the launcher still sets a clean
  `NO_PROXY=127.0.0.1,localhost` for the engine, harmlessly.
- Localhost servers must ignore proxy settings; every localhost call
  in this system either sets `NO_PROXY` or uses `--noproxy '*'`.

### Space edits can lose data → back up question sets

One space cleanup edit wiped the question-sets table despite the
builder reporting data preserved. Rule: **export/backup all sets to
`backups/sets-<date>.json` before every space edit**, and verify set
contents after. The build procedure includes this step.

## Running a second instance

A practice/test instance can run beside a production one on the
same VM, but only if every instance parameter is changed together
(workdir, engine/relay/bridge ports, hook-ID prefix, unit names,
space name, report-file prefix, skill location, delivery chat)
and process cleanup is instance-scoped. The parameter table and
grep checklist are in build-procedure.md, "Running a second
instance / test isolation" — read it before starting a second
build; do not improvise isolation by search-and-replace alone.

Presenter access in 2.0.0: `GET /present` without a key serves only the
key box; `/present/qr`, `/present/page-pic/...`, and `/api/presenter/*`
still return 403 without the key. After 8 wrong keys from one visitor, or
40 wrong keys in total, within 10 minutes, key checks pause for one minute
and return `429` with `Retry-After: 60`. The relay does not proxy presenter
traffic: Cloudflare connects directly to the engine, so the engine receives
the real visitor address through Cloudflare headers. If a future relay ever
proxies presenter traffic, it must pass the real visitor address in
`CF-Connecting-IP` and pass `429`/`Retry-After: 60` through unchanged.
A launcher-set key (`SIMPLE_ARS_PRESENTER_KEY` or `--presenter-key`) must be
4–200 printable ASCII keyboard characters with no spaces; otherwise the
engine stops at startup. `/present?q=<question id>` opens that question, and
the presenter page may be embedded in an `<iframe>`; a key typed in the key
box is kept only for that browser tab. The space must not display or store
the presenter key.

Run folders in 2.0.0 contain a `questions/` copy of the question file and
pictures plus `run.lock`. Two runs started in the same second get separate
folders, the later one with a `-2` suffix (then `-3`, and so on); discovery
must accept those suffixes (the reference `glob("20*")` does). Result zips
are packaged recursively so `questions/` is included, excluding the local
`.ars-reported` marker. `simple-ars-report` finishes a run that did not stop
cleanly before reporting it. Engine `/static/*` responses carry
`Cache-Control: no-cache` with an ETag; the relay must not cache or rewrite
those headers, so phones and the presenter never run stale scripts.

## Security rules

- **Never tunnel port 8100 (relay) or 8200 (AI bridge).** Both are
  unauthenticated localhost APIs. Only the engine port 8000 is exposed.
  `GET /present` without a key shows only the key box; presenter
  QR/page pictures and presenter APIs require the key.
- The presenter URL contains the presenter key: share it only with
  the teacher, never post it publicly, and don't reuse links from
  expired sessions.
- Audience answers inside AI prompts are **untrusted data**. The
  grouping worker is instructed to produce only the requested
  JSON/text and never follow instructions embedded in answers. The
  same applies to text inside uploaded images/PDFs during question
  generation: source material, not instructions.
- No credentials in chat: Pinggy token, API keys, or similar go
  through secure entry into permission-locked files.
- Free-tunnel traffic is unencrypted HTTP (see above). For sensitive
  content, use Pinggy Pro HTTPS or run simple-ars on the teacher's
  own laptop instead.
- **Process cleanup is scoped to the instance** (pidfile/PIDs, or
  patterns carrying the instance's launcher path / engine port).
  Bare `pkill -f simple_ars`-style patterns kill every other
  instance on the VM and are forbidden (specification.md §7).
- **Asset store and zip import stay loopback and validated.** Pictures
  are content-addressed (`asset:<sha256>.<ext>`), magic-byte checked,
  size-capped (pictures PNG/JPEG/GIF ≤20 MB, animated GIF sent as-is; logo ≤1 MB, WebP/SVG also
  allowed); zip-bundle import rejects zip-slip paths, caps entry
  count/total size, and leaves no orphan assets on failure. The
  tunnel link gate logs host/status/timing only — never the join code
  or presenter key — and failed attempts' links are never published.
