import asyncio
import json
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

from config import settings
from core import prompts
from core.context_builder import build_context, format_semantic_context
from core.database import init_db, insert_food_log, upsert_weight
from core.food_lookup import get_food_info
from core.formatters import format_meal_plan
from core.guardrails import detect_ed_signals, safe_ed_response, validate_weight
from core.llm_client import generate_text
from core.meal_planner import generate_meal_plan
from core.parser import parse_message
from core.rag_memory import (
    init_rag, save_chat, save_food_entry, save_meal_plan, save_weight_entry,
)
from core.reports import collect_report_data, format_report_text
from core.time_utils import now_time_str, today_str

logging.basicConfig(level=logging.INFO)

bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

user_state: dict[int, dict | None] = {}

KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="⚖️ Утренний вес")],
        [KeyboardButton(text="🍳 Завтрак"), KeyboardButton(text="🍲 Обед")],
        [KeyboardButton(text="🍽️ Ужин"), KeyboardButton(text="🌙 Вечерний вес")],
        [KeyboardButton(text="📊 Отчёты"), KeyboardButton(text="📋 Меню на 3 дня")],
    ],
    resize_keyboard=True,
)

SLOT_RU = {"breakfast": "завтрак", "lunch": "обед", "dinner": "ужин"}

EXAMPLE_FOOD = {
    "breakfast": "«гречка 150г, куриное филе, 1 яйцо»",
    "lunch": "«рис 150г, лосось, огурец»",
    "dinner": "«творог 5% 200г, киндер пингви»",
}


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
        "Жми кнопку, чтобы записать данные. Граммовку можно не писать — я сам угадаю!",
        reply_markup=KEYBOARD,
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "Как пользоваться:\n\n"
        "⚖️ Утренний вес — взвесься утром натощак и запиши.\n"
        "🍳 Завтрак / Обед / Ужин — просто перечисли, что съел. Граммы указывать не обязательно.\n"
        "🌙 Вечерний вес — опционально.\n"
        "📊 Отчёты — прогресс за неделю.\n"
        "📋 Меню на 3 дня — соберу рацион под твою цель.",
        reply_markup=KEYBOARD,
    )


@dp.message(F.text == "⚖️ Утренний вес")
async def btn_morning_weight(message: Message):
    user_state[message.from_user.id] = {"mode": "morning_weight"}
    await message.answer("Доброе утро! Напиши вес.\nПример: «57.0» или «13.12.2026 8:30 вес 57.0»")


@dp.message(F.text == "🌙 Вечерний вес")
async def btn_evening_weight(message: Message):
    user_state[message.from_user.id] = {"mode": "evening_weight"}
    await message.answer("Ок, записываю вечерний вес.\nПример: «57.5» или «13.12.2026 21:00 вес 57.5»")


@dp.message(F.text.in_({"🍳 Завтрак", "🍲 Обед", "🍽️ Ужин"}))
async def btn_food(message: Message):
    slot_map = {"🍳 Завтрак": "breakfast", "🍲 Обед": "lunch", "🍽️ Ужин": "dinner"}
    slot = slot_map[message.text]
    user_state[message.from_user.id] = {"mode": "food", "slot": slot}
    await message.answer(
        f"Ок, записываю {SLOT_RU[slot]}.\n"
        f"Пример: {EXAMPLE_FOOD[slot]}\n"
        f"Можешь не писать граммы, я сам определю порцию."
    )


@dp.message(F.text == "📊 Отчёты")
async def btn_reports(message: Message):
    user_state[message.from_user.id] = None
    profile = load_profile()
    data = await asyncio.to_thread(collect_report_data, profile, 7)
    text = format_report_text(data)
    prompt = prompts.REPLY_REPORT.format(report_block=text)
    comment = await ask_llm(prompt, label="report_reply")
    await message.answer(text)
    if comment:
        await message.answer(comment)
    await asyncio.to_thread(save_chat, "отчёт", text + "\n\n" + (comment or ""))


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


async def _handle_weight(message: Message, state: dict, text: str):
    uid = message.from_user.id
    parsed = parse_message(text)

    if parsed["type"] != "weight":
        try:
            w = float(text.replace(",", ".").split()[0])
            parsed = {
                "type": "weight", "date": today_str(), "time": now_time_str(),
                "weight_kg": w, "period": "morning" if state["mode"] == "morning_weight" else "evening",
            }
        except (ValueError, IndexError):
            await message.answer("Не увидел вес. Напиши просто число, например: 57.0")
            return

    w = parsed["weight_kg"]
    ok, err = validate_weight(w)
    if not ok:
        await message.answer(err)
        return

    period = "morning" if state["mode"] == "morning_weight" else "evening"
    await asyncio.to_thread(upsert_weight, parsed["date"], parsed["time"], w, period)

    profile = load_profile()
    ctx = build_context(profile, semantic_query=f"вес {w} кг {period}")

    await asyncio.to_thread(
        save_weight_entry, parsed["date"], parsed["time"], w, period, {
            "ema7": ctx["ema7"], "ema14": ctx["ema14"], "trend": ctx["trend_per_week"],
        },
    )

    prompt = prompts.REPLY_WEIGHT.format(
        start_weight=profile["start_weight_kg"], target_weight=profile["target_weight_kg"],
        target_date=profile["target_date"], weight_today=w, ema7=ctx["ema7"],
        ema14=ctx["ema14"], trend=ctx["trend_per_week"], from_start=ctx["from_start_kg"],
        to_target=ctx["to_target_kg"], today_totals=f"{ctx['today_totals']['kcal']:.0f}",
        target_kcal=profile["target_kcal"], period="утренний" if period == "morning" else "вечерний",
    ) + "\n\nПАМЯТЬ:\n" + format_semantic_context(ctx)

    reply = await ask_llm(prompt, label="weight_reply")
    fallback = f"Записал вес {w} кг ({'утро' if period == 'morning' else 'вечер'}), {parsed['date']} {parsed['time']}."
    reply = fallback if not reply else fallback + "\n\n" + reply

    await message.answer(reply)
    await asyncio.to_thread(save_chat, text, reply)
    user_state[uid] = None


