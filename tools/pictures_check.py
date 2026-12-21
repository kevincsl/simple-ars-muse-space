"""Browser check of pictures on the phone page and the projector (decisions.md Q42, spec "Phones", "Projector").

Builds its own question file and pictures in a temporary folder, runs the app on 127.0.0.1:8798 (no tunnel,
no AI), and checks with a 390x844 phone: picture size and shape, lettered option tiles in 2 columns, tap a
picture to zoom (never a vote), closing the zoom view, choosing by the white area beside a tall picture or by
the letter area, loading one question ahead (during the vote too) and sending X-ARS-Ready once every next
picture is loaded (never while one failed), page size, and that a file without pictures
looks as before. A 1280x720 presenter page
checks the projector: nothing outside the stage, QR code visible, question picture right of the title,
letters on tiles and bars, a small picture in each picture option's bar, every picture loaded at start, and
a long title with a subtitle, a picture and 8 options showing all 8 (the picture gets smaller).
GIF pictures (decisions.md Q68): an animated GIF as a question picture, a picture-only option and an info
page, and a still GIF as an option, sent unchanged as image/gif, still animated in the browser, loaded ahead
(also during the vote), shown in the zoom view, counted by the preload counter, and never sent to phones as
an info page.
Screenshots of the projector go to $TMPDIR/pictures_check_*.png.

    uv run --with playwright python tools/pictures_check.py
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
from PIL import Image
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from simple_ars.app import create_app  # noqa: E402
from simple_ars.pictures import PictureStore  # noqa: E402
from simple_ars.questions import load_questions  # noqa: E402
from simple_ars.state import Engine  # noqa: E402
from simple_ars.storage import RunStorage  # noqa: E402

PORT = 8798
BASE = f"http://127.0.0.1:{PORT}"
VIEW = {"width": 390, "height": 844}
STAGE = {"width": 1280, "height": 720}
SHOTS = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
STATIC = ROOT / "src/simple_ars/static"
QUESTIONS = """title: Pictures check
code: "4321"
language: en
questions:
  - id: q1
    type: choice
    title: Which part is the resistor?
    image: figs/shared figure.png
    options: [{image: figs/a.png}, {image: figs/b.png}, {image: figs/c.png}, {image: figs/d.png}]
    answer: 2
  - id: q2
    type: choice
    title: Same figure, second question
    image: figs/shared figure.png
    options: [Plain text, {text: Text with a picture, image: figs/e.png}]
    answer: 2
  - id: q3
    type: text
    title: A tall strip
    image: figs/tall.png
  - id: q4
    type: choice
    title: A wide strip
    image: figs/wide.png
    options: [Yes, No]
  - id: q4b
    type: choice
    title: A long title that takes two full lines on the projector stage, with eight plain options below it
    subtitle: A subtitle too
    multiple: true
    image: figs/shared figure.png
    options: [Option one, Option two, Option three, Option four, Option five, Option six, Option seven, Option eight]
  - id: q5
    type: choice
    title: The most crowded screen, with a long title that takes two full lines on the projector stage
    subtitle: A subtitle and a time limit too
    time_limit: 30
    image: figs/shared figure.png
    options: [{image: figs/a.png}, {image: figs/b.png}, {image: figs/c.png}, {image: figs/d.png},
              {text: Five, image: figs/e.png}, {image: figs/tall.png}, {image: figs/wide.png}, Eight]
"""
GIF_QUESTIONS = """title: GIF check
code: "4321"
language: en
questions:
  - id: g1
    type: choice
    title: Which one moves?
    image: figs/spin.gif
    options: [{image: figs/still.gif}, {image: figs/spin.gif}, Neither]
    answer: 2
  - id: g2
    type: choice
    title: And this one?
    image: figs/blink.gif
    options: [Yes, No]
  - id: p1
    type: page
    title: An animated info page
    image: figs/page.gif
