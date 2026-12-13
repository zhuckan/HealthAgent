import asyncio
import json
import logging
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.enums import ParseMode

from config import settings
from core.database import init_db, get_conn
from core.parser import parse_message
from core.food_lookup import lookup_food
from core.nutrition import calculate_meal
from core.context_builder import build_context
from core.guardrails import detect_ed_signals, validate_weight, safe_ed_response
from core import prompts
import google.generativeai as genai

logging.basicConfig(level=logging.INFO)

genai.configure(api_key=settings.GEMINI_API_KEY)
llm = genai.GenerativeModel("gemini-1.5-flash")

bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# Состояние: какой режим ожидает ввода
user_state: dict[int, str] = {}

KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="⚖️ Утренний вес")],
        [KeyboardButton(text="🍳 Завтрак"), KeyboardButton(text="🍲 Обед")],
        [KeyboardButton(text="🍽️ Ужин"), KeyboardButton(text="🌙 Вечерний вес")],
        [KeyboardButton(text="📋 Меню на 3 дня")],
    ],
    resize_keyboard=True,
)

def load_profile():
    with open(settings.PROFILE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

async def ask_llm(prompt: str) -> str:
    try:
        resp = llm.generate_content(prompt)
        return resp.text.strip()
    except Exception as e:
        logging.error("LLM error: %s", e)
        return "Не смог сгенерировать ответ. Попробуй ещё раз."

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_state[message.from_user.id] = None
    await message.answer(
        "Привет! Я твой помощник по весу и питанию. 🌱\n"
        "Жми кнопку, чтобы записать данные.",
        reply_markup=KEYBOARD,
    )

# --- Утренний вес ---
@dp.message(F.text == "⚖️ Утренний вес")
async def btn_morning_weight(message: Message):
    user_state[message.from_user.id] = "morning_weight"
    profile = load_profile()
    ctx = build_context(profile)
    prompt = prompts.WELCOME_WEIGHT + f"\n\nКонтекст: вчера {ctx['today_totals']} ккал. "
    # Для простоты можно без LLM, но если хочешь тёплый текст — используй LLM
    text = await ask_llm(prompt)
    await message.answer(text or "Доброе утро! Напиши дату, время и вес — например: «13.12.2026 8:30 вес 84.3»")

# --- Завтрак / Обед / Ужин ---
@dp.message(F.text.in_({"🍳 Завтрак", "🍲 Обед", "🍽️ Ужин"}))
async def btn_food(message: Message):
    slot_map = {"🍳 Завтрак": "breakfast", "🍲 Обед": "lunch", "🍽️ Ужин": "dinner"}
    slot = slot_map[message.text]
    user_state[message.from_user.id] = f"food:{slot}"
    await message.answer(
        f"Ок, записываю {message.text.split()[1].lower()}. "
        "Напиши, что и сколько — с граммами и брендом, если знаешь.\n"
        "Пример: «13.12.2026 9:15 гречка Увелка 150г, куриное филе 100г»"
    )

# --- Вечерний вес ---
@dp.message(F.text == "🌙 Вечерний вес")
async def btn_evening_weight(message: Message):
    user_state[message.from_user.id] = "evening_weight"
    await message.answer(
        "Ок, записываю вечерний вес. Напиши дату, время и вес — например: «13.12.2026 21:00 вес 85.2»"
    )

# --- Меню на 3 дня ---
@dp.message(F.text == "📋 Меню на 3 дня")
async def btn_menu(message: Message):
    user_state[message.from_user.id] = None
    await message.answer("Собираю меню на 3 дня… Это займёт несколько секунд.")
    # Здесь будет вызов meal_planner (Шаг 14). Пока заглушка.
    await message.answer("📋 Меню на 3 дня будет здесь (реализуем на Шаге 14).")

# --- Обработка свободного текста ---
@dp.message(F.text)
async def handle_text(message: Message):
    uid = message.from_user.id
    state = user_state.get(uid)
    text = message.text.strip()

    # РПП-детектор
    if detect_ed_signals(text):
        await message.answer(safe_ed_response())
        user_state[uid] = None
        return

    # Определяем тип по состоянию
    if state in ("morning_weight", "evening_weight"):
        parsed = parse_message(text)
        if parsed["type"] != "weight":
            await message.answer("Не увидел вес. Напиши, пожалуйста, например: «13.12.2026 8:30 вес 84.3»")
            return
        w = parsed["weight_kg"]
        ok, err = validate_weight(w)
        if not ok:
            await message.answer(err)
            return
        period = "morning" if state == "morning_weight" else "evening"
        conn = get_conn()
        conn.execute(
            "INSERT INTO weight_log (date, time, weight_kg, period) VALUES (?, ?, ?, ?)",
            (parsed["date"], parsed["time"], w, period),
        )
        conn.commit(); conn.close()

        profile = load_profile()
        ctx = build_context(profile)
        # Тёплый ответ через LLM
        prompt = prompts.REPLY_WEIGHT.format(
            start_weight=profile["start_weight_kg"],
            target_weight=profile["target_weight_kg"],
            target_date=profile["target_date"],
            weight_today=w,
            ema7=ctx["ema7"], ema14=ctx["ema14"],
            trend=ctx["trend_per_week"],
            from_start=ctx["from_start_kg"],
            to_target=ctx["to_target_kg"],
            today_totals=ctx["today_totals"],
            target_kcal=profile["target_kcal"],
            period="утренний" if period == "morning" else "вечерний",
        )
        reply = await ask_llm(prompt)
        await message.answer(reply)
        user_state[uid] = None
        return

    if state and state.startswith("food:"):
        slot = state.split(":")[1]
        parsed = parse_message(text, default_slot=slot)
        if parsed["type"] != "food" or not parsed["items"]:
            await message.answer("Не увидел продукты. Напиши, пожалуйста, что и сколько — например: «гречка 150г, курица 100г»")
            return

        # Поиск каждого продукта
        foods = []
        grams_list = []
        missing = []
        for item in parsed["items"]:
            food = lookup_food(item["name"], item.get("brand"))
            if not food:
                missing.append(item["name"])
                continue
            if item.get("grams") is None:
                missing.append(f"{item['name']} (не указаны граммы)")
                continue
            foods.append(food)
            grams_list.append(item["grams"])

        if missing:
            await message.answer(
                "Не смог определить: " + ", ".join(missing) + ". "
                "Пришли, пожалуйста, граммы и, если знаешь, бренд — или КБЖУ на 100 г."
            )
            return

        meal = calculate_meal(foods, grams_list)

        # Сохраняем
        conn = get_conn()
        conn.execute(
            """INSERT INTO food_log (date, time, slot, items_json, kcal, protein, fat, carbs, fiber)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (parsed["date"], parsed["time"], slot,
             json.dumps([{"name": f["name"], "brand": f.get("brand"), "grams": g} for f, g in zip(foods, grams_list)]),
             meal["kcal"], meal["protein"], meal["fat"], meal["carbs"], meal["fiber"]),
        )
        conn.commit(); conn.close()

        profile = load_profile()
        ctx = build_context(profile, slot=slot)
        items_summary = ", ".join(f"{f['name']} {g}г" for f, g in zip(foods, grams_list))
        prompt = prompts.REPLY_FOOD.format(
            target_kcal=profile["target_kcal"],
            target_protein=profile["target_protein_g"],
            today_totals=f"{ctx['today_totals']['kcal']:.0f}",
            today_protein=f"{ctx['today_totals']['protein']:.0f}",
            remaining_kcal=f"{ctx['today_remaining']['kcal']:.0f}",
            remaining_protein=f"{ctx['today_remaining']['protein']:.0f}",
            avg_kcal_7d=ctx["avg_kcal_7d"],
            avg_protein_7d=ctx["avg_protein_7d"],
            slot=slot,
            items_summary=items_summary,
            meal_kcal=meal["kcal"],
            meal_protein=meal["protein"],
            meal_fat=meal["fat"],
            meal_carbs=meal["carbs"],
        )
        reply = await ask_llm(prompt)
        await message.answer(reply)
        user_state[uid] = None
        return

    # Если состояние не задано — подсказка
    await message.answer("Выбери, пожалуйста, кнопку ниже.", reply_markup=KEYBOARD)

async def main():
    init_db()
    # Seed food cache можно вызвать отдельно
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())