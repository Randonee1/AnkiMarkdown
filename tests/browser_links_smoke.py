"""Exercise Anki's real table context menu and clipboard with the installed add-on."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def check(browser, single, multi, *, screenshot=None):
    """Use a one-card note and a multi-cloze note in an isolated browser."""
    from ankimarkdown.navigation import copy_text
    from aqt.qt import (
        QApplication,
        QContextMenuEvent,
        QDialogButtonBox,
        QInputDialog,
        QListView,
        QMenu,
        QPoint,
        Qt,
        QTimer,
    )
    from PyQt6.QtTest import QTest

    app = QApplication.instance()
    wait = QTest.qWait
    left = Qt.MouseButton.LeftButton
    view = browser.form.tableView
    viewport = view.viewport()
    clipboard = app.clipboard()
    zh = os.environ.get("ANKIMARKDOWN_TEST_LANG", "en_US").startswith("zh")
    labels = ["复制笔记链接", "复制卡片链接"] if zh else ["Copy Note Link", "Copy Card Link"]
    card_name = "卡片" if zh else "Card"
    first, *middle, last = sorted(multi.cards(), key=lambda c: c.ord)
    (only,) = single.cards()
    assert first.id != last.id and not browser.table.is_notes_mode()
    assert app.platformName() == "offscreen"
    untouched = "unchanged clipboard"

    def point(card):
        if card is None:
            pos = QPoint(10, viewport.height() - 5)
            assert not view.indexAt(pos).isValid()
            return pos
        row = view.model().get_card_row(card.id)
        return view.visualRect(view.model().index(row, 0)).center()

    def popup(card, command=None, *, choose=None, switch=None):
        clipboard.setText(untouched)
        calls = []
        errors = []

        def later(operation):
            def interact():
                try:
                    operation()
                except Exception as exc:  # noqa: BLE001 - re-raised outside the Qt callback
                    errors.append(exc)
                    if widget := app.activeModalWidget() or app.activePopupWidget():
                        widget.close()

            QTimer.singleShot(50, interact)

        def pick():
            dialog = app.activeModalWidget()
            assert isinstance(dialog, QInputDialog) and dialog.isVisible()
            listing = next(v for v in dialog.findChildren(QListView) if v.isVisible())
            buttons = dialog.findChild(QDialogButtonBox)
            ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
            assert not ok.isEnabled() and clipboard.text() == untouched
            assert listing.model().rowCount() == len(multi.card_ids())
            calls.append("choose")
            if choose == "cancel":
                QTest.mouseClick(buttons.button(QDialogButtonBox.StandardButton.Cancel), left)
                return
            idx = listing.model().index(listing.model().rowCount() - 1, 0)
            assert dialog.windowTitle() == labels[1]
            assert idx.data() == f"{card_name} · c{last.ord + 1} · {last.id}"
            QTest.mouseClick(listing.viewport(), left, pos=listing.visualRect(idx).center())
            assert ok.isEnabled()
            if switch:
                browser.table.select_single_card(switch.id)
            QTest.mouseClick(ok, left)

        def click():
            menu = app.activePopupWidget()
            assert isinstance(menu, QMenu) and menu.isVisible()
            actions = menu.actions()
            links = actions[-2:]
            assert [a.text() for a in links] == labels
            assert actions[-3].isSeparator() and not actions[-4].isSeparator()
            assert all(a.menu() is None and a.isVisible() for a in links)
            assert all(a.isEnabled() == (command is not None) for a in links)
            notes_mode = browser.table.is_notes_mode()
            native = browser.form.menu_Notes if notes_mode else browser.form.menu_Cards
            expected = [a for a in native.actions() if a != browser.markdown_links.menuAction()]
            assert actions[: len(expected)] == expected
            for part in [menu, *(a.menu() for a in actions if a.menu())]:
                assert browser.markdown_links.menuAction() not in part.actions()
                assert [a.text() for a in part.actions() if a.text() in labels] == (
                    labels if part is menu else []
                )
            calls.append("menu")
            if command is None:
                QTest.keyClick(menu, Qt.Key.Key_Escape)
                return
            if screenshot and command == 0 and card.nid == multi.id:
                path = Path(screenshot)
                if notes_mode:
                    path = path.with_stem(path.stem + "-notes")
                assert menu.grab().save(str(path))
            if switch and not choose:
                browser.table.select_single_card(switch.id)
            if choose:
                later(pick)
            QTest.mouseClick(menu, left, pos=menu.actionGeometry(links[command]).center())

        pos = point(card)
        QTest.mouseClick(viewport, Qt.MouseButton.RightButton, pos=pos)
        # Offscreen Qt does not synthesize the platform's context event.
        later(click)
        app.sendEvent(
            viewport,
            QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pos, viewport.mapToGlobal(pos)),
        )
        wait(100)
        if errors:
            raise errors[0]
        assert calls == (["menu", "choose"] if choose else ["menu"])
        assert browser.form.menu_Notes.actions().count(browser.markdown_links.menuAction()) == 1
        if command is None or switch or choose == "cancel":
            assert clipboard.text() == untouched
        else:
            target = last if choose else card
            expected = copy_text(card.note(), target if command else None)
            assert clipboard.text() == expected
            kind, ident = ("card", target.id) if command else ("note", card.nid)
            assert clipboard.text().endswith(f"](anki://{kind}/{ident})")
        return clipboard.text()

    def invalid(a, b):
        QTest.mouseClick(viewport, left, pos=point(a))
        QTest.mouseClick(viewport, left, Qt.KeyboardModifier.ControlModifier, point(b))
        assert browser.table.len_selection() == 2
        popup(b)
        popup(None)

    invalid(first, last)
    for card in (first, *middle):
        assert f" · c{card.ord + 1}]" in popup(card, 1)
    popup(last, 0)
    link = popup(last, 1)
    assert f" · c{last.ord + 1}]" in link
    popup(last, 1, switch=first)
    assert popup(only, 0).startswith("[笔记 " if zh else "[Note ")
    assert popup(only, 1).startswith("[卡片 " if zh else "[Card ")
    assert popup(last, 1) == link
    top = browser.markdown_links
    top.aboutToShow.emit()
    assert top.defaultAction().text() == (
        "复制笔记链接（默认）" if zh else "Copy Note Link (default)"
    )
    assert top.actions()[-1].text().startswith("当前卡片" if zh else "Current Card")
    top.actions()[2].trigger()
    assert clipboard.text() == copy_text(multi, first)
    print("PASS card mode, sibling IDs, repeated menus, row changes, top bar, empty and multi")
    browser.form.action_toggle_mode.trigger()
    wait(850)
    assert browser.table.is_notes_mode()
    invalid(only, first)
    popup(only, 1)
    popup(first, 0)
    popup(first, 1, choose="cancel")
    popup(first, 1, choose="last", switch=only)
    assert popup(first, 1, choose="last") == link
    print("PASS notes mode, single card, explicit chooser, cancellation and stale selection")
    return link


def run(base):
    os.environ.update(
        ANKI_SINGLE_INSTANCE_KEY=f"links-test-{os.getpid()}",
        QT_QPA_PLATFORM="offscreen",
        QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu --disable-background-networking",
        QT_QUICK_BACKEND="software",
    )
    import aqt
    from PyQt6.QtTest import QTest

    app = aqt._run(argv=["anki", "-b", str(base), "-p", "test"], exec=False)
    QTest.qWait(1250)
    from ankimarkdown.engine import Draft

    mw = aqt.mw
    next(a for a in mw.form.menuTools.actions() if a.text().startswith("AnkiMarkdown")).trigger()
    QTest.qWait(650)
    model = mw.col.models.by_name("AnkiMarkdown")

    def add(text):
        note = mw.col.new_note(model)
        Draft(note).change("Content", text)
        mw.col.add_note(note, 1)
        return note

    single = add("No title")
    multi = add("# Topic [A] & B\n\n{{c1::first}} {{c3::third}}")
    browser = aqt.dialogs.open("Browser", mw, search=(f"nid:{single.id},{multi.id}",))
    browser.resize(1250, 880)
    QTest.qWait(1050)
    assert check(browser, single, multi).startswith(r"[Topic \[A\] & B · c3]")
    browser.close()
    QTest.qWait(600)
    mw.close()
    QTest.qWait(900)
    assert app


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(Path(sys.argv[1]))
    else:
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root))
        from build import OUT, build

        with TemporaryDirectory() as tmp:
            build(Path(tmp) / OUT.name)
            for args in ([root / "tests" / "installed_smoke.py", "install"], [__file__]):
                subprocess.run([sys.executable, "-Bu", *args, tmp], check=True, timeout=45)
        print("PASS installed browser links")
