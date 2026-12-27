"""Qt integration for Anki 26.11's default editor, limited to the preview profile."""

from __future__ import annotations

import re

import aqt
from aqt import gui_hooks
from aqt.operations.note import update_note
from aqt.qt import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QKeySequence,
    QMenu,
    QScrollArea,
    QShortcut,
    QSplitter,
    Qt,
    QTextCursor,
    QTimer,
    QVBoxLayout,
    QWidget,
)
from aqt.tagedit import TagEdit
from aqt.utils import askUser

from . import native, navigation
from .content import SaveState, applies, can_add, retained_message
from .engine import MODEL, VISIBLE, Draft, numbers, without_clozes
from .examples import EXAMPLES
from .i18n import chinese, tr
from .widgets import Preview, SourceEdit, button, label, stylesheet

LABELS = {
    "Content": "内容",
    "Extra": "答案与补充",
    "Memory Aid": "记忆提示",
    "Reference": "相关资料",
}


class Panel(QWidget):
    def __init__(self, editor):
        super().__init__(editor.widget)
        self.editor = editor
        self.mw = editor.mw
        self.col = self.mw.col
        self.setObjectName("mdEditor")
        self.setStyleSheet(stylesheet())
        self.draft = None
        self.sample = None
        self.dirty = False
        self.loading = False
        self.fields = {}
        self.preview_timer = QTimer(self, singleShot=True, interval=110)
        self.save_timer = QTimer(self, singleShot=True, interval=850)
        self.save_timer.timeout.connect(self.save)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 6, 4, 6)
        outer.setSpacing(10)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(6)
        outer.addLayout(self.actions)
        self.actions.addWidget(
            button(
                tr("Bold", "加粗"),
                tr("Bold  Ctrl+B", "加粗  Ctrl+B"),
                lambda: self.active.wrap("**", "**"),
            )
        )
        self.actions.addWidget(
            button(
                tr("Math", "公式"),
                tr("Insert inline math", "插入行内公式"),
                lambda: self.active.wrap("$", "$"),
            )
        )
        self.actions.addWidget(
            button(
                tr("Image", "图片"),
                tr("Insert a local image or paste one directly", "插入本地图片，也可直接粘贴"),
                self.image,
            )
        )
        self.actions.addStretch()
        if editor.addMode:
            menu_button = button(
                tr("Examples ▾", "示例 ▾"),
                tr("Try a sample without adding it", "试写示例，不会自动添加"),
                lambda: None,
            )
            menu = QMenu(menu_button)
            for title, caption in zip(
                EXAMPLES,
                (
                    "Sorting lists",
                    "List comprehensions",
                    "Sequence types",
                    "Softmax",
                    "Swapping values",
                ),
                strict=True,
            ):
                menu.addAction(
                    tr(caption, title), lambda checked=False, name=title: self.example(name)
                )
            menu.addSeparator()
            menu.addAction(tr("Clear Example", "清空示例"), lambda: self.example(None))
            menu_button.setMenu(menu)
            self.actions.addWidget(menu_button)
        self.toggle = button(
            tr("Preview", "预览"),
            tr("Toggle preview  Ctrl+P", "显示或收起预览  Ctrl+P"),
            self.layout_panels,
            toggle=True,
        )
        self.toggle.setChecked(True)
        self.actions.addWidget(self.toggle)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setHandleWidth(12)
        self.split.setChildrenCollapsible(False)
        outer.addWidget(self.split, 1)
        self.sources = QFrame()
        self.sources.setObjectName("paper")
        left = QVBoxLayout(self.sources)
        left.setContentsMargins(5, 5, 5, 5)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left.addWidget(self.scroll)
        canvas = QWidget()
        self.scroll.setWidget(canvas)
        stack = QVBoxLayout(canvas)
        stack.setContentsMargins(12, 9, 12, 10)
        stack.setSpacing(7)
        for key, zh in LABELS.items():
            bar = QHBoxLayout()
            bar.setSpacing(9)
            bar.addWidget(label(key))
            if chinese():
                bar.addWidget(label(zh, "subtle"))
            bar.addStretch()
            stack.addLayout(bar)
            edit = self.fields[key] = SourceEdit(self, key)
            edit.textChanged.connect(lambda name=key: self.changed(name))
            stack.addWidget(edit, {"Content": 7, "Extra": 3}.get(key, 2))
            if key != "Reference":
                stack.addSpacing(3)
        self.active = self.fields["Content"]
        self.split.addWidget(self.sources)
        self.preview = Preview(self.mw)
        self.preview_timer.timeout.connect(self.preview.draw)
        self.split.addWidget(self.preview)
        self.split.setSizes([530, 620])
        bottom = QHBoxLayout()
        bottom.addWidget(label(tr("Tags", "标签"), "subtle"))
        self.tags = TagEdit(self)
        self.tags.setCol(self.col)
        self.tags.textChanged.connect(self.changed_tags)
        bottom.addWidget(self.tags, 1)
        self.status = label("", "subtle")
        bottom.addWidget(self.status)
        outer.addLayout(bottom)
        for key, fn in [
            ("Ctrl+Shift+C", self.cloze),
            ("Ctrl+Alt+Shift+C", lambda: self.cloze(same=True)),
            ("Ctrl+Alt+U", self.uncloze),
        ]:
            shortcut = QShortcut(QKeySequence(key), self.fields["Content"])
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(fn)
        for key, fn in [
            ("Ctrl+P", self.toggle.click),
            ("Ctrl+Shift+T", self.tags.setFocus),
            ("Ctrl+Shift+Return", self.flip),
        ]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(fn)

    def attach(self):
        """Use this editor's native save boundary and restore native behavior for other notes."""
        editor = self.editor
        editor.outerLayout.addWidget(self, 1)
        native_save = editor.call_after_note_saved
        native_cleanup = editor.cleanup

        def after_saved(callback, keepFocus=False):
            if self.draft is None or self.draft.note is not editor.note:
                return native_save(callback, keepFocus)
            self.save(callback)

        def cleanup():
            self.save()
            self.preview_timer.stop()
            self.preview.web.cleanup()
            native_cleanup()

        editor.call_after_note_saved = after_saved
        editor.cleanup = cleanup

    def load(self, note):
        self.loading = True
        self.draft = Draft(note)
        self.saves = SaveState(note)
        self.dirty = False
        self.sample = None
        self.active = self.fields["Content"]
        for key, field in self.fields.items():
            field.setPlainText(self.draft.sources[key])
        self.tags.setText(" ".join(note.tags))
        self.preview.note = note
        self.preview.ord.clear()
        self.preview.front.setChecked(True)
        self.status.setText(
            tr("Development copy", "开发副本")
            if self.editor.addMode
            else tr("Development copy · Autosave", "开发副本 · 自动保存")
        )
        self.loading = False
        self.scroll.verticalScrollBar().setValue(0)
        self.preview_timer.start()

    def layout_panels(self):
        narrow = self.width() < 805
        if getattr(self, "_narrow", None) != narrow:
            self._narrow = narrow
            self.toggle.setChecked(not narrow)
        preview = self.toggle.isChecked()
        self.toggle.setText(tr("Edit", "编辑") if narrow and preview else tr("Preview", "预览"))
        self.sources.setVisible(not narrow or not preview)
        self.preview.setVisible(preview)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layout_panels()

    def flip(self):
        if not self.toggle.isChecked():
            self.toggle.click()
        p = self.preview
        (p.front if p.back.isChecked() else p.back).click()

    def changed_tags(self):
        if not self.loading:
            self.draft.note.tags = self.col.tags.split(self.tags.text())
            self.modified()

    def changed(self, key):
        if self.loading:
            return
        self.draft.change(key, self.fields[key].toPlainText())
        self.modified()

    def modified(self):
        self.sample = None
        self.preview_timer.start()
        if self.editor.addMode:
            self.status.setText(tr("Development copy", "开发副本"))
        else:
            self.dirty = True
            self.status.setText(tr("Editing", "编辑中"))
            self.save_timer.start()

    def save(self, callback=None):
        self.save_timer.stop()
        if not self.dirty or self.draft is None:
            if callback:
                QTimer.singleShot(0, callback)
            return
        original = self.draft.note
        note, retained = self.saves.prepare(original)
        self.dirty = False
        if retained:
            self.status.setText(retained_message())
            if callback:
                aqt.utils.tooltip(retained_message(), parent=self.mw)
        if note is None:
            if callback:
                QTimer.singleShot(0, callback)
            return
        previous = {c.ord + 1 for c in note.cards()}
        stale = previous - set(note.cloze_numbers_in_fields())
        status = (
            tr("Old numbers remain. Check Empty Cards.", "旧编号仍保留，可检查「空卡片」")
            if stale
            else tr("Development copy · Saved", "开发副本 · 已保存")
        )

        def saved(_):
            if self.draft and original is self.draft.note and not self.dirty:
                self.status.setText(retained_message() if retained else status)
            if callback:
                callback()

        update_note(parent=self.mw, note=note).success(saved).run_in_background(
            initiator=self.editor
        )

    def cloze(self, *, same=False):
        content = self.fields["Content"]
        n = max(numbers(self.draft.note), default=0)
        ordinal = max(n, 1) if same else n + 1
        content.wrap("{{c" + str(ordinal) + "::", "}}")

    def uncloze(self):
        content = self.fields["Content"]
        source = without_clozes(content.toPlainText())
        if source == content.toPlainText():
            return
        cursor = content.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(source)
        content.setTextCursor(cursor)
        content.setFocus()

    def image(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("Add Image", "添加图片"),
            "",
            tr(
                "Images (*.png *.jpg *.jpeg *.webp *.gif *.svg)",
                "图片 (*.png *.jpg *.jpeg *.webp *.gif *.svg)",
            ),
        )
        if path:
            self.active.add_image(path)

    def example(self, name):
        if (
            self.sample is None
            and any(self.draft.sources.values())
            and not askUser(
                tr("Replace the current unsaved content?", "替换当前未保存的内容？"), parent=self
            )
        ):
            return
        self.loading = True
        for key, source in zip(VISIBLE, EXAMPLES[name] if name else [""] * 4):
            self.draft.change(key, source)
            self.fields[key].setPlainText(source)
        self.loading = False
        self.sample = name
        self.status.setText(
            tr("Example · Not added", "示例 · 尚未添加")
            if name
            else tr("Development copy", "开发副本")
        )
        self.preview.ord.clear()
        self.preview.back.setChecked(bool(name))
        self.preview.front.setChecked(not name)
        self.preview.draw()
        self.scroll.verticalScrollBar().setValue(0)
        self.fields["Content"].setFocus()


