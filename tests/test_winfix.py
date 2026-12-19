"""The Windows fix for a connection the phone already reset (winfix.py)."""

import sys
from asyncio import proactor_events

import pytest

from simple_ars.winfix import fixed_connection_lost, patch_connection_lost


class Sock:
    def __init__(self):
        self.closed = False

    def fileno(self):
        return 5

    def shutdown(self, how):
        raise ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host")

    def close(self):
        self.closed = True


class Server:
    def __init__(self):
        self.detached = []

    def _detach(self, transport):
        self.detached.append(transport)


class Protocol:
    def __init__(self):
        self.lost = []

    def connection_lost(self, exc):
        self.lost.append(exc)


def transport():
    t = object.__new__(proactor_events._ProactorBasePipeTransport)
    t._called_connection_lost = False
    t._protocol, t._sock, t._server = Protocol(), Sock(), Server()
    return t


def test_asyncio_alone_leaves_the_connection_counted():
    """What the fix is for: shutdown() fails, and the server is never told the connection ended."""
    method = proactor_events._ProactorBasePipeTransport._call_connection_lost
    if getattr(method, "simple_ars_fixed", False):
        pytest.skip("the fix is already applied in this process")
    t = transport()
    server, sock = t._server, t._sock
    with pytest.raises(ConnectionResetError):
        method(t, None)
    assert server.detached == [] and not sock.closed
    t._sock = None  # so the fake transport is not reported as unclosed


def test_reset_connection_is_still_closed_and_detached():
    t = transport()
    server, sock, protocol = t._server, t._sock, t._protocol
    fixed = fixed_connection_lost(proactor_events._ProactorBasePipeTransport._call_connection_lost)
    fixed(t, None)
    assert protocol.lost == [None]
    assert sock.closed and t._sock is None
    assert server.detached == [t] and t._server is None
    assert t._called_connection_lost
    fixed(t, None)  # a second call does nothing
    assert server.detached == [t] and protocol.lost == [None]


def test_patch_only_on_windows(monkeypatch):
    cls = proactor_events._ProactorBasePipeTransport
    monkeypatch.setattr(cls, "_call_connection_lost", cls._call_connection_lost)
    before = cls._call_connection_lost
    monkeypatch.setattr(sys, "platform", "linux")
    patch_connection_lost()
    assert cls._call_connection_lost is before
    monkeypatch.setattr(sys, "platform", "win32")
    patch_connection_lost()
    patched = cls._call_connection_lost
    assert getattr(patched, "simple_ars_fixed", False)
    patch_connection_lost()  # applied once
    assert cls._call_connection_lost is patched
