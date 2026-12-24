"""Browser check of simple-ars embedded in another site's page (simple-ars-embed spec, sections 2-4 and 6).

Starts simple-ars on a free port with --presenter-key 2468 (--no-tunnel --ai none) and serves pages from ANOTHER
port. A page with two frames on screen, /present?q=<q1> and /present?q=<q2>: the key box, a key typed in frame 1
that frame 2 (already loaded) picks up by itself, Start Vote inside a frame, a reload that keeps the vote, a reload
of the other frame that moves the run (and stops the vote), keys inside the frame. A deck-like page with the same
two frames, only one shown at a time: loading or reloading it does not move the run to the hidden frame's
question, a hidden frame does not poll, and showing the other frame moves the run there (stopping the vote).
Then a plain tab with ?q=, ?q=title (the title page), the pause after 8 wrong keys, a whole link in the key box,
the report of a refused key to the page around the frame, and `&nav=off`
(no Previous and Next, their keys do nothing) on every kind of item.

    uv run --with playwright python tools/embed_check.py
"""
import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import struct
import tempfile
import time
import zlib
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
KEY = "2468"
QUESTIONS = """title: Embed check
audience: named
code: "4321"
language: en
questions:
  - id: q1
    type: choice
    title: First
    options: ["Red", "Blue"]
  - id: q2
    type: choice
    title: Second
    options: ["Red", "Blue"]
  - id: q3
    type: choice
    title: Third
    options: ["Red", "Blue"]
  - id: board
    type: scoreboard
    title: Halftime
  - id: info
    type: page
    title: About
    text: Hello
  - id: pic
    type: page
    title: A picture
    image: pic.png
"""

def tiny_png(w: int = 64, h: int = 48) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\x00" + b"\x30\x60\xc0" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


results: list[bool] = []
shot_dir = Path(tempfile.mkdtemp(prefix="embed_check_"))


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
        [sys.executable, "-m", "simple_ars", str(qpath), "--port", str(port), "--no-tunnel", "--no-update-check",
         "--no-browser", "--ai", "none", "--runs-dir", str(runs), "--presenter-key", KEY],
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


async def wait_until(page, js, timeout=8000) -> bool:
    try:
        await page.wait_for_function(js, timeout=timeout)
        return True
    except Exception:
        return False


