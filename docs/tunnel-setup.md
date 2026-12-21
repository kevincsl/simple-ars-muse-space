# simple-ars — Tunnel Setup

How phones reach the server on your laptop. simple-ars has no server or domain of its own: phones use a temporary Cloudflare or Pinggy address, a fixed Pinggy Pro address, or an address on your own domain. Pick **one** mode.

| Mode | Command | Account / domain | URL | Use when |
|---|---|---|---|---|
| **Quick Tunnel** (default) | `uv run simple-ars q.yaml` | none | random `*.trycloudflare.com`, new on every start | audiences of up to about 100 people |
| **Your Cloudflare named tunnel** | `uv run simple-ars q.yaml --cloudflare-tunnel-config ~/.cloudflared/my-ars-tunnel.yml` | free Cloudflare account + your own domain | stable, much faster than the Quick Tunnel in our tests | audiences of more than about 100 people, or a short, typeable URL |
| **Your own public URL** | `uv run simple-ars q.yaml --public-url https://vote.example.com` | depends on the tunnel you run | stable | any other tunnel you run yourself |
| **Pinggy Free** | `uv run simple-ars q.yaml --pinggy free` | none | `http://….run.pinggy-free.link:<port>`, new on every start and after 60 minutes | places where Cloudflare can't be used; small groups |
| **Pinggy Pro** | `uv run simple-ars q.yaml --pinggy pro` | a Pinggy Pro plan (access token in `SIMPLE_ARS_PINGGY_TOKEN`) | fixed `https://….a.pinggy.link` | the same, with https and a fixed address |
| **Same Wi-Fi only** | `uv run simple-ars q.yaml --no-tunnel` | none | `http://<laptop LAN IP>:8000` | testing at home |

## 1. Quick Tunnel (default)

The Quick Tunnel is for audiences of up to about 100 people. For more, use your own Cloudflare named tunnel (§2).

### One-time install

```bash
brew install cloudflared                        # macOS
winget install --id Cloudflare.cloudflared -e   # Windows (then open a new terminal)
cloudflared --version                           # check it runs
```

