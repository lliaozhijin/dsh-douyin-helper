"""v13（2026-12-02）：桌宠走路、放在桌面任意位置、跟着窗口走、单击报余额；
插件版用 DeepSeek Harness 自己的 API Key；剪映不再傻等 2 小时；发作品、通知、评论区更稳。"""
from __future__ import annotations

import io
import json
import os
import random
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("AIW_NO_DESKTOP", "1")

from tests.test_features_v2 import make_db  # noqa: E402


# ---------------------------------------------------------------- 走路精灵图
class WalkSpriteTests(unittest.TestCase):
    def setUp(self):
        from app.pet.sprite import Sprites
        self.sp = Sprites()

    def test_walk_plan_has_two_loops_a_turn_and_per_frame_steps(self):
        p = self.sp.plan("walk")
        n = self.sp.count("walk")
        self.assertEqual(self.sp.actions["walk"]["role"], "walk")
        self.assertEqual(len(p["dx"]), n)
        l0, l1 = p["left"]
        t0, t1 = p["turn"]
        r0, r1 = p["right"]
        self.assertEqual((l0, l1 + 1, t1 + 1, r1), (0, t0, r0, n - 1))   # 三段首尾相接
        self.assertTrue(t0 <= p["core"][0] < p["core"][1] <= t1)
        self.assertTrue(all(d < 0 for d in p["dx"][l0:l1 + 1]))          # 往左走那圈一直往左挪
        self.assertTrue(all(d > 0 for d in p["dx"][r0:r1 + 1]))
        self.assertAlmostEqual(abs(p["dx"][l0]) * self.sp.fps, p["speed"], delta=p["speed"] * 0.2)
        self.assertTrue(20 < p["speed"] < 90)                            # 画布像素 / 秒，慢慢走

    def test_walk_frames_stay_in_place_feet_on_the_ground_and_no_watermark(self):
        import numpy as np
        fy = self.sp.foot[1]
        for i in (0, 9, 30, 70):
            a = np.asarray(self.sp.frame("walk", i).getchannel("A"))
            rows = np.where(a.max(1) > 128)[0]
            self.assertLessEqual(abs(int(rows[-1]) - fy), 12, i)          # 脚踩在和站立一样高的地方
            cols = np.where(a.max(0) > 128)[0]
            mid = (cols[0] + cols[-1]) / 2
            self.assertLess(abs(mid - self.sp.foot[0]), 90, i)            # 原地走：人一直在画布中间附近
            self.assertEqual(int(a[380:, 330:].max()), 0, i)              # 右下角没有水印的残影

    def test_walk_is_packed_with_the_others(self):
        from app.pet import unpack as U
        info = U.read_info(self.sp.folder)
        self.assertIn("walk", info["actions"])
        self.assertTrue((U.pack_dir(self.sp.folder) / "walk.mp4").exists())
        self.assertEqual(info["actions"]["walk"]["frames"], self.sp.count("walk"))


class WalkPlayerTests(unittest.TestCase):
    def setUp(self):
        from app.pet.sprite import Player, Sprites
        self.sp = Sprites()
        self.pl = Player(self.sp)

    def _run(self, secs, dt=1 / 60):
        out = []
        for _ in range(int(secs / dt)):
            out.append((self.pl.step(dt), self.pl.velocity()))
        return out

    def test_walk_left_then_turn_right_moves_the_right_way(self):
        pl = self.pl
        pl.walk(-1)
        self.assertEqual(pl.walking, -1)
        frames = self._run(3.0)
        self.assertEqual(frames[0][1], 0.0)                              # 先压一下转场：不挪
        self.assertLess(sum(v for _, v in frames), 0)                    # 往左挪
        self.assertTrue(all(d[0] in ("walk", "pop") for d, _ in frames))
        pl.walk(1)                                                       # 掉头：先走完这一圈，再转身，再往右
        frames = self._run(8.0)
        vs = [v for _, v in frames]
        self.assertGreater(vs[-1], 0)
        self.assertEqual(pl.walking, 1)
        self.assertTrue(any(d == ("walk", self.sp.plan("walk")["turn"][0]) for d, _ in frames))
        pl.walk(-1)                                                      # 往左掉头：倒放原地转身，那段不挪
        frames = self._run(8.0)
        core = range(self.sp.plan("walk")["core"][0], self.sp.plan("walk")["core"][1] + 1)
        self.assertTrue(any(d[0] == "walk" and d[1] in core and v == 0 for d, v in frames))
        self.assertLess(frames[-1][1], 0)

    def test_release_stops_walking_and_pops_back_to_stand(self):
        pl = self.pl
        pl.walk(1)
        self._run(1.0)
        pl.release()
        self.assertEqual(pl.walking, 0)
        frames = self._run(1.0)
        self.assertEqual(frames[-1][0][0], "stand")
        self.assertTrue(all(v == 0 for _, v in frames))

    def test_click_and_drag_interrupt_walking(self):
        pl = self.pl
        pl.walk(1)
        self._run(0.5)
        pl.play("pat")
        self.assertEqual((pl.cur, pl.walking), ("pat", 0))
        pl.walk(-1)
        pl.hold("struggle")
        self.assertEqual((pl.cur, pl.walking), ("struggle", 0))

    def test_walk_transitions_have_no_sparkles(self):
        import numpy as np
        from app.pet.sprite import Renderer
        r = Renderer(self.sp, 0.5)
        for aid in ("walk", "cat"):
            r._build(aid, r._gen)
        a = np.frombuffer(r.bytes(("pop", ("stand", 0), ("walk", 0), 12)), np.uint8)
        b = np.frombuffer(r.bytes(("pop", ("stand", 0), ("cat", 0), 12)), np.uint8)
        # 星星是粉色 / 金色的小块，长在身体外面：走路的转场里画布四角附近什么都没有
        h = w = r.h
        a, b = a.reshape(h, w, 4), b.reshape(h, w, 4)
        self.assertEqual(int(a[:40, :40, 3].max()) + int(a[:40, -40:, 3].max()), 0)
        self.assertTrue(r.ready("walk"))


class GirlWalkTests(unittest.TestCase):
    def setUp(self):
        from app.pet.sprite import Sprites
        self.sp = Sprites()

    def _girl(self, seed=3):
        from app.pet.girl import Girl
        self.clock = [0.0]
        return Girl(self.sp, "雨雨", random.Random(seed), clock=lambda: self.clock[0])

    def test_idles_by_walking_or_doing_actions_and_stays_on_the_floor(self):
        g = self._girl()
        x = 500.0
        walked, acts = 0, set()
        for _ in range(60 * 240):
            self.clock[0] += 1 / 60
            g.set_floor(200, 900, x, 0.55)
            d = g.update(1 / 60)
            if g.walk_to is not None and g.player.walking:
                x += g.player.velocity() * 0.55 / 60
                d0 = g.player.walking
                if (d0 < 0 and x <= g.walk_to) or (d0 > 0 and x >= g.walk_to):
                    g.arrived()
                    walked += 1
            elif d[0] not in ("stand", "pop", "walk"):
                acts.add(d[0])
            self.assertTrue(200 <= x <= 900, x)
        self.assertGreater(walked, 2)
        self.assertTrue(acts)

    def test_no_walking_without_room_or_when_turned_off(self):
        g = self._girl()
        g.set_floor(500, 520, 510, 0.55)
        self.assertFalse(g.start_walk())
        g.set_floor(0, 2000, 900, 0.55)
        g.walk_enabled = False
        self.assertFalse(g.start_walk())
        g.walk_enabled = True
        self.assertTrue(g.start_walk(1200))
        self.assertEqual(g.player.walking, 1)
        g.on_click()
        g.update(1 / 60)
        self.assertIsNone(g.walk_to)                                     # 被点了就不走了

    def test_hop_flails_then_lands(self):
        g = self._girl()
        g.start_hop()
        self.assertTrue(g.falling)
        self.assertEqual(g.player.cur, "struggle")
        g.land()
        self.assertFalse(g.falling)


# ---------------------------------------------------------------- 跟着窗口走
def _fg(cls="Chrome_WidgetWin_1", rect=(300, 300, 1300, 900), mx=False, mn=False, hwnd=111, vis=True):
    return {"hwnd": hwnd, "cls": cls, "rect": rect, "monitor": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1040),
            "max": mx, "min": mn, "visible": vis, "cloaked": False}


