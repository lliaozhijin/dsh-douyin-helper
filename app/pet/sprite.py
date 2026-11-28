"""桌宠的精灵图和播放器。

sprites/ 里每个动作一张透明背景的精灵图（WebP）+ manifest.json（由 tools/pet_sprites 从“桌宠动作”的绿幕视频生成）：
- stand 站立：平时一直循环；
- pat 摸头：鼠标单击她时；
- struggle 挣扎：鼠标按住拖动时（先放一遍开头，再循环中间那段，松手落地后淡回站立）；
- balloon 吹气球 / cat 逗猫 / sleep 呼呼大睡 / wave 挥手 / listen 听语音 / computer 玩电脑：待机时她自己随机做。
每个动作的播放方案（正放区间、倒放回站立、淡入淡出）写在 manifest 的 plan 里。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from PIL import Image

SPRITE_DIR = Path(__file__).with_name("sprites")
IDLE = "stand"


class Sprites:
    """读精灵图：一张图解开后切成一帧一帧（只是人物所在的那一块）。不缓存（缓存在 Renderer 里，按屏幕大小存）。"""

    def __init__(self, folder: Path = SPRITE_DIR):
        self.folder = Path(folder)
        self.m = json.loads((self.folder / "manifest.json").read_text("utf-8"))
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
        with Image.open(self.folder / e["file"]) as sheet:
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
def timeline(sp: Sprites, aid: str) -> list:
    """一次性动作从头到尾的帧序列。每一项是 (动作, 帧号) 或 ("mix", (动作, 帧号), (动作, 帧号), 比例)。"""
    p = sp.plan(aid)
    n = sp.count(aid)
    start, end = int(p.get("start", 0)), int(p.get("end", n - 1))
    seq: list = []
    k = int(p.get("fade_in", 0))
    for s in range(1, k + 1):
        seq.append(("mix", (IDLE, 0), (aid, start), s / (k + 1)))
    seq += [(aid, i) for i in range(start, end + 1)]
    last = (aid, end)
    back = p.get("back")
    if back:
        a, b = int(back[0]), int(back[1])
        x = int(p.get("xfade", 0))
        for s in range(1, x + 1):
            seq.append(("mix", last, (aid, a), s / (x + 1)))
        seq += [(aid, i) for i in range(a, b - 1, -1)]
        last = (aid, b)
    k = int(p.get("fade_out", 0))
    for s in range(1, k + 1):
        seq.append(("mix", last, (IDLE, 0), s / (k + 1)))
    return seq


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
        self.holding = False
        self._hold_loop: tuple[int, int] | None = None
        self.loop_i = 0

    @property
    def busy(self) -> bool:
        return self.cur != IDLE

    def play(self, aid: str) -> None:
        self.preload(aid)
        self.cur, self.seq, self.pos, self.holding = aid, timeline(self.sp, aid), 0, False

    def hold(self, aid: str) -> None:
        """按住拖动：先放开头，再循环 plan.loop。"""
        self.preload(aid)
        p = self.sp.plan(aid)
        a, b = p.get("intro", [0, 0])
        self.cur, self.holding = aid, True
        self.seq = [(aid, i) for i in range(int(a), int(b) + 1)]
        self.pos = 0
        self._hold_loop = tuple(p.get("loop", [0, self.sp.count(aid) - 1]))
        self.loop_i = self._hold_loop[0]

    def release(self) -> None:
        """松手并且落地了：从当前这一帧淡回站立。"""
        if not self.holding:
            return
        last = self.current()
        k = int(self.sp.plan(self.cur).get("fade_out", 4))
        self.seq = [("mix", last, (IDLE, 0), s / (k + 1)) for s in range(1, k + 1)]
        self.pos = 0
        self.holding = False

    def stop(self) -> None:
        self.cur, self.seq, self.pos, self.holding = IDLE, [], 0, False
        self.idle_i = 0

    def current(self):
        if self.cur == IDLE or not self.ready(self.cur):
            return (IDLE, self.idle_i)
        if self.pos < len(self.seq):
            return self.seq[self.pos]
        if self.holding and self._hold_loop:
            return (self.cur, self.loop_i)
        return (IDLE, 0)

    def step(self, dt: float):
        self.acc += dt
        frame_t = 1.0 / self.sp.fps
        while self.acc >= frame_t:
            self.acc -= frame_t
            self._advance()
        return self.current()

    def _advance(self) -> None:
        if self.cur != IDLE and not self.ready(self.cur):
            self._waiting = True                        # 帧还没解开：先接着站着
        elif getattr(self, "_waiting", False):
            self._waiting = False                       # 刚准备好：这一拍先显示第一帧，不跳过
            return
        if self.cur == IDLE or not self.ready(self.cur):
            a, b = self.sp.plan(IDLE).get("loop", [0, self.sp.count(IDLE) - 1])
            self.idle_i = a if self.idle_i >= b else self.idle_i + 1
            return
        if self.pos < len(self.seq):
            self.pos += 1
            if self.pos < len(self.seq) or self.holding:
                return
            self.cur, self.seq, self.pos, self.idle_i = IDLE, [], 0, 0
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

    RESIDENT = (IDLE, "pat", "struggle")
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

    def bytes(self, desc) -> bytes:
        """当前帧（整张画布，预乘 BGRA）。同一帧连着要（窗口 60 次/秒、动画 12 帧/秒）只算一次。"""
        import numpy as np
        key = (desc, self.ready(desc[0]) if desc[0] != "mix" else (self.ready(desc[1][0]), self.ready(desc[2][0])))
        if self._memo[0] == key:
            return self._memo[1]
        if desc[0] == "mix":
            a, b = self._canvas(desc[1]).astype(np.uint16), self._canvas(desc[2]).astype(np.uint16)
            t = int(round(float(desc[3]) * 256))
            arr = ((a * (256 - t) + b * t + 128) >> 8).astype(np.uint8)
        else:
            arr = self._canvas(desc)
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
