"""The simple-ars-console command: one console at a time, on this computer only."""

import argparse
import contextlib
import json
import locale
import os
import signal
import subprocess
import sys
import threading
import urllib.request
import webbrowser

import uvicorn

from . import __version__, classrun, updates
from .app import create_app
from .paths import data_dir
from .settings import TUNNELS, Settings, log, parse_allowed

HOST = "127.0.0.1"
KEEP_OPEN = ("Keep this window open during class. Stop the class first, then close this window to quit.",
             "上課時請保持此視窗開啟。要結束時，請先結束上課，再關閉這個視窗。")
PORT_TAKEN = ("Port {port} is already used by another program. Close it, or start with --port <number>.",
              "連接埠 {port} 已被其他程式使用。請關閉該程式，或以 --port <數字> 重新啟動。")
CF_FETCHING = ("Downloading cloudflared, which the audience needs to join over the internet. This happens only once.",
               "正在下載 cloudflared（聽眾透過網路加入時需要），只會下載這一次。")
CF_DONE = ("cloudflared is ready.", "cloudflared 已下載完成。")
CF_FAILED = ("cloudflared could not be downloaded: {error} You can try again with the Download cloudflared button "
             "in the Class tab.",
             "無法下載 cloudflared：{error} 可以在「上課」分頁按「下載 cloudflared」再試一次。")
ALREADY_RUNNING = ("simple-ars-console is already running: {url}", "simple-ars-console 已在執行：{url}")


def system_is_chinese() -> bool:
    """The language of the terminal lines: the start files pass the system language in
    SIMPLE_ARS_CONSOLE_LANG; otherwise the locale. Any Chinese setting shows Traditional Chinese."""
    wanted = os.environ.get("SIMPLE_ARS_CONSOLE_LANG", "")
    if wanted in ("en", "zh-TW"):
        return wanted == "zh-TW"
    name = ""
    with contextlib.suppress(Exception):
        name = locale.getlocale()[0] or ""
    name = name or os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
    return name.lower().startswith(("zh", "chinese"))


def say(pair: tuple[str, str], file=None, **kw) -> None:
    """Print one of the (English, Traditional Chinese) lines, in the system's language."""
    print(pair[1 if system_is_chinese() else 0].format(**kw), file=file or sys.stdout)


def running_console(port: int) -> bool:
    """True when the console is already answering on this port."""
    try:
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through http_proxy
        with direct.open(f"http://{HOST}:{port}/api/healthz", timeout=2) as r:
            return json.loads(r.read().decode("utf-8")).get("app") == "simple-ars-console"
    except Exception:
        return False


def port_free(port: int) -> bool:
    """As the server will bind: a port whose last connections are only closing (TIME_WAIT, 30 s on macOS after
    Ctrl-C) is free."""
    return classrun.port_free(port)


def open_browser(url: str) -> None:
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", url])
        else:
            webbrowser.open(url)
    except Exception:
        pass


def agent_options(args, environ=None) -> tuple[bool | None, list[str] | None, list[str]]:
    """Agent mode and the tunnel allow-list for this start (a flag, else the environment; None: settings.json
    decides), and notes for the log about values that can't be used (decision C21)."""
    environ = os.environ if environ is None else environ
    notes = []
    agent = True if args.agent_mode or environ.get("SIMPLE_ARS_CONSOLE_AGENT_MODE") == "1" else None
    raw, where = args.allowed_tunnels, "--allowed-tunnels"
    if raw is None and environ.get("SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS"):
        raw, where = environ["SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS"], "SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS"
    allowed = None
    if raw is not None:
        allowed, note = parse_allowed(raw, where)
        if note:
            notes.append(note)
    return agent, allowed, notes


def _start_update_check(found: list[str], data, agent: bool = False) -> None:
    """The console's own update check (GitHub): never in agent mode, nor when switched off."""
    if agent or not Settings.load(data).update_check or os.environ.get("SIMPLE_ARS_CONSOLE_NO_UPDATE_CHECK") == "1":
        return
    def work():
        v = updates.latest()
        if v and updates.newer(__version__, v):
            found.append(v)

    threading.Thread(target=work, daemon=True).start()


class ConsoleServer(uvicorn.Server):
    """uvicorn's server, but every way of closing (Ctrl-C, SIGTERM, SIGHUP, SIGBREAK) is a quiet exit.

    uvicorn would re-raise the signal after stopping, which kills the process before the class is stopped.
    """

    @contextlib.contextmanager
    def capture_signals(self):
        if threading.current_thread() is not threading.main_thread():
            yield
            return
        names = ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK")
        sigs = [getattr(signal, n) for n in names if hasattr(signal, n)]
        old = {s: signal.signal(s, lambda *_: setattr(self, "should_exit", True)) for s in sigs}
        try:
            yield
        finally:
            for s, h in old.items():
                signal.signal(s, h)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="simple-ars-console")
    p.add_argument("--port", type=int, default=8300)
    p.add_argument("--data-dir", default=None)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--version", action="store_true")
    p.add_argument("--agent-mode", action="store_true",
                   help="for an AI agent's VM: no downloads at start unless allowed, no update check "
                        "(also SIMPLE_ARS_CONSOLE_AGENT_MODE=1, or agent_mode in settings.json)")
    p.add_argument("--allowed-tunnels", metavar="LIST",
                   help=f"comma-separated tunnels this console accepts, from {', '.join(TUNNELS)} "
                        "(also SIMPLE_ARS_CONSOLE_ALLOWED_TUNNELS, or allowed_tunnels in settings.json)")
    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"simple-ars-console {__version__}")
        return 0

    url = f"http://{HOST}:{args.port}/"
    if running_console(args.port):
        if not args.no_browser:
            open_browser(url)
        say(ALREADY_RUNNING, url=url)
        return 0
    if not port_free(args.port):
        say(PORT_TAKEN, file=sys.stderr, port=args.port)
        return 2

    data = data_dir(args.data_dir)
    found: list[str] = []
    agent, allowed, notes = agent_options(args)
    for note in notes:
        log(data, "settings: " + note)
    app = create_app(data, update_notice=lambda: found[0] if found else None, port=args.port, agent_mode=agent,
                     allowed_tunnels=allowed)
    app.state.console.classrun.echo = sys.stdout  # the engine's messages also show in this window
    _start_update_check(found, data, app.state.console.agent_mode())

    def cloudflared_done(result: dict) -> None:
        if result["state"] == "done":
            say(CF_DONE)
        else:
            say(CF_FAILED, error=result.get("error") or "")

    if app.state.console.fetch_cloudflared_if_needed(cloudflared_done):
        say(CF_FETCHING)
    server = ConsoleServer(uvicorn.Config(app, host=HOST, port=args.port, log_level="warning"))

    def when_started():
        while not server.started and not server.should_exit:
            threading.Event().wait(0.05)
        if server.started:
            print(url)
            say(KEEP_OPEN)
            if not args.no_browser:
                open_browser(url)

    threading.Thread(target=when_started, daemon=True).start()
    try:
        server.run()
    finally:
        log(data, "console: closing")
        app.state.console.classrun.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
