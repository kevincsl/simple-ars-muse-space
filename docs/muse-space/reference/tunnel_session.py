#!/usr/bin/env python3
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
"""Start/stop a tunnel simple-ars session on behalf of the space.

Run by a Muse worker (has egress-proxy env) when the space writes a
tunnel request via the relay. Reports state back through the relay's
/tunnel/status so the space can direct the teacher to the presenter page.

Links are published only after the launcher's tunnel link gate passes
("Link gate: OK" in the session log): GET /api/healthz + POST /api/echo
(simple-ars 1.5.1+ contract, docs/for-ai-agents.md) must both pass
through the public tunnel URL first, so a dead tunnel — or one that
passes GET but not vote POSTs (mode "no_post") — surfaces as
state=error with a link_gate diagnosis instead of dead links in the space.
The link_gate summary is carried into the running/error status either way.

Process cleanup is INSTANCE-SCOPED: start() records the launcher PID
(its own process group, via start_new_session) in tunnel/session.pid,
and kill_existing() kills that PID/process group. It must never match
another ARS instance's processes — no broad pkill patterns like
"simple_ars" or "a.pinggy.io", which on a shared VM would kill a
production or second test instance's launcher, engine, and tunnel.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TUNNEL = ROOT / "tunnel"
LOG = TUNNEL / "session.log"
REPORT_LOG = TUNNEL / "report.log"
PIDFILE = TUNNEL / "session.pid"
RELAY = f"http://127.0.0.1:{os.environ.get('RELAY_PORT', '8100')}"
# Must match ENGINE_PORT in this instance's launch_tunnel.py.
ENGINE_PORT = int(os.environ.get("ENGINE_PORT", "8000"))
BRIDGE_PORT = int(os.environ.get("BRIDGE_PORT", os.environ.get("MUSE_AI_BRIDGE_PORT", "8200")))


def post_status(obj):
    req = urllib.request.Request(
        RELAY + "/tunnel/status", data=json.dumps(obj).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(req, timeout=10).read()


def _parse_link_gate(text):
    """Last LINK_GATE_JSON summary from the launcher log, or None.
    Contains host/status/timing per fetch attempt — never the presenter
    key or join code (the launcher logs host only)."""
    found = re.findall(r"LINK_GATE_JSON (\{.*\})", text)
    if not found:
        return None
    try:
        return json.loads(found[-1])
    except Exception:
        return None


def _redact(text):
    """Scrub presenter key / join code out of a log tail before it goes
    into relay status."""
    return re.sub(r"([?&](?:key|code)=)[^&\s]+", r"\1…", text)


def _pidfile_pid():
    try:
        data = json.loads(PIDFILE.read_text(encoding="utf-8"))
        return int(data["pid"]) if isinstance(data, dict) else int(data)
    except Exception:
        try:
            return int(PIDFILE.read_text(encoding="utf-8").strip())
        except Exception:
            return None


def _is_our_launcher(pid):
    """Guard against PID reuse: only kill a PID whose cmdline is this
    instance's launch_tunnel.py."""
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except Exception:
        return False
    return str(ROOT / "launch_tunnel.py") in cmdline


def _kill_pid_group(pid):
    """SIGTERM the launcher's process group (launcher + engine + ssh
    tunnel are all in it), escalating to SIGKILL after a grace period."""
    try:
        pgid = os.getpgid(pid)
    except ProcessLookupError:
        return
    for sig, grace in ((signal.SIGTERM, 5), (signal.SIGKILL, 2)):
        try:
            os.killpg(pgid, sig)
        except (ProcessLookupError, PermissionError):
            return
        deadline = time.time() + grace
        while time.time() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.2)


def kill_existing():
    """Stop THIS instance's previous session only.

    Primary path: the PID recorded at launch. Fallback (pidfile missing,
    e.g. a session started by an older version): pkill patterns scoped to
    this instance's launcher path and engine port — another instance has
    a different workdir and engine port, so it cannot match. Never use
    unscoped patterns ("launch_tunnel.py", "simple_ars", "a.pinggy.io").
    """
    pid = _pidfile_pid()
    if pid and _is_our_launcher(pid):
        _kill_pid_group(pid)
    elif pid is None:
        patterns = [
            re.escape(str(ROOT / "launch_tunnel.py")),
            rf"simple_ars.*--port {ENGINE_PORT}( |$)",
            rf"0:localhost:{ENGINE_PORT}( |$)",
        ]
        for pat in patterns:
            subprocess.run(["pkill", "-f", pat], capture_output=True)
        time.sleep(2)
    # A stale pidfile (dead or reused PID) needs no kill; just drop it.
    PIDFILE.unlink(missing_ok=True)


