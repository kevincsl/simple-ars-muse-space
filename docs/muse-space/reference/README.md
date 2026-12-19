# Reference implementations

> Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.

Proven baseline code for Simple-ARS on Muse Space, copied from the
system built and verified live on 2026-12-11/12. **These are
starting points to copy and adapt, not frozen requirements.** If the
Muse platform has changed since (hooks, spaces, systemd handling,
proxy, webview behavior), prefer current native mechanisms while
preserving the contracts in [`../specification.md`](../specification.md),
and re-verify each assumption with the checklists in
[`../build-procedure.md`](../build-procedure.md). See
"Future-proofing / version drift" there.

## Contents

| File | Installs to | Role |
|---|---|---|
| `relay.py` | `~/workspace/ars-muse-space/relay/relay.py` | Relay daemon: localhost control API (8100), question-set → YAML conversion (`math`, `aiModeration`→`ai_moderation` written explicitly, `multiple`, `wordCloud`→`word_cloud`, open-ended `[0,0]`/`[R,0]` timing, legacy YAML migration with warnings, picture/logo asset refs), `GET /version` (cached venv engine version), YAML + zip-bundle import/export (`/yaml/export`, `/yaml/import`, `/bundle/export`, `/bundle/import`, `/bundle/send`; upstream layout root `<stem>.yaml` + `figures/<stem>/...` + `logos/...`, no manifest), content-addressed asset store (`POST /assets`, `POST /assets/get`, `GET /assets/<sha256>.<ext>`), tunnel materialization of `figures/questions/` + `logos/`, tunnel/AI request files (AI proposal `assets` mapping, preserved-proposal assets). Runs in the venv (PyYAML is a simple-ars dependency); no JSON import/export |
| `ars-relay.service` | workspace copy + `/etc/systemd/system/` | systemd unit for the relay. Replace `/home/USER` with the real home |
| `muse_ai_bridge.py` | `~/workspace/ars-muse-space/muse_ai_bridge.py` | OpenAI-compatible AI bridge (8200) queuing prompts for Muse workers; always-answer failure contract + stale-pending sweep (504) per specification.md §5 |
| `muse-ai-bridge.service` | workspace copy + `/etc/systemd/system/` | systemd unit for the bridge. Replace `/home/USER` |
| `launch_tunnel.py` | `~/workspace/ars-muse-space/launch_tunnel.py` | Tunnel (Cloudflare named if configured, else Pinggy free TCP / Pro HTTPS; `ARS_TUNNEL=auto|cloudflare|pinggy`) + engine launcher with **healthz+echo tunnel link gate** (`GET /api/healthz` ok+version AND `POST /api/echo` fresh-nonce round-trip through the public URL, 1.5.1+ contract; modes ok/no_post/none, ≤1.5.0 plain-`/healthz` fallback; retries/rebuilds ≤3 attempts within ~90 s; links published only after a pass; `link_gate` diagnosis logged, host only); engine update check left ON (raw.githubusercontent.com; `UPDATE_AVAILABLE_JSON` recorded to `tunnel/update-available.json`); `--check` mode verifies without opening anything |
| `cf_tunnel.py` | `~/workspace/ars-muse-space/cf_tunnel.py` | Cloudflare named-tunnel plumbing for the Muse VM: TCP DNS shim for cloudflared SRV edge discovery + egress-proxy CONNECT forwarder to the edge, `--protocol http2`; config/credentials in `~/.cloudflared/` (600, never in chat), cloudflared binary in `~/.local/bin` |
| `tunnel_session.py` | `~/workspace/ars-muse-space/tunnel_session.py` | Worker entry point: start/stop session (instance-scoped process cleanup only), publish links only after the link gate passes (failure → `state:"error"` + `link_gate`, no links), parse links/code, final report (simple-ars-report finishes an unfinished run, then WeasyPrint from a MathML→styled-spans copy, HTML untouched; `update_available` from the session log); empty/no-vote session → zip only + `report_skipped_reason`; recursive result zip including `questions/`, excluding `.ars-reported`; same-second `-2` run folders accepted), zip + notify |
| `proxy_connect.py` | `~/workspace/ars-muse-space/proxy_connect.py` | ssh ProxyCommand: HTTP CONNECT through the egress proxy, auth read from env (never in argv) |
| `hooks/*.sh` | `~/hooks/scripts/` | The five hook polling scripts |
| `hooks/HOOKS.md` | — | Poll intervals and worker prompt for each hook |