"""

# Frames and loop count of an <img>'s picture as the browser decodes it (Chromium's ImageDecoder).
DECODE_JS = """async (url) => {
  const r = await fetch(url, {cache: "force-cache"});
  const data = await r.arrayBuffer();
  const dec = new ImageDecoder({data, type: r.headers.get("content-type")});
  await dec.tracks.ready;
  await dec.completed;
  return {type: r.headers.get("content-type"), bytes: data.byteLength, frames: dec.tracks.selectedTrack.frameCount,
          animated: dec.tracks.selectedTrack.animated};
}"""

results = []
temp_dirs: list[Path] = []
phone_downloads: list[str] = []  # /pic/ paths the server sent to the phone (browser cache hits never get here)


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def make_files(folder: Path) -> Path:
    figs = folder / "figs"
    figs.mkdir()
    shapes = {"shared figure": (800, 600), "a": (300, 200), "b": (200, 300), "c": (240, 240), "d": (320, 180),
              "e": (260, 200), "tall": (300, 2000), "wide": (2000, 200)}
    for i, (name, size) in enumerate(shapes.items()):
        Image.new("RGB", size, (30 * i, 90, 200 - 20 * i)).save(figs / f"{name}.png", "PNG")
    qpath = folder / "pictures.yaml"
    qpath.write_text(QUESTIONS, encoding="utf-8")
    return qpath


async def serve(qpath: Path, port: int):
    qfile, _ = load_questions(str(qpath))
    run_dir = Path(tempfile.mkdtemp())
    temp_dirs.append(run_dir)
    engine = Engine(qfile, run_secret=secrets.token_bytes(32), presenter_key="k" * 20,
                    sink=RunStorage(run_dir / "run"), question_file=str(qpath))
    engine.public_url = f"http://127.0.0.1:{port}"
    engine.tunnel_status = "ready"
    engine.start()
    app = create_app(engine)

    @app.middleware("http")
    async def count_phone_downloads(request, call_next):
        if request.url.path.startswith("/pic/") and "/present" not in request.headers.get("referer", ""):
            phone_downloads.append(request.url.path)
        return await call_next(request)

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    return engine, server, task


async def picture_shape(page, sel, ratio):
    """The picture is shown, at most 40% of the screen high, and keeps its proportions (within 2%)."""
    img = page.locator(sel)
    try:
        await img.wait_for(state="visible", timeout=5000)
    except Exception:
        return False, "no picture shown"
    await page.wait_for_function(f"document.querySelector({sel!r}).complete")
    box = await img.bounding_box()
    shown = box["width"] / box["height"]
    return box["height"] <= 0.4 * VIEW["height"] + 0.5 and abs(shown / ratio - 1) <= 0.02, \
        f"{box['width']:.0f}x{box['height']:.0f}, ratio {shown:.3f} vs {ratio:.3f}"


# Every element of the stage inside the 1280x720 box, nothing clipped at the bottom of the body, the QR code
# whole and visible, and (when given) the question picture right of the title.
STAGE_JS = """() => {
  const r = (n) => n.getBoundingClientRect();
  const out = [...document.querySelectorAll("#stage *")].filter((n) => {
    const b = r(n);
    return b.width && b.height && (b.left < -1 || b.top < -1 || b.right > 1281 || b.bottom > 721);
  }).map((n) => n.className || n.tagName);
  const body = document.querySelector("#stage .body");
  const qr = document.querySelector("#stage .qrbox img");
  const qb = qr && r(qr), bb = body && r(body);
  const pic = document.querySelector("#stage .qimg img"), title = document.querySelector("#stage h1.title");
  const pb = pic && r(pic), tb = title && r(title);
  return {
    outside: out,
    clipped: body ? body.scrollHeight > body.clientHeight + 1 : true,
    qr: !!qb && qb.width > 100 && qb.top >= bb.top - 1 && qb.bottom <= bb.bottom + 1 && qr.complete,
    picRight: !!pb && !!tb && pb.left >= tb.right - 1 && pb.top < tb.bottom && pb.width >= 20 && pb.height >= 20 && pic.complete,
  };
}"""


async def stage_ok(page, name, picture=True):
    await page.screenshot(path=str(SHOTS / f"pictures_check_{name}.png"))
    info = await page.evaluate(STAGE_JS)
    check(f"projector {name}: everything inside 1280x720, nothing clipped",
          not info["outside"] and not info["clipped"], info)
    check(f"projector {name}: QR code visible", info["qr"])
    if picture:
        check(f"projector {name}: question picture right of the title", info["picRight"])


# The last option row (idle list or bar), the footer top and the bottom of the body box; the title's line count;
# the question picture's height.
EIGHT_JS = """() => {
  const rows = document.querySelectorAll("#stage .body .preview .opt, #stage .body .bar");
  const t = document.querySelector("#stage h1.title");
  return {
    n: rows.length,
    last: rows.length ? Math.round(rows[rows.length - 1].getBoundingClientRect().bottom) : null,
    foot: Math.round(document.querySelector("#stage .foot").getBoundingClientRect().top),
    body: Math.round(document.querySelector("#stage .body").getBoundingClientRect().bottom),  // clips what is below
    titleLines: Math.round(t.getBoundingClientRect().height / parseFloat(getComputedStyle(t).lineHeight)),
    picH: Math.round(document.querySelector("#stage .qimg").getBoundingClientRect().height),
  };
}"""


STATUS_JS = """() => {
  const b = (sel) => { const n = document.querySelector(sel); return n && n.getBoundingClientRect(); };
  const st = document.querySelector("#stage .status"), c = b("#stage .status .credit");
  const r = b("#stage .status-counter");
  const all = st ? [...st.querySelectorAll("*")].filter((n) => n.getBoundingClientRect().width) : [];
  return {
    counter: st ? ((st.querySelector(".status-counter") || {}).textContent ?? "") : null,
    creditMid: c ? (c.left + c.right) / 2 : null,
    outside: all.filter((n) => { const q = n.getBoundingClientRect(); return q.left < -1 || q.right > 1281 || q.bottom > 721; }).length,
    overlap: !!(c && r && r.width && r.left < c.right),
    icon: !!document.querySelector("#stage .status-counter svg.status-icon"),
    tip: (document.querySelector("#stage .status-counter") || {}).title || "",
  };
}"""


async def status_ok(page, name, counter):
    """Status line: counter text as given ("" = no counter text), credit centered on the stage, all inside."""
    info = await page.evaluate(STATUS_JS)
    check(f"status {name}: counter is {counter!r}", info["counter"] == counter, info["counter"])
    if counter:
        check(f"status {name}: icon before the numbers, words only in the tooltip",
              info["icon"] and info["tip"].startswith("Next pictures:"), info)
    check(f"status {name}: credit centered within 4 px, all inside the stage, no overlap",
          abs(info["creditMid"] - STAGE["width"] / 2) <= 4 and not info["outside"] and not info["overlap"], info)


def gif(path: Path, size, frames, noise=False):
    shades = [(30, 60, 160), (220, 120, 30), (40, 160, 90), (200, 40, 60)]
    imgs = [Image.frombytes("L", size, os.urandom(size[0] * size[1])).convert("P") if noise
            else Image.new("RGB", size, shades[i % len(shades)]).convert("P") for i in range(frames)]
    if frames == 1:
        imgs[0].save(path, "GIF")
    else:
        imgs[0].save(path, "GIF", save_all=True, append_images=imgs[1:], duration=150, loop=0)


def make_gif_files(folder: Path) -> Path:
    figs = folder / "figs"
    figs.mkdir(exist_ok=True)
    gif(figs / "spin.gif", (320, 240), 6, noise=True)  # about 450 KB: above 150 KB, still sent as it is
    gif(figs / "still.gif", (200, 150), 1)
    gif(figs / "blink.gif", (240, 180), 3)
    gif(figs / "page.gif", (640, 360), 4)
    qpath = folder / "gifs.yaml"
    qpath.write_text(GIF_QUESTIONS, encoding="utf-8")
    return qpath


async def gif_checks(browser, tmp: Path):
    """An animated GIF as a question picture, a picture option and an info page; a still GIF option."""
    qpath = make_gif_files(tmp)
    engine, server, task = await serve(qpath, PORT)
    store = PictureStore.load(engine.qfile.questions)[0]
    qs = engine.qfile.questions
    urls = [set(store.urls(q)) for q in qs]
    figs = tmp / "figs"
    ctx = await browser.new_context(viewport=VIEW, is_mobile=True, has_touch=True)
    phone = await ctx.new_page()
    seen: list[str] = []
    phone.on("request", lambda r: seen.append(r.url.removeprefix(BASE)) if "/pic/" in r.url or "page-pic" in r.url
             else None)
    pctx = await browser.new_context(viewport=STAGE)
    pres = await pctx.new_page()
    await pres.goto(f"{BASE}/present?key={engine.presenter_key}")
    await phone.goto(f"{BASE}/join?code=4321")
    await phone.wait_for_timeout(3500)
    check("GIF title page: Q1's GIFs loaded ahead, nothing further", set(seen) == urls[0], sorted(set(seen)))
    await pres.wait_for_timeout(3000)
    await status_ok(pres, "GIF title page", "1")

    await act_on(engine, "next")
    await phone.wait_for_timeout(3000)
    ok, info = await picture_shape(phone, ".qpic img", 320 / 240)
    check("GIF Q1: animated question picture shown, in proportion", ok, info)
    src = await phone.locator(".qpic img").get_attribute("src")
    dec = await phone.evaluate(DECODE_JS, src)
    check("GIF Q1: question picture sent unchanged as image/gif, still animated",
          dec["type"] == "image/gif" and dec["bytes"] == (figs / "spin.gif").stat().st_size
          and dec["frames"] == 6 and dec["animated"], dec)
    tiles = phone.locator(".tile .pic")
    check("GIF Q1: both picture options shown", await tiles.count() == 2)
    still = await phone.evaluate(DECODE_JS, await phone.locator(".tile .pic img").first.get_attribute("src"))
    check("GIF Q1: still GIF option sent as image/gif, one frame",
          still["type"] == "image/gif" and still["frames"] == 1 and still["bytes"] == (figs / "still.gif").stat().st_size,
          still)
    await phone.locator(".qpic").tap()
    await phone.wait_for_timeout(300)
    zoom = phone.locator(".zoom img")
    check("GIF zoom: the animated picture opens full screen",
          await zoom.is_visible() and await zoom.get_attribute("src") == src
          and await zoom.evaluate("i => i.complete && i.naturalWidth === 320"))
    await phone.locator(".zoom .close").tap()
    await phone.wait_for_timeout(200)
    check("GIF zoom: Close closes it, no vote", await phone.locator(".zoom").count() == 0
          and len(engine.session.votes) == 0)
    await stage_ok(pres, "gif-idle")
    loaded = await pres.evaluate("""() => [...document.querySelectorAll('#stage img')]
        .filter((i) => i.src.includes('/pic/')).map((i) => i.complete && i.naturalWidth > 0)""")
    check("GIF projector: question and option GIFs loaded", len(loaded) >= 3 and all(loaded), loaded)

    await act_on(engine, "start")
    await phone.wait_for_timeout(3500)
    check("GIF voting: Q2's GIF loaded during the vote", urls[1] <= set(seen), sorted(set(seen)))
    await act_on(engine, "stop")
    await phone.wait_for_timeout(1500)
    await act_on(engine, "next")
    await act_on(engine, "start")
    await act_on(engine, "stop")
    await act_on(engine, "next")  # the info page
    await pres.wait_for_timeout(2500)
    page_pic = pres.locator("#stage img.page-pic")
    info = await page_pic.evaluate("i => ({ok: i.complete && i.naturalWidth === 640, src: i.src})")
    check("GIF info page: the animated GIF fills the projector", info["ok"], info)
    pdec = await pres.evaluate(DECODE_JS, info["src"])
    check("GIF info page: sent unchanged, still animated",
          pdec["type"] == "image/gif" and pdec["bytes"] == (figs / "page.gif").stat().st_size and pdec["frames"] == 4, pdec)
    await phone.wait_for_timeout(2500)
    check("GIF info page: the phone never downloads it", not any("page-pic" in u for u in seen), seen)
    await ctx.close()
    await pctx.close()
    server.should_exit = True
    await task


async def letters_of(page, sel):
    return [(await t.text_content() or "").strip() for t in await page.locator(sel).all()]


async def main():
    tmp = Path(tempfile.mkdtemp())
    temp_dirs.append(tmp)
    qpath = make_files(tmp)
    engine, server, task = await serve(qpath, PORT)
    store = PictureStore.load(engine.qfile.questions)[0]
    qs = engine.qfile.questions
    urls = [set(store.urls(q)) for q in qs]
    client = httpx.AsyncClient(base_url=BASE)

    async def act(a):
        sid = engine.session.id if engine.session else None
        r = await client.post("/api/presenter/action", json={"action": a, "session_id": sid},
                              headers={"X-ARS-Key": engine.presenter_key})
        r.raise_for_status()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(viewport=VIEW, is_mobile=True, has_touch=True)
        phone = await ctx.new_page()
        seen: list[str] = []
        polls: list[tuple[str, str | None]] = []  # (path, X-ARS-Ready) of every state/current poll

        def on_request(r):
            path = r.url.removeprefix(BASE)
            if "/pic/" in r.url:
                seen.append(path)
            elif path.startswith("/api/current") or "/state" in path:
                polls.append((path, r.headers.get("x-ars-ready")))
        phone.on("request", on_request)

        def got():
            return set(seen)

        async def state_of():
            tok = engine.token_for(engine.current.id) if engine.current else None
            return (await client.get(f"/api/q/{tok}/state" if tok else "/api/current")).json()

        async def ready_count():
            r = await client.get("/api/presenter/state", headers={"X-ARS-Key": engine.presenter_key})
            return (r.json().get("preload") or {}).get("ready")

        # ---- projector: every picture loaded at start ----
        pctx = await browser.new_context(viewport=STAGE)
        pres = await pctx.new_page()
        pres_seen: list[str] = []
        pres.on("request", lambda r: pres_seen.append(r.url.removeprefix(BASE)) if "/pic/" in r.url else None)
        await pres.goto(f"{BASE}/present?key={engine.presenter_key}")
        await pres.wait_for_timeout(2000)
        every = set().union(*urls)
        check("projector: every picture requested at start", set(pres_seen) == every, sorted(every - set(pres_seen)))

        # ---- title page: Q1's pictures load ahead, nothing further ----
        await phone.goto(f"{BASE}/join?code=4321")
        await phone.wait_for_timeout(3000)
        check("title page: Q1's pictures loaded ahead", got() == urls[0], sorted(got()))
        key1 = (await state_of()).get("next_key")
        check("title page: later polls carry X-ARS-Ready with Q1's key",
              bool(key1) and polls[-1][1] == key1, (key1, polls[-2:]))

        await pres.wait_for_timeout(4000)
        await status_ok(pres, "title page (anonymous)", "1")
        await pres.screenshot(path=str(SHOTS / "pictures_check_status_anon_title.png"))

        # ---- Q1, idle then voting: picture, letters, 2 columns ----
        await act("next")
        await phone.wait_for_timeout(3000)
        check("Q1: phone followed the presenter", "/q/" in phone.url)
        ok, info = await picture_shape(phone, ".qpic img", 800 / 600)
        check("Q1: question picture shown, within 40% height, in proportion", ok, info)
        await stage_ok(pres, "idle")
        got_letters = await letters_of(pres, "#stage .ptile .letter")
        check("projector idle: tiles show letters A-D", got_letters == ["A", "B", "C", "D"], got_letters)
        check("projector idle: every tile has its picture", await pres.locator("#stage .ptile img").count() == 4)
        await act("start")
        await phone.wait_for_timeout(3000)
        await stage_ok(pres, "voting")
        await status_ok(pres, "Q1 voting (anonymous)", "1")
        await pres.screenshot(path=str(SHOTS / "pictures_check_status_anon_voting.png"))
        got_letters = await letters_of(pres, "#stage .ptile .letter")
        check("projector voting (results hidden): tiles show letters A-D", got_letters == ["A", "B", "C", "D"], got_letters)
        letters = [(await t.text_content() or "").strip() for t in await phone.locator(".tile .letter").all()]
        check("Q1: tiles show letters A-D", letters == ["A", "B", "C", "D"], letters)
        boxes = [await t.bounding_box() for t in await phone.locator(".tile").all()]
        xs = sorted({round(b["x"]) for b in boxes})
        check("Q1: tiles in a 2-column grid", len(xs) == 2 and abs(boxes[0]["y"] - boxes[1]["y"]) < 1
              and boxes[2]["y"] > boxes[0]["y"], [(round(b["x"]), round(b["y"])) for b in boxes])

        # ---- tap a picture: zoom view, never a vote ----
        send = phone.locator("#content button.btn")
        await phone.locator(".tile .pic").first.tap()
        await phone.wait_for_timeout(300)
        check("zoom: opens on tapping an option picture", await phone.locator(".zoom img").is_visible())
        pressed = [await b.get_attribute("aria-pressed") for b in await phone.locator(".opt").all()]
        check("zoom: no option selected", pressed == ["false"] * 4, pressed)
        check("zoom: Send still disabled", await send.is_disabled())
        scale = await phone.evaluate("""() => {
          const box = document.querySelector(".zoom");
          const ev = (type, id, x) => box.dispatchEvent(new PointerEvent(type, {pointerId: id, clientX: x, clientY: 400, bubbles: true}));
          ev("pointerdown", 1, 150); ev("pointerdown", 2, 250);
          ev("pointermove", 2, 300); ev("pointermove", 2, 2000);
          ev("pointerup", 1, 150); ev("pointerup", 2, 2000);
          return new DOMMatrix(getComputedStyle(box.querySelector("img")).transform).a;
        }""")
        check("zoom: pinch zooms in, at most 6x", scale == 6, scale)
        await phone.locator(".zoom .close").tap()
        await phone.wait_for_timeout(200)
        check("zoom: Close closes it", await phone.locator(".zoom").count() == 0)
        await phone.locator(".qpic").tap()
        await phone.wait_for_timeout(200)
        check("zoom: opens on tapping the question picture", await phone.locator(".zoom img").is_visible())
        await phone.touchscreen.tap(20, VIEW["height"] - 20)
        await phone.wait_for_timeout(200)
        check("zoom: tap outside the picture closes it", await phone.locator(".zoom").count() == 0)
        check("zoom: still no vote", len(engine.session.votes) == 0 and await send.is_disabled())

        # ---- the white area beside a tall picture selects; only the picture itself zooms ----
        area, pic = phone.locator(".tile .area").nth(1), phone.locator(".tile .pic").nth(1)
        ab, pb = await area.bounding_box(), await pic.bounding_box()
        check("tile B: its tall picture is narrower than its tile", pb["width"] < ab["width"] - 16 - 8,
              (round(pb["width"]), round(ab["width"])))
        await phone.touchscreen.tap(ab["x"] + 4, pb["y"] + pb["height"] / 2)
        await phone.wait_for_timeout(200)
        check("tile B: tapping beside the picture opens no zoom", await phone.locator(".zoom").count() == 0)
        check("tile B: tapping beside the picture selects it",
              await phone.locator(".tile .opt").nth(1).get_attribute("aria-pressed") == "true")
        await phone.locator(".tile .opt").nth(0).tap()
        await pic.tap()
        await phone.wait_for_timeout(200)
        check("tile B: tapping the picture opens the zoom", await phone.locator(".zoom img").is_visible())
        pressed = [await b.get_attribute("aria-pressed") for b in await phone.locator(".opt").all()]
        check("tile B: tapping the picture does not change the choice", pressed == ["true", "false", "false", "false"],
              pressed)
        await phone.locator(".zoom .close").tap()
        await phone.wait_for_timeout(200)
        check("tile B: still no vote", len(engine.session.votes) == 0)

        # ---- the letter area selects; Send works ----
        await phone.locator(".tile .opt").nth(1).tap()
        check("vote: letter area selects the tile",
              await phone.locator(".tile .opt").nth(1).get_attribute("aria-pressed") == "true")
        check("vote: Send enabled", await send.is_enabled())
        await send.tap()
        await phone.wait_for_timeout(1500)
        check("vote: arrived", [v.option for v in engine.session.votes.values()] == [1])
        await phone.wait_for_timeout(2500)
        check("voting: Q2's pictures loaded during the vote, nothing further", got() == urls[0] | urls[1],
              sorted(got() ^ (urls[0] | urls[1])))
        first = {u: seen.index(u) for u in got()}
        check("voting: Q1's own pictures requested before Q2's",
              max(first[u] for u in urls[0]) < min(first[u] for u in urls[1] - urls[0]))
        key2 = (await state_of()).get("next_key")
        check("voting: polls carry X-ARS-Ready with Q2's key", bool(key2) and polls[-1][1] == key2,
              (key2, polls[-2:]))
        check("voting: presenter counts the phone as ready", await ready_count() == 1, await ready_count())

        # ---- stopped: own result with the letter; Q2's pictures load ----
        await act("stop")
        await phone.wait_for_timeout(3500)
        result = await phone.locator("#content").text_content() or ""
        check("stopped: own result shown", "Correct" in result, result)
        await stage_ok(pres, "stopped")
        got_letters = await letters_of(pres, "#stage .bar .letter")
        check("projector stopped: bars show letters A-D", got_letters == ["A", "B", "C", "D"], got_letters)
        check("projector stopped: every picture option's bar has its picture",
              [await b.locator("img").count() for b in await pres.locator("#stage .bar").all()] == [1, 1, 1, 1])
        check("stopped: Q2's pictures loaded, nothing further", got() == urls[0] | urls[1], sorted(got()))

        # ---- Q2: a text option and a text-with-picture option ----
        await act("next")
        await phone.wait_for_timeout(3000)
        tiles = [(await t.text_content() or "").strip() for t in await phone.locator(".tile .opt").all()]
        check("Q2: letters with text", tiles == ["APlain text", "BText with a picture"], tiles)
        check("Q2: only the picture option has a picture", await phone.locator(".tile .pic").count() == 1)
        await act("start")
        await phone.wait_for_timeout(3000)
        check("Q2 voting: Q3's picture loaded, nothing further", got() == urls[0] | urls[1] | urls[2], sorted(got()))
        await act("stop")
        await phone.wait_for_timeout(3500)
        result = await phone.locator("#content").text_content() or ""
        check("Q2 stopped: own result gives the letter and the text", "B · Text with a picture" in result, result)
        check("Q2 stopped: Q3's picture loaded, nothing further", got() == urls[0] | urls[1] | urls[2], sorted(got()))
        await stage_ok(pres, "mixed-stopped")
        check("projector Q2 stopped: only the picture option's bar has a picture",
              [await b.locator("img").count() for b in await pres.locator("#stage .bar").all()] == [0, 1])
        shared = next(iter(urls[0] & urls[1]))
        check("shared figure downloaded once by the phone", phone_downloads.count(shared) == 1,
              f"{phone_downloads.count(shared)} downloads")

        # ---- Q3, with Q4's picture failing: no X-ARS-Ready, tried again at most once per poll ----
        # (Routing turns the browser cache off, so this comes after the shared-figure check.)
        bad = next(iter(urls[3]))

        async def fail(route):
            await route.abort()
        await ctx.route(f"{BASE}{bad}", fail)
        await act("next")
        await phone.wait_for_timeout(2000)
        n_polls, n_seen = len(polls), len(seen)
        await phone.wait_for_timeout(6500)
        window_polls = polls[n_polls:]
        tries = seen[n_seen:].count(bad)
        check("failing picture: no X-ARS-Ready sent", all(h is None for _, h in window_polls), window_polls)
        check("failing picture: tried again, at most once per poll", 1 <= tries <= len(window_polls),
              f"{tries} tries, {len(window_polls)} polls")
        check("failing picture: presenter counts no phone ready", await ready_count() == 0)
        await ctx.unroute(f"{BASE}{bad}", fail)
        await phone.wait_for_timeout(4500)
        key3 = (await state_of()).get("next_key")
        check("failing picture: once it loads, polls carry X-ARS-Ready", bool(key3) and polls[-1][1] == key3,
              (key3, polls[-2:]))

        # ---- extreme shapes ----
        ok, info = await picture_shape(phone, ".qpic img", 300 / 2000)
        check("tall strip: within 40% height, in proportion", ok, info)
        await stage_ok(pres, "tall-idle")
        await act("start"); await act("stop"); await act("next")
        await phone.wait_for_timeout(3000)
        ok, info = await picture_shape(phone, ".qpic img", 2000 / 200)
        check("wide strip: within 40% height, in proportion", ok, info)
        await stage_ok(pres, "wide-idle")
        check("projector Q4: options without pictures keep their numbers", await pres.locator("#stage .letter").count() == 0)
        check("Q4: options without pictures have no letters", await phone.locator(".letter").count() == 0)
        await act("start"); await act("stop"); await act("next")
        await pres.wait_for_timeout(1500)
        for st in ("idle", "voting", "stopped"):  # long title, subtitle, picture and 8 options: all 8 shown
            if st != "idle":
                await act("start" if st == "voting" else "stop")
                await pres.wait_for_timeout(1500)
            await stage_ok(pres, f"eight-{st}")
            info = await pres.evaluate(EIGHT_JS)
            check(f"projector eight options {st}: all 8 above the footer, title on 2 whole lines, picture smaller",
                  info["n"] == 8 and info["last"] <= min(info["foot"], info["body"] + 1, 720) and info["titleLines"] == 2
                  and info["picH"] < 200, info)
        await act("next")
        await pres.wait_for_timeout(1500)
        await stage_ok(pres, "crowded-idle")
        await act("start")
        await pres.wait_for_timeout(1500)
        await stage_ok(pres, "crowded-voting")
        await act("stop")
        await pres.wait_for_timeout(1500)
        await stage_ok(pres, "crowded-stopped")
        await status_ok(pres, "last question (no next)", "")
        check("projector crowded: 8 lettered bars", len(await letters_of(pres, "#stage .bar .letter")) == 8)

        size = sum((STATIC / n).stat().st_size for n in ("audience.html", "audience.css", "audience.js"))
        check("phone page under 50 KB", size < 51200, f"{size} bytes")

        # ---- named run: the counter counts guests with a name ----
        server.should_exit = True
        await task
        npath = tmp / "named.yaml"
        npath.write_text(QUESTIONS.replace("language: en\n", "language: en\naudience: named\n"), encoding="utf-8")
        engine_n, server_n, task_n = await serve(npath, PORT)
        nctx = await browser.new_context(viewport=VIEW, is_mobile=True, has_touch=True)
        nphone = await nctx.new_page()
        await nphone.goto(f"{BASE}/join?code=4321")
        await nphone.wait_for_selector("#nm")
        await nphone.fill("#nm", "Amy")
        await nphone.press("#nm", "Enter")
        await nphone.wait_for_timeout(4000)
        await pres.goto(f"{BASE}/present?key={engine_n.presenter_key}")
        await pres.wait_for_timeout(2500)
        await status_ok(pres, "title page (named)", "1 / 1")
        await pres.screenshot(path=str(SHOTS / "pictures_check_status_named_title.png"))
        await act_on(engine_n, "next")
        await act_on(engine_n, "start")
        await pres.wait_for_timeout(6000)
        await status_ok(pres, "Q1 voting (named)", "1 / 1")
        await pres.screenshot(path=str(SHOTS / "pictures_check_status_named_voting.png"))
        await nctx.close()
        server_n.should_exit = True
        await task_n

        await gif_checks(browser, tmp)

        # ---- a file without pictures looks as before ----
        plain = ROOT / "tools/site/demo.en.yaml"
        engine2, server2, task2 = await serve(plain, PORT)
        await act_on(engine2, "next")
        plain_page = await ctx.new_page()
        await plain_page.goto(f"{BASE}/q/{engine2.token_for(engine2.current.id)}")
        await plain_page.wait_for_timeout(1500)
        check("no pictures: no picture element, no tiles, no letters",
              await plain_page.locator(".qpic, .tile, .letter, .pic").count() == 0)
        check("no pictures: plain option list as before", await plain_page.locator(".opts > button.opt").count() == 4)
        await pres.goto(f"{BASE}/present?key={engine2.presenter_key}")
        await pres.wait_for_timeout(1500)
        await stage_ok(pres, "no-pictures", picture=False)
        check("no pictures: no counter element", await pres.locator("#stage .status-counter").count() == 0)
        await status_ok(pres, "no pictures", "")
        check("projector no pictures: numbered preview, no letters, no pictures",
              await pres.locator("#stage .preview .num").count() == 4
              and await pres.locator("#stage .letter, #stage .qimg, #stage .ptile").count() == 0)
        await browser.close()
        server2.should_exit = True
        await task2
    for d in temp_dirs:
        shutil.rmtree(d, ignore_errors=True)
    print(f"\n{sum(results)}/{len(results)} passed")
    if not all(results):
        raise SystemExit(1)
    print("pictures_check: OK")


async def act_on(engine, a):
    async with httpx.AsyncClient(base_url=BASE) as c:
        sid = engine.session.id if engine.session else None
        r = await c.post("/api/presenter/action", json={"action": a, "session_id": sid},
                         headers={"X-ARS-Key": engine.presenter_key})
        r.raise_for_status()


asyncio.run(main())
