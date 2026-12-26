"""Markdown source, Anki-ready HTML and lossless reuse of untouched legacy fields."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from functools import lru_cache
from urllib.parse import unquote

from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from markdownify import MarkdownConverter
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

MODEL = "Anki"
VISIBLE = ("Content", "Extra", "Memory Aid", "Reference")
FIELDS = (*VISIBLE, "Title", "Markdown")
BASIC = '<span class="anki-basic" hidden>{{c1::}}</span>'
CLOZE = re.compile(r"\{\{c(\d+(?:,\d+)*)::")
TITLE = re.compile(r"^<div class=\"title\">(.*?)</div>", re.DOTALL)
MATH = re.compile(
    r"\\\((.+?)\\\)|\\\[(.+?)\\\]|\$\$(.+?)\$\$|\$(?![\s$])([^\n$]*?\S)\$(?!\d)", re.DOTALL
)
CARD_LINK = re.compile(r"\[([^\[\]\n]*)\]\(([cn]id[a-z]\d{13})\)")
FORMATTER = HtmlFormatter(nowrap=True)
MATH_OR_CODE = re.compile(r"(?P<tick>`+).*?(?P=tick)|" + MATH.pattern, re.DOTALL)


def _special(state, silent):
    """Read TeX before Markdown consumes escapes, and keep Anki links local."""
    start = state.pos
    if state.src[start] == "[":
        match = CARD_LINK.match(state.src, start, state.posMax)
        if not match:
            return False
        label, ref = match.groups()
        markup = (
            f'<a class="go" data-anki-ref="{ref}" href="#{ref}">{html.escape(label or ref)}</a>'
        )
    elif state.src[start] in ("$", "\\"):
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


def _highlight(src, lang, attrs):
    # Pygments splits the braces of native clozes into separate spans.
    code = html.escape(src)
    if lang and not CLOZE.search(src):
        try:
            code = highlight(src, get_lexer_by_name(lang, stripnl=False), FORMATTER)
        except ClassNotFound:
            pass
    return '<pre class="highlight md-code"><code>' + code.rstrip("\n") + "</code></pre>"


MARKDOWN = MarkdownIt("commonmark", {"html": False, "breaks": True, "highlight": _highlight})
MARKDOWN.enable(["table", "strikethrough"])
MARKDOWN.inline.ruler.before("escape", "anki_math_links", _special)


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

    body = MARKDOWN.render(MATH_OR_CODE.sub(protect, source)).strip()
    body = body.replace("\ue100", "\n").replace("\ue101", "|")

    # Anki stores local media names unquoted and URL-escapes them at display time.
    def local_image(match):
        url = html.unescape(match[1])
        if re.match(r"^(?:[a-z]+:|//)", url, re.IGNORECASE):
            return match[0]
        return '<img src="' + html.escape(unquote(url), quote=True) + '"'

    return re.sub(r'<img src="([^"]*)"', local_image, body)


def combine(title: str, body: str, ordinary: bool) -> str:
    """Leave existing HTML (including media, links and cloze ordinals) intact."""
    heading = f'<div class="title">{title}</div>' if title else ""
    if not (heading or body.strip()):
        return ""
    return heading + body + (BASIC if ordinary else "")


def without_clozes(text: str) -> str:
    """Unwrap complete deletions from the inside out, discarding optional hints."""
    stack = []
    chunks = []
    cursor = 0
    for token in re.finditer(CLOZE.pattern + r"|\}\}", text):
        if token[1]:
            chunks.append(text[cursor : token.start()])
            stack.append((chunks, token[0]))
            chunks = []
        elif stack:
            answer = ("".join(chunks) + text[cursor : token.start()]).split("::", 1)[0]
            chunks, _ = stack.pop()
            chunks.append(answer)
        else:
            continue
        cursor = token.end()
    chunks.append(text[cursor:])
    while stack:
        outer, opener = stack.pop()
        chunks = [*outer, opener, *chunks]
    return "".join(chunks)


def set_content(note, source: str) -> None:
    first, _, body = source.lstrip("\n").partition("\n")
    heading = re.fullmatch(r"#\s+(.+)", first)
    if heading:
        title = MARKDOWN.renderInline(heading[1].strip())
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
    def convert_table(self, el, text, parent_tags):
        # Syntax Highlighting for Code may put multiple blocks in one table cell.
        if len(el.find_all("td")) == 1 and el.find("pre"):
            return "".join(
                self.convert_pre(pre, pre.get_text(), parent_tags) for pre in el.find_all("pre")
            )
        return super().convert_table(el, text, parent_tags)

    def convert_a(self, el, text, parent_tags):
        if ref := el.get("data-anki-ref"):
            return f"[{text}]({ref})"
        return super().convert_a(el, text, parent_tags)

    def convert_img(self, el, text, parent_tags):
        url = el.get("src", "").replace(" ", "%20")
        return f"![{el.get('alt', '')}]({url})"


CONVERTER = _LegacyConverter(heading_style="ATX", bullets="-", table_infer_header=True)


def _legacy(value: str) -> str:
    if not value:
        return ""
    soup = BeautifulSoup(value, "html.parser")
    # Prevent the converter escaping underscores in TeX subscripts.
    formulas = []
    for node in soup.find_all(string=re.compile(r"\\[\[(]")):
        if node.find_parent(["pre", "code"]) is not None:
            continue

        def stash(m):
            formulas.append(m.group())
            return f"\ue000{len(formulas) - 1}\ue001"

        node.replace_with(MATH.sub(stash, str(node)))
    text = CONVERTER.convert_soup(soup).strip()
    for index, formula in enumerate(formulas):
        text = text.replace(f"\ue000{index}\ue001", formula)
    return text


def as_markdown(key: str, value: str) -> str:
    if key != "Content":
        return _legacy(value)
    value = value.removesuffix(BASIC)
    heading = TITLE.match(value)
    if heading:
        body = _legacy(value[heading.end() :])
        title = _legacy(heading[1]).replace("\n", " ")
        return "# " + title + ("\n\n" + body if body else "")
    return _legacy(value)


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
                self.sources[key] = entry[1]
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
                self.saved[key] = [_digest(note[key]), source]
            else:
                self.saved.pop(key, None)
        self.sources[key] = source
        self._store_sources()

    def change_html(self, key: str, value: str) -> None:
        """A native edit becomes the new baseline, never re-render its HTML."""
        _set_html(self.note, key, value)
        self.saved.pop(key, None)
        self.initial_saved.pop(key, None)
        self.original[key] = self.note[key]
        if key == "Content":
            self.original["Title"] = self.note["Title"]
        self.sources[key] = self.initial[key] = as_markdown(key, self.note[key])
        self._store_sources()

    def _store_sources(self) -> None:
        # Keep literal {{cN::...}}, <img> and [sound:...] out of Anki's field scanning.
        payload = json.dumps(self.saved, ensure_ascii=False, separators=(",", ":")).encode()
        self.note["Markdown"] = "md1:" + base64.b64encode(payload).decode() if self.saved else ""