def start(yaml_path, title):
    kill_existing()
    TUNNEL.mkdir(parents=True, exist_ok=True)
    with open(LOG, "w") as log:
        proc = subprocess.Popen(
            [sys.executable, "-u", str(ROOT / "launch_tunnel.py"), yaml_path],
            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True,
            env={**os.environ, "ENGINE_PORT": str(ENGINE_PORT), "BRIDGE_PORT": str(BRIDGE_PORT)})
    # Record the launcher PID so stop()/next start() kill exactly this
    # session's process group, never another instance's processes.
    PIDFILE.write_text(json.dumps(
        {"pid": proc.pid, "started_at": time.time()}), encoding="utf-8")
    # 240s: the launcher's link gate/rebuild budget is ~90s on top of
    # tunnel setup, and the AI grouping check runs in parallel.
    deadline = time.time() + 240
    info = {}
    link_gate = None
    while time.time() < deadline:
        text = LOG.read_text(errors="replace") if LOG.exists() else ""
        # Last match wins (defense in depth: the launcher already buffers
        # link lines until the link gate passes, so a failed attempt's
        # stale links should never be in the log at all).
        for key, pat in (("presenter_url", r"Presenter Remote:\s+(\S+)"),
                         ("audience_url", r"Audience:\s+(\S+)"),
                         ("code", r"Code:\s+(\d+)")):
            found = re.findall(pat, text)
            if found:
                info[key] = found[-1]
        if "AI grouping ready" in text:
            info["ai_ready"] = True
        link_gate = _parse_link_gate(text) or link_gate
        if "Link gate: FAILED" in text:
            # Links were never published; clean up the launcher (it exits
            # on its own, this just guarantees no orphan session) and
            # report the diagnosis instead of dead links.
            kill_existing()
            mode = (link_gate or {}).get("mode", "none")
            post_status({"state": "error", "title": title,
                         "error": (f"連結把關失敗（mode={mode}），"
                                   "未發布連結，請再試一次。/ Tunnel "
                                   "link gate (healthz+echo) failed "
                                   f"(mode={mode}); links were not "
                                   "published. Please try again."),
                         "link_gate": link_gate,
                         "log_tail": _redact(text[-800:])})
            return 1
        link_gate_ok = "Link gate: OK" in text or bool(
            link_gate and link_gate.get("ok"))
        if (info.get("presenter_url") and info.get("audience_url")
                and info.get("ai_ready") and link_gate_ok):
            break
        if "did not produce a URL" in text or "problems above" in text:
            post_status({"state": "error", "title": title,
                         "error": "tunnel launch failed",
                         "link_gate": link_gate,
                         "log_tail": _redact(text[-800:])})
            return 1
        time.sleep(2)
    # Link lines only reach the log after the link gate passes, so their
    # presence here means the tunnel verified; publish even if the AI
    # grouping check is still running or unavailable (previous behaviour).
    if not (info.get("presenter_url") and info.get("audience_url")):
        text = LOG.read_text(errors="replace") if LOG.exists() else ""
        kill_existing()
        post_status({"state": "error", "title": title,
                     "error": "tunnel launch timed out",
                     "link_gate": _parse_link_gate(text) or link_gate,
                     "log_tail": _redact(text[-800:])})
        return 1
    status = {"state": "running", "title": title,
              "started_at": time.time(), **info}
    if link_gate:
        status["link_gate"] = link_gate
    # expires_at is internal diagnostics for the free Pinggy tunnel
    # only; Pinggy Pro has no fixed expiry, and it is never displayed.
    if not (Path.home() / ".config" / "pinggy" / "token").exists():
        status["expires_at"] = status["started_at"] + 3600
    post_status(status)
    print(json.dumps(info))
    return 0


