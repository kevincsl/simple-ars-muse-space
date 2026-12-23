# Reference code — Simple-ARS Muse space

## Provenance

This folder is a verbatim copy of the **proven, live baseline** of the
ARS 即時投票 Muse space (hosted mode: the space shows the console's own
page, simple-ars issue #6), taken on 2026-12-22 from the running
installation. The only edits made while packaging were:

- secrets scrubbed (no real token, API key, presenter key, or
  hostname anywhere in this folder — check with `grep` before
  sharing), and
- machine-specific home paths generalized: bash scripts use
  `$HOME/workspace/ars-muse-space`; the systemd units, which need
  absolute paths, carry a clearly marked `/home/<USER>` placeholder.

**Keep this baseline's behavior as written.** Ports, allowlists,
message wording, and the console-never-systemd rule below are the
proven configuration; adapt only machine-specific values (paths,
the `/home/<USER>` placeholders). If a change would alter behavior,
treat it as a new feature to verify end-to-end.

**The console bundle is not included.** `console.js`, `console.css`,
`css/`, `js/`, `i18n/`, and `version.json` are the console's own
static files: copy them as-is from the installed console's static
folder into the space `client/`, unmodified.
`index.html` here is only the host shell around that bundle, and
`host.js` imports `i18n/en.json`, `i18n/zh-TW.json`,
`i18n/engine.zh-TW.json`, and `version.json` from the bundle, so
those files must sit next to `host.js` in `client/` or the page will
not build/load.

## How the pieces fit

- Console (`simple-ars-console`, port 8300): owns all set/tunnel/
  report/AI logic. **Agent-launched via `start_console.sh`, never
  systemd** — systemd processes cannot use the egress proxy
  credentials the engine and tunnel inherit from the agent
  environment.
- `shim.py` (port 8100, systemd `ars-shim`): space ↔ console local
  API bridge plus main-chat delivery notifications (`notify.d/` queue,
  `wake.json`). Requires console `api_version` 1. `GET /state` strips
  `presenter_key`; `POST /hosted` passes state through verbatim,
  because the console page shows the key in Settings.
- `muse_ai_bridge.py` (port 8200, systemd `ars-bridge`):
  OpenAI-compatible endpoint that queues console AI requests as
  `ai-bridge/pending/*.json` (temporary file + rename) for a Muse
  worker (the ars-ai-bridge hook) and returns `ai-bridge/done/*.txt`
  as the completion. On timeout it removes the pending file; on start
  it clears leftover `pending/`/`done/` files.
- Space client (`index.html` + `host.js` + copied bundle): the
  console page itself; `host.js` defines
  `window.SIMPLE_ARS_CONSOLE_HOST` so console API calls travel
  through the space server actions instead of direct `/api/`
  requests. `host.js` must load before `console.js`.
- Space server (`actions.ts`): `hosted` and `savefile` actions
  forwarding verbatim to the shim on 127.0.0.1:8100.
- Hooks (`hooks/*.sh` + `hooks/prompts.md`): self-heal and delivery
  — AI worker, health repair, file/permission delivery to the main
  chat, and wake-on-console-unreachable.

## Files and install locations

| File | Install to | Notes |
|---|---|---|
| `shim.py` | `$HOME/workspace/ars-muse-space/shim.py` | systemd `ars-shim`, port 8100 |
| `muse_ai_bridge.py` | `$HOME/workspace/ars-muse-space/muse_ai_bridge.py` | systemd `ars-bridge`, port 8200 |
| `start_console.sh` | `$HOME/workspace/ars-muse-space/start_console.sh` | agent-launched console, port 8300; executable |
| `repair.sh` | `$HOME/workspace/ars-muse-space/repair.sh` | reinstalls units, restarts console, verifies healthz; executable |
| `units/ars-shim.service` | `$HOME/workspace/ars-muse-space/units/` | replace `/home/<USER>` placeholder first; `repair.sh` copies to `/etc/systemd/system/` |
| `units/ars-bridge.service` | `$HOME/workspace/ars-muse-space/units/` | same placeholder rule |
| `host.js` | space `client/host.js` | next to the copied console bundle |
| `index.html` | space `client/index.html` | host shell only |
| `actions.ts` | space `server/src/actions.ts` | `hosted` + `savefile` actions |
| `hooks/ars-ai-bridge.sh` | `~/hooks/scripts/ars-ai-bridge.sh` | poll 5s, delivery main |
| `hooks/ars-health.sh` | `~/hooks/scripts/ars-health.sh` | poll 60s, delivery main |
| `hooks/ars-send-files.sh` | `~/hooks/scripts/ars-send-files.sh` | poll 5s, delivery main |
| `hooks/ars-wake.sh` | `~/hooks/scripts/ars-wake.sh` | poll 5s, delivery main |
| `hooks/prompts.md` | — (reference) | prompt text + poll interval + delivery for each hook |
| `settings.example.json` | `$HOME/workspace/ars-muse-space/data/settings.json` | starting point; adapt values, never add secrets here |
| `env.example` | `$HOME/workspace/ars-muse-space/data/.env` | AI bridge endpoint; Pinggy token only via secure entry |

Paths in the bash scripts assume the working directory
`$HOME/workspace/ars-muse-space`; if you install elsewhere, adapt
every path consistently (scripts, units, hook prompts) — that is
the one adaptation this reference expects.

## What not to modify

- **The console bundle** (`console.js`, `console.css`, `css/`,
  `js/`, `i18n/`, `version.json`): copy as-is from the installed
  console; all host-side adaptation lives in `host.js`/`index.html`.
- **Console launch method**: agent-launched via `start_console.sh`,
  never systemd, and keep the cleaned `NO_PROXY` (bracketed IPv6
  entries crash the console's gate check).
- **Ports and contracts**: console 8300, shim 8100, AI bridge 8200;
  shim's `api_version` 1 check; `presenter_key` stripping on
  `GET /state` only (hosted passes it through for Settings); the
  `/api/` path allowlist in `shim.py`/`actions.ts`; the 20 MB
  save-file cap.
- **Load order**: `host.js` before `console.js` in `index.html`,
  and the mobile bottom-bar inset in the host shell.
- **Hook behavior**: poll intervals and main-chat delivery in
  `hooks/prompts.md`; audience content is untrusted data for the AI
  worker; answers land via tmp-file + rename; permission messages
  are relayed verbatim; exports are never called "results".
- **Secrets**: real tokens/keys live only in `data/.env` (entered
  via secure entry) — never in this reference, the space, or chat.

Safe to adapt: home/install paths (consistently), the
`/home/<USER>` placeholders in the units, and the values in
`settings.example.json`/`env.example` for a given teacher (tunnel
choice, UI language).
