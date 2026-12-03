"""Small Win32 boundary for identifying and placing task-owned windows."""

import ctypes as ct
from ctypes import wintypes as w
import os
from pathlib import Path
import shutil
import time
import winreg


user = ct.WinDLL("user32", use_last_error=True)
kernel = ct.WinDLL("kernel32", use_last_error=True)
shell = ct.WinDLL("shlwapi")
WINDOW_CALLBACK = ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


class MonitorInfo(ct.Structure):
    _fields_ = [
        ("size", w.DWORD), ("monitor", w.RECT), ("work", w.RECT), ("flags", w.DWORD),
    ]


user.EnumWindows.argtypes = [WINDOW_CALLBACK, w.LPARAM]
user.IsWindowVisible.argtypes = [w.HWND]
user.GetWindowThreadProcessId.argtypes = [w.HWND, ct.POINTER(w.DWORD)]
user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ct.c_int]
user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ct.c_int]
user.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
user.MonitorFromWindow.restype = w.HANDLE
user.GetMonitorInfoW.argtypes = [w.HANDLE, ct.POINTER(MonitorInfo)]
user.SetThreadDpiAwarenessContext.argtypes = [w.HANDLE]
user.SetThreadDpiAwarenessContext.restype = w.HANDLE
user.GetWindowRect.argtypes = [w.HWND, ct.POINTER(w.RECT)]
user.IsIconic.argtypes = [w.HWND]
user.IsZoomed.argtypes = [w.HWND]
user.ShowWindowAsync.argtypes = [w.HWND, ct.c_int]
user.SetWindowPos.argtypes = [w.HWND, w.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, w.UINT]
kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel.OpenProcess.restype = w.HANDLE
kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ct.POINTER(w.DWORD)]
kernel.CloseHandle.argtypes = [w.HANDLE]
shell.AssocQueryStringW.argtypes = [
    w.DWORD, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.LPWSTR, ct.POINTER(w.DWORD),
]


def chrome_executable():
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as key:
                path = Path(winreg.QueryValueEx(key, "")[0].strip('"'))
            if path.name.lower() == "chrome.exe" and path.is_file():
                return path
        except OSError:
            pass
    suffix = "Google/Chrome/Application/chrome.exe"
    for variable in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(variable):
            path = Path(os.environ[variable]) / suffix
            if path.is_file():
                return path
    return None


def browser_executable(preference="system"):
    if preference == "chrome":
        chosen = chrome_executable()
        if chosen:
            return chosen
    # Query the current user's HTTPS choice before the machine protocol association.
    protocol, flags = "https", 0x1000  # ASSOCF_IS_PROTOCOL
    try:
        choice = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, choice) as key:
            protocol = winreg.QueryValueEx(key, "ProgId")[0]
            flags = 0
    except OSError:
        pass
    buffer = ct.create_unicode_buffer(4096)
    n = w.DWORD(len(buffer))
    result = shell.AssocQueryStringW(flags, 2, protocol, "open", buffer, ct.byref(n))
    if result == 0 and buffer.value:
        path = Path(buffer.value)
        if path.is_file() and path.name.lower() in {"msedge.exe", "chrome.exe", "brave.exe"}:
            return path
    return None


def code_executable():
    launcher = shutil.which("code.cmd")
    candidates = []
    if launcher:
        candidates.append(Path(launcher).parent.parent / "Code.exe")
    for variable, suffix in (
        ("LOCALAPPDATA", "Programs/Microsoft VS Code/Code.exe"),
        ("ProgramFiles", "Microsoft VS Code/Code.exe"),
        ("ProgramFiles(x86)", "Microsoft VS Code/Code.exe"),
    ):
        if os.environ.get(variable):
            candidates.append(Path(os.environ[variable]) / suffix)
    return next((path for path in candidates if path.is_file()), None)


def handles():
    found = set()

    @WINDOW_CALLBACK
    def visit(hwnd, _):
        found.add(hwnd)
        return True

    if not user.EnumWindows(visit, 0):
        raise ct.WinError(ct.get_last_error())
    return found


