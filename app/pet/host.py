"""桌宠的总控：在自己的线程里开透明窗口，放精灵图动画，处理鼠标（单击摸头、按住拖动挣扎、右键菜单），
站在任务栏上，松手后掉下来；每隔一会儿看看她在抖音上做什么，冒一句话、随机动作也跟着偏向（刷视频时多玩电脑……）。

形象固定是“桌宠动作”里那个小女孩（app/pet/sprites），不支持换形象。
"""
from __future__ import annotations

import logging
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
BASE = 0.8          # “中”号、100% 缩放时，精灵图画布按 0.8 倍显示（人物大约 270 像素高）
BUBBLE_H = 118      # 画布上方留给对话框的高度（画布像素）
GRAVITY = 2400.0


def pet_settings(db) -> dict:
    s = dict(defaults.DEFAULT_PET)
    s.update(db.get_json("pet", {}) or {})
    return s


def bubble_colors(s: dict) -> tuple:
    d = defaults.DEFAULT_PET
    return tuple(str(s.get(k) or d[k]) for k in ("bubble_bg", "bubble_border", "bubble_text"))


def draw_bubble(text: str, w: int, h: int, k: float, colors: tuple) -> Image.Image:
    """对话框：圆角框 + 指向下方头顶的小尾巴，字太多就缩小字号。"""
    from ..publish import fonts

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if not text:
        return img
    bg, border, fg = colors
    d = ImageDraw.Draw(img)
    pad, tail = 10 * k, 12 * k
    max_w = w - 2 * pad - 8 * k
    size = int(17 * k)
    while True:
        lines = fonts.wrap(text, size, max_w)
        lh = size * 1.3
        if len(lines) * lh + 2 * pad + tail <= h or size <= 10 * k:
            break
        size -= 1
    lines = lines[: max(1, int((h - 2 * pad - tail) // lh))]
    tw = max(fonts.text_width(s, size) for s in lines)
    bw, bh = tw + 2 * pad, len(lines) * lh + 2 * pad - (lh - size)
    x0 = max(2.0, (w - bw) / 2)
    y1 = h - tail - 2
    y0 = y1 - bh
    r = min(14 * k, bh / 2)
    lw = max(2, round(2 * k))
    d.rounded_rectangle([x0, y0, x0 + bw, y1], radius=r, fill=bg, outline=border, width=lw)
    cx = w / 2
    d.polygon([(cx - 8 * k, y1 - lw), (cx + 8 * k, y1 - lw), (cx + 2 * k, h - 2)], fill=bg)
    d.line([(cx - 8 * k, y1 - lw / 2), (cx + 2 * k, h - 2), (cx + 8 * k, y1 - lw / 2)], fill=border, width=lw)
    y = y0 + pad
    for s in lines:
        fonts.draw_text(d, (cx - fonts.text_width(s, size) / 2, y), s, size, fg)
        y += lh
    return img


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
        from .window import LayeredWindow

        try:
            self.settings = pet_settings(self.db)
            self.sp = Sprites()
            name = self.db.persona().get("name") or "雨雨"
            self.girl = Girl(self.sp, name, ready=lambda a: self.renderer.ready(a),
                             preload=lambda a: self.renderer.preload(a))
            self.girl.chatter = bool(self.settings.get("chatter", True))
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
        self.k = self.win.dpi() / 96.0 * v * BASE
        if getattr(self, "renderer", None):
            self.renderer.set_scale(self.k)
        else:
            self.renderer = Renderer(self.sp, self.k)
        self.bh = round(BUBBLE_H * self.k)
        self._bubble = (None, b"")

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
        wl, wt, wr, wb = self.win.work_area(*self.last_mouse)
        x = self.settings.get("x")
        fx = self.sp.foot[0] * self.k
        if x is None or not isinstance(x, (int, float)):
            x = wr - fx - 160 * self.k
        else:
            # 上次的位置是在别的显示器摆法下记的：放回离它最近的那块屏幕里
            wl, wt, wr, wb = self.win.work_area(int(x + fx), int((wt + wb) / 2))
            x = min(max(float(x), wl - fx + 60 * self.k), wr - fx - 60 * self.k)
        self.pos = [float(x), self._ground((wl, wt, wr, wb))]

    # 窗口左上角 = pos；脚底在窗口里的位置 = (foot_x*k, bh + foot_y*k)
    def _ground(self, wa) -> float:
        return wa[3] - self.bh - self.sp.foot[1] * self.k + 2 * self.k

    def _wa(self):
        return self.win.work_area(int(self.pos[0] + self.sp.foot[0] * self.k),
                                  int(self.pos[1] + self.bh + (self.sp.foot[1] - 100) * self.k))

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
        wa = self._wa()
        ground = self._ground(wa)
        if girl.falling:
            self.vy += GRAVITY * self.k * dt
            self.pos[1] += self.vy * dt
            self.pos[0] += self.vx * dt
            self.vx *= 0.15 ** dt
            self._clamp_x(wa)
            if self.pos[1] >= ground:
                self.pos[1] = ground
                self.vx = self.vy = 0.0
                girl.land()
        elif not self.dragging:
            if self.pos[1] < ground - 2:     # 任务栏挪了、换了屏幕：掉下去站好
                self.vx = self.vy = 0.0
                girl.falling = True
                girl.player.hold("struggle")
            else:
                self.pos[1] = ground
        desc = girl.update(dt)
        self._push(desc, girl.bubble())

    def _push(self, desc, text: str) -> None:
        r = self.renderer
        if self._bubble[0] != text:
            img = draw_bubble(text, r.w, self.bh, self.k, self.colors)
            self._bubble = (text, to_bgra(img))
        try:
            body = r.bytes(desc)
        except Exception:  # noqa: BLE001 —— 某一帧解不开（文件坏了）：退回站立
            log.exception("桌宠帧读取失败")
            body = r.bytes(("stand", 0))
        self.win.push_raw(self._bubble[1] + body, r.w, r.h + self.bh, round(self.pos[0]), round(self.pos[1]),
                          key=(desc, text))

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
                self.colors = bubble_colors(self.settings)
                self._bubble = (None, b"")
                if float(self.settings.get("size") or 1) != float(old.get("size") or 1):
                    self._set_size(float(self.settings.get("size") or 1))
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
        fx = self.pos[0] + self.sp.foot[0] * self.k
        fy = self.pos[1] + self.bh + self.sp.foot[1] * self.k
        self._apply_scale(v)
        self.pos = [fx - self.sp.foot[0] * self.k, fy - self.bh - self.sp.foot[1] * self.k]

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
                elif girl.on_click() == "drafts":
                    self._open("drafts")
            self.pressed = False
            self.win.capture(False)
        elif msg == WM_LBUTTONDBLCLK:
            self._open("dashboard")
        elif msg == WM_RBUTTONUP and not self.dragging:
            self._menu()
        elif msg == WM_CAPTURECHANGED and self.dragging:
            self._end_drag()

    def _end_drag(self) -> None:
        self.dragging = self.pressed = False
        self.vx = max(-1800.0, min(1800.0, self.drag_vx * 0.8))
        self.vy = 0.0
        self.girl.end_drag(self._ground(self._wa()) - self.pos[1] > 4 * self.k)
        self._save(x=round(self.pos[0]))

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
            ("-",),
            (20, "打开控制面板"),
            (21, "让她休息一下" if running else "开始刷抖音"),
            (22, "看看她想发的作品", False, bool(self.girl.wish)),
            ("-",),
            ("大小", [(30 + i, label, abs(v - float(s.get("size") or 1)) < 0.01) for i, (v, label) in enumerate(SIZES)]),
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
        elif cmd == 50:
            self._save(enabled=False)
            self._visible = False
            self.win.show(False)
