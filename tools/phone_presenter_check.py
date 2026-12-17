"""Browser check of the presenter page on a phone (issue #2, decisions.md Q48).

Builds its own named question file (choice, scoreboard, choice; `ai_moderation: false`, so no AI), runs the app on
127.0.0.1:8797 (no tunnel), and checks with Playwright: on a phone held sideways the footer buttons move into
touch-sized columns at the sides of the stage and still work (Start, Stop, Clear twice across a resize, Next,
Previous); held upright the page asks to turn the phone; desktop 1280x720 and a touch tablet held sideways look
as before. Screenshots go to $TMPDIR/phone_presenter_*.png.

    uv run --with playwright python tools/phone_presenter_check.py
"""
import asyncio
import os
import secrets
import shutil
import sys
import tempfile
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

PORT = 8797
BASE = f"http://127.0.0.1:{PORT}"
SHOTS = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
TEXT_QUESTIONS = """title: Phone presenter text check
code: "4321"
language: en
questions:
  - id: t1
    type: text
    title: One word for today
"""
QUESTIONS = """title: Phone presenter check
code: "4321"
language: en
audience: named
ai_moderation: false
questions:
  - id: q1
    type: choice
    title: First question
    options: ["Yes", "No"]
  - id: q2
    type: scoreboard
    title: Halftime
  - id: q3
    type: choice
    title: Last question
    options: ["Red", "Blue"]
"""

results: list[bool] = []
temp_dirs: list[Path] = []


def check(name: str, ok, extra: object = "") -> None:
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