class DeskDecideTests(unittest.TestCase):
    def test_where_she_goes(self):
        from app.pet.desk import decide
        self.assertEqual(decide(_fg(), 200, 150)["kind"], "win")
        self.assertEqual(decide(_fg(), 200, 150)["rect"], (300, 300, 1300, 900))
        self.assertEqual(decide(_fg(mx=True), 200, 150), {"kind": "home"})        # 最大化：回家
        self.assertEqual(decide(_fg(mn=True), 200, 150), {"kind": "home"})
        self.assertEqual(decide(_fg(rect=(0, 0, 1920, 1080)), 200, 150), {"kind": "home"})   # 全屏
        self.assertEqual(decide(_fg(rect=(300, 60, 1300, 900)), 200, 150), {"kind": "home"})  # 贴着屏幕顶
        self.assertEqual(decide(_fg(rect=(300, 300, 400, 900)), 200, 150), {"kind": "home"})  # 太窄
        self.assertEqual(decide(_fg(cls="Progman"), 200, 150), {"kind": "home"})  # 点了桌面
        for cls in ("Shell_TrayWnd", "#32768", "XamlExplorerHostIslandWindow", "aiWannaTikTokPet1234"):
            self.assertIsNone(decide(_fg(cls=cls), 200, 150), cls)                # 任务栏、菜单、她自己：不动
        self.assertIsNone(decide(_fg(hwnd=5), 200, 150, own={5}))
        self.assertIsNone(decide(None, 200, 150))


class FakeWin:
    hwnd = 999

    def __init__(self):
        self.cur = (1000, 500)
        self.frames = []

    def cursor(self):
        return self.cur

    def dpi(self):
        return 96

    @staticmethod
    def work_area(x, y):
        return (0, 0, 1920, 1040)

    def push_raw(self, data, w, h, x, y, key=None):
        self.frames.append((x, y))

    def show(self, on):
        pass

    def capture(self, on):
        pass


class PetHostFollowTests(unittest.TestCase):
    def _host(self, settings=None):
        from app.pet.girl import Girl
        from app.pet.host import PetHost, pet_settings
        from app.pet.sprite import Sprites
        db = make_db()
        if settings:
            db.set_json("pet", settings)
        h = PetHost(db, mock.Mock(status=mock.Mock(return_value={})))
        h.settings = pet_settings(db)
        h.sp = Sprites()
        self._clock = [1000.0]
        h.girl = Girl(h.sp, "雨雨", random.Random(1), clock=lambda: self._clock[0], ready=lambda a: h.renderer.ready(a),
                      preload=lambda a: h.renderer.preload(a))
        h.girl.walk_enabled = False
        h.colors = ("#FFFFFF", "#000000", "#000000")
        h.win = FakeWin()
        h._init_state()
        h._visible = True
        h.last = self._clock[0]
        for aid in ("walk", "struggle", "pat"):
            h.renderer._build(aid, h.renderer._gen)
        self.fg = _fg()
        patcher = mock.patch("app.pet.desk.foreground", side_effect=lambda: self.fg)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher2 = mock.patch("app.pet.desk.window_rect", side_effect=lambda hwnd: self.fg["rect"]
                              if hwnd == self.fg["hwnd"] and not self.fg["max"] else None)
        patcher2.start()
        self.addCleanup(patcher2.stop)
        return h

    def _run(self, h, secs):
        fake = self._clock                                              # 一直往前走的假时钟（几次 _run 接着走）
        with mock.patch("app.pet.host.time.perf_counter", side_effect=lambda: fake[0]):
            for _ in range(int(secs * 60)):
                fake[0] += 1 / 60
                h._tick()

    def test_starts_home_on_the_taskbar_then_hops_onto_the_active_window(self):
        h = self._host()
        fx, fy = h._foot()
        self.assertAlmostEqual(fy, 1040 + 2 * h.k, delta=1)              # 默认站在任务栏上
        self._run(h, 3)
        self.assertEqual(h.surface["kind"], "win")
        fx, fy = h._foot()
        self.assertAlmostEqual(fy, 300 + 2 * h.k, delta=1)               # 站在窗口顶上
        self.assertTrue(300 < fx < 1300)
        # 窗口被拖着走：跟着挪，相对位置不变
        self.fg = _fg(rect=(400, 350, 1400, 950))
        self._run(h, 0.5)
        fx2, fy2 = h._foot()
        self.assertAlmostEqual(fy2, 350 + 2 * h.k, delta=1)
        self.assertAlmostEqual(fx2 - fx, 100, delta=2)
        # 最大化：回家
        self.fg = _fg(rect=(400, 350, 1400, 950), mx=True)
        self._run(h, 3)
        self.assertEqual(h.surface["kind"], "home")
        self.assertAlmostEqual(h._foot()[1], 1040 + 2 * h.k, delta=1)

    def test_switching_quickly_waits_until_it_settles(self):
        h = self._host()
        self._run(h, 0.3)
        self.assertEqual(h.surface["kind"], "home")                      # 还没稳定：先不跳

    def test_follow_can_be_turned_off(self):
        h = self._host({"follow": False})
        self._run(h, 3)
        self.assertEqual(h.surface["kind"], "home")

    def test_gently_placed_stays_put_until_you_switch_windows(self):
        h = self._host()
        self.fg = _fg(mx=True)                                           # 你在用一个最大化的窗口
        self._run(h, 1)
        h.dragging, h.pressed, h.drag_vx = True, True, 0.0
        h.girl.start_drag()
        h._set_foot(700, 400)                                            # 拖到桌面中间轻轻放下
        h._end_drag()
        self.assertEqual(h.home, (700, 400))
        self.assertEqual(json.loads(json.dumps(h.settings["home"])), [700, 400])
        self._run(h, 3)
        self.assertEqual(h._foot(), (700, 400))                          # 待在那儿，不会掉下去
        self.fg = _fg(hwnd=222)                                          # 换到一个普通窗口：跟过去
        self._run(h, 3)
        self.assertEqual(h.surface.get("hwnd"), 222)
        self.fg = _fg(hwnd=222, mx=True)                                 # 最大化：回到你放她的地方
        self._run(h, 3)
        self.assertAlmostEqual(h._foot()[0], 700, delta=1)
        self.assertAlmostEqual(h._foot()[1], 400, delta=1)

    def test_thrown_falls_to_the_taskbar(self):
        h = self._host({"follow": False})
        h.dragging, h.pressed, h.drag_vx = True, True, 2000.0
        h.girl.start_drag()
        h._set_foot(700, 300)
        h._end_drag()
        self.assertTrue(h.girl.falling)
        self._run(h, 3)
        self.assertFalse(h.girl.falling)
        self.assertAlmostEqual(h._foot()[1], 1040 + 2 * h.k, delta=2)
        self.assertIsNone(h.home[1])

    def test_walks_along_the_window_top_without_falling_off(self):
        h = self._host()
        h.girl.walk_enabled = True
        self._run(h, 2)
        lo, hi = h._floor()
        xs = []
        for _ in range(40):
            self._run(h, 1)
            xs.append(h._foot()[0])
            self.assertTrue(lo - 1 <= xs[-1] <= hi + 1)
            self.assertAlmostEqual(h._foot()[1], 300 + 2 * h.k, delta=1)
        self.assertGreater(max(xs) - min(xs), 20)                        # 真的走动了

    def test_old_saved_x_becomes_a_taskbar_home(self):
        h = self._host({"x": 500})
        self.assertAlmostEqual(h.home[0], 500 + h.sp.foot[0] * h.k, delta=1)
        self.assertIsNone(h.home[1])

    def test_menu_has_walk_home_follow_and_walk_toggles(self):
        h = self._host()
        items = h.menu_items(False)
        ids = {it[0] for it in items if isinstance(it[0], int)}
        self.assertTrue({2, 3, 44, 46} <= ids)
        h._menu_action(46)
        self.assertFalse(h.settings["walk"])
        h._menu_action(44)
        self.assertFalse(h.settings["follow"])


