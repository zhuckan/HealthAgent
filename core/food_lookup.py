"""Каскадный поиск КБЖУ: кеш -> OpenFoodFacts -> Exa -> LLM-оценка."""
import json
import logging
import re

from core.database import get_food_from_cache, save_food_to_cache
from core.external import openfoodfacts
from core.external.exa_client import search_food_macros
from core.llm_client import generate_text
from core.prompts import EXTRACT_MACROS_JSON, ESTIMATE_FOOD_JSON

logger = logging.getLogger(__name__)


def _parse_json(raw: str) -> dict | None:
    if not raw:
        return None
    raw = raw.strip().replace("```json", "").replace("```", "").strip()
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _extract_macros_with_llm(text: str, name: str, brand: str | None) -> dict | None:
    brand_part = f" ({brand})" if brand else ""
    prompt = EXTRACT_MACROS_JSON.format(name=name, brand=brand_part, text=text[:4000])
    try:
        raw, _ = generate_text(prompt, label="extract_macros")
        data = _parse_json(raw)
        if not data or "error" in data: return None

        return {
            "kcal": float(data["kcal"]), "protein": float(data["protein"]),
            "fat": float(data["fat"]), "carbs": float(data["carbs"]),
            "fiber": float(data.get("fiber") or 0),
            "source": "exa_llm", "verified": 0,
        }
    except Exception as e:
        logger.warning("LLM extract failed: %s", e)
        return None


def _estimate_food_with_llm(name: str, count: int) -> dict | None:
    prompt = ESTIMATE_FOOD_JSON.format(name=name, count=count)
    try:
        raw, _ = generate_text(prompt, label="estimate_food")
        data = _parse_json(raw)
        if not data or "error" in data: return None

        # LLM возвращает вес ОДНОЙ штуки и калории ВСЕХ штук
        weight_per_piece = float(data["grams"])
        total_grams = weight_per_piece * count
        total_kcal = float(data["kcal"])

        # Сохраняем в кеш пересчет на 100г, чтобы в следующий раз найти в кеше
        per_100_factor = 100.0 / total_grams if total_grams > 0 else 0
        save_food_to_cache(
            name=name, brand=None,
            kcal=total_kcal * per_100_factor,
            protein=float(data["protein"]) * per_100_factor,
            fat=float(data["fat"]) * per_100_factor,
            carbs=float(data["carbs"]) * per_100_factor,
            fiber=float(data.get("fiber") or 0) * per_100_factor,
            source="llm_estimate", verified=0
        )

        return {
            "name": name, "brand": None, "grams": total_grams,
            "kcal": total_kcal, "protein": float(data["protein"]),
            "fat": float(data["fat"]), "carbs": float(data["carbs"]),
            "fiber": float(data.get("fiber") or 0)
        }
    except Exception as e:
        logger.warning("LLM estimation failed: %s", e)
        return None


def get_food_info(name: str, brand: str | None = None, grams: float | None = None, count: int = 1) -> dict | None:
    """Возвращает инфу о продукте. Если нет граммовки, сам ее определяет."""

    # 1. Ищем в кеше / интернете (там КБЖУ на 100г)
    cached = get_food_from_cache(name, brand)
    if not cached:
        found = openfoodfacts.search_by_name(name, brand)
        if not found:
            text = search_food_macros(name, brand)
            if text: found = _extract_macros_with_llm(text, name, brand)

        if found:
            save_food_to_cache(name, brand, found["kcal"], found["protein"], found["fat"], found["carbs"],
                               found["fiber"], found.get("source", "api"), 1)
            cached = found

    if cached:
        # Если нашли в базе (на 100г), но пользователь не дал граммы
        if grams is None:
            est = _estimate_food_with_llm(name, count)
            if est:
                return est
            else:
                grams = 100 * count  # fallback, если LLM упал
        else:
            # Граммы есть, считаем от базы на 100г
            factor = grams / 100.0
            return {
                "name": name, "brand": brand, "grams": grams,
                "kcal": (cached.get("kcal") or 0) * factor,
                "protein": (cached.get("protein") or 0) * factor,
                "fat": (cached.get("fat") or 0) * factor,
                "carbs": (cached.get("carbs") or 0) * factor,
                "fiber": (cached.get("fiber") or 0) * factor,
            }

    # Если вообще ничего не нашли (даже в интернете) — просим LLM угадать всё
    return _estimate_food_with_llm(name, count)