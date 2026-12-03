"""文案配音：主人发来（或引用）一个视频卡片，说一句“导出文案改写一下、用 XX 音色配个音”，她就：

1. 按软件里“其他功能 → 导出视频文案”设好的导出规则（语音转文字的模型、语言、加标点、.srt、改写和补充要求），
   和你在界面上点“导出”一模一样地导出一份 .txt，存在下载文件夹的“文案”里；主人说了“改写”，这次一定改写；
2. 去“文案”文件夹里读刚导出的这个 .txt：主人说了改写，用里面“改写后的文案”的正文；没说，用“视频里说的话（原文）”；
   把这段文字按句子切好，以字幕的形式放到剪映时间轴上，生成一个“配音稿”剪映草稿；
3. 在剪映里自动点“文本朗读”，用你设好的音色（剪映里的音色名）给每一句配音（见 jy_auto.py）；
4. 把剪映生成的每一段配音按句子认好（本机听一遍对上是哪句），首尾拼接整齐（中间留一点气口），
   按你设的语速、音量放好，字幕跟着每段配音对齐，生成最终的“配音版”剪映草稿。你只要打开剪映验收、导出。
"""
from __future__ import annotations

import logging
import re
import shutil
from difflib import SequenceMatcher
from pathlib import Path

from . import jianying
from .jianying import JianyingError

log = logging.getLogger(__name__)

TTS_MAX = 36            # 一句配音最多多少字（太长的按逗号再切）
GAP = 0.25              # 每段配音之间留的气口（秒，按 1 倍速算）
V1_GAP = 1.5            # 配音稿草稿里字幕之间空开的距离：剪映生成的配音不会叠在一起
CHARS_PER_S = 4.2       # 估计一句话读多久


END_MARKS = "。！？!?；;…"
SOFT_MARKS = "，,、：:"
_PAIRS = {"“": "”", "‘": "’", "「": "」", "『": "』", "《": "》", "（": "）", "(": ")", "\"": "\""}


def _content(t: str) -> int:
    return len(re.findall(r"[\w一-鿿]", t or ""))


def _join_lines(t: str) -> str:
    """换行处如果句子没说完（上一行结尾不是句号这类），接上；说完了的换行当成句号。"""
    lines = [x.strip() for x in t.split("\n")]
    out = ""
    for ln in lines:
        if not ln:
            continue
        if not out:
            out = ln
        elif out[-1] in END_MARKS or out[-1] in "”’」』）)":
            out += ln
        elif out[-1] in SOFT_MARKS:
            out += ln
        else:
            out += "。" + ln if _content(ln) > 2 and _content(out.split("。")[-1]) > 6 else "，" + ln
    return out


def _sentences(t: str) -> list[str]:
    """按句号、问号、感叹号、分号、省略号切成整句（引号、括号里面的不切）。"""
    out, cur, close = [], "", []
    i = 0
    while i < len(t):
        ch = t[i]
        cur += ch
        if close and ch == close[-1]:
            close.pop()
        elif ch in _PAIRS and not (ch == "\"" and close and close[-1] == "\""):
            close.append(_PAIRS[ch])
        if ch in END_MARKS and not close:
            while i + 1 < len(t) and (t[i + 1] in END_MARKS or t[i + 1] in "”’」』"):
                i += 1
                cur += t[i]
            out.append(cur.strip())
            cur = ""
        i += 1
    if cur.strip():
        out.append(cur.strip())
    return [x for x in out if x]


def _split_long(s: str, max_chars: int) -> list[str]:
    """一句太长：在逗号处切成两半（挑最靠中间、两边都不太短的那个逗号），两半还长再接着切。
    一个逗号都没有才按字数切，而且尽量切在“的 / 了 / 和 / 但 / 就”这种词后面。"""
    if len(s) <= max_chars:
        return [s]
    cuts = [i + 1 for i, ch in enumerate(s[:-1]) if ch in SOFT_MARKS and _content(s[:i + 1]) >= 4
            and _content(s[i + 1:]) >= 4]
    if not cuts:
        soft = [i + 1 for i, ch in enumerate(s[:-1]) if ch in "的了和但就而且也都还又在把被给让跟与及或" and 8 <= i + 1 <= len(s) - 6]
        cuts = soft or [max_chars]
    mid = len(s) / 2
    cut = min(cuts, key=lambda c: abs(c - mid))
    return _split_long(s[:cut].strip(), max_chars) + _split_long(s[cut:].strip(), max_chars)


