from fastapi.testclient import TestClient

from simple_ars.pictures import PictureStore
from simple_ars.preload import PreloadTracker, WINDOW_S, next_key
from test_pictures_api import act, app_pictures, engine_pictures, presenter  # noqa: F401

K = "0123456789"


def test_next_key_stable_and_empty():
    a = next_key(["/pic/a.png", "/pic/b.png"])
    assert a == next_key(["/pic/a.png", "/pic/b.png"]) and len(a) == 10
    assert a != next_key(["/pic/b.png", "/pic/a.png"])
    assert next_key([]) == ""


def test_counts_named_and_anonymous():
    t = PreloadTracker()
    for d in ("d1", "d2", "d3"):
        t.seen(d, K, now=0)
    t.seen("d4", "abcdefabcd", now=0)
    assert t.counts(K, None, now=1) == (3, None)
    assert t.counts(K, {"d1", "d2", "d4", "d9"}, now=1) == (2, 3)


def test_window_drops_gone_phones():
    t = PreloadTracker()
    t.seen("d1", K, now=0)
    assert t.counts(K, {"d1"}, now=WINDOW_S - 1) == (1, 1)
    assert t.counts(K, {"d1"}, now=WINDOW_S + 1) == (0, 0)


def test_prune_at_most_once_per_second_but_counts_stay_right():
    t = PreloadTracker()
    t.seen("a", K, now=0)
    t.seen("b", K, now=WINDOW_S - 0.5)  # prunes at 29.5 s: "a" is still in the window
    # 0.7 s later: no prune yet, so "a" (now past the window) is still kept but not counted.
    assert t.counts(K, None, now=WINDOW_S + 0.2) == (1, None)
    assert t.counts(K, {"a", "b"}, now=WINDOW_S + 0.2) == (1, 1)
    assert "a" in t._seen
    t.counts(K, None, now=WINDOW_S + 0.6)  # a second after the last prune: "a" is dropped
    assert "a" not in t._seen


def test_old_key_not_ready():
    t = PreloadTracker()
    t.seen("d1", K, now=0)
    assert t.counts("fedcba9876", None, now=1) == (0, None)
    t.seen("d1", None, now=2)  # a later poll without the header resets it
    assert t.counts(K, None, now=3) == (0, None)


def test_tracker_ignores_missing_device_and_junk_key():
    t = PreloadTracker()
    t.seen(None, K, now=0)
    assert t.counts(K, {"x"}, now=0) == (0, 0)
    t.seen("d", "<script>", now=0)
    assert t.counts(K, {"d"}, now=0) == (0, 1)


def _phone(app, device="dev1234567890abcdef"):
    return TestClient(app, headers={"X-ARS-Device": device})


def test_next_pictures_while_voting(app_pictures, engine_pictures):
    store = PictureStore.load(engine_pictures.qfile.questions)[0]
    engine_pictures.action("next", None)
    engine_pictures.action("start", engine_pictures.session.id)
    state = TestClient(app_pictures).get(f"/api/q/{engine_pictures.token_for('q1')}/state").json()
    urls = store.urls(engine_pictures.qfile.questions[1])
    assert state["next_pictures"] == urls and state["next_key"] == next_key(urls)


def test_ready_header_counts_on_304(app_pictures, engine_pictures):
    engine_pictures.action("next", None)
    engine_pictures.action("start", engine_pictures.session.id)
    p, ph = presenter(app_pictures), _phone(app_pictures)
    key = ph.get("/api/current").json()["next_key"]
    assert p.get("/api/presenter/state").json()["preload"] == {"ready": 0, "total": None}
    url = f"/api/q/{engine_pictures.token_for('q1')}/state"
    first = ph.get(url)
    etag = first.headers["etag"]
    r = ph.get(url, headers={"If-None-Match": etag, "X-ARS-Ready": key})
    assert r.status_code == 304
    assert p.get("/api/presenter/state").json()["preload"] == {"ready": 1, "total": None}


def test_counts_do_not_bump_v_and_change_etag(app_pictures, engine_pictures):
    engine_pictures.action("next", None)
    p, ph = presenter(app_pictures), _phone(app_pictures)
    v = engine_pictures.v
    key = ph.get("/api/current").json()["next_key"]
    e0 = p.get("/api/presenter/state").headers["etag"]
    ph.get("/api/current", headers={"X-ARS-Ready": key})
    r = p.get("/api/presenter/state", headers={"If-None-Match": e0})
    assert r.status_code == 200 and r.headers["etag"] != e0
    assert engine_pictures.v == v
    assert p.get("/api/presenter/state", headers={"If-None-Match": r.headers["etag"]}).status_code == 304


def test_no_preload_without_next_pictures(app_pictures, engine_pictures):
    p = presenter(app_pictures)
    engine_pictures.action("next", None)
    engine_pictures.action("next", engine_pictures.session.id)  # q2: next is q3, no pictures
    assert "preload" not in p.get("/api/presenter/state").json()
    engine_pictures.action("next", engine_pictures.session.id)  # last
    assert "preload" not in p.get("/api/presenter/state").json()


def test_joined_counts_every_phone_ever_seen():
    t = PreloadTracker()
    t.seen("d1", None, now=0)
    t.seen("d1", None, now=1)
    t.seen("d2", None, now=2)
    t.seen(None, None, now=3)
    assert t.joined() == 2
    t.counts(K, None, now=WINDOW_S * 10)  # gone quiet: still joined
    assert t.joined() == 2
