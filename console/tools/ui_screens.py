"""Full-page screenshots of every console page and state, for design review.

Runs the real console in this process with the website tool's demo sets and a fake AI (no network), in English
and Traditional Chinese, and saves each page at 1024 and 1440 pixels wide into OUT_DIR (default: a new temp
folder), named <lang>-<width>-<nn>-<page>.png. A class is started on the same Wi-Fi (no tunnel).

    uv run --directory console --with playwright python tools/ui_screens.py [OUT_DIR]
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_screens as demo  # noqa: E402  (the website tool's demo sets, fake AI and helpers)

from simple_ars_console.aiq import Proposals  # noqa: E402
from simple_ars_console.app import create_app  # noqa: E402
import simple_ars_console.app as app_module  # noqa: E402
from simple_ars_console.sets import SetStore  # noqa: E402

WIDTHS = tuple(int(w) for w in os.environ.get("UI_SCREENS_WIDTHS", "1024 1440").split())
H = {"X-Console": "1"}


def start(data: Path, lang: str | None, proposals=None):
    port = demo.free_port()
    base = f"http://127.0.0.1:{port}"
    app = create_app(data, detect=demo.fake_detect, proposals=proposals, port=port)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            if httpx.get(base + "/api/healthz", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    if lang:
        assert httpx.post(base + "/api/settings", json={"ui_language": lang}, headers=H).status_code == 200

    def stop():
        app.state.console.classrun.shutdown()
        server.should_exit = True
        thread.join(timeout=10)
    return base, stop


def run_lang(lang: str, p, out: Path) -> None:
    T = demo.TEXT[lang]
    scratch = Path(tempfile.mkdtemp(prefix=f"console-screens-{lang}-"))
    browser = p.chromium.launch(args=["--lang=zh-TW" if lang == "zh-TW" else "--lang=en-US"])
    context = browser.new_context(locale="zh-TW" if lang == "zh-TW" else "en-US",
                                  viewport={"width": WIDTHS[-1], "height": 900}, device_scale_factor=1)
    page = context.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    n = [0]

    def shot(name: str) -> None:
        n[0] += 1
        page.mouse.move(0, 0)
        for w in WIDTHS:
            page.set_viewport_size({"width": w, "height": 900})
            page.wait_for_timeout(250)
            page.screenshot(path=str(out / f"{lang}-{w}-{n[0]:02d}-{name}.png"), full_page=True)
        page.set_viewport_size({"width": WIDTHS[-1], "height": 900})
        print(f"  {lang} {n[0]:02d} {name}", flush=True)

    def area(name: str) -> None:
        page.click(f'nav.tabs button[data-area="{name}"]')
        expect(page.locator("#area")).to_have_attribute("data-area", name)
        page.wait_for_timeout(300)

    # a first start: the language step, then the sample sets offer
    empty = scratch / "empty"
    empty.mkdir()
    base, stop = start(empty, None)
    try:
        page.goto(base + "/")
        expect(page.locator("#welcome .welcome")).to_be_visible()
        shot("welcome-language")
        page.click(f'#welcome button[data-lang="{lang}"]')
        expect(page.locator("#welcome-add")).to_be_visible()
        shot("welcome-samples")
    finally:
        stop()

    # a teacher with sets, folders, two past classes and an AI
    data = scratch / "data"
    (data / "sets").mkdir(parents=True)
    store = SetStore(data)
    stems = demo.seed(store, lang)
    demo.seed_runs(data, lang)
    demo.AI["available"] = ["claude"]
    base, stop = start(data, lang, Proposals(store, demo.fake_ai(lang)))
    try:
        page.goto(base + "/")
        shot("class-home")
        area("sets")
        expect(page.locator("#area .folder-row").first).to_be_visible()
        shot("sets")
        page.locator("#area .folder-row").first.locator("button, a").first.click()
        page.wait_for_timeout(400)
        shot("sets-in-folder")
        assert httpx.post(base + "/api/sets/open_folder", json={"path": ""}, headers=H).status_code == 200
        page.goto(base + "/")
        area("sets")
        expect(page.locator(f'.set-row[data-stem="{stems[T["editor_set"]]}"]')).to_be_visible()
        page.locator("#area .set-row .tick input").first.check()
        page.wait_for_timeout(300)
        shot("sets-ticked")
        page.locator("#area .set-row .tick input").first.uncheck()

        page.locator(f'.set-row[data-stem="{stems[T["editor_set"]]}"] [data-act="edit"]').click()
        expect(page.locator("#editor-save")).to_be_visible()
        page.wait_for_timeout(300)
        shot("editor")
        page.click("#editor-back")

        row = page.locator(f'.set-row[data-stem="{stems[T["editor_set"]]}"]')
        row.locator('[data-act="more"]').click()
        shot("sets-menu")
        row.locator('[data-act="change-ai"]').click()
        page.wait_for_timeout(400)
        shot("change-with-ai")

        area("ai")
        shot("ai-write")
        sheet = scratch / "circuits-quiz.pdf"
        demo.make_sheet(sheet)
        page.set_input_files("#area [data-key=attachments]", str(sheet))
        page.fill("#ai-prompt", T["sheet_prompt"])
        page.click("#ai-send")
        expect(page.locator("#ai-preview img")).to_have_count(3, timeout=30000)
        page.wait_for_timeout(500)
        shot("ai-proposal")
        page.click("#ai-accept")
        page.wait_for_timeout(500)

        assert httpx.post(base + "/api/settings", json={"tunnel": "none"}, headers=H).status_code == 200
        page.reload()
        area("class")
        pick = stems[T["class_set"]]  # the set picker: search for the set's file name, click the set
        page.click("#class-set")
        page.fill("#class-set-search", pick.rsplit("/", 1)[-1])
        page.locator(f'#class-set-list [data-kind="set"][data-value="{pick}"]').click()
        page.click("#class-set")
        page.wait_for_timeout(300)
        shot("class-picker")
        page.keyboard.type(T["class_set"][:3])
        page.wait_for_timeout(200)
        shot("class-picker-search")
        page.keyboard.press("Escape")
        shot("class-start")
        page.click("#class-start")
        expect(page.locator("#class-running")).to_be_visible(timeout=90000)
        expect(page.locator("#link-audience input")).not_to_have_value("", timeout=30000)
        page.wait_for_timeout(1500)
        shot("class-running")
        page.click("#class-stop")
        page.locator("#class-running .confirm button.danger").click()
        expect(page.locator("#class-results")).to_be_visible(timeout=180000)
        page.wait_for_timeout(500)
        shot("class-finished")

        area("results")
        expect(page.locator("#area .run-row").first).to_be_visible(timeout=30000)
        shot("results")
        page.fill("#results-search", T["class_set"][:3])
        page.wait_for_timeout(400)
        shot("results-search")
        page.fill("#results-search", "")
        area("settings")
        shot("settings")
        # as on a computer without cloudflared (this one may have it); no download is started
        real_find, real_fetch = app_module.cloudflared.find, app_module.Console.fetch_cloudflared_if_needed
        app_module.cloudflared.find = lambda *a, **k: None
        app_module.Console.fetch_cloudflared_if_needed = lambda self, *a, **k: None
        try:
            assert httpx.post(base + "/api/settings", json={"tunnel": "quick"}, headers=H).status_code == 200
            page.reload()
            area("class")
            page.wait_for_timeout(500)
            shot("class-needs-cloudflared")
        finally:
            app_module.cloudflared.find, app_module.Console.fetch_cloudflared_if_needed = real_find, real_fetch
        area("about")
        shot("about")
        if problems:
            raise AssertionError("errors in the page: " + "; ".join(problems))
    finally:
        browser.close()
        stop()


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="console-screens-"))
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        for lang in os.environ.get("UI_SCREENS_LANGS", "en zh-TW").split():
            run_lang(lang, p, out)
    print(f"Screenshots: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
