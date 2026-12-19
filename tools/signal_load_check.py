"""Load check for the signal WebSocket: N simulated phones poll like the page and hold a signal socket.

Each phone polls /api/current (title page) or /api/q/<token>/state every 2 s with its ETag as
If-None-Match, sends X-ARS-Device, votes once per round, and keeps one /api/signal socket open
(a socket refused with close code 1013 is not retried: the real page holds off 60 s). A presenter
does Start / Stop / Clear every 20 s for --minutes minutes. The report gives errors by status
code, poll time p50/p95/max, sockets connected and refused, and for each signal how many sockets
got it and the slowest delivery (from the moment the presenter's request was sent).

Pass rule: 0 errors, p95 poll < 500 ms, every connected socket gets every signal. When simple-ars
runs its own Quick Tunnel the cap is 100: exactly 100 sockets connect, the rest keep polling.

    uv run simple-ars questions/sample-quiz.yaml --no-browser --no-tunnel --ai none --presenter-key KEY
    uv run python tools/signal_load_check.py --base http://127.0.0.1:8000 --key KEY --phones 300

Quiz sample used as the target; every run is one talk, so use a fresh simple-ars each time.
"""
import argparse
import asyncio
import json
import random
import resource
import secrets
import statistics
import time
from collections import Counter, defaultdict

import httpx
import websockets

POLL_S = 2.0


class Stats:
    def __init__(self):
        self.poll_ms: list[float] = []
        self.errors: Counter = Counter()
        self.votes: Counter = Counter()
        self.votes_sample: dict = {}
        self.connected = 0
        self.refused = 0
        self.ws_failed = 0
        self.ws_dropped = 0
        self.received: dict[tuple, list[float]] = defaultdict(list)  # (kind, session) -> receive times
        self.sent_at: dict[tuple, float] = {}                        # (kind, session) -> action sent time
        self.sig_kinds: Counter = Counter()


async def phone(i: int, base: str, stats: Stats, stop: asyncio.Event, client: httpx.AsyncClient, local_ips=False, sockets=True):
    did = secrets.token_urlsafe(16)
    hdr = {"X-ARS-Device": did}
    if local_ips:  # no tunnel adds CF-Connecting-IP here: give each phone its own address
        hdr["CF-Connecting-IP"] = f"10.{i // 250}.{i % 250}.{i % 7 + 1}"
    etag = {}
    token = None
    voted: set = set()
    ws_url = base.replace("http", "ws", 1) + "/api/signal"
    sock_task = asyncio.create_task(socket_loop(ws_url, stats, stop)) if sockets else None
    await asyncio.sleep(random.random() * POLL_S)
    try:
        while not stop.is_set():
            path = f"/api/q/{token}/state" if token else "/api/current"
            h = dict(hdr)
            if path in etag:
                h["If-None-Match"] = etag[path]
            t0 = time.perf_counter()
            try:
                r = await client.get(base + path, headers=h)
                stats.poll_ms.append((time.perf_counter() - t0) * 1000)
                if r.status_code == 200:
                    if "etag" in r.headers:
                        etag[path] = r.headers["etag"]
                    body = r.json()
                    if not token:
                        token = body.get("token") or None
                    elif body.get("status") == "voting" and body.get("session_id") not in voted \
                            and not body.get("has_voted"):
                        sid = body["session_id"]
                        voted.add(sid)
                        asyncio.create_task(vote(client, base, token, sid, hdr, stats))
                elif r.status_code != 304:
                    stats.errors[r.status_code] += 1
            except Exception as e:
                stats.errors[type(e).__name__] += 1
            await asyncio.sleep(POLL_S)
    finally:
        if sock_task:
            sock_task.cancel()


async def vote(client, base, token, sid, hdr, stats):
    # People answer over a few seconds. Like the real page, retry a 429 (the per-IP cap is 60 votes
    # a second, and through a tunnel all phones here share this Mac's address).
    await asyncio.sleep(random.random() * 6)
    for attempt in range(4):
        try:
            r = await client.post(f"{base}/api/q/{token}/vote", headers=hdr,
                                  json={"session_id": sid, "option": random.randrange(3)})
            if r.status_code == 429 and attempt < 3:
                stats.votes["retried_429"] += 1
                await asyncio.sleep(1 + random.random())
                continue
            stats.votes["ok" if r.status_code == 200 else r.status_code] += 1
            if r.status_code not in (200, 429) and "sample" not in stats.votes_sample:
                stats.votes_sample["sample"] = r.text
        except Exception as e:
            stats.votes[type(e).__name__] += 1
        return


