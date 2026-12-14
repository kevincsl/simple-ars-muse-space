# Presenter Remote QR Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A terminal line `Presenter Remote QR:` opens a key-protected page with a QR code of the current public Presenter Remote link.

**Architecture:** `app.py` gets the Presenter Remote URL helper (moved from `__main__.py`), a pure helper that builds the terminal link lines, and the route `GET /present/qr` that renders a small server-side HTML page with the inline SVG from `qr_svg()`. `__main__.py` prints the lines from the helper at start and after a tunnel restart.

**Tech Stack:** Python 3.12, FastAPI, segno (via `qr.py`), pytest with `fastapi.testclient`.

**Spec:** `docs/superpowers/specs/2026-12-14-presenter-remote-qr-design.md` (decisions.md Q49)

## Global Constraints

- Terminal line, exact label and spacing aligned with the others: `Presenter Remote QR: http://localhost:<port>/present/qr?key=<key>`; printed only when `Presenter Remote:` is printed (a public address exists), right after it; printed again after a Quick Tunnel restart, right after the new `Presenter Remote:` line.
- Existing lines (`Presenter:`, `Presenter Remote:`, `Audience:`, `Code:`) keep their exact text (launchers parse them).
- QR content: the current public Presenter Remote link `<engine.public_url>/present?key=<presenter_key>`, rebuilt on every request.
- Page text (i18n keys): `remote_qr_scan` = ("Scan with your phone to run the presenter screen. Don't show this on the projector.", "用手機掃描即可操作講者畫面。請勿投影這個畫面。"); `remote_qr_none` = ("No public address yet, so there is no Presenter Remote link.", "還沒有公開網址，所以沒有 Presenter Remote 連結。"). Language follows the file (`en`, `zh-TW`, or both lines).
- Key check exactly as `/present` (`check_key`), failure → `PRESENTER_FORBIDDEN` with 403.
- Page: `Cache-Control: no-store`, `<meta name="robots" content="noindex">`, no script, user/engine text escaped (`html.escape`). No link to it from the presenter screen. No QR in the terminal. No new CLI option.
- Never edit `docs/muse-space/`. Traditional Chinese only. Stage files by name; never push.

## Review Focus

- Tunnel restart: a reload of an open QR page shows the new address. → Task 1 test `test_remote_qr_follows_new_address`.
- Language `en` must not show the Chinese line, and the bilingual default shows both. → Task 1 test `test_remote_qr_language`.
- The page must work with the presenter cookie alone (the same browser that opened `/present`), like `/present`. → Task 1 test `test_remote_qr_with_presenter_cookie`.
- The key must not appear as readable text on the page (only inside the QR code). → Task 1 `test_remote_qr_shows_current_link` asserts `KEY not in r.text`.
- `--no-tunnel` with a LAN address: whatever `engine.public_url` is, the lines and the page follow it. → Task 1 `test_link_lines_*`.

---

### Task 1: Route, link lines, terminal

**Files:**
- Modify: `src/simple_ars/app.py` (helpers near `title_join_url` ~line 457; route after `/present` ~line 224)
- Modify: `src/simple_ars/i18n.py` (presenter block)
- Modify: `src/simple_ars/__main__.py` (`remote_presenter` ~line 351, restart print ~line 485, startup prints ~line 514)
- Test: `tests/test_api.py`

**Interfaces:**
- Produces: `remote_presenter_url(engine: Engine) -> str` in `app.py` (returns `f"{engine.public_url}/present?key={engine.presenter_key}"`; `__main__.remote_presenter` is replaced by it); `remote_link_lines(engine: Engine, port: int) -> list[str]` in `app.py` returning `[]` when `engine.public_url` is falsy, else `["Presenter Remote: <remote>", "Presenter Remote QR: http://localhost:<port>/present/qr?key=<key>"]`; route `GET /present/qr`.

- [ ] **Step 1: Write the failing tests** in `tests/test_api.py` (use the existing `app`, `engine`, `presenter`, `phone` helpers; `KEY` is the presenter key):

