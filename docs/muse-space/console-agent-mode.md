# Muse Space on console agent mode — field report (2026-12-21)

The Muse Space build was migrated from the custom relay architecture
(`relay.py` + `tunnel_session.py` + hooks) to the console agent mode
described in [for-ai-agents.md](../for-ai-agents.md): the Space UI is
unchanged (Traditional Chinese, waiting timers, responsive tabs), but its
actions now call the console's local HTTP API (`127.0.0.1:8300`,
`--agent-mode`). This note records what was verified on a real Muse VM
(simple-ars 2.2.0, console 1.8.0) and the problems found on the way, so
the next agent VM does not rediscover them.

## What works

- **Seeding**: `settings.json` + `.env` (mode 0600) in the data dir is
  enough. `ai: "openai"` pointed at a local OpenAI-compatible bridge
  (the agent itself answers; no external key). The console still
  requires an API key *value* — a dummy string satisfies it.
- **AI check** passed in ~25 s; an AI proposal (2 questions, zh-TW)
  was `ready` in ~60 s, format check clean.
- **Import**: a YAML set and a zip bundle with pictures (including an
  animated GIF, correctly reported as sent as-is) imported and checked OK.
- **Class lifecycle**: `tunnel: "none"` class reached `running` in ~5 s;
  stop reached `finished` with a run dir and no report/zip for a
  no-vote class, as documented.
- **Fixed hostname**: with the tunnel up (see below), starting a class
  from the Space reached `running` with `gate: "ok"`, the public
  `https://<hostname>/api/healthz` answered `2.2.0`, and the teacher
  reports the Space class start now takes **under 3 seconds** once the
  tunnel connection is established (previously ~1 minute through the
  relay path).
- Existing question sets (7 sets) survived the migration untouched;
  the Space editor keeps its own store and imports a fixed-stem bundle
  into the console at class start (no `-2` accumulation).

## Problems found, and the fixes

### 1. Plain `cloudflared` cannot start in the Muse VM

The VM resolver refuses SRV lookups, so cloudflared's edge discovery
(`_v2-origintunneld._tcp.argotunnel.com`) fails with
`server misbehaving`, and direct TCP to the edge on port 7844 does not
complete TLS. The console's `named` mode therefore fails after its
5 attempts (`simple-ars stopped before it was ready (exit code 2)`).

Fix (same plumbing as the old relay, `reference/cf_tunnel.py`): a DNS
shim answering SRV/A over TCP (bind-mounted `resolv.conf` with
`options use-vc` via `unshare -rm`) plus a local TCP forwarder that
tunnels each edge connection through the egress proxy's HTTP CONNECT.
The shim points the region hosts at 127.0.0.1/127.0.0.2 so cloudflared
dials the forwarder; TLS to the edge runs end-to-end through it.

### 2. Tunnel registration is slower than the core's attempt budget

Even with the shim, edge registration took ~10–35 s, while the core
kills and retries cloudflared on a shorter cycle — each retry restarts
registration from zero, so `named` mode never converged.

Fix: run the tunnel as a **long-lived separate process** (started by a
polling hook when a class is `starting`/`checking`/`running`, kept
alive afterwards) and set the console to `tunnel: "public_url"` with
the fixed hostname and `engine_port` matching the tunnel ingress.
The tunnel then stays registered between classes, which is also why
class start dropped to under 3 seconds.

### 3. `NO_PROXY` with bracketed IPv6 breaks httpx, gate always fails

The Muse VM exports `NO_PROXY=...,::1,[::1],...`. httpx raises
`InvalidURL: Invalid port: ':1]'` when parsing it, so the console's
link gate failed with `gate_failed_none` even though the public URL
answered fine from curl. (The core's `apirunners.py` already notes
this NO_PROXY quirk for AI runners.)

Fix: launch the console with a clean
`NO_PROXY=127.0.0.1,localhost`. Worth considering upstream: sanitise
`NO_PROXY`/`no_proxy` in the console (and core gate) before handing
the environment to httpx, the way `apirunners` already works around it.

### 4. A systemd service does not inherit the egress proxy

The proxy credentials in the agent shell environment rotate; a
`systemd` unit with a captured `EnvironmentFile` goes stale and the
tunnel/gate fail with connection resets. Also `HOME` defaults to
`/root` under systemd, so `~/.cloudflared/...` resolves wrongly.

Fix: launch both the console and the tunnel wrapper from a polling
hook (hook scripts run with the same proxy setup as an ordinary shell
command), with `HOME` set explicitly. The hook only ensures the
processes are alive; it does not wake the agent.

### 5. `tunnel_config` cannot be set through the API

`POST /api/settings` rejects `tunnel_config` (documented: "This field
can't be set through the API"). Seed it in `settings.json` before
first start, or use `public_url` mode as above.

## Not yet verified

- A voted class end-to-end through the console: report PDF/HTML +
  results zip generation and delivery back to the teacher chat.
- AI proposal attachments (PDF/pictures) through the text-only local
  bridge — the console documents these need Claude Code or an OpenAI
  vision model; failure must be reported, not faked.
- WebSocket `/api/signal` through the named tunnel (polling fallback
  is documented; instant start/stop on phones not yet observed).
- GIF upload from the Space UI on a real phone (sandbox upload
  returned an asset ref; class display not yet checked).
