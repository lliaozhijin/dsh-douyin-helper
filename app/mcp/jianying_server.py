"""剪映 MCP 服务：通过 MCP（标准输入 / 输出，一行一条 JSON-RPC 消息）把“一句话出成片”交给 AI 调用。

谁会调用它：
- DeepSeek Harness（插件安装时在 profile 里配好 @deepseek-ai/dsh-mcp-client，工具名 mcp__jianying__jianying_make_video）；
- 软件自己：主人确认了清单以后，剪视频 / 文案配音都通过它去做（app/mcp/client.py）。
两边调用的是同一套做法（app/edit/produce.py），也认同一把锁：同一时间只有一件剪映的活在做，后来的等前一件做完。
同样的活（同样的素材、同样的要求）半小时内只做一次：再叫一遍直接把上次的结果给回去，不会重复操作剪映。

启动：python -m app.mcp.jianying_server（打包后：aiWannaTikTok.exe --mcp-jianying）。标准输出只走 MCP 消息，日志只记报错。
"""
from __future__ import annotations

import hashlib
import json
import logging
import sys
import threading
import time

log = logging.getLogger("mcp.jianying")

NAME = "jianying"
VERSION = "1.0.0"
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
RECENT_KEY = "mcp_jianying_recent"
SAME_MINUTES = 30
HEARTBEAT_S = 20         # 做活的时候至少这么久报一次进度（就算没变）：调用的那边靠它知道服务还活着

MAKE_SCHEMA = {
    "type": "object",
    "properties": {
        "source": {"type": "string", "description": "视频：抖音 / 网页视频地址（或带地址的分享文字），或者电脑上的视频文件 / 文件夹路径"},
        "mode": {"type": "string", "enum": ["auto", "voiceover", "cut"],
                 "description": "auto（默认）：有地址或给了文案就“配音成片”，只有本地素材就“剪视频”"},
        "voice": {"type": "string", "description": "剪映“文本朗读”里的音色名（比如 小女孩、知性女声）；不写用软件里设好的"},
        "clone": {"type": "boolean", "description": "用你在剪映里自己克隆好的音色（只会选已经克隆好的，不会新克隆）"},
        "speed": {"type": "number", "description": "语速倍数，0.5～3，默认 1"},
        "volume": {"type": "number", "description": "配音音量百分比，0～200，默认 100"},
        "rewrite": {"type": "boolean", "description": "导出的文案先改写再配音（默认不改写，用原文）"},
        "how": {"type": "string", "description": "改写要求 / 怎么剪（剪精华、去掉口误……）"},
        "text": {"type": "string", "description": "直接给的配音文案（给了就不用导出）"},
        "seconds": {"type": "number", "description": "只剪素材时：成片大概多少秒"},
        "subtitles": {"type": "boolean", "description": "加字幕（默认加）"},
        "transition": {"type": "string", "description": "画面循环时片段之间的转场名（剪映里的中文名，比如 叠化）"},
        "filter": {"type": "string", "description": "整段加的滤镜名（剪映里的中文名）"},
        "original_audio": {"type": "number", "description": "原视频声音的音量 0～1（默认 0：静音，只留配音）"},
        "export": {"type": "boolean", "description": "做好后在剪映里导出成视频文件（默认只出草稿并在剪映里打开）"},
        "wait": {"type": "boolean", "description": "等做完再返回（默认 true）；false：开始做就返回，之后用 jianying_status 看进度"},
    },
    "required": ["source"],
}
TOOLS = [
    {"name": "jianying_make_video",
     "description": ("一句话出成片：剪视频 + 文案配音。给视频地址就导出它的文案（说了改写才改写），在电脑上的剪映里用"
                     "“文本朗读”按指定音色配音、去掉停顿、字幕对齐，再把画面、配音、字幕合成一个剪映成片草稿并打开；"
                     "只给本地素材又没有文案，就按要求剪一个草稿。同一时间只做一件，同样的活半小时内不会重做。"
                     "要几分钟，期间会操作鼠标键盘，别动电脑。"),
     "inputSchema": MAKE_SCHEMA},
    {"name": "jianying_status", "description": "看剪映现在在做什么（谁在用、做到哪一步），以及最近做完的几件",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "jianying_cancel", "description": "让正在做的那一件剪映的活停下",
     "inputSchema": {"type": "object", "properties": {}}},
]
OPT_KEYS = ("mode", "voice", "speed", "volume", "rewrite", "how", "text", "seconds", "subtitles", "transition",
            "filter", "original_audio", "export")


