"""Run with python -m unittest discover -s tests. No existing Anki profile required."""

import hashlib
import tomllib
import unittest
from importlib.metadata import distribution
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
from build import ROOT, build, write_once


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

    def test_blocks_of_the_older_addon(self):
        """Syntax Highlighting for Code saved token classes, but not the language."""
        legacy = (
            '<table><tbody><tr><td><div class="highlight"><pre><span class="k">def</span> '
            '<span class="nf">f</span><span class="p">():</span>\n    {{c1::<span class="k">return'
            '</span> <span class="s2">"a"</span>}}\n</pre></div></td></tr></tbody></table>'
        )
        source = as_markdown("Content", legacy)
        self.assertEqual(source, '```python\ndef f():\n    {{c1::return "a"}}\n```')
        html = render(source)
        self.assertIn('{{c1::<span class="k">return</span> <span class="s2">', html)
        self.assertIn('<span class="k">def</span>', html)
        self.assertEqual(as_markdown("Content", html), source)
        plain = '<div class="highlight"><pre><span class="n">git</span> push\n</pre></div>'
        self.assertEqual(as_markdown("Content", plain), "```\ngit push\n```")

    def test_cloze_inside_a_token_and_with_a_hint(self):
        source = "```cpp\nint x = {{c1::a\\::b(){\\}::提示}}; // {{c2::注}}释\n```"
        html = render(source)
        self.assertIn('<span class="kt">int</span>', html)
        self.assertIn("::提示}}", html)
        self.assertEqual(as_markdown("Content", html), source)
        self.draft.change("Content", source)
        self.assertEqual(numbers(self.note), [1, 2])
        card = BeautifulSoup(self.note.ephemeral_card().answer(), "html.parser")
        self.assertEqual(card.select_one("pre").get_text(), "int x = a::b(){}; // 注释")
        front = BeautifulSoup(self.note.ephemeral_card().question(), "html.parser")
        self.assertEqual(front.select_one("pre").get_text(), "int x = [提示]; // 注释")

    def test_block_cloze_after_text(self):
        source = "1. 撤销：\n   {{c1::\n\n   ```\n   git checkout .\n   ```\n\n   }}\n   完成"
        self.draft.change("Content", source)
        for side in ("question", "answer"):
            page = getattr(self.note.ephemeral_card(), side)()
            cloze = BeautifulSoup(page, "html.parser").select_one(".cloze")
            self.assertFalse(cloze.find_parent("p"))
        self.assertEqual(cloze.select_one("pre").get_text(), "git checkout .")
        self.assertNotIn("完成", cloze.get_text())

    def test_inline_code_of_older_notes(self):
        self.assertEqual(
            as_markdown("Extra", "<code>h</code><code>j</code>、<code>k&nbsp;</code>= 1"),
            "`h` `j`、`k` = 1",
        )
        self.assertEqual(
            as_markdown("Extra", "<code>int a;<br>int b;</code>"), "```\nint a;\nint b;\n```"
        )

    def test_underline_and_scripts(self):
        legacy = "2<sup>48</sup> - 1，H<sub>0</sub>，<u>重点<b>内容</b></u>"
        source = as_markdown("Extra", legacy)
        self.assertEqual(source, "2<sup>48</sup> - 1，H<sub>0</sub>，<u>重点**内容**</u>")
        expected = legacy.replace("<b>", "<strong>").replace("</b>", "</strong>")
        self.assertEqual(render(source), f"<p>{expected}</p>")
        literal = "写成 &lt;u&gt;x&lt;/u&gt; 或 <code>&lt;sup&gt;</code>"
        self.assertEqual(render(as_markdown("Extra", literal)), f"<p>{literal}</p>")
        for unsafe in ("<u>没有结束", '<u onclick="x">a</u>', "<b>a</b>"):
            self.assertIn("&lt;", render(unsafe))
        self.draft.change("Content", "<u>外 {{c1::内}}</u>")
        self.assertEqual(numbers(self.note), [1])

    def test_bold_next_to_chinese(self):
        for source, bold in (
            ("**重点：**后文", ["重点："]),
            ("中**`x`**文", ["x"]),
            ("『甲』**，**乙", ["，"]),
            ("他说**“你好”**，然后**（笑）**走了", ["“你好”", "（笑）"]),
            ("a **b** c", ["b"]),
            ("** 不是加粗 ** 2 * 3", []),
        ):
            with self.subTest(source=source):
                html = BeautifulSoup(render(source), "html.parser")
                self.assertEqual([b.get_text() for b in html("strong")], bold)
        self.assertEqual(render("snake_case_name"), "<p>snake_case_name</p>")

    def test_nested_lists_of_older_editors(self):
        legacy = "<ol><li>甲</li><ul><li>子</li></ul><li>乙</li></ol>"
        self.assertEqual(as_markdown("Extra", legacy), "1. 甲\n   - 子\n2. 乙")
        alone = "<ul><li>甲</li></ul><ol><ol><li>子</li></ol></ol>"
        self.assertEqual(as_markdown("Extra", alone), "- 甲\n  1. 子")

    def test_text_that_looks_like_markdown(self):
        for text in ("1. 定义", "- 减", "# 井号", "&gt; 大于", "---", "+ 加"):
            with self.subTest(text=text):
                for legacy in (f"<div>{text}</div><div>后文</div>", f"前文<br>{text}<br>后文"):
                    source = as_markdown("Extra", legacy)
                    page = BeautifulSoup(render(source), "html.parser")
                    wrong = page(["ol", "ul", "h1", "h2", "blockquote", "hr"])
                    self.assertFalse(wrong, source)
                    self.assertIn(BeautifulSoup(text, "html.parser").get_text(), page.get_text())
                    self.assertEqual(as_markdown("Extra", render(source)), source)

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
            package = a.read_bytes()
            self.assertEqual(package, b.read_bytes())
            write_once(a, package)
            self.assertEqual(a.read_bytes(), package)
            b.write_bytes(b"existing package")
            with self.assertRaises(FileExistsError):
                write_once(b, package)
            self.assertEqual(b.read_bytes(), b"existing package")
            with ZipFile(a) as z:
                self.assertIsNone(z.testzip())
                self.assertIn("manifest.json", z.namelist())
                self.assertNotIn("migrate.py", z.namelist())
                self.assertFalse(any(x.endswith((".pyc", ".db", ".anki2")) for x in z.namelist()))
                self.assertNotIn(b"autoSync", z.read("__init__.py"))
                for name in ("mdurl", "markdown-it-py", "markdownify", "pygments"):
                    dist = distribution(name)
                    for file in dist.files:
                        if file.name.startswith(("LICENSE", "AUTHORS", "NOTICE")):
                            self.assertEqual(
                                z.read(f"licenses/{name}-{dist.version}/{file.name}"),
                                file.read_binary(),
                            )
                project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
                self.assertEqual(project["license"], "AGPL-3.0-or-later")
                self.assertIn(project["license"].encode(), z.read("NOTICE.md"))
                for name in project["license-files"]:
                    self.assertEqual(z.read(name), (ROOT / name).read_bytes())
                # Unmodified GNU text from https://www.gnu.org/licenses/agpl-3.0.txt
                self.assertEqual(
                    hashlib.sha256(z.read("LICENSE")).hexdigest(),
                    "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0",
                )


if __name__ == "__main__":
    unittest.main()
