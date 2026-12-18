# simple_ars — Product Plan

Status: approved for implementation, 2026-12-02
Owner: Samson
Implementer: Claude Code
Related: [design-plan.md](design-plan.md) · [decisions.md](decisions.md) · [tunnel-setup.md](tunnel-setup.md) · [questions.sample.yaml](questions.sample.yaml)

## 1. Why

Commercial audience response systems (Vevox, Wooclap, Slido, Mentimeter) cost more than a speaker who gives a few talks and meetups a year should pay, and they carry far more features than needed. simple_ars is a small, self-hosted replacement with two features:

1. **Real-time polling** for multiple-choice questions.
2. **Live word clouds with AI grouping** for short open-text questions. Answers that mean the same thing, in English or Chinese, are merged into one entry.

It runs on the presenter's laptop and is exposed to the audience's phones through a free tunnel. The first real use is the NDHU CSIE seminar on 2026-12-04 (English talk, about 80 students). Later uses include Mandarin talks and claude.formosa meetups. Other speakers should be able to clone the repo and run it with no accounts beyond Claude Code.

## 2. Goals and non-goals

### Goals

- One command starts everything: the server, the tunnel, and the AI check. It prints one presenter URL.
- Up to about 100 audience phones per session, with no login and no app install.
- One question file controls the content and the order of questions.
- The presenter controls are hard to misuse during a live talk.
- Results are kept after the talk (JSONL + CSV).
- Costs nothing to run: no paid tunnel, no cloud database, no domain required.

### Non-goals

