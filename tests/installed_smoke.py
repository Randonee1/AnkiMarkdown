"""Install using Anki's installer, restart and exercise the package in a temporary profile."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build import OUT, build


def run(phase, base):
    os.environ.update(
        ANKI_SINGLE_INSTANCE_KEY=f"ankimarkdown-test-{os.getpid()}",
        QT_QPA_PLATFORM="offscreen",
        QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu",
        QT_QUICK_BACKEND="software",
    )
    import aqt
    from aqt.profiles import ProfileManager
    from aqt.qt import QImage, Qt
    from PyQt6.QtTest import QTest

    wait = QTest.qWait
    if phase == "install":
        pm = ProfileManager(base)
        pm.setupMeta()
        pm.create("test")
        pm.load("test")
        pm.meta.update(defaultLang="zh_CN", firstRun=False, updates=False)
        pm.profile.update(autoSync=False, syncMedia=False)
        pm.save()
        pm.db.close()

    class Isolate:
        def find_spec(self, fullname, path, target=None):
            if fullname in ("pygments", "markdown_it", "mdurl", "markdownify"):
                raise ModuleNotFoundError(f"unbundled import {fullname}")

    sys.meta_path.insert(0, Isolate())
    app = aqt._run(argv=["anki", "-b", str(base), "-p", "test"], exec=False)
    wait(1200)
    mw = aqt.mw
    col = mw.col
    assert not col.models.by_name("AnkiMarkdown")
    if phase == "install":
        result = mw.addonManager.install(str(OUT))
        print("Installer:", result)
        assert result.compatible and result.name == "AnkiMarkdown"
        mw.close()
        wait(750)
        return

    from ankimarkdown.engine import Draft, render

    assert 'class="kt"' in render("```cpp\nint x = 123;\n```")
    for language in ("python", "javascript", "rust", "sql", "java"):
        assert "<span" in render(f"```{language}\nanswer = 42\n```")
    print("Isolated dependencies OK")
    action = next(a for a in mw.form.menuTools.actions() if a.text().startswith("AnkiMarkdown"))
    action.trigger()
    wait(600)
    mid = col.models.id_for_name("AnkiMarkdown")
    assert mid
    action.trigger()
    wait(220)
    assert col.models.id_for_name("AnkiMarkdown") == mid
    assert not col.find_notes("")
    print("Manual note type creation OK")

    add = aqt.dialogs.open("AddCards", mw)
    add.set_note_type(mid)
    add.resize(850, 940)
    wait(900)
    add.activateWindow()
    web = add.editor.web
    web.setFocus()
    wait(220)

    def js(code):
        results = []
        web.evalWithCallback(code, results.append)
        for _ in range(140):
            wait(20)
            if results:
                return results[0]
        raise AssertionError("JavaScript timeout")

    def key(code, mods=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(web.focusProxy(), code, mods)
        wait(170)

    def type_text(value):
        import json

        js(
            "area.focus();area.select();document.execCommand('insertText',false,"
            + json.dumps(value)
            + ")"
        )
        wait(160)

    assert js("document.querySelectorAll('.workspace-md-toggle').length") == 4
    js(
        "var area=document.querySelector('.workspace-source textarea');document.querySelector('.workspace-md-toggle').click()"
    )
    js(
        "area.dispatchEvent(new KeyboardEvent('keydown',{bubbles:true,ctrlKey:true,altKey:true,code:'KeyM'}))"
    )
    wait(100)
    assert not js("area.offsetHeight")
    js("document.querySelector('.workspace-md-toggle').click()")
    js(
        "require('anki/NoteEditor').instances[0].fields[0].editingArea.content.set('<span style=\"color:red\">legacy</span>')"
    )
    wait(760)
    assert js("!document.querySelector('.workspace-md-warning').hidden")
    original = add.editor.note["Content"]
    type_text("**temporary**")
    js("document.querySelector('.workspace-md-warning button').click()")
    wait(240)
    assert add.editor.note["Content"] == original
    print("Toggle and exact styled-HTML restore OK")
    type_text("8. list")
    key(Qt.Key.Key_Return)
    assert js("area.value") == "8. list\n9. ", repr(js("area.value"))
    key(Qt.Key.Key_Return)
    assert js("area.value") == "8. list\n"
    type_text("```sh\n- not a list")
    key(Qt.Key.Key_Return)
    assert js("area.value").endswith("not a list\n")
    type_text("x+y")
    js(
        "area.select();[...document.querySelectorAll('.workspace-source-bar button')].find(b=>b.textContent==='代码').click()"
    )
    assert js("area.value") == "`x+y`"
    js("area.setSelectionRange(area.value.length,area.value.length)")
    image = QImage(12, 12, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.blue)
    app.clipboard().setImage(image)
    key(Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    wait(460)
    assert "![](<paste-" in js("area.value"), js("area.value")
    assert "<img " in add.editor.note["Content"]
    assert list(Path(col.media.dir()).glob("paste-*.png"))
    print("List continuation, code, image paste OK")
    value = "# 例子\n\n{{c1::\n\n```cpp\nstd::vector<int> a;\n```\n\n}}"
    type_text(value)
    js("document.querySelector('.plain-text-badge button').click()")
    wait(340)
    assert js(
        "document.querySelector('.CodeMirror').CodeMirror.getValue().includes('data-language')"
    )
    add.addButton.click()
    wait(900)
    note = col.get_note(add.history[0])
    assert Draft(note).sources["Content"] == value
    assert len(note.cards()) == 1
    from bs4 import BeautifulSoup

    answer = BeautifulSoup(note.cards()[0].answer(), "html.parser")
    assert answer.select_one("pre").get_text() == "std::vector<int> a;"
    assert not col.get_empty_cards().notes
    print("Native editor, original Markdown, HTML, C++ cloze and rendering OK")
    add.close()
    wait(600)
    mw.close()
    wait(820)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(sys.argv[1], Path(sys.argv[2]))
    else:
        build()
        with tempfile.TemporaryDirectory() as tmp:
            for phase in ("install", "restart"):
                subprocess.run(
                    [sys.executable, "-Bu", __file__, phase, tmp], check=True, timeout=32
                )
        print("OK")