def _report_log(text):
    TUNNEL.mkdir(parents=True, exist_ok=True)
    with open(REPORT_LOG, "a", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")


def _has_votes(run_dir):
    """answers.csv is written only when a student actually answers;
    a header-only file also means no votes."""
    answers = run_dir / "answers.csv"
    if not answers.exists():
        return False
    try:
        lines = [ln for ln in answers.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    except Exception:
        return False
    return len(lines) > 1


def make_report(run_dir):
    """simple-ars final report: AI summary via Muse bridge, HTML -> PDF.

    Returns (report_path, report_error, report_skipped_reason); exactly
    one of the three is normally set, except that an HTML report whose
    PDF conversion failed returns both a path and report_error. All
    simple-ars-report / WeasyPrint output is logged to tunnel/report.log
    so failures are diagnosable instead of silently yielding report: null.
    A session with no votes yields no report by design (zip only), with
    report_skipped_reason saying so plainly.
    """
    _report_log(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} make_report {run_dir} ===")
    if not _has_votes(run_dir):
        reason = ("no votes were recorded in this session, so no report "
                  "PDF was generated (results zip only)")
        _report_log(f"skipped: {reason}")
        return None, None, reason
    env = dict(os.environ)
    env.update({"SIMPLE_ARS_AI_BASE_URL": f"http://127.0.0.1:{BRIDGE_PORT}/v1",
                "SIMPLE_ARS_AI_MODEL": "muse", "SIMPLE_ARS_AI_TIMEOUT": "300",
                "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"})
    report_error = None
    try:
        proc = subprocess.run([str(ROOT / "venv" / "bin" / "simple-ars-report"),
                               "--ai", "openai", str(run_dir)],
                              cwd=ROOT, env=env, timeout=420,
                              capture_output=True, text=True)
        _report_log(f"simple-ars-report exit={proc.returncode}\n"
                    f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}")
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip()[-500:]
            report_error = (f"simple-ars-report exited {proc.returncode}: {tail} "
                            f"(full output in tunnel/report.log)")
    except Exception as e:
        _report_log(f"simple-ars-report failed to run: {e!r}")
        report_error = f"simple-ars-report failed to run: {e} (see tunnel/report.log)"
    html = run_dir / f"ars_report_{run_dir.name}.html"
    pdf = run_dir / f"ars_report_{run_dir.name}.pdf"
    if html.exists() and not pdf.exists():
        try:
            proc = subprocess.run([str(ROOT / "venv" / "bin" / "python"), "-c",
                                   "from weasyprint import HTML; import sys; "
                                   "HTML(filename=sys.argv[1]).write_pdf(sys.argv[2])",
                                   str(html), str(pdf)],
                                  timeout=180, capture_output=True, text=True)
            _report_log(f"weasyprint exit={proc.returncode}\n"
                        f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}")
            if proc.returncode != 0 or not pdf.exists():
                tail = (proc.stderr or proc.stdout or "").strip()[-500:]
                report_error = (f"PDF conversion (WeasyPrint) failed: {tail} "
                                f"(full output in tunnel/report.log); "
                                f"HTML report delivered instead")
        except Exception as e:
            _report_log(f"weasyprint failed to run: {e!r}")
            report_error = (f"PDF conversion (WeasyPrint) failed: {e} "
                            f"(see tunnel/report.log); HTML report delivered instead")
    if pdf.exists():
        return str(pdf), None, None
    if html.exists():
        return str(html), report_error, None
    return None, report_error or "no report was produced (see tunnel/report.log)", None


def stop():
    kill_existing()
    export = report = report_error = report_skipped_reason = None
    runs = sorted((ROOT / "runs").glob("20*"), key=lambda p: p.stat().st_mtime)
    if runs:
        latest = runs[-1]
        report, report_error, report_skipped_reason = make_report(latest)
        out = ROOT / "exports" / f"simple-ars-{latest.name}.zip"
        out.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f in latest.iterdir():
                if f.is_file():
                    z.write(f, f"{latest.name}/{f.name}")
        export = str(out)
    else:
        report_skipped_reason = "no session run folder was found, so no report was generated"
    status = {"state": "idle", "stopped_at": time.time(),
              "export": export, "report": report}
    # When there is no PDF, say why — in status and in the send-files
    # notify — instead of a bare report: null that looks like a failure.
    if report_error:
        status["report_error"] = report_error
    if report_skipped_reason:
        status["report_skipped_reason"] = report_skipped_reason
    post_status(status)
    if report or export:
        notify = {"action": "send-files", "report": report, "export": export,
                  "requested_at": time.time()}
        if report_error:
            notify["report_error"] = report_error
        if report_skipped_reason:
            notify["report_skipped_reason"] = report_skipped_reason
        (ROOT / "tunnel" / "notify.json").write_text(json.dumps(notify))
    print("stopped", export, report, report_error or report_skipped_reason or "")
    return 0


if __name__ == "__main__":
    req = json.loads((TUNNEL / "request.json").read_text(encoding="utf-8"))
    if req.get("action") == "stop":
        sys.exit(stop())
    sys.exit(start(req["yaml"], req.get("title", "ARS")))
