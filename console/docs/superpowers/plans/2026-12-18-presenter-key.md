# Console: presenter key and fixed port, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans.

**Goal:** Settings › Presenter screen with the presenter key and the port, so slides with simple-ars embed keep working from class to class.

**Spec:** `console/docs/superpowers/specs/2026-12-18-presenter-key-design.md`. Core side: `docs/superpowers/plans/2026-12-18-simple-ars-embed.md` (done first, on the same branch).

## Global Constraints

Same as the core plan (worktree, commits by name, trailers, never push, languages, no `confirm()`, `textContent`), plus the console rules in CLAUDE.md: console commits are separate from core commits; do not raise `MIN_CORE_VERSION` before core 2.0.0 is released. Decision number **C18**.

### Task 1: Presenter screen settings

Follow `console/docs/superpowers/specs/2026-12-18-presenter-key-design.md`. Files: `console/src/simple_ars_console/settings.py`, `app.py` (settings API), `classrun.py` (env, fixed port, busy-port error, no `--new-session`), `static/js/settings.js`, `static/i18n/en.json` + `zh-TW.json`, tests (`test_classrun.py`, settings tests), `tools/ui_check.py`, `console/docs/decisions.md` (C18), quick starts (both), `console/CHANGELOG.md`. Do not raise `MIN_CORE_VERSION` (that waits for the core release). Commit: "Console: Settings › Presenter screen sets the presenter key and the port, so slides keep working from class to class".
