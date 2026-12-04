"""剪视频：你说素材在哪、怎么剪，她在剪映里剪一个草稿（不导出成片，你打开剪映再改）。

1. 本机语音转文字（Whisper，带每个字的时间）；
2. 写作用的大模型按你的要求挑句子：剪精华 / 剪出讲某件事的那段 / 口播精剪（说错重说的、重复的只留最后说完整的一遍）；
3. 口播精剪时再按每个字的时间把句子里的长停顿剪掉（前后留一点，免得吃字）；
4. 生成剪映草稿：一条主视频轨（原素材的一段段区间首尾相接），一条字幕轨（可以在剪映里直接改字、统一改样式）。
没人说话的视频（风景、没解说的画面）听不出内容：整段放进草稿，告诉你这次没法按内容剪。
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from . import jianying
from .jianying import VIDEO_EXT, JianyingError

log = logging.getLogger(__name__)

TIGHT_GAP = 0.45        # 口播精剪：一句话里停顿超过这么久就剪掉
PAD = 0.12              # 每一段前后多留一点，免得吃字
MERGE_GAP_TIGHT = 0.10  # 口播精剪：两段之间不到这么久就连起来
MERGE_GAP = 0.8         # 不精剪：两句之间的停顿短于这个就连在一起（保留说话自然的停顿）
SUB_MAX = 14            # 一条字幕最多几个字
MAX_FILES = 12
PUNCT_END = "，。！？；,.!?;、：:"


def fmt_t(s: float) -> str:
    s = max(0.0, float(s))
    return f"{int(s // 60):02d}:{s % 60:04.1f}"


def resolve_sources(target: str, material_dir: str = "", fallback_dir: Path | None = None) -> list[Path]:
    """素材在哪：一个视频文件、一个文件夹（里面的视频按文件名排好一个接一个）、或者 latest（素材文件夹里最新的那个）。"""
    many = [x.strip().strip('"') for x in re.split(r"[\n|]+", str(target or "")) if x.strip()]
    if len(many) > 1:                     # 一次选了好几个视频：按选的顺序一个接一个
        out = []
        for x in many[:MAX_FILES]:
            out += resolve_sources(x, material_dir, fallback_dir)
        return out[:MAX_FILES]
    t = str(target or "").strip().strip('"').strip("'")
    if t.lower() in ("latest", "newest") or t in ("最新", "最新的", "最新那个", "素材文件夹里最新的"):
        roots = [Path(material_dir)] if material_dir else []
        if fallback_dir is not None:
            roots.append(Path(fallback_dir))
        files = []
        for r in roots:
            if r.is_dir():
                files += [p for p in r.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXT
                          and len(p.relative_to(r).parts) <= 3]
            if files:
                break
        if not files:
            raise ValueError("素材文件夹里没有视频（在“其他功能 → 剪映”里设一下素材文件夹，或者直接告诉她视频在哪）")
        return [max(files, key=lambda p: p.stat().st_mtime)]
    p = Path(t)
    if p.is_file():
        if p.suffix.lower() not in VIDEO_EXT:
            raise ValueError(f"这不是视频文件：{p.name}")
        return [p]
    if p.is_dir():
        files = sorted((x for x in p.iterdir() if x.is_file() and x.suffix.lower() in VIDEO_EXT),
                       key=lambda x: [int(c) if c.isdigit() else c.lower() for c in re.split(r"(\d+)", x.name)])
        if not files:
            raise ValueError(f"这个文件夹里没有视频：{t}")
        return files[:MAX_FILES]
    raise ValueError(f"找不到素材：{t}（要写软件那台电脑上的完整路径，比如 D:\\素材\\xxx.mp4）")


def sentence_list(per_file: list[tuple[Path, list[dict]]]) -> list[dict]:
    """几个素材的转写拼成一张句子表：[{id, file, start, end, text, words}]（id 从 1 开始）。"""
    out = []
    for f, segs in per_file:
        for s in segs:
            out.append({"id": len(out) + 1, "file": str(f), "start": float(s["start"]), "end": float(s["end"]),
                        "text": str(s.get("text") or "").strip(), "words": list(s.get("words") or [])})
    return out


def plan_prompt(sents: list[dict], how: str, tighten: bool, seconds: float, total: float, files: list[Path]) -> str:
    many = len(files) > 1
    rows, size, cur = [], 0, None
    for s in sents:
        if many and s["file"] != cur:
            cur = s["file"]
            rows.append(f"—— 素材：{Path(cur).name} ——")
        line = f"[{s['id']}] {fmt_t(s['start'])}-{fmt_t(s['end'])} {s['text'][:80 if size < 9000 else 30]}"
        size += len(line)
        rows.append(line)
    want = (how or "").strip()
    if tighten and not want:
        task = ("口播精剪：内容都留着，只把说错了重说的、重复的句子去掉——同一句话说了几遍只留最后说完整的那一遍；"
                "整句都是“嗯、啊、那个”的去掉。")
    else:
        task = (f"主人的要求：{want or '剪一个精华版'}\n"
                "按要求挑出要留下的句子（剪精华就留最有意思、信息量最大的；要某件事就把讲这件事的连续几句都留下）。"
                "一个意思要说完整：不要只留半句、不要把前后因果切断。"
                + ("同时把说错了重说的、重复的去掉（同一句话说了几遍只留最后说完整的那一遍）。" if tighten else ""))
    return (f"你在帮主人剪视频。素材一共 {fmt_t(total)}，下面是视频里说的每一句话（编号、开始-结束时间、内容；"
            "语音转的文字，可能有错字）：\n" + "\n".join(rows) + "\n\n" + task + "\n"
            + (f"成片大概 {int(seconds)} 秒左右（差一点没关系，意思完整更重要）。\n" if seconds else "")
            + '只输出一个 JSON：{"keep": [要留下的句子编号，按原来的顺序], "title": "给这个草稿起个名字（12 字以内）", '
              '"note": "你是怎么剪的（一句话）"}')


def parse_plan(text: str, n: int) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    data = {}
    if m:
        try:
            data = json.loads(m.group(0))
        except (ValueError, TypeError):
            data = {}
    keep = []
    for x in data.get("keep") or []:
        try:
            i = int(x)
        except (TypeError, ValueError):
            continue
        if 1 <= i <= n and i not in keep:
            keep.append(i)
    keep.sort()                                   # 按原来的顺序（不打乱时间线）
    return {"keep": keep, "title": str(data.get("title") or "").strip()[:20], "note": str(data.get("note") or "").strip()[:120]}


def _join(words: list[dict]) -> str:
    return " ".join("".join(str(w.get("word") or "") for w in words).split())


def keep_ranges(sents: list[dict], keep: list[int], tighten: bool, durations: dict) -> list[dict]:
    """要留下的句子 → 原素材里的一段段区间（按时间顺序），口播精剪时一句话里的长停顿也剪掉。
    每段：{file, start, end, parts: [{t0, t1, words, text}]}（t0/t1 是说话的起止，start/end 多留了一点）。"""
    pieces = []
    for s in (x for x in sents if x["id"] in set(keep)):
        dur = float(durations.get(s["file"]) or (s["end"] + 1))
        words = s.get("words") or []
        if tighten and words:
            runs, run = [], [words[0]]
            for w in words[1:]:
                if float(w["start"]) - float(run[-1]["end"]) > TIGHT_GAP:
                    runs.append(run)
                    run = [w]
                else:
                    run.append(w)
            runs.append(run)
            spans = [(float(r[0]["start"]), float(r[-1]["end"]), r, _join(r) if len(runs) > 1 else s["text"]) for r in runs]
        else:
            spans = [(s["start"], s["end"], words, s["text"])]
        for t0, t1, ws, text in spans:
            a, b = max(0.0, t0 - PAD), min(dur, t1 + PAD)
            if b - a < 0.2:
                continue
            pieces.append({"file": s["file"], "start": a, "end": b, "part": {"t0": t0, "t1": t1, "words": list(ws), "text": text}})
    gap = MERGE_GAP_TIGHT if tighten else MERGE_GAP
    out: list[dict] = []
    for p in pieces:
        last = out[-1] if out else None
        if last and last["file"] == p["file"] and p["start"] - last["end"] <= gap and p["start"] >= last["start"]:
            last["end"] = max(last["end"], p["end"])
            last["parts"].append(p["part"])
        else:
            out.append({"file": p["file"], "start": p["start"], "end": p["end"], "parts": [p["part"]]})
    return out


def _clean_sub(t: str) -> str:
    t = " ".join(str(t or "").split()).strip()
    return t.strip("，。、；：,.;: ")


def chunk_words(words: list[dict], max_chars: int = SUB_MAX) -> list[tuple[str, float, float]]:
    """按每个字的时间把一句话切成几条字幕（遇到标点、或者够长了就切）。"""
    out, cur = [], []
    for w in words:
        cur.append(w)
        text = _join(cur)
        if len(text) >= max_chars or (str(w.get("word") or "").strip()[-1:] in PUNCT_END and len(text) >= 4):
            out.append((_clean_sub(text), float(cur[0]["start"]), float(cur[-1]["end"])))
            cur = []
    if cur:
        out.append((_clean_sub(_join(cur)), float(cur[0]["start"]), float(cur[-1]["end"])))
    return [x for x in out if x[0]]


def chunk_text(text: str, t0: float, t1: float, max_chars: int = SUB_MAX) -> list[tuple[str, float, float]]:
    """没有每个字的时间：按字数把一句话的时间分给几条字幕。"""
    parts, cur = [], ""
    for ch in str(text or ""):
        cur += ch
        if len(cur) >= max_chars or (ch in PUNCT_END and len(cur) >= 4):
            parts.append(cur)
            cur = ""
    if cur.strip():
        parts.append(cur)
    parts = [p for p in parts if _clean_sub(p)]
    total = sum(len(p) for p in parts) or 1
    out, t = [], t0
    for p in parts:
        d = (t1 - t0) * len(p) / total
        out.append((_clean_sub(p), t, t + d))
        t += d
    return out


def timeline(ranges: list[dict], with_subs: bool = True) -> tuple[list[dict], list[dict]]:
    """一段段区间在成片里放在哪：返回（视频片段 [{file, at, src, dur}], 字幕 [{text, at, dur}]），都按成片的时间。"""
    clips, subs, at = [], [], 0.0
    for r in ranges:
        dur = r["end"] - r["start"]
        clips.append({"file": r["file"], "at": at, "src": r["start"], "dur": dur})
        if with_subs:
            for p in r["parts"]:
                chunks = chunk_words(p["words"]) if p.get("words") else chunk_text(p["text"], p["t0"], p["t1"])
                for text, a, b in chunks:
                    a, b = max(a, r["start"]), min(b, r["end"])
                    if b > a:
                        subs.append({"text": text, "at": at + a - r["start"], "dur": b - a})
        at += dur
    subs.sort(key=lambda x: x["at"])
    for i, s in enumerate(subs):                    # 字幕不能叠在一起；太短的拉长一点（不超过下一条的开头）
        nxt = subs[i + 1]["at"] if i + 1 < len(subs) else at
        s["dur"] = max(min(s["dur"], nxt - s["at"]), min(0.35, max(0.05, nxt - s["at"])))
    return clips, [s for s in subs if s["dur"] > 0.04]


def listen_files(job, files: list[Path], infos: dict, opts: dict, lo: float = 0.15, hi: float = 0.80):
    """把素材里说的话都听出来（带每个字的时间）：返回 ([(素材, 句子)], 语音识别用不了的原因)。
    语音组件卡住了直接报错（这个进程里之后加载别的组件也会卡住）；只是用不了就不听，原因放在第二个返回值里。"""
    from ..agent.listen import Listener
    from ..tools.asr import transcribe_words
    total = sum(v["duration"] for v in infos.values())
    per_file: list = []
    size = str(opts.get("asr_model") or "base")
    lis = Listener()
    no_asr = ""
    if any(v["audio"] for v in infos.values()):
        # 语音模型：第一次要下载（约 145 MB）、还要试一下这台电脑能不能用。以前这一步没有进度，看着像卡在 5%
        job.step("准备语音识别模型", 0.04, key="model")
        try:
            lis.prepare(size, lambda text, frac: job.step(text, 0.04 + 0.11 * frac, key="model"), job.stop.is_set)
        except RuntimeError as e:
            if job.stop.is_set() or str(e) == "取消了":
                raise
            if getattr(lis, "stuck", False):
                # 卡在加载组件里：这个进程里再加载别的组件（生成草稿要用的）也会卡住，不能接着做，马上如实报错
                raise JianyingError(f"这次没剪成：{e}") from e
            # 语音识别用不了（下不下来 / 这台电脑加载不了）：不让整件活失败，
            # 先把素材整段放进剪映草稿（和“素材里没人说话”一样），告诉你为什么没按内容剪
            no_asr = str(e)
            log.warning("剪视频：语音识别用不了（这次不按说的话剪）：%s", no_asr)
    done_s = 0.0
    for i, f in enumerate(files):
        dur = infos[str(f)]["duration"] or 0.0
        base = lo + (hi - lo) * (done_s / total if total else i / len(files))
        span = (hi - lo) * (dur / total if total else 1 / len(files))
        tag = f"（第 {i + 1}/{len(files)} 个）" if len(files) > 1 else ""
        job.step(f"听素材里说的话{tag}：{f.name}", base, key="listen")
        segs: list[dict] = []
        if infos[str(f)]["audio"] and not no_asr:
            def heard(x, b=base, sp=span, d=dur, t=tag):
                job.step(f"听素材里说的话{t}：已经听到 {fmt_t(x * d)} / {fmt_t(d)}", b + sp * x, key="listen")

            segs, _ = transcribe_words(str(f), size, str(opts.get("lang") or "zh"), progress=heard,
                                       cancelled=job.stop.is_set, listener=lis,
                                       on_stage=lambda text, b=base, t=tag: job.step(f"{text}{t}", b, key="listen"))
        per_file.append((f, segs))
        done_s += dur
    return per_file, no_asr


CUT_STEPS = [("read", "读素材"), ("model", "准备语音识别模型"), ("listen", "听素材里说的话"),
             ("think", "大模型挑要留的句子"), ("draft", "在剪映里摆好时间线"), ("open", "打开剪映")]


def run_cut_job(tools, job) -> None:
    """“其他功能”里的剪视频任务（主人的命令也走这里）：job.url 是素材在哪，job.opts 里有 how / tighten / subtitles / seconds。
    分成 6 大步（CUT_STEPS），界面上一步步打勾；每一小步都写清楚在做什么（下载模型下了多少 MB、听到第几分钟了）。"""
    opts = job.opts
    job.plan(CUT_STEPS)
    files = resolve_sources(job.url, str(opts.get("material_dir") or ""), tools.out_dir("视频"))
    drafts = jianying.drafts_dir(opts)
    tighten = bool(opts.get("tighten")) or bool(re.search(r"口播|精剪|停顿|口误|说错|重复|气口", str(opts.get("how") or "")))
    seconds = float(opts.get("seconds") or opts.get("cut_seconds") or 0)
    job.title = files[0].name if len(files) == 1 else f"{files[0].parent.name}（{len(files)} 个视频）"
    infos = {}
    for i, f in enumerate(files):
        job.step(f"读素材 {f.name}（{i + 1}/{len(files)}）", 0.01 + 0.03 * i / len(files), key="read")
        infos[str(f)] = jianying.probe(f)
    total = sum(v["duration"] for v in infos.values())
    per_file, no_asr = listen_files(job, files, infos, opts)
    sents = sentence_list(per_file)
    durations = {k: v["duration"] for k, v in infos.items()}
    title, note = "", ""
    if not sents:
        job.warning = (f"语音识别这次用不了（{no_asr[:120]}），没法按内容剪，先把整段放进草稿了（字幕也没有）" if no_asr
                       else "素材里没有人说话：听不出内容，没法按内容剪，先把整段放进草稿了（字幕也没有）")
        ranges = [{"file": str(f), "start": 0.0, "end": durations[str(f)], "parts": []} for f in files]
    else:
        job.step(f"大模型在挑要留的句子（一共 {len(sents)} 句，一般要 10～60 秒）", 0.82, key="think")
        keep = [s["id"] for s in sents]
        agent = getattr(tools, "agent", None)
        if agent is None:
            if not tighten:
                raise JianyingError("没有可用的大模型，想不了怎么剪")
        else:
            from ..llm.client import LLMError
            from ..llm.router import BudgetExceeded
            try:
                r = agent.brain.router.call("write", "你是一个很会剪短视频的剪辑师，只按要求输出 JSON。",
                                            plan_prompt(sents, str(opts.get("how") or ""), tighten, seconds, total,
                                                        files),
                                            max_tokens=1500, temperature=0.2)
            except (LLMError, BudgetExceeded) as e:
                raise JianyingError(f"大模型这次没用上：{e}") from e
            plan = parse_plan(r.text, len(sents))           # 花费 router 自己记了
            if not plan["keep"]:
                raise JianyingError("大模型没给出要留哪些句子，这次没剪成（换个说法再试一次）")
            keep, title, note = plan["keep"], plan["title"], plan["note"]
        ranges = keep_ranges(sents, keep, tighten, durations)
        if not ranges:
            raise JianyingError("挑出来的句子都太短了，剪不出东西")
    job.step("在剪映里摆好时间线", 0.9, key="draft")
    first = infos[str(files[0])]
    w, h = (first["width"] or 1080), (first["height"] or 1920)
    name = jianying.unique_name(drafts, f"她剪的 {title or files[0].stem}")
    clips, subs = timeline(ranges, with_subs=opts.get("subtitles", True) is not False)
    b = jianying.DraftBuilder(drafts, name, w, h)
    for c in clips:
        b.video(c["file"], c["at"], c["dur"], c["src"])
    for s in subs:
        b.text(s["text"], s["at"], s["dur"])
    path = b.save()
    job.step(f"打开剪映，找到草稿「{name}」", 0.96, key="open")
    opened = jianying.open_in_jianying(job, name, drafts)
    out_len = sum(c["dur"] for c in clips)
    job.files = [str(path)]
    job.note = (f"剪映草稿「{name}」：{len(files)} 个素材共 {fmt_t(total)} → 成片约 {fmt_t(out_len)}，{len(clips)} 段"
                + (f"，字幕 {len(subs)} 条" if subs else "") + (f"。{note}" if note else "")
                + ("。已经在剪映里打开了" if opened else "。打开剪映就能看到（列表里没有就重开一下剪映）"))
    log.info("剪视频：%s", job.note)