# ---------------------------------------------------------------- 单击报余额
class BalanceTests(unittest.TestCase):
    def test_describe(self):
        from app.llm.balance import describe
        ok = {"ok": True, "available": True, "currency": "CNY", "total": 12.3456, "granted": 0.0, "topped": 12.3456}
        self.assertEqual(describe(ok, True), "DeepSeek Harness 余额还剩 ¥12.35")
        self.assertIn("赠送 ¥2.00", describe({**ok, "granted": 2.0}, False))
        self.assertIn("充值", describe({**ok, "available": False, "total": 0.0}, True))
        self.assertIn("API Key", describe({"ok": False, "error": "no_key"}, True))
        self.assertIn("网络", describe({"ok": False, "error": "network"}, True))
        self.assertIn("$1.50", describe({**ok, "currency": "USD", "total": 1.5}, False))

    def test_fetch_uses_the_dsh_key_and_the_official_endpoint(self):
        from app.llm import balance, dshkey
        db = make_db()
        resp = mock.Mock(status_code=200, json=lambda: {"is_available": True, "balance_infos": [
            {"currency": "USD", "total_balance": "1.00"}, {"currency": "CNY", "total_balance": "88.80",
                                                          "granted_balance": "0", "topped_up_balance": "88.80"}]})
        with mock.patch.dict(os.environ, {"AIW_DSH": "1"}), mock.patch.object(dshkey, "_key", "sk-dsh"), \
                mock.patch("app.llm.balance.requests.get", return_value=resp) as get:
            self.assertTrue(balance.wanted(db))
            r = balance.fetch(db)
        self.assertEqual((r["currency"], r["total"]), ("CNY", 88.8))
        url = get.call_args[0][0]
        self.assertEqual(url, "https://api.deepseek.com/user/balance")
        self.assertEqual(get.call_args[1]["headers"]["Authorization"], "Bearer sk-dsh")

    def test_desktop_without_a_deepseek_key_just_pats(self):
        from app.llm import balance, dshkey
        with mock.patch.dict(os.environ, {"AIW_DSH": ""}), mock.patch.object(dshkey, "_key", ""):
            self.assertFalse(balance.wanted(make_db()))

    def test_bad_key_and_network_errors(self):
        import requests
        from app.llm import balance, dshkey
        db = make_db()
        with mock.patch.dict(os.environ, {"AIW_DSH": "1"}), mock.patch.object(dshkey, "_key", "sk-x"):
            with mock.patch("app.llm.balance.requests.get", return_value=mock.Mock(status_code=401)):
                self.assertEqual(balance.fetch(db)["error"], "bad_key")
            with mock.patch("app.llm.balance.requests.get", side_effect=requests.ConnectionError("x")):
                self.assertEqual(balance.fetch(db)["error"], "network")


# ---------------------------------------------------------------- 插件版用 DeepSeek Harness 的 Key
class DshKeyTests(unittest.TestCase):
    def test_key_comes_from_env_once_and_is_removed(self):
        import importlib
        from app.llm import dshkey
        with mock.patch.dict(os.environ, {"AIW_DSH_DEEPSEEK_KEY": "sk-from-dsh", "AIW_DSH": "1"}):
            mod = importlib.reload(dshkey)
            self.assertEqual(mod.get(), "sk-from-dsh")
            self.assertNotIn("AIW_DSH_DEEPSEEK_KEY", os.environ)               # 子进程（浏览器）不会带上
            self.assertEqual(mod.child_env({})["AIW_DSH_DEEPSEEK_KEY"], "sk-from-dsh")   # 剪映服务显式带上
        with mock.patch.dict(os.environ, {"AIW_DSH": ""}):
            self.assertEqual(mod.get(), "")                                    # 桌面版不用
        mod.set_key("")

    def test_deepseek_without_own_key_uses_dsh_key_and_own_key_wins(self):
        from app import crypto
        from app.llm import dshkey
        db = make_db()
        p = db.provider("deepseek")
        with mock.patch.dict(os.environ, {"AIW_DSH": "1"}), mock.patch.object(dshkey, "_key", "sk-dsh"):
            self.assertEqual(dshkey.provider_key(p), "sk-dsh")
            self.assertTrue(dshkey.uses_dsh(p))
            self.assertEqual(dshkey.provider_key(db.provider("openai")), "")    # 别家不借
            db.set_provider_key("deepseek", crypto.encrypt("sk-mine"))
            p = db.provider("deepseek")
            self.assertEqual(dshkey.provider_key(p), "sk-mine")
            self.assertFalse(dshkey.uses_dsh(p))

    def test_chat_router_and_ready_check_work_without_filling_anything(self):
        from app.llm import dshkey
        from app.llm.router import Router
        db = make_db()
        seen = {}

        def fake_post(url, headers, payload, proxy, timeout=90):
            seen.update(url=url, auth=headers["Authorization"], model=payload["model"])
            return {"choices": [{"message": {"content": "你好"}, "finish_reason": "stop"}], "usage": {}}

        with mock.patch.dict(os.environ, {"AIW_DSH": "1"}), mock.patch.object(dshkey, "_key", "sk-dsh"), \
                mock.patch("app.llm.client._post", side_effect=fake_post):
            r = Router(db).call("write", "sys", "hi")
            self.assertEqual(r.text, "你好")
            self.assertEqual(seen["auth"], "Bearer sk-dsh")
            self.assertEqual(seen["model"], "deepseek-flash")
            self.assertTrue(dshkey.fill_default_tasks(db))
            self.assertEqual(db.tasks()["write"], {"provider": "deepseek", "model": "deepseek-flash"})
            self.assertFalse(dshkey.fill_default_tasks(db))                    # 填过的不再改

    def test_api_shows_dsh_key_and_models_ready(self):
        from app.api import Api
        from app.llm import dshkey
        db = make_db()
        api = Api.__new__(Api)
        api._db = db
        with mock.patch.dict(os.environ, {"AIW_DSH": "1"}), mock.patch.object(dshkey, "_key", "sk-dsh"):
            self.assertTrue(api._models_ready())
            provs = {p["id"]: p for p in Api.get_providers.__wrapped__(api)["providers"]} \
                if hasattr(Api.get_providers, "__wrapped__") else None
        with mock.patch.dict(os.environ, {"AIW_DSH": ""}), mock.patch.object(dshkey, "_key", ""):
            self.assertFalse(api._models_ready())
        if provs:
            self.assertTrue(provs["deepseek"]["dsh_key"])
            self.assertTrue(provs["deepseek"]["has_key"])
            self.assertFalse(provs["deepseek"]["own_key"])

    def test_control_accepts_dsh_key_from_the_plugin(self):
        from app.control import ControlServer
        from app.llm import dshkey
        api = mock.Mock()
        api._db = make_db()
        srv = ControlServer(api, Path("."), "t")
        with mock.patch.dict(os.environ, {"AIW_DSH": "1"}), mock.patch.object(dshkey, "_key", ""):
            r = srv.call("dsh_key", ["sk-new"])
            self.assertTrue(r["ok"] and r["data"]["has_key"])
            self.assertEqual(dshkey.get(), "sk-new")
            self.assertEqual(api._db.tasks()["write"]["provider"], "deepseek")
        dshkey.set_key("")


# ---------------------------------------------------------------- 剪映：不再傻等 2 小时
class _FakeProc:
    def __init__(self, lines):
        self.stdin = io.BytesIO()
        self._lines = lines
        self.stdout = self

    def __iter__(self):
        for ln in self._lines:
            if callable(ln):
                ln = ln()
            if ln is None:
                break
            yield ln

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


class McpTimeoutTests(unittest.TestCase):
    def _client(self, lines):
        from app.mcp import client as C
        with mock.patch("app.mcp.client.subprocess.Popen", return_value=_FakeProc(lines)):
            return C.McpClient(["x"])

    def test_keeps_waiting_while_progress_keeps_coming(self):
        from app.mcp import client as C
        gate = threading.Event()

        def later():
            gate.wait(5)
            return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}).encode() + b"\n"

        beats = [json.dumps({"jsonrpc": "2.0", "method": "notifications/progress",
                             "params": {"progressToken": "p1", "progress": 0.1,
                                        "message": "你在用电脑，她先停下等你"}}).encode() + b"\n"] * 3
        c = self._client(beats + [later])
        with mock.patch.object(C, "IDLE_TIMEOUT", 2.0):
            threading.Timer(2.5, gate.set).start()
            res = c.call_tool("jianying_make_video", {}, timeout=60, idle=10, progress=lambda p, m: None)
        self.assertEqual(res, {"ok": True})

    def test_gives_up_when_silent_and_says_where_it_was(self):
        from app.mcp import client as C
        stuck = threading.Event()
        lines = [json.dumps({"jsonrpc": "2.0", "method": "notifications/progress",
                             "params": {"progressToken": "p1", "progress": 0.3, "message": "在剪映里点“导出”"}})
                 .encode() + b"\n", lambda: (stuck.wait(10), None)[1]]
        c = self._client(lines)
        t0 = time.time()
        with self.assertRaises(C.McpError) as cm:
            c.call_tool("jianying_make_video", {}, timeout=60, idle=2.0, progress=lambda p, m: None)
        stuck.set()
        self.assertLess(time.time() - t0, 8)
        self.assertIn("在剪映里点“导出”", str(cm.exception))
        sent = c.p.stdin.getvalue().decode()
        self.assertIn("notifications/cancelled", sent)                     # 也让服务那边停下

    def test_stuck_on_one_step_for_too_long(self):
        from app.mcp import client as C
        stop = threading.Event()

        def beat():
            if stop.wait(0.3):
                return None
            return json.dumps({"jsonrpc": "2.0", "method": "notifications/progress",
                               "params": {"progressToken": "p1", "progress": 0.5, "message": "等剪映打开草稿"}}).encode() + b"\n"

        c = self._client([beat] * 200)
        with mock.patch.object(C, "STUCK_S", 1.5), self.assertRaises(C.McpError) as cm:
            c.call_tool("jianying_make_video", {}, timeout=60, idle=30, progress=lambda p, m: None)
        stop.set()
        self.assertIn("等剪映打开草稿", str(cm.exception))

    def test_default_cap_is_longer_than_waiting_for_you(self):
        from app.edit.desktop import PAUSE_MAX_S
        from app.mcp import client as C
        self.assertGreater(C.MAX_CALL, PAUSE_MAX_S)
        import inspect
        self.assertEqual(inspect.signature(C.McpClient.call_tool).parameters["timeout"].default, C.MAX_CALL)

    def test_server_sends_a_heartbeat_even_when_nothing_changes(self):
        from app.mcp import jianying_server as S
        out = io.BytesIO()
        srv = S.Server(inp=io.BytesIO(), out=out, db=make_db())
        job = mock.Mock(status="running", progress=0.2, stage="等你停下", fp="", id="j1")
        job.view.return_value = {"status": "done", "id": "j1", "files": [], "note": "", "warning": ""}
        jobs = mock.Mock()
        jobs.jobs = {}
        jobs.start_one.return_value = {"id": "j1"}
        jobs.jobs["j1"] = job
        srv._jobs = jobs
        ticks = [0]

        def fake_sleep(s):
            ticks[0] += 1
            if ticks[0] > 70:
                job.status = "done"

        with mock.patch.object(S.time, "sleep", side_effect=fake_sleep), \
                mock.patch.object(S.time, "time", side_effect=lambda: 1000 + ticks[0]):
            srv.make(1, {"source": "D:/测试"}, token="p1")
        beats = [ln for ln in out.getvalue().decode().splitlines() if "notifications/progress" in ln]
        self.assertGreaterEqual(len(beats), 3)                               # 70 秒没变化也报了 3 次以上


