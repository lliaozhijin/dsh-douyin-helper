"""“左右走动.mp4”→ 桌宠的走路精灵图（walk）：往左走一圈、转身、往右走一圈，原地走（位移由桌宠窗口自己挪）。

这段视频和别的动作不一样：1440×1440、25 帧/秒，人在画面里真的走了一段（往左走 → 转身 → 往右走），右下角还有个水印。
做法：
1. 按 12 帧/秒取帧、盖掉右下角水印再抠绿幕（keyer.py）；
2. 每帧量“身子”（人物 45%～70% 高度那一段）的左右中点，两段直着走的部分各拟合一条直线（匀速），
   减掉这条直线 = 原地走，斜率就是走路速度（写进 plan.speed，画布像素 / 秒，桌宠按大小换算）；
   转身那段在两条直线之间平滑过渡；
3. 每段直着走的里面找首尾最像的两帧当一圈（循环起来看不出接缝）；转身那段从左边一圈的末尾接到右边一圈的开头，
   往左掉头时倒着放其中原地转的那部分（core）；每帧该挪多少写进 plan.dx；
4. 缩放到和站立一样高（画布 400×400、脚底在 manifest 的 foot），只存三段用到的帧。
用法：python tools/pet_sprites/make_walk.py <左右走动.mp4> app/pet/sprites
然后：python tools/pet_sprites/pack.py（把 walk 也压进 packed/）
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from keyer import bg_key, clean, frames, key  # noqa: E402
from skin_fix import fix_cell  # noqa: E402

SRC_SIZE = 1440
FPS = 12
CELL = 400
# 源视频（秒）：直着往左走、转身、直着往右走
LEFT_S, TURN_S, RIGHT_S = (0.6, 3.9), (3.9, 6.1), (6.1, 9.1)
MARK = (1340, 1180)          # 水印：y ≥ 1340、x ≥ 1180 的角落盖成背景色
MIN_LOOP = 9                 # 一圈至少几帧（一步半左右）


def torso_x(alpha: np.ndarray) -> tuple[float, int, int]:
    m = alpha > 128
    ys = np.where(m.any(1))[0]
    top, bot = int(ys[0]), int(ys[-1])
    h = bot - top
    band = m[int(top + 0.45 * h):int(top + 0.70 * h)]
    xs = np.where(band.any(0))[0]
    return float(xs[0] + xs[-1]) / 2, top, bot


def best_loop(cells: list[np.ndarray], lo: int, hi: int) -> tuple[int, int]:
    """[lo, hi] 里找 (a, b)：b 帧和 a 帧最像（b 之后接 a），圈越长越好一点。"""
    small = [np.asarray(Image.fromarray(c).resize((80, 80), Image.BOX), np.float32) / 255 for c in cells]
    best, pick = 1e9, (lo, hi)
    for a in range(lo, hi):
        for b in range(a + MIN_LOOP, hi + 1):
            d = float(np.abs(small[a] - small[b]).mean() * 100) - 0.01 * (b - a)
            if d < best:
                best, pick = d, (a, b - 1)          # 放到 b-1，下一帧就是 a（和 b 很像）
    return pick


def main(src: Path, out_dir: Path) -> None:
    man_path = out_dir / "manifest.json"
    man = json.loads(man_path.read_text("utf-8"))
    foot = man["foot"]
    height = man["height"]
    raw, info = [], []
    first = None
    for f in frames(src, FPS, size=SRC_SIZE):
        if first is None:
            first = f
            bk = bg_key(first)
            plate = first[:100, :260].reshape(-1, 3).mean(0).astype(np.uint8)
        f = f.copy()
        f[MARK[0]:, MARK[1]:] = plate
        rgb, al = key(f, bk)
        al = clean(al)
        raw.append((rgb, al))
        info.append(torso_x(al))
    n = len(raw)
    t = np.arange(n) / FPS
    tx = np.array([i[0] for i in info])
    bot = int(np.median([i[2] for i in info]))
    top = int(np.median([i[1] for i in info]))
    scale = height / (bot - top)

    def seg(span):
        return [i for i in range(n) if span[0] <= t[i] < span[1]]

    L, T, R = seg(LEFT_S), seg(TURN_S), seg(RIGHT_S)
    kl, bl = np.polyfit(L, tx[L], 1)
    kr, br = np.polyfit(R, tx[R], 1)
    trend = np.zeros(n)
    trend[L] = kl * np.array(L) + bl
    trend[R] = kr * np.array(R) + br
    a0, a1 = kl * T[0] + bl, kr * T[-1] + br         # 转身：从左段直线的末端平滑过渡到右段直线的开头
    for j, i in enumerate(T):
        u = j / max(1, len(T) - 1)
        trend[i] = a0 + (a1 - a0) * (3 * u * u - 2 * u ** 3)
    speed = float((abs(kl) + abs(kr)) / 2 * FPS * scale)  # 画布像素 / 秒

    cells = []
    for i in range(n):
        rgb, al = raw[i]
        im = Image.fromarray(np.dstack([rgb, al]), "RGBA").convert("RGBa")
        w = round(SRC_SIZE * scale)
        im = im.resize((w, w), Image.LANCZOS)
        canvas = Image.new("RGBa", (CELL, CELL), (0, 0, 0, 0))
        ox = round(foot[0] - trend[i] * scale)
        oy = round(foot[1] - bot * scale)
        canvas.paste(im, (ox, oy))
        cells.append(fix_cell(np.asarray(canvas.convert("RGBA")).copy(), legs=True))

    la, lb = best_loop(cells, L[0], L[-1])
    ra, rb = best_loop(cells, R[0], R[-1])
    # 转身那段从左边一圈的最后一帧接着放，一直放到右边一圈的第一帧之前：前后都接得上
    turn = list(range(lb + 1, ra))
    keep = list(range(la, lb + 1)) + turn + list(range(ra, rb + 1))
    # 每一帧到下一帧该挪多少（画布像素，往右为正）：直着走的是匀速，转身那段跟着视频里的实际走法（先减速、转身、再起步）
    dx = [round(float(trend[min(i + 1, n - 1)] - trend[i]) * scale, 2) for i in keep]
    # core：转身那段里原地转的部分（前后都站着）。往右走要掉头往左时倒着放它（倒放原地转身很自然；
    # 倒放走路就成了倒着走）
    core = [keep.index(i) for i in T]
    plan = {"left": [0, lb - la], "turn": [lb - la + 1, lb - la + len(turn)],
            "right": [lb - la + 1 + len(turn), len(keep) - 1], "core": [core[0], core[-1]],
            "speed": round(speed, 2), "dx": dx}
    used = [cells[i] for i in keep]
    union = None
    for c in used:
        bb = Image.fromarray(c[..., 3]).point(lambda v: 255 if v > 3 else 0).getbbox()
        if bb:
            union = bb if union is None else (min(union[0], bb[0]), min(union[1], bb[1]), max(union[2], bb[2]), max(union[3], bb[3]))
    x0, y0, x1, y1 = max(0, union[0] - 2), max(0, union[1] - 2), min(CELL, union[2] + 2), min(CELL, union[3] + 2)
    w, h = x1 - x0, y1 - y0
    cols = max(1, round(math.sqrt(len(used) * h / w)))
    rows = math.ceil(len(used) / cols)
    sheet = Image.new("RGBA", (cols * w, rows * h), (0, 0, 0, 0))
    for i, c in enumerate(used):
        sheet.paste(Image.fromarray(c[y0:y1, x0:x1], "RGBA"), ((i % cols) * w, (i // cols) * h))
    sheet.save(out_dir / "walk.webp", "WEBP", quality=92, method=6, alpha_quality=100)
    man["actions"]["walk"] = {"label": "左右走动", "file": "walk.webp", "frames": len(used), "cols": cols,
                              "cell": [w, h], "offset": [x0, y0], "loop": True, "role": "walk", "plan": plan}
    man_path.write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps({"frames": len(used), "cell": [w, h], "plan": {k: v for k, v in plan.items() if k != "dx"}, "scale": round(scale, 4),
                      "loops": [(la, lb), (ra, rb)], "turn": [turn[0], turn[-1]]}, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
