import re
from config import settings

ED_PATTERNS = [
    r"боюсь (есть|еды|набрать|поправиться)",
    r"не заслужил[а]?",
    r"очистил(ся|ась)",
    r"вызвал[а]? рвот",
    r"голода(ю|ть) (специально|нарочно)",
    r"ненавижу своё тело",
    r"считать каждую крошку",
]

def detect_ed_signals(text: str) -> bool:
    return any(re.search(p, text.lower()) for p in ED_PATTERNS)

def validate_weight(value: float) -> tuple[bool, str]:
    if value < 40:
        return False, "Вес ниже 40 кг — проверь, пожалуйста, единицы измерения."
    if value > 300:
        return False, "Вес выше 300 кг — проверь, пожалуйста, единицы измерения."
    return True, ""

def safe_ed_response() -> str:
    return (
        "Слышу тебя. Это важнее, чем калории. Пожалуйста, поговори с профильным "
        "специалистом — я не заменю его. Я рядом, когда захочешь просто писать. "
        "Цели по весу пока откладываем."
    )