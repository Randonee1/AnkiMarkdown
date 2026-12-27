"""Cloze commands on Markdown source. Offsets are Unicode characters, not DOM offsets."""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from pathlib import PurePath

from bs4 import BeautifulSoup

from .i18n import tr

MATH = re.compile(
    r"\\\((.+?)\\\)|\\\[(.+?)\\\]|\$\$(.+?)\$\$|\$(?![\s$])([^\n$]*?\S)\$(?!\d)", re.DOTALL
)
CLOZE = re.compile(r"\{\{c(\d+(?:,\d+)*)::")
TOKEN = re.compile(CLOZE.pattern + r"|\\::|\\\}|::|\}\}")
FENCE = re.compile(r"(?m)^ {0,3}(`{3,}|~{3,})([^\n]*)$")
INLINE = re.compile(r"(?<!`)(`+)(?!`)([^\n]*?)(?<!`)\1(?!`)")
ESCAPE = re.compile(r"\\(::|\})")


@dataclass
class Code:
    start: int
    stop: int
    inner: int
    end: int
    block: bool
    closed: bool = True


def code_ranges(text):
    """Track the actual opening fence length, including longer outer fences."""
    pos = 0
    while match := FENCE.search(text, pos):
        if match[1][0] == "`" and "`" in match[2]:
            pos = match.end()
            continue
        yield from inline_ranges(text, pos, match.start())
        mark = match[1][0]
        closer = re.compile(rf"(?m)^ {{0,3}}{mark}{{{len(match[1])},}}[ \t]*$")
        end = closer.search(text, match.end())
        pos = end.end() if end else len(text)
        yield Code(
            match.start(), pos, match.end() + 1, end.start() - 1 if end else pos, True, bool(end)
        )
    yield from inline_ranges(text, pos, len(text))


def inline_ranges(text, start, stop):
    for m in INLINE.finditer(text, start, stop):
        yield Code(m.start(), m.end(), m.start(2), m.end(2), False)


@dataclass
class Cloze:
    start: int
    body: int
    ids: str
    code: Code | None
    hint: int | None = None
    stop: int = 0

    @property
    def end(self):
        return self.hint if self.hint is not None else self.stop - 2

    def label(self, text):
        return text[self.hint + 2 : self.stop - 2] if self.hint is not None else ""


def parse(text, codes):
    """A literal :: or }} in a wrapped code block cannot close the outer cloze."""
    spans, stack = [], []
    regions = iter(codes)
    region = next(regions, None)
    for token in TOKEN.finditer(text):
        start = token.start()
        while region and start >= region.stop:
            region = next(regions, None)
        code = region if region and region.inner <= start < region.end else None
        if token[1]:
            stack.append(Cloze(start, token.end(), token[1], code))
        elif stack and stack[-1].code is code:
            item = stack[-1]
            if token[0] == "}}":
                item.stop = token.end()
                spans.append(stack.pop())
            elif token[0] == "::" and item.hint is None:
                item.hint = start
    return sorted(spans, key=lambda node: node.start), stack


def targets(spans, start, stop):
    # For a caret, choose the innermost cloze. A range may cover several.
    contained = [s for s in spans if start <= s.start and s.stop <= stop]
    if contained:
        return contained
    inside = [s for s in spans if s.start <= start and stop <= s.stop]
    return inside[-1:]


def unwrapped(text, spans):
    """Remove only the chosen tags. Hints may themselves contain nested clozes."""
    edits = []
    for item in spans:
        edits.extend([(item.start, item.body, ""), (item.end, item.stop, "")])
        if item.code:
            edits.extend(
                (m.start(), m.end(), m[1]) for m in ESCAPE.finditer(text, item.body, item.end)
            )
    return splice(text, edits)


def splice(text, edits):
    parts = []
    pos = 0
    for start, end, value in sorted(edits):
        if start >= pos:
            parts.extend([text[pos:start], value])
        pos = max(pos, end)
    return "".join(parts) + text[pos:]


def without_clozes(text):
    return unwrapped(text, parse(text, code_ranges(text))[0])


def smart_wrap(text, start, stop, ordinal, codes):
    chosen = text[start:stop]
    left, right = "{{c" + str(ordinal) + "::", "}}"
    pad = ""
    for code in codes:
        if code.stop <= start or stop <= code.start:
            continue
        if not code.closed:
            return {"error": tr("Close the code fence first.", "请先补全代码围栏。")}
        if start <= code.inner and stop >= code.end and start != stop:
            # Selecting the whole body, with or without its fences, is equivalent.
            start, stop = min(start, code.start), max(stop, code.stop)
        elif code.inner <= start <= stop <= code.end:
            # Preserve native ::hint syntax. Encode literal separators in just
            # the selected code and separate a trailing brace from the closer.
            payload = chosen.replace("::", r"\::")
            payload = re.sub(r"\}(?=\}|$)", r"\\}", payload)
            break
        elif code.start < start < code.stop or code.start < stop < code.stop:
            return {
                "error": tr(
                    "Select text inside the code or the entire code block.",
                    "请在代码内部选择内容，或选中完整代码块。",
                )
            }
        if code.block:
            pad = "\n\n"
    else:
        payload = text[start:stop]
        # TeX already has its own grouping. Backticks would be visible glyphs.
        # A space between closing braces keeps Anki from consuming a TeX brace
        # as part of the cloze terminator, including inside nested commands.
        if not CLOZE.search(payload) and any(
            (m.start(m.lastindex) <= start <= stop <= m.end(m.lastindex))
            or (start, stop) == m.span()
            for m in MATH.finditer(text)
        ):
            payload = re.sub(r"\}(?=\}|$)", "} ", payload)
        elif (
            not pad
            and not CLOZE.search(payload)
            and ("::" in payload or "}}" in payload or payload.endswith("}"))
        ) and not any(start <= c.start and c.stop <= stop for c in codes):
            if "\n" in payload:
                mark = "`" * max(3, 1 + max(map(len, re.findall(r"`+", payload)), default=0))
                payload = f"{mark}\n{payload}\n{mark}"
                pad = "\n\n"
            else:
                mark = "`" * (1 + max(map(len, re.findall(r"`+", payload)), default=0))
                space = " " if payload.startswith("`") or payload.endswith("`") else ""
                payload = mark + space + payload + space + mark
    value = left + pad + payload + pad + right
    return {"start": start, "stop": stop, "text": value, "offset": len(pad + right)}


