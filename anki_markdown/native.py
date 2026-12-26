"""Markdown as an optional source view in Anki 26.11's built-in note editor."""

from __future__ import annotations

import base64
import hashlib
import itertools
import json
import re
from functools import partial
from pathlib import Path

import aqt
from aqt import gui_hooks
from aqt.qt import QEvent, QObject, Qt

from .clozes import checks, command
from .engine import ADDON_MODEL, BASIC, FIELDS, MODEL, VISIBLE, Draft, numbers
from .examples import EXAMPLES

HERE = Path(__file__).parent
SCRIPT = (HERE / "native.js").read_text()
SOURCE = (HERE / "source.js").read_text()
STYLE = (HERE / "native.css").read_text()
SEQUENCE = itertools.count(1)
PREFIX = "ankimarkdown:"
DEFAULTS = json.loads((HERE / "config.json").read_text())


class SourceShortcuts(QObject):
    """Give the focused textarea priority over conflicting browser actions."""

    def __init__(self, parent, index):
        super().__init__(parent)
        ctrl = Qt.KeyboardModifier.ControlModifier
        shift = Qt.KeyboardModifier.ShiftModifier
        alt = Qt.KeyboardModifier.AltModifier
        self.keys = {
            ctrl: "BIYZFH",
            ctrl | shift: "KZX",
        }
        if index == 0:
            self.keys[ctrl | shift] += "CGHU"
            self.keys[ctrl | alt | shift] = "C"
            self.keys[ctrl | alt] = "U"

    def eventFilter(self, target, event):
        if event.type() != QEvent.Type.ShortcutOverride:
            return False
        keys = self.keys.get(event.modifiers(), "")
        if any(event.key() == ord(key) for key in keys):
            event.accept()
            return True
        return False


def source_focus(editor, index):
    handler = getattr(editor, "markdown_shortcuts", None)
    target = editor.web.focusProxy()
    if not target:
        return
    if handler is not None:
        target.removeEventFilter(handler)
        handler.deleteLater()
        editor.markdown_shortcuts = None
    if index is not None:
        editor.markdown_shortcuts = SourceShortcuts(editor.web, index)
        target.installEventFilter(editor.markdown_shortcuts)


def paste_image(col, encoded):
    """Use only bytes supplied by a paste event, never a file path or URL."""
    if not isinstance(encoded, str) or len(encoded) > 24 * 1024 * 1024:
        return None
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError:
        return None
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    name = "paste-" + hashlib.sha256(data).hexdigest()[:24] + ".png"
    return col.media.write_data(name, data)


class Session:
    """One generation per load, including consecutive unsaved notes with id 0."""

    def __init__(self, editor, note):
        self.editor = editor
        self.token = next(SEQUENCE)
        self.draft = Draft(note)
        self.display = [self.for_editor(key) for key in VISIBLE]
        self.mounted = False
        self.dirty = False
        self.revisions = [0] * len(VISIBLE)
        self.previous = None

    def for_editor(self, key):
        value = self.draft.note[key]
        if key == "Content":
            value = value.removesuffix(BASIC)
        return self.editor.mw.col.media.escape_media_filenames(value)

    def rich_original(self, key):
        """Only offer restoration when Markdown has to be inferred from styled HTML."""
        if key in self.draft.initial_saved:
            return None
        html = self.draft.original[key].removesuffix(BASIC)
        if re.search(
            r"<(?:table|pre|font|audio|video|iframe)\b| style=|<span\b", html, re.IGNORECASE
        ):
            return self.draft.initial[key]
        return None

    def flush(self):
        if self.dirty:
            self.dirty = False
            if not self.editor.addMode and self.editor.note is self.draft.note:
                self.editor._save_current_note()
            if self.editor.web and self.editor.note is self.draft.note:
                self.editor.checkValid()

    def source(self, index, source, revision):
        if not isinstance(source, str) or revision <= self.revisions[index]:
            return None
        self.revisions[index] = revision
        key = VISIBLE[index]
        source = source.replace("\x00", "")
        if source != self.draft.sources[key]:
            self.draft.change(key, source)
            self.dirty = True
        return self.for_editor(key)

    def native_edit(self, index, html):
        """Only a real edit should replace a cached source or legacy formatting."""
        if not self.mounted or self.display[index] == html:
            return False
        key = VISIBLE[index]
        self.display[index] = html
        self.draft.change_html(key, self.editor.mungeHTML(html))
        self.dirty = True
        return True

    def on_message(self, data):
        token, action, *args = data
        if token != self.token or self.editor.note is not self.draft.note:
            return
        if action == "flush":
            self.flush()
            return
        if action == "mounted":
            self.display = args[0]
            self.mounted = True
            return
        if action == "focus":
            source_focus(self.editor, args[0])
            return
        index, *args = args
        if not 0 <= index < len(VISIBLE):
            return
        if action == "input":
            return self.source(index, *args)
        if action == "shown":
            # Rich text normalizes entities, quotes and empty elements synchronously.
            # Its next key event is an acknowledgement, not a new edit.
            self.display[index] = args[0]
        if action == "read":
            self.native_edit(index, args[0])
            key = VISIBLE[index]
            return [self.draft.sources[key], self.rich_original(key)]
        if action == "cloze" and index == 0:
            return command(*args)
        if action == "check":
            note = self.draft.note
            key = VISIBLE[index]
            if self.previous is None:
                self.previous = {card.ord + 1 for card in note.cards()} if note.id else set()
            return checks(
                self.draft.sources[key],
                note[key],
                index == 0,
                self.previous,
                set(numbers(note)) if index == 0 else set(),
                self.editor.mw.col.media,
            )
        if action == "image":
            return paste_image(self.editor.mw.col, args[0])

    def on_save(self, message):
        event, ordinal, nid, html = message.split(":", 3)
        index = int(ordinal)
        note = self.draft.note
        if (
            not self.mounted
            or self.editor.note is not note
            or str(note.id) != nid
            or not 0 <= index < len(VISIBLE)
        ):
            return
        if self.native_edit(index, html):
            key = VISIBLE[index]
            args = [
                self.token,
                index,
                self.revisions[index],
                self.draft.sources[key],
                self.rich_original(key),
            ]
            self.editor.web.eval(f"window.ankiMD?.nativeEdit(...{json.dumps(args)})")
        if event == "key" and not self.dirty:
            return
        self.dirty = False
        # Keep Anki's focus, save, undo, duplicate checking and add-on hooks.
        # Pass the stored value, including the ordinary-card marker, to Anki.
        value = self.editor.mw.col.media.escape_media_filenames(note.fields[index])
        self.editor.onBridgeCmd(f"{event}:{index}:{nid}:{value}")


