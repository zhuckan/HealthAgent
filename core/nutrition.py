def calculate_meal(items_with_macros: list[dict], grams_map: list[float]) -> dict:
    """items_with_macros: список dict с kcal/protein/fat/carbs на 100г. grams_map: граммы."""
    total = {"kcal": 0.0, "protein": 0.0, "fat": 0.0, "carbs": 0.0, "fiber": 0.0}
    for food, grams in zip(items_with_macros, grams_map):
        factor = grams / 100.0
        total["kcal"] += food["kcal"] * factor
        total["protein"] += food["protein"] * factor
        total["fat"] += food["fat"] * factor
        total["carbs"] += food["carbs"] * factor
        total["fiber"] += food.get("fiber", 0) * factor
    return {k: round(v, 1) for k, v in total.items()}