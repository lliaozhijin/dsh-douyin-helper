"""桌宠跟着你正在用的窗口走：看前台窗口是什么样子，决定她该待在哪。

- 你在用的窗口是普通大小（没最大化、没全屏）→ 她站到这个窗口的顶上（标题栏上沿），在上面走来走去、做动作；
- 最大化、全屏、最小化了、点了桌面、窗口贴着屏幕顶（上面站不下她）、窗口太小 → 她回“家”（你放她的地方，默认任务栏上）；
- 任务栏、开始菜单、切换窗口的界面、右键菜单、她自己 → 不算换了窗口（她待着不动）。

只用 ctypes 调系统接口。info() 的结果是普通的字典，host.py 里的逻辑可以直接测试。
"""
from __future__ import annotations

import ctypes
import sys

IS_WINDOWS = sys.platform == "win32"

# 不算“换了窗口”的（任务栏、开始菜单、Alt+Tab、右键菜单、托盘、提示框……）
PASS_CLASSES = frozenset({
    "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland",
    "#32768", "TaskListThumbnailWnd", "MultitaskingViewFrame", "TaskSwitcherWnd", "ForegroundStaging",
    "XamlExplorerHostIslandWindow", "Windows.UI.Core.CoreWindow", "Shell_InputSwitchTopLevelWindow",
    "tooltips_class32", "SysShadow", "Shell_Flyout", "NativeHWNDHost", "Xaml_WindowedPopupClass",
})
DESKTOP_CLASSES = frozenset({"Progman", "WorkerW"})       # 点了桌面：回家
OWN_PREFIX = "aiWannaTikTokPet"                            # 她自己的窗口（window.py 的 CLASS）

if IS_WINDOWS:  # pragma: no cover - 只在 Windows 上执行
    from ctypes import wintypes

    _u = ctypes.WinDLL("user32", use_last_error=True)
    try:
        _dwm = ctypes.WinDLL("dwmapi")
    except OSError:
        _dwm = None

    class _MI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    _u.GetForegroundWindow.restype = wintypes.HWND
    _u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _u.IsWindowVisible.argtypes = [wintypes.HWND]
    _u.IsIconic.argtypes = [wintypes.HWND]
    _u.IsZoomed.argtypes = [wintypes.HWND]
    _u.IsWindow.argtypes = [wintypes.HWND]
    _u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _u.MonitorFromWindow.restype = wintypes.HANDLE
    _u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MI)]
    if _dwm is not None:
        _dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def set_thread_dpi_aware() -> None:
    """桌宠线程按“每个显示器各自缩放”来：拿到的窗口位置、鼠标位置都是真实像素，和别的窗口对得上。"""
    if not IS_WINDOWS:
        return
    try:
        fn = ctypes.windll.user32.SetThreadDpiAwarenessContext
        fn.argtypes = [ctypes.c_void_p]
        fn.restype = ctypes.c_void_p
        fn(ctypes.c_void_p(-4))          # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    except Exception:  # noqa: BLE001 —— 老系统没有这个函数：照旧
        pass


def _class(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _u.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _rect(hwnd) -> tuple[int, int, int, int] | None:
    r = wintypes.RECT()
    if not _u.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    win = (r.left, r.top, r.right, r.bottom)
    if _dwm is None:
        return win
    # 看得见的边框（Win10/11 的窗口四周有一圈看不见的拖动边，GetWindowRect 把它也算进去了）
    e = wintypes.RECT()
    if _dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(e), ctypes.sizeof(e)) != 0:   # DWMWA_EXTENDED_FRAME_BOUNDS
        return win
    vis = (e.left, e.top, e.right, e.bottom)
    # 两边差得太多：进程的缩放方式和窗口不一样（坐标不是同一套），还是用 GetWindowRect
    if max(abs(a - b) for a, b in zip(vis, win)) > 24:
        return win
    return vis


def _cloaked(hwnd) -> bool:
    if _dwm is None:
        return False
    v = ctypes.c_int(0)
    if _dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(v), ctypes.sizeof(v)) != 0:   # DWMWA_CLOAKED
        return False
    return bool(v.value)


def _monitor(hwnd) -> tuple[tuple, tuple] | None:
    mon = _u.MonitorFromWindow(hwnd, 2)
    mi = _MI()
    mi.cbSize = ctypes.sizeof(_MI)
    if not mon or not _u.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return None
    m, w = mi.rcMonitor, mi.rcWork
    return (m.left, m.top, m.right, m.bottom), (w.left, w.top, w.right, w.bottom)


def foreground() -> dict | None:
    """前台窗口的样子（不判断该去哪，见 decide）：
    {"hwnd", "cls", "rect", "monitor", "work", "max", "min", "visible", "cloaked"}；没有前台窗口返回 None。"""
    if not IS_WINDOWS:
        return None
    try:
        h = _u.GetForegroundWindow()
        if not h:
            return None
        mon = _monitor(h) or ((0, 0, 1920, 1080), (0, 0, 1920, 1040))
        return {"hwnd": int(h), "cls": _class(h), "rect": _rect(h), "monitor": mon[0], "work": mon[1],
                "max": bool(_u.IsZoomed(h)), "min": bool(_u.IsIconic(h)), "visible": bool(_u.IsWindowVisible(h)),
                "cloaked": _cloaked(h)}
    except Exception:  # noqa: BLE001
        return None


def window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """某个窗口现在的位置（看得见的边框）；窗口没了、最小化了返回 None。"""
    if not IS_WINDOWS or not hwnd:
        return None
    try:
        h = wintypes.HWND(hwnd)
        if not _u.IsWindow(h) or _u.IsIconic(h) or not _u.IsWindowVisible(h):
            return None
        return _rect(h)
    except Exception:  # noqa: BLE001
        return None


def decide(fg: dict | None, room: float, min_w: float, own: set | frozenset = frozenset()) -> dict | None:
    """她该去哪：None = 不算换了窗口（待着别动）；{"kind": "home"} = 回家；
    {"kind": "win", "hwnd", "rect", "work"} = 站到这个窗口顶上。
    room：窗口上沿上面至少要留多高才站得下她（屏幕像素）；min_w：窗口至少多宽。"""
    if not fg or not fg.get("hwnd"):
        return None
    cls = str(fg.get("cls") or "")
    if fg["hwnd"] in own or cls.startswith(OWN_PREFIX) or cls in PASS_CLASSES:
        return None
    if cls in DESKTOP_CLASSES:
        return {"kind": "home"}
    if not fg.get("visible") or fg.get("cloaked"):
        return None
    rect = fg.get("rect")
    if fg.get("min") or fg.get("max") or not rect:
        return {"kind": "home"}
    l, t, r, b = rect
    ml, mt, mr, mb = fg.get("monitor") or (0, 0, 1920, 1080)
    if l <= ml and t <= mt and r >= mr and b >= mb:          # 全屏（看视频、玩游戏、放幻灯片）
        return {"kind": "home"}
    if r - l < min_w or b - t < 80:
        return {"kind": "home"}
    if t - room < mt:                                        # 窗口贴着屏幕顶：上面站不下她
        return {"kind": "home"}
    if r < ml + 40 or l > mr - 40 or t > mb - 40:            # 几乎整个在屏幕外面
        return {"kind": "home"}
    return {"kind": "win", "hwnd": fg["hwnd"], "rect": tuple(rect), "work": tuple(fg.get("work") or (ml, mt, mr, mb))}
