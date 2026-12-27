"""Markdown, legacy Link Cards, and offline migration regressions."""

import re
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from anki.collection import Collection
from bs4 import BeautifulSoup

from anki_markdown.engine import (
    MODEL,
    VISIBLE,
    Draft,
    _decode,
    _digest,
    _encode,
    as_markdown,
    render,
)
from anki_markdown.links import destination, rewrite_html, source_link, upgrade_source
from anki_markdown.migrate_links import migrate_links, restore_links, save_manifest
from anki_markdown.templates import new_model

CARD = "anki://card/1234567890123"
NOTE = "anki://note/1234567890123"
OLD = "cidd1234567890123"


def anchors(html):
    return [(a["href"], a.get_text()) for a in BeautifulSoup(html, "html.parser").find_all("a")]


class Links(unittest.TestCase):
    def test_typed_links(self):
        for uri, label in (
            ("anki://note/10001", "TCP 与 UDP"),
            ("anki://card/20001", "TCP 的特点"),
        ):
            source = f"[{label}]({uri})"
            value = render(source)
            self.assertEqual(anchors(value), [("#" + uri, label)])
            self.assertEqual(as_markdown("Reference", value), source)
            self.assertNotRegex(value, r"[cn]idd[0-9]+")
            self.assertEqual(rewrite_html(value), value)

    def test_title_escaping(self):
        label = r'例 [x] " & <script> \path $x$ *a* ~~b~~ _u_ | 😃'
        source = source_link(label, NOTE)
        self.assertEqual(anchors(render(source)), [("#" + NOTE, label)])
        self.assertNotIn("<script>", render(source))
        self.assertEqual(as_markdown("Content", render(source)), source)

    def test_strict_target(self):
        self.assertEqual(
            destination("anki://note/9223372036854775807"), "anki://note/9223372036854775807"
        )
        for suffix in (
            "0",
            "01",
            "-3",
            "+2",
            "４",
            "5?",
            "1#x",
            "1/2",
            "1\n",
            "9223372036854775808",
        ):
            self.assertIsNone(destination("anki://card/" + suffix))
        for bad in ("anki://card/1?x=y", "anki://x/1", "anki://note/01", "anki://card/1#x"):
            self.assertEqual(anchors(render(f"[test]({bad})")), [("#anki-invalid", "test")])
        self.assertIsNone(destination("cide1234567890123"))
        self.assertIsNone(destination("foo#" + CARD))

    def test_old_anchor_and_plain_legacy(self):
        for html in (
            f'<a data-anki-ref="{OLD}" href="#{OLD}">标题</a>',
            f'<a href="#{OLD}">标题</a>',
            "<a onclick=\"pycmd('1423933177_cidd_1234567890123');\">标题</a>",
            f'<a href="javascript:pycmd(\x60{OLD}\x60);">标题</a>',
            f'<a href="{CARD}">标题</a>',
            f"标题：{OLD}",
            f"{OLD}：标题",
            f"[标题]({OLD})",
        ):
            updated = rewrite_html(html)
            self.assertEqual(anchors(updated), [("#" + CARD, "标题")])
            self.assertEqual(rewrite_html(updated), updated)
            self.assertEqual(as_markdown("Extra", html), f"[标题]({CARD})")
        self.assertEqual(anchors(render("[注](nidd1234567890123)")), [("#" + NOTE, "注")])

    def test_unlabelled_and_repeated(self):
        for text in (OLD, f"[]({OLD})", f"[]({CARD})"):
            self.assertEqual(anchors(render(text)), [("#" + CARD, "卡片 1234567890123")])
        self.assertEqual(
            anchors(render(f"前 {OLD} 和 {OLD} 后")), [("#" + CARD, "卡片 1234567890123")] * 2
        )
        self.assertIn("前 ", render(f"前 {OLD}"))

    def test_literal_code_math_external_and_media(self):
        for literal in (
            f"<code>{OLD}</code>",
            f"<pre>{OLD}</pre>",
            f"<!-- {OLD} -->",
            f"<img src='{OLD}.png'>",
            f"[sound:{OLD}.mp3]",
            rf"\({OLD}\)",
            "$" + OLD + "$",
            "https://x.test/?q=" + OLD,
            f'<a href="https://x.test/#{OLD}">{OLD}</a>',
            rf"\{OLD}",
            f"{OLD}9",
            f"prefix{OLD}",
            f"#{OLD}",
            f"\\[例]({OLD})",
        ):
            self.assertEqual(rewrite_html(literal), literal)
        for example in (f"\\[x]({OLD})", f"\\[x]({NOTE})", f"\x60[x]({OLD})\x60"):
            self.assertFalse(anchors(rewrite_html(render(example))))
            self.assertEqual(upgrade_source(example), example)
            self.assertEqual(as_markdown("Reference", render(example)), example)
        self.assertIn(f'<img src="{OLD}.png"', render(f"![]({OLD}.png)"))
        self.assertEqual(
            anchors(render(f"[web](https://x.org/{OLD})")), [(f"https://x.org/{OLD}", "web")]
        )

    def test_rich_label_roundtrip(self):
        before = f"<ol><li><code>a_b()</code> 和 <b>参数</b>：{OLD}</li></ol>"
        rich = rewrite_html(before)
        source = as_markdown("Reference", rich)
        self.assertIn(f"[\x60a_b()\x60 和 **参数**]({CARD})", source)
        self.assertEqual(anchors(render(source)), anchors(rich))
        self.assertIn("<code>a_b()</code>", render(source))


