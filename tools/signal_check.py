"""Browser check for the voting start/stop signals over WebSocket (decisions.md Q67 style: signal only, polling stays).

Eight phone pages and a presenter against a real in-process server (no tunnel, no AI). Times are measured from just
before the presenter action is sent to the moment the phone's DOM shows the expected state:

  - speed round opens from the title page, most phones leave for the question within 300 ms (all within 1.5 s) and show the form (<= 3 s)
  - Start Vote / Stop Vote on a plain question (<= 300 ms each)
  - a time limit runs out (closed <= 400 ms after deadline + 1.0 s grace)
  - named run: a phone with the name box open stays there when a speed round opens
  - a phone with /api/signal refused still shows the form within 2.5 s of Start
  - a phone whose poll is held 500 ms around Start shows the form at signal time and keeps it
  - a hidden page has no open socket; on return it shows the current state

    uv run --with playwright python tools/signal_check.py

Runs the app on 127.0.0.1:8799. Takes about a minute.
"""
import asyncio
import secrets
import sys
import tempfile
import time
from pathlib import Path

import httpx
import uvicorn
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from simple_ars.app import create_app  # noqa: E402
from simple_ars.questions import load_questions  # noqa: E402
from simple_ars.state import Engine  # noqa: E402
from simple_ars.storage import RunStorage  # noqa: E402

PORT = 8799
BASE = f"http://127.0.0.1:{PORT}"
results = []

PLAIN = """title: Signals
code: "2000"
language: en
questions:
  - id: speed
    type: choice
    title: "Speed round?"
    options: [A, B, C]
    time_limit: [0, 20]
  - id: plain
    type: choice
    title: "Plain?"
    options: [A, B, C]
  - id: timed
    type: choice
    title: "Timed?"
    options: [A, B, C]
    time_limit: 5
  - id: blocked
    type: choice
    title: "Blocked socket?"
    options: [A, B, C]
  - id: held
    type: choice
    title: "Held poll?"
    options: [A, B, C]
  - id: hidden
    type: choice
    title: "Hidden page?"
    options: [A, B, C]
"""
NAMED = """title: Named signals
code: "2000"
language: en
audience: named
ai_moderation: false
questions:
  - id: speed
    type: choice
    title: "Speed round?"
    options: [A, B, C]
    time_limit: [0, 20]
"""

# Counts the sockets a page has open (readyState CONNECTING or OPEN) in window.__open().
INIT = """
(() => {
  const Real = window.WebSocket, all = [];
  window.WebSocket = function (...a) { const w = new Real(...a); all.push(w); return w; };
  window.WebSocket.prototype = Real.prototype;
  for (const k of ["CONNECTING", "OPEN", "CLOSING", "CLOSED"]) window.WebSocket[k] = Real[k];
  window.__open = () => all.filter((w) => w.readyState <= 1).length;
})();
"""


def check(name, ok, extra=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""), flush=True)


class Run:
    """One app on PORT with a question file; `act` posts a presenter action."""

    async def start(self, text):
        d = Path(tempfile.mkdtemp())
        qpath = d / "q.yaml"
        qpath.write_text(text, encoding="utf-8")
        qfile, _ = load_questions(str(qpath))
        self.engine = e = Engine(qfile, run_secret=secrets.token_bytes(32), presenter_key="k" * 20,
                                 sink=RunStorage(d / "run"), question_file=str(qpath))
        e.public_url = BASE
        e.tunnel_status = "ready"
        e.start()
        self.app = app = create_app(e)
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
        self.serve = asyncio.create_task(self.server.serve())
        while not self.server.started:
            await asyncio.sleep(0.05)

        async def ticks():  # what __main__.py's time_limit_ticks does
            while True:
                await asyncio.sleep(0.1)
                async with app.state.lock:
                    e.check_deadline()
        self.ticker = asyncio.create_task(ticks())
        self.client = httpx.AsyncClient(base_url=BASE)

    async def act(self, a):
        e = self.engine
        sid = e.session.id if e.session else None
        r = await self.client.post("/api/presenter/action", json={"action": a, "session_id": sid},
                                   headers={"X-ARS-Key": e.presenter_key})
        r.raise_for_status()

    async def stop(self):
        self.ticker.cancel()
        await self.client.aclose()
        self.server.should_exit = True
        await self.serve


FORM = "document.querySelector('#content button.btn') !== null"
CLOSED = ("document.querySelector('#content button.btn') === null && document.querySelector('#content textarea') === null"
          " && document.querySelector('#content .msg') !== null && !document.querySelector('#content .msg.ok')")


