#!/usr/bin/env python3
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
"""Start/stop a tunnel simple-ars session on behalf of the space.

Run by a Muse worker (has egress-proxy env) when the space writes a
tunnel request via the relay. Reports state back through the relay's
/tunnel/status so the space can direct the teacher to the presenter page.

The engine's start-up update check is DISABLED by the launcher
(SIMPLE_ARS_NO_UPDATE_CHECK=1, Samson 2026-12-15): its
raw.githubusercontent.com fetch raises a task-scoped-only permission
card on every class start in Muse. No update notice is shown.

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
import fcntl
import html as _html
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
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
    # Remember when this session was requested so stop() only reports
    # a run folder created for THIS session — never the previous
    # class's, when Stop is pressed before the engine even started.
    try:
        _requested_at = json.loads(
            (TUNNEL / "request.json").read_text(encoding="utf-8")
        ).get("requested_at") or time.time()
    except Exception:
        _requested_at = time.time()
    (TUNNEL / "session-started.json").write_text(
        json.dumps({"requested_at": _requested_at}), encoding="utf-8")
    # Stale update marker from a previous session must not merge into
    # this one (relay merges tunnel/update-available.json when running).
    (TUNNEL / "update-available.json").unlink(missing_ok=True)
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
        # A Stop pressed while starting rewrites request.json; honor it
        # instead of publishing links for a class the teacher cancelled.
        try:
            _req = json.loads((TUNNEL / "request.json").read_text(encoding="utf-8"))
        except Exception:
            _req = {}
        if _req.get("action") == "stop":
            kill_existing()
            post_status({"state": "idle", "title": title,
                         "stopped_at": time.time()})
            print("start cancelled by stop request")
            return 0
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
    # Public Presenter Remote QR page (1.7.0): presenter link with
    # /present changed to /present/qr — teacher scans it with a phone
    # to get the presenter page; the QR page keeps the key out of the
    # address bar of the computer that opens it (on the phone, the
    # presenter page hides the key itself).
    if info.get("presenter_url") and "/present?" in info["presenter_url"]:
        info["presenter_qr_url"] = info["presenter_url"].replace(
            "/present?", "/present/qr?", 1)
    # The launcher records the tunnel actually in use (TUNNEL_JSON);
    # copy it into status.json so a running session shows the real
    # mode — the relay merges {**tunnel_info(), **status}, so this
    # wins over its pre-session prediction.
    _tm = re.findall(r"TUNNEL_JSON (\{.*\})", text)
    if _tm:
        try:
            _tunnel = json.loads(_tm[-1])
            if _tunnel.get("tunnel_mode") in ("pinggy", "pinggy-pro",
                                              "cloudflare"):
                info["tunnel_mode"] = _tunnel["tunnel_mode"]
                info["tunnel_hostname"] = _tunnel.get("tunnel_hostname")
        except Exception:
            pass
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


# --- MathML -> styled HTML spans (report PDF only) -----------------------
# WeasyPrint has no MathML layout: it flattens <math> to running text
# (integral limits become "∫02", fractions lose their bar). The report
# HTML itself is correct in a browser and is delivered untouched; only
# the copy fed to WeasyPrint has each <math> element rewritten as
# styled spans (sup/sub, stacked limits, fraction bar, radical).

_MATHML_PDF_CSS = """
.ars-math { font-family: "DejaVu Serif", "Noto Serif", serif; white-space: nowrap; }
.ars-math-block { display: block; text-align: center; margin: 0.4em 0; }
.ars-math mi, .ars-math .ars-mi { font-style: italic; }
.ars-math sup, .ars-math sub { font-size: 0.68em; line-height: 1; }
.ars-math sup { vertical-align: 0.55em; }
.ars-math sub { vertical-align: -0.25em; }
.ars-msubsup, .ars-munderover { display: inline-block; vertical-align: middle; }
.ars-limits { display: inline-block; vertical-align: middle; margin-left: 0.06em; }
.ars-limits .ars-sup, .ars-limits .ars-sub {
  display: block; font-size: 0.68em; line-height: 1.1; text-align: left; }
.ars-stack { display: inline-block; vertical-align: middle; text-align: center; }
.ars-stack .ars-over, .ars-stack .ars-under {
  display: block; font-size: 0.68em; line-height: 1.1; }
.ars-frac { display: inline-block; vertical-align: middle; text-align: center;
  margin: 0 0.12em; }
.ars-frac .ars-num, .ars-frac .ars-den { display: block; padding: 0 0.18em;
  font-size: 0.82em; line-height: 1.25; }
.ars-frac .ars-den { border-top: 0.055em solid currentColor; }
.ars-sqrt .ars-radicand { border-top: 0.055em solid currentColor;
  padding: 0 0.12em 0 0.05em; }
