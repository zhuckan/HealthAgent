from datetime import datetime, timedelta
from core.database import get_conn

def get_weights(period_days: int = 14, period: str = "morning") -> list[float]:
    conn = get_conn()
    since = (datetime.now() - timedelta(days=period_days)).strftime("%Y-%m-%d")
    rows = conn.execute(
        "SELECT weight_kg FROM weight_log WHERE date >= ? AND period=? ORDER BY date ASC",
        (since, period),
    ).fetchall()
    conn.close()
    return [r["weight_kg"] for r in rows]

def ema(weights: list[float], alpha: float = 0.1) -> float | None:
    if not weights:
        return None
    val = weights[0]
    for w in weights[1:]:
        val = alpha * w + (1 - alpha) * val
    return round(val, 2)

def trend_per_week(weights: list[float]) -> float | None:
    if len(weights) < 3:
        return None
    first, last = weights[0], weights[-1]
    days = len(weights) - 1  # приблизительно
    if days == 0:
        return None
    return round((last - first) / days * 7, 2)