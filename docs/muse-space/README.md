# ARS in Muse — the simple-ars console as a Muse space

This is the documentation for running [simple-ars](https://github.com/samsonchen/simple-ars)
inside Muse: the teacher opens a Muse space (**ARS 即時投票**) and gets the
simple-ars console's own page, while the console itself runs in the Muse VM.
It is built on simple-ars **hosted mode** (simple-ars issue #6): the console
page is copied into the space unchanged, and a small host layer carries its
API calls to the console process in the VM.

Versions this documentation describes:

| Part | Version |
|---|---|
| simple-ars core | 2.2.5 |
| simple-ars console | 1.9.4 |
| simple-ars `main` | `3f9d3e1` |
| Console local API | `api_version` 1 |

## What the teacher gets

- **The real console, not a reimplementation.** Question sets, the set
  editor, Write with AI, Class, Results and Settings are the console's own
  screens, with the console's own wording, in English or Traditional Chinese
  (Taiwan usage) as selected in Settings. Anything the console can do on a
  desktop, the teacher can do here, except the host-owned items listed under
  [Limits](#limits) — folders, ports and AI setup belong to Muse,
  not to the teacher.
- **A class the audience joins from their phones.** Starting a class runs the
  simple-ars engine in the VM and publishes it through a tunnel. By default
  that is **Pinggy Free**: no account, no token, nothing to install. The
  console shows the audience link and QR code; the audience （聽眾） opens it
  and votes, and the presenter （講者） drives the questions from the console
  or from the presenter page on a phone.
- **AI with no key to buy or paste.** Grouping answers, the report summary
  and Write with AI proposals are answered by Muse's own AI through a local
  bridge. The teacher never sees an API key, a model name or a provider
  choice; Settings shows the AI as provided by the app.
- **Files in the main chat.** Exports, the class report and the results zip
  are delivered to the Muse main chat instead of downloading in the browser,
  because blob downloads do not work in the space webview. The page confirms
  with a toast in the teacher's selected language.
- **Self-repair.** If the VM is replaced or sits idle for a week, the
  services come back on their own within about 1–2 minutes of the space
  being opened; the teacher does not reinstall or restart anything. See
  [architecture.md](architecture.md#self-heal-after-vm-replacement-or-idle-time).

## Quick summary

```mermaid
flowchart LR
    space["Muse space<br/>hosted bundle + host.js"] -->|"space actions"| shim["Shim :8100"]
    shim --> console["Console :8300<br/>agent mode, agent-launched"]
    console --> engine["Engine :8000"]
    engine --> tunnel["Tunnel<br/>free Pinggy TCP by default"]
    tunnel --> phones["Audience / presenter phones"]
    console --> bridge["AI bridge :8200"]
    bridge --> worker["Muse worker<br/>(Muse's own AI)"]
    shim -->|"saveFile"| mainchat["Main chat<br/>report / zip / export"]
```

Full diagram, including hooks, self-heal and `data/.env`:
[architecture.md](architecture.md#diagram).

Four local processes in the VM, all bound to `127.0.0.1`, plus the space:

| Piece | Port | Job |
|---|---|---|
| Space (hosted bundle + `host.js`) | — | Shows the console's own page; forwards its API calls and file deliveries through two space actions. |
| Shim | 8100 | The space's only door into the VM. Validates and forwards console API calls; writes delivered files and asks for main-chat delivery. |
| AI bridge | 8200 | OpenAI-compatible endpoint the console calls; queues each prompt for a Muse worker and returns its answer. |
| Console | 8300 | simple-ars-console in agent mode. Owns sets, settings, class start/stop, tunnels, reports — all logic lives here. |
| Engine | 8000 | One class at a time, started by the console. The only port ever exposed, and only through the tunnel. |

The console is the system. The space, shim and bridge contain no
question-set, tunnel or report logic of their own; they move JSON and files.
That is what keeps the teacher's screens identical to the upstream console:
the bundle copied into the space and the installed console come from the
same clone, and the build verifies that they match (see
[build-procedure.md](build-procedure.md#2-clone-and-install-editable--required)).

## Document map

- [README.md](README.md) — this overview: what the teacher gets, versions,
  limits.
- [architecture.md](architecture.md) — how the pieces fit: the hosted bundle,
  shim, AI bridge, agent-launched console, tunnel, hooks and self-heal, and
  why each constraint exists.
- [specification.md](specification.md) — the exact contracts: the host
  object, space actions, shim and bridge endpoints, the console API subset,
  seeded `settings.json` and `.env`, tunnel codes, security and language
  rules, file formats. Written so the setup can be rebuilt from it alone.
- [hosted-console.md](hosted-console.md) — what hosted mode changes compared
  with the original console page: what is hidden, what the host shell adds,
  and the phone behaviour.

Upstream reference: `docs/for-ai-agents.md` in the simple-ars repository
("The console for agents" and "Hosted mode") is the contract this setup is
built against.

## Limits

- **Host-owned settings are hidden.** The teacher cannot change the question
  sets folder, open VM folders or logs, use system file dialogs, add the
  PowerPoint add-in, change the presenter/engine port, check for updates, or
  pick the "My own address" / "Same Wi-Fi only" tunnels — the audience's
  phones cannot reach the VM, so those two cannot work here. The full list
  is in [hosted-console.md](hosted-console.md#what-hosted-mode-hides).
- **Pinggy Free sessions last 60 minutes** and each session gets a new
  address and a random port. Free runs as a raw TCP tunnel with a plain
  `http://` address (unencrypted), because Pinggy's free HTTP tunnels show
  a screening page to every audience phone; Pro is https with no screening
  page. A class that runs longer reconnects with a new
  audience link; the console republishes it, but a QR code already on a
  slide is stale. The random port can also raise a Muse network-permission
  card on the first class start, which on mobile waits silently in the main
  chat — the page shows a hint, and a notice is posted to the main chat.
  The build deliberately runs **no connection test** (no test class, no
  tunnel start, no gate/public-URL probe) so it raises no such card; the
  teacher's first real class is the live test, named unverified at
  handover.
  Pinggy Pro (persistent address, token in `.env`) and a Cloudflare named
  tunnel are optional extras the agent can set up later; neither is needed
  to start.
- **Files are capped at 20 MB** in either direction through the space
  (exports, report, results zip, AI attachments). A larger file is refused
  with the limit named, never truncated.
- **The presenter page needs a real browser on a phone.** Muse's embedded
  browser cannot rotate to landscape, so on mobile the presenter link opens
  a copy-the-link interstitial instead of the page itself; there is
  deliberately no "open anyway" button. Desktop opens it directly.
- **A class does not survive the console stopping.** If the VM is replaced
  mid-class, the class ends; votes already cast are kept on disk and Results
  can still make the report after the services heal.
- **AI answers take as long as the Muse worker takes.** Each AI call waits
  in a queue (up to 280 s at the bridge); grouping and proposals are not
  instant, and with no worker answering they fail with a timeout rather than
  falling back to an external provider. There is no external AI key in this
  setup at all.
- **Version mismatch is refused, not papered over.** The build installs
  the latest release (core ≥ 2.2.5, console ≥ 1.9.4) and copies the bundle
  from that same install. If the console's `api_version` is not the one the
  copied page expects (`api_version` 1), the page shows a notice and will
  not start classes — that means the bundle was not copied from the
  installed console, and the build is not finished.
