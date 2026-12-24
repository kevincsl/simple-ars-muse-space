"""Browser check of the presenter page's keyboard and clicker keys (open-questions-list spec, goal 7).

Starts simple-ars on a free port (--no-tunnel --ai none) with a small question file and drives a
1280x720 presenter page with real key presses: Right and PageDown move on (also from the title page), a held
key (repeat events) moves one item only, Enter starts and then stops a vote, Enter on a stopped question does
nothing, Left does nothing while voting, Left and PageUp move back, there is no Next on the last item, and
Up/Down scroll the open answer list of a `word_cloud: false` question. Also: nothing is written under the QR code of a
question, and the code stays whole under a very tall title,
and a formula in a two-line title is not cut in WebKit.

    uv run --with playwright python tools/keyboard_check.py
"""
import asyncio
import json
import os
import shutil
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
SHOTS = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
QUESTIONS = """title: Keyboard check
code: "4321"
language: en
math: true
questions:
  - id: q1
    type: choice
    title: First
    options: ["Red", "Blue"]
  - id: q2
    type: choice
    title: Second
    options: ["Red", "Blue"]
  - id: qt
    type: text
    title: Any questions?
    time_limit: [0, 0]
    word_cloud: false
  - id: q4
    type: choice
    title: 'A last question with a title that is long enough for two full lines on the presenter screen, with a formula $\\frac{\\frac{a}{b}}{\\frac{c}{d}}$'
    subtitle: And a subtitle
    time_limit: 60
    options: ["Red", "Blue"]
"""

results: list[bool] = []


def check(name: str, ok, extra: object = "") -> None:
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(qpath: Path, port: int, runs: Path) -> tuple[subprocess.Popen, dict]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "SIMPLE_ARS_NO_UPDATE_CHECK": "1"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "simple_ars", str(qpath), "--port", str(port), "--no-tunnel",
         "--no-update-check", "--no-browser", "--ai", "none", "--runs-dir", str(runs)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
        cwd=str(qpath.parent), creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))  # for Ctrl-Break
    deadline = time.monotonic() + 30
    assert proc.stdout is not None
    for line in proc.stdout:
        if line.startswith("READY_JSON "):
            return proc, json.loads(line.split(" ", 1)[1])
        if time.monotonic() > deadline:
            break
    proc.kill()
    raise SystemExit("simple-ars did not start")


def stop_server(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        # Windows can't send Ctrl-C to another process; Ctrl-Break stops simple-ars the same way
        proc.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGINT)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


async def wait_until(page, js, timeout=5000) -> bool:
    try:
        await page.wait_for_function(js, timeout=timeout)
        return True
    except Exception:
        return False



QR = """() => { const q = document.querySelector('.body .qrbox'), r = q.getBoundingClientRect(),
  b = document.querySelector('.body').getBoundingClientRect();
  return {text: q.parentElement.innerText.trim(), w: r.width, h: r.height, body: b.height,
          whole: r.bottom <= b.bottom + 0.5 && Math.abs(r.width - r.height) < 1}; }"""
STATE = "() => fetch('/api/presenter/state', {headers: {'X-ARS-Key': new URLSearchParams(location.search).get('key')}}).then((r) => r.json()).then((s) => ({i: s.current_index, st: s.session ? s.session.state : null, sid: s.session ? s.session.id : null}))"


