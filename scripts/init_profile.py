import json
from config import settings

def mifflin_st_jeor(sex, weight, height, age):
    s = 5 if sex == "male" else -161
    return 10 * weight + 6.25 * height - 5 * age + s

def activity_multiplier(level):
    return {
        "sedentary": 1.2, "light": 1.375, "moderate": 1.55,
        "active": 1.725, "very_active": 1.9
    }[level]

def main():
    with open(settings.PROFILE_PATH, "r", encoding="utf-8") as f:
        p = json.load(f)

    bmr = mifflin_st_jeor(p["sex"], p["start_weight_kg"], p["height_cm"], p["age"])
    tdee = bmr * activity_multiplier(p["activity_level"])

    # Цель cut → дефицит 18%
    target_kcal = int(tdee * 0.82)

    # Белок 1.8 г/кг, жир 0.8 г/кг, углеводы — остаток
    protein = round(p["start_weight_kg"] * 1.8, 1)
    fat = round(p["start_weight_kg"] * 0.8, 1)
    carbs = round((target_kcal - protein * 4 - fat * 9) / 4, 1)

    p.update({
        "bmr": round(bmr, 1),
        "tdee_estimate": round(tdee, 1),
        "tdee_adaptive": round(tdee, 1),
        "target_kcal": target_kcal,
        "target_protein_g": protein,
        "target_fat_g": fat,
        "target_carbs_g": carbs,
    })

    with open(settings.PROFILE_PATH, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)

    print(f"✅ Профиль инициализирован: BMR={bmr:.0f}, TDEE={tdee:.0f}, target={target_kcal} ккал")

if __name__ == "__main__":
    main()