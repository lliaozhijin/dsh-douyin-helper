"""桌宠的总控：在自己的线程里开透明窗口，放精灵图动画，处理鼠标（单击摸头 + 报 DeepSeek 余额、按住拖动挣扎、右键菜单）；
每隔一会儿看看她在抖音上做什么，冒一句话、随机动作也跟着偏向（刷视频时多玩电脑……）。

她待在哪（见 desk.py）：
- “家”：你把她放在哪就是哪（轻轻放下就待在那儿，甩出去会掉到任务栏上）；默认任务栏右边；
- 跟着窗口走：你在用的窗口是普通大小，她就跳到这个窗口的顶上，在上面走来走去、做动作；窗口挪了她跟着挪；
  换到别的窗口，她跟着跳过去；窗口最大化 / 全屏 / 最小化了、点了桌面，她回家待着；
- 待机时自己走一走（“左右走动”，真的会挪位置）或者随机做个动作。

形象固定是“桌宠动作”里那个小女孩（app/pet/sprites），不支持换形象。
"""
from __future__ import annotations

import functools
import logging
import math
import queue
import threading
import time
from datetime import datetime

from PIL import Image, ImageDraw

from .. import defaults
from . import bus
from .girl import Girl
from .sprite import Renderer, Sprites, to_bgra

log = logging.getLogger(__name__)

SIZES = [(0.7, "小"), (1.0, "中"), (1.3, "大"), (1.6, "特大")]
BASE = 0.55         # “中”号、100% 缩放时，精灵图画布按 0.55 倍显示（人物大约 180 像素高）
# 对话框不跟着桌宠大小缩放（桌宠调小了字也要看得清），只跟着系统的显示缩放（DPI）
BUBBLE_W = 300      # 对话框最宽多少（像素，100% 缩放时）
BUBBLE_H = 140      # 头顶上留给对话框的高度：够放 4 行字
BUBBLE_FONT = 17    # 字号（像素，100% 缩放时），用系统的微软雅黑，比卡通字体清楚
BUBBLE_FONT_MIN = 15  # 字太多时最小缩到多少，再多就省略
OLD_TEXT_COLOR = "#DE4684"   # 以前的默认字色（浅粉底上太淡）：没改过的换成新的默认色
GRAVITY = 2400.0
FOLLOW_EVERY = 0.2      # 多久看一次你在用哪个窗口（秒）；窗口正在被拖着走时每一帧都看
SWITCH_AFTER = 0.5      # 换了窗口，稳定这么久再跳过去（Alt+Tab 一路切过去时不跟着乱跳）
HOP_T = (0.45, 1.0)     # 跳一次多久（秒）：近的快、远的慢
THROW_V = 700.0         # 松手时横着甩的速度超过这个（像素 / 秒，100% 缩放）：甩出去，掉到任务栏上；慢慢放下就待在那儿
SNAP = 28               # 放下时离任务栏 / 窗口顶这么近（像素，100% 缩放）就站上去
EDGE = 60               # 站在窗口顶上时，脚离窗口左右两头至少多远（画布像素，按大小换算）
HOME_ROAM = 420         # 在家时左右走动的范围（画布像素，按大小换算）


def pet_settings(db) -> dict:
    s = dict(defaults.DEFAULT_PET)
    s.update(db.get_json("pet", {}) or {})
    if str(s.get("bubble_text") or "").upper() == OLD_TEXT_COLOR:
        s["bubble_text"] = defaults.DEFAULT_PET["bubble_text"]
    return s


def bubble_colors(s: dict) -> tuple:
    d = defaults.DEFAULT_PET
    return tuple(str(s.get(k) or d[k]) for k in ("bubble_bg", "bubble_border", "bubble_text"))


