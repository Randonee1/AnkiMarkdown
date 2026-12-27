"""Install using Anki's installer, restart and exercise the package in a temporary profile."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from format_cases import CASES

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
    from aqt.qt import QEvent, QImage, QMouseEvent, QPoint, Qt
    from aqt.theme import Theme
    from PyQt6.QtTest import QTest

    wait = QTest.qWait
    if phase == "install":
        pm = ProfileManager(base)
        pm.setupMeta()
        pm.create("test")
        pm.load("test")
        pm.set_theme(Theme[os.environ.get("ANKIMARKDOWN_TEST_THEME", "DARK")])
        pm.meta.update(
            defaultLang=os.environ.get("ANKIMARKDOWN_TEST_LANG", "en_US"),
            firstRun=False,
            updates=False,
        )
        pm.profile.update(autoSync=False, syncMedia=False)
        pm.set_update_check(False)
        pm.set_check_for_addon_updates(False)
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
        result = mw.addonManager.install(str(base / OUT.name))
        print("Installer:", result)
        assert result.compatible and result.name == "AnkiMarkdown"
        mw.close()
        wait(750)
        return

    from ankimarkdown import native
    from ankimarkdown.engine import Draft, render

    assert native.HERE.resolve() == (base / "addons21" / "ankimarkdown").resolve()
    with ZipFile(base / OUT.name) as archive:
        assert not archive.testzip()
        for file in ("native.py", "native.js", "format.js", "look.js", "code.css", "card.js"):
            assert (native.HERE / file).read_bytes() == archive.read(file)
        version = json.loads(archive.read("manifest.json"))["human_version"]
    print("Installed files verified after restart", version)

    assert 'class="kt"' in render("```cpp\nint x = 123;\n```")
    for language in ("python", "javascript", "rust", "sql", "java"):
        assert "<span" in render(f"```{language}\nanswer = 42\n```")
    print("Isolated dependencies OK")
    action = next(a for a in mw.form.menuTools.actions() if a.text().startswith("AnkiMarkdown"))
    zh = os.environ.get("ANKIMARKDOWN_TEST_LANG", "en_US").startswith("zh")
    assert action.text() == (
        "AnkiMarkdown · 创建笔记类型" if zh else "AnkiMarkdown · Create Note Type"
    )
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
        js(
            "area.focus();area.select();document.execCommand('insertText',false,"
            + json.dumps(value)
            + ")"
        )
        wait(160)

    def screenshot(name):
        if folder := os.environ.get("ANKIMARKDOWN_SCREENSHOTS"):
            wait(200)
            assert add.grab().save(str(Path(folder) / f"{name}.png"))

    def mouse_move(point):
        # Deliver to the WebEngine widget directly. Other offscreen Qt windows
        # can overlap this dialog in the virtual desktop's coordinate system.
        widget = web.focusProxy()
        app.sendEvent(
            widget,
            QMouseEvent(
                QEvent.Type.MouseMove,
                point.toPointF(),
                widget.mapToGlobal(point).toPointF(),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        wait(85)

    def pointer(target, *, click=False):
        x, y, width, height = js(f"rect({target})")
        assert width and height, target
        scale = web.zoomFactor()
        point = QPoint(round((x + width / 2) * scale), round((y + height / 2) * scale))
        mouse_move(point)
        assert js(f"{target}.matches(':hover')"), (
            target,
            js(f"document.elementFromPoint({x + width / 2},{y + height / 2})?.className"),
            js("[...document.querySelectorAll(':hover')].slice(-3).map(e => e.className)"),
        )
        if click:
            QTest.mouseClick(web.focusProxy(), Qt.MouseButton.LeftButton, pos=point)
            wait(260)

    def check_hover(*targets):
        # Include neighbouring controls and the next field. Real pointer events
        # are needed to exercise Anki's global button:hover CSS.
        before = js("geometry()")
        for target in targets:
            pointer(target)
            assert js("geometry()") == before, target
        mouse_move(QPoint(10, 10))
        assert js("!field.querySelector('button:hover')")
        assert js("geometry()") == before

    assert js("document.querySelectorAll('.workspace-md-toggle').length") == 4
    js(
        """
        var field = document.querySelector('.field-container'),
            area = field.querySelector('.workspace-source textarea'),
            md = field.querySelector('.workspace-md-toggle'),
            hasActions = () => !!document.querySelector('.workspace-source-bar') ||
                [...document.querySelectorAll('.field-container button')].some(
                    b => ['挖空','代码','取消挖空'].includes(b.textContent.trim())),
            restore = field.querySelector('.workspace-md-restore'),
            rich = field.querySelector('.rich-text-input'),
            pane = field.querySelector('.plain-text-input'),
            html = field.querySelector('.plain-text-badge button'),
            cm = () => pane.querySelector('.CodeMirror'),
            rect = el => {
                const {x, y, width, height} = el.getBoundingClientRect();
                return [x,y,width,height];
            },
            geometry = () => [md, restore, html, rich, pane, area,
                document.querySelectorAll('.field-container')[1]].map(rect),
            mode = () => [!!rich.offsetHeight, !!area.offsetHeight, !!cm()?.offsetHeight];
        """
    )
    assert js("mode()") == [True, False, False]
    assert js("md.title").startswith("打开/关闭" if zh else "Toggle Markdown editor")
    assert js("restore.textContent") == ("还原 HTML" if zh else "Restore HTML")
    pointer("md", click=True)
    assert js("mode()") == [True, True, False]
    assert js("document.activeElement === area && pane.contains(area)")
    assert js("rect(pane)[1] >= rich.getBoundingClientRect().bottom")
    assert js("!area.value && !area.placeholder && !pane.innerText.trim()")
    assert js("!hasActions() && !restore.offsetHeight")
    assert js(
        "getComputedStyle(area.parentElement).backgroundColor === getComputedStyle(cm()).backgroundColor"
    )
    screenshot("empty")
    check_hover("md", "html")
    ctrl = Qt.KeyboardModifier.ControlModifier
    alt = Qt.KeyboardModifier.AltModifier
    shift = Qt.KeyboardModifier.ShiftModifier
    key(Qt.Key.Key_M, ctrl | alt)
    wait(120)
    assert js("mode()") == [True, False, False]
    pointer("md", click=True)
    example = (
        "# C++ 向量\n\n用 **动态数组** 存储一组整数。\n\n"
        "```cpp\nstd::vector<int> values{1, 2, 3};\n```\n\n"
        "如何获取元素个数？ {{c1::`values.size()`}}"
    )
    type_text(example)
    wait(320)
    js("area.setSelectionRange(0,0)")
    assert not js("hasActions()")
    check_hover("md", "html")
    assert js(
        "var ink = field.querySelector('.workspace-md-ink');"
        "ink.textContent === area.value && !!ink.querySelector('.md-cloze') && "
        "!!ink.querySelector('.md-code') && !!ink.querySelector('.md-title')"
    )
    screenshot("native-editor")
    js("area.setSelectionRange(area.value.indexOf('values'),area.value.indexOf('values')+6)")
    key(Qt.Key.Key_F, ctrl)
    js("field.querySelectorAll('.workspace-md-find input')[1].value='items'")
    screenshot("find-example")
    key(Qt.Key.Key_Escape)
    js("area.setSelectionRange(0,0)")
    position = js("rect(pane).slice(0,3)")
    pointer("html", click=True)
    assert js("mode()") == [True, False, True]
    assert js("rect(pane).slice(0,3)") == position
    assert js("cm().CodeMirror.hasFocus() && cm().CodeMirror.getValue().includes('<strong>')")
    screenshot("native-html")
    key(Qt.Key.Key_M, ctrl | alt)
    assert js("mode()") == [True, True, False]
    assert js("area.value") == example
    key(Qt.Key.Key_X, ctrl | shift)
    assert js("mode()") == [True, False, True]
    pointer("html", click=True)
    assert js("mode()") == [True, False, False]
    pointer("md", click=True)
    pointer("md", click=True)
    assert js("mode()") == [True, False, False]
    pointer("md", click=True)
    assert js("area.value") == example
    # Another field can be in HTML mode independently. Switching an empty
    # field or deleting a source should never insert text into either view.
    js(
        """
        var extra = document.querySelectorAll('.field-container')[1],
            extraMD = extra.querySelector('.workspace-md-toggle'),
            extraHTML = extra.querySelector('.plain-text-badge button');
        extraMD.click();
        """
    )
    wait(250)
    assert js("extra.querySelector('.workspace-source textarea').offsetHeight")
    assert js("mode()") == [True, True, False]
    js("extraHTML.click()")
    wait(200)
    assert js("extra.querySelector('.CodeMirror').offsetHeight")
    assert not js("extra.querySelector('.workspace-source textarea').offsetHeight")
    assert js("mode()") == [True, True, False]
    js("extraHTML.click()")
    wait(220)  # Anki asynchronously refocuses Extra after closing its HTML editor.
    js("area.focus(); area.select()")
    assert js("document.activeElement === area && area.selectionEnd === area.value.length")
    key(Qt.Key.Key_Backspace)
    assert js("!area.value && !pane.innerText.trim() && !hasActions()")
    assert not add.editor.note["Content"]
    print("Empty state, per-field source switching, keyboard, focus and hover geometry OK")
    js(
        "require('anki/NoteEditor').instances[0].fields[0].editingArea.content.set('<span style=\"color:red\">legacy</span>')"
    )
    wait(760)
    assert js("!document.querySelector('.workspace-md-warning').hidden")
    original = add.editor.note["Content"]
    type_text("**temporary**")
    check_hover("restore")
    pointer("restore", click=True)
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
    type_text("甲和乙")
    js("area.setSelectionRange(0, 1)")
    key(Qt.Key.Key_C, ctrl | shift)
    assert js("area.value") == "{{c1::甲}}和乙"
    js("area.setSelectionRange(area.value.length - 1, area.value.length)")
    key(Qt.Key.Key_C, ctrl | alt | shift)
    assert js("area.value") == "{{c1::甲}}和{{c1::乙}}"
    assert not js("hasActions()")
    key(Qt.Key.Key_U, ctrl | alt)
    assert js("area.value") == "甲和乙"
    key(Qt.Key.Key_Z, ctrl)
    assert js("area.value") == "{{c1::甲}}和{{c1::乙}}"
    type_text("a\nb")
    js("area.select()")
    key(Qt.Key.Key_K, ctrl | shift)
    assert js("[area.value,area.selectionStart]") == ["```\na\nb\n```", 3]
    print("Button-free cloze, shared numbering, uncloze and undo OK")

    # "|" is the caret, «» enclose the selection.
    def state():
        value, start, stop = js("[area.value,area.selectionStart,area.selectionEnd]")
        if start == stop:
            return value[:start] + "|" + value[start:]
        return value[:start] + "«" + value[start:stop] + "»" + value[stop:]

    def put(text):
        start = min(text.find(c) for c in "|«" if c in text)
        plain = text.replace("|", "").replace("«", "")
        stop = plain.find("»") if "»" in plain else start
        type_text(plain.replace("»", ""))
        js(f"area.setSelectionRange({start},{stop})")

    K, plain = Qt.Key, Qt.KeyboardModifier.NoModifier
    for name, mods, before, after in [
        (K.Key_B, ctrl, "甲«乙»", "甲**«乙»**"),
        (K.Key_I, ctrl, "甲«乙»", "甲*«乙»*"),
        (K.Key_U, ctrl, "甲«乙»", "甲<u>«乙»</u>"),
        (K.Key_Percent, alt | shift, "甲«乙»", "甲~~«乙»~~"),
        (K.Key_Slash, ctrl, "调用«sort()»", "调用`«sort()»`"),
        (K.Key_AsciiTilde, ctrl | shift, "`«sort()»`", "«sort()»"),
        (K.Key_K, ctrl, "看«说明»", "看[说明](|)"),
        (K.Key_1, ctrl, "标题|", "# 标题|"),
        (K.Key_3, ctrl, "# 标题|", "### 标题|"),
        (K.Key_0, ctrl, "### 标题|", "标题|"),
        (K.Key_BraceLeft, ctrl | shift, "«甲\n乙»", "«1. 甲\n2. 乙»"),
        (K.Key_BraceRight, ctrl | shift, "«1. 甲\n2. 乙»", "«- 甲\n- 乙»"),
        (K.Key_Greater, ctrl | shift, "甲|", "> 甲|"),
        (K.Key_M, ctrl | shift, "«x^2»", "$$\n«x^2»\n$$"),
        (K.Key_Asterisk, shift, "«乙»", "*«乙»*"),
        (K.Key_Dollar, shift, "«x»", "$«x»$"),
        (K.Key_Tab, plain, "1. 甲\n2. 乙|", "1. 甲\n   1. 乙|"),
        (K.Key_Backtab, shift, "- 甲\n  - 乙|", "- 甲\n- 乙|"),
        (K.Key_Return, plain, "- 甲\n  - |", "- 甲\n- |"),
    ]:
        put(before)
        key(name, mods)
        assert state() == after, (before, after, state())
        if before != after:
            key(Qt.Key.Key_Z, ctrl)
            assert js("area.value") == before.translate({ord(c): None for c in "|«»"}), before
    put("看«说明»")
    app.clipboard().setText("https://example.com/a")
    key(Qt.Key.Key_V, ctrl)
    assert state() == "看[说明](https://example.com/a)|", state()
    # The remaining cases need no keyboard.
    source = (ROOT / "anki_markdown" / "format.js").read_text()
    wrong = js(
        "(cases => { const f = ("
        + source
        + """)();
            const read = s => {
                const a = s.search(/[|«]/), t = s.replace(/[|«]/, ""), b = t.indexOf("»");
                return [t.replace("»", ""), a, b < 0 ? a : b];
            };
            const use = (name, s) => {
                const [t, a, b] = read(s);
                const e = name === "tab" || name === "untab" ? f.indentList(t, a, b, name === "untab") :
                    name.startsWith("paste ") ? f.link(t, a, b, name.slice(6)) : f.run(name, t, a, b);
                if (!e) return null;
                const out = t.slice(0, e.from) + e.text + t.slice(e.to);
                return e.start === e.stop ? out.slice(0, e.start) + "|" + out.slice(e.start) :
                    out.slice(0, e.start) + "«" + out.slice(e.start, e.stop) + "»" + out.slice(e.stop);
            };
            return cases.map(([name, from, to, again]) => {
                const once = use(name, from);
                const good = once === to && (again === undefined || use(name, once) === again);
                return good ? null : [name, from, once];
            }).filter(Boolean);
        })("""
        + json.dumps(CASES)
        + ")"
    )
    assert not wrong, wrong
    print(f"Formatting shortcuts, undo, link paste and {len(CASES)} cases OK")
    type_text("🍏 {{c1::甲}} 和 {{c3::乙::旧}}")
    js("area.setSelectionRange(area.value.indexOf('乙'),area.value.indexOf('乙'))")
    key(Qt.Key.Key_H, ctrl | shift)
    assert js("document.activeElement.value") == "旧"
    js("document.activeElement.value='新'")
    key(Qt.Key.Key_Return)
    assert js("area.value.endsWith('乙::新}}')"), js("area.value")
    js("area.select()")
    key(Qt.Key.Key_G, ctrl | shift)
    assert js("area.value") == "🍏 {{c1::甲}} 和 {{c1::乙::新}}", js("area.value")
    js("area.setSelectionRange(area.value.indexOf('乙'),area.value.indexOf('乙')+1)")
    key(Qt.Key.Key_U, ctrl | shift)
    assert js("area.value") == "🍏 {{c1::甲}} 和 乙", js("area.value")
    key(Qt.Key.Key_Z, ctrl)
    assert js("area.value.endsWith('乙::新}}')")
    type_text("{{c1::漏掉结尾")
    wait(500)
    assert ("未闭合" if zh else "Unclosed") in js("pane.innerText")
    type_text("![](missing-picture.jpg)")
    wait(500)
    assert ("找不到本地图片" if zh else "Local image not found") in js("pane.innerText")
    from bs4 import BeautifulSoup

    def verify_cloze(expected):
        card = add.editor.note.ephemeral_card()
        front, back = (
            BeautifulSoup(side, "html.parser") for side in (card.question(), card.answer())
        )
        assert front.select_one(".cloze").get_text() == "[...]", str(front)[:300]
        assert back.select_one(".cloze").get_text().strip() == expected, back.get_text()

    put(r"$y=«\sqrt{x}»+5$")
    key(K.Key_C, ctrl | shift)
    assert js("area.value") == r"$y={{c1::\sqrt{x} }}+5$"
    wait(320)
    assert chr(96) not in add.editor.note["Content"]
    assert r"\sqrt{x}" in add.editor.note.ephemeral_card().answer()
    screenshot("math-selection")
    key(K.Key_Z, ctrl)
    assert js("area.value") == r"$y=\sqrt{x}+5$"
    print("Math selection, saved TeX and undo OK")
    type_text("std::vector<int>")
    js("area.select()")
    key(Qt.Key.Key_C, ctrl | shift)
    verify_cloze("std::vector<int>")
    block = "```cpp\nint i = 0;\nif (i) {\n  std::cout << i;\n}\n```"
    type_text(block)
    js("area.select()")
    key(Qt.Key.Key_C, ctrl | shift)
    assert js("area.value") == "{{c1::\n\n" + block + "\n\n}}"
    verify_cloze(block[7:-4])
    type_text(block)
    js("area.setSelectionRange(area.value.indexOf('if'),area.value.length-4)")
    key(Qt.Key.Key_C, ctrl | shift)
    verify_cloze("if (i) {\n  std::cout << i;\n}")
    key(Qt.Key.Key_U, ctrl | alt)
    assert js("area.value") == block
    print("Hint, grouping, local deletion, checks and C++ selections OK")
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
    type_text("alpha")
    js("area.select()")
    key(Qt.Key.Key_QuoteLeft)
    assert js("area.value") == "`alpha`", js("area.value")
    key(Qt.Key.Key_Z, ctrl)
    assert js("area.value") == "alpha"
    key(Qt.Key.Key_Y, ctrl)
    assert js("area.value") == "`alpha`", js("area.value")
    js("area.select()")
    key(Qt.Key.Key_Backspace)
    key(Qt.Key.Key_BracketLeft)
    assert js("[area.value,area.selectionStart]") == ["[]", 1]
    key(Qt.Key.Key_Backspace)
    assert js("!area.value")
    for _ in range(3):
        key(Qt.Key.Key_QuoteLeft)
    assert js("[area.value,area.selectionStart]") == ["```\n\n```", 3]
    key(Qt.Key.Key_Return)
    assert js("area.selectionStart") == 4
    type_text("```cpp\nif (a) {}\n```")
    js("area.setSelectionRange(area.value.indexOf('}'),area.value.indexOf('}'))")
    key(Qt.Key.Key_Return)
    assert js("area.value") == "```cpp\nif (a) {\n    \n}\n```", js("area.value")
    type_text("```cpp\none\ntwo\n```")
    js("area.setSelectionRange(7,14)")
    key(Qt.Key.Key_Tab)
    assert js("area.value") == "```cpp\n    one\n    two\n```", js("area.value")
    key(Qt.Key.Key_Backtab, shift)
    assert js("area.value") == "```cpp\none\ntwo\n```", js("area.value")
    js("area.setSelectionRange(7,10)")
    key(Qt.Key.Key_Tab)
    assert js("area.value") == "```cpp\n    one\ntwo\n```", js("area.value")
    key(Qt.Key.Key_Z, ctrl)
    assert js("area.value") == "```cpp\none\ntwo\n```"
    key(Qt.Key.Key_Z, ctrl | shift)
    assert js("area.value") == "```cpp\n    one\ntwo\n```"
    print("Highlight, code fence, backticks, pairing, indentation and redo OK")
    type_text(("# 测试换行\n" + "文字`字`hello🍎" * 20 + "\n") * 9)
    js("area.scrollTop=265")
    wait(90)
    assert js("Math.abs(ink.scrollHeight-area.scrollHeight)<2 && ink.scrollTop===area.scrollTop"), (
        js("[ink.scrollHeight,area.scrollHeight,ink.scrollTop,area.scrollTop]")
    )
    js("area.dispatchEvent(new CompositionEvent('compositionstart'))")
    assert js("!ink.offsetHeight")
    js("area.dispatchEvent(new CompositionEvent('compositionend'))")
    assert js("!!ink.offsetHeight")
    type_text("苹 🍎 苹")
    js("area.setSelectionRange(0,1)")
    key(Qt.Key.Key_F, ctrl)
    assert js("document.activeElement.placeholder") == ("查找" if zh else "Find")
    assert js("document.activeElement.value") == "苹", js(
        "document.activeElement.outerHTML.slice(0,120)"
    )
    key(Qt.Key.Key_Return)
    assert js("area.selectionStart") == 5
    js("var sub=field.querySelectorAll('.workspace-md-find input')[1];sub.focus();sub.value='苹果'")
    screenshot("find")
    key(Qt.Key.Key_Return)
    assert js("area.value") == "苹 🍎 苹果", js("area.value")
    key(Qt.Key.Key_Escape)
    assert js("document.activeElement===area && !field.querySelector('.workspace-md-find')")
    key(Qt.Key.Key_Z, ctrl)
    assert js("area.value") == "苹 🍎 苹"
    js("area.setSelectionRange(0,1)")
    key(Qt.Key.Key_F, ctrl)
    js("sub=field.querySelectorAll('.workspace-md-find input')[1];sub.focus();sub.value='梨'")
    key(Qt.Key.Key_Return, shift)
    assert js("area.value") == "梨 🍎 梨", js("area.value")
    assert not add.history
    key(Qt.Key.Key_Escape)
    key(Qt.Key.Key_Z, ctrl)
    assert js("area.value") == "苹 🍎 苹"
    print("Scroll, composition events, field search, replace and single-step undo OK")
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
    # Rich text uses the card's CSS without leaving a trace in the note.
    editable = (
        "document.querySelector('.rich-text-editable').shadowRoot.querySelector('anki-editable')"
    )
    assert js(f"getComputedStyle({editable}).fontSize") == "19px"
    assert "sheet" not in "".join(note.fields)
    answer = BeautifulSoup(note.cards()[0].answer(), "html.parser")
    assert answer.select_one("pre").get_text() == "std::vector<int> a;"
    assert not col.get_empty_cards().notes
    print("Native editor, original Markdown, HTML, C++ cloze and rendering OK")
    add.close()
    wait(600)
    # Exercise Qt's Browser shortcuts, not just a standalone WebView.
    QTest.keyClick(mw, Qt.Key.Key_F15)
    grouped = col.new_note(col.models.get(mid))
    Draft(grouped).change("Content", "{{c1::甲}} 和 {{c2::乙}}")
    col.add_note(grouped, 1)
    cards = grouped.card_ids()
    browser = aqt.dialogs.open("Browser", mw, search=(f"nid:{grouped.id}",))
    browser.resize(1350, 890)
    wait(1050)
    web = browser.editor.web
    browser.activateWindow()
    web.setFocus()
    js("document.querySelector('.workspace-md-toggle').click()")
    wait(280)
    js("var src=document.querySelector('.workspace-source textarea');src.focus();src.select()")
    wait(100)
    key(Qt.Key.Key_F, ctrl)
    assert js("!!document.querySelector('.workspace-md-find')")
    key(Qt.Key.Key_Escape)
    assert js("document.activeElement===src")
    js("src.select()")
    key(Qt.Key.Key_G, ctrl | shift)
    wait(860)
    assert js("src.value") == "{{c1::甲}} 和 {{c1::乙}}"
    assert ("c2 可能留下空卡" if zh else "c2 may leave empty cards") in js(
        "document.querySelector('.workspace-source').innerText"
    )
    saved = col.get_note(grouped.id)
    assert Draft(saved).sources["Content"] == js("src.value")
    assert saved.card_ids() == cards
    if folder := os.environ.get("ANKIMARKDOWN_SCREENSHOTS"):
        assert web.grab().save(str(Path(folder) / "browser-check.png"))
    # The browser uses these keys for flags, marking and the note type.
    js("src.focus();src.setSelectionRange(0,0)")
    wait(100)
    key(Qt.Key.Key_2, ctrl)
    assert js("src.value").startswith("## {{c1::甲}}")
    key(Qt.Key.Key_2, ctrl)
    key(Qt.Key.Key_K, ctrl)
    assert js("src.value").startswith("[](){{c1::甲}}")
    key(Qt.Key.Key_Z, ctrl)
    key(Qt.Key.Key_M, ctrl | shift)
    assert js("src.value").startswith("$$\n\n$$\n\n{{c1::甲}}")
    key(Qt.Key.Key_Z, ctrl)
    wait(860)
    saved = col.get_note(grouped.id)
    assert Draft(saved).sources["Content"] == "{{c1::甲}} 和 {{c1::乙}}"
    assert not saved.tags and {card.user_flag() for card in saved.cards()} == {0}
    browser.close()
    wait(700)
    print("Browser shortcuts, empty card diagnostic, card IDs and auto-save OK")
    from anki.collection import Config

    # Run the portable template too, with no external _card.js installed.
    math = col.new_note(col.models.get(mid))
    Draft(math).change(
        "Content", r"$C \approx {{c1::6}}NT$ $\text{ is {{c1::iid}}}$ {{c1::$$x^2$$}}"
    )
    col.add_note(math, 1)
    col.set_config_bool(Config.Bool.PREVIEW_BOTH_SIDES, False)
    browser = aqt.dialogs.open("Browser", mw, search=(f"nid:{math.id}",))
    wait(850)
    browser.onTogglePreview()
    preview = browser._previewer
    web = preview._web
    wait(1050)
    measure = """Array.from(document.querySelectorAll('mjx-math .md-gap,mjx-math.md-whole'),g=>{
        const glyph=g.querySelector('mjx-c,mjx-utext'), line=getComputedStyle(g,'::after');
        return [g.getBoundingClientRect().width,parseFloat(line.width),line.visibility,
          getComputedStyle(glyph).visibility,getComputedStyle(glyph).color,
          getComputedStyle(glyph).fontWeight];
    })"""
    front = js(measure)
    assert len(front) == 3, front
    assert all(
        w > 0 and abs(w - line) < 0.1 and vis == "visible" and ink == "hidden"
        for w, line, vis, ink, *_ in front
    ), front
    preview._next.click()
    wait(600)
    back = js(measure)
    assert len(back) == 3, back
    for a, b in zip(front, back, strict=True):
        assert abs(a[0] - b[0]) < 0.1 and b[3] == "visible" and b[5] == "650", (a, b)
    assert js("!document.querySelector('mjx-merror,[data-invalid]')")
    preview._prev.click()
    wait(600)
    assert js(measure) == front
    browser.close()
    wait(500)
    print("Cold and warm MathJax preview, whole display, text and local glyphs OK")
    mw.close()
    wait(820)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(sys.argv[1], Path(sys.argv[2]))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp) / OUT.name)
            for phase in ("install", "restart"):
                subprocess.run(
                    [sys.executable, "-Bu", __file__, phase, tmp], check=True, timeout=85
                )
        print("OK")
