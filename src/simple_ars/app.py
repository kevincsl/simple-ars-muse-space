"""FastAPI app: pages and JSON API (design-plan §6)."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import html
import json
import re
import secrets
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from .grouping import MAX_FAILURES
from .i18n import ui_strings
from .identity import client_ip, is_https, new_device_id, read_device, set_device_cookie
from .keyguard import VISITOR_COOKIE, KeyGuard, visitor_of
from .pictures import PagePictures, PictureStore
from .preload import PreloadTracker, next_key
from .qr import qr_svg
from .signals import SignalHub
from .state import ActionError, Engine, VoteError
from .theme import theme_css

STATIC = Path(__file__).parent / "static"
NO_STORE = {"Cache-Control": "no-store"}
ECHO_RE = re.compile(r"[A-Za-z0-9]{8,32}")  # /healthz?echo= answers only plain words like this
NONCE_RE = re.compile(r"[A-Za-z0-9_-]{8,64}")  # POST /api/echo: the nonce a self-test sends
ECHO_BODY_LIMIT = 256
VOTE_BODY_LIMIT = 2048
PRESENTER_COOKIE = "ars_pk"
LOGO_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
              ".svg": "image/svg+xml"}
SVG_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
IMMUTABLE = "public, max-age=31536000, immutable"


class RevalidatedStatic(StaticFiles):
    """The pages' own scripts and styles: browsers check them (a 304 when unchanged) before using a saved copy, so a
    newer simple-ars never runs with an older present.js left in the browser's cache."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response
PRIVATE_IMMUTABLE = "private, max-age=31536000, immutable"  # info-page pictures: presenter only
STYLESHEET_LINK = re.compile(r'<link rel="stylesheet" href="/static/[a-z]+\.css">')
SITE_URL = "https://samsonchen.github.io/simple-ars/"  # the phone pages' credit link; zh-TW files get zh-tw/


STATIC_LINK = re.compile(r'(?<=")/static/([a-z]+\.(?:js|css))(?=")')
_static_digests: dict[tuple[str, int, int], str] = {}


def with_versions(html: str) -> str:
    """The page with a `?v=<content hash>` on its scripts and styles. `no-cache` is not enough: Cloudflare replaces it
    with "keep for 4 hours" on a presenter's own domain, so after an update browsers would run the old script. The
    pages themselves are never cached."""
    def versioned(m: re.Match) -> str:
        path = STATIC / m.group(1)
        stat = path.stat()
        key = (m.group(1), stat.st_mtime_ns, stat.st_size)
        if key not in _static_digests:
            _static_digests[key] = hashlib.sha256(path.read_bytes()).hexdigest()[:10]
        return f"{m.group(0)}?v={_static_digests[key]}"
    return STATIC_LINK.sub(versioned, html)


def app_version() -> str:
    """The installed simple-ars version, e.g. "1.5.0"."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("simple-ars")
    except PackageNotFoundError:
        return "unknown"


def me(engine: Engine, device: str | None) -> dict | None:
    """The guest's own name for their phone; None in anonymous runs or before they set one."""
    if not engine.named or device is None:
        return None
    guest = engine.players.guests.get(device)
    if guest is None:
        return None
    return {"name": guest.name, "rejected": guest.check == "rejected", "can_change": engine.can_change_name(device)}


def with_rich(qf, d: dict) -> dict:
    """In `math: true` files, add `<key>_rich` (text and formula segments) next to `title`, `subtitle` and
    `options`. The plain strings stay as they are; files without math get no extra keys."""
    if not qf.math:
        return d
    for k in ("title", "subtitle"):
        if d.get(k):
            d[f"{k}_rich"] = qf.rich_of(d[k])
    if "options" in d:
        d["options_rich"] = [qf.rich_of(o) for o in d["options"]]
    return d


