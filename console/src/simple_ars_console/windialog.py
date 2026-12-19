"""The Windows file and folder dialogs, run as their own short Python process by filedialog.choose_file and
filedialog.choose_folder:

    python -I windialog.py TITLE START_DIR FILTER
    python -I windialog.py TITLE START_DIR "" folder

FILTER is "Name|pattern|Name|pattern"; the folder dialog has none. It prints the chosen path (UTF-8) and exits 0; prints nothing and exits 0
when the teacher cancels; exits 2 with a message on stderr when the dialog cannot be shown.

It calls GetOpenFileNameW through ctypes, so no PowerShell has to start (that took about 20 s on some Windows
computers). The dialog is owned by a 1×1 invisible window that has a taskbar button with the dialog's title and is
brought in front of the browser first, borrowing the browser's input queue for a moment: Windows lets only the
foreground process bring a window forward.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes as w

MAX_PATH_CHARS = 32768

OFN_NOCHANGEDIR = 0x00000008
OFN_PATHMUSTEXIST = 0x00000800
OFN_FILEMUSTEXIST = 0x00001000
OFN_EXPLORER = 0x00080000
OFN_DONTADDTORECENT = 0x02000000
OFN_FORCESHOWHIDDEN = 0x10000000
FLAGS = (OFN_EXPLORER | OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR | OFN_DONTADDTORECENT
         | OFN_FORCESHOWHIDDEN)

WS_POPUP = 0x80000000
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
LWA_ALPHA = 0x2
SW_SHOW = 5
SM_CXSCREEN, SM_CYSCREEN = 0, 1

BIF_RETURNONLYFSDIRS = 0x00000001
BIF_NEWDIALOGSTYLE = 0x00000040
BIF_FLAGS = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE
BFFM_INITIALIZED = 1
BFFM_SETSELECTIONW = 0x0400 + 103
FOLDER_PATH_CHARS = 1024  # SHGetPathFromIDListW writes at most MAX_PATH (260) characters


class OPENFILENAMEW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", w.DWORD), ("hwndOwner", w.HWND), ("hInstance", w.HINSTANCE),
        ("lpstrFilter", w.LPCWSTR), ("lpstrCustomFilter", w.LPWSTR), ("nMaxCustFilter", w.DWORD),
        ("nFilterIndex", w.DWORD), ("lpstrFile", w.LPWSTR), ("nMaxFile", w.DWORD),
        ("lpstrFileTitle", w.LPWSTR), ("nMaxFileTitle", w.DWORD), ("lpstrInitialDir", w.LPCWSTR),
        ("lpstrTitle", w.LPCWSTR), ("Flags", w.DWORD), ("nFileOffset", w.WORD), ("nFileExtension", w.WORD),
        ("lpstrDefExt", w.LPCWSTR), ("lCustData", w.LPARAM), ("lpfnHook", ctypes.c_void_p),
        ("lpTemplateName", w.LPCWSTR), ("pvReserved", ctypes.c_void_p), ("dwReserved", w.DWORD),
        ("FlagsEx", w.DWORD),
    ]


class BROWSEINFOW(ctypes.Structure):
    _fields_ = [
        ("hwndOwner", w.HWND), ("pidlRoot", ctypes.c_void_p), ("pszDisplayName", w.LPWSTR),
        ("lpszTitle", w.LPCWSTR), ("ulFlags", w.UINT), ("lpfn", ctypes.c_void_p), ("lParam", w.LPARAM),
        ("iImage", ctypes.c_int),
    ]


def win_filter(spec: str) -> str:
    """"Name|pattern|Name|pattern" as GetOpenFileNameW wants it: NUL-separated, ending in two NULs."""
    return "\0".join(spec.split("|")) + "\0\0"


def _owner(user32, title: str):
    """An invisible top-level window with a taskbar button, brought to the front; None if that fails."""
    for name, res, args in (
            ("CreateWindowExW", w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                         ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]),
            ("GetForegroundWindow", w.HWND, []),
            ("GetWindowThreadProcessId", w.DWORD, [w.HWND, ctypes.c_void_p]),
            ("AttachThreadInput", w.BOOL, [w.DWORD, w.DWORD, w.BOOL]),
            ("SetForegroundWindow", w.BOOL, [w.HWND]),
            ("BringWindowToTop", w.BOOL, [w.HWND]),
            ("SetLayeredWindowAttributes", w.BOOL, [w.HWND, w.DWORD, w.BYTE, w.DWORD]),
            ("ShowWindow", w.BOOL, [w.HWND, ctypes.c_int]),
            ("GetSystemMetrics", ctypes.c_int, [ctypes.c_int])):
        fn = getattr(user32, name)
        fn.restype, fn.argtypes = res, args
    x = user32.GetSystemMetrics(SM_CXSCREEN) // 2
    y = user32.GetSystemMetrics(SM_CYSCREEN) // 2
    hwnd = user32.CreateWindowExW(WS_EX_APPWINDOW | WS_EX_LAYERED | WS_EX_TOPMOST, "STATIC", title, WS_POPUP,
                                  x, y, 1, 1, None, None, None, None)
    if not hwnd:
        return None
    user32.SetLayeredWindowAttributes(hwnd, 0, 0, LWA_ALPHA)
    user32.ShowWindow(hwnd, SW_SHOW)
    kernel32 = ctypes.windll.kernel32
    fg = user32.GetForegroundWindow()
    theirs = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    mine = kernel32.GetCurrentThreadId()
    attached = bool(theirs) and theirs != mine and user32.AttachThreadInput(mine, theirs, True)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    if attached:
        user32.AttachThreadInput(mine, theirs, False)
    return hwnd


def _prepare(user32, title: str):
    """Sharp text on scaled screens, and the owner window in front (None if that fails)."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        try:
            user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass
    try:
        return _owner(user32, title)
    except OSError:
        return None  # the dialog still opens, perhaps behind the browser


