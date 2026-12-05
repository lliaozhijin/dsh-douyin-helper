"""在剪映里自动操作（像人一样看着屏幕点：本机认字 + 点鼠标）。两件事：

- read_aloud：文案配音时，打开她生成的配音稿草稿 → 选中所有字幕 → 朗读 → 选你设好的音色 → 开始朗读 →
  等配音都生成好 → 关掉剪映（剪映自己会保存）。生成的每段配音交给 voiceover.py 拼接整齐、配好字幕。
- open_draft：剪视频 / 文案配音做好以后，打开剪映、打开那个草稿，停在剪辑页面给你验收（剪映不关）。

不跟你抢电脑：她每做一个动作之前都看一眼你是不是在用电脑（键盘、鼠标都算），在用就停下来等；
你 10 秒没碰键盘鼠标，她把剪映叫回前面、重新看一眼屏幕，从停下的地方接着做，直到做完。
你中途把剪映关了、点到别的地方，她也会重新打开、重新选好再接着做。“开始朗读”只会点一次。

剪映要登录过（文本朗读要登录才能用）；每一步的截图存在 data\\debug\\jianying，哪一步没做成看截图就知道卡在哪。
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
import time
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from . import desktop, jianying
from .jianying import AUDIO_EXT

log = logging.getLogger(__name__)

LOCK = threading.Lock()                   # 同一时间只操作一次剪映
TITLES = ("剪映专业版", "剪映", "JianyingPro")
EXCLUDE = ("AI也要刷抖音", "aiWannaTikTok", "Chrome", "Edge", "Firefox", "资源管理器", "记事本")
POPUP_BUTTONS = ("我知道了", "知道了", "跳过", "以后再说", "暂不更新", "稍后", "关闭", "取消")
HOME_MARKS = ("开始创作", "本地草稿", "剪辑草稿", "草稿")
RIGHT = (0.55, 0.0, 1.0, 1.0)             # 右边的属性面板
LOWER = (0.0, 0.5, 1.0, 1.0)              # 下面的时间线
TOP_RIGHT = (0.6, 0.0, 1.0, 0.15)         # 右上角（剪辑页面的“导出”）
TOP_BAND = (0.0, 0.0, 1.0, 0.06)          # 最上面一条（剪辑页面：中间是草稿名，右边“导出”）
# 剪辑页面上才有的字（“导出”按钮是青底白字、字很小，有时候认不出来：认出这里面两个也算到了剪辑页面）
EDITOR_MARKS = ("草稿参数", "播放器", "发布模板", "智能包装", "数字人", "时间线01", "草稿名称", "保存位置")
APP_EXE = "JianyingPro.exe"
PANEL = (0.68, 0.06, 1.0, 0.96)           # 属性面板本身（记音色名只看这块，不看播放器里的字幕）
PAUSED = "你在用电脑，她先停下等你：你 10 秒不碰键盘鼠标，她就接着做"
HELD = "已暂停：她不动你的电脑，点“继续”再接着做（点“终止”这次就不做了）"
# “朗读”里音色的分类（一个个点进去找）。“克隆音色”那种不点：她不克隆任何人的声音
VOICE_TABS = ("收藏", "克隆音色", "热门", "最新", "推荐", "全部", "女声", "男声", "童声", "特色", "趣味", "方言", "外语",
              "英语", "日语", "影视动漫", "影视", "动漫", "解说", "超仿真", "情感", "有声书", "广告", "新闻", "我的")
# 你自己在剪映里克隆好的音色在“克隆音色”这一栏：可以选。“点击克隆”（去克隆新的声音）她绝不点
# 面板上不是音色名的字
NOT_VOICES = frozenset(VOICE_TABS + POPUP_BUTTONS + (
    "朗读", "开始朗读", "文本", "动画", "跟踪", "基础", "气泡", "花字", "导出", "搜索", "搜索音色", "音色", "清除", "删除",
    "智能文案", "数字人", "朗读跟随文本更新", "播放器", "属性", "草稿参数", "音频", "变声", "声音效果", "克隆音色", "克隆",
    "点击克隆", "去克隆", "克隆声音", "立即克隆",
    "更多", "试听", "收起", "展开", "确定", "完成", "应用", "全部应用", "重新生成", "生成中", "登录", "会员", "VIP"))
VOICE_NAME = re.compile(r"^[\u4e00-\u9fa5A-Za-z0-9·]{2,8}$")
# 音色卡片上名字下面那行小字（“中文可爱”“中文多风格”）：不是音色名
VOICE_DESC = re.compile(r"^(?:中文|英文|英语|粤语|日语|韩语|美式|英式|方言|多语种|中英|美语)")
NO_RESULT = ("暂无结果", "暂无相关", "没有找到", "没有搜到", "无搜索结果", "暂无音色", "未找到")


def _sq(t) -> str:
    return re.sub(r"\s+", "", str(t or ""))


ELLIPSIS = re.compile(r"\.{2,}|…+|。{2,}|·{2,}|﹒{2,}")


def _bare(t) -> str:
    """只留字和数字（去掉空格、点、省略号、标点）：认字时“...”常被认成“.”“…”“·”或者干脆没了。"""
    return re.sub(r"[\W_]+", "", str(t or ""))


def _fuzzy_tail(t: str, want: str) -> float | None:
    """卡片上的字 = 名字开头一截（一字不差，至少 3 个字）+ 结尾一截（至少 3 个字，认错一两个也算）。"""
    import difflib
    for k in range(len(t) - 3, 2, -1):
        head, tail = t[:k], t[k:]
        if not want.startswith(head) or not tail.isdigit():   # 只在结尾的时间数字上放宽
            continue
        best = max(difflib.SequenceMatcher(None, tail, want[-n:]).ratio()
                   for n in range(max(1, len(tail) - 1), len(tail) + 2) if n <= len(want) - k)
        if best >= 0.75:
            return 1.5
        return None
    return None


def newest_like(items: list[dict], name: str) -> dict | None:
    """刚做好的草稿在列表最前面（按修改时间排）。名字结尾的数字认得一塌糊涂时：取最前面那张
    “名字开头一样（至少 4 个字）+ 后面只剩数字”的卡片（“她的配音稿...4415”这种开头多了别的字的不算）。"""
    want = _bare(name)
    cards = []
    for it in items:
        t = _bare(it.get("text"))
        n = 0
        while n < min(len(t), len(want)) and t[n] == want[n]:
            n += 1
        if n >= 4 and (t[n:].isdigit() or not t[n:]) and len(t) < len(want):
            cards.append(it)
    if not cards:
        return None
    key = lambda it: (it["box"][1] // 40, it["box"][0])                       # noqa: E731
    label = next((it for it in items if _bare(it.get("text")) in ("本地草稿", "草稿")), None)
    if label:
        # 只认列表里的第一张（最新的）：它要是对不上，就不猜（免得打开了旁边的“配音稿”）
        names = [it for it in items if it["box"][1] > label["box"][3]
                 and not re.search(r"\d+(?:\.\d+)?\s*[KMGkmg]?B?\s*\|", str(it.get("text") or ""))
                 and len(_bare(it.get("text"))) >= 3]
        if names:
            first = min(names, key=key)
            return first if first in cards else None
    return min(cards, key=key)


def find_draft(items: list[dict], name: str) -> dict | None:
    """在剪映首页的草稿卡片里找草稿 name。剪映把长名字缩成“开头几个字...最后几个字”（“她的配音...5720”），
    认字时中间的“...”可能变成一个点、“…”，或者干脆没了；所以去掉标点以后，按“开头 + 结尾”认：
    卡片上的字 = 名字开头的一截 + 名字结尾的一截。只认得出开头一截（结尾那截被认成了另一块字）也算，排在后面。
    好几个都对得上时，取最前面那个（列表按修改时间排，刚做的在最前面）。"""
    want = _bare(name)
    best, rank = None, None
    for it in items:
        t = _bare(it.get("text"))
        if len(t) < 3:
            continue
        r = None
        if t == want:
            r = 0
        else:
            for k in range(len(t) - 2, 2, -1):           # 开头至少 3 个字，结尾至少 2 个字
                if want.startswith(t[:k]) and want.endswith(t[k:]):
                    r = 1
                    break
            if r is None:
                r = _fuzzy_tail(t, want)  # 结尾几个数字认错了一个（2026-11-22：“...4632”认成了“...46332”）
            if r is None and len(t) >= 4 and want.startswith(t):
                r = 2                     # 只认出开头一截（不按“名字里含有”认：免得点到你自己叫“11月20日”的草稿）
        if r is None:
            continue
        key = (r, it["box"][1] // 40, it["box"][0])
        if rank is None or key < rank:
            best, rank = it, key
    return best


# 用你克隆的音色要消耗剪映积分：弹出的确认框里认这些字（没在真实页面上校准过：每次都把框里的字写进日志、截图）
LACK_WORDS = ("积分不足", "积分余额不足", "余额不足", "积分不够", "去充值", "充值积分", "购买积分", "获取积分", "去获取")
VIP_WORDS = ("开通会员", "开通VIP", "开通SVIP", "升级会员", "会员专享", "立即开通")
CONFIRM_WORDS = ("确认使用", "确认消耗", "确定使用", "立即使用", "继续使用", "确认", "确定", "使用", "继续")
CANCEL_WORDS = ("取消", "我再想想", "暂不使用", "暂不", "关闭")


def points_state(items: list[dict]) -> str:
    """看屏幕上的字：lack（积分不够）/ vip（要开会员）/ cost（要消耗积分，问你确不确认）/ 空（没弹这种框）。"""
    text = "".join(_sq(it.get("text")) for it in items)
    if any(w in text for w in LACK_WORDS) or ("积分" in text and "不足" in text):
        return "lack"
    if "积分" in text and ("消耗" in text or "扣除" in text or "使用" in text or "确认" in text):
        return "cost"
    if any(w in text for w in VIP_WORDS):
        return "vip"
    return ""


def points_bar(items: list[dict]) -> tuple[int, int] | None:
    """选了克隆音色以后，“朗读”面板最下面写着“预计消耗积分 6 … 积分余额 628”：返回（要消耗, 余额）；没有返回 None。"""
    text = "".join(_sq(it.get("text")) for it in items)
    need = re.search(r"预计消耗(?:积分)?\D{0,4}?(\d+)", text)
    have = re.search(r"积分余额\D{0,4}?(\d+)", text)
    if need and have:
        return int(need.group(1)), int(have.group(1))
    return None


def _bar_item(it: dict) -> bool:
    t = _sq(it.get("text"))
    return "预计消耗" in t or "积分余额" in t


def cyan_button(img, area: tuple[int, int, int, int], near_y: int | None = None) -> tuple | None:
    """在截图 area（左, 上, 右, 下）里找剪映那种青色的实心按钮（“开始朗读”“导出”）：返回它的框，没有返回 None。
    选中的音色卡片只有一圈青色的边、不是实心的，不算。"""
    if img is None:
        return None
    try:
        import numpy as np
        x0, y0, x1, y1 = [int(v) for v in area]
        arr = np.asarray(img.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.int16)
    except Exception:  # noqa: BLE001
        return None
    if arr.size == 0:
        return None
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    mask = (g > 140) & (b > 140) & (g - r > 70) & (b - r > 70)
    hgt, wid = mask.shape
    seen = np.zeros_like(mask)
    best, best_key = None, None
    ys, xs = np.nonzero(mask)
    for sy, sx in zip(ys[::7], xs[::7]):               # 隔几个点开始找一块，块内全部连起来
        if seen[sy, sx]:
            continue
        stack, pts = [(sy, sx)], []
        seen[sy, sx] = True
        while stack and len(pts) < 40000:
            y, x = stack.pop()
            pts.append((y, x))
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < hgt and 0 <= nx < wid and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        py = [p[0] for p in pts]
        px = [p[1] for p in pts]
        bx0, bx1, by0, by1 = min(px), max(px), min(py), max(py)
        bw, bh = bx1 - bx0 + 1, by1 - by0 + 1
        fill = len(pts) / float(bw * bh)
        if bw < 30 or bh < 10 or bh > 80 or not (2.8 <= bw / bh <= 10) or fill < 0.45:
            continue
        cy = y0 + (by0 + by1) // 2
        key = (abs(cy - near_y) if near_y is not None else 0, -(by1))
        if best_key is None or key < best_key:
            best, best_key = (int(x0 + bx0), int(y0 + by0), int(x0 + bx1), int(y0 + by1)), key
    return best


def clone_section(items: list[dict]) -> list[str]:
    """“收藏”页里“克隆音色”那一段（标题下面、下一个标题“热门”上面）的音色名：你自己克隆好的音色。
    “点击克隆”不算。找不到下一个标题就不认（免得把下面一大片都当成克隆音色）。"""
    out = []
    for h in items:
        if _sq(h.get("text")) != "克隆音色":
            continue
        hx, hy = h["box"][0], h["box"][3]
        nxt = [it for it in items if _sq(it.get("text")) in VOICE_TABS and it is not h
               and abs(it["box"][0] - hx) <= 60 and 0 < it["box"][1] - hy <= 400]
        if not nxt:
            continue
        bottom = min(it["box"][1] for it in nxt)
        for it in items:
            t = str(it.get("text") or "").strip()
            if hy < it["box"][1] < bottom and VOICE_NAME.match(t) and t not in NOT_VOICES:
                out.append(t)
    return list(dict.fromkeys(out))


def closest_voice(want: str, seen: list[str], cutoff: float = 0.75) -> str:
    """剪映里见过的音色里和 want 最像的那个（只差一个字这种：“知性女生” → “知性女声”）。都不够像返回空。"""
    w = _sq(want)
    best, score = "", 0.0
    for name in seen:
        r = SequenceMatcher(None, w, _sq(name)).ratio()
        if r > score:
            best, score = name, r
    return best if score >= cutoff and best != want else ""


# 选中字幕以后右边属性面板最上面那排标签（找“朗读”时用来认整串）
PANEL_TABS = ("字幕", "文本", "动画", "朗读", "数字人", "跟踪", "智能字幕")
PANEL_WAIT_S = 20
LANGDU_MISREADS = ("朗渎", "郎读", "朗讀", "朗诀", "郎渎")


class AutoError(RuntimeError):
    pass


def shots_dir() -> Path:
    from ..paths import DATA_DIR
    d = DATA_DIR / "debug" / "jianying"
    d.mkdir(parents=True, exist_ok=True)
    return d


class Screen:
    """剪映窗口：截图、认字、点字。"""

    def __init__(self, hwnd: int, hands, shots: Path):
        self.hwnd, self.hands, self.shots = hwnd, hands, shots
        self.items: list[dict] = []
        self.size = (1, 1)
        self.origin = (0, 0)
        self.n = 0
        self.last_shot = ""
        self.img = None
        self.on_switch = None             # 换到了剪映的另一个窗口（剪辑页面）：叫到前面、放大

    def _follow(self) -> None:
        """剪映打开草稿后，剪辑页面是另一个窗口、首页那个藏起来了：跟着换到现在看得见的那个剪映窗口。"""
        try:
            wins = desktop.app_windows(APP_EXE)
        except Exception:  # noqa: BLE001
            wins = []
        if not wins:
            return
        here = next((w for w in wins if w[0] == self.hwnd), None)
        best = wins[0]
        if best[0] == self.hwnd:
            return
        if here is None or not desktop.is_visible(self.hwnd) or best[2] > here[2] * 1.2:
            log.info("剪映换了窗口（%s → %s）：跟着换过去", self.hwnd, best[1] or best[0])
            self.hwnd = best[0]
            if callable(self.on_switch):
                self.on_switch(best[0])

    def look(self, tag: str = "") -> list[dict]:
        self._follow()
        if not desktop.is_window(self.hwnd):
            raise AutoError("剪映的窗口不见了（被关掉了，或者崩溃了）")
        r = desktop.rect(self.hwnd)
        img = desktop.grab(r)
        self.img = img
        self.origin, self.size = (r[0], r[1]), img.size
        if tag:
            # 截图先放在内存里（最近 3 张）：只有哪一步出错了才存到 debug\\jianying（见 save_recent），平常不留
            self.n += 1
            name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{self.n:02d}_{tag}.png"
            self.recent = (list(getattr(self, "recent", [])) + [(name, img)])[-3:]
        self.items = desktop.ocr(img)
        return self.items

    def save_recent(self) -> str:
        """出错了：把内存里最近的几张截图存下来（发给主人看、排查用），返回最后一张的路径。"""
        for name, img in getattr(self, "recent", []):
            p = self.shots / name
            try:
                img.save(p)
                self.last_shot = str(p)
            except OSError:
                pass
        self.recent = []
        return self.last_shot

    def find(self, targets, region=None, exact: bool = False) -> dict | None:
        return desktop.find_text(self.items, targets, region=region, exact=exact, size=self.size)

    def click(self, item: dict, dy: int = 0, double: bool = False) -> None:
        x, y = desktop.center(item)
        self.hands.click(self.origin[0] + x, self.origin[1] + y + dy, double=double)

    def wait(self, targets, timeout: float, region=None, tag: str = "", exact: bool = False, every: float = 1.5):
        end = time.time() + timeout
        while True:
            self.look(tag if time.time() + every >= end else "")
            hit = self.find(targets, region=region, exact=exact)
            if hit or time.time() >= end:
                if hit and tag:
                    self.look(tag)
                    hit = self.find(targets, region=region, exact=exact) or hit
                return hit
            self.hands.check()
            time.sleep(every)

    def zoom(self, region, scale: float = 2.0) -> list[dict]:
        """把刚才截图里的一小块放大再认一遍字（小字、彩色按钮上的字整张图里认不出来）。坐标换回整张图的。"""
        if self.img is None:
            return []
        w, h = self.size
        box = (int(region[0] * w), int(region[1] * h), int(region[2] * w), int(region[3] * h))
        if box[2] - box[0] < 4 or box[3] - box[1] < 4:
            return []
        part = self.img.crop(box)
        part = part.resize((int(part.width * scale), int(part.height * scale)))
        out = []
        for it in desktop.ocr(part):
            b = it["box"]
            out.append({**it, "box": (box[0] + int(b[0] / scale), box[1] + int(b[1] / scale),
                                      box[0] + int(b[2] / scale), box[1] + int(b[3] / scale))})
        return out

    def editor_mark(self, stamp: str = "", deep: bool = True) -> dict | None:
        """是不是已经在剪辑页面了（用刚才 look 的结果）：右上角的“导出”；或者剪辑页面才有的字认出两个；
        还不行就把最上面一条放大再认（“导出”、草稿名里的时间）。是的话返回认出来的那个字。"""
        hit = self.find(("导出",), region=TOP_RIGHT)
        if hit:
            return hit
        marks = [h for h in (self.find((m,)) for m in EDITOR_MARKS) if h]
        if len({h["text"] for h in marks}) >= 2:
            return marks[0]
        if not deep:
            return None
        band = self.zoom(TOP_BAND)
        hit = desktop.find_text(band, ("导出", "发布模板"))
        if hit:
            return hit
        key = re.sub(r"\s+", "", stamp or "")
        if len(key) >= 6:
            for it in band:
                if key in re.sub(r"\s+", "", str(it.get("text") or "")):
                    return it
        return None

    def wait_editor(self, timeout: float, stamp: str = "", tag: str = "editor", every: float = 1.5):
        end = time.time() + timeout
        while True:
            self.look()
            hit = self.editor_mark(stamp)
            if hit or time.time() >= end:
                if tag:
                    self.look(tag if hit else f"{tag}_missing")      # 不管认没认出来都留一张截图
                return hit
            self.hands.check()
            time.sleep(every)

    def where(self) -> str:
        """剪映现在停在哪：editor（剪辑页面）/ home（首页）/ 空（认不出来）。用刚才 look 的结果。"""
        if self.editor_mark(deep=False):
            return "editor"
        if self.find(HOME_MARKS):
            return "home"
        return ""

    def dismiss_popups(self, rounds: int = 2) -> None:
        """剪映打开时偶尔弹的提示（新功能介绍、更新提醒）：点“我知道了 / 跳过 / 以后再说”。"""
        for _ in range(rounds):
            self.look()
            hit = self.find(POPUP_BUTTONS, exact=True)
            if not hit:
                return
            self.click(hit)
            time.sleep(1.0)


def _audio_files(roots: list[Path]) -> dict[str, float]:
    out = {}
    for root in roots:
        if not root or not root.is_dir():
            continue
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                if os.path.splitext(f)[1].lower() in AUDIO_EXT:
                    p = os.path.join(dirpath, f)
                    try:
                        out[p] = os.path.getmtime(p)
                    except OSError:
                        continue
    return out


def _jy_windows() -> list[int]:
    """剪映所有看得见的窗口：首页（标题带“剪映”）和剪辑页面（标题是草稿名，不带“剪映”两个字）。"""
    try:
        hs = [w[0] for w in desktop.app_windows(APP_EXE)]
    except Exception:  # noqa: BLE001
        hs = []
    h = desktop.find_window(TITLES, EXCLUDE)
    if h and h not in hs:
        hs.append(h)
    return hs


def _close_jianying(timeout: float = 25.0) -> None:
    """像点右上角的 × 一样关掉剪映（剪映自己会保存）。剪辑页面是单独的窗口、标题是草稿名：
    2026-11-22 19:18 只给藏起来的首页窗口发了“关闭”，剪辑页面一直开着，等了 30 秒说“关不掉”。
    现在剪映的每个窗口都发，关掉剪辑页面后冒出来的首页也接着关。"""
    if not _jy_windows():
        return
    end = time.time() + timeout
    asked: dict[int, float] = {}
    while time.time() < end:
        for h in _jy_windows():
            if time.time() - asked.get(h, -99.0) >= 5.0:      # 没反应的窗口隔几秒再请它关一次
                desktop.close(h)
                asked[h] = time.time()
        time.sleep(1.0)
        if not _jy_windows():
            if desktop.process_running(APP_EXE):
                time.sleep(1.5)
            time.sleep(1.5)
            return
    if _jy_windows():
        raise AutoError("剪映开着、关不掉（可能正在导出，或者弹着对话框）：先手动关掉剪映，再让她做一次")


ORDER = ["prepare", "launch", "home", "open", "editor", "export", "export_dialog", "export_wait",
         "select", "panel", "voice", "start", "wait", "close", "done"]


class _Run:
    """一次在剪映里的操作。每一步做完把 phase 往后挪；被你打断（Resumed）后 recover() 看剪映停在哪，
    把 phase 挪回能安全重做的那一步。"""

    def __init__(self, settings: dict, draft_name: str, draft_dir: Path, stop, say, read: bool,
                 voice: str = "", n: int = 0, texts: list[str] | None = None, info: dict | None = None, hold=None):
        self.settings, self.draft_name, self.draft_dir = settings, draft_name, Path(draft_dir)
        self.stop, self._say, self.read = stop, say, read
        self.voice, self.n, self.texts = voice, n, list(texts or [])
        self.info = info if info is not None else {}     # 告诉外面：真正用的音色（voice）、“朗读”里见过的音色（voices）
        self.seen: list[str] = []
        self.search_row = 0                              # 音色搜索框那一行（框里是她打的字，不是音色）
        self.exe = jianying.exe_path(settings)
        self.phase, self.step = "prepare", "准备"
        self.hwnd, self.scr = 0, None
        self.before: dict[str, float] = {}
        self.t0 = 0.0
        self.roots: list[Path] = []
        self.got: list[Path] = []
        self.started = False                 # “开始朗读”点过了（只点一次）
        self.hands = desktop.Hands(stop, on_pause=lambda: self.say(PAUSED),
                                   on_resume=lambda: self.say("你不动了，她接着做"),
                                   hold=hold, on_hold=lambda: self.say(HELD),
                                   on_unhold=lambda: self.say("你点了继续：手离开键盘鼠标 3 秒她就接着做"))

    def say(self, text: str) -> None:
        """告诉外面现在在做什么（界面上的进度），也写进日志：哪一步卡住了、停下等了几次，看日志就知道。"""
        log.info("剪映：%s", text)
        self._say(text)

    # ---------- 每一步 ----------
    def _p_prepare(self) -> None:
        self.step = "等你不用电脑"
        self.hands.watch.wait_idle()                     # 你正在用电脑的话，先等你停下
        self.step = "关掉开着的剪映（新草稿要重开剪映才看得到）"
        self.say(self.step)
        _close_jianying()
        ud = jianying.user_data_dir()
        self.roots = [self.draft_dir] + ([ud.parent] if ud else [])     # 草稿文件夹 + 剪映自己的数据文件夹（缓存）
        if self.read:
            self.before = _audio_files(self.roots)
        self.t0 = time.time()
        self.phase = "launch"

    def _p_launch(self) -> None:
        self.step = "打开剪映"
        self.say(self.step)
        hwnd = desktop.find_window(TITLES, EXCLUDE)
        if not hwnd:
            subprocess.Popen([str(self.exe)], cwd=str(self.exe.parent))       # noqa: S603
            end = time.time() + 60
            while not hwnd and time.time() < end:
                time.sleep(1.5)
                hwnd = desktop.find_window(TITLES, EXCLUDE)
            if not hwnd:
                raise AutoError("剪映打开了一分钟还没出现窗口")
            time.sleep(2.0)
        self._front(hwnd)
        self.phase = "home"

    def _p_home(self) -> None:
        self.step = "等剪映首页"
        self.say(self.step)
        scr = self.scr
        hit = scr.wait(HOME_MARKS + ("导出",), 60, tag="home")
        if not hit:
            raise AutoError("一分钟了还没看到剪映首页（“开始创作”“草稿”这些字）")
        if scr.where() == "editor":
            self.phase = "editor"
            return
        scr.dismiss_popups()
        if scr.find(("登录",), exact=True) and scr.find(("扫码", "抖音登录", "手机号")):
            raise AutoError("剪映要先登录（文本朗读要登录才能用）：在那台电脑上打开剪映登录一次，再让她做")
        self.phase = "open"

    def _p_open(self) -> None:
        self.step = f"打开草稿「{self.draft_name}」"
        self.say(self.step)
        scr = self.scr
        hit = None
        end = time.time() + 8
        while not hit:
            self.hands.check()
            scr.look("drafts" if time.time() + 1.5 >= end else "")
            hit = find_draft(scr.items, self.draft_name)
            if hit or time.time() >= end:
                break
            time.sleep(1.5)
        if not hit:
            hit = newest_like(scr.items, self.draft_name)
            if hit:
                log.info("剪映首页：草稿名字结尾没认清（“%s”），用最新的那个名字开头一样的草稿", hit.get("text"))
        if not hit:
            # 首页没看到：用草稿搜索框搜名字最后的时间（名字里最不会重的那一截）
            box = scr.find(("搜索草稿", "搜索"))
            stamp = self.draft_name.split()[-1] if " " in self.draft_name else self.draft_name[-8:]
            if box:
                scr.click(box)
                self.hands.type(stamp)
                self.hands.keys("enter")
                time.sleep(1.5)
                scr.look("search")
                hit = find_draft(scr.items, self.draft_name)
        if not hit:
            scr.look("drafts_missing")
            log.warning("剪映首页没认出草稿「%s」，屏幕上认出来的字：%s", self.draft_name,
                        "｜".join(str(it.get("text") or "") for it in scr.items)[:600])
            raise AutoError(f"首页的草稿列表里没认出「{self.draft_name}」（剪映可能把名字缩短了，截图里看得到列表；"
                            "草稿文件夹要和剪映“全局设置 → 草稿位置”一样）")
        log.info("剪映首页认出草稿「%s」：卡片上写的是“%s”", self.draft_name, hit.get("text"))
        scr.click(hit, dy=-max(30, (hit["box"][3] - hit["box"][1]) * 3))     # 点草稿的封面
        stamp = self.draft_name.split()[-1] if " " in self.draft_name else ""
        if not scr.wait_editor(15, stamp, tag=""):
            scr.look()
            again = find_draft(scr.items, self.draft_name)
            if again and scr.find(HOME_MARKS):                    # 还在首页：再双击一次那张草稿
                scr.click(again, double=True)
        if not scr.wait_editor(90, stamp):
            log.warning("剪映：草稿点开后没认出剪辑页面，屏幕上认出来的字：%s",
                        "｜".join(str(it.get("text") or "") for it in scr.items)[:600])
            raise AutoError("草稿点开一分半钟了，还没认出剪辑页面（右上角的“导出”、左上的“素材 / 音频 / 文本”）")
        time.sleep(2.0)
        self.phase = "editor"

    def _p_editor(self) -> None:
        self.step = "剪辑页面"
        self.scr.dismiss_popups()
        self.phase = "select" if self.read else ("export" if getattr(self, "export", False) else "done")

    # ---------- 导出成视频（成片用；导出没成功不算整件事失败，见 produce.py） ----------
    def _p_export(self) -> None:
        self.step = "点右上角“导出”"
        self.say(self.step)
        scr = self.scr
        scr.look("export")
        hit = scr.find(("导出",), region=TOP_RIGHT, exact=True)
        if not hit:
            w, h = scr.size
            box = cyan_button(scr.img, (int(w * 0.75), 0, w, int(h * 0.12)))
            if box:
                hit = {"x": (box[0] + box[2]) // 2, "y": (box[1] + box[3]) // 2, "text": "导出"}
        if not hit:
            raise AutoError("右上角没找到“导出”按钮")
        self.export_t0 = time.time()
        scr.click(hit)
        time.sleep(2.0)
        self.phase = "export_dialog"

    def _p_export_dialog(self) -> None:
        self.step = "导出设置里点“导出”"
        self.say(self.step)
        scr = self.scr
        if not scr.wait(("导出至", "作品名称", "分辨率", "码率", "帧率"), 15, tag="export_dialog"):
            raise AutoError("点了“导出”，但没看到导出设置")
        path_hit = scr.find(("导出至",))
        self.export_hint = ""
        if path_hit:
            row = [it for it in scr.items if abs(it["y"] - path_hit["y"]) < 14 and it["x"] > path_hit["x"]]
            self.export_hint = " ".join(it["text"] for it in sorted(row, key=lambda it: it["x"]))
        w, h = scr.size
        box = cyan_button(scr.img, (int(w * 0.45), int(h * 0.55), w, h))
        if not box:
            btn = [it for it in scr.items if _sq(it.get("text")) == "导出" and it["y"] > h * 0.5]
            if not btn:
                raise AutoError("导出设置里没找到下面的“导出”按钮")
            scr.click(btn[-1])
        else:
            scr.click({"x": (box[0] + box[2]) // 2, "y": (box[1] + box[3]) // 2, "text": "导出"})
        time.sleep(3.0)
        self.phase = "export_wait"

    def _p_export_wait(self) -> None:
        self.step = "等剪映导出（这一步不用动鼠标）"
        self.say(self.step)
        end = time.time() + float(self.settings.get("jy_export_timeout") or 1800)
        while time.time() < end:
            if self.stop():
                raise desktop.DesktopError("取消了")
            time.sleep(4.0)
            try:
                self.scr.look("export_wait")
            except AutoError:
                continue
            if self.scr.find(("导出完成", "打开文件夹", "已导出", "发布到抖音")):
                break
            if self.scr.find(("替换", "已存在")):
                hit = self.scr.find(("替换",), exact=True)
                if hit:
                    self.scr.click(hit)
        else:
            raise AutoError("等了很久，剪映还没导出完")
        self.exported = _new_video(self.export_hint, self.draft_dir, getattr(self, "export_t0", time.time()))
        done = self.scr.find(("完成", "关闭"), exact=True)
        if done:
            self.scr.click(done)
        self.phase = "done"

    def _p_select(self) -> None:
        self.step = "选中所有字幕"
        self.say(self.step)
        scr = self.scr
        scr.look("timeline")
        seg = scr.find([t[:6] for t in self.texts[:5] if t] + [t[:3] for t in self.texts[:3] if len(t) >= 3], region=LOWER)
        if not seg:
            raise AutoError("时间线上没认出字幕片段（剪映的时间线可能缩得太小、字看不清）")
        scr.click(seg)
        self.hands.keys("ctrl", "a")
        time.sleep(1.0)
        self.phase = "panel"

    def _p_panel(self) -> None:
        self.step = "打开“朗读”"
        self.say(self.step)
        region = (0.55, 0.0, 1.0, 0.6)
        end = time.time() + PANEL_WAIT_S                 # 电脑卡（12-05 剪映提示“系统资源不足”）时面板出来得慢
        tab = None
        while tab is None:
            tab = self.scr.wait(("朗读",), 3, region=region, exact=True, tag="panel")
            if tab is None:
                # 一排标签挨得近，常被认成一整串“字幕文本动画朗读数字人”：在串里切出“朗读”那一块
                tab = desktop.find_in_row(self.scr.items, "朗读", PANEL_TABS, region=region, size=self.scr.size,
                                          img=self.scr.img)
            if tab is None:
                # 小字常认错一个字（朗渎 / 郎读……）：只认这一排标签附近的、两个字的
                tab = self.scr.find(LANGDU_MISREADS, region=(0.70, 0.0, 1.0, 0.12), exact=True)
            if tab is None:
                # 字太小：把右边面板最上面那一条放大再认一遍
                zoomed = self.scr.zoom((0.70, 0.0, 1.0, 0.12), 2.0)
                tab = desktop.find_text(zoomed, ("朗读",), exact=True) or desktop.find_in_row(
                    zoomed, "朗读", PANEL_TABS, img=self.scr.img)
            if tab is None and time.time() >= end:
                break
        if not tab:
            raise AutoError("右边的属性面板里没找到“朗读”（选中字幕以后才会出现）")
        log.info("找到“朗读”：%s", tab.get("box"))
        self.scr.click(tab)
        time.sleep(1.5)
        self.phase = "voice"

    def _p_voice(self) -> None:
        if not self.voice:
            self.phase = "start"
            return
        self.step = f"选音色「{self.voice}」"
        self.say(self.step)
        clone = bool(self.settings.get("voice_clone")) or _sq(self.voice) in {
            _sq(x) for x in (self.settings.get("jy_clone_voices") or [])}
        hit = self._pick_clone(self.voice) if clone else self._search_voice(self.voice)
        self.scr.click(hit)
        used = str(hit.get("text") or self.voice).strip()
        self.info["voice"] = self.voice if used.endswith(("...", "…")) or len(used) < 2 else used
        time.sleep(1.2)
        self._points_gate("voice")                       # 克隆音色：选的时候可能就问要不要消耗积分
        self._voice_settings(hit)                        # 点音色卡片上的调节按钮：语速、音量按主人说的设
        self.phase = "start"

    # ---------- 音色的语速、音量（点选中的音色卡片右边的调节按钮）----------
    def _wanted(self) -> tuple[float | None, float | None]:
        """这次要的语速（倍）、音量（%）：主人命令里说的 > 设置里的；没说、又是默认值就不用去调。"""
        def num(*keys):
            for k in keys:
                v = self.settings.get(k)
                try:
                    if v not in (None, ""):
                        return float(v)
                except (TypeError, ValueError):
                    continue
            return None
        speed, volume = num("speed", "jy_speed"), num("volume", "jy_volume")
        if speed is not None and abs(speed - 1.0) < 0.01:
            speed = None
        if volume is not None and abs(volume - 100.0) < 0.5:
            volume = None
        return speed, volume

    def _settings_button(self, hit: dict) -> tuple[int, int] | None:
        """选中的音色卡片（一圈青色的边）右边那个“调节”小按钮的位置（截图里的坐标）。"""
        scr = self.scr
        img = scr.img
        if img is None:
            return None
        w, h = scr.size
        x0, y0 = desktop.center(hit)
        th = max(10, hit["box"][3] - hit["box"][1])
        try:
            rgb = img.convert("RGB")
        except Exception:  # noqa: BLE001
            return None
        px = rgb.load()
        cyan = lambda p: p[1] > 140 and p[2] > 140 and p[1] - p[0] > 70   # noqa: E731
        edge = None
        for x in range(x0 + th, min(w - 1, x0 + int(0.12 * w))):          # 往右找卡片的青色边
            if cyan(px[x, y0]):
                edge = x
                break
        if edge is None:
            return None
        top, bottom = max(0, y0 - th), min(h - 1, y0 + th)
        cols = []
        for x in range(hit["box"][2] + 2, edge - 2):
            on = False
            for y in range(top, bottom):
                p = px[x, y]
                if not cyan(p) and (p[0] + p[1] + p[2]) / 3 > 150:
                    on = True
                    break
            cols.append(on)
        blobs, start = [], None
        for i, on in enumerate(cols + [False]):
            if on and start is None:
                start = i
            elif not on and start is not None:
                blobs.append((start, i - 1))
                start = None
        if not blobs:
            return None
        a, b = blobs[-1]                                                     # 最右边那个就是调节按钮（左边是收藏的星星）
        return hit["box"][2] + 2 + (a + b) // 2, y0

    def _voice_settings(self, hit: dict) -> None:
        speed, volume = self._wanted()
        if speed is None and volume is None:
            return
        scr = self.scr
        self.step = "设语速、音量"
        self.say(f"设语速、音量（{f'{speed:g} 倍速' if speed else ''}{'、' if speed and volume is not None else ''}"
                 f"{f'音量 {volume:g}%' if volume is not None else ''}）")
        scr.look("voice_card")
        hy = desktop.center(hit)[1]
        near = [it for it in scr.items if abs(desktop.center(it)[1] - hy) <= 20
                and not (self.search_row and abs(desktop.center(it)[1] - self.search_row) < 18)]
        again = desktop.find_text(near, (str(hit.get("text") or "").rstrip(".…"),), region=RIGHT, size=scr.size)
        # 选中以后卡片上的名字会缩成“小...”，按名字再找会找成旁边的“甜心小女孩”（2026-11-22 20:16 就点到了别的卡片上）：
        # 只认就在原来那个位置上的
        if again and abs(desktop.center(again)[0] - desktop.center(hit)[0]) > 30:
            again = None
        spot = self._settings_button(hit)
        if not spot:
            w, _ = scr.size
            x, y = desktop.center(again or hit)
            spot = (x + int(0.0242 * w), y)                                  # 认不出按钮：按剪映卡片上它的位置点
        scr.click({"box": (spot[0], spot[1], spot[0], spot[1])})
        time.sleep(1.2)
        scr.look("voice_settings")
        done = []
        if speed is not None and self._set_number(("语速",), speed, "x"):
            done.append("speed")
        if volume is not None and self._set_number(("音量",), volume, "%"):
            done.append("volume")
        self.info["speed_set"] = "speed" in done
        self.info["volume_set"] = "volume" in done
        if speed is not None and "speed" not in done:
            log.warning("剪映：音色设置里没调成语速（软件会在成品草稿里按你说的调），屏幕上认出来的字：%s",
                        "｜".join(str(it.get("text") or "") for it in scr.items)[:500])
        if done:
            log.info("剪映：音色设置里调好了%s", "、".join(
                (f"语速 {speed:g} 倍" if k == "speed" else f"音量 {volume:g}%") for k in done))
        if volume is not None and "volume" not in done:
            log.info("剪映：音色设置里只有语速、没有音量，音量 %g%% 在成品草稿里调", volume)
        scr.look()
        if any(re.fullmatch(r"^.?速$", _sq(it.get("text"))) or re.fullmatch(r"\d+(?:\.\d+)?[xX×]", _sq(it.get("text")))
               for it in scr.items if desktop.center(it)[0] >= RIGHT[0] * scr.size[0]):
            scr.click({"box": (spot[0], spot[1], spot[0], spot[1])})        # 再点一下调节按钮，收起设置的小窗
            time.sleep(0.8)

    def _set_number(self, labels: tuple, value: float, unit: str) -> bool:
        """在设置小窗里找到 labels（“语速”）那一行右边的数字框，改成 value。"""
        scr = self.scr
        w, h = scr.size
        lab = desktop.find_text(scr.items, labels, region=RIGHT, size=scr.size)
        if not lab:
            # “语速”这两个小字常认错（2026-11-22 认成了“营速”）：认“某速”
            pat = r"^.?速$" if unit == "x" else r"^.?量$"
            lab = next((it for it in scr.items if re.fullmatch(pat, _sq(it.get("text")))
                        and desktop.center(it)[0] >= RIGHT[0] * w), None)
        units = r"(?:x|X|×|倍)" if unit == "x" else r"(?:%|dB|db)"
        num_re = r"-?\d+(?:\.\d+)?\s*" + units
        if lab:
            ly = desktop.center(lab)[1]
            nums = [it for it in scr.items if re.fullmatch(num_re + "?", _sq(it.get("text")))
                    and abs(desktop.center(it)[1] - ly) <= max(12, (lab["box"][3] - lab["box"][1]))
                    and it["box"][0] > lab["box"][2]]
        else:
            # 标签没认出来：设置小窗里带单位的数字框（“1.00x”）只有这一个，音色卡片上没有这种字
            nums = [it for it in scr.items if re.fullmatch(num_re, _sq(it.get("text")))
                    and desktop.center(it)[0] >= RIGHT[0] * w]
            nums = nums if len(nums) == 1 else []
            if nums:
                ly = desktop.center(nums[0])[1]
                lab = {"box": (0, ly, nums[0]["box"][0] - 1, ly)}
        if not nums:
            return False
        box = max(nums, key=lambda it: it["box"][0])                         # 一行里最右边那个是能改的数字框
        scr.click(box)
        time.sleep(0.3)
        self.hands.keys("ctrl", "a")
        self.hands.type(f"{value:g}")
        self.hands.keys("enter")
        time.sleep(0.8)
        scr.look()
        now = [it for it in scr.items if abs(desktop.center(it)[1] - ly) <= 14 and it["box"][0] > lab["box"][2]]
        got = "".join(_sq(it.get("text")) for it in now)
        return f"{value:g}" in got or (unit == "x" and f"{value:.1f}" in got) or (unit == "x" and f"{value:.2f}" in got)

    # ---------- 选音色（2026-11-22 照你录的两段视频做）----------
    def _learn(self) -> None:
        """把眼前“朗读”面板上的音色名记下来（界面上配音时可以从里面挑）。"""
        scr = self.scr
        w, h = scr.size
        subs = "".join(_sq(x) for x in self.texts)
        for it in scr.items:
            t = str(it.get("text") or "").strip()
            x, y = desktop.center(it)
            if not (PANEL[0] * w <= x <= PANEL[2] * w and PANEL[1] * h <= y <= PANEL[3] * h):
                continue
            if self.search_row and abs(y - self.search_row) < 18:
                continue
            if VOICE_NAME.match(t) and _sq(t) not in NOT_VOICES and not VOICE_DESC.match(t) \
                    and t not in self.seen and _sq(t) not in subs:
                self.seen.append(t)
        self.info["voices"] = list(self.seen)

    def _see(self, tag: str = "") -> None:
        self.hands.check()
        self.scr.look(tag)
        self._learn()

    def _chips(self) -> list[dict]:
        """“朗读”面板最上面那一排分类（收藏 / 克隆音色 / 热门 / 最新……）。"""
        scr = self.scr
        w, h = scr.size
        got = [it for it in scr.items if _sq(it.get("text")) in VOICE_TABS
               and desktop.center(it)[0] >= RIGHT[0] * w and desktop.center(it)[1] <= 0.25 * h]
        if not got:
            return []
        top = min(desktop.center(it)[1] for it in got)
        return [it for it in got if abs(desktop.center(it)[1] - top) <= 12]

    def _pick_clone(self, name: str) -> dict:
        """你自己克隆好的音色：点“克隆音色”那一栏，在里面找这个名字（“点击克隆”绝不点）。"""
        scr = self.scr
        self._see("voices")
        chip = next((c for c in self._chips() if _sq(c.get("text")) == "克隆音色"), None)
        if chip:
            scr.click(chip)
            time.sleep(1.5)
        mine: list[dict] = []
        for _ in range(3):
            self._see("voices_clone")
            mine = self._clone_items()
            if mine:
                break
            time.sleep(1.0)
        names = [str(it.get("text") or "").strip() for it in mine]
        self.info["clones"] = list(dict.fromkeys(list(self.info.get("clones") or []) + names))
        want = _sq(name)
        hit = next((it for it in mine if _sq(it.get("text")) == want), None) \
            or next((it for it in mine if want and (want in _sq(it.get("text")) or _sq(it.get("text")) in want)), None)
        if not hit:
            alt = closest_voice(name, names)
            hit = next((it for it in mine if str(it.get("text") or "").strip() == alt), None) if alt else None
        if not hit:
            raise AutoError(f"“克隆音色”里没找到你克隆的音色「{name}」"
                            + (f"（克隆音色里有：{'、'.join(names)}）" if names else "（克隆音色里一个都没有）"))
        log.info("剪映：在“克隆音色”里找到「%s」", hit.get("text"))
        return hit

    def _clone_items(self) -> list[dict]:
        """“克隆音色”这一段（标题下面、下一个标题上面）里的音色。"""
        scr = self.scr
        w, h = scr.size
        chips = self._chips()
        chip_y = max((desktop.center(c)[1] for c in chips), default=0)
        heads = [it for it in scr.items if _sq(it.get("text")) == "克隆音色" and desktop.center(it)[1] > chip_y + 8
                 and desktop.center(it)[0] >= RIGHT[0] * w]
        if not heads:
            return []
        head = min(heads, key=lambda it: it["box"][1])
        below = [it for it in scr.items if _sq(it.get("text")) in VOICE_TABS and it is not head
                 and it["box"][1] > head["box"][3] and abs(it["box"][0] - head["box"][0]) <= 60]
        bottom = min((it["box"][1] for it in below), default=head["box"][3] + 0.3 * h)
        out = []
        for it in scr.items:
            t = str(it.get("text") or "").strip()
            if head["box"][3] < it["box"][1] < bottom and desktop.center(it)[0] >= RIGHT[0] * w \
                    and VOICE_NAME.match(t) and _sq(t) not in NOT_VOICES and not VOICE_DESC.match(t):
                out.append(it)
        return out

    def _search_open(self) -> dict | None:
        """搜索框开着没有：开着就返回框里的字（“搜索音色”这几个字，或者上次搜的词）。"""
        scr = self.scr
        w, h = scr.size
        box = scr.find(("搜索音色",), region=(RIGHT[0], 0.0, 1.0, 0.25))
        if box:
            return box
        if self.voice and not self._chips():
            # 上次搜过：分类那一排不见了，框里是上次搜的词
            w, h = scr.size
            want = _sq(self.voice)
            hits = [it for it in scr.items if want and want in _sq(it.get("text"))
                    and desktop.center(it)[0] >= RIGHT[0] * w and 0.03 * h <= desktop.center(it)[1] <= 0.25 * h]
            if hits:
                return min(hits, key=lambda it: it["box"][1])        # 框在最上面，搜出来的音色在它下面
        if scr.find(("猜你想搜",), region=(RIGHT[0], 0.0, 1.0, 0.4)):
            return scr.find(("搜索音色",), region=(RIGHT[0], 0.0, 1.0, 0.25)) or {"box": self._search_guess(), "text": ""}
        return None

    def _search_guess(self) -> tuple[int, int, int, int]:
        """搜索框大概在哪：分类那一排的位置（搜索框打开后就盖在那一排上）。"""
        w, h = self.scr.size
        y = int(self._chip_y or 0.074 * h)
        return (int(0.70 * w), y - 8, int(0.90 * w), y + 8)

    _chip_y = 0

    def _search_icons(self, chips: list[dict]) -> list[tuple[int, int]]:
        """分类那一排最右边的几个小图标（展开 / 搜索 / 筛选）的位置，从右往左。图标没有字，按截图里亮的地方找。"""
        scr = self.scr
        img = scr.img
        if img is None or not chips:
            return []
        w, h = scr.size
        cy = int(sum(desktop.center(c)[1] for c in chips) / len(chips))
        th = max(10, int(sum(c["box"][3] - c["box"][1] for c in chips) / len(chips)))
        x0 = max(c["box"][2] for c in chips) + th
        x1 = int(w * 0.995)
        if x1 - x0 < th * 2:
            return []
        try:
            band = img.convert("L").crop((x0, max(0, cy - th), x1, min(h, cy + th)))
        except Exception:  # noqa: BLE001
            return []
        bw, bh = band.size
        px = band.load()
        cols = [any(px[x, y] > 150 for y in range(bh)) for x in range(bw)]
        blobs, start, gap = [], None, 0
        for x, on in enumerate(cols + [False] * (th + 1)):
            if on:
                if start is None:
                    start = x
                gap = 0
            elif start is not None:
                gap += 1
                if gap > max(4, th // 2):
                    blobs.append((start, x - gap))
                    start, gap = None, 0
        spots = [(x0 + (a + b) // 2, cy) for a, b in blobs if 3 <= b - a <= th * 3]
        return list(reversed(spots))

    def _open_search(self) -> dict:
        """点分类那一排右边的放大镜，打开搜索框。返回搜索框（点它就能打字）。"""
        scr = self.scr
        self._see("voices")
        box = self._search_open()
        if box:
            return box
        chips = self._chips()
        if chips:
            self._chip_y = int(sum(desktop.center(c)[1] for c in chips) / len(chips))
        w, h = scr.size
        spots = self._search_icons(chips)
        # 右边第一个是“筛选”，第二个是放大镜，第三个是“展开分类”；认不出图标就按剪映界面上放大镜的位置点
        tries = spots[1:3] + spots[:1] + [(int(0.9707 * w), int(self._chip_y or 0.0736 * h))]
        for x, y in tries:
            self.hands.check()
            scr.click({"box": (x, y, x, y)})
            time.sleep(1.0)
            self._see("voice_search_open")
            box = self._search_open()
            if box:
                return box
        raise AutoError("“朗读”里没打开音色搜索框（分类那一排右边的放大镜没点到）")

    def _search_voice(self, name: str) -> dict:
        """点放大镜，搜音色名，按回车，用搜出来的第一个音色。搜不到就说清楚。"""
        scr = self.scr
        box = self._open_search()
        self.search_row = desktop.center(box)[1]
        scr.click(box)
        self.hands.keys("ctrl", "a")
        self.hands.type(name)
        time.sleep(0.6)
        self.hands.keys("enter")
        first, empty = None, False
        end = time.time() + 20
        while time.time() < end:
            time.sleep(1.5)
            self._see("voice_search")
            if scr.find(("资源加载中", "加载中")):
                continue
            first = self._first_result()
            empty = bool(scr.find(NO_RESULT, region=RIGHT))
            if first or empty:
                break
        if not first:
            raise AutoError(f"剪映的音色库里搜不到「{name}」，没找到想要的音色（换个音色名再让她做）")
        n = len(self._results())
        log.info("剪映：搜「%s」出来 %s 个音色，用第一个「%s」", name, n, first.get("text"))
        return first

    def _results(self) -> list[dict]:
        scr = self.scr
        w, h = scr.size
        top = (self.search_row or 0) + max(14, int(0.012 * h))
        out = []
        for it in scr.items:
            t = str(it.get("text") or "").strip()
            x, y = desktop.center(it)
            if y <= top or x < PANEL[0] * w or y > PANEL[3] * h:
                continue
            if _sq(t) in NOT_VOICES or VOICE_DESC.match(t) or _sq(t).startswith("预计消耗") or "积分" in t:
                continue
            if VOICE_NAME.match(t) or re.fullmatch(r"[\u4e00-\u9fa5A-Za-z0-9·]{1,6}(?:\.\.\.|…)", t):
                out.append(it)
        row = max(10, int(0.02 * h))
        return sorted(out, key=lambda it: (desktop.center(it)[1] // row, desktop.center(it)[0]))

    def _first_result(self) -> dict | None:
        res = self._results()
        return res[0] if res else None

    def _p_start(self) -> None:
        self.step = "点“开始朗读”"
        self.say(self.step)
        scr = self.scr
        scr.look("before_start")
        go = self._find_start()
        if not go:
            log.warning("剪映：没认出“开始朗读”按钮，屏幕上认出来的字：%s",
                        "｜".join(str(it.get("text") or "") for it in scr.items)[:600])
            raise AutoError("没找到“开始朗读”按钮")
        scr.click(go)                         # 被你打断的话在点之前就停下了：点了就是点了，只点一次
        self.started = True
        time.sleep(1.5)
        self._points_gate("start")            # 克隆音色：点“开始朗读”时问要不要消耗积分
        self.phase = "wait"

    def _find_start(self) -> dict | None:
        """“开始朗读”按钮：青底白字、字很小，整张截图里常常认不出来（2026-11-22 18:51 就是这样，按钮明明在）。
        先照常认字；认不出就把右下那块放大再认；还不行就按颜色找那个青色的实心按钮
        （在“朗读跟随文本更新”那一行的右边）。"""
        scr = self.scr
        go = scr.find(("开始朗读",), region=RIGHT, exact=True) or scr.find(("开始朗读",), region=RIGHT)
        if go:
            return go
        w, h = scr.size
        anchor = scr.find(("朗读跟随文本更新", "朗读跟随"), region=RIGHT)
        if anchor:
            ay = desktop.center(anchor)[1]
            region = (0.7, max(0.0, (ay - 0.03 * h) / h), 1.0, min(1.0, (ay + 0.03 * h) / h))
        else:
            region = (0.7, 0.35, 1.0, 1.0)
        zoomed = scr.zoom(region, 2.5)
        go = desktop.find_text(zoomed, ("开始朗读",)) or desktop.find_text(zoomed, ("开始",))
        if go:
            log.info("剪映：放大以后认出了“开始朗读”")
            return go
        box = cyan_button(scr.img, (int(0.85 * w), int(region[1] * h), w, int(region[3] * h)),
                          near_y=desktop.center(anchor)[1] if anchor else None)
        if box:
            log.info("剪映：按颜色找到“开始朗读”按钮（%s）", box)
            return {"text": "开始朗读", "box": box}
        return None

    def _points_gate(self, where: str) -> None:
        """剪映弹框问要不要消耗积分：积分够、设置里允许，就点确认；积分不够，关掉框、这次不生成配音，说清楚。
        要开会员才能用的音色：不替你开通，关掉框、说清楚。"""
        scr = self.scr
        for _ in range(3):
            scr.look(f"points_{where}")
            bar = points_bar(scr.items)
            if bar:
                need, have = bar
                self.info["points"] = f"预计消耗 {need} 积分，积分余额 {have}"
                log.info("剪映：这个音色预计消耗 %s 积分，积分余额 %s", need, have)
                if have < need:
                    raise AutoError(f"剪映的积分不够了：音色「{self.info.get('voice') or self.voice}」预计要消耗 {need} 积分，"
                                    f"只剩 {have}，这次先不生成配音（配音稿草稿留着，积分充好了再让她做一次）")
                if not self.settings.get("jy_points_ok", True):
                    raise AutoError("这个音色要消耗剪映积分，设置里没让她自动确认（“其他功能 → 剪映”里能打开）")
            state = points_state([it for it in scr.items if not _bar_item(it)])
            if not state:
                return
            seen = "｜".join(str(it.get("text") or "") for it in scr.items if it.get("text"))[:300]
            log.info("剪映弹了框（%s，%s）：%s", where, state, seen)
            if state in ("lack", "vip") or not self.settings.get("jy_points_ok", True):
                cancel = scr.find(CANCEL_WORDS, exact=True)
                if cancel:
                    scr.click(cancel)
                    time.sleep(1.0)
                if state == "lack":
                    raise AutoError(f"剪映的积分不够了：音色「{self.info.get('voice') or self.voice}」要消耗积分，"
                                    "这次先不生成配音（配音稿草稿留着，积分充好了再让她做一次）")
                if state == "vip":
                    raise AutoError(f"音色「{self.info.get('voice') or self.voice}」要开通剪映会员才能用，她不会替你开通："
                                    "换一个音色再让她做")
                raise AutoError("这个音色要消耗剪映积分，设置里没让她自动确认（“其他功能 → 剪映”里能打开）")
            # 积分够：点框里的确认（离“积分”那几个字最近、在它下面的那个按钮）
            mark = next((it for it in scr.items if "积分" in _sq(it.get("text"))), None)
            btns = [it for it in scr.items if _sq(it.get("text")) in CONFIRM_WORDS]
            if mark:
                btns = [b for b in btns if b["box"][1] >= mark["box"][1] - 10] or btns
                btns.sort(key=lambda b: abs(b["box"][1] - mark["box"][1]) + abs(b["box"][0] - mark["box"][0]) / 4)
            if not btns:
                log.warning("剪映问要不要消耗积分，可是没找到确认按钮（截图：%s）", scr.last_shot)
                return
            self.say("剪映问要不要消耗积分：积分够，确认")
            self.info["points"] = seen[:120]
            scr.click(btns[0])
            time.sleep(1.5)
        raise AutoError("剪映一直在问要不要消耗积分，点了确认也没过去（截图里能看到那个框）")

    def _p_wait(self) -> None:
        self.step = "等配音生成（这一步不用动鼠标，你用电脑没关系，别关剪映就行）"
        self.say(self.step)
        self.got = _wait_audio(self.roots, self.before, self.t0, self.n, 40 + 5 * self.n, self.scr, self.stop)
        if not self.got:
            raise AutoError("点了“开始朗读”，但等了很久没有新的配音生成出来（可能要登录剪映，或者网络不好）")
        try:
            self.scr.look("done")
        except AutoError:
            pass
        self.phase = "close"

    def _p_close(self) -> None:
        self.step = "关掉剪映（剪映自己会保存）"
        self.say(self.step)
        try:
            _close_jianying(30)
        except AutoError as e:
            if not self.got:
                raise
            # 配音已经生成好了：剪映关不掉不影响后面拼接配音，照样往下做（打开成品草稿前会再关一次）
            log.warning("剪映：配音已经生成了，但剪映没关掉（%s），接着往下做", e)
            self.info["left_open"] = True
        self.phase = "done"

    # ---------- 被打断以后 ----------
    def _front(self, hwnd: int) -> None:
        self.hwnd = hwnd
        desktop.maximize(hwnd)
        desktop.activate(hwnd)
        # 把剪映叫到前面时她按了一下 Alt（Windows 不让后台程序随便抢前台）：这是她自己按的，记下来，
        # 不然下一步一看“刚有人按了键盘”，就以为是你在用电脑——2026-11-22 就这样停下、接着做、又停下，一直转圈
        self.hands.watch.mark()
        if self.scr is None:
            self.scr = Screen(hwnd, self.hands, shots_dir())
            self.scr.on_switch = self._front
        self.scr.hwnd = hwnd

    def recover(self) -> None:
        """你不动了：把剪映叫回前面，看它停在哪，把 phase 挪到能安全重做的那一步。"""
        if self.phase in ("prepare", "wait", "close", "done", "export_wait"):
            return                                       # 这几步不用点界面
        hwnd = desktop.find_window(TITLES, EXCLUDE)
        if not hwnd:
            self.phase = "launch"                        # 你把剪映关了：重新打开
            return
        self._front(hwnd)
        time.sleep(1.0)
        self.scr.look("resume")
        where = self.scr.where()
        i = ORDER.index(self.phase)
        if where == "home":
            self.phase = "home" if i <= ORDER.index("home") else "open"
        elif where == "editor" and self.phase.startswith("export"):
            self.phase = "export"                        # 导出设置被你关掉了：重新点“导出”
        elif where == "editor":
            if i <= ORDER.index("editor"):
                self.phase = "editor"
            elif not self.started:
                self.phase = "select"                    # 你可能点过别处：重新全选字幕、打开朗读、选音色
        # 认不出停在哪：照原来的步骤重做（那一步自己会重新看屏幕）

    def drive(self) -> None:
        until = "done"
        while self.phase != until:
            try:
                if self.phase not in ("prepare", "wait"):
                    # 每一步开始前：你点了暂停、或者你在用电脑，先停下（等剪映生成配音那一步不动电脑，不用停）
                    self.hands.check()
                getattr(self, "_p_" + self.phase)()
            except desktop.Resumed:
                self.recover()


def _wait_audio(roots: list[Path], before: dict, t0: float, n: int, timeout: float, scr: Screen, stop) -> list[Path]:
    """等剪映把每一段配音都生成出来：新出现的音频文件够数了、而且几秒钟没再多出来，就算好了。
    这一步不点界面，你用电脑没关系。"""
    end, stable_since, last = time.time() + timeout, 0.0, -1
    new: list[str] = []
    while time.time() < end:
        if stop():
            raise desktop.DesktopError("取消了")
        time.sleep(2.0)
        now = _audio_files(roots)
        new = sorted((p for p, m in now.items() if p not in before and m >= t0 - 2), key=lambda p: now[p])
        if len(new) != last:
            last, stable_since = len(new), time.time()
        if len(new) >= n and time.time() - stable_since >= 4:
            break
        if int(time.time()) % 15 == 0:
            try:
                scr.look()
            except AutoError:
                continue
            if scr.find(("登录",), exact=True) and scr.find(("扫码", "抖音登录")):
                raise AutoError("剪映要先登录：文本朗读要登录剪映账号才能用")
    return [Path(p) for p in new]


def _run(r: _Run) -> None:
    if not desktop.available():
        raise AutoError("只有在 Windows 上才能自动操作剪映")
    if r.exe is None:
        raise AutoError("没找到剪映程序（JianyingPro.exe）：在“其他功能 → 剪映”里选一下剪映的安装目录")
    desktop._engine()                                   # 先确认认字组件在（缺了直接说清楚）
    with LOCK:
        desktop.dpi_aware_thread()
        try:
            r.drive()
        except desktop.UserMoved:
            raise
        except AutoError as e:
            if r.scr:
                r.scr.save_recent()
            shot = f"（截图：{r.scr.last_shot}）" if r.scr and r.scr.last_shot else ""
            raise AutoError(f"在剪映里“{r.step}”这一步没做成：{e}{shot}") from e
        except desktop.DesktopError as e:
            if r.scr:
                r.scr.save_recent()
            raise AutoError(f"在剪映里“{r.step}”这一步没做成：{e}") from e


def read_aloud(settings: dict, draft_name: str, voice: str, n: int, texts: list[str], draft_dir: Path,
               stop=lambda: False, progress=None, info: dict | None = None, hold=None) -> list[Path]:
    """在剪映里给草稿 draft_name 的所有字幕点“文本朗读”。返回新生成的配音文件（按生成时间排好）。
    texts：草稿里的字幕（用来在时间线上认出字幕在哪）。info：填上真正用的音色（voice）和“朗读”里见过的音色（voices），
    没做成也会填（见过的音色照样能记下来）。"""
    r = _Run(settings, draft_name, draft_dir, stop, progress or (lambda _t: None), read=True, voice=voice, n=n,
             texts=texts, info=info, hold=hold)
    _run(r)
    return r.got


def _new_video(hint: str, draft_dir: Path, t0: float):
    """剪映刚导出的视频在哪：导出设置里“导出至”那一行认出来的文件夹，再加上几个常见的地方，找导出以后新出现的 mp4。"""
    import os
    roots = []
    m = re.search(r"[A-Za-z]:[\\/][^\s]*", hint or "")
    if m:
        roots.append(Path(m.group(0).rstrip("…. ")))
    home = Path(os.path.expanduser("~"))
    roots += [home / "Videos", home / "Desktop", Path(draft_dir).parent, Path(draft_dir).parent.parent]
    found = []
    for r in roots:
        try:
            if not r.exists():
                continue
            for p in list(r.glob("*.mp4")) + list(r.glob("*/*.mp4")):
                try:
                    if p.stat().st_mtime >= t0 - 5:
                        found.append(p)
                except OSError:
                    continue
        except OSError:
            continue
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def export_draft(settings: dict, draft_name: str, draft_dir: Path, stop=lambda: False, progress=None, hold=None):
    """打开剪映、打开草稿，点“导出”导出成视频。返回导出的视频文件（找不到返回 None）。"""
    r = _Run(settings, draft_name, draft_dir, stop, progress or (lambda _t: None), read=False, hold=hold)
    r.export = True
    _run(r)
    return getattr(r, "exported", None)


def open_draft(settings: dict, draft_name: str, draft_dir: Path, stop=lambda: False, progress=None,
               hold=None) -> None:
    """打开剪映、打开草稿 draft_name，停在剪辑页面给你看（剪映不关）。hold：你点了“暂停”（等你点“继续”）。"""
    _run(_Run(settings, draft_name, draft_dir, stop, progress or (lambda _t: None), read=False, hold=hold))
