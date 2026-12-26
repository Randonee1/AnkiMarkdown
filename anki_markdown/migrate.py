"""One-time conversion of the two custom models. Operates on a staged Collection."""

from __future__ import annotations

from pathlib import Path

from .engine import BASIC, FIELDS, MODEL, combine

HERE = Path(__file__).resolve().parent
OLD = ["Title", "Text", "Extra", "Memory Aid", "Reference"]
CSS_MARKER = "\n/* Anki Markdown */\n"


def templates(col, model):
    """Install both faces without overwriting the original card styling."""
    content = (
        '{{#Tags}}<div class="tags">{{clickable::Tags}}</div>{{/Tags}}'
        '<div class="text">{{cloze:Content}}</div>'
    )
    extra = "".join(
        "{{#" + key + "}}" + f'<div class="row {kind}"><div class="label">{label}</div>'
        '<div class="val">{{' + key + "}}</div></div>{{/" + key + "}}"
        for key, kind, label in [
            ("Extra", "extra", "补充"),
            ("Memory Aid", "aid", "记忆"),
            ("Reference", "ref", "相关"),
        ]
    )
    script = "<!-- \\(\\) --><script>\n" + (HERE / "card.js").read_text() + "</script>"
    template = model["tmpls"][0]
    template["name"] = MODEL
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
    col.models.update_dict(model)


def state(col):
    """Scheduling, user data and history must not change during conversion."""
    return {
        "cards": col.db.all(
            "select id,nid,did,ord,type,queue,due,ivl,factor,reps,lapses,"
            "left,odue,odid,flags,data from cards order by id"
        ),
        "notes": col.db.all("select id,guid,tags,flags,data from notes order by id"),
        "reviews": col.db.all("select * from revlog order by id"),
        "decks": col.db.all("select id,name from decks order by id"),
    }


def convert(col) -> dict:
    models = col.models
    before = state(col)
    if model := models.by_name(MODEL):
        if tuple(models.field_names(model)) != FIELDS or model["type"] != 1:
            raise ValueError("已有同名但结构不同的 Anki 笔记类型")
        templates(col, model)
    else:
        model = models.by_name("Anki-Cloze")
        basic = models.by_name("Anki-Basic")
        if not model or not basic or any(models.field_names(m) != OLD for m in (model, basic)):
            raise ValueError("原笔记类型或字段与开发副本不符")
        old = col.db.all(
            "select id,mid,flds from notes where mid in (?,?)", model["id"], basic["id"]
        )
        incoming = models.nids(basic["id"])
        req = models.change_notetype_info(
            old_notetype_id=basic["id"], new_notetype_id=model["id"]
        ).input
        if list(req.new_fields) != list(range(5)):
            raise ValueError("字段映射不一致")
        req.note_ids.extend(incoming)
        if incoming:
            models.change_notetype_of_notes(req)
        if models.nids(basic["id"]):
            raise ValueError("有未迁移的 Basic 笔记")
        model["name"] = MODEL
        models.rename_field(model, model["flds"][1], "Content")
        models.reposition_field(model, model["flds"][0], 4)
        # During reordering Anki remaps the previous index of Title automatically.
        models.set_sort_index(model, 0)
        source = models.new_field("Markdown")
        source.update(collapsed=True, excludeFromSearch=True, plainText=True)
        models.add_field(model, source)
        model["flds"][4]["collapsed"] = True
        models.update_dict(model)
        model = models.get(model["id"])
        if tuple(models.field_names(model)) != FIELDS or model["sortf"] != 4:
            raise ValueError("新字段次序或排序字段不正确")
        templates(col, model)
        updates = []
        for nid, mid, raw in old:
            note = col.get_note(nid)
            title, text, *back = raw.split("\x1f")
            if note.fields != [text, *back, title, ""]:
                raise ValueError(f"{nid} 字段未完整保留")
            # Previous empty c1 markers were already used for ordinary cards.
            body = text.replace("{{c1::}}", "")
            note["Content"] = combine(title, body, False)
            if not note.cloze_numbers_in_fields():
                note["Content"] += BASIC
            elif mid == basic["id"]:
                raise ValueError(f"{nid} 普通卡含有意外的挖空")
            updates.append(note)
        col.update_notes(updates)
        for deck in col.decks.all():
            if deck.get("mid") == basic["id"]:
                deck["mid"] = model["id"]
                col.decks.update_dict(deck)
        models.remove(basic["id"])
        col.set_config("curModel", model["id"])
        for note in updates:
            if col.get_note(note.id).fields != note.fields:
                raise ValueError(f"{note.id} 字段写入后不一致")

    for name, records in state(col).items():
        if before[name] != records:
            raise ValueError(f"迁移改变了 {name}，放弃写入")
    errors = col.get_empty_cards().notes
    if errors:
        raise ValueError(f"存在 {len(errors)} 条空卡笔记")
    ids = models.nids(model["id"])
    basic_count = 0
    total = 0
    for nid in ids:
        note = col.get_note(nid)
        cards = note.cards()
        basic_count += note["Content"].endswith(BASIC)
        if not cards or sorted(c.ord + 1 for c in cards) != sorted(note.cloze_numbers_in_fields()):
            raise ValueError(f"{nid} 卡片和挖空编号不符")
        for card in cards:
            if any(
                'class="sheet md-sheet"' not in side for side in (card.question(), card.answer())
            ):
                raise ValueError(f"{card.id} 模板显示失败")
            total += 1
    return {
        "notes": len(ids),
        "ordinary": basic_count,
        "cloze": len(ids) - basic_count,
        "rendered": total,
        "all_cards": len(before["cards"]),
        "reviews": len(before["reviews"]),
    }
