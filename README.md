# simple-ars

**Website, with screenshots and a quick start: https://samsonchen.github.io/simple-ars/** ([中文](https://samsonchen.github.io/simple-ars/zh-tw/))

**Intro video on YouTube:** [English](https://youtu.be/iLRpIm3qRHE) · [中文](https://youtu.be/-gJJljJwHGY)

![Presenter screen showing a word cloud of 25 answers in English and Spanish, grouped into circled terms, with a themes list and a QR code](site/img/en/presenter-text-cloud.png)

A small self-hosted audience response system for talks, classes and meetups of up to about 100 people ([more is fine](https://samsonchen.github.io/simple-ars/#bigger)), and for party games:

- **Multiple-choice polls** with live bar charts.
- **Open-text word clouds.** Answers that mean the same thing, also in different languages, are grouped by `claude -p` into words for the cloud and broader themes for the side list. Abusive answers are hidden from the projector (you can still see them under [Show answers] → Hidden).
- **Quizzes.** Put `answer:` on a choice question and it has a correct answer: the projector marks it after Stop, and each phone shows its own result. For a class or a training check; also works in party games.
- **Select all that apply.** `multiple: true`, or more than one `answer:` (`answer: [1, 3]`), lets each audience member tick every option that applies; a quiz point only for exactly the right set.
- **Questions from the audience.** A text question with `time_limit: [0, 0]`, `word_cloud: false` and `multiple: true` opens by itself, takes several questions from each person and lists them on the projector as they arrive, newest first or sorted by the AI.
- **Info pages** (`type: page`). A break, a section title or a full-screen slide picture on the projector between questions; phones just wait.
- **Party games** (`audience: named`). Audience members type a name; the projector shows who joined, the fastest after each question, and scoreboards that count down to first place. For a wedding, a year-end party or a team night.

It runs on your laptop. Phones reach it through a free Cloudflare Quick Tunnel: no accounts, no app install, no cloud database. There is no simple-ars server or domain; if you want a fixed address, use your own domain with `--public-url`. Cloudflare is the recommended way. Only where Cloudflare can't be used, `--pinggy free` or `--pinggy pro` opens a Pinggy tunnel through the computer's own ssh, for when ssh is the only way out; how to get a Pinggy Pro token: [user manual, Pinggy Pro](docs/user-manual.md#pinggy-pro).

🎉 simple-ars is free. If it helped you, you can [buy me a coffee](https://paypal.me/samsonchensc/5USD).

## Quick start: the console

The simple-ars console is simple-ars with a page instead of a terminal. Double-click a start file, and the page opens in your browser. The audience answers on their phones, as always.

- **Make question sets**: multiple choice, word clouds, quizzes and party games, with pictures, time limits and your own colors.
- **Write them with AI**: say what you want, check the preview, accept. Or turn a quiz sheet PDF or photo into a set.
- **Run a class**: choose a set, press Start class, and open the presenter page on the projector or on your phone.
- **Keep the results**: each class has its own results folder, a CSV file and a report.

Windows 10 or 11, or a recent macOS.

1. Download the newest "Simple-ARS Console" zip from the [Releases page](https://github.com/samsonchen/simple-ars/releases): `simple-ars-console-X.Y.Z-mac.zip` or `simple-ars-console-X.Y.Z-windows.zip`.
2. Unzip it and double-click **Simple-ARS Console** (macOS) or **Start Simple-ARS Console.bat** (Windows). The first start installs what it needs by itself and takes a few minutes.
3. Press **Add the samples**, choose a set, and press **Start class**.

Step by step: [console quick start](https://samsonchen.github.io/simple-ars/console-quick-start.html) ([中文](https://samsonchen.github.io/simple-ars/zh-tw/console-quick-start.html)). More: [console/README.md](console/README.md).

## The core only: terminal, Linux or scripts

Prefer the terminal, run on Linux, or start simple-ars from your own script or AI agent? Run the core directly. How to use it: [docs/user-manual.md](docs/user-manual.md) (Traditional Chinese: [docs/user-manual.zh-TW.md](docs/user-manual.zh-TW.md)). What changed in each version: [CHANGELOG.md](CHANGELOG.md).

### Requirements

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12+ for you)
- `cloudflared` (not needed with `--pinggy`, which uses ssh): macOS `brew install cloudflared`; Windows `winget install --id Cloudflare.cloudflared -e`; Linux: download the single binary (steps in [user manual §1](docs/user-manual.md#1-install-once)) or see https://developers.cloudflare.com/tunnel/downloads/
- An AI CLI for grouping text answers (optional; polls work without it). Either:
  - [Claude Code](https://claude.com/claude-code) (default), **logged in**: run `claude` once and log in, then check `claude -p "Reply with the word OK."` prints `OK`. Used only for grouping text answers; polls work without it. Folder trust is not needed (`-p` mode doesn't ask, and the app runs it from a temporary folder).
  - or Google's [Antigravity CLI](https://antigravity.google/docs/cli/headless/) (`agy`), logged in with Google; start with `--ai antigravity`. simple-ars locks its tools (it can't switch them off itself) and tests the lock at startup. Setup: [user manual §1](docs/user-manual.md#or-google-antigravity-cli-instead-of-claude).
  - or OpenAI's [Codex CLI](https://developers.openai.com/codex/cli) (`codex`), logged in with a ChatGPT account (a free one works); start with `--ai codex`. simple-ars switches its tools off and tests that at startup. Setup: [user manual §1](docs/user-manual.md#or-openai-codex-cli-instead-of-claude).
  - or an AI API instead of a CLI, for a machine with no CLI login, such as a VM or a local model: `--ai openai` for any OpenAI-compatible API (OpenAI, Gemini's OpenAI-compatible endpoint, OpenRouter, Ollama, vLLM…), or `--ai anthropic` for the Anthropic API. Settings come from environment variables or a `.env` file (copy [`.env.example`](.env.example)), never from the question file or the command line. Setup: [user manual §1](docs/user-manual.md#or-an-ai-api-openai-compatible-or-anthropic).

With Claude Code, Antigravity or Codex, simple-ars uses the login the CLI already has. Only `--ai openai` and `--ai anthropic` use an API key, and only from the `SIMPLE_ARS_AI_API_KEY` environment variable.

Runs on macOS, Windows 10/11 and Linux. Step-by-step install for each: [docs/user-manual.md §1](docs/user-manual.md#1-install-once).

#### Without an AI CLI

Claude Code (or Antigravity or Codex) is optional. It runs only on the presenter's laptop; the audience never needs it. Without one, the app starts with a warning and:

- **Multiple-choice polls work exactly the same.**
- **Text questions still work**, with a plain word cloud. What you don't get:
  - **Grouping of similar answers.** Only identical answers merge (ignoring case and extra spaces), so "coding", "writing code" and "programar" stay three separate words.
  - **The themes list** beside the cloud.
  - **Automatic hiding of abusive answers.** Every answer can reach the projector.
  - **Sorting the revealed answers** (`sort_answers`). They stay in the order they came in.

### Quick start (terminal)

Run a sample:

```bash
uv run simple-ars questions/sample.yaml
```

It prints the links and opens the presenter page in your browser:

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

Put the presenter page on the projector. Phones scan its QR code or type the code, then follow you from question to question. Press Ctrl-C to stop.

The other samples (party game, quiz, class, quiz night), your own questions, `Presenter Remote` and every option are in the [user manual](docs/user-manual.md) and on the [website](https://samsonchen.github.io/simple-ars/).

## For AI agents and launchers

If a script, launcher or AI agent starts simple-ars behind a tunnel or proxy, read [docs/for-ai-agents.md](docs/for-ai-agents.md). It describes the self-test endpoints (`GET /api/healthz`, `POST /api/echo`), the machine-readable `READY_JSON` start line and how to tell that votes get through.

## Development

Want to help, or run simple-ars on another platform? Read [CONTRIBUTING.md](CONTRIBUTING.md): fork, then send a pull request. Versions for other platforms can go in [variants/](variants/README.md) or be your own project. Tests, the changelog and releases: [docs/testing-and-releasing.md](docs/testing-and-releasing.md). Plans and decisions: [docs/](docs/README.md).
