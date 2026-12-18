"""Browser check of the answer list (`word_cloud: false`) on the presenter screen.

Builds its own question file in a temporary folder (a text question with `time_limit: [0, 0]`,
`word_cloud: false` and `multiple: true`, a text question with `time_limit: [3, 0]`, then a choice question), starts simple-ars on a free port
(--no-tunnel --no-update-check, --ai none, no browser) and checks with Playwright on a 1280x720
presenter page: the title page's Next says "Next: answering opens"; Next opens voting at once with no countdown
and no "Speed round"; 30 answers sent through the API show as 30 rows, newest first, in a list that scrolls;
after scrolling down, a new answer leaves the row at the top of the box where it was; a tap on a row hides it
(it moves under "Hidden") and a tap there brings it back; a real phone page sends three answers and says
"Sent 3"; after Stop the list is still there and there is no [Show answers] button. Then a pass with a phone
held sideways (decisions.md Q48): side button columns, the list fills its box, scrolls, and a tap hides a row.
Last, Next onto the `[3, 0]` question says Quick-fire, shows the reading countdown, then opens voting with no
countdown and no "Speed round".
Screenshots go to $TMPDIR/answer_list_*.png.

    uv run --with playwright python tools/answer_list_check.py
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
QUESTIONS = """title: Answer list check
code: "4321"
language: en
questions:
  - id: qa
    type: text
    title: Any questions?
    time_limit: [0, 0]
    word_cloud: false
    multiple: true
  - id: qr
    type: text
    title: Read first, then answer as long as you like
    time_limit: [3, 0]
  - id: q2
    type: choice
    title: Last question
    options: ["Red", "Blue"]
