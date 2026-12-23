import json

import pytest
from fastapi.testclient import TestClient

from simple_ars.app import create_app, title_join_url

KEY = "k" * 24


@pytest.fixture
def app(engine):
    return create_app(engine)


def phone(app):
    return TestClient(app)  # each client has its own cookie jar = one phone


def presenter(app):
    return TestClient(app, headers={"X-ARS-Key": KEY})


def act(app, action, **kw):
    p = presenter(app)
    sid = p.get("/api/presenter/state").json()["session"]["id"]
    return p.post("/api/presenter/action", json={"action": action, "session_id": sid, **kw})


def tok(engine, qid):
    return engine.token_for(qid)


def test_healthz(app):
    assert phone(app).get("/healthz").text == "ok"


def test_api_healthz_has_version_and_nothing_about_the_run(app):
    from simple_ars.app import app_version

    r = phone(app).get("/api/healthz")
    assert r.status_code == 200 and r.json() == {"ok": True, "version": app_version()}
    assert r.headers["cache-control"] == "no-store"


def test_api_echo_returns_the_nonce(app):
    c = phone(app)
    r = c.post("/api/echo", json={"nonce": "Ab3_x-9QzK1m"})
    assert r.status_code == 200 and r.json() == {"nonce": "Ab3_x-9QzK1m"}
    assert r.headers["cache-control"] == "no-store"
    for bad in [{"nonce": "short"}, {"nonce": "a" * 65}, {"nonce": "<b>hello</b>"}, {"nonce": 12345678},
                {"other": "abcdefgh"}, ["abcdefgh"]]:
        assert c.post("/api/echo", json=bad).status_code == 400
    assert c.post("/api/echo", content=b"not json").status_code == 400
    assert c.post("/api/echo", content=b'{"nonce": "abcdefgh", "pad": "' + b"x" * 300 + b'"}').status_code == 400
    assert c.get("/api/echo").status_code == 405


def test_healthz_echo_only_safe_words(app):
    c = phone(app)
    assert c.get("/healthz", params={"echo": "abc123def456"}).text == "abc123def456"
    for bad in ["<b>x</b>", "a" * 100, "", "short"]:
        assert c.get("/healthz", params={"echo": bad}).text == "ok"
    assert c.get("/healthz").text == "ok"


def test_presenter_needs_key(app):
    c = phone(app)
    assert c.get("/api/presenter/state").status_code == 403
    assert c.post("/api/presenter/action", json={"action": "start", "session_id": 1}).status_code == 403
    r = c.get(f"/present?key={KEY}")
    assert r.status_code == 200
    # Reload without ?key= works through the presenter cookie.
    assert c.get("/present").status_code == 200


def test_full_audience_flow(app, engine):
    t = tok(engine, "q1")
    a = phone(app)
    s = a.get(f"/api/q/{t}/state?ui=1").json()
    assert s["status"] == "idle" and s["has_voted"] is False and "ui" in s and "device" in s
    assert "current" not in s
    assert a.post(f"/api/q/{t}/vote", json={"session_id": s["session_id"], "option": 0}).json() == {"error": "not_open"}

    assert act(app, "start").json() == {"ok": True}
    s = a.get(f"/api/q/{t}/state").json()
    assert s["status"] == "voting"
    r = a.post(f"/api/q/{t}/vote", json={"session_id": s["session_id"], "option": 1})
    assert r.json() == {"ok": True}
    r = a.post(f"/api/q/{t}/vote", json={"session_id": s["session_id"], "option": 1})
    assert r.status_code == 409 and r.json()["error"] == "already_voted"
    assert a.get(f"/api/q/{t}/state").json()["has_voted"] is True

    b = phone(app)
    sid = b.get(f"/api/q/{t}/state").json()["session_id"]
    assert b.post(f"/api/q/{t}/vote", json={"session_id": sid, "option": 2}).json() == {"ok": True}

    st = presenter(app).get("/api/presenter/state").json()
    assert st["session"]["count"] == 2
    assert st["session"]["results"]["counts"] == [0, 1, 1]


def test_header_fallback_when_cookies_dropped(app, engine):
    t = tok(engine, "q1")
    act(app, "start")
    first = phone(app).get(f"/api/q/{t}/state").json()
    did = first["device"]
    # A browser that drops cookies: fresh client each time, device id only via header.
    c = TestClient(app, cookies=None)
    r = c.post(f"/api/q/{t}/vote", json={"session_id": first["session_id"], "option": 0}, headers={"X-ARS-Device": did})
    assert r.json() == {"ok": True}
    assert "ars_did" in r.cookies  # cookie set again from the header
    c2 = TestClient(app)
    r = c2.post(f"/api/q/{t}/vote", json={"session_id": first["session_id"], "option": 1}, headers={"X-ARS-Device": did})
    assert r.json()["error"] == "already_voted"


def test_no_device(app, engine):
    t = tok(engine, "q1")
    act(app, "start")
    r = TestClient(app).post(f"/api/q/{t}/vote", json={"session_id": engine.session.id, "option": 0})
    assert r.status_code == 400 and r.json()["error"] == "no_device"


def test_stale_session_vote(app, engine):
    t = tok(engine, "q1")
    a = phone(app)
    act(app, "start")
    old = a.get(f"/api/q/{t}/state").json()["session_id"]
    act(app, "stop")
    act(app, "clear")
    act(app, "start")
    r = a.post(f"/api/q/{t}/vote", json={"session_id": old, "option": 0})
    assert r.status_code == 409 and r.json()["error"] == "stale_session"


def test_go_to_current(app, engine):
    t1, t2 = tok(engine, "q1"), tok(engine, "q2")
    a = phone(app)
    act(app, "next")
    s = a.get(f"/api/q/{t1}/state").json()
    assert s["status"] == "not_current" and s["session_id"] is None
    assert s["current"] == {"token": t2, "title": "Second?", "state": "idle"}
    assert phone(app).get("/api/current").json()["token"] == t2
    act(app, "start")
    assert a.get(f"/api/q/{t1}/state").json()["current"]["state"] == "voting"  # phones jump on this


def test_title_page_api(app, engine):
    act(app, "prev")  # back to the title page
    c = phone(app)
    body = c.get("/api/current").json()
    assert body.pop("device")  # a new phone gets its device id (the cookie's copy)
    assert body == {"token": None, "title": None, "state": "title"}
    s = c.get(f"/api/q/{tok(engine, 'q1')}/state").json()
    assert s["status"] == "not_current" and s["current"]["state"] == "title"
    p = c.get("/api/presenter/state", headers={"X-ARS-Key": engine.presenter_key}).json()
    assert p["question"] is None and p["session"] is None and p["title_page"]["title"] == "Test talk"
    assert p["title_page"]["url"] == "http://test.local/" and c.get(p["qr"]).status_code == 200


def test_etag_304(app, engine):
    t = tok(engine, "q1")
    a = phone(app)
    r = a.get(f"/api/q/{t}/state")
    etag = r.headers["etag"]
    r = a.get(f"/api/q/{t}/state", headers={"If-None-Match": etag})
    assert r.status_code == 304
    act(app, "start")
    assert a.get(f"/api/q/{t}/state", headers={"If-None-Match": etag}).status_code == 200

    p = presenter(app)
    et = p.get("/api/presenter/state").headers["etag"]
    assert p.get("/api/presenter/state", headers={"If-None-Match": et}).status_code == 304


def test_presenter_action_errors(app, engine):
    p = presenter(app)
    assert p.post("/api/presenter/action", json={"action": "next", "session_id": 999}).json() == {"error": "stale"}
    sid = engine.session.id
    r = p.post("/api/presenter/action", json={"action": "stop", "session_id": sid})
    assert r.status_code == 409 and r.json() == {"error": "not_allowed"}


def test_hide_results_until_stop(app, engine):
    act(app, "next")
    act(app, "next")
    act(app, "start")
    a = phone(app)
    t = tok(engine, "q3")
    sid = a.get(f"/api/q/{t}/state").json()["session_id"]
    a.post(f"/api/q/{t}/vote", json={"session_id": sid, "option": 0})
    st = presenter(app).get("/api/presenter/state").json()
    assert st["session"]["count"] == 1 and "results" not in st["session"]
    act(app, "stop")
    st = presenter(app).get("/api/presenter/state").json()
    assert st["session"]["results"]["counts"] == [1, 0]


def test_audience_never_sees_results(app, engine):
    t = tok(engine, "q1")
    act(app, "start")
    s = phone(app).get(f"/api/q/{t}/state").json()
    assert "results" not in s and "counts" not in str(s)


def test_join_by_code(app, engine):
    # One session code for the whole talk; the landing page then moves to the presenter's question.
    c = TestClient(app, follow_redirects=False)
    r = c.get(f"/join?code={engine.join_code}")
    assert r.status_code == 302 and r.headers["location"] == "/?joined=1"
    wrong = f"{(int(engine.join_code) + 1) % 10000:04d}"
    assert c.get(f"/join?code={wrong}").headers["location"] == "/?err=unknown_code"


