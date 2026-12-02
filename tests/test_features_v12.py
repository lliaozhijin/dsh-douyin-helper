"""v12（2026-11-30 的 bug 截图）：右边侧栏开着时读视频、浏览器“活着没有”不再误判、
设置页断开不算出错、按真实页面校准过的群聊 / 引用回复、剪视频的每一步。"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("AIW_NO_DESKTOP", "1")

from tests.test_features_v11 import _launch  # noqa: E402

FIX = ROOT / "tests" / "fixtures"


def _browser_on(test, html: str, js: bool = False, viewport=(1256, 721)):
    """一个真的（无头）浏览器页面，装上我们的 DouyinBrowser 外壳，不联网。"""
    try:
        pw, br = _launch()
    except Exception as e:  # noqa: BLE001
        test.skipTest(f"没有可用的浏览器：{e}")
    test.addCleanup(pw.stop)
    test.addCleanup(br.close)
    ctx = br.new_context(java_script_enabled=js, viewport={"width": viewport[0], "height": viewport[1]})
    page = ctx.new_page()
    page.route("**/*", lambda r: r.abort())
    page.set_content(html, wait_until="domcontentloaded")
    from app.douyin.browser import DouyinBrowser
    from app.douyin.selectors import DEFAULT_SELECTORS
    b = DouyinBrowser.__new__(DouyinBrowser)
    b.page, b.sel, b._emu, b.ctx, b.hidden = page, dict(DEFAULT_SELECTORS), {}, ctx, False
    b.dump = mock.Mock(return_value="data/debug/x")
    return b


# 2026-11-29 实测的结构（样式名是随机的，只保留结构）：右边侧栏开着、在“详情”页签，视频上没有作者和文案
SIDE_CARD = """
<div data-e2e="feed-active-video" data-e2e-vid="7709334410848606693" id="sliderVideo"><video></video></div>
<div id="videoSideCard"><div id="relatedVideoCard"><div class="t0"><div role="tablist">
  <div role="tab" id="semiTabdetail_tab" aria-selected="true"><span>详情</span></div>
  <div role="tab" id="semiTabauthor_card" aria-selected="false"><span>TA的作品</span></div>
  <div role="tab" id="semiTabcomment" aria-selected="false"><span>评论</span></div></div></div>
  <div class="K0"><div class="VB"><div class="kU"><div class="me">
    <div class="JT"><div class="Ph"><div class="wW"><span class="l4"><span><span><span>@♛作者甲</span></span></span></span>
      <span class="DC">· 11月18日</span></div></div></div>
    <div class="EV"><div class="YC"><div class="dM"><div class="bi"><button type="button">展开</button></div>
      <div><span><span><span>谁不想拥有一只满电线条小狗呢~</span></span>
        <a href="//www.douyin.com/search/x?aweme_id=7709334410848606693&amp;enter_from=recommend"><span>#小狗</span></a>
        <a href="//www.douyin.com/search/y?aweme_id=7709334410848606693"><span>#小型犬</span></a></span></div></div></div></div>
  </div></div></div></div></div></div>
