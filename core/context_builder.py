"""Собирает всё, что агент должен знать перед ответом."""
from datetime import timedelta

from core.database import get_conn
from core.rag_memory import (
    find_similar_chat,
    find_similar_foods,
    find_similar_meal_plans,
    find_similar_weights,
)
from core.time_utils import now, today_str
from core.weight import ema, get_weights, trend_per_week


def build_context(
    profile: dict,
    slot: str | None = None,
    semantic_query: str | None = None,
) -> dict:
    today = today_str()
    conn = get_conn()

    rows = conn.execute(
        "SELECT slot, kcal, protein, fat, carbs, fiber FROM food_log WHERE date=?",
        (today,),
    ).fetchall()
    today_totals = {
        "kcal": sum(r["kcal"] for r in rows),
        "protein": sum(r["protein"] for r in rows),
        "fat": sum(r["fat"] for r in rows),
        "carbs": sum(r["carbs"] for r in rows),
        "fiber": sum(r["fiber"] for r in rows),
    }
    today_slots = {r["slot"] for r in rows}

    since7 = (now() - timedelta(days=7)).strftime("%Y-%m-%d")
    rows7 = conn.execute(
        "SELECT date, SUM(kcal) AS k, SUM(protein) AS p FROM food_log "
        "WHERE date>=? GROUP BY date",
        (since7,),
    ).fetchall()
    avg_kcal_7d = round(sum(r["k"] for r in rows7) / max(len(rows7), 1), 0)
    avg_protein_7d = round(sum(r["p"] for r in rows7) / max(len(rows7), 1), 0)
    conn.close()

    weights_morning = get_weights(14, "morning")
    weights_evening = get_weights(7, "evening")
    current_weight = weights_morning[-1] if weights_morning else profile["start_weight_kg"]
    ema7 = ema(weights_morning[-7:]) if len(weights_morning) >= 7 else ema(weights_morning)
    ema14 = ema(weights_morning[-14:]) if len(weights_morning) >= 14 else ema(weights_morning)
    trend = trend_per_week(weights_morning[-14:])

    query = semantic_query or slot or "приём пищи"
    similar_foods = find_similar_foods(query, limit=3)
    similar_weights = find_similar_weights("вес плато или скачок", limit=2)
    past_plans = find_similar_meal_plans("меню под мою цель", limit=2)
    similar_chat = find_similar_chat(query, limit=2)

    return {
        "today": today,
        "slot": slot,
        "today_totals": today_totals,
        "today_remaining": {
            "kcal": profile["target_kcal"] - today_totals["kcal"],
            "protein": profile["target_protein_g"] - today_totals["protein"],
        },
        "today_slots_done": today_slots,
        "avg_kcal_7d": avg_kcal_7d,
        "avg_protein_7d": avg_protein_7d,
        "current_weight": current_weight,
        "ema7": ema7,
        "ema14": ema14,
        "trend_per_week": trend,
        "from_start_kg": round(profile["start_weight_kg"] - current_weight, 1),
        "to_target_kg": round(current_weight - profile["target_weight_kg"], 1),
        "last_evening_weight": weights_evening[-1] if weights_evening else None,
        "similar_foods": similar_foods,
        "similar_weights": similar_weights,
        "past_meal_plans": past_plans,
        "similar_chat": similar_chat,
        "profile": profile,
    }


def format_semantic_context(ctx: dict) -> str:
    parts = []

    foods = ctx.get("similar_foods") or []
    if foods:
        parts.append("Похожие блюда из истории:")
        for f in foods:
            items = f.get("items") or []
            names = ", ".join(i.get("name", "") for i in items if isinstance(i, dict))
            parts.append(f"  - {f.get('date', '')} {f.get('slot', '')}: {names}")

    weights = ctx.get("similar_weights") or []
    if weights:
        parts.append("Похожие ситуации с весом:")
        for w in weights:
            parts.append(f"  - {w.get('date', '')}: {w.get('weight', 0)} кг")

    plans = ctx.get("past_meal_plans") or []
    if plans:
        parts.append("Ранее предложенные меню:")
        for p in plans:
            days = (p.get("plan") or {}).get("days") or []
            if days:
                parts.append(f"  - {days[0].get('date', '')} (статус: {p.get('status', '')})")

    chats = ctx.get("similar_chat") or []
    if chats:
        parts.append("Похожие прошлые обсуждения:")
        for c in chats:
            u = (c.get("user_message") or "")[:80]
            b = (c.get("bot_message") or "")[:120]
            if u or b:
                parts.append(f"  - «{u}» -> «{b}»")

    return "\n".join(parts) if parts else "Семантическая память пуста."