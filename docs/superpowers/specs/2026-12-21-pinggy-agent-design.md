# Pinggy tunnels and agent mode (issue #5, Parts 1–5)

Approved by Samson with issue #5. Part 6 (GIF pictures) has its own commits and decision entry. This spec fixes the names, defaults and behavior the issue left to the builder. Facts about Pinggy marked "seen" were observed on 2026-12-21 with OpenSSH 10.5 on macOS.

## 1. Core: `--pinggy free|pro`

- New option `--pinggy {free,pro}`, in the same mutually exclusive group as `--public-url`, `--no-tunnel` and `--cloudflare-tunnel-config`. New module `src/simple_ars/pinggy.py`; the supervisor reuses `QuickTunnel`'s restart and back-off loop.
- The system `ssh` (`shutil.which("ssh")`) is used. No Pinggy CLI, no download. Missing → `ssh_missing`, exit 2.
- **One ssh config file for both modes**, run as `ssh -F <file> -R0:localhost:<port> <alias>`. Because of `-F`, the user's `~/.ssh/config` is never read. The file is written with `0600` permissions, rewritten before each ssh start and deleted when the tunnel stops. It holds:
  - Free: `Host a.pinggy.io`, `User tcp` (TCP mode). Pro: `Host pro.pinggy.io`, `User "<token>"` (HTTP mode).
  - `Port 443`, `StrictHostKeyChecking accept-new`, `UserKnownHostsFile "<dir>/pinggy_known_hosts"` (the user's `~/.ssh/known_hosts` is never touched; seen working for both hosts), `ServerAliveInterval 30`, `ServerAliveCountMax 3`, `ExitOnForwardFailure yes`, `BatchMode yes` (never wait for a password prompt), `PubkeyAuthentication no` and `IdentityAgent none` (Pinggy needs no key; the user's keys are never offered to it), `RequestTTY no`.
  - With a proxy: `ProxyCommand "<python>" -m simple_ars.sshproxy %h %p`. `sshproxy` is our own small helper: it reads `https_proxy`/`HTTPS_PROXY` (and `NO_PROXY`), opens an HTTP CONNECT tunnel (Basic auth from the URL if given), and copies stdin/stdout both ways. Because it is Python, it works the same on macOS, Windows and Linux; there is no `nc`/`connect.exe` dependency.
