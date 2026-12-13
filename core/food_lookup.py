"""Каскадный поиск КБЖУ: кеш -> OpenFoodFacts -> Exa+LLM -> None."""
import json
import logging
import re

from config import settings
from core.database import get_food_from_cache, save_food_to_cache
from core.external import openfoodfacts
from core.external.exa_client import search_food_macros
from core.llm_client import generate_text
from core.prompts import EXTRACT_MACROS_JSON

logger = logging.getLogger(__name__)


def _macros_are_sane(kcal: float, protein: float, fat: float, carbs: float) -> bool:
    return (
        0 < kcal <= settings.MAX_KCAL_PER_100G
        and 0 <= protein <= settings.MAX_MACRO_PER_100G
        and 0 <= fat <= settings.MAX_MACRO_PER_100G
        and 0 <= carbs <= settings.MAX_MACRO_PER_100G
    )


def _extract_macros_with_llm(text: str, name: str, brand: str | None) -> dict | None:
    brand_part = f" ({brand})" if brand else ""
    prompt = EXTRACT_MACROS_JSON.format(name=name, brand=brand_part, text=text[:4000])
    try:
        raw, _ = generate_text(prompt, label="extract_macros")
    except Exception as e:
        logger.warning("LLM extract failed: %s", e)
        return None

    if not raw:
        return None

    raw = raw.strip().replace("```json", "").replace("```", "").strip()
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    if "error" in data:
        return None

    try:
        kcal = float(data["kcal"])
        protein = float(data["protein"])
        fat = float(data["fat"])
        carbs = float(data["carbs"])
        fiber = float(data.get("fiber") or 0)
    except (KeyError, TypeError, ValueError):
        return None

    if not _macros_are_sane(kcal, protein, fat, carbs):
        return None

    return {
        "kcal": kcal, "protein": protein, "fat": fat,
        "carbs": carbs, "fiber": fiber,
        "source": "exa_llm", "verified": 0,
    }


def _save_and_return(name: str, brand: str | None, food: dict) -> dict:
    save_food_to_cache(
        name=name,
        brand=brand,
        kcal=food["kcal"],
        protein=food["protein"],
        fat=food["fat"],
        carbs=food["carbs"],
        fiber=food.get("fiber") or 0,
        source=food.get("source", "unknown"),
        verified=int(food.get("verified") or 0),
    )
    return {
        "name": name,
        "brand": brand,
        "kcal": food["kcal"],
        "protein": food["protein"],
        "fat": food["fat"],
        "carbs": food["carbs"],
        "fiber": food.get("fiber") or 0,
    }


def lookup_food(name: str, brand: str | None = None, barcode: str | None = None) -> dict | None:
    if not name or not name.strip():
        return None
    name = name.strip()

    # 1. Кеш
    cached = get_food_from_cache(name, brand)
    if cached:
        cached["name"] = name
        if brand:
            cached["brand"] = brand
        return cached

    # 2. Штрихкод
    if barcode:
        try:
            found = openfoodfacts.search_by_barcode(barcode)
        except Exception as e:
            logger.warning("OFF barcode failed for %s: %s", name, e)
            found = None
        if found and _macros_are_sane(
            found["kcal"], found["protein"], found["fat"], found["carbs"]
        ):
            return _save_and_return(name, brand, found)

    # 3. OpenFoodFacts по имени
    try:
        found = openfoodfacts.search_by_name(name, brand)
    except Exception as e:
        logger.warning("OFF name search failed for %s: %s", name, e)
        found = None
    if found and _macros_are_sane(
        found["kcal"], found["protein"], found["fat"], found["carbs"]
    ):
        return _save_and_return(name, brand, found)

    # 4. Exa + LLM
    try:
        text = search_food_macros(name, brand)
    except Exception as e:
        logger.warning("Exa search failed for %s: %s", name, e)
        text = None
    if text:
        found = _extract_macros_with_llm(text, name, brand)
        if found:
            return _save_and_return(name, brand, found)

    # 5. Ничего не нашли
    logger.info("Food not found in any source: %s / %s", name, brand)
    return None