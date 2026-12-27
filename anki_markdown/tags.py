"""Tag controls for managed card faces. Commands carry indices, never search terms."""

import html
import re
from pathlib import Path

from anki.collection import SearchNode

from .engine import ADDON_MODEL, FIELDS, MODEL
from .i18n import chinese
from .templates import RAW, SLOT

HERE = Path(__file__).parent
STYLE = (HERE / "tags.css").read_text()
SCRIPT = (HERE / "tags.js").read_text()
PREFIX = "md-tags:"
ACTION = re.compile(
    r"(all|deck|copy|focus):([0-9]{1,19}):([0-9]{1,6}):([qa]):([0-9]{1,8}):([0-9]{1,8})"
)
OLD = '<div class="tags">'
BODY = '<div class="text">'
FRONT = '<div class="sheet md-sheet">'
BACK = '<div class="sheet md-sheet" data-side="back">'


def managed(card, back):
    model = card.note_type()
    if (
        model["name"] not in (MODEL, ADDON_MODEL)
        or model["type"] != 1
        or tuple(f["name"] for f in model["flds"]) != FIELDS
        or len(model["tmpls"]) != 1
    ):
        return False
    face = model["tmpls"][0]["afmt" if back else "qfmt"]
    return any(
        face.startswith((BACK if back else FRONT) + "{{#Tags}}" + slot + "{{/Tags}}" + BODY)
        for slot in (SLOT, OLD + "{{Tags}}</div>", OLD + "{{clickable::Tags}}</div>")
    )


def prepare(text, card, *, enabled, interval, preview=False):
    """Replace just the generated header, including the old add-on's rendered filter."""
    if not card.note().tags:
        return text
    back = BACK in text.partition(BODY)[0]
    start = BACK if back else FRONT
    if not (preview or managed(card, back)) or start not in text:
        return text
    before, _, rest = text.partition(start)
    if rest.startswith(SLOT + BODY):
        rest = rest[len(SLOT) :]
        # The native Tags substitution is the last line, outside the sheet.
        # Other add-ons may have appended their own scripts on later lines.
        head, marker, tail = rest.rpartition(RAW)
        if marker:
            rest = head + tail.partition("\n")[2]
    elif rest.startswith(OLD):
        plain = OLD + " ".join(card.note().tags) + "</div>"
        if rest.startswith(plain + BODY):
            rest = rest[len(plain) :]
        else:
            # The old clickable filter may already have produced a row of kbd elements.
            _, boundary, body = rest.partition("</div>" + BODY)
            if not boundary:
                return text
            rest = BODY + body
    else:
        return text

    safe = (html.escape(tag) for tag in card.note().tags)
    labels = " ".join(f'<kbd data-tag="{tag}">{tag}</kbd>' for tag in safe)
    side = "a" if back else "q"
    key = f"{card.id}:{card.ord}:{side}"
    delay = interval if enabled else 0
    # A placeholder anchor keeps the historical media script from rebuilding this row.
    language = "zh" if chinese() else "en"
    row = (
        f'<div class="tags" data-md-tags="{key}" data-delay="{delay}" data-lang="{language}">'
        f"<a>{labels}</a></div>"
    )
    return before + start + row + rest + f"<style>{STYLE}</style><script>{SCRIPT}</script>"


def resolve(card, back, command, *, preview=False):
    """Reject stale faces, foreign cards and invalid indices, including during preview debounce."""
    match = ACTION.fullmatch(command)
    if not match or not card:
        return None
    action, cid, ordinal, side, index, level = match.groups()
    source = (int(cid), int(ordinal), side == "a")
    if source != (card.id, card.ord, back) or not (preview or managed(card, back)):
        return None
    tags = card.note().tags
    if int(index) >= len(tags):
        return None
    path = tags[int(index)]
    parts = path.split("::")
    if int(level) >= len(parts) or not all(parts):
        return None
    return action, path if action == "copy" else "::".join(parts[: int(level) + 1])


def search(card, path, local):
    col = card.col
    # Anki reserves tag:none for untagged notes. This constant pattern has no user input.
    tag = '"tag:re:^none($|::)"' if path.lower() == "none" else SearchNode(tag=path)
    if not local:
        return col.build_search_string(tag)
    if not card.id:
        # A split preview uses an ephemeral card with a dummy default deck.
        note = card.note()
        if not note.id:
            return None
        card = next((c for c in note.cards() if c.ord == card.ord), None)
        if not card:
            return None
    else:
        card = col.get_card(card.id)
    did = card.current_deck_id()  # original deck when temporarily in a filtered deck
    name = col.decks.name(did)
    if name.lower() in ("current", "filtered"):
        # These names are special deck operators. Use only numeric IDs from Anki.
        ids = [did, *(child for _, child in col.decks.children(did))]
        decks = col.group_searches(*(f"did:{int(i)}" for i in ids), joiner="OR")
    else:
        decks = SearchNode(deck=name)
    return col.build_search_string(tag, decks)
