"""第十一轮：群聊（只看、只记，被 @ 才回）、引用的表情包 / 视频卡片看得懂、主人用一句话让她下载视频 / 导出文案 /
在剪映里剪视频、做文案配音草稿。"""
from __future__ import annotations

import contextlib
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.test_features_v2 import make_db  # noqa: E402

os.environ.setdefault("AIW_NO_DESKTOP", "1")        # 测试绝不动真的剪映、鼠标和键盘


def _launch():
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        return pw, pw.chromium.launch()
    except Exception:  # noqa: BLE001
        try:
            return pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        except Exception:  # noqa: BLE001
            pw.stop()
            raise


# ---------- 假的 pyJianYingDraft：和它 demo.py 里的写法一模一样，记下每一步 ----------
class FakeJy(types.ModuleType):
    def __init__(self):
        super().__init__("pyJianYingDraft")
        calls = self.calls = []
        test = self

        class Timerange:
            def __init__(self, start, duration):
                self.start, self.duration = int(start), int(duration)

            @property
            def end(self):
                return self.start + self.duration

        def trange(start, duration):
            return Timerange(start, duration)

        class TrackType:
            video, audio, text = "video", "audio", "text"

        class TrackSpec:
            def __init__(self, kind, name):
                self.kind, self.name = kind, name

        class Seg:
            def __init__(self, kind, material, target, **kw):
                self.kind, self.material, self.target_timerange, self.kw = kind, material, target, kw

        class Script:
            def __init__(self, name, w, h):
                self.name, self.w, self.h, self.tracks, self.segs, self.saved = name, w, h, {}, [], False

            def append_track(self, spec):
                self.tracks[spec.name] = spec.kind
                calls.append(("track", spec.kind, spec.name))

            def add_segment(self, seg, track):
                assert track in self.tracks, "片段要加到已经建好的轨道里"
                same = [s for t, s in self.segs if t == track]
                if same:
                    assert seg.target_timerange.start >= same[-1].target_timerange.end, "同一条轨道上的片段不能重叠"
                self.segs.append((track, seg))
                return self

            def save(self):
                self.saved = True
                calls.append(("save", self.name))

        class DraftFolder:
            def __init__(self, path):
                self.path = path

            def create_draft(self, name, w, h, allow_replace=False):
                assert not allow_replace, "不能覆盖已有的草稿"
                s = Script(name, w, h)
                test.scripts.append(s)
                (Path(self.path) / name).mkdir(parents=True, exist_ok=True)
                return s

        self.scripts = []
        self.trange, self.TrackType, self.TrackSpec, self.DraftFolder = trange, TrackType, TrackSpec, DraftFolder
        self.VideoSegment = lambda m, t, **kw: Seg("video", m, t, **kw)
        self.AudioSegment = lambda m, t, **kw: Seg("audio", m, t, **kw)
        self.TextSegment = lambda text, t, **kw: Seg("text", text, t, **kw)
        self.TextStyle = lambda **kw: ("style", kw)
        self.ClipSettings = lambda **kw: ("clip", kw)


def fake_jy():
    # 只换掉 pyJianYingDraft 这一个模块。patch.dict 退出时会把期间新导入的模块也删掉，
    # 之后再导入就是另一份模块对象（异常类对不上），所以不用它。
    jy = FakeJy()

    @contextlib.contextmanager
    def patch():
        old = sys.modules.get("pyJianYingDraft")
        sys.modules["pyJianYingDraft"] = jy
        try:
            yield jy
        finally:
            if old is None:
                sys.modules.pop("pyJianYingDraft", None)
            else:
                sys.modules["pyJianYingDraft"] = old
    return jy, patch()


# ---------- 引用、群聊的页面识别 ----------
class ChatParsingTests(unittest.TestCase):
    def test_mentions_and_group_flags(self):
        from app.douyin.inbox import AT_ME_PREVIEW, group_probe_says_group, mentions_me
        self.assertTrue(mentions_me("@雨雨 这个视频你看过吗", ["雨雨"]))
        self.assertTrue(mentions_me("＠ 雨 雨 在吗", ["雨雨"]))
        self.assertFalse(mentions_me("雨雨你好", ["雨雨"]))
        self.assertFalse(mentions_me("@小明 吃了吗", ["雨雨"]))
        self.assertTrue(AT_ME_PREVIEW.search("[有人@我] 小明：@雨雨 快来"))
        self.assertTrue(AT_ME_PREVIEW.search("有人@了你"))
        self.assertFalse(AT_ME_PREVIEW.search("小明：哈哈"))
        self.assertTrue(group_probe_says_group({"types": ["2"]}))
        self.assertTrue(group_probe_says_group({"group": True}))
        self.assertTrue(group_probe_says_group({"members": 5}))
        self.assertTrue(group_probe_says_group({"mark": True}))
        self.assertTrue(group_probe_says_group({"ids": ["a", "b", "c"]}))
        self.assertFalse(group_probe_says_group({"ids": ["a", "b"]}))        # 私信那一行也可能带两个 id
        self.assertFalse(group_probe_says_group({"types": ["1"], "members": 2}))
        self.assertFalse(group_probe_says_group(mock.Mock()))

    def test_never_turns_every_dm_into_a_group(self):
        from app.douyin.inbox import Inbox, trusted_group_flags
        leak = {"types": ["2", "1"], "group": False, "members": 0, "gid": "", "ids": [], "mark": False}
        self.assertEqual(trusted_group_flags([leak, leak, leak, leak]), [False] * 4)        # 每一行都“像群聊”：不信
        mark = dict(leak, types=[], mark=True)
        self.assertEqual(trusted_group_flags([leak, dict(leak, types=["1"]), dict(leak, types=["1"]), mark]),
                         [True, False, False, True])
        self.assertFalse(Inbox._really_group({"name": "小鹿"}, [{"from_me": False, "sender": "小鹿"}]))
        self.assertTrue(Inbox._really_group({"name": "家人群"}, [{"from_me": False, "sender": "小鹿"}]))
        self.assertTrue(Inbox._really_group({"name": "家人群"}, [{"from_me": False, "sender": "", "sender_uid": "a"},
                                                                {"from_me": False, "sender": "", "sender_uid": "b"}]))

    def test_quote_lines_say_what_was_quoted(self):
        from app.douyin.inbox import quote_line
        self.assertIn("一张表情包 / 图片", quote_line({"text": "哈哈哈", "quote": "[图片]", "quote_img": "http://x"}))
        line = quote_line({"text": "这个讲得对吗", "quote": "[视频] 猫咪日记", "quote_card": True, "quote_of": "them"})
        self.assertIn("一个视频（猫咪日记）", line)
        self.assertIn("这个讲得对吗", line)
        self.assertIn("「早上好」", quote_line({"text": "早", "quote": "早上好", "quote_of": "me"}))

    def _inbox(self):
        from app.douyin.inbox import Inbox
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib.b.sel = {"dm_from_me": "[class*='isFromMe']", "dm_newest_first": True, "dm_system_texts": [],
                    "dm_text_bubble": ["[class*='MessageItemText']"], "dm_unsupported_text": "暂不支持该消息类型",
                    "dm_image_bubble": [], "dm_share_card": [], "dm_share_link": [], "dm_quote_block": ["[class*='quote' i]"],
                    "dm_group_mark": []}
        ib.sec_uids = {}
        ib.my_names = ("雨雨",)
        ib.feed = mock.Mock()
        return ib

    def _msg(self, text, me=False, quote=None, sender=None):
        m = mock.Mock()

        def ev(js, *a):
            if "closest(sel)" in js:
                return me
            if "QUOTE" in js or "isQ" in js and "img" in js:
                return quote
            if "columnBox" in js:
                return sender
            return None
        m.evaluate.side_effect = ev
        m.locator.side_effect = lambda sel: mock.Mock(**{"count.return_value": 1 if "MessageItemText" in sel else 0,
                                                         "first.count.return_value": 0})
        m._text = text
        return m

    def test_read_chat_understands_quoted_sticker_and_card(self):
        ib = self._inbox()
        card_msg = self._msg("猫咪日记", sender={"name": "小明", "ids": ["MS4wLjABAAAAxm"]})
        card_msg.locator.side_effect = lambda sel: mock.Mock(**{"count.return_value": 0, "first.count.return_value": 0})
        msgs = [
            self._msg("哈哈这个表情 [图片]", quote={"text": "[图片]", "img": "https://p.example/s.webp", "card": False, "vid": ""},
                      sender={"name": "小红", "ids": ["MS4wLjABAAAAxh"]}),
            self._msg("@雨雨 这个讲得对吗", quote={"text": "[视频] 猫咪日记", "img": "", "card": True, "vid": "7311111111111111111"},
                      sender={"name": "小明", "ids": ["MS4wLjABAAAAxm"]}),
        ]
        ib.b.find_all.return_value = list(reversed(msgs))                 # 页面上新的在前
        ib.b.text_of.side_effect = lambda m, n: m._text
        ib._classify = mock.Mock(return_value=("text", ""))
        ib._dump_once = mock.Mock()
        got = ib._read_chat(8, group=True)
        self.assertEqual(got[0]["quote_img"], "https://p.example/s.webp")
        self.assertEqual(got[0]["text"], "哈哈这个表情")
        self.assertEqual(got[1]["quote_url"], "https://www.douyin.com/video/7311111111111111111")
        self.assertEqual((got[0]["sender"], got[1]["sender"]), ("小红", "小明"))
        self.assertEqual(got[1]["sender_uid"], "MS4wLjABAAAAxm")
        self.assertEqual(ib.quoted_video(got)["url"], "https://www.douyin.com/video/7311111111111111111")

    def test_quoted_card_without_id_matches_the_earlier_card(self):
        ib = self._inbox()
        ib._dump_once = mock.Mock()
        item = {"quote": "[视频] 猫咪日记"}
        ib._quote_extras(item, {"text": "[视频] 猫咪日记", "img": "", "card": True, "vid": ""},
                         [{"kind": "share", "text": "猫咪日记", "url": "https://www.douyin.com/video/9"}])
        self.assertEqual(item["quote_url"], "https://www.douyin.com/video/9")

    def test_unread_dms_skip_groups_and_watch_quoted_video(self):
        ib = self._inbox()
        ib.dup_names = set()
        ib.known_groups = set()
        ib.open_dm_panel = mock.Mock(return_value=True)
        ib._back_to_list = mock.Mock(return_value=True)
        ib.conv_names = mock.Mock(return_value=[])
        group_row, dm_row = mock.Mock(), mock.Mock()
        group_row.evaluate.return_value = {"types": ["2"], "group": False, "members": 0, "gid": "", "ids": [], "mark": False}
        dm_row.evaluate.return_value = {"types": ["1"], "group": False, "members": 0, "gid": "", "ids": [], "mark": False}
        ib.b.find_all.return_value = [group_row, dm_row]
        ib.b.text_of.return_value = "[有人@我] 小明：@雨雨"
        ib._has_unread = mock.Mock(return_value=True)
        ib._conv_user = mock.Mock(side_effect=lambda c: "相亲相爱一家人" if c is group_row else "小鹿")
        ib._conv_avatar = mock.Mock(return_value="")
        ib._open_conv = mock.Mock(return_value=True)
        ib.peer_uid = mock.Mock(return_value="")
        ib.b.known_user.return_value = None
        ib._read_chat = mock.Mock(return_value=[
            {"from_me": True, "kind": "text", "text": "早", "url": "", "el": None},
            {"from_me": False, "kind": "text", "text": "这个讲得对吗", "url": "", "el": None, "quote": "[视频] 科普",
             "quote_card": True, "quote_url": "https://www.douyin.com/video/77"}])
        with mock.patch("app.douyin.inbox.react_values", return_value=[]):
            got = ib.fetch_unread_dms()
        self.assertEqual([g["name"] for g in ib.group_rows], ["相亲相爱一家人"])
        self.assertTrue(ib.group_rows[0]["at_me"])
        self.assertEqual([x["user"] for x in got], ["小鹿"])
        self.assertEqual(got[0]["shares"][0]["url"], "https://www.douyin.com/video/77")
        self.assertTrue(got[0]["shares"][0]["quoted"])
        self.assertFalse(got[0]["need_share"])
        self.assertIn("一个视频", got[0]["text"])

    def test_chat_with_several_people_is_a_group(self):
        ib = self._inbox()
        a, b_ = mock.Mock(), mock.Mock()
        ib._sender_of = mock.Mock(side_effect=lambda el: ("小明", "u1") if el is a else ("小红", "u2"))
        self.assertTrue(ib._chat_is_group([{"from_me": False, "el": a}, {"from_me": False, "el": b_}]))
        ib._sender_of = mock.Mock(return_value=("小明", "u1"))
        self.assertFalse(ib._chat_is_group([{"from_me": False, "el": a}, {"from_me": False, "el": b_}]))

    def test_page_scripts_run_in_a_real_browser(self):
        try:
            pw, br = _launch()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"没有可用的浏览器：{e}")
        from app.douyin.inbox import GROUP_PROBE_JS, GROUP_SENDER_JS, QUOTE_MEDIA_JS
        try:
            page = br.new_page()
            page.set_content("""
              <div class="conversationConversationItemwrapper" id="row"><div class="GroupAvatarbox"></div>相亲相爱</div>
              <div class="conversationConversationItemwrapper" id="dm">小鹿</div>
              <div class="messageMessageBoxmessageBox"><div data-apm-action="个人页卡片"><img src="https://p/aweme-avatar/a.webp"></div>
                <div class="MessageBoxContentcolumnBox"><div class="MessageBoxContentnickName">小明</div>
                  <div class="MessageBoxContentrowBox"><div data-e2e="msg-item-content" id="m1">
                    <div class="MessageItemTextcontainer">这个讲得对吗</div>
                    <div class="MessageItemReferquoteBox">[视频] 猫咪日记<img src="https://p/cover.jpg" width="80"></div>
                  </div></div></div></div>""")
            g = page.locator("#row").evaluate(GROUP_PROBE_JS, ["[class*='GroupAvatar']"])
            d = page.locator("#dm").evaluate(GROUP_PROBE_JS, ["[class*='GroupAvatar']"])
            q = page.locator("#m1").evaluate(QUOTE_MEDIA_JS)
            who = page.locator("#m1").evaluate(GROUP_SENDER_JS)
        finally:
            br.close()
            pw.stop()
        self.assertTrue(g["mark"])
        self.assertFalse(d["mark"])
        self.assertIn("猫咪日记", q["text"])
        self.assertEqual(q["img"], "https://p/cover.jpg")
        self.assertTrue(q["card"])
        self.assertEqual(who["name"], "小明")


# ---------- 群聊记录、记忆 ----------
class GroupStoreTests(unittest.TestCase):
    def test_only_new_lines_are_saved(self):
        db = make_db()
        w1 = [{"sender": "小明", "content": "在吗"}, {"sender": "小红", "content": "在"}, {"sender": "小明", "content": "哈哈"}]
        self.assertEqual(len(db.save_group_window("家人群", w1)), 3)
        w2 = w1[1:] + [{"sender": "小明", "content": "哈哈"}, {"sender": "", "role": "me", "content": "我也在"}]
        new = db.save_group_window("家人群", w2)
        self.assertEqual([x["content"] for x in new], ["哈哈", "我也在"])           # 第二句“哈哈”是新说的
        self.assertEqual(db.save_group_window("家人群", w2), [])
        self.assertEqual(len(db.group_lines("家人群")), 5)
        self.assertEqual(db.group_names(), ["家人群"])
        # 一屏的开头和记录接不上（中间夹了一条撤回）：从最后接上的地方往后算新的
        w3 = [{"sender": "小红", "content": "撤回了一条消息"}, {"sender": "小明", "content": "哈哈"},
              {"sender": "", "content": "我也在"}, {"sender": "小红", "content": "晚安"}]
        self.assertEqual([x["content"] for x in db.save_group_window("家人群", w3)], ["晚安"])

    def test_group_memory_is_shared_with_dm_and_comments(self):
        from app.agent.memory import Memory
        db = make_db()
        mem = Memory(db)
        rows = db.save_group_window("家人群", [{"sender": "小明", "role": "friend", "content": "周末去爬山吗"},
                                              {"sender": "小明", "role": "friend", "content": "带上相机"}])
        self.assertEqual(mem.remember_group("家人群", rows, interests=["爬山"]), 0)   # 先攒着，攒够一批再挑
        self.assertEqual(mem.remember_group("家人群", [], interests=["爬山"], flush=True), 1)  # 她感兴趣的才记
        got = db.query("SELECT * FROM memories WHERE kind='group'")
        self.assertEqual(len(got), 1)
        self.assertIn("爬山", got[0]["summary"])
        self.assertEqual(got[0]["person"], "小明")
        self.assertIn("在群「家人群」里 TA 说：周末去爬山吗", mem.dm_context("小明", "爬山"))   # 最近群里的原话（同一个人）
        self.assertIn("爬山", mem.comment_context("小明", "爬山"))
        ctx = mem.group_context("别的群", "小明", "爬山的事定了吗")
        self.assertIn("周末去爬山吗", ctx)


