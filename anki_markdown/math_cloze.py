"""Restore cloze ranges that Anki's native TeX filter flattens at display time."""

import html
import json
import re
from hashlib import sha256
from pathlib import Path

from . import tags
from .clozes import parse, splice, without_clozes

HERE = Path(__file__).parent
STYLE = (HERE / "math_cloze.css").read_text()
SCRIPT = (HERE / "math_cloze.js").read_text()
LEGACY = (HERE / "legacy.js").read_text()
OLD_LOADER = "5e788a5709586751de46d7fae4bb05391673ffd2a2288e4605b5eb3499a935df"
FORMULA = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]", re.DOTALL)
# Keep nested tables and escaped punctuation intact. Only boundaries in the
# outer environment need separate classes (a class cannot cross a table cell).
TOKEN = re.compile(r"\\(?:begin|end)\{[^{}]*\}|\\\\(?:\*?(?:\[[^]]*\])?)|\\[a-zA-Z]+|\\.|[{}&]")
TEXT = re.compile(r"\\(?:text(?:normal|rm|it|bf|sf|tt)?|mbox)\s*\{")


def text_mode(before):
    """MathJax treats \\class as literal text inside \\text. Split and resume it."""
    stack = []
    for token in TOKEN.finditer(before):
        if token[0] == "{":
            stack.append(token.end())
        elif token[0] == "}" and stack:
            stack.pop()
    if stack:
        match = re.search(TEXT.pattern + "$", before[: stack[-1]])
        if match:
            return match[0]


def cells(tex):
    depth = 0
    pos = 0
    for m in TOKEN.finditer(tex):
        if m[0] == "{" or m[0].startswith(r"\begin{"):
            depth += 1
        elif m[0] == "}" or m[0].startswith(r"\end{"):
            depth -= 1
        elif not depth and (m[0] == "&" or m[0].startswith("\\\\")):
            yield pos, m.start()
            pos = m.end()
    yield pos, len(tex)


def decorate(formula, ordinal, question):
    """Return the native spelling to verify at this position, plus the styled TeX."""
    src = html.unescape(formula)
    spans, pending = parse(src, [])
    if pending or not spans or "<" in formula:
        return None
    expected, styled, hints = [], [], []
    covered = 0
    for item in spans:
        if item.start < covered:
            continue
        active = ordinal is None or str(ordinal) in item.ids.split(",")
        if not active:
            for edits in (expected, styled):
                edits.extend([(item.start, item.body, ""), (item.end, item.stop, "")])
            continue
        covered = item.stop
        answer = without_clozes(src[item.body : item.end])
        hint = item.label(src)
        native = "[" + (hint or "...") + "]" if question else answer
        expected.append((item.start, item.stop, native))
        mode = text_mode(src[: item.start])
        edits = []
        for start, end in [(0, len(answer))] if mode else cells(answer):
            part = answer[start:end]
            if not part.strip():
                continue
            index = len(hints)
            hints.append(hint if ordinal is not None and not edits else "")
            value = mode + part + "}" if mode else part
            mark = rf"\class{{md-gap md-gap-{index}}}{{{value}}}"
            if mode:
                mark = "}" + mark + mode
            elif start == 0 and src[: item.start].rstrip().endswith(("^", "_")):
                mark = "{" + mark + "}"
            edits.append((start, end, mark))
        if not edits:
            return None
        styled.append((item.start, item.stop, splice(answer, edits)))
    if not hints:
        return None
    data = html.escape(json.dumps(hints, ensure_ascii=False), quote=True)
    tex = html.escape(splice(src, styled), quote=False)
    # Never paint raw TeX or an unverified question, even on a cold WebView.
    wrapper = f'<span class="md-tex" style="opacity:0" data-hints="{data}">{tex}</span>'
    return splice(src, expected), wrapper


def mark_content(source, rendered, ordinal, question):
    # An outer active deletion has no formula in the native question. It is
    # handled separately by the original data-cloze span. Do not match by value:
    # different slots can have identical equations, answers and placeholders.
    hidden = []
    if question:
        hidden = [s for s in parse(source, [])[0] if str(ordinal) in s.ids.split(",")]
    original = [
        m
        for m in FORMULA.finditer(source)
        if not any(s.body <= m.start() and m.end() <= s.stop for s in hidden)
    ]
    actual = list(FORMULA.finditer(rendered))
    if len(original) != len(actual):
        return rendered
    edits = []
    for src, out in zip(original, actual):
        if "{{c" not in src[0]:
            continue
        result = decorate(src[0], ordinal, question)
        if result and result[0] == html.unescape(out[0]):
            edits.append((out.start(), out.end(), result[1]))
    return splice(rendered, edits)


def prepare(text, card, *, preview=False):
    before, body, rest = text.partition(tags.BODY)
    back = tags.BACK in before
    if not body or not tags.managed(card, back):
        return text
    source = card.note()["Content"]
    if not FORMULA.search(source) and "[...]" not in source:
        return text
    content, boundary, after = rest.partition('<div class="more">' if back else r"<!-- \(\) -->")
    if not boundary:
        return text
    content = mark_content(source, content, None if preview else card.ord + 1, not back)
    # Upgrade only the exact known asynchronous loader in the *display copy*.
    # Existing templates, custom scripts, collection and media stay untouched.
    start = after.find("(function () {\n  // The shared historical _card.js")
    if start >= 0:
        end = after.find("</script>", start)
        if sha256(after[start:end].encode()).hexdigest() == OLD_LOADER:
            after = after[:start] + LEGACY + after[end:]
    face = before + body + content + boundary + after
    if 'class="md-tex"' in content or 'class="cloze"' in content:
        face = f"<style>{STYLE}</style>" + face + f"<script>{SCRIPT}</script>"
    return face
