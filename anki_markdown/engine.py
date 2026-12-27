"""Markdown source, Anki-ready HTML and lossless reuse of untouched legacy fields."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import unicodedata
from functools import lru_cache
from urllib.parse import unquote

from bs4 import BeautifulSoup, NavigableString
from markdown_it import MarkdownIt
from markdown_it.common.utils import isMdAsciiPunct, isPunctChar, isWhiteSpace
from markdown_it.rules_inline import StateInline
from markdown_it.rules_inline.state_inline import Scanned
from markdownify import MarkdownConverter, abstract_inline_conversion

from . import links
from .clozes import CLOZE, ESCAPE, MATH, parse, splice, without_clozes
from .codeblocks import block, language

MODEL = "Anki"
ADDON_MODEL = "AnkiMarkdown"
VISIBLE = ("Content", "Extra", "Memory Aid", "Reference")
FIELDS = (*VISIBLE, "Title", "Markdown")
BASIC = '<span class="anki-basic" hidden>{{c1::}}</span>'
TITLE = re.compile(r"^<div class=\"title\">(.*?)</div>", re.DOTALL)
BLOCKS = {"div", "p", "li", "ul", "ol", "table", "td", "th", "pre", "blockquote", "hr"}
# Markdown has no syntax for these. They stay HTML tags in the source, without attributes.
TAG = re.compile(r"<(u|sup|sub)>")
TAG_TEXT = re.compile(r"<(?=/?(?:u|sup|sub)>)")
# Ordinary text that Markdown would read as a list, heading, quote, rule or fence.
LITERAL = re.compile(
    r"\s*(?:\d{1,9}(?=[.)](?:\s|$))|(?=(?:[-+]|#{1,6})(?:\s|$)|>|~{3}|[-=]{2,}\s*$))"
)
BLANK_LINES = re.compile(r"(?ms)(?P<fence>^ *(?P<mark>`{3,}).*?^ *(?P=mark)$)|\n(?:[ \t]*\n){2,}")
# A cloze marker next to a block ends or starts a paragraph of ordinary text.
OPENS_BLOCK = re.compile(r"(?:<br />\n)?(\{\{c[\d,]+::)</p>")
CLOSES_BLOCK = re.compile(r"(?m)^<p>((?:::(?:(?!\{\{c)[^\n])*?)?\}\})(?:<br />\n)?")
CODE = re.compile(r"(?P<tick>`+|~{3,}).*?(?P=tick)", re.DOTALL)
MATH_OR_CODE = re.compile(CODE.pattern + "|" + MATH.pattern, re.DOTALL)


def _guard_code(markup: str) -> str:
    """Keep literal C++ scope operators and adjacent braces out of Anki's parser.

    A span survives an editable HTML round trip. Numeric entities don't.
    Explicit clozes written inside a code block retain native hint syntax.
    """

    def guard(match):
        code = match[1]
        if CLOZE.search(code):
            # A partial selection inside code keeps the cloze inside <code>.
            # Only decode the escapes used by the smart selection command.
            escaped = {
                "::": '<span data-md-escape="1">:</span>:',
                "}": '<span data-md-escape="1">}</span>',
            }
            spans, _ = parse(code, [])
            code = splice(
                code,
                [
                    (m.start(), m.end(), escaped[m[1]])
                    for item in spans
                    for m in ESCAPE.finditer(code, item.body, item.end)
                ],
            )
            return "<code>" + code + "</code>"
        code = code.replace("::", ":<span>:</span>").replace("}}", "}<span>}</span>")
        return "<code>" + code + "</code>"

    return re.sub(r"<code>(.*?)</code>", guard, markup, flags=re.DOTALL)


def _special(state, silent):
    """Read TeX before Markdown consumes escapes."""
    start = state.pos
    if state.src.startswith(r"\[", start):
        if state.linkLevel:
            return False
        if links.INLINE.match(state.src[start + 1 : state.posMax]):
            # Keep an escaped legacy example distinct from an old plain HTML link.
            if not silent:
                state.push("html_inline", "", 0).content = "&#91;"
            state.pos += 2
            return True
    if state.src[start] in ("$", "\\"):
        match = MATH.match(state.src, start, state.posMax)
        if not match:
            return False
        inline, display, block, dollar = match.groups()
        formula = html.escape((inline or display or block or dollar).strip(), quote=False)
        markup = r"\[" + formula + r"\]" if block or display else r"\(" + formula + r"\)"
    else:
        return False
    if not silent:
        state.push("html_inline", "", 0).content = markup
    state.pos = match.end()
    return True


def _tag(state, silent):
    """Underline, superscript and subscript. Unclosed tags remain visible text."""
    match = TAG.match(state.src, state.pos, state.posMax)
    if not match:
        return False
    name, limit = match[1], state.posMax
    end = state.src.find(f"</{name}>", match.end(), limit)
    if end < 0:
        return False
    if not silent:
        state.push(f"{name}_open", name, 1)
        state.pos, state.posMax = match.end(), end
        state.md.inline.tokenize(state)
        state.posMax = limit
        state.push(f"{name}_close", name, -1)
    state.pos = end + len(f"</{name}>")
    return True


def _is_cjk(char: str) -> bool:
    return unicodedata.east_asian_width(char) in ("W", "F") or char in "“”‘’…—·"


class _Inline(StateInline):
    """CommonMark expects spaces around bold text that touches punctuation. Chinese has none."""

    def scanDelims(self, start, canSplitWord):
        found = super().scanDelims(start, canSplitWord)
        if not canSplitWord:
            return found
        stop = start + found.length
        last = self.src[start - 1] if start else " "
        following = self.src[stop] if stop < self.posMax else " "

        def joins(inner, outer):
            """The inner side touches the text, or punctuation that starts or ends there."""
            if isWhiteSpace(ord(inner)):
                return False
            if _is_cjk(inner) or not (isMdAsciiPunct(ord(inner)) or isPunctChar(inner)):
                return True
            return (
                isWhiteSpace(ord(outer))
                or isMdAsciiPunct(ord(outer))
                or isPunctChar(outer)
                or _is_cjk(outer)
            )

        return Scanned(joins(following, last), joins(last, following), found.length)


def _parse_inline(src, md, env, tokens):
    state = _Inline(src, md, env, tokens)
    md.inline.tokenize(state)
    for rule in md.inline.ruler2.getRules(""):
        rule(state)
    return state.tokens


MARKDOWN = MarkdownIt(
    "commonmark",
    {"html": False, "breaks": True, "highlight": lambda source, lang, _: block(source, lang)},
)
MARKDOWN.enable(["table", "strikethrough"])
MARKDOWN.inline.ruler.before("escape", "anki_math_links", _special)
MARKDOWN.inline.ruler.before("escape", "anki_tags", _tag)
MARKDOWN.add_render_rule("link_open", links.render_link)
MARKDOWN.inline.parse = _parse_inline


@lru_cache(maxsize=96)
def render(source: str) -> str:
    if not source.strip():
        return ""

    # The Markdown block parser runs before inline math. Protect multiline TeX
    # from being split at blank lines, '=' underlines, lists and table pipes.
    def protect(match):
        if match["tick"]:
            return match[0]
        return match[0].replace("\n", "\ue100").replace("|", "\ue101")

    body = _guard_code(MARKDOWN.render(MATH_OR_CODE.sub(protect, source)).strip())
    # A deletion around a fenced block must not put the closing </p> inside
    # the answer. Keep both sides valid even after Anki replaces the deletion.
    body = OPENS_BLOCK.sub(r"</p>\n\1", body)
    body = CLOSES_BLOCK.sub(r"\1\n<p>", body)
    body = re.sub(r"<p></p>\n?|\n<p></p>", "", body)
    body = body.replace("\ue100", "\n").replace("\ue101", "|")

    # Anki stores local media names unquoted and URL-escapes them at display time.
    def local_image(match):
        url = html.unescape(match[1])
        if re.match(r"^(?:[a-z]+:|//)", url, re.IGNORECASE):
            return match[0]
        return '<img src="' + html.escape(unquote(url), quote=True) + '"'

    body = links.rewrite_html(body, raw=False)
    return re.sub(r'<img src="([^"]*)"', local_image, body)


def combine(title: str, body: str, ordinary: bool) -> str:
    """Leave existing HTML (including media, links and cloze ordinals) intact."""
    heading = f'<div class="title">{title}</div>' if title else ""
    if not (heading or body.strip()):
        return ""
    return heading + body + (BASIC if ordinary else "")


def set_content(note, source: str) -> None:
    first, _, body = source.lstrip("\n").partition("\n")
    heading = re.fullmatch(r"#\s+(.+)", first)
    if heading:
        title = _guard_code(MARKDOWN.renderInline(heading[1].strip()))
    else:
        title, body = "", source
    # Ask Anki about actual ordinals, including shared and nested deletions.
    _set_html(note, "Content", combine(title, render(body), False))


def _set_html(note, key: str, value: str) -> None:
    """Keep the editor free of the synthetic deletion used for ordinary cards."""
    if key != "Content":
        # Back-side examples should not contribute cloze ordinals.
        note[key] = CLOZE.sub(r"&#123;{c\1::", value)
        return
    note[key] = value.removesuffix(BASIC)
    heading = TITLE.match(note[key])
    note["Title"] = without_clozes(heading[1]) if heading else ""
    if note["Content"] and not note.cloze_numbers_in_fields():
        note["Content"] += BASIC


def numbers(note) -> list[int]:
    if not note["Content"] or note["Content"].endswith(BASIC):
        return []
    return sorted(set(note.cloze_numbers_in_fields()))


class _LegacyConverter(MarkdownConverter):
    convert_u = abstract_inline_conversion(lambda self: "<u>")

    def escape(self, text, parent_tags):
        if "a" in parent_tags:
            return links.escape_label(text)
        text = re.sub(r"(?<![!\\])\[(?=[^\]\n]*\]\((?:anki://|[cn]idd))", r"\\[", text)
        return TAG_TEXT.sub(r"\\<", super().escape(text, parent_tags))

    def convert_br(self, el, text, parent_tags):
        # Line breaks are kept as typed, so the two trailing spaces are not needed.
        return " " if "_inline" in parent_tags else "\n"

    def convert_pre(self, el, text, parent_tags):
        # Code can contain its own triple ticks or leading spaces. Do not let
        # inline formatting or syntax-highlighter spans modify the code.
        code = el.get_text().removesuffix("\n")
        lang = language(el)
        count = max((len(m[0]) for m in re.finditer(r"`+", code)), default=0)
        fence = "`" * max(3, count + 1)
        return f"\n\n{fence}{lang}\n{code}\n{fence}\n\n"

    def convert_table(self, el, text, parent_tags):
        # Syntax Highlighting for Code may put multiple blocks in one table cell.
        if len(el.find_all("td")) == 1 and el.find("pre"):
            return "".join(
                self.convert_pre(pre, pre.get_text(), parent_tags) for pre in el.find_all("pre")
            )
        return super().convert_table(el, text, parent_tags)

    def convert_a(self, el, text, parent_tags):
        if ref := links.anchor_target(el):
            return f"[{text}]({ref})"
        return super().convert_a(el, text, parent_tags)

    def convert_img(self, el, text, parent_tags):
        url = el.get("src", "").replace(" ", "%20")
        return f"![{el.get('alt', '')}]({url})"


CONVERTER = _LegacyConverter(
    heading_style="ATX",
    bullets="-",
    table_infer_header=True,
    sup_symbol="<sup>",
    sub_symbol="<sub>",
)


def _prepare_code(soup) -> None:
    """Markdown has no line breaks inside inline code and no code spans side by side."""
    for br in soup.select("pre br"):
        br.replace_with("\n")
    for node in soup.find_all(string=lambda text: "\xa0" in text):
        if type(node) is NavigableString and node.find_parent(["pre", "code"]):
            node.replace_with(node.replace("\xa0", " "))
    for code in soup.find_all("code"):
        if code.find_parent("pre"):
            continue
        if code.find("br"):
            for br in code.find_all("br"):
                br.replace_with("\n")
            if "\n" in code.get_text().strip():
                code.name = "pre"
                continue
        if getattr(code.next_sibling, "name", None) == "code":
            code.insert_after(" ")


def _prepare_lists(soup) -> None:
    """Older editors put a nested list next to its item. Markdown needs it inside."""
    for nested in soup.select("ul > ul, ul > ol, ol > ul, ol > ol"):
        parent = nested.parent
        item = nested.find_previous_sibling("li")
        if not item and getattr(parent.previous_sibling, "name", None) in ("ul", "ol"):
            # An indented list on its own belongs to the last item of the list above.
            item = next(iter(parent.previous_sibling.find_all("li", recursive=False)[::-1]), None)
        if item:
            item.append(nested.extract())
            if not parent.find(True):
                parent.decompose()


def _starts_line(node) -> bool:
    while True:
        before = node.previous_sibling
        while isinstance(before, NavigableString) and not before.strip():
            before = before.previous_sibling
        if before:
            return before.name in BLOCKS or before.name == "br"
        node = node.parent
        if node is None or node.name in BLOCKS or node.name == "[document]":
            return True


def _legacy(value: str) -> str:
    if not value:
        return ""
    soup = BeautifulSoup(value, "html.parser")
    for span in soup.select('code span[data-md-escape="1"]'):
        span.replace_with("\\" + span.get_text())
    for br in soup.find_all("br"):
        # The line break in the HTML itself is only whitespace.
        after = br.next_sibling
        if type(after) is NavigableString and after.startswith("\n"):
            after.replace_with(after.lstrip("\n"))
    _prepare_code(soup)
    _prepare_lists(soup)
    for font in soup.select('font[face="monospace"]'):
        font.name = "code"
    # Prevent the converter escaping underscores in TeX subscripts.
    formulas = []
    for node in soup.find_all(string=re.compile(r"\\[\[(]")):
        if node.find_parent(["pre", "code"]) is not None:
            continue

        def stash(m):
            formulas.append(m.group())
            return f"\ue000{len(formulas) - 1}\ue001"

        node.replace_with(MATH.sub(stash, str(node)))
    for node in soup.find_all(string=LITERAL.match):
        if _starts_line(node) and not node.find_parent(["pre", "code"]):
            stop = LITERAL.match(node).end()
            node.replace_with(node[:stop] + "\ue002" + node[stop:])
    text = CONVERTER.convert_soup(soup).strip().replace("\ue002", "\\")
    text = BLANK_LINES.sub(lambda m: m["fence"] or "\n\n", text)
    for index, formula in enumerate(formulas):
        text = text.replace(f"\ue000{index}\ue001", formula)
    return text


def as_markdown(key: str, value: str, *, upgrade=True) -> str:
    if upgrade:
        value = links.rewrite_html(value)
    if key != "Content":
        return _legacy(value)
    value = value.removesuffix(BASIC)
    heading = TITLE.match(value)
    if heading:
        body = _legacy(value[heading.end() :])
        title = _legacy(heading[1]).replace("\n", " ")
        return "# " + title + ("\n\n" + body if body else "")
    return _legacy(value)


def canonical_source(key, value, source):
    source = links.upgrade_source(source)
    # An old bare token has no destination brackets to edit. Reuse the rich
    # converter only when it became a real anchor, never for code/URL examples.
    for match in links.INLINE.finditer(source):
        if match[3]:
            uri = links.destination(match[3])
            if uri in links.rewrite_html(value) and uri not in source:
                return as_markdown(key, value)
    return source


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _decode(value: str) -> dict:
    if value.startswith("md1:"):
        try:
            data = json.loads(base64.b64decode(value[4:], validate=True))
            if isinstance(data, dict):
                return data
        except (ValueError, UnicodeError):
            pass
    return {}


def _encode(saved: dict) -> str:
    # Keep literal {{cN::...}}, <img> and [sound:...] out of Anki's field scanning.
    payload = json.dumps(saved, ensure_ascii=False, separators=(",", ":")).encode()
    return "md1:" + base64.b64encode(payload).decode() if saved else ""


class Draft:
    """Only re-render fields the user edits. Stale sources never replace external changes."""

    def __init__(self, note):
        self.note = note
        self.original = dict(note.items())
        self.saved = {}
        self.sources = {}
        encoded = _decode(note["Markdown"])
        for key in VISIBLE:
            entry = encoded.get(key)
            if (
                isinstance(entry, list)
                and len(entry) == 2
                and isinstance(entry[1], str)
                and entry[0] == _digest(note[key])
            ):
                self.saved[key] = entry
                self.sources[key] = canonical_source(key, note[key], entry[1])
            else:
                self.sources[key] = as_markdown(key, note[key])
        self.initial = self.sources.copy()
        self.initial_saved = self.saved.copy()

    def change(self, key: str, source: str) -> None:
        if source == self.sources[key]:
            return
        note = self.note
        if source == self.initial[key]:
            note[key] = self.original[key]
            if key == "Content":
                note["Title"] = self.original["Title"]
            if key in self.initial_saved:
                self.saved[key] = self.initial_saved[key]
            else:
                self.saved.pop(key, None)
        else:
            if key == "Content":
                set_content(note, source)
            else:
                _set_html(note, key, render(source))
            if note[key]:
                self.saved[key] = [_digest(note[key]), canonical_source(key, note[key], source)]
            else:
                self.saved.pop(key, None)
        self.sources[key] = source
        self._store_sources()

    def change_html(self, key: str, value: str) -> None:
        """A native edit becomes the new baseline, never re-render its HTML."""
        _set_html(self.note, key, links.rewrite_html(value))
        self.saved.pop(key, None)
        self.initial_saved.pop(key, None)
        self.original[key] = self.note[key]
        if key == "Content":
            self.original["Title"] = self.note["Title"]
        self.sources[key] = self.initial[key] = as_markdown(key, self.note[key])
        self._store_sources()

    def _store_sources(self) -> None:
        self.note["Markdown"] = _encode(self.saved)
