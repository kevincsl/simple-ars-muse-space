# Build procedure: Simple-ARS on Muse Space

For the Muse agent building this system from scratch. Work stage by
stage; **verify each stage before building on it** (checklist at the
end of each stage). The reference implementations in `reference/` are
the proven baseline — copy them, then adapt paths/names as needed.
Read `architecture.md` first, especially the platform constraints:
most steps below exist because a simpler approach was tested and
failed.

Ask the teacher only when a real choice is needed (UI language is
already decided by which prompt they pasted). Everything else has a
sensible default below; state what you chose instead of asking.

**Approval cards — batch them into one concentrated window.**
User feedback: cards scattered across a long build are the worst
part. So: tell the teacher up front there will be **one short
window** (roughly the first stretch of the build) where approval
cards may appear — running the cloned repo's code, installing
packages, installing systemd units/hooks, and the first tunnel
requests — and ask them to stay present **for that window**, choosing
"always allow" / the widest scope offered each time. Front-load
every permission-heavy step into that window: clone + install,
services, hooks, and one tunnel start/stop, back to back, before
any long quiet work. Do **not** ask the teacher to test anything
preliminary mid-build; build the whole system, run every
self-test you can yourself, and ask for exactly **one** teacher
action at the very end (phone QR scan + vote) — or, if everything
self-verifies, simply hand over the finished system and let them
report back if something fails in real use. An unattended card can
pause the build or silently time out (both happened in test
builds); if one times out, report that leg as **unverified** — do
not retry silently, work around it without saying so, or claim it
passed. Prefer approaches that need **no new packages**: every
install is another approval that can stall the build.

## Stage 0 — Verify platform assumptions

Before writing anything, confirm on this VM:

- [ ] Python ≥ 3.12 available (`python3 --version`); simple-ars needs 3.12.
- [ ] Egress proxy env present in agent shells (`https_proxy` set).
- [ ] `systemctl` works and you can install units to
      `/etc/systemd/system/` (they will be wiped on VM replacement —
      that is expected; Stage 3 handles it).
- [ ] Hooks can be created/enabled, and a hook script can poll a
      file every 5 s and wake a worker.
- [ ] Fullstack space actions can HTTP to `127.0.0.1` (verify after
      Stage 5 with a status action; if blocked, stop and report —
      the architecture depends on it).
- [ ] `pdftoppm` available (scanned-PDF rendering for AI question generation).

If any assumption fails, adapt the mechanism while preserving the
contracts in `specification.md`, and tell the teacher what changed.

## Stage 1 — Clone simple-ars and install the venv

```bash
mkdir -p ~/workspace/ars-muse-space/{questions,runs,exports,backups,tunnel,assets}
cd ~/workspace/ars-muse-space
git clone https://github.com/samsonchen/simple-ars
python3 -m venv venv
./venv/bin/pip install -e ./simple-ars weasyprint
./venv/bin/simple-ars --version   # expect 2.0.0
```

simple-ars must be **2.0.0** (presenter key box/wrong-key pause,
`/present?q=<id>` and iframe embedding, `multiple`, `word_cloud: false`,
open-ended `[0, 0]`/`[R, 0]` timing, `ai_moderation`, run-folder
`questions/` copies, math formulas, picture questions/options, zip
bundles, healthz+echo self-test contract). Install from the git
clone as above. simple-ars is not on PyPI; always install from the
git clone — never `pip install simple-ars`, which could fetch an
unrelated package of the same name. If the clone is older, pull. Its dependencies
include `latex2mathml` (formula rendering) and `Pillow` (the engine
shrinks/preloads pictures) — they install with the package; verify
they import in the venv. `weasyprint` is for report PDF rendering
(VM Chrome cannot print — architecture.md).

Verify:
- [ ] `./venv/bin/simple-ars --check simple-ars/questions/sample.yaml`
      prints OK with 8 questions and 1 info page, no warnings
      (its final text question is the open-ended audience-questions
      item: `[0, 0]`, `word_cloud: false`, `multiple: true`). Likewise
      sample-pictures.yaml and sample-quiz.yaml check clean and
      import into the space with page/select-all intact.
- [ ] `./venv/bin/simple-ars-report --help` works.
- [ ] A scratch math set (`math: true`, a `$...$` formula) passes
      `--check`, and the same set with deliberately broken LaTeX
      **fails** `--check` (broken formulas are caught, not rendered
      raw). A scratch picture set (question `image:` +
      `figures/<stem>/` PNG beside the YAML) passes `--check` and
      prints its `pictures:` line.

## Stage 2 — Place the reference code

Copy from `reference/` into the canonical layout:

```
reference/relay.py            -> ~/workspace/ars-muse-space/relay/relay.py
reference/ars-relay.service   -> ~/workspace/ars-muse-space/relay/ars-relay.service
reference/launch_tunnel.py    -> ~/workspace/ars-muse-space/launch_tunnel.py
reference/tunnel_session.py   -> ~/workspace/ars-muse-space/tunnel_session.py
reference/proxy_connect.py    -> ~/workspace/ars-muse-space/proxy_connect.py
reference/muse_ai_bridge.py   -> ~/workspace/ars-muse-space/muse_ai_bridge.py
reference/muse-ai-bridge.service -> ~/workspace/ars-muse-space/muse-ai-bridge.service
reference/hooks/ars-*.sh      -> ~/hooks/scripts/
```