async def timed(run, action, pages, js, limit=5000):
    """Send `action`; seconds until each page satisfies `js` (None = timeout)."""
    t0 = time.perf_counter()

    async def one(p):
        try:
            await p.wait_for_function(js, timeout=limit, polling=20)
            return time.perf_counter() - t0
        except Exception:
            return None
    tasks = [asyncio.create_task(one(p)) for p in pages]
    await run.act(action)
    return await asyncio.gather(*tasks)


def worst(ts):
    return None if any(t is None for t in ts) else max(ts)


def fmt(ts):
    return "worst=" + ("timeout" if worst(ts) is None else f"{worst(ts) * 1000:.0f} ms") + " all=" + \
        ",".join("-" if t is None else f"{t * 1000:.0f}" for t in ts)


async def main():
    run = Run()
    await run.start(PLAIN)
    e = run.engine
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        pages = []
        for i in range(8):
            ctx = await browser.new_context(viewport={"width": 390, "height": 680}, is_mobile=True)
            await ctx.add_init_script(INIT)
            pages.append(await ctx.new_page())
        main5, blocked, held, hid = pages[:5], pages[5], pages[6], pages[7]
        await blocked.route_web_socket("**/api/signal", lambda ws: ws.close())  # refused: close at once
        hold = {"on": False, "n": 0}

        async def state_route(route):
            if hold["on"]:
                hold["n"] += 1
                await asyncio.sleep(0.5)
            try:
                await route.continue_()
            except Exception:
                pass
        await held.route("**/api/q/*/state*", state_route)

        for p in pages:
            await p.goto(f"{BASE}/join?code=2000")
        await asyncio.sleep(1.5)
        sockets = [await p.evaluate("window.__open()") for p in main5]
        check("title page: every phone has a signal socket", all(n == 1 for n in sockets), str(sockets))

        # ---- 1. Next onto a [0, 20] speed round: every phone leaves for the question at once ----
        # Timed to the page's request for the question page (the signal's part). How long the browser then takes
        # to draw the page depends on the machine (5 page loads at once took 1.0-1.6 s on a 4-core Windows VM).
        async def left(p):
            await p.wait_for_event("request", timeout=5000,
                                   predicate=lambda r: r.resource_type == "document" and "/q/" in r.url)
            return time.perf_counter()
        t0 = time.perf_counter()
        leaves = [asyncio.create_task(left(p)) for p in main5]
        await run.act("next")
        ts = []
        for t in leaves:
            try:
                ts.append(await t - t0)
            except Exception:
                ts.append(None)
        # Polling alone would spread the moves over 0-2 s. A slow machine can delay a signal now and then (a 4-core
        # Windows VM took up to 1.1 s for one phone), so most phones must leave within 300 ms and every one in 1.5 s.
        mid = sorted(ts)[len(ts) // 2] if worst(ts) is not None else None
        check("speed round: most phones leave within 300 ms, all within 1.5 s",
              mid is not None and mid <= 0.3 and worst(ts) <= 1.5, fmt(ts))
        async def drawn(p):  # polled only now, so the check does not slow the page while it moves
            try:
                await p.wait_for_function(FORM, timeout=6000, polling=20)
                return time.perf_counter() - t0
            except Exception:
                return None
        fs = await asyncio.gather(*(drawn(p) for p in main5))
        check("speed round: form on all 5 phones within 3 s", worst(fs) is not None and worst(fs) <= 3.0, fmt(fs))
        for p in pages:
            await p.wait_for_function(FORM, timeout=6000)
        await run.act("stop")
        await run.act("next")  # plain question, idle
        for p in pages:
            await p.wait_for_function("location.pathname.includes('/q/') && document.querySelector('#content') !== null && !document.querySelector('#content button.btn')", timeout=6000)
        await asyncio.sleep(0.5)

        # ---- 2. Start / Stop on a plain question ----
        ts = await timed(run, "start", main5, FORM)
        check("Start Vote: form on all 5 phones within 300 ms", worst(ts) is not None and worst(ts) <= 0.3, fmt(ts))
        await asyncio.sleep(0.5)
        ts = await timed(run, "stop", main5, CLOSED)
        check("Stop Vote: closed on all 5 phones within 300 ms", worst(ts) is not None and worst(ts) <= 0.3, fmt(ts))

        # ---- 3. time limit runs out (5 s + 1.0 s grace) ----
        await run.act("next")
        await asyncio.sleep(3)
        t0 = time.perf_counter()
        await run.act("start")
        for p in main5:
            await p.wait_for_function(FORM, timeout=3000)
        ts = []
        for p in main5:
            await p.wait_for_function(CLOSED, timeout=9000, polling=20)
            ts.append(time.perf_counter() - t0)
        over = [t - 6.0 for t in ts]
        check("time limit: closed within 400 ms of deadline + grace", max(over) <= 0.4 and min(over) > -0.2,
              "after deadline ms=" + ",".join(f"{o * 1000:.0f}" for o in over))

        # ---- 4. signal socket refused on one phone: polling alone, within 2.5 s ----
        await run.act("next")
        await asyncio.sleep(3)
        no_sock = await blocked.evaluate("window.__open()")
        ts = await timed(run, "start", [blocked], FORM)
        check("socket refused: form within 2.5 s of Start", ts[0] is not None and ts[0] <= 2.5,
              f"{'timeout' if ts[0] is None else f'{ts[0] * 1000:.0f} ms'} open_sockets_before={no_sock}")
        await run.act("stop")

        # ---- 5. a poll held 500 ms around Start: form at signal time, does not disappear ----
        await run.act("next")
        await asyncio.sleep(3)
        hold["on"] = True
        await held.wait_for_event("request", predicate=lambda r: "/state" in r.url, timeout=4000)  # a poll has just begun (held 0.5 s)
        await asyncio.sleep(0.1)
        ts = await timed(run, "start", [held], FORM)
        gone = False
        t_end = time.perf_counter() + 1.8
        while time.perf_counter() < t_end:
            if not await held.evaluate(FORM):
                gone = True
                break
            await asyncio.sleep(0.05)
        hold["on"] = False
        check("held poll: form at signal time (<= 300 ms)", ts[0] is not None and ts[0] <= 0.3,
              "timeout" if ts[0] is None else f"{ts[0] * 1000:.0f} ms, held polls={hold['n']}")
        check("held poll: form does not disappear when the old poll answers", not gone)
        await run.act("stop")

        # ---- 6. hidden page: no socket; on return it shows the current state ----
        await run.act("next")
        await asyncio.sleep(3)
        before = await hid.evaluate("window.__open()")
        await hid.evaluate("""() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
                                       document.dispatchEvent(new Event('visibilitychange')); }""")
        await asyncio.sleep(1.5)
        hidden_open = await hid.evaluate("window.__open()")
        await run.act("start")
        await asyncio.sleep(3)
        still_hidden_open = await hid.evaluate("window.__open()")
        showing_form = await hid.evaluate(FORM)
        check("hidden page: no open socket (also after Start while hidden)", before == 1 and hidden_open == 0 and still_hidden_open == 0,
              f"before={before} hidden={hidden_open} after_start={still_hidden_open}")
        t0 = time.perf_counter()
        await hid.evaluate("""() => { delete document.hidden;
                                       document.dispatchEvent(new Event('visibilitychange')); }""")
        await hid.wait_for_function(FORM, timeout=5000, polling=20)
        back = time.perf_counter() - t0
        await asyncio.sleep(0.5)
        check("hidden page: on return it shows the current state", not showing_form and await hid.evaluate("window.__open()") == 1,
              f"form after {back * 1000:.0f} ms, sockets={await hid.evaluate('window.__open()')}")
        await run.act("stop")
        await browser.close()
    await run.stop()

    # ---- 7. named run: the name box stays open when a speed round opens ----
    run = Run()
    await run.start(NAMED)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        mk = []
        for i in range(2):
            ctx = await browser.new_context(viewport={"width": 390, "height": 680}, is_mobile=True)
            await ctx.add_init_script(INIT)
            mk.append(await ctx.new_page())
        nameless, named = mk
        for p in mk:
            await p.goto(f"{BASE}/join?code=2000")
        await named.wait_for_selector("form.namebox input", timeout=5000)
        await named.fill("form.namebox input", "Pat")
        await named.press("form.namebox input", "Enter")
        await asyncio.sleep(1.5)
        await nameless.wait_for_selector("form.namebox input", timeout=5000)
        await nameless.fill("form.namebox input", "x")  # name box open, typing
        await asyncio.sleep(1)
        ts = await timed(run, "next", [named], "location.pathname.includes('/q/')")
        await asyncio.sleep(3)
        still = await nameless.evaluate("!location.pathname.includes('/q/') && document.querySelector('form.namebox input') !== null")
        text = await nameless.input_value("form.namebox input")
        check("named run: phone with a name already moves on a speed round", ts[0] is not None and ts[0] <= 0.6, fmt(ts))
        check("named run: phone with the name box open stays on it", still and text == "x", f"typed={text!r}")
        await browser.close()
    await run.stop()

    print(f"\n{sum(results)}/{len(results)} passed")
    if not all(results):
        raise SystemExit(1)


asyncio.run(main())
