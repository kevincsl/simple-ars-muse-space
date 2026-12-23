# Building the Simple-ARS Muse space

Step-by-step procedure for a Muse agent building the ARS space for one
teacher, from scratch, in that teacher's Muse VM. Written against
**simple-ars core 2.2.5 / console 1.9.4** in **hosted mode**: the space
shows the console's own page, byte-identical, and only supplies the
transport (`window.SIMPLE_ARS_CONSOLE_HOST`) plus three small local
services. The console owns all question-set, tunnel, class, AI-proposal
and report logic — never reimplement any of it in the space, the shim, or
chat.

Upstream contract: `docs/for-ai-agents.md` in the simple-ars repository,
sections "The console for agents", "Seeding `settings.json` and `.env`",
"Tunnel status and warnings", "The local API" and "Hosted mode". If this
procedure and that document disagree, that document wins for console
behaviour; this procedure wins for Muse-specific choices (ports,
launch method, hooks, permission cards).

Expected layout of these documents inside the repository:

```
docs/muse-space/
  README.md                 <- overview
  architecture.md           <- how the pieces fit (Mermaid diagram)
  specification.md          <- contracts: seeds, shim, host, hooks
  hosted-console.md         <- hosted mode and host-side behaviour
  build-procedure.md        <- this file
  prompts/build-en.md       <- paste-ready build prompt (English UI)
  prompts/build-zh-TW.md    <- paste-ready build prompt (Chinese UI)
  reference/
    README.md               <- reference provenance and install map
    shim.py                 <- space <-> console shim (port 8100)
    muse_ai_bridge.py       <- Muse AI bridge (port 8200)
    start_console.sh        <- agent-launched console starter (port 8300)
    repair.sh               <- self-heal after VM replacement
    units/ars-shim.service
    units/ars-bridge.service
    host.js                 <- space client transport
    actions.ts              <- space server actions
    index.html              <- space page shell
    settings.example.json   <- canonical settings.json seed
    env.example             <- canonical .env seed
    hooks/ars-ai-bridge.sh  <- AI worker hook script (poll 5s)
    hooks/ars-health.sh     <- health repair hook script (poll 60s)
    hooks/ars-send-files.sh <- main-chat delivery hook script (poll 5s)
    hooks/ars-wake.sh       <- wake/repair hook script (poll 5s)
    hooks/prompts.md        <- hook prompts, intervals, delivery
```

Architecture in one picture:

```
teacher's phone/computer
  Muse app -> ARS space page (console bundle + host.js)
                 |  space actions: hosted / savefile
                 v
               shim 127.0.0.1:8100  (systemd)
                 |  /api/... with X-Console: 1
                 v
               console 127.0.0.1:8300  (agent-launched, NEVER systemd)
                 |  starts per class
                 v
               engine 127.0.0.1:8000  <- tunnel (Pinggy / named) <- audience phones

console AI calls -> http://127.0.0.1:8200/v1  (Muse AI bridge, systemd)
                 -> pending/ queue -> Muse worker hook -> done/
files for the teacher -> shim notify.d/*.json queue -> hook -> main chat
```

## 0. Permission cards: aim for zero; no connection tests during the build

Muse asks the teacher to approve network and system actions with
permission cards. The build must aim for **zero cards**, and the way
to get there is: **do not test any connection during the build.**

- **No connection tests at build time.** Do not start a class, do not
  start a tunnel (Pinggy Free, Pinggy Pro, or Cloudflare named), do
  not run the public-link/gate check, and do not probe Pinggy,
  Cloudflare, or any public URL to "see if it works". Each of those
  can raise a card — on free Pinggy a new random port each session,
  so a build-time test buys nothing for the teacher's first class
  anyway. The same applies to AI: no external AI connection test
  (there is no external AI; the local bridge check in §9 is
  localhost-only and is the only AI check).
- **Build verification is local-only** (§9): localhost `healthz`
  endpoints, bundle/`version.json` match, hosted Settings hiding,
  seed/sets/samples state, `saveFile` delivery of a local file, and
  the space audit. None of these leaves the VM, so none raises a
  network card.
