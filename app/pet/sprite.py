"""桌宠的精灵图和播放器。

sprites/ 里每个动作一张透明背景的精灵图（WebP）+ manifest.json（由 tools/pet_sprites 从“桌宠动作”的绿幕视频生成）。
发布出去的包里没有精灵图本身，只有压缩包 sprites/packed/（小视频，见 unpack.py），装好后解开再用：
- stand 站立：平时一直循环；
- pat 摸头：鼠标单击她时；
- struggle 挣扎：鼠标按住拖动时（先放一遍开头，再循环中间那段，松手落地后淡回站立）；
- balloon 吹气球 / cat 逗猫 / sleep 呼呼大睡 / wave 挥手 / listen 听语音 / computer 玩电脑：待机时她自己随机做；
- walk 左右走动：待机时在脚下（任务栏、窗口顶上）走来走去，原地走的帧 + 窗口按 plan.dx 挪位置（见 tools/pet_sprites/make_walk.py）。
每个动作的播放方案写在 manifest 的 plan 里：正放区间、倒放回站立，以及哪些帧能和站立直接切换（enter / exit / jump，
tools/pet_sprites/transitions.py 算的）。动作之间不用叠化（两个半透明的人叠在一起，12 帧/秒下看着一卡一卡的）：
姿势对得上就直接切；对不上就放一段“转场”——先压扁一下、冒几颗小星星、再弹起来变成新的姿势，按窗口刷新的速度放，很顺。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from PIL import Image

SPRITE_DIR = Path(__file__).with_name("sprites")
IDLE = "stand"
WALK = "walk"           # 左右走动：plan 里 left / right 两段循环、turn 往右掉头（正放）、core 原地转身（倒放 = 往左掉头）


class Sprites:
    """读精灵图：一张图解开后切成一帧一帧（只是人物所在的那一块）。不缓存（缓存在 Renderer 里，按屏幕大小存）。
    folder 放 manifest.json；精灵图本身在 sheets（不给就自己找：folder 里有就用，没有就用解开的压缩包，见 unpack.resolve）。"""

    def __init__(self, folder: Path = SPRITE_DIR, sheets: Path | None = None):
        self.folder = Path(folder)
        self.m = json.loads((self.folder / "manifest.json").read_text("utf-8"))
        if sheets is None:
            from .unpack import resolve
            sheets = resolve(self.folder, self.m)
        self.sheets = Path(sheets)
        self.fps = int(self.m.get("fps") or 12)
        self.size = tuple(self.m.get("canvas") or (400, 400))
        self.foot = tuple(self.m.get("foot") or (self.size[0] // 2, self.size[1] - 20))
        self.height = int(self.m.get("height") or self.size[1])
        self._last: tuple[str, list] | None = None

    @property
    def actions(self) -> dict:
        return self.m["actions"]

    def ids(self, role: str | None = None) -> list[str]:
        return [k for k, v in self.actions.items() if role is None or v.get("role") == role]

    def label(self, aid: str) -> str:
        return self.actions[aid].get("label") or aid

    def plan(self, aid: str) -> dict:
        return self.actions[aid].get("plan") or {}

    def count(self, aid: str) -> int:
        return int(self.actions[aid]["frames"])

    def cells(self, aid: str):
        """一帧一帧地给出人物那一块（生成器：整张图只解开一次，不会同时多存一份所有帧）。"""
        e = self.actions[aid]
        w, h = e["cell"]
        cols = e["cols"]
        with Image.open(self.sheets / e["file"]) as sheet:
            sheet.load()
            if sheet.mode != "RGBA":
                sheet = sheet.convert("RGBA")
            for i in range(e["frames"]):
                yield sheet.crop(((i % cols) * w, (i // cols) * h, (i % cols) * w + w, (i // cols) * h + h))

    def load(self, aid: str) -> list:
        return list(self.cells(aid))

    def frame(self, aid: str, i: int) -> Image.Image:
        """第 i 帧放在完整画布上（RGBA）。表情包、配音图用；记住最近解开的一个动作。"""
        if not self._last or self._last[0] != aid:
            self._last = (aid, self.load(aid))
        e = self.actions[aid]
        i = max(0, min(int(i), e["frames"] - 1))
        canvas = Image.new("RGBA", self.size, (0, 0, 0, 0))
        canvas.paste(self._last[1][i], tuple(e["offset"]))
        return canvas


# ---------- 播放方案 → 一帧一帧 ----------
POP_SEC = 0.34          # 一次转场多长（秒）
POP_STEPS = 20          # 转场分成多少步画（约 60 次/秒，和窗口刷新一样顺）
POP_SPLIT = 0.4         # 前 40% 压扁旧姿势，后面弹起新姿势


def timeline(sp: Sprites, aid: str, from_desc=None) -> tuple[list, int]:
    """一次性动作的帧序列，和做完以后站立从第几帧接着循环。

    每一项是 (动作, 帧号)，或者 ("pop", 从哪一帧, 到哪一帧) —— 一段转场。
    from_desc：现在正显示的那一帧（站立的第几帧，或者正在做的别的动作）；姿势对不上就先放一段转场再开始。"""
    p = sp.plan(aid)
    n = sp.count(aid)
    start, end = int(p.get("start", 0)), int(p.get("end", n - 1))
    seq: list = []
    if from_desc is not None and not (from_desc[0] == IDLE and from_desc[1] in (p.get("enter") or [])):
        seq.append(("pop", tuple(from_desc), (aid, start)))
    seq += [(aid, i) for i in range(start, end + 1)]
    last = (aid, end)
    back = p.get("back")
    if back:
        a, b = int(back[0]), int(back[1])
        if not p.get("jump"):
            seq.append(("pop", last, (aid, a)))
        seq += [(aid, i) for i in range(a, b - 1, -1)]
        last = (aid, b)
    ex = p.get("exit")
    if ex is None:
        seq.append(("pop", last, (IDLE, 0)))
        return seq, 0
    return seq, int(ex)


class Player:
    """在站立循环、一次性动作、按住时的循环之间切换。step(dt) 返回当前该显示的帧。"""

    def __init__(self, sp: Sprites, ready=None, preload=None):
        self.sp = sp
        self.ready = ready or (lambda aid: True)       # 这个动作的帧准备好了没有（没好就先接着站着，好了再开始）
        self.preload = preload or (lambda aid: None)
        self.cur = IDLE
        self.seq: list = []
        self.pos = 0
        self.idle_i = 0
        self.acc = 0.0
        self.fx_t = 0.0                 # 正在放的转场放了多久
        self.holding = False
        self._hold_loop: tuple[int, int] | None = None
        self.loop_i = 0
        self.resume = 0                 # 动作做完，站立从第几帧接着循环（和动作最后一帧对得上的那帧）
        self.pending = ""               # 等站立放到对得上的帧再开始的动作
        self.pending_wait = 0
        self._waiting = False
        self.walking = 0                # 正在走路：-1 往左 / 1 往右 / 0 没在走
        self._still_from = -1           # seq 里从这一项起是原地转身（倒放），不挪位置（-1：没有）

    @property
    def busy(self) -> bool:
        return self.cur != IDLE or bool(self.pending)

    def shown(self):
        """现在画面上是哪一帧（转场时算它要变成的那一帧）。"""
        d = self.current()
        return d[2] if d[0] == "pop" else d

    def play(self, aid: str, wait: bool = False) -> None:
        """做一个动作。wait=True（自己随机做的、不着急的）：站立放到姿势对得上的那几帧再直接切进去，
        最多等一圈；不等的（被点了）姿势对不上就用转场。"""
        self.preload(aid)
        if wait and self.cur == IDLE and not self.holding:
            enter = self.sp.plan(aid).get("enter") or []
            if enter and self.idle_i not in enter:
                self.pending, self.pending_wait = aid, 0
                return
        self._start(aid, self.shown())

    def can_walk(self) -> bool:
        return WALK in self.sp.actions

    def walk(self, d: int) -> None:
        """往左（d < 0）/ 往右走：循环走路的那一段，窗口由外面按 velocity() 挪。
        从站立开始先转场（站立是正面，走路是侧面）；正在往反方向走：先把这一步走完，再掉头。"""
        if not self.can_walk():
            return
        d = -1 if d < 0 else 1
        p = self.sp.plan(WALK)
        loop = tuple(int(v) for v in (p["left"] if d < 0 else p["right"]))
        if self.cur == WALK and self.holding and self.walking == d:
            return
        self.preload(WALK)
        still = -1
        if self.cur == WALK and self.holding and self.walking == -d and self.pos >= len(self.seq):
            a, b = self._hold_loop
            rest = [(WALK, i) for i in range(self.loop_i + 1, b + 1)]        # 这一圈走完（姿势接得上）
            if d > 0:
                t0, t1 = (int(v) for v in p["turn"])
                seq = rest + [(WALK, i) for i in range(t0, t1 + 1)]           # 视频里就是这么转过来的
            else:
                c0, c1 = (int(v) for v in p.get("core") or p["turn"])
                seq = rest + [(WALK, i) for i in range(c1, c0 - 1, -1)]       # 原地转身倒着放 = 往另一边转
                still = len(rest)
        else:
            seq = [("pop", self.shown(), (WALK, loop[0]))]
        self.pending = ""
        self.cur, self.holding, self.walking = WALK, True, d
        self.seq, self.pos, self.fx_t, self.acc = seq, 0, 0.0, 0.0
        self._still_from = still
        self._hold_loop = loop
        self.loop_i = loop[0]

    def velocity(self) -> float:
        """现在显示的这一帧走路该挪多快（画布像素 / 秒，往右为正）。转场、没解开、倒放转身时是 0。"""
        if self.cur != WALK or not self.walking or not self.ready(WALK):
            return 0.0
        d = self.current()
        if d[0] != WALK:
            return 0.0
        if 0 <= self._still_from <= self.pos < len(self.seq):
            return 0.0
        dx = self.sp.plan(WALK).get("dx") or []
        i = int(d[1])
        return float(dx[i]) * self.sp.fps if 0 <= i < len(dx) else 0.0

    def _start(self, aid: str, from_desc) -> None:
        self.pending = ""
        self.walking = 0
        seq, resume = timeline(self.sp, aid, from_desc)
        self.cur, self.seq, self.pos, self.holding, self.resume = aid, seq, 0, False, resume
        self.fx_t = 0.0
        self.acc = 0.0

    def hold(self, aid: str) -> None:
        """按住拖动：先放开头，再循环 plan.loop。"""
        self.preload(aid)
        p = self.sp.plan(aid)
        a, b = p.get("intro", [0, 0])
        frm = self.shown()
        self.pending = ""
        self.walking = 0
        self.cur, self.holding = aid, True
        self.seq = [] if (frm[0] == IDLE and frm[1] in (p.get("enter") or [])) else [("pop", frm, (aid, int(a)))]
        self.seq += [(aid, i) for i in range(int(a), int(b) + 1)]
        self.pos = 0
        self.fx_t = 0.0
        self.acc = 0.0
        self._hold_loop = tuple(p.get("loop", [0, self.sp.count(aid) - 1]))
        self.loop_i = self._hold_loop[0]

    def release(self) -> None:
        """松手并且落地了：转场回站立。"""
        if not self.holding:
            return
        last = self.shown()
        self.seq = [("pop", last, (IDLE, 0))]
        self.pos = 0
        self.fx_t = 0.0
        self.resume = 0
        self.holding = False
        self.walking = 0

    def stop(self) -> None:
        self.cur, self.seq, self.pos, self.holding, self.pending = IDLE, [], 0, False, ""
        self.walking = 0
        self.idle_i = 0
        self.fx_t = 0.0

    def current(self):
        if self.cur == IDLE or not self.ready(self.cur):
            return (IDLE, self.idle_i)
        if self.pos < len(self.seq):
            it = self.seq[self.pos]
            if it[0] == "pop":
                q = min(POP_STEPS, int(self.fx_t / POP_SEC * POP_STEPS))
                return ("pop", it[1], it[2], q)
            return it
        if self.holding and self._hold_loop:
            return (self.cur, self.loop_i)
        return (IDLE, self.idle_i)

    def _in_pop(self) -> bool:
        return (self.cur != IDLE and self.ready(self.cur) and self.pos < len(self.seq)
                and self.seq[self.pos][0] == "pop")

    def step(self, dt: float):
        if self._in_pop():
            # 转场按时间放（窗口每次刷新都往前走一点），不按 12 帧/秒
            self.fx_t += dt
            if self.fx_t >= POP_SEC:
                self.fx_t = 0.0
                self.acc = 0.0
                self._next_item()
            return self.current()
        self.acc += dt
        frame_t = 1.0 / self.sp.fps
        while self.acc >= frame_t:
            self.acc -= frame_t
            self._advance()
            if self._in_pop():
                self.acc = 0.0
                break
        return self.current()

    def _next_item(self) -> None:
        self.pos += 1
        if self.pos < len(self.seq) or self.holding:
            return
        self.cur, self.seq, self.pos = IDLE, [], 0
        self.idle_i = self.resume

    def _advance(self) -> None:
        if self.cur != IDLE and not self.ready(self.cur):
            self._waiting = True                        # 帧还没解开：先接着站着
        elif self._waiting:
            self._waiting = False                       # 刚准备好：这一拍先显示第一帧，不跳过
            return
        if self.pending and self.cur == IDLE:
            # 正显示的这一帧站立和动作第一帧对得上（或者等了一整圈）：下一拍直接切进去
            self.pending_wait += 1
            enter = self.sp.plan(self.pending).get("enter") or []
            if (self.idle_i in enter and self.ready(self.pending)) or self.pending_wait > 2 * self.sp.count(IDLE):
                self._start(self.pending, (IDLE, self.idle_i))
                return
        if self.cur == IDLE or not self.ready(self.cur):
            a, b = self.sp.plan(IDLE).get("loop", [0, self.sp.count(IDLE) - 1])
            self.idle_i = a if self.idle_i >= b else self.idle_i + 1
            return
        if self.pos < len(self.seq):
            self._next_item()
            return
        if self.holding and self._hold_loop:
            a, b = self._hold_loop
            self.loop_i = a if self.loop_i >= b else self.loop_i + 1


# ---------- 画到窗口上 ----------
def to_bgra(img: Image.Image) -> bytes:
    """RGBA → 预乘透明度的 BGRA（分层窗口要的格式）。"""
    r, g, b, a = img.convert("RGBa").split()
    return Image.merge("RGBA", (b, g, r, a)).tobytes()


def _bgra_array(img: Image.Image):
    import numpy as np
    r, g, b, a = img.convert("RGBa").split()
    return np.asarray(Image.merge("RGBA", (b, g, r, a)))


class Renderer:
    """把每个动作的帧按屏幕大小缩放好、转成窗口要的格式存着（只存人物那一块），显示时贴到整张画布上。

    站立、摸头、挣扎一直留着（随时要用）；随机动作要做之前在后台解开，做完换下一个时丢掉，内存不会越用越多。"""

    RESIDENT = (IDLE, "pat", "struggle", WALK)
    _DECODE = threading.Lock()       # 一次只解开一张图，内存峰值不叠加

    def __init__(self, sp: Sprites, scale: float):
        self.sp = sp
        self._lock = threading.Lock()
        self._acts: dict = {}
        self._loading: set = set()
        self._gen = 0
        self.set_scale(scale)

    def set_scale(self, scale: float) -> None:
        import numpy as np
        with self._lock:
            self._gen += 1
            self._acts = {}
            self._loading = set()
        self.scale = scale
        self.w = max(1, round(self.sp.size[0] * scale))
        self.h = max(1, round(self.sp.size[1] * scale))
        # 存的帧最大只到原图大小（再大也只是放大，清晰度不会更好），显示时再整张放大：内存不随“特大”号翻几倍
        self.store = min(scale, 1.0)
        self.sw = max(1, round(self.sp.size[0] * self.store))
        self.sh = max(1, round(self.sp.size[1] * self.store))
        self._blank = np.zeros((self.sh, self.sw, 4), np.uint8)
        self._memo = (None, b"")
        self._build(IDLE, self._gen)            # 站立马上要显示：直接在这里解开
        for aid in self.RESIDENT[1:]:
            if aid in self.sp.actions:          # 老的精灵图里没有走路
                self.preload(aid)

    def ready(self, aid: str) -> bool:
        return aid in self._acts

    def preload(self, aid: str) -> None:
        with self._lock:
            if aid in self._acts or aid in self._loading:
                return
            self._loading.add(aid)
            if aid not in self.RESIDENT:      # 别的随机动作用完了：丢掉
                for k in [k for k in self._acts if k not in self.RESIDENT]:
                    self._acts.pop(k)
        threading.Thread(target=self._build, args=(aid, self._gen), daemon=True, name="pet-sprite").start()

    def _build(self, aid: str, gen: int) -> None:
        try:
            e = self.sp.actions[aid]
            k = self.store
            ox, oy = round(e["offset"][0] * k), round(e["offset"][1] * k)
            frames = []
            with self._DECODE:
                if gen != self._gen:
                    return
                cells = self.sp.cells(aid)
                frames = [self._scale_cell(c, k) for c in cells]
            with self._lock:
                if gen == self._gen:
                    self._acts[aid] = (frames, ox, oy)
        finally:
            with self._lock:
                self._loading.discard(aid)

    @staticmethod
    def _scale_cell(cell, k):
        w, h = max(1, round(cell.width * k)), max(1, round(cell.height * k))
        im = cell.convert("RGBa").resize((w, h), Image.LANCZOS).convert("RGBA") if k != 1 else cell
        return _bgra_array(im)

    def _canvas(self, key):
        aid, i = key
        got = self._acts.get(aid) or self._acts.get(IDLE)
        if aid not in self._acts:
            i = 0
        frames, ox, oy = got
        f = frames[max(0, min(int(i), len(frames) - 1))]
        out = self._blank.copy()
        h, w = min(f.shape[0], self.sh - oy), min(f.shape[1], self.sw - ox)
        out[oy:oy + h, ox:ox + w] = f[:h, :w]
        return out

    def _ready_key(self, desc):
        if desc[0] == "pop":
            return (self.ready(desc[1][0]), self.ready(desc[2][0]))
        return self.ready(desc[0])

    def _pop(self, desc):
        """转场的一步：前一段把旧姿势往下压扁，后一段新姿势弹起来（带一点回弹），中间冒一圈小星星。
        以脚底为中心缩放，所以她不会飘；不把两个人叠在一起。"""
        import math

        import numpy as np
        _, a, b, q = desc
        p = max(0.0, min(1.0, q / POP_STEPS))
        if p < POP_SPLIT:
            u = p / POP_SPLIT
            src, sy, sx, hop = a, 1 - 0.16 * u * u, 1 + 0.10 * u * u, 0.0
        else:
            u = (p - POP_SPLIT) / (1 - POP_SPLIT)
            wob = (1 - u) ** 2 * math.cos(2.5 * math.pi * u)
            src, sy, sx = b, 1 - 0.16 * wob, 1 + 0.10 * wob
            hop = 10 * self.store * math.sin(math.pi * u) * (1 - u)
        base = self._canvas(src)
        fx, fy = self.sp.foot[0] * self.store, self.sp.foot[1] * self.store
        nw, nh = max(1, round(self.sw * sx)), max(1, round(self.sh * sy))
        img = Image.frombuffer("RGBa", (self.sw, self.sh), base.tobytes(), "raw", "RGBa", 0, 1).resize((nw, nh), Image.BILINEAR)
        out = Image.new("RGBa", (self.sw, self.sh), (0, 0, 0, 0))
        out.paste(img, (round(fx - fx * sx), round(fy - fy * sy - hop)))
        arr = np.asarray(out).copy()
        # 开始走 / 停下来：只压一下就好，不冒星星（走走停停很常见，每次都冒星星太闹）
        sp = None if WALK in (a[0], b[0]) else self._sparkles(p)
        if sp is not None:
            sa = sp[..., 3:4].astype(np.uint16)
            arr = (sp.astype(np.uint16) + (arr.astype(np.uint16) * (255 - sa) + 127) // 255).astype(np.uint8)
        return arr

    def _sparkles(self, p: float):
        """转场中间冒出的一圈小星星（粉色、金色交替），从身体周围往外飞、变小、变淡。"""
        import math

        import numpy as np
        t = (p - 0.25) / 0.75
        if t <= 0 or t >= 1:
            return None
        from PIL import ImageDraw
        k = self.store
        cx, cy = self.sp.foot[0] * k, (self.sp.foot[1] - self.sp.height * 0.5) * k
        reach = self.sp.height * k * (0.32 + 0.30 * t)
        size = (1 - t) * 11 * k + 2
        alpha = int(255 * (1 - t) ** 1.2)
        img = Image.new("RGBA", (self.sw, self.sh), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for n in range(8):
            ang = n * math.pi / 4 + 0.35
            x = cx + math.cos(ang) * reach * (0.85 if n % 2 else 1.0)
            y = cy + math.sin(ang) * reach * 0.9
            col = (255, 143, 177) if n % 2 else (255, 214, 92)
            r, r2 = size, size * 0.32
            pts = []
            for j in range(8):
                rr = r if j % 2 == 0 else r2
                a2 = j * math.pi / 4
                pts.append((x + math.cos(a2) * rr, y + math.sin(a2) * rr))
            d.polygon(pts, fill=col + (alpha,))
            d.ellipse([x - r2 * 0.8, y - r2 * 0.8, x + r2 * 0.8, y + r2 * 0.8], fill=(255, 255, 255, alpha))
        r, g, b_, a = img.convert("RGBa").split()
        return np.asarray(Image.merge("RGBA", (b_, g, r, a)))

    def bytes(self, desc) -> bytes:
        """当前帧（整张画布，预乘 BGRA）。同一帧连着要（窗口 60 次/秒、动画 12 帧/秒）只算一次。"""
        import numpy as np
        key = (desc, self._ready_key(desc))
        if self._memo[0] == key:
            return self._memo[1]
        arr = self._pop(desc) if desc[0] == "pop" else self._canvas(desc)
        if (self.sw, self.sh) != (self.w, self.h):
            # 已经是预乘过的数据：按 RGBa 模式放大，不会再乘一次透明度（通道顺序不影响缩放）
            arr = np.asarray(Image.frombuffer("RGBa", (self.sw, self.sh), arr.tobytes(), "raw", "RGBa", 0, 1)
                             .resize((self.w, self.h), Image.BILINEAR))
        data = arr.tobytes()
        self._memo = (key, data)
        return data

    def image(self, desc) -> Image.Image:
        """当前帧的 RGBA 图（测试、预览用）。"""
        import numpy as np
        arr = np.frombuffer(self.bytes(desc), np.uint8).reshape(self.h, self.w, 4)
        b, g, r, a = (Image.fromarray(arr[..., i].copy()) for i in range(4))
        return Image.merge("RGBa", (r, g, b, a)).convert("RGBA")
