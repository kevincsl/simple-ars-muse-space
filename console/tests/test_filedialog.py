import base64
import subprocess
from pathlib import Path, PurePosixPath

import pytest

from simple_ars_console.filedialog import NoDialog, choose_file, default_start, default_zip_start


def ps_script(argv):
    assert argv[:4] == ["powershell", "-NoProfile", "-STA", "-EncodedCommand"]
    return base64.b64decode(argv[4]).decode("utf-16-le")


class Runner:
    def __init__(self, returncode=0, stdout="", stderr="", exc=None):
        self.result = (returncode, stdout, stderr)
        self.exc = exc
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        if self.exc:
            raise self.exc
        rc, out, err = self.result
        return subprocess.CompletedProcess(argv, rc, out, err)


def both(_name):
    return f"/usr/bin/{_name}"


def test_mac_command():
    run = Runner(stdout="/Users/me/.cloudflared/config.yml\n")
    got = choose_file("Pick", PurePosixPath("/Users/me/.cloudflared"), platform="darwin", run=run, which=both)
    assert got == "/Users/me/.cloudflared/config.yml"
    argv, kw = run.calls[0]
    assert argv[0] == "osascript"
    script = " ".join(argv)
    for part in ("choose file", "with invisibles", "POSIX path of", "/Users/me/.cloudflared"):
        assert part in script
    assert kw["capture_output"] and kw["text"] and kw["encoding"] == "utf-8" and kw["errors"] == "replace"
    assert "timeout" not in kw


@pytest.mark.parametrize("platform,rc,out,err", [
    ("darwin", 1, "", "execution error: User canceled. (-128)"),
    ("win32", 0, "", ""),
    ("linux", 1, "", ""),
])
def test_cancel_returns_none(platform, rc, out, err):
    assert choose_file("t", Path("/x"), platform=platform, run=Runner(rc, out, err), which=both) is None


def test_mac_other_failure_is_no_dialog():
    with pytest.raises(NoDialog):
        choose_file("t", Path("/x"), platform="darwin", run=Runner(1, "", "some error"), which=both)


def test_missing_program_is_no_dialog():
    with pytest.raises(NoDialog):
        choose_file("t", Path("/x"), platform="darwin", run=Runner(exc=FileNotFoundError()), which=both)
    with pytest.raises(NoDialog):
        choose_file("t", Path("/x"), platform="win32", run=Runner(exc=OSError("x")), which=both)


def test_windows_command():
    run = Runner(stdout="C:\\Users\\me\\config.yml\r\n")
    got = choose_file("Pick", Path("C:/Users/me"), platform="win32", run=run, which=both)
    assert got == "C:\\Users\\me\\config.yml"
    argv, kw = run.calls[0]
    script = ps_script(argv)
    for part in ("OpenFileDialog", "TopMost", "*.yml;*.yaml", "UTF8"):
        assert part in script
    assert "creationflags" in kw


def test_linux_prefers_zenity_then_kdialog():
    run = Runner(stdout="/home/me/c.yml\n")
    assert choose_file("T", Path("/home/me"), platform="linux", run=run, which=both) == "/home/me/c.yml"
    assert run.calls[0][0][0] == "zenity"
    run = Runner(stdout="/home/me/c.yml\n")
    only_kde = lambda n: "/usr/bin/kdialog" if n == "kdialog" else None
    choose_file("T", Path("/home/me"), platform="linux", run=run, which=only_kde)
    assert run.calls[0][0][0] == "kdialog"


def test_linux_without_tools_is_no_dialog():
    with pytest.raises(NoDialog):
        choose_file("T", Path("/x"), platform="linux", run=Runner(), which=lambda n: None)


def test_quotes_are_escaped():
    run = Runner(stdout="/a\n")
    choose_file('Pick "this"', PurePosixPath('/tmp/a"b'), platform="darwin", run=run, which=both)
    script = " ".join(run.calls[0][0])
    assert 'Pick \\"this\\"' in script
    assert '/tmp/a\\"b' in script


def test_path_with_spaces_and_chinese():
    run = Runner(stdout="/Users/me/My Files/隧道.yml\n")
    assert choose_file("t", None, platform="darwin", run=run, which=both) == "/Users/me/My Files/隧道.yml"


def test_default_start(tmp_path):
    assert default_start(tmp_path) == tmp_path
    (tmp_path / ".cloudflared").mkdir()
    assert default_start(tmp_path) == tmp_path / ".cloudflared"