def will_load(js, note, editor):
    panel = getattr(editor, "markdown_panel", None)
    if panel:
        panel.save()
    if not applies(note):
        if panel:
            panel.draft = panel.preview.note = None
            panel.hide()
            editor.web.show()
        return js
    if not panel:
        panel = editor.markdown_panel = Panel(editor)
        panel.attach()
    editor.web.hide()
    panel.show()
    panel.load(note)
    # Don't focus an editable element in Anki's hidden webview.
    return re.sub(r"focusField\(\d+\)", "focusField(null)", js).replace("triggerChanges();", "")


def did_load(editor):
    panel = getattr(editor, "markdown_panel", None)
    if panel and panel.draft and editor.addMode:
        panel.fields["Content"].setFocus()


def open_examples():
    mw = aqt.mw
    add = aqt.dialogs.open("AddCards", mw)
    mid = mw.col.models.id_for_name(MODEL)
    if mid and add.editor.fieldsAreBlank():
        if add.editor.note.mid != mid:
            add.set_note_type(mid)
        add.editor.markdown_panel.example(next(iter(EXAMPLES)))
    add.show()
    add.raise_()
    add.activateWindow()


def size_add(add):
    if hasattr(add.editor, "markdown_panel"):
        add.setWindowTitle(tr("Add Note · Anki Development Copy", "添加笔记 · Anki 开发副本"))
        if add.width() < 1080 or add.height() < 760:
            area = QApplication.primaryScreen().availableGeometry()
            add.resize(min(1260, area.width() - 60), min(900, area.height() - 95))