@functools.lru_cache(maxsize=16)
def bubble_box(text: str, h: int, k: float, colors: tuple, max_w: float) -> tuple[Image.Image, int]:
    """对话框的框和字（不含尾巴），按字缓存：返回 (图, 框在对话框区域里的上边 y)。
    字用清楚的系统字体：17 像素放 4 行；还放不下把字缩小一点（最小 15 像素，5 行），再长就省略。"""
    from ..publish import fonts

    bg, border, fg = colors
    pad, tail = 12 * k, 12 * k
    size = int(round(BUBBLE_FONT * k))
    while True:
        lines = fonts.wrap(text, size, max_w - 2 * pad, clear=True)
        lh = size * 1.35
        if len(lines) * lh + 2 * pad + tail <= h or size <= BUBBLE_FONT_MIN * k:
            break
        size -= 1
    keep = max(1, int((h - 2 * pad - tail) // lh))
    if len(lines) > keep:                       # 实在太长：最后一行收尾加省略号
        lines = lines[:keep]
        last = lines[-1]
        while last and fonts.text_width(last + "…", size, clear=True) > max_w - 2 * pad:
            last = last[:-1]
        lines[-1] = last + "…"
    tw = max(fonts.text_width(s, size, clear=True) for s in lines)
    bw = int(round(tw + 2 * pad))
    bh = int(round(len(lines) * lh + 2 * pad - (lh - size)))
    img = Image.new("RGBA", (bw + 1, bh + 1), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lw = max(2, round(2 * k))
    d.rounded_rectangle([0, 0, bw, bh], radius=min(14 * k, bh / 2), fill=bg, outline=border, width=lw)
    y = pad - size * 0.08
    for s in lines:
        fonts.draw_text(d, (bw / 2 - fonts.text_width(s, size, clear=True) / 2, y), s, size, fg, clear=True)
        y += lh
    y1 = h - round(tail) - 2
    return img, y1 - bh


def draw_bubble(text: str, w: int, h: int, k: float, colors: tuple, max_w: float | None = None,
                tail_x: float | None = None, lo: float = 0, hi: float | None = None) -> Image.Image:
    """对话框：圆角框 + 指向下方头顶的小尾巴。k 是显示缩放（DPI），不是桌宠大小。
    tail_x：尾巴的位置（桌宠头顶，默认正中）；框尽量以它为中心，但留在 [lo, hi] 里（屏幕边上）。"""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if not text:
        return img
    box, y0 = bubble_box(text, h, round(k, 4), tuple(colors), float(min(w - 4 * k, max_w or w)))
    bw, bh = box.size[0] - 1, box.size[1] - 1
    hi = w if hi is None else hi
    cx = w / 2 if tail_x is None else float(tail_x)
    x0 = cx - bw / 2
    x0 = min(max(x0, lo + 2), hi - bw - 2)       # 别出屏幕
    x0 = round(min(max(x0, 2), w - bw - 2))      # 别出窗口
    img.paste(box, (x0, y0))
    bg, border, _ = colors
    lw = max(2, round(2 * k))
    r = min(14 * k, bh / 2)
    y1 = y0 + bh
    cx = min(max(cx, x0 + r + 9 * k), x0 + bw - r - 9 * k)   # 尾巴总在框底下
    d = ImageDraw.Draw(img)
    d.polygon([(cx - 8 * k, y1 - lw), (cx + 8 * k, y1 - lw), (cx + 2 * k, h - 2)], fill=bg)
    d.line([(cx - 8 * k, y1 - lw / 2), (cx + 2 * k, h - 2), (cx + 8 * k, y1 - lw / 2)], fill=border, width=lw)
    return img


def compose_frame(host, desc, text: str, px: int | None = None, lo: float = 0, hi: float | None = None) -> bytes:
    """一整帧（预乘 BGRA）：上面是对话框（和窗口一样宽），下面是桌宠（左边距 px，默认水平居中）。"""
    import numpy as np

    r = host.renderer
    px = host.ox if px is None else int(px)
    tail = px + r.w // 2
    bkey = (text, tail, lo, hi)
    if host._bubble[0] != bkey:
        img = draw_bubble(text, host.ww, host.bh, host.ui, host.colors, max_w=BUBBLE_W * host.ui,
                          tail_x=tail, lo=lo, hi=hi)
        host._bubble = (bkey, to_bgra(img))
    try:
        body = r.bytes(desc)
    except Exception:  # noqa: BLE001 —— 某一帧解不开（文件坏了）：退回站立
        log.exception("桌宠帧读取失败")
        body = r.bytes(("stand", 0))
    out = np.zeros((host.bh + r.h, host.ww, 4), np.uint8)
    out[:host.bh] = np.frombuffer(host._bubble[1], np.uint8).reshape(host.bh, host.ww, 4)
    out[host.bh:, px:px + r.w] = np.frombuffer(body, np.uint8).reshape(r.h, r.w, 4)
    return out.tobytes()


def window_width(pet_w: int, ui: float, k: float, foot_x: float) -> int:
    """窗口宽：放得下对话框；再加上她走到屏幕边上时画布能伸出屏幕的那一截（对话框好往里挪）。"""
    over = max(0, round((foot_x - 60) * k))
    return max(pet_w, round((BUBBLE_W + 8) * ui)) + over


def place_window(pet_x: float, pet_w: int, win_w: int, box_w: float, wa=None) -> tuple[int, int, float, float | None]:
    """窗口放哪：(窗口左边 x, 桌宠在窗口里的左边距, 对话框能用的左右范围)。
    平常桌宠在窗口正中；走到屏幕边上时窗口往屏幕里面伸，对话框整个留在屏幕里（桌宠本身总在窗口里）。"""
    px0 = round(pet_x)
    wx = px0 - (win_w - pet_w) // 2
    if not wa:
        return wx, px0 - wx, 0, None
    center = px0 + pet_w / 2
    if center - box_w / 2 - 2 < wa[0]:
        wx = px0                         # 靠左：窗口往右伸
    elif center + box_w / 2 + 2 > wa[2]:
        wx = px0 + pet_w - win_w         # 靠右：窗口往左伸
    else:
        return wx, px0 - wx, 0, None
    return wx, px0 - wx, max(0, wa[0] - wx), min(win_w, wa[2] - wx)


class PetHost:
    """actions：界面那边提供的动作 —— open(page) 打开主界面某一页；start() / pause() 开始 / 暂停刷抖音。"""

    def __init__(self, db, agent, actions: dict | None = None):
        self.db = db
        self.agent = agent
        self.actions = actions or {}
        self.cmds: queue.Queue = queue.Queue()
        self.win = None
        self.thread: threading.Thread | None = None
        self.error = ""
        self.running = False
        self._visible = False

    # ---------- 给界面用（任何线程都可以调用） ----------
    def start(self) -> None:
        from .window import IS_WINDOWS

        if not IS_WINDOWS:
            self.error = "桌宠只能在 Windows 上显示"
            return
        if self.thread and self.thread.is_alive():
            return
        self.thread = threading.Thread(target=self._run, name="pet", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.win:
            self.win.close()

    def send(self, cmd: str, **kw) -> None:
        self.cmds.put((cmd, kw))

    def status(self) -> dict:
        return {"running": self.running, "error": self.error, "visible": bool(self.running and self._visible)}

    # ---------- 线程 ----------
    def _run(self) -> None:
        from . import desk
        from .window import LayeredWindow

        try:
            desk.set_thread_dpi_aware()          # 和别的窗口用同一套真实像素坐标（站到窗口顶上才对得准）
            self.settings = pet_settings(self.db)
            self.sp = Sprites()
            name = self.db.persona().get("name") or "雨雨"
            self.girl = Girl(self.sp, name, ready=lambda a: self.renderer.ready(a),
                             preload=lambda a: self.renderer.preload(a))
            self.girl.chatter = bool(self.settings.get("chatter", True))
            self.girl.walk_enabled = bool(self.settings.get("walk", True))
            self.colors = bubble_colors(self.settings)
            self.win = LayeredWindow(name, self._on_mouse, self._tick)
            self._init_state()
            self.running = True
            self.error = ""
            self._visible = bool(self.settings.get("enabled", True))
            self.win.show(self._visible)
            if self._visible:
                self.girl.greet()
            self.win.loop()
        except Exception as e:  # noqa: BLE001
            log.exception("桌宠启动失败")
            self.error = f"桌宠没能启动：{e}"
        finally:
            self.running = False
            self.win = None

    def _apply_scale(self, v: float) -> None:
        self.user_scale = v
        self.ui = self.win.dpi() / 96.0               # 系统的显示缩放：对话框只跟着它
        self.k = self.ui * v * BASE
        if getattr(self, "renderer", None):
            self.renderer.set_scale(self.k)
        else:
            self.renderer = Renderer(self.sp, self.k)
        self.bh = round(BUBBLE_H * self.ui)
        r = self.renderer
        # 窗口至少和对话框一样宽：桌宠在窗口里水平居中（self.ox），pos 仍然是桌宠画布的左上角
        self.ww = window_width(r.w, self.ui, self.k, self.sp.foot[0])
        self.ox = (self.ww - r.w) // 2
        self._bubble = (None, b"")
        self._frame = (None, b"")

    def _init_state(self) -> None:
        self._apply_scale(float(self.settings.get("size") or 1.0))
        self.last = time.perf_counter()
        self.pressed = self.dragging = False
        self.down_cursor = (0, 0)
        self.down_pos = (0.0, 0.0)
        self.last_cursor_x = 0
        self.drag_vx = 0.0
        self.last_mouse = self.win.cursor()
        self.last_mouse_move = 0.0
        self.last_hour = datetime.now().hour
        self.vx = self.vy = 0.0
        self.poll_at = 0.0
        self.wish_at = 0.0
        self.follow_at = 0.0
        self.fast_until = 0.0            # 窗口正在被拖着走：这之前每一帧都看它在哪
        self.hop = None                  # 正在跳：{t, T, x0, y0, x1, y1, h}
        self.surface = {"kind": "home"}  # 脚下踩着什么：home 家 / win 某个窗口的顶上
        self.cand = (None, 0.0)          # 刚换到的窗口（稳定一会儿再跳过去）
        self.manual = None               # 你刚把她放下时在用的窗口：换窗口之前不跟着走（尊重你放的位置）
        self._bal_busy = False
        self.home = self._load_home()
        self._set_foot(self.home[0], self._home_ground(self.home))

    # ---------- 坐标：pos 是画布左上角；脚底在画布里的 (foot_x*k, bh + foot_y*k) ----------
    def _foot(self) -> tuple[float, float]:
        return (self.pos[0] + self.sp.foot[0] * self.k, self.pos[1] + self.bh + self.sp.foot[1] * self.k)

    def _set_foot(self, fx: float, fy: float) -> None:
        self.pos = [float(fx) - self.sp.foot[0] * self.k, float(fy) - self.bh - self.sp.foot[1] * self.k]

    def _work(self, fx: float, fy: float | None = None):
        """(fx, fy) 那块屏幕除去任务栏的区域（fy 不给：按她现在的高度；还没放好时按鼠标的高度）。"""
        if fy is None:
            pos = getattr(self, "pos", None)
            fy = pos[1] + self.bh + (self.sp.foot[1] - 100) * self.k if pos else self.win.cursor()[1]
        return self.win.work_area(int(fx), int(fy))

    def _taskbar_y(self, fx: float, fy: float | None = None) -> float:
        return self._work(fx, fy)[3] + 2 * self.k

    def _load_home(self) -> tuple[float, float | None]:
        """家在哪（脚的位置）：(x, y)，y 是 None = 站在任务栏上。没设过：任务栏右边。"""
        fx0 = self.sp.foot[0] * self.k
        home = self.settings.get("home")
        cur = self.win.cursor()
        if isinstance(home, (list, tuple)) and len(home) == 2 and isinstance(home[0], (int, float)):
            fx, fy = float(home[0]), (float(home[1]) if isinstance(home[1], (int, float)) else None)
        else:
            x = self.settings.get("x")              # 老版本只记了画布左边（她只能站在任务栏上）
            wl, wt, wr, wb = self.win.work_area(*cur)
            fx = float(x) + fx0 if isinstance(x, (int, float)) else wr - 160 * self.k
            fy = None
        # 上次的位置是在别的显示器摆法下记的：放回离它最近的那块屏幕里
        wl, wt, wr, wb = self.win.work_area(int(fx), int(fy if fy is not None else cur[1]))
        fx = min(max(fx, wl + 60 * self.k), wr - 60 * self.k)
        if fy is not None:
            fy = min(max(fy, wt + self.sp.height * self.k), wb + 2 * self.k)
        return fx, fy

    def _home_ground(self, home=None) -> float:
        fx, fy = home or self.home
        return fy if fy is not None else self._taskbar_y(fx, None if fy is None else fy)

    def _save_home(self) -> None:
        fx, fy = self.home
        self._save(home=[round(fx), None if fy is None else round(fy)], x=round(fx - self.sp.foot[0] * self.k))

    def _ground(self, wa=None) -> float:
        """老接口：站在任务栏上时 pos[1] 是多少。"""
        wa = wa or self._wa()
        return wa[3] - self.bh - self.sp.foot[1] * self.k + 2 * self.k

    def _wa(self):
        return self.win.work_area(int(self.pos[0] + self.sp.foot[0] * self.k),
                                  int(self.pos[1] + self.bh + (self.sp.foot[1] - 100) * self.k))

    def _surface_ground(self) -> float:
        s = self.surface
        if s["kind"] == "win":
            return s["rect"][1] + 2 * self.k
        return self._home_ground()

    def _floor(self) -> tuple[float, float]:
        """脚下能走的左右范围（脚的位置）。"""
        s = self.surface
        if s["kind"] == "win":
            l, _, r, _ = s["rect"]
            return l + EDGE * self.k, r - EDGE * self.k
        fx, fy = self.home
        wl, _, wr, _ = self._work(fx, None if fy is None else fy - 40 * self.k)
        lo, hi = max(wl + EDGE * self.k, fx - HOME_ROAM * self.k), min(wr - EDGE * self.k, fx + HOME_ROAM * self.k)
        return (lo, hi) if hi > lo else (fx, fx)

    def _save(self, **kw) -> None:
        s = pet_settings(self.db)
        s.update(kw)
        self.db.set_json("pet", s)
        self.settings = s

    # ---------- 每帧 ----------
    def _tick(self) -> None:
        self._commands()
        now = time.perf_counter()
        dt = min(0.05, now - self.last)
        self.last = now
        if not self._visible:
            return
        girl = self.girl
        cur = self.win.cursor()
        if cur != self.last_mouse:
            if self.last_mouse_move > 0 and now - self.last_mouse_move > 180:
                girl.on_user_back()  # 主人离开 3 分钟后回来了
            self.last_mouse = cur
            self.last_mouse_move = now
        hour = datetime.now().hour
        if hour != self.last_hour:
            self.last_hour = hour
            girl.on_hour(hour)
        if self.dragging:
            self.pos[0] = self.down_pos[0] + (cur[0] - self.down_cursor[0])
            self.pos[1] = self.down_pos[1] + (cur[1] - self.down_cursor[1])
            vx_now = (cur[0] - self.last_cursor_x) / max(dt, 0.001)
            self.drag_vx = self.drag_vx * 0.75 + vx_now * 0.25
        self.last_cursor_x = cur[0]
        if now >= self.poll_at:
            self.poll_at = now + 0.25
            self._poll()
        if now >= self.follow_at or now < self.fast_until:
            self.follow_at = now + FOLLOW_EVERY
            try:
                self._follow(now)
            except Exception:  # noqa: BLE001 —— 看窗口出错不能让桌宠停下
                log.debug("看前台窗口出错", exc_info=True)
        if self.hop is not None:
            self._step_hop(dt)
        elif girl.falling and not self.dragging:
            self._step_fall(dt)
        elif not self.dragging:
            fx, fy = self._foot()
            ground = self._surface_ground()
            if self.surface["kind"] == "home" and self.home[1] is None and fy < ground - 2:
                self.vx = self.vy = 0.0             # 任务栏挪了、换了屏幕：掉下去站好
                girl.falling = True
                girl.player.hold("struggle")
            else:
                fy = ground
                if girl.walk_to is not None and girl.player.walking:
                    fx += girl.player.velocity() * self.k * dt
                    lo, hi = self._floor()
                    d = girl.player.walking
                    if (d < 0 and fx <= girl.walk_to) or (d > 0 and fx >= girl.walk_to) or fx <= lo or fx >= hi:
                        fx = min(max(fx, lo), hi)
                        girl.arrived()
                self._set_foot(fx, fy)
        fx, _ = self._foot()
        lo, hi = self._floor()
        girl.set_floor(lo, hi, fx, self.k)
        desc = girl.update(dt)
        self._push(desc, girl.bubble(), self._wa())

    def _step_fall(self, dt: float) -> None:
        """被甩出去了：掉到任务栏上（落地的地方就是新家）。"""
        girl = self.girl
        wa = self._wa()
        self.vy += GRAVITY * self.k * dt
        self.pos[1] += self.vy * dt
        self.pos[0] += self.vx * dt
        self.vx *= 0.15 ** dt
        self._clamp_x(wa)
        ground = self._ground(wa)
        if self.pos[1] >= ground:
            self.pos[1] = ground
            self.vx = self.vy = 0.0
            girl.land()
            if self.surface["kind"] == "home":
                self.home = (self._foot()[0], None)
                self._save_home()

    def _step_hop(self, dt: float) -> None:
        h = self.hop
        h["t"] += dt
        u = min(1.0, h["t"] / h["T"])
        x = h["x0"] + (h["x1"] - h["x0"]) * u
        y = h["y0"] + (h["y1"] - h["y0"]) * u - h["h"] * 4 * u * (1 - u)
        self._set_foot(x, y)
        if u >= 1.0:
            self.hop = None
            self.girl.land()

    def _hop_to(self, fx: float, fy: float) -> None:
        x0, y0 = self._foot()
        dist = math.hypot(fx - x0, fy - y0)
        if dist < 6:
            self._set_foot(fx, fy)
            return
        T = min(HOP_T[1], max(HOP_T[0], 0.4 + dist / 2600.0))
        arc = min(260 * self.k, 60 * self.k + 0.18 * abs(fx - x0)) + max(0.0, (y0 - fy)) * 0.15
        self.hop = {"t": 0.0, "T": T, "x0": x0, "y0": y0, "x1": fx, "y1": fy, "h": arc}
        self.girl.start_hop()

    # ---------- 跟着你在用的窗口走 ----------
    def _follow(self, now: float) -> None:
        from . import desk

        if not self.settings.get("follow", True) or self.dragging or self.pressed or self.girl.held:
            return
        if self.girl.falling and self.hop is None:      # 被甩出去正往下掉：落地再说
            return
        s = self.surface
        if s["kind"] == "win":
            rect = desk.window_rect(s["hwnd"])
            if rect is not None and rect != s["rect"]:
                self._window_moved(rect)
        fg = desk.foreground()
        room = self.sp.height * self.k * 0.92
        want = desk.decide(fg, room, max(150 * self.ui, 2 * EDGE * self.k + 40), own={int(self.win.hwnd or 0)})
        if want is None:
            return
        key = want.get("hwnd") or "home"
        if self.manual is not None:                 # 你刚把她放好：换窗口之前不跟着走
            if key == self.manual:
                return
            self.manual = None
        same = (s["kind"] == "win" and key == s.get("hwnd")) or (s["kind"] == "home" and key == "home")
        if same:
            self.cand = (None, 0.0)
            return
        if self.cand[0] != key:
            self.cand = (key, now)
            return
        if now - self.cand[1] < SWITCH_AFTER:
            return
        self.cand = (None, 0.0)
        self._go(want)

    def _go(self, want: dict) -> None:
        """跳到新的地方：某个窗口的顶上，或者回家。"""
        fx, _ = self._foot()
        if want["kind"] == "win":
            l, t, r, _ = want["rect"]
            lo, hi = l + EDGE * self.k, r - EDGE * self.k
            if not (lo <= fx <= hi):
                # 跳到离她近的那一头往里一点
                inward = min((hi - lo) * 0.3, 160 * self.k)
                fx = lo + self.girl.rnd.uniform(0, inward) if abs(fx - lo) < abs(fx - hi) else hi - self.girl.rnd.uniform(0, inward)
            self.surface = {"kind": "win", "hwnd": want["hwnd"], "rect": tuple(want["rect"])}
            ty = t + 2 * self.k
        else:
            self.surface = {"kind": "home"}
            fx = self.home[0]
            ty = self._home_ground()
        self._hop_to(fx, ty)

    def _window_moved(self, rect) -> None:
        """她站着的那个窗口被挪了 / 改了大小：跟着挪（站在原来的相对位置），正在跳过去的改落点。"""
        old = self.surface["rect"]
        self.surface = {**self.surface, "rect": tuple(rect)}
        self.fast_until = time.perf_counter() + 1.0
        moved = (rect[2] - rect[0]) == (old[2] - old[0])           # 宽度没变：是挪了位置
        dx = rect[0] - old[0] if moved else 0
        lo, hi = rect[0] + EDGE * self.k, rect[2] - EDGE * self.k
        if self.hop is not None:
            self.hop["x1"] = min(max(self.hop["x1"] + dx, lo), hi)
            self.hop["y1"] = rect[1] + 2 * self.k
            return
        if self.dragging or self.girl.falling:
            return
        fx, _ = self._foot()
        fx = min(max(fx + dx, lo), hi)
        if self.girl.walk_to is not None:
            self.girl.walk_to = min(max(self.girl.walk_to + dx, lo), hi)
        self._set_foot(fx, rect[1] + 2 * self.k)

    def _push(self, desc, text: str, wa=None) -> None:
        r = self.renderer
        wx, px, lo, hi = place_window(self.pos[0], r.w, self.ww, BUBBLE_W * self.ui, wa if text else None)
        key = (desc, text, px, lo, hi)
        if self._frame[0] != key:
            self._frame = (key, compose_frame(self, desc, text, px, lo, hi))
        self.win.push_raw(self._frame[1], self.ww, r.h + self.bh, wx, round(self.pos[1]), key=key)

    def _clamp_x(self, wa) -> bool:
        fx = self.sp.foot[0] * self.k
        lo, hi = wa[0] - fx + 60 * self.k, wa[2] - fx - 60 * self.k
        if self.pos[0] < lo:
            self.pos[0] = lo
            return True
        if self.pos[0] > hi:
            self.pos[0] = hi
            return True
        return False

    def _poll(self) -> None:
        """看看她在抖音上正在做什么。"""
        girl = self.girl
        try:
            st = self.agent.status()
        except Exception:  # noqa: BLE001
            st = {}
        mode = ""
        sync = self.settings.get("sync", True)
        if sync:
            act, state = st.get("activity") or "", st.get("state") or ""
            if act == "publish" or (act in ("watch", "inbox") and state == "running"):
                mode = act
            elif state in ("resting", "outside", "budget_done"):
                mode = "rest"
        girl.set_mode(mode)
        for ev in bus.drain():
            if sync or ev["kind"] in ("publish_wish", "attention"):
                girl.on_event(ev)
        now = time.time()
        if now >= self.wish_at:
            self.wish_at = now + 10
            try:
                girl.wish = any(d["status"] == "wish" for d in self.db.drafts(include_done=False, limit=10))
            except Exception:  # noqa: BLE001
                pass

    def _commands(self) -> None:
        while True:
            try:
                cmd, kw = self.cmds.get_nowait()
            except queue.Empty:
                return
            if cmd == "settings":
                old = self.settings
                self.settings = pet_settings(self.db)
                self.girl.chatter = bool(self.settings.get("chatter", True))
                self.girl.walk_enabled = bool(self.settings.get("walk", True))
                self.colors = bubble_colors(self.settings)
                self._bubble = (None, b"")
                if float(self.settings.get("size") or 1) != float(old.get("size") or 1):
                    self._set_size(float(self.settings.get("size") or 1))
                if not self.settings.get("follow", True) and self.surface["kind"] == "win":
                    self._go({"kind": "home"})
                vis = bool(self.settings.get("enabled", True))
                if vis != self._visible:
                    self._visible = vis
                    self.win.show(vis)
                    if vis:
                        self.girl.greet()
            elif cmd == "say":
                self.girl.say(kw.get("text", ""), kw.get("dur"), force=True)
            elif cmd == "act":
                self._menu_action(kw.get("id", 0))
            elif cmd == "name":
                self.girl.name = self.db.persona().get("name") or "雨雨"

    def _set_size(self, v: float) -> None:
        fx, fy = self._foot()
        self._apply_scale(v)
        self._set_foot(fx, fy)

    # ---------- 鼠标 ----------
    def _on_mouse(self, msg: int) -> None:
        from .window import WM_CAPTURECHANGED, WM_LBUTTONDBLCLK, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE, WM_RBUTTONUP

        girl = self.girl
        cur = self.win.cursor()
        if msg == WM_LBUTTONDOWN:
            self.pressed, self.dragging = True, False
            self.down_cursor, self.down_pos = cur, (self.pos[0], self.pos[1])
            self.win.capture(True)
        elif msg == WM_MOUSEMOVE:
            if not self.pressed or self.dragging:
                return
            if abs(cur[0] - self.down_cursor[0]) + abs(cur[1] - self.down_cursor[1]) > 6 * self.k:
                self.dragging = True
                self.hop = None
                self.drag_vx = 0.0
                self.last_cursor_x = cur[0]
                girl.start_drag()
        elif msg == WM_LBUTTONUP:
            if self.dragging:
                self._end_drag()
            elif self.pressed:
                on_bubble = cur[1] - self.pos[1] < self.bh
                if on_bubble and not girl.wish:
                    girl.hush()
                else:
                    show = self._balance_wanted()
                    if girl.on_click(quiet=show) == "drafts":
                        self._open("drafts")
                    elif show:
                        self._show_balance()
            self.pressed = False
            self.win.capture(False)
        elif msg == WM_LBUTTONDBLCLK:
            self._open("dashboard")
        elif msg == WM_RBUTTONUP and not self.dragging:
            self._menu()
        elif msg == WM_CAPTURECHANGED and self.dragging:
            self._end_drag()

    def _end_drag(self) -> None:
        """松手：甩出去的掉到任务栏上；轻轻放下的就待在那儿（那就是她的新家）。"""
        self.dragging = self.pressed = False
        girl = self.girl
        fx, fy = self._foot()
        if abs(self.drag_vx) > THROW_V * self.ui:
            self.vx = max(-1800.0, min(1800.0, self.drag_vx * 0.8))
            self.vy = 0.0
            self.surface = {"kind": "home"}
            self.home = (fx, None)
            girl.end_drag(True)
            self.manual = self._fg_key()
            return
        self.vx = self.vy = 0.0
        snap = SNAP * self.ui
        s = self.surface
        if s["kind"] == "win" and abs(fy - (s["rect"][1] + 2 * self.k)) <= snap and s["rect"][0] <= fx <= s["rect"][2]:
            self._set_foot(fx, s["rect"][1] + 2 * self.k)        # 放回她站的那个窗口顶上：接着跟着窗口走
            girl.end_drag(False)
            return
        tb = self._taskbar_y(fx, fy)
        if abs(fy - tb) <= snap or fy > tb:
            self.home = (fx, None)                                # 放在任务栏上
            self._set_foot(fx, tb)
        else:
            self.home = (fx, fy)                                  # 放在桌面上任意一个地方
        self.surface = {"kind": "home"}
        self.manual = self._fg_key()
        girl.end_drag(False)
        self._save_home()

    def _fg_key(self):
        from . import desk
        fg = desk.foreground()
        want = desk.decide(fg, 0, 0, own={int(self.win.hwnd or 0)}) if fg else None
        return (want or {}).get("hwnd") or "home"

    # ---------- 单击：报 DeepSeek 余额 ----------
    def _balance_wanted(self) -> bool:
        from ..llm import balance
        try:
            return balance.wanted(self.db)
        except Exception:  # noqa: BLE001
            return False

    def _show_balance(self) -> None:
        """单击她：说一下 DeepSeek（插件版：DeepSeek Harness）的余额。查余额要联网，放到后台线程里，查到了再说。"""
        from ..llm import balance
        hit = balance.cached_line()
        if hit:
            self.girl.say(hit, 6, force=True)
            return
        if self._bal_busy:
            return
        self._bal_busy = True
        self.girl.say("我看看余额还剩多少～", 3, force=True)

        def work():
            try:
                text = balance.line(self.db)
            except Exception as e:  # noqa: BLE001
                log.warning("查余额出错：%s", e)
                text = "余额没查到，等一下再点我试试～"
            finally:
                self._bal_busy = False
            self.send("say", text=text, dur=7)

        threading.Thread(target=work, name="pet-balance", daemon=True).start()

    def _open(self, page: str) -> None:
        fn = self.actions.get("open")
        if fn:
            try:
                fn(page)
            except Exception:  # noqa: BLE001
                log.exception("打开主界面失败")

    def menu_items(self, running: bool) -> list:
        name = self.girl.name
        s = self.settings
        acts = [(60 + i, self.sp.label(a)) for i, a in enumerate(self.sp.ids("random"))]
        return [
            (1, f"摸摸{name}的头"),
            ("做个动作", acts),
            (2, "走一走", False, bool(self.girl.player.can_walk())),
            (3, "回家（回到你放她的地方）"),
            ("-",),
            (20, "打开控制面板"),
            (21, "让她休息一下" if running else "开始刷抖音"),
            (22, "看看她想发的作品", False, bool(self.girl.wish)),
            ("-",),
            ("大小", [(30 + i, label, abs(v - float(s.get("size") or 1)) < 0.01) for i, (v, label) in enumerate(SIZES)]),
            (44, "跟着我在用的窗口走", bool(s.get("follow", True))),
            (46, "自己走来走去", bool(s.get("walk", True))),
            (40, "和主人聊天", bool(s.get("chatter", True))),
            (42, "同步她在抖音上做的事", bool(s.get("sync", True))),
            ("-",),
            (50, "隐藏桌宠（可在控制面板“桌宠”里重新打开）"),
        ]

    def _menu(self) -> None:
        try:
            st = self.agent.status() or {}
        except Exception:  # noqa: BLE001
            st = {}
        cmd = self.win.menu(self.menu_items(bool(st.get("running"))))
        if cmd:
            self._menu_action(cmd)

    def _menu_action(self, cmd: int) -> None:
        girl = self.girl
        free = not (self.dragging or girl.held or girl.falling)
        rand = self.sp.ids("random")
        if cmd == 1 and free:
            girl.player.play("pat")
            girl.say("嘿嘿～")
        elif cmd == 2 and free:
            girl.start_walk()
        elif cmd == 3 and free:
            self.manual = None
            self._go({"kind": "home"})
            self.manual = self._fg_key()
        elif 60 <= cmd < 60 + len(rand) and free:
            girl.random_action(rand[cmd - 60])
        elif cmd == 20:
            self._open("dashboard")
        elif cmd == 21:
            running = bool((self.agent.status() or {}).get("running"))
            fn = self.actions.get("pause" if running else "start")
            r = fn() if fn else None
            if isinstance(r, dict) and not r.get("ok"):
                girl.say(str(r.get("error") or "没能开始")[:40], 4, force=True)
            else:
                girl.say("好哒，休息一下～" if running else "先回完消息，再开始刷抖音！")
        elif cmd == 22:
            self._open("drafts")
        elif 30 <= cmd < 30 + len(SIZES):
            v = SIZES[cmd - 30][0]
            self._save(size=v)
            self._set_size(v)
        elif cmd == 40:
            self._save(chatter=not self.settings.get("chatter", True))
            girl.chatter = bool(self.settings["chatter"])
        elif cmd == 42:
            self._save(sync=not self.settings.get("sync", True))
        elif cmd == 44:
            self._save(follow=not self.settings.get("follow", True))
            if not self.settings["follow"] and self.surface["kind"] == "win":
                self._go({"kind": "home"})
        elif cmd == 46:
            self._save(walk=not self.settings.get("walk", True))
            girl.walk_enabled = bool(self.settings["walk"])
            if not girl.walk_enabled and girl.walk_to is not None:
                girl.arrived()
        elif cmd == 50:
            self._save(enabled=False)
            self._visible = False
            self.win.show(False)
