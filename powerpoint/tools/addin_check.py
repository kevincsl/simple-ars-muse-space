"""Browser check of the add-in page (powerpoint/site/addin/) with a stand-in for Office.js.

Serves powerpoint/site/ on a free port, answers the Office.js address with tools/office_stub.js, and starts a real
simple-ars run from the repo root (questions/sample.yaml, --no-tunnel, presenter key test1234, its run folder in a
temporary folder). Then, in Chromium and WebKit: taking a pasted link apart, Save (key on this computer only),
slide changes moving the run, the paste box in the slide show, the localhost warning on a Mac, the keyboard,
Traditional Chinese, "Ask at every slide show", and the Mac's visibility rule.

    uv run --directory powerpoint --with playwright python tools/addin_check.py
"""
import functools
import http.server
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

PP = Path(__file__).resolve().parents[1]
REPO = PP.parent
SITE = PP / "site"
STUB = PP / "tools" / "office_stub.js"
OFFICE_JS = "https://appsforoffice.microsoft.com/lib/1/hosted/office.js"
KEY = "test1234"
Q1, Q2, ELSEWHERE = "trucks-who-pays", "compas-95", "who-writes-rules"

results: list[bool] = []
requests_seen: set[str] = set()


def check(name: str, ok, extra: object = "") -> None:
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra and not ok else ""), flush=True)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---- simple-ars run and the site ----

def start_run(port: int, runs: Path) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")}
    env["SIMPLE_ARS_NO_UPDATE_CHECK"] = "1"
    proc = subprocess.Popen(
        ["uv", "run", "simple-ars", "questions/sample.yaml", "--no-tunnel", "--port", str(port),
         "--presenter-key", KEY, "--runs-dir", str(runs), "--no-browser", "--ai", "none", "--no-update-check"],
        cwd=str(REPO), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, start_new_session=True)
    assert proc.stdout is not None
    deadline = time.monotonic() + 120
    lines = []
    for line in proc.stdout:
        lines.append(line)
        if line.startswith("READY_JSON "):
            threading.Thread(target=lambda: [None for _ in proc.stdout], daemon=True).start()  # keep the pipe drained
            return proc
        if time.monotonic() > deadline:
            break
    proc.kill()
    raise SystemExit("simple-ars did not start:\n" + "".join(lines[-30:]))


