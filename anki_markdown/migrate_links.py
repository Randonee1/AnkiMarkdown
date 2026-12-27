"""Targeted offline migration for the six-field development model."""

import json
import re
import sqlite3
from collections import Counter
from contextlib import closing

from bs4 import BeautifulSoup

from .clozes import splice
from .engine import FIELDS, MODEL, VISIBLE, _decode, _digest, _encode, as_markdown, render
from .links import SKIP, URI, anchor_target, destination, rewrite_html
from .migrate import state


def _references(markup):
    soup = BeautifulSoup(markup, "html.parser")
    return [
        (uri, a.get_text())
        for a in soup.find_all("a")
        if not a.find_parent(list(SKIP)) and (uri := anchor_target(a))
    ]


def _retarget_source(source, resolve):
    """Ask the actual Markdown parser which candidate spans became link targets.

    Probe IDs are unique to each occurrence and never looked up or persisted.
    This covers math/brackets in captions, references and literal examples alike.
    """
    candidates = []
    probes = {}
    number = 2**63 - 1
    for match in re.finditer(r"anki://card/[0-9]+|[cn]idd[0-9]+", source):
        uri = destination(match[0])
        if not uri or not (target := resolve(uri)):
            continue
        while str(number) in source:
            number -= 1
        marker = f"anki://card/{number}"
        number -= 1
        candidates.append((*match.span(), marker))
        probes[marker] = (*match.span(), target)
    if not candidates:
        return source
    probe = render(splice(source, candidates))
    active = {uri for uri, _ in _references(probe)}
    return splice(source, [probes[uri] for uri in active if uri in probes])


def _model(col):
    model = col.models.by_name(MODEL)
    if not model or model["type"] != 1 or tuple(col.models.field_names(model)) != FIELDS:
        raise ValueError("请先完成 Anki 六字段类型的合并")
    return model


def _write(col, updates):
    if not updates:
        return
    before = state(col)
    cards = col.db.all("select * from cards order by id")
    expected = {note.id: note.fields.copy() for note in updates}
    col.update_notes(updates)
    if before != state(col) or cards != col.db.all("select * from cards order by id"):
        raise ValueError("卡片、笔记标识、调度、牌组或复习记录改变")
    for nid, fields in expected.items():
        if col.get_note(nid).fields != fields:
            raise ValueError("写入后的字段与预检不符")


def migrate_links(col, manifest):
    """One explicit historical import. Never invoked on install, paste or ordinary editing."""
    model = _model(col)
    notes = set(col.db.list("select id from notes"))
    cards = dict(col.db.all("select c.id,n.id from cards c join notes n on n.id=c.nid"))
    siblings = Counter(cards.values())

    def resolve(uri):
        kind, number = URI.fullmatch(uri).groups()
        nid = cards.get(int(number)) if kind == "card" else int(number)
        return f"anki://note/{nid}" if nid in notes else None

    def refs_for(markup):
        return [(uri, label) for uri, label in _references(markup) if resolve(uri)]

    counts, targets, skipped, updates = Counter(), set(), Counter(), []
    card_ids = set()
    multi = 0
    for nid in col.models.nids(model["id"]):
        note = col.get_note(nid)
        saved = _decode(note["Markdown"])
        changes = {}
        for key in (*VISIBLE, "Title"):
            value = note[key]
            found = []

            def record(uri, found=found):
                target = resolve(uri)
                if target:
                    found.append((uri, target))
                else:
                    skipped["missing"] += 1
                return target

            result = rewrite_html(value, resolve=record)
            skipped["remaining_tokens"] += len(re.findall(r"[cn]idd[0-9]+", result))
            entry = saved.get(key)
            has_source = isinstance(entry, list) and len(entry) == 2 and isinstance(entry[1], str)
            cached = has_source and entry[0] == _digest(value)
            source = _retarget_source(entry[1], resolve) if has_source else None
            if has_source and not cached and not found and entry[1] != source:
                # Do not revalidate stale Markdown or overwrite the authoritative HTML.
                changes[f"Markdown/{key}"] = [
                    (uri, resolve(uri))
                    for uri, _ in _references(render(entry[1]))
                    if uri.startswith("anki://card/") and resolve(uri)
                ]
                saved[key] = [entry[0], source]
                continue
            if not cached:
                source = None
            if not found and (not cached or entry[1] == source):
                continue
            if note["Markdown"] and not saved:
                raise ValueError("遇到未知源码缓存，未覆盖")
            if key in VISIBLE or cached:
                refs = refs_for(result)
                # Reconstruct HTML-only and pre-Markdown bare references as in the editor.
                # A cached modern destination must round-trip without reformatting.
                if source is None or refs_for(render(source)) != refs:
                    if cached and "anki://card/" in entry[1]:
                        raise ValueError(f"{key} 的源码与富文本不一致，未改写原有格式")
                    source = as_markdown(key, result, upgrade=False)
                if refs_for(render(source)) != refs:
                    raise ValueError(f"{key} 的 Markdown 链接或标签与富文本不一致")
                saved[key] = [_digest(result), source]
            note[key] = result
            changes[key] = found
            counts[key] += len(found)
            for uri, target in found:
                targets.add(target)
                if uri.startswith("anki://card/"):
                    cid = int(uri.rsplit("/", 1)[1])
                    card_ids.add(cid)
                    multi += siblings[cards[cid]] > 1
        if changes:
            note["Markdown"] = _encode(saved)
            manifest[str(nid)] = {"digest": _digest(note.joined_fields()), "links": changes}
            updates.append(note)
    _write(col, updates)
    return {
        "notes": len(updates),
        "references": sum(counts.values()),
        "fields": dict(counts),
        "cards": len(card_ids),
        "targets": len(targets),
        "multi_card_references": multi,
        "skipped": dict(+skipped),
        "changed": bool(updates),
    }


def restore_links(col, backup):
    """Only restore affected notes when their migrated fields have not changed."""
    model = _model(col)
    plan = json.loads((backup / "links.json").read_text())
    db = backup / "collection.anki2"
    if not db.is_file() or db.resolve() != db or _digest_bytes(db) != plan["sha256"]:
        raise ValueError("备份校验失败")
    updates = []
    with closing(sqlite3.connect(db.as_uri() + "?immutable=1", uri=True)) as original:
        for nid, signature in plan["after"].items():
            note = col.get_note(int(nid))
            guid, mid, fields = original.execute(
                "select guid,mid,flds from notes where id=?", (int(nid),)
            ).fetchone()
            if guid != note.guid or mid != note.mid or mid != model["id"]:
                raise ValueError("笔记身份或类型不符")
            if note.joined_fields() == fields:
                continue
            if _digest(note.joined_fields()) != signature:
                raise ValueError("迁移后笔记有新编辑，停止回退")
            note.fields = fields.split("\x1f")
            updates.append(note)
    _write(col, updates)
    return {"restored": len(updates), "changed": bool(updates)}


def _digest_bytes(path):
    import hashlib

    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save_manifest(backup, manifest):
    plan = {
        "sha256": _digest_bytes(backup / "collection.anki2"),
        "after": {nid: row["digest"] for nid, row in manifest.items()},
        "mapping": {nid: row["links"] for nid, row in manifest.items()},
    }
    (backup / "links.json").write_text(json.dumps(plan))