- More than about 100 concurrent participants.
- Accounts, authentication of the audience, or strong anti-fraud. One vote per phone is enforced by cookie only. See §5.4.
- Showing results on audience phones (except a guest's own result on a quiz question, added 2026-12-08; see decisions.md Q35).
- Q&A upvoting, surveys, or slide integration. (Keyboard and clicker control was a non-goal until 2026-12-17; see decisions.md Q17.)
- Editing questions from the web UI. The YAML file is the only source of truth.
- Hosting on AWS, Supabase, or any other cloud service.

## 3. Users

| User | Device | What they need |
|---|---|---|
| **Presenter** | Laptop connected to the projector. Browser full-screen. | Show a question with the join QR code, open and close voting, see live results, move between questions without mistakes. |
| **Audience member** | Own phone, usually on campus Wi-Fi or 4G/5G. Opened from a camera QR scan, LINE, or a typed URL. | Answer the current question in a few seconds. Move to the next question without scanning again. |
| **Question author** | Text editor or Claude Code. | Write and reorder questions in one file, including during the talk. |

## 4. User stories

### Presenter

- P1. I run `uv run simple-ars questions.yaml` and get one presenter URL. I open it on the projector.
- P2. The presenter screen shows the first question with the QR code, the session code, the question text, the options (for choice questions), and a **[Start Vote]** button.
- P3. Before voting, I can go **[Previous]** or **[Next]** if I'm on the wrong question.
- P4. When I press **[Start Vote]**, the screen shows the question and live results. Prev and Next disappear. Only **[Stop Vote]** is available.
- P5. When I press **[Stop Vote]**, voting closes. The final results stay on screen. I see **[Clear Vote]**, **[Previous]**, and **[Next]**.
- P6. **[Clear Vote]** needs a second tap. It returns the same question to its initial state, and everyone can vote again.
- P7. ~~If I leave a question and come back later, it starts fresh, and everyone can vote again.~~ Changed 2026-12-17 (decisions.md Q62): if I leave a question and come back later, it shows its last round as I left it. [Clear Vote] starts a fresh round.
- P8. For a question marked `hide_results: true`, I see only the response count while voting. The chart appears after **[Stop Vote]**.
- P9. For open-text questions, I see a word cloud on the left and AI categories with counts on the right. Raw answers stay hidden unless I press **[Show answers]**. I can click a word in the cloud to hide it.
- P10. If I edit and save the question file during the talk, the changes appear without a restart, and I stay on the question I'm on.
- P11. If the server or laptop restarts, the run's results are still on disk: `simple-ars-report` finishes them. (Until 1.10.x a restart could also resume the run; removed in 2.0.0, decisions.md Q66.)

### Audience

- A1. I scan the QR code on the screen and land on the presenter's current question. There is no login and no install.
- A2. Alternatively, I open the base URL, type the 4-digit session code, and land on the presenter's current question (or wait on the landing page while the presenter is on the title page).
- A3. Before voting opens, I see the question and "Waiting for the presenter to open voting".
- A4. When voting opens (my page updates by itself), I pick one option or type up to 140 characters, then press **[Send]**.
- A5. After sending, I see "Vote received". I can't vote again on this question until the presenter clears it or comes back to it later.
- A6. When the presenter moves to another question, my page moves to it by itself and waits for voting to open. (Changed 2026-12-02; this was a [Go to current question →] button.)
- A7. I never see results on my phone, except my own result on a quiz question (a choice question with a correct answer) after Stop: right or wrong, the right answer and my time. Never counts or other people's answers.
- A8. If my browser blocks cookies and storage, I see a short message saying I need to allow cookies to vote.

### Question author

- Q1. I write one YAML file with a list of questions. List order is the presentation order.
- Q2. One 4-digit session code for the whole talk (top-level `code`), shown with the QR code on every screen. Questions have no codes of their own. Without a `code` in the file, a random one is made up at start.
- Q3. If I save a broken file during the talk, the presenter screen shows a warning and keeps using the last valid version.

## 5. Functional requirements

### 5.1 Question file

- Format: YAML, UTF-8, one file per run. Path given on the command line. Schema in [design-plan.md §5](design-plan.md#5-question-file).
- Top level: `title` (optional), `language` (`en` | `zh-TW` | `bilingual`, default `bilingual`), `questions` (list).
- Per question: `id` (required, unique, slug-like), `type` (`choice` | `text`), `title` (required), `subtitle` (optional, e.g. the 中文 line), `options` (2–8 strings, choice only), `hide_results` (optional, default `false`), `cloud_language` (optional, text only, overrides `language` for AI labels).
- The file is checked at startup. Errors stop startup with a clear message that includes the line or question id.
- Hot reload: the server checks the file's modification time every second. A valid new version replaces the old one. The presenter stays on the same question `id`. If that question was removed, the presenter moves to the question now at the same position (or the last one), and the current session ends. An invalid version is ignored and a warning banner shows on the presenter screen until a valid version is saved.
- Simplified Chinese is never generated by the system. Question text is shown exactly as written.

### 5.2 Presenter screen states

Each question, while the presenter is on it, is in one of three states:

| State | Shows | Buttons |
|---|---|---|
| **Idle** | QR code (large), session code, join URL text, question, options preview | [Start Vote] · [Previous] · [Next] |
| **Voting** | Question, live results (or count only if `hide_results`), response count, QR code + session code in a right-hand column | [Stop Vote] |
| **Stopped** | Question, final results, response count, QR code + session code in a right-hand column | [Clear Vote] (tap twice) · [Previous] · [Next] |

- The QR code and the session code are the same on every screen and visible in **every** state (except picture info pages, decisions.md Q54), so people still opening the link can join at any time. It's largest in Idle and moves to a right-hand column, still scannable from the back of the room, once results are on screen.

- [Previous] is hidden on the first question. [Next] is hidden on the last.
- The server enforces these rules too. A Next request while voting is rejected, even if a stale screen sends it.
- Repeated taps are harmless. Start on a question that is already voting does nothing.
- ~~There are no keyboard shortcuts.~~ Changed 2026-12-17 (decisions.md Q17): → or Page Down is Next, ← or Page Up is Previous, Enter is Start Vote / Stop Vote / Start now, ↑ and ↓ scroll the answer list. Clear Vote has no key. Most presentation clickers send Page Down and Page Up.

### 5.3 Sessions

- A **session** is one round of voting on one question. A new session starts (empty, in Idle) whenever:
  - the presenter arrives at a question that has no round yet, by Previous, Next, startup, or hot reload, or
  - the presenter presses [Clear Vote].
- Arriving at a question that already has a round brings that round back as it was left (changed 2026-12-17, decisions.md Q62).
- Votes belong to a session. Each session is written to the results log once: when it is cleared, or when the run ends.
- Phones on the question see the new session and can vote again.

### 5.4 Voting rules

- One vote per phone per session. "Phone" means the device ID cookie (see [design-plan.md §7](design-plan.md#7-device-identity)).
- Votes are accepted only while the session is in Voting. Votes sent from a stale page (old session, other question) are rejected with a message telling the person to refresh.
- Choice questions: single choice. A vote can't be changed after sending.
- Text questions: 1 to 140 characters after trimming whitespace. One answer per phone per session, or any number with `multiple: true` (added 2026-12-17, decisions.md Q59).
- Known and accepted limit: someone who deletes cookies or uses a private tab can vote again.

### 5.5 Audience navigation

- Each question has its own URL. A phone on Q1's URL stays on Q1 until the person taps something.
- The base URL shows a 4-digit code box. After the session code is entered, the page moves to the presenter's current question by itself.
- Every question page shows [Go to current question →] when the presenter's current question is a different question. The button always targets the presenter's current question. **Superseded 2026-12-02:** phones now follow the presenter by themselves and this button was removed; see decisions.md Q5/Q23.
- A wrong code shows "That code is not right. Check the screen."

### 5.6 Results display

- **Choice:** horizontal bars, one per option, in file order, each with count and percentage. Total responses above. Updates about once a second.
- **Text:** word cloud of grouped terms sized by count, a list of 3–6 AI themes with counts, and total responses. Before the first AI pass finishes, the cloud shows raw answers with exact duplicates merged. When AI grouping is ready, it replaces the raw cloud. AI never blocks the display.
- **Hidden results:** with `hide_results: true`, only the response count shows while voting. Results appear on Stop.

### 5.7 AI grouping (text questions)

- Uses `claude -p` on the presenter's laptop. No API key. It uses the presenter's Claude Code login.
- Groups answers that mean the same thing, including across English and Chinese ("cheaper" and 「比較便宜」 are one entry).
- Produces two levels: **terms** (short normalized phrases, shown in the cloud) and **themes** (3–6 broad categories, shown in the side list).
- Label language follows `cloud_language`, else the file's `language`. `bilingual` labels look like `Cost / 成本`. Chinese is always Traditional (Taiwan).
- Light moderation. It hides abusive, hateful, or sexual entries. It keeps jokes on the topic.
- The presenter can click a cloud word to hide it for the rest of the session.
- Runs automatically while answers arrive (at most every 5 seconds, one call at a time), plus a final pass on Stop. Failures fall back to the last good result or the raw cloud and never stop the session.
- At startup, a quick `claude -p` check runs. If it fails, the presenter screen shows a warning, and text questions use the raw cloud only.

### 5.8 Results log

- Every run creates `runs/<YYYYMMDD-HHMMSS>/` with:
  - `events.jsonl` — every session start, vote, stop, clear, and AI grouping result
  - `sessions.csv` — one row per finished session with question id, start and stop times, total, and per-option counts (choice) or top terms (text)
  - `answers.csv` — every text answer with its group, theme, and hidden flag
  - `state.json` — current position and live session, for crash recovery
- Device IDs are stored. Public IP is logged for reference only and is never used for vote rules.

### 5.9 Startup

`uv run simple-ars <questions.yaml> [--port 8000] [--public-url URL] [--no-tunnel]`

1. Validate the question file.
2. Start the HTTP server.
3. Start `cloudflared` Quick Tunnel, unless `--public-url` or `--no-tunnel` is given, and read the public URL.
4. Run the `claude -p` check in the background.
5. Print the presenter URL: `http://localhost:<port>/present?key=<random>`. The same path also works on the public URL.

## 6. Non-functional requirements

| Area | Requirement |
|---|---|
| Scale | 100 phones polling every 2s plus 1 presenter screen polling every 1s, with p95 response under 500 ms through the tunnel. |
| Latency | A vote appears on the presenter screen within 2 seconds. |
| Platforms | Server: macOS (the presenter's laptop). Linux is tested (Quick Tunnel and Claude Code, on ARM64). Windows 10/11 is supported but less tested. Install steps for all three are in the user manual. Audience: iOS Safari, Android Chrome, the LINE in-app browser, and the Instagram/Facebook in-app browsers. |
| Dependencies | Python 3.12+ via `uv`, `cloudflared`, Claude Code CLI. No Node build step. Front-end libraries and fonts are vendored, with no CDN at runtime. |
| Cost | Free. |
| Security | The presenter controls need a random key. Audience input is escaped everywhere. Answers sent to the AI are treated as data, not instructions. |
| Privacy | Anonymous by default: no names or accounts are collected. A file with `audience: named` collects the names guests type. Results and names stay on the laptop. |

## 7. Milestones (build in this order)

Each milestone must work on its own, so a partial build is still usable on 12/04.

| # | Milestone | Done when |
|---|---|---|
| M1 | Choice polls end to end on localhost | Question file loads; presenter Idle/Voting/Stopped flow works; phones (same Wi-Fi, `--no-tunnel`) vote; one vote per device per session; results log written. |
| M2 | Public access | Quick Tunnel starts automatically; the QR code and session code work; base URL code box; `--public-url` works. |
| M3 | Open text with raw cloud | Text questions accept answers; raw cloud and [Show answers]; click a word to hide it. |
| M4 | AI grouping | `claude -p` grouping with terms, themes, bilingual labels, moderation, fallbacks; startup check. |
| M5 | Hardening | Hot reload, crash recovery, CSV export, load test with 100 simulated phones through the tunnel, Course Deck styling pass. |

M1–M3 are required for 12/04. M4 is strongly wanted. M5 items can slip except crash recovery.

## 8. Acceptance tests (manual, before the talk)

1. Start with `questions.sample.yaml`. Open the presenter URL on the laptop, and one QR on each of three phones (iPhone Safari, Android Chrome, LINE in-app browser), all on 4G.
2. Voting before Start is impossible. After Start, each phone votes once. A second vote is refused.
3. Stop, Clear (two taps), Start again: the same phones can vote again.
4. Next → Previous: the question shows its last round as it was left; Clear Vote makes it fresh, and phones can vote again (changed 2026-12-17).
5. While the presenter is on Q3, a phone still on Q1 moves to Q3 by itself within about 2 seconds. (Changed 2026-12-02.)
6. Entering the session code on the base URL opens the presenter's current question. A wrong code shows an error.
7. A text question with answers like "cheap", "lower cost", 「便宜」 groups into one cloud entry within about 10s.
8. Kill the server during Voting and restart it: same question, same votes, still Voting.
9. Save a broken YAML: warning banner, nothing breaks. Fix it: banner goes away.
10. Load test script: 100 simulated phones through the tunnel, no errors, p95 under 500 ms.

## 9. Risks

| Risk | Mitigation |
|---|---|
| Quick Tunnel has no uptime guarantee, and the URL changes on restart | Presenter screen and QR codes update automatically to the new URL. Phones must rescan. Test on 4G before the talk. `--public-url` for a stable named tunnel later ([tunnel-setup.md](tunnel-setup.md)). |
| Venue Wi-Fi blocks or throttles | Phones can use 4G/5G. The laptop can tether to a phone. |
| `claude -p` slow, rate-limited, or logged out | Startup check, 30s timeout, raw-cloud fallback. Log in before the talk. |
| Prompt injection in an answer | Answers passed as JSON data, no tools, schema-checked output, server computes counts from IDs. See [design-plan.md §8](design-plan.md#8-ai-grouping). |
| Accidental taps | Two-tap Clear (no key for Clear), keys held down ignored, one key action at a time, server-side state rules, idempotent actions. Going back to a question by mistake keeps its round. |
| Cookie loss in in-app browsers | localStorage backup of the device ID. |