## Notes on this copy

- `relay.py` here is a **cleaned** version of the original: an
  earlier, abandoned Google Apps Script audience-ingress path (engine
  spawning, sheet sync, vote injection) was removed. What remains —
  healthz, tunnel endpoints, AI endpoints, `build_yaml`, plus the
  1.5.0 math/picture/zip-bundle/asset-store surface — is exactly
  the documented system. Engine target is simple-ars **2.0.0**
  (simple-ars is not on PyPI; always install from the git clone,
  never `pip install simple-ars`; deps include
  `latex2mathml`/`Pillow`). The Pinggy Pro HTTPS link gate path is
  the same verification as free TCP but is **untested live without
  a Pro token**.
- Personal data scrubbed: home paths generalized to `/home/USER` in
  service units, no usernames, deployment URLs, presenter keys, or
  credentials anywhere. The Pinggy Pro token is read at runtime from
  `~/.config/pinggy/token` if present; no token is included.
- The appended final scoreboard title in `build_yaml` follows the
  set language: "Leaderboard" for `en`, otherwise 排行榜.
- `launch_tunnel.py`'s `DEFAULT_YAML` only matters for manual runs;
  the space flow always passes `tunnel/questions.yaml`.
- Canonical layout is assumed throughout:
  `~/workspace/ars-muse-space/` with `venv/`, `simple-ars/`,
  `tunnel/`, `runs/`, `exports/`, `questions/` inside. If you move
  things, update paths in the scripts, units, and hook prompts
  together. For a second instance on the same VM, follow
  "Running a second instance / test isolation" in
  [`../build-procedure.md`](../build-procedure.md): parameterize
  workdir, ports, hook prefix, unit names, space name,
  report-file prefix, skill location, and delivery chat; set
  `ENGINE_PORT`/`RELAY_PORT`/`BRIDGE_PORT` in worker, hook, and
  service environments, then grep for leftover
  `8000|8100|8200|ars-muse-space` outside documented defaults.
- Never overwrite an existing
  `~/workspace/custom-skills/make-ars-questions` (another
  instance's adapted skill): merge, or point the AI-questions
  hook at this instance's repo copy with parameterized
  path/port.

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

## Adapting safely

Keep these invariants whatever you change:

1. Relay (8100) and bridge (8200) bind loopback only and are never
   tunnelled. Only engine port 8000 is public.
2. Tunnel/AI/report privileged work happens in hook-woken workers
   (proxy env), not in systemd daemons.
3. Request/status files are written atomically (tmp + rename);
   hooks wake once per mtime.
4. Audience answers and uploaded-file text are untrusted data for
   AI workers.
5. Question sets are backed up before every space edit.
6. Process cleanup is scoped to this instance (pidfile/PIDs or
   patterns carrying the launcher path / engine port); it must
   never match another instance's processes.
7. The AI worker always answers (safe fallback on refusal); the
   bridge sweeps stale pending files (log-and-drop + 504).
8. Report + zip are delivered to the teacher's main chat under
   instance-prefixed filenames; the space copy says main chat
   (「傳到主聊天室」 / "Send to the main chat").
9. Question-set import/export is the native simple-ars format only:
   plain YAML, or a zip bundle in exactly the upstream layout
   (root `<stem>.yaml` + `figures/<stem>/...` + `logos/...`, no
   Muse manifest) when the set has pictures/a logo; plain YAML
   referencing missing pictures is a clear error, never a silent
   drop. The space never shows the audience QR or join code
   (clickable presenter/audience URLs for sharing are shown as
   secondary links); its running panel sends the teacher to the
   original presenter page, whose first page is the joining/lobby
   screen.
10. Tunnel links publish only after the healthz+echo link gate
    passes through the tunnel (≤3 attempts / ~90 s); failure is an
    error status with the `link_gate` diagnosis and no links.
    Link gate logs carry host/status/timing only — never the join
    code or presenter key.
11. AI proposals carry `proposal_yaml` + `assets: [{path,
    asset_ref}]` covering every `figures/...` path; attachments are
    source material first, embedded only on request/clear figure;
    revisions and `preserved_proposal` keep untouched assets.
