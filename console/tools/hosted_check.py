"""Browser check of hosted mode: the console's own page inside another app that reaches the console only through its
own JSON calls (docs/for-ai-agents.md, "Hosted mode").

Runs the real console (fake AI, no network) and, on another port, a stand-in app that serves a copy of the page's
static folder under /app/ with a strict content policy (default-src 'self'; img-src 'self' data:), so the page
can't reach the console by itself. The app's host.js passes every request to Python, which calls the console the
way an app's VM-side shim would. The check then walks the page: no request of the page's own reaches /api/; the
version notice; the class start steps with a faked connection_blocked and gate_failed_no_post; "Checking AI…";
a started class opens the public presenter page and the phone QR page through openUrl; the results come as
downloads through saveFile; pictures come as JSON once; Export; Settings with only what means something in the app; a too-large download names the limit; the Pinggy token is in no answer; Chinese; and the page on a phone
(360 and 430 px wide), where nothing may be wider than the screen.

    uv run --directory console --with playwright python tools/hosted_check.py
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx
import uvicorn
from playwright.sync_api import expect, sync_playwright
from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Route

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from ui_check import Steps, fake_detect, fake_call_ai, free_port, keep_browsers  # noqa: E402
from test_runs import make_run  # noqa: E402

from simple_ars_console import app as app_module  # noqa: E402
from simple_ars_console.aiq import Proposals  # noqa: E402
from simple_ars_console.sets import SetStore  # noqa: E402

STATIC = Path(app_module.__file__).parent / "static"
CSP = "default-src 'self'; img-src 'self' data:"
TOKEN = "hostedFakeToken9"  # a placeholder, never a real Pinggy token
ENGINE_PORT = free_port()  # the class this check starts runs here, never on 8000, which another program may hold

HOST_JS = """
window.SIMPLE_ARS_CONSOLE_HOST = {
  request: (method, path, body) => window.hostRequest(method, path, body === undefined ? null : body),
  openUrl: (url) => { window.hostOpened(url); },
  saveFile: (file) => { window.hostSaved(file.filename, file.mime, file.data.length); },
  pollMs: 1500,
  maxFileBytes: Number(new URLSearchParams(location.search).get("max")) || undefined,
  insets: {bottom: Number(new URLSearchParams(location.search).get("bottom")) || 0},
};
"""


def app_server(scratch: Path):
    """The stand-in app: a copy of static/ (as an app copies it into its build) with host.js before console.js."""
    copy = scratch / "bundle"
    shutil.copytree(STATIC, copy)
    index = (copy / "index.html").read_text(encoding="utf-8")
    (copy / "index.html").write_text(index.replace('<script type="module" src="console.js"></script>',
                                                   '<script src="host.js"></script>\n  '
                                                   '<script type="module" src="console.js"></script>'), encoding="utf-8")
    (copy / "host.js").write_text(HOST_JS, encoding="utf-8")
    seen: list[str] = []
    types = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
             ".svg": "image/svg+xml", ".woff2": "font/woff2"}

    async def serve(request):
        rel = request.path_params["path"] or "index.html"
        seen.append(rel)
        target = (copy / rel).resolve()
        if not target.is_relative_to(copy.resolve()) or not target.is_file():
            return Response("not here", status_code=404)
        return Response(target.read_bytes(), media_type=types.get(target.suffix, "application/octet-stream"),
                        headers={"Content-Security-Policy": CSP, "Cache-Control": "no-store"})

    port = free_port()
    server = uvicorn.Server(uvicorn.Config(Starlette(routes=[Route("/app/{path:path}", serve)]), host="127.0.0.1",
                                           port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx.get(base + "/app/index.html", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    return base, server, seen


class Shim:
    """The app's VM side: calls the console for the page, notes every call, and can change a state answer (a
    start the check can't make happen for real)."""

    def __init__(self, console: str):
        self.console = console
        self.calls: list[tuple[str, str]] = []
        self.patch: Callable[[dict], dict] | None = None  # changes the GET /api/state answer
        self.answers: list[str] = []
        self.opened: list[str] = []
        self.saved: list[tuple[str, str, int]] = []
        self.down = False  # the console can't be reached (an app restarting it after its VM was replaced)

    def request(self, method, path, body):
        self.calls.append((method, path))
        if self.down:
            return {"status": 0, "data": None}
        if not str(path).startswith("/api/"):
            return {"status": 400, "data": {"error": "bad_request", "detail": "not an API path"}}
        if method == "GET":
            r = httpx.get(self.console + path, timeout=60)
        else:
            r = httpx.post(self.console + path, json=body or {}, headers={"X-Console": "1"}, timeout=60)
        self.answers.append(r.text)
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if method == "GET" and path == "/api/state" and self.patch and r.status_code == 200:
            data = self.patch(data)
        return {"status": r.status_code, "data": data}

    def count(self, path):
        return sum(1 for _, p in self.calls if p == path)


