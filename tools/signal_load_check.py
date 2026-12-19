"""Load check for the signal WebSocket: N simulated phones behave like the pages and hold a signal socket.

Each phone polls /api/current (title page) or /api/q/<token>/state every 2 s with its ETag as
If-None-Match, sends X-ARS-Device, votes once per round, and keeps one /api/signal socket open
(a socket refused with close code 1013 is not retried: the real page holds off 60 s). Like the pages:
  - on an open or close signal for its own question, one confirming poll after a random 300-1500 ms;
  - on an open signal for another question (a speed round), it closes the socket, loads the page
    /q/<token> and its static files the way a browser with a warm cache does (HTML, then
    audience.js and audience.css with If-None-Match from the first load, then the first poll),
    and opens the socket again;
  - when a poll shows the presenter on another question, it moves there the same way.
A presenter (its own HTTP client) walks through a question file that alternates plain questions
(Start, Stop) and speed rounds (`time_limit: [0, 20]`: Next opens voting) for --minutes minutes.

The report gives errors by status code (page loads, polls, votes, presenter calls), poll time
p50/p95/max, page load times, sockets connected and refused, and for each signal how many sockets
got it and the slowest delivery. It ends with PASS or FAIL.

Pass rule: 0 errors (no 429 anywhere), p95 poll < 500 ms, every connected socket gets every signal,
at least 3 speed rounds. When simple-ars runs its own Quick Tunnel the cap is 100: pass
--expect-sockets 100 and exactly 100 sockets must be open at the peak.

    uv run python tools/signal_load_check.py --write-questions /tmp/load.yaml
    uv run simple-ars /tmp/load.yaml --no-browser --ai none --presenter-key KEY --port 8011
    uv run python tools/signal_load_check.py --base <public url> --key KEY --phones 300 --expect-sockets 100

Every run is one talk, so use a fresh simple-ars each time.
"""
import argparse
import asyncio
import json
import random
import resource
import secrets
import statistics
import sys
import time
from collections import Counter, defaultdict

import httpx
import websockets

POLL_S = 2.0
MOVE_JITTER_S = 0.6  # the question page waits 0-600 ms before it follows an open signal to another question


def question_file(n: int = 24) -> str:
    lines = ['title: "Signal load check"', 'subtitle: "plain questions and speed rounds"', 'code: "0610"',
             "language: en", "", "questions:"]
    for i in range(1, n + 1):
        speed = i % 2 == 0
        lines += [f"  - id: q{i}", "    type: choice", f'    title: "{"Speed round" if speed else "Question"} {i}"',
                  '    options: ["A", "B", "C"]']
        if speed:
            lines.append("    time_limit: [0, 20]")
        lines.append("")
    return "\n".join(lines)


class Stats:
    def __init__(self):
        self.poll_ms: list[float] = []
        self.page_ms: list[float] = []
        self.errors: Counter = Counter()
        self.votes: Counter = Counter()
        self.votes_sample: dict = {}
        self.refused = 0
        self.ws_failed = 0
        self.ws_dropped = 0
        self.open_now = 0
        self.max_open = 0
        self.moves = 0
        self.confirm_polls = 0
        self.received: dict[tuple, list[float]] = defaultdict(list)  # (kind, session) -> receive times
        self.sent_at: dict[tuple, float] = {}                        # (kind, session) -> action sent time
        self.open_at_send: dict[tuple, int] = {}                     # (kind, session) -> sockets open then


