"""Screenshots of the console for the website, in English and Traditional Chinese.

Runs the real console in this process (a fresh data folder and a fake AI, no network), the same way
tools/ui_check.py does, fills it with made-up sets in each language, and saves one PNG per main part at a
1280-wide window into site/img/en/console-*.png and site/img/zh-TW/console-*.png. A class is started on the
same Wi-Fi (no tunnel); presenter keys and this computer's address are replaced before each shot, and the QR
code on the phone page is replaced with one for a made-up address.

    uv run --directory console --with playwright python tools/site_screens.py
"""
from __future__ import annotations

import io
import json
import re
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import segno
import uvicorn
from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

from simple_ars_console.aidetect import AiStatus
from simple_ars_console.aiq import Proposals
from simple_ars_console.app import create_app
from simple_ars_console import setmoves
from simple_ars_console.sets import SetStore

ROOT = Path(__file__).resolve().parents[2]
OUT = {"en": ROOT / "site" / "img" / "en", "zh-TW": ROOT / "site" / "img" / "zh-TW"}
MASK = "••••••"
FAKE_HOST = "192.168.1.20"
FAKE_REMOTE = "https://example.trycloudflare.com/present"

# ---- made-up content, per language -----------------------------------------------------------------------

TEXT = {
    "en": {
        "sets": [
            {"title": "Week 3 review: plants", "code": "3141", "language": "en", "questions": [
                {"id": "where", "type": "choice", "title": "Where does photosynthesis happen?",
                 "options": ["Roots", "Leaves", "Flowers"], "answer": 2},
                {"id": "cell", "type": "text", "title": "One word for a plant cell?"}]},
            {"title": "Solar system quiz", "code": "2718", "language": "en", "questions": [
                {"id": "largest", "type": "choice", "title": "Which planet is the largest?",
                 "image": "PLANETS", "options": ["Jupiter", "Saturn", "Earth", "Mars"], "answer": 1,
                 "time_limit": 20},
                {"id": "closest", "type": "choice", "title": "Which planet is closest to the Sun?",
                 "options": ["Venus", "Mercury", "Mars"], "answer": 2},
                {"id": "rings", "type": "choice", "title": "Which of these planets have rings?",
                 "options": ["Mercury", "Saturn", "Uranus", "Venus"], "multiple": True, "answer": [2, 3]},
                {"id": "outer", "type": "page", "title": "Next: the outer planets",
                 "text": "Jupiter, Saturn, Uranus and Neptune are made mostly of gas and ice."},
                {"id": "visit", "type": "text", "title": "Which planet would you visit, and why?"}]},
            {"title": "Class party warm-up", "language": "en", "audience": "named", "ai_moderation": False,
             "questions": [
                 {"id": "snack", "type": "choice", "title": "Best snack for a movie night?",
                  "options": ["Popcorn", "Chips", "Fruit", "Chocolate"]},
                 {"id": "score", "type": "scoreboard", "title": "Scoreboard"}]},
        ],
        "sheet_prompt": "Convert this quiz sheet into a question set.",
        "change_prompt": "Add a question about roots, and give the word cloud a time limit.",
        "sheet_yaml": """title: Circuits quiz sheet
language: en
questions:
  - id: q1
    type: choice
    title: How many resistors are in the circuit?
    image: figures/circuits/q1.png
    options: ["1", "2", "3"]
    answer: 3
  - id: q2
    type: choice
    title: Which bar shows the larger current?
    options:
      - {text: "Left", image: figures/circuits/q2-a.png}
      - {text: "Right", image: figures/circuits/q2-b.png}
    answer: 2
  - id: q3
    type: choice
    title: Which parts are in the circuit? Tick all that apply.
    options: [Resistor, Battery, Bulb, Switch]
    answer: [1, 2]
""",
        "sheet_summary": "Three questions from the sheet. I cut out the circuit for question 1 and the two bars for "
                         "question 2; question 3 is select-all. The sheet's answer key was left out.",
        "changed_yaml": """title: "Week 3 review: plants"
code: "3141"
language: en
questions:
  - id: where
    type: choice
    title: Where does photosynthesis happen?
    options: [Roots, Leaves, Flowers]
    answer: 2
  - id: roots
    type: choice
    title: What do roots take in?
    options: [Water, Light, Air]
    answer: 1
  - id: cell
    type: text
    title: One word for a plant cell?
    time_limit: 60
""",
        "changed_summary": "Added question 2 about roots, and gave the word cloud 60 seconds.",
        "class_set": "Solar system quiz",
        "editor_set": "Solar system quiz",
        "change_set": "Week 3 review: plants",
        "folders": {"Biology": ["Cells", "Plants and animals"], "Earth science": ["Rocks and minerals"]},
    },
    "zh-TW": {
        "sets": [
            {"title": "第三週複習：植物", "code": "3141", "language": "zh-TW", "questions": [
                {"id": "where", "type": "choice", "title": "光合作用在哪裡進行？",
                 "options": ["根", "葉子", "花"], "answer": 2},
                {"id": "cell", "type": "text", "title": "用一個詞形容植物細胞？"}]},
            {"title": "太陽系小測驗", "code": "2718", "language": "zh-TW", "questions": [
                {"id": "largest", "type": "choice", "title": "哪一顆行星最大？",
                 "image": "PLANETS", "options": ["木星", "土星", "地球", "火星"], "answer": 1,
                 "time_limit": 20},
                {"id": "closest", "type": "choice", "title": "哪一顆行星離太陽最近？",
                 "options": ["金星", "水星", "火星"], "answer": 2},
                {"id": "rings", "type": "choice", "title": "下列哪些行星有環？",
                 "options": ["水星", "土星", "天王星", "金星"], "multiple": True, "answer": [2, 3]},
                {"id": "outer", "type": "page", "title": "接下來：外行星",
                 "text": "木星、土星、天王星和海王星主要由氣體和冰組成。"},
                {"id": "visit", "type": "text", "title": "你想去哪一顆行星？為什麼？"}]},
            {"title": "班級同樂會暖身", "language": "zh-TW", "audience": "named", "ai_moderation": False,
             "questions": [
                 {"id": "snack", "type": "choice", "title": "看電影最適合配什麼點心？",
                  "options": ["爆米花", "洋芋片", "水果", "巧克力"]},
                 {"id": "score", "type": "scoreboard", "title": "排行榜"}]},
        ],
        "sheet_prompt": "把這份考卷轉成題組。",
        "change_prompt": "加一題關於根的題目，並幫文字雲加上作答時間。",
        "sheet_yaml": """title: 電路練習卷
language: zh-TW
questions:
  - id: q1
    type: choice
    title: 電路中有幾個電阻？
    image: figures/circuits/q1.png
    options: ["1", "2", "3"]
    answer: 3
  - id: q2
    type: choice
    title: 哪一根長條表示電流比較大？
    options:
      - {text: "左", image: figures/circuits/q2-a.png}
      - {text: "右", image: figures/circuits/q2-b.png}
    answer: 2
  - id: q3
    type: choice
    title: 電路中有哪些元件？請選出所有符合的選項。
    options: [電阻, 電池, 燈泡, 開關]
    answer: [1, 2]
""",
        "sheet_summary": "從考卷整理出三題。第 1 題的電路圖和第 2 題的兩根長條都已剪下來；第 3 題是複選題。考卷上的答案沒有放進題目。",
        "changed_yaml": """title: 第三週複習：植物
code: "3141"
language: zh-TW
questions:
  - id: where
    type: choice
    title: 光合作用在哪裡進行？
    options: [根, 葉子, 花]
    answer: 2
  - id: roots
    type: choice
    title: 根會吸收什麼？
    options: [水, 光, 空氣]
    answer: 1
  - id: cell
    type: text
    title: 用一個詞形容植物細胞？
    time_limit: 60
""",
        "changed_summary": "新增第 2 題，問根會吸收什麼；文字雲改成 60 秒作答。",
        "class_set": "太陽系小測驗",
        "editor_set": "太陽系小測驗",
        "change_set": "第三週複習：植物",
        "folders": {"生物": ["細胞", "植物和動物"], "地球科學": ["岩石和礦物"]},
    },
}

