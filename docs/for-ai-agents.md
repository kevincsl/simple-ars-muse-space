# simple-ars for AI agents and launchers

This document is for AI agents, launcher scripts and other programs that start simple-ars, put it behind a tunnel or proxy, and need to know whether it works. It describes a fixed self-test contract: two HTTP endpoints whose paths, request shapes and answers do not change between versions. Use them instead of reading the audience or presenter pages, whose wording, markup and file names can change in any release.

The contract was added after 1.5.0 (decisions.md Q45). Everything here applies to that version and later unless a section says otherwise.

## Summary

| Request | Pass |
|---|---|
| `GET <base>/api/healthz` | HTTP 200, JSON `{"ok": true, "version": "<x.y.z>"}` |
| `POST <base>/api/echo`, body `{"nonce": "<your nonce>"}` | HTTP 200, JSON `{"nonce": "<the same nonce>"}` |

`<base>` is the address you want to test: the public tunnel URL (for example `https://some-words.trycloudflare.com`, an ngrok or Pinggy address, or a school reverse proxy), or `http://127.0.0.1:<port>` for the local server. No path prefix: simple-ars always serves from the root of its address.

A tunnel is working when both pass through `<base>`. One without the other is not enough:

- `GET /api/healthz` proves the address reaches a running simple-ars.
- `POST /api/echo` proves that POST bodies get through unchanged. Phones send every vote and every audience name as a JSON POST, and some proxies pass GET requests but block or rewrite POST bodies. Only the echo catches that before the audience does.

## GET /api/healthz

Request: `GET <base>/api/healthz`. No body, no headers needed, no key, no cookie.

Answer:

```
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store

{"ok": true, "version": "<x.y.z>"}
```

- `ok` is always `true` when simple-ars answers. Anything else (a different status, an HTML page, a timeout, a JSON body without `"ok": true`) means the request did not reach simple-ars: the tunnel is down, the address is wrong, or something in between answered instead.
- `version` is the installed simple-ars version (`"unknown"` when the package metadata is missing, for example when run from an unusual checkout). Use it to pick behavior for older or newer engines; don't require a specific value.
- Other fields may be added later. Ignore fields you don't know.

## POST /api/echo

Request:

```
POST <base>/api/echo
Content-Type: application/json

{"nonce": "k3Jd_8a-Qz19"}
```

Answer when the nonce is valid:

```
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store

{"nonce": "k3Jd_8a-Qz19"}
```

Rules for the nonce:

- 8 to 64 characters, each one of `A–Z`, `a–z`, `0–9`, `_`, `-`. Regular expression: `^[A-Za-z0-9_-]{8,64}$`.
- Make a new random one for every attempt (for example 16 hex characters from a secure random source), so a cached or replayed answer can't pass.
- Compare the returned `nonce` with the one you sent, exactly. A 200 with a different nonce, or without one, is a failure: something between you and simple-ars changed the body or answered for it.

Everything else gets `400` with `{"error": "invalid"}`: a nonce with other characters or another length, a non-string nonce, a missing `nonce` key, a body that is not a JSON object, a body that is not JSON, and any body over 256 bytes. `GET /api/echo` gets `405`. Extra keys in a valid object are ignored, as long as the whole body stays within 256 bytes.

## What they never reveal

Both endpoints can be reached by anyone who has the tunnel address, so they return nothing about the run: no session code, no question, no counts, no audience names, no presenter key, no device cookie. They have no side effects: they don't create a device ID, don't count as a phone, and don't change anything simple-ars shows or saves.

## A complete check

Shell:

```bash
BASE=https://some-words.trycloudflare.com
NONCE=$(openssl rand -hex 8)
curl -fsS --max-time 10 "$BASE/api/healthz"
curl -fsS --max-time 10 -X POST -H 'Content-Type: application/json' \
  -d "{\"nonce\":\"$NONCE\"}" "$BASE/api/echo" | grep -q "\"$NONCE\"" && echo PASS || echo FAIL
```

Python (httpx; `requests` works the same way):

