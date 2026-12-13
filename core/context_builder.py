from datetime import datetime, timedelta
from core.database import get_conn
from core.weight import get_weights, ema, trend_per_week
from config import settings
import json

def build_context(profile: dict, slot: str | None = None) -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn()

    # Сегодняшние приёмы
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

    # За 7 дней средние
    since7 = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    rows7 = conn.execute(
        "SELECT date, SUM(kcal) as k, SUM(protein) as p FROM food_log WHERE date >= ? GROUP BY date",
        (since7,),
    ).fetchall()
    avg_kcal_7d = round(sum(r["k"] for r in rows7) / max(len(rows7), 1), 0)
    avg_protein_7d = round(sum(r["p"] for r in rows7) / max(len(rows7), 1), 0)

    conn.close()

    # Вес
    weights_morning = get_weights(14, "morning")
    weights_evening = get_weights(7, "evening")
    current_weight = weights_morning[-1] if weights_morning else profile["start_weight_kg"]
    ema7 = ema(weights_morning[-7:]) if len(weights_morning) >= 7 else ema(weights_morning)
    ema14 = ema(weights_morning[-14:]) if len(weights_morning) >= 14 else ema(weights_morning)
    trend = trend_per_week(weights_morning[-14:])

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
        "profile": profile,
    }