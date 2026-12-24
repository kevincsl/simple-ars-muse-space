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

While a Quick Tunnel or a Pinggy tunnel starts (a Quick Tunnel often takes 30–60 s, sometimes longer), simple-ars prints one machine-readable line on stdout at each stage, so a launcher can show where it is:

```
PROGRESS_JSON {"stage": "tunnel_starting", "tunnel": "quick", "attempt": 1, "attempts": 5}
PROGRESS_JSON {"stage": "tunnel_address", "tunnel": "quick", "attempt": 1, "attempts": 5}
PROGRESS_JSON {"stage": "tunnel_testing", "tunnel": "quick", "attempt": 1, "attempts": 5}
```

- `tunnel`: `quick`, `pinggy` (Pinggy Free) or `pinggy-pro`, the same names as in `TUNNEL_JSON`. A Pinggy tunnel has 3 `attempts`.
- `tunnel_starting`: cloudflared (or ssh, for Pinggy) was started. `tunnel_address`: the tunnel got an address (usually a few seconds). `tunnel_testing`: simple-ars is waiting for a test message to come back through the tunnel; most of the wait is here.
- A tunnel that gets no address or fails its test is replaced: the lines start again at `tunnel_starting` with the next `attempt`, up to `attempts`. After the last one fails, simple-ars ends with an error, as before.
- The stages end with the `READY_JSON` line below. There is no percentage: nobody knows how long Cloudflare takes.
- Only the Quick Tunnel and Pinggy tunnels print these lines (the other modes are ready in a few seconds), and only at startup, not when a running tunnel restarts or a Pinggy Free address changes. A launcher should ignore stages and fields it does not know.
- Versions 1.9.0 and earlier don't print them; versions before Pinggy support print them for the Quick Tunnel only.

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

Cloudflare (the Quick Tunnel, or a named tunnel) stays the recommended tunnel; simple-ars supports Pinggy only because it needs nothing but ssh. For an environment where Cloudflare's Quick Tunnel is blocked but outbound ssh on port 443 works (some agent VMs), the core can open a Pinggy tunnel itself through the system `ssh` client. Nothing is downloaded and no Pinggy binary is used. simple-ars offers the options; the agent decides which tunnel fits its environment. Background and limits: [tunnel-setup.md §3](tunnel-setup.md#3-pinggy---pinggy-free-or---pinggy-pro). Prefer a Cloudflare tunnel when one works; choose Pinggy only when ssh is the only way out.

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

- The core reads the token only from `SIMPLE_ARS_PINGGY_TOKEN`: the environment, or a line in `./.env` (the folder simple-ars is started from), read at start like the `SIMPLE_ARS_AI_*` settings. A variable already in the environment wins over `.env`. There is no flag, token file or other setting for it. Once read at start, simple-ars takes `SIMPLE_ARS_PINGGY_TOKEN` out of its own environment (in every tunnel mode), so the programs it starts (the AI CLIs, the PDF browser, ssh and its proxy helper) never inherit it; the token then lives only in memory and in the ssh config file.
- Write `.env` with `0600` permissions (owner only), and never commit it.
- Pass only the token. If the value contains `@pro.pinggy.io` (someone pasted the whole dashboard command), simple-ars keeps the part before the `@` and after the last space. Keywords joined with `+` that would change the tunnel type (`+tcp`, `+tls`, `+tlstcp`, `+udp`) are dropped. Never build an ssh command from user input yourself: simple-ars never runs a command it was given.
- After that, the token must be 1 to 200 printable ASCII characters (`!` to `~`), without `@ " ' \ % $` `` ` ``, and not starting with `-`. Anything else exits with code 2 and `token_invalid`.
- The token is never printed, logged, put in `READY_JSON` or `TUNNEL_JSON`, or put on a command line: it is only in an owner-only ssh config file, passed to ssh with `-F` and deleted when simple-ars stops.

### What the core does with ssh

- Its files are in `<runs-dir>/.pinggy/` (default `runs/.pinggy/`; `--runs-dir` moves it): its own ed25519 key (`pinggy_key`, made once with `ssh-keygen` and kept), its own known-hosts file (`pinggy_known_hosts`, `StrictHostKeyChecking accept-new`) and the ssh config (`ssh_config.<process id>`, one per simple-ars process so that two of them can share a runs folder, rewritten before each ssh start, deleted on stop; at start simple-ars also deletes ones left by processes that are gone, except on Windows). Folder `0700` and files `0600` on macOS and Linux; owner-only with `icacls` on Windows. The user's `~/.ssh` (config, known_hosts, keys, agent) is never used.
- ssh runs as `ssh -F <runs-dir>/.pinggy/ssh_config.<process id> -T -R0:127.0.0.1:<port> <host>` on port 443, with `BatchMode yes` (it never waits for input).
- Before printing `READY_JSON`, the address must pass `GET /healthz` and `POST /api/echo` through Pinggy (up to 30 s). Up to 3 ssh starts; then exit code 2 with a `TUNNEL_JSON` line. All of this takes at most 300 s.
- If ssh exits later, the core starts it again with back-off.
- Tested on macOS, Windows 11 (built-in OpenSSH 9.5) and Linux (Ubuntu, OpenSSH 9.6).

### Proxy

If `https_proxy` or `HTTPS_PROXY` is set in the environment, ssh connects through it with HTTP CONNECT, using a small helper that ships with simple-ars (`sshproxy.py`, standard-library Python, run with the same Python as simple-ars). It works the same on macOS, Windows and Linux. `http://` and `https://` proxy addresses work; a `user:password@` in the address is sent as Basic auth and never printed. A host matched by `NO_PROXY` / `no_proxy` is reached directly. With no proxy set, ssh connects directly. The proxy variables are read from the environment only, not from `.env`. The proxy must allow CONNECT to `a.pinggy.io:443` (Free) or `pro.pinggy.io:443` (Pro).

The link checks (the core's check before `READY_JSON` and its later checks, and the console's check before a class starts) also go through the proxy. Pinggy Free gives a plain-http address on a random high port (`http://<name>.run.pinggy-free.link:<port>`); for such an address, the check first asks the proxy the usual way (an absolute-form `GET http://…`, which a proxy that forwards plain HTTP answers), and when that gets no answer it tries the same `GET /healthz` and `POST /api/echo` again through a CONNECT tunnel to the address's host and port via `https_proxy` (same `NO_PROXY` rules, every step with a timeout). https addresses always use CONNECT. So the egress proxy must allow CONNECT to Pinggy's port 443 for ssh and, for Free, CONNECT to the tunnel's high port (or forward plain HTTP); otherwise the check fails (`gate_failed_none` in the console) although phones on the internet would reach the address.

