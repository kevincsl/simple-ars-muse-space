"""Browser check of the Presenter Remote QR page (decisions.md Q49).

Runs the app on localhost:8791 (no tunnel, no AI, a made-up public address) and a launcher page on
127.0.0.1:8792, which the browser counts as another site. Checks that the QR page shows its QR code
when opened from a link on that page (as a launcher such as Muse or a console opens it) and when
opened directly (as from the terminal), that the key leaves the address bar both times, that a reload
still works, and that a wrong key gets the "key missing" page.

    uv run --with playwright python tools/remote_qr_check.py
"""
import asyncio
import functools
import http.server
import sys
import tempfile
import threading
from pathlib import Path

import uvicorn
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from simple_ars.app import create_app  # noqa: E402
from simple_ars.questions import parse_questions  # noqa: E402
from simple_ars.state import Engine  # noqa: E402
from simple_ars.storage import NullStorage  # noqa: E402

KEY = "k" * 24
APP_PORT, LAUNCHER_PORT = 8791, 8792
QR = f"http://localhost:{APP_PORT}/present/qr"
QUESTIONS = 'title: QR check\ncode: "1234"\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: Q\n    options: [a, b]\n'
failures = []


def check(name: str, ok: bool, extra: object = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f"  [{extra}]" if extra else ""))
    if not ok:
        failures.append(name)


async def state(page):
    return {"url": page.url, "svg": await page.locator(".qr svg").count(),
            "missing": "Presenter key missing" in await page.inner_text("body")}


async def main() -> int:
    qf = parse_questions(QUESTIONS)[0]
    engine = Engine(qf, run_secret=b"s" * 32, presenter_key=KEY, sink=NullStorage())
    engine.public_url = "https://example.test"
    engine.start()
    server = uvicorn.Server(uvicorn.Config(create_app(engine), host="127.0.0.1", port=APP_PORT, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)

    launcher_dir = Path(tempfile.mkdtemp())
    (launcher_dir / "index.html").write_text(
        f'<a id="go" href="{QR}?key={KEY}">QR</a> <a id="bad" href="{QR}?key=wrong">bad</a>')
    quiet = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    launcher = http.server.ThreadingHTTPServer(
        ("127.0.0.1", LAUNCHER_PORT), functools.partial(quiet, directory=str(launcher_dir)))
    threading.Thread(target=launcher.serve_forever, daemon=True).start()

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()

            page = await (await browser.new_context()).new_page()
            await page.goto(f"http://127.0.0.1:{LAUNCHER_PORT}/")
            await page.click("#go")
            await page.wait_for_load_state()
            s = await state(page)
            check("1 opened from another site: QR code shown", s["svg"] == 1 and not s["missing"], s)
            check("1 key out of the address bar", s["url"] == QR, s["url"])
            await page.reload()
            s = await state(page)
            check("1 reload still shows the QR code", s["svg"] == 1, s)

            page = await (await browser.new_context()).new_page()
            await page.goto(f"{QR}?key={KEY}")
            s = await state(page)
            check("2 opened directly: QR code shown", s["svg"] == 1 and not s["missing"], s)
            check("2 key out of the address bar", s["url"] == QR, s["url"])

            page = await (await browser.new_context()).new_page()
            await page.goto(f"http://127.0.0.1:{LAUNCHER_PORT}/")
            await page.click("#bad")
            await page.wait_for_load_state()
            s = await state(page)
            check("3 wrong key: key-missing page, no QR code", s["missing"] and s["svg"] == 0, s)

            await browser.close()
    finally:
        launcher.shutdown()
        server.should_exit = True
        await task

    print(f"\n{'remote_qr_check: OK' if not failures else 'remote_qr_check: FAILED ' + ', '.join(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
