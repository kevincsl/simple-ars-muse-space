import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

from simple_ars_console.filedialog import NoDialog, choose_file, default_start, default_zip_start


def win_args(argv):
    """The child Python's arguments: TITLE START FILTER."""
    assert argv[:2] == [sys.executable, "-I"] and argv[2].endswith("windialog.py") and Path(argv[2]).is_file()
    assert "powershell" not in " ".join(argv).lower()
    return argv[3:]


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
    title, start, spec = win_args(argv)
    assert title == "Pick" and start == str(Path("C:/Users/me")) and "*.yml;*.yaml" in spec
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


def test_zip_filters():
    run = Runner(stdout="C:\\t.zip\r\n")
    choose_file("Pick", Path("C:/x"), "zip", platform="win32", run=run, which=both)
    z = win_args(run.calls[0][0])[2]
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


def test_windows_title_with_quotes_and_chinese_is_passed_as_is():
    run = Runner(stdout="C:\\隧道\\t.zip")
    title = "It\u2019s \u2018x\u2019 it's \"隧道\""
    assert choose_file(title, Path("C:/我的 檔案"), "zip", platform="win32", run=run, which=both) == "C:\\隧道\\t.zip"
    assert win_args(run.calls[0][0])[0] == title


def test_windows_dialog_failure_is_no_dialog():
    with pytest.raises(NoDialog, match="0x3002"):
        choose_file("t", Path("C:/"), platform="win32", run=Runner(2, "", "GetOpenFileNameW failed (error 0x3002)"),
                    which=both)


def test_windialog_filter_and_struct():
    import ctypes
    from simple_ars_console import windialog
    assert windialog.win_filter("A (*.zip)|*.zip|All|*.*") == "A (*.zip)\0*.zip\0All\0*.*\0\0"
    if sys.platform == "win32" and ctypes.sizeof(ctypes.c_void_p) == 8:  # DWORD is 4 bytes only on Windows
        assert ctypes.sizeof(windialog.OPENFILENAMEW) == 152  # the size Windows checks in lStructSize


def test_windialog_main(monkeypatch, capsysbinary):
    from simple_ars_console import windialog
    assert windialog.main(["only one"]) == 2
    monkeypatch.setattr(windialog, "choose", lambda *a: "C:\\隧道\\c.yml")
    assert windialog.main(["t", "C:\\", "A|*.yml"]) == 0
    assert capsysbinary.readouterr().out == "C:\\隧道\\c.yml".encode("utf-8")
    monkeypatch.setattr(windialog, "choose", lambda *a: None)
    assert windialog.main(["t", "C:\\", "A|*.yml"]) == 0 and capsysbinary.readouterr().out == b""

    def boom(*a):
        raise OSError("GetOpenFileNameW failed (error 0x3002)")

    monkeypatch.setattr(windialog, "choose", boom)
    assert windialog.main(["t", "C:\\", "A|*.yml"]) == 2


def test_windialog_runs_isolated_as_a_child():
    from simple_ars_console import windialog
    r = subprocess.run([sys.executable, "-I", windialog.__file__], capture_output=True, text=True)
    assert r.returncode == 2 and "usage" in r.stderr


# ---- folder dialog -------------------------------------------------------------------------------------------

def test_choose_folder_mac():
    from simple_ars_console.filedialog import choose_folder
    run = Runner(stdout="/Users/me/Dropbox/題組/\n")
    got = choose_folder("Pick a folder", PurePosixPath("/Users/me"), platform="darwin", run=run, which=both)
    assert got == "/Users/me/Dropbox/題組"  # no trailing slash
    argv, kw = run.calls[0]
    assert argv[0] == "osascript"
    script = " ".join(argv)
    for part in ("choose folder", "Pick a folder", "default location", "/Users/me", "POSIX path of"):
        assert part in script
    assert "choose file" not in script
    assert kw["encoding"] == "utf-8"


def test_choose_folder_mac_automation_refused_retries():
    from simple_ars_console.filedialog import choose_folder
    run = SeqRunner([(1, "", "(-1743)"), (0, "/a/b/\n", "")])
    assert choose_folder("t", Path("/x"), platform="darwin", run=run, which=both) == "/a/b"
    assert "tell application" not in run.calls[1][2] and "choose folder" in run.calls[1][2]


def test_choose_folder_windows():
    from simple_ars_console.filedialog import choose_folder
    run = Runner(stdout="\ufeffC:\\Users\\me\\Dropbox\r\n")
    assert choose_folder("Pick", Path("C:/Users/me"), platform="win32", run=run, which=both) == \
        "C:\\Users\\me\\Dropbox"
    argv, kw = run.calls[0]
    assert win_args(argv) == ["Pick", str(Path("C:/Users/me")), "", "folder"]
    assert "creationflags" in kw


def test_choose_folder_linux():
    from simple_ars_console.filedialog import choose_folder
    run = Runner(stdout="/home/me/sets\n")
    assert choose_folder("T", PurePosixPath("/home/me"), platform="linux", run=run, which=both) == "/home/me/sets"
    assert run.calls[0][0] == ["zenity", "--file-selection", "--directory", "--title=T", "--filename=/home/me/"]
    run = Runner(stdout="/home/me/sets\n")
    choose_folder("T", PurePosixPath("/home/me"), platform="linux", run=run,
                  which=lambda n: "/usr/bin/kdialog" if n == "kdialog" else None)
    assert run.calls[0][0] == ["kdialog", "--getexistingdirectory", "/home/me", "--title", "T"]


@pytest.mark.parametrize("platform,rc,out,err", [
    ("darwin", 1, "", "execution error: User canceled. (-128)"),
    ("win32", 0, "", ""),
    ("linux", 1, "", ""),
])
def test_choose_folder_cancel(platform, rc, out, err):
    from simple_ars_console.filedialog import choose_folder
    assert choose_folder("t", Path("/x"), platform=platform, run=Runner(rc, out, err), which=both) is None


def test_choose_folder_no_dialog():
    from simple_ars_console.filedialog import choose_folder
    with pytest.raises(NoDialog):
        choose_folder("T", Path("/x"), platform="linux", run=Runner(), which=lambda n: None)
    with pytest.raises(NoDialog):
        choose_folder("T", Path("/x"), platform="darwin", run=Runner(exc=FileNotFoundError()), which=both)


def test_windialog_folder_mode(monkeypatch, capsysbinary):
    from simple_ars_console import windialog
    calls = []
    monkeypatch.setattr(windialog, "choose_folder", lambda *a: calls.append(a) or "D:\\雲端\\題組")
    monkeypatch.setattr(windialog, "choose", lambda *a: pytest.fail("file dialog used"))
    assert windialog.main(["Pick", "C:\\", "", "folder"]) == 0
    assert calls == [("Pick", "C:\\")]
    assert capsysbinary.readouterr().out == "D:\\雲端\\題組".encode("utf-8")
    monkeypatch.setattr(windialog, "choose_folder", lambda *a: None)
    assert windialog.main(["Pick", "C:\\", "", "folder"]) == 0 and capsysbinary.readouterr().out == b""
    assert windialog.main(["Pick", "C:\\", "", "other"]) == 2


def test_windialog_folder_struct():
    import ctypes
    from simple_ars_console import windialog
    assert windialog.BIF_FLAGS == 0x41
    if sys.platform == "win32" and ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(windialog.BROWSEINFOW) == 64
