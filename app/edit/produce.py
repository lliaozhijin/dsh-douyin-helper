"""一句话出成片：剪视频 + 文案配音合在一起（MCP 工具 jianying_make_video 背后就是这个，见 app/mcp/jianying_server.py）。

两种情况：
- 有文案可以配音（抖音 / 网页视频地址：导出它的文案；或者直接给了 text）：
  1) 拿到视频原文件（地址就先按原画质下载；本地文件直接用）；
  2) 照“文案配音”的做法：导出文案（说了改写就改写）→ 在剪映里用指定音色朗读 → 认出每一句、去掉停顿、对齐字幕；
  3) 生成一个“成片”草稿：画面轨放视频（比配音短就接着循环、长就截到配音结束），原声默认静音，
     配音轨、字幕轨照第 2 步的时间放；说了转场 / 滤镜就加（剪映草稿组件支持的才加，不支持就说一声）；
  4) 在剪映里打开成片草稿给你看；说了要导出成视频，就在剪映里点“导出”（导出没成功不算这件事失败：草稿已经在了）。
- 只有本地素材、没有文案：按“剪视频”的做法（听素材里说的话，按要求挑段落、加字幕）出一个草稿。

同一时间只有一件剪映的活在做（见 lock.py）；同一件事（同样的素材、同样的要求）半小时内只做一次。
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from . import jianying
from .jianying import JianyingError

log = logging.getLogger(__name__)

VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".flv")


def is_url(s: str) -> bool:
    return bool(re.match(r"https?://", str(s or "").strip(), re.I)) or "douyin.com" in str(s or "")


def mode_of(source: str, opts: dict) -> str:
    """auto：有地址或者给了文案就“配音成片”，只有本地素材就“剪视频”。"""
    m = str(opts.get("mode") or "auto")
    if m in ("cut", "voiceover"):
        return m
    if is_url(source) or str(opts.get("text") or "").strip():
        return "voiceover"
    return "cut"


def video_spans(video_dur: float, total: float) -> list[tuple[float, float, float]]:
    """画面怎么铺满配音那么长：[(放在时间线上的起点, 长度, 从素材第几秒开始)]。素材比配音短就从头再接一遍。"""
    out: list[tuple[float, float, float]] = []
    if video_dur <= 0.2 or total <= 0:
        return out
    t = 0.0
    while t < total - 0.05:
        n = min(video_dur, total - t)
        out.append((t, n, 0.0))
        t += n
        if len(out) > 60:
            break
    return out


def _enum_member(enum, name: str):
    return jianying.enum_member(enum, name)


def _source_video(tools, job, source: str) -> Path:
    """要放进成片的视频文件：地址就先按原画质下载（不带水印）。"""
    if not is_url(source):
        p = Path(source)
        if p.is_dir():
            vids = sorted((f for f in p.iterdir() if f.suffix.lower() in VIDEO_EXT), key=lambda f: f.stat().st_mtime)
            if not vids:
                raise JianyingError(f"文件夹里没有视频：{p}")
            return vids[-1]
        if not p.exists():
            raise JianyingError(f"找不到这个视频文件：{p}")
        return p
    from ..tools.jobs import Job
    sub = Job("video", source, {"format": "best", "douyin_best": True})
    sub.stop, sub.paused = job.stop, job.paused
    sub.step = lambda stage, progress=None: job.step(f"下载原视频：{stage}", job.progress)
    tools._download(sub)
    vids = [Path(f) for f in sub.files if Path(f).suffix.lower() in VIDEO_EXT and Path(f).exists()]
    if not vids:
        raise JianyingError("原视频没下载下来")
    job.title = sub.title or job.title
    return vids[0]


# 主人要的是“口播精剪 / 去口误”这类按说的话剪的：还是走剪视频（cut.py）那套，它会按每个字的时间去停顿
SPEECH_EDIT = re.compile(r"口播|精剪|停顿|口误|说错|重复|气口")


def _director_style(tools, job, opts: dict) -> dict:
    """主人私信让她做配音成片、又没说音色 / 语速 / 字幕 / 原声 / 转场 / 滤镜：让大模型定，不用软件界面里的默认设置。"""
    from .direct import catalog, choose_style, owner_said
    fixed = owner_said(opts)
    if all(k in fixed for k in ("voice", "speed", "subtitles", "original_audio", "transition", "filter")):
        return {**opts, "jy_voice": "", "jy_speed": 1.0, "jy_volume": 100}
    agent = getattr(tools, "agent", None)
    if agent is None:
        raise JianyingError("没有可用的大模型，想不了怎么做")
    cfg = tools.settings() if callable(getattr(tools, "settings", None)) else {}
    cfg = cfg if isinstance(cfg, dict) else {}
    voices = [str(v) for v in (cfg.get("jy_voices") or []) if str(v).strip()]
    if opts.get("voice_clone"):
        voices += [str(v) for v in (cfg.get("jy_clone_voices") or []) if str(v).strip()]
    job.step("大模型在想配什么音色、要不要转场滤镜", 0.01)
    style = choose_style(agent.brain.router, str(opts.get("brief") or opts.get("how") or ""), fixed, voices,
                         catalog(jianying.library(), seed=getattr(job, "id", "")), str(job.title or job.url))
    log.info("配音成片，大模型定的：%s", style)
    return {**opts, **style, "volume": fixed.get("volume") or 100, "jy_voice": "", "jy_speed": 1.0, "jy_volume": 100}


def run_make_job(tools, job) -> None:
    opts = dict(job.opts or {})
    source = job.url
    mode = mode_of(source, opts)
    if mode == "cut":
        if opts.get("director") and not SPEECH_EDIT.search(str(opts.get("brief") or opts.get("how") or "")):
            # 主人私信让她剪：没说的都由大模型自己定（不用软件界面里的默认设置），见 direct.py
            from .direct import run_direct_job
            job.step("只有素材、没有文案：她来构思怎么剪", 0.02)
            run_direct_job(tools, job)
            return
        from .cut import run_cut_job
        job.step("只有素材、没有文案：按要求剪视频", 0.02)
        run_cut_job(tools, job)
        return
    if opts.get("director"):
        opts = _director_style(tools, job, opts)
        job.opts = opts
    drafts = jianying.drafts_dir(opts)
    job.span = (0.0, 0.12)
    try:
        job.step("准备视频（原画质）", 0.0)
        video = _source_video(tools, job, source)
    finally:
        job.span = (0.0, 1.0)
    info = jianying.probe(video)
    vdur = float(info.get("duration") or 0)
    width, height = int(info.get("width") or 1080), int(info.get("height") or 1920)
    # 2. 配音：和“文案配音”一模一样（导出 / 改写文案、剪映朗读、对齐），只是先不打开那个只有声音的草稿
    from .voiceover import run_voiceover_job
    job.opts = {**opts, "open": False}
    if str(opts.get("text") or "").strip():
        job.opts["given_text"] = str(opts["text"])
    job.span = (0.12, 0.88)
    try:
        run_voiceover_job(tools, job)
    finally:
        job.span = (0.0, 1.0)
        job.opts = opts
    vo = getattr(job, "vo", None) or {}
    plan = vo.get("plan") or []
    if not plan:
        raise JianyingError("配音没做出来，成片做不了")
    total = plan[-1]["at"] + plan[-1]["dur"] + 0.4
    # 3. 成片草稿：画面 + 配音 + 字幕
    job.step("把画面、配音、字幕合成成片草稿", 0.9)
    base = jianying.safe_name(vo.get("title") or job.title or "成片", 30)
    name = jianying.unique_name(drafts, f"她的成片 {base[:16]}")
    b = jianying.DraftBuilder(drafts, name, width, height)
    orig = max(0.0, min(1.0, float(opts.get("original_audio") or 0.0)))     # 原声默认静音
    spans = video_spans(vdur, total)
    if not spans:
        raise JianyingError(f"读不出视频有多长：{video.name}")
    notes = []
    for at, n, src in spans:
        b.video(video, at, n, src, volume=orig)
    jy = b.jy
    tr = _enum_member(getattr(jy, "TransitionType", None), str(opts.get("transition") or ""))
    if opts.get("transition") and len(spans) > 1:
        if tr is None:
            notes.append(f"剪映草稿组件里没有叫「{opts['transition']}」的转场，没加")
        else:
            try:
                segs = b.script.tracks["主视频"].segments if hasattr(b.script, "tracks") else []
                for seg in segs[:-1]:
                    seg.add_transition(tr)
            except Exception as e:  # noqa: BLE001
                notes.append(f"转场没加上：{str(e)[:60]}")
    if opts.get("filter"):
        flt = _enum_member(getattr(jy, "FilterType", None), str(opts["filter"]))
        if flt is None:
            notes.append(f"剪映草稿组件里没有叫「{opts['filter']}」的滤镜，没加")
        else:
            try:
                b.track("filter", "滤镜")
                b.script.add_filter(flt, jy.trange(0, jianying.us(total)), track_name="滤镜")
            except Exception as e:  # noqa: BLE001
                notes.append(f"滤镜没加上：{str(e)[:60]}")
    from .voiceover import caption_parts
    with_subs = opts.get("subtitles", True) is not False
    for p in plan:
        for part in p["parts"]:
            b.audio(vo["mapping"][p["i"]], part["at"], part["len"], speed=vo["speed"], volume=vo["volume"],
                    src_start_s=part["src"])
        if with_subs:
            for cap, cat, cdur in caption_parts(p["text"], p["at"], p["dur"]):
                b.text(cap, cat, cdur)
    path = b.save()
    job.files = [str(path)] + [f for f in job.files if f and f != str(path)]
    # 4. 打开给你看；说了导出就导出成视频
    jianying.open_in_jianying(job, name, drafts)
    if opts.get("export"):
        job.step("在剪映里导出成片", 0.95)
        try:
            from . import jy_auto
            out = jy_auto.export_draft(opts, name, drafts, stop=job.stop.is_set,
                                       progress=lambda st: job.step(f"导出：{st}", job.progress))
            if out:
                job.files.insert(0, str(out))
        except Exception as e:  # noqa: BLE001 —— 导出没成功：草稿已经在了，打开剪映点“导出”就行
            if job.stop.is_set():
                raise
            notes.append(f"成片没导出成视频（{str(e)[:80]}）：草稿在剪映里打开了，点右上角“导出”就行")
    loops = len(spans)
    job.note = (f"剪映成片草稿「{name}」：一共 {int(total // 60)} 分 {int(total % 60)} 秒，"
                + ("画面循环了 %d 遍、" % loops if loops > 1 else "")
                + ("原声静音、" if orig == 0 else f"原声音量 {int(orig * 100)}%、")
                + "配音和字幕对齐；" + (job.note or ""))
    if notes:
        job.warning = "；".join([job.warning] + notes if job.warning else notes)
    log.debug("成片：%s", job.note)