def split_for_tts(text: str, max_chars: int = TTS_MAX) -> list[str]:
    """文案 → 一句句要配音的话（剪映一句一句读，读完接下一句）：
    按整句切（句号、问号、感叹号、分号、省略号），换行处句子没说完就接上；
    “第一，”这种只有半句的、“好。”这种一两个字的，和后面一句并在一起读，免得读得一顿一顿；
    太长的句子在最靠中间的逗号处切开，不在词中间硬切。"""
    t = re.sub(r"#\S+", " ", str(text or ""))              # 话题标签不读
    t = re.sub(r"[ \t\u3000]+", " ", t).strip()
    t = _join_lines(t)
    rough = _sentences(t)
    merged: list[str] = []
    carry = ""
    for x in rough:
        x = (carry + x) if carry else x
        carry = ""
        if (x[-1] in SOFT_MARKS or _content(x) <= 2) and len(x) < max_chars:
            carry = x                                  # 半句 / 太短：并到下一句
            continue
        merged.append(x)
    if carry:
        if merged and len(merged[-1]) + len(carry) <= max_chars:
            merged[-1] += carry
        else:
            merged.append(carry)
    out = []
    for x in merged:
        out += _split_long(x, max_chars)
    return [x for x in out if re.search(r"[\w一-鿿]", x)]


def caption_parts(text: str, at: float, dur: float, max_chars: int = 18) -> list[tuple[str, float, float]]:
    """一句配音的字幕：短的整句一条；长的按逗号拆成几条，按字数分配这一句配音的时间（首尾相接，盖满这一句）。
    返回 [(字幕, 开始, 长度)]。"""
    if len(text) <= max_chars or dur <= 0:
        return [(text, at, dur)]
    parts, cur = [], ""
    for piece in re.split(r"(?<=[，,、：:；;])", text):
        if cur and len(cur) + len(piece) > max_chars:
            parts.append(cur)
            cur = ""
        cur += piece
    if cur:
        parts.append(cur)
    parts = [p for p in (x.strip() for x in parts) if p]
    if len(parts) <= 1:
        return [(text, at, dur)]
    weights = [max(1, _content(p)) for p in parts]
    total = float(sum(weights))
    out, t = [], at
    for i, (p, w) in enumerate(zip(parts, weights)):
        d = dur * w / total if i < len(parts) - 1 else at + dur - t
        out.append((p, round(t, 3), round(d, 3)))
        t += d
    return out


def estimate(s: str) -> float:
    return max(1.2, len(s) / CHARS_PER_S + 0.4)


def _sq(t: str) -> str:
    return re.sub(r"[\W_]+", "", str(t or "")).lower()


def match_clips(clips: list[Path], sentences: list[str], heard: dict[str, str]) -> dict[int, Path]:
    """每一段配音是哪一句：听出来的字和句子最像的配在一起（一句只配一段）。heard：{配音文件: 听出来的字}。
    听不出来（语音组件没装）时，数量一样就按生成的先后顺序配。"""
    if not heard and len(clips) == len(sentences):
        return {i: c for i, c in enumerate(clips)}
    pairs = []
    for ci, c in enumerate(clips):
        h = _sq(heard.get(str(c), ""))
        if not h:
            continue
        for si, s in enumerate(sentences):
            pairs.append((SequenceMatcher(None, h, _sq(s)).ratio(), si, ci))
    pairs.sort(reverse=True)
    out, used = {}, set()
    for score, si, ci in pairs:
        if score < 0.45 or si in out or ci in used:
            continue
        out[si] = clips[ci]
        used.add(ci)
    if len(out) < len(sentences) and len(clips) == len(sentences) and not used:
        return {i: c for i, c in enumerate(clips)}
    # 剩下没对上的句子和配音一样多：按生成的先后顺序配（读得太离谱认不出来的那句，后面会检查出来、重读）
    rest_s = [i for i in range(len(sentences)) if i not in out]
    rest_c = [c for k, c in enumerate(clips) if k not in used]
    if rest_s and len(rest_s) == len(rest_c):
        out.update(dict(zip(rest_s, rest_c)))
    return out


