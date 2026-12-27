"""Components for the workspace editor. Preview cards use Anki's own reviewer."""

from __future__ import annotations

import json
import re
from pathlib import Path
from string import Template
from typing import ClassVar

from aqt.qt import (
    QApplication,
    QBuffer,
    QButtonGroup,
    QColor,
    QComboBox,
    QEvent,
    QFont,
    QFrame,
    QHBoxLayout,
    QIODevice,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSyntaxHighlighter,
    Qt,
    QTextCharFormat,
    QTextCursor,
    QVBoxLayout,
)
from aqt.theme import theme_manager
from aqt.webview import AnkiWebView, AnkiWebViewKind

from .engine import numbers
from .i18n import tr
from .native import FORMAT, SourceShortcuts, shortcuts
from .navigation import prepare_face


def palette():
    colors = QApplication.palette()
    return {
        "paper": colors.base().color().name(),
        "ink": colors.text().color().name(),
        "soft": colors.button().color().name(),
        "mute": colors.placeholderText().color().name(),
        "border": colors.mid().color().name(),
        "focus": colors.highlight().color().name(),
        "code": "#86cdba" if theme_manager.night_mode else "#117667",
        "sym": "#c6a1f5" if theme_manager.night_mode else "#7751a4",
    }


def stylesheet():
    path = Path(__file__).with_name("editor.qss")
    return Template(path.read_text()).substitute(palette())


def button(text, tip, fn, *, toggle=False):
    b = QPushButton(text)
    b.setToolTip(tip)
    b.setAutoDefault(False)
    b.setCheckable(toggle)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(fn)
    return b


def label(text, name="key"):
    w = QLabel(text)
    w.setObjectName(name)
    return w


class Syntax(QSyntaxHighlighter):
    patterns = (
        (r"^#{1,6} .+", "ink", True),
        (r"\*\*[^*]+\*\*", "ink", True),
        (r"`[^`]+`|^```.*|\$[^$]+\$", "code", False),
        (r"\[[^\]]*\]\(.+?\)", "sym", False),
        (r"\{\{c[\d,]+::|\}\}", "ink", True),
    )

    def __init__(self, doc):
        super().__init__(doc)
        self.rules = []
        for pattern, color, bold in self.patterns:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(palette()[color]))
            if bold:
                fmt.setFontWeight(QFont.Weight.Bold)
            self.rules.append((re.compile(pattern), fmt))

    def highlightBlock(self, text):
        # QTextDocument positions count UTF-16 code units, including emoji pairs.
        for rule, fmt in self.rules:
            for match in rule.finditer(text):
                self.setFormat(units(text[: match.start()]), units(match[0]), fmt)


def units(text):
    return len(text.encode("utf-16-le")) // 2


