"""Pictures for the details pages (powerpoint/site/img/<en|zh-TW>/), from the real add-in page and the Office stand-in.

Starts a real simple-ars run from the repo root with the sample question files (demo content only), serves
powerpoint/site/, and takes two pictures per language: the box's settings (800x450) and the box showing the live
presenter screen of a choice question (1280x720). The run is on localhost; the settings picture shows a made-up https address instead. The key is typed into the
masked key box and shown only as kept.

    uv run --directory powerpoint --with playwright python tools/screens.py
"""
import json
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import addin_check as ac  # noqa: E402

IMG = ac.SITE / "img"
LANGS = [
    ("en", "en-US", "questions/sample.yaml", "trucks-who-pays"),
    ("zh-TW", "zh-TW", "questions/sample.zh-TW.yaml", "trucks-who-pays"),
]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        site_port = ac.free_port()
        srv = ac.serve_site(site_port)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for folder, lang, qfile, qid in LANGS:
                run_port = ac.free_port()
                proc = start_run(run_port, Path(tmp) / folder, qfile)
                try:
                    shoot(browser, f"http://127.0.0.1:{site_port}", run_port, folder, lang, qid)
                finally:
                    ac.stop_run(proc)
            browser.close()
        srv.shutdown()


def start_run(port: int, runs: Path, qfile: str):
    # addin_check.start_run always uses questions/sample.yaml; swap the file for this run.
    orig = ac.subprocess.Popen

    def popen(cmd, *a, **kw):
        cmd = [qfile if c == "questions/sample.yaml" else c for c in cmd]
        # A made-up public address, so the picture shows no real address of this computer.
        i = cmd.index("--no-tunnel")
        cmd[i:i + 1] = ["--public-url", "https://example.trycloudflare.com"]
        return orig(cmd, *a, **kw)

    ac.subprocess.Popen = popen
    try:
        return ac.start_run(port, runs)
    finally:
        ac.subprocess.Popen = orig


def shoot(browser, site: str, run_port: int, folder: str, lang: str, qid: str) -> None:
    out = IMG / folder
    out.mkdir(parents=True, exist_ok=True)
    addr = f"http://localhost:{run_port}"
    boxes = ac.Boxes(browser, site)
    # settings
    ctx = boxes.context()
    ctx.set_default_timeout(15000)
    pg = boxes.box(ctx, platform="PC", displayLanguage=lang)
    pg.set_viewport_size({"width": 800, "height": 450})
    pg.fill("#addr", addr)
    pg.fill("#pin", ac.KEY)
    pg.fill("#qid", qid)
    pg.click("#save")
    pg.wait_for_timeout(500)
    # The run is on localhost, which PowerPoint for Mac cannot show: the picture shows a made-up https address.
    pg.evaluate("document.getElementById('addr').value = 'https://example.trycloudflare.com'")
    pg.screenshot(path=str(out / "addin-settings.png"))
    pg.evaluate(f"document.getElementById('addr').value = {json.dumps(addr)}")
    # screen in the slide show
    pg.set_viewport_size({"width": 1280, "height": 720})
    pg.evaluate("window.__office.setView('read')")
    ac.wait(pg, "document.getElementById('frame').src.includes('/present')")
    pg.wait_for_timeout(4000)
    # The made-up address has no tunnel behind it: hide the status line that says so.
    for fr in pg.frames[1:]:
        fr.evaluate("""() => { for (const el of document.querySelectorAll('*')) {
            if (el.children.length === 0 && /^(Tunnel starting|隧道|通道)/.test(el.textContent.trim())) el.style.visibility = 'hidden'; } }""")
    pg.screenshot(path=str(out / "addin-screen.png"))
    ctx.close()
    print("wrote", out)


if __name__ == "__main__":
    main()