Edit the two `.service` files: replace `/home/USER` with the real
home directory. In `launch_tunnel.py`, set `DEFAULT_YAML` if you want
a different default question file (only used for manual runs).

Verify:
- [ ] **Kill patterns are instance-scoped**: `kill_existing()` (and
      any other cleanup) must not be able to match another
      instance's processes — patterns carry this instance's
      launcher path / `--port <engine-port>` /
      `0:localhost:<engine-port>`, or cleanup kills recorded
      PIDs/process groups from a pidfile. Bare `pkill -f` patterns
      (`simple_ars`, `launch_tunnel.py`, `a.pinggy.io`) are a
      defect: starting/stopping one instance would kill another
      instance's engine, launcher, and tunnel.
- [ ] `python3 -m py_compile` passes on every `.py` file.
- [ ] Relay smoke test on a spare port:
      `RELAY_PORT=18100 ./venv/bin/python relay/relay.py &` then
      `curl --noproxy '*' http://127.0.0.1:18100/healthz` → `{"ok": true}`;
      POST a small `/tunnel/request` and run
      `./venv/bin/simple-ars --check tunnel/questions.yaml` → OK.
      Also smoke the 1.5.0 surface: `POST /assets` a small PNG →
      `asset_ref`; `/bundle/export` a set using it → `kind: "zip"`
      whose listing is exactly `<stem>.yaml` +
      `figures/<stem>/<hash>.png`; `/bundle/import` that zip back →
      same set (same asset ref); `/yaml/import` of YAML referencing
      `figures/...` with no `assets` → 400 naming the missing
      picture. Kill the test instance.

## Stage 3 — systemd services + health hook

```bash
sudo cp relay/ars-relay.service muse-ai-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ars-relay muse-ai-bridge
curl --noproxy '*' http://127.0.0.1:8100/healthz   # {"ok": true}
curl --noproxy '*' http://127.0.0.1:8200/healthz   # {"ok": true}
```

Then create and enable the `ars-relay-health` hook (script +
prompt in `reference/hooks/HOOKS.md`). This is not optional: VM
replacement wipes `/etc/systemd/system/*.service`, and the health
hook is what reinstalls them from the workspace copies. Dry-run the
hook script first (healthy → silent), then enable.

Verify:
- [ ] Both healthz endpoints answer.
- [ ] `systemctl is-enabled ars-relay muse-ai-bridge` → enabled.
- [ ] Health hook enabled; dry-run silent while healthy.

## Stage 4 — Hooks

Create and enable all five hooks from `reference/hooks/HOOKS.md`
(script path, poll interval, worker prompt). Adapt the prompts'
language to the teacher's UI language where they produce
teacher-visible messages; keep the safety instructions verbatim in
substance (untrusted audience answers, silent routine grouping,
always notify on send-files).

Order matters little, but `ars-ai-bridge` must exist before the
first engine start or grouping calls will time out.

