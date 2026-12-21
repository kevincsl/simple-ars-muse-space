"""CLI entry: `uv run simple-ars questions.yaml` (design-plan §3)."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import webbrowser
from urllib.parse import quote, urlsplit
from datetime import datetime
from pathlib import Path

import uvicorn

from .app import create_app, remote_link_lines, remote_presenter_url, title_join_url
from .antigravity import DEFAULT_MODEL as AGY_DEFAULT_MODEL, SORT_MODEL as AGY_SORT_MODEL
from .antigravity import AgyRunner, tools_locked
from .codex import CodexRunner, install_hint
from .apirunners import ENV_MODEL, ApiSettings, load_env_file, make_api_runner
from .grouping import ClaudeRunner, Grouper, check_available, console
from .pictures import PagePictures, PictureStore
from .questions import QuestionFileError, load_questions
from .report import offer_report
from .signals import DEFAULT_SIGNAL_CAP, QUICK_TUNNEL_SIGNAL_CAP
from .state import Engine
from . import updatecheck
from .storage import QUESTION_COPY, RunLock, RunStorage, copy_questions
from . import pinggy
from .pinggy import PinggySetup, PinggyTunnel
from .tunnel import (NamedTunnel, QuickTunnel, TunnelSetupError, preflight, read_named_config, self_test, NO_POST_WARNING,
                     tunnel_json)
from .winfix import patch_connection_lost

QUICK_TUNNEL_STARTUP_S = 720  # fits 5 tunnels with their back-off, registration wait and echo test
PINGGY_STARTUP_S = 300  # fits 3 ssh starts with their connect timeout, back-off and check


async def wait_first_url(tunnel: QuickTunnel, server_task: asyncio.Task, timeout: float) -> bool:
    """Wait for the tunnel's first address. True when it is there; False when the server stopped first
    (Ctrl-C or `kill`). Raises TunnelSetupError, or asyncio.TimeoutError after `timeout` seconds."""
    done, _ = await asyncio.wait({tunnel.first_url, server_task}, timeout=timeout,
                                 return_when=asyncio.FIRST_COMPLETED)
    if tunnel.first_url.done():
        tunnel.first_url.result()  # raises TunnelSetupError
        return True
    if done:
        return False
    raise asyncio.TimeoutError


def lan_ip() -> str:
    """Best-effort LAN address. A UDP connect sends no packets."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def installed_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("simple-ars")
    except PackageNotFoundError:
        return ""


def update_check_wanted(args: argparse.Namespace) -> bool:
    """The start-up version check runs unless --no-update-check or SIMPLE_ARS_NO_UPDATE_CHECK is set (not 0/empty)."""
    off = os.environ.get(updatecheck.ENV_OFF, "").strip().lower()
    return not args.no_update_check and off in ("", "0", "false", "no")