```python
def test_remote_qr_shows_current_link(app, engine):
    from simple_ars.app import remote_presenter_url
    from simple_ars.qr import qr_svg
    r = presenter(app).get("/present/qr")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert qr_svg(remote_presenter_url(engine)) in r.text
    assert remote_presenter_url(engine) == f"http://test.local/present?key={KEY}"
    assert "Don't show this on the projector." in r.text and "<script" not in r.text
    assert KEY not in r.text  # only inside the QR code, never as readable text

def test_remote_qr_needs_key(app):
    assert phone(app).get("/present/qr").status_code == 403
    assert phone(app).get("/present/qr?key=wrong").status_code == 403
    assert phone(app).get(f"/present/qr?key={KEY}").status_code == 200

def test_remote_qr_with_presenter_cookie(app):
    c = phone(app)
    c.get(f"/present?key={KEY}")          # sets the presenter cookie
    assert c.get("/present/qr").status_code == 200

def test_remote_qr_without_public_address(app, engine):
    engine.public_url = None
    r = presenter(app).get("/present/qr")
    assert r.status_code == 200 and "<svg" not in r.text
    assert "No public address yet" in r.text

def test_remote_qr_follows_new_address(app, engine):
    from simple_ars.qr import qr_svg
    engine.set_tunnel("ready", "https://new.example")
    assert qr_svg(f"https://new.example/present?key={KEY}") in presenter(app).get("/present/qr").text

def test_remote_qr_language(app, engine):
    # the fixture file is language: en
    assert "請勿投影" not in presenter(app).get("/present/qr").text
    # bilingual and zh-TW: build an engine from the same fixture text with language changed (see conftest SAMPLE)

def test_link_lines(engine):
    from simple_ars.app import remote_link_lines
    assert remote_link_lines(engine, 8000) == [
        f"Presenter Remote: http://test.local/present?key={KEY}",
        f"Presenter Remote QR: http://localhost:8000/present/qr?key={KEY}",
    ]
    engine.public_url = None
    assert remote_link_lines(engine, 8000) == []
```

Finish `test_remote_qr_language` with a second engine whose question file is the conftest `SAMPLE` text with `language: en` replaced by `language: zh-TW` (assert `請勿投影` present, the English line absent) and by `language: bilingual` (assert both present). Use the same `Engine(...)` construction as the `engine` fixture.

- [ ] **Step 2:** `uv run pytest tests/test_api.py -k "remote_qr or link_lines" -v` → FAIL (404 / ImportError).
- [ ] **Step 3:** Add the two i18n keys (Global Constraints values).
- [ ] **Step 4:** In `app.py`: add `remote_presenter_url` and `remote_link_lines`; add the route. The page reuses the plain look of `PRESENTER_FORBIDDEN` (same inline style approach, `lang` from the file), a centered QR at most `min(80vw, 80vh)` wide with a white quiet zone, the scan line under it; with no public address only the `remote_qr_none` line. Lines come from `ui_strings(engine.qfile.language)`, each in its own `<p>`, escaped.
- [ ] **Step 5:** In `__main__.py`: remove `remote_presenter`, import `remote_link_lines` (and `remote_presenter_url` if still needed); at startup replace the `if engine.public_url: print(Presenter Remote…)` block with printing each line of `remote_link_lines(engine, args.port)`; in the restart callback replace the `Presenter Remote:` print with printing each line (flush=True). Check no other caller of `remote_presenter` remains (`grep -rn remote_presenter src tests tools`).
- [ ] **Step 6:** `uv run pytest -q` → all pass. Then a live smoke check: `uv run simple-ars questions/sample.yaml --no-tunnel --no-browser --no-update-check` (check `--help` for the exact flag names), confirm the terminal shows the `Presenter Remote QR:` line right after `Presenter Remote:`, `curl -s` that URL returns HTML with `<svg`, and a wrong key returns 403; stop it with Ctrl-C (kill the process you started). If `--no-tunnel` gives no public address and so no lines, say so in the report and rely on the tests.
- [ ] **Step 7: Commit** `git add src/simple_ars/app.py src/simple_ars/i18n.py src/simple_ars/__main__.py tests/test_api.py` — subject: "New terminal line Presenter Remote QR: opens a QR code to scan with your phone to get the presenter page".

---

### Task 2: Docs

**Files:**
- Modify: `docs/for-ai-agents.md` (the Presenter key paragraph ~line 171 and wherever the startup lines are listed)
- Modify: `README.md` (startup output example ~line 84 and the `Presenter Remote` paragraph ~line 94)
- Modify: `site/index.html`, `site/zh-tw/index.html` (the Presenter Remote list items ~lines 404–406)
- Modify: `CLAUDE.md` (Status paragraph, one sentence after the Q48 sentence)

- [ ] **Step 1:** for-ai-agents.md: list the new line; say the same page is at the public address (take the `Presenter Remote` link and change `/present` to `/present/qr`), it needs the key like the presenter page, and launchers should treat the line like the other key lines (hold it until links are published).
- [ ] **Step 2:** README: add the line to the example output (same fake host and `Xa9…` key style) and one sentence: open it on the laptop and scan the QR code with your phone to get the presenter page; don't show it on the projector. Site EN and zh-TW: the same sentence in each page's language, what/how only.
- [ ] **Step 3:** CLAUDE.md Status: "Presenter Remote QR (2026-12-14, decisions.md Q49): terminal line to `/present/qr?key=…`, a key-protected page with a QR code of the current public Presenter Remote link."
- [ ] **Step 4:** `uv run pytest tests/test_site.py -q` → pass.
- [ ] **Step 5: Commit** the five files by name — subject: "Docs: the Presenter Remote QR line".