# ---------- 群里被 @ 了才回 ----------
class GroupReplyTests(unittest.TestCase):
    def _agent(self):
        from app.agent.runner import Agent
        db = make_db()
        a = Agent(db)
        a.brain.reply_group = mock.Mock(return_value=types.SimpleNamespace(ok=True, text="在呢～\n看过啦", parts=["在呢～", "看过啦"],
                                                                         cost=0.0, tokens=0, reason=""))
        a.learner = mock.Mock()
        return a, db

    def _inbox(self, msgs, at_me=False):
        ib = mock.Mock()
        ib.group_rows = [{"name": "家人群", "unread": True, "preview": "", "at_me": at_me}]
        ib.fetch_groups.return_value = [{"group": "家人群", "msgs": msgs, "at_me_preview": at_me}]
        ib.reply_group.return_value = True
        ib.last_reply_note = ""
        ib.fetch_image.return_value = None
        ib.quoted_video.return_value = None
        return ib

    @staticmethod
    def _m(sender, text, me=False, uid=""):
        return {"from_me": me, "kind": "text", "text": text, "url": "", "el": None, "sender": "" if me else sender,
                "sender_uid": uid}

    def test_reads_everything_but_replies_only_when_at(self):
        a, db = self._agent()
        ib = self._inbox([self._m("小明", "今天吃啥"), self._m("小红", "@雨雨 你推荐一个"), self._m("小明", "我也想知道")])
        n = a._process_groups(ib, db.rules())
        self.assertEqual(n, 1)
        self.assertEqual(len(db.group_lines("家人群")), 5)                      # 三句 + 她回的两句
        ib.reply_group.assert_any_call("家人群", "在呢～", at="小红")
        ib.reply_group.assert_any_call("家人群", "看过啦", at="")
        args = a.brain.reply_group.call_args
        self.assertEqual((args.args[0], args.args[1], args.args[2]), ("家人群", "小红", "stranger"))
        row = db.query("SELECT status, kind FROM messages")[0]
        self.assertEqual((row["status"], row["kind"]), ("replied", "group"))
        # 再看一次：没有新的 @，不再回
        ib.reply_group.reset_mock()
        self.assertEqual(a._process_groups(ib, db.rules()), 0)
        ib.reply_group.assert_not_called()

    def test_muted_group_and_switch_off(self):
        a, db = self._agent()
        ib = self._inbox([self._m("小红", "@雨雨 在吗")])
        db.set_group_muted("家人群", True)
        self.assertEqual(a._process_groups(ib, db.rules()), 0)
        self.assertEqual(len(db.group_lines("家人群")), 1)                      # 照样记着
        rules = dict(db.rules(), group_enabled=False)
        self.assertEqual(a._process_groups(ib, rules), 0)

    def test_owner_and_friend_roles(self):
        a, db = self._agent()
        db.save_friend("MS4wLjABAAAAown", {"nickname": "雨.", "mutual": True})
        db.save_owners([{"name": "雨.", "call": "爸爸", "enabled": True}])
        db.save_friend("MS4wLjABAAAAfri", {"nickname": "老王", "mutual": True})
        roles = {}
        self.assertEqual(a._group_role("雨.", "MS4wLjABAAAAown", roles), "owner")
        self.assertEqual(a._group_role("雨.", "MS4wLjABAAAAfake", roles), "stranger")     # 同名的人冒充不了主人
        self.assertEqual(a._group_role("老王", "", roles), "friend")
        self.assertEqual(a._group_role("路人", "MS4wLjABAAAAxx", roles), "stranger")

    def test_learns_her_group_nickname(self):
        a, db = self._agent()
        ib = self._inbox([self._m("小红", "@小雨同学 帮我看看")], at_me=True)
        self.assertEqual(a._process_groups(ib, db.rules()), 1)
        self.assertEqual(db.get_json("group_nicks", {}), {"家人群": "小雨同学"})
        self.assertIn("小雨同学", a._my_names(db.rules()))

    def test_reply_prompt_knows_roles_and_group_rules(self):
        from app.agent.brain import Brain
        db = make_db()
        br = Brain(db)
        br.router = mock.Mock()
        br.router.call.return_value = types.SimpleNamespace(text="在呢", cost=0.0, tokens=0)
        br._finalize = lambda inc, raw, cost, tok, **kw: types.SimpleNamespace(ok=True, text=raw, cost=cost, tokens=tok)
        br.reply_group("家人群", "小红", "friend", [{"sender": "小明", "role": "stranger", "content": "今天吃啥"},
                                                {"sender": "", "role": "me", "content": "我也饿了"}], "@雨雨 推荐一个")
        prompt = br.router.call.call_args.args[2]
        for w in ("群聊「家人群」", "互关好友「小红」", "小明（陌生人）：今天吃啥", "你：我也饿了", "只回 @ 你的这个人", "如实说你是 AI"):
            self.assertIn(w, prompt)


# ---------- 主人一句话让她用“其他功能” ----------
class OwnerToolTests(unittest.TestCase):
    def test_tool_commands_start_jobs_and_report_later(self):
        from app.agent.commands import Ctx, OwnerCommands, job_report
        agent = mock.Mock(current={})
        jobs = mock.Mock()
        jobs.start_one.return_value = {"id": "abc"}
        agent.tool_jobs.return_value = jobs
        oc = OwnerCommands(agent)
        ctx = Ctx(owner={"name": "雨."}, name="雨.", call="爸爸", mid=1, request="下载下来",
                  shares=[{"url": "https://www.douyin.com/video/7311111111111111111", "quoted": True}],
                  rules={"owner_cmd_allow": ["tools"]})
        ok, msg = oc.run_tool(None, "download_video", {"video": "shared"}, ctx)
        self.assertTrue(ok)
        self.assertIn("做完了会私信告诉主人", msg)
        kind, target, opts = jobs.start_one.call_args.args
        self.assertEqual((kind, target), ("video", "https://www.douyin.com/video/7311111111111111111"))
        done = jobs.start_one.call_args.kwargs["on_done"]
        done({"status": "done", "title": "猫咪", "files": ["D:\\下载\\视频\\猫咪.mp4"], "note": "原画质"})
        to, text = agent.tell_owner_later.call_args.args
        self.assertEqual(to, "雨.")
        self.assertIn("D:\\下载\\视频\\猫咪.mp4", text)
        ctx.request = "用知性女声 1.2倍速、音量80%配个音"
        oc.run_tool(None, "voiceover", {"video": "shared", "voice": "知性女声", "speed": "1.2倍", "volume": "80%"}, ctx)
        self.assertEqual(jobs.start_one.call_args.args[2]["voice"], "知性女声")
        self.assertEqual((jobs.start_one.call_args.args[2]["speed"], jobs.start_one.call_args.args[2]["volume"]), (1.2, 80.0))
        oc.run_tool(None, "cut_video", {"source": "latest", "how": "剪个精华", "tighten": True}, ctx)
        self.assertEqual(jobs.start_one.call_args.args[:2], ("make", "latest"))   # 剪视频、配音都并成“出成片”（走 MCP）
        self.assertEqual(jobs.start_one.call_args.args[2]["mode"], "cut")
        self.assertTrue(jobs.start_one.call_args.args[2]["tighten"])
        ok, msg = oc.run_tool(None, "export_text", {"video": "shared", "rewrite": True},
                              Ctx(owner={"name": "雨."}, name="雨.", call="", mid=1, request="", rules={"owner_cmd_allow": []}))
        self.assertFalse(ok)                                                          # 没开这个权限
        self.assertIn("没成功", job_report({"status": "failed", "error": "网络连不上"}, "下载无水印视频"))

    def test_rewrite_follows_the_owners_words(self):
        from app.agent.commands import wants_rewrite
        for t, want in (("导出文案改写一下，用知性女声配个音", True), ("文案改一下再配音", True), ("洗个稿配音", True),
                        ("改成自己的话再配", True), ("把这个视频配个音", None), ("帮我导出文案", None),
                        ("不用改写，直接配音", False), ("用原文配音", False), ("别改了，照着读", False),
                        ("[引用了：改写后的文案] 配个音", None)):
            self.assertEqual(wants_rewrite(t), want, t)

    def test_voiceover_and_export_use_the_owners_words(self):
        from app.agent.commands import Ctx, OwnerCommands
        agent = mock.Mock(current={})
        jobs = mock.Mock()
        jobs.start_one.return_value = {"id": "abc"}
        agent.tool_jobs.return_value = jobs
        oc = OwnerCommands(agent)
        share = [{"url": "https://www.douyin.com/video/7311111111111111111"}]

        def run(tool, request, args=None):
            ctx = Ctx(owner={"name": "雨."}, name="雨.", call="爸爸", mid=1, request=request, shares=share,
                      rules={"owner_cmd_allow": ["tools", "search"]})
            ok, msg = oc.run_tool(None, tool, {"video": "shared", **(args or {})}, ctx)
            return ok, msg, (jobs.start_one.call_args.args[2] if ok else None)
        _ok, _m, o = run("voiceover", "用知性女声配个音", {"rewrite": True})      # 模型写了 rewrite 也不算：主人没说
        self.assertIs(o["rewrite"], False)
        _ok, _m, o = run("voiceover", "改写一下，配个音", {"how": "活泼点"})
        self.assertIs(o["rewrite"], True)
        self.assertEqual(o["how"], "活泼点")
        _ok, _m, o = run("export_text", "导出文案")
        self.assertNotIn("rewrite", o)                                              # 没提：按软件里设好的
        _ok, _m, o = run("export_text", "导出文案，不用改写", {"how": "活泼点"})
        self.assertEqual(o, {"rewrite": False, "reuse": True})
        _ok, _m, o = run("export_text", "导出文案改写一下")
        self.assertIs(o["rewrite"], True)
        ok, msg, _o = run("watch_video", "导出文案配个音")
        self.assertFalse(ok)
        self.assertIn("不用打开看", msg)
        agent._ensure_browser.assert_not_called()                                  # 没开浏览器去看

    def test_voice_speed_volume_from_one_sentence(self):
        from app.agent.commands import voice_opts
        known = ["知性女声", "温柔淑女", "解说小帅", "小姐姐"]
        cases = [
            ("导出文案改写一下，用知性女声 1.2 倍速、音量 80 配个音", {}, {"voice": "知性女声", "speed": 1.2, "volume": 80.0}),
            ("用解说小帅配音，语速1.5，音量调到120%", {}, {"voice": "解说小帅", "speed": 1.5, "volume": 120.0}),
            ("配个音，一点二倍速，音量八十", {}, {"speed": 1.2, "volume": 80.0}),
            ("用「甜美悦悦」的音色配，慢一点", {}, {"voice": "甜美悦悦", "speed": 0.85}),
            ("用萌娃的声音配个音，百分之九十的音量", {}, {"voice": "萌娃", "volume": 90.0}),
            ("配音读快一点，声音小一点", {}, {"speed": 1.2, "volume": 70.0}),
            ("快点帮我配个音", {}, {}),                                                  # “快点”是催她，不是语速
            ("配个音", {"voice": "知性女声", "speed": "1.2倍速", "volume": 80}, {}),     # 主人没说：模型写的不算
            ("用温柔一点的女声配音", {"voice": "温柔淑女"}, {"voice": "温柔淑女"}),     # 模型从见过的音色里挑了真名字
            ("2倍速配个音", {"speed": "1.5"}, {"speed": 2.0}),                            # 主人原话优先
        ]
        for text, model, want in cases:
            self.assertEqual(voice_opts(text, known, model), want, text)
        got = voice_opts("音色换成小姐姐，5倍速", known)
        self.assertEqual((got["voice"], got["speed"]), ("小姐姐", 3.0))
        self.assertIn("0.5～3 倍", got["clamped"])

    def test_voiceover_command_passes_what_the_owner_said(self):
        from app.agent.commands import Ctx, OwnerCommands, _num
        agent = mock.Mock(current={})
        jobs = mock.Mock()
        jobs.start_one.return_value = {"id": "abc"}
        jobs.settings.return_value = {"jy_voice": "知性女声", "jy_speed": 1.0, "jy_volume": 100, "jy_voices": ["解说小帅"]}
        jobs.list.return_value = []
        agent.tool_jobs.return_value = jobs
        agent.db, agent.memory = make_db(), None
        oc = OwnerCommands(agent)
        ctx = Ctx(owner={"name": "雨."}, name="雨.", call="爸爸", mid=1, request="用解说小帅，1.3倍速，音量 60 配个音",
                  shares=[{"url": "https://www.douyin.com/video/7311111111111111111"}], rules={"owner_cmd_allow": ["tools"]})
        ok, msg = oc.run_tool(None, "voiceover", {"video": "shared", "voice": "知性女声"}, ctx)
        self.assertTrue(ok)
        o = jobs.start_one.call_args.args[2]
        self.assertEqual((o["voice"], o["speed"], o["volume"]), ("解说小帅", 1.3, 60.0))
        self.assertIn("音色 解说小帅、1.3 倍速、音量 60%", msg)
        ctx.request = "配个音"
        oc.run_tool(None, "voiceover", {"video": "shared"}, ctx)
        o = jobs.start_one.call_args.args[2]
        self.assertEqual((o.get("voice"), o.get("speed"), o.get("volume")), (None, None, None))   # 没说：用设置里的
        self.assertIn("解说小帅", oc.prompt(ctx))                                            # 模型知道剪映里有哪些音色
        self.assertEqual((_num("1.2倍速"), _num("80%"), _num("八十"), _num(True), _num(0)), (1.2, 80.0, 80.0, None, None))

    def test_same_command_twice_runs_once(self):
        """2026-11-22：主人连着发了两遍同样的配音命令，她做了两次。同一个视频、同样的要求只做一次。"""
        from app.agent.commands import Ctx, OwnerCommands
        agent = mock.Mock(current={})
        jobs = mock.Mock()
        jobs.start_one.return_value = {"id": "abc"}
        jobs.settings.return_value = {}
        jobs.list.return_value = []
        agent.tool_jobs.return_value = jobs
        agent.db, agent.memory = make_db(), None
        oc = OwnerCommands(agent)
        ctx = Ctx(owner={"name": "雨."}, name="雨.", call="爸爸", mid=1, request="改写一下，用小女孩 1.4 倍速配个音",
                  shares=[{"url": "https://www.douyin.com/video/7706898514713873704"}], rules={"owner_cmd_allow": ["tools"]})
        args = {"video": "shared", "voice": "小女孩", "speed": 1.4}
        ok1, _ = oc.run_tool(None, "voiceover", args, ctx)
        ok2, msg2 = oc.run_tool(None, "voiceover", args, ctx)
        self.assertTrue(ok1 and ok2)
        self.assertEqual(jobs.start_one.call_count, 1)
        self.assertIn("不用再做一次", msg2)
        ctx.request = "改写一下，用小女孩 1.2 倍速配个音"                            # 要求不一样：照做
        oc.run_tool(None, "voiceover", {"video": "shared", "voice": "小女孩", "speed": 1.2}, ctx)
        self.assertEqual(jobs.start_one.call_count, 2)
        oc.run_tool(None, "download_video", {"video": "shared"}, ctx)                 # 别的事：照做
        self.assertEqual(jobs.start_one.call_count, 3)

    def test_link_in_the_message_counts_as_the_given_video(self):
        from app.agent.commands import given_videos, tools_only
        got = given_videos({"shares": []}, "帮我下载 7.43 复制打开抖音 https://v.douyin.com/AbCd123/ 复制此链接")
        self.assertEqual(got[0]["url"], "https://v.douyin.com/AbCd123/")
        card = [{"url": "https://www.douyin.com/video/1", "title": "猫"}]
        self.assertEqual(given_videos({"shares": card}, "https://v.douyin.com/x/"), card)   # 有卡片用卡片
        self.assertEqual(given_videos({"shares": []}, "D:\\素材\\a.mp4 剪一下"), [])
        self.assertTrue(tools_only("[分享了一个视频] 下载下来"))
        self.assertFalse(tools_only("这个视频讲了什么？顺便导出文案"))

    def test_command_words_and_permission(self):
        from app.agent.commands import PERMS, looks_like_command
        self.assertIn("tools", PERMS)
        for t in ("这个视频下载下来", "导出文案改写一下", "用知性女声配个音", "把D盘素材剪一下"):
            self.assertTrue(looks_like_command(t), t)

    def test_start_one_calls_back_when_done(self):
        from app.tools.jobs import ToolJobs
        db = make_db()
        db.set_json("tools", {"dir": tempfile.mkdtemp()})
        tj = ToolJobs(db)
        seen = []
        with mock.patch("app.edit.cut.run_cut_job", side_effect=lambda t, j: setattr(j, "note", "剪好了")):
            v = tj.start_one("cut", "latest", {"how": "精华"}, on_done=lambda job: seen.append((job.status, job.note)))
            tj.pool.shutdown(wait=True)
        self.assertEqual(v["kind"], "cut")
        self.assertEqual(seen, [("done", "剪好了")])
        with self.assertRaises(ValueError):
            tj.start_one("voiceover", "没有地址")

    def test_existing_rules_get_tools_permission_once(self):
        from app.agent.runner import Agent
        db = make_db()
        db.set_json("rules", {"owner_cmd_allow": ["dm", "share"]})
        Agent(db)
        self.assertEqual(db.rules()["owner_cmd_allow"], ["dm", "share", "tools"])
        db.set_json("rules", {"owner_cmd_allow": ["dm"]})                             # 之后你取消了，就不再加回来
        Agent(db)
        self.assertEqual(db.rules()["owner_cmd_allow"], ["dm"])


# ---------- 剪视频 ----------
def _words(text, start, step=0.25, gaps=None):
    out, t = [], start
    for i, ch in enumerate(text):
        t += (gaps or {}).get(i, 0)
        out.append({"start": t, "end": t + step, "word": ch})
        t += step
    return out


