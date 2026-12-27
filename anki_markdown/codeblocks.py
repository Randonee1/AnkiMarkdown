"""Render Markdown fences and infer languages from older syntax-highlighting markup."""

from __future__ import annotations

import html
import itertools
import re
from functools import lru_cache

from bs4 import Comment
from pygments.lexers import get_lexer_by_name
from pygments.token import STANDARD_TYPES
from pygments.util import ClassNotFound

from .clozes import CLOZE, ESCAPE, parse

LANGUAGE = re.compile(r"[\w.+#-]{1,48}")
# The older add-on saved token classes but not the language. Earlier entries win a near tie.
GUESSES = (
    "cpp",
    "python",
    "sql",
    "c",
    "bash",
    "java",
    "csharp",
    "javascript",
    "lua",
    "html",
    "css",
    "json",
    "yaml",
    "make",
    "docker",
    "rust",
    "go",
)
MARKER = re.compile(CLOZE.pattern + r"|\}\}")


def _class(token) -> str:
    while token not in STANDARD_TYPES:
        token = token.parent
    kind = STANDARD_TYPES[token]
    return "" if kind == "w" else kind


@lru_cache(maxsize=256)
def _kinds(code: str, lang: str) -> list[str]:
    """One token class per character, so a cloze may start or end inside a token."""
    plain = [""] * len(code)
    if not lang:
        return plain
    try:
        # Several lexers need the final line break to recognise a comment.
        tokens = list(get_lexer_by_name(lang, stripnl=False).get_tokens(code))
    except ClassNotFound:
        return plain
    if "".join(text for _, text in tokens).removesuffix("\n") != code.removesuffix("\n"):
        return plain
    kinds = [kind for token, text in tokens for kind in [_class(token)] * len(text)]
    return (kinds + plain)[: len(code)]


def block(source: str, lang: str = "") -> str:
    """Highlight around native clozes. Their markers must stay in one piece for Anki."""
    source = source.removesuffix("\n")
    edits = {}
    for item in parse(source, [])[0]:
        edits[item.start] = (item.body, source[item.start : item.body], "")
        edits[item.end] = (item.stop, html.escape(source[item.end : item.stop]), "")
        for m in ESCAPE.finditer(source, item.body, item.end):
            # These keep a literal :: or } in the answer away from Anki's parser.
            guard = f'<span data-md-escape="1">{m[1][0]}</span>{m[1][1:]}'
            edits[m.start()] = (m.end(), guard, m[1])
    code, marks, pos = "", [], 0
    for start in sorted(edits):
        if start >= pos:
            stop, markup, literal = edits[start]
            code += source[pos:start]
            marks.append((len(code), markup, len(literal)))
            code += literal
            pos = stop
    code += source[pos:]
    kinds = _kinds(code, lang)

    def paint(start, stop):
        for kind, group in itertools.groupby(range(start, stop), kinds.__getitem__):
            chars = list(group)
            text = html.escape(code[chars[0] : chars[-1] + 1])
            yield f'<span class="{kind}">{text}</span>' if kind else text

    parts, pos = [], 0
    for start, markup, width in marks:
        parts.extend([*paint(pos, start), markup])
        pos = start + width
    parts.extend(paint(pos, len(code)))
    language = f' data-language="{lang}"' if LANGUAGE.fullmatch(lang) else ""
    return f'<pre class="highlight md-code"{language}><code>{"".join(parts)}</code></pre>'


def _color(kind: str) -> str:
    """The card styles color keywords, literals and comments."""
    return {"k": "k", "s": "s", "m": "s", "c": "c"}.get(kind[:1], "")


@lru_cache(maxsize=256)
def _guess(code: str, saved: tuple[str, ...]) -> str:
    visible = [i for i, char in enumerate(code) if not char.isspace()]
    if not any(_color(saved[i]) for i in visible):
        return ""  # Such a block looks the same without a language.

    def score(lang):
        """Two points for each character with the same token, one for the same color only."""
        kinds = _kinds(code, lang)
        return sum((_color(kinds[i]) == _color(saved[i])) + (kinds[i] == saved[i]) for i in visible)

    scores = {lang: score(lang) for lang in GUESSES}
    best = max(scores.values())
    if best <= len(visible):
        return ""
    # Highlighting rules change between versions. A tiny lead does not outweigh the order.
    return next(lang for lang in GUESSES if scores[lang] >= best - 0.04 * len(visible))


def language(pre) -> str:
    """The stored language, or the one whose highlighting matches the saved tokens."""
    lang = pre.get("data-language", "")
    if not lang and pre.code:
        lang = next((x[9:] for x in pre.code.get("class", []) if x.startswith("language-")), "")
    if lang:
        return lang if LANGUAGE.fullmatch(lang) else ""
    code, saved = "", []
    for node in pre.find_all(string=True):
        if isinstance(node, Comment):
            continue
        text = str(node).replace("\xa0", " ")
        code += text
        saved += [next(iter(node.parent.get("class", [])), "")] * len(text)
    keep = [True] * len(code)
    for m in MARKER.finditer(code):
        keep[m.start() : m.end()] = [False] * len(m[0])
    return _guess("".join(itertools.compress(code, keep)), tuple(itertools.compress(saved, keep)))