Parameterize every hook prompt for this instance — workdir paths,
relay/bridge ports, skill location, report-file prefix — instead
of leaving canonical-layout values hardcoded (see "Running a
second instance" below). The `ars-ai-bridge` prompt must state the
always-answer rule (specification.md §5): the worker always
writes `done/<id>.txt`, with a safe fallback on refusal.

Verify each hook: dry-run with no trigger present → silent.
- [ ] `ars-tunnel-request`, `ars-ai-bridge`, `ars-ai-questions`,
      `ars-send-files`, `ars-relay-health` all enabled.
- [ ] **Delivery target is the main chat**: `ars-send-files`
      delivers report + zip to the teacher's main chat, regardless
      of which chat is running this build, and delivered filenames
      carry this instance's prefix.

## Stage 5 — The Muse space

Create a fullstack space (name it in the UI language, e.g.
「ARS 即時投票」or "ARS Live Voting") implementing
`specification.md` §2:

- Question-set management with the full schema (§1) incl. **math
  toggle** (LaTeX `$...$` hint) and **picture uploads with
  thumbnails** (question image, per-option pictures incl.
  picture-only options, theme logo; PNG/JPEG/GIF (animated GIF sent as-is, keep well under 1 MB), logo also WebP/SVG;
  via relay `POST /assets`), validation, and **YAML/zip-bundle
  import/export** (import `.yaml` or `.zip` via relay
  `POST /bundle/import`, wrapping folder tolerated; export/send via
  `POST /bundle/export` / `POST /bundle/send` — plain YAML with no
  pictures/logo, upstream-layout zip otherwise; "Send YAML/ZIP to
  main chat" button, file attached in main chat by the send-files
  hook; Copy YAML via `POST /yaml/export`; no JSON import/export —
  internal storage/API stays JSON).
- Responsive workspace: phone/portrait-tablet fixed top tabs
  (Class / AI questions / Question sets / More), one area at a
  time, tap or horizontal swipe, in-progress tab markers and a
  compact bottom status summary; landscape tablet left rail +
  content; laptop/desktop one-screen dashboard. Switching areas
  preserves form input, selections, generating proposals, and
  running sessions.
- Start-class card + tunnel panel with 3 s status polling, a
  prominent Open-presenter-page button, AI-ready, elapsed session time (never an expiry countdown; Pinggy Pro has no fixed expiry),
  stop, send-files
  button labelled for the main chat (en: "Send to the main chat";
  zh-TW: 「傳到主聊天室」; success copy tells the teacher to check
  the main chat). A tunnel **link gate failure** shows the error +
  `link_gate` diagnosis and **no links** (links publish only after
  the public audience page verifies through the tunnel). Running
  panel shows the latency hint: AI
  grouping/AI moderation updates in ~15–35 s steps, placeholder
  names resolve on their own. Starting/stopping and AI-generating
  waiting panels show a large per-second elapsed timer,
  working/detecting state, last successful status-poll age,
  stage/round, and escalating long-wait guidance (class
  ~30/90 s; AI ~60/180/300 s, never auto-discard), with a stable
  fixed-height skeleton, tabular numerals, and no animation that
  ghosts, overlaps, rewraps, or changes card height; failed
  polls show automatic retry while the timer continues.
- **No joining information in the space:** do not render an audience QR code or join code in the running panel, and do not
  return code or audience QR data from `tunnelstatus` (the presenter
  phone QR link, 1.7.1, is allowed and required — not audience QR).
  Do show clickable presenter, presenter-phone-QR and
  audience URLs as secondary text links for copying/sharing. The
  panel's job is to
  send the teacher to the original presenter page, whose first page
  shows the QR/code and, in named sessions, joined audience members in real time (anonymous sessions show just QR/code).
- AI panel: create/modify mode selector (modify = pick an existing
  set), prompt textarea, ≤4 image/PDF attachments with previews and
  size limits in both modes, generate-proposal button, status
  polling, and a proposal review panel (round, summary + every
  question, **picture thumbnails + math badge**) with Accept/Reject
  and a revise-again prompt +
  attachments box. Mode/target selection sticks (locked, restored
  on reload) until final Accept; revision rounds base on the
  current proposal and repeat without limit; nothing applied before
  Accept; modify replaces the target set in place keeping its id.
- Relay base `http://127.0.0.1:8100` hardcoded. No settings page,
  no Apps Script anything, no in-space presenter screen, no blob
  download buttons.
- Do **not** seed a sample set, and never auto-create one on first
  open: a fresh space opens with zero sets so the welcome card
  offering the sample sets is what the teacher sees first (a seeded
  set would hide the card, and the teacher would never know the
  samples exist). Test sets created during the build are deleted
  before handover (Stage 7) for the same reason.

**Back up question sets before every later space edit**
(`backups/sets-<date>.json`) and verify contents after — a space
edit once wiped the sets table despite a success report.

Verify:
- [ ] Space status action reaches the relay (proves space runtime →
      localhost HTTP works).
- [ ] Create/edit a set exercising every field; export YAML →
      `simple-ars --check` clean → re-import → export again:
      identical YAML (answer 1-based in YAML / 0-based internal,
      `time_limit` scalar vs `[read, answer]`, theme block).
      Import a repo sample YAML too (e.g. `questions/sample.yaml`),
      including an answer given as option text if available.
- [ ] **Math round-trip**: set with `math: true` + LaTeX formulas
      exports YAML with `math: true`, passes `--check`, re-imports
      with `math` and formulas intact; broken LaTeX is caught by
      `--check` (Stage 1 check), not silently dropped.
- [ ] **Picture zip round-trip**: set with a question picture, an
      option picture (incl. one picture-only option), and a logo →
      export is `kind: "zip"` with exactly the upstream layout
      (root `<stem>.yaml` + `figures/<stem>/...` + `logos/...`, no
      manifest/extra entries) → unzip elsewhere and `--check` the
      YAML there (clean, `pictures:` line) → import the zip back
      (also with a single wrapping folder) → same pictures/logo,
      same asset refs → export again: same layout. Importing the
      bundle's `.yaml` alone fails with a clear error naming the
      missing pictures.
- [ ] **Exported/stored field types match the schema**, not just
      round-trip equality: `sortAnswers` is a string (`""`, never
      `false`/`null`), `answer` integer, list of integers
      (select-all) or null, `multiple`/`wordCloud` booleans, `text` string
      (info pages), `readTimeSec` integer-or-null,
      `hideResults`/`math` boolean, `image`/`theme.logo` string,
      `optionImages` parallel string array.
- [ ] **2.0.0 field round trip**: `aiModeration`, select-all choice
      (`multiple`, list answer), text several-answers (`multiple`),
      answer list (`wordCloud: false`), open-ended `[0, 0]` and
      `[R, 0]` timing, and info pages export to YAML
      (`ai_moderation`, `multiple: true`, `word_cloud: false`,
      `time_limit: [0, 0]`/`[R, 0]`, `type: page`), pass `--check`,
      and import back unchanged. Legacy YAML (`name_check`,
      `select: many`) imports with migration warnings and re-exports
      only the new keys.
- [ ] Responsive layout checked at phone, portrait-tablet,
      landscape-tablet, and laptop widths: tabs/rail/dashboard as
      specified, no horizontal overflow or overlapping text,
      area switching preserves input, in-progress markers show,
      and waiting-panel height is stable while timer text changes.
- [ ] Running panel contains no audience QR code or join code, but does show clickable presenter, presenter-phone-QR and audience URLs for sharing; open `presenter_qr_url` and confirm a QR code page loads;
      its primary action opens the original presenter page, and the
      presenter first page shows QR/code plus, for the party sample (named, added through the welcome card), joined audience.
- [ ] Validation blocks: non-4-digit code, scoreboard + anonymous.

## Stage 6 — make-ars-questions skill

**Check first whether `~/workspace/custom-skills/make-ars-questions`
already exists** (a previous/production instance's adapted skill).
If it does, **do not overwrite it**: either merge this instance's
adaptation into it (only with the teacher's existing setup kept
working), or skip the custom-skill install and point the
`ars-ai-questions` hook at this instance's repo copy
(`<workdir>/simple-ars/.claude/skills/make-ars-questions/SKILL.md`).
Blindly copying over an existing skill broke nothing in test
builds only because both builders caught it. Whichever location
you choose, the hook prompt's skill path and relay port are
instance parameters — set them to this instance's values.

If no custom skill exists, install the repo's skill and append the
Muse adaptation:

```bash
cp -r simple-ars/.claude/skills/make-ars-questions ~/workspace/custom-skills/
```

Append to its `SKILL.md` an adaptation section stating: the
question creator is the ARS space; the five settings (audience/AI
check, language, look, timing, particular topics) map to space set/question fields (`aiModeration`, `multiple`, `wordCloud`, `readTimeSec`/`timeLimitSec`); write YAML under `~/workspace/ars-muse-space/questions/`
and run `venv/bin/simple-ars --check` until clean; closing
instructions point to the space tunnel button, not laptop commands.
The adaptation must also carry the **1.5.0 math/picture rules** (an
older skill copy may predate them): formulas → top-level
`math: true`, LaTeX `$...$` in single-quoted/unquoted values, never
double quotes (`\$` = literal dollar), `--check` until clean and
report rather than drop formulas if `--check` rejects `math`;
pictures are question `image:` / option `{image}` / `{text, image}`
(PNG/JPEG/GIF, never on scoreboard, picture-only answer by number),
files under `questions/figures/<stem>/` referenced as
`figures/<stem>/<file>` (no resizing — the engine shrinks/preloads),
and for AI-panel proposals each embedded picture is uploaded via
relay `POST /assets` and returned in the `assets: [{path,
asset_ref}]` mapping (attachments are source material first — embed
only when asked or the figure clearly is the question image;
revision rounds preserve untouched assets). Chat-request sets with
pictures import via the zip bundle layout, not bare YAML.
**The adaptation must distinguish the two entry points, because the
AI-panel worker reads this same skill file:** importing straight
away (after the teacher agrees to the summary in chat, import via
the space `importset` action and verify with `listsets`) is for
**chat requests only**. Requests from the space's AI panel
(`ai-request.json` jobs) must return a **proposal only** via relay
`/ai/status` and never import/apply/modify any set — the teacher
previews and accepts/rejects or sends revision rounds in the space
first. State explicitly that the proposal-only rule overrides the
chat import step whenever both seem to apply. (Exact text used in
the reference build is summarized in HOOKS.md's ars-ai-questions
prompt; the in-space AI panel uses describe-it mode, chat use can
use the full five-settings flow.)

Verify:
- [ ] Skill is discoverable (or the hook reads the repo copy); a
      chat request like "make me a quiz about X" follows the
      skill flow. Any pre-existing custom skill is intact.

## Stage 7 — End-to-end verification (do all of these live)

Verify the **final user-facing surface**, not just the backend:
files existing on disk is not delivery, and a presenter link in
panel data is not an opened presenter lobby. If an approval card times out during any leg
(e.g. sending requests to the tunnel URL), report that leg as
unverified rather than substituting a local-only check silently.

0. **Welcome card Add**: with zero sets, confirm the welcome card
   shows, press "Add the samples" / 「加入範例」, and check the
   report: every sample of the build language added, `skipped`
   empty, `failed` empty. Press Add again (or re-call
   `POST /samples/add` with the imported titles): all skipped by
   title, none duplicated. Failure path: point the relay at a
   clone missing one sample picture (or rename one sample file
   temporarily) and confirm the failed sample is named, the
   buttons stay for retry, and retrying after restoring it adds
   it. Use the party sample (named) for the session tests below;
   step 9 deletes all samples again before handover.
**Launcher rules (Samson, 2026-12-15):** (1) Delayed-parallel
start when the public URL is known upfront (Cloudflare named
tunnel fixed hostname; Pinggy Pro parallel start is not
implemented): start the tunnel, then the engine ~8 s later with
`--public-url https://<hostname>`, so it boots while the tunnel
registers through the egress proxy (~10–30 s) without expiring the
engine's own 30 s `--public-url` self-test window (a false
"Public URL not reachable" presenter warning otherwise). Free
Pinggy cannot: its URL exists only after the tunnel starts and the
engine needs it for `--public-url`, so it stays tunnel-then-engine.
(2) No engine version check in any tunnel mode: the launcher
always sets `SIMPLE_ARS_NO_UPDATE_CHECK=1`.

1. **Tunnel start + link gate pass**: from the space, start the
   party sample (named, added through the welcome card). Expect `running` in ~25–60 s (free Pinggy; a Cloudflare named tunnel is faster but edge registration through the VM egress proxy still takes ~10–30 s, so do not promise ~5 s — the launcher starts the engine in parallel with cloudflared registration since the hostname is known upfront; link gate budget ~90 s
   worst case) with a presenter-page button and `ai_ready: true`,
   with no audience QR/join code in the space panel (presenter phone
   QR link shown) and clickable
   presenter/audience URLs shown only as secondary links. Confirm in
   `tunnel/session.log`/status that the **link gate passed**
   (`mode: "ok"`, engine `version` recorded, echo round-trip ok —
   `GET /api/healthz` + `POST /api/echo` through the public tunnel
   URL, 1.5.1+ contract) *before* links were published, and that the
   log carries
   no join code/presenter key in link gate lines. If the presenter
   URL contains `dashboard.pinggy.io`, the URL regex regressed —
   see pitfalls. If a Muse permission card appears while the
   session starts, approve it (widest scope / always allow when
   offered): free Pinggy tunnels get a new host:port each session,
   so network permission is asked again, and an unanswered card
   stalls the start until it times out. (Pinggy Pro / Cloudflare
   named tunnel: fixed address, approve once with always-allow.)
   The space's starting panel must say so, choosing its wording by
   the relay-reported `tunnel_mode`/`tunnel_hostname`
   (specification.md, starting panel).
1b. **Link gate simulated failure**: force the link gate to fail
   (e.g. temporarily point the launcher's link gate at a dead
   URL/port, or stub `/api/echo` to return a wrong nonce for the
   `no_post` mode)
   and start a session. Expect retries/rebuilds capped at 3 attempts
   within ~90 s, then status `error` with the `link_gate` diagnosis,
   **no presenter/audience links** in status or space, and the space
   showing the link gate error copy. Restore the launcher and
   confirm a normal start passes again. (Pinggy **Pro HTTPS** runs
   the same verification, but without a Pro token that path is
   **untested live** — report it as unverified, never as passed.
   A configured **Cloudflare named tunnel** (optional later upgrade
   only — never part of the from-scratch build, never asked about at
   build time; the teacher provides it if they want it, like Pinggy
   Pro) runs the same link gate
   on its fixed hostname and was verified live 2026-12-14. Setup:
   the teacher's domain on Cloudflare DNS and a named tunnel routed
   to `http://127.0.0.1:<engine port>` — recommend a tunnel **just
   for Muse**: if the same tunnel also runs on the teacher's laptop
   during a Muse class, Cloudflare splits audience phones between
   the two connectors. Ask only for the tunnel credentials JSON
   (600, secure entry, never chat) — **never ask for `cert.pem`**,
   which can create/delete tunnels and DNS records. Save credentials
   at `~/.cloudflared/<tunnel-id>.json` and the config as
   `~/.cloudflared/simple-ars.yml`, changing its `credentials-file:`
   path from the teacher's computer path (e.g.
   `/Users/<name>/.cloudflared/<id>.json`) to the Muse location
   `~/.cloudflared/<id>.json` (the launcher also resolves the same
   filename under `~/.cloudflared/` and `--check` says why Cloudflare
   was skipped). Install cloudflared from
   https://github.com/cloudflare/cloudflared/releases (linux-amd64
   binary; verified with 2026.12.0) into `~/.local/bin/cloudflared`.)
