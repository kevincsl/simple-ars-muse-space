import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from simple_ars.app import create_app

KEY = "k" * 24


def act(c, action, **kw):
    sid = c.get("/api/presenter/state").json()["session"]["id"]
    return c.post("/api/presenter/action", json={"action": action, "session_id": sid, **kw})


@pytest.fixture
def client(engine):
    with TestClient(create_app(engine), headers={"X-ARS-Key": KEY}) as c:
        yield c


def test_socket_gets_open_and_close(client, engine):
    with client.websocket_connect("/api/signal") as a, client.websocket_connect("/api/signal") as b:
        assert act(client, "start").status_code == 200
        for ws in (a, b):
            m = ws.receive_json()
            assert m["s"] == "open" and m["q"] == engine.token_for("q1")
            opened_v = m["v"]
            assert isinstance(opened_v, int) and opened_v > 0
        assert act(client, "stop").status_code == 200
        for ws in (a, b):
            m = ws.receive_json()
            assert m["s"] == "close" and m["v"] > opened_v


def test_messages_from_phone_are_ignored(client):
    with client.websocket_connect("/api/signal") as ws:
        ws.send_text("hello")
        act(client, "start")
        assert ws.receive_json()["s"] == "open"  # first thing received is the signal, no echo


def test_cap_refuses_extra_socket(engine):
    with TestClient(create_app(engine, signal_cap=2), headers={"X-ARS-Key": KEY}) as c:
        with c.websocket_connect("/api/signal") as a, c.websocket_connect("/api/signal") as b:
            with c.websocket_connect("/api/signal") as third:
                with pytest.raises(WebSocketDisconnect) as exc:
                    third.receive_json()
                assert exc.value.code == 1013
            act(c, "start")
            assert a.receive_json()["s"] == "open"
            assert b.receive_json()["s"] == "open"


def test_signal_sent_event(engine, sink):
    with TestClient(create_app(engine), headers={"X-ARS-Key": KEY}) as c:
        with c.websocket_connect("/api/signal") as a, c.websocket_connect("/api/signal") as b:
            act(c, "start")
            sid = a.receive_json()["session_id"]
            b.receive_json()
        sent = [e for e in sink.events if e["type"] == "signal_sent"]
        assert sent and sent[0]["kind"] == "open" and sent[0]["sockets"] == 2
        assert sent[0]["session_id"] == sid


def test_closed_socket_is_dropped(engine):
    app = create_app(engine)
    with TestClient(app, headers={"X-ARS-Key": KEY}) as c:
        a = c.websocket_connect("/api/signal").__enter__()
        with c.websocket_connect("/api/signal") as b:
            a.close()
            a.__exit__(None, None, None)
            act(c, "start")
            assert b.receive_json()["s"] == "open"
            assert app.state.signals.count == 1


def test_failed_socket_does_not_delay_others():
    import asyncio
    import time

    from simple_ars.signals import SignalHub
    from simple_ars.storage import NullStorage

    class Bad:
        async def send_text(self, text):
            raise RuntimeError("stalled")

        async def close(self, code=1000):
            await asyncio.sleep(5)

    class Good:
        def __init__(self):
            self.got = []

        async def send_text(self, text):
            self.got.append(text)

    async def run():
        hub = SignalHub(NullStorage(), send_timeout=1.0)
        good = Good()
        hub._sockets.update([Bad(), Bad(), Bad(), good])
        hub.push({"s": "open", "session_id": 1})
        hub.push({"s": "close", "session_id": 1})
        t0 = time.monotonic()
        while len(good.got) < 2 and time.monotonic() - t0 < 3:
            await asyncio.sleep(0.01)
        elapsed = time.monotonic() - t0
        await hub.close_all()
        return len(good.got), elapsed

    got, elapsed = asyncio.run(run())
    assert got == 2 and elapsed < 0.5


def test_binary_message_from_phone_is_ignored(client, caplog):
    with caplog.at_level("ERROR"):
        with client.websocket_connect("/api/signal") as ws:
            ws.send_bytes(b"\x00\x01")
            ws.send_text("hello")
            act(client, "start")
            assert ws.receive_json()["s"] == "open"  # socket is still open and still gets signals
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


def _serve_in_thread(app):
    import socket
    import threading
    import time

    import uvicorn

    from simple_ars.__main__ import ws_limits

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", **ws_limits()))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    return server, t, port


def test_big_frame_closes_only_that_socket(engine):
    import asyncio

    import websockets

    server, t, port = _serve_in_thread(create_app(engine))
    try:
        async def run():
            url = f"ws://127.0.0.1:{port}/api/signal"
            async with websockets.connect(url) as good, websockets.connect(url) as bad:
                await bad.send("x" * 5000)
                with pytest.raises(websockets.ConnectionClosed) as exc:
                    await asyncio.wait_for(bad.recv(), 5)
                assert exc.value.rcvd.code == 1009  # message too big
                await good.send("x" * 100)  # small frames are fine
                await good.ping()
        asyncio.run(run())
    finally:
        server.should_exit = True
        t.join(10)