class Migration(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.col = Collection(str(self.root / "collection.anki2"))
        self.addCleanup(self.col.close)
        model = new_model(self.col)
        model["name"] = MODEL
        self.model = self.col.models.get(self.col.models.add_dict(model).id)
        self.n = self.col.new_note(self.model)
        Draft(self.n).change("Content", "{{c1::x}} {{c3::y}}")
        self.col.add_note(self.n, 1)
        self.cid = next(c.id for c in self.n.cards() if c.ord == 2)

    def test_all_fields_and_cache(self):
        for key in VISIBLE:
            n = self.col.new_note(self.model)
            Draft(n).change(key, f"[标题]({OLD})")
            self.assertEqual(Draft(n).sources[key], f"[标题]({CARD})")
            Draft(n).change_html(key, f'<a href="{NOTE}">校对</a>')
            self.assertEqual(Draft(n).sources[key], f"[校对]({NOTE})")
            Draft(n).change(key, OLD)
            self.assertEqual(Draft(n).sources[key], f"[卡片 1234567890123]({CARD})")

    def test_cached_bare_token(self):
        n = self.n
        n["Extra"] = f"旧：cidd{self.cid}"
        n["Markdown"] = _encode({"Extra": [_digest(n["Extra"]), n["Extra"]]})
        self.col.update_note(n)
        self.assertEqual(migrate_links(self.col, {})["references"], 1)
        cache = _decode(self.col.get_note(n.id)["Markdown"])
        self.assertEqual(cache["Extra"][1], f"[旧](anki://note/{n.id})")

    def test_migration(self):
        n = self.n
        n["Extra"] = f'<a href="#cidd{self.cid}">链接</a>'
        n["Memory Aid"] = f"旧：nidd{n.id}"
        n["Reference"] = f"<ol><li>甲：cidd{self.cid}</li><li>乙：cidd{self.cid}</li></ol>"
        n["Markdown"] = _encode({"Extra": [_digest(n["Extra"]), f"[链接](cidd{self.cid})"]})
        self.col.update_note(n)
        ids = n.card_ids()
        plan = {}
        summary = migrate_links(self.col, plan)
        self.assertEqual((summary["references"], summary["targets"]), (4, 1))
        current = self.col.get_note(n.id)
        self.assertEqual(current.card_ids(), ids)
        self.assertEqual(current.guid, n.guid)
        self.assertEqual(current["Content"], n["Content"])
        self.assertEqual(_decode(current["Markdown"])["Extra"][1], f"[链接](anki://note/{n.id})")
        self.assertIn(f"[旧](anki://note/{n.id})", Draft(current).sources["Memory Aid"])
        self.assertEqual(
            re.findall("anki://note/[0-9]+", Draft(current).sources["Reference"]),
            [f"anki://note/{n.id}"] * 2,
        )
        self.assertFalse(migrate_links(self.col, {})["changed"])

    def test_invalid_legacy_and_mixed_content(self):
        n = self.n
        n["Reference"] = f"失效：{OLD}<br>有效：cidd{self.cid}<br><code>{OLD}</code>"
        self.col.update_note(n)
        result = migrate_links(self.col, {})
        self.assertEqual(result["skipped"], {"missing": 1, "remaining_tokens": 2})
        self.assertEqual(result["references"], 1)
        value = self.col.get_note(n.id)["Reference"]
        self.assertTrue(value.startswith(f"失效：{OLD}<br>"))
        self.assertEqual(anchors(value), [("#anki://note/" + str(n.id), "有效")])

    def test_restore_conflict(self):
        n = self.n
        n["Reference"] = f"旧：cidd{self.cid}"
        self.col.update_note(n)
        folder = self.root / "backup"
        folder.mkdir()
        with closing(sqlite3.connect(folder / "collection.anki2")) as db:
            db.execute("create table notes(id, guid, mid, flds)")
            db.execute(
                "insert into notes values(?,?,?,?)", (n.id, n.guid, n.mid, n.joined_fields())
            )
            db.commit()
        manifest = {}
        migrate_links(self.col, manifest)
        save_manifest(folder, manifest)
        after = self.col.get_note(n.id)
        edited = self.col.get_note(n.id)
        edited["Extra"] = "新编辑"
        self.col.update_note(edited)
        with self.assertRaises(ValueError):
            restore_links(self.col, folder)
        self.col.update_note(after)
        self.assertEqual(restore_links(self.col, folder)["restored"], 1)
        self.assertEqual(self.col.get_note(n.id).fields, n.fields)
        self.assertFalse(restore_links(self.col, folder)["changed"])

    def test_retains_raw_attributes_and_untouched_examples(self):
        note = self.n
        card = f"anki://card/{self.cid}"
        target = f"anki://note/{note.id}"
        sample = f'<pre><code>{card}</code></pre><a href="https://example.org/?q={card}">{card}</a>'
        attrs = f"""title='href="{card}"' style="color: red" """
        note["Memory Aid"] = (
            sample + f"<a {attrs}href = '#{card}' data-anki-ref='{card}'><i>go</i></a>"
        )
        note["Title"] = f'<a href="#{card}">Title</a>'
        self.col.update_note(note)
        plan = {}
        result = migrate_links(self.col, plan)
        self.assertEqual(result["fields"], {"Memory Aid": 1, "Title": 1})
        after = self.col.get_note(note.id)
        self.assertEqual(
            after["Memory Aid"],
            sample + f"<a {attrs}href = '#{target}' data-anki-ref='{target}'><i>go</i></a>",
        )
        self.assertEqual(after["Title"], f'<a href="#{target}">Title</a>')
        self.assertEqual(plan[str(note.id)]["links"]["Title"], [(card, target)])
        self.assertFalse(migrate_links(self.col, {})["changed"])

    def test_source_examples_and_math_caption(self):
        n = self.n
        card = f"anki://card/{self.cid}"
        link = rf"[\(x[1]\) **标题**]({card})"
        examples = f"`[literal]({card})`  \\[skip]({card}) [url](https://example.org/?q={card})"
        source = link + "\n\n" + examples
        Draft(n).change("Reference", source)
        self.col.update_note(n)
        self.assertEqual(migrate_links(self.col, {})["references"], 1)
        value = Draft(self.col.get_note(n.id)).sources["Reference"]
        self.assertEqual(value, link.replace(card, f"anki://note/{n.id}") + "\n\n" + examples)

    def test_stale_source_does_not_replace_current_html(self):
        n = self.n
        n["Reference"] = "edited in rich text"
        n["Markdown"] = _encode({"Reference": ["stale", f"[old](anki://card/{self.cid})"]})
        self.col.update_note(n)
        migrate_links(self.col, {})
        after = self.col.get_note(n.id)
        self.assertEqual(
            _decode(after["Markdown"])["Reference"], ["stale", f"[old](anki://note/{n.id})"]
        )
        self.assertEqual(Draft(after).sources["Reference"], "edited in rich text")
        self.assertFalse(migrate_links(self.col, {})["changed"])

    def test_missing_card_does_not_use_equal_note_id(self):
        n = self.n
        n["Reference"] = f'<a href="#{CARD}">missing</a>'
        self.col.update_note(n)
        result = migrate_links(self.col, {})
        self.assertFalse(result["changed"])
        self.assertEqual(result["skipped"], {"missing": 1})
        self.assertEqual(self.col.get_note(n.id)["Reference"], n["Reference"])

    def test_sibling_cards_keep_both_labels_and_private_mapping(self):
        n = self.n
        a, b = sorted(n.card_ids())
        source = f"[a](anki://card/{a})   [b](anki://card/{b})"
        Draft(n).change("Reference", source)
        self.col.update_note(n)
        plan = {}
        result = migrate_links(self.col, plan)
        self.assertEqual(
            (
                result["references"],
                result["cards"],
                result["targets"],
                result["multi_card_references"],
            ),
            (2, 2, 1, 2),
        )
        self.assertEqual(
            plan[str(n.id)]["links"]["Reference"],
            [(f"anki://card/{i}", f"anki://note/{n.id}") for i in (a, b)],
        )
        self.assertEqual(
            Draft(self.col.get_note(n.id)).sources["Reference"],
            f"[a](anki://note/{n.id})   [b](anki://note/{n.id})",
        )
