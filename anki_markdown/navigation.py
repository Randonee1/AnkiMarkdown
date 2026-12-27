"""Anki browser integration shared by native, split, preview and review."""

import re
from pathlib import Path

import aqt
from anki.errors import NotFoundError
from aqt import gui_hooks
from aqt.qt import QAction, QApplication, QEvent, QInputDialog, QObject, Qt
from aqt.utils import tooltip
from bs4 import BeautifulSoup

from . import math_cloze, note_preview, tags
from .engine import BASIC, TITLE
from .i18n import chinese, tr
from .links import URI, destination, rewrite_html, source_link

SCRIPT = Path(__file__).with_name("links.js").read_text()


def copy_text(note, card=None):
    """Never extract a question, cloze body, hint or answer as the default caption."""
    uri = f"anki://card/{card.id}" if card else f"anki://note/{note.id}"
    fields = dict(note.items())
    title = fields.get("Title", "")
    heading = TITLE.match(fields.get("Content", ""))
    if heading and "{{" in heading[1]:
        title = ""
    if not title or re.search(
        r"\{\{|\}\}|\[sound:|[cn]idd\d|<[^>]*\bhidden\b", title, re.IGNORECASE
    ):
        title = ""
    label = " ".join(BeautifulSoup(title, "html.parser").get_text().split())
    if not label:
        label = (
            tr(f"Card {card.id}", f"卡片 {card.id}")
            if card
            else tr(f"Note {note.id}", f"笔记 {note.id}")
        )
    if card and note.note_type()["type"] == 1 and not note.fields[0].endswith(BASIC):
        label += f" · c{card.ord + 1}"
    return source_link(label, uri)


def selected_row(browser):
    """Identify the selected row, never Anki's implicit first card in notes mode."""
    current = browser.table.get_single_selected_card()
    if current:
        return current.nid, None if browser.table.is_notes_mode() else current.id


def card_label(note, card, current_id=None):
    name = tr("Current Card", "当前卡片") if card.id == current_id else tr("Card", "卡片")
    if note.note_type()["type"] == 1 and not note.fields[0].endswith(BASIC):
        name += f" · c{card.ord + 1}"
    return f"{name} · {card.id}"


def choose_card(browser, note):
    cards = sorted(note.cards(), key=lambda card: card.ord)
    if len(cards) == 1:
        return cards[0].id
    if not cards:
        return None
    choices = {card_label(note, card): card.id for card in cards}
    dialog = QInputDialog(browser)
    dialog.setWindowTitle(tr("Copy Card Link", "复制卡片链接"))
    dialog.setLabelText(tr("Choose a card from this note.", "这条笔记有多张卡片，请选择一张"))
    # List mode leaves Copy disabled until the user selects a card.
    dialog.setOption(QInputDialog.InputDialogOption.UseListViewForComboBoxItems)
    dialog.setComboBoxItems(list(choices))
    dialog.setOkButtonText(tr("Copy", "复制"))
    dialog.setCancelButtonText(tr("Cancel", "取消"))
    try:
        if dialog.exec():
            return choices.get(dialog.textValue())
    finally:
        dialog.deleteLater()


def copy_link(browser, row, *, as_card=False, card_id=None):
    if not row or row != selected_row(browser):
        return
    nid, current_id = row
    try:
        note = browser.col.get_note(nid)
        if as_card and card_id is None:
            card_id = current_id
            if card_id is None:
                card_id = choose_card(browser, note)
                if card_id is None or row != selected_row(browser):
                    return
        card = browser.col.get_card(card_id) if card_id is not None else None
        if card and card.nid != nid:
            return
        QApplication.clipboard().setText(copy_text(note, card))
        tooltip(tr("Markdown link copied.", "已复制 Markdown 链接"), parent=browser)
    except NotFoundError:
        tooltip(
            tr("The target changed. Refresh and try again.", "目标已更改，请刷新后重试。"),
            parent=browser,
        )