2. **Presenter lobby + phone QR scan + vote**: also open the
   presenter phone QR link from the running panel, scan its QR code
   with the phone, and confirm the presenter page opens on the phone
   (held sideways). Then open the presenter
   page from the space, scan the QR **shown on its first page** with
   a real phone camera, confirm the joined audience member appears there in
   real time (the party sample is named; anonymous sessions show just
   QR/code on the presenter first page), and vote from the phone on
   a choice question
   and a text question. Confirm counts, fastest, scoreboard in
   the original presenter UI, and no screening page on the phone.
   (Scripted/local votes supplement this; they do not replace it.
   If no phone is available, say so and mark this leg partial.)
2b. **Presenter access + static caching**: open `/present` without a
   key and confirm only the key box shows; `/present/qr`,
   `/present/page-pic/...`, and `/api/presenter/*` without a key
   return 403. Confirm wrong-key pause behavior is documented as
   `429` + `Retry-After: 60` (do not hammer a live class to test it).
   The relay must not proxy presenter traffic; Cloudflare connects
   directly to the engine. If a launcher key is set via
   `SIMPLE_ARS_PRESENTER_KEY`, it must be 4–200 printable ASCII
   keyboard characters with no spaces. Check `/present?q=<id>` and
   iframe embedding only as engine features; the space neither
   displays nor stores the key. Fetch a `/static/*` file and confirm
   `Cache-Control: no-cache` + ETag survive unchanged.
