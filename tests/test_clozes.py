"""Source-editing regressions, independent of the desktop event loop."""

from unittest import TestCase
from unittest.mock import Mock

from anki_markdown.clozes import checks, command, without_clozes
from anki_markdown.engine import as_markdown, render


def apply(text, action="new", selected=None, hint=None):
    start, stop = 0, len(text)
    if selected is not None:
        start = text.index(selected)
        stop = start + len(selected)
    edit = command(text, start, stop, action, hint)
    assert edit and "text" in edit, edit
    return text[: edit["start"]] + edit["text"] + text[edit["stop"] :]


class TestClozes(TestCase):
    def test_auto_wrap(self):
        self.assertEqual(apply("std::vector<int>"), "{{c1::`std::vector<int>`}}")
        self.assertEqual(apply("`std::cout`", selected="std::cout"), "{{c1::`std::cout`}}")
        for fence in ("```", "~~~~", "````"):
            code = "std::vector<int> a;\nif (a.size()) { a.pop_back(); }"
            block = f"{fence}cpp\n{code}\n{fence}"
            for choice in (code, block):
                result = apply(block, selected=choice)
                self.assertEqual(result, "{{c1::\n\n" + block + "\n\n}}")
                self.assertEqual(without_clozes(result).strip(), block)
                self.assertNotIn("std::", render(result))
                self.assertEqual(render(as_markdown("Content", render(result))), render(result))
                hinted = apply(result, "hint", hint="代码")
                self.assertNotIn("<p>::", render(hinted))
                self.assertEqual(apply(hinted, "hint", hint=""), result)

    def test_inner_code_roundtrip(self):
        choice = "if (i) {\n    std::cout << foo{{0}};\n}"
        original = f"```cpp\nint i;\n{choice}\n```"
        source = apply(original, selected=choice)
        self.assertNotIn("std::", render(source))
        self.assertEqual(as_markdown("Content", render(source)), source)
        self.assertEqual(without_clozes(source), original)
        self.assertEqual(without_clozes(apply(source, "hint", hint="填空")), original)
        self.assertIn("error", command(original, 0, 9, "new"))

    def test_nested_removal(self):
        text = "🍎{{c1,2::外 {{c3::答案::内提示}}::外提示}} {{c5::乙}}"
        self.assertEqual(apply(text, "local", "答案"), "🍎{{c1,2::外 答案::外提示}} {{c5::乙}}")
        self.assertEqual(apply(text, "all"), "🍎外 答案 乙")
        pos = text.index("答")
        self.assertEqual(command(text, pos, pos, "hint"), {"hint": "内提示"})
        self.assertEqual(apply(text, "hint", "乙", "新"), text[:-2] + "::新}}")
        self.assertIn("error", command(text, pos, pos, "hint", "}}"))
        self.assertIn("error", command(text, 0, len(text), "group"))

    def test_selective_commands(self):
        section = "{{c2::甲}} / {{c7::乙::提示}}"
        text = section + " {{c9::丙}}"
        self.assertEqual(apply(text, "group", section), text.replace("c7", "c2"))
        self.assertEqual(apply(text, "local", section), "甲 / 乙 {{c9::丙}}")
        self.assertEqual(apply(text, "reuse", "甲"), text.replace("甲", "{{c9::甲}}"))
        self.assertEqual(apply(text, "new", "甲"), text.replace("甲", "{{c10::甲}}"))
        self.assertEqual(without_clozes("未完成 {{c1::甲"), "未完成 {{c1::甲")

    def test_checks(self):
        media = Mock()
        media.have.return_value = False

        def issues(text, old=(), current=()):
            return " ".join(checks(text, render(text), True, set(old), set(current), media))

        self.assertFalse(issues(""))
        self.assertFalse(issues("{{c1::`std::vector<int>`}}", [1], [1]))
        self.assertFalse(issues("普通卡", [1]))
        self.assertIn("c3", issues("{{c1::甲}}", [1, 3], [1]))
        self.assertIn("Unclosed code fence", issues("```cpp\nx"))
        self.assertIn("Unclosed cloze marker", issues("{{c1::x"))
        self.assertIn("::", issues("{{c1::std::cout}}", [], [1]))
        self.assertIn("Anki did not recognize", issues("{{c1::x}}"))
        self.assertFalse(issues("![](https://example.org/a.jpg)"))
        media.have.assert_not_called()
        self.assertIn("a b.jpg", issues("![](<a b.jpg>)"))
        media.have.assert_called_once_with("a b.jpg")
