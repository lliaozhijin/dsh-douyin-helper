"""她自己一点点长大：每天回头看看这一天，把自己的性格特点、兴趣、学到的东西、重要的事，一点点写回数据库。

- 性格特点：记成 kind="trait" 的记忆（和别的记忆一样，半衰期 7 天）。第二天又表现出来就加强，
  很久不再这样了就慢慢淡掉——所以性格是跟着她的经历走的，不用人调。说话时带上最强的几条（line()）。
- 重要的事：这一天里她自己觉得重要的，记成 kind="self" 的记忆（主题 + 一句话）。
- 学到的东西：交给学习模块当素材（learner.note），走它原来的“对照 → 合并”，不会重复。
- 兴趣：在她的口味（my_taste）里那一类加一点。
都是增量的：只加新的、加强已有的，不整份重写。
"""
from __future__ import annotations

import logging
from datetime import datetime

from ..db import Database, now_str, today_str

log = logging.getLogger(__name__)

LAST_KEY = "selfgrow_day"
MIN_ITEMS = 4              # 这一天至少有这么多件事才值得回头想
TRAITS_IN_PROMPT = 6       # 说话时带上最强的几条性格特点
MAX_TRAITS = 40


class SelfGrowth:
    def __init__(self, db: Database, router=None, memory=None, learner=None, my_taste=None):
        self.db = db
        self.router = router
        self.memory = memory
        self.learner = learner
        self.my_taste = my_taste

    # ---------- 读 ----------
    def _trait_rows(self) -> list[dict]:
        from .memory import Memory
        rows = self.db.query("SELECT * FROM memories WHERE kind='trait'")
        now = datetime.now()
        for r in rows:
            r["now"] = Memory.strength_now(r, now)
        rows.sort(key=lambda r: -r["now"])
        return rows

    def traits(self, limit: int = MAX_TRAITS) -> list[dict]:
        return [{"text": r["summary"], "strength": round(r["now"], 2), "since": r["day"]}
                for r in self._trait_rows()[:limit]]

    def line(self) -> str:
        rows = self._trait_rows()[:TRAITS_IN_PROMPT]
        if not rows:
            return ""
        return "你最近慢慢长出来的性格特点（越靠前越明显）：" + "；".join(r["summary"] for r in rows) + "。"

    # ---------- 想 ----------
    def due(self, now: datetime | None = None) -> str:
        """该回头想哪一天：昨天（或今天的活跃时段已经过完）还没想过、而且有事可想。"""
        day = (now or datetime.now()).strftime("%Y-%m-%d")
        last = str(self.db.get_json(LAST_KEY, "") or "")
        rows = self.db.query("SELECT day, COUNT(*) AS n FROM memories WHERE kind NOT IN ('trait','self') AND day <= ? "
                             "GROUP BY day ORDER BY day DESC LIMIT 3", (day,))
        for r in rows:
            if r["day"] > last and int(r["n"]) >= MIN_ITEMS and r["day"] < day:
                return r["day"]
        return ""

    def run(self, day: str, system: str) -> float:
        """回头看这一天，增量写回。返回花的钱。"""
        if self.router is None or self.memory is None:
            return 0.0
        items = self.memory.day_material(day)
        if len(items) < MIN_ITEMS:
            self.db.set_json(LAST_KEY, day)
            return 0.0
        traits = [t["text"] for t in self.traits(12)]
        taste = ""
        if self.my_taste is not None:
            try:
                taste = self.my_taste.line()
            except Exception:  # noqa: BLE001
                taste = ""
        prompt = (
            f"今天是 {day}。回头看看你这一天：\n" + "\n".join(f"- {x}" for x in items[:40]) + "\n\n"
            + (f"你现在的性格特点：{'；'.join(traits)}\n" if traits else "你还没总结过自己的性格特点。\n")
            + (f"{taste}\n" if taste else "")
            + "\n想一想这一天有没有让你变了一点，只写真的从上面这些事里看得出来的：\n"
            "1. traits：你这一天表现出来的性格特点（每条一句话，以“我”开头，比如“我遇到不懂的梗会忍不住去查”）。"
            "和已有的一样就照抄已有的那句（算加强），新的才新写；最多 4 条。\n"
            "2. events：这一天你自己觉得重要的事（主题 2～6 个字 + 一句话摘要，不写别人的真实名字），最多 3 件，没有就留空。\n"
            "3. knowledge：这一天学到的、以后用得上的东西（一句话一条），最多 4 条，没有就留空。\n"
            "4. interests：这一天让你更感兴趣的话题（2～4 个字一个），最多 3 个，没有就留空。\n"
            '只输出 JSON：{"traits": ["…"], "events": [{"topic": "…", "summary": "…", "importance": 1～5}], '
            '"knowledge": ["…"], "interests": ["…"]}'
        )
        from .brain import parse_json
        r = self.router.call("write", system, prompt, max_tokens=700, temperature=0.4)
        d = parse_json(r.text)
        n = self.apply(d, day)
        self.db.set_json(LAST_KEY, day)
        log.info("回头想了想 %s：写回 %d 条（性格、重要的事、学到的、兴趣）", day, n)
        return float(getattr(r, "cost", 0.0) or 0.0)

    def apply(self, d: dict, day: str = "") -> int:
        """把想出来的增量写回数据库。"""
        n = 0
        day = day or today_str()
        for t in (d.get("traits") or [])[:4]:
            t = " ".join(str(t).split())[:60]
            if len(t) < 4:
                continue
            # 同一句特点只留一条：再出现就加强（见 memory.remember 的 dedupe）
            self.memory.remember("trait", t, scope="self", topic="性格", importance=3, dedupe=f"trait:{t}")
            n += 1
        for e in (d.get("events") or [])[:3]:
            if not isinstance(e, dict) or not str(e.get("summary") or "").strip():
                continue
            topic = str(e.get("topic") or "")[:12]
            self.memory.remember("self", f"（{day}）{str(e['summary'])[:60]}", scope="self", topic=topic,
                                 importance=max(1, min(5, int(e.get("importance") or 3))),
                                 dedupe=f"self:{day}:{topic}")
            n += 1
        for k in (d.get("knowledge") or [])[:4]:
            k = str(k).strip()[:120]
            if k and self.learner is not None:
                self.learner.note("video", f"我自己总结的：{k}", ref=f"回顾 {day}")
                n += 1
        for i in (d.get("interests") or [])[:3]:
            i = str(i).strip()[:8]
            if i and self.my_taste is not None:
                try:
                    self.my_taste._bump(i, score=0.4)
                    n += 1
                except Exception:  # noqa: BLE001
                    log.warning("兴趣没写进去：%s", i, exc_info=True)
        self._trim()
        return n

    def _trim(self) -> None:
        rows = self._trait_rows()
        for r in rows[MAX_TRAITS:]:
            self.db.execute("DELETE FROM memories WHERE id=?", (r["id"],))
