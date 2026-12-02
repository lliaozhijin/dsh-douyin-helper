"""DeepSeek Harness 插件版（dsh-douyin-helper）的新功能：
精灵图桌宠、性格提示词、7 天半衰期的记忆 / 知识、只用最近 12 条上下文、群里只记值得记的、
命令先私信确认清单（改清单、取消、去重、排队）、导出发回当前聊天、剪映出成片走 MCP、跨进程剪映锁、插件外壳和安装。"""
from __future__ import annotations

import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.brain import Draft  # noqa: E402
from app.llm import LLMResult  # noqa: E402
from tests.test_features_v2 import fake_router, make_db  # noqa: E402
from tests.test_features_v6 import OWNER_UID, _agent, _inbox, _msg  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- 桌宠
class SpriteTests(unittest.TestCase):
    def setUp(self):
        from app.pet.sprite import Sprites
        self.sp = Sprites()

    def test_manifest_has_all_ten_actions_and_files(self):
        m = self.sp.m
        want = {"stand": "idle", "pat": "click", "struggle": "drag", "balloon": "random", "cat": "random",
                "sleep": "random", "wave": "random", "listen": "random", "computer": "random", "walk": "walk"}
        self.assertEqual({k: v["role"] for k, v in m["actions"].items()}, want)
        for aid, e in m["actions"].items():
            f = self.sp.sheets / e["file"]
            self.assertTrue(f.exists(), f)
            self.assertTrue(e["file"].endswith(".webp"))
            self.assertGreaterEqual(e["frames"], 60)
        self.assertEqual(m["fps"], 12)
        self.assertEqual(self.sp.size, (400, 400))

    def test_frames_are_transparent_around_the_girl(self):
        im = self.sp.frame("stand", 0)
        self.assertEqual(im.mode, "RGBA")
        a = im.getchannel("A")
        self.assertEqual(a.getpixel((2, 2)), 0)                         # 角落是透明的（绿幕抠掉了）
        self.assertEqual(a.getpixel((self.sp.foot[0], self.sp.foot[1] - 120)), 255)  # 身上是实的
        # 静态浅色背景的“听语音”也抠干净了
        lim = self.sp.frame("listen", 90).getchannel("A")
        self.assertEqual(lim.getpixel((5, 390)), 0)
        self.assertEqual(lim.getpixel((395, 200)), 0)

    def test_every_one_shot_action_ends_back_on_stand(self):
        from app.pet.sprite import IDLE, timeline
        for aid in self.sp.ids("random") + ["pat"]:
            seq, resume = timeline(self.sp, aid)
            last = seq[-1]
            p = self.sp.plan(aid)
            self.assertFalse(any(it[0] == "mix" for it in seq), aid)    # 不再叠化
            if p.get("exit") is None:
                self.assertEqual(last[0], "pop", aid)                    # 姿势对不上：转场回站立第 0 帧
                self.assertEqual(last[2], (IDLE, 0))
                self.assertEqual(resume, 0)
            else:
                self.assertEqual(resume, p["exit"], aid)                 # 对得上：直接切回站立对应的那一帧
                end = p["back"][1] if p.get("back") else p["end"]
                self.assertEqual(last, (aid, end), aid)

    def test_no_crossfade_settings_left(self):
        for aid, e in self.sp.actions.items():
            for k in ("fade_in", "fade_out", "xfade"):
                self.assertNotIn(k, e.get("plan", {}), (aid, k))
        # 几乎所有动作的第一帧都和站立的某几帧对得上，可以直接切进去
        for aid in ("pat", "struggle", "cat", "sleep", "wave", "listen", "computer"):
            self.assertTrue(self.sp.plan(aid)["enter"], aid)
        # 摸头、听语音、玩电脑、挥手做完能直接切回站立，不用转场
        for aid in ("pat", "listen", "computer", "wave"):
            self.assertIsNotNone(self.sp.plan(aid)["exit"], aid)

    def test_entering_from_a_matching_stand_frame_is_a_direct_cut(self):
        from app.pet.sprite import IDLE, Player, timeline
        enter = self.sp.plan("cat")["enter"]
        seq, _ = timeline(self.sp, "cat", (IDLE, enter[0]))
        self.assertEqual(seq[0], ("cat", 0))                             # 对得上：直接切
        bad = next(i for i in range(62) if i not in enter)
        seq, _ = timeline(self.sp, "cat", (IDLE, bad))
        self.assertEqual(seq[0], ("pop", (IDLE, bad), ("cat", 0)))       # 对不上：先转场
        # 随机动作不着急：等站立放到对得上的帧再开始（中间不出现转场）
        pl = Player(self.sp)
        pl.idle_i = bad
        pl.play("cat", wait=True)
        self.assertEqual(pl.cur, IDLE)
        self.assertTrue(pl.busy)
        shown = []
        for _ in range(80):
            d = pl.step(1 / 12)
            shown.append(d)
            if d[0] == "cat":
                break
        self.assertEqual(shown[-1], ("cat", 0))
        self.assertTrue(all(x[0] == IDLE for x in shown[:-1]))
        self.assertIn(shown[-2][1], enter)

    def test_pop_transition_runs_on_time_not_frames(self):
        from app.pet.sprite import IDLE, POP_SEC, POP_STEPS, Player
        pl = Player(self.sp)
        pl.idle_i = 30
        pl.play("pat")                                                   # 被点了：不等，用转场
        d = pl.current()
        self.assertEqual(d[0], "pop")
        qs = []
        t = 0.0
        while pl.current()[0] == "pop" and t < 2:
            qs.append(pl.current()[3])
            pl.step(1 / 60)
            t += 1 / 60
        self.assertAlmostEqual(t, POP_SEC, delta=0.04)                   # 按时间放完
        self.assertGreaterEqual(len(set(qs)), POP_STEPS // 2)            # 每次刷新都往前走（顺）
        self.assertEqual(pl.current(), ("pat", 0))
        # 松手落地：从挣扎转场回站立
        pl.stop()
        pl.hold("struggle")
        for _ in range(60):
            pl.step(1 / 12)
        pl.release()
        self.assertEqual(pl.current()[0], "pop")
        for _ in range(60):
            pl.step(1 / 60)
        self.assertEqual(pl.cur, IDLE)

    def test_pop_frames_render_without_blending_two_poses(self):
        import numpy as np
        from app.pet.sprite import POP_SPLIT, POP_STEPS, Renderer
        r = Renderer(self.sp, 0.5)
        a, b = ("stand", 20), ("stand", 0)
        raw = r.bytes(("pop", a, b, 0))
        self.assertEqual(raw, r.bytes(a))                                # 一开始就是旧姿势本身
        end = np.frombuffer(r.bytes(("pop", a, b, POP_STEPS)), np.uint8)
        self.assertEqual(end.tobytes(), r.bytes(b))                      # 最后就是新姿势本身
        mid = r.image(("pop", a, b, int(POP_SPLIT * POP_STEPS) - 1))
        self.assertLess(mid.getbbox()[3] - mid.getbbox()[1], r.image(a).getbbox()[3] - r.image(a).getbbox()[1])  # 压扁了

    def test_player_idle_loop_click_and_drag(self):
        from app.pet.sprite import Player
        pl = Player(self.sp)
        seen = {pl.step(1 / 12)[1] for _ in range(80)}
        self.assertEqual(min(seen), 0)
        self.assertEqual(max(seen), 61)                                 # 站立一直循环
        pl.hold("struggle")
        for _ in range(120):
            d = pl.step(1 / 12)
        self.assertEqual(d[0], "struggle")
        self.assertTrue(23 <= d[1] <= 50)                              # 按住时循环中间那段
        pl.release()
        for _ in range(40):
            d = pl.step(1 / 12)
        self.assertEqual(pl.cur, "stand")

    def test_player_waits_for_frames_before_starting(self):
        from app.pet.sprite import Player
        ready = {"stand"}
        pl = Player(self.sp, ready=lambda a: a in ready)
        pl.play("cat")
        for _ in range(10):
            d = pl.step(1 / 12)
        self.assertEqual(d[0], "stand")                                 # 还没解开：先接着站着
        ready.add("cat")
        d = pl.step(1 / 12)
        if d[0] == "pop":                                                # 站姿对不上：先转场
            self.assertEqual(d[2], ("cat", 0))
            for _ in range(30):
                d = pl.step(1 / 60)
                if d[0] != "pop":
                    break
        self.assertEqual(d, ("cat", 0))                                  # 好了从第一帧开始

    def test_girl_click_pats_drag_struggles_and_idles_randomly(self):
        from app.pet.girl import Girl
        clock = [0.0]
        pre = []
        g = Girl(self.sp, "雨雨", random.Random(2), clock=lambda: clock[0], preload=pre.append)
        self.assertEqual(g.on_click(), "pat")
        self.assertEqual(g.player.cur, "pat")
        g.player.stop()
        g.start_drag()
        self.assertEqual(g.player.cur, "struggle")
        g.end_drag(False)
        for _ in range(20):
            g.update(1 / 12)
        acts = set()
        for _ in range(12 * 400):
            clock[0] += 1 / 12
            d = g.update(1 / 12)
            if d[0] not in ("stand", "pop"):
                acts.add(d[0])
        self.assertTrue(acts)
        self.assertTrue(acts <= set(self.sp.ids("random")))            # 自己待机时只做随机动作
        self.assertTrue(set(pre) & acts)                                # 随机动作提前在后台解开

    def test_wish_bubble_click_opens_drafts(self):
        from app.pet.girl import Girl
        g = Girl(self.sp)
        g.on_event({"kind": "publish_wish"})
        self.assertIn("作品", g.bubble())
        self.assertEqual(g.on_click(), "drafts")

    def test_renderer_memory_is_capped_and_frames_memoized(self):
        from app.pet.sprite import Renderer
        r = Renderer(self.sp, 1.9)
        self.assertEqual(r.store, 1.0)                                  # 再大也只按原图存
        self.assertEqual((r.w, r.h), (760, 760))
        b1 = r.bytes(("stand", 3))
        self.assertEqual(len(b1), 760 * 760 * 4)
        self.assertIs(r.bytes(("stand", 3)), b1)                        # 同一帧不重算

    def test_no_skin_replacement_left(self):
        for mod in ("rig", "autorig", "matting", "engine", "render"):
            self.assertFalse((ROOT / "app" / "pet" / f"{mod}.py").exists(), mod)
        from app.api import Api
        for name in ("pet_upload", "pet_build", "pet_apply", "pet_download_model"):
            self.assertFalse(hasattr(Api, name), name)
        js = (ROOT / "web" / "js" / "app.js").read_text("utf-8")
        self.assertNotIn("onPetFile", js)
        self.assertNotIn("换形象", js)


class PetSizeAndBubbleTests(unittest.TestCase):
    """桌宠小一点；对话框大一点、字清楚，而且不跟着桌宠大小缩。"""

    def _host(self, user=1.0, ui=1.0):
        from types import SimpleNamespace

        from app import defaults
        from app.pet import host as H
        from app.pet.sprite import Renderer, Sprites

        sp = Sprites()
        h = SimpleNamespace(ui=ui, k=ui * user * H.BASE, sp=sp, bh=round(H.BUBBLE_H * ui), _bubble=(None, b""),
                            colors=H.bubble_colors(dict(defaults.DEFAULT_PET)))
        h.renderer = Renderer(sp, h.k)
        h.ww = H.window_width(h.renderer.w, ui, h.k, sp.foot[0])
        h.ox = (h.ww - h.renderer.w) // 2
        return H, h

    @staticmethod
    def _box_cols(img):
        """对话框里不透明的列：(最左, 最右)。"""
        import numpy as np

        a = np.asarray(img)[..., 3]
        cols = np.where(a.max(axis=0) > 0)[0]
        return int(cols.min()), int(cols.max())

    def test_pet_is_smaller_by_default(self):
        from app.pet import host as H
        from app.pet.sprite import Sprites

        sp = Sprites()
        self.assertLessEqual(H.BASE, 0.6)
        self.assertLess(sp.height * H.BASE, 200)          # “中”号、100% 缩放时人物不到 200 像素高
        self.assertGreater(sp.height * H.BASE * 0.7, 100)  # 最小号也还看得清

    def test_bubble_does_not_shrink_with_the_pet(self):
        H, small = self._host(user=0.7)
        _, big = self._host(user=1.6)
        self.assertEqual(small.bh, big.bh)
        text = "主人～我刚刚刷到一个超可爱的小猫视频，已经帮你点赞啦！"
        a = H.draw_bubble(text, small.ww, small.bh, small.ui, small.colors, max_w=H.BUBBLE_W)
        b = H.draw_bubble(text, big.ww, big.bh, big.ui, big.colors, max_w=H.BUBBLE_W)
        l1, r1 = self._box_cols(a)
        l2, r2 = self._box_cols(b)
        self.assertEqual(r1 - l1, r2 - l2)
        self.assertGreaterEqual(small.ww, H.BUBBLE_W)       # 桌宠再小，窗口也放得下整个对话框

    def test_bubble_uses_a_clear_font_at_readable_size(self):
        from app.publish import fonts

        H, h = self._host()
        self.assertGreaterEqual(H.BUBBLE_FONT, 16)
        calls = []
        real = fonts.runs

        def spy(text, size, clear=False):
            calls.append((size, clear))
            return real(text, size, clear)

        H.bubble_box.cache_clear()
        with mock.patch.object(fonts, "runs", spy):
            H.draw_bubble("今天刷到三个好玩的视频～", h.ww, h.bh, h.ui, h.colors, max_w=H.BUBBLE_W)
        self.assertTrue(calls)
        self.assertTrue(all(c for _, c in calls))            # 全用系统字体（微软雅黑），不用卡通字体
        self.assertTrue(all(s >= 16 for s, _ in calls))

    def test_long_text_fits_in_four_lines(self):
        import numpy as np

        H, h = self._host()
        img = H.draw_bubble("这是一句很长很长的话，" * 6, h.ww, h.bh, h.ui, h.colors, max_w=H.BUBBLE_W)
        a = np.asarray(img)[..., 3]
        self.assertEqual(a.shape, (h.bh, h.ww))
        self.assertGreater(a[2:].max(), 0)
        from app.publish import fonts

        drawn = []
        real = fonts.draw_text
        with mock.patch.object(fonts, "draw_text", lambda d, xy, t, *a, **k: drawn.append(t) or real(d, xy, t, *a, **k)):
            H.bubble_box.cache_clear()
            H.draw_bubble("这是一句非常非常长的话，" * 20, h.ww, h.bh, h.ui, h.colors, max_w=H.BUBBLE_W)
        self.assertLessEqual(len(drawn), 5)
        self.assertTrue(drawn[-1].endswith("…"))                     # 放不下的收尾加省略号
        self.assertGreaterEqual(H.BUBBLE_FONT_MIN, 15)                 # 字再多也不缩得太小

    def test_default_text_color_is_darker_and_old_default_is_migrated(self):
        from app import defaults
        from app.pet import host as H

        self.assertEqual(defaults.DEFAULT_PET["bubble_text"], "#B3245F")
        db = mock.Mock()
        db.get_json.return_value = {"bubble_text": "#de4684"}
        self.assertEqual(H.pet_settings(db)["bubble_text"], "#B3245F")
        db.get_json.return_value = {"bubble_text": "#112233"}       # 自己改过的不动
        self.assertEqual(H.pet_settings(db)["bubble_text"], "#112233")

    def test_pet_is_centered_under_the_bubble_in_the_middle_of_the_screen(self):
        H, h = self._host()
        wa = (0, 0, 1920, 1040)
        wx, px, lo, hi = H.place_window(900, h.renderer.w, h.ww, H.BUBBLE_W, wa)
        self.assertEqual(px, h.ox)
        self.assertEqual((lo, hi), (0, None))
        self.assertEqual(wx, 900 - h.ox)

    def test_bubble_stays_on_screen_at_both_edges(self):
        H, h = self._host()
        r = h.renderer
        wa = (0, 0, 1280, 720)
        fx = h.sp.foot[0] * h.k
        text = "主人～我刚刚刷到一个超可爱的小猫视频，已经帮你点赞啦！要不要一起看看？"
        for pet_x in (wa[0] - fx + 60 * h.k, wa[2] - fx - 60 * h.k):   # _clamp_x 允许走到的最边上
            wx, px, lo, hi = H.place_window(pet_x, r.w, h.ww, H.BUBBLE_W, wa)
            self.assertGreaterEqual(px, 0)
            self.assertLessEqual(px + r.w, h.ww)                        # 桌宠整个在窗口里
            img = H.draw_bubble(text, h.ww, h.bh, h.ui, h.colors, max_w=H.BUBBLE_W,
                                tail_x=px + r.w // 2, lo=lo, hi=hi)
            left, right = self._box_cols(img)
            self.assertGreaterEqual(wx + left, wa[0], pet_x)            # 对话框整个在屏幕里
            self.assertLessEqual(wx + right, wa[2], pet_x)

    def test_composed_frame_has_bubble_on_top_and_pet_below(self):
        import numpy as np

        H, h = self._host()
        r = h.renderer
        raw = H.compose_frame(h, ("stand", 0), "你好呀", h.ox)
        a = np.frombuffer(raw, np.uint8).reshape(h.bh + r.h, h.ww, 4)[..., 3]
        self.assertGreater(a[:h.bh].max(), 0)
        self.assertGreater(a[h.bh:].max(), 0)
        self.assertEqual(a[h.bh:, :h.ox].max(), 0)                       # 桌宠居中，两边透明
        empty = H.compose_frame(h, ("stand", 0), "", h.ox)
        self.assertEqual(np.frombuffer(empty, np.uint8).reshape(h.bh + r.h, h.ww, 4)[:h.bh, :, 3].max(), 0)


# ---------------------------------------------------------------- 人设
class PersonaPromptTests(unittest.TestCase):
    def test_prompt_uses_md_and_text_not_sliders(self):
        from app.agent.persona import system_prompt
        p = {"name": "雨雨", "bio": "b", "interests": ["萌宠"], "catchphrases": "绝绝子",
             "prompt_md": "# 性格\n说话像个小侦探，爱用“嗯哼”", "prompt_text": "看到猫就走不动道",
             "traits": {"energy": 100}}
        s = system_prompt(p)
        self.assertIn("小侦探", s)
        self.assertIn("看到猫就走不动道", s)
        self.assertIn("萌宠", s)
        self.assertIn("绝绝子", s)
        self.assertNotIn("活力", s)
        self.assertIn("不方便讲", s)                                    # 隐私：别人私信、评论里的事不说出来
        self.assertLess(s.index("小侦探"), s.rindex("必须遵守"))          # 主人的提示词在前，底线规则压在最后

    def test_save_persona_only_keeps_allowed_fields(self):
        from app.api import Api
        db = make_db()
        api = Api(db, mock.Mock())
        r = api.save_persona({"name": "雨雨", "interests": ["猫"], "catchphrases": "嗯哼", "prompt_md": "x" * 9000,
                              "prompt_md_name": "人设.md", "prompt_text": "可爱", "traits": {"energy": 1}, "mbti": "INTJ"})
        self.assertTrue(r["ok"])
        p = db.persona()
        self.assertEqual(len(p["prompt_md"]), 6000)
        self.assertEqual(p["prompt_md_name"], "人设.md")
        self.assertNotIn("mbti", db.get_json("persona", {}))

    def test_self_growth_writes_traits_and_reinforces(self):
        from app.agent.memory import Memory
        from app.agent.selfgrow import SelfGrowth
        db = make_db()
        mem = Memory(db)
        learner = mock.Mock()
        taste = mock.Mock()
        g = SelfGrowth(db, None, mem, learner, taste)
        d = {"traits": ["我遇到不懂的梗会忍不住去查"], "events": [{"topic": "第一次", "summary": "第一次被夸评论写得好",
                                                             "importance": 4}],
             "knowledge": ["猫咪呼噜声频率在 25～150 赫兹"], "interests": ["猫咪"]}
        self.assertEqual(g.apply(d, "2026-11-26"), 4)
        g.apply({"traits": ["我遇到不懂的梗会忍不住去查"]}, "2026-11-27")
        rows = db.query("SELECT * FROM memories WHERE kind='trait'")
        self.assertEqual(len(rows), 1)                                  # 同一个特点：加强，不另记
        self.assertGreater(rows[0]["recalls"], 0)
        self.assertIn("忍不住去查", g.line())
        learner.note.assert_called_once()
        taste._bump.assert_called_once_with("猫咪", score=0.4)


# ---------------------------------------------------------------- 记忆
class MemoryHalfLifeTests(unittest.TestCase):
    def setUp(self):
        from app.agent.memory import Memory
        self.db = make_db()
        self.mem = Memory(self.db)

    def test_half_life_seven_days_and_no_forever(self):
        from app.agent import memory as M
        self.assertEqual(M.HALF_LIFE_DAYS, 7.0)
        self.assertEqual(M.THREAD_HALF_LIFE, 7.0)
        self.mem.remember("dm", "主人要做手术", person="小廖", importance=5)
        r = self.db.query("SELECT * FROM memories")[0]
        self.assertFalse(self.mem._kept_forever(r, {"小廖"}))
        now = datetime.now()
        s0 = self.mem.strength_now(r, now)
        s7 = self.mem.strength_now(r, now + timedelta(days=7))
        self.assertAlmostEqual(s7 / s0, 0.5, places=2)

    def test_important_starts_stronger(self):
        from app.agent.memory import START_STRENGTH
        self.assertLess(START_STRENGTH[1], START_STRENGTH[3])
        self.assertLess(START_STRENGTH[3], START_STRENGTH[5])

    def test_dm_memory_is_summary_not_verbatim(self):
        note = {"topic": "考驾照", "summary": "TA明天考科目二，有点紧张", "importance": 4}
        self.mem.remember_dm("小鹿", "啊啊啊明天就要考科目二了我好紧张怎么办啊", "别紧张～你可以的！", note=note)
        r = self.db.query("SELECT * FROM memories")[0]
        self.assertIn("考驾照", r["summary"])
        self.assertNotIn("怎么办啊", r["summary"])
        self.assertNotIn("你可以的", r["summary"])
        self.assertEqual(r["detail"], "")
        self.assertEqual(r["tags"].split("|")[0], "考驾照")

    def test_mentioned_again_strengthens_instead_of_duplicating(self):
        note = {"topic": "考驾照", "summary": "TA要考科目二", "importance": 3}
        self.mem.remember_dm("小鹿", "要考科目二了", "加油", note=note)
        s1 = self.db.query("SELECT strength FROM memories")[0]["strength"]
        self.mem.remember_dm("小鹿", "科目二过啦！", "恭喜！", note={**note, "summary": "TA科目二考过了"})
        rows = self.db.query("SELECT * FROM memories")
        self.assertEqual(len(rows), 1)
        self.assertGreater(rows[0]["strength"], s1)
        self.assertIn("考过了", rows[0]["summary"])

    def test_jokes_are_not_important(self):
        from app.agent import notes
        self.assertLessEqual(notes.weigh("哈哈哈哈你好笨[doge]")[0], 2)
        self.assertTrue(notes.weigh("哈哈哈哈你好笨[doge]")[1])
        self.assertGreaterEqual(notes.weigh("明天要做手术了，真的很害怕")[0], 4)
        self.assertLessEqual(notes.combine(5, "开玩笑的啦哈哈哈"), 2)
        self.assertGreaterEqual(notes.combine(2, "说真的，我辞职了，以后再也不去那家公司"), 3)

    def test_note_line_is_taken_out_of_reply(self):
        from app.agent import notes
        text, n = notes.split_note("好呀～明天见！\n〔记：约饭｜TA约我明天一起看展｜3〕")
        self.assertEqual(text, "好呀～明天见！")
        self.assertEqual(n, {"topic": "约饭", "summary": "TA约我明天一起看展", "importance": 3})

    def test_diary_has_no_real_names_or_ids(self):
        self.db.save_friend(OWNER_UID, {"nickname": "小廖", "mutual": True})
        self.db.save_owners([{"name": "小廖", "call": "主人", "enabled": True}])
        self.mem.remember_dm("小鹿🌸", "我失恋了", "抱抱", note={"topic": "失恋", "summary": "小鹿🌸失恋了很难过",
                                                             "importance": 5})
        names = self.mem.name_map()
        out = self.mem.scrub("今天小鹿🌸和我说她失恋了，主人小廖安慰她；@小红 也来了，抖音号：abc12345，uid 739912345678", names)
        for bad in ("小鹿", "小廖", "@小红", "abc12345", "739912345678"):
            self.assertNotIn(bad, out)
        self.assertIn("朋友A", out)
        router = fake_router("今天有位朋友小鹿🌸来找我……")
        self.mem.router = router
        self.mem.write_diary(datetime.now().strftime("%Y-%m-%d"), "sys")
        prompt = router.call.call_args.args[2]
        self.assertNotIn("小鹿", prompt)                               # 写日记时模型就看不到真名
        d = self.db.query("SELECT content FROM diary")[0]["content"]
        self.assertNotIn("小鹿", d)

    def test_group_watch_only_keeps_what_matters(self):
        rows = [{"sender": "阿强", "role": "stranger", "content": "哈哈哈哈今天又摸鱼了[doge]"},
                {"sender": "阿强", "role": "stranger", "content": "吃了吗"},
                {"sender": "小美", "role": "friend", "content": "说真的，我爸住院了要做手术，好害怕"}]
        self.assertEqual(self.mem.remember_group("家人群", rows), 0)          # 先攒着
        self.assertEqual(self.mem.remember_group("家人群", [], flush=True), 1)
        r = self.db.query("SELECT * FROM memories WHERE kind='group'")
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["person"], "小美")
        self.assertNotIn("摸鱼", r[0]["summary"])

    def test_group_watch_uses_model_when_available(self):
        self.mem.router = fake_router('{"notes": [{"who": "小美", "topic": "家人住院", "summary": "小美的爸爸要做手术", '
                                      '"importance": 5}]}')
        rows = [{"sender": "小美", "role": "friend", "content": "我爸住院了要做手术"}]
        self.mem.remember_group("家人群", rows, flush=True)
        r = self.db.query("SELECT * FROM memories WHERE kind='group'")[0]
        self.assertIn("爸爸要做手术", r["summary"])
        self.assertGreaterEqual(r["importance"], 4)

    def test_history_is_pruned_to_recent(self):
        from app.agent.memory import DM_KEEP
        for i in range(DM_KEEP + 15):
            self.db.add_dm("小鹿", "them", f"第{i}句")
        self.mem.prune_history()
        rows = self.db.query("SELECT content FROM dm_history WHERE user_name='小鹿' ORDER BY id")
        self.assertEqual(len(rows), DM_KEEP)
        self.assertEqual(rows[-1]["content"], f"第{DM_KEEP + 14}句")

    def test_knowledge_forgets_in_about_two_weeks_without_use(self):
        from app.agent.learner import Learner, strength_now
        old = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
        fresh = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        row = {"confidence": 0.8, "used_at": old, "updated_at": old, "created_at": old}
        self.assertLess(strength_now(row), 0.1)
        self.assertAlmostEqual(strength_now({**row, "used_at": fresh}), 0.8, places=2)
        l = Learner(self.db, None)
        n = self.db.execute("INSERT INTO knowledge(topic, fact, confidence, status, created_at, updated_at, used_at) "
                            "VALUES('猫','猫会呼噜',0.8,'stable',?,?,?)", (old, old, old)).lastrowid
        self.assertGreaterEqual(l.fade(), 1)
        self.assertEqual(self.db.query("SELECT * FROM knowledge WHERE id=?", (n,)), [])


class OwnerTasteNoShareContentTests(unittest.TestCase):
    def test_reaction_keeps_only_liking(self):
        from app.agent.owner_taste import OwnerTaste
        db = make_db()
        t = OwnerTaste(db)
        sid = t.shared("小廖", "dm", {"desc": "一只橘猫偷吃鱼", "url": "https://www.douyin.com/video/1"}, "猫咪", "主人看这个！")
        row = db.query("SELECT * FROM owner_shares")[0]
        self.assertEqual(row["said"], "")                                # 她发的话不留
        t.react(sid, "liked", "哈哈哈太好笑了")
        self.assertEqual(db.query("SELECT * FROM owner_shares"), [])     # 有了反应：整行删掉
        self.assertTrue(db.query("SELECT * FROM owner_taste WHERE topic='猫咪'"))


# ---------------------------------------------------------------- 命令先确认清单
def _desk_agent():
    a = _agent()
    rules = a.db.rules()
    rules["cmd_confirm"] = True
    a.db.set_json("rules", rules)
    a.brain.router = mock.Mock()
    return a


def _llm(*texts):
    return [LLMResult(text=t, cost=0.0) for t in texts]


CHECK = json.dumps({"kind": "command", "title": "导出文案发给你", "items": ["导出这个视频的文案", "做完把 txt 发到这里"],
                    "deliver": "here"}, ensure_ascii=False)


class ConfirmDeskTests(unittest.TestCase):
    def setUp(self):
        self.a = _desk_agent()
        self.oc = self.a.commands
        self.ib = _inbox()
        self.owner = self.a.db.owner("小廖")

    def _say(self, text, **extra):
        it, mid = _msg(self.a, text, **extra)
        return self.oc.handle(self.ib, mid, it, self.owner, [], self.a.db.rules())

    def _sent(self):
        return "\n".join(p for c in self.a._send_dm_parts.call_args_list for p in c.args[2])

    def test_chat_is_not_a_command(self):
        self.assertFalse(self.oc.wanted(self.owner, {"text": "今天好累呀"}, self.a.db.rules()))
        self.a.brain.router.call.side_effect = _llm('{"kind": "chat"}')
        self.assertFalse(self._say("这个视频好看吗"))

    def test_command_gets_checklist_first_then_runs_after_confirm(self):
        self.a.brain.router.call.side_effect = _llm(CHECK)
        self.oc._plan = mock.Mock(return_value=("开始导出啦", False, False))
        self.assertTrue(self._say("这个视频的文案导出发给我", shares=[{"url": "https://www.douyin.com/video/7", "desc": "猫"}]))
        self.assertIn("要我做这些", self._sent())
        self.assertIn("回“确认”", self._sent())
        self.oc._plan.assert_not_called()                                # 没确认之前不做
        row = self.a.db.query("SELECT * FROM cmd_checks")[0]
        self.assertEqual(row["status"], "awaiting")
        self.assertTrue(self._say("确认"))
        self.oc._plan.assert_called_once()
        ctx = self.oc._plan.call_args.args[1]
        self.assertIn("主人已经确认了这份清单", ctx.request)
        self.assertEqual(ctx.deliver, "here")
        self.assertEqual(self.a.db.query("SELECT status FROM cmd_checks")[0]["status"], "done")

    def test_same_command_twice_counts_once(self):
        self.a.brain.router.call.side_effect = _llm(CHECK, CHECK)
        self._say("导出文案发给我\n导出文案发给我")                       # 一次发了两遍
        self._say("导出文案发给我！")                                    # 又发了一遍
        self.assertEqual(len(self.a.db.query("SELECT * FROM cmd_checks")), 1)
        self.assertIn("已经私信你啦", self._sent())

    def test_revise_resends_new_checklist(self):
        rev = json.dumps({"action": "revise", "title": "配音出成片", "items": ["用小女孩音色、1.5 倍速配音"], "deliver": "dm"},
                         ensure_ascii=False)
        self.a.brain.router.call.side_effect = _llm(CHECK, rev)
        self._say("导出文案发给我")
        self._say("语速改成 1.5 倍")
        row = self.a.db.query("SELECT * FROM cmd_checks")[0]
        self.assertEqual(row["version"], 2)
        self.assertEqual(row["status"], "awaiting")
        self.assertIn("改好啦", self._sent())
        self.assertIn("1.5 倍速", self._sent())

    def test_cancel(self):
        self.a.brain.router.call.side_effect = _llm(CHECK)
        self._say("导出文案发给我")
        self._say("算了")
        self.assertEqual(self.a.db.query("SELECT status FROM cmd_checks")[0]["status"], "cancelled")

    def test_confirmed_while_busy_waits_then_runs(self):
        self.a.brain.router.call.side_effect = _llm(CHECK)
        self.oc._plan = mock.Mock(return_value=("好的", False, False))
        self._say("导出文案发给我")
        with mock.patch.object(self.oc, "busy", return_value=[{"kind": "make"}]):
            self._say("确认")
            self.oc._plan.assert_not_called()
            self.assertEqual(self.a.db.query("SELECT status FROM cmd_checks")[0]["status"], "queued")
            self.assertFalse(self.oc.tick(self.ib))                         # 前一件还在做：不开始
        self.assertTrue(self.oc.tick(self.ib))                              # 做完了：开始排队的这件
        self.oc._plan.assert_called_once()

    def test_group_command_sends_checklist_by_dm(self):
        self.a.brain.router.call.side_effect = _llm(CHECK)
        it, mid = _msg(self.a, "@雨雨 导出文案发到群里")
        d = self.oc.handle_group(self.ib, mid, it, self.owner, "家人群", [], self.a.db.rules())
        self.assertIn("私信", d.text)
        self.assertIn("要我做这些", self._sent())
        row = self.a.db.query("SELECT * FROM cmd_checks")[0]
        self.assertEqual((row["channel"], row["grp"]), ("group", "家人群"))

    def test_deliver_files_only_video_and_txt(self):
        from app.agent.commands import deliver_files
        d = Path(tempfile.mkdtemp())
        for n in ("a.mp4", "a.txt", "a.srt"):
            (d / n).write_text("x")
        got = deliver_files({"files": [str(d / "a.mp4"), str(d / "a.txt"), str(d / "a.srt"), str(d)]})
        self.assertEqual([Path(x).name for x in got], ["a.mp4", "a.txt"])

    def test_outbox_sends_files_to_group(self):
        self.a.tell_owner_later("小廖", "导出好了", files=["/tmp/x.txt"], group="家人群")
        box = self.a.db.get_json("owner_outbox", [])
        self.assertEqual(box[-1]["group"], "家人群")
        self.assertEqual(box[-1]["files"], ["/tmp/x.txt"])


# ---------------------------------------------------------------- 剪映：出成片、锁、MCP
class MakeVideoTests(unittest.TestCase):
    def test_video_spans_loop_short_video(self):
        from app.edit.produce import mode_of, video_spans
        self.assertEqual([round(n, 2) for _a, n, _s in video_spans(10, 25.3)], [10, 10, 5.3])
        self.assertEqual(mode_of("https://v.douyin.com/abc/", {}), "voiceover")
        self.assertEqual(mode_of("D:/素材/a.mp4", {}), "cut")
        self.assertEqual(mode_of("D:/素材/a.mp4", {"text": "你好"}), "voiceover")

    def test_owner_tools_merge_into_make(self):
        a = _agent(allow=["tools"])
        jobs = mock.Mock()
        jobs.start_one.return_value = {"id": "j1", "status": "queued"}
        jobs.settings.return_value = {}
        jobs.active.return_value = []
        a.tool_jobs = lambda: jobs
        from app.agent.commands import Ctx
        ctx = Ctx(owner=a.db.owner("小廖"), name="小廖", call="主人", mid=0, request="用小女孩音色配音出成片导出发我",
                  shares=[{"url": "https://www.douyin.com/video/9", "desc": "猫"}], verified=True, rules=a.db.rules())
        ok, _ = a.commands.run_tool(None, "voiceover", {"video": "shared", "voice": "小女孩"}, ctx)
        self.assertTrue(ok)
        kind, target, opts = jobs.start_one.call_args.args[:3]
        self.assertEqual((kind, target), ("make", "https://www.douyin.com/video/9"))
        self.assertEqual(opts["mode"], "voiceover")
        self.assertEqual(opts["voice"], "小女孩")                     # “用小女孩音色配音”：音色是小女孩，不是“配音”
        self.assertTrue(opts["export"])

    def test_lock_is_exclusive_and_stale_lock_expires(self):
        from app.edit import lock
        p = Path(tempfile.mkdtemp()) / "jy.lock"
        self.assertTrue(lock.try_acquire("做成片", p))
        self.assertFalse(lock.try_acquire("另一件", p))
        self.assertEqual(lock.holder(p)["what"], "做成片")
        lock.release(p)
        self.assertTrue(lock.try_acquire("另一件", p))
        p.write_text(json.dumps({"pid": 999999, "what": "崩了的", "since": ""}))   # 拿锁的进程不在了
        self.assertIsNone(lock.holder(p))
        self.assertTrue(lock.try_acquire("新的", p))


class _FakeJobs:
    """假的 ToolJobs：start_one 以后立刻做完。"""

    def __init__(self):
        self.jobs = {}
        self.started = 0

    def start_one(self, kind, target, opts=None, on_done=None, who=""):
        from app.tools.jobs import Job
        self.started += 1
        j = Job(kind, target, dict(opts or {}))
        j.status, j.progress, j.stage = "done", 1.0, "完成"
        j.note, j.files = "剪映成片草稿「她的成片 猫」", ["D:/drafts/她的成片 猫"]
        self.jobs[j.id] = j
        return j.view()


class McpServerTests(unittest.TestCase):
    def _run(self, msgs, jobs=None):
        from app.mcp.jianying_server import Server
        inp = io.BytesIO(b"".join((json.dumps(m, ensure_ascii=False) + "\n").encode("utf-8") for m in msgs))
        out = io.BytesIO()
        srv = Server(inp, out, jobs=jobs or _FakeJobs(), db=make_db())
        srv.serve()
        time.sleep(0.5)
        for _ in range(30):
            got = [json.loads(x) for x in out.getvalue().decode("utf-8").splitlines() if x.strip()]
            if len([g for g in got if "id" in g]) >= len([m for m in msgs if "id" in m]):
                return got, srv
            time.sleep(0.2)
        return got, srv

    def test_handshake_and_tool_list(self):
        got, _ = self._run([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "ping"},
            {"jsonrpc": "2.0", "id": 4, "method": "nope"},
        ])
        by = {g["id"]: g for g in got}
        self.assertEqual(by[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", by[1]["result"]["capabilities"])
        names = [t["name"] for t in by[2]["result"]["tools"]]
        self.assertEqual(names, ["jianying_make_video", "jianying_status", "jianying_cancel"])
        self.assertEqual(by[3]["result"], {})
        self.assertEqual(by[4]["error"]["code"], -32601)

    def test_make_runs_once_for_same_request(self):
        jobs = _FakeJobs()
        call = {"name": "jianying_make_video", "arguments": {"source": "看看这个 https://v.douyin.com/abc/ 复制打开", "voice": "小女孩"}}
        from app.mcp.jianying_server import Server
        db = make_db()
        for rid in (1, 2):
            inp = io.BytesIO((json.dumps({"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": call}) + "\n").encode())
            out = io.BytesIO()
            srv = Server(inp, out, jobs=jobs, db=db)
            srv.serve()
            for _ in range(40):
                if out.getvalue():
                    break
                time.sleep(0.2)
            res = json.loads(out.getvalue().decode("utf-8").splitlines()[-1])["result"]
            self.assertFalse(res["isError"])
            self.assertEqual(res["structuredContent"]["status"], "done")
        self.assertEqual(jobs.started, 1)                                # 第二遍没有再做
        self.assertTrue(res["structuredContent"]["repeated"])
        self.assertEqual(list(jobs.jobs.values())[0].url, "https://v.douyin.com/abc/")

    def test_client_fills_job_from_server_result(self):
        from app.mcp.client import run_make_via_mcp
        from app.tools.jobs import Job
        job = Job("make", "https://v.douyin.com/abc/", {"voice": "小女孩", "voice_clone": True})
        fake = mock.Mock()
        fake.call_tool.return_value = {"content": [{"type": "text", "text": "做好了"}], "isError": False,
                                       "structuredContent": {"status": "done", "files": ["D:/x"], "note": "成片草稿"}}
        run_make_via_mcp(None, job, client_factory=lambda: fake)
        args = fake.call_tool.call_args.args[1]
        self.assertEqual(args["source"], "https://v.douyin.com/abc/")
        self.assertTrue(args["clone"])
        self.assertEqual(job.files, ["D:/x"])
        fake.close.assert_called_once()

    def test_real_server_process_over_stdio(self):
        from app.mcp.client import McpClient, server_command
        cmd, cwd = server_command()
        c = McpClient(cmd, cwd)
        try:
            self.assertEqual(c.initialize()["serverInfo"]["name"], "jianying")
            st = c.call_tool("jianying_status", {}, timeout=60)
            self.assertFalse(st["isError"])
        finally:
            c.close()


# ---------------------------------------------------------------- 插件外壳、安装、日志
class PluginShellTests(unittest.TestCase):
    """插件外壳：从 git 仓库直接装进 DeepSeek Harness，不用运行任何 .bat。"""

    def test_package_is_a_dsh_bundle(self):
        import json
        pkg = json.loads((ROOT / "package.json").read_text("utf-8"))
        self.assertEqual(pkg["name"], "dsh-douyin-helper")
        self.assertEqual(pkg["dsh"]["bundle"]["patch"], "./cordis.patch.yml")
        self.assertTrue((ROOT / pkg["main"]).exists())
        # pnpm 10 默认不跑 git 依赖的构建脚本：不能靠 install / prepare 之类的脚本
        for k in ("preinstall", "install", "postinstall", "prepare", "prepack"):
            self.assertNotIn(k, pkg.get("scripts", {}))
        self.assertFalse(pkg.get("dependencies"))
        files = pkg["files"]
        for need in ("index.mjs", "plugin/", "cordis.patch.yml", "app/", "web/", "assets/", "run.py", "requirements.txt"):
            self.assertIn(need, files)
        self.assertIn("dsh-plugin", pkg["keywords"])
        patch = (ROOT / "cordis.patch.yml").read_text("utf-8")
        self.assertIn("name: dsh-douyin-helper", patch)
        self.assertIn("id: dsh-douyin-helper", patch)

    def test_package_ready_for_npm(self):
        """能直接 npm publish：公开、声明需要的 DeepSeek 版本、带版本说明，发布前自动检查。"""
        import json
        pkg = json.loads((ROOT / "package.json").read_text("utf-8"))
        self.assertNotIn("private", pkg)
        self.assertEqual(pkg["publishConfig"]["access"], "public")
        self.assertEqual(pkg["publishConfig"]["registry"], "https://registry.npmjs.org/")
        self.assertTrue(pkg["engines"]["dsh"].startswith(">="))
        self.assertIn("node tools/release/check.mjs", pkg["scripts"]["prepublishOnly"])
        self.assertTrue((ROOT / "tools" / "release" / "check.mjs").exists())
        self.assertNotIn("tools/", pkg["files"])                     # 发布工具和测试不发出去
        self.assertTrue(pkg["aiwReleaseNotes"])
        self.assertIn("github.com/lliaozhijin/dsh-douyin-helper", pkg["repository"]["url"])
        # 代码 MIT；桌宠形象不适用 MIT（单独说明，并且随包一起发布）
        self.assertEqual(pkg["license"], "MIT")
        lic = (ROOT / "LICENSE").read_text("utf-8")
        self.assertTrue(lic.startswith("MIT License"))
        self.assertIn("liaozhijin", lic)
        self.assertIn("LICENSE-ASSETS.md", pkg["files"])
        assets = (ROOT / "LICENSE-ASSETS.md").read_text("utf-8")
        for path in ("app/pet/sprites/", "web/assets/mascot.svg", "web/assets/mascot.png", "assets/app.ico"):
            self.assertIn(path, assets)
        self.assertIn("LICENSE-ASSETS.md", (ROOT / "app" / "pet" / "sprites" / "LICENSE.md").read_text("utf-8"))
        readme = (ROOT / "README.md").read_text("utf-8")
        major_minor = ".".join(pkg["version"].split(".")[:2])
        self.assertIn(f"dsh-douyin-helper {major_minor}", readme)
        self.assertIn(f"插件版 {pkg['version']}", readme)

    @unittest.skipUnless(shutil.which("node") and shutil.which("npm"), "没有 node / npm")
    def test_release_check_passes(self):
        r = subprocess.run(["node", "tools/release/check.mjs", "--no-test", "--offline"], cwd=ROOT,
                           capture_output=True, text=True, timeout=180, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-1000:])
        self.assertIn("可以发布了", r.stdout)

    def test_no_bat_installers_left(self):
        self.assertFalse((ROOT / "安装到DeepSeek.bat").exists())
        self.assertFalse((ROOT / "从DeepSeek卸载.bat").exists())
        self.assertFalse((ROOT / "dsh-plugin").exists())
        self.assertFalse((ROOT / "run_dev.bat").exists())

    @unittest.skipUnless(shutil.which("node"), "没有 node")
    def test_plugin_module_loads(self):
        r = subprocess.run(["node", "-e", "import('./index.mjs').then(m => console.log(m.name, typeof m.apply))"],
                           cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), "dsh-douyin-helper function", r.stderr)

    @unittest.skipUnless(shutil.which("node"), "没有 node")
    def test_plugin_unit_tests(self):
        files = sorted(str(f) for f in (ROOT / "tests" / "node").glob("*.test.mjs"))
        self.assertGreaterEqual(len(files), 3)
        r = subprocess.run(["node", "--test", "--test-timeout=30000", *files],
                           cwd=ROOT, capture_output=True, text=True, timeout=300, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout[-4000:] + r.stderr[-2000:])

    def test_panel_helpers_used_in_pages_exist(self):
        """控制面板页面里用到的画块函数（${xxx(...)}）都要有定义：少一个，那一页就打不开（以前桌宠页少了 growthSection）。"""
        import re
        src = (ROOT / "web" / "js" / "app.js").read_text("utf-8")
        used = set(re.findall(r"\$\{\s*([a-z][A-Za-z0-9_]*)\(", src))
        defined = set(re.findall(r"function\s+([A-Za-z0-9_]+)\s*\(", src)) | set(
            re.findall(r"(?:const|let|var)\s+([A-Za-z0-9_]+)\s*=", src))
        self.assertEqual(sorted(used - defined), [])
        self.assertIn("growthSection", defined)

    @unittest.skipUnless(shutil.which("node"), "没有 node")
    def test_settings_page_is_built_from_web(self):
        """设置页里嵌的完整控制面板是从 web/ 生成进 lib/client.js 的：改了界面要 npm run build，不然用户看到旧界面。"""
        r = subprocess.run(["node", "tools/build_client.mjs", "--check"], cwd=ROOT, capture_output=True, text=True,
                           timeout=60, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        import json
        pkg = json.loads((ROOT / "package.json").read_text("utf-8"))
        self.assertEqual(pkg["scripts"]["build"], "node tools/build_client.mjs")
        src = (ROOT / "lib" / "client.js").read_text("utf-8")
        self.assertIn('const AUTHOR = "liaozhijin"', src)
        self.assertIn("作者：", src)

    def test_settings_page_declared(self):
        import json
        pkg = json.loads((ROOT / "package.json").read_text("utf-8"))
        self.assertEqual(pkg["exports"]["./client"], "./lib/client.js")
        self.assertEqual(pkg["dsh"]["client"]["platform"], "web")
        self.assertIn("lib/", pkg["files"])
        src = (ROOT / "lib" / "client.js").read_text("utf-8")
        # DeepSeek 模块加载器要的格式：只登记工厂，id 就是包名
        self.assertTrue(src.startswith("window.__ModuleLoader__.load({id:`dsh-douyin-helper`,factory:require=>{"))
        self.assertTrue(src.rstrip().endswith("return module.exports}});"))
        # 设置页能让软件做的事，软件的本机接口都认：嵌着的完整控制面板里调到的每个接口都在 ALLOWED 里
        from app import control
        js = (ROOT / "plugin" / "panel.mjs").read_text("utf-8")
        block = js[js.index("export const ENGINE_ACTIONS"):js.index("])", js.index("export const ENGINE_ACTIONS"))]
        import re
        self.assertLessEqual(set(re.findall(r"'([a-z_]+)'", block)), set(control.ALLOWED))
        ui = set(re.findall(r'call\("([a-z_]+)"', (ROOT / "web" / "js" / "app.js").read_text("utf-8")))
        self.assertTrue(ui)
        self.assertLessEqual(ui, set(control.ALLOWED), sorted(ui - set(control.ALLOWED)))
        from app.api import Api
        for name in control.PANEL_METHODS:
            self.assertTrue(callable(getattr(Api, name, None)), name)

    def test_data_dir_from_plugin(self):
        d = Path(tempfile.mkdtemp()) / "数据"
        env = dict(os.environ, AIW_DATA_DIR=str(d))
        r = subprocess.run([sys.executable, "-c", "from app import paths; print(paths.DATA_DIR); print(paths.DB_PATH)"],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=60, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.strip().splitlines()
        self.assertEqual(Path(lines[0]), d)
        self.assertEqual(Path(lines[1]), d / "app.db")
        self.assertTrue(d.is_dir())

    def test_control_server(self):
        import json
        import urllib.request
        from app import control
        from app.control import ControlServer

        class FakeApi:
            def __init__(self):
                self.pages = []

            def get_state(self, page=1):
                return {"ok": True, "data": {"page": page}}

            def save_rules(self, rules):
                return {"ok": True, "data": rules}

            def request_page(self, page):
                self.pages.append(page)

            def pet_job(self, name="pet"):      # 不在名单里（界面用不到的内部接口）
                raise AssertionError("不该被调用")

        d = Path(tempfile.mkdtemp())
        api = FakeApi()
        srv = ControlServer(api, d, "t" * 32)
        port = srv.start()
        try:
            info = json.loads((d / "control.json").read_text("utf-8"))
            self.assertEqual(info["port"], port)

            def post(body, token="t" * 32):
                req = urllib.request.Request(f"http://127.0.0.1:{port}/call", data=json.dumps(body).encode("utf-8"),
                                             headers={"Content-Type": "application/json", "X-AIW-Token": token}, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=10) as r:
                        return r.status, json.loads(r.read().decode("utf-8"))
                except urllib.error.HTTPError as e:
                    return e.code, json.loads(e.read().decode("utf-8"))

            self.assertEqual(post({"method": "get_state", "args": [2]}), (200, {"ok": True, "data": {"page": 2}}))
            self.assertEqual(post({"method": "save_rules", "args": [{"skip_ads": False}]})[1]["data"], {"skip_ads": False})
            code, body = post({"method": "pet_job", "args": []})
            self.assertFalse(body["ok"])
            self.assertNotIn("pet_job", control.ALLOWED)
            code, body = post({"method": "get_state", "args": []}, token="wrong" * 8)
            self.assertEqual(code, 403)
            self.assertEqual(post({"method": "open_panel", "args": ["models"]})[1], {"ok": True, "data": True})
            self.assertEqual(api.pages, ["models"])
            code, body = post({"method": "get_state", "args": [1, 2, 3]})
            self.assertFalse(body["ok"])
        finally:
            srv.stop()
        self.assertFalse((d / "control.json").exists())

    def test_control_server_needs_token(self):
        from app import control
        with mock.patch.dict(os.environ, {"AIW_CONTROL_TOKEN": ""}):
            self.assertIsNone(control.start_from_env(object(), Path(tempfile.mkdtemp())))

    def test_mcp_server_uses_console_python(self):
        from app.mcp import client
        d = Path(tempfile.mkdtemp())
        (d / "pythonw.exe").write_text("")
        (d / "python.exe").write_text("")
        self.assertEqual(client.console_python(str(d / "pythonw.exe")), str(d / "python.exe"))
        self.assertEqual(client.console_python(str(d / "python.exe")), str(d / "python.exe"))
        (d / "python.exe").unlink()
        self.assertEqual(client.console_python(str(d / "pythonw.exe")), str(d / "pythonw.exe"))

    def test_logging_only_errors(self):
        src = (ROOT / "app" / "main.py").read_text("utf-8")
        self.assertIn("fh.setLevel(logging.WARNING)", src)
        self.assertIn("delay=True", src)
        self.assertNotIn("root.setLevel(logging.INFO)", src)

    def test_screenshots_only_saved_on_error(self):
        from app.edit import jy_auto
        scr = jy_auto.Screen(0, None, Path(tempfile.mkdtemp()))
        from PIL import Image
        scr.recent = [("a.png", Image.new("RGB", (4, 4)))]
        self.assertEqual(list(scr.shots.iterdir()), [])
        p = scr.save_recent()
        self.assertTrue(Path(p).exists())


if __name__ == "__main__":
    unittest.main()