def populate(browser, menu):
    menu.clear()
    row = selected_row(browser)
    if not row:
        menu.addAction(tr("Select one row first.", "请先选中一行")).setEnabled(False)
        return
    nid, current_id = row
    note = browser.col.get_note(nid)
    menu.setDefaultAction(
        menu.addAction(
            tr("Copy Note Link (default)", "复制笔记链接（默认）"), lambda: copy_link(browser, row)
        )
    )
    menu.addSeparator()
    for card in sorted(note.cards(), key=lambda item: item.ord):
        menu.addAction(
            card_label(note, card, current_id),
            lambda checked=False, cid=card.id: copy_link(browser, row, card_id=cid),
        )


def add_menu(browser):
    if hasattr(browser, "markdown_links"):
        return
    menu = browser.form.menu_Notes.addMenu(tr("Copy AnkiMarkdown Link", "复制 AnkiMarkdown 链接"))
    menu.aboutToShow.connect(lambda: populate(browser, menu))
    browser.markdown_links = menu


def context_menu(browser, menu):
    if getattr(menu, "markdown_links_added", False):
        return
    menu.markdown_links_added = True
    # Anki copies Notes actions into the popup itself or its temporary Notes
    # submenu. Remove only our shared action from those copies, never the menu bar.
    legacy = browser.markdown_links.menuAction()
    menu.removeAction(legacy)
    for action in menu.actions():
        if (submenu := action.menu()) and submenu.parent() == menu:
            submenu.removeAction(legacy)

    row = selected_row(browser)
    if (actions := menu.actions()) and not actions[-1].isSeparator():
        menu.addSeparator()
    for label, as_card in (
        (tr("Copy Note Link", "复制笔记链接"), False),
        (tr("Copy Card Link", "复制卡片链接"), True),
    ):
        action = QAction(label, menu)
        action.setEnabled(row is not None)
        action.triggered.connect(
            lambda checked=False, card=as_card: copy_link(browser, row, as_card=card)
        )
        menu.addAction(action)


def browse(query):
    return aqt.dialogs.open("Browser", aqt.mw, search=(query,))


def open_reference(handled, msg, context=None):
    if handled[0]:
        return handled
    mw = aqt.mw
    if msg.startswith(("md-ref:", "md-browse:")):
        if isinstance(context, note_preview.NotePreview) and not context.card:
            return True, None
        command, _, target = msg.partition(":")
        uri = destination(target)
        if not uri:
            tooltip(tr("Invalid Anki link.", "Anki 链接格式无效"), parent=mw)
            return True, None
        kind, identifier = URI.fullmatch(uri).groups()
        is_card = kind == "card"
        table, key, name = (
            ("cards", "cid", tr("Card", "卡片"))
            if is_card
            else ("notes", "nid", tr("Note", "笔记"))
        )
        if not mw.col or not mw.col.db.scalar(f"select 1 from {table} where id=?", int(identifier)):
            tooltip(
                tr(
                    f"{name} not found in this collection. It may have been deleted.",
                    f"当前收藏库中找不到这条{name}，可能已被删除。",
                ),
                parent=mw,
            )
            return True, None
        if not is_card and command == "md-ref":
            try:
                note_preview.show_note(mw, int(identifier))
            except NotFoundError:
                tooltip(
                    tr(
                        "The note was deleted. Refresh and try again.", "笔记已删除，请刷新后重试。"
                    ),
                    parent=mw,
                )
            return True, None
        browser = browse(f"{key}:{identifier}")
        # In notes mode Anki displays the *first* sibling even after a cid query.
        # Use its native save-before-switch action to show the requested ordinal.
        if is_card and browser.table.is_notes_mode():
            browser.form.action_toggle_mode.trigger()
    else:
        return handled
    return True, None


def enabled():
    return not _settings or (_settings() or {}).get("clickable_tags", True)


_settings = None


class TagKeys(QObject):
    """Keep reviewer shortcuts active everywhere except a focused tag segment."""

    def eventFilter(self, target, event):
        if (
            event.type() == QEvent.Type.ShortcutOverride
            and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and event.modifiers()
            in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier)
        ):
            event.accept()
            return True
        return False


