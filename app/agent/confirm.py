"""主人下的“操作电脑”的命令：先私信主人一份确认清单，主人确认了才真的去做。

- 不管主人是在私信、群聊还是评论区下的命令，清单都私信发给主人（群里、评论区只回一句“收到，私信你确认一下”）。
- 主人回“确认 / 可以 / 开始”就做；回“取消 / 算了”就不做；说要改哪里，就按主人说的改好清单，整份重新私信一遍再等确认。
- 同样的命令只算一次：主人连着发了几遍同样的话、或者这件事已经在等确认 / 在排队 / 在做 / 刚做完，不再开一份新的。
- 一件做完再做下一件：前一件还在做（剪映、下载这些在后台做的也算），确认了的先排队。
- “导出发给我 / 发到这里”：做完以后把视频原文件 / 文案 txt 发到下命令的那个聊天（私信就发私信，群里就发回那个群）。
- 分辨是命令还是聊天：主人的话先用模型看一眼（像是让她做事、带着视频、或者正好有清单在等确认的才看），
  是聊天就照平时那样回，不会把命令当成聊天，也不会把聊天当成命令。
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta

from ..db import now_str

log = logging.getLogger(__name__)

DUP_DONE_MINUTES = 10          # 刚做完的同一件事，这么久里再说一遍：当成同一件（不再做）
EXPIRE_HOURS = 24              # 清单发出去一天都没确认：作废
MAX_ITEMS = 8
ACTIVE = ("awaiting", "queued", "running")

# 像是让她用软件做事的说法（比 commands.CMD_HINT 宽一点：这些只决定“要不要让模型看一眼”）
MAYBE_CMD = re.compile(
    r"弄|搞|整|做(?:个|一个|成|好|一下)|处理|生成|制作|改成|换成|调成|调到|加上|加个|去掉|删掉|剪|配音|配个|字幕|转场|滤镜|"
    r"特效|贴纸|音效|蒙版|导出|下载|发给|发到|发我|发过来|传给|给我发|截图|草稿|剪映|文案|视频")
PURE_YES = re.compile(r"^\s*(?:确认|确定|可以|可以的|行|行的|好|好的|好呀|好啊|没问题|开始|开始吧|做吧|去吧|就这样|ok|OK|嗯|嗯嗯|对|对的|是的|同意)"
                      r"\s*(?:吧|呀|啊|哦|了)?\s*[!！~～。.👌]*\s*$")
PURE_NO = re.compile(r"^\s*(?:取消|不做了|不用了|算了|不要了|别做了|先不做|不用做了|不了|不行|不要)\s*(?:吧|呀|啊|了)?\s*[!！~～。.]*\s*$")
HERE = re.compile(r"发给我|发我|给我发|发过来|发到这|发这里|发到当前|发在这|发群里|发到群|发到聊天|传给我|发私信")


def norm_request(text: str) -> str:
    """去重用的写法：同一句话连发几遍只留一遍；去掉空白、标点、语气词。"""
    lines = []
    for x in (text or "").split("\n"):
        x = x.strip()
        if x and x not in lines:
            lines.append(x)
    return "\n".join(lines)


def fingerprint(owner: str, request: str, shares: list) -> str:
    t = re.sub(r"[\s，。！？!?,.~～、：:；;“”\"'（）()【】\[\]]+|吧|呀|啊|哦|嘛|啦|哈", "", norm_request(request)).lower()
    urls = sorted(str((s or {}).get("url") or "") for s in (shares or []))
    return hashlib.sha1(f"{owner}\n{t}\n{'|'.join(urls)}".encode("utf-8")).hexdigest()[:20]


def checklist_text(c: dict, version: int = 1) -> str:
    """私信给主人的清单。"""
    items = [str(x).strip() for x in (c.get("items") or []) if str(x).strip()][:MAX_ITEMS]
    lines = [("改好啦，再确认一下：" if version > 1 else "要我做这些，对吗？") + (f"{c.get('title')}" if c.get("title") else "")]
    lines += [f"{i}. {x}" for i, x in enumerate(items, 1)]
    deliver = {"here": "做完把结果直接发到下命令的那个聊天里", "dm": "做完私信你结果"}.get(c.get("deliver") or "", "")
    if deliver:
        lines.append(deliver)
    lines.append("回“确认”我就开始；要改哪里直接说～")
    return "\n".join(lines)


class CommandDesk:
    def __init__(self, cmds):
        self.cmds = cmds            # OwnerCommands

    @property
    def db(self):
        return self.cmds.db

    @property
    def brain(self):
        return self.cmds.brain

    # ---------- 读 ----------
    @staticmethod
    def _row(r: dict) -> dict:
        out = dict(r)
        for k, d in (("here", {}), ("shares", []), ("checklist", {})):
            try:
                out[k] = json.loads(r.get(k) or "null") or d
            except ValueError:
                out[k] = d
        return out

    def waiting(self, owner: str) -> dict | None:
        """这位主人还没确认的那份清单（最新的）。"""
        self._expire()
        rows = self.db.query("SELECT * FROM cmd_checks WHERE owner=? AND status='awaiting' ORDER BY id DESC LIMIT 1",
                             (owner,))
        return self._row(rows[0]) if rows else None

    def duplicate(self, owner: str, fp: str) -> dict | None:
        cutoff = (datetime.now() - timedelta(minutes=DUP_DONE_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
        rows = self.db.query("SELECT * FROM cmd_checks WHERE owner=? AND fp=? AND (status IN ('awaiting','queued','running') "
                             "OR (status='done' AND updated_at >= ?)) ORDER BY id DESC LIMIT 1", (owner, fp, cutoff))
        return self._row(rows[0]) if rows else None

    def next_queued(self) -> dict | None:
        rows = self.db.query("SELECT * FROM cmd_checks WHERE status='queued' ORDER BY updated_at, id LIMIT 1")
        return self._row(rows[0]) if rows else None

    def running(self) -> dict | None:
        rows = self.db.query("SELECT * FROM cmd_checks WHERE status='running' ORDER BY id DESC LIMIT 1")
        return self._row(rows[0]) if rows else None

    def set_status(self, cid: int, status: str) -> None:
        self.db.execute("UPDATE cmd_checks SET status=?, updated_at=? WHERE id=?", (status, now_str(), cid))

    def _expire(self) -> None:
        cutoff = (datetime.now() - timedelta(hours=EXPIRE_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
        self.db.execute("UPDATE cmd_checks SET status='expired', updated_at=? WHERE status='awaiting' AND updated_at < ?",
                        (now_str(), cutoff))
        # 软件重启前“在做”的：后台任务已经没了，当作做完
        if not self.cmds.busy():
            self.db.execute("UPDATE cmd_checks SET status='done', updated_at=? WHERE status='running' AND updated_at < ?",
                            (now_str(), (datetime.now() - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")))

    # ---------- 想：是不是命令、要做哪些 ----------
    @staticmethod
    def worth_asking(text: str, shares: list, waiting: bool) -> bool:
        from .commands import looks_like_command
        t = re.sub(r"\[[^\]]*\]", " ", text or "")
        return waiting or bool(shares) or looks_like_command(t) or bool(MAYBE_CMD.search(t))

    def _tools_line(self) -> str:
        from .commands import TOOL_CN, TOOLS
        names = [f"{TOOL_CN.get(t, t)}" for t in TOOLS]
        return "、".join(dict.fromkeys(names))

    def classify(self, owner: dict, text: str, shares: list, history: list, channel: str, group: str = "") -> dict | None:
        """主人这句话：是让她用电脑做事（返回清单）还是聊天（返回 None）。"""
        from .brain import parse_json
        hist = "\n".join(f"{'主人' if h.get('role') == 'them' else '你'}：{str(h.get('content') or '')[:80]}"
                         for h in (history or [])[-12:])
        vids = "\n".join(f"- 《{str(s.get('desc') or s.get('title') or '')[:30]}》{s.get('url') or ''}" for s in shares or [])
        where = {"dm": "私信里", "group": f"群聊「{group}」里 @ 你", "comment": "视频评论区里 @ 你"}.get(channel, "私信里")
        prompt = (
            f"你的主人在{where}说：「{norm_request(text)}」\n"
            + (f"主人发来 / 引用的视频：\n{vids}\n" if vids else "")
            + (f"最近的聊天（最下面是最近的）：\n{hist}\n" if hist else "")
            + f"\n你能用软件在电脑上做的事：{self._tools_line()}。\n"
            "判断主人是不是在让你用电脑做事（下载、导出文案、剪视频、配音、私信 / 评论 / @ 别人、搜视频分享、发作品、截图……）。"
            "只是聊天、问你看法、问视频讲了什么，就是 chat。\n"
            "是命令的话，把要做的事写成一份给主人确认的清单：每一步一句话，写清楚对哪个视频、用什么参数"
            "（比如剪多长、什么音色、语速多少、加不加字幕 / 转场 / 滤镜、文案要不要改写），主人没说的就写“按默认”；最多 6 步。\n"
            "主人说“发给我 / 发到这里 / 发群里 / 导出发我”：deliver 写 here（做完把视频原文件 / 文案 txt 发回下命令的这个聊天）；"
            "没这么说写 dm（做完私信告诉主人结果）。\n"
            '只输出 JSON：{"kind": "command" 或 "chat", "title": "一句话说要做什么", "items": ["…"], "deliver": "here" 或 "dm"}'
        )
        r = self.brain.router.call("write", "你在帮主人把要做的事列成清单，准确、简短，不加主人没说的事。", prompt,
                                   max_tokens=500, temperature=0.1)
        d = parse_json(r.text)
        if str(d.get("kind") or "").lower() != "command":
            return None
        items = [str(x).strip()[:80] for x in (d.get("items") or []) if str(x).strip()][:MAX_ITEMS]
        if not items:
            return None
        deliver = "here" if (str(d.get("deliver") or "") == "here" or HERE.search(text or "")) else "dm"
        return {"title": str(d.get("title") or "")[:40], "items": items, "deliver": deliver}

    def revise(self, row: dict, text: str) -> tuple[str, dict | None]:
        """主人回了清单：confirm 确认 / cancel 取消 / revise 改清单（返回新清单）/ chat 和清单无关。"""
        t = (text or "").strip()
        if PURE_YES.match(t):
            return "confirm", None
        if PURE_NO.match(t):
            return "cancel", None
        from .brain import parse_json
        c = row["checklist"]
        prompt = (
            "你刚把下面这份清单私信给主人，等主人确认：\n" + checklist_text(c, row.get("version") or 1)
            + f"\n\n主人回：「{t}」\n\n"
            "判断主人的意思：confirm 确认就这样做；cancel 不做了；revise 要改清单里的某些地方（按主人说的改，没提到的保持原样）；"
            "chat 和这份清单无关（在聊别的）。\n"
            '只输出 JSON：{"action": "confirm/cancel/revise/chat", "title": "…", "items": ["…"], "deliver": "here 或 dm"}'
            "（revise 时 title / items / deliver 写改好以后的完整清单）"
        )
        r = self.brain.router.call("write", "你在确认主人要你做的事，准确理解主人的回复。", prompt, max_tokens=500,
                                   temperature=0.1)
        d = parse_json(r.text)
        act = str(d.get("action") or "chat").lower()
        if act == "revise":
            items = [str(x).strip()[:80] for x in (d.get("items") or []) if str(x).strip()][:MAX_ITEMS]
            if not items:
                return "chat", None
            deliver = "here" if (str(d.get("deliver") or c.get("deliver")) == "here" or HERE.search(t)) else "dm"
            return "revise", {"title": str(d.get("title") or c.get("title") or "")[:40], "items": items, "deliver": deliver}
        return (act if act in ("confirm", "cancel") else "chat"), None

    # ---------- 写 ----------
    def create(self, owner: str, channel: str, group: str, here: dict, request: str, shares: list, checklist: dict,
               fp: str) -> dict:
        now = now_str()
        cid = self.db.execute(
            "INSERT INTO cmd_checks(owner, channel, grp, here, request, shares, checklist, fp, status, created_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,'awaiting',?,?)",
            (owner, channel, group, json.dumps(here or {}, ensure_ascii=False), norm_request(request)[:1000],
             json.dumps(shares or [], ensure_ascii=False)[:4000], json.dumps(checklist, ensure_ascii=False), fp, now, now)).lastrowid
        # 这位主人以前没确认的旧清单：作废（只认最新的一份）
        self.db.execute("UPDATE cmd_checks SET status='expired', updated_at=? WHERE owner=? AND status='awaiting' AND id != ?",
                        (now, owner, cid))
        return self._row(self.db.query("SELECT * FROM cmd_checks WHERE id=?", (cid,))[0])

    def update_checklist(self, row: dict, checklist: dict) -> dict:
        self.db.execute("UPDATE cmd_checks SET checklist=?, version=version+1, updated_at=? WHERE id=?",
                        (json.dumps(checklist, ensure_ascii=False), now_str(), row["id"]))
        return self._row(self.db.query("SELECT * FROM cmd_checks WHERE id=?", (row["id"],))[0])

    def confirm(self, row: dict) -> str:
        """确认了：前面没有在做的就马上做（返回 "now"），有就排队（返回 "queued"）。"""
        self.set_status(row["id"], "queued")
        busy = self.cmds.busy() or self.running()
        return "queued" if busy else "now"

    @staticmethod
    def dup_answer(row: dict) -> str:
        return {"awaiting": "这个清单已经私信你啦\n回“确认”我就开始",
                "queued": "这个已经确认过啦\n前面那件做完就开始",
                "running": "这个正在做啦\n做完私信你",
                "done": "这个刚做完啦\n结果私信你了"}.get(row.get("status") or "", "收到啦")
