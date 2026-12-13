import json
from core.database import get_food_from_cache, save_food_to_cache
from core.external.openfoodfacts import search_by_name, search_by_barcode
from core.external.exa_client import search_food_macros
import google.generativeai as genai
from config import settings

genai.configure(api_key=settings.GEMINI_API_KEY)
_llm = genai.GenerativeModel("gemini-1.5-flash")

def lookup_food(name: str, brand: str | None = None, barcode: str | None = None) -> dict | None:
    # 1. SQLite кеш
    cached = get_food_from_cache(name, brand)
    if cached:
        return cached

    # 2. OpenFoodFacts (по штрихкоду или имени)
    off = None
    if barcode:
        off = search_by_barcode(barcode)
    if not off:
        off = search_by_name(name, brand)
    if off:
        save_food_to_cache(
            off["name"], off["brand"], off["kcal"], off["protein"],
            off["fat"], off["carbs"], off["fiber"], "off", 1,
        )
        return off

    # 3. Exa + LLM-извлечение
    texts = search_food_macros(name, brand)
    if texts:
        prompt = f"""Извлеки КБЖУ на 100 г из текста ниже. Продукт: {name}, бренд: {brand}.
Верни СТРОГО JSON: {{"kcal":0,"protein":0,"fat":0,"carbs":0,"fiber":0}}
Если данных нет — верни {{}}.
Текст:
{texts}"""
        try:
            resp = _llm.generate_content(prompt)
            raw = resp.text.strip().replace("```json", "").replace("```", "")
            data = json.loads(raw)
            if data and data.get("kcal"):
                save_food_to_cache(
                    name, brand, data["kcal"], data.get("protein", 0),
                    data.get("fat", 0), data.get("carbs", 0),
                    data.get("fiber", 0), "exa", 0,
                )
                return {
                    "name": name, "brand": brand, "kcal": data["kcal"],
                    "protein": data.get("protein", 0), "fat": data.get("fat", 0),
                    "carbs": data.get("carbs", 0), "fiber": data.get("fiber", 0),
                    "source": "exa", "verified": False,
                }
        except Exception:
            pass

    # 4. Не нашли
    return None