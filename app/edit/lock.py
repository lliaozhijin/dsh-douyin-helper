"""剪映同一时间只能做一件事：跨进程的锁（软件自己、DeepSeek Harness 通过 MCP 调用的，都认这一把）。

锁就是数据文件夹里的 jianying.lock：谁拿着（进程号、在做什么、从什么时候）。拿锁的进程已经不在了（崩了、被关了），
锁自动作废。另一个进程想用剪映时等前一件做完（一件做完再做下一件）。
停止信号：jianying.stop 文件——MCP 的“取消”可能来自另一个进程，正在做的那一件看到这个文件就停下。
"""
from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from ..paths import DATA_DIR

LOCK_FILE = DATA_DIR / "jianying.lock"
STOP_FILE = DATA_DIR / "jianying.stop"
PAUSE_FILE = DATA_DIR / "jianying.pause"      # 软件里点了“暂停”：在另一个进程（MCP 服务）里做的那一件也停下等


def pid_alive(pid: int) -> bool:
    """这个进程还在不在。Windows 上不能用 os.kill(pid, 0)（那会真的把它结束掉），用 OpenProcess 查。"""
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.OpenProcess(0x1000, False, int(pid))       # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
                return False
            return code.value == 259                       # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def exe_name(pid: int) -> str:
    """这个进程是哪个程序（文件名，小写）；查不到返回空。Windows 才查得到，别的系统返回空。"""
    if sys.platform != "win32" or pid <= 0:
        return ""
    if pid == os.getpid():
        return Path(sys.executable).name.lower()
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                   ctypes.POINTER(wintypes.DWORD)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(1024)
            if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                return ""
            return Path(buf.value).name.lower()
        finally:
            k32.CloseHandle(h)
    except Exception:  # noqa: BLE001
        return ""


def holder(path: Path = LOCK_FILE) -> dict | None:
    """现在谁拿着锁（锁作废了返回 None，顺手删掉）。
    拿锁的进程不在了算作废；进程号被系统分给了别的程序（拿锁的崩了以后，Windows 会重用进程号）也算作废——
    不然后来的活会一直等一个跟剪映无关的程序，等满 2 小时才报错。"""
    try:
        d = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    pid = int(d.get("pid") or 0)
    alive = pid_alive(pid)
    if alive and d.get("exe"):
        now = exe_name(pid)
        alive = not now or now == str(d["exe"]).lower()
    if not alive:
        try:
            path.unlink()
        except OSError:
            pass
        return None
    return d


def try_acquire(what: str, path: Path = LOCK_FILE) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    holder(path)                                           # 先清掉作废的锁
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "exe": Path(sys.executable).name.lower(), "what": what[:120],
                   "since": time.strftime("%Y-%m-%d %H:%M:%S")}, f, ensure_ascii=False)
    return True


def release(path: Path = LOCK_FILE) -> None:
    d = holder(path)
    if d and int(d.get("pid") or 0) == os.getpid():
        try:
            path.unlink()
        except OSError:
            pass


@contextmanager
def jianying_lock(what: str, stop=lambda: False, waiting=None, timeout: float = 7200.0, path: Path = LOCK_FILE):
    """拿到锁再做；拿不到就等（waiting(谁拿着) 告诉外面在等谁），stop() 为真就不等了。"""
    end = time.time() + timeout
    told = None
    while not try_acquire(what, path):
        if stop():
            raise TimeoutError("取消了")
        if time.time() > end:
            raise TimeoutError("等了太久，剪映一直被别的事占着")
        h = holder(path) or {}
        if callable(waiting) and h.get("what") != told:
            told = h.get("what")
            waiting(h)
        time.sleep(2.0)
    try:
        yield
    finally:
        release(path)


def request_stop() -> None:
    STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    STOP_FILE.write_text(str(time.time()), "utf-8")


def stop_requested(since: float) -> bool:
    try:
        return float(STOP_FILE.read_text("utf-8") or 0) >= since
    except (OSError, ValueError):
        return False


def set_paused(on: bool) -> None:
    try:
        if on:
            PAUSE_FILE.parent.mkdir(parents=True, exist_ok=True)
            PAUSE_FILE.write_text(str(time.time()), "utf-8")
        else:
            PAUSE_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def paused() -> bool:
    return PAUSE_FILE.exists()
