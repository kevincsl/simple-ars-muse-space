# Architecture

The console is the system. Everything Muse adds — the space, the shim, the
AI bridge, the hooks — exists to put the console's own page in front of the
teacher, feed it an AI, publish the class to the audience's phones, and keep
the processes alive in a VM that can be replaced under them. No
question-set, tunnel, voting or report logic is reimplemented on the Muse
side; if a behaviour matters, it is the console's behaviour.

## Diagram

```mermaid
flowchart TB
    subgraph teacher["Teacher — phone / desktop"]
        space["Muse space<br/>hosted console bundle (byte-identical)<br/>+ host.js"]
        mainchat["Muse main chat<br/>files + notices"]
    end

    subgraph vm["Muse VM — all services on 127.0.0.1"]
        shim["Shim :8100<br/>systemd"]
        console["Console :8300<br/>agent mode, agent-launched<br/>(never systemd)"]
        engine["Engine :8000<br/>one class, started by console"]
        bridge["AI bridge :8200<br/>systemd, OpenAI-compatible"]
        queue["ai-bridge/ queue<br/>pending/ → done/"]
        data[("data/<br/>settings, sets, runs<br/>.env (0600, secrets)")]
        exports["exports/ + notify.d/ queue"]
        repair["repair.sh<br/>reinstall units,<br/>relaunch console"]
        subgraph hooks["Hooks"]
            health["ars-health (60 s)<br/>ars-wake (5 s)"]
            aihook["ars-ai-bridge (5 s)"]
            sendhook["ars-send-files (5 s)"]
        end
        worker["Muse worker<br/>(Muse's own AI, no external key)"]
    end

    subgraph outside["Audience / presenter — phones"]
        tunnel["Tunnel<br/>free Pinggy TCP (default)<br/>Pinggy Pro / named tunnel (optional)"]
        phones["Audience phones<br/>+ presenter page"]
    end

    space -->|"space actions: hosted requests"| shim
    shim -->|"POST /hosted, X-Console: 1"| console
    console -->|"starts per class"| engine
    engine -->|"only the engine is tunneled"| tunnel
    tunnel -->|"audience link / QR, presenter link"| phones

    console -->|"AI calls"| bridge
    bridge --> queue
    queue --> aihook
    aihook -->|"wakes"| worker
    worker -->|"writes answer"| queue
    queue -->|"chat completion"| bridge

    space -->|"saveFile (report, zip, export)"| shim
    shim --> exports
    exports --> sendhook
    sendhook -->|"delivers file / permission notice"| mainchat

    console <--> data
    shim -.->|"console unreachable:<br/>wake.json"| health
    health -->|"services down"| repair
    repair -.->|"restarts"| shim
    repair -.->|"restarts"| bridge
    repair -.->|"agent-launches"| console
```

Ports, all loopback-only:

| Port | Process | Started by |
|---|---|---|
| 8100 | Shim (`shim.py`) | systemd unit `ars-shim` |
| 8200 | AI bridge (`muse_ai_bridge.py`) | systemd unit `ars-bridge` |
| 8300 | simple-ars-console (`--agent-mode`) | the agent, via `start_console.sh` — **never systemd** |
| 8000 | simple-ars engine (one class) | the console, per class |

## The space: hosted bundle + host.js

The space shows the console's own static bundle — `console.js`,
`console.css`, `css/`, `js/`, `i18n/`, `version.json` — copied from the
console package's `static/` folder **byte-identical**. The page uses
relative paths and makes no request of its own: in hosted mode every API call, new-tab link and file download goes through the
host object, `window.SIMPLE_ARS_CONSOLE_HOST`.

