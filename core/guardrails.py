import json
import re
from pathlib import Path

from config import settings


def _load_patterns() -> list[str]:
    path = Path(settings.ED_PATTERNS_PATH)
    if not path.exists():
        raise FileNotFoundError(
            f"ED patterns file not found: {path}. "
            "Создай data/ed_patterns.json — это критично для безопасности."
        )
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


ED_PATTERNS = _load_patterns()


def detect_ed_signals(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in ED_PATTERNS)


def validate_weight(value: float) -> tuple[bool, str]:
    if value < settings.MIN_VALID_WEIGHT_KG:
        return False, (
            f"Вес ниже {settings.MIN_VALID_WEIGHT_KG:.0f} кг — "
            "проверь, пожалуйста, единицы измерения."
        )
    if value > settings.MAX_VALID_WEIGHT_KG:
        return False, (
            f"Вес выше {settings.MAX_VALID_WEIGHT_KG:.0f} кг — "
            "проверь, пожалуйста, единицы измерения."
        )
    return True, ""


def safe_ed_response() -> str:
    return (
        "Слышу тебя. Это важнее, чем калории. Пожалуйста, поговори с профильным "
        "специалистом — я не заменю его. Я рядом, когда захочешь просто писать. "
        "Цели по весу пока откладываем."
    )