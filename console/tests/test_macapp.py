"""console/tools/macapp.py: the Mac app folder, signing checks, notarizing order and the Mac zip.
Nothing here runs codesign, notarytool or stapler: a fake `run` records the commands."""
import importlib.util
import json
import plistlib
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "macapp.py"
spec = importlib.util.spec_from_file_location("console_macapp", TOOL)
assert spec is not None and spec.loader is not None
macapp = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = macapp
spec.loader.exec_module(macapp)

ID_LINE = '  1) 0123456789ABCDEF0123456789ABCDEF01234567 "Developer ID Application: Care Active Corp. (ABCDE12345)"'
OTHER_LINE = '  2) 89ABCDEF0123456789ABCDEF0123456789ABCDEF "Apple Development: someone (XYZ)"'


class FakeRun:
    """Records commands; answers from `replies` (a function of the command) or exit 0."""

    def __init__(self, reply=None):
        self.calls: list[list[str]] = []
        self.reply = reply or (lambda cmd: (0, "", ""))

    def __call__(self, cmd, **kw):
        self.calls.append([str(c) for c in cmd])
        code, out, err = self.reply(cmd)
        return subprocess.CompletedProcess(cmd, code, out, err)


def signing_reply(identities: str, profile_ok: bool = True):
    def reply(cmd):
        if cmd[0] == "security":
            return 0, identities, ""
        if "history" in cmd:
            return (0, "ok", "") if profile_ok else (1, "", "no such profile")
        return 0, "", ""
    return reply


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no exec bits; the Mac app is built on a Mac")
def test_assemble_app_layout(tmp_path):
    files = {"pyproject.toml": (b"[project]\n", 0o644), "console/run.sh": (b"#!/bin/sh\n", 0o755)}
    start = b"#!/bin/bash\nstart\n"
    prog = b"#!/bin/bash\nprog\n"
    files["console/launchers/macos/start.command"] = (start, 0o755)
    files["console/launchers/macos/simple-ars-console"] = (prog, 0o755)
    app = macapp.assemble_app(files, "1.3.0", "42", "1.3.0-ab12cd3", tmp_path)
    assert app == tmp_path / "Simple-ARS Console.app"
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == "ai.careactive.simple-ars-console"
    assert info["CFBundleExecutable"] == "simple-ars-console"
    assert info["CFBundleName"] == "Simple-ARS Console"
    assert info["CFBundlePackageType"] == "APPL"
    assert info["CFBundleShortVersionString"] == "1.3.0" and info["CFBundleVersion"] == "42"
    assert info["CFBundleDevelopmentRegion"] == "en"
    assert info["LSMinimumSystemVersion"] == "12.0"
    assert info["NSHumanReadableCopyright"].startswith("©") and info["NSHumanReadableCopyright"].endswith("Care Active Corp.")
    for rel, data in (("Contents/MacOS/simple-ars-console", prog), ("Contents/Resources/start.command", start)):
        f = app / rel
        assert f.read_bytes() == data and stat.S_IMODE(f.stat().st_mode) == 0o755
    assert (app / "Contents/Resources/app/pyproject.toml").read_bytes() == b"[project]\n"
    assert stat.S_IMODE((app / "Contents/Resources/app/console/run.sh").stat().st_mode) == 0o755
    assert (app / "Contents/Resources/app/console-build").read_text() == "1.3.0-ab12cd3\n"


def test_check_signing_finds_the_one_identity():
    run = FakeRun(signing_reply(ID_LINE + "\n" + OTHER_LINE + "\n"))
    s = macapp.check_signing(run, env={}, platform="darwin")
    assert s == macapp.Signing("Developer ID Application: Care Active Corp. (ABCDE12345)", "careactive-notary")


@pytest.mark.parametrize("listing", ["", ID_LINE + "\n" + ID_LINE.replace("ABCDE12345", "ZZZZZ99999") + "\n"])
def test_check_signing_refuses_zero_or_two(listing):
    with pytest.raises(macapp.MacError, match="SIGN_IDENTITY|Developer ID"):
        macapp.check_signing(FakeRun(signing_reply(listing)), env={}, platform="darwin")


def test_check_signing_uses_env():
    run = FakeRun(signing_reply(""))
    s = macapp.check_signing(run, env={"SIGN_IDENTITY": "My Id", "NOTARY_PROFILE": "prof"}, platform="darwin")
    assert s == macapp.Signing("My Id", "prof")
    assert any(c[:3] == ["xcrun", "notarytool", "history"] and "prof" in c for c in run.calls)


def test_check_signing_refuses_off_macos():
    with pytest.raises(macapp.MacError, match="macOS"):
        macapp.check_signing(FakeRun(), env={}, platform="linux")


def test_check_signing_reports_a_broken_profile():
    with pytest.raises(macapp.MacError, match="careactive-notary"):
        macapp.check_signing(FakeRun(signing_reply(ID_LINE + "\n", profile_ok=False)), env={}, platform="darwin")


def _app(tmp_path):
    app = tmp_path / "Simple-ARS Console.app"
    app.mkdir()
    return app


