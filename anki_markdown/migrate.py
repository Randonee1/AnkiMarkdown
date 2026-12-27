"""One-time note type conversions. Operates on a staged development Collection."""

from __future__ import annotations

from .clozes import CLOZE
from .engine import BASIC, FIELDS, MODEL, combine
from .templates import set_code, set_faces

OLD = ["Title", "Text", "Extra", "Memory Aid", "Reference"]
FUNCTION_FIELDS = (
    "Text",
    "Function",
    "Description",
    "Parameters",
    "Note",
    "Extra",
    "Memory Aid",
    "Reference",
)


def templates(col, model):
    original = model["css"], model["tmpls"][0].copy()
    set_faces(model, legacy=True)
    changed = original != (model["css"], model["tmpls"][0])
    if changed:
        col.models.update_dict(model)
    # A workspace may still be waiting for the separate Function conversion.
    for other in col.models.all():
        if other["name"] == "Function" and ".sheet" in other["css"]:
            css = other["css"]
            set_code(other)
            if css != other["css"]:
                col.models.update_dict(other)
                changed = True
    return changed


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


def check_cards(note):
    cards = note.cards()
    if not cards or sorted(c.ord + 1 for c in cards) != sorted(note.cloze_numbers_in_fields()):
        raise ValueError(f"{note.id} 卡片和挖空编号不符")
    for card in cards:
        if any('class="sheet md-sheet"' not in side for side in (card.question(), card.answer())):
            raise ValueError(f"{card.id} 模板显示失败")
    return len(cards)


def retire_model(col, source, target):
    if col.models.nids(source["id"]):
        raise ValueError(f"有未迁移的 {source['name']} 笔记")
    for deck in col.decks.all():
        if deck.get("mid") == source["id"]:
            deck["mid"] = target["id"]
            col.decks.update_dict(deck)
    if col.get_config("curModel") == source["id"]:
        col.set_config("curModel", target["id"])
    col.models.remove(source["id"])


def function_content(fields):
    """Keep the existing question's clozes and append the original, visible HTML."""
    details = fields["Function"]
    for key, label in (("Description", "说明"), ("Parameters", "参数"), ("Note", "注意")):
        if fields[key].strip():
            details += f"<h3>{label}</h3><div>{fields[key]}</div>"
    if CLOZE.search(details):
        raise ValueError("函数详情含有挖空标记，移到正面会改变原题")
    return f"<div>{fields['Text']}</div>" + details


def convert_functions(col) -> list[int]:
    """Move Function notes in place. Return their IDs for an exact browser search."""
    models = col.models
    target = models.by_name(MODEL)
    if not target or target["type"] != 1 or tuple(models.field_names(target)) != FIELDS:
        raise ValueError("需要先准备好 Anki 开发笔记类型")
    source = models.by_name("Function")
    if not source:
        return []
    if source["type"] != 1 or tuple(models.field_names(source)) != FUNCTION_FIELDS:
        raise ValueError("Function 笔记类型或字段不匹配")

    ids = sorted(models.nids(source["id"]))
    if not ids:
        return []
    before = state(col)
    expected = {}
    for nid in ids:
        fields = dict(col.get_note(nid).items())
        try:
            content = function_content(fields)
        except ValueError as err:
            raise ValueError(f"{nid} {err}") from err
        expected[nid] = [
            content,
            fields["Extra"],
            fields["Memory Aid"],
            fields["Reference"],
            "",
            "",
        ]

    req = models.change_notetype_info(
        old_notetype_id=source["id"], new_notetype_id=target["id"]
    ).input
    # Anki's default mapping would put the prototype and description in Title/Markdown.
    req.new_fields[:] = [0, 5, 6, 7, -1, -1]
    req.note_ids.extend(ids)
    models.change_notetype_of_notes(req)
    updates = []
    for nid in ids:
        note = col.get_note(nid)
        note["Content"] = expected[nid][0]
        updates.append(note)
    col.update_notes(updates)
    for nid in ids:
        note = col.get_note(nid)
        if note.mid != target["id"] or note.fields != expected[nid]:
            raise ValueError(f"{nid} 字段未完整保留")
        check_cards(note)

    retire_model(col, source, target)
    if state(col) != before or col.get_empty_cards().notes:
        raise ValueError("卡片、笔记标识、复习记录或牌组改变，或出现空卡")
    return ids


def convert(col) -> dict:
    models = col.models
    before = state(col)
    if model := models.by_name(MODEL):
        if tuple(models.field_names(model)) != FIELDS or model["type"] != 1:
            raise ValueError("已有同名但结构不同的 Anki 笔记类型")
        changed = templates(col, model)
    else:
        changed = True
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
        retire_model(col, basic, model)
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
        basic_count += note["Content"].endswith(BASIC)
        total += check_cards(note)
    return {
        "changed": changed,
        "notes": len(ids),
        "ordinary": basic_count,
        "cloze": len(ids) - basic_count,
        "rendered": total,
        "all_cards": len(before["cards"]),
        "reviews": len(before["reviews"]),
    }
