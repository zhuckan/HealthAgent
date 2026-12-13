"""
Seed food cache from data/foods_seed.json.
Run: python -m scripts.seed_food_cache
"""
import json

from config import settings
from core.database import init_db, save_food_to_cache


def main():
    init_db()
    with open(settings.FOODS_SEED_PATH, "r", encoding="utf-8") as f:
        base_foods = json.load(f)

    for name, brand, kcal, protein, fat, carbs, fiber in base_foods:
        save_food_to_cache(
            name=name, brand=brand, kcal=kcal, protein=protein,
            fat=fat, carbs=carbs, fiber=fiber, source="manual", verified=1,
        )
    print(f"Загружено {len(base_foods)} базовых продуктов.")


if __name__ == "__main__":
    main()