def test_sign_and_notarize_order(tmp_path, capsys):
    def reply(cmd):
        if "submit" in cmd:
            return 0, json.dumps({"message": "Processing complete", "id": "abc", "status": "Accepted"}), ""
        return 0, "", ""
    run = FakeRun(reply)
    macapp.sign_and_notarize(_app(tmp_path), macapp.Signing("ID", "careactive-notary"), run)
    cmds = run.calls
    kinds = []
    for c in cmds:
        if c[0] == "codesign":
            kinds.append("verify" if "--verify" in c else "sign")
        elif c[0] == "ditto":
            kinds.append("ditto")
        elif c[:2] == ["xcrun", "notarytool"]:
            kinds.append("submit")
        elif c[:2] == ["xcrun", "stapler"]:
            kinds.append("staple")
        elif c[0] == "spctl":
            kinds.append("spctl")
    assert kinds == ["sign", "verify", "ditto", "submit", "staple", "spctl"]
    sign = cmds[0]
    assert sign[:2] == ["codesign", "--force"] and "--timestamp" in sign and "runtime" in sign and "ID" in sign
    submit = cmds[3]
    assert "--keychain-profile" in submit and "careactive-notary" in submit
    assert "--wait" in submit and "--output-format" in submit and "json" in submit
    assert "Notarizing" in capsys.readouterr().out


def test_notarize_invalid_fails_with_log_command(tmp_path):
    def reply(cmd):
        if "submit" in cmd:
            return 0, json.dumps({"id": "abc", "status": "Invalid"}), ""
        return 0, "", ""
    run = FakeRun(reply)
    with pytest.raises(macapp.MacError) as e:
        macapp.sign_and_notarize(_app(tmp_path), macapp.Signing("ID", "careactive-notary"), run)
    assert "abc" in str(e.value) and "notarytool log abc" in str(e.value)
    assert not any("stapler" in c for c in run.calls)


@pytest.mark.skipif(sys.platform != "darwin", reason="needs ditto")
def test_make_mac_zip_layout(tmp_path):
    app = tmp_path / "in" / "Simple-ARS Console.app"
    prog = app / "Contents/MacOS/simple-ars-console"
    prog.parent.mkdir(parents=True)
    prog.write_text("#!/bin/bash\n")
    prog.chmod(0o755)
    pages = [("Quick start.html", b"<p>en</p>"), ("快速入門.html", "<p>中</p>".encode())]
    out = macapp.make_mac_zip(app, pages, "9.9.9", tmp_path / "out")
    assert out == tmp_path / "out" / "simple-ars-console-9.9.9-mac.zip"
    with zipfile.ZipFile(out) as z:
        # ditto writes UTF-8 names without the zip's UTF-8 flag; Python then reads them as cp437
        names = [n.encode("cp437").decode("utf-8") if not info.flag_bits & 0x800 else n
                 for n, info in ((i.filename, i) for i in z.infolist())]
        top = "simple-ars-console/"  # no version: Archive Utility names the unzipped folder after it
        assert all(n.startswith(top) for n in names)
        assert {n[len(top):].split("/")[0] for n in names if n != top} == {
            "Simple-ARS Console.app", "Quick start.html", "快速入門.html"}
        info = z.getinfo(top + "Simple-ARS Console.app/Contents/MacOS/simple-ars-console")
        assert (info.external_attr >> 16) & stat.S_IXUSR


def test_notarize_without_a_submission_shows_the_tools_message(tmp_path):
    def reply(cmd):
        if "submit" in cmd:
            return 1, "", "Error: HTTP status code: 401"
        return 0, "", ""
    run = FakeRun(reply)
    with pytest.raises(macapp.MacError) as e:
        macapp.sign_and_notarize(_app(tmp_path), macapp.Signing("ID", "careactive-notary"), run)
    assert "401" in str(e.value) and "log ?" not in str(e.value)
    assert not any("stapler" in c for c in run.calls)


def test_assemble_app_names_a_missing_launcher(tmp_path):
    with pytest.raises(macapp.MacError, match="start.command"):
        macapp.assemble_app({"a": (b"x", 0o644)}, "1.0.0", "1", "1.0.0-abc", tmp_path)


def test_build_mac_wires_the_steps(tmp_path):
    repo = tmp_path / "repo"
    (repo / "console/launchers/macos").mkdir(parents=True)
    (repo / "console/launchers/macos/start.command").write_text("#!/bin/bash\n")
    (repo / "console/launchers/macos/simple-ars-console").write_text("#!/bin/bash\n")
    (repo / "pyproject.toml").write_text("x\n")
    def sh(*a):
        return subprocess.run(a, cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    sh("git", "init", "-q", "-b", "main")
    sh("git", "config", "user.email", "t@example.org")
    sh("git", "config", "user.name", "T")
    sh("git", "config", "commit.gpgsign", "false")
    sh("git", "add", ".")
    sh("git", "commit", "-q", "-m", "one")
    (repo / "more.txt").write_text("y\n")
    sh("git", "add", ".")
    sh("git", "commit", "-q", "-m", "two")
    seen = {}

    def reply(cmd):
        if cmd[0] == "ditto" and "-c" not in cmd and "build" not in seen:  # copy of the app into the zip folder
            app = Path(cmd[1])
            seen["build"] = (app / "Contents/Resources/app/console-build").read_text()
            seen["plist"] = plistlib.loads((app / "Contents/Info.plist").read_bytes())
        if "submit" in cmd:
            return 0, json.dumps({"id": "abc", "status": "Accepted"}), ""
        return 0, "", ""
    run = FakeRun(reply)
    zip_path = macapp.build_mac("HEAD", "1.3.0", tmp_path / "out", repo, macapp.Signing("ID", "p"), [], run)
    short = sh("git", "rev-parse", "--short=7", "HEAD")
    assert seen["build"] == f"1.3.0-{short}\n"
    assert seen["plist"]["CFBundleVersion"] == "2"
    assert zip_path == tmp_path / "out" / "simple-ars-console-1.3.0-mac.zip"
    assert [c[0] for c in run.calls if c[0] in ("codesign", "spctl")] == ["codesign", "codesign", "spctl"]