3. **AI grouping**: submit several synonymous text answers
   (e.g. math / Maths / 音樂 / music). Expect merged terms +
   themes within ~15–35 s, placeholder names resolving on
   their own.
4. **Stop + report**: stop from the space. Expect the run folder to contain `questions/` + `run.lock`
   (same-second `-2` suffix accepted), the recursive results zip to
   include `questions/` and exclude `.ars-reported`, and report PDF +
   CSV zip to **arrive in the main chat** within ~1 min (check
   the chat, not just `exports/`), status back to idle, engine
   port free.
4b. **Empty session**: start a session, cast no votes, stop it.
   Expect zip only, `report: null` with
   `report_skipped_reason: "no votes recorded"`, and a plain
   no-votes message in the main chat — not a "missing PDF"
   error. Verify this path now, not in production.
5. **AI create proposal + revision (prompt)**: generate a small set
   from a prompt; expect a reviewable proposal (`--check`-clean)
   that is **not** yet in the set list, with create mode stuck.
   Send a revision prompt and confirm round 2 revises the proposal
   (still not applied). Also confirm a failed revision round keeps
   the previous proposal previewable/acceptable with mode/target
   still locked (error status carries `preserved_proposal`).
   Reject and confirm nothing was created; generate again and
   Accept, confirming the new set appears.
