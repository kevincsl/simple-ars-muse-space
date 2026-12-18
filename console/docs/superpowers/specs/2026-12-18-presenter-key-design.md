# Console: presenter key and a fixed port (for simple-ars embed)

Approved by Samson on 2026-12-18. Needs core 2.0.0 (`SIMPLE_ARS_PRESENTER_KEY`, `/present?q=`, resume removed).

## Why

With core 2.0.0 a slide deck can show the live presenter screen in a frame pointing to
`http://localhost:<port>/present?q=<question id>`. That address must work on every class started from the
console, so the key and the port must stay the same from class to class.

## What changes

1. **Settings › Presenter screen** (a new section, with Save and Cancel like the others):
   - **Presenter key**: a password-style field (typed text shown as *), at least 4 characters, no spaces. Empty
     means a new random key for each class (as today). Stored in `settings.json` as `presenter_key`.
   - **Port**: a number from 1024 to 65535, default 8000, stored as `engine_port`. Used for every class with a
     Quick Tunnel or Same Wi-Fi only. With "My own address" or "My Cloudflare named tunnel" their own port is used,
     and the section says so with that port.
2. The console passes the key to the engine in the environment as `SIMPLE_ARS_PRESENTER_KEY` (not as a flag,
   so it does not show in the process list), only when one is set.
3. The engine always starts on the fixed port above (no more random port). If that port is busy, the class does
   not start and the Class page says which port is taken and that it can be changed in Settings › Presenter screen.
4. The console no longer passes `--new-session` (removed in core 2.0.0).
5. `MIN_CORE_VERSION` becomes 2.0.0, and the README's "Needs simple-ars" line, only after core 2.0.0 is released.

## Not in this work

- A list of question ids or slide links in the console.
- Changing how the console opens the presenter screen (it keeps using the engine's `presenter_url`).

## Checks

- Tests: settings saved and validated (key length, spaces, port range); the engine command has no
  `--new-session`, the environment has the key only when set; the fixed port is used per tunnel choice; a busy
  port gives the message.
- Browser check: the Settings section (Save, Cancel, the note for named tunnel / own address).
- Decisions: console `docs/decisions.md` **C18** (presenter key and fixed port); console quick start (both
  languages) and the console web pages mention the new section.
