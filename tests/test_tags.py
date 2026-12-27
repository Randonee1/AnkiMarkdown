"""Use Anki's actual parser and scheduler, including temporary filtered decks."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from anki.collection import Collection

from anki_markdown import tags
from anki_markdown.engine import FIELDS, Draft
from anki_markdown.templates import RAW, SLOT, TAIL, new_model, set_faces


class TagTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.col = Collection(str(Path(tmp.name) / "collection.anki2"))
        self.addCleanup(self.col.close)
        m = new_model(self.col)
        self.model = self.col.models.get(self.col.models.add_dict(m).id)

    def add(self, tag="", deck="Deck * _ (A)", content="Question"):
        note = self.col.new_note(self.model)
        Draft(note).change("Content", content)
        note.tags = [tag] if tag else []
        self.col.add_note(note, self.col.decks.id(deck))
        return note.cards()[0]

    def check(self, card, path, local, *expected):
        query = tags.search(card, path, local)
        self.assertEqual(set(self.col.find_cards(query)), {c.id for c in expected})

    def test_hierarchy_and_deck(self):
        c = self.add("A::B::C")
        child = self.add("A::B::C::D", "Deck * _ (A)::child")
        sibling = self.add("A::B::D", "Deck xx Z (A)")
        self.check(c, "A::B", False, c, child, sibling)
        self.check(c, "A::B", True, c, child)
        self.check(c, "A::B::C", False, c, child)
        self.check(c, "A", True, c, child)

    def test_special(self):
        self.add()
        self.add("abc")
        for value in (
            "*",
            "a*c",
            "a_c",
            r"a\b",
            r"a\"b",
            'x"or"deck:*',
            "re:.*",
            "a|b",
            "none",
            "a+b(c)",
            "<img/onerror=1>",
            "a&b",
            "x'😀",
            "a#b",
            "re:abc::x",
            "中文",
        ):
            with self.subTest(value):
                card = self.add(value)
                self.check(card, value, False, card)
                self.check(card, value, True, card)

    def test_reserved(self):
        self.add()
        self.add("noneX")
        for name in ("current", "filtered"):
            parent = self.add("none", name)
            child = self.add("none::abc", name + "::child")
            self.check(parent, "none", True, parent, child)

    def test_filtered(self):
        c = self.add("A::B")
        same = self.add("A")
        other = self.add("A", "Another")
        deck = self.col.sched.get_or_create_filtered_deck(0)
        deck.config.search_terms[0].search = f"cid:{c.id},{other.id}"
        del deck.config.search_terms[1:]
        filtered = self.col.sched.add_or_update_filtered_deck(deck).id
        moved = self.col.get_card(c.id)
        self.assertEqual((moved.odid, moved.did), (c.did, filtered))
        self.check(moved, "A", True, c, same)

    def test_ephemeral(self):
        c = self.add("A", content="{{c1::a}} {{c3::c}}")
        last = c.note().cards()[-1]
        self.col.set_deck([last.id], self.col.decks.id("Other"))
        self.check(c.note().ephemeral_card(last.ord), "A", True, last)
        self.assertIsNone(tags.search(c.note().ephemeral_card(7), "A", True))
        n = self.col.new_note(self.model)
        Draft(n).change("Content", "question")
        n.tags = ["A"]
        self.assertIsNone(tags.search(n.ephemeral_card(), "A", True))

    def test_bridge(self):
        c = self.add("甲::乙::丙")
        key = f"{c.id}:0:q"
        for i, tag in enumerate(["甲", "甲::乙", "甲::乙::丙"]):
            self.assertEqual(tags.resolve(c, False, f"all:{key}:0:{i}"), ("all", tag))
            self.assertEqual(tags.resolve(c, False, f"copy:{key}:0:{i}"), ("copy", "甲::乙::丙"))
        for cmd in (
            "all:A",
            f"all:{key}:0:-1",
            f"all:{key}:0:3",
            f"copy:{key}:9:1",
            f"deck:{key}:0:1 OR deck:*",
            f"all:{c.id}:1:q:0:1",
            "all:0:0:q:0:0",
            "deck:💥",
        ):
            self.assertIsNone(tags.resolve(c, False, cmd))
        self.assertIsNone(tags.resolve(c, True, f"all:{key}:0:0"))

    def test_escape_and_idempotence(self):
        value = "</plaintext><script>alert(1)</script>"
        c = self.add(value)
        for raw in (c.question(), c.answer()):
            self.assertIn(RAW + value, raw)
            prepared = tags.prepare(raw, c, enabled=True, interval=400)
            self.assertNotIn(value, prepared)
            self.assertIn("&lt;script&gt;", prepared)
            self.assertEqual(prepared, tags.prepare(prepared, c, enabled=True, interval=400))
            self.assertIn('data-delay="0"', tags.prepare(raw, c, enabled=False, interval=400))
        without = self.add()
        self.assertEqual(
            without.question(),
            tags.prepare(without.question(), without, enabled=True, interval=400),
        )

    def test_filter_compatibility(self):
        for slot in ("{{Tags}}", "{{clickable::Tags}}"):
            with self.subTest(slot):
                model = new_model(self.col)
                model["name"] = "Anki"
                set_faces(model, legacy=True)
                template = model["tmpls"][0]
                for face in ("qfmt", "afmt"):
                    template[face] = (
                        template[face].replace(SLOT, tags.OLD + slot + "</div>").removesuffix(TAIL)
                    )
                model["id"] = self.model["id"]
                self.col.models.update_dict(model)
                self.model = self.col.models.get(model["id"])
                c = self.add("Alpha")
                rendered = c.question().replace(
                    ">Alpha</div>", '><kbd onclick="old()">Alpha</kbd></div>'
                )
                prepared = tags.prepare(rendered, c, enabled=True, interval=450)
                self.assertNotIn("old()", prepared)
                self.assertEqual(prepared.count('data-md-tags="'), 1)

    def test_scope(self):
        model = new_model(self.col)
        model["name"] = "Other"
        self.model = self.col.models.get(self.col.models.add_dict(model).id)
        card = self.add("A")
        self.assertFalse(tags.managed(card, False))
        self.assertEqual(
            card.question(), tags.prepare(card.question(), card, enabled=True, interval=450)
        )
        self.assertIsNone(tags.resolve(card, False, f"copy:{card.id}:0:q:0:0"))

    def test_template(self):
        model = self.model
        model["css"] += "\n.tags{font-size:17px;} /* custom */"
        css = model["css"]
        for legacy in (False, True):
            set_faces(model, legacy=legacy)
            self.assertEqual(css, model["css"])
            self.assertEqual(tuple(self.col.models.field_names(model)), FIELDS)
            for face in ("qfmt", "afmt"):
                value = model["tmpls"][0][face]
                self.assertEqual(value.count("{{Tags}}"), 1)
                self.assertNotIn("clickable:", value)
                self.assertNotIn("md-tag:", value)
