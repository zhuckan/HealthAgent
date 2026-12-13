import time
import requests

_last_search_ts = 0.0
SEARCH_DELAY = 6.0  # 10 запросов/мин → пауза 6 сек между поисками

def search_by_name(name: str, brand: str | None = None):
    global _last_search_ts
    now = time.time()
    if now - _last_search_ts < SEARCH_DELAY:
        time.sleep(SEARCH_DELAY - (now - _last_search_ts))

    q = f"{brand + ' ' if brand else ''}{name}"
    url = "https://world.openfoodfacts.org/cgi/search.pl"
    params = {
        "search_terms": q, "search_simple": 1, "action": "process",
        "json": 1, "page_size": 5, "fields": "product_name,brands,nutriments",
    }
    try:
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        data = r.json()
    except Exception:
        return None
    finally:
        _last_search_ts = time.time()

    products = data.get("products", [])
    for p in products:
        nutr = p.get("nutriments", {})
        kcal = nutr.get("energy-kcal_100g")
        if kcal is None:
            # иногда только energy_100g в кДж
            kj = nutr.get("energy_100g")
            if kj:
                kcal = float(kj) / 4.184
        if kcal is None:
            continue
        return {
            "name": name,
            "brand": brand or p.get("brands", "").split(",")[0].strip() or None,
            "kcal": float(kcal),
            "protein": float(nutr.get("proteins_100g", 0) or 0),
            "fat": float(nutr.get("fat_100g", 0) or 0),
            "carbs": float(nutr.get("carbohydrates_100g", 0) or 0),
            "fiber": float(nutr.get("fiber_100g", 0) or 0),
            "source": "off",
            "verified": True,
        }
    return None

def search_by_barcode(barcode: str):
    url = f"https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
    try:
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
    except Exception:
        return None

    if data.get("status") != 1:
        return None
    p = data["product"]
    nutr = p.get("nutriments", {})
    kcal = nutr.get("energy-kcal_100g")
    if kcal is None:
        kj = nutr.get("energy_100g")
        if kj:
            kcal = float(kj) / 4.184
    if kcal is None:
        return None
    return {
        "name": p.get("product_name", "unknown"),
        "brand": p.get("brands", "").split(",")[0].strip() or None,
        "kcal": float(kcal),
        "protein": float(nutr.get("proteins_100g", 0) or 0),
        "fat": float(nutr.get("fat_100g", 0) or 0),
        "carbs": float(nutr.get("carbohydrates_100g", 0) or 0),
        "fiber": float(nutr.get("fiber_100g", 0) or 0),
        "source": "off",
        "verified": True,
    }