def tag_focus(web, active):
    if not web or not (target := web.focusProxy()):
        return
    previous = getattr(web, "markdown_tag_keys", None)
    if previous:
        target.removeEventFilter(previous)
        previous.deleteLater()
        web.markdown_tag_keys = None
    if active:
        web.markdown_tag_keys = TagKeys(web)
        target.installEventFilter(web.markdown_tag_keys)


def tag_command(handled, msg, context):
    if handled[0] or not msg.startswith(tags.PREFIX):
        return handled
    from aqt.browser.previewer import Previewer
    from aqt.reviewer import Reviewer

    done = True, None
    if isinstance(context, Reviewer):
        web = context.web
        card = (
            context.card
            if aqt.mw.state == "review" and context.state in ("question", "answer")
            else None
        )
        back = context.state == "answer"
    elif isinstance(context, Previewer):
        if not context._open:
            return done
        web = context._web
        card, back = context.card(), context._state == "answer"
    elif isinstance(context, note_preview.NotePreview):
        if not context.card:
            return done
        web, card, back = context.web, context.card, True
    elif getattr(context, "markdown_tag_preview", False):
        web = context.web
        card, back = context.card, context.back.isChecked()
    else:
        return done
    command = msg[len(tags.PREFIX) :]
    if command == "blur":
        tag_focus(web, False)
        return done
    if not aqt.mw.col or not enabled():
        return done
    try:
        result = tags.resolve(
            card, back, command, preview=isinstance(context, note_preview.NotePreview)
        )
        if not result:
            return done
        action, path = result
        if action == "focus":
            tag_focus(web, True)
        elif action == "copy":
            QApplication.clipboard().setText(path)
            tooltip(tr("Full tag path copied.", "已复制完整标签路径"), parent=aqt.mw)
        elif query := tags.search(card, path, action == "deck"):
            browse(query)
        else:
            tooltip(
                tr(
                    "Save the card before searching its deck.", "请先保存这张卡片，再按所属牌组搜索"
                ),
                parent=aqt.mw,
            )
    except NotFoundError:
        tooltip(
            tr("The card changed. Refresh the preview.", "卡片已更改，请刷新预览"), parent=aqt.mw
        )
    return done


# Translate only the known labels on a rendered answer. The template and all
# fields stay byte-identical across languages, including custom field contents.
_ENGLISH_LABELS = """<script>
(() => {
    const more = document.querySelector('.md-sheet[data-side="back"] > .more');
    if (!more) return;
    for (const [kind, zh, en] of [
        ["extra", "补充", "Extra"], ["aid", "记忆", "Memory Aid"], ["ref", "相关", "Reference"]
    ]) {
        const label = more.querySelector(":scope > .row." + kind + " > .label");
        if (label && !label.children.length && label.textContent === zh) label.textContent = en;
    }
})();
</script>"""


def prepare_face(text, card, kind):
    if 'class="sheet md-sheet"' not in text:
        return text
    if kind in (
        "reviewQuestion",
        "reviewAnswer",
        "previewQuestion",
        "previewAnswer",
        "preview",
        "notePreview",
    ):
        text = math_cloze.prepare(text, card, preview=kind == "notePreview")
        text = tags.prepare(
            text,
            card,
            enabled=enabled(),
            interval=QApplication.doubleClickInterval(),
            preview=kind == "notePreview",
        )
        if not chinese() and tags.BACK in text and tags.managed(card, True):
            text += _ENGLISH_LABELS
    # Old installed note types may still have their original card.js. Avoid
    # requiring a template rewrite or an account change just to follow a link.
    if "md-browse:" not in text:
        text = f"<script>{SCRIPT}</script>" + text
    if "cidd" in text or "nidd" in text:
        text = rewrite_html(text)
    return text


def install(settings=None):
    global _settings
    _settings = settings
    gui_hooks.profile_will_close.append(note_preview.close_all)
    gui_hooks.collection_will_temporarily_close.append(note_preview.close_all)
    gui_hooks.webview_did_receive_js_message.append(tag_command)
    gui_hooks.browser_menus_did_init.append(add_menu)
    gui_hooks.browser_will_show_context_menu.append(context_menu)
    gui_hooks.card_will_show.append(prepare_face)
