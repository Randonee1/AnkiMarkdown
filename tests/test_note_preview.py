"""Verify note views on actual Anki 26.11 render output without running a GUI."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from anki.collection import Collection
from bs4 import BeautifulSoup

from anki_markdown.engine import Draft
from anki_markdown.note_preview import render_note
from anki_markdown.templates import new_model


class PreviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.col = Collection(str(Path(temp.name) / "collection.anki2"))
        self.addCleanup(self.col.close)
        self.mid = self.col.models.add_dict(new_model(self.col)).id

    def test_nested_discontinuous_and_math(self):
        note = self.col.new_note(self.col.models.get(self.mid))
        draft = Draft(note)
        draft.change(
            "Content", "# {{c2::Topic}}\n\n" + r"{{c2::A {{c5::B::hint}} C}} \(x={{c5::1}}\)"
        )
        draft.change("Reference", "[link](anki://note/123)")
        self.col.add_note(note, 1)
        before = note.fields.copy()
        card, face = render_note(note)
        self.assertEqual(card.ord, 1)
        dom = BeautifulSoup(face, "html.parser")
        self.assertEqual(len(dom.select(".title")), 1)
        self.assertIn("A B C", dom.select_one(".text").get_text())
        self.assertIn(r"\(x=1\)", dom.select_one(".text").get_text())
        self.assertNotIn("hint", dom.get_text())
        self.assertFalse(dom.select(".mask,.cloze-inactive,.extra,.aid"))
        self.assertEqual(dom.select_one(".ref a")["data-anki-ref"], "anki://note/123")
        self.assertEqual(note.fields, before)
        self.assertEqual(self.col.get_note(note.id).fields, before)

    def test_independent_title_and_no_empty_sections(self):
        note = self.col.new_note(self.col.models.get(self.mid))
        Draft(note).change("Content", "Q")
        note["Title"] = "<b>Title</b>"
        note["Extra"] = "<br>"
        note["Reference"] = "[sound:song.mp3]"
        self.col.add_note(note, 1)
        card, face = render_note(note)
        dom = BeautifulSoup(face, "html.parser")
        self.assertEqual(dom.select_one(".title b").get_text(), "Title")
        self.assertFalse(dom.select(".extra,.aid"))
        self.assertEqual(card.answer_av_tags()[0].filename, "song.mp3")
        self.assertEqual(note["Extra"], "<br>")

    def test_standard_note(self):
        model = next(m for m in self.col.models.all() if not m["type"] and len(m["flds"]) == 2)
        note = self.col.new_note(model)
        note.fields = ["Front question", "Back answer"]
        self.col.add_note(note, 1)
        _, side = render_note(note)
        self.assertEqual(
            [el.get_text() for el in BeautifulSoup(side, "html.parser").select(".val")], note.fields
        )

    def test_nested_legacy_title_appears_once(self):
        note = self.col.new_note(self.col.models.get(self.mid))
        note["Title"] = "Header<div>with <b>formatting</b></div>"
        note["Content"] = '<div class="title">' + note["Title"] + "</div>{{c1::answer}}"
        self.col.add_note(note, 1)
        card, face = render_note(note)
        self.assertEqual(card.note().fields, note.fields)
        self.assertEqual(len(BeautifulSoup(face, "html.parser").select(".title")), 1)
