import json
import google.generativeai as genai
from config import settings

genai.configure(api_key=settings.GEMINI_API_KEY)
_llm = genai.GenerativeModel("gemini-3.5-flash")

def generate_meal_plan(profile: dict, days: int = 3) -> dict:
    prompt = f"""Составь меню на {days} дня.
Цель: {profile['target_kcal']} ккал/день, Б {profile['target_protein_g']} г, Ж {profile['target_fat_g']} г, У {profile['target_carbs_g']} г.
Исключить: {profile['allergies'] + profile['dislikes']}.
Любит: {profile['likes']}.
Время готовки: {profile['cook_time_pref']}.
Белок распредели равномерно. Клетчатка ≥ 25 г/день.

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
    resp = _llm.generate_content(prompt)
    raw = resp.text.strip().replace("```json", "").replace("```", "")
    try:
        return json.loads(raw)
    except Exception:
        return {"error": "Не удалось распарсить меню", "raw": raw}