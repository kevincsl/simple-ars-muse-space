"""Take the website screenshots (site/img/<lang>/*.png) from the real app.

Runs the app in-process with a demo question file, a fake public URL, and real `claude -p`
grouping, then drives one presenter browser and one phone browser with Playwright while
simulated phones vote over HTTP.

    uv run --with playwright python tools/site/screens.py            # en and zh-TW
    uv run --with playwright python tools/site/screens.py zh-TW      # one language
    uv run --with playwright python tools/site/screens.py --party    # only the party screenshots
    uv run --with playwright python tools/site/screens.py --theme    # only the theme screenshots
    uv run --with playwright python tools/site/screens.py --math     # only the math screenshots
    uv run --with playwright python tools/site/screens.py --pictures # only the picture screenshots

Needs network for `claude -p` (run outside the Claude Code sandbox; `--theme`, `--math` and `--pictures` alone
need no AI)
and a Playwright Chromium (`uv run --with playwright playwright install chromium`).
"""

from __future__ import annotations

import asyncio
import secrets
import sys
import tempfile
from pathlib import Path

import httpx
import uvicorn
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from simple_ars.app import create_app  # noqa: E402
from simple_ars.grouping import ClaudeRunner, Grouper, check_available  # noqa: E402
from simple_ars.questions import load_questions  # noqa: E402
from simple_ars.state import Engine  # noqa: E402
from simple_ars.storage import RunStorage  # noqa: E402

PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
PUBLIC = "https://demo.trycloudflare.com"

CHOICE_VOTES = [0] * 17 + [1] * 12 + [2] * 6 + [3] * 2

TEXT_ANSWERS = {
    "en": [
        "Writing code", "coding", "Debugging", "debugging errors", "programar", "Writing emails", "emails",
        "escribir correos", "Translation", "translating documents", "traducción", "Summaries of long reports",
        "summarizing meetings", "resumir reuniones", "Brainstorming", "brainstorming ideas", "Research",
        "learning new topics", "aprender cosas nuevas", "Making slides", "data analysis", "Excel formulas",
        "writing tests", "code review",
    ],
    "zh-TW": [
        "寫程式", "寫code", "Coding", "除錯", "debugging", "寫 email", "回信", "emails", "翻譯",
        "Translation", "翻譯文件", "會議摘要", "整理會議紀錄", "summaries", "腦力激盪", "發想點子",
        "brainstorming", "查資料", "學新東西", "做簡報", "資料分析", "Excel 公式", "寫測試", "code review",
    ],
}
MY_ANSWER = {"en": "Drafting emails", "zh-TW": "幫我寫 email 草稿"}


def device() -> str:
    return secrets.token_urlsafe(16)


async def vote(client: httpx.AsyncClient, token: str, session_id: int, **body) -> None:
    r = await client.post(f"/api/q/{token}/vote", json={"session_id": session_id, **body},
                          headers={"X-ARS-Device": device()})
    client.cookies.clear()  # each simulated phone is a new device; the cookie would win over the header
    r.raise_for_status()
    await asyncio.sleep(0.03)  # stay under the per-IP rate limit


async def start_app(demo: str, ai: bool = True):
    """Start the real app in-process on PORT with a demo question file and real `claude -p` (if ai)."""
    path = str(Path(__file__).parent / demo)
    qfile, _ = load_questions(path)
    engine = Engine(qfile, run_secret=secrets.token_bytes(32), presenter_key=secrets.token_urlsafe(18),
                    sink=RunStorage(Path(tempfile.mkdtemp()) / "run"), question_file=path)
    engine.public_url = PUBLIC
    engine.tunnel_status = "ready"
    engine.start()
    app = create_app(engine)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    serve = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)

    grouper = group_task = None
    if ai:
        runner = ClaudeRunner()
        ok, why = await check_available(runner)
        if not ok:
            raise SystemExit(f"claude -p is not available: {why}")
        engine.ai_available = True
        grouper = Grouper(engine, app.state.lock, runner)
        group_task = asyncio.create_task(grouper.loop())
    client = httpx.AsyncClient(base_url=BASE)

    async def act(action: str) -> None:
        sid = engine.session.id if engine.session else None
        r = await client.post("/api/presenter/action", json={"action": action, "session_id": sid},
                              headers={"X-ARS-Key": engine.presenter_key})
        r.raise_for_status()
        await asyncio.sleep(1.8)  # presenter polls every 1s, phones every 2s

    async def stop() -> None:
        await client.aclose()
        if grouper:
            grouper.stop()
            group_task.cancel()
        server.should_exit = True
        await serve
        engine.shutdown()

    return engine, grouper, client, act, stop


