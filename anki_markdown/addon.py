"""Entry point of the installed AnkiMarkdown package. No account changes at startup."""

import aqt
from aqt import gui_hooks
from aqt.operations.notetype import add_notetype_legacy
from aqt.qt import QAction
from aqt.utils import showInfo, tooltip

from . import native
from .engine import ADDON_MODEL, FIELDS
from .i18n import tr
from .templates import new_model


def create_type():
    mw = aqt.mw
    if not mw.col:
        return
    current = mw.col.models.by_name(ADDON_MODEL)
    if current:
        if tuple(mw.col.models.field_names(current)) == FIELDS and current["type"] == 1:
            tooltip(
                tr(
                    "AnkiMarkdown already exists. Select it in the Add window.",
                    "已存在 AnkiMarkdown，请在「添加」里选择该笔记类型。",
                ),
                parent=mw,
            )
        else:
            showInfo(
                tr(
                    "Another note type already uses this name. No changes were made.",
                    "已有其他同名笔记类型，未做修改。",
                ),
                parent=mw,
            )
        return
    add_notetype_legacy(parent=mw, notetype=new_model(mw.col)).success(
        lambda _: tooltip(
            tr(
                "AnkiMarkdown created. Select it in the Add window.",
                "已创建 AnkiMarkdown，请在「添加」里选择该笔记类型。",
            ),
            parent=mw,
        )
    ).run_in_background()


def setup_menu():
    mw = aqt.mw
    action = QAction(tr("AnkiMarkdown · Create Note Type", "AnkiMarkdown · 创建笔记类型"), mw)
    action.triggered.connect(create_type)
    mw.form.menuTools.addAction(action)


native.install(lambda: aqt.mw.addonManager.getConfig(__name__))
gui_hooks.main_window_did_init.append(setup_menu)
