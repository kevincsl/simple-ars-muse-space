from simple_ars.keyguard import KeyGuard, visitor_of

RIGHT = "2468"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make():
    c = Clock()
    return KeyGuard(now=c), c


def test_right_key_is_ok():
    g, _ = make()
    assert g.check("a", RIGHT, RIGHT) == "ok"


def test_eight_wrong_then_paused_even_with_right_key():
    g, c = make()
    for _ in range(8):
        assert g.check("a", "nope", RIGHT) == "wrong"
    assert g.check("a", RIGHT, RIGHT) == "paused"
    assert g.check("a", "nope", RIGHT) == "paused"
    c.t += 59
    assert g.check("a", RIGHT, RIGHT) == "paused"
    c.t += 2
    assert g.check("a", RIGHT, RIGHT) == "ok"


def test_other_visitor_not_paused_by_one():
    g, _ = make()
    for _ in range(8):
        g.check("a", "x", RIGHT)
    assert g.check("b", RIGHT, RIGHT) == "ok"


def test_right_key_does_not_reset_count():
    """Someone sharing the presenter's address (one school network behind a tunnel) can't guess for ever while the
    presenter's own frames keep sending the right key."""
    g, _ = make()
    for _ in range(7):
        g.check("a", "x", RIGHT)
    assert g.check("a", RIGHT, RIGHT) == "ok"
    assert g.check("a", "x", RIGHT) == "wrong"
    assert g.check("a", RIGHT, RIGHT) == "paused"


def test_empty_key_never_counts():
    g, _ = make()
    for _ in range(100):
        assert g.check("a", "", RIGHT) == "wrong"
    assert g.check("a", RIGHT, RIGHT) == "ok"


def test_old_tries_drop_off():
    g, c = make()
    for _ in range(7):
        g.check("a", "x", RIGHT)
    c.t += 601
    for _ in range(7):
        assert g.check("a", "x", RIGHT) == "wrong"
    assert g.check("a", RIGHT, RIGHT) == "ok"


def test_total_pause_spares_known_good_visitors():
    g, c = make()
    assert g.check("boss", RIGHT, RIGHT) == "ok"
    for i in range(40):
        assert g.check(f"v{i}", "x", RIGHT) == "wrong"
    assert g.check("new", RIGHT, RIGHT) == "paused"
    assert g.check("new", "x", RIGHT) == "paused"
    assert g.check("boss", RIGHT, RIGHT) == "ok"
    c.t += 61
    assert g.check("new", RIGHT, RIGHT) == "ok"


def test_known_good_is_not_exempt_from_own_pause():
    g, _ = make()
    g.check("boss", RIGHT, RIGHT)
    for _ in range(8):
        g.check("boss", "x", RIGHT)
    assert g.check("boss", RIGHT, RIGHT) == "paused"


class Req:
    def __init__(self, host, header=None):
        self.client = type("C", (), {"host": host})()
        self.headers = {"cf-connecting-ip": header} if header else {}
        self.cookies = {}


def test_visitor_header_only_from_loopback():
    assert visitor_of(Req("127.0.0.1", "9.9.9.9")) == "9.9.9.9"
    assert visitor_of(Req("::1", " 9.9.9.9 ")) == "9.9.9.9"
    assert visitor_of(Req("192.168.1.5", "9.9.9.9")) == "192.168.1.5"
    assert visitor_of(Req("127.0.0.1")) == "127.0.0.1"


def test_wrong_cookie_style_check_is_not_counted():
    g, _ = make()
    for _ in range(50):
        assert g.check("a", "stale", RIGHT, count=False) == "wrong"
    assert g.check("a", RIGHT, RIGHT) == "ok"


def test_old_entries_are_pruned():
    g, c = make()
    g.check("a", "x", RIGHT)
    assert "a" in g.tries
    c.t += 10_000
    g.check("b", RIGHT, RIGHT)
    assert "a" not in g.tries
