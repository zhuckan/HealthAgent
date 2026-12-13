import json
from core.llm_client import generate_text


def generate_meal_plan(profile: dict, days: int = 3) -> dict:
    prompt = f"""Составь меню на {days} дня.
Цель: {profile['target_kcal']} ккал/день, Б {profile['target_protein_g']} г, Ж {profile['target_fat_g']} г, У {profile['target_carbs_g']} г.
Исключить: {profile['allergies'] + profile['dislikes']}.
Любит: {profile['likes']}.
Время готовки: {profile['cook_time_pref']}.
Белок распредели равномерно. Клетчатка не менее 25 г/день.

Верни СТРОГО JSON:
{{
  "days": [
    {{"date": "YYYY-MM-DD",
      "totals": {{"kcal":0,"p":0,"f":0,"c":0}},
      "meals": [
        {{"slot":"breakfast","time":"08:30","name":"...","kcal":0,"p":0,"f":0,"c":0}}
      ]}}
  ],
  "shopping_list": [{{"item":"...","grams":0}}]
}}
Только JSON, без markdown."""
    try:
        raw, _ = generate_text(prompt, label="meal_planner")
        raw = raw.strip().replace("```json", "").replace("```", "")
        return json.loads(raw)
    except Exception as e:
        return {"error": f"Не удалось собрать меню: {e}"}