"""


class SideCardTests(unittest.TestCase):
    def test_reads_author_and_caption_from_the_side_card(self):
        from app.douyin.feed import Feed
        b = _browser_on(self, SIDE_CARD)
        f = Feed(b)
        v = f.read_current(with_comments=False)
        self.assertEqual(v["author"], "♛作者甲")
        self.assertIn("谁不想拥有一只满电线条小狗呢~", v["desc"])
        self.assertIn("#小狗", v["desc"])
        self.assertNotIn("展开", v["desc"])
        self.assertNotIn("11月18日", v["desc"])
        self.assertEqual(v["video_id"], "7709334410848606693")
        b.dump.assert_not_called()                                   # 读到了：不再存“读不到”的页面

    def test_still_reports_when_nothing_is_readable(self):
        from app.douyin.feed import Feed, FeedReadError
        b = _browser_on(self, '<div data-e2e="feed-active-video"><video></video></div>')
        with self.assertRaises(FeedReadError):
            Feed(b).read_current(with_comments=False)
        b.dump.assert_called_once_with("feed_read_fail")

    def test_open_with_a_closed_browser_says_so_instead_of_crashing(self):
        from app.douyin.browser import BrowserError
        from app.douyin.feed import Feed
        b = mock.Mock()
        b.page = None
        with self.assertRaises(BrowserError):
            Feed(b).open()                                           # 以前：AttributeError: 'NoneType' object has no attribute 'url'


class AliveTests(unittest.TestCase):
    def _b(self, page_closed: bool, others: list[bool], boom=False):
        from app.douyin.browser import DouyinBrowser
        b = DouyinBrowser.__new__(DouyinBrowser)
        page = mock.Mock()
        page.is_closed.return_value = page_closed
        page.title.side_effect = RuntimeError("Execution context was destroyed")   # 跳转那一下：以前就是靠它判断的
        tabs = []
        for c in others:
            t = mock.Mock()
            t.is_closed.return_value = c
            tabs.append(t)
        ctx = mock.Mock()
        if boom:
            type(ctx).pages = mock.PropertyMock(side_effect=RuntimeError("Target closed"))
        else:
            ctx.pages = tabs
        b.page, b.ctx = page, ctx
        return b, tabs

    def test_navigating_page_is_alive(self):
        b, _ = self._b(False, [])
        self.assertTrue(b.alive())
        b.page.title.assert_not_called()

    def test_closed_tab_switches_to_an_open_one_only_when_asked(self):
        b, tabs = self._b(True, [True, False])
        old = b.page
        self.assertTrue(b.alive())
        self.assertIs(b.page, old)                                   # 别的线程问一下：不改她正在用的页面
        self.assertTrue(b.alive(fix=True))
        self.assertIs(b.page, tabs[1])

    def test_whole_browser_gone(self):
        b, _ = self._b(True, [True])
        self.assertFalse(b.alive(fix=True))
        b2, _ = self._b(True, [], boom=True)
        self.assertFalse(b2.alive())
        from app.douyin.browser import DouyinBrowser
        b3 = DouyinBrowser.__new__(DouyinBrowser)
        b3.page = b3.ctx = None
        self.assertFalse(b3.alive())


class ControlDisconnectTests(unittest.TestCase):
    def test_settings_page_hanging_up_is_not_an_error(self):
        import tempfile

        from app.control import ControlServer
        api = mock.Mock()
        api.get_state.side_effect = ConnectionAbortedError(10053, "你的主机中的软件中止了一个已建立的连接")
        srv = ControlServer(api, Path(tempfile.mkdtemp()), "t0k")
        port = srv.start()
        self.addCleanup(srv.stop)
        req = urllib.request.Request(f"http://127.0.0.1:{port}/call", data=json.dumps({"method": "get_state", "args": []}).encode(),
                                     headers={"X-AIW-Token": "t0k", "Content-Type": "application/json"})
        with self.assertNoLogs("app.control", level=logging.ERROR):
            try:
                urllib.request.urlopen(req, timeout=5).read()
            except Exception:  # noqa: BLE001 —— 连接被断开：客户端这边报错是正常的
                pass
            threading.Event().wait(0.2)


class CalibratedInboxTests(unittest.TestCase):
    """2026-11-30 的真实页面（人名、群名、消息内容都换成了假的）：群聊列表、群聊里谁说的、引用回复。"""

    def _inbox(self, fixture: str):
        from app.douyin.inbox import Inbox
        b = _browser_on(self, (FIX / fixture).read_text("utf-8"), viewport=(1272, 729))
        ib = Inbox.__new__(Inbox)
        ib.b = b
        ib.sec_uids, ib.last_notice, ib.last_dm_check, ib.last_reply_note, ib._notice_blank = {}, {}, {}, "", False
        ib.my_names = ("她自己",)
        ib.known_groups, ib.group_rows = set(), []
        return ib

    def test_dm_list_tells_groups_from_people(self):
        ib = self._inbox("douyin_dm_list_2026-11-30.html")
        convs = ib.b.find_all("dm_conversation_item")
        names = [ib._conv_user(c) for c in convs]
        self.assertEqual(names, ["测试群甲", "阿明.", "好友丙", "测试群乙"])
        self.assertEqual(ib.group_flags(convs), [True, False, False, True])
        self.assertEqual([ib._has_unread(c) for c in convs], [True, False, False, False])
        ib.b.dump.assert_not_called()                                # 校准过了：不再存页面

    def test_group_chat_senders_roles_and_quotes(self):
        ib = self._inbox("douyin_group_chat_2026-11-30.html")
        self.assertEqual(ib._chat_title(), "测试群甲(4)")
        msgs = ib._read_chat(30, group=True)
        theirs = [m for m in msgs if not m["from_me"]]
        self.assertTrue(theirs)
        self.assertEqual({m["sender"] for m in theirs}, {"阿明.", "群主老王"})        # 每条都认出是谁说的
        self.assertTrue(all(m.get("sender_role") == "群主" for m in theirs if m["sender"] == "群主老王"))
        quoted = [m for m in theirs if m.get("quote")]
        self.assertTrue(any(m["quote"] == "群主老王：[分享视频]" and m.get("quote_card") for m in quoted))
        reply = next(m for m in quoted if m["quote"].startswith("群主老王：") and not m.get("quote_card"))
        self.assertEqual(reply["sender"], "阿明.")
        self.assertNotIn("群主老王", reply["text"])                   # 正文里不带被引用的那句
        shares = [m for m in theirs if m["kind"] == "share"]
        self.assertEqual({m["text"] for m in shares}, {"视频作者一", "视频作者二"})
        ib.b.dump.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class _Resp:
    def __init__(self, status=200, body=b"", headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {"Content-Length": str(len(body))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def iter_content(self, n):
        for i in range(0, len(self.body), 7):
            yield self.body[i:i + 7]


class ModelDownloadTests(unittest.TestCase):
    """剪视频一直卡在 5%：语音模型（约 145 MB）在没有进度的小进程里下载。现在自己下，每一步都有进度，能取消。"""

    def setUp(self):
        import tempfile

        from app.agent import listen
        self.listen = listen
        self.dir = Path(tempfile.mkdtemp())
        for p in (mock.patch.object(listen, "WHISPER_DIR", self.dir), mock.patch.object(listen, "BUNDLED_DIR", self.dir / "none")):
            p.start()
            self.addCleanup(p.stop)

    def _get(self, plan, seen):
        def get(url, **kw):
            seen.append((url, kw.get("headers", {}).get("Range")))
            for key, resp in plan.items():
                if key in url:
                    return resp(url) if callable(resp) else resp
            return _Resp(404)
        return get

    def test_mirror_first_then_official_with_progress(self):
        seen, said = [], []
        plan = {"hf-mirror.com": lambda u: (_ for _ in ()).throw(ConnectionError("mirror down")),
                "huggingface.co/Systran/faster-whisper-base/resolve/main/model.bin": _Resp(body=b"M" * 50),
                "huggingface.co/Systran/faster-whisper-base/resolve/main/config.json": _Resp(body=b"{}"),
                "huggingface.co/Systran/faster-whisper-base/resolve/main/tokenizer.json": _Resp(body=b"{}")}
        with mock.patch("requests.get", side_effect=self._get(plan, seen)):
            got = self.listen.download_model("base", lambda t, f: said.append((t, f)))
        self.assertEqual(got, self.dir / "faster-whisper-base")
        self.assertEqual((got / "model.bin").read_bytes(), b"M" * 50)
        self.assertTrue(seen[0][0].startswith("https://hf-mirror.com/"))           # 先问国内镜像
        self.assertTrue(any("50 / 0 MB" in t or "MB" in t for t, _ in said))
        self.assertEqual(said[-1][1], 1.0)
        self.assertIsNotNone(self.listen.local_model("base"))
        self.assertFalse((got / "vocabulary.txt").exists())                          # 可选文件没有就算了

    def test_resumes_a_half_downloaded_file(self):
        d = self.dir / "faster-whisper-base"
        d.mkdir(parents=True)
        for n in ("config.json", "tokenizer.json"):
            (d / n).write_text("{}", encoding="utf-8")
        (d / "model.bin.part").write_bytes(b"A" * 10)
        seen = []
        plan = {"model.bin": _Resp(206, b"B" * 5, {"Content-Length": "5"})}
        with mock.patch("requests.get", side_effect=self._get(plan, seen)):
            self.listen.download_model("base")
        self.assertEqual((d / "model.bin").read_bytes(), b"A" * 10 + b"B" * 5)
        self.assertEqual(next(r for u, r in seen if "model.bin" in u), "bytes=10-")

    def test_cancel_and_clear_failure(self):
        plan = {"model.bin": _Resp(body=b"M" * 100), "config.json": _Resp(body=b"{}"), "tokenizer.json": _Resp(body=b"{}")}
        with mock.patch("requests.get", side_effect=self._get(plan, [])):
            with self.assertRaises(self.listen.ModelCancelled):
                self.listen.download_model("base", None, cancelled=lambda: True)
        with mock.patch("requests.get", side_effect=ConnectionError("no network")):
            with self.assertRaises(RuntimeError) as cm:
                self.listen.download_model("tiny")
        self.assertIn("hf-mirror.com", str(cm.exception))
        self.assertIn("huggingface.co", str(cm.exception))

    def test_prepare_reports_each_part(self):
        ls = self.listen.Listener()
        said = []
        with mock.patch.object(self.listen, "installed", return_value=True), \
                mock.patch.object(self.listen, "download_model", side_effect=lambda size, prog, c: prog("下载语音识别模型：10 / 145 MB", 0.07)), \
                mock.patch.object(ls, "_load", return_value="MODEL"):
            self.assertEqual(ls.prepare("base", lambda t, f: said.append(t)), "MODEL")
        self.assertTrue(said[0].startswith("下载语音识别模型"))
        self.assertIn("10 / 145 MB", said[1])
        self.assertIn("检查语音组件", said[2])
        with mock.patch.object(self.listen, "installed", return_value=False):
            with self.assertRaises(RuntimeError) as cm:
                self.listen.Listener().prepare("base")
        self.assertIn("faster-whisper", str(cm.exception))

    def test_probe_can_be_cancelled(self):
        import sys as _sys
        with self.assertRaises(self.listen.ModelCancelled):
            self.listen._run_probe([_sys.executable, "-c", "import time; time.sleep(30)"], 60, cancelled=lambda: True)


class JobStepTests(unittest.TestCase):
    def test_steps_are_listed_ticked_and_named_on_failure(self):
        from app.tools.jobs import Job, ToolJobs
        tj = ToolJobs.__new__(ToolJobs)
        tj.jobs, tj.events, tj.lock = {}, [], threading.Lock()
        tj.via_mcp = False
        job = Job("text", "x", {})

        def work(j):
            j.plan([("a", "读素材"), ("b", "准备语音识别模型"), ("c", "听素材里说的话")])
            j.step("读素材 a.mp4", 0.02, key="a")
            v = j.view()
            self.assertEqual([s["state"] for s in v["steps"]], ["active", "todo", "todo"])
            self.assertIn("secs", v["steps"][0])
            j.step("下载语音识别模型：10 / 145 MB", 0.06, key="b")
            v = j.view()
            self.assertEqual([s["state"] for s in v["steps"]], ["done", "active", "todo"])
            self.assertEqual(v["stage"], "下载语音识别模型：10 / 145 MB")
            raise RuntimeError("网络断了")
        with mock.patch.object(ToolJobs, "_transcript", side_effect=work):
            tj._run(job)
        self.assertEqual(job.status, "failed")
        self.assertTrue(job.error.startswith("第 2 步“准备语音识别模型”没成功："), job.error)
        self.assertEqual([s["state"] for s in job.steps], ["done", "failed", "todo"])
        self.assertIn("第 2 步", tj.events[-1]["error"])

    def test_cut_job_walks_through_every_step(self):
        import tempfile

        from app.edit import cut
        from app.tools.jobs import Job
        from tests.test_features_v11 import _words, fake_jy
        src = Path(tempfile.mkdtemp()) / "口播.mp4"
        src.write_bytes(b"x")
        jy, patch = fake_jy()
        tools = mock.Mock()
        tools.out_dir.return_value = Path(tempfile.mkdtemp())
        import types
        tools.agent.brain.router.call.return_value = types.SimpleNamespace(text='{"keep": [1], "title": "t", "note": ""}', cost=0)
        job = Job("cut", str(src), {"jy_drafts": tempfile.mkdtemp(), "how": "剪精华"})
        keys = []
        real_step = job.step

        def step(stage, progress=None, key=""):
            keys.append((key, stage, progress))
            real_step(stage, progress, key)
        job.step = step

        def tw(path, size, lang, progress=None, cancelled=None, listener=None, on_stage=None, prepare=None):
            on_stage("把视频里的声音解出来")
            progress(0.5)
            progress(1.0)
            return [{"start": 0.5, "end": 2.0, "text": "今天说三件事", "words": _words("今天说三件事", 0.5)}], 60.0

        def prep(self_, size, progress=None, cancelled=None):
            progress("下载语音识别模型（第一次要下约 145 MB）：72 / 145 MB", 0.5)
            return "MODEL"
        with patch, mock.patch("app.edit.jianying.probe", return_value={"duration": 60.0, "width": 1080, "height": 1920, "audio": True}), \
                mock.patch("app.agent.listen.Listener.prepare", prep), mock.patch("app.tools.asr.transcribe_words", side_effect=tw), \
                mock.patch("app.edit.jianying.open_in_jianying", return_value=True):
            cut.run_cut_job(tools, job)
        order = []
        for k, _s, _p in keys:
            if k and (not order or order[-1] != k):
                order.append(k)
        self.assertEqual(order, ["read", "model", "listen", "think", "draft", "open"])
        stages = [s for _k, s, _p in keys]
        self.assertTrue(any("72 / 145 MB" in s for s in stages))
        self.assertTrue(any("已经听到 00:30.0 / 01:00.0" in s for s in stages))
        progs = [p for _k, _s, p in keys if p is not None]
        self.assertEqual(progs, sorted(progs))                                  # 进度只往前走
        self.assertLess(max(p for k, _s, p in keys if k == "model"), 0.16)      # 准备模型那一段不会一直停在 5%


class PickedPathsTests(unittest.TestCase):
    """DeepSeek 设置页里的完整控制面板：选文件的窗口由插件弹（窗口在最前面），选好的路径交给软件，软件不再自己弹窗。"""

    def setUp(self):
        import tempfile
        from app.db import Database
        import app.api as apimod
        self.apimod = apimod
        self.tmp = Path(tempfile.mkdtemp())
        self.db = Database(self.tmp / "t.db")
        self.api = apimod.Api(self.db, mock.Mock())
        self.api._window = mock.Mock()
        self.api._window.create_file_dialog.side_effect = AssertionError("给了路径就不该再弹窗")

    def test_only_existing_absolute_paths_are_taken(self):
        a = self.tmp / "a.mp4"
        a.write_bytes(b"x")
        p = self.apimod._picked
        self.assertIsNone(p(None))
        self.assertEqual(p([str(a), "relative.mp4", str(self.tmp / "nope.mp4"), "", None]), [str(a)])
        self.assertEqual(p(str(a)), [str(a)])
        self.assertEqual(p([]), [])
        self.assertEqual(len(p([str(a)] * 80)), 50)
        with self.assertRaises(ValueError):
            p({"x": 1})

    def test_tools_pick_with_paths_does_not_open_a_dialog(self):
        a = self.tmp / "a.mp4"
        b = self.tmp / "b.mov"
        a.write_bytes(b"x")
        b.write_bytes(b"y")
        r = self.api.tools_pick("cut_files", [str(a), str(b)])
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["data"], {"picked": [str(a), str(b)]})
        tj = mock.Mock()
        tj.save_settings.side_effect = lambda d: {"saved": d}
        tj.settings.return_value = {"unchanged": True}
        with mock.patch.object(self.api, "_tool_jobs", return_value=tj):
            r = self.api.tools_pick("material_dir", [str(self.tmp)])
            self.assertEqual(r["data"], {"saved": {"material_dir": str(self.tmp)}})
            r = self.api.tools_pick("dir", [])                 # 取消了：什么都不改
            self.assertEqual(r["data"], {"unchanged": True})
        self.api._window.create_file_dialog.assert_not_called()

    def test_card_bg_upload_with_paths(self):
        from PIL import Image
        import app.agent.runner as runner
        img = self.tmp / "bg.png"
        Image.new("RGB", (900, 600), (200, 100, 120)).save(img)
        with mock.patch.object(runner, "backgrounds_dir", return_value=self.tmp / "bgs"):
            r = self.api.card_bg_upload(0, [str(img)])
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(list((self.tmp / "bgs").glob("*.jpg"))), 1)
        self.api._window.create_file_dialog.assert_not_called()

    def test_panel_methods_are_allowed_and_exist(self):
        from app import control
        for name in ("tools_pick", "card_bg_upload", "draft_add_files", "get_state", "get_tools", "tools_start"):
            if hasattr(self.api, name):
                self.assertIn(name, control.ALLOWED, name)
        for name in control.PANEL_METHODS:
            self.assertTrue(callable(getattr(self.api, name, None)), name)
        self.assertGreaterEqual(control.MAX_BODY, 20 * 1024 * 1024, "上传头像、背景图走这条路，不能太小")


class SpritePackTests(unittest.TestCase):
    """桌宠精灵图压成小视频发布（npm / GitHub 下载快），装好后解开再用。"""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from app.pet import unpack as U
        cls.U = U
        cls.src = ROOT / "app" / "pet" / "sprites"
        cls.m = U.manifest(cls.src)
        cls.info = U.read_info(cls.src)
        cls.tmp = Path(tempfile.mkdtemp())
        cls.steps = []
        try:
            U.ffmpeg_exe()
        except U.UnpackError as e:
            raise unittest.SkipTest(f"没有 ffmpeg：{e}")
        cls.out = U.unpack(cls.tmp / "sheets", cls.src, progress=lambda i, n, label: cls.steps.append((i, n, label)))

    def test_pack_lists_every_action_and_is_small(self):
        self.assertIsNotNone(self.info, "app/pet/sprites/packed/packed.json 不见了")
        self.assertEqual(set(self.info["actions"]), set(self.m["actions"]))
        total = 0
        for aid, p in self.info["actions"].items():
            a = self.m["actions"][aid]
            self.assertEqual(p["frames"], a["frames"], aid)
            self.assertEqual(p["cell"], a["cell"], aid)
            f = self.U.pack_dir(self.src) / p["file"]
            self.assertEqual(self.U.mdat_sha1(f), p["mdat_sha1"], aid)
            total += f.stat().st_size
        self.assertLess(total, 9 * 1024 * 1024, "压缩包应该比原来的 19 MB 小很多")
        sys.path.insert(0, str(ROOT / "tools" / "pet_sprites"))
        from pack import pack_hash
        self.assertEqual(pack_hash(self.info, self.m), self.info["hash"], "packed.json 的编号和内容对不上：重新运行 pack.py")

    def test_metadata_added_to_the_videos_is_fine(self):
        """有的工具（比如传文件时加“内容来源标记” C2PA）会往视频里加一块元数据：画面没变，照样能解。"""
        import struct
        import tempfile
        bare = self._bare()
        for p in self.info["actions"].values():
            f = self.U.pack_dir(bare) / p["file"]
            extra = b"c2pa-like provenance " * 50
            f.write_bytes(f.read_bytes() + struct.pack(">I4s", 8 + 16 + len(extra), b"uuid") + b"\0" * 16 + extra)
        out = self.U.unpack(Path(tempfile.mkdtemp()) / "z", bare)
        self.assertTrue(self.U.is_ready(out, self.info, self.m))

    def test_unpacked_sheets_match_the_originals(self):
        """解开的和原来的精灵图排列一样、看不出差别。原来的精灵图在（开发的电脑上）才比：改了精灵图忘了重新压，这里会报出来。"""
        import numpy as np
        from PIL import Image
        sys.path.insert(0, str(ROOT / "tools" / "pet_sprites"))
        from pack import cells_of, psnr
        self.assertEqual(self.steps[0][:2], (0, 10))
        self.assertEqual(self.steps[-1][:2], (10, 10))
        self.assertTrue(self.U.is_ready(self.out, self.info, self.m))
        if not self.U.has_sheets(self.src, self.m):
            self.skipTest("这台电脑上没有原来的精灵图（只有压缩包）")
        for aid, a in self.m["actions"].items():
            with Image.open(self.src / a["file"]) as x, Image.open(self.out / a["file"]) as y:
                self.assertEqual(x.size, y.size, aid)
            orig = cells_of(self.src / a["file"], a)
            back = cells_of(self.out / a["file"], a)
            worst = min(psnr(o, b) for o, b in zip(orig, back))
            self.assertGreater(worst[0], 38, f"{aid}：解开的和原来的差太多（{worst}），改了精灵图要运行 tools/pet_sprites/pack.py 重新压")
            # 离人物远一点（12 像素以外）的背景必须完全透明（桌宠窗口那里鼠标点得穿）；边上压缩留下的一点点误差不算
            near = orig[..., 3] > 0
            for _ in range(12):
                grown = near.copy()
                grown[:, 1:] |= near[:, :-1]
                grown[:, :-1] |= near[:, 1:]
                grown[:, :, 1:] |= near[:, :, :-1]
                grown[:, :, :-1] |= near[:, :, 1:]
                near = grown
            self.assertEqual(int(back[..., 3][~near].max(initial=0)), 0, aid)
            self.assertLess(float((back[..., 3][orig[..., 3] == 0] >= 16).mean()), 1e-4, aid)

    def _bare(self):
        """只有 manifest.json 和 packed/（就像从 npm 装的插件）。"""
        import shutil
        import tempfile
        d = Path(tempfile.mkdtemp()) / "sprites"
        d.mkdir()
        shutil.copy(self.src / "manifest.json", d)
        shutil.copytree(self.U.pack_dir(self.src), self.U.pack_dir(d))
        return d

    def test_sprites_use_the_unpacked_folder_from_the_plugin(self):
        from app.pet.sprite import Sprites
        bare = self._bare()
        with mock.patch.dict(os.environ, {"AIW_SPRITES_DIR": str(self.out)}), \
                mock.patch.object(self.U, "unpack", side_effect=AssertionError("插件已经解好了，不该再解")):
            sp = Sprites(bare)
            self.assertEqual(sp.sheets, self.out)
            im = sp.frame("stand", 0)
        self.assertEqual(im.getchannel("A").getpixel((2, 2)), 0)
        self.assertEqual(im.getchannel("A").getpixel((sp.foot[0], sp.foot[1] - 120)), 255)

    def test_without_the_plugin_it_unpacks_once_into_the_data_folder(self):
        import tempfile
        bare = self._bare()
        cache = Path(tempfile.mkdtemp()) / "cache"
        calls = []
        real = self.U.unpack

        def fake_unpack(dest, folder, progress=None):
            calls.append(dest)
            return real(dest, folder, progress)

        with mock.patch.dict(os.environ, {"AIW_SPRITES_DIR": str(cache / "nope")}), \
                mock.patch.object(self.U, "cache_dir", return_value=cache), \
                mock.patch.object(self.U, "unpack", side_effect=fake_unpack):
            self.assertEqual(self.U.resolve(bare), cache)
            self.assertEqual(self.U.resolve(bare), cache)
        self.assertEqual(len(calls), 1, "只解一次")
        # 压缩包换了（插件更新了图片）：旧的不算数
        (cache / self.U.DONE_FILE).write_text("old", "utf-8")
        self.assertFalse(self.U.is_ready(cache, self.info, self.m))

    def test_broken_download_is_reported(self):
        bare = self._bare()
        mp4 = self.U.pack_dir(bare) / self.info["actions"]["wave"]["file"]
        mp4.write_bytes(mp4.read_bytes()[: 1000])
        import tempfile
        with self.assertRaises(self.U.UnpackError) as cm:
            self.U.unpack(Path(tempfile.mkdtemp()) / "x", bare)
        self.assertIn("不完整", str(cm.exception))
        out = []
        with mock.patch("sys.stdout", new=mock.Mock(write=out.append, flush=lambda: None)):
            code = self.U.main(["--dest", str(Path(tempfile.mkdtemp()) / "y"), "--src", str(bare)])
        self.assertEqual(code, 1)
        last = json.loads(out[-1])
        self.assertFalse(last["ok"])
        self.assertIn("不完整", last["error"])
        self.assertFalse(any(p.name.startswith("y.tmp") for p in Path(str(Path(tempfile.gettempdir()))).glob("*/y.tmp-*")))
