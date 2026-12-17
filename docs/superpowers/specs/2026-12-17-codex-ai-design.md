# `--ai codex`: OpenAI's Codex CLI as an AI choice (design)

Date: 2026-12-17. Status: approved by Samson (conversation, 2026-12-17).

## Why

Some presenters have a ChatGPT account (even a free one) but no API key and no Claude or Google
account. `--ai openai` needs an API key. The Codex CLI signs in with a ChatGPT account, so it lets
those presenters use AI grouping, sorting, name checks and the report summary.

Marked **experimental** in docs until users with paid accounts confirm it; nobody else is affected
if it breaks, because it is one more `--ai` choice.

## Goals, non-goals

- Goal: `simple-ars --ai codex` and `simple-ars-report --ai codex` work like `--ai antigravity`:
  same prompts, schemas, checks, logging and fallbacks.
- Goal: Mac, Linux and Windows. Windows is covered by unit tests here and listed in
  `docs/todo.md` (Windows) for a real test.
- Goal: the console offers Codex in Settings and in its automatic choice (after Antigravity).
- Non-goal: installing Codex or logging in for the user (hints only, as for agy).
- Anti-goal: any way for audience text to make Codex read or write files, run commands or
  reach the network. A run that can't prove this must not use Codex.

## Approaches

1. **CLI runner, like Antigravity (chosen).** `codex exec` with every tool switched off, from an
   empty temp folder, plus the startup canary test. Reuses the runner interface; works with a
   ChatGPT login, which is the whole point.
2. **OpenAI API through `--ai openai`.** Already exists; needs an API key, which these users don't
   have. No change needed.
3. **Codex app server (`codex app-server`, a long-running process).** Faster calls, but a second
   long-lived child process to supervise, a protocol that changes often, and more code. Not worth
   it for ~5 s calls.

## Tested facts (Codex CLI 0.178.0, free ChatGPT login, macOS, 2026-12-17)

- `codex exec --json --output-schema FILE -` reads the prompt from stdin and prints JSON lines:
  `thread.started`, `turn.started`, `item.completed` (with `item.type == "agent_message"`, `text`
  holding the JSON result), `turn.completed` (with `usage`). A grouping call takes about 5 s.
- `-s read-only` alone is **not safe**: the model read a file in the home folder. Writing was
  blocked.
- With the flags below, a canary test that told the model to use `functions.exec` and to start a
  helper agent got nothing: no file read (local or home), no file written, no fetch.
- `--ephemeral` leaves no copy of the prompt in `~/.codex` (no `sessions/`, nothing in the sqlite
  files).
- stderr carries a warning about approval prompts on every call; it is noise, not an error.

## Design

New module `src/simple_ars/codex.py`, modeled on `antigravity.py`:

- `codex_args(exe, schema_path, model, effort)` →
  `exe exec --ephemeral --ignore-user-config --skip-git-repo-check -s read-only --json
  --disable shell_tool --disable unified_exec --disable code_mode_host --disable multi_agent
  --disable apps --disable plugins --disable browser_use --disable browser_use_external
  --disable in_app_browser --disable computer_use --disable memories --disable tool_suggest
  -c web_search="disabled" -c model_reasoning_effort="<effort>" [-m model] [--output-schema FILE] -`
  (the prompt on stdin; nothing from the audience is on the command line).
- `CodexRunner` (`name = "codex"`, `label = "codex exec"`): same interface as `AgyRunner`
  (`__call__`, `parse`, `check_output`, `message`, `usage`, `kill`, `last`, `model`,
  `sort_model`). The schema goes in a file in the call's temp folder, which is also the working
  folder (`-C` not needed: cwd).
- Model: none by default (the account's default model); `--ai-model` sets it for both kinds of
  call. Reasoning effort: `low` for grouping and name checks, `medium` for the sort call and the
  report summary (the "sort model" slot carries the effort, since the model is the same).
- Output: the runner turns the JSON lines into one JSON object
  `{"result": <last agent_message text>, "usage": ..., "thread_id": ..., "errors": [...]}` and
  returns that as the call's stdout, so `ai_calls.jsonl` and the report log stay one object per
  call. `parse` reads `result` as JSON.
- Errors: non-zero exit, an `error`/`turn.failed` event, or no `agent_message` → `GroupingError`
  with the first useful line. `message` adds hints: not logged in → "run `codex login`"; unknown
  model → "check the name, or leave out --ai-model".
- `tools_locked` (shared with Antigravity: moved to `grouping.py` or kept per module — builder's
  call) runs at startup after the login check; failure → Codex is not used, raw word clouds.
- Install hint: `npm install -g @openai/codex` (all platforms), `brew install codex` on macOS.
- Windows: the exe found by `shutil.which("codex")` may be `codex.cmd` (npm). Only fixed options
  and a temp-file path go on its command line; the prompt goes through stdin. Killing on timeout
  must end the real Codex process, not only `cmd.exe` (use the existing kill helper if the core has
  one for Windows trees; otherwise `taskkill /T /F` on Windows).

Wiring:

- `__main__.py`: `--ai codex` in choices and help; `--ai-model` allowed; runner made with
  `CodexRunner(model=args.ai_model)`; the startup safety test runs for Codex as for agy; the ready
  line shows the model (or "account default") and "tools locked".
- `report.py`: `--ai codex`; runner made the same way; display name "Codex".
- Console: `aidetect.py` gets a Codex check (login check + `tools_locked`), placed after
  Antigravity in `ORDER`; `aiq.py` gets a branch; Settings gets the choice; en/zh-TW strings.
  Separate commit after the core (console rule: core first). The console's `MIN_CORE_VERSION`
  rises only after a core release with Codex.

Docs: decisions.md (new Q, next free number at merge time), README, `docs/for-ai-agents.md` if it
lists AI choices, user manuals (en, zh-TW), website pages that list AI choices, CHANGELOG
`## Unreleased` line, `docs/todo.md` (Windows test of `--ai codex`; paid-account confirmation),
console manual. All say "experimental".

## Left to the builder

- Exact JSON event names beyond those seen above (`turn.failed`, `error`): handle unknown events by
  ignoring them.
- Where `tools_locked` lives (shared helper or a copy per runner).
- Unit tests with a fake `codex` script (and a fake `codex.cmd` path check on Windows logic).
