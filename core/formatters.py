"""Форматирование сообщений для Telegram. Эмодзи только здесь."""


def format_meal_plan(plan: dict) -> str:
    if not plan or "days" not in plan:
        return "Меню не сгенерировано."

    lines = ["📋 Меню на 3 дня", ""]
    for day in plan["days"]:
        date = day.get("date", "")
        totals = day.get("totals", {})
        lines.append(
            f"📅 {date} — {totals.get('kcal', 0):.0f} ккал, "
            f"Б {totals.get('p', 0):.0f} / Ж {totals.get('f', 0):.0f} / У {totals.get('c', 0):.0f}"
        )
        for meal in day.get("meals", []):
            icon = {"breakfast": "🍳", "lunch": "🍲", "dinner": "🍽️"}.get(meal.get("slot"), "•")
            lines.append(
                f"  {icon} {meal.get('time', '')} {meal.get('name', '')} — "
                f"{meal.get('kcal', 0):.0f} ккал, Б {meal.get('p', 0):.0f}"
            )
        lines.append("")

    shopping = plan.get("shopping_list", [])
    if shopping:
        lines.append("🛒 Список покупок:")
        for item in shopping:
            lines.append(f"  • {item.get('item', '')} — {item.get('grams', 0):.0f} г")

    return "\n".join(lines)