Linux: the install steps are in the [user manual §1](user-manual.md#1-install-once) (one file in `~/.local/bin`; use the `arm64` file if `uname -m` prints `aarch64`). Other downloads: https://developers.cloudflare.com/tunnel/downloads/

No Cloudflare account and no login are needed.

### What the app does

1. Starts `cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8000`.
2. Reads the `https://….trycloudflare.com` URL that cloudflared prints.
3. Tests the tunnel before anyone sees it: waits for cloudflared's "Registered tunnel connection" line (up to 20 s), then sends a random word to `<url>/api/echo` (a POST, like a vote) through Cloudflare and checks that the same word comes back, for up to 90 s. It reaches Cloudflare at the address of `api.trycloudflare.com` and never looks up the new name on the laptop, whose own lookup can take a minute on macOS. A brand-new tunnel usually answers after about 30 s. The terminal shows `Waiting for the tunnel to be ready (try 1 of 5); a new tunnel usually needs about 30 s…`.
4. If the test fails, it stops that cloudflared, waits 3 s and starts a new tunnel: `Tunnel failed its test; starting a new one in 3 s (try 2 of 5)`. At most 5 tunnels in all; a tunnel that never prints an address (for example Cloudflare's 429 "too many requests") counts too and waits 2, 4, 8 s… before the next try. After 5 failures the app stops with `Try again, or use --public-url / --no-tunnel.`: try again later (Cloudflare may be refusing new tunnels from your network for a while), use your phone's hotspot, or use mode 2 or 3 below.
5. Only after a pass does it print the Presenter and Audience addresses, open the presenter screen and put the URL in every QR code. After that first pass the app never tests or replaces the tunnel by itself.
6. If cloudflared dies later, the app restarts it. **The URL changes**: the presenter screen and QR codes update automatically, but phones on the old URL must rescan.

### Known limits (from Cloudflare's docs)

- Meant for testing and demos, with no uptime guarantee.
- At most 200 HTTP requests waiting for a response at the same moment, per tunnel. Requests beyond that are refused (HTTP 429), not queued. Plenty for 100 phones polling every 2s. Open signal sockets (the connections that tell phones at once when voting starts or stops) count toward this limit, so on a Quick Tunnel only the first 100 phones get them; the others check every 2 s as before.
- No Server-Sent Events. simple-ars uses polling, so this does not matter.
- Will not start if `~/.cloudflared/config.yaml` exists. Rename that file while presenting, or use mode 2.

## 2. Your own public URL (optional, later)

simple-ars does not care how the public URL is made. Start any tunnel that forwards `https://<your-host>` to `http://127.0.0.1:8000`, then run:

```bash
uv run simple-ars q.yaml --public-url https://vote.example.com
```

The app starts no tunnel of its own. At startup it checks that `<public-url>/healthz` answers and that a POST (like a vote) comes back unchanged through it; if not, it prints a warning and keeps running.

### Option A: Cloudflare named tunnel (free, needs a domain on Cloudflare DNS)

It was very fast in our tests: much faster than the Quick Tunnel on a laptop, and much faster than Pinggy in Muse, which was very slow (the measurements in §3 agree). In Muse a class still takes longer to start than on a laptop, depending on how busy Muse's cloud is.

The setup below is done once. After that, `--cloudflare-tunnel-config` runs the tunnel for you.

A named tunnel needs the hostname to be in a Cloudflare DNS zone. On the free plan, that means the **whole domain** uses Cloudflare nameservers. Subdomain-only delegation is Enterprise only, and CNAME (partial) setup needs a paid plan.

Any domain works, bought anywhere and with any TLD, once its DNS is on Cloudflare: add it to a free Cloudflare account and switch its nameservers to Cloudflare's. Cloudflare provides the HTTPS certificate. A cheap second domain used only for this leaves your main domain untouched.

Choosing a domain:

- **A domain can be very cheap.** Some TLDs are very cheap for the first year (for example `.site` at Namecheap, at the time of writing); renewal is usually much more expensive. Nothing in simple-ars is tied to the domain, so you can buy another cheap one next year instead of renewing: add it to Cloudflare, route the tunnel to it, and pass the new `--public-url`. Only addresses you printed or put on slides need changing.
- **Prefer a mainstream TLD** (`.com`, `.net`, `.org`, or a country one such as `.tw`). School, company and public Wi-Fi filters sometimes block the cheapest TLDs as a group, and then phones on the venue's Wi-Fi can't join. If you pick an unusual one, test it from a phone on the venue's network.
- **Add it to Cloudflare first**, before building anything on it. Cloudflare accepts almost any domain, but some TLDs may be restricted on the free plan.
- **Keep it renewed, or move before it lapses.** When the domain expires, the address stops working.

For a one-off talk, the Quick Tunnel is simpler. A domain makes sense if you present often or want a short address people can type.

Three different things get a name here. The examples below give each one its own, so you can tell them apart:

| Thing | Example | Where it lives | Rules |
|---|---|---|---|
| The **tunnel** | `my-ars-tunnel` | your Cloudflare account (`cloudflared tunnel list`, or Zero Trust → Networks → Tunnels) | any name; only you see it. Cloudflare also gives it an id, used in the config and in the credentials file name. |
| The **config file** | `~/.cloudflared/my-ars-tunnel.yml` | your computer | any name and folder, **except** `config.yaml` / `config.yml` in `~/.cloudflared` (cloudflared's default file; while it exists, the Quick Tunnel won't start). |
| The **public address** | `vote.example.com` | your DNS on Cloudflare | what phones open; pick one that says nothing about you ([shared-domain.md](shared-domain.md) §2). |

`simple-ars` is only the program. None of the three has to be called that.

Steps, once the domain is on Cloudflare:

```bash
cloudflared tunnel login                              # opens the browser: pick the domain, then Authorize
cloudflared tunnel create my-ars-tunnel               # prints the tunnel id; writes ~/.cloudflared/<tunnel-id>.json
cloudflared tunnel route dns my-ars-tunnel vote.example.com
cat > ~/.cloudflared/my-ars-tunnel.yml <<'EOF'
tunnel: <tunnel-id>
credentials-file: /Users/<you>/.cloudflared/<tunnel-id>.json
ingress:
  - hostname: vote.example.com
    service: http://127.0.0.1:8000
  - service: http_status:404
EOF
```

In the config, replace `<tunnel-id>` (printed by `tunnel create`) and `<you>` with your own values. On Windows the path is `C:\Users\<you>\.cloudflared\<tunnel-id>.json`. If `tunnel login` says a `cert.pem` already exists, you're already logged in: skip that step.

Then, every time you present, one command:

```bash
uv run simple-ars q.yaml --cloudflare-tunnel-config ~/.cloudflared/my-ars-tunnel.yml
```

simple-ars reads the hostname from the config (the first `ingress` rule with a `hostname`), starts `cloudflared` with it, restarts it if it exits, and stops it on Ctrl-C, just like the Quick Tunnel. The address never changes, so a restart never makes the audience rescan. It refuses to start if the config is missing its `tunnel:` line or credentials file, or if the hostname doesn't go to `http://127.0.0.1:<port>`.

**Another computer.** The tunnel lives in your Cloudflare account, so another computer needs no login: install `cloudflared`, copy the tunnel's `<tunnel-id>.json` and your config file (`my-ars-tunnel.yml`) into its `~/.cloudflared/`, and fix the `credentials-file:` path if the user name differs. `cert.pem` is only for creating or changing tunnels; it can stay on the first computer. **Run the tunnel on one computer at a time:** if two run it, Cloudflare splits the phones between them.

**Keep Bot Fight Mode off for this domain.** In a classroom, many phones often reach the internet through one shared address, so to Cloudflare they can look like one very busy visitor. With Bot Fight Mode on (the domain → Security → Bots; the menu name may differ in your dashboard), Cloudflare may show phones a "checking your browser" page or block their votes. It is off by default on a new domain; leave it off, and don't add rate limiting rules to the domain either. The setting is per domain, so on a shared domain ([shared-domain.md](shared-domain.md)) it covers every presenter at once.

**Running the tunnel yourself instead.** If you'd rather keep `cloudflared` running on its own (for example so it survives simple-ars restarts), run it in another terminal and pass the address:

```bash
cloudflared tunnel --config ~/.cloudflared/my-ars-tunnel.yml run
# in another terminal:
uv run simple-ars q.yaml --public-url https://vote.example.com
```

#### Sharing one domain with a group

One domain can serve a whole group (a team, a department, a school): each presenter gets their own address and their own tunnel. How it works, the steps for the domain owner and for presenters, and the risks: [shared-domain.md](shared-domain.md).

### Option B: other tunnels

Anything that gives an HTTPS URL to the laptop works, for example Tailscale Funnel or a paid ngrok plan. Don't use **ngrok free**. It shows a warning page to every phone browser and caps you at 20,000 requests a month, which 100 phones polling every 2s use up in about 7 minutes.

## 3. Pinggy (`--pinggy free` or `--pinggy pro`)

**Use Cloudflare.** The Cloudflare Quick Tunnel (the default) or your own Cloudflare named tunnel is the recommended way for phones to reach simple-ars. simple-ars supports Pinggy for one reason only: it needs nothing but the computer's own `ssh`, so it works where Cloudflare can't be used, for example on a network or in an AI agent's VM that blocks the Quick Tunnel. Use Pinggy only there. With a full class it is much slower than Cloudflare (see "Speed" below), so it fits small groups best. If a Cloudflare tunnel works where you present, use that.

simple-ars runs the computer's own `ssh` client. Nothing is downloaded, and the Pinggy program is not needed. macOS and Linux usually have `ssh`; on Windows 10 and 11 it is the optional feature "OpenSSH Client". Tested on macOS, Windows 11 (built-in OpenSSH 9.5) and Linux (Ubuntu, OpenSSH 9.6).

```bash
uv run simple-ars q.yaml --pinggy free
uv run simple-ars q.yaml --pinggy pro     # needs SIMPLE_ARS_PINGGY_TOKEN, see below
```

### Free and Pro

| | Pinggy Free | Pinggy Pro |
|---|---|---|
| Account | none | a Pinggy Pro plan and its access token |
| Address | `http://<name>.run.pinggy-free.link:<port>`, new on every start | `https://<name>.a.pinggy.link`, the same on every start with the same token |
| Encryption | none: plain `http`, so votes and names travel unencrypted | https |
| Your IP address | part of the address name, so it shows in the QR code and on the projector | not in the address |
| Time limit | 60 minutes per tunnel; then simple-ars reconnects and the address changes | Pinggy's docs give none |
| Pinggy's screening page | never shown (simple-ars uses Pinggy's TCP mode for Free) | never shown |
| Data transfer | unlimited | unlimited |

Pinggy's docs give no limit on requests or connections. Like the Quick Tunnel, Free gives the signal sockets (which tell phones at once when voting starts or stops) to the first 100 phones only; the others check every 2 s.

How to get a Pro access token: [user manual, Pinggy Pro](user-manual.md#pinggy-pro).

**The Pro token** is read only from the environment variable `SIMPLE_ARS_PINGGY_TOKEN`, which can also be a line in `.env` in the folder you run simple-ars from (see `.env.example`):

```
SIMPLE_ARS_PINGGY_TOKEN=<your-token>
```

Keep `.env` readable only by you (`chmod 600 .env` on macOS and Linux). Paste only the token, or the whole command from the Pinggy dashboard: simple-ars keeps only the part before `@pro.pinggy.io`. A token is 1 to 200 letters, digits and keyboard symbols, with no spaces, no `@ " ' \ % $` `` ` `` and no `-` at the start; anything else is refused with `token_invalid`. The token is never printed, logged or put on a command line.

### Speed

Measured on 2026-12-21 with 100 simulated phones, on Linux in Taiwan, with the same scripts for each tunnel:

| Tunnel | 95% of polls answered within | Slowest poll | 100 phones connecting at once |
|---|---|---|---|
| Cloudflare Quick Tunnel | 0.05 s | — | all within 1.25 s |
| Pinggy Free | 1.4 s | 11.6 s; no errors | up to about 12 s (Pinggy takes new connections about 0.12 s apart) |
| Pinggy Pro | 1.9 s | 10.5 s; about 2.5% of polls dropped (phones retry by themselves) | up to about 12 s |

In a 3-minute class simulation on Pinggy Pro, 95% of polls were answered within 2.6 s.

Both Pinggy plans work with 100 phones, but votes and screen changes reach phones later than with Cloudflare, and joining takes longer. Our target for 100 phones (95% of polls within 0.5 s) is met only by Cloudflare. Pro is not faster than Free: it adds https, no screening page and a fixed address. This matches what we saw in Muse, where Pinggy was very slow (§2, Option A).

### What simple-ars does

1. Checks that `ssh` and `ssh-keygen` are there (on Windows also in `C:\Windows\System32\OpenSSH`). If not, it stops with `ssh_missing`.
2. For Pro, reads and checks the token. No token: `token_missing`.
3. Keeps its own files in `.pinggy/` in the runs folder (`runs/.pinggy/` by default, or under `--runs-dir`), readable only by you:
   - `pinggy_key`: its own ssh key, made once with `ssh-keygen` and kept.
   - `pinggy_known_hosts`: Pinggy's server key, stored on the first connection; a changed key is refused later.
   - `ssh_config.<process id>`: the ssh settings for this tunnel, with the Pro token as the user name. One per simple-ars process, so two of them can use the same runs folder. Written before each ssh start and deleted when simple-ars stops.

   Your own `~/.ssh` (config, `known_hosts`, keys, ssh-agent) is never read or changed.
4. Runs `ssh -F runs/.pinggy/ssh_config.<process id> -T -R0:127.0.0.1:<port> a.pinggy.io` (Free) or `… pro.pinggy.io` (Pro), on port 443.
5. Reads the address Pinggy prints. Free's `tcp://<host>:<port>` becomes `http://<host>:<port>`. Before showing it, it checks that `GET /healthz` and a `POST /api/echo` (like a vote) come back through Pinggy, for up to 30 s. A failed start is tried again, up to 3 ssh starts; then simple-ars stops with exit code 2.
6. If ssh exits later, simple-ars starts it again. A Free tunnel ends after 60 minutes: simple-ars reconnects at once, the terminal says `Tunnel address changed…`, and the QR codes update by themselves. Phones on the old address must scan the new QR code, so with Free, plan a talk of under an hour or a break to rescan. A Pro reconnect keeps the same address; phones carry on.

On Ctrl-C, simple-ars stops ssh along with everything else.

### Through a proxy

If `https_proxy` or `HTTPS_PROXY` is set in the environment, ssh goes through that proxy (HTTP CONNECT to port 443 of `a.pinggy.io` or `pro.pinggy.io`). A user name and password in the proxy address (`http://user:password@proxy:3128`) are used; `https://` proxies work too. Hosts listed in `NO_PROXY` / `no_proxy` are reached directly. simple-ars does this with its own small Python helper, so it works the same on macOS, Windows and Linux, with nothing else to install. These proxy variables are read from the environment only, not from `.env`.

### Pinggy troubleshooting

simple-ars prints the problem in the terminal, and launchers get the same as a `TUNNEL_JSON` line with a code ([for-ai-agents.md](for-ai-agents.md)).

| Code | Message starts with | Fix |
|---|---|---|
| `ssh_missing` | No ssh client found | Windows 10 and 11: turn on the optional feature "OpenSSH Client". Linux: install `openssh-client`. |
| `token_missing` | Pinggy Pro needs an access token | Set `SIMPLE_ARS_PINGGY_TOKEN` in the environment or in `.env` in the folder you run simple-ars from. |
| `token_invalid` | Pinggy did not accept the access token, or A Pinggy access token is … | The token is wrong, was regenerated, or has characters a token can't have. Copy it again from the Pinggy dashboard. |
| `connection_blocked` | Could not connect to Pinggy with ssh on port 443 | The network or proxy blocks ssh on port 443. Check the network or `https_proxy`. In an AI agent's VM, check that the agent allows this connection (a network permission may be waiting for approval). The message ends with ssh's own last line. |
| `gate_failed_none` | The tunnel at … did not answer through Pinggy | Pinggy gave an address, but nothing came back through it. Try again later, or use another tunnel. |
| `gate_failed_no_post` | The tunnel at … answers, but a POST through it did not come back unchanged | Something between the phones and simple-ars blocks or changes POST requests, so votes may not get through. Use another network or tunnel. |
| `session_expired` | The free Pinggy session reached its 60-minute limit | Nothing to fix: simple-ars reconnects. Ask the audience to scan the new QR code. |

## 4. Same Wi-Fi only (`--no-tunnel`)

The server listens on all interfaces, and the QR codes point to `http://<LAN IP>:8000`. Use it for home testing. On venue Wi-Fi, client isolation often blocks phone-to-laptop traffic, so don't rely on it at a talk.

## 5. Before every talk (10 minutes)

1. `claude -p "Reply OK" --model haiku` answers (you're logged in).
2. `uv run simple-ars questions/<talk>.yaml` and open the presenter URL on the projector.
3. Turn Wi-Fi **off** on your own phone and scan the first QR code over 4G/5G. Vote, Stop, Clear.
4. Check the presenter status line says the public URL is ready and AI is available.
5. Plug in the laptop's power and keep its lid open. simple-ars keeps the laptop awake on macOS (`caffeinate`) and Windows, but check the display won't sleep.
6. If the venue network is bad, tether the laptop to your phone. The tunnel only needs outbound internet.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `cloudflared: command not found` | macOS: `brew install cloudflared`. Windows: `winget install --id Cloudflare.cloudflared -e`, then open a new terminal. Linux: download `cloudflared-linux-amd64` (or `cloudflared-linux-arm64` if `uname -m` prints `aarch64`) from https://github.com/cloudflare/cloudflared/releases/latest into `~/.local/bin` and `chmod +x` it. |
| Quick Tunnel error mentioning `config.yaml` | Rename `~/.cloudflared/config.yaml` while presenting |
| Phones get 502/530 | The tunnel is reconnecting. Wait 10s, and watch the presenter status line. If the URL changed, people must rescan. |
| Phones get 429 | More than 200 HTTP requests were waiting for a response at once. Not expected under 100 phones; use a named tunnel for bigger rooms. |
| QR scans open a LINE/Instagram in-app browser and votes fail | Make sure the localStorage fallback build is in (design-plan §7). Otherwise ask people to open in Safari or Chrome. |
| A Pinggy message or code (`ssh_missing`, `token_invalid`, …) | See "Pinggy troubleshooting" in §3. |