class CutTests(unittest.TestCase):
    def test_tighten_cuts_long_pauses_and_keeps_order(self):
        from app.edit.cut import keep_ranges, sentence_list, timeline
        w = _words("大家好今天讲剪辑", 1.0, gaps={4: 1.5})              # “今天”和“讲”之间停了 1.5 秒
        sents = sentence_list([(Path("a.mp4"), [{"start": 1.0, "end": w[-1]["end"], "text": "大家好今天讲剪辑", "words": w},
                                                {"start": 8.0, "end": 9.0, "text": "说错了", "words": _words("说错了", 8.0)},
                                                {"start": 10.0, "end": 11.0, "text": "第二点", "words": _words("第二点", 10.0)}])])
        r = keep_ranges(sents, [1, 3], tighten=True, durations={"a.mp4": 20.0})
        self.assertEqual(len(r), 3)                                     # 第一句被停顿切成两段，第二句（说错了）没留
        self.assertLess(r[0]["end"], r[1]["start"])
        clips, subs = timeline(r)
        self.assertAlmostEqual(sum(c["dur"] for c in clips), sum(x["end"] - x["start"] for x in r))
        self.assertEqual([c["at"] for c in clips], sorted(c["at"] for c in clips))
        for a, b in zip(subs, subs[1:]):
            self.assertLessEqual(a["at"] + a["dur"], b["at"] + 1e-6)     # 字幕不叠在一起
        self.assertIn("第二点", "".join(s["text"] for s in subs))
        self.assertNotIn("说错了", "".join(s["text"] for s in subs))

    def test_plain_cut_merges_close_sentences(self):
        from app.edit.cut import keep_ranges, sentence_list
        sents = sentence_list([(Path("a.mp4"), [{"start": 0.5, "end": 2.0, "text": "一", "words": []},
                                                {"start": 2.4, "end": 4.0, "text": "二", "words": []},
                                                {"start": 9.0, "end": 10.0, "text": "三", "words": []}])])
        r = keep_ranges(sents, [1, 2, 3], tighten=False, durations={"a.mp4": 12.0})
        self.assertEqual(len(r), 2)
        self.assertEqual(len(r[0]["parts"]), 2)

    def test_parse_plan_and_prompt(self):
        from app.edit.cut import parse_plan, plan_prompt, sentence_list
        p = parse_plan('好的 {"keep": [3, 1, "2", 99, 1], "title": "精华", "note": "留了重点"}', 3)
        self.assertEqual(p, {"keep": [1, 2, 3], "title": "精华", "note": "留了重点"})
        self.assertEqual(parse_plan("不会", 3)["keep"], [])
        sents = sentence_list([(Path("a.mp4"), [{"start": 0, "end": 1, "text": "你好"}])])
        txt = plan_prompt(sents, "", True, 0, 60, [Path("a.mp4")])
        self.assertIn("[1] 00:00.0-00:01.0 你好", txt)
        self.assertIn("口播精剪", txt)

    def test_sources(self):
        from app.edit.cut import resolve_sources
        d = Path(tempfile.mkdtemp())
        for n in ("2.mp4", "10.mp4", "1.mp4", "说明.txt"):
            (d / n).write_bytes(b"x")
        self.assertEqual([p.name for p in resolve_sources(str(d))], ["1.mp4", "2.mp4", "10.mp4"])
        self.assertEqual(resolve_sources("latest", str(d))[0].suffix, ".mp4")
        self.assertEqual(len(resolve_sources(f"{d / '1.mp4'}|{d / '2.mp4'}")), 2)
        with self.assertRaises(ValueError):
            resolve_sources(str(d / "说明.txt"))
        with self.assertRaises(ValueError):
            resolve_sources("D:/没有这个/x.mp4")

    def test_run_cut_job_builds_a_jianying_draft(self):
        from app.edit import cut
        from app.tools.jobs import Job
        drafts = Path(tempfile.mkdtemp())
        src = Path(tempfile.mkdtemp()) / "口播.mp4"
        src.write_bytes(b"x")
        jy, patch = fake_jy()
        words = _words("今天说三件事", 0.5)
        segs = [{"start": 0.5, "end": 2.0, "text": "今天说三件事", "words": words},
                {"start": 3.0, "end": 4.0, "text": "嗯那个", "words": _words("嗯那个", 3.0)}]
        tools = mock.Mock()
        tools.out_dir.return_value = Path(tempfile.mkdtemp())
        tools.agent.brain.router.call.return_value = types.SimpleNamespace(text='{"keep": [1], "title": "三件事", "note": "去掉了语气词"}', cost=0)
        job = Job("cut", str(src), {"jy_drafts": str(drafts), "how": "口播精剪", "subtitles": True})
        with patch, mock.patch("app.edit.jianying.probe", return_value={"duration": 6.0, "width": 1080, "height": 1920, "audio": True}), \
                mock.patch("app.agent.listen.Listener.prepare", return_value="MODEL"), \
                mock.patch("app.tools.asr.transcribe_words", return_value=(segs, 6.0)):
            cut.run_cut_job(tools, job)
        s = jy.scripts[0]
        self.assertTrue(s.saved)
        self.assertTrue(s.name.startswith("她剪的 三件事"))
        self.assertEqual((s.w, s.h), (1080, 1920))
        kinds = [seg.kind for _t, seg in s.segs]
        self.assertIn("video", kinds)
        self.assertIn("text", kinds)
        vid = next(seg for _t, seg in s.segs if seg.kind == "video")
        self.assertEqual(vid.material, str(src))
        self.assertIn("source_timerange", vid.kw)
        self.assertIn("口播精剪", tools.agent.brain.router.call.call_args.args[2])
        self.assertIn("去掉了语气词", job.note)
        self.assertEqual(job.files, [str(drafts / s.name)])

    def test_silent_video_goes_in_whole(self):
        from app.edit import cut
        from app.tools.jobs import Job
        drafts = Path(tempfile.mkdtemp())
        src = Path(tempfile.mkdtemp()) / "风景.mp4"
        src.write_bytes(b"x")
        jy, patch = fake_jy()
        tools = mock.Mock()
        tools.out_dir.return_value = Path(tempfile.mkdtemp())
        job = Job("cut", str(src), {"jy_drafts": str(drafts), "how": "剪精华"})
        with patch, mock.patch("app.edit.jianying.probe", return_value={"duration": 12.0, "width": 1920, "height": 1080, "audio": False}):
            cut.run_cut_job(tools, job)
        self.assertIn("没有人说话", job.warning)
        segs = jy.scripts[0].segs
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0][1].target_timerange.duration, 12_000_000)


# ---------- 文案配音 ----------
def export_tools(meta, segs, source, settings=None):
    """假的 ToolJobs：导出文案用真的 _transcript（真的写出 .txt），视频文字用给定的。"""
    from app.tools.jobs import ToolJobs
    tools = mock.Mock()
    out = Path(tempfile.mkdtemp())

    def out_dir(sub):
        d = out / sub
        d.mkdir(parents=True, exist_ok=True)
        return d
    tools.out_dir.side_effect = out_dir
    tools.transcript_of.return_value = (meta, segs, source)
    tools.settings.return_value = dict(settings or {"rewrite": False})
    tools._transcript.side_effect = lambda job: ToolJobs._transcript(tools, job)
    tools._reuse_export.side_effect = lambda job: ToolJobs._reuse_export(tools, job)
    tools.find_exports.side_effect = lambda job: ToolJobs.find_exports(tools, job)
    tools.export_text.side_effect = lambda job: ToolJobs.export_text(tools, job)
    return tools, out


REWRITTEN = {"body": "猫咪每天要睡十六个小时。\n它们特别爱干净。", "titles": ["猫为什么这么能睡"], "tags": ["#猫"],
             "check": {"original_chars": 15, "chars": 18, "ratio": 1.0, "copied": []}}


class VoiceoverTests(unittest.TestCase):
    def _script_texts(self, opts, settings=None, rewritten=REWRITTEN):
        """跑到“在剪映里点文本朗读”那一步就停（剪映要先登录），看配音稿草稿里放了哪些字幕、导出了什么文件。"""
        from app.edit import jy_auto, voiceover
        from app.edit.jianying import JianyingError
        from app.tools.jobs import Job
        drafts = Path(tempfile.mkdtemp())
        jy, patch = fake_jy()
        tools, out = export_tools({"title": "猫咪冷知识", "desc": "猫的冷知识", "id": "73"},
                                  [{"start": 0, "end": 3, "text": "猫一天睡十六个小时。它们很爱干净。"}], "本机语音识别", settings)
        job = Job("voiceover", "https://www.douyin.com/video/73", {"jy_drafts": str(drafts), **opts})
        rw = mock.patch("app.tools.rewrite.rewrite", return_value=rewritten) if rewritten is not None else \
            mock.patch("app.tools.rewrite.rewrite", side_effect=RuntimeError("模型连不上"))
        with patch, rw as fake_rw, mock.patch("app.edit.jy_auto.read_aloud", side_effect=jy_auto.AutoError("剪映要先登录")):
            with self.assertRaises(JianyingError):
                voiceover.run_voiceover_job(tools, job)
        texts = [seg.material for _t, seg in jy.scripts[0].segs if seg.kind == "text"]
        txt = out / "文案" / "猫咪冷知识 [73].txt"
        return texts, txt, fake_rw, job

    def test_reads_the_exported_txt_original_when_not_asked(self):
        texts, txt, fake_rw, job = self._script_texts({"rewrite": False})
        self.assertTrue(txt.exists())                                       # 和“导出视频文案”一样导出到“文案”文件夹
        self.assertIn("———— 视频里说的话（原文）————", txt.read_text(encoding="utf-8-sig"))
        self.assertEqual(texts, ["猫一天睡十六个小时。", "它们很爱干净。"])
        fake_rw.assert_not_called()

    def test_typos_are_fixed_before_voicing(self):
        """2026-11-22：草稿里有语音转写的同音错别字。配音前一定先让大模型改错字（不增删内容）。"""
        with mock.patch("app.tools.jobs.polish", side_effect=lambda t, agent: t.replace("十六", "16")) as pol:
            texts, txt, fake_rw, job = self._script_texts({"rewrite": False})
        pol.assert_called_once()
        self.assertEqual(texts, ["猫一天睡16个小时。", "它们很爱干净。"])
        self.assertIn("16", txt.read_text(encoding="utf-8-sig"))                   # 导出的文案里也是改好的

    def test_reads_the_rewritten_text_when_asked(self):
        texts, txt, fake_rw, job = self._script_texts({"rewrite": True, "how": "语气活泼一点"})
        self.assertIn("改写后的文案", txt.read_text(encoding="utf-8-sig"))
        self.assertEqual(texts, ["猫咪每天要睡十六个小时。", "它们特别爱干净。"])     # 只读正文：标题、话题、检查结果都不读
        self.assertEqual(fake_rw.call_args.kwargs["extra"], "语气活泼一点")

    def test_follows_the_export_settings_but_reads_original(self):
        # 软件里“导出视频文案”勾着改写：导出的文件照样带改写稿，可主人没说改写，配音还是用原文
        texts, txt, fake_rw, job = self._script_texts({"rewrite": False}, settings={"rewrite": True})
        fake_rw.assert_called_once()
        self.assertIn("改写后的文案", txt.read_text(encoding="utf-8-sig"))
        self.assertEqual(texts, ["猫一天睡十六个小时。", "它们很爱干净。"])

    def test_rewrite_failed_uses_original_and_says_so(self):
        texts, txt, fake_rw, job = self._script_texts({"rewrite": True}, rewritten=None)
        self.assertEqual(texts, ["猫一天睡十六个小时。", "它们很爱干净。"])
        self.assertIn("这次用原文配的音", job.warning)

    def test_remembers_voices_and_says_which_one_was_used(self):
        from app.edit import voiceover
        from app.tools.jobs import Job
        drafts = Path(tempfile.mkdtemp())
        clip = Path(tempfile.mkdtemp()) / "0.wav"
        clip.write_bytes(b"A")
        jy, patch = fake_jy()
        tools, out = export_tools({"title": "猫"}, [{"start": 0, "end": 1, "text": "猫很爱干净。"}], "字幕",
                                  settings={"rewrite": False, "jy_voices": ["小姐姐"]})

        def read_aloud(*a, info=None, **k):
            info.update(voice="知性女声", voices=["小姐姐", "知性女声"])
            return [clip]
        job = Job("voiceover", "https://www.douyin.com/video/1", {"jy_drafts": str(drafts), "voice": "知性女生"})
        with patch, mock.patch("app.edit.jy_auto.read_aloud", side_effect=read_aloud), \
                mock.patch("app.edit.jianying.probe", return_value={"duration": 1.0, "width": 0, "height": 0, "audio": True}), \
                mock.patch("app.tools.asr.transcribe", side_effect=RuntimeError("没装")):
            voiceover.run_voiceover_job(tools, job)
        tools.save_settings.assert_called_once_with({"jy_voices": ["小姐姐", "知性女声"]})
        self.assertIn("你说的「知性女生」剪映里叫「知性女声」", job.note)
        self.assertIn("音色 知性女声", job.note)

    def test_pauses_trimmed_and_misread_sentence_read_again(self):
        """生成的配音：去掉头尾空白、剪短句中长停顿；听着读错的那句让剪映再读一遍，用读对的那遍。"""
        from app.edit import voiceover
        from app.tools.jobs import Job
        drafts = Path(tempfile.mkdtemp())
        d = Path(tempfile.mkdtemp())
        c0, c1, c2 = d / "0.wav", d / "1.wav", d / "again.wav"
        for c in (c0, c1, c2):
            c.write_bytes(b"x")
        jy, patch = fake_jy()
        tools, out = export_tools({"title": "猫"}, [{"start": 0, "end": 3, "text": "猫一天睡十六个小时。它们很爱干净。"}], "字幕")
        heard = {str(c0): "猫一天睡十六个小时", str(c1): "他们狠哎赶紧", str(c2): "它们很爱干净"}
        sil = {str(c0): [(0.0, 0.4), (1.2, 1.9), (2.6, 3.0)], str(c1): [], str(c2): [(0.0, 0.2)]}
        reads = []

        def read_aloud(*a, info=None, **k):
            reads.append(a[1])
            return [c0, c1] if len(reads) == 1 else [c2]
        job = Job("voiceover", "https://www.douyin.com/video/1", {"jy_drafts": str(drafts)})
        with patch, mock.patch("app.edit.jy_auto.read_aloud", side_effect=read_aloud), \
                mock.patch("app.edit.jianying.probe", return_value={"duration": 3.0, "width": 0, "height": 0, "audio": True}), \
                mock.patch("app.edit.voiceover.silences", side_effect=lambda p: sil[str(p)]), \
                mock.patch("app.tools.asr.transcribe", side_effect=lambda p, *a, **k: ([{"text": heard[p]}], "zh")):
            voiceover.run_voiceover_job(tools, job)
        self.assertEqual(len(reads), 2)
        self.assertTrue(reads[1].startswith("她的重读"))                          # 只把读错的那句再读一遍
        final = jy.scripts[-1]
        audios = [seg for _t, seg in final.segs if seg.kind == "audio"]
        texts = [seg for _t, seg in final.segs if seg.kind == "text"]
        self.assertEqual(len(audios), 3)                                          # 第一句剪成两段（中间长停顿剪短了）
        self.assertEqual(audios[0].kw["source_timerange"].start, 350_000)         # 头上 0.4 秒空白去掉（留 0.05 秒）
        self.assertEqual(audios[0].kw["source_timerange"].duration, 910_000)        # 到 1.26 秒（留一点气口）
        self.assertEqual(audios[1].kw["source_timerange"].start, 1_840_000)       # 0.7 秒的停顿剪成 0.12 秒
        self.assertEqual(Path(audios[2].material).read_bytes(), b"x")
        self.assertTrue(Path(audios[2].material).name.startswith("02"))           # 第二句用的是重读的那遍
        self.assertEqual(texts[0].target_timerange.start, audios[0].target_timerange.start)
        self.assertEqual(texts[0].target_timerange.end, audios[1].target_timerange.end)   # 字幕盖住这一句的两段
        self.assertIn("去掉了", job.note)
        self.assertNotIn("可能读错", job.warning or "")

    def test_reuses_the_local_transcript_for_the_same_video(self):
        """同一个视频的文案下载文件夹里已经有了：直接用本地的，不再下载、转文字、改写。"""
        from app.edit import jy_auto, voiceover
        from app.edit.jianying import JianyingError
        from app.tools.jobs import Job
        drafts = Path(tempfile.mkdtemp())
        tools, out = export_tools({"title": "猫咪冷知识", "id": "7311111111111111111"},
                                  [{"start": 0, "end": 3, "text": "猫一天睡十六个小时。它们很爱干净。"}], "本机语音识别")

        def once(opts, rewritten=REWRITTEN):
            jy, patch = fake_jy()
            job = Job("voiceover", "https://www.douyin.com/video/7311111111111111111", {"jy_drafts": str(drafts), **opts})
            with patch, mock.patch("app.tools.rewrite.rewrite", return_value=rewritten) as rw, \
                    mock.patch("app.edit.jy_auto.read_aloud", side_effect=jy_auto.AutoError("剪映要先登录")):
                with self.assertRaises(JianyingError):
                    voiceover.run_voiceover_job(tools, job)
            return [seg.material for _t, seg in jy.scripts[0].segs if seg.kind == "text"], rw, job
        texts, rw, job = once({"rewrite": False})                                   # 第一次：下载、转文字、导出
        self.assertEqual(tools.transcript_of.call_count, 1)
        texts, rw, job = once({"rewrite": False})                                   # 第二次：直接用本地的
        self.assertEqual(tools.transcript_of.call_count, 1)
        self.assertIn("直接用的本地文件", job.note)
        self.assertEqual(texts, ["猫一天睡十六个小时。", "它们很爱干净。"])
        texts, rw, job = once({"rewrite": True})                                    # 要改写：只用本地原文改写一次
        self.assertEqual(tools.transcript_of.call_count, 1)
        rw.assert_called_once()
        self.assertEqual(texts, ["猫咪每天要睡十六个小时。", "它们特别爱干净。"])
        texts, rw, job = once({"rewrite": True})                                    # 改写稿也现成：模型都不用
        rw.assert_not_called()
        self.assertEqual(texts, ["猫咪每天要睡十六个小时。", "它们特别爱干净。"])
        self.assertEqual(len(list((out / "文案").glob("*.txt"))), 1)

    def test_read_text_export(self):
        from app.tools.jobs import read_text_export
        p = Path(tempfile.mkdtemp()) / "a.txt"
        p.write_text("标题：猫\n作者：x\n\n———— 视频简介 / 文案 ————\n简介一句\n\n———— 视频里说的话（原文）————\n"
                     "（这个视频里没有人说话）\n", encoding="utf-8-sig")
        got = read_text_export(p)
        self.assertEqual((got["title"], got["desc"], got["original"], got["rewritten"]), ("猫", "简介一句", "", ""))
        from app.edit.voiceover import pick_text
        self.assertEqual(pick_text(got, False), ("简介一句", "视频简介"))       # 没人说话：读简介

    def test_split_match_layout(self):
        from app.edit.voiceover import layout, match_clips, split_for_tts
        s = split_for_tts("第一句话。第二句话很长很长很长，" + "啊" * 40 + "！#话题\n第三句？")
        self.assertEqual(s[0], "第一句话。")
        self.assertTrue(all(len(x) <= 36 for x in s))
        self.assertEqual(s[-1], "第三句？")
        clips = [Path("b.wav"), Path("a.wav")]
        got = match_clips(clips, ["今天天气真好", "我们去公园"], {"b.wav": "我们去公园", "a.wav": "今天天气真好"})
        self.assertEqual(got, {0: Path("a.wav"), 1: Path("b.wav")})
        self.assertEqual(match_clips(clips, ["一", "二"], {}), {0: Path("b.wav"), 1: Path("a.wav")})
        plan = layout(["一", "二", "三"], {0: 2.0, 2: 1.0}, speed=2.0, start=0.0, gap=0.2)
        self.assertEqual([(p["i"], p["at"], p["dur"]) for p in plan], [(0, 0.0, 1.0), (2, 1.1, 0.5)])

    def test_run_voiceover_job_end_to_end(self):
        from app.edit import voiceover
        from app.tools.jobs import Job
        drafts = Path(tempfile.mkdtemp())
        clipdir = Path(tempfile.mkdtemp())
        clips = [clipdir / f"{i}.wav" for i in range(2)]
        for c, data in zip(clips, (b"A", b"B")):
            c.write_bytes(data)
        jy, patch = fake_jy()
        tools, out = export_tools({"title": "猫咪冷知识", "desc": ""},
                                  [{"start": 0, "end": 3, "text": "猫一天睡十六个小时。它们很爱干净。"}], "本机语音识别")
        job = Job("voiceover", "https://www.douyin.com/video/7311111111111111111",
                  {"jy_drafts": str(drafts), "jy_voice": "知性女声", "speed": 1.25, "volume": 80, "rewrite": False})
        heard = {str(clips[0]): "它们很爱干净", str(clips[1]): "猫一天睡十六个小时"}
        with patch, mock.patch("app.edit.jy_auto.read_aloud", return_value=clips) as ra, \
                mock.patch("app.edit.jianying.probe", return_value={"duration": 2.5, "width": 0, "height": 0, "audio": True}), \
                mock.patch("app.tools.asr.transcribe", side_effect=lambda p, *a, **k: ([{"text": heard[p]}], "zh")):
            voiceover.run_voiceover_job(tools, job)
        v1, v2 = jy.scripts
        self.assertTrue(v1.name.startswith("她的配音稿"))
        self.assertTrue(all(seg.kind == "text" for _t, seg in v1.segs))
        self.assertEqual(ra.call_args.args[1], v1.name)
        self.assertEqual(ra.call_args.args[2], "知性女声")
        audios = [seg for _t, seg in v2.segs if seg.kind == "audio"]
        texts = [seg for _t, seg in v2.segs if seg.kind == "text"]
        self.assertEqual([Path(a.material).read_bytes() for a in audios], [b"B", b"A"])     # 按句子顺序，不按生成顺序
        self.assertEqual([Path(a.material).name for a in audios], ["01.wav", "02.wav"])      # 复制了一份，按句子编号
        self.assertNotIn(str(clipdir), audios[0].material)                                 # 不引用剪映缓存里的
        self.assertEqual(audios[0].kw["volume"], 0.8)
        self.assertEqual(audios[0].target_timerange.duration, 2_000_000)                    # 2.5 秒 ÷ 1.25 倍速
        self.assertGreaterEqual(audios[1].target_timerange.start, audios[0].target_timerange.end)
        self.assertEqual([t.material for t in texts], ["猫一天睡十六个小时。", "它们很爱干净。"])
        self.assertEqual(texts[0].target_timerange.duration, audios[0].target_timerange.duration)
        self.assertIn("知性女声", job.note)
        self.assertIn("原文", job.note)
        self.assertTrue(job.files[0].endswith(v2.name))
        self.assertTrue(job.files[1].endswith("猫咪冷知识.txt"))                       # 导出的文案也告诉主人
        self.assertEqual(job.progress, 0.92)

    def test_automation_failure_keeps_the_script_draft(self):
        from app.edit import jy_auto, voiceover
        from app.edit.jianying import JianyingError
        from app.tools.jobs import Job
        drafts = Path(tempfile.mkdtemp())
        jy, patch = fake_jy()
        tools, out = export_tools({"title": "t"}, [{"start": 0, "end": 1, "text": "你好。"}], "字幕")
        job = Job("voiceover", "https://www.douyin.com/video/1", {"jy_drafts": str(drafts), "rewrite": False})
        with patch, mock.patch("app.edit.jy_auto.read_aloud", side_effect=jy_auto.AutoError("剪映要先登录")):
            with self.assertRaises(JianyingError) as cm:
                voiceover.run_voiceover_job(tools, job)
        self.assertIn("剪映要先登录", str(cm.exception))
        self.assertIn("配音稿已经放在剪映草稿", str(cm.exception))