class JianyingLockTests(unittest.TestCase):
    def test_lock_records_the_program_and_drops_a_reused_pid(self):
        import tempfile
        from app.edit import lock
        path = Path(tempfile.mkdtemp()) / "jianying.lock"
        self.assertTrue(lock.try_acquire("make x", path))
        d = json.loads(path.read_text("utf-8"))
        self.assertIn("exe", d)
        self.assertIsNotNone(lock.holder(path))
        path.write_text(json.dumps({"pid": 4321, "exe": "python.exe", "what": "x"}), "utf-8")
        with mock.patch.object(lock, "pid_alive", return_value=True), \
                mock.patch.object(lock, "exe_name", return_value="chrome.exe"):
            self.assertIsNone(lock.holder(path))                              # 进程号被浏览器重用了：锁作废
        self.assertFalse(path.exists())


# ---------------------------------------------------------------- 发作品
class PublishUploadTests(unittest.TestCase):
    def _b(self, visible=()):
        from app.douyin.browser import DouyinBrowser
        b = DouyinBrowser.__new__(DouyinBrowser)
        b.sel = {"creator_uploading": ["上传中"], "creator_upload_done": ["重新上传"], "creator_upload_failed": ["上传失败"]}
        b.ctx = mock.Mock()
        page = mock.Mock(url="https://creator.douyin.com/x")

        def by_text(w, exact=False):
            loc = mock.Mock()
            loc.first.is_visible.return_value = w in visible
            return loc
        page.get_by_text.side_effect = by_text
        b._page = page
        b.dump = mock.Mock(return_value="")
        return b

    def test_tab_closed_while_uploading_is_an_error_not_a_publish(self):
        from app.douyin import publish as P
        b = self._b(visible=("上传中",))
        tab = mock.Mock()
        tab.is_closed.return_value = True
        with self.assertRaises(P.PublishError) as cm:
            P.wait_upload(b, True, tab=tab)
        self.assertIn("没有发出去", str(cm.exception))

    def test_upload_commit_request_counts_as_done(self):
        from app.douyin import publish as P
        b = self._b()
        tab = mock.Mock()
        tab.is_closed.return_value = False
        w = P.UploadWatch(b)
        w._hook(mock.Mock(url="https://vod.bytedanceapi.com/?Action=CommitUploadInner&Version=2020-11-19", status=200))
        t0 = time.time()
        with mock.patch("app.douyin.publish.cancel.sleep"):
            P.wait_upload(b, True, tab=tab, watch=w)
        self.assertLess(time.time() - t0, 5)

    def test_unknown_state_does_not_wait_long(self):
        from app.douyin import publish as P
        self.assertLessEqual(P.UPLOAD_UNKNOWN_S, 60)

    def _real(self, html: str):
        from tests.test_features_v11 import _launch
        try:
            pw, br = _launch()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"没有可用的浏览器：{e}")
        self.addCleanup(pw.stop)
        self.addCleanup(br.close)
        from app.douyin.browser import DouyinBrowser
        from app.douyin.selectors import DEFAULT_SELECTORS
        ctx = br.new_context()
        page = ctx.new_page()
        page.set_content(html)
        b = DouyinBrowser.__new__(DouyinBrowser)
        b.sel, b.ctx, b._page = dict(DEFAULT_SELECTORS), ctx, page
        b.dump = mock.Mock(return_value="debug/x")
        return b

    def test_hover_only_reupload_button_counts_as_done_right_away(self):
        # 2026-12-02：传完了，“重新上传”在视频卡片上，鼠标移上去才显示——以前只认看得见的，每次都干等
        from app.douyin import publish as P
        b = self._real("<div class=long-card><video></video><div class=mask style='display:none'>"
                       "<span>重新上传</span><span>预览视频</span></div></div><div>作品描述</div>")
        t0 = time.time()
        P.wait_upload(b, is_video=True)
        self.assertLess(time.time() - t0, 3)
        b.dump.assert_not_called()

    def test_leftover_cancel_word_with_reupload_button_counts_as_done(self):
        # 有的版本传完后“取消上传”还留在卡片上（看得见）：有“重新上传”、没有进度数字，连着几秒就算传完
        from app.douyin import publish as P
        b = self._real("<div class=card><span>取消上传</span><span style='display:none'>重新上传</span></div>")
        with mock.patch.object(P.cancel, "sleep", side_effect=lambda s: time.sleep(min(s, 0.5))):
            t0 = time.time()
            P.wait_upload(b, is_video=True)
        self.assertLess(time.time() - t0, 10)

    def test_hundred_percent_counts_as_done(self):
        from app.douyin import publish as P
        b = self._real("<div class=card><span>上传中</span><span>100%</span></div>")
        with mock.patch.object(P.cancel, "sleep", side_effect=lambda s: time.sleep(min(s, 0.5))):
            t0 = time.time()
            P.wait_upload(b, is_video=True)
        self.assertLess(time.time() - t0, 10)

    def test_a_long_wait_saves_the_page_once_for_calibration(self):
        from app.douyin import publish as P
        b = self._real("<div class=card><span>上传中</span><span>35%</span></div>")
        with mock.patch.object(P, "UPLOAD_SLOW_S", 0), mock.patch.object(P, "UPLOAD_MAX_S", 3), \
                mock.patch.object(P.cancel, "sleep", side_effect=lambda s: time.sleep(min(s, 0.3))), \
                self.assertLogs("app.douyin.publish", "WARNING") as cm, self.assertRaises(P.PublishError):
            P.wait_upload(b, is_video=True)
        self.assertTrue(any("上传中" in ln and "35%" in ln for ln in cm.output), cm.output)
        self.assertEqual([c.args[0] for c in b.dump.call_args_list].count("creator_upload_waiting"), 1)

    def test_image_tab_lookup_no_longer_shadows_the_page(self):
        src = (ROOT / "app" / "douyin" / "publish.py").read_text("utf-8")
        self.assertIn('img_tab = b.find("creator_tab_image"', src)
        self.assertNotIn('    tab = b.find("creator_tab_image"', src)

    def test_still_uploading_is_not_done_even_if_the_button_is_in_the_page(self):
        from app.douyin import publish as P
        b = self._real("<div style='display:none'>上传中</div><div class=card><span>上传中</span><span>35%</span>"
                       "<span style='display:none'>重新上传</span></div>")
        shown = []
        with mock.patch.object(P, "UPLOAD_MAX_S", 20), \
                mock.patch.object(P.cancel, "sleep", side_effect=lambda s: time.sleep(min(s, 0.5))), \
                mock.patch.object(P.time, "time", side_effect=lambda c=[0.0]: c.__setitem__(0, c[0] + 0.6) or c[0]):
            with self.assertRaises(P.PublishError):
                P.wait_upload(b, is_video=True, step=shown.append)
        self.assertTrue(any("已传 35%" in t for t in shown), shown)


class VoiceRetryTests(unittest.TestCase):
    def test_502_is_retried(self):
        from app.publish import voice
        bad = mock.Mock(status_code=502, headers={})
        good = mock.Mock(status_code=200, headers={})
        with mock.patch("app.publish.voice.requests.post", side_effect=[bad, good]) as post, \
                mock.patch("app.publish.voice.cancel.sleep"):
            r = voice._post("https://x", {}, {}, None)
        self.assertIs(r, good)
        self.assertEqual(post.call_count, 2)