The only Muse-side page code is `host.js`, loaded before `console.js`, plus
the host shell in `index.html`. The shell is the one adaptation: title,
language, an empty inline favicon (so the browser never fetches
`/favicon.ico` outside the space's routes), the bundle's stylesheets by
relative path (generated from the bundle's own `index.html`, never
listed by hand — see build-procedure §8), a small style that keeps the console footer clear of the
Muse phone bottom bar, and the two module scripts (`host.js` first, so the
host object exists when the console page runs). `host.js` itself:

- implements `request` / `openUrl` / `saveFile` on top of the two space
  actions (see [specification.md](specification.md#space-actions));
- answers the page's four static-JSON fetches (`i18n/en.json`,
  `i18n/zh-TW.json`, `i18n/engine.zh-TW.json`, `version.json`) from copies
  bundled with it, because the space daemon serves the built page and its
  assets, not loose files — the copies are imported from the same bundle
  files, so they cannot drift from the page;
- sizes the console frame to the visible height inside the Muse shell
  (viewport minus shell header and bottom bar) so the footer and sidebar
  foot are never under the phone's bottom bar — host-side CSS only, bundle
  files unmodified;
- carries the two mobile mitigations and the file-delivery toast described
  below.

Because the bundle is never patched, the space is never a Muse fork of
the console. The build installs the latest release (core ≥ 2.2.5,
console ≥ 1.9.4) and copies the bundle from that same install, then
verifies the match: `version.json` in the bundle against the console's
reported versions, and `api_version` 1 on both sides. If the page and the
installed console disagree on `api_version`, the page shows a notice and
refuses to start classes; a different console version alone only shows
the notice. Either way the bundle was not copied from the installed
console — copy it from there and rebuild, never edit the bundle.

Host options the space sets:

- `pollMs: 3000` — the fastest the page re-asks for state while something
  is going on (every 5 s otherwise, nothing while hidden).
- `maxFileBytes: 20 * 1024 * 1024` — the largest file `saveFile` accepts;
  the console refuses larger downloads with `413 too_large` and names the
  limit.
- `insets.bottom` — a **function**, `() => (window.innerWidth <= 768 ? 72 : 0)`:
  72 px on a phone-width frame for Muse's own bottom controls, 0 on
  desktop. A function, so rotation and resize are re-asked; the console
  lifts its selection bar, messages and last line above it.

## Shim (8100): the space's door into the VM

The teacher's browser cannot reach the VM's localhost, and space actions
speak JSON only, so the console page cannot be iframed or proxied directly.
The shim is the narrow bridge: a loopback HTTP server that forwards console
API calls and receives delivered files. It holds no state of its own beyond
a `notify.d/` delivery queue, one signal file (`wake.json`) and the `exports/`
folder.

- `POST /hosted` is the hosted-mode transport: it accepts
  `{method, path, body}`, allows only `GET`/`POST` with a path under
  `/api/` (no scheme, no `//`), forwards to the console on 8300 with the
  `X-Console: 1` header the console requires, and returns the console's
  `{status, data}` verbatim. Pictures, exports and report/zip files travel
  as base64 inside that JSON, which is why the console has JSON forms of
  those endpoints ([specification.md](specification.md#hosted-json-forms)).
- `POST /save-file` receives `{filename, data}` (base64, 20 MB cap),
  sanitises the filename, writes it under `exports/` and notifies main-chat
  delivery. **Downloads are always `saveFile` to the main chat, never a
  blob/anchor download** — the space webview blocks those. The page shows a
  toast so the teacher knows where the file went.
- Legacy endpoints (`GET /state`, `GET /export`, `POST /send-results`, and
  the `ALLOWED_POST` pass-throughs) predate hosted mode and are retained for
  the agent's own checks and delivery paths; the hosted page does not use
  them. `GET /state` additionally strips `settings.presenter_key` before
  answering, and refuses with `502 api_version_mismatch` when the console's
  `api_version` is not 1.
- When the console is unreachable (for example the VM was replaced), the
  shim answers `502 console_unreachable` and writes `wake.json`
  (throttled to once per 30 s), which the `ars-wake` hook turns into an
  agent repair run.
- On a free-Pinggy class start, and whenever the console reports tunnel
  code `connection_blocked`, the shim posts a main-chat notice (throttled
  to once per 5 minutes) warning that a Muse permission card may be waiting
  silently — see [the permission card](#the-permission-card-on-free-pinggy).

## AI bridge (8200): Muse's own AI, no external key

The console is seeded with `ai: "openai"` pointing at the bridge:
`SIMPLE_ARS_AI_BASE_URL=http://127.0.0.1:8200/v1`,
`SIMPLE_ARS_AI_API_KEY=muse-bridge` (a placeholder, not a credential),
`SIMPLE_ARS_AI_MODEL=muse`, `SIMPLE_ARS_AI_TIMEOUT=300` — the bridge is loopback-only
and checks none. There is no external AI account, key or bill anywhere in
this setup; the "provider" is Muse itself.

The bridge is a minimal OpenAI-compatible server. `POST
/v1/chat/completions` writes the request to `ai-bridge/pending/<id>.json`
(temporary file + rename, so the hook never reads a partial request)
and waits up to **280 s** for `ai-bridge/done/<id>.txt`; on timeout it
removes the pending file, and on start it clears leftover `pending/` and
`done/` files, so no worker answers a dead request. A Muse worker,
woken by the `ars-ai-bridge` hook, reads the prompt, answers it, and writes
the reply text, which the bridge returns as a standard chat completion.
Grouping answers, checking names, the report summary and Write with AI
proposals all flow through this one queue. The trade-off is latency and
availability: an AI call takes as long as the worker takes, and if no
worker answers within 280 s the call fails with a timeout instead of
silently using some other provider.

## Console (8300): agent-launched, never systemd

The console runs with an absolute data directory and agent mode:

```bash
simple-ars-console --data-dir $HOME/workspace/ars-muse-space/data \
  --port 8300 --no-browser --agent-mode
```

It is launched by the agent through `start_console.sh`, **never as a
systemd service**. The reason is the egress proxy: outbound network from
the VM goes through a proxy whose credentials are bound to the agent's
identity, and a systemd process cannot use them. The console starts the
engine and the tunnel, which inherit the console's environment — so the
console must run in the agent environment for the tunnel's ssh and the
public-link check to reach the network at all. A console under systemd
looks healthy locally and then every class start silently fails to get out.
The shim and bridge make no outbound calls, so they are safe as systemd
units (`ars-shim`, `ars-bridge`, `Restart=always`); the console is the one
process that must not be.

Two environment details in `start_console.sh` are load-bearing:

- **Clean `NO_PROXY=127.0.0.1,localhost`** (and `no_proxy`). The agent
  environment's inherited value can contain bracketed IPv6 entries that
  crash httpx's URL parsing during the console's public-link check. The
  script exports the clean value for the console and everything it starts.
- **Absolute `--data-dir`.** Settings, `.env`, sets, runs and logs live
  under `~/workspace/ars-muse-space/data` regardless of the working
  directory the agent happens to launch from, so a repair run always finds
  the same data.

Agent mode (`--agent-mode`, also seeded as `"agent_mode": true`) means the
console makes no network calls of its own at start: no update check, no
downloads unless allowed, and only the seeded AI is tested. The seed also
sets `allow_cloudflared_download: false` and
`allowed_tunnels: ["named", "pinggy", "pinggy-pro"]`, so the teacher is
only ever offered tunnels that can work in this VM. Full seed:
[specification.md](specification.md#seeded-settingsjson).

## Engine (8000) and the tunnel: the only way in

Starting a class starts the engine on port 8000 and publishes **only the
engine** through the chosen tunnel. The shim (8100), bridge (8200) and
console (8300) are never tunneled, never bound to a public interface, and
have no route from the audience's phones; the audience reaches the voting
pages and nothing else. The presenter page is the engine's `/present`
route, reached at the public address with the presenter key.

The default tunnel is **free Pinggy** (`"tunnel": "pinggy"`): the core runs
it through the system `ssh` on port 443, no account or token needed, which
is why a teacher can start a first class with zero setup. Its costs are
the 60-minute session limit, a new address per session, and the permission
card below. The core runs Free as a raw **TCP** tunnel
(`tcp@a.pinggy.io`), not an HTTP tunnel: Pinggy's free HTTP tunnels put a
browser screening page in front of every audience phone, which breaks
joining, while TCP mode gives a plain `http://<host>:<port>` address with
no screening page. The trade-off is that Free traffic is **unencrypted
http** — acceptable for a class vote, and worth telling the teacher.
**Pinggy Pro** runs as an HTTP tunnel with an https address and no
screening page, which is part of what the subscription buys; it is an
optional later extra: the token goes in `data/.env` as
`SIMPLE_ARS_PINGGY_TOKEN`, file mode `0600`, never in `settings.json`, never returned by any API — the
state reports only `pinggy_token_set`. A **Cloudflare named tunnel** is
also allowed but is agent-set-up only: the agent installs the tunnel files
and sets `tunnel_config`; the page tells the teacher to ask the agent in
chat. "My own address" (`public_url`) and "Same Wi-Fi only" (`none`) are
not in the allow-list and are hidden in hosted mode, because the audience
cannot reach the VM directly.

### The permission card on free Pinggy

Muse's egress rules approve outbound destinations; free Pinggy picks a
random high port each session, so the console's public-link check to that
host:port raises a network-permission card. On mobile that card can wait
silently in the main chat while the console sits on "testing the
connection". Three mitigations, all host-side:

- `host.js` shows a non-blocking, single-language hint when a class start
  is sent, and again (throttled to once per 5 minutes) whenever state
  reports `connection_blocked`; it dismisses itself after 12 s — before
  the console's own slow-start hint at 15 s, so one wait never shows two
  hints — or as soon as the class is running/finished, and a
  `connection_blocked` hint is suppressed while the console hint
  (`#class-slow`) is on screen.
- The shim posts the same warning to the **main chat** (via the
  `ars-send-files` hook), throttled to once per 5 minutes and in the
  teacher's `ui_language` (from `data/settings.json`), so it is visible
  even if the teacher is not looking at the space.
- The console itself, upstream, shows a pulsing slow-start hint after a
  class start takes more than 15 s, asking the teacher to allow network
  access if something is asking.

Approving the widest scope offered lets the start continue by itself.
Durable grants cover the fixed Pinggy Pro / named-tunnel destinations; the
random free port cannot be pre-approved, which is a platform limit, not a
bug in the setup. Because of that, the build runs **no connection test**
at all — no test class, tunnel start, or gate/public-URL probe — aiming
for zero permission cards during the build; build verification is
localhost-only, and the teacher's first real class is the live test
(unverified at handover).

### Mobile presenter link

`openUrl` normally opens a new tab. On a phone, a presenter URL
(`/present…`) instead shows an interstitial: Muse's embedded browser cannot
rotate to landscape and the presenter page needs landscape, so the teacher
is asked to copy the link into Safari or Chrome and rotate the phone. The
interstitial offers copy-link and back-to-console only — **no "open
anyway"**, because opening in the embedded browser is the broken path.
**Run the class from my phone** opens the presenter QR page
(`/present/qr?key=…`), meant to be scanned by another phone; on this
phone the teacher needs the presenter page itself, so the interstitial
rewrites that link to `/present?key=…` before offering it for copying.
Desktop, and non-presenter links everywhere, open directly. All host
messages — interstitial, permission hint, save toast — are in **one
language**, the teacher's `ui_language`, never bilingual
([specification.md](specification.md#language-rules)).

## Hooks and self-heal

Four hooks watch the setup; none of them contains console logic.

| Hook | Poll | Job |
|---|---|---|
| `ars-health` | 60 s | Backstop: if the services are down, run repair (reinstall units, relaunch console in the agent environment). |
| `ars-wake` | 5 s | Watches `wake.json`; the shim writes it when the console is unreachable, so repair starts within seconds instead of waiting for the health poll. |
| `ars-ai-bridge` | 5 s | Watches `ai-bridge/pending/`; wakes a Muse worker to answer each queued prompt into `ai-bridge/done/`. |
| `ars-send-files` | 5 s | Watches the `notify.d/` queue; delivers every queued export, report/results and permission notice to the main chat, oldest first. |

### Self-heal after VM replacement or idle time

A replaced VM loses the systemd units and every running process; an idle
week can do the same. The workspace files survive, so repair is
reconstruction, not reinstall: `repair.sh` (run in the agent environment)
copies the shim and bridge units back into systemd and enables them,
relaunches the console through `start_console.sh`, checks
`8300/api/healthz`, `8100/healthz` and `8200/healthz`, and clears
`wake.json`. The space actions can only reach the shim, so if the shim
itself is down nothing can write `wake.json` — the 60 s health hook is the
backstop, and the whole heal completes in about **1–2 minutes** from the
space being opened. While the console is unreachable the hosted page says
the app may be restarting it, keeps polling at its usual pace, and
recovers by itself when answers return; the teacher does not reload.

Data survives healing because it lives in the workspace: `data/`
(settings, `.env`, sets, runs), `exports/`, and the queue folders. A class
that was running when the console stopped has ended — its votes are in its
run folder and Results can still make the report — but no heal pretends the
class is still live.

## Security shape, in one paragraph

Everything binds loopback; only the engine is tunneled, and only while a
class runs. The console requires a loopback `Host` header and, for
anything that changes state, `X-Console: 1` with a JSON body — the shim
adds that header after validating the path is under `/api/`, so the space
cannot be used to reach arbitrary local services. Secrets live only in
`data/.env` (mode `0600`): the Pinggy Pro token and presenter key are never
in `settings.json`, logs or API answers (the presenter key is the one
exception: Settings shows it and presenter links carry it, so state answers
are treated as secret). The full rules are in
[specification.md](specification.md#security-rules).