- The only cards that may still appear are the unavoidable
  install/system ones (clone, pip install, systemd unit install,
  hook creation, space creation). Announce each before it happens
  and tell the teacher to approve the widest scope offered.
- **The live leg is the teacher's first real class**, not a build
  step. Name it **unverified** in the handover (§10), with the
  permission-card warning attached: on free Pinggy a card can appear
  at that first class start and may wait silently on mobile.
- **Never promise the cards are gone.** On the default free Pinggy
  tunnel they are not (see "Permission cards in daily use" below).
- If a card times out, name that leg **unverified** in your report.
  Never report a leg as passed because it probably would have passed.

## 1. Prerequisites

Check, don't assume; fix what's missing inside the first approval batch:

- A Muse VM with shell access, `git`, Python 3.12+ with `venv`, and
  `ssh`/`ssh-keygen` (Pinggy tunnels run through the system `ssh`).
- Outbound network through the VM's egress proxy (the agent environment
  already has the proxy variables; that fact drives §6).
- Ports 8000 (engine), 8100 (shim), 8200 (AI bridge) and 8300
  (console) free on `127.0.0.1`.
- The teacher's UI language: `en` or `zh-TW`. This decides
  `ui_language` in the seed and the space title. Host-side messages
  (toasts, overlays) must follow that one language only — never
  bilingual.
- No accounts, API keys or tokens are needed to build. In particular:
  **no external AI key** (Muse itself is the AI, via the bridge) and
  **no Pinggy token at build time** (free Pinggy is the default; Pro
  is an optional later step, §11). Never ask the teacher to paste a
  password, token or key into chat.

Pick the working directory once and use it everywhere below:
`~/workspace/ars-muse-space/`. Everything durable lives there (clone,
venv, data, reference code, units, exports) so it survives VM
replacement; only the systemd units and running processes do not.

## 2. Clone and install (editable — required)

```bash
cd ~/workspace
git clone https://github.com/samsonchen/simple-ars ars-muse-space/simple-ars
cd ars-muse-space
python3 -m venv venv
./venv/bin/pip install -e ./simple-ars ./simple-ars/console
```

Rules that are not optional:

- **Editable install (`-e`) of both packages is required.** The sample
  question sets and the Write-with-AI question rules are read from the
  clone; a non-editable install loses them (`POST /api/samples/add`
  answers `no_samples`, AI proposals end in `error`).
- **Never `pip install simple-ars` from PyPI.** Always install from
  the clone, so core, console, samples, rules and the hosted bundle
  are one consistent revision.
- Install the latest release and verify the versions before going
  further: `./venv/bin/simple-ars-console --help` runs, core is
  ≥ 2.2.5 and console is ≥ 1.9.4 (the versions this procedure was
  written and tested against). Say which versions you installed in
  the handover report.

## 3. Seed `settings.json` and `.env` before first start

Create `~/workspace/ars-muse-space/data/` and write both files **before
the console's first start**. The console never replaces an existing
file with defaults, and a running console reads `settings.json` only
at start — seeding first is what makes the first open already correct.

`data/settings.json` (holds no secret):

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

- `agent_mode: true` — no downloads and no update check at start, and
  only the seeded AI is checked, so console start makes no network
  calls of its own (no surprise permission cards).
- `ai: "openai"` — the OpenAI-compatible path, pointed at the Muse
  AI bridge in `.env` below. This is the only AI; there is no external
  AI service and no external key.
- `tunnel: "pinggy"` — **Pinggy Free is the default.** It needs no
  account and no token, so the teacher can run a class immediately
  after handover. Its costs (60-minute sessions, a new address each
  session, a possible permission card at class start) are explained
  in §10; Pro and named tunnels are optional later extras (§11).
