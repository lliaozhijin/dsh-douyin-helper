"""桌宠的“脑子”：平时站着循环；待机一会儿自己走一走（脚下够宽的话）或者随机做个动作；被点摸头、被拖挣扎；
抖音那边发生的事冒一句话。

这里不碰窗口（窗口在 host.py），所以可以直接测试。
"""
from __future__ import annotations

import random
import time

from .sprite import IDLE, Player, Sprites

RANDOM_GAP = (18.0, 55.0)       # 站多久以后自己随机做个动作（秒）
WALK_GAP = (6.0, 22.0)          # 会走路时：站多久以后自己找点事做（走一走或者做个动作）
WALK_CHANCE = 0.55              # 找事做的时候走一走的机会
WALK_MIN = 70.0                 # 一次至少走多远（画布像素，按桌宠大小换算）
WALK_EDGE = 75.0                # 离脚下（窗口顶上 / 任务栏那一段）两头留这么多：掉头时还要把这一步走完
SAY_DUR = 3.5

ACTION_LINES = {
    "balloon": ["吹个气球给你看～", "看我吹得多大！"],
    "cat": ["小猫咪来啦！", "喵～抱一下"],
    "sleep": ["好困……眯一会儿", "呼……呼……"],
    "wave": ["嗨～我在这儿！", "看我看我～"],
    "listen": ["嗯？好像有人叫我", "让我听听～"],
    "computer": ["我也上会儿网～", "查点资料先"],
}
PAT_LINES = ["别摸啦，头发要乱了～", "哼，又摸我头！", "嘿嘿……再摸一下也行"]
WALK_LINES = ["散散步～", "走两步！", "这边看看～", "溜达溜达"]
HOP_LINES = ["我跟过来啦～", "嘿咻！", "等等我～", "到这边来陪你"]
DRAG_LINES = ["放我下来！", "哇啊啊——", "晕了晕了～"]
# 她在抖音上正在做的事 → 随机动作时更容易做哪个
MODE_BIAS = {"watch": "computer", "inbox": "listen", "publish": "computer", "rest": "sleep"}