6. **AI modify proposal (PDF/image)**: pick an existing (temporary)
   set, prompt a specific change with an uploaded PDF or image;
   expect a proposal preview with a change summary, original set
   unchanged before Accept, and after Accept the same set id with
   only the requested change applied.
6b. **Math set end to end**: create (or AI-generate, item 6c) a
   `math: true` set with LaTeX formulas; export → `--check` clean →
   re-import round-trip; start a tunnel session and confirm formulas
   render on presenter + phone audience pages (not raw `$...$`).
6c. **AI math proposal**: prompt the AI panel for a formula quiz;
   expect a proposal with `math: true`, math badge in the preview,
   `--check`-clean LaTeX; Accept and confirm the set kept `math`.
6d. **Picture session + AI picture modify proposal**: start a tunnel
   session from a set with question/option pictures (and logo);
   confirm pictures render on presenter + phone (engine-shrunk,
   next-question preload) and the relay materialized
   `tunnel/figures/questions/` + `tunnel/logos/`. Then AI-modify a
   temporary picture set (prompt + attached figure to embed): expect
   the proposal to carry `assets` for every `figures/...` path,
   thumbnails in the preview, untouched pictures preserved across a
   revision round, and Accept applying pictures with the same set
   id. Also confirm an attached slide/worksheet is *not* embedded
   when the prompt only asks questions about it.
7. **Send-files resend + bundle send**: press the space's
   「傳到主聊天室」 / "Send to the main chat" button; files arrive
   again **in the main chat**, and the success copy points there.
   Send a no-picture set (arrives as `.yaml`) and a picture set
   (arrives as `.zip` in the upstream layout) via send-to-main-chat;
   each arrives **once**, described as a question set (never as
   class results; `notify.json` carries `bundle`+`kind` only, no
   legacy `export` alias).
8. **Health hook**: `sudo systemctl stop muse-ai-bridge`, wait for
   the health poll (or run the hook), confirm repair. (Mind the
   1-hour wake cooldown when testing repeatedly.)

9. **Clean handover**: delete every question set the build/test
   generated (seed, E2E, AI-accepted test sets — all of them),
   verify the set list is empty, and confirm the welcome card
   offering the sample sets is what the teacher sees on first
   open. A leftover set hides the card and the teacher never
   learns the samples exist.

Report results to the teacher honestly, including anything that
could only be verified partially (e.g. phone join).

## Updating simple-ars in Muse

The engine's start-up update check is disabled in Muse (its
raw.githubusercontent.com fetch raises a task-scoped-only permission
card on every class start), so no update notice appears. When a new
simple-ars version is announced, update between classes — **never
during a class**:

```bash
git -C simple-ars pull
./venv/bin/pip install -e ./simple-ars
./venv/bin/simple-ars --version   # expect the new version
sudo systemctl restart ars-relay  # GET /version caches the version
```

The reinstall matters: an editable install records the version (and
dependencies) at install time, so after a plain `git pull` the
engine still reports the old version and new dependencies are
missing. If the update
changes question-file format or behavior, re-run the Stage 7 test
checklist before the next class.

## Running a second instance / test isolation

A second instance (practice, test, another language) can run
beside an existing one on the same VM — two test builds proved
it — but isolation must be designed, not improvised by
search-and-replace. **Before starting**, fix every parameter
below, choosing unused ports (check what is already listening;
if 18xxx is taken, use e.g. 28xxx), and propagate the values
through code, units, hook prompts, and the space together:

| Parameter | Default instance | Second instance (example) |
|---|---|---|
| Workdir | `~/workspace/ars-muse-space/` | `~/workspace/ars-test-en/` |
| Engine / relay / bridge ports | 8000 / 8100 / 8200 | 18000 / 18100 / 18200 — set `ENGINE_PORT`, `RELAY_PORT`, and `BRIDGE_PORT` (bridge also accepts `MUSE_AI_BRIDGE_PORT`) in every worker/hook/service environment; reference `launch_tunnel.py` and `tunnel_session.py` read them, with the default-instance ports as fallbacks |
| Hook-ID prefix | `ars-` | `ars-test-en-` |
| systemd unit names | `ars-relay`, `muse-ai-bridge` | `ars-relay-test-en`, `muse-ai-bridge-test-en` |
| Space name | 「ARS 即時投票」 / "ARS Live Voting" | a distinct name, e.g. "ARS-on-muse-space-en" |
| Report-file prefix (delivered names) | `ars-` | `ars-test-en-` |
| Skill location | `~/workspace/custom-skills/make-ars-questions/` | repo copy inside the instance workdir (never overwrite the existing custom skill) |
| Delivery chat | teacher's main chat | teacher's main chat (same rule; say so in the space copy) |

Non-negotiables for the second instance:

- **Process cleanup scoped to the instance** (Stage 2 check):
  starting/stopping either instance must never kill the other's
  launcher, engine, or tunnel.
- Hook scripts/prompts, service units, worker environment
  (`ENGINE_PORT`/`RELAY_PORT`/`BRIDGE_PORT`), and the space's hardcoded
  relay URL all use the new ports/paths; health hook watches the
  new healthz endpoints and reinstalls the new unit names.
- Pinggy free tier allows **1 concurrent tunnel**: two instances
  cannot run live classes at the same time on free tunnels.

Grep checklist — after adaptation, search the new instance's
code, units, and hook prompts for leftover default values; every
hit must be either replaced or a deliberate, documented default:

```bash
grep -rnE '8000|8100|8200|ars-muse-space' \
  <workdir> ~/hooks/scripts/<prefix>*
```

Also grep for the default unit names, hook IDs, space name, and
skill path. Then run Stage 7 for the new instance **and** confirm
the existing instance is untouched (its healthz endpoints still
answer, its sets and skill unchanged).

## Pitfalls table