### TUNNEL_JSON

Tunnel problems are printed on stdout as one machine-readable line each, in addition to the human message on stderr:

```
TUNNEL_JSON {"code": "connection_blocked", "tunnel": "pinggy", "message": "Could not connect to Pinggy with ssh on port 443 through the proxy. …"}
```

- `tunnel` is `pinggy` (Free), `pinggy-pro`, `quick` or `named`.
- `message` is English and may change; translate by `code`. It never contains the token or the Pinggy account name.
- A code that comes before `READY_JSON` ends the start: simple-ars exits with code 2. A code after `READY_JSON` means the server keeps running and the tunnel is retrying. The code `ok` (see the table) says the tunnel works again.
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
| `ok` | `pinggy`, `pinggy-pro` | The tunnel works again after one of the codes above was printed (for example a Pro reconnect on the same address after `connection_blocked`, which prints no `READY_JSON`) | no | Clear the problem you show. Not a problem code: it is printed only after one. |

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

- **Presenter key.** The presenter page is `/present?key=<key>`, printed in the terminal on the `Presenter:` and `Presenter Remote:` lines. Treat the key as a secret. By default it is random on every run. To fix it, set `SIMPLE_ARS_PRESENTER_KEY` (also read from `./.env`) or pass `--presenter-key KEY` (the flag wins): 4 to 200 printable ASCII characters (code points 33 to 126: no spaces, no control or non-ASCII characters), otherwise exit code 2 and nothing starts; the printed addresses carry it URL-encoded and `READY_JSON` keeps its shape. `GET /present` without a key serves a page with only a key box (it takes the key or the whole presenter link); in a frame, a page opened with a refused key also sends `{type: "simple-ars:key-refused"}` to the page around it with `postMessage`, never the key; the `/present/qr`, `/present/page-pic/…` and `/api/presenter/*` routes still answer 403 without the key. 8 wrong keys from one visitor (`CF-Connecting-IP` when the request comes from the computer itself, else the client address) or 40 in all within 10 minutes make key checks answer `429` with `Retry-After: 60` for a minute; a right key does not clear the count. With a public address the next line is `Presenter Remote QR: http://localhost:<port>/present/qr?key=<key>` (printed again after a Quick Tunnel restart): a page with a large QR code of the current `Presenter Remote` link, for scanning with a phone. It needs the same key (403 without it) and is also served at the public address: take the `Presenter Remote` link and change `/present` to `/present/qr`. Hold this line back like the other key lines until the links are published, and never show the page on the projector. Without a public address the page says so instead of showing a code. The self-test endpoints never need it.
- **Audience link.** The `Audience:` line in the terminal is the link to show or turn into a QR code (`<base>/join?code=<session code>`). simple-ars also serves that QR code itself at `/qr/home.svg`.
- **Ready line.** `simple-ars <version> (<date>) ready` is printed once the server is up and, with the Quick Tunnel, after the tunnel passed its test. The addresses follow on the next lines.
- **Check a question file without starting anything.** `uv run simple-ars --check FILE` prints an `OK:` line (plus warnings) and exits 0, or prints errors and exits 2.
- **Scripts that must not wait for a keypress.** simple-ars asks nothing at start: every start is a new run in a new folder. `--no-browser` stops it from opening the presenter page.
- **Opening a question (`goto`).** `/present?q=<question id>` opens that question: the page sends the presenter action `POST /api/presenter/action` with `{"action": "goto", "question": "<id>"}` (no `session_id`; the key as for every presenter action) once it has the key and is on screen, then removes `q` from the address. Inside a frame it sends it when the frame is shown (at least half of it visible in the top page for 0.3 s), not when it is merely loaded, and again each time the frame comes back on screen; a frame off screen does not poll. A key typed in one frame is used at once by the other frames on the page. The same question changes nothing in any state; another question while voting is open stops the vote first (`voting_stopped` with `by: presenter`), then moves, as Next does; while a quick-fire question is still being read it just moves. `/present?q=title` (`"question": "title"`) goes to the title page the same way: nothing happens when the run is already there; from a question it stops an open vote first, keeps the round, and arrives at the title page as Previous from the first question does. `title` is reserved: a question file with `id: title` is refused. An id that is not in the file answers `404 {"error": "unknown_question"}`. This is how slides that show the presenter screen in a frame (simple-ars embed) pick the question. The id can be any item's: a question, a scoreboard or an info page.
- **A slide of its own (`nav=off`, core 2.3.0).** `/present?q=<id>&nav=off` shows the presenter screen without the Previous and Next buttons, and their keys (→, ←, Page Up, Page Down) do nothing on it. Any other value, or no `nav`, shows them. It is the page's own setting: `goto`, the presenter actions and other presenter screens are unchanged, and it stays on the address after `q` is removed. An older core ignores it.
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

simple-ars-console (in `console/` of the repository) is the program teachers use instead of a terminal. An AI agent can run it in its own VM, keep the console's own page hidden, and show teachers its own screens. The agent configures the console with two files written before the first start, then works through the console's local HTTP API. This section is the contract for that: the files, the settings that matter in an agent's VM, the tunnel status codes and the API subset that stays stable. simple-ars offers the options; each agent chooses its own setup.

Everything here applies to the console releases after 1.7.0 with the core releases after 2.1.0 (the ones that add Pinggy and agent mode). The state's `api_version` is `1`.

### Installing and starting

```bash
git clone https://github.com/samsonchen/simple-ars
pip install -e ./simple-ars ./simple-ars/console
simple-ars-console --data-dir /home/agent/ars-data --port 8300 --no-browser --agent-mode
```