"""
DEVICES = 10  # the per-device limit is 10 sends a minute: 30 answers come from 10 devices, 3 each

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


ROWS = "() => [...document.querySelectorAll('#stage .anslist > .ans')].map((r) => r.textContent)"
HIDDEN_ROWS = "() => [...document.querySelectorAll('#stage .anslist details .ans')].map((r) => r.textContent)"
LIST = """() => { const l = document.querySelector('#stage .anslist'); if (!l) return null;
  return {top: l.scrollTop, sh: l.scrollHeight, ch: l.clientHeight}; }"""
# The first row whose bottom is below the list's top edge, and its distance from that edge.
TOP_ROW = """() => { const l = document.querySelector('#stage .anslist');
  const r = [...l.querySelectorAll(':scope > .ans')].find((x) => x.offsetTop + x.offsetHeight > l.scrollTop);
  return r ? {id: r.dataset.id, gap: r.offsetTop - l.scrollTop, text: r.textContent} : null; }"""


def rows_are(n: int) -> str:
    return f"() => document.querySelectorAll('#stage .anslist > .ans').length === {n}"


async def main() -> int:
    folder = Path(tempfile.mkdtemp())
    qpath = folder / "list.yaml"
    qpath.write_text(QUESTIONS, encoding="utf-8")
    port = free_port()
    proc, ready = start_server(qpath, port, folder / "runs")
    base = f"http://127.0.0.1:{port}"
    key = ready["presenter_url"].split("key=", 1)[1]
    shots: list[Path] = []
    sent = 0

    async def send(api: httpx.AsyncClient, n: int) -> None:
        nonlocal sent
        st = (await api.get("/api/presenter/state")).json()
        token, sid = st["question"]["token"], st["session"]["id"]
        for _ in range(n):
            sent += 1
            api.cookies.clear()  # the device cookie from the last send would win over the header
            r = await api.post(f"/api/q/{token}/vote", headers={"X-ARS-Device": f"dev-{sent % DEVICES:02d}-check-device"},
                               json={"session_id": sid, "text": f"Answer {sent}", "send_id": f"s{sent}"})
            assert r.status_code == 200, (r.status_code, r.text)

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

            # Title page: the Next button says what will happen, and it is not called quick-fire or a speed round.
            await wait_until(pres, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
            label = await pres.locator("#stage .foot .btn").last.text_content() or ""
            check("title page Next says 'Next: answering opens ▶'", "Next: answering opens ▶" in label, label)

            await press("Next")
            ok = await wait_until(pres, "() => !!document.querySelector('#stage .anslist')")
            check("Next opens voting at once and shows the answer list", ok)
            st = (await api.get("/api/presenter/state")).json()
            check("server: voting, no time left", st["session"]["state"] == "voting" and st["question"]["time_left_ms"] is None,
                  st["session"]["state"])
            eb = await pres.evaluate("() => document.querySelector('#stage .eyebrow').textContent")
            check("question line says Voting, not Speed round", "Voting" in eb and "Speed" not in eb, eb)
            await asyncio.sleep(1.2)
            no_timer = await pres.evaluate("() => !document.querySelector('#stage .timebox, #stage .countdown')")
            check("no countdown or time line", no_timer)
            check("no word cloud canvas, side list or [Show answers]",
                  await pres.evaluate("() => !document.querySelector('#stage canvas.cloud, #stage .side, #stage .count-row .btn')"))

            # 30 answers through the API: 30 rows, newest first, in a list that scrolls.
            await send(api, 30)
            ok = await wait_until(pres, rows_are(30), 6000)
            rows = await pres.evaluate(ROWS)
            check("list shows 30 rows", ok, len(rows))
            check("newest first", rows[:3] == ["Answer 30", "Answer 29", "Answer 28"] and rows[-1] == "Answer 1", rows[:3] + rows[-1:])
            label = await pres.evaluate("() => (document.querySelector('#stage .count .l') || {}).textContent")
            check("count line gives answers and people", label == f"answers · {DEVICES} people", label)
            info = await pres.evaluate(LIST)
            check("list is taller than its box (scrolls)", info["sh"] > info["ch"] + 50, info)
            shots.append(SHOTS / "answer_list_top.png")
            await pres.screenshot(path=str(shots[-1]))

            box = await pres.locator("#stage .anslist").bounding_box()
            assert box is not None
            await pres.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            await pres.mouse.wheel(0, 400)
            ok = await wait_until(pres, "() => document.querySelector('#stage .anslist').scrollTop > 100")
            check("mouse wheel scrolls the list", ok, (await pres.evaluate(LIST))["top"])
            await asyncio.sleep(0.3)
            before = await pres.evaluate(TOP_ROW)

            await send(api, 1)
            ok = await wait_until(pres, rows_are(31), 6000)
            after = await pres.evaluate(TOP_ROW)
            check("a new answer arrives (31 rows, on top)", ok and (await pres.evaluate(ROWS))[0] == "Answer 31")
            check("the row at the top of the box stays where it was", before and after and before["id"] == after["id"]
                  and abs(before["gap"] - after["gap"]) <= 2, (before, after))
            shots.append(SHOTS / "answer_list_scrolled.png")
            await pres.screenshot(path=str(shots[-1]))

            # A tap hides a row; under "Hidden" a tap brings it back.
            await pres.evaluate("() => { document.querySelector('#stage .anslist').scrollTop = 0; }")
            await pres.locator("#stage .anslist > .ans", has_text="Answer 31").click()
            ok = await wait_until(pres, rows_are(30), 6000)
            hidden = await pres.evaluate(HIDDEN_ROWS)
            check("tap hides a row (moves under Hidden)", ok and hidden == ["Answer 31"], hidden)
            summary = await pres.evaluate("() => (document.querySelector('#stage .anslist details summary') || {}).textContent")
            check("Hidden summary counts it", summary == "Hidden (1)", summary)
            st = (await api.get("/api/presenter/state")).json()
            check("server: a31 hidden", st["session"].get("hidden_answers") == ["a31"], st["session"].get("hidden_answers"))
            await pres.locator("#stage .anslist details summary").click()
            await pres.locator("#stage .anslist details .ans", has_text="Answer 31").click()
            ok = await wait_until(pres, rows_are(31), 6000)
            check("tap under Hidden brings it back", ok and (await pres.evaluate(ROWS))[0] == "Answer 31")

            # A real phone page sends three answers and says how many it has sent.
            ok = await wait_until(phone, "() => !!document.querySelector('textarea')", 8000)
            check("phone shows the answer box", ok)
            for i in range(1, 4):
                await phone.fill("textarea", f"Phone answer {i}")
                await phone.locator("button", has_text="Send").click()
                ok = await wait_until(phone, f"() => document.body.innerText.includes('Sent {i}')", 6000)
                check(f"phone says 'Sent {i}'", ok, (await phone.evaluate("() => document.body.innerText"))[:160])
            check("phone box is empty after a send", await phone.evaluate("() => document.querySelector('textarea').value === ''"))
            check("phone says 'Sent 3. You can send another.'",
                  "Sent 3. You can send another." in await phone.evaluate("() => document.body.innerText"))
            check("phone never shows sent texts back", "Phone answer" not in await phone.evaluate("() => document.body.innerText"))
            ok = await wait_until(pres, rows_are(34), 6000)
            check("presenter list shows the phone's answers on top", ok and (await pres.evaluate(ROWS))[:3]
                  == ["Phone answer 3", "Phone answer 2", "Phone answer 1"], (await pres.evaluate(ROWS))[:3])
            shots.append(SHOTS / "answer_list_phone.png")
            await phone.screenshot(path=str(shots[-1]))

            # Stop: the list stays, still no [Show answers] and no time line.
            await press("Stop Vote")
            ok = await wait_until(pres, "() => (document.querySelector('#stage .eyebrow')||{}).textContent?.includes('Voting closed')")
            check("Stop: voting closed", ok)
            ok = await wait_until(pres, rows_are(34), 6000)
            check("Stop: the list is still there with 34 rows", ok)
            check("Stop: no [Show answers], no time line",
                  await pres.evaluate("() => !document.querySelector('#stage .count-row .btn, #stage .timebox')"))
            shots.append(SHOTS / "answer_list_stopped.png")
            await pres.screenshot(path=str(shots[-1]))

            # Presenter on a phone held sideways (decisions.md Q48).
            side = await (await browser.new_context(viewport={"width": 844, "height": 390}, is_mobile=True,
                                                    has_touch=True)).new_page()
            await side.goto(f"{base}/present?key={key}")
            ok = await wait_until(side, rows_are(34), 8000)
            check("sideways phone: list shows 34 rows", ok)
            mode = await side.evaluate("() => document.body.dataset.phone")
            check("sideways phone: side button columns", mode == "side" and await side.locator(".phone-col .btn").count() >= 2, mode)
            geo = await side.evaluate("""() => { const l = document.querySelector('#stage .anslist').getBoundingClientRect(),
              s = document.getElementById('stage').getBoundingClientRect();
              return [l.left >= s.left - 1 && l.right <= s.right + 1 && l.top >= s.top - 1 && l.bottom <= s.bottom + 1, l.height]; }""")
            check("sideways phone: list inside the stage", geo[0] and geo[1] > 60, geo)
            await side.evaluate("() => { document.querySelector('#stage .anslist').scrollTop = 300; }")
            check("sideways phone: list scrolls", (await side.evaluate(LIST))["top"] > 0)
            await side.evaluate("() => { document.querySelector('#stage .anslist').scrollTop = 0; }")
            await side.locator("#stage .anslist > .ans", has_text="Answer 1").last.tap()
            ok = await wait_until(side, rows_are(33), 6000)
            check("sideways phone: a tap hides a row", ok)
            shots.append(SHOTS / "answer_list_sideways.png")
            await side.screenshot(path=str(shots[-1]))
            await side.close()
            await pres.bring_to_front()
            await asyncio.sleep(1.0)  # the page's clock lagged while the other page was in front: let its button guard pass

            # `time_limit: [3, 0]`: the reading countdown as quick-fire, then voting with no countdown.
            label = await pres.locator("#stage .foot .btn", has_text="Next").first.text_content() or ""
            check("Next onto [3, 0] says Quick-fire", "Quick-fire" in label, label)
            await press("Next")
            await asyncio.sleep(0.5)
            st = (await api.get("/api/presenter/state")).json()
            check("[3, 0]: Next moves on and starts reading", st["current_index"] == 1 and st["session"]["state"] == "reading",
                  (st["current_index"], st["session"]["state"]))
            ok = await wait_until(pres, "() => !!document.querySelector('#stage .timebox.reading .countdown')", 6000)
            check("[3, 0]: reading countdown shown", ok)
            ok = await wait_until(pres, "() => (document.querySelector('#stage .eyebrow')||{}).textContent?.endsWith('Voting')", 8000)
            check("[3, 0]: voting opens by itself", ok)
            await asyncio.sleep(1.2)
            info = await pres.evaluate("""() => [!document.querySelector('#stage .timebox, #stage .countdown'),
              document.querySelector('#stage .eyebrow').textContent]""")
            check("[3, 0]: no countdown while voting, not a speed round", info[0] and "Speed" not in info[1], info)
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
