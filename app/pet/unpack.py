"""桌宠精灵图的“压缩包”：解开成精灵图再用。

发布到 npm / GitHub 的不是精灵图本身（9 张大 WebP，一共约 19 MB，别人装插件时下载很慢），而是 sprites/packed/ 里
每个动作一个小视频（H.264，约 7 MB，画质看不出差别）：
- 每一帧左边是人物的颜色，右边是透明度（灰度）（每半边补齐到 16 的倍数），一帧挨一帧存，前后帧相同的地方几乎不占地方；
- 装好插件以后，插件在“准备运行环境”的最后一步运行 python -m app.pet.unpack --dest <文件夹>，
  用依赖里自带的 ffmpeg（imageio-ffmpeg）解开，拼回和原来一样排列的精灵图（WebP 无损），桌宠就从那里读；
- 不是插件启动的（开发时直接 python run.py、打包好的 exe）：本机有原来的精灵图就直接用；没有就第一次用桌宠时
  自动解到数据文件夹的 cache\\pet_sprites 里（只解一次）。

压缩包由 tools/pet_sprites/pack.py 从精灵图生成（改了精灵图以后运行一次），格式写在 packed/packed.json 里。
桌宠形象版权归作者所有，不适用 MIT 许可证（见 LICENSE-ASSETS.md）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

SPRITE_DIR = Path(__file__).with_name("sprites")
PACK_NAME = "packed"
INFO_FILE = "packed.json"
DONE_FILE = ".complete"
FORMAT = "h264-yuv444-side-alpha-v1"          # 左边颜色、右边透明度；BT.601 有限范围；12 帧/秒
# 颜色和 YUV 之间怎么换算：压的时候和解的时候必须一样（写明白，不靠 ffmpeg 的默认值）
ENC_SCALE = "scale=out_color_matrix=bt601:out_range=tv"
DEC_SCALE = "scale=in_color_matrix=bt601:in_range=tv"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0   # 软件用 pythonw 运行：不要闪出黑窗口

_lock = threading.Lock()


def padded(w: int, h: int) -> tuple[int, int]:
    """压缩包里每半边的大小：补齐到 16 的倍数（H.264 的宏块是 16×16，颜色那半边的边缘不会渗到透明度那半边）。"""
    return (int(w) + 15) // 16 * 16, (int(h) + 15) // 16 * 16


class UnpackError(RuntimeError):
    pass


def pack_dir(folder: Path = SPRITE_DIR) -> Path:
    return Path(folder) / PACK_NAME


def read_info(folder: Path = SPRITE_DIR) -> dict | None:
    """packed/packed.json；没有压缩包（老版本、只有精灵图的开发目录）返回 None。"""
    try:
        info = json.loads((pack_dir(folder) / INFO_FILE).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) and info.get("format") == FORMAT and info.get("hash") else None


def manifest(folder: Path = SPRITE_DIR) -> dict:
    return json.loads((Path(folder) / "manifest.json").read_text("utf-8"))


def has_sheets(folder: Path, m: dict) -> bool:
    """folder 里精灵图齐不齐（manifest 里每个动作的那张图都在）。"""
    return all((Path(folder) / a["file"]).is_file() for a in m["actions"].values())


def is_ready(folder: Path | None, info: dict | None, m: dict) -> bool:
    """解开的文件夹能不能直接用：解完了（.complete 里记着同一个压缩包）而且每张图都在。"""
    if not folder or not info:
        return False
    try:
        done = (Path(folder) / DONE_FILE).read_text("utf-8").strip()
    except OSError:
        return False
    return done == info["hash"] and has_sheets(folder, m)


def mdat_sha1(path: Path) -> str:
    """小视频里画面数据（mdat 那一块）的 SHA-1，用来检查文件下载全了没有。不算整个文件：
    有的工具会往视频里加元数据（比如内容来源标记 C2PA），画面没变，不该算坏了。文件不完整返回 ""。"""
    import struct
    h = hashlib.sha1()
    found = False
    with open(path, "rb") as f:
        size_all = os.fstat(f.fileno()).st_size
        pos = 0
        while pos + 8 <= size_all:
            f.seek(pos)
            head = f.read(8)
            n, kind = struct.unpack(">I4s", head)
            hdr = 8
            if n == 1:                                  # 64 位长度
                n = struct.unpack(">Q", f.read(8))[0]
                hdr = 16
            elif n == 0:                                # 一直到文件末尾
                n = size_all - pos
            if n < hdr or pos + n > size_all:
                return ""                               # 盒子比文件还长：没下载全
            if kind == b"mdat":
                found = True
                left = n - hdr
                while left > 0:
                    b = f.read(min(left, 1 << 20))
                    if not b:
                        return ""
                    h.update(b)
                    left -= len(b)
            pos += n
    return h.hexdigest() if found else ""


def ffmpeg_exe() -> str:
    """依赖里自带的 ffmpeg（imageio-ffmpeg）；没有就用电脑上装的。"""
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception as e:  # noqa: BLE001
        log.info("imageio-ffmpeg 不能用：%s", e)
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    raise UnpackError("找不到 ffmpeg（依赖 imageio-ffmpeg 没装好）：到“运行环境”里点“重试”重新装依赖")


def decode(mp4: Path, cell: list[int], frames: int, exe: str | None = None):
    """解开一个动作：返回 (帧数, 高, 宽, 4) 的 RGBA 数组。"""
    import numpy as np

    w, h = int(cell[0]), int(cell[1])
    pw, ph = padded(w, h)
    cmd = [exe or ffmpeg_exe(), "-v", "error", "-nostdin", "-i", str(mp4), "-an",
           "-vf", DEC_SCALE, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=300, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise UnpackError(f"解 {mp4.name} 时 ffmpeg 没运行起来：{e}") from e
    if r.returncode != 0:
        msg = r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["没有说原因"]
        raise UnpackError(f"解 {mp4.name} 没成功：{msg[0][:200]}")
    size = ph * pw * 2 * 3
    if not r.stdout or len(r.stdout) % size:
        raise UnpackError(f"{mp4.name} 解出来的大小不对（{len(r.stdout)} 字节）")
    v = np.frombuffer(r.stdout, np.uint8).reshape(-1, ph, pw * 2, 3)
    if v.shape[0] != frames:
        raise UnpackError(f"{mp4.name} 应该有 {frames} 帧，解出来 {v.shape[0]} 帧")
    out = np.empty((frames, h, w, 4), np.uint8)
    out[..., :3] = v[:, :h, :w]
    a = out[..., 3]
    a[:] = v[:, :h, pw:pw + w, 1]          # 右边是灰度：取 G（绿色通道在 YUV→RGB 里误差最小）
    a[a < 6] = 0                           # 压缩留下的一点点杂色：背景还是完全透明（鼠标点得穿），身上还是完全不透明
    a[a > 249] = 255
    out[a == 0, :3] = 0                    # 完全透明的地方颜色没有意义，统一成 0
    return out


def sheet_image(cells, cols: int):
    """一帧一帧拼成精灵图（和原来的排列一样：每行 cols 帧）。"""
    import numpy as np
    from PIL import Image

    n, h, w, _ = cells.shape
    rows = (n + cols - 1) // cols
    big = np.zeros((rows * h, cols * w, 4), np.uint8)
    for i in range(n):
        y, x = (i // cols) * h, (i % cols) * w
        big[y:y + h, x:x + w] = cells[i]
    return Image.fromarray(big, "RGBA")


def unpack(dest: Path, folder: Path = SPRITE_DIR, progress=None) -> Path:
    """把 folder/packed 里的小视频解成精灵图，放进 dest（先解到临时文件夹，全部成功才改名，不会留下解了一半的）。
    progress(第几个, 一共几个, 动作名字)。dest 已经解好了就直接返回。"""
    m = manifest(folder)
    info = read_info(folder)
    if not info:
        raise UnpackError(f"{pack_dir(folder)} 里没有桌宠图片的压缩包")
    dest = Path(dest)
    if is_ready(dest, info, m):
        return dest
    missing = [k for k in m["actions"] if k not in info.get("actions", {})]
    if missing:
        raise UnpackError(f"压缩包里少了这些动作：{'、'.join(missing)}（运行 tools/pet_sprites/pack.py 重新生成）")
    exe = ffmpeg_exe()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / f"{dest.name}.tmp-{os.getpid()}-{int(time.time() * 1000) % 100000}"
    tmp.mkdir(parents=True)
    try:
        total = len(m["actions"])
        for i, (aid, a) in enumerate(m["actions"].items()):
            p = info["actions"][aid]
            if progress:
                progress(i, total, a.get("label") or aid)
            if list(p["cell"]) != list(a["cell"]) or int(p["frames"]) != int(a["frames"]):
                raise UnpackError(f"压缩包里“{a.get('label') or aid}”的大小、帧数和 manifest.json 对不上（重新运行 pack.py）")
            mp4 = pack_dir(folder) / p["file"]
            if not mp4.is_file() or (p.get("mdat_sha1") and mdat_sha1(mp4) != p["mdat_sha1"]):
                raise UnpackError(f"{mp4.name} 不完整（可能没下载全）：重新安装插件试试")
            cells = decode(mp4, a["cell"], int(a["frames"]), exe)
            sheet_image(cells, int(a["cols"])).save(tmp / a["file"], "WEBP", lossless=True, quality=0, method=0)
        (tmp / DONE_FILE).write_text(info["hash"], "utf-8")
        if progress:
            progress(total, total, "")
        if is_ready(dest, info, m):                    # 同时另一个进程先解好了
            shutil.rmtree(tmp, ignore_errors=True)
            return dest
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        for k in range(10):                            # 杀毒软件刚扫完新文件时可能还占着：等一下再试
            try:
                os.replace(tmp, dest)
                break
            except OSError:
                if k == 9:
                    raise
                time.sleep(0.3)
        return dest
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def cache_dir(info: dict) -> Path:
    """不是插件启动的时候解到哪：数据文件夹的 cache\\pet_sprites\\<压缩包编号>。"""
    from ..paths import DATA_DIR
    return DATA_DIR / "cache" / "pet_sprites" / info["hash"][:16]


def resolve(folder: Path = SPRITE_DIR, m: dict | None = None) -> Path:
    """桌宠从哪个文件夹读精灵图：
    1. folder 里精灵图是齐的（开发时、打包好的 exe）：就用它；
    2. 插件已经解好的（环境变量 AIW_SPRITES_DIR）；
    3. 数据文件夹里以前解好的；都没有就现在解（第一次要十几秒）。"""
    folder = Path(folder)
    m = m or manifest(folder)
    if has_sheets(folder, m):
        return folder
    info = read_info(folder)
    if not info:
        raise UnpackError(f"{folder} 里既没有桌宠精灵图，也没有它的压缩包：重新安装插件")
    env = (os.environ.get("AIW_SPRITES_DIR") or "").strip()
    if env and is_ready(Path(env), info, m):
        return Path(env)
    cache = cache_dir(info)
    with _lock:
        if not is_ready(cache, info, m):
            log.info("桌宠图片还没解开：现在解到 %s", cache)
            t = time.time()
            unpack(cache, folder)
            log.info("桌宠图片解好了（%.1f 秒）", time.time() - t)
    return cache


def main(argv: list[str] | None = None) -> int:
    """插件准备运行环境时调用：一行一个 JSON 报进度（ASCII，不怕控制台编码）。"""
    ap = argparse.ArgumentParser(description="把桌宠图片的压缩包解成精灵图")
    ap.add_argument("--dest", required=True, help="解到哪个文件夹")
    ap.add_argument("--src", default=str(SPRITE_DIR), help="manifest.json 和 packed/ 所在的文件夹")
    a = ap.parse_args(argv)

    def say(obj):
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()

    try:
        d = unpack(Path(a.dest), Path(a.src), progress=lambda i, n, label: say({"step": i, "total": n, "label": label}))
    except Exception as e:  # noqa: BLE001
        say({"ok": False, "error": str(e)})
        return 1
    say({"ok": True, "dir": str(d)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