# ---------- 每段配音：去掉头尾和句中的长停顿、检查读错 / 卡顿 ----------
SILENCE_DB = -38          # 比这还轻的算没声音
MIN_PAUSE = 0.30          # 句子里超过这么久的停顿剪短
KEEP_PAUSE = 0.12         # 剪短以后留的一点气口
EDGE = 0.05               # 头尾留一点，免得吃字
MATCH_OK = 0.5            # 听出来的字和句子像到这个程度才算读对
SLOW_PER_CHAR = 0.55      # 一个字读了这么久以上（秒）：多半卡住了


def parse_silences(text: str) -> list[tuple[float, float]]:
    """ffmpeg silencedetect 的输出 → [(没声音的开始, 结束)]。"""
    out, start = [], None
    for m in re.finditer(r"silence_(start|end):\s*(-?\d+(?:\.\d+)?)", text or ""):
        v = max(0.0, float(m.group(2)))
        if m.group(1) == "start":
            start = v
        elif start is not None:
            out.append((start, v))
            start = None
    if start is not None:
        out.append((start, float("inf")))
    return out


def silences(path) -> list[tuple[float, float]]:
    """这段配音里哪些地方没声音。用不了 ffmpeg 就返回空（整段照用）。"""
    import os
    import subprocess
    try:
        r = subprocess.run([jianying._ffmpeg(), "-hide_banner", "-nostats", "-i", str(path), "-af",
                            f"silencedetect=noise={SILENCE_DB}dB:d=0.2", "-f", "null", "-"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=60,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        return parse_silences((r.stderr or "") + (r.stdout or ""))
    except Exception as e:  # noqa: BLE001
        log.info("没能找配音里的停顿（整段照用）：%s", e)
        return []


def speech_pieces(dur: float, sil: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """去掉头尾的空白、把句子中间的长停顿剪短：返回要用的几段 [(开始, 结束)]（秒，素材里的位置）。"""
    dur = float(dur)
    talk, t = [], 0.0
    for a, b in sorted(sil):
        a, b = max(0.0, a), min(dur, b)
        if a > t:
            talk.append((t, a))
        t = max(t, b)
    if t < dur:
        talk.append((t, dur))
    talk = [(a, b) for a, b in talk if b - a >= 0.04]
    if not talk:
        return [(0.0, dur)]
    pieces = [[max(0.0, talk[0][0] - EDGE), talk[0][1]]]
    for a, b in talk[1:]:
        if a - pieces[-1][1] <= MIN_PAUSE:
            pieces[-1][1] = b                              # 短停顿：照留着，是自然的气口
        else:
            pieces[-1][1] += KEEP_PAUSE / 2                # 长停顿：剪短，只留一点
            pieces.append([a - KEEP_PAUSE / 2, b])
    pieces[-1][1] = min(dur, pieces[-1][1] + EDGE)
    return [(round(a, 3), round(b, 3)) for a, b in pieces]


def clip_problem(sentence: str, heard: str, speech_s: float) -> str:
    """这段配音像不像读对了：读错字（听出来的和句子差太多）、卡顿（同一截读了两遍、一个字读很久）。没问题返回空。"""
    s, h = _sq(sentence), _sq(heard)
    if h:
        if SequenceMatcher(None, h, s).ratio() < MATCH_OK:
            return f"听起来像“{heard[:20]}”，可能读错了"
        m = re.search(r"(.{2,6})\1", h)
        if m and m.group(0) not in s:
            return f"“{m.group(1)}”读了两遍，可能卡了一下"
    if len(s) >= 4 and speech_s / len(s) > SLOW_PER_CHAR:
        return "读得特别慢，中间可能卡住了"
    return ""


def layout_pieces(sentences: list[str], pieces: dict[int, list[tuple[float, float]]], speed: float = 1.0,
                  start: float = 0.3, gap: float = GAP) -> list[dict]:
    """每一句放在哪：一句可能是剪掉长停顿以后的几小段，首尾相接；字幕盖住这一句的所有小段。
    返回 [{i, text, at, dur, parts: [{src, len, at}]}]。"""
    out, t = [], start
    speed = max(0.5, min(3.0, float(speed or 1.0)))
    for i, s in enumerate(sentences):
        if i not in pieces:
            continue
        at, parts = t, []
        for a, b in pieces[i]:
            parts.append({"src": a, "len": b - a, "at": t})
            t += (b - a) / speed
        out.append({"i": i, "text": s, "at": at, "dur": t - at, "parts": parts})
        t += gap / speed
    return out


def layout(sentences: list[str], durations: dict[int, float], speed: float = 1.0, start: float = 0.3,
           gap: float = GAP) -> list[dict]:
    """每一句在成片里放在哪：配音首尾相接（中间一点气口），字幕和配音一样长。没有配音的句子跳过。
    返回 [{i, text, at, dur}]（dur 是按 speed 倍速放完的长度）。"""
    out, t = [], start
    speed = max(0.5, min(3.0, float(speed or 1.0)))
    for i, s in enumerate(sentences):
        if i not in durations:
            continue
        d = durations[i] / speed
        out.append({"i": i, "text": s, "at": t, "dur": d})
        t += d + gap / speed
    return out


def pick_text(got: dict, use_rewrite: bool) -> tuple[str, str]:
    """从导出的 .txt 里挑要配音的文字：返回（文字, 用的是哪一段）。说了改写用改写后的正文，没说用原文；
    原文是空的（视频里没人说话）用视频简介。"""
    if use_rewrite and got.get("rewritten"):
        return got["rewritten"], "改写后的文案"
    if got.get("original"):
        return got["original"], "原文"
    if got.get("desc"):
        return got["desc"], "视频简介"
    return "", ""


def remember_voices(tools, names, clones=None) -> None:
    """把这次在剪映“朗读”里见过的音色名（和你克隆好的音色）记进设置（以前记过的留着，新的加在后面）。"""
    if not (names or clones) or not callable(getattr(tools, "save_settings", None)):
        return
    try:
        saved = tools.settings()
        saved = saved if isinstance(saved, dict) else {}
        change = {}
        for key, got in (("jy_voices", names or []), ("jy_clone_voices", clones or [])):
            old = saved.get(key) if isinstance(saved.get(key), list) else []
            new = [n for n in got if n not in old]
            if new:
                change[key] = old + new
        if change:
            tools.save_settings(change)
    except Exception:  # noqa: BLE001 —— 记不下来不影响配音
        log.warning("记剪映音色名失败", exc_info=True)


def listen(clips: list) -> dict[str, str]:
    """每段配音听一遍，认出读的是什么（本机语音转文字）。听不了返回空（按生成顺序配）。"""
    heard = {}
    try:
        from ..tools.asr import transcribe
        for c in clips:
            segs_c, _ = transcribe(str(c), "base", "zh")
            heard[str(c)] = "".join(x["text"] for x in segs_c)
    except Exception as e:  # noqa: BLE001 —— 听不了就按顺序配
        log.info("没能听配音认句子（按生成顺序配）：%s", e)
        heard = {}
    return heard


def measure(clip, sentence: str, heard: str) -> dict | None:
    """一段配音：多长、去掉停顿以后用哪几段、像不像读对了。读不出来返回 None。"""
    try:
        dur = jianying.probe(clip)["duration"]
    except JianyingError:
        return None
    pieces = speech_pieces(dur, silences(clip))
    speech = sum(b - a for a, b in pieces)
    problem = clip_problem(sentence, heard, speech)
    score = SequenceMatcher(None, _sq(heard), _sq(sentence)).ratio() if heard else 0.5
    return {"clip": clip, "dur": dur, "pieces": pieces, "problem": problem, "score": score}


def reread(job, opts: dict, drafts: Path, base: str, voice: str, texts: list[str], info: dict | None = None) -> dict[int, dict]:
    """把读错 / 卡住的几句单独做一个草稿，再让剪映读一遍。返回 {第几句（在 texts 里）: measure 的结果}。"""
    from . import jy_auto
    name = jianying.unique_name(drafts, f"她的重读 {base[:10]}")
    b = jianying.DraftBuilder(drafts, name, 1080, 1920)
    t = 0.5
    for s in texts:
        b.text(s, t, estimate(s), track="朗读")
        t += estimate(s) + V1_GAP
    b.save()
    clips = jy_auto.read_aloud(opts, name, voice, len(texts), texts, drafts / name, stop=job.stop.is_set,
                               progress=lambda st: job.step(f"在剪映里重读：{st}", job.progress),
                               hold=job.paused.is_set, **({"info": info} if info is not None else {}))
    heard = listen(clips)
    mapping = match_clips(clips, texts, heard)
    out = {}
    for k, c in mapping.items():
        m = measure(c, texts[k], heard.get(str(c), ""))
        if m:
            out[k] = m
    return out


def run_voiceover_job(tools, job) -> None:
    from ..tools.jobs import read_text_export
    from . import jy_auto
    opts = job.opts
    drafts = jianying.drafts_dir(opts)
    use_rw = opts.get("rewrite") is True                  # 主人说了改写（界面上勾了“改写”）才用改写后的文案
    saved = tools.settings() if callable(getattr(tools, "settings", None)) else {}
    saved = saved if isinstance(saved, dict) else {}
    how = str(opts.get("how") or "").strip()
    # 1. 和“其他功能 → 导出视频文案”一模一样地导出：软件里设好的导出规则照用；主人说了改写就一定改写
    # 配音要读出来：语音转写里的同音错别字（2026-11-22 草稿里就有）一定先让大模型改掉（不增删内容），
    # 改写也在改好错字的文字上改
    # 这个视频的文案以前导出过（下载文件夹的“文案”里有）：直接用本地的，不再下载、改写（reuse）
    job.opts = {**opts, "rewrite": use_rw or bool(saved.get("rewrite")), "polish": True, "reuse": True,
                **({"rewrite_extra": how[:300]} if how else {})}
    job.span = (0.0, 0.3)
    try:
        if str(opts.get("given_text") or "").strip():
            # 直接给了文案（本地视频做成片时）：存成一份 txt，照导出的格式，后面一样读
            job.step("用给的文案", 0.0)
            out = tools.out_dir("文案")
            txt = out / f"{jianying.safe_name(job.title or Path(str(job.url)).stem or '文案', 30)}.txt"
            txt.write_text(f"标题：{job.title or Path(str(job.url)).stem}\n\n———— 视频里说的话（原文） ————\n"
                           f"{str(opts['given_text']).strip()}\n", "utf-8")
            job.files = [str(txt)]
            job.note = "给的文案"
        else:
            job.step("按软件的导出规则导出视频文案", 0.0)
            txt = tools.export_text(job)
    finally:
        job.span = (0.0, 1.0)
    exported = [f for f in job.files if f]
    source = job.note or ""
    # 2. 去“文案”文件夹里读刚才导出的 .txt
    job.step(f"读刚导出的文案：{Path(txt).name}", 0.31)
    try:
        got = read_text_export(txt)
    except OSError as e:
        raise JianyingError(f"刚导出的文案文件读不了（{Path(txt).name}）：{e}") from e
    meta = {"title": got["title"] or job.title}
    job.title = meta["title"] or job.url
    text, used = pick_text(got, use_rw)
    if use_rw and used != "改写后的文案" and text:
        w = f"说了要改写，但改写没成功（文案里没有改写后的正文），这次用{used}配的音"
        job.warning = f"{job.warning}；{w}" if job.warning else w
    if not text:
        raise JianyingError(f"导出的文案里没有可以配音的文字（视频里没有人说话、也没有简介）：{Path(txt).name}")
    sentences = split_for_tts(text)
    if not sentences:
        raise JianyingError("文案切不出能读的句子")
    log.info("文案配音：用 %s 里的%s（%s 句）：%s…", Path(txt).name, used, len(sentences), text[:40].replace("\n", " "))
    base = jianying.safe_name(meta.get("title") or "配音文案", 30)
    job.step("生成配音稿草稿", 0.33)
    v1 = jianying.unique_name(drafts, f"她的配音稿 {base[:16]}")
    b1 = jianying.DraftBuilder(drafts, v1, 1080, 1920)
    t = 0.5
    for s in sentences:
        b1.text(s, t, estimate(s), track="朗读")
        t += estimate(s) + V1_GAP
    b1.save()
    voice = str(opts.get("voice") or opts.get("jy_voice") or "").strip()
    speed = max(0.5, min(3.0, float(opts.get("speed") or opts.get("jy_speed") or 1.0)))     # 剪映里变速后还听得清的范围
    vol = opts.get("volume") if opts.get("volume") not in (None, "") else opts.get("jy_volume")
    volume = max(0.0, min(2.0, float(vol if vol not in (None, "") else 100) / 100.0))
    job.step(f"在剪映里点“文本朗读”（{voice or '剪映默认音色'}）", 0.4)
    info: dict = {}
    try:
        clips = jy_auto.read_aloud(opts, v1, voice, len(sentences), sentences, drafts / v1, stop=job.stop.is_set,
                                   progress=lambda st: job.step(f"在剪映里：{st}", job.progress), info=info,
                                   hold=job.paused.is_set)
    except (jy_auto.AutoError, jy_auto.desktop.UserMoved) as e:
        remember_voices(tools, info.get("voices"), info.get("clones"))
        if job.stop.is_set():
            raise
        raise JianyingError(f"{e}。配音稿已经放在剪映草稿「{v1}」里了：可以自己打开它、全选字幕点“文本朗读”，"
                            "或者再让她做一次") from e
    remember_voices(tools, info.get("voices"), info.get("clones"))
    # 语速 / 音量已经在剪映的音色设置里调好了：成品草稿里就不再调一遍（不然变成两倍）
    tts_speed, tts_volume = speed, volume
    if info.get("speed_set"):
        speed = 1.0
    if info.get("volume_set"):
        volume = 1.0
    if info.get("points"):
        log.info("文案配音：剪映问了要不要消耗积分，确认了：%s", info["points"])
    asked_voice, voice = voice, str(info.get("voice") or voice)
    job.step("认出每段配音是哪一句", 0.8)
    heard = listen(clips)
    mapping = match_clips(clips, sentences, heard)
    measured = {i: measure(c, sentences[i], heard.get(str(c), "")) for i, c in mapping.items()}
    measured = {i: m for i, m in measured.items() if m}
    bad = {i: m["problem"] for i, m in measured.items() if m["problem"]}
    if bad and opts.get("retry", True) is not False:
        # 有几句读错 / 卡住了：只把这几句再让剪映读一遍，哪一遍好用哪一遍
        job.step(f"有 {len(bad)} 句可能读错或卡住了，让剪映再读一遍这几句", 0.84)
        log.info("文案配音：这几句要重读：%s", "；".join(f"{sentences[i][:12]}（{p}）" for i, p in bad.items()))
        try:
            info2: dict = {}
            again = reread(job, opts, drafts, base, voice, [sentences[i] for i in bad], info=info2)
            if bool(info2.get("speed_set")) != bool(info.get("speed_set")) \
                    or bool(info2.get("volume_set")) != bool(info.get("volume_set")):
                log.info("重读时剪映里的语速 / 音量没调成和第一遍一样，用第一遍的")
                again = {}
        except (jy_auto.AutoError, jy_auto.desktop.UserMoved, JianyingError) as e:
            if job.stop.is_set():
                raise
            log.info("重读没成功（用第一遍的）：%s", e)
            again = {}
        for k, i in enumerate(bad):
            m2 = again.get(k)
            if m2 and (not m2["problem"] or m2["score"] > measured[i]["score"]):
                measured[i], mapping[i] = m2, m2["clip"]
    durations = {i: m["dur"] for i, m in measured.items()}
    if not durations:
        raise JianyingError(f"剪映生成的配音读不出来。配音稿在剪映草稿「{v1}」里")
    job.step("去掉停顿、把配音拼接整齐、对好字幕", 0.92)
    plan = layout_pieces(sentences, {i: m["pieces"] for i, m in measured.items()}, speed)
    cut = sum(m["dur"] - sum(b - a for a, b in m["pieces"]) for m in measured.values())
    v2 = jianying.unique_name(drafts, f"她的配音 {base[:16]}")
    # 剪映生成的配音可能在它自己的缓存里（以后可能被清掉）：复制一份到软件的“配音”文件夹，草稿引用这一份
    keep_dir = tools.out_dir("配音") / v2
    keep_dir.mkdir(parents=True, exist_ok=True)
    for i in list(mapping):
        src = Path(mapping[i])
        dst = keep_dir / f"{i + 1:02d}{src.suffix.lower() or '.wav'}"
        try:
            shutil.copy2(src, dst)
            mapping[i] = dst
        except OSError as e:
            log.info("配音文件复制不了（草稿直接用剪映那边的）：%s", e)
    b2 = jianying.DraftBuilder(drafts, v2, 1080, 1920)
    for p in plan:
        for part in p["parts"]:
            b2.audio(mapping[p["i"]], part["at"], part["len"], speed=speed, volume=volume, src_start_s=part["src"])
        for cap, cat, cdur in caption_parts(p["text"], p["at"], p["dur"]):
            b2.text(cap, cat, cdur)                     # 字幕跟着这一句的配音走：长句按逗号拆开、按字数分时间
    path = b2.save()
    # 给“成片”（edit/produce.py）用：配音每一段放在哪、用哪个文件、字幕，合进带画面的成片草稿
    job.vo = {"plan": plan, "mapping": {i: str(p) for i, p in mapping.items()}, "speed": speed, "volume": volume,
              "draft": v2, "text_file": str(txt), "title": meta.get("title") or ""}
    if opts.get("open", True) is not False:
        jianying.open_in_jianying(job, v2, drafts)      # 打开做好的配音版草稿给你验收
    total = (plan[-1]["at"] + plan[-1]["dur"]) if plan else 0
    missing = [sentences[i] for i in range(len(sentences)) if i not in durations]
    job.files = [str(path), *exported, str(keep_dir)]
    job.note = (f"剪映草稿「{v2}」：{len(plan)} 段配音首尾接好、字幕对齐，一共 {int(total // 60)} 分 {int(total % 60)} 秒"
                f"（音色 {voice or '剪映默认'}、{tts_speed:g} 倍速、音量 {int(round(tts_volume * 100))}%"
                + ("，语速音量在剪映的音色设置里调的" if info.get("speed_set") or info.get("volume_set") else "") + "）；"
                + (f"你说的「{asked_voice}」剪映里叫「{voice}」，用的是它；" if asked_voice and voice != asked_voice else "")
                + (f"去掉了 {cut:.1f} 秒的空白和停顿；" if cut >= 0.1 else "")
                + f"配音用的是导出的文案里的{used}（{Path(txt).name}）；文字来源：{source}")
    still = [(i, m["problem"]) for i, m in sorted(measured.items()) if m["problem"]]
    if still:
        w = (f"有 {len(still)} 句听着可能读错或卡住了（重读过一次还是这样），在剪映里听一下："
             + "；".join(f"第 {i + 1} 句“{sentences[i][:14]}”{p}" for i, p in still[:5]))
        job.warning = f"{job.warning}；{w}" if job.warning else w
    if missing:
        w = f"有 {len(missing)} 句没配上音：" + "；".join(m[:16] for m in missing[:5])
        job.warning = f"{w}；{job.warning}" if job.warning else w
    log.info("文案配音：%s", job.note)