```python
import secrets, time, httpx

def check(base: str, timeout_s: float = 90.0) -> str:
    """'ok', 'no_post' (GET works, POST echo doesn't), or 'none' (no answer)."""
    deadline = time.monotonic() + timeout_s
    get_ok = False
    with httpx.Client(timeout=5.0) as c:
        while time.monotonic() < deadline:
            try:
                r = c.get(f"{base}/api/healthz")
                if r.status_code == 200 and r.json().get("ok") is True:
                    get_ok = True
                    nonce = secrets.token_hex(8)
                    r = c.post(f"{base}/api/echo", json={"nonce": nonce})
                    if r.status_code == 200 and r.json().get("nonce") == nonce:
                        return "ok"
            except (httpx.HTTPError, ValueError, AttributeError):
                pass
            time.sleep(1.0)
    return "no_post" if get_ok else "none"
```

Retry for a while before giving up. A brand-new tunnel address often fails at first:

- A new Cloudflare Quick Tunnel answered about 30 seconds after cloudflared reported it registered (measured 2026-12-13). simple-ars itself waits up to 90 seconds.
- On macOS, the first lookup of a brand-new hostname can fail and be cached as "not found" for about a minute. Phones are usually not affected. If you test from the same machine and keep getting name-resolution errors for a new address, wait and retry rather than restarting the tunnel.

Suggested order when you start simple-ars yourself:

1. Start it, then check `http://127.0.0.1:<port>/api/healthz` until it answers. The default port is 8000 (`--port`).
2. Start or confirm the tunnel, then run the full check (healthz and echo) against the public address.
3. Only then show the audience link or QR code to people.

## Older versions (1.5.0 and earlier)

These two endpoints don't exist there: `/api/healthz` and `/api/echo` return 404. Fall back to:

- `GET <base>/healthz`: plain text `ok` (still present in every version).
- 1.5.0 also answers `GET <base>/healthz?echo=<word>` with the word itself, for a word of 8 to 32 letters and digits. It proves GET only, not POST.

A good launcher tries `/api/healthz` first and falls back to `/healthz` on 404.

## What simple-ars checks by itself

You don't need to repeat these, but they explain the terminal messages and the presenter's status line:

| How simple-ars was started | Its own check | When it fails |
|---|---|---|
| Default (Cloudflare Quick Tunnel) | Before anything is printed or shown: the same `POST /api/echo` through Cloudflare, for up to 90 s per tunnel. The terminal says `Waiting for the tunnel to be ready (try 1 of 5)…`. | Kills that tunnel, starts a new one 3 s later, at most 5 tunnels; then exits with code 2. Nothing is shown until a tunnel passes. |
| `--cloudflare-tunnel-config FILE` (named tunnel) | In the background after startup: `GET /healthz`, then `POST /api/echo`, for up to 30 s, repeated while it fails. | Warning only. Nothing is stopped or held back. |
| `--pinggy free` / `--pinggy pro` | Before anything is printed or shown: `GET /healthz`, then `POST /api/echo`, through Pinggy, for up to 30 s per ssh start. After a reconnect with a new address: the same check in the background. | Ends that ssh and starts it again, at most 3 starts; then exits with code 2 and a `TUNNEL_JSON` line (`gate_failed_none`, `gate_failed_no_post` or `connection_blocked`). |
| `--public-url URL` (a tunnel you run yourself) | In the background after startup: `GET /healthz`, then `POST /api/echo`, for up to 30 s. | Warning only. Nothing is stopped or held back. |
| `--no-tunnel` | None. | — |

Status line on the presenter screen, and the matching `tunnel_status` value:

| Status line | `tunnel_status` | Meaning |
|---|---|---|
| Public URL ready | `ready` | Both GET and POST echo passed through the public address. |
| Public URL not reachable from this laptop yet | `unverified` | No answer from the public address, seen from the laptop. |
| Public URL may not pass votes — check the tunnel | `no_post` | GET works, but the POST echo did not come back unchanged. Votes may not arrive. |
| Tunnel starting… / Tunnel reconnecting… | `starting` / `down` | cloudflared or ssh (Pinggy) is starting or restarting. |
| Same Wi-Fi only (--no-tunnel) | `lan` | No public address. |

Terminal warnings that come from these checks:

- `warning: <url>/healthz did not answer — is your tunnel running?`
- `warning: <url> answers, but a POST through it did not come back unchanged — votes may not get through. Check your tunnel or proxy.`

