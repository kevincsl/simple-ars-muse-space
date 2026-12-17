"""Open the operating system's own file dialog on this computer and return the chosen path."""
from __future__ import annotations

import base64
import shutil
import subprocess
import sys
from pathlib import Path


class NoDialog(Exception):
    """There is no file dialog on this system (or it could not be started)."""


def default_start(home: Path | None = None) -> Path:
    home = home or Path.home()
    cf = home / ".cloudflared"
    return cf if cf.is_dir() else home


def default_zip_start(home: Path | None = None) -> Path:
    home = home or Path.home()
    dl = home / "Downloads"
    return dl if dl.is_dir() else home


# kind -> (Windows filter, zenity filters, kdialog filter)
_FILTERS = {
    "config": ("Cloudflare config (*.yml;*.yaml)|*.yml;*.yaml|All files (*.*)|*.*",
               ["Cloudflare config | *.yml *.yaml", "All files | *"],
               "*.yml *.yaml|Cloudflare config\n*|All files"),
    "zip": ("Tunnel file (*.zip)|*.zip|All files (*.*)|*.*",
            ["Tunnel file | *.zip", "All files | *"],
            "*.zip|Tunnel file\n*|All files"),
}

# Windows only lets the foreground process bring windows forward; borrow the browser's input queue for a moment.
_PS_FRONT = (
    "try { "
    "$o.Show(); $o.Activate(); "
    "Add-Type -Namespace ArsFront -Name Win -MemberDefinition '"
    '[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow(); '
    '[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr p); '
    '[DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool f); '
    '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h); '
    '[DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h); '
    '[DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();'
    "'; "
    "$fg = [ArsFront.Win]::GetForegroundWindow(); "
    "$a = [ArsFront.Win]::GetWindowThreadProcessId($fg, [IntPtr]::Zero); "
    "$b = [ArsFront.Win]::GetCurrentThreadId(); "
    "[void][ArsFront.Win]::AttachThreadInput($b, $a, $true); "
    "[void][ArsFront.Win]::SetForegroundWindow($o.Handle); "
    "[void][ArsFront.Win]::BringWindowToTop($o.Handle); "
    "[void][ArsFront.Win]::AttachThreadInput($b, $a, $false) "
    "} catch { }; ")


def _applescript_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ps_quote(s: str) -> str:
    for q in ("'", "\u2018", "\u2019", "\u201a", "\u201b"):
        s = s.replace(q, q * 2)
    return "'" + s + "'"


def choose_file(title: str, start_dir: Path | None, kind: str = "config", *, platform: str = sys.platform,
                run=subprocess.run, which=shutil.which) -> str | None:
    """The chosen absolute path, or None when the teacher cancels. Raises NoDialog when no dialog can be shown."""
    win_filter, zen_filters, kde_filter = _FILTERS[kind]
    start = str(start_dir or default_start())
    kw: dict = dict(capture_output=True, text=True, encoding="utf-8", errors="replace")
    if platform == "darwin":
        choose = (f"set f to choose file with prompt {_applescript_quote(title)} "
                  f"default location (POSIX file {_applescript_quote(start)}) with invisibles\n"
                  f"return POSIX path of f")
        script = f"tell application (path to frontmost application as text)\n{choose}\nend tell"
        argv = ["osascript", "-e", script]
    elif platform == "win32":
        script = (
            "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$o = New-Object System.Windows.Forms.Form; $o.TopMost = $true; $o.ShowInTaskbar = $true; "
            "$o.FormBorderStyle = 'None'; $o.Opacity = 0; $o.Size = New-Object System.Drawing.Size(1, 1); "
            "$o.StartPosition = 'CenterScreen'; "
            f"$o.Text = {_ps_quote(title)}; "
            + _PS_FRONT +
            "$d = New-Object System.Windows.Forms.OpenFileDialog; "
            f"$d.Title = {_ps_quote(title)}; $d.InitialDirectory = {_ps_quote(start)}; "
            f"$d.Filter = {_ps_quote(win_filter)}; "
            "if ($d.ShowDialog($o) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.FileName }; "
            "$o.Dispose()")
        # -EncodedCommand (base64 of UTF-16LE) avoids every command-line quoting problem.
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        argv = ["powershell", "-NoProfile", "-STA", "-EncodedCommand", encoded]
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    elif which("zenity"):
        argv = ["zenity", "--file-selection", f"--title={title}", f"--filename={start.rstrip('/')}/",
                *[f"--file-filter={f}" for f in zen_filters]]
    elif which("kdialog"):
        argv = ["kdialog", "--getopenfilename", start, kde_filter]
    else:
        raise NoDialog("no file dialog (zenity or kdialog) found")
    try:
        r = run(argv, **kw)
    except OSError as e:  # includes FileNotFoundError
        raise NoDialog(str(e)) from e
    if r.returncode != 0 and platform == "darwin" and any(c in (r.stderr or "") for c in ("-1743", "-1728", "-1708")):
        # macOS refused browser control (Automation permission): ask again without it; the dialog may open behind.
        try:
            r = run(["osascript", "-e", choose], **kw)
        except OSError as e:
            raise NoDialog(str(e)) from e
    if r.returncode != 0:
        if platform == "darwin":
            if "-128" in (r.stderr or ""):
                return None
            raise NoDialog((r.stderr or "").strip() or "osascript failed")
        if platform == "win32":
            raise NoDialog((r.stderr or "").strip() or "powershell failed")
        if r.returncode == 1:
            return None
        raise NoDialog((r.stderr or "").strip() or "file dialog failed")
    out = (r.stdout or "").lstrip("\ufeff").rstrip("\r\n")
    return out or None
