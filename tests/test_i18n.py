"""Keep presentation language separate from persistent data."""

from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from anki import lang
from anki.collection import Collection

from anki_markdown.clozes import checks
from anki_markdown.content import required_message
from anki_markdown.engine import Draft
from anki_markdown.i18n import tr
from anki_markdown.templates import new_model


class LanguageTests(TestCase):
    def test_interface_language(self):
        for code in ("zh_CN", "zh-TW", "zh-Hans", "zh", "en_US", "fr", "de", ""):
            with self.subTest(code), patch.object(lang, "current_lang", code):
                zh = code.startswith("zh")
                self.assertEqual(tr("English", "中文"), "中文" if zh else "English")
                self.assertIn("题面" if zh else "question", required_message())
                warning = checks("```", "", False, set(), set(), None)
                self.assertIn("代码围栏未闭合" if zh else "Unclosed code fence", warning)

    def test_language_does_not_change_notes_or_templates(self):
        with TemporaryDirectory() as tmp:
            col = Collection(f"{tmp}/collection.anki2")
            try:
                with patch.object(lang, "current_lang", "zh_CN"):
                    model = new_model(col)
                    mid = col.models.add_dict(model).id
                    note = col.new_note(col.models.get(mid))
                    source = "# Example\n\n补充 **答案** {{c1::three}}"
                    Draft(note).change("Content", source)
                    col.add_note(note, 1)
                    fields = note.fields.copy()
                with patch.object(lang, "current_lang", "en_US"):
                    fresh = new_model(col)
                    for key in ("qfmt", "afmt"):
                        self.assertEqual(model["tmpls"][0][key], fresh["tmpls"][0][key])
                    reopened = col.get_note(note.id)
                    self.assertEqual(Draft(reopened).sources["Content"], source)
                    self.assertEqual(reopened.fields, fields)
            finally:
                col.close()
