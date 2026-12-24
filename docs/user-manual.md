# simple-ars — User Manual

中文版：[user-manual.zh-TW.md](user-manual.zh-TW.md)

This manual is for running simple-ars from a terminal. On Windows or macOS without a terminal, use the console instead: [console quick start](https://samsonchen.github.io/simple-ars/console-quick-start.html).

simple-ars runs live polls and word clouds for a talk of up to about 100 people. It runs on your laptop. The audience joins from their phones by scanning a QR code; they don't install anything or sign up.

- **Multiple-choice polls** show live bar charts on the projector.
- **Open-text questions** show a word cloud. Answers that mean the same thing are grouped by Claude, also when they are in different languages: each language keeps its own wording in the circle.
- **Select-all questions** let each person tick every option that applies.
- **Questions from the audience**: an answer list that opens by itself, takes several questions from each person and lists them on the projector as they arrive.
- **Info pages** show a break, a section title or a slide on the projector between questions.

Results appear only on the projector, never on phones. The one exception is a quiz question (a choice question with an `answer:`): after Stop, each phone shows its own result, never counts or other people's answers.

**Pick a sample** to copy and edit. Each also comes in Traditional Chinese, with `.zh-TW` before `.yaml` (for example `questions/sample-party.zh-TW.yaml`):

| Use | File | What it shows |
|---|---|---|
| A talk or lecture | `questions/sample.yaml` | Anonymous polls and word clouds, with AI grouping and sorted answers, a break page between the two parts, and questions from the audience at the end. |
| A party game (wedding, team night) | `questions/sample-party.yaml` | Audience members type a name; the fastest after each question, scoreboards with a countdown. Choice questions have a correct answer. |
| A quiz for a class or training | `questions/sample-quiz.yaml` | Anonymous. Each choice question has a correct answer, one of them select-all; each phone shows its own result after Stop. |
| A class you know | `questions/sample-classroom.yaml` | Named, with `ai_moderation: false`: names show at once, without the AI check. Quiz questions, a word cloud and a scoreboard. |
| A fast quiz night | `questions/sample-pop-culture.yaml` | Named. Pop culture from 1995 to 2005; every question is quick-fire or a speed round. The Chinese version is about Taiwan. |

---

## 1. Install (once)

You need a Mac, Windows or Linux laptop with these tools:

| Tool | Used for |
|---|---|
| [uv](https://docs.astral.sh/uv/) | runs the app (installs Python for you) |
| cloudflared | gives phones a public address to your laptop |
| [Claude Code](https://claude.com/claude-code) | groups text answers; polls work without it. Or use Google's Antigravity CLI, OpenAI's Codex CLI, or an AI API such as a model on your own server (all below) |
| git | gets the code |

**macOS** (with [Homebrew](https://brew.sh/)):

```bash
brew install uv cloudflared git
curl -fsSL https://claude.ai/install.sh | bash      # Claude Code
```

**Windows 10/11** (PowerShell; `winget` comes with Windows):

```powershell
winget install --id astral-sh.uv -e
winget install --id Cloudflare.cloudflared -e
winget install --id Git.Git -e
irm https://claude.ai/install.ps1 | iex             # Claude Code
```

Close PowerShell and open a new one so it finds the new commands. Then check: `uv --version`, `cloudflared --version`, `claude --version`.

**Linux** (Terminal; examples for Ubuntu/Debian, use `dnf` instead of `apt` on Fedora):

```bash
sudo apt install git curl
curl -LsSf https://astral.sh/uv/install.sh | sh     # uv
curl -fsSL https://claude.ai/install.sh | bash      # Claude Code

# cloudflared: one file in ~/.local/bin (if `uname -m` prints aarch64, use cloudflared-linux-arm64)
mkdir -p ~/.local/bin
curl -fL -o ~/.local/bin/cloudflared \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
chmod +x ~/.local/bin/cloudflared
```

Close the terminal and open a new one so it finds the new commands. Then check: `uv --version`, `cloudflared --version`, `claude --version`. If `cloudflared` is not found, add `~/.local/bin` to your `PATH`. Other ways to install cloudflared (apt/dnf repository, `.deb`, `.rpm`): [Cloudflare downloads](https://developers.cloudflare.com/tunnel/downloads/).

Linux has been tested with the Quick Tunnel and Claude Code (on an ARM64 machine); the PDF report needs Chromium there (section 6), otherwise you get HTML. Windows is supported but less tested than macOS. On any of them, do a full run-through (section 8) on the computer you will present from. On Linux, simple-ars does not keep the laptop awake: turn off automatic sleep and screen blanking in your system settings before the talk.

### Claude Code login

Text questions use `claude -p` on the presenter's laptop. It must be logged in:

1. Run `claude` in a terminal. If it asks you to log in, follow the steps (or type `/login`). Then quit with `/exit`.
2. Check that it answers without the interactive screen:

   ```bash
   claude -p "Reply with the word OK."
   ```

   It should print `OK`. If it says "Not logged in", repeat step 1.

You don't need to trust the simple-ars folder in Claude Code.

When simple-ars starts, it checks this once. The terminal shows `AI grouping ready` when it works, or a warning with Claude's own message when it doesn't. Run the check above before every talk too.

### Or: Google Antigravity CLI instead of Claude

If you have a Google account (for example a Google AI plan) and no Claude, text answers can be grouped by Google's Antigravity CLI (`agy`). Claude stays the default; choose Antigravity with `--ai antigravity`.

1. Install it:
   - macOS / Linux: `curl -fsSL https://antigravity.google/cli/install.sh | bash`
   - Windows (PowerShell): `irm https://antigravity.google/cli/install.ps1 | iex`, then open a new PowerShell window.
2. Run `agy` once, choose **Google OAuth**, log in in the browser, then quit.
3. Check: `agy -p "Reply with the word OK."` prints `OK`.
4. Start simple-ars with `--ai antigravity`:

   ```bash
   uv run simple-ars questions/sample.yaml --ai antigravity
   ```

The default model is `gemini-4-hydrogen-low` (fast) for grouping, and `gemini-4-hydrogen-medium` for `sort_answers`. `agy models` lists the models your account has; pick another with `--ai-model <name>`, which is then used for both.

simple-ars always runs `agy` with its tools locked and tests the lock at startup. The terminal says `tools locked` when all is well; if the test fails, Antigravity isn't used and text questions show plain word clouds. Each call's `agy` conversation is deleted right after it.

simple-ars never asks for an API key for either CLI; it only uses the login the CLI already has.

<a id="or-openai-codex-cli-instead-of-claude"></a>
### Or: OpenAI Codex CLI instead of Claude

If you have a ChatGPT account (a free one works) and no Claude, text answers can be grouped by OpenAI's Codex CLI (`codex`). Claude stays the default; choose Codex with `--ai codex`. A free account has a lower usage limit than a paid one.

1. Install it: `npm install -g @openai/codex` (this needs Node.js), or on macOS `brew install codex`.
2. Run `codex login` and log in with your ChatGPT account. `codex login status` prints `Logged in using ChatGPT` when you are logged in.
3. Start simple-ars with `--ai codex`:

   ```bash
   uv run simple-ars questions/sample.yaml --ai codex
   ```

Codex uses your account's default model; pick another with `--ai-model <name>`, which is then used for both grouping and `sort_answers`. Grouping and name checks use low reasoning effort; sorting and the report summary use medium.

simple-ars always runs `codex` with its tools switched off, read-only, from an empty temporary folder, with the prompt sent on stdin, and saves nothing (`--ephemeral`). At startup it tests that `codex` can't read or write files. The terminal says `tools locked` when all is well; if the test fails, Codex isn't used and text questions show plain word clouds.

simple-ars never asks for an API key for the CLIs; it only uses the login the CLI already has.

### Or: an AI API (OpenAI-compatible or Anthropic)

If the computer running simple-ars has no Claude Code or Antigravity login, for example a VM, or you want to use a model running on your own server, text answers can be grouped through an AI API instead:

- `--ai openai`: any API that speaks the OpenAI chat completions format. That includes OpenAI, Gemini's OpenAI-compatible endpoint, OpenRouter, and local servers such as Ollama and vLLM.
- `--ai anthropic`: the Anthropic API.

Set it up with environment variables:

| Variable | What it is |
|---|---|
| `SIMPLE_ARS_AI_BASE_URL` | Where the API is, for example `http://localhost:11434/v1` for Ollama or `http://192.168.1.20:8000/v1` for vLLM. Default for `openai`: `https://api.openai.com/v1`. Default for `anthropic`: the Anthropic API. |
| `SIMPLE_ARS_AI_API_KEY` | The key, if the server needs one. A local Ollama or vLLM usually doesn't. With `anthropic` and no key set, the Anthropic SDK also finds `ANTHROPIC_API_KEY` or an `ant auth login` sign-in. |
| `SIMPLE_ARS_AI_MODEL` | The model. Required for `openai`. Default for `anthropic`: `claude-haiku-5-5`. `--ai-model` takes its place. |
| `SIMPLE_ARS_AI_SORT_MODEL` | Optional: a model for `sort_answers` and the report summary. Default: the model above (for `anthropic` with no model set: `claude-sonnet-5-5`). |
| `SIMPLE_ARS_AI_TIMEOUT` | Optional: seconds one call may take, at least (default 60). Raise it for a slow local model. |
| `SIMPLE_ARS_AI_REASONING_EFFORT` | Optional, `openai` only: `low`, `medium` or `high`, for reasoning models that support it, such as `gpt-oss` on vLLM. `low` makes grouping much faster. |

The easiest way is a `.env` file. The `simple-ars` folder has a sample, `.env.example`, that explains each setting:

1. Copy it to `.env` in the same folder: `cp .env.example .env` (Windows PowerShell: `Copy-Item .env.example .env`).
2. Fill in the lines you need, for example for a local vLLM server:

   ```bash
   SIMPLE_ARS_AI_BASE_URL=http://192.168.1.20:8000/v1
   SIMPLE_ARS_AI_MODEL=gpt-oss-120b
   SIMPLE_ARS_AI_REASONING_EFFORT=low
   ```

3. Start simple-ars from that folder: `uv run simple-ars questions/sample.yaml --ai openai`. The terminal first says which settings it read, for example `Read SIMPLE_ARS_AI_BASE_URL, SIMPLE_ARS_AI_MODEL, SIMPLE_ARS_AI_REASONING_EFFORT from .env`.

simple-ars reads `.env` from the folder you run it from, and only its `SIMPLE_ARS_*` lines. `.env` is git-ignored; don't send it to anyone. `simple-ars-report` reads the same file.

You can also set the variables in the terminal instead, and they win over `.env`. On macOS / Linux, `export SIMPLE_ARS_AI_MODEL=gpt-oss-120b`; on Windows PowerShell, `$env:SIMPLE_ARS_AI_MODEL = "gpt-oss-120b"`.

The terminal shows `AI grouping ready (OpenAI-compatible API (…) answered)` when the startup check worked.

Things to know:

- **The audience's answers go to that API.** With a hosted API, they leave your computer and the provider's terms apply. With a local server, they stay on your network.
- A local model can be slow: a 120B model on one server took about 20 seconds per grouping call. The cloud shows raw answers until the first grouping arrives.

Then get the code:

```bash
git clone https://github.com/samsonchen/simple-ars.git
cd simple-ars
```

---

## 2. Write your question file

**The easiest way: ask Claude.** The `/make-ars-questions` skill writes the question file with you. Describe your talk, party game or quiz in a few sentences (or give it your slides or notes) and it drafts the whole file, or go step by step, one question at a time. When you bring your own questions, it asks whether to keep your wording exactly or suggest changes. It never makes up correct answers about real people. Before saving it shows the questions in plain text for you to confirm; then it checks the file.

- **Claude Code, or the Code tab of Claude Desktop:** the skill comes with `git clone`. Open the `simple-ars` folder and type `/make-ars-questions`, or just ask, for example "make questions for my wedding game". It saves `questions/<name>.yaml` and checks it.
- **Claude Desktop chat, claude.ai or Cowork:** download [make-ars-questions.zip](https://samsonchen.github.io/simple-ars/downloads/make-ars-questions.zip). In Claude, turn on Settings > Capabilities > Code execution and file creation (called "Create and edit files" in newer versions), then go to Customize > Skills, click +, Create skill, Upload a skill, and choose the zip; make sure its toggle is on. On a Team or Enterprise plan an owner may need to allow skills first. In chat, Claude gives you the file to download: put it in the `questions/` folder of simple-ars. In Cowork with the simple-ars folder open, Claude saves it in `questions/` for you. (Steps from Claude's help page [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude).)
- **On another computer, without simple-ars** (for example, write at home, run on the classroom computer): install the skill from the same zip. In Claude Desktop, claude.ai or Cowork, upload it as above. For Claude Code, unzip it into your skills folder: `unzip make-ars-questions.zip -d ~/.claude/skills/` (on Windows, into `%USERPROFILE%\.claude\skills\`). Claude saves `questions/<name>.yaml` in the folder you work in; if the set has pictures or a logo, it also makes `questions/<name>.zip`. Bring the file or the zip to the computer that runs simple-ars, put it in (or unzip it into) the `questions/` folder there, and run `uv run simple-ars --check questions/<name>.yaml` once before class.

**Check a file.** After writing or editing a file by hand or with any tool, check it without starting anything:

```bash
uv run simple-ars --check questions/my-talk.yaml
```

```
OK: questions/my-talk.yaml: 7 questions (talk), language en
```

The count is choice and text questions only; scoreboards and info pages are listed after it, for example `8 questions, 2 scoreboards, 3 info pages`. The kinds in parentheses are `talk`, or `party` and/or `quiz`. Warnings, if any, follow on indented lines with `warning:`. A file that would not load prints the same errors as at startup and exits with code 2.

**By hand:** copy the sample that fits (see "Pick a sample" at the top) and edit it:

```bash
cp questions/sample.yaml questions/my-talk.yaml
```

Your own files in `questions/` are not committed to git.

A minimal file:

```yaml
title: "My talk"                  # required, shown on the title page
subtitle: "Somewhere · 2026-12-04" # optional
code: "1810"                      # session code, 4 digits, in quotes
language: en                      # en | zh-TW | bilingual

questions:
  - id: warm-up
    type: choice
    title: "Have you used an AI coding tool?"
    options: ["Every day", "Sometimes", "Never"]

  - id: one-word
    type: text
    title: "One word for AI in your work?"
    hide_results: true

  - id: ideas
    type: text
    title: "How could AI help your team?"
    sort_answers: "pick the 3 most innovative answers"
```

**Every key explained.** The [question-file reference](https://samsonchen.github.io/simple-ars/question-file.html) on the website lists every key, with what it does, what values are allowed and what `--check` says when something is wrong. A few places to start:

- Put the code in quotes (`code: "0123"`): without quotes, YAML reads `0123` as a number. Questions have no codes of their own.
- Top level: [`title`](https://samsonchen.github.io/simple-ars/question-file.html#title), [`code`](https://samsonchen.github.io/simple-ars/question-file.html#code), [`language`](https://samsonchen.github.io/simple-ars/question-file.html#language), [`audience`](https://samsonchen.github.io/simple-ars/question-file.html#audience), [`ai_moderation`](https://samsonchen.github.io/simple-ars/question-file.html#ai_moderation).
- Your own colors, font style and logo: [`theme`](https://samsonchen.github.io/simple-ars/question-file.html#theme). The easiest way is to ask Claude: at the end, `/make-ars-questions` asks whether you want your own look, and picks colors that read well. "Use the theme from my last talk" copies the block from that file. Hard-to-read colors only give a warning; the app still starts.
- Formulas in titles and options: [`math`](https://samsonchen.github.io/simple-ars/question-file.html#math).
- Each question: [`id`](https://samsonchen.github.io/simple-ars/question-file.html#id), [`type`](https://samsonchen.github.io/simple-ars/question-file.html#type), [`options`](https://samsonchen.github.io/simple-ars/question-file.html#options), [`answer`](https://samsonchen.github.io/simple-ars/question-file.html#answer), [`time_limit`](https://samsonchen.github.io/simple-ars/question-file.html#time-limit), [`multiple`](https://samsonchen.github.io/simple-ars/question-file.html#multiple), [`word_cloud`](https://samsonchen.github.io/simple-ars/question-file.html#word_cloud), [`sort_answers`](https://samsonchen.github.io/simple-ars/question-file.html#sort-answers).

How the keys behave while you present is in §4: "Party games: named mode", "Timed questions", "Quick-fire questions", "Quiz questions", "Text questions" and "Questions from the audience". Every sample also links to the reference at the top.

If the file has a mistake, the app prints what is wrong and on which line, and doesn't start. Your own question files in `questions/` are not added to git; only the samples (`questions/sample*.yaml`) are.

---

## 3. Start

```bash
uv run simple-ars questions/my-talk.yaml
```

With the Quick Tunnel (the default), simple-ars first waits until the new tunnel really works: `Waiting for the tunnel to be ready (try 1 of 5); a new tunnel usually needs about 30 s…`. A tunnel that doesn't work is replaced by a new one: `Tunnel failed its test; starting a new one in 3 s (try 2 of 5)`. The addresses and the QR code appear only after that. With your own address (`--cloudflare-tunnel-config`, `--public-url`, `--no-tunnel`) there is no such wait.

When it is ready (with the Quick Tunnel usually within a minute) it prints:

```
simple-ars 0.2.0 (2026-12-03) ready
Presenter:        http://localhost:8000/present?key=Xa9…
Presenter Remote: https://some-random-words.trycloudflare.com/present?key=Xa9…
Presenter Remote QR: http://localhost:8000/present/qr?key=Xa9…
Audience:         https://some-random-words.trycloudflare.com/join?code=1810
Code:             1810
Results:          runs/20261204-140512/

Press Ctrl-C to stop. Results are saved when it stops.
```

The `Audience` address is the QR code's address, with the session code in it, so you can also paste it into a chat.

and opens the presenter page in your browser. Put that page on the projector, full screen. On macOS and Windows the laptop is kept awake while the app runs.

**Running it on another computer.** You don't have to run simple-ars at the venue. Every phone's traffic goes through the computer running it, so that computer should have the fastest connection you can get, and venue Wi-Fi is often slow or unknown. You can run it on a computer with a better connection, for example your home or office computer, and only take the links to the talk:

1. On that computer, start simple-ars as usual and add `--no-browser`, for example `uv run simple-ars questions/my-talk.yaml --no-browser`.
2. Copy the `Presenter Remote` and `Audience` links from its terminal. Open `Presenter Remote` on another device and send a test vote from your phone before you leave.
3. At the venue, open `Presenter Remote` on the laptop connected to the projector and put it full screen. The QR code on that screen points to the other computer, so phones join as usual. You can also put the `Audience` link or its QR code in your slides.

The phones then talk to the other computer, and the venue laptop only carries the presenter page, which needs very little bandwidth. Keep in mind:

- Once you are at the venue, you probably can't restart simple-ars on the other computer. Set it up to keep running: plugged in, on a reliable connection, terminal left open, and nobody using or shutting down that computer. simple-ars keeps macOS and Windows awake by itself.
- If you can, arrange a way to reach that computer during the talk: someone on site, or remote access. If the app stops, it has to be restarted there (a restart is a new run; the audience scans the new QR code). If the tunnel restarts, the Quick Tunnel address changes and the new `Presenter Remote` link is printed only in that terminal.
- Anyone with the `Presenter Remote` link controls the screen. Send it privately.
- To open `Presenter Remote` on your phone without typing the link, open the `Presenter Remote QR` link from the terminal on the computer running simple-ars and scan the QR code with your phone. Don't show that page on the projector.
- The presenter page also works on a phone held sideways: the buttons then sit at the sides of the screen. Held upright, it shows the current question's title and asks you to turn the phone sideways.
- Claude Code must be logged in on that computer, and the results are saved there.

Options:

| Option | Use |
|---|---|
| `--port 8000` | Local port. |
| `--no-tunnel` | Same Wi-Fi only (`http://<laptop IP>:8000`). For testing at home. |
| `--cloudflare-tunnel-config FILE` | Your Cloudflare named tunnel, from its config file (e.g. `~/.cloudflared/my-ars-tunnel.yml`). Fixed address, much faster than the Quick Tunnel in our tests; simple-ars starts, restarts and stops `cloudflared`. See [tunnel-setup.md](tunnel-setup.md) §2. |
| `--public-url URL` | You run your own tunnel to `http://127.0.0.1:<port>`; see [tunnel-setup.md](tunnel-setup.md). |
| `--pinggy free\|pro` | A Pinggy tunnel through the computer's own `ssh`, for places where Cloudflare can't be used. `free`: no account, a plain `http` address that changes on every start and after 60 minutes. `pro`: a fixed `https` address; needs `SIMPLE_ARS_PINGGY_TOKEN`. See [Pinggy Pro](#pinggy-pro) below and [tunnel-setup.md](tunnel-setup.md) §3. |
| `--no-browser` | Don't open the presenter page. |
| `--no-update-check` | Don't check for a newer simple-ars at start (also `SIMPLE_ARS_NO_UPDATE_CHECK=1`). Normally simple-ars looks once at GitHub and, when a newer release exists, prints `simple-ars 1.6.0 is available (you have 1.5.1)` with how to update (`git pull` in the simple-ars folder). It never updates anything itself, and if GitHub can't be reached it says nothing. |
| `--runs-dir DIR` | Where results go (default `runs/`, inside the folder you run the command from). |
| `--presenter-key KEY` | Your own presenter key, 4 to 200 characters, no spaces (also `SIMPLE_ARS_PRESENTER_KEY` in `.env`). Without it, the key is random on every run. See "simple-ars embed" in §4. |
| `--ai claude\|antigravity\|codex\|openai\|anthropic\|none` | Which AI groups text answers, checks names and sorts (default `claude`); see §1. `none` runs with no AI at all: plain word clouds, names shown as typed, no sorting, no AI calls and no AI warnings. |
| `--ai-model NAME` | The model for `--ai antigravity`, `codex`, `openai` or `anthropic`, used for grouping and `sort_answers`; see §1. An error with `--ai none`. |

To stop: press Ctrl-C in the terminal. Results are saved when it stops.

**If it stopped by accident**, run the same command again. Every start is a new run in a new folder, with a new session; phones reconnect by themselves, but the votes of the stopped run are not carried over. With the Quick Tunnel the address is new, so the audience scans the new QR code. To get the results of the run that stopped, run `uv run simple-ars-report runs/<folder>`; it writes the CSV files and the report.

The presenter address contains a key. Anyone with that address can control the screen, so don't share it. Each new run makes a new key unless you set one with `--presenter-key` or `SIMPLE_ARS_PRESENTER_KEY`; after starting a new run, open the new Presenter address from the terminal. A presenter page that has no key, or an old one, shows a box for the key.

<a id="pinggy-pro"></a>
### Pinggy Pro

**Use Cloudflare.** The Cloudflare Quick Tunnel (the default) or your own Cloudflare named tunnel is the recommended way for phones to reach simple-ars. simple-ars supports Pinggy for one reason only: it needs nothing but the computer's own `ssh`, so it works where Cloudflare can't be used, for example on a network or in an AI agent's VM that blocks the Quick Tunnel. Choose Pinggy only when ssh is the only way out. simple-ars runs it through the computer's own `ssh`; nothing else is installed. Details: [tunnel-setup.md §3](tunnel-setup.md#3-pinggy---pinggy-free-or---pinggy-pro).

**1. What Pro adds over Free.** Pinggy Free (`--pinggy free`, or Pinggy Free in the console) needs no account. Its address is a plain `http` address that contains your computer's public IP address, it changes on every start, and a tunnel lasts 60 minutes: then simple-ars reconnects with a new address and phones must scan the new QR code. Pinggy Pro gives each access token a fixed `https` address (like `https://<name>.a.pinggy.link`) that stays the same from class to class. Pinggy's docs give no time limit for Pro. Buy Pro only if you must use Pinggy and want a fixed https address.

**2. Subscribe.** Subscribe to Pinggy Pro at pinggy.io, then sign in to the dashboard at dashboard.pinggy.io.

**3. Find the access token.** On the **Configure Tunnel** page, the token is in the **Access token** field, with buttons to show and copy it. It is also in the command shown there, as the code before `@pro.pinggy.io`:

```
ssh -p 443 -R0:localhost:8000 … <your-token>@pro.pinggy.io
```

All your tokens are listed under **Manage Tokens**.

**4. Note the address.** The dashboard shows the fixed address for that token. This is the address the audience will use; simple-ars puts it in the QR code.

**5. Give the token to simple-ars.**

- In the console: Settings → How the audience joins → choose **Pinggy Pro**, and paste the token into the field "Pinggy Pro access token". Pasting the whole command from the dashboard also works: simple-ars keeps only the token.
- In a terminal: put this line in `.env` in the folder you run simple-ars from (copy `.env.example`), or set it as an environment variable, then start with `--pinggy pro`:

  ```
  SIMPLE_ARS_PINGGY_TOKEN=<your-token>
  ```

- On a computer without a screen, or when an AI agent runs simple-ars: the same line goes in the console's `.env` file in its data folder, or in the environment. See [for-ai-agents.md](for-ai-agents.md).

**6. Keep the token private.** Anyone with it can use your Pinggy Pro plan. Don't show it in screenshots or chats, and don't put it in a repository. Keep `.env` readable only by you (on macOS and Linux: `chmod 600 .env`). If the token leaks, regenerate it in the Pinggy dashboard, then enter the new one in simple-ars. The old token then stops working everywhere it was used.

**7. If it doesn't work.**

| Message | What to do |
|---|---|
| Pinggy Pro needs an access token (`token_missing`) | No token is set. Enter it in the console, or set `SIMPLE_ARS_PINGGY_TOKEN` (step 5). |
| Pinggy did not accept the access token, or This is not a Pinggy Pro access token (`token_invalid`) | The token is wrong, was regenerated, or was not copied whole. Copy it again from **Configure Tunnel** or **Manage Tokens**. |
| Could not connect to Pinggy with ssh on port 443 (`connection_blocked`) | The network blocks ssh on port 443. Try another network, such as your phone's hotspot. Behind a proxy, check `https_proxy`. In an AI agent's VM, check that the agent allows this connection (a network permission may be waiting for approval). |
| No ssh client found (`ssh_missing`) | Windows 10 and 11: turn on the optional feature "OpenSSH Client". Linux: install `openssh-client`. macOS has ssh. |

---

## 4. Present

### Title page

The run opens on a title page: your title, the address, the session code, and a large QR code. Leave it up while people come in. Scanning the QR code is the same as typing the session code: the phone shows "You're in" and waits. Under the code you see how many phones have joined ("12 in the audience"); a phone still counts after its screen turns off. In a file with audience names the title page lists the names instead (see [Party games: named mode](#party-games-named-mode)).

The title page has only **Next ▶**.

### Each question

Each question has three states. Only the buttons allowed in that state are shown.

| State | Screen | Buttons |
|---|---|---|
| Idle | Question, options, QR code | Start Vote, ◀ Previous, Next ▶ |
| Voting | Live results (or only the count, with `hide_results`) | Stop Vote |
| Stopped | Final results | Clear Vote, ◀ Previous, Next ▶ |

- A question with `time_limit` stops by itself; see "Timed questions" below.
- When you go to a question, every phone with the page open moves to it by itself within about 2 seconds and waits for Start Vote. When you press Start Vote, phones can answer.
- Each phone gets one vote per round (on a text question with `multiple: true`, any number of answers).
- **Clear Vote** needs two taps: the first changes it to "Tap again to clear". It starts a new round on the same question; everyone can vote again.
- Leaving a question and coming back shows its last round as you left it, with its votes. Only Clear Vote starts a new round. To ask the same question again later (before and after a talk), press Clear Vote, or make two questions with different ids.
- ◀ Previous on question 1 goes back to the title page.
- The same QR code and session code stay on screen on every question and in every state, so latecomers can join any time. They land on the question you are on. (A picture page is the exception: it shows neither; see "Info pages".)
- "Question n of m" at the top counts only choice and text questions. A scoreboard reads "Scoreboard" there; an info page has no top line.

### Keyboard and clicker

The presenter page also takes keys, so you can use a presentation clicker. Most clickers send Page Down and Page Up; some send → and ←.

| Key | Does |
|---|---|
| → or Page Down | Next ▶ |
| ← or Page Up | ◀ Previous |
| Enter | Start Vote when idle, Stop Vote while voting, Start now during a quick-fire reading time |
| ↑ / ↓ | Scroll the answer list or [Show answers] |

- Clear Vote has no key; tap it twice on the screen.
- A key does only what its button can do at that moment: → and ← do nothing while voting.
- Holding a key down sends it once. After a key, the next key works once the screen has changed (about a second).
- Keys with Ctrl, Cmd or Alt are left to the browser.

### simple-ars embed: the presenter screen in your slides

If your slides can be saved as a web page (HTML), the presenter screen can be on a slide, so you do not switch windows.

1. Set a presenter key: add `SIMPLE_ARS_PRESENTER_KEY=1234` to `.env`, or start with `--presenter-key 1234`. Use 4 to 200 letters, digits or symbols found on a standard keyboard, no spaces.
2. On the slide of a question, add a frame to the page, for example `<iframe src="http://localhost:8000/present?q=my-question" width="1280" height="720"></iframe>`. `8000` is your port; `my-question` is the `id` of the question in your question file. Use `localhost`, whatever tunnel you run. For a slide with the title page and its QR code, use `?q=title`; showing that slide goes back to the title page and stops an open vote first. A question in your file cannot have the id `title`.
3. Play the slides in a browser on the computer that runs simple-ars. The first frame shows a box; paste the presenter link or type the key once (the eye icon in the field shows what you typed). Other frames on the page do not ask again, and a frame that is already showing the box takes the key at once.

If each question has its own slide, add `&nav=off` to the address, for example `?q=my-question&nav=off` (core 2.3.0 or newer): the Previous and Next buttons are gone from that slide, and their keys do nothing there. Start Vote, Stop Vote, Clear Vote and Enter still work. It is set for each slide, and it also works for the title page, info pages and scoreboards. Without it the buttons are there, as before. Your other screens, such as Presenter Remote on a phone, keep their buttons; if you move to another question there, the slide shows that one until you open the slide again.

A frame moves the run to its question when its slide is shown, not when the slide is merely loaded, so a deck that loads every slide at once is fine. Reloading the slide never stops a vote. Moving to the slide of another question stops an open vote and goes to that question, as Next does. If the id is not in the file, the frame says so. Slides should hide the other slides (most slide players do); a deck that only fades slides over each other, so that they stay in place, may move to the wrong question. After 8 wrong keys from one visitor (or 40 in all), the key box waits a minute.

### Present from a Claude Slides deck

The `/make-ars-in-html-slides` skill turns a Claude Slides deck and your question file into one HTML file: the deck, with the presenter screen filling each question slide. You open it in Chrome and run the whole talk from that tab. The file is not an artifact. It needs simple-ars 2.1.0 or newer. Get the skill from the repo (Claude Code) or as `make-ars-in-html-slides.zip` from the website (Claude Desktop chat, claude.ai, Cowork), installed as for `/make-ars-questions`.

1. Ask Claude, for example "add my simple-ars questions to my Claude Slides deck". Give it the question file and the deck. Claude offers two ways:
   - **Slides' own export**: you export the deck with Share › Export › Web page and give Claude the file; Claude adds simple-ars to a copy (`<name> (simple-ars).html`). Every slide looks as in Slides. Claude asks before it lets the copy load frames and web addresses.
   - **Claude's own player**: Claude reads the deck itself and builds the file; no export needed. Claude names any slide that may look different from Slides.
2. Claude matches slides to questions (a line `simple-ars: <id>` in a slide's speaker notes, or the question text) and shows you one table. Say yes, or correct it. A slide with several questions can be split into one slide per question; the original deck is never changed. The table also says on which slides the Previous and Next buttons are hidden (simple-ars 2.3.0 or newer); Claude suggests hiding them on slides with one question.
3. Start simple-ars with a presenter key of your own: `uv run simple-ars questions/<talk>.yaml --presenter-key <your key>` (or `SIMPLE_ARS_PRESENTER_KEY` in `.env`). With the same key every time, the link you save in step 5 stays valid.
4. Open the HTML file in Chrome. If Chrome asks to allow access to devices on the local network, allow it.
5. On the first question slide, a box asks for the presenter link. Paste the link simple-ars printed (`…/present?key=…`) and choose "Use this link". It is kept only in this browser, and serves every slide and every deck made by this skill. "Ask me at every presentation (don’t save the link)" keeps it for this sitting only; "Forget link" removes it.

While presenting:

- Arrows, Page Up/Down and the clicker move slides. In a file built with Claude's own player, F is full screen, B a black screen and S a notes window with a timer.
- On a question slide, the bar at the bottom right shows the address and the masked key, with "Redraw" (reloads the presenter screen) and "Link…" (change or forget the link). L on any slide opens the link box too.
- If simple-ars was restarted with another key, the deck asks for the new link once; every question slide then uses it.
- If a slide says "simple-ars doesn’t answer", simple-ars is not running at that address: start it, or paste the new link with "Link…".
- Without a link the deck still works; question slides show as plain slides.

Limits:

- Enter goes to the deck, not to simple-ars: start and stop voting by clicking the button on the presenter screen.
- Going back to a question slide moves the run to that question again.
- The deck notices a new key only with simple-ars 2.2.3 or newer. With an older one, the presenter screen shows its own key box: use "Link…" or L.
- A file made from Slides' export is as big as the export (tens of MB with videos); in a plain chat it may be too big to upload. Use Claude's own player then.
- In a file built with Claude's own player, slides with shapes, icons, connectors, animations or live embeds may look different (Claude names them), and embedded pages are display only: they can't be clicked.
- A deck with videos may not work in a plain chat; Cowork with a folder works. Without the videos, each video slide shows its still picture.

### Present from a PowerPoint deck

With the simple-ars add-in, the presenter screen is in a box on your PowerPoint slides; see [Present from PowerPoint](https://samsonchen.github.io/simple-ars/#powerpoint). The `/make-ars-in-powerpoint` skill puts the boxes in for you: it takes your `.pptx` and your question file and gives you a new copy of the deck. Get it from the repo (Claude Code) or as `make-ars-in-powerpoint.zip` from the website (Claude Desktop chat, claude.ai, Cowork), installed as for `/make-ars-questions`.

1. Ask Claude, for example "add my simple-ars questions to my PowerPoint", and give it the deck and the question file.
2. Claude matches slides to questions (a line `simple-ars: <id>` in a slide's speaker notes, or the question text) and shows you one table. A box fills the whole slide and covers what is on it; a question can also go on a new, empty slide. Say yes, or correct it.
3. Claude saves `<deck name> (simple-ars).pptx`. The original is never changed.
4. Add the add-in on the computer you present from, start simple-ars, play the slide show from a question slide and paste the presenter link once. Go through the whole deck before your talk.

The skill needs a normal `.pptx`: save a `.ppt`, a deck with macros or a deck with a password as `.pptx` first. A deck made in Claude Slides can be exported as PowerPoint for this skill, or as a web page for `/make-ars-in-html-slides`.

### Timed questions

Add `time_limit` (whole seconds, 5 to 600) to a choice or text question, for example `time_limit: 20`. It is an error on a scoreboard.

- Before you press Start Vote, the projector says so under the question: "Time limit: 20 seconds", and each phone shows "Time limit: 20 seconds".
- When you press Start Vote, the line under the question on the projector becomes "Time left", a large number and a bar that shrinks to zero (both turn amber in the last 5 seconds). Every phone shows a small line under the question ("12 s left", or "1:30 left" from 60 seconds), whether or not that phone has answered. After the vote, the projector still shows "Time limit: 20 seconds".
- One second after zero the server stops the vote by itself, exactly as if you had pressed Stop Vote; answers tapped at the last moment still count.
- Stop Vote still ends the vote early. Clear Vote, then Start Vote, gives a fresh countdown.
- `events.jsonl` records who stopped the vote: `by` is `presenter` or `time`.

### Quick-fire questions

Write `time_limit` with two numbers, `time_limit: [5, 20]`: seconds to read (0 to 60), then seconds to answer (5 to 600). Use it when the room must read the question first, then answer fast. With `[0, 20]` there is no reading time, and the question is a **speed round** (the Chinese screens call it by its Chinese name): the [Next] button reads "Next: Speed round ▶"; pressing it opens voting at once, and the line above the title says "Speed round · Voting". If you reach it with ◀ Previous, both screens say "Speed round: 20 s to answer". Phones need 1 to 3 seconds to follow you to a new question, so with 0 the audience loses that much answer time; `simple-ars --check` warns when the answer time is under 10 seconds.

An answer time of 0 means no time limit: voting opens by itself and runs until you press Stop Vote. `time_limit: [0, 0]` opens voting the moment you reach the question; the [Next] button before it reads "Next: answering opens ▶". It is not a speed round and shows no countdown. `time_limit: [5, 0]` shows the reading countdown, then opens voting with no answer countdown. A single `time_limit: 0` is an error; write `[0, 0]`.

- The [Next] button before a quick-fire question reads "Next: Quick-fire ▶" (also on the title page and on scoreboards).
- Pressing it shows the question at once. The projector shows "Voting starts in 5" with a bar (the small line above the title says "Quick-fire"); phones show the options grayed out and "Voting starts in 5 s".
- When the reading time ends, voting opens by itself and counts down as described under "Timed questions", then stops by itself.
- During the reading time, the button is labelled [Start now] and opens voting early. Previous and Next are blocked until voting has started.
- Clear Vote on a quick-fire question runs it again: the votes are cleared and the reading countdown starts at once, as with Next.
- If you come back to a quick-fire question you already stopped, its results show again and nothing starts.
- If you reach a quick-fire question with ◀ Previous, nothing starts by itself (`[0, 0]` is the exception: it opens voting either way). Both screens say "Quick-fire: 5 s to read, 20 s to answer", and [Start Vote] runs the reading time, then the answering time.
- `events.jsonl` records `reading_started`, and `voting_started` and `voting_stopped` carry `by`: `presenter` or `time`.

### Text questions

- The word cloud first shows answers as typed. After Claude groups them (usually 5–15 seconds), the cloud switches to grouped words, and the list on the right shows themes with counts. A small "Grouping…" label shows while Claude is working.
- Words keep the audience's own language. A group that merged answers in different languages is drawn with each wording on its own line inside a circle, e.g. "cooking" over "cocinar".
- Click a word or circle to hide it from the projector. A "Hidden: … ✕" chip appears below the cloud; click it to bring the word back.
- Answers that are abusive, hateful, sexual, or aimed at a person are hidden automatically. To turn this off, along with the name check, write `ai_moderation: false` at the top of the file.
- After Stop Vote, **Show answers** lists every answer as typed. Automatically hidden ones are under "Hidden (n)". This is on the projector too, so check before you click it.

**Sorting answers (`sort_answers`).** Give a text question an instruction, and the AI orders its answers once you press Stop Vote:

- **A pick:** `sort_answers: "pick the 3 most innovative answers"`. Show answers lists the 3 picks first, highlighted, then a line "Other answers" and the rest. Several answers with the same idea count as one idea, so the 3 picks are 3 different ideas.
- **A ranking:** `sort_answers: "most practical first"`. All answers are numbered in that order, with nothing highlighted.
- A short line on top says what the order means (e.g. "Top 3 most innovative"), in the file's `language`.
- The sort runs right after the last grouping pass and usually takes 5–20 seconds (on an answer list it also runs while people answer; see "Answer lists" below). If you open Show answers before it's done, the list shows "Sorting…" and re-sorts by itself when the sort arrives. If it fails twice, the list says "Couldn't sort" and keeps the original order.
- The AI only orders the answers: it can't add, remove or reword one, and automatically hidden answers are not sent to it.
- It uses a stronger model than grouping: Sonnet with Claude, `gemini-4-hydrogen-medium` with Antigravity (or your `--ai-model`). With an AI API: `SIMPLE_ARS_AI_SORT_MODEL` if set, else the same model as grouping (`--ai anthropic` with no model set: `claude-sonnet-5-5`).
- Without an AI CLI, the answers stay in the order they came in.
- `answers.csv` gets the order in its `rank` column.

**Answer lists (`word_cloud: false`).** A text question with `word_cloud: false` shows the answers as a list on the projector, while voting and after Stop, instead of a word cloud.

- Without `sort_answers` the newest answer is on top, so the list moves as answers arrive.
- With `sort_answers` the AI sorts the list while people answer, at most every 20 seconds, and once more after Stop. Answers that came after the last sort show on top, newest first, until the next sort. The numbers and the line on top stay while it sorts again.
- With AI moderation on (the default), an answer shows only after the AI has checked it, usually within 5–15 seconds; the list says "3 being checked" for those waiting. With `ai_moderation: false`, or when the AI is not working, answers show at once.
- Tap an answer to hide it. It moves to "Hidden (n)" at the end of the list; tap it there to bring it back.
- Scroll with the mouse wheel, by touch, or with ↑ and ↓.
- With `hide_results: true` only the count shows while voting; the list appears after Stop.

**Several answers per person (`multiple: true`).** On a text question each person can send as many answers as they like. After each send the box clears and the phone says "Sent 3. You can send another."; a sent answer can't be changed or taken back. The projector shows both counts, for example "12 answers · 8 people", and so does the report. It works with a word cloud or an answer list.

### Questions from the audience

To collect questions from the audience at the end of a talk, put these four keys on one text question (the last item of `questions/sample.yaml`):

```yaml
  - id: your-questions
    type: text
    title: "Your questions"
    time_limit: [0, 0]          # answering opens when you get here, no time limit
    word_cloud: false           # a list instead of a word cloud
    multiple: true              # several questions per person
    sort_answers: "most asked first; put questions that ask the same thing next to each other"
```

Press Next onto it: voting opens at once, questions appear in the list, and you scroll through them and answer. Leave out `sort_answers` to keep the newest on top. Press Stop Vote when you are done. If you press ◀ Previous by mistake after Stop, Next brings the list back.

### Quiz questions

Add `answer:` to a choice question and it has a correct answer. Start from `questions/sample-quiz.yaml` (anonymous, a short training check), or use `answer:` in a party file.

```yaml
  - id: lift
    type: choice
    title: "During a fire, which way do you leave?"
    options: ["The lift", "The stairs"]
    answer: 2          # the second option; or answer: "The stairs"
```

- **The answer.** A number counts from 1. A text must be exactly one option's text. `answer:` on a text question or a scoreboard is an error ("answer is only for choice questions"), and so is a number outside 1 to the number of options.
- **While voting.** The projector shows the options (numbered, without bars), the response count and "results after Stop", like `hide_results`.
- **After Stop Vote.** The correct option's bar is green, labeled "Correct". In a named file the "Fastest" panel reads "Fastest correct" and lists only those who answered correctly.
- **On phones.** After Stop, each phone shows only its own result: "Correct! 3.1 s", "Not this time. The answer was: …", or "You didn't answer this one. The answer was: …". In a named file it adds "You're #2 · 3 points". Phones never show counts, bars or other people's names.
- **Points.** If any question in the file has an `answer:`, points are correct answers only. Ties go to the lower total time over the correct answers, then to the audience member who answered more. Text questions and choice questions without `answer:` never score. A file with no `answer:` keeps the old rule: one point per answered question. The scoreboard works as described under "Party games" below, but anonymous quiz files have no scoreboard; the result is on each phone and in the files.
- **Files.** `answers.csv` has a trailing `correct` column (`yes` or `no`; blank for questions without an answer). `scores.csv` has a `correct` column after `answered`.

#### Select all that apply

A choice question can let each audience member tick every option that applies. Write more than one answer, `answer: [1, 3]` (numbers or exact option texts), or write `multiple: true` (with or without `answer:`; without it, it is a plain poll):

```yaml
  - id: keep-clear
    type: choice
    title: "Which of these must never be blocked?"
    options: ["Fire exits", "Fire extinguishers", "The printer", "Alarm buttons"]
    answer: [1, 2, 4]
```

- **On phones.** "Select all that apply" shows above the options. Audience members tick one or more boxes and press [Send vote]; the vote cannot be changed after that. After Stop, each phone's own result lists all the right answers.
- **On the projector.** The same line shows under the title. Each bar shows what share of the people who answered ticked that option, so the bars can add up to more than 100%. The count is the number of people who answered. After Stop every correct option is green.
- **Points.** A point only for exactly the right set: a missing or an extra tick scores nothing.
- **"None of these".** Audience members must tick at least one option, so "none of them" can't be answered by ticking nothing: add an option such as "None of these" and make it the answer.
- **Files.** In `answers.csv` the `answer` column lists the ticked options joined with `; ` and `option` their numbers, such as `1;3`.

### Pictures

A choice or text question can have a picture, and options can be pictures (`image:`; see the [question-file reference](https://samsonchen.github.io/simple-ars/question-file.html#pictures) and `questions/sample-pictures.yaml`).

- **Zoom on phones.** Tapping a picture opens it full screen inside the page, with pinch zoom; it never counts as a vote. Tap Close to go back. To choose a picture option, people tap its letter or the frame around the picture.
- **When phones load them.** A phone first loads the pictures of the question you are on, then at once the next question's pictures, while people are still answering. On the title page it loads question 1's. A picture that fails to load is tried again about 2 seconds later. Phones never load further ahead than the next question.
- **The next question is on the phones early.** During the current vote, the next question's pictures are already on the phones. Phones don't show them, but a determined audience member could find them in the browser's developer tools. For a graded test, you decide whether that matters.
- **Preload counter.** When the next question has pictures (on the title page: question 1), the right end of the status line shows a small download icon and how many phones have all of them.
  - Named file: `37 / 42`: 37 phones have the pictures, out of 42 audience members with a name seen in the last 30 seconds.
  - Anonymous file: `37`: only the phones that have them.

  When the first number reaches the second, every phone has the next question's pictures, and you can press Next. A phone that leaves (closes the page or loses its connection) drops out of both numbers after 30 seconds. A slow phone that is still loading stays in the total, so you can see someone is not ready yet. The counter is shown only to you, never on phones, and only when the next question has pictures.

### Info pages

An info page (`type: page`) is a slide for the projector: a break, a section title, a diagram. It has a `title` and either `text` or an `image`, never both. See the [question-file reference](https://samsonchen.github.io/simple-ars/question-file.html#info-pages), `questions/sample.yaml` (a break page) and `questions/sample-pictures.yaml` (a picture page and a text page).

```yaml
- id: break
  type: page
  title: "Break · back at 10:30"
  text: |
    - Coffee is in room 204
    - Restrooms are down the hall
- id: diagram
  type: page
  title: "How the pump works"
  image: figures/my-talk/pump.png
```

- **Text page.** The title, an optional subtitle and the text, with the QR code and ◀ Previous and Next ▶. A line starting with `- ` is a bullet. A page with only a title works as a section title.
- **Picture page.** The picture fills the screen, keeping its shape. It shows no QR code, session code, logo or credit line, only the Previous and Next buttons, a small tunnel-status box under Previous and, when the next question has pictures, the download counter under Next. They show briefly when the page opens and whenever the mouse moves, and stay while the mouse is on them; they fade 0.3 seconds after the mouse stops elsewhere. On a touch screen a tap shows them for 3 seconds; a tap while they are hidden only shows them. The title is not drawn on the screen; the terminal and the report use it. Latecomers cannot see the QR code during a picture page, so when people are still joining, show it on a text page or a question.
- **Picture size.** The picture is shown as it is, never shrunk. Use the projector's size, about 1920×1080. `--check` prints a line such as `Info-page pictures: 1, 2.1 MB in all (presenter only, not shrunk)`.
- **Buttons.** Only ◀ Previous and Next ▶. Nothing is voted on a page, and it gives no points.
- **Phones.** They show the waiting card and nothing of the page. Phones never download a page's picture. In a named file, an audience member without a name can still type one.
- **Report.** An info page is listed by its title only.

### Party games: named mode

Put `audience: named` at the top of the file (under `language`) and the app becomes a party game. Start from `questions/sample-party.yaml`: a short wedding game with three choice questions, a text question, a halftime scoreboard and a final one.

```yaml
audience: named

questions:
  - id: halftime
    type: scoreboard
    title: "Halftime"
    subtitle: "Who is ahead so far?"
```

- **Names.** A phone asks for a name before anything else. It must be 1 to 20 characters. Two audience members can have the same name; the second shows as "Amy (2)". An audience member can tap "change" on the phone and pick another name while you are on the title page, and it changes everywhere at once. Once you move to the questions, names stay put. Audience members who join late still type their name once, and one whose name was turned down can always pick another one. A phone with no name can't answer.
- **Name check.** The same AI as the word cloud (Claude Code, Antigravity, Codex or the AI API you set up) checks new names in batches, with the same standard as answers: abusive, hateful, sexual or person-targeting names are refused. Until a name is checked, and if it is refused, the projector shows "Audience 7" instead; someone whose name is refused sees "Please choose another name" on their phone. There is no button to hide a name by hand. If the AI fails three times in a row or isn't installed, names are shown unchecked and the status line says "Names are not being checked".
- **No name check.** The check is on by default (`ai_moderation: true`). Add `ai_moderation: false` under `audience: named` to skip the check: each name shows on the projector as soon as it is typed, with no wait and no warning. The AI then also hides no text answers. Use it for a class you know, where speed matters more than screening.
- **Title page.** It lists the audience members who have joined ("12 in the audience", up to 30 names, the newest fading in).
- **After Stop Vote.** A "Fastest" panel shows the 5 fastest audience members, from 5th to 1st, with 1st larger; the QR code gets smaller but stays. Time is measured by the server from Start Vote to the answer. [Show answers] on a text question shows the name beside each answer.
- **Scoreboard.** An item with `type: scoreboard` (a `title`, an optional `subtitle`, nothing else) shows the top 10 when you arrive on it: places 10 to 4 appear together, then 3, 2 and 1 one at a time, with 1st larger. Put one halfway and one at the end. Scoreboards are allowed only when `audience: named`. Phones show a short waiting message.
- **Points.** One point for each question an audience member answered (in a file with `answer:`, one point for each correct answer; see "Quiz questions"). Ties go to the lower total time. A question counts once: the first round you stop. If you press Clear and run it again, the new round counts instead; going back to a question without Clear gives no new points. [Clear Vote] removes that question's score, so the next stopped round counts (if you leave without stopping a new round, that question scores nobody).
- **Files.** In `runs/<date-time>/` on your laptop only: `answers.csv` gets the audience member's name in its `name` column, `names.csv` lists every name typed with its check result, and `scores.csv` is the scoreboard. Phones never see counts or other people's names, only their own quiz result.

### Status line

The bottom line of the presenter screen: the tunnel status on the left, the credit line in the center, and the preload counter (download icon and numbers) on the right when the next question has pictures.

| Text | Meaning |
|---|---|
| Public URL ready | Phones anywhere can reach you. |
| Download icon 37 / 42 (right end) | How many phones have the next question's pictures; see "Pictures" above. |
| Tunnel starting… / Tunnel reconnecting… | Wait; phones may not reach you right now. |
| Public URL not reachable from this laptop yet | Usually a slow address lookup on the laptop itself; phones are normally fine. It clears within about a minute. |
| Public URL may not pass votes — check the tunnel | Your own tunnel or proxy (`--public-url`, `--cloudflare-tunnel-config`) answers, but votes may not get through it. Send a test vote from a phone; if it doesn't arrive, check the tunnel's settings or use the Quick Tunnel. |
| Same Wi-Fi only (--no-tunnel) | Only phones on the same network can join. |
| AI grouping unavailable — showing raw answers | Text questions show answers as typed. See Troubleshooting. |
| Names are not being checked | Named files only: the AI name check is not working, so audience names show unchecked. |
| Server not responding… | The app stopped or the laptop is overloaded. |

If the tunnel restarts, its address changes. The QR codes update by themselves and an amber banner says "Tunnel restarted — audience needs to rescan". Ask people to scan again.

---

## 5. What the audience sees

1. They scan the QR code (or open the address and type the session code). The phone goes to the question you are on, or waits if you are still on the title page.
2. While you are on a question but haven't started: the question and "Waiting for the presenter to open voting".
3. While voting: options to tap, or a text box, then a Send button. On a select-all question they tick every option that applies, then press Send vote.
4. After sending: "Vote received. Thank you." On a text question with `multiple: true` the box clears and "Sent 1. You can send another." shows instead.
5. When you move to another question, their page follows.
6. On a scoreboard or an info page: a waiting card.

Where the phone's network allows it, voting start and stop show on phones at once. Other phones check every 2 seconds. The Quick Tunnel is for audiences of up to about 100 people; for more, use your own Cloudflare named tunnel (`--cloudflare-tunnel-config`, [tunnel-setup.md](tunnel-setup.md) §2).

Phones never see results. The page doesn't open other tabs, ask for permissions, play sound, or run in the background.

---

## 6. After the talk

Each run has its own folder, `runs/<date-time>/`:

| File | Contents |
|---|---|
| `sessions.csv` | One row per round, written when you clear it, move to another item or stop the run: question, start and stop time, total, results. Opens in Excel, Chinese included. |
| `answers.csv` | Every answer, choice and text, with its grouped word, theme, whether it was hidden, and its `rank` when the question has `sort_answers`. The last columns are `name` (blank in anonymous runs), `seconds` (time from Start Vote to the answer), `option` (the option number of a choice question) and `correct` (`yes` or `no` for a question with an `answer:`, otherwise blank). |
| `names.csv` | Named runs: one row per name typed (`device_id`, `guest_number`, `name`, `check`, `reason`, `set_at`, `current`). |
| `scores.csv` | Named runs with a scoreboard: `place`, `name`, `device_id`, `points`, `answered`, `correct`, `total_seconds`. Written when a scoreboard is shown and when the run ends. |
| `events.jsonl` | Every action and vote, in order. |
| `ai_calls.jsonl` | Every Claude call in full: prompt, output, time, cost, errors. |
| `state.json` | Where the run was, saved after every change. |
| `questions/` | A copy of the question file and its pictures, as they were when the run started . The report uses this copy. |
| `run.lock` | Present while simple-ars has the folder open. |
| `ars_report_<date-time>.pdf` | The PDF report, if you made one (below). |

**PDF report.** When you press Ctrl-C, simple-ars asks:

```
Make a PDF report of this run with an AI summary? [y/N]
```

Enter means no. Type `y` for a report with:

- the number of questions and responses, and an estimate of how many phones answered (simple-ars only sees phones that answer, so phones that only opened the page are not counted);
- a short AI summary of the whole talk, and one for each question, marked as AI-written;
- each poll's results as a bar chart, and each text question's themes and every answer, in the AI's order, with its picks highlighted.

In a run with audience names, the report ends with a table for each question: every audience member's name, answer, whether it was right (quiz questions only) and how many seconds they took, fastest first.

The report is written in the question file's `language`: `en` in English, `zh-TW` in Traditional Chinese, `bilingual` in both (headings as "English / 中文", sentences in English with the Chinese below). The AI summary follows the same setting, also in a report made later.

The summary is one more AI call over all the answers, with Sonnet (the sort model for Antigravity, Codex and the AI APIs). It usually takes 10–30 seconds, and with Antigravity up to a minute, including the safety test; a slow local model can take longer. If it fails, the report is made without it. The call is saved in `ai_calls.jsonl` like the others. If AI grouping was unavailable during the talk, the question says `Make a PDF report of this run?` and the report has no summary.

To make a report later, or again (for example after you have logged in to Claude):

```bash
uv run simple-ars-report runs/20261204-140544             # summary by the AI the run used
uv run simple-ars-report                                  # the newest run under runs/
uv run simple-ars-report runs/20261204-140544 --no-ai     # results only, no AI call
uv run simple-ars-report runs/20261204-140544 --ai antigravity
uv run simple-ars-report runs/20261204-140544 --ai codex
uv run simple-ars-report runs/20261204-140544 --ai openai      # or anthropic; reads the same .env
```

If a run did not stop (for example the computer shut down during the talk), `simple-ars-report` first finishes it from `state.json`, with no AI call, prints `This run did not stop (the computer may have shut down). Finished it from state.json: N questions with answers.` and then makes the report. If the question file was changed after the talk so that a question's answers no longer fit it, those answers are written as they were recorded, and the tool says so. A run from an older simple-ars has no copy of its question file; the tool then says which file it used. While simple-ars is still running on that folder, the tool says `This run is still going. Stop simple-ars first, then make the report.`

It writes `runs/20261204-140544/ars_report_20261204-140544.pdf` (`--out FILE` to put it elsewhere). The PDF is printed by Chrome, Edge, Chromium or Brave without opening a window. If none is installed, you get the same report as an HTML file: open it in a browser and print it to PDF. To choose the browser, set `SIMPLE_ARS_BROWSER` to its path. Linux usually comes with Firefox only, which can't print the PDF: install Chromium (`sudo apt install chromium-browser` or `sudo snap install chromium`). Google Chrome has no ARM64 Linux build, so use Chromium on ARM computers.

---

## 7. AI grouping and cost

Text questions call `claude -p` with the Haiku model, using your own Claude login (or `agy -p` with `--ai antigravity`, `codex exec` with `--ai codex`, see §1). While answers arrive, it is called at most once every 5 seconds, plus once after Stop Vote if new answers came in. A busy question uses a few dozen calls; each counts against your Claude plan's usage.

A question with `sort_answers` makes one more call after Stop Vote, with Sonnet instead of Haiku (Antigravity: `gemini-4-hydrogen-medium`; Codex: medium reasoning effort). It takes about 5–20 seconds. On an answer list (`word_cloud: false`) it also runs while people answer, at most every 20 seconds.

The terminal prints one line per call, for example:

```
[14:40:08] AI round 1 [one-word]: grouping 13 answers with claude -p…
[14:40:21] AI round 1: done in 12.7s: 9 terms, 4 themes, 0 hidden
```

With Antigravity, calls take about 5–10 seconds and `ai_calls.jsonl` records token usage instead of a cost; usage counts against your Google plan's limits. With Codex, calls take about 4–6 seconds, `ai_calls.jsonl` records token usage, and usage counts against your ChatGPT plan's limits.

With an AI API (`--ai openai` or `--ai anthropic`, see §1), `ai_calls.jsonl` records the tokens each call used. A hosted API bills your account for them; a local model costs nothing per call but is often slower. Anthropic's Haiku groups in 1–3 seconds; a large local model can take about 20 seconds, and the cloud shows raw answers until then.

If the AI is missing, not logged in, not reachable, or fails 3 times in a row on one round, that round shows answers as typed. Polls are not affected.

---

## 8. Before every talk

Allow 10 minutes:

1. Check that `claude -p "Reply with the word OK."` prints `OK` (or `agy -p "Reply with the word OK."` if you use `--ai antigravity`, or `codex exec --skip-git-repo-check "Reply with the word OK."` if you use `--ai codex`; see §1). With an AI API, check that `.env` is in the folder you start from, and that a local model's server is running and reachable from this computer.
2. Start the app on the computer and network you will use: the laptop at the venue, or your home or office computer if you run it there (see "Running it on another computer" in §3).
3. Wait for "Public URL ready" on the status line, and check the terminal shows `AI grouping ready` (with Antigravity: `… tools locked`; this takes 15–20 seconds; with Codex: `… tools locked`, about 10–15 seconds; with an AI API it names the model and address).
4. Turn Wi-Fi off on your own phone and scan the title-page QR code over mobile data.
5. Go to a question, Start Vote, send a vote from your phone, and check it appears.
6. Do the same for one text question and check the cloud appears.
7. Restart the app so the real run starts clean, and open the new Presenter address.

More on tunnels and venue networks: [tunnel-setup.md](tunnel-setup.md).

---

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| "cloudflared not found" | macOS: `brew install cloudflared`. Windows: `winget install --id Cloudflare.cloudflared -e`, then open a new terminal. Linux: download `cloudflared-linux-amd64` (or `cloudflared-linux-arm64` if `uname -m` prints `aarch64`) from https://github.com/cloudflare/cloudflared/releases/latest into `~/.local/bin` and `chmod +x` it. Or start with `--no-tunnel` for same-Wi-Fi only. |
| Error about `~/.cloudflared/config.yaml` | Quick Tunnels won't start while that file exists. Rename it while presenting. |
| "Tunnel attempt 1 failed (… status 429 …); retrying" | Cloudflare limits how many Quick Tunnels one network can create in a short time. The app tries up to 5 tunnels in all. If it still fails, wait a few minutes before starting again, or connect the laptop to your phone's hotspot. Avoid restarting the app many times in a row before a talk. |
| "Tunnel failed its test; starting a new one in 3 s (try 2 of 5)" | Nothing to do; wait. |
| "Tunnel failed: cloudflared could not create a working tunnel after 5 tries" | Try again later: Cloudflare may be refusing new tunnels from your network for a while. Or connect the laptop to your phone's hotspot, or use `--public-url` with your own tunnel, or `--no-tunnel` (same Wi-Fi only). |
| Tunnel never becomes ready | The venue network may block it. Connect the laptop to your phone's hotspot, or use your own tunnel (`--cloudflare-tunnel-config` or `--public-url`). |
| A Pinggy message (`token_missing`, `token_invalid`, `connection_blocked`, `ssh_missing`) | See [Pinggy Pro](#pinggy-pro), step 7, and [tunnel-setup.md](tunnel-setup.md) §3. |
| Presenter page says the key is missing or out of date | The app was restarted as a new run. Open the new Presenter address from the terminal, or type the key in the box. To keep one key for every run, set `SIMPLE_ARS_PRESENTER_KEY` in `.env`. |
| "AI grouping unavailable. claude said: Not logged in" (or a message about `claude setup-token`) | Claude Code on this laptop is not logged in, or its login expired. Run `claude` in a terminal and log in, check that `claude -p "hi"` answers, then restart the app. Details of any failed call are in `ai_calls.jsonl`. |
| "AI grouping unavailable. agy -p said: … authentication required" | Run `agy` in a terminal, log in with Google, check `agy -p "hi"` answers, then restart. |
| "AI grouping unavailable. codex exec said: …" (not installed or not logged in) | Install Codex with `npm install -g @openai/codex` (this needs Node.js) or on macOS `brew install codex`, run `codex login`, check that `codex login status` prints `Logged in using ChatGPT`, then restart. |
| "… invalid model selection … run `agy models`" | Your account doesn't have the default model. Run `agy models` and start with `--ai-model <name>`. |
| "can't reach http://…" or "can't reach the Anthropic API" (AI API) | The address in `SIMPLE_ARS_AI_BASE_URL` is wrong, or the server isn't running or isn't reachable from this computer. Try `curl <address>/models` for an OpenAI-compatible server. |
| "the server refused the API key" or "the API key was refused" (AI API) | Check `SIMPLE_ARS_AI_API_KEY` in `.env`, or in your terminal, which wins over `.env`. |
| "HTTP 404: no such model or address" (AI API) | Check `SIMPLE_ARS_AI_MODEL`, and that `SIMPLE_ARS_AI_BASE_URL` ends in `/v1` for most OpenAI-compatible servers. |
| "InvalidURL: Invalid port …" mentioning NO_PROXY (AI API) | The HTTP library can't read one of the proxy settings (`NO_PROXY`, `HTTP_PROXY`, `HTTPS_PROXY`); some VMs put `[::1]` in `NO_PROXY`. Fix or remove that entry. A server on the same computer (`http://127.0.0.1:…` or `localhost`) ignores proxy settings and isn't affected. |
| "--ai openai needs a model" | Set `SIMPLE_ARS_AI_MODEL` in `.env`, or start with `--ai-model <name>`. |
| Grouping keeps failing with "timeout after 60s" (AI API) | The model is too slow for the limit. Raise `SIMPLE_ARS_AI_TIMEOUT`, or for a reasoning model set `SIMPLE_ARS_AI_REASONING_EFFORT=low`. |
| "safety test failed" (Antigravity) | This `agy` version let a tool through despite the deny rules, so simple-ars won't use it. Use `--ai claude`, or update `agy` and try again. |
| "safety test failed" (Codex) | This `codex` version could still read or write a file, so simple-ars won't use it. Use `--ai claude`, or update `codex` (`npm install -g @openai/codex`) and try again. |
| A phone says "Please allow cookies in this browser to vote" | The browser is blocking cookies (e.g. some private modes). Use a normal browser tab. |
| Question file error at start | Read the message; it names the question and line. Check that the code is quoted. |
| "Address already in use" | Another copy is running, or use `--port 8001`. |

---

## 10. Current limits

- Editing the question file while the app runs has no effect yet; restart the app to load changes.
- A restart gets a new Quick Tunnel address and a new run, so the audience has to rescan.
- The Quick Tunnel has no uptime guarantee from Cloudflare. If you need a fixed address, see [tunnel-setup.md](tunnel-setup.md).
- Designed for about 100 people at a time.

---

Simple Audience Response System by Samson Chen, https://github.com/samsonchen/simple-ars
