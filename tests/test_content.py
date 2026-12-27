"""Validate the saved question independently of the draft and other fields."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from anki.collection import Collection

from anki_markdown.content import SaveState, applies, can_add, has_question, required_message
from anki_markdown.engine import BASIC, MODEL, Draft
from anki_markdown.templates import new_model


class TestContent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.col = Collection(str(Path(tmp.name) / "collection.anki2"))
        cls.addClassCleanup(cls.col.close)
        m = new_model(cls.col)
        m["name"] = MODEL
        cls.model = cls.col.models.get(cls.col.models.add_dict(m).id)

    def setUp(self):
        self.note = self.col.new_note(self.model)
        self.draft = Draft(self.note)

    def test_blank(self):
        for html in (
            "",
            " \r\n\t",
            "<p>&nbsp;<br></p>",
            BASIC,
            BASIC * 2,
            "<span hidden>placeholder</span>",
            "<p style='display: none !important;'>a</p>",
            "<script>a</script><style>b</style><!--placeholder-->",
            "<img src=''>",
            "<div hidden><img src='a.png'></div>",
            "<template>隐藏</template>",
            "\u200b\u200d\ufeff\u2060\u00ad\u3000\u2800\u3164\u034f\ufe0f",
            "{{c1::}}",
            "{{c1,2::<i>&nbsp;</i>::提示}}",
            "{{c1::{{c2::}}}}",
            r"\( \)\[ \]",
            '<span class="anki-basic">隐藏</span>',
        ):
            with self.subTest(html=html):
                self.assertFalse(has_question(html))
                self.note["Content"] = html
                self.assertEqual(can_add(None, self.note), required_message())
                self.assertEqual(can_add("prior", self.note), "prior")

    def test_ordinary_cloze_media_math(self):
        for html in (
            "1",
            "？",
            "✨",
            "题目" + BASIC,
            "<div class='title'>标题</div>" + BASIC,
            "{{c1::完整挖空}}",
            "{{c1::{{c2::嵌套}}::提示}}",
            "{{c1,2::中文}}",
            "{{c1::<img src='a.png'>}}",
            r"\(\alpha + 1\)",
            r"\[ x \]",
            "<svg><path d='M1 2'/></svg>",
            "<audio src='a.ogg'></audio>",
            "<img src='a.png'>",
            "<b>真实</b><span hidden>隐藏</span>",
        ):
            with self.subTest(html=html):
                self.assertTrue(has_question(html))
                self.note["Content"] = html
                self.assertIsNone(can_add(None, self.note))

    def test_real_markdown(self):
        for md in (
            "# 题面",
            "```python\nprint(1)\n```",
            "普通",
            "{{c1::答案}}",
            r"$\sqrt{2}$",
            "![](pic.png)",
            "[链接](https://example.invalid)",
        ):
            self.draft.change("Content", md)
            self.assertTrue(has_question(self.note["Content"]), md)
        for md in ("", "\u200b", "{{c1::}}", "{{c1::\u200b::提示}}", "[](/blank)"):
            self.draft.change("Content", md)
            self.assertFalse(has_question(self.note["Content"]), md)

    def test_notetype_boundary(self):
        self.assertTrue(applies(self.note))
        m = new_model(self.col)
        m = self.col.models.get(self.col.models.add_dict(m).id)
        other = self.col.new_note(m)
        other["Content"] = BASIC
        self.assertFalse(applies(other))
        self.assertIsNone(can_add(None, other))

    def test_save_keeps_title_and_independent_sources(self):
        q = "# 标题\n\n__题面__"
        self.draft.change("Content", q)
        state = SaveState(self.note)
        self.draft.change("Content", "")
        self.note.tags = ["abc"]
        self.draft.change("Extra", "**答案**")
        self.draft.change("Reference", "来源")
        saved, retained = state.prepare(self.note)
        self.assertTrue(retained)
        self.assertEqual(saved["Title"], "标题")
        self.assertEqual(Draft(saved).sources["Content"], q)
        self.assertEqual(Draft(saved).sources["Extra"], "**答案**")
        self.assertEqual(Draft(saved).sources["Reference"], "来源")
        self.assertEqual(self.note["Content"], "")
        self.assertEqual(state.prepare(self.note), (None, True))
        self.draft.change("Content", "下一题")
        self.note.tags.append("xyz")
        newer, retained = state.prepare(self.note)
        self.assertFalse(retained)
        self.assertEqual(saved.tags, ["abc"])
        self.assertEqual(Draft(saved).sources["Content"], q)
        self.assertEqual(Draft(newer).sources["Content"], "下一题")
        self.draft.change_html("Content", "<p>\u200b</p>")
        self.draft.change_html("Memory Aid", "提示")
        last, retained = state.prepare(self.note)
        self.assertTrue(retained)
        self.assertEqual(Draft(last).sources["Content"], "下一题")
        self.assertEqual(last["Memory Aid"], "提示")

    def test_legacy_html_round_trip(self):
        html = '<div class="title">标题</div><p style="color:red">有样式</p>'
        self.draft.change_html("Content", html)
        state = SaveState(self.note)
        self.draft.change("Content", "{{c1::}}")
        self.draft.change("Extra", "保留")
        saved, retained = state.prepare(self.note)
        self.assertTrue(retained)
        self.assertEqual(saved["Content"], html + BASIC)
        self.assertEqual(saved["Title"], "标题")
        self.assertNotIn("Content", Draft(saved).saved)
        self.assertEqual(Draft(saved).sources["Extra"], "保留")

    def test_reload_of_a_cleared_draft(self):
        self.draft.change("Content", "保存的题面")
        self.col.add_note(self.note, 1)
        self.draft.change("Content", "")
        state = SaveState(self.note)
        self.draft.change("Extra", "重载后修改")
        saved, retained = state.prepare(self.note)
        self.assertTrue(retained)
        self.assertEqual(Draft(saved).sources["Content"], "保存的题面")
        self.assertEqual(Draft(saved).sources["Extra"], "重载后修改")