async def run(lang: str) -> None:
    out = ROOT / "site" / "img" / lang
    out.mkdir(parents=True, exist_ok=True)
    engine, grouper, client, act, stop = await start_app(f"demo.{lang}.yaml")
    key = engine.presenter_key

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        pres = await browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        phone_ctx = await browser.new_context(viewport={"width": 390, "height": 680}, device_scale_factor=2,
                                              is_mobile=True, has_touch=True)
        phone = await phone_ctx.new_page()

        async def shot(page, name: str) -> None:
            await page.wait_for_timeout(600)
            await page.screenshot(path=str(out / f"{name}.png"))
            print(f"  {lang}/{name}.png")

        # A room that has started to join: the title page counts each phone from its second poll.
        for _ in range(23):
            device = (await client.get("/api/current")).json()["device"]
            await client.get("/api/current", headers={"X-ARS-Device": device})
            client.cookies.clear()
        await pres.goto(f"{BASE}/present?key={key}")
        await pres.wait_for_timeout(1500)
        await shot(pres, "presenter-title")

        await phone.goto(f"{BASE}/")
        await phone.wait_for_timeout(800)  # typing 4 digits submits the form, so show it empty
        await shot(phone, "phone-join")

        # Choice question
        await act("next")
        await shot(pres, "presenter-choice-idle")
        await act("start")
        choice = engine.current
        token = engine.token_for(choice.id)
        await phone.goto(f"{BASE}/q/{token}")
        await phone.wait_for_timeout(1500)
        await phone.locator("button.opt").first.click()
        await shot(phone, "phone-choice")
        await phone.locator("button.btn").click()
        await phone.wait_for_timeout(1500)
        await shot(phone, "phone-voted")
        for i in CHOICE_VOTES[1:]:
            await vote(client, token, engine.session.id, option=i)
        await pres.wait_for_timeout(2000)
        await shot(pres, "presenter-choice-voting")

        # Text question: the phone follows the presenter by itself
        await act("stop")
        await act("next")
        await act("start")
        text_q = engine.current
        token = engine.token_for(text_q.id)
        await phone.wait_for_timeout(3000)
        await phone.locator("textarea").fill(MY_ANSWER[lang])
        await shot(phone, "phone-text")
        await phone.locator("button.btn").click()
        for t in TEXT_ANSWERS[lang]:
            await vote(client, token, engine.session.id, text=t)
        await act("stop")
        for _ in range(180):  # final grouping pass after Stop
            await asyncio.sleep(0.5)
            if not engine.ai_busy and grouper.wanted() is None:
                break
        await pres.wait_for_timeout(2500)
        await shot(pres, "presenter-text-cloud")

        # Info page (type: page): the projector shows the text; phones keep the waiting card
        await act("next")
        await pres.wait_for_timeout(1000)
        await shot(pres, "presenter-page")

        # Select-all question: the phone ticks two options, then the presenter shows share of voters
        await act("next")
        await act("start")
        token = engine.token_for(engine.current.id)
        await phone.wait_for_timeout(3000)
        await phone.locator("button.opt").nth(0).click()
        await phone.locator("button.opt").nth(1).click()
        await shot(phone, "phone-select-all")
        await phone.locator("button.btn").click()
        for n, i in enumerate(CHOICE_VOTES[1:]):
            ticks = sorted({i, (i + 1 + n % 3) % 5} if n % 2 else {i})
            await vote(client, token, engine.session.id, options=ticks)
        await act("stop")
        await pres.wait_for_timeout(2000)
        await shot(pres, "presenter-select-all")

        await browser.close()

    await stop()


GUESTS = {
    "en": ["Grace", "Kevin", "Mei-Ling", "Tom", "Amy", "Daniel", "Sophie", "Ben's mom", "Jason", "Amy",
           "Uncle Joe", "Priya", "Wei", "Hannah"],
    "zh-TW": ["阿凱", "小美", "陳伯伯", "Grace", "怡君", "志明", "春嬌", "新郎的媽媽", "Jason", "小美",
              "阿嬤", "佩珊", "大雄", "Kevin"],
}
MY_NAME = {"en": "Lucy", "zh-TW": "小芳"}


