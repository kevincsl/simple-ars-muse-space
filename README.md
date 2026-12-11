# simple-ars

> **Fork 說明（kevincsl）**：這個 fork 在原版 simple-ars 之外，新增了
> [`muse-space/`](muse-space/README.md) 目錄——把 ARS 搬到 Muse 空間 +
> Google Apps Script 執行的版本，講者不用帶筆電，學生掃 QR 作答。
> 原專案作者為 **Samson Chen**（https://github.com/samsonchen/simple-ars），
> 本 fork 的構想與功能設計皆源自 Samson 的 simple-ars，謝謝 Samson 開源。
> 以下為原版 README。


**Website, with screenshots and a quick start: https://samsonchen.github.io/simple-ars/** ([中文](https://samsonchen.github.io/simple-ars/zh-tw/))

A small self-hosted audience response system for talks, classes and meetups of up to about 100 people ([more is fine](#more-than-100-people)), and for party games:

- **Multiple-choice polls** with live bar charts.
- **Open-text word clouds.** Answers that mean the same thing, in English or Chinese, are grouped by `claude -p` into words for the cloud and broader themes for the side list. Abusive answers are hidden from the projector (you can still see them under [Show answers] → Hidden).
- **Quizzes.** Put `answer:` on a choice question and it has a correct answer: the projector marks it after Stop, and each phone shows its own result. For a class or a training check; also works in party games.
- **Party games** (`audience: named`). Guests type a name; the projector shows who joined, the fastest guests after each question, and scoreboards that count down to first place. For a wedding, a year-end party or a team night.

**How to use it: [docs/user-manual.md](docs/user-manual.md).** What changed in each version: [CHANGELOG.md](CHANGELOG.md).

It runs on your laptop. Phones reach it through a free Cloudflare Quick Tunnel: no accounts, no app install, no cloud database. There is no simple-ars server or domain; if you want a fixed address, use your own domain with `--public-url`.

🎉 simple-ars is free. If it helped you, you can [buy me a coffee](https://paypal.me/samsonchensc/5USD).

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12+ for you)
- `cloudflared`: macOS `brew install cloudflared`; Windows `winget install --id Cloudflare.cloudflared -e`; Linux: download the single binary (steps in [user manual §1](docs/user-manual.md#1-install-once)) or see https://developers.cloudflare.com/tunnel/downloads/
- An AI CLI for grouping text answers (optional; polls work without it). Either:
  - [Claude Code](https://claude.com/claude-code) (default), **logged in**: run `claude` once and log in, then check `claude -p "Reply with the word OK."` prints `OK`. Used only for grouping text answers; polls work without it. Folder trust is not needed (`-p` mode doesn't ask, and the app runs it from a temporary folder).
  - or Google's [Antigravity CLI](https://antigravity.google/docs/cli/headless/) (`agy`), logged in with Google; start with `--ai antigravity`. simple-ars locks its tools (it can't switch them off itself) and tests the lock at startup. Setup: [user manual §1](docs/user-manual.md#or-google-antigravity-cli-instead-of-claude).

simple-ars never asks for an AI API key; it only uses the login the CLI already has.

Runs on macOS, Windows 10/11 and Linux. Step-by-step install for each: [docs/user-manual.md §1](docs/user-manual.md#1-install-once).

### Without an AI CLI

Claude Code (or Antigravity) is optional. It runs only on the presenter's laptop; the audience never needs it. Without one, the app starts with a warning and:

- **Multiple-choice polls work exactly the same.**
- **Text questions still work**, with a plain word cloud. What you don't get:
  - **Grouping of similar answers.** Only identical answers merge (ignoring case and extra spaces), so "coding", "writing code" and "寫程式" stay three separate words.
  - **The themes list** beside the cloud.
  - **Automatic hiding of abusive answers.** Every answer can reach the projector.
  - **Sorting the revealed answers** (`sort_answers`). They stay in the order they came in.

Timed questions: add `time_limit: 20` (whole seconds, 5 to 600) to a choice or text question. A countdown shows on the projector and on every phone, and the vote stops by itself at zero; [Stop Vote] still ends it early. For quick-fire questions write two numbers, `time_limit: [5, 20]`: 5 seconds to read, then voting opens by itself and stops 20 seconds later.

Tips: add `hide_results: true` to a text question so only the count shows until Stop, and check the answers under [Show answers] before revealing. Click a word in the cloud to hide it. Short "one word" questions give the best plain cloud.

## Quick start

Start with a sample: there is a sample question file for each kind of event. Each one starts with a short comment saying what it's for. Pick the one that fits. Each also comes in Traditional Chinese, with `.zh-TW` before `.yaml` (for example `questions/sample-party.zh-TW.yaml`):

| Use | File | What it shows |
|---|---|---|
| A talk, class or meetup | `questions/sample.yaml` | Anonymous polls and word clouds, with AI grouping and sorted answers. Nobody gives a name. |
| A party game (wedding, year-end party, team night) | `questions/sample-party.yaml` | Guests type a name; the title page lists who joined, the fastest guests appear after each question, and scoreboards count down to first place. Choice questions have a correct answer. |
| A quiz for a class or a training session | `questions/sample-quiz.yaml` | Anonymous. Each choice question has a correct answer; after Stop, each phone shows its own result. |
| A fast quiz night (pop culture, 1995–2005) | `questions/sample-pop-culture.yaml` | Named. Every question is quick-fire or a speed round, so the fastest guests win; a word cloud and two scoreboards. The Chinese version is about Taiwan. |

Run it:

```bash
uv run simple-ars questions/sample.yaml                    # text answers grouped by Claude Code (default)
uv run simple-ars questions/sample.yaml --ai antigravity   # or by Google Antigravity (agy)
uv run simple-ars questions/sample-party.yaml              # the party game
uv run simple-ars questions/sample-quiz.yaml               # the quiz
uv run simple-ars questions/sample-pop-culture.yaml        # the fast quiz night
```

For your own event, the easiest way is to [ask Claude](#make-your-own-questions-with-claude). To do it by hand, copy the sample that fits and run your copy, for example `cp questions/sample-party.yaml questions/my-party.yaml`, then `uv run simple-ars questions/my-party.yaml`. Your copies in `questions/` are not committed to git.

Running a file prints a presenter URL and opens it in your browser:

```
simple-ars 0.2.0 (2026-12-03) ready
Presenter:        http://localhost:8000/present?key=Xa9…
Presenter Remote: https://lamp-ocean-river-mint.trycloudflare.com/present?key=Xa9…
Audience:         https://lamp-ocean-river-mint.trycloudflare.com/join?code=1810
Code:             1810
Results:          runs/20261204-140512/

Press Ctrl-C to stop. Results are saved when it stops.
```

Put the presenter page on the projector. It opens on a title page with a QR code and the session code. The same QR code and code stay on every screen, so latecomers can join any time. The `Audience` address in the terminal is the QR code's address, with the session code in it, so you can also paste it into a chat. After that, phones follow you: when you go to a question, every phone with the page open moves there by itself and waits for **Start Vote**.

`Presenter Remote` is the same presenter page through the public address. Open it on another device to run the screen from there, for example when simple-ars runs on a computer with a better connection than the venue's. Anyone with this link controls the screen, so send it privately. If the Quick Tunnel restarts, the address changes and the terminal prints the new `Presenter Remote` link; a stable address (`--cloudflare-tunnel-config` or `--public-url`) avoids that.

Options:

| Option | Use |
|---|---|
| `--port 8000` | local port |
| `--no-tunnel` | same Wi-Fi only (`http://<LAN IP>:8000`), for testing at home |
| `--cloudflare-tunnel-config FILE` | your Cloudflare named tunnel, from its config file: a fixed address, and simple-ars starts and stops `cloudflared` ([setup](docs/tunnel-setup.md#option-a-cloudflare-named-tunnel-free-needs-a-domain-on-cloudflare-dns)) |
| `--public-url URL` | you run your own tunnel to `http://127.0.0.1:<port>` |
| `--no-browser` | don't open the presenter page |
| `--runs-dir DIR` | where results go (default `runs/`, inside the folder you run the command from) |
| `--resume RUN_DIR` | continue an earlier run, e.g. `--resume runs/20261204-140512` (see [If it stops by accident](#if-it-stops-by-accident)) |
| `--resume-last` | continue the last run of the same question file without asking, as if you pressed Enter (for scripts; a new session if there is none) |
| `--new-session` | always start a new session and never ask about an earlier run (for scripts) |
| `--ai claude\|antigravity` | which AI CLI groups text answers (default `claude`) |
| `--ai-model NAME` | model for `--ai antigravity`, used for grouping and `sort_answers` (defaults `gemini-4-hydrogen-low` for grouping, `gemini-4-hydrogen-medium` for sorting; list with `agy models`) |

Tunnel modes and a pre-talk checklist: [docs/tunnel-setup.md](docs/tunnel-setup.md).

## Make your own questions with Claude

Tried a sample? Now make your own. Don't want to write YAML? Open Claude Code (or the Code tab of Claude Desktop) in the `simple-ars` folder and type `/make-ars-questions`, or just ask "make questions for my wedding game". Describe your talk, party game or quiz in a few sentences, or go step by step; Claude writes `questions/<name>.yaml` and checks it with `uv run simple-ars --check questions/<name>.yaml`, which prints `OK: ...` or the same errors the app would show at startup. For Claude Desktop chat, claude.ai or Cowork, [download the skill as a zip](https://samsonchen.github.io/simple-ars/downloads/make-ars-questions.zip) and upload it under Customize > Skills (details in the [user manual](docs/user-manual.md#2-write-your-question-file)).

## Presenting

The title page has only **Next**. **Previous** on question 1 goes back to it.

Each question is in one of three states:

1. **Idle**: big QR code. Buttons: **Start Vote**, Previous, Next.
2. **Voting**: live results. Only **Stop Vote** is shown.
3. **Stopped**: final results. Buttons: **Clear Vote** (tap twice), Previous, Next.

Leaving a question and coming back, or pressing Clear Vote, starts a fresh round: everyone can vote again. Results never appear on phones.

If the Quick Tunnel restarts, its URL changes. The presenter screen and QR codes update by themselves and show "audience needs to rescan".

## Question file

```yaml
title: "My talk"        # required; shown on the title page
subtitle: "Somewhere · 2026-12-04"
code: "1810"            # session code, shown on every screen; 4 digits, QUOTED
language: en            # en | zh-TW | bilingual (default) — fixed UI text and AI theme labels
audience: anonymous     # anonymous (default) | named — named: guests type a name (party games)
questions:
  - id: bubble          # unique, lowercase letters, digits, hyphens
    type: choice        # choice (2–8 options) or text (up to 140 characters)
    title: "Bubble, or the price of building infrastructure?"
    subtitle: "Pick one."
    options: ["Bubble", "Infrastructure", "Both", "Not sure"]
    answer: 2           # optional, choice only: the correct option (1 = first), or its exact text. Makes it a quiz
  - id: ai-dividend
    type: text
    title: "Who should get the AI dividend, and why?"
    hide_results: true  # the options and the response count show, no results until Stop
    sort_answers: "pick the 3 most convincing answers"  # optional: on Stop, the AI orders the answers
```

`sort_answers` (text questions only) is an instruction for the AI: a pick ("pick the 3 most innovative answers") or a ranking ("most practical first"). After Stop, [Show answers] lists the answers numbered in that order, picks highlighted, with a short line saying what the order means. The AI only orders them; it never adds, drops or rewrites an answer. It uses Sonnet with Claude (`gemini-4-hydrogen-medium` with Antigravity), one call per round ([AI sorting cost](#ai-sorting-cost)).

`audience: named` is for party games. Guests type a name on their phone before they answer (1 to 20 characters; they can change it only while you are on the title page). The title page lists who has joined; after Stop, the fastest 5 guests appear one by one from 5th to 1st; [Show answers] shows who wrote what; and an item `type: scoreboard` (a `title`, optional `subtitle`, no options) shows the top 10 with a countdown. Scoreboards are allowed only in named files. Points = questions answered, ties to the lower total time (when a question has an `answer:`, see below, points = correct answers). Each name is checked by the same AI CLI as the word cloud (Claude Code or Antigravity); a name that fails shows as "Guest 7" on the projector. Names are kept only in `runs/` on your laptop. Try `questions/sample-party.yaml`.

`answer:` (choice questions only) makes a question a quiz question. Write the number of the correct option (`answer: 2` is the second option) or the option's exact text. While voting, the projector shows only the count; after Stop, the correct option is marked green. Each phone then shows its own result only ("Correct! 3.1 s", or "Not this time. The answer was: …"; in a named file also "You're #2 · 3 points"). Phones still never show counts, bars or other guests' names. If a file has any `answer:`, points count correct answers only, ties go to the lower total time over the correct answers, and text questions and choice questions without `answer:` score nothing. Try `questions/sample-quiz.yaml`.

List order is presentation order. There is one code for the whole talk; questions don't have their own. Leave out `code` and a random one is made up at each start (printed in the terminal), so set it if you print it on a handout. Full rules: [docs/design-plan.md §5](docs/design-plan.md#5-question-file).

## Your own look

An optional `theme:` block gives the projector and the phones your event's colors, a font style and a logo:

```yaml
theme:
  accent: "#1f4e79"        # buttons and bars; colors are hex codes in quotes
  background: "#ffffff"    # page background
  text: "#222222"          # optional; left out, near-black or near-white, whichever reads better
  font: serif              # optional; sans (default) | serif | rounded
  logo: logos/acme.png     # optional; PNG, JPEG, WebP or SVG relative to the question file, at most 1 MB
```

The easiest way is to ask Claude: `/make-ars-questions` offers a look at the end ("our company blue", "match this logo") and picks colors that read well. Every key is optional, and a file without `theme:` looks as before. Colors that are hard to read only give a warning (from `--check` and at startup); the app still starts. The layout, the QR code and the correct-answer green never change. Details: [user manual §2](docs/user-manual.md#2-write-your-question-file).

## Results

Every run writes `runs/<YYYYMMDD-HHMMSS>/`:

- `events.jsonl`: every session, vote and action
- `sessions.csv`: one row per finished round (opens in Excel, Chinese included)
- `answers.csv`: every answer of every round, choice and text, with its AI term and theme; the last columns are `name` (blank in anonymous runs), `seconds` (Start Vote to the answer), `option` (the option number of a choice question) and `correct` (yes or no in a quiz, otherwise blank)
- `names.csv` (named runs): every name typed, with the AI check result; `scores.csv`: the scoreboard (place, name, points, answered, correct, total seconds). Both are written when the run ends, `scores.csv` also each time a scoreboard is shown
- `ai_calls.jsonl`: every `claude -p` call in full: prompt, model output, what the server kept, time, cost, errors
- `state.json`: current position, for crash recovery
- `ars_report_<YYYYMMDD-HHMMSS>.pdf`: the PDF report, if you asked for one

**PDF report.** When you press Ctrl-C, simple-ars asks `Make a PDF report of this run with an AI summary? [y/N]`. Enter means no. The report has every question's results, the AI themes, every text answer in the AI's order with its picks highlighted, and a short AI summary of the whole talk and of each question (one extra call with Sonnet, or Antigravity's sort model; marked in the report as AI-written). It is written in the question file's `language` (en, zh-TW or bilingual), which the run folder keeps in `state.json`. To make one later, or again:

```bash
uv run simple-ars-report runs/20261204-140544             # summary by the AI the run used
uv run simple-ars-report                                  # the newest run under runs/
uv run simple-ars-report runs/20261204-140544 --no-ai     # results only, no AI call
uv run simple-ars-report runs/20261204-140544 --ai antigravity
```

The PDF is printed by Chrome, Edge, Chromium or Brave, without opening a window. If none is installed, the report is saved as HTML to open and print to PDF yourself; set `SIMPLE_ARS_BROWSER` to a browser's path to pick one.

## If it stops by accident

Pressed Ctrl-C, closed the terminal, or the laptop restarted? What happens next depends on the audience address.

**With your own fixed address** (`--cloudflare-tunnel-config`, `--public-url`, or `--no-tunnel`): run the same command again. If there is an earlier run of the same question file, however long ago, it asks first:

```
A run of this question file was active 3 min ago: runs/20261204-140512 (question 3, voting, 41 votes).
Do you want to [r]esume the previous session, start a [n]ew session, or [q]uit? [r/n/q, Enter to resume]
```

Press Enter and everything carries on as if it never stopped. The audience doesn't notice: open phone pages reconnect by themselves, votes already in are kept, and nobody can vote twice. You keep the same question, round, presenter link, session code and results folder. Press `n` for a fresh start (for a different talk, or after testing), or `q` to quit without starting anything.

There is no time limit, so you can test days before the talk and still resume right before it. The line above the question says when that run was last active. To continue a run other than the last one, name its folder: `--resume runs/20261204-140512`. To skip the question in a script, add `--resume-last` (always resume the last run) or `--new-session` (always start fresh).

**With the Quick Tunnel (no tunnel option):** every start is a new session, and nothing is asked. A Quick Tunnel gets a new address on every start, so the audience has to scan the new QR code either way. If you really want to continue the earlier run (its votes and position), start with `--resume runs/<folder>`; the terminal prints the folder. Phones that rescan count as new phones, so in the resumed round someone could answer twice.

If restarts worry you, use a Cloudflare named tunnel ([docs/tunnel-setup.md](docs/tunnel-setup.md) §2): then a restart costs a few seconds and nobody rescans.

### Resume or new session?

- **Resume (Enter)** to continue the same talk after an accident.
- **New (`n`)** for a different talk, or for a clean start after testing.

Resuming a different talk mixes both talks: their results go into the same results folder, and a phone page left open from the old talk follows you into the new one.

Editing the question file between runs is fine: the prompt goes by the file's path, not its contents, and finds your place by question `id`. Don't reorder the options of the question you stopped on. Votes are stored by position, so they would count for the wrong options.

## AI grouping cost

Text questions call `claude -p` with Haiku on your own Claude login, at most once every 5 seconds while answers arrive, plus once on Stop if new answers came in since the last call. A busy question uses a few dozen calls; each takes about 5–10 seconds, so the cloud first shows raw answers and then switches to the grouped version. If `claude` is missing or not logged in, the server prints a warning at startup and text questions show raw answers. After 3 failed calls in a row, that round stays on raw answers.

With `--ai antigravity`, grouping calls `agy -p` with `gemini-4-hydrogen-low` on your Google login instead. Calls take about 5–10 seconds, and `ai_calls.jsonl` records token usage instead of a cost; usage counts against your Google plan's limits.

## AI sorting cost

A text question with `sort_answers` makes one more AI call per round, after Stop and after the last grouping call. It uses a stronger model than grouping, because picking the best answers needs more judgment:

- **Claude:** `claude -p` with Sonnet instead of Haiku. In testing it took 3–10 seconds; it counts against your Claude plan's usage like any other call.
- **Antigravity:** `agy -p` with `gemini-4-hydrogen-medium` instead of `-low`. In testing it took about 17 seconds; usage counts against your Google plan's limits. If you start with `--ai-model`, that model is used for both grouping and sorting.

If the call fails, it is tried once more; after that the list keeps the original order and says "Couldn't sort". Questions without `sort_answers` make no sorting calls.

## More than 100 people?

"About 100 people" is the size simple-ars was designed for. It is not a limit in the code. Nothing counts heads, and person 101 does not get a polite error page. If your room is bigger, go ahead.

What actually decides how many people it can handle:

- **The presenter's laptop.** One Python process answers every phone. Each open phone page asks "anything new?" every 2 seconds, so 100 phones make about 50 requests a second and 500 phones about 250. Most replies are "nothing changed", which is cheap. Keep the laptop on power, keep the lid open, and close other programs you don't need, so simple-ars has the computer to itself.
- **The internet connection of the computer running simple-ars.** Every phone's traffic goes through it, so give it the fastest connection you can. Venue Wi-Fi is often the slowest part. The phones use their own connection (often mobile data).
- **The Quick Tunnel.** It's free, and Cloudflare promises nothing about it. A Quick Tunnel allows at most 200 HTTP requests waiting for a response at the same moment. Requests beyond that are refused (HTTP 429), not queued, so phones see errors. For a big room, set up your own Cloudflare named tunnel and start with `--cloudflare-tunnel-config` ([docs/tunnel-setup.md](docs/tunnel-setup.md)).
- **The word cloud.** Each AI call reads all the answers so far, so with hundreds of answers each call takes longer and the cloud updates less often. The screen also has room for only so many words; when they don't all fit, the smallest ones are left out. Polls don't have this problem: a bar chart of 800 votes looks the same as one of 80.

**You don't have to run it at the venue.** If the venue's network is slow or unknown, run simple-ars on a computer with a better connection, for example your home or office computer, and only take the links to the talk:

1. On that computer, start simple-ars as usual and add `--no-browser`, for example `uv run simple-ars questions/my-talk.yaml --no-browser`.
2. Copy the `Presenter Remote` and `Audience` links from its terminal. Open `Presenter Remote` on another device and send a test vote from your phone before you leave.
3. At the venue, open `Presenter Remote` on the laptop connected to the projector and put it full screen. The QR code on that screen points to the other computer, so phones join as usual. You can also put the `Audience` link or its QR code in your slides.

The venue laptop then only carries the presenter page, which needs very little bandwidth. Once you are at the venue, you probably can't restart simple-ars on the other computer, so set it up to keep running: plugged in, on a reliable connection, terminal left open, and nobody using or shutting down that computer (simple-ars keeps macOS and Windows awake by itself). If you can, arrange a way to reach it: someone on site, or remote access. Send the `Presenter Remote` link only to yourself: anyone who has it controls the screen. Results are saved on the computer running simple-ars. More in the [user manual](docs/user-manual.md).

Nobody has measured the real ceiling yet; the 100-phone load test is still on the to-do list. If you run it with 300 people, please open an issue and tell us how it went. If it fell over, tell us too; that one is more useful.

## Development

Tests, the changelog and releases: [docs/testing-and-releasing.md](docs/testing-and-releasing.md). Plans and decisions: [docs/](docs/README.md).

## Support

simple-ars is free. If it helped your talk or party, you can [buy me a coffee through PayPal](https://paypal.me/samsonchensc/5USD). This is a personal thank-you, not a charity donation, and it is not tax-deductible.
