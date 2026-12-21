import importlib.util
import pathlib
import unittest
from unittest.mock import Mock, patch

path = pathlib.Path(__file__).parents[1] / "main.py"
spec = importlib.util.spec_from_file_location("guard", path)
mod = importlib.util.module_from_spec(spec)
# avoid AstrBot imports by extracting the pure function? main imports AstrBot; use minimal stubs.
import sys, types
astrbot = types.ModuleType("astrbot"); astrbot.api = types.ModuleType("astrbot.api")
astrbot.api.AstrBotConfig = dict
class Logger:
    def __getattr__(self, _): return lambda *a, **k: None
astrbot.api.logger = Logger()
event = types.ModuleType("astrbot.api.event"); event.AstrMessageEvent = object; event.filter = types.SimpleNamespace()
event.filter.on_llm_response = lambda **k: lambda f: f
event.filter.on_agent_done = lambda **k: lambda f: f
event.filter.on_decorating_result = lambda **k: lambda f: f
components=types.ModuleType("astrbot.api.message_components"); components.Plain=type("Plain",(),{})
star=types.ModuleType("astrbot.api.star"); star.Context=object; star.Star=type("Star",(),{"__init__":lambda self,*a:None})
core=types.ModuleType("astrbot.core"); msg=types.ModuleType("astrbot.core.message"); result=types.ModuleType("astrbot.core.message.message_event_result"); result.ResultContentType=types.SimpleNamespace(LLM_RESULT=1)
sys.modules.update({"astrbot":astrbot,"astrbot.api":astrbot.api,"astrbot.api.event":event,"astrbot.api.message_components":components,"astrbot.api.star":star,"astrbot.core":core,"astrbot.core.message":msg,"astrbot.core.message.message_event_result":result})
spec.loader.exec_module(mod)

class StripTests(unittest.TestCase):
    def test_dsml(self):
        s='before <｜dsml｜ calls><｜dsml｜ invoke name="send_message_to_user">secret</｜dsml｜ invoke></｜dsml｜ calls> after'
        self.assertEqual(mod.strip_tool_markup(s), ("before  after", True))
    def test_tool_ascii(self):
        s='A<|tool_calls_begin|><|tool_call_begin|>function<|tool_sep|>x secret<|tool_call_end|><|tool_calls_end|>B'
        self.assertEqual(mod.strip_tool_markup(s), ("AB", True))
    def test_tool_unicode(self):
        s='A<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>x<｜tool▁calls▁end｜>B'
        self.assertEqual(mod.strip_tool_markup(s), ("AB", True))
    def test_stray_marker(self):
        self.assertEqual(mod.strip_tool_markup('x <|tool_sep|> y'), ('x  y', True))
    def test_only_markup(self):
        self.assertEqual(mod.strip_tool_markup('<|tool_calls_begin|>x<|tool_calls_end|>'), ('', True))
    def test_unchanged(self):
        for s in ('normal text', 'a | b <b>bold</b>', 'angle <thing> ok'):
            self.assertEqual(mod.strip_tool_markup(s), (s, False))
    def test_mixed_segments(self):
        s='one\n\n<｜dsml｜ calls>x</｜dsml｜ calls>\n\ntwo'
        self.assertEqual(mod.strip_tool_markup(s), ('one\n\ntwo', True))

if __name__ == '__main__': unittest.main()


class ExtraTests(unittest.TestCase):
    def test_stray_dsml_tag(self):
        self.assertEqual(mod.strip_tool_markup('好啊<｜dsml｜ invoke name="x">'), ('好啊', True))
    def test_whitespace_untouched(self):
        s = "  一般回覆 \n"
        self.assertEqual(mod.strip_tool_markup(s), (s, False))

    def test_normal_pipes(self):
        s = 'a | b <b>粗</b> <tool> x'
        self.assertEqual(mod.strip_tool_markup(s), (s, False))


import asyncio, types as _t


class _Img:
    pass


def _plain(text):
    p = mod.Plain()
    p.text = text
    return p


class _Event:
    def __init__(self, chain):
        self.result = _t.SimpleNamespace(chain=chain, result_content_type=0)
        self.cleared = False
        self.unified_msg_origin = "test"
    def get_result(self):
        return self.result
    def clear_result(self):
        self.cleared = True
        self.result.chain = []