- `--data-dir DIR`: the console's data folder (default: `~/.local/share/simple-ars-console` on Linux). It holds `settings.json`, `.env`, `console.log`, and the folders `sets/` (question sets), `runs/` (one folder per class), `backups/`, `logs/` and `bin/`; missing folders are made at start.
- `--port N`: the console's own port (default 8300). It listens on `127.0.0.1` only. The class (the engine) uses other ports, see `engine_port` and `public_port` below.
- `--no-browser`: don't open the console's page.
- `--agent-mode` and `--allowed-tunnels LIST`: see below.
- If a console already answers on the port, the command prints its address and exits 0. A port used by another program: exit code 2.
- Stop the console as the core is stopped (SIGINT or SIGTERM; on Windows CTRL_BREAK_EVENT, see "Stopping" above). A running class is stopped cleanly first (the results are saved) but no report is made: after the next start `recovery.kind` is `report_pending`. Make the report with `simple-ars-report <run_dir>`, or from the console's page.
- Install the core with `-e` (editable), as above. With a plain `pip install ./simple-ars`, the console finds neither the sample sets (`POST /api/samples/add` answers `no_samples`) nor the question rules the AI proposal needs (every proposal ends in `state: "error"`), because both are read from the clone.
- The console's PowerPoint section is not offered on Linux. `SIMPLE_ARS_CONSOLE_NO_UPDATE_CHECK=1` turns the console's update check off in any mode.

### Agent mode

An agent's VM may block network calls or ask for approval for each one (a permission card), and may block some tunnels, such as the Cloudflare Quick Tunnel. Agent mode makes the console start without network calls of its own.

Turn it on with any of these (a flag or environment value counts for that start and wins over the file):

- `--agent-mode`
- the environment variable `SIMPLE_ARS_CONSOLE_AGENT_MODE=1`
- `"agent_mode": true` in `settings.json`

In agent mode:

- Nothing is downloaded at start unless `allow_cloudflared_download` is `true` (below).
- The console's update check (GitHub) is off, whatever `update_check` says.
- The engine always gets `--no-update-check`, in every mode, so a class start makes no update check either. If you start the core directly, set `SIMPLE_ARS_NO_UPDATE_CHECK=1` yourself (see "New version notice").
- The default tunnel does not change (it is still `quick`). Seed the tunnel you want in `settings.json`.
- Only the AI you seed is checked. At start (and after `POST /api/ai/check`) the console sends a one-line test prompt to see which AI works; with a CLI such as Claude Code that is a call to its service (a network call, not a download). In agent mode with `"ai"` seeded, only that AI is checked, and `"ai": "none"` checks none and calls no AI service. Without `"ai"` (and outside agent mode) every AI the console finds is checked: the Claude Code, Antigravity and Codex CLIs when installed, and the API when `.env` has a key.

Agent mode and the allow-list can't be changed through the API: `POST /api/settings` with `agent_mode` or `allowed_tunnels` answers `400 bad_request`.

### Downloading cloudflared: `allow_cloudflared_download`

The Cloudflare tunnels (`quick`, `named`) need the `cloudflared` program. The console looks for it on `PATH`, then in `<data-dir>/bin/`. Outside agent mode, the console downloads it into `<data-dir>/bin/` at start when a Cloudflare tunnel is chosen and it is missing.

- Set it in `settings.json` (`true`, `false` or `null`) or with `POST /api/settings`.
- Default `null`: yes outside agent mode, no in agent mode. The state shows the result as `cloudflared.download_allowed`.
- It is read at start: changing it later does not start a download.
- A class start with `quick` or `named` and no cloudflared is refused with `409 cloudflared_missing`, and the state's `tunnel_status.code` is `cloudflared_missing`. Fix it by installing cloudflared yourself (on `PATH`, or as `<data-dir>/bin/cloudflared`), or by setting `allow_cloudflared_download: true` and starting the console again.
- Choosing `pinggy` or `pinggy-pro` never downloads anything.

### The tunnel allow-list: `allowed_tunnels`

An agent can limit the tunnels the console accepts, for example to the ones that work in its VM.

- Set it with `--allowed-tunnels pinggy,pinggy-pro`, `SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS=pinggy,pinggy-pro`, or `"allowed_tunnels": ["pinggy", "pinggy-pro"]` in `settings.json`. A flag or environment value wins over the file.
- Default `null` (or not set): every tunnel is allowed. simple-ars sets no list of its own.
- Names: `quick`, `named`, `pinggy`, `pinggy-pro`, `public_url`, `none`. Unknown names are dropped with a log line; a list with no known name counts as not set.
- `POST /api/settings` with a tunnel outside the list answers `400 tunnel_not_allowed`, with `allowed` (the list) in the answer. Nothing is saved.
- A seeded `settings.json` whose `tunnel` is outside the list: the first allowed tunnel (in the order of the names above) is used, a log line says so, and `warnings` in the state has `tunnel_not_allowed` until a tunnel is chosen through `POST /api/settings`. The file itself is not changed.
- The console's own Settings menu shows only the allowed tunnels.

### Pinggy for agents

The core runs the Pinggy tunnel through the system `ssh`; see "Pinggy tunnels" above for Free and Pro, the token rule, the proxy, the persistent Pro address and the Free 60-minute sessions. In the console:

- `"tunnel": "pinggy"` is Pinggy Free, `"tunnel": "pinggy-pro"` is Pinggy Pro.
- The Pro token is `SIMPLE_ARS_PINGGY_TOKEN` in `<data-dir>/.env` (owner-only, `0600`), or a real environment variable set when the console starts (it wins over `.env`). You can also send it with `POST /api/settings` as `pinggy_token`. Only the token is kept: a pasted dashboard command is cut down to the token as the core does, and anything that fails the check answers `400 token_invalid`. The token is never returned; the state says only `pinggy_token_set`.
- The console passes the token to the engine in its environment, never on a command line.
- The proxy variables (`https_proxy`, `HTTPS_PROXY`, `NO_PROXY`) must be in the console's environment; the engine inherits them.
- How a teacher gets the token: [user manual, Pinggy Pro](user-manual.md#pinggy-pro).

### Seeding `settings.json` and `.env`

Write both files in `--data-dir` before the first start. The console never replaces a file that exists with defaults. Both files can also be changed while the console is stopped. A running console reads `settings.json` only at start (change settings through the API then), and reads `.env` each time it needs a value.

**`<data-dir>/settings.json`** holds no secret. Every field is optional:

| Field | Type | Default | Meaning |
|---|---|---|---|
| `ui_language` | `"en"`, `"zh-TW"` or `null` | `null` | The console's language, and the language of the tunnel and warning messages in the state (`null`: English messages, and the console's page asks). |
| `ai` | `"claude"`, `"antigravity"`, `"codex"`, `"openai"`, `"anthropic"`, `"none"` or `null` | `null` | The AI for grouping answers, the report and AI proposals. `null`: the first one that works, in that order. `openai` and `anthropic` use the `SIMPLE_ARS_AI_*` keys in `.env`. |
| `tunnel` | `"quick"`, `"named"`, `"pinggy"`, `"pinggy-pro"`, `"public_url"`, `"none"` | `"quick"` | How the audience joins: Cloudflare Quick Tunnel, Cloudflare named tunnel, Pinggy Free, Pinggy Pro, your own public address, same network only. |
| `public_url` | string | `""` | With `public_url`: the address that reaches the engine (your own proxy or tunnel). |
| `tunnel_config` | string | `""` | With `named`: the full path of the cloudflared config file (`.yml`). Its first `ingress` rule with a `hostname` gives the address, and its `service: http://127.0.0.1:<port>` gives the engine's port (1024 to 65535). This field can't be set through the API. |
| `public_port` | integer 1024–65535 | `8000` | With `public_url`: the engine's port, which your proxy or tunnel forwards to. |
| `engine_port` | integer 1024–65535 | `8000` | With `quick`, `pinggy`, `pinggy-pro` and `none`: the engine's port. The same port for every class. |
| `update_check` | boolean | `true` | The console's own update check. Always off in agent mode. |
| `sets_dir` | string | `""` | The question sets folder, as a full path. `""` (or a path that is not absolute): `<data-dir>/sets`. |
| `open_folder` | string | `""` | The folder open in the console's page. Leave it out. |
| `agent_mode` | boolean | `false` | Agent mode (above). |
| `allow_cloudflared_download` | boolean or `null` | `null` | Above. |
| `allowed_tunnels` | list of tunnel names, or `null` | `null` | Above. |