# ---------- 剪映、桌面小工具 ----------
class JianyingTests(unittest.TestCase):
    def test_probe_parsing(self):
        from app.edit.jianying import parse_probe
        out = ("Input #0, mov,mp4 from 'a.mp4':\n  Duration: 00:01:02.50, start: 0.000000, bitrate: 1000 kb/s\n"
               "  Stream #0:0[0x1](und): Video: h264 (High), yuv420p, 1920x1080, 30 fps\n    side data:\n"
               "      displaymatrix: rotation of -90.00 degrees\n  Stream #0:1[0x2](und): Audio: aac, 44100 Hz\n")
        p = parse_probe(out)
        self.assertEqual((p["duration"], p["width"], p["height"], p["audio"]), (62.5, 1080, 1920, True))
        self.assertFalse(parse_probe("Duration: 00:00:03.00\n Stream #0:0: Audio: mp3")["width"])

    def test_names_never_overwrite(self):
        from app.edit.jianying import safe_name, unique_name
        d = Path(tempfile.mkdtemp())
        a = unique_name(d, "她剪的 a/b")
        (d / a).mkdir()
        b = unique_name(d, "她剪的 a/b")
        self.assertNotEqual(a, b)
        self.assertNotIn("/", a)
        self.assertEqual(safe_name('x:*?"<>|y'), "x y")

    def test_find_text(self):
        from app.edit.desktop import find_text
        items = [{"text": "文本朗读", "box": (900, 100, 980, 120), "score": 0.9},
                 {"text": "朗读", "box": (1500, 60, 1540, 80), "score": 0.9},
                 {"text": "开始朗读", "box": (1600, 900, 1700, 930), "score": 0.9},
                 {"text": "今天说三件", "box": (300, 800, 400, 820), "score": 0.9}]
        self.assertEqual(find_text(items, "朗读", exact=True)["box"][0], 1500)
        self.assertEqual(find_text(items, "朗读", region=(0.55, 0.6, 1.0, 1.0), size=(1920, 1080))["text"], "开始朗读")
        self.assertEqual(find_text(items, "今天说三件事啊")["text"], "今天说三件")    # 长句被认成了一段
        self.assertIsNone(find_text(items, "导出"))

    def test_selectors_and_packaging(self):
        from app.douyin.selectors import DEFAULT_SELECTORS, SELECTORS_VERSION
        self.assertGreaterEqual(SELECTORS_VERSION, 26)
        for k in ("dm_group_mark", "dm_mention_item", "dm_quote_block"):
            self.assertIn(k, DEFAULT_SELECTORS)
        root = Path(__file__).resolve().parent.parent
        req = (root / "requirements.txt").read_text(encoding="utf-8")
        for pkg in ("pyJianYingDraft", "rapidocr_onnxruntime"):
            self.assertIn(pkg, req)
        spec = (root / "aiWannaTikTok.spec").read_text(encoding="utf-8")
        for pkg in ("pyJianYingDraft", "rapidocr_onnxruntime", "pymediainfo"):
            self.assertIn(pkg, spec)


if __name__ == "__main__":
    unittest.main()


class FakeClock:
    def __init__(self):
        self.t = 1_000_000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += max(0.05, float(s))


class JianyingAutoTests(unittest.TestCase):
    """模拟一个剪映窗口：认出来的字跟着点击变，检查她一步步点得对、出了问题说得清楚。"""

    def _run(self, voice="知性女声", login=False, voices_found=True, interrupt=None, read=True, library=None, search=False,
             card=None, points=None, settings=None, bar=None, popup=None):
        from PIL import Image
        from app.edit import jy_auto
        draft_dir = Path(tempfile.mkdtemp()) / "她的配音稿 猫 1122-1000"
        draft_dir.mkdir(parents=True)
        clock = FakeClock()
        ui = {"state": "closed", "clicks": [], "keys": [], "picked": "", "query": "", "dialog": None, "made": False,
              "mode": "tabs", "searched": False, "val": {"语速": "1.0x", "音量": "100%"}}
        texts = ["猫一天睡十六个小时。", "它们很爱干净。"]
        # “朗读”里的音色库：分类 → 音色（一页显示一个分类）
        lib = library or {"热门": [voice] if voices_found else ["小姐姐"]}
        ui["tab"] = next(iter(lib))
        tab_x = {t: 1450 + 80 * i for i, t in enumerate(lib)}
        info = {}

        def items():
            st = ui["state"]
            box = lambda t, x, y: {"text": t, "box": (x - 40, y - 10, x + 40, y + 10), "score": 0.95}  # noqa: E731
            if st == "home":
                out = [box("开始创作", 300, 200), box("草稿", 300, 400), box(card or draft_dir.name, 600, 560)]
                if login:
                    out += [box("登录", 960, 500), box("抖音扫码", 960, 540)]
                return out
            if st == "editor":
                return [box("导出", 1850, 40), box("猫一天睡十六", 500, 900)]
            if st == "selected":
                return [box("导出", 1850, 40), box("文本", 1400, 100), box("朗读", 1500, 100)]
            if st == "panel" and ui["dialog"] == "cost":                      # 用克隆音色：问要不要消耗积分
                return [box("导出", 1850, 40), box("使用克隆音色朗读将消耗 12 积分", 1300, 520), box("确认", 1400, 600),
                        box("取消", 1200, 600)]
            if st == "panel" and ui["dialog"] == "lack":
                return [box("导出", 1850, 40), box("积分不足，去充值", 1300, 520), box("取消", 1200, 600)]
            if st == "panel":
                out = [box("导出", 1850, 40), box("猫一天睡十六", 1000, 500)]                  # 播放器里的字幕不算音色
                if ui["mode"] == "search":                       # 点了放大镜：分类那一排换成搜索框
                    out.append(box(ui["query"] or "搜索音色", 1500, 200))
                else:
                    out += [box(t, x, 200) for t, x in tab_x.items()]
                for i, n in enumerate(shown()):
                    out += [box(n, 1500, 400 + 50 * i), box("中文可爱", 1500, 418 + 50 * i)]
                if ui["tab"] == "克隆音色" and ui["mode"] == "tabs":
                    out += [box("克隆音色", 1450, 350), box("热门", 1450, 400 + 50 * len(shown()) + 20)]
                if bar and ui["picked"] in lib.get("克隆音色", []):
                    out += [box(f"预计消耗积分 {bar[0]}", 1450, 980), box(f"积分余额 {bar[1]}", 1750, 980)]
                if ui.get("settings") and popup == "real":      # 真实的小窗：只有语速，“语速”还常被认成“营速”
                    out += [box("营速", 1450, 600), box(ui["val"]["语速"], 1700, 600)]
                elif ui.get("settings"):                        # 点了音色卡片上的调节按钮：语速、音量
                    out += [box("语速", 1450, 600), box(ui["val"]["语速"], 1700, 600),
                            box("音量", 1450, 650), box(ui["val"]["音量"], 1700, 650)]
                return out + [box("开始朗读", 1600, 1000)]
            return []

        def shown():
            if ui["mode"] == "search":
                if not ui["searched"]:
                    return []
                every = [n for names in lib.values() for n in names if n != "点击克隆"]
                return [n for n in dict.fromkeys(every) if ui["query"] and ui["query"] in n]
            return list(lib[ui["tab"]])

        ui["interrupted"] = 0

        ui["events"] = []

        def make():
            ui["made"] = True
            for i in range(2):                          # 剪映把两段配音写进草稿文件夹
                f = draft_dir / "textReading" / f"tts_{i}.wav"
                f.parent.mkdir(exist_ok=True)
                f.write_bytes(b"x")
                import os
                os.utime(f, (clock.t, clock.t))

        class Watch:
            def wait_idle(self):
                pass

            def mark(self):
                ui["events"].append("mark")

        class Hands:
            def __init__(self, stop=lambda: False, on_pause=None, on_resume=None, **kw):
                self.stop, self.watch = stop, Watch()
                ui["hold"] = kw.get("hold")

            def check(self):
                pass

            def click(self, x, y, double=False, right=False):
                st = ui["state"]
                if interrupt and interrupt(st, x, y) and not ui["interrupted"]:
                    # 你在这时候用了一下电脑：点到了别处（字幕取消选中了），她停下、等你不动了再接着做
                    ui["interrupted"] += 1
                    ui["state"] = "editor"
                    raise jy_auto.desktop.Resumed("你不动了")
                ui["clicks"].append((x, y))
                ui["events"].append("click")
                if st == "panel" and ui["dialog"]:
                    if ui["dialog"] == "cost" and abs(x - 1400) < 45 and abs(y - 600) < 15:
                        ui["dialog"] = None
                        make()
                    elif abs(x - 1200) < 45 and abs(y - 600) < 15:
                        ui["dialog"] = None
                        ui["cancelled"] = True
                    return
                if st == "home" and 500 <= x <= 700 and y < 560:
                    ui["state"] = "editor"
                elif st == "editor" and abs(y - 900) < 20:
                    ui["state"] = "clicked_seg"
                elif st == "selected" and abs(x - 1500) < 50 and abs(y - 100) < 20:
                    ui["state"] = "panel"
                elif st == "panel" and abs(y - 200) < 20 and ui["mode"] == "tabs":
                    if x >= 1800:
                        ui["mode"] = "search"                    # 分类那一排右边的放大镜
                    else:
                        ui["tab"] = next(t for t, tx in tab_x.items() if abs(x - tx) < 45)
                elif st == "panel" and abs(y - 200) < 20:
                    pass                                         # 点进搜索框
                elif st == "panel" and ui.get("settings") and abs(x - 1700) < 45 and abs(y - 600) < 15:
                    ui["focus"] = "语速"
                elif st == "panel" and ui.get("settings") and abs(x - 1700) < 45 and abs(y - 650) < 15:
                    ui["focus"] = "音量"
                elif st == "panel" and ui["picked"] and abs(x - 1546) < 12 and abs(y - ui["pick_y"]) < 15:
                    ui["settings"] = not ui.get("settings")      # 音色卡片右边的调节按钮
                    ui["focus"] = None
                elif st == "panel" and 380 <= y <= 900:
                    names = shown()
                    k = (y - 390) // 50
                    assert names[k] != "点击克隆", "绝不能点“点击克隆”"
                    ui["picked"] = names[k]
                    ui["pick_y"] = 400 + 50 * k
                elif st == "panel" and abs(y - 1000) < 20:
                    if points == "ok":
                        ui["dialog"] = "cost"
                    elif points == "lack":
                        ui["dialog"] = "lack"
                    else:
                        make()

            def keys(self, *names):
                ui["keys"].append(names)
                if names == ("backspace",):
                    ui["query"] = ""
                if names == ("enter",) and ui["mode"] == "search":
                    ui["searched"] = True
                if names == ("ctrl", "a") and ui["state"] == "clicked_seg":
                    ui["state"] = "selected"

            def type(self, text):
                ui["keys"].append(("type", text))
                if ui.get("focus"):
                    ui["val"][ui["focus"]] = text + ("x" if ui["focus"] == "语速" else "%")
                    return
                ui["query"] = text
                ui["searched"] = False

            def scroll(self, x, y, n):
                pass

        def find_window(parts, exclude=()):
            return 7 if ui["state"] not in ("closed",) else 0

        def popen(*a, **k):
            ui["state"] = "home"
            return mock.Mock()

        def close(hwnd):
            ui["state"] = "closed"

        exe = Path(tempfile.mkdtemp()) / "JianyingPro.exe"
        exe.write_bytes(b"")
        with mock.patch.object(jy_auto.desktop, "available", return_value=True), \
                mock.patch.object(jy_auto.desktop, "_engine", return_value=None), \
                mock.patch.object(jy_auto.desktop, "dpi_aware_thread"), \
                mock.patch.object(jy_auto.desktop, "Hands", Hands), \
                mock.patch.object(jy_auto.desktop, "find_window", side_effect=find_window), \
                mock.patch.object(jy_auto.desktop, "is_window", return_value=True), \
                mock.patch.object(jy_auto.desktop, "rect", return_value=(0, 0, 1920, 1080)), \
                mock.patch.object(jy_auto.desktop, "grab", side_effect=lambda r: Image.new("RGB", (1920, 1080))), \
                mock.patch.object(jy_auto.desktop, "ocr", side_effect=lambda img: items()), \
                mock.patch.object(jy_auto.desktop, "maximize"), \
                mock.patch.object(jy_auto.desktop, "activate", side_effect=lambda h: ui["events"].append("activate")), \
                mock.patch.object(jy_auto.desktop, "close", side_effect=close), \
                mock.patch.object(jy_auto.desktop, "process_running", return_value=False), \
                mock.patch.object(jy_auto.subprocess, "Popen", side_effect=popen), \
                mock.patch.object(jy_auto, "shots_dir", return_value=Path(tempfile.mkdtemp())), \
                mock.patch.object(jy_auto.jianying, "user_data_dir", return_value=None), \
                mock.patch.object(jy_auto, "time", clock):
            if read:
                got = jy_auto.read_aloud({"jy_exe": str(exe), **(settings or {})}, draft_dir.name, voice, 2, texts, draft_dir,
                                         info=info)
            else:
                got = jy_auto.open_draft({"jy_exe": str(exe)}, draft_dir.name, draft_dir)
        ui["info"] = info
        return got, ui

    def _run_with_hold(self, hold):
        from app.edit import jy_auto
        orig = jy_auto.read_aloud
        with mock.patch.object(jy_auto, "read_aloud", side_effect=lambda *a, **k: orig(*a, **k, hold=hold)):
            return self._run()

    def test_clicks_through_read_aloud(self):
        got, ui = self._run()
        ev = ui["events"]
        self.assertIn("activate", ev)
        for i, e in enumerate(ev):          # 叫剪映到前面时按的 Alt 是她自己按的：马上记下来（2026-11-22 停下转圈的原因）
            if e == "activate":
                self.assertEqual(ev[i + 1], "mark")
        self.assertEqual(sorted(p.name for p in got), ["tts_0.wav", "tts_1.wav"])
        self.assertIn(("ctrl", "a"), ui["keys"])
        self.assertEqual(ui["state"], "closed")                     # 做完关掉剪映（剪映自己会保存）

    def test_cloned_voice_costs_points_and_she_confirms(self):
        got, ui = self._run(voice="喜喜", points="ok", library={"热门": ["小女孩"], "克隆音色": ["点击克隆", "喜喜"]},
                            settings={"voice_clone": True})
        self.assertEqual(ui["picked"], "喜喜")
        self.assertEqual(ui["mode"], "tabs")                                       # 克隆音色：点那一栏，不搜
        self.assertTrue(ui["made"])
        self.assertEqual(len(got), 2)
        self.assertIn("喜喜", ui["info"]["clones"])                               # 记下这是你克隆好的音色
        self.assertNotIn("点击克隆", ui["info"]["voices"])                        # 绝不当成音色去点
        self.assertIn("积分", ui["info"]["points"])

    def test_clone_voice_known_from_settings_and_points_bar(self):
        got, ui = self._run(voice="喜喜", library={"热门": ["小女孩"], "克隆音色": ["点击克隆", "喜喜"]},
                            settings={"jy_clone_voices": ["喜喜"]}, bar=(6, 628))
        self.assertEqual(ui["picked"], "喜喜")
        self.assertEqual(ui["info"]["points"], "预计消耗 6 积分，积分余额 628")
        self.assertEqual(len(got), 2)
        from app.edit import jy_auto
        with self.assertRaises(jy_auto.AutoError) as cm:                         # 面板下面写着积分不够：不生成
            self._run(voice="喜喜", library={"热门": ["小女孩"], "克隆音色": ["喜喜"]},
                      settings={"voice_clone": True}, bar=(6, 3))
        self.assertIn("积分不够", str(cm.exception))
        with self.assertRaises(jy_auto.AutoError) as cm:
            self._run(voice="欢欢", library={"热门": ["小女孩"], "克隆音色": ["点击克隆", "喜喜"]},
                      settings={"voice_clone": True})
        self.assertIn("“克隆音色”里没找到你克隆的音色「欢欢」（克隆音色里有：喜喜）", str(cm.exception))

    def test_not_enough_points_stops_without_generating(self):
        from app.edit import jy_auto
        with self.assertRaises(jy_auto.AutoError) as cm:
            self._run(voice="喜喜", points="lack", library={"热门": ["小女孩"], "克隆音色": ["喜喜"]},
                      settings={"voice_clone": True})
        self.assertIn("积分不够", str(cm.exception))
        self.assertIn("这次先不生成配音", str(cm.exception))
        with self.assertRaises(jy_auto.AutoError) as cm:                         # 设置里没让她自动确认
            self._run(voice="喜喜", points="ok", library={"热门": ["小女孩"], "克隆音色": ["喜喜"]},
                      settings={"jy_points_ok": False, "voice_clone": True})
        self.assertIn("没让她自动确认", str(cm.exception))

    def test_finds_the_draft_when_jianying_shortens_its_name(self):
        """2026-11-22：卡片上写的是“她的配音...1000”，以前按名字开头 14 个字找，找不到。"""
        got, ui = self._run(card="她的配音...1000")
        self.assertEqual(sorted(p.name for p in got), ["tts_0.wav", "tts_1.wav"])
        from app.edit.jy_auto import find_draft
        b = lambda t, x, y: {"text": t, "box": (x, y, x + 80, y + 20)}  # noqa: E731
        cards = [b("她的配音...1342", 300, 670), b("她的配音…1243", 400, 670), b("11月20日 (1)", 500, 670)]
        self.assertEqual(find_draft(cards, "她的配音稿 不要一直穿运动鞋！因为运动鞋最伤 1122-1342")["text"], "她的配音...1342")
        self.assertEqual(find_draft(cards, "她的配音 猫 1122-1243")["text"], "她的配音…1243")
        self.assertIsNone(find_draft(cards, "她的配音 猫 1122-9999"))
        self.assertIsNone(find_draft([b("11月20日", 1, 1)], "她剪的 11月20日 精华 1122-1000"))
        name = "她的配音稿 不要一直穿运动鞋！因为运动鞋最伤 1122-145720"            # 2026-11-22 14:58 认不出来的那个
        for card in ("她的配音...5720", "她的配音.5720", "她的配音5720", "她的配音…5720", "她的配音·5720"):
            self.assertIsNotNone(find_draft([b(card, 1, 1)], name), card)
        self.assertIsNone(find_draft([b("她的配音...1342", 1, 1)], name))

    def test_pauses_when_you_use_the_computer_and_carries_on(self):
        got, ui = self._run(interrupt=lambda st, x, y: st == "panel" and abs(y - 400) < 20)    # 正要点音色时你动了一下
        self.assertEqual(ui["interrupted"], 1)
        self.assertEqual(sorted(p.name for p in got), ["tts_0.wav", "tts_1.wav"])
        self.assertEqual(ui["keys"].count(("ctrl", "a")), 4)             # 重新全选了字幕（另外两次是在搜索框里全选）
        self.assertEqual(ui["keys"].count(("type", "知性女声")), 2)       # 重新搜了一次音色
        self.assertEqual(ui["state"], "closed")

    def test_open_draft_leaves_jianying_open(self):
        got, ui = self._run(read=False)
        self.assertIsNone(got)
        self.assertEqual(ui["state"], "editor")                           # 停在剪辑页面给你看
        self.assertNotIn(("ctrl", "a"), ui["keys"])

    def test_says_clearly_what_went_wrong(self):
        from app.edit import jy_auto
        with self.assertRaises(jy_auto.AutoError) as cm:
            self._run(login=True)
        self.assertIn("剪映要先登录", str(cm.exception))
        with self.assertRaises(jy_auto.AutoError) as cm:
            self._run(voices_found=False)
        self.assertIn("搜不到「知性女声」", str(cm.exception))
        self.assertIn("没找到想要的音色", str(cm.exception))
        self.assertIn("选音色", str(cm.exception))

    def test_searches_and_uses_the_first_voice(self):
        """2026-11-22 你录的视频：点放大镜 → 打“小女孩” → 回车 → 点搜出来的第一个。"""
        got, ui = self._run(voice="小女孩", library={"热门": ["新闻女主播", "小女孩"], "童声": ["甜心小女孩", "小女孩儿"]})
        self.assertEqual(ui["mode"], "search")
        self.assertIn(("type", "小女孩"), ui["keys"])
        self.assertIn(("enter",), ui["keys"])
        self.assertEqual(ui["picked"], "小女孩")                                   # 搜出好几个：用第一个
        self.assertEqual(ui["info"]["voice"], "小女孩")
        self.assertEqual(len(got), 2)
        got, ui = self._run(voice="女孩", library={"热门": ["新闻女主播", "甜心小女孩", "小女孩"]})
        self.assertEqual(ui["picked"], "甜心小女孩")

    def test_search_again_after_you_interrupted(self):
        got, ui = self._run(voice="小女孩", library={"热门": ["小女孩"]},
                            interrupt=lambda st, x, y: st == "panel" and abs(y - 400) < 20)
        self.assertEqual(ui["interrupted"], 1)
        self.assertEqual(ui["picked"], "小女孩")
        self.assertEqual(len(got), 2)