def command(text, start, stop, action, hint=None):
    if not 0 <= start <= stop <= len(text):
        return None
    codes = list(code_ranges(text))
    spans, pending = parse(text, codes)
    selected = targets(spans, start, stop)
    if action in ("new", "reuse"):
        if any(s.start < p < s.body or s.end < p < s.stop for s in spans for p in (start, stop)):
            return {
                "error": tr(
                    "Adjust the selection to include complete cloze markers.",
                    "选区包含部分挖空标记，请调整选区。",
                )
            }
        ids = [int(n) for s in spans + pending for n in s.ids.split(",") if len(n) < 6]
        number = max(ids, default=0) + (action == "new")
        return smart_wrap(text, start, stop, max(1, number), codes)
    if action == "all":
        selected = spans
    if not selected:
        return {
            "error": tr(
                "Place the cursor inside a cloze or select a whole cloze.",
                "请将光标放到挖空内，或选中完整的挖空。",
            )
        }
    first = selected[0]
    if action == "hint":
        if len(selected) > 1:
            return {"error": tr("Edit one cloze hint at a time.", "每次只能编辑一个挖空的提示。")}
        if hint is None:
            return {"hint": first.label(text)}
        if any(token in hint for token in ("{{", "}}", "::", "\n", "\r")):
            return {
                "error": tr(
                    "Hints cannot contain cloze separators or line breaks.",
                    "提示中不能包含挖空分隔符或换行。",
                )
            }
        return {"start": first.end, "stop": first.stop - 2, "text": "::" + hint if hint else ""}
    if action == "group":
        if len(selected) < 2 or any(a.stop > b.start for a, b in itertools.pairwise(selected)):
            return {
                "error": tr(
                    "Select at least two complete, non-nested clozes.",
                    "请选择至少两个互不嵌套的完整挖空。",
                )
            }
        value = splice(text, [(s.start + 3, s.body - 2, first.ids) for s in selected[1:]])
    elif action in ("local", "all"):
        value = unwrapped(text, selected)
    else:
        return None
    # Limit the actual edit and the undo record to the affected range.
    end = max(s.stop for s in selected)
    return {
        "start": first.start,
        "stop": end,
        "text": value[first.start : len(value) - len(text) + end],
    }


def checks(text, markup, content, previous, current, media):
    if not text.strip():
        return []
    issues = []
    codes = list(code_ranges(text))
    if any(not code.closed for code in codes):
        issues.append(tr("Unclosed code fence", "代码围栏未闭合"))
    if content:
        spans, pending = parse(text, codes)
        if pending:
            issues.append(tr("Unclosed cloze marker", "挖空标记未闭合"))
        if any(s.body == s.end for s in spans):
            issues.append(tr("Empty cloze answer", "存在空白挖空"))
        if any(
            s.hint is not None
            and (
                text[s.body : s.hint].endswith("std")
                or re.match(r"(?:\w+::)*\w+(?:<|\(|\[|::)", s.label(text))
            )
            for s in spans
        ):
            issues.append(
                tr(
                    "Anki may read :: in code as a hint. Use inline code or the cloze shortcut.",
                    "代码中的 :: 可能被当成提示，请用行内代码或智能挖空",
                )
            )
        expected = {int(n) for item in spans for n in item.ids.split(",") if len(n) < 6}
        if expected - current or any(len(n) > 5 for s in spans for n in s.ids.split(",")):
            issues.append(
                tr(
                    "Anki did not recognize a cloze number. Check the numbers and code fences.",
                    "有挖空编号未被 Anki 识别，请检查编号和代码围栏",
                )
            )
        removed = previous - (current or {1})
        if removed:
            labels = "、".join(f"c{i}" for i in sorted(removed))
            issues.append(
                tr(
                    f"{labels} may leave empty cards. Check Tools → Empty Cards.",
                    f"{labels} 可能留下空卡，请在「工具 → 空卡片」中检查",
                )
            )
    if "<img" in markup.lower():
        for img in BeautifulSoup(markup, "html.parser").find_all("img", src=True):
            name = img["src"]
            if (
                name
                and PurePath(name).name == name
                and not re.search(r"[:/\\\x00]", name)
                and not media.have(name)
            ):
                issues.append(tr("Local image not found: ", "找不到本地图片 ") + name[:100])
                break
    return issues
