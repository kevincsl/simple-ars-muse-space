# Simple-ARS on Muse Space

Run [simple-ars](https://github.com/samsonchen/simple-ars) — the audience
response system — entirely inside a [Muse](https://muse.ai) space, with no
laptop server, no Cloudflare account, and no external AI API key.

Since simple-ars 2.2.0 / console 1.8.0 the Space can run on [console agent mode](console-agent-mode.md) instead of the custom relay: actions call the console's local API, and the console owns sets, class lifecycle, tunnel, AI proposals and results. That note is the field report from the first real migration, including the Muse VM tunnel and proxy problems and their fixes.

A teacher opens one Muse space to:

- **Create question sets** with full simple-ars 2.0.0 coverage: choice (incl. select-all with
  `multiple: true`) / text (several answers per person with `multiple: true`,
  word cloud or answer list with `word_cloud: false`) / scoreboard /
  info-page (`type: page`) items, subtitles, fixed join code, language
  (`en` / `zh-TW` / `bilingual`), named or anonymous audience, theme
  colors, font and logo, `hide_results`, AI `sort_answers`, manual / timed /
  quick-fire / speed-round timing and open-ended timing
  (`time_limit: [0, 0]` opens at once with no limit; `[R, 0]` reads first),
  set-level AI moderation (`ai_moderation`, covering names and text answers), **`math: true` LaTeX formula sets**,
  and **pictures** (a question `image:` and picture options —
  `{image: ...}` or `{text: ..., image: ...}` — PNG/JPEG/GIF; animated GIFs are sent as-is, keep them well under 1 MB). Sets
  **import/export in the native simple-ars format** (the same files a
  presenter's laptop uses): plain **YAML** when a set has no pictures
  or logo, otherwise a **zip bundle in exactly the upstream layout** —
  root `<stem>.yaml` + `figures/<stem>/...` (+ `logos/...`), no Muse
  manifest — so unzipping it into `questions/` runs as-is. No JSON
  import/export.
- **Create or modify question sets with AI**: type a prompt, optionally
  attach up to 4 images or PDFs (slides, textbook pages, worksheets),
  and Muse drafts a complete new set — or a revised version of an
  existing set — following the repo's `make-ars-questions` skill
  rules and validating it with `simple-ars --check` (which catches
  broken LaTeX in math sets and reports a `pictures:` line for picture
  sets). Math proposals follow the LaTeX rules in specification.md;
  attached images/PDFs are source material first and are embedded as
  question/option pictures only when the prompt asks or the figure
  clearly is the question image. The result is a
  **proposal**: the teacher previews the summary and every question
  in the space and accepts or rejects it; nothing is created or
  changed until they accept. The chosen create/modify mode (and
  target set) sticks through the whole process, and the teacher can
  send further prompts (with attachments) to revise the proposal
  round after round until they finally accept it.
- **Start a class with one button**: the original simple-ars presenter and
  audience UIs are served to audience phones through a Pinggy tunnel. The
  space then directs the teacher to open the original presenter page:
  its first page shows the audience QR code/join code and the audience
  joining in real time in named sessions (anonymous sessions show just the QR and code). The space itself must not duplicate the QR
  or join code, or teachers may stay on the launch panel and miss the
  presenter lobby. It shows the presenter-page button, clickable
  presenter and audience URLs (for copying/sharing), AI-grouping
  status, and elapsed session time (not an expiry countdown, since
  Pinggy Pro has no fixed session expiry). Before any link is
  published, the launcher **link-gates the tunnel** through the public
  URL using the engine's fixed self-test contract: `GET /api/healthz` → 200
  `{"ok": true, "version": ...}` plus `POST /api/echo` with a fresh
  random nonce → the same nonce back (simple-ars 1.5.1+,
  `docs/for-ai-agents.md`, Q45; healthz proves reachability, echo
  proves vote POST bodies pass — no audience-page scraping). It
  retries and rebuilds the tunnel up to 3 attempts within ~90 s;
  diagnosis modes are `ok`, `no_post` (GET works, POST echo fails),
  and `none` (no answer). Older engines (≤1.5.0) 404 on
  `/api/healthz` and fall back to plain `GET /healthz` "ok" (GET-only,
  POST unverified). If every attempt fails, the space shows an error
  with the link gate diagnosis instead of dead links.

  The link gate is Muse's code (reference/launch_tunnel.py), not part of simple-ars. It only calls two endpoints that simple-ars provides, GET /api/healthz and POST /api/echo, as described in simple-ars docs/for-ai-agents.md. simple-ars runs its own startup check too: with --public-url it only shows a warning on the presenter screen and never blocks. The link gate is what decides whether the space publishes links.

- **AI word-cloud grouping, AI moderation of names and text answers, answer sorting, and report
  summaries are done by Muse itself** — simple-ars 1.2+ `--ai openai` is
  pointed at a local bridge that routes each prompt to a Muse worker.
  No API key, no extra billing.
- **Get the final report automatically**: when the session stops, the
  original `simple-ars-report` PDF (with AI summary) and a zip of all run
  files (`answers.csv`, `scores.csv`, `sessions.csv`, `names.csv`,
  `events.jsonl`) are sent to the teacher's **main chat** (the space
  button says 「傳到主聊天室」 / "Send to the main chat"). A session
  with no votes yields the zip only, with a plain no-votes note —
  that is normal, not a failure.

The original simple-ars engine is authoritative for everything live:
session state, vote validation, duplicate rejection, scoring, fastest
audience, scoreboard, and result files. The space is only the question
creator and launch panel; it never reimplements voting logic.

## Build it: pick a prompt

You do not build this by hand. Paste one prompt into your Muse and it
reads these documents and builds the whole system, verifying each stage:

| Your UI language | Prompt |
|---|---|
| 繁體中文 (Traditional Chinese) | [`prompts/build-zh-TW.md`](prompts/build-zh-TW.md) |
| English | [`prompts/build-en.md`](prompts/build-en.md) |

The documents are in English either way; the prompt only decides the
language of the space UI (and of Muse's conversation with you).

## Document map

| Document | What it is | Who reads it |
|---|---|---|
| [`architecture.md`](architecture.md) | Components, data flows, and the platform constraints that shaped the design (egress proxy, tunnel screening pages, webview downloads, VM replacement) | Anyone evaluating or debugging the system |
| [`specification.md`](specification.md) | The contract: space actions, relay HTTP API, JSON hook-file formats, question-set schema, YAML/zip-bundle import/export mapping, asset store, tunnel link gate, security rules | The building agent; anyone changing a component |
| [`build-procedure.md`](build-procedure.md) | Step-by-step build from scratch with a verification checklist per stage, second-instance/test-isolation guidance, pitfalls table, and future-proofing guidance | The building agent |
| [`reference/`](reference/) | Proven baseline implementations of every script, service unit, and hook | The building agent (copy, then adapt) |
| [`prompts/`](prompts/) | Paste-ready build prompts (zh-TW / en) | The teacher |

## How it works in one paragraph

The space talks HTTP to a tiny **relay daemon** on `127.0.0.1:8100`. The
relay cannot open tunnels itself (under systemd it has no egress-proxy
credentials), so it records requests as JSON files; **Muse hooks** poll
those files and wake a Muse worker — which does have proxy access — to
launch the **Pinggy TCP tunnel** and the original **simple-ars engine**
(port 8000, the only port ever exposed), materializing any question
pictures/logo next to the session YAML (`tunnel/figures/questions/`,
`tunnel/logos/`) and link-gating the tunnel (`/api/healthz` + `/api/echo`) through the
public URL before publishing links. AI calls from the engine go to a
local **Muse AI bridge** (port 8200, OpenAI-compatible) that queues each
prompt for a Muse worker and returns its answer. On stop, the worker
generates the final report and Muse sends report + CSV zip to the
teacher's main chat, because the space webview blocks file downloads. See
[`architecture.md`](architecture.md) for the full picture and the reasons
behind each choice.

## Requirements and limits

- A Muse account whose VM can run Python 3.12, systemd user/system units,
  hooks, and fullstack spaces with localhost HTTP access from space
  actions. The build procedure verifies each assumption before relying on
  it.
- simple-ars **2.0.0** (presenter key box and wrong-key pause,
  `/present?q=<question id>` and iframe embedding, `multiple`,
  `word_cloud: false`, open-ended `[0, 0]`/`[R, 0]` timing,
  `ai_moderation`, run-folder question copies, math formulas, picture
  questions/options, zip bundles, healthz+echo self-test contract). Install from the git clone
  (`pip install -e ./simple-ars`). simple-ars is not on PyPI;
  always install from the git clone — never `pip install simple-ars`,
  which could fetch an unrelated package of the same name. Its
  dependencies include `latex2mathml` and `Pillow` (the engine renders
  formulas and shrinks/preloads pictures itself — the space and relay
  never resize images).
- Free Pinggy tunnels last **~60 minutes** and the URL changes each
  session. Pinggy Pro (persistent subdomain, HTTPS, no cap) is supported
  by the launcher if a token file exists, but is not required. The
  healthz+echo link gate runs the same verification on the Pro HTTPS
  URL; that Pro path is **untested live without a token** — see the
  build-procedure verification checklist.
- **Cloudflare named tunnel (optional later upgrade, like Pinggy Pro):**
  a from-scratch build assumes no domain, no Cloudflare account, and no
  named tunnel — it starts on free Pinggy and must not ask about one.
  Only if the teacher later sets up a named tunnel themselves and
  provides its config + credentials does the launcher switch: if
  `~/.cloudflared/simple-ars.yml` + its credentials file exist, the
  launcher uses that tunnel instead (`ARS_TUNNEL=auto|cloudflare|pinggy`
  overrides): fixed HTTPS address on port 443, no per-session permission
  cards after the first always-allow, no 60-minute cap, no screening
  page. cloudflared cannot start plainly in the Muse VM (the resolver
  refuses its SRV edge discovery and direct edge TCP is intercepted), so
  `reference/cf_tunnel.py` bridges both with a local DNS shim and an
  egress-proxy CONNECT forwarder — verified live 2026-12-14. Quick
  Tunnel cannot be created from the VM (registration API blocked).
  Use a tunnel just for Muse (running the same tunnel on the
  teacher's laptop too splits audience phones between connectors),
  ask only for the tunnel credentials JSON — never `cert.pem` — and
  point the yml's `credentials-file:` at `~/.cloudflared/<id>.json`
  in Muse, not the path from the teacher's computer.
- The free tunnel is a raw TCP tunnel, so audience traffic is plain
  **HTTP, unencrypted** (see architecture.md for why, and the trade-off).
- AI grouping and AI moderation through Muse update in steps of
  **~15–35 s** (vs. a few seconds for a hosted API); names show at
  once when AI moderation is off (the space default for school
  classes). Live word clouds update in bigger steps; the final pass
  on Stop still covers everything.
- Building takes a while. Approval cards (running the cloned code,
  tunnel requests) are batched into one short window at the start —
  stay present for that window and choose "always allow" / the
  widest scope offered; after that Muse builds and self-tests the
  whole system and asks for at most one phone test at the end.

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

## Provenance

Built and verified live on 2026-12-11/12; synced to simple-ars 1.5.0
(math, pictures, zip bundles) and 1.5.1 (link gate over the healthz+echo
self-test endpoints). Every constraint in
architecture.md was discovered by testing on a real Muse VM, not assumed.
The reference code is the code that ran those tests, with one cleanup: the
relay reference omits an earlier, abandoned Google Apps Script ingress
path, keeping only the tunnel/AI system documented here.
