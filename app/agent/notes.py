"""记忆只记“这件事的主题 + 一句话摘要”，不存原话；重要不重要看对方话说得多重、当时情绪多大（玩笑、调侃不算）。

- 回私信 / 群聊 / 评论时，让写回复的模型顺手在最后写一行〔记：主题｜一句话摘要｜重要度〕（它读过整段对话，
  摘要最准，不多花一次调用）；split_note() 把这一行取出来，不会发出去。
- 模型没写这一行时，用 fallback_note() 按字面粗略提炼。
- weigh() 按字面估重要度：情绪词、加重语气的词、感叹号让事情更重要；“哈哈 / 开玩笑 / 狗头 / 逗你”这类调侃压低。
  最后用的重要度 = 模型给的和字面估的综合（玩笑最多算 2）。
"""
from __future__ import annotations

import re

NOTE_RE = re.compile(r"[〔\[【（(]\s*记\s*[:：]\s*([^｜|〕\]】）)\n]{1,16})\s*[｜|]\s*([^｜|〕\]】）)\n]{1,80})"
                     r"(?:\s*[｜|]\s*([1-5１-５]))?\s*[〕\]】）)]")

# 情绪重的词（喜怒哀惧都算）
STRONG_FEELING = re.compile(
    r"气死|生气|愤怒|火大|烦死|讨厌|恨|委屈|难过|伤心|哭|泪|崩溃|绝望|害怕|恐惧|担心|焦虑|失眠|心疼|破防|"
    r"感动|激动|兴奋|开心死|太开心|幸福|好喜欢|超喜欢|爱死|震惊|吓死|后悔|对不起|抱歉|谢谢你|感谢")
# 说得重：认真、郑重、强调、约定
HEAVY_WORDS = re.compile(
    r"认真|说真的|真的很|一定要|必须|千万|务必|拜托|求你|求求|答应我|记住|别忘了|不要忘|重要|严肃|郑重|发誓|保证|"
    r"永远|再也|最后一次|从来没|第一次|分手|离职|辞职|生病|住院|手术|去世|离开|毕业|结婚|搬家|考试|面试|生日|纪念日")
# 玩笑、调侃
JOKE = re.compile(
    r"哈{2,}|h{3,}|2333|笑死|开玩笑|开个玩笑|逗你|骗你的|狗头|\[doge\]|doge|手动狗头|bushi|狗头保命|"
    r"[🤣😂😆🐶]|\[(调皮|偷笑|笑哭|尬笑|捂脸|呲牙)\]|嘿嘿嘿|嘻嘻|整活|玩梗|阴阳|反话")
NOT_JOKE = re.compile(r"不开玩笑|不是开玩笑|说真的|认真的|严肃点|没开玩笑")


def _digit(ch: str | None) -> int:
    if not ch:
        return 0
    return int("１２３４５".index(ch) + 1) if ch in "１２３４５" else int(ch)


def split_note(text: str) -> tuple[str, dict | None]:
    """取出回复里的〔记：主题｜摘要｜重要度〕：返回 (去掉这一行的回复, {topic, summary, importance} 或 None)。"""
    m = NOTE_RE.search(text or "")
    if not m:
        return text, None
    clean = (text[:m.start()] + text[m.end():]).strip()
    topic = re.sub(r"\s+", "", m.group(1))[:12]
    summary = " ".join(m.group(2).split())[:60]
    return clean, {"topic": topic, "summary": summary, "importance": _digit(m.group(3)) or 3}


def is_joke(text: str) -> bool:
    t = text or ""
    return bool(JOKE.search(t)) and not NOT_JOKE.search(t)


def weigh(text: str) -> tuple[int, bool]:
    """按字面估：(重要度 1～5, 是不是玩笑)。"""
    t = text or ""
    score = 2.0
    score += min(2.0, 0.8 * len(STRONG_FEELING.findall(t)))
    score += min(2.0, 0.7 * len(HEAVY_WORDS.findall(t)))
    bangs = t.count("！") + t.count("!")
    score += min(0.6, 0.2 * bangs)
    if len(t) >= 60:
        score += 0.4                       # 说了很长一段：多半是在认真说一件事
    joke = is_joke(t)
    if joke:
        score = min(score - 1.0, 2.0)
    return max(1, min(5, round(score))), joke


def combine(model_importance: int | None, their_text: str) -> int:
    """模型给的重要度和字面估的综合：玩笑最多算 2；字面上很重（≥4）的不会被模型压到 2 以下。"""
    lit, joke = weigh(their_text)
    if not model_importance:
        return lit
    v = round((int(model_importance) * 2 + lit) / 3)
    if joke:
        v = min(v, 2)
    elif lit >= 4:
        v = max(v, 3)
    return max(1, min(5, v))


TOPIC_STOP = re.compile(
    r"什么|怎么|为什么|没有|不是|可以|觉得|真的|一下|一个|这个|那个|我们|你们|他们|她们|就是|还是|然后|但是|因为|所以|"
    r"哈+|嘿+|嘻+|呵+|开玩笑|说真的|认真的|^我|^你|[的了吗呢吧啊呀哦嗯哇噢诶欸啦嘛呗]")


def topic_of(text: str) -> str:
    """没有模型给的主题时：取一句话里最像“话题”的一段（去掉虚词、语气词，取最长的一段）。"""
    t = re.sub(r"\[[^\]]{1,8}\]|@\S+|https?://\S+", " ", text or "")
    best = ""
    for r in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]+", t):
        r2 = TOPIC_STOP.sub(" ", r)
        for piece in r2.split():
            if len(piece) > len(best):
                best = piece
    return best[:8] or "闲聊"


def fallback_note(their: str, mine: str = "") -> dict:
    """模型没给摘要时按字面提炼：主题 + 一句不超过 30 字的概括（不是原话照抄）。"""
    topic = topic_of(their)
    imp, joke = weigh(their)
    what = "开玩笑聊到" if joke else "聊到"
    return {"topic": topic, "summary": f"{what}{topic}", "importance": imp}


def note_hint(where: str = "私信") -> str:
    """让写回复的模型顺手写一行记忆。"""
    return (f"\n回复写完后，另起一行写这次{where}要记住的事：〔记：主题｜一句话摘要｜重要度〕。"
            "主题 2～6 个字；摘要 30 字以内，用你自己的话概括这件事（谁、什么事、TA 的态度），不要照抄原话；"
            "重要度 1～5：看 TA 的话说得多重、情绪多大——认真说的大事、强烈的喜怒哀乐、约定和请求算 4～5，"
            "日常闲聊 2～3，打招呼、开玩笑、调侃、玩梗算 1～2。这一行不会发出去。")