async def main() -> int:
    folder = Path(tempfile.mkdtemp())
    qpath = folder / "embed.yaml"
    qpath.write_text(QUESTIONS, encoding="utf-8")
    (folder / "pic.png").write_bytes(tiny_png())
    port, site_port = free_port(), free_port()
    proc, _ = start_server(qpath, port, folder / "runs")
    base = f"http://127.0.0.1:{port}"
    # The other site: a different port is a different origin, as a real slide site would be.
    site = folder / "site"
    site.mkdir()
    (site / "index.html").write_text(f"""<!doctype html><title>Slides</title>
<iframe id="f1" src="{base}/present?q=q1" style="width:1280px;height:720px;border:0"></iframe>
<iframe id="f2" src="{base}/present?q=q2" style="width:1280px;height:720px;border:0"></iframe>""")
    # A deck: every slide loaded, only one shown (the others display:none).
    (site / "deck.html").write_text(f"""<!doctype html><title>Deck</title><style>body{{margin:0}}</style>
<iframe id="f1" src="{base}/present?q=q1" style="width:1280px;height:720px;border:0"></iframe>
<iframe id="f2" src="{base}/present?q=q2" style="width:1280px;height:720px;border:0;display:none"></iframe>""")
    web = subprocess.Popen([sys.executable, "-m", "http.server", str(site_port), "--bind", "127.0.0.1", "-d", str(site)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    page = None
    try:
        async with httpx.AsyncClient(base_url=base, headers={"X-ARS-Key": KEY}) as api, async_playwright() as p:
            browser = await p.chromium.launch()
            ctx = await browser.new_context(viewport={"width": 1300, "height": 1500})
            page = await ctx.new_page()

            async def state() -> dict:
                st = (await api.get("/api/presenter/state")).json()
                s = st["session"]
                return {"i": st["current_index"], "st": s["state"] if s else None, "sid": s["id"] if s else None}

            async def fr(n: int):
                h = await page.query_selector(f"#f{n}")
                return await h.content_frame()

            async def reload_frame(n: int, q: str) -> None:
                await page.evaluate(f"document.getElementById('f{n}').src = '{base}/present?q={q}&t=' + Date.now()")
                await asyncio.sleep(1)

            async def wait_state(**want) -> dict:
                cur = await state()
                for _ in range(50):
                    if all(cur[a] == b for a, b in want.items()):
                        break
                    await asyncio.sleep(0.1)
                    cur = await state()
                return cur

            async def screen_up(fn) -> bool:
                return await wait_until(fn, "() => document.querySelectorAll('#stage .foot .btn').length > 0")

            def stops_of(sid: str) -> list:
                events = []
                for rd in (folder / "runs").glob("*/events.jsonl"):
                    events += [json.loads(l) for l in rd.read_text(encoding="utf-8").splitlines() if l.strip()]
                return [e for e in events if e.get("type") == "voting_stopped"
                        and e.get("session_id", e.get("session")) == sid]

            await page.goto(f"http://127.0.0.1:{site_port}/index.html")
            f1, f2 = await fr(1), await fr(2)

            # 1. no key yet: the key box in both frames; the key typed in frame 1 opens frame 2 too, no reload
            ok = await wait_until(f1, "() => !!document.querySelector('.keybox input[type=password]')")
            ok2 = await wait_until(f2, "() => !!document.querySelector('.keybox input[type=password]')")
            check("both frames show the key box", ok and ok2)
            label = await f1.inner_text(".keybox-label")
            check("the box asks for the link or the key", "Paste the presenter link, or type the key" in label, label)
            check("the box takes a long link", await f1.evaluate("() => document.querySelector('.keybox input').maxLength") >= 1000)
            await f1.fill(".keybox input", KEY)
            check("the eye is named Show the key", await f1.evaluate("() => document.querySelector('.keybox-eye').getAttribute('aria-label')") == "Show the key")
            await f1.click(".keybox-eye")
            shown = await f1.evaluate("() => [document.querySelector('.keybox input').type, document.querySelector('.keybox-eye').getAttribute('aria-pressed'), document.activeElement === document.querySelector('.keybox input')]")
            check("the eye (Show the key) makes the key readable and keeps focus", shown == ["text", "true", True], str(shown))
            await f1.click(".keybox-eye")
            check("Hide covers it again", await f1.evaluate("() => document.querySelector('.keybox input').type") == "password")
            await f1.click(".keybox button[type=submit]")
            check("the key opens the presenter screen in frame 1", await screen_up(f1))
            t0 = time.monotonic()
            gone = await wait_until(f2, "() => !document.querySelector('.keybox') && document.querySelectorAll('#stage .foot .btn').length > 0", 3000)
            check("frame 2 (already loaded) drops its key box by itself within 3 s", gone,
                  f"{time.monotonic() - t0:.1f} s")

            # 2. frame 2 reloaded needs no key either, and moves the run to question 2
            await reload_frame(2, "q2")
            f2 = await fr(2)
            shared = await screen_up(f2)
            box2 = await f2.evaluate("() => !!document.querySelector('.keybox')")
            check("frame 2 reloaded needs no key (sessionStorage shared across the frames)", shared and not box2)
            cur = await wait_state(i=1)
            check("frame 2's slide moved the run to question 2", cur["i"] == 1, cur)

            # 3. frame 1 again: back to question 1, start the vote inside the frame
            await reload_frame(1, "q1")
            f1 = await fr(1)
            await screen_up(f1)
            cur = await wait_state(i=0)
            check("reloading frame 1 (q=q1) moves the run back to question 1", cur["i"] == 0 and cur["st"] == "idle", cur)
            await f1.locator("#stage .foot .btn.primary").first.click()
            cur = await wait_state(st="voting")
            check("Start Vote clicked inside the frame starts the vote", cur["st"] == "voting" and cur["i"] == 0, cur)
            voting_sid = cur["sid"]

            # 4. reload frame 1: still voting, same session
            await reload_frame(1, "q1")
            f1 = await fr(1)
            await screen_up(f1)
            await asyncio.sleep(1.5)
            cur = await state()
            check("reloading frame 1 keeps the vote running", cur["st"] == "voting" and cur["sid"] == voting_sid, cur)

            # 5. reload frame 2: the run moves to question 2, question 1's vote is stopped by the presenter
            await reload_frame(2, "q2")
            cur = await wait_state(i=1)
            check("reloading frame 2 moves the run to question 2", cur["i"] == 1, cur)
            stops = stops_of(voting_sid)
            check("question 1's vote was stopped by the presenter first",
                  any(e.get("by") == "presenter" for e in stops), stops)

            # 6. a key inside the frame (after clicking it)
            f2 = await fr(2)
            await screen_up(f2)
            await page.click("#f2")
            await asyncio.sleep(0.5)
            await page.keyboard.press("ArrowRight")
            cur = await wait_state(i=2)
            check("ArrowRight inside the frame goes to the next question", cur["i"] == 2, cur)

            # 7. a deck page that keeps both frames loaded, only frame 1 shown. A vote is open on question 1.
            await api.post("/api/presenter/action", json={"action": "goto", "question": "q1"})
            cur = await wait_state(i=0)
            if cur["st"] != "idle":
                await api.post("/api/presenter/action", json={"action": "clear", "session_id": cur["sid"]})
                cur = await wait_state(st="idle")
            await api.post("/api/presenter/action", json={"action": "start", "session_id": cur["sid"]})
            cur = await wait_state(i=0, st="voting")
            deck_sid = cur["sid"]
            check("deck: a vote is open on question 1 before the deck loads", cur["i"] == 0 and cur["st"] == "voting", cur)
            hidden_polls: list[str] = []
            shown_polls: list[str] = []
            watched: list = []  # [hidden frame, shown frame]

            def on_request(req) -> None:
                try:
                    if "/api/presenter/" in req.url and watched:
                        if req.frame == watched[0]:
                            hidden_polls.append(req.url)
                        elif req.frame == watched[1]:
                            shown_polls.append(req.url)
                except Exception:
                    pass

            for n in range(2):  # the first load, then a reload of the whole deck
                await page.goto(f"http://127.0.0.1:{site_port}/deck.html")
                f1 = await fr(1)
                await screen_up(f1)
                watched[:] = [await fr(2), f1]
                hidden_polls.clear()
                shown_polls.clear()
                page.on("request", on_request)
                await asyncio.sleep(3)
                page.remove_listener("request", on_request)
                cur = await state()
                check(f"deck {'reloaded' if n else 'loaded'}: the run stays on question 1 and the vote stays open",
                      cur["i"] == 0 and cur["st"] == "voting" and cur["sid"] == deck_sid, cur)
                check(f"deck {'reloaded' if n else 'loaded'}: the hidden frame does not poll (the shown one does)",
                      not hidden_polls and len(shown_polls) >= 2, f"{len(hidden_polls)} / {len(shown_polls)}")
            # next slide: frame 1 hidden, frame 2 shown
            await page.evaluate("() => { f1.style.display = 'none'; f2.style.display = ''; }")
            cur = await wait_state(i=1)
            check("deck: showing frame 2 moves the run to question 2", cur["i"] == 1, cur)
            check("deck: question 1's vote was stopped by the presenter first",
                  any(e.get("by") == "presenter" for e in stops_of(deck_sid)), stops_of(deck_sid))
            f2 = await fr(2)
            check("deck: frame 2 draws the presenter screen", await screen_up(f2))
            # back: frame 1 shown again moves the run back (its kept round)
            await page.evaluate("() => { f2.style.display = 'none'; f1.style.display = ''; }")
            cur = await wait_state(i=0)
            check("deck: showing frame 1 again moves the run back to question 1", cur["i"] == 0, cur)
            # scrolled away: a frame below the fold that is scrolled into view moves the run
            await page.evaluate("() => { f2.style.display = ''; f2.style.marginTop = '3000px'; }")
            await asyncio.sleep(1.5)
            cur = await state()
            check("deck: a frame scrolled out of view does not move the run", cur["i"] == 0, cur)
            await page.evaluate("() => f2.scrollIntoView()")
            cur = await wait_state(i=1)
            check("deck: scrolling it into view moves the run to its question", cur["i"] == 1, cur)

            # 8. a plain tab (not a frame) with ?key= and ?q=: moves the run at once, as before
            await page.close()
            ctx2 = await browser.new_context(viewport={"width": 1280, "height": 720})
            pg = await ctx2.new_page()
            await pg.goto(f"{base}/present?key={KEY}&q=q3")
            await screen_up(pg)
            cur = await wait_state(i=2)
            check("a plain tab with ?q=q3 moves the run to question 3", cur["i"] == 2, cur)
            check("the plain tab's address keeps neither key nor q", pg.url.rstrip("/").endswith("/present"), pg.url)

            # 8a. ?q=title during a vote on question 3: the vote is stopped and kept, the run is on the title page
            await api.post("/api/presenter/action", json={"action": "start", "session_id": cur["sid"]})
            cur = await wait_state(st="voting")
            title_sid = cur["sid"]
            await pg.goto(f"{base}/present?q=title")
            cur = await wait_state(i=-1)
            check("?q=title moves the run to the title page", cur["i"] == -1 and cur["sid"] is None, cur)
            check("?q=title stopped question 3's vote first", any(e.get("by") == "presenter" for e in stops_of(title_sid)))
            check("the title page is shown", await wait_until(pg, "() => !!document.querySelector('#stage .title-page')"))
            n_events = len(stops_of(title_sid))
            await pg.goto(f"{base}/present?q=title")
            await screen_up(pg)
            await asyncio.sleep(1.5)
            cur = await state()
            check("?q=title again on the title page changes nothing", cur["i"] == -1 and len(stops_of(title_sid)) == n_events, cur)
            await api.post("/api/presenter/action", json={"action": "goto", "question": "q3"})
            cur = await wait_state(i=2)
            check("question 3's round comes back after the title page", cur["sid"] == title_sid and cur["st"] == "stopped", cur)
            await ctx2.close()

            # 8b. an info page with a picture in a frame of another site, the key typed in the box: the picture
            # loads without the cookie (a cross-site frame never sends it)
            ctx4 = await browser.new_context(viewport={"width": 1300, "height": 760})
            pg4 = await ctx4.new_page()
            (site / "pic.html").write_text(f"""<!doctype html><title>Pic</title><style>body{{margin:0}}</style>
<iframe id="f1" src="{base}/present?q=pic" style="width:1280px;height:720px;border:0"></iframe>""")
            await pg4.goto(f"http://127.0.0.1:{site_port}/pic.html")
            fp = await (await pg4.query_selector("#f1")).content_frame()
            await fp.wait_for_selector(".keybox input")
            await fp.fill(".keybox input", KEY)
            await fp.click(".keybox button[type=submit]")
            shown_pic = await wait_until(fp, "() => { const i = document.querySelector('img.page-pic'); return !!i && i.complete && i.naturalWidth > 0; }")
            check("info page picture loads in a frame after the key was typed in the box", shown_pic)
            await ctx4.close()

            # 8c. &nav=off: on every kind of item no Previous/Next button and no action from their keys; the other
            # buttons and Enter work; it stays after a reload; without it (or with another value) both buttons are there
            ctx8 = await browser.new_context(viewport={"width": 1300, "height": 760})
            pg8 = await ctx8.new_page()
            await pg8.goto(f"{base}/present?key={KEY}")
            await screen_up(pg8)
            labels = "() => [...document.querySelectorAll('.foot .btn, .phone-col .btn')].map((b) => b.textContent)"
            nav_btns = "() => document.querySelectorAll('.foot .l .btn, .foot .r .btn, .phone-col .l .btn, .phone-col .r .btn').length"
            items = {"title": -1, "q1": 0, "q2": 1, "board": 3, "info": 4, "pic": 5}
            for q, i in items.items():
                # start each item from elsewhere, so the slide's own goto is what brings the run there
                await api.post("/api/presenter/action", json={"action": "goto", "question": "q3"})
                await pg8.goto(f"{base}/present?q={q}&nav=off")
                cur = await wait_state(i=i)
                await wait_until(pg8, "() => !!document.querySelector('.foot')")
                await asyncio.sleep(0.5)
                check(f"nav=off: ?q={q} opens it, without Previous and Next", cur["i"] == i and await pg8.evaluate(nav_btns) == 0,
                      [cur, await pg8.evaluate(labels)])
                for k in ("ArrowRight", "PageDown", "ArrowLeft", "PageUp"):
                    await pg8.keyboard.press(k)
                    await asyncio.sleep(0.3)
                check(f"nav=off: the Next and Previous keys do nothing on {q}", (await state())["i"] == i)
                await pg8.goto(f"{base}/present?q={q}")
                await wait_until(pg8, "() => document.querySelectorAll('.foot .btn').length > 0")
                n = await pg8.evaluate(nav_btns)
                check(f"without nav=off {q} has its buttons", n == (1 if q in ("title", "pic") else 2), n)
            await pg8.goto(f"{base}/present?q=q2&nav=off")
            cur = await wait_state(i=1)
            await screen_up(pg8)
            if cur["st"] != "idle":
                await api.post("/api/presenter/action", json={"action": "clear", "session_id": cur["sid"]})
                await wait_state(st="idle")
                await asyncio.sleep(1.5)
            await pg8.keyboard.press("Enter")
            check("nav=off: Enter still starts the vote", (await wait_state(st="voting"))["st"] == "voting")
            await asyncio.sleep(1)
            await pg8.locator(".foot .btn.primary").first.click()
            check("nav=off: Stop Vote still works", (await wait_state(st="stopped"))["st"] == "stopped")
            await wait_until(pg8, "() => document.querySelectorAll('.foot .btn').length === 1")
            check("nav=off: only Clear Vote after Stop", await pg8.evaluate("() => document.querySelectorAll('.foot .c .btn').length") == 1
                  and await pg8.evaluate(nav_btns) == 0, await pg8.evaluate(labels))
            check("nav=off stays on the address, q does not", pg8.url.endswith("/present?nav=off"), pg8.url)
            await pg8.reload()
            await screen_up(pg8)
            check("nav=off: still off after a reload", await pg8.evaluate(nav_btns) == 0)
            await api.post("/api/presenter/action", json={"action": "next", "session_id": (await state())["sid"]})
            check("nav=off: another presenter screen still moves the run", (await wait_state(i=2))["i"] == 2)
            await pg8.goto(f"{base}/present?q=q2&nav=on")
            await screen_up(pg8)
            check("nav=on is as without it", await pg8.evaluate(nav_btns) == 2)
            await ctx8.close()

            # 9. a fresh context: 8 wrong keys, then the pause
            ctx3 = await browser.new_context(viewport={"width": 1280, "height": 720})
            pg = await ctx3.new_page()
            await pg.goto(f"{base}/present")
            await pg.wait_for_selector(".keybox input")
            msgs = []
            for n in range(9):
                await pg.fill(".keybox input", f"bad{n}")
                # mark this form; the page draws a new one (with its answer) once the server has replied
                await pg.evaluate("() => { document.querySelector('.keybox').dataset.old = '1'; }")
                await pg.click(".keybox button[type=submit]")
                await wait_until(pg, "() => { const f = document.querySelector('.keybox'); return f && !f.dataset.old && !!f.querySelector('.keybox-msg'); }")
                msgs.append((await pg.inner_text(".keybox-msg")).strip())
            await ctx3.close()

            # 10. a whole link, or the terminal's line, in the key box; a link without a key is not sent to the server
            for name, text in (("a link", f"{base}/present?key={KEY}"),
                               ("a link with q= and another address", f"https://vote.example.com/present?q=q2&key={KEY}#x"),
                               ("the terminal's line", f"  Presenter Remote:  {base}/present?key={KEY}  "),
                               ("the terminal's lines", f"Audience: http://10.0.0.5:8000/\nPresenter: {base}/present?key={KEY}\nPresenter Remote QR: {base}/present/qr?key={KEY}\n"),
                               ("a link without http://", f"localhost:8000/present?key={KEY}")):
                ctx5 = await browser.new_context(viewport={"width": 1280, "height": 720})
                pg5 = await ctx5.new_page()
                await pg5.goto(f"{base}/present")
                await pg5.wait_for_selector(".keybox input")
                if "\n" in text:  # lines: a real paste event
                    await pg5.evaluate("""(t) => { const i = document.querySelector('.keybox input'); i.focus(); const d = new DataTransfer(); d.setData('text/plain', t);
                  if (i.dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true}))) i.value = t; }""", text)
                else:
                    await pg5.fill(".keybox input", text)
                await pg5.press(".keybox input", "Enter")
                check(f"{name} pasted into the key box opens the screen", await screen_up(pg5))
                await ctx5.close()
            ctx6 = await browser.new_context(viewport={"width": 1280, "height": 720})
            pg6 = await ctx6.new_page()
            sent = []
            pg6.on("request", lambda r: sent.append(r.url) if "/api/presenter/" in r.url else None)
            await pg6.goto(f"{base}/present")
            await pg6.wait_for_selector(".keybox input")
            await pg6.fill(".keybox input", f"{base}/present")
            await pg6.press(".keybox input", "Enter")
            await pg6.wait_for_selector(".keybox-msg")
            said = await pg6.inner_text(".keybox-msg")
            check("a link without a key says so and is not counted as a try", "This link has no key" in said and not sent, [said, sent])
            await ctx6.close()

            # 11. a refused key given by the page around the frame is reported to it, without the key
            ctx7 = await browser.new_context(viewport={"width": 1300, "height": 760})
            pg7 = await ctx7.new_page()
            (site / "refused.html").write_text(f"""<!doctype html><title>R</title>
<script>window.got = []; addEventListener("message", (e) => got.push(e.data));</script>
<iframe id="f1" src="{base}/present?key=old-key&q=q1" style="width:1280px;height:720px;border:0"></iframe>""")
            await pg7.goto(f"http://127.0.0.1:{site_port}/refused.html")
            ok = await wait_until(pg7, "() => window.got.length > 0")
            f7 = await (await pg7.query_selector("#f1")).content_frame()
            await f7.wait_for_selector(".keybox-msg")
            await f7.fill(".keybox input", "typed-wrong")
            await f7.evaluate("() => { document.querySelector('.keybox').dataset.old = '1'; }")
            await f7.press(".keybox input", "Enter")
            await wait_until(f7, "() => { const f = document.querySelector('.keybox'); return f && !f.dataset.old && !!f.querySelector('.keybox-msg'); }")
            got = await pg7.evaluate("() => window.got")
            check("a refused key is reported once, without the key; a typed one is not",
                  ok and got == [{"type": "simple-ars:key-refused"}], got)
            await ctx7.close()
            check("8 wrong keys each say \"That key is not right.\"", all("That key is not right." in m for m in msgs[:8]), msgs[:8])
            check("the 9th says \"Too many wrong keys. Try again in a minute.\"",
                  "Too many wrong keys. Try again in a minute." in msgs[8], msgs[8])
    except Exception as e:  # a step that could not even run is a failure too
        check("check ran to the end", False, repr(e))
    finally:
        if not all(results) and page is not None:
            try:
                path = shot_dir / "embed_check_failure.png"
                await page.screenshot(path=str(path), full_page=True)
                print(f"screenshot: {path}")
            except Exception:
                pass
        web.terminate()
        stop_server(proc)
    ok = bool(results) and all(results)
    print("ALL STEPS OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
