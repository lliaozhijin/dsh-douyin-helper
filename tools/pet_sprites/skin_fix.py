"""去掉桌宠身上的绿：腿改回正常的肤色，别处（发梢、裙子）只去掉绿幕反光留下的绿边。

绿幕视频里她的腿是浅绿色的（RGB 约 201,208,185，手臂是 226,215,207），以前当成“浅绿袜子”保留了；
现在统一改成皮肤色。做法：
- 腿：每帧人物下方那一段（脚到裙摆，人物高度的 26%）里偏绿的像素，保留明暗（亮度），
  颜色换成手臂皮肤的色调；偏绿得越多换得越彻底，边上平滑过渡，不会出现一条硬边；
- 其他地方：绿色不超过红、蓝里较大的那个（标准的去绿边），发梢、白裙子上的绿光就没了；
- “听语音”那段是从别的场景抠出来的，腿本来就是肤色，只去绿边。
透明度不动。用法：python tools/pet_sprites/skin_fix.py app/pet/sprites   （直接改写里面的 .webp）
finalize.py 生成 WebP 时也会调用这里，以后重新生成精灵图不会再变绿。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SKIN = (225.6, 214.9, 206.6)          # 站立第一帧手臂的平均颜色
LEG_BAND = 0.26                       # 人物最下面这一段算“腿”（含鞋，鞋是红的不受影响）
NO_LEGS = frozenset({"listen"})       # 腿本来就是肤色的动作
_LUMA = np.array([0.299, 0.587, 0.114], np.float32)
_SKIN_RATIO = np.array(SKIN, np.float32) / float(np.dot(_LUMA, SKIN))


def fix_cell(cell: np.ndarray, legs: bool = True) -> np.ndarray:
    """一帧（RGBA，uint8）→ 去绿后的一帧。"""
    out = cell.copy()
    a = cell[..., 3]
    if not (a > 0).any():
        return out
    rgb = cell[..., :3].astype(np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    if legs:
        rows = np.nonzero((a > 128).any(1))[0]
        if len(rows):
            top, bottom = int(rows[0]), int(rows[-1])
            band = np.zeros(a.shape, bool)
            band[int(bottom - LEG_BAND * (bottom - top)):bottom + 1] = True
            luma = rgb @ _LUMA
            w = np.clip((g - r + 3.0) / 8.0, 0.0, 1.0) * (g > b) * band * (luma < 240) * (a > 0)
            if w.any():
                skin = luma[..., None] * _SKIN_RATIO
                rgb = rgb * (1 - w[..., None]) + skin * w[..., None]
                r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.maximum(r, b)
    g = np.where((g > mx) & (a > 0), mx, g)
    rgb = np.stack([r, g, b], -1)
    out[..., :3] = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
    return out


def fix_sheet(sheet: Image.Image, cell: tuple[int, int], cols: int, frames: int, legs: bool = True) -> Image.Image:
    arr = np.asarray(sheet.convert("RGBA")).copy()
    cw, ch = cell
    for i in range(frames):
        x, y = (i % cols) * cw, (i // cols) * ch
        arr[y:y + ch, x:x + cw] = fix_cell(arr[y:y + ch, x:x + cw], legs)
    return Image.fromarray(arr, "RGBA")


def green_pixels(sheet: Image.Image) -> int:
    """偏绿的不透明像素有多少（测试和检查用）。"""
    a = np.asarray(sheet.convert("RGBA")).astype(np.int16)
    return int(((a[..., 1] > a[..., 0] + 1) & (a[..., 1] > a[..., 2]) & (a[..., 3] > 30)).sum())


def main(sprite_dir: Path) -> None:
    man = json.loads((sprite_dir / "manifest.json").read_text("utf-8"))
    for aid, e in man["actions"].items():
        path = sprite_dir / e["file"]
        im = Image.open(path)
        before = green_pixels(im)
        fixed = fix_sheet(im, tuple(e["cell"]), e["cols"], e["frames"], legs=aid not in NO_LEGS)
        fixed.save(path, "WEBP", quality=92, method=6, alpha_quality=100)
        print(f"{aid}: 偏绿像素 {before} → {green_pixels(Image.open(path))}", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "app/pet/sprites"))