def _guard(chain):
    plugin = mod.ZhtwGuard.__new__(mod.ZhtwGuard) if hasattr(mod, "ZhtwGuard") else None
    cls = plugin.__class__ if plugin else [v for v in vars(mod).values() if isinstance(v, type) and hasattr(v, "guard")][0]
    obj = cls.__new__(cls)
    obj.config = {}
    obj._s2t = obj._s2twp = None
    ev = _Event(chain)
    asyncio.run(cls.guard(obj, ev))
    return ev


class GuardTests(unittest.TestCase):
    def test_image_only_untouched(self):
        img = _Img()
        ev = _guard([img])
        self.assertFalse(ev.cleared)
        self.assertEqual(ev.result.chain, [img])

    def test_markup_only_cleared(self):
        ev = _guard([_plain('<｜dsml｜ calls><｜dsml｜ invoke name="x">y</｜dsml｜ invoke></｜dsml｜ calls>')])
        self.assertTrue(ev.cleared)

    def test_markup_with_image_keeps_image(self):
        img = _Img()
        ev = _guard([_plain('<|tool_sep|>'), img])
        self.assertFalse(ev.cleared)
        self.assertIn(img, ev.result.chain)

    def test_normal_text_kept(self):
        ev = _guard([_plain('好啊，我去睡了')])
        self.assertFalse(ev.cleared)
        self.assertEqual(ev.result.chain[0].text, '好啊，我去睡了')


class RefTests(unittest.TestCase):
    def test_single_ref(self):
        self.assertEqual(mod.strip_tool_markup("今天天氣不錯～<ref>none</ref>"), ("今天天氣不錯～", True))
    def test_ref_mid_with_space(self):
        self.assertEqual(mod.strip_tool_markup("收到 <ref>無</ref> 謝謝你。"), ("收到 謝謝你。", True))
    def test_multiple_refs(self):
        s = "第一點<ref>a1b2.1</ref>，第二點 <ref>c3d4.5</ref>。<ref>none</ref>"
        self.assertEqual(mod.strip_tool_markup(s), ("第一點，第二點。", True))
    def test_no_ref_untouched(self):
        s = "  沒有引用 \n"
        self.assertEqual(mod.strip_tool_markup(s), (s, False))
    def test_code_block_kept(self):
        s = "看這段<ref>a.1</ref>\n```html\n<ref>keep</ref>\n```\n還有 `<ref>x</ref>` 也留著"
        self.assertEqual(mod.strip_tool_markup(s), ("看這段\n```html\n<ref>keep</ref>\n```\n還有 `<ref>x</ref>` 也留著", True))
    def test_only_code_ref(self):
        s = "`<ref>x</ref>`"
        self.assertEqual(mod.strip_tool_markup(s), (s, False))
    def test_ref_with_tool_marker(self):
        self.assertEqual(mod.strip_tool_markup("好<ref>1</ref><|tool_sep|>"), ("好", True))
    def test_ref_only_cleared(self):
        ev = _guard([_plain("<ref>none</ref>")])
        self.assertTrue(ev.cleared)


class ConvertToTwTests(unittest.TestCase):
    def setUp(self):
        self.plugin = mod.ZhtwGuard.__new__(mod.ZhtwGuard)
        self.plugin.config = {"convert_to_tw": False}
        self.plugin._s2t = Mock()
        self.plugin._s2twp = Mock()

    def test_off_only_strips_when_requested(self):
        text = "这个软件<|tool_sep|>"
        self.assertEqual(self.plugin.to_tw(text), "这个软件")
        self.plugin.config["strip_tool_markup"] = False
        self.assertEqual(self.plugin.to_tw(text), text)
        self.plugin._s2t.convert.assert_not_called()
        self.plugin._s2twp.convert.assert_not_called()

    def test_on_converts(self):
        self.plugin.config["convert_to_tw"] = True
        self.plugin._s2t.convert.return_value = "這個軟件"
        self.plugin._s2twp.convert.return_value = "這個軟體"
        self.assertEqual(self.plugin.to_tw("这个软件<|tool_sep|>"), "這個軟體")
        self.plugin._s2twp.convert.assert_called_once_with("这个软件")

    def test_guard_off_strips_and_merges_without_conversion(self):
        ev = _Event([_plain("这个软件<|tool_sep|>\n\n很好用")])
        ev.result.result_content_type = mod.ResultContentType.LLM_RESULT
        with patch.object(mod, "logger") as logger:
            asyncio.run(self.plugin.guard(ev))
        self.assertEqual(ev.result.chain[0].text, "这个软件，很好用")
        self.plugin._s2t.convert.assert_not_called()
        self.plugin._s2twp.convert.assert_not_called()
        self.assertNotIn("簡體轉成繁體", str(logger.info.call_args_list))

    def test_disabled_guard_leaves_reply_untouched(self):
        self.plugin.config = {"enabled": False, "convert_to_tw": True}
        text = "这个软件<|tool_sep|>\n\n很好用"
        ev = _Event([_plain(text)])
        ev.result.result_content_type = mod.ResultContentType.LLM_RESULT
        asyncio.run(self.plugin.guard(ev))
        self.assertEqual(ev.result.chain[0].text, text)