class Girl:
    def __init__(self, sp: Sprites, name: str = "雨雨", rnd: random.Random | None = None, clock=time.monotonic,
                 ready=None, preload=None):
        self.sp = sp
        self.preload = preload or (lambda aid: None)
        self.player = Player(sp, ready, self.preload)
        self.name = name
        self.rnd = rnd or random.Random()
        self.clock = clock
        self.chatter = True
        self.wish = False
        self.mode = ""
        self.held = False
        self.falling = False
        self._text = ""
        self._until = 0.0
        self._last = ""
        self.next_random = self.clock() + self.rnd.uniform(*RANDOM_GAP)
        self.upcoming = ""          # 下一个随机动作：提前几秒在后台解开，到时候不卡
        # 走路：脚下能走的左右范围（屏幕像素，脚的位置）、现在脚在哪、桌宠大小（画布 → 屏幕像素）
        self.walk_enabled = True
        self.floor: tuple[float, float] | None = None
        self.x = 0.0
        self.scale = 1.0
        self.walk_to: float | None = None

    # ---------- 说话 ----------
    def say(self, text: str, dur: float | None = None, force: bool = False) -> None:
        """force：重要的话（需要你帮忙、她想发作品）不管“和主人聊天”开没开都说。"""
        text = (text or "").strip()
        if not text or not (self.chatter or force):
            return
        self._text = text[:60]
        self._until = self.clock() + (dur or max(SAY_DUR, min(8.0, 1.2 + len(text) * 0.18)))

    def bubble(self) -> str:
        if self._text and self.clock() < self._until:
            return self._text
        self._text = ""
        return ""

    def hush(self) -> None:
        self._text, self._until = "", 0.0

    def pick(self, items: list[str]) -> str:
        return self.rnd.choice(items)

    # ---------- 每帧 ----------
    def _gap(self) -> float:
        return self.rnd.uniform(*(WALK_GAP if self.can_walk() else RANDOM_GAP))

    def update(self, dt: float):
        now = self.clock()
        if self.walk_to is not None and not self.player.walking:
            self.walk_to = None                     # 走着走着被点了、被拖了：不走了
        if self.held or self.falling or self.player.busy:
            self.next_random = max(self.next_random, now + self._gap())
        elif now >= self.next_random:
            if self.can_walk() and self.rnd.random() < WALK_CHANCE and self.start_walk():
                pass
            else:
                self.random_action(self.upcoming or None)
        elif now >= self.next_random - 4 and not self.upcoming:
            self.upcoming = self.choose()
            self.preload(self.upcoming)
        return self.player.step(dt)

    # ---------- 走路 ----------
    def set_floor(self, lo: float, hi: float, x: float, scale: float) -> None:
        """脚下能走的范围（脚的位置，屏幕像素）、脚现在在哪、桌宠大小。宿主每帧告诉她。"""
        self.floor, self.x, self.scale = (float(lo), float(hi)), float(x), float(scale)

    def _span(self) -> tuple[float, float] | None:
        if not self.floor:
            return None
        lo, hi = self.floor[0] + WALK_EDGE * self.scale, self.floor[1] - WALK_EDGE * self.scale
        return (lo, hi) if hi - lo >= WALK_MIN * self.scale else None

    def can_walk(self) -> bool:
        return bool(self.walk_enabled and self.player.can_walk() and self._span())

    def start_walk(self, to: float | None = None) -> bool:
        """走到 to（脚的位置）；不给就自己挑一个：往空地多的那边走一段。走不了返回 False。"""
        span = self._span()
        if not span or not self.walk_enabled or self.held or self.falling:
            return False
        lo, hi = span
        x = min(max(self.x, lo), hi)
        if to is None:
            left, right = x - lo, hi - x
            go_right = self.rnd.random() < (right / max(1.0, left + right))
            room = right if go_right else left
            least = WALK_MIN * self.scale
            if room < least:
                go_right, room = not go_right, (left if go_right else right)
            if room < least:
                return False
            dist = self.rnd.uniform(least, max(least, room * 0.8))
            to = x + dist if go_right else x - dist
        to = min(max(float(to), lo), hi)
        if abs(to - self.x) < 4:
            return False
        self.walk_to = to
        self.upcoming = ""
        self.player.walk(1 if to > self.x else -1)
        if self.rnd.random() < 0.2:
            self.say(self.pick(WALK_LINES))
        self.next_random = self.clock() + self._gap()
        return True

    def arrived(self) -> None:
        """走到了（或者走到头了）：停下来站好。"""
        self.walk_to = None
        if self.player.walking:
            self.player.release()
        self.next_random = self.clock() + self._gap()

    def start_hop(self) -> None:
        """跳到另一个地方（跟着窗口走）：在空中挣扎着飞过去，落地再站好（宿主管飞的路线）。"""
        self.walk_to = None
        self.held, self.falling = False, True
        self.player.hold("struggle")
        if self.rnd.random() < 0.3:
            self.say(self.pick(HOP_LINES), 2.5)

    def choose(self) -> str:
        pool = [a for a in self.sp.ids("random") if a != self._last] or self.sp.ids("random")
        weights = [3.0 if MODE_BIAS.get(self.mode) == a else 1.0 for a in pool]
        hour = time.localtime().tm_hour
        if hour >= 23 or hour < 6:
            weights = [w * (3.0 if a == "sleep" else 1.0) for a, w in zip(pool, weights)]
        return self.rnd.choices(pool, weights)[0]

    def random_action(self, aid: str | None = None) -> str:
        aid = aid or self.choose()
        self.upcoming = ""
        self._last = aid
        self.walk_to = None
        self.player.play(aid, wait=True)          # 等站立放到姿势对得上的那几帧再直接切进去
        if self.rnd.random() < 0.35:
            self.say(self.pick(ACTION_LINES.get(aid) or ["～"]))
        self.next_random = self.clock() + self._gap()
        return aid

    # ---------- 鼠标 ----------
    def on_click(self, quiet: bool = False) -> str:
        """单击她：想发作品时打开草稿页（返回 "drafts"），平时摸头。quiet：不说摸头的话（宿主要报余额）。"""
        if self.wish and self.bubble():
            self.hush()
            return "drafts"
        self.walk_to = None
        if self.player.cur != "pat":
            self.player.play("pat")
            if not quiet and self.rnd.random() < 0.6:
                self.say(self.pick(PAT_LINES))
        return "pat"

    def start_drag(self) -> None:
        self.walk_to = None
        self.held, self.falling = True, False
        self.player.hold("struggle")
        if self.rnd.random() < 0.5:
            self.say(self.pick(DRAG_LINES), 2.5)

    def end_drag(self, will_fall: bool) -> None:
        """松手：离地面还远就继续挣扎着往下掉，落地再转场回站立。"""
        self.held = False
        self.falling = will_fall
        if not will_fall:
            self.player.release()

    def land(self) -> None:
        self.falling = False
        self.player.release()

    # ---------- 抖音那边的事 ----------
    def set_mode(self, mode: str) -> None:
        self.mode = mode or ""

    def greet(self) -> None:
        h = time.localtime().tm_hour
        hi = "早上好" if 5 <= h < 11 else "中午好" if h < 14 else "下午好" if h < 18 else "晚上好"
        self.say(f"{hi}～我是{self.name}！", 4)
        if not self.player.busy:
            self.random_action("wave")

    def on_user_back(self) -> None:
        self.say("你回来啦～", 3)
        if not (self.player.busy or self.held):
            self.random_action("wave")

    def on_hour(self, hour: int) -> None:
        lines = {8: "早呀，今天也要元气满满！", 12: "中午啦，记得吃饭～", 18: "下班时间到～", 23: "很晚啦，早点休息哦"}
        if hour in lines:
            self.say(lines[hour], 5)

    def _maybe(self, aid: str) -> None:
        if not (self.player.busy or self.held or self.falling):
            self._last = aid
            self.player.play(aid, wait=True)

    def on_event(self, ev: dict) -> None:
        kind, text = ev.get("kind"), (ev.get("text") or "").strip()
        short = (text[:14] + "…") if len(text) > 14 else text
        if kind == "publish_wish":
            self.wish = True
            self.say("我想发个作品～点我看看", 10, force=True)
            self._maybe("wave")
        elif kind == "published":
            self.wish = False
            self.say("作品发出去啦！好开心～")
            self._maybe("balloon")
        elif kind == "attention":
            self.say(f"需要你帮个忙：{short}" if text else "需要你帮个忙～", 8, force=True)
            self._maybe("wave")
        elif kind == "oops":
            self.say(text or "呜……出了点问题")
        elif kind == "level_up":
            self.say(f"升级啦！{text}" if text else "升级啦！", 5)
            self._maybe("balloon")
        elif kind in ("reply_dm", "reply_at", "thread_reply"):
            lines = {"reply_dm": f"在回 {short} 的私信～" if text else "在回私信～",
                     "reply_at": f"在回复 @{short}～" if text else "有人@我，去看看～",
                     "thread_reply": f"{short} 回我啦～" if text else "有人回我评论啦～"}
            self.say(lines[kind])
            self._maybe("listen")
        elif kind in ("typing", "comment", "comment_reply", "publishing"):
            lines = {"typing": f"在评论：{short}" if text else "在想怎么评论～",
                     "comment": f"评论好啦：{short}" if text else "评论好啦～",
                     "comment_reply": "回复一下这条评论～", "publishing": "在发作品啦，有点紧张…"}
            self.say(lines[kind])
            self._maybe("computer")
        elif kind == "love":
            self.say("哇！好喜欢这个！")
            self._maybe("cat")
        elif kind in ("like", "collect", "comment_like") and self.rnd.random() < 0.4:
            self.say(self.pick({"like": ["点赞！♡", "这个必须赞～"], "collect": ["收藏起来～", "马住马住！"],
                                "comment_like": ["这条评论说得好！"]}[kind]))