class Phone:
    def __init__(self, i, base, stats, stop, client, local_ips, sockets):
        self.i, self.base, self.stats, self.stop, self.client = i, base, stats, stop, client
        self.sockets = sockets
        self.did = secrets.token_urlsafe(16)
        self.hdr = {"X-ARS-Device": self.did}
        if local_ips:  # no tunnel adds CF-Connecting-IP here: give each phone its own address
            self.hdr["CF-Connecting-IP"] = f"10.{i // 250}.{i % 250}.{i % 7 + 1}"
        self.etag: dict = {}
        self.token = None
        self.voted: set = set()
        self.assets: dict = {}
        self.ws = None
        self.moving = False
        self.hold_until = 0.0
        self.ws_url = base.replace("http", "ws", 1) + "/api/signal"

    async def get(self, path, extra=None, page=False):
        h = dict(self.hdr)
        if extra:
            h.update(extra)
        t0 = time.perf_counter()
        r = await self.client.get(self.base + path, headers=h)
        (self.stats.page_ms if page else self.stats.poll_ms).append((time.perf_counter() - t0) * 1000)
        return r

    def fail(self, what, r):
        if r.status_code not in (200, 304):
            self.stats.errors[f"{what} {r.status_code}"] += 1
            return True
        return False

    async def load_assets(self):
        """audience.js / audience.css: the first load fetches them, later loads revalidate (304)."""
        for name in ("audience.js", "audience.css"):
            extra = {"If-None-Match": self.assets[name]} if name in self.assets else None
            try:
                r = await self.get(f"/static/{name}", extra, page=True)
                if not self.fail("static", r) and "etag" in r.headers:
                    self.assets[name] = r.headers["etag"]
            except Exception as e:
                self.stats.errors[f"static {type(e).__name__}"] += 1

    async def poll_once(self):
        path = f"/api/q/{self.token}/state" if self.token else "/api/current"
        extra = {"If-None-Match": self.etag[path]} if path in self.etag else None
        try:
            r = await self.get(path, extra)
        except Exception as e:
            self.stats.errors[f"poll {type(e).__name__}"] += 1
            return
        if self.fail("poll", r) or r.status_code != 200:
            return
        if "etag" in r.headers:
            self.etag[path] = r.headers["etag"]
        body = r.json()
        if not self.token:
            if body.get("token"):
                await self.move_to(body["token"])
            return
        cur = body.get("current")
        if cur and cur.get("token") and cur["token"] != self.token:
            await self.move_to(cur["token"])
        elif body.get("status") == "voting" and body.get("session_id") not in self.voted and not body.get("has_voted"):
            sid = body["session_id"]
            self.voted.add(sid)
            asyncio.create_task(vote(self.client, self.base, self.token, sid, self.hdr, self.stats))

    async def move_to(self, token):
        """What location.replace does: the socket closes, the page and its files load, a new socket opens."""
        if self.moving or token == self.token:
            return
        self.moving = True
        try:
            ws = self.ws
            if ws is not None:
                try:
                    await ws.close()
                except Exception:
                    pass
            self.stats.moves += 1
            try:
                r = await self.get(f"/q/{token}", page=True)
                self.fail("page", r)
            except Exception as e:
                self.stats.errors[f"page {type(e).__name__}"] += 1
            await self.load_assets()
            self.token = token
            await self.poll_once()  # the new page's first poll
        finally:
            self.moving = False

    async def confirm(self):
        await asyncio.sleep(0.3 + random.random() * 1.2)
        if not self.moving:
            self.stats.confirm_polls += 1
            await self.poll_once()

    async def socket_loop(self):
        while not self.stop.is_set():
            if self.moving or time.time() < self.hold_until:
                await asyncio.sleep(0.1)
                continue
            move_q, from_question = None, False
            try:
                async with websockets.connect(self.ws_url, open_timeout=30, max_size=2**16) as ws:
                    self.ws = ws
                    counted = False
                    try:
                        # A full server accepts, then closes with 1013: count a socket only if it stays open.
                        try:
                            await asyncio.wait_for(ws.wait_closed(), 0.5)
                        except asyncio.TimeoutError:
                            counted = True
                            self.stats.open_now += 1
                            self.stats.max_open = max(self.stats.max_open, self.stats.open_now)
                        async for raw in ws:
                            m = json.loads(raw)
                            self.stats.received[(m.get("s"), m.get("session_id"))].append(time.time())
                            if m.get("s") not in ("open", "close"):
                                continue
                            if m["s"] == "open" and m.get("q") != self.token:
                                move_q = m["q"]  # the landing page (no token yet) follows too, as landing.js does
                                from_question = self.token is not None
                                break
                            if m.get("q") == self.token:
                                asyncio.create_task(self.confirm())
                    except websockets.ConnectionClosed as e:
                        if e.rcvd and e.rcvd.code == 1013:
                            self.stats.refused += 1
                            self.hold_until = time.time() + 60
                        elif not self.stop.is_set():
                            self.stats.ws_dropped += 1
                    finally:
                        if counted:
                            self.stats.open_now -= 1
                        self.ws = None
                if move_q:
                    if from_question:  # only the question page waits (audience.js); the landing page moves at once
                        await asyncio.sleep(random.random() * MOVE_JITTER_S)
                    await self.move_to(move_q)
            except asyncio.CancelledError:
                raise
            except Exception:
                self.stats.ws_failed += 1
                await asyncio.sleep(1)

    async def run(self):
        sock_task = asyncio.create_task(self.socket_loop()) if self.sockets else None
        await asyncio.sleep(random.random() * POLL_S)
        try:
            while not self.stop.is_set():
                await self.poll_once()
                await asyncio.sleep(POLL_S)
        finally:
            if sock_task:
                sock_task.cancel()


