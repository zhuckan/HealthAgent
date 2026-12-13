"""
Seed food cache with accurate macronutrients per 100g.
Sources: USDA FoodData Central, rskrf.ru (Роскачество), Gastronom.ru,
official manufacturer data. Values are averaged where sources vary.
Run: python -m scripts.seed_food_cache
"""

from core.database import init_db, save_food_to_cache

# Формат: (name, brand, kcal, protein, fat, carbs, fiber)
BASE_FOODS = [
    # --- Мясо и птица ---
    # Куриная грудка (сырая, без кожи): USDA 120 kcal, 22.5g protein, 2.6g fat.
    # Роскачество даёт 110 kcal, 23g protein, 4.1g fat. Берём усреднённое.
    ("куриная грудка", None, 115.0, 22.8, 3.4, 0.0, 0.0),

    # Индейка, филе (сырое): Gastronom.ru 110–116 kcal, 20–22g protein, 1.5–4g fat.
    # USDA (turkey breast, raw) ~ 114 kcal, 23.7g protein, 1.5g fat. Берём 115/22/2.
    ("индейка филе", None, 115.0, 22.0, 2.0, 0.0, 0.0),

    # Говядина (средняя жирность, сырая): USDA 291 kcal — это жирная.
    # Российский справочник: 187 kcal, 18.9g protein, 12.4g fat.
    # Для трекинга лучше брать нежирную: ~ 170 kcal, 20g protein, 10g fat.
    ("говядина", None, 170.0, 20.0, 10.0, 0.0, 0.0),

    # Свинина (нежирная, сырая): Gastronom.ru 142 kcal, 19.4g protein, 7.1g fat.
    ("свинина нежирная", None, 142.0, 19.4, 7.1, 0.0, 0.0),

    # --- Рыба и морепродукты ---
    # Лосось (сырой, атлантический): USDA 142 kcal, 19.8g protein, 6.3g fat.
    ("лосось", None, 142.0, 19.8, 6.3, 0.0, 0.0),

    # Треска (сырая): Gastronom.ru 78–82 kcal, 17.9g protein, 0.7g fat.
    ("треска", None, 80.0, 17.9, 0.7, 0.0, 0.0),

    # Минтай (сырой): Роскачество 68–72 kcal, 15.9–18g protein, 0.5–1g fat.
    # Берём 70 kcal, 16.5g protein, 0.7g fat.
    ("минтай", None, 70.0, 16.5, 0.7, 0.0, 0.0),

    # Креветки (варёные): Роскачество 87–102 kcal, 18–19g protein, 1–2g fat.
    # Берём 95 kcal, 18.5g protein, 1.5g fat.
    ("креветки", None, 95.0, 18.5, 1.5, 0.0, 0.0),

    # --- Яйца и молочные продукты ---
    # Яйцо куриное (целое, сырое): USDA 143 kcal, 12.6g protein, 9.5g fat, 0.7g carbs.
    ("яйцо куриное", None, 143.0, 12.6, 9.5, 0.7, 0.0),

    # Творог 5%: Роскачество 121 kcal, 16.0g protein, 5.0g fat, 3.0g carbs.
    ("творог 5%", None, 121.0, 16.0, 5.0, 3.0, 0.0),

    # Молоко 2.5%: Роскачество 53 kcal, 3.0g protein, 2.5g fat, 4.7g carbs.
    ("молоко 2.5%", None, 53.0, 3.0, 2.5, 4.7, 0.0),

    # Кефир 1%: Роскачество 36–40 kcal, 2.8–3.0g protein, 1.0g fat, 4.0g carbs.
    # Берём 38 kcal, 3.0g protein, 1.0g fat, 4.0g carbs.
    ("кефир 1%", None, 38.0, 3.0, 1.0, 4.0, 0.0),

    # Йогурт натуральный (без добавок, ~2.5%): Роскачество 51–57 kcal,
    # 3.2g protein, 2.5g fat, 4.0–4.4g carbs. Берём 55 kcal, 3.2g protein, 2.5g fat, 4.2g carbs.
    ("йогурт натуральный", None, 55.0, 3.2, 2.5, 4.2, 0.0),

    # Сметана 15%: Роскачество 160 kcal, 2.6g protein, 15.0g fat, 3.6g carbs.
    ("сметана 15%", None, 160.0, 2.6, 15.0, 3.6, 0.0),

    # Сыр российский (~50%): Роскачество 345–362 kcal, 23–25g protein, 26–30g fat.
    # Берём 350 kcal, 24.5g protein, 28.5g fat, 0.5g carbs.
    ("сыр российский", None, 350.0, 24.5, 28.5, 0.5, 0.0),

    # Тофу (плотный): USDA 144 kcal, 17.3g protein, 8.7g fat, 2.8g carbs.
    ("тофу", None, 144.0, 17.3, 8.7, 2.8, 0.0),

    # --- Крупы, макароны, хлеб ---
    # Гречка варёная: FatSecret 103–114 kcal, 4.2g protein, 1.1–2.2g fat, 20.5–23.2g carbs.
    # Берём 110 kcal, 4.2g protein, 1.5g fat, 21.5g carbs, клетчатка ~2.5g.
    ("гречка варёная", None, 110.0, 4.2, 1.5, 21.5, 2.5),

    # Рис белый варёный: USDA 130 kcal, 2.7g protein, 0.3g fat, 28.2g carbs.
    ("рис белый варёный", None, 130.0, 2.7, 0.3, 28.2, 0.4),

    # Овсянка сухая: USDA 389 kcal, 16.9g protein, 6.9g fat, 66.3g carbs.
    # Роскачество даёт 350 kcal (для хлопьев). Берём среднее: 370 kcal, 13g protein, 6.5g fat, 60g carbs.
    ("овсянка сухая", None, 370.0, 13.0, 6.5, 60.0, 10.0),

    # Макароны варёные: Gastronom.ru 110–130 kcal, 3.5–5g protein, 0.7–1g fat, 23–26g carbs.
    # Берём 120 kcal, 4.0g protein, 0.9g fat, 24.5g carbs, клетчатка 1.5g.
    ("макароны варёные", None, 120.0, 4.0, 0.9, 24.5, 1.5),

    # Хлеб белый: Роскачество 235–240 kcal, 7.6–8.0g protein, 0.8–1.0g fat, 49.2–50g carbs.
    # Берём 238 kcal, 7.8g protein, 0.9g fat, 49.5g carbs, клетчатка 2.0g.
    ("хлеб белый", None, 238.0, 7.8, 0.9, 49.5, 2.0),

    # --- Овощи и фрукты ---
    # Картофель варёный: USDA 87 kcal, 1.9g protein, 0.1g fat, 20.1g carbs.
    ("картофель варёный", None, 87.0, 1.9, 0.1, 20.1, 1.8),

    # Брокколи (варёная): USDA 35 kcal, 2.4g protein, 0.4g fat, 7.2g carbs.
    ("брокколи", None, 35.0, 2.4, 0.4, 7.2, 3.3),

    # Огурец: USDA 15 kcal, 0.7g protein, 0.1g fat, 3.6g carbs.
    ("огурец", None, 15.0, 0.7, 0.1, 3.6, 0.5),

    # Помидор: USDA 18 kcal, 0.9g protein, 0.2g fat, 3.9g carbs.
    ("помидор", None, 18.0, 0.9, 0.2, 3.9, 1.2),

    # Перец болгарский: Роскачество 27–31 kcal, 0.9–1.3g protein, 0.1g fat, 4.6–6.7g carbs.
    # Берём 27 kcal, 1.0g protein, 0.1g fat, 5.3g carbs, клетчатка 1.5g.
    ("перец болгарский", None, 27.0, 1.0, 0.1, 5.3, 1.5),

    # Яблоко: USDA 52 kcal, 0.3g protein, 0.2g fat, 13.8g carbs, 2.4g fiber.
    ("яблоко", None, 52.0, 0.3, 0.2, 13.8, 2.4),

    # Банан: USDA 89 kcal, 1.1g protein, 0.3g fat, 22.8g carbs, 2.6g fiber.
    ("банан", None, 89.0, 1.1, 0.3, 22.8, 2.6),

    # --- Бобовые ---
    # Фасоль варёная: Gastronom.ru 110 kcal, 7.8g protein, 0.5g fat, 19.7g carbs, 6.4g fiber.
    ("фасоль варёная", None, 110.0, 7.8, 0.5, 19.7, 6.4),

    # Чечевица варёная: Gastronom.ru 116 kcal, 9.0g protein, 0.4g fat, 20.1g carbs, 7.9g fiber.
    ("чечевица варёная", None, 116.0, 9.0, 0.4, 20.1, 7.9),

    # --- Орехи и семечки ---
    # Миндаль: USDA 579 kcal, 21.2g protein, 49.9g fat, 21.6g carbs, 12.5g fiber.
    ("миндаль", None, 579.0, 21.2, 49.9, 21.6, 12.5),

    # Грецкий орех: Gastronom.ru 654 kcal, 15.2g protein, 65.2g fat, 13.7g carbs, 6.7g fiber.
    ("грецкий орех", None, 654.0, 15.2, 65.2, 13.7, 6.7),

    # --- Масла и соусы ---
    # Масло оливковое: USDA 884 kcal, 0g protein, 100g fat, 0g carbs.
    ("масло оливковое", None, 884.0, 0.0, 100.0, 0.0, 0.0),

    # Масло сливочное 82.5%: Роскачество 748 kcal, 0.6g protein, 82.5g fat, 0.8g carbs.
    ("масло сливочное", None, 748.0, 0.6, 82.5, 0.8, 0.0),

    # Соевый соус: USDA 53 kcal, 8.1g protein, 0.6g fat, 4.9g carbs.
    ("соевый соус", None, 53.0, 8.1, 0.6, 4.9, 0.8),

    # Кетчуп: Роскачество 110 kcal, 1.5g protein, 0.3g fat, 25.5g carbs.
    ("кетчуп", None, 110.0, 1.5, 0.3, 25.5, 0.5),

    # Майонез (67%): Роскачество 624 kcal, 3.0g protein, 67.0g fat, 3.6g carbs.
    ("майонез", None, 624.0, 3.0, 67.0, 3.6, 0.0),

    # --- Сладкое ---
    # Сахар: USDA 387 kcal, 0g protein, 0g fat, 100g carbs.
    ("сахар", None, 387.0, 0.0, 0.0, 100.0, 0.0),

    # Мёд: Роскачество 320–324 kcal, 0.8g protein, 0g fat, 80.3g carbs.
    ("мёд", None, 322.0, 0.8, 0.0, 80.3, 0.0),
]


def main():
    init_db()
    for name, brand, kcal, protein, fat, carbs, fiber in BASE_FOODS:
        save_food_to_cache(
            name=name,
            brand=brand,
            kcal=kcal,
            protein=protein,
            fat=fat,
            carbs=carbs,
            fiber=fiber,
            source="manual",
            verified=1,
        )
    print(f"✅ Загружено {len(BASE_FOODS)} базовых продуктов с точными КБЖУ.")


if __name__ == "__main__":
    main()