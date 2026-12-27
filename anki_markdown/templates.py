"""Portable note type. The development collection keeps its own styles and media."""

from hashlib import sha256
from pathlib import Path

from .engine import ADDON_MODEL, FIELDS

HERE = Path(__file__).parent
SLOT = '<div class="tags" data-md-static><a></a></div>'
# Anki substitutes Tags without HTML escaping. HTML's plaintext tokenizer cannot
# be exited even by a literal closing tag. Keep this at EOF on both faces.
RAW = '<plaintext class="md-tags-raw">'
TAIL = "{{#Tags}}" + RAW + "{{Tags}}\n{{/Tags}}"
CSS_MARKER = "\n/* Anki Markdown */\n"
CARD_END = "/* End Anki Markdown */"
CODE_END = "/* End Anki Markdown code */"
CARD_CSS = (HERE / "card.css").read_text().rstrip()
CODE_CSS = (HERE / "code.css").read_text().rstrip() + "\n" + CODE_END
CODE_MARKER = "\n/* Anki Markdown code"


def new_model(col):
    """Construct a new, standalone cloze-based type without changing any notes."""
    models = col.models
    model = models.new(ADDON_MODEL)
    model["type"] = 1
    for name in FIELDS:
        field = models.new_field(name)
        if name in ("Title", "Markdown"):
            field["collapsed"] = True
        if name == "Markdown":
            field.update(excludeFromSearch=True, plainText=True)
        models.add_field(model, field)
    models.set_sort_index(model, FIELDS.index("Title"))
    models.add_template(model, models.new_template(ADDON_MODEL))
    model["css"] = (HERE / "base.css").read_text()
    set_faces(model)
    return model


def set_faces(model, *, legacy=False):
    """Install both faces without overwriting the original card styling."""
    content = "{{#Tags}}" + SLOT + '{{/Tags}}<div class="text">{{cloze:Content}}</div>'
    extra = "".join(
        "{{#" + key + "}}" + f'<div class="row {kind}"><div class="label">{label}</div>'
        '<div class="val">{{' + key + "}}</div></div>{{/" + key + "}}"
        for key, kind, label in [
            ("Extra", "extra", "补充"),
            ("Memory Aid", "aid", "记忆"),
            ("Reference", "ref", "相关"),
        ]
    )
    script_body = (HERE / "links.js").read_text() + (HERE / "card.js").read_text()
    if legacy:
        script_body += (HERE / "legacy.js").read_text()
    script = "<!-- \\(\\) --><script>\n" + script_body + "</script>"
    template = model["tmpls"][0]
    template["name"] = model["name"]
    template["qfmt"] = '<div class="sheet md-sheet">' + content + "</div>" + script + TAIL
    template["afmt"] = (
        '<div class="sheet md-sheet" data-side="back">'
        + content
        + '<div class="more">'
        + extra
        + "</div></div>"
        + script
        + TAIL
    )
    set_styles(model)


# The two previously shipped blocks had no end markers. Match only the
# exact known block, never a user-authored suffix or an ambiguous edit.
LEGACY = {
    CSS_MARKER: (1274, "9fb6c5eece026f5dbc686a15878e41b6287dc87f170d9249c76edf6e91c4c5a5"),
    CODE_MARKER: (1102, "ea6602f761df4d3cd401b4d2e53f7799590ba3459502f87a4eef1461c4294538"),
}


def refresh(css, start, end, replacement):
    if start not in css:
        return css + replacement
    if css.count(start) != 1 or css.count(end) > 1:
        raise ValueError("样式边界重复，请先核对自定义 CSS")
    pos = css.index(start)
    stop = css.find(end, pos)
    if stop >= 0:
        stop += len(end)
    else:
        offset = pos + (len(start) if start == CSS_MARKER else 0)
        size, expected = LEGACY[start]
        stop = offset + size
        previous = (
            (CSS_MARKER + CARD_CSS) if start == CSS_MARKER else CODE_CSS.split(CODE_END)[0].rstrip()
        )
        if css.startswith(previous, pos):
            stop = pos + len(previous)
        elif sha256(css[offset:stop].encode()).hexdigest() != expected:
            raise ValueError("未知旧版样式，无法确认结束位置，已保留原 CSS")
    return css[:pos] + replacement + css[stop:]


def set_styles(model):
    """Refresh only the managed styles, leaving both card faces intact."""
    card = CSS_MARKER + CARD_CSS + "\n" + CARD_END
    css = refresh(model["css"], CSS_MARKER, CARD_END, card)
    model["css"] = refresh(css, CODE_MARKER, CODE_END, CODE_CSS)


def set_code(model):
    """Style code blocks only. Also used by note types that keep their own template."""
    model["css"] = refresh(model["css"], CODE_MARKER, CODE_END, CODE_CSS)
