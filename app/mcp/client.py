"""软件自己调用剪映 MCP 服务的客户端：主人确认了“剪视频 / 文案配音”的清单以后，就这样去做。

起一个剪映服务进程（标准输入 / 输出说 MCP），初始化，调用 jianying_make_video，等它做完；
做的时候把服务发回来的进度显示在任务上；主人说“停下”就发取消；“暂停 / 继续”通过 jianying.pause 文件转过去。
"""
from __future__ import annotations

import itertools
import json
import logging
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "2025-06-18"


class McpError(RuntimeError):
    pass


def server_command() -> tuple[list[str], str | None]:
    """剪映服务怎么启动：打包后是 aiWannaTikTok.exe --mcp-jianying，开发时是 python -m app.mcp.jianying_server。"""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--mcp-jianying"], None
    return [console_python(sys.executable), "-m", "app.mcp.jianying_server"], str(ROOT)


def console_python(exe: str) -> str:
    """软件本身用 pythonw.exe（不带黑框）运行；剪映服务要用标准输入输出说话，换成旁边的 python.exe（CREATE_NO_WINDOW 照样不弹黑框）。"""
    p = Path(exe)
    if p.name.lower() == "pythonw.exe":
        alt = p.with_name("python.exe")
        if alt.exists():
            return str(alt)
    return exe


class McpClient:
    def __init__(self, cmd: list[str], cwd: str | None = None, env: dict | None = None):
        flags = 0x08000000 if sys.platform == "win32" else 0           # CREATE_NO_WINDOW：不弹黑框
        self.p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, creationflags=flags)
        self._ids = itertools.count(1)
        self._wait: dict[int, queue.Queue] = {}
        self._progress: dict = {}
        self._lock = threading.Lock()
        self._reader = threading.Thread(target=self._read, daemon=True, name="mcp-client")
        self._reader.start()

    def _read(self) -> None:
        for raw in self.p.stdout:
            try:
                msg = json.loads(raw.decode("utf-8"))
            except ValueError:
                continue
            if "id" in msg and ("result" in msg or "error" in msg):
                q = self._wait.get(msg["id"])
                if q is not None:
                    q.put(msg)
            elif msg.get("method") == "notifications/progress":
                prm = msg.get("params") or {}
                cb = self._progress.get(prm.get("progressToken"))
                if callable(cb):
                    try:
                        cb(float(prm.get("progress") or 0), str(prm.get("message") or ""))
                    except Exception:  # noqa: BLE001
                        pass
        for q in list(self._wait.values()):
            q.put({"error": {"code": -32000, "message": "剪映服务退出了"}})

    def send(self, msg: dict) -> None:
        with self._lock:
            self.p.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
            self.p.stdin.flush()

    def request(self, method: str, params: dict | None = None, timeout: float = 30.0, stop=None, progress=None):
        rid = next(self._ids)
        q: queue.Queue = queue.Queue()
        self._wait[rid] = q
        token = None
        if progress is not None:
            token = f"p{rid}"
            self._progress[token] = progress
            params = {**(params or {}), "_meta": {"progressToken": token}}
        self.send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        end = time.time() + timeout
        cancelled = False
        try:
            while True:
                try:
                    msg = q.get(timeout=1.0)
                    break
                except queue.Empty:
                    if stop is not None and stop() and not cancelled:
                        cancelled = True
                        self.send({"jsonrpc": "2.0", "method": "notifications/cancelled",
                                   "params": {"requestId": rid, "reason": "主人让停下"}})
                        end = time.time() + 60                      # 给它一分钟把剪映那边停好
                    if time.time() > end:
                        raise McpError(f"剪映服务 {int(timeout)} 秒没回应")
        finally:
            self._wait.pop(rid, None)
            if token:
                self._progress.pop(token, None)
        if "error" in msg:
            raise McpError(str((msg["error"] or {}).get("message") or msg["error"]))
        return msg.get("result") or {}

    def initialize(self) -> dict:
        r = self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                        "clientInfo": {"name": "aiWannaTikTok", "version": "1.0"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return r

    def call_tool(self, name: str, arguments: dict, timeout: float = 7200.0, stop=None, progress=None) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout, stop=stop,
                            progress=progress)

    def close(self) -> None:
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.p.kill()


MAKE_ARGS = ("mode", "voice", "speed", "volume", "rewrite", "how", "text", "seconds", "subtitles", "transition",
             "filter", "original_audio", "export")


def run_make_via_mcp(tools, job, client_factory=None) -> None:
    """软件里的“剪映出成片”任务：交给剪映 MCP 服务去做，把结果填回这个任务。"""
    from ..edit.jianying import JianyingError
    from ..edit.lock import set_paused
    from ..tools.jobs import Cancelled
    opts = job.opts or {}
    args = {"source": job.url, **{k: opts[k] for k in MAKE_ARGS if opts.get(k) not in (None, "")}}
    if opts.get("voice_clone"):
        args["clone"] = True
    client = (client_factory or (lambda: McpClient(*server_command())))()
    paused = {"on": False}

    def stop() -> bool:
        # 主人在软件里点了暂停 / 继续：转给剪映服务（它看 jianying.pause 文件）
        p = job.paused.is_set()
        if p != paused["on"]:
            paused["on"] = p
            set_paused(p)
        return job.stop.is_set()

    try:
        job.step("连上剪映服务（MCP）", 0.01)
        client.initialize()
        res = client.call_tool("jianying_make_video", args, stop=stop,
                               progress=lambda p, msg: job.step(msg or job.stage, max(job.progress, p)))
    except McpError as e:
        if job.stop.is_set():
            raise Cancelled() from e
        raise JianyingError(f"剪映服务出错：{e}") from e
    finally:
        if paused["on"]:
            set_paused(False)
        client.close()
    data = res.get("structuredContent") or {}
    text = "".join(c.get("text", "") for c in res.get("content") or [] if c.get("type") == "text")
    job.files = [str(f) for f in data.get("files") or []]
    job.title = data.get("title") or job.title
    job.note = data.get("note") or ""
    job.warning = data.get("warning") or ""
    if data.get("repeated"):
        job.note = "同样的活半小时内刚做过，没有重做（用的是上次的结果）；" + job.note
    status = data.get("status") or ("failed" if res.get("isError") else "done")
    if status == "cancelled" or job.stop.is_set():
        raise Cancelled()
    if res.get("isError") or status != "done":
        raise JianyingError(data.get("error") or text or "剪映服务没做成")