| Symptom | Cause | Fix |
|---|---|---|
| Cloudflare Quick Tunnel TLS/403 errors | Egress proxy blocks `api.trycloudflare.com` | Expected. Use Pinggy; don't retry Cloudflare |
| Audience sees a Pinggy warning page | Free **HTTP** tunnel screening | Use raw TCP tunnel `tcp@a.pinggy.io` (launcher default). `X-Pinggy-No-Screen` cannot fix it for phones |
| Presenter link goes to `dashboard.pinggy.io` | URL regex matched SSH banner | Require `tcp://host:port` or `*.pinggy.link/net` |
| Tunnel launch fails from daemon/cron | No proxy credentials under systemd | Launch only from hook-woken workers; never store proxy creds in files |
| `nc -x` ProxyCommand fails | OpenBSD nc rejects proxy auth | Use `proxy_connect.py` (reads env, creds never in argv) |
| Relay/bridge "service not found" | VM replacement wiped units | Health hook reinstalls from workspace copies; check hook enabled |
| Download button does nothing | Space webview blocks blob downloads | Deliver files to the main chat (send-files flow) |
| Report is HTML, no PDF | VM Chrome can't print headless | WeasyPrint render in `tunnel_session.make_report` |
| AI grouping raw / `ai_available` stuck | Bridge down, hook missing, or simple-ars < 1.2.1 NO_PROXY crash | Check `:8200/healthz`, `ars-ai-bridge` hook, engine version; clean `NO_PROXY` |
| Grouping call cancelled | Presenter moved on during ~7–17 s AI latency | Normal; final Stop pass covers all answers |
| Session dies mid-class at ~60 min | Free Pinggy cap | Restart session (new URL/code), or Pinggy Pro token |
| Question sets vanished after space edit | Builder migration bug | Restore from `backups/sets-*.json`; always back up before edits |
| Duplicate file delivery in main chat | notify.json rewritten / hook refired | Harmless; hooks wake once per mtime — check for double writes if frequent |
| Engine port 8000 in use | Previous session not killed | `tunnel_session.kill_existing()` cleans up **this instance's** launcher/engine/ssh only (instance-scoped patterns or pidfile — never bare `pkill -f simple_ars`, which kills other instances); check for orphans |
| Starting/stopping one instance kills another | Kill patterns not instance-scoped | Scope patterns to launcher path / engine port, or kill by recorded PID (Stage 2 check) |
| No report PDF, zip only | Empty / no-vote session (normal) | Expected: `report: null` + `report_skipped_reason`; delivery message says no votes plainly. If votes existed, check `tunnel/report.log` |
| Teacher stays in space and misses the joining audience | Space duplicated QR/code | Remove QR/code from the space (clickable URLs for sharing are fine); make Open presenter page the primary running-panel action so the original presenter lobby is used |
| Blank audience page on audience phones | Tunnel/page delivery failure (cause unknown) | Link gate should have caught it before publishing links: check `link_gate` in status + `tunnel/session.log` (mode ok/no_post/none, version, echo result); `no_post` = GET reaches the engine but vote POSTs may not — check the tunnel/proxy; if the link gate passed (`ok`) but phones still blank, record phone/browser details — do not disable the link gate |
| Session start ends in error, no links | Link gate failed all ≤3 attempts within ~90 s | Expected failure mode, not dead links: read the `link_gate` mode (`none` = tunnel unreachable, `no_post` = POST blocked/rewritten), fix tunnel/engine cause, start again |
| Import error naming missing picture files | Plain `.yaml` imported without its pictures | Import the `.zip` bundle (`<stem>.yaml` + `figures/<stem>/...` + `logos/...`) instead; never silently drop pictures |
| Zip bundle rejected / pictures missing after import | Wrong layout (extra manifest, YAML not at root or in one wrapping folder, pictures outside `figures/<stem>/`/`logos/`), non-PNG/JPEG/GIF picture, oversize file | Re-export in exactly the upstream layout; check the 400 error — it names the problem file |
| Formulas show as raw `$...$` or `--check` rejects the set | `math: true` missing, or LaTeX in double-quoted YAML mangling backslashes, or broken LaTeX | Set the math toggle / `math: true`; single-quoted/unquoted `$...$` values, `\$` for a literal dollar; fix LaTeX until `--check` is clean — never drop formulas silently |
| AI proposal preview errors / dangling `figures/...` | Worker returned `proposal_yaml` without a matching `assets` entry (or didn't upload via `POST /assets`) | Worker contract violation (HOOKS.md hook 3): every `figures/...` path needs an `assets` entry; revision rounds preserve untouched assets |
| Grouping hangs ~280 s, stale `ai-bridge/pending/` file | Worker refused and wrote no answer | Always-answer contract + safe fallback; bridge stale sweep log-and-drop + 504 (specification.md §5) |
| Presenter key box appears instead of lobby | `/present` opened without key (2.0.0 behavior) | Use the teacher presenter link/QR; do not store the key in the space |
| Wrong presenter keys pause checks | 8 wrong keys/visitor or 40 total in 10 min | Wait for `429` `Retry-After: 60`; relay must not proxy presenter traffic or must pass `CF-Connecting-IP` + preserve 429 |
| Stale presenter/audience scripts | Relay/tunnel cached or rewrote `/static/*` headers | Preserve `Cache-Control: no-cache` + ETag; never cache static responses |
| Report lands in the wrong chat | Hook delivery chat unspecified | Always the teacher's main chat; button/hint/success copy says main chat (Stage 4 check) |
| Build/test leg stalls silently | Approval card timed out unattended | Teacher stays present; report the leg unverified, don't claim success |

## Future-proofing / version drift

Muse's platform (hooks, spaces, systemd handling, proxy, webview)
will change. This system was built against the platform as observed
on 2026-12-11/12. Treat the pieces as follows:

- **Contracts are stable, mechanisms are replaceable.**
  `specification.md` (space actions, relay API, JSON hook files,
  YAML set import/export + schema mapping, security rules) is
  the architecture. The reference code
  in `reference/` is a **proven baseline, not a frozen
  requirement**: copy it to get a working system fast, then adapt
  freely where the platform now offers something better.
- **Re-verify assumptions before building on them.** Stage 0 and
  the per-stage checklists exist for this. In particular re-test:
  tunnel service reachability through the proxy, Pinggy screening
  behavior, space→localhost HTTP, webview download behavior, VM
  replacement effects on systemd, and hook wake semantics. A
  constraint that no longer holds should simplify the design, not
  be cargo-culted.
- **Prefer platform-native features when they supersede a
  workaround.** Examples: if spaces gain native file download,
  restore download buttons and retire chat delivery; if Muse
  gains native public ingress/tunnelling, replace Pinggy; if hooks
  gain richer triggers, replace mtime polling; if simple-ars gains
  a native Muse AI provider, retire the bridge. Keep the
  specification contracts so components can be swapped one at a
  time. (The tunnel link gate is a workaround for blank-page
  reports: if a native ingress ever guarantees delivery, retire the
  rebuild loop but keep publish-only-after-verify.)
- **Track upstream simple-ars.** The system depends on: `--ai
  openai` with `SIMPLE_ARS_AI_*` env vars, `--public-url`,
  presenter/audience log lines (`Presenter Remote:`, `Audience:`,
  `Code:`, `AI grouping ready`) parsed by `tunnel_session.py`, YAML
  schema (incl. `math: true`, picture `image:`/option pictures, and
  the zip-bundle layout `<stem>.yaml` + `figures/<stem>/...` +
  `logos/...`), `--check` behavior (LaTeX validation, `pictures:`
  line), the fixed self-test contract (`GET /api/healthz` +
  `POST /api/echo`, `docs/for-ai-agents.md` — stable by design, never
  scrape audience-page markup), and `simple-ars-report`. If log
  wording, flags, schema, or bundle layout change, update the
  parser/launcher/relay and re-run Stage 7. Pin the tested version
  (2.0.0) in your report to the teacher.
- **When something breaks after a platform upgrade**, check in
  this order: healthz endpoints → hook enablement/logs → relay
  status files → `tunnel/session.log` → space action errors. Most
  failures announce which layer changed.
