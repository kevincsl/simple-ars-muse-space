"""Check that WebSockets work through a Cloudflare tunnel (WebSocket signal gate).

Serves a tiny app (/ws, /poll, /push) locally, opens many sockets through the public URL, keeps
them open, pushes a message to all of them and times the delivery, and meanwhile polls /poll
50 times a second and counts answers that are not 200 (a Quick Tunnel refuses with 429 when
about 200 requests wait at once).

    # Quick Tunnel (starts cloudflared itself)
    uv run python tools/ws_tunnel_check.py --sockets 250

    # named tunnel (start it yourself first; the script only serves on --port)
    uv run python tools/ws_tunnel_check.py --public-url https://vote.example.com --port 8000

Needs network, so run it outside the Claude Code sandbox. Takes about 6 minutes (--hold 300).
"""
import argparse
import asyncio
import json
import re
import resource
import socket
import statistics
import subprocess
import time
from collections import Counter

import httpx
import uvicorn
import websockets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()
clients: set[WebSocket] = set()


def now_ms():
    return time.time() * 1000


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        while True:
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=5)
            except asyncio.TimeoutError:
                pass
            await ws.send_text(json.dumps({"t": now_ms()}))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        clients.discard(ws)


@app.get("/poll")
async def poll():
    return {"ok": True, "t": now_ms()}


@app.post("/push")
async def push(n: int = 0):
    msg = json.dumps({"t": now_ms(), "push": n})
    results = await asyncio.gather(*(c.send_text(msg) for c in list(clients)), return_exceptions=True)
    return {"sent": sum(1 for r in results if r is None), "sockets": len(clients)}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def start_quick_tunnel(port):
    """Start cloudflared, return (process, url) once registered, resolving and answering."""
    proc = await asyncio.create_subprocess_exec(
        "cloudflared", "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}",
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    url, registered = None, False
    while not (url and registered):
        line = await asyncio.wait_for(proc.stderr.readline(), 90)
        if not line:
            raise RuntimeError("cloudflared ended early")
        text = line.decode(errors="replace")
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", text)
        if m:
            url = m.group(0)
        if "Registered tunnel connection" in text:
            registered = True
    asyncio.create_task(drain(proc.stderr))
    print(f"Quick Tunnel {url}, waiting until it answers", flush=True)
    await wait_until_answers(url, 180)
    return proc, url


async def drain(stream):
    while await stream.readline():
        pass


async def wait_until_answers(url, seconds):
    end = time.time() + seconds
    async with httpx.AsyncClient(timeout=10) as http:
        while time.time() < end:
            try:
                if (await http.get(url + "/poll")).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            await asyncio.sleep(2)
    raise RuntimeError("tunnel URL never answered")


async def one_socket(i, ws_url, hold_until, opened, deliveries, drops, push_marks):
    try:
        async with websockets.connect(ws_url, open_timeout=30, max_size=None) as ws:
            opened.append(i)
            while time.time() < hold_until:
                try:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=1))
                except asyncio.TimeoutError:
                    continue
                if "push" in msg:
                    deliveries[msg["push"]].append(time.time() * 1000 - msg["t"])
    except Exception as e:  # noqa: BLE001
        drops.append((i, type(e).__name__, str(e)[:80]))


async def poller(base, until, counts, statuses):
    sem = asyncio.Semaphore(400)
    async with httpx.AsyncClient(timeout=20, limits=httpx.Limits(max_connections=400)) as http:
        async def one():
            async with sem:
                try:
                    r = await http.get(base + "/poll")
                    statuses[r.status_code] += 1
                except httpx.HTTPError as e:
                    statuses[type(e).__name__] += 1
        tasks = []
        t0 = time.time()
        n = 0
        while time.time() < until:
            tasks.append(asyncio.create_task(one()))
            n += 1
            await asyncio.sleep(max(0, t0 + n / 50 - time.time()))
        await asyncio.gather(*tasks)
        counts.append(n)


def summary(values):
    if not values:
        return "none"
    return f"min {min(values):.0f} / median {statistics.median(values):.0f} / max {max(values):.0f} ms (n={len(values)})"


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sockets", type=int, default=250)
    ap.add_argument("--hold", type=int, default=300, help="seconds to keep sockets open")
    ap.add_argument("--public-url", help="named tunnel URL; no cloudflared is started")
    ap.add_argument("--port", type=int, default=0, help="local port (default: a free one)")
    args = ap.parse_args()

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (min(hard, 10240), hard))

    port = args.port or free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    serve = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.1)

    proc = None
    try:
        if args.public_url:
            base = args.public_url.rstrip("/")
            await wait_until_answers(base, 60)
        else:
            proc, base = await start_quick_tunnel(port)
        ws_url = base.replace("https://", "wss://") + "/ws"

        opened, drops, deliveries = [], [], {1: [], 2: [], 3: []}
        hold = args.hold
        t_start = time.time()
        hold_until = t_start + hold + 60  # sockets stay until after the last push
        statuses, counts = Counter(), []
        poll_task = asyncio.create_task(poller(base, t_start + 60 + hold, counts, statuses))
        # open in waves of 25
        tasks = []
        for i in range(args.sockets):
            tasks.append(asyncio.create_task(one_socket(i, ws_url, hold_until, opened, deliveries, drops, None)))
            if i % 25 == 24:
                await asyncio.sleep(1)
        await asyncio.sleep(15)
        print(f"opened {len(opened)} of {args.sockets} sockets, {len(drops)} failed so far", flush=True)

        async with httpx.AsyncClient(timeout=20) as http:
            for n, at in ((1, 5), (2, hold / 2), (3, hold)):
                await asyncio.sleep(max(0, t_start + 15 + at - time.time()))
                r = await http.post(base + f"/push?n={n}")
                print(f"push {n}: {r.status_code} {r.text}", flush=True)
                await asyncio.sleep(5)
                print(f"  delivery {summary(deliveries[n])}", flush=True)

        await poll_task
        await asyncio.gather(*tasks)
        print("\n== RESULT ==")
        print(f"sockets requested {args.sockets}, opened {len(opened)}, dropped/failed {len(drops)}")
        for d in drops[:10]:
            print("  drop", d)
        for n in (1, 2, 3):
            late = sum(1 for v in deliveries[n] if v > 1000)
            print(f"push {n} delivery {summary(deliveries[n])}, over 1 s: {late}")
        print(f"polls sent {counts[0] if counts else 0}, answers {dict(statuses)}")
        non200 = sum(v for k, v in statuses.items() if k != 200)
        print(f"non-200 polls: {non200}")
    finally:
        server.should_exit = True
        if proc:
            proc.terminate()
        await serve


asyncio.run(main())