async def run_party(lang: str) -> None:
    """Named mode: the phone's name box, the lobby wall, the fastest-guests podium and a scoreboard."""
    out = ROOT / "site" / "img" / lang
    out.mkdir(parents=True, exist_ok=True)
    engine, grouper, client, act, stop = await start_app(f"demo.party.{lang}.yaml")
    key = engine.presenter_key
    guests: list[str] = []
    for name in GUESTS[lang]:
        d = device()
        r = await client.post("/api/name", json={"name": name}, headers={"X-ARS-Device": d})
        client.cookies.clear()
        r.raise_for_status()
        guests.append(d)
        await asyncio.sleep(0.05)
    for _ in range(120):  # the AI name check, in one batch
        await asyncio.sleep(0.5)
        if not engine.players.pending():
            break

    async def answer(token: str, order: list[int], options: int) -> None:
        # Guests answer one after another, so the podium shows different times.
        for n, i in enumerate(order):
            r = await client.post(f"/api/q/{token}/vote", json={"session_id": engine.session.id,
                                  "option": (i * 7 + n) % options}, headers={"X-ARS-Device": guests[i]})
            client.cookies.clear()
            r.raise_for_status()
            await asyncio.sleep(0.25 + 0.15 * (n % 4))

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        pres = await browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        phone_ctx = await browser.new_context(viewport={"width": 390, "height": 680}, device_scale_factor=2,
                                              is_mobile=True, has_touch=True)
        phone = await phone_ctx.new_page()

        async def shot(page, name: str, wait: int = 600) -> None:
            await page.wait_for_timeout(wait)
            await page.screenshot(path=str(out / f"{name}.png"))
            print(f"  {lang}/{name}.png")

        await phone.goto(f"{BASE}/join?code={engine.join_code}")
        await phone.wait_for_timeout(1200)
        await phone.locator(".namebox input").fill(MY_NAME[lang])
        await shot(phone, "phone-party-name")
        await phone.locator(".namebox button").click()
        for _ in range(120):
            await asyncio.sleep(0.5)
            if not engine.players.pending():
                break

        await pres.goto(f"{BASE}/present?key={key}")
        await shot(pres, "presenter-party-lobby", 2500)

        await act("next")
        await act("start")
        # Lucy's own phone answers the first question correctly ("Through friends", option 3).
        await phone.locator(".opt").nth(2).click(timeout=20000)
        await phone.locator(".btn").click()
        await answer(engine.token_for(engine.current.id), [3, 7, 0, 11, 5, 9, 1, 12, 4, 13, 2, 8], 4)
        await act("stop")
        await shot(phone, "phone-party-result", 3000)  # the phone's next poll shows its own result
        await shot(pres, "presenter-party-fastest", 3500)  # the podium builds up from 5th to 1st

        await act("next")
        await act("start")
        await answer(engine.token_for(engine.current.id), [7, 3, 11, 0, 9, 5, 12, 1, 13, 6, 10], 3)
        await act("stop")
        await act("next")  # halftime scoreboard
        await shot(pres, "presenter-party-scoreboard", 4000)  # after the countdown to 1st place

        await browser.close()

    await stop()


async def run_theme(lang: str) -> None:
    """A question file with a theme: the presenter screen while voting and the phone's vote page."""
    out = ROOT / "site" / "img" / lang
    out.mkdir(parents=True, exist_ok=True)
    engine, _, client, act, stop = await start_app(f"demo.theme.{lang}.yaml", ai=False)
    key = engine.presenter_key

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        pres = await browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        phone_ctx = await browser.new_context(viewport={"width": 390, "height": 680}, device_scale_factor=2,
                                              is_mobile=True, has_touch=True)
        phone = await phone_ctx.new_page()

        async def shot(page, name: str) -> None:
            await page.wait_for_timeout(600)
            await page.screenshot(path=str(out / f"{name}.png"))
            print(f"  {lang}/{name}.png")

        await pres.goto(f"{BASE}/present?key={key}")
        await pres.wait_for_timeout(1500)
        await act("next")
        await act("start")
        token = engine.token_for(engine.current.id)
        await phone.goto(f"{BASE}/q/{token}")
        await phone.wait_for_timeout(1500)
        await phone.locator("button.opt").nth(1).click()
        await shot(phone, "theme-phone")
        for i in CHOICE_VOTES:
            await vote(client, token, engine.session.id, option=(i + 1) % 4)
        await pres.wait_for_timeout(2000)
        await shot(pres, "theme-present")

        await browser.close()

    await stop()


