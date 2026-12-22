"""Wrong presenter keys from a shared address must not pause the presenter (decisions.md Q66, amended 2026-12-22).

Behind a Pinggy tunnel every request reaches the engine from 127.0.0.1 with no visitor address, and a classroom
behind one Wi-Fi shares one address: the presenter's browser is told apart by its own random visitor id."""

from fastapi.testclient import TestClient

from simple_ars.app import create_app
from simple_ars.keyguard import visitor_of

KEY = "k" * 24
PRESENTER_ID = "p" * 22
GUESSER_ID = "g" * 22


def through_tunnel(app, **kw):
    """A browser whose requests come in through an ssh tunnel (Pinggy): from 127.0.0.1, no address header."""
    return TestClient(app, client=("127.0.0.1", 40000), **kw)


def test_wrong_keys_from_others_behind_one_address_do_not_pause_the_presenter(engine):
    app = create_app(engine)
    presenter = through_tunnel(app, headers={"X-ARS-Key": KEY, "X-ARS-Visitor": PRESENTER_ID})
    assert presenter.get("/api/presenter/state").status_code == 200
    guesser = through_tunnel(app, headers={"X-ARS-Visitor": GUESSER_ID})
    codes = [guesser.get("/api/presenter/state", headers={"X-ARS-Key": f"wrong{i}"}).status_code for i in range(9)]
    assert codes[-1] == 429  # the guesser is paused
    assert presenter.get("/api/presenter/state").status_code == 200  # the presenter is not


def test_a_guesser_changing_its_id_still_meets_the_total_limit(engine):
    app = create_app(engine)
    presenter = through_tunnel(app, headers={"X-ARS-Key": KEY, "X-ARS-Visitor": PRESENTER_ID})
    assert presenter.get("/api/presenter/state").status_code == 200
    codes = [through_tunnel(app).get("/api/presenter/state",
                                     headers={"X-ARS-Key": f"wrong{i}", "X-ARS-Visitor": f"{i:022d}"}).status_code
             for i in range(41)]
    assert codes[-1] == 429  # 40 wrong keys in all pause everyone not known to have the right key
    stranger = through_tunnel(app, headers={"X-ARS-Key": KEY, "X-ARS-Visitor": "n" * 22})
    assert stranger.get("/api/presenter/state").status_code == 429  # even with the right key: no hint
    assert presenter.get("/api/presenter/state").status_code == 200  # the presenter goes on


def test_the_page_gives_each_browser_a_visitor_cookie(engine):
    c = through_tunnel(create_app(engine))
    r = c.get("/present")
    assert r.status_code == 200 and len(r.cookies.get("ars_vid") or "") >= 16
    again = c.get("/present")
    assert "ars_vid" not in again.cookies  # kept, not replaced


class Req:
    def __init__(self, host, cf=None, vid=None, cookie=None):
        self.client = type("C", (), {"host": host})()
        self.headers = {k: v for k, v in (("cf-connecting-ip", cf), ("x-ars-visitor", vid)) if v}
        self.cookies = {"ars_vid": cookie} if cookie else {}


def test_visitor_is_the_address_plus_the_browser_id():
    assert visitor_of(Req("127.0.0.1", cf="9.9.9.9", vid=PRESENTER_ID)) == "9.9.9.9 " + PRESENTER_ID
    assert visitor_of(Req("127.0.0.1", cookie=PRESENTER_ID)) == "127.0.0.1 " + PRESENTER_ID
    assert visitor_of(Req("127.0.0.1", vid=PRESENTER_ID, cookie=GUESSER_ID)) == "127.0.0.1 " + PRESENTER_ID
    assert visitor_of(Req("192.168.1.5")) == "192.168.1.5"
    for bad in ("short", "x" * 65, "has space in it here!!", "<script>aaaaaaaaaaaa"):
        assert visitor_of(Req("127.0.0.1", vid=bad)) == "127.0.0.1"  # not a well-formed id: the address alone