def with_pictures(store: PictureStore, q, d: dict) -> dict:
    """Add `image`, `option_images` and `picture_only` to a question dict; none for questions without pictures.
    Info pages never get these: their picture is the presenter's `page_image`."""
    if q.type == "page":
        return d
    ref = store.ref(q.image)
    if ref:
        d["image"] = ref
    if q.option_images:
        d["option_images"] = [store.ref(p) for p in q.option_images]
        if q.picture_only:
            d["picture_only"] = list(q.picture_only)
    return d


def with_page(qf, pages: PagePictures, q, d: dict) -> dict:
    """The presenter's info page: `text_lines` (with `rich` in math files) or `page_image`."""
    if q.type != "page":
        return d
    if q.text_lines:
        d["text_lines"] = [{"bullet": bullet, "text": text,
                            **({"rich": qf.rich_of(text)} if qf.math else {})}
                           for bullet, text in q.text_lines]
    ref = pages.ref(q.image)
    if ref:
        d["page_image"] = ref
    return d


def next_pictures(engine: Engine, store: PictureStore) -> list[str]:
    """Pictures phones may fetch ahead: question 1's on the title page, otherwise the next question's,
    in any state. Never further ahead."""
    qs = engine.qfile.questions
    nxt = 0 if engine.current is None else engine.current_index + 1
    return store.urls(qs[nxt]) if 0 <= nxt < len(qs) else []


def _json(data: dict, status: int = 200, etag: str | None = None) -> JSONResponse:
    headers = dict(NO_STORE)
    if etag:
        headers["ETag"] = etag
    return JSONResponse(data, status_code=status, headers=headers)


def _not_modified(request: Request, etag: str) -> bool:
    return request.headers.get("if-none-match") == etag


