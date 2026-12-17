# simple-ars

**Website, with screenshots and a quick start: https://samsonchen.github.io/simple-ars/** ([中文](https://samsonchen.github.io/simple-ars/zh-tw/))

**Intro video on YouTube:** [English](https://youtu.be/iLRpIm3qRHE) · [中文](https://youtu.be/-gJJljJwHGY)

![Presenter screen showing a word cloud of 25 answers in English and Chinese, grouped into circled terms, with a themes list and a QR code](site/img/en/presenter-text-cloud.png)

A small self-hosted audience response system for talks, classes and meetups of up to about 100 people ([more is fine](#more-than-100-people)), and for party games:

- **Multiple-choice polls** with live bar charts.
- **Open-text word clouds.** Answers that mean the same thing, in English or Chinese, are grouped by `claude -p` into words for the cloud and broader themes for the side list. Abusive answers are hidden from the projector (you can still see them under [Show answers] → Hidden).
- **Quizzes.** Put `answer:` on a choice question and it has a correct answer: the projector marks it after Stop, and each phone shows its own result. For a class or a training check; also works in party games.
- **Select all that apply.** `multiple: true`, or more than one `answer:` (`answer: [1, 3]`), lets each audience member tick every option that applies; a quiz point only for exactly the right set.
- **Questions from the audience.** A text question with `time_limit: [0, 0]`, `word_cloud: false` and `multiple: true` opens by itself, takes several questions from each person and lists them on the projector as they arrive, newest first or sorted by the AI.
- **Info pages** (`type: page`). A break, a section title or a full-screen slide picture on the projector between questions; phones just wait.
- **Party games** (`audience: named`). Audience members type a name; the projector shows who joined, the fastest after each question, and scoreboards that count down to first place. For a wedding, a year-end party or a team night.

**How to use it: [docs/user-manual.md](docs/user-manual.md).** Traditional Chinese: [docs/user-manual.zh-TW.md](docs/user-manual.zh-TW.md). What changed in each version: [CHANGELOG.md](CHANGELOG.md).

It runs on your laptop. Phones reach it through a free Cloudflare Quick Tunnel: no accounts, no app install, no cloud database. There is no simple-ars server or domain; if you want a fixed address, use your own domain with `--public-url`. No computer? See [No computer? Run it in Muse](#no-computer-run-it-in-muse).

🎉 simple-ars is free. If it helped you, you can [buy me a coffee](https://paypal.me/samsonchensc/5USD).

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12+ for you)
- `cloudflared`: macOS `brew install cloudflared`; Windows `winget install --id Cloudflare.cloudflared -e`; Linux: download the single binary (steps in [user manual §1](docs/user-manual.md#1-install-once)) or see https://developers.cloudflare.com/tunnel/downloads/
- An AI CLI for grouping text answers (optional; polls work without it). Either:
  - [Claude Code](https://claude.com/claude-code) (default), **logged in**: run `claude` once and log in, then check `claude -p "Reply with the word OK."` prints `OK`. Used only for grouping text answers; polls work without it. Folder trust is not needed (`-p` mode doesn't ask, and the app runs it from a temporary folder).
  - or Google's [Antigravity CLI](https://antigravity.google/docs/cli/headless/) (`agy`), logged in with Google; start with `--ai antigravity`. simple-ars locks its tools (it can't switch them off itself) and tests the lock at startup. Setup: [user manual §1](docs/user-manual.md#or-google-antigravity-cli-instead-of-claude).
  - or OpenAI's [Codex CLI](https://developers.openai.com/codex/cli) (`codex`), logged in with a ChatGPT account (a free one works); start with `--ai codex`. **Experimental:** tested on macOS with a free account, not yet confirmed with paid accounts, on Windows or on Linux. simple-ars switches its tools off and tests that at startup. Setup: [user manual §1](docs/user-manual.md#or-openai-codex-cli-instead-of-claude).
  - or an AI API instead of a CLI, for a machine with no CLI login, such as a VM or a local model: `--ai openai` for any OpenAI-compatible API (OpenAI, Gemini's OpenAI-compatible endpoint, OpenRouter, Ollama, vLLM…), or `--ai anthropic` for the Anthropic API. Settings come from environment variables or a `.env` file (copy [`.env.example`](.env.example)), never from the question file or the command line. Setup: [user manual §1](docs/user-manual.md#or-an-ai-api-openai-compatible-or-anthropic).

With Claude Code, Antigravity or Codex, simple-ars uses the login the CLI already has. Only `--ai openai` and `--ai anthropic` use an API key, and only from the `SIMPLE_ARS_AI_API_KEY` environment variable.

Running simple-ars in Muse? You don't need any of these: Muse Spark, Muse's own AI, is set up for you automatically. See [No computer? Run it in Muse](#no-computer-run-it-in-muse).

Runs on macOS, Windows 10/11 and Linux. Step-by-step install for each: [docs/user-manual.md §1](docs/user-manual.md#1-install-once).

### Without an AI CLI

Claude Code (or Antigravity or Codex) is optional. It runs only on the presenter's laptop; the audience never needs it. Without one, the app starts with a warning and:

- **Multiple-choice polls work exactly the same.**
- **Text questions still work**, with a plain word cloud. What you don't get:
  - **Grouping of similar answers.** Only identical answers merge (ignoring case and extra spaces), so "coding", "writing code" and "programar" stay three separate words.
  - **The themes list** beside the cloud.
  - **Automatic hiding of abusive answers.** Every answer can reach the projector.
  - **Sorting the revealed answers** (`sort_answers`). They stay in the order they came in.

Timed questions: add `time_limit: 20` (whole seconds, 5 to 600) to a choice or text question. A countdown shows on the projector and on every phone, and the vote stops by itself at zero; [Stop Vote] still ends it early. For quick-fire questions write two numbers, `time_limit: [5, 20]`: 5 seconds to read, then voting opens by itself and stops 20 seconds later. An answer time of 0 means no limit: `time_limit: [0, 0]` opens voting as soon as you reach the question and keeps it open until [Stop Vote].

Tips: add `hide_results: true` to a text question so only the count shows until Stop, and check the answers under [Show answers] before revealing. Click a word in the cloud to hide it. Short "one word" questions give the best plain cloud.

## Quick start

No computer? See [No computer? Run it in Muse](#no-computer-run-it-in-muse).

Start with a sample: there is a sample question file for each kind of event. Each one starts with a short comment saying what it's for. Pick the one that fits. Each also comes in Traditional Chinese, with `.zh-TW` before `.yaml` (for example `questions/sample-party.zh-TW.yaml`):

| Use | File | What it shows |
|---|---|---|
| A talk, class or meetup | `questions/sample.yaml` | Anonymous polls and word clouds, with AI grouping and sorted answers, a break page between the two parts, and questions from the audience at the end. Nobody gives a name. |
| A party game (wedding, year-end party, team night) | `questions/sample-party.yaml` | Audience members type a name; the title page lists who joined, the fastest appear after each question, and scoreboards count down to first place. Choice questions have a correct answer. |
| A quiz for a class or a training session | `questions/sample-quiz.yaml` | Anonymous. Each choice question has a correct answer; after Stop, each phone shows its own result. |
| A class you know | `questions/sample-classroom.yaml` | Named, with `ai_moderation: false`: names show on the projector as soon as they are typed. Quiz questions, a word cloud and a scoreboard. |
| A fast quiz night (pop culture, 1995–2005) | `questions/sample-pop-culture.yaml` | Named. Every question is quick-fire or a speed round, so the fastest in the audience win; a word cloud and two scoreboards. The Chinese version is about Taiwan. |

Run it:

```bash
uv run simple-ars questions/sample.yaml                    # text answers grouped by Claude Code (default)
uv run simple-ars questions/sample.yaml --ai antigravity   # or by Google Antigravity (agy)
uv run simple-ars questions/sample.yaml --ai codex         # or by OpenAI Codex (experimental)
uv run simple-ars questions/sample-party.yaml              # the party game
uv run simple-ars questions/sample-quiz.yaml               # the quiz
uv run simple-ars questions/sample-pop-culture.yaml        # the fast quiz night
uv run simple-ars questions/sample-classroom.yaml          # a class you know: names show at once
```

For your own event, the easiest way is to [ask Claude](#make-your-own-questions-with-claude). To do it by hand, copy the sample that fits and run your copy, for example `cp questions/sample-party.yaml questions/my-party.yaml`, then `uv run simple-ars questions/my-party.yaml`. Your copies in `questions/` are not committed to git.

Running a file prints a presenter URL and opens it in your browser:

```
simple-ars 0.2.0 (2026-12-03) ready
Presenter:        http://localhost:8000/present?key=Xa9…
Presenter Remote: https://lamp-ocean-river-mint.trycloudflare.com/present?key=Xa9…
Presenter Remote QR: http://localhost:8000/present/qr?key=Xa9…
Audience:         https://lamp-ocean-river-mint.trycloudflare.com/join?code=1810
Code:             1810
Results:          runs/20261204-140512/

Press Ctrl-C to stop. Results are saved when it stops.
```

Put the presenter page on the projector. It opens on a title page with a QR code and the session code. The same QR code and code stay on every screen except picture info pages, so latecomers can join any time. The `Audience` address in the terminal is the QR code's address, with the session code in it, so you can also paste it into a chat. After that, phones follow you: when you go to a question, every phone with the page open moves there by itself and waits for **Start Vote**.

`Presenter Remote` is the same presenter page through the public address. Open it on another device to run the screen from there, for example when simple-ars runs on a computer with a better connection than the venue's. Anyone with this link controls the screen, so send it privately. If the Quick Tunnel restarts, the address changes and the terminal prints the new `Presenter Remote` link; a stable address (`--cloudflare-tunnel-config` or `--public-url`) avoids that. You can also open it on a phone held sideways; the buttons then sit at the sides of the screen. To get the presenter page onto your phone without typing the link, open the `Presenter Remote QR` link on the laptop and scan the QR code with your phone. Don't show that page on the projector.

Options:

| Option | Use |
|---|---|
| `--port 8000` | local port |
| `--no-tunnel` | same Wi-Fi only (`http://<LAN IP>:8000`), for testing at home |
| `--cloudflare-tunnel-config FILE` | your Cloudflare named tunnel, from its config file: a fixed address, much faster than the Quick Tunnel in our tests, and simple-ars starts and stops `cloudflared` ([setup](docs/tunnel-setup.md#option-a-cloudflare-named-tunnel-free-needs-a-domain-on-cloudflare-dns)) |
| `--public-url URL` | you run your own tunnel to `http://127.0.0.1:<port>` |
| `--no-browser` | don't open the presenter page |
| `--no-update-check` | don't check GitHub for a newer simple-ars at start (also `SIMPLE_ARS_NO_UPDATE_CHECK=1`). The check only prints a line when a newer release exists; it never updates anything |
| `--runs-dir DIR` | where results go (default `runs/`, inside the folder you run the command from) |
| `--resume RUN_DIR` | continue an earlier run, e.g. `--resume runs/20261204-140512` (see [If it stops by accident](#if-it-stops-by-accident)) |
| `--resume-last` | continue the last run of the same question file without asking, as if you pressed Enter (for scripts; a new session if there is none) |
| `--new-session` | always start a new session and never ask about an earlier run (for scripts) |
| `--ai claude\|antigravity\|codex\|openai\|anthropic\|none` | which AI groups text answers (default `claude`): one of the three CLIs (`codex` is experimental), or an OpenAI-compatible or Anthropic API (set up with `SIMPLE_ARS_AI_*` environment variables, see [user manual §1](docs/user-manual.md#or-an-ai-api-openai-compatible-or-anthropic)), or `none` to run with no AI at all: raw word clouds, names shown as typed, no answer sorting, no AI calls and no AI warnings. `--ai-model` is an error with `none` |
| `--ai-model NAME` | model for `--ai antigravity`, `codex`, `openai` or `anthropic`, used for grouping and `sort_answers` (Antigravity defaults `gemini-4-hydrogen-low` for grouping, `gemini-4-hydrogen-medium` for sorting, list with `agy models`; Codex defaults to your account's model; for the APIs it takes the place of `SIMPLE_ARS_AI_MODEL`) |

Tunnel modes and a pre-talk checklist: [docs/tunnel-setup.md](docs/tunnel-setup.md).

## Make your own questions with Claude

Tried a sample? Now make your own. Don't want to write YAML? Open Claude Code (or the Code tab of Claude Desktop) in the `simple-ars` folder and type `/make-ars-questions`, or just ask "make questions for my wedding game". Describe your talk, party game or quiz in a few sentences, or go step by step; Claude writes `questions/<name>.yaml` and checks it with `uv run simple-ars --check questions/<name>.yaml`, which prints `OK: ...` or the same errors the app would show at startup. For Claude Desktop chat, claude.ai or Cowork, [download the skill as a zip](https://samsonchen.github.io/simple-ars/downloads/make-ars-questions.zip) and upload it under Customize > Skills (details in the [user manual](docs/user-manual.md#2-write-your-question-file)).

## Presenting

The title page has only **Next**. **Previous** on question 1 goes back to it.

Each question is in one of three states:

1. **Idle**: big QR code. Buttons: **Start Vote**, Previous, Next.
2. **Voting**: live results. Only **Stop Vote** is shown.
3. **Stopped**: final results. Buttons: **Clear Vote** (tap twice), Previous, Next.

Leaving a question and coming back shows its last round as you left it. Clear Vote starts a fresh round: everyone can vote again. Results never appear on phones.

Keys and presentation clickers work too: → or Page Down for Next, ← or Page Up for Previous, Enter for Start Vote, Stop Vote or Start now, ↑ and ↓ to scroll an answer list. Clear Vote has no key. A key held down counts once.

Scoreboards and info pages have only Previous and Next. "Question n of m" at the top counts only choice and text questions.

If the Quick Tunnel restarts, its URL changes. The presenter screen and QR codes update by themselves and show "audience needs to rescan".

## Question file

```yaml
title: "My talk"        # required; shown on the title page
subtitle: "Somewhere · 2026-12-04"
code: "1810"            # session code, shown with the QR code; 4 digits, QUOTED
language: en            # en | zh-TW | bilingual (default) — fixed UI text and AI theme labels
audience: anonymous     # anonymous (default) | named — named: the audience types a name (party games)
questions:
  - id: bubble          # unique, lowercase letters, digits, hyphens
    type: choice        # choice (2–8 options), text (up to 140 characters), page or scoreboard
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

`audience: named` is for party games. Audience members type a name on their phone before they answer (1 to 20 characters; they can change it only while you are on the title page). The title page lists who has joined; after Stop, the fastest 5 appear one by one from 5th to 1st; [Show answers] shows who wrote what; and an item `type: scoreboard` (a `title`, optional `subtitle`, no options) shows the top 10 with a countdown. Scoreboards are allowed only in named files. Points = questions answered, ties to the lower total time (when a question has an `answer:`, see below, points = correct answers). Each name is checked by the same AI CLI as the word cloud (Claude Code or Antigravity); a name that fails shows as "Audience 7" on the projector. The check is on by default (`ai_moderation: true`): a name shows only after its check, which takes a few seconds. For a class you know, `ai_moderation: false` skips the check and names show at once (it also stops the AI from hiding text answers). Names are kept only in `runs/` on your laptop. Try `questions/sample-party.yaml`.

`answer:` (choice questions only) makes a question a quiz question. Write the number of the correct option (`answer: 2` is the second option) or the option's exact text. While voting, the projector shows only the count; after Stop, the correct option is marked green. Each phone then shows its own result only ("Correct! 3.1 s", or "Not this time. The answer was: …"; in a named file also "You're #2 · 3 points"). Phones still never show counts, bars or other people's names. If a file has any `answer:`, points count correct answers only, ties go to the lower total time over the correct answers, and text questions and choice questions without `answer:` score nothing. Try `questions/sample-quiz.yaml`.

A choice question becomes **select-all** with `multiple: true`, or with more than one answer, `answer: [1, 3]`. Phones show "Select all that apply", the audience ticks every option that applies and press [Send vote]. Each bar is the share of voters who ticked that option, so the bars can add up to more than 100%. In a quiz, a point only for exactly the right set. Try `questions/sample-quiz.yaml`.

On a text question, `multiple: true` lets each person send several answers (the phone says "Sent 3. You can send another."), and `word_cloud: false` shows the answers as a list on the projector instead of a word cloud: newest first, or in the AI's order with `sort_answers`, which then also sorts while people answer, at most every 20 seconds. Tap an answer in the list to hide it. With AI moderation on, an answer appears in the list only after the AI has checked it. The last item of `questions/sample.yaml` puts these together for questions from the audience.

An **info page** (`type: page`) shows a break, a section title or a slide on the projector, between questions. It has a `title` and either `text` (lines starting with `- ` are bullets; a text page keeps the QR code) or an `image` (the picture fills the screen, as it is, and only Previous and Next show when you move the mouse). Phones show the waiting card. Nothing is voted on, and "Question n of m" counts only choice and text questions. Try `questions/sample.yaml` (a break page) and `questions/sample-pictures.yaml` (a picture page).

```yaml
  - id: tools
    type: choice
    title: "Which of these do you use?"
    multiple: true      # tick all that apply; or answer: [1, 3] in a quiz
    options: ["Email", "Chat", "Video calls"]
  - id: break
    type: page
    title: "Break · back at 10:30"
    text: |
      - Coffee is in room 204
```

List order is presentation order. There is one code for the whole talk; questions don't have their own. Leave out `code` and a random one is made up at each start (printed in the terminal), so set it if you print it on a handout. Full rules: [docs/design-plan.md §5](docs/design-plan.md#5-question-file).

### Pictures

A choice or text question can have one picture, and each option can be a picture only or text with a picture (PNG or JPEG, paths relative to the question file):

```yaml
  - id: circuit
    type: choice
    title: "In which circuit does the bulb light up?"
    image: figures/my-quiz/circuit.png       # optional picture with the question
    options:
      - image: figures/my-quiz/circuit-a.png  # a picture only: shown as A
      - "None of them"
      - {text: "Both", image: figures/my-quiz/circuit-c.png}
    answer: 1           # a picture-only option is given by number
```

When an option has a picture, every option of that question gets a letter (A, B, C…). On phones, tapping a picture opens it full screen with pinch zoom; it never counts as a vote. Try `questions/sample-pictures.yaml`.

**simple_ars shrinks large pictures by itself**, so you don't need to resize anything: a picture of 150 KB or less is sent as it is; a bigger one is scaled to at most 1600 pixels, kept as PNG if that is small enough, otherwise sent as a JPEG. Your own files are never changed. `uv run simple-ars --check questions/my-quiz.yaml` shows the total size and each picture it shrank.

**Pictures cost bandwidth.** Every phone downloads every picture (info-page pictures go only to the presenter screen, as they are). A phone loads the current question's pictures first, then the next question's, also while the vote is open; on the title page it loads question 1's. When the next question has pictures, the presenter screen shows how many phones have them: a small download icon and `37 / 42` at the right end of its status line (details in the [user manual](docs/user-manual.md#pictures)). Each one is kept small, but with many pictures and many phones the total still adds up: use fewer pictures, or a fast network. Details: [question-file reference](https://samsonchen.github.io/simple-ars/question-file.html#pictures).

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

The easiest way is to ask Claude: `/make-ars-questions` offers a look at the end ("our company blue", "match this logo") and picks colors that read well. Every key is optional, and a file without `theme:` looks as before. Colors that are hard to read only give a warning (from `--check` and at startup); the app still starts. The layout, the QR code and the correct-answer green never change. Details: [question-file reference](https://samsonchen.github.io/simple-ars/question-file.html#theme).

## Results

Every run writes `runs/<YYYYMMDD-HHMMSS>/`:

- `events.jsonl`: every session, vote and action
- `sessions.csv`: one row per finished round (opens in Excel, Chinese included)
- `answers.csv`: every answer of every round, choice and text, with its AI term and theme; the last columns are `name` (blank in anonymous runs), `seconds` (Start Vote to the answer), `option` (the option number of a choice question) and `correct` (yes or no in a quiz, otherwise blank)
- `names.csv` (named runs): every name typed, with the AI check result; `scores.csv`: the scoreboard (place, name, points, answered, correct, total seconds). Both are written when the run ends, `scores.csv` also each time a scoreboard is shown
- `ai_calls.jsonl`: every `claude -p` call in full: prompt, model output, what the server kept, time, cost, errors
- `state.json`: current position, for crash recovery
- `ars_report_<YYYYMMDD-HHMMSS>.pdf`: the PDF report, if you asked for one

**PDF report.** When you press Ctrl-C, simple-ars asks `Make a PDF report of this run with an AI summary? [y/N]`. Enter means no. The report has every question's results, the AI themes, every text answer in the AI's order with its picks highlighted, and a short AI summary of the whole talk and of each question (one extra call with Sonnet, or Antigravity's sort model; marked in the report as AI-written). In a run with audience names, the report ends with a table for each question: every audience member's name, answer, whether it was right (quiz questions only) and how many seconds they took, fastest first. It is written in the question file's `language` (en, zh-TW or bilingual), which the run folder keeps in `state.json`. To make one later, or again:

```bash
uv run simple-ars-report runs/20261204-140544             # summary by the AI the run used
uv run simple-ars-report                                  # the newest run under runs/
uv run simple-ars-report runs/20261204-140544 --no-ai     # results only, no AI call
uv run simple-ars-report runs/20261204-140544 --ai antigravity
uv run simple-ars-report runs/20261204-140544 --ai codex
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

If restarts worry you, use a Cloudflare named tunnel ([docs/tunnel-setup.md](docs/tunnel-setup.md) §2): then a restart costs a few seconds and nobody rescans. It was also much faster than the Quick Tunnel in our tests.

### Resume or new session?

- **Resume (Enter)** to continue the same talk after an accident.
- **New (`n`)** for a different talk, or for a clean start after testing.

Resuming a different talk mixes both talks: their results go into the same results folder, and a phone page left open from the old talk follows you into the new one.

Editing the question file between runs is fine: the prompt goes by the file's path, not its contents, and finds your place by question `id`. Don't reorder the options of the question you stopped on. Votes are stored by position, so they would count for the wrong options.

## AI grouping cost

Text questions call `claude -p` with Haiku on your own Claude login, at most once every 5 seconds while answers arrive, plus once on Stop if new answers came in since the last call. A busy question uses a few dozen calls; each takes about 5–10 seconds, so the cloud first shows raw answers and then switches to the grouped version. If `claude` is missing or not logged in, the server prints a warning at startup and text questions show raw answers. After 3 failed calls in a row, that round stays on raw answers.

With `--ai antigravity`, grouping calls `agy -p` with `gemini-4-hydrogen-low` on your Google login instead. Calls take about 5–10 seconds, and `ai_calls.jsonl` records token usage instead of a cost; usage counts against your Google plan's limits.

With `--ai codex`, grouping calls `codex exec` with low reasoning effort on your ChatGPT login instead. Calls take about 4–6 seconds, and `ai_calls.jsonl` records token usage instead of a cost; usage counts against your ChatGPT plan's limits.

With `--ai openai` or `--ai anthropic`, the same calls go to the API you set up, and `ai_calls.jsonl` records the tokens each call used. Hosted APIs bill your account for them; a local model costs nothing per call but is often slower. In testing, a local `gpt-oss-120b` on vLLM took about 20 seconds per grouping call with `SIMPLE_ARS_AI_REASONING_EFFORT=low`.

## AI sorting cost

A text question with `sort_answers` makes one more AI call per round, after Stop and after the last grouping call. On an answer list (`word_cloud: false`) it also runs while people answer, at most once every 20 seconds. It uses a stronger model than grouping, because picking the best answers needs more judgment:

- **Claude:** `claude -p` with Sonnet instead of Haiku. In testing it took 3–10 seconds; it counts against your Claude plan's usage like any other call.
- **Antigravity:** `agy -p` with `gemini-4-hydrogen-medium` instead of `-low`. In testing it took about 17 seconds; usage counts against your Google plan's limits. If you start with `--ai-model`, that model is used for both grouping and sorting.
- **Codex:** `codex exec` with medium reasoning effort instead of low. In testing it took about 4–6 seconds; usage counts against your ChatGPT plan's limits.
- **OpenAI-compatible or Anthropic API:** `SIMPLE_ARS_AI_SORT_MODEL` if set, else the grouping model. With `--ai anthropic` and no model set, grouping uses `claude-haiku-5-5` and sorting `claude-sonnet-5-5`.

If the call fails, it is tried once more; after that the list keeps the original order and says "Couldn't sort". Questions without `sort_answers` make no sorting calls.

## More than 100 people?

"About 100 people" is the size simple-ars was designed for. It is not a limit in the code. Nothing counts heads, and person 101 does not get a polite error page. If your room is bigger, go ahead.

What actually decides how many people it can handle:

- **The presenter's laptop.** One Python process answers every phone. Each open phone page asks "anything new?" every 2 seconds, so 100 phones make about 50 requests a second and 500 phones about 250. Most replies are "nothing changed", which is cheap. Keep the laptop on power, keep the lid open, and close other programs you don't need, so simple-ars has the computer to itself.
- **The internet connection of the computer running simple-ars.** Every phone's traffic goes through it, so give it the fastest connection you can. Venue Wi-Fi is often the slowest part. The phones use their own connection (often mobile data).
- **The Quick Tunnel.** It's free, and Cloudflare promises nothing about it. A Quick Tunnel allows at most 200 HTTP requests waiting for a response at the same moment. Requests beyond that are refused (HTTP 429), not queued, so phones see errors. For a big room, set up your own Cloudflare named tunnel and start with `--cloudflare-tunnel-config` ([docs/tunnel-setup.md](docs/tunnel-setup.md)); it was also much faster than the Quick Tunnel in our tests.
- **The word cloud.** Each AI call reads all the answers so far, so with hundreds of answers each call takes longer and the cloud updates less often. The screen also has room for only so many words; when they don't all fit, the smallest ones are left out. Polls don't have this problem: a bar chart of 800 votes looks the same as one of 80.

**You don't have to run it at the venue.** If the venue's network is slow or unknown, run simple-ars on a computer with a better connection, for example your home or office computer, and only take the links to the talk:

1. On that computer, start simple-ars as usual and add `--no-browser`, for example `uv run simple-ars questions/my-talk.yaml --no-browser`.
2. Copy the `Presenter Remote` and `Audience` links from its terminal. Open `Presenter Remote` on another device and send a test vote from your phone before you leave.
3. At the venue, open `Presenter Remote` on the laptop connected to the projector and put it full screen. The QR code on that screen points to the other computer, so phones join as usual. You can also put the `Audience` link or its QR code in your slides.

The venue laptop then only carries the presenter page, which needs very little bandwidth. Once you are at the venue, you probably can't restart simple-ars on the other computer, so set it up to keep running: plugged in, on a reliable connection, terminal left open, and nobody using or shutting down that computer (simple-ars keeps macOS and Windows awake by itself). If you can, arrange a way to reach it: someone on site, or remote access. Send the `Presenter Remote` link only to yourself: anyone who has it controls the screen. Results are saved on the computer running simple-ars. More in the [user manual](docs/user-manual.md).

Nobody has measured the real ceiling yet; the 100-phone load test is still on the to-do list. If you run it with 300 people, please open an issue and tell us how it went. If it fell over, tell us too; that one is more useful.

## No computer? Run it in Muse

simple-ars normally runs on your own computer. If you don't have one, it can run in a Muse space instead: Muse keeps it running on the internet, and you use it from a tablet or any browser. You don't install anything or type any commands.

1. Open the build prompt. It is in a separate file:

   **➜ [docs/muse-space/prompts/build-en.md](docs/muse-space/prompts/build-en.md)** (English)<br>
   **➜ [docs/muse-space/prompts/build-zh-TW.md](docs/muse-space/prompts/build-zh-TW.md)** (Traditional Chinese: the space and Muse's replies will be in Chinese)

   Copy the text box in that file and paste it into a Muse conversation. Muse builds everything by itself and tests it. This takes a while; you only answer if it asks you something.
2. In the space, make a question set yourself, or describe what you want and let AI write a new set or change one you already have (you can attach slides, textbook pages or a PDF). You see AI's suggestion first: ask for more changes as often as you like, then accept or reject it. Nothing is saved until you accept. Check the questions and answers before class.
3. Press the start button, then open the presenter page on a tablet connected to the projector. Its first page shows the QR code and the session code. The audience scans the QR code and answers on their phones. The space also shows the link for the audience, if you want to share it another way.
4. When you stop, the report (PDF) and the result files arrive in your Muse chat.

![The simple-ars space in Muse during a class: the join code and QR code, Open presenter screen and Stop class, then the Start class and Generate questions with AI panels](site/img/en/muse-space.png)

Good to know: phones reach the space through a free Pinggy tunnel (https://pinggy.io/), so a class can last about an hour, the address changes every time you start, and answers travel without encryption (don't ask for private information). For classes with no time limit, buy Pinggy Pro, which also gives a fixed, encrypted address; then ask Muse how to make your space use it. Or use your own Cloudflare named tunnel (below). How it works, for the curious: [docs/muse-space/](docs/muse-space/README.md).

**Pinggy Pro and permission cards.** On the free Pinggy tier, every class session gets a new tunnel address (host and port), so Muse asks for network permission again each time you start a class. Approve the card promptly — choose "always allow" or the widest scope offered — or the start will stall and time out.

With Pinggy Pro, your class address is a fixed subdomain under Pinggy's domain (no domain purchase needed; a custom domain is optional). Grant that domain "always allow" once, and the tunnel permission card will not come back on later sessions.

**Your own Cloudflare named tunnel.** Instead of Pinggy Pro, you can use a Cloudflare named tunnel if you have a domain on Cloudflare DNS. It is free, has no time limit, gives a fixed, encrypted address, and was much faster than Pinggy in our tests (Pinggy was very slow). Starting a class in Muse still takes longer than on your own computer, depending on how busy Muse's cloud is. Grant it "always allow" once. Set it up once on your own computer as in the [tunnel guide](docs/tunnel-setup.md#option-a-cloudflare-named-tunnel-free-needs-a-domain-on-cloudflare-dns) (Option A), with the tunnel pointing to `http://127.0.0.1:8000`. Make a tunnel and hostname just for Muse: if the same tunnel also runs on another computer at the same time, the phones are split between the two. Then ask Muse to hook it up, and give it the config file (for example `simple-ars.yml`) and the credentials file it names (`<tunnel id>.json`) the way Muse asks for them, not pasted into the chat. Never give Muse your `cert.pem`.

Thanks to Kevin, a math teacher ([@kevincsl](https://github.com/kevincsl)), who first showed that simple-ars can run in Muse.

## For AI agents and launchers

If a script, launcher or AI agent starts simple-ars behind a tunnel or proxy, read [docs/for-ai-agents.md](docs/for-ai-agents.md). It describes the self-test endpoints (`GET /api/healthz`, `POST /api/echo`), the machine-readable `READY_JSON` start line and how to tell that votes get through.

## Development

Want to help, or run simple-ars on another platform? Read [CONTRIBUTING.md](CONTRIBUTING.md): fork, then send a pull request. Versions for other platforms can go in [variants/](variants/README.md) or be your own project. Tests, the changelog and releases: [docs/testing-and-releasing.md](docs/testing-and-releasing.md). Plans and decisions: [docs/](docs/README.md).

## Support

simple-ars is free. If it helped your talk or party, you can [buy me a coffee through PayPal](https://paypal.me/samsonchensc/5USD). This is a personal thank-you, not a charity donation, and it is not tax-deductible.
