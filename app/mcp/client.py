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
# 剪映服务做一件活时至少每 20 秒报一次进度（jianying_server.HEARTBEAT_S）。
# 这么久一点动静都没有 = 服务卡死了：不再傻等（以前固定等满 2 小时，见 2026-12-01 的日志）。
IDLE_TIMEOUT = 600.0
# 一件活最多做多久。不能比“等你停下键盘鼠标”的上限（6 小时，edit/desktop.py 的 PAUSE_MAX_S）短：
# 以前是 2 小时——你一直在用电脑、她一直在等你，2 小时一到这边就报“剪映服务 7200 秒没回应”，那边其实还在等
MAX_CALL = 8 * 3600.0
# 进度一直报，但这么久停在同一步不往下走（又不是在等你停下键盘鼠标 / 等你点继续 / 等前一件做完）：当成卡住了
STUCK_S = 30 * 60.0
WAITING = ("你在用电脑", "已暂停", "等剪映空出来")


class McpError(RuntimeError):
    pass


SERVER_LOG = "mcp-jianying.log"


def _copy_server_log(since: float, limit: int = 40) -> None:
    """剪映那件活没做成：把剪映服务这次记下的警告 / 报错（它单独记在 logs\\mcp-jianying.log）抄一份到 app.log，
    发日志的时候只发 app.log 也能看到它那边出了什么事（2026-12-03 那次只看得到“卡住了”，看不到为什么）。"""
    try:
        from ..paths import LOG_DIR
        path = LOG_DIR / SERVER_LOG
        if not path.exists():
            return
        cut = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(since - 5))
        lines, keep = path.read_text(encoding="utf-8", errors="replace").splitlines()[-400:], False
        out = []
        for ln in lines:
            stamp = ln[:19]
            if len(stamp) == 19 and stamp[4] == "-" and stamp[13] == ":":
                keep = stamp >= cut
            if keep:
                out.append(ln)
        if out:
            log.warning("剪映服务那边这次记下的事（logs\\%s）：\n%s", SERVER_LOG, "\n".join(out[-limit:]))
    except Exception:  # noqa: BLE001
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
        self.heard = time.time()            # 最后一次收到服务发来的任何消息
        self.stage = ""                     # 服务最后报的那一步
        self.moved = time.time()            # 进度或那一步最后一次变化的时候
        self._last_p = None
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
            self.heard = time.time()
            if "id" in msg and ("result" in msg or "error" in msg):
                q = self._wait.get(msg["id"])
                if q is not None:
                    q.put(msg)
            elif msg.get("method") == "notifications/progress":
                prm = msg.get("params") or {}
                now_p = (prm.get("progress"), prm.get("message"))
                if now_p != self._last_p:
                    self._last_p = now_p
                    self.moved = time.time()
                if prm.get("message"):
                    self.stage = str(prm.get("message"))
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

    def request(self, method: str, params: dict | None = None, timeout: float = 30.0, stop=None, progress=None,
                idle: float | None = None):
        """发一个请求等回答。timeout：最多等多久；idle：服务这么久一点消息都没发（连进度都没有）就算卡死了。"""
        rid = next(self._ids)
        q: queue.Queue = queue.Queue()
        self._wait[rid] = q
        token = None
        if progress is not None:
            token = f"p{rid}"
            self._progress[token] = progress
            params = {**(params or {}), "_meta": {"progressToken": token}}
        self.send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        self.heard = self.moved = time.time()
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
                    now = time.time()
                    at = f"（最后一步：{self.stage}）" if self.stage else ""
                    if idle and not cancelled and now - self.heard > idle:
                        self._give_up(rid)
                        raise McpError(f"剪映服务 {int(idle // 60)} 分钟一点动静都没有，像是卡住了{at}。"
                                       "看看剪映是不是弹了什么窗口挡着，关掉以后再做一次")
                    if (idle and not cancelled and now - self.moved > STUCK_S
                            and not any(self.stage.startswith(w) for w in WAITING)):
                        self._give_up(rid)
                        hint = ("像是语音组件加载卡住了：重启一下 DeepSeek（或软件）再做一次" if "语音" in self.stage
                                else "像是卡住了：看看剪映是不是弹了什么窗口挡着，关掉以后再做一次")
                        raise McpError(f"剪映那边在“{self.stage or '某一步'}”停了 {int(STUCK_S // 60)} 分钟没往下走，{hint}")
                    if now > end:
                        if timeout >= 3600:
                            self._give_up(rid)
                            raise McpError(f"剪映这件活做了 {timeout / 3600:g} 个小时还没做完，先停下了{at}")
                        raise McpError(f"剪映服务 {int(timeout)} 秒没回应")
        finally:
            self._wait.pop(rid, None)
            if token:
                self._progress.pop(token, None)
        if "error" in msg:
            raise McpError(str((msg["error"] or {}).get("message") or msg["error"]))
        return msg.get("result") or {}

    def _give_up(self, rid) -> None:
        """不等了：让服务那边也停下这件活（不然它还在后台操作剪映）。"""
        try:
            self.send({"jsonrpc": "2.0", "method": "notifications/cancelled",
                       "params": {"requestId": rid, "reason": "等太久了"}})
        except OSError:
            pass

    def initialize(self) -> dict:
        r = self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                        "clientInfo": {"name": "aiWannaTikTok", "version": "1.0"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return r

    def call_tool(self, name: str, arguments: dict, timeout: float = MAX_CALL, stop=None, progress=None,
                  idle: float | None = IDLE_TIMEOUT) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout, stop=stop,
                            progress=progress, idle=idle)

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
             "filter", "original_audio", "export", "director", "brief", "tighten")


def run_make_via_mcp(tools, job, client_factory=None) -> None:
    """软件里的“剪映出成片”任务：交给剪映 MCP 服务去做，把结果填回这个任务。"""
    from ..edit.jianying import JianyingError
    from ..edit.lock import set_paused
    from ..tools.jobs import Cancelled
    opts = job.opts or {}
    args = {"source": job.url, **{k: opts[k] for k in MAKE_ARGS if opts.get(k) not in (None, "")}}
    if opts.get("voice_clone"):
        args["clone"] = True
    from ..llm import dshkey
    client = (client_factory or (lambda: McpClient(*server_command(), env=dshkey.child_env())))()
    paused = {"on": False}

    def stop() -> bool:
        # 主人在软件里点了暂停 / 继续：转给剪映服务（它看 jianying.pause 文件）
        p = job.paused.is_set()
        if p != paused["on"]:
            paused["on"] = p
            set_paused(p)
        return job.stop.is_set()

    told = {"wait": False}

    def progress(p: float, msg: str) -> None:
        # 你在用电脑、她停下来等你：桌宠冒一句（不然你不知道剪映那件活为什么不动）
        if msg and msg.startswith("你在用电脑") and not told["wait"]:
            told["wait"] = True
            try:
                from ..pet import bus
                bus.emit("attention", "剪映的活在等你：10 秒不碰键盘鼠标她就接着做")
            except Exception:  # noqa: BLE001
                pass
        elif msg and not msg.startswith("你在用电脑"):
            told["wait"] = False
        job.step(msg or job.stage, max(job.progress, p))

    began = time.time()
    try:
        job.step("连上剪映服务（MCP）", 0.01)
        client.initialize()
        res = client.call_tool("jianying_make_video", args, stop=stop, progress=progress)
    except McpError as e:
        if job.stop.is_set():
            raise Cancelled() from e
        _copy_server_log(began)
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
        _copy_server_log(began)
        raise JianyingError(data.get("error") or text or "剪映服务没做成")
