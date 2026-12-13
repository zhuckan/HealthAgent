import logging
import time

import requests

from config import settings

logger = logging.getLogger(__name__)

_last_search_ts = 0.0
_HEADERS = {"User-Agent": "RedPillHealthBot/1.0 (local personal use)"}


def _parse_product(nutr: dict) -> dict | None:
    kcal = nutr.get("energy-kcal_100g")
    if kcal is None:
        kj = nutr.get("energy_100g")
        if kj:
            kcal = float(kj) / 4.184
    if kcal is None:
        return None
    return {
        "kcal": float(kcal),
        "protein": float(nutr.get("proteins_100g") or 0),
        "fat": float(nutr.get("fat_100g") or 0),
        "carbs": float(nutr.get("carbohydrates_100g") or 0),
        "fiber": float(nutr.get("fiber_100g") or 0),
        "source": "off",
        "verified": 1,
    }


def search_by_name(name: str, brand: str | None = None) -> dict | None:
    global _last_search_ts
    now_ts = time.time()
    if now_ts - _last_search_ts < settings.OFF_SEARCH_DELAY_SECONDS:
        time.sleep(settings.OFF_SEARCH_DELAY_SECONDS - (now_ts - _last_search_ts))

    q = f"{brand + ' ' if brand else ''}{name}"
    try:
        r = requests.get(
            "https://world.openfoodfacts.org/cgi/search.pl",
            params={
                "search_terms": q,
                "search_simple": 1,
                "action": "process",
                "json": 1,
                "page_size": settings.OFF_PAGE_SIZE,
                "fields": "product_name,brands,nutriments",
            },
            headers=_HEADERS,
            timeout=settings.OFF_TIMEOUT_SECONDS,
        )
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        logger.warning("OFF search_by_name failed: %s", e)
        return None
    finally:
        _last_search_ts = time.time()

    for p in data.get("products", []):
        parsed = _parse_product(p.get("nutriments", {}))
        if parsed:
            return parsed
    return None


def search_by_barcode(barcode: str) -> dict | None:
    try:
        r = requests.get(
            f"https://world.openfoodfacts.org/api/v2/product/{barcode}.json",
            headers=_HEADERS,
            timeout=settings.OFF_TIMEOUT_SECONDS,
        )
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        logger.warning("OFF barcode failed: %s", e)
        return None

    if data.get("status") != 1:
        return None
    return _parse_product(data["product"].get("nutriments", {}))