class SourceEdit(QPlainTextEdit):
    def __init__(self, panel, name):
        super().__init__()
        self.panel = panel
        self.key = name
        self.setAccessibleName(name)
        self.setTabChangesFocus(True)
        self.setTabStopDistance(40)
        self.syntax = Syntax(self.document())
        self.setMinimumHeight(72 if name != "Content" else 195)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)

    # Use the same JS formatter as the native source area. Ctrl+E is the
    # original split-editor alias. Browser actions outside a field stay native.
    formats: ClassVar = {
        frozenset(key.lower().split("+")): action
        for action, keys in shortcuts({}).items()
        if not action.startswith("cloze_") and action != "toggle_markdown"
        for key in keys
    }
    formats[frozenset(("ctrl", "e"))] = "code"

    def event(self, event):
        if event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            action = self.formats.get(SourceShortcuts.chord(event))
            if action:
                event.accept()
                if event.type() == QEvent.Type.KeyPress:
                    self.format_selection(action)
                return True
        return super().event(event)

    def format_selection(self, action, paste=None):
        cursor = self.textCursor()
        revision = self.document().revision()
        draft = self.panel.draft
        args = [action, self.toPlainText(), cursor.selectionStart(), cursor.selectionEnd(), paste]

        def apply(edit):
            if draft is not self.panel.draft or not self.hasFocus():
                return
            if self.document().revision() != revision or self.textCursor() != cursor:
                return
            if not edit:
                if paste is not None:
                    self.insertPlainText(paste)
                return
            cursor.setPosition(edit["from"])
            cursor.setPosition(edit["to"], QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(edit["text"])
            cursor.setPosition(edit["start"])
            cursor.setPosition(edit["stop"], QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(cursor)

        self.panel.preview.web.evalWithCallback(f"({FORMAT})().run(...{json.dumps(args)})", apply)

    def focusInEvent(self, event):
        self.panel.active = self
        super().focusInEvent(event)

    def wrap(self, start, end):
        self.setFocus()
        cursor = self.textCursor()
        text = cursor.selectedText().replace("\u2029", "\n")
        cursor.insertText(start + text + end)
        cursor.movePosition(
            QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.MoveAnchor, len(end)
        )
        self.setTextCursor(cursor)

    def add_image(self, path):
        name = self.panel.col.media.add_file(path)
        self.image_tag(name)

    def image_tag(self, name):
        self.setFocus()
        self.insertPlainText("![](<" + name + ">)")

    def insertFromMimeData(self, source):
        if source.hasUrls():
            images = [
                url.toLocalFile()
                for url in source.urls()
                if url.isLocalFile()
                and Path(url.toLocalFile()).suffix.lower()
                in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg")
            ]
            if images:
                for path in images:
                    self.add_image(path)
                return
        if source.hasImage() and not source.hasText():
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            if source.imageData().save(buffer, "PNG"):
                self.image_tag(self.panel.col.media.write_data("paste.png", bytes(buffer.data())))
                return
        if source.hasText() and re.search(
            r"anki:|[cn]idd\d|://|mailto:", source.text(), re.IGNORECASE
        ):
            self.format_selection("paste", source.text())
            return
        super().insertFromMimeData(source)


class Preview(QFrame):
    markdown_tag_preview = True

    def __init__(self, mw):
        super().__init__()
        self.mw = mw
        self.setObjectName("paper")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 4, 6, 5)
        self.title = label(tr("Live Preview", "实时预览"))
        bar.addWidget(self.title)
        self.mode = label("", "mode")
        bar.addWidget(self.mode)
        self.ord = QComboBox()
        self.ord.setToolTip(tr("Preview a card by cloze number", "预览不同编号生成的卡片"))
        self.ord.activated.connect(self.draw)
        bar.addWidget(self.ord)
        bar.addStretch()
        self.group = QButtonGroup(self)
        self.front = button(
            tr("Front", "正面"), tr("Show question", "查看题面"), self.draw, toggle=True
        )
        self.back = button(
            tr("Back", "背面"),
            tr("Show answer and extra fields", "查看答案和补充"),
            self.draw,
            toggle=True,
        )
        self.front.setChecked(True)
        for b in (self.front, self.back):
            self.group.addButton(b)
            bar.addWidget(b)
        layout.addLayout(bar)
        self.web = AnkiWebView(self, kind=AnkiWebViewKind.PREVIEWER)
        self.web.set_bridge_command(self.command, self)
        self.web.stdHtml(
            mw.reviewer.revHtml() + "<script>qFade=0</script>",
            css=["css/reviewer.css"],
            js=["js/mathjax.js", "js/vendor/mathjax/tex-chtml-full.js", "js/reviewer.js"],
            context=self,
        )
        self.web.setMinimumWidth(110)
        layout.addWidget(self.web, 1)
        self.note = None
        self.indices = []
        self.card = None

    def command(self, cmd):
        if cmd.startswith("play:") and self.card:
            from aqt.sound import play_clicked_audio

            play_clicked_audio(cmd, self.card)

    def draw(self):
        if not self.note:
            return
        ids = numbers(self.note)
        if ids != self.indices or not self.ord.count():
            selected = self.ord.currentData()
            self.indices = ids
            self.ord.clear()
            for i in ids or [1]:
                self.ord.addItem(f"c{i}", i)
            if selected in ids:
                self.ord.setCurrentIndex(ids.index(selected))
        self.ord.setVisible(len(ids) > 1)
        self.mode.setText(
            tr(f"Cloze · {len(ids)}", f"挖空 · {len(ids)} 张")
            if ids
            else tr("Question and answer", "普通问答")
        )
        ordinal = self.ord.currentData() - 1
        classes = theme_manager.body_classes_for_card_ord(ordinal)
        if not self.note["Content"]:
            self.mode.clear()
            self.card = None
            side = ""
        else:
            self.card = self.note.ephemeral_card(ordinal)
            side = self.card.answer() if self.back.isChecked() else self.card.question()
            side = self.mw.prepare_card_text_for_display(side)
            side = prepare_face(side, self.card, "preview")
        # No separate preview renderer. This is the reviewer HTML, CSS, JS, and MathJax.
        args = [side, classes] if self.back.isChecked() else [side, "", classes]
        func = "_showAnswer" if self.back.isChecked() else "_showQuestion"
        self.web.eval(f"{func}(...{json.dumps(args)});")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.title.setVisible(self.width() >= 410)