class ToCnTests(unittest.TestCase):
    def _guard(self):
        g = mod.ZhtwGuard.__new__(mod.ZhtwGuard)
        g.config = {}
        try:
            import opencc
        except ImportError:
            self.skipTest("沒裝 opencc")
        g._tw2sp = opencc.OpenCC("tw2sp")
        return g

    def test_phrases(self):
        self.assertEqual(self._guard().to_cn("這部影片的軟體"), "这部视频的软件")

    def test_protected_kept(self):
        s = "看這個 https://例子.tw/影片 和 `軟體` <:貓:123>"
        out = self._guard().to_cn(s)
        self.assertIn("https://例子.tw/影片", out)
        self.assertIn("`軟體`", out)
        self.assertIn("<:貓:123>", out)
        self.assertTrue(out.startswith("看这个"))

    def test_upper_scheme_and_tilde_fence(self):
        s = "影片 HTTPS://example.org/影片\n~~~\n軟體\n~~~\n軟體"
        out = self._guard().to_cn(s)
        self.assertIn("HTTPS://example.org/影片", out)
        self.assertIn("~~~\n軟體\n~~~", out)
        self.assertTrue(out.startswith("视频") and out.endswith("软件"))

    def test_empty_and_no_opencc(self):
        g = self._guard()
        self.assertEqual(g.to_cn(""), "")
        g._tw2sp = None
        self.assertEqual(g.to_cn("影片"), "影片")


class InitFallbackTests(unittest.TestCase):
    def test_tw2sp_failure_keeps_guard(self):
        try:
            import opencc
        except ImportError:
            self.skipTest("沒裝 opencc")
        real = opencc.OpenCC

        def fake(cfg):
            if cfg == "tw2sp":
                raise RuntimeError("boom")
            return real(cfg)

        opencc.OpenCC = fake
        try:
            g = mod.ZhtwGuard(None, {})
        finally:
            opencc.OpenCC = real
        self.assertIsNone(g._tw2sp)
        self.assertEqual(g.to_cn("影片"), "影片")
        self.assertEqual(g.to_tw("这个软件"), "這個軟體")


class TraditionalUntouchedTests(unittest.TestCase):
    """12/16：純繁體句含「群」被當成有簡體，s2twp 把「未通過」改成「未透過」。"""

    def test_pure_traditional_sentences_unchanged(self):
        try:
            import opencc  # noqa: F401
        except ImportError:
            self.skipTest("沒裝 opencc")
        g = mod.ZhtwGuard(None, {})
        for text in ("9. 近期群聊：未通過", "大家一起吃飯，床邊有峰頂照片", "群組設定：通過",
                     "台灣的平台通過了", "里長說干擾太多", "核准後送托兒所"):
            self.assertEqual(g.to_tw(text), text)
        self.assertEqual(g.to_tw("这个软件"), "這個軟體")
        self.assertEqual(g.to_tw("台湾的软件"), "台灣的軟體")  # 真的有簡體時整句轉，但台不改成臺
        self.assertEqual(g.to_tw("你在干什么"), "你在幹什麼")  # 忽略清單裡的字不會讓真的簡體漏掉
        self.assertEqual(g.to_tw("台湾的内存不足"), "台灣的記憶體不足")  # 詞彙轉換改了長度，台照樣保留
        for simp, tw in (("里面有人", "裡面有人"), ("于是他走了", "於是他走了"), ("我在哪里", "我在哪裡")):
            self.assertEqual(g.to_tw(simp), tw)  # 只由里、于構成的簡體也要抓到