# ---------------------------------------------------------------- 剪映卡在“检查语音组件”（2026-12-03）
class JianyingVoiceStuckTests(unittest.TestCase):
    def test_probe_child_never_inherits_the_mcp_stdin(self):
        from app.agent import listen as L
        seen = {}

        class P:
            returncode = 0

            def __init__(self, cmd, **kw):
                seen.update(kw)

            def communicate(self, timeout=None):
                return b"", b""

            def poll(self):
                return 0

        with mock.patch.object(L.subprocess, "Popen", P):
            L._run_probe(["x"], 5)
        self.assertIs(seen.get("stdin"), L.subprocess.DEVNULL)

    def test_every_captured_child_process_gets_its_own_stdin(self):
        # 剪映服务里开的任何小进程都不能继承它的标准输入（MCP 管道），不然可能和它互相等死
        import re as _re
        bad = []
        for f in (ROOT / "app").rglob("*.py"):
            src = f.read_text("utf-8")
            for m in _re.finditer(r"subprocess\.(?:run|Popen)\((.*?)\)\s*(?:#.*)?$", src, _re.S | _re.M):
                call = m.group(1)
                if ("capture_output" in call or "stdout=" in call or "stderr=" in call) and "stdin=" not in call:
                    bad.append(f"{f.relative_to(ROOT)}:{src[:m.start()].count(chr(10)) + 1}")
        self.assertEqual(bad, [])

    def test_a_stuck_model_load_gives_up_with_a_clear_reason(self):
        from app.agent import listen as L
        lis = L.Listener()
        gate = threading.Event()
        self.addCleanup(gate.set)
        with mock.patch.object(L, "PROBE_TIMEOUT", 0), mock.patch.object(L, "LOAD_WAIT_S", 1), \
                mock.patch.object(L.Listener, "_load", side_effect=lambda size, cancelled=None: gate.wait(30)), \
                mock.patch.object(L, "installed", return_value=True), \
                mock.patch.object(L, "local_model", return_value=Path(".")):
            t0 = time.time()
            with self.assertRaises(RuntimeError) as cm:
                lis.prepare("base", lambda t, f: None)
        self.assertLess(time.time() - t0, 6)
        self.assertIn("卡住了", str(cm.exception))
        self.assertTrue(lis.stuck)

    def test_cut_job_still_finishes_when_speech_recognition_is_unavailable(self):
        from app.edit import cut
        from app.tools.jobs import Job
        from tests.test_features_v11 import fake_jy
        drafts = Path(tempfile_dir())
        src = Path(tempfile_dir()) / "口播.mp4"
        src.write_bytes(b"x")
        jy, patch = fake_jy()
        tools = mock.Mock()
        tools.out_dir.return_value = Path(tempfile_dir())
        job = Job("cut", str(src), {"jy_drafts": str(drafts), "how": "剪精华"})
        with patch, mock.patch("app.edit.jianying.probe", return_value={"duration": 9.0, "width": 1080, "height": 1920,
                                                                          "audio": True}), \
                mock.patch("app.agent.listen.Listener.prepare", side_effect=RuntimeError("语音组件加载了 9 分钟还没好，像是卡住了")), \
                mock.patch("app.tools.asr.transcribe_words") as tw:
            cut.run_cut_job(tools, job)
        tw.assert_not_called()
        self.assertIn("语音识别这次用不了", job.warning)
        self.assertIn("卡住了", job.warning)
        self.assertEqual(jy.scripts[0].segs[0][1].target_timerange.duration, 9_000_000)

    def test_cancel_during_model_prepare_still_cancels(self):
        from app.edit import cut
        from app.tools.jobs import Job
        from tests.test_features_v11 import fake_jy
        src = Path(tempfile_dir()) / "口播.mp4"
        src.write_bytes(b"x")
        jy, patch = fake_jy()
        tools = mock.Mock()
        tools.out_dir.return_value = Path(tempfile_dir())
        job = Job("cut", str(src), {"jy_drafts": tempfile_dir()})
        with patch, mock.patch("app.edit.jianying.probe", return_value={"duration": 9.0, "width": 1, "height": 1,
                                                                          "audio": True}), \
                mock.patch("app.agent.listen.Listener.prepare", side_effect=RuntimeError("取消了")):
            with self.assertRaises(RuntimeError):
                cut.run_cut_job(tools, job)

    def test_failed_jianying_job_copies_the_server_log_into_app_log(self):
        from app.mcp import client as C
        d = Path(tempfile_dir())
        now = time.time()
        old = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now - 3600))
        new = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
        (d / "mcp-jianying.log").write_text(
            f"{old},000 [WARNING] x: 上次的事\n{new},000 [WARNING] app.agent.listen: 语音模型用 int8 试加载失败：崩了\n"
            "Traceback 第二行\n", "utf-8")
        with mock.patch("app.paths.LOG_DIR", d), self.assertLogs("app.mcp.client", "WARNING") as cm:
            C._copy_server_log(now - 60)
        text = "\n".join(cm.output)
        self.assertIn("试加载失败", text)
        self.assertIn("Traceback 第二行", text)
        self.assertNotIn("上次的事", text)

    def test_stuck_on_the_voice_step_says_so(self):
        from app.mcp import client as C
        stop = threading.Event()

        def beat():
            if stop.wait(0.3):
                return None
            return json.dumps({"jsonrpc": "2.0", "method": "notifications/progress",
                               "params": {"progressToken": "p1", "progress": 0.13,
                                          "message": "检查语音组件能不能在这台电脑上用（第一次要十几秒）"}}).encode() + b"\n"

        with mock.patch("app.mcp.client.subprocess.Popen", return_value=_FakeProc([beat] * 200)):
            c = C.McpClient(["x"])
        with mock.patch.object(C, "STUCK_S", 1.5), self.assertRaises(C.McpError) as cm:
            c.call_tool("jianying_make_video", {}, timeout=60, idle=30, progress=lambda p, m: None)
        stop.set()
        self.assertIn("语音组件", str(cm.exception))
        self.assertIn("重启", str(cm.exception))


