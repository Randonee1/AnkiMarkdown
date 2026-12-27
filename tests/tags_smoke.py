"""Real Anki installer, Qt pointer/keyboard, reviewer and safe-mode fallback."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from build import OUT, build

PATH = "计算机::操作系统::进程管理"
SPECIAL = """a*_"|&<>\\'"""
ATTACK = "</plaintext><script>window.tagExecuted=1</script>"
DECK = "Study * _ (A)"
LONG = "单一长标签" * 50


def run(phase, base):
    os.environ.update(
        ANKI_SINGLE_INSTANCE_KEY=f"tags-test-{os.getpid()}",
        QT_QPA_PLATFORM="offscreen",
        QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu --disable-background-networking",
        QT_QUICK_BACKEND="software",
    )
    import aqt
    from aqt.qt import QPoint, Qt
    from aqt.theme import theme_manager
    from PyQt6.QtTest import QTest

    wait = QTest.qWait
    args = ["anki", "-b", str(base), "-p", "test"]
    if phase == "safe":
        args.append("--safemode")
    app = aqt._run(argv=args, exec=False)
    wait(1300)
    mw, col = aqt.mw, aqt.mw.col
    assert theme_manager.night_mode == (os.getenv("ANKIMARKDOWN_TEST_THEME", "DARK") == "DARK")
    assert not mw.pm.sync_auth() and not mw.pm.auto_syncing_enabled()
    assert not {"1739176371", "1423933177"} & sys.modules.keys()
    delay = app.doubleClickInterval()

    def js(web, expression):
        results = []
        web.evalWithCallback(expression, results.append)
        for _ in range(180):
            wait(15)
            if results:
                return results[0]
        raise AssertionError("timed out")

    def point(web, expr):
        rect = js(web, f"Array.from({expr}.getClientRects(),r=>[r.x+r.width/2,r.y+r.height/2])")
        assert rect
        return QPoint(*(round(v * web.zoomFactor()) for v in rect[0]))

    def mouse(web, expr, *, right=False, double=False):
        web.window().activateWindow()
        web.setFocus()
        wait(65)
        pos = point(web, expr)
        button = Qt.MouseButton.RightButton if right else Qt.MouseButton.LeftButton
        QTest.mouseClick(web.focusProxy(), button, pos=pos)
        if double:
            wait(60)
            QTest.mouseClick(web.focusProxy(), button, pos=pos)
        wait(70)

    def keyboard(web, expr, key, mods=Qt.KeyboardModifier.NoModifier):
        web.window().activateWindow()
        web.setFocus()
        wait(100)
        js(web, expr + ".focus()")
        wait(160)
        assert js(web, "document.activeElement===" + expr)
        QTest.keyClick(web.focusProxy(), key, mods)
        wait(80)

    def section(index, path=PATH):
        return (
            "Array.from(document.querySelectorAll('.tags kbd')).find(k=>k.dataset.tag==="
            + json.dumps(path)
            + f").querySelectorAll('[data-pos]')[{index}]"
        )

    root, mid, leaf = map(section, range(3))
    row = "document.querySelector('.md-sheet > .tags')"
    if phase != "active":
        if phase == "safe":
            assert "ankimarkdown" not in sys.modules and mw.safeMode
        else:
            assert mw.addonManager.getConfig("ankimarkdown")["clickable_tags"] is False
        col.decks.select(col.decks.id("Test filter"))
        mw.moveToState("review")
        wait(1300)
        reviewer = mw.reviewer
        web = reviewer.web
        assert reviewer.state == "question"
        assert js(web, "!window.tagExecuted && !document.querySelector('.tags [role=button]')")
        if phase == "safe":
            assert set(js(web, row + ".textContent").split()) == {PATH, SPECIAL, ATTACK, LONG}
        else:
            assert js(web, leaf + ".textContent") == "进程管理"
        mouse(web, row + ".querySelector('a')", double=True)
        wait(delay + 250)
        assert reviewer.state == "question" and not aqt.dialogs.getInstance("Browser")
        reviewer._showAnswer()
        wait(650)
        assert js(web, "!window.tagExecuted && !!document.querySelector('.ref a[data-anki-ref]')")
        assert js(web, row + ".textContent.includes('计算机')")
        print("PASS", phase, "readable tags, inert script, unchanged question and readable link")
        mw.close()
        wait(800)
        return

    from ankimarkdown import navigation
    from ankimarkdown.engine import Draft

    assert Path(navigation.__file__).parent == base / "addons21" / "ankimarkdown"
    next(a for a in mw.form.menuTools.actions() if a.text().startswith("AnkiMarkdown")).trigger()
    wait(650)
    model = col.models.by_name("AnkiMarkdown")
    assert model and "{{Tags}}" in model["tmpls"][0]["qfmt"]

    def add(tags, deck, question="Sample", ref=""):
        note = col.new_note(model)
        d = Draft(note)
        d.change("Content", question)
        if ref:
            d.change("Reference", ref)
        note.tags = tags
        col.add_note(note, col.decks.id(deck))
        return note

    target = add([], "Other", "{{c1::first}} {{c3::third}}")
    first, last = sorted(target.cards(), key=lambda c: c.ord)
    origin = add(
        [PATH, SPECIAL, ATTACK, LONG],
        DECK,
        f"[note](anki://note/{target.id}) and [web](https://example.invalid) and `{PATH}`",
        f"[specific](anki://card/{last.id})",
    )
    cid = origin.card_ids()[0]
    same = add([PATH], DECK).card_ids()[0]
    child = add([PATH + "::子"], DECK + "::Child").card_ids()[0]
    other = add([PATH], "Study X Z (A)").card_ids()[0]
    outside = add(["计算机::网络"], "Other").card_ids()[0]
    sibling = add(["计算机::操作系统::内存"], DECK).card_ids()[0]
    local = {cid, same, child}
    full = local | {other}
    filtered = col.sched.get_or_create_filtered_deck(0)
    filtered.name = "Test filter"
    filtered.config.search_terms[0].search = f"cid:{cid}"
    del filtered.config.search_terms[1:]
    did = col.sched.add_or_update_filtered_deck(filtered).id
    assert col.get_card(cid).odid == col.decks.id(DECK)
    selection = f"cid:{cid}"
    browser = aqt.dialogs.open("Browser", mw, search=(selection,))
    browser.resize(1250, 880)
    wait(1050)
    browser.onTogglePreview()
    wait(930)
    p = browser._previewer
    p.resize(610, 760)
    if p._state == "answer":
        p._on_show_both_sides(False)
    wait(650)
    v = p._web

    def source():
        browser.search_for_terms(selection)
        wait(770)
        assert browser.card.id == cid
        if p._state == "answer":
            p._prev.click()
            wait(510)
        assert p._state == "question"
        calls.reset_mock()

    def results(expected):
        wait(delay + 660)
        assert calls.call_count == 1, calls.call_args_list
        b = aqt.dialogs.getInstance("Browser")
        assert not b.table.is_notes_mode()
        assert set(b.table._model._items) == set(col.find_cards(b.current_search())) == expected
        print("PASS query", b.current_search(), len(expected), "IDs")

    assert js(v, "!window.tagExecuted && document.querySelectorAll('.tags kbd').length===4")
    assert js(
        v,
        "document.querySelector('.md-sheet').scrollWidth<=document.querySelector('.md-sheet').clientWidth+1",
    )
    zh = os.environ.get("ANKIMARKDOWN_TEST_LANG", "en_US").startswith("zh")
    assert js(v, mid + ".title").startswith(PATH)
    assert ("双击" if zh else "Double-click") in js(v, mid + ".title")
    assert js(v, mid + ".getAttribute('aria-label')").startswith("搜索标签" if zh else "Search tag")
    assert js(v, "document.querySelector('.text a[href^=https]').getAttribute('href')").startswith(
        "https://example.invalid"
    )
    assert js(v, "document.querySelector('.text code').textContent") == PATH
    with patch.object(navigation, "browse", wraps=navigation.browse) as calls:
        js(v, "document.querySelector('.text code').click()")
        js(v, "pycmd('md-tags:all:0:0:q:0:0');pycmd('md-tags:deck:tag:injected')")
        js(
            v,
            "document.querySelector('.text a[href^=https]').addEventListener('click', e=>{window.realWebLink=!e.defaultPrevented; e.preventDefault()});document.querySelector('.text a[href^=https]').click()",
        )
        assert js(v, "window.realWebLink")
        mouse(v, mid, right=True)
        wait(230)
        assert app.clipboard().text() == PATH and p._state == "question" and not calls.called
        print("PASS native right click, hover text, long tag and mixed content")
        mouse(v, root)
        assert not calls.called
        results(full | {outside, sibling})
        source()
        mouse(v, mid)
        results(full | {sibling})
        source()
        mouse(v, leaf, double=True)
        results(local)
        source()
        js(
            v,
            f"""(() => {{
            const a = {leaf};
            a.click(); a.click();
            a.dispatchEvent(new MouseEvent('dblclick', {{bubbles:true, detail:2}}));
        }})()""",
        )
        results(local)
        source()
        keyboard(v, mid, Qt.Key.Key_Tab)
        assert js(v, "document.activeElement===" + leaf)
        keyboard(v, leaf, Qt.Key.Key_Return)
        results(full)
        source()
        keyboard(v, mid, Qt.Key.Key_Space, Qt.KeyboardModifier.ShiftModifier)
        results(local | {sibling})
        source()
        js(v, section(0, SPECIAL) + ".click()")
        results({cid})
        source()
        js(v, leaf + ".click()")
        p._next.click()
        wait(delay + 350)
        assert not calls.called and p._state == "answer"
        js(v, leaf + ".click()")
        browser.search_for_terms(f"cid:{first.id}")
        wait(delay + 540)
        assert not calls.called and not js(v, "!!document.querySelector('.md-sheet > .tags')")
        print("PASS flip and switch cancel, no tags")
        source()
        from ankimarkdown import note_preview

        link = "document.querySelector('.text a[data-anki-ref]')"
        mouse(v, link)
        wait(920)
        window = note_preview.windows[target.id]
        assert js(
            window.web, "Array.from(document.querySelectorAll('.text .cloze'),c=>c.innerText)"
        ) == ["first", "third"]
        assert browser.card.id == cid and not calls.called
        window.close()
        wait(300)
        assert not note_preview.windows
        js(v, link + ".dispatchEvent(new MouseEvent('click',{metaKey:true,bubbles:true}))")
        results({first.id, last.id})
        source()
        p._next.click()
        wait(580)
        js(v, "document.querySelector('.ref a[data-anki-ref]').click()")
        results({last.id})
        assert browser.card.ord == 2
        p.close()
        wait(360)
        browser.close()
        wait(660)
        calls.reset_mock()

        col.decks.select(did)
        mw.moveToState("review")
        wait(1350)
        reviewer = mw.reviewer
        web = reviewer.web
        assert reviewer.card.id == cid and reviewer.state == "question"
        mouse(web, leaf, double=True)
        results(local)
        assert reviewer.state == "question"
        calls.reset_mock()
        keyboard(web, leaf, Qt.Key.Key_Space)
        results(full)
        assert reviewer.state == "question"
        calls.reset_mock()
        mw.activateWindow()
        web.setFocus()
        js(web, "document.activeElement.blur()")
        wait(150)
        assert not getattr(web, "markdown_tag_keys", None)
        js(web, mid + ".click()")
        QTest.keyClick(web.focusProxy(), Qt.Key.Key_Space)
        wait(delay + 470)
        assert reviewer.state == "answer" and not calls.called
        assert js(web, "document.querySelector('.ref > .label').textContent") == (
            "相关" if zh else "Reference"
        )
        keyboard(web, mid, Qt.Key.Key_Return)
        results(full | {sibling})
        assert reviewer.state == "answer"
        calls.reset_mock()
        mouse(web, mid, right=True)
        wait(210)
        assert app.clipboard().text() == PATH and not calls.called
        mouse(web, mid)
        results(full | {sibling})
        calls.reset_mock()
        js(web, "document.querySelector('.ref a[data-anki-ref]').click()")
        results({last.id})
        assert not col.db.scalar("select count(*) from revlog")
        print("PASS reviewer, filtered deck, activation without rating and c3")
        aqt.dialogs.getInstance("Browser").close()
        wait(650)
    config = mw.addonManager.getConfig("ankimarkdown")
    config["clickable_tags"] = False
    mw.addonManager.writeConfig("ankimarkdown", config)
    mw.close()
    wait(970)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(sys.argv[1], Path(sys.argv[2]))
    else:
        with TemporaryDirectory() as tmp:
            build(Path(tmp) / OUT.name)
            for phase in ("install", "active", "disabled", "safe"):
                script = ROOT / "tests" / "installed_smoke.py" if phase == "install" else __file__
                subprocess.run([sys.executable, "-Bu", script, phase, tmp], check=True, timeout=90)
        print("PASS tag smoke")
