"""Read a saved note without borrowing the reviewer's card, editor or browser."""

import html
import json

from aqt.qt import QDialog, Qt, QVBoxLayout
from aqt.sound import play_clicked_audio
from aqt.theme import theme_manager
from aqt.utils import disable_help_button, setWindowIcon
from aqt.webview import AnkiWebView, AnkiWebViewKind

from .content import has_question, snapshot
from .engine import FIELDS, TITLE, VISIBLE, without_clozes
from .i18n import tr
from .templates import SLOT

windows = {}


def render_note(note):
    """Let Anki render all deletions, including hints, nested ordinals and TeX."""
    note = snapshot(note)
    model = note.note_type()
    ordinal = note.col.db.scalar("select min(ord) from cards where nid=?", note.id) or 0
    template = None
    if tuple(note.keys()) == FIELDS and model["type"] == 1:
        # Title is normally a sort-field mirror of Content's heading.
        title = note["Title"]
        heading = TITLE.match(note["Content"])
        # A historical heading may itself contain divs. Check its full HTML
        # before the simple inline-heading matcher used for Markdown clozes.
        full_title = f'<div class="title">{title}</div>'
        mirrored = note["Content"].startswith(full_title) or (
            heading and without_clozes(heading[1]) == title
        )
        if title and not mirrored and has_question(title):
            note["Content"] = full_title + note["Content"]
        for key in VISIBLE[1:]:
            if note[key] and not has_question(note[key]):
                note[key] = ""
    else:
        # A copied link can also point to an ordinary Anki note. Include
        # non-empty fields once instead of assuming its first card covers them.
        template = model["tmpls"][0].copy()
        rows = []
        clozes = note.col.models.cloze_fields(note.mid) if model["type"] else ()
        for i, (name, value) in enumerate(note.items()):
            if name == "Markdown" or not value.strip():
                continue
            field = "{{" + ("cloze:" if i in clozes else "") + name + "}}"
            rows.append(
                f'<div class="row"><div class="label">{html.escape(name)}</div>'
                f'<div class="val">{field}</div></div>'
            )
        template["afmt"] = (
            '<div class="sheet md-sheet" data-side="back">'
            + (SLOT if note.tags else "")
            + '<div class="text">'
            + "".join(rows)
            + "</div></div>"
        )
    # A temporary card provides the native field filters and AV indices. No
    # call to the scheduler or to the reviewer question/answer state machine.
    card = note.ephemeral_card(ordinal, custom_template=template)
    side = card.answer().replace(
        '<span class="cloze-inactive" data-ordinal=', '<span class="cloze" data-ordinal='
    )
    return card, side


class NotePreview(QDialog):
    def __init__(self, mw, note):
        super().__init__(None, Qt.WindowType.Window)
        self.nid = note.id
        self.setWindowTitle(tr("Note Preview \u00b7 Read Only", "笔记预览 · 只读"))
        self.resize(760, 740)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        disable_help_button(self)
        setWindowIcon(self)
        self.silentlyClose = True
        self.finished.connect(self._finished)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(self, kind=AnkiWebViewKind.PREVIEWER)
        layout.addWidget(self.web)
        self.web.set_bridge_command(self._command, self)
        self.web.stdHtml(
            mw.reviewer.revHtml() + "<script>qFade=0</script>",
            css=["css/reviewer.css"],
            js=["js/mathjax.js", "js/vendor/mathjax/tex-chtml-full.js", "js/reviewer.js"],
            context=self,
        )
        self.web.eval("_blockDefaultDragDropBehavior();")
        self.display(mw, note)

    def display(self, mw, note):
        from .navigation import prepare_face

        self.signature = (note.fields, note.tags, note.mid)
        self.card, side = render_note(note)
        side = prepare_face(mw.prepare_card_text_for_display(side), self.card, "notePreview")
        classes = theme_manager.body_classes_for_card_ord(self.card.ord)
        # Render the completed face at the top, bypassing scroll-to-answer.
        self.web.eval(f"_showQuestion(...{json.dumps([side, '', classes])});")

    def _command(self, cmd):
        if self.card and cmd.startswith("play:"):
            play_clicked_audio(cmd, self.card)

    def _finished(self, _):
        windows.pop(self.nid, None)
        self.card = None
        self.web.cleanup()


def show_note(mw, nid):
    note = mw.col.get_note(nid)
    window = windows.get(nid)
    if window is None:
        window = windows[nid] = NotePreview(mw, note)
    elif window.signature != (note.fields, note.tags, note.mid):
        window.display(mw, note)
    if window.isMinimized():
        window.showNormal()
    window.show()
    window.raise_()
    window.activateWindow()


def close_all(_col=None):
    for window in list(windows.values()):
        window.close()
