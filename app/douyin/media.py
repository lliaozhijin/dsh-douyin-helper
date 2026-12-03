"""别人在私信 / 群聊里发来的视频（自己拍的、本地上传的）：下载到本机，均匀截几帧给模型看，再听一遍里面说了什么。

只在本机处理：视频下载到临时文件夹，看完就删；截的画面和听出来的字只用来回这一次消息。
"""
from __future__ import annotations

import io
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)

MAX_BYTES = 120 * 1024 * 1024      # 太大的视频不下（多半是长视频，下载慢）：只看封面
FRAMES = 4                         # 截几帧给模型看
SPEECH_CHARS = 600                 # 听出来的字最多带多少给模型


def _ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def frame_times(duration: float, n: int = FRAMES) -> list[float]:
    """在视频里均匀挑 n 个时间点（避开开头和结尾那一下，常常是黑屏）。"""
    d = max(0.0, float(duration or 0))
    if d <= 0:
        return [0.0]
    n = max(1, min(n, int(d) + 1))
    return [round(d * (i + 0.5) / n, 2) for i in range(n)]


def to_jpeg(raw: bytes, size: int = 640) -> bytes | None:
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((size, size))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=85)
        return out.getvalue()
    except Exception:  # noqa: BLE001
        return None


def video_frames(path, duration: float, n: int = FRAMES) -> list[bytes]:
    """从视频文件里均匀截 n 帧（JPG）。ffmpeg 用不了返回空。"""
    out = []
    for t in frame_times(duration, n):
        try:
            r = subprocess.run([_ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(path),
                                "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=60, creationflags=0x08000000 if os.name == "nt" else 0)
        except Exception as e:  # noqa: BLE001
            log.info("视频截不了图：%s", e)
            break
        jpg = to_jpeg(r.stdout) if r.stdout else None
        if jpg:
            out.append(jpg)
    return out


def video_speech(path) -> str:
    """视频里说的话（本机语音转文字）。没人说话、听不了返回空。"""
    try:
        from ..tools.asr import transcribe
        segs, _lang = transcribe(str(path), "base", "auto")
    except Exception as e:  # noqa: BLE001
        log.info("视频里的声音没听成：%s", str(e)[:100])
        return ""
    return "".join(s.get("text") or "" for s in segs)[:SPEECH_CHARS]


def watch_file(path) -> dict:
    """看一个本机的视频文件：{duration, frames, speech}。"""
    from ..edit import jianying
    try:
        dur = float(jianying.probe(path)["duration"])
    except Exception:  # noqa: BLE001
        dur = 0.0
    return {"duration": dur, "frames": video_frames(path, dur), "speech": video_speech(path)}


def watch_url(get, url: str) -> dict | None:
    """下载视频（get：带着登录状态的下载函数，返回 (状态码, 内容)），看完删掉。下载不了返回 None。"""
    if not url or not url.startswith("http"):
        return None
    tmp = Path(tempfile.mkdtemp(prefix="aiw_dmvideo_"))
    try:
        status, body = get(url)
        if status != 200 or not body or len(body) > MAX_BYTES:
            log.info("对方发的视频没下载下来（%s，%s 字节）", status, len(body or b""))
            return None
        f = tmp / "video.mp4"
        f.write_bytes(body)
        return watch_file(f)
    except Exception as e:  # noqa: BLE001
        log.info("对方发的视频没下载下来：%s", str(e).splitlines()[0][:120] if str(e) else type(e).__name__)
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def watch_bytes(body: bytes) -> dict | None:
    """看一段已经拿到手的视频内容（从网页里直接取出来的）：写到临时文件、看完删掉。看不了返回 None。"""
    if not body or len(body) > MAX_BYTES:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="aiw_dmvideo_"))
    try:
        f = tmp / "video.mp4"
        f.write_bytes(body)
        got = watch_file(f)
        return got if got.get("frames") else None
    except Exception as e:  # noqa: BLE001
        log.info("对方发的视频看不了：%s", str(e).splitlines()[0][:120] if str(e) else type(e).__name__)
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
