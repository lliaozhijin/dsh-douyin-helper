"""程序入口。"""
from __future__ import annotations

import logging
import socket
import sys
from logging.handlers import RotatingFileHandler

from . import APP_NAME
from .llm import dshkey  # 最先读走 DeepSeek Harness 交过来的 API Key，之后开的浏览器等子进程不会带上它（见 dshkey.py）
from .paths import DATA_DIR, LOG_DIR, WEB_DIR, ensure_dirs

_SINGLE_INSTANCE_PORT = 49281


def _setup_logging(name: str = "app.log") -> None:
    """只在出错的时候记日志：警告和报错才写进 logs\\app.log（文件等第一次出错才建）；平常做了什么不记。"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    fh = RotatingFileHandler(LOG_DIR / name, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8", delay=True)
    fh.setFormatter(fmt)
    fh.setLevel(logging.WARNING)
    root = logging.getLogger()
    root.setLevel(logging.WARNING)
    root.addHandler(fh)
    if sys.stderr:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)


class _Mutex:
    def __init__(self, handle):
        self.handle = handle

    def close(self) -> None:
        try:
            import ctypes

            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self.handle))
        except Exception:  # noqa: BLE001
            pass


def _single_instance():
    """防止同时开两个，抢同一个浏览器配置文件。

    Windows 上用系统的“命名互斥量”判断（不占用网络端口：别的软件正好用了某个端口也不会误判成“已经在运行”）；
    其他系统用本机端口。"""
    if sys.platform == "win32":
        import ctypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        # 插件版用自己的名字：和原来装在 D:\\AI也要刷抖音 的独立版互不影响（两个数据文件夹、两个登录状态）
        h = k32.CreateMutexW(None, False, "Local\\aiWannaTikTok_dsh_helper_single_instance")
        if h and ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
            return _Mutex(h)
        if h:
            k32.CloseHandle(ctypes.c_void_p(h))
        return None
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", _SINGLE_INSTANCE_PORT))
    except OSError:
        return None
    return s


def _webview2_installed() -> bool:
    """主界面要用到微软的 WebView2 运行库（Win11 自带，Win10 绝大多数也装了）。"""
    if sys.platform != "win32":
        return True
    import winreg

    guid = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    keys = [(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_CURRENT_USER, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}")]
    for root, path in keys:
        try:
            with winreg.OpenKey(root, path) as k:
                v, _ = winreg.QueryValueEx(k, "pv")
                if v and v != "0.0.0.0":
                    return True
        except OSError:
            continue
    return False


def _ask_install_webview2() -> None:
    import ctypes
    import webbrowser

    msg = (f"{APP_NAME}的界面需要微软的“WebView2 运行库”，这台电脑上还没有装。\n\n"
           "点“确定”打开微软官网下载页，装好后再打开本软件。")
    if ctypes.windll.user32.MessageBoxW(None, msg, APP_NAME, 0x1 | 0x40) == 1:  # MB_OKCANCEL | MB_ICONINFORMATION
        webbrowser.open("https://developer.microsoft.com/microsoft-edge/webview2/")


def _bring_existing_to_front() -> bool:
    from . import winfocus

    hwnd = winfocus.find_window(APP_NAME)
    if hwnd:
        winfocus.call_attention(APP_NAME)
        return True
    return False


def _window_size() -> tuple[tuple[int, int], tuple[int, int]]:
    """主窗口大小按这台电脑的屏幕来：大屏幕 1360×900，小屏幕 / 缩放比例大时缩小到放得下。"""
    from . import winfocus

    area = winfocus.work_area()
    if not area:
        return (1360, 900), (1000, 680)
    s = winfocus.system_scale()
    w, h = (area[2] - area[0]) / s, (area[3] - area[1]) / s
    size = (int(min(1360, w * 0.94)), int(min(900, h * 0.94)))
    min_size = (int(min(1000, size[0])), int(min(680, size[1])))
    return size, min_size


DSH_MODE = False     # 由 DeepSeek Harness 插件启动（--dsh）：跟着 DeepSeek 开、跟着 DeepSeek 关


def _follow_dsh(window) -> None:
    """插件版：关控制面板只是收起来（桌宠还在，双击桌宠再打开）；DeepSeek 关了、或者插件被卸载了，软件正常退出
    （先把浏览器关好，登录状态才会存住）。"""
    import os
    import threading
    import time

    from .edit.lock import pid_alive

    def closing():
        if getattr(window, "_aiw_quit", False):
            return True
        try:
            window.hide()
        except Exception:  # noqa: BLE001
            return True
        return False                                  # 不真的关掉

    try:
        window.events.closing += closing
    except Exception:  # noqa: BLE001
        pass
    parent = int(os.environ.get("AIW_PARENT_PID") or 0)
    stop_file = os.environ.get("AIW_STOP_FILE") or ""

    def watch():
        while True:
            time.sleep(2.0)
            gone = parent and not pid_alive(parent)
            asked = stop_file and os.path.exists(stop_file)
            if gone or asked:
                window._aiw_quit = True
                try:
                    window.destroy()                  # 触发 closed → 正常退出
                except Exception:  # noqa: BLE001
                    os._exit(0)
                return

    threading.Thread(target=watch, daemon=True, name="dsh-follow").start()


def main() -> None:
    global DSH_MODE
    if "--dsh" in sys.argv:
        DSH_MODE = True
        sys.argv = [a for a in sys.argv if a != "--dsh"]
    if len(sys.argv) >= 2 and sys.argv[1] == "--mcp-jianying":
        # 剪映 MCP 服务（DeepSeek Harness 和软件自己都通过它调用剪映）：标准输入输出说 MCP，日志只写报错
        ensure_dirs()
        _setup_logging("mcp-jianying.log")
        for h in list(logging.getLogger().handlers):
            if isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) \
                    and getattr(h, "stream", None) is sys.stdout:
                logging.getLogger().removeHandler(h)       # 标准输出只能走 MCP 消息
        from .mcp.jianying_server import serve
        sys.exit(serve())
    if len(sys.argv) >= 5 and sys.argv[1] == "--probe-listen":
        # 软件自己开的小进程：试着加载语音模型（见 agent/listen.py），试完就退出，不开窗口
        from .agent.listen import probe_main
        sys.exit(probe_main(sys.argv[2:5]))
    if len(sys.argv) >= 4 and sys.argv[1] == "--probe-import":
        # 软件自己开的小进程：试着导入一个 C++ 组件（见 native_probe.py），试完就退出
        from .native_probe import probe_import_main
        sys.exit(probe_import_main(sys.argv[2:4]))
    ensure_dirs()
    _setup_logging()
    log = logging.getLogger("main")

    if not _webview2_installed():
        log.error("没有找到 WebView2 运行库")
        _ask_install_webview2()
        return

    import webview  # pywebview

    lock = _single_instance()
    if lock is None:
        if _bring_existing_to_front():  # 已经开着：把开着的那个窗口拿到前面
            return
        webview.create_window(APP_NAME, html=f"<h2 style='font-family:sans-serif;padding:24px'>{APP_NAME}已经在运行啦～</h2>",
                              width=420, height=160)
        webview.start()
        return

    from .agent.runner import Agent
    from .api import Api
    from .db import Database

    db = Database()
    if DSH_MODE:
        dshkey.fill_default_tasks(db)      # 插件版：模型还没分配就先用 DeepSeek Harness 的 DeepSeek
    agent = Agent(db)
    agent.start()
    api = Api(db, agent)
    bg = "#FFF5F8" if db.ui().get("theme") == "pink" else "#F4F5F7"

    from .pet.host import PetHost, pet_settings

    def _call(fn):
        return lambda: fn()

    pet = PetHost(db, agent, {"open": api.request_page, "start": _call(api.start_agent), "pause": _call(api.pause_agent)})
    api._pet = pet

    (win_w, win_h), min_size = _window_size()
    window = webview.create_window(
        APP_NAME,
        url=str(WEB_DIR / "index.html"),
        js_api=api,
        width=win_w,
        height=win_h,
        min_size=min_size,
        background_color=bg,
    )

    api._window = window
    if pet_settings(db).get("enabled", True):
        pet.start()  # 桌宠在自己的线程里开一个透明窗口，和主界面是同一个程序

    control = None
    if DSH_MODE:
        # DeepSeek 设置页（“设置 → AI也要刷抖音”）读仪表盘、改设置用的本机接口
        from .control import start_from_env
        control = start_from_env(api, DATA_DIR)

    def on_closing():
        log.info("窗口关闭，正在退出")
        if control is not None:
            control.stop()
        pet.stop()
        agent.request_shutdown()
        agent.join(timeout=25)  # 等它把浏览器正常关掉（这样登录状态才会存好）
        db.close()

    window.events.closed += on_closing
    if DSH_MODE:
        _follow_dsh(window)
    log.info("%s 启动（数据目录：%s）", APP_NAME, DATA_DIR)
    webview.start(debug=False)
    lock.close()


if __name__ == "__main__":
    main()