def create_app(engine: Engine, pictures: PictureStore | None = None,
               page_pictures: PagePictures | None = None, signal_cap: int = 2000) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    store = pictures if pictures is not None else PictureStore.load(engine.qfile.questions)[0]
    pages = page_pictures if page_pictures is not None else PagePictures.load(engine.qfile.questions)[0]
    app.state.engine = engine
    tracker = PreloadTracker()
    app.state.preload = tracker
    lock = asyncio.Lock()
    app.state.lock = lock

    hub = SignalHub(engine.sink, cap=signal_cap)
    app.state.signals = hub
    engine.on_signal = hub.push

    @app.websocket("/api/signal")
    async def signal_socket(ws: WebSocket):
        await hub.serve(ws)

    app.mount("/static", RevalidatedStatic(directory=STATIC), name="static")

    guard = KeyGuard()

    def key_state(request: Request) -> str:
        """"ok", "wrong" or "paused" (too many wrong keys, decisions.md Q66)."""
        given = request.query_params.get("key") or request.headers.get("x-ars-key") or ""
        if given:
            return guard.check(visitor_of(request), given, engine.presenter_key)
        # A key kept in the cookie: a wrong one (an earlier run's) is stale, not a guess, so it is not counted.
        return guard.check(visitor_of(request), request.cookies.get(PRESENTER_COOKIE) or "", engine.presenter_key,
                           count=False)

    def paused_response(kind: str) -> Response:
        headers = {**NO_STORE, "Retry-After": "60"}
        if kind == "json":
            return JSONResponse({"error": "paused"}, status_code=429, headers=headers)
        return PlainTextResponse("Too many wrong keys. Try again in a minute.", status_code=429, headers=headers)

    def refused(state: str, kind: str, forbidden: Response) -> Response | None:
        """None when the key is right, else the 429 or the 403 the route gives."""
        if state == "ok":
            return None
        return paused_response(kind) if state == "paused" else forbidden

    # The theme (optional): css and logo are read once here and served from memory under a content hash.
    theme = engine.qfile.theme
    css_text = theme_css(theme) if theme else ""
    css_hash = hashlib.sha256(css_text.encode()).hexdigest()[:10] if css_text else ""
    logo_bytes = b""
    logo_hash = logo_ext = ""
    if theme and theme.logo:
        try:
            logo_bytes = theme.logo.read_bytes()
        except OSError:
            logo_bytes = b""
        if logo_bytes:
            logo_hash = hashlib.sha256(logo_bytes).hexdigest()[:10]
            logo_ext = theme.logo.suffix.lower()
    head_extra = ""
    if css_text:
        head_extra += f'\n<link rel="stylesheet" href="/theme.{css_hash}.css">'
    if logo_bytes:
        head_extra += f'\n<meta name="ars-logo" content="/theme/logo.{logo_hash}{logo_ext}">'

    def page(name: str) -> Response:
        lang = engine.qfile.html_lang
        chinese_site = engine.qfile.language == "zh-TW"  # bilingual files link the English site
        html = (STATIC / name).read_text(encoding="utf-8")
        if name == "present.html" and engine.qfile.language != "en":  # the key box (before any key) speaks the file's language
            html = html.replace("<body>", f'<body data-language="{engine.qfile.language}">', 1)
        html = html.replace('<html lang="en">', f'<html lang="{lang}">', 1)
        if chinese_site:
            html = html.replace(SITE_URL, SITE_URL + "zh-tw/")
        if head_extra:
            html = STYLESHEET_LINK.sub(lambda m: m.group(0) + head_extra, html, count=1)
        return HTMLResponse(with_versions(html), headers=NO_STORE)

    @app.get("/theme.{digest}.css")
    async def theme_stylesheet(digest: str) -> Response:
        if not css_text or digest != css_hash:
            return PlainTextResponse("Not found", status_code=404)
        return Response(css_text.encode(), media_type="text/css; charset=utf-8",
                        headers={"Cache-Control": IMMUTABLE, "X-Content-Type-Options": "nosniff"})

    @app.get("/pic/{name}")
    async def picture(name: str) -> Response:
        found = store.get(name)
        if found is None:
            return PlainTextResponse("not found", status_code=404)
        data, media_type = found
        return Response(data, media_type=media_type,
                        headers={"Cache-Control": IMMUTABLE, "X-Content-Type-Options": "nosniff"})

    @app.get("/present/page-pic/{name}")
    async def page_picture(name: str, request: Request) -> Response:
        no = refused(key_state(request), "text", PlainTextResponse("forbidden", status_code=403))
        if no:
            return no
        found = pages.get(name)
        if found is None:
            return PlainTextResponse("not found", status_code=404)
        data, media_type = found
        return Response(data, media_type=media_type,
                        headers={"Cache-Control": PRIVATE_IMMUTABLE, "X-Content-Type-Options": "nosniff"})

    @app.get("/theme/logo.{name}")
    async def theme_logo(name: str) -> Response:
        if not logo_bytes or name != f"{logo_hash}{logo_ext}":
            return PlainTextResponse("Not found", status_code=404)
        headers = {"Cache-Control": IMMUTABLE, "X-Content-Type-Options": "nosniff"}
        if logo_ext == ".svg":
            headers["Content-Security-Policy"] = SVG_CSP
        return Response(logo_bytes, media_type=LOGO_TYPES[logo_ext], headers=headers)

    # ---- pages -----------------------------------------------------------

    @app.get("/healthz")
    async def healthz(echo: str = "") -> PlainTextResponse:
        # The Quick Tunnel test sends a random word through the tunnel and expects it back (tunnel.echo_test).
        word = echo if ECHO_RE.fullmatch(echo) else "ok"
        return PlainTextResponse(word, headers=NO_STORE)

    # Self-test contract for launchers and tunnels (decisions.md Q45). Nothing about the run: no code, no counts.
    @app.get("/api/healthz")
    async def api_healthz() -> JSONResponse:
        return JSONResponse({"ok": True, "version": app_version()}, headers=NO_STORE)

    @app.post("/api/echo")
    async def api_echo(request: Request) -> JSONResponse:
        raw = await request.body()
        try:
            data = json.loads(raw) if len(raw) <= ECHO_BODY_LIMIT else None
        except (ValueError, UnicodeDecodeError):
            data = None
        nonce = data.get("nonce") if isinstance(data, dict) else None
        if not isinstance(nonce, str) or not NONCE_RE.fullmatch(nonce):
            return JSONResponse({"error": "invalid"}, status_code=400, headers=NO_STORE)
        return JSONResponse({"nonce": nonce}, headers=NO_STORE)

    @app.get("/")
    async def landing() -> Response:
        return page("landing.html")

    @app.get("/q/{token}")
    async def question_page(token: str) -> Response:
        return page("audience.html")

    @app.get("/join")
    async def join(code: str = "") -> RedirectResponse:
        # One session code for the whole talk. The landing page then moves to the presenter's question.
        if code.strip() == engine.join_code:
            return RedirectResponse("/?joined=1", status_code=302)
        return RedirectResponse("/?err=unknown_code", status_code=302)

    @app.get("/present")
    async def present(request: Request) -> Response:
        # The page is always served: without a right key it shows only a key box (decisions.md Q66).
        resp = page("present.html")
        if not request.cookies.get(VISITOR_COOKIE):  # this browser's own id, so others' wrong keys don't pause it
            resp.set_cookie(VISITOR_COOKIE, secrets.token_urlsafe(16), path="/", httponly=True, samesite="lax",
                            secure=is_https(request))
        given = request.query_params.get("key") or ""
        # Not counted here: the page's first poll counts a wrong key once.
        if not given or not hmac.compare_digest(given.encode(), engine.presenter_key.encode()):
            return resp
        # The page strips ?key= from the address bar; this cookie lets a reload still work.
        resp.set_cookie(PRESENTER_COOKIE, engine.presenter_key, path="/", httponly=True, samesite="strict",
                        secure=is_https(request))
        return resp

    @app.get("/present/qr")
    async def present_qr(request: Request) -> Response:
        """A page for the laptop only: a QR code of the Presenter Remote link, to scan with a phone."""
        no = refused(key_state(request), "text", HTMLResponse(PRESENTER_FORBIDDEN, status_code=403))
        if no:
            return no
        # Key in the address: show the page at once, set the cookie for a reload, and take the key out of the
        # address bar in the page, as /present does. No redirect: a reload started from another site (a launcher
        # page, Muse) would not carry the Strict cookie (decisions.md Q49).
        key_in_address = bool(request.query_params.get("key"))
        qf_lang = engine.qfile.language
        ui = ui_strings(qf_lang)
        lang = "zh-Hant-TW" if qf_lang == "zh-TW" else "en"

        def lines(key: str) -> str:
            attr = ' lang="zh-Hant-TW"' if qf_lang == "bilingual" else ""
            return "".join(
                f"<p{attr if qf_lang == 'bilingual' and i == 1 else ''}>{html.escape(t, quote=False)}</p>"
                for i, t in enumerate(ui[key]))

        if engine.public_url:
            body = (f'<div class="qr">{qr_svg(remote_presenter_url(engine))}</div>' + lines("remote_qr_scan"))
        else:
            body = lines("remote_qr_none")
        if key_in_address:
            body += REMOTE_QR_HIDE_KEY
        resp = HTMLResponse(REMOTE_QR_PAGE.format(lang=lang, body=body), headers={"Cache-Control": "no-store"})
        if key_in_address:
            resp.set_cookie(PRESENTER_COOKIE, engine.presenter_key, path="/", httponly=True, samesite="strict",
                            secure=is_https(request))
        if not request.cookies.get(VISITOR_COOKIE):
            resp.set_cookie(VISITOR_COOKIE, secrets.token_urlsafe(16), path="/", httponly=True, samesite="lax",
                            secure=is_https(request))
        return resp

    @app.get("/qr/home.svg")
    async def qr_home() -> Response:
        """The one QR code, on every screen: joins as if the session code had been typed."""
        if not engine.public_url:
            return PlainTextResponse("Not found", status_code=404)
        return Response(qr_svg(title_join_url(engine)), media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})

    # ---- audience API ----------------------------------------------------

    @app.get("/api/current")
    async def current(request: Request) -> JSONResponse:
        """Where the presenter is; in named runs also the guest's own name, for the landing page."""
        device, from_cookie = read_device(request)
        tracker.seen(device, request.headers.get("x-ars-ready"))
        # A phone on the title page only polls here: give it its device cookie now (counted from its next poll).
        made = device is None
        if made:
            device = new_device_id()
        body = current_info(engine)
        if made:
            body["device"] = device  # the page keeps a localStorage copy, like after a first vote
        ahead = next_pictures(engine, store)
        if ahead:
            body["next_pictures"] = ahead
            body["next_key"] = next_key(ahead)
        if engine.named:
            body["me"] = me(engine, device)
        resp = _json(body)
        if not from_cookie:
            set_device_cookie(request, resp, device)
        return resp

    @app.get("/api/meta")
    async def meta(request: Request) -> JSONResponse:
        """Landing-page title and UI strings."""
        device, _ = read_device(request)
        return _json(with_rich(engine.qfile, {"title": engine.qfile.title, "subtitle": engine.qfile.subtitle,
                                              "ui": ui_strings(engine.qfile.language),
                                              "named": engine.named, "me": me(engine, device)}))

    @app.get("/api/q/{token}/state")
    async def q_state(token: str, request: Request) -> Response:
        q = engine.question_by_token(token)
        if q is None:
            return _json({"error": "unknown_question", "ui": ui_strings(engine.qfile.language)}, 404)
        device, from_cookie = read_device(request)
        tracker.seen(device, request.headers.get("x-ars-ready"))
        new_device = None
        if device is None:
            device = new_device = new_device_id()
        want_ui = request.query_params.get("ui") == "1"
        async with lock:
            engine.check_deadline()
        etag = f'"{engine.v}-{device}"'
        if not want_ui and new_device is None and from_cookie and _not_modified(request, etag):
            return Response(status_code=304, headers={**NO_STORE, "ETag": etag})

        status = engine.status_for(q)
        body: dict = {
            "v": engine.v,
            "question": with_pictures(store, q, with_rich(engine.qfile, {
                # An info page does not go to the audience: phones get no title, subtitle, text or picture.
                **({"title": ""} if q.type == "page" else {"title": q.title, "subtitle": q.subtitle}),
                "type": q.type, "options": list(q.options),
                "time_limit": q.time_limit, "read_time": q.read_time,
                **({"multi": True} if q.multi and q.type == "choice" else {})})),
            "status": status,
            "session_id": engine.session.id if status != "not_current" and engine.session else None,
            "has_voted": engine.has_voted(q, device),
            **({"sent": engine.sent_count(q, device)} if q.type == "text" and q.multi else {}),
            "named": engine.named,
            "me": me(engine, device),
        }
        left = engine.time_left_ms() if status == "voting" else None
        if left is not None:
            body["time_left_ms"] = left
        read_left = engine.read_left_ms() if status == "reading" else None
        if read_left is not None:
            body["read_left_ms"] = read_left
        ahead = next_pictures(engine, store)
        if ahead:
            body["next_pictures"] = ahead
            body["next_key"] = next_key(ahead)
        you = engine.quiz_result(q, device)
        if you is not None:
            body["you"] = you
        if engine.current is None or engine.current.id != q.id:
            body["current"] = current_info(engine)
        if new_device:
            body["device"] = new_device
        if want_ui:
            body["ui"] = ui_strings(engine.qfile.language)
        resp = _json(body, etag=etag)
        if not from_cookie:
            set_device_cookie(request, resp, device)
        return resp

    @app.post("/api/q/{token}/vote")
    async def q_vote(token: str, request: Request) -> JSONResponse:
        q = engine.question_by_token(token)
        if q is None:
            return _json({"error": "unknown_question"}, 404)
        raw = await request.body()
        if len(raw) > VOTE_BODY_LIMIT:
            return _json({"error": "invalid"}, 400)
        try:
            data = json.loads(raw or b"{}")
        except (ValueError, UnicodeDecodeError):
            return _json({"error": "invalid"}, 400)
        if not isinstance(data, dict):
            return _json({"error": "invalid"}, 400)
        device, from_cookie = read_device(request)
        if device is None:
            return _json({"error": "no_device"}, 400)
        async with lock:
            try:
                engine.vote(
                    q,
                    device_id=device,
                    session_id=data.get("session_id"),
                    option=data.get("option"),
                    options=data.get("options"),
                    text=data.get("text"),
                    send_id=data.get("send_id"),
                    ip=client_ip(request),
                )
                resp = _json({"ok": True})
            except VoteError as e:
                status = 400 if e.code == "invalid" else 429 if e.code == "rate_limited" else 409
                resp = _json({"error": e.code}, status)
        if not from_cookie:
            set_device_cookie(request, resp, device)
        return resp

    @app.post("/api/name")
    async def set_name(request: Request) -> JSONResponse:
        raw = await request.body()
        if len(raw) > VOTE_BODY_LIMIT:
            return _json({"error": "invalid"}, 400)
        try:
            data = json.loads(raw or b"{}")
        except (ValueError, UnicodeDecodeError):
            return _json({"error": "invalid"}, 400)
        if not isinstance(data, dict):
            return _json({"error": "invalid"}, 400)
        device, from_cookie = read_device(request)
        new_device = None
        if device is None:
            device = new_device = new_device_id()
        async with lock:
            try:
                name = engine.set_name(device, data.get("name"), ip=client_ip(request))
                body: dict = {"ok": True, "name": name}
                if new_device:
                    body["device"] = new_device
                resp = _json(body)
            except VoteError as e:
                status = 400 if e.code == "invalid" else 429 if e.code == "rate_limited" else 409
                resp = _json({"error": e.code}, status)
        if not from_cookie:
            set_device_cookie(request, resp, device)
        return resp

    # ---- presenter API ---------------------------------------------------

    @app.get("/api/presenter/state")
    async def presenter_state(request: Request) -> Response:
        no = refused(key_state(request), "json", _json({"error": "forbidden"}, 403))
        if no:
            return no
        async with lock:
            engine.check_deadline()
        ahead = next_pictures(engine, store)
        preload = None
        if ahead:
            guests = set(engine.players.guests) if engine.named else None
            ready, total = tracker.counts(next_key(ahead), guests)
            preload = {"ready": ready, "total": total}
        # Title page of an anonymous run: how many phones have joined (a named run counts its names instead).
        joined = tracker.joined() if engine.current is None and not engine.named else None
        etag = f'"{engine.v}-{preload["ready"]}-{preload["total"]}"' if preload else f'"{engine.v}"'
        if joined is not None:
            etag = f'{etag[:-1]}-j{joined}"'
        if _not_modified(request, etag):
            return Response(status_code=304, headers={**NO_STORE, "ETag": etag})
        payload = presenter_payload(engine, store, pages)
        if preload:
            payload["preload"] = preload
        if joined is not None:
            payload["joined"] = joined
        return _json(payload, etag=etag)

    @app.post("/api/presenter/action")
    async def presenter_action(request: Request) -> JSONResponse:
        no = refused(key_state(request), "json", _json({"error": "forbidden"}, 403))
        if no:
            return no
        try:
            data = await request.json()
        except ValueError:
            return _json({"error": "invalid"}, 400)
        if not isinstance(data, dict):
            return _json({"error": "invalid"}, 400)
        async with lock:
            engine.check_deadline()  # an action just after a reading or answering time ended sees the true state
            try:
                engine.action(str(data.get("action", "")), data.get("session_id"), data.get("term"), data.get("answer"),
                              data.get("question"))
            except ActionError as e:
                return _json({"error": e.code}, 400 if e.code == "invalid" else 404 if e.code == "unknown_question" else 409)
        return _json({"ok": True})

    @app.get("/api/presenter/answers")
    async def presenter_answers(request: Request, session_id: int = 0) -> JSONResponse:
        no = refused(key_state(request), "json", _json({"error": "forbidden"}, 403))
        if no:
            return no
        s = engine.session
        if s is None or s.id != session_id:
            return _json({"error": "stale"}, 409)
        q = engine.current
        status = engine.sort_status(s, q) if q is not None else None
        done = status == "done" and s.sorting is not None
        answers = engine.answers(s)
        pending = 0
        if q is not None and q.type == "text" and not q.word_cloud:
            done = s.sorting is not None  # an answer list keeps the last good sort while it sorts again
            answers, pending = list_order(answers)
        else:
            answers = sorted(answers, key=lambda a: (a["rank"] is None, a["rank"] or 0))  # stable
        for a in answers:
            device_id = a.pop("device_id", None)
            a["name"] = engine.display(device_id) if engine.named and device_id else ""
        return _json({"session_id": s.id, "answers": answers, "pending": pending,
                      "sort": {"status": status, "brief": s.sorting["brief"] if done else "",
                               "picked": s.sorting["picked"] if done else 0}})

    return app