async def main() -> int:
    folder = Path(tempfile.mkdtemp())
    qpath = folder / "keys.yaml"
    qpath.write_text(QUESTIONS, encoding="utf-8")
    port = free_port()
    proc, ready = start_server(qpath, port, folder / "runs")
    base = f"http://127.0.0.1:{port}"
    key = ready["presenter_url"].split("key=", 1)[1]
    try:
        async with httpx.AsyncClient(base_url=base, headers={"X-ARS-Key": key}) as api, async_playwright() as p:
            browser = await p.chromium.launch()
            pres = await (await browser.new_context(viewport={"width": 1280, "height": 720})).new_page()
            await pres.goto(f"{base}/present?key={key}")

            async def state() -> dict:
                st = (await api.get("/api/presenter/state")).json()
                s = st["session"]
                return {"i": st["current_index"], "st": s["state"] if s else None, "sid": s["id"] if s else None}

            async def key_and_wait(k: str, **want) -> dict:
                await pres.keyboard.press(k)
                for _ in range(40):
                    await asyncio.sleep(0.1)
                    cur = await state()
                    if all(cur[a] == b for a, b in want.items()):
                        break
                await asyncio.sleep(0.8)  # the page needs its new state (and the footer lock) before the next key
                return await state()

            async def settle() -> None:
                await asyncio.sleep(1.5)

            await wait_until(pres, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            check("starts on the title page", (await state())["i"] == -1)
            check("the title page shows the address", await pres.locator(".title-page .tp-url").count() == 1)
            cur = await key_and_wait("Enter")
            check("Enter on the title page does nothing", cur["i"] == -1, cur)
            cur = await key_and_wait("ArrowLeft")
            check("Left on the title page does nothing", cur["i"] == -1, cur)
            cur = await key_and_wait("ArrowRight", i=0)
            check("Right on the title page opens question 1", cur["i"] == 0 and cur["st"] == "idle", cur)
            qr = await pres.evaluate(QR)
            check("nothing is written beside the QR code on a question", qr["text"] == "" and qr["whole"], qr)

            # A held key: many repeat events move one item only.
            await pres.evaluate("""() => { for (let n = 0; n < 5; n++)
              document.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', repeat: n > 0, bubbles: true})); }""")
            await asyncio.sleep(2)
            cur = await state()
            check("a held Right (repeat events) moves exactly one question", cur["i"] == 1, cur)
            cur = await key_and_wait("ArrowLeft", i=0)
            check("Left goes back one", cur["i"] == 0, cur)
            cur = await key_and_wait("PageDown", i=1)
            check("PageDown works like Right", cur["i"] == 1, cur)
            cur = await key_and_wait("PageUp", i=0)
            check("PageUp works like Left", cur["i"] == 0, cur)
            cur = await key_and_wait("Control+ArrowRight")
            check("Ctrl+Right is ignored", cur["i"] == 0, cur)

            # Enter starts; Enter again, once the state is in, stops. A double Enter is not Start then Stop at once.
            before = await state()
            cur = await key_and_wait("Enter", st="voting")
            check("Enter starts the vote", cur["st"] == "voting" and cur["sid"] == before["sid"], cur)
            cur = await key_and_wait("ArrowLeft")
            check("Left does nothing while voting", cur["i"] == 0 and cur["st"] == "voting", cur)
            cur = await key_and_wait("ArrowRight")
            check("Right does nothing while voting", cur["i"] == 0 and cur["st"] == "voting", cur)
            await pres.keyboard.press("Enter")
            await pres.keyboard.press("Enter")  # at once: ignored while the first is in flight
            await asyncio.sleep(2)
            cur = await state()
            check("two quick Enters on a vote stop it once", cur["st"] == "stopped" and cur["i"] == 0, cur)
            stopped = cur
            cur = await key_and_wait("Enter")
            check("Enter on a stopped question does nothing (same session, no Clear)",
                  cur["st"] == "stopped" and cur["sid"] == stopped["sid"], cur)
            for k in ("Enter", "Space"):
                await pres.locator("#stage .foot .btn.clear, #stage .foot .btn", has_text="Clear").first.click()
                armed = await pres.evaluate("() => !!document.querySelector('#stage .foot .btn.armed')")
                cur = await key_and_wait(k)
                check(f"{k} on an armed Clear does not clear", armed and cur["st"] == "stopped" and cur["sid"] == stopped["sid"],
                      (armed, cur))
                await asyncio.sleep(3.2)  # the armed state times out
            cur = await key_and_wait("ArrowRight", i=1)
            check("Right moves on from a stopped question", cur["i"] == 1 and cur["st"] == "idle", cur)

            # Start, then a quick double Enter from idle: Start, and no Stop right behind it.
            await pres.keyboard.press("Enter")
            await pres.keyboard.press("Enter")
            await asyncio.sleep(2)
            cur = await state()
            check("two quick Enters on an idle question only start it", cur["st"] == "voting", cur)
            cur = await key_and_wait("Enter", st="stopped")
            check("a later Enter stops it", cur["st"] == "stopped", cur)

            # Text question with the answer list: scrolling with Up/Down.
            cur = await key_and_wait("ArrowRight", i=2)
            check("Right onto the `[0, 0]` text question opens voting at once", cur["st"] == "voting", cur)
            st = (await api.get("/api/presenter/state")).json()
            token, sid = st["question"]["token"], st["session"]["id"]
            for n in range(30):
                api.cookies.clear()
                r = await api.post(f"/api/q/{token}/vote", headers={"X-ARS-Device": f"dev-{n:02d}-key-device"},
                                   json={"session_id": sid, "text": f"Answer {n}", "send_id": f"s{n}"})
                assert r.status_code == 200, r.text
            await wait_until(pres, "() => document.querySelectorAll('#stage .anslist > .ans').length === 30", 8000)
            top = "() => document.querySelector('#stage .anslist').scrollTop"
            t0 = await pres.evaluate(top)
            await pres.keyboard.press("ArrowDown")
            t1 = await pres.evaluate(top)
            await pres.keyboard.press("ArrowDown")
            t2 = await pres.evaluate(top)
            await pres.keyboard.press("ArrowUp")
            t3 = await pres.evaluate(top)
            check("Down scrolls the list by about a row, Up scrolls back", t0 == 0 and 20 < t1 < 120 and t2 > t1 and t3 == t1,
                  (t0, t1, t2, t3))
            cur = await state()
            check("Up/Down send no action", cur["i"] == 2 and cur["st"] == "voting", cur)
            cur = await key_and_wait("Enter", st="stopped")
            cur = await key_and_wait("ArrowRight", i=3)
            check("Right reaches the last question", cur["i"] == 3, cur)
            qr = await pres.evaluate(QR)
            check("under a very tall title the QR code gets smaller, square and whole", qr["whole"] and qr["body"] < 290, qr)
            cur = await key_and_wait("ArrowRight")
            check("no Next on the last question: Right does nothing", cur["i"] == 3, cur)
            await browser.close()

            # WebKit (Safari, PowerPoint for Mac) once cut the formula of a two-line title (line-clamp).
            try:
                browser = await p.webkit.launch()
            except Exception:
                print("SKIP the formula title in WebKit (not installed: playwright install webkit)")
            else:
                pres = await (await browser.new_context(viewport={"width": 1280, "height": 720})).new_page()
                await pres.goto(f"{base}/present?key={key}")
                await wait_until(pres, "() => !!document.querySelector('h1.title math')")
                t = await pres.evaluate("""() => { const h = document.querySelector('h1.title');
                  return {shown: h.clientHeight, needed: h.scrollHeight}; }""")
                check("WebKit shows the whole formula in a two-line title", t["shown"] >= t["needed"], t)
                await browser.close()
    finally:
        stop_server(proc)
        shutil.rmtree(folder, ignore_errors=True)
    if all(results):
        print("OK")
        return 0
    print(f"{results.count(False)} check(s) failed")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
