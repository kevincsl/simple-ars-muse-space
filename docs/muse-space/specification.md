# Specification

The exact contracts of the Muse setup, cross-checked against the code:
`host.js` and `actions.ts` in the space, `shim.py`, `muse_ai_bridge.py`,
`start_console.sh`, `repair.sh`, and the console contract in simple-ars
`docs/for-ai-agents.md` (core 2.2.5, console 1.9.4, `main` `3f9d3e1`,
`api_version` 1). No endpoint is listed here that the code does not
implement; the console's page-only endpoints beyond the stable subset are
not part of this contract and may change in any release.

## Host object

`host.js` defines `window.SIMPLE_ARS_CONSOLE_HOST` before `console.js`
loads. The console page makes no request, opens no tab and downloads no
file except through it.

```js
window.SIMPLE_ARS_CONSOLE_HOST = {
  request: async (method, path, body) => ({ status, data }),
  openUrl: (url) => {},
  saveFile: async ({ filename, mime, data }) => {},
  pollMs: 3000,
  maxFileBytes: 20 * 1024 * 1024,
  insets: { bottom: () => (window.innerWidth <= 768 ? 72 : 0) },
};
```

| Member | Contract |
|---|---|
| `request(method, path, body)` | Required. One console API call: `method` `"GET"` or `"POST"`, `path` `"/api/…"` with its query string, `body` a JSON-able object (POST only, `null` when none). Resolves `{status, data}` — the console's HTTP status and parsed JSON, verbatim. Any transport failure resolves `{status: 0, data: {}}`; status 0 is the hosted-mode offline signal the page shows as "the app may be restarting it" while it keeps polling. Never rejects. |
| `openUrl(url)` | Opens an address in a new tab (`window.open(url, "_blank", "noopener")`): the public presenter page, the presenter QR page, help pages. Exception: on a mobile device a presenter URL (path matching `/present`) shows the copy-link interstitial instead — copy link and back to console, no "open anyway"; a `/present/qr` link is rewritten to `/present` (query kept) so the teacher copies the presenter page itself, not the QR page (see [architecture.md](architecture.md#mobile-presenter-link)). |
| `saveFile({filename, mime, data})` | Hands a file to the teacher: `data` is base64. Delivered to the main chat via the shim; **never a blob/anchor download**. Shows a single-language toast: sent, or failed/try again. Without `saveFile` the page would offer no downloads; this host always provides it. |
| `pollMs` | `3000`. The fastest the page re-asks for state while something is going on (upstream default 3000, minimum 1000; every 5 s otherwise, nothing while the page is hidden). |
| `maxFileBytes` | `20 * 1024 * 1024` (20 MB). The largest file `saveFile` takes; the console refuses larger downloads with `413 too_large` and the page names the limit. |
| `insets.bottom` | A function returning CSS pixels the Muse shell draws over the page bottom: `72` when `window.innerWidth <= 768`, else `0`. The page asks again on resize/rotation; its selection bar, messages and last line stay above it. (Upstream accepts 0–400, number or function.) |

Side effects of `request` in this host, beyond transport: it tracks
`settings.ui_language` from state answers (and from a settings body being
sent) to language host messages; it shows the permission-card hint when a
`POST /api/class/start` is sent and when an answer's tunnel status code is
`connection_blocked` (throttled, 5 min), and dismisses the hint when
`class.state` becomes `running` or `finished`.

The page's own static fetches are the one exception to "everything through
the host object": `host.js` intercepts exactly four relative fetches —
`i18n/en.json`, `i18n/zh-TW.json`, `i18n/engine.zh-TW.json`,
`version.json` — and answers them from copies imported from the same bundle
files. Every other fetch passes through untouched.

## Space actions

Two actions in the space's server (`actions.ts`); both forward to the shim
at `http://127.0.0.1:8100` with a 120 s timeout and pass payloads verbatim.
No console logic is reimplemented here.

### `hosted`

- Request: `{method: "GET" | "POST", path: string (1–4000 chars), body?: unknown}`.
- Forwards to shim `POST /hosted` as `{method, path, body: body ?? null}`.
- Response: `{status: number, data: unknown}` — the shim's `{status, data}`
  passed through untouched.
- If the shim cannot be reached, responds `{status: 0, data: {}}` (the
  offline signal above) rather than failing the action.

### `savefile`

- Request: `{filename: string (1–255 chars), mime: string (1–200 chars),
  data: string}` where `data` is base64, at most 40,000,000 characters
  (20 MB of file bytes is ~28 MB of base64; the cap allows headroom and
  never truncates).
- Forwards to shim `POST /save-file`.
- Response: `{ok: boolean, filename: string | null, error: string | null}`.
  `ok` requires a 2xx from the shim and no `ok: false` in its body; on
  failure `error` is the shim's error code or `http_<status>`, and
  `shim_unreachable` when the shim cannot be reached at all.

## Shim endpoints (127.0.0.1:8100)

`shim.py`, systemd unit `ars-shim`. JSON in, JSON out. It forwards to the
console at `http://127.0.0.1:8300` with header `X-Console: 1` and
`Content-Type: application/json`, 30 s timeout per call. When the console
cannot be reached at all, the forward answers `502
{"error": "console_unreachable"}` and writes `wake.json`
(`{"reason": "console_unreachable", "detail", "at"}`, throttled to one
write per 30 s) for the `ars-wake` hook.

### Hosted-mode endpoints (used by the space)

| Endpoint | Request | Response |
|---|---|---|
| `POST /hosted` | `{method, path, body}` | `{status, data}`: the console's HTTP status and its parsed JSON body, verbatim. A non-JSON console body becomes `data: {"error": "non_json", "detail": <first 500 chars>}`. |
| `POST /save-file` | `{filename, mime, data}` (`mime` accepted, not used; `data` base64) | `{ok: true, filename, sent_to_main_chat: true}` after writing the file and notifying delivery. |

`POST /hosted` validation: `method` must be `GET` or `POST`; `path` must
start with `/api/`, must not contain `://`, and must not start with
`/api//`. Anything else: `400 {"error": "bad_path"}`. The body is forwarded
only for `POST`. Two notification side effects: a `POST /api/class/start…`
while `data/settings.json` has `"tunnel": "pinggy"` (free Pinggy), and any
answer whose `class.tunnel_status.code` is `connection_blocked`, each post
a main-chat permission notice (a `notify.d/` queue file, `kind: "permission"`),
throttled to once per 300 s by a marker file. The notice `message` is in
one language, chosen by `ui_language` in `data/settings.json`
(`"zh-TW"` → Traditional Chinese, otherwise English), never bilingual.

`POST /save-file` rules: the filename is reduced to its basename and every
character outside `[A-Za-z0-9._-]` and CJK (`\u4e00–\u9fff`) becomes `_`;
invalid base64 answers `400 bad_base64`; decoded data over 20 MB answers
`413 too_large`; the file is written under `exports/`, prefixed with a
Unix timestamp if the name is taken, and a `notify.d/` queue file is written with
`{"kind": "export", "files": [<absolute path>], "at"}` for the
`ars-send-files` hook.

### Legacy and agent endpoints (not used by the hosted page)

| Endpoint | Behaviour |
|---|---|
| `GET /healthz` | `{"ok": true, "shim": true}`. |
| `GET /state` | Forwards `GET /api/state`. If `api_version` is not `1`: `502 {"error": "api_version_mismatch", "api_version": <value>}`. On success, `settings.presenter_key` is removed before answering (the hosted path passes state verbatim, because the console page shows the key in Settings; this agent-facing path does not need it). |
| `GET /export?stem=<set id>` | Forwards `GET /api/export?stem=…` (binary form), writes the returned file under `exports/` using the `Content-Disposition` filename (fallback `set.yaml`), notifies main-chat delivery (`kind: "export"`), answers `{ok: true, filename, sent_to_main_chat: true}`. |
| `POST /send-results` | Reads console state; collects `class.results.report` and `class.results.zip` that exist on disk; notifies delivery (`kind: "results"`) and answers `{ok: true, files: [<names>]}`. No files: `409 {"error": "no_results", "results": …}`. |
| `POST` pass-through (`ALLOWED_POST`) | Exactly these paths are forwarded to the console unchanged, status and body returned as-is: `/api/settings`, `/api/sets/create`, `/api/import`, `/api/samples/add`, `/api/ai/propose`, `/api/ai/revise`, `/api/ai/accept`, `/api/ai/discard`, `/api/class/start`, `/api/class/stop`, `/api/ai/check`. |

Anything else: `404 {"error": "not_found"}`. A POST body that is not JSON:
`400 {"error": "bad_json"}`.

Delivery is a per-notification queue, never a shared file: each
notification is one atomically-written `notify.d/<ms>-<rand>.json`
(`{kind, …, at}`), so two rapid deliveries — Download report, then
Download results — both survive until the `ars-send-files` hook
(5 s poll) wakes. The hook delivers **every** queued file oldest
first and deletes each after delivering it. Kinds: `export` and
`results` (with `files`), `permission` (with `reason` and a
ready-to-post `message`).

## AI bridge endpoints (127.0.0.1:8200)

`muse_ai_bridge.py`, systemd unit `ars-bridge`. Loopback only, no
authentication (nothing outside the VM can reach it; it is never
tunneled). OpenAI-compatible surface, exactly three routes:

| Endpoint | Behaviour |
|---|---|
| `GET /healthz` | `{"ok": true, "data": [{"id": "muse"}]}` |
| `GET /v1/models` | Same body as `/healthz`. |
| `POST /v1/chat/completions` | Queue-and-wait, below. |

Any other path: `404 {"error": "not_found"}`. A body that is not JSON:
`400 {"error": "bad_json"}`.

`POST /v1/chat/completions` mechanics:

1. The request JSON is written verbatim to `ai-bridge/pending/<id>.json`
   (temporary file + rename, so the hook never reads a partial request),
   where `<id>` is 16 hex characters.
2. The bridge polls once a second for `ai-bridge/done/<id>.txt`, for up to
   **280 s**. The `ars-ai-bridge` hook (5 s poll) wakes a Muse worker,
   which reads the pending request and writes the reply text to the done
   file.
3. On success both queue files are deleted and the bridge answers a
   standard completion:
   `{"id", "object": "chat.completion", "model": "muse", "choices":
   [{"index": 0, "message": {"role": "assistant", "content": <reply text>},
   "finish_reason": "stop"}]}`.
4. On timeout the pending file is removed (so no later worker answers a
   dead request) and the bridge answers
   `504 {"error": {"message": "Muse worker timeout"}}`. On bridge
   start, leftover files in `pending/` and `done/` are cleared for the
   same reason; the worker never deletes queue files itself.

The bridge is non-streaming (one JSON answer, whatever the request asks
for) and always reports model `muse`. It interprets nothing in the
request; prompts, attachments and reply format are between the console and
the Muse worker.

## Console API: the stable subset

Base `http://127.0.0.1:8300`. Guard rules for every request, or
`403 {"error": "forbidden"}`:

- `Host` header must be `127.0.0.1:8300` or `localhost:8300`, with the
  port. Requests through a proxy that changes `Host` are refused — one more
  reason the shim, not a proxy, carries the traffic.
- Requests that change something (every method except GET/HEAD) need
  `X-Console: 1`, `Content-Type: application/json` and a JSON body (`{}`
  when there is nothing to send). Unknown body fields answer
  `400 bad_request`; bodies over 120 MB answer `413 too_large`.
- No cookies, no CORS headers, no WebSockets.

Errors are JSON `{"error": "<code>", "detail": "<English text>", …}`; use
`error`, the `detail` text may change. Unknown path `404 not_found`,
malformed request `400 bad_request`, unexpected fault `500 internal`.
Ignore fields and codes you don't know.

| Endpoint | Contract summary |
|---|---|
| `GET /api/healthz` | `{"ok", "app": "simple-ars-console", "version", "core_version", "core_ok"}`. `core_ok` must be `true`: this setup installs core ≥ 2.2.5 with console ≥ 1.9.4, and the build verifies `core_ok` before going further. |
| `GET /api/state` | Everything polled: `api_version` (1), `versions`, `settings` (seed fields plus `presenter_key`), `agent_mode`, `allowed_tunnels`, `pinggy_token_set`, `presenter_key_set`, `cloudflared`, `ai` (`state`/`chosen`/`available`/`picked`/`wanted`), `sets` (`stem`/`title`/`name`/`folder`/`locked`), `class`, `public_url`, `url_generation`, `tunnel_status`, `warnings`, `proposal`, `recovery`, plus page fields `report`/`update`/`ai_env`. Republish audience and presenter links when `url_generation` or `public_url` changes. |
| `POST /api/settings` | Send only fields to change: `ui_language`, `ai`, `tunnel`, `pinggy_token` (write-only, `""` removes), `public_url`, `public_port`, `engine_port`, `update_check`, `presenter_key` (`""` = random each class), `allow_cloudflared_download`. Answers the settings plus `pinggy_token_set`/`presenter_key_set`. Errors: `400 bad_request` (including any attempt to set `agent_mode` or `allowed_tunnels` — those are seed-only), `400 bad_key`, `400 token_invalid`, `400 tunnel_not_allowed`; nothing is saved on error. Tunnel/port/AI changes apply at the next class start. |
| `POST /api/settings/ai-env` | Writes `SIMPLE_ARS_AI_*` keys from any of `{base_url, api_key, model, sort_model, timeout, reasoning_effort}` (`""` removes). Answers `{"ok": true, "key_set"}`. Follow with `POST /api/ai/check`. (In this setup the values are seeded and the page shows AI read-only; the endpoint remains part of the contract.) |
| `POST /api/ai/check` | `{}` re-tests the AIs; answers `{"ok": true}`; `state.ai.state` is `checking` until `done`. |
| `POST /api/sets/create` | `{"title", "language": "en"\|"zh-TW"\|"bilingual" (default bilingual), "folder" (default top)}` → `{"stem"}`. |
| `POST /api/import` | `{"filename": "<name>.yaml"\|".yml"\|".zip", "data": <base64>, "folder"?}` → `{"stem", "check": {"ok","errors","warnings","pictures"}, "had_comments"}`. A set with errors is still imported (`check.ok` false; class start then answers `set_has_errors`). Errors: `400 import_refused`, `400 bad_request`, `404 not_found`, `409 sets_dir_missing`, `409 sets_dir_busy`. |
| `GET /api/export?stem=<set id>` | The file itself with `Content-Disposition`: `.yaml` (`application/x-yaml`) when the set uses no picture/logo files, else a `.zip` (`application/zip`) of the file and exactly the files it uses. `404 set_not_found`. Hosted page uses the `as=json` form below. |
| `POST /api/samples/add` | `{"language": "en"\|"zh-TW"}` copies the sample sets into `Samples` / `範例題組` → `{"added", "skipped", "failed", "folder"}`. `409 no_samples` when the core's samples are not found (the install must be editable from the clone, see build-procedure.md §2). |
| `POST /api/ai/propose` | `{"mode": "create"\|"modify", "prompt", "target"? (required for modify), "attachments"?}` → `{"ok": true}`, work in background; poll `state.proposal` (`idle`/`working`/`ready`/`error`, with `summary`, `set`, `check`, `error` when ready). |
| `POST /api/ai/revise` | `{"prompt", "attachments"?}` — another round on the ready proposal; on failure the earlier proposal stays `ready`. |
| `POST /api/ai/accept` | `{"folder"?}` saves the proposal (new set, or over the target with a backup) → `{"stem"}`. |
| `POST /api/ai/discard` | `{}` drops the proposal → `{"ok": true}` (`409 busy` while working). |
| `POST /api/class/start` | `{"stem"}` → `{"ok": true}`; engine starts in background. Poll `class.state`: `starting` → `checking` → `running`, or `error`. Errors: `404 set_not_found`; 409 `ai_checking`, `class_running`, `set_has_errors`, `set_unreadable`, `port_busy`, `no_public_url`, `no_tunnel_config`, `tunnel_config_bad`, `sets_dir_busy`, `tunnel_not_allowed`, `cloudflared_missing`, `token_missing`. A tunnel start can take a minute or more. |
| `POST /api/class/stop` | `{}` → `{"ok": true}` (`409 no_class`). Engine stops as with Ctrl-C (results saved), then the console makes the report and results zip; `class.state` is `stopping` throughout — minutes with an AI summary — then `finished`. |
| `GET /api/runs` | `{"runs": […], "busy", "last"}`; each run carries `run_dir`, `started_at`, `title`, `answered`, `stopped`, `running`, `report`, folder `name`, and `status` (`running`/`no_answers`/`did_not_stop`/`report_ready`/`no_report`). |
| `POST /api/support/logs` | Agent-facing (hosted About sends the teacher to the agent for logs): makes a support zip in the data folder with secrets such as the Pinggy token removed, answers `{name, path}`. Hand the file to the teacher. |

`class` in the state: `state` (`idle`/`starting`/`checking`/`running`/
`stopping`/`finished`/`error`), `set`, `tunnel`, `ai`, `started_at`
(ISO), `attempt`, `progress`, `audience_url` (null until running),
`presenter_url` (local, with key), `presenter_remote_url`,
`presenter_remote_qr_url`, `public_url`, `gate` (`ok`/`none`/`no_post`/
null), `error`, `tunnel_status`, and `results`
(`{"run_dir", "report", "zip", "report_error"}`; report is
`ars_report_<run>.pdf`, or `.html` when no Chromium-family browser is
found; zip is `results_<run>.zip` of the CSV files, null when nothing was
answered).

AI proposal attachments: PDF files and pictures (PNG, JPEG, WebP, GIF,
BMP, TIFF, HEIF), at most 4 per request and 20 MB each, at most 20 pages
per PDF and 30 pages in all. Proposal errors (409 unless shown):
`ai_checking`, `no_ai`, `busy`, `attachments_need_claude`, `bad_attachment`,
`needs_pdf`, `too_many_pages`, `proposal_error`, `no_proposal`,
`set_locked`, `413 too_large`, `404 set_not_found`.

### Hosted JSON forms

Also usable without the page; these are what the hosted bundle calls
through `request`, since binary bodies cannot cross the space actions:

| Endpoint | Contract |
|---|---|
| `GET /api/sets/picture?stem=<set id>&path=<path>&as=json[&max_px=N]` | `{"mime", "data"}` base64. |
| `GET /api/ai/proposal/picture?path=<path>&as=json[&max_px=N]` | `{"mime", "data"}` base64. |
| `GET /api/export?stem=<set id>&as=json[&max_bytes=N]` | `{"filename", "mime", "data"}` base64. |
| `POST /api/runs/file` | `{"name": "<run folder name>", "what": "report" \| "zip", "max_bytes": N}` (`max_bytes` optional, default 20 MB) → `{"filename", "mime", "data"}`. Errors: `404 no_run`, `404 not_found` (no report or no CSV files yet), `413 too_large` with `"reason": "limit"` and `"vars": {"size": "20 MB"}`. |

With `max_px` (16–4096) a larger picture comes as a smaller still copy —
PNG, or JPEG when it has no transparency; an animated GIF shows its first
frame. The hosted page asks for thumbnails of at most 480 px, once per
picture per visit, never in the state poll. Downloaded files (export,
report, results zip) go to `saveFile`; over `maxFileBytes` the console
answers `413 too_large` and the page names the limit.

### `api_version` mismatch

`api_version` is 1. It rises only when a documented request or answer
changes incompatibly; new fields, endpoints and codes do not raise it. Two
guards consume it: the shim's `GET /state` refuses with
`502 api_version_mismatch`, and the hosted page — comparing the state's
`api_version` with its bundle's `version.json` — shows a notice and does
not start classes (everything else keeps working) until the bundle in
the space is the one from the installed console. A different console
version alone only shows the notice. Ignore fields and codes you don't know.

## Seeded `settings.json`

Written by the agent into the data dir (`~/workspace/ars-muse-space/data`)
before first start; the console never replaces an existing file with
defaults, and reads it only at start (change settings through the API
while running). It holds no secret. The seed for this setup, exactly:

```json
{
  "agent_mode": true,
  "ai": "openai",
  "tunnel": "pinggy",
  "allowed_tunnels": ["named", "pinggy", "pinggy-pro"],
  "allow_cloudflared_download": false,
  "update_check": false,
  "engine_port": 8000,
  "ui_language": "en"
}
```

Field meanings and why these values:

| Field | Value | Meaning |
|---|---|---|
| `ui_language` | `"en"` | Console language, and the language of tunnel/warning messages in the state. (`"en"` or `null` = page asks; the teacher can switch in Settings.) |
| `ai` | `"openai"` | The OpenAI-compatible AI — here, the Muse bridge. In agent mode only the seeded AI is checked at start, so no other AI service is ever called. |
| `tunnel` | `"pinggy"` | **Free Pinggy is the default**: no account, no token, works on first start. (`pinggy-pro` and `named` are later, agent-assisted options.) |
| `allowed_tunnels` | `["named", "pinggy", "pinggy-pro"]` | The only tunnels the console accepts and the page offers. `quick` (Cloudflare Quick Tunnel) is excluded — agent mode exists for VMs where some tunnels are blocked, and this setup offers only the tunnels verified to work here; `public_url` and `none` are excluded because the audience cannot reach the VM. A `POST /api/settings` outside the list answers `400 tunnel_not_allowed` with the list; nothing is saved. |
| `agent_mode` | `true` | No downloads at start, update check off whatever `update_check` says, only the seeded AI checked. Also passed as `--agent-mode` on every launch, so it holds even if the file is edited. Cannot be changed through the API (`400 bad_request`). |
| `allow_cloudflared_download` | `false` | The console never downloads `cloudflared`. Choosing `named` therefore requires the agent to install cloudflared first (on `PATH` or as `<data-dir>/bin/cloudflared`); without it a named-tunnel start is refused `409 cloudflared_missing`. Pinggy never downloads anything. Read at start only. |
| `update_check` | `false` | No GitHub update check (agent mode forces it off anyway; the seed says so explicitly). The teacher never sees version notices. |
| `engine_port` | `8000` | The engine's fixed port for `pinggy`, `pinggy-pro` and `named` classes. The same port every class; a busy port refuses the start (`409 port_busy`). Hidden in hosted Settings. |

Fields deliberately left at their defaults: `public_url` (`""`),
`tunnel_config` (`""` — set by the agent only when a named tunnel is
installed; cannot be set through the API), `public_port` (8000, unused
while `public_url` is not allowed), `sets_dir` (`""` = `<data-dir>/sets`),
`open_folder` (leave out). A missing field takes its default; a field with
a wrong value takes its default (a wrong `tunnel`/`allowed_tunnels` also
logs a line); an unknown field is kept and ignored with one log line. A
seeded `tunnel` outside `allowed_tunnels` falls back to the first allowed
tunnel with a `tunnel_not_allowed` warning until a tunnel is chosen through
the API; the file itself is not changed.

## Seeded `.env`

Also in the data dir, mode **`0600`** (owner-only; a group/other-readable
`.env` raises the `env_readable` warning). One `KEY=value` per line; the
console reads it each time it needs a value and rewrites only the line it
changes. The seed:

```
SIMPLE_ARS_AI_BASE_URL=http://127.0.0.1:8200/v1
SIMPLE_ARS_AI_API_KEY=muse-bridge
SIMPLE_ARS_AI_MODEL=muse
SIMPLE_ARS_AI_TIMEOUT=300
```

| Key | Meaning |
|---|---|
| `SIMPLE_ARS_AI_BASE_URL` | The AI bridge. With `ai: "openai"` this is the API address; the bridge is loopback-only and needs no key (see the placeholder below). |
| `SIMPLE_ARS_AI_MODEL` | `muse` — required with `openai`; the bridge always answers as this model. |
| `SIMPLE_ARS_AI_TIMEOUT` | Seconds one AI call may take (console default 60). Set above the bridge's 280 s queue wait so the console does not give up before the worker answers. |

Optional keys, added only if the teacher later adopts that option:

| Key | Meaning |
|---|---|
| `SIMPLE_ARS_PINGGY_TOKEN` | Pinggy Pro access token. Only ever here (or a real environment variable at console start, which wins) — never in `settings.json`. Passed to the engine in its environment, never on a command line. Never returned by the API; state says only `pinggy_token_set`. |
| `SIMPLE_ARS_PRESENTER_KEY` | Fixed presenter key (4–200 printable ASCII, no spaces). Not set: a new random key each class. The one secret the state does carry (`settings.presenter_key`, and in presenter links). |
| `SIMPLE_ARS_AI_SORT_MODEL` | Model for `sort_answers` and the report summary; empty = `SIMPLE_ARS_AI_MODEL`. Not seeded. |
| `SIMPLE_ARS_AI_REASONING_EFFORT` | `openai` only: `low`/`medium`/`high`. Not seeded. |
| `SIMPLE_ARS_AI_API_KEY` | Seeded as the placeholder `muse-bridge` in the seed above. It is not a credential: the bridge ignores it and the OpenAI-compatible client works without a key, but the console's AI detection refuses the `openai` choice when the key is empty, so the placeholder is required. No external AI credential exists in this setup. |

## Tunnel status codes

`tunnel_status` in the state is `null`, or `{"code", "message"}` with the
message in `ui_language`: the last tunnel problem of the current class, or
the reason the last start was refused. It clears when the class runs with
a working address, when the tunnel reports `ok` again, and at the next
class start. `class.tunnel_status` is the same object while a class has
one. A refused start also answers the code as the HTTP error (`409`,
`"reason": "tunnel"`).

| Code | When | Class | What to do |
|---|---|---|---|
| `token_missing` | Pinggy Pro chosen, no token | refused at start (409) | Ask the teacher for the token; send it via `POST /api/settings` (`pinggy_token`) or seed `.env`; start again. |
| `token_invalid` | Pinggy did not accept the token (also the `POST /api/settings` answer for a value failing the check) | ends | Teacher copies the token again from the Pinggy dashboard. Don't retry the same value. |
| `connection_blocked` | ssh could not reach Pinggy on port 443 | at start: retried up to 3 times; later: keeps running and retries | In this VM this usually means a Muse permission card is waiting (free Pinggy's random port). Approve the widest scope; check the proxy. The host hint and main-chat notice exist for this code. |
| `gate_failed_none` | The public address did not answer | at start: retried up to 3 times; after an address change: keeps running | Retry later, or choose another tunnel. |
| `gate_failed_no_post` | GET works through the address but POST bodies don't come back | as above | Something between tunnel and engine blocks POST: choose another tunnel or network. |
| `session_expired` | A Pinggy Free session ended after 60 minutes | keeps running, reconnects | Nothing to fix. Wait for `url_generation` to change, then republish the links (the console page does). |
| `ssh_missing` | No `ssh` or `ssh-keygen` | ends | Install the OpenSSH client, or choose another tunnel. |
| `cloudflared_missing` | Named tunnel chosen, no cloudflared, download not allowed | refused at start (409) | Agent installs cloudflared (PATH or `<data-dir>/bin/`); the download stays off. |
| `tunnel_not_allowed` | Chosen tunnel outside `allowed_tunnels` | refused at start (409) | Choose `named`, `pinggy` or `pinggy-pro`. |

Codes that end a class at start (`token_missing`, `token_invalid`,
`ssh_missing`, `cloudflared_missing`) are not retried. Ignore unknown
codes and show their `message`.

`warnings` (setup problems, shown until fixed): `tunnel_not_allowed`
(seeded tunnel outside the allow-list; first allowed tunnel in use — set a
tunnel via the API or fix the file) and `env_readable` (`.env` readable by
others — `chmod 600`).

## Security rules

- **Loopback only.** Shim 8100, bridge 8200, console 8300 and engine 8000
  bind `127.0.0.1`. **Never tunnel the shim, bridge or console**; the only
  tunneled port is the engine's 8000, only while a class runs, and the
  audience reaches only the engine's voting/presenter pages.
- **The shim is an allow-list, not a proxy.** `POST /hosted` forwards only
  `GET`/`POST` paths under `/api/` (no scheme, no `//`) to the fixed
  console address; the legacy pass-through forwards only the eleven
  `ALLOWED_POST` paths. The space cannot be used to reach any other local
  service.
- **Console guard.** Loopback `Host` with port; state-changing requests
  need `X-Console: 1` + JSON body; 120 MB body cap; no cookies, no CORS,
  no WebSockets. The shim adds `X-Console` itself — the page never holds a
  credential.
- **Secrets only in `.env`, mode `0600`.** Pinggy token and presenter key
  never appear in `settings.json`, logs, the support zip, or API answers —
  with the single exception of the presenter key in
  `settings.presenter_key`, the `POST /api/settings` answer, and presenter
  links. Treat state answers as secret. The token is write-only: only
  `pinggy_token_set` is ever reported, and a pasted Pinggy dashboard
  command is cut down to the token before storing.
- **Agent-mode invariants cannot be changed from the page.**
  `agent_mode` and `allowed_tunnels` in `POST /api/settings` answer
  `400 bad_request`; `tunnel_config` cannot be set through the API at all.
  No downloads at start (`allow_cloudflared_download: false`), no update
  check, only the seeded AI is tested — a class start makes no network
  call except the tunnel and its public-link check.
- **File delivery is contained.** `save-file` sanitises the filename to a
  basename of safe characters, caps decoded size at 20 MB, and writes only
  under `exports/`. Import refuses unsafe zips (`import_refused`) and
  writes nothing on refusal.
- **Console launch context is a security boundary.** The console runs in
  the agent environment because the egress proxy credentials are
  identity-bound; it is never run under systemd, and its environment
  carries the clean `NO_PROXY=127.0.0.1,localhost` and the proxy variables
  the engine and tunnel inherit.

## Language rules

- **Host messages are single-language.** Everything `host.js` says — the
  save toast, the presenter interstitial, the permission hint — and the
  shim's main-chat permission notice follow the teacher's `ui_language`
  (`en` or `zh-TW`), in that one language only, never bilingual. The
  console's own tunnel and warning messages likewise follow `ui_language`.
- How the host knows the language, in order: the console's `#language`
  menu value; the last `settings.ui_language` seen in a state answer (or
  in a settings body being sent); after a state answer has been seen, the
  document language the console set; before that, the browser language
  (Chinese → `zh-TW`, else `en`), matching the console's first-load
  fallback. If the teacher switches language while the permission hint is
  on screen, the hint redraws in the new language.
- **People are named by role.** In Chinese the presenter is 講者 and the
  audience is 聽眾； in English, "presenter" and "audience". The audience is
  never called guests or students — a class may be a talk, a meeting or a
  workshop, and the wording must fit all of them. (The presenter key is
  講者金鑰 in Chinese, as on the presenter page.)

## File formats

Native simple-ars formats throughout; the space invents none.

| File | Format |
|---|---|
| Question set | YAML (`.yaml` / `.yml`) — the native question file. Import accepts `.yaml`, `.yml`, or a `.zip` holding the question file plus the pictures and logos it uses, at the paths written in the file. Export returns the `.yaml` alone, or a `.zip` of the file and exactly the files it uses, which import takes back. |
| Pictures in a set | PNG, JPEG or GIF, animated GIFs included and saved as they are. Hosted thumbnails are still copies (PNG, or JPEG without transparency; animated GIF = first frame). |
| AI proposal attachments | PDF and pictures (PNG, JPEG, WebP, GIF, BMP, TIFF, HEIF); ≤ 4 files, ≤ 20 MB each, ≤ 20 pages per PDF, ≤ 30 pages total. |
| Class report | `ars_report_<run>.pdf`; `.html` when no Chromium-family browser is found. |
| Results | `results_<run>.zip` containing the CSV files. |
| Run folder | `<data-dir>/runs/<YYYYMMDD-HHMMSS>/` with `questions/questions.yaml` (the question copy and its pictures), `events.jsonl`, `state.json`, `run.lock` while running, plus report and zip after stop. |
| Support logs | A zip made by `POST /api/support/logs` in the data folder, secrets removed. |
| Bundle version | `version.json`: `{"console": "X.Y.Z", "api_version": 1}` — what was copied into the space. |
| Delivered files | Whatever `saveFile` carried, written under `exports/` with a sanitised name and sent to the main chat; ≤ 20 MB. |
