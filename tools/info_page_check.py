"""Browser check of info pages (`type: page`) on the presenter screen and the phones.

Builds its own question file in a temporary folder (choice, text page with two bullets, picture page with a
6000x4000 JPEG, choice), starts simple-ars on a free port (--no-tunnel --no-update-check, no AI,
no browser) and checks with Playwright on a 1280x720 presenter page: "Question n of m" counts only questions,
the text page shows both bullets and no question line, the picture page shows the picture as is (6000 px wide)
fitted inside the stage with no scroll bars, the overlay is visible at once and gone about 0.6 s later (it stays while the mouse rests on a button), a click on
the hidden Next button only brings the overlay back and a second click moves on, and a phone page opened at
the same time shows the waiting card on both info pages. Screenshots go to $TMPDIR/info_page_*.png.

    uv run --with playwright python tools/info_page_check.py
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
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
QUESTIONS = """title: Info page check
code: "4321"
language: en
questions:
  - id: q1
    type: choice
    title: First question
    options: ["Yes", "No"]
  - id: break
    type: page
    title: Break until 10:30
    subtitle: Stretch your legs
    text: |
      - Coffee is in room 204
      - Restrooms are down the hall
  - id: diagram
    type: page
    title: The big diagram
    image: figs/big.jpg
  - id: q2
    type: choice
    title: Last question
    options: ["Red", "Blue"]
