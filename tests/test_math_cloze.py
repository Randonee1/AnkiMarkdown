"""Exercise Anki's native TeX filtering and the display-only reconstruction."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from anki.collection import Collection
from bs4 import BeautifulSoup

from anki_markdown import math_cloze
from anki_markdown.clozes import command
from anki_markdown.engine import Draft, as_markdown, render
from anki_markdown.note_preview import render_note
from anki_markdown.templates import new_model


class MathTests(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.col = Collection(str(Path(temp.name) / "collection.anki2"))
        cls.addClassCleanup(cls.col.close)
        cls.mid = cls.col.models.add_dict(new_model(cls.col)).id

    def note(self, src):
        note = self.col.new_note(self.col.models.get(self.mid))
        Draft(note).change("Content", src)
        return note

    def faces(self, src, ordinal=1):
        note = self.note(src)
        before = list(note.fields)
        card = note.ephemeral_card(ordinal - 1)
        result = []
        for text in (card.question(), card.answer()):
            face = math_cloze.prepare(text, card)
            result.append(BeautifulSoup(face, "html.parser").select_one(".text"))
        self.assertEqual(note.fields, before)
        return result

    def test_repeated_and_mixed(self):
        src = r"{{c1::3}} $x=3$ $x={{c1::3}}$ $x={{c2::3}}$ $x=3$ {{c2::3}}"
        for ordinal in (1, 2):
            front, back = self.faces(src, ordinal)
            for side in (front, back):
                self.assertEqual(len(side.select(".md-tex")), 1)
                self.assertEqual(side.text.count(r"\(x=3\)"), 3)
                self.assertEqual(side.text.count(r"\class{md-gap md-gap-0}{3}"), 1)
                self.assertEqual(side.text.split(r"\class")[0].count("x="), ordinal + 1)
                self.assertEqual(len(side.select(".cloze-inactive")), 1)
            self.assertEqual(front.select_one(".cloze").text, "[...]")
            self.assertEqual(back.select_one(".cloze").text, "3")

    def test_text_and_escaped_operator(self):
        front, back = self.faces(r"$x {{c1::<}} y \text{ is {{c1::iid}}}$")
        self.assertEqual(front.text, back.text)
        self.assertIn(r"\text{ is }\class{md-gap md-gap-1}{\text{iid}}", front.text)
        self.assertIn(r"\class{md-gap md-gap-0}{<}", front.text)
        self.assertNotIn("[...]", front.text)
        self.assertNotIn(r"\rule", front.text)
        self.assertEqual(front.select_one(".md-tex")["style"], "opacity:0")

    def test_hint_is_data_not_tex(self):
        src = r"$a={{c1::3::a  b_one}}+{{c1::4::<hi> & 50%}}$"
        for side in self.faces(src):
            wrapper = side.select_one(".md-tex")
            self.assertEqual(json.loads(wrapper["data-hints"]), ["a  b_one", "<hi> & 50%"])
            self.assertFalse(side.select("hi"))
            self.assertNotIn("one", side.text)

    def test_display_and_table_cells(self):
        front, back = self.faces(
            r"$$\begin{align}x&={{c1::a\\[4pt]&=b }}\end{align}$$"
            r" $\frac{a}{{{c1::b}}}+x^{{c1::2}}$"
        )
        self.assertEqual(front.text, back.text)
        self.assertIn(r"{a}\\[4pt]&\class{md-gap md-gap-1}{=b }", front.text)
        self.assertIn(r"x^{\class{md-gap md-gap-1}{2}}", front.text)
        self.assertEqual(front.text.count(r"\class"), 4)
        matrix = r"\begin{matrix}1&2\\3&4\end{matrix}"
        self.assertEqual(list(math_cloze.cells(matrix)), [(0, len(matrix))])

    def test_wrapped_whole_and_local(self):
        front, back = self.faces(r"{{c1::$$y=x^2$$}} $x={{c1::3}}$")
        self.assertEqual(front.select_one(".cloze")["data-cloze"], r"\[y=x^2\]")
        self.assertEqual(back.select_one(".cloze").text, r"\[y=x^2\]")
        self.assertEqual(front.select_one(".md-tex").text, back.select_one(".md-tex").text)

    def test_note_view_and_nested_ordinals(self):
        src = r"$a={{c1,3::3}}+{{c2::5::hint}}$ \( {{c1::x+{{c2::y}}}} \)"
        front, back = self.faces(src, 2)
        self.assertEqual(front.text, back.text)
        self.assertIn(r"x+\class{md-gap md-gap-0}{y}", front.text)
        note = self.note(src)
        self.col.add_note(note, 1)
        card, face = render_note(note)
        result = math_cloze.prepare(face, card, preview=True)
        text = BeautifulSoup(result, "html.parser").select_one(".text").text
        self.assertEqual(text.count(r"\class"), 3)
        self.assertNotIn("hint", text)
        self.assertEqual(self.col.get_note(note.id).fields, note.fields)

    def test_no_guessing(self):
        for src in (r"$a=3$ {{c1::3}}", r"{{c1::普通文本}}", r"$$x=[...]$$"):
            for side in self.faces(src):
                self.assertFalse(side.select(".md-tex"))
        src = r"\(a={{c1::x}}\)"
        for rendered in (r"\(a=y\)", r"\(a=x\)\(a=x\)", r"\(a=[...]\)"):
            self.assertEqual(math_cloze.mark_content(src, rendered, 1, False), rendered)

    def test_whole_nested_formula_selection(self):
        src = r"$$y=\sqrt{x_{i}}$$"
        edit = command(src, 0, len(src), "new")
        self.assertEqual(edit["text"], r"{{c1::$$y=\sqrt{x_{i} }$$}}")
        front, back = self.faces(edit["text"])
        self.assertEqual(front.select_one(".cloze")["data-cloze"], back.select_one(".cloze").text)

    def test_shortcut_keeps_math_out_of_code(self):
        for a, b in (("$", "$"), ("$$", "$$"), (r"\(", r"\)"), (r"\[", r"\]")):
            for selection in (r"\sqrt{x}", r"\frac{x}{\sqrt{z}}", r"x_{i}"):
                prefix = "根号 " + a + "y="
                suffix = "+5" + b
                text = prefix + selection + suffix
                edit = command(text, len(prefix), len(prefix) + len(selection), "new")
                self.assertNotIn(chr(96), edit["text"])
                src = prefix + edit["text"] + suffix
                self.assertEqual(render(as_markdown("Content", render(src))), render(src))
                front, back = self.faces(src)
                self.assertIn(r"\class", front.text)
                self.assertEqual(front.text, back.text)