class WatchTests(unittest.TestCase):
    """你用电脑时她停下来等，你 10 秒不动就接着做。"""

    def _watch(self, **kw):
        from app.edit.desktop import Watch
        st = {"now": 10_000, "last": 9_000, "pos": (100, 100), "slept": 0, "paused": 0}

        def sleep(sec):
            st["now"] += int(sec * 1000)
            st["slept"] += 1
            if "user_until" in st and st["now"] < st["user_until"]:
                st["last"] = st["now"]                                  # 你还在用
        w = Watch(lambda: st["now"], lambda: st["last"], lambda: st["pos"], sleep,
                  on_pause=lambda: st.__setitem__("paused", st["paused"] + 1), **kw)
        return w, st

    def test_own_actions_are_not_you(self):
        w, st = self._watch()
        st["now"] += 100
        st["last"] = st["now"]                                           # 她自己刚点了一下
        w.mark()
        st["now"] += 500
        w.check()                                                        # 没人动：不停
        self.assertEqual(st["paused"], 0)

    def test_waits_until_idle_then_resumes(self):
        from app.edit.desktop import Resumed
        w, st = self._watch()
        w.mark()
        st["now"] += 2000
        st["last"] = st["now"]                                           # 你按了一下键盘
        st["user_until"] = st["now"] + 30_000                            # 又用了 30 秒
        with self.assertRaises(Resumed):
            w.check()
        self.assertEqual(st["paused"], 1)
        self.assertGreaterEqual(st["now"] - st["last"], 10_000)          # 你停下 10 秒以后才接着做
        w.check()                                                        # 接着做的时候不再停

    def test_mouse_moved_away_counts(self):
        from app.edit.desktop import Resumed
        w, st = self._watch()
        w.mark()
        st["pos"] = (900, 500)
        with self.assertRaises(Resumed):
            w.check()

    def test_cancel_and_give_up(self):
        from app.edit.desktop import DesktopError, UserMoved
        w, st = self._watch(max_s=5)
        w.mark()
        st["now"] += 2000
        st["last"] = st["now"]
        st["user_until"] = st["now"] + 3_600_000
        with self.assertRaises(UserMoved):
            w.check()
        w2, st2 = self._watch(stop=lambda: True)
        with self.assertRaises(DesktopError):
            w2.check()

    def test_waits_before_starting_without_redoing(self):
        w, st = self._watch()
        st["last"] = st["now"] - 1000                                    # 你一秒前还在用
        w.wait_idle()                                                    # 不抛异常，等到你停下 10 秒
        self.assertEqual(st["paused"], 1)
        self.assertGreaterEqual(st["now"] - st["last"], 10_000)

    def test_her_own_alt_key_does_not_loop_forever(self):
        """2026-11-22：叫剪映到前面时按的 Alt 没记成她自己的，每次接着做都马上又停下，一直转圈。"""
        from app.edit.desktop import Resumed
        w, st = self._watch()
        w.mark()
        resumes = 0
        for _ in range(10):
            st["now"] += 30
            st["last"] = st["now"]                                       # 她自己按的（没记上），鼠标没动
            st["now"] += 800
            try:
                w.check()
                break
            except Resumed:
                resumes += 1
        self.assertLess(resumes, 3)                                      # 最多停两次就看出来了，接着做
        self.assertEqual(w.quick, 0)

    def test_real_use_still_pauses_every_time(self):
        from app.edit.desktop import Resumed
        w, st = self._watch()
        for gap in (2000, 5000, 4000, 3000):                              # 你过了几秒才动：每次都停
            w.mark()
            st["now"] += gap
            st["last"] = st["now"]
            with self.assertRaises(Resumed):
                w.check()
        w.mark()
        st["pos"] = (900, 500)                                            # 鼠标被挪开：马上停
        with self.assertRaises(Resumed):
            w.check()

    def test_clock_wraps_around(self):
        from app.edit.desktop import Watch
        self.assertEqual(Watch._after(5, 0xFFFFFFF0), 21)
        self.assertEqual(Watch._after(0xFFFFFFF0, 5), -21)


class RealPageGroupTests(unittest.TestCase):
    """用你发来的真实页面（2026-11-22）里的会话列表和群聊邀请卡片校准。"""

    GROUP_ROW = ('<div data-e2e="conversation-item" class="conversationConversationItemwrapper" id="g">'
                 '<div class="conversationConversationItemrowArea1"><img class="commonConversationIconnoDrag" '
                 'src="http://p3-aweme-im-img.byteimg.com/x.webp" draggable="false"></div>'
                 '<div class="conversationConversationItemrowArea2"><div class="conversationConversationItemtitleWrapper">'
                 '<div class="conversationConversationItemtitle">瑾瑾内部测试群</div></div>'
                 '<div class="ConversationItemDescwrapper"><pre class="ConversationItemHinttextBox">雨.：雨雨，在吗</pre>'
                 '</div></div></div>')
    DM_ROW = ('<div data-e2e="conversation-item" class="conversationConversationItemwrapper" id="d">'
              '<div class="conversationConversationItemrowArea1"><div class="commonIMAvataravatarContainer">'
              '<span class="semi-avatar"><img src="https://p11.douyinpic.com/img/aweme-avatar/a.webp"></span></div></div>'
              '<div class="conversationConversationItemrowArea2"><div class="conversationConversationItemtitle">雨.</div>'
              '<pre class="ConversationItemHinttextBox">[群聊邀请]</pre></div></div>')
    INVITE = ('<div data-e2e="msg-item-content" id="inv"><div class="MessageItemGroupInvitecontainer">'
              '<div class="MessageItemGroupInviteinfo"><img class="MessageItemGroupInviteavatar" src="https://p3/x.webp">'
              '<div class="MessageItemGroupInvitetextArea"><div class="MessageItemGroupInvitetitle">'
              '<span class="MessageItemGroupInvitegroupName">瑾瑾内部测试群</span>'
              '<span class="MessageItemGroupInvitememberCount"> (2)</span></div>'
              '<div class="MessageItemGroupInvitedesc">雨. 添加你进群</div></div></div>'
              '<div class="MessageItemGroupInvitebtnArea"><button class="MessageItemGroupInviteviewBtn">查看</button></div>'
              '</div></div>')

    def test_group_rows_and_invite_card_on_the_real_page(self):
        try:
            pw, br = _launch()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"没有可用的浏览器：{e}")
        from app.douyin.inbox import GROUP_PROBE_JS, group_reason
        from app.douyin.selectors import DEFAULT_SELECTORS
        marks = [x.replace(":visible", "") for x in DEFAULT_SELECTORS["dm_group_mark"]]
        try:
            page = br.new_page()
            page.set_content(self.GROUP_ROW + self.DM_ROW + self.INVITE)
            g = page.locator("#g").evaluate(GROUP_PROBE_JS, marks)
            d = page.locator("#d").evaluate(GROUP_PROBE_JS, marks)
            inv = page.locator("#inv").locator(DEFAULT_SELECTORS["dm_group_invite"][0]).count() > 0
            card = page.locator("#inv").locator(DEFAULT_SELECTORS["dm_share_card"][0]).count()
            text = page.locator("#inv").inner_text()
        finally:
            br.close()
            pw.stop()
        self.assertEqual(group_reason(g), "mark")                          # 群头像图片：认出是群聊
        self.assertEqual(group_reason(d), "")                              # 一个人的头像：私信
        self.assertEqual((inv, card), (True, 0))
        from app.douyin.inbox import invite_line
        self.assertEqual(invite_line(text), "[群聊邀请：雨. 添加你进群「瑾瑾内部测试群」（2 人）]")

    def test_preview_of_group_system_message(self):
        from app.douyin.inbox import GROUP_PREVIEW
        self.assertTrue(GROUP_PREVIEW.search("雨.邀请你加入了群聊"))
        self.assertFalse(GROUP_PREVIEW.search("[群聊邀请]"))                # 私信里收到的邀请卡片，不是群
        self.assertFalse(GROUP_PREVIEW.search("我们去群里聊吧"))

    def test_invite_card_is_not_a_video_share(self):
        from app.douyin.inbox import Inbox
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib.b.sel = {"dm_group_invite": ["[class*='MessageItemGroupInvite']"], "dm_unsupported_text": "暂不支持该消息类型",
                    "dm_image_bubble": [], "dm_share_link": [], "dm_share_card": [], "dm_text_bubble": []}
        m = mock.Mock()
        m.locator.side_effect = lambda sel: mock.Mock(**{"count.return_value": 1 if "GroupInvite" in sel else 0})
        self.assertEqual(ib._classify(m, "瑾瑾内部测试群 (2) 雨. 添加你进群 查看"), ("invite", ""))


class PickerTests(unittest.TestCase):
    def test_every_file_filter_is_valid_for_pywebview(self):
        import re
        # pywebview 的 parse_file_type 用的就是这个规则：“说明 (*.扩展名;*.扩展名)”
        valid = re.compile(r"^([\w ]+)\((\*(?:\.(?:\w+|\*))*(?:;\*\.\w+)*)\)$")
        src = (Path(__file__).resolve().parent.parent / "app" / "api.py").read_text(encoding="utf-8")
        filters = []
        for block in re.findall(r"file_types=\((.*?)\)\)", src, re.S):
            filters += re.findall(r'"([^"]+)"', block)
        self.assertGreaterEqual(len(filters), 5)
        for f in filters:
            self.assertTrue(valid.search(f), f"pywebview 不认这个文件类型：{f}")
        self.assertFalse(valid.search("剪映程序 (JianyingPro.exe)"))        # 以前报错的那个

    def test_find_exe_in_install_folder(self):
        from app.edit.jianying import exe_path, find_exe
        root = Path(tempfile.mkdtemp()) / "JianyingPro"
        (root / "Apps" / "5.9.0.11632").mkdir(parents=True)
        (root / "Apps" / "5.9.0.11632" / "JianyingPro.exe").write_bytes(b"")
        self.assertEqual(find_exe(root), root / "Apps" / "5.9.0.11632" / "JianyingPro.exe")
        (root / "Apps" / "JianyingPro.exe").write_bytes(b"")
        self.assertEqual(find_exe(root), root / "Apps" / "JianyingPro.exe")          # 最外层的启动程序
        self.assertEqual(exe_path({"jy_exe": str(root)}), root / "Apps" / "JianyingPro.exe")
        self.assertEqual(exe_path({"jy_exe": str(root / "Apps" / "JianyingPro.exe")}), root / "Apps" / "JianyingPro.exe")
        self.assertIsNone(find_exe(Path(tempfile.mkdtemp())))