def will_load(js, note, editor, *, settings=None):
    cleanup = "window.ankiMD?.dispose();"
    previous = getattr(editor, "markdown_session", None)
    if previous:
        source_focus(editor, None)
    editor.markdown_session = None
    if (
        tuple(note.keys()) != FIELDS
        or note.note_type()["name"] not in (MODEL, ADDON_MODEL)
        or note.note_type()["type"] != 1
    ):
        return cleanup + js if previous else js
    if "setFields(" not in js:
        return cleanup + js
    session = editor.markdown_session = Session(editor, note)
    options = DEFAULTS | ((settings() or {}) if settings else {})
    indent = options["indent_width"]
    config = {
        "token": session.token,
        "names": list(VISIBLE),
        "plain": [
            bool(field.get("plainText")) for field in note.note_type()["flds"][: len(VISIBLE)]
        ],
        "sources": [session.draft.sources[name] for name in VISIBLE],
        "originals": [session.rich_original(name) for name in VISIBLE],
        "example": getattr(editor, "markdown_example", False),
        "open": options["open_markdown"] if isinstance(options["open_markdown"], list) else [],
        "lists": bool(options["continue_lists"]),
        "highlight": bool(options["source_highlight"]),
        "pairs": bool(options["auto_pairs"]),
        "indent": bool(options["code_indent"]),
        "width": indent if isinstance(indent, int) and 1 <= indent <= 8 else 4,
        "shortcut": bool(options["toggle_shortcut"]),
    }
    editor.markdown_example = False
    # Provide just the visible fields to Anki. In particular, its native cloze
    # button counts every {{cN::...}} it sees when choosing the next ordinal.
    init = f"""
        {cleanup}
        if (!window.ankiMD) window.ankiMD = ({SCRIPT})({json.dumps(STYLE)}, {SOURCE});
        const workspaceFields = (names, values) => {{
            const fields = values.slice(0, {len(VISIBLE)});
            if (fields[0].endsWith({json.dumps(BASIC)})) fields[0] = fields[0].slice(0, -{len(BASIC)});
            setFields(names.slice(0, fields.length), fields);
        }};
    """
    return (
        init
        + js.replace("setFields(", "workspaceFields(", 1)
        + (f"\nwindow.ankiMD.mount({json.dumps(config)});")
    )


def bridge(handled, msg, context):
    if not handled[0] and (match := re.fullmatch(r"md-ref:([cn]id)[a-z](\d{13})", msg)):
        query = f"{match[1]}:{match[2]}"
        aqt.dialogs.open("Browser", aqt.mw, search=(query,))
        return True, None
    session = getattr(context, "markdown_session", None)
    if handled[0] or not session:
        return handled
    if msg.startswith(PREFIX):
        return True, session.on_message(json.loads(msg[len(PREFIX) :]))
    if msg.startswith(("key:", "blur:")):
        session.on_save(msg)
        return True, None
    return handled


def open_examples():
    mw = aqt.mw
    add = aqt.dialogs.open("AddCards", mw)
    editor = add.editor
    mid = mw.col.models.id_for_name(MODEL)
    if mid and editor.fieldsAreBlank():
        if editor.note.mid != mid:
            add.set_note_type(mid)
        draft = Draft(editor.note)
        for name, source in zip(VISIBLE, next(iter(EXAMPLES.values()))):
            draft.change(name, source)
        editor.markdown_example = True
        editor.loadNote()
    add.show()
    add.raise_()
    add.activateWindow()


def install(settings=None):
    gui_hooks.editor_will_load_note.append(partial(will_load, settings=settings))
    gui_hooks.webview_did_receive_js_message.append(bridge)