def run(page, app: str, console: str, data: Path, steps: Steps, shim: Shim, store: SetStore, seen: list[str]) -> None:
    con_port = console.rsplit(":", 1)[1]

    def area(name):
        page.click(f'.sidebar [data-area="{name}"]')
        expect(page.locator(f'#area[data-area="{name}"]')).to_be_visible()

    def lang(code):
        page.select_option("#language", code)
        expect(page.locator("html")).to_have_attribute("lang", code)

    page.goto(app + "/app/index.html")
    page.locator("#welcome").get_by_role("button", name="English").click(timeout=20000)
    expect(page.locator("#welcome #welcome-add")).to_be_visible(timeout=20000)
    page.click("#welcome-add")
    expect(page.locator("#area .set-row").first).to_be_visible(timeout=20000)
    assert "host.js" in seen and "version.json" in seen and "i18n/en.json" in seen, seen
    assert not [p for p in seen if p.startswith("api/")], seen
    expect(page.locator("#notices")).to_be_empty()
    steps.ok("the page loads from the app's copy under /app/ with relative paths and talks only through host.request")

    # -- pace: the app's pollMs (1500) while nothing is going on is the page's slow pace (5 s) ------------------
    before = shim.count("/api/state")
    page.wait_for_timeout(5600)
    n = shim.count("/api/state") - before
    assert 1 <= n <= 2, n
    steps.ok(f"state asked {n} times in 5.6 s while idle (never faster than the app's pollMs)")

    # -- pictures as JSON, once ----------------------------------------------------------------------------
    stem = next(s for s in store.all_sets() if s.endswith("sample-pictures"))
    area("sets")
    page.locator(f'[data-stem="{stem}"] [data-act="edit"]').click()
    page.click('[data-act="toggle-all"]')
    thumb = page.locator("img.thumb").first
    expect(thumb).to_be_visible(timeout=20000)
    page.wait_for_function("() => [...document.querySelectorAll('img.thumb')].some(i => i.src.startsWith('data:') && i.naturalWidth > 0)")
    srcs = page.evaluate("() => [...document.querySelectorAll('img.thumb')].map(i => i.getAttribute('src') || '')")
    assert all(s.startswith("data:image/") for s in srcs if s), srcs
    pics = [p for _, p in shim.calls if p.startswith("/api/sets/picture?")]
    assert pics and all("as=json" in p and "max_px=480" in p for p in pics), pics
    page.click("#editor-back")
    page.locator(f'[data-stem="{stem}"] [data-act="edit"]').click()
    if page.locator("img.thumb").count() == 0:
        page.click('[data-act="toggle-all"]')
    expect(page.locator("img.thumb").first).to_be_visible()
    page.wait_for_timeout(500)
    again = [p for _, p in shim.calls if p.startswith("/api/sets/picture?")]
    assert len(again) == len(pics), (len(pics), len(again))
    steps.ok(f"editor pictures come as JSON thumbnails ({len(pics)}), and opening the set again asks for none")
    steps.shot(page, "hosted-editor-en")
    page.click("#editor-back")

    # -- export through saveFile ---------------------------------------------------------------------------
    row = page.locator(f'[data-stem="{stem}"]')
    row.locator('[data-act="more"]').click()
    row.locator('[data-act="export"]').click()
    end = time.monotonic() + 10
    while not shim.saved and time.monotonic() < end:
        page.wait_for_timeout(100)
    assert shim.saved and shim.saved[-1][0].endswith(".zip"), shim.saved
    steps.ok(f"Export hands {shim.saved[-1][0]} to the app's saveFile")

    # -- settings: nothing that acts on the console's own computer ---------------------------------------
    area("settings")
    # the app owns the VM's folders, ports, AI and updates: none of that is offered
    for gone in ("#settings-powerpoint", "#settings-sets-dir", "#settings-other", "#open-data", "#support-logs",
                 "#update-check", "#presenter-port", "#settings-ai-check", "#settings-ai-help", "input[data-ai]",
                 'input[data-tunnel="public_url"]', 'input[data-tunnel="none"]'):
        expect(page.locator(gone)).to_have_count(0)
    for kept in ("quick", "named", "pinggy", "pinggy-pro"):
        expect(page.locator(f'input[data-tunnel="{kept}"]')).to_have_count(1)
    expect(page.locator("#presenter-key")).to_be_visible()
    expect(page.locator("#settings-ai-hosted")).to_contain_text("provided by your app")
    page.check('input[data-tunnel="named"]')
    expect(page.locator("#tunnel-config-choose")).to_have_count(0)
    expect(page.locator("#tunnel-config-import")).to_have_count(0)
    expect(page.locator("#settings-tunnel")).to_contain_text("ask your app's AI agent in the chat to set it up")
    page.fill("#presenter-key", "slides-2026")
    page.click("#presenter-save")
    expect(page.locator("#presenter-message")).to_contain_text("Saved.")
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["engine_port"] == ENGINE_PORT
    steps.ok("Settings: only what means something in the app (no folders, port, AI choices, updates, Same Wi-Fi or "
             "own address); the presenter key saves without touching the port; a named tunnel's zip goes to the agent")
    steps.shot(page, "hosted-settings-en")
    area("about")
    expect(page.locator("#area")).to_contain_text("ask your app's AI agent in the chat to save the console's logs")
    expect(page.locator("#area")).to_contain_text("It runs in your app")
    expect(page.locator("#about-to-settings")).to_have_count(0)
    httpx.post(console + "/api/settings", json={"pinggy_token": TOKEN, "ai": "none"}, headers={"X-Console": "1"})
    page.reload()
    area("settings")
    expect(page.locator("#settings-ai-hosted")).to_contain_text("None · provided by your app")
    expect(page.locator("#settings-ai-hosted-bad")).to_have_count(0)  # no AI chosen by the app is not a problem

    # -- the class start steps, faked: connection_blocked, gate_failed_no_post, Checking AI -----------------
    en = json.loads((STATIC / "i18n" / "en.json").read_text(encoding="utf-8"))

    def starting(code, gate=None, stage="tunnel_testing", attempt=2):
        def patch(st):
            st["settings"]["tunnel"] = "pinggy"
            st["class"].update(state="checking" if gate else "starting", set=stem, attempt=attempt, tunnel="pinggy",
                               progress={"stage": stage, "tunnel": "pinggy", "attempt": attempt, "attempts": 3},
                               gate=gate)
            st["tunnel_status"] = {"code": code, "message": en[f"tunnel.{code}"]}
            st["class"]["tunnel_status"] = st["tunnel_status"]
            return st
        return patch

    area("class")
    shim.patch = starting("connection_blocked")
    expect(page.locator(".start-steps")).to_be_visible(timeout=10000)
    expect(page.locator("#class-progress")).to_contain_text("2 of 3")
    expect(page.locator(".start-step")).to_have_count(4)
    steps.shot(page, "hosted-starting-en")
    shim.patch = lambda st: {**st, "class": {**st["class"], "state": "error", "error": "the tunnel did not start",
                                             "set": stem},
                             "tunnel_status": {"code": "connection_blocked", "message": en["tunnel.connection_blocked"]}}
    expect(page.locator("#class-tunnel-status")).to_have_attribute("data-code", "connection_blocked", timeout=10000)
    expect(page.locator("#class-tunnel-status")).to_have_text(en["tunnel.connection_blocked"])
    shim.patch = lambda st: {**st, "class": {**st["class"], "state": "error", "error": "", "set": stem},
                             "tunnel_status": {"code": "gate_failed_no_post",
                                               "message": en["tunnel.gate_failed_no_post"]}}
    expect(page.locator("#class-tunnel-status")).to_have_attribute("data-code", "gate_failed_no_post", timeout=10000)
    steps.ok("class start: the Pinggy steps (try 2 of 3), connection_blocked and gate_failed_no_post in words")
    shim.patch = lambda st: {**st, "ai": {**st["ai"], "state": "checking"}}
    expect(page.locator("#class-start")).to_be_disabled(timeout=10000)
    expect(page.locator("#class-start-form")).to_contain_text(en["class.ai_checking"])
    steps.ok("class start: while the console is looking for an AI, Start waits and says so")

    # -- the page and the console must match -----------------------------------------------------------------
    shim.patch = lambda st: {**st, "versions": {**st["versions"], "version": "9.9.9"}}
    page.reload()
    expect(page.locator("#notices")).to_contain_text("but the console is 9.9.9", timeout=20000)
    expect(page.locator("#class-start")).to_be_enabled()
    shim.patch = lambda st: {**st, "api_version": 2}
    page.reload()
    expect(page.locator("#notices")).to_contain_text("Classes can't be started", timeout=20000)
    expect(page.locator("#class-needs-page")).to_be_visible()
    expect(page.locator("#class-start")).to_be_disabled()
    steps.ok("another console version only shows a notice; another API version also stops class starts")
    shim.patch = None
    page.reload()
    expect(page.locator("#class-start")).to_be_enabled(timeout=20000)
    expect(page.locator("#notices")).to_be_empty()

    # -- the console goes away for a while (the app restarts it) and comes back: the page recovers by itself --------
    shim.down = True
    expect(page.locator("#page-message .toast.error")).to_contain_text("Your app may be restarting it", timeout=15000)
    shim.down = False
    expect(page.locator("#page-message .toast")).to_have_count(0, timeout=15000)
    expect(page.locator("#class-start")).to_be_enabled()
    steps.ok("console unreachable: the page says the app may be restarting it, then reconnects by itself")

    # -- a real class: presenter page and phone QR through openUrl, results through saveFile ---------------
    page.click("#class-start")
    expect(page.locator("#class-running")).to_be_visible(timeout=90000)
    klass = httpx.get(console + "/api/state").json()["class"]
    page.click("#class-open-presenter")
    page.click("#class-phone-qr")
    end = time.monotonic() + 5
    while len(shim.opened) < 2 and time.monotonic() < end:
        page.wait_for_timeout(100)
    public_qr = klass["presenter_remote_url"].replace("/present?", "/present/qr?")
    assert shim.opened[-2:] == [klass["presenter_remote_url"], public_qr], (shim.opened, klass)
    assert httpx.get(public_qr).status_code == 200  # the engine serves the QR page at the public address too
    assert all(f":{con_port}" not in u for u in shim.opened)
    assert len(page.context.pages) == 1  # no tab of the page's own
    steps.ok("running class: Open presenter page and Run the class from my phone go to openUrl with the public addresses")
    steps.shot(page, "hosted-running-en")
    presenter = page.context.new_page()  # the teacher on the presenter page: one round, so there are results
    presenter.goto(klass["presenter_url"])
    presenter.get_by_role("button", name=re.compile("Next")).first.click()
    presenter.get_by_role("button", name=re.compile("Start")).first.click()
    presenter.wait_for_timeout(1500)
    presenter.close()
    page.click("#class-stop")
    page.locator("#class-running .confirm button.danger").click()
    expect(page.locator("#class-results")).to_be_visible(timeout=180000)
    expect(page.locator("#open-results")).to_have_count(0)
    res = httpx.get(console + "/api/state").json()["class"]["results"]
    assert res["zip"], res
    if res["report"]:
        page.click("#open-report")
        end = time.monotonic() + 10
        while not shim.saved[-1][0].startswith("ars_report_") and time.monotonic() < end:
            page.wait_for_timeout(100)
        assert shim.saved[-1][0].startswith("ars_report_"), shim.saved
    page.click("#open-zip")
    end = time.monotonic() + 10
    while not shim.saved[-1][0].startswith("results_") and time.monotonic() < end:
        page.wait_for_timeout(100)
    assert shim.saved[-1][0].startswith("results_") and shim.saved[-1][1] == "application/zip", shim.saved
    steps.ok("finished class: Download report" + (" and" if res["report"] else " (no report here),")
             + " Download results through saveFile, no Open folder")
    steps.shot(page, "hosted-finished-en")

    # -- Results ---------------------------------------------------------------------------------------------
    make_run(data / "runs", "20261201-090000", report=True)
    area("results")
    row = page.locator('[data-run="20261201-090000"]')
    expect(row).to_be_visible(timeout=20000)
    expect(row.locator('[data-act="folder"]')).to_have_count(0)
    row.locator('[data-act="report"]').click()
    end = time.monotonic() + 10
    while shim.saved[-1][0] != "ars_report_20261201-090000.pdf" and time.monotonic() < end:
        page.wait_for_timeout(100)
    assert shim.saved[-1][:2] == ("ars_report_20261201-090000.pdf", "application/pdf"), shim.saved
    row.locator('[data-act="more"]').click()
    row.locator('[data-act="zip"]').click()
    end = time.monotonic() + 10
    while shim.saved[-1][0] != "results_20261201-090000.zip" and time.monotonic() < end:
        page.wait_for_timeout(100)
    assert shim.saved[-1][0] == "results_20261201-090000.zip", shim.saved
    steps.ok("Results: Download report and Download results (zip) through saveFile, no Open folder")
    steps.shot(page, "hosted-results-en")

    # -- too large for the app ------------------------------------------------------------------------------
    page.goto(app + "/app/index.html?max=2")
    expect(page.locator(".sidebar")).to_be_visible(timeout=20000)
    area("results")
    row = page.locator('[data-run="20261201-090000"]')
    row.locator('[data-act="report"]').click()
    expect(row.locator(".row-note.error")).to_contain_text("The limit here is", timeout=10000)
    steps.ok("a file over the app's maxFileBytes is refused with the limit named")

    # -- Chinese ---------------------------------------------------------------------------------------------
    lang("zh-TW")
    area("results")
    expect(page.locator('[data-run="20261201-090000"] [data-act="report"]')).to_have_text("下載報告")
    steps.shot(page, "hosted-results-zh-TW")
    area("settings")
    expect(page.locator("#settings-ai-hosted")).to_contain_text("由你的 app 提供")
    steps.shot(page, "hosted-settings-zh-TW")
    lang("en")
    steps.ok("Chinese: the hosted-mode words")

    # -- secrets and direct requests -------------------------------------------------------------------------
    assert not [a for a in shim.answers if TOKEN in a], "the Pinggy token came back in an answer"
    steps.ok(f"the Pinggy token is in none of the {len(shim.answers)} answers the app passed on")