## Start information

While a Quick Tunnel starts (often 30–60 s, sometimes longer), simple-ars prints one machine-readable line on stdout at each stage, so a launcher can show where it is:

```
PROGRESS_JSON {"stage": "tunnel_starting", "tunnel": "quick", "attempt": 1, "attempts": 5}
PROGRESS_JSON {"stage": "tunnel_address", "tunnel": "quick", "attempt": 1, "attempts": 5}
PROGRESS_JSON {"stage": "tunnel_testing", "tunnel": "quick", "attempt": 1, "attempts": 5}
```

- `tunnel_starting`: cloudflared was started. `tunnel_address`: Cloudflare gave the tunnel an address (usually a few seconds). `tunnel_testing`: simple-ars is waiting for a test message to come back through the tunnel; most of the wait is here.
- A tunnel that gets no address or fails its test is replaced: the lines start again at `tunnel_starting` with the next `attempt`, up to `attempts`. After the last one fails, simple-ars ends with an error, as before.
- The stages end with the `READY_JSON` line below. There is no percentage: nobody knows how long Cloudflare takes.
- Only the Quick Tunnel prints these lines (the other modes are ready in a few seconds), and only at startup, not when a running tunnel restarts. A launcher should ignore stages and fields it does not know.
- Versions 1.9.0 and earlier don't print them.

Once the server is up (with the Quick Tunnel: after the tunnel passed its test), simple-ars prints one machine-readable line on stdout, right after the human `Results:` line:

```
READY_JSON {"version": "1.8.0", "port": 8000, "presenter_url": "http://localhost:8000/present?key=...", "presenter_remote_url": "https://example.trycloudflare.com/present?key=...", "presenter_remote_qr_url": "http://localhost:8000/present/qr?key=...", "audience_url": "https://example.trycloudflare.com/join?code=...", "public_url": "https://example.trycloudflare.com", "run_dir": "/home/me/simple-ars/runs/20261213-090000"}
```

- `presenter_url` is the local presenter page and always has the key. `presenter_remote_qr_url` is a local page (laptop only) with a QR code of `presenter_remote_url`, to scan with a phone; it is filled whenever `presenter_remote_url` is. `presenter_remote_url`, `audience_url` and `public_url` are filled in every mode: with `--no-tunnel` they use the laptop's address on the local network (`http://<LAN IP>:<port>`). A launcher should still accept `null` there (the line has room for a run with no address). `run_dir` is an absolute path.
- The line has no field for the session code. `audience_url` is the link the audience opens, and it carries the code as before.
- When a Quick Tunnel restarts or a Pinggy Free session ends and the address changes, the same line is printed again with `"changed": true` (see "Reconnects and new addresses" above).
- Read this line instead of the human lines (`Presenter:`, `Audience:` ...), whose wording can change. The `presenter_url` key is a secret, as before.
- Versions 1.6.0 and earlier don't print it.

## Pinggy tunnels (`--pinggy free|pro`)

For an environment where Cloudflare's Quick Tunnel is blocked but outbound ssh on port 443 works (some agent VMs), the core can open a Pinggy tunnel itself through the system `ssh` client. Nothing is downloaded and no Pinggy binary is used. simple-ars offers the options; the agent decides which tunnel fits its environment. Background, limits and measured speed: [tunnel-setup.md §3](tunnel-setup.md#3-pinggy---pinggy-free-or---pinggy-pro). With 100 phones both plans are much slower than Cloudflare (95% of polls within 1.4 to 2.6 s, against 0.05 s), so prefer a Cloudflare tunnel when one works.

```bash
SIMPLE_ARS_NO_UPDATE_CHECK=1 uv run simple-ars questions/talk.yaml --pinggy free --no-browser
SIMPLE_ARS_NO_UPDATE_CHECK=1 uv run simple-ars questions/talk.yaml --pinggy pro --no-browser   # token in the environment or ./.env
```

`--pinggy` cannot be combined with `--public-url`, `--no-tunnel` or `--cloudflare-tunnel-config`.