def choose(title: str, start: str, spec: str) -> str | None:
    """The chosen path, or None on Cancel. Raises OSError when the dialog fails."""
    user32 = ctypes.windll.user32
    comdlg32 = ctypes.windll.comdlg32
    owner = _prepare(user32, title)
    buf = ctypes.create_unicode_buffer(MAX_PATH_CHARS)
    filt = ctypes.create_unicode_buffer(win_filter(spec))
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = owner
    ofn.lpstrFilter = ctypes.cast(filt, w.LPCWSTR)
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(buf, w.LPWSTR)
    ofn.nMaxFile = MAX_PATH_CHARS
    ofn.lpstrInitialDir = start
    ofn.lpstrTitle = title
    ofn.Flags = FLAGS
    comdlg32.GetOpenFileNameW.restype = w.BOOL
    comdlg32.GetOpenFileNameW.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
    comdlg32.CommDlgExtendedError.restype = w.DWORD
    try:
        if comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
            return buf.value
        code = comdlg32.CommDlgExtendedError()
        if code:
            raise OSError(f"GetOpenFileNameW failed (error 0x{code:04x})")
        return None
    finally:
        if owner:
            user32.DestroyWindow.argtypes = [w.HWND]
            user32.DestroyWindow(owner)


def choose_folder(title: str, start: str) -> str | None:
    """The chosen folder, or None on Cancel. Raises OSError when the dialog fails."""
    user32 = ctypes.windll.user32
    shell32 = ctypes.windll.shell32
    ole32 = ctypes.windll.ole32
    owner = _prepare(user32, title)
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, w.HWND, w.UINT, w.LPARAM, w.LPARAM)
    user32.SendMessageW.restype = w.LPARAM
    user32.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    start_buf = ctypes.create_unicode_buffer(start)

    def on_event(hwnd, msg, lparam, data):
        if msg == BFFM_INITIALIZED and start:  # open at the current folder
            user32.SendMessageW(hwnd, BFFM_SETSELECTIONW, 1, ctypes.addressof(start_buf))
        return 0

    callback = callback_type(on_event)  # kept alive until the dialog closes
    name = ctypes.create_unicode_buffer(FOLDER_PATH_CHARS)
    info = BROWSEINFOW()
    info.hwndOwner = owner
    info.pszDisplayName = ctypes.cast(name, w.LPWSTR)
    info.lpszTitle = title
    info.ulFlags = BIF_FLAGS
    info.lpfn = ctypes.cast(callback, ctypes.c_void_p)
    shell32.SHBrowseForFolderW.restype = ctypes.c_void_p
    shell32.SHBrowseForFolderW.argtypes = [ctypes.POINTER(BROWSEINFOW)]
    shell32.SHGetPathFromIDListW.restype = w.BOOL
    shell32.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, w.LPWSTR]
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoInitialize.restype = ctypes.c_long
    ole32.CoInitialize.argtypes = [ctypes.c_void_p]
    com = ole32.CoInitialize(None) >= 0  # the new dialog style needs COM (apartment-threaded)
    try:
        pidl = shell32.SHBrowseForFolderW(ctypes.byref(info))
        if not pidl:
            return None
        try:
            buf = ctypes.create_unicode_buffer(FOLDER_PATH_CHARS)
            if not shell32.SHGetPathFromIDListW(pidl, buf):
                raise OSError("the chosen item is not a folder on this computer")
            return buf.value
        finally:
            ole32.CoTaskMemFree(pidl)
    finally:
        if com:
            ole32.CoUninitialize()
        if owner:
            user32.DestroyWindow.argtypes = [w.HWND]
            user32.DestroyWindow(owner)


USAGE = "usage: windialog.py TITLE START_DIR FILTER | windialog.py TITLE START_DIR \"\" folder"


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[3] == "folder":
        pick = lambda: choose_folder(argv[0], argv[1])
    elif len(argv) == 3:
        pick = lambda: choose(*argv)
    else:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        path = pick()
    except OSError as e:
        print(str(e), file=sys.stderr)
        return 2
    if path:
        sys.stdout.buffer.write(path.encode("utf-8"))
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