async def _handle_food(message: Message, state: dict, text: str):
    slot = state["slot"]
    parsed = parse_message(text, default_slot=slot)

    if parsed["type"] != "food" or not parsed["items"]:
        await message.answer(f"Не увидел продукты. Пример: {EXAMPLE_FOOD[slot]}")
        return

    foods = []
    await message.answer("Секунду, ищу продукты...")

    for item in parsed["items"]:
        food = await asyncio.to_thread(
            get_food_info, item["name"], item.get("brand"), item.get("grams"), item.get("count", 1)
        )
        if not food:
            await message.answer(f"Не смог найти информацию по продукту: {item['name']}")
            return
        foods.append(food)

    meal = {
        "kcal": sum(f["kcal"] for f in foods),
        "protein": sum(f["protein"] for f in foods),
        "fat": sum(f["fat"] for f in foods),
        "carbs": sum(f["carbs"] for f in foods),
        "fiber": sum(f.get("fiber", 0) for f in foods),
    }
    meal = {k: round(v, 1) for k, v in meal.items()}

    items_for_db = [
        {"name": f["name"], "brand": f.get("brand"), "grams": f["grams"]}
        for f in foods
    ]

    await asyncio.to_thread(
        insert_food_log, parsed["date"], parsed["time"], slot,
        json.dumps(items_for_db, ensure_ascii=False),
        meal["kcal"], meal["protein"], meal["fat"], meal["carbs"], meal["fiber"],
    )

    profile = load_profile()

    # ФОРМИРУЕМ ДЕТАЛЬНЫЙ СПИСОК ПРОДУКТОВ (Python делает точный расчет)
    breakdown_lines = []
    for f in foods:
        breakdown_lines.append(
            f"• {f['name']} ({f['grams']:.0f}г): "
            f"{f['kcal']:.0f} ккал, Б {f['protein']:.1f}, Ж {f['fat']:.1f}, У {f['carbs']:.1f}"
        )
    breakdown_text = "\n".join(breakdown_lines)
    short_summary = ", ".join(f"{f['name']} {f['grams']:.0f}г" for f in foods)

    ctx = build_context(profile, slot=slot, semantic_query=short_summary)
    await asyncio.to_thread(save_food_entry, parsed["date"], parsed["time"], slot, items_for_db, meal)

    prompt = prompts.REPLY_FOOD.format(
        target_kcal=profile["target_kcal"], target_protein=profile["target_protein_g"],
        today_totals=f"{ctx['today_totals']['kcal']:.0f}", today_protein=f"{ctx['today_totals']['protein']:.0f}",
        remaining_kcal=f"{ctx['today_remaining']['kcal']:.0f}",
        remaining_protein=f"{ctx['today_remaining']['protein']:.0f}",
        avg_kcal_7d=ctx["avg_kcal_7d"], avg_protein_7d=ctx["avg_protein_7d"],
        slot=SLOT_RU.get(slot, slot), items_summary=short_summary,
        meal_kcal=meal["kcal"], meal_protein=meal["protein"], meal_fat=meal["fat"], meal_carbs=meal["carbs"],
    ) + "\n\nПАМЯТЬ:\n" + format_semantic_context(ctx)

    llm_comment = await ask_llm(prompt, label="food_reply")

    # БАЗА ОТВЕТА - ЦИФРЫ ОТ PYTHON, СНИЗУ - КОММЕНТАРИЙ ОТ LLM
    fallback = (
        f"Записал {SLOT_RU.get(slot, slot)}:\n"
        f"{breakdown_text}\n\n"
        f"Итого: +{meal['kcal']:.0f} ккал, Б {meal['protein']:.1f}, "
        f"Ж {meal['fat']:.1f}, У {meal['carbs']:.1f}."
    )
    reply = fallback if not llm_comment else fallback + "\n\n" + llm_comment

    await message.answer(reply)
    await asyncio.to_thread(save_chat, text, reply)
    user_state[message.from_user.id] = None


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

    if state and state.get("mode") in ("morning_weight", "evening_weight"):
        await _handle_weight(message, state, text)
        return
    if state and state.get("mode") == "food":
        await _handle_food(message, state, text)
        return

    await message.answer("Выбери, пожалуйста, кнопку ниже.", reply_markup=KEYBOARD)


async def main():
    init_db()
    init_rag()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())