class OwnerSharedVideoNoWatchTests(unittest.TestCase):
    """主人发视频让她下载 / 导出文案 / 配音：命令没开、走平时回复的时候，也不打开视频看。"""

    def test_owner_tool_request_does_not_watch(self):
        from app.agent.brain import Draft
        from app.agent.runner import Agent
        db = make_db()
        db.save_friend("MS4wLjABAAAAown", {"nickname": "雨.", "mutual": True})
        db.save_owners([{"name": "雨.", "call": "爸爸", "enabled": True}])
        agent = Agent(db)
        agent.brain = mock.Mock()
        agent.brain.router.task_can_see.return_value = True
        agent.brain.reply_dm.return_value = Draft(text="收到～", ok=True, reason="", cost=0.0, tokens=0)
        inbox = mock.Mock()
        inbox.reply_dm.return_value = True
        it = {"ext_id": "dm_9", "user": "雨.", "text": "[分享了一个视频] 猫\n下载下来",
              "shares": [{"url": "https://www.douyin.com/video/77", "title": "猫"}]}
        mid = db.add_message(kind="dm", ext_id="dm_9", user_name="雨.", content=it["text"], status="pending", reason="")
        agent._handle_incoming(inbox, mid, it, "dm", db.rules())
        inbox.watch_shared.assert_not_called()
        it2 = dict(it, ext_id="dm_10", text="[分享了一个视频] 猫\n这个好看吗")
        mid2 = db.add_message(kind="dm", ext_id="dm_10", user_name="雨.", content=it2["text"], status="pending", reason="")
        inbox.watch_shared.return_value = ({"desc": "猫", "author": "a", "comments": []}, [])
        agent._handle_incoming(inbox, mid2, it2, "dm", db.rules())
        inbox.watch_shared.assert_called_once()                                    # 问好不好看：照样去看


class DesktopOnWindowsTests(unittest.TestCase):
    """2026-11-21 打包时：GetTickCount 去 user32 里找（它在 kernel32 里），一造“手”就报 AttributeError。"""

    KERNEL32_ONLY = {"GetTickCount", "GetTickCount64", "GetCurrentProcessId", "GetCurrentThreadId", "OpenProcess",
                     "CloseHandle", "Sleep", "GetModuleHandleW", "QueryFullProcessImageNameW", "GetLastError",
                     "CreateToolhelp32Snapshot", "Process32FirstW", "Process32NextW", "GlobalAlloc", "GlobalLock"}

    def test_each_function_comes_from_the_right_dll(self):
        import re
        src = (Path(__file__).resolve().parent.parent / "app" / "edit" / "desktop.py").read_text(encoding="utf-8")
        wrong = set(re.findall(r"_u32\.(\w+)", src)) & self.KERNEL32_ONLY
        self.assertFalse(wrong, f"这些在 kernel32 里，不在 user32 里：{wrong}")
        self.assertIn("_k32.GetTickCount()", src)

    @unittest.skipUnless(sys.platform == "win32", "只在 Windows 上能真的调系统函数")
    def test_hands_can_be_made_on_windows(self):
        from app.edit import desktop
        self.assertIsInstance(desktop._tick(), int)
        li = desktop._last_input()
        self.assertTrue(li is None or isinstance(li, int))
        h = desktop.Hands()                         # 只造出来、记一下鼠标位置，不点、不按
        h.watch.mark()
        self.assertEqual(len(h._pos()), 2)

    def test_tests_never_touch_the_real_desktop(self):
        from app.edit import desktop
        with mock.patch.object(desktop, "_WIN", True):
            self.assertFalse(desktop.available())               # 跑测试时 AIW_NO_DESKTOP=1
            with mock.patch.dict(os.environ, {"AIW_NO_DESKTOP": ""}):
                self.assertTrue(desktop.available())

    def test_open_in_jianying_only_when_the_setting_is_on(self):
        from app.edit import jianying
        from app.tools.jobs import Job
        folder = Path(tempfile.mkdtemp())
        with mock.patch("app.edit.desktop.available", return_value=True), \
                mock.patch("app.edit.jy_auto.open_draft") as od:
            job = Job("cut", "x", {})                           # 测试里造的任务没带这个设置：不打开
            self.assertFalse(jianying.open_in_jianying(job, "她剪的 a", folder))
            od.assert_not_called()
            job = Job("cut", "x", {"jy_open_after": True})
            self.assertTrue(jianying.open_in_jianying(job, "她剪的 a", folder))
            od.assert_called_once()
            od.side_effect = AttributeError("function 'GetTickCount' not found")
            job = Job("cut", "x", {"jy_open_after": True})
            self.assertFalse(jianying.open_in_jianying(job, "她剪的 a", folder))   # 打不开剪映不算草稿没做成
            self.assertIn("没能自动在剪映里打开", job.warning)


