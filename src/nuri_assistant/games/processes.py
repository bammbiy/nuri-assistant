"""Running program names (Windows only).

Reads the system's process list. No process is opened and no window title is read, so there is
nothing here for an anti-cheat to object to.
"""

from __future__ import annotations

import sys

TH32CS_SNAPPROCESS = 0x2
MIN_WINDOW_PX = 200
# Always there and never a game: left out of the list offered when adding one.
_SHELL = frozenset({"explorer.exe", "textinputhost.exe", "applicationframehost.exe", "searchhost.exe",
                    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "systemsettings.exe",
                    "python.exe", "pythonw.exe", "nuriassistant.exe"})


def running_programs() -> dict[int, str] | None:
    """pid -> program file name; None when unknown (not Windows, or the call failed)."""

    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260)]

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    for step in (kernel32.Process32FirstW, kernel32.Process32NextW):
        step.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        step.restype = wintypes.BOOL

    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot is None or snapshot == ctypes.c_void_p(-1).value:
        return None
    found: dict[int, str] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found[entry.th32ProcessID] = entry.szExeFile
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return found or None


def _user32():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    return user32


def _window_pid(user32, hwnd) -> int:
    from ctypes import byref, wintypes

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, byref(pid))
    return pid.value


def front_pid() -> int | None:
    """Process id of the window in front."""

    if sys.platform != "win32":
        return None
    user32 = _user32()
    hwnd = user32.GetForegroundWindow()
    return _window_pid(user32, hwnd) or None if hwnd else None


def window_programs() -> list[str]:
    """Names of the programs that have a window open now, for picking a game to add."""

    programs = running_programs()
    if programs is None:
        return []
    import ctypes
    from ctypes import wintypes

    user32 = _user32()
    pids: set[int] = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _param):
        rect = wintypes.RECT()
        if (user32.IsWindowVisible(hwnd) and user32.GetWindowRect(hwnd, ctypes.byref(rect))
                and min(rect.right - rect.left, rect.bottom - rect.top) >= MIN_WINDOW_PX):
            pids.add(_window_pid(user32, hwnd))
        return True

    user32.EnumWindows(visit, 0)
    names = {programs[pid] for pid in pids if pid in programs}
    return sorted((name for name in names if name.lower() not in _SHELL), key=str.lower)