def bridge(handled, msg, context):
    # Native field initialisation can asynchronously echo stale HTML after an edit.
    panel = getattr(context, "markdown_panel", None)
    if panel and panel.draft and msg.startswith(("focus:", "key:", "blur:", "saveTags:")):
        return True, None
    return navigation.open_reference(handled, msg, context)


def install(demo=False, *, split=False):
    if split:
        navigation.install()
        gui_hooks.add_cards_will_add_note.append(can_add)
        gui_hooks.editor_will_load_note.append(will_load)
        gui_hooks.editor_did_load_note.append(did_load)
        gui_hooks.add_cards_did_init.append(size_add)
        gui_hooks.webview_did_receive_js_message.append(bridge)
        examples = open_examples
    else:
        native.install()
        examples = native.open_examples

    def toolbar(links, bar):
        links.insert(
            2,
            bar.create_link(
                "md-examples",
                tr("Try It", "试写"),
                examples,
                tip=tr("Open a Markdown example", "打开 Markdown 示例"),
            ),
        )

    gui_hooks.top_toolbar_did_init_links.append(toolbar)

    def ready():
        aqt.mw.pm.profile.update(autoSync=False, syncMedia=False)
        if aqt.mw.col.models.id_for_name(MODEL):
            aqt.mw.setWindowTitle(tr("Anki · Development Copy", "Anki · 开发副本"))
            if demo:
                QTimer.singleShot(150, examples)

    gui_hooks.profile_did_open.append(ready)
