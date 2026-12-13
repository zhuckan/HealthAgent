import asyncio
import json
import logging
import re

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

from config import settings
from core import prompts
from core.context_builder import build_context, format_semantic_context
from core.database import init_db, insert_food_log, save_food_to_cache, upsert_weight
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
from core.reports import collect_report_data, format_report_text
from core.time_utils import now_time_str, today_str

logging.basicConfig(level=logging.INFO)

bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# user_state[uid] может быть:
#   None
#   {"mode": "morning_weight"} / {"mode": "evening_weight"}
#   {"mode": "food", "slot": "breakfast"}
#   {"mode": "food_manual", "pending": {...}}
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
    "breakfast": "«13.12.2026 9:15 гречка Увелка 150г, куриное филе 100г»",
    "lunch": "«13.12.2026 13:00 рис 150г, лосось 120г, огурец 100г»",
    "dinner": "«13.12.2026 19:00 творог 5% 200г, яйцо куриное 100г»",
}

# Ручной ввод: «название: ккал Б Ж У [клетчатка]» (КБЖУ на 100 г)
MANUAL_MACROS_RE = re.compile(
    r"^\s*(?P<name>[^:]+):\s*"
    r"(?P<kcal>\d+(?:[.,]\d+)?)\s+"
    r"(?P<protein>\d+(?:[.,]\d+)?)\s+"
    r"(?P<fat>\d+(?:[.,]\d+)?)\s+"
    r"(?P<carbs>\d+(?:[.,]\d+)?)"
    r"(?:\s+(?P<fiber>\d+(?:[.,]\d+)?))?\s*$"
)

# Ручной ввод граммов: «название: 150г»
MANUAL_GRAMS_RE = re.compile(
    r"^\s*(?P<name>[^:]+):\s*(?P<grams>\d+(?:[.,]\d+)?)\s*(?:г|гр|грамм)?\s*$",
    re.IGNORECASE,
)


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


def _parse_manual_macros(text: str) -> dict | None:
    m = MANUAL_MACROS_RE.match(text)
    if not m:
        return None
    def f(v):
        return float(v.replace(",", ".")) if v else 0.0
    return {
        "name": m.group("name").strip(),
        "kcal": f(m.group("kcal")),
        "protein": f(m.group("protein")),
        "fat": f(m.group("fat")),
        "carbs": f(m.group("carbs")),
        "fiber": f(m.group("fiber")),
    }


def _parse_manual_grams(text: str) -> dict | None:
    m = MANUAL_GRAMS_RE.match(text)
    if not m:
        return None
    return {
        "name": m.group("name").strip(),
        "grams": float(m.group("grams").replace(",", ".")),
    }


@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_state[message.from_user.id] = None
    await message.answer(
        "Привет! Я твой помощник по весу и питанию.\n"
        "Жми кнопку, чтобы записать данные. У каждой кнопки будет пример ввода.",
        reply_markup=KEYBOARD,
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "Как пользоваться:\n\n"
        "⚖️ Утренний вес — взвесься утром натощак и запиши.\n"
        "🍳 Обед / 🍲 Ужин — что и сколько съел, с граммами и брендом.\n"
        "🌙 Вечерний вес — опционально, помогает понять колебания.\n"
        "📊 Отчёты — прогресс за неделю.\n"
        "📋 Меню на 3 дня — соберу рацион под твою цель.",
        reply_markup=KEYBOARD,
    )


@dp.message(F.text == "⚖️ Утренний вес")
async def btn_morning_weight(message: Message):
    user_state[message.from_user.id] = {"mode": "morning_weight"}
    await message.answer(
        "Доброе утро! Напиши вес.\n"
        "Пример: «13.12.2026 8:30 вес 57.0»"
    )


@dp.message(F.text == "🌙 Вечерний вес")
async def btn_evening_weight(message: Message):
    user_state[message.from_user.id] = {"mode": "evening_weight"}
    await message.answer(
        "Ок, записываю вечерний вес.\n"
        "Пример: «13.12.2026 21:00 вес 57.5»"
    )