| | `--pinggy free` | `--pinggy pro` |
|---|---|---|
| Pinggy mode | TCP (`tcp@a.pinggy.io`); no screening page | HTTP (`<token>@pro.pinggy.io`); no screening page |
| `public_url` | `http://<name>.run.pinggy-free.link:<port>`: plain http, and `<name>` contains the machine's public IP address | `https://<name>.a.pinggy.link` |
| Address changes | on every start, and after each 60-minute session | normally never for the same token; checked after every reconnect |
| Signal sockets | first 100 phones | up to 2000 |

### The token (Pro only)

- The core reads the token only from `SIMPLE_ARS_PINGGY_TOKEN`: the environment, or a line in `./.env` (the folder simple-ars is started from), read at start like the `SIMPLE_ARS_AI_*` settings. A variable already in the environment wins over `.env`. There is no flag, token file or other setting for it.
- Write `.env` with `0600` permissions (owner only), and never commit it.
- Pass only the token. If the value contains `@pro.pinggy.io` (someone pasted the whole dashboard command), simple-ars keeps the part before the `@` and after the last space. Keywords joined with `+` that would change the tunnel type (`+tcp`, `+tls`, `+tlstcp`, `+udp`) are dropped. Never build an ssh command from user input yourself: simple-ars never runs a command it was given.
- After that, the token must be 1 to 200 printable ASCII characters (`!` to `~`), without `@ " ' \ % $` `` ` ``, and not starting with `-`. Anything else exits with code 2 and `token_invalid`.
- The token is never printed, logged, put in `READY_JSON` or `TUNNEL_JSON`, or put on a command line: it is only in an owner-only ssh config file, passed to ssh with `-F` and deleted when simple-ars stops.

### What the core does with ssh

- Its files are in `<runs-dir>/.pinggy/` (default `runs/.pinggy/`; `--runs-dir` moves it): its own ed25519 key (`pinggy_key`, made once with `ssh-keygen` and kept), its own known-hosts file (`pinggy_known_hosts`, `StrictHostKeyChecking accept-new`) and the ssh config (`ssh_config`, rewritten before each ssh start, deleted on stop). Folder `0700` and files `0600` on macOS and Linux; owner-only with `icacls` on Windows. The user's `~/.ssh` (config, known_hosts, keys, agent) is never used.
- ssh runs as `ssh -F <runs-dir>/.pinggy/ssh_config -T -R0:127.0.0.1:<port> <host>` on port 443, with `BatchMode yes` (it never waits for input).
- Before printing `READY_JSON`, the address must pass `GET /healthz` and `POST /api/echo` through Pinggy (up to 30 s). Up to 3 ssh starts; then exit code 2 with a `TUNNEL_JSON` line. All of this takes at most 300 s.
- If ssh exits later, the core starts it again with back-off.
- Tested on macOS, Windows 11 (built-in OpenSSH 9.5) and Linux (Ubuntu, OpenSSH 9.6).

### Proxy

If `https_proxy` or `HTTPS_PROXY` is set in the environment, ssh connects through it with HTTP CONNECT, using a small helper that ships with simple-ars (`sshproxy.py`, standard-library Python, run with the same Python as simple-ars). It works the same on macOS, Windows and Linux. `http://` and `https://` proxy addresses work; a `user:password@` in the address is sent as Basic auth and never printed. A host matched by `NO_PROXY` / `no_proxy` is reached directly. With no proxy set, ssh connects directly. The proxy variables are read from the environment only, not from `.env`. The proxy must allow CONNECT to `a.pinggy.io:443` (Free) or `pro.pinggy.io:443` (Pro).

### TUNNEL_JSON

Tunnel problems are printed on stdout as one machine-readable line each, in addition to the human message on stderr:

```
TUNNEL_JSON {"code": "connection_blocked", "tunnel": "pinggy", "message": "Could not connect to Pinggy with ssh on port 443 through the proxy. …"}
```

- `tunnel` is `pinggy` (Free), `pinggy-pro`, `quick` or `named`.
- `message` is English and may change; translate by `code`. It never contains the token or the Pinggy account name.
- A code that comes before `READY_JSON` ends the start: simple-ars exits with code 2. A code after `READY_JSON` means the server keeps running and the tunnel is retrying.
- Ignore codes you don't know.