"""
WAITING = "Waiting for the presenter"
# The phone has moved onto the info page (its title line is hidden there) and shows only the waiting card.
PHONE_ON_PAGE = f"""() => {{ const t = document.getElementById('title');
  return !!t && t.hidden && document.body.innerText.includes({WAITING!r})
    && !document.body.innerText.includes('First question'); }}"""

results: list[bool] = []


def check(name: str, ok, extra: object = "") -> None:
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def make_files(folder: Path) -> Path:
    figs = folder / "figs"
    figs.mkdir()
    img = Image.new("RGB", (6000, 4000), (40, 90, 160))
    d = ImageDraw.Draw(img)
    d.rectangle((300, 300, 5700, 3700), outline=(250, 250, 250), width=60)
    d.ellipse((2000, 1000, 4000, 3000), fill=(230, 160, 60))
    img.save(figs / "big.jpg", "JPEG", quality=85)
    qpath = folder / "info.yaml"
    qpath.write_text(QUESTIONS, encoding="utf-8")
    return qpath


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


async def state(api: httpx.AsyncClient) -> dict:
    return (await api.get("/api/presenter/state")).json()


async def wait_until(page, js, timeout=5000) -> bool:
    try:
        await page.wait_for_function(js, timeout=timeout)
        return True
    except Exception:
        return False


async def eyebrow(page) -> str:
    return await page.evaluate("() => { const e = document.querySelector('#stage .eyebrow'); return e ? e.textContent : null; }")


async def phone_text(phone) -> str:
    return await phone.evaluate("() => document.body.innerText")


async def main() -> int:
    folder = Path(tempfile.mkdtemp())
    qpath = make_files(folder)
    port = free_port()
    proc, ready = start_server(qpath, port, folder / "runs")
    base = f"http://127.0.0.1:{port}"
    key = ready["presenter_url"].split("key=", 1)[1]
    shots: list[Path] = []
    try:
        async with httpx.AsyncClient(base_url=base, headers={"X-ARS-Key": key}) as api, async_playwright() as p:
            browser = await p.chromium.launch()
            pres = await (await browser.new_context(viewport={"width": 1280, "height": 720})).new_page()
            await pres.goto(f"{base}/present?key={key}")
            phone_ctx = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            phone = await phone_ctx.new_page()
            await phone.goto(f"{base}/join?code=4321")

            async def press(label: str) -> None:
                await pres.locator("#stage .foot .btn", has_text=label).first.click()

            # Title page -> question 1
            await wait_until(pres, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            await press("Next")
            ok = await wait_until(pres, "() => (document.querySelector('#stage .eyebrow')||{}).textContent?.includes('Question 1 of 2')")
            check("question 1 reads 'Question 1 of 2'", ok, await eyebrow(pres))

            # Text page
            await press("Next")
            ok = await wait_until(pres, "() => document.querySelectorAll('#stage .pt-line.bullet').length === 2")
            check("text page shows two bullet lines", ok)
            texts = await pres.evaluate("() => [...document.querySelectorAll('#stage .pt-line')].map((n) => n.textContent)")
            check("bullet texts", texts == ["Coffee is in room 204", "Restrooms are down the hall"], texts)
            check("text page has no eyebrow", await eyebrow(pres) is None, await eyebrow(pres))
            btns = await pres.evaluate("() => [...document.querySelectorAll('#stage .foot .btn')].map((b) => b.textContent)")
            check("text page footer: Previous and Next only", len(btns) == 2 and "Previous" in btns[0] and "Next" in btns[1], btns)
            dot = await pres.evaluate("""() => { const n = document.querySelector('#stage .pt-line.bullet');
              return getComputedStyle(n, '::before').backgroundColor; }""")
            check("bullet dot in the accent colour", dot == "rgb(44, 94, 168)", dot)
            check("text page keeps the QR code", await pres.locator("#stage .qrbox img").count() == 1)
            ok = await wait_until(phone, PHONE_ON_PAGE, 6000)
            check("phone shows the waiting card on the text page", ok, (await phone_text(phone))[:120])
            shots.append(SHOTS / "info_page_text.png")
            await pres.screenshot(path=str(shots[-1]))
            shots.append(SHOTS / "info_page_phone_text.png")
            await phone.screenshot(path=str(shots[-1]))

            # Picture page
            await press("Next")
            ok = await wait_until(pres, "() => { const i = document.querySelector('#stage img.page-pic'); return i && i.complete && i.naturalWidth > 0; }", 15000)
            check("picture page picture loaded", ok)
            t0 = time.monotonic()
            info = await pres.evaluate("""() => {
              const i = document.querySelector('#stage img.page-pic'), s = document.getElementById('stage');
              const r = i.getBoundingClientRect(), sr = s.getBoundingClientRect(), ov = document.querySelector('.overlay-fade');
              return {nw: i.naturalWidth, nh: i.naturalHeight, fit: getComputedStyle(i).objectFit,
                r: [r.left, r.top, r.right, r.bottom], s: [sr.left, sr.top, sr.right, sr.bottom],
                scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight, innerWidth, innerHeight],
                op: getComputedStyle(ov).opacity, eyebrow: !!document.querySelector('#stage .eyebrow'),
                clean: !ov.querySelector('.qrbox, .chip, .credit, img, .logo-corner, .head, .joinline'),
                btns: [...ov.querySelectorAll('.btn')].map((b) => b.textContent.trim()),
                items: !!ov.querySelector('.status-items'),
                pill: (() => { const it = ov.querySelector('.status-items').getBoundingClientRect(),
                  bs = ov.querySelectorAll('.foot .btn'), prev = bs[0].getBoundingClientRect(), next = bs[bs.length - 1].getBoundingClientRect(),
                  c = ov.querySelector('.status-counter'), cr = c ? c.getBoundingClientRect() : null;
                  return [it.width / sr.width, Math.abs(it.left - prev.left), cr ? cr.width / sr.width : null,
                          cr ? Math.abs(cr.right - next.right) : null]; })()}; }""")
            check("picture natural width is 6000 (not shrunk)", info["nw"] == 6000, info["nw"])
            check("picture uses object-fit: contain", info["fit"] == "contain", info["fit"])
            r, s = info["r"], info["s"]
            check("picture inside the stage", r[0] >= s[0] - 0.5 and r[1] >= s[1] - 0.5 and r[2] <= s[2] + 0.5 and r[3] <= s[3] + 0.5, (r, s))
            sc = info["scroll"]
            check("no scroll bars", sc[0] <= sc[2] and sc[1] <= sc[3], sc)
            check("overlay visible at once", float(info["op"]) == 1.0, info["op"])
            check("overlay has no QR code, code chip, credit line or logo", info["clean"])
            p = info["pill"]
            check("tunnel status is a small box under Previous", p[0] < 0.5 and p[1] < 2, p)
            if p[2] is not None:  # the counter shows only when the file has phone pictures
                check("preload counter is a small box under Next", p[2] < 0.2 and p[3] < 2, p)
            check("overlay has Previous, Next and the status items",
                  any("Previous" in b for b in info["btns"]) and any("Next" in b for b in info["btns"]) and info["items"], info["btns"])
            check("picture page has no eyebrow", not info["eyebrow"])
            ok = await wait_until(phone, PHONE_ON_PAGE, 6000)
            check("phone shows the waiting card on the picture page", ok, (await phone_text(phone))[:120])
            phone_imgs = await phone.evaluate("() => [...document.images].map((i) => i.src).filter((u) => u.includes('page-pic'))")
            check("phone has no info-page picture", phone_imgs == [], phone_imgs)

            next_box = await pres.locator("#stage .foot .btn", has_text="Next").first.bounding_box()
            OP = "() => getComputedStyle(document.querySelector('.overlay-fade')).opacity"
            await asyncio.sleep(max(0, 0.7 - (time.monotonic() - t0)))
            op = await pres.evaluate(OP)
            check("overlay hidden about 0.6 s after arrival", float(op) == 0.0, op)
            shots.append(SHOTS / "info_page_picture_hidden.png")
            await pres.screenshot(path=str(shots[-1]))
            cx, cy = next_box["x"] + next_box["width"] / 2, next_box["y"] + next_box["height"] / 2
            await pres.mouse.move(cx, cy)
            await asyncio.sleep(0.5)
            shots.append(SHOTS / "info_page_picture_overlay.png")
            await pres.screenshot(path=str(shots[-1]))
            await asyncio.sleep(1.0)
            check("mouse resting on Next: overlay still visible after 1.5 s", float(await pres.evaluate(OP)) == 1.0)
            await pres.mouse.move(640, 300)
            await asyncio.sleep(0.8)
            check("mouse moved off the buttons: overlay hides", float(await pres.evaluate(OP)) == 0.0)
            mid = await pres.evaluate("""() => { const f = document.querySelector('.overlay-fade .foot').getBoundingClientRect();
              return [(f.left + f.right) / 2, (f.top + f.bottom) / 2]; }""")
            await pres.mouse.move(mid[0], mid[1])
            await asyncio.sleep(0.2)
            await pres.mouse.move(mid[0] + 1, mid[1])
            await asyncio.sleep(0.8)
            check("mouse resting in the empty middle of the footer: overlay hides", float(await pres.evaluate(OP)) == 0.0)

            # Server not responding: the overlay comes back and stays up; it fades again once polls succeed.
            await pres.route("**/api/presenter/state", lambda route: route.abort())
            ok = await wait_until(pres, "() => getComputedStyle(document.querySelector('.overlay-fade')).opacity === '1'"
                                  " && document.querySelector('.status').textContent.includes('Server not responding')", 9000)
            check("server not responding: overlay shown with the warning", ok)
            await asyncio.sleep(4.0)
            op = await pres.evaluate("() => getComputedStyle(document.querySelector('.overlay-fade')).opacity")
            check("server not responding: overlay still up 4 s later", float(op) == 1.0, op)
            await pres.unroute("**/api/presenter/state")
            ok = await wait_until(pres, "() => getComputedStyle(document.querySelector('.overlay-fade')).opacity === '0'", 9000)
            check("polls succeed again: overlay fades", ok)
            await asyncio.sleep(0.5)

            before = (await state(api))["current_index"]
            cx, cy = next_box["x"] + next_box["width"] / 2, next_box["y"] + next_box["height"] / 2
            await pres.mouse.click(cx, cy)
            await asyncio.sleep(1.2)
            after = (await state(api))["current_index"]
            op = await pres.evaluate("() => getComputedStyle(document.querySelector('.overlay-fade')).opacity")
            check("first click on the hidden Next does not move", after == before, (before, after))
            check("first click brings the overlay back", float(op) == 1.0, op)
            await pres.mouse.click(cx, cy)
            await asyncio.sleep(1.2)
            after2 = (await state(api))["current_index"]
            check("second click moves to the next item", after2 == before + 1, (before, after2))

            ok = await wait_until(pres, "() => (document.querySelector('#stage .eyebrow')||{}).textContent?.includes('Question 2 of 2')")
            check("last item reads 'Question 2 of 2'", ok, await eyebrow(pres))
            check("stage left the picture-page class", not await pres.evaluate("() => document.getElementById('stage').classList.contains('picture-page')"))
            shots.append(SHOTS / "info_page_q2.png")
            await pres.screenshot(path=str(shots[-1]))
            await browser.close()
    finally:
        stop_server(proc)
        shutil.rmtree(folder, ignore_errors=True)
    if all(results):
        print("OK")
        for s in shots:
            print(f"  {s}")
        return 0
    print(f"{results.count(False)} check(s) failed")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
