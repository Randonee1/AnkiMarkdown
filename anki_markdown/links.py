"""Local destinations and range-based upgrades of legacy HTML."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

from .clozes import code_ranges, splice

MAX_ID = 2**63 - 1
URI = re.compile(r"anki://(note|card)/([1-9][0-9]{0,18})")
OLD = re.compile(r"([cn])idd([1-9][0-9]{0,18})")
# Only recognise exact Link Cards commands. Never evaluate user-supplied JS.
COMMAND = re.compile(
    r"""(?:javascript:)?pycmd\((['"\x60])(?:1423933177_)?([cn]idd)_?([0-9]{13})\1\);?"""
)
BARE = r"[cn]idd[1-9][0-9]{12}"
INLINE = re.compile(
    r"(?<![!\\])\[([^\[\]\n]*)\]\(\s*(" + BARE + r")\s*\)"
    r"|(?<![a-zA-Z0-9_\\./@#=(])(" + BARE + r")(?![a-zA-Z0-9_./])"
)
PROTECTED = re.compile(
    r"(?:\w+://|mailto:|www\.|//)[^\s<>]+|\[sound:[^\]]*\]|"
    r"\\\(.*?\\\)|\\\[.*?\\\]|\$[^$\n]+\$|\x60+[^\x60\n]*\x60+"
)
BLOCK = re.compile(r"</?(?:br|li|p|div|ul|ol|td|th|blockquote)\b[^>]*>|\n", re.IGNORECASE)
SKIP = {"code", "pre", "style", "script", "textarea", "math", "svg", "audio", "video", "kbd"}
SEPARATOR = r"(?:\s|&nbsp;|&#160;|&#xa0;)"
LEFT = re.compile(rf"(.+?)(?:{SEPARATOR}*[:：]{SEPARATOR}*|{SEPARATOR}+)$", re.IGNORECASE)
RIGHT = re.compile(rf"^{SEPARATOR}*[:：]{SEPARATOR}*(.+)", re.IGNORECASE)


def destination(value: str) -> str | None:
    """Accept positive signed 64-bit identifiers in ASCII only."""
    if m := OLD.fullmatch(value):
        value = "anki://" + ("note/" if m[1] == "n" else "card/") + m[2]
    if (m := URI.fullmatch(value)) and int(m[2]) <= MAX_ID:
        return value
    return None


def anchor_target(attrs) -> str | None:
    href = attrs.get("href") or ""
    for raw in (href, "" if href not in ("", "#") else attrs.get("onclick") or ""):
        if m := COMMAND.fullmatch(raw):
            return destination(m[2] + m[3])
    if href not in ("", "#"):
        return destination(href.removeprefix("#"))
    return destination(attrs.get("data-anki-ref") or "")


def fallback(uri):
    return ("笔记 " if uri.startswith("anki://note/") else "卡片 ") + uri.rsplit("/", 1)[1]


def opening(uri):
    # A fragment remains inert even on a client with no JS bridge.
    return f'<a class="go" data-anki-ref="{uri}" href="#{uri}">'


def anchor(uri, label):
    return opening(uri) + (label if label.strip() else fallback(uri)) + "</a>"


def render_link(renderer, tokens, index, options, env):
    href = tokens[index].attrGet("href") or ""
    uri = destination(href.removeprefix("#"))
    if uri:
        empty = tokens[index + 1].type == "link_close"
        return opening(uri) + (fallback(uri) if empty else "")
    if href.lower().lstrip("#").startswith("anki:"):
        return '<a data-anki-ref="invalid" href="#anki-invalid">'
    return renderer.renderToken(tokens, index, options, env)


def escape_label(text):
    # Protect brackets, literal formatting, cloze syntax and TeX delimiters.
    text = re.sub(r"([\\\[\]*_~\x60])", r"\\\1", text)
    return re.sub(r"[<>{}$|]|&(?=[\w#]+;)", lambda m: f"&#{ord(m[0])};", text)


def source_link(label, uri):
    return f"[{escape_label(label or fallback(uri))}]({uri})"


def upgrade_source(source, valid=lambda _: True):
    """Keep user syntax in cached Markdown, including code and literal examples."""
    if "cidd" not in source and "nidd" not in source:
        return source
    codes = list(code_ranges(source))
    edits = []
    for m in re.finditer(r"(?<![!\\])\[(?:\\.|[^\]\\\n])*\]\(\s*([cn]idd[0-9]+)\s*\)", source):
        uri = destination(m[1])
        if uri and valid(uri) and not any(code.start <= m.start() < code.stop for code in codes):
            edits.append((m.start(1), m.end(1), uri))
    return splice(source, edits)


def _label_range(value, start, stop):
    """Recognise both historical single-line conventions without consuming adjacent HTML."""
    left, right = 0, len(value)
    item = False
    for boundary in BLOCK.finditer(value):
        if boundary.end() <= start:
            left = boundary.end()
            item = boundary[0].lower().startswith("<li")
        elif boundary.start() >= stop:
            right = boundary.start()
            break
    before, after = value[left:start], value[stop:right]
    if not after.strip() and (m := LEFT.fullmatch(before)):
        label = m[1]
        if not item and not re.search(r"[：:]", before[m.end(1) :]):
            return start, stop, ""
        right = stop
    elif not before.strip() and (m := RIGHT.fullmatch(after)):
        label = m[1]
        left = start
    else:
        return start, stop, ""
    # Never envelop another reference, media, cloze or half of a formatting tag.
    if (
        re.search(
            r"<(?!/?(?:code|b|strong|i|em|u|sub|sup)\s*>)|[cn]idd[0-9]|\{\{|\}\}|\[sound:|://",
            label,
            re.IGNORECASE,
        )
        or not html.unescape(re.sub("<[^>]*>", "", label)).strip()
    ):
        return start, stop, ""
    stack = []
    for close, tag in re.findall(r"<(/?)([a-z]+)\s*>", label, re.IGNORECASE):
        if close:
            if not stack or stack.pop() != tag:
                return start, stop, ""
        else:
            stack.append(tag)
    return (start, stop, "") if stack else (left, right, label)


class _Scanner(HTMLParser):
    """Use raw offsets so unrelated markup is never serialised again."""

    def __init__(self, value, accept, raw, resolve):
        self.resolve = resolve
        self.raw = raw
        super().__init__(convert_charrefs=False)
        self.value, self.accept = value, accept
        self.lines = [0, *(m.end() for m in re.finditer("\n", value))]
        self.skipped = []
        self.link = None
        self.edits = []

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skipped.append(tag)
        if tag == "a" and not self.skipped:
            start = self.position()
            attrs = dict(attrs)
            uri = anchor_target(attrs)
            raw = (attrs.get("href") or "").removeprefix("#") or attrs.get("data-anki-ref")
            self.link = start, start + len(self.get_starttag_text()), uri, raw

    def handle_endtag(self, tag):
        if self.skipped:
            if tag == self.skipped[-1]:
                self.skipped.pop()
            return
        if tag == "a" and self.link:
            start, body, uri, raw = self.link
            self.link = None
            if not uri:
                return
            start_tag = self.value[start:body]
            if self.resolve:
                # Keep quotes, spacing, additional attributes and the entire caption
                # for existing HTML links. Link Cards commands need a fresh anchor.
                if raw == uri:
                    if uri.startswith("anki://card/") and (target := self.resolve(uri)):
                        updated = _retarget(start_tag, uri, target)
                        self.edits.append((start, body, updated))
                    return
                target = self.resolve(uri)
                if not target:
                    return
            else:
                target = uri
            label = self.value[body : self.position()]
            stop = self.value.index(">", self.position()) + 1
            if destination(label.strip()) == uri and OLD.fullmatch(label.strip()):
                label = ""
            replacement = anchor(target, label or fallback(uri))
            if self.value[start:stop] != replacement and self.accept(uri):
                self.edits.append((start, stop, replacement))

    def handle_data(self, data):
        if self.skipped or self.link or not ("cidd" in data or "nidd" in data):
            return
        blocked = list(PROTECTED.finditer(data))
        for m in INLINE.finditer(data):
            if (m[2] and not self.raw) or any(p.start() <= m.start() < p.end() for p in blocked):
                continue
            uri = destination(m[2] or m[3])
            if not self.accept(uri):
                continue
            target = self.resolve(uri) if self.resolve else uri
            if not target:
                continue
            start, stop = self.position() + m.start(), self.position() + m.end()
            label = m[1]
            if label is None:
                start, stop, label = _label_range(self.value, start, stop)
            self.edits.append((start, stop, anchor(target, label or fallback(uri))))


_ATTR = re.compile(r"""([^\s=<>]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""")


def _retarget(tag, uri, target):
    edits = []
    for m in _ATTR.finditer(tag):
        if m[1].lower() in ("href", "data-anki-ref"):
            index = m.lastindex
            if m[1].lower() == "href" and m[index] in ("", "#"):
                continue
            if m[index].removeprefix("#") != uri:
                raise ValueError("链接的 href 与 data-anki-ref 不一致")
            edits.append((m.end(index) - len(uri), m.end(index), target))
    if not edits:
        raise ValueError("无法核对内部链接地址")
    return splice(tag, edits)


def rewrite_html(value, accept=lambda _: True, *, raw=True, resolve=None):
    if not any(marker in value for marker in ("cidd", "nidd", "anki:")):
        return value
    parser = _Scanner(value, accept, raw, resolve)
    parser.feed(value)
    parser.close()
    return splice(value, parser.edits)
