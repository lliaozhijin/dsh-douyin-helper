"""绿幕视频 → 透明帧。按每段视频自己的绿色估计背景；这里只在边缘去绿边。
腿上的浅绿（绿幕反光）在 finalize.py 生成 WebP 时由 skin_fix.py 改回肤色。"""
import subprocess, json, sys
import numpy as np
from PIL import Image

def frames(path, fps, size=1248):
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(path), "-vf", f"fps={fps}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = size * size * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(size, size, 3)
    p.wait()

def bg_key(img):
    a = img.astype(np.int16)
    border = np.concatenate([a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3), a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)])
    k = border[:, 1] - np.maximum(border[:, 0], border[:, 2])
    return float(np.median(k))

def _dilate(m, r):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dy or dx:
                out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out

def key(img, bk):
    a = img.astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx = np.maximum(r, b)
    k = g - mx
    t0, t1 = 0.38 * bk, 0.72 * bk
    alpha = np.clip((t1 - k) / (t1 - t0), 0.0, 1.0)
    alpha[alpha < 0.04] = 0.0
    # 边缘一圈（靠近透明的地方）去绿边：绿色不超过红蓝里较大的那个
    edge = _dilate(alpha < 0.99, 2)
    g2 = np.where(edge & (k > 0), mx + np.maximum(k, 0) * 0.0, g)
    rgb = np.stack([r, np.minimum(g, g2), b], -1)
    return np.clip(rgb, 0, 255).astype(np.uint8), (alpha * 255).astype(np.uint8)

def clean(alpha, min_frac=0.0015):
    """去掉零星的小块（绿幕上的噪点），保留大块（人、气球、猫）。"""
    from scipy import ndimage
    lab, n = ndimage.label(alpha > 128)
    if n <= 1:
        return alpha
    sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
    keep = np.zeros(n + 1, bool)
    keep[1:] = sizes >= min_frac * alpha.size
    mask = keep[lab]
    mask = ndimage.binary_dilation(mask, iterations=3)
    return np.where(mask, alpha, 0).astype(np.uint8)
