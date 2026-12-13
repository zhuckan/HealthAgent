"""Отчёты: Python считает, LLM комментирует."""
import logging
from datetime import timedelta

from core.database import get_conn
from core.time_utils import now, today_str
from core.weight import ema, get_weights, trend_per_week

logger = logging.getLogger(__name__)


def collect_report_data(profile: dict, days: int = 7) -> dict:
    conn = get_conn()
    today = today_str()
    since = (now() - timedelta(days=days)).strftime("%Y-%m-%d")

    food_rows = conn.execute(
        "SELECT date, SUM(kcal) AS kcal, SUM(protein) AS protein, "
        "SUM(fat) AS fat, SUM(carbs) AS carbs, COUNT(*) AS meals "
        "FROM food_log WHERE date >= ? GROUP BY date ORDER BY date ASC",
        (since,),
    ).fetchall()

    weight_rows = conn.execute(
        "SELECT date, weight_kg FROM weight_log "
        "WHERE date >= ? AND period = 'morning' ORDER BY date ASC",
        (since,),
    ).fetchall()

    total_meals = conn.execute("SELECT COUNT(*) AS c FROM food_log").fetchone()["c"]
    total_weighins = conn.execute("SELECT COUNT(*) AS c FROM weight_log").fetchone()["c"]
    conn.close()

    daily = [
        {
            "date": r["date"],
            "kcal": r["kcal"],
            "protein": r["protein"],
            "fat": r["fat"],
            "carbs": r["carbs"],
            "meals": r["meals"],
        }
        for r in food_rows
    ]
    weights = [r["weight_kg"] for r in weight_rows]
    weights_14 = get_weights(14, "morning")

    return {
        "period_days": days,
        "today": today,
        "since": since,
        "daily_food": daily,
        "weights": weights,
        "avg_kcal": round(sum(d["kcal"] for d in daily) / max(len(daily), 1), 0),
        "avg_protein": round(sum(d["protein"] for d in daily) / max(len(daily), 1), 0),
        "days_logged": len(daily),
        "total_meals": total_meals,
        "total_weighins": total_weighins,
        "current_weight": weights[-1] if weights else None,
        "ema7": ema(weights_14[-7:]) if weights_14 else None,
        "ema14": ema(weights_14) if weights_14 else None,
        "trend_per_week": trend_per_week(weights_14),
        "start_weight": profile["start_weight_kg"],
        "target_weight": profile["target_weight_kg"],
        "target_kcal": profile["target_kcal"],
        "target_protein": profile["target_protein_g"],
    }


def format_report_text(data: dict) -> str:
    lines = [f"📊 Отчёт за {data['period_days']} дней", ""]

    if data["current_weight"] is not None:
        start = data["start_weight"]
        target = data["target_weight"]
        current = data["current_weight"]
        total = start - target
        done = start - current
        pct = (done / total * 100) if total > 0 else 0
        lines.append(f"⚖️ Вес: {current:.1f} кг (старт {start:.1f}, цель {target:.1f})")
        lines.append(f"   Прогресс: {pct:.0f}% ({done:+.1f} кг)")
        if data["ema7"] is not None and data["ema14"] is not None:
            lines.append(f"   EMA7: {data['ema7']:.1f}, EMA14: {data['ema14']:.1f}")
        if data["trend_per_week"] is not None:
            lines.append(f"   Тренд: {data['trend_per_week']:+.2f} кг/нед")
        lines.append("")

    lines.append(f"🍽️ Питание (дней с записями: {data['days_logged']})")
    lines.append(f"   Среднее: {data['avg_kcal']:.0f} / {data['target_kcal']} ккал")
    lines.append(f"   Белок: {data['avg_protein']:.0f} / {data['target_protein']} г")
    lines.append(f"   Всего приёмов: {data['total_meals']}")
    lines.append(f"   Взвешиваний всего: {data['total_weighins']}")

    return "\n".join(lines)