- A missing field takes its default.
- A field with a wrong value (a wrong type, a port out of range, a name it doesn't take) takes its default; a wrong `tunnel` or `allowed_tunnels` also gets a line in `console.log`. A file that is not a JSON object, or can't be read, means all defaults, with a log line; it is not replaced.
- An unknown field is kept in the file and not used, with one log line at start.
- An old `presenter_key` field is moved into `.env` at the first start and removed from `settings.json` (an existing key in `.env` wins). Don't write it: put the key in `.env`.

**`<data-dir>/.env`** holds the secrets and the AI settings, one `KEY=value` per line (blank lines, `#` comments, `export ` and quotes are fine). Values have no line breaks or other control characters. A value that starts and ends with the same quote character, contains ` #` or has spaces at either end must be in quotes (the other kind for a value that is in quotes itself), as the console writes it; one pair of outer quotes is always taken off. Write it with owner-only permissions (`chmod 600`). All keys are optional; an empty value counts as not set.

| Key | Meaning |
|---|---|
| `SIMPLE_ARS_AI_BASE_URL` | With `ai: openai`: the API's address (for example `http://localhost:11434/v1`). With `anthropic`: leave it empty unless you use a gateway. |
| `SIMPLE_ARS_AI_API_KEY` | The API key, if the server needs one. |
| `SIMPLE_ARS_AI_MODEL` | The model for grouping answers and checking names. Required with `openai`. |
| `SIMPLE_ARS_AI_SORT_MODEL` | A model for `sort_answers` and the report summary (empty: `SIMPLE_ARS_AI_MODEL`). |
| `SIMPLE_ARS_AI_TIMEOUT` | Seconds one AI call may take, at least (default 60). |
| `SIMPLE_ARS_AI_REASONING_EFFORT` | `openai` only: `low`, `medium` or `high`. |
| `SIMPLE_ARS_PINGGY_TOKEN` | The Pinggy Pro access token. |
| `SIMPLE_ARS_PRESENTER_KEY` | A fixed presenter key: 4 to 200 printable ASCII characters, no spaces. Not set: a new random key for each class. |

- The AI keys are the core's own (see `.env.example` in the repository). The engine runs with the data folder as its working folder, so the core reads this same file as its `./.env`.
- For `SIMPLE_ARS_PINGGY_TOKEN` and `SIMPLE_ARS_PRESENTER_KEY`, a real environment variable set when the console starts wins over `.env`.
- A Pinggy token in `settings.json` (as `pinggy_token` or `SIMPLE_ARS_PINGGY_TOKEN`) is not a setting: at start the console checks it, moves a good one into `.env` (unless `.env` has one already) and removes the field from `settings.json` in every case. Put it in `.env`.
- When the console changes a key (through the API or its Settings page), it rewrites only that key's line. A value with a line break or another control character is refused (`400 bad_request`) and nothing is written. Every other line, comments and keys it doesn't know included, stays as it was. The file is written owner-only (`0600`).
- On macOS and Linux, a `.env` that its group or others can read gives a log line and the warning `env_readable` in the state, until the permissions are fixed.
- Secrets are never written to `settings.json`, the console's logs or the support zip, and never returned by the API, with one exception: the state's `settings.presenter_key` and the answer of `POST /api/settings` carry the presenter key (the console's page shows it), and `class.presenter_url` carries it in the address. Treat the state as a secret.

**Example 1: an agent that uses only Pinggy.** Chinese interface, agent mode, Pinggy Pro, no update check.

`/home/agent/ars-data/settings.json`:

```json
{
  "ui_language": "zh-TW",
  "agent_mode": true,
  "tunnel": "pinggy-pro",
  "allowed_tunnels": ["pinggy", "pinggy-pro"],
  "update_check": false
}
```

`/home/agent/ars-data/.env` (mode `0600`):

```
SIMPLE_ARS_PINGGY_TOKEN=<your-token>
SIMPLE_ARS_AI_BASE_URL=<your-openai-compatible-address>
SIMPLE_ARS_AI_API_KEY=<your-api-key>
SIMPLE_ARS_AI_MODEL=<your-model>
```

Add `"ai": "openai"` to `settings.json` when that API is the only AI in the VM. This allow-list refuses a Cloudflare named tunnel or a `public_url` that a teacher wants to add later. Think about which tunnels your agent may need before you copy it; Muse's own seed, for example, also allows `named` and `public_url`.

**Example 2: an agent that uses a Cloudflare named tunnel.** cloudflared is installed in the VM (or `allow_cloudflared_download` is `true`), and the tunnel's credentials and config file are already in place.

`/home/agent/ars-data/settings.json`:

```json
{
  "ui_language": "en",
  "agent_mode": true,
  "tunnel": "named",
  "tunnel_config": "/home/agent/.cloudflared/<your-tunnel>.yml",
  "allowed_tunnels": ["named", "public_url"],
  "allow_cloudflared_download": false,
  "update_check": false
}
```

`/home/agent/ars-data/.env` (mode `0600`):

```
SIMPLE_ARS_PRESENTER_KEY=<your-presenter-key>
SIMPLE_ARS_AI_API_KEY=<your-api-key>
```

With `SIMPLE_ARS_AI_API_KEY` alone, `"ai": "anthropic"` uses the Anthropic API with its default models.

### `api_version`

`GET /api/state` has `api_version`, an integer, now `1`. It goes up only when a documented request or answer below changes in a way that breaks an agent: a field removed or renamed, a field's meaning changed, or a request field that becomes required. New fields, new endpoints, new error codes and new tunnel codes don't raise it. Check it at start and stop with a clear message ("the console API changed, the agent needs an update") when it is not the value you were built for. Ignore fields you don't know.

### Tunnel status and warnings

The state has `tunnel_status`: `null`, or `{"code": "<code>", "message": "<text>"}` with the message in the console's language (`ui_language`). It is the last tunnel problem of the current class (the core's `TUNNEL_JSON` codes, and the console's own check of the public link), or the reason the console refused the last class start. It goes back to `null` when the class runs with a working address, when the core prints `ok` (the tunnel works again), and at the next class start. `class.tunnel_status` is the same object while a class has one.

| Code | When | Class | What an agent should do |
|---|---|---|---|
| `token_missing` | Pinggy Pro chosen and no token | refused at start (409) | Ask the teacher for the token, send it with `POST /api/settings` (`pinggy_token`), start again. |
| `token_invalid` | Pinggy did not accept the token (also `POST /api/settings` answers it for a value that fails the check) | ends | Ask the teacher to copy the token again from the Pinggy dashboard. Don't retry the same value. |
| `connection_blocked` | ssh could not reach Pinggy on port 443 | at start: tried again, up to 3 times; later: keeps running and retries | Check the VM's network permission for outbound ssh on port 443 (and the proxy). A permission waiting for approval looks like this. |
| `gate_failed_none` | The public address did not answer | at start: tried again, up to 3 times; after an address change: keeps running | Retry later, or choose another tunnel. |
| `gate_failed_no_post` | GET works through the address but POST bodies don't come back | as above | Something between the tunnel and the engine blocks POST: choose another tunnel or network. |
| `session_expired` | A Pinggy Free session ended after 60 minutes | keeps running, reconnects | Nothing to fix. Wait for `url_generation` to change, then republish the links. |
| `ssh_missing` | No `ssh` or `ssh-keygen` | ends | Install the OpenSSH client, or choose another tunnel. |
| `cloudflared_missing` | Cloudflare tunnel chosen, no cloudflared, download not allowed | refused at start (409) | Install cloudflared, or allow the download and start the console again. |
| `tunnel_not_allowed` | The chosen tunnel is outside `allowed_tunnels` | refused at start (409) | Choose an allowed tunnel. |

A refused start answers the code as the HTTP error (`409`, `"reason": "tunnel"`) and also shows it in `tunnel_status`. Codes that end a class at start (`token_missing`, `token_invalid`, `ssh_missing`, `cloudflared_missing`) are not tried again. Ignore codes you don't know, and show their `message`.

`warnings` is a list of `{"code", "message"}` about the setup, shown until fixed:

| Code | Meaning | What to do |
|---|---|---|
| `tunnel_not_allowed` | The seeded `tunnel` is outside the allow-list; the first allowed tunnel is used | Set a tunnel with `POST /api/settings`, or fix the file. |
| `env_readable` | `.env` can be read by others (macOS, Linux) | `chmod 600 <data-dir>/.env` |

### The local API

Base address: `http://127.0.0.1:<port>` (the console's `--port`). Every request must pass these checks, or it is answered `403 {"error": "forbidden"}`:

- **Host check.** The `Host` header must be `127.0.0.1:<port>` or `localhost:<port>`, with the port. Requests through a proxy that changes `Host` are refused.
- **Requests that change something** (every method except GET and HEAD) need the header `X-Console: 1` and `Content-Type: application/json`, and a JSON body, `{}` when there is nothing to send. Unknown body fields answer `400 bad_request`. Bodies over 120 MB answer `413 too_large`.
- No cookies are set or needed, no CORS headers are sent (a page from another site can't read the answers), and there are no WebSockets.

Errors are JSON: `{"error": "<code>", "detail": "<English text>", …}`, sometimes with more fields (`reason`, `vars`, `allowed`). Use `error`; the `detail` text may change. An unknown path answers `404 not_found`, a request that doesn't fit the shape `400 bad_request`, an unexpected fault `500 internal`. Ignore fields and codes you don't know.

The endpoints below are the stable subset. The console has other endpoints for its own page; they may change in any release.

#### `GET /api/healthz`

`{"ok": true, "app": "simple-ars-console", "version": "<console>", "core_version": "<core>", "core_ok": true}`. `core_ok` is `false` when the installed core is older than the console needs.

#### `GET /api/state`

Everything an agent polls (every few seconds is fine). Fields in the contract:

| Field | Content |
|---|---|
| `api_version` | Above. |
| `versions` | `{"version", "core_version", "core_ok", "commit"}`: the console and core versions, and the short git commit when run from a clone (else `null`). |
| `settings` | The fields of `settings.json` (table above) plus `presenter_key` (from `.env` or the environment; `""` when not set). |
| `agent_mode`, `allowed_tunnels` | What counts for this start (flags and environment included). |
| `pinggy_token_set`, `presenter_key_set` | Booleans. The token is never in the state. |
| `cloudflared` | `{"found", "download_allowed", "state", "error"}`. `state`: `idle`, `downloading`, `done` or `error`. |
| `ai` | `{"state", "chosen", "available", "picked", "wanted"}`. `state` is `checking` while the console tests the AIs (a few seconds after start), then `done`. `picked` is the AI used for the next class and proposal (`"none"` when none works). |
| `sets` | The question sets: a list of `{"stem", "title", "name", "folder", "locked"}`. `stem` is the set's id (`<folder>/<name>`, or `<name>` at the top), used by every request that names a set. `locked`: a running class uses it. |
| `class` | The class (below). |
| `public_url` | The audience's public address while a class runs with one, else `null`. |
| `url_generation` | A counter, raised each time the public address really changes (a new class on another address, a Free session that reconnected, a Quick Tunnel restart). |
| `tunnel_status`, `warnings` | Above. |
| `proposal` | The AI proposal (below). |
| `recovery` | `null`, or `{"kind", "set", "run_dir"}` after a console restart that found a class from before. `kind`: `live` (its engine still runs), `report_pending` (stopped, no report yet) or `lost` (ended without writing its results; the votes are in `run_dir`). |
| `report`, `update`, `ai_env` | For the console's page: the background report job, a newer console version (`null` in agent mode), and the AI settings without the key (`key_set` says whether one is set). |

Republish the audience and presenter links when `url_generation` or `public_url` changes. The counter starts at 0 each time the console starts, so after a console restart compare `public_url` too.

`class`:

| Field | Content |
|---|---|
| `state` | `idle`, `starting`, `checking` (the console tests the public link through the tunnel), `running`, `stopping`, `finished` or `error`. |
| `set`, `tunnel`, `ai`, `started_at` | The set id, the tunnel, the AI and the start time (ISO) of this class. |
| `attempt`, `progress` | The start attempt (up to 3), and the core's start stage (`{"stage", "attempt", "attempts"}`, Quick Tunnel only) or `null`. |
| `audience_url` | The link the audience opens (turn it into a QR code). `null` until `running`. |
| `presenter_url` | The local presenter page, with the key. |
| `presenter_remote_url`, `presenter_remote_qr_url` | As in `READY_JSON`. |
| `public_url` | As above. |
| `gate` | The last link check: `ok`, `none`, `no_post` or `null`. |
| `error` | Why the class ended or could not start (English text), else `null`. |
| `tunnel_status` | Above. |
| `results` | `{"run_dir", "report", "zip", "report_error"}` (below). |

#### `POST /api/settings`

Change settings. Send only the fields to change; every field is optional.

```json
{"ui_language": "zh-TW", "ai": "openai", "tunnel": "pinggy-pro", "pinggy_token": "<your-token>",
 "public_url": "", "public_port": 8000, "engine_port": 8000, "update_check": false,
 "presenter_key": "", "allow_cloudflared_download": true}
```

- `ui_language`, `ai`: a value from the table, or `null` (the page asks for the language; the AI is chosen by itself).
- `tunnel`: a tunnel name (not `null`). `public_url`: up to 500 characters. `public_port`, `engine_port`: 1024 to 65535. `update_check`: `true` or `false`. `allow_cloudflared_download`: `true`, `false` or `null`.
- `pinggy_token`: write-only, kept in `.env`; `""` removes it.
- `presenter_key`: kept in `.env`; `""` removes it (a random key each class).
- Answer: the settings as in `state.settings`, plus `pinggy_token_set` and `presenter_key_set`.
- Errors: `400 bad_request` (a value out of range, an unknown field such as `agent_mode`), `400 bad_key` (the presenter key breaks the rule; `reason` is `no_spaces`, `characters` or `length`), `400 token_invalid`, `400 tunnel_not_allowed`. Nothing is saved when one is answered.
- Tunnel, port and AI changes take effect at the next class start.

#### `POST /api/settings/ai-env`

Write the `SIMPLE_ARS_AI_*` keys in `.env`: any of `{"base_url", "api_key", "model", "sort_model", "timeout", "reasoning_effort"}` (strings; `""` removes the key). Answer `{"ok": true, "key_set": <bool>}`. The console tests the AIs at start and after `POST /api/ai/check`, so send that after changing the AI settings.

#### `POST /api/ai/check`

`{}`: test the AIs again (after a change in `.env` or of `ai`). Answer `{"ok": true}`; `state.ai.state` is `checking` until it is `done`.

#### Question sets

- **List:** `state.sets` (above).
- **`POST /api/sets/create`** `{"title": "<title>", "language": "en" | "zh-TW" | "bilingual", "folder": "<folder>"}` (`language` default `bilingual`, `folder` default the top). Answer `{"stem": "<set id>"}`.
- **`POST /api/import`** `{"filename": "<name>.yaml" | "<name>.yml" | "<name>.zip", "data": "<base64 of the file>", "folder": "<folder>"}` (`folder` optional). A zip holds the question file and the pictures and logos it uses, at the paths written in the file. Answer `{"stem": "<set id>", "check": {"ok", "errors", "warnings", "pictures"}, "had_comments": <bool>}`. The set keeps the file's name (`-2`, `-3` when taken). A file with errors is still imported; `check.ok` is then `false` and a class start answers `set_has_errors`. Errors: `400 import_refused` (not YAML or zip, unsafe zip, too large; nothing written), `400 bad_request` (not base64), `404 not_found` (no such folder), `409 sets_dir_missing`, `409 sets_dir_busy`.
- **`GET /api/export?stem=<set id>`** Answer: the file itself, with `Content-Disposition: attachment; filename=…`. A set without picture or logo files comes as its `.yaml` (`application/x-yaml`); otherwise as a `.zip` (`application/zip`) of the file and exactly the files it uses, which `POST /api/import` takes back. Error: `404 set_not_found`.

#### `POST /api/samples/add`

`{"language": "en" | "zh-TW"}`: copy simple-ars's sample sets of that language into a folder at the top (`Samples` or `範例題組`). Answer `{"added": [<set ids>], "skipped": [<file names already there>], "failed": [<file names>], "folder": "<folder>"}`. Error: `409 no_samples` when the core's `questions/` folder is not found (see "Installing and starting").

#### AI proposal

The console asks the AI chosen in `state.ai.picked` to write a question set from a request, checks it, and keeps it until the agent accepts or discards it. One proposal at a time.

- **`POST /api/ai/propose`** `{"mode": "create" | "modify", "prompt": "<request>", "target": "<set id>", "attachments": [{"name": "<file name>", "mime": "<type>", "data": "<base64>"}]}`. `target` is needed with `modify` (the set to change). Answer `{"ok": true}`; the work runs in the background.
- Poll `state.proposal`: `{"state", "round", "mode", "target", "summary", "set", "check", "error"}`. `state` is `idle`, `working`, `ready` or `error`. When `ready`: `summary` (the AI's short description), `set` (the question file as JSON) and `check` (`{"ok": true, "errors": [], "warnings": [...]}`; a proposal that fails the check after the AI's retries ends in `error`). `error`: the text when it failed.
- **`POST /api/ai/revise`** `{"prompt": "<what to change>", "attachments": [...]}`: another round on the ready proposal. If it fails, the earlier proposal stays `ready` and `error` says why.
- **`POST /api/ai/accept`** `{"folder": "<folder>"}` (optional): save it. `create` makes a new set in that folder, named after its title; `modify` saves over the target (a backup is kept). Answer `{"stem": "<set id>"}`.
- **`POST /api/ai/discard`** `{}`: drop it. Answer `{"ok": true}` (`409 busy` while `working`).
- **Attachments** (optional): PDF files and pictures (PNG, JPEG, WebP, GIF, BMP, TIFF, HEIF), at most 4 per request and 20 MB each, at most 20 pages per PDF and 30 pages in all. The AI reads them as page pictures and may cut figures from them into the set. They work when the AI is `claude` (Claude Code) or `openai` with a model that reads pictures (a vision model; with a model that can't, the AI service may answer with an error, and the proposal ends in `error`). With `anthropic`, `antigravity` or `codex` a request with attachments answers `409 attachments_need_claude`; the same request without attachments works.
- Errors (409 unless shown): `ai_checking` (the console is still testing the AIs), `no_ai`, `busy` (a proposal is being written), `attachments_need_claude`, `bad_attachment` (unreadable, too many, too large), `needs_pdf` (an attachment that is neither PDF nor picture), `too_many_pages`, `proposal_error` (for example a wrong `mode`), `no_proposal` (revise or accept with nothing ready), `set_locked` (accept over a set a running class uses), `413 too_large`, `404 set_not_found` (modify target).

#### Class start and stop

- **`POST /api/class/start`** `{"stem": "<set id>"}`. Answer `{"ok": true}`; the engine starts in the background with the current settings. Poll `state.class.state`: `starting` → `checking` → `running` (then the links are filled), or `error` (`class.error`, `tunnel_status`). A Pinggy or Quick Tunnel start can take a minute or more.
- Errors: `404 set_not_found`; 409: `ai_checking` (try again in a few seconds), `class_running`, `set_has_errors`, `set_unreadable`, `port_busy` (the engine's port is used), `no_public_url`, `no_tunnel_config`, `tunnel_config_bad`, `sets_dir_busy`, and the tunnel codes `tunnel_not_allowed`, `cloudflared_missing`, `token_missing`.
- **`POST /api/class/stop`** `{}`. Answer `{"ok": true}` (`409 no_class` when no class is starting or running). The engine stops as with Ctrl-C (the results are saved), then the console makes the PDF report (with the class's AI) and a zip of the CSV files. `class.state` is `stopping` during all of that, which can take minutes with an AI summary, then `finished`.

#### Where the report and the results are

When `class.state` is `finished`, `class.results` has:

- `run_dir`: the class's run folder, `<data-dir>/runs/<YYYYMMDD-HHMMSS>/` (see "Run folders and the report tool" above for its files).
- `report`: the full path of the report, `ars_report_<run>.pdf` in the run folder (`.html` when no Chromium-family browser is found), or `null`.
- `zip`: the full path of `results_<run>.zip` in the run folder (the CSV files), or `null` when nothing was answered.
- `report_error`: why the report was not made, else `null`.

A class that got no answers has `run_dir` and no report or zip. `GET /api/runs` lists every class in `<data-dir>/runs/`: `{"runs": [...], "busy", "last"}`; each run has the core's `run_summary` fields (`run_dir`, `started_at`, `title`, `answered`, `stopped`, `running`, `report`, …) plus `name` (the folder name) and `status` (`running`, `no_answers`, `did_not_stop`, `report_ready` or `no_report`).

### Hosted mode: the console's own page in your app

An app whose page can reach the console only through its own JSON calls (no HTTP proxy, no frame on the VM's `localhost`) can show **the console's own page** instead of rebuilding its screens (issue #6). Normal use, with the page opened from the console in a browser, is unchanged.

**The bundle.** Copy the console's `static/` folder (`src/simple_ars_console/static/` in the console's install) into your app at each console release, and serve it from any place: the page uses relative paths. `static/version.json` says what you copied: `{"console": "X.Y.Z", "api_version": 1}`. The page has no inline scripts or handlers, no `eval` and no remote addresses; it works under `default-src 'self'; img-src 'self' data:`.

**The host object.** Define it in a plain script that runs before `console.js`, for example `<script src="host.js"></script>` above the `console.js` line in your copy of `index.html`:

```js
window.SIMPLE_ARS_CONSOLE_HOST = {
  // Required. One console API request. method "GET" or "POST"; path "/api/..." with its query string;
  // body a JSON-able object (POST only). Your side calls http://127.0.0.1:<console port><path> in the VM,
  // with "X-Console: 1" and a JSON body on POST, and resolves {status: <HTTP status>, data: <parsed JSON>}.
  // Reject, or resolve {status: 0}, when the console can't be reached.
  request: async (method, path, body) => ({status: 200, data: {}}),
  // Opens an address in a new tab: the public presenter page, the presenter QR page, help pages.
  openUrl: (url) => {},
  // Hands a file to the user: {filename, mime, data} with data in base64. Without it the page offers no downloads.
  saveFile: ({filename, mime, data}) => {},
  pollMs: 3000,                    // optional: the fastest the page asks again (default 3000, at least 1000)
  maxFileBytes: 20 * 1024 * 1024,  // optional: the largest file your saveFile takes (default 20 MB)
  insets: {bottom: 0},             // optional: CSS pixels at the bottom of the page your app draws over (0 to 400)
};
```

The page also works on a phone (360 px wide and up); keep the app's own frame around it, and leave the page's width to the screen. If your app draws its own controls over the bottom of the page (a floating tab bar on a phone), set `insets.bottom` to the height they cover: the selection bar, the page's messages and its last line then stay above them. `bottom` may also be a function returning the number; the page asks it again whenever the window changes size.

With it, every request goes through `request`, links that open a new tab go through `openUrl`, and the page asks for the state every `pollMs` while something is going on (every 5 s otherwise, nothing while the page is hidden).

**What hosted mode changes on the page:**

- Pictures (set editor, AI proposals) come as JSON, once per picture for the visit, as thumbnails at most 480 px; never in the state poll.
- Export, and on Class and Results **Download report** and **Download results (CSV zip)**, go to `saveFile`. A file over `maxFileBytes` answers `413 too_large`, and the page names the limit.
- Hidden, because your app owns the VM's folders, ports, AI and updates: the question sets folder (seed it, see "Seeding" above), the system file dialogs, Open folder, Open logs and the data folder, the PowerPoint section, the presenter port (`engine_port`; the presenter key stays), the update-check switch (the whole "Other" section), and the tunnels "My own address" and "Same Wi-Fi only" (the audience's phones can't reach the VM). The tunnel menu also follows `allowed_tunnels`.
- **About** tells the teacher to ask your app's AI agent for the console's logs when something goes wrong. Your agent calls `POST /api/support/logs` (with `X-Console: 1`): it makes a zip in the data folder, with secrets such as the Pinggy token taken out, and answers `{name, path}`; hand that file to the teacher.
- **AI** is shown read-only: the AI in use, "provided by your app" and whether it works. There are no choices, no Check again and no setup help; when it doesn't work, the page tells the teacher to ask the app.
- **My Cloudflare named tunnel** tells the teacher to ask your app's AI agent in the chat to set it up. Your agent installs the tunnel's files and sets `tunnel_config` (see "Seeding" above). If your app can't do that, leave `named` out of `allowed_tunnels`.
- While `request` can't reach the console (`status: 0`, for example while your app restarts it after its VM was replaced), the page says your app may be restarting it, keeps asking at its usual pace, and goes on by itself when answers come back. A class that was running when the console stopped has ended; its votes are kept, and Results makes its report.
- **Open presenter page** opens the public presenter address (`class.presenter_remote_url`); **Run the class from my phone** opens the QR page at the public address (`presenter_remote_url` with `/present` changed to `/present/qr`; the state's `presenter_remote_qr_url` is the console computer's `localhost` page). Both go to `openUrl`.
- If `api_version` in the state is not the page's, the page shows a notice and doesn't start classes; everything else keeps working. A different console version (`versions.version`) only shows the notice. Copy the bundle again in both cases.
- The Pinggy token is never in an answer (only `pinggy_token_set`). The presenter key is: Settings shows it, and the presenter links carry it.

**The JSON forms** (also usable without the page):

- `GET /api/sets/picture?stem=<set id>&path=<path>&as=json[&max_px=N]` and `GET /api/ai/proposal/picture?path=<path>&as=json[&max_px=N]` → `{"mime", "data"}` (base64). With `max_px` (16 to 4096) a larger picture comes as a smaller still copy (PNG, or JPEG when it has no transparency; an animated GIF shows its first frame).
- `GET /api/export?stem=<set id>&as=json[&max_bytes=N]` → `{"filename", "mime", "data"}`.
- `POST /api/runs/file` `{"name": "<run folder name>", "what": "report" | "zip", "max_bytes": N}` (`max_bytes` optional, default 20 MB) → `{"filename", "mime", "data"}`. `zip` holds the run's CSV files. Errors: `404 no_run`, `404 not_found` (no report yet, or no CSV files yet), `413 too_large` (`"reason": "limit"`, `"vars": {"size": "20 MB"}`).

The browser check `console/tools/hosted_check.py` runs the page this way, with a stand-in app and a strict content policy, and fails on any request the page makes by itself.

## Where this is defined

- Server: `src/simple_ars/app.py` (`api_healthz`, `api_echo`).
- Run folders: `src/simple_ars/storage.py` (copy, lock), `finish.py`, `report.py` (`run_summary`).
- simple-ars's own checks: `src/simple_ars/tunnel.py` (`echo_test` for the Quick Tunnel, `self_test` for the others).
- Tests: `tests/test_api.py` and `tests/test_tunnel.py`.
- New version notice: `src/simple_ars/updatecheck.py`, tests in `tests/test_updatecheck.py`.
- Start information: `ready_info` in `src/simple_ars/__main__.py` (printed as `READY_JSON`), tests in `tests/test_cli.py`.
- Start progress: `progress` in `src/simple_ars/tunnel.py` (printed as `PROGRESS_JSON`), tests in `tests/test_tunnel.py`.
- Pinggy: `src/simple_ars/pinggy.py` (ssh, token, codes), `src/simple_ars/sshproxy.py` (proxy helper), `src/simple_ars/connecthttp.py` (link checks of a plain-http address through CONNECT), `tunnel_json` in `src/simple_ars/tunnel.py` (printed as `TUNNEL_JSON`), tests in `tests/test_pinggy.py`, `tests/test_sshproxy.py` and `tests/test_connecthttp.py`.
- Stopping: `stop_signals` in `src/simple_ars/__main__.py`, tests in `tests/test_cli.py`.
- No AI: `--ai none` in `src/simple_ars/__main__.py` (`engine.ai_off` in `src/simple_ars/state.py`), tests in `tests/test_state.py` and `tests/test_cli.py`.
- The console for agents: `console/src/simple_ars_console/app.py` (routes, `Guard`, `API_VERSION`, `Console.state`), `settings.py` (`settings.json`, `.env`), `__main__.py` (flags), `classrun.py` (class, results, `url_generation`), `tunnelcodes.py` (codes and messages), `aiq.py` (proposals, attachments); tests in `console/tests/test_api_contract.py` (the stable subset above), `test_agent.py` and `test_secrets.py`. Decisions: `console/docs/decisions.md` C20 (secrets only in `.env`) and C21 (agent mode, download opt-in, allow-list, `api_version`).
- Decisions: `docs/decisions.md` Q43 (Quick Tunnel test), Q45 (this contract), Q47 (new version notice), Q49 (Presenter Remote QR), Q50 (start information), Q51 (stopping), Q52 (no AI), Q65 (start progress) and Q69 (Pinggy).