class Server:
    def __init__(self, inp=None, out=None, jobs=None, db=None):
        self.inp = inp or sys.stdin.buffer
        self.out = out or sys.stdout.buffer
        self._lock = threading.Lock()
        self._jobs, self._db = jobs, db
        self.running: dict = {}              # 请求 id → 正在做的 Job（收到“取消”时停下）
        self.initialized = False

    # ---------- 发消息 ----------
    def send(self, msg: dict) -> None:
        line = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            self.out.write(line)
            self.out.flush()

    def reply(self, rid, result=None, error=None) -> None:
        msg = {"jsonrpc": "2.0", "id": rid}
        if error is not None:
            msg["error"] = error
        else:
            msg["result"] = result if result is not None else {}
        self.send(msg)

    def notify(self, method: str, params: dict) -> None:
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    # ---------- 收消息 ----------
    def serve(self) -> int:
        for raw in self.inp:
            raw = raw.strip()
            if not raw:
                continue
            try:
                msg = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
            except ValueError:
                self.reply(None, error={"code": -32700, "message": "解析错误：不是 JSON"})
                continue
            for m in (msg if isinstance(msg, list) else [msg]):
                self.dispatch(m)
        return 0

    def dispatch(self, m: dict) -> None:
        if not isinstance(m, dict) or m.get("jsonrpc") != "2.0":
            self.reply(m.get("id") if isinstance(m, dict) else None, error={"code": -32600, "message": "无效请求"})
            return
        method, rid, params = m.get("method"), m.get("id"), m.get("params") or {}
        if method is None:
            return                                           # 回给我们的响应：服务这边用不到
        if rid is None:                                      # 通知
            if method == "notifications/cancelled":
                job = self.running.get(params.get("requestId"))
                if job is not None:
                    job.stop.set()
            elif method == "notifications/initialized":
                self.initialized = True
            return
        try:
            if method == "initialize":
                want = str(params.get("protocolVersion") or "")
                self.reply(rid, {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                                 "capabilities": {"tools": {"listChanged": False}},
                                 "serverInfo": {"name": NAME, "title": "剪映（AI也要刷抖音）", "version": VERSION},
                                 "instructions": "用 jianying_make_video 一句话出成片（剪视频 + 文案配音）；做的时候别动电脑。"})
            elif method == "ping":
                self.reply(rid, {})
            elif method == "tools/list":
                self.reply(rid, {"tools": TOOLS})
            elif method == "tools/call":
                # 出成片要几分钟：放到别的线程做，这里还能接着收“取消”和 ping
                threading.Thread(target=self._call, args=(rid, params), daemon=True, name="mcp-call").start()
            elif method in ("resources/list", "prompts/list"):
                self.reply(rid, {method.split("/")[0]: []})
            elif method == "logging/setLevel":
                self.reply(rid, {})
            else:
                self.reply(rid, error={"code": -32601, "message": f"没有这个方法：{method}"})
        except Exception as e:  # noqa: BLE001
            log.exception("MCP 请求出错：%s", method)
            self.reply(rid, error={"code": -32603, "message": str(e)[:300]})

    # ---------- 工具 ----------
    def db(self):
        if self._db is None:
            from ..db import Database
            self._db = Database()
        return self._db

    def jobs(self):
        if self._jobs is None:
            from ..tools.jobs import ToolJobs
            self._jobs = ToolJobs(self.db())
            self._jobs.via_mcp = False                       # 在这里直接做（不再转给 MCP）
        return self._jobs

    def _call(self, rid, params: dict) -> None:
        name = params.get("name")
        args = params.get("arguments") or {}
        token = (params.get("_meta") or {}).get("progressToken")
        try:
            if name == "jianying_make_video":
                result = self.make(rid, args, token)
            elif name == "jianying_status":
                result = self.status()
            elif name == "jianying_cancel":
                result = self.cancel()
            else:
                self.reply(rid, error={"code": -32602, "message": f"没有这个工具：{name}"})
                return
            self.reply(rid, result)
        except Exception as e:  # noqa: BLE001
            log.exception("MCP 工具出错：%s", name)
            self.reply(rid, text_result(f"没做成：{e}", {"status": "failed", "error": str(e)[:300]}, error=True))
        finally:
            self.running.pop(rid, None)

    @staticmethod
    def fingerprint(source: str, opts: dict) -> str:
        keep = {k: opts.get(k) for k in OPT_KEYS if opts.get(k) not in (None, "", False)}
        return hashlib.sha1(json.dumps([source.strip(), keep], ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:20]

    def _recent(self) -> list:
        return list(self.db().get_json(RECENT_KEY, []) or [])

    def _remember(self, item: dict) -> None:
        rows = [r for r in self._recent() if r.get("fp") != item.get("fp")] + [item]
        self.db().set_json(RECENT_KEY, rows[-10:])

    def make(self, rid, args: dict, token=None) -> dict:
        from ..tools.jobs import extract_urls
        source = str(args.get("source") or "").strip()
        if not source:
            return text_result("没说要用哪个视频（source）", {"status": "failed", "error": "缺少 source"}, error=True)
        urls = extract_urls(source)
        target = urls[0] if urls else source.strip("\"' ")
        opts = {k: args[k] for k in OPT_KEYS if k in args and args[k] is not None}
        if args.get("clone"):
            opts["voice_clone"] = True
        fp = self.fingerprint(target, opts)
        cutoff = time.time() - SAME_MINUTES * 60
        for r in self._recent():
            if r.get("fp") == fp and r.get("status") == "done" and float(r.get("at") or 0) >= cutoff:
                return text_result("同样的活半小时内刚做过，没有重做，上次的结果：\n" + r.get("text", ""),
                                   {**r.get("data", {}), "repeated": True})
        jobs = self.jobs()
        same = next((j for j in jobs.jobs.values() if getattr(j, "fp", "") == fp and j.status in ("queued", "running")), None)
        if same is None:
            view = jobs.start_one("make", target, opts)
            same = jobs.jobs.get(view["id"])
            if same is None:                                  # 已经做完了（极快地失败了）
                return text_result(view.get("error") or "没做成", {"status": view.get("status"), "error": view.get("error")},
                                   error=view.get("status") != "done")
            same.fp = fp
        job = same
        self.running[rid] = job
        if args.get("wait") is False:
            return text_result(f"开始做了（任务 {job.id}），用 jianying_status 看进度", {"status": "running", "job": job.id})
        last, sent = (-1.0, ""), 0.0
        while job.status in ("queued", "running"):
            time.sleep(1.0)
            now = (round(job.progress, 2), job.stage)
            if token is not None and (now != last or time.time() - sent >= HEARTBEAT_S):
                last, sent = now, time.time()
                self.notify("notifications/progress", {"progressToken": token, "progress": now[0], "total": 1.0,
                                                       "message": job.stage})
        v = job.view()
        data = {"status": v["status"], "title": v.get("title"), "files": v.get("files") or [], "note": v.get("note") or "",
                "warning": v.get("warning") or "", "error": v.get("error") or "", "job": v["id"]}
        if v["status"] == "done":
            text = "做好了：" + (v.get("note") or "") + (f"\n注意：{v['warning']}" if v.get("warning") else "") + \
                   ("\n文件：" + "\n".join(v.get("files") or []) if v.get("files") else "")
            self._remember({"fp": fp, "status": "done", "at": time.time(), "text": text, "data": data})
            return text_result(text, data)
        if v["status"] == "cancelled":
            return text_result("取消了", data, error=True)
        return text_result(f"没做成：{v.get('error') or '不知道为什么'}", data, error=True)

    def status(self) -> dict:
        from ..edit.lock import holder
        h = holder()
        mine = [j.view() for j in self.jobs().jobs.values()] if self._jobs is not None else []
        lines = [f"剪映正在被占用：{h.get('what')}（从 {h.get('since')} 开始）" if h else "剪映现在空着"]
        for v in mine:
            lines.append(f"- {v['title'] or v['url']}：{v['stage']}（{int(v['progress'] * 100)}%）")
        recent = self._recent()[-3:]
        if recent:
            lines.append("最近做完的：")
            lines += [f"- {time.strftime('%m-%d %H:%M', time.localtime(r['at']))} " + r.get("text", "").split("\n")[0][:80]
                      for r in recent]
        return text_result("\n".join(lines), {"busy": bool(h), "holder": h or {}, "jobs": mine})

    def cancel(self) -> dict:
        from ..edit.lock import request_stop
        request_stop()                                       # 别的进程里在做的也会看到
        n = 0
        if self._jobs is not None:
            for j in self._jobs.jobs.values():
                if j.status in ("queued", "running"):
                    j.stop.set()
                    n += 1
        return text_result("已经让正在做的那一件停下了" if n else "已经发了停止信号（正在做的那一件会停下）", {"stopped": n})


def text_result(text: str, data: dict | None = None, error: bool = False) -> dict:
    out = {"content": [{"type": "text", "text": text}], "isError": bool(error)}
    if data is not None:
        out["structuredContent"] = data
    return out


def serve() -> int:
    return Server().serve()


if __name__ == "__main__":
    from ..main import _setup_logging
    from ..paths import ensure_dirs
    ensure_dirs()
    _setup_logging("mcp-jianying.log")
    sys.exit(serve())
