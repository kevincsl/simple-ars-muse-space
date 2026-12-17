# `--ai codex` in the console (plan)

Split out of the core plan `docs/superpowers/plans/2026-12-17-codex-ai.md` (its Task 5), so the core's docs don't mention the console. Spec: `docs/superpowers/specs/2026-12-17-codex-ai-design.md`. Needs the core's `simple_ars.codex.CodexRunner` (same branch).

Added at Samson's request (2026-12-17): the console web pages (`site/console*.html`, en + zh-tw), the console README, retaken console screenshots, and finding `codex` outside PATH (`find_codex`, like `find_claude`).

### Task 5: Console

**Files:**
- Modify: `console/src/simple_ars_console/aidetect.py` (`ORDER = ("claude", "antigravity", "codex", "openai", "anthropic")`, `_check_codex` like `_check_antigravity` with `CodexRunner(exe=exe)` and the `tools_locked` safety test, `DEFAULT_MAKERS`, detection via `which("codex")` with note `"Codex not found"`, `describe` lists codex), `console/src/simple_ars_console/aiq.py` (`make_call_ai` branch → `make_runner_call(CodexRunner())`), `console/src/simple_ars_console/app.py` (`Literal[...]` and the `ORDER` assert line 236), `console/src/simple_ars_console/static/js/settings.js` (radio `"codex"` after antigravity ~line 207; a help link `https://github.com/openai/codex` near line 355), `console/src/simple_ars_console/static/i18n/en.json` and `zh-TW.json` (`ai.name.codex` / `settings.ai_codex`: "ChatGPT (Codex, experimental)" / "ChatGPT（Codex，實驗性）"; `help.codex_link`), `console/docs/quick-start.md` and `quick-start.zh-TW.md` (a Codex install/login block next to Antigravity's: Node.js, `npm install -g @openai/codex` (macOS also `brew install codex`), then `codex login`), `console/docs/decisions.md` (new row: Codex after Antigravity in the automatic choice), `console/CHANGELOG.md` (`## Unreleased`).
- Test: `console/tests/test_aidetect.py`, `console/tests/test_app.py`, `console/tests/test_support.py` (where they enumerate AIs).

- [ ] **Step 1: Write failing tests:** with fake makers where only `codex` and `openai` pass, `chosen == "codex"`; with `which("codex")` → None, `"codex" in status.missing` and its detail is `"Codex not found"`; `pick(status, "codex")` returns `"codex"` only when available; the settings API accepts `ai: "codex"`; `make_call_ai` with `chosen == "codex"` returns a callable.
- [ ] **Step 2:** `uv run --directory console pytest -q` → new tests fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `uv run --directory console pytest -q` → pass; `uv run --directory console --with playwright python tools/ui_check.py` → pass (if it fails for a reason unrelated to this change, report it rather than fixing it).
- [ ] **Step 5: Commit** console files by name: "Console: ChatGPT through Codex as an AI choice (experimental)".
