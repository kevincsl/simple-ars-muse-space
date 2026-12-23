# Build prompt — ARS space (English UI)

Copy the text box below — use the copy button at its top-right —
and paste it into your Muse main chat. It asks Muse to build your
ARS live-voting space: the Simple-ARS console, hosted inside Muse,
ready for your first class.

```text
Please build my ARS live-voting space in Muse, from scratch, by
following the Simple-ARS Muse build procedure exactly.

1. Clone `https://github.com/samsonchen/simple-ars` into
   `~/workspace/ars-muse-space/simple-ars`.
2. Read `docs/muse-space/build-procedure.md` in that clone and follow
   it step by step. Also read the "console for agents" and "hosted
   mode" sections of `docs/for-ai-agents.md` — that document is the
   contract for console behaviour; the build procedure covers the
   Muse-specific choices. Copy the reference code from
   `docs/muse-space/reference/` instead of writing your own versions.

My choices:

- **UI language: English.** Seed `ui_language: "en"`, name the space
  "ARS Live Voting", and make every host-side message (toasts,
  overlays, hints, your reports to me) English only — never bilingual.
- **Tunnel: Pinggy Free to start.** No account, no token. I know a
  Muse permission card can appear at class start on the free tunnel
  and that it may wait silently on mobile; warn me in the handover
  that my first real class start is the live test, and never
  promise the cards are gone. Pinggy Pro
  or a named tunnel are later options only if I ask.
- **AI: Muse itself**, through the local AI bridge. No external AI
  service, no API key from me. Never ask me to paste a password,
  token or key into chat.

Constraints from the procedure that I especially want kept:

- Install core and console **editable from the clone**
  (`pip install -e ./simple-ars ./simple-ars/console`) — never
  `pip install simple-ars` from PyPI. The samples and the AI
  question rules depend on it.
- Seed `settings.json` and `.env` before the console's first start,
  exactly as the procedure specifies (agent mode on, AI = the
  bridge, allowed tunnels `named`/`pinggy`/`pinggy-pro`, no
  cloudflared download, no update check; `.env` mode 0600 with only
  the AI bridge keys — no external key, no Pinggy token).
- **The console is agent-launched via `start_console.sh`, never
  systemd** — it must inherit the VM's egress proxy, with the clean
  `NO_PROXY` and absolute `--data-dir` from the procedure. systemd
  is only for the shim (8100) and the AI bridge (8200).
- Create the four hooks (health 60 s, wake 5 s, AI bridge 5 s,
  send-files 5 s) so the space heals itself after idle time or VM
  replacement and files reach this main chat.
- The space shows the **console's own page, bundle byte-identical**,
  plus `host.js` and the two actions from the reference. Do not
  reimplement console screens, and do not patch bundle files.
- **No connection tests during the build** — aim for zero
  permission cards. Do not start a class or a tunnel, do not run
  the gate/public-link check, and do not probe Pinggy, Cloudflare,
  or any public URL. No external AI connection test either; the AI
  check is the local bridge only. The only cards that may appear
  are unavoidable install/system ones (clone/install, systemd
  units, hooks, space build) — announce each before it happens and
  tell me to approve the widest scope offered.
- **Verify local only** (healthz ×3 on localhost, `api_version` 1,
  `version.json` match, hosted Settings hiding, seed/sets/samples
  state, local AI bridge check, `saveFile` delivery of a local
  file to this chat, space audit). My first real class is the live
  test: class start/gate, public vote, presenter interstitial,
  permission hint, and stop → report/zip are **unverified** until
  then — name them so in the handover, with the free-Pinggy
  permission-card warning. Label every leg passed / failed /
  **unverified** honestly.
- **Clean handover**: zero question sets when you finish — remove
  your test sets/runs/exports, don't seed samples (the console
  welcome offers them and I'll add them myself), tunnel left on
  Pinggy Free, no class running.

Install the latest release (core ≥ 2.2.5, console ≥ 1.9.4) and verify
the versions and `api_version` 1 as the procedure specifies. Use the
procedure's defaults and tell me what you chose; only ask me when a
real decision is mine.

Finish with the handover report from the procedure: versions,
checklist results with unverified legs named, how many permission
cards the build raised (aim: zero), the unverified live legs named
above, and clean-handover confirmation.
```
