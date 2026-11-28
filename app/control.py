"""插件版：DeepSeek Harness 设置页（“设置 → AI也要刷抖音”）通过这个本机接口读仪表盘、改设置、点按钮。

- 只听 127.0.0.1，端口由系统分配，写进 数据目录/control.json（插件读这个文件找到端口）；
- 每次请求都要带插件启动软件时给的口令（环境变量 AIW_CONTROL_TOKEN），没有口令就不开这个接口；
- 只能调用下面 ALLOWED 里列出的界面接口（和控制面板用的是同一套），不能读文件、不能执行别的东西。
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

log = logging.getLogger(__name__)

CONTROL_FILE = "control.json"
MAX_BODY = 256 * 1024

# DeepSeek 设置页能用的接口：都是控制面板本来就有的按钮 / 设置（会弹选择文件对话框的不在这里）
ALLOWED = frozenset({
    "get_state", "get_history", "report_get", "doctor_info", "storage_info", "growth_info",
    "start_agent", "pause_agent", "douyin_login", "browser_window", "check_inbox_now", "dismiss_alert",
    "get_messages", "get_rules", "save_rules", "groups_list", "group_mute",
    "get_persona", "get_pet", "save_pet", "pet_action",
    "tools_jobs", "jianying_info", "tools_cancel", "list_drafts", "about",
    "open_panel", "open_data_dir",
})


def _jsonable(obj):
    return json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")


class ControlServer:
    def __init__(self, api, data_dir: Path, token: str):
        self.api = api
        self.data_dir = Path(data_dir)
        self.token = token
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None

    # ---------- 调用 ----------
    def call(self, method: str, args) -> dict:
        if method not in ALLOWED:
            return {"ok": False, "error": f"不能从 DeepSeek 调用 {method}"}
        if not isinstance(args, list):
            args = [] if args is None else [args]
        if method == "open_panel":                     # 打开完整控制面板（可以指定翻到哪一页）
            page = str(args[0]) if args else "dashboard"
            self.api.request_page(page)
            return {"ok": True, "data": True}
        fn = getattr(self.api, method, None)
        if fn is None:
            return {"ok": False, "error": f"没有 {method} 这个接口"}
        try:
            out = fn(*args)
        except TypeError as e:                         # 参数个数不对
            return {"ok": False, "error": f"参数不对：{e}"}
        if isinstance(out, dict) and "ok" in out:
            return out
        return {"ok": True, "data": out}

    # ---------- 服务 ----------
    def start(self) -> int:
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):                 # 平常不记日志
                pass

            def _send(self, code: int, obj) -> None:
                body = _jsonable(obj)
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):  # noqa: N802
                if not hmac.compare_digest(self.headers.get("X-AIW-Token", ""), owner.token):
                    return self._send(403, {"ok": False, "error": "口令不对"})
                if self.path != "/call":
                    return self._send(404, {"ok": False, "error": "没有这个地址"})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = 0
                if n <= 0 or n > MAX_BODY:
                    return self._send(400, {"ok": False, "error": "请求太大或是空的"})
                try:
                    req = json.loads(self.rfile.read(n).decode("utf-8"))
                    method, args = str(req.get("method") or ""), req.get("args")
                except (ValueError, AttributeError):
                    return self._send(400, {"ok": False, "error": "请求格式不对"})
                try:
                    self._send(200, owner.call(method, args))
                except Exception as e:  # noqa: BLE001
                    log.exception("DeepSeek 设置页调用 %s 出错", method)
                    self._send(200, {"ok": False, "error": f"{type(e).__name__}: {e}"})

            def do_GET(self):  # noqa: N802
                self._send(404, {"ok": False, "error": "没有这个地址"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        port = int(self.httpd.server_address[1])
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True, name="dsh-control")
        self.thread.start()
        self._write({"port": port, "pid": os.getpid()})
        return port

    def _write(self, obj: dict) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self.data_dir / CONTROL_FILE
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj), encoding="utf-8")
        os.replace(tmp, path)

    def stop(self) -> None:
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:  # noqa: BLE001
                pass
            self.httpd = None
        try:
            path = self.data_dir / CONTROL_FILE
            if path.exists() and json.loads(path.read_text("utf-8")).get("pid") == os.getpid():
                path.unlink()
        except (OSError, ValueError):
            pass


def start_from_env(api, data_dir: Path) -> ControlServer | None:
    """插件启动软件时才开（带了口令）；独立版不开。"""
    token = (os.environ.get("AIW_CONTROL_TOKEN") or "").strip()
    if len(token) < 16:
        return None
    try:
        srv = ControlServer(api, data_dir, token)
        srv.start()
        return srv
    except OSError:
        log.exception("DeepSeek 设置页的本机接口没开起来")
        return None
