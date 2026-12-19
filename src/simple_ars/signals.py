"""Signal-only WebSocket hub: tells phones the moment voting opens or closes.

Messages are tiny JSON hints; the phone still fetches the real state over HTTP.
`push` is called from inside the engine's lock, so it only queues; one sender task
does the sending outside the lock.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

QUICK_TUNNEL_SIGNAL_CAP = 100  # a Quick Tunnel is meant for up to about 100 people
DEFAULT_SIGNAL_CAP = 2000


class SignalHub:
    def __init__(self, sink: Any, cap: int = DEFAULT_SIGNAL_CAP, send_timeout: float = 1.0):
        self.sink = sink
        self.cap = cap
        self.send_timeout = send_timeout
        self._sockets: set[WebSocket] = set()
        self._queue: asyncio.Queue | None = None
        self._task: asyncio.Task | None = None
        self._closing: set[asyncio.Task] = set()

    @property
    def count(self) -> int:
        return len(self._sockets)

    def _ensure(self) -> asyncio.Queue:
        if self._queue is None:
            self._queue = asyncio.Queue()
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._sender())
        return self._queue

    def push(self, msg: dict) -> None:
        self._ensure().put_nowait(msg)

    async def _send(self, ws: WebSocket, text: str) -> bool:
        try:
            await asyncio.wait_for(ws.send_text(text), self.send_timeout)
            return True
        except Exception:
            return False

    def _close_later(self, ws: WebSocket) -> None:
        """Close a dropped socket in the background; the sender must never wait for it."""

        async def close() -> None:
            try:
                await asyncio.wait_for(ws.close(), self.send_timeout)
            except BaseException:
                pass

        task = asyncio.get_running_loop().create_task(close())
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    async def _sender(self) -> None:
        assert self._queue is not None
        while True:
            msg = await self._queue.get()
            text = json.dumps(msg, separators=(",", ":"))
            targets = list(self._sockets)
            results = await asyncio.gather(*(self._send(ws, text) for ws in targets))
            sent = 0
            for ws, ok in zip(targets, results):
                if ok:
                    sent += 1
                else:
                    self._sockets.discard(ws)
                    self._close_later(ws)
            try:
                self.sink.event("signal_sent", kind=msg.get("s"), session_id=msg.get("session_id"), sockets=sent)
            except Exception:
                pass

    async def serve(self, ws: WebSocket) -> None:
        self._ensure()
        await ws.accept()
        if len(self._sockets) >= self.cap:
            await ws.close(code=1013)
            return
        self._sockets.add(ws)
        try:
            while True:
                msg = await ws.receive()  # phones send nothing we act on; read and discard
                if msg.get("type") == "websocket.disconnect":
                    break
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            self._sockets.discard(ws)

    async def close_all(self) -> None:
        for ws in list(self._sockets):
            self._sockets.discard(ws)
            try:
                await asyncio.wait_for(ws.close(code=1001), self.send_timeout)
            except Exception:
                pass
        if self._task is not None:
            self._task.cancel()
            self._task = None