# The quiz sheet: an A4 page (595 x 842 points) drawn at 2x, with a circuit and two bars, in points.
SHEET_FIGURES = {"q1": (110, 180, 390, 400), "q2-a": (130, 560, 230, 760), "q2-b": (330, 560, 430, 760)}
SCALE = 2


def planets_png() -> bytes:
    """A made-up drawing: four planets of different sizes on a dark sky."""
    im = Image.new("RGB", (800, 420), (18, 24, 48))
    d = ImageDraw.Draw(im)
    for x, y in ((40, 60), (300, 30), (520, 380), (760, 90), (150, 350), (640, 200)):
        d.ellipse((x, y, x + 4, y + 4), fill=(230, 230, 240))
    big = Image.new("RGB", (260, 260), (214, 160, 110))           # a big striped planet
    bd = ImageDraw.Draw(big)
    for y, c in ((60, (190, 130, 90)), (110, (230, 190, 150)), (160, (180, 120, 85)), (200, (220, 175, 130))):
        bd.rectangle((0, y, 260, y + 16), fill=c)
    mask = Image.new("L", (260, 260), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 259, 259), fill=255)
    im.paste(big, (40, 90), mask)
    d.ellipse((360, 140, 540, 320), fill=(222, 196, 130))          # a planet with a ring
    d.ellipse((320, 205, 580, 255), outline=(240, 225, 180), width=8)
    d.ellipse((610, 210, 690, 290), fill=(70, 130, 210))           # a small blue one
    d.ellipse((720, 235, 760, 275), fill=(200, 90, 60))            # a smaller red one
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def make_sheet(path: Path) -> None:
    S = SCALE
    im = Image.new("RGB", (595 * S, 842 * S), "white")
    d = ImageDraw.Draw(im)
    d.text((40 * S, 40 * S), "Quiz sheet", fill="black")
    d.text((40 * S, 150 * S), "1. How many resistors are in the circuit?", fill="black")
    x0, y0, x1, y1 = (v * S for v in SHEET_FIGURES["q1"])
    w = 4 * S
    ink = (30, 30, 30)
    d.rectangle((x0 + 20 * S, y0 + 30 * S, x1 - 20 * S, y1 - 30 * S), outline=ink, width=w)   # the wire loop
    bx = (x0 + x1) // 2                                                                       # battery, bottom
    d.rectangle((bx - 20 * S, y1 - 40 * S, bx + 20 * S, y1 - 20 * S), fill="white")
    d.line((bx - 8 * S, y1 - 50 * S, bx - 8 * S, y1 - 10 * S), fill=ink, width=w)
    d.line((bx + 8 * S, y1 - 40 * S, bx + 8 * S, y1 - 20 * S), fill=ink, width=w)

    def resistor(cx, cy, horizontal=True):
        pts = []
        for i in range(7):
            off = (-1) ** i * 8 * S if 0 < i < 6 else 0
            t = -30 * S + i * 10 * S
            pts.append((cx + t, cy + off) if horizontal else (cx + off, cy + t))
        if horizontal:
            d.rectangle((cx - 30 * S, cy - 5 * S, cx + 30 * S, cy + 5 * S), fill="white")
        else:
            d.rectangle((cx - 5 * S, cy - 30 * S, cx + 5 * S, cy + 30 * S), fill="white")
        d.line(pts, fill=(200, 40, 40), width=w)

    resistor((x0 + x1) // 2, y0 + 30 * S)
    resistor(x0 + 20 * S, (y0 + y1) // 2, horizontal=False)
    resistor(x1 - 20 * S, (y0 + y1) // 2, horizontal=False)
    d.text((40 * S, 520 * S), "2. Which bar shows the larger current?", fill="black")
    for key, height in (("q2-a", 90), ("q2-b", 170)):
        bx0, by0, bx1, by1 = (v * S for v in SHEET_FIGURES[key])
        d.rectangle((bx0 + 25 * S, by1 - 10 * S - height * S, bx1 - 25 * S, by1 - 10 * S), fill=(40, 90, 200))
        d.line((bx0 + 10 * S, by1 - 10 * S, bx1 - 10 * S, by1 - 10 * S), fill=ink, width=2 * S)
    d.text((40 * S, 780 * S), "3. Which parts are in the circuit? Tick all that apply.", fill="black")
    d.text((40 * S, 800 * S), "Answers: 1-C 2-B 3-A,B", fill="black")
    im.save(path, format="PDF", resolution=72 * S)


def fake_ai(lang: str):
    T = TEXT[lang]

    def call(text, attachments):
        time.sleep(0.3)
        if attachments:
            m = re.search(r"Page 1: .*?(\d+) x (\d+) pixels", text)
            h = int(m.group(2))
            s = h / 842
            embed = [{"path": f"figures/circuits/{k}.png", "page": 1, "box": [round(v * s) for v in box]}
                     for k, box in SHEET_FIGURES.items()]
            return {"summary": T["sheet_summary"], "proposal_yaml": T["sheet_yaml"], "embed": embed}
        if "Mode: modify" in text:
            return {"summary": T["changed_summary"], "proposal_yaml": T["changed_yaml"], "embed": []}
        return {"summary": T["sheet_summary"], "proposal_yaml": T["sheet_yaml"], "embed": []}

    call.supports_attachments = True
    return call


AI = {"available": ["claude"]}


async def fake_detect(env, api=None):
    available = list(AI["available"])
    missing = [n for n in ("claude", "antigravity", "codex", "anthropic") if n not in available]
    return AiStatus(chosen=available[0] if available else "none", available=available, missing=missing)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def seed_runs(data: Path, lang: str) -> None:
    """Two older classes in the results folder, written by the core's real engine: one with its report, one that
    did not stop (as after a power cut)."""
    from simple_ars.questions import load_questions
    from simple_ars.state import Engine
    from simple_ars.storage import RunStorage

    title = list(stems_titles(lang))[0]
    runs = data / "runs"
    for name, stop in (("20261210-093000", True), ("20261203-140000", False)):
        qpath = runs.parent / f"{name}.yaml"
        qpath.write_text(f"title: {json.dumps(title, ensure_ascii=False)}\nlanguage: {'zh-TW' if lang == 'zh-TW' else 'en'}\nquestions:\n"
                         f"  - id: q1\n    type: choice\n    title: {json.dumps(title, ensure_ascii=False)}\n    options: [A, B, C]\n",
                         encoding="utf-8")
        qfile, _ = load_questions(qpath)
        storage = RunStorage(runs / name)
        e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=storage, question_file=str(qpath))
        e.public_url = "http://test.local"
        e.start()
        e.action("next", None)
        sid = e.session.id
        e.action("start", sid)
        e.vote(e.current, device_id="d1", session_id=sid, option=0)
        e.vote(e.current, device_id="d2", session_id=sid, option=2)
        e.action("stop", sid)
        if stop:
            e.shutdown()
        storage.close()
        if stop:
            (runs / name / f"ars_report_{name}.html").write_text("<p>report</p>", encoding="utf-8")


def stems_titles(lang: str):
    return [d["title"] for d in TEXT[lang]["sets"]]


def seed(store: SetStore, lang: str) -> dict[str, str]:
    """Make the sets; returns title -> stem."""
    stems = {}
    pic = planets_png()
    for data in TEXT[lang]["sets"]:
        data = json.loads(json.dumps(data))
        stem = store.create(data["title"], data["language"])
        for q in data["questions"]:
            if q.get("image") == "PLANETS":
                q["image"] = store.add_picture(stem, "planets.png", pic)
        store.save(stem, data)
        assert store.check(stem).ok, (stem, store.check(stem))
        stems[data["title"]] = stem
        time.sleep(0.05)
    for name, titles in TEXT[lang]["folders"].items():
        folder = setmoves.create_folder(store, "", name)
        for title in titles:
            store.create(title, lang, folder)
    return stems


# ---- masking ------------------------------------------------------------------------------------------------

def mask_text(text: str, hosts: list[str]) -> str:
    keys = set(re.findall(r"key=([A-Za-z0-9_\-]+)", text))
    for k in keys:
        text = text.replace(k, MASK)
    for h in hosts:
        text = text.replace(h, FAKE_HOST)
    return text


def lan_hosts() -> list[str]:
    hosts = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            hosts.append(s.getsockname()[0])
    except OSError:
        pass
    with_name = socket.gethostname()
    if with_name:
        hosts.append(with_name)
    return [h for h in hosts if h and h not in ("127.0.0.1",)]


DOM_MASK = """([mask, pairs]) => {
  const fix = (s) => {
    s = s.replace(/key=[A-Za-z0-9_\\-]+/g, "key=" + mask);
    for (const [from, to] of pairs) s = s.split(from).join(to);
    return s;
  };
  for (const input of document.querySelectorAll("input, textarea")) {
    input.value = fix(input.value);
    if (input.hasAttribute("value")) input.setAttribute("value", fix(input.getAttribute("value")));
  }
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) walk.currentNode.nodeValue = fix(walk.currentNode.nodeValue);
  for (const a of document.querySelectorAll("a[href]")) a.setAttribute("href", fix(a.getAttribute("href")));
}"""


def mask_dom(page, hosts: list[str], extra: list[list[str]] | None = None) -> None:
    """Replace presenter keys, this computer's address and the temporary data folder in what the page shows
    (the app keeps the real ones)."""
    page.evaluate(DOM_MASK, [MASK, [[h, FAKE_HOST] for h in hosts] + (extra or [])])


def install_masks(context, hosts: list[str]) -> None:
    def remote_qr(route):
        resp = route.fetch()
        body = resp.text()
        fake = segno.make(FAKE_REMOTE, error="m").svg_inline(scale=8, border=2, omitsize=True)
        body = re.sub(r'<div class="qr">.*?</svg>', '<div class="qr">' + fake, body, flags=re.S)
        route.fulfill(response=resp, body=mask_text(body, hosts))

    context.route("**/present/qr*", remote_qr)


def check_masked(page, hosts: list[str]) -> None:
    html = page.content() + "\n".join(page.eval_on_selector_all("input, textarea", "els => els.map(e => e.value)"))
    assert not re.search(r"key=(?!" + re.escape(MASK) + ")[A-Za-z0-9_\\-]{6,}", html), "a presenter key is visible"
    for h in hosts:
        assert h not in html, f"{h} is visible"


# ---- shots ------------------------------------------------------------------------------------------------

def save(img_bytes: bytes, path: Path) -> None:
    """Save as a palette PNG when that keeps it small; prints the size."""
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    out = io.BytesIO()
    im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(out, "PNG", optimize=True)
    data = out.getvalue()
    path.write_bytes(data)
    print(f"  {path.relative_to(ROOT)}  {im.width} x {im.height}  {len(data) // 1024} KB", flush=True)


def run_lang(lang: str, p) -> None:
    T = TEXT[lang]
    out = OUT[lang]
    out.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix=f"console-site-{lang}-"))
    data = scratch / "data"
    data.mkdir()
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    (data / "sets").mkdir()
    store = SetStore(data)
    stems = seed(store, lang)
    seed_runs(data, lang)
    AI["available"] = ["claude"]
    app = create_app(data, detect=fake_detect, proposals=Proposals(store, fake_ai(lang)), port=port)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            if httpx.get(base + "/api/healthz", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    r = httpx.post(base + "/api/settings", json={"ui_language": lang},
                   headers={"X-Console": "1"})
    assert r.status_code == 200, r.text
    hosts = lan_hosts()
    browser = p.chromium.launch(args=["--lang=zh-TW" if lang == "zh-TW" else "--lang=en-US"])
    real = str(data.resolve())
    shown = "~/Library/Application Support/simple-ars-console"
    context = browser.new_context(locale="zh-TW" if lang == "zh-TW" else "en-US",
                                  viewport={"width": 1280, "height": 860}, device_scale_factor=1)
    install_masks(context, hosts)
    page = context.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda e: problems.append(str(e)))

    def area(name: str) -> None:
        page.click(f'nav.tabs button[data-area="{name}"]')
        expect(page.locator("#area")).to_have_attribute("data-area", name)
        page.wait_for_timeout(300)

    def shot_page(name: str, height: int | None = None) -> None:
        page.mouse.move(0, 0)
        if height:
            page.set_viewport_size({"width": 1280, "height": height})
            page.wait_for_timeout(200)
        save(page.screenshot(full_page=height is None), out / f"console-{name}.png")
        page.set_viewport_size({"width": 1280, "height": 860})

    def shot_between(first, last, name: str, pad: int = 16, full_width: bool = False) -> None:
        """A full-page shot cut from the top of `first` to the bottom of `last` (page coordinates)."""
        page.mouse.move(0, 0)
        page.evaluate("scrollTo(0, 0)")  # a sticky bar is drawn where the scroll left it: keep it at the top
        page.wait_for_timeout(100)
        box = "e => { const r = e.getBoundingClientRect(); return [r.left, r.top + scrollY, r.right, r.bottom + scrollY]; }"
        a, b = first.evaluate(box), last.evaluate(box)
        x0 = 0 if full_width else max(0, min(a[0], b[0]) - pad)
        x1 = 1280 if full_width else min(1280, max(a[2], b[2]) + pad)
        clip = {"x": x0, "y": max(0, a[1] - pad), "width": x1 - x0, "height": b[3] - a[1] + 2 * pad}
        save(page.screenshot(full_page=True, clip=clip), out / f"console-{name}.png")

    def shot_of(locator, name: str) -> None:
        page.mouse.move(0, 0)
        locator.scroll_into_view_if_needed()
        save(locator.screenshot(), out / f"console-{name}.png")

    try:
        page.goto(base + "/")
        expect(page.locator("html")).to_have_attribute("lang", lang)
        area("sets")  # the console opens on Class
        expect(page.locator("#area .folder-row").first).to_be_visible()

        # Question sets
        shot_page("sets", height=760)

        # Write with AI: a quiz sheet with figures cut out
        sheet = scratch / "circuits-quiz.pdf"
        make_sheet(sheet)
        area("ai")
        page.set_input_files("#area [data-key=attachments]", str(sheet))
        page.fill("#ai-prompt", T["sheet_prompt"])
        shot_page("ai-write", height=760)
        page.click("#ai-send")
        pics = page.locator("#ai-preview img")
        expect(pics).to_have_count(3, timeout=30000)
        for i in range(3):
            expect(pics.nth(i)).to_have_js_property("complete", True)
        page.wait_for_timeout(300)
        shot_between(page.locator("#ai-decide"), page.locator("#ai-preview .preview-doc"), "ai-sheet", pad=0)  # the bar, then the set
        page.click("#ai-accept")
        expect(page.locator("#ai-proposal")).to_contain_text(T["sheet_yaml"].split("\n")[0][7:])

        # Set editor: a select-all question with its ticked answers, and an info page
        area("sets")
        page.locator(f'.set-row[data-stem="{stems[T["editor_set"]]}"] [data-act="edit"]').click()
        expect(page.locator("#editor-save")).to_be_visible()
        cards = page.locator(".question")
        for i in (2, 3):  # questions show as one line until opened
            toggle = cards.nth(i).locator(".q-toggle")
            if toggle.get_attribute("aria-expanded") != "true":
                toggle.click()
        expect(cards.nth(2).locator('input[data-key="multiple"]')).to_be_checked()
        page.wait_for_timeout(300)
        shot_between(cards.nth(2), cards.nth(3), "editor")
        page.click("#editor-back")

        # Settings: how the audience joins and AI (Quick Tunnel is the default)
        area("settings")
        expect(page.locator("#settings-ai")).to_be_visible()
        shot_of(page.locator("#settings-tunnel"), "settings-join")
        shot_of(page.locator("#settings-ai"), "settings-ai")

        # Class: Quick Tunnel with no cloudflared shows the download card; then same Wi-Fi for the class
        area("class")
        page.wait_for_timeout(500)
        if page.locator("#class-cloudflared").is_visible():
            shot_of(page.locator("#class-cloudflared"), "class-cloudflared")
        r = httpx.post(base + "/api/settings", json={"tunnel": "none"}, headers={"X-Console": "1"})
        assert r.status_code == 200, r.text
        page.reload()
        area("class")
        pick = stems[T["class_set"]]  # the set picker: search for the set's file name, click the set
        page.click("#class-set")
        page.fill("#class-set-search", pick.rsplit("/", 1)[-1])
        page.locator(f'#class-set-list [data-kind="set"][data-value="{pick}"]').click()
        page.wait_for_timeout(300)
        shot_of(page.locator("#class-main"), "class-start")
        page.click("#class-start")
        expect(page.locator("#class-running")).to_be_visible(timeout=90000)
        expect(page.locator("#link-audience input")).not_to_have_value("", timeout=30000)
        page.wait_for_timeout(1500)
        mask_dom(page, hosts)
        check_masked(page, hosts)
        shot_of(page.locator("#class-main"), "class-running")

        with context.expect_page() as info:
            page.click("#class-open-presenter")
        pres = info.value
        pres.wait_for_load_state()
        pres.get_by_role("button", name=re.compile("Next|下一")).first.click()
        pres.get_by_role("button", name=re.compile("Start|開始")).first.click()
        pres.wait_for_timeout(1500)
        pres.close()

        page.click("#class-stop")
        page.locator("#class-running .confirm button.danger").click()
        expect(page.locator("#class-results")).to_be_visible(timeout=180000)

        # Results: the class just finished
        area("results")
        expect(page.locator("#area .run-row").first).to_be_visible(timeout=30000)
        page.wait_for_timeout(300)
        shot_page("results", height=520)
        if problems:
            raise AssertionError("errors in the page: " + "; ".join(problems))
    finally:
        browser.close()
        app.state.console.classrun.shutdown()
        server.should_exit = True
        thread.join(timeout=10)


def main() -> int:
    with sync_playwright() as p:
        for lang in ("en", "zh-TW"):
            print(lang, flush=True)
            run_lang(lang, p)
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