def window_pid(hwnd):
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    return pid.value


def process_path(pid):
    process = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return None
    try:
        buffer = ct.create_unicode_buffer(4096)
        n = w.DWORD(len(buffer))
        if kernel.QueryFullProcessImageNameW(process, 0, buffer, ct.byref(n)):
            return os.path.normcase(os.path.realpath(buffer.value))
    finally:
        kernel.CloseHandle(process)
    return None


def matches(hwnd, marker, executable, editor):
    if not user.IsWindowVisible(hwnd):
        return None
    class_name = ct.create_unicode_buffer(128)
    if not user.GetClassNameW(hwnd, class_name, len(class_name)) or class_name.value != "Chrome_WidgetWin_1":
        return None
    title = ct.create_unicode_buffer(1024)
    if not user.GetWindowTextW(hwnd, title, len(title)):
        return None
    if editor:
        # The exact [ID] is assigned by OneClick's generated workspace settings.
        if f"[{marker}]" not in title.value:
            return None
    elif title.value != marker and not title.value.startswith(marker + " - "):
        return None
    pid = window_pid(hwnd)
    if process_path(pid) == os.path.normcase(os.path.realpath(executable)):
        return pid
    return None


def candidates(baseline, marker, executable, editor):
    found = []
    for hwnd in handles() - baseline:
        pid = matches(hwnd, marker, executable, editor)
        if pid:
            found.append((hwnd, pid))
    return found


def work_area(hwnd):
    # Use physical coordinates even when Qt is working in logical pixels.
    previous = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))  # PER_MONITOR_AWARE_V2
    try:
        monitor = user.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        info = MonitorInfo(ct.sizeof(MonitorInfo))
        if monitor and user.GetMonitorInfoW(monitor, ct.byref(info)):
            r = info.work
            return r.left, r.top, r.right, r.bottom
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)
    return None


def split_area(area):
    left, top, right, bottom = area
    width, height = right - left, bottom - top
    first = round(width * 0.6)
    return (left, top, first, height), (left + first, top, width - first, height)


def geometry(hwnd):
    rectangle = w.RECT()
    if user.GetWindowRect(hwnd, ct.byref(rectangle)):
        return (rectangle.left, rectangle.top, rectangle.right - rectangle.left,
                rectangle.bottom - rectangle.top)
    return None


def place(hwnd, position, still_owned, cancelled):
    previous = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))
    try:
        if cancelled.is_set() or not still_owned() or user.IsIconic(hwnd):
            return False
        if user.IsZoomed(hwnd):
            user.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
            until = time.monotonic() + 0.7
            while user.IsZoomed(hwnd) and time.monotonic() < until:
                if cancelled.wait(0.05):
                    return False
        if cancelled.is_set() or not still_owned() or user.IsZoomed(hwnd) or user.IsIconic(hwnd):
            return False
        # Keep the existing activation and z-order. Update the target window asynchronously.
        flags = 0x0010 | 0x0004 | 0x0200 | 0x4000
        if not user.SetWindowPos(hwnd, None, *position, flags):
            return False
        until = time.monotonic() + 0.75
        while time.monotonic() < until and not cancelled.is_set():
            actual = geometry(hwnd)
            if actual and all(abs(a - b) <= 3 for a, b in zip(actual, position)):
                return True
            cancelled.wait(0.05)
        return False
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)

# Windows discards this property when the verified window is destroyed.
user.SetPropW.argtypes = [w.HWND, w.LPCWSTR, w.HANDLE]
user.GetPropW.argtypes = [w.HWND, w.LPCWSTR]
user.GetPropW.restype = w.HANDLE
user.RemovePropW.argtypes = [w.HWND, w.LPCWSTR]
user.RemovePropW.restype = w.HANDLE
PROPERTY = "OneClick.TaskOwner.v2"


def claim(hwnd, token):
    return bool(user.SetPropW(hwnd, PROPERTY, token))


