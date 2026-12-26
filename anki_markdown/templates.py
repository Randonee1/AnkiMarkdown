"""Portable note type. The development collection keeps its own styles and media."""

from pathlib import Path

from .engine import ADDON_MODEL, FIELDS

HERE = Path(__file__).parent
CSS_MARKER = "\n/* Anki Markdown */\n"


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
    content = (
        '{{#Tags}}<div class="tags">{{Tags}}</div>{{/Tags}}'
        '<div class="text">{{cloze:Content}}</div>'
    )
    if legacy:
        content = content.replace("{{Tags}}", "{{clickable::Tags}}")
    extra = "".join(
        "{{#" + key + "}}" + f'<div class="row {kind}"><div class="label">{label}</div>'
        '<div class="val">{{' + key + "}}</div></div>{{/" + key + "}}"
        for key, kind, label in [
            ("Extra", "extra", "补充"),
            ("Memory Aid", "aid", "记忆"),
            ("Reference", "ref", "相关"),
        ]
    )
    script_body = (HERE / "card.js").read_text()
    if legacy:
        script_body += (HERE / "legacy.js").read_text()
    script = "<!-- \\(\\) --><script>\n" + script_body + "</script>"
    template = model["tmpls"][0]
    template["name"] = model["name"]
    template["qfmt"] = '<div class="sheet md-sheet">' + content + "</div>" + script
    template["afmt"] = (
        '<div class="sheet md-sheet" data-side="back">'
        + content
        + '<div class="more">'
        + extra
        + "</div></div>"
        + script
    )
    model["css"] = model["css"].split(CSS_MARKER)[0] + CSS_MARKER + (HERE / "card.css").read_text()