class SimplifiedEvidenceTests(unittest.TestCase):
    """0.6.3：只有真正的簡體證據才轉；夾雜的句子不改壞原本正確的繁體字。"""

    def setUp(self):
        try:
            import opencc  # noqa: F401
        except ImportError:
            self.skipTest("沒裝 opencc")
        self.g = mod.ZhtwGuard(None, {})

    def _check(self, cases):
        for src, want in cases:
            with self.subTest(src):
                self.assertEqual(self.g.to_tw(src), want)

    def test_correct_traditional_untouched(self):
        self._check((s, s) for s in (
            "今天不准熬夜喔", "老娘不幹了", "背包放在門口", "要克制一點", "儀表板壞了", "下週一只剩三天",
            "余先生、范先生", "別干擾我", "他是老么", "胜肽面膜", "手頭拮据", "人云亦云", "茶几上的書",
            "鄰里面臨問題", "那里長說的", "皇后面前", "若干活動", "方面包含很多", "信息和視頻"))

    def test_simplified_still_converted(self):
        self._check((
            ("这个视频很好看", "這個影片很好看"), ("体力很好", "體力很好"), ("几个人", "幾個人"), ("万一", "萬一"),
            ("复活了", "復活了"), ("以后再说", "以後再說"), ("最后一次", "最後一次"), ("后来呢", "後來呢"),
            ("关于他", "關於他"), ("手里有水", "手裡有水"), ("干嘛啦", "幹嘛啦")))

    def test_mixed_keeps_correct_traditional(self):
        self._check((
            ("這个儀表板壞了，老娘不准你碰背包", "這個儀表板壞了，老娘不准你碰背包"),
            ("今天不准熬夜这件事", "今天不准熬夜這件事"),
            ("老娘这次不准", "老娘這次不准"),
            ("這个软件很好用，未通過", "這個軟體很好用，未通過"),
            ("他猜不准时间", "他猜不準時間")))  # 這裡是「準」，照樣轉

    def test_japanese_emoticons_ascii(self):
        self._check((s, s) for s in ("今日は学校で会うよ", "ヾ(≧▽≦*)o", "(つ´ω`)つ 好", "abc 123 OK"))
        self._check((("我会来(つ´ω`)つ", "我會來(つ´ω`)つ"), ("「ありがとう」这个词", "「ありがとう」這個詞")))

    def test_without_t2s_still_converts(self):
        self.g._t2s = None
        self._check((("这个软件", "這個軟體"),))


class TargetCnTests(unittest.TestCase):
    def _g(self, cfg):
        try:
            import opencc
        except ImportError:
            self.skipTest("沒裝 opencc")
        return mod.ZhtwGuard(None, cfg)

    def test_cn_converts_only_traditional_sentences(self):
        g = self._g({"target_script": "cn"})
        out = g.normalize("这个视频很好看。這部影片的軟體很好用！")
        self.assertEqual(out, "这个视频很好看。这部视频的软件很好用！")

    def test_cn_protected_and_markup(self):
        g = self._g({"target_script": "cn"})
        out = g.normalize("看這個 https://例子.tw/影片 `軟體`<|tool_sep|>")
        self.assertEqual(out, "看这个 https://例子.tw/影片 `軟體`")

    def test_default_tw_unchanged(self):
        g = self._g({})
        self.assertEqual(g.normalize("这个软件"), "這個軟體")
        self.assertEqual(g.normalize("這部影片"), "這部影片")

    def test_cn_switch_off_and_to_tw_still_tw(self):
        g = self._g({"target_script": "cn", "convert_to_tw": False})
        self.assertEqual(g.normalize("這部影片"), "這部影片")
        g = self._g({"target_script": "cn"})
        self.assertEqual(g.to_tw("这个软件"), "這個軟體")

    def test_guard_cn(self):
        g = self._g({"target_script": "cn"})
        ev = _Event([_plain("好的。這個軟體不錯")])
        asyncio.run(g.guard(ev))
        self.assertEqual(ev.result.chain[0].text, "好的。这个软件不错")


class MixedSentenceTests(TargetCnTests):
    def test_mixed_keeps_simplified_terms(self):
        g = self._g({"target_script": "cn"})
        self.assertEqual(g.normalize("这个程序很好，還有文件"), "这个程序很好，还有文件")
