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
    else:
        date_str = today_str()

    time_match = re.search(r"(\d{1,2}):(\d{2})", text)
    time_str = (
        f"{int(time_match.group(1)):02d}:{time_match.group(2)}"
        if time_match
        else now_time_str()
    )

    weight_match = re.search(
        r"вес[:\s]+(\d+(?:[.,]\d+)?)\s*(?:кг|kg)?", text, re.IGNORECASE
    )
    if weight_match:
        weight = float(weight_match.group(1).replace(",", "."))
        period = "evening" if "вечер" in text.lower() else "morning"
        return {
            "type": "weight", "date": date_str, "time": time_str,
            "weight_kg": weight, "period": period, "items": [], "slot": None,
        }

    items = []
    item_pattern = re.compile(
        r'([а-яёa-z\s\-]+?)(?:\s+["«]([^"»]+)["»])?\s+(\d+(?:[.,]\d+)?)\s*(г|гр|грамм|шт)\b',
        re.IGNORECASE,
    )
    for m in item_pattern.finditer(text):
        name = m.group(1).strip()
        brand = m.group(2).strip() if m.group(2) else None
        qty = float(m.group(3).replace(",", "."))
        unit = m.group(4).lower()
        grams = qty if unit in ("г", "гр", "грамм") else None
        items.append({"name": name, "brand": brand, "grams": grams})

    if items:
        return {
            "type": "food", "date": date_str, "time": time_str,
            "weight_kg": None, "period": None, "items": items, "slot": default_slot,
        }

    return {"type": "unclear", "raw": text}