def test_every_screen_shows_the_session_code_and_one_qr(app, engine):
    c = TestClient(app)
    title = c.get("/api/presenter/state", headers={"X-ARS-Key": engine.presenter_key}).json()
    act(app, "next")
    question = c.get("/api/presenter/state", headers={"X-ARS-Key": engine.presenter_key}).json()
    assert title["code"] == question["code"] == engine.join_code
    assert title["qr"] == question["qr"] and title["qr"].startswith("/qr/home.svg")
    assert "code" not in question["question"] and all("code" not in q for q in question["questions"])


def test_unknown_token(app):
    assert phone(app).get("/api/q/zzzzzzzz/state").status_code == 404


def test_vote_body_limit(app, engine):
    t = tok(engine, "q1")
    a = phone(app)
    a.get(f"/api/q/{t}/state")
    act(app, "start")
    r = a.post(f"/api/q/{t}/vote", content=b'{"text": "' + b"x" * 3000 + b'"}',
               headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_qr_svg(app, engine):
    r = phone(app).get("/qr/home.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml") and "<svg" in r.text


def test_pages_served(app, engine):
    c = phone(app)
    assert "audience.js" in c.get(f"/q/{tok(engine, 'q1')}").text
    assert "landing.js" in c.get("/").text


def test_title_qr_joins_with_session_code(engine):
    # No `code` in the test file: the engine made one up, and the QR uses it.
    assert len(engine.join_code) == 4 and engine.join_code.isdigit()
    assert title_join_url(engine) == f"http://test.local/join?code={engine.join_code}"
    engine.qfile = type(engine.qfile)(**{**vars(engine.qfile), "code": "1000"})
    assert title_join_url(engine) == "http://test.local/join?code=1000"
    c = phone(create_app(engine))
    r = c.get("/join?code=1000", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/?joined=1"


def test_presenter_answers_sorted_with_brief(engine_sorting):
    e = engine_sorting
    e.action("next", e.session.id)
    e.action("start", e.session.id)
    for i, t in enumerate(["x", "y", "z"]):
        e.vote(e.current, device_id=f"d{i}", session_id=e.session.id, text=t)
    e.action("stop", e.session.id)
    p = presenter(create_app(e))
    r = p.get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert [a["text"] for a in r["answers"]] == ["x", "y", "z"]
    assert r["sort"] == {"status": "pending", "brief": "", "picked": 0}
    assert p.get("/api/presenter/state").json()["session"]["sort"] == "pending"
    e.set_sorting(e.session, {"order": ["a3", "a1", "a2"], "picked": 1, "brief": "Best first"}, seconds=1.0)
    r = p.get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert [a["text"] for a in r["answers"]] == ["z", "x", "y"]
    assert r["sort"] == {"status": "done", "brief": "Best first", "picked": 1}
    assert p.get("/api/presenter/state").json()["session"]["sort"] == "done"


# ---- named mode -----------------------------------------------------------


@pytest.fixture
def client_named(engine_named):
    return create_app(engine_named)


def _start(engine):
    engine.action("start", engine.session.id)


def _name(app, name, c=None):
    c = c or phone(app)
    r = c.post("/api/name", json={"name": name})
    return c, r


def test_name_endpoint_named_and_anonymous(app, client_named, engine_named):
    engine_named.action("prev", engine_named.session.id)  # title page: renaming allowed
    r = phone(app).post("/api/name", json={"name": "Amy"})
    assert r.status_code == 409 and r.json() == {"error": "not_named"}
    c = phone(client_named)
    r = c.post("/api/name", json={"name": "Amy"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["name"] == "Amy" and body["device"]
    assert "ars_did" in r.headers.get("set-cookie", "")
    r = c.post("/api/name", json={"name": "Amy B"})  # cookie now set: no new device
    assert r.status_code == 200 and "device" not in r.json()
    assert phone(client_named).post("/api/name", json={"name": ""}).status_code == 400
    assert phone(client_named).post("/api/name", json={"name": ""}).json() == {"error": "invalid"}
    assert phone(client_named).post("/api/name", content=b"[]").status_code == 400
    assert phone(client_named).post("/api/name", content=b"x" * 3000).status_code == 400


def test_name_rate_limited(client_named, engine_named):
    engine_named.action("prev", engine_named.session.id)
    c = phone(client_named)
    codes = {c.post("/api/name", json={"name": f"n{i}"}).status_code for i in range(60)}
    assert 429 in codes


def test_state_and_meta_carry_me(client_named, engine_named):
    c = phone(client_named)
    t = tok(engine_named, "q1")
    assert c.get("/api/meta").json()["named"] is True and c.get("/api/meta").json()["me"] is None
    s = c.get(f"/api/q/{t}/state").json()
    assert s["named"] is True and s["me"] is None
    c.post("/api/name", json={"name": "Amy"})
    assert c.get("/api/meta").json()["me"] == {"name": "Amy", "rejected": False, "can_change": False}
    s = c.get(f"/api/q/{t}/state").json()
    assert s["me"] == {"name": "Amy", "rejected": False, "can_change": False}
    did = next(iter(engine_named.players.guests))
    engine_named.names_checked([(did, "Amy", "rejected", "rude")], 0.1)
    assert c.get(f"/api/q/{t}/state").json()["me"] == {"name": "Amy", "rejected": True, "can_change": True}
    tb = tok(engine_named, "board")
    assert c.get(f"/api/q/{tb}/state").json()["question"]["type"] == "scoreboard"


def test_rename_is_409_during_questions(client_named, engine_named):
    c = phone(client_named)
    assert c.post("/api/name", json={"name": "Amy"}).status_code == 200  # newcomer on q1
    r = c.post("/api/name", json={"name": "Amelia"})
    assert r.status_code == 409 and r.json() == {"error": "name_locked"}
    engine_named.action("prev", engine_named.session.id)
    assert c.get("/api/meta").json()["me"] == {"name": "Amy", "rejected": False, "can_change": True}
    assert c.post("/api/name", json={"name": "Amelia"}).status_code == 200


def test_current_carries_me_in_named_runs(client_named, engine_named):
    engine_named.action("prev", engine_named.session.id)  # title page
    c = phone(client_named)
    assert c.get("/api/current").json()["me"] is None
    c.post("/api/name", json={"name": "Amy"})
    assert c.get("/api/current").json()["me"] == {"name": "Amy", "rejected": False, "can_change": True}
    did = next(iter(engine_named.players.guests))
    engine_named.names_checked([(did, "Amy", "rejected", "rude")], 0.1)
    assert c.get("/api/current").json()["me"]["rejected"] is True  # the landing page asks for another name


def test_anonymous_state_has_no_me(app, engine):
    c = phone(app)
    s = c.get(f"/api/q/{tok(engine, 'q1')}/state").json()
    assert s["named"] is False and s["me"] is None
    m = c.get("/api/meta").json()
    assert m["named"] is False and m["me"] is None
    assert {"v", "question", "status", "session_id", "has_voted", "device"} <= set(s)


def test_vote_without_name_is_409(client_named, engine_named):
    t = tok(engine_named, "q1")
    _start(engine_named)
    c = phone(client_named)
    sid = c.get(f"/api/q/{t}/state").json()["session_id"]
    r = c.post(f"/api/q/{t}/vote", json={"session_id": sid, "option": 0})
    assert r.status_code == 409 and r.json() == {"error": "name_required"}
    c.post("/api/name", json={"name": "Amy"})
    assert c.post(f"/api/q/{t}/vote", json={"session_id": sid, "option": 0}).json() == {"ok": True}


def _voters(client_named, engine_named, n):
    t = tok(engine_named, "q1")
    sid = engine_named.session.id
    for i in range(n):
        c = phone(client_named)
        c.post("/api/name", json={"name": f"P{i}"})
        assert c.post(f"/api/q/{t}/vote", json={"session_id": sid, "option": 0}).status_code == 200


def test_presenter_fastest_after_stop_only(client_named, engine_named):
    _start(engine_named)
    _voters(client_named, engine_named, 7)
    p = presenter(client_named)
    st = p.get("/api/presenter/state").json()
    assert st["named"] is True and "fastest" not in st["session"]
    engine_named.action("stop", engine_named.session.id)
    fast = p.get("/api/presenter/state").json()["session"]["fastest"]
    assert len(fast) == 5
    assert all(set(r) == {"name", "seconds"} and isinstance(r["seconds"], float) for r in fast)
    assert all(r["name"].startswith("Audience ") for r in fast)  # names not checked yet
    assert [r["seconds"] for r in fast] == sorted(r["seconds"] for r in fast)


def test_presenter_fastest_absent_in_anonymous(app, engine):
    act(app, "start")
    act(app, "stop")
    assert "fastest" not in presenter(app).get("/api/presenter/state").json()["session"]
    assert presenter(app).get("/api/presenter/state").json()["named"] is False


def test_presenter_lobby_on_title_page(client_named, engine_named):
    engine_named.action("prev", engine_named.session.id)
    assert engine_named.on_title
    for n in ("Amy", "Bob"):
        phone(client_named).post("/api/name", json={"name": n})
    p = presenter(client_named)
    lobby = p.get("/api/presenter/state").json()["lobby"]
    assert lobby["count"] == 2 and lobby["names"] == []  # pending names are hidden
    dids = list(engine_named.players.guests)
    engine_named.names_checked([(dids[0], "Amy", "ok", "")], 0.1)
    lobby = p.get("/api/presenter/state").json()["lobby"]
    assert lobby == {"count": 2, "names": ["Amy"]}
    assert p.get("/api/presenter/state").json()["names_unchecked"] is False


def test_presenter_lobby_none_in_anonymous(app, engine):
    engine.action("prev", engine.session.id)
    assert presenter(app).get("/api/presenter/state").json()["lobby"] is None


def test_presenter_scoreboard_payload(client_named, engine_named):
    _start(engine_named)
    _voters(client_named, engine_named, 3)
    engine_named.action("stop", engine_named.session.id)
    for _ in range(3):
        engine_named.action("next", engine_named.session.id)
    assert engine_named.current.type == "scoreboard"
    st = presenter(client_named).get("/api/presenter/state").json()
    rows = st["scoreboard"]
    assert len(rows) == 3 and rows[0]["place"] == 1
    assert set(rows[0]) == {"place", "name", "points", "seconds"} and rows[0]["points"] == 1
    # not on a scoreboard: no key
    engine_named.action("prev", engine_named.session.id)
    assert "scoreboard" not in presenter(client_named).get("/api/presenter/state").json()


def test_presenter_answers_have_names(client_named, engine_named):
    engine_named.action("next", engine_named.session.id)  # q2, text
    _start(engine_named)
    c = phone(client_named)
    c.post("/api/name", json={"name": "Amy"})
    did = next(iter(engine_named.players.guests))
    engine_named.names_checked([(did, "Amy", "ok", "")], 0.1)
    t = tok(engine_named, "q2")
    sid = engine_named.session.id
    assert c.post(f"/api/q/{t}/vote", json={"session_id": sid, "text": "hello"}).status_code == 200
    r = presenter(client_named).get(f"/api/presenter/answers?session_id={sid}").json()
    assert r["answers"][0]["name"] == "Amy" and "device_id" not in r["answers"][0]


def test_presenter_answers_anonymous_name_empty(app, engine):
    act(app, "next")  # q2
    act(app, "start")
    t = tok(engine, "q2")
    c = phone(app)
    sid = c.get(f"/api/q/{t}/state").json()["session_id"]
    c.post(f"/api/q/{t}/vote", json={"session_id": sid, "text": "hi"})
    r = presenter(app).get(f"/api/presenter/answers?session_id={sid}").json()
    assert r["answers"][0]["name"] == "" and "device_id" not in r["answers"][0]


def test_audience_pages_stay_small():
    from pathlib import Path

    from simple_ars import i18n

    static = Path(__file__).resolve().parent.parent / "src" / "simple_ars" / "static"
    total = sum((static / n).stat().st_size for n in
                ("landing.html", "landing.js", "audience.html", "audience.js", "audience.css"))
    assert total < 50_000
    for key in ("your_name", "join_btn", "save_name", "name_shown", "you_are", "change", "choose_another", "name_first", "start_now"):
        assert key in i18n.STRINGS, key


def test_phone_state_carries_time_limit(app, engine):
    c = phone(app)
    for q in engine.qfile.questions:
        body = c.get(f"/api/q/{tok(engine, q.id)}/state").json()
        assert body["question"]["time_limit"] == q.time_limit  # None when the question has no limit


def test_time_left_strings():
    from simple_ars import i18n

    en, zh = i18n.ui_strings("en"), i18n.ui_strings("zh-TW")
    assert en["time_left_s"] == ["{t} s left"] and en["time_left_m"] == ["{t} left"]
    assert zh["time_left_s"] == ["還剩 {t} 秒"] and zh["time_left_m"] == ["還剩 {t}"]
    assert en["time_limit_short"] == ["Time limit: {n} seconds"] and zh["time_limit_short"] == ["限時 {n} 秒"]
    assert "time_limit_rule" not in en
    assert en["quick_fire_rule"] == ["Quick-fire: {r} s to read, {a} s to answer"]
    assert zh["quick_fire_rule"] == ["快問快答：閱讀 {r} 秒，作答 {a} 秒"]
    assert en["reading_in"] == ["Voting starts in {t} s"] and zh["reading_in"] == ["{t} 秒後開始作答"]
    assert en["voting_starts_in"] == ["Voting starts in"] and zh["voting_starts_in"] == ["開始作答倒數"]
    assert en["quick_fire"] == ["Quick-fire"] and zh["quick_fire"] == ["快問快答"]
    assert en["next_quick_fire"] == ["Next: Quick-fire ▶"] and zh["next_quick_fire"] == ["下一題：快問快答 ▶"]
    assert en["speed_round"] == ["Speed round"] and zh["speed_round"] == ["搶答"]
    assert en["next_speed_round"] == ["Next: Speed round ▶"] and zh["next_speed_round"] == ["下一題：搶答 ▶"]
    assert en["speed_round_rule"] == ["Speed round: {a} s to answer"] and zh["speed_round_rule"] == ["搶答：作答 {a} 秒"]
    assert en["time_left_label"] == ["Time left"] and zh["time_left_label"] == ["剩餘時間"]


# ---- quiz -----------------------------------------------------------------


@pytest.fixture
def client_quiz(engine_quiz):
    return create_app(engine_quiz)


@pytest.fixture
def client_quiz_named(engine_quiz_named):
    return create_app(engine_quiz_named)


def _quiz_vote(app, engine, option, name=None):
    c = phone(app)
    if name:
        c.post("/api/name", json={"name": name})
    t = tok(engine, "q1")
    c.get(f"/api/q/{t}/state")  # the phone page loads first and gets its device cookie
    assert c.post(f"/api/q/{t}/vote", json={"session_id": engine.session.id, "option": option}).status_code == 200
    return c


def test_no_answer_or_you_while_voting(client_quiz, engine_quiz):
    e = engine_quiz
    _start(e)
    c = _quiz_vote(client_quiz, e, 1)
    assert "you" not in c.get(f"/api/q/{tok(e, 'q1')}/state").json()
    st = presenter(client_quiz).get("/api/presenter/state").json()
    assert st["question"]["quiz"] is True
    assert "answer" not in st["question"]
    assert "results" not in st["session"]


def test_you_after_stop(client_quiz, engine_quiz):
    e = engine_quiz
    _start(e)
    right = _quiz_vote(client_quiz, e, 1)
    wrong = _quiz_vote(client_quiz, e, 0)
    e.action("stop", e.session.id)
    t = tok(e, "q1")
    you = right.get(f"/api/q/{t}/state").json()["you"]
    assert you["answered"] is True and you["correct"] is True and you["answer"] == "B"
    assert wrong.get(f"/api/q/{t}/state").json()["you"]["correct"] is False
    nobody = phone(client_quiz).get(f"/api/q/{t}/state").json()["you"]
    assert nobody["answered"] is False and nobody["answer"] == "B"
    # a shared cache must not hand one phone's result to another
    assert right.get(f"/api/q/{t}/state").json()["you"]["correct"] is True


def test_presenter_answer_after_stop(client_quiz_named, engine_quiz_named):
    e = engine_quiz_named
    _start(e)
    _quiz_vote(client_quiz_named, e, 1, "Right")
    _quiz_vote(client_quiz_named, e, 0, "Wrong")
    e.action("stop", e.session.id)
    st = presenter(client_quiz_named).get("/api/presenter/state").json()
    assert st["question"]["answer"] == 1
    assert "results" in st["session"]
    assert len(st["session"]["fastest"]) == 1  # only the correct guest


def test_choice_without_answer_unchanged(app, engine):
    _start(engine)
    c = phone(app)
    t = tok(engine, "q1")
    c.get(f"/api/q/{t}/state")
    c.post(f"/api/q/{t}/vote", json={"session_id": engine.session.id, "option": 0})
    assert "you" not in c.get(f"/api/q/{t}/state").json()
    st = presenter(app).get("/api/presenter/state").json()
    assert st["question"]["quiz"] is False and "answer" not in st["question"]
    assert "results" in st["session"]
    engine.action("stop", engine.session.id)
    assert "you" not in c.get(f"/api/q/{t}/state").json()


def test_quiz_scoreboard_ranks_correct_over_early_wrong(sink):
    from simple_ars.questions import parse_questions
    from simple_ars.state import Engine

    text = """
title: Quiz night
language: en
audience: named
questions:
  - id: q1
    type: choice
    title: First?
    options: [A, B, C]
    answer: 2
  - id: board
    type: scoreboard
    title: Top audience
"""
    e = Engine(parse_questions(text)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    app = create_app(e)
    _start(e)
    _quiz_vote(app, e, 0, "Early")  # first, but wrong
    _quiz_vote(app, e, 1, "Later")  # later, correct
    e.names_checked([(d, n, "ok", "") for d, n in zip(e.players.guests, ("Early", "Later"))], 0.1)
    e.action("stop", e.session.id)
    e.action("next", e.session.id)
    assert e.current.type == "scoreboard"
    rows = presenter(app).get("/api/presenter/state").json()["scoreboard"]
    assert [r["name"] for r in rows][0] == "Later"
    by = {r["name"]: r for r in rows}
    assert by["Later"]["points"] == 1 and by["Early"]["points"] == 0
    assert by["Later"]["place"] < by["Early"]["place"]


# ---- theme ---------------------------------------------------------------

import hashlib
import re
from dataclasses import replace

from simple_ars import app as app_module
from simple_ars.state import Engine
from simple_ars.theme import Theme, theme_css

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>'


def themed_engine(qfile, sink, theme):
    e = Engine(replace(qfile, theme=theme), run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e


def theme_pages(engine, app):
    c = TestClient(app)
    t = engine.token_for("q1")
    return [c.get("/"), c.get(f"/q/{t}"), c.get(f"/present?key={KEY}")]


def test_pages_unchanged_without_theme(app, engine):
    t = engine.token_for("q1")
    c = TestClient(app)
    for url, name in (("/", "landing.html"), (f"/q/{t}", "audience.html"), (f"/present?key={KEY}", "present.html")):
        assert re.sub(rb"\?v=[0-9a-f]{10}", b"", c.get(url).content) == (app_module.STATIC / name).read_bytes()


def test_theme_link_and_logo_meta(qfile, sink, tmp_path):
    logo = tmp_path / "logo.svg"
    logo.write_bytes(SVG)
    theme = Theme(accent="#8a6d3b", background=None, text=None, logo=logo)
    e = themed_engine(qfile, sink, theme)
    app = create_app(e)
    css = theme_css(theme)
    h = hashlib.sha256(css.encode()).hexdigest()[:10]
    lh = hashlib.sha256(SVG).hexdigest()[:10]
    for r in theme_pages(e, app):
        assert r.status_code == 200
        assert f'<link rel="stylesheet" href="/theme.{h}.css">' in r.text
        assert f'<meta name="ars-logo" content="/theme/logo.{lh}.svg">' in r.text
        assert r.headers["cache-control"] == "no-store"
    c = TestClient(app)
    r = c.get(f"/theme.{h}.css")
    assert r.status_code == 200 and r.text == css
    assert r.headers["content-type"].startswith("text/css")
    assert "immutable" in r.headers["cache-control"]
    assert r.headers["x-content-type-options"] == "nosniff"
    r = c.get(f"/theme/logo.{lh}.svg")
    assert r.status_code == 200 and r.content == SVG
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    assert "immutable" in r.headers["cache-control"]


def test_logo_only_theme(qfile, sink, tmp_path):
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"\x89PNG fake")
    e = themed_engine(qfile, sink, Theme(accent=None, background=None, text=None, logo=logo))
    for r in theme_pages(e, create_app(e)):
        assert 'name="ars-logo"' in r.text
        assert "/theme." not in r.text
    lh = hashlib.sha256(b"\x89PNG fake").hexdigest()[:10]
    r = TestClient(create_app(e)).get(f"/theme/logo.{lh}.png")
    assert r.headers["content-type"] == "image/png" and "content-security-policy" not in r.headers


def test_stale_hash_404(qfile, sink, tmp_path, engine):
    logo = tmp_path / "logo.svg"
    logo.write_bytes(SVG)
    e = themed_engine(qfile, sink, Theme(accent="#8a6d3b", background=None, text=None, logo=logo))
    c = TestClient(create_app(e))
    assert c.get("/theme.0000000000.css").status_code == 404
    assert c.get("/theme/logo.0000000000.svg").status_code == 404
    plain = TestClient(create_app(engine))
    assert plain.get("/theme.0000000000.css").status_code == 404
    assert plain.get("/theme/logo.0000000000.svg").status_code == 404


def test_phone_budget_with_theme(qfile, sink):
    theme = Theme(accent="#8a6d3b", background="#101010", text="#eeeeee", font="rounded")
    e = themed_engine(qfile, sink, theme)
    body = TestClient(create_app(e)).get(f"/q/{e.token_for('q1')}").content
    total = len(body) + len(theme_css(theme).encode())
    total += sum((app_module.STATIC / n).stat().st_size for n in ("audience.css", "audience.js"))
    assert total < 51_200


def test_audience_css_uses_on_accent_var():
    # Button text follows the theme (--on-accent); the font comes from --font.
    css = (app_module.STATIC / "audience.css").read_text()
    root = re.search(r":root\s*\{(.*?)\}", css, re.S).group(1)
    assert re.search(r"--on-accent:\s*#ffffff", root)
    assert re.search(r"--font:\s*-apple-system", root)
    rules = css[css.index("}", css.index(":root")) + 1:]
    assert not re.search(r"(?<![-\w])color:\s*#fff(fff)?\b", rules, re.I)
    assert "color: var(--on-accent)" in rules
    assert "var(--font)" in rules


def test_time_left_in_presenter_and_phone_state(engine_timed):
    app = create_app(engine_timed)
    t = tok(engine_timed, "q1")
    c = phone(app)
    p = presenter(app)
    q = p.get("/api/presenter/state").json()["question"]
    assert q["time_limit"] == 20 and q["time_left_ms"] is None
    idle = c.get(f"/api/q/{t}/state").json()
    assert "time_left_ms" not in idle and idle["question"]["time_limit"] == 20  # phone says the limit before Start
    act(app, "start")
    engine_timed.clock.advance(2)
    q = p.get("/api/presenter/state").json()["question"]
    assert q["time_limit"] == 20 and q["time_left_ms"] == 18000
    assert c.get(f"/api/q/{t}/state").json()["time_left_ms"] == 18000


def test_no_time_left_without_time_limit(engine):
    app = create_app(engine)
    act(app, "start")
    q = presenter(app).get("/api/presenter/state").json()["question"]
    assert q["time_limit"] is None and q["time_left_ms"] is None
    assert "time_left_ms" not in phone(app).get(f"/api/q/{tok(engine, 'q1')}/state").json()


def test_state_request_after_grace_shows_stopped(engine_timed):
    app = create_app(engine_timed)
    act(app, "start")
    engine_timed.clock.advance(21)
    body = phone(app).get(f"/api/q/{tok(engine_timed, 'q1')}/state").json()
    assert body["status"] == "stopped" and "time_left_ms" not in body
    assert presenter(app).get("/api/presenter/state").json()["session"]["state"] == "stopped"


def test_quick_fire_in_presenter_and_phone_state(engine_quick):
    app = create_app(engine_quick)
    t = tok(engine_quick, "q1")
    c = phone(app)
    p = presenter(app)
    body = p.get("/api/presenter/state").json()
    assert [x["quick_fire"] for x in body["questions"]] == [True, True, False]
    assert [x["speed_round"] for x in body["questions"]] == [False, False, False]
    assert body["session"]["state"] == "reading" and body["session"]["results"] == {"counts": [0, 0, 0]}  # as idle
    q = body["question"]
    assert (q["time_limit"], q["read_time"], q["read_left_ms"], q["time_left_ms"]) == (20, 10, 10000, None)
    engine_quick.clock.advance(3)
    ph = c.get(f"/api/q/{t}/state").json()
    assert ph["status"] == "reading" and ph["read_left_ms"] == 7000 and "time_left_ms" not in ph
    assert ph["question"]["read_time"] == 10 and ph["question"]["time_limit"] == 20
    assert c.get("/api/current").json()["state"] == "reading"
    r = c.post(f"/api/q/{t}/vote", json={"session_id": ph["session_id"], "option": 0})
    assert r.status_code == 409 and r.json()["error"] == "not_open"
    engine_quick.clock.advance(7)  # reading over: the next state request opens voting
    ph = c.get(f"/api/q/{t}/state").json()
    assert ph["status"] == "voting" and ph["time_left_ms"] == 20000 and "read_left_ms" not in ph
    q = p.get("/api/presenter/state").json()["question"]
    assert q["read_left_ms"] is None and q["time_left_ms"] == 20000


def test_plain_questions_are_not_quick_fire(engine_timed):
    body = presenter(create_app(engine_timed)).get("/api/presenter/state").json()
    assert [x["quick_fire"] for x in body["questions"]] == [False, False, False]
    assert [x["speed_round"] for x in body["questions"]] == [False, False, False]
    assert body["question"]["read_time"] is None and body["question"]["read_left_ms"] is None
    ph = phone(create_app(engine_timed)).get(f"/api/q/{tok(engine_timed, 'q1')}/state").json()
    assert ph["question"]["read_time"] is None and "read_left_ms" not in ph


def test_action_checks_the_time_first(engine_quick):
    app = create_app(engine_quick)
    engine_quick.clock.advance(10)  # reading is over, no tick has run
    r = presenter(app).post("/api/presenter/action", json={"action": "stop", "session_id": engine_quick.session.id})
    assert r.status_code == 200  # Stop sees voting, not reading
    assert engine_quick.session.state == "stopped"


def test_speed_round_is_marked_in_the_question_list(engine_quick0):
    body = presenter(create_app(engine_quick0)).get("/api/presenter/state").json()
    assert [x["speed_round"] for x in body["questions"]] == [True, True, False]
    assert [x["quick_fire"] for x in body["questions"]] == [True, True, False]


# ---- math: true (decisions.md Q41) ----------------------------------------------------------------

from simple_ars.questions import parse_questions

MATH_FILE = r"""
title: 'Calculus $\int$ check'
language: zh-TW
math: true
questions:
  - id: lim
    type: choice
    title: '計算極限值 $\lim_{x\to 2}\frac{x^2-4}{x-2}$ 為何？'
    subtitle: 'Hint: $x \ne 2$'
    options: ['$0$', '$4$', '$2$', 極限不存在]
    answer: '$4$'
"""


@pytest.fixture
def math_engine(sink):
    e = Engine(parse_questions(MATH_FILE)[0], run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    return e


def _is_math(segs, i=1):
    return isinstance(segs, list) and segs[i]["m"][0] == "math"


def test_no_rich_keys_without_math(app, engine):
    p, a = presenter(app), phone(app)
    texts = [a.get("/api/meta").text, a.get(f"/api/q/{tok(engine, 'q1')}/state").text,
             p.get("/api/presenter/state").text]
    engine.action("prev", engine.session.id)
    texts.append(p.get("/api/presenter/state").text)
    assert all("_rich" not in t for t in texts)


def test_rich_fields_with_math(math_engine):
    app = create_app(math_engine)
    p, a = presenter(app), phone(app)
    meta = a.get("/api/meta").json()
    assert meta["title"] == r"Calculus $\int$ check" and _is_math(meta["title_rich"])
    assert "subtitle_rich" not in meta  # no talk subtitle
    tp = p.get("/api/presenter/state").json()["title_page"]
    assert _is_math(tp["title_rich"])
    math_engine.action("next", None)
    q = p.get("/api/presenter/state").json()["question"]
    assert _is_math(q["title_rich"]) and _is_math(q["subtitle_rich"])
    assert len(q["options_rich"]) == 4 and _is_math(q["options_rich"][1], 0)
    assert q["options_rich"][3] == [{"t": "極限不存在"}]
    s = a.get(f"/api/q/{math_engine.token_for('lim')}/state").json()["question"]
    assert s["title"].startswith("計算極限值 $") and _is_math(s["title_rich"])
    assert len(s["options_rich"]) == 4


def test_quiz_result_has_rich_answer(math_engine):
    app = create_app(math_engine)
    math_engine.action("next", None)
    t = math_engine.token_for("lim")
    a = phone(app)
    sid = a.get(f"/api/q/{t}/state").json()["session_id"]
    act(app, "start")
    assert a.post(f"/api/q/{t}/vote", json={"session_id": sid, "option": 0}).json() == {"ok": True}
    act(app, "stop")
    you = a.get(f"/api/q/{t}/state").json()["you"]
    assert you["answer"] == "$4$" and you["correct"] is False
    assert _is_math(you["answer_rich"], 0)


def test_no_html_parsing_in_static():
    for f in app_module.STATIC.glob("*.js"):
        text = f.read_text(encoding="utf-8")
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "DOMParser"):
            assert bad not in text, (f.name, bad)


def test_current_gives_cookie_without_counting_the_first_poll(app):
    tracker = app.state.preload
    c = phone(app)
    r = c.get("/api/current")
    assert "ars_did" in r.cookies and "httponly" in r.headers["set-cookie"].lower()
    assert r.json()["device"] == r.cookies["ars_did"]  # the page keeps a localStorage copy
    assert len(tracker._seen) == 0  # the new id is not recorded on the request that made it
    r2 = c.get("/api/current")  # now carries the cookie
    assert "set-cookie" not in r2.headers
    assert "device" not in r2.json()
    assert len(tracker._seen) == 1


def test_turn_sideways_string():
    from simple_ars import i18n

    assert i18n.ui_strings("en")["turn_sideways"] == ["Turn your device sideways to present"]
    assert i18n.ui_strings("zh-TW")["turn_sideways"] == ["請將裝置轉為橫向來簡報"]


def test_remote_qr_shows_current_link(app, engine):
    from simple_ars.app import remote_presenter_url
    from simple_ars.qr import qr_svg
    r = presenter(app).get("/present/qr")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert qr_svg(remote_presenter_url(engine)) in r.text
    assert remote_presenter_url(engine) == f"http://test.local/present?key={KEY}"
    assert "Don't show this on the projector." in r.text and "<script" not in r.text
    assert KEY not in r.text  # only inside the QR code, never as readable text


def test_remote_qr_needs_key(app):
    assert phone(app).get("/present/qr").status_code == 403
    assert phone(app).get("/present/qr?key=wrong").status_code == 403
    assert phone(app).get(f"/present/qr?key={KEY}").status_code == 200


def test_remote_qr_with_presenter_cookie(app):
    c = phone(app)
    c.get(f"/present?key={KEY}")  # sets the presenter cookie
    assert c.get("/present/qr").status_code == 200


def test_remote_qr_without_public_address(app, engine):
    engine.public_url = None
    r = presenter(app).get("/present/qr")
    assert r.status_code == 200 and "<svg" not in r.text
    assert "No public address yet" in r.text


def test_remote_qr_follows_new_address(app, engine):
    from simple_ars.qr import qr_svg
    engine.set_tunnel("ready", "https://new.example")
    assert qr_svg(f"https://new.example/present?key={KEY}") in presenter(app).get("/present/qr").text


def test_remote_qr_language(app, engine, sink):
    from simple_ars.questions import parse_questions
    from simple_ars.state import Engine
    from conftest import SAMPLE

    en = "Don't show this on the projector."
    zh = "請勿投影"
    assert zh not in presenter(app).get("/present/qr").text

    def page_for(lang):
        qf = parse_questions(SAMPLE.replace("language: en", f"language: {lang}"))[0]
        e = Engine(qf, run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
        e.public_url = "http://test.local"
        e.start()
        return presenter(create_app(e)).get("/present/qr").text

    t = page_for("zh-TW")
    assert zh in t and en not in t
    t = page_for("bilingual")
    assert zh in t and en in t


def test_link_lines(engine):
    from simple_ars.app import remote_link_lines
    assert remote_link_lines(engine, 8000) == [
        f"Presenter Remote: http://test.local/present?key={KEY}",
        f"Presenter Remote QR: http://localhost:8000/present/qr?key={KEY}",
    ]
    engine.public_url = None
    assert remote_link_lines(engine, 8000) == []


def test_remote_qr_key_in_address_shows_page_at_once(app):
    # No redirect: a reload started from another site (a launcher page, Muse) would not get the Strict cookie.
    c = phone(app)
    r = c.get(f"/present/qr?key={KEY}", follow_redirects=False)
    assert r.status_code == 200 and "<svg" in r.text
    cookie = r.headers["set-cookie"].lower()
    from simple_ars.app import PRESENTER_COOKIE
    assert f"{PRESENTER_COOKIE}=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    # one line of script takes the key out of the address bar, as /present does
    assert r.text.count("<script") == 1 and 'history.replaceState(null, "", "/present/qr")' in r.text
    assert c.get("/present/qr").status_code == 200  # a reload works with the cookie
    assert phone(app).get("/present/qr?key=wrong", follow_redirects=False).status_code == 403


def test_remote_qr_without_key_in_address_has_no_script(app):
    r = presenter(app).get("/present/qr", follow_redirects=False)  # header: nothing to take out of the address bar
    assert r.status_code == 200 and "<script" not in r.text


def test_remote_qr_bilingual_marks_chinese_line(app, engine, sink):
    from simple_ars.questions import parse_questions
    from simple_ars.state import Engine
    from conftest import SAMPLE

    def page_for(lang):
        qf = parse_questions(SAMPLE.replace("language: en", f"language: {lang}"))[0]
        e = Engine(qf, run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
        e.public_url = "http://test.local"
        e.start()
        return presenter(create_app(e)).get("/present/qr").text

    assert '<p lang="zh-Hant-TW">' in page_for("bilingual")
    assert '<html lang="en">' in page_for("bilingual")
    assert '<html lang="zh-Hant-TW">' in page_for("zh-TW")
    assert "zh-Hant-TW" not in presenter(app).get("/present/qr").text


# ---- select-all ------------------------------------------------------------


@pytest.fixture
def client_multi(engine_multi):
    return create_app(engine_multi)


@pytest.fixture
def client_multi_quiz(engine_multi_quiz):
    return create_app(engine_multi_quiz)


def _multi_vote(app, engine, options):
    c = phone(app)
    t = tok(engine, "q1")
    c.get(f"/api/q/{t}/state")
    r = c.post(f"/api/q/{t}/vote", json={"session_id": engine.session.id, "options": options})
    return c, r


def test_vote_options_api(client_multi, engine_multi):
    e = engine_multi
    _start(e)
    c, r = _multi_vote(client_multi, e, [0, 2])
    assert r.status_code == 200
    t = tok(e, "q1")
    again = c.post(f"/api/q/{t}/vote", json={"session_id": e.session.id, "options": [1]})
    assert again.status_code == 409 and again.json()["error"] == "already_voted"
    _, bad = _multi_vote(client_multi, e, "x")
    assert bad.status_code == 400 and bad.json()["error"] == "invalid"


def test_question_json_multi_flag(client_multi, engine_multi, app, engine):
    t = tok(engine_multi, "q1")
    assert phone(client_multi).get(f"/api/q/{t}/state").json()["question"]["multi"] is True
    assert presenter(client_multi).get("/api/presenter/state").json()["question"]["multi"] is True
    t1 = tok(engine, "q1")
    assert "multi" not in phone(app).get(f"/api/q/{t1}/state").json()["question"]
    assert "multi" not in presenter(app).get("/api/presenter/state").json()["question"]


def test_presenter_answers_after_stop_multi(client_multi_quiz, engine_multi_quiz):
    e = engine_multi_quiz
    _start(e)
    _multi_vote(client_multi_quiz, e, [0, 2])
    st = presenter(client_multi_quiz).get("/api/presenter/state").json()
    assert st["question"]["quiz"] is True
    assert "answers" not in st["question"] and "results" not in st["session"]
    e.action("stop", e.session.id)
    st = presenter(client_multi_quiz).get("/api/presenter/state").json()
    assert st["question"]["answers"] == [0, 2]
    assert "answer" not in st["question"]
    assert st["session"]["count"] == 1


def test_named_multi_quiz_podium_only_exact(sink):
    from conftest import MULTI_QUIZ, make_engine

    e = make_engine(MULTI_QUIZ.replace("language: en\n", "language: en\naudience: named\nai_moderation: false\n"), sink)
    app = create_app(e)
    t = tok(e, "q1")
    guests = {}
    for name in ("Exact", "Partial", "Superset"):
        c = phone(app)
        c.get(f"/api/q/{t}/state")
        assert _name(app, name, c)[1].status_code == 200
        guests[name] = c
    _start(e)
    for name, opts in (("Exact", [0, 2]), ("Partial", [0]), ("Superset", [0, 1, 2])):
        r = guests[name].post(f"/api/q/{t}/vote", json={"session_id": e.session.id, "options": opts})
        assert r.status_code == 200, r.text
    e.action("stop", e.session.id)
    st = presenter(app).get("/api/presenter/state").json()
    assert [f["name"] for f in st["session"]["fastest"]] == ["Exact"]


def test_phone_you_multi(client_multi_quiz, engine_multi_quiz):
    e = engine_multi_quiz
    _start(e)
    right, _ = _multi_vote(client_multi_quiz, e, [0, 2])
    part, _ = _multi_vote(client_multi_quiz, e, [0])
    e.action("stop", e.session.id)
    t = tok(e, "q1")
    you = right.get(f"/api/q/{t}/state").json()["you"]
    assert you["answer"] == "Red, Blue" and you["correct"] is True and "letter" not in you
    assert part.get(f"/api/q/{t}/state").json()["you"]["correct"] is False


# Key sets of sample-quiz.yaml question 1, taken before select-all was added.
_Q_IDLE = {"hide_results", "id", "options", "quiz", "read_left_ms", "read_time", "subtitle", "time_left_ms",
           "time_limit", "title", "token", "type"}
_TOP = {"ai_available", "ai_busy", "ai_off", "code", "current_index", "language", "named", "names_unchecked",
        "public_host", "public_url", "qr", "question", "questions", "reload_error", "session", "title",
        "title_page", "tunnel_restarts", "tunnel_status", "ui", "v"}


def test_single_choice_json_unchanged(sink):
    from pathlib import Path

    from conftest import make_engine

    e = make_engine((Path(__file__).parent.parent / "questions" / "sample-quiz.yaml").read_text("utf-8"), sink)
    p = presenter(create_app(e))
    t = tok(e, e.current.id)
    phone_q = phone(create_app(e)).get(f"/api/q/{t}/state").json()["question"]
    assert set(phone_q) == {"title", "subtitle", "type", "options", "time_limit", "read_time"}
    s = p.get("/api/presenter/state").json()
    assert set(s) == _TOP and set(s["question"]) == _Q_IDLE
    assert set(s["session"]) == {"ai_failed", "count", "hidden_terms", "id", "results", "sort", "state"}
    e.action("start", e.session.id)
    s = p.get("/api/presenter/state").json()
    assert set(s["question"]) == _Q_IDLE
    assert set(s["session"]) == {"ai_failed", "count", "hidden_terms", "id", "sort", "state"}
    e.action("stop", e.session.id)
    s = p.get("/api/presenter/state").json()
    assert set(s["question"]) == _Q_IDLE | {"answer"} and s["question"]["answer"] == 0


# ---- info pages

TEXT_PAGE = """
title: Pages
language: en
{math}questions:
  - id: c1
    type: choice
    title: Pick?
    subtitle: Small print
    options: [A, B]
  - id: p1
    type: page
    title: Break
    subtitle: Ten minutes
    text: |
      Back at $x$ o'clock

      - Coffee
      - Tea
"""


def _text_page_app(sink, math=False):
    from simple_ars.questions import parse_questions
    from simple_ars.state import Engine
    qf = parse_questions(TEXT_PAGE.format(math="math: true\n" if math else ""))[0]
    e = Engine(qf, run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e, create_app(e)


def test_phone_on_info_page_sees_waiting_only(sink):
    e, app = _text_page_app(sink)
    a = phone(app)
    q = a.get(f"/api/q/{tok(e, 'c1')}/state").json()["question"]
    assert set(q) == {"title", "subtitle", "type", "options", "time_limit", "read_time"}
    act(app, "next")
    raw = a.get(f"/api/q/{tok(e, 'p1')}/state").text
    s = json.loads(raw)
    assert s["question"]["type"] == "page" and s["question"]["title"] == ""
    assert not any(k in s["question"] for k in ("text_lines", "page_image", "subtitle", "subtitle_rich", "title_rich"))
    # Nothing of the page reaches a phone: not its title, subtitle or text, here or where phones follow it.
    other, cur = a.get(f"/api/q/{tok(e, 'c1')}/state").text, a.get("/api/current").text
    for words in ("Break", "Ten minutes", "Coffee", "o'clock"):
        assert words not in raw and words not in other and words not in cur
    assert json.loads(other)["current"]["title"] == "" and json.loads(cur)["title"] == ""
    assert s["status"] == "idle"
    vote = a.post(f"/api/q/{tok(e, 'p1')}/vote", json={"session_id": s["session_id"], "option": 0})
    assert vote.status_code == 409


def test_presenter_text_page_json(sink):
    e, app = _text_page_app(sink)
    p = presenter(app)
    assert "text_lines" not in p.get("/api/presenter/state").json()["question"]
    act(app, "next")
    q = p.get("/api/presenter/state").json()["question"]
    assert q["type"] == "page" and q["title"] == "Break" and q["subtitle"] == "Ten minutes"
    assert q["token"] == tok(e, "p1") and "page_image" not in q and "image" not in q
    assert q["text_lines"] == [{"bullet": False, "text": "Back at $x$ o'clock"}, {"bullet": False, "text": ""},
                               {"bullet": True, "text": "Coffee"}, {"bullet": True, "text": "Tea"}]
    for action in ("start", "stop", "clear"):
        assert act(app, action).json()["error"] == "not_allowed"


def test_presenter_text_page_rich_with_math(sink):
    e, app = _text_page_app(sink, math=True)
    act(app, "next")
    lines = presenter(app).get("/api/presenter/state").json()["question"]["text_lines"]
    assert _is_math(lines[0]["rich"]) and lines[2]["rich"] == [{"t": "Coffee"}]


def test_phone_json_for_questions_and_title_page_unchanged(app, engine):
    a = phone(app)
    cur = a.get("/api/current").json()
    assert {k: cur[k] for k in ("token", "title", "state")} == {"token": tok(engine, "q1"), "title": "First?",
                                                                "state": "idle"}
    s = a.get(f"/api/q/{tok(engine, 'q2')}/state").json()
    assert s["question"]["title"] == "Second?" and s["current"]["title"] == "First?"


def test_ui_has_scoreboard_string():
    from simple_ars import i18n

    assert i18n.ui_strings("en")["scoreboard"][0] == "Scoreboard"
    assert i18n.ui_strings("zh-TW")["scoreboard"][0] == "排行榜"


# ---- page language ---------------------------------------------------------

def _lang_app(sink, lang, title="First?"):
    from simple_ars.questions import parse_questions
    from conftest import SAMPLE

    text = SAMPLE.replace("language: en", f"language: {lang}").replace("title: First?", f"title: {title}")
    e = Engine(parse_questions(text)[0], run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e, create_app(e)


def _html_langs(e, app):
    c = TestClient(app)
    pages = [c.get("/"), c.get(f"/q/{e.token_for('q1')}"), c.get(f"/present?key={KEY}")]
    return {re.search(r'<html lang="([^"]+)">', p.text).group(1) for p in pages}


def test_pages_declare_the_files_language(sink):
    # A Chinese page marked lang="en" makes browsers set to Chinese offer to translate it.
    assert _html_langs(*_lang_app(sink, "zh-TW")) == {"zh-Hant-TW"}
    assert _html_langs(*_lang_app(sink, "en")) == {"en"}


def test_bilingual_pages_follow_the_talks_own_text(sink):
    assert _html_langs(*_lang_app(sink, "bilingual", "你最喜歡哪一個？")) == {"zh-Hant-TW"}
    assert _html_langs(*_lang_app(sink, "bilingual", "Which one?")) == {"en"}


def _credit_links(e, app):
    c = TestClient(app)
    pages = [c.get("/"), c.get(f"/q/{e.token_for('q1')}")]
    return {re.search(r'<footer class="credit">.*?href="([^"]+)"', p.text).group(1) for p in pages}


def test_phone_credit_links_to_the_website_in_the_files_language(sink):
    en, zh = "https://samsonchen.github.io/simple-ars/", "https://samsonchen.github.io/simple-ars/zh-tw/"
    assert _credit_links(*_lang_app(sink, "en")) == {en}
    assert _credit_links(*_lang_app(sink, "zh-TW")) == {zh}
    assert _credit_links(*_lang_app(sink, "bilingual", "你最喜歡哪一個？")) == {en}

def test_html_lang_of_question_file():
    from simple_ars.questions import parse_questions
    from conftest import SAMPLE

    def lang(language, title="First?"):
        text = SAMPLE.replace("language: en", f"language: {language}").replace("title: First?", f"title: {title}")
        return parse_questions(text)[0].html_lang

    assert lang("en", "你好") == "en"
    assert lang("zh-TW") == "zh-Hant-TW"
    assert lang("bilingual") == "en"
    assert lang("bilingual", "你好") == "zh-Hant-TW"


# ---- audience count on the title page (anonymous runs) ---------------------

def _title_engine(sink):
    from simple_ars.questions import parse_questions
    from conftest import SAMPLE

    e = Engine(parse_questions(SAMPLE)[0], run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    return e


def test_title_page_counts_phones_that_joined(sink):
    e = _title_engine(sink)
    app = create_app(e)
    p = presenter(app)
    first = p.get("/api/presenter/state")
    assert first.json()["joined"] == 0
    for _ in range(2):
        c = phone(app)
        dev = c.get("/api/current").json()["device"]
        c.get("/api/current", headers={"X-ARS-Device": dev})  # counted from the poll that carries its id
        c.get("/api/current")
    again = p.get("/api/presenter/state", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 200 and again.json()["joined"] == 2
    e.action("next", None)
    assert "joined" not in p.get("/api/presenter/state").json()


def test_named_title_page_keeps_its_own_count(sink):
    from simple_ars.questions import parse_questions
    from conftest import NAMED

    e = Engine(parse_questions(NAMED)[0], run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    body = presenter(create_app(e)).get("/api/presenter/state").json()
    assert "joined" not in body and body["lobby"] is not None


def test_state_reports_sent_count_on_multi_text(engine_multi_text):
    e = engine_multi_text
    app = create_app(e)
    _start(e)
    c = phone(app)
    t = tok(e, "q2")
    assert c.get(f"/api/q/{t}/state").json()["sent"] == 0
    for n in (1, 2):
        r = c.post(f"/api/q/{t}/vote", json={"session_id": e.session.id, "text": f"a{n}", "send_id": f"s{n}"})
        assert r.status_code == 200
    body = c.get(f"/api/q/{t}/state").json()
    assert body["sent"] == 2 and body["has_voted"] is False
    assert "multi" not in body["question"]
    no_id = c.post(f"/api/q/{t}/vote", json={"session_id": e.session.id, "text": "x"})
    assert no_id.status_code == 400 and no_id.json()["error"] == "invalid"


# ---- answer list (word_cloud: false) -----------------------------------------

LIST_FILE = """
title: Test talk
language: en
questions:
  - id: t1
    type: text
    title: Questions?
    word_cloud: false
    multiple: true
"""


def _list_app(sink, text=LIST_FILE, ai=True):
    from conftest import make_engine
    e = make_engine(text, sink)
    e.ai_available = ai
    e.action("start", e.session.id)
    return e, create_app(e)


def _send_list(e, *texts):
    for t in texts:
        e.vote(e.current, device_id="d1", session_id=e.session.id, text=t, send_id=f"s{len(e.session.votes) + 1}")


def _grouped(covered):
    return {"covered": covered, "terms": [{"label": "t", "lines": ["t"], "theme": "",
                                           "ids": [f"a{i + 1}" for i in range(covered)]}],
            "themes": [], "hidden": {}}


def test_list_answer_waits_for_grouping_api(sink):
    e, app = _list_app(sink)
    _send_list(e, "one")
    p = presenter(app)
    r = p.get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert r["answers"] == [] and r["pending"] == 1
    st = p.get("/api/presenter/state").json()["session"]
    assert st["pending"] == 1 and st["count"] == 1


def test_list_answer_shown_after_grouping_covers_it(sink):
    e, app = _list_app(sink)
    _send_list(e, "one", "two")
    e.set_grouping(e.session, _grouped(1), seconds=1.0)
    p = presenter(app)
    r = p.get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert [a["text"] for a in r["answers"]] == ["one"] and r["pending"] == 1
    assert all(a["pending"] is False for a in r["answers"])


def test_list_newest_first_without_sort(sink):
    e, app = _list_app(sink, ai=False)
    _send_list(e, "one", "two", "three")
    r = presenter(app).get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert [a["text"] for a in r["answers"]] == ["three", "two", "one"] and r["pending"] == 0
    assert presenter(app).get("/api/presenter/state").json()["session"]["pending"] == 0


def test_list_with_sort_puts_new_answers_on_top(sink):
    e, app = _list_app(sink, LIST_FILE + "    sort_answers: best first\n", ai=False)
    _send_list(e, "one", "two", "three")
    e.set_sorting(e.session, {"order": ["a2", "a1", "a3"], "picked": 0, "brief": ""}, seconds=1.0)
    _send_list(e, "four", "five")
    r = presenter(app).get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert [a["text"] for a in r["answers"]] == ["five", "four", "two", "one", "three"]


def test_list_resort_keeps_the_last_brief_and_picked(sink):
    e, app = _list_app(sink, LIST_FILE + "    sort_answers: pick the best\n")
    _send_list(e, "one", "two")
    e.set_grouping(e.session, _grouped(2), seconds=1.0)
    e.set_sorting(e.session, {"order": ["a2", "a1"], "picked": 1, "brief": "Best first"}, seconds=1.0, covered=2)
    _send_list(e, "three")
    e.set_grouping(e.session, _grouped(3), seconds=1.0)
    e.sort_busy = True  # the re-sort is running
    p = presenter(app)
    r = p.get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert r["sort"] == {"status": "pending", "brief": "Best first", "picked": 1}
    assert [(a["text"], a["rank"]) for a in r["answers"]] == [("three", None), ("two", 1), ("one", 2)]
    assert p.get("/api/presenter/state").json()["session"]["sort_busy"] is True
    e.sort_busy = False
    e.sorting_failed(e.session, "x")
    e.sorting_failed(e.session, "x")
    r = p.get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert r["sort"] == {"status": "failed", "brief": "Best first", "picked": 1}
    assert p.get("/api/presenter/state").json()["session"]["sort_busy"] is False


def test_cloud_question_has_no_pending_in_state(app, engine):
    act(app, "next")
    session = presenter(app).get("/api/presenter/state").json()["session"]
    assert "pending" not in session and "sort_busy" not in session


def test_hide_answer_through_api(sink):
    e, app = _list_app(sink, ai=False)
    _send_list(e, "one")
    r = act(app, "hide_answer", answer="a1")
    assert r.status_code == 200
    r = presenter(app).get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert r["answers"][0]["hidden"] is True and r["answers"][0]["moderated"] is False
    assert act(app, "hide_answer", answer="a9").status_code == 409


def test_presenter_answers_say_which_the_ai_hid(sink):
    e, app = _list_app(sink)
    _send_list(e, "one")
    e.set_grouping(e.session, {"covered": 1, "terms": [], "themes": [], "hidden": {"a1": "rude"}}, seconds=1.0)
    a = presenter(app).get(f"/api/presenter/answers?session_id={e.session.id}").json()["answers"][0]
    assert a["hidden"] is True and a["moderated"] is True  # the page gives this row no tap


def test_unchecked_list_answer_text_not_in_presenter_state(sink):
    e, app = _list_app(sink)
    _send_list(e, "zebrafish secret")
    p = presenter(app)
    assert "zebrafish" not in json.dumps(p.get("/api/presenter/state").json())
    e.set_grouping(e.session, {"covered": 1, "terms": [{"label": "fish", "lines": ["fish"], "theme": "",
                                                        "ids": ["a1"]}], "themes": [], "hidden": {}}, seconds=1.0)
    _send_list(e, "walrus secret")  # past the grouping's coverage: raw-term fallback must not leak it either
    body = json.dumps(p.get("/api/presenter/state").json())
    assert "walrus" not in body and "fish" in body
    e.action("stop", e.session.id)
    assert "walrus" not in json.dumps(p.get("/api/presenter/state").json())


def test_list_question_payload_for_the_presenter_page(sink):
    e, app = _list_app(sink, ai=False)
    _send_list(e, "one", "two")
    p = presenter(app)
    st = p.get("/api/presenter/state").json()
    assert st["question"]["word_cloud"] is False and "multi" not in st["question"]
    assert st["session"]["hidden_answers"] == []
    act(app, "hide_answer", answer="a2")
    assert p.get("/api/presenter/state").json()["session"]["hidden_answers"] == ["a2"]


def test_cloud_question_payload_has_no_list_keys(app, engine):
    act(app, "next")
    st = presenter(app).get("/api/presenter/state").json()
    assert "word_cloud" not in st["question"] and "hidden_answers" not in st["session"]


def test_presenter_questions_say_which_open_at_once(sink):
    from conftest import make_engine
    e = make_engine(LIST_FILE.replace("    multiple: true\n", "    multiple: true\n    time_limit: [0, 0]\n")
                    + "  - id: t2\n    type: text\n    title: Timed\n    time_limit: [0, 20]\n", sink)
    qs = presenter(create_app(e)).get("/api/presenter/state").json()["questions"]
    assert [(x["opens_now"], x["speed_round"], x["quick_fire"]) for x in qs] == [(True, False, True), (False, True, True)]


def test_presenter_list_strings():
    from simple_ars import i18n

    en, zh = i18n.ui_strings("en"), i18n.ui_strings("zh-TW")
    assert en["checking_n"] == ["{n} being checked"] and zh["checking_n"] == ["{n} 則審核中"]
    assert en["next_opens_now"] == ["Next: answering opens ▶"] and zh["next_opens_now"] == ["下一題：直接開放作答 ▶"]


def test_state_counts_people_and_answers_on_multi_text(engine_multi_text):
    e = engine_multi_text
    app = create_app(e)
    _start(e)
    t = tok(e, "q2")
    for who, n in (("a", 3), ("b", 1)):
        c = phone(app)  # one phone each
        c.get(f"/api/q/{t}/state")  # gets its device cookie
        for i in range(n):
            r = c.post(f"/api/q/{t}/vote", json={"session_id": e.session.id, "text": f"{who}{i}", "send_id": f"s{i}"})
            assert r.status_code == 200
    s = presenter(app).get("/api/presenter/state").json()["session"]
    assert s["count"] == 4 and s["people"] == 2


def test_state_has_no_people_count_on_one_answer_questions(engine):
    app = create_app(engine)
    _start(engine)
    s = presenter(app).get("/api/presenter/state").json()["session"]
    assert "people" not in s


def test_present_page_always_served_and_key_box_apis_stay_locked(app):
    c = phone(app)
    r = c.get("/present")
    assert r.status_code == 200 and "present.js" in r.text and "ars_pk" not in r.headers.get("set-cookie", "")
    r = c.get("/present?key=wrong")
    assert r.status_code == 200 and "set-cookie" not in r.headers
    assert c.get("/api/presenter/state").status_code == 403



def test_wrong_keys_pause_with_429_and_retry_after(app):
    c = phone(app)
    for _ in range(8):
        assert c.get("/api/presenter/state", headers={"X-ARS-Key": "bad-key"}).status_code == 403
    r = c.get("/api/presenter/state", headers={"X-ARS-Key": KEY})
    assert r.status_code == 429 and r.headers["retry-after"] == "60"


def test_goto_opens_a_question_by_id_without_a_session_id(app, engine):
    p = presenter(app)
    assert p.post("/api/presenter/action", json={"action": "goto", "question": "q3"}).json() == {"ok": True}
    assert engine.current.id == "q3"
    assert p.get("/api/presenter/state").json()["question"]["id"] == "q3"
    v = engine.v
    assert p.post("/api/presenter/action", json={"action": "goto", "question": "q3"}).json() == {"ok": True}
    assert engine.v == v  # the question already shown: nothing changes


def test_goto_unknown_question_is_404(app, engine):
    p = presenter(app)
    r = p.post("/api/presenter/action", json={"action": "goto", "question": "nope"})
    assert r.status_code == 404 and r.json() == {"error": "unknown_question"}
    assert p.post("/api/presenter/action", json={"action": "goto"}).status_code == 404
    assert engine.current.id == "q1"


def test_goto_title_page(app, engine):
    p = presenter(app)
    assert p.post("/api/presenter/action", json={"action": "goto", "question": "title"}).json() == {"ok": True}
    assert engine.on_title
    assert p.get("/api/presenter/state").json()["question"] is None


def test_goto_needs_the_presenter_key(app):
    assert phone(app).post("/api/presenter/action", json={"action": "goto", "question": "q3"}).status_code == 403


def test_wrong_key_in_address_counts_once(app):
    c = phone(app)
    c.get("/present?key=wrong")  # the page itself does not count
    for _ in range(7):
        assert c.get("/api/presenter/state", headers={"X-ARS-Key": "bad-key"}).status_code == 403
    # 7 counted tries, not 8: the right key still works
    assert c.get("/api/presenter/state", headers={"X-ARS-Key": KEY}).status_code == 200


def test_stale_cookie_is_not_a_wrong_try(app):
    c = phone(app)
    c.cookies.set("ars_pk", "old-run-key")
    for _ in range(20):
        assert c.get("/api/presenter/state").status_code == 403
    assert c.get("/api/presenter/state", headers={"X-ARS-Key": KEY}).status_code == 200


def test_explicit_key_beats_a_stale_cookie(app):
    c = phone(app)
    c.cookies.set("ars_pk", "old-run-key")
    assert c.get(f"/api/presenter/state?key={KEY}").status_code == 200


def test_pages_name_their_scripts_by_content(app, monkeypatch, tmp_path):
    """Cloudflare tells browsers to keep /static files for 4 hours on a presenter's own domain, whatever we say. A new
    script has a new address, so an updated simple-ars never runs with an old one."""
    import hashlib
    import re
    import shutil

    from simple_ars import app as app_module

    def links(path):
        html = phone(app).get(path).text
        found = re.findall(r'"/static/([a-z]+\.(?:js|css))(\?v=[0-9a-f]{10})?"', html)
        assert len(found) == 2 and all(v for _, v in found), (path, found)
        return dict(found)

    for path in ("/", "/present"):
        for name, v in links(path).items():
            r = phone(app).get(f"/static/{name}{v}")
            assert r.status_code == 200 and v == "?v=" + hashlib.sha256(r.content).hexdigest()[:10]
    before = links("/present")
    shutil.copytree(app_module.STATIC, tmp_path / "static")
    with (tmp_path / "static" / "present.js").open("a") as f:
        f.write("// newer\n")
    monkeypatch.setattr(app_module, "STATIC", tmp_path / "static")
    after = links("/present")
    assert after["present.js"] != before["present.js"] and after["app.css"] == before["app.css"]


def test_static_files_are_checked_before_a_saved_copy_is_used(app):
    """After an update, a browser must not run an older present.js from its cache."""
    client = phone(app)
    r = client.get("/static/present.js")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache" and r.headers.get("etag")
    again = client.get("/static/present.js", headers={"If-None-Match": r.headers["etag"]})
    assert again.status_code == 304
