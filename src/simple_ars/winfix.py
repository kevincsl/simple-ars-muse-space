"""Windows only: a phone that drops its connection must not stop the server from stopping.

On Windows, asyncio's transport calls ``sock.shutdown()`` when a connection ends. If the phone has already reset
the connection, ``shutdown()`` raises ``ConnectionResetError`` and asyncio skips the rest: the socket stays open
and the server keeps counting the connection, so on Ctrl-C ``Server.wait_closed()`` (which uvicorn awaits) waits
forever. Phones leaving a page close their signal socket, so this happens in ordinary runs. The fix finishes the
skipped steps. It changes nothing when ``shutdown()`` works, and nothing at all on other systems.
"""

from __future__ import annotations

import sys


def fixed_connection_lost(original):
    """Wrap asyncio's ``_call_connection_lost`` so a failed ``shutdown()`` still closes and detaches."""

    def _call_connection_lost(self, exc):
        try:
            original(self, exc)
        except OSError:
            sock = self._sock
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
                self._sock = None
            server = self._server
            if server is not None:
                server._detach(self)
                self._server = None
            self._called_connection_lost = True

    _call_connection_lost.simple_ars_fixed = True
    return _call_connection_lost


def patch_connection_lost() -> None:
    """Apply the fix on Windows (once); does nothing on other systems."""
    if sys.platform != "win32":
        return
    from asyncio import proactor_events

    cls = proactor_events._ProactorBasePipeTransport
    if not getattr(cls._call_connection_lost, "simple_ars_fixed", False):
        cls._call_connection_lost = fixed_connection_lost(cls._call_connection_lost)