PRESENTER_FORBIDDEN = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>simple_ars — Presenter key needed</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f7f6f3;color:#111;
font:20px/1.5 system-ui,sans-serif}main{max-width:40em;padding:24px}h1{font-size:28px;margin:0 0 12px}
p{color:#5c5c5c;margin:8px 0}</style></head><body><main>
<h1>Presenter key missing or out of date</h1>
<p>A new key is made every time simple-ars starts, so an old presenter tab stops working after a restart.</p>
<p>Open the <b>Presenter</b> URL printed in the terminal (the one with <code>?key=</code>).</p>
<p lang="zh-Hant-TW">講者金鑰缺少或已過期。每次啟動 simple-ars 都會產生新的金鑰，請開啟終端機顯示的 Presenter 網址。</p>
</main></body></html>"""


REMOTE_QR_PAGE = """<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>simple_ars — Presenter Remote</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#f7f6f3;color:#111;
font:20px/1.5 system-ui,sans-serif}}main{{max-width:40em;padding:24px;text-align:center}}
.qr{{width:min(80vw,80vh);margin:0 auto 16px;background:#fff;padding:4vmin;box-sizing:border-box}}
.qr svg{{display:block;width:100%;height:auto}}p{{color:#5c5c5c;margin:8px 0}}</style></head><body><main>
{body}
</main></body></html>"""


REMOTE_QR_HIDE_KEY = '<script>history.replaceState(null, "", "/present/qr")</script>'


def remote_presenter_url(engine: Engine) -> str:
    """The presenter page through the public address, for driving the screen from another device."""
    return f"{engine.public_url}/present?key={quote(engine.presenter_key, safe='')}"


def remote_link_lines(engine: Engine, port: int) -> list[str]:
    """The terminal lines for the Presenter Remote link and its QR page (none without a public address)."""
    if not engine.public_url:
        return []
    return [f"Presenter Remote: {remote_presenter_url(engine)}",
            f"Presenter Remote QR: http://localhost:{port}/present/qr?key={quote(engine.presenter_key, safe='')}"]


def list_order(answers: list[dict]) -> tuple[list[dict], int]:
    """The answer list of a `word_cloud: false` question, and how many answers still wait for the AI check.

    Answers waiting for the check are left out. Newest first; when the AI has sorted them, answers that came
    after the sort stay on top (newest first) and the sorted ones follow in the AI's order.
    """
    shown = [a for a in answers if not a["pending"]]
    newest_first = [a for a in reversed(shown) if a["rank"] is None]
    ranked = sorted((a for a in shown if a["rank"] is not None), key=lambda a: a["rank"])
    return newest_first + ranked, len(answers) - len(shown)


def title_join_url(engine: Engine) -> str:
    return f"{engine.public_url}/join?code={engine.join_code}"


def current_info(engine: Engine) -> dict:
    """Where the presenter is, for phones. Phones move to any question the presenter goes to."""
    q = engine.current
    if q is None:
        return {"token": None, "title": None, "state": "title"}
    s = engine.session
    title = "" if q.type == "page" else q.title  # an info page does not go to the audience
    return {"token": engine.token_for(q.id), "title": title, "state": s.state if s else "idle"}


def presenter_payload(engine: Engine, store: PictureStore, pages: PagePictures) -> dict:
    q = engine.current
    s = engine.session
    public = engine.public_url or ""
    qf = engine.qfile
    code = engine.join_code
    qr = f"/qr/home.svg?u={abs(hash((public, code)))}" if public else ""
    base = {
        "v": engine.v,
        "title": qf.title,
        "language": qf.language,
        "ui": ui_strings(qf.language),
        "questions": [{"id": x.id, "title": x.title, "type": x.type, "quick_fire": x.quick_fire,
                       "speed_round": x.speed_round, "opens_now": x.opens_now} for x in qf.questions],
        "code": code,  # the session code, shown on every screen
        "qr": qr,      # the one QR code, shown on every screen
        "current_index": engine.current_index,
        "public_url": public,
        "public_host": urlsplit(public).netloc if public else "",
        "tunnel_status": engine.tunnel_status,
        "tunnel_restarts": engine.tunnel_restarts,
        "ai_available": engine.ai_available,
        "ai_off": engine.ai_off,
        "ai_busy": engine.ai_busy,
        "reload_error": engine.reload_error,
        "named": engine.named,
        "names_unchecked": engine.names_unchecked,
    }
    all_pictures = store.all_urls(qf.questions)
    if all_pictures:
        base["pictures"] = all_pictures
    if q is None:
        return {
            **base,
            "title_page": with_rich(qf, {
                "title": qf.title,
                "subtitle": qf.subtitle,
                "url": f"{public}/" if public else "",
            }),
            "question": None,
            "session": None,
            "lobby": ({"count": len(engine.players.guests),
                       "names": engine.players.lobby(engine.show_unchecked_names)} if engine.named else None),
        }
    token = engine.token_for(q.id)
    session: dict | None = None
    quiz = q.is_quiz
    if s is not None:
        session = {"id": s.id, "state": s.state, "count": len(s.votes), "hidden_terms": sorted(s.hidden_terms),
                   "ai_failed": s.ai_failures >= MAX_FAILURES, "sort": engine.sort_status(s, q)}
        if q.type == "text" and q.multi:  # several answers each: "12 answers · 8 people"
            session["people"] = len(s.first_votes())
        if q.type == "text" and not q.word_cloud:  # answers still waiting for the AI check ("3 being checked")
            session["pending"] = sum(a["pending"] for a in engine.answers(s))
            session["sort_busy"] = engine.sort_busy  # a sort call runs now (lists sort while people answer)
            session["hidden_answers"] = sorted(s.hidden_answers, key=lambda a: int(a[1:]))  # the list reloads on a change
        if not ((q.hide_results or quiz) and s.state == "voting"):  # idle/reading: empty results
            session["results"] = engine.results(s, q, shown_only=q.type == "text" and not q.word_cloud)
        if engine.named and s.state == "stopped" and q.type in ("choice", "text"):
            correct = (lambda v: q.is_correct(v.option, v.options)) if q.is_quiz else None
            session["fastest"] = [{"name": engine.display(d), "seconds": sec}
                                  for d, sec in engine.players.fastest(s, 5, correct=correct)]
    extra: dict = {}
    if q.type == "scoreboard":
        extra["scoreboard"] = [{"place": r["place"], "name": r["name"], "points": r["points"], "seconds": r["seconds"]}
                               for r in engine.ranking()[:10]]
    return {
        **extra,
        **base,
        "title_page": None,
        "question": with_page(qf, pages, q, with_pictures(store, q, with_rich(qf, {
            "id": q.id,
            "type": q.type,
            "title": q.title,
            "subtitle": q.subtitle,
            "options": list(q.options),
            "hide_results": q.hide_results,
            "token": token,
            "quiz": quiz,
            "time_limit": q.time_limit,
            "time_left_ms": engine.time_left_ms(),
            "read_time": q.read_time,
            "read_left_ms": engine.read_left_ms(),
            **({"multi": True} if q.multi and q.type == "choice" else {}),
            **({"word_cloud": False} if q.type == "text" and not q.word_cloud else {}),  # the answer list instead
            **(({"answers": list(q.answers)} if q.multi else {"answer": q.answer})
               if quiz and s is not None and s.state == "stopped" else {}),
        }))),
        "session": session,
    }