async def launch(pw):
    """Playwright's own Chromium, or the installed Google Chrome when that is missing."""
    try:
        return await pw.chromium.launch()
    except Exception:
        return await pw.chromium.launch(channel="chrome")


MATH_FILE = {"en": "../../questions/sample-math.yaml", "zh-TW": "../../questions/sample-math.zh-TW.yaml"}


async def run_math(lang: str) -> None:
    """The math sample (math: true): the derivative question on a phone, and its result after Stop."""
    out = ROOT / "site" / "img" / lang
    out.mkdir(parents=True, exist_ok=True)
    engine, _, client, act, stop = await start_app(MATH_FILE[lang], ai=False)
    key = engine.presenter_key

    async with async_playwright() as pw:
        browser = await launch(pw)
        pres = await browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        phone_ctx = await browser.new_context(viewport={"width": 390, "height": 680}, device_scale_factor=2,
                                              is_mobile=True, has_touch=True)
        phone = await phone_ctx.new_page()

        async def shot(page, name: str) -> None:
            await page.wait_for_timeout(600)
            await page.screenshot(path=str(out / f"{name}.png"))
            print(f"  {lang}/{name}.png")

        await pres.goto(f"{BASE}/present?key={key}")
        await pres.wait_for_timeout(1500)
        while engine.current is None or engine.current.id != "derivative":
            await act("next")
        await act("start")
        token = engine.token_for(engine.current.id)
        await phone.goto(f"{BASE}/q/{token}")
        await phone.wait_for_timeout(1500)
        await phone.locator("button.opt").nth(1).click()
        await shot(phone, "math-phone")
        for i in CHOICE_VOTES:
            await vote(client, token, engine.session.id, option=(1, 0, 2, 3)[i])
        await act("stop")  # a quiz question shows its bars and the correct answer after Stop
        await pres.wait_for_timeout(2000)
        await shot(pres, "math-present")

        await browser.close()

    await stop()


PICTURES_FILE = {"en": "../../questions/sample-pictures.yaml", "zh-TW": "../../questions/sample-pictures.zh-TW.yaml"}


async def run_pictures(lang: str) -> None:
    """The picture sample: picture options on a phone, the zoom view, and the projector after Stop."""
    out = ROOT / "site" / "img" / lang
    out.mkdir(parents=True, exist_ok=True)
    engine, _, client, act, stop = await start_app(PICTURES_FILE[lang], ai=False)
    key = engine.presenter_key

    async with async_playwright() as pw:
        browser = await launch(pw)
        pres = await browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        phone_ctx = await browser.new_context(viewport={"width": 390, "height": 680}, device_scale_factor=2,
                                              is_mobile=True, has_touch=True)
        phone = await phone_ctx.new_page()

        async def shot(page, name: str) -> None:
            await page.wait_for_timeout(600)
            await page.screenshot(path=str(out / f"{name}.png"))
            print(f"  {lang}/{name}.png")

        await pres.goto(f"{BASE}/present?key={key}")
        await pres.wait_for_timeout(1500)
        while engine.current is None or engine.current.id != "circuit":
            await act("next")
        await act("start")
        token = engine.token_for(engine.current.id)
        await phone.goto(f"{BASE}/q/{token}")
        await phone.wait_for_timeout(1500)
        await phone.locator(".tile .opt").nth(1).tap()  # choose B by its letter area, not the picture
        await shot(phone, "pictures-phone")
        for i in CHOICE_VOTES:
            await vote(client, token, engine.session.id, option=(1, 0, 2, 3)[i])
        await act("stop")  # a quiz question shows its bars and the correct answer after Stop
        await pres.wait_for_timeout(2000)
        await shot(pres, "pictures-present")

        await browser.close()

    await stop()


async def main() -> None:
    args = sys.argv[1:]
    party_only = "--party" in args
    theme_only = "--theme" in args
    math_only = "--math" in args
    pictures_only = "--pictures" in args
    for lang in [a for a in args if a not in ("--party", "--theme", "--math", "--pictures")] or ["en", "zh-TW"]:
        print(lang)
        if pictures_only:
            await run_pictures(lang)
            continue
        if math_only:
            await run_math(lang)
            continue
        if theme_only:
            await run_theme(lang)
            continue
        if not party_only:
            await run(lang)
        await run_party(lang)
        if not party_only:
            await run_theme(lang)
            await run_math(lang)
            await run_pictures(lang)


if __name__ == "__main__":
    asyncio.run(main())
