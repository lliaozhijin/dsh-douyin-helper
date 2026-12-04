"""她当导演：主人私信里一句话（“帮我把 D:/测试 剪个宣传片，配音、转场你自由发挥”），大模型自己构思整条片子。

和“剪视频”（cut.py，按说的话挑句子）不一样，这里大模型要定的是一整套：
用哪些素材、每段从第几秒到第几秒、什么顺序、多长；要不要配音、配音文案、用哪个音色、语速；
片段之间的转场、整体滤镜、画面特效、开头标题、每段画面上的配文（和文字入场动画）、要不要字幕、原声留多大。

主人说了的（音色、语速、多长、转场、滤镜、字幕、原声）就照主人的，没说的全由大模型按自己的想法定：
这里不用软件“其他功能 → 剪映”里设的默认音色 / 语速 / 时长（那些只给在软件界面上点的任务用）。

大模型看到的：每个素材的时长、画面大小、里面说的话（带时间）；分配的模型能看图的话，每个素材再给它看一帧画面。
剪映草稿组件里有的转场 / 滤镜 / 特效 / 文字动画名字随机挑一些给它选（不在里面的名字不用，免得草稿出错）。
贴纸要剪映素材库里的编号，草稿组件里用不了：主人要贴纸就用配文 + 特效代替，并且如实说一声。
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
from pathlib import Path

from . import jianying
from .cut import chunk_words, fmt_t, listen_files, resolve_sources, sentence_list
from .jianying import JianyingError

log = logging.getLogger(__name__)

DIRECT_STEPS = [("read", "读素材"), ("model", "准备语音识别模型"), ("listen", "听素材里说的话"), ("look", "看素材画面"),
                ("think", "大模型构思怎么剪"), ("voice", "配音"), ("draft", "在剪映里摆好时间线"), ("open", "打开剪映")]
MAX_CLIPS = 40
MIN_CLIP = 0.4
MAX_FRAMES = 12
TTS_CHARS_PER_S = 4.5          # 剪映朗读大概一秒读几个字（让大模型估配音多长）
OWNER_KEYS = ("voice", "speed", "volume", "seconds", "transition", "filter", "subtitles", "original_audio")


def owner_said(opts: dict) -> dict:
    """主人在私信里明确说了的设置（命令那边只有主人说了才会写进来）。软件界面里的默认设置（jy_voice 这些）不算。"""
    out = {}
    for k in OWNER_KEYS:
        v = opts.get(k)
        if v is None or v == "" or (k in ("seconds", "speed", "volume") and not _num(v)):
            continue
        out[k] = v
    return out


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def grab_frame(path: Path, at: float) -> bytes:
    """素材第 at 秒的一帧（小图 JPEG）；取不到返回空。"""
    try:
        r = subprocess.run([jianying._ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{max(0.0, at):.2f}",
                            "-i", str(path), "-frames:v", "1", "-vf", "scale=360:-2", "-f", "image2pipe",
                            "-vcodec", "mjpeg", "-"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        return r.stdout if r.returncode == 0 and r.stdout[:2] == b"\xff\xd8" else b""
    except Exception:  # noqa: BLE001
        return b""


def catalog(jy, seed: str = "") -> dict:
    """剪映草稿组件里有的转场 / 滤镜 / 画面特效 / 文字入场动画（每样随机挑一些名字）。"""
    return {"transition": jianying.enum_names(getattr(jy, "TransitionType", None), 50, seed),
            "filter": jianying.enum_names(getattr(jy, "FilterType", None), 40, seed),
            "effect": jianying.enum_names(getattr(jy, "VideoSceneEffectType", None), 40, seed),
            "text_intro": jianying.enum_names(getattr(jy, "TextIntro", None), 30, seed)}


def plan_prompt(brief: str, fixed: dict, mats: list[dict], cat: dict, voices: list[str], can_see: bool) -> str:
    rows = []
    for i, m in enumerate(mats, 1):
        rows.append(f"[素材{i}] {m['name']}：{fmt_t(m['duration'])}，{m['width']}x{m['height']}，"
                    + ("有声音" if m["audio"] else "没有声音")
                    + (f"，第 {i} 张图是它中间的一帧画面" if can_see and m.get("frame") else ""))
        for s in m["sents"][:40]:
            rows.append(f"    {fmt_t(s['start'])}-{fmt_t(s['end'])} 说：{s['text'][:60]}")
        if m["audio"] and not m["sents"]:
            rows.append("    （听不出有人说话）")
    said = []
    names = {"voice": "配音音色", "speed": "配音语速倍数", "volume": "配音音量%", "seconds": "成片大概多少秒",
             "transition": "转场", "filter": "滤镜", "subtitles": "要不要字幕", "original_audio": "原声音量（0～1）"}
    for k, v in fixed.items():
        said.append(f"- {names[k]}：{v}（主人定的，照这个来）")

    def opts_line(key, label):
        items = cat.get(key) or []
        return f"{label}（只能从这里选，或者不用）：" + ("、".join(items) if items else "这台电脑上的剪映草稿组件里没有") + "\n"
    return (
        "你是一个很会剪短视频的剪辑师 / 导演，在帮主人用剪映剪一条成片。主人的原话：\n"
        f"「{brief.strip()[:800]}」\n\n"
        "素材（电脑上的视频文件）：\n" + "\n".join(rows) + "\n\n"
        + ("主人明确定了的：\n" + "\n".join(said) + "\n" if said else "")
        + "主人没说的都由你按自己的想法决定（片子要像样、能吸引人看完；主人说了“自由发挥”就大胆一点）。\n"
        "可以用的东西：\n"
        + opts_line("transition", "转场")
        + opts_line("filter", "滤镜")
        + opts_line("effect", "画面特效")
        + opts_line("text_intro", "文字入场动画")
        + "配音音色（剪映“文本朗读”，只能从这里选）：" + ("、".join(voices) if voices else "（这台电脑还没记下有哪些音色，"
                                                               "要配音的话 voice 留空，用剪映朗读默认的那个）") + "\n"
        f"配音大概一秒读 {TTS_CHARS_PER_S:g} 个字：有配音时，画面总长要和配音差不多长（短了会从头循环，长了会截掉）。\n"
        "贴纸、背景音乐这里加不了：主人要的话用配文和画面特效代替。\n"
        "只输出一个 JSON：\n"
        '{"title": "草稿名（12 字以内）",\n'
        ' "clips": [{"m": 素材编号, "from": 从第几秒, "to": 到第几秒}, ...（按成片里的顺序，可以重复用同一个素材的不同段）],\n'
        ' "voiceover": "配音文案（不配音就空字符串）", "voice": "音色名", "speed": 语速倍数（0.8～1.5）,\n'
        ' "keep_sound": 原声音量 0～1（有配音时一般 0～0.3）, "subtitles": true 或 false（给配音 / 原声配字幕）,\n'
        ' "title_text": "开头的大标题（不要就空）", "captions": [{"clip": 第几段（从 1 开始）, "text": "这段画面上的配文（16 字以内）"}],\n'
        ' "text_intro": "文字入场动画名（不要就空）", "transition": "转场名（不要就空）", "filter": "滤镜名（不要就空）",\n'
        ' "effects": [{"clip": 第几段, "name": "画面特效名"}]（最多 3 个，不要就空列表）,\n'
        ' "note": "你是怎么剪的（一两句话，告诉主人）"}'
    )


def parse_plan(text: str, mats: list[dict], cat: dict, voices: list[str]) -> tuple[dict, list[str]]:
    """大模型给的方案 → 能直接做的方案（不合理的地方收一收），以及要告诉主人的话。"""
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except (ValueError, TypeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    notes: list[str] = []
    clips = []
    for c in data.get("clips") or []:
        if not isinstance(c, dict):
            continue
        i = int(_num(c.get("m")))
        if not 1 <= i <= len(mats):
            continue
        dur = float(mats[i - 1]["duration"] or 0)
        a, b = max(0.0, _num(c.get("from"))), _num(c.get("to"))
        b = min(dur, b) if dur else b
        if b - a < MIN_CLIP:
            continue
        clips.append({"m": i, "from": round(a, 2), "to": round(b, 2)})
        if len(clips) >= MAX_CLIPS:
            break

    def pick(value) -> str:
        return str(value or "").strip()[:20]       # 名字对不对，摆时间线时按剪映草稿组件里有的认（没有就说一声）

    voice = str(data.get("voice") or "").strip()
    if voice and voices and voice not in voices:
        near = next((v for v in voices if voice in v or v in voice), "")
        if not near:
            notes.append(f"大模型选的音色「{voice}」这台电脑的剪映里没见过，用了剪映朗读默认的那个")
        voice = near
    elif voice and not voices:
        voice = ""
    caps = []
    for c in data.get("captions") or []:
        if isinstance(c, dict) and str(c.get("text") or "").strip():
            caps.append({"clip": int(_num(c.get("clip"))), "text": str(c["text"]).strip()[:24]})
    effects = []
    for e in (data.get("effects") or [])[:3]:
        if isinstance(e, dict) and str(e.get("name") or "").strip():
            effects.append({"clip": int(_num(e.get("clip"))), "name": str(e["name"]).strip()})
    plan = {"title": str(data.get("title") or "").strip()[:20], "clips": clips,
            "voiceover": str(data.get("voiceover") or "").strip()[:1500], "voice": voice,
            "speed": max(0.5, min(3.0, _num(data.get("speed")) or 1.0)),
            "keep_sound": max(0.0, min(1.0, _num(data.get("keep_sound")))),
            "subtitles": data.get("subtitles") is True or str(data.get("subtitles")).lower() == "true",
            "title_text": str(data.get("title_text") or "").strip()[:20], "captions": caps,
            "text_intro": pick(data.get("text_intro")), "transition": pick(data.get("transition")),
            "filter": pick(data.get("filter")), "effects": effects,
            "note": str(data.get("note") or "").strip()[:200]}
    return plan, notes


def apply_owner(plan: dict, fixed: dict) -> dict:
    """主人定了的设置盖过大模型的。"""
    out = dict(plan)
    if "voice" in fixed:
        out["voice"] = str(fixed["voice"])
    if "speed" in fixed:
        out["speed"] = max(0.5, min(3.0, _num(fixed["speed"])))
    if "transition" in fixed:
        out["transition"] = str(fixed["transition"])
    if "filter" in fixed:
        out["filter"] = str(fixed["filter"])
    if "subtitles" in fixed:
        out["subtitles"] = fixed["subtitles"] is not False and str(fixed["subtitles"]).lower() not in ("false", "0")
    if "original_audio" in fixed:
        out["keep_sound"] = max(0.0, min(1.0, _num(fixed["original_audio"])))
    return out


def lay_out(clips: list[dict], mats: list[dict], total: float = 0.0) -> list[dict]:
    """一段段放到时间线上：[{file, m, at, src, dur, k（第几段，从 1 开始）}]。
    total（配音多长）：比画面长就把整串画面从头再接一遍，短就截到配音结束。"""
    out, at = [], 0.0
    seq = clips or []
    if not seq:
        return out
    while True:
        for k, c in enumerate(seq, 1):
            dur = c["to"] - c["from"]
            if total and at + dur > total:
                dur = total - at
            if dur < 0.1:
                return out
            out.append({"file": mats[c["m"] - 1]["path"], "m": c["m"], "at": at, "src": c["from"], "dur": dur, "k": k})
            at += dur
            if total and at >= total - 0.05:
                return out
        if not total or len(out) > 200:
            return out


def speech_subs(laid: list[dict], mats: list[dict]) -> list[dict]:
    """原声里说的话配字幕：每段画面里说的那几个字，按成片的时间放。"""
    subs = []
    for c in laid:
        words = [w for s in mats[c["m"] - 1]["sents"] for w in s.get("words") or []
                 if float(w["start"]) >= c["src"] - 0.05 and float(w["end"]) <= c["src"] + c["dur"] + 0.05]
        for text, a, b in chunk_words(words):
            a, b = max(a, c["src"]), min(b, c["src"] + c["dur"])
            if b - a > 0.05:
                subs.append({"text": text, "at": c["at"] + a - c["src"], "dur": b - a})
    subs.sort(key=lambda x: x["at"])
    return subs


def run_direct_job(tools, job) -> None:
    opts = job.opts or {}
    job.plan(DIRECT_STEPS)
    files = resolve_sources(job.url, str(opts.get("material_dir") or ""), tools.out_dir("视频"))
    drafts = jianying.drafts_dir(opts)
    fixed = owner_said(opts)
    brief = str(opts.get("brief") or opts.get("how") or "").strip() or "剪一条好看的成片，你自由发挥"
    job.title = files[0].name if len(files) == 1 else f"{files[0].parent.name}（{len(files)} 个视频）"
    infos = {}
    for i, f in enumerate(files):
        job.step(f"读素材 {f.name}（{i + 1}/{len(files)}）", 0.01 + 0.03 * i / len(files), key="read")
        infos[str(f)] = jianying.probe(f)
    per_file, no_asr = listen_files(job, files, infos, opts, 0.15, 0.55)
    sents = sentence_list(per_file)
    mats = []
    for f in files:
        info = infos[str(f)]
        mats.append({"path": str(f), "name": f.name, "duration": float(info.get("duration") or 0),
                     "width": int(info.get("width") or 0), "height": int(info.get("height") or 0),
                     "audio": bool(info.get("audio")), "sents": [s for s in sents if s["file"] == str(f)]})
    agent = getattr(tools, "agent", None)
    if agent is None:
        raise JianyingError("没有可用的大模型，想不了怎么剪")
    router = agent.brain.router
    can_see = False
    try:
        can_see = bool(router.task_can_see("write"))
    except Exception:  # noqa: BLE001
        can_see = False
    frames: list[bytes] = []
    if can_see:
        job.step("看看每个素材拍的是什么", 0.56, key="look")
        for m in mats[:MAX_FRAMES]:
            img = grab_frame(Path(m["path"]), m["duration"] / 2)
            if img:
                m["frame"] = True
                frames.append(img)
    else:
        job.step("分配的模型看不了图：按素材的名字、时长和里面说的话来构思", 0.56, key="look")
    jy = jianying.library()
    cat = catalog(jy, seed=job.id if hasattr(job, "id") else "")
    cfg = tools.settings() if callable(getattr(tools, "settings", None)) else {}
    cfg = cfg if isinstance(cfg, dict) else {}
    voices = [str(v) for v in (cfg.get("jy_voices") or []) if str(v).strip()]
    if opts.get("voice_clone"):
        voices += [str(v) for v in (cfg.get("jy_clone_voices") or []) if str(v).strip()]
    job.step("大模型在构思怎么剪（用哪些画面、配音、转场、配文……一般要半分钟到一分钟）", 0.6, key="think")
    from ..llm.client import LLMError
    from ..llm.router import BudgetExceeded
    try:
        r = router.call("write", "你是一个很会剪短视频的剪辑师，只按要求输出 JSON。",
                        plan_prompt(brief, fixed, mats, cat, voices, bool(frames)), images=frames or None,
                        max_tokens=2500, temperature=0.7)
    except (LLMError, BudgetExceeded) as e:
        raise JianyingError(f"大模型这次没用上：{e}") from e
    plan, notes = parse_plan(r.text, mats, cat, voices)
    plan = apply_owner(plan, fixed)
    if not plan["clips"]:
        raise JianyingError("大模型没给出用哪些画面，这次没剪成（换个说法再让她试一次）")
    if no_asr:
        notes.append(f"语音识别这次用不了（{no_asr[:80]}），素材里说的话没听")
    if re.search(r"贴纸", brief):
        notes.append("贴纸要用剪映素材库里的，草稿里加不了：用配文和画面特效代替了，想要贴纸可以在剪映里自己加")
    log.info("导演方案：%s", json.dumps({k: v for k, v in plan.items() if k != "voiceover"}, ensure_ascii=False)[:600])
    # 配音：和“文案配音”一样在剪映里朗读、认句子、对齐（大模型写的文案、它选的音色）
    vo = {}
    if plan["voiceover"]:
        from .voiceover import run_voiceover_job
        job.step(f"配音（{plan['voice'] or '剪映朗读默认音色'}）", 0.65, key="voice")
        vol = _num(fixed.get("volume")) or 100
        job.opts = {**opts, "open": False, "given_text": plan["voiceover"], "voice": plan["voice"], "jy_voice": "",
                    "speed": plan["speed"], "volume": vol, "rewrite": False}
        job.span = (0.65, 0.88)
        try:
            run_voiceover_job(tools, job)
        finally:
            job.span = (0.0, 1.0)
            job.opts = opts
        vo = getattr(job, "vo", None) or {}
        if not vo.get("plan"):
            raise JianyingError("配音没做出来，成片做不了")
    else:
        job.step("这条片子不配音", 0.88, key="voice")
    total = (vo["plan"][-1]["at"] + vo["plan"][-1]["dur"] + 0.4) if vo else 0.0
    laid = lay_out(plan["clips"], mats, total)
    end = laid[-1]["at"] + laid[-1]["dur"]
    job.step("在剪映里摆好时间线", 0.9, key="draft")
    first = mats[laid[0]["m"] - 1]
    w, h = first["width"] or 1080, first["height"] or 1920
    name = jianying.unique_name(drafts, f"她剪的 {plan['title'] or files[0].stem}")
    b = jianying.DraftBuilder(drafts, name, w, h)
    segs = [b.video(c["file"], c["at"], c["dur"], c["src"], volume=plan["keep_sound"]) for c in laid]
    tr = jianying.enum_member(getattr(jy, "TransitionType", None), plan["transition"]) if plan["transition"] else None
    if plan["transition"]:
        if tr is None:
            notes.append(f"剪映草稿组件里没有叫「{plan['transition']}」的转场，没加")
        else:
            try:
                for seg in segs[:-1]:
                    if seg is not None:
                        seg.add_transition(tr)
            except Exception as e:  # noqa: BLE001
                notes.append(f"转场没加上：{str(e)[:60]}")
    if plan["filter"]:
        try:
            if not b.filter_all(plan["filter"], 0, end):
                notes.append(f"剪映草稿组件里没有叫「{plan['filter']}」的滤镜，没加")
        except Exception as e:  # noqa: BLE001
            notes.append(f"滤镜没加上：{str(e)[:60]}")
    spans = {}
    for c in laid:
        spans.setdefault(c["k"], (c["at"], c["dur"]))      # 第几段第一次出现的位置（循环的不再重复加）
    for e in plan["effects"]:
        if e["clip"] in spans:
            try:
                if not b.scene_effect(e["name"], *spans[e["clip"]]):
                    notes.append(f"剪映草稿组件里没有叫「{e['name']}」的画面特效，没加")
            except Exception as ex:  # noqa: BLE001
                notes.append(f"画面特效没加上：{str(ex)[:60]}")
    if plan["title_text"]:
        b.text(plan["title_text"], 0.0, min(3.0, end), track="标题", size=12.0, y=0.25, intro=plan["text_intro"], bold=True)
    for cap in plan["captions"]:
        if cap["clip"] in spans:
            at, dur = spans[cap["clip"]]
            b.text(cap["text"], at, max(0.8, dur), track="配文", size=8.0, y=0.45, intro=plan["text_intro"], bold=True)
    subs = 0
    if vo:
        from .voiceover import caption_parts
        for p in vo["plan"]:
            for part in p["parts"]:
                b.audio(vo["mapping"][p["i"]], part["at"], part["len"], speed=vo["speed"], volume=vo["volume"],
                        src_start_s=part["src"])
            if plan["subtitles"]:
                for cap, cat_, cdur in caption_parts(p["text"], p["at"], p["dur"]):
                    b.text(cap, cat_, cdur)
                    subs += 1
    elif plan["subtitles"] and plan["keep_sound"] > 0:
        for s in speech_subs(laid, mats):
            b.text(s["text"], s["at"], s["dur"])
            subs += 1
    path = b.save()
    job.files = [str(path)] + [f for f in job.files if f and f != str(path)]
    job.step(f"打开剪映，找到草稿「{name}」", 0.96, key="open")
    opened = jianying.open_in_jianying(job, name, drafts)
    bits = [f"{len(set(c['m'] for c in laid))} 个素材剪成 {len(plan['clips'])} 段，成片约 {fmt_t(end)}"]
    if vo:
        bits.append(f"配音（{plan['voice'] or '剪映默认音色'}，{plan['speed']:g} 倍速）")
    bits.append("原声静音" if plan["keep_sound"] == 0 else f"原声 {int(plan['keep_sound'] * 100)}%")
    if plan["transition"] and tr is not None:
        bits.append(f"转场「{plan['transition']}」")
    if plan["filter"]:
        bits.append(f"滤镜「{plan['filter']}」")
    if plan["title_text"] or plan["captions"]:
        bits.append(f"标题和配文 {len(plan['captions']) + bool(plan['title_text'])} 条")
    if subs:
        bits.append(f"字幕 {subs} 条")
    job.note = (f"剪映草稿「{name}」：" + "，".join(bits) + (f"。她的思路：{plan['note']}" if plan["note"] else "")
                + ("。已经在剪映里打开了" if opened else "。打开剪映就能看到（列表里没有就重开一下剪映）"))
    if notes:
        job.warning = "；".join([job.warning] + notes if job.warning else notes)
    log.info("导演模式：%s", job.note)


def style_prompt(brief: str, fixed: dict, voices: list[str], cat: dict, title: str) -> str:
    said = "；".join(f"{k}={v}" for k, v in fixed.items()) or "没有"
    return (f"主人让你把一个视频（{title[:40]}）做成配音成片：导出它的文案、用剪映“文本朗读”配音，画面 + 配音 + 字幕合成。"
            f"主人的原话：「{brief.strip()[:600]}」\n主人明确定了的：{said}（照这个来）。\n"
            "主人没说的由你按自己的想法定：\n"
            "配音音色（只能从这里选）：" + ("、".join(voices) if voices else "（没记下有哪些，voice 留空）") + "\n"
            "转场（只能从这里选，或者不用）：" + "、".join(cat.get("transition") or []) + "\n"
            "滤镜（只能从这里选，或者不用）：" + "、".join(cat.get("filter") or []) + "\n"
            '只输出一个 JSON：{"voice": "音色名", "speed": 语速倍数（0.8～1.5）, "subtitles": true 或 false, '
            '"original_audio": 原声音量 0～1, "transition": "转场名或空", "filter": "滤镜名或空"}')


def choose_style(router, brief: str, fixed: dict, voices: list[str], cat: dict, title: str = "") -> dict:
    """配音成片时主人没说的（音色、语速、字幕、原声、转场、滤镜）让大模型定。返回要写进任务设置的那几项。"""
    from ..llm.client import LLMError
    from ..llm.router import BudgetExceeded
    try:
        r = router.call("write", "你是一个很会剪短视频的剪辑师，只按要求输出 JSON。",
                        style_prompt(brief, fixed, voices, cat, title), max_tokens=400, temperature=0.7)
    except (LLMError, BudgetExceeded) as e:
        raise JianyingError(f"大模型这次没用上：{e}") from e
    m = re.search(r"\{.*\}", r.text or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except (ValueError, TypeError):
        data = {}
    data = data if isinstance(data, dict) else {}
    voice = str(data.get("voice") or "").strip()
    if voice not in voices:
        voice = next((v for v in voices if voice and (voice in v or v in voice)), "")
    out = {"voice": voice, "speed": max(0.5, min(3.0, _num(data.get("speed")) or 1.0)),
           "subtitles": not (data.get("subtitles") is False or str(data.get("subtitles")).lower() == "false"),
           "original_audio": max(0.0, min(1.0, _num(data.get("original_audio")))),
           "transition": str(data.get("transition") or "").strip()[:20],
           "filter": str(data.get("filter") or "").strip()[:20]}
    for k in fixed:                       # 主人说了的照主人的
        if k in out:
            out[k] = fixed[k]
    return out
