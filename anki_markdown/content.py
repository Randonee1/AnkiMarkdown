"""Validate questions on submit. In-progress edits stay in the editor."""

from __future__ import annotations

import copy
import re
import unicodedata
from functools import lru_cache

from bs4 import BeautifulSoup

from .clozes import without_clozes
from .engine import FIELDS, MODEL, _decode, _encode
from .i18n import tr


def required_message():
    return tr(
        "Enter a question in Content using text, a cloze, a formula or an image.",
        "Content 需要题面。请填写文字、有效挖空、公式或图片。",
    )


def retained_message():
    return tr(
        "Content is empty. The previous question is kept while other fields are saved.",
        "Content 为空，不会用空值覆盖原题。可继续输入，其他字段照常保存。",
    )


_HIDDEN = re.compile(
    r"(?:^|;)(?:display:none|visibility:(?:hidden|collapse)|opacity:0(?:\.0+)?|"
    r"font-size:0(?:px|em|rem|%)?|color:transparent)(?:!important)?(?:;|$)"
)
_EMPTY_MATH = re.compile(r"\\\(\s*\\\)|\\\[\s*\\\]")
_INVISIBLE = re.compile(
    r"[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]"
)


def applies(note):
    if tuple(note.keys()) != FIELDS:
        return False
    model = note.note_type()
    return model["name"] == MODEL and model["type"] == 1


def _text(value):
    return "".join(
        ch
        for ch in _INVISIBLE.sub("", value)
        if not ch.isspace() and unicodedata.category(ch) not in {"Cf", "Cc", "Cs"}
    )


@lru_cache(maxsize=64)
def has_question(value: str) -> bool:
    """Inspect the stored HTML, counting cloze bodies but never hints or hidden markers."""
    if not value:
        return False
    soup = BeautifulSoup(value, "html.parser")
    for tag in reversed(soup.find_all(True)):
        style = re.sub(r"\s+", "", tag.get("style", "")).lower()
        if (
            tag.name in {"script", "style", "template", "noscript", "head", "title"}
            or tag.has_attr("hidden")
            or "anki-basic" in tag.get("class", [])
            or _HIDDEN.search(style)
        ):
            tag.decompose()
    for media in soup.find_all(["img", "audio", "video", "source", "image"]):
        if any(_text(media.get(attr, "")) for attr in ("src", "href", "xlink:href", "srcset")):
            return True
    if soup.select_one("svg :is(path[d],circle[r],rect[width],polygon[points],use[href])"):
        return True
    text = without_clozes(soup.get_text())
    return bool(_EMPTY_MATH.sub("", _text(text)))


def can_add(problem, note):
    if problem is None and applies(note) and not has_question(note["Content"]):
        return required_message()
    return problem


def snapshot(note):
    """Anki's background operation must never read a subsequently cleared live draft."""
    result = copy.copy(note)
    result.fields = note.fields.copy()
    result.tags = note.tags.copy()
    return result


class SaveState:
    """Per note and per editor. Preserve only question-owned data on an invalid edit."""

    def __init__(self, note):
        # Reloading the same in-memory draft (e.g. the HTML dialog) must not
        # establish its empty field as the new baseline for subsequent saves.
        if note.id and not has_question(note["Content"]):
            persisted = note.col.get_note(note.id)
            if persisted.mid == note.mid:
                note = persisted
        self.last = snapshot(note)

    def prepare(self, draft):
        current = snapshot(draft)
        retained = not has_question(current["Content"])
        if retained:
            original = self.last
            current["Content"] = original["Content"]
            current["Title"] = original["Title"]
            # The Markdown metadata also contains the other fields' newest sources.
            saved, old = _decode(current["Markdown"]), _decode(original["Markdown"])
            if "Content" in old:
                saved["Content"] = old["Content"]
            else:
                saved.pop("Content", None)
            current["Markdown"] = original["Markdown"] if saved == old else _encode(saved)
        changed = current.fields != self.last.fields or current.tags != self.last.tags
        if changed:
            self.last = snapshot(current)
        return current if changed else None, retained