class McpStdinPollingTests(unittest.TestCase):
    """12-03：剪映服务主线程一直挂着一个“读标准输入”，干活的线程加载组件时问一下标准输入的类型就卡死了。"""

    def test_plain_streams_are_read_line_by_line(self):
        from app.mcp.jianying_server import PolledPipe
        lines = list(PolledPipe(io.BytesIO(b'{"a":1}\n{"b":2}\n')))
        self.assertEqual(lines, [b'{"a":1}\n', b'{"b":2}\n'])

    def test_on_a_pipe_it_only_reads_what_is_already_there(self):
        import fcntl
        import termios
        from ctypes import wintypes
        from app.mcp import jianying_server as S
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        reads, peeks = [], [0]

        class K32:
            def PeekNamedPipe(self, h, buf, size, read, avail, left):     # noqa: N802
                peeks[0] += 1
                n = bytearray(4)
                fcntl.ioctl(r, termios.FIONREAD, n)
                left_n = int.from_bytes(n, "little")
                if left_n == 0 and closed.is_set():
                    return 0                                               # 管道断了
                avail._obj.value = left_n
                return 1

        closed = threading.Event()
        pp = S.PolledPipe(io.BytesIO())
        pp.handle, pp.fd, pp._k32 = 1, r, K32()
        real_read = os.read

        def spy_read(fd, n):
            reads.append(n)
            return real_read(fd, n)

        def feed():
            time.sleep(0.2)
            os.write(w, b'{"jsonrpc":"2.0","id":1,')
            time.sleep(0.2)
            os.write(w, b'"method":"ping"}\n{"x":2}\n')
            time.sleep(0.2)
            closed.set()
            os.close(w)

        threading.Thread(target=feed, daemon=True).start()
        with mock.patch.object(S.os, "read", side_effect=spy_read), mock.patch.object(S, "POLL_S", 0.02):
            got = list(pp)
        self.assertEqual(got, [b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n', b'{"x":2}\n'])
        self.assertGreater(peeks[0], 5)                                     # 没数据时只是看一眼，不挂着读
        self.assertTrue(all(n > 0 for n in reads))                          # 每次只读管道里已有的字节

    def test_server_uses_the_polled_reader_by_default(self):
        from app.mcp import jianying_server as S
        self.assertIsInstance(S.Server(out=io.BytesIO(), db=make_db()).inp, S.PolledPipe)

    def test_a_stuck_voice_load_stops_the_cut_job_instead_of_hanging_later(self):
        from app.edit import cut
        from app.edit.jianying import JianyingError
        from app.tools.jobs import Job
        from tests.test_features_v11 import fake_jy
        src = Path(tempfile_dir()) / "口播.mp4"
        src.write_bytes(b"x")
        jy, patch = fake_jy()
        tools = mock.Mock()
        tools.out_dir.return_value = Path(tempfile_dir())
        job = Job("cut", str(src), {"jy_drafts": tempfile_dir()})

        def stuck(self, *a, **k):
            self.stuck = True
            raise RuntimeError("语音组件加载了 6 分钟还没好，卡住了")

        with patch, mock.patch("app.edit.jianying.probe", return_value={"duration": 9.0, "width": 1, "height": 1,
                                                                          "audio": True}), \
                mock.patch("app.agent.listen.Listener.prepare", stuck):
            with self.assertRaises(JianyingError) as cm:
                cut.run_cut_job(tools, job)
        self.assertIn("卡住了", str(cm.exception))
        self.assertEqual(jy.scripts, [])                                    # 没有接着去生成草稿（那一步会跟着卡死）


class JianyingModelTests(unittest.TestCase):
    """12-04：剪映服务里从来没给过大模型，走到“大模型挑要留的句子”就报“没有可用的大模型”，不管软件里配没配。"""

    def _cut(self, db, chat):
        from app.edit import cut
        from app.mcp.jianying_server import ModelOnly
        from app.tools.jobs import Job
        from tests.test_features_v11 import _words, fake_jy
        src = Path(tempfile_dir()) / "口播.mp4"
        src.write_bytes(b"x")
        jy, patch = fake_jy()
        segs = [{"start": 0.5, "end": 2.0, "text": "今天说三件事", "words": _words("今天说三件事", 0.5)}]
        tools = mock.Mock()
        tools.out_dir.return_value = Path(tempfile_dir())
        tools.agent = ModelOnly(db)
        job = Job("cut", str(src), {"jy_drafts": tempfile_dir(), "how": "口播精剪"})
        with patch, mock.patch("app.edit.jianying.probe", return_value={"duration": 6.0, "width": 1080,
                                                                          "height": 1920, "audio": True}), \
                mock.patch("app.agent.listen.Listener.prepare", return_value="MODEL"), \
                mock.patch("app.tools.asr.transcribe_words", return_value=(segs, 6.0)), \
                mock.patch("app.llm.router.chat", chat):
            cut.run_cut_job(tools, job)
        return jy, job

    def test_the_server_gives_its_jobs_a_model(self):
        from app.llm.router import Router
        from app.mcp import jianying_server as S
        db = make_db()
        jobs = S.Server(out=io.BytesIO(), db=db).jobs()
        self.assertIsInstance(jobs.agent.brain.router, Router)
        self.assertIs(jobs.agent.brain.router.db, db)

    def test_cut_uses_the_model_set_in_the_app(self):
        from app.llm.client import LLMResult
        db = make_db()
        db.set_json("tasks", {"write": {"provider": "deepseek", "model": "deepseek-flash"}})
        chat = mock.Mock(return_value=LLMResult('{"keep": [1], "title": "三件事", "note": ""}'))
        jy, job = self._cut(db, chat)
        self.assertEqual(chat.call_args.args[0]["id"], "deepseek")
        self.assertEqual(chat.call_args.args[1], "deepseek-flash")
        self.assertTrue(jy.scripts[0].name.startswith("她剪的 三件事"))

    def test_no_model_assigned_says_so(self):
        from app.edit.jianying import JianyingError
        db = make_db()
        with mock.patch("app.llm.dshkey.get", return_value=""), self.assertRaises(JianyingError) as cm:
            self._cut(db, mock.Mock())
        self.assertIn("大模型这次没用上", str(cm.exception))
        self.assertIn("分配模型", str(cm.exception))


class CommentScopeTests(unittest.TestCase):
    """12-03：从通知点开的视频是弹窗，后面压着的页面上还有一份评论区，以前拿错了那份。"""

    def _browser(self, scope_css):
        from app.douyin.browser import DouyinBrowser
        b = DouyinBrowser.__new__(DouyinBrowser)
        b.sel = {"comment_item": ["[data-e2e='comment-item']"], "video_modal": ["[data-e2e='modal-video-container']"],
                 "notice_entry": ["#n"]}
        b.page = mock.Mock()
        b.page.evaluate.return_value = scope_css
        return b

    def test_comment_lookups_stay_inside_the_video_popup(self):
        css = "[data-e2e='modal-video-container'] [data-e2e='feed-active-video']"
        b = self._browser(css)
        self.assertIs(b.comment_base(), b.page.locator.return_value.first)
        b.page.locator.assert_called_with(css)
        b.page.locator.reset_mock()
        b.find_all("comment_item")
        b.page.locator.return_value.first.locator.assert_called_with("[data-e2e='comment-item']")

    def test_whole_page_when_there_is_no_popup(self):
        b = self._browser("")
        self.assertIs(b.comment_base(), b.page)
        b.page.evaluate.reset_mock()
        b.find_all("notice_entry")                                  # 别的东西不受影响，也不去看弹窗
        b.page.evaluate.assert_not_called()

    def test_threads_script_is_told_the_scope(self):
        from app.douyin import inbox as I
        self.assertIn("scopeSel", I.THREADS_JS)
        self.assertIn("document.querySelector(scopeSel)", I.THREADS_JS)

    def test_waits_for_the_reply_by_id(self):
        from app.douyin.inbox import Inbox
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib.feed = mock.Mock()
        ib.feed.cid_selector.return_value = "X"
        loc = ib.b.comment_base.return_value.locator.return_value.last
        loc.count.side_effect = [0, 0, 1]
        with mock.patch("app.douyin.inbox.cancel.sleep"):
            self.assertIs(ib._wait_cid("7715027814277776128", 5), loc)
        loc.count.side_effect = None
        loc.count.return_value = 0
        with mock.patch("app.douyin.inbox.cancel.sleep"), mock.patch("app.douyin.inbox.time.monotonic",
                                                                     side_effect=[0, 1, 2, 9, 9]):
            self.assertIsNone(ib._wait_cid("1", 5))


class EmojiReactionIsNotAQuoteTests(unittest.TestCase):
    def test_reaction_panel_is_not_a_quote(self):
        from app.douyin import inbox as I
        from app.douyin.selectors import DEFAULT_SELECTORS
        for js in (I.QUOTE_FIND_JS, I.QUOTE_MEDIA_JS):
            self.assertIn("emojiReply", js)
        self.assertIn(":not([class*='EmojiReply' i])", DEFAULT_SELECTORS["dm_quote_block"][-1])


class BrowserClosedMidwayTests(unittest.TestCase):
    """12-03：浏览器窗口中途被关 / 换了新的，手里拿着的还是旧的：'NoneType' object has no attribute 'keyboard'。"""

    def _agent(self):
        from app.agent.runner import Agent
        return Agent.__new__(Agent)

    def test_gone_when_the_browser_was_replaced_or_closed(self):
        a = self._agent()
        old, new = mock.Mock(), mock.Mock()
        new.alive.return_value = True
        a.browser = new
        self.assertTrue(a._browser_gone(old))
        old.page = None
        a.browser = old
        self.assertTrue(a._browser_gone(old))

    def test_a_real_error_with_a_live_browser_still_counts(self):
        a = self._agent()
        b = mock.Mock()
        b.alive.return_value = True
        a.browser = b
        self.assertFalse(a._browser_gone(b))
        self.assertFalse(a._browser_gone(None))
        b.alive.return_value = False
        self.assertTrue(a._browser_gone(None))                       # 这一轮里新开的那个也关了


def _fake_jy_with_effects():
    """剪映草稿组件的替身，带转场 / 滤镜 / 画面特效 / 文字动画（按中文名列出来的）和“素材时长”。"""
    import enum
    from tests.test_features_v11 import fake_jy
    jy, patch = fake_jy()
    jy.TransitionType = enum.Enum("TransitionType", {"叠化": 1, "上移": 2, "闪白": 3})
    jy.FilterType = enum.Enum("FilterType", {"清晰": 1, "胶片": 2})
    jy.VideoSceneEffectType = enum.Enum("VideoSceneEffectType", {"金粉": 1, "动感模糊": 2})
    jy.TextIntro = enum.Enum("TextIntro", {"打字机": 1, "弹入": 2})
    jy.effects, jy.filters = [], []
    jy.TrackType.filter, jy.TrackType.effect = "filter", "effect"
    folder_cls = jy.DraftFolder

    class Folder(folder_cls):
        def create_draft(self, *a, **k):
            sc = super().create_draft(*a, **k)
            sc.add_filter = lambda m, t, track_name="": jy.filters.append((m.name, t.start, t.duration, track_name))
            sc.add_effect = lambda m, t, track_name="": jy.effects.append((m.name, t.start, t.duration, track_name))
            return sc
    jy.DraftFolder = Folder
    orig_video = jy.VideoSegment

    def video(m, t, **kw):
        seg = orig_video(m, t, **kw)
        seg.transitions = []
        seg.add_transition = seg.transitions.append
        return seg
    jy.VideoSegment = video
    orig_text = jy.TextSegment

    def text(t, r, **kw):
        seg = orig_text(t, r, **kw)
        seg.anims = []
        seg.add_animation = seg.anims.append
        return seg
    jy.TextSegment = text

    class Material:                                  # 剪映自己读到的时长（比 ffprobe 读的短一点）
        durations = {}

        def __init__(self, path):
            self.path = path
            self.duration = Material.durations.get(path, 0)
    jy.VideoMaterial = Material
    return jy, patch


class DirectorTests(unittest.TestCase):
    """12-04：主人私信一句话让她剪片子，没说的由大模型自己定（不用软件界面里的默认设置）。"""

    def _mats(self):
        return [{"path": "D:/测试/1.mp4", "name": "1.mp4", "duration": 9.9, "width": 1080, "height": 1920,
                 "audio": True, "sents": []},
                {"path": "D:/测试/2.mp4", "name": "2.mp4", "duration": 6.0, "width": 1080, "height": 1920,
                 "audio": False, "sents": []}]

    def test_plan_is_cleaned_up(self):
        from app.edit.direct import parse_plan
        text = json.dumps({"title": "杠铃弹力带", "clips": [{"m": 1, "from": 8.4, "to": 10.03}, {"m": 3, "from": 0, "to": 2},
                                                          {"m": 2, "from": 1, "to": 1.2}, {"m": 2, "from": 0, "to": 4}],
                           "voice": "知性女", "speed": 9, "keep_sound": 3, "subtitles": "true",
                           "captions": [{"clip": 1, "text": "力量从这里开始"}], "effects": [{"clip": 2, "name": "金粉"}] * 5})
        plan, notes = parse_plan("好的：" + text, self._mats(), {}, ["知性女声", "小男孩"])
        self.assertEqual(plan["clips"], [{"m": 1, "from": 8.4, "to": 9.9}, {"m": 2, "from": 0.0, "to": 4.0}])
        self.assertEqual(plan["voice"], "知性女声")
        self.assertEqual((plan["speed"], plan["keep_sound"], plan["subtitles"]), (3.0, 1.0, True))
        self.assertEqual(len(plan["effects"]), 3)
        plan, notes = parse_plan(json.dumps({"clips": [{"m": 1, "from": 0, "to": 3}], "voice": "外星人"}),
                                 self._mats(), {}, ["知性女声"])
        self.assertEqual(plan["voice"], "")
        self.assertTrue(any("没见过" in n for n in notes))

    def test_owner_words_beat_the_model(self):
        from app.edit.direct import apply_owner, owner_said
        fixed = owner_said({"voice": "小男孩", "seconds": 30, "transition": "", "subtitles": False, "jy_voice": "默认",
                            "speed": None, "original_audio": 0.2})
        self.assertEqual(fixed, {"voice": "小男孩", "seconds": 30, "subtitles": False, "original_audio": 0.2})
        plan = apply_owner({"voice": "知性女声", "speed": 1.2, "transition": "叠化", "filter": "", "subtitles": True,
                            "keep_sound": 0}, fixed)
        self.assertEqual((plan["voice"], plan["subtitles"], plan["keep_sound"], plan["transition"]),
                         ("小男孩", False, 0.2, "叠化"))

    def test_lay_out_loops_or_trims_to_the_voiceover(self):
        from app.edit.direct import lay_out
        clips = [{"m": 1, "from": 0, "to": 3}, {"m": 2, "from": 1, "to": 3}]
        laid = lay_out(clips, self._mats())
        self.assertEqual([(c["at"], c["dur"], c["k"]) for c in laid], [(0.0, 3, 1), (3.0, 2, 2)])
        laid = lay_out(clips, self._mats(), total=8.0)
        self.assertEqual([round(c["dur"], 2) for c in laid], [3, 2, 3])
        laid = lay_out(clips, self._mats(), total=4.0)
        self.assertEqual([round(c["dur"], 2) for c in laid], [3, 1.0])

    def _run(self, reply: dict, opts: dict | None = None, settings: dict | None = None):
        from app.edit import direct
        from app.tools.jobs import Job
        folder = Path(tempfile_dir())
        for n in ("1.mp4", "2.mp4"):
            (folder / n).write_bytes(b"x")
        jy, patch = _fake_jy_with_effects()
        jy.VideoMaterial.durations = {str(folder / "1.mp4"): 9_900_000}
        tools = mock.Mock()
        tools.out_dir.return_value = Path(tempfile_dir())
        tools.settings.return_value = settings or {"jy_voices": ["知性女声"], "jy_voice": "默认音色"}
        tools.agent.brain.router.task_can_see.return_value = False
        tools.agent.brain.router.call.return_value = types.SimpleNamespace(text=json.dumps(reply), cost=0)
        job = Job("make", str(folder), {"jy_drafts": tempfile_dir(), "director": True,
                                         "brief": "帮我剪个杠铃弹力带负重的商业宣传片，特效贴纸配文自由发挥", **(opts or {})})
        probes = {"1.mp4": 10.03, "2.mp4": 6.0}
        with patch, mock.patch("app.edit.jianying.probe", side_effect=lambda f: {
                "duration": probes[Path(f).name], "width": 1080, "height": 1920, "audio": False}):
            direct.run_direct_job(tools, job)
        return jy, job, tools

    def test_promo_without_voiceover(self):
        reply = {"title": "弹力带负重", "clips": [{"m": 2, "from": 0, "to": 2.5}, {"m": 1, "from": 8.4, "to": 10.03}],
                 "voiceover": "", "keep_sound": 0.6, "subtitles": False, "title_text": "练出爆发力",
                 "captions": [{"clip": 1, "text": "弹力带加阻"}, {"clip": 2, "text": "杠铃负重"}], "text_intro": "弹入",
                 "transition": "闪白", "filter": "胶片", "effects": [{"clip": 1, "name": "金粉"}], "note": "先快后慢"}
        jy, job, tools = self._run(reply)
        s = jy.scripts[0]
        vids = [seg for t, seg in s.segs if seg.kind == "video"]
        self.assertEqual(len(vids), 2)
        self.assertEqual(vids[1].kw["source_timerange"].start, 8_400_000)
        self.assertLessEqual(vids[1].kw["source_timerange"].end, 9_900_000)          # 按剪映读到的时长收住
        self.assertEqual(len(vids[0].transitions), 1)
        texts = {t: [seg.material for tt, seg in s.segs if tt == t] for t in ("标题", "配文")}
        self.assertEqual(texts, {"标题": ["练出爆发力"], "配文": ["弹力带加阻", "杠铃负重"]})
        self.assertEqual(s.tracks.get("滤镜"), "filter")
        self.assertEqual(s.tracks.get("特效"), "effect")
        self.assertEqual(jy.filters[0][0], "胶片")
        self.assertEqual(jy.effects[0][:3], ("金粉", 0, 2_500_000))
        prompt = tools.agent.brain.router.call.call_args.args[2]
        for w in ("商业宣传片", "[素材1] 1.mp4", "闪白", "胶片", "金粉", "知性女声", "贴纸"):
            self.assertIn(w, prompt)
        self.assertNotIn("默认音色", prompt)                                           # 软件界面里的默认音色不用
        self.assertIn("贴纸", job.warning)
        self.assertIn("先快后慢", job.note)
        self.assertIn("原声 60%", job.note)

    def test_owner_set_transition_is_used_and_shown_as_fixed(self):
        reply = {"clips": [{"m": 1, "from": 0, "to": 3}, {"m": 2, "from": 0, "to": 3}], "transition": "叠化"}
        jy, job, tools = self._run(reply, {"transition": "上移"})
        vids = [seg for t, seg in jy.scripts[0].segs if seg.kind == "video"]
        self.assertEqual(vids[0].transitions[0].name, "上移")
        self.assertIn("转场：上移（主人定的", tools.agent.brain.router.call.call_args.args[2])

    def test_voiceover_uses_the_models_script_and_voice_not_the_defaults(self):
        reply = {"clips": [{"m": 1, "from": 0, "to": 3}], "voiceover": "每一次发力都算数。", "voice": "知性女声",
                 "speed": 1.1, "subtitles": True}
        seen = {}

        def fake_vo(tools, job):
            seen.update(job.opts)
            job.vo = {"plan": [{"i": 0, "at": 0.3, "dur": 2.0, "text": "每一次发力都算数", "parts": [
                {"at": 0.3, "len": 2.0, "src": 0.0}]}], "mapping": {0: "D:/配音/1.wav"}, "speed": 1.0, "volume": 1.0}
        with mock.patch("app.edit.voiceover.run_voiceover_job", fake_vo):
            jy, job, tools = self._run(reply)
        self.assertEqual((seen["given_text"], seen["voice"], seen["jy_voice"], seen["speed"]),
                         ("每一次发力都算数。", "知性女声", "", 1.1))
        kinds = [seg.kind for t, seg in jy.scripts[0].segs]
        self.assertIn("audio", kinds)
        self.assertIn("text", kinds)

    def test_speech_edits_still_go_to_the_cut_job(self):
        from app.edit import produce
        from app.tools.jobs import Job
        for brief, want in (("口播精剪一下，去掉口误", "cut"), ("剪个宣传片", "direct")):
            job = Job("make", "D:/测试", {"director": True, "brief": brief})
            with mock.patch("app.edit.cut.run_cut_job") as cut, mock.patch("app.edit.direct.run_direct_job") as d:
                produce.run_make_job(mock.Mock(), job)
            self.assertEqual("cut" if cut.called else "direct", want, brief)
        job = Job("make", "D:/测试", {"brief": "剪个宣传片"})              # 软件界面上点的：照旧按设置剪
        with mock.patch("app.edit.cut.run_cut_job") as cut, mock.patch("app.edit.direct.run_direct_job") as d:
            produce.run_make_job(mock.Mock(), job)
        self.assertTrue(cut.called)
        self.assertFalse(d.called)

    def test_voiceover_from_dm_lets_the_model_pick_unsaid_style(self):
        from app.edit import produce
        from app.tools.jobs import Job
        tools = mock.Mock()
        tools.settings.return_value = {"jy_voices": ["知性女声", "小男孩"], "jy_voice": "默认音色"}
        tools.agent.brain.router.call.return_value = types.SimpleNamespace(
            text='{"voice": "小男孩", "speed": 1.2, "subtitles": false, "original_audio": 0.1, "transition": "", '
                 '"filter": "胶片"}', cost=0)
        job = Job("make", "https://www.douyin.com/video/1", {"director": True, "brief": "配个音，音色用知性女声",
                                                               "voice": "知性女声", "jy_voice": "默认音色"})
        jy, patch = _fake_jy_with_effects()
        with patch:
            opts = produce._director_style(tools, job, job.opts)
        self.assertEqual((opts["voice"], opts["speed"], opts["subtitles"], opts["filter"], opts["jy_voice"]),
                         ("知性女声", 1.2, False, "胶片", ""))

    def test_dm_command_marks_director_and_leaves_unsaid_options_empty(self):
        from app.agent.commands import Ctx, OwnerCommands
        agent = mock.Mock(current={})
        jobs = mock.Mock()
        jobs.start_one.return_value = {"id": "abc"}
        agent.tool_jobs.return_value = jobs
        oc = OwnerCommands(agent)
        req = "帮我剪个视频，关于“杠铃弹力带负重”训练的商业宣传片，素材在 D:/测试，特效贴纸配文自由发挥"
        ctx = Ctx(owner={"name": "雨."}, name="雨.", call="", mid=1, request=req, rules={"owner_cmd_allow": ["tools"]})
        oc.run_tool(None, "make_video", {"source": "D:/测试"}, ctx)
        opts = jobs.start_one.call_args.args[2]
        self.assertTrue(opts["director"])
        self.assertEqual(opts["brief"], req)
        self.assertIsNone(opts.get("subtitles"))                                # 主人没说：不写，让大模型定
        self.assertIsNone(opts.get("original_audio"))
        oc.run_tool(None, "make_video", {"source": "D:/测试", "subtitles": False, "original_audio": 0.3}, ctx)
        opts = jobs.start_one.call_args.args[2]
        self.assertEqual((opts["subtitles"], opts["original_audio"]), (False, 0.3))


class JianyingTabRowTests(unittest.TestCase):
    """12-05：剪映右边面板那排标签挨得近，文字识别认成一整串“字幕文本动画朗读数字人”，找不到“朗读”。"""

    def _img(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (2560, 1392), (37, 37, 40))
        d = ImageDraw.Draw(img)
        for a, b in ((1944, 1968), (1994, 2017), (2044, 2068), (2095, 2118), (2144, 2190)):
            for x in range(a, b, 6):                       # 一个个“字”（字和字之间缝很窄）
                d.rectangle((x, 52, x + 4, 64), fill=(220, 220, 220))
        d.rectangle((2193, 54, 2197, 60), fill=(80, 200, 255))      # 后面的小钻石图标
        return img

    def test_finds_the_tab_inside_a_merged_row(self):
        from app.edit import desktop
        from app.edit.jy_auto import PANEL_TABS
        img = self._img()
        for text in ("字幕文本动画朗读数字人", "字幕 文本 动画 朗读 数字人◆"):
            hit = desktop.find_in_row([{"text": text, "box": (1940, 48, 2205, 68), "score": 0.9}], "朗读", PANEL_TABS,
                                      region=(0.55, 0.0, 1.0, 0.6), size=img.size, img=img)
            self.assertTrue(2095 <= desktop.center(hit)[0] <= 2118, (text, hit))

    def test_without_the_picture_it_estimates_close_enough(self):
        from app.edit import desktop
        from app.edit.jy_auto import PANEL_TABS
        hit = desktop.find_in_row([{"text": "字幕文本动画朗读数字人", "box": (1944, 48, 2190, 68)}], "朗读", PANEL_TABS)
        self.assertTrue(2085 <= desktop.center(hit)[0] <= 2125, hit)

    def test_a_read_aloud_button_is_not_a_tab_row(self):
        from app.edit import desktop
        from app.edit.jy_auto import PANEL_TABS
        for text in ("文本朗读", "朗读", "开始朗读", "朗读音色字幕"):
            self.assertIsNone(desktop.find_in_row([{"text": text, "box": (0, 0, 80, 20)}], "朗读", PANEL_TABS), text)

    def test_row_words(self):
        from app.edit.desktop import row_words
        self.assertEqual(row_words("字幕 文本动画 朗读数字人◆", ("字幕", "文本", "动画", "朗读", "数字人")),
                         ["字幕", "文本", "动画", "朗读", "数字人"])


class BlankPageTests(unittest.TestCase):
    """12-04：她的浏览器停在一张空白页（about:blank）上，去找私信入口当然找不到。"""

    def _inbox(self, url):
        from app.douyin.inbox import Inbox
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib.b.page.url = url
        ib.b.sel = {"home_url": "https://www.douyin.com/"}
        return ib

    def test_goes_back_to_douyin_first(self):
        ib = self._inbox("about:blank")
        ib._back_on_douyin()
        ib.b.goto.assert_called_once_with("https://www.douyin.com/")

    def test_stays_when_already_on_douyin(self):
        ib = self._inbox("https://www.douyin.com/?recommend=1")
        ib._back_on_douyin()
        ib.b.goto.assert_not_called()


def tempfile_dir() -> str:
    import tempfile
    return tempfile.mkdtemp()


# ---------------------------------------------------------------- 通知面板一直转圈
class NoticeLoadingTests(unittest.TestCase):
    def test_spinner_means_still_loading_and_reopens_once(self):
        from app.douyin.inbox import Inbox
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib.b.sel = {}
        calls = {"n": 0}

        def find_all(key):
            calls["n"] += 1
            return ["row"] if ib._reopened_done and calls["n"] > 2 else []

        ib._reopened_done = False
        ib.b.find_all.side_effect = find_all
        ib.b.text_of.return_value = "互动消息 全部消息"
        self.assertTrue(ib._notice_loading("互动消息 全部消息"))
        self.assertFalse(ib._notice_loading("互动消息 小明 回复了你的评论：哈哈哈哈"))

        def reopen():
            ib._reopened_done = True
            return True
        ib.close_notice_panel = mock.Mock()
        ib.open_notice_panel = mock.Mock(side_effect=reopen)
        clock = [0.0]
        with mock.patch("app.douyin.inbox.time.time", side_effect=lambda: clock[0]), \
                mock.patch("app.douyin.inbox.cancel.sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)):
            rows = ib._notice_rows(wait_s=6, loading_s=20)
        self.assertEqual(rows, ["row"])
        ib.open_notice_panel.assert_called_once()


# ---------------------------------------------------------------- 页面
class CreditTests(unittest.TestCase):
    def test_art_credit_next_to_the_author(self):
        src = (ROOT / "src" / "client" / "settings.js").read_text("utf-8")
        self.assertIn('const ART = "谢欣雨Rain"', src)
        self.assertIn('" · 桌宠美术设计 " + ART', src)
        self.assertIn("谢欣雨Rain", (ROOT / "lib" / "client.js").read_text("utf-8"))
        self.assertIn("桌宠美术设计：<b>谢欣雨Rain</b>", (ROOT / "web" / "js" / "app.js").read_text("utf-8"))
        self.assertIn("桌宠美术设计：谢欣雨Rain", (ROOT / "README.md").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