- Folder for these files: `<runs-dir>/.pinggy/` (the console passes `<data-dir>/runs`, so it sits in the data folder). The known-hosts file stays between runs.
- **Free = TCP.** Seen: stdout line `tcp://<name>.run.pinggy-free.link:<port>` → public URL `http://<name>.run.pinggy-free.link:<port>`. Plain `http`: votes and names travel unencrypted (documented trade-off). The cookie code already sets `Secure` only on https.
- **Pro = HTTP.** Seen: stdout `You are authenticated as …` then `https://<x>.a.pinggy.link`. The "authenticated as" line contains the account email; it is never printed or logged. A wrong token: Pinggy silently opens a *free* HTTP tunnel and prints `You are not authenticated.` (seen). On the Pro host that line means `token_invalid`: ssh is stopped and no restart is tried.
- **Startup check** as for the Quick Tunnel: the first URL must pass `GET /healthz` + `POST /api/echo` (`self_test`) before READY_JSON; failures → `gate_failed_no_post` / `gate_failed_none` after the tries.
- **Reconnects.** ssh is restarted with back-off when it exits. Free sessions end after 60 minutes (seen: "Your tunnel will expire in 60 minutes"): an exit after a Free session that lasted 55 minutes or more is `session_expired`. The new address prints `Tunnel address changed…` and `READY_JSON {…, "changed": true}`, as for the Quick Tunnel. A Pro reconnect that gives the same URL is not a change.
- **Status codes.** A machine-readable line on stdout, like `PROGRESS_JSON`: `TUNNEL_JSON {"code": "<code>", "tunnel": "<pinggy|pinggy-pro|quick|named>", "message": "<English>"}`, plus exit 2 when the code is fatal at startup. Codes: `token_missing`, `token_invalid`, `connection_blocked`, `gate_failed_no_post`, `gate_failed_none`, `session_expired`, `ssh_missing`, `cloudflared_missing` (the core's existing "install cloudflared" exit gets this line too). Launchers translate codes; the core message stays English.

## 2. The Pro token

- Read only from `SIMPLE_ARS_PINGGY_TOKEN` (the environment, or `./.env` through the existing `load_env_file`; added to `.env.example`). Never printed, logged, put in READY_JSON or on any command line.
- **Clean-up** (`pinggy.parse_token`): trim; if `@pro.pinggy.io` occurs, keep what is before the `@` and after the last whitespace (a pasted dashboard command).
- **Check** (Samson, 2026-12-21: allow every typable character, since Pinggy's format may change): 1 to 200 printable ASCII characters (`!` to `~`), except `@`, `"`, `'`, `\`, `%`, `$` and `` ` ``, and not starting with `-`. Spaces and control characters never pass. `"` and `\` would break the quoted `User` line; `%` and `$` would be expanded by newer ssh versions as tokens or variables; `@` splits user and host. Anything else → `token_invalid` with the rule in the message.

## 3. Console

- `TUNNELS = ("quick", "named", "pinggy", "pinggy-pro", "public_url", "none")`, in that menu order. Pinggy never calls `fetch_cloudflared_if_needed`.
- **Secrets live only in `<data-dir>/.env`** (`0600`): the AI settings as now, `SIMPLE_ARS_PINGGY_TOKEN`, and `SIMPLE_ARS_PRESENTER_KEY` (moved out of `settings.json`; decision C20). A real environment variable set when the console starts wins over `.env`. `write_env` keeps lines and keys it did not write. On macOS and Linux, a `.env` readable by group or others gets a log warning and a state warning.
- **Migration:** a `presenter_key` found in `settings.json` is written to `.env` (unless `.env` already has one) and removed from `settings.json` at the first start. The state's `settings.presenter_key` stays (the Settings page already gets it today); `presenter_key_set` is added.
- **Settings API:** `POST /api/settings` accepts `pinggy_token` (write-only; `""` removes it). It is cleaned and checked as in §2; a bad one → 400 `token_invalid`. The response and state give only `pinggy_token_set`.
- **New `settings.json` fields:** `agent_mode` (bool, default `false`), `allow_cloudflared_download` (bool or `null`; `null` means "yes" outside agent mode and "no" in agent mode), `allowed_tunnels` (list of tunnel names or `null` = all). Flag `--agent-mode` and environment `SIMPLE_ARS_CONSOLE_AGENT_MODE=1` turn agent mode on for that start; `--allowed-tunnels a,b` and `SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS=a,b` likewise set the allow-list. A flag or environment value wins over the file.
- **Seeding:** missing fields take defaults; unknown fields are logged once and kept when the file is saved again; a file that exists is never replaced by defaults.
- **Agent mode:** no downloads at start unless `allow_cloudflared_download` is on; class start with `quick`/`named` and no cloudflared → `cloudflared_missing` (message names both fixes). The console's update check is off. The engine always gets `--no-update-check` (as now; tested). The default tunnel is not changed.
- **Allow-list:** a settings change or seeded file that selects a tunnel outside the list is refused (API: 400 `tunnel_not_allowed`; seeded file: the first allowed tunnel is used and the reason logged and shown in state). The Settings menu shows only allowed tunnels.
- **State additions:** `api_version: 1` (raised only on breaking changes), `public_url`, `url_generation` (raised each time the public URL really changes, also within a class), `tunnel_status: {"code", "message"}` (message in the console language), `pinggy_token_set`, `presenter_key_set`, `agent_mode`, `allowed_tunnels`, `versions.commit` (git commit when run from a clone).
- **Settings page:** Pinggy Free and Pinggy Pro in the menu; for Pro a masked field "Pinggy Pro access token" with the hint "The code before @pro.pinggy.io in your Pinggy dashboard command." and a link to the user guide (§5). Every tunnel code has an `en` and `zh-TW` message.
- **AI attachments:** checked for the OpenAI-compatible runner; made to work if the API can take images (chat completions content parts), else a clear message and a documented limit.

## 4. Docs

- `docs/for-ai-agents.md`: the agent contract (Part 4 of the issue). `docs/decisions.md` Q68 (Pinggy, refers to Q2). `console/docs/decisions.md` C20 (secrets only in `.env`, presenter key moved), C21 (agent mode, download opt-in, allow-list, `api_version`).
- **User guide (Part 5):** a Pinggy section in `docs/tunnel-setup.md` (Free vs Pro, limits, how the core runs ssh), and the teacher steps for the Pro token in `docs/user-manual.md` and `docs/user-manual.zh-TW.md` (section "Pinggy Pro"). The console field links to that section in the language of the console. The README links to the manual section.
- `docs/todo.md` → Windows: ssh, ProxyCommand through a proxy, the token field, Free and Pro on Windows.
