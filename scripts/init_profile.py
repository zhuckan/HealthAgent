"""
Рассчитывает BMR, TDEE, целевые макросы и записывает в user_profile.json.
Возраст вычисляется из поля birthday на дату start_date.
Запуск: python -m scripts.init_profile
"""
import json
from datetime import datetime

from config import settings


def calculate_age(birthday: str, on_date: str) -> int:
    b = datetime.strptime(birthday, "%Y-%m-%d").date()
    d = datetime.strptime(on_date, "%Y-%m-%d").date()
    return d.year - b.year - ((d.month, d.day) < (b.month, b.day))


def mifflin_st_jeor(sex: str, weight: float, height: float, age: int) -> float:
    s = 5 if sex == "male" else -161
    return 10 * weight + 6.25 * height - 5 * age + s


def activity_multiplier(level: str) -> float:
    return {
        "sedentary": 1.2,
        "light": 1.375,
        "moderate": 1.55,
        "active": 1.725,
        "very_active": 1.9,
    }[level]


def main():
    with open(settings.PROFILE_PATH, "r", encoding="utf-8") as f:
        p = json.load(f)

    age = calculate_age(p["birthday"], p["start_date"])
    bmr = mifflin_st_jeor(p["sex"], p["start_weight_kg"], p["height_cm"], age)
    tdee = bmr * activity_multiplier(p["activity_level"])

    # ЖЕСТКИЙ ЛИМИТ 1200 ККАЛ
    target_kcal = 1200

    protein_g = round(p["start_weight_kg"] * 1.8, 1)
    fat_g = round(p["start_weight_kg"] * 0.8, 1)
    carbs_g = round((target_kcal - protein_g * 4 - fat_g * 9) / 4, 1)

    p.update({
        "bmr": round(bmr, 1),
        "tdee_estimate": round(tdee, 1),
        "tdee_adaptive": round(tdee, 1),
        "target_kcal": target_kcal,
        "target_protein_g": protein_g,
        "target_fat_g": fat_g,
        "target_carbs_g": carbs_g,
    })

    with open(settings.PROFILE_PATH, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)

    print(
        f"Возраст: {age}, BMR: {bmr:.0f}, TDEE: {tdee:.0f}, "
        f"target: {target_kcal} ккал (Б {protein_g} / Ж {fat_g} / У {carbs_g})"
    )


if __name__ == "__main__":
    main()