class BuildBatTests(unittest.TestCase):
    """2026-11-21：测试没通过时，build.bat 末尾的中文提示被 cmd 读成半截，报“'�� 要包含' is not recognized”。"""

    def test_goto_targets_are_ascii_and_messages_come_from_python(self):
        root = Path(__file__).resolve().parent.parent
        bat = (root / "build.bat").read_text(encoding="utf-8").replace("\r\n", "\n")
        tail = bat[bat.index("\n:try_py"):]
        bad = [line for line in tail.split("\n") if not line.isascii() and not line.lower().startswith("rem ")]
        self.assertEqual(bad, [])
        for kind in ("test_fail", "vcrt_fail", "fail", "pip_mirror"):
            self.assertIn(f"tools\\build_msg.py {kind}", bat)
        self.assertLess(bat.index('set "AIW_NO_DESKTOP=1"'), bat.index("-m unittest discover"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_msg", root / "tools" / "build_msg.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertIn("截图里要包含 FAIL / ERROR", "\n".join(mod.MESSAGES["test_fail"]))
        self.assertIn("vc_redist.x64.exe", "\n".join(mod.MESSAGES["vcrt_fail"]))


class PauseResumeStopTests(unittest.TestCase):
    """剪映那一块：暂停（不再抢电脑）、继续、终止；主人有事在做时再下命令，她说还在做什么。"""

    def _watch(self, hold_for=0):
        from app.edit.desktop import Watch
        st = {"now": 100_000, "last": 50_000, "pos": (100, 100), "held": hold_for, "msgs": []}

        def sleep(sec):
            st["now"] += int(sec * 1000)
            if st["held"] > 0:
                st["held"] -= 1
                if st["held"] == 0:
                    st["last"] = st["now"]                               # 你在软件里点了“继续”（这也是一次输入）

        w = Watch(lambda: st["now"], lambda: st["last"], lambda: st["pos"], sleep,
                  hold=lambda: st["held"] > 0, on_hold=lambda: st["msgs"].append("hold"),
                  on_unhold=lambda: st["msgs"].append("unhold"))
        return w, st

    def test_paused_she_never_moves_until_you_press_continue(self):
        from app.edit.desktop import Resumed
        w, st = self._watch(hold_for=120)                                # 暂停了 2 分钟，你一直没碰电脑
        w.mark()
        t0 = st["now"]
        with self.assertRaises(Resumed):
            w.check()
        self.assertEqual(st["msgs"], ["hold", "unhold"])
        self.assertGreaterEqual(st["now"] - t0, 120_000)                  # 你不碰电脑也不接着做，一直等到点“继续”
        self.assertGreaterEqual(st["now"] - st["last"], 3_000)            # 点了继续，手离开 3 秒才接着做
        self.assertLessEqual(w.waited, 3)                                 # 暂停的那 2 分钟不算“等你停下”
        w.check()                                                         # 接着做

    def test_stop_while_paused(self):
        from app.edit.desktop import DesktopError, Watch
        st = {"now": 0}
        w = Watch(lambda: st["now"], lambda: 0, lambda: (0, 0), lambda s: st.__setitem__("now", st["now"] + 1000),
                  stop=lambda: st["now"] > 5000, hold=lambda: True)
        with self.assertRaises(DesktopError):
            w.check()

    def test_tool_jobs_pause_resume_stop(self):
        from app.tools.jobs import Job, ToolJobs
        tj = ToolJobs.__new__(ToolJobs)
        tj.jobs, tj.events = {}, []
        import threading
        tj.lock = threading.Lock()
        job = Job("voiceover", "https://www.douyin.com/video/1", {})
        job.status = "running"
        tj.jobs[job.id] = job
        self.assertTrue(job.view()["uses_jianying"])
        self.assertTrue(tj.pause(job.id))
        self.assertTrue(job.view()["paused"])
        self.assertTrue(tj.resume(job.id))
        self.assertFalse(tj.resume(job.id))                               # 没暂停就没什么好继续的
        tj.pause(job.id)
        self.assertTrue(tj.cancel(job.id))
        self.assertTrue(job.stop.is_set())
        self.assertFalse(job.paused.is_set())                             # 终止了就别再卡在“暂停”里
        self.assertFalse(Job("video", "x", {}).view()["uses_jianying"])

    def test_read_aloud_gets_the_pause_button(self):
        hold = lambda: False  # noqa: E731
        got, ui = JianyingAutoTests()._run_with_hold(hold)
        self.assertIs(ui["hold"], hold)

    def _commands(self, jobs):
        from app.agent.commands import OwnerCommands
        agent = mock.Mock(current={})
        tj = mock.Mock()
        tj.list.return_value = jobs
        agent.tool_jobs.return_value = tj
        agent.db, agent.memory = make_db(), None
        return OwnerCommands(agent), tj

    def _ctx(self, request, channel="dm"):
        from app.agent.commands import Ctx
        return Ctx(owner={"name": "雨."}, name="雨.", call="爸爸", mid=1, request=request, rules={"owner_cmd_allow": ["tools"]},
                   channel=channel, group="家人群" if channel == "group" else "")

    JOB = {"id": "j1", "kind": "voiceover", "status": "running", "title": "猫咪冷知识", "stage": "在剪映里：选音色「小女孩」",
           "progress": 0.45, "paused": False, "who": "雨.", "uses_jianying": True}

    def test_new_command_while_busy_gets_told_what_is_running(self):
        oc, tj = self._commands([dict(self.JOB)])
        text = oc.busy_answer(self._ctx("把这个视频下载下来"))
        self.assertEqual(text, "还在做上一件：文案配音 45%\n做完私信你，再下新命令哦")    # 只说进度，不说细节
        tj.start_one.assert_not_called()
        self.assertEqual(oc.busy_answer(self._ctx("今天好累呀")), "")                # 只是聊天：照平时那样回
        ctx = self._ctx("把这个视频下载下来")
        ctx.verified = False
        self.assertEqual(oc.busy_answer(ctx), "")                                   # 认不准是主人：照原来的流程婉拒
        g = oc.busy_answer(self._ctx("@雨雨 导出文案", channel="group"))
        self.assertEqual(g, "还在做上一件：文案配音 45%\n做完私信你")                # 群里更短
        oc2, _ = self._commands([])
        self.assertEqual(oc2.busy_answer(self._ctx("把这个视频下载下来")), "")      # 没事在做：照常接命令

    def test_owner_controls_the_running_job_by_chat(self):
        oc, tj = self._commands([dict(self.JOB)])
        self.assertIn("先暂停了", oc.busy_answer(self._ctx("暂停一下，我要用电脑")))
        tj.pause.assert_called_once_with("j1")
        self.assertIn("一直在做着呢", oc.busy_answer(self._ctx("继续")))
        oc, tj = self._commands([dict(self.JOB, paused=True)])
        self.assertIn("接着做", oc.busy_answer(self._ctx("继续吧")))
        tj.resume.assert_called_once_with("j1")
        self.assertIn("已经终止", oc.busy_answer(self._ctx("@雨雨 终止", channel="group")))
        tj.cancel.assert_called_once_with("j1")
        self.assertTrue(oc.wanted({"name": "雨.", "cmd": 1}, {"text": "暂停"}, {"owner_cmd_allow": ["tools"]}))
        oc3, _ = self._commands([])
        self.assertFalse(oc3.wanted({"name": "雨.", "cmd": 1}, {"text": "暂停"}, {"owner_cmd_allow": ["tools"]}))

    def test_group_busy_reply_and_done_says_new_commands_welcome(self):
        from app.agent.commands import OwnerCommands
        agent = mock.Mock(current={})
        tj2 = mock.Mock()
        tj2.list.return_value = []
        tj2.start_one.return_value = {"id": "x"}
        agent.tool_jobs.return_value = tj2
        agent.db, agent.memory = make_db(), None
        oc2 = OwnerCommands(agent)
        ok, _msg = oc2._start_job("video", "https://www.douyin.com/video/1", {}, self._ctx("下载"), "下载无水印视频")
        self.assertTrue(ok)
        self.assertEqual(tj2.start_one.call_args.kwargs["who"], "雨.")
        tj2.start_one.call_args.kwargs["on_done"]({"status": "done", "title": "猫", "files": ["D:\\猫.mp4"]})
        self.assertIn("现在可以给我下新命令啦", agent.tell_owner_later.call_args.args[1])

    def test_dm_and_group_paths_reply_busy_without_planning(self):
        from app.agent.commands import OwnerCommands
        agent = mock.Mock(current={})
        tj = mock.Mock()
        tj.list.return_value = [dict(self.JOB)]
        agent.tool_jobs.return_value = tj
        db = make_db()
        db.save_friend("MS4wLjABAAAAown", {"nickname": "雨.", "mutual": True})
        db.save_owners([{"name": "雨.", "call": "爸爸", "enabled": True}])
        agent.db, agent.memory = db, None
        agent._send_dm_parts.return_value = (True, 3)
        oc = OwnerCommands(agent)
        oc._plan = mock.Mock(side_effect=AssertionError("有事在做时不该再规划新命令"))
        owner = {"name": "雨.", "call": "爸爸", "cmd": 1}
        mid = db.add_message(kind="dm", ext_id="dm_x", user_name="雨.", content="下载", status="pending", reason="")
        self.assertTrue(oc.handle(None, mid, {"text": "把这个视频下载下来", "peer_uid": "MS4wLjABAAAAown"}, owner, [],
                                  {"owner_cmd_allow": ["tools"], "cmd_confirm": False}))
        parts = agent._send_dm_parts.call_args.args[2]
        self.assertTrue(parts[0].startswith("还在做上一件：文案配音 45%"))
        agent.brain._finalize.assert_not_called()                                 # 程序写好的话原样发
        d = oc.handle_group(None, mid, {"text": "@雨雨 导出文案", "peer_uid": "MS4wLjABAAAAown"}, owner, "家人群", [],
                            {"owner_cmd_allow": ["tools"], "cmd_confirm": False})
        self.assertTrue(d.ok)
        self.assertEqual(d.parts, ["还在做上一件：文案配音 45%", "做完私信你"])


class InboxGroupTabTests(unittest.TestCase):
    """消息中心：群聊单独一栏、每个群一个框，不和群里那个人的私信混在一起。"""

    def test_group_messages_are_kept_apart(self):
        from app.api import Api
        db = make_db()
        db.add_message(kind="dm", ext_id="d1", user_name="雨.", content="在吗", status="replied", reason="")
        db.add_message(kind="group", ext_id="g1", user_name="雨.", content="@雨雨 在吗", status="replied", reason="",
                       video_title="群聊「瑾瑾内部测试群」")
        db.add_message(kind="at", ext_id="a1", user_name="小红", content="@雨雨 看", status="replied", reason="")
        c = db.message_counts()
        self.assertEqual((c["dm_count"], c["group_count"], c["at_count"]), (1, 1, 1))
        self.assertEqual([m["kind"] for m in db.messages("group")], ["group"])
        self.assertEqual([m["kind"] for m in db.messages("dm")], ["dm"])
        items = {m["ext_id"]: m for m in Api(db, mock.Mock()).get_messages("all")["data"]["items"]}
        self.assertEqual(items["g1"]["group"], "瑾瑾内部测试群")
        self.assertEqual(items["d1"]["group"], "")
        js = (Path(__file__).resolve().parent.parent / "web" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn('["group", "群聊", c.group_count]', js)
        self.assertIn("`group:${m.group", js)                       # 按群分框，不按发消息的人


class SentMediaTests(unittest.TestCase):
    """私信 / 群聊里别人自己发的图片、视频：看懂了再回；她自己发不了图，不能写“〔图片〕”假装发了。"""

    VIDEO_MSG = ('<div data-e2e="msg-item-content" id="v"><div class="MessageItemVideocontainer">'
                 '<img src="https://p3-im.douyinpic.com/cover.jpg"><span class="MessageItemVideoplayIcon"></span>'
                 '<video src="https://v26-im.douyinvod.com/obj/abc/video.mp4"></video></div></div>')
    SHARE_MSG = ('<div data-e2e="msg-item-content" id="s"><div class="MessageItemShareAwemecontainer">'
                 '<img src="https://p3/c.jpg"><span class="MessageItemShareAwemeplayIcon"></span></div></div>')
    IMAGE_MSG = ('<div data-e2e="msg-item-content" id="i"><div class="MessageItemImageImageBox">'
                 '<img class="commonMyImageimgReal" src="https://p3-im.douyinpic.com/pic.jpg"></div></div>')

    def test_tells_sent_video_from_shared_video_and_image(self):
        try:
            pw, br = _launch()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"没有可用的浏览器：{e}")
        from app.douyin.inbox import Inbox
        from app.douyin.selectors import DEFAULT_SELECTORS
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib.b.sel = dict(DEFAULT_SELECTORS)
        try:
            page = br.new_page()
            page.set_content(self.VIDEO_MSG + self.SHARE_MSG + self.IMAGE_MSG)
            v = ib._classify(page.locator("#v"), "")
            cover = ib._cover_of(page.locator("#v"))
            sh = ib._classify(page.locator("#s"), "")[0]
            im = ib._classify(page.locator("#i"), "")
        finally:
            br.close()
            pw.stop()
        self.assertEqual(v, ("video", "https://v26-im.douyinvod.com/obj/abc/video.mp4"))
        self.assertEqual(cover, "https://p3-im.douyinpic.com/cover.jpg")
        self.assertEqual(sh, "share")                                             # 分享的作品卡片不是“发了视频”
        self.assertEqual(im, ("image", "https://p3-im.douyinpic.com/pic.jpg"))

    def test_watch_a_sent_video(self):
        from app.douyin import media
        self.assertEqual(media.frame_times(8, 4), [1.0, 3.0, 5.0, 7.0])
        self.assertEqual(media.frame_times(0), [0.0])
        self.assertIsNone(media.watch_url(lambda u: (403, b""), "https://x/video.mp4"))
        self.assertIsNone(media.watch_url(lambda u: (200, b"x"), "blob:https://douyin"))
        with mock.patch.object(media, "watch_file", return_value={"duration": 6.0, "frames": [b"j"], "speech": "看我家猫"}):
            got = media.watch_url(lambda u: (200, b"mp4"), "https://x/video.mp4")
        self.assertEqual(got["speech"], "看我家猫")
        from app.douyin.inbox import Inbox
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib.fetch_image = mock.Mock(return_value=b"cover")
        ib._dump_once = mock.Mock()
        with mock.patch.object(media, "watch_url", return_value=None):
            got = ib.fetch_video({"url": "https://x/v.mp4", "cover": "https://x/c.jpg"})
        self.assertEqual((got["frames"], got["cover_only"]), ([b"cover"], True))       # 视频下不来：至少看封面

    def test_dm_reply_watches_the_video_first(self):
        from app.agent.brain import Draft
        from app.agent.runner import Agent
        db = make_db()
        agent = Agent(db)
        agent.brain = mock.Mock()
        agent.brain.reply_dm.return_value = Draft(text="哈哈好可爱", ok=True, reason="", cost=0.0, tokens=0)
        inbox = mock.Mock()
        inbox.reply_dm.return_value = True
        inbox.fetch_video.return_value = {"frames": [b"f1", b"f2"], "speech": "看我家猫", "duration": 12.0, "cover_only": False}
        it = {"ext_id": "dm_v", "user": "小红", "text": "[发了一段视频]\n你看", "shares": [],
              "videos": [{"url": "https://x/v.mp4", "cover": ""}]}
        mid = db.add_message(kind="dm", ext_id="dm_v", user_name="小红", content=it["text"], status="pending", reason="")
        agent._handle_incoming(inbox, mid, it, "dm", db.rules())
        inbox.fetch_video.assert_called_once()
        kw = agent.brain.reply_dm.call_args.kwargs
        self.assertTrue(kw["video"]["uploaded"])
        self.assertEqual(kw["video"]["speech"], "看我家猫")
        self.assertEqual(kw["frames"], [b"f1", b"f2"])
        from app.agent.brain import uploaded_video_note
        self.assertIn("你已经完整看过了", uploaded_video_note(kw["video"], True))
        self.assertIn("只看到了封面", uploaded_video_note({"uploaded": True, "cover_only": True}, True))
        self.assertIn("没能打开", uploaded_video_note({"uploaded": True, "unreadable": True}, False))

    def test_group_looks_at_what_they_sent_right_before_at(self):
        from app.agent.runner import Agent
        msgs = [{"from_me": False, "sender": "小明", "kind": "image", "url": "a"},
                {"from_me": False, "sender": "小红", "kind": "image", "url": "b"},
                {"from_me": False, "sender": "小红", "kind": "video", "url": "c"},
                {"from_me": False, "sender": "小红", "kind": "text", "text": "@雨雨 看看这个"}]
        self.assertEqual([x["url"] for x in Agent.sent_before(msgs, msgs[-1])], ["b", "c"])   # 小明那张不算

    def test_she_never_fakes_sending_a_picture(self):
        from app.agent.safety import clean_reply
        self.assertEqual(clean_reply("好嘞，我这就发给你看看\n〔图片〕"), "好嘞，我这就发给你看看")
        self.assertEqual(clean_reply("[截图] 你看"), "你看")
        self.assertEqual(clean_reply("[比心]爸爸"), "[比心]爸爸")                    # 抖音自带的小表情照留

    def test_owner_can_get_the_jianying_screenshot(self):
        from app.agent.commands import Ctx, OwnerCommands
        d = Path(tempfile.mkdtemp())
        (d / "20261122_145836_04_drafts_missing.png").write_bytes(b"png")
        agent = mock.Mock(current={})
        agent.db = make_db()
        oc = OwnerCommands(agent)
        inbox = mock.Mock()
        inbox.send_dm_file.return_value = True
        ctx = Ctx(owner={"name": "雨."}, name="雨.", call="爸爸", mid=1, request="把剪映截图发我",
                  rules={"owner_cmd_allow": ["tools"]})
        with mock.patch("app.edit.jy_auto.shots_dir", return_value=d):
            ok, msg = oc.run_tool(inbox, "send_screenshot", {}, ctx)
            self.assertTrue(ok)
            self.assertEqual(inbox.send_dm_file.call_args.args, ("雨.", d / "20261122_145836_04_drafts_missing.png"))
            ctx.channel = "group"
            ok, msg = oc.run_tool(inbox, "send_screenshot", {}, ctx)
            self.assertFalse(ok)                                                   # 群里不发截图



class RealGroupAndUploadTests(unittest.TestCase):
    """2026-11-22 你发来的真实页面：群里昵称后面跟着“群主”标签、引用视频卡片的写法；私信里别人发的图片 / 视频
    是解密后直接写在页面里的（data:image），视频气泡里没有视频地址。"""

    GROUP_MSG = ('<div class="messageMessageBoxmessageBox"><div class="messageMessageBoxcontentBox">'
                 '<div data-apm-action="个人页卡片"><div class="commonIMAvataravatarContainer"><img src="https://p11/a.webp"></div></div>'
                 '<div class="MessageBoxContentcolumnBox"><div class="MessageBoxMessageTitletitleWrapper">'
                 '<div class="MessageBoxMessageTitleavatarName MessageBoxMessageTitleclickable">雨.</div>'
                 '<div class="commonBaseTagbaseTag MessageBoxMessageTitleroleTag">群主</div></div>'
                 '<div class="MessageBoxContentrowBox"><div data-e2e="msg-item-content" id="{id}">{body}</div></div>'
                 '</div></div></div>')
    TEXT = ('<div class="MessageItemTextcontainer"><span class="TextMessageTextpureText">{t}</span></div>')
    SHARE = ('<div class="MessageItemShareAwemecontainer"><img src="https://p3/cover.jpeg">'
             '<p class="MessageItemShareAwemeauthorName">方了个方</p></div>')
    QUOTED = ('<div class="MessageBoxRefContainerrefContainer"><div class="MessageItemTextcontainer">'
              '<span class="TextMessageTextpureText">帮我倒出这个视频文案并改写</span></div>'
              '<div class="MessageBoxRefContainerrefTextContainer"><div class="MessageItemShareAwemerefContainer">'
              '<span class="MessageItemShareAwemerefText">雨.：[分享视频]</span><div class="MessageItemShareAwemerefPreview">'
              '<img alt="[分享视频]" src="https://p3/cover.jpeg" class="MessageItemShareAwemerefImage"></div></div></div></div>')

    def _page(self, html):
        try:
            pw, br = _launch()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"没有可用的浏览器：{e}")
        page = br.new_page()
        page.set_content(html)
        self.addCleanup(pw.stop)
        self.addCleanup(br.close)
        from app.douyin.inbox import Inbox
        from app.douyin.selectors import DEFAULT_SELECTORS
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib.b.sel = dict(DEFAULT_SELECTORS)
        ib.b.page = page
        ib._dump_once = mock.Mock()
        return page, ib

    def test_owner_name_without_the_group_owner_tag(self):
        html = (self.GROUP_MSG.replace("{id}", "a").replace("{body}", self.SHARE)
                + self.GROUP_MSG.replace("{id}", "b").replace("{body}", self.TEXT.replace("{t}", "@偷吃大肥鱼的白米饭 帮我导出这视频的文案"))
                + self.GROUP_MSG.replace("{id}", "c").replace("{body}", self.QUOTED))
        page, ib = self._page(html)
        self.assertEqual(ib._sender_info(page.locator("#b"))["name"], "雨.")          # 以前读成“雨. 群主”，认不出是主人
        self.assertEqual(ib._sender_info(page.locator("#b"))["role"], "群主")
        qm = ib._quote_media(page.locator("#c"))
        self.assertTrue(qm["card"])                                                    # 引用了一张视频卡片
        self.assertTrue(ib._has_text_bubble(page.locator("#c")))
        body, quote = ib._quote_of(page.locator("#c"), " ".join(page.locator("#c").inner_text().split()))
        self.assertEqual((body, quote), ("帮我倒出这个视频文案并改写", "雨.：[分享视频]"))
        from app.douyin.inbox import clean_sender
        self.assertEqual(clean_sender("雨. 群主"), "雨.")
        self.assertEqual(clean_sender("小明 管理员", ["管理员"]), "小明")
        self.assertEqual(clean_sender("群主大人"), "群主大人")

    def test_quoted_card_points_at_the_card_shared_just_before(self):
        from app.douyin.inbox import Inbox
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        ib._dump_once = mock.Mock()
        card = object()
        earlier = [{"kind": "share", "url": "", "el": card, "sender": "雨.", "text": "方了个方"}]
        item = {}
        ib._quote_extras(item, {"text": "雨.：[分享视频]", "img": "", "card": True, "vid": ""}, earlier)
        self.assertIs(item["quote_of_el"], card)                                       # 点它就知道是哪个视频
        earlier[0]["url"] = "https://www.douyin.com/video/7300000000000000001"
        item = {}
        ib._quote_extras(item, {"text": "雨.：[分享视频]", "img": "", "card": True, "vid": ""}, earlier)
        self.assertEqual(item["quote_url"], "https://www.douyin.com/video/7300000000000000001")

    def test_group_command_gets_the_video_shared_right_before(self):
        from app.agent.runner import Agent
        url = "https://www.douyin.com/video/7300000000000000002"
        msgs = [{"from_me": False, "sender": "小明", "kind": "share", "url": "https://x/other"},
                {"from_me": False, "sender": "雨.", "kind": "share", "url": url, "text": "方了个方"},
                {"from_me": False, "sender": "雨.", "kind": "text", "text": "@雨雨 帮我导出这视频的文案"}]
        self.assertEqual(Agent.shared_before(msgs, msgs[-1]), [{"url": url, "title": "方了个方"}])
        self.assertEqual(Agent.shared_before(msgs[:1] + msgs[2:], msgs[2]), [])        # 别人分享的不算

        db = make_db()
        a = Agent(db)
        db.save_friend("MS4wLjABAAAAown", {"nickname": "雨.", "mutual": True})
        db.save_owners([{"name": "雨.", "call": "爸爸", "enabled": True}])
        a.commands = mock.Mock()
        a.commands.wanted.return_value = True
        a.commands.handle_group.return_value = types.SimpleNamespace(ok=True, text="收到", parts=["收到"], cost=0.0, tokens=0)
        ib = mock.Mock()
        ib.group_rows = [{"name": "瑾瑾内部测试群", "unread": True, "preview": "", "at_me": True}]
        for m in msgs:
            m["sender_uid"] = "MS4wLjABAAAAown" if m["sender"] == "雨." else ""
        ib.fetch_groups.return_value = [{"group": "瑾瑾内部测试群", "msgs": msgs, "at_me_preview": True}]
        ib.reply_group.return_value = True
        ib.last_reply_note = ""
        rules = dict(db.rules(), persona_name="雨雨")
        self.assertEqual(a._process_groups(ib, rules), 1)
        it = a.commands.handle_group.call_args.args[2]
        self.assertEqual(it["shares"], [{"url": url, "title": "方了个方"}])            # “这视频”就是刚分享的那个
        self.assertEqual(it["user"], "雨.")

    def test_pictures_written_into_the_page_can_be_seen(self):
        import base64
        import io
        from PIL import Image
        from app.douyin.inbox import Inbox, data_url_bytes, is_image_ref
        buf = io.BytesIO()
        Image.new("RGB", (40, 30), (200, 10, 10)).save(buf, "WEBP")
        url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()   # 网页上标的是 png，其实是 webp
        self.assertEqual(data_url_bytes(url), buf.getvalue())
        self.assertTrue(is_image_ref(url) and is_image_ref("https://p3/x.jpg"))
        self.assertFalse(is_image_ref("about:blank"))
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        jpg = ib.fetch_image(url)
        self.assertTrue(jpg and jpg[:2] == b"\xff\xd8")
        ib.b.ctx.request.get.assert_not_called()                                      # 不用下载

    def test_sent_video_is_played_and_captured_while_the_chat_is_open(self):
        import base64
        import shutil
        import subprocess
        try:
            from app.douyin.media import _ffmpeg
            ff = _ffmpeg()
        except Exception:  # noqa: BLE001
            ff = shutil.which("ffmpeg")
        if not ff:
            self.skipTest("没有 ffmpeg")
        d = Path(tempfile.mkdtemp())
        mp4 = d / "t.mp4"
        r = subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=4:size=160x120:rate=10",
                            "-pix_fmt", "yuv420p", str(mp4)], capture_output=True)
        if r.returncode or not mp4.exists():
            self.skipTest("ffmpeg 做不出测试视频")
        bubble = ('<div data-e2e="msg-item-content" id="v"><div class="MessageItemVideovideoBox" style="width:200px;height:112px">'
                  '<img src="data:image/png;base64,iVBORw0KGgo="><img class="MessageItemVideopostImage" src="data:image/png;base64,iVBO">'
                  '</div></div>')
        page, ib = self._page(bubble)
        ib.b.pause = lambda *a, **k: None
        ib._dm_panel_open = lambda: True
        page.evaluate("""(b64) => {
          const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
          const url = URL.createObjectURL(new Blob([bytes], {type: 'video/mp4'}));
          document.querySelector('#v div').addEventListener('click', () => {
            const m = document.createElement('div'); m.id = 'player';
            m.style.cssText = 'position:fixed;inset:0;background:#000;z-index:9';
            const v = document.createElement('video'); v.src = url; v.muted = true; v.style.cssText = 'width:320px;height:240px';
            m.appendChild(v); document.body.appendChild(m);
            document.addEventListener('keydown', e => { if (e.key === 'Escape') m.remove(); }, {once: true});
          });
        }""", base64.b64encode(mp4.read_bytes()).decode())
        from app.douyin import media
        from app.douyin.inbox import Inbox
        Inbox._video_cache.clear()
        m = {"kind": "video", "url": "", "cover": "data:image/png;base64,iVBORw0KGgo=", "el": page.locator("#v")}
        with mock.patch.object(media, "video_speech", return_value="小狗好可爱"):
            got = ib.capture_video(m)
        self.assertEqual((got["how"], len(got["frames"]), round(got["duration"])), ("page", 4, 4))
        self.assertEqual(got["speech"], "小狗好可爱")
        self.assertFalse(page.evaluate("() => !!document.getElementById('player')"))   # 看完关掉了播放器
        out = ib.fetch_video({"url": "", "cover": m["cover"], "got": got})
        self.assertEqual((len(out["frames"]), out["cover_only"]), (4, False))
        # 取不出视频内容（边下边放的那种）：改成一帧帧截播放器
        Inbox._video_cache.clear()
        import app.douyin.inbox as inbox_mod
        with mock.patch.object(inbox_mod, "VIDEO_BLOB_JS", "async (v, max) => ({err: 'TypeError: Failed to fetch'})"):
            got = ib.capture_video(m)
        self.assertEqual((got["how"], len(got["frames"]), got["speech"]), ("screen", 4, ""))
        from app.agent.brain import uploaded_video_note
        self.assertIn("没听到声音", uploaded_video_note({"uploaded": True, "duration_s": 4, "no_audio": True}, True))


class ShortTaskRepliesTests(unittest.TestCase):
    """开始做事时只说“收到”、问进度只说进度、做完私信详情；群里说得更少。"""

    def _oc(self, jobs=()):
        from app.agent.commands import OwnerCommands
        agent = mock.Mock(current={})
        tj = mock.Mock()
        tj.list.return_value = list(jobs)
        tj.start_one.return_value = {"id": "x1"}
        agent.tool_jobs.return_value = tj
        agent.db, agent.memory = make_db(), None
        agent._send_dm_parts.return_value = (True, 1)
        return OwnerCommands(agent), agent

    def _ctx(self, request, channel="dm"):
        from app.agent.commands import Ctx
        return Ctx(owner={"name": "雨."}, name="雨.", call="爸爸", mid=1, request=request, rules={"owner_cmd_allow": ["tools"]},
                   channel=channel, group="家人群" if channel == "group" else "",
                   shares=[{"url": "https://www.douyin.com/video/7300000000000000009"}])

    def _plan(self, oc, ctx, steps):
        oc.a.brain.command_step.side_effect = [(x, 0.0) for x in steps]
        return oc._plan(None, ctx, "")

    def test_start_says_only_received(self):
        long = "倒完改一版小女孩能读的，1.4倍速、音量90%对吧 我记着呢，马上弄"
        for channel, want in (("group", "收到～做完私信你"), ("dm", "开始做啦\n做完私信你")):
            oc, agent = self._oc()
            ctx = self._ctx("帮我导出这视频的文案改写后用剪映配音，音色小女孩，语速1.4倍，音量90%", channel)
            final, asked, refused = self._plan(oc, ctx, [
                {"tool": "voiceover", "args": {"video": "shared", "voice": "小女孩", "speed": 1.4, "volume": 90},
                 "say": "这个视频文案我马上倒，倒完改写成小女孩口吻，剪映里用童声音色读"},
                {"tool": "finish", "args": {"text": long}}])
            self.assertEqual(final, want)
            if channel == "dm":
                self.assertEqual(agent._send_dm_parts.call_args.args[2], ["收到～"])   # 先回的那句也不复述要求

    def test_progress_question_gets_only_progress(self):
        from app.agent.commands import control_word
        job = {"id": "j1", "kind": "voiceover", "status": "running", "title": "猫", "stage": "在剪映里：选音色",
               "progress": 0.4, "paused": False, "who": "雨.", "uses_jianying": True}
        oc, _ = self._oc([job])
        for q in ("进度多少", "做到哪了", "好了吗", "@雨雨 还要多久"):
            self.assertEqual(control_word(q), "progress", q)
        self.assertEqual(oc.busy_answer(self._ctx("进度多少")), "文案配音 40%\n做完私信你")
        self.assertTrue(oc.wanted({"name": "雨.", "cmd": 1}, {"text": "好了吗"}, {"owner_cmd_allow": ["tools"]}))
        self.assertEqual(control_word("好了吗 再帮我下载一个视频"), "")

    def test_group_chat_answer_is_one_short_line(self):
        oc, _ = self._oc()
        ctx = self._ctx("@雨雨 帮我看看这个", "group")
        ctx.steps = []
        out = oc._short_final(ctx, "哈哈这个我看过\n超可爱的那只猫\n后面还有一段特别好笑", False, False)
        self.assertEqual(out, "哈哈这个我看过")