async def vote(client, base, token, sid, hdr, stats):
    # People answer over a few seconds. Like the real page, retry a 429; the pass rule still counts it.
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


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-questions", metavar="FILE", help="write the question file this check needs, then exit")
    ap.add_argument("--base")
    ap.add_argument("--key")
    ap.add_argument("--phones", type=int, default=300)
    ap.add_argument("--minutes", type=float, default=3)
    ap.add_argument("--fake-ips", action="store_true", help="local run: a CF-Connecting-IP per phone")
    ap.add_argument("--no-sockets", action="store_true",
                    help="phones poll and vote the same but open no WebSocket (signal delivery is not measured)")
    ap.add_argument("--expect-sockets", type=int, default=None,
                    help="sockets that must be open at the peak (100 on a Quick Tunnel); default: all phones")
    a = ap.parse_args()
    if a.write_questions:
        with open(a.write_questions, "w") as f:
            f.write(question_file())
        print(f"wrote {a.write_questions}")
        return 0
    if not a.base or not a.key:
        ap.error("--base and --key are required")
    base = a.base.rstrip("/")
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    print(f"ulimit -n soft={soft} hard={hard}")
    stats = Stats()
    stop = asyncio.Event()
    limits = httpx.Limits(max_connections=a.phones + 50, max_keepalive_connections=a.phones + 50)
    pres = {"X-ARS-Key": a.key}
    t_start = time.time()
    rounds = speed_rounds = 0
    # The presenter has its own client, so a busy phone pool never delays it.
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as pclient, \
            httpx.AsyncClient(limits=limits, timeout=30, follow_redirects=False) as client:
        # One shared client for speed: refuse its cookies, or every phone would share one ars_did cookie
        # (the cookie wins over X-ARS-Device). Each phone identifies itself by its header, as the page does
        # on a first visit.
        from http.cookiejar import DefaultCookiePolicy
        client.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=[]))

        async def pstate():
            r = await pclient.get(base + "/api/presenter/state", headers=pres)
            if r.status_code != 200:
                stats.errors[f"presenter state {r.status_code}"] += 1
                r.raise_for_status()
            return r.json()

        async def act(action, sid, kind=None):
            t = time.time()
            open_before = stats.open_now
            r = await pclient.post(base + "/api/presenter/action", headers=pres,
                                   json={"action": action, "session_id": sid})
            if r.status_code != 200:
                stats.errors[f"presenter {action} {r.status_code}"] += 1
                print(f"  presenter {action}: {r.status_code} {r.text}")
            elif kind:
                key = (kind, (await pstate())["session"]["id"] if kind == "open" else sid)
                stats.sent_at[key] = t
                stats.open_at_send[key] = open_before  # phones that move on a speed round close their socket
            return r

        await pstate()
        phones = [Phone(i, base, stats, stop, client, a.fake_ips, not a.no_sockets) for i in range(a.phones)]
        tasks = [asyncio.create_task(p.run()) for p in phones]
        print(f"{a.phones} phones started; waiting 15 s for sockets and title-page polling")
        await asyncio.sleep(15)
        await act("next", None)  # title page -> question 1 (a plain question, idle)
        await asyncio.sleep(4)
        end = time.time() + a.minutes * 60
        idx = 1
        while time.time() + 12 < end and idx < 24:
            sid = (await pstate())["session"]["id"]
            if idx % 2 == 1:  # plain question: Start, Stop
                await act("start", sid, "open")
            else:             # speed round: voting opened when Next arrived
                speed_rounds += 1
            await asyncio.sleep(10)
            await act("stop", sid, "close")
            rounds += 1
            await asyncio.sleep(2)
            idx += 1
            sid = (await pstate())["session"]["id"]
            if idx % 2 == 0:
                await act("next", sid, "open")  # arrives on a speed round: voting opens at once
                await asyncio.sleep(0.5)
            else:
                await act("next", sid)
                await asyncio.sleep(3)          # phones follow by their next poll
        await asyncio.sleep(4)
        stop.set()
        await asyncio.sleep(1)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    p = sorted(stats.poll_ms)
    n = len(p)
    p95 = p[int(n * 0.95) - 1] if n else 0
    pg = sorted(stats.page_ms)
    print(f"\nrounds: {rounds} (speed rounds: {speed_rounds}); phone page moves: {stats.moves}; confirming polls: {stats.confirm_polls}")
    print(f"polls/s achieved: {n / (time.time() - t_start):.1f}")
    print(f"polls: {n}; p50 {statistics.median(p):.0f} ms, p95 {p95:.0f} ms, max {p[-1]:.0f} ms" if n else "no polls")
    if pg:
        print(f"page loads (HTML + static): {len(pg)}; p50 {statistics.median(pg):.0f} ms, "
              f"p95 {pg[int(len(pg) * 0.95) - 1]:.0f} ms, max {pg[-1]:.0f} ms")
    print(f"errors by status: {dict(stats.errors) or 'none'}")
    print(f"votes: {dict(stats.votes)} {stats.votes_sample}")
    print(f"sockets open at the peak: {stats.max_open}; refused (1013): {stats.refused}; "
          f"failed to connect: {stats.ws_failed}; dropped: {stats.ws_dropped}")
    print("signals (kind, session): sockets that got it / open when sent, slowest ms, median ms")
    missed = 0
    for key in sorted(stats.sent_at, key=lambda k: stats.sent_at[k]):
        got = stats.received.get(key, [])
        t0 = stats.sent_at[key]
        d = sorted((x - t0) * 1000 for x in got)
        expected = stats.open_at_send.get(key, 0)
        if len(d) < expected:
            missed += 1
        if d:
            print(f"  {key[0]:5} {key[1]}: {len(d)}/{expected} sockets, slowest {d[-1]:.0f} ms, median {d[len(d)//2]:.0f} ms")
        else:
            print(f"  {key[0]:5} {key[1]}: 0/{expected} sockets")

    problems = []
    if stats.errors:
        problems.append(f"errors {dict(stats.errors)}")
    if any(k != "ok" for k in stats.votes):
        problems.append(f"vote problems {dict(stats.votes)}")
    if p95 >= 500:
        problems.append(f"p95 poll {p95:.0f} ms >= 500 ms")
    if not a.no_sockets:
        want = a.expect_sockets if a.expect_sockets is not None else a.phones
        if stats.max_open != want:
            problems.append(f"{stats.max_open} sockets open at the peak, expected {want}")
        if missed:
            problems.append(f"{missed} signals missed by a connected socket")
    if speed_rounds < 3:
        problems.append(f"only {speed_rounds} speed rounds")
    print("\nFAIL: " + "; ".join(problems) if problems else "\nPASS")
    return 1 if problems else 0


sys.exit(asyncio.run(main()))
