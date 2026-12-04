"""剪映草稿：草稿文件夹在哪、剪映装在哪、怎么生成一个草稿。

生成草稿用开源的 pyJianYingDraft（https://github.com/GuanYixuan/pyJianYingDraft，Apache-2.0）：
它写出来的草稿剪映 5 及以上都能打开（新版剪映自己保存的草稿是加密的，所以她只新建草稿，不读、不改你已有的草稿）。
剪映 7 以上不能自动导出，所以只做到草稿：你打开剪映就能看到，自己再改、再导出。
新草稿有时要重开一下剪映（或者进出一次别的草稿）才会出现在列表里。
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

SEC = 1_000_000                 # 剪映草稿里的时间单位是微秒
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".flv", ".m4v", ".webm", ".wmv", ".ts", ".mts", ".3gp"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac"}


class JianyingError(RuntimeError):
    pass


def _local() -> Path | None:
    la = os.environ.get("LOCALAPPDATA")
    return Path(la) if la else None


def default_drafts_dir() -> Path | None:
    """剪映专业版默认的草稿文件夹（全局设置 → 草稿位置 没改过的话就是这里）。"""
    la = _local()
    if la is None:
        return None
    p = la / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft"
    return p if p.is_dir() else None


def drafts_dir(settings: dict) -> Path:
    s = str(settings.get("jy_drafts") or "").strip().strip('"')
    if s:
        p = Path(s)
        if not p.is_dir():
            raise JianyingError(f"剪映草稿文件夹不存在：{s}（在剪映的“全局设置 → 草稿位置”里看一下，填到“其他功能 → 剪映”里）")
        return p
    p = default_drafts_dir()
    if p is None:
        raise JianyingError("没找到剪映的草稿文件夹：这台电脑上装了剪映专业版吗？装了的话，在剪映的“全局设置 → 草稿位置”里看一下，"
                            "填到“其他功能 → 剪映”里")
    return p


def user_data_dir() -> Path | None:
    la = _local()
    p = la / "JianyingPro" / "User Data" if la else None
    return p if p and p.is_dir() else None


EXE_NAMES = ("JianyingPro.exe", "剪映专业版.exe", "CapCut.exe")


def find_exe(folder) -> Path | None:
    """在剪映的安装目录里找程序：JianyingPro.exe（安装目录下的 Apps 里、版本号文件夹里都找），
    有好几个时用最外层的那个（它会自己启动最新的版本）。"""
    root = Path(str(folder or "").strip().strip('"'))
    if root.is_file():
        return root if root.suffix.lower() == ".exe" else None
    if not root.is_dir():
        return None
    found: list[Path] = []
    names = {n.lower() for n in EXE_NAMES}
    base = len(root.parts)
    for dirpath, dirs, files in os.walk(root):
        depth = len(Path(dirpath).parts) - base
        if depth >= 3:
            dirs[:] = []
        for f in files:
            if f.lower() in names:
                found.append(Path(dirpath) / f)
    if not found:
        return None
    return min(found, key=lambda p: (len(p.parts), EXE_NAMES.index(next(n for n in EXE_NAMES if n.lower() == p.name.lower()))))


def exe_path(settings: dict) -> Path | None:
    s = str(settings.get("jy_exe") or "").strip().strip('"')
    if s:
        got = find_exe(s)                       # 可以是程序本身，也可以是剪映的安装目录
        if got:
            return got
    cands = []
    la = _local()
    if la:
        cands.append(la / "JianyingPro" / "Apps" / "JianyingPro.exe")
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if root:
            cands += [Path(root) / "JianyingPro" / "JianyingPro.exe", Path(root) / "JianyingPro" / "Apps" / "JianyingPro.exe"]
    return next((c for c in cands if c.is_file()), None)


def safe_name(text: str, limit: int = 36) -> str:
    t = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", str(text or "")).strip(" .")
    return " ".join(t.split())[:limit] or "草稿"


def unique_name(folder: Path, base: str) -> str:
    """草稿名：base + 时间，和已有的草稿不重名（从不覆盖你已有的草稿）。"""
    # 时间带到秒：剪映首页把长名字缩成“开头...最后几个字”，最后几个字得能把同一分钟做的两个草稿分开
    stamp = datetime.now().strftime("%m%d-%H%M%S")
    name = safe_name(f"{base} {stamp}", 48)
    i = 2
    while (folder / name).exists():
        name = safe_name(f"{base} {stamp}-{i}", 48)
        i += 1
    return name


# ---------- 读素材的长度、尺寸 ----------
def _ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:  # noqa: BLE001
        raise JianyingError("没有 ffmpeg（imageio-ffmpeg 没装好，重新运行 build.bat）") from e


def parse_probe(text: str) -> dict:
    """从 ffmpeg -i 的输出里读：时长（秒）、画面宽高（转过方向的）、有没有声音。"""
    out = {"duration": 0.0, "width": 0, "height": 0, "audio": False, "rotate": 0}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text or "")
    if m:
        out["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    m = re.search(r"Stream #\S+.*?Video:.*?(\d{2,5})x(\d{2,5})", text or "")
    if m:
        out["width"], out["height"] = int(m[1]), int(m[2])
    m = re.search(r"rotate\s*:\s*(-?\d+)", text or "") or re.search(r"rotation of (-?\d+(?:\.\d+)?) degrees", text or "")
    if m:
        out["rotate"] = int(float(m[1])) % 360
    if out["rotate"] in (90, 270) and out["width"]:
        out["width"], out["height"] = out["height"], out["width"]
    out["audio"] = bool(re.search(r"Stream #\S+.*?Audio:", text or ""))
    return out


def probe(path) -> dict:
    try:
        r = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(path)], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", timeout=60,
                           creationflags=0x08000000 if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as e:
        raise JianyingError(f"读不出这个文件的信息：{Path(path).name}") from e
    info = parse_probe((r.stderr or "") + (r.stdout or ""))
    if not info["duration"]:
        raise JianyingError(f"读不出这个文件有多长（可能不是视频 / 音频，或者文件坏了）：{Path(path).name}")
    return info


# ---------- 生成草稿 ----------
def library():
    try:
        import pyJianYingDraft as jy
    except ImportError as e:
        raise JianyingError("没装生成剪映草稿的组件 pyJianYingDraft（重新运行 build.bat 安装）") from e
    return jy


def us(seconds: float) -> int:
    return max(0, int(round(float(seconds) * SEC)))


class DraftBuilder:
    """一个新的剪映草稿。时间都用秒；同一条轨道上的片段按顺序放、不重叠。"""

    def __init__(self, folder: Path, name: str, width: int, height: int):
        self.jy = library()
        self.folder, self.name = Path(folder), name
        try:
            self.script = self.jy.DraftFolder(str(folder)).create_draft(name, int(width), int(height), allow_replace=False)
        except TypeError:
            self.script = self.jy.DraftFolder(str(folder)).create_draft(name, int(width), int(height))
        self._tracks: set[str] = set()
        self._ends: dict[str, int] = {}
        self.count = 0

    def track(self, kind: str, name: str) -> None:
        if name in self._tracks:
            return
        jy = self.jy
        tt = getattr(jy.TrackType, kind)
        if hasattr(self.script, "append_track") and hasattr(jy, "TrackSpec"):
            self.script.append_track(jy.TrackSpec(tt, name))
        else:                                       # 老版本的写法
            self.script.add_track(tt, name)
        self._tracks.add(name)

    def _slot(self, track: str, at: int, dur: int) -> tuple[int, int]:
        """同一条轨道上不能重叠：开始时间不早于上一段的结尾（四舍五入差的那一点点也算上）。"""
        at = max(at, self._ends.get(track, 0))
        dur = max(1, dur)
        self._ends[track] = at + dur
        return at, dur

    def video(self, path, at_s: float, dur_s: float, src_s: float, volume: float = 1.0, track: str = "主视频"):
        jy = self.jy
        self.track("video", track)
        start, want = us(max(0.0, src_s)), us(dur_s)
        # 截取的范围不能超出剪映自己读到的素材时长（12-04：ffprobe 说 10.03 秒、剪映说 9.9 秒，
        # 最后一段要截到 10.03 秒，整个草稿就失败了）。和配音那边一样，按剪映读到的时长收一收
        material, total = str(path), 0
        try:
            material = jy.VideoMaterial(str(path))
            total = int(getattr(material, "duration", 0) or 0)
        except Exception:  # noqa: BLE001
            material, total = str(path), 0
        if total > 0:
            start = min(start, max(0, total - 100_000))
            want = max(1000, min(want, total - start))
        at, dur = self._slot(track, us(at_s), want)
        kw = {"source_timerange": jy.trange(start, dur)}
        if volume != 1.0:
            kw["volume"] = float(volume)
        try:
            seg = jy.VideoSegment(material, jy.trange(at, dur), **kw)
        except TypeError:
            kw.pop("volume", None)
            seg = jy.VideoSegment(material, jy.trange(at, dur), **kw)
        self.script.add_segment(seg, track)
        self.count += 1
        return seg

    def audio(self, path, at_s: float, src_dur_s: float, speed: float = 1.0, volume: float = 1.0,
              track: str = "配音", src_start_s: float = 0.0) -> float:
        """放一段声音：素材从 src_start_s 起放 src_dur_s 秒，speed 倍速（声音长度跟着变）。返回它在时间线上占了多少秒。"""
        jy = self.jy
        self.track("audio", track)
        speed = max(0.5, min(3.0, float(speed or 1.0)))
        src, start = us(src_dur_s), us(max(0.0, src_start_s))
        # 截取的范围不能超出素材本身（2026-11-22：算出来要到 2.090 秒，素材只有 2.088 秒，整个配音就失败了）
        material, total = str(path), 0
        try:
            material = jy.AudioMaterial(str(path))
            total = int(getattr(material, "duration", 0) or 0)
        except Exception:  # noqa: BLE001
            material, total = str(path), 0
        if total > 0:
            start = min(start, max(0, total - 1000))
            src = max(1000, min(src, total - start))
        at, dur = self._slot(track, us(at_s), int(round(src / speed)))
        seg = jy.AudioSegment(material, jy.trange(at, dur), source_timerange=jy.trange(start, src),
                              volume=max(0.0, float(volume)))
        self.script.add_segment(seg, track)
        self.count += 1
        return dur / SEC

    def text(self, text: str, at_s: float, dur_s: float, track: str = "字幕", size: float = 6.0,
             y: float = -0.72, intro: str = "", bold: bool = False):
        """字幕：白字、居中、自动换行，放在画面下方（剪映里可以统一改样式）。"""
        jy = self.jy
        self.track("text", track)
        at, dur = self._slot(track, us(at_s), us(dur_s))
        style = None
        b = {"bold": True} if bold else {}
        for kw in ({"size": size, "color": (1.0, 1.0, 1.0), "align": 1, "auto_wrapping": True, "max_line_width": 0.82, **b},
                   {"size": size, "color": (1.0, 1.0, 1.0), "align": 1, **b},
                   {"size": size, "color": (1.0, 1.0, 1.0), "align": 1}):
            try:
                style = jy.TextStyle(**kw)
                break
            except TypeError:
                continue
        extra = {}
        if hasattr(jy, "TextBorder"):
            try:
                extra["border"] = jy.TextBorder(color=(0.0, 0.0, 0.0), width=40.0)
            except TypeError:
                extra = {}
        args = {"style": style, "clip_settings": jy.ClipSettings(transform_y=y)}
        try:
            seg = jy.TextSegment(text, jy.trange(at, dur), **args, **extra)
        except TypeError:
            seg = jy.TextSegment(text, jy.trange(at, dur), **args)
        anim = enum_member(getattr(jy, "TextIntro", None), intro) if intro else None
        if anim is not None:
            try:
                seg.add_animation(anim)
            except Exception:  # noqa: BLE001 —— 动画加不上就算了，字照样在
                log.debug("文字入场动画没加上：%s", intro, exc_info=True)
        self.script.add_segment(seg, track)
        self.count += 1
        return seg

    def scene_effect(self, name: str, at_s: float, dur_s: float, track: str = "特效") -> bool:
        """整个画面上加一段剪映的“画面特效”（按中文名找；没有这个特效返回 False）。"""
        jy = self.jy
        member = enum_member(getattr(jy, "VideoSceneEffectType", None), name)
        if member is None:
            return False
        self.track("effect", track)
        at, dur = self._slot(track, us(at_s), us(dur_s))
        self.script.add_effect(member, jy.trange(at, dur), track_name=track)
        return True

    def filter_all(self, name: str, at_s: float, dur_s: float, track: str = "滤镜") -> bool:
        """一段时间里加剪映的滤镜（按中文名找；没有返回 False）。"""
        jy = self.jy
        member = enum_member(getattr(jy, "FilterType", None), name)
        if member is None:
            return False
        self.track("filter", track)
        at, dur = self._slot(track, us(at_s), us(dur_s))
        self.script.add_filter(member, jy.trange(at, dur), track_name=track)
        return True

    def save(self) -> Path:
        self.script.save()
        return self.folder / self.name


def enum_member(enum, name: str):
    """剪映草稿组件里的转场 / 滤镜 / 特效 / 动画是按中文名列出来的：按名字找（找不到返回 None）。"""
    name = str(name or "").strip()
    if enum is None or not name:
        return None
    members = getattr(enum, "__members__", {}) or {}
    if name in members:
        return members[name]
    for k, v in members.items():
        if name in k or k in name:
            return v
    return None


def enum_names(enum, limit: int = 60, seed: str = "") -> list[str]:
    """某一类（转场、滤镜……）有哪些名字：太多时随便挑 limit 个（每次挑的不一样，成片不会都一个样）。"""
    import random
    names = [k for k in (getattr(enum, "__members__", {}) or {}) if k and not k.startswith("_")]
    if len(names) > limit:
        names = random.Random(seed or None).sample(names, limit)
    return names


def open_in_jianying(job, name: str, folder: Path) -> bool:
    """草稿做好以后，她自己打开剪映、打开这个草稿给你验收（设置里可以关掉；不是 Windows 就不做）。
    打不开不算这件事没做成：草稿已经在了，只在提示里说一声。"""
    from . import desktop, jy_auto
    # 只有设置里明明白白开着才打开（软件里的任务都带着这个设置；测试里造的任务没有，绝不去动真的剪映）
    if job.opts.get("jy_open_after") is not True or not desktop.available():
        return False
    job.step("在剪映里打开草稿（你在用电脑的话她先等你停下）", 0.97)
    try:
        jy_auto.open_draft(job.opts, name, Path(folder) / name, stop=job.stop.is_set,
                           progress=lambda st: job.step(f"在剪映里：{st}", 0.97),
                           hold=getattr(getattr(job, "paused", None), "is_set", None))
    except Exception as e:  # noqa: BLE001 —— 打不开剪映不影响草稿已经做好了（取消照常往上抛）
        if job.stop.is_set():
            raise
        if not isinstance(e, (jy_auto.AutoError, desktop.DesktopError)):
            log.warning("自动打开剪映时出错", exc_info=True)
        note = f"草稿做好了，但没能自动在剪映里打开：{e}"
        job.warning = f"{job.warning}；{note}" if job.warning else note
        log.info(note)
        return False
    return True