def owned(hwnd, pid, token):
    return (user.GetPropW(hwnd, PROPERTY) == token and window_pid(hwnd) == pid
            and bool(user.IsWindowVisible(hwnd)))


def forget(hwnd, pid, token):
    if owned(hwnd, pid, token):
        user.RemovePropW(hwnd, PROPERTY)


def normalized_window(hwnd, area):
    previous = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))
    try:
        if user.IsIconic(hwnd) or user.IsZoomed(hwnd):
            return None
        current = geometry(hwnd)
        if not current or not area:
            return None
        x, y, width, height = current
        left, top, right, bottom = area
        w_, h_ = right - left, bottom - top
        if not w_ or not h_ or x < left - 8 or y < top - 8 or x + width > right + 8 or y + height > bottom + 8:
            return None
        x, y = max(0, x - left), max(0, y - top)
        return [round(r, 5) for r in (x / w_, y / h_, min(width, w_ - x) / w_, min(height, h_ - y) / h_)]
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)


def position_from_fraction(area, fraction):
    left, top, right, bottom = area
    width, height = right - left, bottom - top
    x, y, w_, h_ = fraction
    return left + round(x * width), top + round(y * height), round(w_ * width), round(h_ * height)


def visible_scene_windows(our_pid, reference=None):
    monitor = user.MonitorFromWindow(reference, 2) if reference else None
    items = []
    for hwnd in handles():
        if not user.IsWindowVisible(hwnd) or window_pid(hwnd) == our_pid:
            continue
        if monitor and user.MonitorFromWindow(hwnd, 0) != monitor:
            continue
        title = ct.create_unicode_buffer(512)
        if user.GetWindowTextW(hwnd, title, len(title)) and title.value != "Program Manager":
            items.append((hwnd, window_pid(hwnd), title.value))
    return sorted(items, key=lambda item: item[2].casefold())[:80]

user.GetForegroundWindow.restype = w.HWND
user.SetForegroundWindow.argtypes = [w.HWND]


def activate_owned(hwnd, pid, token):
    if not owned(hwnd, pid, token):
        return False
    if user.IsIconic(hwnd):
        user.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
        until = time.monotonic() + .35
        while user.IsIconic(hwnd) and time.monotonic() < until:
            time.sleep(.025)
    if not owned(hwnd, pid, token) or user.IsIconic(hwnd):
        return False
    user.SetForegroundWindow(hwnd)
    return user.GetForegroundWindow() == hwnd


def fullscreen_on_monitor(reference):
    foreground = user.GetForegroundWindow()
    if not foreground or foreground == reference or user.IsIconic(foreground) or user.IsZoomed(foreground):
        return False
    class_name = ct.create_unicode_buffer(100)
    user.GetClassNameW(foreground, class_name, len(class_name))
    if class_name.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
        return False
    previous = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))
    try:
        monitor = user.MonitorFromWindow(reference, 2)
        if monitor != user.MonitorFromWindow(foreground, 0):
            return False
        info = MonitorInfo(ct.sizeof(MonitorInfo))
        rect = geometry(foreground)
        if not rect or not monitor or not user.GetMonitorInfoW(monitor, ct.byref(info)):
            return False
        area = info.monitor
        expected = (area.left, area.top, area.right - area.left, area.bottom - area.top)
        return all(abs(x - y) <= 4 for x, y in zip(rect, expected))
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)

# Frame bounds exclude the invisible resize border. The DWM values and the
# physical rectangle used with SetWindowPos share the same coordinate space.
dwm = ct.WinDLL("dwmapi")
dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ct.c_void_p, w.DWORD]
user.GetShellWindow.restype = w.HWND
user.FindWindowExW.argtypes = [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR]
user.FindWindowExW.restype = w.HWND
MONITOR_CALLBACK = ct.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, ct.POINTER(w.RECT), w.LPARAM)
user.EnumDisplayMonitors.argtypes = [w.HDC, ct.POINTER(w.RECT), MONITOR_CALLBACK, w.LPARAM]