class JianyingEditorWindowTests(unittest.TestCase):
    """2026-11-22：草稿点开了，剪辑页面是另一个窗口；她一直盯着藏起来的首页窗口找“导出”，一分半钟后放弃了。"""

    def _screen(self):
        from app.edit.jy_auto import Screen
        scr = Screen(100, mock.Mock(), Path(tempfile.mkdtemp()))
        return scr

    def test_follows_the_editor_window(self):
        from app.edit import desktop
        scr = self._screen()
        switched = []
        scr.on_switch = switched.append
        wins = [(200, "因为运动鞋最伤 1122-164920", 2560 * 1392)]       # 首页那个窗口藏起来了
        with mock.patch.object(desktop, "app_windows", return_value=wins), \
                mock.patch.object(desktop, "is_visible", return_value=False):
            scr._follow()
        self.assertEqual((scr.hwnd, switched), (200, [200]))
        with mock.patch.object(desktop, "app_windows", return_value=wins + [(300, "积分", 600 * 400)]):
            scr._follow()
        self.assertEqual(scr.hwnd, 200)                                           # 小弹窗不跟
        with mock.patch.object(desktop, "app_windows", side_effect=desktop.DesktopError("不是 Windows")):
            scr._follow()                                                          # 读不到窗口：照旧

    def test_editor_recognised_without_the_export_button(self):
        from PIL import Image
        from app.edit import desktop
        scr = self._screen()
        scr.size = (2560, 1392)
        scr.img = Image.new("RGB", scr.size)
        box = lambda x, y: (x, y, x + 60, y + 20)                                # noqa: E731
        scr.items = [{"text": "播放器-时间线01", "box": box(640, 50)}, {"text": "草稿参数", "box": box(1960, 50)}]
        self.assertTrue(scr.editor_mark())                                        # “导出”没认出来：认出两个剪辑页面的字也算
        scr.items = [{"text": "开始创作", "box": box(300, 300)}]
        with mock.patch.object(desktop, "ocr", return_value=[{"text": "导出", "box": (4860, 20, 4900, 50), "score": 0.9}]):
            hit = scr.editor_mark("1122-164920")                                  # 最上面一条放大两倍再认
        self.assertEqual(hit["box"], (2430, 10, 2450, 25))
        with mock.patch.object(desktop, "ocr", return_value=[{"text": "因为运动鞋最伤1122-164920", "box": (2300, 20, 2900, 50)}]):
            self.assertTrue(scr.editor_mark("1122-164920"))                       # 认出标题里的草稿名
        with mock.patch.object(desktop, "ocr", return_value=[]):
            self.assertIsNone(scr.editor_mark("1122-164920"))
            self.assertEqual(scr.where(), "home")


class JianyingVoiceSearchIconTests(unittest.TestCase):
    """“朗读”分类那一排右边的三个小图标（展开 / 放大镜 / 筛选）没有字：按你录的视频里那一排截图找放大镜。"""

    def test_finds_the_magnifier_on_the_real_row(self):
        from PIL import Image
        from app.edit.jy_auto import Screen, _Run
        row = Image.open(Path(__file__).parent / "fixtures" / "jianying_voice_chips.png")
        img = Image.new("RGB", (2560, 1440), (30, 30, 30))
        img.paste(row, (1900, 86))
        scr = Screen(1, mock.Mock(), Path(tempfile.mkdtemp()))
        scr.img, scr.size = img, img.size
        b = lambda t, x0, x1: {"text": t, "box": (x0, 98, x1, 114)}               # noqa: E731
        scr.items = [b("收藏", 1972, 1994), b("克隆音色", 2028, 2072), b("热门", 2105, 2128), b("最新", 2160, 2183),
                     b("解说", 2216, 2239), b("影视动漫", 2273, 2318), b("超仿真", 2367, 2401)]
        r = _Run.__new__(_Run)
        r.scr = scr
        spots = r._search_icons(r._chips())
        self.assertEqual(len(spots), 3)
        x, y = spots[1]                                                            # 右边第二个是放大镜
        self.assertTrue(2475 <= x <= 2495 and y == 106, spots)


class OwnerFollowUpTests(unittest.TestCase):
    """2026-11-22 晚上的截图：问“这是什么东西”她说图没打开；音色读成了“选用小女孩”；配音失败的私信带着截图路径。"""

    def test_asking_about_an_earlier_picture_brings_it_back(self):
        from app.douyin.inbox import recent_image
        pic = "data:image/png;base64,UklGRrp3"
        msgs = [{"from_me": False, "kind": "image", "url": pic, "text": ""},
                {"from_me": True, "kind": "text", "text": "不是大肥鱼，爸爸你记混啦"}]
        self.assertEqual(recent_image(msgs, "这是什么东西"), pic)
        self.assertEqual(recent_image(msgs, "今天好累呀"), "")                       # 没问图：不翻
        quoted = [{"from_me": False, "kind": "text", "text": "这个你不能打开吗", "quote_img": pic}]
        self.assertEqual(recent_image(quoted, "你看看"), pic)

    def test_voice_name_and_clone(self):
        from app.agent.commands import voice_opts
        o = voice_opts("帮我导出这视频的文案改写后用剪映配音，音色选用小女孩，语速1.4倍，音量90%")
        self.assertEqual((o["voice"], o["speed"], o["volume"]), ("小女孩", 1.4, 90.0))
        self.assertNotIn("clone", o)
        self.assertEqual(voice_opts("音色选择知性女声")["voice"], "知性女声")
        o = voice_opts("用我克隆的喜喜配音")
        self.assertEqual((o["voice"], o["clone"]), ("喜喜", True))
        self.assertTrue(voice_opts("音色用喜喜", clones=["喜喜"])["clone"])

    def test_failure_report_has_no_screenshot_path(self):
        from app.agent.commands import job_report
        err = ("在剪映里“选音色「小女孩」”这一步没做成：剪映的音色库里搜不到「小女孩」（截图：D:\\\\AI也要刷抖音\\\\data\\\\x.png）。"
               "配音稿已经放在剪映草稿「她的配音稿 猫 1122-1000」里了")
        text = job_report({"status": "failed", "error": err}, "文案配音")
        self.assertNotIn("截图", text)
        self.assertNotIn("D:\\\\", text)
        self.assertTrue(text.startswith("文案配音没成功\n卡在“选音色「小女孩」”"))


class JianyingStartButtonTests(unittest.TestCase):
    """2026-11-22 18:51：音色选好了，“开始朗读”青底白字认不出来，说“没找到按钮”。按颜色也要找得到它。"""

    def test_finds_the_cyan_start_button_on_the_real_row(self):
        from PIL import Image
        from app.edit import desktop
        from app.edit.jy_auto import Screen, _Run, cyan_button
        row = Image.open(Path(__file__).parent / "fixtures" / "jianying_start_row.png")
        img = Image.new("RGB", (2560, 1392), (30, 30, 30))
        img.paste(row, (1940, 960))
        scr = Screen(1, mock.Mock(), Path(tempfile.mkdtemp()))
        scr.img, scr.size = img, img.size
        scr.items = [{"text": "朗读跟随文本更新", "box": (1972, 978, 2062, 992)}]  # “开始朗读”这几个字没认出来
        r = _Run.__new__(_Run)
        r.scr = scr
        with mock.patch.object(desktop, "ocr", return_value=[]):
            go = r._find_start()
        self.assertIsNotNone(go)
        x, y = desktop.center(go)
        self.assertTrue(2480 <= x <= 2525 and 978 <= y <= 992, go["box"])
        toggle = Image.new("RGB", (2560, 1392), (30, 30, 30))
        toggle.paste((0, 193, 205), (2503, 657, 2539, 673))                     # “等比缩放”那种青色小开关不算
        self.assertIsNone(cyan_button(toggle, (2176, 487, 2560, 1392)))


class VoiceoverPhrasingTests(unittest.TestCase):
    """2026-11-22 19:18：配音生成了，可剪映关不掉，后面“拼接整齐、字幕对齐”那一步没做；断句也要像正常说话。"""

    def test_sentences_read_like_normal_speech(self):
        from app.edit.voiceover import split_for_tts
        t = ("娃跑不过、撞不过、射门还飘？想让他球场表现猛涨，记住这五点。第一，\n启动快如火箭。"
             "别练长跑，练五到十米爆炸启动，边路超车、门前抢点，一步弹射甩开防守，冲刺回追都比别人快半拍。"
             "第二，对抗稳如墙。好。他说：“今天天气真好。我们去公园吧！”然后走了。")
        s = split_for_tts(t)
        self.assertIn("第一，启动快如火箭。", s)                      # 换行把半句断开了：接上
        self.assertNotIn("好。", s)                                    # 一两个字的不单独读，和下一句一起读
        self.assertIn("好。他说：“今天天气真好。我们去公园吧！”然后走了。", s)  # 引号里的不切
        long = [x for x in s if x.startswith("别练长跑")][0]
        self.assertTrue(long.endswith("，") or long.endswith("。"))     # 太长的在逗号处切，不在词中间
        self.assertTrue(all(len(x) <= 36 for x in s))

    def test_captions_follow_the_voice(self):
        from app.edit.voiceover import caption_parts
        self.assertEqual(caption_parts("第一，启动快如火箭。", 1.0, 2.0), [("第一，启动快如火箭。", 1.0, 2.0)])
        parts = caption_parts("别练长跑，练五到十米爆炸启动，边路超车、门前抢点，一步弹射甩开防守。", 1.0, 6.0)
        self.assertEqual([p[0] for p in parts], ["别练长跑，练五到十米爆炸启动，", "边路超车、门前抢点，", "一步弹射甩开防守。"])
        self.assertEqual(parts[0][1], 1.0)
        for (_, a, d), (_, b, _) in zip(parts, parts[1:]):
            self.assertAlmostEqual(a + d, b, places=2)                   # 首尾相接
        self.assertAlmostEqual(parts[-1][1] + parts[-1][2], 7.0, places=2)  # 盖满这一句配音

    def test_closes_the_editor_window_too(self):
        from app.edit import jy_auto
        open_w = {11, 22}                                                 # 11 首页（藏着），22 剪辑页面（标题是草稿名）
        closed = []

        def close(h):
            closed.append(h)
            open_w.discard(h)
        clock = FakeClock()
        with mock.patch.object(jy_auto.desktop, "app_windows", side_effect=lambda *a, **k: [(h, "", 1) for h in sorted(open_w)]), \
                mock.patch.object(jy_auto.desktop, "find_window", return_value=0), \
                mock.patch.object(jy_auto.desktop, "close", side_effect=close), \
                mock.patch.object(jy_auto.desktop, "process_running", return_value=False), \
                mock.patch.object(jy_auto, "time", clock):
            jy_auto._close_jianying(30)
        self.assertEqual(sorted(closed), [11, 22])

    def test_audio_made_but_jianying_stuck_open_still_goes_on(self):
        from app.edit import jy_auto
        r = jy_auto._Run.__new__(jy_auto._Run)
        r.say, r.info, r.got = (lambda t: None), {}, [Path("a.wav")]
        with mock.patch.object(jy_auto, "_close_jianying", side_effect=jy_auto.AutoError("剪映开着、关不掉")):
            r._p_close()
        self.assertEqual(r.phase, "done")
        self.assertTrue(r.info["left_open"])
        r.got = []
        with mock.patch.object(jy_auto, "_close_jianying", side_effect=jy_auto.AutoError("剪映开着、关不掉")):
            with self.assertRaises(jy_auto.AutoError):
                r._p_close()



class JianyingVoiceSpeedTests(unittest.TestCase):
    """点选中的音色卡片右边的调节按钮，语速、音量按主人命令里的数设（成品草稿里就不再调一遍）。"""
    _run = JianyingAutoTests._run

    def test_sets_speed_and_volume_in_the_voice_settings(self):
        got, ui = self._run(voice="小女孩", library={"热门": ["小女孩"]}, settings={"speed": 1.4, "volume": 90})
        self.assertEqual(ui["val"], {"语速": "1.4x", "音量": "90%"})
        self.assertTrue(ui["info"]["speed_set"] and ui["info"]["volume_set"])
        self.assertFalse(ui.get("settings"))                                    # 调完收起小窗
        self.assertEqual(len(got), 2)

    def test_default_speed_is_left_alone(self):
        got, ui = self._run(voice="小女孩", library={"热门": ["小女孩"]}, settings={"speed": 1.0, "volume": 100})
        self.assertEqual(ui["val"], {"语速": "1.0x", "音量": "100%"})
        self.assertNotIn("speed_set", ui["info"])

    def test_finds_the_settings_button_on_the_real_card(self):
        from PIL import Image
        from app.edit.jy_auto import Screen, _Run
        card = Image.open(Path(__file__).parent / "fixtures" / "jianying_voice_card.png")
        img = Image.new("RGB", (2560, 1392), (30, 30, 30))
        img.paste(card, (1960, 128))
        scr = Screen(1, mock.Mock(), Path(tempfile.mkdtemp()))
        scr.img, scr.size = img, img.size
        r = _Run.__new__(_Run)
        r.scr = scr
        x, y = r._settings_button({"text": "小...", "box": (2012, 152, 2042, 168)})
        self.assertTrue(2080 <= x <= 2092 and y == 160, (x, y))                # 星星右边那个调节按钮


class SharedVideoAndDraftFixTests(unittest.TestCase):
    """2026-11-22 20:14：主人在群里分享的视频读成了页面上原来那个视频；配音生成了，拼成品时
    “截取的素材时间范围超出了素材时长”；点音色调节按钮点到了旁边的卡片上。"""

    def test_modal_id_wins_over_the_page_video(self):
        from app.douyin.inbox import video_url
        self.assertEqual(video_url("https://www.douyin.com/video/7709100474327027110?modal_id=7600000000000000001"),
                         "https://www.douyin.com/video/7600000000000000001")
        self.assertEqual(video_url("https://www.douyin.com/video/7709100474327027110"),
                         "https://www.douyin.com/video/7709100474327027110")

    def test_click_that_stays_on_the_old_video_is_not_the_answer(self):
        from app.douyin.inbox import Inbox
        ib = Inbox.__new__(Inbox)
        ib.b = mock.Mock()
        page = ib.b.page
        urls = iter(["https://www.douyin.com/video/7709100474327027110",                 # 点之前
                     "https://www.douyin.com/video/7709100474327027110?previous=im"])     # 点之后（没打开新的）
        type(page).url = mock.PropertyMock(side_effect=lambda: next(urls, "https://www.douyin.com/video/7709100474327027110"))
        page.context.expect_page.side_effect = RuntimeError("没开新标签页")
        ib._aweme_ids_on_page = mock.Mock(return_value=set())
        ib._dump_once = mock.Mock()
        self.assertEqual(ib._video_url_by_click(mock.Mock(), "dm_share_click"), "")

    def test_audio_range_never_goes_past_the_file(self):
        from app.edit import jianying
        got = {}

        class Mat:
            def __init__(self, path):
                self.duration = 2_088_000

        def seg(material, target, source_timerange=None, volume=1.0):
            got.update(material=material, target=target, source=source_timerange)
            return object()
        jy = types.SimpleNamespace(AudioMaterial=Mat, AudioSegment=seg, trange=lambda a, b: (a, b))
        b = jianying.DraftBuilder.__new__(jianying.DraftBuilder)
        b.jy, b.count = jy, 0
        b.script = mock.Mock()
        b.track = mock.Mock()
        b._slot = lambda track, at, dur: (at, dur)
        b.audio("a.wav", 0.0, 2.09, speed=1.0)
        start, length = got["source"]
        self.assertLessEqual(start + length, 2_088_000)
        self.assertIsInstance(got["material"], Mat)

    def test_settings_button_uses_the_card_that_was_clicked(self):
        from app.edit.jy_auto import _Run
        r = _Run.__new__(_Run)
        r.settings, r.info, r.search_row = {"speed": 1.4}, {}, 0
        r.say = lambda t: None
        r.hands = mock.Mock()
        r.scr = mock.Mock()
        r.scr.size = (2560, 1392)
        hit = {"text": "小女孩", "box": (2016, 151, 2052, 168)}
        r.scr.items = [{"text": "小...", "box": (2016, 151, 2040, 168)}, {"text": "甜心小女孩", "box": (2168, 151, 2224, 168)}]
        seen = []
        r._settings_button = lambda h: seen.append(h) or (2086, 159)
        r._set_number = mock.Mock(return_value=True)
        r._voice_settings(hit)
        self.assertIs(seen[0], hit)
        self.assertEqual(r.scr.click.call_args_list[0].args[0]["box"][:2], (2086, 159))


class JianyingOpenFinalTests(unittest.TestCase):
    """2026-11-22 20:45：语速那一行认成了“营速”；20:46 成品草稿结尾的数字认错，没在剪映里打开。"""
    _run = JianyingAutoTests._run

    def test_real_popup_only_has_speed_and_label_misread(self):
        got, ui = self._run(voice="小女孩", library={"热门": ["小女孩"]}, settings={"speed": 1.4, "volume": 90},
                            popup="real")
        self.assertEqual(ui["val"]["语速"], "1.4x")                               # 认成“营速”也找得到那个数字框
        self.assertTrue(ui["info"]["speed_set"])
        self.assertFalse(ui["info"]["volume_set"])                               # 音量在成品草稿里调
        self.assertFalse(ui.get("settings"))

    def test_final_draft_found_even_when_its_tail_is_misread(self):
        from app.edit.jy_auto import find_draft, newest_like
        name = "她的配音 10岁球员的控球与敏捷梯训练｜体 1122-204632"
        b = lambda t, x, y=660: {"text": t, "box": (x, y, x + 80, y + 20)}     # noqa: E731
        items = [b("本地草稿", 246, 520), b("她的配音·...46332", 246), b("她的配音...415", 359), b("1.3M | 00:00", 246, 685)]
        self.assertEqual(find_draft(items, name)["box"][0], 246)                 # 2026-11-22 20:46 的首页：“4632”认成“46332”
        self.assertIsNone(find_draft([b("她的配音稿...4632", 359)], name))
        items = [b("本地草稿", 246, 520), b("她的配音...46", 246), b("她的配音...415", 359)]
        self.assertEqual(newest_like(items, name)["text"], "她的配音...46")       # 结尾认得一塌糊涂：取最新那张
        self.assertIsNone(newest_like([b("本地草稿", 246, 520), b("11月16日", 246), b("她的配音...415", 359)], name))
