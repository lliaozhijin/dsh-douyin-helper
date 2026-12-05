"""在跑软件的这台电脑上操作别的程序的界面（只用来操作剪映）：找窗口、截图、认屏幕上的字、点鼠标、按键盘。

只在 Windows 上能用。几条规矩：
- 只操作剪映的窗口；每一步之前看一眼你是不是在用电脑（有不是她做的键盘鼠标动作、鼠标被挪开了），在用就停下来等，
  等你 10 秒没碰键盘鼠标再接着做，直到做完（不跟你抢，也不会因为你碰了一下就不做了）；
- 认字用本机的文字识别（RapidOCR，不上传截图）；截图只存在软件 data\\debug\\jianying 里，方便出问题时校准；
- 不输入密码、不点付款、不碰别的窗口。
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import time

log = logging.getLogger(__name__)

_WIN = sys.platform == "win32"
MOVE_TOLERANCE = 60          # 鼠标离她上次放的位置超过这么多像素：当成你在用电脑
RESUME_IDLE_S = 3        # 你点了“继续”：手离开键盘鼠标这么久她就接着做（之后照常：你一用电脑她就停）
OWN_GAP_MS = 1500        # 她刚接着做、不到这么久就又“有人按键盘”：多半是她自己的动作没记上
OWN_LOOP = 3             # 连着这么多次都是这样：不再当成你在用电脑（鼠标被挪开照样停）
IDLE_S = 10                  # 你停下这么多秒没碰键盘鼠标，她就接着做
PAUSE_MAX_S = 6 * 3600       # 一直有人在用电脑、等了这么久都没空：这次先不做了（中间随时可以点“取消”）


class DesktopError(RuntimeError):
    pass


class UserMoved(DesktopError):
    """等了很久你都一直在用电脑：这次先不做了。"""


class Resumed(DesktopError):
    """你刚才在用电脑，她停下来等你；现在你不动了，她接着做。
    收到这个的地方要重新看一眼屏幕（你可能点过别的地方、把剪映挪到了后面），再把这一步重做一遍。"""


def available() -> bool:
    # AIW_NO_DESKTOP：跑测试时设上，测试绝不去动你电脑上真的剪映、鼠标和键盘
    return _WIN and not os.environ.get("AIW_NO_DESKTOP")


if _WIN:  # pragma: no cover - 只在 Windows 上执行
    import ctypes
    from ctypes import wintypes

    _u32 = ctypes.WinDLL("user32", use_last_error=True)
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)       # GetTickCount 在 kernel32 里，不在 user32
    _k32.GetTickCount.restype = wintypes.DWORD
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _dwm = None
    try:
        _dwm = ctypes.WinDLL("dwmapi")
    except OSError:
        _dwm = None

    ULONG_PTR = ctypes.c_size_t

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    _u32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    _u32.SendInput.restype = wintypes.UINT
    _ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "esc": 0x1B, "enter": 0x0D, "backspace": 0x08, "tab": 0x09,
      "delete": 0x2E, "space": 0x20, "home": 0x24, "end": 0x23, "down": 0x28, "up": 0x26, "f5": 0x74}
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK[_c] = ord(_c.upper())


def _need_win() -> None:
    if not _WIN:
        raise DesktopError("只有在 Windows 上才能自动操作剪映")


def dpi_aware_thread() -> None:
    """让这个线程按真实像素算坐标（截图、窗口位置、鼠标位置三者对得上）。只影响当前线程，不影响软件别的地方。"""
    if not _WIN:
        return
    try:  # pragma: no cover
        _u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))      # PER_MONITOR_AWARE_V2
    except Exception:  # noqa: BLE001
        try:
            _u32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


# ---------- 窗口 ----------
def windows() -> list[tuple[int, str]]:
    """所有看得见的顶层窗口：[(句柄, 标题)]。"""
    _need_win()
    out: list[tuple[int, str]] = []

    def cb(hwnd, _lp):  # pragma: no cover
        if _u32.IsWindowVisible(hwnd):
            n = _u32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                _u32.GetWindowTextW(hwnd, buf, n + 1)
                out.append((int(hwnd), buf.value))
        return True

    _u32.EnumWindows(_ENUM(cb), 0)
    return out


def window_exe(hwnd: int) -> str:
    """这个窗口是哪个程序的（“JianyingPro.exe”），读不到返回空。"""
    _need_win()
    try:  # pragma: no cover
        pid = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        h = _k32.OpenProcess(0x1000, False, pid.value)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(1024)
            if not _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                return ""
            return os.path.basename(buf.value)
        finally:
            _k32.CloseHandle(h)
    except Exception:  # noqa: BLE001
        return ""


def app_windows(image: str, min_w: int = 500, min_h: int = 350) -> list[tuple[int, str, int]]:
    """某个程序（“JianyingPro.exe”）看得见的大窗口：[(句柄, 标题, 面积)]，大的在前。
    剪映打开草稿后，剪辑页面是另一个窗口（标题是草稿名，不带“剪映”），首页那个窗口藏起来了——
    2026-11-22 她一直盯着藏起来的首页窗口那块地方找“导出”，找了一分半钟。"""
    if os.environ.get("AIW_NO_DESKTOP"):
        return []                      # 跑测试时绝不去碰你电脑上真的剪映窗口
    _need_win()
    out: list[tuple[int, str, int]] = []

    def cb(hwnd, _lp):  # pragma: no cover
        if _u32.IsWindowVisible(hwnd) and not _u32.IsIconic(hwnd):
            r = wintypes.RECT()
            _u32.GetWindowRect(hwnd, ctypes.byref(r))
            w, h = r.right - r.left, r.bottom - r.top
            if w >= min_w and h >= min_h and window_exe(int(hwnd)).lower() == image.lower():
                n = _u32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(n + 1)
                _u32.GetWindowTextW(hwnd, buf, n + 1)
                out.append((int(hwnd), buf.value, w * h))
        return True

    _u32.EnumWindows(_ENUM(cb), 0)
    return sorted(out, key=lambda x: -x[2])


def is_visible(hwnd: int) -> bool:
    return bool(_WIN and hwnd and _u32.IsWindow(hwnd) and _u32.IsWindowVisible(hwnd))


def find_window(parts: tuple[str, ...], exclude: tuple[str, ...] = ()) -> int:
    """标题里带 parts 里任何一个词的窗口（不算标题里带 exclude 的）。没有返回 0。"""
    for hwnd, title in windows():
        if any(p in title for p in parts) and not any(x in title for x in exclude):
            return hwnd
    return 0


def is_window(hwnd: int) -> bool:
    return bool(_WIN and hwnd and _u32.IsWindow(hwnd))


def rect(hwnd: int) -> tuple[int, int, int, int]:
    """窗口在屏幕上的位置（左, 上, 右, 下），按真实像素。"""
    _need_win()
    r = wintypes.RECT()
    if _dwm is not None:  # pragma: no cover
        try:
            if _dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(r), ctypes.sizeof(r)) == 0:
                return r.left, r.top, r.right, r.bottom
        except Exception:  # noqa: BLE001
            pass
    _u32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def activate(hwnd: int) -> None:
    _need_win()
    if _u32.IsIconic(hwnd):
        _u32.ShowWindow(hwnd, 9)               # SW_RESTORE
    try:  # pragma: no cover —— Windows 不让后台程序随便抢前台：先按一下 Alt 再切
        _u32.keybd_event(VK["alt"], 0, 0, 0)
        _u32.keybd_event(VK["alt"], 0, 2, 0)
    except Exception:  # noqa: BLE001
        pass
    _u32.SetForegroundWindow(hwnd)
    _u32.BringWindowToTop(hwnd)
    time.sleep(0.4)


def maximize(hwnd: int) -> None:
    _need_win()
    _u32.ShowWindow(hwnd, 3)                   # SW_MAXIMIZE
    time.sleep(0.8)


def close(hwnd: int) -> None:
    """像点右上角的 × 一样请窗口关掉（程序自己会保存）。"""
    _need_win()
    _u32.PostMessageW(hwnd, 0x0010, 0, 0)      # WM_CLOSE


def process_running(image: str) -> bool:
    if not _WIN:
        return False
    try:  # pragma: no cover
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}", "/NH"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                             timeout=10, creationflags=0x08000000).stdout
    except Exception:  # noqa: BLE001
        return False
    return image.lower() in (out or "").lower()


# ---------- 截图、认字 ----------
def grab(box: tuple[int, int, int, int]):
    """截屏幕上 box 这块（左, 上, 右, 下）。"""
    _need_win()
    from PIL import ImageGrab
    return ImageGrab.grab(bbox=box, all_screens=True)


_ocr_engine = None


def _engine():
    global _ocr_engine
    if _ocr_engine is not None:
        return _ocr_engine
    try:
        from rapidocr_onnxruntime import RapidOCR
        _ocr_engine = ("v1", RapidOCR())
    except ImportError:
        try:
            from rapidocr import RapidOCR
            _ocr_engine = ("v2", RapidOCR())
        except ImportError as e:
            raise DesktopError("没装文字识别组件 rapidocr_onnxruntime（重新运行 build.bat 安装）：认不出剪映界面上的字") from e
    return _ocr_engine


def ocr(img) -> list[dict]:
    """认出图上的字：[{text, box: (左, 上, 右, 下), score}]（坐标是这张图里的像素）。"""
    import numpy as np
    kind, eng = _engine()
    arr = np.array(img.convert("RGB"))[:, :, ::-1]          # RapidOCR 要 BGR
    out = []
    if kind == "v1":
        res, _ = eng(arr)
        for box, text, score in res or []:
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            out.append({"text": str(text), "box": (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))),
                        "score": float(score)})
    else:
        res = eng(arr)
        boxes, txts, scores = getattr(res, "boxes", None), getattr(res, "txts", None), getattr(res, "scores", None)
        for box, text, score in zip(boxes if boxes is not None else [], txts or [], scores or []):
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            out.append({"text": str(text), "box": (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))),
                        "score": float(score)})
    return out


def _sq(t: str) -> str:
    return re.sub(r"\s+", "", t or "")


def find_text(items: list[dict], targets, region=None, exact: bool = False, size=None) -> dict | None:
    """在认出来的字里找 targets 里的某个词。region：(左, 上, 右, 下) 占整张图的比例（0～1），只在这块里找；
    size：整张图的 (宽, 高)，有 region 时要给。优先：一模一样 > 包含这个词的里面最短的 > 最靠上的。"""
    targets = [_sq(t) for t in ([targets] if isinstance(targets, str) else targets) if _sq(t)]
    best, rank = None, None
    for it in items:
        t = _sq(it.get("text"))
        if not t:
            continue
        if region and size:
            cx, cy = (it["box"][0] + it["box"][2]) / 2, (it["box"][1] + it["box"][3]) / 2
            if not (region[0] * size[0] <= cx <= region[2] * size[0] and region[1] * size[1] <= cy <= region[3] * size[1]):
                continue
        for i, want in enumerate(targets):
            if t == want:
                r = (0, i, len(t), it["box"][1])
            elif not exact and want in t:
                r = (1, i, len(t), it["box"][1])
            elif not exact and len(want) >= 6 and len(t) >= 4 and t in want:
                r = (2, i, -len(t), it["box"][1])          # 长的一句话被识别成了几段：认得出开头那段也算
            else:
                continue
            if rank is None or r < rank:
                best, rank = it, r
    return best


def find_in_row(items: list[dict], want: str, tabs, region=None, size=None, img=None) -> dict | None:
    """一排挨得很近的标签（“字幕 文本 动画 朗读 数字人”）常被认成一整串“字幕文本动画朗读数字人”，
    一模一样地找就找不到（12-05 剪映实测）。在这种整串里找 want，按它在串里的位置切出那一小块来点。
    row_words：这一排里别的标签，整串里除了 want 只能是这些字（免得把“文本朗读”按钮这种认成标签）。"""
    want = _sq(want)
    allowed = [_sq(w) for w in tabs if _sq(w)]
    for it in items:
        t = _sq(it.get("text"))
        if want not in t or t == want:
            continue
        rest, others = t, 0
        for w in sorted(set(allowed + [want]), key=len, reverse=True):
            if w != want:
                others += rest.count(w)
            rest = rest.replace(w, "")
        if re.sub(r"[^\w]", "", rest) or others < 2:   # 还剩别的字 / 只是“文本朗读”这种按钮：不是这一排标签
            continue
        if region and size:
            cx, cy = (it["box"][0] + it["box"][2]) / 2, (it["box"][1] + it["box"][3]) / 2
            if not (region[0] * size[0] <= cx <= region[2] * size[0] and region[1] * size[1] <= cy <= region[3] * size[1]):
                continue
        hit = locate_in_row(img, it, want, allowed + [want])
        if hit is not None:
            return hit
    return None


def row_words(text: str, words) -> list[str]:
    """把认成一整串的标签切回一个个词（按已知的词从长到短匹配；图标之类的符号不算）。"""
    t = re.sub(r"[^\w]", "", _sq(text))
    known = sorted({_sq(w) for w in words if _sq(w)}, key=len, reverse=True)
    out, i = [], 0
    while i < len(t):
        w = next((k for k in known if t.startswith(k, i)), None)
        if w is None:
            if out and out[-1] not in known:
                out[-1] += t[i]
            else:
                out.append(t[i])
            i += 1
        else:
            out.append(w)
            i += len(w)
    return out


def ink_groups(img, box) -> list[tuple[int, int]]:
    """一行字里一块块的字（按列看哪里有比背景亮 / 暗得多的像素，隔得远的分成不同块）：[(左, 右)]，整张图的坐标。"""
    x1, y1, x2, y2 = box
    part = img.crop((x1, y1, x2, y2)).convert("L")
    w, h = part.size
    if w < 4 or h < 4:
        return []
    px = part.load()
    vals = sorted(px[x, y] for x in range(w) for y in range(h))
    bg = vals[len(vals) // 2]
    ink = [any(abs(px[x, y] - bg) > 60 for y in range(h)) for x in range(w)]
    gap_min = max(6, int(h * 0.6))                   # 字和字之间的缝很窄，标签和标签之间宽
    groups, start, last = [], None, None
    for x, on in enumerate(ink):
        if on:
            if start is None:
                start = x
            elif x - last > gap_min:
                groups.append((start, last))
                start = x
            last = x
    if start is not None:
        groups.append((start, last))
    return [(x1 + a, x1 + b + 1) for a, b in groups]


def locate_in_row(img, item: dict, want: str, words) -> dict | None:
    """整串标签里 want 那一块的位置：先按像素里一块块的字对上词（准），对不上再按字数比例估。"""
    want = _sq(want)
    seq = row_words(item.get("text"), words)
    if want not in seq:
        return None
    k = seq.index(want)
    x1, y1, x2, y2 = item["box"]
    pad = max(2, (y2 - y1) // 4)
    if img is not None:
        try:
            groups = ink_groups(img, (max(0, x1 - pad), y1, x2 + pad, y2))
        except Exception:  # noqa: BLE001
            groups = []
        if len(groups) >= len(seq) and len(groups) <= len(seq) + 2:   # 多出来的是后面的小图标
            a, b = groups[k]
            return {"text": want, "box": (a, y1, b, y2), "score": item.get("score", 0)}
    total = sum(len(w) for w in seq) + 2 * (len(seq) - 1)             # 估：词和词之间大约隔两个字宽
    cw = (x2 - x1) / max(1, total)
    a = x1 + cw * (sum(len(w) for w in seq[:k]) + 2 * k)
    return {"text": want, "box": (int(a), y1, int(a + cw * len(want)), y2), "score": item.get("score", 0)}


def center(it: dict, offset: tuple[int, int] = (0, 0)) -> tuple[int, int]:
    b = it["box"]
    return (b[0] + b[2]) // 2 + offset[0], (b[1] + b[3]) // 2 + offset[1]


# ---------- 你是不是在用电脑 ----------
class Watch:
    """看你是不是在用电脑：她每做完一个动作记一下时间和鼠标位置；之后系统里有新的键盘 / 鼠标动作（不是她做的），
    或者鼠标被挪开了，就是你在用。你在用的时候她停下来等，等你 idle_s 秒没碰键盘鼠标，再接着做——抛 Resumed，
    让调用的地方重新看一眼屏幕、重做这一步。中途可以被打断任意多次，一直等不到空（超过 max_s）才放弃。
    时间都是毫秒（Windows 的系统时钟），这几个函数都可以换成假的，方便测试。"""

    def __init__(self, now_ms, last_input_ms, cursor, sleep, stop=lambda: False, on_pause=None, on_resume=None,
                 idle_s: float = IDLE_S, max_s: float = PAUSE_MAX_S, hold=None, on_hold=None, on_unhold=None):
        self.now_ms, self.last_input_ms, self.cursor, self.sleep = now_ms, last_input_ms, cursor, sleep
        self.stop, self.on_pause, self.on_resume = stop, on_pause, on_resume
        # hold：你在软件里点了“暂停”。暂停时她一动不动（你多久不碰电脑都不接着做），点“继续”才接着做
        self.hold = hold or (lambda: False)
        self.on_hold, self.on_unhold = on_hold, on_unhold
        self.idle_s, self.max_s = idle_s, max_s
        self.mine = now_ms()          # 她最后一个动作做完的时刻：在这之后的键盘鼠标动作都不是她的
        self.pos = None               # 她最后放鼠标的位置
        self.waited = 0.0             # 一共等了你多久（秒）
        self.pauses = 0
        self.quick = 0                # 连着几次：刚接着做就又“有人按键盘”

    @staticmethod
    def _after(a: int, b: int) -> int:
        """a 比 b 晚多少毫秒（系统时钟 49 天绕一圈，按 32 位算）；a 更早返回负数。"""
        d = (int(a) - int(b)) & 0xFFFFFFFF
        return d if d < 0x80000000 else d - 0x100000000

    def mark(self) -> None:
        """她刚做完一个动作。"""
        self.mine = self.now_ms()
        try:
            self.pos = self.cursor()
        except Exception:  # noqa: BLE001
            self.pos = None

    def _last(self):
        try:
            return self.last_input_ms()
        except Exception:  # noqa: BLE001
            return None

    def user_active(self) -> bool:
        return bool(self.why_active())

    def why_active(self) -> str:
        """你在用电脑的证据（空 = 没在用）：“input:毫秒”（她上一个动作之后这么久有键盘 / 鼠标输入）或“moved”。"""
        if self.pos is not None:
            try:
                x, y = self.cursor()
            except Exception:  # noqa: BLE001
                x, y = self.pos
            if abs(x - self.pos[0]) > MOVE_TOLERANCE or abs(y - self.pos[1]) > MOVE_TOLERANCE:
                return "moved"                    # 鼠标被挪开了
        li = self._last()
        if li is not None:
            gap = self._after(li, self.mine)
            if gap > 300:
                return f"input:{gap}"             # 她做完上一个动作以后，有人按了键盘 / 动了鼠标
        return ""

    def idle_for(self) -> float:
        """你多久没碰键盘鼠标了（秒）。"""
        li = self._last()
        if li is None:                        # 读不到系统的“最后一次输入时间”：只能看鼠标有没有再动
            p = self.pos
            self.mark()
            return self.idle_s if p is not None and p == self.pos else 0.0
        return max(0.0, self._after(self.now_ms(), li) / 1000.0)

    def _wait(self, idle_s: float | None = None) -> None:
        need = self.idle_s if idle_s is None else idle_s
        while True:
            if self.stop():
                raise DesktopError("取消了")
            if self.hold():
                self.sleep(1.0)                   # 你点了暂停：一直等你点“继续”（不算在“等你停下”的时间里）
                continue
            if self.idle_for() >= need:
                break
            if self.waited >= self.max_s:
                raise UserMoved(f"等了 {int(self.max_s // 3600)} 个小时你都一直在用电脑，这次先不做了：等你不用电脑的时候再让她做一次")
            self.sleep(1.0)
            self.waited += 1.0
        self.mark()

    def _held(self) -> None:
        """你点了“暂停”：一动不动，等你点“继续”；点了以后等你手离开键盘鼠标几秒再接着做。"""
        if self.on_hold:
            self.on_hold()
        log.info("你点了暂停：她不动电脑，等你点继续")
        while self.hold():
            if self.stop():
                raise DesktopError("取消了")
            self.sleep(1.0)
        if self.stop():
            raise DesktopError("取消了")
        if self.on_unhold:
            self.on_unhold()
        log.info("你点了继续：她接着做")
        self._wait(RESUME_IDLE_S)
        self.quick = 0

    def wait_idle(self) -> None:
        """开始之前：你正在用电脑的话，先等你停下（不抛 Resumed，还没开始做，不用重做什么）。"""
        if self.stop():
            raise DesktopError("取消了")
        if self.hold():
            self._held()
            return
        if self.idle_for() >= self.idle_s:
            self.mark()
            return
        if self.on_pause:
            self.on_pause()
        self._wait()

    def check(self) -> None:
        """做下一个动作之前看一眼：你在用电脑就停下来等，等你不动了抛 Resumed（她重新看屏幕、重做这一步）。"""
        if self.stop():
            raise DesktopError("取消了")
        if self.hold():
            self._held()
            raise Resumed("你点了继续，她接着做")
        why = self.why_active()
        if not why:
            self.quick = 0
            return
        if why.startswith("input:") and int(why[6:]) <= OWN_GAP_MS:
            self.quick += 1
            if self.quick >= OWN_LOOP:
                # 连着几次都是刚接着做就“有人按键盘”、鼠标也没动：是她自己的动作没记上，不是你，别再转圈了
                log.warning("连着 %d 次刚接着做就又检测到键盘 / 鼠标输入（%s 毫秒），鼠标没动：当成她自己的动作，接着做",
                            self.quick, why[6:])
                self.quick = 0
                self.mark()
                return
        else:
            self.quick = 0
        self.pauses += 1
        log.info("她停下等你（第 %d 次）：%s", self.pauses,
                 "鼠标被挪开了" if why == "moved" else f"她上一个动作之后 {why[6:]} 毫秒有键盘 / 鼠标输入")
        if self.on_pause:
            self.on_pause()
        self._wait()
        if self.on_resume:
            self.on_resume()
        raise Resumed("你不动了，她接着做")


def _tick() -> int:
    """系统开机以来的毫秒数（和 GetLastInputInfo 用的是同一个钟）。"""
    return int(_k32.GetTickCount()) & 0xFFFFFFFF


def _last_input() -> int | None:
    """系统记着的“最后一次有人按键盘 / 动鼠标”的时刻（毫秒）。"""
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    li = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not _u32.GetLastInputInfo(ctypes.byref(li)):
        return None
    return int(li.dwTime) & 0xFFFFFFFF


# ---------- 鼠标、键盘 ----------
class Hands:
    """她的“手”：点鼠标、按键盘。每一步之前看一眼你是不是在用电脑（键盘、鼠标都算）——在用，她就停下来等你，
    等你 10 秒没碰键盘鼠标再接着做，直到做完（不跟你抢电脑，也不会因为你碰了一下就不做了）。"""

    def __init__(self, stop=lambda: False, on_pause=None, on_resume=None, hold=None, on_hold=None, on_unhold=None):
        self.stop = stop
        self.watch = Watch(_tick, _last_input, self._pos, time.sleep, stop, on_pause, on_resume,
                           hold=hold, on_hold=on_hold, on_unhold=on_unhold)

    def _pos(self) -> tuple[int, int]:
        pt = wintypes.POINT()
        _u32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    def check(self) -> None:
        self.watch.check()

    def click(self, x: int, y: int, double: bool = False, right: bool = False) -> None:
        _need_win()
        self.check()
        _u32.SetCursorPos(int(x), int(y))
        time.sleep(0.12)
        down, up = (0x0008, 0x0010) if right else (0x0002, 0x0004)
        for _ in range(2 if double else 1):
            _u32.mouse_event(down, 0, 0, 0, 0)
            time.sleep(0.05)
            _u32.mouse_event(up, 0, 0, 0, 0)
            time.sleep(0.08)
        self.watch.mark()
        time.sleep(0.35)

    def scroll(self, x: int, y: int, notches: int) -> None:
        _need_win()
        self.check()
        _u32.SetCursorPos(int(x), int(y))
        time.sleep(0.1)
        _u32.mouse_event(0x0800, 0, 0, int(notches) * 120, 0)     # 正数往上滚，负数往下滚
        self.watch.mark()
        time.sleep(0.5)

    def keys(self, *names: str) -> None:
        """一起按下几个键再松开（比如 keys("ctrl", "a")）。"""
        _need_win()
        self.check()
        codes = [VK[n] for n in names]
        for c in codes:
            _u32.keybd_event(c, 0, 0, 0)
            time.sleep(0.03)
        for c in reversed(codes):
            _u32.keybd_event(c, 0, 2, 0)
            time.sleep(0.03)
        self.watch.mark()
        time.sleep(0.3)

    def type(self, text: str) -> None:
        """打字（中文也行：直接送字符，不经过输入法）。"""
        _need_win()
        self.check()
        for ch in text:
            if ord(ch) > 0xFFFF:           # 表情符号这类送不了，跳过
                continue
            for flags in (0x0004, 0x0004 | 0x0002):    # KEYEVENTF_UNICODE，按下 / 松开
                inp = _INPUT(type=1, u=_INPUTUNION(ki=_KEYBDINPUT(0, ord(ch), flags, 0, 0)))
                _u32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
            time.sleep(0.03)
            self.watch.mark()
        time.sleep(0.3)