# Every element that sticks out past the screen's sides (not inside something that scrolls sideways), and text
# squeezed into a column too narrow to read.
OVERFLOW = """() => { const W = document.documentElement.clientWidth; const bad = [];
  for (const e of document.querySelectorAll('body *')) {
    const r = e.getBoundingClientRect();
    if (!r.width || (r.right <= W + 1 && r.left >= -1) || getComputedStyle(e).position === 'fixed') continue;
    let p = e.parentElement, scrolls = false;
    while (p) { if (/(auto|scroll|hidden)/.test(getComputedStyle(p).overflowX)) { scrolls = true; break; } p = p.parentElement; }
    if (!scrolls) bad.push((e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + [...e.classList].join('.')));
  }
  const narrow = [...document.querySelectorAll('h2, h3, .row-title, .field-label, label, .page-desc')]
    .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.width < 60 && e.textContent.trim().length > 12; })
    .map(e => e.className || e.tagName);
  return {wide: document.documentElement.scrollWidth > W, bad: bad.slice(0, 6), narrow: narrow.slice(0, 6)}; }"""


def check_phone(browser, app: str, shim: Shim, store: SetStore, steps: Steps) -> None:
    """The page on a phone (360 and 430 px wide, touch), in both languages: no area, menu, editor or class state is
    wider than the screen, and no title is squeezed."""
    stem = next(s for s in store.all_sets() if s.endswith("sample-pictures"))

    def faked(state):
        def patch(st):
            c = st["class"]
            c.update(state=state, set=stem, attempt=1, tunnel="pinggy", started_at="2026-12-21T10:00:00+08:00",
                     progress={"stage": "tunnel_testing", "tunnel": "pinggy", "attempt": 2, "attempts": 3})
            st["settings"]["tunnel"] = "pinggy"
            if state == "running":
                c.update(presenter_url="http://localhost:8000/present?key=k", ai="claude",
                         presenter_remote_url="https://abcdefgh.a.pinggy.link/present?key=k",
                         presenter_remote_qr_url="https://abcdefgh.a.pinggy.link/present/qr",
                         audience_url="https://abcdefgh.a.pinggy.link/join?code=1234")
            return st
        return patch

    looked = 0
    for width in (360, 430):
        for lang in ("en", "zh-TW"):
            context = browser.new_context(viewport={"width": width, "height": 800}, is_mobile=True, has_touch=True,
                                          locale="en-US")
            context.expose_function("hostRequest", shim.request)
            context.expose_function("hostOpened", lambda url: None)
            context.expose_function("hostSaved", lambda *a: None)
            page = context.new_page()
            page.goto(app + "/app/index.html")
            expect(page.locator(".sidebar")).to_be_visible(timeout=20000)
            page.select_option("#language", lang)
            expect(page.locator("html")).to_have_attribute("lang", lang)

            def look(name):
                nonlocal looked
                page.wait_for_timeout(700)
                found = page.evaluate(OVERFLOW)
                assert not found["wide"] and not found["bad"] and not found["narrow"], (width, lang, name, found)
                looked += 1

            def area(name):
                page.click(f'.sidebar [data-area="{name}"]')
                expect(page.locator(f'#area[data-area="{name}"]')).to_be_visible()
                box = page.evaluate("""() => { const t = document.querySelector('.tab.active').getBoundingClientRect();
                                               return [t.left, t.right, document.documentElement.clientWidth]; }""")
                assert box[0] >= 0 and box[1] <= box[2], (name, box)  # the chosen area's tab is in view

            for name in ("class", "sets", "ai", "results", "settings", "about"):
                area(name)
                look(name)
            area("sets")
            page.locator(f'[data-stem="{stem}"] [data-act="more"]').click()
            look("sets menu")
            page.keyboard.press("Escape")
            page.locator(f'[data-stem="{stem}"] [data-act="edit"]').click()
            page.click('[data-act="toggle-all"]')
            look("editor")
            page.click("#editor-back")
            area("class")
            page.click("#class-set")
            look("set picker")
            # a touch screen: no focus in the search box, so the on-screen keyboard doesn't cover the list
            assert page.evaluate("document.activeElement && document.activeElement.id") != "class-set-search"
            page.keyboard.press("Escape")
            for state in ("starting", "running"):
                shim.patch = faked(state)
                expect(page.locator("#class-running" if state == "running" else ".start-steps")).to_be_visible(timeout=10000)
                look("class " + state)
                if state == "starting":  # started long ago: the hint to allow network access shows, in the app's words
                    hint = "class-slow"
                    expect(page.locator(f"#{hint}")).to_be_visible()
                    if lang == "en" and width == 360:
                        steps.shot(page, "hosted-phone-slow-start")
                    expect(page.locator(f"#{hint}")).to_contain_text(
                        "等比較久" if lang == "zh-TW" else "Your app may be waiting for you to allow network access")
                else:  # Stop class asks under the button; nothing beside it is squeezed
                    page.click("#class-stop")
                    expect(page.locator(".stop-wrap .confirm")).to_be_visible()
                    look("stop question")
                    if lang == "en" and width == 360:
                        steps.shot(page, "hosted-phone-stop-question")
                    page.locator(".stop-wrap .confirm button").last.click()
                    expect(page.locator(".stop-wrap .confirm")).to_have_count(0)
            if lang == "en" and width == 360:
                steps.shot(page, "hosted-phone-running-en")
            shim.patch = None
            context.close()
    steps.ok(f"on a phone (360 and 430 px, both languages): {looked} screens, none wider than the screen, no squeezed titles")

    # -- the app draws its own controls over the bottom 96 px (insets.bottom): nothing of ours goes under them -----
    cover = 96
    context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                  locale="en-US")
    context.expose_function("hostRequest", shim.request)
    context.expose_function("hostOpened", lambda url: None)
    context.expose_function("hostSaved", lambda *a: None)
    page = context.new_page()
    page.goto(app + f"/app/index.html?bottom={cover}")
    expect(page.locator(".sidebar")).to_be_visible(timeout=20000)
    page.click('.sidebar [data-area="sets"]')
    page.locator('[data-act="tick"]').first.check()
    expect(page.locator("#sets-bar")).to_be_visible()
    page.wait_for_timeout(500)  # the bar's rise animation
    line = 844 - cover
    bar = page.locator("#sets-bar").bounding_box()
    assert bar["y"] + bar["height"] <= line, (bar, line)
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(300)
    credit = page.locator(".credit, footer").last.bounding_box()
    assert credit["y"] + credit["height"] <= line, (credit, line)
    shim.down = True  # the console can't be reached: the message shows
    msg = page.locator("#page-message .toast")
    expect(msg).to_be_visible(timeout=15000)
    box = msg.bounding_box()
    assert box["y"] + box["height"] <= bar["y"], (box, bar)  # above the selection bar, so above the app's controls
    shim.down = False
    steps.shot(page, "hosted-phone-insets")
    context.close()
    steps.ok(f"the app's insets.bottom ({cover} px): the selection bar, messages and the last line stay above it")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # Chinese in step names, also into a pipe on Windows
    scratch = Path(tempfile.mkdtemp(prefix="console-hosted-check-"))
    keep_browsers()
    os.environ["HOME"] = os.environ["USERPROFILE"] = str(scratch / "home")
    data = scratch / "data"
    data.mkdir()
    # an app seeds the VM's settings; Same Wi-Fi only so the check needs no network (hosted mode doesn't offer it)
    (data / "settings.json").write_text(json.dumps({"engine_port": ENGINE_PORT, "tunnel": "none"}), encoding="utf-8")
    shots = scratch / "shots"
    shots.mkdir()
    port = free_port()
    console = f"http://127.0.0.1:{port}"
    store = SetStore(data)
    capp = app_module.create_app(data, detect=fake_detect, proposals=Proposals(store, fake_call_ai), port=port)
    cserver = uvicorn.Server(uvicorn.Config(capp, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=cserver.run, daemon=True).start()
    for _ in range(100):
        try:
            if httpx.get(console + "/api/healthz", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    app, aserver, seen = app_server(scratch)
    shim = Shim(console)
    steps = Steps(shots)
    failed = False
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(locale="en-US", viewport={"width": 1280, "height": 900})
        problems: list[str] = []
        direct: list[str] = []
        context.route(console + "/**", lambda route: (direct.append(route.request.url), route.abort()))
        context.expose_function("hostRequest", shim.request)
        context.expose_function("hostOpened", lambda url: shim.opened.append(url))
        context.expose_function("hostSaved", lambda name, mime, size: shim.saved.append((name, mime, size)))
        page = context.new_page()
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: problems.append(m.text) if "Content Security Policy" in m.text else None)
        page.on("request", lambda r: direct.append(r.url) if "/api/" in r.url else None)
        try:
            run(page, app, console, data, steps, shim, capp.state.console.store, seen)
            check_phone(browser, app, shim, capp.state.console.store, steps)
            if direct:
                raise AssertionError("the page made requests of its own: " + ", ".join(direct[:5]))
            if problems:
                raise AssertionError("errors in the page: " + "; ".join(problems[:5]))
            steps.ok("no request of the page's own went to /api/, and the content policy was never broken")
        except Exception as e:
            failed = True
            page.screenshot(path=str(shots / "FAILED.png"), full_page=True)
            print(f"FAIL after step {steps.n}: {type(e).__name__}: {e}", flush=True)
            if problems:
                print("errors in the page: " + "; ".join(problems[:5]), flush=True)
        finally:
            browser.close()
    capp.state.console.classrun.shutdown()
    cserver.should_exit = aserver.should_exit = True
    print(f"Screenshots: {shots}")
    print("FAILED" if failed else "ALL STEPS OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