async def socket_loop(url, stats: Stats, stop: asyncio.Event):
    try:
        async with websockets.connect(url, open_timeout=30, max_size=2**16) as ws:
            first = True
            try:
                async for raw in ws:
                    now = time.time()
                    m = json.loads(raw)
                    key = (m.get("s"), m.get("session_id"))
                    if first:
                        first = False
                    stats.received[key].append(now)
            except websockets.ConnectionClosed as e:
                if e.rcvd and e.rcvd.code == 1013:
                    stats.refused += 1
                elif not stop.is_set():
                    stats.ws_dropped += 1
    except asyncio.CancelledError:
        raise
    except Exception:
        stats.ws_failed += 1


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--phones", type=int, default=300)
    ap.add_argument("--minutes", type=float, default=3)
    ap.add_argument("--fake-ips", action="store_true", help="local run: a CF-Connecting-IP per phone")
    ap.add_argument("--no-sockets", action="store_true",
                    help="phones poll and vote the same but open no WebSocket (signal delivery is not measured)")
    ap.add_argument("--round", type=float, default=20, help="seconds per Start/Stop/Clear round")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    print(f"ulimit -n soft={soft} hard={hard}")
    stats = Stats()
    stop = asyncio.Event()
    limits = httpx.Limits(max_connections=a.phones + 50, max_keepalive_connections=a.phones + 50)
    async with httpx.AsyncClient(limits=limits, timeout=30, follow_redirects=False) as client:
        # One shared client for speed: refuse its cookies, or every phone would share one ars_did cookie
        # (the cookie wins over X-ARS-Device). Each phone identifies itself by its header, as the page does
        # on a first visit.
        from http.cookiejar import DefaultCookiePolicy
        client.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=[]))
        pres = {"X-ARS-Key": a.key}

        async def pstate():
            r = await client.get(base + "/api/presenter/state", headers=pres)
            r.raise_for_status()
            return r.json()

        async def act(action, sid, kind=None):
            t = time.time()
            if kind:
                stats.sent_at[(kind, sid)] = t
            r = await client.post(base + "/api/presenter/action", headers=pres,
                                  json={"action": action, "session_id": sid})
            if r.status_code != 200:
                print(f"  presenter {action}: {r.status_code} {r.text}")
            return r

        await pstate()
        t_start = time.time()
        tasks = [asyncio.create_task(phone(i, base, stats, stop, client, a.fake_ips, not a.no_sockets)) for i in range(a.phones)]
        print(f"{a.phones} phones started; waiting 15 s for sockets and title-page polling")
        await asyncio.sleep(15)
        await act("next", None)  # title page -> question 1 (idle)
        await asyncio.sleep(4)
        end = time.time() + a.minutes * 60
        rounds = 0
        while time.time() + a.round * 0.6 < end:
            t0 = time.time()
            sid = (await pstate())["session"]["id"]
            await act("start", sid, "open")
            await asyncio.sleep(8)
            await act("stop", sid, "close")
            await asyncio.sleep(2)
            await act("clear", sid)
            rounds += 1
            await asyncio.sleep(max(0, a.round - (time.time() - t0)))
        await asyncio.sleep(4)
        stop.set()
        await asyncio.sleep(1)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    p = sorted(stats.poll_ms)
    n = len(p)
    p95 = p[int(n * 0.95) - 1] if n else 0
    print(f"\nrounds: {rounds}")
    print(f"polls/s achieved: {n / (time.time() - t_start):.1f}")
    print(f"polls: {n}; p50 {statistics.median(p):.0f} ms, p95 {p95:.0f} ms, max {p[-1]:.0f} ms" if n else "no polls")
    print(f"errors by status: {dict(stats.errors) or 'none'}")
    print(f"votes: {dict(stats.votes)} {stats.votes_sample}")
    sockets_open = max((len(v) for v in stats.received.values()), default=0)
    print(f"sockets refused (1013): {stats.refused}; failed to connect: {stats.ws_failed}; dropped: {stats.ws_dropped}")
    print("signals (kind, session): sockets that got it, slowest ms, median ms")
    for key in sorted(stats.sent_at, key=lambda k: stats.sent_at[k]):
        got = stats.received.get(key, [])
        t0 = stats.sent_at[key]
        d = sorted((x - t0) * 1000 for x in got)
        if d:
            print(f"  {key[0]:5} {key[1]}: {len(d)} sockets, slowest {d[-1]:.0f} ms, median {d[len(d)//2]:.0f} ms")
        else:
            print(f"  {key[0]:5} {key[1]}: 0 sockets")
    print(f"most sockets on one signal: {sockets_open}")


asyncio.run(main())