class MonitorInfoEx(ct.Structure):
    _fields_ = MonitorInfo._fields_ + [("device", w.WCHAR * 32)]


# Both structs share their first members and carry their size in the first field.
user.GetMonitorInfoW.argtypes = [w.HANDLE, ct.c_void_p]


def displays():
    found = []
    previous = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))
    try:
        @MONITOR_CALLBACK
        def visit(monitor, _dc, _rect, _param):
            info = MonitorInfoEx()
            info.size = ct.sizeof(info)
            if user.GetMonitorInfoW(monitor, ct.byref(info)):
                bounds = info.work
                found.append((info.device, bool(info.flags & 1),
                              (bounds.left, bounds.top, bounds.right, bounds.bottom)))
            return True
        user.EnumDisplayMonitors(None, None, visit, 0)
        return sorted(found, key=lambda item: (not item[1], item[0]))
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)


def area_for_display(device):
    return next((area for name, primary, area in displays()
                 if (device == "primary" and primary) or name == device), None)


def frame(hwnd):
    rect = w.RECT()
    if not dwm.DwmGetWindowAttribute(hwnd, 9, ct.byref(rect), ct.sizeof(rect)):
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width > 0 and height > 0:
            return (rect.left, rect.top, width, height)
    return geometry(hwnd)


def read_frame(proof):
    if not proof or not owned(*proof):
        return None
    hwnd = proof[0]
    cloaked = w.DWORD()
    dwm.DwmGetWindowAttribute(hwnd, 14, ct.byref(cloaked), ct.sizeof(cloaked))
    if cloaked.value or user.IsIconic(hwnd):
        return None
    previous = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))
    try:
        return frame(hwnd)
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)


def move_frame(proof, target, cancelled):
    if not proof or not owned(*proof) or cancelled.is_set():
        return False
    hwnd = proof[0]
    previous = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))
    try:
        if user.IsIconic(hwnd) or user.IsZoomed(hwnd):
            user.ShowWindowAsync(hwnd, 9)
            deadline = time.monotonic() + .55
            while time.monotonic() < deadline and (user.IsIconic(hwnd) or user.IsZoomed(hwnd)):
                if cancelled.wait(.04):
                    return False
        if cancelled.is_set() or not owned(*proof) or user.IsIconic(hwnd) or user.IsZoomed(hwnd):
            return False
        visible, raw = frame(hwnd), geometry(hwnd)
        if visible is None or raw is None:
            return False
        requested = tuple(value + outer - inner for value, outer, inner in zip(target, raw, visible))
        if not owned(*proof):
            return False
        # HWND_TOP raises this proven normal window without taking keyboard focus.
        return bool(user.SetWindowPos(hwnd, None, *requested, 0x0010 | 0x0200 | 0x4000))
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)


def desktop_surface(hwnd=None):
    hwnd = hwnd or user.GetForegroundWindow()
    shell_window = user.GetShellWindow()
    if not hwnd or not shell_window or window_pid(hwnd) != window_pid(shell_window):
        return False
    if hwnd == shell_window:
        return True
    cls = ct.create_unicode_buffer(64)
    user.GetClassNameW(hwnd, cls, len(cls))
    return cls.value in ("Progman", "WorkerW") and bool(user.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None))

user.WindowFromPoint.argtypes = [w.POINT]
user.WindowFromPoint.restype = w.HWND
user.GetAncestor.argtypes = [w.HWND, w.UINT]
user.GetAncestor.restype = w.HWND


def exposed_frame(proof, rectangle):
    if not rectangle or not proof or not owned(*proof):
        return False
    x, y, width, height = rectangle
    previous = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))
    try:
        hits = 0
        for relative_x, relative_y in ((.5, .5), (.25, .30), (.75, .30), (.25, .70), (.75, .70)):
            hit = user.WindowFromPoint(w.POINT(x + int(width * relative_x), y + int(height * relative_y)))
            if hit and (hit == proof[0] or user.GetAncestor(hit, 2) == proof[0]):
                hits += 1
        return hits >= 3
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)
