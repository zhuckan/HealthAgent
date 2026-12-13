def calculate_meal(items_with_macros: list[dict], grams_map: list[float]) -> dict:
    """Python-расчёт. LLM никогда не считает цифры."""
    total = {"kcal": 0.0, "protein": 0.0, "fat": 0.0, "carbs": 0.0, "fiber": 0.0}
    for food, grams in zip(items_with_macros, grams_map):
        factor = grams / 100.0
        total["kcal"] += (food.get("kcal") or 0) * factor
        total["protein"] += (food.get("protein") or 0) * factor
        total["fat"] += (food.get("fat") or 0) * factor
        total["carbs"] += (food.get("carbs") or 0) * factor
        total["fiber"] += (food.get("fiber") or 0) * factor
    return {k: round(v, 1) for k, v in total.items()}