| Code | Tunnel | When | Ends the start? | What an agent should do |
|---|---|---|---|---|
| `ssh_missing` | `pinggy`, `pinggy-pro` | No `ssh` or `ssh-keygen` found (on Windows also not in `%SystemRoot%\System32\OpenSSH`), or `ssh-keygen` could not make the key | yes | Install the OpenSSH client (Linux: `openssh-client`; Windows: the optional feature "OpenSSH Client"), or choose another tunnel. |
| `token_missing` | `pinggy-pro` | `SIMPLE_ARS_PINGGY_TOKEN` is not set or empty | yes | Ask the user for the token ([user manual, Pinggy Pro](user-manual.md#pinggy-pro)) and set it. |
| `token_invalid` | `pinggy-pro` | The value fails the token check, or Pinggy did not accept the token (it says "You are not authenticated") | yes (also stops the tunnel if it happens on a reconnect) | Ask the user to copy the token again from the Pinggy dashboard. Don't retry with the same value. |
| `connection_blocked` | `pinggy`, `pinggy-pro` | ssh could not get an address from Pinggy after 3 starts (the message ends with ssh's last line); later, once per outage while reconnecting | at start, yes; later, no | Check network access to port 443 (and the proxy). In a VM, a network permission waiting for approval looks like this: ask the host to allow it, then start again. |
| `gate_failed_none` | `pinggy`, `pinggy-pro` | Pinggy gave an address, but nothing came back through it | yes | Retry later or choose another tunnel. |
| `gate_failed_no_post` | `pinggy`, `pinggy-pro` | GET works through the address, but the POST echo did not come back unchanged: votes may not arrive | yes | Something between Pinggy and simple-ars blocks POST bodies. Choose another network or tunnel. |
| `session_expired` | `pinggy` | A Free session ended after 60 minutes | no | Nothing to fix: the core reconnects. Wait for the next `READY_JSON` with `"changed": true` and republish the new links. |
| `cloudflared_missing` | `quick`, `named` | cloudflared is not installed | yes | Install cloudflared, or choose a tunnel that doesn't need it (`--pinggy`, `--public-url`, `--no-tunnel`). |

### Reconnects and new addresses

When the public address changes while the server runs (a Free session ended, or a Quick Tunnel restarted), the core prints the full `READY_JSON` line again with `"changed": true`:

```
TUNNEL_JSON {"code": "session_expired", "tunnel": "pinggy", "message": "The free Pinggy session reached its 60-minute limit. …"}
READY_JSON {"version": "…", "port": 8000, …, "public_url": "http://<new-name>.run.pinggy-free.link:<port>", "run_dir": "…", "changed": true}
```

Take the new `audience_url`, `presenter_remote_url` and `public_url` from it and republish them; phones on the old address must scan the new QR code. The presenter screen's QR codes update by themselves. A Pro reconnect that gets the same address prints nothing: phones carry on.

## New version notice

After the ready lines, simple-ars checks once in the background whether a newer release exists (it fetches `https://raw.githubusercontent.com/samsonchen/simple-ars/main/pyproject.toml`, 3 s timeout). When there is one, it prints two lines on stdout:

```
UPDATE_AVAILABLE_JSON {"current": "1.5.1", "latest": "1.6.0"}
simple-ars 1.6.0 is available (you have 1.5.1). To update (not during a talk): run `git pull` in the simple-ars folder. What's new: https://github.com/samsonchen/simple-ars/blob/main/CHANGELOG.md
```

- Nothing is printed when the installed version is the latest, or when the check fails for any reason (offline, blocked, slow). It never updates anything and never delays the start.
- A launcher can read the `UPDATE_AVAILABLE_JSON` line and tell its user. The line may come a few seconds after the ready lines, or not at all.
- Turn it off with `--no-update-check` or the environment variable `SIMPLE_ARS_NO_UPDATE_CHECK=1`.
- **Agents that start the core directly:** set `SIMPLE_ARS_NO_UPDATE_CHECK=1` (or pass `--no-update-check`). The check reaches `raw.githubusercontent.com`, which in some agent VMs shows a network permission card at every start.
- Versions 1.5.1 and earlier don't have this check.

## Other things a launcher should know

- **Presenter key.** The presenter page is `/present?key=<key>`, printed in the terminal on the `Presenter:` and `Presenter Remote:` lines. Treat the key as a secret. By default it is random on every run. To fix it, set `SIMPLE_ARS_PRESENTER_KEY` (also read from `./.env`) or pass `--presenter-key KEY` (the flag wins): 4 to 200 printable ASCII characters (code points 33 to 126: no spaces, no control or non-ASCII characters), otherwise exit code 2 and nothing starts; the printed addresses carry it URL-encoded and `READY_JSON` keeps its shape. `GET /present` without a key serves a page with only a key box; the `/present/qr`, `/present/page-pic/…` and `/api/presenter/*` routes still answer 403 without the key. 8 wrong keys from one visitor (`CF-Connecting-IP` when the request comes from the computer itself, else the client address) or 40 in all within 10 minutes make key checks answer `429` with `Retry-After: 60` for a minute; a right key does not clear the count. With a public address the next line is `Presenter Remote QR: http://localhost:<port>/present/qr?key=<key>` (printed again after a Quick Tunnel restart): a page with a large QR code of the current `Presenter Remote` link, for scanning with a phone. It needs the same key (403 without it) and is also served at the public address: take the `Presenter Remote` link and change `/present` to `/present/qr`. Hold this line back like the other key lines until the links are published, and never show the page on the projector. Without a public address the page says so instead of showing a code. The self-test endpoints never need it.
- **Audience link.** The `Audience:` line in the terminal is the link to show or turn into a QR code (`<base>/join?code=<session code>`). simple-ars also serves that QR code itself at `/qr/home.svg`.
- **Ready line.** `simple-ars <version> (<date>) ready` is printed once the server is up and, with the Quick Tunnel, after the tunnel passed its test. The addresses follow on the next lines.
- **Check a question file without starting anything.** `uv run simple-ars --check FILE` prints an `OK:` line (plus warnings) and exits 0, or prints errors and exits 2.
- **Scripts that must not wait for a keypress.** simple-ars asks nothing at start: every start is a new run in a new folder. `--no-browser` stops it from opening the presenter page.
- **Opening a question (`goto`).** `/present?q=<question id>` opens that question: the page sends the presenter action `POST /api/presenter/action` with `{"action": "goto", "question": "<id>"}` (no `session_id`; the key as for every presenter action) once it has the key and is on screen, then removes `q` from the address. Inside a frame it sends it when the frame is shown (at least half of it visible in the top page for 0.3 s), not when it is merely loaded, and again each time the frame comes back on screen; a frame off screen does not poll. A key typed in one frame is used at once by the other frames on the page. The same question changes nothing in any state; another question while voting is open stops the vote first (`voting_stopped` with `by: presenter`), then moves, as Next does; while a quick-fire question is still being read it just moves. `/present?q=title` (`"question": "title"`) goes to the title page the same way: nothing happens when the run is already there; from a question it stops an open vote first, keeps the round, and arrives at the title page as Previous from the first question does. `title` is reserved: a question file with `id: title` is refused. An id that is not in the file answers `404 {"error": "unknown_question"}`. This is how slides that show the presenter screen in a frame (simple-ars embed) pick the question.
- **Stopping.** simple-ars saves the results and stops cloudflared when it gets SIGINT (Ctrl-C), SIGTERM, SIGHUP (POSIX; also sent when its terminal closes) or SIGBREAK (Windows, Ctrl-Break). Closing a Windows console window is not a clean stop: Windows ends simple-ars before it can write the results (run `simple-ars-report` on that run folder to finish it), so on Windows stop it with Ctrl-C or one of the ways below. Start it so that you can reach it with one of these:
  - macOS and Linux: start with `start_new_session=True` (its own process group) and stop it with `SIGINT` (or `SIGTERM`).
  - Windows: start with `creationflags=subprocess.CREATE_NEW_PROCESS_GROUP` and stop it with `os.kill(pid, signal.CTRL_BREAK_EVENT)`. `TerminateProcess` (what `Popen.terminate()` does on Windows) cannot be caught: no results are written.

  In a terminal it then asks whether to make a PDF report; when stdin is not a terminal it doesn't ask. Make a report later with `uv run simple-ars-report runs/<folder>`.
- **No AI.** `--ai none` runs with no AI at all: no `claude`/`agy`/`codex` check or login needed, raw word clouds, names shown as typed (no name check, no warning), no answer sorting. `--ai-model` is an error with it.
- **Polling, not push.** Phones poll every 2 s and the presenter page every 1 s. A tunnel doesn't need WebSockets or server-sent events. There is one optional signal-only WebSocket, `/api/signal`: it carries only small JSON hints that voting opened or closed (phones then fetch the state over HTTP), sends nothing about answers, and takes no input. A relay or tunnel that refuses WebSockets is fine: phones keep polling and everything works.

## Run folders and the report tool

- **Question copy.** Every run folder has `questions/questions.yaml`, a copy of the question file, with the pictures at the same relative paths. It is written when the run starts and not replaced later (every start is a new run); the `run_started` event has `question_copy` when it was written. Older run folders have none.
- **`run.lock`.** A running simple-ars holds an operating-system lock on `<run folder>/run.lock`. The system drops it when the process ends, however it ends. A second simple-ars on the same run folder says the run is already open.
- **`uv run simple-ars-report RUN_DIR`** exit codes: 0 report written; 2 error (no results, or a run that did not stop whose question file can't be read: nothing is written); 3 the run is still going (`This run is still going. Stop simple-ars first, then make the report.`).
- **Finishing.** A run did not stop when `events.jsonl` has a `run_started` after its last `run_stopped` (power cut, killed process). The report tool then writes what Ctrl-C would have written, from `state.json`, with no AI call, server or tunnel, and prints `This run did not stop (the computer may have shut down). Finished it from state.json: N questions with answers.` before the report. It never rewrites `state.json` and never loses a vote: a live round that no longer fits a question file edited since the talk is written as recorded (question id, option numbers or text; type and title blank if the question is gone), with a line `The answers to question '<id>' were written as recorded, because the question changed since the talk.` A run without a copy of its question file prints `This run has no copy of its question file; used <path> as it is now.`
- **`simple_ars.report.run_summary(run_dir) -> dict`** is cheap (no AI, no PDF) and raises `ValueError` when the folder has no `state.json`. Keys: `run_dir`, `started_at` (ISO time of `run_started`, or `None`), `title`, `question_file` (the path the run started from), `answered` (questions with at least one answer), `stopped` (`False`: finishing is needed), `running` (the lock is held), `report` (path of the newest `ars_report_*.pdf`, else `.html`, else `None`) and `has_copy`.

## The console for agents

(written in the next step)

## Where this is defined

- Server: `src/simple_ars/app.py` (`api_healthz`, `api_echo`).
- Run folders: `src/simple_ars/storage.py` (copy, lock), `finish.py`, `report.py` (`run_summary`).
- simple-ars's own checks: `src/simple_ars/tunnel.py` (`echo_test` for the Quick Tunnel, `self_test` for the others).
- Tests: `tests/test_api.py` and `tests/test_tunnel.py`.
- New version notice: `src/simple_ars/updatecheck.py`, tests in `tests/test_updatecheck.py`.
- Start information: `ready_info` in `src/simple_ars/__main__.py` (printed as `READY_JSON`), tests in `tests/test_cli.py`.
- Start progress: `progress` in `src/simple_ars/tunnel.py` (printed as `PROGRESS_JSON`), tests in `tests/test_tunnel.py`.
- Pinggy: `src/simple_ars/pinggy.py` (ssh, token, codes), `src/simple_ars/sshproxy.py` (proxy helper), `tunnel_json` in `src/simple_ars/tunnel.py` (printed as `TUNNEL_JSON`), tests in `tests/test_pinggy.py` and `tests/test_sshproxy.py`.
- Stopping: `stop_signals` in `src/simple_ars/__main__.py`, tests in `tests/test_cli.py`.
- No AI: `--ai none` in `src/simple_ars/__main__.py` (`engine.ai_off` in `src/simple_ars/state.py`), tests in `tests/test_state.py` and `tests/test_cli.py`.
- Decisions: `docs/decisions.md` Q43 (Quick Tunnel test), Q45 (this contract), Q47 (new version notice), Q49 (Presenter Remote QR), Q50 (start information), Q51 (stopping), Q52 (no AI), Q65 (start progress) and Q69 (Pinggy).
