"""Markdown as an optional source view in Anki 26.11's built-in note editor."""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import aqt
from aqt import gui_hooks

from .engine import BASIC, FIELDS, MODEL, VISIBLE, Draft, without_clozes
from .examples import EXAMPLES

HERE = Path(__file__).parent
SCRIPT = (HERE / "native.js").read_text()
STYLE = (HERE / "native.css").read_text()
SEQUENCE = itertools.count(1)
PREFIX = "workspace-md:"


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

    def for_editor(self, key):
        value = self.draft.note[key]
        if key == "Content":
            value = value.removesuffix(BASIC)
        return self.editor.mw.col.media.escape_media_filenames(value)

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
            return self.draft.sources[VISIBLE[index]]
        if action == "uncloze":
            return without_clozes(args[0])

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
            args = [self.token, index, self.revisions[index], self.draft.sources[VISIBLE[index]]]
            self.editor.web.eval(f"window.ankiMD?.nativeEdit(...{json.dumps(args)})")
        if event == "key" and not self.dirty:
            return
        self.dirty = False
        # Keep Anki's focus, save, undo, duplicate checking and add-on hooks.
        # Pass the stored value, including the ordinary-card marker, to Anki.
        value = self.editor.mw.col.media.escape_media_filenames(note.fields[index])
        self.editor.onBridgeCmd(f"{event}:{index}:{nid}:{value}")


def will_load(js, note, editor):
    cleanup = "window.ankiMD?.dispose();"
    previous = getattr(editor, "markdown_session", None)
    editor.markdown_session = None
    if tuple(note.keys()) != FIELDS or note.note_type()["name"] != MODEL:
        return cleanup + js if previous else js
    if "setFields(" not in js:
        return cleanup + js
    session = editor.markdown_session = Session(editor, note)
    config = {
        "token": session.token,
        "names": list(VISIBLE),
        "sources": [session.draft.sources[name] for name in VISIBLE],
        "example": getattr(editor, "markdown_example", False),
    }
    editor.markdown_example = False
    # Provide just the visible fields to Anki. In particular, its native cloze
    # button counts every {{cN::...}} it sees when choosing the next ordinal.
    init = f"""
        {cleanup}
        if (!window.ankiMD) window.ankiMD = ({SCRIPT})({json.dumps(STYLE)});
        const workspaceFields = () => setFields({json.dumps(VISIBLE)}, {json.dumps(session.display)});
    """
    return (
        init
        + js.replace("setFields(", "workspaceFields(", 1)
        + (f"\nwindow.ankiMD.mount({json.dumps(config)});")
    )


def bridge(handled, msg, context):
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


def install():
    gui_hooks.editor_will_load_note.append(will_load)
    gui_hooks.webview_did_receive_js_message.append(bridge)
