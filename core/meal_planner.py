import json
import logging

from core.llm_client import generate_text
from core.rag_memory import find_similar_meal_plans

logger = logging.getLogger(__name__)


def generate_meal_plan(profile: dict, days: int = 3) -> dict:
    past_plans = find_similar_meal_plans("меню под мою цель", limit=3)
    past_lines = []
    for p in past_plans:
        day_list = (p.get("plan") or {}).get("days") or []
        if day_list:
            past_lines.append(f"- {day_list[0].get('date', '')} (статус: {p.get('status', 'unknown')})")
    past_text = "\n".join(past_lines) or "нет"

    excluded = ", ".join(profile["allergies"] + profile["dislikes"])
    liked = ", ".join(profile["likes"])

    prompt = f"""Составь меню на {days} дня.
Цель: {profile['target_kcal']} ккал/день, Б {profile['target_protein_g']} г, Ж {profile['target_fat_g']} г, У {profile['target_carbs_g']} г.
Исключить: {excluded}.
Любит: {liked}.
Время готовки: {profile['cook_time_pref']}.
Белок распредели равномерно. Клетчатка не менее 25 г/день.

Ранее предложенные меню (не повторяй блюда, если статус не liked):
{past_text}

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
        logger.error("Meal planner failed: %s", e)
        return {"error": f"Не удалось собрать меню: {e}"}