def test_zenity_exact_argv():
    run = Runner(stdout="/h/c.yml\n")
    choose_file("T", PurePosixPath("/h"), platform="linux", run=run, which=both)
    assert run.calls[0][0] == ["zenity", "--file-selection", "--title=T", "--filename=/h/",
                               "--file-filter=Cloudflare config | *.yml *.yaml", "--file-filter=All files | *"]


def test_kdialog_exact_argv():
    run = Runner(stdout="/h/c.yml\n")
    choose_file("T", PurePosixPath("/h"), platform="linux", run=run,
                which=lambda n: "/usr/bin/kdialog" if n == "kdialog" else None)
    assert run.calls[0][0] == ["kdialog", "--getopenfilename", "/h", "*.yml *.yaml|Cloudflare config\n*|All files"]


def test_windows_bom_stripped():
    run = Runner(stdout="\ufeffC:\\Users\\me\\a.yml\r\n")
    assert choose_file("t", Path("C:/"), platform="win32", run=run, which=both) == "C:\\Users\\me\\a.yml"


def test_powershell_typographic_quotes_doubled():
    run = Runner(stdout="")
    choose_file("It\u2019s \u2018x\u2019 it's", Path("C:/"), platform="win32", run=run, which=both)
    assert "'It\u2019\u2019s \u2018\u2018x\u2019\u2019 it''s'" in ps_script(run.calls[0][0])


class SeqRunner:
    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        rc, out, err = self.results.pop(0)
        return subprocess.CompletedProcess(argv, rc, out, err)


@pytest.mark.parametrize("code", ["-1743", "-1728", "-1708"])
def test_mac_automation_refused_retries_without_tell(code):
    run = SeqRunner([(1, "", f"execution error: Not authorized ({code})"), (0, "/a/b.yml\n", "")])
    assert choose_file("t", Path("/x"), platform="darwin", run=run, which=both) == "/a/b.yml"
    assert len(run.calls) == 2
    assert "tell application" in run.calls[0][2] and "choose file" in run.calls[0][2]
    assert "tell application" not in run.calls[1][2] and "choose file" in run.calls[1][2]


def test_mac_automation_refused_then_cancel_is_none():
    run = SeqRunner([(1, "", "(-1743)"), (1, "", "User canceled. (-128)")])
    assert choose_file("t", Path("/x"), platform="darwin", run=run, which=both) is None


def test_mac_automation_refused_then_failure_is_no_dialog():
    run = SeqRunner([(1, "", "(-1743)"), (1, "", "other")])
    with pytest.raises(NoDialog):
        choose_file("t", Path("/x"), platform="darwin", run=run, which=both)
    assert len(run.calls) == 2


def test_powershell_single_low_quotes_doubled():
    run = Runner(stdout="")
    choose_file("a\u201ab\u201bc", Path("C:/"), platform="win32", run=run, which=both)
    assert "'a\u201a\u201ab\u201b\u201bc'" in ps_script(run.calls[0][0])


def test_windows_dialog_is_shown_in_front():
    run = Runner(stdout="C:\\x.yml\r\n")
    choose_file("Pick", Path("C:/Users/me"), platform="win32", run=run, which=both)
    s = ps_script(run.calls[0][0])
    assert "$o.ShowInTaskbar = $true" in s and "ShowInTaskbar = $false" not in s
    assert "$o.Show()" in s and "$o.Activate()" in s and "SetForegroundWindow" in s
    assert s.index("$o.Activate()") < s.index("ShowDialog($o)")
    assert "$o.Text = 'Pick'" in s
    assert s.index("try {") < s.index("$o.Show()")
    assert s.index("} catch") < s.index("ShowDialog($o)")


def test_zip_filters():
    run = Runner(stdout="C:\\t.zip\r\n")
    choose_file("Pick", Path("C:/x"), "zip", platform="win32", run=run, which=both)
    z = ps_script(run.calls[0][0])
    assert "*.zip" in z and "*.yml" not in z
    run = Runner(stdout="/home/me/t.zip\n")
    choose_file("Pick", Path("/home/me"), "zip", platform="linux", run=run, which=lambda n: n == "zenity")
    assert any("*.zip" in a for a in run.calls[0][0])
    run = Runner(stdout="/home/me/t.zip\n")
    choose_file("Pick", Path("/home/me"), "zip", platform="linux", run=run, which=lambda n: n == "kdialog")
    assert "*.zip" in run.calls[0][0][-1]


def test_default_zip_start(tmp_path):
    assert default_zip_start(tmp_path) == tmp_path
    (tmp_path / "Downloads").mkdir()
    assert default_zip_start(tmp_path) == tmp_path / "Downloads"
