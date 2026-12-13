import re

from core.time_utils import now_time_str, today_str


def parse_message(text: str, default_slot: str | None = None) -> dict:
    """Возвращает структуру: type/date/time/weight|items|slot."""
    text = text.strip()

    date_match = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{2,4})", text)
    if date_match:
        d, m, y = date_match.groups()
        y = int(y) + 2000 if len(y) == 2 else int(y)
        date_str = f"{y:04d}-{int(m):02d}-{int(d):02d}"
        text = text.replace(date_match.group(0), "")  # Убираем дату из текста
    else:
        date_str = today_str()

    time_match = re.search(r"(\d{1,2}):(\d{2})", text)
    time_str = (
        f"{int(time_match.group(1)):02d}:{time_match.group(2)}"
        if time_match
        else now_time_str()
    )
    if time_match:
        text = text.replace(time_match.group(0), "")  # Убираем время из текста

    weight_match = re.search(r"вес[:\s]+(\d+(?:[.,]\d+)?)\s*(?:кг|kg)?", text, re.IGNORECASE)
    if weight_match:
        weight = float(weight_match.group(1).replace(",", "."))
        period = "evening" if "вечер" in text.lower() else "morning"
        return {
            "type": "weight", "date": date_str, "time": time_str,
            "weight_kg": weight, "period": period, "items": [], "slot": None,
        }

    items = []
    # Разделяем по запятым или союзу "и"
    chunks = re.split(r',|\s+и\s+', text)

    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue

        # Ищем граммы (150г, 150 гр, 150 грамм)
        gram_match = re.search(r'(\d+(?:[.,]\d+)?)\s*(г|гр|грамм)\b', chunk, re.IGNORECASE)
        # Ищем штуки (2 шт, 1 штука)
        piece_match = re.search(r'(\d+)\s*(шт|штук|штуки)', chunk, re.IGNORECASE)

        grams = None
        count = 1

        if gram_match:
            grams = float(gram_match.group(1).replace(",", "."))
            name = chunk.replace(gram_match.group(0), "").strip()
        elif piece_match:
            count = int(piece_match.group(1))
            name = chunk.replace(piece_match.group(0), "").strip()
        else:
            name = chunk.strip()

        # Очищаем имя от лишних слов
        name = name.strip(" ,.")
        if name:
            items.append({"name": name, "brand": None, "grams": grams, "count": count})

    if items:
        return {
            "type": "food", "date": date_str, "time": time_str,
            "weight_kg": None, "period": None, "items": items, "slot": default_slot,
        }

    return {"type": "unclear", "raw": text}