- `allowed_tunnels: ["named", "pinggy", "pinggy-pro"]` — exactly the
  tunnels that can work from this VM. `quick` (Cloudflare Quick
  Tunnel), `public_url` ("My own address") and `none` ("Same Wi-Fi
  only") are excluded: audience phones cannot reach the VM, and the
  hosted Settings page hides the last two anyway. Settings shows
  only the allowed tunnels.
- `allow_cloudflared_download: false` — the console must never
  download `cloudflared` by itself. If the teacher later adopts a
  named tunnel, the agent installs `cloudflared` deliberately (§11),
  in an announced approval batch.
- `update_check: false` — belt and braces with agent mode; no version
  banner ever appears in the teacher's console.
- `ui_language` — the teacher's language: `"en"` or `"zh-TW"`. This
  also sets the language of tunnel/warning messages in the state.

`data/.env` (mode `0600`, AI bridge keys only):

```
SIMPLE_ARS_AI_BASE_URL=http://127.0.0.1:8200/v1
SIMPLE_ARS_AI_API_KEY=muse-bridge
SIMPLE_ARS_AI_MODEL=muse
SIMPLE_ARS_AI_TIMEOUT=300
```

- These four keys are the whole file at build time. **No external AI
  key, no Pinggy token, no presenter key.** A token pasted later
  through Settings is written to this file by the console itself.
- `SIMPLE_ARS_AI_API_KEY=muse-bridge` is a placeholder, not a
  credential: the bridge is loopback-only and ignores it, and the
  OpenAI-compatible client works without a key. It is seeded only
  because the console's AI detection refuses the `openai` choice
  when the key is empty. Use this exact value everywhere.
- `SIMPLE_ARS_AI_TIMEOUT=300`: a bridge answer waits for a Muse
  worker, which can take minutes; the 60 s default would give up
  first. The bridge itself times out at 280 s, so 300 lets the
  bridge's own error surface instead of a client timeout.
- `chmod 600 data/.env`. A group/other-readable `.env` raises the
  `env_readable` warning in the state — check for it in §9.

## 4. Copy the reference code and adapt paths

Copy from `simple-ars/docs/muse-space/reference/` into
`~/workspace/ars-muse-space/`:

```
shim.py  muse_ai_bridge.py  start_console.sh  repair.sh  units/
host.js  actions.ts  index.html  settings.example.json  env.example
hooks/ars-ai-bridge.sh  hooks/ars-health.sh  hooks/ars-send-files.sh
hooks/ars-wake.sh  hooks/prompts.md  README.md
```

Then adapt, and only adapt, the paths: the reference code is written
for `$HOME/workspace/ars-muse-space`. If this VM's home or
working directory differs, rewrite that absolute path everywhere it
appears (`start_console.sh`, `repair.sh`, both unit files) — one
sweep, then grep to prove no stale path remains. Do not change ports,
endpoints or behaviour while adapting; if the reference code looks
wrong, say so in the report instead of silently "improving" it.

What each piece does (so you can verify, not just copy):

- **`shim.py`** (8100, loopback): the only door between the space and
  the console. `POST /hosted` forwards one allow-listed `/api/...`
  GET/POST to the console with the `X-Console: 1` header and returns
  `{status, data}` verbatim; `POST /save-file` writes a base64 file
  (20 MB cap) into `exports/` and queues a `notify.d/` file for
  main-chat delivery (one file per notification, so rapid
  report + results downloads are never lost); `GET /state` strips `presenter_key` and refuses a state
  whose `api_version` is not 1; `GET /healthz` is its own liveness.
  If the console is unreachable it answers 502 `console_unreachable`
  and writes `wake.json` (throttled) for the wake hook. On a free
  Pinggy class start, and on `connection_blocked`, it writes a
  `kind: "permission"` notice (throttled to once per 5 minutes, in
  the teacher's `ui_language` from `data/settings.json`) so the main
  chat can warn about a silent permission card.
- **`muse_ai_bridge.py`** (8200, loopback): OpenAI-compatible
  `POST /v1/chat/completions`. It queues each request as
  `ai-bridge/pending/<id>.json` (temporary file + rename) and waits
  up to 280 s for `ai-bridge/done/<id>.txt`, whose exact contents
  become the reply. On timeout it removes the pending file, and on
  start it clears leftover `pending/`/`done/` files.
  `GET /healthz` and `GET /v1/models` answer liveness.
- **`start_console.sh`**: starts the console correctly (§6) and
  waits for `/api/healthz`; safe to run when already up.
- **`repair.sh`**: reinstalls the two systemd units if missing,
  starts the console via `start_console.sh`, health-checks all three
  services, clears `wake.json`. This is the self-heal entry point.
- **`units/`**: systemd units for shim and bridge only. There is
  deliberately **no console unit** (§6).

Make the scripts executable (`chmod +x start_console.sh repair.sh`).

## 5. systemd: shim and bridge only

Install both units in **one** announced `sudo` batch:

```bash
sudo cp units/ars-shim.service units/ars-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ars-shim ars-bridge
curl -fsS http://127.0.0.1:8100/healthz
curl -fsS http://127.0.0.1:8200/healthz
```

The shim and bridge are plain loopback Python with no outbound
network needs, so systemd is safe for them and gives restart-on-crash.
Keep copies of the unit files in `units/` in the workspace: systemd
state is wiped when the VM is replaced, and `repair.sh` reinstalls
from those copies.

## 6. The console: agent-launched, never systemd

Start the console only through `start_console.sh`, run in the agent
environment:

```bash
~/workspace/ars-muse-space/start_console.sh
curl -fsS http://127.0.0.1:8300/api/healthz
```

Why this is a hard rule, learned the expensive way: the console
starts the engine and the tunnel, which must inherit the VM's egress
proxy from the agent environment. A systemd process cannot use the
proxy credentials, so a systemd-launched console looks healthy
locally and then every class start silently fails to reach the
tunnel. **Never create a systemd unit for the console**, and if you
find one from an earlier attempt, disable and remove it.

`start_console.sh` encodes the three launch details that matter —
keep all three when adapting paths:

- `NO_PROXY=127.0.0.1,localhost` (and lowercase `no_proxy`), cleaned:
  the inherited value can contain bracketed IPv6 entries that crash
  the public-link check. Loopback must bypass the proxy; everything
  else must use it.
- Absolute `--data-dir ~/workspace/ars-muse-space/data` — never a
  relative path, so the console finds the seeded `settings.json`,
  `.env`, sets and runs regardless of the caller's cwd.
- `--port 8300 --no-browser --agent-mode`, detached with `setsid
  nohup` into `console.log`, then poll `/api/healthz` and fail loudly
  with the log tail if it does not come up.

## 7. Hooks: four, with these prompts

Create four Muse hooks. They are what make the space self-healing
and what connect the bridge and file delivery to Muse. Summarised
prompts (adapt wording to the hook tool, keep the semantics exact):

1. **`ars-health`, every 60 s** — the backstop.
   > Check `http://127.0.0.1:8300/api/healthz`,
   > `http://127.0.0.1:8100/healthz` and
   > `http://127.0.0.1:8200/healthz`. If all answer, do nothing and
   > say nothing. If any fails, run
   > `~/workspace/ars-muse-space/repair.sh` in the agent environment
   > (never start the console via systemd), re-check, and message
   > the main chat only if something is still down after repair, or
   > when it recovers after having been reported down.
2. **`ars-wake`, every 5 s** — fast path when the teacher opens the
   space and the console is down.
   > If `~/workspace/ars-muse-space/wake.json` exists, run
   > `repair.sh` in the agent environment, confirm the three
   > healthz endpoints, and stay silent on success. The shim writes
   > `wake.json` when a space request finds the console unreachable;
   > `repair.sh` removes it. Do not message the teacher for a
   > successful heal.
3. **`ars-ai-bridge`, every 5 s** — Muse is the AI.
   > Look in `~/workspace/ars-muse-space/ai-bridge/pending/` for
   > `*.json` requests. For each, read its `messages`, answer as the
   > model the console asked for (grouping or sorting audience
   > answers, checking audience names, report summary, or a
   > question-set proposal), and write **only the reply text** to
   > `ai-bridge/done/<same-id>.txt`. If the request asks for JSON,
   > the file must contain exactly that JSON — no code fences, no
   > commentary before or after. Answer in the language of the
   > request. Never invent question content the teacher did not ask
   > for; follow the console's own instructions in the messages.
4. **`ars-send-files`, every 5 s** — delivery to the main chat.
   > For every `*.json` file in `~/workspace/ars-muse-space/notify.d/`,
   > oldest first, act on its `kind`: `export`/`results` — send each
   > listed file to the main chat as an attachment with one short
   > line saying what it is; `permission` — post its `message`
   > verbatim to the main chat so the teacher knows to look for a
   > waiting permission card. Delete each queue file after delivering
   > it, and deliver all of them — two rapid downloads queue two
   > files and both must arrive. If a listed file is missing, say so
   > in the main chat instead of silently dropping the notice.

Notes: the 5 s polls are cheap file checks; the 60 s health hook is
the backstop for the case the wake hook cannot see (shim itself
down, e.g. right after VM replacement — space actions then cannot
write `wake.json` at all). Hook creation is one of the early
approval batches (§0).

## 8. Build the space: bundle byte-identical + host.js + actions

Create the TypeScript space (title in the teacher's language, e.g.
"ARS Live Voting" or 「ARS 即時投票」) with exactly this client:

- **The console bundle, byte-identical.** Copy the console's whole
  `static/` folder (`simple-ars/console/src/simple_ars_console/static/`)
  into the space `client/` — `console.js`, `console.css`, `css/`,
  `js/`, `i18n/`, `version.json`, and `index.html` as the shell base.
  Do not edit, minify, reformat or "fix" any bundle file. Prove it:
  `diff -r` the copied bundle against `static/` (excluding the shell
  adaptations below) and keep the clean result for the report.
  Bundle fixes belong upstream; a locally patched bundle drifts and
  means the space no longer shows the console's own page.
- **`client/host.js`** from the reference, loaded **before**
  `console.js`. It defines `window.SIMPLE_ARS_CONSOLE_HOST` with:
  `request` (forwards through the `hosted` action; any transport
  failure resolves `{status: 0}`, the hosted offline signal),
  `openUrl` (desktop: new tab; mobile presenter links: the
  copy-link interstitial, §9), `saveFile` (through the `savefile`
  action, then a toast in the teacher's language — blob downloads do
  not work in the space webview, files go to the main chat),
  `pollMs: 3000`, `maxFileBytes: 20 MB`, and
  `insets.bottom` returning 72 on phone widths (≤768 px) and 0
  otherwise, so the console's selection bar and last line stay above
  the Muse mobile bottom bar. It also answers the bundle's own
  relative fetches of `i18n/*.json` and `version.json` from bundled
  copies of those same files, fits the frame to the space shell, and
  shows the permission-card hint at class start / on
  `connection_blocked` (throttled, non-blocking, teacher's language
  only). Copy whatever files the installed console's `static/`
  folder actually contains, and check them against `version.json`.
- **`client/index.html`** from the reference: `lang` set to the
  teacher's language, title in that language, empty inline favicon
  (`<link rel="icon" href="data:,">`, so the browser never fetches a
  `/favicon.ico` outside the space's routes), relative stylesheet
  paths, `host.js` script tag above `console.js`, and the small
  mobile footer-clearance style. These shell adaptations are the
  only permitted differences from the bundle's own `index.html`.
  Do not list the stylesheets by hand: generate the shell's
  `<link rel="stylesheet">` tags from the bundle's own `index.html`
  and prove they match, e.g.
  `diff <(grep -o 'href="[^"]*\.css"' client/index.html) <(grep -o 'href="[^"]*\.css"' simple-ars/console/src/simple_ars_console/static/index.html)`
  must be empty, so a bundle that adds a stylesheet cannot leave the
  shell silently unstyled.
- **`server/src/actions.ts`** from the reference: exactly two
  actions. `hosted` forwards `{method, path, body}` to the shim's
  `POST /hosted` and returns `{status, data}` verbatim (status 0 =
  shim unreachable). `savefile` forwards `{filename, mime, data}`
  (base64, size-capped) to `POST /save-file`. No console logic, no
  set/tunnel/report handling, no payload rewriting in the actions.

Build and audit the space through the normal space tooling. A space
that reimplements console screens instead of hosting the bundle is a
failed build, however good it looks.

## 9. Verification checklist: local only — no connection tests

Verify on the real surfaces, **locally only**. Do not start a class
or a tunnel, do not run the gate/public-link check, and do not probe
Pinggy, Cloudflare, or any public URL during the build (§0) — those
raise permission cards and prove nothing about the teacher's first
class. Record each leg as **passed**, **failed**, or **unverified**
(with the reason) — honest labelling is part of the deliverable.

- [ ] **healthz ×3**: `8300/api/healthz`, `8100/healthz`,
      `8200/healthz` all answer; console healthz shows
      `core_ok: true`.
- [ ] **api_version 1**: `GET /api/state` (via the shim `/state` or
      directly with `X-Console: 1`) has `api_version: 1`. Anything
      else: stop — the installed console does not speak the contract
      this procedure requires. Do not paper over it.
- [ ] **version.json match**: the bundle's `version.json` in the
      space matches the installed console: its `version.json` console
      version equals `versions` in the state, `api_version: 1` on both
      sides, and the installed versions are core ≥ 2.2.5 /
      console ≥ 1.9.4. Mismatch means the bundle was not copied from
      the installed console: copy it from there, rebuild.
- [ ] **Seed preserved**: state shows agent mode on, `ai` seeded as
      `openai`, tunnel `pinggy`, allowed tunnels exactly
      `[named, pinggy, pinggy-pro]`, no `env_readable` warning,
      `pinggy_token_set: false`.
- [ ] **Settings hiding (hosted)**: open the space; Settings shows
      only what means something inside Muse — no question-sets
      folder, no presenter port, no update-check switch, no "My own
      address" / "Same Wi-Fi only", tunnel menu lists only the three
      allowed tunnels, AI shown read-only as provided by the app,
      named tunnel tells the teacher to ask the agent in chat, About
      tells the teacher to ask the agent for logs. All in the
      teacher's one language.
- [ ] **AI check (local bridge only)**: `state.ai.state` goes
      `checking` → `done` with `picked: "openai"` (the bridge). This
      talks only to `127.0.0.1:8200` and the Muse worker hook — no
      external AI connection test, ever. If it sits in `checking`,
      see `ai_checking` in §12. Optionally also run one small
      Write-with-AI proposal end to end (propose → ready → discard)
      to prove the worker hook answers; label it separately.
- [ ] **Sets/samples state**: zero sets at handover; the console
      welcome offers the samples card (do not add samples to test —
      adding them is the teacher's first tap, §10).
- [ ] **saveFile (local file)**: deliver one local file through
      `saveFile` (e.g. an exported set created and then removed, or
      a small test file) and confirm it arrives in the **main chat**
      with the confirmation toast in the teacher's language. This is
      local delivery only — no class, no report/zip from a run.
- [ ] **Space audit**: desktop and phone-width audit clean — no
      console errors, no page overflow, hosted Settings hiding as
      above, footer versions match the installed console. Emulation
      is not a real phone; label real-phone rendering unverified.

### Deferred to the teacher's first real class (unverified)

These are **not build steps**. Do not run them to verify the build,
even if the teacher is present — a build-time class/tunnel test is
exactly what raises permission cards. List each as **unverified** in
the handover report, with the warning that the first real class
start on free Pinggy may raise a card that waits silently on mobile
(§10):

- Class start with gate ok and a public audience URL.
- Permission hint overlay appearing at class start / on
  `connection_blocked`, and clearing when running.
- A real public vote from outside the VM.
- Mobile presenter copy-link interstitial on a real phone (and
  landscape presenter page in Safari/Chrome).
- Stop → report/zip delivered to the main chat via `saveFile`.

If the teacher later asks to test a class together, that is a
separate, explicitly requested live test — warn about the card
first, then run it. It is never part of the build.

## 10. Clean handover, and permission cards in daily use

Hand over a space that looks brand new, because for the teacher it is:

- **Zero question sets.** Remove any sample/test sets, test runs and
  exports created during verification (only your own build
  artefacts — on a rebuild, never delete teacher data without
  explicit confirmation). Confirm `state.sets` is empty, no class is
  running, tunnel is back to `pinggy`, and no token was seeded.
- **Samples are offered, not seeded.** With zero sets the console
  welcome offers to add the sample sets (the samples card); the
  teacher adds them with one tap, in their language, when they want
  them. Do not pre-add samples "to be helpful" — a first open full
  of someone else's sets reads as clutter, not help.
- Tell the teacher, in their language, in the main chat: where the
  space is, that the first step is adding samples or creating a set,
  how a class starts, that report/zip/export files arrive in the
  main chat, and the permission-card facts below. State plainly that
  the build ran **no connection test** (to avoid permission cards),
  so the first real class start is the live test and is
  **unverified** until then. Keep it short; the console teaches the
  rest.

**Permission cards in daily use — say this plainly:**

- Free Pinggy picks a **random high port for every session**. The
  class-start link check to that host:port raises a Muse network
  permission card, and on mobile that card can wait **silently** in
  the main chat while the console sits on tunnel testing. The
  mitigations are the in-space hint overlay and the main-chat
  `permission` notice; the fix is always: check the main
  chat/permissions, **approve the widest scope offered**, and the
  start continues by itself.
- Approving the widest scope helps but **cannot eliminate** the card
  on free Pinggy: the next session's port is different, and there is
  no any-port wildcard to approve. Never promise otherwise.
- Pinggy Pro and a named tunnel use port 443 with a stable address,
  so once approved they raise **no** per-session card. That — not
  speed — is the main reason to adopt one (§11).
- Free Pinggy sessions also end after 60 minutes; the console
  reconnects with a new address (`session_expired`, then
  `url_generation` changes). The teacher republishes the new QR/link
  when that happens; nothing is broken.

**Idle week / VM replacement self-heal:** after a week idle, or when
Muse replaces the VM, the systemd units and all processes are gone
but `~/workspace/ars-muse-space/` (clone, venv, data, sets, runs,
units copies) persists. The hooks persist too: the health hook
(≤60 s) or the wake hook (when the teacher opens the space and the
shim is up but the console is not) runs `repair.sh`, which
reinstalls the units and relaunches the console agent-side. The
hosted page meanwhile says the app may be restarting the console
and reconnects by itself. Teacher-facing version: "If the space
says it's reconnecting, wait a minute and reopen it; if it's still
down after a few minutes, ask me in the main chat." A class that
was running when the VM died has ended; its votes are kept and
Results can still make its report.

## 11. Optional later extras (not at build time)

Offer these only when the teacher asks or hits the free-tier limits;
each is its own small job with its own approval batch.

### Pinggy Pro (stable address, no per-session card)

- The teacher gets a token from Pinggy and pastes it **only into
  the Settings field** in the console (Settings → How the audience
  joins → Pinggy Pro; pasting the whole dashboard command works,
  the console keeps only the token). The console stores it in
  `data/.env` (0600) and never returns it — state shows only
  `pinggy_token_set`. **Never ask for the token in chat**, never
  write it into `settings.json`, never echo it back.
- Then select Pinggy Pro in Settings. Do not run a test class to
  verify it; the teacher's next real class is the check (gate ok on
  the stable 443 address, no permission card). Only run a live test
  if the teacher explicitly asks for one.
  `token_missing` / `token_invalid` handling is in §12.

### Cloudflare named tunnel (teacher's own domain)

- The teacher sends the tunnel files **through chat as secure file
  uploads**: the tunnel config `.yml` and the tunnel credentials
  `.json`. **Never accept or request `cert.pem`** — that is the
  account-level Cloudflare certificate that can create and delete
  tunnels; this setup needs only the one tunnel's credentials.
  Install the files under `~/.cloudflared/` with `0600`, install
  `cloudflared` agent-side (binary on `PATH` or in `data/bin/`;
  `allow_cloudflared_download` stays `false`), set `tunnel_config`
  to the config's absolute path in `settings.json` while the
  console is stopped, then relaunch via `start_console.sh` and
  select the named tunnel in Settings.
- Config shape: first `ingress` rule carries the public `hostname`;
  its `service` is `http://127.0.0.1:8000`. **Switch the wording to
  https for everything public**: the audience/presenter address is
  `https://<hostname>`; only the local ingress hop stays `http`.
  Do not put `https` in the ingress `service`, and do not hand out
  an `http://` public link.
- **Turn Bot Fight Mode off** for that hostname/zone in the
  Cloudflare dashboard (Security → Bots), or audience POSTs get
  challenged and the class start fails the link check
  (`gate_failed_no_post`) even though pages load.
- **Recommend a Muse-only tunnel**: a dedicated tunnel and hostname
  used for nothing but this ARS space. It keeps Bot Fight Mode off,
  permission approvals and tunnel changes scoped to the
  classroom, instead of weakening a tunnel that also serves other
  things.

## 12. Troubleshooting

Read the code, not the vibes: `tunnel_status.code` and
`class.gate` in the state, plus `console.log`, name almost every
failure. Messages in the state are already in the teacher's
language; show them.

| Symptom / code | What it means | What to do |
|---|---|---|
| `console_unreachable` (shim 502, space shows reconnecting) | Console process down — VM replaced, idle kill, or crash. Shim wrote `wake.json`. | Wait for the wake/health hook to run `repair.sh` (≤60 s), or run it yourself in the agent environment. If it recurs, read `console.log` tail. Never "fix" it with a systemd console unit. |
| `gate_failed_no_post` | Public address answers GET but POST bodies don't come back. | On free Pinggy: check for a silent permission card first, approve widest scope, retry. On a named tunnel: Bot Fight Mode is probably on — turn it off (§11). Otherwise something between tunnel and engine blocks POST: try another tunnel. |
| `gate_failed_none` | Public address did not answer at all during the link check. | Check for a waiting permission card; confirm the tunnel actually got an address; retry (start retries up to 3 attempts itself). Persistent: switch tunnel (Pro/named) or check VM egress. |
| `connection_blocked` | ssh could not reach Pinggy on port 443. A permission card waiting for approval looks exactly like this. | Check main chat/permissions and approve the widest scope; verify the console was agent-launched so it inherited the egress proxy (§6). The hint overlay and main-chat notice exist for this case. |
| `token_missing` | Pinggy Pro selected, no token stored; start refused (409). | Teacher pastes the token into the Settings field (§11) — never into chat — then start again. Or switch back to Pinggy Free. |
| `token_invalid` | Pinggy rejected the token, or the Settings value failed the format check (400). | Teacher re-copies the token from the Pinggy dashboard into Settings. Do not retry the same value; do not ask to see it. |
| `ai_checking` (409 on class start / proposal) | Console is still testing the AI after start or an AI-settings change. | Wait a few seconds and retry. If it never leaves `checking`: is the bridge up (`8200/healthz`)? Is the `ars-ai-bridge` hook answering `pending/`? A stuck worker means proposals/grouping wait, but a class can still run once the check settles. |
| `api_version` mismatch (shim 502 `api_version_mismatch`, or page notice) | The bundle in the space was not copied from the installed console. | Stop starting classes. Copy the bundle from the installed console's `static/`, check `version.json` against state `versions`, rebuild the space. If the console itself reports `api_version` ≠ 1, it does not meet this procedure's requirement (core ≥ 2.2.5, console ≥ 1.9.4, `api_version` 1) — stop and report that. |
| `env_readable` warning | `data/.env` is group/other-readable. | `chmod 600 data/.env`. |
| `no_samples` / AI proposal `error` | Non-editable install, or installed from PyPI. | Reinstall editable from the clone (§2) and restart the console. |

## 13. Handover report

End the build with a short report in the teacher's language:

- Versions built against (core / console), space name, UI language.
- Verification checklist results, leg by leg: passed / failed /
  **unverified** with reasons (deferred live test, card timeout, no
  real phone, …). Measured class-start time if a live start ran.
- How many permission cards the build raised, and the free-Pinggy
  card warning for the first class start.
- Clean-handover confirmation: zero sets, samples offered in the
  console welcome, tunnel = Pinggy Free, no token seeded.
- The two optional extras (Pro token via Settings; named tunnel
  via chat files) in one line each — offered, not pushed.
