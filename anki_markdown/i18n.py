"""Use Anki's interface language for UI strings, never for stored note data."""

from anki import lang


def chinese() -> bool:
    return lang.current_lang.lower().replace("_", "-").split("-", 1)[0] == "zh"


def tr(english: str, chinese_text: str) -> str:
    return chinese_text if chinese() else english