async def serve(qpath: Path):
    qfile, _ = load_questions(str(qpath))
    run_dir = Path(tempfile.mkdtemp())
    temp_dirs.append(run_dir)
    engine = Engine(qfile, run_secret=secrets.token_bytes(32), presenter_key="k" * 20,
                    sink=RunStorage(run_dir / "run"), question_file=str(qpath))
    engine.public_url = BASE
    engine.tunnel_status = "ready"
    engine.start()
    server = uvicorn.Server(uvicorn.Config(create_app(engine), host="127.0.0.1", port=PORT, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    return engine, server, task


# Everything the checks need from the page, read in one go.
LAYOUT_JS = """() => {
  const txt = (b) => b.textContent.trim();
  const box = (n) => { const r = n.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom, h: r.height}; };
  const sl = document.getElementById("side-l"), sr = document.getElementById("side-r"), turn = document.getElementById("turn");
  const stage = document.getElementById("stage");
  const vis = (n) => !!n && n.getClientRects().length > 0 && getComputedStyle(n).display !== "none";
  return {
    phone: document.body.dataset.phone,
    left: sl ? [...sl.querySelectorAll(".btn")].map(txt) : null,
    right: sr ? [...sr.querySelectorAll(".btn")].map(txt) : null,
    phoneNodes: ["side-l", "side-r", "turn"].filter((id) => document.getElementById(id)).length,
    sideChildren: (sl ? sl.children.length : 0) + (sr ? sr.children.length : 0),
    sideBoxes: [...document.querySelectorAll(".phone-col .btn")].filter(vis).map(box),
    foot: [...document.querySelectorAll("#stage .foot .btn")].map(txt),
    turnVisible: vis(turn),
    turnText: turn ? turn.textContent : null,
    stageVisible: vis(stage),
    stageBox: stage ? box(stage) : null,
    stageText: stage ? stage.textContent : "",
    unzoomed: innerWidth === document.documentElement.clientWidth && (!window.visualViewport || visualViewport.scale === 1),
  };
}"""


async def layout(page):
    return await page.evaluate(LAYOUT_JS)


async def wait_until(page, js, timeout=5000):
    try:
        await page.wait_for_function(js, timeout=timeout)
        return True
    except Exception:
        return False


def has(labels, word):
    return sum(1 for t in labels or [] if word in t)


def outside(b, s):
    return b["r"] <= s["l"] + 0.5 or b["l"] >= s["r"] - 0.5 or b["b"] <= s["t"] + 0.5 or b["t"] >= s["b"] - 0.5


async def desktop_like(page, name):
    await wait_until(page, "() => document.querySelectorAll('#stage .foot .btn').length > 0")
    L = await layout(page)
    check(f"{name}: data-phone is empty", L["phone"] == "", L["phone"])
    check(f"{name}: no #side-l, #side-r or #turn in the page", L["phoneNodes"] == 0, L["phoneNodes"])
    check(f"{name}: no turn message", not L["turnVisible"])
    check(f"{name}: Next inside #stage .foot", has(L["foot"], "Next") == 1, L["foot"])
    check(f"{name}: page not zoomed out (layout viewport = screen)", L["unzoomed"])


async def main():
    tmp = Path(tempfile.mkdtemp())
    temp_dirs.append(tmp)
    qpath = tmp / "phone.yaml"
    qpath.write_text(QUESTIONS, encoding="utf-8")
    engine, server, task = await serve(qpath)
    url = f"{BASE}/present?key={engine.presenter_key}"
    client = httpx.AsyncClient(base_url=BASE)

    async def server_state():
        r = await client.get("/api/presenter/state", headers={"X-ARS-Key": engine.presenter_key})
        j = r.json()
        return j.get("current_index"), (j.get("session") or {}).get("state")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()

        # 1. touch emulation gives a coarse pointer
        tctx = await browser.new_context(viewport={"width": 844, "height": 390}, is_mobile=True, has_touch=True)
        tp = await tctx.new_page()
        await tp.goto(f"{BASE}/api/healthz")
        coarse = await tp.evaluate("matchMedia('(pointer: coarse)').matches")
        check("1 touch context matches (pointer: coarse)", coarse,
              "" if coarse else "the emulation, not the app, needs fixing")
        await tctx.close()

        # 2. desktop 1280x720, no touch
        dctx = await browser.new_context(viewport={"width": 1280, "height": 720})
        dp = await dctx.new_page()
        await dp.goto(url)
        await desktop_like(dp, "2 desktop 1280x720")
        await dp.screenshot(path=str(SHOTS / "phone_presenter_desktop.png"))
        await dctx.close()

        # 3. touch tablet held sideways
        tbctx = await browser.new_context(viewport={"width": 1180, "height": 820}, is_mobile=True, has_touch=True)
        tb = await tbctx.new_page()
        await tb.goto(url)
        await desktop_like(tb, "3 tablet 1180x820")
        await tbctx.close()

        # 4. phone sideways, title page
        pctx = await browser.new_context(viewport={"width": 844, "height": 390}, is_mobile=True, has_touch=True)
        p = await pctx.new_page()
        await p.goto(url)
        await wait_until(p, "() => document.querySelectorAll('.btn').length > 0")
        await p.wait_for_timeout(300)
        L = await layout(p)
        check("4 phone 844x390: data-phone is side", L["phone"] == "side", L["phone"])
        check("4 title page: left column empty", L["left"] == [], L["left"])
        check("4 title page: right column holds exactly Next", L["right"] is not None and len(L["right"]) == 1
              and has(L["right"], "Next") == 1, L["right"])
        check("4 side buttons at least 44 px tall", bool(L["sideBoxes"]) and all(b["h"] >= 44 for b in L["sideBoxes"]),
              [round(b["h"]) for b in L["sideBoxes"]])
        check("4 side buttons outside the stage", bool(L["sideBoxes"])
              and all(outside(b, L["stageBox"]) for b in L["sideBoxes"]), (L["sideBoxes"], L["stageBox"]))
        check("4 stage left edge >= 100", L["stageBox"]["l"] >= 99.5, round(L["stageBox"]["l"], 1))
        check("4 page not zoomed out (layout viewport = screen)", L["unzoomed"])
        await p.screenshot(path=str(SHOTS / "phone_presenter_side_title.png"))

        async def tap(col, word):
            await p.locator(f"#{col} .btn", has_text=word).first.click(timeout=3000)

        async def step(col, word, want):
            """Tap a side button, wait for the server state `want` (index, state) and the page to follow."""
            try:
                await tap(col, word)
            except Exception as e:
                check(f"tap {word} in #{col}", False, type(e).__name__)
                return False
            def hit(got):  # a state of None in `want` means any state (a scoreboard's session)
                return got[0] == want[0] and (want[1] is None or got[1] == want[1])
            for _ in range(50):
                if hit(await server_state()):
                    break
                await asyncio.sleep(0.1)
            await p.wait_for_timeout(800)  # page re-polls and rebuilds; past the 600 ms double-tap guard
            return hit(await server_state())

        # 5. q1: Start, Stop, Clear twice across a resize
        ok = await step("side-r", "Next", (0, "idle"))
        L = await layout(p)
        check("5 q1 idle: left has Previous", ok and L["left"] is not None and has(L["left"], "Previous") == 1, L["left"])
        check("5 q1 idle: right has Start Vote then Next", L["right"] is not None and len(L["right"]) == 2
              and "Start Vote" in L["right"][0] and "Next" in L["right"][1], L["right"])
        await p.screenshot(path=str(SHOTS / "phone_presenter_side_q1.png"))
        ok = await step("side-r", "Start Vote", (0, "voting"))
        L = await layout(p)
        check("5 q1 voting: right has exactly Stop Vote", ok and L["right"] is not None and len(L["right"]) == 1
              and "Stop Vote" in L["right"][0], L["right"])
        ok = await step("side-r", "Stop Vote", (0, "stopped"))
        L = await layout(p)
        check("5 q1 stopped: right has Clear Vote then Next", ok and L["right"] is not None and len(L["right"]) == 2
              and "Clear Vote" in L["right"][0] and "Next" in L["right"][1], L["right"])
        await p.screenshot(path=str(SHOTS / "phone_presenter_side_stopped.png"))
        try:
            await tap("side-r", "Clear Vote")
        except Exception as e:
            check("tap Clear Vote", False, type(e).__name__)
        L = await layout(p)
        check("5 first Clear tap arms it", has(L["right"], "Tap again to clear") == 1, L["right"])
        await p.set_viewport_size({"width": 915, "height": 412})
        await p.wait_for_timeout(200)
        L = await layout(p)
        check("5 915x412 is still side, Clear still armed", L["phone"] == "side"
              and has(L["right"], "Tap again to clear") == 1, (L["phone"], L["right"]))
        ok = await step("side-r", "Tap again to clear", (0, "idle"))
        check("5 second Clear tap clears (server state idle)", ok, await server_state())
        await p.set_viewport_size({"width": 844, "height": 390})
        await p.wait_for_timeout(200)

        # 6. scoreboard and last question
        ok = await step("side-r", "Next", (1, None))
        L = await layout(p)
        check("6 scoreboard: left Previous, right Next", ok and has(L["left"], "Previous") == 1
              and L["right"] is not None and len(L["right"]) == 1 and has(L["right"], "Next") == 1, (L["left"], L["right"]))
        ok = await step("side-r", "Next", (2, "idle"))
        L = await layout(p)
        check("6 last question: right has Start Vote and no Next", ok and has(L["right"], "Start Vote") == 1
              and has(L["right"], "Next") == 0, L["right"])
        ok = await step("side-l", "Previous", (1, None))
        check("6 Previous from the last question goes back", ok, await server_state())
        ok = await step("side-r", "Next", (2, "idle"))

        # 7. 16:9 phone
        await p.set_viewport_size({"width": 667, "height": 320})
        await p.wait_for_timeout(300)
        L = await layout(p)
        sb = L["stageBox"]
        check("7 667x320: side", L["phone"] == "side", L["phone"])
        check("7 667x320: stage between 100 and 567", sb["l"] >= 99.5 and sb["r"] <= 567.5, (round(sb["l"], 1), round(sb["r"], 1)))
        check("7 667x320: side buttons at least 44 px and outside the stage", bool(L["sideBoxes"])
              and all(b["h"] >= 44 and outside(b, sb) for b in L["sideBoxes"]))
        await p.screenshot(path=str(SHOTS / "phone_presenter_side_667.png"))

        # 8. phone upright, then turned
        u = await pctx.new_page()
        await u.set_viewport_size({"width": 390, "height": 844})
        await u.goto(url)
        await wait_until(u, "() => ((document.getElementById('turn') || {}).textContent || '').endsWith('Turn your device sideways to present')")
        L = await layout(u)
        check("8 upright 390x844: data-phone is upright", L["phone"] == "upright", L["phone"])
        check("8 upright: turn message shown", L["turnVisible"]
              and L["turnText"].endswith("Turn your device sideways to present"), L["turnText"])
        check("8 upright: stage hidden", not L["stageVisible"])
        await u.screenshot(path=str(SHOTS / "phone_presenter_upright.png"))
        await u.set_viewport_size({"width": 844, "height": 390})
        await u.wait_for_timeout(300)
        L = await layout(u)
        check("8 turned to 844x390: side, buttons at the sides, question shown", L["phone"] == "side"
              and has(L["right"], "Start Vote") == 1 and has(L["left"], "Previous") == 1 and not L["turnVisible"]
              and L["stageVisible"] and "Last question" in L["stageText"], (L["phone"], L["left"], L["right"]))
        await u.screenshot(path=str(SHOTS / "phone_presenter_turned.png"))
        await u.set_viewport_size({"width": 390, "height": 844})
        await u.wait_for_timeout(300)
        L = await layout(u)
        check("8 turned back upright: message again, page not zoomed out", L["phone"] == "upright"
              and L["turnVisible"] and L["unzoomed"], (L["phone"], L["unzoomed"]))

        # 8b. upright: the message also says where the presenter is
        async def pact(a):
            hd = {"X-ARS-Key": engine.presenter_key}
            j = (await client.get("/api/presenter/state", headers=hd)).json()
            sid = (j.get("session") or {}).get("id")
            r = await client.post("/api/presenter/action", json={"action": a, "session_id": sid}, headers=hd)
            r.raise_for_status()

        async def turn_has(words, timeout=6000):
            js = "() => { const t = (document.getElementById('turn') || {}).textContent || ''; return %s.every((w) => t.includes(w)); }" % repr(words).replace("'", '"')
            ok = await wait_until(u, js, timeout)
            return ok, (await layout(u))["turnText"]

        await u.set_viewport_size({"width": 390, "height": 844})
        ok, t = await turn_has(["Question 2 of 2", "Last question", "Turn your device sideways to present"])
        check("8b upright q3 idle: number, title and turn line", ok, t)
        await pact("start")
        ok, t = await turn_has(["Voting"])
        check("8b upright after Start: Voting", ok, t)
        await u.screenshot(path=str(SHOTS / "phone_presenter_upright_q.png"))
        await pact("stop")
        ok, t = await turn_has(["Voting closed"])
        check("8b upright after Stop: Voting closed", ok, t)
        await pact("prev")
        ok, t = await turn_has(["Scoreboard", "Halftime"])
        check("8b upright scoreboard: top line and title", ok, t)
        await pact("prev")
        await pact("prev")
        ok, t = await turn_has(["Phone presenter check", "Turn your device sideways to present"])
        check("8b upright title page: talk title and turn line", ok and "Question" not in (t or ""), t)
        for _ in range(3):
            await pact("next")  # back on q3: its stopped round comes back (only Clear Vote starts a new one)
        await wait_until(u, "() => document.getElementById('turn').textContent.includes('Last question')")
        await u.close()

        # 9. wrong key, upright. `/present?key=wrong` gets the server's own 403 page, so the page is opened with
        # the good key's cookie (set above) while the script holds a wrong key: the API answers 403 and the page
        # shows its "Wrong presenter key" message, as after a restart.
        w = await pctx.new_page()
        await w.add_init_script("sessionStorage.setItem('ars_presenter_key', 'wrong')")
        await w.set_viewport_size({"width": 390, "height": 844})
        await w.goto(f"{BASE}/present")
        await wait_until(w, "() => document.body.textContent.includes('Wrong presenter key')")
        L = await layout(w)
        fatal_vis = await w.get_by_text("Wrong presenter key").is_visible()
        check("9 wrong key upright: message visible", fatal_vis)
        check("9 wrong key upright: no turn message", not L["turnVisible"])
        await w.screenshot(path=str(SHOTS / "phone_presenter_wrong_key.png"))
        await w.close()

        # 10. same touch page at 1280x720: scale 1, back to today's page
        await p.set_viewport_size({"width": 1280, "height": 720})
        await p.wait_for_timeout(300)
        L = await layout(p)
        check("10 touch 1280x720: data-phone is empty", L["phone"] == "", L["phone"])
        check("10 touch 1280x720: buttons back in #stage .foot, side columns empty",
              has(L["foot"], "Clear Vote") == 1 and has(L["foot"], "Previous") == 1 and L["sideChildren"] == 0,
              (L["foot"], L["sideChildren"]))
        await pctx.close()
        server.should_exit = True
        await task

        # 11. text question: the cloud's side panel (class `side`) stays in its place on a phone and on a desktop
        tpath = tmp / "text.yaml"
        tpath.write_text(TEXT_QUESTIONS, encoding="utf-8")
        engine, server, task = await serve(tpath)

        async def act(a):
            sid = engine.session.id if engine.session else None
            r = await client.post("/api/presenter/action", json={"action": a, "session_id": sid},
                                  headers={"X-ARS-Key": engine.presenter_key})
            r.raise_for_status()

        tdctx = await browser.new_context(viewport={"width": 1280, "height": 720})
        td = await tdctx.new_page()
        tpctx = await browser.new_context(viewport={"width": 844, "height": 390}, is_mobile=True, has_touch=True)
        tph = await tpctx.new_page()
        await td.goto(f"{BASE}/present?key={engine.presenter_key}")
        await tph.goto(f"{BASE}/present?key={engine.presenter_key}")
        await act("next")
        panel_js = """() => {
          const s = document.querySelector('#stage .textres .side'), c = document.querySelector('#stage .textres .cloudbox');
          if (!s || !c) return null;
          const a = s.getBoundingClientRect(), b = c.getBoundingClientRect(), cs = getComputedStyle(s);
          return {pos: cs.position, width: cs.width, display: cs.display,
                  overlap: a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom};
        }"""
        for state in ("voting", "stopped"):
            await act("start" if state == "voting" else "stop")
            ready = "() => !!document.querySelector('#stage .textres .side')"
            await wait_until(tph, ready)
            await wait_until(td, ready)
            await tph.wait_for_timeout(1500)
            ph, dk = await tph.evaluate(panel_js), await td.evaluate(panel_js)
            check(f"11 text {state}, phone 844x390: themes panel static, not over the cloud",
                  bool(ph) and ph["pos"] == "static" and not ph["overlap"], ph)
            check(f"11 text {state}, desktop: themes panel as before (static, 240px, flex)",
                  bool(dk) and dk["pos"] == "static" and dk["width"] == "240px" and dk["display"] == "flex"
                  and not dk["overlap"], dk)
            await tph.screenshot(path=str(SHOTS / f"phone_presenter_text_{state}.png"))
        await tph.set_viewport_size({"width": 390, "height": 844})
        ok = await wait_until(tph, "() => (document.getElementById('turn') || {}).textContent.includes('One word for today')")
        check("11 text question upright: its title shows", ok, (await layout(tph))["turnText"])
        await browser.close()

    await client.aclose()
    server.should_exit = True
    await task
    for d in temp_dirs:
        shutil.rmtree(d, ignore_errors=True)
    print(f"\n{sum(results)}/{len(results)} passed")
    if not all(results):
        raise SystemExit(1)
    print("phone_presenter_check: OK")


asyncio.run(main())
