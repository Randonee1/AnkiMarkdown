"""Run with python -m unittest discover -s tests. No existing Anki profile required."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from anki.collection import Collection
from bs4 import BeautifulSoup

from anki_markdown.engine import (
    ADDON_MODEL,
    BASIC,
    FIELDS,
    Draft,
    as_markdown,
    numbers,
    render,
    without_clozes,
)
from anki_markdown.templates import new_model
from build import build


class TestMarkdown(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.col = Collection(str(Path(tmp.name) / "collection.anki2"))
        cls.addClassCleanup(cls.col.close)
        result = cls.col.models.add_dict(new_model(cls.col))
        cls.model = cls.col.models.get(result.id)

    def setUp(self):
        self.note = self.col.new_note(self.model)
        self.draft = Draft(self.note)

    def test_standalone(self):
        self.assertEqual(self.model["name"], ADDON_MODEL)
        self.assertEqual(tuple(self.note.keys()), FIELDS)
        self.assertEqual(FIELDS[self.model["sortf"]], "Title")
        self.draft.change("Content", "# 题目\n\n**问题**")
        self.draft.change("Extra", "仅在背面")
        self.assertTrue(self.note["Content"].endswith(BASIC))
        self.assertEqual(self.note["Title"], "题目")
        self.col.add_note(self.note, 1)
        card = self.note.cards()[0]
        self.assertNotIn("仅在背面", card.question())
        self.assertIn("仅在背面", card.answer())
        self.assertNotIn("_card.js", card.answer())
        self.draft.change("Content", "{{c1,2::共用}}和{{c1::答案::提示}}")
        self.assertEqual(numbers(self.note), [1, 2])
        self.col.update_note(self.note)
        self.assertIn(card.id, self.note.card_ids())
        self.assertEqual(len(self.note.cards()), 2)
        self.assertEqual(self.note["Title"], "")
        self.assertNotIn(BASIC, self.note["Content"])

    def test_cpp_cloze(self):
        for example in ("`std::cout`", "`{{x}}`", "\n\n```cpp\nstd::vector<int> a;\n```\n\n"):
            with self.subTest(example=example):
                source = "{{c1::" + example + "}}"
                self.draft.change("Content", source)
                card = self.note.ephemeral_card()
                front = BeautifulSoup(card.question(), "html.parser")
                back = BeautifulSoup(card.answer(), "html.parser")
                self.assertEqual(front.select_one(".cloze").get_text(), "[...]")
                expected = (
                    example.strip("`") if not example.startswith("\n") else "std::vector<int> a;"
                )
                self.assertEqual(back.select_one("code").get_text(), expected)
                self.assertEqual(as_markdown("Content", self.note["Content"]), source)
                self.assertEqual(without_clozes(source), example)
        self.assertEqual(without_clozes("{{c1::`std::cout`::提示}}"), "`std::cout`")

    def test_language_and_nested_fences(self):
        source = "````text\n  ```cpp\n  int x;\n  ```\n````"
        self.assertEqual(as_markdown("Content", render(source)), source)
        legacy = '<pre><code class="language-cpp">  int x;</code></pre>'
        self.assertEqual(as_markdown("Content", legacy), "```cpp\n  int x;\n```")
        self.draft.change("Content", "```cpp\nint {{c1::ans}};\n```")
        self.assertEqual(numbers(self.note), [1])
        self.assertIn('data-language="cpp"', self.note["Content"])

    def test_preserve_sources_and_original_html(self):
        styled = '<div class="title">标题</div><span style="color:red">答案</span>'
        self.draft.change("Extra", "保留 __这种写法__")
        self.draft.change_html("Content", styled)
        baseline = self.draft.sources["Content"]
        self.draft.change("Content", "修订")
        self.draft.change("Content", baseline)
        self.assertEqual(self.note["Content"], styled + BASIC)
        self.assertEqual(self.note["Title"], "标题")
        self.assertEqual(Draft(self.note).sources["Extra"], "保留 __这种写法__")
        self.note["Extra"] = "<b>手机编辑</b>"
        self.assertIn("手机编辑", Draft(self.note).sources["Extra"])

    def test_math_escaping_and_media(self):
        html = render(
            "$x_1^2$ ![](<two words.png>)\n\n|A|B|\n|---|---|\n|甲|乙|\n\n<script>0</script>"
        )
        self.assertIn(r"\(x_1^2\)", html)
        self.assertIn('<img src="two words.png"', html)
        self.assertIn("<table>", html)
        self.assertNotIn("<script>", html)
        self.draft.change("Content", "题目")
        self.draft.change("Extra", "示例 {{c2::test}}")
        self.assertEqual(list(self.note.cloze_numbers_in_fields()), [1])

    def test_archive(self):
        with TemporaryDirectory() as tmp:
            a = build(Path(tmp) / "a.ankiaddon")
            b = build(Path(tmp) / "b.ankiaddon")
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with ZipFile(a) as z:
                self.assertIsNone(z.testzip())
                self.assertIn("manifest.json", z.namelist())
                self.assertNotIn("migrate.py", z.namelist())
                self.assertFalse(any(x.endswith((".pyc", ".db", ".anki2")) for x in z.namelist()))
                self.assertNotIn(b"autoSync", z.read("__init__.py"))
                self.assertIn("licenses/mdurl-0.1.2/LICENSE", z.namelist())


if __name__ == "__main__":
    unittest.main()