def stop_run(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def serve_site(port: int) -> http.server.ThreadingHTTPServer:
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(SITE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class Run:
    def __init__(self, port: int, runs: Path):
        self.port, self.runs = port, runs
        self.base = f"http://127.0.0.1:{port}"

    def events(self) -> list[dict]:
        out = []
        for f in sorted(self.runs.glob("*/events.jsonl")):
            out += [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
        return out

    def mark(self) -> int:
        return len(self.events())

    def arrivals(self, since: int) -> list[str]:
        """The questions the run arrived at since the mark (a goto that moves the run starts or brings back a round)."""
        return [e["question_id"] for e in self.events()[since:] if e["type"] in ("session_started", "session_returned")]

    def wait_arrivals(self, since: int, n: int, timeout: float = 8) -> list[str]:
        end = time.monotonic() + timeout
        while time.monotonic() < end and len(self.arrivals(since)) < n:
            time.sleep(0.2)
        return self.arrivals(since)

    def index(self) -> int:
        """The run's place: -1 is the title page."""
        req = urllib.request.Request(self.base + "/api/presenter/state", headers={"X-ARS-Key": KEY})
        return json.loads(urllib.request.urlopen(req, timeout=5).read())["current_index"]

    def goto(self, q: str) -> None:
        req = urllib.request.Request(self.base + "/api/presenter/action", method="POST",
                                     data=json.dumps({"action": "goto", "question": q}).encode(),
                                     headers={"Content-Type": "application/json", "X-ARS-Key": KEY})
        urllib.request.urlopen(req, timeout=5).read()
        time.sleep(0.3)


# ---- Pages ----

class Boxes:
    """Browser contexts with the stand-in Office.js; each page is one add-in box on its own slide."""

    def __init__(self, browser, site: str):
        self.browser, self.site = browser, site
        self.url = site + "/addin/index.html"

    def context(self, store: dict | None = None):
        ctx = self.browser.new_context(viewport={"width": 960, "height": 540})
        ctx.route(OFFICE_JS, lambda r: r.fulfill(path=str(STUB), content_type="text/javascript"))
        ctx.on("request", lambda r: requests_seen.add(r.url))
        if store:
            pg = ctx.new_page()
            pg.goto(self.site + "/manifest.xml")
            pg.evaluate("(s) => { for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v); }", store)
            pg.close()
        return ctx

    def box(self, ctx, **cfg):
        pg = ctx.new_page()
        pg.add_init_script("window.__officeConfig = " + json.dumps(cfg) + ";")
        pg.goto(self.url)
        pg.wait_for_function("() => document.getElementById('save').textContent !== ''")
        pg.wait_for_timeout(300)
        return pg


def frame_src(pg) -> str:
    return pg.evaluate("document.getElementById('frame').src")


def frame_shown(pg) -> bool:
    return pg.evaluate("getComputedStyle(document.getElementById('frame')).display !== 'none'")


def shown(pg, sel: str) -> bool:
    return pg.is_visible(sel)


def ls(pg, key: str):
    return pg.evaluate("(k) => localStorage.getItem(k)", key)


def save_qid(pg, qid: str) -> None:
    pg.fill("#qid", qid)
    pg.click("#save")
    pg.wait_for_timeout(300)


def set_all(pages, js: str) -> None:
    for pg in pages:
        pg.evaluate(js)


def wait(pg, js: str, timeout: int = 8000) -> bool:
    try:
        pg.wait_for_function(js, timeout=timeout)
        return True
    except Exception:
        return False


def clipboard_paste(pg, sel: str, text: str) -> None:
    """A paste event that carries the text, as Ctrl+V or Cmd+V sends it (the caret at the end of the box)."""
    pg.focus(sel)
    pg.evaluate("""([sel, text]) => {
        const el = document.querySelector(sel);
        el.setSelectionRange(el.value.length, el.value.length);
        const dt = new DataTransfer();
        dt.setData('text/plain', text);
        const e = new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true});
        if (el.dispatchEvent(e)) el.value += text;  // what the browser would do if the page let it
    }""", [sel, text])
    pg.wait_for_timeout(200)


def set_visibility(pg, state: str) -> None:
    pg.evaluate("""(s) => {
        Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => s});
        Object.defineProperty(document, 'hidden', {configurable: true, get: () => s === 'hidden'});
        document.dispatchEvent(new Event('visibilitychange'));
    }""", state)


# ---- Checks ----

def run_checks(name: str, boxes: Boxes, run: Run, closed_port: int) -> None:
    p = lambda s: f"{name}: {s}"
    origin = run.base
    link = f"{origin}/present?key={KEY}"
    kept = {"simple_ars_address": origin, "simple_ars_presenter_key": KEY}

    # 1. takeApartLink, keyProblem, screenUrl
    ctx = boxes.context()
    pg = boxes.box(ctx)
    got = pg.evaluate("""async () => {
        const m = await import('./addin.js');
        const cases = ['https://x.example/present?key=abc1&q=ai-dividend',
          'Presenter Remote: https://x.example/present?key=abc1&q=ai-dividend (open it)',
          'https://x.example/present?key=abc1&q=ai-dividend   ',
          'https://x.example/present?key=abc1&q=ai-dividend#frag',
          'https://x.example/present?key=a%2Bb&q=ai-dividend',
          'no link here',
          '講者連結：https://x.example/present?key=abcd1234。',
          '講者連結 https://x.example/present?key=abcd1234，請貼上',
          '(see https://x.example/present?key=abcd1234).',
          'Link: https://x.example/present?key=abcd1234&q=ai-dividend.'];
        return {links: cases.map(m.takeApartLink),
          keys: ['abc', 'abcd', 'ab cd', 'abcdé', 'x'.repeat(201)].map(m.keyProblem),
          urls: [m.screenUrl('https://x.example/', 'a+b', 'q1'), m.screenUrl('https://x.example/present?key=z', '', ''),
                 m.screenUrl('', 'k', 'q'), m.screenUrl('https://x.example', 'k', 'q1', true),
                 m.screenUrl('https://x.example', 'k', '', true)]};
    }""")
    want = {"origin": "https://x.example", "key": "abc1", "q": "ai-dividend"}
    check(p("1 takeApartLink: link, text around it, trailing spaces, #frag"), got["links"][:4] == [want] * 4, got["links"])
    more = pg.evaluate("""async (l) => { const m = await import('./addin.js'); return l.map(m.takeApartLink); }""", [
        "Audience: https://a.example/\nPresenter:  http://localhost:8000/present?key=abcd1234\n"
        "Presenter Remote:  https://a.example/present?key=abcd1234\nPresenter Remote QR: http://localhost:8000/present/qr?key=abcd1234",
        "a.example/present?key=abcd1234", "localhost:8000/present?key=abcd1234", "HTTPS://a.example/present?key=abcd1234", "a key/with"])
    check(p("1 takeApartLink: several terminal lines, no https://, capitals"),
          [(m["origin"], m["key"]) for m in more] == [("https://a.example", "abcd1234"), ("https://a.example", "abcd1234"),
           ("http://localhost:8000", "abcd1234"), ("https://a.example", "abcd1234"), (None, None)], more)
    check(p("1 takeApartLink: key=a%2Bb is a+b"), got["links"][4] == {**want, "key": "a+b"}, got["links"][4])
    check(p("1 takeApartLink: no link, all null"), got["links"][5] == {"origin": None, "key": None, "q": None})
    punct = {"origin": "https://x.example", "key": "abcd1234", "q": None}
    check(p("1 takeApartLink: full-width 。 ， and ASCII ). after the link"), got["links"][6:9] == [punct] * 3,
          got["links"][6:9])
    check(p("1 takeApartLink: a full stop after q="), got["links"][9] == {**want, "key": "abcd1234"}, got["links"][9])
    check(p("1 keyProblem follows the core's rule"),
          got["keys"] == ["length", None, "no_spaces", "characters", "length"], got["keys"])
    check(p("1 screenUrl"), got["urls"] == ["https://x.example/present?key=a%2Bb&q=q1", "https://x.example/present", "",
                                          "https://x.example/present?key=k&q=q1&nav=off",
                                          "https://x.example/present?key=k&nav=off"],
          got["urls"])

    # 2. Paste into the address box
    before_settings = pg.evaluate("JSON.stringify(__office.settings)")
    pg.fill("#addr", f"see {link}&q={Q1} here")
    pg.dispatch_event("#addr", "paste")
    pg.wait_for_timeout(200)
    check(p("2 paste: the key box gets the key, masked"),
          pg.get_attribute("#pin", "type") == "password" and pg.input_value("#pin") == KEY)
    check(p("2 paste: the address becomes the origin"), pg.input_value("#addr") == origin, pg.input_value("#addr"))
    check(p("2 paste: the empty question id is filled"), pg.input_value("#qid") == Q1)
    check(p("2 paste: nothing kept until Save"),
          pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('simple_ars')).length") == 0
          and pg.evaluate("JSON.stringify(__office.settings)") == before_settings)

    # 3. Save
    pg.click("#save")
    pg.wait_for_timeout(400)
    check(p("3 Save: the key is kept in localStorage"), ls(pg, "simple_ars_presenter_key") == KEY)
    st = pg.evaluate("__office.settings")
    check(p("3 Save: the slide keeps only qid and slide"), sorted(st) == ["qid", "slide"] and st["qid"] == Q1, st)
    check(p("3 Save: the key box is emptied and says the key is kept"),
          pg.input_value("#pin") == "" and "kept" in (pg.get_attribute("#pin", "placeholder") or ""))
    pg.reload()
    pg.wait_for_timeout(500)
    visible_text = pg.evaluate("""() => document.body.innerText + ' ' +
        [...document.querySelectorAll('input')].map(i => i.value + ' ' + i.placeholder).join(' ')""")
    check(p("3 reload: the key appears nowhere on the page"), KEY not in visible_text)
    check(p("3 reload: the question id comes back from the slide"), pg.input_value("#qid") == Q1)
    ctx.close()

    # 3b. Hide Previous and Next: kept with this slide only; the screen then has no such buttons
    ctx = boxes.context(kept)
    b1 = boxes.box(ctx, platform="PC", slideId=1)
    b2 = boxes.box(ctx, platform="PC", slideId=1)
    save_qid(b2, Q2)
    check(p("3b a new box shows the buttons (not ticked)"), not b1.is_checked("#navoff"))
    b1.check("#navoff")
    save_qid(b1, Q2)
    st = b1.evaluate("__office.settings")
    check(p("3b Save: the slide keeps nav: off"), st.get("nav") == "off" and st.get("qid") == Q2, st)
    b1.reload()
    b1.wait_for_timeout(500)
    check(p("3b reload: the tick comes back from the slide"), b1.is_checked("#navoff"))
    nav_btns = "() => document.querySelectorAll('.foot .l .btn, .foot .r .btn').length"
    for pg, n in ((b1, 0), (b2, 2)):
        pg.evaluate("__office.setView('read')")
        pg.wait_for_function("() => (document.querySelector('#frame').dataset.src || '') !== ''", timeout=8000)
        fr = pg.query_selector("#frame").content_frame()
        fr.wait_for_selector(".foot .btn", timeout=10000)
        pg.wait_for_timeout(500)
        check(p(f"3b the slide show has {n} Previous/Next buttons"), fr.evaluate(nav_btns) == n, fr.evaluate(nav_btns))
    b1.evaluate("__office.setView('edit')")
    b1.wait_for_timeout(300)
    b1.uncheck("#navoff")
    save_qid(b1, Q2)
    check(p("3b unticked: nav is taken out of the slide"), "nav" not in b1.evaluate("__office.settings"))
    ctx.close()

    # 4. Two boxes, slide changes in the show (Windows: slide tracking)
    ctx = boxes.context(kept)
    b1 = boxes.box(ctx, platform="PC", slideId=1)
    b2 = boxes.box(ctx, platform="PC", slideId=2)
    save_qid(b1, Q1)
    save_qid(b2, Q2)
    run.goto(ELSEWHERE)
    m = run.mark()
    set_all([b1, b2], "__office.setSlide(1)")
    set_all([b1, b2], "__office.setView('read')")
    order_ok = True
    for i, (slide, cur, other, q) in enumerate([(1, b1, b2, Q1), (2, b2, b1, Q2), (1, b1, b2, Q1), (2, b2, b1, Q2)]):
        if i:
            set_all([b1, b2], f"__office.setSlide({slide})")
        got = run.wait_arrivals(m, i + 1)
        ok = (wait(cur, f"document.getElementById('frame').src.includes('q={q}')", 6000)
              and frame_src(other) == "about:blank")
        order_ok = order_ok and ok
        check(p(f"4 slide {slide}: its frame loads, the other is about:blank"), ok,
              (frame_src(cur), frame_src(other)))
    time.sleep(1.5)
    got = run.arrivals(m)
    check(p("4 the run arrives at each slide's question once, in order"), got == [Q1, Q2, Q1, Q2], got)
    ctx.close()

    # 5. Paste box in the show
    ctx = boxes.context()
    b1 = boxes.box(ctx, platform="PC", slideId=1)
    b2 = boxes.box(ctx, platform="PC", slideId=2)
    save_qid(b1, Q1)
    save_qid(b2, Q2)
    run.goto(ELSEWHERE)
    set_all([b1, b2], "__office.setSlide(1)")
    set_all([b1, b2], "__office.setView('read')")
    check(p("5 no address: the paste box, no frame"),
          wait(b1, "document.getElementById('paste').style.display === 'flex'") and not frame_shown(b1)
          and "Paste this class" in b1.inner_text("#paste"))
    m = run.mark()
    b1.click("#pastebox")
    b1.type("#pastebox", link, delay=15)
    b1.wait_for_timeout(700)
    check(p("5 focus stays in the paste box while typing"), b1.evaluate("document.activeElement.id") == "pastebox")
    b1.press("#pastebox", "Enter")
    ok = wait(b1, f"document.getElementById('frame').src.includes('q={Q1}')") and not shown(b1, "#paste")
    check(p("5 Enter: box 1 shows its question"), ok and run.wait_arrivals(m, 1) == [Q1], run.arrivals(m))
    check(p("5 the address and key are kept"),
          ls(b1, "simple_ars_address") == origin and ls(b1, "simple_ars_presenter_key") == KEY)
    set_all([b1, b2], "__office.setSlide(2)")
    ok = wait(b2, f"document.getElementById('frame').src.includes('q={Q2}')") and not shown(b2, "#paste")
    check(p("5 box 2 shows its question with no paste"), ok and run.wait_arrivals(m, 2) == [Q1, Q2], run.arrivals(m))
    ctx.close()

    ctx = boxes.context({"simple_ars_address": f"http://127.0.0.1:{closed_port}", "simple_ars_presenter_key": KEY})
    b1 = boxes.box(ctx, platform="PC", slideId=1)
    save_qid(b1, Q1)
    b1.evaluate("__office.setView('read')")
    ok = wait(b1, "document.getElementById('paste').style.display === 'flex'", 8000)
    check(p("5 closed port: the paste box says the address does not answer, no frame"),
          ok and "does not answer" in b1.inner_text("#pastewhy") and not frame_shown(b1), b1.inner_text("#pastewhy"))
    check(p("5 closed port: the paste box is left empty"), b1.input_value("#pastebox") == "", b1.input_value("#pastebox"))
    ctx.close()

    # 6. http://localhost on a Mac
    for platform, want_warning in (("Mac", True), ("PC", False)):
        ctx = boxes.context()
        pg = boxes.box(ctx, platform=platform, slideId=1)
        pg.fill("#addr", f"http://localhost:{run.port}/present?key={KEY}")
        pg.dispatch_event("#addr", "paste")
        pg.wait_for_timeout(200)
        in_settings = "localhost" in pg.inner_text("#msg")
        pg.click("#preview")
        pg.wait_for_selector("#paste", state="visible")
        pg.fill("#pastebox", f"http://localhost:{run.port}/present?key={KEY}")
        pg.dispatch_event("#pastebox", "paste")
        pg.wait_for_timeout(200)
        in_paste = "localhost" in pg.inner_text("#pastemsg")
        check(p(f"6 {platform}: localhost warning {'shown' if want_warning else 'not shown'}"),
              in_settings == want_warning and in_paste == want_warning, (in_settings, in_paste))
        ctx.close()

    # 7. Keyboard
    ctx = boxes.context(kept)
    pg = boxes.box(ctx, platform="PC", slideId=1)
    save_qid(pg, Q1)
    pg.evaluate("__office.setView('read')")
    wait(pg, f"document.getElementById('frame').src.includes('q={Q1}')")
    pg.wait_for_timeout(500)
    pg.evaluate("document.getElementById('frame').focus()")
    in_frame = pg.evaluate("document.activeElement.id") == "frame"
    pg.wait_for_timeout(600)
    check(p("7 focus in the frame comes back to the page within 600 ms"),
          in_frame and pg.evaluate("document.activeElement.id") == "catcher", pg.evaluate("document.activeElement.id"))
    pg.keyboard.press("ArrowRight")
    pg.wait_for_timeout(100)
    check(p("7 ArrowRight: one Next"), pg.evaluate("__office.goto") == ["next"], pg.evaluate("__office.goto"))
    pg.keyboard.press("ArrowLeft")
    pg.wait_for_timeout(100)
    check(p("7 ArrowLeft: one Previous"), pg.evaluate("__office.goto") == ["next", "previous"])
    pg.evaluate("window.__loads = 0; document.getElementById('frame').addEventListener('load', () => window.__loads++)")
    pg.keyboard.press("r")
    check(p("7 R: the frame is loaded again"), wait(pg, "window.__loads === 1", 5000))
    for button in ("#redraw", "#back"):
        pg.focus(button)
        before = len(pg.evaluate("__office.goto"))
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(100)
        if button == "#redraw":
            check(p("7 Enter after the Redraw button: one Next"), pg.evaluate("__office.goto")[before:] == ["next"],
                  pg.evaluate("__office.goto"))
    check(p("7 Enter after the Settings button: one Next, still the show"),
          pg.evaluate("__office.goto")[-1:] == ["next"] and frame_shown(pg))
    ctx.close()

    # 8. Traditional Chinese
    ctx = boxes.context()
    pg = boxes.box(ctx, platform="PC", displayLanguage="zh-TW")
    check(p("8 zh-TW: Save says 儲存這張投影片"), pg.inner_text("#save") == "儲存這張投影片", pg.inner_text("#save"))
    ctx.close()

    # 9. Address kept, no key
    ctx = boxes.context({"simple_ars_address": origin})
    pg = boxes.box(ctx, platform="PC", slideId=1)
    save_qid(pg, Q1)
    pg.evaluate("__office.setView('read')")
    ok = wait(pg, "document.getElementById('paste').style.display === 'flex'")
    check(p("9 no key: the paste box with the address filled in"), ok and pg.input_value("#pastebox") == origin)
    clipboard_paste(pg, "#pastebox", f"see {link} here")
    check(p("9 a link pasted into the filled-in paste box replaces the address"),
          pg.input_value("#pastebox") == origin and pg.input_value("#pastekey") == KEY, pg.input_value("#pastebox"))
    pg.fill("#pastebox", origin)
    pg.fill("#pastekey", "")
    pg.click("#pasteuse")
    check(p("9 Use without a key: No key message"), "No key" in pg.inner_text("#pastemsg"), pg.inner_text("#pastemsg"))
    pg.fill("#pastekey", KEY)
    pg.press("#pastekey", "Enter")
    ok = wait(pg, f"document.getElementById('frame').src.includes('q={Q1}')") and not shown(pg, "#paste")
    check(p("9 key typed: kept, the screen shows"), ok and ls(pg, "simple_ars_presenter_key") == KEY)
    ctx.close()

    # 9b. A whole link in a key field gives its key, and a filled-in address stays
    ctx = boxes.context({"simple_ars_address": origin})
    pg = boxes.box(ctx, platform="PC", slideId=1)
    save_qid(pg, Q1)
    other = f"http://localhost:1/present?key={KEY}"
    pg.fill("#pin", other)
    pg.click("#save")
    pg.wait_for_timeout(300)
    check(p("9b settings: a link typed as the key keeps only its key"),
          ls(pg, "simple_ars_presenter_key") == KEY and ls(pg, "simple_ars_address") == origin, ls(pg, "simple_ars_presenter_key"))
    ctx.close()
    ctx = boxes.context({"simple_ars_address": origin})
    pg = boxes.box(ctx, platform="PC", slideId=1)
    save_qid(pg, Q1)
    pg.evaluate("__office.setView('read')")
    wait(pg, "document.getElementById('paste').style.display === 'flex'")
    clipboard_paste(pg, "#pastekey", f"{origin}/present")
    pg.click("#pasteuse")
    check(p("9b show: a link without a key says No key"), "No key" in pg.inner_text("#pastemsg"), pg.inner_text("#pastemsg"))
    clipboard_paste(pg, "#pastekey", other)
    check(p("9b show: a link pasted as the key gives its key, the address stays"),
          pg.input_value("#pastekey") == KEY and pg.input_value("#pastebox") == origin, pg.input_value("#pastebox"))
    pg.press("#pastekey", "Enter")
    ok = wait(pg, f"document.getElementById('frame').src.includes('q={Q1}')") and not shown(pg, "#paste")
    check(p("9b show: the screen shows and the key is kept"), ok and ls(pg, "simple_ars_presenter_key") == KEY)
    ctx.close()

    # 9c. The kept key is refused (simple-ars was restarted): the add-in's own box asks once, for every slide
    ctx = boxes.context({"simple_ars_address": origin, "simple_ars_presenter_key": "last-class"})
    b1 = boxes.box(ctx, platform="PC", slideId=1)
    save_qid(b1, Q1)
    b1.evaluate("__office.setView('read')")
    ok = wait(b1, "document.getElementById('paste').style.display === 'flex'")
    check(p("9c refused key: the paste box says there is a new key, the address filled in"),
          ok and "new presenter key" in b1.inner_text("#pastewhy") and b1.input_value("#pastebox") == origin
          and "kept" not in (b1.get_attribute("#pastekey", "placeholder") or ""), b1.inner_text("#pastewhy"))
    b1.click("#pasteuse")
    check(p("9c Use without a new key: No key"), shown(b1, "#paste") and "No key" in b1.inner_text("#pastemsg"))
    clipboard_paste(b1, "#pastebox", link)
    b1.press("#pastebox", "Enter")
    ok = wait(b1, f"document.getElementById('frame').src.includes('key={KEY}')") and not shown(b1, "#paste")
    b1.wait_for_timeout(1500)
    check(p("9c the new link: the screen shows and stays"), ok and not shown(b1, "#paste") and frame_shown(b1))
    b2 = boxes.box(ctx, platform="PC", slideId=2)
    save_qid(b2, Q2)
    b2.evaluate("__office.setView('read')")
    ok = wait(b2, f"document.getElementById('frame').src.includes('key={KEY}')")
    b2.wait_for_timeout(1500)
    check(p("9c the next slide does not ask again"), ok and not shown(b2, "#paste") and frame_shown(b2))
    ctx.close()

    # 10. Ask at every slide show (two boxes on screen at once)
    ctx = boxes.context({**kept, "simple_ars_ask_each_show": "1"})
    b1 = boxes.box(ctx, platform="PC", slideId=None)
    b2 = boxes.box(ctx, platform="PC", slideId=None)
    check(p("10 the tick box shows the kept choice"), b1.is_checked("#askeach"))
    set_all([b1, b2], "__office.setView('read')")
    ok = all(wait(b, "document.getElementById('paste').style.display === 'flex'") for b in (b1, b2))
    check(p("10 the show asks, with the kept address filled in"),
          ok and b1.input_value("#pastebox") == origin and "Check the presenter link" in b1.inner_text("#pastewhy"))
    b1.press("#pastebox", "Enter")
    ok = all(wait(b, "document.getElementById('frame').src.startsWith(" + json.dumps(origin) + ")") for b in (b1, b2))
    check(p("10 Enter: both boxes show their screens"), ok and not shown(b1, "#paste") and not shown(b2, "#paste"))
    b2.wait_for_timeout(500)
    b2.evaluate("window.__loads = 0; document.getElementById('frame').addEventListener('load', () => window.__loads++)")
    b1.evaluate("localStorage.setItem('simple_ars_show_ok', ''); localStorage.setItem('simple_ars_show_ok', '1')")
    b2.wait_for_timeout(1500)
    check(p("10 storage events with the same screen address do not reload a loaded box"),
          b2.evaluate("window.__loads") == 0, b2.evaluate("window.__loads"))
    set_all([b1, b2], "__office.setView('edit')")
    b1.wait_for_timeout(300)
    set_all([b1, b2], "__office.setView('read')")
    ok = all(wait(b, "document.getElementById('paste').style.display === 'flex'") for b in (b1, b2))
    check(p("10 the next show asks again"), ok)
    ctx.close()

    # 11. Save with an empty address box
    ctx = boxes.context(kept)
    pg = boxes.box(ctx, platform="PC", slideId=1)
    clipboard_paste(pg, "#addr", f"https://other.example/present?key={KEY}")
    check(p("11 a link pasted into the filled-in address box replaces it"),
          pg.input_value("#addr") == "https://other.example", pg.input_value("#addr"))
    pg.fill("#addr", "")
    pg.fill("#pin", "")
    pg.click("#save")
    pg.wait_for_timeout(300)
    check(p("11 Save with an empty address box keeps the kept address"), ls(pg, "simple_ars_address") == origin)
    ctx.close()

    # 12. Mac: no slide tracking; visibility loads and unloads
    ctx = boxes.context(kept)
    pg = boxes.box(ctx, platform="Mac", slideId=1)
    save_qid(pg, Q1)
    run.goto(ELSEWHERE)
    m = run.mark()
    pg.evaluate("__office.setView('read')")
    ok = wait(pg, f"document.getElementById('frame').src.includes('q={Q1}')")
    check(p("12 Mac: the show loads the screen"), ok and run.wait_arrivals(m, 1) == [Q1], run.arrivals(m))
    src = frame_src(pg)
    pg.evaluate("__office.setSlide(5)")
    pg.wait_for_timeout(1500)
    check(p("12 Mac: setSlide changes nothing"), frame_src(pg) == src and frame_shown(pg))
    set_visibility(pg, "hidden")
    pg.wait_for_timeout(200)
    check(p("12 Mac: hidden unloads the frame"), frame_src(pg) == "about:blank")
    run.goto(Q2)
    m = run.mark()
    set_visibility(pg, "visible")
    ok = wait(pg, f"document.getElementById('frame').src.includes('q={Q1}')")
    run.wait_arrivals(m, 1)
    time.sleep(1.5)
    check(p("12 Mac: visible loads it fresh, the run gets one goto"), ok and run.arrivals(m) == [Q1], run.arrivals(m))
    ctx.close()
    print(p("12 PC: slide tracking is check 4 (platform PC)"))

    # 12b. A hidden box waits: a storage event does not load its frame; becoming visible does
    ctx = boxes.context(kept)
    pg = boxes.box(ctx, platform="Mac", slideId=1)
    save_qid(pg, Q1)
    pg.evaluate("__office.setView('read')")
    wait(pg, f"document.getElementById('frame').src.includes('q={Q1}')")
    set_visibility(pg, "hidden")
    pg.wait_for_timeout(200)
    other = ctx.new_page()
    other.goto(boxes.site + "/manifest.xml")
    other.evaluate("localStorage.setItem('simple_ars_show_ok', ''); localStorage.setItem('simple_ars_show_ok', '1')")
    pg.wait_for_timeout(1000)
    check(p("12b hidden: a storage event does not load the frame"), frame_src(pg) == "about:blank", frame_src(pg))
    set_visibility(pg, "visible")
    check(p("12b visible: the frame loads"), wait(pg, f"document.getElementById('frame').src.includes('q={Q1}')"))
    ctx.close()

    # 12c. Slide keys only in the show: in edit view with focus on Save, ArrowDown moves nothing
    ctx = boxes.context(kept)
    pg = boxes.box(ctx, platform="PC", slideId=1)
    pg.focus("#save")
    pg.keyboard.press("ArrowDown")
    pg.wait_for_timeout(100)
    check(p("12c edit view: ArrowDown on Save makes no goToByIdAsync call"), pg.evaluate("__office.goto") == [],
          pg.evaluate("__office.goto"))
    pg.click("#preview")
    wait(pg, "document.getElementById('frame').style.display === 'block'")
    pg.evaluate("document.getElementById('catcher').focus()")
    pg.keyboard.press("ArrowRight")
    pg.wait_for_timeout(100)
    check(p("12c edit view, Show screen now: the screen shows, keys do nothing"),
          frame_shown(pg) and pg.evaluate("__office.goto") == [], pg.evaluate("__office.goto"))
    ctx.close()

    # 12d. Settings left in the slide by the test add-in (key, addr) are taken out on load
    ctx = boxes.context()
    pg = boxes.box(ctx, platform="PC", slideId=1,
                   settings={"key": "old-key-1", "addr": "https://old.example", "qid": Q1, "slide": 1})
    pg.wait_for_timeout(300)
    st = pg.evaluate("__office.settings")
    check(p("12d old key and addr are taken out of the slide, qid stays"),
          "key" not in st and "addr" not in st and st.get("qid") == Q1, st)
    ctx.close()

    # 13. The title hint
    ctx = boxes.context()
    pg = boxes.box(ctx)
    hint = pg.inner_text("#qidhint")
    check(p("13 the Question id hint names title and no version"), "title" in hint and "simple-ars 2" not in hint, hint)
    ctx.close()

    # 14. A box with the question id title: its slide coming up brings the run back to the title page
    ctx = boxes.context(kept)
    b1 = boxes.box(ctx, platform="PC", slideId=1)
    b2 = boxes.box(ctx, platform="PC", slideId=2)
    save_qid(b1, Q1)
    save_qid(b2, "title")
    run.goto(ELSEWHERE)
    set_all([b1, b2], "__office.setSlide(1)")
    set_all([b1, b2], "__office.setView('read')")
    ok = wait(b1, f"document.getElementById('frame').src.includes('q={Q1}')")
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline and run.index() < 0:
        time.sleep(0.2)
    check(p("14 slide 1: the run is on a question"), ok and run.index() >= 0, run.index())
    set_all([b1, b2], "__office.setSlide(2)")
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline and run.index() != -1:
        time.sleep(0.2)
    check(p("14 a box with the id title: its slide brings the run back to the title page"), run.index() == -1,
          run.index())
    ctx.close()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="addin_check_"))
    run_port, site_port, closed_port = free_port(), free_port(), free_port()
    proc = start_run(run_port, tmp / "runs")
    srv = serve_site(site_port)
    site = f"http://127.0.0.1:{site_port}"
    run = Run(run_port, tmp / "runs")
    try:
        with sync_playwright() as pw:
            for name in ("chromium", "webkit"):
                browser = getattr(pw, name).launch()
                try:
                    run_checks(name, Boxes(browser, site), run, closed_port)
                finally:
                    browser.close()
    finally:
        srv.shutdown()
        stop_run(proc)
    allowed = (site + "/", run.base + "/", f"http://127.0.0.1:{closed_port}/", OFFICE_JS, "about:blank")
    others = sorted(u for u in requests_seen if not u.startswith(allowed))
    check("the page asks nothing of any other address", not others, others[:5])
    failed = results.count(False)
    print(f"\n{len(results) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
