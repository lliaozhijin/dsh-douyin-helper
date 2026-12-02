"""把桌宠精灵图压成小视频（发布到 npm / GitHub 用），写进 app/pet/sprites/packed/。

为什么：9 张精灵图（WebP）一共约 19 MB，npm 的 gzip 对 WebP 几乎压不动，别人装插件时下载很慢。
动作是一帧一帧连着的，前后帧大部分一样，用视频的压法（H.264，只存帧和帧之间的变化）只要约 7 MB，画质看不出差别。
装好插件以后由 app/pet/unpack.py 解回精灵图（插件准备运行环境时自动做）。

每个动作一个 .mp4：每一帧左边是人物的颜色、右边是透明度（灰度），每半边补齐到 16 的倍数；YUV 4:4:4（颜色不减半，细线条和描边不糊），
BT.601 有限范围（解的时候用同样的换算）。packed.json 里记着每个文件的大小、帧数和画面数据（mdat）的 SHA-1，以及整个压缩包的编号
（插件按编号判断要不要重新解）。
检查下载全没全只看画面数据（mdat）：有的工具会往视频里加元数据（比如内容来源标记），画面没变就不算坏。

用法（改了 app/pet/sprites 里的精灵图以后运行一次，然后把 packed/ 一起提交）：
    python tools/pet_sprites/pack.py                 # 默认 app/pet/sprites
    python tools/pet_sprites/pack.py --crf 14        # 画质再高一点（文件大一点）
    python tools/pet_sprites/pack.py --only walk     # 只压新加 / 改过的动作，别的动作的小视频原样留着
需要带 libx264 的 ffmpeg：pip 装的 imageio-ffmpeg 自带的就行。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.pet import unpack as U  # noqa: E402

CRF = 16          # 越小画质越高、文件越大；16 放大两倍看也和原图分不出来
FPS = 12


def cells_of(sheet_path: Path, a: dict) -> np.ndarray:
    with Image.open(sheet_path) as im:
        im = im.convert("RGBA")
        arr = np.asarray(im)
    w, h = a["cell"]
    cols = a["cols"]
    out = np.empty((a["frames"], h, w, 4), np.uint8)
    for i in range(a["frames"]):
        y, x = (i // cols) * h, (i % cols) * w
        out[i] = arr[y:y + h, x:x + w]
    return out


def side_by_side(cells: np.ndarray) -> np.ndarray:
    """左半边颜色、右半边透明度。每半边补齐到 16 的倍数（H.264 的宏块是 16×16）：颜色那半边的边缘不会渗到透明度里。"""
    n, h, w, _ = cells.shape
    pw, ph = U.padded(w, h)
    out = np.zeros((n, ph, pw * 2, 3), np.uint8)
    rgb = cells[..., :3].copy()
    al = cells[..., 3]
    rgb[al == 0] = 0                       # 完全透明的地方不存颜色（省地方）
    out[:, :h, :w] = rgb
    out[:, :h, pw:pw + w] = al[..., None]
    return out


def encode(frames: np.ndarray, out: Path, crf: int, exe: str) -> None:
    n, h, w, _ = frames.shape
    cmd = [exe, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
           "-an", "-vf", U.ENC_SCALE, "-c:v", "libx264", "-preset", "veryslow", "-tune", "animation", "-crf", str(crf),
           "-pix_fmt", "yuv444p", "-g", "9999", "-threads", "1",
           "-colorspace", "smpte170m", "-color_primaries", "smpte170m", "-color_trc", "smpte170m", "-color_range", "tv",
           "-movflags", "+faststart", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact", str(out)]
    p = subprocess.run(cmd, input=np.ascontiguousarray(frames).tobytes(), capture_output=True)
    if p.returncode != 0:
        raise SystemExit(f"ffmpeg 没压成 {out.name}：{p.stderr.decode('utf-8', 'replace')[-500:]}")


def psnr(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """看得见的颜色（叠在灰底上）和透明度的 PSNR（dB，越大越像；40 以上肉眼分不出）。"""
    a = a.astype(np.float32)
    b = b.astype(np.float32)

    def comp(x):
        al = x[..., 3:4] / 255
        return x[..., :3] * al + 128 * (1 - al)

    def db(mse):
        return 99.0 if mse <= 0 else float(10 * np.log10(255 ** 2 / mse))

    return db(float(((comp(a) - comp(b)) ** 2).mean())), db(float(((a[..., 3] - b[..., 3]) ** 2).mean()))


def pack_hash(info: dict, m: dict) -> str:
    """整个压缩包的编号：画面数据、帧数、大小、排列有一样变了就变（插件按它判断要不要重新解）。"""
    h = hashlib.sha1(U.FORMAT.encode())
    for aid in sorted(info["actions"]):
        p = info["actions"][aid]
        a = m["actions"][aid]
        h.update(f"{aid}\0{p['mdat_sha1']}\0{p['frames']}\0{p['cell']}\0{a['cols']}\0{a['file']}\n".encode())
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", nargs="?", default=str(ROOT / "app" / "pet" / "sprites"))
    ap.add_argument("--crf", type=int, default=CRF)
    ap.add_argument("--only", nargs="*", default=None, help="只压这几个动作（别的沿用 packed.json 里已有的）")
    args = ap.parse_args()
    folder = Path(args.folder)
    m = U.manifest(folder)
    if not U.has_sheets(folder, m):
        raise SystemExit(f"{folder} 里精灵图不全，没法压")
    exe = U.ffmpeg_exe()
    dst = U.pack_dir(folder)
    dst.mkdir(exist_ok=True)
    info = {"format": U.FORMAT, "fps": FPS, "crf": args.crf, "actions": {}}
    old_info = U.read_info(folder) or {}
    before = after = 0
    for aid, a in m["actions"].items():
        prev = (old_info.get("actions") or {}).get(aid)
        if args.only is not None and aid not in args.only and prev and (dst / prev["file"]).exists():
            info["actions"][aid] = prev
            continue
        t = time.time()
        cells = cells_of(folder / a["file"], a)
        out = dst / f"{aid}.mp4"
        encode(side_by_side(cells), out, args.crf, exe)
        back = U.decode(out, a["cell"], a["frames"], exe)
        worst = min((psnr(x, y) for x, y in zip(cells, back)), key=lambda p: p[0])
        data = out.read_bytes()
        info["actions"][aid] = {"file": out.name, "frames": a["frames"], "cell": list(a["cell"]),
                                "bytes": len(data), "mdat_sha1": U.mdat_sha1(out)}
        size = (folder / a["file"]).stat().st_size
        before += size
        after += len(data)
        print(f"{aid:10s} {size / 1e6:5.2f} MB → {len(data) / 1e6:5.2f} MB  最差一帧 PSNR 颜色 {worst[0]:.1f} / "
              f"透明度 {worst[1]:.1f} dB  ({time.time() - t:.1f} 秒)")
        if worst[0] < 38:
            print("  ⚠ 这个动作画质掉得有点多：试试 --crf 小一点")
    info["hash"] = pack_hash(info, m)
    for old in dst.glob("*.mp4"):                  # 已经没有的动作：删掉它的小视频
        if old.stem not in info["actions"]:
            old.unlink()
    (dst / U.INFO_FILE).write_text(json.dumps(info, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"一共 {before / 1e6:.1f} MB → {after / 1e6:.1f} MB，写进了 {dst}")


if __name__ == "__main__":
    main()
