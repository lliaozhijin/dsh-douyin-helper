"""把 桌宠动作/*.mp4（绿幕或静态浅色背景）做成透明精灵图 + manifest.json。

用法：python make_sprites.py <视频目录> <输出目录>
"""
import json, math, sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
from keyer import frames, bg_key, key, clean  # noqa: E402
from scene_key import outline_mask, greenish  # noqa: E402

FPS = 12
SRC = 1248
CANVAS = (64, 40, 1120)       # 源视频里裁出的正方形区域：x0, y0, 边长（所有动作共用，切换动作人物不跳）
CELL = 400                    # 精灵图里每帧画布的边长
FADE = 36                     # 画布边缘多少像素内把飞出去的特效（气球、猫）渐隐掉

# id, 文件名, 抠像方式, 是否循环, 角色
ACTIONS = [
    ("stand", "站立", "green", True, "idle"),
    ("pat", "鼠标单击摸头", "green", False, "click"),
    ("struggle", "鼠标长按挣扎", "green", True, "drag"),
    ("balloon", "吹气球", "green", False, "random"),
    ("cat", "逗猫", "green", False, "random"),
    ("sleep", "呼呼大睡", "green", False, "random"),
    ("wave", "挥手", "green", False, "random"),
    ("listen", "听语音", "scene", False, "random"),
    ("computer", "玩电脑", "green", False, "random"),
]


def scene_alpha(img):
    """静态浅色场景：从画面四周顺着没有描边的地方灌水，灌到的是背景；描边围起来的偏绿空隙也是背景。"""
    dark = ndimage.binary_dilation(outline_mask(img), iterations=1)
    lab, n = ndimage.label(~dark)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    bg = np.isin(lab, border[border > 0])
    if n:
        gr = greenish(img)
        means = np.asarray(ndimage.mean(gr, lab, range(1, n + 1)))
        pocket = np.zeros(n + 1, bool)
        pocket[1:] = means > 10
        bg |= pocket[lab]
    fg = ~bg
    # 只留大的连通块（人物和贴着她的特效），去掉背景里零碎的暗点
    lab2, n2 = ndimage.label(fg)
    if n2 > 1:
        sizes = ndimage.sum(np.ones_like(lab2), lab2, range(1, n2 + 1))
        keep = np.zeros(n2 + 1, bool)
        keep[1:] = np.asarray(sizes) >= 0.0008 * fg.size
        fg = keep[lab2]
    return fg


def scene_soft(img, fg, plate):
    """描边外沿做半透明：按“比背景暗多少”估透明度，再把背景色从边缘像素里减掉。"""
    a = img.astype(np.float32)
    lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    plum = plate.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    inner = ndimage.binary_erosion(fg, iterations=2)
    ring = fg & ~inner
    alpha = fg.astype(np.float32)
    line = 70.0
    est = np.clip((plum - lum) / np.maximum(plum - line, 30.0), 0.0, 1.0)
    alpha[ring] = np.maximum(est[ring], 0.0)
    # 外面紧挨着的一圈也可能有一点描边的抗锯齿
    outer = ndimage.binary_dilation(fg, iterations=1) & ~fg
    alpha[outer] = np.where(est[outer] > 0.25, est[outer] * 0.8, 0.0)
    edge = ring | outer
    al = np.maximum(alpha, 1e-3)[..., None]
    un = (a - (1 - al) * plate.astype(np.float32)) / al
    rgb = np.where(edge[..., None], np.clip(un, 0, 255), a)
    return rgb.astype(np.uint8), (np.clip(alpha, 0, 1) * 255).astype(np.uint8)


def plate_of(path):
    """静态背景板：每个像素取整段视频的中位数（人物挡住的地方不准，但只用在人物边缘外侧）。"""
    fs = [f for i, f in enumerate(frames(path, 2))]
    return np.median(np.stack(fs), 0).astype(np.uint8)


def edge_fade():
    s = CANVAS[2]
    ramp = np.clip(np.arange(s, dtype=np.float32) / FADE, 0, 1)
    ramp = np.minimum(ramp, ramp[::-1])
    return np.minimum.outer(ramp, ramp)


def to_cell(rgb, alpha, fade):
    x0, y0, s = CANVAS
    rgb = rgb[y0:y0 + s, x0:x0 + s]
    al = (alpha[y0:y0 + s, x0:x0 + s].astype(np.float32) * fade).astype(np.uint8)
    im = Image.fromarray(np.dstack([rgb, al]), "RGBA")
    return im.convert("RGBa").resize((CELL, CELL), Image.LANCZOS).convert("RGBA")


def build(src_dir: Path, out_dir: Path, only=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    man_path = out_dir / "manifest.json"
    manifest = json.loads(man_path.read_text("utf-8")) if man_path.exists() else {}
    manifest.update({"version": 1, "fps": FPS, "canvas": [CELL, CELL], "actions": manifest.get("actions", {})})
    fade = edge_fade()
    for aid, fname, mode, loop, role in ACTIONS:
        if only and aid not in only:
            continue
        path = src_dir / f"{fname}.mp4"
        cells = []
        if mode == "green":
            first = next(iter(frames(path, 1)))
            bk = bg_key(first)
            for f in frames(path, FPS):
                rgb, al = key(f, bk)
                cells.append(to_cell(rgb, clean(al), fade))
        else:
            plate = plate_of(path)
            prev_area = None
            for f in frames(path, FPS):
                fg = scene_alpha(f)
                area = fg.sum()
                if prev_area and area < 0.85 * prev_area:   # 描边断了一截、半个人被当成背景：沿用上一帧的轮廓
                    fg = last_fg
                    area = prev_area
                rgb, al = scene_soft(f, fg, plate)
                cells.append(to_cell(rgb, al, fade))
                prev_area, last_fg = area, fg
        # 本动作所有帧的公共有效区域，只存这一块
        union = None
        for c in cells:
            bb = c.getchannel("A").point(lambda v: 255 if v > 3 else 0).getbbox()
            if bb:
                union = bb if union is None else (min(union[0], bb[0]), min(union[1], bb[1]),
                                                  max(union[2], bb[2]), max(union[3], bb[3]))
        x0, y0, x1, y1 = union
        x0, y0, x1, y1 = max(0, x0 - 2), max(0, y0 - 2), min(CELL, x1 + 2), min(CELL, y1 + 2)
        w, h = x1 - x0, y1 - y0
        n = len(cells)
        cols = max(1, round(math.sqrt(n * h / w)))
        rows = math.ceil(n / cols)
        sheet = Image.new("RGBA", (cols * w, rows * h), (0, 0, 0, 0))
        for i, c in enumerate(cells):
            sheet.paste(c.crop((x0, y0, x1, y1)), ((i % cols) * w, (i // cols) * h))
        sheet.save(out_dir / f"{aid}.png", optimize=True)
        manifest["actions"][aid] = {"label": fname, "file": f"{aid}.png", "frames": n, "cols": cols,
                                    "cell": [w, h], "offset": [x0, y0], "loop": loop, "role": role}
        print(aid, n, "frames", (w, h), "sheet", sheet.size, flush=True)
        man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    # 脚底中心（画布坐标）：取站立第一帧最下面一行不透明像素的中点
    return manifest


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]), set(sys.argv[3:]) or None)
