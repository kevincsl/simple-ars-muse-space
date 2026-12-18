"""Browser check of simple-ars embedded in another site's page (simple-ars-embed spec, sections 2-4 and 6).

Starts simple-ars on a free port with --presenter-key 2468 (--no-tunnel --ai none) and serves a page from ANOTHER
port with two iframes, /present?q=<q1> and /present?q=<q2>. Checks: the key box, the key shared by both frames
through sessionStorage, Start Vote inside a frame, a reload that keeps the vote, a reload of the other frame that
moves the run (and stops the vote), keys inside the frame, and the pause after 8 wrong keys.

    uv run --with playwright python tools/embed_check.py
"""
import asyncio
import json
import os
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
KEY = "2468"
QUESTIONS = """title: Embed check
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
"""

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
    port, site_port = free_port(), free_port()
    proc, _ = start_server(qpath, port, folder / "runs")
    base = f"http://127.0.0.1:{port}"
    # The other site: a different port is a different origin, as a real slide site would be.
    site = folder / "site"
    site.mkdir()
    (site / "index.html").write_text(f"""<!doctype html><title>Slides</title>
<iframe id="f1" src="{base}/present?q=q1" style="width:1280px;height:720px;border:0"></iframe>
<iframe id="f2" src="{base}/present?q=q2" style="width:1280px;height:720px;border:0"></iframe>""")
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

            await page.goto(f"http://127.0.0.1:{site_port}/index.html")
            f1, f2 = await fr(1), await fr(2)

            # 1. no key yet: the key box in frame 1
            ok = await wait_until(f1, "() => !!document.querySelector('.keybox input[type=password]')")
            check("frame 1 shows the key box", ok)
            await f1.fill(".keybox input", KEY)
            await f1.click(".keybox button[type=submit]")
            ok = await wait_until(f1, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            check("the key opens the presenter screen in frame 1", ok)

            # 2. frame 2 needs no key (sessionStorage shared by same-origin frames under one top page)
            await reload_frame(2, "q2")
            f2 = await fr(2)
            shared = await wait_until(f2, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            box2 = await f2.evaluate("() => !!document.querySelector('.keybox')")
            check("frame 2 needs no key again (sessionStorage shared across the frames)", shared and not box2,
                  "FINDING: not shared" if not shared else "")
            if not shared:
                # carry on: type the key there too, so the later steps can run
                await f2.fill(".keybox input", KEY)
                await f2.click(".keybox button[type=submit]")
                await wait_until(f2, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            cur = await state()
            check("frame 2's slide moved the run to question 2", cur["i"] == 1, cur)

            # 3. frame 1 again: back to question 1, start the vote inside the frame
            await reload_frame(1, "q1")
            f1 = await fr(1)
            await wait_until(f1, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            cur = await wait_state(i=0)
            check("reloading frame 1 (q=q1) moves the run back to question 1", cur["i"] == 0 and cur["st"] == "idle", cur)
            await f1.locator("#stage .foot .btn.primary").first.click()
            cur = await wait_state(st="voting")
            check("Start Vote clicked inside the frame starts the vote", cur["st"] == "voting" and cur["i"] == 0, cur)
            voting_sid = cur["sid"]

            # 4. reload frame 1: still voting, same session
            await reload_frame(1, "q1")
            f1 = await fr(1)
            await wait_until(f1, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            await asyncio.sleep(1.5)
            cur = await state()
            check("reloading frame 1 keeps the vote running", cur["st"] == "voting" and cur["sid"] == voting_sid, cur)

            # 5. reload frame 2: the run moves to question 2, question 1's vote is stopped by the presenter
            await reload_frame(2, "q2")
            cur = await wait_state(i=1)
            check("reloading frame 2 moves the run to question 2", cur["i"] == 1, cur)
            events = []
            for rd in (folder / "runs").glob("*/events.jsonl"):
                events += [json.loads(l) for l in rd.read_text(encoding="utf-8").splitlines() if l.strip()]
            stops = [e for e in events if e.get("type") == "voting_stopped"
                     and e.get("session_id", e.get("session")) == voting_sid]
            check("question 1's vote was stopped by the presenter first",
                  any(e.get("by") == "presenter" for e in stops), stops or [e.get("type") for e in events][-8:])

            # 6. a key inside the frame (after clicking it)
            f2 = await fr(2)
            await wait_until(f2, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            await page.click("#f2")
            await asyncio.sleep(0.5)
            await page.keyboard.press("ArrowRight")
            cur = await wait_state(i=2)
            check("ArrowRight inside the frame goes to the next question", cur["i"] == 2, cur)

            # 7. a fresh context: 8 wrong keys, then the pause (the slide page is closed; it has done its part).
            await page.close()
            ctx2 = await browser.new_context(viewport={"width": 1280, "height": 720})
            pg = await ctx2.new_page()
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
