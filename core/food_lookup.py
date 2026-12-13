"""Каскадный поиск продукта: кеш -> OpenFoodFacts -> Exa+LLM -> None."""
import json
import logging

from core.database import get_food_from_cache, save_food_to_cache
from core.external.exa_client import search_food_macros
from core.external.openfoodfacts import search_by_barcode, search_by_name
from core.llm_client import generate_text

logger = logging.getLogger(__name__)


def lookup_food(
    name: str,
    brand: str | None = None,
    barcode: str | None = None,
) -> dict | None:
    # 1. Локальный кеш — возвращаем мгновенно.
    cached = get_food_from_cache(name, brand)
    if cached:
        return cached

    # 2. OpenFoodFacts (по штрихкоду или по имени+бренду).
    off = None
    if barcode:
        off = search_by_barcode(barcode)
    if not off:
        off = search_by_name(name, brand)
    if off:
        # Сохраняем под именем, которое ввёл пользователь, чтобы следующий
        # такой же запрос попал в кеш, а не шёл в сеть снова.
        save_food_to_cache(
            name,
            brand or off.get("brand"),
            off["kcal"],
            off["protein"],
            off["fat"],
            off["carbs"],
            off["fiber"],
            "off",
            1,
        )
        return off

    # 3. Exa + LLM-извлечение КБЖУ из найденных страниц.
    texts = search_food_macros(name, brand)
    if texts:
        prompt = (
            f"Извлеки КБЖУ на 100 г из текста ниже. "
            f"Продукт: {name}, бренд: {brand or 'не указан'}.\n"
            'Верни СТРОГО JSON: {"kcal":0,"protein":0,"fat":0,"carbs":0,"fiber":0}\n'
            "Если данных нет — верни {}.\n"
            f"Текст:\n{texts}"
        )
        try:
            raw, _ = generate_text(prompt, label="food_macros")
            raw = raw.strip().replace("```json", "").replace("```", "")
            data = json.loads(raw)
            if data and data.get("kcal"):
                save_food_to_cache(
                    name,
                    brand,
                    data["kcal"],
                    data.get("protein", 0),
                    data.get("fat", 0),
                    data.get("carbs", 0),
                    data.get("fiber", 0),
                    "exa",
                    0,
                )
                return {
                    "name": name,
                    "brand": brand,
                    "kcal": data["kcal"],
                    "protein": data.get("protein", 0),
                    "fat": data.get("fat", 0),
                    "carbs": data.get("carbs", 0),
                    "fiber": data.get("fiber", 0),
                    "source": "exa",
                    "verified": False,
                }
        except Exception as e:
            logger.warning("Exa+LLM extraction failed for '%s': %s", name, e)

    # 4. Не нашли.
    return None