.ars-root-index { font-size: 0.62em; vertical-align: 0.75em; margin-right: -0.35em; }
.ars-mtable { display: inline-table; vertical-align: middle; }
.ars-mtr { display: table-row; }
.ars-mtd { display: table-cell; padding: 0 0.25em; text-align: center; }
"""


def _math_children(el):
    parts = [_html.escape(el.text)] if el.text and el.text.strip() else []
    for child in el:
        parts.append(_mathml_element(child))
        if child.tail and child.tail.strip():
            parts.append(_html.escape(child.tail))
    return "".join(parts)


def _math_kid(el, index):
    kids = list(el)
    return _mathml_element(kids[index]) if index < len(kids) else ""


def _mathml_element(el):
    """One MathML element -> styled HTML. Unknown elements degrade to
    their children (never to nothing); text is always escaped."""
    tag = el.tag.rsplit("}", 1)[-1].lower()
    if tag in ("annotation", "annotation-xml"):
        return ""
    if tag in ("mi", "mn", "mo", "mtext", "ms"):
        text = _html.escape("".join(el.itertext()))
        if tag == "mi":
            return f'<span class="ars-mi">{text}</span>'
        return f"<span>{text}</span>"
    if tag == "mspace":
        width = el.get("width") or "0.167em"
        if not re.fullmatch(r"[0-9.]+(em|ex|px|%)", width):
            width = "0.167em"
        return f'<span style="display:inline-block;width:{width}"></span>'
    if tag == "msup":
        return f"{_math_kid(el, 0)}<sup>{_math_kid(el, 1)}</sup>"
    if tag == "msub":
        return f"{_math_kid(el, 0)}<sub>{_math_kid(el, 1)}</sub>"
    if tag == "msubsup":
        return (f'<span class="ars-msubsup">{_math_kid(el, 0)}'
                f'<span class="ars-limits">'
                f'<span class="ars-sup">{_math_kid(el, 2)}</span>'
                f'<span class="ars-sub">{_math_kid(el, 1)}</span>'
                f"</span></span>")
    if tag in ("munder", "mover", "munderover"):
        over = _math_kid(el, 2) if tag == "munderover" else (
            _math_kid(el, 1) if tag == "mover" else "")
        under = _math_kid(el, 1) if tag in ("munder", "munderover") else ""
        return (f'<span class="ars-stack">'
                + (f'<span class="ars-over">{over}</span>' if over else "")
                + f"<span>{_math_kid(el, 0)}</span>"
                + (f'<span class="ars-under">{under}</span>' if under else "")
                + "</span>")
    if tag == "mfrac":
        return (f'<span class="ars-frac">'
                f'<span class="ars-num">{_math_kid(el, 0)}</span>'
                f'<span class="ars-den">{_math_kid(el, 1)}</span></span>')
    if tag == "msqrt":
        return (f'<span class="ars-sqrt"><span>\u221a</span>'
                f'<span class="ars-radicand">{_math_children(el)}</span></span>')
    if tag == "mroot":
        return (f'<span class="ars-sqrt">'
                f'<span class="ars-root-index">{_math_kid(el, 1)}</span>'
                f"<span>\u221a</span>"
                f'<span class="ars-radicand">{_math_kid(el, 0)}</span></span>')
    if tag == "mfenced":
        open_ = _html.escape(el.get("open", "("))
        close = _html.escape(el.get("close", ")"))
        separators = el.get("separators", ",")
        kids = [_mathml_element(c) for c in el]
        body = ""
        for i, kid in enumerate(kids):
            if i:
                sep = separators[min(i - 1, len(separators) - 1)] if separators else ""
                body += _html.escape(sep)
            body += kid
        return f"<span>{open_}</span>{body}<span>{close}</span>"
    if tag == "mtable":
        return f'<span class="ars-mtable">{_math_children(el)}</span>'
    if tag == "mtr":
        return f'<span class="ars-mtr">{_math_children(el)}</span>'
    if tag == "mtd":
        return f'<span class="ars-mtd">{_math_children(el)}</span>'
    if tag == "mphantom":
        return (f'<span style="visibility:hidden">'
                f"{_math_children(el)}</span>")
    if tag in ("math", "mrow", "mstyle", "mpadded", "menclose",
               "semantics", "maction", "merror"):
        # semantics/maction: first child is the presentation form.
        if tag in ("semantics", "maction") and len(el):
            return _mathml_element(list(el)[0])
        return _math_children(el)
    return _math_children(el)


_MATH_RE = re.compile(r"<math\b[^>]*>.*?</math>", re.S | re.I)


def mathml_to_html(html_text):
    """Report HTML -> (HTML with <math> as styled spans, count).

    For the WeasyPrint PDF copy only; the delivered HTML file keeps
    real MathML for browsers. A <math> fragment that does not parse
    as XML is left untouched (flattened by WeasyPrint, as before)
    rather than dropped.
    """
    count = 0

    def replace(match):
        nonlocal count
        fragment = match.group(0)
        try:
            root = ET.fromstring(fragment)
        except Exception:
            return fragment
        count += 1
        block = (root.get("display") or "").lower() == "block"
        cls = "ars-math ars-math-block" if block else "ars-math"
        return f'<span class="{cls}">{_math_children(root)}</span>'

    out = _MATH_RE.sub(replace, html_text)
    if count:
        style = f"<style>{_MATHML_PDF_CSS}</style>"
        if re.search(r"</head>", out, re.I):
            out = re.sub(r"</head>", style + "</head>", out, count=1, flags=re.I)
        else:
            out = style + out
    return out, count


def _report_log(text):
    TUNNEL.mkdir(parents=True, exist_ok=True)
    with open(REPORT_LOG, "a", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")


def _csv_has_rows(path):
    if not path.exists():
        return False
    try:
        lines = [ln for ln in path.read_text(
            encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    except Exception:
        return False
    return len(lines) > 1


def _has_votes(run_dir):
    """answers.csv is written only when someone in the audience actually answers;
    a header-only file also means no votes. Call this only after
    simple-ars-report has had a chance to finish an interrupted run:
    before that, votes may exist only in state.json."""
    return _csv_has_rows(run_dir / "answers.csv")


def _has_finished_questions(run_dir):
    """sessions.csv has at least one finished-question row. On its own
    this does not prove the whole run stopped: a later round's votes
    may still exist only in state.json."""
    return _csv_has_rows(run_dir / "sessions.csv")


def _did_not_stop(run_dir):
    """Mirror simple-ars' finish check: state.json exists and the last
    run lifecycle event is a start, not a stop."""
    if not (run_dir / "state.json").is_file():
        return False
    try:
        lines = (run_dir / "events.jsonl").read_text(
            encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return False
    for line in reversed(lines):
        try:
            event_type = json.loads(line).get("type")
        except Exception:
            continue
        if event_type == "run_stopped":
            return False
        if (event_type and event_type.startswith("run_")
                and event_type != "run_finished_later"):
            return True
    return False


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
    html = run_dir / f"ars_report_{run_dir.name}.html"
    pdf = run_dir / f"ars_report_{run_dir.name}.pdf"
    report_files_before = {path for path in (html, pdf) if path.exists()}
    env = dict(os.environ)
    env.update({"SIMPLE_ARS_AI_BASE_URL": f"http://127.0.0.1:{BRIDGE_PORT}/v1",
                "SIMPLE_ARS_AI_MODEL": "muse", "SIMPLE_ARS_AI_TIMEOUT": "300",
                "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"})
    if (_has_finished_questions(run_dir) and not _has_votes(run_dir)
            and not _did_not_stop(run_dir)):
        # Already stopped cleanly with zero votes: no recovery is needed and
        # generating (then discarding) an AI report would be wasteful.
        reason = ("no votes were recorded in this session, so no report "
                  "PDF was generated (results zip only)")
        _report_log(f"skipped: {reason}")
        return None, None, reason
    report_error = None
    report_output = ""
    # Otherwise run the report tool before judging votes: it finishes
    # a run that did not stop cleanly, materialising answers.csv/
    # sessions.csv from
    # state.json. Judging votes before this would mistake an interrupted
    # voted session for an empty one.
    try:
        proc = subprocess.run([str(ROOT / "venv" / "bin" / "simple-ars-report"),
                               "--ai", "openai", str(run_dir)],
                              cwd=ROOT, env=env, timeout=420,
                              capture_output=True, text=True)
        report_output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
        _report_log(f"simple-ars-report exit={proc.returncode}\n"
                    f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}")
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip()[-500:]
            report_error = (f"simple-ars-report exited {proc.returncode}: {tail} "
                            f"(full output in tunnel/report.log)")
    except Exception as e:
        _report_log(f"simple-ars-report failed to run: {e!r}")
        report_error = f"simple-ars-report failed to run: {e} (see tunnel/report.log)"
    if not _has_votes(run_dir):
        # Exit 2 with "no finished questions" is the tool's normal
        # empty-session outcome after it has tried to finish the run.
        # Finished sessions.csv rows likewise prove there really were
        # no votes. Any other failure may mean recovery did not happen,
        # so surface it as report_error instead of claiming no votes.
        no_finished = "has no finished questions yet" in report_output
        finish_proved = (
            report_error is None
            or "Finished it from state.json" in report_output
            or not _did_not_stop(run_dir))
        if no_finished or (_has_finished_questions(run_dir) and finish_proved):
            # The tool may still have rendered a report for finished
            # zero-vote questions; a no-vote session is zip-only, so
            # remove report files created by this invocation.
            for path in (html, pdf):
                if path not in report_files_before:
                    path.unlink(missing_ok=True)
            reason = ("no votes were recorded in this session, so no report "
                      "PDF was generated (results zip only)")
            _report_log(f"skipped: {reason}")
            return None, None, reason
        return None, report_error or "no report was produced (see tunnel/report.log)", None
    if html.exists():
        # WeasyPrint flattens MathML, so render the PDF from a copy
        # with <math> rewritten as styled spans; the HTML file itself
        # is delivered untouched. Regenerate even if a PDF exists, so
        # a stale/flattened PDF never survives a re-run.
        pdf_html = html
        tmp_html = None
        try:
            transformed, math_count = mathml_to_html(
                html.read_text(encoding="utf-8", errors="replace"))
            if math_count:
                fd, tmp_name = tempfile.mkstemp(
                    prefix=".ars-report-pdf-", suffix=".html", dir=run_dir)
                tmp_html = Path(tmp_name)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(transformed)
                pdf_html = tmp_html
            _report_log(f"mathml->html for PDF: {math_count} formula(s)")
            proc = subprocess.run([str(ROOT / "venv" / "bin" / "python"), "-c",
                                   "from weasyprint import HTML; import sys; "
                                   "HTML(filename=sys.argv[1]).write_pdf(sys.argv[2])",
                                   str(pdf_html), str(pdf)],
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
        finally:
            if tmp_html is not None:
                tmp_html.unlink(missing_ok=True)
    if pdf.exists():
        return str(pdf), None, None
    if html.exists():
        return str(html), report_error, None
    return None, report_error or "no report was produced (see tunnel/report.log)", None


def stop():
    kill_existing()
    export = report = report_error = report_skipped_reason = None
    # Only a run folder created after this session's start request
    # belongs to the class being stopped. Without one (Stop pressed
    # while starting, before the engine created a run folder), send
    # nothing — never resend the previous class's report.
    try:
        _since = json.loads(
            (TUNNEL / "session-started.json").read_text(encoding="utf-8")
        ).get("requested_at") or 0
    except Exception:
        _since = 0
    runs = sorted(
        (p for p in (ROOT / "runs").glob("20*")
         if p.stat().st_ctime >= _since - 5
         and not (p / ".ars-reported").exists()),
        key=lambda p: p.stat().st_mtime)
    if runs:
        latest = runs[-1]
        report, report_error, report_skipped_reason = make_report(latest)
        out = ROOT / "exports" / f"simple-ars-{latest.name}.zip"
        out.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(latest.rglob("*")):
                if f.is_file() and f.name != ".ars-reported":
                    z.write(f, f"{latest.name}/{f.relative_to(latest).as_posix()}")
        export = str(out)
        # Never report the same run folder twice — but leave a failed
        # finish/report unmarked so a later Stop can retry recovery
        # instead of losing the session forever. A delivered HTML
        # report counts as reported even if PDF conversion failed.
        if report_error is None or report:
            (latest / ".ars-reported").write_text(
                json.dumps({"reported_at": time.time()}), encoding="utf-8")
    else:
        # Distinguish a repeat Stop (report already sent) from a class
        # cancelled before it ever started.
        _reported = [p for p in (ROOT / "runs").glob("20*")
                     if p.stat().st_ctime >= _since - 5
                     and (p / ".ars-reported").exists()]
        if _reported:
            report_skipped_reason = ("this class's report was already "
                                     "sent, so nothing was sent again")
        else:
            report_skipped_reason = ("the class was cancelled before it "
                                     "started, so no report was generated")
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
    # One tunnel_session at a time: duplicate starts (hook wake races,
    # permission-card retries) must not each launch a tunnel or trigger
    # another permission card, so a duplicate start exits quietly. A
    # STOP is never dropped: it waits for the lock (a start holds it up
    # to ~240 s), and start() also re-reads request.json and gives up
    # if it now says stop.
    TUNNEL.mkdir(parents=True, exist_ok=True)
    req = json.loads((TUNNEL / "request.json").read_text(encoding="utf-8"))
    _lock = open(TUNNEL / "session.lock", "w")
    if req.get("action") == "stop":
        fcntl.flock(_lock, fcntl.LOCK_EX)  # wait for any start to finish
        # Re-read: a newer start may have superseded this stop.
        req = json.loads((TUNNEL / "request.json").read_text(encoding="utf-8"))
        if req.get("action") != "stop":
            print("stop superseded by a newer start request")
            sys.exit(0)
        sys.exit(stop())
    try:
        fcntl.flock(_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("another tunnel_session is already handling this request")
        sys.exit(0)
    sys.exit(start(req["yaml"], req.get("title", "ARS")))
