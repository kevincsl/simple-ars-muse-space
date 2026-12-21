"""Browser check of the /add-ars-to-slides skill (spec docs/superpowers/specs/2026-12-21-add-ars-to-slides-design.md, §6).

Starts a real simple-ars (questions/sample.yaml, --no-tunnel --presenter-key <random>) and opens pages in Chromium.
One function per part; pick parts with flags (all parts when none is given):

    --layer   the simple-ars layer on a fake deck (tests/fixtures/add-ars-to-slides/layer-harness.html, file://):
              paste box, one frame per arrival with the right q, unload on leaving, keys after a click in the frame,
              Redraw, L, Forget link, the no-answer message, a throwing localStorage, the key only in its one place

    uv run --with playwright python tools/slides_skill_check.py --layer
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "questions" / "sample.yaml"
HARNESS = ROOT / "tests" / "fixtures" / "add-ars-to-slides" / "layer-harness.html"
KEY = "k" + secrets.token_hex(8)  # never written to any file
LINK_STORE = "simple-ars-deck-link"

results: list[bool] = []
shot_dir = Path(tempfile.mkdtemp(prefix="slides_skill_check_"))


def check(name: str, ok, extra: object = "") -> None:
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra != "" else ""))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(qpath: Path, port: int, runs: Path) -> subprocess.Popen:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "SIMPLE_ARS_NO_UPDATE_CHECK": "1"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "simple_ars", str(qpath), "--port", str(port), "--no-tunnel", "--no-update-check",
         "--no-browser", "--ai", "none", "--runs-dir", str(runs), "--presenter-key", KEY],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
        cwd=str(qpath.parent), creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    deadline = time.monotonic() + 30
    assert proc.stdout is not None
    for line in proc.stdout:
        if line.startswith("READY_JSON "):
            return proc
        if time.monotonic() > deadline:
            break
    proc.kill()
    raise SystemExit("simple-ars did not start")


def stop_server(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGINT)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


async def wait_until(page, js, timeout=8000, arg=None) -> bool:
    try:
        await page.wait_for_function(js, arg=arg, timeout=timeout)
        return True
    except Exception:
        return False


class Run:
    """The running simple-ars: its address, the presenter link, and where the run is."""

    def __init__(self, base: str, api: httpx.AsyncClient, ids: list[str]):
        self.base, self.api, self.ids = base, api, ids
        self.link = f"{base}/present?key={KEY}"

    async def index(self) -> int:
        return (await self.api.get("/api/presenter/state")).json()["current_index"]

    async def wait_index(self, want: int, tries: int = 80) -> int:
        cur = await self.index()
        for _ in range(tries):
            if cur == want:
                break
            await asyncio.sleep(0.1)
            cur = await self.index()
        return cur

    async def goto(self, qid: str) -> None:
        await self.api.post("/api/presenter/action", json={"action": "goto", "question": qid})


# ---------------------------------------------------------------- the layer

FRAMES_JS = "() => [...document.querySelectorAll('#ars-frame')].map(f => f.src)"
BOX_OPEN_JS = "() => { const b = document.getElementById('ars-box'); return !!b && !b.hidden; }"


async def layer_part(browser, run: Run) -> None:
    url = HARNESS.as_uri()
    q_index = {q: i for i, q in enumerate(run.ids)}
    ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
    page = await ctx.new_page()
    try:
        await page.goto(url + "#1")
        await page.wait_for_selector("#ars-layer", state="attached")
        slide = lambda: page.evaluate("() => location.hash")  # noqa: E731

        # 1. no link yet: the plain slide is unchanged, a mapped slide opens the box
        plain = await page.evaluate("() => [document.querySelectorAll('#ars-frame').length,"
                                    " document.getElementById('ars-bar').hidden,"
                                    " document.getElementById('ars-box').hidden]")
        check("layer: no link, plain slide 1: no frame, no bar, no box", plain == [0, True, True], plain)
        await page.keyboard.press("ArrowRight")
        check("layer: no link, arriving on question slide 2 opens the paste box", await wait_until(page, BOX_OPEN_JS))
        focused = await page.evaluate("() => document.activeElement === document.querySelector('#ars-box input[type=password]')")
        check("layer: the box's input has focus", focused)
        texts = await page.evaluate("() => [document.querySelector('#ars-box h2').textContent,"
                                    " [...document.querySelectorAll('#ars-box button')].map(b => b.textContent)]")
        check("layer: box heading and buttons", texts == ["simple-ars presenter link",
                                                          ["Forget link", "Not now", "Use this link"]], texts)

        # 2. paste the link with an extra q and a trailing space: saved, the key masked in the bar
        await page.fill("#ars-box input[type=password]", run.link + "&q=zzz ")
        check("layer: typing in the box does not move the deck", await slide() == "#2", await slide())
        await page.click("#ars-box button.save")
        stored = await page.evaluate(f"() => localStorage.getItem('{LINK_STORE}')")
        check("layer: the link is saved (address and key, q dropped)",
              stored and json.loads(stored) == {"address": run.base, "key": KEY}, stored)
        bar = await page.evaluate("() => document.querySelector('#ars-bar .t').textContent")
        check("layer: the bar shows the address and the key masked", KEY not in bar and KEY[:2] in bar
              and "\u2022" in bar and run.base.split("//")[1] in bar, bar)

        # 3. a frame with q=<id> on slide 2, and the run moves there
        ok = await wait_until(page, "() => document.querySelectorAll('#ars-frame').length === 1")
        srcs = await page.evaluate(FRAMES_JS)
        check("layer: one #ars-frame on slide 2 with q=trucks-who-pays",
              ok and len(srcs) == 1 and srcs[0] == f"{run.base}/present?key={KEY}&q=trucks-who-pays", srcs)
        cur = await run.wait_index(q_index["trucks-who-pays"])
        check("layer: the run moved to trucks-who-pays", cur == q_index["trucks-who-pays"], cur)
        attrs = await page.evaluate("() => { const f = document.getElementById('ars-frame');"
                                    " return [f.getAttribute('sandbox'), f.getAttribute('referrerpolicy')]; }")
        check("layer: the frame's sandbox and referrer policy",
              attrs == ["allow-scripts allow-same-origin allow-forms", "no-referrer"], attrs)

        # 4. leaving: no frame
        await page.keyboard.press("ArrowRight")
        await asyncio.sleep(0.3)
        check("layer: leaving for plain slide 3 removes the frame and hides the bar",
              await page.evaluate("() => !document.getElementById('ars-frame') && document.getElementById('ars-bar').hidden"))

        # 5. five fast arrows from slide 1: at most one frame at any time, on the last slide (the join page)
        await page.keyboard.press("ArrowLeft")
        await page.keyboard.press("ArrowLeft")
        await asyncio.sleep(0.3)
        await run.goto("ai-dividend")
        await run.wait_index(q_index["ai-dividend"])
        await page.evaluate("""() => { window.__maxFrames = 0; window.__inserted = 0;
            new MutationObserver(ms => {
              for (const m of ms) for (const n of m.addedNodes) if (n.id === 'ars-frame') window.__inserted++;
              window.__maxFrames = Math.max(window.__maxFrames, document.querySelectorAll('#ars-frame').length);
            }).observe(document.body, {childList: true, subtree: true}); }""")
        for _ in range(5):
            await page.keyboard.press("ArrowRight")
        ok = await wait_until(page, "() => document.querySelectorAll('#ars-frame').length === 1")
        await asyncio.sleep(1.0)
        info = await page.evaluate("() => [location.hash, window.__maxFrames, window.__inserted,"
                                   " [...document.querySelectorAll('#ars-frame')].map(f => f.src)]")
        check("layer: five fast arrows: at most one frame, on slide 5 with q=title",
              ok and info[0] == "#5" and info[1] <= 1 and info[3] == [f"{run.base}/present?key={KEY}&q=title"], info)
        cur = await run.wait_index(-1)
        check("layer: the run ended on the title page (no stop on compas-95 left behind)", cur == -1, cur)

        # 6. a click in the presenter screen, then →: the deck moves, the run does not move by itself
        await page.keyboard.press("ArrowLeft")
        await page.keyboard.press("ArrowLeft")
        await page.keyboard.press("ArrowLeft")  # slide 2
        cur = await run.wait_index(q_index["trucks-who-pays"])
        fr_el = await page.wait_for_selector("#ars-frame")
        fr = await fr_el.content_frame()
        await wait_until(fr, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
        await page.evaluate("() => { window.__blurs = 0; addEventListener('blur', () => window.__blurs++); }")
        await page.mouse.click(640, 200)
        await asyncio.sleep(0.6)
        active = await page.evaluate("() => [window.__blurs, document.activeElement && document.activeElement.tagName]")
        check("layer: a click in the frame took focus, and focus is back with the deck",
              active[0] >= 1 and active[1] != "IFRAME", active)
        await page.keyboard.press("ArrowRight")
        await asyncio.sleep(1.5)
        cur = await run.index()
        check("layer: → after the click moved the deck to slide 3, not the run",
              await slide() == "#3" and cur == q_index["trucks-who-pays"], [await slide(), cur])

        # 7. Redraw reloads the frame
        await page.keyboard.press("ArrowLeft")
        await page.wait_for_selector("#ars-frame")
        await page.evaluate("() => { document.getElementById('ars-frame').dataset.old = '1'; }")
        await page.click("#ars-bar button.redraw")
        ok = await wait_until(page, "() => { const f = document.getElementById('ars-frame'); return !!f && !f.dataset.old; }")
        check("layer: Redraw reloads the presenter screen", ok)
        tip = await page.evaluate("() => document.querySelector('#ars-bar button.link').title")
        check("layer: the Link… tooltip", tip.startswith("Change or forget the presenter link."), tip)

        # 8. L opens the box on a plain slide; Esc closes it
        await page.keyboard.press("ArrowLeft")  # slide 1
        await page.keyboard.press("l")
        check("layer: L opens the box on a plain slide", await wait_until(page, BOX_OPEN_JS, 2000))
        await page.keyboard.press("Escape")
        check("layer: Esc closes the box", await wait_until(page, "() => document.getElementById('ars-box').hidden", 2000))

        # 9. the key only in its one place: not in the file, the page (frame address aside) or other storage
        await page.keyboard.press("ArrowRight")  # slide 2, a frame again
        await page.wait_for_selector("#ars-frame")
        leaks = await page.evaluate("""(key) => {
            const out = [];
            const clone = document.documentElement.cloneNode(true);
            clone.querySelectorAll('#ars-frame').forEach(f => f.removeAttribute('src'));
            if (clone.outerHTML.includes(key)) out.push('page');
            for (let i = 0; i < localStorage.length; i++) {
              const k = localStorage.key(i);
              if (k !== 'simple-ars-deck-link' && (k + localStorage.getItem(k)).includes(key)) out.push('local:' + k);
            }
            for (let i = 0; i < sessionStorage.length; i++) {
              const k = sessionStorage.key(i);
              if ((k + sessionStorage.getItem(k)).includes(key)) out.push('session:' + k);
            }
            if (location.href.includes(key)) out.push('address');
            return out; }""", KEY)
        check("layer: the key is only in simple-ars-deck-link (and the frame's address)",
              not leaks and KEY not in HARNESS.read_text(encoding="utf-8"), leaks)

        # 10. Forget link clears the storage and the frame
        await page.keyboard.press("l")
        await wait_until(page, BOX_OPEN_JS, 2000)
        await page.click("#ars-box button.forget")
        await asyncio.sleep(0.3)
        gone = await page.evaluate(f"""() => [localStorage.getItem('{LINK_STORE}'),
            document.querySelectorAll('#ars-frame').length, document.querySelector('#ars-bar .t').textContent]""")
        check("layer: Forget link clears the storage and the frame",
              gone == [None, 0, "simple-ars \u00b7 no presenter link"], gone)

        # 11. an address that doesn't answer: the message in the middle, no frame, the bar stays
        await page.keyboard.press("l")
        await wait_until(page, BOX_OPEN_JS, 2000)
        await page.fill("#ars-box input[type=password]", f"http://127.0.0.1:{free_port()}/present?key={KEY}")
        await page.click("#ars-box button.save")
        ok = await wait_until(page, "() => !!document.getElementById('ars-msg')", 8000)
        state = await page.evaluate("""() => [document.getElementById('ars-msg') && document.getElementById('ars-msg').textContent,
            document.querySelectorAll('#ars-frame').length, document.getElementById('ars-bar').hidden,
            document.querySelectorAll('#ars-msg button').length]""")
        check("layer: no answer shows the message, no frame, the bar stays",
              ok and state == ["simple-ars doesn\u2019t answer. To change the link, use \u201cLink\u2026\u201d at the bottom right.",
                               0, False, 0], state)
        await page.evaluate(f"() => localStorage.removeItem('{LINK_STORE}')")
    except Exception as e:
        check("layer part ran to the end", False, repr(e))
        await shot(page, "layer")
    finally:
        if not all(results):
            await shot(page, "layer")
        await ctx.close()

    # 12. localStorage that throws: the layer still works for the sitting
    ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
    await ctx.add_init_script("""Object.defineProperty(window, 'localStorage',
        { configurable: true, get() { throw new DOMException('blocked', 'SecurityError'); } });""")
    page = await ctx.new_page()
    try:
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await run.goto("ai-dividend")
        await run.wait_index(q_index["ai-dividend"])
        await page.goto(url + "#2")
        ok = await wait_until(page, BOX_OPEN_JS)
        await page.fill("#ars-box input[type=password]", run.link)
        await page.click("#ars-box button.save")
        ok = ok and await wait_until(page, "() => document.querySelectorAll('#ars-frame').length === 1")
        cur = await run.wait_index(q_index["trucks-who-pays"])
        check("layer: with a throwing localStorage the link works for the sitting",
              ok and cur == q_index["trucks-who-pays"] and not errors, [cur, errors])
    except Exception as e:
        check("layer (throwing localStorage) ran to the end", False, repr(e))
        await shot(page, "layer-nostorage")
    finally:
        await ctx.close()


async def shot(page, name: str) -> None:
    try:
        path = shot_dir / f"{name}_failure.png"
        await page.screenshot(path=str(path))
        print(f"screenshot: {path}")
    except Exception:
        pass


# ---------------------------------------------------------------- main

PARTS = {"layer": layer_part}


async def main(parts: list[str]) -> int:
    from simple_ars.questions import parse_questions

    qf, _ = parse_questions(SAMPLE.read_text(encoding="utf-8"))
    ids = [q.id for q in qf.questions]
    folder = Path(tempfile.mkdtemp(prefix="slides_skill_run_"))
    port = free_port()
    proc = start_server(SAMPLE, port, folder / "runs")
    base = f"http://127.0.0.1:{port}"
    try:
        async with httpx.AsyncClient(base_url=base, headers={"X-ARS-Key": KEY}) as api, async_playwright() as p:
            browser = await p.chromium.launch()
            run = Run(base, api, ids)
            for name in parts:
                await PARTS[name](browser, run)
            await browser.close()
    except Exception as e:
        check("check ran to the end", False, repr(e))
    finally:
        stop_server(proc)
    ok = bool(results) and all(results)
    print("ALL STEPS OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in PARTS:
        ap.add_argument(f"--{name}", action="store_true", help=f"run the {name} part")
    args = ap.parse_args()
    chosen = [n for n in PARTS if getattr(args, n)] or list(PARTS)
    sys.exit(asyncio.run(main(chosen)))
