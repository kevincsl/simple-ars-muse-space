"""Browser check of the /make-ars-in-html-slides skill (spec docs/superpowers/specs/2026-12-21-make-ars-in-html-slides-design.md, §6).

Starts a real simple-ars (questions/sample.yaml, --no-tunnel --presenter-key <random>) and opens pages in Chromium.
One function per part; pick parts with flags (all parts when none is given):

    --layer   the simple-ars layer on a fake deck (tests/fixtures/make-ars-in-html-slides/layer-harness.html, file://):
              paste box, one frame per arrival with the right q, unload on leaving, keys after a click in the frame,
              Redraw, L, Forget link, the no-answer message, a throwing localStorage, the key only in its one place
    --a1      our own player's output (build_deck.py on tests/fixtures/make-ars-in-html-slides/deck, map from the notes),
              file://: the layer on the real deck, Start Vote clicked in the frame, fragments as steps, the title
              slide, fast arrows, a restart of simple-ars with a new key on the same port ("Link…", paste again);
              then the sample deck in the skill's examples/ once (paste, one question slide works)
    --a2      Slides' own web-page export of the fixture deck with add_to_export.py (map from the notes), file://:
              paste, a frame per question slide with the right q, the title slide, keys typed in the box stay
              there, Start Vote clicked in the frame, L, fast arrows, a restart with a new key ("Link…", paste
              again), the key never in the file; needs HTML_SLIDES_EXPORT=<the export's .html> (read only, the copy
              goes to a temp folder), skipped with a message when it is not set or the file is missing

    uv run --with playwright python tools/slides_skill_check.py [--layer] [--a1] [--a2]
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
sys.path.insert(0, str(ROOT / "tools"))
import make_slides_sample  # noqa: E402
SAMPLE = ROOT / "questions" / "sample.yaml"
HARNESS = ROOT / "tests" / "fixtures" / "make-ars-in-html-slides" / "layer-harness.html"
SAMPLE_DECK = ROOT / ".claude" / "skills" / "make-ars-in-html-slides" / "examples" / "simple-ars-sample-deck.html"
LINK_STORE = "simple-ars-deck-link"

results: list[bool] = []
skipped: list[str] = []
shot_dir = Path(tempfile.mkdtemp(prefix="slides_skill_check_"))


def check(name: str, ok, extra: object = "") -> None:
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra != "" else ""))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def new_key() -> str:
    return "k" + secrets.token_hex(8)  # never written to any file


def start_server(qpath: Path, port: int, runs: Path, key: str) -> subprocess.Popen:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "SIMPLE_ARS_NO_UPDATE_CHECK": "1"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "simple_ars", str(qpath), "--port", str(port), "--no-tunnel", "--no-update-check",
         "--no-browser", "--ai", "none", "--runs-dir", str(runs), "--presenter-key", key],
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
    """The running simple-ars: its address, key and presenter link, and where the run is."""

    def __init__(self, port: int, runs: Path, ids: list[str]):
        self.port, self.runs, self.ids = port, runs, ids
        self.base = f"http://127.0.0.1:{port}"
        self.key = new_key()
        self.proc = start_server(SAMPLE, port, runs, self.key)
        self.api = httpx.AsyncClient(base_url=self.base, headers={"X-ARS-Key": self.key})

    @property
    def link(self) -> str:
        return f"{self.base}/present?key={self.key}"

    def restart(self) -> None:
        """Stop simple-ars and start it again on the same port with a new presenter key."""
        stop_server(self.proc)
        self.key = new_key()
        self.proc = start_server(SAMPLE, self.port, self.runs, self.key)
        self.api.headers["X-ARS-Key"] = self.key

    async def close(self) -> None:
        stop_server(self.proc)
        await self.api.aclose()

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

    async def session_state(self) -> str | None:
        s = (await self.api.get("/api/presenter/state")).json()["session"]
        return s["state"] if s else None


# ---------------------------------------------------------------- the layer

FRAMES_JS = "() => [...document.querySelectorAll('#ars-frame')].map(f => f.src)"
BOX_OPEN_JS = "() => { const b = document.getElementById('ars-box'); return !!b && !b.hidden; }"
# The key anywhere but simple-ars-deck-link and the frame's address: the page, other storage, the address bar
KEY_LEAKS_JS = """(key) => {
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
  return out; }"""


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
              stored and json.loads(stored) == {"address": run.base, "key": run.key}, stored)
        bar = await page.evaluate("() => document.querySelector('#ars-bar .t').textContent")
        check("layer: the bar shows the address and the key masked", run.key not in bar and run.key[:2] in bar
              and "\u2022" in bar and run.base.split("//")[1] in bar, bar)

        # 3. a frame with q=<id> on slide 2, and the run moves there
        ok = await wait_until(page, "() => document.querySelectorAll('#ars-frame').length === 1")
        srcs = await page.evaluate(FRAMES_JS)
        check("layer: one #ars-frame on slide 2 with q=trucks-who-pays",
              ok and len(srcs) == 1 and srcs[0] == f"{run.base}/present?key={run.key}&q=trucks-who-pays", srcs)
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
              ok and info[0] == "#5" and info[1] <= 1 and info[3] == [f"{run.base}/present?key={run.key}&q=title&nav=off"], info)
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

        # 8b. whatever gets copied: a terminal line, several lines, no http://, the key alone; bad ones change nothing
        host = run.base.split("//")[1]
        for name, text, want in (
                ("a whole terminal line", f"Presenter:  {run.link}  ", run.key),
                ("several terminal lines", f"Audience: http://10.0.0.5:8000/\nPresenter:  {run.link}\nPresenter Remote QR: {run.base}/present/qr?key={run.key}\n", run.key),
                ("only the QR line", f"Presenter Remote QR: {run.base}/present/qr?key={run.key}", run.key),
                ("a link without http://", f"{host}/present?key={run.key}", run.key),
                ("the key alone, the address known", "another-key", "another-key"),
                ("a link in a sentence", f"(see {run.link}).", run.key),
                ("a link without a key", f"{run.base}/present", None),
                ("words that are no link", "not a link", None)):
            before = await page.evaluate(f"() => localStorage.getItem('{LINK_STORE}')")
            await page.keyboard.press("l")
            await wait_until(page, BOX_OPEN_JS, 2000)
            await page.evaluate("""(t) => { const i = document.querySelector('#ars-box input[type=password]');
                const d = new DataTransfer(); d.setData('text/plain', t);
                if (i.dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true}))) i.value = t; }""", text)
            await page.click("#ars-box button.save")
            stored = await page.evaluate(f"() => localStorage.getItem('{LINK_STORE}')")
            if want is None:
                bad = await page.evaluate("() => document.querySelector('#ars-box .parsed').textContent")
                check(f"layer: {name}: says so, the saved link stays", stored == before and bad != "", [stored, bad])
                await page.keyboard.press("Escape")
            else:
                check(f"layer: {name} is taken", json.loads(stored) == {"address": run.base, "key": want}, stored)
        await page.keyboard.press("l")
        await page.fill("#ars-box input[type=password]", run.link)
        await page.click("#ars-box button.save")

        # 9. the key only in its one place: not in the file, the page (frame address aside) or other storage
        await page.keyboard.press("ArrowRight")  # slide 2, a frame again
        await page.wait_for_selector("#ars-frame")
        leaks = await page.evaluate(KEY_LEAKS_JS, run.key)
        check("layer: the key is only in simple-ars-deck-link (and the frame's address)",
              not leaks and run.key not in HARNESS.read_text(encoding="utf-8"), leaks)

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
        await page.fill("#ars-box input[type=password]", f"http://127.0.0.1:{free_port()}/present?key={run.key}")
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


# ---------------------------------------------------------------- A1: our own player's output

SCREEN_UP_JS = "() => !document.querySelector('.keybox') && document.querySelectorAll('#stage .foot .btn').length > 0"
FRAGMENT_JS = "() => { const f = document.querySelector('#pl-stage section .fragment'); return f ? f.classList.contains('visible') : null; }"
# Where "Link…" is and how it looks with the mouse away: opacity counted through its parents, inside the window,
# and the topmost element at its middle (nothing covers it)
LINK_SEEN_JS = """() => {
  const b = document.querySelector('#ars-bar button.link');
  if (!b || b.offsetParent === null) return null;
  let o = 1;
  for (let n = b; n && n.nodeType === 1; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity);
  const r = b.getBoundingClientRect();
  const inside = r.width > 0 && r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight;
  const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return [Math.round(o * 100) / 100, inside, top === b, getComputedStyle(b).visibility];
}"""


async def a1_part(browser, run: Run) -> None:
    # build_deck.py on the fixture deck, each shown slide mapped to the first id in its notes
    out = make_slides_sample.build(Path(tempfile.mkdtemp(prefix="slides_skill_a1_")) / "a1-deck.html")
    url = out.as_uri()
    q_index = {q: i for i, q in enumerate(run.ids)}
    # a slide with one question hides Previous and Next (nav=off); slide 3 has two questions and keeps them
    present = lambda q: f"{run.base}/present?key={run.key}&q={q}" + ("" if q == "trucks-who-pays" else "&nav=off")  # noqa: E731
    ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
    page = await ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    slide = lambda: page.evaluate("() => location.hash")  # noqa: E731

    async def frame_src_is(want: str) -> bool:
        return await wait_until(page, "(w) => { const f = [...document.querySelectorAll('#ars-frame')];"
                                      " return f.length === 1 && f[0].src === w; }", arg=want)

    async def screen():
        h = await page.wait_for_selector("#ars-frame")
        fr = await h.content_frame()
        return fr

    try:
        await run.goto("ai-dividend")
        await run.wait_index(q_index["ai-dividend"])
        await page.goto(url + "#1")
        await page.wait_for_selector("#ars-layer", state="attached")
        plain = await page.evaluate("() => [document.querySelectorAll('#pl-stage section').length,"
                                    " document.querySelectorAll('#ars-frame').length,"
                                    " document.getElementById('ars-bar').hidden, document.getElementById('ars-box').hidden]")
        check("a1: slide 1 (cover) shows, no frame, no bar, no box", plain == [1, 0, True, True], plain)

        # 1. paste on the first question slide: a frame with its q, the run moves there
        await page.keyboard.press("ArrowRight")
        check("a1: arriving on question slide 2 opens the paste box", await wait_until(page, BOX_OPEN_JS))
        await page.fill("#ars-box input[type=password]", run.link)
        check("a1: typing in the box does not move the deck", await slide() == "#2", await slide())
        await page.click("#ars-box button.save")
        stored = await page.evaluate(f"() => localStorage.getItem('{LINK_STORE}')")
        check("a1: the link is saved (address and key)",
              stored and json.loads(stored) == {"address": run.base, "key": run.key}, stored)
        ok = await frame_src_is(present("opening-most-complex"))
        check("a1: one #ars-frame on slide 2 with q=opening-most-complex", ok, await page.evaluate(FRAMES_JS))
        cur = await run.wait_index(q_index["opening-most-complex"])
        check("a1: the run moved to opening-most-complex", cur == q_index["opening-most-complex"], cur)

        nav_btns = "() => document.querySelectorAll('.foot .l .btn, .foot .r .btn').length"
        fr = await screen()
        await wait_until(fr, SCREEN_UP_JS, 10000)
        check("a1: slide 2 (nav off) has no Previous and Next", await fr.evaluate(nav_btns) == 0, await fr.evaluate(nav_btns))

        # 2. the two-question slide: its first id
        await page.keyboard.press("ArrowRight")
        ok = await frame_src_is(present("trucks-who-pays"))
        cur = await run.wait_index(q_index["trucks-who-pays"])
        check("a1: slide 3 (two questions) loads q=trucks-who-pays and moves the run",
              ok and cur == q_index["trucks-who-pays"], [await page.evaluate(FRAMES_JS), cur])

        # 3. Start Vote clicked inside the frame starts the vote; focus comes back; → moves the slide
        fr = await screen()
        await wait_until(fr, SCREEN_UP_JS)
        await page.evaluate("() => { window.__blurs = 0; addEventListener('blur', () => window.__blurs++); }")
        await fr.locator("#stage .foot .btn.primary").first.click()
        st = None
        for _ in range(50):
            st = await run.session_state()
            if st == "voting":
                break
            await asyncio.sleep(0.1)
        check("a1: Start Vote clicked in the frame opened voting", st == "voting", st)
        await asyncio.sleep(0.6)
        active = await page.evaluate("() => [window.__blurs, document.activeElement && document.activeElement.tagName]")
        check("a1: the click took focus into the frame, and focus is back with the deck",
              active[0] >= 1 and active[1] != "IFRAME", active)
        await page.keyboard.press("ArrowRight")
        await asyncio.sleep(0.4)
        gone = await page.evaluate("() => [location.hash, document.querySelectorAll('#ars-frame').length,"
                                   " document.getElementById('ars-bar').hidden]")
        check("a1: → after the click moved the deck to slide 4; no frame, no bar there", gone == ["#4", 0, True], gone)
        check("a1: the vote keeps running after leaving the slide", await run.session_state() == "voting")

        # 4. fragments: → reveals the step first, a second → moves on, ← comes back with the step shown
        check("a1: slide 4's fragment starts hidden", await page.evaluate(FRAGMENT_JS) is False)
        await page.keyboard.press("ArrowRight")
        await asyncio.sleep(0.2)
        st4 = [await slide(), await page.evaluate(FRAGMENT_JS)]
        check("a1: → on slide 4 reveals the fragment, the slide stays", st4 == ["#4", True], st4)
        await page.keyboard.press("ArrowRight")
        await asyncio.sleep(0.2)
        check("a1: a second → moves to slide 5", await slide() == "#5", await slide())

        # 5. the title slide sends the run to the title page (the vote on trucks-who-pays is stopped first)
        ok = await frame_src_is(present("title"))
        cur = await run.wait_index(-1)
        check("a1: slide 5 loads q=title and the run goes to the title page", ok and cur == -1,
              [await page.evaluate(FRAMES_JS), cur])

        await page.keyboard.press("ArrowLeft")
        await asyncio.sleep(0.3)
        back = [await slide(), await page.evaluate(FRAGMENT_JS)]
        check("a1: ← from slide 5 comes back to slide 4 with the fragment shown", back == ["#4", True], back)

        # 6. fast arrows from slide 1 to slide 5: only slide 5's frame is ever inserted
        await page.keyboard.press("Home")
        await asyncio.sleep(0.5)
        await run.goto("ai-dividend")
        await run.wait_index(q_index["ai-dividend"])
        await page.evaluate("""() => { window.__srcs = []; window.__maxFrames = 0;
            new MutationObserver(ms => {
              for (const m of ms) for (const n of m.addedNodes) if (n.id === 'ars-frame') window.__srcs.push(n.src);
              window.__maxFrames = Math.max(window.__maxFrames, document.querySelectorAll('#ars-frame').length);
            }).observe(document.body, {childList: true, subtree: true}); }""")
        for _ in range(5):  # 1→2→3→4, the fragment, →5
            await page.keyboard.press("ArrowRight")
        await wait_until(page, "() => document.querySelectorAll('#ars-frame').length === 1")
        await asyncio.sleep(1.5)
        info = await page.evaluate("() => [location.hash, window.__maxFrames, window.__srcs]")
        check("a1: five fast arrows: only slide 5's frame (q=title) was inserted",
              info[0] == "#5" and info[1] <= 1 and info[2] == [present("title")], info)
        cur = await run.wait_index(-1)
        check("a1: after the fast arrows the run is on the title page", cur == -1, cur)

        # 7. Redraw reloads the frame; L on a plain slide opens the box, Esc closes it
        await page.keyboard.press("Home")
        await page.keyboard.press("ArrowRight")  # slide 2
        await frame_src_is(present("opening-most-complex"))
        await page.evaluate("() => { document.getElementById('ars-frame').dataset.old = '1'; }")
        await page.click("#ars-bar button.redraw")
        ok = await wait_until(page, "() => { const f = document.getElementById('ars-frame'); return !!f && !f.dataset.old; }")
        check("a1: Redraw reloads the presenter screen", ok)
        await page.keyboard.press("ArrowLeft")  # slide 1
        await page.keyboard.press("l")
        check("a1: L opens the box on a plain slide", await wait_until(page, BOX_OPEN_JS, 2000))
        await page.keyboard.press("Escape")
        check("a1: Esc closes the box", await wait_until(page, "() => document.getElementById('ars-box').hidden", 2000))

        # 8. the key only in its one place
        await page.keyboard.press("ArrowRight")
        await page.wait_for_selector("#ars-frame")
        leaks = await page.evaluate(KEY_LEAKS_JS, run.key)
        check("a1: the key is only in simple-ars-deck-link (and the frame's address), never in the file",
              not leaks and run.key not in out.read_text(encoding="utf-8"), leaks)

        # 9. simple-ars restarted on the same port with a new key: the core's key box, the deck's own box, "Link…", paste, next arrival
        await page.keyboard.press("ArrowLeft")  # slide 1
        await asyncio.sleep(0.3)
        old_key = run.key
        run.restart()
        await page.mouse.move(5, 5)
        await page.keyboard.press("ArrowRight")  # slide 2, the old key
        fr = await screen()
        ok = await wait_until(fr, "() => !!document.querySelector('.keybox input[type=password]')", 10000)
        srcs = await page.evaluate(FRAMES_JS)
        check("a1: after the restart the frame (old key) shows the core's key box",
              ok and srcs == [f"{run.base}/present?key={old_key}&q=opening-most-complex&nav=off"], srcs)
        ok = await wait_until(page, BOX_OPEN_JS, 5000)
        said = await page.inner_text("#ars-box .parsed")
        check("a1: the deck's own box opens by itself and says there is a new key", ok and "new presenter key" in said, said)
        await page.click("#ars-box button.close")
        await asyncio.sleep(0.5)  # any opacity transition over
        seen = await page.evaluate(LINK_SEEN_JS)
        check("a1: \u201cLink\u2026\u201d is visible without hovering (opacity > 0, in the window, on top)",
              seen is not None and seen[0] > 0 and seen[1] and seen[2] and seen[3] == "visible", seen)
        await page.click("#ars-bar button.link")
        await wait_until(page, BOX_OPEN_JS, 2000)
        await page.fill("#ars-box input[type=password]", run.link)
        await page.click("#ars-box button.save")
        stored = await page.evaluate(f"() => localStorage.getItem('{LINK_STORE}')")
        check("a1: the new link replaced the old one in storage",
              stored and json.loads(stored) == {"address": run.base, "key": run.key}, stored)
        await page.keyboard.press("ArrowRight")  # the next arrival: slide 3
        ok = await frame_src_is(present("trucks-who-pays"))
        fr = await screen()
        up = await wait_until(fr, SCREEN_UP_JS, 10000)
        cur = await run.wait_index(q_index["trucks-who-pays"])
        check("a1: with the new link the next question slide loads (no key box) and moves the run",
              ok and up and cur == q_index["trucks-who-pays"], [await page.evaluate(FRAMES_JS), up, cur])
        check("a1: no script errors on the page", not errors, errors)
    except Exception as e:
        check("a1 part ran to the end", False, repr(e))
    finally:
        if not all(results):
            await shot(page, "a1")
        await ctx.close()

    # 10. the sample deck in the skill's examples/, once: paste, one question slide works
    ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
    page = await ctx.new_page()
    try:
        await run.goto("ai-dividend")
        await run.wait_index(q_index["ai-dividend"])
        await page.goto(SAMPLE_DECK.as_uri() + "#2")
        ok = await wait_until(page, BOX_OPEN_JS)
        await page.fill("#ars-box input[type=password]", run.link)
        await page.click("#ars-box button.save")
        ok = ok and await wait_until(page, "(w) => { const f = [...document.querySelectorAll('#ars-frame')];"
                                           " return f.length === 1 && f[0].src === w; }",
                                     arg=present("opening-most-complex"))
        h = await page.wait_for_selector("#ars-frame")
        up = await wait_until(await h.content_frame(), SCREEN_UP_JS, 10000)
        cur = await run.wait_index(q_index["opening-most-complex"])
        check("sample deck: the pasted link loads slide 2's presenter screen and moves the run",
              ok and up and cur == q_index["opening-most-complex"], [await page.evaluate(FRAMES_JS), up, cur])
    except Exception as e:
        check("sample deck step ran to the end", False, repr(e))
        await shot(page, "sample")
    finally:
        await ctx.close()


# ---------------------------------------------------------------- A2: Slides' own export

ADD_TO_EXPORT = ROOT / ".claude" / "skills" / "make-ars-in-html-slides" / "add_to_export.py"
# The layer sits exactly on the shown slide's canvas
ON_SLIDE_JS = """() => {
  const f = document.getElementById('ars-frame');
  const s = document.getElementById(location.hash.slice(1));
  const c = s && s.querySelector('.slide');
  if (!f || !c) return null;
  const a = f.getBoundingClientRect(), b = c.getBoundingClientRect();
  return Math.max(Math.abs(a.left - b.left), Math.abs(a.top - b.top), Math.abs(a.width - b.width),
                  Math.abs(a.height - b.height)) < 1.5;
}"""


def build_export(export: Path) -> tuple[Path, dict]:
    """add_to_export.py on the export, each slide mapped to the first id in its notes; the copy in a temp folder."""
    folder = Path(tempfile.mkdtemp(prefix="slides_skill_a2_"))
    rows = json.loads(subprocess.run([sys.executable, str(ADD_TO_EXPORT), "list", str(export)],
                                     capture_output=True, text=True, check=True).stdout)
    slides = {str(r["n"]): r["note_ids"][0] for r in rows if r["note_ids"]}
    (folder / "map.json").write_text(json.dumps({"slides": slides}), encoding="utf-8")
    out = folder / "a2-deck.html"
    r = subprocess.run([sys.executable, str(ADD_TO_EXPORT), "build", str(export), str(folder / "map.json"),
                        "--questions", str(SAMPLE), "-o", str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"add_to_export.py failed: {r.stderr.strip()}")
    return out, slides


async def a2_part(browser, run: Run) -> None:
    export = os.environ.get("HTML_SLIDES_EXPORT", "")
    if not export or not Path(export).is_file():
        why = "HTML_SLIDES_EXPORT is not set" if not export else f"HTML_SLIDES_EXPORT names no file: {export}"
        print(f"SKIP a2: {why}. Set HTML_SLIDES_EXPORT to Slides' web-page export of the fixture deck to run it.")
        skipped.append("a2")
        return
    before = Path(export).read_bytes()
    out, slides = build_export(Path(export))
    check("a2: the map from the export's notes", slides == {"2": "opening-most-complex", "3": "trucks-who-pays",
                                                             "5": "title"}, slides)
    url = out.as_uri()
    q_index = {q: i for i, q in enumerate(run.ids)}
    present = lambda q: f"{run.base}/present?key={run.key}&q={q}"  # noqa: E731
    ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
    page = await ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    slide = lambda: page.evaluate("() => location.hash")  # noqa: E731

    async def frame_src_is(want: str) -> bool:
        return await wait_until(page, "(w) => { const f = [...document.querySelectorAll('#ars-frame')];"
                                      " return f.length === 1 && f[0].src === w; }", arg=want)

    async def screen():
        h = await page.wait_for_selector("#ars-frame")
        return await h.content_frame()

    async def go_to(want: str, key: str = "ArrowRight", presses: int = 4) -> bool:
        """Press the key until the deck shows slide #want (a click step on the way takes one press more)."""
        for _ in range(presses):
            if await slide() == want:
                return True
            await page.keyboard.press(key)
            await wait_until(page, "(w) => location.hash === w", 800, arg=want)
        return await slide() == want

    nothing_js = ("() => [document.querySelectorAll('#ars-frame').length, document.getElementById('ars-bar').hidden,"
                  " document.getElementById('ars-box').hidden]")
    try:
        await run.goto("ai-dividend")
        await run.wait_index(q_index["ai-dividend"])
        await page.goto(url)
        await page.wait_for_selector("#ars-layer", state="attached")
        await asyncio.sleep(0.5)
        plain = await page.evaluate(nothing_js)
        check("a2: slide 1 (cover): no frame, no bar, no box", plain == [0, True, True], plain)

        # 1. the paste box on the first question slide; typing (arrows too) stays in the box
        await page.keyboard.press("ArrowRight")
        check("a2: arriving on question slide 2 opens the paste box", await wait_until(page, BOX_OPEN_JS))
        await page.fill("#ars-box input[type=password]", run.link)
        await page.press("#ars-box input[type=password]", "ArrowRight")
        await page.press("#ars-box input[type=password]", "PageDown")
        await page.press("#ars-box input[type=password]", " ")
        await asyncio.sleep(0.4)
        check("a2: typing in the box (arrows, Page Down, space) does not move the deck", await slide() == "#2",
              await slide())
        await page.click("#ars-box button.save")
        await asyncio.sleep(0.4)
        check("a2: clicking \u201cUse this link\u201d does not move the deck (the player moves on any click)",
              await slide() == "#2", await slide())
        stored = await page.evaluate(f"() => localStorage.getItem('{LINK_STORE}')")
        check("a2: the link is saved (address and key)",
              stored and json.loads(stored) == {"address": run.base, "key": run.key}, stored)
        ok = await frame_src_is(present("opening-most-complex"))
        check("a2: one #ars-frame on slide 2 with q=opening-most-complex", ok, await page.evaluate(FRAMES_JS))
        cur = await run.wait_index(q_index["opening-most-complex"])
        check("a2: the run moved to opening-most-complex", cur == q_index["opening-most-complex"], cur)
        fr = await screen()
        check("a2: the presenter screen loads in the frame (the export's CSP allows it)",
              await wait_until(fr, SCREEN_UP_JS, 10000))
        check("a2: the presenter screen sits exactly on the slide", await page.evaluate(ON_SLIDE_JS))
        await page.evaluate("() => { document.getElementById('ars-frame').dataset.old = '1'; }")
        await page.click("#ars-bar button.redraw")
        ok = await wait_until(page, "() => { const f = document.getElementById('ars-frame'); return !!f && !f.dataset.old; }")
        check("a2: Redraw reloads the presenter screen, the deck stays", ok and await slide() == "#2", await slide())

        # 2. slide 3 (two questions): its first id; Start Vote clicked in the frame; focus comes back
        await page.keyboard.press("ArrowRight")
        ok = await frame_src_is(present("trucks-who-pays"))
        cur = await run.wait_index(q_index["trucks-who-pays"])
        check("a2: slide 3 loads q=trucks-who-pays and moves the run", ok and cur == q_index["trucks-who-pays"],
              [await page.evaluate(FRAMES_JS), cur])
        fr = await screen()
        await wait_until(fr, SCREEN_UP_JS, 10000)
        await page.evaluate("() => { window.__blurs = 0; addEventListener('blur', () => window.__blurs++); }")
        await fr.locator("#stage .foot .btn.primary").first.click()
        st = None
        for _ in range(50):
            st = await run.session_state()
            if st == "voting":
                break
            await asyncio.sleep(0.1)
        check("a2: Start Vote clicked in the frame opened voting", st == "voting", st)
        await asyncio.sleep(0.6)
        active = await page.evaluate("() => [window.__blurs, document.activeElement && document.activeElement.tagName]")
        check("a2: the click took focus into the frame, and focus is back with the deck",
              active[0] >= 1 and active[1] != "IFRAME", active)
        await page.keyboard.press("ArrowRight")
        await asyncio.sleep(0.5)
        gone = await page.evaluate("() => [location.hash, document.querySelectorAll('#ars-frame').length,"
                                   " document.getElementById('ars-bar').hidden]")
        check("a2: \u2192 after the click moved the deck to slide 4; no frame, no bar there", gone == ["#4", 0, True], gone)

        # 3. slide 5 sends the run to the title page
        await go_to("#5")
        ok = await frame_src_is(present("title"))
        cur = await run.wait_index(-1)
        check("a2: slide 5 loads q=title and the run goes to the title page", ok and cur == -1,
              [await slide(), await page.evaluate(FRAMES_JS), cur])

        # 4. back to slide 1: nothing there; L opens the box, Esc closes it
        await go_to("#1", "ArrowLeft", 8)
        await asyncio.sleep(0.4)
        plain = await page.evaluate(nothing_js)
        check("a2: back on slide 1: no frame, no bar", await slide() == "#1" and plain[:2] == [0, True],
              [await slide(), plain])
        await page.keyboard.press("l")
        check("a2: L opens the box on a plain slide", await wait_until(page, BOX_OPEN_JS, 2000))
        await page.keyboard.press("Escape")
        check("a2: Esc closes the box", await wait_until(page, "() => document.getElementById('ars-box').hidden", 2000))

        # 5. fast arrows from slide 1 to slide 5: only slide 5's frame is ever inserted
        await run.goto("ai-dividend")
        await run.wait_index(q_index["ai-dividend"])
        await page.evaluate("""() => { window.__srcs = []; window.__maxFrames = 0;
            new MutationObserver(ms => {
              for (const m of ms) for (const n of m.addedNodes) if (n.id === 'ars-frame') window.__srcs.push(n.src);
              window.__maxFrames = Math.max(window.__maxFrames, document.querySelectorAll('#ars-frame').length);
            }).observe(document.body, {childList: true, subtree: true}); }""")
        for _ in range(6):  # 1→2→3→4, its click step, →5 (one press more does nothing on the last slide)
            await page.keyboard.press("ArrowRight")
        await wait_until(page, "() => document.querySelectorAll('#ars-frame').length === 1")
        await asyncio.sleep(1.5)
        info = await page.evaluate("() => [location.hash, window.__maxFrames, window.__srcs]")
        check("a2: fast arrows: only slide 5's frame (q=title) was inserted",
              info[0] == "#5" and info[1] <= 1 and info[2] == [present("title")], info)
        cur = await run.wait_index(-1)
        check("a2: after the fast arrows the run is on the title page", cur == -1, cur)

        # 6. a smaller, taller window: the presenter screen still sits on the slide
        await page.set_viewport_size({"width": 1000, "height": 800})
        await asyncio.sleep(0.6)
        check("a2: after a resize the presenter screen still sits on the slide", await page.evaluate(ON_SLIDE_JS))
        await page.set_viewport_size({"width": 1280, "height": 720})

        # 7. the key only in its one place; the built file has no link or key
        leaks = await page.evaluate(KEY_LEAKS_JS, run.key)
        text = out.read_text(encoding="utf-8")
        check("a2: the key is only in simple-ars-deck-link (and the frame's address), never in the file",
              not leaks and run.key not in text and f":{run.port}" not in text, leaks)
        check("a2: the export itself is unchanged", Path(export).read_bytes() == before)

        # 8. simple-ars restarted with a new key: the core's key box, the deck's own box, "Link…" visible, paste, next arrival
        await go_to("#1", "ArrowLeft", 8)
        await asyncio.sleep(0.3)
        old_key = run.key
        run.restart()
        await page.mouse.move(5, 5)
        await page.keyboard.press("ArrowRight")  # slide 2, the old key
        fr = await screen()
        ok = await wait_until(fr, "() => !!document.querySelector('.keybox input[type=password]')", 10000)
        srcs = await page.evaluate(FRAMES_JS)
        check("a2: after the restart the frame (old key) shows the core's key box",
              ok and srcs == [f"{run.base}/present?key={old_key}&q=opening-most-complex"], srcs)
        ok = await wait_until(page, BOX_OPEN_JS, 5000)
        said = await page.inner_text("#ars-box .parsed")
        check("a2: the deck's own box opens by itself and says there is a new key", ok and "new presenter key" in said, said)
        await page.click("#ars-box button.close")
        await asyncio.sleep(0.5)
        seen = await page.evaluate(LINK_SEEN_JS)
        check("a2: \u201cLink\u2026\u201d is visible without hovering (opacity > 0, in the window, on top)",
              seen is not None and seen[0] > 0 and seen[1] and seen[2] and seen[3] == "visible", seen)
        await page.click("#ars-bar button.link")
        await wait_until(page, BOX_OPEN_JS, 2000)
        await page.fill("#ars-box input[type=password]", run.link)
        await page.click("#ars-box button.save")
        stored = await page.evaluate(f"() => localStorage.getItem('{LINK_STORE}')")
        check("a2: the new link replaced the old one in storage",
              stored and json.loads(stored) == {"address": run.base, "key": run.key}, stored)
        await page.keyboard.press("ArrowRight")  # the next arrival: slide 3
        ok = await frame_src_is(present("trucks-who-pays"))
        up = await wait_until(await screen(), SCREEN_UP_JS, 10000)
        cur = await run.wait_index(q_index["trucks-who-pays"])
        check("a2: with the new link the next question slide loads (no key box) and moves the run",
              ok and up and cur == q_index["trucks-who-pays"], [await page.evaluate(FRAMES_JS), up, cur])
        check("a2: no script errors on the page", not errors, errors)
    except Exception as e:
        check("a2 part ran to the end", False, repr(e))
    finally:
        if not all(results):
            await shot(page, "a2")
        await ctx.close()


# ---------------------------------------------------------------- main

PARTS = {"layer": layer_part, "a1": a1_part, "a2": a2_part}


async def main(parts: list[str]) -> int:
    from simple_ars.questions import parse_questions

    qf, _ = parse_questions(SAMPLE.read_text(encoding="utf-8"))
    ids = [q.id for q in qf.questions]
    folder = Path(tempfile.mkdtemp(prefix="slides_skill_run_"))
    run = Run(free_port(), folder / "runs", ids)
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            for name in parts:
                await PARTS[name](browser, run)
            await browser.close()
    except Exception as e:
        check("check ran to the end", False, repr(e))
    finally:
        await run.close()
    ok = all(results) and (bool(results) or set(skipped) == set(parts))
    print(("ALL STEPS OK" if ok else "FAILED") + (f" (skipped: {', '.join(skipped)})" if skipped else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in PARTS:
        ap.add_argument(f"--{name}", action="store_true", help=f"run the {name} part")
    args = ap.parse_args()
    chosen = [n for n in PARTS if getattr(args, n)] or list(PARTS)
    sys.exit(asyncio.run(main(chosen)))