def version_label(changelog: Path | None = None) -> str:
    """ "0.2.0 (2026-12-03)": the installed version, and its release date from CHANGELOG.md when found."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        v = version("simple-ars")
    except PackageNotFoundError:
        return "unknown version"
    path = changelog or Path(__file__).resolve().parents[2] / "CHANGELOG.md"
    try:
        m = re.search(rf"^## {re.escape(v)} — (\d{{4}}-\d{{2}}-\d{{2}})", path.read_text(encoding="utf-8"), re.M)
    except OSError:
        m = None
    return f"{v} ({m.group(1)})" if m else v


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="simple-ars", description="Small self-hosted audience response system.")
    p.add_argument("--version", action="version", version=f"simple-ars {version_label()}")
    p.add_argument("questions", help="path to the question YAML file")
    p.add_argument("--port", type=int, default=8000)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--public-url", help="use this public URL (you run the tunnel yourself)")
    g.add_argument("--no-tunnel", action="store_true", help="same Wi-Fi only: http://<LAN IP>:<port>")
    g.add_argument("--cloudflare-tunnel-config", metavar="FILE",
                   help="run your Cloudflare named tunnel from its config file, e.g. ~/.cloudflared/my-ars-tunnel.yml "
                        "(fixed address; simple-ars starts, restarts and stops cloudflared)")
    g.add_argument("--pinggy", choices=("free", "pro"),
                   help="use a Pinggy tunnel through the system ssh (no download): free (a plain http address with a "
                        "port, which changes every 60 minutes) or pro (a fixed https address; needs your access token "
                        "in SIMPLE_ARS_PINGGY_TOKEN, which may be in .env). Goes through https_proxy if set")
    p.add_argument("--runs-dir", default="runs", help="where per-run results go (default: runs/)")
    p.add_argument("--no-browser", action="store_true", help="don't open the presenter page")
    p.add_argument("--ai", choices=("claude", "antigravity", "codex", "openai", "anthropic", "none"), default="claude",
                   help="AI that groups text answers: claude (Claude Code CLI, default), antigravity (Google's agy "
                        "CLI), codex (OpenAI's Codex CLI with a ChatGPT login), openai (any OpenAI-compatible API: OpenAI, Gemini, OpenRouter, Ollama, vLLM...) or "
                        "anthropic (Anthropic API), or none (no AI at all: raw word clouds, names as typed, no sorting). The two APIs read SIMPLE_ARS_AI_BASE_URL, SIMPLE_ARS_AI_API_KEY "
                        "and SIMPLE_ARS_AI_MODEL from the environment")
    p.add_argument("--ai-model", help=f"model for grouping and sorting with --ai antigravity (default {AGY_DEFAULT_MODEL}, "
                                      f"and {AGY_SORT_MODEL} to sort answers; list: agy models), openai or anthropic "
                                      f"(instead of {ENV_MODEL}); with --ai codex: the account's default model if not given")
    p.add_argument("--presenter-key", metavar="KEY",
                   help="use this presenter key (4 to 200 characters, no spaces) instead of a random one "
                        "(also: SIMPLE_ARS_PRESENTER_KEY, which may be in .env)")
    p.add_argument("--check", action="store_true", help="check the question file and exit; starts nothing")
    p.add_argument("--no-update-check", action="store_true",
                   help="don't check GitHub for a newer simple-ars at start (also: SIMPLE_ARS_NO_UPDATE_CHECK=1)")
    a = p.parse_args(argv)
    if a.ai_model and a.ai == "none":
        p.error("--ai-model doesn't apply to --ai none (no AI is used)")
    if a.ai_model and a.ai == "claude":
        p.error("--ai-model doesn't apply to --ai claude (Claude Code uses Haiku, and Sonnet to sort answers)")
    if a.ai == "openai" and not (a.ai_model or os.environ.get(ENV_MODEL, "").strip()) and not a.check:
        p.error(f"--ai openai needs a model: set {ENV_MODEL} (e.g. gpt-oss-120b) or start with --ai-model")
    if a.ai in ("openai", "anthropic"):
        try:
            ApiSettings()
        except ValueError as e:
            p.error(str(e))
    return a


def new_run_dir(runs_dir: Path, now: datetime) -> Path:
    """A new, empty run folder named for the start time; a second start within the same second gets "-2", "-3"…
    so two runs never share a folder."""
    runs_dir.mkdir(parents=True, exist_ok=True)
    base = now.strftime("%Y%m%d-%H%M%S")
    n = 1
    while True:
        folder = runs_dir / (base if n == 1 else f"{base}-{n}")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            n += 1


def presenter_key_setting(args: argparse.Namespace, environ=None) -> str | None:
    """The presenter key chosen by the user (`--presenter-key`, else SIMPLE_ARS_PRESENTER_KEY), or None.

    Trimmed; 4 to 200 printable ASCII characters (no spaces). A bad key
    prints the rule and exits 2."""
    environ = os.environ if environ is None else environ
    raw = getattr(args, "presenter_key", None)
    if raw is None:
        raw = environ.get("SIMPLE_ARS_PRESENTER_KEY")
    if raw is None or not raw.strip():
        return None
    key = raw.strip()
    rule = None
    if len(key) < 4:
        rule = "must be at least 4 characters"
    elif len(key) > 200:
        rule = "must be at most 200 characters"
    elif any(not 33 <= ord(c) <= 126 for c in key):
        rule = "may only use letters, digits and symbols on a standard keyboard, no spaces"
    if rule:
        print(f"The presenter key {rule}.", file=sys.stderr)
        sys.exit(2)
    return key


def main(argv: list[str] | None = None) -> None:
    loaded = load_env_file()  # SIMPLE_ARS_* settings from ./.env, if there is one (.env.example)
    args = parse_args(argv)
    args.presenter_key = presenter_key_setting(args)
    if loaded and not args.check:
        print(f"Read {', '.join(loaded)} from .env", flush=True)

    try:
        qfile, warnings = load_questions(args.questions)
    except QuestionFileError as e:
        print(f"Question file {args.questions} has errors:", file=sys.stderr)
        for err in e.errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(2)
    base_dir = Path(args.questions).resolve().parent
    pictures, picture_warnings = PictureStore.load(qfile.questions, base_dir)
    page_pictures, page_picture_warnings = PagePictures.load(qfile.questions, base_dir)
    if pictures.errors or page_pictures.errors:
        print(f"Question file {args.questions} has errors:", file=sys.stderr)
        for err in [*pictures.errors, *page_pictures.errors]:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(2)
    picture_line, total_warnings = pictures.summary(base_dir)
    warnings = [*warnings, *picture_warnings, *total_warnings, *page_picture_warnings]
    page_picture_line = page_pictures.summary()
    if args.check:
        kinds = [k for k, on in (("party", qfile.named), ("quiz", qfile.has_quiz)) if on] or ["talk"]
        n_multi = sum(q.multi and q.type == "choice" for q in qfile.questions)
        select_all = f", {n_multi} select-all" if n_multi else ""
        n_score = sum(q.type == "scoreboard" for q in qfile.questions)
        n_page = sum(q.type == "page" for q in qfile.questions)
        counts = f"{qfile.question_count} question{'' if qfile.question_count == 1 else 's'}"
        if n_score:
            counts += f", {n_score} scoreboard{'s' if n_score != 1 else ''}"
        if n_page:
            counts += f", {n_page} info page{'s' if n_page != 1 else ''}"
        print(f"OK: {args.questions}: {counts} ({', '.join(kinds)}){select_all}, "
              f"language {qfile.language}")
        if picture_line:
            print(picture_line)
        if page_picture_line:
            print(page_picture_line)
        for w in warnings:
            print(f"  warning: {w}")
        sys.exit(0)
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    if picture_line:
        print(picture_line.split("\n")[0], flush=True)
    if page_picture_line:
        print(page_picture_line, flush=True)

    question_file = str(Path(args.questions).resolve())
    run_dir = new_run_dir(Path(args.runs_dir), datetime.now())
    lock = RunLock(run_dir)
    if not lock.acquire():
        print("This run is already open in another simple-ars.", file=sys.stderr)
        sys.exit(2)
    try:
        run_locked(args, qfile, pictures, page_pictures, question_file, run_dir)
    finally:
        lock.release()


def signal_cap_for(args) -> int:
    """Signal sockets allowed: 100 on the Quick Tunnel simple-ars starts itself, else the default."""
    mode = getattr(args, "pinggy", None)
    if mode:
        # Pinggy documents no connection cap (decisions.md Q69). Free gets the Quick Tunnel's limit, since 100
        # phones already wait for new connections there; Pro the default.
        return QUICK_TUNNEL_SIGNAL_CAP if mode == "free" else DEFAULT_SIGNAL_CAP
    if args.public_url:  # a Quick Tunnel started by hand has the same limit
        host = (urlsplit(args.public_url).hostname or "").lower()
        return QUICK_TUNNEL_SIGNAL_CAP if host.endswith(".trycloudflare.com") else DEFAULT_SIGNAL_CAP
    if args.cloudflare_tunnel_config or args.no_tunnel:
        return DEFAULT_SIGNAL_CAP
    return QUICK_TUNNEL_SIGNAL_CAP


def ws_limits() -> dict:
    """uvicorn settings for /api/signal: phones send nothing, so frames stay tiny and uncompressed."""
    return {"ws_max_size": 4096, "ws_per_message_deflate": False}


def run_locked(args, qfile, pictures, page_pictures, question_file, run_dir) -> None:
    storage = RunStorage(run_dir)
    question_copy = keep_question_copy(question_file, qfile, run_dir)
    engine = Engine(
        qfile,
        run_secret=secrets.token_bytes(32),
        presenter_key=args.presenter_key or secrets.token_urlsafe(18),  # random: 24 chars
        sink=storage,
        question_file=question_file,
    )

    engine.question_copy = question_copy
    cloudflared = None
    pinggy_setup = None
    if args.pinggy:  # the system ssh; never cloudflared (no lookup, no download)
        try:
            pinggy_setup = pinggy.prepare(args.pinggy, Path(args.runs_dir))
        except TunnelSetupError as e:
            if e.code:
                tunnel_json(e.code, pinggy.TUNNEL_NAMES[args.pinggy], str(e))
            print(str(e), file=sys.stderr)
            sys.exit(2)
        engine.tunnel_status = "starting"
        host = "127.0.0.1"
    elif args.public_url:
        engine.public_url = args.public_url.rstrip("/")
        engine.tunnel_status = "starting"
        host = "127.0.0.1"
    elif args.cloudflare_tunnel_config:
        try:
            cloudflared = preflight(quick=False)
            engine.public_url = read_named_config(args.cloudflare_tunnel_config, args.port)
        except TunnelSetupError as e:
            if e.code:
                tunnel_json(e.code, "named", str(e))
            print(str(e), file=sys.stderr)
            sys.exit(2)
        engine.tunnel_status = "starting"
        host = "127.0.0.1"
    elif args.no_tunnel:
        engine.public_url = f"http://{lan_ip()}:{args.port}"
        engine.tunnel_status = "lan"
        host = "0.0.0.0"
    else:
        try:
            cloudflared = preflight()
        except TunnelSetupError as e:
            if e.code:
                tunnel_json(e.code, "quick", str(e))
            print(str(e), file=sys.stderr)
            sys.exit(2)
        engine.tunnel_status = "starting"
        host = "127.0.0.1"
    pinggy.forget_token()  # read by prepare() if needed; child programs (AI, browser, ssh) must not inherit it

    engine.start()
    app = create_app(engine, pictures=pictures, page_pictures=page_pictures, signal_cap=signal_cap_for(args))

    def on_term(signum, frame):  # another program stops us, or the terminal closes: shut down like Ctrl-C
        raise KeyboardInterrupt

    for sig in stop_signals():  # uvicorn restores these and re-raises after its own shutdown (SIGHUP it leaves to us)
        signal.signal(sig, on_term)
    patch_connection_lost()  # Windows: a phone's reset connection must not hang Ctrl-C
    code = 0
    try:
        code = asyncio.run(serve(app, engine, host, args, run_dir, cloudflared, pinggy_setup))
    except KeyboardInterrupt:
        pass
    finally:
        engine.shutdown()
        storage.close()
        print("\nsimple-ars stopped. Results:", run_dir)
    if code == 0:
        # The same AI CLI as grouping, already checked at start (for agy: its tool lock too); none if it failed.
        runner = getattr(app.state, "runner", None) if engine.ai_available else None
        offer_report(run_dir, runner)
    sys.exit(code)


def stop_signals() -> list[signal.Signals]:
    """The signals that stop simple-ars like Ctrl-C does, so the results are written: SIGTERM everywhere, SIGHUP
    (terminal closed) on POSIX, SIGBREAK (Ctrl-Break) on Windows. Closing a Windows console window also sends
    SIGBREAK, but Windows ends the process as soon as the handler returns, before Python's handler runs, so that
    stop writes no results; `simple-ars-report` finishes such a run. On Windows, stop with Ctrl-C."""
    names = ["SIGTERM", "SIGHUP"] if sys.platform != "win32" else ["SIGTERM", "SIGBREAK"]
    return [getattr(signal, n) for n in names if hasattr(signal, n)]


def keep_question_copy(question_file: str | Path, qfile, run_dir: str | Path) -> str | None:
    """Copy the question file and its pictures into the run folder. Returns the copy's path inside the run
    folder, or None (after a warning on stderr) when it could not be made."""
    reason = copy_questions(Path(question_file), qfile.picture_paths(), Path(run_dir))
    if reason is None:
        return QUESTION_COPY
    print(f"warning: could not copy the question file into the run folder: {reason}", file=sys.stderr)
    return None


def ready_info(engine: Engine, args: argparse.Namespace, run_dir: Path) -> dict:
    """The addresses for launchers and scripts, printed as the `READY_JSON` line. No session code of its own."""
    public = engine.public_url
    local = f"http://localhost:{args.port}"
    return {
        "version": installed_version(),
        "port": args.port,
        "presenter_url": f"{local}/present?key={quote(engine.presenter_key, safe='')}",
        "presenter_remote_url": remote_presenter_url(engine) if public else None,
        "presenter_remote_qr_url": f"{local}/present/qr?key={quote(engine.presenter_key, safe='')}" if public else None,
        "audience_url": title_join_url(engine) if public else None,
        "public_url": public or None,
        "run_dir": str(Path(run_dir).resolve()),
    }


def keep_awake() -> None:
    """Keep the laptop (and its display) awake while the server runs."""
    if sys.platform == "darwin":
        subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])
    elif sys.platform == "win32":
        import ctypes

        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED; lasts until this process exits.
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)


def tunnel_status_handler(engine: Engine, args: argparse.Namespace, run_dir: Path):
    """on_status for tunnels whose address can change on a restart (Quick Tunnel, Pinggy): a new address is
    printed with a `READY_JSON {…, "changed": true}` line; a restart on the same address prints nothing."""
    def on_tunnel(status: str, url: str | None) -> None:
        old = engine.public_url
        engine.set_tunnel(status, url)
        if old and url and url != old:  # restart: the remote presenter link changed too
            print(f"Tunnel address changed. Audience: {title_join_url(engine)}", flush=True)
            for line in remote_link_lines(engine, args.port):
                print(line, flush=True)
            print(f"READY_JSON {json.dumps({**ready_info(engine, args, run_dir), 'changed': True})}", flush=True)
    return on_tunnel


async def serve(app, engine: Engine, host: str, args: argparse.Namespace, run_dir: Path, cloudflared: str | None,
                pinggy_setup: PinggySetup | None = None) -> int:
    config = uvicorn.Config(app, host=host, port=args.port, log_level="warning", access_log=False, workers=1, **ws_limits())
    server = uvicorn.Server(config)
    if args.ai == "none":  # deliberate: no warnings about missing AI anywhere (state.py ai_off)
        engine.ai_off, engine.ai_available = True, False
        console("off (--ai none): word clouds show raw answers, names show as typed, no sorting")
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            task.result()  # re-raise startup error (e.g. port in use)
            return 1
        await asyncio.sleep(0.05)

    presenter = f"http://localhost:{args.port}/present?key={quote(engine.presenter_key, safe='')}"
    tunnel: QuickTunnel | None = None  # or NamedTunnel
    side_tasks: list[asyncio.Task] = []

    # AI grouping: check the AI CLI in the background, then run the grouping loop (design-plan §8).
    if args.ai == "none":
        runner = None  # no AI at all: no check, no grouping loop, nothing to close or reuse for the report
        grouper = None
        app.state.runner = None
    else:
        runner = (AgyRunner(model=args.ai_model) if args.ai == "antigravity"
                  else CodexRunner(model=args.ai_model) if args.ai == "codex"
                  else make_api_runner(args.ai, args.ai_model) if args.ai in ("openai", "anthropic")
                  else ClaudeRunner())
        grouper = Grouper(engine, app.state.lock, runner)
        app.state.runner = runner  # reused for the report's AI summary after Ctrl-C

    def log_check(kind: str, ok: bool, why: str) -> None:
        last = runner.last or {}
        engine.sink.ai_call({"kind": kind, "ai": runner.name, "ok": ok, "error": why or None,
                             "isolated": getattr(runner, "isolated", None), "command": last.get("command"),
                             "returncode": last.get("returncode"), "cli_output": last.get("stdout"),
                             "stderr": last.get("stderr") or None})

    def unavailable(why: str, fix: str) -> None:
        print(f"warning: AI grouping unavailable. {runner.label} said: {why}", file=sys.stderr)
        print("  Text questions will show raw answers. Polls are not affected.", file=sys.stderr)
        print(f"  Fix: {fix}", file=sys.stderr)

    async def ai_check() -> None:
        ok, why = await check_available(runner)
        log_check("startup_check", ok, why)
        if ok and isinstance(runner, (AgyRunner, CodexRunner)):
            # agy and codex can't switch their tools off; make sure the lock really blocks them (antigravity.py).
            ok, why = await tools_locked(runner)
            log_check("tool_lock_test", ok, why)
            if not ok:
                engine.ai_available = False
                engine.sink.event("ai_check", ok=False, detail=f"tool lock test: {why}")
                engine.bump()
                unavailable(f"safety test failed: {why}",
                            "this Codex version has a tool simple-ars can't switch off; use another --ai, or tell the "
                            "simple-ars maintainers" if isinstance(runner, CodexRunner)
                            else "this agy version doesn't honour the deny rules; use --ai claude, or update agy.")
                return
        engine.ai_available = ok
        engine.sink.event("ai_check", ok=ok, detail=why)
        engine.bump()
        if not ok:
            unavailable(why, install_hint() if isinstance(runner, CodexRunner) and "not found" in why
                        else runner.login_hint)
        else:
            mode = "" if getattr(runner, "isolated", True) else " (using your Claude settings files for login)"
            model = (f", model {runner.model}, tools locked" if isinstance(runner, AgyRunner)
                     else f", model {runner.model or 'account default'}, tools locked" if isinstance(runner, CodexRunner)
                     else f", sorting with {runner.sort_model}" if args.ai in ("openai", "anthropic")
                     and runner.sort_model != runner.model else "")
            console(f"grouping ready ({runner.label} answered{model}){mode}")
            await grouper.loop()

    if runner is not None:
        side_tasks.append(asyncio.create_task(ai_check()))

    async def time_limit_ticks() -> None:
        # Opens quick-fire votes and stops timed votes on time even when nobody is polling (state.py check_deadline).
        while True:
            await asyncio.sleep(0.1)
            try:
                async with app.state.lock:
                    engine.check_deadline()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # never let the timer die
                engine.sink.event("time_limit_tick_failed", detail=str(e))

    side_tasks.append(asyncio.create_task(time_limit_ticks()))

    async def shut_down() -> None:
        with contextlib.suppress(Exception):
            await app.state.signals.close_all()  # phones' signal sockets say goodbye before anything else stops
        if grouper is not None:
            await grouper.close()  # kills a running `claude -p` / `agy -p` and waits for it to exit
        if tunnel:
            await tunnel.stop()
        for t in side_tasks:
            t.cancel()
        if side_tasks:  # e.g. the startup AI check, still waiting for its CLI
            await asyncio.wait(side_tasks, timeout=5)

    async def stop_early() -> int:
        """Ctrl-C while waiting for the first tunnel: stop cloudflared and the server, print no addresses."""
        server.should_exit = True
        await shut_down()
        with contextlib.suppress(BaseException):
            await task
        return 0

    if cloudflared and args.cloudflare_tunnel_config:
        print(f"Starting Cloudflare named tunnel for {engine.public_url}…", flush=True)
        tunnel = NamedTunnel(cloudflared, args.cloudflare_tunnel_config, engine.public_url or "", engine.set_tunnel)
        side_tasks.append(asyncio.create_task(tunnel.run()))
        try:
            if not await wait_first_url(tunnel, task, 120):  # includes startup retries
                return await stop_early()
        except asyncio.CancelledError:  # Ctrl-C
            await stop_early()
            raise
        except (TunnelSetupError, asyncio.TimeoutError) as e:
            msg = str(e) or "cloudflared did not connect to Cloudflare within 120s."
            print(f"Tunnel failed: {msg}", file=sys.stderr)
            print("Check the config file and the network; or use the Quick Tunnel "
                  "(no option) / --no-tunnel.", file=sys.stderr)
            await tunnel.stop()
            server.should_exit = True
            await task
            return 2
    elif pinggy_setup is not None:
        label = "Pinggy Free (TCP, plain http)" if pinggy_setup.mode == "free" else "Pinggy Pro"
        print(f"Starting {label} tunnel through ssh…", flush=True)
        tunnel = PinggyTunnel(pinggy_setup, args.port, tunnel_status_handler(engine, args, run_dir))
        side_tasks.append(asyncio.create_task(tunnel.run()))
        try:  # up to 3 ssh starts, each address checked (GET + POST echo) before anything is printed
            if not await wait_first_url(tunnel, task, PINGGY_STARTUP_S):
                return await stop_early()
        except asyncio.CancelledError:  # Ctrl-C
            await stop_early()
            raise
        except (TunnelSetupError, asyncio.TimeoutError) as e:
            if isinstance(e, asyncio.TimeoutError):  # the tunnel reported its other failures itself
                tunnel_json("connection_blocked", tunnel.name, pinggy.MESSAGES["connection_blocked"].format(via=""))
            msg = str(e) or f"Pinggy did not give a working address within {PINGGY_STARTUP_S}s."
            print(f"Tunnel failed: {msg}", file=sys.stderr)
            await tunnel.stop()
            server.should_exit = True
            await task
            return 2
    elif cloudflared:
        print("Starting Cloudflare Quick Tunnel…", flush=True)
        tunnel = QuickTunnel(cloudflared, args.port, tunnel_status_handler(engine, args, run_dir))
        side_tasks.append(asyncio.create_task(tunnel.run()))
        try:  # up to 5 tunnels, each proven by an echo through it before anything is printed
            if not await wait_first_url(tunnel, task, QUICK_TUNNEL_STARTUP_S):
                return await stop_early()
        except asyncio.CancelledError:  # Ctrl-C
            await stop_early()
            raise
        except (TunnelSetupError, asyncio.TimeoutError) as e:
            msg = str(e) or f"cloudflared did not give a working public URL within {QUICK_TUNNEL_STARTUP_S}s."
            print(f"Tunnel failed: {msg}", file=sys.stderr)
            print("Try again, or use --public-url / --no-tunnel.", file=sys.stderr)
            await tunnel.stop()
            server.should_exit = True
            await task
            return 2
    elif args.public_url:
        async def check_public() -> None:
            result = await self_test(engine.public_url or "")
            engine.set_tunnel({"ok": "ready", "no_post": "no_post"}.get(result, "unverified"), engine.public_url)
            if result == "no_post":
                print(NO_POST_WARNING.format(url=engine.public_url), file=sys.stderr)
            elif result != "ok":
                print(f"warning: {engine.public_url}/healthz did not answer — is your tunnel running?", file=sys.stderr)
        side_tasks.append(asyncio.create_task(check_public()))

    print(f"simple-ars {version_label()} ready", flush=True)
    print(f"Presenter:        {presenter}")
    for line in remote_link_lines(engine, args.port):
        print(line)
    print(f"Audience:         {title_join_url(engine) if engine.public_url else None}")
    made_up = "" if engine.qfile.code else "  (made up at start: set a top-level `code` in the file to fix it)"
    print(f"Code:             {engine.join_code}{made_up}")
    print(f"Results:          {run_dir}/", flush=True)
    print(f"READY_JSON {json.dumps(ready_info(engine, args, run_dir))}", flush=True)
    print("\nPress Ctrl-C to stop. Results are saved when it stops.", flush=True)
    if update_check_wanted(args):
        side_tasks.append(asyncio.create_task(updatecheck.check(installed_version(), lambda m: print(m, flush=True))))
    keep_awake()
    if not args.no_browser:
        if sys.platform == "darwin":
            subprocess.Popen(["open", presenter])
        else:
            webbrowser.open(presenter)  # Windows / Linux default browser

    try:
        await task
    finally:
        await shut_down()
    return 0


if __name__ == "__main__":
    main()
