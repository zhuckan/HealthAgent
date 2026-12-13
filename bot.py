import asyncio
import json
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

from config import settings
from core import prompts
from core.context_builder import build_context, format_semantic_context
from core.database import get_conn, init_db
from core.food_lookup import lookup_food
from core.formatters import format_meal_plan
from core.guardrails import detect_ed_signals, safe_ed_response, validate_weight
from core.llm_client import generate_text
from core.meal_planner import generate_meal_plan
from core.nutrition import calculate_meal
from core.parser import parse_message
from core.rag_memory import (
    init_rag,
    save_chat,
    save_food_entry,
    save_meal_plan,
    save_weight_entry,
)

logging.basicConfig(level=logging.INFO)

bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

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

SLOT_RU = {"breakfast": "завтрак", "lunch": "обед", "dinner": "ужин"}


def load_profile():
    with open(settings.PROFILE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


async def ask_llm(prompt: str, label: str = "bot") -> str:
    try:
        text, _ = await asyncio.to_thread(generate_text, prompt, label)
        return text
    except Exception as e:
        logging.error("LLM error in %s: %s", label, e)
        return ""


@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_state[message.from_user.id] = None
    await message.answer(
        "Привет! Я твой помощник по весу и питанию.\n"
        "Жми кнопку, чтобы записать данные.",
        reply_markup=KEYBOARD,
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "Как пользоваться:\n\n"
        "Утренний вес — взвесься утром натощак и запиши.\n"
        "Завтрак / Обед / Ужин — что и сколько съел, с граммами и брендом.\n"
        "Вечерний вес — опционально, помогает понять колебания.\n"
        "Меню на 3 дня — соберу рацион под твою цель.",
        reply_markup=KEYBOARD,
    )


@dp.message(F.text == "⚖️ Утренний вес")
async def btn_morning_weight(message: Message):
    user_state[message.from_user.id] = "morning_weight"
    await message.answer(
        "Доброе утро! Напиши дату, время и вес — например: «13.12.2026 8:30 вес 57.0»"
    )


@dp.message(F.text.in_({"🍳 Завтрак", "🍲 Обед", "🍽️ Ужин"}))
async def btn_food(message: Message):
    slot_map = {"🍳 Завтрак": "breakfast", "🍲 Обед": "lunch", "🍽️ Ужин": "dinner"}
    slot = slot_map[message.text]
    user_state[message.from_user.id] = f"food:{slot}"
    await message.answer(
        f"Ок, записываю {SLOT_RU[slot]}. "
        "Напиши, что и сколько — с граммами и брендом, если знаешь.\n"
        "Пример: «13.12.2026 9:15 гречка Увелка 150г, куриное филе 100г»"
    )


@dp.message(F.text == "🌙 Вечерний вес")
async def btn_evening_weight(message: Message):
    user_state[message.from_user.id] = "evening_weight"
    await message.answer(
        "Ок, записываю вечерний вес. Напиши дату, время и вес — например: «13.12.2026 21:00 вес 57.5»"
    )


@dp.message(F.text == "📋 Меню на 3 дня")
async def btn_menu(message: Message):
    user_state[message.from_user.id] = None
    await message.answer("Собираю меню на 3 дня. Это займёт несколько секунд.")
    await bot.send_chat_action(message.chat.id, "typing")

    profile = load_profile()
    plan = await asyncio.to_thread(generate_meal_plan, profile, 3)

    if "error" in plan:
        await message.answer("Не получилось собрать меню. Попробуй ещё раз.")
        return

    await asyncio.to_thread(save_meal_plan, plan, "shown")
    await message.answer(format_meal_plan(plan))


@dp.message(F.text)
async def handle_text(message: Message):
    uid = message.from_user.id
    state = user_state.get(uid)
    text = message.text.strip()

    if detect_ed_signals(text):
        reply = safe_ed_response()
        await message.answer(reply)
        await asyncio.to_thread(save_chat, text, reply)
        user_state[uid] = None
        return

    # --- Вес ---
    if state in ("morning_weight", "evening_weight"):
        parsed = parse_message(text)
        if parsed["type"] != "weight":
            try:
                parsed = {
                    "type": "weight",
                    "date": parsed.get("date"),
                    "time": parsed.get("time"),
                    "weight_kg": float(text.replace(",", ".").split()[0]),
                    "period": "morning",
                }
            except (ValueError, IndexError):
                await message.answer(
                    "Не увидел вес. Напиши, пожалуйста, например: «13.12.2026 8:30 вес 57.0»"
                )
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
        conn.commit()
        conn.close()

        profile = load_profile()
        ctx = build_context(profile, semantic_query=f"вес {w} кг {period}")

        await asyncio.to_thread(
            save_weight_entry, parsed["date"], parsed["time"], w, period, {
                "ema7": ctx["ema7"], "ema14": ctx["ema14"],
                "trend": ctx["trend_per_week"],
            },
        )

        semantic = format_semantic_context(ctx)
        prompt = prompts.REPLY_WEIGHT.format(
            start_weight=profile["start_weight_kg"],
            target_weight=profile["target_weight_kg"],
            target_date=profile["target_date"],
            weight_today=w,
            ema7=ctx["ema7"],
            ema14=ctx["ema14"],
            trend=ctx["trend_per_week"],
            from_start=ctx["from_start_kg"],
            to_target=ctx["to_target_kg"],
            today_totals=f"{ctx['today_totals']['kcal']:.0f}",
            target_kcal=profile["target_kcal"],
            period="утренний" if period == "morning" else "вечерний",
        )
        prompt = prompt + "\n\nПАМЯТЬ О ПОХОЖИХ СИТУАЦИЯХ:\n" + semantic

        reply = await ask_llm(prompt, label="weight_reply")
        fallback = (
            f"Записал вес {w} кг ({'утро' if period == 'morning' else 'вечер'}), "
            f"{parsed['date']} {parsed['time']}."
        )
        reply = fallback if not reply else fallback + "\n\n" + reply

        await message.answer(reply)
        await asyncio.to_thread(save_chat, text, reply)
        user_state[uid] = None
        return

    # --- Еда ---
    if state and state.startswith("food:"):
        slot = state.split(":")[1]
        parsed = parse_message(text, default_slot=slot)
        if parsed["type"] != "food" or not parsed["items"]:
            await message.answer("Не увидел продукты. Напиши, пожалуйста: «гречка 150г, курица 100г»")
            return

        foods = []
        grams_list = []
        missing = []
        for item in parsed["items"]:
            food = await asyncio.to_thread(lookup_food, item["name"], item.get("brand"))
            if not food:
                missing.append(item["name"])
                continue
            if item.get("grams") is None:
                missing.append(f"{item['name']} (нет граммовки)")
                continue
            foods.append(food)
            grams_list.append(item["grams"])

        if missing:
            await message.answer(
                "Не смог определить: " + ", ".join(missing) +
                ". Пришли граммы и бренд, или КБЖУ на 100 г."
            )
            return

        meal = calculate_meal(foods, grams_list)
        items_for_db = [
            {"name": f["name"], "brand": f.get("brand"), "grams": g}
            for f, g in zip(foods, grams_list)
        ]

        conn = get_conn()
        conn.execute(
            """INSERT INTO food_log
               (date, time, slot, items_json, kcal, protein, fat, carbs, fiber)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                parsed["date"], parsed["time"], slot,
                json.dumps(items_for_db),
                meal["kcal"], meal["protein"], meal["fat"], meal["carbs"], meal["fiber"],
            ),
        )
        conn.commit()
        conn.close()

        profile = load_profile()
        items_summary = ", ".join(f"{f['name']} {g}г" for f, g in zip(foods, grams_list))
        ctx = build_context(profile, slot=slot, semantic_query=items_summary)

        await asyncio.to_thread(
            save_food_entry, parsed["date"], parsed["time"], slot, items_for_db, meal,
        )

        semantic = format_semantic_context(ctx)
        prompt = prompts.REPLY_FOOD.format(
            target_kcal=profile["target_kcal"],
            target_protein=profile["target_protein_g"],
            today_totals=f"{ctx['today_totals']['kcal']:.0f}",
            today_protein=f"{ctx['today_totals']['protein']:.0f}",
            remaining_kcal=f"{ctx['today_remaining']['kcal']:.0f}",
            remaining_protein=f"{ctx['today_remaining']['protein']:.0f}",
            avg_kcal_7d=ctx["avg_kcal_7d"],
            avg_protein_7d=ctx["avg_protein_7d"],
            slot=SLOT_RU.get(slot, slot),
            items_summary=items_summary,
            meal_kcal=meal["kcal"],
            meal_protein=meal["protein"],
            meal_fat=meal["fat"],
            meal_carbs=meal["carbs"],
        )
        prompt = prompt + "\n\nПАМЯТЬ О ПОХОЖИХ БЛЮДАХ:\n" + semantic

        reply = await ask_llm(prompt, label="food_reply")
        fallback = (
            f"Записал {SLOT_RU.get(slot, slot)}: {items_summary}.\n"
            f"Итого: +{meal['kcal']:.0f} ккал, Б {meal['protein']:.0f}, "
            f"Ж {meal['fat']:.0f}, У {meal['carbs']:.0f}."
        )
        reply = fallback if not reply else fallback + "\n\n" + reply

        await message.answer(reply)
        await asyncio.to_thread(save_chat, text, reply)
        user_state[uid] = None
        return

    await message.answer("Выбери, пожалуйста, кнопку ниже.", reply_markup=KEYBOARD)


async def main():
    init_db()
    init_rag()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())