@dp.message(F.text.in_({"🍳 Завтрак", "🍲 Обед", "🍽️ Ужин"}))
async def btn_food(message: Message):
    slot_map = {"🍳 Завтрак": "breakfast", "🍲 Обед": "lunch", "🍽️ Ужин": "dinner"}
    slot = slot_map[message.text]
    user_state[message.from_user.id] = {"mode": "food", "slot": slot}
    await message.answer(
        f"Ок, записываю {SLOT_RU[slot]}.\n"
        f"Пример: {EXAMPLE_FOOD[slot]}\n"
        f"Граммы обязательны, бренд — если знаешь."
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
                "type": "weight",
                "date": parsed.get("date") or today_str(),
                "time": parsed.get("time") or now_time_str(),
                "weight_kg": w,
                "period": "morning" if state["mode"] == "morning_weight" else "evening",
            }
        except (ValueError, IndexError):
            await message.answer(
                "Не увидел вес. Напиши, пожалуйста: «13.12.2026 8:30 вес 57.0»"
            )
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


async def _finalize_meal(message: Message, pending: dict):
    """Считает и записывает приём, когда все продукты найдены."""
    uid = message.from_user.id
    foods = pending["foods"]
    grams_list = pending["grams_list"]
    slot = pending["slot"]

    meal = calculate_meal(foods, grams_list)
    items_for_db = [
        {"name": f["name"], "brand": f.get("brand"), "grams": g}
        for f, g in zip(foods, grams_list)
    ]

    await asyncio.to_thread(
        insert_food_log,
        pending["date"], pending["time"], slot,
        json.dumps(items_for_db, ensure_ascii=False),
        meal["kcal"], meal["protein"], meal["fat"], meal["carbs"], meal["fiber"],
    )

    profile = load_profile()
    items_summary = ", ".join(f"{f['name']} {g}г" for f, g in zip(foods, grams_list))
    ctx = build_context(profile, slot=slot, semantic_query=items_summary)

    await asyncio.to_thread(
        save_food_entry, pending["date"], pending["time"], slot, items_for_db, meal,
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
    await asyncio.to_thread(save_chat, items_summary, reply)
    user_state[uid] = None


async def _handle_food(message: Message, state: dict, text: str):
    slot = state["slot"]
    parsed = parse_message(text, default_slot=slot)
    if parsed["type"] != "food" or not parsed["items"]:
        await message.answer(
            f"Не увидел продукты. Пример: {EXAMPLE_FOOD[slot]}"
        )
        return

    foods: list[dict] = []
    grams_list: list[float] = []
    items_meta: list[dict] = []
    missing_names: list[str] = []
    missing_grams: list[str] = []

    for item in parsed["items"]:
        food = await asyncio.to_thread(lookup_food, item["name"], item.get("brand"))
        if not food:
            missing_names.append(item["name"])
            items_meta.append({"name": item["name"], "brand": item.get("brand"), "grams": item.get("grams")})
            continue
        if item.get("grams") is None:
            missing_grams.append(item["name"])
            items_meta.append({"name": item["name"], "brand": item.get("brand"), "grams": None})
            continue
        foods.append(food)
        grams_list.append(item["grams"])
        items_meta.append({"name": item["name"], "brand": item.get("brand"), "grams": item["grams"]})

    if not missing_names and not missing_grams:
        pending = {
            "slot": slot,
            "date": parsed["date"],
            "time": parsed["time"],
            "foods": foods,
            "grams_list": grams_list,
        }
        await _finalize_meal(message, pending)
        return

    # Есть проблемы: переходим в manual-режим.
    user_state[message.from_user.id] = {
        "mode": "food_manual",
        "pending": {
            "slot": slot,
            "date": parsed["date"],
            "time": parsed["time"],
            "foods": foods,
            "grams_list": grams_list,
            "items_meta": items_meta,
            "missing_names": missing_names,
            "missing_grams": missing_grams,
        },
    }

    lines = ["Не хватает данных:"]
    if missing_names:
        lines.append(f"🔸 Не нашёл КБЖУ: {', '.join(missing_names)}")
    if missing_grams:
        lines.append(f"🔸 Не увидел граммы: {', '.join(missing_grams)}")
    lines.append("")
    if missing_names:
        lines.append("Пришли КБЖУ на 100 г в формате:")
        lines.append(f"«{missing_names[0]}: 313 12 3 62 8» (ккал белки жиры углеводы [клетчатка])")
    if missing_grams:
        lines.append("Граммы в формате:")
        lines.append(f"«{missing_grams[0]}: 150г»")
    await message.answer("\n".join(lines))


async def _handle_food_manual(message: Message, state: dict, text: str):
    pending = state["pending"]

    # 1. Попытка распарсить КБЖУ
    macros = _parse_manual_macros(text)
    if macros:
        name = macros["name"]
        # Ищем продукт в missing_names
        if name in pending["missing_names"]:
            await asyncio.to_thread(
                save_food_to_cache,
                name, None,
                macros["kcal"], macros["protein"], macros["fat"],
                macros["carbs"], macros["fiber"],
                "manual", 1,
            )
            food = {
                "name": name, "brand": None,
                "kcal": macros["kcal"], "protein": macros["protein"],
                "fat": macros["fat"], "carbs": macros["carbs"], "fiber": macros["fiber"],
            }
            # Найти граммы из items_meta
            grams = next(
                (i["grams"] for i in pending["items_meta"] if i["name"] == name),
                None,
            )
            if grams is None:
                pending["missing_names"].remove(name)
                pending["missing_grams"].append(name)
                user_state[message.from_user.id] = state
                await message.answer(f"Ок, КБЖУ сохранено. Теперь граммы для «{name}»: «{name}: 150г»")
                return
            pending["foods"].append(food)
            pending["grams_list"].append(grams)
            pending["missing_names"].remove(name)
        else:
            await message.answer(f"Не вижу «{name}» в списке недостающих. Попробуй ещё раз.")
            return

    else:
        # 2. Попытка распарсить граммы
        grams_parsed = _parse_manual_grams(text)
        if not grams_parsed:
            await message.answer(
                "Не понял. Пришли КБЖУ: «название: ккал Б Ж У [клетчатка]» "
                "или граммы: «название: 150г»."
            )
            return
        name = grams_parsed["name"]
        if name not in pending["missing_grams"]:
            await message.answer(f"Не вижу «{name}» в списке без граммов.")
            return

        # Продукт уже в кеше? Проверим.
        food = await asyncio.to_thread(lookup_food, name, None)
        if not food:
            pending["missing_grams"].remove(name)
            if name not in pending["missing_names"]:
                pending["missing_names"].append(name)
            user_state[message.from_user.id] = state
            await message.answer(f"Ок, граммы {grams_parsed['grams']} г. Теперь КБЖУ для «{name}»: «{name}: 313 12 3 62 8»")
            return
        pending["foods"].append(food)
        pending["grams_list"].append(grams_parsed["grams"])
        pending["missing_grams"].remove(name)

    # Проверка: всё ли нашли?
    if not pending["missing_names"] and not pending["missing_grams"]:
        await _finalize_meal(message, pending)
        return

    # Ещё есть missing — просим следующее
    user_state[message.from_user.id] = state
    lines = ["Осталось:"]
    if pending["missing_names"]:
        n = pending["missing_names"][0]
        lines.append(f"КБЖУ для «{n}»: «{n}: 313 12 3 62 8»")
    if pending["missing_grams"]:
        n = pending["missing_grams"][0]
        lines.append(f"Граммы для «{n}»: «{n}: 150г»")
    await message.answer("\n".join(lines))


@dp.message(F.text)
async def handle_text(message: Message):
    uid = message.from_user.id
    state = user_state.get(uid)
    text = message.text.strip()

    # ED-детектор — до всего остального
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

    if state and state.get("mode") == "food_manual":
        await _handle_food_manual(message, state, text)
        return

    await message.answer("Выбери, пожалуйста, кнопку ниже.", reply_markup=KEYBOARD)


async def main():
    init_db()
    init_rag()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())