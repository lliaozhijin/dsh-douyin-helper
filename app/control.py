"""插件版：DeepSeek Harness 设置页（“设置 → AI也要刷抖音”）通过这个本机接口读仪表盘、改设置、点按钮。

- 只听 127.0.0.1，端口由系统分配，写进 数据目录/control.json（插件读这个文件找到端口）；
- 每次请求都要带插件启动软件时给的口令（环境变量 AIW_CONTROL_TOKEN），没有口令就不开这个接口；
- 只能调用下面 ALLOWED 里列出的界面接口（就是控制面板用的那一套：设置页里嵌着完整的控制面板），不能执行别的东西。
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
MAX_BODY = 40 * 1024 * 1024        # 控制面板里上传头像、人设文件是直接带在请求里的

# DeepSeek 设置页能用的接口：就是控制面板（web/js/app.js）里用到的全部接口——设置页里嵌着的就是完整的控制面板。
# 要弹“选择文件”窗口的那几个（tools_pick、card_bg_upload、draft_add_files）由插件先弹窗选好，再把路径传进来，软件这边不弹窗。
PANEL_METHODS = frozenset({
    "about", "add_friend", "browser_window", "card_bg_delete", "card_bg_set_default", "card_bg_upload", "check_inbox_now",
    "delete_draft", "discard_draft", "dismiss_alert", "doctor_feedback", "doctor_info", "douyin_login", "douyin_logout",
    "draft_add_files", "draft_ai_image", "draft_cards", "draft_now", "draft_remove_media", "draft_set_bg", "draft_set_form",
    "draft_voice", "dump_page", "fetch_friends", "get_detail", "get_draft", "get_friends", "get_history", "get_memory",
    "get_messages", "get_persona", "get_pet", "get_providers", "get_rules", "get_state", "group_mute", "groups_list",
    "growth_card", "growth_card_open", "growth_info", "jianying_info", "list_activity", "list_drafts", "memory_action",
    "message_action", "new_draft", "open_data_dir", "open_draft_media", "open_video", "pause_agent", "pet_action",
    "pet_preview", "publish_draft", "report_get", "report_open", "reset_avatar", "save_draft", "save_friends",
    "save_persona", "save_pet", "save_provider", "save_rules", "save_tasks", "set_theme", "start_agent", "sticker_preview",
    "storage_clean", "storage_info", "sync_signature", "test_provider", "tools_cancel", "tools_info", "tools_jobs",
    "tools_open", "tools_pause", "tools_pick", "tools_resume", "tools_settings", "tools_setup", "tools_start", "try_chat",
    "upload_avatar", "voice_list", "voice_save_key", "voice_test",
})
# dsh_key 只给插件自己用（DeepSeek 设置页里的控制面板调不到，见 plugin/panel.mjs 的 call）
ALLOWED = PANEL_METHODS | {"open_panel", "dsh_key"}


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
        if method == "dsh_key":                        # 插件告诉软件 DeepSeek Harness 的 API Key（换了 / 删了）
            from .llm import dshkey
            if dshkey.set_key(str(args[0]) if args else ""):
                try:
                    dshkey.fill_default_tasks(self.api._db)
                except Exception:  # noqa: BLE001
                    log.warning("按 DeepSeek Harness 的 Key 补默认模型失败", exc_info=True)
            return {"ok": True, "data": {"has_key": bool(dshkey.get())}}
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
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                    # 设置页那边已经不等了（关掉了设置、切了页面、超时了）：正常现象，不算出错
                    log.debug("设置页没等到回话就断开了")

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
                except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                    log.debug("设置页没等到 %s 的回话就断开了", method)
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
